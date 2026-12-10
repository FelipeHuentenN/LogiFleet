@echo off
rem Crea la base logifleet_db y carga la estructura y los datos de prueba.
rem ATENCION: si la base ya existe, la BORRA y la vuelve a crear (sirve para reiniciar la demo).
cd /d "%~dp0\1_base_de_datos"
set "MYSQL=C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe"
if not exist "%MYSQL%" goto sinmysql

echo Esto BORRA y vuelve a crear la base "logifleet_db" con los datos de prueba.
set /p OK=Escribe SI para continuar: 
if /i not "%OK%"=="SI" exit /b 0

set /p CLAVE=Clave de MySQL (usuario root): 
set "MYSQL_PWD=%CLAVE%"

rem Se arma un unico script: crear base + estructura + datos
echo DROP DATABASE IF EXISTS logifleet_db; > "%TEMP%\lf_head.sql"
echo CREATE DATABASE logifleet_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci; >> "%TEMP%\lf_head.sql"
echo USE logifleet_db; >> "%TEMP%\lf_head.sql"
copy /b "%TEMP%\lf_head.sql"+"logifleet_estructura_mysql.sql"+"logifleet_datos_mysql.sql" "%TEMP%\lf_todo.sql" >nul

"%MYSQL%" -u root --default-character-set=utf8mb4 < "%TEMP%\lf_todo.sql"
if errorlevel 1 goto error

echo.
echo Verificacion (debe mostrar 26 paradas):
"%MYSQL%" -u root --default-character-set=utf8mb4 logifleet_db -e "SELECT COUNT(*) AS paradas FROM parada_ruta;"
del "%TEMP%\lf_head.sql" "%TEMP%\lf_todo.sql" >nul 2>&1
echo.
echo LISTO. Siguiente paso: 3_iniciar_todo.bat
pause
exit /b 0

:sinmysql
echo No se encontro mysql.exe en "%MYSQL%".
echo Instala MySQL Community Server 8.0 o carga los scripts a mano (ver la guia, seccion Solucion de problemas).
pause
exit /b 1

:error
echo.
echo Ocurrio un error. Revisa la clave de MySQL y que el servicio MySQL80 este iniciado.
pause
exit /b 1
