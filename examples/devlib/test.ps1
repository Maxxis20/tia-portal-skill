# Tests of the device library (PROMPT.md, sections 2, 3 and stage 5) on the simulated CPU, on the CPU's
# clock. Durations are measured in the program (rigs, plant watches) and read here: an outside poll at time
# scale 20 is 0.8 CPU s coarse. Copy to the machine, then (at sim-speed 20):
#   tia.sh sim ". 'C:\<folder>\test.ps1'"        defines the functions (the host keeps them)
#   tia.sh sim 'DlM1' ... 'DlM4'                  stage 1, MOTOR (M4 last: it leaves the start history full)
#   tia.sh sim 'DlV1' 'DlV2' 'DlV3' 'DlA1' ... 'DlA4' 'DlP2' 'DlP3' 'DlP4' 'DlC1' 'DlT1' 'DlS1' ... 'DlS3' 'DlP10' 'DlP11'   stage 2
#   tia.sh sim 'DlD1' 'DlD2' 'DlD3' 'DlD4' 'DlP02'   stage 3 (DlD4 includes P1)
#   tia.sh sim 'DlX1' ... 'DlX5' 'DlY1' ... 'DlY5' 'DlZ1' 'DlZ2' 'DlZ3' 'DlD5'   stage 5 (VSD, position valve, totaliser, demo)
#   tia.sh sim 'DlR1' 'DlR2'                       restart: latches, start history, mode, counters over STOP -> RUN;
#                                                  R2 valve, analog, PID and two multi-instances in a unit block
#   tia.sh sim 'DlX6' 'DlY6' 'DlZ4'                optional, stage 5: restart (latches, operator values, totals) over STOP -> RUN
#   tia.sh sim 'DlP14'                             the output in every call after a pause, a fault and a CPU start, beside version 1.2 in the same CPU
#   tia.sh sim 'DlP13'                             the start rig: one wrong value at the start of the controller, LibPid alone and behind LibAnalog
#   tia.sh sim 'DlL1' 'DlL2' 'DlL3' 'DlL4' 'DlL5'   version 2.0.0: time between calls, release of Bad, one write of a client; DlL1 first, it starts the rig
#   tia.sh sim 'DlL6' 'DlL7'                       version 2.0.0: what LibPid and LibAnalog do when a bad signal ends (27_rig_release.scl)
#   tia.sh sim 'DlEnd'                             shortened values restored, the result line
# Each test writes results\<test>.json (stimulus, samples, checks, verdict) under $DlDir.
param([string]$OutDir = 'C:\devlib\results')
$global:DlDir = $OutDir
New-Item -ItemType Directory -Force $DlDir | Out-Null
$sim.UpdateTagList()

function DlB([string]$k){ [bool]$sim.ReadBool($k) }
function DlI([string]$k){ [int]$sim.ReadInt16($k) }
function DlD([string]$k){ [int]$sim.ReadInt32($k) }
function DlW([string]$k){ [int]$sim.ReadUInt16($k) }                     # Word (Status)
function DlF([string]$k){ [Math]::Round([double]$sim.ReadFloat($k), 3) }
function DlSetB([string]$k, $v){ $sim.WriteBool($k, [bool]$v) }
function DlSetI([string]$k, [int]$v){ $sim.WriteInt16($k, [int16]$v) }
function DlSetF([string]$k, [double]$v){ $sim.WriteFloat($k, [single]$v) }
function DlNow { [Math]::Round(($sim.SystemTime - $global:DlT0).TotalSeconds, 2) }
# an operator command pulse: the block clears it after one execution (proves it was taken)
function DlPulse([string]$k){ DlSetB $k $true; [void](SimWait { -not (DlB $k) } 5 0) }
function DlNear($a, $b, $tol){ [Math]::Abs([double]$a - [double]$b) -le $tol }

# a value of any of the types used here: the simulator refuses a read of the wrong type (TypeMismatch)
function DlAny([string]$k){
  try { return [Math]::Round([double]$sim.ReadFloat($k), 3) } catch {}
  try { return [bool]$sim.ReadBool($k) } catch {}
  try { return [int]$sim.ReadInt16($k) } catch {}
  try { return [int]$sim.ReadUInt16($k) } catch {}
  try { return [int]$sim.ReadInt32($k) } catch {}
  'n/a' }

# ---- result files ----
if($null -eq $global:DlN){ $global:DlN = 0; $global:DlBad = 0 }
function DlBegin([string]$id, [string]$stim, [string[]]$watch){
  $global:DlT0 = $sim.SystemTime
  $global:DlCur = [ordered]@{ test = $id; stimulus = $stim; started = (Get-Date).ToString('s'); samples = @(); checks = @(); verdict = '' }
  $global:DlWatch = $watch
  "TEST $id $stim" }
function DlSample([string]$label){
  $s = [ordered]@{ t = (DlNow); label = $label }
  foreach($k in $DlWatch){ $s[$k] = DlAny $k }
  $global:DlCur.samples += $s }
function DlCheck([string]$what, [bool]$ok){
  $global:DlN++; if(-not $ok){ $global:DlBad++ }
  DlSample $what
  $global:DlCur.checks += [ordered]@{ t = (DlNow); check = $what; pass = $ok }
  $(if($ok){ 'PASS ' } else { 'FAIL ' }) + $what }
function DlSave {
  $bad = @($DlCur.checks | ? { -not $_.pass }).Count
  $global:DlCur.verdict = $(if($bad -eq 0){ 'PASS' } else { "FAIL ($bad)" })
  $p = Join-Path $DlDir ($DlCur.test + '.json')
  [IO.File]::WriteAllText($p, ($DlCur | ConvertTo-Json -Depth 6))
  'verdict ' + $DlCur.test + ': ' + $DlCur.verdict + ' -> ' + $p }

# ---- start states ----
$global:DlMW = 'TstMotor.Out','TstMotor.Running','TstMotor.Fault','TstMotor.FaultCode','TstMotor.Tripped','TstMotor.FirstOut','TstMotor.StartInh','TstMotor.StartWait','TstMotor.Mode','TstMotor.RunHrs','TstMotor.Starts','TstMotor.RunHrsSvc','TstMotor.StartsSvc','TstMotor.MaintDue','TstMotorRig.Clock'
function DlMotorHome {               # bench motor Off, healthy, nothing latched; MaxStarts 0 (no limit): only the limit tests set one
  $m = 'TstMotor'
  DlSetI "$m.OpMode" 0; DlSetB "$m.AutoCmd" $false; DlSetB "$m.Sim" $false
  DlSetB "$m.LocRem" $true; DlSetB "$m.LocStart" $false; DlSetB "$m.LocStop" $true
  1..4 | % { DlSetB "$m.SafIlk$_" $true; DlSetB "$m.PrcIlk$_" $true; DlSetB "$m.Perm$_" $true }
  DlSetF "$m.FbTime" 5; DlSetF "$m.FbLoss" 1; DlSetI "$m.MaxStarts" 0; DlSetF "$m.StartWin" 3600; DlSetB "$m.ResetIn" $false
  'FbOff','FbOn','Ovl' | % { DlSetB "TstMotorRig.$_" $false }
  [void](SimWait { -not (DlB "$m.Running") } 10 0.5)
  DlPulse "$m.OpReset"; DlPulse "$m.OpAck" }

function DlValveHome {
  $v = 'TstValve'
  DlSetI "$v.OpMode" 2; DlSetB "$v.AutoCmd" $false; DlSetB "$v.Sim" $false; DlSetB "$v.FailPos" $false; DlSetF "$v.TravTime" 15; DlSetB "$v.ResetIn" $false
  1..4 | % { DlSetB "$v.Ilk$_" $true }
  'Stuck','ZsoOff','ZscOff','BothOn' | % { DlSetB "TstValveRig.$_" $false }
  [void](SimWait { DlB "$v.Closed" } 20 0.5)
  DlPulse "$v.OpReset" }

function DlMa([double]$pct){ 4.0 + 16.0 * $pct / 100.0 }          # mA for a percentage of 0..100 %
function DlAnalogHome {
  $a = 'TstAnalog'
  DlSetB "$a.Sim" $false; DlSetB "$a.Supp" $false; DlSetF "$a.FiltT" 2; DlSetF "$a.BadDly" 0.5; DlSetI "$a.SubstMode" 0
  DlSetF "$a.Raw" 12; [void](SimWait { (DlNear (DlF "$a.Pv") 50 0.05) -and -not (DlB "$a.H") -and -not (DlB "$a.Bad") } 60 1)
  DlPulse "$a.OpAck" }

function DlPidHome {                 # slave Man 0 %, Pv = Sp = 50; master Auto (tracks the slave)
  $p = 'TstPid'
  DlSetB "$p.TrkOn" $false; DlSetB "$p.PvBad" $false; DlSetI "$p.OpMode" 1; DlSetF "$p.OpOut" 0
  DlSetF "$p.OpSp" 50; DlSetF "$p.Pv" 50; DlSetF "$p.Kp" 2; DlSetF "$p.Ti" 120; DlSetF "$p.Td" 0
  DlSetF "$p.SpRate" 10; DlSetF "$p.OutLo" 0; DlSetF "$p.OutHi" 100; DlSetB "$p.Dir" $true
  DlSetI "$p.BadAct" 1; DlSetF "$p.SafeOut" 0; DlSetF "$p.DevLim" 10; DlSetF "$p.DevDly" 60; DlSetF "$p.SpLo" 10; DlSetF "$p.SpHi" 90
  DlSetI 'TstPidM.OpMode' 2; DlSetF 'TstPidM.Pv' 50; DlSetF 'TstPidM.OpSp' 50
  [void](SimWait { DlNear (DlF "$p.Sp") 50 0.01 } 600 0) }

# ================= stage 1: MOTOR =================
function DlM1 { DlBegin 'M1' 'Man start, feedback blocked; later RunFb lost while running; reset' $DlMW
  DlMotorHome; DlSetB 'TstMotorRig.FbOff' $true; DlSetI 'TstMotor.OpMode' 1; DlPulse 'TstMotor.OpStart'
  [void](SimWait { DlB 'TstMotor.Fault' } 10 0); $d = DlF 'TstMotorRig.dFltStart'
  DlCheck "M1a no feedback: FaultCode $(DlI 'TstMotor.FaultCode') after $d s from the start (5 +-0.5, + 1 cycle), Out off" ((DlI 'TstMotor.FaultCode') -eq 1 -and (DlNear $d 5.0 0.6) -and -not (DlB 'TstMotor.Out'))
  DlSetB 'TstMotorRig.FbOff' $false; DlPulse 'TstMotor.OpReset'
  DlCheck 'M1b reset: fault cleared, stays off (Man command dropped)' (-not (DlB 'TstMotor.Fault') -and -not (DlB 'TstMotor.Out'))
  DlPulse 'TstMotor.OpStart'; $r = SimWait { DlB 'TstMotor.Running' } 5 2
  DlSetB 'TstMotorRig.FbOff' $true; [void](SimWait { DlB 'TstMotor.Fault' } 5 0); $d = DlF 'TstMotorRig.dFltHook'
  DlCheck "M1c running after $r s; RunFb lost: FaultCode $(DlI 'TstMotor.FaultCode') after $d s (1 +-0.2, + 1 cycle)" ($r -ge 0 -and (DlI 'TstMotor.FaultCode') -eq 3 -and (DlNear $d 1.0 0.3))
  DlSetB 'TstMotorRig.FbOff' $false; DlPulse 'TstMotor.OpReset'; SimSleep 3
  DlCheck 'M1d reset: stays off' (-not (DlB 'TstMotor.Fault') -and -not (DlB 'TstMotor.Out') -and -not (DlB 'TstMotor.Running'))
  DlSave }

function DlM2 { DlBegin 'M2' 'Auto running; PrcIlk2 0, 0.5 s later SafIlk1 0; healed; reset' $DlMW
  DlMotorHome; DlSetB 'TstMotor.AutoCmd' $true; DlSetI 'TstMotor.OpMode' 2
  $r = SimWait { DlB 'TstMotor.Running' } 5 1
  DlSetB 'TstMotor.PrcIlk2' $false; SimSleep 0.5; DlSetB 'TstMotor.SafIlk1' $false; SimSleep 1
  $d = DlF 'TstMotorRig.dOffIlk'
  DlCheck "M2a running after $r s; off $d s after PrcIlk2 (1 cycle), FirstOut $(DlI 'TstMotor.FirstOut') (6), Tripped" ($r -ge 0 -and $d -ge 0 -and $d -le 0.15 -and (DlI 'TstMotor.FirstOut') -eq 6 -and (DlB 'TstMotor.Tripped'))
  DlSetB 'TstMotor.PrcIlk2' $true; DlSetB 'TstMotor.SafIlk1' $true; SimSleep 3
  DlCheck 'M2b healed: no start before reset, still Tripped, FirstOut kept' (-not (DlB 'TstMotor.Out') -and (DlB 'TstMotor.Tripped') -and (DlI 'TstMotor.FirstOut') -eq 6)
  DlPulse 'TstMotor.OpReset'; $s = SimWait { DlB 'TstMotor.Running' } 5 0
  DlCheck "M2c reset in Auto: runs again after $s s (reset = restart decision), FirstOut 0" ($s -ge 0 -and -not (DlB 'TstMotor.Tripped') -and (DlI 'TstMotor.FirstOut') -eq 0)
  DlSave }

function DlM3 { DlBegin 'M3' 'Auto -> Man stop -> Local start -> PrcIlk1 0 -> SafIlk1 0' $DlMW
  DlMotorHome; DlSetB 'TstMotor.AutoCmd' $true; DlSetI 'TstMotor.OpMode' 2; [void](SimWait { DlB 'TstMotor.Running' } 5 1)
  DlSetI 'TstMotor.OpMode' 1; SimSleep 0.5
  DlCheck "M3a Auto -> Man keeps the run state, Status bit 3 (manual): $(DlW 'TstMotor.Status')" ((DlB 'TstMotor.Out') -and (DlI 'TstMotor.Mode') -eq 1 -and ((DlW 'TstMotor.Status') -band 8) -ne 0)
  DlPulse 'TstMotor.OpStop'; [void](SimWait { -not (DlB 'TstMotor.Running') } 5 0)
  DlSetB 'TstMotor.LocRem' $false; DlSetB 'TstMotor.LocStart' $true; $a = SimWait { DlB 'TstMotor.Running' } 5 0; DlSetB 'TstMotor.LocStart' $false
  DlCheck "M3b Local start: running after $a s, Mode 3" ($a -ge 0 -and (DlI 'TstMotor.Mode') -eq 3)
  DlSetB 'TstMotor.PrcIlk1' $false; SimSleep 2
  DlCheck 'M3c Local runs on with PrcIlk1 0' ((DlB 'TstMotor.Out') -and (DlB 'TstMotor.Running'))
  DlSetB 'TstMotor.SafIlk1' $false; SimSleep 0.3
  DlCheck "M3d SafIlk1 0 stops it in Local: Tripped, FirstOut $(DlI 'TstMotor.FirstOut') (1)" (-not (DlB 'TstMotor.Out') -and (DlB 'TstMotor.Tripped') -and (DlI 'TstMotor.FirstOut') -eq 1)
  DlSetB 'TstMotor.SafIlk1' $true; DlSetB 'TstMotor.PrcIlk1' $true; DlPulse 'TstMotor.OpReset'; SimSleep 1
  DlCheck 'M3e reset in Local: no start' (-not (DlB 'TstMotor.Out') -and -not (DlB 'TstMotor.Tripped'))
  DlSetB 'TstMotor.LocRem' $true
  DlSave }

function DlM5 { DlBegin 'M5' 'since-service hours 3999.95, run 4 min, then service done' $DlMW
  DlMotorHome; DlSetF 'Bench.SetSvcH' 3999.95; SimSleep 0.5
  $h0 = DlF 'TstMotor.RunHrs'; $s0 = DlD 'TstMotor.Starts'
  DlCheck "M5a since-service $(DlF 'TstMotor.RunHrsSvc') h, not due" ((DlNear (DlF 'TstMotor.RunHrsSvc') 3999.95 0.01) -and -not (DlB 'TstMotor.MaintDue'))
  DlSetI 'TstMotor.OpMode' 1; DlPulse 'TstMotor.OpStart'; SimSleep 241
  DlCheck "M5b after 4 min: since-service $(DlF 'TstMotor.RunHrsSvc') h, MaintDue, Status bit 7" ((DlB 'TstMotor.MaintDue') -and (DlF 'TstMotor.RunHrsSvc') -ge 4000 -and ((DlW 'TstMotor.Status') -band 128) -ne 0)
  # the run lasts 4 min plus the stop (pulse, feedback): the totals must grow by what the since-service counter grew
  DlPulse 'TstMotor.OpStop'; [void](SimWait { -not (DlB 'TstMotor.Running') } 5 0); SimSleep 0.5
  $sv = [Math]::Round((DlF 'TstMotor.RunHrsSvc') - 3999.95, 4)
  DlPulse 'TstMotor.OpSvcDone'; SimSleep 0.5
  $h1 = DlF 'TstMotor.RunHrs'; $s1 = DlD 'TstMotor.Starts'
  DlCheck "M5c service done: since-service $(DlF 'TstMotor.RunHrsSvc') h / $(DlD 'TstMotor.StartsSvc') starts; totals kept: $h0 -> $h1 h (+$sv as since-service, at least 0.0667), starts $s0 -> $s1" ((DlF 'TstMotor.RunHrsSvc') -lt 0.001 -and (DlD 'TstMotor.StartsSvc') -eq 0 -and -not (DlB 'TstMotor.MaintDue') -and (DlNear ($h1 - $h0) $sv 0.002) -and $sv -ge 0.0667 -and $s1 -eq $s0 + 1)
  DlSave }

function DlM4 { DlBegin 'M4' 'StartWin 120 s, MaxStarts 6, 7 starts within 60 s' ($DlMW + 'TstMotorRig.TOn')
  DlMotorHome; DlSetI 'TstMotor.MaxStarts' 6; DlSetF 'TstMotor.StartWin' 120; SimSleep 125   # the window empty
  DlSetI 'TstMotor.OpMode' 1; $t1 = $null
  for($i = 1; $i -le 6; $i++){
    DlPulse 'TstMotor.OpStart'; SimSleep 2; if($i -eq 1){ $t1 = DlF 'TstMotorRig.TOn' }
    DlPulse 'TstMotor.OpStop'; SimSleep 2 }
  DlCheck "M4a six starts done, StartInh $(DlB 'TstMotor.StartInh'), Status bit 8" ((DlB 'TstMotor.StartInh') -and ((DlW 'TstMotor.Status') -band 256) -ne 0)
  DlPulse 'TstMotor.OpStart'; SimSleep 1
  $w = DlF 'TstMotor.StartWait'; $c = DlF 'TstMotorRig.Clock'; $age = [Math]::Round($c - $t1, 1)
  DlCheck "M4b 7th refused $([Math]::Round($age - 1, 1)) s after the 1st start (within 60): off, wait shown $w s, first start $age s ago (sum 120 +-0.5)" (-not (DlB 'TstMotor.Out') -and ($age - 1) -le 60 -and (DlNear ($w + $c - $t1) 120 0.5))
  [void](SimWait { -not (DlB 'TstMotor.StartInh') } 130 0)
  DlPulse 'TstMotor.OpStart'; [void](SimWait { DlB 'TstMotor.Out' } 3 0); $t8 = DlF 'TstMotorRig.TOn'
  DlCheck "M4c accepted $([Math]::Round($t8 - $t1, 1)) s after the 1st start (120 .. 121.5)" ((DlB 'TstMotor.Out') -and ($t8 - $t1) -ge 119.9 -and ($t8 - $t1) -le 121.5)
  DlPulse 'TstMotor.OpStop'
  DlSave }

