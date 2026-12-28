# Batch mixer tests, infrastructure and tests 1..8 (dosing).
# Dot-source in the simulator host ($sim, SimWait, SimSleep exist), at sim-speed 20:
#   tia.sh sim ". 'C:\batchmixer\test.ps1'"          defines the functions (the host keeps them)
#   tia.sh sim 'BmT1' ... 'BmT8'                       one test per command (each starts with BmHome)
# test2.ps1 and test3.ps1 use the same helpers. Durations are measured in the program ("G".Clock and the
# stopwatches of the phase blocks: RunSec, FltSec, OffSec ...): at scale 20 one read from outside costs about
# 0.8 s of CPU time, so an outside poll is only good for loose bounds. Each test writes
# results\results-<n>-<name>.txt (stimulus, every check with PASS / FAIL and its numbers, verdict).
param([string]$OutDir = 'C:\batchmixer\results')
$global:BmDir = $OutDir
New-Item -ItemType Directory -Force $BmDir | Out-Null
$sim.UpdateTagList()

# ---- values ----
function BmB([string]$k){ [bool]$sim.ReadBool($k) }
function BmI([string]$k){ [int]$sim.ReadInt16($k) }
function BmD([string]$k){ [long]$sim.ReadInt32($k) }
function BmF([string]$k){ [Math]::Round([double]$sim.ReadFloat($k), 3) }
function BmL([string]$k){ [Math]::Round([double]$sim.ReadDouble($k), 3) }      # LReal
function BmSetB([string]$k, $v){ $sim.WriteBool($k, [bool]$v) }
function BmSetI([string]$k, [int]$v){ $sim.WriteInt16($k, [int16]$v) }
function BmSetF([string]$k, [double]$v){ $sim.WriteFloat($k, [single]$v) }
function BmClock { try { BmL 'G.Clock' } catch { BmF 'G.ClockR' } }               # plant clock, s
function BmNear($a, $b, $tol){ [Math]::Abs([double]$a - [double]$b) -le $tol }

# ---- phases: 1 DOSE_A 2 DOSE_B 3 DOSE_C 4 AGITATE 5 TEMP 6 TRANSFER 7 CIP 8 PROCEDURE ----
# states: 0 IDLE 1 RUNNING 2 HOLDING 3 HELD 4 RESTARTING 5 COMPLETE 6 STOPPING 7 STOPPED 8 ABORTING 9 ABORTED
function BmCmd([int]$idx, [string]$cmd){
  if($cmd -notin 'Start','Hold','Restart','Stop','Abort','Reset','Ack','Accept','WtIn','WtOff'){ throw "BmCmd: unknown command $cmd" }
  BmSetB "G.Ph[$idx].Cmd$cmd" $true }
function BmState([int]$idx){ BmI "G.Ph[$idx].State" }
function BmWaitState([int]$idx, [int]$state, [double]$secs = 120){ SimWait { (BmState $idx) -eq $state } $secs 0 }
function BmWaitAny([int]$idx, [int[]]$states, [double]$secs = 120){ SimWait { (BmState $idx) -in $states } $secs 0 }

# ---- event log: objects after a mark (a mark = "G".LogN read before the stimulus) ----
function BmLogSince([long]$mark){
  $n = BmD 'G.LogN'
  $from = [Math]::Max($mark, $n - 200)
  for($j = $from; $j -lt $n; $j++){
    $ix = $j % 200
    [pscustomobject]@{ N = $j; Sec = (BmD "G.Log[$ix].Sec"); Code = (BmI "G.Log[$ix].Code"); Src = (BmI "G.Log[$ix].Src"); Val = (BmF "G.Log[$ix].Val") } } }

# ---- result files ----
if($null -eq $global:BmN){ $global:BmN = 0; $global:BmBad = 0 }
function BmBegin([int]$n, [string]$name, [string]$text){
  $global:BmCur = [ordered]@{ n = $n; name = $name; text = $text; started = (Get-Date).ToString('s'); clock0 = (BmClock); lines = New-Object System.Collections.ArrayList; pass = 0; fail = 0 }
  "TEST $n $name : $text" }
function BmNote([string]$text){ [void]$global:BmCur.lines.Add("     $text"); "     $text" }
function BmCheck([string]$text, [bool]$ok){
  $global:BmN++
  if($ok){ $global:BmCur.pass++ } else { $global:BmCur.fail++; $global:BmBad++ }
  $l = $(if($ok){ 'PASS ' } else { 'FAIL ' }) + $text
  [void]$global:BmCur.lines.Add($l)
  $l }
