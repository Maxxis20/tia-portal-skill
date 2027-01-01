# Tests of DH-ex2 on the simulated CPU, the same on all three controllers (DH_ST_DB, DH_FBD_DB, DH_LD_DB).
# Run at sim-speed 20:  tia.sh sim ". 'C:\agentwork\tia\run\dh5_test.ps1'"   (defines the functions), then
# DhT1 ... DhT13 and DhResult, a few per command. All waits are on the CPU's clock.
$sim.UpdateTagList()
$global:DhDb = 'DH_ST_DB', 'DH_FBD_DB', 'DH_LD_DB'
$global:DhN = 0; $global:DhBad = 0
function DhF([string]$d, [string]$k){ [double]$sim.ReadFloat("$d.$k") }
function DhB([string]$d, [string]$k){ [bool]$sim.ReadBool("$d.$k") }
function DhSetF([string]$k, [double]$v){ foreach($d in $DhDb){ $sim.WriteFloat("$d.$k", [single]$v) } }
function DhSetB([string]$k, [bool]$v){ foreach($d in $DhDb){ $sim.WriteBool("$d.$k", $v) } }
function DhAll([scriptblock]$c){ foreach($d in $DhDb){ if(-not (& $c $d)){ return $false } }; $true }
function DhAtSp([string]$d){ [Math]::Abs((DhF $d TE1) - (DhF $d DHW_SP)) -le 0.4 -and [Math]::Abs((DhF $d TE2A) - (DhF $d HEAT_SP)) -le 0.4 }
function DhLine([string]$d){ ('{0,-9} TE2B {1:F1} filt {2:F2} | TE1 {3:F2} TV1 {4:F1} P1 {5} | SP2 {6:F2} TE2A {7:F2} TV2 {8:F1} P2 {9} | alarm {10}' -f $d, (DhF $d TE2B), (DhF $d TE2B_F),
    (DhF $d TE1), (DhF $d TV1), [int](DhB $d P1_RUN), (DhF $d HEAT_SP), (DhF $d TE2A), (DhF $d TV2), [int](DhB $d P2_RUN), [int](DhB $d ALARM_SUM)) +
    ' [' + ((('TE2B_FAULT','TE1_FAULT','DHW_TEMP_ALM','TE2A_FAULT','HEAT_TEMP_ALM','P1_FAULT','P2_FAULT','SUMMER') | ? { DhB $d $_ }) -join ' ') + ']' }
# one check per controller: DhEach '<what>' { param($d) <condition> }
function DhEach([string]$what, [scriptblock]$c){ foreach($d in $DhDb){ $ok = [bool](& $c $d); $global:DhN++; if(-not $ok){ $global:DhBad++ }
    $(if($ok){ 'PASS ' } else { 'FAIL ' }) + $what + ' | ' + (DhLine $d) } }
function DhOne([string]$what, [bool]$ok){ $global:DhN++; if(-not $ok){ $global:DhBad++ }; $(if($ok){ 'PASS ' } else { 'FAIL ' }) + $what }
function DhSettle([double]$secs = 1200){ SimWait { DhAll { param($d) (DhAtSp $d) } } $secs 20 }
# the three controllers against each other: temperatures within 0.5 degC, valves within 2 %
function DhCompare([string]$what){ $r = @{}
  foreach($k in 'TE1','TE2A','HEAT_SP','TE2B_F','TV1','TV2'){ $v = $DhDb | % { DhF $_ $k }; $r[$k] = (($v | Measure-Object -Maximum).Maximum - ($v | Measure-Object -Minimum).Minimum) }
  $ok = $r.TE1 -le 0.5 -and $r.TE2A -le 0.5 -and $r.HEAT_SP -le 0.5 -and $r.TE2B_F -le 0.5 -and $r.TV1 -le 2 -and $r.TV2 -le 2
  DhOne ("compare $what" + ': largest difference between the three: TE1 {0:F3}, TE2A {1:F3}, HEAT_SP {2:F3}, TE2B_F {3:F3} degC, TV1 {4:F3}, TV2 {5:F3} %' -f $r.TE1, $r.TE2A, $r.HEAT_SP, $r.TE2B_F, $r.TV1, $r.TV2) $ok }
