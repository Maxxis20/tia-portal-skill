# Bottling line tests: infrastructure, PkHome and tests 1..3 (one FILLER on a single-machine bench).
# Dot-source in the simulator host ($sim, SimWait, SimSleep exist), at sim-speed 20:
#   tia.sh sim ". 'C:\packml\test.ps1'"          defines the functions (the host keeps them)
#   tia.sh sim 'Pk1 1'  then  'Pk1 2'             test 1 in two calls (each under two minutes); 'Pk1' runs both
#   tia.sh sim 'Pk2' ... 'Pk3'                    one test per command (each starts with PkHome)
# test2.ps1 (the line tests) uses the same helpers: load this file first. Durations are read from the plant clock
# "G".Clock; one read from outside costs about 0.8 s of CPU time at scale 20, so a delay check only shows that the
# delay exists and roughly fits. Each test writes results\results-<n>-<name>.txt (stimulus, every check with PASS /
# FAIL and its numbers, verdict).
param([string]$OutDir = 'C:\packml\results')
$global:PkDir = $OutDir
New-Item -ItemType Directory -Force $PkDir | Out-Null
$sim.UpdateTagList()

# ---- values ----
function PkB([string]$k){ [bool]$sim.ReadBool($k) }
function PkI([string]$k){ [int]$sim.ReadInt16($k) }
function PkD([string]$k){ [long]$sim.ReadInt32($k) }
function PkF([string]$k){ [Math]::Round([double]$sim.ReadFloat($k), 3) }
function PkL([string]$k){ [Math]::Round([double]$sim.ReadDouble($k), 3) }       # LReal
function PkN([string]$k){ try { PkI $k } catch { PkD $k } }                        # Int or DInt
function PkSetB([string]$k, $v){ $sim.WriteBool($k, [bool]$v) }
function PkSetI([string]$k, [int]$v){ $sim.WriteInt16($k, [int16]$v) }
function PkSetD([string]$k, [long]$v){ $sim.WriteInt32($k, [int]$v) }
function PkSetF([string]$k, [double]$v){ $sim.WriteFloat($k, [single]$v) }
function PkClock { try { PkL 'G.Clock' } catch { PkF 'G.ClockR' } }                # plant clock, s
function PkNear($a, $b, $tol){ [Math]::Abs([double]$a - [double]$b) -le $tol }

# ---- event log: objects after a mark (a mark = "G".LogN read before the stimulus) ----
# Codes: 1 state change (A from, B to), 2 command rejected (A command, B state), 3 mode change, 4 mode change refused,
# 5 stop reason, 6 alarm, 7 warning, 8 line event, 9 technician action. Src: 0 line, 1..8 machine.
function PkLogSince([long]$mark){
  $n = PkD 'G.LogN'
  $from = [Math]::Max($mark, $n - 200)
  for($j = $from; $j -lt $n; $j++){
    $ix = $j % 200
    [pscustomobject]@{ N = $j; Sec = (PkD "G.Log[$ix].Sec"); Src = (PkI "G.Log[$ix].Src"); Code = (PkI "G.Log[$ix].Code"); A = (PkD "G.Log[$ix].A"); B = (PkD "G.Log[$ix].B") } } }

# ---- result files ----
if($null -eq $global:PkCount){ $global:PkCount = 0; $global:PkBad = 0 }
function PkBegin([int]$n, [string]$name, [string]$text){
  $global:PkCur = [ordered]@{ n = $n; name = $name; text = $text; started = (Get-Date).ToString('s'); clock0 = (PkClock); lines = New-Object System.Collections.ArrayList; pass = 0; fail = 0 }
  "TEST $n $name : $text" }
function PkNote([string]$text){ [void]$global:PkCur.lines.Add("     $text"); "     $text" }
function PkCheck([string]$text, [bool]$ok){
  $global:PkCount++
  if($ok){ $global:PkCur.pass++ } else { $global:PkCur.fail++; $global:PkBad++ }
  $l = $(if($ok){ 'PASS ' } else { 'FAIL ' }) + $text
  [void]$global:PkCur.lines.Add($l)
  $l }
