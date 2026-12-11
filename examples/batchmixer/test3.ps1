# Batch mixer, tests of recipes, procedure, batch report: BmT13 .. BmT20, BmT23.
# Needs the infra of test.ps1 dot-sourced first: BmB BmI BmD BmF, BmSetB BmSetI BmSetF, BmCmd, BmState,
# BmWaitState, BmHome, BmBegin, BmCheck, BmSave, BmLogSince; SimWait / SimSleep of the host. Run at sim-speed 20.
#   tia.sh sim ". 'C:\<folder>\test.ps1'"; tia.sh sim ". 'C:\<folder>\test3.ps1'"
# A full batch is up to 2.5 h of plant time (8 min of waiting at scale 20), one command must return within about
# 100 s: the long tests are three functions sharing $global: state, called one per command:
#   BmT13Start, then BmT13Poll until it returns a line starting 'done' (or 'held': look, then decide), BmT13Check.
#   The same for 14, 15 (full batches), 17 (power loss twice) and 18 (report sums).
#   BmT16, BmT19, BmT20, BmT23: one command each.
# No timing precision work: a time check only shows the time exists and roughly fits (bounds named in
# the check text). Each test batch's report goes to results\report-<test>.txt (BmReportDump).

if($null -eq $global:BmDir){ $global:BmDir = 'C:\batchmixer\results' }
New-Item -ItemType Directory -Force $global:BmDir | Out-Null
$global:BmRcpNames = @{}
try { $j = Get-Content -Raw (Join-Path $PSScriptRoot 'rcp_names.json') | ConvertFrom-Json
      $j.PSObject.Properties | % { $global:BmRcpNames[[int]$_.Name] = $_.Value } } catch {}

# ---- helpers (prefix Bm3 / Bm, none of test.ps1's names) ----
function Bm3Pulse([string]$k){ BmSetB $k $true; [void](SimWait { -not (BmB $k) } 5 0) }
function Bm3Clock { [double]$sim.ReadDouble('G.Clock') }                 # LReal plant clock, s
function Bm3Tol([int]$ph, [double]$m){                                    # dose tolerance rule, kg
  if($ph -eq 3){ [Math]::Max(0.02 * $m, 0.1) } else { [Math]::Max(0.005 * $m, 1.0) } }
function Bm3PhName([int]$ph){ @('-', 'DOSE_A', 'DOSE_B', 'DOSE_C', 'AGITATE', 'TEMP', 'TRANSFER', 'CIP', 'PROC')[$ph] }
function Bm3StName([int]$s){ @('IDLE', 'RUNNING', 'HOLDING', 'HELD', 'RESTARTING', 'COMPLETE', 'STOPPING', 'STOPPED', 'ABORTING', 'ABORTED')[$s] }
function Bm3ChkLine { $l = 1..8 | % { $(if(BmB "Proc.Chk[$_]"){ "$_ ok" } else { "$_ no(" + (BmI "Proc.ChkWhy[$_]") + ')' }) }
  'checks: ' + ($l -join ', ') + '; all ' + (BmB 'Proc.ChkAll') }
function BmBatchStatus {
  $i = BmI 'Proc.StepIdx'; $n = BmI 'Proc.StepN'; $ph = BmI 'Proc.StepPh'; $s8 = BmState 8
  $line = "proc $(Bm3StName $s8), step $i/$n $(Bm3PhName $ph) stage $(BmI 'Proc.StageNo')"
  if($ph -ge 1){ $line += " (phase $(Bm3StName (BmState $ph)), target $(BmF "G.Ph[$ph].Target"), actual $(BmF "G.Ph[$ph].Actual"))" }
  $line + ", weight $(BmF 'G.Weight') kg, T $(BmF 'TT01.Pv') degC, clock $([Math]::Round((Bm3Clock), 0)) s" }

# load a control recipe: id, size -> "taken" or why
function BmRcpLoad([int]$id, [double]$size){
  BmSetI 'Rcp.SelId' $id; BmSetF 'Rcp.SelSize' $size; $n0 = BmI 'Rcp.LoadCnt'
  Bm3Pulse 'Rcp.OpLoad'; [void](SimWait { (BmI 'Rcp.LoadCnt') -ne $n0 -or (BmI 'Rcp.LoadWhy') -ne 0 } 3 0)
  if((BmI 'Rcp.LoadCnt') -ne $n0){ "taken: recipe $id size $size kg, CrOk $(BmB 'Rcp.CrOk')" } else { "refused: why $(BmI 'Rcp.LoadWhy')" } }

