import asyncio
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.catalog import CATALOG
from app.config import settings
from app.models import (
    ApproveSpecialOrderRequest,
    ChatRequest,
    ChatResponse,
    RejectSpecialOrderRequest,
    UpdateOrderPriceRequest,
    UpdateOrderStatusRequest,
)
from app.services.message_handler import message_handler
from typing import Optional
from app.services.geo_service import validate_delivery_address
from app.services.orders_service import (
    approve_special_order,
    build_production_summary,
    confirm_order_payment,
    get_order_by_id,
    get_orders,
    get_pending_special_orders,
    reject_special_order,
    update_kitchen_status,
    update_order_price,
    get_calendar_report,
    get_daily_report,
)
from app.services.realtime_service import format_sse, realtime_bus

app = FastAPI(
    title="Limón y Sal Viandas - Chatbot API",
    description="Backend FastAPI + OpenAI Structured Outputs, geofencing en Puerto Madryn y aprobación en tiempo real de pedidos especiales",
    version="1.2.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_origin_regex=settings.ALLOW_ORIGIN_REGEX,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
}


class ResetSessionRequest(BaseModel):
    session_id: str = "demo-session-1"


@app.get("/")
def health_check():
    return {
        "status": "online",
        "company": settings.COMPANY_NAME,
        "address": settings.BUSINESS_ADDRESS,
        "delivery_zone": settings.DELIVERY_ZONE_DESCRIPTION,
        "model": settings.OPENAI_MODEL,
        "endpoints": {
            "catalog": "GET /api/catalog",
            "chat": "POST /api/chat",
            "reset": "POST /api/reset",
            "orders": "GET /api/orders",
            "admin_stream": "GET /api/orders/stream",
            "order_stream": "GET /api/orders/{order_id}/stream",
            "approve_special": "POST /api/orders/{order_id}/approve",
            "reject_special": "POST /api/orders/{order_id}/reject",
            "update_price": "PATCH /api/orders/{order_id}/price",
            "confirm_payment": "POST /api/orders/{order_id}/confirm-payment",
            "update_status": "PATCH /api/orders/{order_id}/status",
        },
    }


@app.get("/api/catalog")
def get_catalog():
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
        description="Si es False (default), devuelve los pedidos pagos listos para cocina; además siempre devuelve pending_special_orders.",
    )
):
    orders = get_orders(include_unpaid=include_unpaid)
    pending_special = get_pending_special_orders()
    return {
        "total": len(orders),
        "production_summary": build_production_summary(orders),
        "pending_special_orders": pending_special,
        "orders": orders,
    }


@app.get("/api/orders/stream")
async def stream_admin_orders(request: Request):
    """Stream SSE en tiempo real para el panel de cocina (/admin)."""
    sub = realtime_bus.subscribe_admin()
    _, queue = sub

    async def event_generator():
        try:
            yield format_sse({"type": "connected"})
            while True:
                if await request.is_disconnected():
                    break
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=15.0)
                    yield format_sse(event)
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
        finally:
            realtime_bus.unsubscribe_admin(sub)

    return StreamingResponse(
        event_generator(), media_type="text/event-stream", headers=SSE_HEADERS
    )


@app.get("/api/orders/{order_id}/stream")
async def stream_single_order(order_id: str, request: Request):
    """Stream SSE en tiempo real para que el chat reciba la aprobación/rechazo de Cristian al instante."""
    order = get_order_by_id(order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Pedido no encontrado")

    sub = realtime_bus.subscribe_order(order_id)
    _, queue = sub

    async def event_generator():
        try:
            # Si ya fue resuelto antes de abrir el stream, emitimos el estado actual de inmediato
            current = get_order_by_id(order_id)
            if current and current.get("approval_status") == "approved":
                yield format_sse(
                    {
                        "type": "order_approved",
                        "order": current,
                        "payment_card": message_handler.build_payment_card(
                            current
                        ).model_dump(),
                    }
                )
            elif current and current.get("approval_status") == "rejected":
                yield format_sse({"type": "order_rejected", "order": current})
            else:
                yield format_sse({"type": "connected", "order_id": order_id})

            while True:
                if await request.is_disconnected():
                    break
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=15.0)
                    yield format_sse(event)
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
        finally:
            realtime_bus.unsubscribe_order(order_id, sub)

    return StreamingResponse(
        event_generator(), media_type="text/event-stream", headers=SSE_HEADERS
    )


