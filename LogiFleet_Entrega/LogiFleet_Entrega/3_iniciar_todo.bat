@echo off
rem Inicia las dos apps, cada una en su propia ventana, pidiendo la clave de MySQL una sola vez.
cd /d "%~dp0"
if not exist "venv\Scripts\python.exe" goto noinstalado

set /p LOGIFLEET_DB_PASSWORD=Clave de MySQL (usuario root): 

start "LogiFleet - Administracion (puerto 8080)" "%~dp03a_iniciar_administracion.bat"
start "LogiFleet - Trabajadores (puerto 8081)" "%~dp03b_iniciar_trabajadores.bat"

echo.
echo Panel de administracion (PC):  http://localhost:8080
echo App de trabajadores (celular): http://IP-DEL-PC:8081
echo.
echo IP del PC (usa la del adaptador "Ethernet" o "Wi-Fi", no la de WSL / vEthernet):
ipconfig | findstr /i "IPv4"
echo.
echo Para detener las apps, cierra sus ventanas.
pause
exit /b 0

:noinstalado
echo Primero ejecuta 1_instalar.bat
pause
exit /b 1
