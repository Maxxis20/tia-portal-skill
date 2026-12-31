# Tests of AHU01 on the simulated CPU, on the CPU's clock. Copy to the machine, then (at sim-speed 20):
#   tia.sh sim ". 'C:\<folder>\ahu_test.ps1'"          defines the functions (the host keeps them)
#   tia.sh sim 'AhuT0'  ...  tia.sh sim 'AhuT13'        one test per command (AhuT6b after AhuT6), each about two minutes or less
#   tia.sh sim 'AhuEnd'                                 the unit back in Auto, the result line
$sim.UpdateTagList()
function AhB([string]$k){ [bool]$sim.ReadBool("AHU.$k") }
function AhI([string]$k){ [int]$sim.ReadInt16("AHU.$k") }
function AhF([string]$k){ [Math]::Round([double]$sim.ReadFloat("AHU.$k"), 2) }
function AhSetB([string]$k, $v){ $sim.WriteBool("AHU.$k", [bool]$v) }
function AhSetI([string]$k, [int]$v){ $sim.WriteInt16("AHU.$k", [int16]$v) }
function AhSetF([string]$k, [double]$v){ $sim.WriteFloat("AHU.$k", [single]$v) }
function AhLine { 'step {0} unit {1} trip {2} alarm {3}/{4} | TE2 {5:N2} sp {6:N2} PE1 {7:N0} PE2 {8:N0} | TF {9:N0} PF {10:N0} SC3 {11:N0} TV1 {12:N1} TV2 {13:N1} P1 {14}' -f (AhI SQ_STEP), (AhI UNIT_ST), (AhB TRIP), (AhB SQ_ALARM), (AhI AL_STEP), (AhF TE2), (AhF ACTIVE_SP), (AhF PE1), (AhF PE2), (AhF SF_SPD), (AhF EF_SPD), (AhF RO_SPD), (AhF TV1_POS), (AhF TV2_POS), (AhB P1_CMD) }
function AhCheck([string]$what, [bool]$ok){ $global:AhN++; if(-not $ok){ $global:AhBad++ }; $(if($ok){ 'PASS ' } else { 'FAIL ' }) + $what + ' | ' + (AhLine) }
function AhStep([int]$n, [double]$secs = 60){ SimWait { (AhI SQ_STEP) -eq $n } $secs 0 }
function AhReset { AhSetB RESET_CMD $true; SimSleep 1 }
$global:AhInj = 'INJ_FREEZE','INJ_FIRE','INJ_ESTOP','INJ_P1','INJ_SF','INJ_EF','INJ_FILTER','INJ_ROTOR','INJ_FZ01','HN_PRES','HN_TEMP'
$global:AhDev = 'SF','EF','RO','P1','TV1','TV2','FZ1','FZ2'
function AhClean {                     # no injection, limits and set values as built, every device in Auto
  $AhInj | % { AhSetB $_ $false }; $AhDev | % { AhSetI ($_ + '_MODE') 2 }
  AhSetF FIRE_T_SUP 50; AhSetF FIRE_T_EXT 50; AhSetF FREEZE_SP 6; AhSetF SP_Y1 21.5; AhSetF SP_Y2 16; AhSetF FF 1
  AhSetI SEASON_SEL 1; AhSetF DT_LOAD 0 }
function AhHome([double]$tout = 0) {    # unit off and at rest, nothing latched
  AhClean; AhSetF TOUT $tout; AhSetI AOM 0
  if((AhB C_FRZ)){ [void](SimWait { -not (AhB C_FRZ) } 1500 0) }
  AhReset; [void](SimWait { (AhI SQ_STEP) -eq 0 -and -not (AhB TRIP) -and -not (AhB SQ_ALARM) } 200 0); AhReset }
function AhRun([double]$secs = 600) {   # Manual run, wait for the run step; returns the CPU seconds it took
  AhSetI AOM 1; AhStep 6 $secs }
function AhRunning([double]$tout = 0) { # make sure the unit is in its run step with nothing latched
  if((AhI SQ_STEP) -ne 6 -or (AhB TRIP) -or (AhB SQ_ALARM) -or (AhI N_MAN) -gt 0){ AhHome $tout; [void](AhRun) } else { AhClean; AhSetF TOUT $tout } }
if($null -eq $global:AhN){ $global:AhN = 0; $global:AhBad = 0 }
function AhuZero { $global:AhN = 0; $global:AhBad = 0; 'counters cleared' }

function AhuT0 { 'TEST 0 at rest'
  AhHome 0
  AhCheck '0a unit off: step 0, no trip, no alarm' ((AhI SQ_STEP) -eq 0 -and -not (AhB TRIP) -and -not (AhB SQ_ALARM) -and (AhI UNIT_ST) -eq 0)
  AhCheck ('0b dampers closed, fans and rotor off: FZ01 {0} % FZ02 {1} %' -f (AhF FZ1_POS), (AhF FZ2_POS)) ((AhB FZ1_CLS) -and (AhB FZ2_CLS) -and -not (AhB SF_CMD) -and -not (AhB EF_CMD) -and -not (AhB RO_CMD))
  AhCheck ('0c outdoor 0 degC: pump P1 on, return water TE1 {0} kept above 10' -f (AhF TE1)) ((AhB P1_CMD) -and (AhF TE1) -gt 10) }

function AhuT1 { 'TEST 1 start in Manual run at outdoor 0 degC (pre-heat), through all steps'
  AhHome 0; AhSetI AOM 1
  $a = AhStep 1 5;    AhCheck "1a step 1 DAMPERS after $a s, pre-heat wanted, TV1 loaded" ($a -ge 0 -and (AhB PH_NEED) -and (AhB FZ1_CMD) -and (AhF TV1_POS) -ge 74)
  $b = AhStep 2 70;   AhCheck "1b step 2 EXTRACT FAN after $(AhF ST_D1) s in step 1 (stroke 30 s, open at 98 %: 29.4 s)" ((AhF ST_D1) -ge 29.3 -and (AhF ST_D1) -le 31 -and (AhB FZ1_OPN) -and (AhB FZ2_OPN))
  $c = AhStep 3 30;   AhCheck "1c step 3 SUPPLY FAN after $(AhF ST_D2) s in step 2, PF01 running" ((AhF ST_D2) -ge 3 -and (AhF ST_D2) -le 20 -and (AhI EF_ST) -eq 1)
  $d = AhStep 4 30;   AhCheck "1d step 4 PRESSURE UP after $(AhF ST_D3) s in step 3, TF01 running" ((AhF ST_D3) -ge 3 -and (AhF ST_D3) -le 20 -and (AhI SF_ST) -eq 1)
  $e = AhStep 5 130;  AhCheck "1e step 5 PRE-HEAT after $(AhF ST_D4) s in step 4, both pressures within 20 %" ((AhF ST_D4) -ge 5 -and (AhF ST_D4) -le 120 -and (AhB R_PE1_OK) -and (AhB R_PE2_OK))
  $f = AhStep 6 310;  AhCheck "1f step 6 RUN after $(AhF ST_D5) s in step 5, TE2 at set value - 2 K or above, pump running" ((AhF ST_D5) -ge 3 -and (AhB R_TE2_WARM) -and (AhI P1_ST) -eq 1)
  $g = SimWait { [Math]::Abs((AhF PE1) - 80) -lt 4 -and [Math]::Abs((AhF PE2) - 60) -lt 3 } 600 20
  AhCheck "1g duct pressures at 80 / 60 Pa after $g s more" ($g -ge 0 -and (AhI UNIT_ST) -eq 2)
  AhCheck ('1h no alarm of class A or B: A {0} B {1}' -f (AhI N_A), (AhI N_B)) ((AhI N_A) -eq 0 -and (AhI N_B) -eq 0) }