function DhHome { DhSetB P1_TRIP $false; DhSetB P2_TRIP $false; DhSetB DHW_ENABLE $true; DhSetB HEAT_ENABLE $true
  DhSetF TOUT_FILT_T 10; DhSetF SUM_DLY 3600; DhSetF DHW_ALM_DLY 300; DhSetF DHW_HI_LIM 65; DhSetF TOUT_FALLBACK 0
  DhSetF SIM_TOUT -5; DhSetF SIM_TAP 0.1; [void](DhSettle) }

function DhT1 { 'TEST 1 settled state (outdoor -5, tapping 0.1 l/s; outdoor filter set to 10 s for the tests)'
  DhHome; $t = DhSettle
  DhEach "1 settled (wait $t s): TE1 at 58, TE2A at the curve value 45.25, pumps run, no alarm" { param($d)
    (DhAtSp $d) -and [Math]::Abs((DhF $d HEAT_SP) - 45.25) -lt 0.05 -and (DhB $d P1_RUN) -and (DhB $d P2_RUN) -and -not (DhB $d ALARM_SUM) -and (DhF $d TV1) -gt 5 -and (DhF $d TV2) -gt 5 }
  DhCompare 'settled' }

function DhT2 { 'TEST 2 trip P2: alarm, TV2 at 0 %'
  DhHome; DhSetB P2_TRIP $true
  $t = SimWait { DhAll { param($d) (DhB $d P2_FAULT) -and (DhB $d ALARM_SUM) -and (DhF $d TV2) -eq 0 -and -not (DhB $d P2_RUN) } } 10 0
  DhEach "2a P2 tripped (after $t s): P2_FAULT, ALARM_SUM, P2 off, TV2 0 %" { param($d) $t -ge 0 -and (DhB $d P2_FAULT) -and (DhB $d ALARM_SUM) -and (DhF $d TV2) -eq 0 -and -not (DhB $d P2_RUN) }
  SimSleep 120
  DhEach '2b 120 s later: still 0 %, TE2A falling to room temperature, hot water loop untouched' { param($d) (DhF $d TV2) -eq 0 -and (DhF $d TE2A) -lt 25 -and [Math]::Abs((DhF $d TE1) - 58) -le 0.4 -and (DhB $d P1_RUN) -and -not (DhB $d HEAT_TEMP_ALM) }
  DhCompare 'P2 tripped'
  DhSetB P2_TRIP $false; $t = DhSettle
  DhEach "2c reset: alarm off, P2 runs, TE2A back at its set value after $t s" { param($d) $t -ge 0 -and -not (DhB $d ALARM_SUM) -and -not (DhB $d P2_FAULT) -and (DhB $d P2_RUN) -and (DhAtSp $d) }
  DhCompare 'after P2 reset' }