function PkSave {
  $c = $global:PkCur
  $v = $(if($c.fail -eq 0 -and $c.pass -gt 0){ 'PASS' } else { "FAIL ($($c.fail) of $($c.pass + $c.fail))" })
  $p = Join-Path $PkDir ("results-{0}-{1}.txt" -f $c.n, $c.name)
  $txt = @("test $($c.n) $($c.name)", "stimulus: $($c.text)", "started: $($c.started) (plant clock $($c.clock0) s, ended $(PkClock) s)", '') + $c.lines + @('', "verdict: $v ($($c.pass) of $($c.pass + $c.fail) checks passed)")
  [IO.File]::WriteAllLines($p, [string[]]$txt)
  "verdict $($c.n) $($c.name): $v -> $p" }

# ---- the line (machines.json order = index 1..) ----
$global:PkM = 'FILLER','CAPPER','LABELLER','PACKER'
$global:PkConv = 'C0','C1','C2','C3'             # infeed conveyors (drives M_C0 ..), line.json order
function PkIdx([string]$m){ [Array]::IndexOf($global:PkM, $m) + 1 }

# ---- PackML: state numbers, commands, the state table ----
$global:PkName = @{ 1 = 'Clearing'; 2 = 'Stopped'; 3 = 'Starting'; 4 = 'Idle'; 5 = 'Suspended'; 6 = 'Execute'; 7 = 'Stopping';
  8 = 'Aborting'; 9 = 'Aborted'; 10 = 'Holding'; 11 = 'Held'; 12 = 'Unholding'; 13 = 'Suspending'; 14 = 'Unsuspending';
  15 = 'Resetting'; 16 = 'Completing'; 17 = 'Complete' }
$global:PkCmdNo = @{ Reset = 1; Start = 2; Stop = 3; Hold = 4; Unhold = 5; Suspend = 6; Unsuspend = 7; Abort = 8; Clear = 9 }
$global:PkCmdName = @{ 1 = 'Reset'; 2 = 'Start'; 3 = 'Stop'; 4 = 'Hold'; 5 = 'Unhold'; 6 = 'Suspend'; 7 = 'Unsuspend'; 8 = 'Abort'; 9 = 'Clear' }
$global:PkActing = 15, 3, 6, 16, 10, 12, 13, 14, 7, 8, 1
# state-complete: acting state -> next state
$global:PkSC = @{ 15 = 4; 3 = 6; 6 = 16; 16 = 17; 10 = 11; 12 = 6; 13 = 5; 14 = 6; 7 = 2; 8 = 9; 1 = 2 }
# the state a command leads to from a state (the state table in README.md); the state itself = no transition (rejected)
function PkExpect([int]$s, [int]$c){
  switch($c){
    1 { if($s -in 2, 17){ return 15 } }
    2 { if($s -eq 4){ return 3 } }
    3 { if($s -notin 2, 7, 8, 9, 1){ return 7 } }
    4 { if($s -eq 6){ return 10 } }
    5 { if($s -eq 11){ return 12 } }
    6 { if($s -eq 6){ return 13 } }
    7 { if($s -eq 5){ return 14 } }
    8 { if($s -notin 8, 9){ return 8 } }
    9 { if($s -eq 9){ return 1 } }
  }
  $s }
function PkSN([int]$s){ "$($global:PkName[$s])($s)" }

# ---- one machine ----
function PkSt([string]$m){ [int](PkD "$m.PT.Status.StateCurrent") }
function PkCmd([string]$m, $c){
  $no = $(if($c -is [string]){ $global:PkCmdNo[$c] } else { [int]$c })
  if($null -eq $no){ throw "PkCmd: unknown command $c" }
  PkSetD "$m.PT.Command.CntrlCmd" $no
  PkSetB "$m.PT.Command.CmdChangeRequest" $true }
function PkMode([string]$m, [int]$mode){
  PkSetD "$m.PT.Command.UnitMode" $mode
  PkSetB "$m.PT.Command.UnitModeChangeRequest" $true
  [void](SimWait { -not (PkB "$m.PT.Command.UnitModeChangeRequest") } 5 0)
  [int](PkD "$m.PT.Status.UnitModeCurrent") }
function PkWaitSt([string]$m, [int]$st, [double]$limit = 30){ SimWait { (PkSt $m) -eq $st } $limit 0 }
function PkWaitAny([string]$m, [int[]]$sts, [double]$limit = 30){ SimWait { (PkSt $m) -in $sts } $limit 0 }
function PkDone([string]$m){ PkSetB "$m.TstDone" $true }

