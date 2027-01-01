# Tests of the conference room floor (examples/confroom) on the simulated CPU, on the CPU's clock: the rooms of
# rooms.json ("CR101".. FB_Room) with their plant models ("CR101_Sim".. FB_RoomSim), the building schedule "Sched",
# the duct pressure reset "PReset", the live sensors of rooms.json ("RoomSensor": CR105's temperature), the floor
# "Floor" and its start / stop sequence "Seq_Floor_DB" (GRAPH), and AHU01 (DB "AHU") on the same CPU.
#
# The room list, seats, bindings and sensors come from rooms.json: $global:CrRoomsFile if set before loading, else
# rooms.json next to this script, else C:\agentwork\tia\run\rooms.json. Rooms of rooms.json the CPU does not have
# are left out (CrRoomsPresent, run at load; a build with make_src.py --only). Floor.* room indices = 1-based order
# of the rooms present. Single-room tests use CR103.
#
# Copy test.ps1 and rooms.json to the machine, then at sim-speed 20:
#   tia.sh sim ". 'C:\<folder>\test.ps1'"     defines the functions (the host keeps them)
#   tia.sh sim 'CrZero'                        clears the counters
#   tia.sh sim 'CrT1Unocc'  ...                one test per command, each at most ~2400 CPU s (2 min at scale 20)
#   tia.sh sim 'CrEnd'                         the result line
# Every check prints one line: "PASS <name>: <numbers>" or "FAIL <name>: <numbers>".
#
# Full run, in this order (each test also runs alone; the ones marked a/b/c are ONE test split over calls and must
# follow each other directly; a "...On" / "...b" call that prints "again" is called once more):
#   CrZero
#   one room:               CrT1Unocc CrT2Occ CrT3CO2 CrT4aSeq CrT4bSeq CrT4cSeq CrT5Standby
#                           CrT6aCO2Alm CrT6bSensAlm CrT6cTempAlm CrT6dVavAlm CrT6eSpikeCool CrT6fFaultBack CrT6gSpikeIn
#   room functions:         CrT7Ilk CrT8aNightForced CrT8bNightPir CrT9Freeze CrT10Rate CrT11Rogue CrT13Ovr
#                           CrT14OvrTime CrT15aCond CrT15bCond CrT15cCondNoReq CrT16Offset CrT17Assist CrT18RH CrT19Holiday
#                           CrT20aCrowd CrT20bCrowd CrT20bCrowd CrT20bCrowd
#   sensor checks, AHU:     CrT21aFlat CrT21bFlat CrT21bFlatOn CrT21bFlatOn CrT21cStatus CrT27Link
#                           CrT25aAhuOff CrT25bAhuOff
#   guards, clock, restart: CrT23Guards CrT24Clock CrT22cRestart CrT26Restart
#                           (after hours of fast time the simulator's clock drifts: power the simulated CPU off and on,
#                           tia.sh sim-on, before CrT24Clock; see CrClkWrite and SKILL_NOTES 4b)
#   floor:                  CrF1Two CrF2Sched CrF3Agg CrF4aSupply CrF4bSupply CrF4cSupply
#                           CrF5aLive CrF5bLive CrF5bLive CrF5cDead
#   CrEnd
#   Across a redeploy (operator values survive; needs the engineering side between the two calls): CrT22aSetValues,
#   then add a ninth room to rooms.json (also the copy next to this script), make_src.py, tia.sh sources,
#   tia.sh load sw, then CrT22bSetValues; remove the ninth room the same way.
#
# State (every test sets its own stage and restores it): every test starts with CrBegin. CrBegin first reads every value any
# test writes (CrTagList: per room the operator set values and tuning statics, Mode_Ovr, the status inputs
# T_BadIn / RH_BadIn / CO2_BadIn of the quantities bound to the model (no status binding: nobody else writes them),
# the plant model's test inputs; Floor OT / RH_Base / CO2_Out / RunOn; Sched Ovr / UseLocal / TZ_H / Week / Hol;
# PReset parameters and P_SP; <sensor>.On; AHU AOM / SCH_START / SCH_STOP / SP_Y1 / SP_Y2 / SP_PE1 / TOUT), then
# writes the start state (CrHome: set values as built, no override, both valves automatic, nobody in, no test fault,
# every status good, outdoor 0 degC, AHU01 in Manual run and in its run step, the schedule as the test asks: 1 in
# use, 2 closed, 0 from the table). CrDone writes every saved value back and reads each one back: "PASS <test>
# restore: N values written back and read back", or FAIL with the differences. CrT24Clock also puts the CPU clock
# back to where it would have been. Model states (temperatures, CO2) and the program's own timers are not
# restored: each test waits for the state it needs. Both_Reset is a static the room clears itself: not saved.
# AHU.UseLocal is written by the floor every cycle: not saved.

$sim.UpdateTagList()
$global:CrHere = $PSScriptRoot
$global:CrRoomDef = [ordered]@{ Ovr_Time = 14400.0; H_Occ = 21.0; C_Occ = 24.0; H_Stby = 19.0; C_Stby = 26.0; H_Unocc = 16.0;
  C_Unocc = 28.0; Offset = 0.0; CO2_SP = 800.0; CO2_Lim = 1000.0; RH_Lim = 60.0; HV_Man = -1.0; CV_Man = -1.0;
  HV_FaultPos = 30.0; CW_Flow = 15.0; Dew_Margin = 2.0; PIR_Delay = 900.0; KP = 20.0; TI = 300.0; CoolAssist = 80.0;
  T_FaultDelay = 5.0; Flat_Time = 28800.0; Flat_BandT = 0.1; Flat_BandC = 1.0; Flat_BandH = 0.1; Cond_Delay = 60.0;
  CO2_Alm = 1200.0; CO2_Hyst = 50.0; CO2_AlmDelay = 600.0;
  T_AlmDev = 2.0; T_AlmDelay = 900.0; T_AlmModeHold = 3600.0; Sens_AlmDelay = 30.0; VAV_AlmDelay = 300.0;
  VAV_AhuHold = 0.0; VAV_PMin = 20.0; Rogue_Damper = 95.0; Rogue_Time = 1800.0 }
$global:CrSimDef = [ordered]@{ Gain_W = 0.0; RH_Add = 0.0; CO2_Fix = -1.0; RH_Fix = -1.0; T_Fix = -100.0; T_Back = -100.0 }
$global:CrFloorDef = [ordered]@{ OT = 0.0; RH_Base = 35.0; CO2_Out = 420.0; RunOn = 900.0 }
$global:CrResetDef = [ordered]@{ Band_Lo = 70.0; Band_Hi = 90.0; Period = 120.0; Respond = 4.0; Trim = 2.0; Freeze = 300.0; P_Min = 50.0; P_Max = 150.0 }
$global:CrAhuDef = [ordered]@{ SP_Y1 = 21.5; SP_Y2 = 16.0; TOUT = 0.0; SP_PE1 = 80.0 }
# the operator's retentive values of a room (they survive a restart and a redeploy)
$global:CrRetain = @('Mode_Ovr') + @($global:CrRoomDef.Keys) + @('Q_Max','Q_Occ','Q_Stby','Q_Unocc')

# ---------------------------------------------------------------- helpers
function CrF([string]$t){ [Math]::Round([double]$sim.ReadFloat($t), 3) }
function CrB([string]$t){ [bool]$sim.ReadBool($t) }
function CrI([string]$t){ [int]$sim.ReadInt16($t) }
function CrD([string]$t){ [long]$sim.ReadInt32($t) }
function CrSetF([string]$t, [double]$v){ $sim.WriteFloat($t, [single]$v) }
function CrSetB([string]$t, $v){ $sim.WriteBool($t, [bool]$v) }
function CrSetI([string]$t, [int]$v){ $sim.WriteInt16($t, [int16]$v) }
function CrRead([string]$t, [string]$k){ if($k -eq 'F'){ [double]$sim.ReadFloat($t) } elseif($k -eq 'B'){ [bool]$sim.ReadBool($t) } else { [int]$sim.ReadInt16($t) } }
function CrWrite([string]$t, [string]$k, $v){ if($k -eq 'F'){ $sim.WriteFloat($t, [single]$v) } elseif($k -eq 'B'){ $sim.WriteBool($t, [bool]$v) } else { $sim.WriteInt16($t, [int16]$v) } }
function CrHas([string]$t){ try { [void]$sim.ReadFloat($t); $true } catch { try { [void]$sim.ReadInt16($t); $true } catch { $false } } }
# rooms.json: room names in order, seats ('people'), the binding of T / RH / CO2 per room, the sensor names
function CrRoomsFile {
  $c = @($global:CrRoomsFile)
  if($global:CrHere){ $c += (Join-Path $global:CrHere 'rooms.json') }
  $c += 'C:\agentwork\tia\run\rooms.json'
  foreach($f in $c){ if($f -and (Test-Path $f)){ return $f } }
  $null }
function CrLoadRooms {
  $f = CrRoomsFile
  if(-not $f){ throw 'rooms.json not found: copy it next to test.ps1 or set $global:CrRoomsFile before loading' }
  $j = Get-Content -Path $f -Raw | ConvertFrom-Json
  $dfl = @{ T = 'none'; RH = 'none'; CO2 = 'none' }
  if($j.defaults.bindings){ foreach($p in $j.defaults.bindings.PSObject.Properties){ $dfl[$p.Name] = [string]$p.Value } }
  $names = @(); $seats = @{}; $bind = @{}
  foreach($r in $j.rooms){ $n = [string]$r.name; $names += $n; $seats[$n] = [int]$r.people
    $b = @{}; foreach($k in $dfl.Keys){ $b[$k] = $dfl[$k] }
    if($r.bindings){ foreach($p in $r.bindings.PSObject.Properties){ $b[$p.Name] = [string]$p.Value } }
    $bind[$n] = $b }
  $global:CrRoomsFileUsed = $f; $global:CrRoomsAll = $names; $global:CrRooms = $names; $global:CrSeats = $seats; $global:CrBind = $bind
  $global:CrSensors = @(); if($j.sensors){ $global:CrSensors = @($j.sensors.PSObject.Properties | ForEach-Object { $_.Name }) }
  "rooms.json $f : " + ($names -join ' ') }
# a floor built with fewer rooms (make_src.py --only ...): test only the rooms the CPU has; room index (Floor.*_Room)
# = 1-based order of the rooms present; the room on a live sensor (T binding sensor:<name>) for F5
function CrRoomsPresent {
  $global:CrRooms = @($global:CrRoomsAll | Where-Object { CrHas "$_.T" })
  $global:CrIdx = @{}; for($i = 0; $i -lt $global:CrRooms.Count; $i++){ $global:CrIdx[$global:CrRooms[$i]] = $i + 1 }
  $global:CrLive = $null; $global:CrLiveSensor = $null
  foreach($x in $global:CrRooms){ $tb = $global:CrBind[$x]['T']; if($null -eq $global:CrLive -and $tb -like 'sensor:*'){ $global:CrLive = $x; $global:CrLiveSensor = $tb.Substring(7) } }
  $global:CrSensorsIn = @($global:CrSensors | Where-Object { CrHas "$_.Value" })
  CrMakeTags
  $out = @($global:CrRoomsAll | Where-Object { $_ -notin $global:CrRooms })
  'rooms: ' + ($global:CrRooms -join ' ') + $(if($out.Count){ ' (in rooms.json, not in the CPU: ' + ($out -join ' ') + ')' } else { '' }) }
# rooms whose temperature comes from their plant model (not a live sensor)
function CrSimRooms { @($global:CrRooms | Where-Object { $global:CrBind[$_]['T'] -eq 'sim' }) }
# $n model rooms: the wanted ones that are present first, then others in list order
function CrPick([string[]]$want, [int]$n){
  $all = @(CrSimRooms); $out = @($want | Where-Object { $_ -in $all })
  foreach($x in $all){ if($out.Count -ge $n){ break }; if($x -notin $out){ $out += $x } }
  @($out | Select-Object -First $n) }
# status inputs (<q>_BadIn) a test may write: those with no status binding (make_src.py binds one only where the
# source has a status: a live sensor's Bad, AHU01's BAD_<name> of TE00 / TE1 / TE2 / TE7); AHU_BadIn is never bound
function CrFreeBad([string]$r){
  $out = @('T','RH','CO2','Flow','Damper','T_Sup','P_Duct' | Where-Object { $b = $global:CrBind[$r][$_]
    $b -eq 'sim' -or ($b -like 'ahu:*' -and $b.Substring(4) -notin @('TE00','TE1','TE2','TE7')) })
  @($out) + @('AHU') }
function CrNear([double]$a, [double]$b, [double]$tol){ [Math]::Abs($a - $b) -le $tol }
# a delay of d seconds: not before 95 % of it, there by 105 % + 2.5 s (readings every ~1 CPU s). d = 0 fails.
# a delay timed from outside (SimWait / CrSince on the CPU's clock): a time from a write is only made later by the
# poll, but one that starts at a polled event (an alarm SEEN) can be short by one poll (0.8 .. 1.5 CPU s at scale 20):
# early by at most 1.5 s, late by 5 % + 2.5 s. The tight bound is the rig's (CrRigOk)
function CrDelayOk([double]$t, [double]$d){ $t -ge $d - 1.5 -and $t -le 1.05 * $d + 2.5 }
# a delay timed in the CPU by the room's stopwatch rig ("<room>_W", FB_RoomWatch) from its condition's OWN edge to
# the effect: within one cycle (TS_Max, the longest floor cycle since the rig's reset) on both sides
function CrRigOk([string]$r, [string]$k, [double]$d){ $v = CrF "${r}_W.$k"; $c = [Math]::Max(0.1, (CrF "${r}_W.TS_Max"))
  $v -ge $d - $c - 0.001 -and $v -le $d + $c + 0.001 }
function CrRigTxt([string]$r, [string]$k, [double]$d){ 'rig {0} {1:N2} s from the condition''s own edge (delay {2}, one cycle {3:N2} s)' -f $k, (CrF "${r}_W.$k"), $d, (CrF "${r}_W.TS_Max") }
function CrRigReset([string]$r){ CrSetB "${r}_W.Reset" $true }
# The tests' clock is the CPU's own time base (RUNTIME, the time every delay of the program counts), read from the
# first room's rig ("<room>_W".Clock, s since its start). The simulator's SystemTime is NOT used for durations: at
# scale 20 it ran about 2 % slower than the CPU's RUNTIME (seen in a run: a 900 s delay read 881.7 s by SystemTime,
# 899.9 s by the rig; 60.4 CPU s = 59.1 s of SystemTime). CrClk counts on across a restart (the rig's clock starts again at 0 then).
function CrClk { $c = [double]$sim.ReadFloat("$($global:CrRooms[0])_W.Clock")
  if($null -eq $global:CrClkBase){ $global:CrClkBase = 0.0; $global:CrClkPrev = $c }
  if($c -lt $global:CrClkPrev){ $global:CrClkBase += $global:CrClkPrev }
  $global:CrClkPrev = $c; $global:CrClkBase + $c }
function CrNow { CrClk }
function CrSince($t){ [Math]::Round((CrClk) - $t, 1) }
# SimWait / SimSleep of the skill's host, on that clock (same arguments); a CPU that does not run ends them after
# the wait's length in real seconds + 600
function SimWait([scriptblock]$cond, [double]$secs = 300, [double]$hold = 5){
  $t0 = CrClk; $since = $null; $sw = [Diagnostics.Stopwatch]::StartNew()
  while($true){ $el = (CrClk) - $t0
    if(& $cond){ if($null -eq $since){ $since = $el }; if($el - $since -ge $hold){ return [Math]::Round($since, 1) } } else { $since = $null }
    if($el -gt $secs -or $sw.Elapsed.TotalSeconds -gt $secs + 600){ return -1 }
    Start-Sleep -Milliseconds 40 } }
function SimSleep([double]$secs){ $t0 = CrClk; $sw = [Diagnostics.Stopwatch]::StartNew()
  while((CrClk) - $t0 -lt $secs -and $sw.Elapsed.TotalSeconds -lt $secs + 600){ Start-Sleep -Milliseconds 40 } }
function CrCheck([string]$name, [bool]$ok, [string]$nums){ $global:CrN++; if(-not $ok){ $global:CrBad++ }; $(if($ok){ 'PASS ' } else { 'FAIL ' }) + $name + ': ' + $nums }
function CrTrack([string]$t){ $v = CrF $t; if($v -gt $global:CrHi){ $global:CrHi = $v }; if($v -lt $global:CrLo){ $global:CrLo = $v } }
function CrTrackReset { $global:CrHi = -1.0E9; $global:CrLo = 1.0E9 }
# largest change between two readings in a row (a step), and the first / last value
function CrStepTrack([string]$t){ $v = CrF $t; if($null -ne $global:CrPrev){ $d = [Math]::Abs($v - $global:CrPrev); if($d -gt $global:CrStep){ $global:CrStep = $d }; if($v - $global:CrPrev -gt $global:CrStepUp){ $global:CrStepUp = $v - $global:CrPrev } } else { $global:CrFirst = $v }; $global:CrPrev = $v }
function CrStepReset { $global:CrPrev = $null; $global:CrStep = 0.0; $global:CrStepUp = 0.0; $global:CrFirst = $null }
function CrScale([double]$f){ try { $sim.ScaleFactor = $f } catch { } }
function CrMagnus([double]$t, [double]$rh){ $g = [Math]::Log([Math]::Max(1.0, [Math]::Min(100.0, $rh)) / 100.0) + 17.62 * $t / (243.12 + $t); 243.12 * $g / (17.62 - $g) }
function CrLine([string]$r){ '{0} mode {1}{2} T {3:N2} SP {4:N1}/{5:N1} HV {6:N1} CV {7:N1} CO2 {8:N0} RH {9:N1} VAV {10:N1} flow {11:N1} damper {12:N0} alarms {13}' -f $r, (CrI "$r.Mode"), $(if(CrB "$r.Forced"){ 'F' } else { '' }), (CrF "$r.T"), (CrF "$r.SP_H"), (CrF "$r.SP_C"), (CrF "$r.HV"), (CrF "$r.CV"), (CrF "$r.CO2"), (CrF "$r.RH"), (CrF "$r.VAV_SP"), (CrF "$r.Flow"), (CrF "$r.Damper"), (CrI "$r.Alm_Count") }
function CrSeq { foreach($s in 'Idle','Request','Hold','Released','RunOn'){ try { if(CrB "Seq_Floor_DB.$s.X"){ return $s } } catch { } }; '?' }
function CrAhuLine { 'AHU step {0} run {1} seq-alarm {11} demand {12} aom {13} req {2} ext {3} TE2 {4:N2} PE1 {5:N0}/{6:N0} | floor seq {7} rooms released {8} after-hours {9} run-on left {10:N0}' -f (CrI 'AHU.SQ_STEP'), (CrB 'AHU.UNIT_RUN'), (CrB 'AHU.BLDG_SCHED'), (CrB 'AHU.EXT_RUN'), (CrF 'AHU.TE2'), (CrF 'AHU.PE1'), (CrF 'AHU.SP_PE1_ACT'), (CrSeq), (CrB 'Seq_Floor_DB.RoomsRel'), (CrB 'Floor.After_Hours'), (CrF 'Floor.RunOn_Left'), (CrB 'AHU.SQ_ALARM'), (CrB 'AHU.DEMAND'), (CrI 'AHU.AOM') }
function CrResetLine { 'reset P_SP {0:N1} Pa, step {1:N1}, dir {2}, steps {3}, frozen {4}, damper max {5:N1} % (room {6}), rooms counted {7}' -f (CrF 'PReset.P_SP'), (CrF 'PReset.LastStep'), (CrI 'PReset.Dir'), (CrD 'PReset.Steps'), (CrB 'PReset.Frozen'), (CrF 'Floor.Damper_Max'), (CrI 'Floor.Damper_Max_Room'), (CrI 'Floor.Damper_Valid') }
# extra heat (W) that holds a room at $tt with both valves shut (people 0), from the model's own numbers
function CrGainFor([string]$r, [double]$tt){
  $ua = 2.0 * (CrF "${r}_Sim.Area"); $qa = 1.2 * (CrF "$r.Flow")
  [Math]::Round(($ua + $qa) * $tt - $ua * (CrF 'Floor.OT') - $qa * (CrF 'AHU.TE2'), 0) }