function DlM6 { DlBegin 'M6' 'start limit at P01 size: MaxStarts 20, StartWin 300 s, 21 starts; then MaxStarts 0, -1, 40' ($DlMW + 'TstMotorRig.TOn','TstMotor.ParLim','TstMotor.Status')
  DlMotorHome; DlSetI 'TstMotor.MaxStarts' 20; DlSetF 'TstMotor.StartWin' 300; SimSleep 305   # the window empty
  DlSetI 'TstMotor.OpMode' 1
  for($i = 1; $i -le 20; $i++){ DlPulse 'TstMotor.OpStart'; SimSleep 2; DlPulse 'TstMotor.OpStop'; SimSleep 2 }
  $t1 = DlF 'TstMotorRig.Ring[20]'; $t20 = DlF 'TstMotorRig.Ring[1]'
  DlCheck "M6a 20 starts in $([Math]::Round($t20 - $t1, 1)) s, StartInh $(DlB 'TstMotor.StartInh')" ((DlB 'TstMotor.StartInh') -and ($t20 - $t1) -lt 300)
  DlPulse 'TstMotor.OpStart'; SimSleep 1
  $w = DlF 'TstMotor.StartWait'; $c = DlF 'TstMotorRig.Clock'
  DlCheck "M6b 21st refused: off, wait $w s + age of the oldest of the 20 $([Math]::Round($c - $t1, 1)) s = $([Math]::Round($w + $c - $t1, 2)) (300 +-0.5)" (-not (DlB 'TstMotor.Out') -and (DlNear ($w + $c - $t1) 300 0.5))
  [void](SimWait { -not (DlB 'TstMotor.StartInh') } 320 0)
  DlPulse 'TstMotor.OpStart'; [void](SimWait { DlB 'TstMotor.Out' } 3 0); $t21 = DlF 'TstMotorRig.TOn'
  DlCheck "M6c accepted $([Math]::Round($t21 - $t1, 1)) s after the oldest start (300 .. 301.5)" ((DlB 'TstMotor.Out') -and ($t21 - $t1) -ge 299.9 -and ($t21 - $t1) -le 301.5)
  DlPulse 'TstMotor.OpStop'; SimSleep 2
  # 21 starts inside the last 300 s now: MaxStarts 0 is no limit at all
  DlSetI 'TstMotor.MaxStarts' 0; SimSleep 0.5; $inh0 = DlB 'TstMotor.StartInh'
  DlPulse 'TstMotor.OpStart'; $a = SimWait { DlB 'TstMotor.Out' } 3 0
  DlCheck "M6d MaxStarts 0 with 21 starts in the window: StartInh $inh0, a start accepted ($a s), ParLim $(DlB 'TstMotor.ParLim')" (-not $inh0 -and $a -ge 0 -and -not (DlB 'TstMotor.ParLim'))
  DlPulse 'TstMotor.OpStop'; SimSleep 2
  DlSetI 'TstMotor.MaxStarts' -1; SimSleep 0.5
  DlCheck "M6e MaxStarts -1: taken as 0 (StartInh $(DlB 'TstMotor.StartInh')) and shown: ParLim, Status $(DlW 'TstMotor.Status') bit 10" (-not (DlB 'TstMotor.StartInh') -and (DlB 'TstMotor.ParLim') -and ((DlW 'TstMotor.Status') -band 1024) -ne 0)
  DlSetI 'TstMotor.MaxStarts' 40; SimSleep 0.5
  DlCheck "M6f MaxStarts 40 (above the history of 32): taken as 32, the 22 starts in the window do not hold it (StartInh $(DlB 'TstMotor.StartInh')), shown: ParLim, Status bit 10" (-not (DlB 'TstMotor.StartInh') -and (DlB 'TstMotor.ParLim') -and ((DlW 'TstMotor.Status') -band 1024) -ne 0)
  DlSetI 'TstMotor.MaxStarts' 0; SimSleep 0.5
  DlCheck 'M6g MaxStarts 0: ParLim gone' (-not (DlB 'TstMotor.ParLim') -and ((DlW 'TstMotor.Status') -band 1024) -eq 0)
  DlSave }

function DlM7 { DlBegin 'M7' 'motor faults 2 (feedback stays after the stop) and 4 (overload relay)' ($DlMW + 'TstMotorRig.dFltStop','TstMotorRig.dFltHook')
  DlMotorHome; DlSetI 'TstMotor.OpMode' 1; DlPulse 'TstMotor.OpStart'; [void](SimWait { DlB 'TstMotor.Running' } 5 1)
  DlSetB 'TstMotorRig.FbOn' $true; SimSleep 0.5; DlPulse 'TstMotor.OpStop'
  [void](SimWait { DlB 'TstMotor.Fault' } 10 0); $d = DlF 'TstMotorRig.dFltStop'
  DlCheck "M7a feedback stuck after the stop: FaultCode $(DlI 'TstMotor.FaultCode') (2) $d s after the stop (FbTime 5 +-0.5, + 1 cycle), Out off" ((DlI 'TstMotor.FaultCode') -eq 2 -and (DlNear $d 5.0 0.6) -and -not (DlB 'TstMotor.Out'))
  DlPulse 'TstMotor.OpReset'; SimSleep 0.5
  DlCheck 'M7b reset with the feedback still there: fault stays' ((DlB 'TstMotor.Fault') -and (DlI 'TstMotor.FaultCode') -eq 2)
  DlSetB 'TstMotorRig.FbOn' $false; SimSleep 0.5; DlPulse 'TstMotor.OpReset'; SimSleep 0.5
  DlCheck 'M7c feedback gone, reset: cleared, off' (-not (DlB 'TstMotor.Fault') -and -not (DlB 'TstMotor.Out'))
  DlPulse 'TstMotor.OpStart'; [void](SimWait { DlB 'TstMotor.Running' } 5 1)
  DlSetB 'TstMotorRig.Ovl' $true; [void](SimWait { DlB 'TstMotor.Fault' } 3 0); SimSleep 0.3; $d = DlF 'TstMotorRig.dFltHook'
  DlCheck "M7d overload relay: FaultCode $(DlI 'TstMotor.FaultCode') (4) $d s after it opened (at once: 1 cycle), Out off" ((DlI 'TstMotor.FaultCode') -eq 4 -and $d -ge 0 -and $d -le 0.15 -and -not (DlB 'TstMotor.Out'))
  DlPulse 'TstMotor.OpReset'; SimSleep 0.5
  DlCheck 'M7e reset with the relay still open: fault stays' ((DlB 'TstMotor.Fault') -and (DlI 'TstMotor.FaultCode') -eq 4)
  DlSetB 'TstMotorRig.Ovl' $false; SimSleep 0.5; DlPulse 'TstMotor.OpReset'; SimSleep 2
  DlCheck 'M7f relay closed, reset: cleared, Man: stays off' (-not (DlB 'TstMotor.Fault') -and -not (DlB 'TstMotor.Out'))
  # one acknowledgement: a new fault -> unacknowledged, AckCtl 0; the HMI list writes a bit into AckIn -> acknowledged
  DlSetB 'TstMotorRig.Ovl' $true; [void](SimWait { DlB 'TstMotor.Fault' } 3 0); SimSleep 0.3; $c0 = DlW 'TstMotor.AckCtl'; $u0 = ((DlW 'TstMotor.Status') -band 64) -ne 0
  $sim.WriteUInt16('TstMotor.AckIn', [uint16]4); SimSleep 0.5
  DlCheck "M7g new fault: Status bit 6 $u0, AckCtl $c0 (0); AckIn bit 2 written: bit 6 cleared, AckIn $(DlW 'TstMotor.AckIn') (0), AckCtl $(DlW 'TstMotor.AckCtl') (65535), the fault stays" ($u0 -and $c0 -eq 0 -and ((DlW 'TstMotor.Status') -band 64) -eq 0 -and (DlW 'TstMotor.AckIn') -eq 0 -and (DlW 'TstMotor.AckCtl') -eq 65535 -and (DlB 'TstMotor.Fault'))
  DlSetB 'TstMotorRig.Ovl' $false; SimSleep 0.5; DlPulse 'TstMotor.OpReset'
  DlSave }

function DlM8 { DlBegin 'M8' 'permissive blocks a start (Man, Auto) but never stops; LocStop; start limit on local starts' $DlMW
  DlMotorHome; DlSetB 'TstMotor.Perm2' $false; DlSetI 'TstMotor.OpMode' 1; DlPulse 'TstMotor.OpStart'; SimSleep 3
  DlCheck 'M8a Man, Perm2 0: OpStart refused' (-not (DlB 'TstMotor.Out') -and -not (DlB 'TstMotor.Running'))
  DlSetB 'TstMotor.AutoCmd' $true; DlSetI 'TstMotor.OpMode' 2; SimSleep 3
  DlCheck 'M8b Auto, AutoCmd 1, Perm2 0: no start' (-not (DlB 'TstMotor.Out'))
  DlSetB 'TstMotor.Perm2' $true; $a = SimWait { DlB 'TstMotor.Running' } 5 0
  DlSetB 'TstMotor.Perm2' $false; SimSleep 3
  DlCheck "M8c Perm2 1: starts ($a s); Perm2 0 while running: runs on, FirstOut $(DlI 'TstMotor.FirstOut') (0)" ($a -ge 0 -and (DlB 'TstMotor.Out') -and (DlB 'TstMotor.Running') -and (DlI 'TstMotor.FirstOut') -eq 0)
  DlSetB 'TstMotor.Perm2' $true; DlSetB 'TstMotor.AutoCmd' $false; [void](SimWait { -not (DlB 'TstMotor.Running') } 5 0)
  # Local: LocStop stops; start limit 2 per 60 s also on local starts
  DlSetI 'TstMotor.MaxStarts' 2; DlSetF 'TstMotor.StartWin' 60; SimSleep 61
  DlSetB 'TstMotor.LocRem' $false; SimSleep 0.5
  DlSetB 'TstMotor.LocStart' $true; $b = SimWait { DlB 'TstMotor.Running' } 5 0; DlSetB 'TstMotor.LocStart' $false
  DlSetB 'TstMotor.LocStop' $false; SimSleep 0.3; $o = DlB 'TstMotor.Out'; DlSetB 'TstMotor.LocStop' $true; SimSleep 2
  DlCheck "M8d Local start ($b s); LocStop pressed: Out $o (off within 0.3 s), released: stays off" ($b -ge 0 -and -not $o -and -not (DlB 'TstMotor.Out'))
  DlSetB 'TstMotor.LocStart' $true; SimSleep 2; DlSetB 'TstMotor.LocStart' $false; $c2 = DlB 'TstMotor.Out'
  DlSetB 'TstMotor.LocStop' $false; SimSleep 2; DlSetB 'TstMotor.LocStop' $true; SimSleep 0.5
  DlSetB 'TstMotor.LocStart' $true; SimSleep 2; DlSetB 'TstMotor.LocStart' $false
  DlCheck "M8e start limit 2 per 60 s in Local: 2nd start $c2, 3rd refused (Out $(DlB 'TstMotor.Out')), StartInh, wait $(DlF 'TstMotor.StartWait') s" ($c2 -and -not (DlB 'TstMotor.Out') -and (DlB 'TstMotor.StartInh') -and (DlF 'TstMotor.StartWait') -gt 0)
  DlSetB 'TstMotor.LocRem' $true; DlSetI 'TstMotor.MaxStarts' 0; DlSetF 'TstMotor.StartWin' 3600
  DlSave }

function DlM9 { DlBegin 'M9' 'LocStart held through a trip and its reset; ResetIn acts on its rising edge' $DlMW
  DlMotorHome; DlSetB 'TstMotor.LocRem' $false; SimSleep 0.5; DlSetB 'TstMotor.LocStart' $true
  $a = SimWait { DlB 'TstMotor.Running' } 5 0
  DlSetB 'TstMotor.SafIlk1' $false; SimSleep 0.5; DlSetB 'TstMotor.SafIlk1' $true; SimSleep 0.5
  DlCheck "M9a Local start ($a s), SafIlk1 0: Tripped, off; LocStart still held" ($a -ge 0 -and (DlB 'TstMotor.Tripped') -and -not (DlB 'TstMotor.Out'))
  DlPulse 'TstMotor.OpReset'; SimSleep 3
  DlCheck 'M9b reset with LocStart held: trip cleared, stays off (no edge)' (-not (DlB 'TstMotor.Tripped') -and -not (DlB 'TstMotor.Out'))
  DlSetB 'TstMotor.LocStart' $false; SimSleep 0.5; DlSetB 'TstMotor.LocStart' $true; $b = SimWait { DlB 'TstMotor.Out' } 3 0; DlSetB 'TstMotor.LocStart' $false
  DlCheck "M9c released and pressed again: starts ($b s)" ($b -ge 0)
  DlSetB 'TstMotor.LocStop' $false; SimSleep 1; DlSetB 'TstMotor.LocStop' $true; DlSetB 'TstMotor.LocRem' $true
  # ResetIn (field reset button): a rising edge resets; held, it does nothing more
  DlSetI 'TstMotor.OpMode' 1; DlSetB 'TstMotor.SafIlk2' $false; SimSleep 0.5
  DlSetB 'TstMotor.ResetIn' $true; SimSleep 1
  DlCheck "M9d stopped motor, SafIlk2 0: Tripped, FirstOut $(DlI 'TstMotor.FirstOut') (2, recorded while stopped); ResetIn pressed while SafIlk2 is still 0: stays Tripped" ((DlB 'TstMotor.Tripped') -and (DlI 'TstMotor.FirstOut') -eq 2)
  DlSetB 'TstMotor.SafIlk2' $true; SimSleep 1
  DlCheck 'M9e SafIlk2 healthy, ResetIn still held: stays Tripped (edge only)' (DlB 'TstMotor.Tripped')
  DlSetB 'TstMotor.ResetIn' $false; SimSleep 0.5; DlSetB 'TstMotor.ResetIn' $true; SimSleep 1; DlSetB 'TstMotor.ResetIn' $false
  DlCheck 'M9f ResetIn released and pressed: trip cleared, FirstOut 0, Man: no start' (-not (DlB 'TstMotor.Tripped') -and (DlI 'TstMotor.FirstOut') -eq 0 -and -not (DlB 'TstMotor.Out'))
  DlSave }

function DlS1 { DlBegin 'S1' 'MOTOR Sim: Man start' $DlMW
  DlMotorHome; $st0 = DlD 'TstMotor.Starts'; $h0 = DlF 'TstMotor.RunHrs'
  # the 1 s of the simulated feedback is timed from outside: at scale 1 (one poll at scale 20 is 0.8 CPU s)
  DlSetB 'TstMotor.Sim' $true; DlSetI 'TstMotor.OpMode' 1; $sc = $sim.ScaleFactor; SimSpeed 1 | Out-Null
  DlSetB 'TstMotor.OpStart' $true; $a = SimWait { DlB 'TstMotor.Running' } 5 0; SimSpeed $sc | Out-Null; SimSleep 10
  DlCheck "S1a simulated feedback after $a s (1 s +-0.1, + 1 cycle and one read: 0.9 .. 1.3, scale 1), Out held 0, Status bit 5, no fault" ($a -ge 0.9 -and $a -le 1.3 -and -not (DlB 'TstMotor.Out') -and -not (DlB 'TstMotor.Fault') -and ((DlW 'TstMotor.Status') -band 32) -ne 0)
  DlCheck 'S1b counters frozen' ((DlD 'TstMotor.Starts') -eq $st0 -and (DlF 'TstMotor.RunHrs') -eq $h0)
  DlPulse 'TstMotor.OpStop'; [void](SimWait { -not (DlB 'TstMotor.Running') } 5 0); DlSetB 'TstMotor.Sim' $false
  DlSave }

# ================= stage 2: VALVE =================
$global:DlVW = 'TstValve.Out','TstValve.Opened','TstValve.Closed','TstValve.Fault','TstValve.FaultCode','TstValve.FirstOut','TstValve.Mode','TstValveRig.Pos','TstValveRig.ZSO','TstValveRig.ZSC'
function DlV1 { DlBegin 'V1' 'Auto open, ZSO stuck at 0' $DlVW
  DlValveHome; DlSetB 'TstValveRig.ZsoOff' $true; DlSetB 'TstValve.AutoCmd' $true
  [void](SimWait { DlB 'TstValve.Fault' } 25 0); $d = DlF 'TstValveRig.dFltCmd'
  DlCheck "V1a FaultCode $(DlI 'TstValve.FaultCode') after $d s (15 +-1), Out to fail position (de-energised)" ((DlI 'TstValve.FaultCode') -eq 1 -and (DlNear $d 15 1.1) -and -not (DlB 'TstValve.Out'))
  $c = SimWait { DlB 'TstValve.Closed' } 15 0
  DlCheck "V1b closed $c s later" ($c -ge 0)
  DlSetB 'TstValveRig.ZsoOff' $false; DlSetB 'TstValve.AutoCmd' $false; DlPulse 'TstValve.OpReset'
  DlCheck 'V1c reset at the fail position: cleared' (-not (DlB 'TstValve.Fault'))
  DlSave }

function DlV2 { DlBegin 'V2' 'Man open, Ilk2 0, then 1' $DlVW
  DlValveHome; DlSetI 'TstValve.OpMode' 1; DlPulse 'TstValve.OpOpen'; $a = SimWait { DlB 'TstValve.Opened' } 15 0
  DlSetB 'TstValve.Ilk2' $false; SimSleep 0.5; $d = DlF 'TstValveRig.dOutIlk'
  DlCheck "V2a opened after $a s; Ilk2 0: Out to fail position $d s later (1 cycle), FirstOut $(DlI 'TstValve.FirstOut') (2)" ($a -ge 0 -and -not (DlB 'TstValve.Out') -and $d -ge 0 -and $d -le 0.15 -and (DlI 'TstValve.FirstOut') -eq 2)
  DlSetB 'TstValve.Ilk2' $true; SimSleep 10
  DlCheck 'V2b Ilk2 1: stays closed (Man waits for the operator)' (-not (DlB 'TstValve.Out') -and (DlB 'TstValve.Closed'))
  DlPulse 'TstValve.OpOpen'; $b = SimWait { DlB 'TstValve.Opened' } 15 0
  DlCheck "V2c OpOpen: opened after $b s, FirstOut 0" ($b -ge 0 -and (DlI 'TstValve.FirstOut') -eq 0)
  DlSetI 'TstValve.OpMode' 2
  DlSave }

