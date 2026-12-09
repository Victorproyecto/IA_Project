"""Frontend INUNDAI (Streamlit). Uso: streamlit run src/frontend/app.py

El mapa de celdas, el buscador con sugerencias y el botón de tema son componentes JavaScript propios
(src/frontend/components).
"""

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
    ALTO_RECALL, CELL_SIZE_M, GEOLOGY_LABELS, SEARCH_POSTAL_CODES, SNCZI_COLUMN, TARGET_RECALL,
)
from src.backend import services  # noqa: E402
from src.frontend import components  # noqa: E402

# Paleta apta para daltonismo (azul-naranja-rojo); el nivel también va siempre en texto
COLORS = {"Bajo": "#2C7BB6", "Medio": "#E66101", "Alto": "#B2182B"}
# Bajo visible pero suave, para que el mapa resalte el riesgo sin que parezca que faltan celdas
OPACITY = {"Bajo": 0.35, "Medio": 0.55, "Alto": 0.7}
# Lo inundado en la DANA, en morados (no se confunde con el azul, el naranja y el rojo de la susceptibilidad): más
# intenso = más grave. En tema oscuro, lo más grave es lo más claro, porque un morado oscuro no se ve sobre el fondo
OBSERVED_COLORS = {"Leve": "#BCBDDC", "Moderada": "#807DBA", "Grave": "#4A1486"}
OBSERVED_COLORS_DARK = {"Leve": "#5E4B8B", "Moderada": "#8F7BC8", "Grave": "#B9A3F2"}
OBSERVED_OPACITY = {"Leve": 0.6, "Moderada": 0.7, "Grave": 0.8}
DISCLAIMER = (
    "**Herramienta informativa: no sustituye los avisos de las autoridades.** Ante una emergencia, siga las "
    "indicaciones de Protección Civil, el 112 y ES-Alert."
)

# Vista inicial: la zona cero de la DANA (Paiporta, Picanya, Sedaví, Benetússer, Catarroja...)
DEFAULT_CENTER, DEFAULT_ZOOM = (39.415, -0.410), 12
# Zoom al buscar (escala de MapLibre): un municipio, distrito o barrio se ve entero a 14; una dirección, con sus
# calles, a 15
PLACE_ZOOM, ADDRESS_ZOOM = 14, 15
# Alto del mapa: el protagonista de la página, como en un visor cartográfico
MAP_HEIGHT_PX = 680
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

st.set_page_config(page_title="INUNDAI", page_icon="🌧️", layout="wide")


# --- Formato de los números en español (coma decimal y punto de miles) ------------------------------------------

def es(value: float, decimals: int = 0) -> str:
    """Número como se escribe en español: 29.471 o 0,72."""
    return f"{value:,.{decimals}f}".replace(",", " ").replace(".", ",").replace(" ", ".")


def pct(share: float, decimals: int = 0) -> str:
    """Fracción (0-1) como porcentaje en español: 0,236 -> «24 %»."""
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
def area_outline() -> dict:
    return services.get_area_outline()


@st.cache_resource
def basins_geojson() -> dict | None:
    """Cuencas que drenan al área, para el mapa (None si no se han calculado)."""
    return services.get_basins_geojson()


@st.cache_resource
def places() -> list[dict]:
    """Municipios, distritos y barrios con su centro, para las sugerencias del buscador."""
    return services.list_places().to_dict("records")


def dark_theme() -> bool:
    return st.context.theme.type == "dark"


def observed_colors() -> dict:
    """Colores de la gravedad de lo inundado según el tema."""
    return OBSERVED_COLORS_DARK if dark_theme() else OBSERVED_COLORS


# --- Página -----------------------------------------------------------------------------------------------------