function AhuT2 { 'TEST 2 orderly stop'
  AhRunning 0; AhSetI AOM 0
  $a = AhStep 7 5;   AhCheck "2a step 7 FANS OFF after $a s, fan commands off, dampers stay open" ($a -ge 0 -and -not (AhB SF_CMD) -and -not (AhB EF_CMD) -and (AhB FZ1_CMD))
  $b = AhStep 8 45;  AhCheck "2b step 8 RUN-ON after $(AhF ST_D7) s in step 7, both fans at standstill" ((AhF ST_D7) -ge 2 -and -not (AhB SF_FDB) -and -not (AhB EF_FDB) -and (AhB FZ1_CMD))
  $c = SimWait { -not (AhB FZ1_CMD) } 30 0
  AhCheck "2c dampers commanded closed $c s later (run-on 10 s)" ($c -ge 7 -and $c -le 13)
  $d = AhStep 0 60;  AhCheck "2d step 0 after $(AhF ST_D8) s in step 8 (run-on 10 s + stroke 30 s), dampers closed, rotor and TV2 off" ($d -ge 0 -and (AhF ST_D8) -ge 39 -and (AhF ST_D8) -le 43 -and (AhB FZ1_CLS) -and (AhB FZ2_CLS) -and -not (AhB RO_CMD) -and (AhF TV2_POS) -lt 0.1)
  AhCheck '2e at rest the return water control keeps the pump on (outdoor 0)' ((AhB P1_CMD) -and (AhI UNIT_ST) -eq 0) }

function AhuT3 { 'TEST 3 Auto: time program from the CPU clock'
  AhHome 0; $h = AhI CLK_H
  AhSetI SCH_START $h; AhSetI SCH_STOP $h; AhSetI AOM 2; SimSleep 3
  AhCheck "3a clock hour $h, window $h - $h (empty): no demand, step 0" (-not (AhB SCHED_ON) -and -not (AhB DEMAND) -and (AhI SQ_STEP) -eq 0)
  AhSetI SCH_STOP ($h + 1); $a = AhStep 1 5
  AhCheck "3b window $h - $($h + 1): demand, the chain starts after $a s" ($a -ge 0 -and (AhB SCHED_ON) -and (AhB DEMAND))
  [void](AhStep 3 80)
  AhSetI SCH_START ($h + 2); AhSetI SCH_STOP $h; $b = AhStep 7 5          # + 2: the hour can end during the test, the window must not begin then
  AhCheck "3c window $($h + 2) - $h (over midnight, not now) during the start: step 7 after $b s" ($b -ge 0 -and -not (AhB SCHED_ON))
  $c = AhStep 0 120; AhCheck "3d stopped in order $c s later" ($c -ge 0 -and (AhB FZ1_CLS))
  AhSetI SCH_START 6; AhSetI SCH_STOP 22; AhSetI AOM 0 }

function AhuT4 { 'TEST 4 temperature sequence, heating side: outdoor -5 degC'
  AhRunning -5; AhSetF TOUT -5
  $a = SimWait { [Math]::Abs((AhF TE2) - (AhF ACTIVE_SP)) -lt 0.5 -and (AhI TSTAGE) -eq 3 } 2400 120
  AhCheck ("4a TE2 within 0.5 K of the set value for 120 s after $a s; heating coil in control, rotor held at 100 %: TE3 {0} TE4 {1} TE1 {2}" -f (AhF TE3), (AhF TE4), (AhF TE1)) ($a -ge 0 -and (AhF RO_SPD) -ge 99 -and (AhF TV1_POS) -gt 5 -and (AhB ST_HC))
  AhCheck ('4b heat recovery efficiency {0} % (model: 61.6)' -f (AhF HRU_EFF)) ([Math]::Abs((AhF HRU_EFF) - 61.6) -lt 3) }

function AhuT5 { 'TEST 5 set value up by 2 K (both ends of the curve)'
  AhRunning -5; $sp0 = AhF ACTIVE_SP; $tv0 = AhF TV1_POS
  AhSetF SP_Y1 23.5; AhSetF SP_Y2 18; SimSleep 2; $sp1 = AhF ACTIVE_SP
  AhCheck "5a set value $sp0 -> $sp1" ($sp1 - $sp0 -gt 1.5)
  $a = SimWait { [Math]::Abs((AhF TE2) - (AhF ACTIVE_SP)) -lt 0.5 } 2400 120
  AhCheck "5b TE2 follows: within 0.5 K for 120 s after $a s; TV1 $tv0 -> $(AhF TV1_POS) %" ($a -ge 0 -and (AhF TV1_POS) -gt $tv0 + 2)
  AhSetF SP_Y1 21.5; AhSetF SP_Y2 16 }

function AhuT6 { 'TEST 6 outdoor -5 -> +18 degC: the heating coil hands back to the rotor'
  AhRunning -5; AhSetF HRU_HOLD_T 0
  $p = SimWait { (AhI TSTAGE) -eq 3 -and [Math]::Abs((AhF TE2) - (AhF ACTIVE_SP)) -lt 0.5 } 1500 30
  AhCheck "6a start: heating coil in control at -5 degC, TV1 $(AhF TV1_POS) % (waited $p s)" ($p -ge 0 -and (AhF TV1_POS) -gt 5)
  AhSetF TOUT 18
  $a = SimWait { (AhI TSTAGE) -eq 1 } 1300 5
  AhCheck "6b rotor stage in control after $a s (coil at 0 % for 30 s first), heating stage off" ($a -ge 0 -and -not (AhB ST_HC) -and (AhB HRU_ACT) -and (AhF TV1_SEQ) -lt 0.1) }
function AhuT6b {
  $b = SimWait { [Math]::Abs((AhF TE2) - (AhF ACTIVE_SP)) -lt 0.25 -and (AhI TSTAGE) -eq 1 } 2400 300
  AhCheck ("6c TE2 within 0.25 K for 300 s after $b s more; the rotor modulates: {0} % (no recovery below 17.5 %), TE6 {1} TE3 {2}" -f (AhF RO_SPD), (AhF TE6), (AhF TE3)) ($b -ge 0 -and (AhF RO_SPD) -gt 17.5 -and (AhF RO_SPD) -lt 60 -and (AhF TE3) -gt (AhF TE6) + 0.3) }