@app.get("/api/orders/{order_id}")
def get_order_detail(order_id: str):
    order = get_order_by_id(order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Pedido no encontrado")
    return order


@app.post("/api/orders/{order_id}/approve")
async def approve_special_order_endpoint(
    order_id: str, payload: ApproveSpecialOrderRequest
):
    """Cristian acepta un pedido especial, fija el precio y dispara el link de pago al chat en tiempo real."""
    order = approve_special_order(
        order_id=order_id,
        special_price_ars=payload.special_price_ars,
        admin_note=payload.admin_note,
    )
    if not order:
        raise HTTPException(status_code=404, detail="Pedido no encontrado")

    payment_card = message_handler.build_payment_card(order).model_dump()

    if order.get("session_id"):
        message_handler.register_special_order_decision(
            order["session_id"], order, approved=True
        )

    realtime_bus.publish_order(
        order_id,
        "order_approved",
        {"order": order, "payment_card": payment_card},
    )
    realtime_bus.publish_admin("order_approved", {"order": order})

    return {
        "status": "approved",
        "order": order,
        "payment_card": payment_card,
    }


@app.post("/api/orders/{order_id}/reject")
async def reject_special_order_endpoint(
    order_id: str, payload: RejectSpecialOrderRequest
):
    """Cristian rechaza un pedido especial y avisa al cliente en tiempo real."""
    order = reject_special_order(order_id=order_id, admin_note=payload.admin_note)
    if not order:
        raise HTTPException(status_code=404, detail="Pedido no encontrado")

    if order.get("session_id"):
        message_handler.register_special_order_decision(
            order["session_id"], order, approved=False
        )

    realtime_bus.publish_order(order_id, "order_rejected", {"order": order})
    realtime_bus.publish_admin("order_rejected", {"order": order})

    return {"status": "rejected", "order": order}


@app.patch("/api/orders/{order_id}/price")
async def update_order_price_endpoint(
    order_id: str, payload: UpdateOrderPriceRequest
):
    """Permite a Cristian ajustar el precio desde /admin y actualizar el link de pago."""
    order = update_order_price(
        order_id=order_id,
        total_ars=payload.total_ars,
        admin_note=payload.admin_note,
    )
    if not order:
        raise HTTPException(status_code=404, detail="Pedido no encontrado")

    payment_card = message_handler.build_payment_card(order).model_dump()
    realtime_bus.publish_order(
        order_id,
        "price_updated",
        {"order": order, "payment_card": payment_card},
    )
    realtime_bus.publish_admin("price_updated", {"order": order})

    return {"order": order, "payment_card": payment_card}


@app.post("/api/orders/{order_id}/confirm-payment")
async def confirm_payment_endpoint(order_id: str):
    try:
        order = confirm_order_payment(order_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if not order:
        raise HTTPException(status_code=404, detail="Pedido no encontrado")

    if order.get("session_id"):
        message_handler.register_paid_order_in_session(order["session_id"], order)

    realtime_bus.publish_order(order_id, "payment_confirmed", {"order": order})
    realtime_bus.publish_admin("payment_confirmed", {"order": order})

    return {
        "status": "payment_confirmed",
        "message": "Pago acreditado en modo demo. El pedido ya ingresó a cocina.",
        "order": order,
    }


@app.patch("/api/orders/{order_id}/status")
async def update_order_status_endpoint(
    order_id: str, payload: UpdateOrderStatusRequest
):
    order = update_kitchen_status(order_id, payload.kitchen_status)
    if not order:
        raise HTTPException(status_code=404, detail="Pedido no encontrado")

    realtime_bus.publish_admin("status_updated", {"order": order})
    return order

@app.get("/api/geo/check")
def check_delivery_address(address: str = Query(..., min_length=3)):
    """Endpoint de diagnóstico para probar cualquier dirección de Puerto Madryn contra el polígono."""
    return {
        "query": address,
        "zone_description": settings.DELIVERY_ZONE_DESCRIPTION,
        "result": validate_delivery_address(address),
    }

@app.get("/api/reports/calendar")
def calendar_report_endpoint(
    year: Optional[int] = Query(default=None, ge=2024, le=2100),
    month: Optional[int] = Query(default=None, ge=1, le=12),
):
    """Métricas diarias de todo un mes para renderizar el calendario en /admin."""
    return get_calendar_report(year=year, month=month)


@app.get("/api/reports/daily")
def daily_report_endpoint(
    date: Optional[str] = Query(
        default=None,
        pattern=r"^\d{4}-\d{2}-\d{2}$",
        description="Fecha en formato YYYY-MM-DD (hora Argentina). Si se omite, devuelve hoy.",
    )
):
    """Reporte completo de pedidos y productos vendidos en un día puntual."""
    return get_daily_report(date_str=date)