function DlV3 { DlBegin 'V3' 'both limit switches made; then a reached end position lost (code 4)' ($DlVW + 'TstValveRig.dFltHook')
  DlValveHome; DlSetB 'TstValveRig.BothOn' $true; [void](SimWait { DlB 'TstValve.Fault' } 5 0); SimSleep 0.3; $a = DlF 'TstValveRig.dFltHook'
  DlCheck "V3a both limits: FaultCode $(DlI 'TstValve.FaultCode') (3) $a s after both made (1 s, + 1 cycle)" ((DlI 'TstValve.FaultCode') -eq 3 -and (DlNear $a 1.0 0.2))
  DlPulse 'TstValve.OpReset'
  DlCheck 'V3b reset with both still made: stays' (DlB 'TstValve.Fault')
  DlSetB 'TstValveRig.BothOn' $false; [void](SimWait { DlB 'TstValve.Closed' } 5 0.5)   # the rig makes the closed limit again first
  DlPulse 'TstValve.OpReset'
  DlCheck 'V3c cause gone (closed limit back), reset: cleared' (-not (DlB 'TstValve.Fault'))
  DlSetB 'TstValve.AutoCmd' $true; [void](SimWait { DlB 'TstValve.Opened' } 15 1)
  DlSetB 'TstValveRig.ZsoOff' $true; [void](SimWait { DlB 'TstValve.Fault' } 5 0); SimSleep 0.3; $d = DlF 'TstValveRig.dFltHook'
  DlCheck "V3d open limit lost uncommanded: FaultCode $(DlI 'TstValve.FaultCode') (4) $d s after it was lost (2 s, + 1 cycle)" ((DlI 'TstValve.FaultCode') -eq 4 -and (DlNear $d 2.0 0.2))
  DlSetB 'TstValveRig.ZsoOff' $false; DlSetB 'TstValve.AutoCmd' $false; [void](SimWait { DlB 'TstValve.Closed' } 15 0); DlPulse 'TstValve.OpReset'
  DlSave }

function DlV4 { DlBegin 'V4' 'Auto close, ZSC never makes (fault 2)' ($DlVW + 'TstValveRig.dFltCmd')
  DlValveHome; DlSetB 'TstValve.AutoCmd' $true; [void](SimWait { DlB 'TstValve.Opened' } 15 0.5)
  DlSetB 'TstValveRig.ZscOff' $true; DlSetB 'TstValve.AutoCmd' $false
  [void](SimWait { DlB 'TstValve.Fault' } 25 0); $d = DlF 'TstValveRig.dFltCmd'
  DlCheck "V4a FaultCode $(DlI 'TstValve.FaultCode') (2) $d s after the close command (15 +-1), Out at fail position" ((DlI 'TstValve.FaultCode') -eq 2 -and (DlNear $d 15 1.1) -and -not (DlB 'TstValve.Out'))
  DlPulse 'TstValve.OpReset'
  DlCheck 'V4b reset without the closed limit: fault stays' (DlB 'TstValve.Fault')
  DlSetB 'TstValveRig.ZscOff' $false; [void](SimWait { DlB 'TstValve.Closed' } 5 0); DlSetB 'TstValve.ResetIn' $true; SimSleep 0.5
  DlCheck 'V4c closed limit back, ResetIn rising edge: cleared, acknowledged (Status bit 6 off)' (-not (DlB 'TstValve.Fault') -and ((DlW 'TstValve.Status') -band 64) -eq 0)
  DlSetB 'TstValve.ResetIn' $false
  DlSave }

function DlV5 { DlBegin 'V5' 'FailPos 1 (fail open): closed in Auto, Ilk1 0, healed; TravTime 0.5 limited' ($DlVW + 'TstValve.ParLim','TstValve.Status')
  DlValveHome; DlSetB 'TstValve.FailPos' $true; $a = SimWait { DlB 'TstValve.Closed' } 5 1
  DlCheck "V5a fail open, Auto closed: solenoid energised (Out $(DlB 'TstValve.Out')), Closed" ((DlB 'TstValve.Out') -and (DlB 'TstValve.Closed'))
  DlSetB 'TstValve.Ilk1' $false; SimSleep 0.3; $o = DlB 'TstValve.Out'; $b = SimWait { DlB 'TstValve.Opened' } 15 0
  DlCheck "V5b Ilk1 0: de-energised ($o) and opens to its fail position after $b s, FirstOut $(DlI 'TstValve.FirstOut') (1)" (-not $o -and $b -ge 0 -and (DlI 'TstValve.FirstOut') -eq 1)
  DlSetB 'TstValve.Ilk1' $true; $c = SimWait { DlB 'TstValve.Closed' } 15 0
  DlCheck "V5c healed: Auto closes again after $c s, energised, FirstOut 0" ($c -ge 0 -and (DlB 'TstValve.Out') -and (DlI 'TstValve.FirstOut') -eq 0)
  DlSetF 'TstValve.TravTime' 0.05; SimSleep 0.5
  DlCheck "V5d TravTime 0.05 (below one cycle): taken as 0.1 s and shown: ParLim, Status $(DlW 'TstValve.Status') bit 10" ((DlB 'TstValve.ParLim') -and ((DlW 'TstValve.Status') -band 1024) -ne 0 -and -not (DlB 'TstValve.Fault'))
  DlSetF 'TstValve.TravTime' 15; DlSetB 'TstValve.FailPos' $false; [void](SimWait { DlB 'TstValve.Closed' } 15 1)
  DlSave }

function DlS2 { DlBegin 'S2' 'VALVE Sim: Auto open and close' $DlVW
  DlValveHome; DlSetB 'TstValve.Sim' $true; DlSetB 'TstValve.AutoCmd' $true
  $a = SimWait { DlB 'TstValve.Opened' } 10 0
  DlCheck "S2a simulated ZSO after $a s (5), Out held 0, rig stem not moved" ($a -ge 4 -and $a -le 6 -and -not (DlB 'TstValve.Out') -and (DlF 'TstValveRig.Pos') -lt 1)
  DlSetB 'TstValve.AutoCmd' $false; $b = SimWait { DlB 'TstValve.Closed' } 10 0
  DlCheck "S2b simulated ZSC after $b s, no fault" ($b -ge 4 -and $b -le 6 -and -not (DlB 'TstValve.Fault'))
  DlSetB 'TstValve.Sim' $false
  DlSave }

# ================= stage 2: ANALOG =================
$global:DlAW = 'TstAnalog.Raw','TstAnalog.Pv','TstAnalog.Bad','TstAnalog.HH','TstAnalog.H','TstAnalog.L','TstAnalog.LL','TstAnalog.AlmHH','TstAnalog.AlmH','TstAnalog.AlmBad','TstAnalogRig.dThr','TstAnalogRig.dBad','TstAnalogRig.dH','TstAnalogRig.dHH'
function DlA1 { DlBegin 'A1' 'Raw 4 / 12 / 20 mA; step 4 -> 20 mA (FiltT 2 s)' $DlAW
  DlAnalogHome
  $ok = $true; $txt = ''
  foreach($pair in @(@(4, 0), @(12, 50), @(20, 100))){
    DlSetF 'TstAnalog.Raw' $pair[0]; SimSleep 20; $v = DlF 'TstAnalog.Pv'; $txt += " $($pair[0]) mA -> $v"
    if(-not (DlNear $v $pair[1] 0.1)){ $ok = $false } }
  DlCheck "A1a scaling:$txt (0 / 50 / 100 +-0.1)" $ok
  DlSetF 'TstAnalog.Raw' 4; SimSleep 20; DlSetF 'TstAnalogRig.Thr' 63.2; DlSetF 'TstAnalog.Raw' 20
  [void](SimWait { (DlF 'TstAnalogRig.dThr') -ge 0 } 10 0); $d = DlF 'TstAnalogRig.dThr'
  DlCheck "A1b 63.2 % of the step after $d s (2 +-0.2, + 1 cycle)" (DlNear $d 2.0 0.3)
  DlSetF 'TstAnalog.Raw' 12
  DlSave }

function DlA2 { DlBegin 'A2' 'FiltT 0; 81 % for 4 s, 79.5, 81 for 6 s, 79.5, 78.9' $DlAW
  DlAnalogHome; DlSetF 'TstAnalog.FiltT' 0; SimSleep 1
  DlSetF 'TstAnalog.Raw' (DlMa 81); SimSleep 4
  DlCheck 'A2a 81 % for 4 s: no H' (-not (DlB 'TstAnalog.H'))
  DlSetF 'TstAnalog.Raw' (DlMa 79.5); SimSleep 0.5; DlSetF 'TstAnalog.Raw' (DlMa 81)
  [void](SimWait { DlB 'TstAnalog.H' } 8 0); $d = DlF 'TstAnalogRig.dH'; SimSleep ([Math]::Max(0.1, 6 - $d))
  DlCheck "A2b dip to 79.5 restarted the delay: H $d s after the second 81 % (5 +-0.2, + 1 cycle)" ((DlB 'TstAnalog.H') -and (DlNear $d 5.0 0.3))
  DlSetF 'TstAnalog.Raw' (DlMa 79.5); SimSleep 2
  DlCheck 'A2c 79.5 % (within the hysteresis): H held' (DlB 'TstAnalog.H')
  DlSetF 'TstAnalog.Raw' (DlMa 78.9); SimSleep 0.3
  DlCheck 'A2d 78.9 %: H cleared' (-not (DlB 'TstAnalog.H'))
  DlSetF 'TstAnalog.FiltT' 2; DlSetF 'TstAnalog.Raw' 12
  DlSave }

function DlA3 { DlBegin 'A3' '91 % for 1.5 s; then Supp 1 and 91 % for 3 s (FiltT 0)' $DlAW
  DlAnalogHome; DlSetF 'TstAnalog.FiltT' 0; SimSleep 1
  # at scale 20 one outside poll is 0.8 CPU s, so "1.5 s" could be 2.3: this part runs at scale 1
  $sc = $sim.ScaleFactor; SimSpeed 1 | Out-Null
  DlSetF 'TstAnalog.Raw' (DlMa 91); SimSleep 1.5; $hh = DlB 'TstAnalog.HH'; DlSetF 'TstAnalog.Raw' 12; SimSleep 1
  SimSpeed $sc | Out-Null
  DlCheck "A3a 91 % for 1.5 s (scale 1): no HH" (-not $hh)
  DlSetB 'TstAnalog.Supp' $true; DlSetF 'TstAnalog.Raw' (DlMa 91); SimSleep 3
  DlCheck "A3b suppressed, 91 % for 3 s: HH 1 after $(DlF 'TstAnalogRig.dHH') s, AlmHH 0, Status bit 8" ((DlB 'TstAnalog.HH') -and -not (DlB 'TstAnalog.AlmHH') -and ((DlW 'TstAnalog.Status') -band 256) -ne 0)
  DlSetF 'TstAnalog.Raw' 12; DlSetB 'TstAnalog.Supp' $false; DlSetF 'TstAnalog.FiltT' 2
  DlSave }

function DlA4 { DlBegin 'A4' 'Raw 3.0 mA (wire break) from 50 %' $DlAW
  DlAnalogHome; $v0 = DlF 'TstAnalog.Pv'
  DlSetF 'TstAnalog.Raw' 3.0; [void](SimWait { DlB 'TstAnalog.Bad' } 3 0); SimSleep 1; $d = DlF 'TstAnalogRig.dBad'
  DlCheck "A4a Bad after $d s (0.5 +-0.2), Pv held $v0 -> $(DlF 'TstAnalog.Pv'), AlmBad, no limit alarm" ((DlNear $d 0.5 0.3) -and (DlNear (DlF 'TstAnalog.Pv') $v0 0.01) -and (DlB 'TstAnalog.AlmBad') -and -not (DlB 'TstAnalog.AlmL') -and -not (DlB 'TstAnalog.AlmLL') -and -not (DlB 'TstAnalog.L'))
  DlSetF 'TstAnalog.Raw' 12; $g = SimWait { -not (DlB 'TstAnalog.Bad') } 3 0
  DlCheck "A4b healed: good again after $g s" ($g -ge 0)
  DlSave }

function DlA5 { DlBegin 'A5' 'bad with SubstMode 1 (SubstVal 10) while H is set: Pv substituted, H held, no L; RawHi = RawLo, limits out of order' ($DlAW + 'TstAnalog.L','TstAnalog.ParLim','TstAnalog.Status')
  DlAnalogHome; DlSetF 'TstAnalog.FiltT' 0; DlSetF 'TstAnalog.Raw' (DlMa 85); [void](SimWait { DlB 'TstAnalog.H' } 10 0)
  DlSetI 'TstAnalog.SubstMode' 1; DlSetF 'TstAnalog.SubstVal' 10; DlSetF 'TstAnalog.Raw' 3.0
  [void](SimWait { DlB 'TstAnalog.Bad' } 3 0); SimSleep 10
  DlCheck "A5a bad, SubstMode 1: Pv $(DlF 'TstAnalog.Pv') (10), H held ($(DlB 'TstAnalog.H')), L $(DlB 'TstAnalog.L') (no delay runs while bad, DlyHL 5 s over), AlmBad" ((DlNear (DlF 'TstAnalog.Pv') 10 0.01) -and (DlB 'TstAnalog.H') -and -not (DlB 'TstAnalog.L') -and (DlB 'TstAnalog.AlmBad'))
  DlSetF 'TstAnalog.Raw' (DlMa 85); [void](SimWait { -not (DlB 'TstAnalog.Bad') } 3 0); SimSleep 1
  DlCheck "A5b healed: Pv $(DlF 'TstAnalog.Pv') (85, measured), H still set, L 0" ((DlNear (DlF 'TstAnalog.Pv') 85 0.1) -and (DlB 'TstAnalog.H') -and -not (DlB 'TstAnalog.L'))
  DlSetI 'TstAnalog.SubstMode' 0; DlSetF 'TstAnalog.Raw' 12; SimSleep 1
  DlSetF 'TstAnalog.RawHi' 4; SimSleep 0.5
  DlCheck "A5c RawHi = RawLo: Pv $(DlF 'TstAnalog.Pv') = EuLo (0), ParLim, Status bit 10" ((DlNear (DlF 'TstAnalog.Pv') 0 0.01) -and (DlB 'TstAnalog.ParLim') -and ((DlW 'TstAnalog.Status') -band 1024) -ne 0)
  DlSetF 'TstAnalog.RawHi' 20; DlSetF 'TstAnalog.LimH' 95; SimSleep 0.5
  DlCheck "A5d LimH 95 above LimHH 90: ParLim, Status bit 10" ((DlB 'TstAnalog.ParLim') -and ((DlW 'TstAnalog.Status') -band 1024) -ne 0)
  DlSetF 'TstAnalog.LimH' 80; SimSleep 0.5
  DlCheck 'A5e parameters back: ParLim gone' (-not (DlB 'TstAnalog.ParLim'))
  DlSetF 'TstAnalog.FiltT' 2
  DlSave }

function DlS3 { DlBegin 'S3' 'ANALOG Sim: SimVal 85 with the raw signal at 3 mA' $DlAW
  # the H delay (5 s) is timed from the Sim switch, at scale 1 (an outside poll at scale 20 is 0.8 CPU s)
  DlAnalogHome; $sc = $sim.ScaleFactor; SimSpeed 1 | Out-Null
  DlSetF 'TstAnalog.Raw' 3.0; DlSetF 'TstAnalog.SimVal' 85; SimSleep 1
  DlSetB 'TstAnalog.Sim' $true; $h = SimWait { DlB 'TstAnalog.H' } 10 0
  SimSpeed $sc | Out-Null
  DlCheck "S3a Pv = SimVal $(DlF 'TstAnalog.Pv'), not Bad, Status bit 5" ((DlNear (DlF 'TstAnalog.Pv') 85 0.01) -and -not (DlB 'TstAnalog.Bad') -and ((DlW 'TstAnalog.Status') -band 32) -ne 0)
  DlCheck "S3b limits work on the simulated value: H $h s after Sim on (5 +-0.2, + 1 cycle, scale 1)" (DlNear $h 5.0 0.3)
  DlSetB 'TstAnalog.Sim' $false; DlSetF 'TstAnalog.Raw' 12
  DlSave }

# ================= stage 2: PID =================
$global:DlPW = 'TstPid.Pv','TstPid.Sp','TstPid.Out','TstPid.Mode','TstPid.Err','TstPid.Integ','TstPid.AtLim','TstPid.OpOut','TstPid.OpSp','TstPidM.Out','TstPidM.Mode','TstPidRig.MaxStep','TstPidRig.dLeave'
function DlP2 { DlBegin 'P2' 'Man 40 % with Pv 10 off Sp -> Auto; Auto -> Man' $DlPW
  DlPidHome; DlSetF 'TstPid.OpOut' 40; DlSetF 'TstPid.Pv' 60; SimSleep 1
  DlPulse 'TstPidRig.ClrStep'; DlSetI 'TstPid.OpMode' 2; SimSleep 3
  DlCheck "P2a Man -> Auto: largest step $(DlF 'TstPidRig.MaxStep') % (< 0.5), Out $(DlF 'TstPid.Out')" ((DlF 'TstPidRig.MaxStep') -lt 0.5 -and (DlI 'TstPid.Mode') -eq 2 -and (DlNear (DlF 'TstPid.Out') 40 1))
  SimSleep 20; DlPulse 'TstPidRig.ClrStep'; DlSetI 'TstPid.OpMode' 1; SimSleep 3
  DlCheck "P2b Auto -> Man: largest step $(DlF 'TstPidRig.MaxStep') %, OpOut takes Out $(DlF 'TstPid.OpOut')" ((DlF 'TstPidRig.MaxStep') -lt 0.5 -and (DlNear (DlF 'TstPid.OpOut') (DlF 'TstPid.Out') 0.01))
  DlSave }

function DlP3 { DlBegin 'P3' 'fixed error +20 % until Out at OutHi 300 s, then reversed' $DlPW
  DlPidHome; DlSetF 'TstPid.OpOut' 50; SimSleep 0.5; DlSetI 'TstPid.OpMode' 2; SimSleep 1
  DlSetF 'TstPid.Pv' 70; $a = SimWait { (DlF 'TstPid.Out') -ge 100 } 200 0
  SimSleep 300; $i1 = DlF 'TstPid.Integ'; SimSleep 20; $i2 = DlF 'TstPid.Integ'
  DlCheck "P3a at OutHi after $a s, held 300 s: I $i1 -> $i2 (frozen), AtLim" ($a -ge 0 -and (DlNear $i1 $i2 0.001) -and (DlB 'TstPid.AtLim') -and $i1 -le 100 - 2 * 20 + 0.1)
  DlSetF 'TstPid.Pv' 30; [void](SimWait { (DlF 'TstPidRig.dLeave') -ge 0 } 30 0); $d = DlF 'TstPidRig.dLeave'
  DlCheck "P3b reversed: leaves OutHi after $d s (< 5)" ($d -ge 0 -and $d -lt 5)
  DlSave }

function DlP4 { DlBegin 'P4' 'OpSp 50 -> 70 (SpRate 10 /min)' $DlPW
  DlPidHome; DlSetF 'TstPid.OpOut' 50; SimSleep 0.5; DlSetI 'TstPid.OpMode' 2; SimSleep 1; DlPulse 'TstPidRig.ClrStep'
  DlSetF 'TstPid.OpSp' 70; $a = SimWait { (DlF 'TstPid.Sp') -ge 69.99 } 200 0
  DlCheck "P4 Sp at 70 after $a s (120 +-6), largest output step $(DlF 'TstPidRig.MaxStep') % (no jump)" ((DlNear $a 120 6) -and (DlF 'TstPidRig.MaxStep') -lt 0.5)
  DlSave }

