from typing import Dict, List, Optional

from app.catalog import format_ars
from app.config import settings
from app.models import (
    ChatHistoryItem,
    ChatRequest,
    ChatResponse,
    OrderLead,
    PaymentCardPayload,
    SuggestedButton,
    TokenTelemetry,
    WhatsAppContactPayload,
    WhatsAppLocationPayload,
)
from app.openai_client import generate_order_assistant_turn
from app.services.orders_service import (
    create_or_update_pending_order,
    get_crm_snapshot_for_prompt,
)


class SessionData:
    def __init__(self):
        self.history: List[ChatHistoryItem] = []
        self.order: OrderLead = OrderLead()
        self.total_tokens: int = 0
        self.total_cost_usd: float = 0.0
        self.last_order_id: Optional[str] = None


class MessageHandler:
    """Orquestador conversacional para Limón y Sal Viandas."""

    def __init__(self):
        self.sessions: Dict[str, SessionData] = {}

    def _get_session(self, req: ChatRequest) -> SessionData:
        if req.session_id not in self.sessions:
            self.sessions[req.session_id] = SessionData()

        session = self.sessions[req.session_id]

        if req.history and not session.history:
            session.history = list(req.history)
        if req.current_order and session.order == OrderLead():
            session.order = req.current_order

        return session

    def reset_session(self, session_id: str) -> None:
        if session_id in self.sessions:
            del self.sessions[session_id]

    def register_paid_order_in_session(
        self, session_id: str, order_record: Dict
    ) -> None:
        """Sincroniza la sesión en memoria cuando el pago simulado se confirma
        en la pestaña de checkout, para que el cliente pueda hacer consultas o un nuevo pedido.
        """
        session = self.sessions.get(session_id)
        if not session:
            return
        confirmation_note = (
            f"Pago acreditado para el pedido {order_record['order_code']} "
            f"({format_ars(order_record['total_ars'])}). Ya ingresó a cocina."
        )
        session.history.append(
            ChatHistoryItem(role="assistant", content=confirmation_note)
        )
        # Dejamos limpio el carrito en curso para permitir un nuevo pedido si el cliente quiere
        session.order = OrderLead()
        session.last_order_id = order_record["order_id"]

    def is_greeting(self, text: str) -> bool:
        greetings = {
            "hola",
            "hola!",
            "buenas",
            "buen dia",
            "buen día",
            "buenas tardes",
            "buenas noches",
            "hello",
            "hi",
            "inicio",
            "menu",
            "menú",
            "empezar",
        }
        return text.lower().strip() in greetings

    def _is_order_complete_for_payment(self, order: OrderLead) -> bool:
        """Validación determinista: no emitir link de pago si falta algún dato mínimo."""
        if not order.user_confirmed_order:
            return False
        if not order.items:
            return False
        if not (order.client_name and order.client_name.strip()):
            return False
        if not (order.client_phone and order.client_phone.strip()):
            return False
        if not (order.allergy_notes and order.allergy_notes.strip()):
            return False
        if order.delivery_mode not in ("retiro", "envio"):
            return False
        if order.delivery_mode == "envio" and not (
            order.delivery_address and order.delivery_address.strip()
        ):
            return False
        if not (order.scheduled_time and order.scheduled_time.strip()):
            return False
        return True

    def build_contact_card(self) -> WhatsAppContactPayload:
        return WhatsAppContactPayload(
            formatted_name="Atención al Cliente - Limón y Sal Viandas",
            company=settings.COMPANY_NAME,
            department="Pedidos y Atención al Cliente",
            phone=settings.BUSINESS_PHONE_DISPLAY,
            wa_id=settings.BUSINESS_WHATSAPP_NUMBER.replace("+", "").replace(" ", ""),
            office_hours=settings.OFFICE_HOURS,
        )

    def build_location_card(self) -> WhatsAppLocationPayload:
        return WhatsAppLocationPayload(
            latitude=settings.BUSINESS_LATITUDE,
            longitude=settings.BUSINESS_LONGITUDE,
            name=settings.COMPANY_NAME,
            address=settings.BUSINESS_ADDRESS,
        )

    def _zero_telemetry(self, session: SessionData) -> TokenTelemetry:
        return TokenTelemetry(
            prompt_tokens_estimated_tiktoken=0,
            input_tokens_actual=0,
            output_tokens_actual=0,
            cached_tokens=0,
            total_tokens=0,
            request_cost_usd=0.0,
            session_total_tokens=session.total_tokens,
            session_total_cost_usd=session.total_cost_usd,
            model=settings.OPENAI_MODEL,
        )

    def handle_incoming_message(self, req: ChatRequest) -> ChatResponse:
        session = self._get_session(req)
        incoming_text = req.message.strip()
        button_id = (req.button_id or "").strip()

        # 1. Saludo inicial rápido (0 tokens)
        if self.is_greeting(incoming_text) and len(session.history) == 0:
            welcome_text = (
                "¡Hola! 👋 Bienvenido a *Limón y Sal Viandas*.\n\n"
                "Hoy tenemos dos *Menús del Día* recién hechos:\n"
                "• *Menú 1:* Carne al horno con salsa crema de verdeo y champiñones + puré cremoso.\n"
                "• *Menú 2:* Suprema milanesa a la suiza con salteado de vegetales y tallarines integrales.\n\n"
                "Además contamos con *ensaladas, tartas, sándwiches, pan de molde, cosas dulces y bebidas*. "
                "¿Qué te gustaría pedir hoy?"
            )
            buttons = [
                SuggestedButton(id="opt_menu_dia", title="🍽️ Menú 1 o Menú 2"),
                SuggestedButton(id="opt_ensaladas_tartas", title="🥗 Ensaladas y Tartas"),
                SuggestedButton(id="opt_sandwiches_dulces", title="🥪 Sándwiches y Dulces"),
                SuggestedButton(id="opt_ubicacion", title="📍 Ubicación del local"),
            ]
            session.history.append(ChatHistoryItem(role="user", content=incoming_text))
            session.history.append(
                ChatHistoryItem(role="assistant", content=welcome_text)
            )

            return ChatResponse(
                session_id=req.session_id,
                reply_text=welcome_text,
                message_type="interactive",
                buttons=buttons,
                order_state=session.order,
                telemetry=self._zero_telemetry(session),
            )

        # 2. Atajo directo de Ubicación (0 tokens)
        if button_id == "opt_ubicacion" or incoming_text.lower() in {
            "ubicacion",
            "ubicación",
            "direccion",
            "dirección",
            "📍 ubicación del local",
        }:
            loc_text = (
                f"📍 Estamos en *{settings.BUSINESS_ADDRESS}*.\n\n"
                "Podés retirar tu pedido por el local o pedir *envío a domicilio*.\n"
                "🕒 En esta demo los horarios están abiertos para que pruebes reservar en el horario que prefieras.\n\n"
                "¿Querés ver el menú del día o armar tu pedido?"
            )
            buttons = [
                SuggestedButton(id="opt_menu_dia", title="🍽️ Ver Menú del día"),
                SuggestedButton(id="opt_ensaladas_tartas", title="🥗 Ensaladas y Tartas"),
                SuggestedButton(id="opt_sandwiches_dulces", title="🥪 Sándwiches y Dulces"),
            ]
            session.history.append(ChatHistoryItem(role="user", content=incoming_text))
            session.history.append(ChatHistoryItem(role="assistant", content=loc_text))

            return ChatResponse(
                session_id=req.session_id,
                reply_text=loc_text,
                message_type="location",
                buttons=buttons,
                order_state=session.order,
                location_card=self.build_location_card(),
                telemetry=self._zero_telemetry(session),
            )

        # 3. Turno asistido por OpenAI con snapshot actualizado del CRM
        crm_snapshot = get_crm_snapshot_for_prompt()

        ai_output, telemetry = generate_order_assistant_turn(
            user_message=incoming_text,
            history=session.history,
            current_order=session.order,
            crm_orders_snapshot=crm_snapshot,
            session_accumulated_tokens=session.total_tokens,
            session_accumulated_cost=session.total_cost_usd,
        )

        session.order = ai_output.order_state
        session.total_tokens = telemetry.session_total_tokens
        session.total_cost_usd = telemetry.session_total_cost_usd
        session.history.append(ChatHistoryItem(role="user", content=incoming_text))
        session.history.append(
            ChatHistoryItem(role="assistant", content=ai_output.reply_text)
        )

        contact_card = None
        location_card = None
        payment_card = None
        msg_type = "text"

        if ai_output.suggested_buttons:
            msg_type = "interactive"

        if ai_output.show_location_card:
            location_card = self.build_location_card()
            msg_type = "location"

        if ai_output.show_contact_card:
            contact_card = self.build_contact_card()
            msg_type = "contacts"

        # 4. Si el pedido está completo y confirmado, generamos pedido pendiente + link de pago simulado
        if self._is_order_complete_for_payment(session.order):
            pending_record = create_or_update_pending_order(
                req.session_id, session.order
            )
            session.last_order_id = pending_record["order_id"]
            checkout_path = f"/pago/{pending_record['order_id']}"
            payment_card = PaymentCardPayload(
                order_id=pending_record["order_id"],
                order_code=pending_record["order_code"],
                total_ars=pending_record["total_ars"],
                payment_status=pending_record["payment_status"],
                checkout_path=checkout_path,
                checkout_url=f"{settings.FRONTEND_BASE_URL}{checkout_path}",
                label=f"Pagar {format_ars(pending_record['total_ars'])} (Demo)",
            )
            msg_type = "payment"

        return ChatResponse(
            session_id=req.session_id,
            reply_text=ai_output.reply_text,
            message_type=msg_type,
            buttons=ai_output.suggested_buttons[:4],
            order_state=session.order,
            contact_card=contact_card,
            location_card=location_card,
            payment_card=payment_card,
            telemetry=telemetry,
        )


message_handler = MessageHandler()