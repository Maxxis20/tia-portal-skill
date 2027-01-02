# Wastewater pumping stations (examples/pumpstn): scripted tests P1..P3, S1..S11, N1..N3 of the task (the full
# prompt in PROMPT.md), on Station 1 unless the task says otherwise (Stations 2 and 3 keep running).
# Dot-source in the simulator host ($sim, SimWait, SimSleep exist), CPU at sim-speed 20:
#   tia.sh sim ". 'C:\pumpstn\test.ps1'"        defines the functions (the host keeps them)
#   tia.sh sim 'PsP1'   (P2 P3 S1 S2 S3 S8 S9 S11 N1 N2)       one command each, each starts with PsHome
#   tia.sh sim 'PsS5Start', then 'PsPoll' until it answers done, then 'PsS5Check'   (also S4 S6 S7 S10 N3)
# Time: "G".Warp = model s per CPU s, the sim-speed 20 multiplies on top (Warp 10 = 200 model s per wall s).
# Everything is measured on the model clock "G".Clock or on the program's own stopwatches (RunSec, SeqSec, Age):
# one read from outside costs about 40 ms of wall time = 0.8 CPU s = 0.8 x Warp model s, so a level at a switch
# point is read with Warp 0.5 near it (about 2 mm between reads), and a start time is clock - RunSec.
# Result files: <ResultDir>\<id>.txt (stimulus, PASS / FAIL lines with the numbers, model time span, Warp, verdict).
param([string]$OutDir = 'C:\pumpstn\results')
$global:ResultDir = $OutDir
New-Item -ItemType Directory -Force $global:ResultDir | Out-Null
$sim.UpdateTagList()

# ================================================================= values
function PsRdB([string]$k){ [bool]$sim.ReadBool($k) }
function PsRdI([string]$k){ [int]$sim.ReadInt16($k) }                 # Int
function PsRdD([string]$k){ [long]$sim.ReadInt32($k) }                # DInt
function PsRdF([string]$k){ [Math]::Round([double]$sim.ReadFloat($k), 4) }     # Real
function PsRdL([string]$k){ [Math]::Round([double]$sim.ReadDouble($k), 3) }    # LReal
function PsWrB([string]$k, $v){ $sim.WriteBool($k, [bool]$v) }
function PsWrI([string]$k, [int]$v){ $sim.WriteInt16($k, [int16]$v) }
function PsWrF([string]$k, [double]$v){ $sim.WriteFloat($k, [single]$v) }
# state that a block copies at the start of its call and writes back at the end: a write that lands in the call is lost (seen 2026-12-27: S7, P3)
# Outside a test (PsHome) there is nothing to note into: the note itself failed there and was taken for a lost write (S2, S5)
function PsWrSure([string]$k, [double]$v, [bool]$int = $true){
  for($n = 1; $n -le 8; $n++){ if($int){ PsWrI $k $v } else { PsWrF $k $v }; SimSleep 0.5; if([Math]::Abs($(if($int){ PsRdI $k } else { PsRdF $k }) - $v) -lt 0.001){ if($n -gt 1 -and $null -ne $global:PsCur){ PsNote "$k written $n times until it stayed" }; return } }
  throw "$k did not take $v" }
function PsWrL([string]$k, [double]$v){ $sim.WriteDouble($k, [double]$v) }
function PsClk { PsRdL 'G.Clock' }                                     # model clock, s
function PsR1([double]$v){ [Math]::Round($v, 1) }
function PsR3([double]$v){ [Math]::Round($v, 3) }
function PsBits([int]$m){ ($m -band 1) + (($m -shr 1) -band 1) + (($m -shr 2) -band 1) }
function PsFirstBit([int]$m){ foreach($p in 1, 2, 3){ if(($m -band (1 -shl ($p - 1))) -ne 0){ return $p } }; 0 }
function PsMaskTxt([int]$m){ $s = @(1..3 | Where-Object { ($m -band (1 -shl ($_ - 1))) -ne 0 } | ForEach-Object { "P$_" }); if($s.Count -eq 0){ 'none' } else { $s -join '+' } }

# Warp: written only when it changes; every Warp used is listed in the result file. Below 5 = a fine window
# (the poll loop then reads without a pause).
if($null -eq $global:PsWarpNow){ $global:PsWarpNow = [double]$sim.ReadFloat('G.Warp') }
function PsWarp([double]$w){
  if($global:PsWarpNow -ne $w){
    $sim.WriteFloat('G.Warp', [single]$w); $global:PsWarpNow = $w
    if($null -ne $global:PsCur -and -not $global:PsCur.warps.Contains($w)){ [void]$global:PsCur.warps.Add($w) } }
  $global:PsFine = $w -lt 5 }

# Wait on the model clock until $cond holds for $hold model s; returns the model s from the call until it first
# held, -1 = not within $secs model s (or $wall s of wall time). Inside $cond use $global: names for own state.
function PsWaitM([scriptblock]$cond, [double]$secs = 600, [double]$hold = 0, [double]$wall = 240){
  $psw_t0 = PsClk; $psw_since = -1.0
  $psw_sw = [Diagnostics.Stopwatch]::StartNew()
  while($true){
    $psw_c = PsClk
    if(& $cond){
      if($psw_since -lt 0){ $psw_since = $psw_c }
      if($psw_c - $psw_since -ge $hold){ return [Math]::Round($psw_since - $psw_t0, 1) }
    } else { $psw_since = -1.0 }
    if($psw_c - $psw_t0 -ge $secs -or $psw_sw.Elapsed.TotalSeconds -ge $wall){ return -1 } } }

# Poll loop: runs $body once per sample ($global:PsNow = model clock read at the start of the sample) until the
# body sets $global:PsDone, $secs model s have passed, or $wall s of wall time. Returns 'done', 'time' or 'wall'.
# The body keeps its state in $global: hashtables (it may run again in a later command: PsPoll).
function PsLoop([scriptblock]$body, [double]$secs, [double]$wall = 270, [int]$pollMs = 100){
  $psl_t0 = PsClk
  $psl_sw = [Diagnostics.Stopwatch]::StartNew()
  $global:PsDone = $false
  while($true){
    $psl_it = $psl_sw.ElapsedMilliseconds
    $global:PsNow = PsClk
    [void](& $body)
    if($global:PsDone){ return 'done' }
    if($global:PsNow - $psl_t0 -ge $secs){ return 'time' }
    if($psl_sw.Elapsed.TotalSeconds -ge $wall){ return 'wall' }
    if(-not $global:PsFine){
      $psl_r = $pollMs - ($psl_sw.ElapsedMilliseconds - $psl_it)
      if($psl_r -gt 10){ Start-Sleep -Milliseconds ([int]$psl_r) } } } }

# Long tests: ...Start sets $global:PsJob (body, t0, status), PsPoll runs it for about 4 min of wall time and
# answers 'running' or 'done' with a status line, ...Check writes the result file.
function PsPoll([double]$wall = 240){
  $j = $global:PsJob
  if($null -eq $j){ return 'done : no long test started' }
  if(-not $j.done){
    $r = PsLoop $j.body 1.0e9 $wall
    if($r -eq 'done'){ $j.done = $true } }
  $st = $(if($j.done){ 'done' } else { 'running' })
  "$st : $($j.id) model +$([Math]::Round(((PsClk) - $j.t0) / 3600.0, 2)) h, $($j.status)" }

# ================================================================= pump start / stop tracker
# Each change of the run mask (S1.Tlm.RunMask, bit 0..2 = pump 1..3 running) is an event with the model time and
# the true level of the sample before (T0, L0) and of the sample that saw it (T1, L1): the switch lies between.
function PsTrkNew { $global:PsTr = @{ m = -1; l = 0.0; t = 0.0; ev = (New-Object System.Collections.ArrayList); maxN = 0 } }
function PsTrk([double]$c, [double]$l, [int]$m){
  $tr = $global:PsTr
  if($tr.m -ge 0 -and $m -ne $tr.m){
    $n0 = PsBits $tr.m; $n1 = PsBits $m
    $kind = $(if($n0 -eq 0 -and $n1 -gt 0){ 'start' } elseif($n1 -eq 0 -and $n0 -gt 0){ 'stop' } elseif($n1 -gt $n0){ 'add' } elseif($n1 -lt $n0){ 'drop' } else { 'swap' })
    [void]$tr.ev.Add([pscustomobject]@{ Kind = $kind; T0 = $tr.t; T1 = $c; L0 = $tr.l; L1 = $l; M0 = $tr.m; M1 = $m; N = $n1 }) }
  if((PsBits $m) -gt $tr.maxN){ $tr.maxN = PsBits $m }
  $tr.m = $m; $tr.l = $l; $tr.t = $c }
function PsTrkList([string]$kind){ @($global:PsTr.ev | Where-Object { $_.Kind -eq $kind }) }
function PsTrkCount([string]$kind){ (PsTrkList $kind).Count }
function PsNewBits($e){ $e.M1 -band (-bnot $e.M0) -band 7 }
function PsLvlTxt($e){ '{0:0.000}..{1:0.000} m' -f $e.L0, $e.L1 }
function PsLvlIn($e, [double]$lo, [double]$hi){ $e.L0 -ge $lo -and $e.L0 -le $hi -and $e.L1 -ge $lo -and $e.L1 -le $hi }
function PsEvTxt($e, [double]$t0){
  $pm = $(if($e.Kind -in 'stop', 'drop'){ $e.M0 -band (-bnot $e.M1) -band 7 } else { PsNewBits $e })
  '{0} {1} at {2} (t {3}..{4} s)' -f $e.Kind, (PsMaskTxt $pm), (PsLvlTxt $e), (PsR1 ($e.T0 - $t0)), (PsR1 ($e.T1 - $t0)) }

# ================================================================= result files
function PsBegin([string]$id, [string]$name, [string]$text){
  $global:PsCur = [ordered]@{ id = $id; name = $name; text = $text; started = (Get-Date).ToString('s'); clock0 = (PsClk);
                              warps = (New-Object System.Collections.ArrayList); lines = (New-Object System.Collections.ArrayList); pass = 0; fail = 0 }
  [void]$global:PsCur.warps.Add($global:PsWarpNow)
  "TEST $id $name : $text" }
function PsNote([string]$t){ [void]$global:PsCur.lines.Add("     $t"); "     $t" }
function PsCheck([string]$t, [bool]$ok){
  if($ok){ $global:PsCur.pass++ } else { $global:PsCur.fail++ }
  $l = $(if($ok){ 'PASS ' } else { 'FAIL ' }) + $t
  [void]$global:PsCur.lines.Add($l)
  $l }
function PsSave {
  if($global:PsHomeFail){ PsCheck $global:PsHomeFail $false; $global:PsHomeFail = $null }
  $c = $global:PsCur
  $c1 = PsClk
  $v = $(if($c.fail -eq 0 -and $c.pass -gt 0){ 'PASS' } else { "FAIL ($($c.fail) of $($c.pass + $c.fail))" })
  $p = Join-Path $global:ResultDir ('{0}.txt' -f $c.id)
  $span = PsR1 ($c1 - $c.clock0)
  $txt = @("test $($c.id) $($c.name)", "stimulus: $($c.text)", "started: $($c.started)",
           "model time: $($c.clock0) .. $c1 s (span $span s = $([Math]::Round($span / 3600.0, 2)) h, model day $([Math]::Floor($c.clock0 / 86400)))",
           "warp: $(@($c.warps) -join ', ') model s per CPU s, x sim-speed 20", '') + $c.lines + @('', "verdict: $v ($($c.pass) of $($c.pass + $c.fail) checks passed)")
  [IO.File]::WriteAllLines($p, [string[]]$txt)
  $global:PsCur = $null
  PsWarp 10
  "verdict $($c.id): $v -> $p" }