function DlC1 { DlBegin 'C1' 'cascade: master TstPidM -> slave TstPid.SpExt; tracking while the slave is not in Cas' $DlPW
  DlPidHome; DlSetI 'TstPid.OpMode' 2; SimSleep 2
  DlCheck "C1a slave Auto: master tracks the slave set value (Status $(DlW 'TstPidM.Status'): bit 8, Mode $(DlI 'TstPidM.Mode') stays 2, Out $(DlF 'TstPidM.Out'))" ((((DlW 'TstPidM.Status') -band 256) -ne 0) -and (DlI 'TstPidM.Mode') -eq 2 -and (DlNear (DlF 'TstPidM.Out') (DlF 'TstPid.Sp') 0.01))
  $sp0 = DlF 'TstPid.Sp'; DlPulse 'TstPidRig.ClrStep'; DlSetI 'TstPid.OpMode' 3; SimSleep 2
  DlCheck "C1b slave to Cas: Sp $sp0 -> $(DlF 'TstPid.Sp') (no jump), Status bit 9, master in Auto (not tracking), output step $(DlF 'TstPidRig.MaxStep')" ((DlNear (DlF 'TstPid.Sp') $sp0 0.3) -and (DlI 'TstPid.Mode') -eq 3 -and ((DlW 'TstPid.Status') -band 512) -ne 0 -and (DlI 'TstPidM.Mode') -eq 2 -and ((DlW 'TstPidM.Status') -band 256) -eq 0 -and (DlF 'TstPidRig.MaxStep') -lt 0.5)
  DlSetF 'TstPidM.Pv' 60; SimSleep 60
  DlCheck "C1c master error +10 %: master Out $(DlF 'TstPidM.Out'), slave Sp follows (ramped) to $(DlF 'TstPid.Sp')" ((DlF 'TstPidM.Out') -gt $sp0 + 5 -and (DlF 'TstPid.Sp') -gt $sp0 + 5)
  DlSetI 'TstPid.OpMode' 2; SimSleep 1
  DlCheck "C1d slave leaves Cas: OpSp takes Sp ($(DlF 'TstPid.OpSp') / $(DlF 'TstPid.Sp')), master tracks again (Status bit 8)" ((DlNear (DlF 'TstPid.OpSp') (DlF 'TstPid.Sp') 0.2) -and ((DlW 'TstPidM.Status') -band 256) -ne 0)
  DlSetF 'TstPidM.Pv' 50
  DlSave }

function DlT1 { DlBegin 'T1' 'tracking 30 % in Auto, released' $DlPW
  DlPidHome; DlSetF 'TstPid.OpOut' 50; SimSleep 0.5; DlSetI 'TstPid.OpMode' 2; DlSetF 'TstPid.Pv' 55; SimSleep 1
  DlSetF 'TstPid.TrkVal' 30; DlSetB 'TstPid.TrkOn' $true; SimSleep 1
  DlCheck "T1a tracking: Out $(DlF 'TstPid.Out') = 30, Mode $(DlI 'TstPid.Mode') (2, the operator's), Status bit 8" ((DlNear (DlF 'TstPid.Out') 30 0.01) -and (DlI 'TstPid.Mode') -eq 2 -and ((DlW 'TstPid.Status') -band 256) -ne 0)
  DlPulse 'TstPidRig.ClrStep'; DlSetB 'TstPid.TrkOn' $false; SimSleep 3
  DlCheck "T1b released: back in Auto from 30 % without a jump (largest step $(DlF 'TstPidRig.MaxStep') %), bit 8 gone" ((DlI 'TstPid.Mode') -eq 2 -and ((DlW 'TstPid.Status') -band 256) -eq 0 -and (DlF 'TstPidRig.MaxStep') -lt 0.5)
  DlSave }

function DlP5 { DlBegin 'P5' 'reverse action (Dir 0): Auto at Pv = Sp 50, then Pv 60' $DlPW
  DlPidHome; DlSetB 'TstPid.Dir' $false; DlSetF 'TstPid.OpOut' 50; SimSleep 0.5; DlSetI 'TstPid.OpMode' 2; SimSleep 2
  DlSetF 'TstPid.Pv' 60; SimSleep 1; $o1 = DlF 'TstPid.Out'; SimSleep 10; $o2 = DlF 'TstPid.Out'
  DlCheck "P5a reverse: e $(DlF 'TstPid.Err') (-10), Out 50 -> $o1 (P step -20) -> $o2 after 10 s (I lowers it further)" ((DlNear (DlF 'TstPid.Err') -10 0.01) -and (DlNear $o1 30 0.5) -and $o2 -lt $o1 - 0.5)
  DlSetF 'TstPid.Pv' 50; DlSetB 'TstPid.Dir' $true
  DlSave }

function DlP6 { DlBegin 'P6' 'Ti 0 (no I) and Td: Pv 50 -> 55 with Td 0, then with Td 10 s' ($DlPW + 'TstPidRig.MaxOut')
  DlPidHome; DlSetF 'TstPid.Ti' 0; DlSetF 'TstPid.OpOut' 50; SimSleep 0.5; DlSetI 'TstPid.OpMode' 2; SimSleep 2
  DlPulse 'TstPidRig.ClrStep'; DlSetF 'TstPid.Pv' 55; SimSleep 2; $i1 = DlF 'TstPid.Integ'; $mx = DlF 'TstPidRig.MaxOut'; SimSleep 30
  DlCheck "P6a Ti 0, Td 0: Out $(DlF 'TstPid.Out') (60 = 50 + 2 x 5), highest $mx, I $i1 -> $(DlF 'TstPid.Integ') (fixed) after 30 s" ((DlNear (DlF 'TstPid.Out') 60 0.05) -and $mx -le 60.05 -and (DlNear $i1 (DlF 'TstPid.Integ') 0.001))
  DlSetF 'TstPid.Pv' 50; SimSleep 2; DlSetF 'TstPid.Td' 10; SimSleep 2
  DlPulse 'TstPidRig.ClrStep'; DlSetF 'TstPid.Pv' 55; SimSleep 1; $mx = DlF 'TstPidRig.MaxOut'
  $b = SimWait { DlNear (DlF 'TstPid.Out') 60 0.5 } 20 0
  DlCheck "P6b Td 10 s: D on the PV kicks the output to $mx (well above 60), back within 0.5 of 60 after $b s (D filter Td / 10 = 1 s)" ($mx -ge 90 -and $b -ge 0 -and $b -le 8)
  DlSetF 'TstPid.Td' 0; DlSetF 'TstPid.Ti' 120; DlSetF 'TstPid.Pv' 50
  DlSave }

function DlP7 { DlBegin 'P7' 'fixed error -20 % until Out at OutLo 300 s, then reversed; OutLo above OutHi' ($DlPW + 'TstPidRig.dLeaveLo','TstPid.ParLim','TstPid.Status')
  DlPidHome; DlSetF 'TstPid.OpOut' 50; SimSleep 0.5; DlSetI 'TstPid.OpMode' 2; SimSleep 1
  DlSetF 'TstPid.Pv' 30; $a = SimWait { (DlF 'TstPid.Out') -le 0 } 200 0
  SimSleep 300; $i1 = DlF 'TstPid.Integ'; SimSleep 20; $i2 = DlF 'TstPid.Integ'
  DlCheck "P7a at OutLo after $a s, held 300 s: I $i1 -> $i2 (frozen), AtLim" ($a -ge 0 -and (DlNear $i1 $i2 0.001) -and (DlB 'TstPid.AtLim') -and $i1 -le 2 * 20 + 0.1)
  DlSetF 'TstPid.Pv' 70; [void](SimWait { (DlF 'TstPidRig.dLeaveLo') -ge 0 } 30 0); $d = DlF 'TstPidRig.dLeaveLo'
  DlCheck "P7b reversed: leaves OutLo after $d s (< 5)" ($d -ge 0 -and $d -lt 5)
  DlSetF 'TstPid.OutLo' 60; DlSetF 'TstPid.OutHi' 40; SimSleep 1
  DlCheck "P7c OutLo 60 above OutHi 40: Out $(DlF 'TstPid.Out') (40), ParLim, Status bit 10" ((DlNear (DlF 'TstPid.Out') 40 0.01) -and (DlB 'TstPid.ParLim') -and ((DlW 'TstPid.Status') -band 1024) -ne 0)
  DlSetF 'TstPid.OutLo' 0; DlSetF 'TstPid.OutHi' 100; DlSetF 'TstPid.Pv' 50
  DlSave }

function DlP8 { DlBegin 'P8' 'deviation alarm: |e| 11 % in Auto (DevLim 10, DevDly 60 s); 9 %; restarted delay; Man' ($DlPW + 'TstPid.AlmDev','TstPidRig.dDev')
  DlPidHome; DlSetF 'TstPid.OpOut' 50; SimSleep 0.5; DlSetI 'TstPid.OpMode' 2; SimSleep 1
  DlSetF 'TstPid.Pv' 61; [void](SimWait { DlB 'TstPid.AlmDev' } 70 0); SimSleep 0.3; $d = DlF 'TstPidRig.dDev'
  DlCheck "P8a e 11 %: AlmDev $d s after the PV change (60 +-0.1, + 1 cycle), Status bit 6" ((DlNear $d 60 0.2) -and ((DlW 'TstPid.Status') -band 64) -ne 0)
  DlSetF 'TstPid.Pv' 59; SimSleep 0.3
  DlCheck 'P8b e 9 %: AlmDev cleared at once (no deadband, as the brief)' (-not (DlB 'TstPid.AlmDev'))
  DlPulse 'TstPid.OpReset'
  DlCheck "P8c OpReset: unacknowledged bit cleared (Status $(DlW 'TstPid.Status'))" (((DlW 'TstPid.Status') -band 64) -eq 0)
  DlSetF 'TstPid.Pv' 61; SimSleep 30; DlSetF 'TstPid.Pv' 59.5; SimSleep 1; DlSetF 'TstPid.Pv' 61
  [void](SimWait { DlB 'TstPid.AlmDev' } 70 0); SimSleep 0.3; $d2 = DlF 'TstPidRig.dDev'
  DlCheck "P8d a dip below DevLim restarts the delay: AlmDev $d2 s after the last change (60)" (DlNear $d2 60 0.2)
  DlSetI 'TstPid.OpMode' 1; SimSleep 70
  DlCheck 'P8e Man with e 11 % for 70 s: no AlmDev' (-not (DlB 'TstPid.AlmDev'))
  DlSetF 'TstPid.Pv' 50
  DlSave }

function DlP9 { DlBegin 'P9' 'BadAct 0: Auto, PV goes bad (output held), healed (bumpless)' $DlPW
  DlPidHome; DlSetI 'TstPid.BadAct' 0; DlSetF 'TstPid.OpOut' 50; SimSleep 0.5; DlSetI 'TstPid.OpMode' 2; DlSetF 'TstPid.Pv' 55; SimSleep 5
  $o = DlF 'TstPid.Out'; DlSetB 'TstPid.PvBad' $true; SimSleep 1; $o1 = DlF 'TstPid.Out'; SimSleep 20
  DlCheck "P9a PvBad with BadAct 0: Mode $(DlI 'TstPid.Mode') (2), Forced, Status bit 2, Out held $o -> $o1 -> $(DlF 'TstPid.Out')" ((DlI 'TstPid.Mode') -eq 2 -and ((DlW 'TstPid.Status') -band 4) -ne 0 -and (DlB 'TstPid.Forced') -and (DlNear $o1 $o 0.1) -and (DlNear (DlF 'TstPid.Out') $o1 0.001))
  DlPulse 'TstPidRig.ClrStep'; DlSetB 'TstPid.PvBad' $false; SimSleep 3
  DlCheck "P9b healed: Auto again from the held output, largest step $(DlF 'TstPidRig.MaxStep') % (< 0.5)" ((DlI 'TstPid.Mode') -eq 2 -and -not (DlB 'TstPid.Forced') -and (DlF 'TstPidRig.MaxStep') -lt 0.5)
  DlSetI 'TstPid.BadAct' 1; DlSetF 'TstPid.Pv' 50
  DlSave }

function DlP10 { DlBegin 'P10' 'LawRig: 32 cases beside the plain law; the measurement jumps 0.3 s before the integral is set, later one bad sample, both made in the CPU' @('LawRig.Case','LawRig.Jumps','LawRig.Samples','LawRig.Writes','LawRig.BadJump','LawRig.BadSample','LawRig.WorstJump','LawRig.WorstSample','LawRig.WorstCase')
  DlSetB 'LawRig.Run' $true; SimSleep 2; [void](SimWait { DlB 'LawRig.Done' } 700 5)
  DlCheck "P10a ran to the end: $(DlI 'LawRig.Case') cases (32), $(DlI 'LawRig.Jumps') jumps (32), $(DlI 'LawRig.Samples') bad samples (32), $(DlI 'LawRig.Writes') writes into the integral (8)" ((DlB 'LawRig.Done') -and (DlI 'LawRig.Case') -eq 32 -and (DlI 'LawRig.Jumps') -eq 32 -and (DlI 'LawRig.Samples') -eq 32 -and (DlI 'LawRig.Writes') -eq 8)
  DlCheck "P10b after the jump: $(DlI 'LawRig.BadJump') cases wrong, worst $(DlF 'LawRig.WorstJump') % (0.5)" ((DlI 'LawRig.BadJump') -eq 0)
  DlCheck "P10c after one bad sample: $(DlI 'LawRig.BadSample') cases wrong, worst $(DlF 'LawRig.WorstSample') % (0.5), case $(DlI 'LawRig.WorstCase')" ((DlI 'LawRig.BadSample') -eq 0)
  DlSave }

function DlP11 { DlBegin 'P11' 'VoteRig: one write of no number, infinity, 1E13, 1E11 and 0 into each copy of the integral, into Out and into outK, in three situations, beside a twin without the write; all in the CPU' @('VoteRig.Case','VoteRig.Writes','VoteRig.NoNum','VoteRig.Infin','VoteRig.AtLimit','VoteRig.Free','VoteRig.BadCases','VoteRig.Worst','VoteRig.WorstCase')
  DlSetB 'VoteRig.Run' $true; SimSleep 2; [void](SimWait { DlB 'VoteRig.Done' } 1300 5)
  DlCheck "P11a ran to the end: $(DlI 'VoteRig.Case') cases (75), $(DlI 'VoteRig.Writes') writes (75), of them $(DlI 'VoteRig.NoNum') no number (15), $(DlI 'VoteRig.Infin') infinity (15)" ((DlB 'VoteRig.Done') -and (DlI 'VoteRig.Case') -eq 75 -and (DlI 'VoteRig.Writes') -eq 75 -and (DlI 'VoteRig.NoNum') -eq 15 -and (DlI 'VoteRig.Infin') -eq 15)
  DlCheck "P11b the output was at its limit at the write in $(DlI 'VoteRig.AtLimit') cases (50), free at the end in $(DlI 'VoteRig.Free') (75)" ((DlI 'VoteRig.AtLimit') -eq 50 -and (DlI 'VoteRig.Free') -eq 75)
  $w = 0..2 | % { $s = $_; ($s * 25)..($s * 25 + 24) | % { DlF "VoteRig.DevC[$_]" } | Measure-Object -Maximum | % { $_.Maximum } }
  DlCheck "P11c off the twin: $(DlI 'VoteRig.BadCases') cases above 0.5 %, worst $(DlF 'VoteRig.Worst') % (case $(DlI 'VoteRig.WorstCase')); output staying at its limit $($w[0]) %, free $($w[1]) %, at its limit and jump to a free one $($w[2]) %; run again because the two blocks had counted different times: $(DlI 'VoteRig.Again') (at most 3)$(if((DlI 'VoteRig.Again') -gt 0){ ", the largest $(DlF 'VoteRig.AgainOff') % with $(DlF 'VoteRig.AgainMs') ms in case $(DlI 'VoteRig.AgainCase')" })" ((DlI 'VoteRig.BadCases') -eq 0 -and (DlI 'VoteRig.Again') -le 3)
  DlSave }

# every case of the last run of VoteRig: deviation, %, and the change of the time between the two calls, ms (not a test)
function DlVoteShow { "SHOWN VoteRig, case: % off the twin / ms: $((0..74 | % { "${_}: $([Math]::Round((DlF "VoteRig.DevC[$_]"), 3)) / $([Math]::Round((DlF "VoteRig.Skew[$_]"), 2))" }) -join '; ')" }
function DlP12 { DlBegin 'P12' 'VoteRig, second table: two copies of the integral written with no number, infinity or 1E13 in one write, the third is good; in three situations, beside a twin without the write; all in the CPU' @('VoteRig.Case','VoteRig.Writes','VoteRig.NoNum','VoteRig.Infin','VoteRig.AtLimit','VoteRig.Free','VoteRig.BadCases','VoteRig.Worst','VoteRig.WorstCase')
  DlSetB 'VoteRig.Pairs' $true; DlSetB 'VoteRig.Run' $true; SimSleep 2; [void](SimWait { DlB 'VoteRig.Done' } 600 5)
  DlCheck "P12a ran to the end: $(DlI 'VoteRig.Case') cases (27), $(DlI 'VoteRig.Writes') writes (27), of them $(DlI 'VoteRig.NoNum') no number (9), $(DlI 'VoteRig.Infin') infinity (9)" ((DlB 'VoteRig.Done') -and (DlI 'VoteRig.Case') -eq 27 -and (DlI 'VoteRig.Writes') -eq 27 -and (DlI 'VoteRig.NoNum') -eq 9 -and (DlI 'VoteRig.Infin') -eq 9)
  DlCheck "P12b the output was at its limit at the write in $(DlI 'VoteRig.AtLimit') cases (18), free at the end in $(DlI 'VoteRig.Free') (27)" ((DlI 'VoteRig.AtLimit') -eq 18 -and (DlI 'VoteRig.Free') -eq 27)
  $w = 0..2 | % { $s = $_; ($s * 9)..($s * 9 + 8) | % { DlF "VoteRig.DevC[$_]" } | Measure-Object -Maximum | % { $_.Maximum } }
  DlCheck "P12c off the twin: $(DlI 'VoteRig.BadCases') cases above 0.5 %, worst $(DlF 'VoteRig.Worst') % (case $(DlI 'VoteRig.WorstCase')); output staying at its limit $($w[0]) %, free $($w[1]) %, at its limit and jump to a free one $($w[2]) %; run again because the two blocks had counted different times: $(DlI 'VoteRig.Again') (at most 3)$(if((DlI 'VoteRig.Again') -gt 0){ ", the largest $(DlF 'VoteRig.AgainOff') % with $(DlF 'VoteRig.AgainMs') ms in case $(DlI 'VoteRig.AgainCase')" })" ((DlI 'VoteRig.BadCases') -eq 0 -and (DlI 'VoteRig.Again') -le 3)
  DlSetB 'VoteRig.Pairs' $false
  DlSave }

