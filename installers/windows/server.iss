; Setup.exe for the dashboard server (spe-server.exe). Built by installers\windows\build-windows.cmd.
; Installs to Program Files, keeps settings in C:\ProgramData\SPE Dashboard (config.json, logs\),
; and runs the server at boot as the "SPE Dashboard" scheduled task (replacing an older one).
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#define Root "..\.."
#ifndef Bin
  #define Bin Root
#endif

[Setup]
AppId=SPEDashboardServer
AppName=SPE Dashboard Server
AppVersion={#AppVersion}
AppPublisher=SPE Dashboard
DefaultDirName={autopf}\SPE Dashboard Server
DefaultGroupName=SPE Dashboard
DisableProgramGroupPage=yes
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#Root}\dist
OutputBaseFilename=spe-server-setup-{#AppVersion}
SetupIconFile={#Root}\public\icon.ico
UninstallDisplayIcon={app}\spe-server.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Dirs]
; Settings stay editable without admin rights.
Name: "{commonappdata}\SPE Dashboard"; Permissions: users-modify

[Files]
Source: "{#Bin}\spe-server.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "service.ps1"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\SPE Dashboard (web page)"; Filename: "http://localhost:{code:HttpPort}/"
Name: "{group}\Server settings (config.json)"; Filename: "{commonappdata}\SPE Dashboard\config.json"
Name: "{group}\Server log"; Filename: "{commonappdata}\SPE Dashboard\logs\server.log"

[Run]
; A complete settings file: the defaults, anything already set, and the choices made here.
Filename: "{app}\spe-server.exe"; Parameters: "--config ""{commonappdata}\SPE Dashboard\config.json"" {code:SaveArgs} --save"; Flags: runhidden; StatusMsg: "Saving the settings..."
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\service.ps1"" -Action install -Exe ""{app}\spe-server.exe"" -Config ""{commonappdata}\SPE Dashboard\config.json"""; Flags: runhidden; StatusMsg: "Starting the server..."
Filename: "http://localhost:{code:HttpPort}/"; Description: "Open the dashboard"; Flags: postinstall shellexec nowait skipifsilent unchecked

[UninstallRun]
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\service.ps1"" -Action remove"; Flags: runhidden; RunOnceId: "RemoveTask"

[Code]
var
  Page: TInputQueryWizardPage;

function ConfigPath: String;
begin
  Result := ExpandConstant('{commonappdata}\SPE Dashboard\config.json');
end;

procedure InitializeWizard;
begin
  Page := CreateInputQueryPage(wpSelectDir, 'Server settings',
    'Which serial port is the amplifier on, and which port should the dashboard use?',
    'You can change these later in ' + ConfigPath + ' (the serial port also from the dashboard).');
  Page.Add('Amplifier serial port (e.g. COM3, or COM1 when sharing through VSPE):', False);
  Page.Add('Dashboard (HTTP) port:', False);
  Page.Values[0] := 'COM3';
  Page.Values[1] := '8080';
end;

function ShouldSkipPage(PageID: Integer): Boolean;
begin
  // Upgrades keep the existing settings.
  Result := (PageID = Page.ID) and FileExists(ConfigPath);
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  P: Integer;
begin
  Result := True;
  if CurPageID = Page.ID then begin
    P := StrToIntDef(Trim(Page.Values[1]), 0);
    if (P < 1) or (P > 65535) then begin
      MsgBox('The dashboard port must be a number from 1 to 65535.', mbError, MB_OK);
      Result := False;
    end else if Trim(Page.Values[0]) = '' then begin
      MsgBox('Enter the amplifier''s serial port, e.g. COM3.', mbError, MB_OK);
      Result := False;
    end;
  end;
end;

function SaveArgs(Param: String): String;
begin
  if FileExists(ConfigPath) then
    Result := ''
  else
    Result := '--serial "' + Trim(Page.Values[0]) + '" --port ' + Trim(Page.Values[1]);
end;

function HttpPort(Param: String): String;
var
  S: AnsiString;
  I, J: Integer;
begin
  Result := Trim(Page.Values[1]);
  // On an upgrade the page is skipped: read httpPort from the existing settings.
  if FileExists(ConfigPath) and LoadStringFromFile(ConfigPath, S) then begin
    I := Pos('"httpPort":', String(S));
    if I > 0 then begin
      Result := '';
      J := I + 11;
      while (J <= Length(S)) and ((S[J] = ' ') or ((S[J] >= '0') and (S[J] <= '9'))) do begin
        if S[J] <> ' ' then Result := Result + S[J];
        J := J + 1;
      end;
    end;
  end;
  if Result = '' then Result := '8080';
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code: Integer;
  Ps: String;
begin
  // Stop a running server so its exe can be replaced (also an older Node.js server task).
  Ps := ExpandConstant('{tmp}\service.ps1');
  ExtractTemporaryFile('service.ps1');
  Exec('powershell.exe', '-NoProfile -ExecutionPolicy Bypass -File "' + Ps + '" -Action stop',
    '', SW_HIDE, ewWaitUntilTerminated, Code);
  Result := '';
end;
