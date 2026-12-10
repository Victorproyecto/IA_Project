# INUNDAI

Mapa de susceptibilidad a inundación de València, L'Horta Sud y L'Horta Oest, aprendido de la DANA de 2024 con datos
de fuentes oficiales.

> Prototipo académico. No sustituye los avisos de las autoridades.

La aplicación está publicada en
[iaproject-fbhncgzyk47ce3xhak4z7k.streamlit.app](https://iaproject-fbhncgzyk47ce3xhak4z7k.streamlit.app/). Si lleva
un tiempo sin visitas, tarda un poco en arrancar.

Qué cubre esta versión, qué no hace y con qué criterios se acepta: [docs/ALCANCE.md](docs/ALCANCE.md).

## Qué hace

El área se divide en celdas de 100 x 100 m (41.401 en los 22 municipios). Para cada una, el modelo calcula la
probabilidad de que se inunde en un episodio como la DANA del 29 de octubre de 2024 y la clasifica en riesgo bajo,
medio o alto.

El modelo usa 9 variables del terreno: altitud, pendiente, suelo sellado, distancia al cauce principal, altura sobre el
cauce y 4 tipos de geología. Aprende de lo que se inundó ese día según Copernicus EMS y la huella oficial de la GVA. Los
mapas oficiales de peligrosidad (PATRICOVA y SNCZI) no entran en el modelo, se usan para compararlo.

Es un mapa fijo aprendido de un solo episodio. No usa la lluvia, no avisa en tiempo real y no sirve fuera de esta zona.

## Cómo se usa

En la pestaña **Mapa** se busca una calle, un barrio o un municipio, o se pulsa directamente en el mapa. La tarjeta de
la celda indica su nivel de riesgo, si se inundó en la DANA y hacia qué cauce va su agua. El botón "Ficha técnica" abre
las cifras de la celda.

En el panel de capas se pueden activar lo que se inundó en la DANA y las cuencas, que muestran por dónde baja el agua
de cada cauce. El botón "¿Y la lluvia?" explica por qué el mapa no la usa y enlaza a los avisos de AEMET, a los caudales
del SAIH del Júcar y al 112.

La pestaña **Por municipio** muestra qué parte de las celdas de cada municipio tiene riesgo alto, medio o bajo, y cuánto
se inundó. Al pulsar un municipio, el mapa se centra en él. Debajo está la tabla con todas las celdas, que se puede
descargar en CSV.

La pestaña **Modelo y datos** explica cuánto acierta el modelo, cómo se compara con los mapas oficiales, sus
limitaciones y las fuentes de datos.

La aplicación tiene tema claro y oscuro y se puede usar en el móvil.

## Requisitos

- Python 3.12 o Docker.
- Unos 5 GB libres. El zip con los datos originales ocupa 2,0 GB y descomprimido 2,2 GB.
- Conexión a internet en el navegador, para el mapa de fondo de OpenStreetMap, la librería MapLibre y el buscador de
  CartoCiudad.

Los datos originales no están en git. Están en un zip en
[Google Drive](https://drive.google.com/file/d/176-uFyjY6HrutmeO81buOrQoFvy12swU/view) que el arranque descarga solo.
Las fuentes y licencias están en [docs/DATOS.md](docs/DATOS.md).

No hace falta configurar variables de entorno. `.env.example` solo documenta `DATA_DIR`, que es opcional.

## Arranque

```bash
git clone https://github.com/Victorproyecto/IA_Project.git
cd IA_Project
docker compose up                 # http://localhost:8501
```

La primera vez descarga el zip en `data/raw.zip`, lo descomprime, prepara los datos y las cuencas (`ingest`),
construye las celdas (`run`), entrena el modelo (`train`) y abre la aplicación. Sin contar la descarga, tarda unos 10 minutos. Las siguientes
veces arranca directamente. Para repetir un paso hay que borrar su carpeta de salida, por ejemplo `data/procesados`.

Google Drive a veces limita las descargas grandes. Si falla, se puede bajar el zip a mano desde el enlace de arriba,
dejarlo en `data/raw.zip` y volver a lanzar el comando.

Sin Docker:

```bash
python3 -m venv .venv && source .venv/bin/activate   # en Windows: .venv\Scripts\activate
pip install -r environment/requirements.txt
python -m src.launch              # http://localhost:8501
```

### Solo la aplicación

En `app_data/` hay una copia de los resultados (4 MB) con lo que necesita la aplicación. Si no existe
`data/procesados`, la aplicación usa esa copia y no hace falta descargar nada:

```bash
pip install -r environment/requirements.txt
streamlit run src/frontend/app.py
```

Así funciona la versión publicada en Streamlit Community Cloud, que no ejecuta el pipeline.

### Paso a paso

```bash
python -m src.pipeline.ingest           # data/raw -> data/preparados
python -m src.pipeline.run              # data/preparados -> data/procesados
python -m src.pipeline.train            # entrena el modelo y guarda las predicciones
python -m src.pipeline.compare_basins   # opcional: compara las cuencas con las del MITECO
streamlit run src/frontend/app.py       # http://localhost:8501

python -m pytest                        # tests, alrededor de 1 minuto
```

Con Docker cada paso se lanza por separado con `docker compose run --rm ingest`, y lo mismo con `pipeline`, `train` y
`test`.

## Tests

Hay 46 tests. Muchos necesitan los datos preparados: ejecutan el pipeline y un entrenamiento rápido sobre un trozo
pequeño del área y comprueban que los resultados son coherentes.

Los de `tests/test_aceptacion.py` comprueban los criterios de aceptación con la copia de `app_data/`. Como esa copia
está en git, también se ejecutan en GitHub Actions, que no tiene los datos originales.

En [docs/evidencias/](docs/evidencias/) está el registro de una ejecución completa con sus resultados.

## Arquitectura

```
data/raw -ingest-> data/preparados -run-> data/procesados -train-> data/modelos
                                                    |
                         backend (services.py) -> frontend (Streamlit)
```

El pipeline se ejecuta por lotes y guarda los resultados en Parquet. El backend es lo único que lee esos ficheros, y el
frontend le pide los datos a él. El frontend está hecho con Streamlit y cuatro componentes propios en JavaScript: el
mapa (MapLibre GL JS), el buscador (CartoCiudad), la tabla por municipio y el botón de tema.

El diagrama completo está en [docs/arquitectura.png](docs/arquitectura.png).

## Estructura

```
src/
|-- config.py              # rutas, áreas y parámetros
|-- launch.py              # arranque con un solo comando
|-- pipeline/
|   |-- ingest.py          # prepara las fuentes originales
|   |-- basins.py          # cuencas y cauces
|   |-- compare_basins.py  # comparación con las cuencas del MITECO
|   |-- grid.py            # cuadrícula de 100 m y pendiente
|   |-- sources.py         # lleva cada fuente a las celdas
|   |-- features.py        # variables derivadas
|   |-- blocks.py          # bloques de 1 km para la validación
|   |-- checks.py          # comprobaciones antes de guardar
|   |-- run.py             # celdas, etiquetas y tabla de entrenamiento
|   |-- evaluation.py      # métricas y umbrales de los niveles
|   |-- train.py           # entrenamiento, validación y ficha del modelo
|   `-- predict.py         # predicción por celda
|-- backend/
|   `-- services.py        # lectura de resultados para el frontend
`-- frontend/
    |-- app.py             # aplicación Streamlit
    |-- styles.css         # estilos
    |-- assets/            # logo
    `-- components/        # mapa, buscador, tabla por municipio y botón de tema
app_data/                  # copia de los resultados para arrancar sin data/
tests/
environment/               # requirements.txt, Dockerfile y entrypoint.sh
compose.yaml
docs/
|-- ALCANCE.md             # alcance, límites y criterios de aceptación
|-- DATOS.md               # fuentes, licencias y qué hace la ingesta
|-- evidencias/            # registro de una ejecución completa
|-- ENTREGA_NF3.md         # documento de la entrega NF3
|-- MEJORAS_MODELO_NF3.md  # cambios del modelo en NF3
|-- arquitectura.png       # diagrama de la arquitectura
|-- modelo_datos.png       # modelo de datos
|-- capturas/              # capturas de la aplicación
`-- entregas/              # documentos entregados en cada fase
data/                      # no está en git
|-- raw/                   # datos originales
|-- preparados/            # salida de ingest
|-- procesados/            # salida de run y train
`-- modelos/               # modelo entrenado y su ficha
```

## Datos

| Fichero en `data/preparados/` | Fuente | Licencia |
|---|---|---|
| `mdt_altitud.tif` | IGN / CNIG, PNOA MDT05 | CC BY 4.0 |
| `impermeabilidad_suelo.tif` | Copernicus Land, Imperviousness Density 2024 | Copernicus data policy |
| `zonas_inundadas_dana2024.gpkg` | Copernicus EMS (EMSR773) y huella oficial de la DANA (GVA / ICV) | Copernicus data policy; GVA: CC BY 4.0 |
| `calados_campo_dana2024.gpkg` | GVA / ICV, calados medidos en campo | CC BY 4.0 |
| `cauces_principales.gpkg` | IGN, Hidrografía de España | CC BY 4.0 |
| `altura_sobre_cauce.tif` | Calculada con el MDT y los cauces | La de sus fuentes |
| `cuencas_vertientes.gpkg`, `cauces_cuencas.gpkg`, `desague_cuencas.tif` | Calculadas con el MDT05, Copernicus DEM GLO-30 y los cauces del IGN | La de sus fuentes |
| `geologia_igme.gpkg` | IGME, GEODE 50 | Licencia de uso del IGME |
| `suelo_no_urbano_clc2018.gpkg` | Copernicus Land, Corine Land Cover 2018 | Copernicus data policy |
| `municipios.gpkg` | IGN / CNIG, límites municipales | CC BY 4.0 |
| `barrios_valencia.gpkg` | Ayuntamiento de València | CC BY 4.0 |
| `patricova_peligrosidad.gpkg` | GVA, PATRICOVA (solo para comparar) | CC BY |
| `snczi_zona_inundable_t500.gpkg` | MITECO, SNCZI de 500 años (solo para comparar) | Libre, citando a MITECO |

Las cuencas oficiales del MITECO solo se usan para comparar las nuestras. Toda la información de cada fuente está en
[docs/DATOS.md](docs/DATOS.md).

## Modelo

Se entrenan una regresión logística y un Random Forest y se elige el de mejor F1 entre los que llegan a un recall de
0,80. La validación se hace por bloques de 1 km: cada celda se predice con un modelo que no ha visto su zona.

El elegido es el Random Forest `0.4.0-rf`, con recall 0,80, F1 0,72 y ROC-AUC 0,92. El objetivo de la Fase 1 era un F1
de 0,70. Como referencia, marcar todas las celdas como inundadas daría un F1 de 0,38, y los mapas oficiales sacan 0,46
(PATRICOVA) y 0,65 (SNCZI).

Hay que tener en cuenta varias cosas:

- Con bloques de 3 km el F1 baja a 0,63 ([docs/MEJORAS_MODELO_NF3.md](docs/MEJORAS_MODELO_NF3.md)).
- En la Ribera, una cuenca que el modelo no ha visto, el ROC-AUC es 0,59. Ahí funcionan mejor los mapas oficiales.
- De los puntos donde se midió más de 0,3 m de agua, el 83 % cae en celdas de riesgo medio o alto. No es una prueba
  independiente, porque la huella de la GVA ya incluye casi todos esos puntos.
- Las cuencas se calculan con el relieve y no forman parte del modelo. Comparadas con las del MITECO, la del Poyo
  coincide en un 95 %.

La ficha completa del modelo está en `app_data/modelos/model_card.json` y en la pestaña "Modelo y datos".

## Equipo

Grupo 10, Proyecto Final de Big Data e IA.

| Nombre | Rol |
|---|---|
| Dennis Bonilla | Data |
| Jaume Palau | ML |
| Víctor Martínez | Platform |
| Rafael Chambilla | BI |

Cada integrante trabaja en su rama y los cambios se revisan antes de pasar a `main`. Cada entrega tiene su tag:
`nf3-entrega` y `v1.0.0`.
