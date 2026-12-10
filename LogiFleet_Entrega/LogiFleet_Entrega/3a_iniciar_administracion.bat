@echo off
rem Inicia el panel de administracion en http://localhost:8080
cd /d "%~dp0\2_app_administracion\python"
if "%LOGIFLEET_DB_PASSWORD%"=="" set /p LOGIFLEET_DB_PASSWORD=Clave de MySQL (usuario root): 
"%~dp0venv\Scripts\python.exe" login.py
pause
