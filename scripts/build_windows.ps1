param(
    [string]$PlatformToolsDir = "",
    [switch]$SkipDownload
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

$VendorDir = Join-Path $RepoRoot "vendor\platform-tools"
if (-not (Test-Path (Join-Path $VendorDir "adb.exe"))) {
    if ($PlatformToolsDir -and (Test-Path (Join-Path $PlatformToolsDir "adb.exe"))) {
        New-Item -ItemType Directory -Force -Path $VendorDir | Out-Null
        foreach ($f in @("adb.exe", "AdbWinApi.dll", "AdbWinUsbApi.dll", "NOTICE.txt", "source.properties")) {
            $src = Join-Path $PlatformToolsDir $f
            if (Test-Path $src) { Copy-Item $src $VendorDir -Force }
        }
        Write-Host "Copied Platform-Tools from $PlatformToolsDir to $VendorDir"
    } elseif (-not $SkipDownload) {
        Write-Host "Fetching official Google Android SDK Platform-Tools..."
        python scripts\fetch_adb.py
    } else {
        throw "adb.exe not found in $VendorDir. Pass -PlatformToolsDir or omit -SkipDownload."
    }
}

$pyi = python -c "import importlib.util; print(bool(importlib.util.find_spec('PyInstaller')))"
if ($pyi.Trim() -ne "True") {
    Write-Host "Installing PyInstaller..."
    python -m pip install pyinstaller
}

Write-Host "Building standalone Windows GUI with bundled ADB..."
python scripts\generate_icons.py
python -m PyInstaller `
    --noconfirm `
    --clean `
    --windowed `
    --noconsole `
    --icon "src\adb_tidy\assets\icon.ico" `
    --name "ADB-Tidy" `
    --paths "src" `
    --add-binary "$VendorDir\adb.exe;vendor/platform-tools" `
    --add-binary "$VendorDir\AdbWinApi.dll;vendor/platform-tools" `
    --add-binary "$VendorDir\AdbWinUsbApi.dll;vendor/platform-tools" `
    --add-data "$VendorDir\NOTICE.txt;vendor/platform-tools" `
    --add-data "src\adb_tidy\data\rules.json;adb_tidy/data" `
    --add-data "src\adb_tidy\assets;adb_tidy/assets" `
    run.pyw

$DistDir = Join-Path $RepoRoot "dist\ADB-Tidy"
$ZipPath = Join-Path $RepoRoot "dist\ADB-Tidy-Windows-x64.zip"
if (Test-Path $ZipPath) { Remove-Item $ZipPath -Force }
Compress-Archive -Path "$DistDir\*" -DestinationPath $ZipPath -CompressionLevel Optimal
$hash = (Get-FileHash $ZipPath -Algorithm SHA256).Hash.ToLower()
"$hash  ADB-Tidy-Windows-x64.zip" | Out-File -FilePath (Join-Path $RepoRoot "dist\SHA256SUMS.txt") -Encoding ascii
Write-Host "Portable release package built: $ZipPath (SHA256: $hash)"