# ================================================================= home state
# Model clock to the next $tod (s since midnight; forward only). A jump over 03:00 would request a pump-down:
# the requests are cleared after it.
function PsClockTo([double]$tod){
  $c = PsClk
  $t = [Math]::Floor($c / 86400) * 86400 + $tod
  if($t -le $c + 30){ $t += 86400 }
  PsWrL 'G.SetClock' $t; PsWrB 'G.SetClockCmd' $true
  SimSleep 0.5
  foreach($n in 1..3){ PsWrB "S$n.PdReq" $false }
  $t }
# Operator resets of a station and its pumps: Auto, start limit 10, reset (clears thermal / rag / dry-run history,
# lockouts, blocked), station reset (transmitter frozen / contradiction, storm).
function PsResetUnits([int]$n){
  foreach($p in 1..3){ PsWrI "S$($n)P$p.Drv.OpMode" 2; PsWrI "S$($n)P$p.MaxStarts" 10; PsWrB "S$($n)P$p.OpReset" $true }
  PsWrB "S$n.AltHours" $false
  PsWrB "S$n.OpReset" $true }
function PsRagIdle([int]$n){ (PsRdI "S$($n)P1_Rag.S_NO") -eq 1 -and (PsRdI "S$($n)P2_Rag.S_NO") -eq 1 -and (PsRdI "S$($n)P3_Rag.S_NO") -eq 1 }
function PsStates([int]$n = 1){ (1..3 | ForEach-Object { PsRdI "S$($n)P$_.PState" }) -join '/' }

# Everything the plant and the program keep, back to normal: every model test input of the three wells to its
# default (InQ -1, InFactor 1, storm off and a running storm profile cancelled, rag / thermal / seal / drive faults
# off, transmitter normal, high float not forced, mains on, generator available, ForceLvl -1, noise on), links up,
# pumps and stations reset, Station 1 held at 0.5 m until its pumps stopped and rested (180 s), every sequence
# idle, the clock at the next $tod, the next duty pump Pump01 (leadOld 3), then Station 1's inflow ($inq, -1 =
# diurnal) and level ($lvl) and the Warp of the test. Stations 2 and 3: level 0.9 m, diurnal inflow, running.
function PsHome([double]$lvl = 0.8, [double]$warp = 10, [double]$tod = 36000, [double]$inq = -1){
  $notes = New-Object System.Collections.ArrayList
  PsWarp 10
  foreach($n in 1..3){
    $w = "S$($n)W"
    PsWrF "$w.InQ" (-1); PsWrF "$w.InFactor" 1; PsWrB "$w.StormGo" $false
    try { PsWrF "$w.stormT" (-1) } catch { [void]$notes.Add("$w.stormT not writable: a running storm profile goes on") }
    foreach($p in 1..3){ PsWrF "$w.Rag[$p]" 0; PsWrB "$w.RagSticky[$p]" $false; PsWrB "$w.Therm[$p]" $false; PsWrB "$w.Seal[$p]" $false; PsWrB "$w.DrvFail[$p]" $false }
    PsWrI "$w.LtMode" 0; PsWrF "$w.LtFreezeAt" 1.0; PsWrB "$w.HfForce" $false
    # plant faults of test_faults.ps1: left standing they spoil the next test (2026-12-30: the main 3.5 times as stiff, S2 with 4 stops)
    PsWrF "$w.LowFloatAt" 0.30; PsWrF "$w.MainK" 0; PsWrB "$w.DipHid" $false; PsWrB "$w.FlowZero" $false; PsWrI "$w.NanAt" 0; PsWrB "$w.LfBroken" $false
    foreach($p in 1..3){ PsWrB "$w.Weld[$p]" $false }
    PsWrB "$w.MainsOff" $false; PsWrB "$w.GenOff" $false; PsWrB "$w.NoiseOn" $true
    PsWrB "Net.Cut[$n]" $false
    if($n -eq 1){ PsWrF "$w.ForceLvl" 0.5 } else { PsWrF "$w.ForceLvl" (-1); PsWrF "$w.SetLvl" 0.9 }
    PsResetUnits $n }
  SimSleep 0.5
  # a float backup ends only at the low float: let the water touch it once
  foreach($n in 1..3){
    if((PsRdI "S$($n)_Flt.S_NO") -ne 1){
      PsWrF "S$($n)W.ForceLvl" 0.25
      [void](PsWaitM { (PsRdI "S$($n)_Flt.S_NO") -eq 1 } 60)
      if($n -eq 1){ PsWrF 'S1W.ForceLvl' 0.5 } else { PsWrF "S$($n)W.ForceLvl" (-1); PsWrF "S$($n)W.SetLvl" 0.9 }
      [void]$notes.Add("S$n float backup ended by a forced low float") } }
  $idle = PsWaitM { (PsRdI 'S1.NRun') -eq 0 -and (PsRdI 'S1_Sup.S_NO') -eq 1 -and (PsRdI 'S1_Pd.S_NO') -eq 1 -and (PsRdI 'S2_Sup.S_NO') -eq 1 -and (PsRdI 'S3_Sup.S_NO') -eq 1 -and (PsRagIdle 1) } 1500
  $rest = PsWaitM { -not (PsRdB 'S1P1.Resting') -and -not (PsRdB 'S1P2.Resting') -and -not (PsRdB 'S1P3.Resting') } 400
  if($tod -ge 0){ [void](PsClockTo $tod) }
  foreach($n in 1..3){ PsResetUnits $n; PsWrB "S$n.PdReq" $false }
  # a home step that did not happen is a FAIL: the test after it would start from another state than it says
  try { PsWrSure 'S1.leadOld' 3 } catch { $global:PsHomeFail = "home: S1.leadOld did not take 3, the next duty pump is not Pump01 ($($_.Exception.Message))"; [void]$notes.Add($global:PsHomeFail) }
  SimSleep 0.3
  PsWrF 'S1W.InQ' $inq
  PsWrF 'S1W.ForceLvl' (-1); PsWrF 'S1W.SetLvl' $lvl
  PsWarp $warp
  SimSleep 0.3
  $bad = @(1..3 | ForEach-Object { $n = $_; 1..3 | ForEach-Object { $s = PsRdI "S$($n)P$_.PState"; if($s -in 2, 3, 4, 5, 6, 7, 8, 11, 12){ "S$($n)P$($_)=$s" } } })
  "home: idle after $idle s, rested after $rest s (model), clock $(PsR1 (PsClk)) s (tod $(PsR1 (PsRdF 'G.TodS')) s), S1 level $(PsRdF 'S1W.Level') m, inflow $(PsRdF 'S1W.Qin') l/s, S1 pumps $(PsStates 1), S2 $(PsRdF 'S2W.Level') m, S3 $(PsRdF 'S3W.Level') m, pumps not ready: $($bad -join ' '), $($notes -join '; ')" }

# lowest shared speed and lowest drive speed (from 15 s after a start: the 10 s ramp excluded) of station n
function PsSpdSample([int]$n, [int]$m){
  $x = $global:PsX
  $s = PsRdF "S$n.Speed"; $x.spdN++
  if($s -lt $x.minSpd){ $x.minSpd = $s }
  foreach($p in 1, 2){
    if(($m -band (1 -shl ($p - 1))) -ne 0){
      if((PsRdF "S$($n)P$p.St.RunSec") -ge 15){
        $f = PsRdF "S$($n)W.SpdFb[$p]"
        if((PsRdB "S$($n)W.RunFb[$p]") -and $f -lt $x.minFb){ $x.minFb = $f } } } } }

# ================================================================= P1 one pump, dry weather
function PsP1 {
  $h = PsHome -lvl 0.75 -warp 10
  [void](PsBegin 'P1' 'one-pump-levels' 'dry-weather inflow (diurnal curve from 10:00), two pump cycles on Station 1; the level at each switch point read on the model truth with Warp 0.5 near it')
  PsNote $h
  $t0 = PsClk
  $global:PsX = @{ minSpd = 999.0; minFb = 999.0; spdN = 0 }
  PsTrkNew
  $r = PsLoop {
    $l = PsRdF 'S1W.Level'; $m = PsRdI 'S1.Tlm.RunMask'
    PsTrk $global:PsNow $l $m
    $n = PsBits $m
    if($n -gt 0){ PsSpdSample 1 $m }
    if(($n -eq 0 -and $l -gt 1.05 -and $l -lt 1.3) -or ($n -gt 0 -and $l -lt 0.68)){ PsWarp 0.5 } else { PsWarp 10 }
    $global:PsDone = (PsTrkCount 'stop') -ge 2
  } 5000
  $st = @(PsTrkList 'start'); $sp = @(PsTrkList 'stop')
  PsCheck "two pump cycles in $(PsR1 ((PsClk) - $t0)) s of model time (loop: $r)" ($sp.Count -ge 2)
  foreach($e in $st){ PsCheck "$(PsEvTxt $e $t0): start at 1.20 +- 0.02 m" (PsLvlIn $e 1.18 1.22) }
  foreach($e in $sp){ PsCheck "$(PsEvTxt $e $t0): stop at 0.60 +- 0.02 m" (PsLvlIn $e 0.58 0.62) }
  PsCheck "one pump: at most $($global:PsTr.maxN) running at a time" ($global:PsTr.maxN -eq 1)
  $nmin = PsRdF 'S1.NMin'
  PsCheck "shared VSD speed never below n_min $nmin %: lowest $($global:PsX.minSpd) % in $($global:PsX.spdN) samples with a pump running" ($global:PsX.spdN -gt 0 -and $global:PsX.minSpd -ge $nmin - 0.05)
  PsCheck "drive speed feedback never below n_min (from 15 s after a start; the 0 -> 100 % ramp of 10 s excluded): lowest $($global:PsX.minFb) %" ($global:PsX.minFb -lt 999 -and $global:PsX.minFb -ge $nmin - 0.1)
  PsNote "n_min $nmin % from Q_min $(PsRdF 'S1.QMin') l/s (0.7 m/s in a 0.20 m main) at the 0.60 m stop level, plus 2 %: the program gives 82.0 + 2 = 84.0 %; the task says 'about 82 %' (read there as before the margin)"
  PsSave }

