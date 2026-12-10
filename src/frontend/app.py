"""Frontend INUNDAI (Streamlit). Uso: streamlit run src/frontend/app.py

El mapa de celdas, el buscador con sugerencias y el botón de tema son componentes JavaScript propios
(src/frontend/components).
"""

import base64
import html
import os
import sys
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
# Sin data/ generado (p. ej. en Streamlit Community Cloud, donde no se ejecuta el pipeline) se lee la copia ligera de
# app_data/, con solo lo que la app necesita para mostrarse
if "DATA_DIR" not in os.environ and not (ROOT / "data" / "procesados").exists():
    os.environ["DATA_DIR"] = str(ROOT / "app_data")

from src.config import (  # noqa: E402
    ALTO_RECALL, CHANNEL_GROUPS, GEOLOGY_LABELS, SEARCH_POSTAL_CODES, SNCZI_COLUMN, TARGET_RECALL,
)
from src.backend import services  # noqa: E402
from src.frontend import components  # noqa: E402

# Paleta apta para daltonismo (azul-naranja-rojo); el nivel también va siempre en texto
COLORS = {"Bajo": "#2C7BB6", "Medio": "#E66101", "Alto": "#B2182B"}
# Translúcidos, para que debajo se lean las calles; Bajo, más suave, para que el mapa resalte el riesgo sin que
# parezca que faltan zonas. La leyenda usa la misma opacidad, para que sus colores sean los que se ven
OPACITY = {"Bajo": 0.3, "Medio": 0.45, "Alto": 0.55}
# Lo inundado en la DANA: en el mapa, un morado translúcido encima del riesgo; en la tabla por municipio, el color de
# su barra. Morado: no se confunde con el azul, el naranja y el rojo del riesgo (validado con la guía de visualización,
# también para daltonismo); más claro en tema oscuro para que se vea sobre el fondo. Sin grados de gravedad: la
# mayoría de lo inundado no tiene la altura del agua medida (la huella de la GVA y parte de Copernicus EMS) y saldría
# como "leve" aunque el agua pasara de 1 m, como en Paiporta
FLOOD_COLORS = {"light": "#6A3D9A", "dark": "#A58CE6"}
FLOOD_OPACITY = 0.6
# Altura del agua, solo donde se midió más de 0,5 m (calado de Copernicus EMS por satélite o medido en campo)
WATER_DEPTH = {"Moderada": "agua de 0,5 a 1 m", "Grave": "agua de más de 1 m"}
# Columna "Inundado en la DANA" de la tabla de celdas y del CSV
FLOODED_TEXT = {"No inundada": "No", "Leve": "Sí",
                **{severity: f"Sí, {depth}" for severity, depth in WATER_DEPTH.items()}}
DISCLAIMER = (
    "**Herramienta informativa: no sustituye los avisos de las autoridades.** Ante una emergencia, siga las "
    "indicaciones de Protección Civil, el 112 y ES-Alert."
)

# Vista inicial: toda el área estudiada (el mapa se encuadra en el límite de València, L'Horta Sud y L'Horta Oest).
# El centro y el zoom solo se usan si no hay recuadro: la zona cero de la DANA (Paiporta, Picanya, Sedaví...)
DEFAULT_CENTER, DEFAULT_ZOOM = (39.415, -0.410), 12
# Zoom al buscar (escala de MapLibre): un municipio, distrito o barrio se ve entero a 14; una dirección, con sus
# calles, a 15
PLACE_ZOOM, ADDRESS_ZOOM = 14, 15
# Alto mínimo del mapa: ocupa lo que queda de ventana debajo de la cabecera, como en un visor cartográfico, y no baja
# de esto en pantallas pequeñas
MAP_MIN_HEIGHT_PX = 420
M_PER_KM = 1000
# Nombres para el usuario de las variables y los modelos (pestaña del modelo)
FEATURE_LABELS = {
    "altitude_avg": "Altitud media",
    "slope_avg": "Pendiente",
    "imperviousness": "Suelo sellado",
    "dist_channel_km": "Distancia al cauce principal",
    "height_above_channel_m": "Altura sobre el cauce",
    **{group: f"Geología: {label}" for group, label in GEOLOGY_LABELS.items()},
}
MODEL_LABELS = {"logistic_regression": "Regresión logística", "random_forest": "Random Forest"}
METRIC_LABELS = {"recall": "Recall", "f1": "F1", "precision": "Precisión", "roc_auc": "ROC-AUC", "pr_auc": "PR-AUC"}

# Logo (icono de celdas con los colores del riesgo y una ola): en la pestaña del navegador y junto al nombre
LOGO = Path(__file__).resolve().parent / "assets" / "logo_icono.png"
LOGO_DATA_URI = f"data:image/png;base64,{base64.b64encode(LOGO.read_bytes()).decode('ascii')}"

# Estilos propios (cabecera, ficha técnica y tabla por municipio), en un fichero aparte; se cargan una vez por página
STYLES = (Path(__file__).resolve().parent / "styles.css").read_text(encoding="utf-8")

st.set_page_config(page_title="INUNDAI", page_icon=str(LOGO), layout="wide")



# --- Formato de los números en español (coma decimal y punto de miles) ------------------------------------------

def es(value: float, decimals: int = 0) -> str:
    """Número como se escribe en español: 29.471 o 0,72."""
    return f"{value:,.{decimals}f}".replace(",", " ").replace(".", ",").replace(" ", ".")


def pct(share: float, decimals: int = 0) -> str:
    """Fracción (0-1) como porcentaje en español: 0,236 -> '24 %'."""
    return f"{es(100 * share, decimals)} %"


# --- Datos (se cargan una vez y se comparten entre sesiones) ----------------------------------------------------

@st.cache_resource
def risk_map() -> pd.DataFrame:
    """Celdas con su predicción y lo observado en la DANA, sin geometría (el mapa la construye en el navegador).

    Se comparte entre sesiones sin copiarla en cada ejecución: no se modifica."""
    return pd.DataFrame(services.get_risk_map().drop(columns="geometry"))


@st.cache_data
def model_card() -> dict:
    return services.get_model_card()


@st.cache_resource
def map_grid() -> dict:
    return services.get_map_grid()


@st.cache_resource
def area_bounds() -> list[float]:
    """Recuadro [oeste, sur, este, norte] del área estudiada, para la vista inicial del mapa."""
    return services.get_area_bounds()


@st.cache_resource
def basins_geojson() -> dict | None:
    """Cuencas que drenan al área, para el mapa (None si no se han calculado)."""
    return services.get_basins_geojson()


@st.cache_resource
def basin_streams_geojson() -> dict | None:
    """Cauce principal de cada cuenca del mapa, en el sentido del agua (None si no se han calculado)."""
    return services.get_basin_streams_geojson()


@st.cache_resource
def places() -> list[dict]:
    """Municipios, distritos y barrios con su centro, para las sugerencias del buscador."""
    return services.list_places().to_dict("records")


def dark_theme() -> bool:
    return st.context.theme.type == "dark"


def flood_color() -> str:
    """Color de lo inundado en la DANA según el tema."""
    return FLOOD_COLORS["dark" if dark_theme() else "light"]


# --- Página -----------------------------------------------------------------------------------------------------

