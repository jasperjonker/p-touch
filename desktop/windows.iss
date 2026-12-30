[Setup]
AppId=ptouch-labels
AppName=P-touch Labels
AppVersion=0.2.0-dev
SetupIconFile=..\build\ptouch.ico
VersionInfoVersion=0.2.0.0
DefaultDirName={localappdata}\Programs\P-touch Labels
DefaultGroupName=P-touch Labels
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
Compression=lzma2/fast
SolidCompression=yes
OutputDir=..\dist
OutputBaseFilename=ptouch-labels-windows-x64
UninstallDisplayIcon={app}\P-touch Labels.exe
CloseApplications=yes
[Files]
Source: "..\dist\ptouch-labels\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
[Icons]
Name: "{group}\P-touch Labels"; Filename: "{app}\P-touch Labels.exe"
[Run]
Filename: "{app}\P-touch Labels.exe"; Description: "Open P-touch Labels"; Flags: nowait postinstall skipifsilent