# ---------------------------------------------------------------- saved values, start state, restore
function CrMakeTags {
  $l = New-Object System.Collections.ArrayList
  foreach($r in $global:CrRooms){
    foreach($k in $global:CrRoomDef.Keys){ [void]$l.Add(@("$r.$k", 'F')) }
    [void]$l.Add(@("$r.Mode_Ovr", 'I'))
    foreach($k in $global:CrSimDef.Keys){ [void]$l.Add(@("${r}_Sim.$k", 'F')) }
    [void]$l.Add(@("${r}_Sim.People", 'I')); [void]$l.Add(@("${r}_Sim.T_Broken", 'B')); [void]$l.Add(@("${r}_Sim.VAV_Fail", 'B'))
    foreach($q in (CrFreeBad $r)){ [void]$l.Add(@("$r.${q}_BadIn", 'B')) } }
  foreach($k in $global:CrFloorDef.Keys){ [void]$l.Add(@("Floor.$k", 'F')) }
  foreach($k in $global:CrResetDef.Keys){ [void]$l.Add(@("PReset.$k", 'F')) }
  [void]$l.Add(@('PReset.P_SP', 'F'))
  foreach($k in $global:CrAhuDef.Keys){ [void]$l.Add(@("AHU.$k", 'F')) }
  foreach($k in 'AOM','SCH_START','SCH_STOP'){ [void]$l.Add(@("AHU.$k", 'I')) }
  [void]$l.Add(@('Sched.Ovr', 'I')); [void]$l.Add(@('Sched.TZ_H', 'I')); [void]$l.Add(@('Sched.UseLocal', 'B'))
  for($i = 1; $i -le 7; $i++){ [void]$l.Add(@("Sched.Week[$i].On", 'B')); [void]$l.Add(@("Sched.Week[$i].OnMin", 'I')); [void]$l.Add(@("Sched.Week[$i].OffMin", 'I')) }
  for($i = 1; $i -le 10; $i++){ foreach($k in 'M1','D1','M2','D2'){ [void]$l.Add(@("Sched.Hol[$i].$k", 'I')) } }
  foreach($s in $global:CrSensorsIn){ [void]$l.Add(@("$s.On", 'B')) }
  $global:CrTagList = $l }
CrLoadRooms
CrRoomsPresent

function CrSnap {
  $global:CrSaved = New-Object System.Collections.ArrayList; $global:CrMissing = New-Object System.Collections.ArrayList
  foreach($e in $global:CrTagList){ try { [void]$global:CrSaved.Add(@($e[0], $e[1], (CrRead $e[0] $e[1]))) } catch { [void]$global:CrMissing.Add($e[0]) } } }
function CrRestore([string]$name){
  foreach($e in $global:CrSaved){ try { CrWrite $e[0] $e[1] $e[2] } catch { } }
  SimSleep 1
  $bad = @()
  foreach($e in $global:CrSaved){
    try { $v = CrRead $e[0] $e[1] } catch { $bad += "$($e[0]) unreadable"; continue }
    if($e[1] -eq 'F'){ $tol = $(if($e[0] -eq 'PReset.P_SP'){ 4.01 } else { 0.001 }); if([Math]::Abs([double]$v - [double]$e[2]) -gt $tol){ $bad += "$($e[0]) $v (was $($e[2]))" } }
    elseif($v -ne $e[2]){ $bad += "$($e[0]) $v (was $($e[2]))" } }
  CrCheck "$name restore" ($bad.Count -eq 0) ("{0} values written back and read back{1}" -f $global:CrSaved.Count, $(if($bad.Count){ ', differ: ' + ($bad -join '; ') } else { '' })) }
function CrAhuUp {                      # AHU01 in Manual run and in its run step
  CrSetI 'AHU.AOM' 1
  if((CrB 'AHU.TRIP') -or (CrB 'AHU.SQ_ALARM')){ CrSetB 'AHU.RESET_CMD' $true; SimSleep 1 }
  $a = SimWait { (CrI 'AHU.SQ_STEP') -eq 6 } 600 0
  if($a -lt 0){ CrCheck 'home AHU01 in its run step' $false (CrAhuLine) } }
function CrHome([int]$sched = 1){
  foreach($r in $global:CrRooms){
    foreach($k in $global:CrRoomDef.Keys){ CrSetF "$r.$k" $global:CrRoomDef[$k] }
    CrSetF "$r.PIR_Delay" 1; CrSetI "$r.Mode_Ovr" 0
    CrSetI "${r}_Sim.People" 0; CrSetB "${r}_Sim.T_Broken" $false; CrSetB "${r}_Sim.VAV_Fail" $false
    foreach($q in (CrFreeBad $r)){ CrSetB "$r.${q}_BadIn" $false }
    foreach($k in $global:CrSimDef.Keys){ try { CrSetF "${r}_Sim.$k" $global:CrSimDef[$k] } catch { } } }
  foreach($k in $global:CrFloorDef.Keys){ CrSetF "Floor.$k" $global:CrFloorDef[$k] }
  foreach($k in $global:CrResetDef.Keys){ CrSetF "PReset.$k" $global:CrResetDef[$k] }
  foreach($k in $global:CrAhuDef.Keys){ CrSetF "AHU.$k" $global:CrAhuDef[$k] }
  foreach($s in $global:CrSensorsIn){ CrSetB "$s.On" $true }; CrSetB 'Sched.UseLocal' $true; CrSetI 'Sched.Ovr' $sched
  SimSleep 2                            # the PIR off-delay of 1 s ends every hold a test before left
  foreach($r in $global:CrRooms){ CrSetF "$r.PIR_Delay" 900; CrSetB "$r.Both_Reset" $true; CrRigReset $r }
  CrAhuUp }
function CrBegin([string]$title, [int]$sched = 1){
  $global:CrName = ($title -split ' ')[0]
  CrSnap
  'TEST ' + $title
  if($global:CrMissing.Count -gt 0){ 'note: not in the program: ' + ($global:CrMissing -join ', ') }
  CrHome $sched }
function CrDone { CrRestore $global:CrName }
# floor sequence released (rooms supervise their airflow) for $held s without a break
function CrRel([double]$held = 0){ SimWait { CrB 'Seq_Floor_DB.RoomsRel' } (900 + $held) $held }
# a test longer than one call: $h.Start is its start, $track runs at every reading. One call waits 2400 CPU s at
# most (all that is left when that is under 2500 s). $true when $total CPU s are done.
function CrLongRun($h, [scriptblock]$track, [double]$total){
  $left = $total - (CrSince $h.Start); $w = $(if($left -le 2500){ $left } else { 2400 })
  [void](SimWait { & $track; $false } ([Math]::Max(10, $w)) 0)
  ($total - (CrSince $h.Start)) -le 10 }

if($null -eq $global:CrN){ $global:CrN = 0; $global:CrBad = 0 }
function CrZero { $global:CrN = 0; $global:CrBad = 0; 'counters cleared' }

# ---------------------------------------------------------------- one room (CR103 "Pine")

function CrT1Unocc { $r = 'CR103'
  CrBegin 'T1 unoccupied: the room settles on its set values' 2
  $m = SimWait { (CrI "$r.Mode") -eq 3 } 30 2
  CrCheck 'T1a schedule closed, nobody in, mode unoccupied, set values 16 / 28, airflow 0' ($m -ge 0 -and (CrNear (CrF "$r.SP_H") 16 0.01) -and (CrNear (CrF "$r.SP_C") 28 0.01) -and (CrF "$r.VAV_SP") -le 0.01) (CrLine $r)
  $a = SimWait { [Math]::Abs((CrF "$r.T") - 16) -lt 0.5 } 2400 300
  CrCheck "T1b held at 16 degC (within 0.5 K for 300 s) after $a s, by the heating valve" ($a -ge 0 -and (CrF "$r.HV") -gt 0.5 -and (CrF "$r.CV") -le 0.5 -and (CrI "$r.T_Band") -eq 1) (CrLine $r)
  CrCheck 'T1c no alarm (outdoor 0 degC, room at its set value)' (-not (CrB "$r.Any_Alarm")) (CrLine $r)
  CrDone }

function CrT2Occ { $r = 'CR103'
  CrBegin 'T2 occupancy: mode occupied, set values switch, airflow to the occupied minimum' 2
  [void](SimWait { (CrI "$r.Mode") -eq 3 } 30 0)
  CrSetI "${r}_Sim.People" 2
  $a = SimWait { (CrI "$r.Mode") -eq 1 } 5 0
  CrCheck "T2a two people in: occupied after $a s, set values 21 / 24, minimum $(CrF "$r.Q_Occ") l/s" ($a -ge 0 -and (CrB "$r.Occ") -and (CrNear (CrF "$r.SP_H") 21 0.01) -and (CrNear (CrF "$r.SP_C") 24 0.01) -and (CrNear (CrF "$r.Q_Min") (CrF "$r.Q_Occ") 0.01)) (CrLine $r)
  $b = SimWait { [Math]::Abs((CrF "$r.Flow") - (CrF "$r.Q_Occ")) -le 0.1 * (CrF "$r.Q_Occ") -and (CrNear (CrF "$r.VAV_SP") (CrF "$r.Q_Occ") 0.5) } 300 20
  CrCheck "T2b airflow at the occupied minimum (within 10 %) after $b s" ($b -ge 0) (CrLine $r)
  $c = SimWait { [Math]::Abs((CrF "$r.T") - 21) -lt 0.5 } 2400 120
  CrCheck "T2c temperature to 21 degC (0.5 K for 120 s) after $c s, cooling shut" ($c -ge 0 -and (CrF "$r.CV") -le 0.5) (CrLine $r)
  CrDone }

function CrT3CO2 { $r = 'CR103'
  CrBegin 'T3 people raise CO2: airflow rises, CO2 held between set value and limit' 1
  CrSetI "${r}_Sim.People" 8
  $a = SimWait { (CrF "$r.VAV_SP") -gt (CrF "$r.Q_Occ") + 10 } 1200 0
  CrCheck "T3a eight people: airflow set value above the occupied minimum + 10 l/s after $a s" ($a -ge 0) (CrLine $r)
  $b = SimWait { $c2 = CrF "$r.CO2"; $c2 -ge 790 -and $c2 -le 1000 -and [Math]::Abs((CrF "$r.Flow") - (CrF "$r.VAV_SP")) -le 0.1 * (CrF "$r.VAV_SP") } 2400 300
  $co = CrF "$r.CO2"; $qn = CrF "$r.Q_Occ"; $qx = CrF "$r.Q_Max"; $want = $qn + ($qx - $qn) * [Math]::Min(1.0, [Math]::Max(0.0, ($co - 800) / 200))
  CrCheck "T3b CO2 held at $co ppm (800..1000 for 300 s) after $b s more; CO2 demand $(CrF "$r.Dem_CO2") l/s = ramp $([Math]::Round($want, 1)), flow follows" ($b -ge 0 -and (CrNear (CrF "$r.Dem_CO2") $want 1.5) -and (CrF "$r.VAV_SP") -lt $qx) (CrLine $r)
  CrDone }

function CrT4aSeq { $r = 'CR103'
  CrBegin 'T4 heating - dead band - cooling - dead band - heating, never both valves open (part a)' 1
  $global:CrT4 = $true
  CrSetF "$r.Ovr_Time" 0; CrSetI "$r.Mode_Ovr" 1; CrSetF "$r.HV_Man" -1; CrSetF "$r.CV_Man" -1
  CrSetB "$r.Both_Reset" $true; SimSleep 1
  CrCheck 'T4a1 latched flag Both_Open reset at the start (Both_Reset cleared by the room)' (-not (CrB "$r.Both_Open") -and -not (CrB "$r.Both_Reset")) (CrLine $r)
  CrSetF "${r}_Sim.Gain_W" 0
  $a = SimWait { (CrF "$r.HV") -gt 20 -and (CrF "$r.CV") -le 0.5 } 1200 30
  CrCheck "T4a2 heating, HV above 20 % for 30 s, CV shut, after $a s" ($a -ge 0) (CrLine $r)
  $g = CrGainFor $r 22.5; CrSetF "${r}_Sim.Gain_W" $g
  $b = SimWait { (CrF "$r.HV") -le 0.5 -and (CrF "$r.CV") -le 0.5 -and (CrI "$r.T_Band") -eq 1 } 1500 60
  CrCheck "T4a3 dead band (extra heat $g W), both valves shut for 60 s with T between the set values, after $b s" ($b -ge 0 -and -not (CrB "$r.Both_Open")) (CrLine $r)
  'next: CrT4bSeq' }
function CrT4bSeq { $r = 'CR103'
  if(-not $global:CrT4){ return (CrCheck 'T4b' $false 'run CrT4aSeq first') }
  'TEST T4 part b'
  $g = (CrGainFor $r 22.5) + 1500; CrSetF "${r}_Sim.Gain_W" $g
  $a = SimWait { (CrF "$r.CV") -gt 20 -and (CrF "$r.HV") -le 0.5 } 1200 30
  CrCheck "T4b1 cooling (extra heat $g W), CV above 20 % for 30 s, HV shut, after $a s" ($a -ge 0) (CrLine $r)
  $g = CrGainFor $r 22.5; CrSetF "${r}_Sim.Gain_W" $g
  $b = SimWait { (CrF "$r.HV") -le 0.5 -and (CrF "$r.CV") -le 0.5 -and (CrI "$r.T_Band") -eq 1 } 1500 60
  CrCheck "T4b2 dead band again (extra heat $g W), both shut for 60 s, after $b s" ($b -ge 0 -and -not (CrB "$r.Both_Open")) (CrLine $r)
  'next: CrT4cSeq' }
function CrT4cSeq { $r = 'CR103'
  if(-not $global:CrT4){ return (CrCheck 'T4c' $false 'run CrT4aSeq first') }
  'TEST T4 part c'
  CrSetF "${r}_Sim.Gain_W" 0
  $a = SimWait { (CrF "$r.HV") -gt 20 -and (CrF "$r.CV") -le 0.5 } 1200 30
  CrCheck "T4c1 heating again, HV above 20 % for 30 s after $a s" ($a -ge 0) (CrLine $r)
  CrCheck 'T4c2 Both_Open (latched in the room, both above 0.5 % in one cycle) still false after the whole cycle' (-not (CrB "$r.Both_Open")) (CrLine $r)
  $global:CrT4 = $false
  CrDone }

function CrT5Standby { $r = 'CR103'
  CrBegin 'T5 PIR off: standby after the off-delay (shortened to 120 s)' 1
  CrSetI "${r}_Sim.People" 2
  [void](SimWait { (CrI "$r.Mode") -eq 1 } 5 0)
  CrSetF "$r.PIR_Delay" 120; SimSleep 2
  CrSetI "${r}_Sim.People" 0
  $a = SimWait { (CrI "$r.Mode") -eq 2 } 300 0
  CrCheck "T5a room left: standby $a s later (off-delay 120 s), not before; $(CrRigTxt $r 'dPIR' 120)" ((CrDelayOk $a 120) -and (CrRigOk $r 'dPIR' 120) -and -not (CrB "$r.Occ")) (CrLine $r)
  $b = SimWait { (CrNear (CrF "$r.VAV_SP") (CrF "$r.Q_Stby") 0.5) -and [Math]::Abs((CrF "$r.Flow") - (CrF "$r.Q_Stby")) -le 2 } 300 20
  CrCheck "T5b set values 19 / 26, airflow to the standby minimum after $b s" ($b -ge 0 -and (CrNear (CrF "$r.SP_H") 19 0.01) -and (CrNear (CrF "$r.SP_C") 26 0.01)) (CrLine $r)
  CrDone }

function CrT6aCO2Alm { $r = 'CR103'
  CrBegin 'T6a CO2-high alarm: delay 600 s with lower and upper bound, 50 ppm hysteresis' 1
  if(CrB "$r.Alm_CO2"){ [void](SimWait { -not (CrB "$r.Alm_CO2") } 900 0) }
  CrSetI "${r}_Sim.People" 20
  $a = SimWait { (CrF "$r.CO2") -gt 1200 } 1500 0
  CrTrackReset
  $b = SimWait { CrTrack "$r.CO2"; CrB "$r.Alm_CO2" } 900 0
  CrCheck "T6a1 CO2 above 1200 ppm after $a s, alarm $b s later (delay 600), CO2 never under 1150 meanwhile (lowest $global:CrLo); $(CrRigTxt $r 'dCO2Alm' 600)" ($a -ge 0 -and (CrDelayOk $b 600) -and (CrRigOk $r 'dCO2Alm' 600) -and $global:CrLo -gt 1150 -and -not (CrB "$r.CO2_Bad")) (CrLine $r)
  CrSetI "${r}_Sim.People" 0
  $c = SimWait { (CrF "$r.CO2") -lt 1190 } 600 0
  CrCheck 'T6a2 CO2 back under 1200, alarm held (inside the 50 ppm hysteresis)' ($c -ge 0 -and (CrB "$r.Alm_CO2") -and (CrF "$r.CO2") -gt 1150) (CrLine $r)
  $d = SimWait { -not (CrB "$r.Alm_CO2") } 300 0; $co = CrF "$r.CO2"
  CrCheck "T6a3 alarm clears at CO2 $co ppm (under 1150)" ($d -ge 0 -and $co -lt 1150 -and $co -gt 1100) (CrLine $r)
  CrDone }

function CrT6bSensAlm { $r = 'CR103'
  CrBegin 'T6b temperature sensor: 3 s spike, fault after 5 s, safe positions, alarm after 30 s, bumpless return' 1
  CrSetF "$r.Ovr_Time" 0; CrSetI "$r.Mode_Ovr" 1; CrSetF "$r.HV_Man" -1; CrSetF "$r.CV_Man" -1
  # settled at the set value first: a loop still recovering moves the valve by itself (seen 2.2 % in 13 s)
  $a = SimWait { (CrF "$r.HV") -gt 5 -and (CrI "$r.T_Band") -ne 2 -and [Math]::Abs((CrF "$r.T") - (CrF "$r.SP_H")) -lt 0.2 } 1800 60
  $hv0 = CrF "$r.HV"; $cv0 = CrF "$r.CV"; CrTrackReset; $global:CrCvHi = $cv0
  CrSetB "${r}_Sim.T_Broken" $true
  $f = SimWait { CrTrack "$r.HV"; $global:CrCvHi = [Math]::Max($global:CrCvHi, (CrF "$r.CV")); CrB "$r.T_Fault" } 3 0
  CrSetB "${r}_Sim.T_Broken" $false
  [void](SimWait { CrTrack "$r.HV"; $false } 10 0)
  CrCheck "T6b1 spike of -40 degC for 3 s: no safe positions (debounce 5 s)" ($a -ge 0 -and $f -lt 0 -and -not (CrB "$r.T_Fault")) (CrLine $r)
  CrCheck ("T6b2 spike: no valve moves by more than 2 % (HV {0:N1} -> {1:N1}..{2:N1} over 13 s, CV {3:N1} -> max {4:N1})" -f $hv0, $global:CrLo, $global:CrHi, $cv0, $global:CrCvHi) ([Math]::Abs($global:CrHi - $hv0) -le 2 -and [Math]::Abs($global:CrLo - $hv0) -le 2 -and $global:CrCvHi - $cv0 -le 2) ('T the loops use ' + (CrF "$r.T_Used"))
  SimSleep 5; $tA = CrNow
  CrSetB "${r}_Sim.T_Broken" $true
  $b = SimWait { CrB "$r.T_Fault" } 20 0
  # CHANGED: the guard is on (safe side) but there is NO condensation alarm on top of the fault
  CrCheck "T6b3 fault held: safe positions $b s after the fault (5 s), $(CrRigTxt $r 'dTFault' 5); heating at its fault position 30 %, cooling shut, condensation guard on (safe side), no condensation alarm (the sensor alarm covers it)" ((CrDelayOk $b 5) -and (CrRigOk $r 'dTFault' 5) -and (CrNear (CrF "$r.HV") (CrF "$r.HV_FaultPos") 0.01) -and (CrF "$r.CV") -le 0.5 -and (CrB "$r.Cond_On") -and -not (CrB "$r.Alm_Cond")) (CrLine $r)
  $c = SimWait { CrB "$r.Alm_Sensor" } 60 0; $c2 = CrSince $tA
  CrCheck "T6b4 sensor alarm $c2 s after the fault started (30 s), not before; $(CrRigTxt $r 'dSensAlm' 30); still no condensation alarm" ($c -ge 0 -and (CrDelayOk $c2 30) -and (CrRigOk $r 'dSensAlm' 30) -and -not (CrB "$r.Alm_Cond")) (CrLine $r)
  CrSetF "$r.HV_Man" 80; CrSetF "$r.CV_Man" 50; SimSleep 2
  CrCheck 'T6b5 safe positions win over manual (HV_Man 80, CV_Man 50 written)' ((CrNear (CrF "$r.HV") 30 0.01) -and (CrF "$r.CV") -le 0.5) (CrLine $r)
  CrSetF "$r.HV_Man" -1; CrSetF "$r.CV_Man" -1; SimSleep 2
  CrStepReset; CrStepTrack "$r.HV"
  CrSetB "${r}_Sim.T_Broken" $false
  [void](SimWait { (CrF "$r.T") -gt -20 } 5 0); $tBack = CrF "$r.T"; $hBack = CrF "$r.SP_H"
  [void](SimWait { CrStepTrack "$r.HV"; $false } 10 0)
  # release rule: with T at or above SP_H there is no heat demand and the valve may go shut at once;
  # it must never step OPEN. Below SP_H the return is bumpless both ways.
  $noDemand = $tBack -ge $hBack
  CrCheck ("T6b6 sensor back (T {3:N2}, SP_H {4:N1}, demand {5}): never steps open, bumpless while there is demand (HV at the return {0:N1}, largest change {1:N2} %, largest rise {6:N2} %, now {2:N1})" -f $global:CrFirst, $global:CrStep, $global:CrPrev, $tBack, $hBack, (-not $noDemand), $global:CrStepUp) (-not (CrB "$r.T_Fault") -and $global:CrStepUp -le 2 -and ($noDemand -or $global:CrStep -le 2)) (CrLine $r)
  CrDone }