# ================================================================= P2 anti-ragging
function PsP2 {
  $h = PsHome -lvl 1.10 -warp 2 -inq 14
  [void](PsBegin 'P2' 'anti-ragging' 'rag r = 1.0 sticky on Pump01 (the next duty pump), Station 1 inflow 14 l/s steady, Warp 2 throughout')
  PsNote $h
  $rt0 = PsRdD 'S1P1.RagTotal'
  PsWrB 'S1W.RagSticky[1]' $true; PsWrF 'S1W.Rag[1]' 1.0
  $global:PsX = @{ steps = (New-Object System.Collections.ArrayList); last = 1; rev = (New-Object System.Collections.ArrayList); revVisits = 0; det1 = -1.0; t0 = (PsClk) }
  $r = PsLoop {
    $x = $global:PsX
    $s = PsRdI 'S1P1_Rag.S_NO'
    if($s -ne $x.last){
      [void]$x.steps.Add("$s@$([Math]::Round($global:PsNow - $x.t0))")
      if($s -ge 2 -and $s -le 6 -and $x.det1 -lt 0){ $x.det1 = $global:PsNow }
      if($s -eq 4){ $x.revVisits++ }
      $x.last = $s }
    if($s -eq 4 -and (PsRdI 'S1P1.SeqStep') -eq 4 -and (PsRdD 'S1P1.SeqSec') -ge 1){ [void]$x.rev.Add(('{0}%/{1}' -f (PsRdF 'S1W.SpdFb[1]'), (PsRdB 'S1W.Rev[1]'))) }   # the drive follows the step one tick later
    $global:PsDone = $s -eq 7
  } 3600
  $x = $global:PsX
  $tb = PsClk; $cyc = PsRdI 'S1P1.RagCycles'; $tot = (PsRdD 'S1P1.RagTotal') - $rt0; $mb = PsRdI 'S1.Tlm.RunMask'
  $tk = PsWaitM { ((PsRdI 'S1.Tlm.RunMask') -band 6) -ne 0 } 120
  $m2 = PsRdI 'S1.Tlm.RunMask'
  $p = $(if(($m2 -band 2) -ne 0){ 2 } else { 3 })
  $rs = PsRdF "S1P$p.St.RunSec"; $ss = PsRdD 'S1P1.SeqSec'
  $dly = $ss - $rs
  [void](PsWaitM { $false } 5)
  $ps = PsRdI 'S1P1.PState'; $a2 = PsRdB 'S1P1.Alm[2]'
  PsNote "anti-ragging steps of Pump01 (step@s; 1 Normal 2 Stopping 3 Rest 4 Reverse 5 RevStop 6 Flush 7 Blocked): $($x.steps -join ' ')"
  PsCheck "blocked (step 7) reached (loop: $r) $(PsR1 ($tb - $x.det1)) s after the first detection (3 cycles within 30 min: <= 1800 s)" ($r -eq 'done' -and $x.det1 -ge 0 -and ($tb - $x.det1) -le 1800)
  PsCheck "anti-ragging cycles before the block: $tot counted (RagTotal), $cyc in the last 30 min at the block (3 and 3; the 4th detection blocks)" ($tot -eq 3 -and $cyc -eq 3)
  PsCheck "every cycle reversed: $($x.revVisits) reverse steps seen (3); speed / reverse samples $($x.rev -join ' ') (30 % reverse, ramp from 0)" ($x.revVisits -ge 3 -and @($x.rev | Where-Object { $_ -notmatch '/True$' }).Count -eq 0)
  PsCheck "fault 'blocked': PState $ps (3), pump alarm 2 $a2" ($ps -eq 3 -and $a2)
  if(($mb -band 6) -ne 0){
    PsCheck "next pump: $(PsMaskTxt $mb) already running at the block" $true
  } else {
    PsCheck "next pump P$p runs $dly s after the block (Pump01 SeqSec $ss s in Blocked - P$p RunSec $rs s; <= 30 s), found after $tk s" ($tk -ge 0 -and $dly -le 30) }
  PsWrF 'S1W.Rag[1]' 0; PsWrB 'S1W.RagSticky[1]' $false; PsWrB 'S1P1.OpReset' $true
  PsSave }

# ================================================================= P3 thermal trip, seal leak
# auto reset after the contact cleared: model s as an interval (last sample in thermal wait .. first sample out)
function PsThermClear([int]$p = 1){
  PsWarp 2
  $global:PsX = @{ c0 = (PsClk); prevT = 0.0; lo = -1.0; hi = -1.0; p = $p }
  $global:PsX.prevT = $global:PsX.c0
  PsWrB "S1W.Therm[$p]" $false
  [void](PsLoop {
    $x = $global:PsX
    $ps = PsRdI "S1P$($x.p).PState"; $wt = PsRdF "S1P$($x.p).ThWaitS"
    if($ps -ne 4){ $x.lo = $x.prevT - $x.c0; $x.hi = $global:PsNow - $x.c0; $global:PsDone = $true; return }
    $x.prevT = $global:PsNow
    if($wt -gt 0 -and $wt -lt 40){ PsWarp 1 } else { PsWarp 10 }
  } 1500)
  PsWarp 2
  [pscustomobject]@{ Lo = (PsR1 $global:PsX.lo); Hi = (PsR1 $global:PsX.hi) } }

function PsP3 {
  $h = PsHome -lvl 1.25 -warp 10 -inq 14
  [void](PsBegin 'P3' 'thermal-seal' 'Pump01: thermal trip while running, auto reset, 2nd and 3rd trip (lockout), operator reset; then seal leak (warning only), inflow 14 l/s')
  PsNote $h
  $run = PsWaitM { (PsRdB 'S1W.RunFb[1]') -and (PsRdF 'S1P1.St.RunSec') -ge 20 } 300
  PsWarp 2
  $c0 = PsClk
  PsWrB 'S1W.Therm[1]' $true
  $tk = PsRdD 'G.Ticks'; [void](PsWaitM { (PsRdD 'G.Ticks') -ge $tk + 2 } 30)     # two ticks: model and pump have seen it
  $fb = PsRdB 'S1W.RunFb[1]'; $out = PsRdB 'S1P1.Out'; $c1 = PsClk
  $w1 = PsWaitM { (PsRdI 'S1P1.PState') -eq 4 } 30
  $n1 = PsRdI 'S1P1.ThTripsWin'
  PsCheck "trip 1 while running (ran after $run s): first reads $(PsR1 ($c1 - $c0)) s after the trip: run feedback $fb, run command $out (both False = stopped at once); PState 4 after $w1 s; trips in 24 h $n1 (1)" ($run -ge 0 -and -not $fb -and -not $out -and $w1 -ge 0 -and $n1 -eq 1)
  PsNote "station after the trip: pumps $(PsMaskTxt (PsRdI 'S1.Tlm.RunMask')) running, level $(PsRdF 'S1W.Level') m"
  $a = PsThermClear 1
  PsCheck "auto reset $($a.Lo)..$($a.Hi) s after the contact cleared (15 min = 900 s, +- 5 s)" ($a.Hi -ge 895 -and $a.Lo -le 905)
  $was = PsRdB 'S1W.RunFb[1]'
  PsWrB 'S1W.Therm[1]' $true
  $w2 = PsWaitM { (PsRdI 'S1P1.PState') -eq 4 } 30; SimSleep 1      # the pump counts the trip one call after it shows the state
  $n2 = PsRdI 'S1P1.ThTripsWin'; $lk2 = PsRdB 'S1P1.ThLock'
  PsCheck "trip 2 (pump running before: $was): PState 4 after $w2 s, trips in 24 h $n2 (2), lockout $lk2 (False)" ($w2 -ge 0 -and $n2 -eq 2 -and -not $lk2)
  $a = PsThermClear 1
  PsCheck "auto reset again $($a.Lo)..$($a.Hi) s after the contact cleared (900 +- 5 s)" ($a.Hi -ge 895 -and $a.Lo -le 905)
  $was = PsRdB 'S1W.RunFb[1]'
  PsWrB 'S1W.Therm[1]' $true
  $w3 = PsWaitM { (PsRdI 'S1P1.PState') -eq 5 } 30
  $a3 = PsWaitM { PsRdB 'S1P1.Alm[3]' } 30
  $n3 = PsRdI 'S1P1.ThTripsWin'
  PsCheck "trip 3 (pump running before: $was): lockout PState 5 after $w3 s, trips in 24 h $n3 (3), alarm 'thermal lockout' after $a3 s (2 s delay)" ($w3 -ge 0 -and $n3 -eq 3 -and $a3 -ge 0)
  PsWrB 'S1W.Therm[1]' $false
  PsWarp 10
  $gone = PsWaitM { (PsRdI 'S1P1.PState') -ne 5 } 1200
  PsCheck "contact cleared: no auto reset from the lockout within 1200 s (left PState 5 after: $gone, -1 = never); PState $(PsRdI 'S1P1.PState')" ($gone -lt 0)
  PsWarp 2
  PsWrB 'S1P1.OpReset' $true
  $rs = PsWaitM { (PsRdI 'S1P1.PState') -notin 2, 4, 5 } 30
  PsCheck "operator reset: PState $(PsRdI 'S1P1.PState') after $rs s, available $(PsRdB 'S1P1.St.Avail'), ThLock $(PsRdB 'S1P1.ThLock'), trips in 24 h $(PsRdI 'S1P1.ThTripsWin') (history cleared)" ($rs -ge 0 -and (PsRdB 'S1P1.St.Avail'))
  PsWrB 'S1W.Seal[1]' $true
  $a7 = PsWaitM { PsRdB 'S1P1.Alm[7]' } 30
  [void](PsWaitM { $false } 5)
  $ps = PsRdI 'S1P1.PState'; $av = PsRdB 'S1P1.St.Avail'; $df = PsRdB 'S1P1.Drv.Fault'; $mp = PsRdI 'S1P1.St.MaxPrio'
  PsCheck "seal leak: alarm 'seal leak' after $a7 s (2 s delay), pump priority $mp (3), PState $ps (0 / 1 / 9 / 10, no fault), available $av, drive fault $df" ($a7 -ge 0 -and $mp -eq 3 -and $ps -in 0, 1, 9, 10 -and $av -and -not $df)
  PsWarp 10
  $idle = PsWaitM { (PsRdI 'S1.NRun') -eq 0 -and -not (PsRdB 'S1P1.Resting') } 2500
  PsWrSure 'S1.leadOld' 3
  PsWarp 2
  PsWrF 'S1W.SetLvl' 1.25
  $go = PsWaitM { PsRdB 'S1W.RunFb[1]' } 120
  PsCheck "with the seal leak on, Pump01 started as duty $go s after the level was set to 1.25 m (station idle after $idle s); seal alarm still $(PsRdB 'S1P1.Alm[7]')" ($go -ge 0)
  PsWrB 'S1W.Seal[1]' $false
  PsSave }

# ================================================================= S1 duty / assist
function PsS1 {
  $h = PsHome -lvl 1.0 -warp 10 -inq 38
  [void](PsBegin 'S1' 'duty-assist' 'steady inflow 38 l/s (one pump gives about 35): duty at 1.20 m, assist at 1.50 m once the duty ran 60 s at 100 %, never three pumps; 30 min after the assist')
  PsNote $h
  $t0 = PsClk
  PsTrkNew
  $global:PsX = @{ tAdd = -1.0; lead = 0; ap = 0; full = -1.0; dRun = -1.0; aRun = -1.0 }
  $r = PsLoop {
    $x = $global:PsX
    $l = PsRdF 'S1W.Level'; $m = PsRdI 'S1.Tlm.RunMask'
    PsTrk $global:PsNow $l $m
    $n = PsBits $m
    if($n -ge 2 -and $x.tAdd -lt 0){
      $x.tAdd = $global:PsNow; $x.lead = PsRdI 'S1.Lead'
      $x.ap = PsFirstBit ($m -band (-bnot (1 -shl ($x.lead - 1))))
      $x.aRun = PsRdF "S1P$($x.ap).St.RunSec"; $x.dRun = PsRdF "S1P$($x.lead).St.RunSec"; $x.full = PsRdF "S1P$($x.lead).St.FullSec" }
    if(($n -eq 0 -and $l -gt 1.05 -and $l -lt 1.3) -or ($n -eq 1 -and $l -gt 1.45 -and $l -lt 1.56)){ PsWarp 0.5 } else { PsWarp 10 }
    $global:PsDone = $x.tAdd -ge 0 -and ($global:PsNow - $x.tAdd) -ge 1800
  } 7000
  $x = $global:PsX
  foreach($e in $global:PsTr.ev){ PsNote (PsEvTxt $e $t0) }
  $st = @(PsTrkList 'start'); $ad = @(PsTrkList 'add')
  PsCheck "duty start at 1.20 +- 0.02 m: $(if($st.Count){ PsEvTxt $st[0] $t0 } else { 'none' })" ($st.Count -ge 1 -and (PsLvlIn $st[0] 1.18 1.22))
  PsCheck "assist start at 1.50 +- 0.02 m: $(if($ad.Count){ PsEvTxt $ad[0] $t0 } else { 'none' }) (loop: $r)" ($ad.Count -ge 1 -and (PsLvlIn $ad[0] 1.48 1.52))
  PsCheck "assist only after the duty P$($x.lead) ran 60 s at 100 %: its FullSec $($x.full) s at the first two-pump sample" ($x.full -ge 60)
  PsCheck "staggered: duty run $($x.dRun) s - assist P$($x.ap) run $($x.aRun) s = $(PsR1 ($x.dRun - $x.aRun)) s apart (>= 10 s; here the 60 s at 100 % rule makes it far more)" (($x.dRun - $x.aRun) -ge 10)
  PsCheck "never three pumps: at most $($global:PsTr.maxN) running over $(PsR1 ((PsClk) - $t0)) s" ($global:PsTr.maxN -le 2)
  PsSave }