function BmSave {
  $c = $global:BmCur
  $v = $(if($c.fail -eq 0 -and $c.pass -gt 0){ 'PASS' } else { "FAIL ($($c.fail) of $($c.pass + $c.fail))" })
  $p = Join-Path $BmDir ("results-{0}-{1}.txt" -f $c.n, $c.name)
  $txt = @("test $($c.n) $($c.name)", "stimulus: $($c.text)", "started: $($c.started) (plant clock $($c.clock0) s, ended $(BmClock) s)", '') + $c.lines + @('', "verdict: $v ($($c.pass) of $($c.pass + $c.fail) checks passed)")
  [IO.File]::WriteAllLines($p, [string[]]$txt)
  "verdict $($c.n) $($c.name): $v -> $p" }

# ---- start state ----
$global:BmValves = 'XV_A1','XV_A2','XV_B1','XV_B2','XV_ST','XV_P1','XV_P2','XV_OUT','XV_CR','XV_CS'
$global:BmPosV = 'TCV_C','TCV_H'
$global:BmMotors = 'P_C','AG01','P_TR','P_CR','P_CS'
function BmModelHealthy {            # every fault and test input of the model off (BothOpenTicks is NOT reset: test 20 sums it)
  foreach($v in ($BmValves + $BmPosV)){ BmSetI "Plant.$($v)_Stuck" 0; BmSetF "Plant.$($v)_StuckPos" 0; BmSetF "Plant.$($v)_Block" 0.3 }
  BmSetF 'Plant.WJump' 0; BmSetB 'Plant.AgTrip' $false; BmSetB 'Plant.RetBlocked' $false; BmSetF 'Plant.Disturb' 0; BmSetF 'Plant.TtSecs' 0; BmSetF 'Plant.AgSecs' 0 }
function BmResetBothOpen { $sim.WriteInt32('Plant.BothOpenTicks', [int]0) }   # separate on purpose
function BmHome {
  # every phase to IDLE: abort the active ones (procedure first), acknowledge, reset
  foreach($i in 8,1,2,3,4,5,6,7){ BmSetB "G.Ph[$i].CmdAccept" $false; if((BmState $i) -in 1,2,3,4,6){ BmCmd $i 'Abort' } }
  # the faults of the model off BEFORE the wait: the ABORTING of a dose goes on until its end weight is final, and through a valve stuck open (test 5 c) it never is
  BmModelHealthy; foreach($d in ($BmValves + $BmPosV + $BmMotors)){ BmSetB "$d.OpReset" $true }
  [void](SimWait { @(1..8 | ? { (BmState $_) -notin 0,5,7,9 }).Count -eq 0 } 60 0)
  foreach($i in 8,1,2,3,4,5,6,7){ if((BmState $i) -ne 0){ BmCmd $i 'Ack'; SimSleep 0.3; BmCmd $i 'Reset' } }
  $idle = SimWait { @(1..8 | ? { (BmState $_) -ne 0 }).Count -eq 0 } 30 0
  for($i = 1; $i -le 8; $i++){ 1..4 | % { BmSetF "G.Ph[$i].P[$_]" 0 }; BmSetI "G.Ph[$i].Reason" 0 }
  # model: faults off, vessel empty at 20 degC, stocks A / B 4000 kg, C 150 kg, pipes empty
  BmModelHealthy
  BmSetF 'Plant.Vessel' 0; BmSetF 'Plant.VesselT' 20; BmSetF 'Plant.StockA' 4000; BmSetF 'Plant.StockB' 4000; BmSetF 'Plant.StockC' 150; BmSetF 'Plant.P1' 0; BmSetF 'Plant.P2' 0
  BmSetB 'Plant.ClrModel' $true
  # a latched over-temperature trip (test 12) is acknowledged only when the vessel is cool again; the Ack above came too early for it
  if((BmB 'G.OtTrip')){ [void](SimWait { (BmF 'TT01.Pv') -lt 30 } 30 3); BmCmd 5 'Ack'; [void](SimWait { -not (BmB 'G.OtTrip') } 10 0) }
  SimSleep 5                         # valves of a cleared fault travel back to their fail position
  # devices in auto and reset
  foreach($d in ($BmValves + $BmPosV + $BmMotors)){ BmSetI "$d.OpMode" 2; BmSetB "$d.OpReset" $true }
  BmSetI 'TIC01.OpMode' 1; BmSetF 'TIC01.OpOut' 0
  BmSetI 'G.DecisionPh' 0; BmSetI 'G.Route' 0; BmSetI 'G.RouteWait' 0
  BmSetB 'Ilk.SetClean' $true
  try { BmSetI 'Rcp.UserLevel' 1 } catch { try { $sim.WriteInt32('Rcp.UserLevel', [int]1) } catch {} }
  try { BmSetI 'Rcp.UserId' 1 } catch { try { $sim.WriteInt32('Rcp.UserId', [int]1) } catch {} }
  $empty = SimWait { (BmF 'WT01.Pv') -lt 1.0 -and (BmB 'G.OutletClosed') -and -not (BmB 'G.DoseActive') } 60 2
  $flt = @(($BmValves + $BmPosV + $BmMotors) | ? { BmB "$_.Fault" })
  "home: phases idle $($idle -ge 0), vessel empty and closed $($empty -ge 0), faulted devices: $($flt -join ' '), clean $(BmB 'G.Clean'), over-temperature trip $(BmB 'G.OtTrip')" }