def main() -> None:
    """Página completa: cabecera compacta con el aviso y las pestañas Mapa (un visor: el mapa manda), Tabla de zonas y
    Modelo y datos."""
    # Menos margen encima del título que el de Streamlit (6 rem), para que el mapa quede a la vista al entrar
    st.markdown("<style>[data-testid='stMainBlockContainer']{padding-top:1.5rem}</style>", unsafe_allow_html=True)
    card = model_card()
    title_col, theme_col = st.columns([5, 1], vertical_alignment="center")
    title_col.title("INUNDAI")
    with theme_col:
        components.theme_toggle(key="tema")
    st.markdown(
        "**¿Se inundaría tu calle en una DANA como la de 2024?** Mapa del riesgo de inundación calle a calle, "
        "aprendido de lo que se inundó el 29 de octubre de 2024."
    )
    st.caption(f"València, L'Horta Sud y L'Horta Oest · prototipo académico · modelo {card['model_version']}")
    st.warning(DISCLAIMER, icon="⚠️")

    data = risk_map()
    tab_map, tab_table, tab_model = st.tabs(["Mapa", "Tabla de zonas", "Modelo y datos"])
    with tab_map:
        search_box()
        map_and_detail(data, card)
        read_col, rain_col = st.columns(2, gap="medium")
        with read_col:
            how_to_read()
        with rain_col:
            rain_box()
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
        search_label=f"{place['detail']} {place['label']}" if is_own_place else place["label"], zone=zone,
        # El mapa solo se mueve cuando cambia view_id: al buscar, no al pulsar una celda
        view_id=st.session_state.get("view_id", 0) + 1, view_bounds=None,
        # Un municipio o barrio puede tener el centro en un hueco sin celdas (un arrozal): solo se avisa de las direcciones
        search_outside=zone is None and not is_own_place,
    )


def search_box() -> None:
    """Buscador encima del mapa (también visible en el móvil) con sugerencias mientras se escribe: municipios,
    distritos y barrios propios, y calles y direcciones de CartoCiudad. Al elegir una, el mapa se centra en ella."""
    components.place_search(
        places=places(), postal_codes=SEARCH_POSTAL_CODES, label="Buscar dirección, calle, barrio o municipio",
        placeholder="Ej.: Plaza del Ayuntamiento, Paiporta", key="buscador", on_place=on_place,
    )
    if st.session_state.get("search_outside"):
        st.warning("No se ha encontrado esa ubicación dentro del área estudiada.")


def on_cell() -> None:
    """Celda pulsada en el mapa (0 si fuera de las celdas), antes de volver a ejecutar el fragmento: así la ficha y la
    celda marcada coinciden en la misma pasada."""
    zone = component_event("mapa", "cell")
    st.session_state.zone = int(zone) if zone else None


@st.fragment
def map_and_detail(data, card: dict) -> None:
    """El mapa a todo el ancho, con la leyenda y la tarjeta de la celda pulsada flotando encima (en lenguaje llano,
    sin cifras); debajo, plegada, la ficha técnica con los números. Es un fragmento: al pulsar una celda solo se vuelve
    a ejecutar esta parte, no la página entera, y la respuesta es mucho más rápida."""
    zone_id = st.session_state.get("zone")
    selected = data[data["zone_id"] == zone_id]
    row = selected.iloc[0] if not selected.empty else None
    selected_basin = None if row is None or pd.isna(row["basin_id"]) else int(row["basin_id"])
    components.cell_map(
        grid=map_grid(), colors=COLORS, opacity=OPACITY, observed_colors=observed_colors(),
        observed_opacity=OBSERVED_OPACITY, area=area_outline(), basins=basins_geojson(),
        dark=dark_theme(), selected=zone_id, selected_basin=selected_basin,
        show_basins=st.session_state.get("show_basins", False),
        card=None if row is None else cell_card(row),
        view={"id": st.session_state.get("view_id", 0),
              "center": list(st.session_state.get("center", DEFAULT_CENTER)),
              "zoom": st.session_state.get("zoom", DEFAULT_ZOOM), "bounds": st.session_state.get("view_bounds")},
        height=MAP_HEIGHT_PX, key="mapa", on_cell=on_cell,
    )
    if row is None:
        if zone_id:
            st.info("Esa ubicación está fuera del área estudiada (València, L'Horta Sud y L'Horta Oest).")
        return
    with st.expander(f"Ficha técnica de la celda · {row['place']}"):
        zone_summary(zone_id, row, card)
        zone_detail(row)


# Una frase por nivel para la tarjeta del mapa: qué significa, sin números
LEVEL_SUMMARY = {
    "Alto": "Zona con mucha probabilidad de inundarse en un episodio como la DANA de 2024.",
    "Medio": "Zona con probabilidad moderada de inundarse en un episodio como la DANA de 2024.",
    "Bajo": "Zona con poca probabilidad de inundarse por desbordamiento. Bajo no significa sin riesgo: el modelo no "
            "tiene en cuenta la lluvia local ni el alcantarillado.",
}


