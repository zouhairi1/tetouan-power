@echo off
rem Demonstration avec la date d'aujourd'hui (mesures de TEST : 2017 decalees). L'API doit avoir demarre une fois.
rem   demo_2026.bat            sauvegarde la base, ecrit donnees\mesures_TEST_2026_decalees_de_2017.csv
rem   demo_2026.bat restaurer  remet la base de demonstration (aout 2017)
cd /d "%~dp0"
set PYTHONUTF8=1
.venv\Scripts\python.exe src\demo_2026.py %*
