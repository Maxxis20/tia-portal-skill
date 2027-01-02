# Fault tests of the pump station on the simulated CPU: the CPU version of F22, R1, R8c, R8d, R10b, R10c and R15 of
# faults.py. Uses the functions of test.ps1. CPU at sim-speed 20:
#   python3 faults.py --tags > fault_tags.txt        (once, after a change of a block)
#   copy test.ps1, test_faults.ps1, fault_tags.txt to the same folder on the machine
#   tia.sh sim ". 'C:\pumpstn\test.ps1'; . 'C:\pumpstn\test_faults.ps1'"
#   tia.sh sim 'PfR1' 280       PfR1b PfR8c PfR8cOne PfR8d PfR15 PfF24: one command each
#   tia.sh sim 'PfF22' 280      again until it no longer answers "goes on"; the same with 'PfF22g'; 'PfF22b' after them
#   tia.sh sim 'PfR10bStart 8' then 'PsPoll' until done, then 'PfR10bCheck'; the same with 40
#   tia.sh sim 'PfR10cStart 3.5 25' then 'PsPoll' until done, then 'PfR10cCheck'; also 4 24 and 5 25
# R3 of faults.py (trip contact still open over a restart) is not here: the contact is a value of the plant model, a
# restart closes it, and an outside write comes only after the first cycle.
$global:PfFolder = Split-Path $global:ResultDir

# every test input that PsHome does not know, back to normal, then PsHome
function PfHome([double]$lvl = 0.8, [double]$warp = 10, [double]$inq = -1){
  $sim.ScaleFactor = 20
  if("$($sim.OperatingState)" -ne 'Run'){ $sim.Run(); Start-Sleep 3 }
  foreach($n in 1..3){ $w = "S$($n)W"
    PsWrF "$w.LowFloatAt" 0.30; PsWrF "$w.MainK" 0; PsWrB "$w.DipHid" $false; PsWrB "$w.FlowZero" $false; PsWrI "$w.NanAt" 0; PsWrB "$w.LfBroken" $false
    foreach($p in 1..3){ PsWrB "$w.Weld[$p]" $false } }
  PsHome -lvl $lvl -warp $warp -inq $inq }
# a dip the voltage signal does not show, $secs long, at Warp 1 and time scale 2 (exact to about 0.1 s)
function PfDip([double]$secs){
  PsWarp 1; $sim.ScaleFactor = 2; PsWrB 'S1W.DipHid' $true; SimSleep $secs; PsWrB 'S1W.DipHid' $false; $sim.ScaleFactor = 20 }
# no plain counter here ("G".Ticks is retentive): a mark in an input of the plant model, its start value is 0.30
function PfRestart { SimRestart '' 'S1W.LowFloatAt' 0.25; $global:PsWarpNow = -1.0; PsWarp 10; SimSleep 1 }
function PfFaults { @(1..3 | ? { PsRdB "S1P$_.Drv.Fault" }) }
function PfTripped { @(1..3 | ? { PsRdB "S1P$_.Drv.Tripped" }) }
function PfOne { foreach($p in 1..3){ if(PsRdB "S1W.RunFb[$p]"){ return $p } }; 0 }

function PfR1 {
  $h = PfHome -lvl 1.15 -warp 2 -inq 14
  [void](PsBegin 'R1' 'blocked-over-restart' 'Pump01 blocked by a sticky rag, CPU STOP -> RUN, 30 min, operator reset'); PsNote $h
  PsWrB 'S1W.RagSticky[1]' $true; PsWrF 'S1W.Rag[1]' 1.0
  $t = PsWaitM { PsRdB 'S1P1.Blocked' } 3600
  PsCheck "Pump01 blocked after $t s" ($t -ge 0)
  PfRestart; PsWrF 'S1W.InQ' 14; PsWrF 'S1W.SetLvl' 1.15; PsWarp 2
  $global:PfRan = $false; $global:PfOff = $false
  [void](PsWaitM { if(PsRdB 'S1W.Run[1]'){ $global:PfRan = $true }; if(-not (PsRdB 'S1P1.Blocked')){ $global:PfOff = $true }; $false } 1800)
  PsCheck "30 min after the restart: Pump01 was started $PfRan (False), its block was off $PfOff (False), pumps running $(PsMaskTxt (PsRdI 'S1.Tlm.RunMask'))" (-not $PfRan -and -not $PfOff)
  PsWrB 'S1P1.OpReset' $true; $t = PsWaitM { -not (PsRdB 'S1P1.Blocked') } 30
  PsCheck "operator reset: block gone after $t s" ($t -ge 0)
  PsSave }