# Any state -> Stopped: Abort, (Aborting done), Clear, (Clearing done). TstDone ends the acting states at once.
function PkToStopped([string]$m){
  for($k = 0; $k -lt 8; $k++){
    $s = PkSt $m
    if($s -eq 2){ return $true }
    if($s -eq 9){ PkCmd $m 'Clear'; [void](PkWaitAny $m @(1, 2) 10) }
    elseif($s -in 8, 1){ PkDone $m; [void](PkWaitAny $m @(9, 2) 10) }
    else { PkCmd $m 'Abort'; [void](PkWaitAny $m @(8, 9) 10) } }
  (PkSt $m) -eq 2 }

# Paths from Stopped to each state: commands, D = state-complete now (TstDone)
$global:PkPath = @{
  2 = @(); 15 = @('Reset'); 4 = @('Reset', 'D'); 3 = @('Reset', 'D', 'Start'); 6 = @('Reset', 'D', 'Start', 'D')
  16 = @('Reset', 'D', 'Start', 'D', 'D'); 17 = @('Reset', 'D', 'Start', 'D', 'D', 'D')
  10 = @('Reset', 'D', 'Start', 'D', 'Hold'); 11 = @('Reset', 'D', 'Start', 'D', 'Hold', 'D')
  12 = @('Reset', 'D', 'Start', 'D', 'Hold', 'D', 'Unhold')
  13 = @('Reset', 'D', 'Start', 'D', 'Suspend'); 5 = @('Reset', 'D', 'Start', 'D', 'Suspend', 'D')
  14 = @('Reset', 'D', 'Start', 'D', 'Suspend', 'D', 'Unsuspend')
  7 = @('Reset', 'D', 'Stop'); 8 = @('Abort'); 9 = @('Abort', 'D'); 1 = @('Abort', 'D', 'Clear') }
# PkGoto <machine> <PackML state> [-Hold]: walks there by commands and TstDone; with -Hold (default) TstHoldDone
# stays TRUE so the machine stands in an acting state. Returns $true when the machine is in the state.
function PkGoto([string]$m, [int]$target, [bool]$hold = $true){
  PkSetB "$m.TstHoldDone" $true
  if(-not (PkToStopped $m)){ return $false }
  $s = 2
  foreach($x in $global:PkPath[$target]){
    if($x -eq 'D'){ $nx = $global:PkSC[$s]; PkDone $m }
    else { $nx = PkExpect $s $global:PkCmdNo[$x]; PkCmd $m $x }
    if((PkWaitSt $m $nx 10) -lt 0){ return $false }
    $s = $nx }
  PkSetB "$m.TstHoldDone" $hold
  $true }

# ---- start state ----
function PkModelHealthy {
  PkSetB 'Plant.RandOn' $false; PkSetB 'Plant.AutoRepair' $false; PkSetB 'Plant.SrcCut' $false
  try { PkSetB 'Plant.SrcForce' $false } catch {}
  for($i = 1; $i -le 8; $i++){ PkSetB "Plant.TstFault[$i]" $false }
  for($b = 0; $b -le 7; $b++){ PkSetB "Plant.JamBuf[$b]" $false }
  PkSetI 'Plant.SinkBuf' -1 }