def cell_card(row: pd.Series) -> dict:
    """Lo que dice la tarjeta flotante de la celda: lugar, nivel con su color, qué significa, si se inundó en la DANA
    y de qué cauce le viene el agua."""
    where = [f"distrito {row['district']}" if pd.notna(row["district"]) else None,
             row["municipality"] if row["municipality"] != row["place"] else None]
    if row["observed"] == "No inundada":
        observed = "En la DANA de 2024 esta zona no se inundó."
    else:
        observed = f"En la DANA de 2024 esta zona se inundó (gravedad {row['observed'].lower()})."
    water = f"Cauce del que le puede llegar el agua: {row['basin_name']}." if pd.notna(row.get("basin_name")) else None
    return {"place": row["place"], "where": " · ".join(part for part in where if part),
            "level": str(row["risk_level"]), "color": COLORS[str(row["risk_level"])],
            "summary": LEVEL_SUMMARY[str(row["risk_level"])], "observed": observed, "water": water}


def rain_box() -> None:
    """Por qué el mapa no usa la lluvia y dónde mirarla: la lluvia que desborda los barrancos cae en su cuenca alta."""
    with st.expander("¿Y la lluvia?"):
        st.markdown(
            "El mapa no usa la lluvia, y es a propósito. En la DANA del 29-10-2024, el agua que inundó L'Horta Sud "
            "**bajó por los barrancos desde su cuenca alta**: en Turís cayeron 185 mm en una hora y 772 mm en 24 horas, "
            "récords de la red de AEMET. Si un barranco se desborda depende de la lluvia en su cuenca, a decenas de "
            "kilómetros; hasta dónde llega el agua depende del terreno, y eso es lo que aprende el modelo. Con un solo "
            "episodio no se puede aprender cuánta lluvia hace falta para inundar: por eso el mapa no cambia con la "
            "previsión.\n\n"
            "En la ficha de cada celda verás **de qué cuenca le viene el agua**. Para saber si hoy hay peligro, "
            "consulta las fuentes oficiales: [avisos de AEMET](https://www.aemet.es/es/eltiempo/prediccion/avisos), "
            "[caudales en tiempo real del SAIH del Júcar](https://saih.chj.es) y el "
            "[112 Comunitat Valenciana](https://www.112cv.gva.es)."
        )


def how_to_read() -> None:
    """Explicación del mapa en cuatro viñetas, plegada para que el mapa quede a la vista al entrar."""
    with st.expander("Cómo leer el mapa"):
        st.markdown(
            f"- **Cada cuadrado es una zona de {CELL_SIZE_M} × {CELL_SIZE_M} m**, coloreada según su riesgo de "
            "inundarse en un episodio como la DANA de 2024: rojo alto, naranja medio, azul bajo.\n"
            "- **Pulsa en el mapa o busca tu calle** para ver qué significa el riesgo de esa zona, si se inundó en la "
            "DANA y de qué cauce le puede llegar el agua.\n"
            "- **Compara con lo que pasó:** activa en *Capas* «Lo que se inundó en la DANA de 2024» (en morado).\n"
            "- **Sin color:** el mar, los arrozales y el agua permanente (la Albufera, los cauces), que no se evalúan."
        )
        st.caption(
            "Lo inundado viene del satélite (Copernicus EMS) y de la huella oficial de la GVA; cada capa se activa en "
            "el control de capas, arriba a la derecha del mapa. El riesgo es relativo al área estudiada, no una "
            "predicción de la altura del agua."
        )


def zone_summary(zone_id: int, row: pd.Series, card: dict) -> None:
    """Cifras de la celda elegida (en la ficha técnica): nivel, posición y lo observado en la DANA."""
    where = [f"distrito {row['district']}" if pd.notna(row["district"]) else None,
             row["municipality"] if row["municipality"] != row["place"] else None, row["name"].lower()]
    st.caption(" · ".join(part for part in where if part))
    level_col, observed_col = st.columns(2)
    level_col.metric("Susceptibilidad estimada", str(row["risk_level"]))
    observed_col.metric("Observado en la DANA", row["observed"])
    st.markdown(
        f"Más susceptible que el **{row['risk_percentile']} %** de las celdas del área · probabilidad calibrada "
        f"**{pct(row['risk_probability'])}**"
    )
    if row["risk_level"] == "Bajo":
        st.info(
            "**Bajo no significa sin riesgo.** El modelo solo conoce el desbordamiento de barrancos de la DANA de 2024: "
            "no sabe nada de la lluvia local intensa ni de la capacidad del alcantarillado."
        )
    with st.expander("¿Qué significa el nivel?"):
        st.markdown(
            f"El nivel es **relativo** al área piloto y está aprendido de la DANA de 2024: *Medio* agrupa las celdas que "
            f"el modelo necesita marcar para encontrar el {pct(TARGET_RECALL)} de lo inundado en la DANA y *Alto*, las de "
            f"mayor probabilidad, que concentran la mitad ({pct(ALTO_RECALL)}) de lo inundado. En el área piloto se "
            f"inundó el {pct(card['flooded_cells'] / card['cells'])} de las celdas."
        )
    observed_in_cell(zone_id)