function PfR1b {
  $h = PfHome -lvl 0.8 -inq 15
  [void](PsBegin 'R1b' 'start-limit-over-restart' 'one start an hour allowed; two pumps at the limit, CPU STOP -> RUN'); PsNote $h
  1..3 | % { PsWrI "S1P$_.MaxStarts" 1 }
  $t = PsWaitM { (PsRdB 'S1P1.St.AtLimit') -and (PsRdB 'S1P2.St.AtLimit') } 3000
  PsCheck "Pump01 and Pump02 at their start limit after $t s" ($t -ge 0)
  PfRestart
  $a = PsRdB 'S1P1.St.AtLimit'; $b = PsRdB 'S1P2.St.AtLimit'
  PsCheck "after the restart: at the limit $a $b, starts in the last hour $(PsRdI 'S1P1.StartsHour') $(PsRdI 'S1P2.StartsHour')" ($a -and $b)
  1..3 | % { PsWrI "S1P$_.MaxStarts" 10 }
  PsSave }

function PfR8c {
  $h = PfHome
  [void](PsBegin 'R8c' 'hidden-dip' 'a dip of 3 s that the voltage signal does not show, three pumps and two pumps running'); PsNote $h
  foreach($c in @(3, 2.3), @(2, 1.9)){ $global:PfN = $c[0]
    if($PfN -eq 2){ PsWrF 'S1W.ForceLvl' 0.5; [void](PsWaitM { (PsRdI 'S1.NRun') -eq 0 } 900); PsWrI 'S1P3.Drv.OpMode' 0; [void](PsWaitM { -not (PsRdB 'S1P1.Resting') -and -not (PsRdB 'S1P2.Resting') } 600) }
    PsWrF 'S1W.ForceLvl' $c[1]; $t = PsWaitM { (PsRdI 'S1.NRun') -eq $PfN } 1800 20
    PsCheck "$PfN pumps run after $t s" ($t -ge 0)
    PfDip 3
    $d = PsWaitM { (PsRdI 'S1.NRun') -lt $PfN } 60
    PsWarp 2; $t = PsWaitM { (PsRdI 'S1.NRun') -eq $PfN } 900 5; $f = PfFaults
    PsCheck "dip 3 s: the station saw pumps drop ($d s), all $PfN run again after $t s, drive faults: $($f.Count) (0)" ($t -ge 0 -and $f.Count -eq 0)
    PsWarp 10 }
  PsWrI 'S1P3.Drv.OpMode' 2; PsWrF 'S1W.ForceLvl' (-1)
  PsSave }

function PfR8cOne {
  $h = PfHome -lvl 1.1 -inq 20
  [void](PsBegin 'R8c1' 'hidden-dip-one-pump' 'the same dip with one pump alone: its own fault, the next one runs'); PsNote $h
  $t = PsWaitM { (PsRdI 'S1.NRun') -eq 1 } 1200 20; $p = PfOne
  PsCheck "P$p runs alone after $t s" ($t -ge 0 -and $p -gt 0)
  PfDip 3; $global:PfP = $p
  $t = PsWaitM { (PsRdI 'S1.NRun') -eq 1 -and (PfOne) -notin 0, $PfP } 300 5
  PsCheck "P$p drive fault $(PsRdB "S1P$p.Drv.Fault") (True), P$(PfOne) runs after $t s" ((PsRdB "S1P$p.Drv.Fault") -and $t -ge 0)
  PsSave }

