# Tests of the PID tuner on the simulated CPU: T1..T14 of tests.py as far as an outside program can see them (one read
# every 0.3 to 1 s of CPU time, not every cycle as offline). Copy to the machine, each test sets 10 times real time itself:
#   tia.sh sim ". 'C:\pidtune\test.ps1'"          defines the functions
#   tia.sh sim 'PtT13' 290      the district heating loops first; then PtT13b, PtT15, PtT14, PtT1 PtT2 PtT3 PtT4 PtT5 PtT5b PtT6
#                               PtT7 PtT8 PtT9 PtT10 PtT11 PtT12 PtT12b PtT12c PtD1 PtD1b PtD1c PtD3: one command each
# Not here: T13a (another program: no dead time in the wiring), all of G, X, Y, Z (looked at in every cycle, or a value
# written between two calls). Result files: <folder>\results\<test>.json
param([string]$OutDir = 'C:\pidtune\results')
$global:PtDir = $OutDir; New-Item -ItemType Directory -Force $PtDir | Out-Null
$sim.UpdateTagList()
$global:PtKind = @{}
function PtR([string]$k){                              # read a tag of any type (the type is found once)
  if(-not $PtKind[$k]){ foreach($t in 'Float','Bool','Int16','Int32','Double','UInt16'){ try { [void]$sim."Read$t"($k); $PtKind[$k] = $t; break } catch {} } }
  if(-not $PtKind[$k]){ throw "tag $k cannot be read" }
  $v = $sim."Read$($PtKind[$k])"($k); if($v -is [single]){ [Math]::Round([double]$v, 4) } else { $v } }
function PtF([string]$k, [double]$v){ $sim.WriteFloat($k, [single]$v) }
# Kp, Ti, Td are in-out parameters of the tuner: TIA copies them in at the start of its call and back at the end, a write that lands in between is lost
# (2026-12-30: 6 of 1223 writes at random moments, 0 of 3304 always just after the call, 0 of 1522 on numbers it does not share; D1c most likely ran with Kp 2 instead of 0.3, not read back). Written until it stays.
function PtS([string]$k, [double]$v){ for($n = 1; $n -le 8; $n++){ PtF $k $v; SimSleep 0.4; if([Math]::Abs((PtR $k) - $v) -le 1e-5 * [Math]::Max(1, [Math]::Abs($v))){ return } }; throw "$k did not take $v" }
function PtB([string]$k, $v){ $sim.WriteBool($k, [bool]$v) }
function PtI([string]$k, [int]$v){ $sim.WriteInt16($k, [int16]$v) }
function PtG([string]$l, [string]$n){ PtR "T_$l.Core.$n" }
function PtGo([string]$l, [string]$n){ PtB "T_$l.Core.$n" $true; SimSleep 0.5 }
function PtTags([string]$l){ if($l -eq 'T1'){ 'DH.TE1','DH.DHW_SP','DH.TV1' } elseif($l -eq 'T2'){ 'DH.TE2A','DH.HEAT_SP','DH.TV2' } else { "PID_$l.Pv","PID_$l.Sp","PID_$l.Out" } }

function PtBegin([string]$id, [string]$text){ $global:PtT0 = $sim.SystemTime; $global:PtCur = [ordered]@{ test = $id; where = 'simulated CPU'; text = $text; started = (Get-Date).ToString('s'); checks = @(); notes = [ordered]@{} }; "TEST $id $text" }
function PtCheck([string]$what, [bool]$ok){ $global:PtCur.checks += [ordered]@{ check = $what; ok = $ok }; $(if($ok){ 'PASS ' } else { 'FAIL ' }) + $what }
function PtIn([string]$what, $got, [double]$lo, [double]$hi){ PtCheck "${what}: $([Math]::Round([double]$got, 3)) ($([Math]::Round($lo, 3)) to $([Math]::Round($hi, 3)))" ([double]$got -ge $lo -and [double]$got -le $hi) }
function PtSave { $bad = @($PtCur.checks | ? { -not $_.ok }).Count; $global:PtCur.cpu_s = [Math]::Round(($sim.SystemTime - $PtT0).TotalSeconds); $global:PtCur.verdict = $(if($bad){ "FAIL ($bad)" } else { 'PASS' })
  $p = Join-Path $PtDir "$($PtCur.test).json"; [IO.File]::WriteAllText($p, ($PtCur | ConvertTo-Json -Depth 6)); "verdict $($PtCur.test): $($PtCur.verdict), $($PtCur.cpu_s) CPU s -> $p" }

