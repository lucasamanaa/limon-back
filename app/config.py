import os
from dotenv import load_dotenv

load_dotenv()


class Settings:
    OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
    OPENAI_MODEL: str = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    PORT: int = int(os.getenv("PORT", "8000"))

    # URL del frontend (se usa para generar el link simulado de pago en otra pestaña)
    FRONTEND_BASE_URL: str = os.getenv(
        "FRONTEND_BASE_URL", "http://localhost:3000"
    ).rstrip("/")

    # Orígenes explícitos para CORS
    RAW_ORIGINS: str = os.getenv(
        "ALLOWED_ORIGINS",
        "https://lucasamana.com,https://www.lucasamana.com,http://localhost:3000,http://localhost:5173",
    )
    ALLOWED_ORIGINS: list[str] = [
        origin.strip() for origin in RAW_ORIGINS.split(",") if origin.strip()
    ]

    ALLOW_ORIGIN_REGEX: str = (
        r"https://.*\.(lucasamana\.com|vercel\.app|v0\.dev|vusercontent\.net)"
    )

    # Datos del negocio: Limón y Sal Viandas
    COMPANY_NAME: str = "Limón y Sal Viandas"
    COMPANY_CATEGORY: str = "Viandas caseras, ensaladas, tartas, sándwiches y pastelería"
    OFFICE_HOURS: str = (
        "Modo Demo activo: podés encargar y coordinar retiro o envío en cualquier horario."
    )
    BUSINESS_WHATSAPP_NUMBER: str = os.getenv(
        "BUSINESS_WHATSAPP_NUMBER", "+5492804000000"
    )
    BUSINESS_PHONE_DISPLAY: str = os.getenv(
        "BUSINESS_PHONE_DISPLAY", "+54 9 280 400-0000"
    )
    BUSINESS_ADDRESS: str = os.getenv("BUSINESS_ADDRESS", "España 187")
    BUSINESS_LATITUDE: float = float(os.getenv("BUSINESS_LATITUDE", "-42.7692"))
    BUSINESS_LONGITUDE: float = float(os.getenv("BUSINESS_LONGITUDE", "-65.0385"))


settings = Settings()