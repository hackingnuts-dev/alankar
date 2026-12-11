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
  #define Version "0.1.1"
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
; (.alk files open in Alankar Studio: Explorer is told, so their icon changes at once)
ChangesAssociations=yes
UninstallDisplayName=Alankar {#Version}
WizardStyle=modern
; (a welcome page, with the logo's side panel: Inno Setup leaves it out unless asked)
DisableWelcomePage=no
; The Akshara logo (installer/branding, see its README; © 2026 Alankar Sharma, not under the Apache licence): the
; setup's icon, Add/Remove Programs' icon, and the wizard's pictures. Setup picks the size that fits the display's
; scaling (100% to 250%). The side panel uses the BMPs, which come in all 7 sizes; the corner picture uses the
; PNGs, whose background is transparent.
SetupIconFile=branding\alankar.ico
UninstallDisplayIcon={app}\alankar.ico
WizardImageFile=branding\wizard-image-164x314.bmp,branding\wizard-image-192x386.bmp,branding\wizard-image-246x459.bmp,branding\wizard-image-273x556.bmp,branding\wizard-image-328x604.bmp,branding\wizard-image-355x700.bmp,branding\wizard-image-410x797.bmp
WizardSmallImageFile=branding\wizard-small-55x55.png,branding\wizard-small-64x68.png,branding\wizard-small-83x80.png,branding\wizard-small-92x97.png,branding\wizard-small-110x106.png,branding\wizard-small-119x123.png,branding\wizard-small-138x140.png

[Files]
; (not __pycache__: a release folder that has run Alankar holds its compiled modules, which Python makes again)
Source: "{#Release}\*"; DestDir: "{app}\versions\{#Version}"; Excludes: "__pycache__"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#Top}\alankar.cmd"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Top}\current"; DestDir: "{app}"; Flags: ignoreversion
Source: "branding\alankar.ico"; DestDir: "{app}"; Flags: ignoreversion
; (Alankar Studio's copy at the top, which the shortcuts and .alk files open: it starts the Studio of the version
; in use, versions\<current>\, so an upgrade upgrades Studio too)
Source: "{#Release}\alankar-studio.exe"; DestDir: "{app}"; Flags: ignoreversion

[Tasks]
Name: "desktopicon"; Description: "Put Alankar Studio on the desktop"; GroupDescription: "Shortcuts:"; Flags: unchecked

[Icons]
; (one shortcut in the Start menu: Alankar's interactive mode, in a console window, with the logo; removed on
; uninstall)
Name: "{userprograms}\Alankar"; Filename: "{app}\alankar.cmd"; Parameters: "interactive"; WorkingDir: "{userdocs}"; IconFilename: "{app}\alankar.ico"; Comment: "Type one sentence at a time and see what it does"
; Alankar Studio: write a program, press Run, see what it shows. In the Start menu always, on the desktop if asked
Name: "{userprograms}\Alankar Studio"; Filename: "{app}\alankar-studio.exe"; WorkingDir: "{userdocs}"; IconFilename: "{app}\alankar.ico"; Comment: "Write and run Alankar programs"
Name: "{userdesktop}\Alankar Studio"; Filename: "{app}\alankar-studio.exe"; WorkingDir: "{userdocs}"; IconFilename: "{app}\alankar.ico"; Comment: "Write and run Alankar programs"; Tasks: desktopicon

[Registry]
; Double-clicking a .alk file opens it in Alankar Studio: for this person alone (no administrator rights), and taken
; away on uninstall. (uninsdeletevalue on .alk itself: another program's association there is left alone)
Root: HKCU; Subkey: "Software\Classes\.alk"; ValueType: string; ValueName: ""; ValueData: "Alankar.Program"; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\Classes\Alankar.Program"; ValueType: string; ValueName: ""; ValueData: "Alankar program"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\Alankar.Program\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\alankar.ico"
Root: HKCU; Subkey: "Software\Classes\Alankar.Program\shell\open"; ValueType: string; ValueName: ""; ValueData: "Open in Alankar Studio"
Root: HKCU; Subkey: "Software\Classes\Alankar.Program\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\alankar-studio.exe"" ""%1"""
; Studio's own settings (Ask AI on or off, the AI, the model; never a key): taken away on uninstall. (The parent
; first: the uninstaller undoes these from the bottom up, so Studio's key is gone when it asks if Alankar's is empty)
Root: HKCU; Subkey: "Software\Alankar"; Flags: uninsdeletekeyifempty
Root: HKCU; Subkey: "Software\Alankar\Studio"; Flags: uninsdeletekey

[Run]
; (the Finish page's "Launch Alankar Studio" box, ticked; a silent install doesn't start it)
Filename: "{app}\alankar-studio.exe"; Description: "Launch Alankar Studio"; WorkingDir: "{userdocs}"; Flags: nowait postinstall skipifsilent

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
