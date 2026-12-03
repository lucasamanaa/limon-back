import os
from dotenv import load_dotenv

load_dotenv()


class Settings:
    OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
    OPENAI_MODEL: str = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    PORT: int = int(os.getenv("PORT", "8000"))

    # Orígenes explícitos para CORS (tu dominio lucasamana.com + entornos locales)
    RAW_ORIGINS: str = os.getenv(
        "ALLOWED_ORIGINS",
        "https://lucasamana.com,https://www.lucasamana.com,https://cci.lucasamana.com,http://localhost:3000,http://localhost:5173",
    )
    ALLOWED_ORIGINS: list[str] = [
        origin.strip() for origin in RAW_ORIGINS.split(",") if origin.strip()
    ]

    # Regex que habilita cualquier subdominio tuyo y los previews dinámicos de v0 y Vercel
    ALLOW_ORIGIN_REGEX: str = (
        r"https://.*\.(lucasamana\.com|vercel\.app|v0\.dev|vusercontent\.net)"
    )

    # Datos de la empresa CCI Hormigón Elaborado
    COMPANY_NAME: str = "CCI Hormigón Elaborado"
    OFFICE_HOURS: str = (
        "Lunes a Viernes de 8 a 12hs y de 15 a 18.30hs. "
        "Sábados de 8 a 12Hs. Te responderemos a la brevedad."
    )
    CCI_WHATSAPP_NUMBER: str = os.getenv("CCI_WHATSAPP_NUMBER", "+5492804550318")
    CCI_PHONE_DISPLAY: str = os.getenv("CCI_PHONE_DISPLAY", "+54 9 280 455-0318")
    CCI_ADDRESS: str = os.getenv("CCI_ADDRESS", "Puerto Madryn, Chubut")
    CCI_LATITUDE: float = float(os.getenv("CCI_LATITUDE", "-42.7692"))
    CCI_LONGITUDE: float = float(os.getenv("CCI_LONGITUDE", "-65.0385"))


settings = Settings()