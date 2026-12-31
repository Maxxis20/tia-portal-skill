# Fault tests of the batch mixer on the simulated CPU: the CPU version of H1, H2 (part), H3, R7, R15, R16 and R17 of
# faults.py. Uses the functions of test.ps1. At sim-speed 20:
#   tia.sh sim ". 'C:\batchmixer\test.ps1'; . 'C:\batchmixer\test4.ps1'"
#   tia.sh sim 'BmF31' 290     then BmF32 .. BmF39 and BmF36b, one command each
# The whole batch of each recipe is test 13, 14, 15 of test3.ps1.
# Left to the offline tests: HOLD in every tick of a feed, ACCEPT in the first tick, tanks filled during a leak.
function Bm4Hand([string]$v, [bool]$on){ if($on){ BmSetI "$v.OpMode" 1; SimSleep 0.3; BmSetB "$v.OpOpen" $true } else { BmSetB "$v.OpClose" $true; SimSleep 0.3; BmSetI "$v.OpMode" 2 } }
function Bm4Held([double]$kg = 300, [double]$at = 150){          # a dose of A held in coarse feed, at rest
  [void](BmDoseStart 1 $kg 0); $global:Bm4At = $at; $w = SimWait { (BmF 'G.Net') -ge $Bm4At } 300 0; BmCmd 1 'Hold'; $h = BmWaitState 1 3 30; SimSleep 10
  "held after $w s of feed and $h s, net $(BmF 'G.Net') kg" }
function Bm4Restart([int]$ph = 1, [double]$secs = 600){ BmCmd $ph 'Ack'; SimSleep 0.5; BmCmd $ph 'Restart'; SimSleep 3; [void](BmWaitAny $ph @(5,3,7,9) $secs); BmState $ph }
function Bm4Batch([int]$rcp, [double]$size){
  BmSetB 'Ilk.SetClean' $true; BmSetI 'Rcp.SelId' $rcp; BmSetF 'Rcp.SelSize' $size; BmSetB 'Rcp.OpLoad' $true; SimSleep 1; BmCmd 8 'Start'; SimSleep 1
  "batch: recipe $rcp, $size kg, PROCEDURE $(BmState 8) (1), checks $(@(1..8 | % { BmI "Proc.ChkWhy[$_]" }) -join ' ')" }
function Bm4To([int]$ph, [double]$secs = 1500){ $global:Bm4Ph = $ph; SimWait { (BmState $Bm4Ph) -eq 1 } $secs 0 }

function BmF31 { BmHome; BmBegin 31 'step-in-the-hold' 'H1: the scale steps by +-8, +-15, +-40 kg while a dose of A is held: RESTART does not go on by itself'
  foreach($kg in 15, -15, 8, -8, 40, -40){ BmHome | Out-Null; $t = Bm4Held; BmSetF 'Plant.WJump' $kg; SimSleep 10; $a = BmF 'Plant.Vessel'; $s = Bm4Restart 1 20; $f = (BmF 'Plant.Vessel') - $a
    BmCheck "$kg kg ($t): state $s (3 HELD), question $(BmI 'G.Ph[1].Decision') (4), fed after RESTART $([Math]::Round($f, 2)) kg (< 0.5)" ($s -eq 3 -and (BmI 'G.Ph[1].Decision') -eq 4 -and [Math]::Abs($f) -lt 0.5) }
  BmSave; BmHome }

function BmF32 { BmHome; BmBegin 32 'hold-without-a-question' 'H2: a step of 0.3 kg, and HOLD in coarse and in fine feed of A, B, C: no question, the dose ends right'
  $t = Bm4Held; BmSetF 'Plant.WJump' 0.3; SimSleep 10; $s = Bm4Restart; BmCheck "+0.3 kg ($t): state $s (5)" ($s -eq 5)
  foreach($c in @(1, 60, 1.0, 5), @(1, 60, 1.0, 14), @(2, 40, 1.0, 5), @(2, 40, 1.0, 12), @(3, 3, 0.1, 5), @(3, 3, 0.1, 15)){ $ph, $kg, $tol, $after = $c; BmHome | Out-Null
    [void](BmDoseStart $ph $kg 0); SimSleep $after; if((BmState $ph) -ne 1){ BmNote "dose $ph after $after s: state $(BmState $ph), nothing to hold"; continue }
    $st = BmI "G.Ph[$ph].StepNo"; BmCmd $ph 'Hold'; SimSleep 14; $y = BmI "G.Ph[$ph].RestWhy"; $q = BmI "G.Ph[$ph].Decision"; $s = Bm4Restart $ph; $v = BmF 'Plant.Vessel'
    BmCheck "dose $ph, $kg kg, HOLD after about $after s (step $st): refusal $y (0), question $q (0), state $s (5), in the vessel $v kg" ($y -eq 0 -and $q -eq 0 -and $s -eq 5 -and (BmNear $v $kg ($tol + 0.15))) }
  BmSave; BmHome }