def main() -> None:
    """Página completa: cabecera compacta con el aviso y las pestañas Mapa (un visor: el mapa manda), Por municipio y
    Modelo y datos."""
    # Estilos de toda la página (styles.css). La cabecera es compacta para que el mapa (el producto) quede a la vista
    # al entrar: menos margen encima que el de Streamlit, título y pregunta en una sola fila y el aviso más estrecho
    st.html(f"<style>{STYLES}</style>")
    card = model_card()
    # En un contenedor con nombre, para que en el móvil el título y el botón de tema sigan en la misma fila
    title_col, theme_col = st.container(key="cabecera").columns([6, 1], vertical_alignment="center")
    title_col.markdown(
        f"<div class='inundai-title'><span class='inundai-brand'><img class='inundai-logo' src='{LOGO_DATA_URI}' "
        "alt=''><span class='inundai-name'>INUNDAI</span></span><span class='inundai-question'>¿Se inundaría tu calle "
        "en una DANA como la de 2024?</span></div>",
        unsafe_allow_html=True,
    )
    with theme_col:
        components.theme_toggle(key="tema")
    st.markdown(
        "<div class='inundai-sub'>Riesgo de inundación en celdas de 100 x 100 m de València, L'Horta Sud y L'Horta "
        "Oest, aprendido de lo que se inundó el 29 de octubre de 2024. Prototipo académico.</div>",
        unsafe_allow_html=True,
    )
    st.warning(DISCLAIMER, icon="⚠️")

    data = risk_map()
    # Con estado (key y on_change), para poder volver a la pestaña Mapa al pulsar un municipio en Por municipio
    tab_map, tab_table, tab_model = st.tabs(["Mapa", "Por municipio", "Modelo y datos"], key="pestana",
                                            on_change="rerun")
    with tab_map:
        search_box()
        map_and_detail(data, card)
    with tab_table:
        zones_table()
    with tab_model:
        model_tab(card)


# --- Pestaña Mapa: buscador, mapa, leyenda y ficha de la celda --------------------------------------------------

def component_event(key: str, event: str):
    """Último valor que un componente JavaScript ha enviado para ese evento (o None)."""
    state = st.session_state.get(key)
    return state.get(event) if state is not None else None


def on_place() -> None:
    """Lugar elegido en el buscador: centra el mapa en él y selecciona su celda, antes de volver a dibujar la página."""
    place = component_event("buscador", "place")
    if not place:
        return
    is_own_place = place["kind"] == "place"
    zone = services.find_zone(place["lat"], place["lon"])
    st.session_state.update(
        center=(place["lat"], place["lon"]), zoom=PLACE_ZOOM if is_own_place else ADDRESS_ZOOM,
        zone=zone,
        # El mapa solo se mueve cuando cambia view_id: al buscar, no al pulsar una celda
        view_id=st.session_state.get("view_id", 0) + 1, view_bounds=None,
        # Un municipio o barrio puede tener el centro en un hueco sin celdas (un arrozal): solo se avisa de las
        # direcciones fuera del área
        search_outside=zone is None and not is_own_place,
    )


def search_box() -> None:
    """Buscador encima del mapa (también visible en el móvil) con sugerencias mientras se escribe: municipios,
    distritos y barrios propios, y calles y direcciones de CartoCiudad. Al elegir una, el mapa se centra en ella."""
    search_col, rain_col = st.columns([5, 1], vertical_alignment="center")
    with search_col:
        components.place_search(
            places=places(), postal_codes=SEARCH_POSTAL_CODES, label="Buscar dirección, calle, barrio o municipio",
            placeholder="Busca tu calle, barrio o municipio (ej.: Plaza del Ayuntamiento, Paiporta)", key="buscador",
            on_place=on_place,
        )
    with rain_col:
        rain_box()
    if st.session_state.get("search_outside"):
        st.warning("No se ha encontrado esa ubicación dentro del área estudiada.")


def on_cell() -> None:
    """Celda pulsada en el mapa (0 si fuera de las celdas), antes de volver a ejecutar el fragmento: así la ficha y la
    celda marcada coinciden en la misma pasada."""
    zone = component_event("mapa", "cell")
    st.session_state.zone = int(zone) if zone else None


def on_details() -> None:
    """Botón "Ver ficha técnica" de la tarjeta del mapa: la ficha se abre en una ventana en esta misma pasada."""
    st.session_state.show_details = True


@st.fragment
def map_and_detail(data, card: dict) -> None:
    """El mapa a todo el ancho, con la leyenda y la tarjeta de la celda pulsada flotando encima (en lenguaje llano,
    sin cifras); desde la tarjeta se abre, en una ventana, la ficha técnica con los números. Es un fragmento: al pulsar
    una celda solo se vuelve a ejecutar esta parte, no la página entera, y la respuesta es mucho más rápida."""
    zone_id = st.session_state.get("zone")
    selected = data[data["zone_id"] == zone_id]
    row = selected.iloc[0] if not selected.empty else None
    selected_basin = None if row is None or pd.isna(row["basin_id"]) else int(row["basin_id"])
    components.cell_map(
        grid=map_grid(), colors=COLORS, opacity=OPACITY, flood_color=flood_color(),
        flood_opacity=FLOOD_OPACITY, basins=basins_geojson(),
        streams=basin_streams_geojson(),
        dark=dark_theme(), selected=zone_id, selected_basin=selected_basin,
        in_basin=row is not None and row["drain_kind"] == "cauce",
        show_basins=st.session_state.get("show_basins", False),
        card=None if row is None else cell_card(row),
        view={"id": st.session_state.get("view_id", 0),
              "center": list(st.session_state.get("center", DEFAULT_CENTER)),
              "zoom": st.session_state.get("zoom", DEFAULT_ZOOM),
              # Sin búsqueda ni cuenca pedida, el mapa encuadra toda el área
              "bounds": st.session_state.get("view_bounds", area_bounds())},
        min_height=MAP_MIN_HEIGHT_PX, key="mapa", on_cell=on_cell, on_details=on_details,
    )
    if row is None:
        if zone_id:
            st.info("Esa ubicación está fuera del área estudiada (València, L'Horta Sud y L'Horta Oest).")
        return
    if st.session_state.pop("show_details", False):
        technical_sheet(zone_id, row, card, data)


@st.dialog("Ficha técnica", width="large")
def technical_sheet(zone_id: int, row: pd.Series, card: dict, data: pd.DataFrame) -> None:
    """Ventana con las cifras de la celda, por bloques: indicadores, probabilidad frente a los umbrales, terreno
    comparado con el resto del área, de dónde viene el agua y mapas oficiales. Se cierra con la x o con Esc y el mapa
    sigue donde estaba."""
    st.html(sheet_header(row) + sheet_indicators(zone_id, row) + probability_bar(row, card))
    water_col, terrain_col = st.columns([2, 3], gap="large")
    with terrain_col:
        st.html(terrain_cards(row, data) + official_maps_chips(row))
    with water_col:
        water_origin(row)


# Una frase por nivel para la tarjeta del mapa: qué significa, sin números
LEVEL_SUMMARY = {
    "Alto": "Mucha probabilidad de inundarse en un episodio como la DANA de 2024.",
    "Medio": "Probabilidad moderada de inundarse en un episodio como la DANA de 2024.",
    "Bajo": "Poca probabilidad de inundarse por desbordamiento. Bajo no significa sin riesgo: el modelo no "
            "tiene en cuenta la lluvia local ni el alcantarillado.",
}


def where_text(row: pd.Series) -> str:
    """Dónde está la celda, además de su nombre: el distrito y el municipio, si no son el propio nombre."""
    where = [f"Distrito {row['district']}" if pd.notna(row["district"]) else None,
             row["municipality"] if row["municipality"] != row["place"] else None]
    return ", ".join(part for part in where if part)


def capitalized(name: str) -> str:
    """Nombre de un cauce al principio de una línea: "rambla del Poyo" -> "Rambla del Poyo"."""
    return name[:1].upper() + name[1:]