def zone_detail(row: pd.Series) -> None:
    """Detalle de la celda elegida, debajo del mapa y a todo el ancho: de dónde viene el agua, terreno y mapas
    oficiales, en tres columnas."""
    water_col, terrain_col, official_col = st.columns(3, gap="medium")
    with water_col:
        water_origin(row)
    with terrain_col:
        terrain(row)
    with official_col:
        official_maps(row)


def show_basin(bbox: list[float]) -> None:
    """Botón "Ver la cuenca en el mapa": muestra la capa de cuencas y encuadra la de la celda."""
    st.session_state.update(show_basins=True, view_bounds=bbox, view_id=st.session_state.get("view_id", 0) + 1)


def water_origin(row: pd.Series) -> None:
    """De dónde viene el agua que puede llegar a la celda: el cauce al que va su agua y la cuenca de ese cauce, donde
    cae la lluvia que lo desborda. Es contexto calculado con el terreno: el modelo no lo usa."""
    if pd.isna(row.get("basin_id")):
        return
    name = row["basin_name"]
    st.markdown("**¿De dónde viene el agua?**")
    if row["drain_kind"] == "cauce":
        text = (f"El agua de esta celda va a parar a **{name}**, que en ese punto recoge la lluvia de "
                f"**{es(row['drain_area_km2'])} km²**.")
    else:
        where = "va directamente al mar" if row["drain_kind"] == "mar" else (
            "se queda en el llano y va hacia la Albufera o el mar por acequias y alcantarillado")
        text = (f"El agua que cae en esta celda {where}, sin pasar por un barranco. El cauce principal más cercano es "
                f"**{name}**, a {es(row['dist_channel_km'] * M_PER_KM)} m: si se desborda, como en la DANA, su agua "
                "puede llegar hasta aquí.")
    if row["basin_complete"]:
        towns = " y ".join(row["basin_towns"].rsplit(", ", 1))
        text += f" Su cuenca mide **{es(row['basin_area_km2'])} km²** y empieza en {towns}."
    else:
        text += " Su cuenca es mayor que todo el terreno estudiado: no se puede medir entera."
    st.markdown(text + " Lo que desborda un cauce es la lluvia en toda su cuenca, aguas arriba, no solo la que cae "
                       "aquí.")
    basin = next((f for f in (basins_geojson() or {}).get("features", []) if f["properties"]["id"] == row["basin_id"]),
                 None)
    if basin:
        st.button("Ver la cuenca en el mapa", key="ver_cuenca", on_click=show_basin, args=(basin["properties"]["bbox"],))
    st.caption("Calculado con el terreno (MDT05 del IGN y Copernicus DEM) y los cauces del IGN. Es contexto: el "
               "modelo no lo usa.")


def terrain(row: pd.Series) -> None:
    """Variables del terreno de la celda, con sus unidades."""
    values = {
        "Altitud media": f"{es(row['altitude_avg'], 1)} m",
        "Altura sobre el cauce al que drena": f"{es(row['height_above_channel_m'], 1)} m",
        "Distancia al cauce principal": f"{es(row['dist_channel_km'] * M_PER_KM)} m ({row['channel_name']})",
        "Pendiente": f"{es(row['slope_avg'], 1)} %",
        "Suelo sellado": f"{es(row['imperviousness'])} %",
        "Geología": row["geology"],
    }
    rows = "".join(f"<tr><td style='padding:4px 12px 4px 0'>{name}</td><td style='padding:4px 0'><b>{value}</b></td></tr>"
                   for name, value in values.items())
    st.markdown("**Terreno de la celda** (lo que usa el modelo)")
    st.markdown(f"<table style='width:100%;border-collapse:collapse'>{rows}</table>", unsafe_allow_html=True)
    st.caption(
        "La altura sobre el cauce es la altura de la celda sobre el cauce, el mar o la Albufera al que llega su agua "
        "siguiendo la pendiente: cuanto más baja, más fácil que el agua desbordada llegue a ella."
    )


