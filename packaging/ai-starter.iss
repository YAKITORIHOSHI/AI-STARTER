[Setup]
AppId={{71CB5E19-E50D-4C45-AD66-90B3D80B4220}
AppName=AI Starter
AppVersion={#AppVersion}
AppPublisher=YAKITORIHOSHI
DefaultDirName={localappdata}\Programs\AI Starter
DefaultGroupName=AI Starter
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
MinVersion=10.0
DisableProgramGroupPage=yes
UninstallDisplayIcon={app}\AI-Starter.exe
SetupIconFile=..\assets\ai-starter.ico
WizardStyle=modern
Compression=lzma2/fast
SolidCompression=yes

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"

[Files]
Source: "{#BundleDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
Type: files; Name: "{autoprograms}\AI Starter (BETA).lnk"
Type: files; Name: "{autodesktop}\AI Starter (BETA).lnk"

[Icons]
Name: "{autoprograms}\AI Starter"; Filename: "{app}\AI-Starter.exe"
Name: "{autodesktop}\AI Starter"; Filename: "{app}\AI-Starter.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\AI-Starter.exe"; Description: "Open AI Starter"; Flags: nowait postinstall skipifsilent
Filename: "{app}\AI-Starter.exe"; Flags: nowait skipifnotsilent; Check: RelaunchRequested

[Code]
function RelaunchRequested: Boolean;
begin
  Result := ExpandConstant('{param:relaunch|0}') = '1';
end;
