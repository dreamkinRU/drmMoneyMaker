@echo off
rem Деплой статической версии на GitHub Pages (СВОЙ репозиторий dreamkinRU/drmMoneyMaker), Windows.
rem Запускать из корня клона: deploy_pages.bat
rem Предварительно один раз: Settings -> Pages -> Source "Deploy from a branch" -> gh-pages -> / (root).
rem Сайт потом: https://dreamkinru.github.io/drmMoneyMaker/
setlocal
cd /d "%~dp0"

python seed\seed.py || exit /b 1
python export_static.py || exit /b 1

git checkout --orphan gh-pages || exit /b 1
git rm -rf --cached . >nul 2>&1
for /d %%d in (*) do if /i not "%%d"==".git" rd /s /q "%%d" >nul 2>&1
for %%f in (*) do del /q "%%f" >nul 2>&1
xcopy /s /e /y site\* . >nul || exit /b 1
git add -A
git commit -m "deploy static site %date% %time%" || exit /b 1
git push origin gh-pages || exit /b 1
echo OK: ветка gh-pages обновлена. Сайт: https://dreamkinru.github.io/drmMoneyMaker/
exit /b 0