function Bm4Ask([int]$no, [string]$ch, [double]$kg, [int]$code){ BmHome; BmBegin $no "question-$ch$kg" "H3: batch of 800 kg held in the dose of A, $(if($ch -eq 'In'){ "$kg kg really added" } else { "the scale steps by $kg kg" }), answer $ch"
  Bm4Batch 1 800; $w = SimWait { (BmF 'G.Net') -gt 100 } 900 0; BmCmd 8 'Hold'; SimSleep 12; $n0 = BmI 'G.Ph[1].OpActs'
  if($ch -eq 'In'){ BmSetF 'Plant.Vessel' ((BmF 'Plant.Vessel') + $kg) } else { BmSetF 'Plant.WJump' $kg }
  SimSleep 10; BmCmd 8 'Restart'; SimSleep 1
  BmCheck "batch $(BmState 8) and dose $(BmState 1) stay HELD (3), refused $(BmI 'G.Ph[8].Refused') (318), question $(BmI 'G.Ph[1].Decision') (4)" ((BmState 8) -eq 3 -and (BmState 1) -eq 3 -and (BmI 'G.Ph[8].Refused') -eq 318 -and (BmI 'G.Ph[1].Decision') -eq 4)
  $d = (BmF 'G.Hw[1].Now') - (BmF 'G.Hw[1].WHold'); BmCheck "difference of the two weights shown $([Math]::Round($d, 2)) kg ($kg)" (BmNear $d $kg 0.6)
  BmCmd 1 "Wt$ch"; SimSleep 1; BmCheck "operator actions $n0 -> $(BmI 'G.Ph[1].OpActs')" ((BmI 'G.Ph[1].OpActs') -eq $n0 + 1)
  BmCmd 8 'Restart'; [void](SimWait { (BmI 'Rep.Cur.NSteps') -ge 1 } 900 0); $r = 'Rep.Cur.Stp[1].'; $v = BmF 'Plant.Vessel'; $a = BmF ($r + 'Actual')
  BmCheck "A in the vessel $v kg, reported $a kg (517 to 523)" ($v -ge 517 -and $v -le 523 -and $a -ge 517 -and $a -le 523)
  BmCheck "report: choice $(BmI ($r + 'Hw.Choice')) ($code), decisions $(BmI ($r + 'Hw.NDec')) (1), added $(BmF ($r + 'Hw.Added')) off $(BmF ($r + 'Hw.Off'))" ((BmI ($r + 'Hw.Choice')) -eq $code -and (BmI ($r + 'Hw.NDec')) -eq 1 -and (BmNear ((BmF ($r + 'Hw.Added')) + (BmF ($r + 'Hw.Off'))) $kg 0.6))
  $u = 520 - $(if($ch -eq 'In'){ $kg } else { 0 }); BmCheck "taken from tank A $(BmF ($r + 'Hw.Used')) kg ($u +-3)" (BmNear (BmF ($r + 'Hw.Used')) $u 3)
  BmSave; BmHome }
function BmF33 { Bm4Ask 33 'In' 15 1 }
function BmF34 { Bm4Ask 34 'Off' 15 2 }
function BmF35 { Bm4Ask 35 'Off' (-40) 2 }