# expected duration of the running copy (sum of the step times, rough plant rates):
# dose (m - preact) / (coarse + fine) + preact / fine + 15 s (tare, settle); TEMP |sp - previous sp| / rate + soak;
# AGITATE its time; TRANSFER m / 3 kg/s + 40 s (pump delay, run-on)
function BmExpectSec {
  $n = BmI 'Proc.Rc.N'; $sum = 0.0; $tPrev = 20.0; $m = BmF 'Proc.Rc.Size'
  for($s = 1; $s -le $n; $s++){
    $ph = BmI "Proc.Rc.S[$s].Ph"; $v1 = BmF "Proc.Rc.S[$s].V[1]"; $v2 = BmF "Proc.Rc.S[$s].V[2]"; $v3 = BmF "Proc.Rc.S[$s].V[3]"
    switch($ph){
      1 { $sum += [Math]::Max(0, $v1 - 8) / 3.4 + [Math]::Min($v1, 8) / 0.4 + 15 }
      2 { $sum += [Math]::Max(0, $v1 - 6) / 2.3 + [Math]::Min($v1, 6) / 0.3 + 15 }
      3 { $sum += [Math]::Max(0, $v1 - 0.5) / 0.2 + [Math]::Min($v1, 0.5) / 0.04 + 15 }
      4 { $sum += $v2 * 60 + 5 }
      5 { $sum += [Math]::Abs($v1 - $tPrev) / $v2 * 60 + $v3 * 60; $tPrev = $v1 }
      6 { $sum += $m / 3.0 + 40 }
    } }
  [Math]::Round($sum, 0) }

# a batch from home: load, start checks, START. Stores the start state in $global:BmBt.
function BmBatchGo([int]$no, [string]$name, [int]$id, [double]$size, [string]$text){
  BmBegin $no $name $text
  BmHome
  $ld = BmRcpLoad $id $size
  [void](SimWait { BmB 'Proc.ChkAll' } 20 1)
  $chk = Bm3ChkLine
  $global:BmBt = @{ no = $no; name = $name; id = $id; size = $size; t0 = (Bm3Clock); logN = (BmD 'G.LogN')
    stockA = (BmF 'Plant.StockA'); stockB = (BmF 'Plant.StockB'); stockC = (BmF 'Plant.StockC')
    totA = (BmF 'Rep.TotA'); totB = (BmF 'Rep.TotB'); totC = (BmF 'Rep.TotC') }
  BmCmd 8 Start
  $r = SimWait { (BmState 8) -eq 1 } 10 0
  BmCheck "recipe $id ($($global:BmRcpNames[$id])) at $size kg loaded, start checks all passed, START taken ($ld; $chk)" ($r -ge 0)
  $global:BmBt.expect = BmExpectSec
  $global:BmBt.bno = BmI 'Rep.Cur.BNo'
  "started: batch B$(BmD 'Rep.Cur.BDate')-$('{0:d3}' -f $global:BmBt.bno), expected about $($global:BmBt.expect) s of plant time; " + (BmBatchStatus) }

# wait up to $cpu s of CPU time (default 1500 = 75 s at scale 20) for the end of the batch or a hold
function BmBatchPoll([double]$cpu = 1500){
  $r = SimWait { $s = BmState 8; $s -eq 3 -or $s -eq 5 -or $s -eq 7 -or $s -eq 9 } $cpu 0
  $s = BmState 8
  if($s -eq 5 -or $s -eq 7 -or $s -eq 9){ return 'done: ' + (BmBatchStatus) }
  if($s -eq 3){ return "held (cause $(BmI 'G.Ph[8].HoldCause'), phase $(BmI 'Proc.HoldPh') cause $(BmI 'Proc.HoldWhy'), decision on phase $(BmI 'G.DecisionPh')): " + (BmBatchStatus) }
  'running: ' + (BmBatchStatus) }