function PfR8d {
  $h = PfHome -lvl 1.0 -inq 40
  [void](PsBegin 'R8d' 'pump-pulls-supply-down' 'every start of Pump02 pulls the supply down 5 s later, unseen by the voltage signal'); PsNote $h
  PsWrB 'S1W.ResetTotals' $true; SimSleep 0.3
  $n = 0; $t0 = PsClk; $sw = [Diagnostics.Stopwatch]::StartNew()
  while((PsClk) - $t0 -lt 21600 -and $n -le 6 -and $sw.Elapsed.TotalSeconds -lt 150 -and -not (PsRdB 'S1P2.Drv.Tripped')){
    PsWarp 2; $t = PsWaitM { (PsRdB 'S1W.RunFb[2]') -and (PsRdF 'S1P2.St.RunSec') -gt 5 } 1800 0 60
    if($t -ge 0){ $rs = PsRdF 'S1P2.St.RunSec'; $n++; PfDip 2; PsNote "dip $n at $(PsR1 $rs) s after the start of Pump02" } }
  $tr = PfTripped; $f = PfFaults
  PsCheck "kept out after $n dips (1..4) and $(PsR1 (((PsClk) - $t0) / 60)) min: P$($tr -join ' P') (P2 alone), drive faults $($f.Count) (0)" ($n -ge 1 -and $n -le 4 -and "$tr" -eq '2' -and $f.Count -eq 0)
  PsWarp 10; $t = PsWaitM { (PsRdI 'S1.NRun') -eq 2 } 1800
  PsCheck "Pump02 alarm 1 $(PsRdB 'S1P2.Alm[1]'), the two others run after $t s, overflow $(PsR1 (PsRdL 'S1W.VolOvf')) m3 (< 100)" ((PsRdB 'S1P2.Alm[1]') -and $t -ge 0 -and (PsRdL 'S1W.VolOvf') -lt 100)
  PsWrB 'S1W.Therm[2]' $true; [void](PsWaitM { $false } 60); PsWrB 'S1W.Therm[2]' $false; [void](PsWaitM { $false } 1800)
  PsCheck "a thermal trip and its automatic reset leave it out: $(PsRdB 'S1P2.Drv.Tripped')" (PsRdB 'S1P2.Drv.Tripped')
  PfRestart; [void](PsWaitM { $false } 60)
  PsCheck "CPU restart: still out $(PsRdB 'S1P2.Drv.Tripped'), known to the station: outIx $(PsRdI 'S1.outIx') (2)" ((PsRdB 'S1P2.Drv.Tripped') -and (PsRdI 'S1.outIx') -eq 2)
  PsWrF 'S1W.InQ' 40; PsWrB 'S1P2.OpReset' $true; $t = PsWaitM { PsRdB 'S1W.RunFb[2]' } 3600
  PsCheck "after the reset it runs, after $t s" ($t -ge 0)
  PsSave }

# R10b is the float backup with two dead parts: the level transmitter and the low float. Nothing can tell the pumps that the well is empty but
# their own current, so ONE dry stop at the end of each emptying is the design. The offline model has 34 emptyings and 34 dry stops in 24 h at 8 l/s.
# Second leg, 40 l/s: for 3 h two pumps hold the well without a dry stop, then 8 l/s for 24 h as above
function PfR10bStart([double]$q){
  $h = PfHome -lvl 0.8 -warp 10 -inq $q
  [void](PsBegin "R10b_$q" 'dead-transmitter-and-low-float' "inflow $q l/s, transmitter dead, the low float never makes; one model day$(if($q -gt 10){ ', before it 3 h with the two pumps holding the well' })"); PsNote $h
  PsWrF 'S1W.LowFloatAt' (-1); PsWrI 'S1W.LtMode' 2; PsWrB 'S1W.ResetTotals' $true
  $global:PsJob = @{ id = "R10b_$q"; q = $q; t0 = (PsClk); done = $false; status = ''; fill = 0; dry = 0; lf = $false; hOld = $false; dOld = @($false, $false, $false); n3 = -1; dry3 = -1; end = $(if($q -gt 10){ 97200 } else { 86400 })
    body = { $j = $global:PsJob
      $x = (PsRdI 'S1.NRun') -gt 0; if($x -and -not $j.hOld){ $j.fill++ }; $j.hOld = $x      # an emptying lasts minutes; the high float only a moment, a poll misses it
      foreach($p in 1..3){ $x = PsRdB "S1P$p.Alm[8]"; if($x -and -not $j.dOld[$p - 1]){ $j.dry++ }; $j.dOld[$p - 1] = $x }
      if(PsRdB 'S1.Alm[16]'){ $j.lf = $true }
      if($j.q -gt 10 -and $j.n3 -lt 0 -and $global:PsNow - $j.t0 -ge 10800){ $j.n3 = PsRdI 'S1.NRun'; $j.dry3 = $j.dry; PsWrF 'S1W.InQ' 8 }
      $global:PsDone = ($global:PsNow - $j.t0) -ge $j.end
      $j.status = "emptyings $($j.fill), dry stops $($j.dry), level $(PsRdF 'S1W.Level') m, overflow $(PsR1 (PsRdL 'S1W.VolOvf')) m3" } }
  'started: PsPoll until done (about 8 min of wall time), then PfR10bCheck' }
