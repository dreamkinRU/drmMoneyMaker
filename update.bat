@echo off
chcp 65001 >nul
rem Обновление приложения и перезапуск одним файлом, Windows
rem Запускается кнопкой ⟳ из веб-страницы или вручную двойным кликом
rem update.bat ставит зависимости, заполняет БД сидом и перезапускает сервер python app.py
rem git-шаги необязательны: если git недоступен, код уже обновлён zip-фолбэком из приложения; ошибки пишутся в update.log
rem Порт по умолчанию 8000, меняется переменной APP_PORT, лог app.log, pid в файле .app.pid
rem ВАЖНО: git pull перезаписывает этот файл, поэтому выполнение идёт из копии в TEMP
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
where python >nul 2>&1
if errorlevel 1 ( set "PYCMD=py" ) else ( set "PYCMD=python" )
echo %date% %time% update start >> update.log

git fetch origin
if errorlevel 1 echo %date% %time% git fetch failed, continue >> update.log
git checkout main 2>nul
git pull --ff-only origin main
if errorlevel 1 (
  echo %date% %time% ff-only pull failed >> update.log
  git reset --hard origin/main 2>>update.log
)
echo %date% %time% code step done >> update.log
%PYCMD% -m pip install -q -r requirements.txt
if errorlevel 1 echo %date% %time% pip failed, continue >> update.log
%PYCMD% seed\seed.py
if errorlevel 1 echo %date% %time% seed failed, continue >> update.log
echo %date% %time% seed done >> update.log

rem Остановить работающий экземпляр: сначала по pid-файлу, затем по строке app.py
if exist .app.pid (
  for /f "usebackq delims=" %%p in (.app.pid) do taskkill /PID %%p /F >nul 2>&1
  timeout /t 1 /nobreak >nul
)
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"CommandLine LIKE '%%app.py%%'\" | ForEach-Object { try { Stop-Process -Id $_.ProcessId -Force } catch {} }" >nul 2>&1
timeout /t 1 /nobreak >nul

start /b %PYCMD% app.py > app.log 2>&1
echo %date% %time% server started >> update.log

rem health-check без goto и меток, цикл for со счётчиком и переменной-флагом
set "ok="
for /l %%i in (1,1,20) do (
  if not defined ok (
    %PYCMD% -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:%APP_PORT%/', timeout=2).status==200 else 1)" 2>nul
    if !errorlevel!==0 set "ok=1"
    if not defined ok timeout /t 1 /nobreak >nul
  )
)
if defined ok (
  powershell -NoProfile -Command "(Get-CimInstance Win32_Process -Filter \"CommandLine LIKE '%%app.py%%'\").ProcessId | Select-Object -First 1" > .app.pid 2>nul
  echo %date% %time% OK pid written >> update.log
  echo OK: перезапущено, адрес http://127.0.0.1:%APP_PORT% , логи app.log и update.log
  exit /b 0
) else (
  echo %date% %time% ERROR server did not start >> update.log
  echo ОШИБКА: приложение не поднялось, смотри app.log и update.log 1>&2
  exit /b 1
)
