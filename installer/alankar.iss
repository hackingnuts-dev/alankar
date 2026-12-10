; Alankar's installer for Windows (docs/plan-self-contained.md, part 4), made by Inno Setup 7 from the folder
; 'python -m alankar.tools.release windows' builds:
;     python -m alankar.tools.release installer RELEASE OUT
; which runs: ISCC /DRelease=RELEASE /DTop=TOP /DVersion=X.Y.Z /O OUT installer\alankar.iss
;
; It installs for the person alone, with no administrator rights, into %LOCALAPPDATA%\Programs\Alankar; puts
; 'alankar' on their own PATH; and uninstalls cleanly from Settings.
;
; Each version goes in a folder of its own, versions\X.Y.Z, and the launcher on the PATH (alankar.cmd, from TOP)
; runs the one named in 'current' (alankar/tools/upgrade.py): 'alankar upgrade' adds a version there and changes
; 'current'; a newer installer does the same.

#ifndef Release
  #error Give the release's folder: /DRelease=...
#endif
#ifndef Top
  #error Give the folder with the launcher and 'current' (release.installed_layout): /DTop=...
#endif
#ifndef Version
  #define Version "0.1.0"
#endif

[Setup]
; (never change AppId: it is how Windows knows a newer installer is the same program)
AppId={{CF62D214-9F5B-45A4-AA59-FC9DE485D81C}
AppName=Alankar
AppVersion={#Version}
AppVerName=Alankar {#Version}
AppPublisher=Alankar Sharma
AppPublisherURL=https://github.com/hackingnuts-dev/alankar
VersionInfoVersion={#Version}
VersionInfoDescription=Alankar installer
VersionInfoProductName=Alankar
VersionInfoCopyright=Copyright 2026 Alankar Sharma (Apache-2.0)
DefaultDirName={localappdata}\Programs\Alankar
DisableDirPage=auto
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
LicenseFile={#Release}\LICENSE
OutputBaseFilename=alankar-{#Version}-windows-x64
; (strong compression: one solid LZMA2 block over everything, at its highest setting)
Compression=lzma2/ultra64
SolidCompression=yes
LZMAUseSeparateProcess=yes
ChangesEnvironment=yes
UninstallDisplayName=Alankar {#Version}
WizardStyle=modern

[Files]
; (not __pycache__: a release folder that has run Alankar holds its compiled modules, which Python makes again)
Source: "{#Release}\*"; DestDir: "{app}\versions\{#Version}"; Excludes: "__pycache__"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#Top}\alankar.cmd"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Top}\current"; DestDir: "{app}"; Flags: ignoreversion

[UninstallDelete]
; (what Alankar's Python writes while it runs, its compiled modules, and what 'alankar upgrade' added: other versions,
; and the files naming the ones in use)
Type: filesandordirs; Name: "{app}\versions"
Type: files; Name: "{app}\current"
Type: files; Name: "{app}\previous"

[Code]
const
  EnvironmentKey = 'Environment';

function PathHas(Folder: string): Boolean;
var
  Path: string;
begin
  if not RegQueryStringValue(HKEY_CURRENT_USER, EnvironmentKey, 'Path', Path) then
  begin
    Result := False;
    exit;
  end;
  Result := Pos(';' + Uppercase(Folder) + ';', ';' + Uppercase(Path) + ';') > 0;
end;

procedure AddToPath(Folder: string);
var
  Path: string;
begin
  if PathHas(Folder) then
    exit;
  if not RegQueryStringValue(HKEY_CURRENT_USER, EnvironmentKey, 'Path', Path) then
    Path := '';
  if (Path <> '') and (Copy(Path, Length(Path), 1) <> ';') then
    Path := Path + ';';
  RegWriteExpandStringValue(HKEY_CURRENT_USER, EnvironmentKey, 'Path', Path + Folder);
end;

procedure RemoveFromPath(Folder: string);
var
  Path: string;
  At: Integer;
begin
  if not RegQueryStringValue(HKEY_CURRENT_USER, EnvironmentKey, 'Path', Path) then
    exit;
  Path := ';' + Path + ';';
  At := Pos(';' + Uppercase(Folder) + ';', Uppercase(Path));
  if At = 0 then
    exit;
  Delete(Path, At, Length(Folder) + 1);
  Path := Copy(Path, 2, Length(Path) - 2);
  RegWriteExpandStringValue(HKEY_CURRENT_USER, EnvironmentKey, 'Path', Path);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
    AddToPath(ExpandConstant('{app}'));
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
    RemoveFromPath(ExpandConstant('{app}'));
end;
