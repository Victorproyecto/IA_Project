"""Backend: lectura de los resultados del pipeline (Parquet) para el frontend.

El frontend solo usa estas funciones; si se migra a una base de datos o a una API, solo cambia este módulo.
La búsqueda de direcciones la hace el navegador contra CartoCiudad (IGN): la aplicación no guarda lo que se busca
(Fase 1, 9.1).
"""

import base64
import json
from functools import lru_cache

import geopandas as gpd
import numpy as np
import pandas as pd
from pyproj import CRS as ProjCRS
from shapely.geometry import Point

from src.config import (
    BASIN_STREAMS_FILE, BASINS_FILE, CELL_SIZE_M, CRS, CRS_WEB, DATA_SOURCES_FILE, EPISODE_NAME, FLOOD_EVENTS_FILE,
    MODEL_CARD_FILE, PILOT_COMARCAS, PILOT_EXTENT, PREDICTIONS_DIR, PREPARED_DIR, PREPARED_FILES, RISK_LEVELS,
    SEVERITY_ORDER, SNCZI_COLUMN, ZONE_BASINS_FILE, ZONES_FILE,
)
from src.pipeline.features import area_unit

# Cuadrícula del mapa: un byte por celda. Bits 0-1: nivel de riesgo (0 sin celda, 1 Bajo, 2 Medio, 3 Alto);
# bits 2-3: gravedad observada en la DANA (0 no inundada, 1 Leve, 2 Moderada, 3 Grave)
SEVERITY_SHIFT = 2
# El límite del área se simplifica a esta tolerancia: de sobra para verlo sobre celdas de 100 m, y pesa ~40 KB
OUTLINE_SIMPLIFY_M = 20
# En el mapa solo se dibujan las cuencas de al menos esta superficie (las pequeñas, en la ficha de su celda)
BASIN_MAP_MIN_KM2 = 20
# Cómo llega el agua de la celda a un cauce (zone_basins.basin_id <= 0, ver src/pipeline/basins.py)
DRAIN_KINDS = {-1: "mar", 0: "llano"}


# Partículas que van en minúscula dentro de un nombre propio (castellano y valenciano)
NAME_PARTICLES = {"de", "del", "la", "las", "los", "el", "les", "els", "al", "i", "y", "d", "l"}


def display_name(name):
    """Nombre en mayúsculas del Ayuntamiento como se escribe: "POBLATS DE L'OEST" -> "Poblats de l'Oest"."""
    if not isinstance(name, str) or not name.isupper():
        return name
    words = []
    for i, word in enumerate(name.lower().replace("-", " - ").split()):
        if "'" in word:
            particle, rest = word.split("'", 1)
            words.append(f"{particle.capitalize() if i == 0 else particle}'{rest.capitalize()}")
        else:
            words.append(word if i > 0 and word in NAME_PARTICLES else word.capitalize())
    return " ".join(words).replace(" - ", "-")


@lru_cache
def get_zones() -> gpd.GeoDataFrame:
    """Zonas en EPSG:25830 con sus atributos físicos, distrito y barrio (con los nombres como se escriben)."""
    zones = gpd.read_parquet(ZONES_FILE)
    for column in ("district", "neighbourhood"):
        zones[column] = zones[column].map(display_name)
    return zones


def get_zones_web() -> gpd.GeoDataFrame:
    return get_zones().to_crs(CRS_WEB)


@lru_cache
def get_model_card() -> dict:
    """Ficha del modelo (data/modelos/model_card.json) como diccionario."""
    return json.loads(MODEL_CARD_FILE.read_text(encoding="utf-8"))


def get_data_sources() -> pd.DataFrame:
    """Fuentes de datos de la última ejecución del pipeline: procedencia, licencia y fichero."""
    return pd.read_csv(DATA_SOURCES_FILE)


def get_predictions(model_version: str | None = None) -> pd.DataFrame:
    """Predicción por celda del modelo indicado (por defecto, el de la ficha)."""
    version = model_version or get_model_card()["model_version"]
    df = pd.read_parquet(PREDICTIONS_DIR / f"model_version={version}").assign(model_version=version)
    df["risk_level"] = pd.Categorical(df["risk_level"], categories=RISK_LEVELS, ordered=True)
    return df.sort_values("zone_id").reset_index(drop=True)


