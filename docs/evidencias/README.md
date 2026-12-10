# Ejecución completa de la receta (v1.0.0)

Registro de una ejecución de principio a fin con los datos reales, para acreditar que la receta funciona y que
reproduce el modelo que muestra la aplicación. Cierra el punto 2 de la corrección de la Fase 2.

- **Fecha:** 10/12/2026, de 19:55 a 20:05 (hora peninsular; dentro de los registros, las horas van en UTC).
- **Código:** commit `cb7055b` de la rama `rafa`, con `docs/ALCANCE.md`, `tests/test_aceptacion.py` y la copia de
  `app_data/` en el `Dockerfile` aún sin commitear: van en el mismo commit que esta documentación.
- **Datos:** el zip de `data/raw` de Google Drive (versión del 10/12/2026, 2,0 GB).
- **Entorno:** la imagen Docker del proyecto (`environment/Dockerfile`), en Windows 11 con Docker Desktop.

## Pasos

Cada paso se lanzó con Docker Compose y su salida completa está en el registro indicado.

| # | Comando | Qué hace | Duración | Resultado | Registro |
| --- | --- | --- | --- | --- | --- |
| 1 | `docker compose run --rm ingest` | `data/raw` -> `data/preparados`, altura sobre el cauce y cuencas | 151 s | Correcto | [1_ingest.log](1_ingest.log) |
| 2 | `docker compose run --rm pipeline` | Celdas, variables, etiquetas y prueba externa | 354 s | Correcto | [2_run.log](2_run.log) |
| 3 | `docker compose run --rm train` | Validación por bloques, selección, umbrales, ficha y predicciones | 50 s | Correcto | [3_train.log](3_train.log) |
| 4 | `python -m src.pipeline.compare_basins` (en el contenedor) | Comparación de las cuencas con las oficiales del MITECO | 3 s | Correcto | [4_compare_basins.log](4_compare_basins.log) |
| 5 | `docker compose run --rm test` | Todos los tests, con los datos preparados | 59 s | 46 de 46 | [5_pytest.log](5_pytest.log) |

En total, unos 10 minutos.

## Resultados

- **Datos:** 41.401 celdas de 100 m, el 23,6 % inundadas en la DANA; 23.024 celdas en la prueba externa de la Ribera.
- **Modelo elegido:** Random Forest `0.4.0-rf`, con Recall 0,80, F1 0,722, ROC-AUC 0,920 y PR-AUC 0,749 en la
  validación por bloques de 1 km. La regresión logística queda en F1 0,602.
- **Mapas oficiales tal cual:** PATRICOVA F1 0,458 y SNCZI T=500 F1 0,646.
- **Prueba externa (Ribera):** F1 0,066 y ROC-AUC 0,592; PATRICOVA y el SNCZI, F1 0,81 y 0,84.
- **Niveles del mapa:** 7.181 celdas Alto, 4.749 Medio y 29.471 Bajo.
- **Cuencas frente al MITECO:** el 84 % de las celdas está en una cuenca que cae al menos un 80 % dentro de la oficial.
  Tabla completa en [comparacion_cuencas_miteco.csv](comparacion_cuencas_miteco.csv).
- **Tests:** 46 de 46 correctos.

## Reproduce el modelo publicado

La ficha de esta ejecución, [model_card.json](model_card.json), es idéntica a la que usa la aplicación
(`app_data/modelos/model_card.json`), salvo la fecha de entrenamiento (`trained_at`). Mismas métricas, umbrales,
importancia de las variables y resultados de la prueba externa: lo que enseña la aplicación sale de esta receta.

## Criterios de aceptación

Con estos resultados se cumplen los criterios de [ALCANCE.md](../ALCANCE.md):

| # | Criterio | Valor |
| --- | --- | --- |
| CA1 | Recall >= 0,80 | 0,80 |
| CA2 | F1 >= 0,70 | 0,722 |
| CA3 | F1 claramente mejor que marcarlo todo (0,38) | 0,722 |
| CA4 | Prueba externa declarada | Ribera, ROC-AUC 0,592 |
| CA5 y CA6 | La app arranca con `app_data/` y muestra aviso, nivel en texto y versión | Test correcto |
| CA7 | Cuenca del Poyo frente al MITECO (IoU >= 0,90) y 80 % de las celdas en cuencas que coinciden | IoU 0,95; 84 % |
| CA8 | Celdas de riesgo medio o alto con cuenca (>= 99 %) | 99,8 % |

## Cómo repetirla

```bash
docker compose run --rm ingest
docker compose run --rm pipeline
docker compose run --rm train
docker compose run --rm --entrypoint python test -m src.pipeline.compare_basins
docker compose run --rm test
```

Antes, el zip de Google Drive descomprimido en `data/` (o `docker compose up`, que lo descarga). La comparación de
cuencas necesita además las subcuencas del MITECO, incluidas en ese zip.