function PkHome {
  try { PkSetB 'Line.OpStop' $true } catch {}
  PkModelHealthy
  foreach($m in $global:PkM){
    foreach($k in 'TstDone', 'Jog', 'TstHoldDone'){ PkSetB "$m.$k" $false }
    PkSetB "$m.PT.Command.CmdChangeRequest" $false
    PkSetI "$m.TstRejRow" 0; PkSetI "$m.TstRejEvery" 0
    PkSetF "$m.PT.Command.MachSpeed" 0
    PkSetB "$m.Couple" $true
    PkSetB "M_$m.OpReset" $true }
  foreach($c in $global:PkConv){ PkSetB "M_$c.OpReset" $true }
  SimSleep 0.5
  $stop = @($global:PkM | ? { -not (PkToStopped $_) })
  foreach($m in $global:PkM){ [void](PkMode $m 1) }
  # model empty, product A, counters
  PkSetB 'Plant.TstClear' $true
  PkSetD 'G.Prod.Id' 0                       # the unit block loads product 1 when the id is 0
  SimSleep 0.5
  foreach($m in $global:PkM){
    # the block copies its memory at the start of a call and back at its end: one write in between is lost, the machine then counts
    # bottles that are not there and never completes a run-out (test 9, 2026-12-31). So: write until the value stays
    for($q = 0; $q -lt 20; $q++){
      PkSetD "$m.Inside" 0; PkSetI "$m.RejRow" 0; PkSetF "$m.JamSec" 0
      SimSleep 0.5
      if((PkD "$m.Inside") -eq 0 -and (PkI "$m.RejRow") -eq 0){ break } }
    if($q -ge 20){ throw "PkHome: $m.Inside or RejRow does not stay 0" }
    PkSetB "$m.ReelReplaced" $true; PkSetB "$m.OpShiftReset" $true }
  # shift clock to 08:00 (06-14 shift, 2 h in, before the break)
  try {
    $h = PkN 'Shift.Hour'; $mi = PkN 'Shift.Minute'; $o = PkD 'Shift.OfsSec'
    $d = 8 * 3600 - ($h * 3600 + $mi * 60)
    PkSetD 'Shift.OfsSec' ($o + $d)
  } catch {}
  SimSleep 1
  foreach($m in $global:PkM){ PkSetB "$m.OpShiftReset" $true }
  PkSetB 'Line.OpShiftReset' $true
  SimSleep 0.5
  $sh = try { "{0:00}:{1:00}" -f (PkN 'Shift.Hour'), (PkN 'Shift.Minute') } catch { 'n/a' }
  "home: not stopped: $($stop -join ' '), modes $(($global:PkM | % { PkD "$_.PT.Status.UnitModeCurrent" }) -join ' '), product $(PkD 'G.Prod.Id') rate $(PkF 'G.Prod.Rate'), C0 $(PkD 'G.Buf[0].Cnt'), balance $(PkD 'Plant.Balance'), shift clock $sh" }

# Single-machine bench for machine m: its outfeed buffer is the endless sink, the source runs without the line
# control (Plant.SrcForce) when $src.
function PkBench([string]$m, [bool]$src, [bool]$couple){
  $i = PkIdx $m
  PkSetI 'Plant.SinkBuf' (PkI "G.Mx[$i].BufOut")
  PkSetB 'Plant.SrcForce' $src
  PkSetB "$m.Couple" $couple }

# ================= test 1: the state table =================
# From each of the 17 states each of the 9 commands: the next state is the table's or unchanged (then counted
# as rejected), 153 lines; then state-complete from each acting state (TstHoldDone off), 10 lines.
$global:PkOrder1 = 2, 15, 4, 3, 6, 16, 17, 10, 11, 12, 13, 5, 14
$global:PkOrder2 = 7, 8, 9, 1
function PkCase([string]$m, [int]$src, [int]$c){
  $exp = PkExpect $src $c
  $global:PkR0 = PkD "$m.RejCmdCnt"
  $global:PkSrc = $src
  PkCmd $m $c
  $w = SimWait { -not (PkB "$m.PT.Command.CmdChangeRequest") -and (((PkD "$m.RejCmdCnt") -ne $global:PkR0) -or ((PkSt $m) -ne $global:PkSrc)) } 5 0
  $s1 = PkSt $m; $r1 = PkD "$m.RejCmdCnt"
  if($exp -eq $src){
    $ok = ($s1 -eq $src -and $r1 -eq $global:PkR0 + 1)
    PkCheck ("{0,-20} {1,-9} -> {2,-20} expected unchanged, rejected count +{3}" -f (PkSN $src), $global:PkCmdName[$c], (PkSN $s1), ($r1 - $global:PkR0)) $ok
  } else {
    $ok = ($s1 -eq $exp -and $r1 -eq $global:PkR0)
    PkCheck ("{0,-20} {1,-9} -> {2,-20} expected {3}, rejected count +{4}" -f (PkSN $src), $global:PkCmdName[$c], (PkSN $s1), (PkSN $exp), ($r1 - $global:PkR0)) $ok
  } }
