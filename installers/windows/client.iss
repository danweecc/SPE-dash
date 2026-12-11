; Setup.exe for the native dashboard app (SPE-Dash.exe). Built by installers\windows\build-windows.cmd.
; Installs for the current user (no admin rights needed), or for everyone when run as admin.
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#define Root "..\.."
#ifndef Bin
  #define Bin Root
#endif

[Setup]
AppId=SPEDashboardApp
AppName=SPE Dashboard
AppVersion={#AppVersion}
AppPublisher=SPE Dashboard
DefaultDirName={autopf}\SPE Dashboard
DefaultGroupName=SPE Dashboard
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#Root}\dist
OutputBaseFilename=spe-dash-setup-{#AppVersion}
SetupIconFile={#Root}\public\icon.ico
UninstallDisplayIcon={app}\icon.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked

[Files]
Source: "{#Bin}\SPE-Dash.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Root}\public\icon.ico"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\SPE Dashboard"; Filename: "{app}\SPE-Dash.exe"; IconFilename: "{app}\icon.ico"
Name: "{autodesktop}\SPE Dashboard"; Filename: "{app}\SPE-Dash.exe"; IconFilename: "{app}\icon.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\SPE-Dash.exe"; Description: "Start SPE Dashboard"; Flags: postinstall nowait skipifsilent
