import json
import math
import re
from typing import Dict, List, Literal, Optional, Tuple, TypedDict

import httpx
from shapely.geometry import Point, Polygon

from app.config import settings

# Polígono por defecto en orden (lng, lat) — formato GeoJSON / geojson.io.
# Podés reemplazarlo pegando tu polígono de geojson.io en la variable DELIVERY_POLYGON_JSON de Railway.
DEFAULT_DELIVERY_POLYGON_COORDS: List[Tuple[float, float]] = [
    (-65.0580, -42.7540),  # Noroeste
    (-65.0250, -42.7540),  # Noreste (costa)
    (-65.0250, -42.7850),  # Sureste (costa)
    (-65.0580, -42.7850),  # Suroeste
    (-65.0580, -42.7540),  # Cierre
]

# Límites geográficos válidos de Puerto Madryn (evita resultados de otras localidades)
MADRYN_LAT_MIN, MADRYN_LAT_MAX = -42.85, -42.70
MADRYN_LNG_MIN, MADRYN_LNG_MAX = -65.15, -64.96
MADRYN_VIEWBOX = "-65.15,-42.70,-64.96,-42.85"

GENERIC_OSM_TYPES = {
    "city",
    "town",
    "village",
    "municipality",
    "county",
    "state",
    "country",
    "administrative",
}


class GeoValidationResult(TypedDict):
    status: Literal["inside", "outside", "not_found", "error"]
    provider: Optional[str]
    normalized_address: Optional[str]
    lat: Optional[float]
    lng: Optional[float]
    distance_km: Optional[float]


def _load_polygon() -> Polygon:
    if settings.DELIVERY_POLYGON_JSON.strip():
        try:
            raw = json.loads(settings.DELIVERY_POLYGON_JSON)
            coords = raw[0] if raw and isinstance(raw[0][0], list) else raw
            return Polygon([(float(p[0]), float(p[1])) for p in coords])
        except Exception as exc:
            print(f"[geo_service] Error leyendo DELIVERY_POLYGON_JSON: {exc}")
    return Polygon(DEFAULT_DELIVERY_POLYGON_COORDS)


DELIVERY_POLYGON: Polygon = _load_polygon()
_GEOCODE_CACHE: Dict[str, GeoValidationResult] = {}


def _is_in_madryn_bounds(lat: float, lng: float) -> bool:
    return (
        MADRYN_LAT_MIN <= lat <= MADRYN_LAT_MAX
        and MADRYN_LNG_MIN <= lng <= MADRYN_LNG_MAX
    )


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


def _build_result(
    lat: float, lng: float, normalized: str, provider: str
) -> GeoValidationResult:
    inside = DELIVERY_POLYGON.covers(Point(lng, lat))
    dist_km = _haversine_km(
        settings.BUSINESS_LATITUDE, settings.BUSINESS_LONGITUDE, lat, lng
    )
    return {
        "status": "inside" if inside else "outside",
        "provider": provider,
        "normalized_address": normalized,
        "lat": lat,
        "lng": lng,
        "distance_km": dist_km,
    }


def _geocode_google(address: str) -> Optional[Tuple[float, float, str]]:
    if not settings.GOOGLE_MAPS_API_KEY.strip():
        return None
    params = {
        "address": f"{address}, Puerto Madryn, Chubut, Argentina",
        "key": settings.GOOGLE_MAPS_API_KEY.strip(),
        "language": "es",
        "region": "ar",
        "bounds": f"{MADRYN_LAT_MIN},{MADRYN_LNG_MIN}|{MADRYN_LAT_MAX},{MADRYN_LNG_MAX}",
    }
    with httpx.Client(timeout=5.0) as client:
        res = client.get(
            "https://maps.googleapis.com/maps/api/geocode/json", params=params
        )
        res.raise_for_status()
        data = res.json()

    results = data.get("results") or []
    if not results:
        return None

    hit = results[0]
    types = set(hit.get("types") or [])
    # Evitar resultados genéricos a nivel ciudad
    if "locality" in types and not (
        types & {"street_address", "premise", "route", "intersection", "point_of_interest", "establishment"}
    ):
        return None

    loc = hit["geometry"]["location"]
    lat, lng = float(loc["lat"]), float(loc["lng"])
    if not _is_in_madryn_bounds(lat, lng):
        return None
    return lat, lng, hit.get("formatted_address", address)


def _geocode_georef_ar(address: str) -> Optional[Tuple[float, float, str]]:
    """API oficial gratuita de Argentina (INDEC) con interpolación de alturas de calles."""
    # Georef funciona mejor cuando hay calle + altura (número)
    if not re.search(r"\d+", address):
        return None

    params = {
        "direccion": address,
        "provincia": "chubut",
        "departamento": "biedma",
        "max": 3,
    }
    with httpx.Client(timeout=5.0) as client:
        res = client.get(
            "https://apis.datos.gob.ar/georef/api/direcciones", params=params
        )
        res.raise_for_status()
        data = res.json()

    for hit in data.get("direcciones") or []:
        ubic = hit.get("ubicacion") or {}
        lat, lng = ubic.get("lat"), ubic.get("lon")
        if lat is None or lng is None:
            continue
        lat, lng = float(lat), float(lng)
        if _is_in_madryn_bounds(lat, lng):
            return lat, lng, hit.get("nomenclatura", address)

    return None


def _geocode_nominatim(address: str) -> Optional[Tuple[float, float, str]]:
    params = {
        "q": f"{address}, Puerto Madryn, Chubut, Argentina",
        "format": "json",
        "limit": 3,
        "countrycodes": "ar",
        "viewbox": MADRYN_VIEWBOX,
        "bounded": 1,
        "addressdetails": 1,
    }
    headers = {
        "User-Agent": "LimonYSalViandasBot/1.1 (contacto@lucasamana.com)",
        "Accept-Language": "es-AR,es;q=0.9",
    }
    with httpx.Client(timeout=5.0) as client:
        res = client.get(
            "https://nominatim.openstreetmap.org/search",
            params=params,
            headers=headers,
        )
        res.raise_for_status()
        results = res.json()

    for hit in results or []:
        if hit.get("addresstype") in GENERIC_OSM_TYPES or hit.get("class") == "boundary":
            continue
        lat, lng = float(hit["lat"]), float(hit["lon"])
        if _is_in_madryn_bounds(lat, lng):
            return lat, lng, hit.get("display_name", address)

    return None


def validate_delivery_address(raw_address: str) -> GeoValidationResult:
    """Geocodifica una dirección en Puerto Madryn y valida si cae dentro del polígono de reparto."""
    cleaned = " ".join(raw_address.strip().split())
    cache_key = re.sub(r"[.,]", "", cleaned).lower()
    if cache_key in _GEOCODE_CACHE:
        return _GEOCODE_CACHE[cache_key]

    had_provider_error = False

    providers = [
        ("google", _geocode_google),
        ("georef_ar", _geocode_georef_ar),
        ("nominatim", _geocode_nominatim),
    ]

    for provider_name, fn in providers:
        try:
            coords = fn(cleaned)
            if coords is not None:
                lat, lng, normalized = coords
                result = _build_result(lat, lng, normalized, provider_name)
                _GEOCODE_CACHE[cache_key] = result
                return result
        except Exception as exc:
            had_provider_error = True
            print(f"[geo_service:{provider_name}] Error geocodificando '{cleaned}': {exc}")

    return {
        "status": "error" if had_provider_error else "not_found",
        "provider": None,
        "normalized_address": None,
        "lat": None,
        "lng": None,
        "distance_km": None,
    }