def get_risk_map() -> gpd.GeoDataFrame:
    """Zonas en WGS84 unidas a su predicción y a lo observado en la DANA, lista para pintar."""
    columns = ["zone_id", "name", "municipality", "district", "neighbourhood", "altitude_avg", "slope_avg",
               "imperviousness", "geology", "patricova_level", SNCZI_COLUMN, "dist_channel_km",
               "height_above_channel_m", "channel_name", "geometry"]
    events = pd.read_parquet(FLOOD_EVENTS_FILE)[["zone_id", "flooded_fraction", "severity"]]
    data = get_zones_web()[columns].merge(get_predictions(), on="zone_id").merge(events, on="zone_id", how="left")
    data["observed"] = data["severity"].fillna("No inundada")
    data["place"] = area_unit(data, "barrio")
    data = data.merge(get_zone_basins(data), on="zone_id", how="left")
    # Posición relativa: % de celdas del piloto con menor susceptibilidad que esta
    data["risk_percentile"] = (100 * data["risk_probability"].rank(pct=True)).round().astype(int)
    return data


@lru_cache
def get_basins() -> gpd.GeoDataFrame | None:
    """Cuencas vertientes de los cauces a los que va el agua del área piloto (EPSG:25830), o None si no se han
    calculado: son contexto opcional, no variables del modelo (src/pipeline/basins.py)."""
    return gpd.read_file(BASINS_FILE) if BASINS_FILE.exists() else None


def get_basins_geojson() -> dict | None:
    """Cuencas para el mapa (GeoJSON en WGS84): id, cauce, superficie, si caben enteras en el terreno, si se dibujan
    (principal: al menos BASIN_MAP_MIN_KM2) y su recuadro [oeste, sur, este, norte] para encuadrarlas."""
    basins = get_basins()
    if basins is None:
        return None
    web = basins.to_crs(CRS_WEB)
    web["principal"] = web["area_km2"] >= BASIN_MAP_MIN_KM2
    web["bbox"] = [[round(v, 5) for v in geom.bounds] for geom in web.geometry]
    return json.loads(web[["id", "cauce", "area_km2", "completa", "principal", "bbox", "geometry"]].to_json())


def get_basin_streams_geojson() -> dict | None:
    """Recorrido del cauce principal de cada cuenca de alguna celda, de la cabecera a la salida, en el sentido en que
    baja el agua: GeoJSON en WGS84 con el id de la cuenca, su cauce y si se dibuja siempre (principal: al menos
    BASIN_MAP_MIN_KM2; el de una cuenca pequeña solo se ve con una celda suya seleccionada). None si no se han
    calculado.

    Solo las cuencas a las que va el agua de alguna celda (o su cauce más cercano): el rectángulo de las cuencas también
    toca cauces del sur, fuera del área, y algunos (Barranc de Pilotes, de Sabater, El Barranquet) salen con la cuenca
    del Magro, porque su línea del IGN toca el recorrido de este: dibujarlos repetiría el Magro tres veces."""
    basins = get_basins()
    if basins is None or not BASIN_STREAMS_FILE.exists():
        return None
    used = set(get_zone_basins(get_zones())["basin_id"].dropna().astype(int))
    streams = gpd.read_file(BASIN_STREAMS_FILE).merge(basins[["id", "cauce", "area_km2"]], on="id")
    streams = streams[streams["id"].isin(used)]
    streams["principal"] = streams["area_km2"] >= BASIN_MAP_MIN_KM2
    return json.loads(streams[["id", "cauce", "principal", "geometry"]].to_crs(CRS_WEB).to_json())


