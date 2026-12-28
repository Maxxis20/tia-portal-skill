# every member of a GRAPH instance data block that TIA leaves writable for clients: ONE write through the simulator's interface into the running chain
# Each case begins with a CPU start. Lines: what was written; 60 s after; the stop; the next start
$sim.UpdateTagList()
$global:GwIn = 'OFF_SQ','INIT_SQ','ACK_EF','S_PREV','S_NEXT','SW_AUTO','SW_TAP','SW_TOP','SW_MAN','S_ON','S_OFF','T_PUSH','S_NO','S_MORE','S_ACTIVE','ERR_FLT','AUTO_ON','TAP_ON','TOP_ON','MAN_ON','S_SEL','RT_DATA.S_DISPLAY','RT_DATA.THRESHOLD_SUP','RT_DATA.THRESHOLD_WARN' +
  ('AUTO','MAN','TAP','TOP','LOCK','SUP','OFF','INIT','HALT','TMS_HALT','OPS_ZERO','SACT_DISP','SEF_DISP','SALL_DISP','S_PREV','S_NEXT','S_ON','S_OFF','T_PUSH','ACK','IL_PERM','T_PERM','ILP_MAN','LMODE','RESET_CRIT' | % { "RT_DATA.MOP.$_" })
function GwType($p){ "$(($sim.TagInfos | ? { $_.Name -eq $p } | select -First 1).PrimitiveDataType)" }
function GwBoot { $sim.Stop(); $n = 0; while("$($sim.OperatingState)" -ne 'Stop' -and $n -lt 100){ Start-Sleep -Milliseconds 100; $n++ }; $sim.Run(); $n = 0; while("$($sim.OperatingState)" -ne 'Run' -and $n -lt 100){ Start-Sleep -Milliseconds 100; $n++ } }
function GwWrite($p, [bool]$flip){ $t = GwType $p; if($t -eq 'Bool'){ $v = -not $sim.ReadBool($p); $sim.WriteBool($p, $v); "$v" } elseif($t -eq 'Int16'){ $v = $(if($sim.ReadInt16($p) -eq 1){ 2 } else { 1 }); $sim.WriteInt16($p, [int16]$v); "$v" } elseif($t -eq 'UInt8'){ $sim.WriteUInt8($p, [byte]100); '100' } else { "? $t" } }
function GwRead($p){ $t = GwType $p; if($t -eq 'Bool'){ $sim.ReadBool($p) } elseif($t -eq 'Int16'){ $sim.ReadInt16($p) } else { $sim.ReadUInt8($p) } }
function GwRun($names){ foreach($m in $names){ $p = "$GwDb.$m"; if(-not (GwType $p)){ "$m not there"; continue }; GwBoot; & $GwPrep; $a = & $GwStart; if(-not $a){ "$m : NO START BEFORE THE WRITE $(& $GwLine)"; continue }
    $l0 = & $GwLine; $v = GwWrite $p; $seen = @(); $t0 = $sim.SystemTime; $old = $l0
    while(($sim.SystemTime - $t0).TotalSeconds -lt $GwWatch){ if("$($sim.OperatingState)" -ne 'Run'){ $seen += 'CPU STOP'; break }; $l = & $GwLine; if($l -ne $old){ $seen += ("+{0:N1}s {1}" -f ($sim.SystemTime - $t0).TotalSeconds, $l); $old = $l } }
    $kept = GwRead $p; $trip = $(if($GwTrip){ & $GwTrip } else { '' }); if($trip){ GwBoot; & $GwPrep; [void](& $GwStart); [void](GwWrite $p); SimSleep 5 }; $stop = & $GwStop; $again = & $GwStart
    "$m := $v | $(if($seen.Count){ ($seen | select -First 5) -join ' ; ' } else { 'no change' }) | kept $kept$(if($trip){ " | trip: $trip" }) | stop: $stop | next start: $(if($again){ 'runs' } else { 'DOES NOT RUN, ' + (& $GwLine) })" } }
