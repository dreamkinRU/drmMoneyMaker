#!/usr/bin/env bash
# Деплой статической версии на GitHub Pages (СВОЙ репозиторий dreamkinRU/drmMoneyMaker).
# Запускать на СВОЕЙ машине из корня клона:
#   git clone https://github.com/dreamkinRU/drmMoneyMaker.git && cd drmMoneyMaker
#   ./deploy_pages.sh
# Предварительно один раз: Settings → Pages → Source «Deploy from a branch» → ветка gh-pages, папка / (root).
# Тогда сайт появится по адресу https://dreamkinru.github.io/drmMoneyMaker/
set -euo pipefail
cd "$(dirname "$0")"

python3 seed/seed.py
python3 export_static.py

git checkout --orphan gh-pages
git rm -rf --cached . >/dev/null 2>&1 || true
find . -mindepth 1 -maxdepth 1 ! -name '.git' -exec rm -rf {} +
cp -r site/. .
git add -A
git commit -m "deploy static site $(date -u '+%Y-%m-%dT%H:%M:%SZ')"
git push origin gh-pages
echo "OK: ветка gh-pages обновлена. Сайт: https://dreamkinru.github.io/drmMoneyMaker/ (нужно включить Pages в Settings → Pages)"