def official_maps(row: pd.Series) -> None:
    """Si la celda está dentro de los mapas oficiales de peligrosidad (solo referencia)."""
    patricova = f"nivel {row['patricova_level']} (el 1 es el más peligroso de 6)" if row["patricova_level"] else "fuera"
    st.markdown(
        "**Mapas oficiales de peligrosidad** (solo referencia: el modelo no los usa)\n\n"
        f"- PATRICOVA: {patricova}\n"
        f"- SNCZI, zona inundable de 500 años: {'dentro' if row[SNCZI_COLUMN] else 'fuera'}"
    )


def observed_in_cell(zone_id: int) -> None:
    """Lo que se inundó en la celda durante la DANA: gravedad, parte de la celda y fuente."""
    history = services.get_zone_history(zone_id)
    for event in history.itertuples():
        st.markdown(
            f"**Inundación observada ({event.episode}):** {event.severity.lower()}, en el "
            f"{pct(event.flooded_fraction)} de la celda · fuente: {event.source}"
        )


# --- Pestaña Tabla de zonas ------------------------------------------------------------------------------------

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
    cells = cells.assign(patricova=cells["patricova_level"].map(patricova_text))
    exact = cells.assign(probability_pct=100 * cells["risk_probability"], dist_channel_m=cells["dist_channel_km"] * M_PER_KM)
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
AREA_TABLE_CSS = """
<style>
.inundai-areas { width: 100%; border-collapse: collapse; font-size: 14px; }
.inundai-areas th { text-align: left; font-weight: 600; opacity: 0.7; padding: 6px 10px;
  border-bottom: 1px solid rgba(128, 128, 128, 0.35); }
.inundai-areas td { padding: 5px 10px; border-bottom: 1px solid rgba(128, 128, 128, 0.15); white-space: nowrap; }
.inundai-areas td.num, .inundai-areas th.num { text-align: right; }
.inundai-areas td.bar-cell { width: 55%; }
.inundai-bar { display: flex; height: 18px; border-radius: 4px; overflow: hidden; }
.inundai-bar div { color: #ffffff; font-size: 11px; font-weight: 600; line-height: 18px; text-align: center;
  overflow: hidden; cursor: default; }
.inundai-bar div:hover { filter: brightness(1.15); }
</style>
"""


@st.cache_data
def area_table() -> pd.DataFrame:
    """Por distrito de València o municipio: zonas de 100 m en cada nivel y en total, y % de sus zonas en cada nivel
    (suman 100, comparables entre lugares de distinto tamaño) y % que se inundó en la DANA."""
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
    """Barra del reparto de las zonas de un municipio: un tramo por nivel con su color del mapa, su porcentaje dentro
    si cabe y, al pasar el ratón, el detalle (zonas de ese nivel sobre el total)."""
    parts = []
    for level in BAR_LEVELS:
        share = row[f"pct_{level}"]
        if not row[level]:
            continue
        detail = (f"Riesgo {level.lower()} ({LEVEL_COLOR_NAMES[level]}): {es(row[level])} de {es(row['zonas'])} zonas "
                  f"· {share} %")
        label = f"{share} %" if share >= BAR_LABEL_MIN_PCT else ""
        parts.append(f"<div style='width:{max(share, 1)}%;background:{COLORS[level]}' title='{html.escape(detail)}'>"
                     f"{label}</div>")
    return f"<div class='inundai-bar'>{''.join(parts)}</div>"


