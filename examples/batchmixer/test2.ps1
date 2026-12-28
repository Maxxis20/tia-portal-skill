# Batch mixer, tests 9..12, 21, 22: TEMP, AGITATE, over-temperature, CIP, route.
# Uses the infra of test.ps1 (dot-source that first; nothing of it is redefined here). Simulator at time scale 20:
# one outside read costs about 0.8 s of CPU time, so every duration is measured on the program's clock "G".Clock
# and every bound is loose (a delay test shows the delay exists and roughly fits; the bound is in the check text).
#   tia.sh sim ". 'C:\<folder>\test.ps1'; . 'C:\<folder>\test2.ps1'"
#   tia.sh sim 'BmT9a'  'BmT9b'  'BmT9c'  'BmT9d'      TEMP 25 -> 75 degC, soak, disturbance (about 65 plant min)
#   tia.sh sim 'BmT10'  'BmT11'  'BmT12'
#   tia.sh sim 'BmT21a' 'BmT21b'  'BmT22'
# Each part returns within about 100 s of real time; parts of one test share state in $global:BmX... variables.
# BmT9 / BmT21 run all parts in one command (only where the caller allows long commands).

function BmXClk { [Math]::Round([double]$sim.ReadDouble('G.Clock'), 1) }      # plant clock, s (LReal)
function BmXLogCount($mark, [int]$code, [int]$src, [int]$val){
  @(BmLogSince $mark | ? { $_.Code -eq $code -and $_.Src -eq $src -and [Math]::Round([double]$_.Val) -eq $val }).Count }
function BmXTemp([double]$degC){                       # vessel and sensor at a temperature
  BmSetF 'Plant.VesselT' $degC
  [void](SimWait { [Math]::Abs((BmF 'TT01.Pv') - $degC) -lt 0.3 } 300 2) }
function BmXAgit([double]$spd){                        # AGITATE with Keep at a speed, wait until at speed
  BmSetF 'G.Ph[4].P[1]' $spd; BmSetF 'G.Ph[4].P[2]' 0; BmSetB 'G.Ph[4].Keep' $true
  BmCmd 4 Start
  [void](BmWaitState 4 1 10)
  [void](SimWait { (BmF 'AG01.Spd') -ge ($spd - 2) } 30 0) }
function BmXTempStart([double]$sp, [double]$rate, [double]$soak){
  BmSetF 'G.Ph[5].P[1]' $sp; BmSetF 'G.Ph[5].P[2]' $rate; BmSetF 'G.Ph[5].P[3]' $soak; BmSetB 'G.Ph[5].Keep' $false
  BmCmd 5 Start
  [void](BmWaitState 5 1 10) }
# deviation of the actual from the ramp, largest seen, while waiting for a condition
function BmXTrackDev([scriptblock]$until, [double]$limit){
  SimWait { $d = [Math]::Abs((BmF 'TT01.Pv') - (BmF 'G.TempSp')); if($d -gt $global:BmX9Dev){ $global:BmX9Dev = $d }
            & $until } $limit 0 }

