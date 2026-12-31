# Bottling line, tests 4..12: blocked chain, starved chain, conservation over 2 h, consecutive rejects, jam, line
# start and run-out, OEE by hand, shift roll-over, changeover.
# Uses test.ps1 (dot-source it first): PkHome, PkBegin, PkNote, PkCheck, PkSave and the host's SimWait / SimSleep.
# Simulator at time scale 20: one read from outside costs about 0.8 s of CPU time, so durations are read from the
# plant clock "G".Clock (or the program's own stopwatches) and every bound is loose: a delay check shows that the
# delay exists and roughly fits.
#   tia.sh sim ". 'C:\<folder>\test.ps1'; . 'C:\<folder>\test2.ps1'"
#   tia.sh sim 'Pk4'   'Pk5'   'Pk7'   'Pk8'   'Pk11'                       one command each
#   tia.sh sim 'Pk6Start', then 'Pk6Poll' until it answers done, then 'Pk6Check'   (the same for 9, 10, 12)
# Each command returns within about two minutes of real time. Result files: results\results-<n>-<name>.txt.

# ---- values (own helpers, so this file does not depend on the names of the reading helpers in test.ps1) ----
$global:PkXIds = @('FILLER', 'CAPPER', 'LABELLER', 'PACKER')      # machine data blocks in line order
function PkXB([string]$k){ [bool]$sim.ReadBool($k) }
function PkXI([string]$k){ [int]$sim.ReadInt16($k) }
function PkXD([string]$k){ [long]$sim.ReadInt32($k) }
function PkXF([string]$k){ [Math]::Round([double]$sim.ReadFloat($k), 4) }
function PkXL([string]$k){ [Math]::Round([double]$sim.ReadDouble($k), 3) }       # LReal
function PkXSetB([string]$k, $v){ $sim.WriteBool($k, [bool]$v) }
function PkXSetI([string]$k, [int]$v){ $sim.WriteInt16($k, [int16]$v) }
function PkXSetD([string]$k, [long]$v){ $sim.WriteInt32($k, [int]$v) }
function PkXSetF([string]$k, [double]$v){ $sim.WriteFloat($k, [single]$v) }
function PkXClk { PkXL 'G.Clock' }                                                 # plant clock, s
function PkXSt([int]$i){ PkXD "G.Mx[$i].St" }                                     # PackML state of machine i
function PkXStates { (1..4 | % { PkXSt $_ }) -join ' ' }
function PkXAllIn([int[]]$states){ @(1..4 | ? { (PkXSt $_) -notin $states }).Count -eq 0 }
function PkXCmd([int]$i, [int]$c){                                                 # operator command to machine i
  $id = $global:PkXIds[$i - 1]
  PkXSetD "$id.PT.Command.CntrlCmd" $c
  PkXSetB "$id.PT.Command.CmdChangeRequest" $true }
function PkXBal { "balance $(PkXD 'Plant.Balance'), ticks with the balance off $(PkXD 'Plant.BalanceBad')" }
function PkXSum([object[]]$v){ $s = 0; foreach($x in $v){ $s += [long]$x }; $s }

# event log after a mark (mark = "G".LogN read before the stimulus): N, Sec, Src, Code, A, B
function PkXLog([long]$mark){
  $n = PkXD 'G.LogN'
  $from = [Math]::Max($mark, $n - 200)
  for($j = $from; $j -lt $n; $j++){
    $ix = $j % 200
    [pscustomobject]@{ N = $j; Sec = (PkXD "G.Log[$ix].Sec"); Src = (PkXI "G.Log[$ix].Src"); Code = (PkXI "G.Log[$ix].Code");
                       A = (PkXD "G.Log[$ix].A"); B = (PkXD "G.Log[$ix].B") } } }
# first state change of machine $src into PackML state $to in a list of events, or $null
function PkXFirst([object[]]$ev, [int]$src, [int]$to){
  @($ev | ? { $_.Code -eq 1 -and $_.Src -eq $src -and $_.B -eq $to }) | Select-Object -First 1 }

# ---- start states ----
function PkXHome {
  PkXSetB 'Line.OpStop' $true                    # line sequences back to Idle, Stop to all
  SimSleep 0.5
  PkHome                                         # machines Stopped, Production, product A, shift clock 08:00, counters reset
  PkXSetB 'Plant.SrcCut' $false; PkXSetB 'Plant.SrcForce' $false
  PkXSetB 'Plant.RandOn' $false; PkXSetB 'Plant.AutoRepair' $false
  1..8 | % { PkXSetB "Plant.TstFault[$_]" $false }
  0..7 | % { PkXSetB "Plant.JamBuf[$_]" $false }
  PkXSetI 'Plant.SinkBuf' -1; PkXSetF 'Plant.FmtSec' 600
  foreach($id in $global:PkXIds){ PkXSetI "$id.TstRejRow" 0; PkXSetI "$id.TstRejEvery" 0; PkXSetF "$id.PT.Command.MachSpeed" 0 }
  PkXSetB 'Line.NoOrder' $false
  if((PkXD 'G.Prod.Id') -ne 1){ PkXSetD 'Line.ForceProd' 1; SimSleep 0.5 }
  PkXSetB 'Plant.TstClear' $true
  SimSleep 0.5
  "home+: states $(PkXStates), product $(PkXD 'G.Prod.Id'), line step $(PkXI 'Line.SeqStep'), $(PkXBal)" }

