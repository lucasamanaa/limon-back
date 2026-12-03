from typing import List, Optional, Literal
from pydantic import BaseModel, Field

from app.catalog import ProductId


KitchenStatus = Literal["pendiente", "en_preparacion", "listo", "entregado"]
PaymentStatus = Literal["pending_payment", "paid"]


# =====================================================================
# 1. SCHEMAS PARA STRUCTURED OUTPUTS DE OPENAI (Pydantic)
# =====================================================================

class OrderItem(BaseModel):
    """Un ítem del catálogo seleccionado por el cliente."""

    product_id: ProductId = Field(
        description="ID exacto del producto del catálogo oficial."
    )
    quantity: int = Field(
        default=1,
        ge=1,
        description="Cantidad de unidades pedidas de este producto.",
    )
    modifications: Optional[str] = Field(
        default=None,
        description="Aclaraciones permitidas para este ítem (ej: 'sin croutones', 'sin sal', 'poco aceite', 'aderezo aparte').",
    )
    # Estos 3 campos los recalcula el backend de forma determinista desde app/catalog.py
    product_name: Optional[str] = Field(
        default=None,
        description="Nombre legible del producto.",
    )
    unit_price_ars: Optional[int] = Field(
        default=None,
        description="Precio unitario en ARS.",
    )
    subtotal_ars: Optional[int] = Field(
        default=None,
        description="Subtotal en ARS (quantity * unit_price_ars).",
    )


class OrderLead(BaseModel):
    """Estado acumulado del pedido de Limón y Sal Viandas."""

    items: List[OrderItem] = Field(
        default_factory=list,
        description="Lista de productos confirmados en el carrito del cliente.",
    )
    allergy_notes: Optional[str] = Field(
        default=None,
        description="Declaraciones alérgicas o restricciones alimentarias (ej: 'sin TACC', 'alergia a nueces', 'sin sal', o 'Ninguna').",
    )
    delivery_mode: Optional[Literal["retiro", "envio"]] = Field(
        default=None,
        description="'retiro' si retira por España 187, o 'envio' si pide delivery a domicilio.",
    )
    delivery_address: Optional[str] = Field(
        default=None,
        description="Dirección completa de entrega (obligatoria si delivery_mode es 'envio').",
    )
    scheduled_time: Optional[str] = Field(
        default=None,
        description="Horario deseado para retiro o entrega (abierto a cualquier horario en modo demo).",
    )
    client_name: Optional[str] = Field(
        default=None,
        description="Nombre del cliente.",
    )
    client_phone: Optional[str] = Field(
        default=None,
        description="Número de teléfono o WhatsApp del cliente.",
    )
    total_ars: int = Field(
        default=0,
        description="Total del pedido en pesos argentinos (ARS), recalculado en backend.",
    )
    user_confirmed_order: bool = Field(
        default=False,
        description="True ÚNICAMENTE cuando ya se recolectaron todos los datos obligatorios (ítems, alergias, modalidad, dirección si aplica, horario, nombre y teléfono) y el cliente confirmó expresamente el resumen final para pasar al pago.",
    )


class SuggestedButton(BaseModel):
    """Botón interactivo sugerido para guiar al cliente."""

    id: str = Field(description="Identificador corto del botón, ej: 'ver_menu_dia'")
    title: str = Field(
        description="Texto visible en el botón (máximo 28 caracteres), ej: '🍽️ Menú del día'"
    )


class AssistantStructuredOutput(BaseModel):
    """Formato estructurado que devuelve OpenAI en cada turno."""

    reply_text: str = Field(
        description="Respuesta conversacional, cálida, breve y clara para el cliente."
    )
    suggested_buttons: List[SuggestedButton] = Field(
        default_factory=list,
        description="Entre 0 y 4 botones rápidos. DEBE ser [] cuando se pida escribir nombre, teléfono, dirección, horario libre o aclaraciones.",
    )
    order_state: OrderLead = Field(
        description="Estado completo y actualizado del pedido."
    )
    show_location_card: bool = Field(
        default=False,
        description="True si el cliente preguntó por la dirección o ubicación del local (España 187).",
    )
    show_contact_card: bool = Field(
        default=False,
        description="True únicamente si el cliente pide hablar directamente con una persona del local.",
    )


# =====================================================================
# 2. SCHEMAS DE INTERCAMBIO CON EL FRONTEND
# =====================================================================

class ChatHistoryItem(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    session_id: str = Field(default="demo-session-1")
    message: str = Field(..., min_length=1, max_length=1500)
    button_id: Optional[str] = None
    history: Optional[List[ChatHistoryItem]] = None
    current_order: Optional[OrderLead] = None


class WhatsAppContactPayload(BaseModel):
    formatted_name: str
    company: str
    department: str
    phone: str
    wa_id: str
    office_hours: str


class WhatsAppLocationPayload(BaseModel):
    latitude: float
    longitude: float
    name: str
    address: str


class PaymentCardPayload(BaseModel):
    """Tarjeta de link de pago simulado que abre una nueva pestaña en el frontend."""

    order_id: str
    order_code: str
    total_ars: int
    payment_status: PaymentStatus
    checkout_path: str
    checkout_url: str
    label: str = "Pagar pedido (Demo)"


class TokenTelemetry(BaseModel):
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
    session_id: str
    reply_text: str
    message_type: Literal["text", "interactive", "contacts", "location", "payment"]
    buttons: List[SuggestedButton] = Field(default_factory=list)
    order_state: OrderLead
    contact_card: Optional[WhatsAppContactPayload] = None
    location_card: Optional[WhatsAppLocationPayload] = None
    payment_card: Optional[PaymentCardPayload] = None
    telemetry: TokenTelemetry


class UpdateOrderStatusRequest(BaseModel):
    kitchen_status: KitchenStatus