def zones_table() -> None:
    """Alternativa accesible al mapa: el reparto de las zonas de cada distrito o municipio entre los tres niveles, en
    una barra con los colores del mapa, y, plegadas, todas las celdas."""
    table = area_table()
    first = table.sort_values(["pct_Alto", "pct_Medio"], ascending=False).iloc[0]
    example = ", ".join(f"{first[f'pct_{level}']} % {LEVEL_COLOR_ZONES[level]}" for level in BAR_LEVELS)
    st.markdown(
        "**Riesgo por municipio** (y por distrito dentro de València). Cada zona de 100 m del mapa tiene un color: "
        "la barra muestra qué parte de las zonas de cada municipio es **roja** (riesgo alto), **naranja** (medio) o "
        f"**azul** (bajo), y entre las tres suman el 100 %. Por ejemplo, {first['zona']} tiene {es(first['zonas'])} "
        f"zonas: {example}. Pasa el ratón por la barra para ver el detalle."
    )
    order = st.segmented_control("Ordenar por", list(AREA_ORDER), default=list(AREA_ORDER)[0], key="orden_zonas")
    columns, ascending = AREA_ORDER[order or list(AREA_ORDER)[0]]
    rows = "".join(
        f"<tr><td>{html.escape(row['zona'])}</td><td class='num'>{es(row['zonas'])}</td>"
        f"<td class='bar-cell'>{split_bar(row)}</td><td class='num'>{row['inundado']} %</td></tr>"
        for _, row in table.sort_values(columns, ascending=ascending).iterrows()
    )
    header = ("<tr><th>Distrito o municipio</th><th class='num'>Zonas de 100 m</th>"
              "<th>Reparto de sus zonas: alto · medio · bajo</th><th class='num'>Inundado en la DANA</th></tr>")
    with st.container(height=520, border=False):
        st.html(f"{AREA_TABLE_CSS}<table class='inundai-areas'><thead>{header}</thead><tbody>{rows}</tbody></table>")
    cells, csv = table_and_csv()
    with st.expander(f"Todas las zonas de 100 m ({es(len(cells))}), con sus datos del terreno"):
        st.dataframe(cells, hide_index=True, width="stretch", column_config=TABLE_FORMATS)
        st.download_button("Descargar CSV", csv, file_name="susceptibilidad_celdas.csv")


# --- Pestaña Modelo y datos ------------------------------------------------------------------------------------

def model_tab(card: dict) -> None:
    """Ficha del modelo: métricas, comparación con los mapas oficiales, zonas no vistas, calados y detalles."""
    model_metrics(card)
    official_maps_comparison(card)
    unseen_zones(card)
    field_depths(card)
    model_details(card)


def model_metrics(card: dict) -> None:
    """Versión, qué predice, cómo se valida y métricas del modelo elegido frente a los objetivos."""
    chosen = MODEL_LABELS.get(card["chosen_model"], card["chosen_model"])
    trained = pd.Timestamp(card["trained_at"])
    st.markdown(f"**Versión:** {card['model_version']} · **modelo:** {chosen} · entrenado el {trained:%d/%m/%Y a las %H:%M}")
    st.markdown(f"**Qué predice:** {card['target']}. **Validación:** {card['validation_method']}.")
    st.markdown(f"**Selección:** {card['selection_rule']}.")
    criteria = card["success_criteria"]
    val = card["models"][card["chosen_model"]]["validation"]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Recall (validación)", es(val["recall"], 2),
              **target_delta(criteria["validation_recall_ok"], criteria["recall_target"]))
    c2.metric("F1 (validación)", es(val["f1"], 2), **target_delta(criteria["validation_f1_ok"], criteria["f1_target"]))
    c3.metric("ROC-AUC", es(val["roc_auc"], 3))
    c4.metric("PR-AUC", es(val["pr_auc"], 3))
    st.caption(
        f"Referencia trivial: marcar todas las celdas como inundadas daría F1 {es(card['mark_all_f1'], 2)}, porque se "
        f"inundó el {pct(card['flooded_cells'] / card['cells'])} del área. El F1 hay que leerlo frente a esa cifra; el "
        "ROC-AUC no depende de cuántas celdas se inundaron."
    )


def target_delta(met: bool, target: float) -> dict:
    """Argumentos de st.metric que indican, sin flecha, si se cumple el objetivo de la Fase 1 (verde) o no (rojo)."""
    return {"delta": f"{'cumple' if met else 'no cumple'} el objetivo (≥ {es(target, 2)})",
            "delta_color": "green" if met else "red", "delta_arrow": "off"}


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
        f"La Ribera nunca entra en el entrenamiento ni en el mapa: el modelo final la predice solo para medir si "
        f"generaliza (celdas a más de {es(ext['gap_m'])} m del área piloto). La validación por bloques de 1 km mide otra "
        "cosa: si el modelo rellena bien los huecos dentro de una zona que conoce, que es lo que hace el mapa."
    )


