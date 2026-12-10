# INUNDAI

**INUNDAI** (inundación + IA; en las entregas de las fases 0 a 2, "DANA Predictor"). Mapa de susceptibilidad a
inundación en València, L'Horta Sud y L'Horta Oest, aprendido de la DANA de 2024, con datos reales de fuentes oficiales.

> Prototipo académico informativo. No sustituye los avisos de las autoridades.

**Aplicación en línea:** [iaproject-fbhncgzyk47ce3xhak4z7k.streamlit.app](https://iaproject-fbhncgzyk47ce3xhak4z7k.streamlit.app/)
(Streamlit Community Cloud; si lleva tiempo sin visitas, tarda un poco en despertar).

Alcance, lo que no hace y criterios de aceptación de la v1.0.0: [docs/ALCANCE.md](docs/ALCANCE.md).

## Qué hace

Para cada celda de 100 m de los 22 municipios del área piloto calcula la probabilidad de que se inunde en un episodio
como la DANA del 29-10-2024 y la clasifica como **Bajo, Medio o Alto**. Usa 9 variables del terreno: altitud,
pendiente, % de suelo sellado, distancia al cauce principal, altura sobre el cauce (HAND) y 4 tipos de geología
(IGME). Aprende de las zonas que se inundaron en la DANA según Copernicus EMS (satélite) y la huella oficial de la GVA.
Los mapas oficiales de peligrosidad (PATRICOVA y SNCZI) no son variables: son la referencia con la que se compara.

Es un mapa fijo de susceptibilidad aprendido de un solo episodio, no una predicción en tiempo real: no usa la lluvia y
no generaliza a otra cuenca (ver [Modelo](#modelo) y [docs/ALCANCE.md](docs/ALCANCE.md)).

## Cómo se usa

- **Mapa.** Busca una calle, un barrio o un municipio, o pulsa en el mapa. La tarjeta de la celda dice su nivel de
  riesgo, si se inundó en la DANA y adónde va su agua; "Ficha técnica" abre las cifras: probabilidad, posición frente
  al resto del área, terreno, mapas oficiales y de dónde viene el agua.
- **Capas.** Riesgo estimado, lo que se inundó en la DANA de 2024 y las cuencas: el cauce de cada una con flechas en el
  sentido del agua y, con una celda elegida, su cuenca resaltada.
- **¿Y la lluvia?** Por qué el mapa no la usa y dónde consultar los avisos oficiales (AEMET, SAIH del Júcar, 112).
- **Por municipio.** El reparto de las celdas de cada municipio (o distrito de València) entre los tres niveles y lo
  que se inundó en la DANA. Al pulsar un municipio, el mapa lo encuadra. Debajo, la tabla de todas las celdas y su CSV.
- **Modelo y datos.** Qué tal acierta, frente a los mapas oficiales dentro y fuera del área, sus limitaciones, qué
  variables pesan más, las fuentes con su licencia y, plegados, los detalles técnicos.
- Tema claro u oscuro con el botón de la cabecera. Funciona también en el móvil.

## Requisitos

- Python 3.12 (o Docker)
- Unos 5 GB libres: el zip de los datos originales ocupa 2,0 GB y descomprimido 2,2 GB
- Conexión a internet en el navegador, porque el mapa de fondo (OpenStreetMap), la librería del mapa (MapLibre) y
  las sugerencias de direcciones (CartoCiudad) se cargan desde la red
- Los datos originales, que no van en git: un zip en
  [Google Drive](https://drive.google.com/file/d/176-uFyjY6HrutmeO81buOrQoFvy12swU/view) que el arranque descarga y
  descomprime solo en `data/raw/` (detalle en [docs/DATOS.md](docs/DATOS.md))

No hace falta ninguna variable de entorno. `.env.example` solo documenta `DATA_DIR`, opcional.

## Arranque con un solo comando

```bash
git clone https://github.com/Victorproyecto/IA_Project.git
cd IA_Project
docker compose up                 # http://localhost:8501
```

La primera vez hace todo lo que falta y luego abre la aplicación: descarga el zip de los datos de Google Drive
(2,0 GB) en `data/raw.zip` y lo descomprime, prepara los datos y las cuencas (`ingest`), construye las celdas (`run`) y
entrena (`train`). Las siguientes veces se salta lo que ya está y arranca directamente la aplicación. Para repetir un
paso, se borra su carpeta de salida (por ejemplo, `data/procesados`). Los tiempos de una ejecución completa están en
[docs/evidencias/](docs/evidencias/).

Si la descarga de Google Drive falla (Drive limita las descargas grandes), se descarga el zip a mano desde el enlace de
arriba, se deja en `data/raw.zip` y se vuelve a lanzar.

Sin Docker, el mismo arranque con Python:

```bash
python3 -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r environment/requirements.txt
python -m src.launch              # http://localhost:8501
```

### Solo la aplicación, sin los datos originales

`app_data/` (4 MB, en git) es una copia ligera de los resultados: lo que la aplicación lee para mostrarse. Si no hay
`data/procesados`, la aplicación la usa sola, sin descargar nada:

```bash
pip install -r environment/requirements.txt
streamlit run src/frontend/app.py
```

Así se despliega en Streamlit Community Cloud, que no ejecuta el pipeline.

### Paso a paso

```bash
python -m src.pipeline.ingest           # 1. data/raw -> data/preparados: fuentes, altura sobre el cauce y cuencas
python -m src.pipeline.run              # 2. data/preparados -> data/procesados (celdas, variables, etiquetas)
python -m src.pipeline.train            # 3. entrena, valida y predice -> data/modelos y data/procesados
python -m src.pipeline.compare_basins   # 4. (opcional) compara las cuencas con las oficiales del MITECO
streamlit run src/frontend/app.py       # 5. aplicación en http://localhost:8501

python -m pytest                        # tests (~1 min)
```

Con Docker, los mismos pasos sueltos: `docker compose run --rm ingest` (también `pipeline`, `train` y `test`).

## Tests

- **Con los datos preparados** (en local): el pipeline y un entrenamiento rápido sobre un recorte pequeño del área, y
  la aplicación con esos resultados. Comprueban que el proceso funciona y que los datos son coherentes.
- **Criterios de aceptación** (`tests/test_aceptacion.py`): la ficha del modelo final y la aplicación arrancando con
  `app_data/`. Como `app_data/` está en git, corren también en la integración continua de GitHub, que no tiene los
  datos originales.
- Registro de una ejecución completa de la receta, con sus resultados: [docs/evidencias/](docs/evidencias/).

## Arquitectura

Diagrama completo: [docs/arquitectura.png](docs/arquitectura.png).

```
data/raw -ingest-> data/preparados -run-> data/procesados -train-> data/modelos + predicciones
(Google Drive; nada de data/ va en git)                                   |
                                   frontend (Streamlit) <-- backend (services.py)
                                   (sin data/: app_data/, copia ligera en git)
```

- **Pipeline** (por lotes): prepara los datos, calcula las cuencas, construye las celdas y entrena. Escribe Parquet y
  GeoParquet.
- **Backend**: única puerta de acceso a los resultados del pipeline.
- **Frontend**: Streamlit, con cuatro componentes JavaScript propios: el mapa de celdas (MapLibre GL JS), el buscador
  con sugerencias (CartoCiudad, del IGN), la tabla por municipio y el botón de tema. Solo lee los resultados a través
  del backend.

## Estructura

```
src/
|-- config.py              # rutas, ficheros, áreas (en metros), parámetros del pipeline y criterios de éxito
|-- launch.py              # arranque con un solo comando: lo que falte del pipeline y la aplicación
|-- pipeline/
|   |-- ingest.py          # data/raw -> data/preparados: recorta y unifica las fuentes; altura sobre el cauce
|   |-- basins.py          # cuencas vertientes y cauce de cada una: de dónde viene el agua (contexto, no variable)
|   |-- compare_basins.py  # compara las cuencas con las oficiales del MITECO
|   |-- grid.py            # cuadrícula de celdas de 100 m y pendiente
|   |-- sources.py         # lleva cada fuente de data/preparados a la celda
|   |-- features.py        # variables derivadas (PATRICOVA invertido, unidad territorial)
|   |-- blocks.py          # bloques espaciales de 1 km y grupos de validación
|   |-- checks.py          # comprobaciones de datos antes de escribir
|   |-- run.py             # orquesta la preparación: zonas, etiquetas, tabla de entrenamiento y prueba externa
|   |-- evaluation.py      # métricas, umbrales Bajo/Medio/Alto y comprobación con calados de campo
|   |-- train.py           # validación por bloques, selección, referencias oficiales, prueba externa y ficha
|   `-- predict.py         # predicción por celda
|-- backend/
|   `-- services.py        # lectura de resultados para el frontend (también la cuadrícula del mapa)
`-- frontend/
    |-- app.py             # aplicación Streamlit
    |-- styles.css         # estilos de la aplicación
    |-- assets/            # logo
    `-- components/        # componentes JavaScript: mapa, buscador, tabla por municipio y botón de tema
app_data/                  # copia ligera de los resultados (4 MB): la app arranca con ella sin data/
tests/                     # pytest: unitarios, datos, modelo, cuencas, backend, frontend y aceptación
environment/               # requirements.txt, Dockerfile, entrypoint.sh
compose.yaml               # docker compose up: arranque con un solo comando
docs/
|-- ALCANCE.md             # alcance de la v1.0.0, límites y criterios de aceptación
|-- DATOS.md               # estructura de data/, fuentes, licencias y qué hace la ingesta
|-- evidencias/            # registro de una ejecución completa de la receta y sus resultados
|-- ENTREGA_NF3.md         # documento de la entrega NF3
|-- MEJORAS_MODELO_NF3.md  # cambios del modelo respecto a la versión de prueba de NF3
|-- arquitectura.png       # diagrama de la arquitectura final (fuente: arquitectura.html)
|-- modelo_datos.png       # modelo de datos
|-- capturas/              # capturas de la aplicación y del terminal
`-- entregas/              # PDF entregados (fases 0 a 3)
data/                      # no se versiona
|-- raw/                   # originales (zip en Google Drive)
|-- preparados/            # se genera con ingest; lo que lee el pipeline
|-- procesados/            # se genera con run y train
`-- modelos/               # se genera con train
```

## Datos

| Fichero en `data/preparados/` | Fuente | Licencia |
|---|---|---|
| `mdt_altitud.tif` | IGN / CNIG, PNOA MDT05 | CC BY 4.0 |
| `impermeabilidad_suelo.tif` | Copernicus Land, Imperviousness Density 2024 | Copernicus data policy |
| `zonas_inundadas_dana2024.gpkg` | Copernicus EMS (EMSR773) + huella oficial de la DANA (GVA / ICV) | Copernicus data policy; GVA: CC BY 4.0 |
| `calados_campo_dana2024.gpkg` | GVA / ICV, calado medido en campo (no se usa para entrenar) | CC BY 4.0 |
| `cauces_principales.gpkg` | IGN, Hidrografía de España (INSPIRE HY) | CC BY 4.0 |
| `altura_sobre_cauce.tif` | Calculada en la ingesta con el MDT y los cauces (HAND) | La de sus fuentes (CC BY 4.0) |
| `cuencas_vertientes.gpkg`, `cauces_cuencas.gpkg`, `desague_cuencas.tif` | Calculadas en la ingesta con el MDT05, Copernicus DEM GLO-30 y los cauces del IGN | La de sus fuentes |
| `geologia_igme.gpkg` | IGME, GEODE 50 | Licencia de uso del IGME (libre, con cita) |
| `suelo_no_urbano_clc2018.gpkg` | Copernicus Land, Corine Land Cover 2018 | Copernicus data policy |
| `municipios.gpkg` | IGN / CNIG, límites municipales | CC BY 4.0 |
| `barrios_valencia.gpkg` | Ayuntamiento de València, datos abiertos | CC BY 4.0 |
| `patricova_peligrosidad.gpkg` | GVA, PATRICOVA (solo referencia) | CC BY |
| `snczi_zona_inundable_t500.gpkg` | MITECO, SNCZI T=500 años (solo referencia) | Libre, citando a MITECO |

Las cuencas oficiales del MITECO (subcuencas de ríos completos según Pfafstetter) solo se usan para comparar las
nuestras y se leen directamente de `data/raw/`. Detalle de cada fuente, cómo descargarla y qué hace la ingesta:
[docs/DATOS.md](docs/DATOS.md).

## Modelo

- Una fila por celda: 41.401 celdas de 100 m, 9.765 inundadas en la DANA (24 %). Se excluyen el mar, los arrozales
  y el agua permanente (Corine Land Cover).
- Regresión logística y Random Forest, calibrados y con pesos de clase. Se elige el de mayor F1 entre los que alcanzan
  Recall >= 0,80.
- Validación cruzada en 5 grupos de bloques espaciales de 1 km: cada celda se predice con un modelo que no ha visto su
  zona.
- Resultado: Random Forest `0.4.0-rf`, Recall 0,80, **F1 0,72** (objetivo de la Fase 1: 0,70; marcarlo todo daría
  0,38), ROC-AUC 0,92. Los mapas oficiales tal cual: PATRICOVA F1 0,46 y SNCZI T=500 F1 0,65. El objetivo de F1 se
  alcanza con poco margen al añadir la altura sobre el cauce (sin ella, 0,687) y no se mantiene con bloques de 3 km
  (0,63 con y sin ella): detalle en [docs/MEJORAS_MODELO_NF3.md](docs/MEJORAS_MODELO_NF3.md), apartado 2.5.
- Calados medidos en campo (>= 0,3 m): el 83 % cae en celdas Medio o Alto, frente al 67 % dentro del SNCZI y el 34 %
  dentro de PATRICOVA. No es una validación independiente: la huella de la GVA, parte de la etiqueta, cubre casi
  todos esos puntos.
- **Prueba externa en la Ribera** (otra cuenca, que el modelo nunca ve): ROC-AUC 0,59. El modelo no generaliza fuera
  del área en la que aprende; allí los mapas oficiales funcionan mucho mejor.
- **Cuencas** (contexto, no variable): salen del relieve. Comparadas con las oficiales del MITECO, el 84 % de las
  celdas está en una cuenca que cae al menos un 80 % dentro de la oficial, y la de la rambla del Poyo coincide en un
  95 % (IoU). Detalle en [docs/ALCANCE.md](docs/ALCANCE.md).
- Ficha completa en `data/modelos/model_card.json` (y su copia en `app_data/`) y en la pestaña *Modelo y datos* de la
  aplicación. Cambios respecto a la versión de prueba de NF3: [docs/MEJORAS_MODELO_NF3.md](docs/MEJORAS_MODELO_NF3.md).

## Contribuir

Cada integrante sube su parte en su propia rama, otro miembro del equipo la revisa y se integra en `develop`; de ahí
pasa a `main`. La versión entregada en cada fase se marca con un tag (NF3: `nf3-entrega`; NF4: `v1.0.0`).

## Equipo

Grupo 10, Proyecto Final de Big Data e IA

| Nombre | Rol |
|---|---|
| Dennis Bonilla | Data |
| Jaume Palau | ML |
| Víctor Martínez | Platform |
| Rafael Chambilla | BI |