function CrT6cTempAlm { $r = 'CR103'
  CrBegin 'T6c temperature alarm: held 600 s after a mode change, then delay 300 s (both shortened)' 2
  CrSetF "$r.T_AlmModeHold" 600; CrSetF "$r.T_AlmDelay" 300; CrSetF "$r.HV_Man" 0; CrSetF "$r.CV_Man" -1
  $a = SimWait { (CrF "$r.T") -lt 18.5 } 900 0
  CrCheck "T6c1 unoccupied, heating valve held shut by hand: room down to 18.5 degC after $a s, no alarm (unoccupied set value 16)" ($a -ge 0 -and -not (CrB "$r.Alm_Temp")) (CrLine $r)
  CrSetF "$r.Ovr_Time" 0; CrSetI "$r.Mode_Ovr" 1
  CrTrackReset
  $b = SimWait { CrTrack "$r.T"; CrB "$r.Alm_Temp" } 1300 0
  CrCheck "T6c2 forced occupied (heating set value 21, T stays under 19 - highest $global:CrHi): alarm $b s after the mode change (600 + 300), not before; $(CrRigTxt $r 'dTempAlm' 300) (deviation after the hold), $(CrRigTxt $r 'dTempMode' 900) (mode change)" ((CrDelayOk $b 900) -and (CrRigOk $r 'dTempAlm' 300) -and (CrRigOk $r 'dTempMode' 900) -and $global:CrHi -lt 19) (CrLine $r)
  CrDone }

function CrT6dVavAlm { $r = 'CR103'
  CrBegin 'T6d airflow alarm: delay 300 s, held while the AHU is stopped and after its start' 1
  CrSetF "$r.Ovr_Time" 0; CrSetI "$r.Mode_Ovr" 1
  $a = CrRel 305
  CrCheck "T6d1 floor released for 305 s (waited $a s), airflow at its set value, no alarm" ($a -ge 0 -and -not (CrB "$r.Alm_VAV")) ((CrLine $r) + ' | ' + (CrAhuLine))
  CrSetB "${r}_Sim.VAV_Fail" $true
  $b = SimWait { CrB "$r.Alm_VAV" } 450 0
  CrCheck "T6d2 VAV box fails: airflow alarm $b s later (the flow needs a few s to leave its band); $(CrRigTxt $r 'dVAV' 300)" ($b -ge 299.5 -and $b -le 330 -and (CrRigOk $r 'dVAV' 300)) (CrLine $r)
  CrSetI 'AHU.AOM' 0
  $c = SimWait { -not (CrB "$r.Alm_VAV") } 60 0
  [void](SimWait { (CrI 'AHU.SQ_STEP') -eq 0 } 200 0)
  $d = SimWait { CrB "$r.Alm_VAV" } 120 0
  CrCheck "T6d3 AHU stopped: alarm gone after $c s and not back for 120 s at rest" ($c -ge 0 -and $d -lt 0) ((CrLine $r) + ' | ' + (CrAhuLine))
  CrSetI 'AHU.AOM' 1
  $global:CrAhuTrace = @(); $global:CrAhuLast = ''
  [void](SimWait { $k = '{0} {1}' -f (CrI 'AHU.SQ_STEP'), (CrB 'AHU.SQ_ALARM'); if($k -ne $global:CrAhuLast -or (CrI 'AHU.SQ_STEP') -eq 3){ $global:CrAhuTrace += ($k + (' PE1 {0:N1} nsf {1:N1} spd {2:N1} K {3:N2} sf {4}' -f (CrF 'AHU.PE1'), (CrF 'AHU.fbPlant.NSF'), (CrF 'AHU.fbPlant.SF_SPD'), (CrF 'Floor.Duct_K'), ('{0} st {1} flt {2} ilk {3} mode {4} ac {5} av {6:N1}' -f (CrB 'AHU.fbSF.CMD'), (CrI 'AHU.fbSF.STATE'), (CrB 'AHU.fbSF.FAULT'), (CrB 'AHU.fbSF.ILK_ON'), (CrI 'AHU.SF_MODE'), (CrB 'AHU.SF_AC'), (CrF 'AHU.SF_AV')))); $global:CrAhuLast = $k }; (CrI 'AHU.SQ_STEP') -eq 6 } 600 0)
  'AHU restart trace (step alarm): ' + ($global:CrAhuTrace -join ', ')
  $e = SimWait { CrB "$r.Alm_VAV" } 1200 0
  CrCheck "T6d4 AHU in its run step again: alarm $e s later (floor hold 300 + room hold VAV_AhuHold 0 + delay 300 = 600); $(CrRigTxt $r 'dVAV' 300) (from the release)" ((CrDelayOk $e 600) -and (CrRigOk $r 'dVAV' 300)) ((CrLine $r) + ' | ' + (CrAhuLine))
  CrSetB "${r}_Sim.VAV_Fail" $false
  $f = SimWait { -not (CrB "$r.Alm_VAV") } 120 0
  CrCheck "T6d5 box repaired: alarm gone after $f s" ($f -ge 0) (CrLine $r)
  CrDone }

# a spike shorter than T_FaultDelay while COOLING must not turn the condensation guard on
function CrT6eSpikeCool { $r = 'CR103'
  CrBegin 'T6e temperature spike of 3 s in a cooling stage: no fault, cooling valve holds, condensation guard stays off' 1
  CrSetF "$r.Ovr_Time" 0; CrSetI "$r.Mode_Ovr" 1; CrSetF "$r.HV_Man" -1; CrSetF "$r.CV_Man" -1
  $g = (CrGainFor $r 22.5) + 1500; CrSetF "${r}_Sim.Gain_W" $g
  $a = SimWait { (CrF "$r.CV") -gt 20 -and (CrF "$r.HV") -le 0.5 -and [Math]::Abs((CrF "$r.T") - (CrF "$r.SP_C")) -lt 0.2 -and -not (CrB "$r.Cond_On") } 1800 60
  CrCheck "T6e1 cooling stage (extra heat $g W): CV above 20 %, HV shut, T within 0.2 K of the cooling set value for 60 s, guard off, after $a s" ($a -ge 0) (CrLine $r)
  $cv0 = CrF "$r.CV"; CrTrackReset; $global:CrCondSeen = 0
  CrSetB "${r}_Sim.T_Broken" $true
  $f = SimWait { CrTrack "$r.CV"; if(CrB "$r.Cond_On"){ $global:CrCondSeen++ }; CrB "$r.T_Fault" } 3 0
  CrSetB "${r}_Sim.T_Broken" $false
  [void](SimWait { CrTrack "$r.CV"; if(CrB "$r.Cond_On"){ $global:CrCondSeen++ }; $false } 10 0)
  CrCheck ("T6e2 spike of -40 degC for 3 s while cooling: no safe positions (debounce 5 s), CV {0:N1} -> {1:N1}..{2:N1} over 13 s (at most 2 %)" -f $cv0, $global:CrLo, $global:CrHi) ($a -ge 0 -and $f -lt 0 -and -not (CrB "$r.T_Fault") -and [Math]::Abs($global:CrHi - $cv0) -le 2 -and [Math]::Abs($global:CrLo - $cv0) -le 2) ('T the loops use ' + (CrF "$r.T_Used") + ' | ' + (CrLine $r))
  [void](SimWait { if(CrB "$r.Cond_On"){ $global:CrCondSeen++ }; $false } 60 0)
  CrCheck "T6e3 condensation guard never on during the spike and 70 s after (readings with Cond_On: $global:CrCondSeen), no condensation alarm" ($global:CrCondSeen -eq 0 -and -not (CrB "$r.Cond_On") -and -not (CrB "$r.Alm_Cond")) (CrLine $r)
  CrDone }

# a wrong temperature INSIDE the sensor range, held for 2 s (one read of a bus sensor): the other valve must stay shut and the
# valve at work must come back to where it was. $add: K on the measured value, away from the need
function CrSpikeIn([string]$r, [string]$v, [string]$other, [double]$add, [string]$id){
  $v0 = CrF "$r.$v"; CrTrackReset; $global:CrOther = 0.0
  CrSetF "${r}_Sim.T_Fix" ((CrF "$r.T") + $add); SimSleep 2; CrSetF "${r}_Sim.T_Fix" -100
  [void](SimWait { [Math]::Abs((CrF "$r.T_Used") - (CrF "${r}_Sim.T")) -lt 0.2 } 5 0); SimSleep 1
  [void](SimWait { CrTrack "$r.$v"; $global:CrOther = [Math]::Max($global:CrOther, (CrF "$r.$other")); $false } 60 0)
  CrCheck ("$id $add K for 2 s, inside the range: $v {0:N1} -> {1:N1}..{2:N1} in the 60 s after (at most 5 %), $other at most {3:N1} (0.5)" -f $v0, $global:CrLo, $global:CrHi, $global:CrOther) ([Math]::Abs($global:CrHi - $v0) -le 5 -and [Math]::Abs($global:CrLo - $v0) -le 5 -and $global:CrOther -le 0.5) (CrLine $r) }
function CrT6gSpikeIn { $r = 'CR103'
  CrBegin 'T6g a wrong temperature inside the sensor range for 2 s, in a cooling and in a heating stage' 1
  CrSetF "$r.Ovr_Time" 0; CrSetI "$r.Mode_Ovr" 1; CrSetF "$r.HV_Man" -1; CrSetF "$r.CV_Man" -1
  CrSetF "${r}_Sim.Gain_W" ((CrGainFor $r 22.5) + 1500)
  $a = SimWait { (CrF "$r.CV") -gt 20 -and (CrF "$r.HV") -le 0.5 -and [Math]::Abs((CrF "$r.T") - (CrF "$r.SP_C")) -lt 0.2 -and -not (CrB "$r.Cond_On") } 1800 120
  CrCheck "T6g1 cooling stage after $a s" ($a -ge 0) (CrLine $r)
  CrSpikeIn $r 'CV' 'HV' -10 'T6g2'
  CrSetF "${r}_Sim.Gain_W" 0
  $a = SimWait { (CrF "$r.HV") -gt 20 -and (CrF "$r.CV") -le 0.5 -and [Math]::Abs((CrF "$r.T") - (CrF "$r.SP_H")) -lt 0.2 } 2400 120
  CrCheck "T6g3 heating stage after $a s" ($a -ge 0) (CrLine $r)
  CrSpikeIn $r 'HV' 'CV' 10 'T6g4'
  CrDone }

# the first reading after 20 s without the sensor is 10 K wrong: the valve at work comes back to its place all the same
function CrBackWrong([string]$r, [string]$v, [double]$add, [string]$id){
  CrSetB "${r}_Sim.T_Broken" $true; $b = SimWait { CrB "$r.T_Fault" } 20 0; SimSleep 13
  $t = ([double]$sim.ReadDouble("${r}_Sim.t_acc")) + $add; CrSetF "${r}_Sim.T_Back" $t; CrSetB "${r}_Sim.T_Broken" $false; $c = SimWait { -not (CrB "$r.T_Fault") } 20 0; SimSleep 5; CrTrackReset
  [void](SimWait { CrTrack "$r.$v"; $false } 150 0)
  $used = (CrF "${r}_Sim.T_Back") -le -50; "$b $c $used $($global:CrLo) $($global:CrHi)" }
function CrT6hBack { $r = 'CR103'
  CrBegin 'T6h the first reading after 20 s without the temperature sensor is 10 K wrong, in a cooling and in a heating stage: beside the same loss without it' 1
  CrSetF "$r.Ovr_Time" 0; CrSetI "$r.Mode_Ovr" 1; CrSetF "$r.HV_Man" -1; CrSetF "$r.CV_Man" -1
  foreach($c in @('CV', 1500, 'SP_C', 22.5), @('HV', 0, 'SP_H', 0)){ $global:CrHv = $c
    CrSetF "${r}_Sim.Gain_W" $(if($c[1]){ (CrGainFor $r $c[3]) + $c[1] } else { 0 })
    $e = @()
    foreach($add in 0, 10, -10){
      $a = SimWait { (CrF "$r.$($CrHv[0])") -gt 20 -and [Math]::Abs((CrF "$r.T") - (CrF "$r.$($CrHv[2])")) -lt 0.2 -and -not (CrB "$r.Cond_On") } 2400 120
      $b, $f, $u, $lo, $hi = (CrBackWrong $r $c[0] $add 'T6h') -split ' '; $e += ,@($add, $a, [double]$lo, [double]$hi, $u, $b, $f) }
    foreach($x in $e[1], $e[2]){ CrCheck ("T6h $($c[0]), first reading back $($x[0]) K wrong (hook used $($x[4]), fault after $($x[5]) s, gone after $($x[6]) s): valve {0:N1}..{1:N1} % in the 150 s after, without the wrong reading {2:N1}..{3:N1} (4 % apart at most)" -f $x[2], $x[3], $e[0][2], $e[0][3]) ($x[1] -ge 0 -and $e[0][1] -ge 0 -and $x[4] -eq 'True' -and [double]$x[5] -ge 0 -and [Math]::Abs($x[2] - $e[0][2]) -le 4 -and [Math]::Abs($x[3] - $e[0][3]) -le 4) (CrLine $r) } }
  CrDone }

# ---------------------------------------------------------------- room functions

# the release rule also on the way back from the sensor-fault position. A room above its heating
# set value whose temperature fault clears: the heating valve leaves its fault position and is shut at once
# (no demand), not blended down from 30 %
function CrT6fFaultBack { $r = 'CR103'
  CrBegin 'T6f fault clears with the room above its heating set value: heating 0 within 5 s' 1
  if((CrFreeBad $r) -notcontains 'T'){ (CrCheck 'T6f' $false "$r T is bound with a status: its T_BadIn is not free"); CrDone; return }
  CrSetF "$r.Ovr_Time" 0; CrSetI "$r.Mode_Ovr" 1; CrSetF "$r.HV_Man" -1; CrSetF "$r.CV_Man" -1
  # the heat is worked out with the airflow of the occupied room: at the start it is still the standby one (12 instead of 38 l/s, the room then rests at 21.2 degC)
  $q = SimWait { (CrF "$r.VAV_SP") -gt 30 -and (CrF "$r.Flow") -gt 0.95 * (CrF "$r.VAV_SP") } 300 10
  if($q -lt 0){ CrCheck 'T6f' $false "no occupied airflow: $(CrLine $r)" }
  $g = CrGainFor $r 22.3; CrSetF "${r}_Sim.Gain_W" $g
  $a = SimWait { (CrF "$r.T") -gt (CrF "$r.SP_H") + 0.8 -and (CrF "$r.HV") -le 0.5 -and (CrF "$r.CV") -le 0.5 } 1800 30
  CrCheck "T6f1 room above its heating set value (extra heat $g W), heating and cooling shut for 30 s, after $a s" ($a -ge 0) (CrLine $r)
  $fd = CrF "$r.T_FaultDelay"
  CrSetB "$r.T_BadIn" $true
  $b = SimWait { CrB "$r.T_Fault" } 20 0; SimSleep 5
  CrCheck "T6f2 temperature status bad (value good): fault after $b s, heating at its fault position $(CrF "$r.HV_FaultPos") %" ($b -ge 0 -and (CrNear (CrF "$r.HV") (CrF "$r.HV_FaultPos") 0.01)) (CrLine $r)
  $tt = CrF "$r.T"; $sp = CrF "$r.SP_H"
  CrStepReset; CrStepTrack "$r.HV"
  CrSetB "$r.T_BadIn" $false
  $c = SimWait { CrStepTrack "$r.HV"; (CrF "$r.HV") -le 0.5 } 5 0
  [void](SimWait { CrStepTrack "$r.HV"; $false } 20 0)
  CrCheck ("T6f3 status good with T {0:N2} above SP_H {1:N1}: heating 0 after $c s (within 5 s), never above its fault position on the way (largest rise {2:N2} %), shut 20 s later (HV {3:N1})" -f $tt, $sp, $global:CrStepUp, (CrF "$r.HV")) ($tt -gt $sp -and $c -ge 0 -and $c -le 5 -and $global:CrStepUp -le 0.01 -and (CrF "$r.HV") -le 0.5 -and -not (CrB "$r.T_Fault")) (CrLine $r)
  CrDone }

function CrT7Ilk { $r = 'CR103'
  CrBegin 'T7 manual valve values against the interlock, safe position over manual, manual to auto without a step' 1
  CrSetF "$r.Ovr_Time" 0; CrSetI "$r.Mode_Ovr" 1; CrSetF "$r.HV_Man" -1; CrSetF "$r.CV_Man" -1
  CrSetB "$r.Both_Reset" $true
  $a = SimWait { (CrF "$r.HV_Auto") -gt 20 -and (CrI "$r.T_Band") -ne 2 } 900 20
  CrCheck "T7a cold room, both valves automatic, heating $(CrF "$r.HV") % after $a s" ($a -ge 0) (CrLine $r)
  CrSetF "$r.CV_Man" 50; SimSleep 3
  CrCheck 'T7b cooling forced to 50 % by hand while the room wants heat: cooling 50, heating held shut, the interlock shows (Ilk_Act)' ((CrNear (CrF "$r.CV") 50 0.01) -and (CrF "$r.HV") -le 0.5 -and (CrB "$r.Man") -and (CrB "$r.Ilk_Act")) ('Ilk_Act ' + (CrB "$r.Ilk_Act") + ', HV_Auto ' + (CrF "$r.HV_Auto") + ' | ' + (CrLine $r))
  CrSetF "$r.HV_Man" 60; SimSleep 2
  CrCheck 'T7c both valves by hand: heating wins (60 %), cooling held shut, interlock shows' ((CrNear (CrF "$r.HV") 60 0.01) -and (CrF "$r.CV") -le 0.5 -and (CrB "$r.Ilk_Act")) (CrLine $r)
  CrSetF "$r.CV_Man" -1; SimSleep 2
  CrStepReset
  CrSetF "$r.HV_Man" -1
  [void](SimWait { CrStepTrack "$r.HV"; $false } 10 0)
  CrCheck ("T7d heating back from manual 60 % to automatic: first {0:N1} %, largest change between readings {1:N2} % (no step)" -f $global:CrFirst, $global:CrStep) ([Math]::Abs($global:CrFirst - 60) -le 2 -and $global:CrStep -le 3) (CrLine $r)
  # a hot room (extra heat) with the heating valve forced open: cooling must stay shut and the page must show why
  CrSetF "${r}_Sim.Gain_W" 3000; CrSetF "$r.HV_Man" 60
  $b = SimWait { (CrI "$r.T_Band") -eq 2 } 1200 10
  CrCheck "T7e hot room (T above cooling set value + 0.5 after $b s), heating forced 60 %: cooling held shut, interlock shows" ($b -ge 0 -and (CrF "$r.CV") -le 0.5 -and (CrNear (CrF "$r.HV") 60 0.01) -and (CrB "$r.Ilk_Act")) ('Ilk_Act ' + (CrB "$r.Ilk_Act") + ', CV_Auto ' + (CrF "$r.CV_Auto") + ' | ' + (CrLine $r))
  # the mark must not fade while the situation lasts: the blocked cooling loop tracks its command down to 0, the
  # interlock mark comes from the need (room above its cooling set value) and the manual heating, not from that command
  SimSleep 180
  CrCheck "T7e3 the same situation 3 min later: room still hot, cooling still shut, interlock still shows" ((CrI "$r.T_Band") -eq 2 -and (CrF "$r.CV") -le 0.5 -and (CrB "$r.Ilk_Act")) ('Ilk_Act ' + (CrB "$r.Ilk_Act") + ', CV_Auto ' + (CrF "$r.CV_Auto") + ' | ' + (CrLine $r))
  # release rule: manual heating 60 % ends in a room above its cooling set value: no demand,
  # the valve shuts at once (it may step closed, never open)
  CrSetF "$r.HV_Man" -1; SimSleep 1
  CrCheck "T7e2 hot room, heating manual 60 % back to automatic: no heating demand, shut at once (HV $(CrF "$r.HV"))" ((CrF "$r.HV") -le 0.5) (CrLine $r)
  CrSetF "$r.HV_Man" 80; CrSetB "${r}_Sim.T_Broken" $true
  $c = SimWait { CrB "$r.T_Fault" } 20 0
  CrCheck "T7f sensor fault with heating forced to 80 %: the safe position 30 % wins after $c s" ($c -ge 0 -and (CrNear (CrF "$r.HV") 30 0.01) -and (CrF "$r.CV") -le 0.5) (CrLine $r)
  CrSetB "${r}_Sim.T_Broken" $false; CrSetF "$r.HV_Man" -1; CrSetF "${r}_Sim.Gain_W" 0; SimSleep 2
  # one threshold (0.5 %) on the final commands: an outside write to the final command lasts until the room's next cycle
  $cv1 = CrF "$r.CV"; $hv1 = CrF "$r.HV"; $w = $(if($hv1 -gt 50){ 5.0 } else { 95.0 }); CrSetF "$r.HV" $w; SimSleep 1
  CrCheck "T7g a write of $w % straight to the output HV (was $hv1) from outside is overwritten by the next cycle (HV now $(CrF "$r.HV"), CV $cv1)" ([Math]::Abs((CrF "$r.HV") - $w) -gt 20) (CrLine $r)
  CrCheck 'T7h Both_Open never latched in this test' (-not (CrB "$r.Both_Open")) (CrLine $r)
  CrDone }