def cell_card(row: pd.Series) -> dict:
    """Lo que dice la tarjeta flotante de la celda: lugar, nivel con su color, qué significa y dos datos con icono,
    si se inundó en la DANA y a qué cauce va a parar su agua (o el más cercano, en el llano)."""
    level = str(row["risk_level"])
    flooded = row["observed"] != "No inundada"
    facts = [{"icon": "flood" if flooded else "dry", "label": "En la DANA de 2024",
              "text": "Se inundó" if flooded else "No se inundó"}]
    if pd.notna(row.get("basin_name")):
        # Solo si su agua llega a un cauce; en el llano o junto al mar, es el cauce principal más cercano, el que puede
        # desbordarse hasta aquí (la celda no está en su cuenca)
        label = "Según el relieve, su agua va a" if row["drain_kind"] == "cauce" else "Cauce más cercano"
        facts.append({"icon": "water", "label": label, "text": capitalized(row["basin_name"])})
    return {"place": row["place"], "where": where_text(row), "level": level, "color": COLORS[level],
            "summary": LEVEL_SUMMARY[level], "facts": facts}


def rain_box() -> None:
    """Botón "¿Y la lluvia?" junto al buscador: es la pregunta que todos se hacen. Al pulsarlo, por qué el mapa no usa
    la
    lluvia (la que desborda los barrancos cae en su cuenca alta) y dónde mirar si hoy hay peligro."""
    with st.popover("¿Y la lluvia?", icon=":material/rainy:", width="stretch"):
        st.markdown(
            "**El mapa no usa la lluvia, y es a propósito.**\n\n- En la DANA de 2024, el agua que inundó L'Horta Sud "
            "**bajó por los barrancos desde su cuenca alta**: en Turís cayeron 772 mm en 24 horas (AEMET).\n- Si un "
            "barranco se desborda depende de la lluvia en toda su cuenca; hasta dónde llega el agua depende del "
            "terreno, y eso es lo que aprende el modelo.\n- Con una sola DANA no se puede aprender cuánta lluvia hace "
            "falta para inundar: por eso el mapa no cambia con la previsión.\n\n**¿Hay peligro hoy?** Consulta los "
            "[avisos de AEMET](https://www.aemet.es/es/eltiempo/prediccion/avisos), los [caudales del SAIH del "
            "Júcar](https://saih.chj.es) y el [112](https://www.112cv.gva.es)."
        )


def show_basin(bbox: list[float]) -> None:
    """Botón "Ver la cuenca en el mapa" (o "Ver el cauce", en el llano): muestra la capa de cuencas y encuadra el
    recuadro indicado."""
    st.session_state.update(show_basins=True, view_bounds=bbox, view_id=st.session_state.get("view_id", 0) + 1)


def union_bounds(a: list[float], b: list[float]) -> list[float]:
    """Recuadro que contiene los dos."""
    return [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]


# Por debajo de esta superficie (km2), la que drena al punto del cauce al que llega la celda no se da: el cauce se
# dibuja sobre el terreno a 25 m y el agua de algunas celdas lo toca por un píxel de su orilla, que apenas recoge agua
# (saldría "0 km2" en la rambla del Poyo, que allí recoge más de 300)
MIN_DRAIN_KM2 = 1
# En el llano, solo se dice que el desbordamiento del cauce más cercano puede llegar a la celda si está a menos de esto
# (km): más lejos, el terreno de en medio decide y no se puede afirmar
NEAR_CHANNEL_KM = 2


def water_origin(row: pd.Series) -> None:
    """De dónde viene el agua que puede llegar a la celda: el cauce al que va su agua y la cuenca de ese cauce, donde
    cae la lluvia que lo desborda. Es contexto calculado con el terreno: el modelo no lo usa."""
    if pd.isna(row.get("basin_id")):
        return
    name = row["basin_name"]
    st.html("<div class='inundai-section'>¿De dónde viene el agua?</div>")
    in_basin = row["drain_kind"] == "cauce"
    if in_basin and row["drain_area_km2"] >= MIN_DRAIN_KM2:
        text = (f"Según el relieve, el agua de esta celda va a parar a **{name}**, que en ese punto recoge la lluvia "
                f"de **{es(row['drain_area_km2'])} km2**.")
    elif in_basin:
        text = f"Según el relieve, el agua de esta celda va a parar a **{name}**."
    else:
        where = "va directamente al mar" if row["drain_kind"] == "mar" else (
            "se queda en el llano y va hacia la Albufera o el mar por acequias y alcantarillado")
        reach = (": si se desborda, su agua puede llegar hasta aquí" if row["dist_channel_km"] <= NEAR_CHANNEL_KM
                 else ", lejos de esta celda")
        text = (f"Según el relieve, el agua que cae en esta celda {where}, sin pasar por un barranco. El cauce "
                f"principal más cercano es **{name}**, a {es(row['dist_channel_km'] * M_PER_KM)} m{reach}.")
    if row["basin_complete"]:
        towns = " y ".join(row["basin_towns"].rsplit(", ", 1))
        text += f" Su cuenca mide **{es(row['basin_area_km2'])} km2** y empieza en {towns}."
    else:
        text += " Su cuenca es mayor que todo el terreno estudiado: no se puede medir entera."
    nearest = CHANNEL_GROUPS.get(row["channel_name"], row["channel_name"])
    if in_basin and pd.notna(nearest) and nearest != name:
        # El agua sigue la pendiente, no la distancia: en Manises, el Turia está a 1 km pero 37 m más abajo, tras el
        # escarpe, y el casco vierte hacia el Pozalet. La distancia del terreno de la ficha es al más cercano
        distance = es(row["dist_channel_km"] * M_PER_KM)
        text += (f" El cauce principal más cercano es otro, **{nearest}**, a {distance} m, pero la pendiente del "
                 f"terreno lleva el agua hacia {name}.")
    st.markdown(text)
    st.info(
        "**La cuenca** es todo el terreno cuya lluvia acaba bajando por un mismo cauce, como un embudo. Si llueve "
        "fuerte en cualquier punto de ella, el cauce puede crecer y desbordarse aunque aquí no llueva: en la DANA de "
        "2024 cayeron más de 700 mm en Turís, a más de 20 km de Paiporta. Por eso conviene seguir los avisos de lluvia "
        "de toda la cuenca, no solo los de tu municipio.",
        icon=":material/water_drop:",
    )
    basin = next((f for f in (basins_geojson() or {}).get("features", []) if f["properties"]["id"] == row["basin_id"]),
                 None)
    # Dentro de la ventana de la ficha: al pulsar, se cierra la ventana y el mapa encuadra la cuenca. En el llano, la
    # celda no está en esa cuenca: el mapa resalta solo el cauce y encuadra la cuenca y la celda
    label = "Ver la cuenca en el mapa" if in_basin else "Ver el cauce en el mapa"
    if basin and st.button(label, key="ver_cuenca", icon=":material/map:"):
        bbox = basin["properties"]["bbox"]
        show_basin(bbox if in_basin else union_bounds(bbox, services.get_zone_bounds(int(row["zone_id"]))))
        st.rerun()
    st.caption("Calculado con el relieve (MDT05 del IGN y Copernicus DEM, a 25 m) y los cauces del IGN, y comparado "
               "con las cuencas oficiales del MITECO. No ve las obras de drenaje de autovías y canales ni el "
               "alcantarillado: junto a ellas, el agua puede ir por otro lado. Es contexto: el modelo no lo usa.")


# --- Ficha técnica (ventana) ------------------------------------------------------------------------------------



