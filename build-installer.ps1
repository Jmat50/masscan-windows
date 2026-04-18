$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

Write-Host "Preparing application build..."
powershell -ExecutionPolicy Bypass -File .\build.ps1

Write-Host "Ensuring PyInstaller is available..."
python -m pip install pyinstaller

$iscc = Get-Command ISCC -ErrorAction SilentlyContinue
if (-not $iscc) {
    Write-Host "Installing Inno Setup..."
    winget install --id JRSoftware.InnoSetup --exact --accept-package-agreements --accept-source-agreements --disable-interactivity
    $iscc = Get-Command ISCC -ErrorAction SilentlyContinue
}

if (-not $iscc) {
    $fallback = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
    if (Test-Path $fallback) {
        $iscc = @{ Source = $fallback }
    }
}

if (-not $iscc) {
    $userInstall = "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
    if (Test-Path $userInstall) {
        $iscc = @{ Source = $userInstall }
    }
}

if (-not $iscc) {
    $registryInstall = Get-ItemProperty `
        'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*', `
        'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*', `
        'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*' `
        -ErrorAction SilentlyContinue |
        Where-Object { $_.DisplayName -like '*Inno Setup*' -and $_.InstallLocation } |
        Select-Object -First 1

    if ($registryInstall) {
        $candidate = Join-Path $registryInstall.InstallLocation 'ISCC.exe'
        if (Test-Path $candidate) {
            $iscc = @{ Source = $candidate }
        }
    }
}

if (-not $iscc) {
    throw "ISCC.exe was not found after attempting to install Inno Setup."
}

Write-Host "Cleaning previous packaging output..."
Remove-Item -Recurse -Force .\build -ErrorAction SilentlyContinue
Remove-Item -Recurse -Force .\dist -ErrorAction SilentlyContinue
Remove-Item -Recurse -Force .\installer-output -ErrorAction SilentlyContinue

Write-Host "Building frozen application..."
python -m PyInstaller .\packaging\masscan_windows_gui.spec --noconfirm --clean

Write-Host "Compiling installer..."
& $iscc.Source .\packaging\installer.iss

Write-Host "Installer created in .\installer-output"