# ---------------------------------------------------------------- 9: TEMP ramp, soak, disturbance
function BmT9a {
  BmHome
  BmBegin 9 'temp-ramp-soak' 'TEMP on 600 kg: 25 -> 75 degC at 1 K/min (AGITATE 60 %), soak 10 min; a disturbance of 150 kW in the soak leaves the band, the soak timer pauses and resumes; never heating and cooling together'
  BmSetF 'Plant.Vessel' 600
  BmXTemp 25
  BmXAgit 60
  BmCheck ('AGITATE RUNNING at 60 %: state ' + (BmState 4) + ', speed ' + (BmF 'AG01.Spd')) ((BmState 4) -eq 1 -and (BmF 'AG01.Spd') -ge 55)
  $global:BmX9Both0 = BmD 'Plant.BothOpenTicks'
  BmXTempStart 75 1 10
  $global:BmX9T0 = BmXClk
  BmCheck ('TEMP RUNNING in Ramp: state ' + (BmState 5) + ', step ' + (BmI 'Seq_Temp_DB.S_NO')) ((BmState 5) -eq 1 -and (BmB 'Seq_Temp_DB.Ramp.X'))
  [void](SimWait { (BmXClk) - $global:BmX9T0 -ge 300 } 400 0)          # the first 5 min are not judged
  $global:BmX9Dev = 0.0
  [void](BmXTrackDev { (BmXClk) - $global:BmX9T0 -ge 1500 } 1400)
  BmCheck ("ramp minutes 5..25: |actual - ramp| max $([Math]::Round($global:BmX9Dev,2)) K (<= 2 K), set value " + (BmF 'G.TempSp')) ($global:BmX9Dev -le 2.0)
}
function BmT9b {
  [void](BmXTrackDev { BmB 'Seq_Temp_DB.Soak.X' } 2600)
  $global:BmX9TS = BmXClk
  $rampMin = ($global:BmX9TS - $global:BmX9T0) / 60
  BmCheck ("ramp minutes 5..end: |actual - ramp| max $([Math]::Round($global:BmX9Dev,2)) K (<= 2 K)") ($global:BmX9Dev -le 2.0)
  BmCheck ("soak reached after $([Math]::Round($rampMin,1)) min of ramp (50 K at 1 K/min: 48..60 min), actual " + (BmF 'TT01.Pv')) ((BmB 'Seq_Temp_DB.Soak.X') -and $rampMin -ge 48 -and $rampMin -le 60)
}
function BmT9c {
  [void](SimWait { (BmF 'Temp.SoakSec') -ge 120 } 400 0)
  BmSetF 'Plant.Disturb' 150
  $out = SimWait { -not (BmB 'Temp.InBand') } 600 0
  $s1 = BmF 'Temp.SoakSec'; $c1 = BmXClk
  SimSleep 30
  $s2 = BmF 'Temp.SoakSec'; $c2 = BmXClk
  $stillOut = -not (BmB 'Temp.InBand')
  BmCheck ("disturbance 150 kW: out of the +-1 K band after $out s; soak timer $s1 -> $s2 s over $([Math]::Round($c2-$c1,1)) s out of band (paused: change <= 0.5 s)") ($out -ge 0 -and $stillOut -and ($s2 - $s1) -le 0.5)
  BmSetF 'Plant.Disturb' 0
  $back = SimWait { BmB 'Temp.InBand' } 900 5
  $s3 = BmF 'Temp.SoakSec'; $c3 = BmXClk
  SimSleep 30
  $s4 = BmF 'Temp.SoakSec'; $c4 = BmXClk
  $global:BmX9Paused = ($c3 - $c1) - ($s3 - $s1)
  BmCheck ("disturbance off: back in the band after $back s; soak timer $s3 -> $s4 s over $([Math]::Round($c4-$c3,1)) s (resumed: >= 20 s of 30)") ($back -ge 0 -and ($s4 - $s3) -ge 20)
}
function BmT9d {
  [void](SimWait { (BmState 5) -eq 5 } 1400 0)
  $tE = BmXClk
  $soak = $tE - $global:BmX9TS
  BmCheck ("TEMP COMPLETE after $([Math]::Round($soak,0)) s from soak start; soak timer " + (BmF 'Temp.SoakSec') + " s; out of the band $([Math]::Round($soak - 600,0)) s in all, of that about $([Math]::Round($global:BmX9Paused,0)) s in the forced excursion, the rest in the swing back after it (COMPLETE, timer at 600 s, span >= 600 s + the forced pause)") ((BmState 5) -eq 5 -and (BmF 'Temp.SoakSec') -ge 599.9 -and $soak -ge (600 + $global:BmX9Paused - 5))
  BmCheck ('no hold of TEMP: Holds ' + (BmI 'G.Ph[5].Holds')) ((BmI 'G.Ph[5].Holds') -eq 0)
  $both = (BmD 'Plant.BothOpenTicks') - $global:BmX9Both0
  BmCheck "heating and cooling never together: model ticks with both flowing $both (every scan, counted in the model)" ($both -eq 0)
  BmCheck ('jacket closed after COMPLETE: HeatOn ' + (BmB 'G.HeatOn') + ', HeatPos ' + (BmF 'G.HeatPos') + ', CoolPos ' + (BmF 'G.CoolPos') + ', TIC01 mode ' + (BmI 'TIC01.Mode')) (-not (BmB 'G.HeatOn') -and (BmF 'G.HeatPos') -eq 0 -and (BmF 'G.CoolPos') -eq 0 -and (BmI 'TIC01.Mode') -eq 1)
  BmSave
}
function BmT9 { BmT9a; BmT9b; BmT9c; BmT9d }

