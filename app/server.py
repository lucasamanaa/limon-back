from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.catalog import CATALOG
from app.config import settings
from app.models import ChatRequest, ChatResponse, UpdateOrderStatusRequest
from app.services.message_handler import message_handler
from app.services.orders_service import (
    build_production_summary,
    confirm_order_payment,
    get_order_by_id,
    get_orders,
    update_kitchen_status,
)

app = FastAPI(
    title="Limón y Sal Viandas - Chatbot API",
    description="Backend FastAPI + OpenAI Structured Outputs para toma de pedidos, pago simulado y tablero de cocina",
    version="1.0.0",
)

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
        "address": settings.BUSINESS_ADDRESS,
        "hours": settings.OFFICE_HOURS,
        "model": settings.OPENAI_MODEL,
        "endpoints": {
            "catalog": "GET /api/catalog",
            "chat": "POST /api/chat",
            "reset": "POST /api/reset",
            "orders": "GET /api/orders",
            "order_detail": "GET /api/orders/{order_id}",
            "confirm_payment": "POST /api/orders/{order_id}/confirm-payment",
            "update_status": "PATCH /api/orders/{order_id}/status",
            "docs": "GET /docs",
        },
    }


@app.get("/api/catalog")
def get_catalog():
    """Devuelve el catálogo oficial de Limón y Sal Viandas."""
    return {"items": list(CATALOG.values())}


@app.post("/api/chat", response_model=ChatResponse)
def chat_endpoint(payload: ChatRequest):
    try:
        return message_handler.handle_incoming_message(payload)
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Error al procesar el mensaje en Limón y Sal Viandas: {str(exc)}",
        )


@app.post("/api/reset")
def reset_chat_session(payload: ResetSessionRequest):
    message_handler.reset_session(payload.session_id)
    return {
        "status": "reset_ok",
        "session_id": payload.session_id,
        "message": "Sesión reiniciada.",
    }


@app.get("/api/orders")
def list_orders(
    include_unpaid: bool = Query(
        default=False,
        description="Si es False (default), devuelve únicamente los pedidos pagos listos para cocina.",
    )
):
    orders = get_orders(include_unpaid=include_unpaid)
    return {
        "total": len(orders),
        "production_summary": build_production_summary(orders),
        "orders": orders,
    }


@app.get("/api/orders/{order_id}")
def get_order_detail(order_id: str):
    order = get_order_by_id(order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Pedido no encontrado")
    return order


@app.post("/api/orders/{order_id}/confirm-payment")
def confirm_payment_endpoint(order_id: str):
    """Simula la acreditación del link de pago e ingresa el pedido a cocina."""
    order = confirm_order_payment(order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Pedido no encontrado")

    # Sincroniza la sesión en memoria si el cliente sigue en el chat
    if order.get("session_id"):
        message_handler.register_paid_order_in_session(order["session_id"], order)

    return {
        "status": "payment_confirmed",
        "message": "Pago acreditado en modo demo. El pedido ya ingresó a cocina.",
        "order": order,
    }


@app.patch("/api/orders/{order_id}/status")
def update_order_status_endpoint(
    order_id: str, payload: UpdateOrderStatusRequest
):
    """Permite al encargado de cocina avanzar el estado del pedido."""
    order = update_kitchen_status(order_id, payload.kitchen_status)
    if not order:
        raise HTTPException(status_code=404, detail="Pedido no encontrado")
    return order