"""Comparación de nuestras cuencas con las oficiales del MITECO. Uso: python -m src.pipeline.compare_basins

Nuestras cuencas (src/pipeline/basins.py) salen del relieve: una por cauce con nombre del IGN al que va el agua del
área piloto. Aquí se comparan con las "Subcuencas de ríos completos clasificadas según Pfafstetter modificado" del
MITECO (vertiente sur del Mediterráneo), que tienen una cuenca por río o barranco, afluentes incluidos. Para cada
cuenca nuestra que usa alguna celda se busca la oficial que más se le parece (mayor intersección sobre unión, IoU,
con la oficial recortada al terreno de las cuencas) y se mide qué parte de la nuestra cae dentro de ella. Si el MITECO
parte en varias lo que para nosotros es una (config.MITECO_BASIN_GROUPS), se compara con su unión.

Entrada: data/raw/miteco_cuencas/rios_completos_med_sur/M_cuencas_rios_Med_Sur.shp (docs/DATOS.md).
Salida: data/procesados/comparacion_cuencas_miteco.csv y un resumen en el registro.
"""

import logging

import geopandas as gpd
import pandas as pd

from src.backend import services
from src.config import BASINS_EXTENT, CRS, MITECO_BASIN_GROUPS, MITECO_BASINS_FILE, PROCESSED_DIR

log = logging.getLogger("compare_basins")

OUTPUT_FILE = PROCESSED_DIR / "comparacion_cuencas_miteco.csv"
M2_PER_KM2 = 1_000_000
# Una cuenca nuestra "coincide" si al menos esta parte de ella cae dentro de su oficial
INSIDE_OK = 0.8


def compare() -> pd.DataFrame:
    """Una fila por cuenca nuestra con celdas: la oficial más parecida, superficies, IoU y parte dentro."""
    official = gpd.read_file(MITECO_BASINS_FILE, bbox=BASINS_EXTENT).to_crs(CRS)
    official = official[official["nom_rio_1"].notna()].reset_index(drop=True)
    clipped = official.geometry.clip_by_rect(*BASINS_EXTENT)
    cells = services.get_risk_map()["basin_name"].value_counts()
    ours = services.get_basins()
    ours = ours[ours["cauce"].isin(cells.index)]
    rows = []
    for basin in ours.itertuples():
        if basin.cauce in MITECO_BASIN_GROUPS:
            names = MITECO_BASIN_GROUPS[basin.cauce]
            parts = official["nom_rio_1"].isin(names)
            shape, name = clipped[parts].union_all(), " + ".join(names)
            code, area = " + ".join(official.loc[parts, "pfafrio"]), official.geometry[parts].union_all().area
        else:
            iou = clipped.intersection(basin.geometry).area / clipped.union(basin.geometry).area
            best = iou.idxmax()
            shape, name = clipped[best], official.at[best, "nom_rio_1"]
            code, area = official.at[best, "pfafrio"], official.geometry[best].area
        common = shape.intersection(basin.geometry).area
        rows.append({"cuenca": basin.cauce, "km2": basin.area_km2, "completa": basin.completa, "oficial": name,
                     "pfafstetter": code, "km2_oficial": round(area / M2_PER_KM2, 1),
                     "iou": round(common / shape.union(basin.geometry).area, 2),
                     "dentro": round(common / basin.geometry.area, 2), "celdas": int(cells[basin.cauce])})
    return pd.DataFrame(rows).sort_values("km2", ascending=False)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    if not MITECO_BASINS_FILE.exists():
        log.warning("sin %s: descárgalo según docs/DATOS.md", MITECO_BASINS_FILE)
        return
    table = compare()
    table.to_csv(OUTPUT_FILE, index=False)
    share = table.loc[table["dentro"] >= INSIDE_OK, "celdas"].sum() / table["celdas"].sum()
    log.info("%d cuencas; el %.0f %% de las celdas está en una cuenca que cae al menos un %.0f %% dentro de su oficial",
             len(table), 100 * share, 100 * INSIDE_OK)
    for row in table[table["dentro"] < INSIDE_OK].itertuples():
        log.info("coincide peor: %s (%.0f %% dentro de %s, %d celdas)", row.cuenca, 100 * row.dentro, row.oficial,
                 row.celdas)
    log.info("escrito %s", OUTPUT_FILE)


if __name__ == "__main__":
    main()