# ================================================================= S2 alternation
function PsHoursSnap { [pscustomobject]@{ H = @(1..3 | ForEach-Object { PsRdF "S1P$_.RunHrs" }); Ok = @(1..3 | ForEach-Object { PsRdB "S1P$_.St.StartOk" }) } }
function PsS2 {
  $h = PsHome -lvl 0.7 -warp 20 -inq 15
  [void](PsBegin 'S2' 'alternation' 'inflow 15 l/s: 12 station starts in rotation mode; then 3 in run-hours mode (S1.AltHours); then 4 with a drive fault on Pump02')
  PsNote $h
  $t0 = PsClk
  PsTrkNew
  $global:PsX = @{ phase = 'A'; stops = 0; starts = (New-Object System.Collections.ArrayList); snap = $null; p2s = 0L }
  $r = PsLoop {
    $x = $global:PsX
    $l = PsRdF 'S1W.Level'; $m = PsRdI 'S1.Tlm.RunMask'
    $before = $global:PsTr.ev.Count
    PsTrk $global:PsNow $l $m
    if((PsBits $m) -eq 0 -and $l -gt 0.95 -and $x.phase -eq 'B'){ $x.snap = PsHoursSnap }
    if($global:PsTr.ev.Count -gt $before){
      $e = $global:PsTr.ev[$global:PsTr.ev.Count - 1]
      if($e.Kind -eq 'start'){ [void]$x.starts.Add([pscustomobject]@{ Phase = $x.phase; Pump = (PsFirstBit (PsNewBits $e)); Snap = $x.snap; L = $e.L1 }); $x.snap = $null }
      if($e.Kind -eq 'stop'){
        $x.stops++
        if($x.stops -eq 12){ $x.phase = 'B'; PsWrB 'S1.AltHours' $true }
        elseif($x.stops -eq 15){ $x.phase = 'C'; PsWrB 'S1.AltHours' $false; $x.p2s = PsRdD 'S1P2.Starts'; PsWrB 'S1W.DrvFail[2]' $true }
        elseif($x.stops -ge 19){ $global:PsDone = $true } } }
  } 40000
  $x = $global:PsX
  $A = @($x.starts | Where-Object { $_.Phase -eq 'A' }); $B = @($x.starts | Where-Object { $_.Phase -eq 'B' }); $C = @($x.starts | Where-Object { $_.Phase -eq 'C' })
  $exp = @(0..11 | ForEach-Object { ($_ % 3) + 1 })
  $got = @($A | ForEach-Object { $_.Pump })
  PsCheck "rotation: duty pumps of 12 station starts $($got -join '-') (expected $($exp -join '-'); loop: $r, $($x.stops) stops)" ($got.Count -eq 12 -and (($got -join '-') -eq ($exp -join '-')))
  $okB = $B.Count -ge 3
  foreach($st in $B){
    if($null -eq $st.Snap){ $okB = $false; PsNote "hours mode: start of P$($st.Pump) without a snapshot before it"; continue }
    $best = 0; $bh = 1.0e9
    for($i = 0; $i -lt 3; $i++){ if($st.Snap.Ok[$i] -and $st.Snap.H[$i] -lt $bh){ $best = $i + 1; $bh = $st.Snap.H[$i] } }
    if($best -ne $st.Pump){ $okB = $false }
    PsNote "hours mode: started P$($st.Pump); before it run hours $(($st.Snap.H | ForEach-Object { PsR3 $_ }) -join ' / ') h, start ready $($st.Snap.Ok -join ' / ') -> fewest hours among the ready: P$best" }
  PsCheck "run-hours mode: each of $($B.Count) starts (3) chose the ready pump with the fewest run hours" $okB
  $p2 = (PsRdD 'S1P2.Starts') - $x.p2s
  $gc = @($C | ForEach-Object { $_.Pump })
  $alt = $true; for($i = 1; $i -lt $gc.Count; $i++){ if($gc[$i] -eq $gc[$i - 1]){ $alt = $false } }
  PsCheck "drive fault on Pump02 (PState $(PsRdI 'S1P2.PState'), 2 fault): duty pumps of $($gc.Count) starts $($gc -join '-') (4, alternating 1 / 3), Pump02 starts $p2 (0)" ($gc.Count -ge 4 -and $p2 -eq 0 -and @($gc | Where-Object { $_ -eq 2 }).Count -eq 0 -and $alt)
  PsWrB 'S1W.DrvFail[2]' $false; PsWrB 'S1P2.OpReset' $true
  PsSave }

# ================================================================= S3 start limit
function PsS3 {
  $h = PsHome -lvl 0.7 -warp 10 -inq 15
  [void](PsBegin 'S3' 'start-limit' 'MaxStarts 1 per rolling hour on all three pumps (old starts aged out first), inflow 15 l/s: three station starts, the 4th withheld until the level reaches the high alarm 2.10 m')
  PsNote $h
  PsWrF 'S1W.ForceLvl' 0.5
  foreach($p in 1..3){ PsWrI "S1P$p.MaxStarts" 1 }
  PsWarp 60
  $age = PsWaitM { ((PsRdI 'S1P1.StartsHour') + (PsRdI 'S1P2.StartsHour') + (PsRdI 'S1P3.StartsHour')) -eq 0 } 4000
  PsWarp 10
  PsWrF 'S1W.ForceLvl' (-1); PsWrF 'S1W.SetLvl' 0.7
  $t0 = PsClk
  PsTrkNew
  $global:PsX = @{ maxIdle = 0.0; lim = '' }
  $r = PsLoop {
    $x = $global:PsX
    $l = PsRdF 'S1W.Level'; $m = PsRdI 'S1.Tlm.RunMask'
    PsTrk $global:PsNow $l $m
    $n = PsBits $m; $k = PsTrkCount 'start'
    if($n -eq 0 -and $k -ge 3){
      if($l -gt $x.maxIdle){ $x.maxIdle = $l }
      if($l -gt 1.3 -and $x.lim -eq ''){ $x.lim = (1..3 | ForEach-Object { 'P{0} {1} starts/h, at limit {2}' -f $_, (PsRdI "S1P$_.StartsHour"), (PsRdB "S1P$_.St.AtLimit") }) -join '; ' } }
    if($n -eq 0 -and $k -ge 3 -and $l -gt 1.95){ PsWarp 0.5 } else { PsWarp 10 }
    $global:PsDone = $k -ge 4
  } 6000
  $x = $global:PsX
  $st = @(PsTrkList 'start')
  foreach($e in $global:PsTr.ev){ PsNote (PsEvTxt $e $t0) }
  PsCheck "old starts aged out first ($age s at Warp 60, -1 = not)" ($age -ge 0)
  $f3 = @($st | Select-Object -First 3)
  $pumps = @($f3 | ForEach-Object { PsFirstBit (PsNewBits $_) })
  PsCheck "three station starts by three pumps $($pumps -join '-') at about 1.20 m: $(@($f3 | ForEach-Object { '{0:0.00}' -f $_.L1 }) -join ' / ') m" ($f3.Count -eq 3 -and @($pumps | Sort-Object -Unique).Count -eq 3 -and @($f3 | Where-Object { $_.L1 -gt 1.30 }).Count -eq 0)
  PsCheck "then all three at their limit: $($x.lim); the level rose to $($x.maxIdle) m with no pump (withheld past 1.20 m)" ($x.lim -notmatch 'False' -and $x.lim -ne '' -and $x.maxIdle -ge 1.5)
  if($st.Count -ge 4){
    $e = $st[3]
    PsCheck "4th start (loop: $r): $(PsEvTxt $e $t0): withheld until 2.10 m (first read with the pump >= 2.095: read grain at Warp 0.5 about 5 mm)" ($e.L1 -ge 2.095 -and $e.L0 -ge 2.0)
    PsCheck "4th start $(PsR1 ($e.T1 - $st[0].T0)) s after the 1st (< 3600: the limit, not the hour running out, held it)" (($e.T1 - $st[0].T0) -lt 3600)
  } else { PsCheck "4th start: none seen (loop: $r)" $false }
  foreach($p in 1..3){ PsWrI "S1P$p.MaxStarts" 10 }
  PsSave }

# ================================================================= S4 transmitter faults (long)
function PsRangeNew { @{ min = 99.0; max = -1.0; starts = 0; pm = 0; bk = 0; nb = 0; n = 0 } }
function PsRangeAdd($rg, [double]$l, [int]$m){
  $rg.n++
  if($l -lt $rg.min){ $rg.min = $l }
  if($l -gt $rg.max){ $rg.max = $l }
  if((PsBits $m) -gt 0){
    if($rg.pm -eq 0){ $rg.starts++ }
    if(PsRdB 'S1.Backup'){ $rg.bk++ } else { $rg.nb++ } }
  $rg.pm = $m }
function PsS4Start {
  $h = PsHome -lvl 0.9 -warp 10
  [void](PsBegin 'S4' 'transmitter-faults' 'a) transmitter signal 3.0 mA: fault, float backup for 2 h; b) transmitter frozen at 1.0 m: fault by the high float, float backup for 2 h (diurnal inflow)')
  PsNote $h
  PsWarp 0.5
  $c0 = PsClk
  PsWrI 'S1W.LtMode' 2
  $c1 = PsClk
  $global:PsX = @{ last = $c1; f = -1.0 }
  [void](PsLoop { $x = $global:PsX; if((PsRdI 'S1.LtCode') -ne 0){ $x.f = $global:PsNow; $global:PsDone = $true } else { $x.last = $global:PsNow } } 60)
  $x = $global:PsX
  $lo = PsR1 ($x.last - $c1); $hi = PsR1 ($x.f - $c0)
  PsCheck "a) 3.0 mA: transmitter fault LtCode $(PsRdI 'S1.LtCode') (1 signal) $lo..$hi s after the signal went bad (task 10 s)" ($x.f -ge 0 -and $lo -le 10.0)
  PsNote "a) the program: alarm delay 10 s counted from LT.Bad, which the library sets after its own 0.5 s CPU-time debounce (0.25 model s at Warp 0.5): design value about 10.3 s"
  $global:PsJob = @{ id = 'S4'; t0 = (PsClk); done = $false; status = ''; phase = 'a'; tP = (PsClk); tB0 = 0.0;
                     a = (PsRangeNew); b = (PsRangeNew); bFault = $null;
                     body = {
    $j = $global:PsJob
    $l = PsRdF 'S1W.Level'; $m = PsRdI 'S1.Tlm.RunMask'
    if($l -lt 0.42 -or $l -gt 2.15){ PsWarp 1 } else { PsWarp 10 }
    if($j.phase -eq 'a'){
      PsRangeAdd $j.a $l $m
      if($global:PsNow - $j.tP -ge 7200){ PsWrI 'S1W.LtMode' 0; PsWrB 'S1.OpReset' $true; $j.phase = 'b0' }
    } elseif($j.phase -eq 'b0'){
      if((PsRdI 'S1_Flt.S_NO') -eq 1 -and (PsBits $m) -eq 0 -and (PsRdI 'S1.LtCode') -eq 0){
        PsWrF 'S1W.LtFreezeAt' 1.0; PsWrI 'S1W.LtMode' 1; PsWrB 'S1.OpReset' $true; $j.tB0 = $global:PsNow; $j.phase = 'b1' }
    } elseif($j.phase -eq 'b1'){
      $code = PsRdI 'S1.LtCode'
      if($code -ne 0){
        $j.bFault = [pscustomobject]@{ Code = $code; L = $l; Hf = (PsRdB 'S1W.HighFloat'); T = (PsR1 ($global:PsNow - $j.tB0)); Bk = (PsRdB 'S1.Backup') }
        $j.tP = $global:PsNow; $j.phase = 'b' }
      if($global:PsNow - $j.tB0 -gt 3600){ $j.phase = 'b'; $j.tP = $global:PsNow }
    } else {
      PsRangeAdd $j.b $l $m
      if($global:PsNow - $j.tP -ge 7200){ $global:PsDone = $true } }
    $j.status = "phase $($j.phase), level $l m, pumps $(PsMaskTxt $m), LtCode $(PsRdI 'S1.LtCode'), float step $(PsRdI 'S1_Flt.S_NO')" } }
  'started: call PsPoll until done, then PsS4Check' }