# the newest closed record as a text file: results\report-<test>.txt; $h = history index (0 newest)
function BmReportDump([string]$test, [int]$h = 0){
  $p = "Rep.Hist[$h]"; $id = BmI "$p.RcpId"
  $res = @('open', 'complete', 'aborted', 'stopped')[[Math]::Min(3, [Math]::Max(0, (BmI "$p.Result")))]
  $L = @("Batch B$(BmD "$p.BDate")-$('{0:d3}' -f (BmI "$p.BNo"))   recipe $id $($global:BmRcpNames[$id]) version $(BmI "$p.RcpVer")   size $(BmF "$p.Size") kg",
    "start $(BmD "$p.StartHms") (clock $(BmD "$p.StartSec") s)   end $(BmD "$p.EndHms") (clock $(BmD "$p.EndSec") s)   duration $((BmD "$p.EndSec") - (BmD "$p.StartSec")) s   operator $(BmI "$p.UserId")",
    "result $res   reason $(BmI "$p.Reason") (phase $(BmI "$p.ReasonPh"), operator reason $(BmI "$p.ReasonOp"))   holds $(BmI "$p.Holds") ($(BmF "$p.HoldSec") s)",
    '', 'step  phase      target    actual    dev       dev %    dur s    holds  hold s  alarms  op.acts')
  $ns = BmI "$p.NSteps"
  for($s = 1; $s -le $ns; $s++){ $q = "$p.Stp[$s]"
    $L += '{0,4}  {1,-9} {2,9:n2} {3,9:n2} {4,9:n2} {5,8:n2} {6,8:n0} {7,6} {8,7:n0} {9,7} {10,8}' -f $s, (Bm3PhName (BmI "$q.Ph")), (BmF "$q.Target"),
      (BmF "$q.Actual"), (BmF "$q.DevKg"), (BmF "$q.DevPct"), (BmF "$q.Dur"), (BmI "$q.Holds"), (BmF "$q.HoldSec"), (BmI "$q.Alarms"), (BmI "$q.OpActs") }
  $L += '', "consumption A $(BmF "$p.ConsA") kg, B $(BmF "$p.ConsB") kg, C $(BmF "$p.ConsC") kg; vessel before transfer $(BmF "$p.MassPre") kg",
    "totals since $(BmD 'Rep.TotSince'): A $(BmF 'Rep.TotA') kg, B $(BmF 'Rep.TotB') kg, C $(BmF 'Rep.TotC') kg, $(BmD 'Rep.TotBatches') batches"
  $f = Join-Path $global:BmDir "report-$test.txt"
  [IO.File]::WriteAllLines($f, [string[]]$L)
  "report -> $f" }

# the checks of a full batch (tests 13..15, 17): complete, doses in tolerance, temperatures and soaks, < 5 kg left,
# report complete, done within 1.3 x the sum of the step times
function BmBatchCheckStd([string]$test){
  $p = 'Rep.Hist[0]'
  BmCheck "batch COMPLETE, record closed 'complete' (state $(Bm3StName (BmState 8)), result $(BmI "$p.Result"), batch no $(BmI "$p.BNo") = $($global:BmBt.bno))" ((BmState 8) -eq 5 -and (BmI "$p.Result") -eq 1 -and (BmI "$p.BNo") -eq $global:BmBt.bno)
  $n = BmI 'Proc.StepN'; $ns = BmI "$p.NSteps"
  $okRec = ($ns -eq $n) -and ((BmD "$p.EndSec") -gt (BmD "$p.StartSec")) -and ((BmD "$p.BDate") -gt 20000000)
  for($s = 1; $s -le $ns; $s++){ if((BmI "$p.Stp[$s].Ph") -ne (BmI "Proc.Rc.S[$s].Ph") -or (BmF "$p.Stp[$s].Dur") -le 0){ $okRec = $false } }
  BmCheck "report complete: $ns of $n step records, phases as the recipe, every step with a duration, date $(BmD "$p.BDate"), start / end $(BmD "$p.StartHms") / $(BmD "$p.EndHms")" $okRec
  for($s = 1; $s -le $ns; $s++){ $ph = BmI "$p.Stp[$s].Ph"; $tg = BmF "$p.Stp[$s].Target"; $ac = BmF "$p.Stp[$s].Actual"
    if($ph -ge 1 -and $ph -le 3){ $tol = Bm3Tol $ph $tg
      BmCheck "step $s $(Bm3PhName $ph): $ac kg for $tg kg, deviation $(BmF "$p.Stp[$s].DevKg") kg within +-$([Math]::Round($tol, 2)) kg" ([Math]::Abs($ac - $tg) -le $tol) }
    if($ph -eq 5){ $soak = BmF "Proc.Rc.S[$s].V[3]"
      BmCheck "step $s TEMP: $ac degC at the end for $tg degC (within 2 K), step $(BmF "$p.Stp[$s].Dur") s >= soak $($soak * 60) s" ([Math]::Abs($ac - $tg) -le 2.0 -and (BmF "$p.Stp[$s].Dur") -ge $soak * 60) } }
  $w = BmF 'G.Weight'
  BmCheck "vessel after transfer $w kg (< 5 kg)" ($w -lt 5.0)
  $dur = (BmD "$p.EndSec") - (BmD "$p.StartSec"); $lim = 1.3 * $global:BmBt.expect
  BmCheck "duration $dur s <= 1.3 x sum of step times $($global:BmBt.expect) s = $([Math]::Round($lim, 0)) s (rough rates, a loose bound)" ($dur -le $lim)
  BmReportDump $test }