def sheet_header(row: pd.Series) -> str:
    """Lugar, dónde está y su nivel de riesgo con su color."""
    level = str(row["risk_level"])
    where = f"<span class='inundai-sheet-where'>{html.escape(where_text(row))}</span>" if where_text(row) else ""
    place = html.escape(row["place"])
    return (f"<div class='inundai-sheet-head'><span class='inundai-sheet-place'>{place}</span>{where}"
            f"<span class='inundai-badge' style='background:{COLORS[level]}'>Riesgo {level.lower()}</span></div>")


def kpi(label: str, value: str, note: str, color: str = "rgba(128, 128, 128, 0.3)") -> str:
    """Un indicador en su tarjeta: nombre, valor grande y una nota; el borde izquierdo lleva el color indicado."""
    return (f"<div class='inundai-kpi' style='border-left-color:{color}'><div class='inundai-kpi-label'>{label}</div>"
            f"<div class='inundai-kpi-value'>{value}</div><div class='inundai-kpi-note'>{note}</div></div>")


def sheet_indicators(zone_id: int, row: pd.Series) -> str:
    """Cuatro indicadores: riesgo, probabilidad, lo inundado en la DANA y la posición frente al resto del área."""
    level = str(row["risk_level"])
    history = services.get_zone_history(zone_id)
    if history.empty:
        flooded = kpi("Inundada en la DANA de 2024", "No", "Ni el satélite ni la huella de la GVA la marcan")
    else:
        event = history.iloc[0]
        depth = f"; {WATER_DEPTH[event.severity]}" if event.severity in WATER_DEPTH else ""
        flooded = kpi("Inundada en la DANA de 2024", "Sí",
                      f"En el {pct(event.flooded_fraction)} de la celda{depth}. Fuente: {html.escape(event.source)}",
                      flood_color())
    return ("<div class='inundai-kpis'>"
            + kpi("Riesgo estimado", level, "En un episodio como la DANA de 2024", COLORS[level])
            + kpi("Probabilidad de inundarse", pct(row["risk_probability"]), "Estimada por el modelo, calibrada")
            + flooded
            + kpi("Frente al resto del área", f"{row['risk_percentile']} %",
                  "De las celdas tienen menos riesgo que esta")
            + "</div>")


def probability_bar(row: pd.Series, card: dict) -> str:
    """Barra de 0 a 100 % con los tramos Bajo, Medio y Alto según los umbrales del modelo y una marca en la celda."""
    medio, alto = card["thresholds"]["medio"], card["thresholds"]["alto"]
    probability = row["risk_probability"]
    spans = [("Bajo", 0, medio), ("Medio", medio, alto), ("Alto", alto, 1)]
    bar = "".join(f"<div style='width:{100 * (end - start):.1f}%;background:{COLORS[level]};opacity:0.85'></div>"
                  for level, start, end in spans)
    scale = "".join(f"<div style='width:{100 * (end - start):.1f}%'>{level}"
                    f"<span class='inundai-prob-from'> (desde {pct(start)})</span></div>"
                    for level, start, end in spans)
    title = "Dónde cae esta celda entre los tres niveles"
    # Qué significa cada nivel, en una frase, justo debajo de la barra donde se ven los tres
    meaning = ("Alto reúne las celdas de mayor probabilidad, que juntas concentran la mitad "
               f"({pct(ALTO_RECALL)}) de lo que se inundó en la DANA; Medio y Alto, el {pct(TARGET_RECALL)}. Los "
               "niveles son relativos al área estudiada.")
    return (f"<div class='inundai-prob'><div class='inundai-prob-title'>{title}</div>"
            f"<div class='inundai-prob-bar'>{bar}<div class='inundai-prob-mark' style='left:{100 * probability:.1f}%'>"
            f"{pct(probability)}</div></div><div class='inundai-prob-scale'>{scale}</div>"
            f"<div class='inundai-note'>{meaning}</div></div>")


# Variables del terreno en la ficha: nombre, columna, unidad, decimales, cómo se compara con el resto del área (True:
# se cuenta qué parte de las celdas tiene un valor mayor, porque cuanto más bajo, más riesgo) y la frase, con las de
# los extremos (cuando la comparación daría "que el 0 %" o "que el 100 %")
TERRAIN_TILES = [
    ("Altura sobre el cauce", "height_above_channel_m", "m", 1, True,
     ("más baja que el {} % de las celdas", "de las más altas sobre su cauce", "de las más bajas sobre su cauce")),
    ("Distancia al cauce principal", "dist_channel_m", "m", 0, True,
     ("más cerca que el {} % de las celdas", "de las más lejanas de un cauce", "de las más cercanas a un cauce")),
    ("Altitud media", "altitude_avg", "m", 1, True,
     ("más baja que el {} % de las celdas", "de las más altas del área", "de las más bajas del área")),
    ("Pendiente", "slope_avg", "%", 1, True,
     ("más llana que el {} % de las celdas", "de las más empinadas del área", "de las más llanas del área")),
    ("Suelo sellado", "imperviousness", "%", 0, False,
     ("más sellada que el {} % de las celdas", "de las menos selladas del área", "de las más selladas del área")),
]


def terrain_note(share: float, notes: tuple[str, str, str]) -> str:
    """Frase de la comparación con el resto del área; en los extremos, sin "que el 0 %" ni "que el 100 %"."""
    middle, lowest, highest = notes
    rounded = round(100 * share)
    return lowest if rounded == 0 else highest if rounded == 100 else middle.format(rounded)


def terrain_cards(row: pd.Series, data: pd.DataFrame) -> str:
    """El terreno de la celda (lo que usa el modelo), una tarjeta por variable, comparada con el resto del área."""
    values = data.assign(dist_channel_m=data["dist_channel_km"] * M_PER_KM)
    zone = row.copy()
    zone["dist_channel_m"] = zone["dist_channel_km"] * M_PER_KM
    tiles = []
    for label, column, unit, decimals, lower_is_riskier, notes in TERRAIN_TILES:
        share = (values[column] > zone[column]).mean() if lower_is_riskier else (values[column] < zone[column]).mean()
        tiles.append(f"<div class='inundai-tile'><div class='inundai-tile-label'>{label}</div>"
                     f"<div class='inundai-tile-value'>{es(zone[column], decimals)} {unit}</div>"
                     f"<div class='inundai-tile-note'>{terrain_note(share, notes)}</div></div>")
    # "otros": ninguno de los grupos que usa el modelo ocupa la mitad de la celda (config.GEOLOGY_DOMINANT_MIN_FRACTION)
    mixed = zone["geology"] == "otros"
    geology = "Mixta u otra" if mixed else str(zone["geology"]).capitalize()
    geology_note = ("Ningún tipo de los que usa el modelo ocupa la mitad de la celda (IGME)" if mixed
                    else "Tipo de suelo dominante (IGME)")
    tiles.append(f"<div class='inundai-tile'><div class='inundai-tile-label'>Geología</div>"
                 f"<div class='inundai-tile-value'>{html.escape(geology)}</div>"
                 f"<div class='inundai-tile-note'>{geology_note}</div></div>")
    return ("<div class='inundai-section'>Terreno de la celda</div><div class='inundai-terrain'>" + "".join(tiles)
            + "</div><div class='inundai-note'>Es lo que usa el modelo. La altura sobre el cauce es cuánto está la "
              "celda por encima del cauce, el mar o la Albufera al que va su agua: cuanto más baja, más fácil que el "
              "agua desbordada llegue a ella.</div>")


