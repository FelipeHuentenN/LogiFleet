@echo off
rem Crea el entorno virtual e instala las librerias de las dos apps (se hace una sola vez).
cd /d "%~dp0"
echo Creando entorno virtual...
python -m venv venv
if errorlevel 1 goto error
echo Instalando librerias (puede tardar un par de minutos)...
"venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto error
echo.
echo LISTO. Siguiente paso: 2_cargar_base_de_datos.bat
pause
exit /b 0
:error
echo.
echo Ocurrio un error. Verifica que Python 3.10 o superior este instalado (marcando "Add to PATH").
pause
exit /b 1
