import tiktoken


def num_tokens_from_messages(
    messages: list[dict], model: str = "gpt-4o-mini"
) -> int:
    """Devuelve el número estimado de tokens utilizados por una lista de mensajes.
    Adaptado del notebook text_tokenization.ipynb de Platzi.
    """
    try:
        encoding = tiktoken.encoding_for_model(model)
    except KeyError:
        # Fallback seguro a o200k_base (modelos 4o/4.1/5) o cl100k_base
        try:
            encoding = tiktoken.get_encoding("o200k_base")
        except Exception:
            encoding = tiktoken.get_encoding("cl100k_base")

    tokens_per_message = 3
    tokens_per_name = 1

    num_tokens = 0
    for message in messages:
        num_tokens += tokens_per_message
        for key, value in message.items():
            if isinstance(value, str):
                num_tokens += len(encoding.encode(value))
            if key == "name":
                num_tokens += tokens_per_name

    num_tokens += 3  # Cada respuesta inicia con <|start|>assistant<|message|>
    return num_tokens