def official_maps_chips(row: pd.Series) -> str:
    """Si la celda está dentro de los mapas oficiales de peligrosidad (solo referencia: el modelo no los usa)."""
    level = row["patricova_level"]
    patricova = f"PATRICOVA: nivel {level} de 6" if level else "PATRICOVA: fuera"
    snczi = "SNCZI 500 años: dentro" if row[SNCZI_COLUMN] else "SNCZI 500 años: fuera"
    chips = "".join(f"<span class='inundai-chip{' inundai-chip-in' if inside else ''}'>{text}</span>"
                    for text, inside in ((patricova, bool(level)), (snczi, bool(row[SNCZI_COLUMN]))))
    return ("<div class='inundai-section' style='margin-top:18px'>Mapas oficiales de peligrosidad</div>"
            f"<div class='inundai-chips'>{chips}</div><div class='inundai-note'>Solo como referencia: el modelo no los "
            "usa. En PATRICOVA, el nivel 1 es el más peligroso.</div>")


# --- Pestaña Por municipio --------------------------------------------------------------------------------------------

# Columnas de la tabla de zonas y su nombre para el usuario (el CSV añade el código y el percentil de cada celda)
TABLE_COLUMNS = {
    "municipality": "Municipio", "place": "Barrio / municipio", "risk_level": "Riesgo",
    "probability_pct": "Probabilidad (%)", "observed": "Inundado en la DANA",
    "height_above_channel_m": "Altura sobre el cauce (m)", "dist_channel_m": "Distancia al cauce (m)",
    "altitude_avg": "Altitud (m)", "imperviousness": "Suelo sellado (%)", "geology": "Geología",
    "patricova": "PATRICOVA",
}
CSV_COLUMNS = TABLE_COLUMNS | {"risk_percentile": "Percentil", "name": "Código de celda"}
# Los números se muestran con el formato del navegador (coma decimal en español) y siguen siendo ordenables
LOCALIZED = st.column_config.NumberColumn(format="localized")
TABLE_FORMATS = {name: LOCALIZED for name in TABLE_COLUMNS.values() if "(" in name}


def patricova_text(level: int) -> str:
    """Nivel de PATRICOVA en palabras: el 1 es el más peligroso y 0 es fuera de sus zonas."""
    if not level:
        return "Fuera"
    return f"Nivel {level}" + (" (el más peligroso)" if level == 1 else " (el menos peligroso)" if level == 6 else "")


@st.cache_resource
def table_and_csv() -> tuple[pd.DataFrame, bytes]:
    """Tabla de todas las celdas, ordenada, y su CSV de descarga (con todos los decimales); se preparan una sola vez.

    Los textos que se repiten (municipio, barrio, nivel, geología...) van como categorías: la tabla que se envía al
    navegador pesa varias veces menos y se ve igual."""
    cells = risk_map().sort_values(["risk_level", "risk_probability"], ascending=False)
    cells = cells.assign(patricova=cells["patricova_level"].map(patricova_text),
                         observed=cells["observed"].map(FLOODED_TEXT),
                         geology=cells["geology"].replace({"otros": "mixta u otra"}))
    exact = cells.assign(probability_pct=100 * cells["risk_probability"],
                         dist_channel_m=cells["dist_channel_km"] * M_PER_KM)
    csv = exact[list(CSV_COLUMNS)].rename(columns=CSV_COLUMNS).to_csv(index=False).encode()
    table = cells.assign(
        probability_pct=(100 * cells["risk_probability"]).round().astype(int),
        dist_channel_m=(cells["dist_channel_km"] * M_PER_KM).round().astype(int),
        altitude_avg=cells["altitude_avg"].round(1), height_above_channel_m=cells["height_above_channel_m"].round(1),
        imperviousness=cells["imperviousness"].round().astype(int),
    )[list(TABLE_COLUMNS)].rename(columns=TABLE_COLUMNS).reset_index(drop=True)
    for column in table.select_dtypes(include=["object", "string"]).columns:
        table[column] = table[column].astype("category")
    return table, csv


# Niveles en el orden de la barra del resumen por municipio, con el nombre de su color en el mapa (en masculino, para
# "en rojo", y en plural femenino, para "zonas rojas")
BAR_LEVELS = ["Alto", "Medio", "Bajo"]
LEVEL_COLOR_NAMES = {"Alto": "rojo", "Medio": "naranja", "Bajo": "azul"}
LEVEL_COLOR_ZONES = {"Alto": "rojas", "Medio": "naranjas", "Bajo": "azules"}
# Un tramo de la barra muestra su porcentaje dentro si mide al menos esto (en los más estrechos no cabe: sale al pasar
# el ratón)
BAR_LABEL_MIN_PCT = 8
# Formas de ordenar el resumen por municipio: columnas y sentido
AREA_ORDER = {
    "Más riesgo alto": (["pct_Alto", "pct_Medio"], False),
    "Más inundado en la DANA": (["inundado", "pct_Alto"], False),
    "Nombre": (["zona"], True),
}


@st.cache_data
def area_table() -> pd.DataFrame:
    """Por distrito de València o municipio: celdas en cada nivel y en total, % de sus celdas en cada nivel (suman
    100, comparables entre lugares de distinto tamaño) y % que se inundó en la DANA."""
    summary = services.get_district_summary()
    table = summary[["zona", *BAR_LEVELS]].copy()
    table["zonas"] = table[BAR_LEVELS].sum(axis=1)
    alto = (100 * table["Alto"] / table["zonas"]).round().astype(int)
    medio = (100 * table["Medio"] / table["zonas"]).round().astype(int)
    # Bajo es lo que falta hasta 100: así los tres suman siempre 100, también tras redondear
    table = table.assign(pct_Alto=alto, pct_Medio=medio, pct_Bajo=100 - alto - medio,
                         inundado=(100 * summary["inundadas_dana"] / table["zonas"]).round().astype(int))
    return table.reset_index(drop=True)


def split_bar(row: pd.Series) -> str:
    """Barra del reparto de las celdas de un municipio: un tramo por nivel con su color del mapa, su porcentaje dentro
    si cabe y, al pasar el ratón, el detalle (celdas de ese nivel sobre el total). Cada tramo crece en proporción a su
    parte, con un ancho mínimo (styles.css): un nivel con pocas celdas se sigue viendo."""
    parts = []
    for level in BAR_LEVELS:
        share = row[f"pct_{level}"]
        if not row[level]:
            continue
        share_text = f"{share} %" if share else "menos del 1 %"
        detail = (f"Riesgo {level.lower()} ({LEVEL_COLOR_NAMES[level]}): {es(row[level])} de {es(row['zonas'])} celdas "
                  f"({share_text})")
        label = f"<span class='inundai-bar-label'>{share} %</span>" if share >= BAR_LABEL_MIN_PCT else ""
        parts.append(f"<div style='flex-grow:{row[level]};background:{COLORS[level]}' title='{html.escape(detail)}'>"
                     f"{label}</div>")
    return f"<div class='inundai-bar'>{''.join(parts)}</div>"


def flood_bar(share: int, color: str) -> str:
    """Parte de las celdas de un municipio que se inundó en la DANA: barra fina en el morado de lo inundado y su %."""
    return (f"<div class='inundai-flood'><div class='inundai-flood-track'><div style='width:{share}%;"
            f"background:{color}'></div></div><span>{share} %</span></div>")


@st.cache_resource
def district_bounds() -> dict[str, list[float]]:
    """Recuadro de cada distrito o municipio de la tabla, para encuadrarlo en el mapa."""
    return services.get_district_bounds()