# kind: % of output off the twin that is right, for a wrong value too high: plain law, LibPid, behind LibAnalog without filter, with FiltT 2 s (the same table as START in lib_lessons.py)
$global:DlStart = @(
  @('Man to Auto, nothing wrong',0,0,0,0), @('Man to Auto, wrong in the call that starts',-20,0,0,0), @('Man to Auto, wrong one call before',0,0,0,0), @('Man to Auto, wrong in both (limit of LibPid alone)',-20,-20,0,0),
  @('end of tracking, wrong in the call that starts',-20,0,0,0), @('bad 2 s, value moved',0,6.32,6.13,6.13), @('bad 2 s, value moved, first good one wrong',-20,-1.04,6.13,6.13), @('last value before bad wrong',20,0,0,0),
  @('first call of a CPU start wrong (made by the rig)',-20,0,0,0), @('not called 5 s in Man, value moved',0,0,0,9.4), @('the same, first value after it wrong',-20,0,0,9.4), @('not called 5 s in Auto, value moved',0,0,0,0),
  @('bad 2 s, set value + 1 in the second good call (price)',0,0,2,2), @('value moves 0.5 per s through the start (price)',0,0.1,0.2,1.5), @('wrong before and after bad',0,-7.36,0,0),
  @('Sim switched off in the call that starts',0,0,0,0))
function DlP13 { DlBegin 'P13' 'StartRig: one wrong value, 10 too high and too low, at the start of LibPid, before and after a bad signal, after a CPU start and after 5 s without a call; alone and behind LibAnalog, beside the plain law and a twin that sees no wrong value; all in the CPU' @('StartRig.Case','StartRig.Wrongs','StartRig.Bads','StartRig.Pauses')
  DlSetB 'StartRig.Run' $true; SimSleep 2; [void](SimWait { DlB 'StartRig.Done' } 1500 5)
  DlCheck "P13a ran to the end: last case $(DlI 'StartRig.Case') (63), calls with a wrong value $(DlI 'StartRig.Wrongs') (44), with a bad signal $(DlI 'StartRig.Bads') (400), left out $(DlI 'StartRig.Pauses') (680)" ((DlB 'StartRig.Done') -and (DlI 'StartRig.Case') -eq 63 -and (DlI 'StartRig.Wrongs') -eq 44 -and (DlI 'StartRig.Bads') -eq 400 -and (DlI 'StartRig.Pauses') -eq 680)
  0..15 | % { $k = $_; $e = $DlStart[$k]
    $g = @(); $ok = $true; $sec = ''
    foreach($s in 0,1){ $f = 1 - 2 * $s; $i = 4 * $k + $s
      $v = @((DlF "StartRig.OffP[$i]"), (DlF "StartRig.Off1[$i]"), (DlF "StartRig.Off2[$i]"), (DlF "StartRig.Off2[$($i + 2)]"))
      $w = @($e[1], $e[2], $e[3], $e[4]); $t = (DlF "StartRig.Sec[$i]"), (DlF "StartRig.Sec[$($i + 2)]")
      if($k -in 5,6,14){   # CHANGED 2027-01-01 after a run: the missed P action is still coming in (time constant 10 s), so the wanted number is that of the seconds the rig measured, not of 10.0 s; behind LibAnalog it begins BadDly = 0.5 s later. The limit of 0.3 stays
        $a = 1 - [Math]::Exp(-$t[0] / 10)
        if($k -eq 14){ $w[1] = -20 + 20 * $a } else { $w[1] = $(if($k -eq 6){ -20 + 30 * $a } else { 10 * $a }); $w[2] = 10 * (1 - [Math]::Exp(-($t[0] - 0.5) / 10)); $w[3] = 10 * (1 - [Math]::Exp(-($t[1] - 0.5) / 10)) }
        $sec += " $([Math]::Round($t[0], 2)) s: $(($w | % { [Math]::Round($_, 2) }) -join ' / ');" }
      if($t[0] -lt 9 -or $t[0] -gt 12 -or $t[1] -lt 9 -or $t[1] -gt 12){ $ok = $false; $sec += " read after $($t -join ' and ') s, not 9 to 12;" }
      0..3 | % { if(-not (DlNear $v[$_] ($f * $w[$_]) 0.3)){ $ok = $false } }
      $g += ($v -join ' / ') }
    DlCheck "P13 $($e[0]): off the right twin, plain law / LibPid / behind LibAnalog / with FiltT 2 s, %: +10: $($g[0]); -10: $($g[1]) (wanted +-0.3: $($e[1]) / $($e[2]) / $($e[3]) / $($e[4]), signs turned for -10$(if($sec){ '; for the seconds measured' + $sec }))" $ok }
  DlSave }

# kinds of 25_rig_every.scl; the limits were fixed on 2026-12-30 before the first run on a CPU (README, "P14"); the same ones in lib_lessons.py, A16
$global:DlEvery = 'pause in Auto','pause in Auto, first reading wrong','bad, safe value','bad, safe value, first good one wrong','bad, held','bad, held, first good one wrong','true step in the call of Man to Auto (price)','first reading after a CPU start wrong (made by the rig)','pause in Auto, first one wrong against the movement','bad, safe value, first good one wrong against the movement','bad, held, first good one wrong against the movement'
function DlP14 { DlBegin 'P14' 'EveryRig: the output in every call after a pause in Auto, a bad signal and a CPU start, called every 0.1 s and every 0.9 s, FiltT 0 and 2 s, with a right and a wrong first reading (15 off); this library beside version 1.2 and beside 1.2 without the wrong reading; all in the CPU' @('EveryRig.Case','EveryRig.Wrongs','EveryRig.Bads','EveryRig.Seen')
  DlSetB 'EveryRig.Run' $true; SimSleep 2; [void](SimWait { DlB 'EveryRig.Done' } 3600 5)
  DlCheck "P14a ran to the end: last case $(DlI 'EveryRig.Case') (87), wrong readings $(DlI 'EveryRig.Wrongs') (56), calls with a bad signal $(DlI 'EveryRig.Bads') (1344), calls compared $(DlI 'EveryRig.Seen') (5808)" ((DlB 'EveryRig.Done') -and (DlI 'EveryRig.Case') -eq 87 -and (DlI 'EveryRig.Wrongs') -eq 56 -and (DlI 'EveryRig.Bads') -eq 1344 -and (DlI 'EveryRig.Seen') -eq 5808)
  0..10 | % { $k = $_; $ok = $true; $g = @()
    0..3 | % { $j = $_; $m = 0.0,0.0,0.0,0.0
      foreach($q in 0,1){ $i = 8 * $k + 2 * $j + $q; $n = 0
        $v = @((DlF "EveryRig.MaxN[$i]"), (DlF "EveryRig.SumN[$i]"), (DlF "EveryRig.MaxO[$i]"), (DlF "EveryRig.SumO[$i]"))
        0..3 | % { if($v[$_] -gt $m[$_]){ $m[$_] = $v[$_] } }
        if($k -eq 6){ if($v[0] -gt 10.5){ $ok = $false } }                                                        # the price: Kp x step
        elseif($k -in 2,3,4,5,9,10 -and $j % 2){ if($v[0] -gt 10.5){ $ok = $false } }                            # 2.0.0: behind a fault the filter begins anew; 1.2 creeps from the old value and is no reference
        elseif($k -in 2,3,4,5){ if(-not (DlNear $v[0] (6.25,9.19)[[int][Math]::Floor($j / 2)] 0.3)){ $ok = $false } }     # 2.0.0: the P action missed in the fault, 10 %, comes in with 10 s: 9.8 and 25.2 s behind the start
        else {
          if($v[0] -gt $v[2] + 0.5 -or $v[1] -gt 1.05 * $v[3] + 5.0){ $ok = $false }                              # not worse than 1.2, in any call and added up
          if($k -le 7 -and $v[0] -gt 0.5){ $ok = $false }                                                         # nothing of the wrong reading, nothing lost when all is right
          if($k -ge 8 -and $v[0] -gt 10.5){ $ok = $false } }                                                      # at most Kp x what the value moved
        if(($k -in 1,3,5,7 -or $k -ge 8) -and $j % 2 -eq 0 -and $v[2] -lt 15.0){ $ok = $false } }                 # the rig sees the wrong reading: 1.2 without a filter shows it
      $g += "$(('0.1','0.9')[[int][Math]::Floor($j / 2)]) s, FiltT $(2 * ($j % 2)): $($m[0]) ($($m[1])) against $($m[2]) ($($m[3]))" }
    DlCheck "P14 $($DlEvery[$k]): off the reference, largest in any call % (added up, % x s), this library against 1.2: $($g -join '; ')" $ok }
  DlSave }

# ================= stage 3: demo plant T01 =================
$global:DlDW = 'T01.LevelPct','T01.Qin','T01.Qout','T01.FcvPos','LT01.Pv','LT01.Bad','LT01.H','LT01.HH','LT01.LL','P01.Out','P01.Running','P01.Tripped','P01.FirstOut','P01.Fault','XV01.Opened','LIC01.Out','LIC01.Sp','LIC01.Mode','LIC01.Forced','T01.LvlMax','T01.StepMax','T01.dSafe'
function DlDemoHome([double]$lvl = -1) {        # every device Auto, no hook, nothing latched (P01: MaxStarts 20 per hour from devices.json, not shortened)
  'SupplyOk' | % { DlSetB "T01.$_" $true }; 'LshhTrip','WireBreak' | % { DlSetB "T01.$_" $false }
  'FbOff','FbOn','Ovl' | % { DlSetB "P01_Rig.$_" $false }; 'Stuck','ZsoOff','ZscOff','BothOn' | % { DlSetB "XV01_Rig.$_" $false }
  DlSetI 'P01.OpMode' 2; DlSetI 'XV01.OpMode' 2; DlSetI 'LIC01.OpMode' 2; DlSetF 'LIC01.OpSp' 50
  if($lvl -ge 0){ DlSetF 'T01.SetLevel' $lvl }
  DlSetI 'FCV01.OpMode' 2
  SimSleep 3; DlPulse 'P01.OpReset'; DlPulse 'XV01.OpReset'; DlPulse 'FCV01.OpReset'; DlPulse 'P01.OpAck'; DlPulse 'LT01.OpAck'; DlPulse 'LIC01.OpAck' }
function DlSteady { if(-not (DlB 'Demo.PlantRun') -or -not (DlNear (DlF 'LT01.Pv') 50 2)){ DlDemoHome; DlSetB 'Demo.PlantRun' $true; [void](SimWait { DlNear (DlF 'LT01.Pv') 50 1.5 } 1500 60) } }

function DlD1 { DlBegin 'D1' 'tank empty, plant run' $DlDW
  DlSetB 'Demo.PlantRun' $false; DlDemoHome 0; [void](SimWait { DlB 'LT01.LL' } 30 0); SimSleep 1; DlPulse 'T01.ClrWatch'
  DlCheck "D1a start: level $(DlF 'T01.LevelPct') %, LL, XV01 closed by its interlock, LIC01 tracking 0 % (Status bit 8)" ((DlB 'LT01.LL') -and -not (DlB 'XV01.Opened') -and ((DlW 'LIC01.Status') -band 256) -ne 0 -and (DlF 'LIC01.Out') -eq 0)
  DlSetB 'Demo.PlantRun' $true
  $a = SimWait { DlNear (DlF 'LT01.Pv') 50 2 } 900 120
  DlCheck "D1b level within 50 +-2 % from $a s for 120 s (limit 900 s), highest $(DlF 'T01.LvlMax') % (<= 60), FCV01 $(DlF 'T01.FcvPos') % (about 71)" ($a -ge 0 -and $a -le 900 -and (DlF 'T01.LvlMax') -le 60)
  DlSave }

function DlD2 { DlBegin 'D2' 'LIC01 Man 0 %: H, HH stops P01; LIC01 Auto: P01 runs again below 89 %' $DlDW
  DlSteady; DlSetI 'LIC01.OpMode' 1; SimSleep 0.5; DlSetF 'LIC01.OpOut' 0
  $a = SimWait { DlB 'LT01.H' } 300 0
  $b = SimWait { -not (DlB 'P01.Out') } 120 0
  DlCheck "D2a H after $a s, HH stops P01 $b s later, FirstOut $(DlI 'P01.FirstOut') (5), not tripped" ($a -ge 0 -and $b -ge 0 -and (DlB 'LT01.HH') -and (DlI 'P01.FirstOut') -eq 5 -and -not (DlB 'P01.Tripped'))
  DlSetI 'LIC01.OpMode' 2; $c = SimWait { DlB 'P01.Out' } 600 0; $lv = DlF 'LT01.Pv'
  DlCheck "D2b LIC01 Auto: P01 runs again after $c s at level $lv % (< 89), FirstOut cleared" ($c -ge 0 -and $lv -lt 89 -and (DlI 'P01.FirstOut') -eq 0)
  DlSave }

function DlD3 { DlBegin 'D3' 'LSHH01 trips' $DlDW
  DlSteady; DlSetB 'T01.LshhTrip' $true; SimSleep 1
  DlCheck "D3a P01 tripped, off, FirstOut $(DlI 'P01.FirstOut') (1)" ((DlB 'P01.Tripped') -and -not (DlB 'P01.Out') -and (DlI 'P01.FirstOut') -eq 1)
  DlSetB 'T01.LshhTrip' $false; SimSleep 10
  DlCheck 'D3b switch healthy again: P01 stays tripped until reset' ((DlB 'P01.Tripped') -and -not (DlB 'P01.Out'))
  # the rig's own start history (independent of the block): starts in the last StartWin, age of the MaxStarts-th
  $ms = DlI 'P01.MaxStarts'; $win = DlF 'P01.StartWin'; $ck = DlF 'P01_Rig.Clock'
  $inWin = @(1..32 | ? { $r = DlF "P01_Rig.Ring[$_]"; $r -gt 0 -and ($ck - $r) -lt $win }).Count
  $oldest = DlF "P01_Rig.Ring[$ms]"; $due = $inWin -ge $ms -and $oldest -gt 0
  # trip and start limit checked separately: the reset clears the trip; a start limit may still hold the start (shown wait)
  DlPulse 'P01.OpReset'; SimSleep 1
  DlCheck "D3c reset: trip cleared, FirstOut $(DlI 'P01.FirstOut')" (-not (DlB 'P01.Tripped'))
  $a = SimWait { DlB 'P01.Running' } 10 0; $inh = DlB 'P01.StartInh'; $w = DlF 'P01.StartWait'; $ck2 = DlF 'P01_Rig.Clock'
  if($due){
    $exp = [Math]::Round($win - ($ck2 - $oldest), 1)
    DlCheck "D3d start limit: $inWin starts in the last $win s by the rig (MaxStarts $ms), so the reset must not start: StartInh $inh, wait shown $w s, by the rig's oldest start $exp s (+-1, one outside read apart)" ($a -lt 0 -and $inh -and (DlNear $w $exp 1.0))
  } else {
    DlCheck "D3d $inWin starts in the last $win s by the rig (MaxStarts $ms): no limit due, P01 runs again after $a s (Auto)" ($a -ge 0 -and -not $inh) }
  DlSave }

function DlD4 { DlBegin 'D4' 'LT01 wire break, healed (includes P1)' $DlDW
  DlSteady; DlPulse 'T01.ClrWatch'; DlSetB 'T01.WireBreak' $true
  [void](SimWait { (DlF 'T01.dSafe') -ge 0 } 10 0); SimSleep 2; $d = DlF 'T01.dSafe'
  DlCheck "D4a/P1a P01 off (FirstOut $(DlI 'P01.FirstOut'), 6), LIC01 forced, Out $(DlF 'LIC01.Out') % = SafeOut $d s after the break (<= 1)" (-not (DlB 'P01.Out') -and (DlI 'P01.FirstOut') -eq 6 -and (DlB 'LIC01.Forced') -and (DlF 'LIC01.Out') -lt 0.01 -and $d -ge 0 -and $d -le 1.0)
  DlPulse 'T01.ClrWatch'; DlSetB 'T01.WireBreak' $false
  [void](SimWait { -not (DlB 'LT01.Bad') } 5 0); SimSleep 10
  DlCheck "P1b healed: LIC01 Auto again from the forced output (not Forced), largest step $(DlF 'T01.StepMax') % (< 0.5), P01 running" ((DlI 'LIC01.Mode') -eq 2 -and -not (DlB 'LIC01.Forced') -and (DlF 'T01.StepMax') -lt 0.5 -and (DlB 'P01.Running'))
  DlSave }

function DlP02 { DlBegin 'P02' 'spare pump P02 from one devices.json entry' @('P02.Mode','P02.Out','P02.Fault','P02.Status')
  DlCheck "P02 exists, Off (Mode $(DlI 'P02.Mode')), no output, no fault, Status $(DlW 'P02.Status')" ((DlI 'P02.Mode') -eq 0 -and -not (DlB 'P02.Out') -and -not (DlB 'P02.Fault'))
  DlSave }

# ================= stage 5: VSD MOTOR =================
# LibMotorVsd shares LibMotor's code for modes, interlocks, faults 1..4, start limit and counters (M1..M5 there);
# X1..X4 test what it adds. Ramp times are measured by the rig (dRamp), not from outside.
$global:DlXW = 'TstVsd.Out','TstVsd.Running','TstVsd.Fault','TstVsd.FaultCode','TstVsd.Mode','TstVsd.OpSpd','TstVsd.SpdSp','TstVsd.SpdRef','TstVsd.Spd','TstVsd.Starts','TstVsd.Status','TstVsdRig.SpdFb','TstVsdRig.dRamp','TstVsdRig.RefMax','TstVsdRig.dFltHook','TstVsdRig.Clock'
function DlVsdHome {                 # bench VSD Off, healthy, nothing latched; speeds 50 %, ramps 10 %/s; MaxStarts 16
  $m = 'TstVsd'
  DlSetI "$m.OpMode" 0; DlSetB "$m.AutoCmd" $false; DlSetB "$m.Sim" $false
  DlSetB "$m.LocRem" $true; DlSetB "$m.LocStart" $false; DlSetB "$m.LocStop" $true
  1..4 | % { DlSetB "$m.SafIlk$_" $true; DlSetB "$m.PrcIlk$_" $true; DlSetB "$m.Perm$_" $true }
  DlSetI "$m.MaxStarts" 16; DlSetF "$m.AutoSpd" 50; DlSetF "$m.OpSpd" 50; DlSetF "$m.SpdMin" 20; DlSetF "$m.SpdMax" 100
  DlSetF "$m.RampUp" 10; DlSetF "$m.RampDn" 10
  'FbOff','DrvFlt' | % { DlSetB "TstVsdRig.$_" $false }
  [void](SimWait { -not (DlB "$m.Running") } 10 0.5)
  DlPulse "$m.OpReset"; DlPulse "$m.OpAck" }
# the rig's ramp stopwatch: wait until it has a result (the stimulus reset it to -1 within one cycle)
function DlRamp([double]$tmo = 15){ SimSleep 0.5; [void](SimWait { (DlF 'TstVsdRig.dRamp') -ge 0 } $tmo 0); DlF 'TstVsdRig.dRamp' }

