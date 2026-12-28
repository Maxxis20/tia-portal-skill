# Pumping stations on TIA Portal: design contract

The interface the HMI script and the tests rely on. Source of truth: `src/*.scl`, `src/*.graph`, `stations.json`,
`make_src.py` (generates `src/80_unit.scl`). Names below are PLC data block members (simulator: `S1.Level`; HMI:
`"S1".Level`).

## Time base

- `G.Warp` (Real, 1..120): model seconds per CPU second. Every timer of the program and the plant model runs on
  `G.Dts` = CPU seconds of the tick x Warp. The tick is every 100 ms of CPU time. On the simulator `tia.sh
  sim-speed 20` multiplies on top (CPU time itself runs 20x): Warp 10 x speed 20 = 200x wall time.
- `G.Clock` (LReal, model s since day 0 00:00, starts 08:00), `G.ClockR` (Real), `G.TodS` (s since midnight),
  `G.Hour`, `G.Minute`, `G.Day`, `G.NewDay`. Set the clock: `G.SetClock` (LReal) then `G.SetClockCmd` TRUE.
- GRAPH step times `.T` are CPU time, NOT model time: use the program's `...Sec` members (DInt, model s).

## Per station n (1..3)

| Block | Type | What |
|---|---|---|
| `S<n>W` | FB_Well | plant model + test inputs |
| `S<n>` | FB_Station | station control (members `LT` LibAnalog, `LIC` LibPid) |
| `S<n>_Sup` | Seq_Supply (GRAPH) | supply change-over: 1 Normal 2 NoSupply 3 Stabilise 4 Release 5 Generator 6 Transfer |
| `S<n>_Pd` | Seq_PDown (GRAPH) | pump-down: 1 Idle 2 Start 3 Down 4 Stop |
| `S<n>_Spd` | Seq_Speed (GRAPH) | VSD speed phase: 1 None 2 Full 3 Ctrl 4 Flush 5 Forced 6 HeldMin |
| `S<n>_Flt` | Seq_Float (GRAPH) | float backup: 1 Off 2 One 3 Two; outputs `Run1`, `Run2` |
| `S<n>_FltT` | FB_FloatBk | its step time `StepSec`, `Wait2` |
| `S<n>_Tlm` | FB_Tlm | telemetry to `Net` |
| `S<n>P<p>` | FB_Pump | pump p (1, 2 VSD; 3 fixed) (member `Drv` LibMotorVsd) |
| `S<n>P<p>_Rag` | Seq_Rag (GRAPH) | anti-ragging: 1 Normal 2 Stopping 3 Rest 4 Reverse 5 RevStop 6 Flush 7 Blocked |

Every GRAPH DB: `S_NO` (Int, active step number), `<Step>.X`.

### Station `S<n>` outputs (read)

`Level` `LevelOk` `NMin` `QMin` `Speed` `NWant` `NAllowed` `NRun` `Lead` `ReqMask` `State` (0 idle 1 pumping 2 storm
3 float backup 4 pump-down 5 no supply 6 hold 7 no pump available) `Inflow` `InflowOk` `Slope` `Storm` `Hold`
`Backup` `LtFault` `LtCode` (0 ok 1 signal 2 frozen 3 contradiction) `FlushAccH` `FlushDue` `Flushes` `PdReq`
`PdPump` `PdEnd` (1 snore 2 low current 3 time 4 abort 5 start failed) `PdLevel` `PdCount` `SupSec` `PdSec` `SpdSec`
(DInt, model s in the step) `OvfActive` `OvfVolNow` `OvfStart` `OvfCount` `OvfToday` `Ovf[1..8]` (OvfRec: `StartS`
`EndS` LReal, `DurS` `Vol` Real, `NoLevel`) `VolToday` `VolYday` `KwhToday` `KwhYday` `KwhM3Today` `KwhM3Yday`
`InToday` `InYday` `RunHToday` `StartsToday` `StartsYday` `VolTot` `KwhTot` `KwhM3Tot` `Alm[1..18]` `AlmCnt`
`MaxPrio` `HiAlm`; transition Bools `t...` (what each step waits for). `LIC.Out`, `LIC.Sp`, `LT.Pv`, `LT.Bad`.
Flow meter check: `Flow` (l/s in use), `FlowExp` (worked out from pressure and pump curves), `MeterBad`. `bkEnd`: float
backup ended by the level because the low float did not make.