def on_district() -> None:
    """Municipio pulsado en la tabla: vuelve a la pestaña Mapa y lo encuadra, antes de volver a dibujar la página."""
    bounds = district_bounds().get(component_event("tabla_municipios", "pick"))
    if bounds:
        st.session_state.update(pestana="Mapa", view_bounds=bounds, view_id=st.session_state.get("view_id", 0) + 1)


def zones_table() -> None:
    """Alternativa accesible al mapa: el reparto de las celdas de cada distrito o municipio entre los tres niveles, en
    una barra con los colores del mapa, y, plegadas, todas las celdas."""
    table = area_table()
    first = table.sort_values(["pct_Alto", "pct_Medio"], ascending=False).iloc[0]
    example = ", ".join(f"{first[f'pct_{level}']} % {LEVEL_COLOR_ZONES[level]}" for level in BAR_LEVELS)
    st.markdown(
        "**Riesgo por municipio** (y por distrito dentro de València). Cada celda de 100 x 100 m del mapa tiene un "
        "color: la barra muestra qué parte de las celdas de cada municipio es **roja** (riesgo alto), **naranja** "
        f"(medio) o **azul** (bajo), y entre las tres suman el 100 %. Por ejemplo, {first['zona']} tiene "
        f"{es(first['zonas'])} celdas: {example}. Pasa el ratón por la barra para ver el detalle y **pulsa un "
        "municipio para verlo en el mapa**."
    )
    order = st.segmented_control("Ordenar por", list(AREA_ORDER), default=list(AREA_ORDER)[0], key="orden_zonas")
    columns, ascending = AREA_ORDER[order or list(AREA_ORDER)[0]]
    flood = flood_color()
    rows = "".join(
        f"<tr data-zona='{html.escape(row['zona'])}' tabindex='0' title='Ver {html.escape(row['zona'])} en el mapa'>"
        f"<td><span class='inundai-place'>{html.escape(row['zona'])}</span></td><td class='num'>{es(row['zonas'])}</td>"
        f"<td class='bar-cell'>{split_bar(row)}</td><td class='num'>{flood_bar(row['inundado'], flood)}</td></tr>"
        for _, row in table.sort_values(columns, ascending=ascending).iterrows()
    )
    header = "".join(f"<th class='{kind}'><span>{title}</span></th>" for title, kind in (
        ("Distrito o municipio", ""), ("Celdas de 100 x 100 m", "num"),
        ("Reparto de sus celdas: alto, medio y bajo", "bar-cell"), ("Inundado en la DANA", "num")))
    theme = " inundai-dark" if dark_theme() else ""
    with st.container(height=520, border=False):
        components.area_table(
            html=f"<table class='inundai-areas{theme}'><thead><tr>{header}</tr></thead><tbody>{rows}</tbody></table>",
            key="tabla_municipios", on_pick=on_district)
    cells, csv = table_and_csv()
    with st.expander(f"Todas las celdas de 100 x 100 m ({es(len(cells))}), con sus datos del terreno"):
        st.dataframe(cells, hide_index=True, width="stretch", column_config=TABLE_FORMATS)
        st.download_button("Descargar CSV", csv, file_name="riesgo_celdas.csv")


# --- Pestaña Modelo y datos ------------------------------------------------------------------------------------

def model_tab(card: dict) -> None:
    """Ficha del modelo, de lo general a lo técnico: resumen en lenguaje llano, cuánto acierta, comparación con los
    mapas oficiales dentro y fuera del área, limitaciones, qué usa el modelo, datos y licencias y, plegados, los
    detalles técnicos."""
    plain_summary(card)
    section("Cuánto acierta")
    model_metrics(card)
    section("Frente a los mapas oficiales, dentro y fuera del área")
    # Un panel por ámbito, en dos columnas: lado a lado en el ordenador y uno debajo de otro en el móvil
    for column, (_, panel) in zip(st.columns(2, gap="large"), comparison_data(card).groupby("Ámbito", sort=False),
                                  strict=True):
        column.altair_chart(comparison_chart(panel), width="stretch")
    ext = card["external_test"]
    st.caption(
        "F1 de cada mapa (de 0 a 1; más alto, mejor). Dentro del área (celdas que el modelo no vio al entrenar), "
        "INUNDAI acierta más que los mapas oficiales. En la Ribera, una cuenca que nunca vio, acierta mucho menos que "
        "ellos: allí se inundó la mayor parte y los mapas oficiales funcionan mejor. Por eso el mapa solo cubre "
        "València, L'Horta Sud y L'Horta Oest. La línea discontinua es lo que daría marcar todas las celdas como "
        f"inundadas ({es(card['mark_all_f1'], 2)} dentro del área y {es(ext['mark_all_f1'], 2)} en la Ribera)."
    )
    section("Limitaciones")
    limitations(card)
    section("Qué pesa más en el modelo")
    st.caption("Se mide cuánto empeora el modelo si se le esconde cada variable: cuanto más empeora, más importa. La "
               "más importante vale 100 y las demás, en proporción.")
    st.altair_chart(importance_chart(card), width="stretch")
    section("Datos y licencias")
    data_sources()
    with st.expander("Detalles técnicos"):
        model_identity(card)
        official_maps_comparison(card)
        unseen_zones(card)
        field_depths(card)
        technical_details(card)


def section(title: str) -> None:
    """Título de un apartado de la pestaña."""
    st.markdown(f"#### {title}")


def plain_summary(card: dict) -> None:
    """Para quien tiene que decidir con el mapa (protección civil, ayuntamientos; Fase 0): para qué sirve, cuánto
    acierta y para qué no sirve, con las cifras de la ficha del modelo dichas en palabras."""
    val = card["models"][card["chosen_model"]]["validation"]
    baselines = {name: result["validation"]["f1"] for name, result in card["baselines"].items()}
    external = card["external_test"]
    with st.container(border=True):
        st.markdown(
            "**En pocas palabras**, para quien tiene que decidir con este mapa (protección civil, ayuntamientos)\n\n- "
            "**Para qué sirve:** para saber qué zonas de València, L'Horta Sud y L'Horta Oest se inundan con más "
            "facilidad cuando se desbordan los barrancos, como en la DANA de 2024, y así priorizar recursos, preparar "
            "simulacros o decidir dónde actuar antes.\n- **Cuánto acierta:** de cada 10 celdas que se inundaron en la "
            f"DANA, el mapa marca {round(10 * val['recall'])} como riesgo medio o alto; y de cada 10 que marca, "
            f"{round(10 * val['precision'])} se inundaron. Está medido en celdas que el modelo no vio al entrenar. "
            f"Dentro del área acierta más que los mapas oficiales tal cual (F1 {es(val['f1'], 2)}, frente a "
            f"{es(baselines['SNCZI T=500'], 2)} del SNCZI y {es(baselines['PATRICOVA'], 2)} de PATRICOVA).\n- **Para "
            "qué no sirve:** no usa la lluvia ni avisa en tiempo real, no dice la altura del agua y no vale fuera de "
            f"esta zona: en {external['region']}, una cuenca que no vio, apenas distingue (ROC-AUC "
            f"{es(external['model']['roc_auc'], 2)}, donde 0,5 sería al azar) y allí los mapas oficiales son mejores."
        )



