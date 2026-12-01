@echo off
chcp 65001 >nul
rem Обновление приложения и перезапуск одним файлом, Windows
rem Запуск из корня клона двойным кликом или командой update.bat
rem update.bat делает git pull, ставит зависимости, заполняет БД сидом и перезапускает сервер python app.py
rem Порт по умолчанию 8000, меняется переменной APP_PORT, лог app.log, pid в файле .app.pid
rem ВАЖНО: git pull перезаписывает этот файл на диске, поэтому выполняется копия из TEMP
setlocal EnableDelayedExpansion
if not defined DRM_ROOT set "DRM_ROOT=%~dp0"
if /i not "%~f0"=="%TEMP%\drm_mm_update_run.bat" (
  copy /y "%~f0" "%TEMP%\drm_mm_update_run.bat" >nul
  call "%TEMP%\drm_mm_update_run.bat"
  exit /b %errorlevel%
)
cd /d "%DRM_ROOT%"
set "APP_PORT=%APP_PORT%"
if "%APP_PORT%"=="" set "APP_PORT=8000"

git fetch origin || exit /b 1
git checkout main 2>nul
git pull --ff-only origin main || exit /b 1
python -m pip install -q -r requirements.txt || exit /b 1
python seed\seed.py || exit /b 1

rem Остановить работающий экземпляр: сначала по pid-файлу, затем по командной строке app.py
if exist .app.pid (
  for /f "usebackq delims=" %%p in (.app.pid) do taskkill /PID %%p /F >nul 2>&1
  timeout /t 1 /nobreak >nul
)
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"CommandLine LIKE '%%app.py%%'\" | ForEach-Object { try { Stop-Process -Id $_.ProcessId -Force } catch {} }" >nul 2>&1
timeout /t 1 /nobreak >nul

start /b python app.py > app.log 2>&1

rem health-check без goto и меток, цикл for с отложенным раскрытием переменных
set "ok="
for /l %%i in (1,1,20) do (
  if not defined ok (
    python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:%APP_PORT%/', timeout=2).status==200 else 1)" 2>nul
    if !errorlevel!==0 set "ok=1"
    if not defined ok timeout /t 1 /nobreak >nul
  )
)
if defined ok (
  powershell -NoProfile -Command "(Get-CimInstance Win32_Process -Filter \"CommandLine LIKE '%%app.py%%'\").ProcessId | Select-Object -First 1" > .app.pid 2>nul
  echo OK: перезапущено, адрес http://127.0.0.1:%APP_PORT% , лог app.log
  exit /b 0
) else (
  echo ОШИБКА: приложение не поднялось, смотри app.log 1>&2
  exit /b 1
)