# ---------------------------------------------------------------- 10: HOLD in the soak
function BmT10 {
  BmHome
  BmBegin 10 'temp-hold-soak' 'TEMP 75 degC on 600 kg already at 75 degC, soak 10 min; HOLD at soak minute 4, 2 min HELD, RESTART: soak ends 6 min after RESTART (+-10 s)'
  BmSetF 'Plant.Vessel' 600
  BmXTemp 75
  BmXAgit 60
  $both0 = BmD 'Plant.BothOpenTicks'
  BmXTempStart 75 1 10
  $soakAt = SimWait { BmB 'Seq_Temp_DB.Soak.X' } 120 0
  BmCheck "ramp from the actual 75 degC: Soak after $soakAt s (< 60 s)" ($soakAt -ge 0 -and $soakAt -lt 60)
  [void](SimWait { (BmF 'Temp.SoakSec') -ge 240 } 600 0)
  BmCmd 5 Hold
  [void](BmWaitState 5 3 20)
  $sk1 = BmF 'Temp.SoakSec'; $tH = BmXClk
  BmCheck ("HOLD at soak $sk1 s (240 s + poll): state " + (BmState 5) + ', step ' + (BmI 'Seq_Temp_DB.S_NO') + ' (Held = 5), set value ' + (BmF 'G.TempSp')) ((BmState 5) -eq 3 -and (BmB 'Seq_Temp_DB.Held.X') -and [Math]::Abs((BmF 'G.TempSp') - 75) -lt 0.01)
  [void](SimWait { (BmXClk) - $tH -ge 120 } 200 0)
  $sk2 = BmF 'Temp.SoakSec'
  BmCheck ("2 min HELD: soak timer frozen $sk1 -> $sk2 s, actual " + (BmF 'TT01.Pv') + ' (controller keeps 75)') ([Math]::Abs($sk2 - $sk1) -le 0.2 -and [Math]::Abs((BmF 'TT01.Pv') - 75) -le 1.0)
  BmCmd 5 Restart
  [void](BmWaitState 5 1 20)
  $tR = BmXClk
  BmCheck ('RESTART straight back to Soak (in the band): step ' + (BmI 'Seq_Temp_DB.S_NO') + ' (Soak = 3)') ((BmState 5) -eq 1 -and (BmB 'Seq_Temp_DB.Soak.X'))
  [void](SimWait { (BmState 5) -eq 5 } 600 0)
  $tE = BmXClk
  $d = $tE - $tR
  BmCheck ("soak ended $([Math]::Round($d,1)) s after RESTART (360 s +-10 s, poll grain about 1 s); remaining at RESTART was $([Math]::Round(600 - $sk2,1)) s") ((BmState 5) -eq 5 -and [Math]::Abs($d - 360) -le 10)
  BmCheck ('the hold recorded: Holds ' + (BmI 'G.Ph[5].Holds') + ', HoldSec ' + (BmF 'G.Ph[5].HoldSec')) ((BmI 'G.Ph[5].Holds') -eq 1 -and (BmF 'G.Ph[5].HoldSec') -ge 110)
  $both = (BmD 'Plant.BothOpenTicks') - $both0
  BmCheck "heating and cooling never together: $both model ticks" ($both -eq 0)
  BmSave
}