function DlX1 { DlBegin 'X1' 'VSD Auto start at AutoSpd 50 (RampUp 10 %/s), then 80, then 20 with RampDn 30 %/s' $DlXW
  DlVsdHome; DlSetI 'TstVsd.OpMode' 2; DlSetB 'TstVsd.AutoCmd' $true
  $d = DlRamp; SimSleep 1
  DlCheck "X1a start: SpdRef 0 -> 50 in $d s (5.0 +-0.1, + 1 cycle), running, Spd $(DlF 'TstVsd.Spd') (drive feedback, 50)" ((DlNear $d 5.0 0.2) -and (DlB 'TstVsd.Running') -and (DlNear (DlF 'TstVsd.SpdRef') 50 0.01) -and (DlNear (DlF 'TstVsd.Spd') 50 0.5))
  DlSetF 'TstVsd.AutoSpd' 80; $u = DlRamp
  DlCheck "X1b AutoSpd 80: 50 -> 80 in $u s (3.0 +-0.1, + 1 cycle)" ((DlNear $u 3.0 0.2) -and (DlNear (DlF 'TstVsd.SpdRef') 80 0.01))
  DlSetF 'TstVsd.RampDn' 30; SimSleep 0.5; DlSetF 'TstVsd.AutoSpd' 20; $w = DlRamp; SimSleep 1
  DlCheck "X1c RampDn 30 %/s, AutoSpd 20: 80 -> 20 in $w s (2.0 +-0.1, + 1 cycle), Spd $(DlF 'TstVsd.Spd')" ((DlNear $w 2.0 0.2) -and (DlNear (DlF 'TstVsd.SpdRef') 20 0.01) -and (DlNear (DlF 'TstVsd.Spd') 20 0.5))
  DlSetB 'TstVsd.AutoCmd' $false; SimSleep 0.5
  DlCheck "X1d AutoCmd 0: Out off and SpdRef $(DlF 'TstVsd.SpdRef') at once (0)" (-not (DlB 'TstVsd.Out') -and (DlF 'TstVsd.SpdRef') -eq 0)
  DlSetF 'TstVsd.RampDn' 10
  DlSave }

function DlX2 { DlBegin 'X2' 'VSD Auto at 50 %; drive trips (DrvOk 0); reset while tripped; healed, reset' $DlXW
  DlVsdHome; DlSetI 'TstVsd.OpMode' 2; DlSetB 'TstVsd.AutoCmd' $true; [void](SimWait { DlB 'TstVsd.Running' } 5 0); SimSleep 6
  DlSetB 'TstVsdRig.DrvFlt' $true; [void](SimWait { DlB 'TstVsd.Fault' } 5 0); SimSleep 1; $d = DlF 'TstVsdRig.dFltHook'
  DlCheck "X2a drive trip: FaultCode $(DlI 'TstVsd.FaultCode') (5) $d s later (at once: 1 cycle), Out off, SpdRef $(DlF 'TstVsd.SpdRef') (0), Status bits 1 and 6" ((DlI 'TstVsd.FaultCode') -eq 5 -and $d -ge 0 -and $d -le 0.2 -and -not (DlB 'TstVsd.Out') -and (DlF 'TstVsd.SpdRef') -eq 0 -and ((DlW 'TstVsd.Status') -band 66) -eq 66)
  DlPulse 'TstVsd.OpReset'; SimSleep 1
  DlCheck 'X2b reset with DrvOk still 0: fault stays, off' ((DlB 'TstVsd.Fault') -and (DlI 'TstVsd.FaultCode') -eq 5 -and -not (DlB 'TstVsd.Out'))
  DlSetB 'TstVsdRig.DrvFlt' $false; SimSleep 1; DlPulse 'TstVsd.OpReset'; $r = DlRamp
  DlCheck "X2c drive healthy, reset in Auto: cleared, runs again, SpdRef 0 -> 50 in $r s (5.0)" (-not (DlB 'TstVsd.Fault') -and (DlB 'TstVsd.Out') -and (DlNear $r 5.0 0.2))
  DlSetB 'TstVsd.AutoCmd' $false
  DlSave }

function DlX3 { DlBegin 'X3' 'VSD speed clamped SpdMin..SpdMax in Auto and Man (no ramp); Auto -> Man keeps the speed' $DlXW
  DlVsdHome; DlSetF 'TstVsd.RampUp' 0; DlSetF 'TstVsd.RampDn' 0
  DlSetI 'TstVsd.OpMode' 2; DlSetB 'TstVsd.AutoCmd' $true; [void](SimWait { DlB 'TstVsd.Running' } 5 0)
  DlSetF 'TstVsd.AutoSpd' 150; SimSleep 1; $a = DlF 'TstVsd.SpdRef'
  DlSetF 'TstVsd.AutoSpd' 5; SimSleep 1; $b = DlF 'TstVsd.SpdRef'
  DlSetF 'TstVsd.SpdMax' 90; DlSetF 'TstVsd.AutoSpd' 95; SimSleep 1; $c = DlF 'TstVsd.SpdRef'
  DlCheck "X3a Auto (RampUp / RampDn 0 = step): request 150 -> SpdRef $a (100), 5 -> $b (20), SpdMax 90 and 95 -> $c (90)" ((DlNear $a 100 0.01) -and (DlNear $b 20 0.01) -and (DlNear $c 90 0.01))
  DlSetI 'TstVsd.OpMode' 1; SimSleep 1
  DlCheck "X3b Auto -> Man: runs on, OpSpd takes $(DlF 'TstVsd.OpSpd') (90), SpdRef $(DlF 'TstVsd.SpdRef') (90)" ((DlB 'TstVsd.Out') -and (DlI 'TstVsd.Mode') -eq 1 -and (DlNear (DlF 'TstVsd.OpSpd') 90 0.01) -and (DlNear (DlF 'TstVsd.SpdRef') 90 0.01))
  DlSetF 'TstVsd.OpSpd' 10; SimSleep 1; $e = DlF 'TstVsd.SpdRef'
  DlSetF 'TstVsd.SpdMin' 30; DlSetF 'TstVsd.SpdMax' 25; SimSleep 1; $f = DlF 'TstVsd.SpdRef'
  DlCheck "X3c Man: OpSpd 10 -> $e (20, SpdMin); SpdMax 25 below SpdMin 30 -> $f (30)" ((DlNear $e 20 0.01) -and (DlNear $f 30 0.01))
  DlPulse 'TstVsd.OpStop'; [void](SimWait { -not (DlB 'TstVsd.Running') } 5 0)
  DlSetF 'TstVsd.SpdMin' 20; DlSetF 'TstVsd.SpdMax' 100; DlSetF 'TstVsd.RampUp' 10; DlSetF 'TstVsd.RampDn' 10; DlSetB 'TstVsd.AutoCmd' $false
  DlSave }

function DlX4 { DlBegin 'X4' 'VSD Sim: Man start at OpSpd 50 while the field drive is tripped' $DlXW
  DlVsdHome; $st0 = DlD 'TstVsd.Starts'; $h0 = DlF 'TstVsd.RunHrs'
  DlSetB 'TstVsd.Sim' $true; SimSleep 0.5; DlSetB 'TstVsdRig.DrvFlt' $true; DlSetI 'TstVsd.OpMode' 1
  $sc = $sim.ScaleFactor; SimSpeed 1 | Out-Null                      # 1 s timed from outside: scale 1
  DlSetB 'TstVsd.OpStart' $true; $a = SimWait { DlB 'TstVsd.Running' } 5 0; SimSpeed $sc | Out-Null; SimSleep 6
  DlCheck "X4a simulated running after $a s (1 s, 0.9 .. 1.3 at scale 1), Out held 0, DrvOk taken as 1 (no fault), Spd $(DlF 'TstVsd.Spd') = SpdRef (50), Status bit 5" ($a -ge 0.9 -and $a -le 1.3 -and -not (DlB 'TstVsd.Out') -and -not (DlB 'TstVsd.Fault') -and (DlNear (DlF 'TstVsd.Spd') 50 0.01) -and ((DlW 'TstVsd.Status') -band 32) -ne 0)
  DlCheck 'X4b counters frozen' ((DlD 'TstVsd.Starts') -eq $st0 -and (DlF 'TstVsd.RunHrs') -eq $h0)
  DlPulse 'TstVsd.OpStop'; [void](SimWait { -not (DlB 'TstVsd.Running') } 5 0)
  DlCheck "X4c stopped: Spd $(DlF 'TstVsd.Spd') (0)" ((DlF 'TstVsd.Spd') -eq 0)
  DlSetB 'TstVsdRig.DrvFlt' $false; SimSleep 0.5; DlSetB 'TstVsd.Sim' $false
  DlSave }

function DlX5 { DlBegin 'X5' 'VSD Local: LocStart held; LocStop pressed and released; reset with the button still held' $DlXW
  DlVsdHome; DlSetB 'TstVsd.LocRem' $false; SimSleep 0.5; DlSetB 'TstVsd.LocStart' $true
  $a = SimWait { DlB 'TstVsd.Running' } 5 0
  DlCheck "X5a Local start on the rising edge: running after $a s, Mode $(DlI 'TstVsd.Mode') (3), Local speed OpSpd 50" ($a -ge 0 -and (DlI 'TstVsd.Mode') -eq 3)
  DlSetB 'TstVsd.LocStop' $false; SimSleep 1; DlSetB 'TstVsd.LocStop' $true; SimSleep 3
  DlCheck 'X5b LocStop pressed and released with LocStart still held: stays off (no edge)' (-not (DlB 'TstVsd.Out'))
  DlSetB 'TstVsdRig.DrvFlt' $true; SimSleep 1; DlSetB 'TstVsdRig.DrvFlt' $false; SimSleep 1; DlPulse 'TstVsd.OpReset'; SimSleep 3
  DlCheck "X5c drive fault 5 reset with LocStart still held: cleared, stays off" (-not (DlB 'TstVsd.Fault') -and -not (DlB 'TstVsd.Out'))
  DlSetB 'TstVsd.LocStart' $false; SimSleep 0.5; DlSetB 'TstVsd.LocStart' $true; $b = SimWait { DlB 'TstVsd.Out' } 3 0; DlSetB 'TstVsd.LocStart' $false
  DlCheck "X5d released and pressed again: starts ($b s)" ($b -ge 0)
  DlSetB 'TstVsd.LocStop' $false; SimSleep 1; DlSetB 'TstVsd.LocStop' $true; DlSetB 'TstVsd.LocRem' $true
  DlSave }

# ================= stage 5: POSITION VALVE =================
$global:DlYW = 'TstVpos.AutoPos','TstVpos.OpPos','TstVpos.PosRef','TstVpos.Out','TstVpos.Pos','TstVpos.Mode','TstVpos.Fault','TstVpos.FaultCode','TstVpos.FirstOut','TstVpos.Track','TstVpos.Status','TstVposRig.PosFb','TstVposRig.dReach','TstVposRig.dFltDev','TstVposRig.dRefIlk','TstVposRig.dThr','TstVposRig.MaxStep'
function DlVposHome {                # bench position valve Auto at 0 %, healthy, positioner 20 %/s, nothing latched
  $v = 'TstVpos'
  DlSetI "$v.OpMode" 2; DlSetF "$v.AutoPos" 0; DlSetB "$v.Sim" $false; DlSetF "$v.FailPos" 0; DlSetF "$v.PosRate" 0
  DlSetF "$v.DevLim" 10; DlSetF "$v.DevTime" 15; DlSetF "$v.SimLag" 2
  1..4 | % { DlSetB "$v.Ilk$_" $true }
  DlSetB 'TstVposRig.Stuck' $false; DlSetF 'TstVposRig.Rate' 20
  [void](SimWait { (DlF "$v.Pos") -lt 0.5 } 15 0.5)
  DlPulse "$v.OpReset"; DlPulse "$v.OpAck" }
function DlReach([double]$tmo = 10){ SimSleep 0.5; [void](SimWait { (DlF 'TstVposRig.dReach') -ge 0 } $tmo 0); DlF 'TstVposRig.dReach' }

function DlY1 { DlBegin 'Y1' 'position valve follows: Auto 0 -> 60 %; Man, OpPos 25 % (positioner 20 %/s)' $DlYW
  DlVposHome; DlSetF 'TstVpos.AutoPos' 60; $d = DlReach; SimSleep 1
  DlCheck "Y1a Auto: Pos $(DlF 'TstVpos.Pos') within 0.5 of 60 after $d s (3.0 at 20 %/s, + 1 cycle), PosRef $(DlF 'TstVpos.PosRef'), no fault, Status bit 0, Track 0" ((DlNear (DlF 'TstVpos.Pos') 60 0.5) -and (DlNear $d 3.0 0.3) -and (DlNear (DlF 'TstVpos.PosRef') 60 0.01) -and -not (DlB 'TstVpos.Fault') -and ((DlW 'TstVpos.Status') -band 1) -ne 0 -and -not (DlB 'TstVpos.Track'))
  DlSetI 'TstVpos.OpMode' 1; SimSleep 0.5
  DlCheck "Y1b Man: OpPos takes PosRef $(DlF 'TstVpos.OpPos') (60), Track 1, Status bit 3" ((DlNear (DlF 'TstVpos.OpPos') 60 0.01) -and (DlB 'TstVpos.Track') -and ((DlW 'TstVpos.Status') -band 8) -ne 0)
  DlSetF 'TstVpos.OpPos' 25; $e = DlReach; SimSleep 1
  DlCheck "Y1c Man OpPos 25: Pos $(DlF 'TstVpos.Pos') after $e s (1.75, + 1 cycle)" ((DlNear (DlF 'TstVpos.Pos') 25 0.5) -and (DlNear $e 1.75 0.3))
  DlSetI 'TstVpos.OpMode' 2
  DlSave }

function DlY2 { DlBegin 'Y2' 'Auto 40 %, positioner stuck, AutoPos 80: deviation fault after DevTime 15 s' $DlYW
  DlVposHome; DlSetF 'TstVpos.AutoPos' 40; [void](SimWait { DlNear (DlF 'TstVpos.Pos') 40 0.1 } 10 0.5)
  DlSetB 'TstVposRig.Stuck' $true; DlSetF 'TstVpos.AutoPos' 80
  [void](SimWait { DlB 'TstVpos.Fault' } 25 0); SimSleep 0.5; $d = DlF 'TstVposRig.dFltDev'
  DlCheck "Y2a FaultCode $(DlI 'TstVpos.FaultCode') (1) $d s after the deviation began (15 +-0.1, + 1 cycle), PosRef to FailPos $(DlF 'TstVpos.PosRef'), Status bits 1 and 6" ((DlI 'TstVpos.FaultCode') -eq 1 -and (DlNear $d 15 0.2) -and (DlF 'TstVpos.PosRef') -eq 0 -and ((DlW 'TstVpos.Status') -band 66) -eq 66)
  DlPulse 'TstVpos.OpReset'; SimSleep 1
  DlCheck "Y2b reset with the stem stuck at $(DlF 'TstVpos.Pos') % (not at FailPos): fault stays" (DlB 'TstVpos.Fault')
  DlSetB 'TstVposRig.Stuck' $false; [void](SimWait { (DlF 'TstVpos.Pos') -lt 0.5 } 10 0); DlPulse 'TstVpos.OpReset'
  $r = SimWait { DlNear (DlF 'TstVpos.Pos') 80 0.5 } 10 0
  DlCheck "Y2c stem free, at FailPos, reset: cleared, Auto follows 80 again ($r s)" (-not (DlB 'TstVpos.Fault') -and $r -ge 0)
  DlSave }

function DlY3 { DlBegin 'Y3' 'Auto 60 %: Ilk3 0, 0.5 s later Ilk1 0, healed; Man: Ilk2 0 and 1' $DlYW
  DlVposHome; DlSetF 'TstVpos.AutoPos' 60; [void](SimWait { DlNear (DlF 'TstVpos.Pos') 60 0.5 } 10 0.5)
  DlSetB 'TstVpos.Ilk3' $false; SimSleep 0.5; DlSetB 'TstVpos.Ilk1' $false; SimSleep 0.5; $d = DlF 'TstVposRig.dRefIlk'
  DlCheck "Y3a PosRef to FailPos $d s after Ilk3 (1 cycle), Out $(DlF 'TstVpos.Out') (0), FirstOut $(DlI 'TstVpos.FirstOut') (3, kept on Ilk1), Status bit 2, Track 1" ($d -ge 0 -and $d -le 0.15 -and (DlF 'TstVpos.Out') -eq 0 -and (DlI 'TstVpos.FirstOut') -eq 3 -and ((DlW 'TstVpos.Status') -band 4) -ne 0 -and (DlB 'TstVpos.Track'))
  DlSetB 'TstVpos.Ilk1' $true; SimSleep 1
  DlCheck "Y3b Ilk1 healed, Ilk3 still 0: PosRef $(DlF 'TstVpos.PosRef') (0), FirstOut 3" ((DlF 'TstVpos.PosRef') -eq 0 -and (DlI 'TstVpos.FirstOut') -eq 3)
  DlSetB 'TstVpos.Ilk3' $true; $b = SimWait { DlNear (DlF 'TstVpos.Pos') 60 0.5 } 10 0
  DlCheck "Y3c all healed: Auto follows AutoPos again ($b s), FirstOut $(DlI 'TstVpos.FirstOut') (cleared by the move away), Track 0" ($b -ge 0 -and (DlI 'TstVpos.FirstOut') -eq 0 -and -not (DlB 'TstVpos.Track'))
  DlSetI 'TstVpos.OpMode' 1; SimSleep 0.5; DlSetB 'TstVpos.Ilk2' $false; SimSleep 0.5; DlSetB 'TstVpos.Ilk2' $true; SimSleep 3
  DlCheck "Y3d Man: Ilk2 0 then 1: stays at FailPos (PosRef $(DlF 'TstVpos.PosRef'), OpPos $(DlF 'TstVpos.OpPos')), FirstOut $(DlI 'TstVpos.FirstOut') (2) until the operator moves it" ((DlF 'TstVpos.PosRef') -eq 0 -and (DlNear (DlF 'TstVpos.OpPos') 0 0.01) -and (DlI 'TstVpos.FirstOut') -eq 2)
  DlSetF 'TstVpos.OpPos' 30; SimSleep 1
  DlCheck "Y3e OpPos 30: PosRef $(DlF 'TstVpos.PosRef'), FirstOut $(DlI 'TstVpos.FirstOut') (0)" ((DlNear (DlF 'TstVpos.PosRef') 30 0.01) -and (DlI 'TstVpos.FirstOut') -eq 0)
  DlSetI 'TstVpos.OpMode' 2
  DlSave }

function DlY4 { DlBegin 'Y4' 'bumpless: Auto 40 % -> Man; OpPos 70; Man -> Auto (AutoPos 30) with PosRate 10 %/s' $DlYW
  DlVposHome; DlSetF 'TstVpos.AutoPos' 40; [void](SimWait { DlNear (DlF 'TstVpos.Pos') 40 0.5 } 10 0.5)
  DlPulse 'TstVposRig.ClrStep'; DlSetI 'TstVpos.OpMode' 1; SimSleep 2
  DlCheck "Y4a Auto -> Man: largest PosRef step $(DlF 'TstVposRig.MaxStep') % (< 0.5), OpPos $(DlF 'TstVpos.OpPos') (40)" ((DlF 'TstVposRig.MaxStep') -lt 0.5 -and (DlNear (DlF 'TstVpos.OpPos') 40 0.01) -and (DlI 'TstVpos.Mode') -eq 1)
  DlSetF 'TstVpos.PosRate' 10; DlSetF 'TstVpos.OpPos' 70; [void](SimWait { DlNear (DlF 'TstVpos.PosRef') 70 0.01 } 10 0.5)
  DlSetF 'TstVpos.AutoPos' 30; SimSleep 1; DlPulse 'TstVposRig.ClrStep'; DlSetI 'TstVpos.OpMode' 2
  $a = SimWait { DlNear (DlF 'TstVpos.PosRef') 30 0.01 } 15 0
  DlCheck "Y4b Man -> Auto: PosRef 70 -> 30 ramped, largest step $(DlF 'TstVposRig.MaxStep') % (10 %/s x 0.1 s = 1, cycle jitter: <= 1.5), at 30 after $a s (4, outside poll)" ((DlF 'TstVposRig.MaxStep') -gt 0 -and (DlF 'TstVposRig.MaxStep') -le 1.5 -and $a -ge 3 -and $a -le 6)
  DlSetF 'TstVpos.PosRate' 0
  DlSave }

