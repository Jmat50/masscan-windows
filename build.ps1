$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

Write-Host "Installing Python dependencies..."
python -m pip install -r requirements.txt

Write-Host "Building Masscan backend..."
Push-Location "upstream-reference"
mingw32-make
Pop-Location

Write-Host "Running Masscan self-test..."
& ".\upstream-reference\bin\masscan.exe" --selftest

Write-Host "Running Python tests..."
python -m unittest discover -s tests -v

Write-Host "Build completed."