function CrT8aNightForced { $r = 'CR103'
  CrBegin 'T8a night: a room forced occupied starts AHU01; Request - Hold 5 min - Released; run-on 900 s after it is released' 2
  CrSetI 'AHU.AOM' 2
  $a = SimWait { (CrI 'AHU.SQ_STEP') -eq 0 -and (CrSeq) -eq 'Idle' } 400 0
  CrCheck "T8a1 schedule closed, AHU01 in Auto, nobody in: floor Idle, unit stopped after $a s, run-on set to $(CrF 'Floor.RunOn') s (15 min)" ($a -ge 0 -and -not (CrB 'AHU.EXT_RUN') -and -not (CrB 'Floor.After_Hours') -and (CrNear (CrF 'Floor.RunOn') 900 0.01)) (CrAhuLine)
  CrSetF "$r.Ovr_Time" 0; CrSetI "$r.Mode_Ovr" 1
  $b = SimWait { (CrSeq) -eq 'Request' -and (CrB 'AHU.EXT_RUN') } 10 0
  $c = SimWait { (CrI 'AHU.SQ_STEP') -eq 6 } 600 0
  CrCheck "T8a2 forced occupied: Request and AHU run request after $b s, AHU01 in its run step $c s later, after-hours shown" ($b -ge 0 -and $c -ge 0 -and (CrB 'Floor.After_Hours')) (CrAhuLine)
  $d = SimWait { (CrSeq) -eq 'Released' } 400 0
  CrCheck "T8a3 Hold, then Released $d s after the run step (5 min)" ((CrDelayOk $d 300) -and (CrB 'Seq_Floor_DB.RoomsRel')) (CrAhuLine)
  $e = SimWait { (CrF "$r.Flow") -ge 0.8 * (CrF "$r.Q_Occ") } 120 10
  CrCheck "T8a4 the room gets its occupied airflow ($e s)" ($e -ge 0) (CrLine $r)
  CrSetI "$r.Mode_Ovr" 0
  $f = SimWait { (CrSeq) -eq 'RunOn' } 10 0
  $global:CrX = 0
  $g = SimWait { $ext = CrB 'AHU.EXT_RUN'; if($ext -and -not (CrB 'AHU.UNIT_RUN')){ $global:CrX = 1 }; -not $ext } 1100 0
  CrCheck "T8a5 override off: RunOn after $f s, run request ends $g s later (900), the unit ran all the time" ($f -ge 0 -and (CrDelayOk $g 900) -and $global:CrX -eq 0) (CrAhuLine)
  $h = SimWait { (CrI 'AHU.SQ_STEP') -eq 0 -and (CrSeq) -eq 'Idle' } 200 0
  CrCheck "T8a6 floor Idle, AHU01 stopped in order $h s later" ($h -ge 0) (CrAhuLine)
  CrDone }

function CrT8bNightPir { $r = 'CR103'
  CrBegin 'T8b night: people (PIR) start AHU01; off-delay 60 s + run-on 120 s (both shortened)' 2
  CrSetI 'AHU.AOM' 2; CrSetF 'Floor.RunOn' 120; CrSetF "$r.PIR_Delay" 60
  [void](SimWait { (CrI 'AHU.SQ_STEP') -eq 0 -and (CrSeq) -eq 'Idle' } 400 0)
  CrSetI "${r}_Sim.People" 2
  $a = SimWait { CrB 'AHU.EXT_RUN' } 10 0; $b = SimWait { (CrI 'AHU.SQ_STEP') -eq 6 } 600 0
  CrCheck "T8b1 two people at night: mode occupied, AHU run request after $a s, run step $b s later" ($a -ge 0 -and $b -ge 0 -and (CrI "$r.Mode") -eq 1) (CrAhuLine)
  CrSetI "${r}_Sim.People" 0
  $c = SimWait { (CrI "$r.Mode") -eq 3 } 200 0
  $d = SimWait { -not (CrB 'AHU.EXT_RUN') } 400 0
  CrCheck "T8b2 room left: unoccupied $c s later (60), run request ends $d s after that (120): total = off-delay + run-on" ((CrDelayOk $c 60) -and (CrDelayOk $d 120)) (CrAhuLine)
  CrDone }

function CrT9Freeze {
  CrBegin 'T9 pressure reset frozen while AHU01 is stopped and 5 min after it runs' 1
  CrSetI 'AHU.AOM' 0
  $a = SimWait { (CrI 'AHU.SQ_STEP') -eq 0 } 200 0
  $s0 = CrD 'PReset.Steps'; $p0 = CrF 'PReset.P_SP'
  SimSleep 300
  CrCheck 'T9a AHU01 stopped: reset frozen, no decision in 300 s (period 120), set value unchanged' ($a -ge 0 -and (CrB 'PReset.Frozen') -and (CrD 'PReset.Steps') -eq $s0 -and (CrNear (CrF 'PReset.P_SP') $p0 0.001)) (CrResetLine)
  CrSetI 'AHU.AOM' 1
  [void](SimWait { (CrI 'AHU.SQ_STEP') -eq 6 } 600 0)
  $sc0 = $sim.ScaleFactor; CrScale 5      # at scale 20 a poll 0.1 s late is 2 CPU s
  $c = SimWait { -not (CrB 'PReset.Frozen') } 500 0; $s1 = CrD 'PReset.Steps'
  CrCheck "T9b AHU01 in its run step: frozen for $c s more (300), no decision meanwhile" ((CrDelayOk $c 300) -and $s1 -eq $s0) (CrResetLine)
  $d = SimWait { (CrD 'PReset.Steps') -gt $s1 } 200 0; CrScale $sc0
  CrCheck "T9c first decision $d s after the freeze ends (period 120), no step above 4 Pa" ((CrDelayOk $d 120) -and [Math]::Abs((CrF 'PReset.LastStep')) -le 4.001) (CrResetLine)
  CrDone }

function CrResetSteps([int]$n, [int]$dir){    # waits for $n decisions; each one: direction $dir, |step| <= 4 Pa, period 120 s
  $out = @(); $ok = $true; $iv = @(); $ls = @()
  for($i = 1; $i -le $n; $i++){
    $s = CrD 'PReset.Steps'; $t = SimWait { (CrD 'PReset.Steps') -gt $s } 200 0
    $st = CrF 'PReset.LastStep'; $ls += $st; if($i -gt 1){ $iv += $t }
    if($t -lt 0 -or (CrI 'PReset.Dir') -ne $dir -or [Math]::Abs($st) -gt 4.001 -or $st * $dir -le 0){ $ok = $false }
    if($i -gt 1 -and -not (CrDelayOk $t 120)){ $ok = $false } }
  ,@($ok, ('steps ' + ($ls -join ' / ') + ' Pa, intervals ' + ($iv -join ' / ') + ' s')) }

function CrT10Rate {
  CrBegin 'T10 pressure reset: trims down on an empty floor, up with full rooms, never more than 4 Pa per step' 1
  $a = SimWait { -not (CrB 'PReset.Frozen') } 900 0
  CrSetF 'PReset.Trim' 10; CrSetF 'PReset.Respond' 10; CrSetF 'PReset.P_SP' 100
  $r1 = CrResetSteps 3 -1
  CrCheck "T10a empty floor from 100 Pa, Trim set to 10: three trims of 4 Pa (limited), one every 120 s" ($a -ge 0 -and $r1[0] -and (CrF 'Floor.Damper_Max') -lt 70) ($r1[1] + ' | ' + (CrResetLine))
  CrSetF 'PReset.Trim' 2
  $r2 = CrResetSteps 1 -1
  CrCheck 'T10b Trim back to 2: the next trim is 2 Pa' ($r2[0] -and (CrNear (CrF 'PReset.LastStep') -2 0.01)) ($r2[1] + ' | ' + (CrResetLine))
  foreach($x in @(CrPick @('CR101','CR102','CR107') 3)){ CrSetI "${x}_Sim.People" $global:CrSeats[$x]; CrSetF "${x}_Sim.RH_Add" 60 }
  CrSetF 'PReset.P_SP' 50
  $b = SimWait { (CrF 'Floor.Damper_Max') -gt 90 } 900 10
  $r3 = CrResetSteps 2 1
  CrCheck "T10c three full rooms (seats taken, humid: maximum airflow), set value from 50 Pa, Respond set to 10: dampers above 90 % after $b s, two raises of 4 Pa (limited), AHU follows" ($b -ge 0 -and $r3[0] -and (CrNear (CrF 'AHU.SP_PE1_ACT') (CrF 'PReset.P_SP') 0.1)) ($r3[1] + ' | ' + (CrResetLine) + ' | ' + (CrAhuLine))
  CrDone }

function CrT11Rogue { $r = 'CR103'; $ix = $global:CrIdx[$r]
  CrBegin 'T11 rogue zone left out of the reset: VAV box failed (Rogue_Time 120 s), and a room in sensor fault' 1
  CrSetF "$r.Ovr_Time" 0; CrSetI "$r.Mode_Ovr" 1; CrSetF "$r.Rogue_Time" 120
  $a = CrRel 305
  $m0 = CrI 'Floor.Damper_Max_Room'
  CrCheck "T11a start: CR103 occupied, the other rooms standby, CR103 (room $ix of the list) has the most open damper (room $m0)" ($a -ge 0 -and $m0 -eq $ix -and -not (CrB "$r.Rogue")) ((CrLine $r) + ' | ' + (CrResetLine))
  $global:CrV0 = CrI 'Floor.Damper_Valid'; $global:CrRogue0 = @($global:CrRooms | Where-Object { CrB "$_.Rogue" }) -join ' '
  CrSetB "${r}_Sim.VAV_Fail" $true
  $b = SimWait { CrB "$r.Alm_VAV" } 450 0; $dmp = CrF "$r.Damper"
  CrCheck "T11b box failed: airflow alarm after $b s, its damper reads above 95 % (Rogue_Damper)" ($b -ge 0 -and $dmp -gt 95) ("damper $dmp %" + $(if($dmp -lt 1){ ' (FB_RoomSim VAV_Fail reads 0 %: needed in the program, TESTS.md)' } else { '' }) + ' | ' + (CrLine $r))
  $c = SimWait { CrB "$r.Rogue" } 300 0
  CrCheck "T11c rogue zone $c s after the alarm (120 s), $(CrRigTxt $r 'dRogue' 120), named on the floor, left out of the most open damper" ((CrDelayOk $c 120) -and (CrRigOk $r 'dRogue' 120) -and (CrI 'Floor.Rogue_Room') -eq $ix -and (CrI 'Floor.Damper_Max_Room') -ne $ix) (CrResetLine)
  CrSetB "${r}_Sim.VAV_Fail" $false
  $d = SimWait { -not (CrB "$r.Rogue") -and -not (CrB "$r.Alm_VAV") } 200 0
  CrCheck "T11d box repaired: no longer rogue after $d s, counted again" ($d -ge 0 -and (CrI 'Floor.Damper_Max_Room') -eq $ix) (CrResetLine)
  CrSetB "${r}_Sim.T_Broken" $true; SimSleep 2
  CrCheck 'T11e temperature sensor of CR103 bad: rogue at once, named, its damper left out' ((CrB "$r.Rogue") -and (CrI 'Floor.Rogue_Room') -eq $ix -and (CrI 'Floor.Damper_Max_Room') -ne $ix -and (CrI 'Floor.Damper_Valid') -eq $global:CrV0 - 1) ((CrResetLine) + " | counted at the start $($global:CrV0) (rogue then: $($global:CrRogue0)) | CR103 damper " + (CrF "$r.Damper"))
  CrSetB "${r}_Sim.T_Broken" $false; SimSleep 2
  CrCheck 'T11f sensor good: counted again' (-not (CrB "$r.Rogue") -and (CrI 'Floor.Damper_Max_Room') -eq $ix) (CrResetLine)
  CrDone }

function CrT13Ovr { $r = 'CR103'
  CrBegin 'T13 mode override 1 / 2 / 3, and values outside the enumeration' 1
  $exp = @{ 1 = @(21, 24, 'Q_Occ'); 2 = @(19, 26, 'Q_Stby'); 3 = @(16, 28, 'Q_Unocc') }
  foreach($v in 1, 2, 3){
    CrSetI "$r.Mode_Ovr" $v; SimSleep 1; $e = $exp[$v]
    CrCheck "T13a override $v" ((CrI "$r.Mode") -eq $v -and (CrB "$r.Forced") -and (CrNear (CrF "$r.SP_H") $e[0] 0.01) -and (CrNear (CrF "$r.SP_C") $e[1] 0.01) -and (CrNear (CrF "$r.Q_Min") (CrF "$r.$($e[2])") 0.01) -and (CrI 'Floor.Forced') -eq 1) (CrLine $r) }
  foreach($v in 7, -1, 4){
    CrSetI "$r.Mode_Ovr" 3; SimSleep 1; CrSetI "$r.Mode_Ovr" $v; SimSleep 1
    CrCheck "T13b override value $v written: treated as auto (reads 0), mode = automatic mode 2" ((CrI "$r.Mode_Ovr") -eq 0 -and -not (CrB "$r.Forced") -and (CrI "$r.Mode") -eq 2 -and (CrI "$r.Mode_Auto") -eq 2 -and (CrI 'Floor.Forced') -eq 0) (CrLine $r) }
  CrDone }

function CrT14OvrTime { $r = 'CR103'
  CrBegin 'T14 an override ends by itself (Ovr_Time 120 s), Ovr_Time 0 = never' 2
  CrSetF "$r.Ovr_Time" 120; $tA = CrNow; CrSetI "$r.Mode_Ovr" 1; SimSleep 1
  $l = CrF "$r.Ovr_Left"
  CrCheck "T14a forced occupied with 120 s: forced, $l s left shown" ((CrI "$r.Mode") -eq 1 -and (CrB "$r.Forced") -and $l -gt 110 -and $l -le 120) (CrLine $r)
  [void](SimWait { (CrI "$r.Mode_Ovr") -eq 0 } 300 0); $a = CrSince $tA
  CrCheck "T14b override ended by itself after $a s (120), $(CrRigTxt $r 'dOvr' 120), back to unoccupied" ((CrDelayOk $a 120) -and (CrRigOk $r 'dOvr' 120) -and (CrI "$r.Mode") -eq 3 -and -not (CrB "$r.Forced")) (CrLine $r)
  CrSetF "$r.Ovr_Time" 0; CrSetI "$r.Mode_Ovr" 2; SimSleep 300
  CrCheck 'T14c Ovr_Time 0: still forced standby after 300 s, no time left shown' ((CrI "$r.Mode") -eq 2 -and (CrB "$r.Forced") -and (CrI "$r.Mode_Ovr") -eq 2 -and (CrF "$r.Ovr_Left") -eq 0) (CrLine $r)
  CrDone }

function CrT15aCond { $r = 'CR103'
  CrBegin 'T15 condensation guard (part a): dew point, on after 60 s, hysteresis 0.5 K' 1
  $global:CrT15 = $true
  CrSetF "$r.Ovr_Time" 0; CrSetI "$r.Mode_Ovr" 1; CrSetF "$r.HV_Man" -1; CrSetF "$r.CV_Man" -1
  $g = (CrGainFor $r 22.5) + 1500; CrSetF "${r}_Sim.Gain_W" $g
  $a = SimWait { (CrF "$r.CV") -gt 20 } 1200 30
  $tt = CrF "$r.T"; $rh = CrF "$r.RH"; $dp = CrF "$r.DewPoint"; $calc = [Math]::Round((CrMagnus $tt $rh), 2)
  CrCheck "T15a1 cooling (extra heat $g W) after $a s; dew point $dp degC = Magnus($tt degC, $rh %RH) $calc" ($a -ge 0 -and (CrNear $dp $calc 0.2) -and -not (CrB "$r.Cond_On")) (CrLine $r)
  $dp = CrF "$r.DewPoint"; CrSetF "$r.CW_Flow" ($dp + 1.5); $tA = CrNow
  [void](SimWait { CrB "$r.Cond_On" } 120 0); $b = CrSince $tA
  # CHANGED: the alarm is asserted together with the wanted cooling it holds back
  CrCheck ("T15a2 chilled water {0:N1} degC (dew point + 1.5 K): guard on after $b s (60), $(CrRigTxt $r 'dCondOn' 60), cooling valve shut; cooling wanted (Cool_Want, T above SP_C) so the alarm is on" -f ($dp + 1.5)) ((CrDelayOk $b 60) -and (CrRigOk $r 'dCondOn' 60) -and (CrF "$r.CV") -le 0.5 -and (CrB "$r.Cool_Want") -and (CrB "$r.Cond_Act") -and (CrB "$r.Alm_Cond")) (CrLine $r)
  $dp = CrF "$r.DewPoint"; CrSetF "$r.CW_Flow" ($dp + 2.3)
  $c = SimWait { -not (CrB "$r.Cond_On") } 90 0
  CrCheck ("T15a3 chilled water at dew point + 2.3 K (inside the 0.5 K hysteresis): guard stays on 90 s") ($c -lt 0) (CrLine $r)
  # until part b runs the dew point goes on moving: chilled water well inside the risk, so that the guard stays on
  CrSetF "$r.CW_Flow" ((CrF "$r.DewPoint") + 1.0)
  'next: CrT15bCond' }
function CrT15bCond { $r = 'CR103'
  if(-not $global:CrT15){ return (CrCheck 'T15b' $false 'run CrT15aCond first') }
  'TEST T15 part b: 10 min on with the room too warm, off at the loop pace, safe side, manual'
  $dp = CrF "$r.DewPoint"; CrSetF "$r.CW_Flow" ($dp + 1.0)
  [void](SimWait { CrB "$r.Cond_On" } 120 1)                 # off between the two calls: 60 s until it is on again
  CrTrackReset
  [void](SimWait { CrTrack "$r.CV"; $false } 600 0)
  CrCheck ("T15b1 guard on for 10 min, room above its cooling set value: cooling valve stayed shut (highest {0:N1} %), the loop tracks 0 (CV_Auto {1:N1})" -f $global:CrHi, (CrF "$r.CV_Auto")) ((CrB "$r.Cond_On") -and $global:CrHi -le 0.5 -and (CrF "$r.T") -gt (CrF "$r.SP_C") -and (CrF "$r.CV_Auto") -le 0.5) (CrLine $r)
  $dp = CrF "$r.DewPoint"; CrSetF "$r.CW_Flow" ($dp + 3.5); $tA = CrNow
  CrStepReset
  [void](SimWait { CrStepTrack "$r.CV"; -not (CrB "$r.Cond_On") } 120 0); $b = CrSince $tA
  CrStepReset
  [void](SimWait { CrStepTrack "$r.CV"; $false } 60 0)
  CrCheck ("T15b2 chilled water at dew point + 3.5 K: guard off after $b s (60), cooling opens from {0:N1} % at the loop pace, largest step {1:N2} % (max 10), {2:N1} % after 60 s; $(CrRigTxt $r 'dCondOff' 60)" -f $global:CrFirst, $global:CrStep, $global:CrPrev) ((CrDelayOk $b 60) -and (CrRigOk $r 'dCondOff' 60) -and $global:CrFirst -le 10 -and $global:CrStep -le 10 -and $global:CrPrev -gt 0.5) (CrLine $r)
  # the guard follows the debounced fault, not the raw bad flag
  $fd = CrF "$r.T_FaultDelay"
  CrSetB "${r}_Sim.T_Broken" $true
  $c = SimWait { CrB "$r.Cond_On" } 20 0
  # CHANGED: guard on with the fault (safe side), but NO condensation alarm: the guard is on only
  # because T is bad, which is the sensor fault's alarm
  CrCheck "T15b3 temperature bad: guard on $c s later (with the debounced fault, $(CrRigTxt $r 'dTFault' $fd)), cooling shut, no condensation alarm on top of the sensor fault" ($c -ge $fd - 0.5 -and $c -le $fd + 1.0 -and (CrRigOk $r 'dTFault' $fd) -and (CrB "$r.T_Fault") -and (CrF "$r.CV") -le 0.5 -and -not (CrB "$r.Alm_Cond")) (CrLine $r)
  CrSetB "${r}_Sim.T_Broken" $false; CrSetF "${r}_Sim.Gain_W" 0; CrSetF "$r.HV_Man" 0; CrSetF "$r.CV_Man" 50; SimSleep 1
  $dp = CrF "$r.DewPoint"; CrSetF "$r.CW_Flow" ($dp + 1.0)
  [void](SimWait { CrB "$r.Cond_Risk" } 120 0)
  CrCheck 'T15b4 cooling forced to 50 % by hand (heating 0 by hand): the guard (real risk) still shuts it, Cond_Act shows the held request, condensation alarm on (a wanted cooling held back)' ((CrF "$r.CV") -le 0.5 -and (CrB "$r.Cond_Act") -and (CrB "$r.Alm_Cond")) (CrLine $r)
  $global:CrT15 = $false
  CrDone }