function BmF36 { BmHome; BmBegin 36 'raw-valve-by-hand' 'R7: valve of A opened by hand while the batch heats: batch held, booked, RESTART refused while it is open'
  Bm4Batch 3 700; $w = Bm4To 5; BmCheck "TEMP runs after $w s" ($w -ge 0); $s0 = BmF 'Plant.StockA'; Bm4Hand 'XV_A1' $true; SimSleep 8
  BmCheck "batch $(BmState 8) (2 or 3), cause $(BmI 'G.Ph[8].HoldCause') (13), by phase $(BmI 'Proc.HoldPh') (1)" ((BmState 8) -in 2, 3 -and (BmI 'G.Ph[8].HoldCause') -eq 13 -and (BmI 'Proc.HoldPh') -eq 1)
  BmCmd 8 'Restart'; SimSleep 1; BmCheck "RESTART with it open: refused $(BmI 'G.Ph[8].Refused') (320)" ((BmI 'G.Ph[8].Refused') -eq 320)
  Bm4Hand 'XV_A1' $false; SimSleep 15; $took = $s0 - (BmF 'Plant.StockA'); $bk = BmF 'Rep.Cur.Stray[1]'
  BmCheck "ran in $([Math]::Round($took, 1)) kg, booked $bk kg (0.6 to 1.4 of it)" ($took -gt 0.3 -and $bk / $took -ge 0.6 -and $bk / $took -le 1.4)
  BmCmd 8 'Ack'; SimSleep 0.5; BmCmd 8 'Restart'; SimSleep 5; BmCheck "goes on: $(BmState 8) (1)" ((BmState 8) -eq 1); BmCmd 8 'Stop'; [void](BmWaitState 8 7 100)
  BmSave; BmHome }
function BmF36b { BmHome; BmBegin 40 'product-by-hand' 'R7: the way to product tank P1 opened by hand before TRANSFER: nothing gets there'
  Bm4Batch 3 700; $w = Bm4To 5; Bm4Hand 'XV_OUT' $true; SimSleep 3; Bm4Hand 'XV_P1' $true; SimSleep 3; BmSetI 'P_TR.OpMode' 1; SimSleep 0.3; BmSetB 'P_TR.OpStart' $true; SimSleep 30
  BmCheck "TEMP ran after $w s; in P1 $(BmF 'Plant.P1') kg (0)" ($w -ge 0 -and (BmF 'Plant.P1') -eq 0); BmSave; BmHome }

function BmF37 { BmHome; BmBegin 37 'closed-limit-lost' 'R15: closed limit of a shut valve lost for 10 min while no dose of it runs: batch held, nothing booked'
  Bm4Batch 3 700; $w = Bm4To 5; $s0 = BmF 'Plant.StockA'; BmSetF 'Plant.XV_A1_StuckPos' 0; BmSetI 'Plant.XV_A1_Stuck' 3; SimSleep 600
  BmCheck "TEMP ran after $w s; batch $(BmState 8) (3), cause $(BmI 'G.Ph[8].HoldCause') (6 or 13); gone $([Math]::Round($s0 - (BmF 'Plant.StockA'), 2)) kg, booked $(BmF 'Rep.Cur.Stray[1]') kg (0)" ((BmState 8) -eq 3 -and (BmI 'G.Ph[8].HoldCause') -in 6, 13 -and (BmNear (BmF 'Rep.Cur.Stray[1]') 0 0.1))
  BmSetF 'Plant.XV_A1_StuckPos' 30; SimSleep 80; $real = $s0 - (BmF 'Plant.StockA'); $bk = BmF 'Rep.Cur.Stray[1]'
  BmCheck "then really open: gone $([Math]::Round($real, 1)) kg, booked $bk kg (0.65 to 4 times)" ($real -gt 10 -and $bk / $real -ge 0.65 -and $bk / $real -le 4)
  BmSetI 'Plant.XV_A1_Stuck' 0; SimSleep 5; BmCmd 8 'Stop'; [void](BmWaitState 8 7 100); BmSave; BmHome }