# ---- 13 .. 15: a full batch of each recipe at nominal size ----
function BmT13Start { BmBatchGo 13 'base-syrup' 1 800 'BASE-SYRUP at nominal size 800 kg: A 520, B 260, C 20, heat 75 degC 1 K/min soak 10 min, cool 35 degC 0.5 K/min, transfer P1' }
function BmT13Poll { BmBatchPoll }
function BmT13Check { BmBatchCheckStd 'T13'; BmSave }
function BmT14Start { BmBatchGo 14 'light-blend' 2 600 'LIGHT-BLEND at nominal size 600 kg: A 540, B 57, C 3, mix 5 min at 60 %, transfer P2' }
function BmT14Poll { BmBatchPoll }
function BmT14Check { BmBatchCheckStd 'T14'; BmSave }
function BmT15Start { BmBatchGo 15 'cooked-mix' 3 700 'COOKED-MIX at nominal size 700 kg: B 350, heat 85 degC 1 K/min soak 20 min, A 330 dosed hot, C 20, cool 40 degC 0.5 K/min, transfer P1' }
function BmT15Poll { BmBatchPoll }
function BmT15Check { BmBatchCheckStd 'T15'; BmSave }

# ---- 16: BASE-SYRUP at 500 kg: scaled targets, doses in tolerance (dosing part only, then STOP) ----
function BmT16 {
  BmBegin 16 'scaled' 'BASE-SYRUP at 500 kg: control recipe targets 325 / 162.5 / 12.5 kg (temperatures, rates, times unscaled); run the dosing steps, then STOP'
  BmHome
  $ld = BmRcpLoad 1 500
  $a = BmF 'Rcp.CR.S[1].V[1]'; $b = BmF 'Rcp.CR.S[3].V[1]'; $c = BmF 'Rcp.CR.S[4].V[1]'; $t = BmF 'Rcp.CR.S[6].V[1]'; $r = BmF 'Rcp.CR.S[6].V[2]'; $sk = BmF 'Rcp.CR.S[6].V[3]'
  BmCheck "control recipe ($ld): A $a (325), B $b (162.5), C $c (12.5); TEMP 75 / 1 / 10 kept: $t / $r / $sk" ([Math]::Abs($a - 325) -lt 0.01 -and [Math]::Abs($b - 162.5) -lt 0.01 -and [Math]::Abs($c - 12.5) -lt 0.01 -and $t -eq 75 -and $r -eq 1 -and $sk -eq 10)
  $x = BmRcpLoad 1 900
  BmCheck "size 900 kg (outside 300..850) refused: $x" ($x -like 'refused: why 1*')
  [void](BmRcpLoad 1 500)
  [void](SimWait { BmB 'Proc.ChkAll' } 20 1)
  $global:BmBt = @{ bno = 0 }
  BmCmd 8 Start
  $r0 = SimWait { (BmState 8) -eq 1 } 10 0
  BmCheck "START taken ($(Bm3ChkLine))" ($r0 -ge 0)
  $r1 = SimWait { (BmI 'Proc.StepIdx') -ge 5 -or (BmState 8) -eq 3 } 1500 0
  $st1 = BmBatchStatus
  BmCmd 8 Stop
  [void](SimWait { (BmState 8) -eq 7 } 30 0)
  $p = 'Rep.Hist[0]'
  BmCheck "dosing steps done ($st1), then STOP: STOPPED, record closed 'stopped' (result $(BmI "$p.Result"))" ($r1 -ge 0 -and (BmState 8) -eq 7 -and (BmI "$p.Result") -eq 3)
  foreach($s in 1, 3, 4){ $ph = BmI "$p.Stp[$s].Ph"; $tg = BmF "$p.Stp[$s].Target"; $ac = BmF "$p.Stp[$s].Actual"; $tol = Bm3Tol $ph $tg
    BmCheck "step $s $(Bm3PhName $ph): target $tg kg, actual $ac kg, within +-$([Math]::Round($tol, 2)) kg" ([Math]::Abs($ac - $tg) -le $tol) }
  BmReportDump 'T16'
  BmCmd 8 Reset
  [void](SimWait { (BmState 8) -eq 0 } 10 0)
  BmCheck "RESET: procedure and phases IDLE (states $((1..8 | % { BmState $_ }) -join ' '))" (@(1..6 + 8 | ? { (BmState $_) -ne 0 }).Count -eq 0)
  BmSave }

