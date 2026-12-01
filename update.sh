#!/usr/bin/env bash
# Обновление приложения и перезапуск — одним файлом.
# Запускать из корня клона на своей машине:
#   ./update.sh            — git pull + зависимости + сид БД + перезапуск (python app.py, порт 8000)
#   ./update.sh --docker   — живая версия в контейнере: docker compose up -d --build
# Остановка локального процесса: kill $(cat .app.pid)
set -euo pipefail
cd "$(dirname "$0")"

git fetch origin
git checkout main 2>/dev/null || true
git pull --ff-only origin main
python3 -m pip install -q -r requirements.txt
python3 seed/seed.py

APP_PORT="${APP_PORT:-8000}"

if [ "${1:-}" = "--docker" ]; then
  docker compose up -d --build
  echo "OK (docker): http://127.0.0.1:${APP_PORT}"
  exit 0
fi

if [ -f .app.pid ] && kill -0 "$(cat .app.pid)" 2>/dev/null; then
  kill "$(cat .app.pid)" || true
  sleep 1
fi
# если порт занят «осиротевшим» экземпляром без pid-файла — снять его
if ! python3 -c "import socket; s=socket.socket(); s.bind(('127.0.0.1',${APP_PORT})); s.close()" 2>/dev/null; then
  pkill -f "python3 app.py" 2>/dev/null || true
  sleep 1
fi
HOST=127.0.0.1 PORT="$APP_PORT" nohup python3 app.py > app.log 2>&1 &
echo $! > .app.pid

for _ in $(seq 1 20); do
  if python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:${APP_PORT}/', timeout=2)" 2>/dev/null; then
    echo "OK: перезапущено → http://127.0.0.1:${APP_PORT} (pid $(cat .app.pid), лог: app.log)"
    exit 0
  fi
  sleep 0.5
done
echo "ОШИБКА: не поднялось, см. app.log" >&2
exit 1
