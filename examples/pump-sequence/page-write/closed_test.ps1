# Simulator host, page of closed_page.ps1 open, time scale 1 for the page's part: every harmful write into the RUNNING chart is refused.
# GcTest: PASS when the page could read all tags, its own answer arrived (so its writes do arrive), no chart value changed, the plant ran on in its step, the stop
# command stops it and the next start runs. With a chart built before 2026-12-27 it must FAIL. Start of the plant and names: writes.ps1 (GwPump, GwAhu) or the caller's own
. 'C:\agentwork\tia\run\gw.ps1'                  # = writes.ps1, copied under this name
$global:GcBad = 'SW_MAN','SW_TAP','OFF_SQ','RT_DATA.MOP.MAN','RT_DATA.MOP.TAP','RT_DATA.MOP.HALT','RT_DATA.MOP.OFF','RT_DATA.MOP.INIT','RT_DATA.MOP.OPS_ZERO','RT_DATA.MOP.TMS_HALT','RT_DATA.MOP.SACT_DISP'
function GcTest([string]$name, [string[]]$dbs){ SimSpeed 20 | Out-Null; GwBoot; & $GwPrep; if(-not (& $GwStart)){ "FAIL $name : no start before the writes, $(& $GwLine)"; return }
  SimSpeed 1 | Out-Null; Start-Sleep 12; $all = @(foreach($d in $dbs){ foreach($m in $GcBad){ "$d.$m" } }); $a = @($all | % { $sim.ReadBool($_) }); $l0 = & $GwLine
  $sim.WriteInt32('Ga.Got', -1); $sim.WriteInt32('Ga.Err', -1); $sim.WriteInt16('Ga.Done', 0); $sim.WriteInt16('Ga.Order', 0); Start-Sleep -Milliseconds 1500; $sim.WriteInt16('Ga.Order', 300)
  $lines = @(); $n = 0; while($n -lt 150){ $l = & $GwLine; if($l -ne $l0 -and $lines -notcontains $l){ $lines += $l }; Start-Sleep -Milliseconds 100; $n++ }
  $done = $sim.ReadInt16('Ga.Done') -eq 300; $got = $sim.ReadInt32('Ga.Got'); $ch = @(for($i = 0; $i -lt $all.Count; $i++){ if($sim.ReadBool($all[$i]) -ne $a[$i]){ $all[$i] } })
  SimSpeed 20 | Out-Null; $stop = & $GwStop; $again = & $GwStart; $ok = $done -and $got -eq $all.Count -and -not $ch.Count -and -not $lines.Count -and $stop -notmatch 'NOT' -and $again
  "$(if($ok){ 'PASS' } else { 'FAIL' }) $name : $($all.Count) writes from the page, answer $(if($done){ 'arrived' } else { 'MISSING' }), $got tags read; changed in the CPU: $(if($ch.Count){ $ch -join ', ' } else { 'none' }); plant: $(if($lines.Count){ $lines -join ' ; ' } else { 'no change in 15 s' }); stop: $stop; next start: $(if($again){ 'runs' } else { 'DOES NOT RUN' })" }
'closed test loaded'