# a real condensation risk with no cooling wanted is an indication (Cond_On), not an alarm;
# cooling forced by hand into it is a wanted cooling held back: the alarm
function CrT15cCondNoReq { $r = 'CR103'
  CrBegin 'T15c condensation risk without a cooling request: guard on as an indication, no alarm; manual cooling: alarm' 1
  CrSetF "$r.Ovr_Time" 0; CrSetI "$r.Mode_Ovr" 1; CrSetF "$r.HV_Man" -1; CrSetF "$r.CV_Man" -1; CrSetF "${r}_Sim.Gain_W" 0
  $a = SimWait { (CrF "$r.T") -lt (CrF "$r.SP_C") - 1 -and (CrF "$r.CV") -le 0.5 -and -not (CrB "$r.Cond_On") } 900 30
  $dp = CrF "$r.DewPoint"
  CrCheck "T15c1 heating side (T below SP_C - 1, cooling shut), guard off, after $a s; dew point $dp degC" ($a -ge 0 -and -not (CrB "$r.Cool_Want")) (CrLine $r)
  CrSetF "$r.CW_Flow" ($dp + 1.0)
  $b = SimWait { CrB "$r.Cond_Risk" } 120 0
  $global:CrX = 0; [void](SimWait { if((CrB "$r.Alm_Cond") -or (CrB "$r.Cool_Want")){ $global:CrX++ }; $false } 60 0)
  CrCheck "T15c2 chilled water at dew point + 1 K: guard on after $b s ($(CrRigTxt $r 'dCondOn' 60)), no cooling wanted: NO condensation alarm for 60 s (readings with the alarm or a wanted cooling: $global:CrX)" ($b -ge 0 -and (CrRigOk $r 'dCondOn' 60) -and (CrB "$r.Cond_On") -and $global:CrX -eq 0 -and -not (CrB "$r.Alm_Cond") -and -not (CrB "$r.Cond_Act")) (CrLine $r)
  CrSetF "$r.HV_Man" 0; CrSetF "$r.CV_Man" 50; SimSleep 2
  CrCheck 'T15c3 cooling forced to 50 % by hand: held shut by the guard, Cond_Act and the condensation alarm on' ((CrF "$r.CV") -le 0.5 -and (CrB "$r.Cool_Want") -and (CrB "$r.Cond_Act") -and (CrB "$r.Alm_Cond")) (CrLine $r)
  CrSetF "$r.CV_Man" -1; CrSetF "$r.HV_Man" -1; SimSleep 2
  CrCheck 'T15c4 manual cooling off again (room on the heating side): alarm gone, guard still on as an indication' (-not (CrB "$r.Alm_Cond") -and (CrB "$r.Cond_On")) (CrLine $r)
  CrDone }

function CrT16Offset { $r = 'CR103'
  CrBegin 'T16 operator offset +-3 K, not in unoccupied' 1
  CrSetF "$r.Ovr_Time" 0; CrSetI "$r.Mode_Ovr" 1; CrSetF "$r.Offset" 2; SimSleep 1
  CrCheck 'T16a offset +2: set values 23 / 26' ((CrNear (CrF "$r.SP_H") 23 0.01) -and (CrNear (CrF "$r.SP_C") 26 0.01)) (CrLine $r)
  $a = SimWait { [Math]::Abs((CrF "$r.T") - 23) -lt 0.5 } 1500 60
  CrCheck "T16b the room follows to 23 degC after $a s" ($a -ge 0) (CrLine $r)
  CrSetF "$r.Offset" 5; SimSleep 1
  CrCheck 'T16c offset 5 written: limited to 3, set values 24 / 27' ((CrNear (CrF "$r.Offset") 3 0.01) -and (CrNear (CrF "$r.SP_H") 24 0.01) -and (CrNear (CrF "$r.SP_C") 27 0.01)) (CrLine $r)
  CrSetF "$r.Offset" -5; SimSleep 1
  CrCheck 'T16d offset -5 written: limited to -3, set values 18 / 21' ((CrNear (CrF "$r.Offset") -3 0.01) -and (CrNear (CrF "$r.SP_H") 18 0.01) -and (CrNear (CrF "$r.SP_C") 21 0.01)) (CrLine $r)
  CrSetI "$r.Mode_Ovr" 3; SimSleep 1
  CrCheck 'T16e unoccupied: offset not used, set values 16 / 28' ((CrNear (CrF "$r.SP_H") 16 0.01) -and (CrNear (CrF "$r.SP_C") 28 0.01)) (CrLine $r)
  CrDone }

function CrT17Assist { $r = 'CR103'
  CrBegin 'T17 cooling assist: airflow rises with the cooling valve above 80 %' 1
  CrSetF "$r.Ovr_Time" 0; CrSetI "$r.Mode_Ovr" 1; CrSetF "$r.HV_Man" 0
  $qn = CrF "$r.Q_Occ"; $qx = CrF "$r.Q_Max"
  CrSetF "$r.CV_Man" 90; SimSleep 2; $want = $qn + ($qx - $qn) * 0.5
  CrCheck ("T17a cooling 90 % by hand (heating 0 by hand): cooling demand {0:N1} l/s = minimum + half the span {1:N1}, airflow set value follows" -f (CrF "$r.Dem_Cool"), $want) ((CrNear (CrF "$r.CV") 90 0.01) -and (CrNear (CrF "$r.Dem_Cool") $want 0.5) -and (CrF "$r.VAV_SP") -ge $want - 0.5) (CrLine $r)
  CrSetF "$r.CV_Man" 70; SimSleep 2
  CrCheck 'T17b cooling 70 % (below 80): no cooling demand above the minimum' (CrNear (CrF "$r.Dem_Cool") $qn 0.5) (CrLine $r)
  CrSetF "$r.CV_Man" -1; CrSetF "$r.HV_Man" -1; CrSetF "${r}_Sim.Gain_W" 3500
  $a = SimWait { $cv = CrF "$r.CV"; $cv -ge 85 -and (CrF "$r.Dem_Cool") -ge $qn + 10 -and (CrF "$r.VAV_SP") -ge (CrF "$r.Dem_Cool") - 0.5 } 1500 30
  $cv = CrF "$r.CV"; $want = $qn + ($qx - $qn) * [Math]::Min(1.0, ($cv - 80) / 20)
  CrCheck ("T17c automatic, extra heat 3500 W: cooling {0:N1} %, cooling demand {1:N1} l/s (ramp {2:N1}) drives the airflow, after $a s" -f $cv, (CrF "$r.Dem_Cool"), $want) ($a -ge 0 -and (CrNear (CrF "$r.Dem_Cool") $want 1.5)) (CrLine $r)
  CrDone }

function CrT18RH { $r = 'CR103'
  CrBegin 'T18 RH demand: airflow rises from RH 60 %RH to 70 %RH' 1
  CrSetF "$r.Ovr_Time" 0; CrSetI "$r.Mode_Ovr" 1
  # the test before may have left a cold room (heating waits Chg_Delay after cooling), and a cold room has a high RH
  [void](SimWait { [Math]::Abs((CrF "$r.T") - (CrF "$r.SP_H")) -lt 0.5 } 1200 60)
  $qn = CrF "$r.Q_Occ"; $qx = CrF "$r.Q_Max"
  CrCheck "T18a dry room (RH $(CrF "$r.RH")): RH demand = minimum" ((CrF "$r.RH") -lt 59 -and (CrNear (CrF "$r.Dem_RH") $qn 0.5)) (CrLine $r)
  CrSetF "${r}_Sim.RH_Add" 30
  $a = SimWait { (CrF "$r.RH") -gt 62 } 1500 0
  $rh = CrF "$r.RH"; $want = $qn + ($qx - $qn) * [Math]::Min(1.0, ($rh - 60) / 10)
  CrCheck ("T18b RH $rh %RH after $a s: RH demand {0:N1} l/s (ramp {1:N1}), airflow set value at least that" -f (CrF "$r.Dem_RH"), $want) ($a -ge 0 -and (CrNear (CrF "$r.Dem_RH") $want 1.5) -and (CrF "$r.VAV_SP") -ge (CrF "$r.Dem_RH") - 0.5) (CrLine $r)
  $b = SimWait { [Math]::Abs((CrF "$r.Flow") - (CrF "$r.VAV_SP")) -le 0.1 * (CrF "$r.VAV_SP") } 120 10
  CrCheck "T18c airflow follows ($b s)" ($b -ge 0) (CrLine $r)
  CrDone }

function CrHolToday([int]$md){            # clears the holiday entries that contain today (start state)
  for($i = 1; $i -le 10; $i++){ $m1 = CrI "Sched.Hol[$i].M1"
    if($m1 -gt 0){ $a1 = $m1 * 100 + (CrI "Sched.Hol[$i].D1"); $a2 = (CrI "Sched.Hol[$i].M2") * 100 + (CrI "Sched.Hol[$i].D2")
      if(($a1 -le $a2 -and $md -ge $a1 -and $md -le $a2) -or ($a1 -gt $a2 -and ($md -ge $a1 -or $md -le $a2))){ CrSetI "Sched.Hol[$i].M1" 0 } } } }
function CrHolSet([int]$m1, [int]$d1, [int]$m2, [int]$d2){ CrSetI 'Sched.Hol[10].D1' $d1; CrSetI 'Sched.Hol[10].M2' $m2; CrSetI 'Sched.Hol[10].D2' $d2; CrSetI 'Sched.Hol[10].M1' $m1; SimSleep 2 }
function CrSchedLine { 'sched {0:D2}-{1:D2} wday {2} {3:D2}:{4:D2} in use {5} (table {6}) holiday {7}' -f (CrI 'Sched.Month'), (CrI 'Sched.Day'), (CrI 'Sched.WDay'), (CrI 'Sched.Hour'), (CrI 'Sched.Minute'), (CrB 'Sched.InUse'), (CrB 'Sched.Auto_InUse'), (CrB 'Sched.Holiday') }

function CrT19Holiday { $r = 'CR103'
  CrBegin 'T19 holiday calendar: an entry for today closes the building, removed it opens again' 0
  $wd = CrI 'Sched.WDay'; $mo = CrI 'Sched.Month'; $dy = CrI 'Sched.Day'
  CrSetB "Sched.Week[$wd].On" $true; CrSetI "Sched.Week[$wd].OnMin" 0; CrSetI "Sched.Week[$wd].OffMin" 1440
  CrHolToday ($mo * 100 + $dy); CrSetI 'Sched.Hol[10].M1' 0; SimSleep 2
  CrCheck 'T19a start: today in use all day by the week table, no holiday entry for today, room standby' ((CrB 'Sched.InUse') -and -not (CrB 'Sched.Holiday') -and (CrI "$r.Mode") -eq 2) (CrSchedLine)
  CrHolSet $mo $dy $mo $dy
  CrCheck "T19b holiday entry $mo/$dy - ${mo}/${dy}, holiday, not in use, room unoccupied, floor not in use" ((CrB 'Sched.Holiday') -and -not (CrB 'Sched.Auto_InUse') -and -not (CrB 'Sched.InUse') -and (CrI "$r.Mode") -eq 3 -and -not (CrB 'Floor.InUse')) (CrSchedLine)
  CrHolSet $mo 1 $mo 31
  CrCheck "T19c range $mo/1 - $mo/31: holiday" (CrB 'Sched.Holiday') (CrSchedLine)
  if($mo -lt 12){ CrHolSet ($mo + 1) 1 $mo 31; $w = "$($mo + 1)/1 - $mo/31" } else { CrHolSet 12 $dy 1 1; $w = "12/$dy - 1/1" }
  CrCheck "T19d range over the year end ${w}, holiday" (CrB 'Sched.Holiday') (CrSchedLine)
  $om = ($mo % 12) + 1; CrHolSet $om 1 $om 28
  CrCheck "T19e range in another month ($om/1 - $om/28): no holiday, in use" (-not (CrB 'Sched.Holiday') -and (CrB 'Sched.InUse')) (CrSchedLine)
  # an empty list, and ranges over a month end (one with today, one without)
  for($i = 1; $i -le 10; $i++){ CrSetI "Sched.Hol[$i].M1" 0 }; SimSleep 2
  CrCheck 'T19f holiday list empty (M1 = 0 in all 10 entries): no holiday, in use, room standby' (-not (CrB 'Sched.Holiday') -and (CrB 'Sched.InUse') -and (CrI "$r.Mode") -eq 2) (CrSchedLine)
  $pm = $(if($mo -eq 1){ 12 } else { $mo - 1 }); CrHolSet $pm 20 $mo $dy
  CrCheck "T19g range over a month end that ends today ($pm/20 - $mo/$dy): holiday, not in use" ((CrB 'Sched.Holiday') -and -not (CrB 'Sched.InUse')) (CrSchedLine)
  $nm = ($mo % 12) + 1; $nn = ($nm % 12) + 1; CrHolSet $nm 25 $nn 5
  CrCheck "T19h range over a month end ahead of today ($nm/25 - $nn/5): no holiday, in use" (-not (CrB 'Sched.Holiday') -and (CrB 'Sched.InUse')) (CrSchedLine)
  CrHolSet $mo $dy $mo $dy; CrSetI 'Sched.Hol[10].M1' 0; SimSleep 2
  CrCheck 'T19i entry removed: no holiday, in use again, room standby' (-not (CrB 'Sched.Holiday') -and (CrB 'Sched.InUse') -and (CrI "$r.Mode") -eq 2) (CrSchedLine)
  CrDone }

# a crowded room is a crowded room, not a faulted sensor. 3 x 8 seats for 2 h, at scale 20 over three calls.
function CrCrowdTrack([string]$r){
  if((CrF "$r.VAV_SP") -lt (CrF "$r.Q_Max") - 0.5){ $global:CrCrowd.LowAir++ }
  if(CrB "$r.CO2_Bad"){ $global:CrCrowd.Bad++ }
  if(CrB "$r.Alm_Sensor"){ $global:CrCrowd.Sens++ }
  if((CrI 'Floor.CO2_Count') -lt $global:CrCrowd.Count0){ $global:CrCrowd.Out++ }
  if($global:CrCrowd.Alm -and -not (CrB "$r.Alm_CO2")){ $global:CrCrowd.AlmLost++ }
  if(CrB "$r.Alm_CO2"){ $global:CrCrowd.Alm = $true }
  $global:CrCrowd.N++ }
function CrT20aCrowd { $r = 'CR103'
  CrBegin 'T20 crowded room: 24 people in 8 seats for 2 h: maximum airflow, CO2 alarm, no sensor fault (part a)' 1
  # at scale 20: scale 50 puts this CPU (AHU01 + floor) into STOP within seconds (cycle time), seen 2026-12-09
  try {
    $c0 = CrI 'Floor.CO2_Count'
    CrSetI "${r}_Sim.People" 24
    $a = SimWait { (CrF "$r.VAV_SP") -ge (CrF "$r.Q_Max") - 0.5 -and (CrF "$r.CO2") -gt (CrF "$r.CO2_Lim") } 1200 0
    CrCheck "T20a1 CO2 above its limit and maximum airflow after $a s" ($a -ge 0) (CrLine $r)
    $global:CrCrowdDone = $false; $global:CrCrowd = @{ LowAir = 0; Bad = 0; Sens = 0; Out = 0; Alm = $false; AlmLost = 0; N = 0; Count0 = $c0; Start = (CrNow) }
    [void](SimWait { CrCrowdTrack $r; $false } 2000 0)
    CrCheck ("T20a2 crowded for {0:N0} s: readings below maximum airflow {1}, CO2 bad {2}, sensor alarm {3}, CO2 left out of the floor {4} (of {5} readings)" -f (CrSince $global:CrCrowd.Start), $global:CrCrowd.LowAir, $global:CrCrowd.Bad, $global:CrCrowd.Sens, $global:CrCrowd.Out, $global:CrCrowd.N) ($global:CrCrowd.LowAir -eq 0 -and $global:CrCrowd.Bad -eq 0 -and $global:CrCrowd.Sens -eq 0 -and $global:CrCrowd.Out -eq 0 -and (CrB "$r.Alm_CO2")) (CrLine $r)
  } finally { }
  'next: CrT20bCrowd (twice)' }
function CrT20bCrowd { $r = 'CR103'
  if($null -eq $global:CrCrowd){ if($global:CrCrowdDone){ return 'T20 already finished: nothing to do' }; return (CrCheck 'T20b' $false 'run CrT20aCrowd first') }
  'TEST T20 part b: on to 2 h (at most 2400 CPU s per call)'
  $left = 7200 - (CrSince $global:CrCrowd.Start)
  [void](SimWait { CrCrowdTrack $r; $false } ([Math]::Max(10, [Math]::Min(2400, $left))) 0)
  if(7200 - (CrSince $global:CrCrowd.Start) -gt 10){ return ('crowded for {0:N0} s so far, next: CrT20bCrowd again' -f (CrSince $global:CrCrowd.Start)) }
  CrCheck ("T20b crowded for {0:N0} s in all (7200): below maximum airflow {1}, CO2 bad {2}, flat warning {3} (a warning only), sensor alarm {4}, left out of the floor {5}, CO2 alarm on {6} and never lost ({7})" -f (CrSince $global:CrCrowd.Start), $global:CrCrowd.LowAir, $global:CrCrowd.Bad, (CrB "$r.CO2_Flat"), $global:CrCrowd.Sens, $global:CrCrowd.Out, (CrB "$r.Alm_CO2"), $global:CrCrowd.AlmLost) ((CrSince $global:CrCrowd.Start) -ge 7190 -and $global:CrCrowd.LowAir -eq 0 -and $global:CrCrowd.Bad -eq 0 -and $global:CrCrowd.Sens -eq 0 -and $global:CrCrowd.Out -eq 0 -and $global:CrCrowd.AlmLost -eq 0 -and (CrB "$r.Alm_CO2")) (CrLine $r)
  $global:CrCrowd = $null; $global:CrCrowdDone = $true
  CrDone }

# a sensor FAULT only from status, range, not-a-number; a flat line is a maintenance WARNING, judged only
# while occupied (bands Flat_BandT / C / H, Flat_Time 8 h). Steady 2 h in standby -> nothing; status bad
# 10 s -> fault; frozen while occupied -> warning only, valves and airflow unchanged.
function CrFlatTrack([string]$r){ $h = $global:CrFl
  if(CrB "$r.CO2_Bad"){ $h.Bad++ }; if(CrB "$r.Alm_Sensor"){ $h.Sens++ }; if(CrB "$r.T_Fault"){ $h.Fault++ }
  if((CrI 'Floor.CO2_Count') -lt $h.Count0){ $h.Out++ }
  if(-not (CrNear (CrF "$r.VAV_SP") $h.Q0 0.5)){ $h.Air++ }
  $hv = CrF "$r.HV"; if($hv -lt $h.HvLo){ $h.HvLo = $hv }; if($hv -gt $h.HvHi){ $h.HvHi = $hv }
  if(-not (CrNear $hv (CrF "$r.HV_Auto") 0.5)){ $h.HvOff++ }
  $h.N++ }
function CrT21aFlat { $r = 'CR103'
  CrBegin 'T21a CO2 frozen while OCCUPIED: flat-line WARNING after Flat_Time (shortened from 28800 to 600 s), no fault, airflow and valves unchanged' 1
  # T and RH bands 0.01 for this test: the model's T / RH always move that much, so only the frozen CO2 can warn
  CrSetF "$r.Flat_Time" 600; CrSetF "$r.Flat_BandT" 0.01; CrSetF "$r.Flat_BandH" 0.01
  CrSetF "$r.Ovr_Time" 0; CrSetI "$r.Mode_Ovr" 1; CrSetF "$r.HV_Man" -1; CrSetF "$r.CV_Man" -1
  # from a cold room (17 degC) it is within 0.2 K for good after 930 to 1160 s: 1200 s was too tight
  $a = SimWait { (CrF "$r.HV") -gt 2 -and [Math]::Abs((CrF "$r.T") - (CrF "$r.SP_H")) -lt 0.2 } 1800 60
  CrCheck "T21a1 forced occupied, T within 0.2 K of the heating set value for 60 s after $a s, no flat warning yet" ($a -ge 0 -and (CrI "$r.Mode") -eq 1 -and -not (CrB "$r.Warn_Flat")) (CrLine $r)
  $hv0 = CrF "$r.HV"; $cv0 = CrF "$r.CV"; $q0 = CrF "$r.VAV_SP"; $n0 = CrI 'Floor.CO2_Count'
  $global:CrFl = @{ Bad = 0; Sens = 0; Fault = 0; Out = 0; Air = 0; HvOff = 0; HvLo = $hv0; HvHi = $hv0; N = 0; Count0 = $n0; Q0 = $q0 }
  $v = [Math]::Round((CrF "$r.CO2") + 5, 0); CrSetF "${r}_Sim.CO2_Fix" $v; $tA = CrNow
  [void](SimWait { CrFlatTrack $r; CrB "$r.CO2_Flat" } 900 0); $b = CrSince $tA
  $h = $global:CrFl
  CrCheck "T21a2 CO2 frozen at $v ppm while occupied: CO2_Flat and Warn_Flat after $b s (Flat_Time 600), not before; NOT CO2_Bad, no sensor alarm, not rogue (readings with CO2_Bad $($h.Bad), sensor alarm $($h.Sens) of $($h.N))" ((CrDelayOk $b 600) -and (CrB "$r.CO2_Flat") -and (CrB "$r.Warn_Flat") -and -not (CrB "$r.CO2_Bad") -and -not (CrB "$r.Sens_Bad") -and -not (CrB "$r.Rogue") -and -not (CrB "$r.Alm_Sensor") -and $h.Bad -eq 0 -and $h.Sens -eq 0) (CrLine $r)
  $q = CrF "$r.VAV_SP"; $hv = CrF "$r.HV"; $cv = CrF "$r.CV"; $n1 = CrI 'Floor.CO2_Count'
  CrCheck ("T21a3 warning only: airflow {0:N1} -> {1:N1} l/s (readings off by more than 0.5: {2}), CO2 demand {3:N1} = Q_Occ {4:N1} (no fallback), HV {5:N1} -> {6:N1} % (range {7:N1}..{8:N1}: the heating loop at work) and equal to its own loop output HV_Auto in every reading (off by more than 0.5: {14}), CV {9:N1} -> {10:N1} %, no safe positions; still in the floor CO2 ({11} -> {12}, readings with fewer: {13})" -f $q0, $q, $h.Air, (CrF "$r.Dem_CO2"), (CrF "$r.Q_Occ"), $hv0, $hv, $h.HvLo, $h.HvHi, $cv0, $cv, $n0, $n1, $h.Out, $h.HvOff) ($h.Air -eq 0 -and (CrNear (CrF "$r.Dem_CO2") (CrF "$r.Q_Occ") 0.5) -and $h.HvOff -eq 0 -and [Math]::Abs($cv - $cv0) -le 2 -and $h.Fault -eq 0 -and $n1 -ge $n0 -and $h.Out -eq 0) (CrLine $r)
  CrSetF "${r}_Sim.CO2_Fix" ($v + 0.5); SimSleep 5; $half = CrB "$r.CO2_Flat"
  CrSetF "${r}_Sim.CO2_Fix" ($v + 1.0)
  $c = SimWait { -not (CrB "$r.CO2_Flat") } 10 0
  CrCheck "T21a4 the value moves half a band (0.5 ppm): still flat ($half); one band (1 ppm, Flat_BandC): warning cleared after $c s" ($half -and $c -ge 0 -and $c -le 3 -and -not (CrB "$r.Warn_Flat")) (CrLine $r)
  CrDone }