function BmF38 { BmHome; BmBegin 38 'tolerance-question-and-hold' 'R16: the tolerance question waits, then HOLD, or a CPU restart: ACK, RESTART and ACCEPT bring the batch on'
  foreach($c in @(6, 'hold'), @(-8, 'power')){ $jump, $how = $c; BmHome | Out-Null; $t = Bm4Batch 1 800
    $a = SimWait { (BmI 'G.Ph[1].StepNo') -eq 6 } 900 0; BmSetF 'Plant.WJump' $jump; $q = SimWait { (BmI 'G.Ph[1].StepNo') -eq 9 } 200 0
    if($how -eq 'hold'){ BmCmd 8 'Hold' } else { SimRestart 'Unit.Ticks' }; SimSleep 15; $n = 0
    for($i = 1; $i -le 3; $i++){ $n = $i; BmCmd 8 'Ack'; SimSleep 0.5; BmCmd 8 'Restart'; SimSleep 25; if((BmI 'G.Ph[1].Decision') -eq 4){ BmCmd 1 'WtIn'; SimSleep 1 }; if((BmI 'G.Ph[1].Decision') -in 1, 2 -and (BmState 1) -eq 1){ break } }
    BmCmd 1 'Accept'; SimSleep 10
    BmCheck "jump $jump kg, $how (step 6 after $a s, question after $q s, $n RESTARTs): steps done $(BmI 'Rep.Cur.NSteps') (>= 1), batch $(BmState 8) (1)" ($a -ge 0 -and $q -ge 0 -and (BmI 'Rep.Cur.NSteps') -ge 1 -and (BmState 8) -eq 1) }
  BmSave; BmHome }

function BmF39 { BmHome; BmBegin 39 'accept-refused' 'R17: ACCEPT with cleaning liquid in a held dose is refused and not remembered: the dose goes on to its target'
  [void](BmDoseStart 1 300 0); $w = SimWait { (BmF 'G.Net') -gt 120 } 200 0; BmSetB 'Ilk.rLiq' $true; SimSleep 10; BmCmd 1 'Ack'; SimSleep 0.3; BmCmd 1 'Accept'; SimSleep 5
  BmCheck "after $w s of feed: state $(BmState 1) (3), refused $(BmI 'G.Ph[1].Refused') (..15)" ((BmState 1) -eq 3 -and (BmI 'G.Ph[1].Refused') % 100 -eq 15)
  BmSetB 'Ilk.OpNoLiq' $true; SimSleep 1; BmCmd 1 'Restart'; $w = BmWaitState 1 5 300; BmCheck "goes on and is complete after $w s: $(BmF 'G.Ph[1].Actual') kg (298.5 to 301.5)" ($w -ge 0 -and (BmNear (BmF 'G.Ph[1].Actual') 300 1.5))
  BmHome | Out-Null; BmSetB 'Ilk.rLiq' $true; BmSetI 'Plant.XV_CS_Stuck' 3; SimSleep 5; BmSetB 'Ilk.OpNoLiq' $true; SimSleep 1; BmCheck "supply valve not closed: the button says why $(BmI 'Ilk.NoLiqWhy') (2)" ((BmI 'Ilk.NoLiqWhy') -eq 2)
  BmSetI 'Plant.XV_CS_Stuck' 0; SimSleep 5; BmCheck "closed again: reason $(BmI 'Ilk.NoLiqWhy') (0), liquid flag stays $(BmB 'G.CipLiq')" ((BmI 'Ilk.NoLiqWhy') -eq 0 -and (BmB 'G.CipLiq'))
  BmSetB 'Ilk.OpNoLiq' $true; SimSleep 1; BmSave; BmHome }
# D1, D2 of faults.py: the integral of the ramp is dropped once, 10 s after the vessel is in the band; one or two wrong samples do not do it
function Bm4Soak([double]$kg, [double]$sp, [double]$rate){ BmSetF 'Plant.Vessel' $kg; BmXTemp ($sp - 12); BmXAgit 50; BmXTempStart $sp $rate 60; SimWait { BmB 'Seq_Temp_DB.Soak.X' } 2400 0 }
function BmF41 { BmHome; BmBegin 41 'soak-one-sample' 'D2: 1000 kg, ramp 2 K/min to 60 degC; at the start of the soak TT01 reads 60 degC for two ticks in a row (LibAnalog keeps a single one out) while the vessel lags: the integral stays; D1: it is dropped once when the vessel is in the band'
  $a = Bm4Soak 1000 60 2; $i0 = BmL 'TIC01.iAcc'; $pv = BmF 'TT01.Pv'; $t0 = BmXClk
  BmSetF 'Plant.TtBad' (4 + 16 * 60 / 150); BmSetF 'Plant.TtSecs' 0.15; $seen = $false; $low = 1e9
  while((BmXClk) - $t0 -lt 8){ if(BmB 'G.TempTrk'){ $seen = $true }; $low = [Math]::Min($low, (BmL 'TIC01.iAcc')) }
  BmCheck "soak after $a s, vessel $pv degC (more than 1 K below 60), integral $i0 %; two wrong samples in a row (hook run out: $((BmF 'Plant.TtSecs') -le 0)): in the next 8 s tracking seen $seen, integral at least $low %" ($a -ge 0 -and $pv -lt 59 -and $i0 -gt 5 -and -not $seen -and $low -gt $i0 - 5 -and (BmF 'Plant.TtSecs') -le 0)
  $b = SimWait { [Math]::Abs((BmL 'TIC01.iAcc')) -lt 5 } 1500 0; $top = 0.0; $t0 = BmXClk
  while((BmXClk) - $t0 -lt 1500){ $top = [Math]::Max($top, (BmF 'Plant.VesselT')); SimSleep 5 }
  BmCheck "vessel in the band: integral dropped $b s later; highest vessel temperature in 25 min $top degC (60 to 61.2)" ($b -ge 0 -and $top -ge 59.5 -and $top -le 61.2)
  BmSave; BmHome }

