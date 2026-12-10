# Alcance de INUNDAI (v1.0.0)

Este documento fija qué es INUNDAI, qué no es y con qué criterios se acepta la versión 1.0.0. Cierra el punto 1 de la
corrección de la Fase 2: la funcionalidad de lluvia pendiente se resuelve formalizando el alcance (opción b).

## 1. Qué es

INUNDAI es un **mapa de susceptibilidad a la inundación por desbordamiento** de València, L'Horta Sud y L'Horta Oest,
en celdas de 100 x 100 m (41.401 celdas).

- **Qué predice:** la probabilidad de que una celda se inunde en un episodio como la DANA del 29 de octubre de 2024. El
  modelo aprende de lo que se inundó ese día (Copernicus EMS EMSR773 y la huella oficial de la GVA) a partir del
  terreno: altura sobre el cauce, distancia al cauce principal, altitud, pendiente, suelo sellado y geología.
- **Qué muestra:** cada celda en uno de tres niveles (bajo, medio o alto). El nivel alto reúne las celdas que concentran
  la mitad de lo inundado; medio y alto, el 80 %.
- **Para quién:** quien tiene que decidir con el mapa (protección civil, ayuntamientos) y cualquier vecino que quiera
  saber cómo de expuesta está su calle.
- **Contexto que añade la app,** sin que el modelo lo use:
  - lo que se inundó realmente en la DANA;
  - la cuenca de la que viene el agua de cada celda y el cauce por el que baja;
  - los mapas oficiales de peligrosidad (PATRICOVA y SNCZI) como referencia.

## 2. Qué no es

- **No es un sistema de alerta.** No usa la lluvia, no cambia con la previsión y no avisa en tiempo real. La app lo dice
  en la cabecera y, en "¿Y la lluvia?", remite a los avisos de AEMET, a los caudales del SAIH del Júcar y al 112.
- **No da la altura del agua.** Solo si la celda es más o menos propensa a inundarse.
- **No vale fuera del área.** En una cuenca que no vio (La Ribera), el modelo apenas distingue (ROC-AUC 0,59).
- **No representa el alcantarillado** ni la lluvia que cae sobre la propia calle. Un nivel bajo no significa sin riesgo.
- **No sustituye a los mapas oficiales.** Dentro del área acierta más que ellos tal cual, pero se compara con mapas
  anteriores a la DANA y aprende de ella misma.

## 3. Por qué no usa la lluvia

En la DANA de 2024 el agua que inundó L'Horta Sud no cayó sobre sus calles: bajó por los barrancos desde su cuenca alta.
En Turís cayeron 772 mm en 24 horas (AEMET), a más de 20 km de Paiporta. Si un barranco se desborda depende de la lluvia
en toda su cuenca; hasta dónde llega el agua desbordada depende del terreno.

Con un solo episodio no se puede aprender la relación entre lluvia e inundación. Todas las celdas vivieron la misma
lluvia, así que la lluvia no explica por qué unas se inundaron y otras no. Meterla como variable sería enseñarle al
modelo qué barranco se desbordó en 2024, no a predecir el siguiente.

Por eso la lluvia entra en la app a la escala a la que actúa, la cuenca, y como contexto:

- el botón "¿Y la lluvia?" explica por qué el mapa no la usa y enlaza a los avisos oficiales;
- la capa de cuencas muestra de dónde viene el agua de cada celda y por qué cauce baja, para saber qué avisos de lluvia
  le afectan.

## 4. Lo prometido en las fases anteriores y lo que se entrega

| Prometido | En la v1.0.0 | Motivo |
| --- | --- | --- |
| Lluvia (AEMET) como variable del modelo (Fase 1) | No | Apartado 3 |
| Control de franjas horarias con la previsión (Fase 1) | No | No hay una relación aprendida a la que aplicar la previsión |
| Selector de episodio o escenario (Fase 1) | Un único escenario, explícito: un episodio como la DANA de 2024 | Solo hay un episodio con huella oficial |
| Relación entre lluvia e inundación (Fase 1) | Sustituida por la cuenca de cada celda y su cauce | Es la escala a la que actúa la lluvia |
| 4 niveles de riesgo (Fase 0) | 3 niveles | Se decidió en la Fase 1 |
| Celdas de 250 m (Fase 1) | Celdas de 100 m | Mismo rendimiento con más detalle (`MEJORAS_MODELO_NF3.md`) |

## 5. Criterios de aceptación

La versión 1.0.0 se acepta si cumple estos criterios. Los valores son los de la ficha del modelo 0.4.0-rf
(`app_data/modelos/model_card.json`) y los de la comparación de cuencas del 10/12/2026.

