# Install Slowverb for this Windows user: builds Slowverb.exe, copies it to
# %LOCALAPPDATA%\Programs\Slowverb, adds it to the Start menu, and adds it to "Open with"
# for audio files. No admin rights needed.
#
#   .\install.ps1              build and install (or update)
#   .\install.ps1 -BuildOnly   only build, into build\dist\Slowverb
#   .\install.ps1 -Remove      uninstall (songs you saved are kept)
#
# If Windows refuses to run scripts:  powershell -ExecutionPolicy Bypass -File .\install.ps1
param([switch]$BuildOnly, [switch]$Remove)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

# Run a program and fail only on its exit code. (Windows PowerShell 5.1 turns anything a
# program writes to stderr, such as PyInstaller's normal log, into an error otherwise.)
function Invoke-Tool([string]$Why) {
    $exe, $rest = $args
    $old = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    try { & $exe @rest 2>&1 | ForEach-Object { "$_" } } finally { $ErrorActionPreference = $old }
    if ($LASTEXITCODE -ne 0) { throw "$Why failed (exit code $LASTEXITCODE)." }
}

$App      = Join-Path $env:LOCALAPPDATA 'Programs\Slowverb'
$Exe      = Join-Path $App 'Slowverb.exe'
$Shortcut = Join-Path ([Environment]::GetFolderPath('Programs')) 'Slowverb.lnk'
$Classes  = 'HKCU:\Software\Classes'
$ProgId   = 'Kairoscape.Slowverb.Audio'
$Exts     = '.mp3', '.flac', '.wav', '.ogg', '.oga', '.opus', '.m4a', '.aac', '.wma', '.aiff', '.aif'

function Remove-OpenWith {
    foreach ($ext in $Exts) {
        $key = "$Classes\$ext\OpenWithProgids"
        if (Test-Path $key) { Remove-ItemProperty $key -Name $ProgId -ErrorAction SilentlyContinue }
    }
    foreach ($key in "$Classes\$ProgId", "$Classes\Applications\Slowverb.exe", "$Classes\Directory\shell\Slowverb") {
        if (Test-Path $key) { Remove-Item $key -Recurse -Force }
    }
}

if ($Remove) {
    Get-Process Slowverb -ErrorAction SilentlyContinue | Stop-Process -Force
    Remove-OpenWith
    if (Test-Path $Shortcut) { Remove-Item $Shortcut -Force }
    if (Test-Path $App) { Remove-Item $App -Recurse -Force }
    Write-Host 'Slowverb removed. (Songs you saved in Music\Slowverb are kept.)'
    return
}

# --- 1. Python environment (same as run.ps1), plus PyInstaller to build the .exe ----------
$py = '.venv\Scripts\python.exe'
$marker = '.venv\requirements.installed'
if (-not (Test-Path $py) -or -not (Test-Path $marker) -or
    ((Get-FileHash requirements.txt).Hash -ne (Get-FileHash $marker).Hash)) {
    Write-Host 'Setting up the Python environment (.venv)...'
    if (-not (Test-Path $py)) { Invoke-Tool 'Making the Python environment' python -m venv .venv }
    Invoke-Tool 'Updating pip' $py -m pip install -q --upgrade pip
    Invoke-Tool 'Installing the Python packages' $py -m pip install -q -r requirements.txt
    Copy-Item requirements.txt $marker
}
& $py -c "import importlib.util, sys; sys.exit(0 if importlib.util.find_spec('PyInstaller') else 1)"
if ($LASTEXITCODE -ne 0) {
    Write-Host 'Installing PyInstaller (about 3 MB)...'
    Invoke-Tool 'Installing PyInstaller' $py -m pip install -q pyinstaller
}

# --- 2. Build Slowverb.exe -----------------------------------------------------------------
if (-not (Test-Path 'assets\slowverb.ico')) { Invoke-Tool 'Making the icon' $py tools\make_icon.py }
Write-Host 'Building Slowverb.exe (takes a minute or two)...'
# Full paths: PyInstaller reads relative ones from the spec folder (build\).
Invoke-Tool 'Building Slowverb.exe' $py -m PyInstaller "$PSScriptRoot\slowverb.pyw" --name Slowverb --windowed --noconfirm --log-level WARN `
    --icon "$PSScriptRoot\assets\slowverb.ico" --add-data "$PSScriptRoot\assets;assets" `
    --distpath build\dist --workpath build\work --specpath build