function CrT21bTrack { $h = $global:CrT21b; $r = $h.R
  if(CrB "$r.Sens_Bad"){ $h.Bad++ }; if((CrB "$r.T_Fault") -or (CrB "$r.RH_Fault")){ $h.Fault++ }
  if(CrB "$r.Warn_Flat"){ $h.Warn++ }; if(CrB "$r.Alm_Sensor"){ $h.Alm++ }; if((CrI "$r.Mode") -ne 2){ $h.Mode++ }
  $h.N++ }
function CrT21bFlat { $r = 'CR103'
  CrBegin 'T21b T, RH and CO2 steady for 2 h in STANDBY: no fault, no warning (part 1; Flat_Time shortened to 600 s: a check that judged standby would warn within 10 min)' 1
  CrSetF "$r.Flat_Time" 600
  $tv = [Math]::Round([Math]::Max(19.5, [Math]::Min(25.5, (CrF "$r.T"))), 1); $hv = [Math]::Round((CrF "$r.RH"), 1); $cv = [Math]::Round((CrF "$r.CO2"), 0)
  CrSetF "${r}_Sim.T_Fix" $tv; CrSetF "${r}_Sim.RH_Fix" $hv; CrSetF "${r}_Sim.CO2_Fix" $cv; SimSleep 2
  CrCheck "T21b1 standby, values held by the model at $tv degC / $hv %RH / $cv ppm (T_Fix, RH_Fix, CO2_Fix)" ((CrI "$r.Mode") -eq 2 -and (CrNear (CrF "$r.T") $tv 0.01) -and (CrNear (CrF "$r.RH") $hv 0.01) -and (CrNear (CrF "$r.CO2") $cv 0.5)) (CrLine $r)
  $global:CrT21bDone = $false
  $global:CrT21b = @{ R = $r; Bad = 0; Fault = 0; Warn = 0; Alm = 0; Mode = 0; N = 0; Start = (CrNow) }
  [void](CrLongRun $global:CrT21b { CrT21bTrack } 7200)
  'steady for {0:N0} s so far, next: CrT21bFlatOn' -f (CrSince $global:CrT21b.Start) }
function CrT21bFlatOn {
  if($null -eq $global:CrT21b){ if($global:CrT21bDone){ return 'T21b already finished: nothing to do' }; return (CrCheck 'T21b' $false 'run CrT21bFlat first') }
  $h = $global:CrT21b; $r = $h.R
  'TEST T21b part 2: on to 2 h (at most about 2400 CPU s per call)'
  if(-not (CrLongRun $h { CrT21bTrack } 7200)){ return ('steady for {0:N0} s so far, next: CrT21bFlatOn again' -f (CrSince $h.Start)) }
  CrCheck ("T21b2 steady for {0:N0} s in standby (7200): readings with a sensor fault {1}, T or RH fault {2}, flat warning {3}, sensor alarm {4}, not standby {5} (of {6})" -f (CrSince $h.Start), $h.Bad, $h.Fault, $h.Warn, $h.Alm, $h.Mode, $h.N) ((CrSince $h.Start) -ge 7190 -and $h.N -gt 0 -and $h.Bad -eq 0 -and $h.Fault -eq 0 -and $h.Warn -eq 0 -and $h.Alm -eq 0 -and $h.Mode -eq 0) (CrLine $r)
  $global:CrT21b = $null; $global:CrT21bDone = $true
  CrDone }

function CrT21cStatus { $r = 'CR103'
  CrBegin 'T21c status bad for 10 s: a fault after T_FaultDelay (5 s), cleared with the status; RH and CO2 status too' 1
  $free = @(CrFreeBad $r)
  if($free -notcontains 'T'){ (CrCheck 'T21c' $false "$r T is bound with a status ($($global:CrBind[$r]['T'])): its T_BadIn is not free for a test"); CrDone; return }
  $fd = CrF "$r.T_FaultDelay"; $tv = CrF "$r.T"
  CrSetB "$r.T_BadIn" $true; $tA = CrNow
  $tb = SimWait { CrB "$r.T_Bad" } 5 0
  $a = SimWait { CrB "$r.T_Fault" } 20 0; $a = [Math]::Round($a + $tb, 1)
  CrCheck "T21c1 temperature status bad (value $tv degC, in range): T_Bad after $tb s, safe positions $a s after the status (T_FaultDelay $fd), HV at its fault position, CV shut; $(CrRigTxt $r 'dTFault' $fd)" ($tb -ge 0 -and $tb -le 1.5 -and (CrDelayOk $a $fd) -and (CrRigOk $r 'dTFault' $fd) -and (CrNear (CrF "$r.HV") (CrF "$r.HV_FaultPos") 0.01) -and (CrF "$r.CV") -le 0.5) (CrLine $r)
  $w = 10 - (CrSince $tA); if($w -gt 0){ SimSleep $w }
  $al = CrB "$r.Alm_Sensor"; $held = CrSince $tA
  CrSetB "$r.T_BadIn" $false
  $b = SimWait { -not (CrB "$r.T_Fault") -and -not (CrB "$r.T_Bad") } 10 0
  CrCheck "T21c2 status good again after $held s: fault cleared after $b s; no sensor alarm (10 s < Sens_AlmDelay 30)" ($b -ge 0 -and $b -le 2 -and -not $al -and -not (CrB "$r.Alm_Sensor")) (CrLine $r)
  if($free -contains 'RH'){
    $g = SimWait { -not (CrB "$r.Cond_On") } 90 0     # the guard the temperature fault turned on: off-delay first
    CrSetB "$r.RH_BadIn" $true
    $c = SimWait { CrB "$r.RH_Fault" } 20 0
    CrCheck "T21c3 guard off ($g s after the temperature fault), then RH status bad: RH_Fault after $c s (T_FaultDelay $fd), condensation guard on with it (safe side), RH demand at the fallback, no valve safe positions (T good); $(CrRigTxt $r 'dRHFault' $fd); no condensation alarm" ($g -ge 0 -and (CrDelayOk $c $fd) -and (CrRigOk $r 'dRHFault' $fd) -and -not (CrB "$r.Alm_Cond") -and (CrB "$r.RH_Bad") -and (CrB "$r.Cond_On") -and -not (CrB "$r.T_Fault") -and (CrNear (CrF "$r.Dem_RH") (CrF "$r.Q_Min") 0.5)) (CrLine $r)
    CrCheck "T21c3b no dew point while RH is faulted: DewPoint_Valid $(CrB "$r.DewPoint_Valid"), DewPoint $(CrF "$r.DewPoint") (the page shows 'dew point: no value')" (-not (CrB "$r.DewPoint_Valid")) (CrLine $r)
    SimSleep 4
    CrSetB "$r.RH_BadIn" $false; $tB = CrNow
    $d = SimWait { -not (CrB "$r.RH_Fault") } 5 0
    [void](SimWait { -not (CrB "$r.Cond_On") } 120 0); $e = CrSince $tB
    CrCheck "T21c4 RH status good: RH_Fault cleared after $d s, guard off $e s later (Cond_Delay 60, dew point $(CrF "$r.DewPoint") degC from the last good T / RH)" ($d -ge 0 -and $d -le 2 -and (CrDelayOk $e 60) -and -not (CrB "$r.Cond_On") -and (CrB "$r.DewPoint_Valid")) (CrLine $r) }
  else { 'INFO T21c3/4 not run: RH of ' + $r + ' is bound with a status (' + $global:CrBind[$r]['RH'] + ')' }
  if($free -contains 'CO2'){
    $c0 = CrI 'Floor.CO2_Count'
    CrSetB "$r.CO2_BadIn" $true; SimSleep 2; $c1 = CrI 'Floor.CO2_Count'
    CrCheck "T21c5 CO2 status bad: CO2_Bad at once, CO2 demand at the fallback (Q_Min of standby), left out of the floor CO2 ($c0 -> $c1)" ((CrB "$r.CO2_Bad") -and (CrNear (CrF "$r.Dem_CO2") (CrF "$r.Q_Min") 0.5) -and $c1 -eq $c0 - 1) (CrLine $r)
    CrSetB "$r.CO2_BadIn" $false; SimSleep 2; $c2 = CrI 'Floor.CO2_Count'
    CrCheck "T21c6 CO2 status good: CO2_Bad cleared, counted again ($c2)" (-not (CrB "$r.CO2_Bad") -and $c2 -eq $c0) (CrLine $r) }
  else { 'INFO T21c5/6 not run: CO2 of ' + $r + ' is bound with a status (' + $global:CrBind[$r]['CO2'] + ')' }
  CrDone }

# AHU01 off for longer than the Request supervision (15 min) during the day: once it runs again
# the floor must leave Request by itself (ACK_EF on AhuRunning), not stick there for the rest of the day
function CrT25aAhuOff {
  CrBegin 'T25 AHU01 off for 16 min in use: floor in Request with its supervision fault after 15 min; AHU back on: Hold, Released, fault cleared (part a)' 1
  $global:CrT25 = $false
  $a = CrRel 10
  CrCheck "T25a1 in use, AHU01 in Manual run: floor Released ($a s), no supervision fault" ($a -ge 0 -and (CrSeq) -eq 'Released' -and -not (CrB 'Seq_Floor_DB.ERR_FLT')) (CrAhuLine)
  CrSetI 'AHU.AOM' 0; $tOff = CrNow
  $b = SimWait { (CrSeq) -eq 'Request' } 60 0; $tR = CrNow
  CrCheck "T25a2 AHU01 switched off (AOM 0): floor back in Request after $b s, the run request kept, rooms not released" ($b -ge 0 -and (CrB 'AHU.BLDG_SCHED') -and -not (CrB 'Seq_Floor_DB.RoomsRel')) (CrAhuLine)
  $global:CrX = 0
  [void](SimWait { if((CrSeq) -ne 'Request'){ $global:CrX++ }; CrB 'Seq_Floor_DB.ERR_FLT' } 1000 0); $c = CrSince $tR
  CrCheck "T25a3 supervision fault (ERR_FLT) $c s after Request (15 min = 900 s), not before; the floor stayed in Request (readings elsewhere: $global:CrX)" ((CrDelayOk $c 900) -and $global:CrX -eq 0) (CrAhuLine)
  $w = 960 - (CrSince $tOff); if($w -gt 0){ SimSleep $w }
  CrCheck ("T25a4 AHU01 off for {0:N0} s (16 min): still Request, fault on, rooms not released, AHU not in its run step" -f (CrSince $tOff)) ((CrSeq) -eq 'Request' -and (CrB 'Seq_Floor_DB.ERR_FLT') -and -not (CrB 'Seq_Floor_DB.RoomsRel') -and (CrI 'AHU.SQ_STEP') -ne 6) (CrAhuLine)
  $global:CrT25 = $true
  'next: CrT25bAhuOff' }
function CrT25bAhuOff {
  if(-not $global:CrT25){ return (CrCheck 'T25b' $false 'run CrT25aAhuOff first') }
  'TEST T25 part b: AHU01 back on'
  CrSetI 'AHU.AOM' 1
  if((CrB 'AHU.TRIP') -or (CrB 'AHU.SQ_ALARM')){ CrSetB 'AHU.RESET_CMD' $true }
  $a = SimWait { (CrI 'AHU.SQ_STEP') -eq 6 } 600 0
  $b = SimWait { (CrSeq) -eq 'Hold' } 10 0
  $c = SimWait { -not (CrB 'Seq_Floor_DB.ERR_FLT') } 10 0
  CrCheck "T25b1 AHU01 on (AOM 1): run step after $a s, the floor leaves Request for Hold $b s later, supervision fault cleared ($c s) with no operator action" ($a -ge 0 -and $b -ge 0 -and $c -ge 0) (CrAhuLine)
  $d = SimWait { (CrSeq) -eq 'Released' } 400 0
  CrCheck "T25b2 Released $d s after Hold (5 min), rooms released, no fault" ((CrDelayOk $d 300) -and (CrB 'Seq_Floor_DB.RoomsRel') -and -not (CrB 'Seq_Floor_DB.ERR_FLT')) (CrAhuLine)
  $global:CrT25 = $false
  CrDone }

# operator set values survive a restart and a redeploy that adds a room
$global:CrSvFile = Join-Path $env:TEMP 'confroom_setvalues.json'
function CrSvRecord {
  $h = [ordered]@{}
  foreach($r in $global:CrRooms){
    foreach($k in $global:CrRetain){ if($k -eq 'Mode_Ovr'){ $h["$r.$k"] = CrI "$r.$k" } else { $h["$r.$k"] = CrF "$r.$k" } } }
  $h }
function CrSvCompare($h){
  $bad = @()
  foreach($k in $h.Keys){ $v0 = [double]$h[$k]
    try { $v = $(if($k -like '*.Mode_Ovr'){ CrI $k } else { CrF $k }) } catch { $bad += "$k unreadable"; continue }
    if([Math]::Abs([double]$v - $v0) -gt 0.001){ $bad += "$k $v (was $v0)" } }
  ,$bad }
function CrT22aSetValues {
  'TEST T22a set values before a redeploy that adds a room (no restore here: CrT22bSetValues restores)'
  $orig = [ordered]@{ 'CR103.H_Occ' = (CrF 'CR103.H_Occ'); 'CR107.C_Occ' = (CrF 'CR107.C_Occ'); 'CR102.Mode_Ovr' = (CrI 'CR102.Mode_Ovr'); 'CR102.Ovr_Time' = (CrF 'CR102.Ovr_Time') }
  CrSetF 'CR103.H_Occ' 21.5; CrSetF 'CR107.C_Occ' 23.5; CrSetF 'CR102.Ovr_Time' 0; CrSetI 'CR102.Mode_Ovr' 2
  # the floor, schedule and reset values an operator sets must survive the redeploy too
  # (the floor's instance changes with the room count). name -> F (Real) or I (Int); recorded with their start values
  $global:CrT22Ops = [ordered]@{ 'Floor.RunOn' = 'F'; 'PReset.Period' = 'F'; 'Sched.Week[1].OnMin' = 'I'; 'Sched.Hol[9].M1' = 'I'; 'Sched.Hol[9].D1' = 'I'; 'Sched.Hol[9].M2' = 'I'; 'Sched.Hol[9].D2' = 'I' }
  $opsOrig = [ordered]@{}; foreach($k in $global:CrT22Ops.Keys){ $opsOrig[$k] = CrRead $k $global:CrT22Ops[$k] }
  CrSetF 'Floor.RunOn' 900; CrSetF 'PReset.Period' 150; CrSetI 'Sched.Week[1].OnMin' 375
  CrSetI 'Sched.Hol[9].D1' 3; CrSetI 'Sched.Hol[9].M2' 6; CrSetI 'Sched.Hol[9].D2' 4; CrSetI 'Sched.Hol[9].M1' 6
  SimSleep 2
  $rec = CrSvRecord
  $ops = [ordered]@{}; foreach($k in $global:CrT22Ops.Keys){ $ops[$k] = CrRead $k $global:CrT22Ops[$k] }
  @{ orig = $orig; rec = $rec; ops = $ops; opsOrig = $opsOrig } | ConvertTo-Json -Depth 4 | Set-Content -Path $global:CrSvFile -Encoding UTF8
  CrCheck "T22a two set values changed (CR103 H_Occ 21.5, CR107 C_Occ 23.5), CR102 forced standby; $($rec.Count) values recorded" ((CrNear (CrF 'CR103.H_Occ') 21.5 0.001) -and (CrNear (CrF 'CR107.C_Occ') 23.5 0.001) -and (CrI 'CR102.Mode') -eq 2) $global:CrSvFile
  'now: add a ninth room to rooms.json, make_src.py, build, load; then CrT22bSetValues' }
function CrT22bSetValues {
  'TEST T22b set values after the redeploy'
  if(-not (Test-Path $global:CrSvFile)){ return (CrCheck 'T22b' $false "no record $global:CrSvFile: run CrT22aSetValues first") }
  $j = Get-Content $global:CrSvFile -Raw | ConvertFrom-Json
  $rec = [ordered]@{}; foreach($p in $j.rec.PSObject.Properties){ $rec[$p.Name] = $p.Value }
  $bad = CrSvCompare $rec
  # the rooms recorded before; rooms.json (with the added room) read again, rooms the CPU now has
  $before = @($rec.Keys | ForEach-Object { ($_ -split '\.')[0] } | Select-Object -Unique)
  try { $sim.UpdateTagList() } catch { }
  [void](CrLoadRooms); $now = CrRoomsPresent
  $new = @($global:CrRooms | Where-Object { $_ -notin $before })
  CrCheck "T22b1 a room added ($($new -join ', '))" ($new.Count -ge 1) $now
  CrCheck "T22b2 all $($rec.Count) recorded set values of the rooms kept, the override still in force" ($bad.Count -eq 0 -and (CrI 'CR102.Mode') -eq 2 -and (CrB 'CR102.Forced')) $(if($bad.Count){ 'differ: ' + ($bad -join '; ') } else { 'all equal' })
  $kinds = [ordered]@{ 'Floor.RunOn' = 'F'; 'PReset.Period' = 'F'; 'Sched.Week[1].OnMin' = 'I'; 'Sched.Hol[9].M1' = 'I'; 'Sched.Hol[9].D1' = 'I'; 'Sched.Hol[9].M2' = 'I'; 'Sched.Hol[9].D2' = 'I' }
  $lost = @(); foreach($p in $j.ops.PSObject.Properties){ $v = CrRead $p.Name $kinds[$p.Name]; if([Math]::Abs([double]$v - [double]$p.Value) -gt 0.001){ $lost += "$($p.Name) $v (was $($p.Value))" } }
  CrCheck "T22b3 floor run-on, reset period, week table and holiday entry an operator set are kept ($(($j.ops.PSObject.Properties | ForEach-Object { $_.Name + ' ' + $_.Value }) -join ', '))" ($lost.Count -eq 0) $(if($lost.Count){ 'lost: ' + ($lost -join '; ') } else { 'all kept' })
  foreach($p in $j.opsOrig.PSObject.Properties){ CrWrite $p.Name $kinds[$p.Name] $p.Value }
  foreach($p in $j.orig.PSObject.Properties){ if($p.Name -like '*.Mode_Ovr'){ CrSetI $p.Name ([int]$p.Value) } else { CrSetF $p.Name ([double]$p.Value) } }
  SimSleep 1
  $back = @(); foreach($p in $j.orig.PSObject.Properties){ $v = $(if($p.Name -like '*.Mode_Ovr'){ CrI $p.Name } else { CrF $p.Name }); if([Math]::Abs([double]$v - [double]$p.Value) -gt 0.001){ $back += "$($p.Name) $v" } }
  foreach($p in $j.opsOrig.PSObject.Properties){ $v = CrRead $p.Name $kinds[$p.Name]; if([Math]::Abs([double]$v - [double]$p.Value) -gt 0.001){ $back += "$($p.Name) $v" } }
  CrCheck 'T22b restore: the changed values written back and read back' ($back.Count -eq 0) $(if($back.Count){ 'differ: ' + ($back -join '; ') } else { ($j.orig.PSObject.Properties | ForEach-Object { $_.Name + ' ' + $_.Value }) -join ', ' }) }
