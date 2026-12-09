
@echo off
setlocal EnableDelayedExpansion

:: TerraSense - Historical Flood Intelligence and Decision-Support Platform
:: start.bat          Development servers
:: start.bat --prod   Production build + Next.js start

title TerraSense
cd /d "%~dp0"

:: 1. Select Python interpreter
:: Prefer the project's virtual environment
if exist ".venv\Scripts\python.exe" (
    set "PYTHON=%CD%\.venv\Scripts\python.exe"
) else (
    set "PYTHON=python"
)

echo ========================================================================
echo    TerraSense - Historical Flood Intelligence and Decision-Support Platform
echo ========================================================================

echo [INFO] Using Python:
"%PYTHON%" --version

:: 2. Environment file (never overwritten)
if not exist .env (
    copy .env.example .env >nul
    echo [INFO] Created .env from .env.example.
    echo [INFO] Set DATABASE_URL and BETTER_AUTH_SECRET before production use.
)

:: Load .env into this window
for /f "usebackq eol=# tokens=1,* delims==" %%A in (".env") do if not "%%A"=="" set "%%A=%%B"

if not defined PORT set "PORT=3000"

:: 3. Python dependencies
echo [1/4] Python dependencies
"%PYTHON%" -m pip install -r requirements.txt --quiet
if errorlevel 1 (
    echo [ERROR] pip install failed.
    exit /b 1
)

:: 4. Node dependencies
echo [2/4] Node.js dependencies
if not exist node_modules (
    where corepack >nul 2>nul
    if !errorlevel! equ 0 (
        call corepack pnpm install --frozen-lockfile
    ) else (
        call npm install
    )
    if errorlevel 1 (
        echo [ERROR] Node.js dependency installation failed.
        exit /b 1
    )
)

:: 5. Database tables
echo [3/4] Database schema (scripts\init_db.py)
"%PYTHON%" scripts\init_db.py
if errorlevel 1 (
    echo [WARNING] Database not reachable.
    echo [WARNING] Browsing works, but sign-in and saved reports need PostgreSQL.
)

:: 6. Start servers
echo [4/4] Starting FastAPI and Next.js
echo Backend: http://127.0.0.1:8000
echo Frontend: http://localhost:%PORT%

start "TerraSense API (FastAPI)" cmd /k ""%PYTHON%" -m uvicorn backend.main:app --host 127.0.0.1 --port 8000"

timeout /t 4 >nul

if /i "%~1"=="--prod" (
    call node_modules\.bin\next build
    if errorlevel 1 exit /b 1

    call node_modules\.bin\next start -p %PORT%
) else (
    call node_modules\.bin\next dev -p %PORT%
)

endlocal