# the whole line running: home, line start, every machine in Execute, then $settle s
function PkXLineUp([double]$settle = 20){
  $h = PkXHome
  PkXSetB 'Line.OpStart' $true
  $r = SimWait { (PkXI 'Line.SeqStep') -eq 6 } 400 0
  $e = SimWait { PkXAllIn @(6) } 900 0
  SimSleep $settle
  "line up: Running after $r s, every machine in Execute $e s later, states $(PkXStates) ($h)" }

# the FILLER alone: endless source, its outfeed emptied into the sink every tick; Reset, Start
function PkXBench1([double]$spd = 0, [int]$every = 0){
  $h = PkXHome
  $bo = PkXI 'G.Mx[1].BufOut'
  PkXSetI 'Plant.SinkBuf' $bo
  PkXSetB 'Plant.SrcForce' $true
  if($spd -gt 0){ PkXSetF 'FILLER.PT.Command.MachSpeed' $spd }
  if($every -gt 0){ PkXSetI 'FILLER.TstRejEvery' $every }
  SimSleep 5
  PkXCmd 1 1
  [void](SimWait { (PkXSt 1) -eq 4 } 30 0)
  PkXCmd 1 2
  $e = SimWait { (PkXSt 1) -eq 6 } 30 0
  "bench: FILLER state $(PkXSt 1) after $e s, sink buffer $bo, C0 $(PkXD 'G.Buf[0].Cnt') bottles ($h)" }

# shift clock to $target s after midnight (through Shift.OfsSec)
function PkXClockTo([long]$target){
  $cur = PkXD 'Shift.SecOfDay'; $ofs = PkXD 'Shift.OfsSec'
  PkXSetD 'Shift.OfsSec' ($ofs + $target - $cur)
  SimSleep 0.3
  PkXD 'Shift.SecOfDay' }

# ================================================================= 4: blocked chain
function Pk4 {
  $up = PkXLineUp
  PkBegin 4 'blocked-chain' 'line running; PACKER Hold: C3 fills, LABELLER, CAPPER, FILLER go Suspended-blocked in that order and the source stops; Unhold: every machine back in Execute within 120 s; no bottle lost'
  PkNote $up
  PkCheck "line running before the hold: states $(PkXStates) (all 6)" (PkXAllIn @(6))
  $bad0 = PkXD 'Plant.BalanceBad'; $mk = PkXD 'G.LogN'
  PkXCmd 4 4
  $held = SimWait { (PkXSt 4) -eq 11 } 30 0
  PkCheck "PACKER Held after $held s: state $(PkXSt 4) (11), reason $(PkXD 'G.Mx[4].Reason') (20)" ($held -ge 0)
  $chain = SimWait { (PkXSt 1) -eq 5 -and -not (PkXB 'G.SrcRun') } 1200 0
  $srcOff = -not (PkXB 'G.SrcRun')
  $fill = (0..3 | % { PkXF "G.Buf[$_].Fill" }) -join ' / '
  $blk = (1..3 | % { "$(PkXSt $_)/$(PkXB "G.Mx[$_].Blocked")/$(PkXD "G.Mx[$_].Reason")" }) -join ', '
  $allBlk = @(1..3 | ? { (PkXSt $_) -ne 5 -or -not (PkXB "G.Mx[$_].Blocked") }).Count -eq 0
  PkCheck "FILLER, CAPPER, LABELLER Suspended blocked after $chain s (state/blocked/reason $blk; want 5/True/2), source off $srcOff; fill C0..C3 $fill %" ($chain -ge 0 -and $allBlk -and $srcOff)
  $ev = @(PkXLog $mk)
  $s3 = PkXFirst $ev 3 13; $s2 = PkXFirst $ev 2 13; $s1 = PkXFirst $ev 1 13
  $ord = $null -ne $s3 -and $null -ne $s2 -and $null -ne $s1 -and $s3.N -lt $s2.N -and $s2.N -lt $s1.N
  PkCheck "Suspending in the order LABELLER $($s3.Sec) s, CAPPER $($s2.Sec) s, FILLER $($s1.Sec) s (plant clock)" $ord
  $t0 = PkXClk
  PkXCmd 4 5
  $back = SimWait { PkXAllIn @(6) } 600 0
  $t1 = PkXClk
  SimSleep 3
  $stay = PkXAllIn @(6)
  PkCheck "Unhold: every machine in Execute $([Math]::Round($t1 - $t0, 1)) s after the Unhold (<= 120 s), still 3 s later $stay; states $(PkXStates)" ($back -ge 0 -and ($t1 - $t0) -le 120 -and $stay)
  $bal = PkXD 'Plant.Balance'; $bad = (PkXD 'Plant.BalanceBad') - $bad0
  PkCheck "no bottle lost: balance $bal, ticks with the balance off during the test $bad" ($bal -eq 0 -and $bad -eq 0)
  PkSave }

