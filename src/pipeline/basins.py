"""Cuencas vertientes: de dónde viene el agua que llega a cada celda. Uso: python -m src.pipeline.basins

En la DANA de 2024 el agua que inundó L'Horta Sud bajó por los barrancos desde su cuenca alta (Chiva, Cheste,
Turís...), fuera del área piloto, donde cayó la lluvia extrema. La lluvia actúa a escala de cuenca, no de celda: este
módulo dice a qué cauce va el agua de cada celda y qué cuenca recoge ese cauce. Es contexto para la ficha de la celda y
el mapa, no una variable del modelo.

1. Terreno a BASIN_RES_M de toda la zona de las cuencas (config.BASINS_EXTENT): el MDT05 del IGN donde lo hay y, al
   oeste, donde no llega, Copernicus DEM GLO-30.
2. Los cauces principales (los mismos que la altura sobre el cauce) y el mar se rebajan en el terreno; pysheds da la
   dirección del flujo (D8).
3. Cada píxel sigue el flujo hasta su desagüe: el primer píxel de cauce o de mar de su camino. Se guarda cuánta
   superficie drena a ese punto.
4. Para cada río al que va agua del área piloto (los tramos que el IGN llama distinto se agrupan:
   config.CHANNEL_GROUPS), su cuenca aguas arriba del punto más bajo al que llega esa agua: polígono, superficie,
   si queda entera dentro del terreno y municipios de cabecera.
5. El recorrido de su cauce principal: desde la salida, aguas arriba por el píxel que más superficie recoge, hasta
   la cabecera. Se guarda de la cabecera a la salida, en el sentido en que baja el agua.

Salida: data/preparados/cuencas_vertientes.gpkg, cauces_cuencas.gpkg (paso 5) y desague_cuencas.tif (recortado al
área piloto; banda 1: cuenca del desagüe, 0 si no llega a un cauce con nombre y -1 si va al mar; banda 2: km2 que
drenan al desagüe). Con data/procesados/zones.parquet ya generado, escribe además zone_basins.parquet (una fila por
celda).
"""

import logging

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from rasterio.enums import Resampling
from rasterio.features import rasterize, shapes
from rasterio.merge import merge
from rasterio.warp import reproject
from rasterio.windows import from_bounds
from rasterio.windows import transform as window_transform
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import breadth_first_order
from shapely.geometry import LineString, box, shape
from shapely.ops import unary_union

from src.config import (
    BASIN_RES_M, BASIN_STREAMS_FILE, BASINS_EXTENT, BASINS_FILE, CHANNEL_GROUPS, CRS, DRAINAGE_FILE, PILOT_EXTENT,
    RAW_DIR, SEA_ALTITUDE_M, ZONE_BASINS_FILE, ZONES_FILE,
)
from src.pipeline.ingest import HAND_BURN_M, _files, flow_direction, flow_targets, main_channels, path_ends

log = logging.getLogger("basins")

NO_DATA = -9999.0
M2_PER_KM2 = 1_000_000
# Códigos de la banda 1 de desague_cuencas.tif cuando el agua no llega a un cauce con nombre
SEA, NO_CHANNEL = -1, 0
# El contorno de cada cuenca se simplifica a esta tolerancia: de sobra para verlo a la escala de una cuenca
SIMPLIFY_M = 50
# Municipios de cabecera: los que ocupan al menos esta fracción de la cuenca, de mayor a menor altitud media
HEADWATER_MIN_SHARE = 0.05
HEADWATER_TOWNS = 4
# El recorrido del cauce principal empieza donde ya recoge esta superficie (más arriba son vaguadas sin cauce), o esta
# fracción de su cuenca si es pequeña (para que también tenga recorrido), y se simplifica a esta tolerancia
STREAM_HEAD_KM2 = 1
STREAM_HEAD_SHARE = 0.05
STREAM_SIMPLIFY_M = 25


def terrain() -> tuple[np.ndarray, object]:
    """Altitud (m, NaN sin datos) de BASINS_EXTENT a BASIN_RES_M y su transformación: MDT05 donde hay y, donde no,
    GLO-30."""
    sources = [rasterio.open(f) for f in _files("cnig_mdt05", "PNOA_MDT05_*.tif")]
    mosaic, transform = merge(sources, bounds=BASINS_EXTENT, res=BASIN_RES_M, resampling=Resampling.average,
                              nodata=NO_DATA)
    for src in sources:
        src.close()
    mdt = np.where(mosaic[0] == NO_DATA, np.nan, mosaic[0]).astype(float)
    glo = np.full(mdt.shape, np.nan)
    with rasterio.open(_files("copernicus_dem_glo30", "Copernicus_DSM_*.tif")[0]) as src:
        reproject(rasterio.band(src, 1), glo, dst_transform=transform, dst_crs=CRS, resampling=Resampling.average,
                  dst_nodata=np.nan)
    log.info("terreno %s: %.1f %% de Copernicus DEM GLO-30", mdt.shape, 100 * np.mean(np.isnan(mdt) & ~np.isnan(glo)))
    return np.where(np.isnan(mdt), glo, mdt), transform