function AhuT7 { 'TEST 7 cooling season, outdoor +28 degC'
  AhRunning 18; AhSetI SEASON_SEL 2; AhSetF TOUT 28
  $a = SimWait { (AhB COOL_SIDE) } 1200 0
  AhCheck "7a cooling side after $a s (TE2 above set value + 0.5 K for 30 s)" ($a -ge 0 -and (AhB SEASON))
  $b = SimWait { (AhI TSTAGE) -eq 5 -and [Math]::Abs((AhF TE2) - (AhF ACTIVE_SP)) -lt 0.5 } 1400 120
  AhCheck ("7b cooling coil in control, TE2 within 0.5 K for 120 s after $b s more; cooling recovery {0} (TE7 {1}), heating valve {2} %" -f (AhB ROT_COOLS), (AhF TE7), (AhF TV1_POS)) ($b -ge 0 -and (AhF TV2_POS) -gt 1 -and (AhF TV1_POS) -lt 0.5)
  AhSetI SEASON_SEL 1; AhSetF TOUT 0 }

function AhTrip([string]$id, [string]$what, [scriptblock]$on, [scriptblock]$off, [string]$latch, [double]$secs = 20) {
  AhRunning 0
  & $on; $a = SimWait { AhB TRIP } $secs 0; $z = SimWait { (AhI SQ_STEP) -eq 0 -and -not (AhB SF_CMD) -and -not (AhB FZ1_CMD) } 5 0.5
  AhCheck "$id $what`: trip after $a s, latch $latch, step 0 within $z s (reading every 1 s), fans off, dampers and TV2 commanded closed" ($a -ge 0 -and $z -ge 0 -and $z -le 3 -and (AhB $latch) -and (AhI SQ_STEP) -eq 0 -and (AhI UNIT_ST) -eq 4 -and -not (AhB SF_CMD) -and -not (AhB EF_CMD) -and -not (AhB FZ1_CMD) -and -not (AhB FZ2_CMD) -and (AhF TV2_POS) -lt 0.1 -and (AhI N_A) -ge 1)
  AhReset; AhCheck "$id reset with the cause present: still latched" ((AhB $latch) -and (AhB TRIP))
  & $off }

function AhuT8 { 'TEST 8 freeze protection (class A): return water TE1 at or below 6 degC'
  AhTrip '8a' 'freeze injection' { AhSetB INJ_FREEZE $true } { AhSetB INJ_FREEZE $false } 'FRZ_L' 120
  AhCheck ('8b freeze group: heating valve {0} % (interlock), pump on' -f (AhF TV1_POS)) ((AhB FREEZE_GRP) -and (AhF TV1_POS) -ge 99.9 -and (AhB P1_CMD) -and (AhB TV1_ILK) -and (AhB P1_ILK))
  $a = SimWait { -not (AhB C_FRZ) } 1500 0
  AhCheck ("8c cause gone after $a s (TE1 {0}), latch and trip stay" -f (AhF TE1)) ($a -ge 0 -and (AhB FRZ_L) -and (AhB TRIP))
  AhReset; AhCheck '8d reset: latch and trip cleared' (-not (AhB FRZ_L) -and -not (AhB TRIP))
  $b = AhStep 6 600; AhCheck "8e the unit starts again by itself (Manual run): run step after $b s" ($b -ge 0) }

function AhuT9 { 'TEST 9 the other trips of the protection chain (ladder), each from the run step'
  AhTrip '9a' 'fire alarm contact FA01' { AhSetB INJ_FIRE $true } { AhSetB INJ_FIRE $false } 'FIRE_L'
  AhReset; AhCheck '9a reset with the cause gone: cleared' (-not (AhB TRIP))
  AhTrip '9b' 'emergency stop SB01' { AhSetB INJ_ESTOP $true } { AhSetB INJ_ESTOP $false } 'STOP_L'
  AhReset; AhCheck '9b reset with the cause gone: cleared' (-not (AhB TRIP))
  AhTrip '9c' 'heat supply pressure' { AhSetB HN_PRES $true } { AhSetB HN_PRES $false } 'HNP_L'
  AhReset; AhCheck '9c reset with the cause gone: cleared' (-not (AhB TRIP)) }

function AhuT10 { 'TEST 10 more trips'
  AhTrip '10a' 'heat supply temperature' { AhSetB HN_TEMP $true } { AhSetB HN_TEMP $false } 'HNT_L'
  AhReset; AhCheck '10a reset with the cause gone: cleared' (-not (AhB TRIP))
  AhTrip '10b' 'supply air fire temperature (limit set to 15 degC)' { AhSetF FIRE_T_SUP 15 } { AhSetF FIRE_T_SUP 50 } 'SFIRE_L'
  AhReset; AhCheck '10b reset with the cause gone: cleared' (-not (AhB TRIP))
  AhTrip '10c' 'extract air fire temperature (limit set to 15 degC)' { AhSetF FIRE_T_EXT 15 } { AhSetF FIRE_T_EXT 50 } 'EFIRE_L'
  AhReset; AhCheck '10c reset with the cause gone: cleared' (-not (AhB TRIP))
  AhTrip '10d' 'pump P1 gives no feedback (motor module fault after 15 s)' { AhSetB INJ_P1 $true } { AhSetB INJ_P1 $false } 'P1_L' 40
  AhCheck '10d pump fault: freeze group, pump forced on by the interlock, heating valve 100 %' ((AhB FREEZE_GRP) -and (AhB P1_CMD) -and (AhF TV1_POS) -ge 99.9 -and (AhB P1_ILK))
  AhReset; AhCheck '10d reset with the cause gone: cleared' (-not (AhB TRIP) -and -not (AhB P1_FLT)) }

function AhuT11 { 'TEST 11 a requirement not met in its time (class B): orderly stop, held until Reset'
  AhHome 0; AhSetB INJ_FZ01 $true; AhSetI AOM 1; [void](AhStep 1 5)
  $a = SimWait { AhB SQ_ALARM } 90 0
  AhCheck "11a damper FZ01 stuck: alarm of the chain $(AhF AL_T) s into step 1 (supervision 60 s)" ($a -ge 0 -and (AhF AL_T) -ge 60 -and (AhF AL_T) -le 62 -and (AhI AL_STEP) -eq 1 -and (AhB FZ1_FLT))
  $b = AhStep 0 150
  AhCheck "11b the chain left over its Abort branch and stopped in order after $b s; unit 'stopped by an alarm', no restart" ($b -ge 0 -and (AhI UNIT_ST) -eq 5 -and (AhB DEMAND) -and -not (AhB SQ_FLT))
  SimSleep 10; AhCheck '11c still at rest 10 s later' ((AhI SQ_STEP) -eq 0 -and (AhB AL16))
  AhSetB INJ_FZ01 $false; AhReset; $c = AhStep 1 5
  AhCheck "11d injection off, Reset: the chain starts again after $c s" ($c -ge 0 -and -not (AhB SQ_ALARM) -and -not (AhB FZ1_FLT))
  AhSetB INJ_SF $true; [void](AhStep 3 80)
  $d = SimWait { AhB SQ_ALARM } 40 0
  AhCheck "11e no supply fan feedback: alarm $(AhF AL_T) s into step 3, with the fan module's fault (15 s), before the supervision (20 s)" ($d -ge 0 -and (AhF AL_T) -ge 13 -and (AhF AL_T) -le 18 -and (AhI AL_STEP) -eq 3 -and (AhB SF_FLT))
  $e = AhStep 0 150; AhCheck "11f stopped in order after $e s" ($e -ge 0 -and (AhB FZ1_CLS))
  AhSetB INJ_SF $false; AhReset; $f = AhStep 6 600
  AhCheck "11g Reset: run step after $f s" ($f -ge 0)
  AhSetB INJ_EF $true; $g = SimWait { AhB EF_FLT } 30 0; $h = SimWait { AhB SQ_ALARM } 20 0
  AhCheck "11h extract fan feedback lost in the run step: fan fault after $g s (15), the unit's alarm $h s later (with it), from step 6" ($g -ge 12 -and $g -le 18 -and $h -ge 0 -and $h -le 2 -and (AhI AL_STEP) -eq 6)
  $i = AhStep 0 150; AhCheck "11i stopped in order after $i s" ($i -ge 0)
  AhSetB INJ_EF $false; AhReset }