function PfR10bCheck { $j = $global:PsJob
  if($j.q -gt 10){ PsCheck "after 3 h at $($j.q) l/s: $($j.n3) pumps (2), dry stops $($j.dry3) (0)" ($j.n3 -eq 2 -and $j.dry3 -eq 0) }
  $l = @(1..3 | ? { PsRdB "S1P$_.DryFault" }); $o = PsRdL 'S1W.VolOvf'
  PsCheck "overflow $(PsR1 $o) m3 (0), pumps locked by dry-run faults: $($l.Count) (0)" ($j.done -and $o -lt 0.1 -and $l.Count -eq 0)
  PsCheck "dry stops $($j.dry) for $($j.fill) emptyings (one each is the design, never more)" ($j.fill -ge 3 -and $j.dry -le $j.fill + 1)
  PsCheck "low float alarm seen: $($j.lf)" $j.lf
  PsSave }

function PfR10cStart([double]$k, [double]$q){
  $h = PfHome -lvl 0.8 -warp 10 -inq $q
  [void](PsBegin "R10c_$k" 'main-partly-shut' "friction of the main x $k, inflow $q l/s, transmitter dead: backup on the floats, 8 h"); PsNote $h
  PsWrI 'S1W.LtMode' 2; PsWrF 'S1W.MainK' $k; PsWrF 'S1W.SetLvl' 2.35
  $global:PsJob = @{ id = "R10c_$k"; t0 = (PsClk); done = $false; status = ''; n = 0; old = $false
    body = { $j = $global:PsJob
      $x = (PsRdB 'S1W.HighFloat') -and ((PsRdB 'S1P1.Alm[8]') -or (PsRdB 'S1P2.Alm[8]') -or (PsRdB 'S1P3.Alm[8]')); if($x -and -not $j.old){ $j.n++ }; $j.old = $x
      $global:PsDone = ($global:PsNow - $j.t0) -ge 28800
      $j.status = "dry stops at the high float $($j.n), pumps $(PsRdI 'S1.NRun'), level $(PsRdF 'S1W.Level') m" } }
  'started: PsPoll until done (about 2.5 min of wall time), then PfR10cCheck' }
function PfR10cCheck { $j = $global:PsJob
  PsCheck "dry-run alarms at the high float: $($j.n) (0), pumps running $(PsRdI 'S1.NRun') (2)" ($j.done -and $j.n -eq 0 -and (PsRdI 'S1.NRun') -eq 2)
  PsSave }

# the run feedback of the pump in control missing for one tick, 0.5 s, 2 s (F24 of faults.py)
# A client's write into the state a block keeps can be lost: the block copies its state at the start of the call and writes it back at the end.
# PfKeep writes until the value stays, at most $PfTries times; the tries go into the record. 0 = it did not stay: the test FAILS (a block that takes the value back)
$global:PfTries = 3
function PfKeep([string]$k, [double]$v, [bool]$int = $false){
  for($n = 1; $n -le $PfTries; $n++){ if($int){ PsWrI $k $v } else { PsWrF $k $v }; SimSleep 0.5
    if([Math]::Abs($(if($int){ PsRdI $k } else { PsRdF $k }) - $v) -lt 0.001){ return $n } }
  0 }
# one write in about 60 is lost here (time scale 20, library 1.3 and 2.0.0 alike), so more than 3 writes again in one line is a FAIL too
function PfStayed([string]$what, [int]$want, [int[]]$n){ $more = ($n | % { [Math]::Max($_ - 1, 0) } | Measure-Object -Sum).Sum
  PsCheck "$what written until it stayed, tries $($n -join ' ') (1 to $PfTries each, 0 = it did not stay; written again $more, at most 3; numbers $($n.Count) of $want)" ($n.Count -eq $want -and @($n | ? { $_ -lt 1 }).Count -eq 0 -and $more -le 3) }