function PsS4Check {
  $j = $global:PsJob; $a = $j.a; $b = $j.b; $bf = $j.bFault
  $dry = (1..3 | ForEach-Object { 'P{0} DryCnt {1} PState {2}' -f $_, (PsRdI "S1P$_.DryCnt"), (PsRdI "S1P$_.PState") }) -join '; '
  PsCheck "a) 2 h on the float backup: true level $($a.min) .. $($a.max) m in $($a.n) samples (task 0.30 .. 2.40; the low float switches only below 0.30, so down to 0.295 = one model step is taken as 0.30), $($a.starts) pump starts" ($j.done -and $a.min -ge 0.295 -and $a.max -le 2.40 -and $a.starts -ge 1)
  PsNote "a) samples with a pump running: $($a.bk) under float backup, $($a.nb) without (normal control is off while the transmitter is bad)"
  if($null -ne $bf){
    PsCheck "b) frozen at 1.0 m: fault LtCode $($bf.Code) (3 = contradiction: high float with the transmitter below 2.0 m) $($bf.T) s after the freeze at true level $($bf.L) m, high float $($bf.Hf), float backup $($bf.Bk)" ($bf.Code -eq 3 -and $bf.Hf -and $bf.L -le 2.40)
  } else { PsCheck 'b) frozen at 1.0 m: no transmitter fault within 1 h' $false }
  PsCheck "b) 2 h after the fault: true level $($b.min) .. $($b.max) m in $($b.n) samples (0.30 .. 2.40 as in a), $($b.starts) pump starts" ($j.done -and $b.min -ge 0.295 -and $b.max -le 2.40 -and $b.starts -ge 1)
  PsNote "b) samples with a pump running: $($b.bk) under float backup, $($b.nb) without"
  PsNote "dry-run counters after the test (a float backup that ends at the low float may be counted as a dry run): $dry"
  PsWrI 'S1W.LtMode' 0; PsWrB 'S1.OpReset' $true
  PsSave }

# ================================================================= S5 storm, overflow log (long)
function PsS5Start {
  $h = PsHome -lvl 0.9 -warp 10
  [void](PsBegin 'S5' 'storm-overflow' 'storm on Station 1 (+45 l/s: 20 min up, 60 min hold, 60 min down) on the diurnal inflow from 10:00; overflow log against the model truth')
  PsNote $h
  PsWrB 'S1W.ResetTotals' $true
  $oc0 = PsRdD 'S1.OvfCount'
  SimSleep 0.3
  PsWrB 'S1W.StormGo' $true
  $global:PsJob = @{ id = 'S5'; t0 = (PsClk); done = $false; status = ''; oc0 = $oc0; prevT = (PsClk); prevQ = 0.0; ovfOn = $null; ovfOff = $null;
                     stormT = -1.0; stormL = 0.0; stormN = 0; stormBad = 0; a11 = $false; a1 = $false; all3 = -1.0; maxL = 0.0;
                     body = {
    $j = $global:PsJob
    $l = PsRdF 'S1W.Level'; $q = PsRdF 'S1W.Qovf'; $m = PsRdI 'S1.Tlm.RunMask'; $st = PsRdB 'S1.Storm'
    if($l -gt $j.maxL){ $j.maxL = $l }
    if($m -eq 7 -and $j.all3 -lt 0){ $j.all3 = $global:PsNow }
    if($q -gt 0 -and $j.prevQ -le 0 -and $null -eq $j.ovfOn){ $j.ovfOn = @($j.prevT, $global:PsNow) }
    if($q -le 0 -and $j.prevQ -gt 0 -and $null -ne $j.ovfOn){ $j.ovfOff = @($j.prevT, $global:PsNow) }
    if($st){
      $j.stormN++
      if($j.stormT -lt 0){ $j.stormT = $global:PsNow; $j.stormL = $l }
      if($m -ne 7 -or (PsRdF 'S1.Speed') -lt 99.9){ $j.stormBad++ }
      if(-not $j.a11){ $j.a11 = PsRdB 'S1.Alm[11]' } }
    if($q -gt 0 -and -not $j.a1){ $j.a1 = PsRdB 'S1.Alm[1]' }
    $j.prevQ = $q; $j.prevT = $global:PsNow
    $oc = PsRdD 'S1.OvfCount'
    if(($null -eq $j.ovfOn -and $l -gt 2.62) -or ($null -ne $j.ovfOn -and $q -gt 0 -and $l -lt 2.72)){ PsWarp 1 } else { PsWarp 10 }
    $global:PsDone = ($oc -gt $j.oc0 -and -not $st -and $l -lt 1.2) -or ($global:PsNow - $j.t0 -gt 16000)
    $j.status = "level $l m, Qovf $q l/s, storm mode $st, pumps $(PsMaskTxt $m), overflow events $($oc - $j.oc0)" } }
  'started: call PsPoll until done, then PsS5Check' }
function PsS5Check {
  $j = $global:PsJob
  $k = [Math]::Min(8, (PsRdD 'S1.OvfCount') - $j.oc0)
  PsCheck "storm mode at true level $($j.stormL) m, $(PsR1 ($j.stormT - $j.all3)) s after all three pumps first ran (5 min rising with all running above 1.80 m)" ($j.stormT -ge 0)
  PsCheck "storm mode: all three pumps at 100 % in $($j.stormN - $j.stormBad) of $($j.stormN) samples; storm alarm $($j.a11)" ($j.stormN -gt 0 -and $j.stormBad -eq 0 -and $j.a11)
  PsNote "highest true level $($j.maxL) m; overflow alarm seen $($j.a1)"
  PsCheck "overflow logged: $k event(s)" ($k -ge 1)
  if($k -ge 1 -and $null -ne $j.ovfOn -and $null -ne $j.ovfOff){
    $s = PsRdL "S1.Ovf[$k].StartS"; $e = PsRdL 'S1.Ovf[1].EndS'
    $v = 0.0; $nl = $false
    for($i = 1; $i -le $k; $i++){ $v += PsRdF "S1.Ovf[$i].Vol"; if(PsRdB "S1.Ovf[$i].NoLevel"){ $nl = $true } }
    $tv = PsRdL 'S1W.VolOvf'
    $ds = [Math]::Max([Math]::Abs($s - $j.ovfOn[0]), [Math]::Abs($s - $j.ovfOn[1]))
    $de = [Math]::Max([Math]::Abs($e - $j.ovfOff[0]), [Math]::Abs($e - $j.ovfOff[1]))
    PsCheck "start logged $(PsR1 ($s - $j.t0)) s, model (water over the crest) $(PsR1 ($j.ovfOn[0] - $j.t0))..$(PsR1 ($j.ovfOn[1] - $j.t0)) s: off by at most $(PsR1 $ds) s (<= 60)" ($ds -le 60)
    PsCheck "end logged $(PsR1 ($e - $j.t0)) s, model $(PsR1 ($j.ovfOff[0] - $j.t0))..$(PsR1 ($j.ovfOff[1] - $j.t0)) s: off by at most $(PsR1 $de) s (<= 60; the sensor sits 2 mm above the crest)" ($de -le 60)
    $pct = $(if($tv -gt 0){ PsR1 (100.0 * ($v - $tv) / $tv) } else { 999 })
    PsCheck "volume logged $(PsR3 $v) m3 against the model $(PsR3 $tv) m3: $pct % (within 20 %); duration $(PsR1 ($e - $s)) s; flagged 'no level' $nl (False)" ($tv -gt 0 -and [Math]::Abs($pct) -le 20 -and -not $nl)
  } else { PsCheck "overflow times: model start / end not both seen" $false }
  PsSave }

# ================================================================= S6 inflow estimate, daily totals (long)
function PsDayVals { [pscustomobject]@{ T = (PsClk); Day = (PsRdD 'G.Day'); Vol = (PsRdF 'S1.VolToday'); VolY = (PsRdF 'S1.VolYday'); Kwh = (PsRdF 'S1.KwhToday'); KwhY = (PsRdF 'S1.KwhYday');
  In = (PsRdF 'S1.InToday'); InY = (PsRdF 'S1.InYday'); St = (PsRdI 'S1.StartsToday'); StY = (PsRdI 'S1.StartsYday'); RunH = (PsRdF 'S1.RunHToday'); KwhM3Y = (PsRdF 'S1.KwhM3Yday') } }
function PsS6Start {
  $h = PsHome -lvl 0.9 -warp 10 -tod 79200
  [void](PsBegin 'S6' 'inflow-estimate-day-totals' '4 h of dry weather from 22:00 (diurnal inflow), Warp 10 (1 s model step: the 5 s samples of the regression stay 5 s apart); inflow estimate against the model, daily totals at midnight')
  PsNote $h
  PsWrB 'S1W.ResetTotals' $true
  $global:PsJob = @{ id = 'S6'; mv = 0; t0 = (PsClk); done = $false; status = ''; pm = -1; lastChg = (PsClk); all = 0; allIn = 0; st = 0; stIn = 0; stMax = 0.0; stMaxTxt = '';
                     bad = (New-Object System.Collections.ArrayList); pre = $null; post = $null; v0 = (PsRdF 'S1.VolToday');
                     body = {
    $j = $global:PsJob
    $tod = PsRdF 'G.TodS'
    $m = PsRdI 'S1.Tlm.RunMask'
    if($m -ne $j.pm){ $j.lastChg = $global:PsNow; $j.pm = $m }
    if(PsRdB 'S1.InflowOk'){
      $est = PsRdF 'S1.Inflow'; $tru = (PsRdF 'S1W.Qin') + (PsRdF 'S1W.Qstorm') + (PsRdF 'S1W.Qup')
      # CHANGED 2027-01-01 after a failed run: the pumps and the speed time are read again behind the estimate. A pump that starts or stops between the reads
      # (3 to 4 s of model time) makes a transient, and the sample counted as steady: not judged as steady, counted. The limit is as before
      $moved = ((PsRdI 'S1.Tlm.RunMask') -ne $m) -or ((PsRdD 'S1.SpdSec') -lt 125)
      $err = [Math]::Abs($est - $tru); $in = $err -le [Math]::Max(0.1 * $tru, 0.5)
      $j.all++; if($in){ $j.allIn++ }
      if(($global:PsNow - $j.lastChg) -ge 125 -and (PsRdD 'S1.SpdSec') -ge 125 -and $moved){ $j.mv++ }
      elseif(($global:PsNow - $j.lastChg) -ge 125 -and (PsRdD 'S1.SpdSec') -ge 125){
        $j.st++
        if($in){ $j.stIn++ } elseif($j.bad.Count -lt 6){ [void]$j.bad.Add(('{0:0.0} vs {1:0.0} l/s at tod {2:0} s, pumps {3}' -f $est, $tru, $tod, (PsMaskTxt $m))) }
        if($err -gt $j.stMax){ $j.stMax = $err; $j.stMaxTxt = ('{0:0.00} vs {1:0.00} l/s' -f $est, $tru) } } }
    if($tod -gt 86100){ PsWarp 1; $d0 = PsRdD 'G.Day'; $v = PsDayVals; if((PsRdD 'G.Day') -eq $d0 -and (PsRdF 'G.TodS') -gt 86100){ $j.pre = $v } }   # a read that straddles midnight is not 'before'
    else {
      PsWarp 10
      if($null -ne $j.pre -and $null -eq $j.post){ $j.post = PsDayVals; $j.tru = PsRdL 'S1W.VolPumped' } }
    $global:PsDone = ($global:PsNow - $j.t0) -ge 14400
    $j.status = "tod $([Math]::Round($tod / 3600.0, 2)) h, steady samples $($j.stIn) of $($j.st) in tolerance, all $($j.allIn) of $($j.all)" } }
  'started: call PsPoll until done, then PsS6Check' }
