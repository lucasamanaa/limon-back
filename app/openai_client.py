from typing import List, Tuple
from openai import OpenAI

from app.config import settings
from app.models import (
    AssistantStructuredOutput,
    ChatHistoryItem,
    OrderLead,
    SuggestedButton,
    TokenTelemetry,
)
from app.optimization import build_system_prompt
from app.safe_client import safe_openai_call
from app.token_counter import num_tokens_from_messages
from app.costs import estimate_cost

# Instancia única reutilizable para todo el backend (patrón de openai-api)
client = OpenAI(api_key=settings.OPENAI_API_KEY)


def generate_Order_assistant_turn(
    user_message: str,
    history: List[ChatHistoryItem],
    current_order: OrderLead,
    session_accumulated_tokens: int = 0,
    session_accumulated_cost: float = 0.0,
) -> Tuple[AssistantStructuredOutput, TokenTelemetry]:
    """Procesa un turno del chatbot combinando:
    1. Prefijo cacheable con reglas de negocio de CCI (optimization.py)
    2. Historial de conversación + mensaje actual (roles system, user, assistant)
    3. Parámetros controlados: temperature=0.2 para evitar alucinaciones (chatbotopenai)
    4. Structured Outputs con Pydantic (AssistantStructuredOutput)
    5. Conteo de tokens con tiktoken y estimación de costos en USD (costs.py)
    """
    model_name = settings.OPENAI_MODEL

    # 1. Construimos la lista de mensajes con roles (system -> historial -> user)
    system_content = build_system_prompt(current_order.model_dump_json(indent=2))
    messages_payload = [{"role": "system", "content": system_content}]

    # Limitamos a los últimos 12 mensajes del historial para cuidar el consumo de tokens
    for item in history[-12:]:
        messages_payload.append({"role": item.role, "content": item.content})

    messages_payload.append({"role": "user", "content": user_message})

    # 2. Estimamos los tokens de entrada con tiktoken antes de llamar a la API
    estimated_prompt_tokens = num_tokens_from_messages(
        messages_payload, model=model_name
    )

    # 3. Llamada segura a OpenAI con Structured Outputs y temperature=0.2
    def _call_openai():
        return client.beta.chat.completions.parse(
            model=model_name,
            messages=messages_payload,
            response_format=AssistantStructuredOutput,
            temperature=0.2,
            max_tokens=1500,
        )

    completion = safe_openai_call(_call_openai, retries=3)
    parsed_output: AssistantStructuredOutput = completion.choices[0].message.parsed

    # Regla determinista de seguridad: si el cliente indicó largo, ancho y espesor
    # pero falta calcular el volumen, lo calculamos en el backend con precisión exacta.
    order = parsed_output.order_state
    if (
        order.calculated_volume_m3 is None
        and order.length_m
        and order.width_m
        and order.thickness_cm
    ):
        vol = round(order.length_m * order.width_m * (order.thickness_cm / 100.0), 2)
        order.calculated_volume_m3 = vol

    # Regla determinista de bomba: planta alta/techo/losa o distancia > 15m -> requires_pump = True
    if order.is_upper_floor_or_roof is True or order.distance_exceeds_15m is True:
        order.requires_pump = True
    elif (
        order.is_upper_floor_or_roof is False
        and order.distance_exceeds_15m is False
        and order.requires_pump is None
    ):
        order.requires_pump = False

    # 4. Extraemos las métricas reales del objeto usage de OpenAI
    usage = completion.usage
    input_tokens = usage.prompt_tokens if usage else estimated_prompt_tokens
    output_tokens = usage.completion_tokens if usage else 120
    total_tokens = usage.total_tokens if usage else (input_tokens + output_tokens)

    # Verificamos cuántos tokens entraron por Prompt Caching (si OpenAI lo reporta)
    cached_tokens = 0
    if usage and getattr(usage, "prompt_tokens_details", None):
        cached_tokens = getattr(usage.prompt_tokens_details, "cached_tokens", 0) or 0

    request_cost = estimate_cost(
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        model=model_name,
        cached_tokens=cached_tokens,
    )

    telemetry = TokenTelemetry(
        prompt_tokens_estimated_tiktoken=estimated_prompt_tokens,
        input_tokens_actual=input_tokens,
        output_tokens_actual=output_tokens,
        cached_tokens=cached_tokens,
        total_tokens=total_tokens,
        request_cost_usd=request_cost,
        session_total_tokens=session_accumulated_tokens + total_tokens,
        session_total_cost_usd=round(session_accumulated_cost + request_cost, 7),
        model=model_name,
    )

    return parsed_output, telemetry