# ================================================================= 5: starved chain
function Pk5 {
  $up = PkXLineUp
  PkBegin 5 'starved-chain' 'line running; source cut: the machines go Suspended-starved front to back, at most one Suspend per machine; no bottle lost'
  PkNote $up
  PkCheck "line running before the cut: states $(PkXStates) (all 6)" (PkXAllIn @(6))
  $bad0 = PkXD 'Plant.BalanceBad'; $mk = PkXD 'G.LogN'
  PkXSetB 'Plant.SrcCut' $true
  $all = SimWait { PkXAllIn @(5) } 1500 0
  SimSleep 10
  $sv = (1..4 | % { "$(PkXSt $_)/$(PkXB "G.Mx[$_].Starved")/$(PkXD "G.Mx[$_].Reason")" }) -join ', '
  $allSt = @(1..4 | ? { (PkXSt $_) -ne 5 -or -not (PkXB "G.Mx[$_].Starved") }).Count -eq 0
  PkCheck "every machine Suspended starved $all s after the cut (state/starved/reason $sv; want 5/True/1)" ($all -ge 0 -and $allSt)
  $ev = @(PkXLog $mk)
  $f = @(1..4 | % { PkXFirst $ev $_ 13 })
  $have = @($f | ? { $null -ne $_ }).Count -eq 4
  $ord = $have -and $f[0].N -lt $f[1].N -and $f[1].N -lt $f[2].N -and $f[2].N -lt $f[3].N
  PkCheck "Suspending front to back: FILLER $($f[0].Sec) s, CAPPER $($f[1].Sec) s, LABELLER $($f[2].Sec) s, PACKER $($f[3].Sec) s" $ord
  $cnt = @(1..4 | % { $m = $_; @($ev | ? { $_.Code -eq 1 -and $_.Src -eq $m -and $_.B -eq 13 }).Count })
  PkCheck "Suspends per machine $($cnt -join ' / ') (each at most 1)" (@($cnt | ? { $_ -gt 1 }).Count -eq 0)
  $bal = PkXD 'Plant.Balance'; $bad = (PkXD 'Plant.BalanceBad') - $bad0
  PkCheck "no bottle lost: balance $bal, ticks with the balance off $bad" ($bal -eq 0 -and $bad -eq 0)
  PkXSetB 'Plant.SrcCut' $false
  PkSave }

# ================================================================= 6: conservation over 2 h
function Pk6Start {
  $h = PkXHome
  PkXSetB 'Plant.RandOn' $true
  PkXSetB 'Plant.AutoRepair' $true
  PkBegin 6 'conservation-2h' '2 h of the line running with random drive faults (MTBF / MTTR, exponential, seeded) and the model technician; the balance source - (buffers + inside + rejects + packed) is read every plant minute and must be 0; the model also counts every tick where it is not'
  PkNote $h
  $global:PkX6 = @{ bad0 = (PkXD 'Plant.BalanceBad'); mins = 0; off = 0; maxAbs = 0; unholds = 0 }
  PkXSetB 'Line.OpStart' $true
  $r = SimWait { (PkXI 'Line.SeqStep') -eq 6 } 400 0
  $global:PkX6.t0 = PkXClk
  $global:PkX6.next = $global:PkX6.t0 + 60
  PkCheck "line Running after $r s: states $(PkXStates)" ($r -ge 0)
  "started at plant clock $($global:PkX6.t0) s; call Pk6Poll until done" }

function Pk6Poll {
  $g = $global:PkX6
  $sw = [Diagnostics.Stopwatch]::StartNew()
  while($sw.Elapsed.TotalSeconds -lt 90 -and $g.next -le $g.t0 + 7200){
    [void](SimWait { (PkXClk) -ge $global:PkX6.next } 200 0)
    $b = PkXD 'Plant.Balance'
    $g.mins++
    if($b -ne 0){ $g.off++ }
    if([Math]::Abs($b) -gt $g.maxAbs){ $g.maxAbs = [Math]::Abs($b) }
    $g.next += 60
    # the operator: a machine held for a reason the model technician does not handle (not 12 reel, 15 drive) is unheld
    for($i = 1; $i -le 4; $i++){
      if((PkXSt $i) -eq 11 -and (PkXD "G.Mx[$i].Reason") -notin 12, 15){ PkXCmd $i 5; $g.unholds++ } }
  }
  $min = [Math]::Round(((PkXClk) - $g.t0) / 60, 1)
  $state = $(if($g.next -gt $g.t0 + 7200){ 'done' } else { 'running' })
  "$state : $min plant min, $($g.mins) minutes read, $($g.off) not 0, states $(PkXStates), packed $(PkXD 'Plant.Packed'), $(PkXBal)" }

