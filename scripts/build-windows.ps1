<#
    Compila MusicBox.exe autónomo (no requiere Python para ejecutarse).
    El resultado queda en dist\MusicBox\.
#>
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "==> Creando entorno virtual…" -ForegroundColor Yellow
    python -m venv .venv
    .\.venv\Scripts\pip install --quiet -r requirements.txt
}
.\.venv\Scripts\pip install --quiet pyinstaller

Write-Host "==> Compilando ejecutable…" -ForegroundColor Yellow
.\.venv\Scripts\pyinstaller --noconfirm --onedir --windowed --name MusicBox `
    --icon "$root\musicbox.ico" `
    --add-data "$root\musicbox.png;." `
    --add-data "$root\config.example.toml;." `
    --add-data "$root\musicbox\templates;musicbox\templates" `
    --distpath "$root\dist" --workpath "$root\var\build" --specpath "$root\var" `
    --exclude-module unittest --exclude-module pydoc `
    windows_app.py

Write-Host ""
Write-Host "Listo: dist\MusicBox\MusicBox.exe" -ForegroundColor Green
Write-Host "Para sustituir el de la carpeta del proyecto (con la app cerrada):"
Write-Host "  Copy-Item dist\MusicBox\MusicBox.exe . -Force"
Write-Host "  Copy-Item dist\MusicBox\_internal . -Recurse -Force"