| # | Criterio | Valor en la v1.0.0 | Cumple | Cómo se comprueba |
| --- | --- | --- | --- | --- |
| CA1 | Recall >= 0,80 en la validación cruzada por bloques espaciales de 1 km | 0,80 | Sí | `tests/test_aceptacion.py`, sobre la ficha versionada |
| CA2 | F1 >= 0,70 en esa validación | 0,72 | Sí | Ídem |
| CA3 | El F1 supera claramente el de marcar todas las celdas como inundadas | 0,72 frente a 0,38 | Sí | Ídem |
| CA4 | La ficha recoge la prueba externa en una cuenca no vista (La Ribera) y la app la muestra, aunque no se supere | F1 0,07, ROC-AUC 0,59 | Sí (se declara) | Ídem y pestaña "Modelo y datos" |
| CA5 | La app muestra el aviso de que no sustituye a las autoridades, el nivel de riesgo en texto (no solo en color) y la versión del modelo | Sí | Sí | `tests/test_frontend.py` |
| CA6 | Sin `data/` generado (como en Streamlit Cloud), la app arranca con la copia ligera de `app_data/`, sin errores | Sí | Sí | `tests/test_aceptacion.py`, también en la CI |
| CA7 | La cuenca de la rambla del Poyo coincide con la oficial del MITECO (Barranc dels Cavalls y Horteta) con un IoU >= 0,90, y al menos el 80 % de las celdas está en una cuenca que cae en un 80 % o más dentro de su oficial | IoU 0,95; 84 % de las celdas | Sí | `python -m src.pipeline.compare_basins` |
| CA8 | Toda celda de riesgo medio o alto tiene asignado un cauce y su cuenca | 11.905 de 11.930 (99,8 %) | Casi | `tests/test_aceptacion.py` (umbral del 99 %) |

Sobre CA8: las 25 celdas sin cuenca están en la franja costera de El Perellonet. Su agua se queda en el llano o va al
mar, y su cauce principal más cercano no tiene cuenca calculada. La app omite ahí el apartado del agua en vez de
inventarlo.

Sobre CA7: las superficies publicadas de la cuenca del Poyo (de 420 a 462 km2, o 623 km2 con todo el sistema del Barranc
de Torrent) usan criterios distintos. La cifra oficial del MITECO comparable con la nuestra (el Poyo con la Horteta) es
357 km2, y la nuestra 363 km2.

## 6. Límites conocidos

Se declaran en la app (pestaña "Modelo y datos") y en la documentación:

- **Un solo episodio.** Es la susceptibilidad ante una DANA como la de 2024, no ante cualquier lluvia.
- **Validación algo optimista.** Con bloques de 1 km; con bloques de 3 km el F1 baja a 0,63
  (`MEJORAS_MODELO_NF3.md`).
- **Comparación algo favorable con los mapas oficiales.** El modelo aprende de esta DANA; PATRICOVA y el SNCZI son
  anteriores. Dos variables se diseñaron revisando este mismo episodio.
- **La etiqueta.** El satélite no ve el agua entre edificios; la huella de la GVA cubre los cascos urbanos, pero sin
  altura del agua. Por eso la app no muestra grados de gravedad de lo inundado.
- **Sin evaluar:** arrozales, la Albufera y los cauces, donde el satélite no distingue la inundación del agua
  permanente.
- **Las cuencas salen del relieve.** No ven los pasos de agua bajo las autovías, los muros del Plan Sur ni el
  alcantarillado. Donde peor coinciden con las oficiales es junto a la A-7 y la A-3 (Barranc d'en Dolça y Barranc
  Fondo, un 68 % dentro de su oficial).

## 7. Política de reentrenamiento

- Se reentrena cuando haya un episodio nuevo con huella oficial de lo inundado.
- Un modelo nuevo solo sustituye al actual si cumple CA1 a CA4 y no empeora la prueba externa.
- Cada entrenamiento deja su ficha (`model_card.json`) con la versión, la fecha y las métricas, y una línea en
  `experiments.jsonl`.

## 8. Trabajo futuro

- **Validar en otros episodios y cuencas** antes de hablar de generalización.
- **Lluvia:** con varios episodios, estudiar la relación entre la lluvia en la cuenca y el alcance de la inundación.
- **Cuencas:** incluir los pasos de agua bajo las autovías y los encauzamientos donde hoy peor coinciden con las
  oficiales.
- **Avisos por cuenca:** cruzar cada cuenca con las zonas de aviso de AEMET para indicar qué avisos mirar.
