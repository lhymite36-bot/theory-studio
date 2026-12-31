[Setup]
AppName=Theory Studio
AppVersion=1.0.1
AppPublisher=Pedro
DefaultDirName={localappdata}\Programs\TheoryStudio
DefaultGroupName=Theory Studio
OutputDir=..\dist
OutputBaseFilename=TheoryStudio-Setup-1.0.1
Compression=lzma2
SolidCompression=yes
PrivilegesRequired=lowest
DisableProgramGroupPage=yes

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Additional icons:"

[Files]
Source: "..\dist\TheoryStudioApp\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Theory Studio"; Filename: "{app}\TheoryStudio.exe"
Name: "{autodesktop}\Theory Studio"; Filename: "{app}\TheoryStudio.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\TheoryStudio.exe"; Description: "Launch Theory Studio"; Flags: nowait postinstall skipifsilent