# ---- dosing helpers ----
$global:BmMat = @{ 1 = 'A'; 2 = 'B'; 3 = 'C' }
function BmDoseStart([int]$idx, [double]$kg, [double]$tol = 0){
  BmSetF "G.Ph[$idx].P[1]" $kg; BmSetF "G.Ph[$idx].P[2]" $tol; BmCmd $idx 'Start'; SimSleep 0.5
  BmState $idx }
function BmDoseVals([int]$idx){
  $m = 'Dose' + $BmMat[$idx]
  [pscustomobject]@{ State = (BmState $idx); Final = (BmF "$m.FinalW"); Err = (BmF "$m.Err"); Tol = (BmF "$m.Tol"); Tgt = (BmF "$m.Tgt");
    RunSec = (BmF "$m.RunSec"); InFlight = (BmF "$m.InFlight"); Holds = (BmI "G.Ph[$idx].Holds"); HoldSec = (BmF "G.Ph[$idx].HoldSec");
    Alarms = (BmI "G.Ph[$idx].Alarms"); Cause = (BmI "G.Ph[$idx].HoldCause"); Decision = (BmI "G.Ph[$idx].Decision"); Pulses = (BmI "$m.Pulses") } }
function BmWaitStep([int]$idx, [int]$step, [double]$minNet, [double]$secs = 300){
  $m = 'Dose' + $BmMat[$idx]
  SimWait { (BmI "G.Ph[$idx].StepNo") -eq $step -and (BmF "$m.Net") -ge $minNet } $secs 0 }

# ================= tests 1..8 =================
function BmT1 {
  BmHome
  BmBegin 1 'dose-a-300' 'DOSE_A 300 kg from an empty vessel (in-flight as learned so far)'
  $mk = BmD 'G.LogN'
  $s = BmDoseStart 1 300
  BmCheck "START accepted: state $s (1 RUNNING)" ($s -eq 1)
  [void](BmWaitAny 1 @(3,5,7,9) 400)
  $v = BmDoseVals 1
  $alm = @(BmLogSince $mk | ? { $_.Src -eq 1 -and ($_.Code -eq 9 -or $_.Code -eq 4) }).Count
  BmCheck "COMPLETE: state $($v.State) (5)" ($v.State -eq 5)
  BmCheck "final $($v.Final) kg within 300 +-1.5 (error $($v.Err) kg, tolerance $($v.Tol))" ((BmNear $v.Final 300 1.5))
  BmCheck "COMPLETE within 150 s: $($v.RunSec) s from START (measured in the program)" ($v.RunSec -gt 0 -and $v.RunSec -le 150)
  BmCheck "no alarm: Alarms $($v.Alarms), alarm events $alm, holds $($v.Holds), pulses $($v.Pulses)" ($v.Alarms -eq 0 -and $alm -eq 0 -and $v.Holds -eq 0)
  BmNote "in-flight after the dose $($v.InFlight) kg"
  BmSave }

