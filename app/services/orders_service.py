import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.catalog import CATALOG, format_ars
from app.models import KitchenStatus, OrderLead

DATA_DIR = Path(__file__).resolve().parent.parent.parent / "data"
ORDERS_FILE = DATA_DIR / "pedidos_limon.json"


def _ensure_data_file() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not ORDERS_FILE.exists() or ORDERS_FILE.stat().st_size == 0:
        ORDERS_FILE.write_text("[]", encoding="utf-8")


def _read_all_orders() -> List[Dict[str, Any]]:
    _ensure_data_file()
    try:
        return json.loads(ORDERS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return []


def _write_all_orders(orders: List[Dict[str, Any]]) -> None:
    _ensure_data_file()
    ORDERS_FILE.write_text(
        json.dumps(orders, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def _generate_order_code(existing_orders: List[Dict[str, Any]]) -> str:
    next_number = 1001 + len(existing_orders)
    return f"LS-{next_number}"


def create_or_update_pending_order(
    session_id: str, order: OrderLead
) -> Dict[str, Any]:
    """Crea o actualiza un pedido en estado 'pending_payment'.
    NO entra a la vista de cocina hasta que se confirme el pago simulado.
    """
    orders = _read_all_orders()

    # Si esta sesión ya tiene un pedido pendiente (aún impago), lo actualizamos
    existing_idx: Optional[int] = None
    for idx, existing in enumerate(orders):
        if (
            existing.get("session_id") == session_id
            and existing.get("payment_status") == "pending_payment"
        ):
            existing_idx = idx
            break

    now_iso = datetime.now(timezone.utc).isoformat()
    order_id = (
        orders[existing_idx]["order_id"]
        if existing_idx is not None
        else str(uuid.uuid4())
    )
    order_code = (
        orders[existing_idx]["order_code"]
        if existing_idx is not None
        else _generate_order_code(orders)
    )

    serialized_items = [
        {
            "product_id": item.product_id,
            "product_name": item.product_name
            or CATALOG[item.product_id]["name"],
            "category": CATALOG[item.product_id]["category"],
            "quantity": item.quantity,
            "unit_price_ars": item.unit_price_ars
            or CATALOG[item.product_id]["price_ars"],
            "subtotal_ars": item.subtotal_ars
            or (CATALOG[item.product_id]["price_ars"] * item.quantity),
            "modifications": item.modifications or "",
        }
        for item in order.items
    ]

    record: Dict[str, Any] = {
        "order_id": order_id,
        "order_code": order_code,
        "session_id": session_id,
        "timestamp": now_iso,
        "paid_at": None,
        "client_name": order.client_name or "Cliente sin nombre",
        "client_phone": order.client_phone or "No informado",
        "items": serialized_items,
        "allergy_notes": order.allergy_notes or "Ninguna",
        "delivery_mode": order.delivery_mode or "retiro",
        "delivery_address": (
            order.delivery_address
            if order.delivery_mode == "envio"
            else "Retiro en España 187"
        ),
        "scheduled_time": order.scheduled_time or "A coordinar",
        "total_ars": sum(i["subtotal_ars"] for i in serialized_items),
        "payment_status": "pending_payment",
        "kitchen_status": "pendiente",
    }

    if existing_idx is not None:
        orders[existing_idx] = record
    else:
        orders.append(record)

    _write_all_orders(orders)
    return record


def get_order_by_id(order_id: str) -> Optional[Dict[str, Any]]:
    for order in _read_all_orders():
        if order.get("order_id") == order_id:
            return order
    return None


def confirm_order_payment(order_id: str) -> Optional[Dict[str, Any]]:
    """Marca un pedido como 'paid' para que ingrese al panel de cocina."""
    orders = _read_all_orders()
    for idx, order in enumerate(orders):
        if order.get("order_id") == order_id:
            if order.get("payment_status") != "paid":
                order["payment_status"] = "paid"
                order["paid_at"] = datetime.now(timezone.utc).isoformat()
                order["kitchen_status"] = "pendiente"
                orders[idx] = order
                _write_all_orders(orders)
            return order
    return None


def update_kitchen_status(
    order_id: str, new_status: KitchenStatus
) -> Optional[Dict[str, Any]]:
    """Actualiza el estado de cocina de un pedido de forma persistente."""
    orders = _read_all_orders()
    for idx, order in enumerate(orders):
        if order.get("order_id") == order_id:
            order["kitchen_status"] = new_status
            orders[idx] = order
            _write_all_orders(orders)
            return order
    return None


def get_orders(include_unpaid: bool = False) -> List[Dict[str, Any]]:
    """Por defecto devuelve solo pedidos pagados (los que cocina debe preparar)."""
    orders = _read_all_orders()
    if not include_unpaid:
        orders = [o for o in orders if o.get("payment_status") == "paid"]
    return sorted(orders, key=lambda o: o.get("timestamp", ""), reverse=True)


def build_production_summary(orders: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Agrupa las cantidades totales a preparar por producto para los pedidos activos
    (pagados y que todavía no fueron entregados).
    """
    counts: Dict[str, Dict[str, Any]] = {}
    for order in orders:
        if order.get("payment_status") != "paid":
            continue
        if order.get("kitchen_status") == "entregado":
            continue
        for item in order.get("items", []):
            pid = item.get("product_id", item.get("product_name"))
            if pid not in counts:
                counts[pid] = {
                    "product_id": pid,
                    "product_name": item.get("product_name", pid),
                    "category": item.get("category", "Otros"),
                    "total_quantity": 0,
                }
            counts[pid]["total_quantity"] += int(item.get("quantity", 1))

    return sorted(
        counts.values(),
        key=lambda x: (-x["total_quantity"], x["product_name"]),
    )


def get_crm_snapshot_for_prompt(limit: int = 25) -> str:
    """Resumen compacto de los últimos pedidos para que el chatbot pueda verificar
    reclamos o consultas de estado en tiempo real.
    """
    orders = _read_all_orders()
    if not orders:
        return "No hay pedidos registrados todavía en el sistema."

    recent = sorted(orders, key=lambda o: o.get("timestamp", ""), reverse=True)[
        :limit
    ]
    lines: List[str] = []
    for o in recent:
        items_desc = ", ".join(
            f"{i['quantity']}x {i['product_name']}"
            + (f" ({i['modifications']})" if i.get("modifications") else "")
            for i in o.get("items", [])
        )
        lines.append(
            f"- Código: {o.get('order_code')} | Cliente: {o.get('client_name')} | "
            f"Tel: {o.get('client_phone')} | Pago: {o.get('payment_status')} | "
            f"Estado cocina: {o.get('kitchen_status')} | "
            f"Modalidad: {o.get('delivery_mode')} ({o.get('delivery_address')}) | "
            f"Horario: {o.get('scheduled_time')} | Total: {format_ars(o.get('total_ars', 0))} | "
            f"Detalle: {items_desc}"
        )
    return "\n".join(lines)