def model_metrics(card: dict) -> None:
    """Métricas del modelo elegido en la validación por bloques, frente a los objetivos de la Fase 1."""
    criteria = card["success_criteria"]
    val = card["models"][card["chosen_model"]]["validation"]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Recall (validación)", es(val["recall"], 2),
              **target_delta(criteria["validation_recall_ok"], criteria["recall_target"]))
    c2.metric("F1 (validación)", es(val["f1"], 2), **target_delta(criteria["validation_f1_ok"], criteria["f1_target"]))
    c3.metric("ROC-AUC", es(val["roc_auc"], 3))
    c4.metric("PR-AUC", es(val["pr_auc"], 3))
    st.markdown(
        f"**Cómo leer el F1.** Un mapa que diera **todas** las celdas por inundadas ya sacaría un F1 de "
        f"{es(card['mark_all_f1'], 2)}, sin aprender nada, porque en la DANA se inundó el "
        f"{pct(card['flooded_cells'] / card['cells'])} del área. Por eso el {es(val['f1'], 2)} de INUNDAI se compara "
        f"con {es(card['mark_all_f1'], 2)}, no con 0. El ROC-AUC no tiene ese problema: al azar siempre da 0,5."
    )


def target_delta(met: bool, target: float) -> dict:
    """Argumentos de st.metric que indican, sin flecha, si se cumple el objetivo de la Fase 1 (verde) o no (rojo)."""
    return {"delta": f"{'cumple' if met else 'no cumple'} el objetivo (mínimo {es(target, 2)})",
            "delta_color": "green" if met else "red", "delta_arrow": "off"}


# Color de las barras de la comparación con los mapas oficiales: aguamarina, que no se confunde con los colores del
# riesgo (azul, naranja, rojo) ni con el morado de lo inundado. Validado con la guía de visualización: en tema claro
# su contraste con el fondo es bajo, por eso cada barra lleva su valor escrito y la tabla está en los detalles
COMPARISON_COLORS = {"light": "#00b894", "dark": "#00a888"}
# Texto de los valores: los colores de texto del tema, nunca el de la serie
TEXT_COLORS = {"light": "#191919", "dark": "#efefef"}
REFERENCE_COLOR = "#8a8a8a"


def comparison_data(card: dict) -> pd.DataFrame:
    """F1 de INUNDAI, PATRICOVA y el SNCZI dentro del área (validación por bloques) y en la Ribera (cuenca no vista),
    con lo que daría marcar todo en cada ámbito."""
    val = card["models"][card["chosen_model"]]["validation"]
    ext = card["external_test"]
    inside, outside = "Dentro del área", f"{ext['region']} (cuenca no vista)"
    rows = [
        (inside, "INUNDAI", val["f1"], card["mark_all_f1"]),
        (inside, "PATRICOVA", card["baselines"]["PATRICOVA"]["validation"]["f1"], card["mark_all_f1"]),
        (inside, "SNCZI 500 años", card["baselines"]["SNCZI T=500"]["validation"]["f1"], card["mark_all_f1"]),
        (outside, "INUNDAI", ext["model"]["f1"], ext["mark_all_f1"]),
        (outside, "PATRICOVA", ext["references"]["PATRICOVA"]["f1"], ext["mark_all_f1"]),
        (outside, "SNCZI 500 años", ext["references"]["SNCZI T=500"]["f1"], ext["mark_all_f1"]),
    ]
    data = pd.DataFrame(rows, columns=["Ámbito", "Mapa", "F1", "Marcar todo"])
    data["Valor"] = data["F1"].map(lambda value: es(value, 2))
    return data


def comparison_chart(data: pd.DataFrame) -> alt.LayerChart:
    """Un panel de la comparación: una barra por mapa con su valor encima y una línea discontinua en lo que daría
    marcar todo. Escala de 0 a 1 en todos los paneles, para compararlos."""
    theme = "dark" if dark_theme() else "light"
    x = alt.X("Mapa:N", sort=["INUNDAI", "PATRICOVA", "SNCZI 500 años"], title=None, axis=alt.Axis(labelAngle=0))
    y = alt.Y("F1:Q", title="F1", scale=alt.Scale(domain=[0, 1]),
              axis=alt.Axis(tickCount=5, labelExpr="replace(format(datum.value, '.1f'), '.', ',')"))
    tooltip = ["Ámbito:N", "Mapa:N", alt.Tooltip("Valor:N", title="F1")]
    bars = alt.Chart().mark_bar(color=COMPARISON_COLORS[theme], cornerRadiusTopLeft=4, cornerRadiusTopRight=4,
                                size=56).encode(x=x, y=y, tooltip=tooltip)
    values = alt.Chart().mark_text(dy=-12, fontSize=16, fontWeight="bold", color=TEXT_COLORS[theme]).encode(
        x=x, y=y, text="Valor:N")
    reference = alt.Chart().mark_rule(strokeDash=[6, 4], strokeWidth=2, color=REFERENCE_COLOR).encode(
        y="mean(Marcar todo):Q")
    return (alt.layer(bars, values, reference, data=data)
            .properties(height=280, title=alt.TitleParams(data["Ámbito"].iloc[0], fontSize=16, anchor="middle"))
            .configure_axis(labelFontSize=15, titleFontSize=15).configure_view(stroke=None))


def limitations(card: dict) -> None:
    """Lo que el modelo no hace o no se ha podido validar, en viñetas para leerlo de un vistazo."""
    ext = card["external_test"]
    st.markdown(
        "- **Un solo episodio:** aprende de la DANA del 29-10-2024. Es un mapa de susceptibilidad de esa DANA, no una "
        f"predicción con cualquier lluvia, y no usa la lluvia.\n- **No vale fuera del área:** en {ext['region']}, una "
        f"cuenca que no vio, no supera a los mapas oficiales (ROC-AUC {es(ext['model']['roc_auc'], 2)}, donde 0,5 "
        "sería al azar).\n- **Validación algo optimista:** con bloques de 1 km; con bloques de 3 km el F1 baja a 0,63. "
        "Además, el F1 sube por la proporción de celdas inundadas (marcarlo todo daría "
        f"{es(card['mark_all_f1'], 2)}).\n- **Comparación algo favorable:** dentro del área, la comparación con "
        "PATRICOVA y el SNCZI favorece algo al modelo, que aprende de esta DANA; los mapas oficiales son anteriores. "
        "La distancia y la altura sobre el cauce se diseñaron revisando este mismo episodio.\n- **La etiqueta:** une "
        "el satélite (Copernicus EMS), que no ve el agua entre edificios, y la huella oficial de la GVA, que cubre los "
        "cascos urbanos.\n- **Sin evaluar:** los arrozales y el agua permanente (la Albufera, los cauces; Corine Land "
        "Cover) se excluyen, porque el satélite no distingue esa agua de la inundación.\n- **Sin alcantarillado:** no "
        "hay datos de drenaje, así que el modelo no representa la red de alcantarillado."
    )


def importance_table(card: dict) -> pd.DataFrame:
    """Importancia de cada variable por permutación (caída de PR-AUC al desordenarla) y relativa a la mayor (= 100);
    las negativas o nulas (no aportan) cuentan como 0."""
    raw = pd.Series(card["feature_importance"])
    table = pd.DataFrame({"Variable": [FEATURE_LABELS.get(name, name) for name in raw.index],
                          "Caída de PR-AUC": raw.to_numpy()})
    table["Relativa"] = (100 * raw.clip(lower=0) / raw.max()).round().astype(int).to_numpy()
    return table.sort_values("Relativa", ascending=False).reset_index(drop=True)


