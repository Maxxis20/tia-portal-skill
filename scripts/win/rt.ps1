# rt.ps1 - the local WinCC Unified runtime, through the command line of SIMATIC Runtime Manager.
#   rt.ps1 state [ALL|RUNNING]   the runtime's projects (name, device, type, ID) and whether the S7 driver runs
#   rt.ps1 stop                  stop every running project
#   rt.ps1 wait [seconds]        until the S7 driver of a started project runs (default 240)
param([string]$cmd = 'state', [string]$arg = '')
$exe = 'C:\Program Files\Siemens\Automation\WinCCUnified\bin\SIMATICRuntimeManager.exe'
if(-not (Test-Path $exe)){ 'WinCC Unified PC runtime is not installed (no SIMATICRuntimeManager.exe)'; exit 1 }
function Mgr([string]$a, [int]$ms = 60000){ $o = "$env:TEMP\rtm-out.txt"; Remove-Item $o -ErrorAction SilentlyContinue
  $p = Start-Process $exe -ArgumentList ('-s -quiet -o "' + $o + '" ' + $a) -PassThru -WindowStyle Hidden
  if(-not $p.WaitForExit($ms)){ $p.Kill(); "no answer from the Runtime Manager to: $a"; return }
  Get-Content $o -ErrorAction SilentlyContinue | ? { $_.Trim() } | % { $_.Trim() -replace '\s+', ' ' } }
switch($cmd){
  'state' { $l = Mgr ('-c projectlist ' + $(if($arg){ $arg } else { 'RUNNING' })); if($l){ $l -join ' | ' } else { 'no project' }
            'S7 driver running: ' + [bool](Get-Process WCCILS7pComDrv -ErrorAction SilentlyContinue) }
  'stop'  { $ids = Mgr '-c projectlist RUNNING' | % { if($_ -match 'Project ID: (\S+)'){ $Matches[1] } }
            if(-not $ids){ 'no runtime project is running' }
            foreach($id in $ids){ (Mgr ('-sim -c stop ' + $id) 120000) -join ' ' } }
  'wait'  { $secs = if($arg){ [int]$arg } else { 240 }; $end = (Get-Date).AddSeconds($secs)
            while((Get-Date) -lt $end -and -not (Get-Process WCCILS7pComDrv -ErrorAction SilentlyContinue)){ Start-Sleep 2 }
            if(Get-Process WCCILS7pComDrv -ErrorAction SilentlyContinue){ Start-Sleep 15; 'runtime is up, S7 driver running; page: https://' + $env:COMPUTERNAME.ToLower() + '/WebRH' }
            else { "the runtime did not come up in $secs s: look at the TIA window, and at C:\ProgramData\Siemens\Automation\Logfiles\WinCC_Unified_PC\WCCILpmon*.Core.csv"; exit 1 } }
  default { "unknown command: $cmd" }
}