# F26 of faults.py: the number of capacity readings is an index into an array. Before: 32767 + 1 = -32768, and the CPU stops
# changed 2027-01-01: each number is written until it stays (one of the three read back 0: results/2027-01-01_2-lib-2.0.0-cpu.log); the limits are as before
function PfF26 {
  $h = PfHome -lvl 0.9 -warp 10 -inq 12
  [void](PsBegin 'F26' 'capacity-counter' 'number of capacity readings written with 32760 in all three pumps, then normal running'); PsNote $h
  $w = @(); foreach($p in 1..3){ $w += PfKeep "S1P$p.CapBase" 34.9; $w += PfKeep "S1P$p.CapMean" 34.9; $w += PfKeep "S1P$p.CapN" 32760 $true }
  PfStayed 'baseline, mean and number of the three pumps' 9 $w; if($w.Count -ne 9 -or $w -contains 0){ PsSave; return }
  $n0 = @(1..3 | % { PsRdI "S1P$_.CapN" }); $global:PfS0 = @(1..3 | % { PsRdD "S1P$_.Starts" })
  $t = PsWaitM { "$($sim.OperatingState)" -ne 'Run' -or @(1..3 | ? { (PsRdD "S1P$_.Starts") - $PfS0[$_ - 1] -ge 10 }).Count -eq 3 } 60000
  $st = "$($sim.OperatingState)"; $n = @(1..3 | % { PsRdI "S1P$_.CapN" }); $k = @(1..3 | % { (PsRdD "S1P$_.Starts") - $PfS0[$_ - 1] })
  PsCheck "numbers $($n0 -join ' ') at the start; after $t s and $($k -join ' ') starts (10 or more): $($n -join ' ') (1 to 32766), CPU $st" ($t -ge 0 -and $st -eq 'Run' -and @($n0 | ? { $_ -ge 30000 }).Count -eq 3 -and @($n | ? { $_ -lt 1 -or $_ -gt 32766 }).Count -eq 0)
  if($st -ne 'Run'){ $sim.Run(); Start-Sleep 5 }
  PsSave }

# F27 of faults.py: a capacity baseline that is a number, but far from the pump
# changed 2027-01-01: starts from a right baseline that is seen to stay (34.9, 12 readings); before, a lost write of a wrong one looked like one thrown away
function PfF27 {
  $h = PfHome -lvl 0.9 -warp 10 -inq 12
  [void](PsBegin 'F27' 'capacity-baseline' 'capacity baseline written with 9000, 110, 9 and 0.2 l/s (nominal 34.7): thrown away at once and measured again; 38 l/s is a baseline and stays'); PsNote $h
  foreach($x in 9000, 110, 9, 0.2, 38){ $keep = $x -eq 38; $n = 0
    $w = @((PfKeep 'S1P2.CapBase' 34.9), (PfKeep 'S1P2.CapMean' 34.9), (PfKeep 'S1P2.CapN' 12 $true)); PfStayed "34.9 l/s and 12 readings" 3 $w
    do { PsWrF 'S1P2.CapBase' $x; $n++; SimSleep 1; $b = PsRdF 'S1P2.CapBase' } while([Math]::Abs($b - 34.9) -lt 0.1 -and $n -lt $PfTries)
    $k = PsRdI 'S1P2.CapN'; $a = (PsRdB 'S1P2.Alm[5]') -or (PsRdB 'S1P2.Alm[6]')
    PsCheck "$x l/s written in place of 34.9 (tries $n): baseline in use $b, readings counted $k, capacity % $(PsRdF 'S1P2.CapPct'), alarm or warning $a" ($(if($keep){ [Math]::Abs($b - 38) -lt 0.1 -and $k -eq 12 } else { $b -eq 0 -and $k -eq 0 }) -and -not $a) }
  PsWrF 'S1P2.CapBase' 0; PsSave }

