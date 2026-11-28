# Tests of the pump sequence on the simulated CPU. Run: tia.sh sim ". 'C:\<folder>\test.ps1'" 300   (at sim-speed 5)
$sim.UpdateTagList()
function PuB([string]$k){ [bool]$sim.ReadBool("Pump.$k") }
function PuI([string]$k){ [int]$sim.ReadInt16("Pump.$k") }
function PuF([string]$k){ [double]$sim.ReadFloat("Pump.$k") }
function PuSetB([string]$k, $v){ $sim.WriteBool("Pump.$k", [bool]$v) }
function PuCmd([int]$c){ $sim.WriteInt16('Pump.CMD', [int16]$c) }
function PuLine { 'step {0} alarm {1} (step {2}) run {3} rpm {4:N0} | FS_OK {5} PERM_OK {6}' -f (PuI SQ_STEP), (PuB SQ_ALARM), (PuI AL_STEP), (PuB RUN_CMD), (PuF RPM), (PuB FS_OK), (PuB PERM_OK) }
function PuStep([int]$n, [double]$secs = 30){ SimWait { (PuI SQ_STEP) -eq $n } $secs 0 }
function PuCheck([string]$what, [bool]$ok){ $script:n++; if(-not $ok){ $script:bad++ }; $(if($ok){ 'PASS ' } else { 'FAIL ' }) + $what + ' | ' + (PuLine) }
function PuHome {                       # all test switches off, reset, wait for idle and standstill
  'SIM_TRIP','SIM_ESTOP','SIM_NO_FB','SIM_LOCAL' | % { PuSetB $_ $false }; $sim.WriteFloat('Pump.ROOM_TEMP', [single]21)
  PuCmd 2; SimSleep 1; PuCmd 6; SimSleep 2
  [void](SimWait { (PuI SQ_STEP) -eq 1 -and (PuF RPM) -lt 1 -and -not (PuB SQ_ALARM) } 40 0) }
$script:n = 0; $script:bad = 0

PuHome
PuCheck '0 idle: step 1, no alarm, permissives ok' ((PuI SQ_STEP) -eq 1 -and -not (PuB SQ_ALARM) -and (PuB PERM_OK))

'TEST 1 normal start'
PuCmd 1
$a = PuStep 2 5;  PuCheck "1a PRECHECK after $a s" ($a -ge 0)
$b = PuStep 3 10; PuCheck "1b START DRIVE $b s later (permissives 3 s)" ($b -ge 2.5 -and $b -le 5 -and (PuB RUN_CMD))
$c = PuStep 4 15; PuCheck "1c RUNNING $c s later (ramp to 90 % of 600 per mille at 200 a second: 2.7 s)" ($c -ge 2 -and $c -le 6)
SimSleep 3;       PuCheck '1d at speed: 870 rpm' ([Math]::Abs((PuF RPM) - 870) -lt 5 -and (PuB DRV_RUNNING))

'TEST 2 orderly stop'
PuCmd 2
$a = PuStep 5 5;  PuCheck "2a STOPPING after $a s, run off" ($a -ge 0 -and -not (PuB RUN_CMD))
$b = PuStep 1 20; PuCheck "2b IDLE $b s later, standstill" ($b -ge 0 -and (PuF RPM) -lt 1 -and -not (PuB SQ_ALARM))

'TEST 3 no running feedback: alarm after the 10 s supervision time of START DRIVE'
PuSetB SIM_NO_FB $true; PuCmd 1; [void](PuStep 3 15)
$a = SimWait { PuB SQ_ALARM } 20 0
PuCheck "3a alarm $a s into START DRIVE (asked: 10), step held, run off" ($a -ge 9 -and $a -le 11.5 -and (PuI SQ_STEP) -eq 3 -and (PuI AL_STEP) -eq 3 -and -not (PuB RUN_CMD))
SimSleep 5; PuCheck '3b still held 5 s later, drive stopped' ((PuI SQ_STEP) -eq 3 -and (PuB SQ_ALARM) -and (PuF RPM) -lt 1)
PuSetB SIM_NO_FB $false; PuCmd 6; $b = PuStep 1 10
PuCheck "3c reset: idle after $b s, alarm off" ($b -ge 0 -and -not (PuB SQ_ALARM) -and (PuI AL_STEP) -eq 0)

