# Precios de referencia en USD por cada 1,000,000 de tokens (1M)
MODEL_PRICING = {
    "gpt-4o-mini": {
        "input": 0.15,
        "cached_input": 0.075,
        "output": 0.60,
    },
    "gpt-4.1-mini": {
        "input": 0.40,
        "cached_input": 0.10,
        "output": 1.60,
    },
    "gpt-5-mini": {
        "input": 0.25,
        "cached_input": 0.025,
        "output": 2.00,
    },
}


def estimate_cost(
    input_tokens: int,
    output_tokens: int,
    model: str = "gpt-4o-mini",
    cached_tokens: int = 0,
) -> float:
    """Estima el costo en USD de un request a partir de los tokens consumidos."""
    pricing = MODEL_PRICING.get(model, MODEL_PRICING["gpt-4o-mini"])

    non_cached_input = max(0, input_tokens - cached_tokens)

    input_cost = (non_cached_input / 1_000_000) * pricing["input"]
    cached_cost = (cached_tokens / 1_000_000) * pricing["cached_input"]
    output_cost = (output_tokens / 1_000_000) * pricing["output"]

    return round(input_cost + cached_cost + output_cost, 7)