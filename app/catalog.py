from typing import Dict, List, Literal, TypedDict


ProductId = Literal[
    # Menús del día (rotativos)
    "menu_1",
    "menu_2",
    # Ensaladas ($13.000)
    "ensalada_completa",
    "ensalada_caesar",
    "ensalada_arroz_yamani",
    # Sándwiches ($14.000)
    "sandwich_pollo",
    "sandwich_milanesa",
    "sandwich_ternera",
    # Tartas ($11.000)
    "tarta_pollo",
    "tarta_verdura_queso",
    "tarta_jamon_queso",
    # Cosas dulces
    "alfajor_maicena",
    "pepas_x3",
    "brownie",
    # Pan de molde ($7.000)
    "pan_multicereal",
    "pan_integral",
    # Bebidas - Línea Coca-Cola
    "coca_cola_500",
    "coca_zero_500",
    "sprite_500",
    "fanta_500",
    # Bebidas - Línea Levité
    "levite_pomelo_500",
    "levite_manzana_500",
    "levite_naranja_500",
    "levite_pera_500",
    # Bebidas - Línea Villavicencio
    "villavicencio_sin_gas_500",
    "villavicencio_con_gas_500",
    "villavicencio_saborizada_limon_500",
    "villavicencio_saborizada_pomelo_500",
    "villavicencio_saborizada_manzana_500",
]


class CatalogItem(TypedDict):
    id: str
    category: str
    name: str
    ingredients: str
    price_ars: int
    is_daily_menu: bool