function PsS6Check {
  $j = $global:PsJob
  PsCheck "inflow estimate in steady samples (no pump start / stop and no speed phase change in the 120 s window + 5 s): $($j.stIn) of $($j.st) within 10 % or 0.5 l/s of the model; largest error $(PsR3 $j.stMax) l/s ($($j.stMaxTxt)); not judged because a pump or the speed changed between the reads: $($j.mv) (at most 6)" ($j.done -and $j.st -ge 30 -and $j.stIn -eq $j.st -and $j.mv -le 6)
  PsNote "all samples with InflowOk (also inside the 120 s after a pump start / stop, where the regression window spans the change): $($j.allIn) of $($j.all) within tolerance"
  foreach($b in $j.bad){ PsNote "out of tolerance (steady): $b" }
  $pre = $j.pre; $post = $j.post
  if($null -ne $pre -and $null -ne $post){
    $dt = $post.T - $pre.T
    $bnd = 0.045 * $dt + 0.01
    PsNote "last read before midnight $(PsR1 (86400 - ($pre.T % 86400))) s before it, first after $(PsR1 ($post.T % 86400)) s after it ($(PsR1 $dt) s apart, at most $(PsR3 $bnd) m3 pumped between)"
    PsCheck "day rolled: day $($pre.Day) -> $($post.Day)" ($post.Day -eq $pre.Day + 1)
    PsCheck "m3: today $($pre.Vol) before midnight -> yesterday $($post.VolY) (difference $(PsR3 ($post.VolY - $pre.Vol)) within 0 .. $(PsR3 $bnd)), today restarted at $($post.Vol)" (($post.VolY - $pre.Vol) -ge -0.001 -and ($post.VolY - $pre.Vol) -le $bnd -and $post.Vol -le $bnd)
    PsCheck "kWh: today $($pre.Kwh) -> yesterday $($post.KwhY), today restarted at $($post.Kwh); kWh/m3 yesterday $($post.KwhM3Y)" (($post.KwhY - $pre.Kwh) -ge -0.001 -and ($post.KwhY - $pre.Kwh) -le (0.03 * $dt + 0.01) -and $post.Kwh -le (0.03 * $dt + 0.01))
    PsCheck "inflow m3: today $($pre.In) -> yesterday $($post.InY); starts: today $($pre.St) -> yesterday $($post.StY) (+0..1), today $($post.St); run hours today $($post.RunH)" (($post.InY - $pre.In) -ge -0.001 -and ($post.InY - $pre.In) -le $bnd -and ($post.StY - $pre.St) -in 0, 1 -and $post.St -le 1)
    PsNote "pumped 22:00 .. 24:00 by the meter $(PsR3 ($post.VolY - $j.v0)) m3, model truth since 22:00 $(PsR3 $j.tru) m3 (read just after midnight)"
  } else { PsCheck 'midnight: no reads around it' $false }
  PsSave }

# ================================================================= S7 capacity warning (long)
function PsS7Start {
  $h = PsHome -lvl 0.7 -warp 10 -inq 12
  [void](PsBegin 'S7' 'capacity-warning' 'Pump02 capacity statistics cleared (CapN 0, a new baseline), inflow 12 l/s: 10 single-pump measurements make the baseline; then rag r = 0.4 on Pump02 (not sticky)')
  PsNote $h
  PsWrSure 'S1P2.CapBase' 0 $false; PsWrSure 'S1P2.CapN' 0; PsWrF 'S1P2.CapMean' 0; PsWrF 'S1P2.CapPct' 100
  foreach($i in 1..10){ PsWrF "S1P2.CapHist[$i]" 0 }
  $global:PsJob = @{ id = 'S7'; t0 = (PsClk); done = $false; status = ''; phase = 'base'; cn = 0; caps = (New-Object System.Collections.ArrayList);
                     r0 = (PsRdD 'S1P2.RagTotal'); base = 0.0; s0 = 0L; n0 = 0; warn = $null; ragSeen = 0; tR = 0.0;
                     body = {
    $j = $global:PsJob
    $cn = PsRdI 'S1P2.CapN'; $m = PsRdI 'S1.Tlm.RunMask'
    if($cn -ne $j.cn){ [void]$j.caps.Add(('{0}{1}:{2:0.0}' -f $(if($j.phase -eq 'rag'){ 'r' } else { 'b' }), $cn, (PsRdF 'S1P2.CapLast'))); $j.cn = $cn }
    if($j.phase -eq 'base'){
      if($cn -ge 10 -and ($m -band 2) -eq 0){
        $j.base = PsRdF 'S1P2.CapBase'; $j.s0 = PsRdD 'S1P2.Starts'; $j.n0 = $cn; $j.tR = $global:PsNow
        PsWrF 'S1W.Rag[2]' 0.4; $j.phase = 'rag' }
    } else {
      $ns = (PsRdD 'S1P2.Starts') - $j.s0
      $a6 = PsRdB 'S1P2.Alm[6]'; $a5 = PsRdB 'S1P2.Alm[5]'
      if(($a6 -or $a5) -and $null -eq $j.warn){ $j.warn = [pscustomobject]@{ Starts = $ns; Meas = $cn - $j.n0; Pct = (PsRdF 'S1P2.CapPct'); A5 = $a5; A6 = $a6 } }
      if($null -ne $j.warn -or $ns -gt 12){ $global:PsDone = $true } }
    if((PsRdI 'S1P2_Rag.S_NO') -ne 1){ $j.ragSeen++ }
    $j.status = "phase $($j.phase), Pump02 measurements $cn, CapPct $(PsRdF 'S1P2.CapPct') %, pumps $(PsMaskTxt $m)" } }
  'started: call PsPoll until done, then PsS7Check' }
function PsS7Check {
  $j = $global:PsJob
  PsNote "Pump02 measurements (b = before the rag, r = with it; number: l/s): $($j.caps -join ' ')"
  PsCheck "baseline from the first 10 measurements: CapBase $($j.base) l/s (nominal 34.74 l/s: one pump alone at 100 %)" ($j.base -gt 0)
  if($null -ne $j.warn){
    $w = $j.warn
    PsCheck "capacity warning at Pump02 start $($w.Starts) after the rag (within 10), after $($w.Meas) measurements with the rag, CapPct $($w.Pct) % (warning 15 % below: $($w.A6), alarm 25 % below: $($w.A5))" ($w.Starts -le 10 -and $w.Starts -ge 1)
  } else { PsCheck "capacity warning: none within 12 Pump02 starts after the rag" $false }
  $rt = (PsRdD 'S1P2.RagTotal') - $j.r0
  PsCheck "no anti-ragging: cycles $rt (0), samples outside Normal $($j.ragSeen) (0)" ($rt -eq 0 -and $j.ragSeen -eq 0)
  PsWrF 'S1W.Rag[2]' 0
  PsSave }

# ================================================================= S8 mains failure, generator
function PsS8 {
  $h = PsHome -lvl 1.25 -warp 10 -inq 20
  [void](PsBegin 'S8' 'mains-failure' 'pump running, level set to 1.0 m and inflow 36 l/s, mains failure; mains back after 20 min (Warp 1)')
  PsNote $h
  $run = PsWaitM { (PsRdI 'S1.NRun') -ge 1 } 300 30
  PsWarp 1
  PsWrF 'S1W.SetLvl' 1.0; PsWrF 'S1W.InQ' 36
  [void](PsWaitM { $false } 3)
  $n0 = PsRdI 'S1.NRun'
  $c0 = PsClk
  PsWrB 'S1W.MainsOff' $true
  $stop = PsWaitM { (PsRdI 'S1.NRun') -eq 0 } 20
  $global:PsX = @{ c0 = $c0; phase = 'off'; maxOff = 0; maxAl = 0; gen = -1.0; first = -1.0; firstP = 0; c2 = 0.0; zero = -1.0; pm = 0; rst = (New-Object System.Collections.ArrayList); lvlBack = 0.0; want = 0 }
  $r = PsLoop {
    $x = $global:PsX
    $m = PsRdI 'S1.Tlm.RunMask'; $n = PsBits $m
    if($x.phase -eq 'off'){
      if($n -gt $x.maxOff){ $x.maxOff = $n }
      if($x.gen -lt 0 -and (PsRdB 'S1W.GenReady')){ $x.gen = $global:PsNow - $x.c0 }
      $na = PsRdI 'S1.NAllowed'; if($na -gt $x.maxAl){ $x.maxAl = $na }
      if($n -gt 0 -and $x.first -lt 0){ $p = PsFirstBit $m; $rs = PsRdF "S1P$p.St.RunSec"; $x.first = (PsClk) - $rs - $x.c0; $x.firstP = $p }
      if($global:PsNow - $x.c0 -ge 1200){
        $x.lvlBack = PsRdF 'S1W.Level'; $x.want = PsRdI 'S1.NWant'
        $x.c2 = PsClk; PsWrB 'S1W.MainsOff' $false; $x.phase = 'back'; $x.pm = $m }
    } else {
      if($n -eq 0 -and $x.zero -lt 0){ $x.zero = $global:PsNow - $x.c2 }
      if($x.zero -ge 0){
        $nb = $m -band (-bnot $x.pm) -band 7
        foreach($p in 1..3){ if(($nb -band (1 -shl ($p - 1))) -ne 0){ $rs = PsRdF "S1P$p.St.RunSec"; [void]$x.rst.Add([pscustomobject]@{ P = $p; T = (PsR1 ((PsClk) - $rs - $x.c2)) }) } } }
      $x.pm = $m
      if($x.rst.Count -ge 2 -or ($global:PsNow - $x.c2) -ge 400){ $global:PsDone = $true } }
  } 2000
  $x = $global:PsX
  PsCheck "pumps stop at the mains failure: $n0 running before, none $stop s after it" ($n0 -ge 1 -and $stop -ge 0 -and $stop -le 2)
  PsNote "generator ready $(PsR1 $x.gen) s after the loss (model: 60 s)"
  PsCheck "first pump (P$($x.firstP)) on the generator $(PsR1 $x.first) s after the loss (>= 120 = generator ready at 60 s + 60 s stable supply, <= 135)" ($x.first -ge 120 -and $x.first -le 135)
  PsCheck "at most one pump on the generator: most running $($x.maxOff), most allowed $($x.maxAl) (gen_max_pumps 1)" ($x.maxOff -le 1 -and $x.maxAl -le 1)
  PsNote "at the mains return: level $($x.lvlBack) m, pumps wanted $($x.want)"
  PsCheck "mains back: the transfer stops the pumps ($(PsR1 $x.zero) s after the return)" ($x.zero -ge 0)
  $rt = @($x.rst)
  $txt = ($rt | ForEach-Object { "P$($_.P) at $($_.T) s" }) -join ', '
  $okR = $rt.Count -ge 2 -and $rt[0].T -ge 60 -and ($rt[1].T - $rt[0].T) -ge 30
  PsCheck "staggered restart after the return (loop: $r): $txt (first >= 60 s: 60 s stable mains counted from the return, the 2 s switch-over inside it; next >= 30 s later)" $okR
  PsWrF 'S1W.InQ' (-1)
  PsSave }

