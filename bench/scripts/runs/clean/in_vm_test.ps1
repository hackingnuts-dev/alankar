# The clean-machine test of Alankar 0.1, run inside the clean Windows VM as its local user (by run_in_vm.sh).
# Phase 'facts':     the machine (edition, activation, account) and what is there before Alankar.
# Phase 'install':   the real installer, silent, from the read-only share; then PATH, version, doctor, a program, demos.
# Phase 'uninstall': the real uninstaller; then what is left (folder, PATH, uninstall entry, user files).
# (-Expected: the installer's SHA-256 as the host computed it from the release's own file)
# (-Installer: the installer's file name in the share)
param([Parameter(Mandatory)][ValidateSet('facts', 'install', 'uninstall')][string]$Phase, [string]$Expected = '',
      [string]$Installer = 'alankar-0.1.0-windows-x64.exe')
$ErrorActionPreference = 'Continue'
$installer = $Installer
$expected = $Expected.ToLower()
$app = "$env:LOCALAPPDATA\Programs\Alankar"
$uninstallKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\{CF62D214-9F5B-45A4-AA59-FC9DE485D81C}_is1'
$work = "$env:USERPROFILE\alankar-test"

function Show-Section($title) { "`n=== $title ($(Get-Date -Format 'yyyy-MM-dd HH:mm:ss'))" }
function Get-UserPath { (Get-ItemProperty HKCU:\Environment -Name Path -ErrorAction SilentlyContinue).Path }
function Show-Leftovers {
    "user PATH: $(Get-UserPath)"
    "install folder there: $(Test-Path $app)"
    if (Test-Path $app) { Get-ChildItem -Force $app | ForEach-Object { "  $($_.Name)" } }
    "uninstall entry there: $(Test-Path $uninstallKey)"
    "Start menu entries named Alankar: $(@(Get-ChildItem -Recurse "$env:APPDATA\Microsoft\Windows\Start Menu" -Filter '*Alankar*' -ErrorAction SilentlyContinue).Count)"
    $desktop = [Environment]::GetFolderPath('Desktop')
    "desktop shortcut 'Alankar Studio' there: $(Test-Path "$desktop\Alankar Studio.lnk")"
    $alk = (Get-ItemProperty 'HKCU:\Software\Classes\.alk' -ErrorAction SilentlyContinue).'(default)'
    ".alk file type (HKCU): $(if ($alk) { $alk } else { 'none' }); Alankar.Program there: $(Test-Path 'HKCU:\Software\Classes\Alankar.Program')"
    if (Test-Path 'HKCU:\Software\Classes\Alankar.Program\shell\open\command') {
        ".alk opens with: $((Get-ItemProperty 'HKCU:\Software\Classes\Alankar.Program\shell\open\command').'(default)')"
    }
    foreach ($f in "$env:USERPROFILE\.alankar", "$env:LOCALAPPDATA\alankar", "$env:APPDATA\alankar") {
        if (Test-Path $f) {
            $size = (Get-ChildItem -Recurse -Force -File $f -ErrorAction SilentlyContinue | Measure-Object Length -Sum).Sum
            "user folder there: $f ($([math]::Round($size / 1MB, 1)) MB)"
        } else { "user folder not there: $f" }
    }
}
# (a fresh process environment, as a new terminal would see it after the installer changed the user PATH)
function Use-FreshPath {
    $machine = [Environment]::GetEnvironmentVariable('Path', 'Machine')
    $env:Path = "$machine;$([Environment]::GetEnvironmentVariable('Path', 'User'))"
}

if ($Phase -eq 'facts') {
    Show-Section 'The machine'
    $os = Get-CimInstance Win32_OperatingSystem
    "$($os.Caption), build $($os.BuildNumber), installed $($os.InstallDate)"
    "memory $([math]::Round($os.TotalVisibleMemorySize / 1MB, 1)) GB; processors $((Get-CimInstance Win32_ComputerSystem).NumberOfLogicalProcessors)"
    "disk C: $([math]::Round((Get-PSDrive C).Free / 1GB, 1)) GB free of $([math]::Round(((Get-PSDrive C).Used + (Get-PSDrive C).Free) / 1GB, 1)) GB"
    $licence = Get-CimInstance SoftwareLicensingProduct -Filter "ApplicationID='55c92734-d682-4d71-983e-d6ec3f16059f' and PartialProductKey is not null"
    foreach ($l in $licence) { "licence: $($l.Name); status $($l.LicenseStatus) (1 = activated); key channel $($l.ProductKeyChannel)" }
    "user: $(whoami)"
    Get-LocalUser | Where-Object Enabled | ForEach-Object { "enabled account: $($_.Name), source $($_.PrincipalSource)" }
    "Microsoft accounts signed in: $(@(Get-ChildItem 'HKCU:\Software\Microsoft\IdentityCRL\StoredIdentities' -ErrorAction SilentlyContinue).Count)"
    foreach ($tool in 'python', 'py', 'git', 'zig', 'clang', 'cl', 'gcc', 'node', 'alankar') {
        $found = Get-Command $tool -ErrorAction SilentlyContinue | Where-Object { $_.Source -notlike '*WindowsApps*' }
        "on PATH: $tool -> $(if ($found) { $found.Source } else { 'not found' })"
    }
    Show-Section 'Before Alankar'
    Show-Leftovers
}

