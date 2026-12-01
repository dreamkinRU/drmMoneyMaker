@echo off
chcp 65001 >nul
rem Обновление приложения и перезапуск, Windows. Запускается кнопкой ⟳ из веб-страницы или вручную
rem git-шаги необязательны, ошибки пишутся в update.log; главное — сервер поднимется снова
rem Порт по умолчанию 8000, меняется переменной APP_PORT, лог app.log, pid в .app.pid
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
%PYCMD% -m pip install -q -r requirements.txt
if errorlevel 1 echo %date% %time% pip failed, continue >> update.log
%PYCMD% seed\seed.py
if errorlevel 1 echo %date% %time% seed failed, continue >> update.log
echo %date% %time% deps+seed done >> update.log

rem Остановить старый сервер: pid-файл, затем по строке app.py, затем ждём пока порт освободится
if exist .app.pid (
  for /f "usebackq delims=" %%p in (.app.pid) do taskkill /PID %%p /F >nul 2>&1
)
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"CommandLine LIKE '%%app.py%%'\" | ForEach-Object { try { Stop-Process -Id $_.ProcessId -Force } catch {} }" >nul 2>&1
set "freed="
for /l %%i in (1,1,10) do (
  if not defined freed (
    %PYCMD% -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:%APP_PORT%/', timeout=1).status==200 else 1)" 2>nul
    if !errorlevel!==1 set "freed=1"
    if not defined freed timeout /t 1 /nobreak >nul
  )
)
echo %date% %time% port freed >> update.log

rem Старт сервера с повторными попытками: сначала PYCMD, потом второй интерпретатор
start /b %PYCMD% app.py > app.log 2>&1
set "ok="
for /l %%i in (1,1,25) do (
  if not defined ok (
    %PYCMD% -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:%APP_PORT%/', timeout=2).status==200 else 1)" 2>nul
    if !errorlevel!==0 set "ok=1"
    if not defined ok timeout /t 1 /nobreak >nul
  )
)
if not defined ok (
  echo %date% %time% first start failed, retry with other interpreter >> update.log
  if /i "%PYCMD%"=="python" ( set "PYCMD2=py" ) else ( set "PYCMD2=python" )
  where %PYCMD2% >nul 2>&1
  if errorlevel 1 ( set "PYCMD2=%PYCMD%" )
  start /b %PYCMD2% app.py > app.log 2>&1
  for /l %%i in (1,1,25) do (
    if not defined ok (
      %PYCMD% -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:%APP_PORT%/', timeout=2).status==200 else 1)" 2>nul
      if !errorlevel!==0 set "ok=1"
      if not defined ok timeout /t 1 /nobreak >nul
    )
  )
)
if defined ok (
  powershell -NoProfile -Command "(Get-CimInstance Win32_Process -Filter \"CommandLine LIKE '%%app.py%%'\").ProcessId | Select-Object -First 1" > .app.pid 2>nul
  echo %date% %time% OK server up >> update.log
  echo OK: перезапущено, адрес http://127.0.0.1:%APP_PORT% , логи app.log и update.log
  exit /b 0
) else (
  echo %date% %time% ERROR server did not start >> update.log
  echo ОШИБКА: сервер не поднялся, смотри app.log и update.log 1>&2
  exit /b 1
)