function DhT3 { 'TEST 3 trip P1: alarm only, TV1 keeps controlling'
  DhHome; $v0 = DhF DH_ST_DB TV1; DhSetB P1_TRIP $true
  $t = SimWait { DhAll { param($d) (DhB $d P1_FAULT) -and (DhB $d ALARM_SUM) -and -not (DhB $d P1_RUN) } } 10 0
  DhEach "3a P1 tripped (after $t s): P1_FAULT, ALARM_SUM, P1 off, TV1 still open, heating untouched" { param($d) $t -ge 0 -and (DhB $d P1_FAULT) -and (DhB $d ALARM_SUM) -and -not (DhB $d P1_RUN) -and (DhF $d TV1) -gt 5 -and (DhB $d P2_RUN) -and (DhF $d TV2) -gt 5 }
  DhSetF SIM_TAP 0.15; $dip = SimWait { DhAll { param($d) (DhF $d TE1) -lt 57 } } 60 0; $t = DhSettle
  DhEach ("3b tapping 0.1 -> 0.15 l/s while tripped: TE1 dipped after $dip s, back at 58 after $t s, TV1 up from {0:F1} %" -f $v0) { param($d) $dip -ge 0 -and $t -ge 0 -and (DhF $d TV1) -gt ($v0 + 5) -and (DhB $d P1_FAULT) -and (DhAtSp $d) }
  DhCompare 'P1 tripped, tapping 0.15'
  DhSetB P1_TRIP $false; SimSleep 3
  DhEach '3c reset: alarm off, P1 runs' { param($d) -not (DhB $d ALARM_SUM) -and -not (DhB $d P1_FAULT) -and (DhB $d P1_RUN) }
  DhSetF SIM_TAP 0.1; [void](DhSettle) }

function DhT4 { 'TEST 4 hot water: tapping 0.1 -> 0.2 l/s'
  DhHome; $v0 = DhF DH_ST_DB TV1; $min = @{}; foreach($d in $DhDb){ $min[$d] = 99.0 }
  DhSetF SIM_TAP 0.2; $t0 = $sim.SystemTime
  while(($sim.SystemTime - $t0).TotalSeconds -lt 40){ foreach($d in $DhDb){ $v = DhF $d TE1; if($v -lt $min[$d]){ $min[$d] = $v } }; Start-Sleep -Milliseconds 20 }
  $t = DhSettle
  DhEach ("4a TE1 fell (lowest {0:F1} / {1:F1} / {2:F1}), back at 58 after 40 + $t s, TV1 from {3:F1} % to about twice" -f $min.DH_ST_DB, $min.DH_FBD_DB, $min.DH_LD_DB, $v0) { param($d)
    $min[$d] -lt 57 -and $min[$d] -gt 45 -and $t -ge 0 -and (DhAtSp $d) -and (DhF $d TV1) -gt ($v0 + 15) -and -not (DhB $d ALARM_SUM) }
  DhCompare 'tapping 0.2'
  DhSetF SIM_TAP 0.1; $t = DhSettle
  DhEach ("4b tapping back to 0.1: TE1 at 58 after $t s, TV1 back near {0:F1} %" -f $v0) { param($d) $t -ge 0 -and (DhAtSp $d) -and [Math]::Abs((DhF $d TV1) - $v0) -lt 4 }
  DhCompare 'tapping 0.1' }

function DhT5 { 'TEST 5 heating: outdoor -5 -> -15 -> +10 (curve 58 / 41 / 20 at -20 / 0 / +20)'
  DhHome; $v0 = DhF DH_ST_DB TV2
  DhSetF SIM_TOUT -15; [void](SimWait { DhAll { param($d) [Math]::Abs((DhF $d HEAT_SP) - 53.75) -lt 0.05 } } 200 2); $t = DhSettle
  DhEach ("5a outdoor -15: set value 53.75, TE2A there after $t s, TV2 above {0:F1} %" -f $v0) { param($d) $t -ge 0 -and [Math]::Abs((DhF $d HEAT_SP) - 53.75) -lt 0.05 -and (DhAtSp $d) -and (DhF $d TV2) -gt ($v0 + 5) -and -not (DhB $d ALARM_SUM) }
  DhCompare 'outdoor -15'
  DhSetF SIM_TOUT 10; [void](SimWait { DhAll { param($d) [Math]::Abs((DhF $d HEAT_SP) - 30.5) -lt 0.05 } } 200 2); $t = DhSettle
  DhEach ("5b outdoor +10: set value 30.50, TE2A there after $t s, TV2 below {0:F1} %" -f $v0) { param($d) $t -ge 0 -and [Math]::Abs((DhF $d HEAT_SP) - 30.5) -lt 0.05 -and (DhAtSp $d) -and (DhF $d TV2) -lt ($v0 - 5) -and (DhB $d P2_RUN) -and -not (DhB $d ALARM_SUM) }
  DhCompare 'outdoor +10' }