# D3 of faults.py; the CPU has no twin: tracking, state and integral are watched
function BmF43 { BmHome; BmBegin 43 'agitator-feedback-gap' 'D3: 1000 kg, ramp 2 K/min to 60 degC; run and speed feedback of the agitator missing for one tick, 0.5 s and 5 s while the integral of the ramp stands'
  $a = Bm4Soak 1000 60 2; $sf = $sim.ScaleFactor; $sim.ScaleFactor = 2
  foreach($g in 0.0001, 0.5, 5){
    $i0 = BmL 'TIC01.iAcc'; BmSetF 'Plant.AgSecs' $g; $trk = $false; $held = $false; $low = 1e9; $t0 = BmXClk
    while((BmXClk) - $t0 -lt 8){ if(BmB 'G.TempTrk'){ $trk = $true }; if((BmI 'G.Ph[5].State') -in 2,3){ $held = $true }; $low = [Math]::Min($low, (BmL 'TIC01.iAcc')) }
    if($g -lt 1){ BmCheck "$(if($g -lt 0.1){'one tick'}else{"$g s"}) (hook run out: $((BmF 'Plant.AgSecs') -le 0)): integral $i0 %, lowest in 8 s $low % (at most 5 lower), tracking seen $trk, phase held $held" ($a -ge 0 -and $i0 -gt 20 -and $low -ge $i0 - 5 -and -not $trk -and -not $held) }
    else { BmCheck "$g s: phase held $held" $held } }
  $sim.ScaleFactor = $sf; BmSave; BmHome }

# D4 of faults.py: a wrong temperature in the pass in which TEMP takes the start of its ramp
function Bm4Wrong([double]$deg, [double]$secs){ BmSetF 'Plant.TtBad' (4 + 16 * $deg / 150); BmSetF 'Plant.TtSecs' $secs }
function BmF44 { BmHome; BmBegin 44 'ramp-start-wrong-sample' 'D4: TT01 wrong for 2 s and 10 s when TEMP starts, gets a new set value (cooling step), restarts from a hold: the ramp starts from the vessel, not from the wrong value'
  BmSetF 'Plant.Vessel' 800; BmXTemp 40; BmXAgit 50; SimSleep 40
  foreach($g in 2, 10){
    $v = BmF 'Plant.VesselT'; Bm4Wrong ($v - 10) $g; BmXTempStart 75 2 60; SimSleep ($g + 3); $sp = BmF 'G.TempSp'
    BmCheck "START, 10 K too low for $g s: vessel $v degC, set value in use $sp (within 2.5)" ([Math]::Abs($sp - $v) -le 2.5)
    [void](SimWait { (BmF 'Plant.VesselT') -gt $v + 4 } 900 0)
    BmCmd 5 Hold; [void](BmWaitState 5 3 60); SimSleep 20; BmCmd 5 Ack; SimSleep 1; $v = BmF 'Plant.VesselT'; Bm4Wrong 75 $g; BmCmd 5 Restart; SimSleep ($g + 3); $sp = BmF 'G.TempSp'
    BmCheck "RESTART, TT01 reads the target 75 for $g s: vessel $v degC, set value in use $sp (within 2.5)" ([Math]::Abs($sp - $v) -le 2.5)
    $v = BmF 'Plant.VesselT'; Bm4Wrong ($v + 10) $g; BmSetF 'G.Ph[5].P[1]' ($v - 15); $t0 = BmXClk; $top = 0.0; $heat = $false; SimSleep ($g + 3); $sp = BmF 'G.TempSp'
    while((BmXClk) - $t0 -lt 600){ $top = [Math]::Max($top, (BmF 'Plant.VesselT')); SimSleep 5 }
    BmCheck "cooling step, 10 K too high for $g s: vessel $v degC, set value in use $sp (within 2.5), hottest in 10 min $top (at most 1.5 more)" ([Math]::Abs($sp - $v) -le 2.5 -and $top -le $v + 1.5)
    BmCmd 5 Stop; [void](BmWaitState 5 7 60); BmCmd 5 Reset; [void](BmWaitState 5 0 60) }
  BmSave; BmHome }