function BmT2 {
  BmHome
  BmBegin 2 'inflight-learning' 'three doses of 300 kg A from in-flight 0, vessel not emptied between them'
  BmSetF 'DoseA.InFlight' 0; SimSleep 0.3
  $e = @(); $f = @()
  for($k = 1; $k -le 3; $k++){
    if($k -gt 1){ BmCmd 1 'Reset'; [void](BmWaitState 1 0 10) }
    $if0 = BmF 'DoseA.InFlight'
    [void](BmDoseStart 1 300)
    [void](BmWaitAny 1 @(3,5,7,9) 400)
    $v = BmDoseVals 1
    $e += $v.Err; $f += $v.InFlight
    BmCheck "dose $($k): COMPLETE (state $($v.State)), final $($v.Final) kg, error $($v.Err) kg, in-flight used $if0 -> learned $($v.InFlight) kg" ($v.State -eq 5)
  }
  BmCheck "|error| dose 3 $([Math]::Abs($e[2])) < dose 1 $([Math]::Abs($e[0])) and <= 0.5 kg" ([Math]::Abs($e[2]) -lt [Math]::Abs($e[0]) -and [Math]::Abs($e[2]) -le 0.5)
  BmCheck "learned in-flight $($f[2]) kg within 0.4 .. 1.0 (steps of at most 0.3 kg: $($f -join ' -> '))" ($f[2] -ge 0.4 -and $f[2] -le 1.0)
  BmSave }

function BmT3 {
  BmHome
  BmBegin 3 'hold-restart' 'DOSE_A 300 kg, HOLD in coarse feed (net > 50 kg), 60 s HELD, RESTART'
  [void](BmDoseStart 1 300)
  $c = BmWaitStep 1 4 50 200
  BmCheck "coarse feed reached (net $(BmF 'DoseA.Net') kg after $c s)" ($c -ge 0)
  BmCmd 1 'Hold'
  $h = BmWaitState 1 3 60
  $off = BmF 'DoseA.OffSec'; $cls = BmF 'DoseA.ClsSec'; $w0 = BmF 'DoseA.HoldWt'; $w3 = BmF 'DoseA.HoldW3'
  BmCheck "HELD ($h s); device outputs off $off s after HOLD (<= 1 s, stopwatch in the program); closed limits after $cls s (valve stroke of the model)" ($h -ge 0 -and $off -le 1.0 -and -not (BmB 'XV_A1.Out') -and -not (BmB 'XV_A2.Out'))
  SimSleep 60
  $w60 = BmF 'WT01.Pv'
  BmCheck "weight at HOLD $w0, 3 s later $w3 (material in flight <= 10 kg: $([Math]::Round($w3 - $w0, 2))), 60 s later $w60 (still within 3 kg of the 3 s value: the rest of the pipe and the filter)" (($w3 - $w0) -le 10 -and (BmNear $w60 $w3 3))
  BmCheck "target and tare frozen: target $(BmF 'DoseA.Tgt') (300), tare $(BmF 'DoseA.TareW')" ((BmNear (BmF 'DoseA.Tgt') 300 0.01))
  BmCmd 1 'Restart'; [void](SimWait { (BmState 1) -ne 3 } 10 0)      # out of HELD first, or the wait below ends at once with the old state
  [void](BmWaitAny 1 @(3,5,7,9) 400)
  $v = BmDoseVals 1
  BmCheck "COMPLETE after RESTART (state $($v.State)), final $($v.Final) kg in tolerance (error $($v.Err), tolerance $($v.Tol))" ($v.State -eq 5 -and [Math]::Abs($v.Err) -le $v.Tol)
  BmCheck "hold recorded: Holds $($v.Holds) (1), HoldSec $($v.HoldSec) s (60 s HELD + HOLDING + reads: 60 .. 75)" ($v.Holds -eq 1 -and $v.HoldSec -ge 60 -and $v.HoldSec -le 75)
  BmSave }

