#!/bin/sh
# Сид БД идемпотентный: при первом старте зальёт 30 идей, дальше не трогает существующую.
set -e
python seed/seed.py
exec gunicorn -b 0.0.0.0:8000 -w 2 --timeout 60 app:app