# H18 of faults.py: a dosing valve stuck open, then ABORT: never ABORTED while it is open, not even with the scale at its end; a person's ACK ends it
function BmF45 { BmHome; BmBegin 45 'valve-stuck-open' 'H18: XV_A1 stuck fully open in a dose, ABORT: alarm of its own within 11 s, ABORTING until a person acknowledges, however the scale stands'
  [void](BmDoseStart 1 300); [void](BmWaitStep 1 4 100 300); BmSetF 'Plant.XV_A1_StuckPos' 100; BmSetI 'Plant.XV_A1_Stuck' 3; SimSleep 1; BmCmd 1 Abort
  $a = SimWait { BmB 'G.Ph[1].NotShut' } 40 0; $other = 0; $t0 = BmXClk
  while((BmXClk) - $t0 -lt 900){ if((BmState 1) -ne 8){ $other++ }; SimSleep 5 }
  BmCheck "alarm 'not closed' $a s after ABORT (at most 14 with the poll); 900 s later: state $(BmState 1) (8 ABORTING), other states seen $other, scale $(BmF 'WT01.Pv') kg, bad $(BmB 'WT01.Bad'), vessel $(BmF 'Plant.Vessel') kg" ($a -ge 0 -and $a -le 14 -and (BmState 1) -eq 8 -and $other -eq 0 -and (BmB 'WT01.Bad'))
  BmCmd 1 Ack; $e = BmWaitState 1 9 10; BmCheck "ACK of a person: ABORTED after $e s, the alarm stays $(BmB 'G.Ph[1].NotShut')" ($e -ge 0 -and (BmB 'G.Ph[1].NotShut'))
  # H19: what may start now, the valve still open: nothing that brings or moves liquid
  BmSetF 'Plant.XV_A1_StuckPos' 5; BmSetF 'Plant.Vessel' 200; SimSleep 10; BmCmd 1 Reset; $r = BmWaitState 1 0 10; $say = @(); $bad = 0
  foreach($x in @(1,112,100,0), @(2,104,100,0), @(3,104,5,0), @(6,104,1), @(7,104,0), @(8,114)){
    for($j = 2; $j -lt $x.Count; $j++){ BmSetF "G.Ph[$($x[0])].P[$($j - 1)]" $x[$j] }
    if($x[0] -ge 7){ BmSetF 'Plant.Vessel' 0; SimSleep 5 }       # CIP and the batch: with liquid in the vessel they are refused for that already
    BmSetB 'XV_A1.OpReset' $true; BmCmd $x[0] Start; SimSleep 3; $s = BmState $x[0]; $f = BmI "G.Ph[$($x[0])].Refused"; $say += "phase $($x[0]) state $s refused $f"
    if($s -ne 0 -or $f -ne $x[1]){ $bad++ } }
  BmCheck "dose reset after $r s, valve still open, START of A, B, C, TRANSFER, CIP and the batch all refused: $($say -join '; ')" ($r -ge 0 -and $bad -eq 0 -and (BmB 'G.Ph[1].NotShut'))
  BmSetI 'Plant.XV_A1_Stuck' 0; $g = SimWait { -not (BmB 'G.Ph[1].NotShut') } 40 0; BmCheck "valve shut: the alarm goes after $g s" ($g -ge 0)
  BmSave; BmHome }