function Pk6Check {
  $g = $global:PkX6
  $bad = (PkXD 'Plant.BalanceBad') - $g.bad0
  PkCheck "balance at every plant minute: $($g.mins) minutes read (>= 120), $($g.off) not 0, largest |balance| $($g.maxAbs)" ($g.mins -ge 120 -and $g.off -eq 0)
  PkCheck "balance at every tick (counted in the model): $bad ticks off" ($bad -eq 0)
  $f = @(1..4 | % { PkXD "Plant.FaultCnt[$_]" })
  PkCheck "random faults happened: per machine $($f -join ' / ') (sum > 0); technician resets $(PkXD 'Plant.TechResets'), label reels $(PkXD 'Plant.TechReels'), operator unholds $($g.unholds)" ((PkXSum $f) -gt 0)
  # stop the line so that nothing moves while the counts are read one by one
  PkXSetB 'Line.OpStop' $true
  [void](SimWait { PkXAllIn @(2) } 120 0)
  SimSleep 2
  $src = PkXD 'G.SrcFed'; $pk = PkXD 'Plant.Packed'; $rj = PkXD 'Plant.Rejects'; $sk = PkXD 'Plant.SinkCnt'
  $buf = @(0..3 | % { PkXD "G.Buf[$_].Cnt" }); $wip = @(1..4 | % { PkXD "Plant.Wip[$_]" })
  $sum = (PkXSum $buf) + (PkXSum $wip) + $pk + $rj + $sk
  PkCheck "line stopped, counted by hand: source $src = buffers $($buf -join '+') + inside $($wip -join '+') + rejects $rj + packed $pk + sink $sk = $sum" ($src -eq $sum -and $pk -gt 0)
  PkXSetB 'Plant.RandOn' $false
  PkXSetB 'Plant.AutoRepair' $false
  PkSave }

# ================================================================= 7: consecutive vision rejects
function Pk7 {
  $up = PkXLineUp
  PkBegin 7 'consecutive-rejects' 'line running; 4 vision rejects in a row at the LABELLER: nothing happens; then 5 in a row: LABELLER Held, reason 13, alarm'
  PkNote $up
  $mk = PkXD 'G.LogN'; $r0 = PkXD 'Plant.RejM[3]'
  PkXSetI 'LABELLER.TstRejRow' 4
  $used = SimWait { (PkXI 'Plant.RejForce[3]') -eq 0 -and (PkXI 'LABELLER.TstRejRow') -eq 0 } 60 0
  SimSleep 5
  $r1 = PkXD 'Plant.RejM[3]'
  $holds = @(PkXLog $mk | ? { $_.Code -eq 1 -and $_.Src -eq 3 -and $_.B -eq 10 }).Count
  PkCheck "4 in a row: $($r1 - $r0) rejected (>= 4) after $used s; LABELLER state $(PkXSt 3) (6), Holding $holds times (0), reason $(PkXD 'G.Mx[3].Reason')" ($used -ge 0 -and ($r1 - $r0) -ge 4 -and (PkXSt 3) -eq 6 -and $holds -eq 0)
  # changed after a miss (2026-12-30: 5 written, no Hold, no reason). The program copies TstRejRow to the model and back in every cycle; a write between the
  # two copies is lost (offline: lessons.py L10). Written again only when the number is 0 and fewer than 5 bottles were rejected; the line prints how often
  $r2 = PkXD 'Plant.RejM[3]'; $w5 = 0
  do { $w5++; PkXSetI 'LABELLER.TstRejRow' 5
    $h = SimWait { (PkXSt 3) -in 10, 11 } 60 0 } while($h -lt 0 -and $w5 -lt 3 -and (PkXI 'LABELLER.TstRejRow') -eq 0 -and (PkXD 'Plant.RejM[3]') - $r2 -lt 5)
  [void](SimWait { (PkXSt 3) -eq 11 } 30 0)
  $rs = PkXD 'G.Mx[3].Reason'; $sr = PkXD 'LABELLER.PT.Admin.StopReason.ID'
  $alm = @(0..7 | ? { (PkXD "LABELLER.PT.Admin.Alarm[$_].ID") -eq 13 }).Count
  PkCheck "5 in a row: LABELLER Held after $h s (state $(PkXSt 3), 11), reason $rs, StopReason.ID $sr (13), alarm slots with ID 13: $alm (>= 1)" ((PkXSt 3) -eq 11 -and $rs -eq 13 -and $sr -eq 13 -and $alm -ge 1)
  PkNote "rejected since the 5 were written: $((PkXD 'Plant.RejM[3]') - $r2); written $w5 time(s)"
  PkSave }

# ================================================================= 8: jam
function Pk8 {
  $up = PkXLineUp
  PkBegin 8 'jam' 'line running; the exit of C2 (the LABELLER infeed) blocked: LABELLER Held, reason 14, within 5 s; bottle count unchanged'
  PkNote $up
  $bad0 = PkXD 'Plant.BalanceBad'
  $t0 = PkXClk
  PkXSetB 'Plant.JamBuf[2]' $true
  [void](SimWait { (PkXSt 3) -in 10, 11 } 60 0)
  $t1 = PkXClk
  $d = [Math]::Round($t1 - $t0, 1)
  [void](SimWait { (PkXSt 3) -eq 11 } 30 0)
  $rs = PkXD 'G.Mx[3].Reason'
  PkCheck "LABELLER Holding $d s after the jam (3 s without a bottle; 2.5 .. 6 s with the read cost), now state $(PkXSt 3) (11), reason $rs (14)" ((PkXSt 3) -eq 11 -and $rs -eq 14 -and $d -ge 2.5 -and $d -le 6.0)
  $c1 = PkXD 'G.Buf[2].Cnt'
  SimSleep 3
  $c2 = PkXD 'G.Buf[2].Cnt'
  PkCheck "C2 keeps its bottles while jammed: $c1 -> $c2" ($c2 -ge $c1)
  $bal = PkXD 'Plant.Balance'; $bad = (PkXD 'Plant.BalanceBad') - $bad0
  PkCheck "bottle count unchanged: balance $bal, ticks with the balance off $bad" ($bal -eq 0 -and $bad -eq 0)
  PkXSetB 'Plant.JamBuf[2]' $false
  PkSave }

