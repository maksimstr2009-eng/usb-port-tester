$ErrorActionPreference = "Stop"

$rootDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$distDir = Join-Path $rootDir "dist"
$apkPath = Join-Path $distDir "usb-tester.apk"
$stageDir = Join-Path $rootDir "build_exe_stage"
$toolsStage = Join-Path $stageDir "tools"

if (-not (Test-Path $apkPath)) {
    throw "APK not found at $apkPath. Run android\build_apk.ps1 first."
}

$sdk = $env:ANDROID_HOME
if (-not $sdk -or -not (Test-Path $sdk)) {
    $sdk = "$env:LOCALAPPDATA\Android\Sdk"
}
$platformTools = Join-Path $sdk "platform-tools"
$adbFiles = @("adb.exe", "AdbWinApi.dll", "AdbWinUsbApi.dll")
foreach ($f in $adbFiles) {
    $src = Join-Path $platformTools $f
    if (-not (Test-Path $src)) {
        throw "Required ADB file missing: $src"
    }
}

Write-Host "[1/4] Checking PyInstaller & qrcode..."
& python -c "import PyInstaller, qrcode" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Installing PyInstaller & qrcode..."
    & python -m pip install pyinstaller qrcode
    if ($LASTEXITCODE -ne 0) { throw "Failed to install dependencies." }
}

Write-Host "[2/4] Staging ADB binaries and APK..."
if (Test-Path $stageDir) { Remove-Item $stageDir -Recurse -Force }
New-Item -ItemType Directory -Force -Path $toolsStage | Out-Null
foreach ($f in $adbFiles) {
    Copy-Item (Join-Path $platformTools $f) (Join-Path $toolsStage $f) -Force
}

Write-Host "[3/4] Running PyInstaller (onefile, windowed)..."
& python -m PyInstaller `
    --noconfirm `
    --clean `
    --onefile `
    --windowed `
    --name "USBPortTester" `
    --paths (Join-Path $rootDir "pc") `
    --hidden-import "qrcode" `
    --hidden-import "qrcode.constants" `
    --hidden-import "sqlite3" `
    --distpath $distDir `
    --workpath (Join-Path $stageDir "work") `
    --specpath $stageDir `
    --add-data "$toolsStage;tools" `
    --add-data "$apkPath;assets" `
    (Join-Path $rootDir "pc\main.py")

if ($LASTEXITCODE -ne 0) { throw "PyInstaller build failed." }

Write-Host "[4/4] Cleaning staging files..."
Remove-Item $stageDir -Recurse -Force -ErrorAction SilentlyContinue

$exePath = Join-Path $distDir "USBPortTester.exe"
if (-not (Test-Path $exePath)) {
    throw "Expected EXE not found: $exePath"
}
$sizeMb = [Math]::Round((Get-Item $exePath).Length / 1MB, 2)
Write-Host "SUCCESS: $exePath ($sizeMb MB)"