# ---------------------------------------------------------------- 11: AGITATE limits, agitator trip in TEMP
function BmT11 {
  BmHome
  BmBegin 11 'agitate-limits-trip' 'AGITATE refused at 100 kg, stops at 125 kg falling; agitator trip during TEMP: heating shut within 1 s, TEMP and AGITATE HELD'
  BmSetF 'Plant.Vessel' 100
  [void](SimWait { [Math]::Abs((BmF 'G.Weight') - 100) -lt 2 } 30 1)
  $rc = BmI 'G.Ph[4].RefCnt'
  BmSetF 'G.Ph[4].P[1]' 60; BmSetF 'G.Ph[4].P[2]' 0; BmSetB 'G.Ph[4].Keep' $true
  BmCmd 4 Start
  SimSleep 2
  BmCheck ('START at 100 kg refused: state ' + (BmState 4) + ', Refused ' + (BmI 'G.Ph[4].Refused') + ' (105 = START, below 150 kg), RefCnt ' + $rc + ' -> ' + (BmI 'G.Ph[4].RefCnt')) ((BmState 4) -eq 0 -and (BmI 'G.Ph[4].Refused') -eq 105 -and (BmI 'G.Ph[4].RefCnt') -gt $rc)
  BmSetF 'Plant.Vessel' 200
  [void](SimWait { (BmF 'G.Weight') -gt 195 } 30 1)
  BmCmd 4 Start
  [void](BmWaitState 4 1 10)
  [void](SimWait { (BmF 'AG01.Spd') -ge 58 } 30 0)
  BmCheck ('START at 200 kg: state ' + (BmState 4) + ', speed ' + (BmF 'AG01.Spd') + ', Done ' + (BmB 'G.Ph[4].Done')) ((BmState 4) -eq 1 -and (BmF 'AG01.Spd') -ge 58 -and (BmB 'G.Ph[4].Done'))
  $mark = BmD 'G.LogN'
  BmSetF 'Plant.Vessel' 140
  SimSleep 10
  BmCheck ('140 kg: still RUNNING, state ' + (BmState 4)) ((BmState 4) -eq 1)
  BmSetF 'Plant.Vessel' 125
  $stp = SimWait { (BmState 4) -eq 7 } 30 0
  BmCheck ("125 kg: STOPPED after $stp s (orderly stop, no hold), agitator running " + (BmB 'AG01.Running') + ', HoldCause ' + (BmI 'G.Ph[4].HoldCause') + ', logged ' + (BmXLogCount $mark 9 4 8)) ($stp -ge 0 -and -not (BmB 'AG01.Running') -and (BmI 'G.Ph[4].Holds') -eq 0 -and (BmXLogCount $mark 9 4 8) -ge 1)
  BmCmd 4 Reset
  [void](BmWaitState 4 0 10)

  # agitator trip while TEMP heats
  BmSetF 'Plant.Vessel' 600
  BmXTemp 25
  BmXAgit 60
  BmXTempStart 75 1 10
  $heat = SimWait { BmB 'G.HeatOpen' } 300 0
  BmCheck "TEMP heats: heating open after $heat s" ($heat -ge 0)
  BmSetB 'Plant.AgTrip' $true
  $shut = SimWait { -not (BmB 'XV_ST.Out') -and (BmF 'TCV_H.PosRef') -le 0.0 } 30 0
  BmCheck ("agitator trip: steam shut-off and heating valve commanded closed after $shut s (<= 2 s: within 1 s plus the poll grain), AgitOk20 " + (BmB 'G.AgitOk20')) ($shut -ge 0 -and $shut -le 2.0)
  # The limit: TEMP asks for a hold when it has missed the agitator for 5 s while it needs heat, and it needs heat at the latest when the set value
  # is 1 K above the vessel. The ramp starts from the vessel at 1 K/min: 60 s after the START of TEMP. 60 + 5 = 65 s at most, even with a trip at once; 10 s for the poll and the noise
  $held = SimWait { (BmState 5) -eq 3 } 75 0
  BmCheck ("TEMP HELD after $held s (at most 65 by the program: 1 K at 1 K/min, then 5 s), HoldCause " + (BmI 'G.Ph[5].HoldCause') + ' (8 agitation lost)') ((BmState 5) -eq 3 -and (BmI 'G.Ph[5].HoldCause') -eq 8)
  [void](BmWaitState 4 3 20)
  BmCheck ('AGITATE HELD, HoldCause ' + (BmI 'G.Ph[4].HoldCause') + ' (4 device fault), run command ' + (BmB 'G.AgitRun')) ((BmState 4) -eq 3 -and (BmI 'G.Ph[4].HoldCause') -eq 4 -and -not (BmB 'G.AgitRun'))
  $ho = SimWait { -not (BmB 'G.HeatOpen') } 30 0
  BmCheck ("heating proven closed after $ho s, cooling " + (BmF 'G.CoolPos') + ' %') ($ho -ge 0)
  BmSetB 'Plant.AgTrip' $false
  BmSave
}

