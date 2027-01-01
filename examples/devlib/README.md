# Device library 1.3 for TIA Portal: MOTOR, VALVE, ANALOG, PID

**Status (2026-12-30): version 1.3 has run on the simulated CPU** (PLCSIM Advanced, CPU 1511-1 PN, time scale 20): **237 of 237 checks passed in one run on one load**, the check of the inputs among them (`results/2026-12-30_2-cpu.log`, sources 6aef9431 by `scripts/srcid.py`).
The run stopped once before the last five tests, because the generated list `bad_tags.txt` was from the blocks before; made new, they ran on the same load (the log says where). **This run loaded the program only, with no page.**

The runs of version 1.2 (2026-12-27):

1. `results/2026-12-27-full.log`: all 66 tests in one run, **202 of 202 checks passed**. Its `LibPid` still had one fault, found by reading while the run
   was on: two of the three copies of the integral written with no number in one write made the block drop the good third.
2. `results/2026-12-27-repaired.log`: `LibPid` repaired, the other blocks unchanged. All tests that use `LibPid` and the demo plant again, 39 tests,
   **112 of 112 checks passed**. Test P12 shows the fault: on the block before the repair 27 of 27 cases are wrong, up to 100 % of output
   (`results/2026-12-27-p12-before.log`), after it none (worst 0.036 %).

3. `results/2026-12-27-trkon.log`: the demo plant with a changed `TrkOn` of LIC01 (see "Demo plant T01"), library unchanged. D1 to D5 and P02 again, D6 new,
   **16 of 16 checks passed**.

The Result column is written from `results/<test>.json` by `fill_results.py`: from the last run of each test. The HMI pages (stage 4)
were looked at in full with version 1.0 (2026-12-10; its runs: `results/2026-12-10-*.log`; made before the test transport checked which call an answer belongs to; all 56 tests in them ran again with that check in `results/2026-12-27-full.log` and `results/2026-12-30_2-cpu.log`). With the present version 1.3 they were built new (0 errors) and opened on 2026-12-31, simulated CPU, both overview screens: plant run, simulation of LT01 on and off, the wired lines of LT01 and the tracking of LIC01 (on with XV01 shut, off with it open); nothing else was clicked again. Offline, `lib_numbers.py` and `lib_lessons.py` pass as well.

## What it is

It is a small reusable library of four function block types, `LibMotor`, `LibValve`, `LibAnalog` and `LibPid`, in SCL for an
S7-1500 simulated by PLCSIM Advanced. Later examples (pump station, batch plant, compressed air) copy
`src/08_LibFix.scl` and `src/10_..19_*.scl` into their own `src/` and use these types instead of their own motor or PID blocks.

**Every input of a library block that the demo plant T01 does not use is assigned in every call.** An input that a call leaves out keeps for good what a client writes into it. One write of `P01.LocRem` = FALSE let the
pump run on past the high-high level and after the plant stop. `Sim` and `Supp` stay open: they are buttons of the faceplate. Row A12 of
`lib_lessons.py` writes each of the 79 BOOL inputs of the demo plant once and fails on the sources before. **Whoever copies these
types: assign every input that is not used, in every call** (`SAFE` in `make_src.py` is the list). The parameters stay open to a client that may write the instance data blocks (tuning, limits, delays, supervision times): let no client write there except through the page.
Whether an OPC UA client may by default was not measured. On the CPU, 76 such inputs were
written once each while the plant ran: none kept the value (end of `results/2026-12-27-repaired.log`).

It comes with:
- one test rig per type (the field side, with fault hooks and stopwatches on the CPU clock), plus a test bench with one
  device of each type (`src/20_rigs.scl`, `src/40_bench.scl`);
- the demo plant T01 (a tank with P01, XV01, LT01, LIC01, the spare P02 and the model), generated from
  `devices.json` by `make_src.py`;