function AhuT12 { 'TEST 12 devices in Manual, interlocks over Manual, service alarms'
  AhRunning -5; [void](SimWait { (AhI TSTAGE) -eq 3 -and [Math]::Abs((AhF TE2) - (AhF ACTIVE_SP)) -lt 0.7 } 2400 30)
  $p0 = AhF TV1_POS; AhSetI TV1_MODE 1; SimSleep 1
  AhCheck "12a TV1 to Manual: takes over the position ($p0 -> $(AhF TV1_MPOS) %), one device not in Auto" ([Math]::Abs((AhF TV1_MPOS) - $p0) -lt 1 -and (AhI N_MAN) -eq 1 -and (AhB AL25))
  AhSetF TV1_MPOS 45; SimSleep 300
  AhCheck ("12b manual 45 % for 300 s: valve at {0} %, TE2 {1} runs above the set value {2}, not corrected" -f (AhF TV1_FB), (AhF TE2), (AhF ACTIVE_SP)) ([Math]::Abs((AhF TV1_FB) - 45) -lt 1 -and (AhF TE2) -gt (AhF ACTIVE_SP) + 1)
  AhSetI TV1_MODE 2; SimSleep 0.5; $p1 = AhF TV1_POS
  AhCheck "12c back to Auto: starts from $p1 % (bumpless), then closes" ($p1 -gt 40 -and $p1 -le 45.5)
  $a = SimWait { [Math]::Abs((AhF TE2) - (AhF ACTIVE_SP)) -lt 0.5 } 2400 60
  AhCheck "12d TE2 back within 0.5 K after $a s" ($a -ge 0)
  AhSetB INJ_FILTER $true; $b = SimWait { AhB AL22 } 60 0
  AhCheck ("12e supply filter dirty: PDE3 {0} Pa, service alarm after $b s (delay 30 s; limit from the STL block), class C count {1}, unit keeps running" -f (AhF PDE3), (AhI N_C)) ($b -ge 27 -and $b -le 34 -and (AhI SQ_STEP) -eq 6 -and (AhI N_C) -ge 1)
  AhSetB INJ_FILTER $false
  AhHome 0
  AhSetI SF_MODE 1; SimSleep 1; AhSetB SF_MCMD $true; AhSetF SF_MSPD 50; SimSleep 5     # the mode first: Manual takes over the running state
  AhCheck '12f unit off, TF01 Manual start with closed dampers: the interlock keeps it off' (-not (AhB SF_CMD) -and (AhB SF_ILK) -and (AhF NSF) -lt 1)
  AhSetI FZ1_MODE 1; AhSetI FZ2_MODE 1; SimSleep 1; AhSetB FZ1_MCMD $true; AhSetB FZ2_MCMD $true
  $c = SimWait { (AhB SF_FDB) } 80 0
  AhCheck ("12g both dampers opened in Manual: interlock gone, TF01 runs after $c s at {0} %" -f (AhF SF_SPD)) ($c -ge 0 -and -not (AhB SF_ILK) -and [Math]::Abs((AhF SF_SPD) - 50) -lt 0.1)
  AhSetB INJ_ESTOP $true; SimSleep 2
  AhCheck '12h emergency stop: the trip stops the fan and closes the dampers although they are in Manual' (-not (AhB SF_CMD) -and -not (AhB FZ1_CMD) -and (AhB TRIP))
  AhSetB INJ_ESTOP $false; AhSetB SF_MCMD $false; AhSetB FZ1_MCMD $false; AhSetB FZ2_MCMD $false; AhReset
  AhSetI P1_MODE 1; SimSleep 1; $m = AhB P1_MCMD; AhSetB P1_MCMD $false; SimSleep 2
  AhCheck "12i P1 to Manual took over the running state (manual command $m), Manual stop: off" ($m -and -not (AhB P1_CMD))
  AhSetB HN_PRES $true; SimSleep 1; AhSetB INJ_P1 $true; AhSetB HN_PRES $false; SimSleep 1
  AhSetB INJ_FREEZE $true; $d = SimWait { AhB FRZ_L } 120 0
  AhCheck "12j freeze trip after $d s: the interlock forces P1 on over Manual" ($d -ge 0 -and (AhB P1_CMD) -and (AhB P1_ILK))
  AhHome 0 }