# ================================================================= 9: line start order, run-out
function Pk9Start {
  $h = PkXHome
  PkBegin 9 'start-runout' 'line start: PACKER, LABELLER, CAPPER, FILLER, source, each once the one after it is in Execute or Suspended-starved, 2 s apart; after 3 min of running a run-out ends with every machine Complete, every buffer and machine empty, then Stopped'
  PkNote $h
  $mk = PkXD 'G.LogN'
  PkXSetB 'Line.OpStart' $true
  $r = SimWait { (PkXI 'Line.SeqStep') -eq 6 } 400 0
  PkCheck "line Running after $r s (sequence step $(PkXI 'Line.SeqStep'), 6)" ($r -ge 0)
  $ev = @(PkXLog $mk)
  $f = @(1..4 | % { PkXFirst $ev $_ 3 })                                   # Starting entered
  $src = @($ev | ? { $_.Code -eq 8 -and $_.A -eq 1 -and $_.B -eq 1 }) | Select-Object -First 1
  $have = @($f | ? { $null -ne $_ }).Count -eq 4 -and $null -ne $src
  if($have){
    $ord = $f[3].N -lt $f[2].N -and $f[2].N -lt $f[1].N -and $f[1].N -lt $f[0].N -and $f[0].N -lt $src.N
    $gaps = @(($f[2].Sec - $f[3].Sec), ($f[1].Sec - $f[2].Sec), ($f[0].Sec - $f[1].Sec), ($src.Sec - $f[0].Sec))
    PkCheck "start order PACKER $($f[3].Sec) s, LABELLER $($f[2].Sec), CAPPER $($f[1].Sec), FILLER $($f[0].Sec), source $($src.Sec) (Starting entered, plant clock)" $ord
    PkCheck "gaps $($gaps -join ' / ') s: each >= 4 s (Starting 3 s, then 2 s apart; the log has 1 s grain)" (@($gaps | ? { $_ -lt 4 }).Count -eq 0)
  } else {
    PkCheck "Starting of every machine and the source in the log: $(@($f | ? { $null -ne $_ }).Count) of 4 machines, source $($null -ne $src)" $false
  }
  $global:PkX9 = @{ phase = 'run'; t0 = (PkXClk) }
  "started; call Pk9Poll until done" }

function Pk9Poll {
  $g = $global:PkX9
  if($g.phase -eq 'run'){
    [void](SimWait { (PkXClk) - $global:PkX9.t0 -ge 180 } 400 0)
    $g.statesRun = PkXStates
    $g.mk = PkXD 'G.LogN'
    $g.tR = PkXClk
    PkXSetB 'Line.OpRunOut' $true
    $g.phase = 'out' }
  if($g.phase -eq 'out'){
    $w = SimWait { (PkXI 'Line.SeqStep') -eq 1 -and (PkXAllIn @(2)) } 1500 0
    if($w -ge 0){ $g.phase = 'done'; $g.tE = PkXClk } }
  $state = $(if($g.phase -eq 'done'){ 'done' } else { 'running' })
  "$state : line step $(PkXI 'Line.SeqStep'), states $(PkXStates), buffers $((0..3 | % { PkXD "G.Buf[$_].Cnt" }) -join ' / ')" }

function Pk9Check {
  $g = $global:PkX9
  PkNote "after 3 min of running: states $($g.statesRun)"
  $ev = @(PkXLog $g.mk)
  $c = @(1..4 | % { $e = PkXFirst $ev $_ 17; $(if($null -ne $e){ $e.Sec } else { -1 }) })
  PkCheck "every machine Complete in the run-out: FILLER $($c[0]) s, CAPPER $($c[1]), LABELLER $($c[2]), PACKER $($c[3]) (plant clock, -1 not seen)" (@($c | ? { $_ -lt 0 }).Count -eq 0)
  PkCheck "Complete front to back: $($c -join ' <= ')" ($c[0] -le $c[1] -and $c[1] -le $c[2] -and $c[2] -le $c[3])
  $buf = @(0..3 | % { PkXD "G.Buf[$_].Cnt" }); $wip = @(1..4 | % { PkXD "Plant.Wip[$_]" })
  PkCheck "empty after the run-out: buffers $($buf -join ' / '), inside $($wip -join ' / ')" (@(@($buf) + @($wip) | ? { $_ -ne 0 }).Count -eq 0)
  PkCheck "then Stopped: states $(PkXStates) (all 2), line step $(PkXI 'Line.SeqStep') (1); the run-out took $([Math]::Round(($g.tE - $g.tR) / 60, 1)) min" ((PkXAllIn @(2)) -and (PkXI 'Line.SeqStep') -eq 1)
  $src = PkXD 'G.SrcFed'; $pk = PkXD 'Plant.Packed'; $rj = PkXD 'Plant.Rejects'
  PkCheck "every bottle from the source packed or rejected: $src = $pk + $rj; $(PkXBal)" ($src -eq ($pk + $rj) -and (PkXD 'Plant.Balance') -eq 0)
  PkSave }