def field_depths(card: dict) -> None:
    """Puntos con calado medido en campo que caen en celdas Medio o Alto, frente a los mapas oficiales."""
    field = card["field_check"]
    st.markdown("**Comprobación con calados medidos en campo** (GVA: IVE, SGRT, UPV)")
    f1, f2, f3, f4 = st.columns(4)
    f1.metric(f"Puntos con ≥ {es(field['min_depth_m'], 1)} m de agua", es(field["points"]),
              help=f"En {es(field['cells_with_points'])} celdas")
    f2.metric("En celdas Medio o Alto del modelo", f"{es(field['model_detected_pct'])} %")
    f3.metric("Dentro de PATRICOVA", f"{es(field['references_detected_pct']['PATRICOVA'])} %")
    f4.metric("Dentro del SNCZI T=500", f"{es(field['references_detected_pct']['SNCZI T=500'])} %")
    st.caption(
        "No es una validación independiente: la huella de la GVA, que forma parte de la etiqueta, cubre casi todos "
        "estos puntos. Sirve para ver cuánto de lo que se midió en campo quedaba dentro de los mapas oficiales."
    )


def importance_chart(card: dict) -> alt.Chart:
    """Barras horizontales de la importancia de cada variable, de mayor a menor, con los nombres completos."""
    importance = pd.DataFrame({
        "Variable": [FEATURE_LABELS.get(name, name) for name in card["feature_importance"]],
        "Importancia": list(card["feature_importance"].values()),
    })
    return alt.Chart(importance).mark_bar().encode(
        x=alt.X("Importancia:Q", title="Caída de PR-AUC al desordenar la variable",
                axis=alt.Axis(labelExpr="replace(format(datum.value, '.2f'), '.', ',')")),
        y=alt.Y("Variable:N", sort="-x", title=None, axis=alt.Axis(labelLimit=400)),
        tooltip=["Variable", alt.Tooltip("Importancia:Q", format=".3f")],
    ).properties(height=320)


def model_details(card: dict) -> None:
    """ROC-AUC por grupo, falsos negativos por distrito, umbrales, importancia de las variables, fuentes y
    limitaciones."""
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
        f"**Umbrales (fijados en validación):** Medio ≥ {es(card['thresholds']['medio'], 2)} (Medio + Alto encuentran "
        f"el {pct(TARGET_RECALL)} de lo inundado) · Alto ≥ {es(card['thresholds']['alto'], 2)} (concentra el "
        f"{pct(ALTO_RECALL)} de lo inundado, la parte de mayor probabilidad)"
    )
    st.markdown(f"**Variables utilizadas** (importancia por {card['feature_importance_method']})")
    st.altair_chart(importance_chart(card), width="stretch")

    st.markdown("**Fuentes de datos** (todas reales)")
    sources = services.get_data_sources().drop(columns=["id", "key"]).rename(columns={
        "name": "Organismo", "dataset_name": "Conjunto de datos", "url": "Descarga", "license": "Licencia",
        "file": "Fichero", "updated_at": "Actualizado",
    })
    st.dataframe(sources, hide_index=True, width="stretch",
                 column_config={"Descarga": st.column_config.LinkColumn(display_text="enlace")})
    st.markdown(
        "**Limitaciones:** el modelo aprende de un único episodio (la DANA del 29-10-2024): es un mapa de "
        "susceptibilidad aprendido de esa DANA, no una predicción del riesgo con cualquier lluvia. En otra cuenca que no "
        "ha visto (la Ribera) no supera a los mapas oficiales: la geología tendría sentido allí, pero en València y "
        "L'Horta casi no hay llanura de inundación de la que aprenderlo. La comparación con PATRICOVA y el SNCZI dentro "
        "del área favorece algo al modelo, que aprende de esta DANA; los mapas oficiales son anteriores. No usa la "
        "lluvia. La etiqueta une el satélite (Copernicus EMS), que no ve el agua entre edificios, y la huella oficial "
        "de la GVA, que cubre los cascos urbanos. Los arrozales y el agua permanente (lago de la Albufera, cauces; "
        "Corine Land Cover) se excluyen: no son suelo urbano y el satélite no distingue esa agua de la inundación. La "
        "validación por bloques de 1 km es algo optimista (con bloques de 3 km el F1 baja a 0,63, con y sin la altura "
        "sobre el cauce) y el F1 sube por la proporción de celdas inundadas (ver referencia trivial). La distancia y la "
        "altura sobre el cauce se diseñaron revisando este mismo episodio. Sin datos de drenaje, el "
        "modelo no representa la red de alcantarillado."
    )


main()