function PfF24 {
  $h = PfHome -lvl 0.8 -warp 10 -inq 28; PsWrI 'S1P2.Drv.OpMode' 0; PsWrI 'S1P3.Drv.OpMode' 0
  [void](PsBegin 'F24' 'feedback-gap' 'run feedback of Pump01 missing for one tick, 0.5 s and 2 s while the level controller sets the speed'); PsNote $h
  foreach($g in 0.0001, 0.5, 2){
    [void](PsWaitM { (PsRdI 'S1_Spd.S_NO') -eq 3 } 3600 900); PsWarp 1; SimSleep 5
    $n0 = PsRdD 'S1P1.Starts'; $s0 = PsRdF 'S1P1.SpdRef'; PsWrF 'S1W.RunGap[1]' $g; $global:PfOff = 0.0; $global:PfPh = $false; $t0 = $sim.SystemTime
    while(($sim.SystemTime - $t0).TotalSeconds -lt 60){ $global:PfOff = [Math]::Max($PfOff, [Math]::Abs((PsRdF 'S1P1.SpdRef') - $s0)); if((PsRdI 'S1_Spd.S_NO') -ne 3){ $global:PfPh = $true } }
    $n1 = PsRdD 'S1P1.Starts'; $f = PsRdB 'S1P1.Drv.Fault'
    if($g -lt 1){ PsCheck "$(if($g -lt 0.1){'one tick'}else{"$g s"}): speed $s0 %, at most $([Math]::Round($PfOff, 2)) % off in 60 s (1), another phase seen $PfPh, starts $n0 -> $n1, fault $f" ($s0 -gt 50 -and $PfOff -le 1 -and -not $PfPh -and $n1 -eq $n0 -and -not $f) }
    else { PsCheck "$g s: fault of the drive $f" $f }
    PsWarp 10 }
  PsWrB 'S1P1.OpReset' $true; PsWrI 'S1P2.Drv.OpMode' 2; PsWrI 'S1P3.Drv.OpMode' 2; PsSave }

function PfR15 {
  $h = PfHome -lvl 0.8 -inq 20
  [void](PsBegin 'R15' 'transmitter-back-at-the-same-reading' 'dead for 15 and 90 min while pumps run, back at the reading it had'); PsNote $h
  foreach($hold in 900, 5400){
    [void](PsWaitM { (PsRdI 'S1.NRun') -eq 1 } 3600 60); $x = PsRdF 'S1W.Level'
    PsWrI 'S1W.LtMode' 2; [void](PsWaitM { $false } $hold); $t = PsWaitM { (PsRdI 'S1.NRun') -eq 0 } 3600
    PsWrF 'S1W.InQ' 0; PsWrF 'S1W.SetLvl' $x; PsWrI 'S1W.LtMode' 0; $global:PfFroz = $false
    [void](PsWaitM { if((PsRdI 'S1.LtCode') -eq 2){ $global:PfFroz = $true }; $false } 1800)
    PsCheck "dead $hold s, back at $(PsR3 $x) m: code $(PsRdI 'S1.LtCode') (0), 'frozen' seen $PfFroz (False), level believed $(PsRdB 'S1.LevelOk')" ((PsRdI 'S1.LtCode') -eq 0 -and -not $PfFroz -and (PsRdB 'S1.LevelOk'))
    PsWrF 'S1W.InQ' 20 }
  PsSave }