if ($Phase -eq 'install') {
    Show-Section 'The installer, from the read-only share'
    $share = '\\VBoxSvr\alankar-installer'
    "share lists: $((Get-ChildItem $share).Name -join ', ')"
    try { Set-Content "$share\write-test.txt" 'x' -ErrorAction Stop; "share is WRITABLE (should not be)" } catch { "share refused a write: read-only" }
    New-Item -ItemType Directory -Force $work | Out-Null
    Copy-Item "$share\$installer" $work -Force
    $hash = (Get-FileHash "$work\$installer" -Algorithm SHA256).Hash.ToLower()
    "SHA-256 $hash; matches the release: $($hash -eq $expected)"
    $signature = Get-AuthenticodeSignature "$work\$installer"
    "code signature: $($signature.Status) (unsigned in 0.1, as the known limits say)"
    $started = Get-Date
    $p = Start-Process "$work\$installer" -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', "/LOG=`"$work\install.log`"" -Wait -PassThru
    "installer exit $($p.ExitCode) after $([math]::Round(((Get-Date) - $started).TotalSeconds)) s"
    Get-Content "$work\install.log" -Tail 3

    Show-Section 'Installed'
    Show-Leftovers
    "installed size: $([math]::Round((Get-ChildItem -Recurse -Force -File $app | Measure-Object Length -Sum).Sum / 1MB)) MB"
    "versions: $((Get-ChildItem "$app\versions").Name -join ', '); current: $(Get-Content "$app\current")"
    "uninstall entry: $((Get-ItemProperty $uninstallKey).DisplayName), $((Get-ItemProperty $uninstallKey).DisplayVersion)"
    $icon = (Get-ItemProperty $uninstallKey).DisplayIcon
    "uninstall entry's icon (Add/Remove Programs): $icon; the file is there: $(if ($icon) { Test-Path ($icon -replace ',\d+$', '') } else { $false })"
    foreach ($lnk in Get-ChildItem -Recurse "$env:APPDATA\Microsoft\Windows\Start Menu" -Filter '*Alankar*.lnk' -ErrorAction SilentlyContinue) {
        $s = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk.FullName)
        "Start-menu shortcut: $($lnk.Name) -> $($s.TargetPath) $($s.Arguments); icon $($s.IconLocation); the icon file is there: $(Test-Path ($s.IconLocation -replace ',\d+$', ''))"
    }

    Show-Section 'A new terminal finds alankar on the PATH'
    Use-FreshPath
    "where: $((Get-Command alankar -ErrorAction SilentlyContinue).Source)"
    & cmd /c 'alankar --version'
    "exit $LASTEXITCODE"

    Show-Section 'alankar doctor'
    & cmd /c 'alankar doctor 2>&1'
    "exit $LASTEXITCODE"

    Show-Section 'A program built and run'
    Set-Location $work
    Set-Content -Encoding utf8 hello.alk @('show "Hello from a clean Windows"', 'set total to 0', 'for each number from 1 to 10:', '    set total to total plus number', 'show "1 to 10 add up to " joined with total')
    $started = Get-Date
    & cmd /c 'alankar build hello.alk -o hello.exe 2>&1'
    "build exit $LASTEXITCODE after $([math]::Round(((Get-Date) - $started).TotalSeconds)) s"
    & .\hello.exe
    "program exit $LASTEXITCODE"
    & cmd /c 'alankar run hello.alk 2>&1'
    "run exit $LASTEXITCODE"

    Show-Section 'alankar demos'
    & cmd /c "alankar demos --out `"$work\demos`" 2>&1"
    "demos exit $LASTEXITCODE"
}

if ($Phase -eq 'uninstall') {
    Show-Section 'The uninstaller'
    $uninstaller = (Get-ItemProperty $uninstallKey).UninstallString -replace '"', ''
    "uninstaller: $uninstaller"
    $p = Start-Process $uninstaller -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART' -Wait -PassThru
    "uninstaller exit $($p.ExitCode)"
    Start-Sleep -Seconds 10   # (Inno's uninstaller finishes in a copy of itself, which deletes the original)
    Show-Section 'After uninstalling'
    Show-Leftovers
    Use-FreshPath
    "a new terminal finds alankar: $([bool](Get-Command alankar -ErrorAction SilentlyContinue))"
}
