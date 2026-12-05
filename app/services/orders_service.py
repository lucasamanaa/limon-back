import json
import uuid
import calendar
from datetime import datetime, timedelta, timezone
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

AR_TZ = timezone(timedelta(hours=-3))


def _to_ar_date_str(iso_timestamp: Optional[str]) -> Optional[str]:
    if not iso_timestamp:
        return None
    try:
        dt = datetime.fromisoformat(iso_timestamp.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(AR_TZ).strftime("%Y-%m-%d")
    except Exception:
        return None


def get_calendar_report(
    year: Optional[int] = None, month: Optional[int] = None
) -> Dict[str, Any]:
    """Genera métricas agrupadas por día para un mes del calendario (hora Argentina UTC-3)."""
    now_ar = datetime.now(AR_TZ)
    target_year = year or now_ar.year
    target_month = month or now_ar.month

    _, num_days = calendar.monthrange(target_year, target_month)
    days_map: Dict[str, Dict[str, Any]] = {}
    for day in range(1, num_days + 1):
        date_key = f"{target_year:04d}-{target_month:02d}-{day:02d}"
        days_map[date_key] = {
            "date": date_key,
            "day": day,
            "orders_count": 0,          # Pedidos pagados (confirmados)
            "unpaid_count": 0,          # Pendientes de pago / aprobación
            "rejected_count": 0,
            "total_revenue_ars": 0,
            "total_units": 0,
            "delivery_count": 0,
            "pickup_count": 0,
            "special_orders_count": 0,
        }

    month_prefix = f"{target_year:04d}-{target_month:02d}-"
    for order in _read_all_orders():
        order_date = _to_ar_date_str(order.get("paid_at") or order.get("timestamp"))
        if not order_date or not order_date.startswith(month_prefix):
            continue
        bucket = days_map.get(order_date)
        if not bucket:
            continue

        payment_status = order.get("payment_status")
        if payment_status == "paid":
            bucket["orders_count"] += 1
            bucket["total_revenue_ars"] += int(order.get("total_ars", 0))
            units = sum(int(i.get("quantity", 1)) for i in order.get("items", []))
            if order.get("is_special_order"):
                units += 1
                bucket["special_orders_count"] += 1
            bucket["total_units"] += units
            if order.get("delivery_mode") == "envio":
                bucket["delivery_count"] += 1
            else:
                bucket["pickup_count"] += 1
        elif order.get("approval_status") == "rejected" or payment_status == "cancelled":
            bucket["rejected_count"] += 1
        else:
            bucket["unpaid_count"] += 1

    days_list = list(days_map.values())
    total_orders = sum(d["orders_count"] for d in days_list)
    total_revenue = sum(d["total_revenue_ars"] for d in days_list)
    active_days = sum(1 for d in days_list if d["orders_count"] > 0)

    return {
        "year": target_year,
        "month": target_month,
        "summary": {
            "total_orders": total_orders,
            "total_revenue_ars": total_revenue,
            "total_units": sum(d["total_units"] for d in days_list),
            "delivery_count": sum(d["delivery_count"] for d in days_list),
            "pickup_count": sum(d["pickup_count"] for d in days_list),
            "special_orders_count": sum(d["special_orders_count"] for d in days_list),
            "active_days": active_days,
            "avg_orders_per_active_day": round(total_orders / active_days, 1)
            if active_days
            else 0.0,
            "avg_ticket_ars": round(total_revenue / total_orders)
            if total_orders
            else 0,
        },
        "days": days_list,
    }


def get_daily_report(date_str: Optional[str] = None) -> Dict[str, Any]:
    """Reporte detallado de todos los pedidos y productos vendidos en un día puntual (YYYY-MM-DD)."""
    target_date = date_str or datetime.now(AR_TZ).strftime("%Y-%m-%d")
    day_orders: List[Dict[str, Any]] = []

    for order in _read_all_orders():
        order_date = _to_ar_date_str(order.get("paid_at") or order.get("timestamp"))
        if order_date == target_date:
            day_orders.append(order)

    day_orders.sort(key=lambda o: o.get("timestamp", ""), reverse=True)
    paid_orders = [o for o in day_orders if o.get("payment_status") == "paid"]

    items_map: Dict[str, Dict[str, Any]] = {}
    for o in paid_orders:
        for item in o.get("items", []):
            pid = item.get("product_id", item.get("product_name"))
            if pid not in items_map:
                items_map[pid] = {
                    "product_id": pid,
                    "product_name": item.get("product_name", pid),
                    "category": item.get("category", "Otros"),
                    "quantity": 0,
                    "revenue_ars": 0,
                }
            items_map[pid]["quantity"] += int(item.get("quantity", 1))
            items_map[pid]["revenue_ars"] += int(item.get("subtotal_ars", 0))

        if o.get("is_special_order"):
            key = f"especial::{o['order_code']}"
            items_map[key] = {
                "product_id": key,
                "product_name": f"Especial ({o['order_code']}): {o.get('special_order_description', '')}",
                "category": "Pedidos Especiales",
                "quantity": 1,
                "revenue_ars": int(o.get("special_price_ars") or 0),
            }

    total_revenue = sum(int(o.get("total_ars", 0)) for o in paid_orders)
    total_orders = len(paid_orders)

    return {
        "date": target_date,
        "summary": {
            "total_orders": total_orders,
            "unpaid_orders": sum(
                1
                for o in day_orders
                if o.get("payment_status") in ("pending_payment", "awaiting_approval")
            ),
            "rejected_orders": sum(
                1 for o in day_orders if o.get("approval_status") == "rejected"
            ),
            "total_revenue_ars": total_revenue,
            "avg_ticket_ars": round(total_revenue / total_orders) if total_orders else 0,
            "total_units": sum(i["quantity"] for i in items_map.values()),
            "delivery_count": sum(1 for o in paid_orders if o.get("delivery_mode") == "envio"),
            "pickup_count": sum(1 for o in paid_orders if o.get("delivery_mode") != "envio"),
            "special_orders_count": sum(1 for o in paid_orders if o.get("is_special_order")),
        },
        "items_breakdown": sorted(
            items_map.values(), key=lambda x: (-x["quantity"], x["product_name"])
        ),
        "orders": day_orders,
    }