# ---------------------------------------------------------------- 12: over-temperature
# A stuck heating control valve alone cannot overheat the vessel (the steam shut-off closes on the controller's
# demand), so the test sticks both stems open (TCV_H at 100 %, XV_ST open with neither limit switch made: the
# library valve reports its travel fault, TEMP holds with cause 4 and the jacket interlock keeps cooling closed
# because heating is not proven closed). The vessel heats on to the alarm and the trip; then the shut-off is freed
# (it closes as commanded) and cooling must open only after heating is proven closed.
function BmT12 {
  BmHome
  BmBegin 12 'overtemp' 'TEMP 72 degC on 600 kg at 70 degC; TCV_H and XV_ST stick open (stems stuck, the shut-off without a limit switch: valve fault, TEMP HELD): alarm at the set value in use + 5 K, trip at 95 degC, shut-off and heating commanded closed, cooling opens only after heating is proven closed'
  BmSetF 'Plant.Vessel' 600
  BmXTemp 70
  BmXAgit 60
  $both0 = BmD 'Plant.BothOpenTicks'
  $mark = BmD 'G.LogN'
  BmXTempStart 72 1 120
  [void](SimWait { BmB 'XV_ST.Opened' } 120 0)
  BmSetF 'Plant.XV_ST_StuckPos' 100; BmSetI 'Plant.XV_ST_Stuck' 3; BmSetI 'Plant.TCV_H_Stuck' 2
  $hf = SimWait { (BmState 5) -eq 3 } 300 0
  BmCheck ("shut-off does not close: valve fault, TEMP HELD after $hf s, HoldCause " + (BmI 'G.Ph[5].HoldCause') + ' (4 device fault), XV_ST fault ' + (BmB 'XV_ST.Fault')) ($hf -ge 0 -and (BmI 'G.Ph[5].HoldCause') -eq 4 -and (BmB 'XV_ST.Fault'))
  $alm = SimWait { BmB 'G.OtAlarm' } 1500 0
  $ta = BmF 'TT01.Pv'; $spA = BmF 'G.TempSp'
  BmCheck ("over-temperature alarm after $alm s at $ta degC, set value in use $spA degC (frozen by the hold) + 5 K (-0.5..+1.5 with the poll), logged " + (BmXLogCount $mark 9 5 20)) ($alm -ge 0 -and ($ta - $spA) -ge 4.5 -and ($ta - $spA) -le 6.5 -and (BmXLogCount $mark 9 5 20) -eq 1)
  BmCheck ('no cooling while heating is open: controller asks CoolPos ' + (BmF 'G.CoolPos') + ', TCV_C PosRef ' + (BmF 'TCV_C.PosRef') + ' (interlock), HeatOpen ' + (BmB 'G.HeatOpen')) ((BmB 'G.HeatOpen') -and (BmF 'TCV_C.PosRef') -le 0.0)
  $trip = SimWait { BmB 'G.OtTrip' } 2400 0
  $tt = BmF 'TT01.Pv'
  BmCheck ("trip after $trip s more at $tt degC (95 degC, 94.5..96.5)") ($trip -ge 0 -and $tt -ge 94.5 -and $tt -le 96.5)
  $shut = SimWait { -not (BmB 'XV_ST.Out') -and (BmF 'TCV_H.PosRef') -le 0.0 } 20 0
  BmCheck "shut-off and heating valve commanded closed $shut s after the trip was seen (<= 2 s)" ($shut -ge 0 -and $shut -le 2.0)
  BmCheck ('TEMP stays HELD (state ' + (BmState 5) + '), trip latched ' + (BmB 'G.OtTrip') + ', TIC01 mode ' + (BmI 'TIC01.Mode') + ' (1 = manual, output 0)') ((BmState 5) -eq 3 -and (BmB 'G.OtTrip') -and (BmI 'TIC01.Mode') -eq 1)
  SimSleep 10
  BmCheck ('heating not proven closed (shut-off stuck): cooling stays closed, TCV_C PosRef ' + (BmF 'TCV_C.PosRef') + ', HeatOpen ' + (BmB 'G.HeatOpen')) ((BmB 'G.HeatOpen') -and (BmF 'TCV_C.PosRef') -le 0.0)
  BmSetI 'Plant.XV_ST_Stuck' 0                         # the shut-off moves again: it closes as commanded
  $cool = SimWait { (BmF 'TCV_C.PosRef') -ge 99 } 120 0
  BmCheck ("shut-off closed (" + (BmB 'XV_ST.Closed') + "), heating proven closed, cooling 100 % after $cool s, HeatOpen " + (BmB 'G.HeatOpen')) ($cool -ge 0 -and (BmB 'XV_ST.Closed') -and -not (BmB 'G.HeatOpen'))
  $global:BmX12T = BmF 'TT01.Pv'
  $fall = SimWait { (BmF 'TT01.Pv') -lt ($global:BmX12T - 1) } 900 0
  BmCheck "vessel cools: 1 K below $($global:BmX12T) degC after $fall s" ($fall -ge 0)
  $both = (BmD 'Plant.BothOpenTicks') - $both0
  BmCheck "heating and cooling never together: $both model ticks" ($both -eq 0)
  BmSetI 'Plant.TCV_H_Stuck' 0; BmSetI 'Plant.XV_ST_Stuck' 0
  BmSave
}