function AhuT13 { 'TEST 13 values from outside that are no number, absurd, or land in the memory of the unit: each written ONCE while the unit runs'
  $nan = [double]::NaN; AhRunning 0
  [void](SimWait { [Math]::Abs((AhF PE1) - 80) -lt 4 -and [Math]::Abs((AhF PE2) - 60) -lt 3 } 600 20)
  foreach($x in $nan, 1E9, -1E9){ $sim.WriteDouble('AHU.tAcc', $x); $n0 = $sim.ReadFloat('AHU.SQ_T'); SimSleep 3
    AhCheck "13a time memory tAcc := ${x}: the unit goes on, time in the step $([Math]::Round($n0,1)) -> $(AhF SQ_T) s" ((AhF SQ_T) -gt $n0 + 1 -and (AhI SQ_STEP) -eq 6) }
  AhSetF FROST_T 1E9; SimSleep 1; $f1 = AhF FROST_T; AhCheck "13b frost time := 1E9: $f1 s left, at most 300" ($f1 -le 300)
  foreach($m in 'fbTV1.TOL','fbTV2.TOL','fbTV1.SUP_T','fbHC.LO','fbHC.HI','fbCOIL.LO','fbCOIL.HI','fbHRU.LO','fbCOOL.HI'){ $v0 = AhF $m; AhSetF $m -1E9; SimSleep 1
    AhCheck "13c input $m := -1E9: back at $v0 with the next call ($(AhF $m))" ((AhF $m) -eq $v0) }
  foreach($r in @(,@('FREEZE_SP',-1E9,3)) + @(,@('FREEZE_SP',$nan,6)) + @(,@('FIRE_T_SUP',1E9,90)) + @(,@('FIRE_T_EXT',$nan,50))){
    AhSetF $r[0] $r[1]; SimSleep 1; $g = AhF ('fbProt.lim.' + $r[0])
    AhCheck "13d $($r[0]) := $($r[1]): the limit checks (FBD) work with $g ($($r[2]))" ($g -eq $r[2] -and -not (AhB TRIP)) }
  AhSetF FREEZE_SP 6; AhSetF FIRE_T_SUP 50; AhSetF FIRE_T_EXT 50
  $p = AhF SP_PE1; AhSetF SP_PE1 $nan; SimSleep 5; $s1 = AhF SF_SPD; AhSetF SP_PE1 $p
  AhCheck "13e duct pressure set value no number for 5 s: fan speed $s1 %, a number inside 20..60" ($s1 -ge 20 -and $s1 -le 60)
  $z = SimWait { [Math]::Abs((AhF PE1) - 80) -lt 4 } 300 20
  AhCheck "13f set value back: PE1 at 80 Pa after $z s" ($z -ge 0)
  $sim.WriteDouble('AHU.fbPlant.lPe1.acc', $nan); SimSleep 5
  AhCheck "13g the lag of a pressure written to no number: PE1 $(AhF PE1) again a number" ((AhF PE1) -ge 0 -and (AhF PE1) -le 200)
  AhSetF TOUT $nan; SimSleep 8; $b = AhB BAD_TE00; $s = AhB SENS_L; $c = AhB FRZ_L; $d = AhB TRIP; AhSetF TOUT 0
  AhCheck "13h outdoor temperature of the model no number for 8 s: TE00 counts as broken ($b), and so does TE2, which the model works out from it: sensor latch $s, no freeze latch ($c), no trip ($d)" ($b -and $s -and -not $c -and -not $d)
  AhHome 0; [void](AhRun); AhCheck '13i Reset: the unit runs again' ((AhI SQ_STEP) -eq 6 -and -not (AhB TRIP)) }

# a temperature sensor out of range is a broken sensor, not frost; a value inside the range below the limit is frost, at once
function AhuT14 { 'TEST 14 TE1 / TE2 out of range (200 degC) for one step and 2 s: nothing; 20 s: sensor fault; 3 degC for one step: freeze latch'
  AhRunning -5; SimSleep 30
  foreach($s in 'TE1', 'TE2'){ $w = "AHU.fbPlant.SBAD_$s"
    foreach($c in @(0.0001, 'one step'), @(2.0, '2 s')){
      $o0 = AhF TV1_POS; $f0 = AhF SF_SPD; $sim.WriteFloat('AHU.fbPlant.SBAD_VAL', [single]200); $sim.WriteFloat($w, [single]$c[0]); $m = 0.0; $bad = $false; $t0 = $sim.SystemTime
      while(($sim.SystemTime - $t0).TotalSeconds -lt 15){ $m = [Math]::Max($m, [Math]::Max([Math]::Abs((AhF TV1_POS) - $o0), [Math]::Abs((AhF SF_SPD) - $f0))); if((AhB "BAD_$s") -or (AhB SENS_L) -or (AhB FRZ_L) -or (AhB TRIP)){ $bad = $true } }
      AhCheck "14a $s wrong for $($c[1]): hook run out ($($sim.ReadFloat($w))), no fault, latch or trip seen (seen: $bad), still in the run step, TV1 and fan at most $([Math]::Round($m, 2)) % moved" ($sim.ReadFloat($w) -le 0 -and -not $bad -and (AhI SQ_STEP) -eq 6 -and $m -le 3) }
    $sim.WriteFloat($w, [single]200); $a = SimWait { AhB SENS_L } 20 0; $al = SimWait { AhB AL20 } 5 0; $z = SimWait { (AhI SQ_STEP) -eq 0 } 100 0; $v = AhF TV1_POS; $p = AhB P1_CMD; $bd = AhB "BAD_$s"
    AhCheck "14b $s wrong for longer: sensor latch after $a s (5), alarm 20 after $al s more, stopped in order after $z s, no freeze latch, no trip; pump on $p, heating valve $v % (TE1: on, 100)" ($a -ge 3 -and $a -le 8 -and $al -ge 0 -and $z -ge 0 -and $bd -and -not (AhB FRZ_L) -and -not (AhB TRIP) -and ($s -eq 'TE2' -or ($p -and $v -ge 99.9)))
    AhReset; AhCheck "14c $s Reset with the sensor still wrong: latch stays" ((AhB SENS_L))
    $sim.WriteFloat($w, [single]0); SimSleep 2; $l = AhB SENS_L; AhReset; $r = AhStep 6 700
    AhCheck "14d $s good again: latch waits for the Reset ($l), then the unit runs after $r s, no alarm 20" ($l -and $r -ge 0 -and -not (AhB AL20))
    $sim.WriteFloat('AHU.fbPlant.SBAD_VAL', [single]3); $sim.WriteFloat($w, [single]0.0001); $a = SimWait { AhB FRZ_L } 3 0
    AhCheck "14e $s reads 3 degC for one step: freeze latch after $a s, trip $(AhB TRIP)" ($a -ge 0 -and (AhB TRIP))
    $sim.WriteFloat('AHU.fbPlant.SBAD_VAL', [single]200); AhReset; [void](AhStep 6 700); SimSleep 30 } }