# ================================================================= 10: OEE by hand
function Pk10Start {
  $b = PkXBench1 270 90
  PkXSetB 'Plant.AutoRepair' $true
  PkBegin 10 'oee-by-hand' 'FILLER alone (endless source and sink), planned 60 min, MachSpeed 270 bpm, a 6 min drive fault at minute 20 (Held; the model technician resets the drive and unholds), every 90th bottle rejected. By hand: run 54 min, total 14 580, good 14 418, A 0.900, P 0.900, Q 0.9889, OEE 0.801; each within 0.005'
  PkNote $b
  PkCheck "FILLER in Execute (state $(PkXSt 1)) at set value $(PkXF 'FILLER.PT.Status.MachSpeed') bpm (270)" ((PkXSt 1) -eq 6 -and [Math]::Abs((PkXF 'FILLER.PT.Status.MachSpeed') - 270) -lt 0.5)
  PkXSetB 'Shift.OpClose' $true                  # a new shift: OEE from 0
  [void](SimWait { (PkXL 'FILLER.Oee.PlanSec') -lt 2 } 10 0)
  $global:PkX10 = @{ phase = 'pre'; t0 = (PkXClk); mk = (PkXD 'G.LogN'); manual = $false }
  "started at plant clock $($global:PkX10.t0) s; call Pk10Poll until done" }

function Pk10Poll {
  $g = $global:PkX10
  $sw = [Diagnostics.Stopwatch]::StartNew()
  while($sw.Elapsed.TotalSeconds -lt 75 -and $g.phase -ne 'done'){
    if($g.phase -eq 'pre'){
      $w = SimWait { (PkXL 'FILLER.Oee.PlanSec') -ge 1200 } 600 0
      if($w -ge 0){ PkXSetB 'Plant.TstFault[1]' $true; $g.tf = PkXClk; $g.phase = 'fault' }
    } elseif($g.phase -eq 'fault'){
      $w = SimWait { (PkXClk) - $global:PkX10.tf -ge 360 } 600 0
      if($w -ge 0){ PkXSetB 'Plant.TstFault[1]' $false; $g.tc = PkXClk; $g.stAtEnd = PkXSt 1; $g.phase = 'repair' }
    } elseif($g.phase -eq 'repair'){
      $w = SimWait { (PkXSt 1) -eq 6 } 20 0
      if($w -lt 0){                              # the technician did not act: reset the drive and unhold by hand
        PkXSetB 'M_FILLER.OpReset' $true; SimSleep 0.5; PkXCmd 1 5; $g.manual = $true
        [void](SimWait { (PkXSt 1) -eq 6 } 20 0) }
      $g.tx = PkXClk; $g.phase = 'run'
    } else {
      $w = SimWait { (PkXL 'FILLER.Oee.PlanSec') -ge 3600 } 600 0
      if($w -ge 0){ $g.phase = 'done' }
    }
  }
  $state = $(if($g.phase -eq 'done'){ 'done' } elseif($g.phase -eq 'fault'){ 'held' } else { 'running' })
  "$state : phase $($g.phase), planned $([Math]::Round((PkXL 'FILLER.Oee.PlanSec') / 60, 1)) min, run $([Math]::Round((PkXL 'FILLER.Oee.RunSec') / 60, 1)) min, FILLER state $(PkXSt 1)" }

function Pk10Check {
  $g = $global:PkX10
  $oA = PkXF 'FILLER.Oee.A'; $oP = PkXF 'FILLER.Oee.P'; $oQ = PkXF 'FILLER.Oee.Q'; $oO = PkXF 'FILLER.Oee.OEE'
  $run = PkXL 'FILLER.Oee.RunSec'; $plan = PkXL 'FILLER.Oee.PlanSec'
  $tot = PkXD 'FILLER.Oee.TotCnt'; $good = PkXD 'FILLER.Oee.GoodCnt'
  PkNote "planned $([Math]::Round($plan / 60, 2)) min, run $([Math]::Round($run / 60, 2)) min, total $tot, good $good"
  PkCheck "A $oA (0.900 +- 0.005)" ([Math]::Abs($oA - 0.900) -le 0.005)
  PkCheck "P $oP (0.900 +- 0.005)" ([Math]::Abs($oP - 0.900) -le 0.005)
  PkCheck "Q $oQ (0.9889 +- 0.005)" ([Math]::Abs($oQ - 0.9889) -le 0.005)
  PkCheck "OEE $oO (0.801 +- 0.005)" ([Math]::Abs($oO - 0.801) -le 0.005)
  $goodHand = [Math]::Round($tot - $tot / 90)
  $totHand = [Math]::Round(270 * $run / 60)     # the read comes some seconds after minute 60: 270 bpm x the run time read
  PkCheck "counts: total $tot (270 bpm x run time = $totHand +- 0.5 %; 14 580 at exactly 54 min), good $good (total - total / 90 = $goodHand +- 2)" ([Math]::Abs($tot - $totHand) -le 0.005 * $totHand -and [Math]::Abs($good - $goodHand) -le 2)
  $ev = @(PkXLog $g.mk | ? { $_.Code -eq 1 -and $_.Src -eq 1 })
  $hd = @($ev | ? { $_.B -eq 10 }) | Select-Object -First 1
  $ex = $null
  if($null -ne $hd){ $ex = @($ev | ? { $_.B -eq 6 -and $_.N -gt $hd.N }) | Select-Object -First 1 }
  $down = $(if($null -ne $hd -and $null -ne $ex){ $ex.Sec - $hd.Sec } else { -1 })
  PkCheck "out of Execute for the fault: $down s (6 min + holding, technician, unholding: 360 .. 400 s)" ($down -ge 360 -and $down -le 400)
  $rs = PkXF 'FILLER.Oee.ReasonSec[8]'
  PkCheck "booked under reason 15 (drive fault): $rs s (340 .. 400)" ($rs -ge 340 -and $rs -le 400)
  PkNote "drive reset and Unhold: $(if($g.manual){ 'by the test (the technician did not act)' } else { 'by the model technician' })"
  PkXSetB 'Plant.SrcForce' $false
  PkXSetB 'Plant.AutoRepair' $false
  PkSave }