- `test.ps1`: the brief's tests M1..M5, V1, V2, A1..A4, P1..P4, D1..D4, plus Sim, cascade, tracking, restart and
  added tests (M6..M9, V3..V5, A5, P5..P9: every rule of section 1 that the brief's table leaves out), with result
  files.

| File | What |
|---|---|
| `src/08_LibFix.scl` | `LibKeep`, `LibFix`, `LibFixL`: the guards for numbers; every block needs this file |
| `src/10_LibMotor.scl` | MOTOR, direct-on-line |
| `src/12_LibValve.scl` | VALVE, on / off, spring return, two limit switches |
| `src/14_LibAnalog.scl` | ANALOG measurement |
| `src/16_LibPid.scl` | PID, positional |
| `src/17_LibTotal.scl`, `src/18_LibMotorVsd.scl`, `src/19_LibValvePos.scl` | stage 5: totaliser, VSD motor, position valve (see Stage 5) |
| `src/20_rigs.scl` | `RigMotor`, `RigValve`, `RigAnalog`, `RigPid`: field side and stopwatches |
| `src/30_PlantTank.scl` | the tank model of T01 |
| `src/40_bench.scl` | `FB_Bench` / `"Bench"`: `TstMotor`, `TstValve`, `TstAnalog`, `TstPid` with `TstPidM` (cascade master) |
| `src/50_demo_db.scl`, `src/52_demo.scl` | GENERATED from `devices.json`: instance DBs, `FB_Demo` / `"Demo"` |
| `src/21_rig_law.scl` | `LawRig`: `LibPid` beside the plain law, 32 cases made and counted inside the program (test P10) |
| `src/90_main.scl` | Main: `"Bench"()`, `"Demo"()` |
| `devices.json`, `make_src.py` | the demo plant as data, and its generator |
| `PROMPT.md` | the task as prompts a user would give an agent ("the brief" in this README) |
| `test.ps1` | tests (functions `Dl...`), which write `results\<test>.json` |
| `lib_numbers.py`, `lib_lessons.py` | offline tests of each block alone: numbers that are none; writes in the middle of a call, slow sums at 1 ms, 1E11 in memory, start history, `ParLim` |
| `SKILL_NOTES.md` | what the skill lacked, with the text merged into it |
| `make_hmi.py`, `hmi_*.ps1`, `HMI.md`, `shots/` | the operator screens (stage 4), generated from `devices.json`; what was seen on the page (the pictures are of 2026-12-10, before the repairs of the blocks in December) |

Build: `python3 make_src.py`, then `tia.sh build <folder> devlib`, `sim-on`, `load`, `sim-speed 20`, then the tests
(see the head of `test.ps1`).

## Common to all types

- Every device is **one instance data block** (`"P01"`, `"LT01"` ...). Its operator commands and set values are inputs
  with defaults, so the HMI and the tests can write them. Pins that are wired in the call (`devices.json` `bind`)
  cannot be written from outside.
- `Op...` commands (`OpStart`, `OpReset`, `OpAck` ...) are **pulses**: the HMI or a test writes TRUE, and the block
  clears the command after it has acted on it.
- Interlock, permissive and `...Ok` inputs: 1 = healthy. Unused inputs default to 1.
- **Cycle**: the program calls `"Bench"` and `"Demo"` every 100 ms of the CPU clock (`RUNTIME` gate in a program cycle
  OB). Each type measures its own sample time with `RUNTIME`, so any caller between 10 ms and 0.9 s works.
- **Known fault: called more than 1.0 s apart, the blocks of this library stand still in time, without a message.** Every block takes a longer interval as 0 s, so a task of 1 s or slower must not call them. Offline (`scripts/sclsim.py`), at 2 s and at 5 s:
  `LibPid` is a P controller only (no I, no D: 10 % of output beside the textbook law after a drift of 5 % of the span), its set value does not move while `SpRate` is above 0 and `AlmDev` never comes; `LibAnalog` gives no HH alarm, keeps `Pv` at its old value (with `FiltT` above 0) and does not report a broken wire;
  `LibMotor` never reports a missing feedback, and its running hours (`RunHrs`, `RunHrsSvc`, so also `MaintDue` by hours) stand still, by reading; `LibTotal` counts nothing. A task of 1 s is hit as well, because its interval swings round 1.0 s: with +-0.02 s half of the time is lost (300 of 600 units counted, `AlmDev` after about 130 instead of 60 s). `LibValve`, `LibValvePos` and
  `LibMotorVsd` have the same line, by reading. Call the blocks every 0.1 s to 0.5 s.
- `Status` (Word): 0 on / open, 1 fault / bad, 2 interlocked / forced, 3 manual, 4 local, 5 simulated,
  6 unacknowledged, 7 maintenance, 8 inhibit / travelling / tracking, 9 cascade, 10 parameter limited. Which bits each
  type uses is listed under each table.
- **`ParLim`** (every type, same name and Status bit 10 on every platform): a parameter outside what the block can do
  is limited AND shown, never silently. What each type limits is in its table.
- `Mode` and `OpMode` codes are 0 Off, 1 Man, 2 Auto, 3 Local (MOTOR) or 3 Cas (PID). The PID's tracking and forced
  output are Status bits 8 and 2, not modes.

## Pins as built

The names follow the brief exactly. The **extra pins** (allowed: "later versions add pins") are marked +.

### LibMotor

| Pin | Kind | Default | Meaning |
|---|---|---|---|
| `AutoCmd`, `RunFb`, `OvlOk` | in | 0, 0, 0 | run request; run feedback; overload relay OK (NC, so unwired = fault 4) |
| `LocRem`, `LocStart`, `LocStop`, `ResetIn` | in | 1, 0, 1, 0 | 1 remote; local buttons (`LocStop` NC); reset (rising edge) |
| `SafIlk1..4`, `PrcIlk1..4`, `Perm1..4` | in | 1 | safety / process interlocks, start permissives |
| `OpMode`, `OpStart`, `OpStop`, `OpSvcDone`, `OpReset` | op | 0 Off, pulses | |
| + `OpAck` | op | pulse | acknowledge (Status bit 6); a reset acknowledges too |
| `Sim` | in | 0 | Out held 0, RunFb = command after 1 s, OvlOk taken as 1, counters frozen |
| `FbTime`, `FbLoss`, `MaxStarts`, `StartWin`, `MaintHrs`, `MaintStarts` | par | 5 s, 1 s, 6, 3600 s, 4000 h, 10000 | `MaxStarts` 0 = no limit, 1..32 starts per window (history of 32); above 32: 32, below 0: 0, both with `ParLim` |
| `Out`, `Running`, `Fault`, `FaultCode`, `Tripped`, `FirstOut`, `StartInh`, `Mode` | out | | as in the brief |
| `RunHrs`, `Starts`, `MaintDue` | out | | totals (retentive, never reset) |
| + `RunHrsSvc`, `StartsSvc`, `StartWait` | out | | since-service counters (retentive); seconds until a start is allowed |
| + `Status`, `ParLim`, `AckIn`, `AckCtl` | out | | bits 0 1 2 3 4 5 6 7 8 10 |

### LibValve

| Pin | Kind | Default | Meaning |
|---|---|---|---|
| `AutoCmd`, `ZSO`, `ZSC` | in | 0, 0, 0 | open request; limit switches |
| `Ilk1..4` | in | 1 | interlocks to the fail position |
| `OpMode`, `OpOpen`, `OpClose`, `OpReset` | op | 2 Auto (1 Man), pulses | |
| `ResetIn` | in | 0 | reset from a field button or the program, rising edge (contract decision) |
| + `OpAck`, `Sim` | op, in | pulse, 0 | Sim: Out held 0, limits follow the command after 5 s |
| `FailPos`, `TravTime` | par | 0 (fail closed), 15 s | `TravTime` below 1 s: 1 s and `ParLim` |
| `Out`, `Opened`, `Closed`, `Fault`, `FaultCode`, `FirstOut` | out | | codes 1 not opened, 2 not closed, 3 both limits, 4 left end position |
| + `Mode`, `Status`, `ParLim`, `AckIn`, `AckCtl` | out | | Status bits 0 1 2 3 5 6 8 (travelling: neither limit made) 10 |

### LibAnalog

| Pin | Kind | Default | Meaning |
|---|---|---|---|
| `Raw`, `Supp`, `SimVal`, `Sim` | in | -, 0, 0, 0 | mA; alarm suppression; value while Sim |
| `RawLo`, `RawHi`, `EuLo`, `EuHi`, `Unit` | par | 4, 20, 0, 100, '%' | `Unit` is `String[8]` (the simulator API cannot read it) |
| `BadLo`, `BadHi`, `BadDly` | par | 3.6, 21, 0.5 s | NAMUR NE 43; the debounce works in both directions |
| `FiltT` | par | 2 s | exact first-order discretisation, `1 - exp(-Ts/FiltT)` |
| `LimHH`, `LimH`, `LimL`, `LimLL`, `Hyst`, `DlyHL`, `DlyHHLL` | par | 90, 80, 20, 10, 1, 5 s, 2 s | |
| `SubstMode`, `SubstVal` | par | 0 hold, 0 | |
| `Pv`, `Bad`, `HH`, `H`, `L`, `LL`, `AlmHH`, `AlmH`, `AlmL`, `AlmLL`, `AlmBad` | out | | |
| `OpReset` | op | pulse | the Common pin: there is no latch here, it clears the unacknowledged bit (as `OpAck`) |
| + `OpAck`, `Status`, `ParLim`, `AckIn`, `AckCtl` | op, out | | Status bits 1 (`Bad`), 5, 6, 8 (`Supp`), 10; `ParLim`: limits not in the order LL <= L <= H <= HH (shown; the limits work as set), or `RawHi` = `RawLo` (`Pv` = `EuLo`) |

### LibPid

| Pin | Kind | Default | Meaning |
|---|---|---|---|
| `Pv`, `PvBad`, `SpExt`, `TrkOn`, `TrkVal` | in | 0 | |
| `OpMode`, `OpSp`, `OpOut` | op | 1 Man, 50, 0 | 1 Man, 2 Auto, 3 Cas |
| `Kp`, `Ti`, `Td`, `Dir` | par | 2.0, 120 s, 0, 1 | |
| `PvLo`, `PvHi`, `SpLo`, `SpHi`, `SpRate`, `OutLo`, `OutHi` | par | 0, 100, 10, 90, 10 /min, 0, 100 | |
| `BadAct`, `SafeOut`, `DevLim`, `DevDly` | par | 1, 0 %, 10, 60 s | |
| `Out`, `Sp`, `Mode`, `Forced`, `AtLim` | out | | `Mode` 1 Man, 2 Auto, 3 Cas (the operator's); tracking and forced: Status bits 8 and 2 |
| `OpReset` | op | pulse | the Common pin: no latch here, it clears the unacknowledged bit (as `OpAck`) |
| + `Err`, `Integ`, `AlmDev`, `OpAck`, `Status`, `ParLim`, `AckIn`, `AckCtl` | out, op | | e and I in %; deviation alarm; Status bits 1 2 3 6 8 9 10 (no 5: the PID has no `Sim`); `ParLim`: `OutLo` > `OutHi` (`OutHi` taken for both), `SpLo` > `SpHi` (`SpHi` wins), `PvHi` = `PvLo` (span taken as 1) |

## Behaviour (the logic as built)

**Motor.** Each 100 ms the block does the following, in this order:
1. Pick the mode (`LocRem` 0 gives Local). Entering Man or Local keeps the run state.
2. Handle a reset: it clears a fault only when `OvlOk` is 1 and `RunFb` is 0, `Tripped` only when all `SafIlk` are 1,
   and `FirstOut` only when all interlocks are 1.
3. Supervise the feedback against the command of the last cycle: code 1 `FbTime` without feedback after a start,
   code 2 `FbTime` with feedback after a stop, code 3 feedback lost for `FbLoss` after it had come, code 4 overload at
   once. The first code is kept.
4. Latch the safety trip.
5. Check the start limit. A ring of the last 32 start times; `StartInh` while the `MaxStarts`-th newest start is
   younger than `StartWin` (`MaxStarts` 0: never).
6. Find the cause by priority: safety 1..4, then process 5..8 (Man / Auto only).
7. Command, in priority order: Tripped or Fault, then Local, Man, Auto, Off. A start (Local, Man or Auto) is refused
   while `StartInh` is set; a start in Man or Auto is also refused while a permissive is 0.
8. Set `FirstOut` when the motor stops while a cause is present. The next start clears it.
9. Update the counters on `RunFb` (seconds, rising edges); they are frozen while Sim.

**Valve.** The block works on a logical open command, and `Out` = open XOR `FailPos`. An interlock or a fault gives
the fail position. In Man the manual command falls to the fail position, so the valve waits for `OpOpen`. In Auto it
follows `AutoCmd` again. The travel time runs from a command change until the commanded end position is reached; once
reached, losing it for 2 s gives code 4. Both limits for 1 s give code 3. A reset clears a fault only when the valve is
in its fail position and not both limits are made.

**Analog.** The value is scaled, then checked against the bad band (debounced). The filter takes only in-range values,
so a wire break never reaches `Pv`, not even during the 0.5 s debounce. The value source is Sim, then bad (hold or
substitute), then measured. Limits use an on-delay without a break, counted from the first cycle over the limit and checked before that
cycle is added (never early, at most one cycle late); they clear below or above the limit by the
hysteresis with no off-delay. While the value is bad the limits hold and their delays stop. `Supp` hides the `Alm...`
outputs only.

**PID.** This is SCL, not `PID_Compact`. The brief prescribes the formula (`Out = Kp e + I - D`), conditional
integration, the bumpless rules (`I = Out - Kp e` on entering Auto / Cas; `OpOut := Out` on entering Man; `OpSp :=
Sp` on leaving Cas), a set value ramp in EU/min, Cas with `SpExt`, and a PV-bad forced output. Test P3 also reads the
integral itself. `PID_Compact` has none of the cascade, ramp or hand-over rules, its anti-windup is its own, and its I
part cannot be set. D acts on the PV, filtered with `Td/10`, with the sign of the derivative of e.

**What the three copies of the integral cost.** `LibPid` keeps `iAcc`, `iAcc2` and `iAcc3`, because a wrong integral moves a valve until the integral
time has brought it back. The two extra copies take 16 bytes per instance, none of them retained. Time, measured on the simulated CPU (500 calls in
a cycle, about 6000 cycles): 9.8 us per call on average with them, 9.4 us without, so 4 to 5 % more (lowest 8.5 and 8.1 us). The simulator runs
on a PC: take the ratio, not the microseconds, for a real CPU.

**`LibAnalog` passes on the middle one of the last three good readings, always (new in 1.3)**, also with `FiltT` 0; the filter runs behind it. One wrong reading does not come out of the block, except in the first two good readings after a CPU start, which are passed on as they are.
**Known fault: the CPU starts while the sensor is already bad, the block is called at intervals of `BadDly` or longer (0.5 s as delivered), and the SECOND good reading is wrong. `Bad` goes in exactly that call, and `LibPid` begins from the wrong value.**
Offline, that reading 40 % of span wrong, 54 cases with each sign (three simple processes, `Kp` 2, `FiltT` 0, 2 and 10 s, span 0 to 100 EU), calls of 0.5 and 1 s. Each case is compared with the same case with a right reading; "peak" is the largest distance of the measured value
from the SET VALUE in the 1200 s from the first good reading. The peak was more than 0.5 EU larger in 30 cases (reading too high) and 36 cases (too low), at worst 48.5 EU against 26.8 EU with the right reading, and 27.6 against 10.7 EU. The output moved in the first 10 s, counted from
where it stood at the end of the fault, by up to 80 % of its range more than with the right reading. At calls of 0.1 s nothing: `Bad` goes in the sixth good call there. After a fault while the program runs the values from before the fault cover it only as long as the process has not moved meanwhile (then the peak was at most 0.2 EU larger than with the right reading). **With `BadDly` 0 it happens at every call interval, at 0.1 s too: `Bad` goes in the second good call, and a wrong reading in that call stands in `Pv` with `Bad` FALSE for one call (80 instead of 50 %, `FiltT` 0 and 2 s; `results/2027-01-01-offline-start-into-fault.log`).** Until it is repaired call `LibAnalog` more often than `BadDly`, or set `BadDly` above the call interval: `Bad` then goes in the third good call (offline).
**Known fault: the process moves during a sensor fault while the program runs, and ONE of the first two good readings is wrong: `Pv` shows the value from BEFORE the fault, with `Bad` FALSE, for one call, and `LibPid` begins from it.** It needs `Bad` to go in the second good call: calls at intervals of `BadDly` or longer, or `BadDly` 0 at any interval. The middle one of three is then made of the old value and two new ones.
Offline, an output at its safe value or held for 30 s, a moving load, a reading 30 EU wrong: with one of the two signs in every such loop (the other sign: not). With `FiltT` 0 the process value was up to 13.2 EU off the same loop with right readings (calls of 1 s, integrating process, `Kp` 1; 13.0 at 0.1 s with `BadDly` 0), the output in the first 10 s up to 70 %; with `FiltT` 2 s up to 5.2 EU and 34 %. Right readings only: no stale value with `FiltT` 0.
With `FiltT` above 0 `Pv` goes on from the value held through the fault in any case and comes to the true one with `FiltT`, `Bad` FALSE meanwhile: 2 s, up to 15.9 EU off in the call in which `Bad` goes, with right readings. Until it is repaired set `BadDly` above the call interval: `Bad` then goes in the third good call or later, no stale value (1.5 s at calls of 1 s; 0.5 s at 0.1 s). Rows: `results/2027-01-01-offline-fault-while-moving.log`.
After a fault and after a pause in the calls the three are kept and the filter goes on from the value it held, as in 1.2.

**The start of `LibPid` takes the middle one of three values of `Pv` (new in 1.3).** In the call in which it takes over (first call, tracking ends, Man to
Auto or Cas) the integral is set so that `Out` does not jump. Up to 1.2 that rested on ONE sample: 10 K wrong in exactly that call, the output
was more than 5 % off for 40 to 42 minutes and the temperature up to 3.9 K off (offline, simple heating model, 20 %/K, `Ti` 400 s). Now the integral is set from the middle one of the last three
good values. In Man and while tracking they are there already; after a CPU start, a pause outside Auto or a change of the source the block holds or tracks until it has them, two calls at most.

**After a fault `LibPid` does not wait: it begins at once from `Pv` as it is. A `LibPid` with no `LibAnalog` in front has no protection against one wrong first reading after a fault, as in 1.2: a reading 40 % of
span wrong in that call moved the output by 70 % (offline).** Behind `LibAnalog` the first good reading does not reach it at calls of 0.1 s (`BadDly` 0.5 s, as in 1.2); at calls of 1 s, with a process that did not move during the fault, it moves the output by up to
8 % with `FiltT` 2 s and 22 % with `FiltT` 0 (1.2: 32 and 69 %). **One case is worse than 1.2: a `LibPid` alone, whose last value before the fault AND first one after it are wrong by the same amount, begins 20 % off (10 % of span, `Kp` 2); in 1.2 the two errors cancelled.** Waiting there as well was tried and cost more: at calls of 1 s the deviation after a fault added up to 16 to 17 % more than in 1.2.

**What 1.3 costs a loop, against 1.2** (offline, 540 cases on a bench that is not shipped, `Kp` 2, two simple processes; no case with a right reading is worse except these):
- **Every value is one call late, and `Bad` goes FALSE one call later.**
- **A true step of the measurement in the very call of Man to Auto, or in which tracking ends, arrives one call late, as a bump**: 10 % of span gives 20 % of output at `Kp` 2.
- **Calls of 1 s, after a CPU start: up to 1.4 EU more peak and 4 % more deviation added up, because the block waits for three values.** At calls of 0.1 s nothing measurable. What the wait buys, from the same cases:
  the very first reading after the start 40 % of span wrong moved the output of 1.2 by 68 to 80 % (reading too high) and by 8 to 22 % (too low, and the deviation added up to 4250 to 4656 instead of about 2000 to 2300, peak 25 to 50 EU
  instead of 15 to 28); in 1.3 by 0 % (too high) and at most 2 % (too low).
- **Calls of 0.9 or 1 s, a reading 40 % of span too LOW in the SECOND call after a CPU start: up to 2.9 EU more peak than 1.2** (27.6 instead of 24.8 EU, an integrating process, 6 cases, offline). The false move of the output in 1.2, 30 to 84 %, happened to push the right way there; the same reading too high: up to 0.5 EU more.
- **One wrong first reading on the other side than the value has moved meanwhile** (after a fault, or a pause in Auto): the controller begins from the value of before, one call long. The output is then off by `Kp` x what the value moved, 10 % for a
  move of 5 at `Kp` 2 with `FiltT` 0; 1.2 is off by `Kp` x the error of the reading: 30 % (P14).

One reading 40 % of span wrong, near the moment the controller begins, 396 cases with each sign (offline, the same bench, not shipped): deviation from the set value, added up over all cases, against the same block without the wrong reading:

| | 1.2 | 1.3 |
|---|---|---|
| reading too high | -13872 | -1085 |
| reading too low | +91451 | +19356 |

In 49 cases the wrong reading HELPED version 1.2 by 10 % or more, because it pushed the loop the way it had to go. That was chance: in each of the 49 the same reading with the other sign cost it at least half as much.

**An output held through a sensor fault (`BadAct` 0) is the middle one of the last three outputs**, and `LibAnalog` holds its filter, which has seen only middle values. A sensor
that fails often gives a wild value just before it is reported bad; up to 1.2 the output of that one call was held for the whole outage (from 45 to 0 %, the temperature
up to 2.9 K off after 600 s). `BadAct` 1 with a `SafeOut` avoids the hold.

**A `LibPid` that was not called and is not in Auto or Cas forgets its old values.** After a gap longer than 1 s, or longer than three times the longest recent call interval plus 0.2 s, the three values are collected anew before it begins. In Auto or Cas it goes on at once with `Pv` as it is; `LibAnalog` in front keeps one wrong reading out of that (offline: at most 2.1 % of output, 1.2: 53 %).
Call the block in every cycle all the same: at a 0.1 s cycle a gap of 0.3 s is not seen as one.

**A change of the source empties the three as well.** When `Sim` is switched off in the call that lets the controller go, two of the last three values are still the simulated ones: 20 % off without this (P13, last case). `LibPid` cannot see
where `Pv` comes from: connect its input `PvAlt` to whatever selects the source (`"LT01".Sim` in the demo plant; the selector of a second sensor), or give it FALSE when there is only one.

**What this does not cover** (offline):
- **A caller that lets the controller go at a moment of its own choice** (its own `TrkOn`, from the same measurement) must wait for three good calls itself. The batch mixer's TEMP phase does so
  (`FB_Temp`, `TvGood`); with the new library and its old caller the vessel was up to 18 K off.
- **Two wrong values among the three** win. A wrong value that stands longer is a real one for the block.
- **With a derivative part** a wrong value about 2 s before the fault leaves its trace in the held output, as before (`Td` 5 s: more than 5 % off for 262 s, 216 s in the plain block).
- Let no trip depend on the controller.

**Demo plant T01.** P01 `AutoCmd` = `Demo.PlantRun`, `SafIlk1` = `LSHH01` healthy, `PrcIlk1` = not `LT01.HH`,
`PrcIlk2` = not `LT01.Bad`, `Perm1` = `T01.SupplyOk`. XV01 `Ilk1` = not `LT01.LL`. LIC01 on `LT01`, `TrkOn` = not
`XV01.Out` (the command, not the open switch: with `XV01.Opened`, until 2026-12-27, one wrong sample of the switch cleared the
integral: 70.7 % off, 518 s, level 18.9 %, offline; on the CPU, repaired, test `DlD6`, the switch wrong for one call and for 1.5 s: at most 0.9 % off; longer was not tested), `TrkVal` 0.
`LSHH01` is a safety interlock: ONE wrong sample of it trips P01, which then stands until a reset. That is meant so; a switch that bounces needs a delay in its input. A desk simulation of the same equations (Python) gave D1: highest level 57.6 %, within
50 +-2 % after about 470 s, FCV01 70.7 %.

## Numbers that are none (since version 1.1)

A page, an OPC UA client or a program can write NaN, infinity or a number like 3E38 into every Real of a block, also into
its memory: all members are writable from outside unless somebody forbids it. Every comparison with NaN is false on this CPU: a
limit then never trips, a timer never ends, a filter stays NaN for good. Each block now asks for the good case (`ABS(x) <= 1E12`):

| What is spoiled | What the block does |
|---|---|
| a set value (every Real pin that is a parameter) | goes back to its last good number in the same call; `ParLim` and Status bit 10 for 60 s. A number spoiled at the moment of a CPU start: the retained good one, else the default |
| `LibAnalog.Raw` | counts as out of range: `Bad` after `BadDly`, `Pv` held or `SubstVal` |
| `LibAnalog.Raw` out of range or none in the first call after a CPU start | `Bad` at once, without `BadDly`: there is no value to hold |
| `LibPid.Pv`, `TrkVal`, `SpExt` | bad PV (`BadAct`); the output holds; the set value holds. The last two with `ParLim` |
| `LibMotorVsd.AutoSpd`, `SpdFb` | the speed in use holds; `Spd` shows 0. Both with `ParLim` |
| `LibValvePos.AutoPos`, `PosFb` | the position holds; the feedback counts as a deviation (fault after `DevTime`), a reset is refused until it is back. Both with `ParLim` |
| `LibTotal.Flow` | counts as `FlowBad`: nothing is added, Status bits 1 and 2 |

What a spoiled memory costs: a timer starts again from 0 (an alarm comes later by its delay at most); the filter of
`LibAnalog` goes on from the last `Pv`; the integral of `LibPid` from the output in use (no jump); `PosRef` and `SpdRef` come
back from a copy of the last call, else from the feedback, never from 0; running hours and totals from a copy, at most one call
is lost; start times count as "now", so the start limit waits longer. A finite wrong number (a total overwritten
with 5, the count of stored starts set to 0) cannot be told from a right one.

**To switch a limit off, use at most 1E12, for example 1E9.** 1E30 was possible in version 1.0; now it counts as none and the
limit goes back to its last good number or its default, which can trip a plant after an upgrade.

## What 1.3 changed

| What | Before | Now |
|---|---|---|
| Start of `LibPid` | from one sample of `Pv` | from the middle one of the last three good values; after a CPU start, a pause or a change of the source it waits for them, after a fault not |
| Output held through a sensor fault | that of the last call | the middle one of the last three |
| Value of `LibAnalog` | each reading through the filter | the middle one of the last three good readings through the filter, one call later |
| `Bad` of `LibAnalog` going FALSE | after `BadDly` | one call later, as late as the value |
| Block not called for a while | `LibPid` started from values of before the gap | outside Auto and Cas they are forgotten |
| Source of `Pv` changed (`Sim`, a second sensor) | not seen | new input `PvAlt`: at each change the old values are forgotten |

Tests: P13 and P14 on the CPU (start rigs), rows A15 and A16 of `lib_lessons.py` offline.
- **P13** looks at the output 10 s after the start. Its wanted numbers are those of the form as it is now, so for each row it was checked offline which other version fails it: 1.2 fails 9 of the 16 rows, the form that waited after a fault 4,
  an earlier one that began the filter anew 8. Four rows fail on none of them: nothing wrong at all (row 0), a pause in Auto (row 11) and a moving value (row 13) are controls that only show a gross fault, and `Sim` switched off (row 15)
  fails by 20 % when `PvAlt` is not connected.
- **P14** looks at the output in EVERY call after a pause in Auto, a bad signal and a CPU start, called every 0.1 s and every 0.9 s, beside version 1.2 in the same CPU (`src/24_rig_lib12.scl`, for this test only) and beside 1.2 without the wrong reading. The limits
  were fixed before its first run on a CPU: not more than 0.5 % outside the band between the reference of this call and of the call before; never more than 1.2 is; at most `Kp` x the move (10.5 %) for the two prices above. Offline 1.2 fails 44 of its 88 cases, this version none.

## What 1.2 changed

| What | Before | Now |
|---|---|---|
| A client writes in the middle of a call | a value checked in place and read again was used unchecked: a NaN could hold the PID's output at a limit | each block reads a pin or memory value once into a copy, checks and uses only the copy, writes memory and outputs once at the end (note 1 in `08_LibFix.scl`) |
| A button or an entered number that lands during the call | could be cleared or overwritten unseen | cleared only when seen, a pin written only when its value had to change |
| Slow sums at a fast cycle | in Real a delay of 9000 s never ended at 1 ms, a ramp was 5 % off | filters, integrals, ramps and times are LReal |
| A finite 1E11 in the memory | the ramped set value or the integral stood at a limit for years | the ramped set value has a range, checked in every call. The integral has none: it is kept three times, the two that agree win; a copy that is no number or beyond 1E12 has no vote, and one good copy alone is kept (P11, P12) |
| The operator moves `SpLo` or `SpHi` past the set value in use | the same | decided and tested: the set value follows at once, a step; only a new set value goes by `SpRate`, also the way back |
| Start history | starts in `Sim` used up the start limit of the real motor; a `StartWin` of 1E12 s passed without a word | only a start that closes the contactor counts; `StartWin` is limited to 1E6 s with `ParLim` |
| `Sim` switched off while the command is on | fault 3 (feedback lost) at once | a start like any other: it passes start limit, permissives and interlocks, or the motor stops |
| `Kp` below 0 | the anti-windup worked the wrong way | acts as 0, with `ParLim`; the direction is `Dir` |
| A limit on the integral worked out from P (first form of 1.2, never on a CPU) | after `Man` to `Auto` with a large error the integral is rightly far outside `OutLo`..`OutHi`; one bad sample of `Pv` pulled it away for good: output 91 % where 41 % is right, back only with `Ti` | no such limit; row A10 runs the block beside the plain law, also with one bad sample |
| Derivative part on entering Auto (was right already) | the kick of a jump just before `Auto` does not get into the integral: D starts at 0, the integral at output minus P | rows A11 (offline) and P10 (CPU): 32 cases, at the way to `Auto` from `Man`, tracking and a held output, and a write into the integral during a kick |
| Integral on entering Auto | from the output, also from one outside `OutLo`..`OutHi` | from the output inside its limits |
| `ParLim` | not for every value that cannot work | also: `Kp`, `DevLim`, `MaintHrs`, `MaintStarts`, `SpdMin` below 0; `SafeOut` outside 0..100, `OutLo` / `OutHi` outside -100..100; `StartWin` above 1E6 s; `BadLo` not below `BadHi` |

By the manual of the S7-1500 (cycle and response times; not measured here) communication runs with priority 15 and `Main`
with priority 1, so a write from HMI or OPC UA can land between two statements. PUT / GET cannot reach these blocks: they
have optimized access.

**A held output with `Td` above 0.** `BadAct` 0 holds the last output. If the measurement jumps before it is reported bad, the kick of
the derivative part is in that output: it is held at up to 0 or 100 %, and after healing it comes back only with `Ti` (offline, `Td` 10:
100 % where 50 % is right). With `Td` above 0 use `BadAct` 1 (`SafeOut`, the default).

**What a client can still do**, by a write into the memory of a block. "Tested" is a row of `lib_lessons.py`, offline; the
other rows are by reading.

| Value | Worst case | |
|---|---|---|
| `LibPid` ramped set value `spAcc` | anywhere inside `SpLo`..`SpHi`, comes back with `SpRate` | 1E11 tested: right again within 300 s |
| `LibPid` integral `iAcc`, `iAcc2`, `iAcc3` | nothing: the two that agree win at the next call, also during a kick of the derivative part. Two of them written with no number, infinity or a number beyond 1E12: nothing, the good one is kept. **Two written with the same number up to 1E12 win**: the output goes to a limit until the integral has run back. 300 at `Kp` 2, `Ti` 120: 50 % off, more than 1 % for 14 min; 78 % and 14 min with a set value step from the limit. 1E11: at the limit for good, until Man and back to Auto. **All three written with no number**: starts again from the last output; free nothing, in a set value step 30 % off, more than 1 % for 6.5 min, in a step from the limit 78 % for 9 min | one copy: 300, 1E11, no number and 101 to 4000, on the CPU too (P11, P12): nothing. Two or three copies with 300, 1E11, no number: the sizes on the left, offline only, beside a twin on a simple level model |
| `LibPid` `pvOld` (last measured value, for the D part), `dFilt` (the D part) | **Known fault, only with `Td` above 0: ONE write of a wrong number near the span holds the output at a limit for seconds.** `pvOld` is only asked whether it is a number; the D part is thrown away above 2000 x `Kp` %, so a wrong `pvOld` gets through up to about 200 % of the span away. `Pv` 5 % off the set value, `Kp` 4: `Td` 10 s: at 0 or 100 % for up to 5.8 s, more than 1 % off for 9.4 s; `Td` 30 s: 17.1 s and 27.4 s. `Td` 0: nothing | offline, 0.1 s per call, both signs, no integration. `pvOld` with 1E11 or 100 spans away: nothing |
| `LibPid` `pv1`, `pv2` (the two values of `Pv` before) | one of them wrong: nothing while the controller runs; when it begins, the middle one of three counts. Both wrong: it begins from a wrong value | one, running: offline; the rest by reading |
| `LibPid` `outK` (last output) | another number in 0..100 %: counts in the call in which the controller begins, and while the output is held | 1E11 tested; the rest by reading |
| `LibAnalog` filter `filt` | `Pv` wrong inside the measuring range, comes back with `FiltT` | 1E11 and just outside tested |
| `LibMotorVsd`, `LibValvePos` reference | wrong inside its range, comes back with the ramp | 1E11 and just outside tested |
| a running time | the alarm comes at once, or later by its delay at most | tested with 1E11, NaN, -5, -1E9 |
| `mem`, the time of the last call (every block) | ONE call counts a wrong time of 0 to 1.0 s in place of the step, and the next is right: every block takes what `RUNTIME` gives only from 0 to 1.0 s and counts 0 s for anything else, so the step is never negative, whatever stands in `mem`, and `RUNTIME` puts the present time into `mem` in each call. In a call that counts 0 s the output of `LibPid` stands still. **Which write gives which time is not known.** Corrected on 2026-12-31: this row gave numbers ("back by 0.5 s: 0.6 s counted", "ahead: 0 s"). They came from the offline model, which keeps seconds in `mem`. A CPU keeps a 64-bit count there, in the place of the LReal (read from the simulated CPU), so the same write does something else on it | the limits 0 to 1.0 s: by reading, all blocks. What a written value does on a CPU: not run yet |
| start times, clock | the start limit waits up to one `StartWin` too long; start times set far back: more starts than allowed until the window is full again | by reading |
| running hours, starts, totals | a finite wrong number stays | by reading |
| commands and modes in memory (Bool, Int) | as if the operator had pressed the button; interlocks and trips still act | by reading |

To close these too, the members can be made unreachable for clients in TIA Portal ("Accessible from HMI / OPC UA" off); not
done and not tried here.

## Adding a device / importing the library

- **Add a device**: write one entry in `devices.json` (`tag`, `type`, `desc`, `bind`, `par`, `ilk_text`), then run
  `python3 make_src.py` and `tia.sh sources <folder>`, then load. The generator checks that every pin exists and that
  every reference names an entry. The proof is `P02`, a spare pump in Off with one entry.


## Importing the library into a later task (batch mixer, pump station)

1. **Sources**: copy `src/08_LibFix.scl` (every block calls it), `src/10_LibMotor.scl`, `12_LibValve.scl`, `14_LibAnalog.scl`, `16_LibPid.scl` (and stage 5's
   `17_`..`19_` if used; `20_rigs.scl` for a simulated field side) to the front of the task's `src/`: files are taken
   in name order, a block must come before its callers. The types carry `VERSION : 1.3`; a later version adds pins
   and never renames one.
2. **Declare a device** either as its own instance data block (`DATA_BLOCK "P01" "LibMotor" BEGIN END_DATA_BLOCK`,
   called from the program as here) or as a **multi-instance** member of a unit block (`M1 : "LibMotor";` in a plain
   `VAR` section, called `#M1(...)`). Both keep the restart values: the library holds them in `VAR RETAIN` inside the
   block, and a multi-instance's retain part is kept in the unit's data block. Proven by R2 (`src/35_unit.scl`:
   `FB_Unit` with `M1 : "LibMotor"` and `V1 : "LibValve"`, plain `VAR`; latched trip, first-out, operator mode,
   `MaxStarts` and the counters over STOP -> RUN).
3. **`Op...` pins are written by the block** (they are inputs with defaults, the HMI or a test writes them, the block
   clears a pulse after one cycle and writes the hand-over values: `OpOut` on entering Man, `OpSp` on leaving Cas,
   `OpSpd` / `OpPos` on entering Man in stage 5). **Never wire them in the call**: a wired `OpStart` is not cleared
   (it is the formal parameter that the block clears, TIA warns "When the input parameter is written ..."), and a
   wired `OpSp` loses the hand-over. A program that must command a device writes the member
   (`"P01".OpStart := TRUE;` or `#M1.OpMode := 2;`) or uses `AutoCmd` / `SpExt` / `AutoPos`, which are meant to be wired.
4. **Status bits per type** (contract, brief section 1; a bit a type does not use is 0; `Word`):

   | Bit | MOTOR (+ VSD) | VALVE | ANALOG | PID | VALVE POS | TOTAL |
   |---|---|---|---|---|---|---|
   | 0 | `RunFb` | `Opened` | - | - | open (`Pos` > 1 %) | counting |
   | 1 | `Fault` or `Tripped` | `Fault` | `Bad` | `PvBad` | `Fault` | `FlowBad` |
   | 2 | an interlock holds it | an interlock holds it | - | `Forced` | an interlock holds it | held |
   | 3 | Man | Man | - | Man | Man | - |
   | 4 | Local | - | - | - | - | - |
   | 5 | `Sim` | `Sim` | `Sim` | - | `Sim` | `Sim` |
   | 6 | unacknowledged | unacknowledged | unacknowledged | unacknowledged | unacknowledged | unacknowledged |
   | 7 | `MaintDue` | - | - | - | - | - |
   | 8 | `StartInh` | travelling (neither limit made) | `Supp` | tracking | travelling | inhibited |
   | 9 | - | - | - | Cas | - | - |
   | 10 | `ParLim` | `ParLim` | `ParLim` | `ParLim` | `ParLim` | `ParLim` |

5. **HMI**: `make_hmi.py` builds tags, alarms and the two overview screens with one shared view per type for the
   devices in `devices.json`. The view part (`View`, `view_motor` .. `view_pid`, `build_tags`, `build_alarms`) takes
   any `devices.json`; the overview drawing (`overview()`) is the T01 tank, hand-placed. A later task keeps the view,
   tag and alarm parts and writes its own drawing function: see "Calling make_hmi.py from another task" in `HMI.md`.
6. **Allowed to differ between platforms** (contract decisions): operator pins as inputs (here) or in-outs, the
   Status word's data type (`Word` here), extra outputs (here: `StartWait`, `RunHrsSvc` .. see the + rows; they never
   replace a contract pin).

## Tests

Tolerances are as in the brief plus one cycle (0.1 s). Durations are measured in the program (rigs, plant watches),
not by polling from outside. Each test writes `results/<test>.json`.

| # | Stimulus | Pass | Result |
|---|---|---|---|
| M1 | Man start, feedback blocked; RunFb lost | code 1 at 5 s +-0.5, code 3 at 1 s +-0.2; reset: off | PASS (4 of 4): no feedback: FaultCode 1 after 5.078 s from the start (5 +-0.5, + 1 cycle), Out off; reset: fault cleared, stays off (Man command dropped); running after 1.4 s; RunFb lost: FaultCode 3 after 1.014 s (1 +-0.2, + 1 cycle); reset: stays off |
| M2 | Auto; PrcIlk2 0, 0.5 s later SafIlk1 0 | off in 1 cycle, FirstOut 6; no start before reset | PASS (3 of 3): running after 1.1 s; off 0 s after PrcIlk2 (1 cycle), FirstOut 6 (6), Tripped; healed: no start before reset, still Tripped, FirstOut kept; reset in Auto: runs again after 0.9 s (reset = restart decision), FirstOut 0 |
| M3 | Auto -> Man stop -> Local start -> PrcIlk1 0 -> SafIlk1 0 | Local runs on PrcIlk1 0; SafIlk1 stops | PASS (5 of 5): Auto -> Man keeps the run state, Status bit 3 (manual): 9; Local start: running after 1.1 s, Mode 3; Local runs on with PrcIlk1 0; SafIlk1 0 stops it in Local: Tripped, FirstOut 1 (1); reset in Local: no start |
| M4 | `StartWin` 120 s, `MaxStarts` 6, 7 starts within 60 s | 7th refused, `StartInh`, wait + age of the 1st = 120 +-0.5; accepted at 120 s | PASS (3 of 3): six starts done, StartInh True, Status bit 8; 7th refused 38.5 s after the 1st start (within 60): off, wait shown 80.473 s, first start 39.5 s ago (sum 120 +-0.5); accepted 120.9 s after the 1st start (120 .. 121.5) |
| M5 | since-service 3999.95 h, run 4 min | MaintDue; OpSvcDone resets since-service only | PASS (3 of 3): since-service 3999.95 h, not due; after 4 min: since-service 4000.018 h, MaintDue, Status bit 7; service done: since-service 0 h / 0 starts; totals kept: 0.014 -> 0.083 h (+0.069 as since-service, at least 0.0667), starts 5 -> 6 |
| M6 | `MaxStarts` 20 (P01 size), `StartWin` 300 s, 21 starts; then `MaxStarts` 0, -1, 40 | 21st refused, wait + age of the oldest = 300 +-0.5; accepted at 300 s; 0 = no limit; -1 and 40 limited with `ParLim`, bit 10 | PASS (7 of 7): 20 starts in 121.4 s, StartInh True; 21st refused: off, wait 167.977 s + age of the oldest of the 20 132.1 s = 300.1 (300 +-0.5); accepted 300.3 s after the oldest start (300 .. 301.5); MaxStarts 0 with 21 starts in the window: StartInh False, a start accepted (0 s), ParLim False; MaxStarts -1: taken as 0 (StartInh False) and shown: ParLim, Status 1032 bit 10; MaxStarts 40 (above the history of 32): taken as 32, the 22 starts in the window do not hold it (StartInh False), shown: ParLim, Status bit 10; MaxStarts 0: ParLim gone |
| M7 | Man: feedback stuck on, stop; then overload relay while running; a new fault acknowledged through `AckIn` | code 2 at `FbTime` 5 s +-0.5 after the stop; code 4 in 1 cycle; reset refused while the cause stays; `AckIn` acknowledges and is cleared, `AckCtl` 0 -> 16#FFFF | PASS (7 of 7): feedback stuck after the stop: FaultCode 2 (2) 5.063 s after the stop (FbTime 5 +-0.5, + 1 cycle), Out off; reset with the feedback still there: fault stays; feedback gone, reset: cleared, off; overload relay: FaultCode 4 (4) 0.103 s after it opened (at once: 1 cycle), Out off; reset with the relay still open: fault stays; relay closed, reset: cleared, Man: stays off; new fault: Status bit 6 True, AckCtl 0 (0); AckIn bit 2 written: bit 6 cleared, AckIn 0 (0), AckCtl 65535 (65535), the fault stays |
| M8 | `Perm2` 0 in Man and Auto, then 0 while running; Local: `LocStop`; start limit 2 per 60 s on local starts | no start; runs on; off within 0.3 s and stays off; 3rd local start refused, `StartInh` | PASS (5 of 5): Man, Perm2 0: OpStart refused; Auto, AutoCmd 1, Perm2 0: no start; Perm2 1: starts (1 s); Perm2 0 while running: runs on, FirstOut 0 (0); Local start (1.8 s); LocStop pressed: Out False (off within 0.3 s), released: stays off; start limit 2 per 60 s in Local: 2nd start True, 3rd refused (Out False), StartInh, wait 43.687 s |
| M9 | Local, `LocStart` held through a trip and its reset; `ResetIn` held while the cause stays, then healthy | no start without a new edge; `ResetIn` resets on its rising edge only | PASS (6 of 6): Local start (1.2 s), SafIlk1 0: Tripped, off; LocStart still held; reset with LocStart held: trip cleared, stays off (no edge); released and pressed again: starts (0 s); stopped motor, SafIlk2 0: Tripped, FirstOut 2 (2, recorded while stopped); ResetIn pressed while SafIlk2 is still 0: stays Tripped; SafIlk2 healthy, ResetIn still held: stays Tripped (edge only); ResetIn released and pressed: trip cleared, FirstOut 0, Man: no start |
| V1 | Auto open, ZSO stuck 0 | code 1 at 15 s +-1, fail position | PASS (3 of 3): FaultCode 1 after 15.093 s (15 +-1), Out to fail position (de-energised); closed 6 s later; reset at the fail position: cleared |
| V2 | Man open, Ilk2 0, then 1 | fail position in 1 cycle, FirstOut 2, waits for OpOpen | PASS (3 of 3): opened after 7.6 s; Ilk2 0: Out to fail position 0 s later (1 cycle), FirstOut 2 (2); Ilk2 1: stays closed (Man waits for the operator); OpOpen: opened after 8 s, FirstOut 0 |
| V3 | both limits; reached limit lost | code 3 at 1 s, code 4 at 2 s (each + 1 cycle, rig stopwatch) | PASS (4 of 4): both limits: FaultCode 3 (3) 1.013 s after both made (1 s, + 1 cycle); reset with both still made: stays; cause gone (closed limit back), reset: cleared; open limit lost uncommanded: FaultCode 4 (4) 2.024 s after it was lost (2 s, + 1 cycle) |
| V4 | Auto close with `ZSC` never made | code 2 at 15 s +-1, reset refused without the closed limit | PASS (3 of 3): FaultCode 2 (2) 15.1 s after the close command (15 +-1), Out at fail position; reset without the closed limit: fault stays; closed limit back, ResetIn rising edge: cleared, acknowledged (Status bit 6 off) |
| V5 | `FailPos` 1: Auto closed, `Ilk1` 0, healed; `TravTime` 0.5 | energised while closed, opens de-energised, `FirstOut` 1; closes again; `TravTime` limited to 1 s, `ParLim`, bit 10 | PASS (4 of 4): fail open, Auto closed: solenoid energised (Out True), Closed; Ilk1 0: de-energised (False) and opens to its fail position after 6.5 s, FirstOut 1 (1); healed: Auto closes again after 8.1 s, energised, FirstOut 0; TravTime 0.05 (below one cycle): taken as 0.1 s and shown: ParLim, Status 1024 bit 10 |
| A1 | Raw 4 / 12 / 20 mA; step | 0 / 50 / 100 +-0.1; 63 % at 2 s +-0.2 | PASS (2 of 2): scaling: 4 mA -> 0.001 12 mA -> 49.999 20 mA -> 99.999 (0 / 50 / 100 +-0.1); 63.2 % of the step after 2.024 s (2 +-0.2, + 1 cycle) |
| A2 | FiltT 0; 81, 79.5, 81, 79.5, 78.9 | no H at 4 s; H at 5 s; held; cleared | PASS (4 of 4): 81 % for 4 s: no H; dip to 79.5 restarted the delay: H 5.163 s after the second 81 % (5 +-0.2, + 1 cycle); 79.5 % (within the hysteresis): H held; 78.9 %: H cleared |
| A3 | 91 for 1.5 s; Supp, 91 for 3 s | no HH; HH without AlmHH | PASS (2 of 2): 91 % for 1.5 s (scale 1): no HH; suppressed, 91 % for 3 s: HH 1 after 2.128 s, AlmHH 0, Status bit 8 |
| A4 | Raw 3.0 mA | Bad at 0.5 s +-0.2, Pv held, AlmBad, no limit alarm | PASS (2 of 2): Bad after 0.41 s (0.5 +-0.2), Pv held 50 -> 50, AlmBad, no limit alarm; healed: good again after 1.4 s |
| A5 | `SubstMode` 1, `SubstVal` 10 with H set; wire break 10 s, healed; `RawHi` = `RawLo`; `LimH` > `LimHH` | `Pv` 10, H held, no L (delays stop while bad); measured again; `Pv` = `EuLo` and `ParLim`; `ParLim` | PASS (5 of 5): bad, SubstMode 1: Pv 10 (10), H held (True), L False (no delay runs while bad, DlyHL 5 s over), AlmBad; healed: Pv 85 (85, measured), H still set, L 0; RawHi = RawLo: Pv 0 = EuLo (0), ParLim, Status bit 10; LimH 95 above LimHH 90: ParLim, Status bit 10; parameters back: ParLim gone |
| P1 | LIC01 Auto, LT01 wire break, healed (in D4) | SafeOut within 1 s; resumes, step < 0.5 % | PASS (2 of 2): P01 off (FirstOut 6, 6), LIC01 forced, Out 0 % = SafeOut 0.513 s after the break (<= 1); healed: LIC01 Auto again from the forced output (not Forced), largest step 0.081 % (< 0.5), P01 running |
| P2 | Man 40 %, Pv 10 off -> Auto -> Man | step < 0.5 % both ways | PASS (2 of 2): Man -> Auto: largest step 0.017 % (< 0.5), Out 40.625; Auto -> Man: largest step 0 %, OpOut takes Out 44.191 |
| P3 | at OutHi 300 s, then reversed | leaves within 5 s; I frozen | PASS (2 of 2): at OutHi after 30 s, held 300 s: I 60.013 -> 60.013 (frozen), AtLim; reversed: leaves OutHi after 0 s (< 5) |
| P4 | OpSp 50 -> 70 | Sp 70 at 120 s +-6, no jump | PASS (1 of 1): Sp at 70 after 118.7 s (120 +-6), largest output step 0.064 % (no jump) |
| P5 | `Dir` 0 (reverse): Auto at `Pv` = `Sp`, then `Pv` +10 % | e -10, P step -20, I lowers further | PASS (1 of 1): reverse: e -10 (-10), Out 50 -> 29.68 (P step -20) -> 27.926 after 10 s (I lowers it further) |
| P6 | `Ti` 0, `Td` 0: `Pv` step 5 %; then `Td` 10 s | Out 60 and I fixed for 30 s; D on the PV kicks the output, back at 60 within 8 s | PASS (2 of 2): Ti 0, Td 0: Out 60 (60 = 50 + 2 x 5), highest 60, I 50 -> 50 (fixed) after 30 s; Td 10 s: D on the PV kicks the output to 100 (well above 60), back within 0.5 of 60 after 5 s (D filter Td / 10 = 1 s) |
| P7 | `Out` at `OutLo` 300 s by a fixed error, then reversed; `OutLo` 60 > `OutHi` 40 | leaves `OutLo` within 5 s, I frozen; Out 40, `ParLim`, bit 10 | PASS (3 of 3): at OutLo after 30 s, held 300 s: I 39.989 -> 39.989 (frozen), AtLim; reversed: leaves OutLo after 0 s (< 5); OutLo 60 above OutHi 40: Out 40 (40), ParLim, Status bit 10 |
| P8 | e 11 % in Auto (`DevLim` 10, `DevDly` 60 s); 9 %; dip restarts; Man | `AlmDev` at 60 s +-0.1 + 1 cycle; clears at 9 % (no deadband); restarted delay; none in Man; `OpReset` clears bit 6 | PASS (5 of 5): e 11 %: AlmDev 59.987 s after the PV change (60 +-0.1, + 1 cycle), Status bit 6; e 9 %: AlmDev cleared at once (no deadband, as the brief); OpReset: unacknowledged bit cleared (Status 0); a dip below DevLim restarts the delay: AlmDev 59.908 s after the last change (60); Man with e 11 % for 70 s: no AlmDev |
| P9 | `BadAct` 0: Auto, PV bad, healed | `Forced`, Status bit 2, `Mode` stays 2, output held; back to Auto without a jump | PASS (2 of 2): PvBad with BadAct 0: Mode 2 (2), Forced, Status bit 2, Out held 60.473 -> 60.464 -> 60.464; healed: Auto again from the held output, largest step 0.009 % (< 0.5) |
| P10 | `LawRig`: 32 cases beside the plain law; a jump 0.3 s before the integral is set, later one bad sample | never more than 0.5 % off the plain law | PASS (3 of 3): ran to the end: 32 cases (32), 32 jumps (32), 32 bad samples (32), 8 writes into the integral (8); after the jump: 0 cases wrong, worst 0 % (0.5); after one bad sample: 0 cases wrong, worst 0 % (0.5), case 18 |
| P11 | `VoteRig`: one write of no number, infinity, 1E13, 1E11, 0 into each copy of the integral and into the output | 75 cases, never more than 0.5 % off a twin without the write | PASS (3 of 3): ran to the end: 75 cases (75), 75 writes (75), of them 15 no number (15), 15 infinity (15); the output was at its limit at the write in 50 cases (50), free at the end in 75 (75); off the twin: 0 cases above 0.5 %, worst 0.055 % (case 57); output staying at its limit 0.023 %, free 0.023 %, at its limit and jump to a free one 0.055 % |
| P12 | `VoteRig`: two copies written with no number, infinity or 1E13 in one write | 27 cases, the same | PASS (3 of 3): ran to the end: 27 cases (27), 27 writes (27), of them 9 no number (9), 9 infinity (9); the output was at its limit at the write in 18 cases (18), free at the end in 27 (27); off the twin: 0 cases above 0.5 %, worst 0.185 % (case 4); output staying at its limit 0.185 %, free 0.014 %, at its limit and jump to a free one 0.023 % |
| P13 | `StartRig`: 16 ways to start, one value 10 too high and too low; `LibPid` alone, behind `LibAnalog`, with a filter | off the right twin 10 s after the start as worked out before the run, +-0.3 | PASS (17 of 17): ran to the end: last case 63 (63), calls with a wrong value 44 (44), with a bad signal 400 (400), left out 680 (680); Man to Auto, nothing wrong: off the right twin, plain law / LibPid / behind LibAnalog / with FiltT 2 s, %: +10: 0 / 0 / 0 / 0; -10: 0 / 0 / 0 / 0 (wanted +-0.3: 0 / 0 / 0 / 0, signs turned for -10); Man to Auto, wrong in the call that starts: off the right twin, plain law / LibPid / behind LibAnalog / with FiltT 2 s, %: +10: -20 / 0 / 0 / 0; -10: 20 / 0 / 0 / 0 (wanted +-0.3: -20 / 0 / 0 / 0, signs turned for -10); Man to Auto, wrong one call before: off the right twin, plain law / LibPid / behind LibAnalog / with FiltT 2 s, %: +10: 0 / 0 / 0 / 0; -10: 0 / 0 / 0 / 0 (wanted +-0.3: 0 / 0 / 0 / 0, signs turned for -10); Man to Auto, wrong in both (limit of LibPid alone): off the right twin, plain law / LibPid / behind LibAnalog / with FiltT 2 s, %: +10: -20 / -20 / 0.002 / 0.016; -10: 20 / 20 / -0.002 / -0.016 (wanted +-0.3: -20 / -20 / 0 / 0, signs turned for -10); end of tracking, wrong in the call that starts: off the right twin, plain law / LibPid / behind LibAnalog / with FiltT 2 s, %: +10: -20 / 0 / 0 / 0; -10: 20 / 0 / 0 / 0 (wanted +-0.3: -20 / 0 / 0 / 0, signs turned for -10); bad 2 s, value moved: off the right twin, plain law / LibPid / behind LibAnalog / with FiltT 2 s, %: +10: 0 / -0.001 / -0.006 / 9.406; -10: 0 / 0.001 / 0.006 / -9.413 (wanted +-0.3: 0 / 0 / 0 / 9.4, signs turned for -10); bad 2 s, value moved, first good one wrong: off the right twin, plain law / LibPid / behind LibAnalog / with FiltT 2 s, %: +10: -20 / -20.001 / -0.006 / 9.393; -10: 20 / 20.001 / 0.006 / -9.415 (wanted +-0.3: -20 / -20 / 0 / 9.4, signs turned for -10); last value before bad wrong: off the right twin, plain law / LibPid / behind LibAnalog / with FiltT 2 s, %: +10: 20.002 / -0.001 / -0.002 / -0.002; -10: -20.002 / 0.001 / 0.002 / 0.002 (wanted +-0.3: 20 / 0 / 0 / 0, signs turned for -10); first call of a CPU start wrong (made by the rig): off the right twin, plain law / LibPid / behind LibAnalog / with FiltT 2 s, %: +10: -20.018 / -0.019 / -0.019 / -0.019; -10: 20.018 / 0.019 / 0.019 / 0.019 (wanted +-0.3: -20 / 0 / 0 / 0, signs turned for -10); not called 5 s in Man, value moved: off the right twin, plain law / LibPid / behind LibAnalog / with FiltT 2 s, %: +10: 0 / -0.003 / -0.003 / 9.428; -10: 0 / 0.003 / 0.003 / -9.419 (wanted +-0.3: 0 / 0 / 0 / 9.4, signs turned for -10); the same, first value after it wrong: off the right twin, plain law / LibPid / behind LibAnalog / with FiltT 2 s, %: +10: -20 / -0.003 / -0.003 / 9.423; -10: 20 / 0.003 / 0.003 / -9.427 (wanted +-0.3: -20 / 0 / 0 / 9.4, signs turned for -10); not called 5 s in Auto, value moved: off the right twin, plain law / LibPid / behind LibAnalog / with FiltT 2 s, %: +10: -0.063 / -0.065 / -0.065 / -0.144; -10: 0.063 / 0.065 / 0.065 / 0.144 (wanted +-0.3: 0 / 0 / 0 / 0, signs turned for -10); bad 2 s, set value + 1 in the second good call (price): off the right twin, plain law / LibPid / behind LibAnalog / with FiltT 2 s, %: +10: 0 / -0.001 / 1.999 / 1.999; -10: 0 / 0.001 / -1.999 / -1.999 (wanted +-0.3: 0 / 0 / 2 / 2, signs turned for -10); value moves 0.5 per s through the start (price): off the right twin, plain law / LibPid / behind LibAnalog / with FiltT 2 s, %: +10: 0 / 0.1 / 0.2 / 1.549; -10: 0 / -0.1 / -0.2 / -1.546 (wanted +-0.3: 0 / 0.1 / 0.2 / 1.5, signs turned for -10); wrong before and after bad: off the right twin, plain law / LibPid / behind LibAnalog / with FiltT 2 s, %: +10: 0.002 / -20.001 / -0.002 / -0.002; -10: -0.002 / 20.001 / 0.002 / 0.002 (wanted +-0.3: 0 / -20 / 0 / 0, signs turned for -10); Sim switched off in the call that starts: off the right twin, plain law / LibPid / behind LibAnalog / with FiltT 2 s, %: +10: 0 / -0.003 / -0.003 / -0.002; -10: 0 / 0.002 / 0.002 / 0.002 (wanted +-0.3: 0 / 0 / 0 / 0, signs turned for -10) |
| P14 | `EveryRig`: 88 cases, the output in every call after a pause, a fault and a CPU start; calls of 0.1 and 0.9 s | beside 1.2 and beside 1.2 without the wrong reading: limits under "The start of `LibPid`" | PASS (12 of 12): ran to the end: last case 87 (87), wrong readings 56 (56), calls with a bad signal 1344 (1344), calls compared 5808 (5808); pause in Auto: off the reference, largest in any call % (added up, % x s), this library against 1.2: 0.1 s, FiltT 0: 0 (0) against 0 (0); 0.1 s, FiltT 2: 0.002 (0.004) against 0.002 (0.003); 0.9 s, FiltT 0: 0 (0) against 0 (0); 0.9 s, FiltT 2: 0.001 (0.001) against 0.001 (0.001); pause in Auto, first reading wrong: off the reference, largest in any call % (added up, % x s), this library against 1.2: 0.1 s, FiltT 0: 0 (0) against 30 (3.116); 0.1 s, FiltT 2: 0.001 (0.001) against 0.001 (0.001); 0.9 s, FiltT 0: 0 (0) against 30 (27.34); 0.9 s, FiltT 2: 0.001 (0.001) against 0 (0); bad, safe value: off the reference, largest in any call % (added up, % x s), this library against 1.2: 0.1 s, FiltT 0: 0 (0) against 0 (0); 0.1 s, FiltT 2: 0.038 (0.259) against 0.001 (0); 0.9 s, FiltT 0: 0 (0) against 0 (0); 0.9 s, FiltT 2: 0 (0) against 0 (0.004); bad, safe value, first good one wrong: off the reference, largest in any call % (added up, % x s), this library against 1.2: 0.1 s, FiltT 0: 0 (0) against 29.999 (304.316); 0.1 s, FiltT 2: 0.012 (0.022) against 1.476 (11.378); 0.9 s, FiltT 0: 0 (0) against 29.992 (820.488); 0.9 s, FiltT 2: 0 (0.001) against 10.991 (277.383); bad, held: off the reference, largest in any call % (added up, % x s), this library against 1.2: 0.1 s, FiltT 0: 0 (0) against 0 (0); 0.1 s, FiltT 2: 0.018 (0.021) against 0.002 (0.011); 0.9 s, FiltT 0: 0 (0) against 0 (0); 0.9 s, FiltT 2: 0.008 (0.203) against 0.001 (0.014); bad, held, first good one wrong: off the reference, largest in any call % (added up, % x s), this library against 1.2: 0.1 s, FiltT 0: 0 (0) against 29.999 (303.953); 0.1 s, FiltT 2: 0.008 (0.023) against 1.473 (11.326); 0.9 s, FiltT 0: 0 (0) against 29.992 (821.14); 0.9 s, FiltT 2: 0.191 (5.022) against 10.954 (277.167); true step in the call of Man to Auto (price): off the reference, largest in any call % (added up, % x s), this library against 1.2: 0.1 s, FiltT 0: 10 (101.491) against 0 (0); 0.1 s, FiltT 2: 0.491 (4.043) against 0.001 (0.005); 0.9 s, FiltT 0: 10 (273.506) against 0 (0); 0.9 s, FiltT 2: 3.657 (94.305) against 0 (0); first reading after a CPU start wrong (made by the rig): off the reference, largest in any call % (added up, % x s), this library against 1.2: 0.1 s, FiltT 0: 0.001 (0.008) against 29.999 (304.484); 0.1 s, FiltT 2: 0.001 (0.008) against 29.762 (245.7); 0.9 s, FiltT 0: 0.008 (0.201) against 29.992 (821.462); 0.9 s, FiltT 2: 0.008 (0.203) against 29.953 (775.229); pause in Auto, first one wrong against the movement: off the reference, largest in any call % (added up, % x s), this library against 1.2: 0.1 s, FiltT 0: 10 (1.017) against 20 (2.029); 0.1 s, FiltT 2: 0.007 (0.007) against 0.001 (0.001); 0.9 s, FiltT 0: 10 (9.117) against 20 (18.236); 0.9 s, FiltT 2: 0.016 (0.039) against 0.001 (0.001); bad, safe value, first good one wrong against the movement: off the reference, largest in any call % (added up, % x s), this library against 1.2: 0.1 s, FiltT 0: 9.999 (100.313) against 30 (303.62); 0.1 s, FiltT 2: 0.487 (3.327) against 1.473 (12.156); 0.9 s, FiltT 0: 9.992 (264.348) against 30 (820.324); 0.9 s, FiltT 2: 3.673 (87.865) against 11.045 (284.903); bad, held, first good one wrong against the movement: off the reference, largest in any call % (added up, % x s), this library against 1.2: 0.1 s, FiltT 0: 9.999 (100.501) against 30 (304.543); 0.1 s, FiltT 2: 0.497 (3.431) against 1.502 (12.39); 0.9 s, FiltT 0: 9.992 (264.341) against 30 (820.925); 0.9 s, FiltT 2: 3.666 (87.628) against 11.018 (284.095) |
| C1 | cascade TstPidM -> TstPid | tracking, Cas without a jump, OpSp := Sp on leaving | PASS (4 of 4): slave Auto: master tracks the slave set value (Status 256: bit 8, Mode 2 stays 2, Out 50); slave to Cas: Sp 50 -> 50 (no jump), Status bit 9, master in Auto (not tracking), output step 0; master error +10 %: master Out 80.277, slave Sp follows (ramped) to 60.277; slave leaves Cas: OpSp takes Sp (60.412 / 60.412), master tracks again (Status bit 8) |
| T1 | tracking 30 %, released | Out 30; back without a jump | PASS (2 of 2): tracking: Out 30 = 30, Mode 2 (2, the operator's), Status bit 8; released: back in Auto from 30 % without a jump (largest step 0.009 %), bit 8 gone |
| S1..S3 | Sim on motor, valve, analog | as the brief's Sim lines | PASS (6 of 6): simulated feedback after 1.1 s (1 s +-0.1, + 1 cycle and one read: 0.9 .. 1.3, scale 1), Out held 0, Status bit 5, no fault; counters frozen; simulated ZSO after 5.1 s (5), Out held 0, rig stem not moved; simulated ZSC after 5.6 s, no fault; Pv = SimVal 85, not Bad, Status bit 5; limits work on the simulated value: H 5.1 s after Sim on (5 +-0.2, + 1 cycle, scale 1) |
| D1 | empty tank, plant run | 50 +-2 % within 15 min, never above 60 % | PASS (2 of 2): start: level 0 %, LL, XV01 closed by its interlock, LIC01 tracking 0 % (Status bit 8); level within 50 +-2 % from 471.7 s for 120 s (limit 900 s), highest 57.372 % (<= 60), FCV01 71.729 % (about 71) |
| D2 | LIC01 Man 0 % | H, HH stops P01 (FirstOut 5); Auto: P01 below 89 % | PASS (2 of 2): H after 84.1 s, HH stops P01 21.5 s later, FirstOut 5 (5), not tripped; LIC01 Auto: P01 runs again after 37.4 s at level 88.852 % (< 89), FirstOut cleared |
| D3 | LSHH01 | P01 tripped until reset; then runs, or (start limit due by the rig's own start record) stays off with the wait the rig gives +-1 s | PASS (4 of 4): P01 tripped, off, FirstOut 1 (1); switch healthy again: P01 stays tripped until reset; reset: trip cleared, FirstOut 0; 3 starts in the last 3600 s by the rig (MaxStarts 20): no limit due, P01 runs again after 0 s (Auto) |
| D4 | LT01 wire break | P01 off, LIC01 0 % | PASS (2 of 2): P01 off (FirstOut 6, 6), LIC01 forced, Out 0 % = SafeOut 0.513 s after the break (<= 1); healed: LIC01 Auto again from the forced output (not Forced), largest step 0.081 % (< 0.5), P01 running |
| P02 | spare from one entry | exists, Off | PASS (1 of 1): exists, Off (Mode 0), no output, no fault, Status 0 |
| R1 | 3 starts (MaxStarts 3), trip of the running motor, CPU STOP -> RUN, no reset | trip, FirstOut, start limit, Man and counters kept; reset after it: no start | PASS (3 of 3): before the stop: Tripped, FirstOut 1, StartInh with 576.396 s to wait, Man; after STOP -> RUN, no reset: Tripped True, FirstOut 1, OpMode 1 (1), start limit still holds (576.396 -> 572.345 s: only CPU run time counts, the waits around the restart are about 100 s of it at scale 20), RunHrs 0.118 -> 0.118, Starts 45 -> 45, off; reset after the restart clears the trip, no start (Man) |
| R2 | valve fault, analog `LimH` / `Supp`, PID `OpMode` / `OpSp` / `Kp`, and a motor and a valve as multi-instances in a unit FB (motor tripped while stopped); CPU STOP -> RUN | all kept; the unit's motor still tripped with its first-out | PASS (4 of 4): before: valve fault 1, unit motor Tripped True FirstOut 3 (3, tripped while stopped), Starts 1; valve: Fault True code 1 (1), OpMode 1 (1), TravTime 12 (12) kept; analog: LimH 77 (77), Supp True kept; PID: OpMode 2 (2), OpSp 42 (42), Kp 3 (3) kept; multi-instance in the unit: Tripped True, FirstOut 3 (3), OpMode 1 (1), MaxStarts 9 (9), Starts 1 (1); valve OpMode 1 (1) |
| BAD_Pid | no number, infinity, 3E38 into every Real pin and memory of the PID, one after the other (the same for each other type: BAD_Motor, BAD_Vsd, BAD_Valve, BAD_Vpos, BAD_Analog, BAD_Tot) | outputs kept, the value repaired, nothing left | PASS (7 of 7): Pid, 192 of 192 writes: outputs kept, value repaired, nothing left (0 wrong); Pv = NaN: Forced True, Out 0 = SafeOut 0; Pv back at 50: Out 0 is a number within 0..100; Pv = Infinity: Forced True, Out 0 = SafeOut 0; Pv back at 50: Out 0 is a number within 0..100; Pv = 3E+38: Forced True, Out 0 = SafeOut 0; Pv back at 50: Out 0 is a number within 0..100 |
| BAD_Restart | no number written into pins and retentive memory while the CPU is in STOP, then RUN | none left | PASS (4 of 4): in Stop (Stop); restarted: calls counted 44718 before, 564 after; written while in STOP (2 of 2 read back as no number); after the restart: tags that are no number: 0 ; PID OpMode 2 (2), Kp 2, Out 0 |

**The restart in R1, R2, X6, Y6 and Z4**: shown in `results/2027-01-01-restart.log` (2027-01-01, 13 of 13 checks): `Bench.Ticks`, a counter of calls that is not retained, stood between 1161 and 7160 before and between 10 and 16 after. What these tests look at is the same with and without a restart, and the logs before do not show it: from 2026-12-27 on the script stopped with an error unless it saw STOP, then RUN, and the counter start again; on 2026-12-10 it did not check that yet. BAD_Restart always printed its counter: 44718 before, 564 after.

## Stage 5: VSD motor, position valve, totaliser

**Status: compiled and run with the rest** (results in the table below, same whole run). Brief section 5 (stretch). Three more types,
each with a rig in `src/20_rigs.scl` and a bench instance in `src/40_bench.scl` (`TstVsd`, `TstVpos`, `TstTot`
with `...Rig`), and each used once in the demo plant through `devices.json`. The pin tables below are a fixed contract
for later versions. Common to all three: `Op...` pins are pulses that the block clears; `LocStart` and
`ResetIn` act on their rising edge; `ParLim` (Status bit 10) = a parameter was limited; restart as LibMotor (VAR
RETAIN copies restored in the first cycle; a download starts from the start values).

| File | What |
|---|---|
| `src/17_LibTotal.scl` | `LibTotal`, totaliser |
| `src/18_LibMotorVsd.scl` | `LibMotorVsd`, VSD motor: a copy of `LibMotor` plus the speed |
| `src/19_LibValvePos.scl` | `LibValvePos`, control valve with position feedback |
| `src/20_rigs.scl` | + `RigVsd`, `RigValvePos`, `RigTotal` |

### LibMotorVsd

Every `LibMotor` pin with the same name, default and meaning (table above, `ParLim` included), so one type can
replace the other in a call. The added pins:

| Pin | Kind | Default | Meaning |
|---|---|---|---|
| `AutoSpd` | in | 100 % | program's speed request (Auto) |
| `OpSpd` | op | 100 % | operator speed (Man and Local); takes `SpdSp` when Man or Local is entered while running |
| `SpdMin`, `SpdMax` | par | 20 %, 100 % | speed limits while running; `SpdMax` < `SpdMin`: `SpdMin` and `ParLim` |
| `RampUp`, `RampDn` | par | 10 %/s, 10 %/s | reference ramps (0..100 % in 10 s); 0 = no ramp; below 0: 0 and `ParLim` |
| `SpdFb` | in | 0 | drive speed feedback, % |
| `DrvOk` | in | 1 | drive ready / not tripped (1 = healthy); 0: fault 5 at once |
| `SpdSp` | out | | speed set value in effect: `AutoSpd` (Auto) or `OpSpd` (Man, Local, Off), clamped `SpdMin`..`SpdMax` |
| `SpdRef` | out | | ramped reference to the drive; 0 while the run command is off |
| `Spd` | out | | actual speed: `SpdFb`; while Sim `SpdRef` when (simulated) running, else 0 |
| `FaultCode` | out | | as LibMotor, + 5 drive fault |

Status bits as LibMotor (0 1 2 3 4 5 6 7 8 10). Retentive over a restart: as LibMotor (latches, first-out, start
history, counters, `OpMode`, `MaxStarts`, `StartWin`, `MaintHrs`, `MaintStarts`) plus `FbTime`, `FbLoss`, `OpSpd`,
`SpdMin`, `SpdMax`, `RampUp`, `RampDn`.

### LibValvePos

| Pin | Kind | Default | Meaning |
|---|---|---|---|
| `AutoPos` | in | 0 % | program's position request (Auto), e.g. a PID `Out` |
| `PosFb` | in | - | position feedback, % |
| `Ilk1..4` | in | 1 | interlocks to `FailPos` (first-out 1..4) |
| `OpMode`, `OpPos` | op | 2 Auto, 0 % | 1 Man, 2 Auto; manual position |
| `OpReset`, `OpAck`, `Sim` | op, in | pulses, 0 | Sim: `Out` held at `FailPos`, `Pos` follows `PosRef` with `SimLag` |
| `FailPos` | par | 0 % | position on interlock and fault (0 fail closed, 100 fail open); outside 0..100: limited, `ParLim` |
| `PosRate` | par | 0 %/s | rate limit of `PosRef` in Man and Auto; 0 = none; moves to `FailPos` are always at once |
| `DevLim`, `DevTime` | par | 10 %, 15 s | deviation fault; `DevLim` below 0.5: 0.5 and `ParLim` |
| `SimLag` | par | 2 s | time constant of the simulated positioner |
| `PosRef` | out | | position reference in effect |
| `Out` | out | | to the positioner: `PosRef`; `FailPos` while Sim |
| `Pos` | out | | position: `PosFb`; the simulated one while Sim |
| `Fault`, `FaultCode`, `FirstOut`, `Mode` | out | | code 1 position deviation; 1..4; 1 Man 2 Auto |
| `Track` | out | | 1 while `PosRef` does not follow `AutoPos` (Man, interlock, fault): the feeding PID should track |
| `Status`, `ParLim` | out | | bits 0 open (`Pos` > 1 %), 1, 2, 3, 5, 6, 8 travelling (abs(`Pos` - `PosRef`) > 1 %), 10 |

Retentive: `Fault`, `FaultCode`, `FirstOut`, unacknowledged, `OpMode`, `OpPos`, `FailPos`, `PosRate`, `DevLim`,
`DevTime`, `SimLag`.

### LibTotal

| Pin | Kind | Default | Meaning |
|---|---|---|---|
| `Flow` | in | - | flow, units/s |
| `FlowBad` | in | 0 | flow measurement bad: no integration (the totals hold) |
| `Run` | in | 1 | integrate while 1 (line or batch active) |
| `Cutoff` | par | 0 units/s | low-flow cutoff: a flow below it counts as 0; reverse flow never counts; below 0: 0 and `ParLim` |
| `PulseQty` | par | 10 units | units per `Pulse`; 0 = no pulses; below 0: none and `ParLim` |
| `OpReset`, `OpAck` | op | pulses | `OpReset`: `TotalDay` to 0 and acknowledge |
| `Sim`, `SimFlow` | in | 0, 0 | Sim: `SimFlow` instead of `Flow`, `FlowBad` ignored |
| `Unit` | par | 'l' | `String[8]`, the unit of the totals (HMI text) |
| `Total` | out | | grand total, never reset (retentive) |
| `TotalDay` | out | | day / batch total (retentive), reset by `OpReset` |
| `FlowAct` | out | | flow in effect (after Sim, `Run`, cutoff, `FlowBad`) |
| `Pulse`, `Pulses` | out | | one cycle TRUE per `PulseQty`, then at least one FALSE; pulses given (retentive) |
| `Status`, `ParLim` | out | | bits 0 counting, 1 bad, 2 held, 5 simulated, 6 unacknowledged (bad came), 8 inhibited (`Run` 0 or below the cutoff), 10 |

Retentive: the sums (LReal), the pulse remainder, owed pulses and count, unacknowledged, `Cutoff`, `PulseQty`.

### Behaviour

**VSD motor.** The run logic is LibMotor's code, unchanged (modes, interlocks, first-out, faults 1..4, start limit,
counters, Sim, restart), plus fault 5: `DrvOk` 0 latches at once, like the overload (4); a reset clears it once
`DrvOk` is 1 and the feedback is gone. Speed: the set value `SpdSp` is the mode's request (`AutoSpd` in Auto,
`OpSpd` otherwise), clamped to `SpdMin`..`SpdMax`. While the run command is on, `SpdRef` moves toward `SpdSp` at
`RampUp` / `RampDn`, starting from 0 at a start (0 to 50 % at 10 %/s = 5 s). On a stop (any cause) `Out` goes 0 and
`SpdRef` 0 in the same cycle, so the drive's own stop ramp or coast applies. Entering Man or Local while running
copies `SpdSp` to `OpSpd`, so the speed is kept. Local runs at `OpSpd`; a local speed potentiometer is not modelled.
Speed feedback is not supervised (no speed deviation fault). **The defaults make a drop-in**: `AutoSpd` 100 % and
`DrvOk` 1 when unwired, so a call written for LibMotor runs the VSD at full speed.

**Position valve.** Each cycle: field side (`PosFb`, or the Sim lag on last cycle's `PosRef`), mode, reset, then
supervision, which checks abs(`Pos` - `PosRef` of the last cycle) > `DevLim` without a break for `DevTime`, giving
fault 1. Then the priority: an interlock or `Fault` sets `PosRef` to `FailPos` in the same cycle and `OpPos` to
`FailPos` (Man waits for the operator); otherwise Man follows `OpPos` and Auto follows `AutoPos` (both clamped
0..100, rate limited by `PosRate` if > 0). First-out as LibValve: set when an interlock forces the valve (lowest number in the same cycle),
cleared by the next move away from `FailPos` or by a reset with all healthy. Reset clears the fault only at the fail
position (abs(`Pos` - `FailPos`) <= `DevLim`). Bumpless: entering Man copies `PosRef` to `OpPos`; back to Auto either
`PosRate` > 0 ramps, or the PID tracks (`TrkOn := FCV01.Track`, `TrkVal := FCV01.PosRef`; not wired in the demo, see
below). Restart: `PosRef` starts from the measured position.

**Totaliser.** The flow in effect (`FlowAct`) is `Flow` (`SimFlow` while Sim), 0 when `Run` is 0, when the flow is
below `Cutoff` or <= 0, or when `FlowBad` is 1 (held, Status bits 1 and 2). Each cycle adds `FlowAct` x the block's own
sample time (RUNTIME, LReal) to `Total`, `TotalDay` and the pulse remainder. Every whole `PulseQty` in the remainder owes
a pulse; one is given per two cycles (TRUE one cycle, FALSE at least one), so at 100 ms at most 5 pulses/s. More are
owed and given later, never lost; more than 50 owed sets `ParLim` (`PulseQty` too small for the flow).

### In the demo plant

- **FCV01** is a `LibValvePos` (`AutoPos` = `LIC01.Out`, `PosFb` = `T01.FcvPos`, fail closed, `DevLim` 10 %,
  `DevTime` 15 s). The plant model's FCV lag (10 %/s) is its field side: `T01.FcvCmd` = `FCV01.Out`, which equals
  `LIC01.Out` in Auto without an interlock, so the plant behaves as before (FCV01 is called right after LIC01, and
  T01 reads it in the next cycle as before). A full stroke at 10 %/s takes 10 s, below `DevTime`, so the 71 -> 0 %
  steps of D2 and D4 do not fault it. `LIC01` is not wired to `FCV01.Track`, which keeps LIC01 and D1..D4 unchanged. With FCV01 in Man,
  LIC01 keeps integrating, so put LIC01 in Man as well (or wire the tracking in a later task).
- **FQ01** is a `LibTotal` on `T01.Qout` (l/s -> l), `Cutoff` 0.05 l/s, a pulse per 10 l.
- **P03** is a spare `LibMotorVsd` in Off (like P02): `RunFb` 0, `OvlOk` 1, `SpdFb` 0, `DrvOk` 1.
- The HMI has a view for each of the three (`HMI.md`, "The stage 5 types"); FCV01's symbol opens its view.

### Tests (stage 5)

Durations are measured by the rigs: `RigVsd.dRamp` (from the last cycle the reference was at rest to the first at the
set value), `RigValvePos.dReach / dFltDev / dRefIlk / dThr / MaxStep`, `RigTotal.GateSec / Volume / PulsesSeen` (the
gate gives `FlowSet` for `Secs` s of the CPU clock). Tolerances: as stated plus one cycle.

| # | Stimulus | Pass | Result |
|---|---|---|---|
| X1 | Auto start at 50 %, then 80, then 20 with `RampDn` 30 %/s; AutoCmd 0 | 0->50 in 5.0 s, 50->80 in 3.0 s, 80->20 in 2.0 s (each +-0.1 + 1 cycle), Spd follows; stop: `SpdRef` 0 at once | PASS (4 of 4): start: SpdRef 0 -> 50 in 5.002 s (5.0 +-0.1, + 1 cycle), running, Spd 50 (drive feedback, 50); AutoSpd 80: 50 -> 80 in 3.039 s (3.0 +-0.1, + 1 cycle); RampDn 30 %/s, AutoSpd 20: 80 -> 20 in 2.026 s (2.0 +-0.1, + 1 cycle), Spd 20; AutoCmd 0: Out off and SpdRef 0 at once (0) |
| X2 | Auto at 50 %, `DrvOk` 0; reset while 0; healed, reset | code 5 within 1 cycle, Out off, `SpdRef` 0, bits 1 and 6; stays; cleared, runs again and ramps 0->50 in 5.0 s | PASS (3 of 3): drive trip: FaultCode 5 (5) 0.1 s later (at once: 1 cycle), Out off, SpdRef 0 (0), Status bits 1 and 6; reset with DrvOk still 0: fault stays, off; drive healthy, reset in Auto: cleared, runs again, SpdRef 0 -> 50 in 5.082 s (5.0) |
| X3 | no ramps; `AutoSpd` 150 / 5, `SpdMax` 90; Man; `OpSpd` 10; `SpdMax` 25 < `SpdMin` 30 | 100 / 20 / 90; Man keeps 90 (`OpSpd` := `SpdSp`); 20; 30 | PASS (3 of 3): Auto (RampUp / RampDn 0 = step): request 150 -> SpdRef 100 (100), 5 -> 20 (20), SpdMax 90 and 95 -> 90 (90); Auto -> Man: runs on, OpSpd takes 90 (90), SpdRef 90 (90); Man: OpSpd 10 -> 20 (20, SpdMin); SpdMax 25 below SpdMin 30 -> 30 (30) |
| X4 | Sim, Man start, drive tripped in the field | feedback after 1 s, Out 0, no fault, `Spd` = `SpdRef` 50, bit 5, counters frozen; stopped: Spd 0 | PASS (3 of 3): simulated running after 1 s (1 s, 0.9 .. 1.3 at scale 1), Out held 0, DrvOk taken as 1 (no fault), Spd 50 = SpdRef (50), Status bit 5; counters frozen; stopped: Spd 0 (0) |
| X5 | Local, `LocStart` held; `LocStop` pressed and released; fault 5 reset with the button held; pressed again | starts on the edge; no restart without a new edge; starts | PASS (4 of 4): Local start on the rising edge: running after 0.9 s, Mode 3 (3), Local speed OpSpd 50; LocStop pressed and released with LocStart still held: stays off (no edge); drive fault 5 reset with LocStart still held: cleared, stays off; released and pressed again: starts (0 s) |
| Y1 | Auto 0->60 %; Man; `OpPos` 25 (positioner 20 %/s) | `Pos` 60 in 3.0 s +-0.3, `Track` 0; Man: `OpPos` = 60, `Track` 1; 25 in 1.75 s | PASS (3 of 3): Auto: Pos 60 within 0.5 of 60 after 2.942 s (3.0 at 20 %/s, + 1 cycle), PosRef 60, no fault, Status bit 0, Track 0; Man: OpPos takes PosRef 60 (60), Track 1, Status bit 3; Man OpPos 25: Pos 25 after 1.721 s (1.75, + 1 cycle) |
| Y2 | Auto 40, stem stuck, `AutoPos` 80 | code 1 at 15 s +-0.1 + 1 cycle, `PosRef` to `FailPos`; reset refused while stuck at 40; freed, at 0, reset: Auto to 80 | PASS (3 of 3): FaultCode 1 (1) 15.096 s after the deviation began (15 +-0.1, + 1 cycle), PosRef to FailPos 0, Status bits 1 and 6; reset with the stem stuck at 40 % (not at FailPos): fault stays; stem free, at FailPos, reset: cleared, Auto follows 80 again (3.9 s) |
| Y3 | Auto 60: `Ilk3` 0, 0.5 s later `Ilk1` 0; healed; Man: `Ilk2` 0 and 1 | `FailPos` in the same cycle, `FirstOut` 3 kept; held while `Ilk3` 0; Auto follows again, `FirstOut` 0; Man stays at `FailPos` with `FirstOut` 2 until `OpPos` 30 | PASS (5 of 5): PosRef to FailPos 0 s after Ilk3 (1 cycle), Out 0 (0), FirstOut 3 (3, kept on Ilk1), Status bit 2, Track 1; Ilk1 healed, Ilk3 still 0: PosRef 0 (0), FirstOut 3; all healed: Auto follows AutoPos again (3.9 s), FirstOut 0 (cleared by the move away), Track 0; Man: Ilk2 0 then 1: stays at FailPos (PosRef 0, OpPos 0), FirstOut 2 (2) until the operator moves it; OpPos 30: PosRef 30, FirstOut 0 (0) |
| Y4 | Auto 40 -> Man; `OpPos` 70; `PosRate` 10, Man -> Auto (`AutoPos` 30) | step < 0.5 %, `OpPos` 40; ramped 70->30, largest step <= 1.5 % per cycle | PASS (2 of 2): Auto -> Man: largest PosRef step 0 % (< 0.5), OpPos 40 (40); Man -> Auto: PosRef 70 -> 30 ramped, largest step 1.053 % (10 %/s x 0.1 s = 1, cycle jitter: <= 1.5), at 30 after 3.9 s (4, outside poll) |
| Y5 | Sim, stem stuck, `AutoPos` 0->100 | `Pos` 63.2 % after 2.0 s +-0.2 + 1 cycle, > 99 % at 12 s, `Out` held at `FailPos`, stem not moved, no fault | PASS (1 of 1): simulated Pos at 63.2 % 2.022 s after the step (SimLag 2 +-0.2, + 1 cycle), Pos 99.935 after 12 s, Out held at FailPos 0, field stem 0, no fault, Status bit 5 |
| Z1 | 2.5 units/s for 60 s, `PulseQty` 1; `OpReset` | `TotalDay` 150 within 0.5 %, gate 60 +-0.15 s; Total grew the same; pulses floor(`TotalDay`) +-1, each seen as an edge; reset: `TotalDay` 0, Total kept | PASS (4 of 4): TotalDay 150.19 (from 0) for 2.5 units/s x 60 s = 150 (within 0.5 %); gate open 60.076 s, rig volume 150.19; Total grew by 150.19 (= TotalDay 150.19); 150 pulses given (floor(150.19 / 1) +-1), 150 seen as rising edges by the rig; OpReset: TotalDay 0 (0), Total kept 150.19 |
| Z2 | `Cutoff` 1: 0.8 for 20 s, 1.5 for 20 s, -2 for 10 s | 0 (bit 8); 30 within 0.5 %; reverse not counted | PASS (3 of 3): 0.8 (below the cutoff) for 20 s: TotalDay 0 (0), FlowAct 0 (0), Status 256 (bit 8); 1.5 (above the cutoff) for 20 s: TotalDay 30.059 (30 within 0.5 %); -2 (reverse) for 10 s: not counted, TotalDay 30.059 (30.059) |
| Z3 | `FlowBad`: 2 for 20 s; good: 2 for 20 s; Sim 10 s at 3 with `FlowBad` | 0 held (bits 1 2 6); 40 within 0.5 %; +30 +-3 (outside timing), bit 5 | PASS (3 of 3): FlowBad, 2 units/s for 20 s: TotalDay 0 (0, held), Status 70 (bits 1, 2, 6); good again, 2 units/s for 20 s: TotalDay 40.105 (40 within 0.5 %); Sim for 10 s at SimFlow 3 with FlowBad: TotalDay grew by 31.89 (30, +-3 outside timing), Status 97 (bit 5, not bit 1) |
| D5 | plant steady | FCV01 Auto, `PosRef` = LIC01.Out, `Pos` = T01.FcvPos, no fault; FQ01 `FlowAct` = Qout, 30 s: Qout x 30 +-10 %; P03 Off | PASS (3 of 3): FCV01 Auto (Mode 2), PosRef 70.669 = LIC01.Out 70.669, Pos 70.669 = T01.FcvPos 70.669 (+-2), no fault; FQ01: FlowAct 3.998 = Qout 3.998 l/s; TotalDay 122.664 l after 30 s (Qout x 30, +-10 % outside timing), 13 pulses of 10 l; P03 exists, Off (Mode 0), no output, no fault, SpdRef 0 |
| D6 | plant steady; the open switch of XV01 reads wrong for one call, then 1.5 s | LIC01.Out and the level at most 1 % off in 120 s, XV01 no fault | PASS (2 of 2): one call: the hook has run out (-0.106), LIC01.Out 70.702 %, at most 0.01 % off in 120 s (1), level at most 0.001 % off (1), XV01 no fault; 1.5 s: the hook has run out (-0.041), LIC01.Out 70.713 %, at most 0.001 % off in 120 s (1), level at most 0.002 % off (1), XV01 no fault |
| X6 | (optional, alone) VSD Man, two starts in 600 s with `MaxStarts` 2, trip, `OpSpd` 70, `RampUp` 25; STOP -> RUN | trip, `OpMode`, `OpSpd`, `RampUp`, `MaxStarts` and the start history kept; reset: no start in Man | PASS (3 of 3): after the restart: Tripped True (kept, still needs its reset), OpMode 1 (1), OpSpd 70 (70), RampUp 25 (25), MaxStarts 2 (2); start history kept: StartInh True, wait 583.2 s (before the stop 586.746 s; CPU run time, the stop does not count); reset: trip cleared, Man: no start |
| Y6 | (optional, alone) valve Man, deviation fault with `DevTime` 5; STOP -> RUN | fault, `OpMode` 1, `DevTime` 5 kept, `PosRef` at `FailPos`; reset clears | PASS (2 of 2): after the restart: Fault True code 1 (kept), OpMode 1 (1), DevTime 5 (5), PosRef 0 (FailPos 0); reset at FailPos: cleared, Man OpPos 30 -> Pos 30 |
| Z4 | (optional, alone) 10 units, `Cutoff` 0.2, `PulseQty` 5; STOP -> RUN | totals, pulses, `Cutoff`, `PulseQty` kept | PASS (1 of 1): Total 262.26 -> 262.26, TotalDay 10.015 -> 10.015 (= the rig volume 10.015, 1 unit/s for 10 s, the gate +-1 cycle), Pulses 162 -> 162, Cutoff 0.2 (0.2), PulseQty 5 (5) kept |

Run order: `DlX1`..`DlX5`, `DlY1`..`DlY5`, `DlZ1`..`DlZ3`, `DlD5`, `DlD6`; then, each alone, `DlX6`, `DlY6`, `DlZ4`;
`DlEnd` restores the shortened bench values (`TstVsd`: `MaxStarts` 6, ramps 10, `SpdMin` 20, `SpdMax` 100;
`TstVpos`: `PosRate` 0, `DevTime` 15; `TstTot`: `PulseQty` 10, `Cutoff` 0).

### Stage 5 deviations and choices

- **VSD speed in %, a reference and not a frequency**: no Hz / rpm scaling and no second ramp set. Two-speed (DOL
  slow / fast) is not built; a VSD with `SpdMin` / `SpdMax` covers it.
- **Stop = `SpdRef` 0 at once** (not a ramp to zero before `Out` drops). This keeps LibMotor's "off in one cycle"
  for interlocks; the stop ramp belongs to the drive.
- **`FailPos` is a Real %** in `LibValvePos` (`LibValve` has a Bool): an analog valve can fail to any position; the
  demo uses 0.
- **`LibValvePos.Out` exists besides `PosRef`** so that Sim can hold the field output at `FailPos`, as LibValve holds
  `Out` 0, while `PosRef` stays the operator's view.
- **Totals as Real outputs** (LReal inside): from about 1e6 units the output has only 0.1 resolution. A later
  version may add LReal outputs.
- **`Unit` of LibTotal is not restored after a restart** (a String, set in `devices.json`, not on a faceplate).
- **Pulse rate**: at most one pulse per two cycles (5/s at 100 ms); a faster flow is owed, never lost, `ParLim` above
  50 owed.

## Decisions

- **Contract** (brief section 1, "Contract decisions"; the pin tables are a fixed contract for later versions): `ParLim` and Status bit 10 on
  every type; the Status bits per type as in the import section; PID `Mode` is the operator's 1 Man, 2 Auto, 3 Cas
  (tracking and forced are Status bits 8 and 2, no longer `Mode` 4 / 5); since-service counters `RunHrsSvc`,
  `StartsSvc`; `ResetIn` (rising edge) on the valve; `OvlOk` without a healthy default; cycle time measured by each
  block (`RUNTIME`), no pin, nothing a page can write.
- **First-out of a trip while stopped**: a safety interlock that trips a stopped motor now records its number too
  (the operator asks which one). A running motor's first-out is still taken at the stop, with the process interlocks.
- **Times below one cycle**: `FbTime`, `FbLoss`, `StartWin`, `TravTime` below 0.1 s are taken as 0.1 s with `ParLim`.
  `FiltT` 0 (no filter) and a limit or bad delay of 0 (at once) are valid settings; below 0 they are 0 with `ParLim`.
- **Limits out of order** (`LimLL` <= `LimL` <= `LimH` <= `LimHH`): shown with `ParLim`; the limits work as set (each
  limit is checked on its own, no value is safer than the one the engineer typed).
- **PID deviation alarm without deadband**: as the brief (`|e| > DevLim` for `DevDly`, clears at once). The 60 s
  on-delay is the chatter guard; a deadband is a candidate for version 1.1 (P8 shows the clear and
  the restarted delay).
- **`RawHi` = `RawLo`**: `Pv` = `EuLo` with `ParLim` (not `Bad`: the signal is fine, the parameter is not).
- **Analog start**: after a CPU start or a download `Pv` is the value as it is for two in-range calls and the middle one of three
  from the third on; the filter runs from there. After a fault or a pause it goes on from the value it held: with `FiltT` 2 s a value that moved
  meanwhile comes back with the filter's own speed, as in 1.2 (5 % of span moved during 2 s of bad signal, `Kp` 2: output 9.4 % off, 1.2 9.4 %).
  A signal bad in the first cycle never becomes the "last good value" (`Pv` keeps its start
  value until a good one comes). `OpReset` touches neither the filter nor a delay.
- **A cause that chatters never becomes a fault (known limit).** `BadDly` of `LibAnalog`, and `FbTime` after a stop and
  `FbLoss` of `LibMotor`, count one unbroken time: every good sample starts them again. A signal out of range in 4 calls of 5 for
  10 minutes never sets `Bad` with `BadDly` 0.5 s (offline); `Pv` then holds its last good value or follows the good calls.
  Where a loose wire must raise an alarm, count such calls beside the block. A later version is to count the time with the cause.
- **HMI, style 1**: trend pens near black (PV), grey (SP), blue (output): red, amber and yellow stay for alarms. The
  flashing square of an unacknowledged alarm flashes in its priority's colour (red, amber, yellow). The alarm list's
  own row colours are the alarm classes' colours of Unified (kept: they are the alarm system's, not the drawing's).
  The LT01 and LIC01 bubbles open the view as their tags do.

## Deviations and platform limits

- **Cycle**: the 100 ms comes from a `RUNTIME` gate in the program cycle OB, not from a cyclic interrupt OB30. An
  SCL source cannot set the OB's event class (findings: a document import turned OB30 back into a program cycle OB).
  The jitter is one OB1 cycle.
- **Retentive counters**: they are declared `VAR RETAIN` in the FB (`runSec`, `svcSec`, `startTot`, `startSvc`).
  TIA takes `RETAIN` this way from a source: R1 passed (STOP -> RUN keeps them). The PLCSIM retentive memory is lost
  by `MemoryReset`; a full load of the instance DB starts them at 0.
- **Alarms**: the plan uses HMI discrete alarms on the bits (`Fault`, `Tripped`, `MaintDue`, `Alm...`, `AlmDev`),
  which is proven in the skill. `Program_Alarm` in the FB (alarm per instance, defined in the PLC) is the
  professional option. It is not proven by source and not used.
- **Acknowledge, one for the operator**: `OpAck` (pulse, every type) clears Status bit 6; a reset (`OpReset`,
  `ResetIn`) acknowledges too. The HMI alarm list is linked both ways through two extra pins (Unified takes only an
  integer tag with one bit per alarm for this, not a Bool): `AckIn` (Word, the alarms' acknowledgment STATE tag, bit
  k = the device's alarm k): an acknowledge in the list sets its bit, the block acknowledges and clears the word;
  `AckCtl` (Word, the alarms' acknowledgment CONTROL tag): 16#FFFF while acknowledged, 0 while not, so its rising
  bits acknowledge the device's alarms in the list when the view's Acknowledge or a reset acknowledged the block.
  M7g tests the block side; `HMI.md` says what was seen on the page.
- **PID `Sim`**: the PID has no field side, so there is no `Sim` pin, and "Sim per type" is proven for motor, valve
  and analog.
- **Shared faceplate**: no faceplate type. A WinCC Unified faceplate type can be made in the editor, but its content
  can neither be exported nor written by Openness (tried 2026-12-10), so it cannot be generated from `devices.json`.
  Instead each overview has ONE view per type, filled at runtime from the selected device's tags (per operator
  station, the pattern of the confroom room view). Same result for the operator (one design per type, every instance
  through it); the difference: it lives in the screen, not in a library. Unified has no tag prefix.
- **Test values**: `TstMotor.MaxStarts` is 0 (no limit) in every bench test that is not about the limit (M4, M6, M8
  and R1 set their own; `DlEnd` puts the default 6 back). The demo pump P01 has `MaxStarts` 20 per hour in `devices.json` (a small pump; the type's
  default stays 6); the plant tests check a trip and the start limit separately (D3: the reset clears the trip; the rig's
  own record of P01's starts says whether the limit is due: if not, P01 must run; if so, it must stay off with the
  wait the rig's oldest start gives).
- **Timing from outside**: at scale 20 one outside poll is 0.8 CPU s. Durations are measured in the program; the two
  checks that need a short window from outside (A3a "no HH after 1.5 s", S3b "H 5 s after Sim on") run at scale 1.
- **Not a safety function**: `SafIlk` is only the image of a hardwired or safety-controller trip.

## Not tested

- The cycle time and the memory that the checks of version 1.2 cost.
- A real CPU or real I/O: everything ran on PLCSIM Advanced (V21), the HMI on the WinCC Unified PC runtime.
- The HMI parts listed as not looked at in `HMI.md`.
- `make_hmi.py --overview grid` (the callable part for another task) is checked by the generator only, not built on
  the machine.
- In the blocks, by name (each judged by code reading only): `MaintStarts` reaching its limit (M5 tests the hours),
  `LocStop` held while `LocStart` is pressed, valve `Sim` with an interlock, analog `BadHi` (A4 tests the low side),
  analog `Hyst` on the low limits (A2 tests H), PID `SpLo` / `SpHi` clamping of `OpSp`, PID `SafeOut` other than 0,
  the restart of `LibAnalog` `Sim` / `SimVal` (R2 covers `LimH`, `Supp`).