# H20 of faults.py: a full product tank stops the flow, by hand and in a TRANSFER
function BmF46 { BmHome; BmBegin 46 'tank-full' 'H20: a full product tank shuts its route valve and stops the transfer pump, by hand too; a running TRANSFER is held (cause 15) and goes on only by RESTART after the tank is emptied'
  foreach($n in 1, 2){ $p = "Plant.P$n"; $v = "XV_P$n"
    BmSetF $p 2800; BmSetF 'Plant.Vessel' 600; SimSleep 10
    foreach($d in 'XV_OUT', $v){ BmSetI "$d.OpMode" 1; SimSleep 1; BmSetB "$d.OpOpen" $true }; SimSleep 20
    BmSetI 'P_TR.OpMode' 1; SimSleep 1; BmSetB 'P_TR.OpStart' $true; $a = SimWait { BmB 'Plant.P_TR_Run' } 20 0; $b = SimWait { -not (BmB 'Plant.P_TR_Run') } 300 0; SimSleep 60
    BmCheck "P$n by hand: pump ran after $a s, stopped $b s later; in the tank $(BmF $p) kg (2940 to 2960), route shut $(BmB "$v.Closed"), pump runs $(BmB 'Plant.P_TR_Run')" ($a -ge 0 -and $b -ge 0 -and (BmF $p) -ge 2940 -and (BmF $p) -le 2960 -and (BmB "$v.Closed") -and -not (BmB 'Plant.P_TR_Run'))
    BmHome
    BmSetF $p 2300; BmSetF 'Plant.Vessel' 600; SimSleep 10; BmSetF 'G.Ph[6].P[1]' $n; BmCmd 6 Start; $a = SimWait { BmB 'Plant.P_TR_Run' } 60 0; SimSleep 20; BmSetF $p ((BmF $p) + 400)
    $h = BmWaitState 6 3 300; SimSleep 30
    BmCheck "P$n TRANSFER, 400 kg from elsewhere: HELD after $h s, cause $(BmI 'G.Ph[6].HoldCause') (15), in the tank $(BmF $p) kg (2940 to 2960)" ($a -ge 0 -and $h -ge 0 -and (BmI 'G.Ph[6].HoldCause') -eq 15 -and (BmF $p) -ge 2940 -and (BmF $p) -le 2960)
    BmSetF $p 1000; SimSleep 30; $s = BmState 6; BmCmd 6 Ack; SimSleep 2; BmCmd 6 Restart; $c = BmWaitState 6 5 600
    BmCheck "P$n emptied: state $s before RESTART (3), COMPLETE $c s after it, vessel $(BmF 'Plant.Vessel') kg (below 6)" ($s -eq 3 -and $c -ge 0 -and (BmF 'Plant.Vessel') -lt 6)
    BmHome }
  BmSave }

# H21 of faults.py: the other tank full, its route valve half open
function BmF47 { BmHome; BmBegin 47 'other-route-open' 'H21: TRANSFER to P1 with P2 full and its route valve stuck half open: held with cause 15, not standing in Pumping without a word'
  BmSetF 'Plant.P1' 0; BmSetF 'Plant.Vessel' 600; SimSleep 10; BmSetF 'G.Ph[6].P[1]' 1; BmCmd 6 Start; $a = SimWait { BmB 'Plant.P_TR_Run' } 60 0; SimSleep 20
  BmSetF 'Plant.XV_P2_StuckPos' 50; BmSetI 'Plant.XV_P2_Stuck' 3; BmSetF 'Plant.P2' 2960; $h = BmWaitState 6 3 120; SimSleep 15
  BmCheck "pump ran after $a s; HELD $h s after the tank was full (8 to 22), cause $(BmI 'G.Ph[6].HoldCause') (15), alarms $(BmI 'G.Ph[6].Alarms'), pump runs $(BmB 'Plant.P_TR_Run')" ($a -ge 0 -and $h -ge 8 -and $h -le 22 -and (BmI 'G.Ph[6].HoldCause') -eq 15 -and (BmI 'G.Ph[6].Alarms') -gt 0 -and -not (BmB 'Plant.P_TR_Run'))
  BmSetI 'Plant.XV_P2_Stuck' 0; SimSleep 20; BmSetB 'XV_P2.OpReset' $true; SimSleep 5; BmCmd 6 Ack; SimSleep 1; BmCmd 6 Restart; $c = BmWaitState 6 5 900
  BmCheck "valve right again, RESTART: COMPLETE after $c s, vessel $(BmF 'Plant.Vessel') kg (below 6)" ($c -ge 0 -and (BmF 'Plant.Vessel') -lt 6)
  BmSetF 'Plant.P2' 0; BmSave; BmHome }

