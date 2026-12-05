import json
import math
from typing import Dict, List, Literal, Optional, Tuple, TypedDict

import httpx
from shapely.geometry import Point, Polygon

from app.config import settings

# Polígono por defecto en orden (lng, lat) — formato estándar GeoJSON / geojson.io.
# Cubre el radio céntrico alrededor de España 187 (-42.7686, -65.0369), Puerto Madryn.
# Para ajustarlo a tus calles exactas, dibujá el perímetro en https://geojson.io
# y reemplazá esta lista (o cargalo en la variable DELIVERY_POLYGON_JSON de Railway).
DEFAULT_DELIVERY_POLYGON_COORDS: List[Tuple[float, float]] = [
    (-65.0580, -42.7540),  # Noroeste
    (-65.0250, -42.7540),  # Noreste (costa)
    (-65.0250, -42.7850),  # Sureste (costa)
    (-65.0580, -42.7850),  # Suroeste
    (-65.0580, -42.7540),  # Cierre del polígono
]

# Recuadro de búsqueda restringido a Puerto Madryn para evitar calles homónimas de otras ciudades
MADRYN_VIEWBOX = "-65.13,-42.71,-64.97,-42.84"


class GeoValidationResult(TypedDict):
    status: Literal["inside", "outside", "not_found", "error"]
    normalized_address: Optional[str]
    lat: Optional[float]
    lng: Optional[float]
    distance_km: Optional[float]


def _load_polygon() -> Polygon:
    if settings.DELIVERY_POLYGON_JSON.strip():
        try:
            raw = json.loads(settings.DELIVERY_POLYGON_JSON)
            # Soporta tanto [[lng, lat], ...] como [[[lng, lat], ...]] de GeoJSON
            coords = raw[0] if raw and isinstance(raw[0][0], list) else raw
            return Polygon([(float(p[0]), float(p[1])) for p in coords])
        except Exception as exc:
            print(f"[geo_service] Error leyendo DELIVERY_POLYGON_JSON, usando polígono por defecto: {exc}")
    return Polygon(DEFAULT_DELIVERY_POLYGON_COORDS)


DELIVERY_POLYGON: Polygon = _load_polygon()
_GEOCODE_CACHE: Dict[str, GeoValidationResult] = {}


def _haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    d_lat = math.radians(lat2 - lat1)
    d_lng = math.radians(lng2 - lng1)
    a = (
        math.sin(d_lat / 2) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(d_lng / 2) ** 2
    )
    return round(2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 2)


def validate_delivery_address(raw_address: str) -> GeoValidationResult:
    """Geocodifica una dirección en Puerto Madryn y valida si cae dentro del polígono de reparto."""
    cleaned = " ".join(raw_address.strip().split())
    cache_key = cleaned.lower()
    if cache_key in _GEOCODE_CACHE:
        return _GEOCODE_CACHE[cache_key]

    query = f"{cleaned}, Puerto Madryn, Chubut, Argentina"
    params = {
        "q": query,
        "format": "json",
        "limit": 1,
        "countrycodes": "ar",
        "viewbox": MADRYN_VIEWBOX,
        "bounded": 1,
    }
    headers = {
        "User-Agent": "LimonYSalViandasBot/1.0 (contacto@lucasamana.com)",
        "Accept-Language": "es-AR,es;q=0.9",
    }

    try:
        with httpx.Client(timeout=5.0) as client:
            res = client.get(
                "https://nominatim.openstreetmap.org/search",
                params=params,
                headers=headers,
            )
            res.raise_for_status()
            results = res.json()
    except Exception as exc:
        print(f"[geo_service] Fallo consultando Nominatim para '{cleaned}': {exc}")
        return {
            "status": "error",
            "normalized_address": None,
            "lat": None,
            "lng": None,
            "distance_km": None,
        }

    if not results:
        not_found: GeoValidationResult = {
            "status": "not_found",
            "normalized_address": None,
            "lat": None,
            "lng": None,
            "distance_km": None,
        }
        return not_found

    hit = results[0]
    lat = float(hit["lat"])
    lng = float(hit["lon"])
    point = Point(lng, lat)
    inside = DELIVERY_POLYGON.covers(point)
    dist_km = _haversine_km(
        settings.BUSINESS_LATITUDE, settings.BUSINESS_LONGITUDE, lat, lng
    )

    result: GeoValidationResult = {
        "status": "inside" if inside else "outside",
        "normalized_address": hit.get("display_name"),
        "lat": lat,
        "lng": lng,
        "distance_km": dist_km,
    }
    _GEOCODE_CACHE[cache_key] = result
    return result