function DlY5 { DlBegin 'Y5' 'position valve Sim: AutoPos 0 -> 100 with the positioner stuck at 0' $DlYW
  DlVposHome; DlSetB 'TstVposRig.Stuck' $true; DlSetB 'TstVpos.Sim' $true; DlSetF 'TstVposRig.Thr' 63.2; SimSleep 1
  DlSetF 'TstVpos.AutoPos' 100; SimSleep 0.5; [void](SimWait { (DlF 'TstVposRig.dThr') -ge 0 } 10 0); $d = DlF 'TstVposRig.dThr'; SimSleep 12
  DlCheck "Y5a simulated Pos at 63.2 % $d s after the step (SimLag 2 +-0.2, + 1 cycle), Pos $(DlF 'TstVpos.Pos') after 12 s, Out held at FailPos $(DlF 'TstVpos.Out'), field stem $(DlF 'TstVposRig.PosFb'), no fault, Status bit 5" ((DlNear $d 2.0 0.3) -and (DlF 'TstVpos.Pos') -gt 99 -and (DlF 'TstVpos.Out') -eq 0 -and (DlF 'TstVposRig.PosFb') -lt 0.5 -and -not (DlB 'TstVpos.Fault') -and ((DlW 'TstVpos.Status') -band 32) -ne 0)
  DlSetF 'TstVpos.AutoPos' 0; [void](SimWait { (DlF 'TstVpos.Pos') -lt 0.5 } 30 0); DlSetB 'TstVpos.Sim' $false; DlSetB 'TstVposRig.Stuck' $false
  DlSave }

# ================= stage 5: TOTALISER =================
# The rig gives FlowSet for Secs s of the CPU clock (GateSec = the time it was on); the expected total is FlowSet x Secs.
$global:DlZW = 'TstTot.Total','TstTot.TotalDay','TstTot.FlowAct','TstTot.Pulses','TstTot.Status','TstTotRig.Flow','TstTotRig.Busy','TstTotRig.GateSec','TstTotRig.Volume','TstTotRig.PulsesSeen'
function DlTotHome {                 # bench totaliser running, no cutoff, PulseQty 10, gate closed, TotalDay 0
  $t = 'TstTot'
  DlSetB "$t.Run" $true; DlSetB "$t.Sim" $false; DlSetF "$t.SimFlow" 0; DlSetF "$t.Cutoff" 0; DlSetF "$t.PulseQty" 10
  DlSetB 'TstTotRig.Bad' $false; DlSetF 'TstTotRig.FlowSet' 0
  [void](SimWait { -not (DlB 'TstTotRig.Busy') } 120 0); SimSleep 1
  DlPulse "$t.OpReset"; DlPulse "$t.OpAck" }
function DlGate([double]$f, [double]$s){         # open the rig's gate and wait until it closed again
  DlSetF 'TstTotRig.FlowSet' $f; DlSetF 'TstTotRig.Secs' $s; DlPulse 'TstTotRig.GateGo'
  [void](SimWait { -not (DlB 'TstTotRig.Busy') } ($s + 10) 0); SimSleep 1 }

function DlZ1 { DlBegin 'Z1' 'totaliser: 2.5 units/s for 60 s of CPU time; PulseQty 1; OpReset' $DlZW
  DlTotHome; DlSetF 'TstTot.PulseQty' 1; SimSleep 3          # pulses owed from the remainder are given first
  $t0 = DlF 'TstTot.Total'; $p0 = DlD 'TstTot.Pulses'; $s0 = DlD 'TstTotRig.PulsesSeen'; $day0 = DlF 'TstTot.TotalDay'
  DlGate 2.5 60; SimSleep 2                                    # at most 5 pulses per s: the last ones given
  $day = DlF 'TstTot.TotalDay'; $g = DlF 'TstTotRig.GateSec'; $exp = 2.5 * 60
  DlCheck "Z1a TotalDay $day (from $day0) for 2.5 units/s x 60 s = $exp (within 0.5 %); gate open $g s, rig volume $(DlF 'TstTotRig.Volume')" ($day0 -eq 0 -and [Math]::Abs($day - $exp) -le 0.005 * $exp -and (DlNear $g 60 0.15))
  $dt = [Math]::Round((DlF 'TstTot.Total') - $t0, 3)
  DlCheck "Z1b Total grew by $dt (= TotalDay $day)" (DlNear $dt $day 0.05)
  $dp = (DlD 'TstTot.Pulses') - $p0; $ds = (DlD 'TstTotRig.PulsesSeen') - $s0
  DlCheck "Z1c $dp pulses given (floor($day / 1) +-1), $ds seen as rising edges by the rig" ([Math]::Abs($dp - [Math]::Floor($day)) -le 1 -and $ds -eq $dp)
  DlPulse 'TstTot.OpReset'; SimSleep 0.5
  DlCheck "Z1d OpReset: TotalDay $(DlF 'TstTot.TotalDay') (0), Total kept $(DlF 'TstTot.Total')" ((DlF 'TstTot.TotalDay') -eq 0 -and (DlNear (DlF 'TstTot.Total') ($t0 + $dt) 0.05))
  DlSetF 'TstTot.PulseQty' 10
  DlSave }

function DlZ2 { DlBegin 'Z2' 'low-flow cutoff 1.0: 0.8 units/s for 20 s, 1.5 for 20 s, -2 for 10 s' $DlZW
  DlTotHome; DlSetF 'TstTot.Cutoff' 1.0; SimSleep 0.5
  DlSetF 'TstTotRig.FlowSet' 0.8; DlSetF 'TstTotRig.Secs' 20; DlPulse 'TstTotRig.GateGo'; SimSleep 5
  $st = DlW 'TstTot.Status'; $fa = DlF 'TstTot.FlowAct'
  [void](SimWait { -not (DlB 'TstTotRig.Busy') } 30 0); SimSleep 1
  DlCheck "Z2a 0.8 (below the cutoff) for 20 s: TotalDay $(DlF 'TstTot.TotalDay') (0), FlowAct $fa (0), Status $st (bit 8)" ((DlF 'TstTot.TotalDay') -eq 0 -and $fa -eq 0 -and ($st -band 256) -ne 0)
  DlGate 1.5 20; $day = DlF 'TstTot.TotalDay'
  DlCheck "Z2b 1.5 (above the cutoff) for 20 s: TotalDay $day (30 within 0.5 %)" ([Math]::Abs($day - 30) -le 0.15)
  DlGate -2 10
  DlCheck "Z2c -2 (reverse) for 10 s: not counted, TotalDay $(DlF 'TstTot.TotalDay') ($day)" (DlNear (DlF 'TstTot.TotalDay') $day 0.001)
  DlSetF 'TstTot.Cutoff' 0
  DlSave }

function DlZ3 { DlBegin 'Z3' 'FlowBad holds: 2 units/s for 20 s with FlowBad, then 20 s good; Sim with FlowBad' $DlZW
  DlTotHome; DlSetB 'TstTotRig.Bad' $true; SimSleep 0.5
  DlSetF 'TstTotRig.FlowSet' 2; DlSetF 'TstTotRig.Secs' 20; DlPulse 'TstTotRig.GateGo'; SimSleep 5; $st = DlW 'TstTot.Status'
  [void](SimWait { -not (DlB 'TstTotRig.Busy') } 30 0); SimSleep 1
  DlCheck "Z3a FlowBad, 2 units/s for 20 s: TotalDay $(DlF 'TstTot.TotalDay') (0, held), Status $st (bits 1, 2, 6)" ((DlF 'TstTot.TotalDay') -eq 0 -and ($st -band 70) -eq 70)
  DlSetB 'TstTotRig.Bad' $false; SimSleep 0.5; DlGate 2 20; $day = DlF 'TstTot.TotalDay'
  DlCheck "Z3b good again, 2 units/s for 20 s: TotalDay $day (40 within 0.5 %)" ([Math]::Abs($day - 40) -le 0.2)
  # Sim: SimFlow instead of Flow, FlowBad ignored; timed from outside (0.8 CPU s per poll at scale 20): a wide window
  DlSetB 'TstTotRig.Bad' $true; DlSetF 'TstTot.SimFlow' 3; DlSetB 'TstTot.Sim' $true; SimSleep 10; $st = DlW 'TstTot.Status'; DlSetB 'TstTot.Sim' $false
  $ds = [Math]::Round((DlF 'TstTot.TotalDay') - $day, 2)
  DlCheck "Z3c Sim for 10 s at SimFlow 3 with FlowBad: TotalDay grew by $ds (30, +-3 outside timing), Status $st (bit 5, not bit 1)" ((DlNear $ds 30 3) -and ($st -band 32) -ne 0 -and ($st -band 2) -eq 0)
  DlSetB 'TstTotRig.Bad' $false; DlSetF 'TstTot.SimFlow' 0; DlPulse 'TstTot.OpAck'
  DlSave }

function DlZ4 { DlBegin 'Z4' 'CPU STOP -> RUN: Total, TotalDay, Pulses, Cutoff, PulseQty kept' ($DlZW + 'TstTot.Cutoff','TstTot.PulseQty')
  DlTotHome; DlSetF 'TstTot.Cutoff' 0.2; DlSetF 'TstTot.PulseQty' 5; DlGate 1 10; SimSleep 2
  $t = DlF 'TstTot.Total'; $d = DlF 'TstTot.TotalDay'; $p = DlD 'TstTot.Pulses'; $vol = DlF 'TstTotRig.Volume'
  SimRestart 'Bench.Ticks'; SimSleep 1
  DlCheck "Z4 Total $t -> $(DlF 'TstTot.Total'), TotalDay $d -> $(DlF 'TstTot.TotalDay') (= the rig volume ${vol}, 1 unit/s for 10 s, the gate +-1 cycle), Pulses $p -> $(DlD 'TstTot.Pulses'), Cutoff $(DlF 'TstTot.Cutoff') (0.2), PulseQty $(DlF 'TstTot.PulseQty') (5) kept" ((DlF 'TstTot.Total') -eq $t -and (DlF 'TstTot.TotalDay') -eq $d -and (DlNear $d $vol 0.01) -and (DlD 'TstTot.Pulses') -eq $p -and (DlNear (DlF 'TstTot.Cutoff') 0.2 0.001) -and (DlNear (DlF 'TstTot.PulseQty') 5 0.001))
  DlSetF 'TstTot.Cutoff' 0; DlSetF 'TstTot.PulseQty' 10
  DlSave }

# ================= stage 5 in the demo plant: FCV01, FQ01, P03 =================
function DlD5 { DlBegin 'D5' 'plant steady: FCV01 (LibValvePos) on LIC01, FQ01 (LibTotal) on T01.Qout, P03 spare' @('LIC01.Out','FCV01.Mode','FCV01.PosRef','FCV01.Out','FCV01.Pos','FCV01.Fault','T01.FcvPos','T01.Qout','FQ01.FlowAct','FQ01.TotalDay','FQ01.Pulses','P03.Mode','P03.Out','P03.Fault','P03.SpdRef')
  DlSteady
  DlCheck "D5a FCV01 Auto (Mode $(DlI 'FCV01.Mode')), PosRef $(DlF 'FCV01.PosRef') = LIC01.Out $(DlF 'LIC01.Out'), Pos $(DlF 'FCV01.Pos') = T01.FcvPos $(DlF 'T01.FcvPos') (+-2), no fault" ((DlI 'FCV01.Mode') -eq 2 -and (DlNear (DlF 'FCV01.PosRef') (DlF 'LIC01.Out') 1) -and (DlNear (DlF 'FCV01.Pos') (DlF 'T01.FcvPos') 2) -and -not (DlB 'FCV01.Fault'))
  DlPulse 'FQ01.OpReset'; $p0 = DlD 'FQ01.Pulses'; SimSleep 30; $day = DlF 'FQ01.TotalDay'; $q = DlF 'T01.Qout'
  DlCheck "D5b FQ01: FlowAct $(DlF 'FQ01.FlowAct') = Qout $q l/s; TotalDay $day l after 30 s (Qout x 30, +-10 % outside timing), $((DlD 'FQ01.Pulses') - $p0) pulses of 10 l" ((DlNear (DlF 'FQ01.FlowAct') $q 0.1) -and (DlNear $day ($q * 30) ($q * 3)) -and ((DlD 'FQ01.Pulses') - $p0) -ge [Math]::Floor($day / 10) - 1)
  DlCheck "D5c P03 exists, Off (Mode $(DlI 'P03.Mode')), no output, no fault, SpdRef 0" ((DlI 'P03.Mode') -eq 0 -and -not (DlB 'P03.Out') -and -not (DlB 'P03.Fault') -and (DlF 'P03.SpdRef') -eq 0)
  DlSave }


# one wrong sample of a feedback must not cost the controller its integral (LIC01 tracked on XV01.Opened before: 70 % off, 9 minutes)
function DlD6 { DlBegin 'D6' 'plant steady at 50 %: the open switch of XV01 reads wrong for one call, then for 1.5 s; LIC01 beside its steady value' @('LIC01.Out','LIC01.TrkOn','LIC01.Status','XV01.Opened','XV01.Fault','T01.LevelPct')
  foreach($c in @(0.0001, 'one call'), @(1.5, '1.5 s')){
    DlSteady; SimSleep 60; $o0 = DlF 'LIC01.Out'; $l0 = DlF 'T01.LevelPct'; DlSetF 'XV01_Rig.ZsoSecs' $c[0]; $m = 0.0; $ml = 0.0; $t0 = $sim.SystemTime
    while(($sim.SystemTime - $t0).TotalSeconds -lt 120){ $m = [Math]::Max($m, [Math]::Abs((DlF 'LIC01.Out') - $o0)); $ml = [Math]::Max($ml, [Math]::Abs((DlF 'T01.LevelPct') - $l0)) }
    DlCheck "D6 $($c[1]): the hook has run out ($(DlF 'XV01_Rig.ZsoSecs')), LIC01.Out $o0 %, at most $([Math]::Round($m, 3)) % off in 120 s (1), level at most $([Math]::Round($ml, 3)) % off (1), XV01 no fault" ((DlF 'XV01_Rig.ZsoSecs') -le 0 -and $o0 -gt 20 -and $m -le 1 -and $ml -le 1 -and -not (DlB 'XV01.Fault')) }
  DlSave }

# ================= optional, stage 5: restart (brief section 1 "Restart"), each alone after the whole run =================
function DlX6 { DlBegin 'X6' 'VSD over CPU STOP -> RUN: trip, first-out, start history, Man, OpSpd, a parameter kept' ($DlXW + 'TstVsd.StartWait','TstVsd.Tripped','TstVsd.FirstOut','TstVsd.OpMode','TstVsd.RampUp')
  DlVsdHome; DlSetI 'TstVsd.MaxStarts' 2; DlSetF 'TstVsd.StartWin' 600; DlSetF 'TstVsd.RampUp' 25; DlSetI 'TstVsd.OpMode' 1
  for($i = 1; $i -le 2; $i++){ DlPulse 'TstVsd.OpStart'; SimSleep 2; DlPulse 'TstVsd.OpStop'; SimSleep 2 }
  DlSetF 'TstVsd.OpSpd' 70; DlSetB 'TstVsd.SafIlk2' $false; SimSleep 0.5; DlSetB 'TstVsd.SafIlk2' $true; SimSleep 0.5
  $w = DlF 'TstVsd.StartWait'
  SimRestart 'Bench.Ticks'; SimSleep 1
  DlCheck "X6a after the restart: Tripped $(DlB 'TstVsd.Tripped') (kept, still needs its reset), OpMode $(DlI 'TstVsd.OpMode') (1), OpSpd $(DlF 'TstVsd.OpSpd') (70), RampUp $(DlF 'TstVsd.RampUp') (25), MaxStarts $(DlI 'TstVsd.MaxStarts') (2)" ((DlB 'TstVsd.Tripped') -and (DlI 'TstVsd.OpMode') -eq 1 -and (DlNear (DlF 'TstVsd.OpSpd') 70 0.01) -and (DlNear (DlF 'TstVsd.RampUp') 25 0.01) -and (DlI 'TstVsd.MaxStarts') -eq 2 -and -not (DlB 'TstVsd.Out'))
  DlCheck "X6b start history kept: StartInh $(DlB 'TstVsd.StartInh'), wait $(DlF 'TstVsd.StartWait') s (before the stop $w s; CPU run time, the stop does not count)" ((DlB 'TstVsd.StartInh') -and (DlF 'TstVsd.StartWait') -gt 0 -and (DlF 'TstVsd.StartWait') -le $w)
  DlPulse 'TstVsd.OpReset'; SimSleep 0.5
  DlCheck "X6c reset: trip cleared, Man: no start" (-not (DlB 'TstVsd.Tripped') -and -not (DlB 'TstVsd.Out'))
  DlSetI 'TstVsd.MaxStarts' 6; DlSetF 'TstVsd.StartWin' 3600; DlSetF 'TstVsd.RampUp' 10; DlSetI 'TstVsd.OpMode' 0
  DlSave }

function DlY6 { DlBegin 'Y6' 'position valve over CPU STOP -> RUN: deviation fault, Man, DevTime kept' ($DlYW + 'TstVpos.DevTime','TstVpos.OpMode')
  DlVposHome; DlSetF 'TstVpos.DevTime' 5; DlSetI 'TstVpos.OpMode' 1; SimSleep 0.5; DlSetF 'TstVpos.OpPos' 40
  [void](SimWait { DlNear (DlF 'TstVpos.Pos') 40 0.5 } 10 0.5)
  DlSetB 'TstVposRig.Stuck' $true; DlSetF 'TstVpos.OpPos' 90; [void](SimWait { DlB 'TstVpos.Fault' } 15 0)
  DlSetB 'TstVposRig.Stuck' $false; [void](SimWait { (DlF 'TstVpos.Pos') -lt 0.5 } 10 0)   # at FailPos, fault latched
  SimRestart 'Bench.Ticks'; SimSleep 1
  DlCheck "Y6a after the restart: Fault $(DlB 'TstVpos.Fault') code $(DlI 'TstVpos.FaultCode') (kept), OpMode $(DlI 'TstVpos.OpMode') (1), DevTime $(DlF 'TstVpos.DevTime') (5), PosRef $(DlF 'TstVpos.PosRef') (FailPos 0)" ((DlB 'TstVpos.Fault') -and (DlI 'TstVpos.FaultCode') -eq 1 -and (DlI 'TstVpos.OpMode') -eq 1 -and (DlNear (DlF 'TstVpos.DevTime') 5 0.01) -and (DlF 'TstVpos.PosRef') -eq 0)
  DlPulse 'TstVpos.OpReset'; SimSleep 0.5; DlSetF 'TstVpos.OpPos' 30; SimSleep 3
  DlCheck "Y6b reset at FailPos: cleared, Man OpPos 30 -> Pos $(DlF 'TstVpos.Pos')" (-not (DlB 'TstVpos.Fault') -and (DlNear (DlF 'TstVpos.Pos') 30 0.5))
  DlSetF 'TstVpos.DevTime' 15; DlSetI 'TstVpos.OpMode' 2
  DlSave }