# a loop with LibPid at rest, as loaded: tuning 2.0 / 120 / 0, Auto at 50 %, plant without faults, tuner idle
# speed of the CPU's time: the tuner ends a test when it is called more than 1 s late (reason 23). At 20 that is a gap of 50 ms on the
# test machine, and it happened (2026-12-27); at 10 it takes 100 ms
$global:PtFast = 10
function PtHome([string]$l, [double]$settle = 400){
  $sim.ScaleFactor = $PtFast
  PtF "PL_$l.GF" 1; if($l -eq 'A'){ PtF 'PL_A.K' 1; PtF 'PL_A.Tau' 60; PtF 'PL_A.Dead' 10 }; PtF "PL_$l.Noise" 0; PtB "PL_$l.BadOn" $false; PtF "T_$l.Par.TMax" 1800
  # GF turns the model's line round the point it stands at: back to 1 somewhere else, and 50 % is out of reach. So the point goes back too.
  SimSleep 0.5; PtF "PL_$l.ub" 0; PtF "PL_$l.yb" (PtR "PL_$l.Bias")
  if((PtG $l 'Running')){ PtGo $l 'OpAbort'; SimSleep 2 }
  if((PtG $l 'Step') -eq 4){ PtGo $l 'OpDiscard' }; PtGo $l 'OpClose'
  PtI "PID_$l.OpMode" 2; PtF "PID_$l.OpSp" 50; PtS "PID_$l.Kp" 2; PtS "PID_$l.Ti" 120; PtS "PID_$l.Td" 0; PtI "T_$l.Core.Rule" 1
  SimSleep 5; $global:PtL = $l; $w = SimWait { [Math]::Abs((PtR "PID_$PtL.Pv") - 50) -lt 0.3 } 1500 $settle
  "home $l after $w s: PV $(PtR "PID_$l.Pv"), output $(PtR "PID_$l.Out"), step $(PtG $l 'Step')" }
# samples until the condition holds or $secs CPU s: rows t, pv, sp, out, step, drv
function PtTrace([string]$l, [double]$secs, [scriptblock]$until = { $false }){
  $a, $b, $c = PtTags $l; $t0 = $sim.SystemTime; $global:PtRow = New-Object Collections.Generic.List[object]
  while($true){ $t = ($sim.SystemTime - $t0).TotalSeconds
    $global:PtRow.Add([pscustomobject]@{ t = $t; pv = [double](PtR $a); sp = [double](PtR $b); out = [double](PtR $c); step = [int](PtG $l 'Step'); drv = [bool](PtG $l 'Drv') })
    if((& $until) -or $t -ge $secs){ return } } }
function PtTest([string]$l, [double]$most = 2500){ $global:PtL = $l; PtGo $l 'OpStart'; PtTrace $l $most { $global:PtRow[$PtRow.Count - 1].step -in 0, 4, 9 }; PtG $l 'Step' }
function PtRelay([string]$l){ $global:PtL = $l; PtGo $l 'OpStart'; $w = SimWait { (PtG $PtL 'Step') -eq 3 -and (PtG $PtL 'Cycle') -ge 1 } 600 3; $w }
function PtResult([string]$l, $ku, $tu){ PtIn 'Ku' (PtG $l 'Ku') $ku[0] $ku[1]; PtIn 'Tu, s' (PtG $l 'Tu') $tu[0] $tu[1]; foreach($k in 'Amp','Hz','Dz','PKp','PTi'){ $global:PtCur.notes["$l $k"] = PtG $l $k } }
function PtEnded([string]$l, [int]$reason){ $s = PtG $l 'Step'; $r = PtG $l 'Reason'
  PtCheck "test ended: step $s (9), reason $r ($reason), driven $(PtG $l 'Drv'), running $(PtG $l 'Running')" ($s -eq 9 -and $r -eq $reason -and -not (PtG $l 'Drv') -and -not (PtG $l 'Running'))
  PtCheck "tuning untouched: $(PtR "PID_$l.Kp") / $(PtR "PID_$l.Ti") / $(PtR "PID_$l.Td")" ((PtR "PID_$l.Kp") -eq 2 -and (PtR "PID_$l.Ti") -eq 120 -and (PtR "PID_$l.Td") -eq 0) }