function PkTable([string]$m, [int[]]$states){
  foreach($src in $states){
    $rej = @(1..9 | ? { (PkExpect $src $_) -eq $src })
    $acc = @(1..9 | ? { (PkExpect $src $_) -ne $src })
    if(-not (PkGoto $m $src)){
      foreach($c in 1..9){ [void](PkCheck ("{0,-20} {1,-9} : state not reached (now {2})" -f (PkSN $src), $global:PkCmdName[$c], (PkSN (PkSt $m))) $false) }
      continue }
    $here = $true
    foreach($c in ($rej + $acc)){
      if(-not $here){ if(-not (PkGoto $m $src)){ [void](PkCheck ("{0,-20} {1,-9} : state not reached again" -f (PkSN $src), $global:PkCmdName[$c]) $false); continue } }
      PkCase $m $src $c
      if((PkExpect $src $c) -ne $src){ $here = $false } } } }
# state-complete: the predecessor (a wait state or Execute) with TstHoldDone, then TstHoldDone off and the last
# step; time from the step to the next state, read on the plant clock
$global:PkScOrder = 15, 3, 16, 10, 12, 13, 14, 7, 8, 1
$global:PkScFrom = @{ 15 = @(2, 'Reset'); 3 = @(4, 'Start'); 16 = @(6, 'D'); 10 = @(6, 'Hold'); 12 = @(11, 'Unhold');
  13 = @(6, 'Suspend'); 14 = @(5, 'Unsuspend'); 7 = @(6, 'Stop'); 8 = @(6, 'Abort'); 1 = @(9, 'Clear') }
function PkScAll([string]$m){
  foreach($st in $global:PkScOrder){
    $pre = $global:PkScFrom[$st][0]; $step = $global:PkScFrom[$st][1]
    $ta = PkF "$m.TAct[$st]"
    if(-not (PkGoto $m $pre $false)){ [void](PkCheck "SC $(PkSN $st): predecessor $(PkSN $pre) not reached" $false); continue }
    if($pre -eq 6){ SimSleep 3 }                       # Execute: the drive at speed, so the stop conditions count
    $c0 = PkClock
    if($step -eq 'D'){ PkDone $m } else { PkCmd $m $step }
    $in = PkWaitSt $m $st 5
    $nx = $global:PkSC[$st]
    $w = PkWaitSt $m $nx 30
    $sec = [Math]::Round((PkClock) - $c0, 1)
    PkCheck ("SC {0,-20} -> {1,-12} after {2} s from the step (acting time {3} s; expected about {3} .. {4} s)" -f (PkSN $st), (PkSN (PkSt $m)), $sec, $ta, ($ta + 4)) ($in -ge 0 -and $w -ge 0 -and $sec -ge 0.7 * $ta -and $sec -le $ta + 4) }
  PkSetB "$m.TstHoldDone" $false
  [void](PkToStopped $m) }

# Pk1 [part]: 0 all, 1 = first 13 source states (new result), 2 = the other 4 states + state-complete (saves).
function Pk1([int]$part = 0){
  $m = 'FILLER'
  if($part -le 1){
    PkHome
    PkBench $m $false $false
    PkBegin 1 'state-table' 'FILLER alone (outfeed C1 = sink, no source, Couple FALSE): from each of the 17 states each of the 9 commands (153 cases, TstHoldDone holds the acting states), then state-complete from each acting state'
    PkNote "rejected count at start $(PkD "$m.RejCmdCnt")"
    PkTable $m $global:PkOrder1 }
  if($part -eq 0 -or $part -eq 2){
    if($null -eq $global:PkCur -or $global:PkCur.n -ne 1){ PkHome; PkBench $m $false $false; PkBegin 1 'state-table' 'second part only (run Pk1 1 first for the whole table)' }
    PkBench $m $false $false
    PkTable $m $global:PkOrder2
    PkNote 'state-complete, TstHoldDone off:'
    PkScAll $m
    PkSetB "$m.Couple" $true
    PkSave }
  else { "part 1 done ($($global:PkCur.pass) pass, $($global:PkCur.fail) fail so far): run Pk1 2" } }

