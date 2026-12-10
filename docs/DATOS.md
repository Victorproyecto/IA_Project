# Datos: estructura, fuentes y cómo rehacerlos

## Estructura

```
data/
|-- raw/          originales de cada fuente, tal como se descargan (2,2 GB; zip de 2,0 GB en Google Drive)
|-- preparados/   un fichero por fuente, recortado al área de estudio (lo genera ingest, ~113 MB)
|-- procesados/   celdas, etiquetas, tabla de entrenamiento y predicciones (lo genera run y train)
`-- modelos/      modelo entrenado, ficha del modelo y registro de experimentos (lo genera train)
```

```
raw --ingest--> preparados --run--> procesados --train--> modelos + predicciones
```

**Nada de `data/` se versiona** (`.gitignore` ignora la carpeta entera). La excepción es `app_data/`, fuera de `data/`:
una copia ligera (4 MB) de los resultados que lee la aplicación, para que arranque sin ejecutar el pipeline (Streamlit
Cloud) y para los tests de aceptación de la CI. Para ejecutar el proyecto:

1. Descarga el zip de [Google Drive](https://drive.google.com/file/d/176-uFyjY6HrutmeO81buOrQoFvy12swU/view) y
   descomprímelo dentro de `data/`, de modo que quede `data/raw/` con la estructura de abajo.
2. `python -m src.pipeline.ingest` -> `data/preparados` (unos minutos).
3. `python -m src.pipeline.run` y `python -m src.pipeline.train` -> `data/procesados` y `data/modelos`.

### Por qué no se versiona nada de `data/`

- Los originales ocupan 2,2 GB (solo la zona inundable del SNCZI pesa 1,1 GB, de toda España) y GitHub no admite
  ficheros de más de 100 MB.
- Todo lo demás se genera a partir de `data/raw` con la ingesta, `run` y `train`: versionarlo duplicaría binarios
  (cada cambio guarda una copia entera en el historial) y podría quedar desfasado respecto al código.
- Sin datos, la CI ejecuta los tests que no los necesitan, los de aceptación (con `app_data/`) y salta el resto (los
  que usan `data/preparados` y el de la huella de la GVA). En local, con `data/raw` e `ingest` hecho, se ejecutan
  todos. El registro de una ejecución completa está en [evidencias/](evidencias/).

### Ficheros preparados

- Están recortados al área de estudio (València, L'Horta Sud, L'Horta Oest y la Ribera) y ocupan ~113 MB en total.
- El MDT se guarda en **centímetros enteros** (con el factor de escala 0,01 dentro del fichero, que el pipeline aplica
  al leer): en metros con decimales ocuparía 146 MB. No se pierde nada por encima de 1 cm, muy por debajo de la
  precisión del propio MDT (decímetros). El mar (altitud 0 exacta) se conserva tal cual.

## Ficheros preparados (`data/preparados/`)

| Fichero | Contenido | Fuente | Licencia |
|---|---|---|---|
| `mdt_altitud.tif` | Altitud (cm, píxel de 5 m); el mar es 0 | IGN / CNIG, PNOA MDT05 | CC BY 4.0 |
| `impermeabilidad_suelo.tif` | % de suelo sellado (10 m, 2024) | Copernicus Land, Imperviousness Density | Copernicus data policy |
| `zonas_inundadas_dana2024.gpkg` | **Etiqueta:** zonas inundadas en la DANA por gravedad y fuente | Copernicus EMS (EMSR773) + huella oficial de la GVA | Copernicus data policy; GVA: CC BY 4.0 |
| `calados_campo_dana2024.gpkg` | Calado medido en campo tras la DANA (no se usa para entrenar) | GVA / ICV | CC BY 4.0 |
| `cauces_principales.gpkg` | Cauces con nombre y en superficie | IGN, Hidrografía de España (INSPIRE HY) | CC BY 4.0 |
| `altura_sobre_cauce.tif` | Altura sobre el cauce, HAND (cm, píxel de 10 m) | Calculada en la ingesta con `mdt_altitud.tif` y `cauces_principales.gpkg` | La de sus fuentes (CC BY 4.0) |
| `cuencas_vertientes.gpkg` | Cuenca de cada cauce al que va el agua del área: superficie, si cabe entera en el terreno y municipios de cabecera (**contexto, no variable**) | Calculada en la ingesta con el MDT05, Copernicus DEM GLO-30 y `cauces_principales.gpkg` | La de sus fuentes |
| `cauces_cuencas.gpkg` | Recorrido del cauce principal de cada cuenca, en el sentido del agua | Ídem | La de sus fuentes |
| `desague_cuencas.tif` | Por píxel del área: cuenca a la que va su agua y km2 que drenan a ese punto (25 m) | Ídem | La de sus fuentes |
| `geologia_igme.gpkg` | Unidades cuaternarias agrupadas (aluvial, marjal, abanico, glacis) | IGME, GEODE 50 | Licencia de uso del IGME (libre, con cita) |
| `suelo_no_urbano_clc2018.gpkg` | Arrozales y agua permanente (esas celdas se excluyen) | Copernicus Land, Corine Land Cover 2018 | Copernicus data policy |
| `municipios.gpkg` | Términos municipales | IGN / CNIG | CC BY 4.0 |
| `barrios_valencia.gpkg` | Barrios de València con su distrito | Ayuntamiento de València | CC BY 4.0 |
| `patricova_peligrosidad.gpkg` | Peligrosidad de inundación, niveles 1-6 (**solo referencia**) | GVA, PATRICOVA | CC BY |
| `snczi_zona_inundable_t500.gpkg` | Zona inundable T=500 años (**solo referencia**) | MITECO, SNCZI | Libre, citando a MITECO |

## Originales (`data/raw/`), la entrada de la ingesta

Están en el zip de [Google Drive](https://drive.google.com/file/d/176-uFyjY6HrutmeO81buOrQoFvy12swU/view). Si hay
que volver a descargarlos de su origen, la tabla indica de dónde sale cada uno.

```
data/raw/
|-- cnig_mdt05/                PNOA_MDT05_ETRS89_HU30_{0695,0696,0721,0722,0746,0747}_LID.tif
|-- copernicus_dem_glo30/      Copernicus_DSM_COG_10_N39_00_W001_00_DEM.tif
|-- copernicus_land_imd/       CLMS_NVLCC_IMD_S2024_R10m_E34N18_03035_V01_R01.tif
|-- copernicus_ems_EMSR773/    EMSR773_AOI{01,03,04}_DEL_PRODUCT_{observedEventA,floodDepthA}_v1.shp (+ .dbf, .shx, .prj)
|-- gva_dana2024/              huella_inundacion.geojson
|                              altura_agua_ive.geojson, altura_agua_sgrt.geojson, altura_agua_upv.geojson
|-- ign_hidrografia/           watercourse.geojson
|-- igme_geode50/              geode50.geojson
|-- copernicus_clc/            clc2018_no_urbano.geojson
|-- cnig_limites_municipales/  recintos_municipales_inspire_peninbal_etrs89.shp (+ .dbf, .shx, .prj, .cpg)
|-- ayuntamiento_valencia/     barrios.geojson, distritos.geojson
|-- gva_patricova/             orde_patricova_peligrosidad_inun0.shp (+ .dbf, .shx, .prj, .cpg)
|-- snczi/                     laminasPB-q500.zip (tal cual, sin descomprimir)
`-- miteco_cuencas/
    `-- rios_completos_med_sur/  M_cuencas_rios_Med_Sur.shp (+ .dbf, .shx, .prj, .sbn, .sbx); solo para comparar