# step of a set value: overshoot in % of it, s until inside +-$wide for good, peak to peak in the last third
function PtStep([string]$l, [scriptblock]$do, [double]$size, [double]$secs, [double]$wide){
  & $do; PtTrace $l $secs; $sp = $PtRow[$PtRow.Count - 1].sp
  $max = ($PtRow | measure pv -Maximum).Maximum; $o = @($PtRow | ? { [Math]::Abs($_.pv - $sp) -gt $wide }); $tail = $PtRow | ? { $_.t -gt $secs * 2 / 3 } | measure pv -Maximum -Minimum
  [pscustomobject]@{ over = [Math]::Max(0, ($max - $sp) / $size * 100); inside = $(if($o.Count){ $o[$o.Count - 1].t } else { 0 }); tail = $tail.Maximum - $tail.Minimum } }

function PtOne([string]$l){ $s = PtTest $l; PtCheck "$l last step $s (4)" ($s -eq 4)
  $seq = @(); foreach($r in $PtRow){ if(-not $seq.Count -or $seq[-1] -ne $r.step){ $seq += $r.step } }
  PtCheck "$l steps seen, in order: $($seq -join ' ')" ("$seq" -in '0 1 2 3 4', '1 2 3 4', '2 3 4')
  PtResult $l (5.5, 11) (36, 56); $m = $PtRow | measure pv -Minimum -Maximum
  PtIn 'lowest PV, %' $m.Minimum 45 55; PtIn 'highest PV, %' $m.Maximum 45 55; PtIn 'duration, s' (PtG $l 'RunS') 0 600 }
function PtT1 { PtBegin 'T1' 'model A: steps, Ku, Tu, PV within 5 %, under 10 min'; PtHome A; PtOne A; PtSave }
function PtT2 { PtBegin 'T2' 'model B'; PtHome B; $s = PtTest B; PtCheck "last step $s (4)" ($s -eq 4); PtResult B (1.9, 3.8) (17, 27); PtSave }
function PtT3 { PtBegin 'T3' 'no jump at the start and at the end (time scale 4)'; PtHome A
  PtGo A 'OpStart'; $sim.ScaleFactor = 4; PtTrace A 1000 { $PtRow[$PtRow.Count - 1].step -in 0, 4, 9 }; $rows = $PtRow; $o = [double](PtG A 'Out0'); PtTrace A 30; $sim.ScaleFactor = $PtFast
  $d = @($rows | ? drv); PtIn 'largest distance of the driven output from Out0, %' (($d | % { [Math]::Abs($_.out - $o) } | measure -Maximum).Maximum) 9.9 10.1
  # not the distance from Out0: the PI goes on working at what is left of the swing, 3.1 % here and offline alike
  $q = @($PtRow | % { $_.out }); $mv = 0.0; for($k = 1; $k -lt $q.Count; $k++){ $mv = [Math]::Max($mv, [Math]::Abs($q[$k] - $q[$k - 1])) }
  PtIn 'first output read after the test minus Out0, %' ([Math]::Abs($q[0] - $o)) 0 1; PtIn 'largest move between two reads in the 30 s after, %' $mv 0 1
  PtCheck "Kp, Ti, Td $(PtR 'PID_A.Kp') $(PtR 'PID_A.Ti') $(PtR 'PID_A.Td'); mode $(PtR 'PID_A.OpMode') (2), tracked $(PtR 'PID_A.TrkOn')" ((PtR 'PID_A.Kp') -eq 2 -and (PtR 'PID_A.OpMode') -eq 2 -and -not (PtR 'PID_A.TrkOn')); PtSave }