# ================================================================= S9 pump-down at 03:00
function PsS9 {
  $h = PsHome -lvl 0.9 -warp 2 -tod 10680
  [void](PsBegin 'S9' 'pump-down' 'clock 02:58, level 0.9 m, diurnal inflow (about 3 l/s): the daily pump-down at 03:00')
  PsNote $h
  $pc0 = PsRdD 'S1.PdCount'
  $dry0 = (PsRdI 'S1P1.DryCnt') + (PsRdI 'S1P2.DryCnt') + (PsRdI 'S1P3.DryCnt')
  $global:PsX = @{ steps = (New-Object System.Collections.ArrayList); last = 1; tGo = -1.0; t3 = -1.0; t4 = -1.0; t4a = -1.0; prev = 0.0; minL = 9.0; spdMin = 999.0; pd = 0 }
  $r = PsLoop {
    $x = $global:PsX
    $s = PsRdI 'S1_Pd.S_NO'; $l = PsRdF 'S1W.Level'
    if($s -ne $x.last){
      [void]$x.steps.Add("$s@$(PsR1 (PsRdF 'G.TodS'))")
      if($s -eq 2 -and $x.tGo -lt 0){ $x.tGo = PsRdF 'G.TodS' }
      if($s -eq 3){ $x.t3 = $global:PsNow }
      if($s -eq 4){ $x.t4 = $global:PsNow; $x.t4a = $x.prev }
      if($s -eq 1 -and $x.t4 -ge 0){ $global:PsDone = $true }
      $x.last = $s }
    if($s -eq 3){
      if($l -lt $x.minL){ $x.minL = $l }
      $p = PsRdI 'S1.PdPump'; $x.pd = $p
      if($p -ge 1){ $f = PsRdF "S1W.SpdFb[$p]"; if((PsRdF "S1P$p.St.RunSec") -ge 12 -and $f -lt $x.spdMin){ $x.spdMin = $f } } }
    $x.prev = $global:PsNow
    if($s -eq 3 -and $l -lt 0.45){ PsWarp 0.5 } else { PsWarp 2 }
  } 1500
  $x = $global:PsX
  $end = PsRdI 'S1.PdEnd'; $pl = PsRdF 'S1.PdLevel'
  $dry = (PsRdI 'S1P1.DryCnt') + (PsRdI 'S1P2.DryCnt') + (PsRdI 'S1P3.DryCnt')
  PsNote "pump-down steps (step@time of day s; 1 Idle 2 Start 3 Down 4 Stop): $($x.steps -join ' ')"
  PsCheck "pump-down started at 03:00: step Start at $(PsR1 $x.tGo) s of the day (10800 .. 10830; loop: $r)" ($x.tGo -ge 10800 -and $x.tGo -le 10830)
  PsCheck "ended by the snore level or low current: PdEnd $end (1 snore, 2 current; 3 time, 4 abort, 5 start failed), level at its end $pl m (0.35 +- 0.03 when by level)" (($end -eq 1 -and $pl -ge 0.32 -and $pl -le 0.38) -or $end -eq 2)
  PsCheck "within 180 s: step Down lasted $(PsR1 ($x.t4a - $x.t3))..$(PsR1 ($x.t4 - $x.t3)) s" ($x.t3 -ge 0 -and $x.t4 -ge 0 -and ($x.t4a - $x.t3) -le 180)
  PsCheck "lowest true level $($x.minL) m (not below 0.32), pump P$($x.pd) at $($x.spdMin) % (100 %) from 12 s after its start" ($x.minL -ge 0.32 -and $x.spdMin -ge 99)
  PsCheck "pump-downs counted $((PsRdD 'S1.PdCount') - $pc0) (1), dry-run counts $($dry - $dry0) (0)" (((PsRdD 'S1.PdCount') - $pc0) -eq 1 -and $dry -eq $dry0)
  PsSave }

# ================================================================= S10 seven days (long)
function PsS10Start {
  $h = PsHome -lvl 0.9 -warp 60
  [void](PsBegin 'S10' 'week-flush-energy' '7 days of diurnal dry weather at Warp 60 (6 s model step): VSD flush after every 6 h of running below 90 %, specific energy')
  PsNote $h
  PsWrB 'S1.TotReset' $true
  $global:PsJob = @{ id = 'S10'; t0 = (PsClk); done = $false; status = ''; f0 = (PsRdD 'S1.Flushes'); pd0 = (PsRdD 'S1.PdCount'); acc0 = (PsRdF 'S1.FlushAccH'); prevAcc = (PsRdF 'S1.FlushAccH');
                     hTot = 0.0; maxAcc = 0.0; seen4 = 0; last4 = $false;
                     body = {
    $j = $global:PsJob
    $acc = PsRdF 'S1.FlushAccH'
    if($acc -ge $j.prevAcc){ $j.hTot += $acc - $j.prevAcc } else { $j.hTot += $acc }
    $j.prevAcc = $acc
    if($acc -gt $j.maxAcc){ $j.maxAcc = $acc }
    $s4 = (PsRdI 'S1_Spd.S_NO') -eq 4
    if($s4 -and -not $j.last4){ $j.seen4++ }
    $j.last4 = $s4
    $global:PsDone = ($global:PsNow - $j.t0) -ge 604800
    $j.status = "day $([Math]::Round(($global:PsNow - $j.t0) / 86400.0, 2)), flushes $((PsRdD 'S1.Flushes') - $j.f0), low-speed h $(PsR1 $j.hTot), FlushAccH $acc, kWh/m3 $(PsRdF 'S1.KwhM3Tot')" } }
  'started: call PsPoll until done (about 9 min of wall time), then PsS10Check' }
function PsS10Check {
  $j = $global:PsJob
  $fl = (PsRdD 'S1.Flushes') - $j.f0
  $tot = $j.acc0 + $j.hTot
  $exp = [Math]::Floor($tot / 6.0)
  PsCheck "flushes $fl for $(PsR1 $tot) h of VSD running below 90 % (sampled, incl. $(PsR1 $j.acc0) h at the start): one per 6 h = $exp (+- 1); flush steps seen $($j.seen4)" ($j.done -and [Math]::Abs($fl - $exp) -le 1 -and $fl -ge 1)
  PsCheck "a flush on the next run after 6 h: largest FlushAccH $($j.maxAcc) h (<= 6.5: the next start comes within the half hour)" ($j.maxAcc -le 6.5)
  $k = PsRdF 'S1.KwhM3Tot'
  PsCheck "specific energy $k kWh/m3 (0.08 .. 0.14) from $(PsRdF 'S1.KwhTot') kWh / $(PsRdF 'S1.VolTot') m3" ($k -ge 0.08 -and $k -le 0.14)
  PsNote "pump-downs $((PsRdD 'S1.PdCount') - $j.pd0) (7 expected), pump states $(PsStates 1), starts P1/P2/P3 $(((1..3) | ForEach-Object { PsRdD "S1P$_.Starts" }) -join '/'), overflow events $(PsRdD 'S1.OvfCount')"
  PsSave }

# ================================================================= S11 high float with the transmitter at 1.0 m
function PsS11 {
  $h = PsHome -lvl 1.0 -warp 1
  [void](PsBegin 'S11' 'float-backup-contradiction' 'true level 1.0 m (transmitter healthy, no pump running), high float forced on (Warp 1)')
  PsNote $h
  $idle = (PsRdI 'S1.NRun') -eq 0
  $c0 = PsClk
  PsWrB 'S1W.HfForce' $true
  $global:PsX = @{ c0 = $c0; start = -1.0; p = 0; contra = -1.0; code = 0; bk = -1.0; two = -1.0 }
  $r = PsLoop {
    $x = $global:PsX
    $m = PsRdI 'S1.Tlm.RunMask'
    if($m -ne 0 -and $x.start -lt 0){ $p = PsFirstBit $m; $rs = PsRdF "S1P$p.St.RunSec"; $x.start = (PsClk) - $rs - $x.c0; $x.p = $p }
    if($x.contra -lt 0 -and (PsRdB 'S1.Alm[7]')){ $x.contra = $global:PsNow - $x.c0; $x.code = PsRdI 'S1.LtCode' }
    if($x.bk -lt 0 -and (PsRdB 'S1.Backup')){ $x.bk = $global:PsNow - $x.c0 }
    if((PsBits $m) -ge 2 -and $x.two -lt 0){ $x.two = $global:PsNow - $x.c0 }
    $global:PsDone = $x.start -ge 0 -and $x.contra -ge 0 -and ($global:PsNow - $x.c0) -ge 150
  } 400
  $x = $global:PsX
  $spd = $(if($x.p -ge 1){ PsRdF "S1W.SpdFb[$($x.p)]" } else { -1 })
  PsCheck "before: no pump running at 1.0 m: $idle" $idle
  PsCheck "float backup started P$($x.p) $(PsR1 $x.start) s after the high float (backup step after $(PsR1 $x.bk) s; loop: $r)" ($x.start -ge 0 -and $x.bk -ge 0)
  PsCheck "contradiction alarm (station alarm 7) $(PsR1 $x.contra) s after the high float (2 s check), LtCode $($x.code) (3)" ($x.contra -ge 0 -and $x.code -eq 3)
  PsCheck "backup pump at full speed: $spd % (100)" ($spd -ge 99)
  PsNote "high float alarm $(PsRdB 'S1.Alm[3]'), float backup alarm $(PsRdB 'S1.Alm[12]'), station state $(PsRdI 'S1.State') (3 float backup); second pump $(PsR1 $x.two) s after the high float (design: 120 s in step One with the float still high)"
  PsWrB 'S1W.HfForce' $false
  PsSave }