# ================= test 2: unit modes =================
function Pk2 {
  $m = 'FILLER'
  PkHome
  PkBench $m $true $true
  PkBegin 2 'modes' 'FILLER: mode change refused outside Stopped / Aborted; Maintenance caps the speed at 30 % of design, no Suspend, nothing to OEE; Manual jog'
  # refused in Idle and Execute
  [void](PkGoto $m 4)
  $mk = PkD 'G.LogN'; $r0 = PkD "$m.ModeRefCnt"
  $md = PkMode $m 2
  $lg = @(PkLogSince $mk | ? { $_.Code -eq 4 -and $_.Src -eq 1 }).Count
  PkCheck "Idle: Maintenance refused: mode $md (1), refused count +$((PkD "$m.ModeRefCnt") - $r0), log code 4: $lg" ($md -eq 1 -and (PkD "$m.ModeRefCnt") -eq $r0 + 1 -and $lg -ge 1)
  [void](PkGoto $m 6)
  $md = PkMode $m 3
  PkCheck "Execute: Manual refused: mode $md (1), state $(PkSN (PkSt $m))" ($md -eq 1 -and (PkSt $m) -eq 6)
  # taken in Aborted and in Stopped
  [void](PkGoto $m 9)
  $md = PkMode $m 2
  PkCheck "Aborted: Maintenance taken: mode $md (2)" ($md -eq 2)
  [void](PkToStopped $m)
  $md1 = PkMode $m 1
  $md2 = PkMode $m 2
  PkCheck "Stopped: Production taken ($md1), then Maintenance taken ($md2)" ($md1 -eq 1 -and $md2 -eq 2)
  # Maintenance run: speed, no Suspend, no OEE
  PkSetB "$m.TstHoldDone" $false
  $tot0 = PkD "$m.Oee.TotCnt"; $sh0 = PkL "$m.Oee.ShiftSec"; $p0 = PkD "$m.PT.Admin.ProdProcessedCount"
  PkCmd $m 'Reset'; [void](PkWaitSt $m 4 20); PkCmd $m 'Start'
  $ex = PkWaitSt $m 6 30
  SimSleep 10
  $des = PkF "$m.PT.Admin.MachDesignSpeed"; $set = PkF "$m.PT.Status.MachSpeed"; $cur = PkF "$m.PT.Status.CurMachSpeed"; $pct = PkF "$m.SpdPct"
  PkCheck "Maintenance in Execute ($ex s): set $set, actual $cur bottles/min, drive request $pct % (design $des; at most 30 %: $([Math]::Round(0.3 * $des, 1)))" ($ex -ge 0 -and $set -le 0.3 * $des + 0.01 -and $cur -le 0.3 * $des + 1 -and $pct -le 30.01)
  PkSetB 'Plant.SrcCut' $true
  $emp = SimWait { (PkD 'G.Buf[0].Cnt') -le 2 } 300 0
  SimSleep 8
  PkCheck "Maintenance, infeed empty ($emp s) for 8 s: state $(PkSN (PkSt $m)) (no Suspend: Execute 6), Suspends $(PkD "$m.SuspCnt")" ($emp -ge 0 -and (PkSt $m) -eq 6 -and (PkD "$m.SuspCnt") -eq 0)
  $p1 = PkD "$m.PT.Admin.ProdProcessedCount"
  PkCheck "nothing to OEE: processed $p0 -> $p1, OEE total $tot0 -> $(PkD "$m.Oee.TotCnt"), OEE shift time $sh0 -> $(PkL "$m.Oee.ShiftSec") s" ($p1 -gt $p0 -and (PkD "$m.Oee.TotCnt") -eq $tot0 -and (PkL "$m.Oee.ShiftSec") -eq $sh0)
  PkSetB 'Plant.SrcCut' $false
  PkCmd $m 'Stop'; [void](PkWaitSt $m 2 30)
  # Manual: hold-to-run
  $md = PkMode $m 3
  PkSetB "$m.Jog" $true; SimSleep 3
  $on = PkB "M_$m.Out"; $pj = PkF "$m.SpdPct"; $sj = PkSt $m
  PkSetB "$m.Jog" $false; SimSleep 1
  $off = PkB "M_$m.Out"
  PkCheck "Manual ($md): Jog -> drive on $on at $pj % (20), state $(PkSN $sj) (Stopped); Jog off -> drive on $off" ($md -eq 3 -and $on -and (PkNear $pj 20 0.01) -and $sj -eq 2 -and -not $off)
  $md = PkMode $m 1
  PkCheck "back to Production: mode $md" ($md -eq 1)
  PkSetB 'Plant.SrcForce' $false
  PkSave }

