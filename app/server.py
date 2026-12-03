from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.config import settings
from app.models import ChatRequest, ChatResponse
from app.services.message_handler import message_handler
from app.services.sheets_service import get_saved_orders

app = FastAPI(
    title="CCI Hormigón Elaborado - Chatbot API",
    description="Backend FastAPI + OpenAI Structured Outputs con interfaz estilo WhatsApp Business",
    version="1.0.0",
)

# Configuración de CORS para lucasamana.com, v0 de Vercel y entorno local
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_origin_regex=settings.ALLOW_ORIGIN_REGEX,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ResetSessionRequest(BaseModel):
    session_id: str = "demo-session-1"


@app.get("/")
def health_check():
    return {
        "status": "online",
        "company": settings.COMPANY_NAME,
        "office_hours": settings.OFFICE_HOURS,
        "model": settings.OPENAI_MODEL,
        "endpoints": {
            "chat": "POST /api/chat",
            "reset": "POST /api/reset",
            "orders": "GET /api/orders",
            "docs": "GET /docs",
        },
    }


@app.post("/api/chat", response_model=ChatResponse)
def chat_endpoint(payload: ChatRequest):
    """Endpoint principal que consume el frontend en v0 de Vercel."""
    try:
        return message_handler.handle_incoming_message(payload)
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Error al procesar el mensaje en el asistente de CCI: {str(exc)}",
        )


@app.post("/api/reset")
def reset_chat_session(payload: ResetSessionRequest):
    """Reinicia la conversación y el pedido acumulado para hacer una nueva prueba en la demo."""
    message_handler.reset_session(payload.session_id)
    return {
        "status": "reset_ok",
        "session_id": payload.session_id,
        "message": "Sesión reiniciada. Lista para una nueva demostración.",
    }


@app.get("/api/orders")
def list_orders():
    """Devuelve los pedidos armados y guardados durante las pruebas."""
    orders = get_saved_orders()
    return {
        "total": len(orders),
        "orders": orders,
    }