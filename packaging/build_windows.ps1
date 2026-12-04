# Build the Windows installer on Windows.
# Requires Python 3.12+ and Inno Setup 6.
# Usage from project root: powershell -ExecutionPolicy Bypass -File .\packaging\build_windows.ps1
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

# Start clean so an old venv/browser cache cannot leak into the package.
if (Test-Path ".buildvenv") { Remove-Item ".buildvenv" -Recurse -Force }
if (Test-Path "build") { Remove-Item "build" -Recurse -Force }
if (Test-Path "dist") { Remove-Item "dist" -Recurse -Force }

py -3.12 -m venv .buildvenv
$python = ".\.buildvenv\Scripts\python.exe"
& $python -m pip install --upgrade pip
& $python -m pip install -r requirements.txt pyinstaller pytest

# IMPORTANT: Do not run `playwright install chromium`.
# The application must use installed Microsoft Edge via channel="msedge".
Remove-Item Env:PLAYWRIGHT_BROWSERS_PATH -ErrorAction SilentlyContinue

& $python -m pytest -q
if ($LASTEXITCODE -ne 0) { throw "Tests failed; installer was not built." }

& $python -m PyInstaller packaging\orders_desk.spec --noconfirm --clean
if ($LASTEXITCODE -ne 0) { throw "PyInstaller build failed." }

$version = (Select-String -Path src\orders_desk\__init__.py -Pattern '__version__ = "(.+)"').Matches[0].Groups[1].Value

$iscc = Get-Command ISCC.exe -ErrorAction SilentlyContinue
if (-not $iscc) {
    $candidate = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
    if (-not (Test-Path $candidate)) { throw "Inno Setup 6 not found. Install it, then rerun." }
    $isccPath = $candidate
} else {
    $isccPath = $iscc.Source
}

New-Item -ItemType Directory -Force "dist-installer" | Out-Null
& $isccPath "/DAppVersion=$version" packaging\installer.iss
if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed." }

# Keep the CI artifact lean: only the installer ZIP, not the portable folder ZIP.
$setup = Get-ChildItem "dist-installer" -Filter "*.exe" | Select-Object -First 1
if (-not $setup) { throw "Installer EXE was not created." }
$zipPath = "dist-installer\OrdersDesk-Setup-$version.zip"
Compress-Archive -Path $setup.FullName -DestinationPath $zipPath -Force

Write-Host "Build complete: $zipPath"