function DhT6 { 'TEST 6 outdoor sensor out of range: fault, fallback value in use'
  DhHome; DhSetF SIM_TOUT 60
  $t = SimWait { DhAll { param($d) (DhB $d TE2B_FAULT) -and (DhB $d ALARM_SUM) } } 10 0
  [void](SimWait { DhAll { param($d) [Math]::Abs((DhF $d TE2B_F)) -lt 0.02 } } 200 2); $t2 = DhSettle
  DhEach "6a TE2B 60 (above +50): TE2B_FAULT and ALARM_SUM after $t s, filtered value at the fallback 0.0, set value 41.00, loop settled" { param($d)
    $t -ge 0 -and $t2 -ge 0 -and (DhB $d TE2B_FAULT) -and (DhB $d ALARM_SUM) -and [Math]::Abs((DhF $d TE2B_F)) -lt 0.02 -and [Math]::Abs((DhF $d HEAT_SP) - 41) -lt 0.05 -and (DhAtSp $d) -and (DhB $d P2_RUN) }
  DhCompare 'sensor fault high'
  DhSetF TOUT_FALLBACK -10; DhSetF SIM_TOUT -50; [void](SimWait { DhAll { param($d) [Math]::Abs((DhF $d TE2B_F) + 10) -lt 0.02 } } 200 2)
  DhEach '6b TE2B -50 (below -45), fallback set to -10: fault, filtered value -10.0, set value 49.50' { param($d) (DhB $d TE2B_FAULT) -and (DhB $d ALARM_SUM) -and [Math]::Abs((DhF $d TE2B_F) + 10) -lt 0.02 -and [Math]::Abs((DhF $d HEAT_SP) - 49.5) -lt 0.05 }
  DhSetF TOUT_FALLBACK 0; DhSetF SIM_TOUT -5; SimSleep 2
  DhEach '6c back in range (-5): fault and alarm off at once' { param($d) -not (DhB $d TE2B_FAULT) -and -not (DhB $d ALARM_SUM) -and (DhF $d TE2B) -eq -5 }
  [void](DhSettle) }

function DhT7 { 'TEST 7 summer stop (delay set to 30 s for the test; limits 18 / 16)'
  DhHome; DhSetF SUM_DLY 30; DhSetF SIM_TOUT 19
  [void](SimWait { DhAll { param($d) (DhF $d TE2B_F) -gt 18 } } 200 0); SimSleep 15
  DhEach '7a 15 s above 18: not yet in summer stop' { param($d) -not (DhB $d SUMMER) -and (DhB $d P2_RUN) }
  $t = SimWait { DhAll { param($d) (DhB $d SUMMER) } } 60 0
  DhEach "7b summer stop $t s later (30 s after passing 18): P2 off, TV2 0 %, no alarm" { param($d) $t -ge 8 -and $t -le 22 -and (DhB $d SUMMER) -and -not (DhB $d P2_RUN) -and (DhF $d TV2) -eq 0 -and -not (DhB $d ALARM_SUM) }
  DhSetF SIM_TOUT 17; [void](SimWait { DhAll { param($d) (DhF $d TE2B_F) -lt 17.2 } } 200 0); SimSleep 10
  DhEach '7c outdoor 17 (between the limits): summer stop holds' { param($d) (DhB $d SUMMER) -and -not (DhB $d P2_RUN) }
  DhSetF SIM_TOUT 15; $t = SimWait { DhAll { param($d) -not (DhB $d SUMMER) -and (DhB $d P2_RUN) } } 200 0
  DhEach "7d outdoor 15: heating resumes below 16 (after $t s of filter), P2 runs" { param($d) $t -ge 0 -and -not (DhB $d SUMMER) -and (DhB $d P2_RUN) }
  DhSetF SUM_DLY 3600; DhSetF SIM_TOUT -5; [void](DhSettle) }

