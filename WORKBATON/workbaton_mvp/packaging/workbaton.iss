; Compile on Windows with Inno Setup after build_windows.ps1 completes.
[Setup]
AppId=BRIDGE_AI.WorkBaton
AppName=해빈살려
AppVersion=0.4.0.1
DefaultDirName={localappdata}\Programs\BRIDGE_AI\WorkBaton
DefaultGroupName=해빈살려
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist\installer
OutputBaseFilename=BRIDGE_AI_v0.4.0-r1_Setup_x64
Compression=lzma2
SolidCompression=yes
CloseApplications=yes

[Files]
Source: "..\releases\BRIDGE_AI_v0.4.0-r1_Windows_x64\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\해빈살려"; Filename: "{app}\WorkBaton.exe"
Name: "{autodesktop}\해빈살려"; Filename: "{app}\WorkBaton.exe"

; User data lives separately in LOCALAPPDATA\BRIDGE_AI\WorkBaton.
; Do not delete that directory on upgrade or uninstall.