# H22 of faults.py: who may end a dose whose valve stays open
function BmF48 { BmHome; BmBegin 48 'procedure-ack' 'H22: XV_A1 stuck open, ABORT: five ACKs on the procedure do not end the dose, one on the dose does'
  [void](BmDoseStart 1 300); [void](BmWaitStep 1 4 100 300); BmSetF 'Plant.XV_A1_StuckPos' 100; BmSetI 'Plant.XV_A1_Stuck' 3; SimSleep 1; BmCmd 1 Abort; $a = SimWait { BmB 'G.Ph[1].NotShut' } 40 0; SimSleep 20
  1..5 | % { BmCmd 8 Ack; SimSleep 3 }; $s = BmState 1; BmCmd 1 Ack; $e = BmWaitState 1 9 10
  BmCheck "alarm after $a s; after five ACKs on the procedure the dose is in $s (8 ABORTING); after its own ACK ABORTED in $e s" ($a -ge 0 -and $s -eq 8 -and $e -ge 0)
  BmSetI 'Plant.XV_A1_Stuck' 0; SimSleep 20; BmSave; BmHome }

# H23 of faults.py: a content below zero
function BmF49 { BmHome; BmBegin 49 'tank-below-zero' 'H23: content of a product tank below zero: counts as full, a TRANSFER into it waits, a running one is held'
  foreach($x in -1e30, -50){ BmSetF 'Plant.Vessel' 600; BmSetF 'Plant.P1' $x; SimSleep 10; BmSetF 'G.Ph[6].P[1]' 1; BmCmd 6 Start; SimSleep 40; $r = BmB 'Plant.P_TR_Run'; $f = BmB 'G.P1Full'
    BmHome | Out-Null; BmSetF 'Plant.P1' 0; BmSetF 'Plant.Vessel' 600; SimSleep 10; BmSetF 'G.Ph[6].P[1]' 1; BmCmd 6 Start; $a = SimWait { BmB 'Plant.P_TR_Run' } 60 0; BmSetF 'Plant.P1' $x; $h = BmWaitState 6 3 60; $q = BmB 'Plant.P_TR_Run'; $w = BmI 'G.Ph[6].HoldCause'; BmSetF 'Plant.P1' 0; BmHome | Out-Null
    BmCheck "P1 := ${x}: full $f, pump runs after START $r (False); in Pumping (after $a s): HELD after $h s, cause $w (15), pump runs $q" ($f -and -not $r -and $a -ge 0 -and $h -ge 0 -and $w -eq 15 -and -not $q) }
  BmSave; BmHome }

# W3 of faults.py, only with the build made for it (bench: the span of TT01 is 0 to 40 degC while the steam is open)
function BmF42 { BmHome; BmBegin 42 'trip-own-scale' 'W3: TT01 scaled 0 to 40 degC while heating: the over-temperature trip works out the temperature itself'
  BmSetF 'Plant.Vessel' 600; BmXTemp 50; BmXAgit 50; BmXTempStart 70 2 60; $a = SimWait { BmB 'XV_ST.Out' } 300 0; $t = SimWait { BmB 'G.OtTrip' } 900 0; $top = 0.0; $t0 = BmXClk
  while((BmXClk) - $t0 -lt 1200){ $top = [Math]::Max($top, (BmF 'Plant.VesselT')); SimSleep 5 }
  BmCheck "steam open after $a s, trip $t s later (0.1 to 900); steam shut $(-not (BmB 'XV_ST.Out')), highest vessel temperature in 20 min $top degC (below 95)" ($a -ge 0 -and $t -ge 0 -and -not (BmB 'XV_ST.Out') -and $top -lt 95)
  BmSave }

'fault tests loaded: BmF31 .. BmF39, BmF36b, BmF41, BmF43 to BmF46 (need test2.ps1), BmF42 (own build)'