# ---- F22: every whole number and every Real of station 1, its pump 1 and the clock, values out of any range
# Two tests. F22: the program's own numbers, the CPU must run on. F22g: the numbers TIA keeps in the data block of a GRAPH chart (RT_DATA, the steps, S_NO, S_SEL),
# chart S1_Sup: some of them stop the CPU. No client can write them (ExternalWritable off, set by graph.py), only the simulator's interface can, which is what this test uses
# the list comes from the CPU itself (TagInfos: every tag it serves, with its type). fault_tags.txt is the list of the offline simulator: only compared
$global:PfF22Dbs = 'G','Net','Unit','S1','S1_Sup','S1_Pd','S1_Spd','S1_Flt','S1_FltT','S1_Tlm','S1P1','S1P1_Rag','S1W'
$global:PfCharts = 'S1_Sup','S1_Pd','S1_Spd','S1_Flt','S1P1_Rag'
function PfOfChart([string]$n){ $w = $n -split '[.]'; ($PfCharts -contains $w[0]) -and ($w.Count -gt 2 -or $w[1] -in 'S_NO','S_SEL') }
function PfTags([bool]$chart){
  $kind = @{ Int16 = 'INT'; Int32 = 'DINT'; UInt16 = 'UINT'; UInt32 = 'UDINT'; Float = 'REAL'; Double = 'LREAL'; Int8 = 'SINT'; UInt8 = 'USINT'; Int64 = 'LINT'; UInt64 = 'ULINT' }
  $all = @($sim.TagInfos | ? { "$($_.PrimitiveDataType)" -ne 'Struct' -and $_.Dimension.Count -eq 0 })
  $in = @($all | ? { $PfF22Dbs -contains ($_.Name -split '[.]')[0] }); $num = @($in | ? { $kind.ContainsKey("$($_.PrimitiveDataType)") }); $names = @{}; $num | % { $names[$_.Name] = 1 }
  $off = @(Get-Content (Join-Path $PfFolder 'fault_tags.txt') | ? { $_.Trim() } | % { ($_.Trim() -split ' ')[0] }); $offN = @{}; $off | % { $offN[$_] = 1 }
  $more = @($num | ? { -not $offN.ContainsKey($_.Name) }); $less = @($off | ? { -not $names.ContainsKey($_) })
  PsNote "the CPU serves $($all.Count) single tags; $($in.Count) in the $($PfF22Dbs.Count) data blocks of this test, $($num.Count) of them numbers: $(@($num | ? { -not (PfOfChart $_.Name) }).Count) of the program (F22), $(@($num | ? { PfOfChart $_.Name }).Count) of TIA's in $($PfCharts.Count) GRAPH charts (F22g takes those of S1_Sup)"
  PsNote "left out in these blocks: $(@($in | ? { -not $kind.ContainsKey("$($_.PrimitiveDataType)") } | group { "$($_.DataType)" } | sort Count -Descending | % { "$($_.Count) $($_.Name)" }) -join ', ')"
  PsNote "not in the simulator's list ($($off.Count) tags): $($more.Count), $(@($more | ? { -not (PfOfChart $_.Name) }).Count) of them the program's: $(@($more | ? { -not (PfOfChart $_.Name) } | group { "$($_.DataType)" } | % { "$($_.Count) $($_.Name)" }) -join ', '); e.g. $(@($more | ? { -not (PfOfChart $_.Name) } | select -First 8 | % { $_.Name }) -join ' ')"
  PsNote "only in the simulator's list: $($less.Count): $(@($less | select -First 8) -join ' ')"
  $global:PfTagList = @($num | ? { $(if($chart){ $_.Name -like 'S1_Sup.*' -and (PfOfChart $_.Name) } else { -not (PfOfChart $_.Name) }) } | % { [pscustomobject]@{ tag = $_.Name; type = $kind["$($_.PrimitiveDataType)"] } }) }
