; Windows installer (Inno Setup 6). For this user only: no admin rights, no change of default apps.
;   iscc /DAppVersion=1.2.3 packaging\sloreba.iss      ->  dist\Sloreba-Setup-1.2.3.exe
#ifndef AppVersion
  #error Pass /DAppVersion=x.y.z
#endif

[Setup]
AppId={{E43331D3-51D0-4A06-9B75-9006477776BA}
AppName=Sloreba
AppVersion={#AppVersion}
AppPublisher=Kairoscape
AppPublisherURL=https://github.com/kairoscape/sloreba
AppSupportURL=https://github.com/kairoscape/sloreba/issues
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\Sloreba
DefaultGroupName=Sloreba
DisableProgramGroupPage=yes
DisableDirPage=auto
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
OutputDir=..\dist
OutputBaseFilename=Sloreba-Setup-{#AppVersion}
SetupIconFile=..\assets\sloreba.ico
UninstallDisplayIcon={app}\Sloreba.exe
UninstallDisplayName=Sloreba
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
; Half way through, the old files are gone already: stopping there would leave an app that can't start.
AllowCancelDuringInstall=no
ChangesAssociations=yes
LicenseFile=..\LICENSE

[Tasks]
Name: "desktop"; Description: "Add a desktop icon"; Flags: unchecked
Name: "folders"; Description: "Add ""Play in Sloreba"" when right-clicking a folder"

[InstallDelete]
; Old library files must not mix with new ones. Only the app's own subfolder.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\Sloreba\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Sloreba"; Filename: "{app}\Sloreba.exe"; AppUserModelID: "Kairoscape.Sloreba"
Name: "{autodesktop}\Sloreba"; Filename: "{app}\Sloreba.exe"; AppUserModelID: "Kairoscape.Sloreba"; Tasks: desktop

[Registry]
Root: HKCU; Subkey: "Software\Classes\Kairoscape.Sloreba.Audio"; ValueType: string; ValueData: "Song (Sloreba)"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\Kairoscape.Sloreba.Audio\DefaultIcon"; ValueType: string; ValueData: """{app}\Sloreba.exe"",0"
Root: HKCU; Subkey: "Software\Classes\Kairoscape.Sloreba.Audio\shell\open\command"; ValueType: string; ValueData: """{app}\Sloreba.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\Applications\Sloreba.exe"; ValueType: string; ValueName: "FriendlyAppName"; ValueData: "Sloreba"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\Applications\Sloreba.exe\shell\open\command"; ValueType: string; ValueData: """{app}\Sloreba.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\Directory\shell\Sloreba"; ValueType: string; ValueData: "Play in Sloreba"; Flags: uninsdeletekey; Tasks: folders
Root: HKCU; Subkey: "Software\Classes\Directory\shell\Sloreba"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\Sloreba.exe"",0"; Tasks: folders
Root: HKCU; Subkey: "Software\Classes\Directory\shell\Sloreba\command"; ValueType: string; ValueData: """{app}\Sloreba.exe"" ""%1"""; Tasks: folders
#define Ext(str E) \
  "Root: HKCU; Subkey: ""Software\Classes\" + E + "\OpenWithProgids""; ValueType: string; ValueName: ""Kairoscape.Sloreba.Audio""; ValueData: """"; Flags: uninsdeletevalue"
#emit Ext(".mp3")
#emit Ext(".flac")
#emit Ext(".wav")
#emit Ext(".ogg")
#emit Ext(".oga")
#emit Ext(".opus")
#emit Ext(".m4a")
#emit Ext(".aac")
#emit Ext(".wma")
#emit Ext(".aiff")
#emit Ext(".aif")

[Code]
// Sloreba often runs on in the tray after its window is closed. Ask it to quit before its files
// are replaced or removed. It says no (exit code 3) while it is saving a song.
function StillBusy(): Boolean;
var
  Code: Integer;
begin
  Result := FileExists(ExpandConstant('{app}\Sloreba.exe'))
    and Exec(ExpandConstant('{app}\Sloreba.exe'), '--quit', '', SW_HIDE, ewWaitUntilTerminated, Code)
    and (Code = 3);
end;

function Reopen(): Boolean;
begin
  Result := ExpandConstant('{param:reopen|0}') = '1';
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  if StillBusy() then
    Result := 'Sloreba is still saving a song, or isn''t answering. Quit it, then try again.';
end;

function InitializeUninstall(): Boolean;
begin
  Result := not StillBusy();
  if not Result then
    SuppressibleMsgBox('Sloreba is still saving a song, or isn''t answering. Quit it, then uninstall again.',
      mbError, MB_OK, IDOK);
end;

[Run]
Filename: "{app}\Sloreba.exe"; Description: "Open Sloreba"; Flags: nowait postinstall skipifsilent
; Updating from inside the app: it was open, so open it again.
Filename: "{app}\Sloreba.exe"; Flags: nowait skipifnotsilent; Check: Reopen
