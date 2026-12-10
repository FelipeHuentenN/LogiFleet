@echo off
rem Ejecuta las pruebas automatizadas (no necesita MySQL: usan una base de prueba temporal).
cd /d "%~dp0"
if not exist "venv\Scripts\python.exe" goto noinstalado
"venv\Scripts\python.exe" -m pytest tests -v
pause
exit /b 0
:noinstalado
echo Primero ejecuta 1_instalar.bat
pause
exit /b 1