# ---------------------------------------------------------------- 21: CIP sets clean; not clean / expired refused
function BmXProcTry([string]$what){                    # START of the procedure must be refused for "not clean"
  BmSetF 'G.Ph[8].P[1]' 1; BmSetF 'G.Ph[8].P[2]' 800
  $rc = BmI 'G.Ph[8].RefCnt'
  BmCmd 8 Start
  SimSleep 2
  $why = (BmI 'G.Ph[8].Refused') % 100
  BmCheck ("$what`: batch START refused, state " + (BmState 8) + ', Refused ' + (BmI 'G.Ph[8].Refused') + ' (why 9 not clean, or 14 start checks)') ((BmState 8) -eq 0 -and (BmI 'G.Ph[8].RefCnt') -gt $rc -and ($why -eq 9 -or $why -eq 14))
  if((BmState 8) -ne 0){ BmCmd 8 Abort }
}
function BmT21a {
  BmHome
  BmBegin 21 'cip-clean' 'CIP (no acid) on the empty vessel sets clean with a time stamp; batch START refused when not clean and after expiry (CleanHrs shortened to 0.002 h for the test, restored to 24)'
  BmSetF 'G.CleanHrs' 0.002
  $exp = SimWait { -not (BmB 'G.Clean') } 120 0
  BmCheck "clean flag expired $exp s after CleanHrs 0.002 h (7.2 s)" ($exp -ge 0)
  BmXProcTry 'not clean'
  BmSetF 'G.CleanHrs' 24
  BmSetF 'Plant.Vessel' 0
  [void](SimWait { (BmF 'G.Weight') -lt 5 } 30 1)
  BmSetF 'G.Ph[7].P[1]' 0
  $global:BmX21Mark = BmD 'G.LogN'
  BmCmd 7 Start
  [void](BmWaitState 7 1 10)
  $global:BmX21T0 = BmXClk
  BmCheck ('CIP RUNNING, route ' + (BmI 'G.Route') + ' (7)') ((BmState 7) -eq 1)
  $global:BmX21Ret = 0.0
  [void](SimWait { $r = BmF 'TT02.Pv'; if($r -gt $global:BmX21Ret){ $global:BmX21Ret = $r }; (BmI 'Seq_Cip_DB.S_NO') -ge 5 -or (BmState 7) -ne 1 } 2000 0)
  $m = ((BmXClk) - $global:BmX21T0) / 60
  BmCheck ("pre-rinse and caustic done after $([Math]::Round($m,1)) min (5 + 15 min + heating of the return: 20..35 min), return up to $([Math]::Round($global:BmX21Ret,1)) degC (>= 72)") ((BmI 'Seq_Cip_DB.S_NO') -eq 5 -and $m -ge 20 -and $m -le 35 -and $global:BmX21Ret -ge 72)
}
function BmT21b {
  $cpl = SimWait { (BmState 7) -eq 5 -or (BmState 7) -eq 3 } 2000 0
  $tE = BmXClk
  $m = ($tE - $global:BmX21T0) / 60
  BmCheck ("CIP COMPLETE after $([Math]::Round($m,1)) min in all, holds " + (BmI 'G.Ph[7].Holds')) ((BmState 7) -eq 5 -and (BmI 'G.Ph[7].Holds') -eq 0)
  $at = [double]$sim.ReadDouble('G.CleanAt')
  BmCheck ("clean set: Clean " + (BmB 'G.Clean') + ", CleanAt $([Math]::Round($at,1)) s at clock $tE s (within 5 s), logged 14: " + (BmXLogCount $global:BmX21Mark 14 7 0)) ((BmB 'G.Clean') -and [Math]::Abs($tE - $at) -le 5 -and (BmXLogCount $global:BmX21Mark 14 7 0) -eq 1)
  BmCheck ('route freed: Route ' + (BmI 'G.Route') + ', outlet closed ' + (BmB 'XV_OUT.Closed') + ', pumps ' + (BmB 'P_CS.Running') + '/' + (BmB 'P_CR.Running')) ((BmI 'G.Route') -eq 0 -and -not (BmB 'P_CS.Running') -and -not (BmB 'P_CR.Running'))
  BmCmd 7 Reset
  [void](BmWaitState 7 0 10)
  $mark = BmD 'G.LogN'
  BmSetF 'G.CleanHrs' 0.002
  $exp = SimWait { -not (BmB 'G.Clean') } 120 0
  BmCheck ("clean expired $exp s after CleanHrs 0.002 h, logged 15: " + @(BmLogSince $mark | ? { $_.Code -eq 15 }).Count) ($exp -ge 0)
  BmXProcTry 'expired'
  BmSetF 'G.CleanHrs' 24
  BmCheck ('CleanHrs restored: ' + (BmF 'G.CleanHrs')) ((BmF 'G.CleanHrs') -eq 24)
  BmSave
}
function BmT21 { BmT21a; BmT21b }