def get_zone_basins(zones: pd.DataFrame) -> pd.DataFrame:
    """De dónde viene el agua que puede llegar a cada celda: zone_id, drain_kind ("cauce", "mar" o "llano"),
    drain_area_km2 (superficie que drena al cauce en el punto al que va el agua de la celda) y la cuenca: basin_id,
    basin_name, basin_area_km2, basin_complete, basin_towns.

    Si el agua de la celda va al mar o se queda en el llano (hacia la Albufera por acequias), la cuenca es la del cauce
    principal más cercano (channel_name), que es el que puede desbordarse hasta ella. Sin cuencas calculadas, las
    columnas quedan vacías."""
    columns = ["zone_id", "drain_kind", "drain_area_km2", "basin_id", "basin_name", "basin_area_km2", "basin_complete",
               "basin_towns"]
    basins = get_basins()
    if basins is None or not ZONE_BASINS_FILE.exists():
        return pd.DataFrame({"zone_id": zones["zone_id"]}).reindex(columns=columns)
    own = zones[["zone_id", "channel_name"]].merge(pd.read_parquet(ZONE_BASINS_FILE), on="zone_id", how="left")
    by_ign_name = {name: basin_id for basin_id, names in zip(basins["id"], basins["cauces_ign"], strict=True)
                   for name in names.split("|")}
    drains_to_channel = own["basin_id"] > 0
    own["drain_kind"] = np.where(drains_to_channel, "cauce", own["basin_id"].map(DRAIN_KINDS))
    own["basin_id"] = own["basin_id"].where(drains_to_channel, own["channel_name"].map(by_ign_name))
    attributes = basins.rename(columns={"id": "basin_id", "cauce": "basin_name", "area_km2": "basin_area_km2",
                                        "completa": "basin_complete", "municipios_cabecera": "basin_towns"})
    own = own.merge(attributes.drop(columns=["geometry", "cauces_ign"]), on="basin_id", how="left")
    return own[columns]


def get_district_summary() -> pd.DataFrame:
    """Celdas por nivel, probabilidad media y celdas inundadas en la DANA por distrito (municipio fuera de València)."""
    zones = get_zones()
    df = get_predictions().merge(zones[["zone_id"]].assign(zona=area_unit(zones, "distrito").to_numpy()), on="zone_id")
    summary = df.pivot_table(index="zona", columns="risk_level", values="zone_id", aggfunc="count", observed=False)
    summary = summary.fillna(0).astype(int)
    summary["probabilidad_media"] = df.groupby("zona")["risk_probability"].mean().round(3)
    summary["inundadas_dana"] = df.groupby("zona")["flooded"].sum().astype(int)
    return summary.reset_index().sort_values(["Alto", "Medio"], ascending=False)


def get_zone_bounds(zone_id: int) -> list[float]:
    """Recuadro [oeste, sur, este, norte] en WGS84 de una celda."""
    zones = get_zones()
    cell = zones.loc[zones["zone_id"] == zone_id, "geometry"]
    return [float(value) for value in cell.to_crs(CRS_WEB).total_bounds]


def get_district_bounds() -> dict[str, list[float]]:
    """Recuadro [oeste, sur, este, norte] en WGS84 de las celdas de cada distrito (municipio fuera de València), con
    los mismos nombres que get_district_summary: para encuadrarlo en el mapa."""
    zones = get_zones_web()
    bounds = zones.geometry.bounds.assign(zona=area_unit(zones, "distrito").to_numpy()).groupby("zona")
    box = pd.concat([bounds["minx"].min(), bounds["miny"].min(), bounds["maxx"].max(), bounds["maxy"].max()], axis=1)
    return {zona: [float(value) for value in row] for zona, row in box.iterrows()}


@lru_cache
def get_map_grid() -> dict:
    """Cuadrícula del área piloto para el mapa del navegador, que construye ahí las celdas (un byte por celda).

    Devuelve el origen (esquina suroeste, en EPSG:25830), el tamaño de celda, filas, columnas, el huso UTM y los códigos
    de cada celda (ver SEVERITY_SHIFT) en base64, fila a fila desde el sur. Las celdas se numeran como en
    grid.build_grid: zone_id = row * cols + col + 1.
    """
    x0, y0, x1, y1 = PILOT_EXTENT
    cols, rows = len(np.arange(x0, x1, CELL_SIZE_M)), len(np.arange(y0, y1, CELL_SIZE_M))
    zones = get_zones()
    if not (zones["zone_id"] == zones["row"] * cols + zones["col"] + 1).all():
        raise ValueError("zone_id no sigue la numeración de la cuadrícula")
    utm_zone = ProjCRS(CRS).utm_zone
    if not utm_zone or not utm_zone.endswith("N"):
        raise ValueError(f"{CRS} no es una proyección UTM del hemisferio norte")

    levels = get_predictions().set_index("zone_id")["risk_level"].cat.codes + 1
    events = pd.read_parquet(FLOOD_EVENTS_FILE).set_index("zone_id")["severity"]
    severity = events.map(SEVERITY_ORDER.index).add(1).reindex(zones["zone_id"]).fillna(0).astype(np.uint8)
    codes = np.zeros(rows * cols, dtype=np.uint8)
    cell = (zones["row"] * cols + zones["col"]).to_numpy()
    codes[cell] = levels.reindex(zones["zone_id"]).to_numpy().astype(np.uint8) | (severity.to_numpy() << SEVERITY_SHIFT)
    return {"origin": [float(x0), float(y0)], "cell_m": CELL_SIZE_M, "rows": rows, "cols": cols,
            "utm_zone": int(utm_zone[:-1]), "codes": base64.b64encode(codes.tobytes()).decode("ascii")}


