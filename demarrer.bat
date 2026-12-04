@echo off
rem Demarre l'API, le site web et l'application mobile, chacun dans sa fenetre. Fermer les fenetres pour arreter.
cd /d "%~dp0"
set PYTHONUTF8=1
start "Tetouan Power - API (8010)" cmd /k .venv\Scripts\python.exe -m uvicorn api.main:app --host 0.0.0.0 --port 8010 --env-file .env
start "Tetouan Power - site web (8090)" /d web cmd /k ..\.venv\Scripts\python.exe manage.py runserver 8090
start "Tetouan Power - mobile (8083)" /d mobile cmd /k npm run web
timeout /t 12 /nobreak >nul
start http://localhost:8090
