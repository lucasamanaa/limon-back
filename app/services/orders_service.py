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


def create_or_update_order(
    session_id: str, order: OrderLead
) -> Dict[str, Any]:
    """Crea o actualiza un pedido:
    - Si es estándar: entra con approval_status='auto_approved', payment_status='pending_payment'.
    - Si es pedido especial: entra con approval_status='pending_approval', payment_status='awaiting_approval'
      para que Cristian lo apruebe y fije el precio desde /admin.
    """
    orders = _read_all_orders()

    existing_idx: Optional[int] = None
    for idx, existing in enumerate(orders):
        if existing.get("session_id") == session_id and existing.get(
            "payment_status"
        ) in ("pending_payment", "awaiting_approval"):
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
            "quantity": max(1, int(item.quantity or 1)),
            "unit_price_ars": item.unit_price_ars
            or CATALOG[item.product_id]["price_ars"],
            "subtotal_ars": item.subtotal_ars
            or (CATALOG[item.product_id]["price_ars"] * max(1, int(item.quantity or 1))),
            "modifications": item.modifications or "",
        }
        for item in order.items
        if item.product_id in CATALOG
    ]

    catalog_subtotal = sum(i["subtotal_ars"] for i in serialized_items)
    is_special = bool(order.is_special_order)

    record: Dict[str, Any] = {
        "order_id": order_id,
        "order_code": order_code,
        "session_id": session_id,
        "timestamp": now_iso,
        "paid_at": None,
        "client_name": order.client_name or "Cliente sin nombre",
        "client_phone": order.client_phone or "No informado",
        "items": serialized_items,
        "is_special_order": is_special,
        "special_order_description": (order.special_order_description or "").strip()
        if is_special
        else "",
        "special_price_ars": None,
        "catalog_subtotal_ars": catalog_subtotal,
        "approval_status": "pending_approval" if is_special else "auto_approved",
        "admin_note": None,
        "allergy_notes": order.allergy_notes or "Ninguna",
        "delivery_mode": order.delivery_mode or "retiro",
        "delivery_address": (
            order.delivery_address
            if order.delivery_mode == "envio"
            else "Retiro en España 187"
        ),
        "scheduled_time": order.scheduled_time or "A coordinar",
        "total_ars": catalog_subtotal,
        "payment_status": "awaiting_approval" if is_special else "pending_payment",
        "kitchen_status": "pendiente_aprobacion" if is_special else "pendiente",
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


def approve_special_order(
    order_id: str, special_price_ars: int, admin_note: Optional[str] = None
) -> Optional[Dict[str, Any]]:
    """Cristian aprueba un pedido especial y fija el precio en ARS."""
    orders = _read_all_orders()
    for idx, order in enumerate(orders):
        if order.get("order_id") == order_id:
            catalog_subtotal = int(
                order.get(
                    "catalog_subtotal_ars",
                    sum(i.get("subtotal_ars", 0) for i in order.get("items", [])),
                )
            )
            order["approval_status"] = "approved"
            order["special_price_ars"] = int(special_price_ars)
            order["total_ars"] = catalog_subtotal + int(special_price_ars)
            order["admin_note"] = (admin_note or "").strip() or None
            if order.get("payment_status") != "paid":
                order["payment_status"] = "pending_payment"
            order["kitchen_status"] = "pendiente"
            order["approved_at"] = datetime.now(timezone.utc).isoformat()
            orders[idx] = order
            _write_all_orders(orders)
            return order
    return None


def reject_special_order(
    order_id: str, admin_note: Optional[str] = None
) -> Optional[Dict[str, Any]]:
    """Cristian rechaza un pedido especial desde /admin."""
    orders = _read_all_orders()
    for idx, order in enumerate(orders):
        if order.get("order_id") == order_id:
            order["approval_status"] = "rejected"
            order["payment_status"] = "cancelled"
            order["kitchen_status"] = "rechazado"
            order["admin_note"] = (
                (admin_note or "").strip()
                or "Por el momento no podemos preparar este pedido especial."
            )
            order["rejected_at"] = datetime.now(timezone.utc).isoformat()
            orders[idx] = order
            _write_all_orders(orders)
            return order
    return None


def update_order_price(
    order_id: str, total_ars: int, admin_note: Optional[str] = None
) -> Optional[Dict[str, Any]]:
    """Permite a Cristian editar el precio total de un pedido desde /admin antes del pago."""
    orders = _read_all_orders()
    for idx, order in enumerate(orders):
        if order.get("order_id") == order_id:
            order["total_ars"] = int(total_ars)
            if order.get("is_special_order"):
                catalog_subtotal = int(order.get("catalog_subtotal_ars", 0))
                order["special_price_ars"] = max(0, int(total_ars) - catalog_subtotal)
            if admin_note is not None:
                order["admin_note"] = admin_note.strip() or None
            orders[idx] = order
            _write_all_orders(orders)
            return order
    return None


def confirm_order_payment(order_id: str) -> Optional[Dict[str, Any]]:
    """Marca un pedido aprobado como 'paid' para que ingrese al tablero de cocina."""
    orders = _read_all_orders()
    for idx, order in enumerate(orders):
        if order.get("order_id") == order_id:
            if order.get("approval_status") in ("pending_approval", "rejected"):
                raise ValueError(
                    "El pedido especial todavía no fue aprobado por cocina."
                )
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
    orders = _read_all_orders()
    for idx, order in enumerate(orders):
        if order.get("order_id") == order_id:
            order["kitchen_status"] = new_status
            orders[idx] = order
            _write_all_orders(orders)
            return order
    return None


def get_orders(include_unpaid: bool = False) -> List[Dict[str, Any]]:
    """Devuelve pedidos para la tabla de cocina (excluye rechazados si include_unpaid=False)."""
    orders = _read_all_orders()
    if not include_unpaid:
        orders = [o for o in orders if o.get("payment_status") == "paid"]
    return sorted(orders, key=lambda o: o.get("timestamp", ""), reverse=True)


def get_pending_special_orders() -> List[Dict[str, Any]]:
    """Devuelve únicamente los pedidos especiales esperando aprobación de Cristian."""
    orders = [
        o
        for o in _read_all_orders()
        if o.get("is_special_order") and o.get("approval_status") == "pending_approval"
    ]
    return sorted(orders, key=lambda o: o.get("timestamp", ""), reverse=True)


def build_production_summary(orders: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    counts: Dict[str, Dict[str, Any]] = {}
    for order in orders:
        if order.get("payment_status") != "paid":
            continue
        if order.get("kitchen_status") in ("entregado", "rechazado"):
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

        if order.get("is_special_order") and order.get("special_order_description"):
            key = f"especial::{order['order_code']}"
            counts[key] = {
                "product_id": key,
                "product_name": f"Especial ({order['order_code']}): {order['special_order_description']}",
                "category": "Pedidos Especiales",
                "total_quantity": 1,
            }

    return sorted(
        counts.values(),
        key=lambda x: (-x["total_quantity"], x["product_name"]),
    )


def get_crm_snapshot_for_prompt(limit: int = 25) -> str:
    orders = _read_all_orders()
    if not orders:
        return "No hay pedidos registrados todavía en el sistema."

    recent = sorted(orders, key=lambda o: o.get("timestamp", ""), reverse=True)[
        :limit
    ]
    lines: List[str] = []
    for o in recent:
        parts = [
            f"{i['quantity']}x {i['product_name']}"
            + (f" ({i['modifications']})" if i.get("modifications") else "")
            for i in o.get("items", [])
        ]
        if o.get("is_special_order") and o.get("special_order_description"):
            parts.append(f"ESPECIAL: {o['special_order_description']}")
        items_desc = ", ".join(parts) or "Sin detalle"
        note_str = f" | Nota cocina: {o['admin_note']}" if o.get("admin_note") else ""
        lines.append(
            f"- Código: {o.get('order_code')} | Cliente: {o.get('client_name')} | "
            f"Tel: {o.get('client_phone')} | Aprobación: {o.get('approval_status', 'auto_approved')} | "
            f"Pago: {o.get('payment_status')} | Estado cocina: {o.get('kitchen_status')} | "
            f"Modalidad: {o.get('delivery_mode')} ({o.get('delivery_address')}) | "
            f"Horario: {o.get('scheduled_time')} | Total: {format_ars(o.get('total_ars', 0))} | "
            f"Detalle: {items_desc}{note_str}"
        )
    return "\n".join(lines)