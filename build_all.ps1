$ErrorActionPreference = "Stop"

$rootDir = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "=== [1/3] Building Android APK ==="
powershell -ExecutionPolicy Bypass -File (Join-Path $rootDir "android\build_apk.ps1")
if ($LASTEXITCODE -ne 0) { throw "APK build failed." }

Write-Host "=== [2/3] Running Python unit tests ==="
& python -m unittest discover -s (Join-Path $rootDir "pc\tests") -v
if ($LASTEXITCODE -ne 0) { throw "Unit tests failed." }

Write-Host "=== [3/3] Building standalone EXE ==="
powershell -ExecutionPolicy Bypass -File (Join-Path $rootDir "build_exe.ps1")
if ($LASTEXITCODE -ne 0) { throw "EXE build failed." }

Write-Host ""
Write-Host "=== Build Complete ==="
Get-ChildItem (Join-Path $rootDir "dist") | Select-Object Name, @{Name='SizeMB';Expression={[Math]::Round($_.Length / 1MB, 2)}} | Format-Table -AutoSize