CATALOG: Dict[str, CatalogItem] = {
    # --- MENÚS DEL DÍA (ajustar price_ars si corresponde) ---
    "menu_1": {
        "id": "menu_1",
        "category": "Menú del Día (Rotativo)",
        "name": "Menú 1: Carne al horno con salsa crema de verdeo y champiñones + puré cremoso",
        "ingredients": "carne al horno, salsa crema de verdeo y champiñones, puré cremoso",
        "price_ars": 12000,
        "is_daily_menu": True,
    },
    "menu_2": {
        "id": "menu_2",
        "category": "Menú del Día (Rotativo)",
        "name": "Menú 2: Suprema milanesa a la suiza con salteado de vegetales y tallarines integrales",
        "ingredients": "suprema milanesa a la suiza, salteado de vegetales, tallarines integrales",
        "price_ars": 12000,
        "is_daily_menu": True,
    },
    # --- ENSALADAS ($13.000) ---
    "ensalada_completa": {
        "id": "ensalada_completa",
        "category": "Ensaladas",
        "name": "Ensalada Completa",
        "ingredients": "lechuga, zanahoria, tomate, choclo, remolacha, chaucha, queso, huevo, brócoli y pollo",
        "price_ars": 13000,
        "is_daily_menu": False,
    },
    "ensalada_caesar": {
        "id": "ensalada_caesar",
        "category": "Ensaladas",
        "name": "Ensalada Caesar",
        "ingredients": "lechuga, croutones, pollo, queso parmesano, huevo duro, panceta crocante, nueces y aderezo",
        "price_ars": 13000,
        "is_daily_menu": False,
    },
    "ensalada_arroz_yamani": {
        "id": "ensalada_arroz_yamani",
        "category": "Ensaladas",
        "name": "Ensalada de Arroz Yamaní",
        "ingredients": "arroz yamaní, calabazas asadas, zanahoria cocida, tomate cherry, rúcula, zucchini grillados y hongos",
        "price_ars": 13000,
        "is_daily_menu": False,
    },
    # --- SÁNDWICHES ($14.000) ---
    "sandwich_pollo": {
        "id": "sandwich_pollo",
        "category": "Sándwiches",
        "name": "Sándwich de Pollo",
        "ingredients": "pollo grillado, palta, tomate cherry, rúcula y huevo duro",
        "price_ars": 14000,
        "is_daily_menu": False,
    },
    "sandwich_milanesa": {
        "id": "sandwich_milanesa",
        "category": "Sándwiches",
        "name": "Sándwich de Milanesa Completo",
        "ingredients": "milanesa de carne, lechuga, tomate, jamón, queso y huevo a la plancha",
        "price_ars": 14000,
        "is_daily_menu": False,
    },
    "sandwich_ternera": {
        "id": "sandwich_ternera",
        "category": "Sándwiches",
        "name": "Sándwich de Ternera Braseada",
        "ingredients": "ternera desmenuzada, tomate, huevo revuelto y salsa criolla",
        "price_ars": 14000,
        "is_daily_menu": False,
    },
    # --- TARTAS ($11.000) ---
    "tarta_pollo": {
        "id": "tarta_pollo",
        "category": "Tartas",
        "name": "Tarta de Pollo",
        "ingredients": "pollo, verdura y calabazas asadas",
        "price_ars": 11000,
        "is_daily_menu": False,
    },
    "tarta_verdura_queso": {
        "id": "tarta_verdura_queso",
        "category": "Tartas",
        "name": "Tarta de Verdura y Queso",
        "ingredients": "zucchini, zapallo verde, acelga, cebolla, queso y mix de semillas decorativo",
        "price_ars": 11000,
        "is_daily_menu": False,
    },
    "tarta_jamon_queso": {
        "id": "tarta_jamon_queso",
        "category": "Tartas",
        "name": "Tarta de Jamón y Queso",
        "ingredients": "jamón y queso",
        "price_ars": 11000,
        "is_daily_menu": False,
    },
    # --- COSAS DULCES ---
    "alfajor_maicena": {
        "id": "alfajor_maicena",
        "category": "Cosas Dulces",
        "name": "Alfajor de Maicena",
        "ingredients": "tapas de maicena, dulce de leche y coco rallado",
        "price_ars": 3000,
        "is_daily_menu": False,
    },
    "pepas_x3": {
        "id": "pepas_x3",
        "category": "Cosas Dulces",
        "name": "Pepas (x3 unidades)",
        "ingredients": "galletitas pepas artesanales con membrillo (porción de 3 unidades)",
        "price_ars": 4000,
        "is_daily_menu": False,
    },
    "brownie": {
        "id": "brownie",
        "category": "Cosas Dulces",
        "name": "Brownie",
        "ingredients": "porción de brownie casero de chocolate",
        "price_ars": 6000,
        "is_daily_menu": False,
    },
    # --- PAN DE MOLDE ($7.000) ---
    "pan_multicereal": {
        "id": "pan_multicereal",
        "category": "Pan de Molde",
        "name": "Pan Multicereal",
        "ingredients": "harina, salvado, avena y semillas",
        "price_ars": 7000,
        "is_daily_menu": False,
    },
    "pan_integral": {
        "id": "pan_integral",
        "category": "Pan de Molde",
        "name": "Pan Integral",
        "ingredients": "harina integral al 70%, azúcar mascabo y semillas de amapola",
        "price_ars": 7000,
        "is_daily_menu": False,
    },
    # --- BEBIDAS (ajustar price_ars si corresponde) ---
    "coca_cola_500": {
        "id": "coca_cola_500",
        "category": "Bebidas - Gaseosas Línea Coca-Cola (500 ml)",
        "name": "Coca-Cola Original 500 ml",
        "ingredients": "gaseosa 500 ml",
        "price_ars": 3000,
        "is_daily_menu": False,
    },
    "coca_zero_500": {
        "id": "coca_zero_500",
        "category": "Bebidas - Gaseosas Línea Coca-Cola (500 ml)",
        "name": "Coca-Cola Sin Azúcar (Zero) 500 ml",
        "ingredients": "gaseosa sin azúcar 500 ml",
        "price_ars": 3000,
        "is_daily_menu": False,
    },
    "sprite_500": {
        "id": "sprite_500",
        "category": "Bebidas - Gaseosas Línea Coca-Cola (500 ml)",
        "name": "Sprite 500 ml",
        "ingredients": "gaseosa lima-limón 500 ml",
        "price_ars": 3000,
        "is_daily_menu": False,
    },
    "fanta_500": {
        "id": "fanta_500",
        "category": "Bebidas - Gaseosas Línea Coca-Cola (500 ml)",
        "name": "Fanta Naranja 500 ml",
        "ingredients": "gaseosa naranja 500 ml",
        "price_ars": 3000,
        "is_daily_menu": False,
    },
    "levite_pomelo_500": {
        "id": "levite_pomelo_500",
        "category": "Bebidas - Agua Saborizada Línea Levité (500 ml)",
        "name": "Levité Pomelo 500 ml",
        "ingredients": "agua saborizada sin gas sabor pomelo 500 ml",
        "price_ars": 2800,
        "is_daily_menu": False,
    },
    "levite_manzana_500": {
        "id": "levite_manzana_500",
        "category": "Bebidas - Agua Saborizada Línea Levité (500 ml)",
        "name": "Levité Manzana 500 ml",
        "ingredients": "agua saborizada sin gas sabor manzana 500 ml",
        "price_ars": 2800,
        "is_daily_menu": False,
    },
    "levite_naranja_500": {
        "id": "levite_naranja_500",
        "category": "Bebidas - Agua Saborizada Línea Levité (500 ml)",
        "name": "Levité Naranja 500 ml",
        "ingredients": "agua saborizada sin gas sabor naranja 500 ml",
        "price_ars": 2800,
        "is_daily_menu": False,
    },
    "levite_pera_500": {
        "id": "levite_pera_500",
        "category": "Bebidas - Agua Saborizada Línea Levité (500 ml)",
        "name": "Levité Pera 500 ml",
        "ingredients": "agua saborizada sin gas sabor pera 500 ml",
        "price_ars": 2800,
        "is_daily_menu": False,
    },
    "villavicencio_sin_gas_500": {
        "id": "villavicencio_sin_gas_500",
        "category": "Bebidas - Línea Villavicencio (500 ml)",
        "name": "Agua Mineral Villavicencio Sin Gas 500 ml",
        "ingredients": "agua mineral natural sin gas 500 ml",
        "price_ars": 2500,
        "is_daily_menu": False,
    },
    "villavicencio_con_gas_500": {
        "id": "villavicencio_con_gas_500",
        "category": "Bebidas - Línea Villavicencio (500 ml)",
        "name": "Agua Mineral Villavicencio Con Gas 500 ml",
        "ingredients": "agua mineral natural con gas 500 ml",
        "price_ars": 2500,
        "is_daily_menu": False,
    },
    "villavicencio_saborizada_limon_500": {
        "id": "villavicencio_saborizada_limon_500",
        "category": "Bebidas - Línea Villavicencio (500 ml)",
        "name": "Agua Saborizada Villavicencio Limón 500 ml",
        "ingredients": "agua saborizada Villavicencio sabor limón 500 ml",
        "price_ars": 2800,
        "is_daily_menu": False,
    },
    "villavicencio_saborizada_pomelo_500": {
        "id": "villavicencio_saborizada_pomelo_500",
        "category": "Bebidas - Línea Villavicencio (500 ml)",
        "name": "Agua Saborizada Villavicencio Pomelo 500 ml",
        "ingredients": "agua saborizada Villavicencio sabor pomelo 500 ml",
        "price_ars": 2800,
        "is_daily_menu": False,
    },
    "villavicencio_saborizada_manzana_500": {
        "id": "villavicencio_saborizada_manzana_500",
        "category": "Bebidas - Línea Villavicencio (500 ml)",
        "name": "Agua Saborizada Villavicencio Manzana 500 ml",
        "ingredients": "agua saborizada Villavicencio sabor manzana 500 ml",
        "price_ars": 2800,
        "is_daily_menu": False,
    },
}


def format_ars(amount: int) -> str:
    return f"${amount:,.0f}".replace(",", ".")


def format_catalog_for_prompt() -> str:
    """Genera el texto ordenado del catálogo oficial para inyectar en el System Prompt."""
    grouped: Dict[str, List[CatalogItem]] = {}
    for item in CATALOG.values():
        grouped.setdefault(item["category"], []).append(item)

    lines: List[str] = []
    for category, items in grouped.items():
        lines.append(f"### {category}")
        for it in items:
            lines.append(
                f"- `{it['id']}` | **{it['name']}** — {format_ars(it['price_ars'])} | Ingredientes: {it['ingredients']}"
            )
        lines.append("")
    return "\n".join(lines).strip()