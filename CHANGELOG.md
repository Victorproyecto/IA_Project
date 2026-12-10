# Cambios

## v1.0.0 (10/12/2026), entrega NF4

Versión final. El modelo no cambia (Random Forest `0.4.0-rf`); cambian la aplicación, el arranque, las cuencas y la
documentación. Alcance y criterios de aceptación: [docs/ALCANCE.md](docs/ALCANCE.md).

### Añadido

- **Nombre y marca:** el proyecto pasa a llamarse INUNDAI (antes "DANA Predictor"), con logo propio.
- **Arranque con un solo comando:** `docker compose up` o `python -m src.launch`. Descarga los datos de Google Drive si
  faltan, ejecuta solo los pasos que no están hechos y abre la aplicación.
- **De dónde viene el agua:** cuenca de cada celda y recorrido del cauce principal de cada cuenca, calculados con el
  relieve (MDT05 y Copernicus DEM GLO-30). En el mapa, los cauces con flechas en el sentido del agua y la cuenca de la
  celda elegida; en la ficha, el cauce al que va su agua, la superficie de su cuenca y dónde empieza.
- **Comparación con las cuencas oficiales del MITECO** (`python -m src.pipeline.compare_basins`): el 84 % de las
  celdas está en una cuenca que cae al menos un 80 % dentro de la oficial; la rambla del Poyo coincide en un 95 %.
- **"¿Y la lluvia?":** por qué el mapa no usa la lluvia y enlaces a los avisos de AEMET, los caudales del SAIH del
  Júcar y el 112.
- **Ficha técnica** de cada celda en una ventana: indicadores, posición entre los tres niveles, terreno comparado con
  el resto del área, mapas oficiales y origen del agua.
- **Pestaña "Por municipio":** reparto de las celdas de cada municipio entre los tres niveles y lo inundado en la
  DANA; al pulsar un municipio, el mapa lo encuadra.
- **Despliegue sin pipeline:** `app_data/` (4 MB, en git) con lo que lee la aplicación. Sin `data/`, la aplicación
  arranca con esa copia (Streamlit Community Cloud).
- **Criterios de aceptación con su test** (`tests/test_aceptacion.py`), que corren también en la CI con `app_data/`.
- **Registro de una ejecución completa de la receta** en [docs/evidencias/](docs/evidencias/).
- Tema claro y oscuro con un botón, y diseño adaptado al móvil.

### Cambiado

- **Mapa a pantalla completa**, como un visor: tarjeta flotante con el riesgo en lenguaje llano, capas y leyenda
  flotantes. La rueda del ratón hace zoom sin pulsar Ctrl.
- **Lo inundado en la DANA**, en un solo color y sin grados de gravedad: la mayor parte no tiene la altura del agua
  medida y salía como "leve" aunque el agua pasara de 1 m. La altura solo aparece en la ficha donde se midió.
- **Pestaña "Modelo y datos":** resumen en lenguaje llano, comparación con los mapas oficiales dentro y fuera del área,
  limitaciones a la vista e importancia de las variables; los detalles técnicos, plegados.
- Nombres de distritos y barrios como se escriben (por ejemplo, "Poblats de l'Oest").
- Docker: el contenedor usa el usuario dueño de `data/`, para poder escribir en ella también en Linux.

### Corregido

- La ficha decía "su agua va a parar a" el cauce más cercano también en las celdas del llano, cuya agua no va a ese
  cauce. Ahora distingue los dos casos y, cuando el agua baja a un cauce que no es el más cercano, lo explica.
- La ficha ya no da superficies de drenaje de "0 km2", un efecto de dibujar el cauce sobre el terreno a 25 m.
- El mapa ya no dibuja tres copias del Magro: solo los cauces a los que va el agua de alguna celda.

## nf3-entrega (12/11/2026), entrega NF3

Primera versión completa: pipeline de datos reales, Random Forest con validación por bloques espaciales, prueba
externa en la Ribera y aplicación Streamlit con mapa de celdas de 100 m. Detalle en
[docs/ENTREGA_NF3.md](docs/ENTREGA_NF3.md) y [docs/MEJORAS_MODELO_NF3.md](docs/MEJORAS_MODELO_NF3.md).
