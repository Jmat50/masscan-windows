#define MyAppName "Masscan Windows GUI"
#define MyAppVersion "0.1.0"
#define MyAppPublisher "OpenAI Codex"
#define MyAppExeName "Masscan Windows GUI.exe"
#define NpcapUrl "https://npcap.com/#download"

[Setup]
AppId={{9F27A4A5-6854-451A-B73D-A144B7B5C1D8}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Programs\{#MyAppName}
DefaultGroupName={#MyAppName}
AllowNoIcons=yes
Compression=lzma
SolidCompression=yes
WizardStyle=modern
OutputDir=..\installer-output
OutputBaseFilename=masscan-windows-gui-setup
PrivilegesRequired=lowest
UninstallDisplayIcon={app}\{#MyAppExeName}
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\dist\Masscan Windows GUI\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

[Code]
function IsNpcapInstalled(): Boolean;
begin
  Result :=
    FileExists(ExpandConstant('{sys}\Npcap\Packet.dll')) or
    FileExists(ExpandConstant('{sys}\Packet.dll')) or
    FileExists(ExpandConstant('{sys}\wpcap.dll')) or
    RegKeyExists(HKLM, 'SYSTEM\CurrentControlSet\Services\npcap');

  if (not Result) and IsWin64 then
    Result := RegKeyExists(HKLM64, 'SYSTEM\CurrentControlSet\Services\npcap');
end;

procedure PromptForNpcapIfMissing();
var
  ResultCode: Integer;
  Response: Integer;
begin
  if WizardSilent or IsNpcapInstalled() then
    exit;

  Response := MsgBox(
    'Npcap is required for real packet scanning.' + #13#10#13#10 +
    'Masscan Windows GUI cannot bundle or silently install the free Npcap edition.' + #13#10 +
    'The application will prompt again on launch until Npcap is installed.' + #13#10#13#10 +
    'Open the official Npcap download page now?',
    mbConfirmation,
    MB_YESNO
  );

  if Response = IDYES then
    ShellExec('open', '{#NpcapUrl}', '', '', SW_SHOWNORMAL, ewNoWait, ResultCode);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
    PromptForNpcapIfMissing();
end;
