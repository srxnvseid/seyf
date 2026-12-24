; Inno Setup recipe. Installs for the signed-in user only, so Windows never asks for an administrator.
[Setup]
AppId={{6F0B1C0E-3E0C-4C0B-9B2B-5E7F5E1F0A11}
AppName=Seyf
AppVersion={#Version}
AppVerName=Seyf {#Version}
AppPublisher=Said Sarukhanov
AppPublisherURL=https://github.com/srxnvseid/seyf
VersionInfoVersion={#Version}
DefaultDirName={autopf}\Seyf
DisableProgramGroupPage=yes
DisableDirPage=auto
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
OutputDir=..\dist
OutputBaseFilename=Seyf-Setup-{#Version}
SetupIconFile=..\build\seyf.ico
UninstallDisplayIcon={app}\Seyf.exe
LicenseFile=..\LICENSE
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes
; closing the window only hides Seyf, so it has to be ended before its files can be replaced
CloseApplications=force
RestartApplications=no

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "ru"; MessagesFile: "compiler:Languages\Russian.isl"

[Tasks]
; ticked by default. It was "desktopicon", unticked, and Windows would remember that for people who already have the app
Name: "desktop"; Description: "{cm:CreateDesktopIcon}"

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\Seyf\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Seyf"; Filename: "{app}\Seyf.exe"; AppUserModelID: "srxnvseid.Seyf"
Name: "{autodesktop}\Seyf"; Filename: "{app}\Seyf.exe"; Tasks: desktop; AppUserModelID: "srxnvseid.Seyf"

[Run]
Filename: "{app}\Seyf.exe"; Description: "{cm:LaunchProgram,Seyf}"; Flags: nowait postinstall skipifsilent
; Seyf updates itself with /SILENT /RELAUNCH=1
Filename: "{app}\Seyf.exe"; Flags: nowait; Check: Relaunch

[UninstallRun]
; Backups, settings and keys stay. Only the schedule goes, because there is nothing left to run.
Filename: "{sys}\schtasks.exe"; Parameters: "/Delete /F /TN ""Seyf Backup"""; Flags: runhidden; RunOnceId: "Schedule"

[Code]
function Relaunch: Boolean;
begin
  Result := WizardSilent and (ExpandConstant('{param:RELAUNCH|0}') = '1');
end;
