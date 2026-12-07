$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

Write-Host "=== CareerPilot AI - Local Laptop Launcher ===" -ForegroundColor Cyan

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "[1/5] Created .env from .env.example"
}

$VenvPython = Join-Path $Root "backend\.venv\Scripts\python.exe"
if (-not (Test-Path $VenvPython)) {
    Write-Host "[2/5] Creating Python virtual environment..."
    python -m venv (Join-Path $Root "backend\.venv")
    & $VenvPython -m pip install --upgrade pip
    & $VenvPython -m pip install -r (Join-Path $Root "backend\requirements.txt")
} else {
    Write-Host "[2/5] Python venv ready"
}

Write-Host "[3/5] Running database migrations & checking 5,200-job dataset..."
Set-Location (Join-Path $Root "backend")
& $VenvPython -m alembic upgrade head
$JobCount = & $VenvPython -c "import asyncio, sqlite3; conn=sqlite3.connect('careerpilot.db'); print(conn.execute('SELECT COUNT(*) FROM jobs').fetchone()[0])"
if ([int]$JobCount -lt 5000) {
    Write-Host "Seeding 5,200 jobs and embeddings..."
    & $VenvPython (Join-Path $Root "scripts\seed_jobs.py")
} else {
    Write-Host "Database already has $JobCount jobs"
}

Set-Location (Join-Path $Root "frontend")
if (-not (Test-Path "node_modules")) {
    Write-Host "[4/5] Installing frontend dependencies..."
    npm install
} else {
    Write-Host "[4/5] Frontend dependencies ready"
}

Write-Host "[5/5] Starting Backend (:8000) and Frontend (:5173)..." -ForegroundColor Green
Start-Process -FilePath $VenvPython -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000" -WorkingDirectory (Join-Path $Root "backend")
Start-Process -FilePath "npm" -ArgumentList "run", "dev", "--", "--host", "127.0.0.1", "--port", "5173" -WorkingDirectory (Join-Path $Root "frontend")

Write-Host ""
Write-Host "CareerPilot AI is running!" -ForegroundColor Green
Write-Host "  Frontend: http://127.0.0.1:5173"
Write-Host "  Backend:  http://127.0.0.1:8000/docs"