function DhT8 { 'TEST 8 temperature alarm with delay, enables, outdoor filter at its default 900 s'
  DhHome; DhSetF DHW_ALM_DLY 20; DhSetF DHW_HI_LIM 55; SimSleep 10
  DhEach '8a TE1 above the high limit (set to 55) for 10 s: no alarm yet' { param($d) -not (DhB $d DHW_TEMP_ALM) }
  $t = SimWait { DhAll { param($d) (DhB $d DHW_TEMP_ALM) -and (DhB $d ALARM_SUM) } } 60 0
  DhEach "8b DHW_TEMP_ALM and ALARM_SUM $t s later (delay 20 s)" { param($d) $t -ge 5 -and $t -le 14 -and (DhB $d DHW_TEMP_ALM) -and (DhB $d ALARM_SUM) }
  DhSetF DHW_HI_LIM 65; DhSetF DHW_ALM_DLY 300; SimSleep 2
  DhEach '8c limit back to 65: alarm off (no latch)' { param($d) -not (DhB $d DHW_TEMP_ALM) -and -not (DhB $d ALARM_SUM) }
  DhSetB DHW_ENABLE $false; DhSetB HEAT_ENABLE $false; SimSleep 3
  DhEach '8d DHW_ENABLE and HEAT_ENABLE off: pumps off, valves 0 %' { param($d) -not (DhB $d P1_RUN) -and -not (DhB $d P2_RUN) -and (DhF $d TV1) -eq 0 -and (DhF $d TV2) -eq 0 }
  DhSetB DHW_ENABLE $true; DhSetB HEAT_ENABLE $true; [void](DhSettle)
  DhSetF TOUT_FILT_T 900; SimSleep 2; DhSetF SIM_TOUT 5; SimSleep 90
  DhEach '8e filter 900 s: 90 s after a step -5 -> +5 the filtered value is near -4.05 (10 * (1 - exp(-0.1)) = 0.95 up)' { param($d) [Math]::Abs((DhF $d TE2B_F) + 4.05) -lt 0.15 }
  DhCompare 'filter 900 s'
  DhSetF TOUT_FILT_T 10; DhSetF SIM_TOUT -5; [void](SimWait { DhAll { param($d) [Math]::Abs((DhF $d TE2B_F) + 5) -lt 0.01 } } 300 2); DhSetF TOUT_FILT_T 900; [void](DhSettle)
  DhEach '8f left as found: outdoor -5, tapping 0.1, filter 900 s, settled, no alarm' { param($d) (DhAtSp $d) -and -not (DhB $d ALARM_SUM) }
  DhCompare 'end' }

# one controller gets the wrong samples, the two others are its twins: they must be together again at once, for the 10 s only after the fault
function DhT9 { 'TEST 9 TE1 / TE2A reads 200 degC for one call, 2 s, 10 s in one controller, the others without'
  DhHome; $w = @{ 1 = 'TE1', 'TV1'; 2 = 'TE2A', 'TV2' }; $k = 0
  foreach($s in 1, 2){ foreach($c in @(0.0001, 'one call'), @(2.0, '2 s'), @(10.0, '10 s')){
    $d = $DhDb[$k % 3]; $o = $DhDb[($k + 1) % 3]; $k++; [void](DhSettle); $te, $tv = $w[$s]; $v0 = DhF $o $tv; $sim.WriteFloat("$d.plant.bad$s", [single]$c[0]); $m = 0.0; $f = $false; $t0 = $sim.SystemTime
    while(($sim.SystemTime - $t0).TotalSeconds -lt 60){ $m = [Math]::Max($m, [Math]::Abs((DhF $d $tv) - (DhF $o $tv))); if(DhB $d "${te}_FAULT"){ $f = $true } }
    $t = "9 $te of $d wrong for $($c[1]): $tv ($([Math]::Round($v0, 1)) %) at most $([Math]::Round($m, 2)) % beside $o, fault seen $f"
    if($c[0] -lt 5){ DhOne "$t (at most 1 %, no fault)" ($v0 -gt 5 -and $m -le 1 -and -not $f) } else { DhOne "$t (fault after 5 s, valve closed)" ($f -and $m -ge $v0 - 2) } } }
  $t = DhSettle; DhEach "9 good again, settled after $t s, no alarm" { param($d) (DhAtSp $d) -and -not (DhB $d ALARM_SUM) } }