function CrT22cRestart {
  CrBegin 'T22c set values survive a restart of the CPU (STOP -> RUN)' 1
  CrSetF 'CR103.H_Occ' 21.5; CrSetF 'CR107.C_Occ' 23.5; CrSetF 'CR102.Ovr_Time' 0; CrSetI 'CR102.Mode_Ovr' 2
  CrSetI 'Sched.Week[1].OnMin' 390; CrSetI 'Sched.Hol[9].M1' 6; CrSetI 'Sched.Hol[9].D1' 1; CrSetI 'Sched.Hol[9].M2' 6; CrSetI 'Sched.Hol[9].D2' 2; CrSetF 'Floor.RunOn' 600; CrSetF 'PReset.Period' 180
  CrSetF 'CR104.Ovr_Time' 14400; CrSetI 'CR104.Mode_Ovr' 2      # a timed override: its time runs on
  SimSleep 12
  $rec = CrSvRecord
  $left0 = CrF 'CR104.Ovr_Left'
  $ops = [ordered]@{ 'Sched.Week[1].OnMin' = 390; 'Sched.Hol[9].M1' = 6; 'Sched.Hol[9].D2' = 2; 'Floor.RunOn' = 600; 'PReset.Period' = 180 }
  SimRestart 'CR101_W.clk'                       # s since the first call, not retentive
  SimSleep 3
  $bad = CrSvCompare $rec
  CrCheck "T22c1 STOP -> RUN ($($sim.OperatingState)): all $($rec.Count) operator values of the rooms kept (RETAIN), override in force" ($bad.Count -eq 0 -and (CrI 'CR102.Mode') -eq 2) $(if($bad.Count){ 'differ: ' + ($bad -join '; ') } else { 'all equal' })
  $lost = @(); foreach($k in $ops.Keys){ $v = $(if($k -like 'Sched*'){ CrI $k } else { CrF $k }); if([Math]::Abs([double]$v - [double]$ops[$k]) -gt 0.001){ $lost += "$k $v (was $($ops[$k]))" } }
  CrCheck 'T22c2 the week table, holidays, run-on and reset period an operator set are kept too' ($lost.Count -eq 0) $(if($lost.Count){ 'lost: ' + ($lost -join '; ') } else { 'all kept' })
  $left1 = CrF 'CR104.Ovr_Left'
  CrCheck "T22c3 override time retentive: CR104 standby override left $left0 s before STOP, $left1 s after RUN (continues, not a new 14400)" ((CrI 'CR104.Mode') -eq 2 -and (CrB 'CR104.Forced') -and $left1 -le $left0 + 0.5 -and $left1 -lt 14390) (CrLine 'CR104')
  CrHome 1
  CrDone }

# no made-up start values after a restart. STOP -> RUN (as a load or a power cycle does), then
# every room's valves read for the first minute: no fault position (unless that room's temperature really has no
# good value), no proportional step from an empty memory (a valve only opens at its loop's integral pace).
# CrT26Restart -Watch: no STOP / RUN, watch from now (right after a tia.sh load).
function CrT26Restart([switch]$Watch){
  if($Watch){ 'TEST T26 the first minute after the load (watch only: no stage, nothing written)'; try { $sim.UpdateTagList() } catch { } }
  else { CrBegin 'T26 the first minute after a restart: no fault position, no step from an empty memory' 1 }
  if(-not $Watch){
    foreach($x in (CrSimRooms | Select-Object -First 3)){ CrSetF "$x.Ovr_Time" 0; CrSetI "$x.Mode_Ovr" 1 }
    [void](SimWait { (CrF 'CR103.HV') -gt 5 } 600 10)
    $pre = ((CrSimRooms | Select-Object -First 3) | ForEach-Object { '{0} HV {1:N1}' -f $_, (CrF "$_.HV") }) -join ', '
    "before STOP: $pre"
    CrScale 1
    # a recording of an earlier start must not pass for the one of this start: a wrong number into every recorder
    foreach($x in $global:CrRooms){ CrSetF "${x}_W.St_HV0" 99 }
    SimRestart 'CR101_W.clk' }
  # the rig ("<room>_W") recorded the first minute in the CPU, from the first cycle after the start (its memory
  # starts empty with the room's): read it once that minute is over
  [void](SimWait { -not (@($global:CrRooms | Where-Object { -not (CrB "${_}_W.St_Done") })).Count } 300 0)
  if(-not $Watch){ CrScale 20 }
  $lines = @(); $ok = $true
  foreach($x in $global:CrRooms){ $w = "${x}_W"
    $hv0 = CrF "$w.St_HV0"; $cv0 = CrF "$w.St_CV0"; $up = CrF "$w.St_Rise"; $fnb = CrI "$w.St_FltNoBad"; $fl = CrI "$w.St_Flt"
    $lines += ('{0} first cycle HV {1:N1} CV {2:N1}, largest rise in one cycle {3:N2} %, cycles in fault {4} (with a good status {5})' -f $x, $hv0, $cv0, $up, $fl, $fnb)
    if(-not (CrB "$w.St_Done") -or $hv0 -gt 0.5 -or $cv0 -gt 0.5 -or $up -gt 2 -or $fnb -gt 0){ $ok = $false } }
  CrCheck ("T26a first 60 s after {0}, recorded in the CPU: every room's valves start shut (a start value, no memory: 0), no rise above 2 % in one cycle (no proportional step), a fault position only while that room's T status is bad" -f $(if($Watch){ 'the load' } else { 'STOP -> RUN at scale 1' })) $ok ($lines -join ' | ')
  if(-not $Watch){ CrDone } }

# a dead link reads bad, never as a plausible number. The model rooms' damper, airflow and duct
# pressure have no status of their own (the same CPU: no link that can die), so the test writes their status
# inputs, as a driver or a stale check would
function CrT27Link { $r = 'CR103'; $ix = $global:CrIdx[$r]
  CrBegin 'T27 linked inputs with a bad status: damper, airflow, duct pressure, AHU run state' 1
  $free = @(CrFreeBad $r)
  foreach($q in 'Damper','Flow','P_Duct','AHU'){ if($free -notcontains $q){ (CrCheck "T27 $q" $false "$r.${q}_BadIn is bound: not free for the test"); CrDone; return } }
  CrSetF "$r.Ovr_Time" 0; CrSetI "$r.Mode_Ovr" 1
  $a = CrRel 30
  $v0 = CrI 'Floor.Damper_Valid'; $f0 = CrF 'Floor.Flow_Total'; $fl = CrF "$r.Flow"
  CrSetB "$r.Damper_BadIn" $true; SimSleep 1
  CrCheck "T27a damper status bad: Damper_Bad and Link_Bad at once, rogue (left out of the reset: counted $v0 -> $(CrI 'Floor.Damper_Valid')), not the most open damper" ($a -ge 0 -and (CrB "$r.Damper_Bad") -and (CrB "$r.Link_Bad") -and (CrB "$r.Rogue") -and (CrI 'Floor.Damper_Valid') -eq $v0 - 1 -and (CrI 'Floor.Damper_Max_Room') -ne $ix) (CrResetLine)
  $b = SimWait { CrB "$r.Alm_Sensor" } 60 0
  CrCheck "T27b sensor alarm $b s later (Sens_AlmDelay 30), $(CrRigTxt $r 'dSensAlm' 30)" ((CrDelayOk $b 29) -and (CrRigOk $r 'dSensAlm' 30)) (CrLine $r)
  CrSetB "$r.Damper_BadIn" $false; SimSleep 2
  CrCheck 'T27c damper status good: counted again, alarm gone' (-not (CrB "$r.Link_Bad") -and -not (CrB "$r.Rogue") -and (CrI 'Floor.Damper_Valid') -eq $v0 -and -not (CrB "$r.Alm_Sensor")) (CrResetLine)
  CrSetB "$r.Flow_BadIn" $true; SimSleep 1
  CrScale 0.1; $f1 = CrF 'Floor.Flow_Total'; $oth = 0.0; foreach($x in $global:CrRooms){ if($x -ne $r){ $oth += CrF "$x.Flow" } }; $fl = CrF "$r.Flow"; CrScale 20
  CrCheck ("T27d airflow status bad: Flow_Bad, rogue, left out of the floor's total airflow ({0:N1} = the other rooms' {1:N1}, without this room's {2:N1})" -f $f1, $oth, $fl) ((CrB "$r.Flow_Bad") -and (CrB "$r.Rogue") -and [Math]::Abs($f1 - $oth) -lt 0.5) (CrLine $r)
  CrSetB "$r.Flow_BadIn" $false
  # duct pressure bad: the airflow alarm is not judged (inhibit holds) even with the box failed
  CrSetB "$r.P_Duct_BadIn" $true; CrSetB "${r}_Sim.VAV_Fail" $true
  $c = SimWait { CrB "$r.Alm_VAV" } 400 0
  CrCheck "T27e duct pressure status bad, VAV box failed: no airflow alarm for 400 s (no pressure to judge by), P_Duct_Bad, sensor alarm" ($c -lt 0 -and (CrB "$r.P_Duct_Bad") -and (CrB "$r.Alm_Sensor")) (CrLine $r)
  CrSetB "$r.P_Duct_BadIn" $false
  $d = SimWait { CrB "$r.Alm_VAV" } 400 0
  CrCheck "T27f duct pressure status good: airflow alarm $d s later, $(CrRigTxt $r 'dVAV' 300)" ((CrDelayOk $d 300) -and (CrRigOk $r 'dVAV' 300)) (CrLine $r)
  CrSetB "$r.AHU_BadIn" $true; SimSleep 2
  $e = SimWait { -not (CrB "$r.Alm_VAV") } 10 0
  CrCheck "T27g AHU run state bad: treated as stopped, airflow alarm gone after $e s, AHU_Bad" ($e -ge 0 -and (CrB "$r.AHU_Bad")) (CrLine $r)
  CrSetB "$r.AHU_BadIn" $false; CrSetB "${r}_Sim.VAV_Fail" $false
  CrDone }

# guards an operator can trip
function CrT23Guards { $r = 'CR103'
  CrBegin 'T23 guards: CO2 limit not above the set value, no good room, all dampers rogue' 1
  CrSetF "$r.Ovr_Time" 0; CrSetI "$r.Mode_Ovr" 1; CrSetF "${r}_Sim.CO2_Fix" 820
  $qn = CrF "$r.Q_Occ"; $qx = CrF "$r.Q_Max"; $want = $qn + ($qx - $qn) * 20 / 50
  foreach($lim in 800, 700){
    CrSetF "$r.CO2_Lim" $lim; SimSleep 1; $d = CrF "$r.Dem_CO2"
    CrCheck ("T23a CO2 limit $lim with set value 800, CO2 820: the ramp uses 850 (set value + 50): demand {0:N1} l/s = {1:N1}" -f $d, $want) ((CrNear $d $want 0.5) -and (CrF "$r.VAV_SP") -ge $qn -and (CrF "$r.VAV_SP") -le $qx) (CrLine $r) }
  CrSetF "$r.CO2_Lim" 1000; CrSetF "${r}_Sim.CO2_Fix" -1
  $a = SimWait { -not (CrB 'PReset.Frozen') } 900 0
  CrCheck "T23b reset released ($a s), start" ($a -ge 0) (CrResetLine)
  foreach($x in $global:CrRooms){ CrSetB "${x}_Sim.T_Broken" $true }; foreach($s in $global:CrSensorsIn){ CrSetB "$s.On" $false }
  SimSleep 3; $s0 = CrD 'PReset.Steps'; $p0 = CrF 'PReset.P_SP'
  CrCheck ('T23c every temperature bad (a room on a live sensor: the sensor switched off): no good room, T_Valid false, count 0, no value 0.0 passed off as good') (-not (CrB 'Floor.T_Valid') -and (CrI 'Floor.T_Count') -eq 0) ('T avg {0} valid {1}' -f (CrF 'Floor.T_Avg'), (CrB 'Floor.T_Valid'))
  SimSleep 300
  CrCheck 'T23d every room rogue (sensor fault): no damper counts, the reset holds for 300 s (no trim)' ((CrI 'Floor.Damper_Valid') -eq 0 -and (CrD 'PReset.Steps') -eq $s0 -and (CrNear (CrF 'PReset.P_SP') $p0 0.001)) (CrResetLine)
  foreach($x in $global:CrRooms){ CrSetB "${x}_Sim.T_Broken" $false }; foreach($s in $global:CrSensorsIn){ CrSetB "$s.On" $true }
  CrDone }

# the clock, with a test clock ($sim.SystemTime in UTC; CPU time zone EET +2, EEST +3)
function CrUtc([string]$s){ [datetime]::SpecifyKind([datetime]::ParseExact($s, 'yyyy-MM-dd HH:mm:ss', [Globalization.CultureInfo]::InvariantCulture), [DateTimeKind]::Utc) }
# PLCSIM Advanced's SystemTime setter lands off by an offset that grows with the history of scale changes (seen 7 h,
# 11 h, 15 h after hours at scale 20, at scale 1 too): write, read back, write again corrected by the error.
function CrClkWrite([datetime]$u){ $w = $u; for($i = 0; $i -lt 4; $i++){ $sim.SystemTime = $w; $e = ($u - $sim.SystemTime).TotalSeconds; if([Math]::Abs($e) -lt 2){ break }; $w = $w.AddSeconds($e) } }
function CrClkSet([string]$s){ $global:CrClkRun += ($sim.SystemTime - $global:CrClkLast).TotalSeconds; $u = CrUtc $s; CrClkWrite $u; $global:CrClkLast = $sim.SystemTime; SimSleep 2 }
function CrClkIs([string]$name, [int]$wd, [int]$mo, [int]$dy, [int]$hr){
  $ok = (CrI 'Sched.WDay') -eq $wd -and (CrI 'Sched.Month') -eq $mo -and (CrI 'Sched.Day') -eq $dy -and (CrI 'Sched.Hour') -eq $hr
  CrCheck ("$name (wanted wday $wd, {0:D2}-{1:D2} {2:D2}h)" -f $mo, $dy, $hr) $ok ((CrSchedLine) + ' | CPU UTC ' + $sim.SystemTime.ToString('yyyy-MM-dd HH:mm:ss')) }
function CrT24Clock {
  CrBegin 'T24 clock: local time with daylight saving, weekday over a month end and the year end (test clock)' 0
  $global:CrClk0 = $sim.SystemTime; $global:CrClkLast = $global:CrClk0; $global:CrClkRun = 0.0
  try {
    CrSetB 'Sched.Week[1].On' $true; CrSetI 'Sched.Week[1].OnMin' 420; CrSetI 'Sched.Week[1].OffMin' 1080
    CrClkSet '2027-03-28 00:30:00'; CrClkIs 'T24a last Sunday of March, 00:30 UTC: 02:30 winter time (+2)' 7 3 28 2
    CrClkSet '2027-03-28 01:30:00'; CrClkIs 'T24b same day 01:30 UTC: 04:30 summer time (+3)' 7 3 28 4
    CrClkSet '2027-03-29 04:30:00'; CrClkIs 'T24c Monday after, 04:30 UTC = 07:30 local' 1 3 29 7
    CrCheck 'T24c in use at 07:30 summer time (a fixed +2 would say 06:30, closed)' ((CrB 'Sched.Auto_InUse')) (CrSchedLine)
    CrClkSet '2027-10-30 12:00:00'; CrClkIs 'T24d Saturday before the last Sunday of October, 12:00 UTC: 15:00 (+3)' 6 10 30 15
    CrClkSet '2027-10-31 00:30:00'; CrClkIs 'T24e last Sunday of October 00:30 UTC: 03:30 summer time' 7 10 31 3
    CrClkSet '2027-10-31 02:30:00'; CrClkIs 'T24f same day 02:30 UTC: 04:30 winter time (+2)' 7 10 31 4
    CrClkSet '2027-01-31 21:59:30'; CrClkIs 'T24g Sunday 31 January 23:59:30 local' 7 1 31 23
    SimSleep 40; CrClkIs 'T24h 40 s later: Monday the 1st of February, 00:00' 1 2 1 0
    CrClkSet '2027-12-31 21:59:30'; CrClkIs 'T24i Friday 31 December 23:59:30 local' 5 12 31 23
    SimSleep 40; CrClkIs 'T24j 40 s later: Saturday 1 January 2028, 00:00' 6 1 1 0
    # a period over midnight belongs to the day it starts; its after-midnight part is judged by
    # that day's entry and holiday, not by the next day's. Tuesday 22:00 - 02:00, Wednesday off (winter time, +2)
    CrSetB 'Sched.Week[2].On' $true; CrSetI 'Sched.Week[2].OnMin' 1320; CrSetI 'Sched.Week[2].OffMin' 120
    CrSetB 'Sched.Week[3].On' $false; CrSetI 'Sched.Hol[10].M1' 0
    CrClkSet '2028-01-11 21:00:00'; CrClkIs 'T24k Tuesday 11 January 23:00 local' 2 1 11 23
    CrCheck 'T24k Tuesday 23:00 in the Tuesday period 22:00 - 02:00: in use' (CrB 'Sched.Auto_InUse') (CrSchedLine)
    CrClkSet '2028-01-11 23:00:00'; CrClkIs 'T24l Wednesday 12 January 01:00 local' 3 1 12 1
    CrCheck "T24l Wednesday 01:00, Wednesday's own entry off: in use by Tuesday's period, next switch 02:00 (NextSwitch $(CrI 'Sched.NextSwitch'))" ((CrB 'Sched.Auto_InUse') -and (CrI 'Sched.NextSwitch') -eq 120) (CrSchedLine)
    CrHolSet 1 12 1 12
    CrCheck 'T24m Wednesday 12 January a holiday: 01:00 still in use (the period started on Tuesday, no holiday)' ((CrB 'Sched.Holiday') -and (CrB 'Sched.Auto_InUse')) (CrSchedLine)
    CrHolSet 1 11 1 11
    CrCheck 'T24n Tuesday 11 January a holiday instead: Wednesday 01:00 not in use (its period never started)' (-not (CrB 'Sched.Holiday') -and (CrB 'Sched.Hol_Yday') -and -not (CrB 'Sched.Auto_InUse')) (CrSchedLine)
    CrSetI 'Sched.Hol[10].M1' 0; SimSleep 2
    CrClkSet '2028-01-12 00:30:00'; CrClkIs 'T24o Wednesday 12 January 02:30 local' 3 1 12 2
    CrCheck 'T24o Wednesday 02:30: after the period, not in use' (-not (CrB 'Sched.Auto_InUse')) (CrSchedLine)
  } finally {
    $global:CrClkRun += ($sim.SystemTime - $global:CrClkLast).TotalSeconds
    $back = $global:CrClk0.AddSeconds($global:CrClkRun); try { CrClkWrite $back } catch { } }
  CrCheck ('T24 restore: CPU clock back to {0} (start + the CPU seconds that ran)' -f $back.ToString('yyyy-MM-dd HH:mm:ss')) ([Math]::Abs(($sim.SystemTime - $back).TotalSeconds) -lt 10) ('now ' + $sim.SystemTime.ToString('yyyy-MM-dd HH:mm:ss'))
  CrDone }

# ---------------------------------------------------------------- the floor

function CrFloorVals { $h = @{}
  foreach($m in 'T_Avg','T_Min','T_Max','CO2_Avg','CO2_Min','CO2_Max','RH_Avg','RH_Min','RH_Max','Flow_Total','Flow_SP_Total','Damper_Max'){ $h[$m] = CrF "Floor.$m" }
  foreach($m in 'T_Count','CO2_Count','RH_Count','Occupied','In_Alarm','Forced','Rogue'){ $h[$m] = CrI "Floor.$m" }
  foreach($m in 'T_Valid','CO2_Valid','RH_Valid'){ $h[$m] = CrB "Floor.$m" }
  $h }
function CrStats($vals){ $n = 0; $s = 0.0; $lo = 0.0; $hi = 0.0
  foreach($v in $vals){ if($n -eq 0){ $lo = $v; $hi = $v }; $n++; $s += $v; $lo = [Math]::Min($lo, $v); $hi = [Math]::Max($hi, $v) }
  if($n -gt 0){ ,@($n, ($s / $n), $lo, $hi) } else { ,@(0, 0.0, 0.0, 0.0) } }
