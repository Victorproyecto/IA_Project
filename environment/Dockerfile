# Una imagen con varios puntos de entrada: all (por defecto: lo que falte y la aplicación), ingest, pipeline,
# train, app y test
FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 DATA_DIR=/app/data STREAMLIT_SERVER_ADDRESS=0.0.0.0

# rasterio necesita libexpat en la imagen slim
RUN apt-get update && apt-get install -y --no-install-recommends libexpat1 && rm -rf /var/lib/apt/lists/*

COPY environment/requirements.txt environment/requirements.txt
RUN pip install --no-cache-dir -r environment/requirements.txt

COPY pytest.ini .
COPY .streamlit/ .streamlit/
COPY src/ src/
# Copia ligera de los resultados: la app arranca con ella si no hay data/ (y los tests de aceptación la usan)
COPY app_data/ app_data/
COPY tests/ tests/
COPY environment/entrypoint.sh /entrypoint.sh
# Sin USER: el entrypoint arranca como root y pasa enseguida al usuario dueño de data/ (nunca ejecuta nada como root)
RUN chmod +x /entrypoint.sh && useradd --create-home dana && mkdir -p /app/data && chown -R dana /app

VOLUME /app/data
EXPOSE 8501
ENTRYPOINT ["/entrypoint.sh"]
CMD ["all"]