```

| Carpeta | Qué es | Dónde se descarga | Licencia |
|---|---|---|---|
| `cnig_mdt05` | Modelo digital del terreno, píxel de 5 m | Centro de Descargas del CNIG, producto "MDT05", hojas MTN50 0695, 0696, 0721, 0722, 0746 y 0747: https://centrodedescargas.cnig.es | CC BY 4.0 (IGN) |
| `copernicus_land_imd` | % de suelo sellado, 10 m, 2024 | Copernicus Land Monitoring Service, "Imperviousness Density 2024 (raster 10 m and 100 m), Europe, 3-yearly": https://land.copernicus.eu (requiere cuenta EU Login). Colección **Imperviousness Density 10 m**, proyección **EPSG:3035**, GeoTIFF. El fichero debe empezar por `CLMS_NVLCC_IMD_` | Copernicus data policy. DOI 10.2909/f0bcb6f0-d775-4218-bec1-13adea01ff8f |
| `copernicus_ems_EMSR773` | Zonas inundadas y calado de la DANA (satélite) | Copernicus EMS Rapid Mapping, activación EMSR773, productos DEL de AOI01, AOI03 y AOI04 (descarga directa): `https://rapidmapping.emergency.copernicus.eu/backend/EMSR773/AOI01/DEL_PRODUCT/EMSR773_AOI01_DEL_PRODUCT_v1.zip` y lo mismo con `AOI03` y `AOI04` | Copernicus data policy |
| `gva_dana2024` | **Huella oficial de la zona inundada** (parte de la etiqueta) y **altura de agua medida en campo** | WFS del ICV `https://terramapas.icv.gva.es/00_DANA2024`, en GeoJSON y EPSG:25830 (`...?service=WFS&version=2.0.0&request=GetFeature&typenames=ms:<capa>&srsName=urn:ogc:def:crs:EPSG::25830&outputFormat=application/json; subtype=geojson`). Capas: `DANA2024.ZonasInundadas.HuellaInundacion` -> `huella_inundacion.geojson`; `DANA2024.ZonasInundadas.AlturaAgua.IVE`, `.SGRT` y `.UPV` -> `altura_agua_ive.geojson`, `altura_agua_sgrt.geojson`, `altura_agua_upv.geojson` | CC BY 4.0 (Generalitat Valenciana) |
| `ign_hidrografia` | Cauces (Hidrografía de España, INSPIRE HY, origen BTN25) | API OGC del IGN: `https://api-features.idee.es/collections/watercourse/items?bbox=-0.70000,39.10000,-0.14000,39.65000&f=json&limit=1000` (paginado), guardado como `watercourse.geojson` | CC BY 4.0 (IGN) |
| `igme_geode50` | Mapa geológico continuo 1:50.000 (GEODE 50) | Servicio ArcGIS REST del IGME `https://mapas.igme.es/gis/rest/services/Cartografia_Geologica/IGME_Geode_50/MapServer`, polígonos del área de estudio en GeoJSON (WGS84), guardado como `geode50.geojson` | Licencia de uso del IGME (libre, con cita) |
| `copernicus_clc` | Corine Land Cover 2018: arrozales (213) y agua permanente (511, 512, 521, 522, 523) | Servicio ArcGIS REST de la EEA `https://image.discomap.eea.europa.eu/arcgis/rest/services/Corine/CLC2018_WM/MapServer/0`, polígonos del área de estudio con esos códigos en GeoJSON, guardado como `clc2018_no_urbano.geojson` | Copernicus data policy |
| `cnig_limites_municipales` | Límites municipales (recintos) | Centro de Descargas del CNIG -> Información geográfica de referencia -> Delimitaciones territoriales -> **Límites municipales, provinciales y autonómicos** -> "Límites y Unidades Administrativas Actuales" (SHAPEFILE). Del zip solo hace falta la carpeta `recintos_municipales_inspire_peninbal_etrs89` | CC BY 4.0 (IGN) |
| `ayuntamiento_valencia` | Barrios y distritos | Geoportal del Ayuntamiento de València: barrios `https://geoportal.valencia.es/apps/OpenData/UrbanismoEInfraestructuras/UrbanismoEInfraestructuras__224.zip`, distritos `..._225.zip`. Vienen en shapefile: convertir a GeoJSON con el nombre indicado | CC BY 4.0 |
| `gva_patricova` | Peligrosidad de inundación (niveles 1-7) | Institut Cartogràfic Valencià, capa "orde_patricova_peligrosidad_inun" en SHP: http://descargas.icv.gva.es/server_api/gdb/descarga/index.html?capas=%22infraestructuras.gdb/orde_patricova_peligrosidad_inun%22&formato=Shapefile%20-%20SHP%20-%20.shp&geocat=DATO_DIRECTA_SHP | CC BY |
| `snczi` | Zonas inundables del SNCZI, periodo de retorno de 500 años (toda España) | MITECO, descarga de láminas de zonas inundables: https://www.miteco.gob.es/es/cartografia-y-sig/ide/descargas/agua/zi-lamina.html, fichero `laminasPB-q500.zip` | Libre, citando a MITECO |
| `copernicus_dem_glo30` | Modelo digital de superficie de 30 m, para las cuencas al oeste de donde llega el MDT05 descargado (~0,86º O) | Copernicus DEM GLO-30, tesela N39 W001, del registro abierto de AWS: `https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_N39_00_W001_00_DEM/Copernicus_DSM_COG_10_N39_00_W001_00_DEM.tif` | Licencia del Copernicus DEM: libre, con atribución |
| `miteco_cuencas` | Subcuencas de ríos completos según Pfafstetter modificado, vertiente sur del Mediterráneo (2018). Solo se usan para comparar nuestras cuencas (`python -m src.pipeline.compare_basins`) | MITECO, "Cuencas y subcuencas hidrográficas": https://www.miteco.gob.es/es/cartografia-y-sig/ide/descargas/agua/cuencas-y-subcuencas.html, fichero `M_cuencas_rios_Med_Sur.zip`. La descarga pide una verificación en el navegador: hay que bajarla a mano y descomprimirla en `rios_completos_med_sur/` | Libre, citando a MITECO |