def importance_chart(card: dict) -> alt.LayerChart:
    """Barras horizontales de la importancia relativa de cada variable (la mayor = 100), de mayor a menor, con su
    valor al final de cada barra. Mismo color que la comparación con los mapas oficiales (no es un nivel de riesgo)."""
    theme = "dark" if dark_theme() else "light"
    table = importance_table(card)
    y = alt.Y("Variable:N", sort=list(table["Variable"]), title=None, axis=alt.Axis(labelLimit=400))
    x = alt.X("Relativa:Q", title="Importancia relativa (la mayor = 100)", scale=alt.Scale(domain=[0, 108]),
              axis=alt.Axis(tickCount=5))
    tooltip = ["Variable:N", alt.Tooltip("Relativa:Q", title="Importancia relativa")]
    bars = alt.Chart().mark_bar(color=COMPARISON_COLORS[theme], cornerRadiusTopRight=4,
                                cornerRadiusBottomRight=4).encode(x=x, y=y, tooltip=tooltip)
    values = alt.Chart().mark_text(align="left", dx=6, fontSize=15, color=TEXT_COLORS[theme]).encode(
        x=x, y=y, text="Relativa:Q")
    return (alt.layer(bars, values, data=table).properties(height=340)
            .configure_axis(labelFontSize=15, titleFontSize=15).configure_view(stroke=None))


def data_sources() -> None:
    """Fuentes de datos de la última ejecución del pipeline: organismo, conjunto, enlace, licencia y fichero."""
    sources = services.get_data_sources().drop(columns=["id", "key"]).rename(columns={
        "name": "Organismo", "dataset_name": "Conjunto de datos", "url": "Descarga", "license": "Licencia",
        "file": "Fichero", "updated_at": "Actualizado",
    })
    st.caption("Todas son datos reales de fuentes oficiales.")
    st.dataframe(sources, hide_index=True, width="stretch",
                 column_config={"Descarga": st.column_config.LinkColumn(display_text="enlace")})


def model_identity(card: dict) -> None:
    """Qué modelo es, qué predice, cómo se valida y cómo se eligió."""
    chosen = MODEL_LABELS.get(card["chosen_model"], card["chosen_model"])
    trained = pd.Timestamp(card["trained_at"])
    st.markdown(f"**Modelo:** {chosen}, versión {card['model_version']}, entrenado el {trained:%d/%m/%Y a las %H:%M}.")
    st.markdown(f"**Qué predice:** {card['target']}. **Validación:** {card['validation_method']}.")
    st.markdown(f"**Selección:** {card['selection_rule']}.")


def official_maps_comparison(card: dict) -> None:
    """Tabla con los modelos, los mapas oficiales tal cual y el modelo con PATRICOVA como variable."""
    def row(label: str, result: dict) -> dict:
        return {"Modelo": label, **{name: es(result["validation"][key], 3) for key, name in METRIC_LABELS.items()}}

    rows = [row(MODEL_LABELS.get(name, name), r) for name, r in card["models"].items()]
    rows += [row(f"Mapa oficial tal cual: {name}", r) for name, r in card["baselines"].items()]
    chosen = MODEL_LABELS.get(card["chosen_model"], card["chosen_model"])
    rows.append(row(f"{chosen} con PATRICOVA como variable", card["ablation_with_patricova"]))
    st.markdown("**Modelos frente a los mapas oficiales** (validación cruzada por bloques)")
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    st.caption(
        "El modelo no usa PATRICOVA ni el SNCZI: aprende solo del terreno, el suelo, los cauces y la geología, y se "
        "compara con ellos. La fila \"con PATRICOVA\" muestra cuánto añadiría usarla."
    )


def unseen_zones(card: dict) -> None:
    """Resultado de la prueba externa en la Ribera, una cuenca que el modelo no ha visto."""
    ext = card["external_test"]
    refs = ext["references"]
    row = {"Zona sin ver": f"{ext['region']} (otra cuenca: Magro y Xúquer)", "Celdas": es(ext["test_cells"]),
           "Inundadas": pct(ext["test_flooded_share"]), "F1 modelo": es(ext["model"]["f1"], 3),
           "ROC-AUC modelo": es(ext["model"]["roc_auc"], 3), "F1 PATRICOVA": es(refs["PATRICOVA"]["f1"], 3),
           "F1 SNCZI T=500": es(refs["SNCZI T=500"]["f1"], 3),
           "ROC-AUC SNCZI T=500": es(refs["SNCZI T=500"]["roc_auc"], 3), "F1 marcar todo": es(ext["mark_all_f1"], 3)}
    st.markdown("**Prueba externa: una zona que el modelo no ha visto**")
    st.dataframe(pd.DataFrame([row]), hide_index=True, width="stretch")
    st.caption(
        "La Ribera nunca entra en el entrenamiento ni en el mapa: el modelo final la predice solo para medir si "
        f"generaliza (celdas a más de {es(ext['gap_m'])} m del área piloto). La validación por bloques de 1 km mide "
        "otra cosa: si el modelo rellena bien los huecos dentro de una zona que conoce, que es lo que hace el mapa."
    )


def field_depths(card: dict) -> None:
    """Puntos con calado medido en campo que caen en celdas Medio o Alto, frente a los mapas oficiales."""
    field = card["field_check"]
    st.markdown("**Comprobación con calados medidos en campo** (GVA: IVE, SGRT, UPV)")
    f1, f2, f3, f4 = st.columns(4)
    f1.metric(f"Puntos con {es(field['min_depth_m'], 1)} m de agua o más", es(field["points"]),
              help=f"En {es(field['cells_with_points'])} celdas")
    f2.metric("En celdas Medio o Alto del modelo", f"{es(field['model_detected_pct'])} %")
    f3.metric("Dentro de PATRICOVA", f"{es(field['references_detected_pct']['PATRICOVA'])} %")
    f4.metric("Dentro del SNCZI T=500", f"{es(field['references_detected_pct']['SNCZI T=500'])} %")
    st.caption(
        "No es una validación independiente: la huella de la GVA, que forma parte de la etiqueta, cubre casi todos "
        "estos puntos. Sirve para ver cuánto de lo que se midió en campo quedaba dentro de los mapas oficiales."
    )


def technical_details(card: dict) -> None:
    """Importancia de las variables con su método, ROC-AUC por grupo de bloques, falsos negativos por distrito y
    umbrales de los niveles."""
    st.markdown(f"**Importancia de las variables** ({card['feature_importance_method']})")
    importance = importance_table(card)
    importance["Caída de PR-AUC"] = importance["Caída de PR-AUC"].map(lambda value: es(value, 3))
    st.dataframe(importance.rename(columns={"Relativa": "Relativa (la mayor = 100)"}), hide_index=True,
                 width="stretch")

    st.markdown("**ROC-AUC por grupo de bloques** (cuánto varía según la zona)")
    by_fold = pd.DataFrame({MODEL_LABELS.get(name, name): [es(v, 3) for v in r["roc_auc_by_fold"]]
                            for name, r in card["models"].items()})
    st.dataframe(by_fold.set_axis([f"Grupo {i + 1}" for i in range(len(by_fold))]), width="stretch")

    st.markdown("**Falsos negativos por distrito o municipio** (muestra pequeña, interpretar con cautela)")
    misses = pd.DataFrame(card["false_negatives_by_district"])
    misses = misses.assign(fn_rate=misses["fn_rate"].map(pct)).rename(columns={
        "district": "Distrito o municipio", "flooded_cells": "Celdas inundadas", "false_negatives": "No detectadas",
        "fn_rate": "Parte no detectada",
    })
    st.dataframe(misses, hide_index=True, width="stretch")

    st.markdown(
        f"**Umbrales (fijados en validación):** Medio desde {es(card['thresholds']['medio'], 2)} (Medio + Alto "
        f"encuentran el {pct(TARGET_RECALL)} de lo inundado). Alto desde {es(card['thresholds']['alto'], 2)} "
        f"(concentra el {pct(ALTO_RECALL)} de lo inundado, la parte de mayor probabilidad)"
    )

main()