# ================================================================= 11: shift roll-over
function Pk11 {
  $b = PkXBench1
  PkBegin 11 'shift-rollover' 'FILLER producing; shift clock set to 13:58; two closes by hand make earlier records; at 14:00 the shift closes by itself: record of shift 1 at 14:00, counters and OEE reset, the earlier records moved down and kept'
  PkNote $b
  $now = PkXClockTo (13 * 3600 + 58 * 60)
  PkCheck "shift clock $(PkXI 'Shift.Hour'):$(PkXI 'Shift.Minute') ($now s), shift $(PkXI 'Shift.ShiftNo') (13:58, 1)" ((PkXI 'Shift.ShiftNo') -eq 1 -and (PkXI 'Shift.Hour') -eq 13)
  PkXSetB 'Shift.OpClose' $true; SimSleep 2
  PkXSetB 'Shift.OpClose' $true; SimSleep 2
  $n0 = PkXI 'Shift.NRec'; $c0 = PkXD 'Shift.Rec[0].CloseSec'; $c1 = PkXD 'Shift.Rec[1].CloseSec'
  [void](SimWait { (PkXD 'Shift.SecOfDay') -ge 50390 } 200 0)
  $p0 = PkXD 'FILLER.PT.Admin.ProdProcessedCount'; $tot0 = PkXD 'FILLER.ProdProcessedTotal'
  $roll = SimWait { (PkXI 'Shift.ShiftNo') -eq 2 } 60 0
  $p1 = PkXD 'FILLER.PT.Admin.ProdProcessedCount'; $tot1 = PkXD 'FILLER.ProdProcessedTotal'; $ss = PkXL 'FILLER.Oee.ShiftSec'
  $n1 = PkXI 'Shift.NRec'
  $r0 = "shift $(PkXI 'Shift.Rec[0].ShiftNo') closed at $(PkXI 'Shift.Rec[0].CloseHm'), FILLER total $(PkXD 'Shift.Rec[0].Kpi[1].Total'), good $(PkXD 'Shift.Rec[0].Kpi[1].Good')"
  PkCheck "roll-over $roll s after 13:59:50: shift $(PkXI 'Shift.ShiftNo') (2); record $r0 (1, 1400)" ($roll -ge 0 -and (PkXI 'Shift.Rec[0].ShiftNo') -eq 1 -and (PkXI 'Shift.Rec[0].CloseHm') -eq 1400)
  PkCheck "the record holds the shift's count: FILLER total $(PkXD 'Shift.Rec[0].Kpi[1].Total') >= $p0 read 10 s before" ((PkXD 'Shift.Rec[0].Kpi[1].Total') -ge $p0 -and $p0 -gt 0)
  PkCheck "counters reset: FILLER processed this shift $p0 -> $p1, OEE shift time $ss s (< 10); lifetime total kept $tot0 -> $tot1" ($p1 -lt ($p0 / 4) -and $ss -lt 10 -and $tot1 -ge $tot0)
  $e0 = PkXD 'Shift.Rec[1].CloseSec'; $e1 = PkXD 'Shift.Rec[2].CloseSec'
  PkCheck "earlier records kept and moved down: records $n0 -> $n1, close times $c0 / $c1 now at places 1 / 2: $e0 / $e1" ($n1 -eq [Math]::Min($n0 + 1, 6) -and $e0 -eq $c0 -and $e1 -eq $c1)
  PkXSetB 'Plant.SrcForce' $false
  PkSave }

