"""Cuencas vertientes: red de flujo, acumulación, desagüe de cada píxel y cuenca de una salida, sobre una red pequeña
hecha a mano (no necesitan datos). Y, con los datos del recorte, que cada celda tiene su desagüe."""

import numpy as np
import pandas as pd

from src import config
from src.pipeline import basins
from src.pipeline.ingest import flow_targets, path_ends

# Rejilla de 3 x 3 (índices 0..8, fila a fila). El agua de la columna izquierda y la del centro baja hasta la fila de
# abajo y va hacia la derecha hasta el píxel 8, la salida; la columna derecha baja directamente a 8.
#   0 1 2        v v v
#   3 4 5        v v v
#   6 7 8        -> -> ,
EAST, SOUTH = 1, 4  # códigos D8 de pysheds
FLOWDIR = np.array([[SOUTH, SOUTH, SOUTH], [SOUTH, SOUTH, SOUTH], [EAST, EAST, 0]])


def test_flow_targets_follow_d8_codes():
    target = flow_targets(FLOWDIR)
    assert target.tolist() == [3, 4, 5, 6, 7, 8, 7, 8, 8]


def test_upstream_pixels_count_everything_that_passes():
    count = basins.upstream_pixels(flow_targets(FLOWDIR))
    # La salida recibe toda la rejilla; 7 recibe la columna izquierda y la del centro (6 píxeles)
    assert count[8] == 9 and count[7] == 6 and count[6] == 3 and count[0] == 1


def test_path_ends_stop_at_the_first_drain():
    target = flow_targets(FLOWDIR)
    drain = np.zeros(9, dtype=bool)
    drain[[7, 8]] = True  # un cauce en la fila de abajo
    end = path_ends(target, drain)
    assert end[0] == 7 and end[1] == 7 and end[2] == 8 and end[8] == 8


def test_catchment_of_an_outlet():
    graph = basins.upstream_graph(flow_targets(FLOWDIR))
    assert set(basins.catchment(graph, 7)) == {0, 1, 3, 4, 6, 7}
    assert set(basins.catchment(graph, 8)) == set(range(9))


def test_main_stem_goes_up_the_largest_flow_and_ends_at_the_outlet():
    target = flow_targets(FLOWDIR)
    graph, count = basins.upstream_graph(target), basins.upstream_pixels(target)
    # Desde 8 se sube por 7 (recoge 6 píxeles, más que 5) y luego por la columna izquierda (6 recoge más que 4)
    assert basins.main_stem(graph, count, 8, min_pixels=1) == [0, 3, 6, 7, 8]
    assert basins.main_stem(graph, count, 8, min_pixels=3) == [6, 7, 8]


def test_every_zone_has_a_drain(built_data):
    """Cada celda del recorte tiene desagüe (un cauce con cuenca, el mar o el llano) y, si va a un cauce, la cuenca que
    le corresponde existe."""
    if not config.ZONE_BASINS_FILE.exists():
        import pytest

        pytest.skip("sin cuencas vertientes en data/preparados (python -m src.pipeline.basins)")
    zones = pd.read_parquet(config.ZONES_FILE)
    zone_basins = pd.read_parquet(config.ZONE_BASINS_FILE)
    assert len(zone_basins) == len(zones) and set(zone_basins["zone_id"]) == set(zones["zone_id"])
    assert zone_basins["basin_id"].ge(basins.SEA).all()
    import geopandas as gpd

    ids = set(gpd.read_file(config.BASINS_FILE)["id"])
    assert set(zone_basins.loc[zone_basins["basin_id"] > 0, "basin_id"]) <= ids