# the outdoor filter of one controller starts anew while the outdoor value is 30 K wrong; the value is right again as soon as the writes allow
function DhT10 { 'TEST 10 first outdoor value 30 K too high / too low, outdoor filter 900 s'
  DhHome; DhSetF TOUT_FILT_T 900; $k = 0
  foreach($e in 30, -30, 30){ $d = $DhDb[$k]; $o = $DhDb[($k + 1) % 3]; $k++
    $sim.WriteFloat("$d.SIM_TOUT", [single](-5 + $e)); SimSleep 1; $t0 = $sim.SystemTime
    $sim.WriteBool("$d.filt.started", $false); $sim.WriteFloat("$d.SIM_TOUT", [single]-5); $w = ($sim.SystemTime - $t0).TotalSeconds
    SimSleep 60; $m = [Math]::Abs((DhF $d TE2B_F) - (DhF $o TE2B_F)); $most = [Math]::Abs($e) * ($w + 0.05) / 60 + 0.05
    DhOne ("10 $d, first value $e K wrong for at most {0:F2} s: 60 s later the filtered value {1:F3} K beside $o (at most {2:F3}; the first value kept: about 28)" -f $w, $m, $most) ($w -lt 5 -and $m -le $most) }
  DhSetF TOUT_FILT_T 10; [void](DhSettle) }

function DhT11 { 'TEST 11 P2 trip shorter than 1 s in one controller, the others without; then 3 s'
  DhHome
  foreach($k in 0, 1, 2){ $d = $DhDb[$k]; $o = $DhDb[($k + 1) % 3]
    foreach($n in 1..5){ [void](DhSettle); $v0 = DhF $o TV2; $t0 = $sim.SystemTime; $sim.WriteBool("$d.P2_TRIP", $true); $off = $false
      while(($sim.SystemTime - $t0).TotalSeconds -lt 0.3){ if((DhB $d P2_FAULT) -and (DhB $d ALARM_SUM) -and -not (DhB $d P2_RUN)){ $off = $true } }
      $sim.WriteBool("$d.P2_TRIP", $false); $w = ($sim.SystemTime - $t0).TotalSeconds; $m = 0.0; if($w -lt 0.9){ break } }
    while(($sim.SystemTime - $t0).TotalSeconds -lt 120){ $m = [Math]::Max($m, [Math]::Abs((DhF $d TV2) - (DhF $o TV2))) }
    DhOne ("11a $d, trip for at most {0:F2} s: pump off and alarm meanwhile $off, TV2 ({1:F1} %) at most {2:F2} % beside $o (4)" -f $w, $v0, $m) ($w -lt 0.9 -and $off -and $v0 -gt 5 -and $m -le 4) }
  DhSetB P2_TRIP $true; SimSleep 3
  DhEach '11b trip for 3 s: pump off, alarm, TV2 0 %' { param($d) (DhB $d P2_FAULT) -and -not (DhB $d P2_RUN) -and (DhF $d TV2) -eq 0 }
  DhSetB P2_TRIP $false; $t = DhSettle; DhEach "11c reset: settled after $t s, no alarm" { param($d) $t -ge 0 -and -not (DhB $d ALARM_SUM) } }