# ================================================================= 12: changeover A -> C
function Pk12Start {
  $h = PkXHome
  PkBegin 12 'changeover' 'changeover A -> C: refused while the line runs; from a stopped line product C loads (speeds, fill time, case size), the format change takes 10 min, the line starts again; the time is booked as planned downtime (reason 30), not as an availability loss'
  PkNote $h
  PkXSetB 'Line.OpStart' $true
  $r = SimWait { (PkXI 'Line.SeqStep') -eq 6 } 400 0
  $ref0 = PkXD 'Line.Refused'; $mk = PkXD 'G.LogN'
  PkXSetD 'Line.NextProd' 3
  PkXSetB 'Line.OpChange' $true
  SimSleep 1
  $ref1 = PkXD 'Line.Refused'
  PkCheck "while running (line step $(PkXI 'Line.SeqStep') after $r s): refused, Refused $ref0 -> $ref1, product $(PkXD 'G.Prod.Id') (1), changeover step $(PkXI 'Line.ChgStep') (1)" ($r -ge 0 -and $ref1 -eq $ref0 + 1 -and (PkXD 'G.Prod.Id') -eq 1 -and (PkXI 'Line.ChgStep') -eq 1)
  PkXSetB 'Line.OpStop' $true
  $s = SimWait { PkXAllIn @(2) } 60 0
  PkCheck "Stop now: every machine Stopped after $s s" ($s -ge 0)
  $g = @{ mk = $mk; done = $false; plan0 = (PkXL 'FILLER.Oee.PlanSec'); rs0 = (PkXF 'FILLER.Oee.ReasonSec[11]'); a0 = (PkXF 'FILLER.Oee.A'); t0 = (PkXClk) }
  PkXSetB 'Line.OpChange' $true
  $l = SimWait { (PkXI 'Line.ChgStep') -eq 3 } 30 0
  $prodId = PkXD 'G.Prod.Id'; $pf = PkXF 'G.Prod.FillT'; $pr = PkXF 'G.Prod.Rate'; $pc = PkXD 'G.Prod.CaseSz'
  PkCheck "from Stopped: accepted, format change running after $l s; product $prodId, fill $pf s, rate $pr bpm, case $pc (3, 7.6, 150, 12)" ($l -ge 0 -and $prodId -eq 3 -and [Math]::Abs($pf - 7.6) -lt 0.01 -and [Math]::Abs($pr - 150) -lt 0.01 -and $pc -eq 12)
  $pd = (1..4 | % { "$(PkXB "G.Mx[$_].PlanDown")/$(PkXD "G.Mx[$_].PlanReason")" }) -join ', '
  $pdOk = @(1..4 | ? { -not (PkXB "G.Mx[$_].PlanDown") -or (PkXD "G.Mx[$_].PlanReason") -ne 30 }).Count -eq 0
  PkCheck "planned downtime on every machine: $pd (True/30)" $pdOk
  $global:PkX12 = $g
  "changeover started; call Pk12Poll until done" }

function Pk12Poll {
  $g = $global:PkX12
  $w = SimWait { (PkXI 'Line.ChgStep') -eq 1 } 1400 0
  if($w -ge 0 -and -not $g.done){
    $g.done = $true; $g.t1 = PkXClk
    $g.plan1 = PkXL 'FILLER.Oee.PlanSec'; $g.rs1 = PkXF 'FILLER.Oee.ReasonSec[11]'; $g.a1 = PkXF 'FILLER.Oee.A' }
  $state = $(if($g.done){ 'done' } else { 'running' })
  "$state : changeover step $(PkXI 'Line.ChgStep'), format change left $(PkXF 'Plant.FmtLeft') s, line step $(PkXI 'Line.SeqStep'), states $(PkXStates)" }

function Pk12Check {
  $g = $global:PkX12
  $span = $g.t1 - $g.t0; $dPlan = $g.plan1 - $g.plan0; $dRs = $g.rs1 - $g.rs0
  PkCheck "changeover done $([Math]::Round($span / 60, 1)) min after the request (format change 10 min + start of the line), line step $(PkXI 'Line.SeqStep') (6)" ($g.done -and $span -ge 600 -and (PkXI 'Line.SeqStep') -eq 6)
  $ds = @(1..4 | % { PkXF "$($global:PkXIds[$_ - 1]).PT.Admin.MachDesignSpeed" })
  $want = @(150.0, 165.0, 172.5, 180.0)
  $dsOk = @(0..3 | ? { [Math]::Abs($ds[$_] - $want[$_]) -gt 0.5 }).Count -eq 0
  PkCheck "design speeds for product C: $($ds -join ' / ') bpm (150 / 165 / 172.5 / 180)" $dsOk
  PkCheck "case size in use $(PkXD 'G.Prod.CaseSz') (12)" ((PkXD 'G.Prod.CaseSz') -eq 12)
  PkCheck "booked as planned downtime: FILLER planned time +$([Math]::Round($dPlan, 1)) s over the $([Math]::Round($span, 0)) s changeover (<= 30 s), changeover reason time +$([Math]::Round($dRs, 1)) s (>= 590 s)" ($dPlan -le 30 -and $dRs -ge 590)
  PkCheck "no availability loss from it: FILLER A $($g.a0) before, $($g.a1) after (not lower by more than 0.02)" ($g.a1 -ge $g.a0 - 0.02)
  $ev = @(PkXLog $g.mk | ? { $_.Code -eq 8 })
  $kinds = ($ev | % { "$($_.A)" }) -join ' '
  PkCheck "line events logged: $kinds (6 refused, 5 changeover start, 7 changeover done among them)" ((@($ev | ? { $_.A -eq 6 }).Count -ge 1) -and (@($ev | ? { $_.A -eq 5 }).Count -ge 1) -and (@($ev | ? { $_.A -eq 7 }).Count -ge 1))
  PkSave }