function PtRule([string]$id, [int]$rule, [double]$over, [double]$times){ PtBegin $id "rule $rule applied on model A, set value step of 10 %"; PtHome A; PtI 'T_A.Core.Rule' $rule
  $s = PtTest A; PtCheck "last step $s (4)" ($s -eq 4); $k = PtG A 'PKp'; $i = PtG A 'PTi'; $d = PtG A 'PTd'; $tu = PtG A 'Tu'; PtGo A 'OpApply'
  PtCheck "in the controller: $(PtR 'PID_A.Kp') / $(PtR 'PID_A.Ti') / $(PtR 'PID_A.Td') = the proposal $k / $i / $d" ([Math]::Abs((PtR 'PID_A.Kp') - $k) -lt 0.001 -and [Math]::Abs((PtR 'PID_A.Ti') - $i) -lt 0.01 -and [Math]::Abs((PtR 'PID_A.Td') - $d) -lt 0.01)
  SimSleep 600; $x = PtStep A { PtF 'PID_A.OpSp' 60 } 10 700 0.5
  PtIn 'overshoot, % of the step' $x.over 0 $over; PtIn 's until inside +-0.5 % for good' $x.inside 0 ($times * $tu); PtIn 'peak to peak at the end, %' $x.tail 0 0.5; PtSave }
function PtT4 { PtRule 'T4' 1 5 6 }
function PtT5 { PtRule 'T5' 2 25 3 }
function PtT5b { PtRule 'T5b' 3 25 6 }
# dead time long against the lag: model A made such a loop, tested, the proposal applied, the loop closed. $pid3: PID rule offered?
function PtDead([string]$id, [double]$dead, [double]$tau, [bool]$pid3){ PtBegin $id "dead time $dead s, lag $tau s: PID rule offered $pid3; applied, a set value step settles"; PtHome A 5
  PtS 'PID_A.Kp' 0.3; PtS 'PID_A.Ti' (40 + $dead); PtF 'PL_A.K' 0.8; PtF 'PL_A.Tau' $tau; PtF 'PL_A.Dead' $dead; SimSleep 1500; PtI 'T_A.Core.Rule' 3
  $s = PtTest A; PtCheck "last step $s (4), reason $(PtG A 'Reason')" ($s -eq 4); SimSleep 1; PtI 'T_A.Core.Rule' 3; SimSleep 1; $want = $(if($pid3){ 3 } else { 1 })
  PtCheck "asked for PID: rule $(PtG A 'Rule') ($want), NoPid $(PtG A 'NoPid') ($(-not $pid3)), Td proposed $(PtG A 'PTd')" ((PtG A 'Rule') -eq $want -and (PtG A 'NoPid') -eq (-not $pid3) -and ((PtG A 'PTd') -gt 0) -eq $pid3)
  foreach($k in 'DeadF','Ku','Tu','PKp','PTi','PTd'){ $global:PtCur.notes[$k] = PtG A $k }; PtGo A 'OpApply'; SimSleep 600
  $x = PtStep A { PtF 'PID_A.OpSp' 55 } 5 (50 * $dead) 0.5; $global:PtCur.notes.over = $x.over; PtIn 'peak to peak at the end, %' $x.tail 0 0.5; PtHome A 60; PtSave }
function PtD1 { PtDead 'D1' 20 5 $false }
function PtD1b { PtDead 'D1b' 30 5 $false }
function PtD1c { PtDead 'D1c' 50 5 $false }
function PtD3 { PtDead 'D3' 20 20 $true }
function PtT6 { PtBegin 'T6' 'model B before and after calm PI, set value step of 10 %'; PtHome B
  $x = PtStep B { PtF 'PID_B.OpSp' 60 } 10 400 0.5; PtIn 'overshoot before, %' $x.over 15 35; $global:PtCur.notes.before_s = $x.inside
  PtF 'PID_B.OpSp' 50; SimSleep 600; $s = PtTest B; PtCheck "last step $s (4)" ($s -eq 4); PtGo B 'OpApply'; SimSleep 600
  $x = PtStep B { PtF 'PID_B.OpSp' 60 } 10 400 0.5; PtIn 'overshoot after, %' $x.over 0 5; PtIn 'peak to peak at the end, %' $x.tail 0 0.5; $global:PtCur.notes.after_s = $x.inside; PtSave }