function DhT12 { 'TEST 12 outdoor sensor delivers no number'
  DhHome; DhSetF SIM_TOUT ([double]::NaN); $t = SimWait { DhAll { param($d) (DhB $d TE2B_FAULT) -and (DhB $d ALARM_SUM) } } 10 0
  [void](SimWait { DhAll { param($d) [Math]::Abs((DhF $d TE2B_F)) -lt 0.02 } } 200 2)
  $t2 = DhSettle
  DhEach "12a no number: fault and alarm after $t s, the fallback 0 in use, set value 41.00, loop settled" { param($d) $t -ge 0 -and $t2 -ge 0 -and (DhAtSp $d) -and (DhB $d TE2B_FAULT) -and [Math]::Abs((DhF $d TE2B_F)) -lt 0.02 -and [Math]::Abs((DhF $d HEAT_SP) - 41) -lt 0.05 }
  DhSetF SIM_TOUT -5; SimSleep 2; DhEach '12b a number again: fault and alarm off' { param($d) -not (DhB $d TE2B_FAULT) -and -not (DhB $d ALARM_SUM) }; [void](DhSettle) }

function DhT13 { 'TEST 13 P2 trip contact bouncing, 0.5 s on, 0.5 s off for 60 s, in all three controllers'
  DhHome; $set = DhSettle; SimSleep 65; $f = $sim.ScaleFactor; $sim.ScaleFactor = 2            # the contact is made by this script: slower time, steadier bounces
  $on = 0.0; $n = 0; $hi = @{}; $lo = @{}; $first = @{}; $shut = @{}; foreach($d in $DhDb){ $hi[$d] = 0.0; $lo[$d] = 0.0; $first[$d] = 100.0; $shut[$d] = 0 }
  $t0 = $sim.SystemTime
  while(($sim.SystemTime - $t0).TotalSeconds -lt 60){ $n++
    $a = $sim.SystemTime; DhSetB P2_TRIP $true; while(($sim.SystemTime - $a).TotalSeconds -lt 0.45){ foreach($d in $DhDb){ $v = DhF $d TV2; if($n -eq 1){ $first[$d] = [Math]::Min($first[$d], $v) } elseif($v -eq 0){ $shut[$d] = $n } } }
    DhSetB P2_TRIP $false; $on = [Math]::Max($on, ($sim.SystemTime - $a).TotalSeconds)
    $a = $sim.SystemTime; while(($sim.SystemTime - $a).TotalSeconds -lt 0.45){ foreach($d in $DhDb){ $lo[$d] = [Math]::Max($lo[$d], (DhF $d HEAT_SP) - (DhF $d TE2A)) } } }
  $t1 = $sim.SystemTime; $sim.ScaleFactor = $f
  while(($sim.SystemTime - $t1).TotalSeconds -lt 1200){ foreach($d in $DhDb){ $e = (DhF $d TE2A) - (DhF $d HEAT_SP); $hi[$d] = [Math]::Max($hi[$d], $e); $lo[$d] = [Math]::Max($lo[$d], -$e) } }
  DhOne "13a settled before, $n trips, the longest $('{0:F2}' -f $on) s (under 1 s)" ($set -ge 0 -and $n -ge 40 -and $on -lt 0.95)
  DhEach '13b the first trip is bridged (TV2 stays above 5 %), a later one shuts TV2' { param($d) $first[$d] -gt 5 -and $shut[$d] -gt 1 }
  foreach($d in $DhDb){ DhOne ("13c ${d}: highest above the set value {0:F2} K (0.35), lowest below it {1:F2} K (14)" -f $hi[$d], $lo[$d]) ($hi[$d] -le 0.35 -and $lo[$d] -le 14) }
  DhEach '13d back at the set value, no alarm' { param($d) (DhAtSp $d) -and -not (DhB $d ALARM_SUM) } }

function DhResult { "RESULT: $($DhN - $DhBad) of $DhN checks passed" }
'test functions defined; CPU ' + $sim.OperatingState + ', time scale ' + $sim.ScaleFactor