# ================= test 3: starved, interlock, abort and restart =================
function Pk3 {
  $m = 'FILLER'
  PkHome
  PkBench $m $true $true
  PkBegin 3 'starved' 'FILLER in Production, coupled, source feeding C0, C1 = sink: source cut -> Suspended (reason 1), no fills meanwhile, source back -> Execute, no bottle lost; Abort, Clear, Reset, Start'
  $bb0 = PkD 'Plant.BalanceBad'
  PkCmd $m 'Reset'; [void](PkWaitSt $m 4 20); PkCmd $m 'Start'
  $ex = PkWaitSt $m 6 30
  $run = SimWait { (PkD 'G.Buf[0].Cnt') -ge 100 } 120 0
  SimSleep 10
  PkCheck "running: Execute ($ex s), C0 $(PkD 'G.Buf[0].Cnt') bottles, drive $(PkF "M_$m.Spd") %, filled $(PkD "$m.FillCnt")" ($ex -ge 0 -and (PkSt $m) -eq 6 -and (PkD "$m.FillCnt") -gt 0)
  PkSetB 'Plant.SrcCut' $true
  $emp = SimWait { (PkD 'G.Buf[0].Cnt') -le 2 } 300 0
  $c1 = PkClock
  $sus = PkWaitSt $m 5 30
  $c2 = PkClock
  $dl = [Math]::Round($c2 - $c1, 1)
  PkCheck "source cut: C0 at most 2 bottles after $emp s; Suspended $dl s later (about 5 s: 3 s starved, then Suspending and the drive ramp; reads from outside add about 1 s)" ($emp -ge 0 -and $sus -ge 0 -and $dl -le 6.5)
  PkCheck "stop reason $(PkD "$m.PT.Admin.StopReason.ID") (1 starved), Starved $(PkB "$m.PT.Status.EquipmentInterlock.Starved"), Suspends $(PkD "$m.SuspCnt") (1)" ((PkD "$m.PT.Admin.StopReason.ID") -eq 1 -and (PkB "$m.PT.Status.EquipmentInterlock.Starved") -and (PkD "$m.SuspCnt") -eq 1)
  $f1 = PkD "$m.FillCnt"
  SimSleep 10
  $f2 = PkD "$m.FillCnt"
  PkCheck "interlock: fill count $f1 -> $f2 over 10 s Suspended, state $(PkSN (PkSt $m))" ($f2 -eq $f1 -and (PkSt $m) -eq 5)
  PkSetB 'Plant.SrcCut' $false
  $bk = PkWaitSt $m 6 60
  SimSleep 5
  $bal = PkD 'Plant.Balance'; $bb = PkD 'Plant.BalanceBad'
  PkCheck "source back: Execute after $bk s (C0 $(PkD 'G.Buf[0].Cnt')), stop reason $(PkD "$m.PT.Admin.StopReason.ID") (0); no bottle lost: balance $bal, ticks with a balance error $bb0 -> $bb" ($bk -ge 0 -and $bal -eq 0 -and $bb -eq $bb0)
  PkCmd $m 'Abort'
  $a = PkWaitSt $m 9 20
  PkCheck "Abort from Execute: Aborted ($a s), stop reason $(PkD "$m.PT.Admin.StopReason.ID") (16)" ($a -ge 0 -and (PkD "$m.PT.Admin.StopReason.ID") -eq 16)
  PkCmd $m 'Clear'
  $c = PkWaitSt $m 2 20
  PkCheck "Clear: Stopped ($c s)" ($c -ge 0)
  PkCmd $m 'Reset'
  $r = PkWaitSt $m 4 20
  PkCheck "Reset: Idle ($r s)" ($r -ge 0)
  PkCmd $m 'Start'
  $s = PkWaitSt $m 6 30
  SimSleep 3
  PkCheck "Start: Execute ($s s), drive $(PkF "M_$m.Spd") %, balance $(PkD 'Plant.Balance')" ($s -ge 0 -and (PkSt $m) -eq 6 -and (PkD 'Plant.Balance') -eq 0)
  PkCmd $m 'Stop'; [void](PkWaitSt $m 2 30)
  PkSetB 'Plant.SrcForce' $false
  PkSave }

function PkAll1 { Pk1; Pk2; Pk3; "checks: $PkCount, failed: $PkBad" }
'test.ps1 loaded: Pk1 [1|2], Pk2, Pk3, PkHome, PkGoto <machine> <state>; results to ' + $PkDir
