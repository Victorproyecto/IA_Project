"""Criterios de aceptación de la v1.0.0 (docs/ALCANCE.md), sobre los resultados versionados en app_data/.

app_data/ es la copia ligera con la que la app arranca sin data/ (Streamlit Cloud). Está en git, así que estos tests
corren también en la CI, sin los datos originales: comprueban la ficha del modelo final (CA1 a CA4) y que la app
arranca y muestra lo esencial con esos datos (CA5, CA6), además de la cuenca de cada celda de riesgo (CA8). CA7 se
comprueba con python -m src.pipeline.compare_basins, que necesita las cuencas oficiales del MITECO (data/raw).
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
APP_DATA = ROOT / "app_data"
CARD = APP_DATA / "modelos" / "model_card.json"
pytestmark = pytest.mark.skipif(not CARD.exists(), reason="sin app_data/")

# Lo que comprueba la app con app_data, en un proceso aparte: src.config fija DATA_DIR al importarse y estos tests
# comparten proceso con los que usan un directorio temporal (conftest.py)
PROBE = """
import json, os, sys
from streamlit.testing.v1 import AppTest
from src.backend import services

cells = services.get_risk_map()
risky = cells[cells["risk_level"].isin(["Medio", "Alto"])]
zone = int(cells.loc[cells["risk_level"] == "Alto", "zone_id"].iloc[0])
at = AppTest.from_file(os.path.abspath("src/frontend/app.py"), default_timeout=120)
at.session_state["zone"] = zone
at.session_state["show_details"] = True
at.run()
html = " ".join(element.proto.body for element in at.get("html"))
json.dump({
    "exceptions": [str(e.value) for e in at.exception],
    "disclaimer": any("no sustituye los avisos de las autoridades" in w.value for w in at.warning),
    "level_text": "Riesgo alto" in html,
    "version": any(services.get_model_card()["model_version"] in m.value for m in at.markdown),
    "risky": len(risky), "risky_with_basin": int(risky["basin_id"].notna().sum()),
}, sys.stdout)
"""


@pytest.fixture(scope="module")
def card() -> dict:
    return json.loads(CARD.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def app_with_app_data() -> dict:
    """Ejecuta la app con DATA_DIR=app_data y devuelve lo que muestra (ver PROBE)."""
    env = {**os.environ, "DATA_DIR": str(APP_DATA)}
    result = subprocess.run([sys.executable, "-c", PROBE], cwd=ROOT, env=env, capture_output=True, text=True,
                            timeout=600, check=True)
    return json.loads(result.stdout.strip().splitlines()[-1])


def test_ca1_ca2_recall_and_f1_meet_the_targets(card):
    validation = card["models"][card["chosen_model"]]["validation"]
    assert validation["recall"] >= card["success_criteria"]["recall_target"] == 0.80
    assert validation["f1"] >= card["success_criteria"]["f1_target"] == 0.70


def test_ca3_f1_clearly_beats_marking_everything(card):
    validation = card["models"][card["chosen_model"]]["validation"]
    assert validation["f1"] >= card["mark_all_f1"] + 0.2


def test_ca4_external_test_is_declared(card):
    external = card["external_test"]
    assert external["region"] and external["test_cells"] > 0
    assert {"f1", "roc_auc"} <= set(external["model"]) and "mark_all_f1" in external


def test_ca5_ca6_app_starts_with_app_data_and_shows_the_essentials(app_with_app_data):
    assert app_with_app_data["exceptions"] == []
    assert app_with_app_data["disclaimer"]
    assert app_with_app_data["level_text"]
    assert app_with_app_data["version"]


def test_ca8_risky_cells_have_a_basin(app_with_app_data):
    assert app_with_app_data["risky_with_basin"] >= 0.99 * app_with_app_data["risky"]
