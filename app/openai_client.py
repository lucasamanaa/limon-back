from typing import List, Tuple
from openai import OpenAI

from app.catalog import CATALOG
from app.config import settings
from app.costs import estimate_cost
from app.models import (
    AssistantStructuredOutput,
    ChatHistoryItem,
    OrderLead,
    TokenTelemetry,
)
from app.optimization import build_system_prompt
from app.safe_client import safe_openai_call
from app.token_counter import num_tokens_from_messages

client = OpenAI(api_key=settings.OPENAI_API_KEY)


def normalize_order_prices(order: OrderLead) -> OrderLead:
    """Recalcula de forma determinista nombres, precios unitarios, subtotales y total
    desde app/catalog.py para evitar errores aritméticos del modelo.
    """
    total = 0
    valid_items = []
    for item in order.items:
        cat = CATALOG.get(item.product_id)
        if not cat:
            continue
        item.quantity = max(1, int(item.quantity or 1))
        item.product_name = cat["name"]
        item.unit_price_ars = cat["price_ars"]
        item.subtotal_ars = cat["price_ars"] * item.quantity
        total += item.subtotal_ars
        valid_items.append(item)

    order.items = valid_items
    order.total_ars = total
    return order


def generate_order_assistant_turn(
    user_message: str,
    history: List[ChatHistoryItem],
    current_order: OrderLead,
    crm_orders_snapshot: str,
    missing_fields: List[str],
    session_accumulated_tokens: int = 0,
    session_accumulated_cost: float = 0.0,
) -> Tuple[AssistantStructuredOutput, TokenTelemetry]:
    """Ejecuta un turno del asistente con Prompt Caching, Structured Outputs y cálculo determinista."""
    model_name = settings.OPENAI_MODEL

    system_content = build_system_prompt(
        current_order_json=current_order.model_dump_json(indent=2),
        crm_orders_snapshot=crm_orders_snapshot,
        missing_fields=missing_fields,
    )
    messages_payload = [{"role": "system", "content": system_content}]

    # Limitamos el historial reciente para mantener el costo bajo
    for item in history[-14:]:
        messages_payload.append({"role": item.role, "content": item.content})

    messages_payload.append({"role": "user", "content": user_message})

    estimated_prompt_tokens = num_tokens_from_messages(
        messages_payload, model=model_name
    )

    def _call_openai():
        return client.beta.chat.completions.parse(
            model=model_name,
            messages=messages_payload,
            response_format=AssistantStructuredOutput,
            temperature=0.2,
            max_tokens=2500,
        )

    completion = safe_openai_call(_call_openai, retries=3)
    parsed_output = completion.choices[0].message.parsed
    if parsed_output is None:
        fallback_text = (
            completion.choices[0].message.content
            or "Disculpá, no llegué a registrar bien ese dato. ¿Me lo repetís por favor?"
        )
        parsed_output = AssistantStructuredOutput(
            reply_text=fallback_text,
            suggested_buttons=[],
            order_state=current_order,
        )

    # Recalcular precios y total en Python de forma exacta
    parsed_output.order_state = normalize_order_prices(parsed_output.order_state)

    usage = completion.usage
    input_tokens = usage.prompt_tokens if usage else estimated_prompt_tokens
    output_tokens = usage.completion_tokens if usage else 120
    total_tokens = usage.total_tokens if usage else (input_tokens + output_tokens)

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