function CrAggOk([double]$c, [double]$a, [double]$b){ $c -ge [Math]::Min($a, $b) - 0.1 -and $c -le [Math]::Max($a, $b) + 0.1 }
# floor aggregates against the rooms: read with the CPU slowed to 0.1, floor before and after
function CrAgg([string]$name, [int]$wantT = -1){
  $f0 = $sim.ScaleFactor; CrScale 0.1
  try {
    $fa = CrFloorVals
    $rv = @(foreach($r in $global:CrRooms){ [pscustomobject]@{ R = $r; T = (CrF "$r.T"); TB = (CrB "$r.T_Bad"); C = (CrF "$r.CO2"); CB = (CrB "$r.CO2_Bad"); H = (CrF "$r.RH"); HB = (CrB "$r.RH_Bad"); M = (CrI "$r.Mode"); A = (CrB "$r.Any_Alarm"); Q = (CrF "$r.Flow"); S = (CrF "$r.VAV_SP") } })
    $fb = CrFloorVals
  } finally { CrScale $f0 }
  $bad = @(); $txt = @()
  foreach($q in @(@('T', 'TB', 'T'), @('CO2', 'CB', 'C'), @('RH', 'HB', 'H'))){
    $st = CrStats @($rv | Where-Object { -not $_.($q[1]) } | ForEach-Object { $_.($q[2]) })
    $n = $st[0]; $calc = @($st[1], $st[2], $st[3]); $nm = 'Avg', 'Min', 'Max'
    if($n -ne $fa[$q[0] + '_Count'] -and $n -ne $fb[$q[0] + '_Count']){ $bad += "$($q[0])_Count $($fa[$q[0] + '_Count']) (rooms say $n)" }
    if(($n -gt 0) -ne $fa[$q[0] + '_Valid']){ $bad += "$($q[0])_Valid $($fa[$q[0] + '_Valid'])" }
    if($n -gt 0){ for($i = 0; $i -lt 3; $i++){ $k = $q[0] + '_' + $nm[$i]; if(-not (CrAggOk $calc[$i] $fa[$k] $fb[$k])){ $bad += ('{0} {1:N2} (rooms say {2:N2})' -f $k, $fa[$k], $calc[$i]) } } }
    $txt += ('{0} {1:N2}/{2:N2}/{3:N2} of {4}' -f $q[0], $fa[$q[0] + '_Avg'], $fa[$q[0] + '_Min'], $fa[$q[0] + '_Max'], $fa[$q[0] + '_Count']) }
  $occ = @($rv | Where-Object { $_.M -eq 1 }).Count; $alm = @($rv | Where-Object { $_.A }).Count
  $qt = 0.0; $qs = 0.0; foreach($x in $rv){ $qt += $x.Q; $qs += $x.S }
  if($occ -ne $fa.Occupied -and $occ -ne $fb.Occupied){ $bad += "Occupied $($fa.Occupied) (rooms say $occ)" }
  if($alm -ne $fa.In_Alarm -and $alm -ne $fb.In_Alarm){ $bad += "In_Alarm $($fa.In_Alarm) (rooms say $alm)" }
  if(-not (CrAggOk $qt $fa.Flow_Total $fb.Flow_Total)){ $bad += ('Flow_Total {0:N2} (rooms say {1:N2})' -f $fa.Flow_Total, $qt) }
  if(-not (CrAggOk $qs $fa.Flow_SP_Total $fb.Flow_SP_Total)){ $bad += ('Flow_SP_Total {0:N2} (rooms say {1:N2})' -f $fa.Flow_SP_Total, $qs) }
  if($wantT -ge 0 -and $fa.T_Count -ne $wantT){ $bad += "T_Count $($fa.T_Count), wanted $wantT of $($global:CrRooms.Count)" }
  CrCheck $name ($bad.Count -eq 0) (($txt -join ', ') + (", occupied {0}, in alarm {1}, flow {2:N1} l/s" -f $occ, $alm, $qt) + $(if($bad.Count){ ' | differ: ' + ($bad -join '; ') } else { '' })) }

function CrF1Two { $two = @(CrPick @('CR101','CR107') 2); $p = $two[0]; $q = $two[1]; $n = $global:CrRooms.Count
  CrBegin "F1 two rooms occupied ($p, $q): only they respond, the aggregates follow" 1
  CrSetI "${p}_Sim.People" 6; CrSetI "${q}_Sim.People" 6
  $a = SimWait { (CrI 'Floor.Occupied') -eq 2 -and (CrI "$p.Mode") -eq 1 -and (CrI "$q.Mode") -eq 1 } 10 0
  CrCheck "F1a $p and $q occupied after $a s, floor counts 2" ($a -ge 0) ((CrLine $p) + ' | ' + (CrLine $q))
  $b = SimWait { (CrF "$p.CO2") -gt 600 -and (CrF "$q.CO2") -gt 600 } 900 0
  $odd = @(); foreach($x in $global:CrRooms){ if($x -in $two){ if((CrF "$x.VAV_SP") -lt (CrF "$x.Q_Occ") - 0.5){ $odd += "$x airflow $(CrF "$x.VAV_SP")" } } else { if((CrI "$x.Mode") -ne 2 -or -not (CrNear (CrF "$x.VAV_SP") (CrF "$x.Q_Stby") 0.5) -or (CrF "$x.CO2") -gt 550){ $odd += (CrLine $x) } } }
  CrCheck "F1b CO2 up in the two rooms after $b s; the $($n - 2) others standby at their standby airflow with outdoor CO2" ($b -ge 0 -and $odd.Count -eq 0) $(if($odd.Count){ $odd -join ' | ' } else { (CrLine $p) + ' | ' + (CrLine $q) })
  CrAgg "F1c aggregates computed from the $n rooms (tolerance 0.1)"
  $mx = [Math]::Max((CrF "$p.CO2"), (CrF "$q.CO2"))
  CrCheck "F1d highest CO2 of the floor $(CrF 'Floor.CO2_Max') is one of the occupied rooms ($mx)" (CrNear (CrF 'Floor.CO2_Max') $mx 5) ''
  CrDone }

function CrF2Sched { $n = $global:CrRooms.Count
  CrBegin 'F2 building schedule: closed -> floor Idle, all rooms unoccupied, AHU01 stops; in use -> it starts again' 1
  CrSetI 'AHU.SCH_START' 0; CrSetI 'AHU.SCH_STOP' 24; CrSetI 'AHU.AOM' 2
  $a = SimWait { (CrSeq) -eq 'Released' -and (CrI 'AHU.SQ_STEP') -eq 6 } 900 0
  CrCheck "F2a in use, AHU01 in Auto (own window 0-24): floor Released, AHU runs ($a s)" ($a -ge 0 -and (CrB 'AHU.BLDG_SCHED')) (CrAhuLine)
  CrSetI 'Sched.Ovr' 2
  $b = SimWait { (CrSeq) -eq 'Idle' } 10 0
  $m = @(); foreach($x in $global:CrRooms){ if((CrI "$x.Mode") -ne 3 -or (CrF "$x.VAV_SP") -gt 0.01){ $m += $x } }
  CrCheck "F2b closed: floor Idle after $b s (no run-on at the end of the schedule), all $n rooms unoccupied with no airflow, no AHU request" ($b -ge 0 -and $m.Count -eq 0 -and -not (CrB 'AHU.BLDG_SCHED') -and -not (CrB 'Floor.After_Hours') -and -not (CrB 'Floor.InUse')) ("not unoccupied: $($m -join ', ') | " + (CrAhuLine))
  $c = SimWait { (CrI 'AHU.SQ_STEP') -eq 0 } 200 0
  CrCheck "F2c AHU01 stopped in order $c s later" ($c -ge 0) (CrAhuLine)
  CrSetI 'Sched.Ovr' 1
  $d = SimWait { (CrI 'AHU.SQ_STEP') -eq 6 } 600 0
  $m = @(); foreach($x in $global:CrRooms){ if((CrI "$x.Mode") -ne 2){ $m += $x } }
  CrCheck "F2d in use again: rooms standby, AHU01 in its run step after $d s" ($d -ge 0 -and $m.Count -eq 0 -and (CrSeq) -eq 'Hold') (CrAhuLine)
  $e = SimWait { (CrSeq) -eq 'Released' } 400 0
  CrCheck "F2e Released $e s later (hold 5 min)" (CrDelayOk $e 300) (CrAhuLine)
  CrDone }

function CrF3Agg { $n = $global:CrRooms.Count; $two = @(CrPick @('CR102','CR106') 2)
  CrBegin "F3 aggregates asserted: all good, then one room faulted ($($n - 1) of $n)" 1
  CrSetI "$($two[0])_Sim.People" 4; CrSetI "$($two[1])_Sim.People" 2; SimSleep 120
  $nb = @($global:CrRooms | Where-Object { CrB "$_.T_Bad" }).Count
  $lv = $(if($global:CrLive){ " ($global:CrLive from the live sensor $($global:CrLiveSensor): bad $(CrB "$($global:CrLiveSensor).Bad"), age $(CrF "$($global:CrLiveSensor).Age") s)" } else { '' })
  CrCheck "F3a every room's temperature good$lv" ($nb -eq 0) "rooms with a bad temperature: $nb"
  CrAgg "F3b all good: average, lowest, highest and count of T, CO2, RH = the $n rooms" $n
  CrSetB 'CR103_Sim.T_Broken' $true; SimSleep 2
  CrAgg "F3c CR103 temperature -40 degC: left out, count $($n - 1) of $n" ($n - 1 - $nb)
  CrCheck "F3d lowest temperature $(CrF 'Floor.T_Min') is not the faulted -40" ((CrF 'Floor.T_Min') -gt 0) ''
  CrSetB 'CR103_Sim.T_Broken' $false; CrSetF 'CR103_Sim.CO2_Fix' 6000; SimSleep 2
  CrAgg 'F3e CR103 CO2 6000 ppm (out of range): left out of CO2, temperature counted again' ($n - $nb)
  CrCheck "F3f CO2 count $(CrI 'Floor.CO2_Count') of $n ($($n - 1) wanted)" ((CrI 'Floor.CO2_Count') -eq $n - 1) ''
  CrDone }

function CrF4Rooms { CrSimRooms }   # not a room on a live sensor: its temperature is not the model's
function CrF4Count([double]$dhv){ $n = 0; foreach($x in (CrF4Rooms)){ if((CrF "$x.HV") - $global:CrHv0[$x] -ge $dhv -and [Math]::Abs((CrF "$x.T") - 21) -lt 0.7){ $n++ } }; $n }
function CrF4Line { ((CrF4Rooms) | ForEach-Object { '{0} HV {1:N1}->{2:N1} T {3:N2} Tsup {4:N2}' -f $_, $global:CrHv0[$_], (CrF "$_.HV"), (CrF "$_.T"), (CrF "$_.T_Sup") }) -join ' | ' }
function CrF4aSupply { $k = @(CrF4Rooms).Count
  CrBegin "F4 supply air change seen in at least three rooms (part a: $k model rooms occupied, settled)" 1
  foreach($x in $global:CrRooms){ CrSetF "$x.Ovr_Time" 0; CrSetI "$x.Mode_Ovr" 1 }
  $a = SimWait { $ok = $true; foreach($x in (CrF4Rooms)){ if([Math]::Abs((CrF "$x.T") - 21) -ge 0.5 -or (CrF "$x.HV") -le 2){ $ok = $false } }; $ok -and [Math]::Abs((CrF 'AHU.TE2') - (CrF 'AHU.ACTIVE_SP')) -lt 0.7 } 2400 60      # TE2 too: for 20 min after a cold start the rotor is held at 100 %
  $global:CrHv0 = @{}; foreach($x in (CrF4Rooms)){ $global:CrHv0[$x] = CrF "$x.HV" }; $global:CrTs0 = CrF 'AHU.TE2'
  $tb = @(); foreach($x in $global:CrRooms){ if(-not (CrNear (CrF "$x.T_Sup") (CrF 'AHU.TE2') 0.05)){ $tb += $x } }
  CrCheck "F4a $k rooms at 21 degC on their heating after $a s; every room's supply air = AHU01 TE2 $global:CrTs0" ($a -ge 0 -and $tb.Count -eq 0) (CrF4Line)
  'next: CrF4bSupply' }
function CrF4bSupply {
  if($null -eq $global:CrHv0){ return (CrCheck 'F4b' $false 'run CrF4aSupply first') }
  'TEST F4 part b: AHU01 supply air set value 4 K lower'
  $y1 = CrF 'AHU.SP_Y1'; $y2 = CrF 'AHU.SP_Y2'; CrSetF 'AHU.SP_Y1' ($y1 - 4); CrSetF 'AHU.SP_Y2' ($y2 - 4)
  $a = SimWait { (CrF 'AHU.TE2') -le $global:CrTs0 - 2.5 } 900 30
  CrCheck ("F4b1 AHU01 TE2 {0:N2} -> {1:N2} after $a s" -f $global:CrTs0, (CrF 'AHU.TE2')) ($a -ge 0) (CrAhuLine)
  $b = SimWait { (CrF4Count 3) -ge 3 } 1200 60
  CrCheck "F4b2 heating valves open further by 3 % or more in $(CrF4Count 3) of $(@(CrF4Rooms).Count) rooms (at least 3), temperatures held, after $b s" ($b -ge 0) (CrF4Line)
  'next: CrF4cSupply' }
function CrF4cSupply {
  if($null -eq $global:CrHv0){ return (CrCheck 'F4c' $false 'run CrF4aSupply first') }
  'TEST F4 part c: set value back'
  CrSetF 'AHU.SP_Y1' $global:CrAhuDef.SP_Y1; CrSetF 'AHU.SP_Y2' $global:CrAhuDef.SP_Y2
  $a = SimWait { [Math]::Abs((CrF 'AHU.TE2') - $global:CrTs0) -le 0.7 } 1500 30
  $b = SimWait { $n = 0; foreach($x in (CrF4Rooms)){ if([Math]::Abs((CrF "$x.HV") - $global:CrHv0[$x]) -le 3){ $n++ } }; $n -ge 3 } 1200 30
  CrCheck "F4c TE2 back near $global:CrTs0 after $a s, heating valves back within 3 % in three rooms or more after $b s" ($a -ge 0 -and $b -ge 0) ((CrAhuLine) + ' | ' + (CrF4Line))
  $global:CrHv0 = $null
  CrDone }

# the room on the live Modbus TCP sensor (CR105 <- RoomSensor). A steady live value for 2 h
# is no fault (an earlier F5b had been weakened to pass: restored). Standby forced, and Flat_Time shortened to 600 s, so a
# flat-line judged outside occupied time would show 12 times over.
function CrF5Track { $h = $global:CrF5; $x = $h.R; $s = $h.S
  if(CrB "$x.T_Bad"){ $h.TBad++ }; if(CrB "$x.T_Fault"){ $h.TFault++ }; if(CrB "$x.Warn_Flat"){ $h.Warn++ }
  if((CrB "$s.Bad") -or (CrB "$x.T_BadIn")){ $h.Status++ }; if((CrI "$x.Mode") -ne 2){ $h.Mode++ }
  $v = CrF "$s.Value"; $d = -not (CrNear $v (CrF "$x.T") 0.05); if($d -and $h.LastDiff){ $h.Diff++ }; $h.LastDiff = $d
  if($v -lt $h.Lo){ $h.Lo = $v }; if($v -gt $h.Hi){ $h.Hi = $v }; $h.N++ }
function CrF5aLive {
  if($null -eq $global:CrLive){ return 'INFO F5 not run: no room of this build has its temperature on a live sensor (rooms.json binding T = sensor:<name>)' }
  $x = $global:CrLive; $s = $global:CrLiveSensor
  CrBegin "F5 $x temperature from the live Modbus TCP sensor ${s}: it answers; 2 h of a steady live value in standby give no fault, no warning (part a)" 1
  $n0 = CrD "$s.Reads"; $e0 = CrD "$s.Errors"; SimSleep 20; $n1 = CrD "$s.Reads"; $e1 = CrD "$s.Errors"
  CrCheck ("F5a sensor answers: {0} reads in 20 s (every 2 s), errors {1}, good, age {2:N1} s" -f ($n1 - $n0), ($e1 - $e0), (CrF "$s.Age")) (($n1 - $n0) -ge 5 -and ($e1 - $e0) -eq 0 -and -not (CrB "$s.Bad") -and (CrF "$s.Age") -lt 5) ''
  $v = CrF "$s.Value"; $t = CrF "$x.T"
  CrCheck "F5a2 $x takes its temperature from the sensor ($v / $t degC), its status good, value in range" ((CrNear $v $t 0.05) -and $v -gt 5 -and $v -lt 40 -and -not (CrB "$x.T_BadIn")) (CrLine $x)
  CrSetF "$x.Ovr_Time" 0; CrSetI "$x.Mode_Ovr" 2; CrSetF "$x.Flat_Time" 600; SimSleep 2
  $global:CrF5Done = $false
  $global:CrF5 = @{ R = $x; S = $s; TBad = 0; TFault = 0; Warn = 0; Status = 0; Mode = 0; Diff = 0; LastDiff = $false; Lo = 1.0E9; Hi = -1.0E9; N = 0; Start = (CrNow) }
  [void](CrLongRun $global:CrF5 { CrF5Track } 7200)
  '{0} in standby on the live value for {1:N0} s so far, next: CrF5bLive' -f $x, (CrSince $global:CrF5.Start) }
# a source that goes bad while a plausible value stays must reach the
# room's sensor check. The live sensor's connection is broken (port 503: nothing listens there); its last value
# stays in Value (plausible), Bad must come after Stale, and the room's T_Bad / T_Fault with it.
function CrF5cDead {
  if($null -eq $global:CrLive){ return 'INFO F5c not run: no room on a live sensor' }
  $x = $global:CrLive; $s = $global:CrLiveSensor
  CrBegin "F5c $x live sensor $s dead with its last value held: the fault reaches the room" 1
  $v0 = CrF "$s.Value"; $st = CrF "$s.Stale"; $fd = CrF "$x.T_FaultDelay"
  $sc0 = $sim.ScaleFactor; CrScale 1      # at scale 20 one 40 ms poll is 0.8 CPU s: Bad is seen late, the fault delay measured short
  try {
    $sim.WriteUInt16("$s.Port", [uint16]503)          # a port change alone may leave the open connection reading
    $sim.WriteBool("$s.On", $false); SimSleep 1; $sim.WriteBool("$s.On", $true)   # disconnect: reconnects to 503
    [void](SimWait { -not (CrB "$s.Bad") } 5 0)    # Bad of the On-off pulse itself gone: from here only staleness counts
    $b = SimWait { CrB "$s.Bad" } ($st + 60) 0
    $vb = CrF "$s.Value"; $tb = CrB "$x.T_Bad"; $ab = CrF "$s.Age"
    $f = SimWait { CrB "$x.T_Fault" } ($fd + 10) 0
    # Bad is judged from the last good read: it comes when Age passes Stale (the 1 s with On off is not counted)
    CrCheck ("F5c1 connection lost: sensor Bad {0} s after the cut, Age {1:N1} s at that moment (Stale {2}), value held {3:N2} (was {4:N2}, plausible), room T_Bad {5}, T_Fault {6} s after (T_FaultDelay {7})" -f $b, $ab, $st, $vb, $v0, $tb, $f, $fd) ($b -ge 0 -and $ab -ge $st -and $ab -le $st + 2 -and $vb -gt 5 -and $vb -lt 40 -and $tb -and (CrDelayOk $f $fd)) (CrLine $x)
  } finally { $sim.WriteUInt16("$s.Port", [uint16]502); $sim.WriteBool("$s.On", $true); CrScale $sc0 }
  $g = SimWait { -not (CrB "$s.Bad") } 1200 0     # the reconnect takes real seconds: many CPU seconds at scale 20
  $h = SimWait { -not (CrB "$x.T_Fault") } 20 0
  CrCheck "F5c2 port back: sensor good after $g s, room fault cleared $h s after (the cut was seen: Bad after $b s)" ($b -ge 0 -and $g -ge 0 -and $h -ge 0) (CrLine $x)
  CrDone }
function CrF5bLive {
  if($null -eq $global:CrF5){ if($global:CrF5Done){ return 'F5 already finished: nothing to do' }; return (CrCheck 'F5b' $false 'run CrF5aLive first') }
  $h = $global:CrF5; $x = $h.R; $s = $h.S
  'TEST F5 part b: on to 2 h (at most about 2400 CPU s per call)'
  if(-not (CrLongRun $h { CrF5Track } 7200)){ return ('{0} in standby on the live value for {1:N0} s so far, next: CrF5bLive again' -f $x, (CrSince $h.Start)) }
  $v = CrF "$s.Value"; $t = CrF "$x.T"
  CrCheck ("F5b $x not in sensor fault after {0:N0} s (7200) of a steady live value in standby (Mode_Ovr 2, Flat_Time 600): readings with T_Bad {1}, T_Fault {2}, Warn_Flat {3}, status bad {4}, not standby {5}, T off the sensor value twice in a row {6} (of {7}); sensor {8:N2}..{9:N2} degC; now {10} / {11} degC, status good" -f (CrSince $h.Start), $h.TBad, $h.TFault, $h.Warn, $h.Status, $h.Mode, $h.Diff, $h.N, $h.Lo, $h.Hi, $v, $t) ((CrSince $h.Start) -ge 7190 -and $h.N -gt 0 -and $h.TBad -eq 0 -and $h.TFault -eq 0 -and $h.Warn -eq 0 -and $h.Status -eq 0 -and $h.Mode -eq 0 -and $h.Diff -eq 0 -and (CrNear $v $t 0.05) -and -not (CrB "$s.Bad") -and -not (CrB "$x.T_BadIn") -and -not (CrB "$x.T_Bad")) (CrLine $x)
  $global:CrF5 = $null; $global:CrF5Done = $true
  CrDone }

function CrEnd {
  'END ' + (CrAhuLine) + ' | ' + (CrSchedLine)
  "RESULT: $($global:CrN - $global:CrBad) of $($global:CrN) checks passed" }
'confroom tests loaded, ' + $global:CrTagList.Count + ' values saved and restored per test'