def upstream_pixels(target: np.ndarray) -> np.ndarray:
    """Número de píxeles cuya agua pasa por cada píxel, él incluido (acumulación del flujo). Se recorre la red desde las
    cabeceras: cada píxel se suma a su destino cuando ya ha recibido todo lo que le llega."""
    n = target.size
    flows = target != np.arange(n)
    count = np.ones(n, dtype=np.int64)
    pending = np.bincount(target[flows], minlength=n)
    front = np.nonzero(flows & (pending == 0))[0]
    while front.size:
        dest = target[front]
        np.add.at(count, dest, count[front])
        np.subtract.at(pending, dest, 1)
        dest = np.unique(dest)
        front = dest[flows[dest] & (pending[dest] == 0)]
    return count


def upstream_graph(target: np.ndarray) -> csr_matrix:
    """Red de flujo al revés (de cada píxel a los que vierten en él), para recorrer una cuenca desde su salida."""
    n = target.size
    source = np.arange(n)
    flows = target != source
    return csr_matrix((np.ones(flows.sum(), dtype=np.int8), (target[flows], source[flows])), shape=(n, n))


def catchment(graph: csr_matrix, outlet: int) -> np.ndarray:
    """Píxeles (índices planos) cuya agua pasa por la salida indicada, ella incluida."""
    return breadth_first_order(graph, outlet, directed=True, return_predecessors=False)


def main_stem(graph: csr_matrix, count: np.ndarray, outlet: int, min_pixels: int) -> list[int]:
    """Píxeles del cauce principal que llega a la salida, de la cabecera a la salida: desde la salida se sube por el
    píxel vecino que más superficie recoge, mientras recoja al menos min_pixels."""
    path = [outlet]
    while True:
        sources = graph.indices[graph.indptr[path[-1]]:graph.indptr[path[-1] + 1]]
        if sources.size == 0:
            break
        upstream = sources[np.argmax(count[sources])]
        if count[upstream] < min_pixels:
            break
        path.append(int(upstream))
    return path[::-1]


def _headwater_towns(cells: np.ndarray, municipality: np.ndarray, names: list[str], altitude: np.ndarray) -> str:
    """Municipios que ocupan al menos HEADWATER_MIN_SHARE de la cuenca, de mayor a menor altitud media en ella."""
    ids = municipality[cells]
    share = np.bincount(ids, minlength=len(names) + 1) / cells.size
    height = np.bincount(ids, weights=np.nan_to_num(altitude[cells]), minlength=len(names) + 1) / np.maximum(
        np.bincount(ids, minlength=len(names) + 1), 1)
    keep = [i for i in np.argsort(-height) if i > 0 and share[i] >= HEADWATER_MIN_SHARE]
    return ", ".join(names[i - 1] for i in keep[:HEADWATER_TOWNS])


def available() -> bool:
    """Si está el terreno que necesitan las cuencas: el Copernicus DEM GLO-30 (el MDT05 lo necesita ya la ingesta)."""
    return any((RAW_DIR / "copernicus_dem_glo30").glob("Copernicus_DSM_*.tif"))