# ---- 17: power loss (CPU STOP -> RUN) mid-dose and mid-soak; RESTART completes the batch ----
function Bm3PowerCycle {
  $sim.Stop(); $sw = [Diagnostics.Stopwatch]::StartNew()
  while("$($sim.OperatingState)" -ne 'Stop' -and $sw.Elapsed.TotalSeconds -lt 30){ Start-Sleep -Milliseconds 200 }
  $sim.Run()
  while("$($sim.OperatingState)" -ne 'Run' -and $sw.Elapsed.TotalSeconds -lt 60){ Start-Sleep -Milliseconds 200 }
  [void](SimWait { $true } 1 0.5)                 # a few cycles in RUN
  "$($sim.OperatingState)" }
function BmT17Start {
  $o = BmBatchGo 17 'power-loss' 1 800 'BASE-SYRUP 800 kg; CPU STOP -> RUN in coarse feed of A (net > 150 kg) and in the 75 degC soak: HELD, outputs off, tare / dosed mass / soak timer / record kept; RESTART completes the batch in tolerance'
  $r = SimWait { (BmI 'Proc.StepIdx') -eq 1 -and (BmF 'G.Net') -gt 150 } 300 0
  $tare = BmF 'G.Tare'; $net = BmF 'G.Net'; $bno = BmI 'Rep.Cur.BNo'
  $os = Bm3PowerCycle
  $s8 = BmState 8; $s1 = BmState 1
  BmCheck "power loss in dose A (net $net kg, found after $r s): CPU $os; procedure $(Bm3StName $s8), DOSE_A $(Bm3StName $s1) (both HELD)" ($r -ge 0 -and $s8 -eq 3 -and $s1 -eq 3)
  [void](SimWait { $true } 3 3)                    # material in flight lands
  $off = -not (BmB 'XV_A1.Out') -and -not (BmB 'XV_A2.Out') -and -not (BmB 'XV_B1.Out') -and -not (BmB 'XV_B2.Out') -and -not (BmB 'P_C.Out')
  BmCheck "dosing outputs off after power back (XV_A1 / A2 / B1 / B2, P_C)" $off
  $tare2 = BmF 'G.Tare'; $net2 = BmF 'G.Net'
  BmCheck "tare kept $tare2 ($tare), dosed mass kept $net2 kg ($net kg, + what flowed until the stop took effect on fast time and the material in flight, within 15 kg), record open batch $(BmI 'Rep.Cur.BNo') ($bno)" ([Math]::Abs($tare2 - $tare) -lt 0.05 -and $net2 -ge $net - 0.5 -and $net2 -le $net + 15 -and (BmI 'Rep.Cur.BNo') -eq $bno -and (BmB 'Rep.Open'))
  BmCmd 8 Restart
  $r2 = SimWait { (BmState 8) -eq 1 -and (BmState 1) -eq 1 } 30 0
  BmCheck "RESTART: procedure and DOSE_A RUNNING again after $r2 s" ($r2 -ge 0)
  $global:BmT17Stage = 'soak'
  $o + '; first power loss done; ' + (BmBatchStatus) }
function BmT17Poll {
  if($global:BmT17Stage -eq 'soak'){
    $r = SimWait { $s = BmState 8; ((BmI 'Proc.StepIdx') -eq 6 -and (BmF 'G.Ph[5].Actual') -ge 74.0) -or $s -eq 3 -or $s -ge 5 } 1500 0
    if($r -lt 0){ return 'running (waiting for the soak): ' + (BmBatchStatus) }
    if((BmState 8) -ne 1){ return 'held / ended before the soak: ' + (BmBatchStatus) }
    SimSleep 180                                   # into the soak
    $rem = BmF 'G.Ph[5].Remain'; $sk = BmF 'Temp.SoakSec'
    $os = Bm3PowerCycle
    $s8 = BmState 8; $s5 = BmState 5
    $heatOff = -not (BmB 'XV_ST.Out') -and (BmF 'TCV_H.Out') -le 0.5
    BmCheck "power loss in the soak: CPU $os; procedure $(Bm3StName $s8), TEMP $(Bm3StName $s5) (both HELD); steam shut-off and heating valve off" ($s8 -eq 3 -and $s5 -eq 3 -and $heatOff)
    $rem2 = BmF 'G.Ph[5].Remain'; $sk2 = BmF 'Temp.SoakSec'
    BmCheck "soak timer kept: $sk2 s ($sk s before), remaining shown $rem2 s ($rem before; both within 15 s)" ([Math]::Abs($sk2 - $sk) -le 15 -and [Math]::Abs($rem2 - $rem) -le 15)
    BmCmd 8 Restart
    $r2 = SimWait { (BmState 8) -eq 1 } 30 0
    BmCheck "RESTART after the second power loss: procedure RUNNING after $r2 s" ($r2 -ge 0)
    $global:BmT17Stage = 'after'
    return 'running (second power loss done): ' + (BmBatchStatus) }
  BmBatchPoll }