# ---------------------------------------------------------------- 22: CIP refused with content; route arbitration
function BmT22 {
  BmHome
  BmBegin 22 'cip-route' 'CIP START refused with 20 kg in the vessel; TRANSFER refused while CIP runs and after it was broken off (cleaning liquid)'
  BmSetF 'Plant.Vessel' 20
  [void](SimWait { (BmF 'G.Weight') -gt 15 } 30 1)
  BmSetF 'G.Ph[7].P[1]' 0
  $rc = BmI 'G.Ph[7].RefCnt'
  BmCmd 7 Start
  SimSleep 2
  BmCheck ('CIP START at 20 kg refused: state ' + (BmState 7) + ', Refused ' + (BmI 'G.Ph[7].Refused') + ' (107 = START, vessel not empty)') ((BmState 7) -eq 0 -and (BmI 'G.Ph[7].Refused') -eq 107 -and (BmI 'G.Ph[7].RefCnt') -gt $rc)
  BmSetF 'Plant.Vessel' 0
  BmSetF 'Plant.P1' 0
  [void](SimWait { (BmF 'G.Weight') -lt 5 } 30 1)
  BmCmd 7 Start
  [void](BmWaitState 7 1 10)
  $pre = SimWait { (BmI 'Seq_Cip_DB.S_NO') -eq 3 } 60 0
  BmCheck ("CIP in pre-rinse after $pre s, Route " + (BmI 'G.Route') + ' (7)') ($pre -ge 0 -and (BmI 'G.Route') -eq 7)
  # cleaning liquid may be in the vessel from the pre-rinse on: TRANSFER is refused then, it does not wait for the route
  BmSetF 'G.Ph[6].P[1]' 1
  BmCmd 6 Start
  SimSleep 20
  BmCheck ('TRANSFER refused in the CIP: state ' + (BmState 6) + ' (0), Refused ' + (BmI 'G.Ph[6].Refused') + ' (115 = START, cleaning liquid), Route ' + (BmI 'G.Route') + ' (7), pump ' + (BmB 'P_TR.Out') + ', route valve ' + (BmB 'XV_P1.Out')) ((BmState 6) -eq 0 -and (BmI 'G.Ph[6].Refused') -eq 115 -and (BmI 'G.Route') -eq 7 -and -not (BmB 'P_TR.Out') -and -not (BmB 'XV_P1.Out'))
  BmCmd 7 Abort
  $a = SimWait { (BmState 7) -eq 9 -and (BmI 'G.Route') -eq 0 } 120 0
  BmSetI 'G.Ph[6].Refused' 0; BmCmd 6 Start; SimSleep 20
  BmCheck ("CIP aborted, route free after $a s: TRANSFER still refused, state " + (BmState 6) + ' (0), Refused ' + (BmI 'G.Ph[6].Refused') + ' (115), P1 ' + (BmF 'Plant.P1') + ' kg (0)') ($a -ge 0 -and (BmState 6) -eq 0 -and (BmI 'G.Ph[6].Refused') -eq 115 -and (BmF 'Plant.P1') -eq 0)
  BmSave
}
