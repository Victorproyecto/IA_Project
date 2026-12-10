"""Integración: la aplicación arranca con los Parquet generados y muestra lo esencial de cada pestaña y la ficha
técnica de una celda."""

from streamlit.testing.v1 import AppTest

from src.backend import services

APP = "../src/frontend/app.py"
TIMEOUT_S = 60


def test_app_loads_with_disclaimer_tabs_and_rain_help(built_data):
    """Arranca la app una sola vez: aviso de que no sustituye a las autoridades, las tres pestañas, la ayuda "¿Y la
    lluvia?" (por qué el mapa no la usa y dónde mirar los avisos oficiales) y las limitaciones del modelo a la vista."""
    at = AppTest.from_file(APP, default_timeout=TIMEOUT_S).run()
    assert not at.exception
    assert any("no sustituye los avisos de las autoridades" in w.value for w in at.warning)
    assert [tab.label for tab in at.tabs] == ["Mapa", "Por municipio", "Modelo y datos"]
    assert any("no usa la lluvia" in m.value and "avisos de AEMET" in m.value for m in at.markdown)
    assert "#### Limitaciones" in [m.value for m in at.markdown]


def test_technical_sheet_opens_for_a_cell(built_data):
    """Con una celda elegida y "Ficha técnica" pulsado, la ventana muestra su lugar, los indicadores y el terreno."""
    zone_id = int(services.get_risk_map()["zone_id"].iloc[0])
    at = AppTest.from_file(APP, default_timeout=TIMEOUT_S)
    at.session_state["zone"] = zone_id
    at.session_state["show_details"] = True
    at.run()
    assert not at.exception
    sheet = " ".join(element.proto.body for element in at.get("html"))
    assert "inundai-sheet-place" in sheet
    assert "Probabilidad de inundarse" in sheet and "Terreno de la celda" in sheet
