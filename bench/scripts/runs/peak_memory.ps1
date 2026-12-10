# Peak memory of one 'alankar build', run by the release's Python, with a fresh home (every bridge compiled):
# the largest sum of the working sets of the Python and all its descendants (Zig, clang, lld), every 100 ms.
param([string]$Source, [string]$Exe, [string]$HomeFolder,
      [string]$Release = 'C:\dev\alankar\build\self-contained-windows', [switch]$KeepHome)
$release = $Release
# (-KeepHome: a later build, with the bridges an earlier one compiled)
if ((Test-Path $HomeFolder) -and -not $KeepHome) { Remove-Item -Recurse -Force $HomeFolder }
$env:ALANKAR_HOME = $HomeFolder
$env:ZIG_GLOBAL_CACHE_DIR = "$HomeFolder\zig-global"   # (Zig's own cache, empty too: nothing made before is used)
$env:ZIG_LOCAL_CACHE_DIR = "$HomeFolder\zig-local"
$log = "$Exe.log"
$p = Start-Process "$release\python\python.exe" -ArgumentList '-E','-s','-m','alankar','build',$Source,'-o',$Exe -PassThru -NoNewWindow -RedirectStandardOutput $log -RedirectStandardError "$log.err"
$peak = 0; $peakPython = 0; $started = Get-Date
while (-not $p.HasExited) {
  $all = Get-CimInstance Win32_Process
  $ids = @{ $p.Id = $true }
  do { $grew = $false
       foreach ($q in $all) { if ($ids.ContainsKey([int]$q.ParentProcessId) -and -not $ids.ContainsKey([int]$q.ProcessId)) { $ids[[int]$q.ProcessId] = $true; $grew = $true } } } while ($grew)
  $mine = $all | Where-Object { $ids.ContainsKey([int]$_.ProcessId) }
  $sum = ($mine | Measure-Object -Property WorkingSetSize -Sum).Sum
  if ($sum -gt $peak) { $peak = $sum }
  $py = ($mine | Where-Object { $_.ProcessId -eq $p.Id }).WorkingSetSize
  if ($py -gt $peakPython) { $peakPython = $py }
  Start-Sleep -Milliseconds 100
}
$p.WaitForExit()
"{0}: {1:N0} s; built: {2}; peak of everything {3:N0} MB (Python alone {4:N0} MB)" -f (Split-Path $Source -Leaf), ((Get-Date) - $started).TotalSeconds, (Test-Path $Exe), ($peak / 1MB), ($peakPython / 1MB)
Get-Content $log, "$log.err" | Select-Object -Last 3