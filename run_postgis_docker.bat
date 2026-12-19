@echo off
cd /d "%~dp0"
echo [1/4] Dang khoi dong container PostgreSQL + PostGIS (port 5433)...
docker compose up -d
if errorlevel 1 (
    echo.
    echo [LOI] Hay mo phan mem Docker Desktop len truoc roi chay lai file nay!
    pause
    exit /b 1
)

echo [2/4] Dang tao file .env ket noi Docker PostGIS...
(
echo PGHOST=localhost
echo PGPORT=5433
echo PGUSER=postgres
echo PGPASSWORD=gis3d_password
echo PGDATABASE=gis3d_db
) > .env

echo [3/4] Dang doi PostGIS san sang...
setlocal enabledelayedexpansion
for /L %%i in (1,1,20) do (
    docker exec gis3d_postgis pg_isready -U postgres -d gis3d_db >nul 2>&1
    if !errorlevel! == 0 goto :ready
    timeout /t 2 /nobreak >nul
)
:ready

echo [4/4] Dang tao bang 3D va nap du lieu mau vao PostGIS...
"C:\Users\admin\AppData\Local\Python\pythoncore-3.14-64\python.exe" database\init_db.py
echo.
echo [HOAN TAT] Nhan phim bat ky de tiep tuc...
pause