def get_area_outline() -> dict:
    """Área estudiada (València, L'Horta Sud y L'Horta Oest) para encuadrarla en el mapa al entrar:
    GeoJSON en WGS84 con un único (multi)polígono.

    Sale de los límites municipales del IGN que prepara la ingesta (data/preparados): los de los municipios de
    config.PILOT_COMARCAS, unidos."""
    municipalities = gpd.read_file(PREPARED_DIR / PREPARED_FILES["municipalities"]).to_crs(CRS)
    members = {name for names in PILOT_COMARCAS.values() for name in names}
    area = municipalities[municipalities["municipio"].isin(members)]
    outline = gpd.GeoDataFrame(geometry=[area.union_all().simplify(OUTLINE_SIMPLIFY_M)], crs=area.crs)
    return json.loads(outline.to_crs(CRS_WEB).to_json())


def get_area_bounds() -> list[float]:
    """Recuadro [oeste, sur, este, norte] del área estudiada en WGS84, para encuadrar el mapa al entrar."""
    outline = gpd.GeoDataFrame.from_features(get_area_outline()["features"], crs=CRS_WEB)
    return [float(value) for value in outline.total_bounds]


def get_zone_history(zone_id: int) -> pd.DataFrame:
    """Lo observado en la celda durante la DANA: severidad, fracción inundada y fuente (Copernicus EMS y/o GVA)."""
    events = pd.read_parquet(FLOOD_EVENTS_FILE)
    events = events[events["zone_id"] == int(zone_id)]
    columns = ["episode", "severity", "flooded_fraction", "source"]
    return events.assign(episode=EPISODE_NAME)[columns].reset_index(drop=True)


def find_zone(lat: float, lon: float) -> int | None:
    """Celda que contiene un punto WGS84, o None si cae fuera del piloto."""
    point = gpd.GeoSeries([Point(lon, lat)], crs=CRS_WEB).to_crs(CRS).iloc[0]
    hit = get_zones()[get_zones().contains(point)]
    return None if hit.empty else int(hit["zone_id"].iloc[0])


@lru_cache
def list_places() -> pd.DataFrame:
    """Municipios, distritos y barrios del área piloto con su centro en WGS84 (name, kind, lat, lon), para las
    sugerencias del buscador. Las celdas miden lo mismo: el centro de un lugar es la media de los centros de sus
    celdas."""
    zones = get_zones()
    centers = zones.geometry.centroid
    frames = []
    for kind, column in (("Municipio", "municipality"), ("Distrito", "district"), ("Barrio", "neighbourhood")):
        mean = pd.DataFrame({"name": zones[column], "x": centers.x, "y": centers.y}).dropna().groupby("name").mean()
        points = gpd.GeoSeries(gpd.points_from_xy(mean["x"], mean["y"]), crs=CRS).to_crs(CRS_WEB)
        frames.append(pd.DataFrame({"name": mean.index, "kind": kind, "lat": points.y.to_numpy(),
                                    "lon": points.x.to_numpy()}))
    return pd.concat(frames, ignore_index=True).drop_duplicates("name").reset_index(drop=True)


def search_places(text: str) -> pd.DataFrame:
    """Municipios, distritos o barrios cuyo nombre contiene el texto (sin distinguir mayúsculas)."""
    text = text.strip().lower()
    places = list_places()
    return places[places["name"].str.lower().str.contains(text, regex=False)] if text else places.iloc[:0]