function AhuT15 { 'TEST 15 the end switch "open" of a damper gone for one step, 0.5 s and 2 s: the fans run on; 4 and 10 s: they stop after 3 s and the unit in order, with an alarm; a damper that is shut stops them'
  AhRunning 0; SimSleep 200
  foreach($d in 'FZ1', 'FZ2'){ $w = "AHU.fbPlant.SBAD_$d"
    foreach($c in @(0.0001, 'one step'), @(0.5, '0.5 s'), @(2.0, '2 s')){
      $f0 = AhF SF_SPD; $e0 = AhF EF_SPD; $p0 = AhF PE1; $n0 = $sim.ReadInt32('AHU.SF_N') + $sim.ReadInt32('AHU.EF_N'); $sim.WriteFloat($w, [single]$c[0]); $m = 0.0; $pm = 0.0; $t0 = $sim.SystemTime
      while(($sim.SystemTime - $t0).TotalSeconds -lt 20){ $m = [Math]::Max($m, [Math]::Max([Math]::Abs((AhF SF_SPD) - $f0), [Math]::Abs((AhF EF_SPD) - $e0))); $pm = [Math]::Max($pm, [Math]::Abs((AhF PE1) - $p0)) }
      $n1 = $sim.ReadInt32('AHU.SF_N') + $sim.ReadInt32('AHU.EF_N')
      AhCheck "15a $d open switch gone for $($c[1]): hook run out ($($sim.ReadFloat($w))), both fans at most $([Math]::Round($m, 2)) % and PE1 $([Math]::Round($pm, 2)) Pa moved in 20 s, no start counted ($($n1 - $n0)), still in the run step" ($sim.ReadFloat($w) -le 0 -and $m -le 1 -and $pm -le 1 -and $n1 -eq $n0 -and (AhI SQ_STEP) -eq 6) }
    foreach($lost in 4, 30){
    $sim.WriteFloat($w, [single]$lost); $a = SimWait { -not (AhB SF_CMD) -and -not (AhB EF_CMD) } 20 0; $al = SimWait { AhB SQ_ALARM } 10 0
    AhCheck "15b $d open switch gone for $(if($lost -eq 4){ '4 s' } else { 'longer' }): both fans off after $a s (3), alarm of the chain $al s later, step of the alarm $(AhI AL_STEP)" ($a -ge 2 -and $a -le 5 -and $al -ge 0 -and $al -le 1.5)
    if($lost -eq 30){ $sim.WriteFloat($w, [single]0) }; $z = SimWait { (AhI SQ_STEP) -eq 0 } 150 0; SimSleep 20; $h = (AhI SQ_STEP) -eq 0; AhReset; $r = AhStep 6 700; SimSleep 200
    AhCheck "15c $d good again: the unit stopped in order after $z s and waits ($h) for the Reset, then it runs after $r s" ($z -ge 0 -and $h -and $r -ge 0) } }
  AhSetI FZ1_MODE 1; SimSleep 1; AhSetB FZ1_MCMD $false; $a = SimWait { -not (AhB SF_CMD) } 5 0
  AhCheck "15d FZ01 closed by hand: supply fan off after $a s, damper at $(AhF FZ1_POS) %" ($a -ge 0 -and $a -le 1.5)
  AhSetI FZ1_MODE 2; [void](SimWait { (AhI SQ_STEP) -eq 0 } 200 0); AhHome 0 }

function AhuT16 { 'TEST 16 the outdoor sensor reads 15 degC when a start is given in the cold: the unit pre-heats all the same; a mild start does not'
  foreach($to in -10, -20){ foreach($c in @(0.0001, 'one step'), @(10.0, '10 s')){
      AhHome $to; SimSleep 5; $sim.WriteFloat('AHU.fbPlant.SBAD_VAL', [single]15); $sim.WriteFloat('AHU.fbPlant.SBAD_TE00', [single]$c[0]); AhSetI AOM 1
      $s1 = SimWait { (AhI SQ_STEP) -eq 5 } 400 0; $lo = AhF TE2; $r = AhStep 6 400; $t0 = $sim.SystemTime
      while(($sim.SystemTime - $t0).TotalSeconds -lt 300){ $lo = [Math]::Min($lo, (AhF TE2)) }
      AhCheck "16a outdoor $to, 15 read for $($c[1]) from the start on: pre-heat step after $s1 s, run after $r s more, supply air not below $lo degC, no freeze latch" ($s1 -ge 0 -and $r -ge 0 -and $lo -ge 15 -and -not (AhB FRZ_L)) } }
  $sim.WriteFloat('AHU.fbPlant.SBAD_VAL', [single]200); AhHome 15; SimSleep 5; AhSetI AOM 1; $p = $false; $t0 = $sim.SystemTime
  while((AhI SQ_STEP) -ne 6 -and ($sim.SystemTime - $t0).TotalSeconds -lt 400){ if((AhB PREHEAT)){ $p = $true } }
  AhCheck "16b outdoor 15: running without pre-heat (seen: $p)" ((AhI SQ_STEP) -eq 6 -and -not $p); AhHome 0 }

function AhuBoot { $sim.Stop(); $t = 0; while("$($sim.OperatingState)" -ne 'Stop' -and $t -lt 100){ Start-Sleep -Milliseconds 100; $t++ }
  $sim.Run(); $t = 0; while("$($sim.OperatingState)" -ne 'Run' -and $t -lt 100){ Start-Sleep -Milliseconds 100; $t++ } }
function AhuT17 { 'TEST 17 the same after a CPU start (STOP, RUN), the unit in automatic season: the first readings of the outdoor sensor are wrong'
  foreach($c in @(-10, 15, 0.0001, 'one step'), @(-10, 15, 10, '10 s'), @(-20, 15, 0.0001, 'one step'), @(-20, 15, 10, '10 s'), @(12, -30, 0.0001, 'one step')){
    AhHome $c[0]; $sim.WriteFloat('AHU.fbPlant.BOOT_S', [single]$c[2]); $sim.WriteFloat('AHU.fbPlant.BOOT_VAL', [single]$c[1]); $sim.WriteBool('AHU.fbPlant.BOOT', $true); SimSleep 1
    AhuBoot; AhSetF TOUT $c[0]; AhSetI SEASON_SEL 0; AhSetI AOM 1; $read = $sim.ReadFloat('AHU.fbPlant.SBAD_VAL'); $used = -not $sim.ReadBool('AHU.fbPlant.BOOT')
    $p = $false; $lo = 99.0; $t0 = $sim.SystemTime
    while(($sim.SystemTime - $t0).TotalSeconds -lt 700){ if((AhI SQ_STEP) -eq 5){ $p = $true }; if((AhI SQ_STEP) -ge 3){ $lo = [Math]::Min($lo, (AhF TE2)) } }
    AhCheck "17 CPU start at outdoor $($c[0]), first reading $read for $($c[3]) (hook used: $used): pre-heat $p, supply air lowest $lo degC from the supply fan on, season cooling $(AhB SEASON), mean $(AhF OT_MEAN), freeze latch $(AhB FRZ_L)" ($used -and $read -eq $c[1] -and $p -eq ($c[0] -lt 9) -and (AhI SQ_STEP) -eq 6 -and -not (AhB FRZ_L) -and ($c[0] -gt 9 -or $lo -ge 15)) }
  AhHome 0 }

