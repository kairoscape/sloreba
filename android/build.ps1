# Build Sloreba for Android from source. README.md says what you need.
$ErrorActionPreference = 'Stop'
if (-not $env:JAVA_HOME) { $env:JAVA_HOME = "$env:ProgramFiles\Android\Android Studio\jbr" }
if (-not (Test-Path "$env:JAVA_HOME\bin\java.exe")) { throw 'No Java found. Install Android Studio, or set JAVA_HOME to a JDK 17 or newer.' }
if (-not $env:ANDROID_HOME) { $env:ANDROID_HOME = "$env:LOCALAPPDATA\Android\Sdk" }
if (-not (Test-Path $env:ANDROID_HOME)) { throw 'No Android SDK found. Open Android Studio once, or set ANDROID_HOME.' }
Push-Location $PSScriptRoot
try {
    & .\gradlew.bat assembleRelease --console=plain
    if ($LASTEXITCODE -ne 0) { throw 'The build failed (see above).' }
    Write-Host "Done: $PSScriptRoot\app\build\outputs\apk\release\app-release.apk"
} finally { Pop-Location }
