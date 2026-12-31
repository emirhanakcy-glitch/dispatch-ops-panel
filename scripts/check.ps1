# Tüm kontroller: backend pytest + frontend tsc + vitest + vite build.
# Kullanım (PowerShell, depo kökünden):  .\scripts\check.ps1
# Backend sanal ortamı (.venv) etkinleştirilmiş olmalı.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot

function Step([string]$name, [string]$dir, [scriptblock]$cmd) {
    Write-Host "== $name" -ForegroundColor Cyan
    Push-Location (Join-Path $root $dir)
    try {
        & $cmd
        if ($LASTEXITCODE -ne 0) { throw "$name başarısız (çıkış kodu $LASTEXITCODE)" }
    }
    finally { Pop-Location }
}

Step "backend: pytest"     "backend"  { python -m pytest -q }
Step "frontend: tsc"       "frontend" { npm run typecheck }
Step "frontend: vitest"    "frontend" { npm test }
Step "frontend: vite build" "frontend" { npm run build }
Write-Host "Tüm kontroller geçti." -ForegroundColor Green