# ================================================================= N1 link loss
function PsN1 {
  $h = PsHome -lvl 0.8 -warp 10 -inq 20
  [void](PsBegin 'N1' 'link-loss' "Station 1's link to the overview cut for 30 min (inflow 20 l/s): local control at the same levels, overview stale and alarm within 180 s, values back within 60 s")
  PsNote $h
  # cut first, then the clock and the counter: a message between the reading and the cut counted as one that came through it (2026-12-30)
  PsWrB 'Net.Cut[1]' $true
  SimSleep 0.2
  $c0 = PsClk
  $msg0 = PsRdD 'Net.Msgs[1]'
  PsTrkNew
  $global:PsX = @{ c0 = $c0; msg0 = $msg0; phase = 'cut'; stale = -1.0; alm = -1.0; almA = -1.0; prev = $c0; msgsCut = -1L; c1 = 0.0; m1 = 0L; back = -1.0; backTxt = '' }
  $r = PsLoop {
    $x = $global:PsX
    if($x.phase -eq 'cut'){
      $l = PsRdF 'S1W.Level'; $m = PsRdI 'S1.Tlm.RunMask'
      PsTrk $global:PsNow $l $m
      $n = PsBits $m
      $win = ($global:PsNow - $x.c0) -gt 100 -and ($x.stale -lt 0 -or $x.alm -lt 0)
      if($win){
        if($x.stale -lt 0 -and (PsRdB 'Net.Stale[1]')){ $age = PsRdF 'Net.Age[1]'; $x.stale = (PsClk) - ($age - 180.0) - $x.c0 }
        if($x.alm -lt 0 -and (PsRdB 'S1.Alm[10]')){ $x.alm = $global:PsNow - $x.c0; $x.almA = $x.prev - $x.c0 } }
      if($win -or ($n -eq 0 -and $l -gt 1.05 -and $l -lt 1.3) -or ($n -gt 0 -and $l -lt 0.66)){ PsWarp 0.5 } else { PsWarp 10 }
      if(($global:PsNow - $x.c0) -ge 1800){
        $x.msgsCut = (PsRdD 'Net.Msgs[1]') - $x.msg0; $x.m1 = PsRdD 'Net.Msgs[1]'
        PsWarp 1; $x.c1 = PsClk; PsWrB 'Net.Cut[1]' $false; $x.phase = 'back' }
    } else {
      $ms = PsRdD 'Net.Msgs[1]'; $stl = PsRdB 'Net.Stale[1]'; $rl = PsRdF 'Net.Rx[1].Level'; $sl = PsRdF 'S1.Level'
      if($ms -gt $x.m1 -and -not $stl -and [Math]::Abs($rl - $sl) -le 0.05){ $x.back = $global:PsNow - $x.c1; $x.backTxt = "overview level $rl m, station $sl m, messages +$($ms - $x.m1)"; $global:PsDone = $true }
      if(($global:PsNow - $x.c1) -gt 300){ $global:PsDone = $true } }
    $x.prev = $global:PsNow
  } 2500
  $x = $global:PsX
  foreach($e in $global:PsTr.ev){ PsNote (PsEvTxt $e $c0) }
  $st = @(PsTrkList 'start'); $sp = @(PsTrkList 'stop')
  PsCheck "local control went on during the cut: $($st.Count) starts, $($sp.Count) stops" ($st.Count -ge 1 -and $sp.Count -ge 1)
  $okL = $true
  foreach($e in $st){ if(-not (PsLvlIn $e 1.18 1.22)){ $okL = $false } }
  foreach($e in $sp){ if(-not (PsLvlIn $e 0.58 0.62)){ $okL = $false } }
  PsCheck "same levels as without the cut: every start at 1.20 +- 0.02 m, every stop at 0.60 +- 0.02 m (events above)" $okL
  PsCheck "no message reached the overview during the cut: $($x.msgsCut) (0)" ($x.msgsCut -eq 0)
  PsCheck "overview stale $(PsR1 $x.stale) s after the cut (from Net.Age: last message before the cut + 180 s; <= 180 and one call)" ($x.stale -ge 0 -and $x.stale -le 180.2)
  PsCheck "communication-loss alarm (station alarm 10) between $(PsR1 $x.almA) and $(PsR1 $x.alm) s after the cut (<= 180)" ($x.alm -ge 0 -and $x.almA -le 180)
  PsCheck "values back $(PsR1 $x.back) s after the link returned (<= 60): $($x.backTxt)" ($x.back -ge 0 -and $x.back -le 60)
  PsSave }

# ================================================================= N2 downstream hold
function PsN2 {
  $h = PsHome -lvl 0.65 -warp 1 -inq 0
  [void](PsBegin 'N2' 'downstream-hold' 'Station 2 forced to 2.20 m; then Station 1 inflow 30 l/s from 0.65 m: hold (duty start 1.80, assists blocked, VSD at n_min) until its own 2.10 m')
  PsNote $h
  $c0 = PsClk
  PsWrF 'S2W.ForceLvl' 2.20
  $hd = PsWaitM { PsRdB 'S1.Hold' } 300
  $hdT = PsR1 ((PsClk) - $c0)
  PsCheck "Station 1 holds $hd s after Station 2 was forced to 2.20 m (<= 60; 30 s high-level alarm delay at Station 2 + telemetry), read at $hdT s" ($hd -ge 0 -and $hd -le 60)
  $nmin = PsRdF 'S1.NMin'
  PsWrF 'S1W.InQ' 30
  PsWarp 10
  $t0 = PsClk
  PsTrkNew
  $global:PsX = @{ multi = 0; heldN = 0; heldBad = 0; heldTxt = ''; t210 = -1.0; holdAbove = 0; assist = -1.0; nmin = $nmin; ctrl = $false }
  $r = PsLoop {
    $x = $global:PsX
    $l = PsRdF 'S1W.Level'; $m = PsRdI 'S1.Tlm.RunMask'
    PsTrk $global:PsNow $l $m
    $n = PsBits $m; $hold = PsRdB 'S1.Hold'
    if($hold -and $n -ge 2 -and $x.t210 -lt 0){ $x.multi++ }
    if($hold -and (PsRdI 'S1_Spd.S_NO') -eq 6){ $s = PsRdF 'S1.Speed'; if([Math]::Abs($s - $x.nmin) -le 0.05){ $x.heldN++ } else { $x.heldBad++; $x.heldTxt = "$s %" } }
    if($l -ge 2.10 -and $x.t210 -lt 0){ $x.t210 = $global:PsNow }
    if($l -ge 2.11 -and $hold){ $x.holdAbove++ }
    if($x.t210 -ge 0 -and $l -ge 2.10 -and -not $hold -and (PsRdI 'S1_Spd.S_NO') -ne 6){ $x.ctrl = $true }
    if($x.t210 -ge 0 -and $n -ge 2 -and $x.assist -lt 0){ $x.assist = $global:PsNow - $x.t210 }
    if($n -eq 0 -and $l -gt 1.65 -and $l -lt 1.9){ PsWarp 0.5 } else { PsWarp 10 }
    $global:PsDone = ($x.assist -ge 0 -and ($global:PsNow - $x.t210) -ge ($x.assist + 60))
  } 5000
  $x = $global:PsX
  foreach($e in $global:PsTr.ev){ PsNote (PsEvTxt $e $t0) }
  $st = @(PsTrkList 'start')
  PsCheck "duty start under the hold at 1.80 +- 0.02 m: $(if($st.Count){ PsEvTxt $st[0] $t0 } else { 'none' })" ($st.Count -ge 1 -and (PsLvlIn $st[0] 1.78 1.82))
  PsCheck "VSD at n_min $nmin % while held: $($x.heldN) samples in step HeldMin at n_min, $($x.heldBad) not $($x.heldTxt)" ($x.heldN -gt 0 -and $x.heldBad -eq 0)
  PsCheck "assists blocked while held (up to its own 2.10 m): samples with two or more pumps and the hold on: $($x.multi) (0)" ($x.multi -eq 0)
  PsCheck "own 2.10 m wins: reached $(PsR1 ($x.t210 - $t0)) s after the inflow step; hold on in $($x.holdAbove) samples at >= 2.11 m (0); speed control left n_min: $($x.ctrl); assist started $(PsR1 $x.assist) s after 2.10 m (loop: $r)" ($x.t210 -ge 0 -and $x.holdAbove -eq 0 -and $x.ctrl -and $x.assist -ge 0)
  PsWrF 'S2W.ForceLvl' (-1); PsWrF 'S2W.SetLvl' 1.0; PsWrF 'S1W.InQ' (-1)
  PsSave }

# ================================================================= N3 storm at 02:00, one day (long)
function PsN3Start {
  $h = PsHome -lvl 0.9 -warp 10 -tod 7080
  [void](PsBegin 'N3' 'chain-storm-day' 'storm on Station 1 at 02:00, one model day of the chain (diurnal inflow everywhere), Warp 10; balance of each station from its own measurements')
  PsNote $h
  $go = PsWaitM { (PsRdF 'G.TodS') -ge 7200 } 600
  foreach($n in 1..3){ PsWrB "S$($n)W.ResetTotals" $true; PsWrB "S$n.TotReset" $true }
  SimSleep 0.3
  $s0 = @(1..3 | ForEach-Object { [pscustomobject]@{ In0 = (PsRdF "S$_.InToday"); Oc0 = (PsRdD "S$_.OvfCount"); L0 = (PsRdF "S$_.Level"); Lt0 = (PsRdF "S$($_)W.Level"); A = (PsRdF "S$_.Area"); Day0 = (PsRdD 'G.Day') } })
  PsWrB 'S1W.StormGo' $true
  $global:PsJob = @{ id = 'N3'; t0 = (PsClk); done = $false; status = ''; s0 = $s0; maxL = @(0.0, 0.0, 0.0);
                     body = {
    $j = $global:PsJob
    foreach($n in 1..3){ $l = PsRdF "S$($n)W.Level"; if($l -gt $j.maxL[$n - 1]){ $j.maxL[$n - 1] = $l } }
    $global:PsDone = ($global:PsNow - $j.t0) -ge 86400
    $j.status = "hour $([Math]::Round(($global:PsNow - $j.t0) / 3600.0, 1)), highest levels $(($j.maxL | ForEach-Object { PsR3 $_ }) -join ' / ') m, storm flow S1 $(PsRdF 'S1W.Qstorm') l/s" } }
  "started at 02:00 (waited $go s): call PsPoll until done (about 8 min of wall time), then PsN3Check" }
function PsN3Check {
  $j = $global:PsJob
  foreach($n in 1..3){
    $s = $j.s0[$n - 1]
    $days = (PsRdD 'G.Day') - $s.Day0
    $in = $(if($days -eq 1){ ((PsRdF "S$n.InYday") - $s.In0) + (PsRdF "S$n.InToday") } else { -1 })
    $k = [Math]::Min(8, (PsRdD "S$n.OvfCount") - $s.Oc0)
    $ov = 0.0; for($i = 1; $i -le $k; $i++){ $ov += PsRdF "S$n.Ovf[$i].Vol" }
    $ov += PsRdF "S$n.OvfVolNow"
    $pu = PsRdF "S$n.VolTot"
    $dv = $s.A * ((PsRdF "S$n.Level") - $s.L0)
    $out = $pu + $ov + $dv
    $pct = $(if($in -gt 0){ PsR1 (100.0 * ($in - $out) / $in) } else { 999 })
    $ti = PsRdL "S$($n)W.VolIn"; $tp = PsRdL "S$($n)W.VolPumped"; $to = PsRdL "S$($n)W.VolOvf"; $tdv = $s.A * ((PsRdF "S$($n)W.Level") - $s.Lt0)
    if($n -gt 1){
      PsCheck "Station $n never overflowed: highest true level $(PsR3 $j.maxL[$n - 1]) m (< 2.70), model overflow $to m3, events $k" ($j.done -and $j.maxL[$n - 1] -lt 2.70 -and $to -le 0.0 -and $k -eq 0) }
    PsCheck "Station $n balance from its own measurements: inflow estimate $(PsR1 $in) m3 = pumped (meter) $(PsR1 $pu) + overflow (logged) $(PsR3 $ov) + change in the well $(PsR3 $dv) m3 = $(PsR1 $out) m3: $pct % (within 5 %)" ($j.done -and $in -gt 0 -and [Math]::Abs($pct) -le 5)
    PsNote "Station $n model truth: in $(PsR1 $ti) m3, pumped $(PsR1 $tp), overflow $(PsR3 $to), change $(PsR3 $tdv) (difference $(PsR3 ($ti - $tp - $to - $tdv)) m3)" }
  PsSave }

'test.ps1 loaded: PsP1 PsP2 PsP3 PsS1 PsS2 PsS3 PsS8 PsS9 PsS11 PsN1 PsN2 (one command each); PsS4/S5/S6/S7/S10/N3: ...Start, PsPoll until done, ...Check; results to ' + $global:ResultDir
