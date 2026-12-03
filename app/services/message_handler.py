from typing import Dict, List
from app.config import settings
from app.models import (
    ChatRequest,
    ChatResponse,
    ChatHistoryItem,
    OrderLead,
    SuggestedButton,
    WhatsAppContactPayload,
    WhatsAppLocationPayload,
    TokenTelemetry,
)
from app.openai_client import generate_Order_assistant_turn
from app.services.sheets_service import append_to_sheet


class SessionData:
    def __init__(self):
        self.history: List[ChatHistoryItem] = []
        self.order: OrderLead = OrderLead()
        self.total_tokens: int = 0
        self.total_cost_usd: float = 0.0


class MessageHandler:
    """Orquestador conversacional inspirado en MessageHandler y WhatsAppService
    del curso de WhatsApp Business API de Platzi, adaptado a interfaz Web.
    """

    def __init__(self):
        self.sessions: Dict[str, SessionData] = {}

    def _get_session(self, req: ChatRequest) -> SessionData:
        if req.session_id not in self.sessions:
            self.sessions[req.session_id] = SessionData()

        session = self.sessions[req.session_id]

        # Si el frontend envia historial o estado previo (util tras reinicios en Railway), sincronizamos
        if req.history and not session.history:
            session.history = list(req.history)
        if req.current_order and session.order == OrderLead():
            session.order = req.current_order

        return session

    def reset_session(self, session_id: str) -> None:
        if session_id in self.sessions:
            del self.sessions[session_id]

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
        cleaned = text.lower().strip()
        return cleaned in greetings

    def get_welcome_buttons(self) -> List[SuggestedButton]:
        return [
            SuggestedButton(id="opt_calcular", title="📐 Calcular m³ / Pedido"),
            SuggestedButton(id="opt_resistencias", title="🧱 ¿Qué hormigón uso?"),
            SuggestedButton(id="opt_bomba", title="🚛 Servicio de Bomba"),
            SuggestedButton(id="opt_ubicacion", title="📍 Horarios y Ubicación"),
        ]

    def build_contact_card(self) -> WhatsAppContactPayload:
        """Equivalente a sendContact de messageHandler.js con los datos de CCI."""
        return WhatsAppContactPayload(
            formatted_name="Asesor Comercial - CCI Hormigón Elaborado",
            company=settings.COMPANY_NAME,
            department="Ventas y Cotizaciones",
            phone=settings.CCI_PHONE_DISPLAY,
            wa_id=settings.CCI_WHATSAPP_NUMBER.replace("+", "").replace(" ", ""),
            office_hours=settings.OFFICE_HOURS,
        )

    def build_location_card(self) -> WhatsAppLocationPayload:
        """Equivalente a sendLocation de messageHandler.js."""
        return WhatsAppLocationPayload(
            latitude=settings.CCI_LATITUDE,
            longitude=settings.CCI_LONGITUDE,
            name=settings.COMPANY_NAME,
            address=settings.CCI_ADDRESS,
        )

    def _zero_telemetry(self, session: SessionData) -> TokenTelemetry:
        """Telemetría en cero cuando responde un flujo instantáneo sin gastar tokens."""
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

        # 1. Saludo inicial rápido (sin consumir tokens de OpenAI si la charla recién empieza)
        if self.is_greeting(incoming_text) and len(session.history) == 0:
            welcome_text = (
                "¡Hola! 👋 Bienvenido a *CCI Hormigón Elaborado*.\n\n"
                "Soy tu asistente virtual técnico. Puedo ayudarte a:\n"
                "• Cotizar tus *metros cúbicos (m³)* si ya tenés la cantidad definida (pedido mínimo: 1 m³).\n"
                "• Calcular los *m³* según las medidas de tu obra y recomendarte el *tipo de hormigón*.\n"
                "• Evaluar si necesitás *Servicio de Bomba* o *Laboratorio* y darte un presupuesto aproximado.\n\n"
                "¿Ya sabés cuántos m³ necesitás o preferís que los calculemos?"
            )
            buttons = [
                SuggestedButton(id="opt_ya_se_m3", title="✅ Ya sé los m³"),
                SuggestedButton(id="opt_calcular", title="📐 Calcular m³ con medidas"),
                SuggestedButton(id="opt_resistencias", title="🧱 ¿Qué hormigón uso?"),
                SuggestedButton(id="opt_ubicacion", title="📍 Horarios y Ubicación"),
            ]
            session.history.append(ChatHistoryItem(role="user", content=incoming_text))
            session.history.append(ChatHistoryItem(role="assistant", content=welcome_text))

            return ChatResponse(
                session_id=req.session_id,
                reply_text=welcome_text,
                message_type="interactive",
                buttons=buttons,
                order_state=session.order,
                telemetry=self._zero_telemetry(session),
            )

        # 2. Atajo directo de Ubicación y Horarios (sin gastar tokens)
        if button_id == "opt_ubicacion" or incoming_text.lower() in {
            "horarios",
            "ubicacion",
            "ubicación",
            "📍 horarios y ubicación",
        }:
            loc_text = (
                f"📍 Nos encontramos en *{settings.CCI_ADDRESS}*.\n\n"
                f"🕒 *Horarios de Oficina:*\n"
                f"• Lunes a Viernes de 8 a 12hs y de 15 a 18.30hs.\n"
                f"• Sábados de 8 a 12Hs.\n"
                f"Te responderemos a la brevedad.\n\n"
                f"¿Querés que calculemos los m³ para tu obra o armemos tu pedido?"
            )
            buttons = [
                SuggestedButton(id="opt_calcular", title="📐 Calcular mi obra"),
                SuggestedButton(id="opt_asesor", title="👤 Hablar con una persona"),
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

        # 3. Turno asistido por OpenAI (orientación al consumidor, cálculo m³ y armado de pedido)
        ai_output, telemetry = generate_Order_assistant_turn(
            user_message=incoming_text,
            history=session.history,
            current_order=session.order,
            session_accumulated_tokens=session.total_tokens,
            session_accumulated_cost=session.total_cost_usd,
        )

        # Actualizamos estado de la sesión
        session.order = ai_output.order_state
        session.total_tokens = telemetry.session_total_tokens
        session.total_cost_usd = telemetry.session_total_cost_usd
        session.history.append(ChatHistoryItem(role="user", content=incoming_text))
        session.history.append(
            ChatHistoryItem(role="assistant", content=ai_output.reply_text)
        )

        # Si el pedido está listo o se solicitó hablar con ventas/precios, guardamos y adjuntamos tarjeta de contacto
        contact_card = None
        location_card = None
        msg_type = "text"

        if ai_output.suggested_buttons:
            msg_type = "interactive"

        if ai_output.show_location_card:
            location_card = self.build_location_card()
            msg_type = "location"

        if ai_output.show_contact_card or session.order.ready_for_human_advisor:
            append_to_sheet(req.session_id, session.order)
            # No enviamos contact_card para no exponer datos de un vendedor específico
            contact_card = None

        return ChatResponse(
            session_id=req.session_id,
            reply_text=ai_output.reply_text,
            message_type=msg_type,
            buttons=ai_output.suggested_buttons[:4],
            order_state=session.order,
            contact_card=contact_card,
            location_card=location_card,
            telemetry=telemetry,
        )


message_handler = MessageHandler()