## Qué hace la ingesta (`src/pipeline/ingest.py`)

Todo se recorta al rectángulo que contiene el área piloto y la Ribera (prueba externa), definidos en metros en
`src/config.py`. Las capas vectoriales llevan un margen de 2 km (5 km los cauces, para no perder el cauce más cercano
a las celdas del borde); los rásteres no lo necesitan, porque solo se leen dentro de las celdas.

| Fichero preparado | Transformación |
|---|---|
| `mdt_altitud.tif` | Une las 6 hojas, recorta y guarda la altitud en centímetros enteros. La tierra que redondearía a 0 cm se queda a +/-1 cm, para que 0 siga siendo solo el mar |
| `impermeabilidad_suelo.tif` | Recorta la tesela y declara 255 (mar o sin dato) como nodata |
| `zonas_inundadas_dana2024.gpkg` | **Etiqueta.** Copernicus EMS: zona inundada = agua o rastro de agua (`observedEvent`); gravedad por calado (`floodDepth`): < 0,5 m Leve, 0,5-1 m Moderada, > 1 m Grave; lo que no tiene calado cuenta como Leve. **Huella de la GVA:** se añade lo que no marca Copernicus (sobre todo cascos urbanos, donde el satélite no ve el agua entre edificios), como Leve. Cada polígono lleva su fuente (`source`) |
| `calados_campo_dana2024.gpkg` | Puntos con calado medido (`altura_agua_m` -> `depth_m`). No se usan para entrenar: dan gravedad a las celdas que solo marca la GVA y sirven para comprobar el modelo |
| `cauces_principales.gpkg` | El nuevo cauce del Turia (*Canal del Riu Túria*) y los cursos naturales **con nombre y en superficie**. Se excluyen acequias, canales de riego, tramos subterráneos, cursos sin nombre (desagües menores) y el antiguo cauce del Turia (no lleva agua desde que el río se desvió tras la riada de 1957) |
| `altura_sobre_cauce.tif` | **Altura sobre el cauce (HAND):** el MDT se promedia a 10 m y se rebajan 10 m los cauces principales y el mar, para que el agua siga el trazado del IGN. `pysheds` rellena las depresiones, resuelve las zonas planas y calcula la dirección del flujo (D8). Cada píxel se sigue cuesta abajo hasta su desagüe (cauce, mar, punto sin salida como la Albufera o borde del MDT) y se guarda su altura sobre él, en centímetros enteros como el MDT. Tarda unos 30 s |
| `geologia_igme.gpkg` | Agrupa las unidades por palabras de su descripción (`config.GEOLOGY_GROUPS`); el resto no se guarda |
| `suelo_no_urbano_clc2018.gpkg` | Se queda con los códigos de arrozal y agua permanente (`config.NON_URBAN_CLC_CODES`) |
| `municipios.gpkg` | Recintos municipales (`NAMEUNIT` -> `municipio`) |
| `barrios_valencia.gpkg` | Añade a cada barrio el nombre de su distrito |
| `patricova_peligrosidad.gpkg` | Renombra `n_pelig` a `nivel` y se queda con los niveles 1-6 (el 7, geomorfológico, no tiene frecuencia ni calado) |
| `snczi_zona_inundable_t500.gpkg` | Lee solo el área de estudio del fichero de toda España y quita la coordenada Z |
| `cuencas_vertientes.gpkg`, `cauces_cuencas.gpkg`, `desague_cuencas.tif` | **Cuencas** (`src/pipeline/basins.py`, solo si está Copernicus DEM GLO-30): terreno de toda la zona de las cuencas a 25 m (MDT05 y, al oeste, GLO-30), con los cauces principales rebajados; dirección del flujo con `pysheds`. Para cada río al que va agua del área, su cuenca aguas arriba del punto más bajo al que llega, y el recorrido de su cauce principal subiendo por el píxel que más agua recoge. Los tramos que el IGN llama distinto se agrupan (`config.CHANNEL_GROUPS`) |