function PtT7 { PtBegin 'T7' 'plant gain x 5: a result; x 8: the PV guard'; PtHome A
  PtGo A 'OpStart'; SimSleep 5; PtF 'PL_A.GF' 5; [void](SimWait { (PtG A 'Step') -in 0, 4, 9 } 1500 0); PtCheck "x 5: step $(PtG A 'Step') (4)" ((PtG A 'Step') -eq 4); PtIn 'x 5: Ku' (PtG A 'Ku') 1 2
  PtHome A; $w = PtRelay A; PtF 'PL_A.GF' 8; [void](SimWait { (PtG A 'Step') -ne 3 } 1000 0); SimSleep 1; PtEnded A 3; PtSave }
function PtT8 { PtBegin 'T8' 'stuck valve: time-out, TMax 240 s'; PtHome A; PtF 'T_A.Par.TMax' 240; PtF 'PL_A.GF' 0; [void](PtTest A); SimSleep 1; PtEnded A 4; PtIn 's to the time-out' (PtG A 'RunS') 239 241; PtHome A 60; PtSave }
function PtT9 { PtBegin 'T9' 'Abort; Man with 40 % in the test'; PtHome A; [void](PtRelay A); $o = PtG A 'Out0'; PtGo A 'OpAbort'; SimSleep 0.5; PtEnded A 1; PtIn 'output handed back, %' (PtR 'PID_A.Out') ($o - 2) ($o + 2)
  PtHome A; [void](PtRelay A); PtI 'PID_A.OpMode' 1; PtF 'PID_A.OpOut' 40; SimSleep 5; PtEnded A 5; PtCheck "output $(PtR 'PID_A.Out') (40), mode $(PtR 'PID_A.OpMode') (1)" ((PtR 'PID_A.Out') -eq 40 -and (PtR 'PID_A.OpMode') -eq 1)
  PtHome A; [void](PtRelay A); $o = PtG A 'Out0'; PtI 'PID_A.OpMode' 1; SimSleep 5; PtIn 'Man without an output: that of before the test, %' (PtR 'PID_A.Out') ($o - 0.01) ($o + 0.01); PtSave }
function PtT10 { PtBegin 'T10' 'PV bad in the test'; PtHome A; [void](PtRelay A); PtB 'PL_A.BadOn' $true; SimSleep 1; PtEnded A 2; PtCheck "output $(PtR 'PID_A.Out') (0), forced $(PtR 'PID_A.Forced')" ((PtR 'PID_A.Out') -eq 0 -and (PtR 'PID_A.Forced')); PtHome A 60; PtSave }
function PtT11 { PtBegin 'T11' 'noise of +-0.3 % on the PV'; PtHome A; PtF 'PL_A.Noise' 0.3; SimSleep 120; $s = PtTest A; PtCheck "last step $s (4)" ($s -eq 4); PtIn 'noise measured, %' (PtG A 'Noise') 0.2 0.4
  PtIn 'hysteresis / noise' ((PtG A 'Hz') / (PtG A 'Noise')) 2.98 3.02; PtIn 'shortest half cycle, s' (PtG A 'HalfMin') 10 100; PtResult A (4.12, 13.75) (27, 70); PtSave }
function PtT12 { PtBegin 'T12' 'output at 95 %: d cut to 5 %; at 99 %: refused'; PtHome A; PtF 'PID_A.OpSp' 95; SimSleep 1500; $s = PtTest A; PtCheck "95 %: last step $s (4)" ($s -eq 4); PtIn 'd, %' (PtG A 'Dz') 4.8 5.2
  PtF 'PID_A.OpSp' 99; SimSleep 1500; PtGo A 'OpDiscard'; PtGo A 'OpStart'; SimSleep 2; PtCheck "99 %: step $(PtG A 'Step') (0), refused $(PtG A 'Refused') (14)" ((PtG A 'Step') -eq 0 -and (PtG A 'Refused') -eq 14); PtHome A 60; PtSave }
