<#
    Instalador de MusicBox para Windows 11.
    Uso:  powershell -ExecutionPolicy Bypass -File scripts\install.ps1
#>
[CmdletBinding()]
param(
    [switch]$NoAutostart,
    [switch]$NoFirewall
)

$ErrorActionPreference = "Stop"
$AppDir = Split-Path -Parent $PSScriptRoot
Set-Location $AppDir

function Say($msg)  { Write-Host "==> $msg" -ForegroundColor Yellow }
function Warn($msg) { Write-Host "AVISO: $msg" -ForegroundColor DarkYellow }

Say "Comprobando Python…"
$python = "python"
if (Get-Command py -ErrorAction SilentlyContinue) { $python = "py" }
if (-not (Get-Command $python -ErrorAction SilentlyContinue)) {
    throw "No encuentro Python. Instala Python 3.11 o superior desde https://www.python.org/downloads/"
}
$pyArgs = @()
if ($python -eq "py") { $pyArgs = @("-3") }
& $python @pyArgs --version

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Say "Creando entorno virtual…"
    & $python @pyArgs -m venv .venv
}
$venvPython = Join-Path $AppDir ".venv\Scripts\python.exe"
& $venvPython -m pip install --upgrade pip --quiet
& $venvPython -m pip install -r requirements.txt --quiet

Say "Comprobando mpv…"
if (-not (Get-Command mpv -ErrorAction SilentlyContinue)) {
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        Say "Instalando mpv con winget (puede pedir permisos de administrador)…"
        winget install --id shinchiro.mpv --exact --accept-package-agreements --accept-source-agreements --silent
        $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" +
                    [Environment]::GetEnvironmentVariable("Path", "User")
    } else {
        Warn "No hay winget. Descarga mpv desde https://mpv.io/installation/ y añádelo al PATH."
    }
}
if (-not (Get-Command mpv -ErrorAction SilentlyContinue)) {
    Warn "mpv no aparece en el PATH. Si está en otra carpeta, pon la ruta en config.toml → paths.mpv_path"
}

New-Item -ItemType Directory -Force -Path "music", "var" | Out-Null
if (-not (Test-Path "config.toml")) {
    Copy-Item "config.example.toml" "config.toml"
    Say "Creado config.toml"
}

if (-not $NoFirewall) {
    $ruleName = "MusicBox (TCP 8080)"
    if (-not (Get-NetFirewallRule -DisplayName $ruleName -ErrorAction SilentlyContinue)) {
        try {
            New-NetFirewallRule -DisplayName $ruleName -Direction Inbound -Action Allow `
                -Protocol TCP -LocalPort 8080 -ErrorAction Stop | Out-Null
            Say "Puerto 8080 abierto en el firewall"
        } catch {
            Warn "No pude abrir el puerto 8080. Abre PowerShell como administrador y ejecuta:"
            Write-Host '     New-NetFirewallRule -DisplayName "MusicBox (TCP 8080)" -Direction Inbound -Action Allow -Protocol TCP -LocalPort 8080'
        }
    }
}

if (-not $NoAutostart) {
    Say "Activando el arranque automático al iniciar sesión…"
    $startup = [Environment]::GetFolderPath("Startup")
    $shellAuto = New-Object -ComObject WScript.Shell
    $auto = $shellAuto.CreateShortcut((Join-Path $startup "MusicBox.lnk"))
    $auto.TargetPath = Join-Path $AppDir "MusicBox.exe"
    $auto.WorkingDirectory = $AppDir
    $auto.IconLocation = "$(Join-Path $AppDir 'MusicBox.exe'),0"
    $auto.Description = "MusicBox - reproductor de música programado"
    $auto.Save()
}

Say "Creando acceso directo en el escritorio…"
$launcherExe = Join-Path $AppDir "MusicBox.exe"
$target = if (Test-Path $launcherExe) { $launcherExe } else { Join-Path $AppDir ".venv\Scripts\pythonw.exe" }
$arguments = if (Test-Path $launcherExe) { "" } else { "`"$AppDir\launcher.py`"" }
$desktop = [Environment]::GetFolderPath("Desktop")
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut((Join-Path $desktop "MusicBox.lnk"))
$shortcut.TargetPath = $target
$shortcut.Arguments = $arguments
$shortcut.WorkingDirectory = $AppDir
$shortcut.IconLocation = "$(Join-Path $AppDir 'musicbox.ico'),0"
$shortcut.Description = "MusicBox - reproductor de música programado"
$shortcut.Save()

$ip = (Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
    Where-Object { $_.IPAddress -notlike "127.*" -and $_.IPAddress -notlike "169.254.*" } |
    Select-Object -First 1).IPAddress

Say "Listo."
Write-Host "   En este equipo:  http://localhost:8080"
if ($ip) { Write-Host "   En la red:       http://${ip}:8080" }
Write-Host ""
Write-Host "   Detener:   cierra la ventana de MusicBox"
Write-Host "   Arranque:  $([Environment]::GetFolderPath('Startup'))\MusicBox.lnk"
Write-Host "   Logs:      Get-Content var\musicbox.log -Wait"
