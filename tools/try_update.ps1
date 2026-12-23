# Updates an installed Sloreba from inside the app, the way a person does: presses the buttons in its window.
# For a clean Windows such as GitHub's (see .github/workflows/update-test.yml): it replaces the installed Sloreba.
#   powershell -File tools\try_update.ps1 -Installer Sloreba-Setup-1.2.3.exe -Expect 1.2.4 [-NoReopen]
param([Parameter(Mandatory)][string]$Installer, [Parameter(Mandatory)][string]$Expect, [switch]$NoReopen)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes, System.Windows.Forms, System.Drawing
$app = "$env:LOCALAPPDATA\Programs\Sloreba"
$auto = [System.Windows.Automation.AutomationElement]

function Save-Screen([string]$name) {
  try {
    $b = [System.Windows.Forms.SystemInformation]::VirtualScreen
    $picture = New-Object System.Drawing.Bitmap $b.Width, $b.Height
    [System.Drawing.Graphics]::FromImage($picture).CopyFromScreen($b.Location, [System.Drawing.Point]::Empty, $b.Size)
    New-Item -ItemType Directory -Force pictures | Out-Null
    $picture.Save("$PWD\pictures\$name.png")
  } catch { "no picture: $_" }
}

function Find-Button([int]$id, [string]$name) {
  $mine = New-Object System.Windows.Automation.PropertyCondition $auto::ProcessIdProperty, $id
  $named = New-Object System.Windows.Automation.PropertyCondition $auto::NameProperty, $name
  foreach ($window in $auto::RootElement.FindAll('Children', $mine)) {
    $found = $window.FindFirst('Descendants', $named)
    if ($found -and -not $found.Current.IsOffscreen) { return $found }
  }
}

function Press-Button([int]$id, [string]$name, [int]$seconds) {
  $until = (Get-Date).AddSeconds($seconds)
  while ((Get-Date) -lt $until) {
    $button = Find-Button $id $name
    if ($button) {
      Save-Screen ($name -replace ' ', '-')
      $button.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
      "pressed '$name'"
      return
    }
    Start-Sleep -Milliseconds 500
  }
  Save-Screen 'failed'
  Get-Content "$env:LOCALAPPDATA\Kairoscape\Sloreba\*.log" -ErrorAction SilentlyContinue
  throw "The button '$name' never came"
}

$p = Start-Process $Installer '/VERYSILENT', '/SUPPRESSMSGBOXES' -PassThru
if (-not $p.WaitForExit(180000)) { throw 'The first installer never finished' }
"installed $((Get-Item "$app\Sloreba.exe").VersionInfo.ProductVersion.Trim())"
$old = Start-Process "$app\Sloreba.exe" -PassThru
if ([version](Get-Item "$app\Sloreba.exe").VersionInfo.ProductVersion.Trim() -lt [version]'0.13.0') {
  Press-Button $old.Id 'Yes' 60                       # it still asked before looking for new versions
}
Press-Button $old.Id 'Update' 60
Press-Button $old.Id 'Restart Sloreba' 300
if (-not $old.WaitForExit(120000)) { Save-Screen 'failed'; throw 'The old copy did not close' }
$until = (Get-Date).AddSeconds(180)
do {
  Start-Sleep 1
  $setup = Get-Process Sloreba-Setup* -ErrorAction SilentlyContinue
} while ($setup -and (Get-Date) -lt $until)
if ($setup) { Save-Screen 'failed'; throw 'The new installer never finished' }
$now = (Get-Item "$app\Sloreba.exe").VersionInfo.ProductVersion.Trim()
if ($now -ne $Expect) { throw "Expected $Expect, found $now" }
"updated to $now"
if (-not $NoReopen) {
  Start-Sleep 10
  $new = Get-Process Sloreba -ErrorAction SilentlyContinue | Select-Object -First 1
  Save-Screen 'after'
  if (-not $new) { throw 'Sloreba did not open again' }
  'it opened again'
}
$p = Start-Process "$app\Sloreba.exe" '--check' -PassThru -Wait
if ($p.ExitCode -ne 0) { throw 'The updated app is broken' }
'the updated app works'