function BmT17Check { BmBatchCheckStd 'T17'; BmSave }

# ---- 18: report sums: doses = consumption = totals = raw tank drop (1 %); vessel before transfer = sum of doses ----
function BmT18Start {
  BmBatchGo 18 'report-sums' 2 400 'LIGHT-BLEND 400 kg: doses per material = batch consumption = increase of the totals = raw tank drop (1 %); vessel before transfer = sum of doses (+-2 kg)' }
function BmT18Poll { BmBatchPoll }
function BmT18Check {
  $p = 'Rep.Hist[0]'
  BmCheck "batch COMPLETE, result $(BmI "$p.Result")" ((BmI "$p.Result") -eq 1)
  # totals since reset: compared by their increase over this batch (BmBatchGo read them before START)
  $ns = BmI "$p.NSteps"; $d = @{ 1 = 0.0; 2 = 0.0; 3 = 0.0 }
  for($s = 1; $s -le $ns; $s++){ $ph = BmI "$p.Stp[$s].Ph"; if($ph -ge 1 -and $ph -le 3){ $d[$ph] += BmF "$p.Stp[$s].Actual" } }
  $cons = @{ 1 = (BmF "$p.ConsA"); 2 = (BmF "$p.ConsB"); 3 = (BmF "$p.ConsC") }
  $drop = @{ 1 = $global:BmBt.stockA - (BmF 'Plant.StockA'); 2 = $global:BmBt.stockB - (BmF 'Plant.StockB'); 3 = $global:BmBt.stockC - (BmF 'Plant.StockC') }
  $tot = @{ 1 = (BmF 'Rep.TotA') - $global:BmBt.totA; 2 = (BmF 'Rep.TotB') - $global:BmBt.totB; 3 = (BmF 'Rep.TotC') - $global:BmBt.totC }
  foreach($m in 1, 2, 3){ $nm = @('', 'A', 'B', 'C')[$m]; $lim = [Math]::Max(0.01 * $d[$m], 0.2)
    BmCheck "$nm`: step doses $([Math]::Round($d[$m], 2)) = consumption $($cons[$m]) = totals added $([Math]::Round($tot[$m], 2)) = raw tank drop $([Math]::Round($drop[$m], 2)) kg (1 %, at least 0.2 kg: the scale's noise is 0.1 to 0.3 kg)" ([Math]::Abs($d[$m] - $cons[$m]) -le $lim -and [Math]::Abs($d[$m] - $tot[$m]) -le $lim -and [Math]::Abs($d[$m] - $drop[$m]) -le $lim) }
  $sum = $d[1] + $d[2] + $d[3]; $pre = BmF "$p.MassPre"
  BmCheck "vessel before transfer $pre kg = sum of doses $([Math]::Round($sum, 2)) kg (+-2 kg)" ([Math]::Abs($pre - $sum) -le 2.0)
  BmReportDump 'T18'
  BmSave }