# ================= optional: retentive counters =================
function DlR1 { DlBegin 'R1' 'CPU STOP -> RUN: latched trip, first-out, start history, operator mode and counters kept (brief: Restart)' ($DlMW + 'TstMotor.OpMode')
  DlMotorHome; DlSetI 'TstMotor.MaxStarts' 3; DlSetF 'TstMotor.StartWin' 600; SimSleep 605   # the window empty (the history is retentive)
  DlSetI 'TstMotor.OpMode' 1
  for($k = 1; $k -le 2; $k++){ DlPulse 'TstMotor.OpStart'; SimSleep 3; DlPulse 'TstMotor.OpStop'; SimSleep 3 }
  DlPulse 'TstMotor.OpStart'; SimSleep 3                                   # the 3rd start: the window is full
  DlSetB 'TstMotor.SafIlk1' $false; SimSleep 1; DlSetB 'TstMotor.SafIlk1' $true; SimSleep 1   # trips the running motor
  $h = DlF 'TstMotor.RunHrs'; $s = DlD 'TstMotor.Starts'; $w = DlF 'TstMotor.StartWait'
  DlCheck "R1a before the stop: Tripped, FirstOut $(DlI 'TstMotor.FirstOut'), StartInh with $w s to wait, Man" ((DlB 'TstMotor.Tripped') -and (DlI 'TstMotor.FirstOut') -eq 1 -and (DlB 'TstMotor.StartInh') -and (DlI 'TstMotor.OpMode') -eq 1)
  SimRestart 'Bench.Ticks'; SimSleep 1
  $w2 = DlF 'TstMotor.StartWait'
  DlCheck "R1b after STOP -> RUN, no reset: Tripped $(DlB 'TstMotor.Tripped'), FirstOut $(DlI 'TstMotor.FirstOut'), OpMode $(DlI 'TstMotor.OpMode') (1), start limit still holds ($w -> $w2 s: only CPU run time counts, the waits around the restart are about 100 s of it at scale 20), RunHrs $h -> $(DlF 'TstMotor.RunHrs'), Starts $s -> $(DlD 'TstMotor.Starts'), off" ((DlB 'TstMotor.Tripped') -and (DlI 'TstMotor.FirstOut') -eq 1 -and (DlI 'TstMotor.OpMode') -eq 1 -and (DlB 'TstMotor.StartInh') -and $w2 -le $w -and $w2 -ge $w - 150 -and (DlF 'TstMotor.RunHrs') -eq $h -and (DlD 'TstMotor.Starts') -eq $s -and -not (DlB 'TstMotor.Out'))
  DlPulse 'TstMotor.OpReset'; SimSleep 1
  DlCheck 'R1c reset after the restart clears the trip, no start (Man)' (-not (DlB 'TstMotor.Tripped') -and -not (DlB 'TstMotor.Out'))
  DlSetI 'TstMotor.MaxStarts' 0; DlSetF 'TstMotor.StartWin' 3600; DlSetI 'TstMotor.OpMode' 0
  DlSave }

function DlR2 { DlBegin 'R2' 'CPU STOP -> RUN for valve, analog, PID, and a motor and a valve as multi-instances in a unit block' @('TstValve.Fault','TstValve.FaultCode','TstValve.OpMode','TstValve.TravTime','TstAnalog.LimH','TstAnalog.Supp','TstPid.OpMode','TstPid.OpSp','TstPid.Kp','Unit.M1.Tripped','Unit.M1.FirstOut','Unit.M1.OpMode','Unit.M1.MaxStarts','Unit.M1.Starts','Unit.V1.OpMode','Unit.V1.Fault')
  DlValveHome; DlSetI 'TstValve.OpMode' 1; DlSetF 'TstValve.TravTime' 12; DlSetB 'TstValveRig.ZsoOff' $true; DlPulse 'TstValve.OpOpen'
  [void](SimWait { DlB 'TstValve.Fault' } 20 0); DlSetB 'TstValveRig.ZsoOff' $false; [void](SimWait { DlB 'TstValve.Closed' } 15 0)
  DlAnalogHome; DlSetF 'TstAnalog.LimH' 77; DlSetB 'TstAnalog.Supp' $true
  DlPidHome; DlSetF 'TstPid.OpSp' 42; DlSetF 'TstPid.Kp' 3; SimSleep 0.5; DlSetI 'TstPid.OpMode' 2
  DlSetI 'Unit.M1.OpMode' 1; DlSetI 'Unit.M1.MaxStarts' 9; DlPulse 'Unit.M1.OpStart'; SimSleep 3; DlPulse 'Unit.M1.OpStop'; SimSleep 1
  DlSetB 'Unit.M1.SafIlk3' $false; SimSleep 0.5; DlSetB 'Unit.M1.SafIlk3' $true; DlSetI 'Unit.V1.OpMode' 1; SimSleep 0.5
  $st = DlD 'Unit.M1.Starts'
  DlCheck "R2a before: valve fault $(DlI 'TstValve.FaultCode'), unit motor Tripped $(DlB 'Unit.M1.Tripped') FirstOut $(DlI 'Unit.M1.FirstOut') (3, tripped while stopped), Starts $st" ((DlB 'TstValve.Fault') -and (DlB 'Unit.M1.Tripped') -and (DlI 'Unit.M1.FirstOut') -eq 3 -and $st -ge 1)
  SimRestart 'Bench.Ticks'; SimSleep 1
  DlCheck "R2b valve: Fault $(DlB 'TstValve.Fault') code $(DlI 'TstValve.FaultCode') (1), OpMode $(DlI 'TstValve.OpMode') (1), TravTime $(DlF 'TstValve.TravTime') (12) kept" ((DlB 'TstValve.Fault') -and (DlI 'TstValve.FaultCode') -eq 1 -and (DlI 'TstValve.OpMode') -eq 1 -and (DlNear (DlF 'TstValve.TravTime') 12 0.001))
  DlCheck "R2c analog: LimH $(DlF 'TstAnalog.LimH') (77), Supp $(DlB 'TstAnalog.Supp') kept; PID: OpMode $(DlI 'TstPid.OpMode') (2), OpSp $(DlF 'TstPid.OpSp') (42), Kp $(DlF 'TstPid.Kp') (3) kept" ((DlNear (DlF 'TstAnalog.LimH') 77 0.001) -and (DlB 'TstAnalog.Supp') -and (DlI 'TstPid.OpMode') -eq 2 -and (DlNear (DlF 'TstPid.OpSp') 42 0.001) -and (DlNear (DlF 'TstPid.Kp') 3 0.001))
  DlCheck "R2d multi-instance in the unit: Tripped $(DlB 'Unit.M1.Tripped'), FirstOut $(DlI 'Unit.M1.FirstOut') (3), OpMode $(DlI 'Unit.M1.OpMode') (1), MaxStarts $(DlI 'Unit.M1.MaxStarts') (9), Starts $(DlD 'Unit.M1.Starts') ($st); valve OpMode $(DlI 'Unit.V1.OpMode') (1)" ((DlB 'Unit.M1.Tripped') -and (DlI 'Unit.M1.FirstOut') -eq 3 -and (DlI 'Unit.M1.OpMode') -eq 1 -and (DlI 'Unit.M1.MaxStarts') -eq 9 -and (DlD 'Unit.M1.Starts') -eq $st -and (DlI 'Unit.V1.OpMode') -eq 1)
  DlPulse 'Unit.M1.OpReset'; DlSetI 'Unit.M1.OpMode' 0; DlSetI 'Unit.V1.OpMode' 2
  DlPulse 'TstValve.OpReset'; DlSetI 'TstValve.OpMode' 2; DlSetF 'TstValve.TravTime' 15; DlSetF 'TstAnalog.LimH' 80; DlSetB 'TstAnalog.Supp' $false
  DlSetI 'TstPid.OpMode' 1; DlSetF 'TstPid.OpSp' 50; DlSetF 'TstPid.Kp' 2
  DlSave }

# ================= version 2.0.0: 26_rig_step.scl. It runs ONCE after a CPU start (about 330 s of CPU time), DlL1 starts it =================
# row of the rig: good call in which Bad goes . good call in which the wrong value stands with Bad FALSE (0 = never); from the rule, before the first run
$global:DlRel = '3.0','3.0','3.0','3.0','3.0','3.0','3.0','3.0','6.0','6.0','3.0','3.0','3.0','3.0','3.0','3.0','3.0','6.0','3.0','3.0','3.0','3.0','3.0','3.0','3.0','3.0','3.0','3.0','3.0','3.0','3.0','3.0','3.0','3.0','2.0','4.0','4.0','3.0','3.0','3.0','3.0','3.0','3.0','0.0','0.0','0.0','0.0','3.0'
function DlL1 { DlBegin 'L1' 'StepRig: what the blocks count of the time between two calls, tasks of 0.1 to 5 s from the first call on, and behind gaps of 0.3 to 31 s' @('StepRig.Done','StepRig.Tick')
  if(DlB 'StepRig.Done'){ SimRestart 'Bench.Ticks'; SimSleep 1 }
  DlSetB 'StepRig.Run' $true; [void](SimWait { DlB 'StepRig.Done' } 600 1)
  DlCheck "L1a ran to the end, $(DlD 'StepRig.Tick') cycles (3300)" ((DlB 'StepRig.Done') -and (DlD 'StepRig.Tick') -eq 3300)
  0..4 | % { $i = $_; $c = 0..5 | % { DlF "StepRig.Cnt[$(6 * $i + $_)]" }; $r = 0..5 | % { DlF "StepRig.Gone[$(6 * $i + $_)]" }
    $ok = $c[0] -eq 0 -and (DlNear $c[1] ([Math]::Min($r[1], 1.0)) 0.01); 2..5 | % { if(-not (DlNear $c[$_] $r[$_] 0.01)){ $ok = $false } }
    DlCheck "L1b LibTotal every $(('0.1','0.5','1','2','5')[$i]) s, calls 1 to 6: counted $($c -join ' / ') s of $($r -join ' / ') s gone (first 0, second at most 1, then all, +-0.01)" $ok }
  0..4 | % { $g = DlF "StepRig.GRef[$_]"; $c = DlF "StepRig.GCnt[$_]"; $n = DlF "StepRig.GNxt[$_]"
    DlCheck "L1c every 0.1 s, then a gap of $g s: counted $c s (all up to 1.0, +-0.01), the next call $n s (0.1)" ((DlNear $c ([Math]::Min($g, 1.0)) 0.01) -and (DlNear $n 0.1 0.02)) }
  DlSave }
function DlL2 { DlBegin 'L2' 'StepRig: 48 rows of readings around a fault, 21 of them with a write of a client into one or two memories: in which good call Bad goes, and whether the wrong value (80 in place of 50 %) gets out' @('StepRig.Done')
  $b = @(); 1..48 | % { $g = "$(DlI "StepRig.Goes[$_]").$(DlI "StepRig.Wrong[$_]")"; if($g -ne $DlRel[$_ - 1]){ $b += "row ${_}: $g, wanted $($DlRel[$_ - 1])" } }
  DlCheck "L2 $(48 - $b.Count) of 48 rows as the rule says (good call in which Bad goes . good call with the wrong value out): $(if($b.Count){ $b -join '; ' } else { $DlRel -join ' ' })" ((DlB 'StepRig.Done') -and $b.Count -eq 0)
  DlSave }
function DlL3 { DlBegin 'L3' 'StepRig: LibPid every 2 and 5 s beside the plain law; one number written into pvOld or dFilt, beside version 1.2 in the same CPU' @('StepRig.Done')
  1..2 | % { DlCheck "L3a LibPid every $(('2','5')[$_ - 1]) s, Td 10: at most $(DlF "StepRig.LawD[$_]") % from the plain law (0.1), whose output moved by $(DlF "StepRig.LawM[$_]") % (above 3: the rig sees something)" ((DlB 'StepRig.Done') -and (DlF "StepRig.LawD[$_]") -le 0.1 -and (DlF "StepRig.LawM[$_]") -gt 3) }
  0..7 | % { $n = DlI "StepRig.LimN[$_]"; $o = DlI "StepRig.LimO[$_]"; $w = "$(('pvOld','dFilt')[[int][Math]::Floor($_ / 4)]) := $(('95','5')[[int][Math]::Floor($_ / 2) % 2]), Td $(('10','30')[$_ % 2])"
    DlCheck "L3b ${w}: output at a limit in $n calls (at most 1), moved by $(DlF "StepRig.MovN[$_]") %; version 1.2: $o calls, $(DlF "StepRig.MovO[$_]") %" ($n -le 1 -and ($_ -ge 6 -or $o -gt 1)) }
  DlSave }
function DlL5 { DlBegin 'L5' 'StepRig: the process goes from 50 to 80 % during a fault of 10 calls, one reading of 10 % in good call 1, 2, 3 or none; BadDly 0, FiltT 0' @('StepRig.Done')
  0..3 | % { $g = DlI "StepRig.MvG[$_]"; $p = DlF "StepRig.MvP[$_]"
    DlCheck "L5 wrong reading in good call $(('-','1','2','3')[$_]): Bad goes in good call $g (3) with Pv $p (80 +-0.1, not the 50 from before the fault)" ((DlB 'StepRig.Done') -and $g -eq 3 -and (DlNear $p 80 0.1)) }
  DlSave }
# the memory of RUNTIME is a 64-bit count (3.312E9 per s on this simulated CPU) in the place of an LReal: written as such
# 27_rig_release.scl; the numbers are those of the rule in words (a model beside the offline check), not of the block: % in step 39 (before the fault), 60 (the call that takes over), 80 and 160
$global:DlRelease = @(50.29,50.28,54.92,64.97),@(50.29,30.00,34.64,44.69),@(50.29,50.28,50.95,53.61),@(50.29,40.00,40.67,43.33),@(50.29,50.28,54.92,64.97),@(50.29,50.28,53.40,64.23),@(50.00,50.00,54.62,62.11),@(50.29,50.28,54.92,64.97),@(50.29,50.28,54.92,64.97),@(50.29,50.28,54.92,64.97),@(50.29,50.28,50.95,53.61),@(0.00,0.00,0.67,3.33)
$global:DlRelWhat = 'output held','safe value','Man in the fault','tracking in the fault','not called for 1 s in the fault','a second fault 0.3 s behind the first','Ti 0, output held','no number written into e2 in the fault','1E11 written into rest while it comes in','-50 written into e1 in the fault','another source of Pv in the fault','bad from the first call on'
function DlL6 { DlBegin 'L6' 'RelRig: LibPid behind a bad signal; error 3 when it came, 10 behind it, Kp 2: 14 % were missed and come in with Ti / 10 = 6 s' @('RelRig.Done','RelRig.Tick')
  if(DlB 'RelRig.Done'){ SimRestart 'Bench.Ticks'; SimSleep 1 }
  DlSetB 'RelRig.Run' $true; [void](SimWait { DlB 'RelRig.Done' } 120 1)
  DlCheck "L6a ran to the end, step $(DlI 'RelRig.Tick') (161)" ((DlB 'RelRig.Done') -and (DlI 'RelRig.Tick') -eq 161)
  0..11 | % { $i = $_; $v = @((DlF "RelRig.Before[$i]"), (DlF "RelRig.First[$i]"), (DlF "RelRig.Mid[$i]"), (DlF "RelRig.Last[$i]")); $ok = DlB 'RelRig.Done'
    0..3 | % { if(-not (DlNear $v[$_] $DlRelease[$i][$_] 0.2)){ $ok = $false } }
    DlCheck "L6 $($DlRelWhat[$i]): output before, in the call that takes over, 2 and 10 s later: $($v -join ' / ') % (wanted +-0.2: $($DlRelease[$i] -join ' / '))" $ok }
  DlSave }
function DlL7 { DlBegin 'L7' 'RelRig: LibAnalog, 50 % before a fault of 2 s and 80 % behind it; Sim on in it or before it, Bad or one copy of the wait written FALSE' @('RelRig.Done')
  0..5 | % { $o = DlI "RelRig.Old[$_]"; $g = DlI "RelRig.Good[$_]"
    DlCheck "L7 $(('nothing else','Sim on in the fault, off in good call 2','Sim on before the fault, off in good call 4','Bad := FALSE in the fault and in good call 2','wait := FALSE in good call 2','wait2 := FALSE in the fault')[$_]): a value from before the fault or of Sim shown as good in $o calls (0), good from step $g on (signal back in step 60)" ((DlB 'RelRig.Done') -and $o -eq 0 -and $g -ge 60) }
  DlSave }
function DlL4 { DlBegin 'L4' 'the memory of RUNTIME of a LibTotal called every 0.1 s, written once by a client' @('StepRig.Done')
  function Put([string]$what, [scriptblock]$v){
    DlSetF 'StepRig.GMin' 9999; DlSetF 'StepRig.GMax' 0
    $old = [BitConverter]::DoubleToInt64Bits($sim.ReadDouble('StepRig.G.mem')); $sim.WriteDouble('StepRig.G.mem', [double](& $v $old)); SimSleep 2
    $a = DlF 'StepRig.GMax'; $i = DlF 'StepRig.GMin'; DlSetF 'StepRig.GMin' 9999; DlSetF 'StepRig.GMax' 0; SimSleep 2
    DlCheck "L4 $what`: one call counts $i to $a s (0 to 1.0), then again $(DlF 'StepRig.GMin') to $(DlF 'StepRig.GMax') s (0.1)" ((DlB 'StepRig.Done') -and $i -ge 0 -and $a -le 1.001 -and (DlNear (DlF 'StepRig.GMin') 0.1 0.03) -and (DlNear (DlF 'StepRig.GMax') 0.1 0.03)) }
  foreach($x in 5, 40, 2147484, -5, -40){ Put "moved by $x s" { param($o) [BitConverter]::Int64BitsToDouble($o - [int64]($x * 3.312e9)) }.GetNewClosure() }
  Put '0 written' { 0.0 }; Put '1.0 written' { 1.0 }; Put 'no number written' { [double]::NaN }
  DlSave }

function DlEnd {
  DlSetI 'TstMotor.MaxStarts' 6; DlSetF 'TstMotor.StartWin' 3600; DlSetF 'TstAnalog.FiltT' 2; DlSetI 'TstAnalog.SubstMode' 0
  DlSetI 'TstVsd.MaxStarts' 6; DlSetF 'TstVsd.RampUp' 10; DlSetF 'TstVsd.RampDn' 10; DlSetF 'TstVsd.SpdMin' 20; DlSetF 'TstVsd.SpdMax' 100
  DlSetF 'TstVpos.PosRate' 0; DlSetF 'TstVpos.DevTime' 15; DlSetF 'TstTot.PulseQty' 10; DlSetF 'TstTot.Cutoff' 0
  "END shortened values restored"
  "RESULT: $($global:DlN - $global:DlBad) of $($global:DlN) checks passed" }
function DlZero { $global:DlN = 0; $global:DlBad = 0; 'counters cleared' }
'device library tests loaded'