function PfGet($e){ switch($e.type){ 'SINT' { [int]$sim.ReadInt8($e.tag) } 'USINT' { [int]$sim.ReadUInt8($e.tag) } 'LINT' { $sim.ReadInt64($e.tag) } 'ULINT' { $sim.ReadUInt64($e.tag) } 'INT' { PsRdI $e.tag } 'DINT' { PsRdD $e.tag } 'UINT' { [int]$sim.ReadUInt16($e.tag) } 'UDINT' { [long]$sim.ReadUInt32($e.tag) } 'REAL' { [double]$sim.ReadFloat($e.tag) } 'LREAL' { [double]$sim.ReadDouble($e.tag) } } }
function PfPut($e, $v){ switch($e.type){ 'SINT' { $sim.WriteInt8($e.tag, [sbyte]$v) } 'USINT' { $sim.WriteUInt8($e.tag, [byte]$v) } 'LINT' { $sim.WriteInt64($e.tag, [int64]$v) } 'ULINT' { $sim.WriteUInt64($e.tag, [uint64]$v) } 'INT' { $sim.WriteInt16($e.tag, [int16]$v) } 'DINT' { $sim.WriteInt32($e.tag, [int32]$v) } 'UINT' { $sim.WriteUInt16($e.tag, [uint16]$v) } 'UDINT' { $sim.WriteUInt32($e.tag, [uint32]$v) } 'REAL' { $sim.WriteFloat($e.tag, [single]$v) } 'LREAL' { $sim.WriteDouble($e.tag, [double]$v) } } }
$global:PfF22State = $null
function PfF22g { PfF22 $true }
function PfF22([bool]$chart = $false){
  $sw = [Diagnostics.Stopwatch]::StartNew()
  if($null -eq $PfF22State){
    $h = PfHome -lvl 1.0 -inq 20
    if($chart){ [void](PsBegin 'F22g' 'chart-numbers-out-of-range' 'the numbers TIA keeps in the data block of the GRAPH chart S1_Sup, written through the simulator: only MAX_SACT and OFFSETS stop the CPU') }
    else { [void](PsBegin 'F22' 'numbers-out-of-range' 'every whole number and every Real of the program that the CPU serves in 13 data blocks written with values out of any range, one after the other: the program runs on') }; PsNote $h
    PfTags $chart; $tags = $PfTagList
    $jobs = foreach($e in $tags){ $vals = $(if($e.type -like '*REAL'){ [double]::NaN, -1e9, 3e38 } elseif($e.type -eq 'USINT'){ 0, 33, 255 } elseif($e.type -eq 'SINT'){ -1, 0, 33, 127 } elseif($e.type -like 'U*'){ 0, 33, 32767 } else { -1, 0, 33, 32767 }); foreach($v in $vals){ ,@($e, $v) } }
    $global:PfF22State = @{ jobs = @($jobs); next = 0; bad = @(); no = @() } }
  $r = $PfF22State
  while($r.next -lt $r.jobs.Count -and $r.bad.Count -le $(if($chart){ 80 } else { 12 })){
    if($sw.Elapsed.TotalSeconds -gt 240){ "goes on: $($r.next) of $($r.jobs.Count) writes done, stopped $($r.bad.Count) times"; return }
    $e, $v = $r.jobs[$r.next]; $r.next++
    try { $old = PfGet $e; PfPut $e $v } catch { $r.no += $e.tag; continue }
    SimSleep 0.3
    if("$($sim.OperatingState)" -eq 'Run' -and -not ([Math]::Abs([double]$old) -ge 1e30)){ PfPut $e $old; SimSleep 0.1 }
    if("$($sim.OperatingState)" -ne 'Run'){ $r.bad += "$($e.tag) = $v"; [void](PfHome -lvl 1.0 -inq 20) } }
  $a = PsRdD 'G.Ticks'; SimSleep 2; $b = PsRdD 'G.Ticks'
  $r.bad | % { PsNote "CPU STOPPED after $_" }
  $no = @($r.no | select -Unique); if($no){ PsNote "not writable from outside: $($no.Count) tags: $(@($no | select -First 10) -join ' ')" }
  if($chart){ $odd = @($r.bad | ? { $_ -notmatch '[.]RT_DATA[.](MAX_SACT|OFFSETS[.]\w+) = ' })
    PsCheck "$($r.next) of $($r.jobs.Count) writes: the CPU stopped $($r.bad.Count) times, $($odd.Count) of them outside RT_DATA.MAX_SACT and RT_DATA.OFFSETS (0), ticks go on ($a -> $b)" ($r.next -eq $r.jobs.Count -and $r.jobs.Count -gt 0 -and $odd.Count -eq 0 -and $b -gt $a) }
  else { PsCheck "$($r.next) of $($r.jobs.Count) writes: the CPU stopped $($r.bad.Count) times (0), ticks go on ($a -> $b)" ($r.next -eq $r.jobs.Count -and $r.jobs.Count -gt 0 -and $r.bad.Count -eq 0 -and $b -gt $a) }
  PsCheck "every tag of the list can be written (no: $($no.Count))" ($no.Count -eq 0)
  $global:PfF22State = $null
  PsSave }
function PfF22b {
  $h = PfHome
  [void](PsBegin 'F22b' 'duty-pump-number' 'the number of the duty pump and of the telemetry written out of range: the pumps come all the same'); PsNote $h
  foreach($x in -1, 32767){
    PsWrF 'S1W.ForceLvl' 0.5; [void](PsWaitM { (PsRdI 'S1.NRun') -eq 0 -and -not (PsRdB 'S1P1.Resting') -and -not (PsRdB 'S1P2.Resting') -and -not (PsRdB 'S1P3.Resting') } 1500)
    PsWrF 'S1W.ForceLvl' 2.3; [void](PsWaitM { (PsRdI 'S1.NRun') -ge 1 } 900)
    PsWrI 'S1.Lead' $x; $t = PsWaitM { (PsRdI 'S1.NRun') -eq 3 } 900
    PsCheck "duty pump written with ${x}: three pumps run after $t s" ($t -ge 0) }
  PsWrF 'S1W.ForceLvl' (-1)
  foreach($x in 0, 5){ PsWrI 'S2_Tlm.Id' $x; [void](PsWaitM { $false } 400); $a = PsRdF 'Net.Age[2]'
    PsCheck "telemetry number written with ${x}: station 2 still sends, age $(PsR1 $a) s (< 180)" ($a -lt 180) }
  PsSave }
'fault tests loaded: PfR1 PfR1b PfR8c PfR8cOne PfR8d PfR15 PfF24 PfF22 PfF22g PfF22b; PfR10bStart q, PfR10cStart k q with PsPoll and ...Check'
