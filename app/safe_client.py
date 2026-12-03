import time
from openai import APIError, APITimeoutError, RateLimitError, AuthenticationError, BadRequestError


def safe_openai_call(callback, retries: int = 3):
    """Ejecuta una llamada a OpenAI con reintentos y backoff exponencial.

    - 429 (rate limit) y timeouts conviene reintentarlos.
    - 400 / 401 normalmente NO se arreglan reintentando (revisar request o key).
    """
    for attempt in range(retries):
        try:
            return callback()

        except (AuthenticationError, BadRequestError) as fatal_error:
            # Errores 401 (API Key invalida) o 400 (Request mal armado) no se reintentan
            print(f"[OpenAI Fatal Error] No reintentable: {fatal_error}")
            raise fatal_error

        except RateLimitError:
            wait_time = 2 ** attempt
            print(f"[OpenAI Rate Limit 429] Reintentando en {wait_time}s (intento {attempt + 1}/{retries})...")
            time.sleep(wait_time)

        except APITimeoutError:
            wait_time = 2 ** attempt
            print(f"[OpenAI Timeout] Reintentando en {wait_time}s (intento {attempt + 1}/{retries})...")
            time.sleep(wait_time)

        except APIError as error:
            wait_time = 2 ** attempt
            print(f"[OpenAI APIError] {error}. Reintentando en {wait_time}s (intento {attempt + 1}/{retries})...")
            time.sleep(wait_time)

    raise RuntimeError("No se pudo completar la llamada a OpenAI tras varios intentos.")