# ---- 19: outlet open command during dosing (auto and manual) refused and logged ----
function BmT19 {
  BmBegin 19 'outlet-ilk' 'DOSE_A 300 kg running; TRANSFER START (auto: opens the outlet) and a manual open of XV_OUT are refused / held closed and logged'
  BmHome
  BmSetF 'G.Ph[1].P[1]' 300; BmSetF 'G.Ph[1].P[2]' 0
  BmCmd 1 Start
  $r = SimWait { (BmF 'G.Net') -gt 20 } 60 0
  BmCheck "DOSE_A running in coarse feed (net $(BmF 'G.Net') kg after $r s)" ($r -ge 0 -and (BmState 1) -eq 1)
  $mark = BmD 'G.LogN'
  BmSetF 'G.Ph[6].P[1]' 1; $rc0 = BmI 'G.Ph[6].RefCnt'
  BmCmd 6 Start
  SimSleep 3
  BmCheck "auto: TRANSFER START refused (state $(Bm3StName (BmState 6)), refused $(BmI 'G.Ph[6].Refused'), count $rc0 -> $(BmI 'G.Ph[6].RefCnt')), outlet still closed (Out $(BmB 'XV_OUT.Out'), Closed $(BmB 'XV_OUT.Closed'))" ((BmState 6) -eq 0 -and (BmI 'G.Ph[6].RefCnt') -gt $rc0 -and -not (BmB 'XV_OUT.Out') -and (BmB 'XV_OUT.Closed'))
  $ev = @(BmLogSince $mark)
  BmCheck "auto: logged as refused command (code 2, source 6): $(@($ev | ? { $_.Code -eq 2 -and $_.Src -eq 6 }).Count) event(s)" (@($ev | ? { $_.Code -eq 2 -and $_.Src -eq 6 }).Count -ge 1)
  $mark = BmD 'G.LogN'
  BmSetI 'XV_OUT.OpMode' 1; SimSleep 1
  BmSetB 'XV_OUT.OpOpen' $true
  SimSleep 3
  $ev = @(BmLogSince $mark)
  BmCheck "manual: XV_OUT open pulse in Man held closed by its interlock (Out $(BmB 'XV_OUT.Out'), Closed $(BmB 'XV_OUT.Closed'), first-out $(BmI 'XV_OUT.FirstOut'))" (-not (BmB 'XV_OUT.Out') -and (BmB 'XV_OUT.Closed'))
  BmCheck "manual: logged as a command against an interlock (code 7): $(@($ev | ? { $_.Code -eq 7 }).Count) event(s), sources $((@($ev | ? { $_.Code -eq 7 }) | % { $_.Src }) -join ' ')" (@($ev | ? { $_.Code -eq 7 }).Count -ge 1)
  BmSetI 'XV_OUT.OpMode' 2
  BmCheck "the dose went on (DOSE_A $(Bm3StName (BmState 1)))" ((BmState 1) -eq 1 -or (BmState 1) -eq 5)
  BmCmd 1 Abort; [void](BmWaitState 1 9 10); BmCmd 1 Ack; BmCmd 1 Reset
  BmSave }

# ---- 20: heating and cooling never together: over tests 9..15 and a forced manual try ----
function BmT20 {
  $b0 = BmD 'Plant.BothOpenTicks'
  BmBegin 20 'heat-cool' 'Plant.BothOpenTicks over the tests before (9..15, must not be cleared by BmHome), then a forced manual try: heating open, cooling commanded; cooling open, heating commanded'
  BmCheck "ticks with heating and cooling flow together over the tests before: $b0 (0)" ($b0 -eq 0)
  BmHome
  $b1 = BmD 'Plant.BothOpenTicks'
  BmSetF 'Plant.Vessel' 400; BmSetF 'Plant.VesselT' 50
  SimSleep 3
  BmSetI 'AG01.OpMode' 1; BmSetF 'AG01.OpSpd' 50; SimSleep 1; BmSetB 'AG01.OpStart' $true
  [void](SimWait { (BmF 'AG01.Spd') -ge 40 } 20 0)
  $mark = BmD 'G.LogN'
  # heating first, by hand
  BmSetI 'XV_ST.OpMode' 1; BmSetI 'TCV_H.OpMode' 1; BmSetI 'TCV_C.OpMode' 1; BmSetF 'TCV_C.OpPos' 0; SimSleep 1
  BmSetB 'XV_ST.OpOpen' $true; BmSetF 'TCV_H.OpPos' 50
  $h = SimWait { (BmF 'TCV_H.Pos') -gt 40 -and (BmB 'XV_ST.Opened') } 30 0
  BmSetF 'TCV_C.OpPos' 50
  SimSleep 10
  BmCheck "heating open by hand ($h s, TCV_H $(BmF 'TCV_H.Pos') %), cooling commanded 50 %: TCV_C stays closed ($(BmF 'TCV_C.Pos') %, ref $(BmF 'TCV_C.PosRef'))" ($h -ge 0 -and (BmF 'TCV_C.Pos') -le 1.0)
  # then cooling first: close heating, open cooling, try heating
  BmSetF 'TCV_C.OpPos' 0; BmSetF 'TCV_H.OpPos' 0; BmSetB 'XV_ST.OpClose' $true
  [void](SimWait { (BmF 'TCV_H.Pos') -le 1 -and (BmB 'XV_ST.Closed') } 30 0)
  SimSleep 6                                       # change-over pause
  BmSetF 'TCV_C.OpPos' 50
  $c = SimWait { (BmF 'TCV_C.Pos') -gt 40 } 30 0
  BmSetB 'XV_ST.OpOpen' $true; BmSetF 'TCV_H.OpPos' 50
  SimSleep 10
  BmCheck "cooling open by hand ($c s, TCV_C $(BmF 'TCV_C.Pos') %), heating commanded: TCV_H stays closed ($(BmF 'TCV_H.Pos') %) or the steam shut-off stays closed (Closed $(BmB 'XV_ST.Closed'))" ($c -ge 0 -and ((BmF 'TCV_H.Pos') -le 1.0 -or (BmB 'XV_ST.Closed')))
  $ev = @(BmLogSince $mark)
  BmCheck "the refused manual commands logged (code 7): $(@($ev | ? { $_.Code -eq 7 }).Count) event(s)" (@($ev | ? { $_.Code -eq 7 }).Count -ge 1)
  $b2 = BmD 'Plant.BothOpenTicks'
  BmCheck "ticks with heating and cooling flow together during the manual try: $($b2 - $b1) (0)" ($b2 -eq $b1)
  BmSetF 'TCV_C.OpPos' 0; BmSetF 'TCV_H.OpPos' 0; BmSetB 'XV_ST.OpClose' $true; BmSetB 'AG01.OpStop' $true
  SimSleep 3
  BmSetI 'XV_ST.OpMode' 2; BmSetI 'TCV_H.OpMode' 2; BmSetI 'TCV_C.OpMode' 2; BmSetI 'AG01.OpMode' 2
  BmHome
  BmSave }