function AhuT18 { 'TEST 18 one call or a few with a wrong input that used to cost more: both end switches of a damper, the outdoor sensor at a CPU start in mild weather, the clock of the outdoor mean'
  AhRunning 0; SimSleep 200
  foreach($d in 'FZ1', 'FZ2'){ $f0 = AhF SF_SPD
    $sim.WriteFloat("AHU.fbPlant.SBAD_$d", [single]0.3); $sim.WriteFloat("AHU.fbPlant.SCLS_$d", [single]0.3); $m = 0.0; $t0 = $sim.SystemTime
    while(($sim.SystemTime - $t0).TotalSeconds -lt 20){ $m = [Math]::Max($m, [Math]::Abs((AhF SF_SPD) - $f0)) }
    AhCheck "18a $d for 0.3 s closed and not open (hooks run out: $($sim.ReadFloat("AHU.fbPlant.SBAD_$d") -le 0 -and $sim.ReadFloat("AHU.fbPlant.SCLS_$d") -le 0)): supply fan at most $([Math]::Round($m, 2)) % moved in 20 s, no alarm, still in the run step" ($m -le 1 -and -not (AhB SQ_ALARM) -and (AhI SQ_STEP) -eq 6)
    if((AhB SQ_ALARM)){ [void](SimWait { (AhI SQ_STEP) -eq 0 } 150 0); AhReset; [void](AhStep 6 700); SimSleep 200 } }
  foreach($c in @(12, 200, 2, '2 s'), @(12, -30, 2, '2 s'), @(15, 200, 0.15, '2 steps'), @(10, 25, 0.0001, 'one step'), @(10, 0, 0.35, 'a few steps'), @(9.8, -30, 2, '2 s')){
    AhHome $c[0]; $sim.WriteFloat('AHU.fbPlant.BOOT_S', [single]$c[2]); $sim.WriteFloat('AHU.fbPlant.BOOT_VAL', [single]$c[1]); $sim.WriteBool('AHU.fbPlant.BOOT', $true); SimSleep 1
    AhuBoot; AhSetF TOUT $c[0]; AhSetI SEASON_SEL 0; AhSetI AOM 1; $read = $sim.ReadFloat('AHU.fbPlant.SBAD_VAL'); $used = -not $sim.ReadBool('AHU.fbPlant.BOOT')
    $p = $false; $hi = -99.0; $t0 = $sim.SystemTime
    while(($sim.SystemTime - $t0).TotalSeconds -lt 700){ if((AhI SQ_STEP) -eq 5){ $p = $true }; if((AhI SQ_STEP) -ge 3){ $hi = [Math]::Max($hi, (AhF TE2)) } }
    AhCheck "18b CPU start at outdoor $($c[0]), first reading $read for $($c[3]) (hook used: $used): pre-heat $p, supply air highest $hi degC, season cooling $(AhB SEASON) (wanted: $($c[0] -ge 11)), mean $(AhF OT_MEAN)" ($used -and $read -eq $c[1] -and -not $p -and $hi -le 23 -and (AhI SQ_STEP) -eq 6 -and (AhB SEASON) -eq ($c[0] -ge 11)) }
  AhSetF TOUT -10; AhSetI AOM 0; AhuBoot; AhSetF TOUT -10; SimSleep 900; AhSetF TOUT 12; SimSleep 60; $m0 = AhF OT_MEAN
  foreach($v in 0, -5){ AhSetF otmT $v; SimSleep 2; $m1 = AhF OT_MEAN
    AhCheck "18c otmT written with ${v}: outdoor mean $m0 -> $m1 degC, season by the mean: cooling $(AhB seasAuto)" ([Math]::Abs($m1 - $m0) -le 1 -and -not (AhB seasAuto)) }
  AhHome 0 }

# ---- test 19: every stop with the step chain held by a write into its data ----
$global:AhuStops = 'stop', 'supply fan fault', 'extract fan fault', 'TE1 out of range', 'TE2 out of range', 'damper FZ01 lost', 'damper FZ02 lost'
$global:AhuTrips = 'freeze', 'fire contact', 'emergency stop', 'heat supply pressure', 'heat supply temperature', 'supply air fire temperature', 'extract air fire temperature', 'pump P1 fault'
function AhuCause([string]$c, [bool]$on){ $v = [single]$(if($on){ 3000 } else { 0 }); if($on -and $c -like 'TE*'){ $sim.WriteFloat('AHU.fbPlant.SBAD_VAL', [single]200) }
  switch($c){ 'stop' { AhSetI AOM $(if($on){ 0 } else { 1 }) } 'supply fan fault' { AhSetB INJ_SF $on } 'extract fan fault' { AhSetB INJ_EF $on }
    'TE1 out of range' { $sim.WriteFloat('AHU.fbPlant.SBAD_TE1', $v) } 'TE2 out of range' { $sim.WriteFloat('AHU.fbPlant.SBAD_TE2', $v) }
    'damper FZ01 lost' { $sim.WriteFloat('AHU.fbPlant.SBAD_FZ1', $v) } 'damper FZ02 lost' { $sim.WriteFloat('AHU.fbPlant.SBAD_FZ2', $v) }
    'freeze' { AhSetB INJ_FREEZE $on } 'fire contact' { AhSetB INJ_FIRE $on } 'emergency stop' { AhSetB INJ_ESTOP $on } 'heat supply pressure' { AhSetB HN_PRES $on } 'heat supply temperature' { AhSetB HN_TEMP $on }
    'supply air fire temperature' { AhSetF FIRE_T_SUP $(if($on){ 15 } else { 50 }) } 'extract air fire temperature' { AhSetF FIRE_T_EXT $(if($on){ 15 } else { 50 }) } 'pump P1 fault' { AhSetB INJ_P1 $on } } }
function AhuStart([int]$step, [double]$tout){      # a cold CPU start, then the unit up to this step; the short start steps at 5 times real time, or they are over before the write
  AhuBoot; $AhuStops[1..6] + $AhuTrips | % { AhuCause $_ $false }; AhHome $tout; AhSetI AOM 1
  if($step -le 4){ SimSpeed 5 | Out-Null }; $r = AhStep $step 600; if($step -eq 6){ SimSleep 20 }; $r }
function AhuHeld([string]$id, [string]$mode, [int]$step, [string[]]$causes, [double]$tout = 12){
  foreach($c in $causes){ $r = AhuStart $step $tout; $al0 = AhB SQ_ALARM
    if($mode){ try { $sim.WriteBool("Seq_AHU_DB.$mode", $true) } catch { "write into the chart refused: $($_.Exception.Message)" }; SimSleep 0.5 }
    $s0 = AhI SQ_STEP; $ran = (AhB SF_CMD) -or (AhB EF_CMD); if($c -ne 'step time'){ AhuCause $c $true }; SimSpeed 20 | Out-Null
    $most = $(if($c -eq 'freeze'){ 60 } elseif($c -eq 'step time'){ @(0, 75, 35, 35, 135, 315)[$step] } else { 17 })
    $a = SimWait { (AhB SQ_ALARM) -or (AhB TRIP) -or ($c -ne 'step time' -and -not (AhB SF_CMD) -and -not (AhB EF_CMD)) } ($most + 60) 0
    $f = SimWait { -not (AhB SF_CMD) -and -not (AhB EF_CMD) } 30 0; $t = $(if($a -ge 0 -and $f -ge 0){ $a + $f } else { -1 })
    $d = SimWait { (AhB FZ1_CLS) -and (AhB FZ2_CLS) } 120 0; $al = (AhB SQ_ALARM) -or (AhB TRIP); $s1 = AhI SQ_STEP
    $kept = $(if($mode){ $sim.ReadBool("Seq_AHU_DB.$mode") } else { $true }); $again = $false
    if($mode){ if($c -ne 'step time'){ AhuCause $c $false }; AhReset; AhSetI AOM 1; $again = (SimWait { (AhB SF_CMD) -or (AhB EF_CMD) } 30 0) -ge 0 }
    AhCheck "19$id $(if($mode){ "chart held by $mode" } else { 'chart free' }), $c in step $s0 (a fan on before: $ran): both fans off after $([Math]::Round($t, 1)) s (at most $most), dampers shut $([int]$d) s later, alarm or trip $al, chart in step $s1 (write kept: $kept); Reset and a new start: fans on $again" ($r -ge 0 -and -not $al0 -and ($ran -or $step -eq 1) -and $s0 -eq $step -and $kept -and $t -ge 0 -and $t -le $most -and $d -ge 0 -and -not $again -and ($al -or (-not $mode -and $c -in 'stop', 'TE1 out of range', 'TE2 out of range'))) }
  AhuBoot; AhHome 0 }