function PtT12b { PtBegin 'T12b' 'direct acting loop'; PtHome C; PtOne C; PtSave }
function PtCpu { SimRestart 'Unit.Ticks'; SimSleep 60 }
function PtT12c { PtBegin 'T12c' 'a result and an applied tuning over CPU STOP -> RUN, Undo'; PtHome A; [void](PtTest A); $a = @('Ku','Tu','PKp','PTi' | % { PtG A $_ }); PtCpu; $b = @('Ku','Tu','PKp','PTi' | % { PtG A $_ })
  PtCheck "after a restart: $($b -join ' ') = $($a -join ' '), still to apply $(PtG A 'Fresh')" ("$a" -eq "$b" -and (PtG A 'Fresh')); PtGo A 'OpApply'; SimSleep 1; PtIn 'applied Kp' (PtR 'PID_A.Kp') ($a[2] - 0.001) ($a[2] + 0.001); PtCpu
  PtCheck "after another restart: Kp $(PtR 'PID_A.Kp') in use, a way back $(PtG A 'CanUndo')" ([Math]::Abs((PtR 'PID_A.Kp') - $a[2]) -lt 0.001 -and (PtG A 'CanUndo')); PtGo A 'OpUndo'; SimSleep 1
  PtCheck "Undo: $(PtR 'PID_A.Kp') / $(PtR 'PID_A.Ti') / $(PtR 'PID_A.Td') (2 / 120 / 0)" ((PtR 'PID_A.Kp') -eq 2 -and (PtR 'PID_A.Ti') -eq 120 -and (PtR 'PID_A.Td') -eq 0); PtSave }

# ---- district heating (dead time of 3 s and 10 s in the wiring). Run after a fresh load: the bands are those of dh-ex2
function PtDh([string]$l){ $global:PtPb = $(if($l -eq 'T1'){ 'DH.DHW_PID_' } else { 'DH.HEAT_PID_' })
  $sp = { param($d) if($l -eq 'T1'){ PtF 'DH.DHW_SP' ((PtR 'DH.DHW_SP') + $d) } else { foreach($t in 'DH.CRV_0','DH.CRV_N20'){ PtF $t ((PtR $t) + $d) } } }
  $p = PtR ($PtPb + 'P'); $i = PtR ($PtPb + 'I'); $x = PtStep $l { & $sp 5 } 5 900 0.6; & $sp (-5); SimSleep 900
  $global:PtCur.notes["$l before"] = "band $p K, Ti $i s, overshoot $([Math]::Round($x.over, 1)) %, inside after $([Math]::Round($x.inside)) s"
  $s = PtTest $l; PtCheck "${l}: last step $s (4), reason $(PtG $l 'Reason')" ($s -eq 4); $global:PtCur.notes["$l Ku Tu"] = "$(PtG $l 'Ku') $(PtG $l 'Tu')"; $k = [double](PtG $l 'PKp')
  PtGo $l 'OpApply'; SimSleep 600; PtIn "${l}: band applied, K (100 / $k)" (PtR ($PtPb + 'P')) (100 / $k - 0.05) (100 / $k + 0.05)
  $x = PtStep $l { & $sp 5 } 5 900 0.6; & $sp (-5); $global:PtCur.notes["$l after"] = "band $(PtR ($PtPb + 'P')) K, Ti $(PtR ($PtPb + 'I')) s, overshoot $([Math]::Round($x.over, 1)) %, inside after $([Math]::Round($x.inside)) s"
  PtIn "${l}: overshoot, % of the step" $x.over 0 10; PtIn "${l}: peak to peak at the end, K" $x.tail 0 0.5; PtGo $l 'OpUndo' }
