; Inno Setup script for Phantom Chase.  Built through tools/build_app.py --installer,
; which passes the version in and leaves the setup program in dist/.
;
; What this gives the player that the old "Play Phantom Chase.bat" did not: no
; Python to install, no pip, no console window, a Start menu entry, an optional
; desktop shortcut, and an uninstaller that leaves their save alone.

#ifndef MyAppVersion
  #define MyAppVersion "1.0.0"
#endif
#define MyAppName "Phantom Chase"
#define MyAppExeName "PhantomChase.exe"
#define MyAppPublisher "Aman Shah"

[Setup]
AppId={{8C1F2A64-5E7B-4D3A-9F10-7B2C6E4D8A31}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
; Per-user by default, so the installer needs no administrator prompt; a player
; who runs it as an administrator gets the all-users install instead.
PrivilegesRequiredOverridesAllowed=dialog
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=PhantomChase-{#MyAppVersion}-setup
; Without these the setup program itself has blank Properties, which is one of
; the things that makes a download look like it came from nobody.
VersionInfoVersion={#MyAppVersion}
VersionInfoProductName={#MyAppName}
VersionInfoProductVersion={#MyAppVersion}
VersionInfoCompany={#MyAppPublisher}
VersionInfoDescription={#MyAppName} Setup
VersionInfoCopyright=Copyright (c) {#MyAppPublisher}
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\dist\PhantomChase\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\README.md"; DestDir: "{app}"; DestName: "README.md"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; The save, the run history and the logs live in {localappdata}\PhantomChase and
; are left behind on uninstall: a new install sets them aside instead (below).
Type: files; Name: "{app}\phantom_chase_display.log"

[Code]
// A new install is a fresh start; an update keeps your progress.
//
// "New" means the game is not installed right now: no uninstall entry under its
// AppId.  Anything an earlier install left in {localappdata}\PhantomChase is then
// moved into a dated folder beside it, never deleted: someone's hours, if they want
// them back.  Installing over a copy that is still installed is an update, and the
// save is left exactly where it is.
const
  UninstallKey = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{8C1F2A64-5E7B-4D3A-9F10-7B2C6E4D8A31}_is1';
  DataFolder = 'PhantomChase';   // phantom_chase/paths.py: APP

var
  FreshInstall: Boolean;

function InitializeSetup(): Boolean;
begin
  FreshInstall := not (RegKeyExists(HKCU, UninstallKey) or RegKeyExists(HKLM, UninstallKey));
  Result := True;
end;

procedure SetAsideOldProgress();
var
  Data, Backup: String;
  Names, Folders: array of String;
  i: Integer;
begin
  Data := ExpandConstant('{localappdata}\') + DataFolder;
  if not DirExists(Data) then
    exit;
  Backup := Data + '\before-install-' + GetDateTimeString('yyyymmdd-hhnnss', #0, #0);
  SetArrayLength(Names, 5);
  Names[0] := 'phantom_chase_save.json';
  Names[1] := 'phantom_chase_save.json.bak';
  Names[2] := 'phantom_chase_runs.jsonl';
  Names[3] := 'phantom_chase_display.log';
  Names[4] := 'phantom_chase_crash.log';       // before 1.5, crashes went to this one file
  for i := 0 to GetArrayLength(Names) - 1 do
    if FileExists(Data + '\' + Names[i]) then
    begin
      ForceDirectories(Backup);
      RenameFile(Data + '\' + Names[i], Backup + '\' + Names[i]);
    end;
  // A fresh install should not ask about the last install's crash reports
  SetArrayLength(Folders, 1);
  Folders[0] := 'crash_reports';
  for i := 0 to GetArrayLength(Folders) - 1 do
    if DirExists(Data + '\' + Folders[i]) then
    begin
      ForceDirectories(Backup);
      RenameFile(Data + '\' + Folders[i], Backup + '\' + Folders[i]);
    end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if (CurStep = ssInstall) and FreshInstall then
    SetAsideOldProgress();
end;