$Built = Resolve-Path 'build\dist\Slowverb'
Write-Host "Built $Built\Slowverb.exe"
if ($BuildOnly) { return }

# --- 3. Install it -------------------------------------------------------------------------
Get-Process Slowverb -ErrorAction SilentlyContinue | Stop-Process -Force
New-Item -ItemType Directory -Force $App | Out-Null
robocopy $Built $App /MIR /NFL /NDL /NJH /NJS /NP | Out-Null
if ($LASTEXITCODE -ge 8) { throw "Copying the app to $App failed." }

$shell = New-Object -ComObject WScript.Shell
$lnk = $shell.CreateShortcut($Shortcut)
$lnk.TargetPath = $Exe
$lnk.WorkingDirectory = $App
$lnk.IconLocation = "$Exe,0"
$lnk.Description = 'Make slowed + reverb, bass boosted and nightcore versions of your songs'
$lnk.Save()

# "Open with" for audio files. Never changes which app opens them by default.
Remove-OpenWith
$cmd = "`"$Exe`" `"%1`""
New-Item "$Classes\$ProgId\shell\open\command" -Force | Out-Null
Set-ItemProperty "$Classes\$ProgId" -Name '(default)' -Value 'Song (Slowverb)'
Set-ItemProperty "$Classes\$ProgId" -Name 'FriendlyAppName' -Value 'Slowverb'
New-Item "$Classes\$ProgId\DefaultIcon" -Force | Out-Null
Set-ItemProperty "$Classes\$ProgId\DefaultIcon" -Name '(default)' -Value "`"$Exe`",0"
Set-ItemProperty "$Classes\$ProgId\shell\open\command" -Name '(default)' -Value $cmd
New-Item "$Classes\Applications\Slowverb.exe\shell\open\command" -Force | Out-Null
Set-ItemProperty "$Classes\Applications\Slowverb.exe" -Name 'FriendlyAppName' -Value 'Slowverb'
Set-ItemProperty "$Classes\Applications\Slowverb.exe\shell\open\command" -Name '(default)' -Value $cmd
New-Item "$Classes\Applications\Slowverb.exe\SupportedTypes" -Force | Out-Null
foreach ($ext in $Exts) {
    New-Item "$Classes\$ext\OpenWithProgids" -Force | Out-Null
    New-ItemProperty "$Classes\$ext\OpenWithProgids" -Name $ProgId -Value '' -PropertyType String -Force | Out-Null
    New-ItemProperty "$Classes\Applications\Slowverb.exe\SupportedTypes" -Name $ext -Value '' -PropertyType String -Force | Out-Null
}
# Right-click a folder > "Play in Slowverb".
New-Item "$Classes\Directory\shell\Slowverb\command" -Force | Out-Null
Set-ItemProperty "$Classes\Directory\shell\Slowverb" -Name '(default)' -Value 'Play in Slowverb'
Set-ItemProperty "$Classes\Directory\shell\Slowverb" -Name 'Icon' -Value "`"$Exe`",0"
Set-ItemProperty "$Classes\Directory\shell\Slowverb\command" -Name '(default)' -Value $cmd
# Tell Explorer the file associations changed.
Add-Type -Namespace Win32 -Name Shell -MemberDefinition '[DllImport("shell32.dll")] public static extern void SHChangeNotify(int e, int f, System.IntPtr a, System.IntPtr b);'
[Win32.Shell]::SHChangeNotify(0x08000000, 0, [IntPtr]::Zero, [IntPtr]::Zero)

Write-Host "Done. Open Slowverb from the Start menu, right-click a song > Open with > Slowverb,"
Write-Host "or right-click a folder > Play in Slowverb (Windows 11: Show more options first)."