def build() -> None:
    """Escribe cuencas_vertientes.gpkg y desague_cuencas.tif en data/preparados (ver la cabecera del módulo)."""
    altitude, transform = terrain()
    shape_ = altitude.shape
    # Un río = todos los tramos con su nombre (o los de su grupo). En una confluencia, el píxel que tocan dos cauces se
    # queda con el más largo: se dibujan de menor a mayor longitud total y el último gana
    channels = main_channels()
    channels["rio"] = channels["nombre"].map(CHANNEL_GROUPS).fillna(channels["nombre"])
    channels["longitud"] = channels.length.groupby(channels["rio"]).transform("sum")
    channels = channels.sort_values("longitud")
    channel_names = sorted(channels["rio"].unique())
    ign_names = channels.groupby("rio")["nombre"].agg(lambda n: "|".join(sorted(set(n))))
    channel_id = rasterize(((geom, channel_names.index(name) + 1) for geom, name in zip(channels.geometry,
                           channels["rio"], strict=True)), out_shape=shape_, transform=transform, all_touched=True,
                           dtype="int32").ravel()
    sea = (altitude <= SEA_ALTITUDE_M).ravel()
    drain = ((channel_id > 0) | sea) & ~np.isnan(altitude.ravel())
    burned = np.where(drain.reshape(shape_), altitude - HAND_BURN_M, altitude)
    target = flow_targets(flow_direction(burned, transform, CRS))
    count = upstream_pixels(target)
    end = path_ends(target, drain)
    pixel_km2 = BASIN_RES_M ** 2 / M2_PER_KM2

    # Desagüe de cada píxel del área piloto y, por cauce, su punto más bajo (el que más superficie recoge)
    window = from_bounds(*PILOT_EXTENT, transform=transform).round_offsets().round_lengths()
    rows, cols = window.toslices()
    pilot = np.arange(altitude.size).reshape(shape_)[rows, cols].ravel()
    pilot_end = end[pilot]
    to_channel = drain[pilot_end] & (channel_id[pilot_end] > 0)
    outlets = (pd.DataFrame({"end": pilot_end[to_channel], "channel": channel_id[pilot_end[to_channel]]})
               .drop_duplicates("end").assign(count=lambda d: count[d["end"]])
               .sort_values("count").groupby("channel").tail(1).sort_values("count", ascending=False))

    municipalities = gpd.read_file(_files("cnig_limites_municipales", "recintos_municipales_*.shp")[0],
                                   bbox=gpd.GeoSeries([box(*BASINS_EXTENT)], crs=CRS)).to_crs(CRS)
    town_names = list(municipalities["NAMEUNIT"])
    town = rasterize(((geom, i + 1) for i, geom in enumerate(municipalities.geometry)), out_shape=shape_,
                     transform=transform, dtype="int32").ravel()

    graph = upstream_graph(target)
    basins, basin_of_channel = [], {}
    edge = np.zeros(shape_, dtype=bool)
    edge[[0, -1], :] = edge[:, [0, -1]] = True
    for basin_id, (outlet, channel) in enumerate(zip(outlets["end"], outlets["channel"], strict=True), start=1):
        cells = catchment(graph, outlet)
        mask = np.zeros(altitude.size, dtype=bool)
        mask[cells] = True
        polygon = unary_union([shape(geom) for geom, value in shapes(mask.reshape(shape_).astype("uint8"),
                                                                       mask=mask.reshape(shape_), transform=transform)
                               if value == 1]).simplify(SIMPLIFY_M)
        name = channel_names[channel - 1]
        basins.append({"id": basin_id, "cauce": name, "cauces_ign": ign_names[name],
                       "area_km2": round(cells.size * pixel_km2, 1),
                       "completa": not bool((mask.reshape(shape_) & edge).any()),
                       "municipios_cabecera": _headwater_towns(cells, town, town_names, altitude.ravel()),
                       "geometry": polygon})
        basin_of_channel[channel] = basin_id
    basins = gpd.GeoDataFrame(basins, crs=CRS)
    basins.to_file(BASINS_FILE, driver="GPKG")
    # Recorrido del cauce principal de cada cuenca (centros de los píxeles, en el sentido del agua)
    streams = []
    for basin_id, outlet, area_km2 in zip(basins["id"], outlets["end"], basins["area_km2"], strict=True):
        head_pixels = max(2, round(min(STREAM_HEAD_KM2, STREAM_HEAD_SHARE * area_km2) / pixel_km2))
        rows_, cols_ = np.divmod(np.array(main_stem(graph, count, outlet, head_pixels)), shape_[1])
        xs, ys = transform * (cols_ + 0.5, rows_ + 0.5)
        if len(xs) > 1:
            line = LineString(zip(xs, ys, strict=True)).simplify(STREAM_SIMPLIFY_M)
            streams.append({"id": basin_id, "geometry": line})
    gpd.GeoDataFrame(streams, crs=CRS).to_file(BASIN_STREAMS_FILE, driver="GPKG")
    for b in basins.itertuples():
        log.info("cuenca %d %s: %.1f km2%s; cabecera: %s", b.id, b.cauce, b.area_km2, "" if b.completa
                 else " (no cabe entera en el terreno)", b.municipios_cabecera)

    # Por píxel del área piloto: cuenca de su desagüe y km2 que drenan a él
    code = np.full(pilot.size, NO_CHANNEL, dtype="float32")
    code[to_channel] = pd.Series(channel_id[pilot_end[to_channel]]).map(basin_of_channel).to_numpy()
    code[sea[pilot_end] & ~to_channel] = SEA
    area = np.where(drain[pilot_end], count[pilot_end] * pixel_km2, np.nan).astype("float32")
    with rasterio.open(DRAINAGE_FILE, "w", driver="GTiff", height=window.height, width=window.width, count=2,
                       dtype="float32", crs=CRS, transform=window_transform(window, transform),
                       nodata=np.nan, compress="deflate") as dst:
        dst.write(code.reshape(window.height, window.width), 1)
        dst.write(area.reshape(window.height, window.width), 2)


def assign(zones: gpd.GeoDataFrame) -> pd.DataFrame:
    """Cuenca del desagüe de cada celda (basin_id: id de cuencas_vertientes, 0 sin cauce con nombre, -1 mar) y km2 que
    drenan a ese desagüe, en el centro de la celda."""
    centers = zones.geometry.centroid
    with rasterio.open(DRAINAGE_FILE) as src:
        values = np.array(list(src.sample(zip(centers.x, centers.y, strict=True))))
    return pd.DataFrame({"zone_id": zones["zone_id"].to_numpy(),
                         "basin_id": np.nan_to_num(values[:, 0], nan=NO_CHANNEL).astype(int),
                         "drain_area_km2": values[:, 1].round(1)})


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    build()
    if ZONES_FILE.exists():
        zones = gpd.read_parquet(ZONES_FILE)
        assign(zones).to_parquet(ZONE_BASINS_FILE)
        log.info("zone_basins: %d celdas", len(zones))


if __name__ == "__main__":
    main()