### Station inputs (operator, write)

Set values `LvlStop` `LvlVsd` `LvlDuty` `LvlAssist` `LvlAssist2` `LvlHigh` `LvlHold` `LvlSnore` ..., `AltHours`
(Bool, alternation by run hours), pulses `OpPdNow`, `OpReset`. Test: `TotReset` (zeroes `VolTot`, `KwhTot`).

### Pump `S<n>P<p>`

Outputs: `PState` (0 stopped 1 running 2 fault 3 blocked 4 thermal wait 5 thermal lockout 6 dry-run wait 7 dry-run
fault 8 anti-ragging 9 resting 10 start limit 11 off 12 manual 13 no supply), `Out` `SpdRef` `Rev` `St` (PumpSt:
`Auto Avail StartOk AtLimit Running InUse RagBusy Full FullSec RunSec IsVsd Spd Cur CurRel Kw RunHrs CapBase
FlowShare MaxPrio`), `Alm[1..12]` `AlmCnt` `RunHrs` `RunHrsToday` `Starts` `StartsHour` `StartsToday` `VolTotal`
`VolToday` `KwhTotal` `KwhToday` `RagCycles` `RagTotal` `ThTripsWin` `DryCnt` `DryWaitS` `ThWaitS` `CapLast`
`CapMean` `CapBase` `CapPct` `CapN` `CapHist[1..10]` `ThLock` `DryFault` `Blocked` `Resting` `RestS` `SeqSec`
`SeqStep`.
Operator: `OpReset` (pulse); mode `Drv.OpMode` (0 Off 1 Man 2 Auto), in Man `Drv.OpStart`, `Drv.OpStop` (pulses),
`Drv.OpSpd` (%). Read `Drv.Mode`, `Drv.Fault`, `Drv.FaultCode`. Set values: `MaxStarts` (test S3 writes 1), etc.

### Plant model `S<n>W` (test inputs)

`InQ` (l/s, >= 0 replaces the diurnal inflow; -1 = diurnal), `InFactor`, `StormGo` (rising edge), `Rag[1..3]`
(0..1), `RagSticky[1..3]`, `Therm[1..3]`, `Seal[1..3]`, `DrvFail[1..3]`, `LtMode` (0 ok 1 frozen at `LtFreezeAt`
2 3.0 mA 3 22 mA), `HfForce`, `MainsOff`, `GenOff`, `ForceLvl` (m, >= 0 holds the level; -1 off), `SetLvl` (m, set
once), `NoiseOn`, `ResetTotals`; faults for `faults.py`: `NanAt` `FlowZero` `RunStick[1..3]` `PumpVLoss` `DipHid` (voltage gone, its signal does not show it) `Weld[1..3]` (welded contactor) `LfBroken` `LowFloatAt`. Read: `Level` (truth), `mA`, `LowFloat`, `HighFloat`, `OvfSensor`, `Meter`,
`Press`, `Mains`, `GenReady`, `Powered`, `RunFb[]`, `SpdFb[]`, `Amps[]`, `Kw[]`, `Qp[]`, `Qtot`, `Qin`, `Qstorm`,
`Qovf`, `Head`, `VolIn`, `VolPumped`, `VolOvf` (LReal m3 truth), `StormS`.

### Telemetry / overview `Net`

`Net.Rx[n]` (TlmRec: `Level State Pumps RunMask Flow Press HiAlm Hold AlmCnt MaxPrio VolToday KwhToday Seq SentS`),
`Net.Age[n]` (s), `Net.Stale[n]` (>= 180 s), `Net.Cut[n]` (test: link cut), `Net.Msgs[n]`.

## Alarms

`stations.json` `alarms`: station bits (`S<n>.Alm[b]`) and pump bits (`S<n>P<p>.Alm[b]`), each with priority
(1 call-out, 2, 3), delay (applied in the PLC), text and operator action.