'TEST 4 safety chain opens while running: alarm at once, run off'
PuHome; PuCmd 1; [void](PuStep 4 30); SimSleep 2
PuSetB SIM_ESTOP $true; $a = SimWait { PuB SQ_ALARM } 5 0
PuCheck "4a alarm after $a s, run off, FS_OK false" ($a -ge 0 -and $a -le 1 -and -not (PuB RUN_CMD) -and -not (PuB FS_OK) -and (PuI AL_STEP) -eq 4)
$b = SimWait { (PuF RPM) -lt 1 } 10 0; PuCheck "4b drive at standstill $b s later" ($b -ge 0)
PuCmd 6; SimSleep 2; PuCheck '4c reset with the chain still open: idle, no start permissive' ((PuI SQ_STEP) -eq 1 -and -not (PuB PERM_OK))
PuCmd 1; [void](PuStep 2 5); SimSleep 5; PuCheck '4d start with the chain open: waits in PRECHECK, run off' ((PuI SQ_STEP) -eq 2 -and -not (PuB RUN_CMD))
$c = SimWait { PuB SQ_ALARM } 20 0; PuCheck "4e alarm of PRECHECK after its 15 s (here $c s after the last check)" ($c -ge 0 -and (PuI AL_STEP) -eq 2)

'TEST 5 drive fault while running: alarm, the fault stays until reset'
PuHome; PuCmd 1; [void](PuStep 4 30); SimSleep 2
PuSetB SIM_TRIP $true; $a = SimWait { PuB SQ_ALARM } 5 0
PuCheck "5a alarm after $a s, run off, drive fault" ($a -ge 0 -and $a -le 1 -and -not (PuB RUN_CMD) -and (PuB DRV_FAULT))
PuSetB SIM_TRIP $false; SimSleep 2; PuCheck '5b fault latched in the drive after the cause is gone' ((PuB DRV_FAULT) -and (PuB SQ_ALARM))
PuCmd 6; SimSleep 2; PuCheck '5c reset: drive fault gone, idle, permissives ok' (-not (PuB DRV_FAULT) -and (PuI SQ_STEP) -eq 1 -and (PuB PERM_OK))

'TEST 6 room too warm: no start permissive'
PuHome; $sim.WriteFloat('Pump.ROOM_TEMP', [single]35); SimSleep 1
PuCheck '6a IL_TEMP false, PERM_OK false' (-not (PuB IL_TEMP) -and -not (PuB PERM_OK))
PuCmd 1; [void](PuStep 2 5); SimSleep 6; PuCheck '6b held in PRECHECK' ((PuI SQ_STEP) -eq 2 -and -not (PuB RUN_CMD))
$sim.WriteFloat('Pump.ROOM_TEMP', [single]21); $a = PuStep 3 10; PuCheck "6c room cooler: START DRIVE $a s later (3 s of permissives)" ($a -ge 2.5 -and $a -le 5)
[void](PuStep 4 15)

'TEST 7 stop during the start, local switch'
PuHome; PuCmd 1; [void](PuStep 3 15); PuCmd 2; $a = PuStep 5 5; $b = PuStep 1 20
PuCheck "7a stop in START DRIVE: STOPPING after $a s, IDLE $b s later" ($a -ge 0 -and $b -ge 0)
PuSetB SIM_LOCAL $true; SimSleep 1; PuCheck '7b drive in Local: IL_REM false, no start permissive' (-not (PuB IL_REM) -and -not (PuB PERM_OK))
PuHome
"RESULT: $($script:n - $script:bad) of $($script:n) checks passed"
