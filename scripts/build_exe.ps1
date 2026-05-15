param(
    [string]$Python = "python"
)

$ErrorActionPreference = "Stop"

Write-Host "Installing build dependencies..."
& $Python -m pip install --upgrade pip
& $Python -m pip install pyinstaller
& $Python -m pip install -e .

Write-Host "Building EXE..."
& $Python -m PyInstaller `
  --noconfirm `
  --onefile `
  --windowed `
  --name ThreadsControlCenter `
  --paths src `
  src\control_center\main.py

Write-Host "Build complete: dist\\ThreadsControlCenter.exe"
