"""Componentes JavaScript propios de la aplicación (st.components.v2): el mapa de celdas, el buscador con
sugerencias, el botón de tema y la tabla por municipio.

Cada componente tiene su JavaScript y su CSS en esta carpeta; aquí se registran y se les pasan los datos.
"""

from collections.abc import Callable
from pathlib import Path

import streamlit as st

HERE = Path(__file__).parent


def _read(name: str) -> str:
    return (HERE / name).read_text(encoding="utf-8")


# El mapa no aísla sus estilos: MapLibre añade su CSS a la página
_cell_map = st.components.v2.component(
    "dana_cell_map", js=_read("cell_map.js"), css=_read("cell_map.css"), isolate_styles=False
)
_place_search = st.components.v2.component("dana_place_search", js=_read("place_search.js"),
                                           css=_read("place_search.css"))
_theme_toggle = st.components.v2.component("dana_theme_toggle", js=_read("theme_toggle.js"),
                                           css=_read("theme_toggle.css"))
# La tabla usa los estilos de la página (styles.css): no se aíslan
_area_table = st.components.v2.component("dana_area_table", js=_read("area_table.js"), isolate_styles=False)


def area_table(*, html: str, key: str, on_pick: Callable[[], None]):
    """Tabla del riesgo por municipio, hecha en Python (`html`), con filas pulsables (atributo data-zona). `on_pick`
    se ejecuta al pulsar una; su nombre está en st.session_state[key]["pick"]."""
    return _area_table(data={"html": html}, key=key, on_pick_change=on_pick)


def theme_toggle(*, key: str):
    """Botón para pasar de tema claro a oscuro y al revés. Guarda la elección como lo hace el menú de ajustes de
    Streamlit y recarga la página."""
    return _theme_toggle(data={}, key=key)


def cell_map(*, grid: dict, colors: dict, opacity: dict, flood_color: str, flood_opacity: float, basins: dict | None,
             streams: dict | None, dark: bool, selected: int | None, selected_basin: int | None, in_basin: bool,
             show_basins: bool, card: dict | None, view: dict, min_height: int, key: str,
             on_cell: Callable[[], None], on_details: Callable[[], None]):
    """Mapa de celdas. `basins` son las cuencas que drenan al área estudiada y `streams`, el cauce principal de cada
    una en el sentido del agua (GeoJSON, o None); se resalta el cauce de `selected_basin` y, si la celda está en esa
    cuenca (`in_basin`), también la cuenca; con `show_basins`, se muestra la capa de cuencas. Lo inundado en la DANA se
    pinta con `flood_color`. `card` es la tarjeta flotante de la celda seleccionada (o None). Con `dark`, el mapa de
    fondo se oscurece. `on_cell` se ejecuta al pulsar el mapa, antes de volver a ejecutar la página; el zone_id
    pulsado está en st.session_state[key]["cell"] (0 si se pulsa fuera de las celdas). `on_details` se ejecuta al
    pulsar "Ficha técnica" en la tarjeta."""
    data = {"grid": grid, "colors": colors, "opacity": opacity, "flood_color": flood_color,
            "flood_opacity": flood_opacity, "basins": basins, "streams": streams, "dark": dark,
            "selected": selected, "selected_basin": selected_basin, "in_basin": in_basin, "show_basins": show_basins,
            "card": card, "view": view, "min_height": min_height}
    # Alto según el contenido: el mapa se ajusta en el navegador a lo que queda de ventana
    return _cell_map(data=data, key=key, height="content", on_cell_change=on_cell, on_details_change=on_details)


def place_search(*, places: list[dict], postal_codes: list[str], label: str, placeholder: str, key: str,
                 on_place: Callable[[], None]):
    """Buscador con sugerencias. `on_place` se ejecuta al elegir una; el lugar elegido ({lat, lon, label, kind})
    está en st.session_state[key]["place"]."""
    data = {"places": places, "postal_codes": postal_codes, "label": label, "placeholder": placeholder}
    return _place_search(data=data, key=key, on_place_change=on_place)
