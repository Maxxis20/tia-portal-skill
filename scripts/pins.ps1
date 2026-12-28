# pins.ps1 - on the simulated CPU: every BOOL input of a library block written ONCE from outside, turned round. An input that its
# call assigns is back at once; one that a call leaves open keeps the client's value.
#   tia.sh sim ". 'C:\agentwork\tia\run\pins.ps1'; PinTest 'C:\agentwork\tia\run\pins_<example>.txt'" 400
# The list (one tag per line) is made from the sources: scripts/pins_list.py <folder of the sources>. A kept input is proved by three writes, each kept: a live
# signal may turn by itself. Every kept input gets its old value back.
function PinTest([string]$file, [string]$only = ''){
  $sim.UpdateTagList(); $n = 0; $kept = @(); $miss = @(); $t0 = $sim.SystemTime
  foreach($p in @(Get-Content $file | Where-Object { $_ -and $_ -match $only })){
    try { $v0 = [bool]$sim.ReadBool($p) } catch { $miss += $p; continue }
    $n++; $x = -not $v0; $sim.WriteBool($p, $x); SimSleep 0.5
    if([bool]$sim.ReadBool($p) -eq $x){ $all = $true
      foreach($y in $v0, $x, $v0){ $sim.WriteBool($p, $y); SimSleep 0.5; if([bool]$sim.ReadBool($p) -ne $y){ $all = $false } }
      $sim.WriteBool($p, $v0); if($all){ $kept += $p } } }
  "$(if($kept.Count -or $miss.Count -or -not $n){'FAIL'}else{'PASS'}) pins: $n BOOL inputs written once, $($kept.Count) keep the value, $($miss.Count) not found, CPU $($sim.OperatingState), $([int]($sim.SystemTime - $t0).TotalSeconds) CPU s"
  $kept | ForEach-Object { "  kept: $_" }; $miss | Select-Object -First 10 | ForEach-Object { "  not found: $_" } }
'pins loaded'
