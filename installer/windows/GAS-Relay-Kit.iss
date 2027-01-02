; Standard Next-Next-Finish Windows Installer for GAS-Relay-Kit (Inno Setup 6)

#define MyAppName "GAS-Relay-Kit"
#define MyAppVersion "1.2.0"
#define MyAppPublisher "GAS-Relay-Kit"
#define MyAppURL "https://github.com/RMNO21/GAS-Relay-Kit"
#define MyAppExeName "GAS-Relay.exe"

[Setup]
AppId={{8C3A9A4E-2A77-4F4A-9B9A-6E1F2E8B5C01}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
DefaultDirName={localappdata}\Programs\{#MyAppName}
DefaultGroupName={#MyAppName}
PrivilegesRequired=lowest
DisableProgramGroupPage=yes
OutputDir=output
OutputBaseFilename=GAS-Relay-Kit-Setup-x64
SetupIconFile=..\..\assets\icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: checkedonce
Name: "startmenuicon"; Description: "Create a &Start Menu shortcut"; GroupDescription: "Additional shortcuts:"; Flags: checkedonce

[Files]
Source: "..\..\dist\GAS-Relay\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: startmenuicon
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Registry]
; Instant login-time cleanup so a reboot/power loss while connected never leaves a dead system proxy
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "GASRelayCleanup"; ValueData: """{app}\{#MyAppExeName}"" --cleanup-proxy"; Flags: uninsdeletevalue

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch {#MyAppName} now"; Flags: nowait postinstall skipifsilent

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  ProxyServer: string;
begin
  if CurUninstallStep = usUninstall then
  begin
    if RegQueryStringValue(HKEY_CURRENT_USER,
      'Software\Microsoft\Windows\CurrentVersion\Internet Settings',
      'ProxyServer', ProxyServer) then
    begin
      if (Pos('127.0.0.1:8085', ProxyServer) > 0) or (Pos('localhost:8085', ProxyServer) > 0) then
      begin
        RegWriteDWordValue(HKEY_CURRENT_USER,
          'Software\Microsoft\Windows\CurrentVersion\Internet Settings',
          'ProxyEnable', 0);
      end;
    end;
  end;
end;
