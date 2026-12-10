"""Arranque con un solo comando: python -m src.launch (en Docker, docker compose up).

Hace solo los pasos que falten y abre la aplicación:
1. Datos originales: si no hay data/raw, descarga el zip de Google Drive (data/raw.zip) y lo descomprime.
2. data/raw -> data/preparados (ingest), si falta algún fichero preparado.
3. data/preparados -> data/procesados (run), si faltan las celdas o la tabla de entrenamiento.
4. Entrenamiento y predicciones (train), si faltan la ficha del modelo o las predicciones.
5. Aplicación Streamlit en http://localhost:8501.

Para repetir un paso, se borra su carpeta de salida (por ejemplo, data/procesados) y se vuelve a lanzar.
"""

import logging
import os
import subprocess
import sys
import zipfile
from pathlib import Path

from src.config import (
    DATA_DIR, MODEL_CARD_FILE, PREDICTIONS_DIR, PREPARED_DIR, PREPARED_FILES, RAW_DIR, TRAINING_FILE, ZONES_FILE,
)

log = logging.getLogger("launch")

# Zip de los datos originales (2,0 GB) en Google Drive: contiene la carpeta raw/
DRIVE_FILE_ID = "176-uFyjY6HrutmeO81buOrQoFvy12swU"
DRIVE_URL = f"https://drive.google.com/file/d/{DRIVE_FILE_ID}/view"
ZIP_FILE = DATA_DIR / "raw.zip"
APP = Path(__file__).resolve().parent / "frontend" / "app.py"


def raw_data() -> None:
    """Descarga y descomprime los datos originales si no están (data/raw)."""
    if RAW_DIR.is_dir() and any(RAW_DIR.iterdir()):
        return
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not ZIP_FILE.exists():
        import gdown

        log.info("descargando los datos originales de Google Drive (2,0 GB) en %s", ZIP_FILE)
        if not gdown.download(id=DRIVE_FILE_ID, output=str(ZIP_FILE)):
            sys.exit(f"No se han podido descargar los datos. Descarga el zip a mano de {DRIVE_URL}, déjalo en "
                     f"{ZIP_FILE} y vuelve a lanzar el arranque.")
    log.info("descomprimiendo %s", ZIP_FILE)
    with zipfile.ZipFile(ZIP_FILE) as archive:
        archive.extractall(DATA_DIR)


def step(module: str, done: bool) -> None:
    """Ejecuta un paso del pipeline (python -m <module>) si su salida no está; se para si falla."""
    if done:
        log.info("%s: ya hecho, se salta", module)
        return
    log.info("%s: empieza", module)
    subprocess.run([sys.executable, "-m", module], check=True)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    raw_data()
    step("src.pipeline.ingest", all((PREPARED_DIR / name).exists() for name in PREPARED_FILES.values()))
    step("src.pipeline.run", ZONES_FILE.exists() and TRAINING_FILE.exists())
    step("src.pipeline.train", MODEL_CARD_FILE.exists() and PREDICTIONS_DIR.is_dir() and any(PREDICTIONS_DIR.iterdir()))
    log.info("aplicación en http://localhost:8501")
    os.execvp(sys.executable, [sys.executable, "-m", "streamlit", "run", str(APP), "--server.headless", "true"])


if __name__ == "__main__":
    main()
