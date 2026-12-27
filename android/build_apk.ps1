$ErrorActionPreference = "Stop"

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$rootDir = Split-Path -Parent $scriptDir
$distDir = Join-Path $rootDir "dist"
$buildDir = Join-Path $scriptDir "build"
$keystoreDir = Join-Path $scriptDir "keystore"
$keystorePath = Join-Path $keystoreDir "usbtester.jks"
$zxingJar = Join-Path $scriptDir "libs\zxing-core-3.5.3.jar"

if (Test-Path "C:\Program Files\Java\jdk-26.0.1\bin\javac.exe") {
    $env:JAVA_HOME = "C:\Program Files\Java\jdk-26.0.1"
    $env:PATH = "$env:JAVA_HOME\bin;$env:PATH"
}
if (-not $env:JAVA_HOME -or -not (Test-Path "$env:JAVA_HOME\bin\javac.exe")) {
    throw "JDK not found. Please install JDK or set JAVA_HOME."
}

$sdk = $env:ANDROID_HOME
if (-not $sdk -or -not (Test-Path $sdk)) {
    $sdk = "$env:LOCALAPPDATA\Android\Sdk"
}
$buildTools = Join-Path $sdk "build-tools\36.0.0"
$androidJar = Join-Path $sdk "platforms\android-34\android.jar"

$aapt2 = Join-Path $buildTools "aapt2.exe"
$d8 = Join-Path $buildTools "d8.bat"
$zipalign = Join-Path $buildTools "zipalign.exe"
$apksigner = Join-Path $buildTools "apksigner.bat"
$javac = Join-Path $env:JAVA_HOME "bin\javac.exe"
$keytool = Join-Path $env:JAVA_HOME "bin\keytool.exe"

foreach ($tool in @($aapt2, $d8, $zipalign, $apksigner, $androidJar, $javac, $keytool, $zxingJar)) {
    if (-not (Test-Path $tool)) {
        throw "Required tool/lib missing: $tool"
    }
}

Write-Host "[1/7] Generating launcher PNG icons..."
& python (Join-Path $scriptDir "generate_icons.py")
if ($LASTEXITCODE -ne 0) { throw "Icon generation failed." }

if (Test-Path $buildDir) { Remove-Item $buildDir -Recurse -Force }
New-Item -ItemType Directory -Force -Path $buildDir, "$buildDir\gen", "$buildDir\obj", "$buildDir\dex", "$distDir", "$keystoreDir" | Out-Null

Write-Host "[2/7] Compiling Android resources (aapt2 compile)..."
$resZip = Join-Path $buildDir "compiled_res.zip"
& $aapt2 compile --dir (Join-Path $scriptDir "res") -o $resZip
if ($LASTEXITCODE -ne 0) { throw "aapt2 compile failed." }

Write-Host "[3/7] Linking resources and manifest (aapt2 link)..."
$unalignedApk = Join-Path $buildDir "unaligned.apk"
& $aapt2 link `
    -I $androidJar `
    --manifest (Join-Path $scriptDir "AndroidManifest.xml") `
    --java "$buildDir\gen" `
    -o $unalignedApk `
    $resZip
if ($LASTEXITCODE -ne 0) { throw "aapt2 link failed." }

Write-Host "[4/7] Compiling Java sources + ZXing QR library (javac)..."
$javaFiles = @()
$javaFiles += Get-ChildItem (Join-Path $scriptDir "src") -Recurse -Filter "*.java" | ForEach-Object { $_.FullName }
$javaFiles += Get-ChildItem "$buildDir\gen" -Recurse -Filter "*.java" | ForEach-Object { $_.FullName }
$sourcesTxt = Join-Path $buildDir "sources.txt"
$javaFiles | Set-Content -Path $sourcesTxt -Encoding ASCII

& $javac -source 8 -target 8 -Xlint:-options -encoding UTF-8 `
    -classpath "$androidJar;$zxingJar" `
    -d "$buildDir\obj" `
    "@$sourcesTxt"
if ($LASTEXITCODE -ne 0) { throw "javac compilation failed." }

Write-Host "[5/7] Converting bytecode + ZXing to DEX (d8)..."
$classFiles = Get-ChildItem "$buildDir\obj" -Recurse -Filter "*.class" | ForEach-Object { $_.FullName }
& $d8 --min-api 24 --lib $androidJar --output "$buildDir\dex" $classFiles $zxingJar
if ($LASTEXITCODE -ne 0) { throw "d8 failed." }

$dexFile = Join-Path "$buildDir\dex" "classes.dex"
if (-not (Test-Path $dexFile)) { throw "classes.dex not produced." }

Write-Host "[6/7] Injecting classes.dex & running zipalign..."
& python -c "import zipfile; z=zipfile.ZipFile(r'$unalignedApk', 'a'); z.write(r'$dexFile', 'classes.dex', compress_type=zipfile.ZIP_DEFLATED); z.close()"
if ($LASTEXITCODE -ne 0) { throw "Failed to add classes.dex to APK." }

$alignedApk = Join-Path $buildDir "aligned.apk"
& $zipalign -p -f 4 $unalignedApk $alignedApk
if ($LASTEXITCODE -ne 0) { throw "zipalign failed." }

if (-not (Test-Path $keystorePath)) {
    Write-Host "Creating signing keystore ($keystorePath)..."
    & $keytool -genkeypair -v `
        -keystore $keystorePath `
        -alias usbtester `
        -keyalg RSA -keysize 2048 -validity 10000 `
        -storepass usbtester -keypass usbtester `
        -dname "CN=USB Port Tester,O=UsbTester,C=UA"
    if ($LASTEXITCODE -ne 0) { throw "keytool failed." }
}

Write-Host "[7/7] Signing and verifying APK (apksigner)..."
$finalApk = Join-Path $distDir "usb-tester.apk"
& $apksigner sign `
    --ks $keystorePath `
    --ks-key-alias usbtester `
    --ks-pass pass:usbtester `
    --key-pass pass:usbtester `
    --v1-signing-enabled true `
    --v2-signing-enabled true `
    --v3-signing-enabled true `
    --out $finalApk `
    $alignedApk
if ($LASTEXITCODE -ne 0) { throw "apksigner sign failed." }

& $apksigner verify --verbose $finalApk
if ($LASTEXITCODE -ne 0) { throw "apksigner verify failed." }

$sizeKb = [Math]::Round((Get-Item $finalApk).Length / 1KB, 1)
Write-Host "SUCCESS: $finalApk ($sizeKb KB)"