function BmT4 {
  BmHome
  BmBegin 4 'abort' 'DOSE_A 300 kg, ABORT in coarse feed; START before RESET; RESET before ACK'
  [void](BmDoseStart 1 300)
  [void](BmWaitStep 1 4 50 200)
  BmCmd 1 'Abort'
  $a = BmWaitState 1 9 60
  $off = BmF 'DoseA.OffSec'
  BmCheck "ABORTED ($a s); outputs off $off s after ABORT (<= 1 s, stopwatch in the program); now: XV_A1 $(BmB 'XV_A1.Out'), XV_A2 $(BmB 'XV_A2.Out'), commands $(BmB 'G.DoseACoarse') $(BmB 'G.DoseAFine')" ($a -ge 0 -and $off -le 1.0 -and -not (BmB 'XV_A1.Out') -and -not (BmB 'XV_A2.Out') -and -not (BmB 'G.DoseACoarse') -and -not (BmB 'G.DoseAFine'))
  $n0 = BmI 'G.Ph[1].RefCnt'
  BmCmd 1 'Start'; SimSleep 0.5
  BmCheck "START in ABORTED refused: state $(BmState 1) (9), Refused $(BmI 'G.Ph[1].Refused') (101), RefCnt $n0 -> $(BmI 'G.Ph[1].RefCnt')" ((BmState 1) -eq 9 -and (BmI 'G.Ph[1].Refused') -eq 101)
  BmCmd 1 'Reset'; SimSleep 0.5
  BmCheck "RESET before ACK refused: state $(BmState 1) (9), Refused $(BmI 'G.Ph[1].Refused') (611 = RESET, cause not acknowledged)" ((BmState 1) -eq 9 -and (BmI 'G.Ph[1].Refused') -eq 611)
  BmCmd 1 'Ack'; SimSleep 0.3; BmCmd 1 'Reset'
  $r = BmWaitState 1 0 10
  $s = BmDoseStart 1 300
  BmCheck "ACK + RESET: IDLE ($r s); START taken again: state $s (1)" ($r -ge 0 -and $s -eq 1)
  BmCmd 1 'Abort'; [void](BmWaitState 1 9 30)
  BmSave }

function BmT5 {
  BmHome
  BmBegin 5 'stuck-valve' 'XV_A1 plug stuck closed; XV_A1 partly blocked (flow x 0.3); XV_A1 stem stuck at 30 % without limits'
  # a) plug stuck closed: the actuator and its limits move, no flow through the coarse valve
  BmSetI 'Plant.XV_A1_Stuck' 1
  $mk = BmD 'G.LogN'
  [void](BmDoseStart 1 300)
  $h = BmWaitState 1 3 120
  $v = BmDoseVals 1; $fs = BmF 'DoseA.FltSec'
  BmCheck "a) stuck closed: HELD ($h s), cause $($v.Cause) (2 no flow) after $fs s of feed (<= 10 s, measured in the program), decision $($v.Decision) (3)" ($h -ge 0 -and $v.Cause -eq 2 -and $fs -le 10 -and $v.Decision -eq 3)
  # b) partly blocked: coarse flow x 0.3 (1.3 kg/s with the fine valve, > 20 % of 3.4): no "no flow", the time-out
  BmHome
  $pa = BmF "DoseA.PreAct"; $exp = [Math]::Round(1.5 * ((300 - $pa) / 3.0 + $pa / 0.4) + 30, 1)
  BmSetI 'Plant.XV_A1_Stuck' 4; BmSetF 'Plant.XV_A1_Block' 0.3
  $mk = BmD 'G.LogN'
  [void](BmDoseStart 1 300)
  $h = BmWaitState 1 3 500
  $v = BmDoseVals 1; $fs = BmF 'DoseA.FltSec'
  $nf = @(BmLogSince $mk | ? { $_.Code -eq 3 -and $_.Src -eq 1 -and $_.Val -eq 2 }).Count
  BmCheck "b) blocked x 0.3: HELD ($h s), cause $($v.Cause) (1 time-out) after $fs s of feed (formula $exp s +-5), no-flow holds $nf (0), net $(BmF 'DoseA.Net') kg" ($h -ge 0 -and $v.Cause -eq 1 -and (BmNear $fs $exp 5) -and $nf -eq 0)
  # c) stem stuck at 30 % without limit switches: the valve's own travel fault (15 s) -> device fault
  BmHome
  BmSetF 'Plant.XV_A1_StuckPos' 30; BmSetI 'Plant.XV_A1_Stuck' 3
  [void](BmDoseStart 1 300)
  $h = BmWaitAny 1 @(2,3) 120
  $c = BmI 'G.Ph[1].HoldCause'
  [void](BmWaitState 1 3 30)
  BmCheck "c) stuck at 30 % without limits: hold ($h s), cause $c (4 device fault), XV_A1 Fault $(BmB 'XV_A1.Fault') code $(BmI 'XV_A1.FaultCode') (1 not opened), state $(BmState 1) (3 HELD; HOLDING may end by its 10 s limit: the valve never shows closed)" ($h -ge 0 -and $c -eq 4 -and (BmB 'XV_A1.Fault') -and (BmState 1) -eq 3)
  BmSave }