function AhuT19a { 'TEST 19a chart held by SW_MAN in the run step: the orderly stops'; AhuHeld a SW_MAN 6 $AhuStops }
function AhuT19a2 { 'TEST 19a2 chart held by SW_MAN in the run step: the trips'; AhuHeld a2 SW_MAN 6 $AhuTrips[0..6]; AhuHeld a2 SW_MAN 6 @('pump P1 fault') 0 }
function AhuT19a3 { 'TEST 19a3 chart held by SW_MAN in each start step: the time of the step ends it'; 1..4 | % { AhuHeld a3 SW_MAN $_ @('step time') }; AhuHeld a3 SW_MAN 5 @('step time') -10 }
function AhuT19b { 'TEST 19b chart held by SW_TAP in the run step: the orderly stops'; AhuHeld b SW_TAP 6 $AhuStops }
function AhuT19b2 { 'TEST 19b2 chart held by SW_TAP in the run step: the trips'; AhuHeld b2 SW_TAP 6 $AhuTrips[0..6]; AhuHeld b2 SW_TAP 6 @('pump P1 fault') 0 }
function AhuT19b3 { 'TEST 19b3 chart held by SW_TAP in each start step: the time of the step ends it'; 1..4 | % { AhuHeld b3 SW_TAP $_ @('step time') }; AhuHeld b3 SW_TAP 5 @('step time') -10 }
function AhuT19c { 'TEST 19c chart held by RT_DATA.MOP.MAN in the run step: the orderly stops'; AhuHeld c RT_DATA.MOP.MAN 6 $AhuStops }
function AhuT19c2 { 'TEST 19c2 chart held by RT_DATA.MOP.MAN in the run step: the trips'; AhuHeld c2 RT_DATA.MOP.MAN 6 $AhuTrips[0..6]; AhuHeld c2 RT_DATA.MOP.MAN 6 @('pump P1 fault') 0 }
function AhuT19c3 { 'TEST 19c3 chart held by RT_DATA.MOP.MAN in each start step: the time of the step ends it'; 1..4 | % { AhuHeld c3 RT_DATA.MOP.MAN $_ @('step time') }; AhuHeld c3 RT_DATA.MOP.MAN 5 @('step time') -10 }
function AhuT19d { 'TEST 19d chart held by RT_DATA.MOP.TAP in the run step: the orderly stops'; AhuHeld d RT_DATA.MOP.TAP 6 $AhuStops }
function AhuT19d2 { 'TEST 19d2 chart held by RT_DATA.MOP.TAP in the run step: the trips'; AhuHeld d2 RT_DATA.MOP.TAP 6 $AhuTrips[0..6]; AhuHeld d2 RT_DATA.MOP.TAP 6 @('pump P1 fault') 0 }
function AhuT19d3 { 'TEST 19d3 chart held by RT_DATA.MOP.TAP in each start step: the time of the step ends it'; 1..4 | % { AhuHeld d3 RT_DATA.MOP.TAP $_ @('step time') }; AhuHeld d3 RT_DATA.MOP.TAP 5 @('step time') -10 }
function AhuT19e { 'TEST 19e chart held by RT_DATA.MOP.HALT in the run step: the orderly stops'; AhuHeld e RT_DATA.MOP.HALT 6 $AhuStops }
function AhuT19e2 { 'TEST 19e2 chart held by RT_DATA.MOP.HALT in the run step: the trips'; AhuHeld e2 RT_DATA.MOP.HALT 6 $AhuTrips[0..6]; AhuHeld e2 RT_DATA.MOP.HALT 6 @('pump P1 fault') 0 }
function AhuT19e3 { 'TEST 19e3 chart held by RT_DATA.MOP.HALT in each start step: the time of the step ends it'; 1..4 | % { AhuHeld e3 RT_DATA.MOP.HALT $_ @('step time') }; AhuHeld e3 RT_DATA.MOP.HALT 5 @('step time') -10 }
function AhuT19f { 'TEST 19f a fan fault in every start step, the chart free: both fans off with the fault, not at the end of the step time'
  AhuHeld f '' 2 @('extract fan fault'); 3, 4 | % { AhuHeld f '' $_ @('supply fan fault', 'extract fan fault') }; AhuHeld f '' 5 @('supply fan fault', 'extract fan fault') -10 }

function AhuT20 { 'TEST 20 the last supply air temperature before the sensor is lost for 3 s is 8 K off: the heating valve stays at its place in the gap and after it'
  foreach($w in 8, -8){ AhRunning -15; SimSleep 200
    if((AhI SQ_STEP) -ne 6 -or -not (AhB HC_ACT)){ AhCheck "20 $w K: the unit runs and heats before" $false; continue }
    SimSpeed 1 | Out-Null; $v0 = AhF TV1_AV; $sim.WriteFloat('AHU.fbPlant.SBAD_VAL', [single]200)      # real time: the gap is watched, not only its end
    $sim.WriteFloat('AHU.fbPlant.SBAD_PRE', [single]((AhF TE2) + $w)); $sim.WriteFloat('AHU.fbPlant.SBAD_TE2', [single]3); $s0 = $sim.SystemTime
    $gap = 0.0; $n = 0; $after = 0.0
    while(($sim.SystemTime - $s0).TotalSeconds -lt 8){ $s = ($sim.SystemTime - $s0).TotalSeconds; $x = [Math]::Abs((AhF TV1_AV) - $v0)
      if($s -gt 0.8 -and $s -lt 2.5){ $n++; $gap = [Math]::Max($gap, $x) } elseif($s -gt 4){ $after = [Math]::Max($after, $x) } }
    $used = $sim.ReadFloat('AHU.fbPlant.SBAD_PRE') -le -90; SimSpeed 20 | Out-Null
    AhCheck "20 last reading $w K off, then 3 s without the sensor (hook used: $used, $n readings in the gap): heating valve at most $([Math]::Round($gap, 1)) % from its place ($v0) in the gap, $([Math]::Round($after, 1)) % after it (4)" ($used -and $n -ge 5 -and $gap -le 4 -and $after -le 4 -and (AhI SQ_STEP) -eq 6) }
  AhHome 0 }

function AhuEnd { AhHome 0; AhSetI SEASON_SEL 0; AhSetI AOM 2; SimSleep 2
  'END unit in Auto, time program ' + (AhI SCH_START) + ' - ' + (AhI SCH_STOP) + ', clock ' + (AhI CLK_H) + ':' + (AhI CLK_M) + ' | ' + (AhLine)
  "RESULT: $($global:AhN - $global:AhBad) of $($global:AhN) checks passed" }
'AHU01 tests loaded'