function PtT13 { $sim.ScaleFactor = $PtFast; PtBegin 'T13' 'district heating, hot water loop: tuned, applied, steps of 5 K'; SimSleep 1500; PtDh T1; PtSave }
function PtT13b { $sim.ScaleFactor = $PtFast; PtBegin 'T13b' 'district heating, heating loop: tuned, applied, steps of 5 K'; SimSleep 600; PtDh T2; $a = PtG T1 'Tu'; $b = PtG T2 'Tu'; PtCheck "the hot water loop is the faster one: Tu $a and $b s" ($a -gt 0 -and $a / $b -lt 0.8); PtSave }
# TE1 / TE2A reads 200 degC: one call and 2 s cost nothing, 10 s are the fault (after SENS_DLY 5 s); a tuner test ends with the first such sample
function PtT15 { $sim.ScaleFactor = $PtFast; PtBegin 'T15' 'district heating, a temperature out of range for one call, 2 s, 10 s; in a relay test'
  foreach($c in @('T1', 'rBad1', 'TE1'), @('T2', 'rBad2', 'TE2A')){ $l = $c[0]; $w = "DH.fbPlant.$($c[1])"; $tv = (PtTags $l)[2]
    if((PtG $l 'Step') -eq 4){ PtGo $l 'OpDiscard' }; PtGo $l 'OpClose'; SimSleep 900
    foreach($s in 0.0001, 2, 10){ $o = PtR $tv; PtF $w $s; $m = 0; $f = $false; $t0 = $sim.SystemTime
      while(($sim.SystemTime - $t0).TotalSeconds -lt 40){ $m = [Math]::Max($m, [Math]::Abs((PtR $tv) - $o)); if(PtR "DH.$($c[2])_FAULT"){ $f = $true } }
      if($s -lt 5){ PtCheck "$($c[2]) out of range for $(if($s -lt 1){'one call'}else{"$s s"}): valve $o %, at most $([Math]::Round($m, 2)) % off in 40 s (2), fault seen $f, hook run out $((PtR $w) -le 0)" ($o -gt 5 -and $m -le 2 -and -not $f -and (PtR $w) -le 0) }
      else { PtCheck "$($c[2]) out of range for $s s: fault seen $f, valve $o % to 0 (moved $([Math]::Round($m, 2)) %)" ($f -and $m -ge $o - 1); SimSleep 900 } }
    [void](PtRelay $l); PtF $w 0.0001; [void](SimWait { (PtG $l 'Step') -ne 3 } 30 0); SimSleep 1; PtCheck "$l relay test, one sample out of range: step $(PtG $l 'Step') (9), reason $(PtG $l 'Reason') (2), driven $(PtG $l 'Drv')" ((PtG $l 'Step') -eq 9 -and (PtG $l 'Reason') -eq 2 -and -not (PtG $l 'Drv')); SimSleep 30; PtCheck "$l after the ended test: valve $(PtR $tv) %, no fault" ((PtR $tv) -gt 5 -and -not (PtR "DH.$($c[2])_FAULT")); PtGo $l 'OpClose' }
  PtSave }
function PtD6 { PtBegin 'D6' 'noise of 0.3 % on the PV, lag 20 s, dead time 5 s: PID not offered, the calm PI applied moves the valve little'; PtHome A
  PtS 'PID_A.Kp' 0.3; PtS 'PID_A.Ti' 45; PtF 'PL_A.K' 0.8; PtF 'PL_A.Tau' 20; PtF 'PL_A.Dead' 5; PtF 'PL_A.Noise' 0.3; SimSleep 1500; PtI 'T_A.Core.Rule' 3
  $s = PtTest A; SimSleep 1; PtCheck "last step $s (4), noise $(PtG A 'Noise'), Ku $(PtG A 'Ku'): NoPid $(PtG A 'NoPid') (True), rule $(PtG A 'Rule') (1)" ($s -eq 4 -and (PtG A 'NoPid') -and (PtG A 'Rule') -eq 1)
  PtI 'T_A.Core.Rule' 3; PtGo A 'OpApply'; SimSleep 600; PtTrace A 100; $m = $PtRow | measure out -Maximum -Minimum; PtCheck "Td in use $(PtR 'PID_A.Td') (0)" ((PtR 'PID_A.Td') -eq 0); PtIn 'swing of the valve in 100 s, %' ($m.Maximum - $m.Minimum) 0 2.5; PtSave; PtHome A }
