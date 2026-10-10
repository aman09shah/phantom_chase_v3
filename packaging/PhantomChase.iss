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
; are deliberately left behind: uninstalling the game is not asking to throw away
; someone's high score.
Type: files; Name: "{app}\phantom_chase_display.log"