function BmT6 {
  BmHome
  BmBegin 6 'tank-empty' 'DOSE_A 300 kg, tank A emptied to 60 kg (heel 50) in coarse feed; then START with 200 kg stock'
  [void](BmDoseStart 1 300)
  [void](BmWaitStep 1 4 30 200)
  BmSetF 'Plant.StockA' 60
  $h = BmWaitState 1 3 120
  $v = BmDoseVals 1
  BmCheck "HELD ($h s), cause $($v.Cause) (2 no flow), decision $($v.Decision) (3) offered, DecisionPh $(BmI 'G.DecisionPh') (1)" ($h -ge 0 -and $v.Cause -eq 2 -and $v.Decision -eq 3 -and (BmI 'G.DecisionPh') -eq 1)
  BmCmd 1 'Abort'; [void](BmWaitState 1 9 30); BmCmd 1 'Ack'; SimSleep 0.3; BmCmd 1 'Reset'; [void](BmWaitState 1 0 10)
  BmSetF 'Plant.StockA' 200
  [void](SimWait { (BmF 'LT_A.Pv') -lt 205 } 30 2)
  $s = BmDoseStart 1 300
  BmCheck "stock $(BmF 'LT_A.Pv') kg (needs 50 + 315): START refused, state $s (0), Refused $(BmI 'G.Ph[1].Refused') (102 = START, stock too low)" ($s -eq 0 -and (BmI 'G.Ph[1].Refused') -eq 102)
  BmSave }

function BmT7 {
  BmHome
  BmBegin 7 'weighing-fault' 'DOSE_A 300 kg, load cell jump +50 kg in fine feed'
  $mk = BmD 'G.LogN'
  [void](BmDoseStart 1 300)
  $f = BmWaitStep 1 5 0 300
  BmSetF 'Plant.WJump' 50
  $h = BmWaitAny 1 @(2,3) 30
  $c = BmI 'G.Ph[1].HoldCause'
  SimSleep 20
  $done = @(BmLogSince $mk | ? { $_.Code -eq 1 -and $_.Src -eq 1 -and $_.Val -eq 5 }).Count
  BmCheck "fine feed reached ($f s); jump: hold ($h s), cause $c (3 weighing fault), 20 s later state $(BmState 1) (3 HELD), COMPLETE events $done (0)" ($f -ge 0 -and $h -ge 0 -and $c -eq 3 -and (BmState 1) -eq 3 -and $done -eq 0)
  BmSave }

function BmT8 {
  BmHome
  BmBegin 8 'dose-b-c' 'DOSE_B 250 kg, then DOSE_C 5 kg (pump 100 % / 20 %)'
  [void](BmDoseStart 2 250)
  [void](BmWaitAny 2 @(3,5,7,9) 500)
  $v = BmDoseVals 2
  BmCheck "B: COMPLETE (state $($v.State)) in $($v.RunSec) s (<= 180), final $($v.Final) kg, error $($v.Err) within +-$($v.Tol), holds $($v.Holds)" ($v.State -eq 5 -and $v.RunSec -le 180 -and [Math]::Abs($v.Err) -le $v.Tol -and $v.Holds -eq 0)
  [void](BmDoseStart 3 5)
  [void](BmWaitAny 3 @(3,5,7,9) 300)
  $v = BmDoseVals 3
  BmCheck "C: COMPLETE (state $($v.State)) in $($v.RunSec) s (<= 60), final $($v.Final) kg, error $($v.Err) within +-$($v.Tol), pulses $($v.Pulses), holds $($v.Holds)" ($v.State -eq 5 -and $v.RunSec -le 60 -and [Math]::Abs($v.Err) -le $v.Tol -and $v.Holds -eq 0)
  BmNote "stocks now: B $(BmF 'Plant.StockB') kg, C $(BmF 'Plant.StockC') kg; in-flight B $(BmF 'DoseB.InFlight'), C $(BmF 'DoseC.InFlight')"
  BmSave }

function BmAll1 { BmT1; BmT2; BmT3; BmT4; BmT5; BmT6; BmT7; BmT8; "checks: $BmN, failed: $BmBad" }
'test.ps1 loaded: BmT1 .. BmT8, BmHome, results to ' + $BmDir