# ---- 23: ABORT mid-batch: all safe within 1 s, record closed 'aborted' with the reason ----
function BmT23 {
  [void](BmBatchGo 23 'abort' 1 800 'BASE-SYRUP 800 kg, ABORT of the procedure in the coarse feed of B with operator reason 3 (test): every output safe within about 1 s, ABORTED, record closed aborted with the reason; ACK + RESET resets the phases')
  $r = SimWait { (BmI 'Proc.StepIdx') -eq 3 -and (BmF 'G.Net') -gt 30 -and (BmState 2) -eq 1 } 600 0
  BmCheck "DOSE_B running in coarse feed after $r s ($(BmBatchStatus))" ($r -ge 0)
  BmSetI 'G.Ph[8].Reason' 3
  $c0 = Bm3Clock
  BmCmd 8 Abort
  $safe = SimWait { -not (BmB 'XV_A1.Out') -and -not (BmB 'XV_A2.Out') -and -not (BmB 'XV_B1.Out') -and -not (BmB 'XV_B2.Out') -and -not (BmB 'P_C.Out') -and -not (BmB 'AG01.Out') -and -not (BmB 'XV_ST.Out') -and (BmF 'TCV_H.Out') -le 0.5 -and -not (BmB 'XV_OUT.Out') -and -not (BmB 'P_TR.Out') } 10 0
  $dt = [Math]::Round((Bm3Clock) - $c0, 1)
  BmCheck "all outputs safe $dt s of plant time after the ABORT command (within about 1 s; an outside poll is 0.8 s coarse at scale 20: bound 2 s)" ($safe -ge 0 -and $dt -le 2.0)
  $r2 = SimWait { (BmState 8) -eq 9 } 15 0
  $p = 'Rep.Hist[0]'
  BmCheck "procedure ABORTED after $r2 s; record closed result $(BmI "$p.Result") (2 aborted), reason cause $(BmI "$p.Reason") (5 operator) phase $(BmI "$p.ReasonPh") operator reason $(BmI "$p.ReasonOp") (3)" ($r2 -ge 0 -and (BmI "$p.Result") -eq 2 -and (BmI "$p.ReasonOp") -eq 3 -and (BmI "$p.Reason") -ne 0)
  $ns = BmI "$p.NSteps"
  BmCheck "the aborted step recorded as far as it got: $ns step records, step 3 $(Bm3PhName (BmI "$p.Stp[3].Ph")) actual $(BmF "$p.Stp[3].Actual") kg" ($ns -eq 3 -and (BmI "$p.Stp[3].Ph") -eq 2)
  BmReportDump 'T23'
  [void](BmCmd 8 Start); SimSleep 1; $ref = BmI 'G.Ph[8].Refused'
  BmCheck "START refused while ABORTED (refused $ref)" ((BmState 8) -eq 9)
  BmCmd 8 Ack; SimSleep 1; BmCmd 8 Reset
  $r3 = SimWait { @(1..6 + 8 | ? { (BmState $_) -ne 0 }).Count -eq 0 } 15 0
  BmCheck "ACK + RESET of the procedure: it and its phases IDLE after $r3 s (states $((1..8 | % { BmState $_ }) -join ' '))" ($r3 -ge 0)
  BmSave }