## Nota sobre la huella de la GVA

El servicio del ICV entrega la huella como **un único polígono con geometría inválida**: las partes separadas de la
zona inundada vienen guardadas como "huecos" fuera del borde exterior, de modo que su superficie sale negativa
(-49.515 ha). Es un fallo de formato al exportar, no de los datos. La ingesta la repara con `make_valid` y comprueba
que la superficie resultante coincide con la que declara la propia GVA en el campo `area_ha` (42.550 ha); si no
coincide, se detiene. Hay un test para ello (`tests/test_data.py`), que necesita la descarga original.

## Licencias y atribución

Todas las fuentes permiten reutilizar y redistribuir los datos (también el zip de `data/raw` en Google Drive) citando
la fuente. Las licencias de la GVA, PATRICOVA, el IGME y el SNCZI se comprobaron el 12/11/2026 donde indica la tabla;
las del IGN, Copernicus (también el DEM GLO-30), las subcuencas del MITECO y el Ayuntamiento son las que publica cada
portal.

| Fuente | Licencia | Dónde consta | Cita |
|---|---|---|---|
| IGN / CNIG (MDT05, límites municipales, hidrografía) | CC BY 4.0 | Centro de Descargas del CNIG | "© Instituto Geográfico Nacional" |
| Copernicus (EMS, Imperviousness Density, Corine Land Cover) | Copernicus data policy: libre, con atribución | Portales de Copernicus | "© European Union, Copernicus" |
| GVA / ICV: huella de la DANA y calados medidos en campo | CC BY 4.0 | Servicio WFS `https://terramapas.icv.gva.es/00_DANA2024?service=WFS&request=GetCapabilities` (`AccessConstraints`: "CC BY 4.0 Generalitat") | "© Generalitat Valenciana (ICV)" |
| GVA: PATRICOVA | CC BY | Ficha en datos.gob.es: https://datos.gob.es/es/catalogo/a10002983-patricova-peligrosidad-por-inundacion-plan-de-accion-territorial-de-caracter-sectorial-sobre-prevencion-del-riesgo-de-inundacion-en-la-comunitat-valenciana | "© Generalitat Valenciana" |
| IGME: GEODE 50 | Licencia de uso del IGME (Ley 37/2007 y RD 1495/2011): libre y gratuita, uso comercial y no comercial, sin desnaturalizar la información | https://info.igme.es/media/Pdfs/LicUsoIGME_GENERICA_2022.pdf | "Origen de los datos: © CN Instituto Geológico y Minero de España (IGME)" |
| MITECO: SNCZI y subcuencas hidrográficas | Uso libre y gratuito citando al ministerio | Páginas de descarga: https://www.miteco.gob.es/es/cartografia-y-sig/ide/descargas/agua/zi-lamina.html y https://www.miteco.gob.es/es/cartografia-y-sig/ide/descargas/agua/cuencas-y-subcuencas.html | "© Ministerio para la Transición Ecológica y el Reto Demográfico" |
| Copernicus DEM GLO-30 | Licencia del Copernicus DEM: libre, con atribución | Registro abierto de AWS y portal de Copernicus | "© DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved" |
| Ayuntamiento de València (barrios y distritos) | CC BY 4.0 | Portal de datos abiertos | "© Ajuntament de València" |

La geología se agrupa en 4 tipos de terreno, sin cambiar el sentido de cada unidad, como pide la licencia del IGME.

## Privacidad

Ninguna fuente contiene datos personales. Las sugerencias del buscador las da CartoCiudad (IGN): el navegador le
envía lo que se escribe a partir de 3 letras, limitado a los códigos postales del área piloto. La aplicación no guarda
las direcciones que se buscan.