# ---- pump sequence
$global:GwPumpLine = { 'step {0} cmd {1} running {2} alarm {3}' -f $sim.ReadInt16('Pump.SQ_STEP'), $sim.ReadBool('Pump.RUN_CMD'), $sim.ReadBool('Pump.DRV_RUNNING'), $sim.ReadBool('Pump.SQ_ALARM') }
function GwPump { $global:GwTrip = $null; $global:GwDb = 'Seq_Pump_DB'; $global:GwWatch = 60; $global:GwPrep = { }; $global:GwLine = $GwPumpLine
  $global:GwStart = { $sim.WriteInt16('Pump.CMD', 6); SimSleep 1; $sim.WriteInt16('Pump.CMD', 1); (SimWait { $sim.ReadInt16('Pump.SQ_STEP') -ge 4 -and $sim.ReadBool('Pump.DRV_RUNNING') -or $sim.ReadInt16('Pump.SQ_STEP') -eq 3 -and $sim.ReadFloat('Pump.RPM') -gt 640 } 40 3) -ge 0 }
  $global:GwStop = { $sim.WriteInt16('Pump.CMD', 2); $s = SimWait { -not $sim.ReadBool('Pump.DRV_RUNNING') -and $sim.ReadFloat('Pump.RPM') -lt 5 } 60 0; if($s -ge 0){ "stands after $([int]$s) s" } else { "DOES NOT STOP in 60 s, " + (& $GwLine) } } }
# ---- AHU01
$global:GwAhuLine = { 'step {0} SF {1} EF {2} dampers {3}/{4} alarm {5} trip {6}' -f $sim.ReadInt16('AHU.SQ_STEP'), $sim.ReadBool('AHU.SF_CMD'), $sim.ReadBool('AHU.EF_CMD'), $sim.ReadBool('AHU.FZ1_CMD'), $sim.ReadBool('AHU.FZ2_CMD'), $sim.ReadBool('AHU.SQ_ALARM'), $sim.ReadBool('AHU.TRIP') }
function GwAhu { $global:GwTrip = { $sim.WriteBool('AHU.INJ_ESTOP', $true); $s = SimWait { -not $sim.ReadBool('AHU.SF_CMD') -and -not $sim.ReadBool('AHU.EF_CMD') } 30 0; $d = SimWait { $sim.ReadBool('AHU.FZ1_CLS') -and $sim.ReadBool('AHU.FZ2_CLS') } 90 0; $sim.WriteBool('AHU.INJ_ESTOP', $false)
    "fans $(if($s -ge 0){ "off after $([Math]::Round($s,1)) s" } else { 'STAY ON' }), dampers $(if($d -ge 0){ "shut $([int]$d) s later" } else { 'NOT SHUT' })" }
  $global:GwDb = 'Seq_AHU_DB'; $global:GwWatch = 60; $global:GwLine = $GwAhuLine; $global:GwPrep = { $sim.WriteFloat('AHU.TOUT', [single]12); $sim.WriteInt16('AHU.SEASON_SEL', 1) }
  $global:GwStart = { $sim.WriteBool('AHU.RESET_CMD', $true); SimSleep 1; $sim.WriteInt16('AHU.AOM', 1); (SimWait { $sim.ReadInt16('AHU.SQ_STEP') -eq 6 } 400 5) -ge 0 }
  $global:GwStop = { $sim.WriteInt16('AHU.AOM', 0); $s = SimWait { -not $sim.ReadBool('AHU.SF_FDB') -and -not $sim.ReadBool('AHU.EF_FDB') } 120 0; $c = SimWait { $sim.ReadInt16('AHU.SQ_STEP') -eq 0 } 120 0
    $(if($s -ge 0){ "fans stand after $([int]$s) s" } else { "FANS DO NOT STOP in 120 s, " + (& $GwLine) }) + $(if($c -lt 0){ ", NOT IN STEP 0 after 120 s more: " + (& $GwLine) }) } }
# ---- confroom: test.ps1 of the example loaded before; both charts run: AHU01 in its run step, the floor in Released
function GwConf { GwAhu; $global:GwPrep = { }; $global:GwLine = { (& $GwAhuLine) + ' floor ' + (CrSeq) }
  $global:GwStart = { [void](CrBegin 'chart write test' 1); (CrRel 10) -ge 0 -and $sim.ReadInt16('AHU.SQ_STEP') -eq 6 }
  $global:GwStop = { $sim.WriteInt16('AHU.AOM', 0); $s = SimWait { -not $sim.ReadBool('AHU.SF_FDB') -and -not $sim.ReadBool('AHU.EF_FDB') } 120 0; $c = SimWait { (CrSeq) -ne 'Released' } 120 0
    $(if($s -ge 0){ "fans stand after $([int]$s) s" } else { 'FANS DO NOT STOP in 120 s' }) + $(if($c -ge 0){ ", floor in $(CrSeq)" } else { ', FLOOR NOT out of Released' }) } }
'writes loaded'
