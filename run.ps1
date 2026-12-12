# Run Slowverb straight from this folder (for development) on Windows.
# To build Slowverb.exe and add it to the Start menu, use .\install.ps1 instead.
#
#   .\run.ps1 [song]
# Not 'Stop': Windows PowerShell 5.1 would treat pip's stderr notes as errors. Exit codes are checked.
$ErrorActionPreference = 'Continue'
Set-Location $PSScriptRoot

$py = '.venv\Scripts\python.exe'
$marker = '.venv\requirements.installed'
$stale = -not (Test-Path $py) -or -not (Test-Path $marker) -or
    ((Get-FileHash requirements.txt).Hash -ne (Get-FileHash $marker).Hash)
if ($stale) {
    Write-Host 'Setting up the Python environment (.venv)... (about 100 MB to download the first time)'
    if (-not (Test-Path $py)) { python -m venv .venv }
    if (-not (Test-Path $py)) { throw 'Making the Python environment failed. Is Python 3.11+ installed?' }
    & $py -m pip install -q --upgrade pip
    & $py -m pip install -q -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw 'Installing the Python packages failed.' }
    Copy-Item requirements.txt $marker
}

& $py -m src.main @args
