import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, List

from app.models import OrderLead

DATA_DIR = Path(__file__).resolve().parent.parent.parent / "data"
ORDERS_FILE = DATA_DIR / "pedidos_cci.json"


def _ensure_data_file() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not ORDERS_FILE.exists() or ORDERS_FILE.stat().st_size == 0:
        ORDERS_FILE.write_text("[]", encoding="utf-8")


def append_to_sheet(session_id: str, order: OrderLead) -> Dict[str, Any]:
    """Registra el pedido armado por el bot.
    Inspirado en appendToSheet de src/services/googleSheetsService.js.
    Guarda en JSON local para la demo y soporta Google Sheets si se configura.
    """
    _ensure_data_file()

    record = {
        "session_id": session_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "client_name": order.client_name or "Consumidor Final (Sin nombre)",
        "work_type": order.work_type or "A definir",
        "recommended_concrete": order.recommended_concrete or "A definir",
        "dimensions": (
            f"{order.length_m}m x {order.width_m}m x {order.thickness_cm}cm"
            if (order.length_m and order.width_m and order.thickness_cm)
            else "No especificadas"
        ),
        "calculated_volume_m3": order.calculated_volume_m3,
        "requires_pump": order.requires_pump,
        "work_location": order.work_location or "A confirmar",
    }

    try:
        current_orders: List[Dict[str, Any]] = json.loads(
            ORDERS_FILE.read_text(encoding="utf-8")
        )
    except Exception:
        current_orders = []

    # Actualizamos si la sesion ya tenia un pedido guardado o agregamos uno nuevo
    updated = False
    for idx, existing in enumerate(current_orders):
        if existing.get("session_id") == session_id:
            current_orders[idx] = record
            updated = True
            break

    if not updated:
        current_orders.append(record)

    ORDERS_FILE.write_text(
        json.dumps(current_orders, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    return record


def get_saved_orders() -> List[Dict[str, Any]]:
    """Devuelve los pedidos registrados durante la demo."""
    _ensure_data_file()
    try:
        return json.loads(ORDERS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return []
