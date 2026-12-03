import re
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
    get_order_by_id,
)


class SessionData:
    def __init__(self):
        self.history: List[ChatHistoryItem] = []
        self.order: OrderLead = OrderLead()
        self.total_tokens: int = 0
        self.total_cost_usd: float = 0.0
        self.last_order_id: Optional[str] = None
        self.awaiting_missing_after_confirm: bool = False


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
        session.order = OrderLead()
        session.awaiting_missing_after_confirm = False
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

    def _get_missing_fields(self, order: OrderLead) -> List[str]:
        """Devuelve la lista exacta de datos obligatorios que todavía faltan."""
        missing: List[str] = []
        if not order.items:
            missing.append("productos del pedido")
        if not (order.allergy_notes and order.allergy_notes.strip()):
            missing.append("alergias o restricciones")
        if order.delivery_mode not in ("retiro", "envio"):
            missing.append("modalidad (retiro en España 187 o envío a domicilio)")
        elif order.delivery_mode == "envio" and not (
            order.delivery_address and order.delivery_address.strip()
        ):
            missing.append("dirección de entrega")
        if not (order.scheduled_time and order.scheduled_time.strip()):
            missing.append("horario deseado")
        if not (order.client_name and order.client_name.strip()):
            missing.append("tu nombre")
        if not (order.client_phone and order.client_phone.strip()):
            missing.append("tu número de WhatsApp o teléfono")
        return missing

    def _format_missing_list(self, fields: List[str]) -> str:
        if len(fields) == 1:
            return fields[0]
        if len(fields) == 2:
            return f"{fields[0]} y {fields[1]}"
        return ", ".join(fields[:-1]) + f" y {fields[-1]}"

    def _build_payment_card(self, record: Dict) -> PaymentCardPayload:
        checkout_path = f"/pago/{record['order_id']}"
        return PaymentCardPayload(
            order_id=record["order_id"],
            order_code=record["order_code"],
            total_ars=record["total_ars"],
            payment_status=record["payment_status"],
            checkout_path=checkout_path,
            checkout_url=f"{settings.FRONTEND_BASE_URL}{checkout_path}",
            label=f"Pagar {format_ars(record['total_ars'])} (Demo)",
        )

    def _clean_fake_links(self, text: str) -> str:
        """Elimina enlaces markdown inventados tipo [Link de Pago](#) si aparecieran."""
        cleaned = re.sub(r"\[[^\]]*link[^\]]*\]\(#?\)", "", text, flags=re.IGNORECASE)
        return re.sub(r"\n{3,}", "\n\n", cleaned).strip()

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

        # 3. Turno asistido por OpenAI con snapshot del CRM y campos faltantes explícitos
        crm_snapshot = get_crm_snapshot_for_prompt()
        missing_before = self._get_missing_fields(session.order)

        ai_output, telemetry = generate_order_assistant_turn(
            user_message=incoming_text,
            history=session.history,
            current_order=session.order,
            crm_orders_snapshot=crm_snapshot,
            missing_fields=missing_before,
            session_accumulated_tokens=session.total_tokens,
            session_accumulated_cost=session.total_cost_usd,
        )

        session.order = ai_output.order_state
        session.total_tokens = telemetry.session_total_tokens
        session.total_cost_usd = telemetry.session_total_cost_usd

        reply_text = self._clean_fake_links(ai_output.reply_text)
        buttons = ai_output.suggested_buttons[:4]
        contact_card = None
        location_card = None
        payment_card = None
        msg_type = "text"

        missing_after = self._get_missing_fields(session.order)

        # 4. Protección determinista contra confirmación sin datos mínimos (ej. faltó nombre/teléfono)
        if session.order.user_confirmed_order and missing_after:
            session.order.user_confirmed_order = False
            session.awaiting_missing_after_confirm = True
            faltantes = self._format_missing_list(missing_after)
            reply_text = (
                f"¡Casi listo! Antes de generarte el link de pago, pasame por favor *{faltantes}*."
            )
            buttons = []

        # 5. Si ya están todos los datos y el cliente confirmó (ahora o antes de pasar el dato faltante)
        elif not missing_after and (
            session.order.user_confirmed_order or session.awaiting_missing_after_confirm
        ):
            session.order.user_confirmed_order = True
            session.awaiting_missing_after_confirm = False
            pending_record = create_or_update_pending_order(
                req.session_id, session.order
            )
            session.last_order_id = pending_record["order_id"]
            payment_card = self._build_payment_card(pending_record)
            msg_type = "payment"
            buttons = []
            if not reply_text:
                reply_text = (
                    f"¡Listo! Generamos tu pedido *{pending_record['order_code']}*. "
                    "Tocá el botón de abajo para completar el pago en la nueva pestaña y pasarlo a cocina."
                )

        # 6. Si ya existía un pedido impago en esta sesión y el usuario vuelve a pedir el link
        elif session.last_order_id and any(
            kw in incoming_text.lower() for kw in ("link", "pagar", "pago")
        ):
            existing = get_order_by_id(session.last_order_id)
            if existing and existing.get("payment_status") == "pending_payment":
                payment_card = self._build_payment_card(existing)
                msg_type = "payment"
                buttons = []

        if payment_card is None:
            if buttons:
                msg_type = "interactive"
            if ai_output.show_location_card:
                location_card = self.build_location_card()
                msg_type = "location"
            if ai_output.show_contact_card:
                contact_card = self.build_contact_card()
                msg_type = "contacts"

        session.history.append(ChatHistoryItem(role="user", content=incoming_text))
        session.history.append(ChatHistoryItem(role="assistant", content=reply_text))

        return ChatResponse(
            session_id=req.session_id,
            reply_text=reply_text,
            message_type=msg_type,
            buttons=buttons,
            order_state=session.order,
            contact_card=contact_card,
            location_card=location_card,
            payment_card=payment_card,
            telemetry=telemetry,
        )


message_handler = MessageHandler()