function PtG18 { $sim.ScaleFactor = $PtFast; PtBegin 'G18' 'group and number of T_T2 written by a client: the lock of the group stays'
  foreach($c in @('Grp', 99), @('Id', 9)){ foreach($l in 'T1','T2'){ if((PtG $l 'Running')){ PtGo $l 'OpAbort' }; SimSleep 3; if((PtG $l 'Step') -eq 4){ PtGo $l 'OpDiscard' }; PtGo $l 'OpClose' }; SimSleep 1500
    $o = PtR "T_T2.Par.$($c[0])"; PtI "T_T2.Par.$($c[0])" $c[1]; SimSleep 1; $w = PtRelay T1; PtGo T2 'OpStart'; SimSleep 2
    PtCheck "T_T2.Par.$($c[0]) := $($c[1]); T1 in its relay after $w s; start of T2: refused $(PtG T2 'Refused') (16), running $(PtG T2 'Running') (False)" ($w -ge 0 -and (PtG T2 'Refused') -eq 16 -and -not (PtG T2 'Running'))
    PtI "T_T2.Par.$($c[0])" $o; PtGo T1 'OpAbort'; SimSleep 2; PtGo T1 'OpClose'; PtGo T2 'OpClose' }; PtSave }
function PtG19 { PtBegin 'G19' 'Tu, Ku or an old value changed by a client between the test and Apply or Undo: it does not reach the controller'
  foreach($c in @('Tu', 1e9, 'OpApply'), @('Ku', 20, 'OpApply'), @('OldKp', 50, 'OpUndo')){ PtHome A 60; $s = PtTest A; SimSleep 1; if($c[2] -eq 'OpUndo'){ PtGo A 'OpApply'; SimSleep 1 }
    $a = @('Kp','Ti','Td' | % { PtR "PID_A.$_" }) -join ' / '; PtF "T_A.Core.$($c[0])" $c[1]; PtGo A $c[2]; SimSleep 1; $b = @('Kp','Ti','Td' | % { PtR "PID_A.$_" }) -join ' / '
    PtCheck "last step $s (4); $($c[0]) := $($c[1]), $($c[2]): tuning $a, after it $b" ($s -eq 4 -and $a -eq $b) }
  PtHome A; PtSave }
function PtT14 { $sim.ScaleFactor = $PtFast; PtBegin 'T14' 'one loop in its test does not move another, group lock'; PtHome A; SimSleep 900
  foreach($l in 'T1','T2'){ if((PtG $l 'Step') -eq 4){ PtGo $l 'OpDiscard' }; PtGo $l 'OpClose' }
  $h = PtR 'DH.TV2'; $o = PtR 'PID_A.Out'; $w = PtRelay T1; PtCheck "TC1 in its relay after $w s" ($w -ge 0)
  PtIn 'outputs of the others moved, %' ([Math]::Max([Math]::Abs((PtR 'DH.TV2') - $h), [Math]::Abs((PtR 'PID_A.Out') - $o))) 0 0.5
  PtGo T1 'OpStart'; SimSleep 0.5; PtCheck "second start: refused $(PtG T1 'Refused') (17), step $(PtG T1 'Step') (3)" ((PtG T1 'Refused') -eq 17 -and (PtG T1 'Step') -eq 3)
  PtGo T2 'OpStart'; SimSleep 0.5; PtCheck "TC2: step $(PtG T2 'Step') (0), refused $(PtG T2 'Refused') (16), holder $(PtG T2 'Holder') (4)" ((PtG T2 'Step') -eq 0 -and (PtG T2 'Refused') -eq 16 -and (PtG T2 'Holder') -eq 4)
  PtGo A 'OpStart'; SimSleep 0.5; PtCheck "a loop of another plant: step $(PtG A 'Step') (1 or 2)" ((PtG A 'Step') -in 1, 2)
  $global:PtL = 'T1'; [void](SimWait { (PtG T1 'Step') -in 0, 4, 9 } 2000 0); PtGo T2 'OpStart'; SimSleep 0.5; PtCheck "after it TC2 starts: step $(PtG T2 'Step') (1 or 2)" ((PtG T2 'Step') -in 1, 2)
  PtGo T2 'OpAbort'; PtGo A 'OpAbort'; PtSave }
'tuner tests loaded'
