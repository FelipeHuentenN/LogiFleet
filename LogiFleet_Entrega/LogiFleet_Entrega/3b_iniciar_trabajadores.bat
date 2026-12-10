@echo off
rem Inicia la app de trabajadores en http://localhost:8081
cd /d "%~dp0\3_app_trabajadores\python"
if "%LOGIFLEET_DB_PASSWORD%"=="" set /p LOGIFLEET_DB_PASSWORD=Clave de MySQL (usuario root): 
"%~dp0venv\Scripts\python.exe" login.py
pause
