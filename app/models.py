from typing import List, Optional, Literal
from pydantic import BaseModel, Field


# =====================================================================
# 1. SCHEMAS PARA STRUCTURED OUTPUTS DE OPENAI (Pydantic)
# =====================================================================

class OrderLead(BaseModel):
    """Estado acumulado del pedido de hormigón elaborado del cliente."""

    client_name: Optional[str] = Field(
        default=None, description="Nombre del cliente si ya lo indicó."
    )
    work_type: Optional[str] = Field(
        default=None,
        description="Tipo de obra (ej. contrapiso, vereda, platea, losa, techo, cochera, pileta).",
    )
    recommended_concrete: Optional[str] = Field(
        default=None,
        description="Resistencia sugerida: H-8, H-13, RDC, Horban, H-17, H-21, H-25, H-30, H-35, H-40 o H-45.",
    )
    length_m: Optional[float] = Field(
        default=None, description="Largo de la obra en metros."
    )
    width_m: Optional[float] = Field(
        default=None, description="Ancho de la obra en metros."
    )
    thickness_cm: Optional[float] = Field(
        default=None, description="Espesor de la obra en centímetros."
    )
    calculated_volume_m3: Optional[float] = Field(
        default=None,
        description="Volumen total en metros cúbicos (m3), calculado por el bot o indicado por el cliente.",
    )
    is_upper_floor_or_roof: Optional[bool] = Field(
        default=None,
        description="True si la obra es en planta alta, techo o losa elevada.",
    )
    distance_exceeds_15m: Optional[bool] = Field(
        default=None,
        description="True si el camión no puede acercarse a menos de 15 metros de la descarga.",
    )
    requires_pump: Optional[bool] = Field(
        default=None,
        description="True si se recomienda servicio de bomba (planta alta/losa/techo o distancia > 15m).",
    )
    work_location: Optional[str] = Field(
        default=None, description="Dirección o zona donde se realizará la obra."
    )
    ready_for_human_advisor: bool = Field(
        default=False,
        description="True cuando el pedido ya tiene obra, hormigón, m3 y evaluación de bomba, o si el usuario pide precios/hablar con un vendedor.",
    )


class SuggestedButton(BaseModel):
    """Botón interactivo sugerido para guiar al consumidor final."""

    id: str = Field(description="Identificador corto del botón, ej: 'obra_platea'")
    title: str = Field(
        description="Texto visible en el botón (máximo 25 caracteres), ej: 'Platea / Losa'"
    )


class AssistantStructuredOutput(BaseModel):
    """Formato estructurado que devuelve OpenAI en cada turno (Structured Outputs)."""

    reply_text: str = Field(
        description="Respuesta conversacional, clara y amable para el cliente (incluyendo presupuestos aproximados sin IVA cuando corresponda)."
    )
    suggested_buttons: List[SuggestedButton] = Field(
        default_factory=list,
        description="Entre 0 y 3 botones rápidos. DEBE ser una lista vacía [] cuando se pida el nombre o la dirección al cliente.",
    )
    order_state: OrderLead = Field(
        description="Estado actualizado de los datos recolectados para el pedido de hormigón."
    )
    show_contact_card: bool = Field(
        default=False,
        description="Mantener siempre en False (no mostrar tarjeta de vendedor, solo avisar que será contactado).",
    )
    show_location_card: bool = Field(
        default=False,
        description="True si el usuario preguntó por la ubicación o dirección de CCI.",
    )


# =====================================================================
# 2. SCHEMAS DE INTERCAMBIO CON EL FRONTEND (ESTILO WHATSAPP WEB)
# =====================================================================

class ChatHistoryItem(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    """Payload que envía el frontend en v0 al endpoint POST /api/chat."""

    session_id: str = Field(default="demo-session-1")
    message: str = Field(..., min_length=1, max_length=1500)
    button_id: Optional[str] = None
    # Soportamos enviar historial y estado desde el frontend por si el contenedor en Railway se reinicia
    history: Optional[List[ChatHistoryItem]] = None
    current_order: Optional[OrderLead] = None


class WhatsAppContactPayload(BaseModel):
    """Estructura inspirada en sendContactMessage de whatsappService.js."""

    formatted_name: str
    company: str
    department: str
    phone: str
    wa_id: str
    office_hours: str


class WhatsAppLocationPayload(BaseModel):
    """Estructura inspirada en sendLocationMessage de whatsappService.js."""

    latitude: float
    longitude: float
    name: str
    address: str


class TokenTelemetry(BaseModel):
    """Métricas de consumo de tokens y costos para mostrar en la Demo."""

    prompt_tokens_estimated_tiktoken: int
    input_tokens_actual: int
    output_tokens_actual: int
    cached_tokens: int = 0
    total_tokens: int
    request_cost_usd: float
    session_total_tokens: int
    session_total_cost_usd: float
    model: str


class ChatResponse(BaseModel):
    """Respuesta completa que consume el frontend en v0."""

    session_id: str
    reply_text: str
    message_type: Literal["text", "interactive", "contacts", "location"]
    buttons: List[SuggestedButton] = Field(default_factory=list)
    order_state: OrderLead
    contact_card: Optional[WhatsAppContactPayload] = None
    location_card: Optional[WhatsAppLocationPayload] = None
    telemetry: TokenTelemetry