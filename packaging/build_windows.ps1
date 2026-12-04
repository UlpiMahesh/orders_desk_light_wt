# Build a distributable Windows installer and portable ZIP.
# Run from the project root:
#   powershell -NoProfile -ExecutionPolicy Bypass -File .\packaging\build_windows.ps1
#
# Requirements on the build PC:
#   - Windows 10/11 x64
#   - Python 3.12 x64 (py launcher)
#   - Inno Setup 6 or 7
#
# The build uses an isolated .buildvenv and does not modify the developer .venv.

$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

function Find-Iscc {
    $candidates = @(
        "$env:ProgramFiles\Inno Setup 7\ISCC.exe",
        "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
        "${env:ProgramFiles(x86)}\Inno Setup 7\ISCC.exe",
        "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
        "$env:LOCALAPPDATA\Programs\Inno Setup 7\ISCC.exe",
        "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
    ) | Where-Object { $_ -and (Test-Path $_) }

    if ($candidates.Count -gt 0) { return $candidates[0] }

    $cmd = Get-Command ISCC.exe -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }

    throw "Inno Setup compiler (ISCC.exe) not found. Install Inno Setup 6/7 from https://jrsoftware.org/isdl.php and rerun."
}

# Pin the build interpreter to Python 3.12 to match CI and avoid accidentally
# building with a newer local Python runtime that has not been validated.
py -3.12 --version
if ($LASTEXITCODE -ne 0) {
    throw "Python 3.12 x64 was not found. Install Python 3.12 x64 and enable the Python launcher."
}

if (-not (Test-Path ".buildvenv\Scripts\python.exe")) {
    py -3.12 -m venv .buildvenv
}
$python = Join-Path (Get-Location) ".buildvenv\Scripts\python.exe"
$pip = Join-Path (Get-Location) ".buildvenv\Scripts\pip.exe"
$pyinstaller = Join-Path (Get-Location) ".buildvenv\Scripts\pyinstaller.exe"

& $python -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw "pip upgrade failed." }

& $pip install -r requirements.txt pyinstaller pytest
if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed." }

$env:QT_QPA_PLATFORM = "offscreen"
& $python -m pytest -q
if ($LASTEXITCODE -ne 0) { throw "Tests failed; refusing to package." }

# Install Chromium inside the Playwright package so it is included in the
# one-folder PyInstaller distribution.
$env:PLAYWRIGHT_BROWSERS_PATH = "0"
& $python -m playwright install chromium
if ($LASTEXITCODE -ne 0) { throw "Playwright Chromium installation failed." }

& $pyinstaller packaging\orders_desk.spec --noconfirm --clean
if ($LASTEXITCODE -ne 0) { throw "PyInstaller build failed." }

$appExe = Join-Path (Get-Location) "dist\OrdersDesk\OrdersDesk.exe"
$pythonDll = Join-Path (Get-Location) "dist\OrdersDesk\_internal\python312.dll"
if (-not (Test-Path $appExe)) { throw "Expected app executable missing: $appExe" }
if (-not (Test-Path $pythonDll)) {
    $found = Get-ChildItem "dist\OrdersDesk\_internal" -Filter "python*.dll" -ErrorAction SilentlyContinue
    if (-not $found) { throw "Python runtime DLL missing from PyInstaller output." }
}

$versionLine = Select-String -Path "src\orders_desk\__init__.py" -Pattern '__version__\s*=\s*"(.+)"'
if (-not $versionLine) { throw "Could not read application version." }
$version = $versionLine.Matches[0].Groups[1].Value

$iscc = Find-Iscc
New-Item -ItemType Directory -Force "dist-installer" | Out-Null
& $iscc "/DAppVersion=$version" "packaging\installer.iss"
if ($LASTEXITCODE -ne 0) { throw "Inno Setup compilation failed." }

$setupExe = "dist-installer\OrdersDesk-Setup-$version.exe"
if (-not (Test-Path $setupExe)) { throw "Installer was not created: $setupExe" }

$portableZip = "dist-installer\OrdersDesk-Portable-$version.zip"
if (Test-Path $portableZip) { Remove-Item $portableZip -Force }
Compress-Archive -Path "dist\OrdersDesk\*" -DestinationPath $portableZip -CompressionLevel Optimal

$releaseReadme = "dist-installer\TEAM-INSTALL.txt"
@"
ORDERS DESK $version - TEAM INSTALLATION

1. Extract this ZIP.
2. Run OrdersDesk-Setup-$version.exe.
3. Keep the default per-user installation location.
4. Leave 'Create a desktop shortcut' selected.
5. Launch Orders Desk from the Desktop shortcut.

The installer installs the complete application folder, including _internal.
Do NOT copy OrdersDesk.exe by itself to the Desktop.

User workspaces and business files are stored separately under:
Documents\OrdersDesk

Uninstalling the application does not intentionally remove the workspace.
Each employee must use their own approved portal credentials and their own
master workbooks. Do not share credential workbooks through this release ZIP.

PORTABLE VERSION:
Extract OrdersDesk-Portable-$version.zip to a permanent folder and run
OrdersDesk.exe from inside the extracted OrdersDesk folder. Keep _internal
and all other files/folders together. Create a shortcut to that executable
if desired; never copy only the EXE.
"@ | Set-Content -Encoding UTF8 $releaseReadme

$bundle = "dist-installer\OrdersDesk-Team-Release-$version.zip"
if (Test-Path $bundle) { Remove-Item $bundle -Force }
Compress-Archive -Path $setupExe, $portableZip, $releaseReadme -DestinationPath $bundle -CompressionLevel Optimal

Write-Host ""
Write-Host "BUILD SUCCESSFUL"
Write-Host "Installer: $setupExe"
Write-Host "Portable:  $portableZip"
Write-Host "Team ZIP:  $bundle"
Write-Host "Share the Team ZIP with employees. Do not share the dist folder or a lone EXE."
