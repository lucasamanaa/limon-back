from typing import List, Optional, Literal
from pydantic import BaseModel, Field

from app.catalog import ProductId


KitchenStatus = Literal[
    "pendiente_aprobacion",
    "pendiente",
    "en_preparacion",
    "listo",
    "entregado",
    "rechazado",
]
PaymentStatus = Literal["awaiting_approval", "pending_payment", "paid", "cancelled"]
ApprovalStatus = Literal["auto_approved", "pending_approval", "approved", "rejected"]


# =====================================================================
# 1. SCHEMAS PARA STRUCTURED OUTPUTS DE OPENAI (Pydantic)
# =====================================================================

class OrderItem(BaseModel):
    """Un ítem del catálogo oficial seleccionado por el cliente."""

    product_id: ProductId = Field(
        description="ID exacto del producto del catálogo oficial."
    )
    quantity: int = Field(
        default=1,
        description="Cantidad de unidades pedidas de este producto (entero >= 1).",
    )
    modifications: Optional[str] = Field(
        default=None,
        description="Aclaraciones permitidas para este ítem (ej: 'sin croutones', 'sin sal', 'poco aceite', 'aderezo aparte').",
    )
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
        description="Lista de productos del catálogo oficial en el carrito.",
    )
    is_special_order: bool = Field(
        default=False,
        description="True cuando el cliente pide una comida o vianda especial fuera del catálogo estándar que requiere aprobación y cotización de cocina (Cristian).",
    )
    special_order_description: Optional[str] = Field(
        default=None,
        description="Detalle claro y completo del pedido especial solicitado por el cliente (obligatorio si is_special_order es True).",
    )
    allergy_notes: Optional[str] = Field(
        default=None,
        description="Declaraciones alérgicas o restricciones alimentarias (ej: 'sin TACC', 'alergia a nueces', o 'Ninguna').",
    )
    delivery_mode: Optional[Literal["retiro", "envio"]] = Field(
        default=None,
        description="'retiro' si retira por España 187, o 'envio' si pide delivery a domicilio.",
    )
    delivery_address: Optional[str] = Field(
        default=None,
        description="Dirección completa de entrega en Puerto Madryn (obligatoria si delivery_mode es 'envio').",
    )
    scheduled_time: Optional[str] = Field(
        default=None,
        description="Horario deseado para retiro o entrega.",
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
        description="Subtotal en ARS de los productos del catálogo (recalculado en backend).",
    )
    user_confirmed_order: bool = Field(
        default=False,
        description="True ÚNICAMENTE cuando ya están todos los datos obligatorios y el cliente confirmó el resumen final (para pasar a pago o enviar el pedido especial a aprobación de cocina).",
    )


class SuggestedButton(BaseModel):
    id: str = Field(description="Identificador corto del botón, ej: 'ver_menu_dia'")
    title: str = Field(
        description="Texto visible en el botón (máximo 28 caracteres), ej: '🍽️ Menú del día'"
    )


class AssistantStructuredOutput(BaseModel):
    reply_text: str = Field(
        description="Respuesta conversacional, cálida, breve y clara para el cliente."
    )
    suggested_buttons: List[SuggestedButton] = Field(
        default_factory=list,
        description="Entre 0 y 4 botones rápidos. DEBE ser [] cuando se pida escribir nombre, teléfono, dirección, horario libre o detalle especial.",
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
    order_id: str
    order_code: str
    total_ars: int
    payment_status: PaymentStatus
    checkout_path: str
    checkout_url: str
    label: str = "Pagar pedido (Demo)"


class SpecialOrderCardPayload(BaseModel):
    """Tarjeta de estado en vivo mientras Cristian evalúa un pedido especial en /admin."""

    order_id: str
    order_code: str
    approval_status: ApprovalStatus
    description: str
    catalog_subtotal_ars: int = 0
    stream_path: str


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
    message_type: Literal[
        "text", "interactive", "contacts", "location", "payment", "special_order"
    ]
    buttons: List[SuggestedButton] = Field(default_factory=list)
    order_state: OrderLead
    contact_card: Optional[WhatsAppContactPayload] = None
    location_card: Optional[WhatsAppLocationPayload] = None
    payment_card: Optional[PaymentCardPayload] = None
    special_order_card: Optional[SpecialOrderCardPayload] = None
    telemetry: TokenTelemetry


class UpdateOrderStatusRequest(BaseModel):
    kitchen_status: KitchenStatus


class ApproveSpecialOrderRequest(BaseModel):
    """Payload que envía Cristian desde /admin al aceptar un pedido especial."""

    special_price_ars: int = Field(
        ...,
        ge=1,
        description="Precio en ARS que fija Cristian para el pedido especial (se suma al subtotal de extras del catálogo si hubiera).",
    )
    admin_note: Optional[str] = Field(
        default=None,
        max_length=300,
        description="Mensaje o aclaración opcional de cocina para el cliente.",
    )


class RejectSpecialOrderRequest(BaseModel):
    """Payload que envía Cristian desde /admin al rechazar un pedido especial."""

    admin_note: Optional[str] = Field(
        default=None,
        max_length=300,
        description="Motivo del rechazo para informarle al cliente.",
    )


class UpdateOrderPriceRequest(BaseModel):
    """Permite a Cristian modificar el precio total de un pedido desde /admin."""

    total_ars: int = Field(..., ge=1)
    admin_note: Optional[str] = Field(default=None, max_length=300)