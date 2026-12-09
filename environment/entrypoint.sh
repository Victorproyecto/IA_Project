#!/bin/sh
set -e

# El contenedor arranca como root solo para elegir usuario: pasa a ser el dueño de data/ (montada desde el equipo), para
# poder escribir en ella también en Linux, donde el uid del equipo no tiene por qué ser el 1000 de la imagen. Si
# data/ es de root (Docker la crea así si no existe; Docker Desktop la muestra así), se usa el usuario dana
if [ "$(id -u)" = 0 ]; then
  uid=$(stat -c %u /app/data) gid=$(stat -c %g /app/data)
  if [ "$uid" = 0 ]; then
    chown dana:dana /app/data 2>/dev/null || true
    uid=$(id -u dana) gid=$(id -g dana)
  fi
  exec setpriv --reuid="$uid" --regid="$gid" --clear-groups env HOME=/tmp "$0" "$@"
fi

case "$1" in
  all)      exec python -m src.launch ;;
  ingest)   exec python -m src.pipeline.ingest ;;
  pipeline) exec python -m src.pipeline.run ;;
  train)    exec python -m src.pipeline.train ;;
  app)      exec streamlit run src/frontend/app.py --server.address 0.0.0.0 --server.port 8501 --server.headless true ;;
  test)     exec python -m pytest -q -p no:cacheprovider ;;
  *)        echo "Uso: all | ingest | pipeline | train | app | test" >&2; exit 1 ;;
esac
