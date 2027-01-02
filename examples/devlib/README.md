# Device library 2.0.0 for TIA Portal: MOTOR, VALVE, ANALOG, PID

**Status (2027-01-01): version 2.0.0 has run on the simulated CPU** (PLCSIM Advanced, CPU 1511-1 PN, time scale 20): **289 of 289 checks passed in one run on one load**, a STOP and restart of the CPU among them (`results/2027-01-01_6-cpu-2.0.0.log`, sources b88d2548 by `scripts/srcid.py`, compared with the blocks on the CPU). The program only, no page. Not run on a real CPU.
Two runs before it had one FAIL each, and both logs are kept: P13 (`results/2027-01-01_4-cpu-2.0.0.log`, sources 480522bc, 284 passed), where the test read the output by a count of calls and not by time; this run also stopped on a script error before its last test, `BAD_Restart`, whose 4 checks are not in it. And P11 (`results/2027-01-01_5-cpu-2.0.0.log`, sources 7f33de8f, a whole run, 288 passed), two cases above the limit of 0.5 %, the worse one 0.70 %, see "What one write into a copy of the integral does". After them the two tests were changed: P13 works its wanted numbers of three rows out for the seconds measured (+-0.3 as before), P11 may run a case again (limit 0.5 % as before; none was run again here). The library blocks differ from those of the two runs in one comment.
**What closed loops behind a sensor fault cost against 1.3 is worked out offline only, and not in every state: read "Before you move a plant from 1.3".**

The version before, 1.3 (2026-12-30): 237 of 237 checks passed on one load, the check of the inputs among them (`results/2026-12-30_2-cpu.log`, sources 6aef9431). It stopped once as well, for the same kind of old list.

The runs of version 1.2 (2026-12-27):

1. `results/2026-12-27-full.log`: all 66 tests in one run, **202 of 202 checks passed**. Its `LibPid` still had one fault, found by reading while the run
   was on: two of the three copies of the integral written with no number in one write made the block drop the good third.
2. `results/2026-12-27-repaired.log`: `LibPid` repaired, the other blocks unchanged. All tests that use `LibPid` and the demo plant again, 39 tests,
   **112 of 112 checks passed**. Test P12 shows the fault: on the block before the repair 27 of 27 cases are wrong, up to 100 % of output
   (`results/2026-12-27-p12-before.log`), after it none (worst 0.036 %).

3. `results/2026-12-27-trkon.log`: the demo plant with a changed `TrkOn` of LIC01 (see "Demo plant T01"), library unchanged. D1 to D5 and P02 again, D6 new,
   **16 of 16 checks passed**.

The Result column is written from `results/<test>.json` by `fill_results.py`: from the last run of each test. The HMI pages (stage 4)
were looked at in full with version 1.0 (2026-12-10; its runs: `results/2026-12-10-*.log`; made before the test transport checked which call an answer belongs to; all 56 tests in them ran again with that check in `results/2026-12-27-full.log` and `results/2026-12-30_2-cpu.log`). With version 1.3 they were built new (0 errors) and opened on 2026-12-31, simulated CPU, both overview screens: plant run, simulation of LT01 on and off, the wired lines of LT01 and the tracking of LIC01 (on with XV01 shut, off with it open); nothing else was clicked again. **With 2.0.0 no page has been opened.** Offline, `lib_numbers.py` and `lib_lessons.py` pass as well.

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
  OB). Each type measures its own sample time with `RUNTIME`, so any caller between 10 ms and 30 s works (on the simulated CPU 0.1 to 5 s, test L1; up to 1.3: 0.9 s).
- **Slow tasks: repaired in 2.0.0.** Up to 1.3 every block took an interval above 1.0 s between two calls as 0 s, without a message: in a task of 1 s or slower `LibTotal` counted nothing, `LibMotor` never reported a missing feedback, `LibAnalog` no broken wire, and
  `LibPid` was a P controller only. Now they count it, see "What 2.0.0 changes"; rows of both versions: `results/2027-01-02-offline-time-rows.log`.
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
| `FailPos`, `TravTime` | par | 0 (fail closed), 15 s | `TravTime` below 0.1 s: 0.1 s and `ParLim`; below 0.95 x the block's own step: `ParLim` |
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

**What one write into a copy of the integral does: nothing within 0.5 % of output, and how that is measured.** Tests P11 and P12 write into one of two equal controllers and compare them. In some runs single cases were further off, up to 0.81 %, in every version: with the rig called in every scan 1 of 450 cases in 1.3, 2 and 1 of 450 in two builds of 2.0.0, other cases each time (`results/2027-01-01-vote-rig-and-stops.log`); in the suite in one run, two cases, 0.70 % the worse one (`results/2027-01-01_5-cpu-2.0.0.log`).
That is the rig, not the block: the two controllers are called one after the other and each measures its own time. When the PC under the simulator stops for half a millisecond between the two (10 ms of the CPU's time at scale 20), they count different times while the D part falls fast. Shown on the CPU with NO write and such a stop made on purpose: 5, 10 and 20 ms gave 0.36, 0.73 and 1.46 % (median of the runs, the state in which the output leaves its limit), without a stop 0.01 % (same log).
Since then a case above 0.5 % is run again, if the times the two controllers measured themselves explain it, at most three times for EACH case ("at most 3" in the log line stands beside the number for the whole test, and means each case); the limit is as before, and the test says how many were run again: none in the run that counts. A case they do not explain is a fault. Two blocks with a fault built in still fail it (offline, same log; not tried on the CPU).

**`LibAnalog` passes on the middle one of the last three good readings, always (new in 1.3)**, also with `FiltT` 0; the filter runs behind it. One wrong reading does not come out of the block, except in the first two good readings after a CPU start, which are passed on as they are.
**Behind a sensor fault: two faults of 1.3, repaired in 2.0.0.** Up to 1.3 `Bad` went in the SECOND good call when the block was called at intervals of `BadDly` or longer, and with `BadDly` 0 at every interval.
1. After a CPU start into a fault a wrong reading in that call stood in `Pv` with `Bad` FALSE for one call (80 instead of 50 %), and `LibPid` began from it (offline; `results/2027-01-01-offline-start-into-fault.log`).
2. In the run two of the middle one's three values were from before the fault. Had the process moved meanwhile, one wrong reading in the first two good calls brought the OLD value out with `Bad` FALSE (`results/2027-01-01-offline-fault-while-moving.log`). With `FiltT` above 0 the filter went on from the old value in any case, up to 15.9 EU off with right readings.

Now a fault ends in ONE way: `Bad` goes when the signal has been good for `BadDly`, counted from the FIRST good reading behind the fault, AND three good readings have come since the last bad one (`BadDly` 0.5 s in calls of 0.1 s: with the sixth good reading). In that call the filter begins anew at the middle one of these three. Nothing from before the fault and no single reading enters it. While `Bad` is TRUE `Pv` shows the last value that was shown as good (`SubstMode` 0), or `SubstVal` (`SubstMode` 1).
The block keeps a mark of its own, in two copies, that it still waits for this. So `Sim` switched on or off in the fault, or `Bad` written FALSE by a client, does not bring the old value out as good either.
Offline: 1.3 and 2.0.0 through the same rows in `results/2027-01-02-offline-release-rows.log`; 2 688 closed loops without an old value in `results/2027-01-02-offline-stale-value.log`. On the simulated CPU: tests L2, L5 and L7. **What it costs: "What 2.0.0 changes".**
After a pause in the calls the three are kept and the filter goes on from the value it held, as in 1.2.

**The start of `LibPid` takes the middle one of three values of `Pv` (new in 1.3).** In the call in which it takes over (first call, tracking ends, Man to
Auto or Cas) the integral is set so that `Out` does not jump. Up to 1.2 that rested on ONE sample: 10 K wrong in exactly that call, the output
was more than 5 % off for 40 to 42 minutes and the temperature up to 3.9 K off (offline, simple heating model, 20 %/K, `Ti` 400 s). Now the integral is set from the middle one of the last three
good values. In Man and while tracking they are there already; after a CPU start, a pause outside Auto or a change of the source the block holds or tracks until it has them, two calls at most.

**After a fault `LibPid` does not wait: it begins at once, from the output as it stands (held, or `SafeOut`), without a jump. New in 2.0.0: what the P part MISSED during the fault then comes in little by little.** That is `Kp` x (error now - error when the fault came), cut to between 0 and `Kp` x error now, so it never pushes away from the set value.
It comes in through the integral with a time constant of `Ti` / 10, not below 5 s and not above 10 s. Until 1.3 nothing came in, and only the integral brought the process back (behind `LibAnalog` the old filter value hid that, by showing the whole movement late as if it were new).
- **A second fault while it comes in:** the rest that had not come in yet is carried over. Behind the second fault it comes in together with what was missed in that one, with a new fade, cut as above. Example, arithmetic of the rule and not a measurement (`Kp` 2, `Ti` 60 s, the second fault 0.3 s behind the release, error 3 before the first fault and 10 behind it): 14.0 % were missed, 13.3 % are left when the second fault comes, and behind it 13.3 % come in.
- **A pause in the calls during the fault** (an interval above 3.5 usual steps) changes nothing: the error from when the fault came is kept. In the call behind the pause the output stays as it is while the signal is still bad; `LibAnalog` in front collects three new readings, the D part stands still for two good calls.
- **Nothing comes in** after a CPU start into the fault, after Man or tracking in it, and when `PvAlt` changes in it: there is no error to compare with.
- **Man or tracking while it comes in drops the rest**: what had not come in yet never does.
- **It comes in also while the output is at its limit, and with `Ti` 0.** The stop of the integral at a limit (anti-windup) does not hold for this part: behind a fault the integral can go further past the limit, by at most the missed part.

**A `LibPid` with no `LibAnalog` in front has no protection against one wrong first reading after a fault:** the output still moves by `Kp` x its error in the next call, as in 1.3, but now comes back: 10 EU wrong at `Kp` 2 leaves about 1 % after 10 s, in 1.3 20 % (P13). If the last value before the fault AND the first one after it are wrong by the same amount, 7.4 % are left after 10 s (1.3: 20 %; 1.2: none, the errors cancelled).
Behind `LibAnalog` of 2.0.0 one wrong reading in the first two good calls does not reach it. Waiting in `LibPid` as well was tried and cost more: at calls of 1 s the deviation after a fault added up to 16 to 17 % more than in 1.2.

**What 1.3 costs a loop, against 1.2** (numbers of 2026-12-30 for version 1.3, not run again for 2.0.0, no record shipped; offline, 540 cases, `Kp` 2, two simple processes; no case with a right reading is worse except these):
- **Every value is one call late, and `Bad` goes FALSE one call later.**
- **A true step of the measurement in the very call of Man to Auto, or in which tracking ends, arrives one call late, as a bump**: 10 % of span gives 20 % of output at `Kp` 2.
- **Calls of 1 s, after a CPU start: up to 1.4 EU more peak and 4 % more deviation added up, because the block waits for three values.** At calls of 0.1 s nothing measurable. What the wait buys, from the same cases:
  the very first reading after the start 40 % of span wrong moved the output of 1.2 by 68 to 80 % (reading too high) and by 8 to 22 % (too low, and the deviation added up to 4250 to 4656 instead of about 2000 to 2300, peak 25 to 50 EU
  instead of 15 to 28); in 1.3 by 0 % (too high) and at most 2 % (too low).
- **Calls of 0.9 or 1 s, a reading 40 % of span too LOW in the SECOND call after a CPU start: up to 2.9 EU more peak than 1.2** (27.6 instead of 24.8 EU, an integrating process, 6 cases, offline). The false move of the output in 1.2, 30 to 84 %, happened to push the right way there; the same reading too high: up to 0.5 EU more.
- **One wrong first reading on the other side than the value has moved meanwhile** (1.3: after a fault or a pause in Auto; 2.0.0: after a pause only): the controller begins from the value of before, one call long. The output is then off by `Kp` x what the value moved, 10 % for a
  move of 5 at `Kp` 2 with `FiltT` 0; 1.2 is off by `Kp` x the error of the reading: 30 % (P14).

One reading 40 % of span wrong, near the moment the controller begins, 396 cases with each sign (the same, no record shipped): deviation from the set value, added up over all cases, against the same block without the wrong reading:

| | 1.2 | 1.3 |
|---|---|---|
| reading too high | -13872 | -1085 |
| reading too low | +91451 | +19356 |

In 49 cases the wrong reading HELPED version 1.2 by 10 % or more, because it pushed the loop the way it had to go. That was chance: in each of the 49 the same reading with the other sign cost it at least half as much.

**An output held through a sensor fault (`BadAct` 0) is the middle one of the last three outputs**, and `LibAnalog` holds its filter, which has seen only middle values. A sensor
that fails often gives a wild value just before it is reported bad; up to 1.2 the output of that one call was held for the whole outage (from 45 to 0 %, the temperature
up to 2.9 K off after 600 s). `BadAct` 1 with a `SafeOut` avoids the hold.

**A `LibPid` that was not called and is not in Auto or Cas forgets its old values.** After a pause (an interval above 3.5 usual steps, see "What 2.0.0 changes") the three values are collected anew before it begins. In Auto or Cas it goes on at once with `Pv` as it is; `LibAnalog` in front keeps one wrong reading out of that (P14 on the simulated CPU, one wrong first reading behind a pause: output at most 0.001 % off, 1.2 without a filter 30 %; `results/2027-01-01_6-cpu-2.0.0.log`).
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

## What 2.0.0 changes

> **Before you move a plant from 1.3: behind a sensor fault the loop behaves differently.** All numbers: this library, offline, span 0 to 100 EU, closed loops, `Ti` 60 to 300 s and a fault of 30 s unless said otherwise, each against 1.3 in the SAME loop. "Worse" = the distance from the set value, added up over 300 s, is more than 5 % and 5 EU s larger.
>
> **What you get.** No value from before the fault and no single wrong reading is shown as good. Set value kept: the mean sum is lower than in 1.3 in all four cases (held or safe value, load stays or gone): 1112 / 267 / 1606 / 1612 against 1326 / 307 / 2015 / 2013 EU s. The output steps in one call by at most 13.1 % more than that of a plain PID law, in 1.3 by up to 67 %; with the set value changed during the fault by up to 19.3 % (1.3: 66 %), after a long fault and behind a wrong reading more, see (e) and (g).
>
> **What each number below covers, and what it does not.** All lines: offline, a self-regulating and an integrating process, load 15 % up and down, `SafeOut` 30 (in (h) also 0 and 100), `BadDly` 0.5 s, `Kp` 1 to 4, `Td` 0 and 10. Records: `results/2027-01-02-offline-price.log`, for (j) `results/2027-01-02-offline-man-and-tracking.log`, made on the sources shipped here. **NOT MEASURED on this library, so a larger price than the one named can be there:**
> - `SafeOut` 0 and 100 (but in (h));
> - the set value moved or changed in a fault of 2 or 300 s, or with `Ti` below 60 s;
> - `FiltT` 10 s with `Ti` below 60 s;
> - **a second fault** before the first one is worked off, see (d);
> - **two wrong readings in a row**, see (f);
> - a `BadDly` other than 0.5 s, and one that is too short for the time the readings are wrong;
> - closed loops in tasks of 2 and 5 s against 1.3 (only the largest step of `LibPid` alone, see "Long calls");
> - `Kp` above 4, a `Td` other than 0 and 10, other processes, a real plant.
>
> Where a build of the same rule for another system has been measured further, its number stands beside, marked with its name: CODESYS = `examples/devlib/results-price.txt` in the repository codesys-v3-skill, against ITS version before (2.2.0); PLCnext = `examples/devlib/results/l5false.txt` in the repository plcnext-engineer-skill, its version 2.1.0 against its 2.0.0. They are not numbers of this library.
>
> **Where it is WORSE than 1.3** (no other grid named: faults of 30 s, `Ti` 60, 120, 300, `Td` 0 and 10, `FiltT` 0, 2 and 10 s, calls of 0.1 and 1 s; a loop in words is that of the largest sum, the largest peak can be in another one):
> - **(a) Output held, load gone together with the fault:** slower in 190 of 288 loops, by up to 296 EU s (791 against 495); the peak is at most 0.20 EU higher. Worst loop: calls of 1 s, integrating, `Kp` 1, `Ti` 300, `Td` 10, `FiltT` 2, load +15. With noise on the reading up to 334 EU s and 0.50 EU. After a fault of 2 s in 116 of 288, by up to 71 EU s.
> - **(b) A `SafeOut` that happens to be near what the load needs:** slower in 80 of 144 loops, by up to 396 EU s (934 against 538), peak up to 2.67 EU higher. 1.3 went the right way there by accident. Worst loop: calls of 0.1 s, integrating, `Kp` 1, `Ti` 300, `Td` 0, `FiltT` 2, load +15 from before the fault; with the load gone up to 395 EU s. With noise the peak is up to 2.87 EU higher.
> - **(c) Set value moved to where the process is, during the fault:** about as slow as a plain PID law where the load stays and with the safe value: worse in 170, 148 and 142 of 288 loops, by up to 4024 EU s (6581 against 2557), peak up to 15.75 EU higher (safe value, calls of 0.1 s, integrating, `Kp` 1, `Ti` 300, `Td` 10, `FiltT` 10, load -15 stays); with the load gone by up to 3845 EU s (3945 against 101, the same loop in calls of 1 s). CODESYS, `SafeOut` 0, 30 and 100: up to 4133, peak up to 18.5. Set value changed to another value, output held, load stays: worse in 69 of 288, by up to 1796 EU s, peak up to 7.69 EU higher (integrating, `Kp` 1, `Ti` 300, `Td` 0, `FiltT` 10, load +15 from the middle of the fault); load gone: in 5, by up to 207. With the safe value in none at `SafeOut` 30; CODESYS with `SafeOut` 100: up to 1841.
> - **(d) A second fault right behind the first: NOT MEASURED on this library.** An EARLIER form of the rule, which is not the one shipped (fingerprint 25c7886b; no upper limit of 10 s for the time in which the missed part comes in, the error when the fault came kept in another way, `LibAnalog` without its own mark that it waits), was worse than 1.3 there: a second fault of 10 s, 1, 3 or 10 s behind the release, output held, load stays: in up to 40 of 96 loops, by up to 1487 EU s, peak up to 6.62 EU higher. All its rows and what differs: `results/2027-01-01-offline-second-fault-EARLIER-FORM.log`. Take it as a warning, not as the price of 2.0.0.
> - **(e) A long fault (300 s), calls of 1 s:** the output steps by up to 31 % more than that of a plain law (1.3: 50 to 70 %). Slower than 1.3 in 162 of 288 loops by up to 893 EU s (held, load gone: 1 s, integrating, `Kp` 1, `Ti` 300, `Td` 10, `FiltT` 10, load -15) and in 50 by up to 1116 EU s (safe value, load stays: 1 s, integrating, `Kp` 2, `Ti` 120, `Td` 10, `FiltT` 10, load +15 from the middle of the fault); peak up to 1.99 EU higher. Set value kept only.
> - **(f) TWO wrong readings in a row right behind the fault are not covered**, in no version. **Not run on this library.** CODESYS, offline, the first two readings 30 % off, `Ti` 5 to 300, `Kp` 1 to 4, calls of 1 s: the output steps by up to 98.3 % more than that of a plain law with `FiltT` 0 (its version before the same 98.3) and with `FiltT` 2 s by up to 49.6 % (`Td` 0) and 76.2 % (`Td` 10); and the loop comes back slower, by up to 2195 % s with `FiltT` 0 (3530 against 1335: 1 s, self-regulating, `SafeOut` 0, load +15 gone, `Kp` 2, `Ti` 300, `Td` 10), for the version before had thrown the output open, which happened to be the way back. **The largest price, PLCnext:** 2381 against 67 % s in its version before, the process up to 18.25 % away from the set value against 0.42 % (plain law 0.70): integrating, `SafeOut` 30, calls of 1 s, `Kp` 2, `Ti` 10, `FiltT` 10, `BadDly` 0.5, both readings 30 % too low. Cause: the filter begins at the wrong middle value and holds it for the length of `FiltT`, and the controller integrates that false error. In calls of 0.1 s with `BadDly` 0.5 s two wrong readings do not come out of `LibAnalog`. The cover is `BadDly`: the time from the END of the fault to the last wrong reading, plus three calls. **A `BadDly` that is too short for that does harm:** it moves the release to where the readings are wrong. Both as measured with the CODESYS build, not run here: three placements of the wrong readings; with one call more than the last wrong reading a little is left, with two nothing. Readings wrong in good calls 3 and 4, calls of 1 s: 1236 % s away from the loop with right readings with `BadDly` 0.5 s, 2601 with `BadDly` 3 s.
> - **(g) One wrong reading behind the fault with a D part** (`Td` 10 s, safe value): the output steps by up to 25 % more than that of a plain law with right readings (1.3: 70 %), without D by 13 %. Output held, load gone: worse in 274 of 432 loops, by up to 120 EU s; safe value: by up to 171 EU s, peak up to 2.93 EU higher. Reading 30 % off, in the release call or one beside it.
> - **(h) A short integral time, `Ti` below 50 s:** the missed part needs 5 s at least, so more loops come back slower than in 1.3: with `FiltT` 2 s 412 of 768 in calls of 0.1 s and 276 of 768 in calls of 1 s, by up to 301 EU s; the mean is 4 % above 1.3 in calls of 0.1 s and 6 % below it in calls of 1 s (`Ti` 5 to 60). Peak up to 4.56 EU higher (`FiltT` 2 s, calls of 0.1 s). Without a filter 80 and 60 of 768, by up to 94 EU s. `Ti` 5, 10, 20, 60, output held and `SafeOut` 0, 30, 100, `FiltT` 0 and 2, set value kept. With `Ti` 5 it comes in as slowly as the integral itself.
> - **(i) A pause in the calls during the fault, set value changed in it, output held, load stays:** up to 1759 EU s slower, peak up to 7.52 EU higher (pause of 60 s in which the fault also ends, calls of 0.1 s, integrating, `Kp` 1, `Ti` 300, load +15), in up to 7 of 24 loops of a group. With a pause of 5 s up to 1706 EU s and 4.42 EU, of 600 s up to 1486 EU s. Set value kept, pause of 600 s: up to 781 EU s slower with the safe value and the load staying (4 of 24) and up to 568 with the output held and the load gone (14 of 24). Pauses of 5, 60 and 600 s, `FiltT` 2, `Td` 0.
> - **(j) The fault falls into Man or tracking, and the controller begins after it, `FiltT` 2 s** (faults in Man and while tracking, 72 loops each, calls of 0.1, 0.5 and 1 s, the same numbers in both)**:** worse in 38 of 72 loops, by up to 216 EU s (2512 against 2296, plain law 2473), peak up to 0.95 EU higher (3.77 against 2.81, `Kp` 4, `Ti` 60). The worst loop of the sum: calls of 1 s, self-regulating process (60 s), `Kp` 1, `Ti` 300, `Td` 10, load +15 % that came shortly before the fault ended. Cause: in 1.3 the filter still ran from the old value to the new one after the controller had begun, and P and D answered that movement as if the process moved; in 2.0.0 `Pv` is right at once, and nothing was missed in Man. Without a filter and with `LibPid` alone no loop is worse.
>
> **Where the output still steps further than in 1.3** (by more than 1 %, in the same loop, `Ti` 5 to 60 s): without a filter (`FiltT` 0) in 180 of 768 loops in calls of 0.1 s and 559 of 768 in calls of 1 s; with `FiltT` 2 s in none and in 13, all with `Ti` 5. `Ti` above 60 s was not counted here; CODESYS, `Ti` 60 to 300, faults of 2, 30 and 300 s, `FiltT` 0, calls of 1 s: in 1900 of 3500 loops, by up to 30.7 %. Tasks of 2 and 5 s: see "Long calls".

**`Ti` 0 (a P-only controller).** Nothing but the missed P action can bring the output back there: up to 1.3 a fault shifted it for good. 2.0.0 brings it back only as far as the cut lets it. By the rule (arithmetic), `Kp` 2, output held: error 4 EU when the fault comes and 9 behind it: the missing 10 % come in. Error 9 before and 4 behind: nothing comes in, and the output stays 10 % higher than a plain P controller would have it, until the next Man to Auto or `OpOut`.

**Long calls.** The largest step of the output in one call above that of a plain law, offline, faults of 30 and 300 s, `Kp` up to 4 (a step of 70 % is from `SafeOut` 30 to the limit; `LibPid` alone with right readings; `results/2027-01-02-offline-long-calls.log`):

| Calls every | `Ti` 60 to 300 s | `Ti` 5 s |
|---|---|---|
| 0.1 s | 3.6 % | 8 % |
| 1 s | 34 % | 70 % |
| 2 s | 63 % | 70 % |
| 5 and 20 s | 70 % | 70 % |

With `Ti` 5 s a large step is there without the missed part as well (measured with the part taken out: 40 % in calls of 1 s, 70 % in calls of 2 s and longer): one call of the integral is that large with so short a `Ti`. With `Ti` 60 s and more it is the missed part that makes the step (without it 3 % at 1 s, 7 % at 2 s, 17 % at 5 s). So: a task of 1 s or faster for a controller with a safe value.

**One state steps further with the 5 s than it did with a shorter time, 47 against 38 %** (1.3: 70 %): one wrong reading in good call 3, `FiltT` 0, `Td` 10, `Ti` 20, `Kp` 4, calls of 1 s, safe value. The step is in good call 5: 28 % from the D part, which starts again there after standing still, 5.6 % from P and 13.4 % from the integral with the missed part. With the shorter time the parts make 53 %, but the output limit cuts them (`results/2027-01-02-offline-price.log`).

- **The blocks may be called every 0.01 to 30 s.** Until 1.3 every interval above 1.0 s counted as 0 s. The first call after a start counts 0 s, the second at most 1 s.
- **A pause** is an interval above 3.5 usual steps (never one up to 0.05 s, always one above 30 s). It counts at most the usual step or 1 s, whichever is longer: times run late over a pause, never early. The usual step is the shorter one of the last two, so a task that gets slower is a pause in two calls.
- **`Bad` goes only with three good readings since the last bad one**, in the run as after a CPU start, also with `BadDly` 0, and the filter begins anew behind a fault.
- **`ParLim` comes in a slow task: a new alarm on a plant that never had a fault.** `LibMotor` and `LibMotorVsd` set it when `FbTime`, `FbLoss` or `StartWin` is below 0.95 times the block's own step, `LibValve` with `TravTime`: such a time cannot be kept. Up to 1.3 the limit was 0.1 s in every task. `FbLoss` is 1 s as delivered, so a `LibMotor` with its defaults shows `ParLim` in a task slower than 1.05 s. Set `FbLoss` to two steps or more. Offline, 1 s in tasks of 0.1, 0.5, 1 and 2 s: only in that of 2 s (`results/2027-01-02-offline-single-blocks.log`, rows PL).
- **`FiltT` is at most 60 s** (above it `ParLim`), and after a CPU start `Pv` is the plain mean until `FiltT` is over.
- **The D part of `LibPid` stands still for two good calls after a fault and after a pause.** One number written by a client into `pvOld` or `dFilt` no longer moves the output.
- **It takes more time in the CPU: 17 % more than 1.3, and that is above the 15 % set as a limit before the measurement.** One call of all seven blocks, simulated CPU, mean over 200 calls in each cycle, three rounds in turn, 1.3 / 2.0.0: 67.6 / 82.2, 67.9 / 78.4, 68.2 / 77.8 us (+21.6, +15.4, +14.0 %). Each block by itself, 1.3 / 2.0.0, us, mean of three rounds: `LibMotor` 10.1 / 11.4, `LibValve` 2.1 / 2.8, `LibAnalog` 8.5 / 10.9, `LibPid` 12.3 / 16.9, `LibTotal` 2.2 / 2.7, `LibMotorVsd` 13.1 / 14.5, `LibValvePos` 4.0 / 4.8. Of the 11.6 us more, 4.6 are in `LibPid` (the memories of the missed P action are kept three times, checked and voted in every call), 2.4 in `LibAnalog`, and 0.5 to 1.4 in each of the others, which got the new count of the time. While the missed part comes in, `LibPid` takes 0.6 us more. The simulator runs on a PC: take the ratio, not the microseconds. Logs and load program: `results/2027-01-01-cpu-time.log`.
- Delays count from the first call that sees the cause: `BadDly`, `FbLoss` and the stop delay up to one call later than in 1.3.

**The same by rows**, offline, 288 loops in each (`results/2027-01-02-offline-price.log` has every row with its loop, also faults of 2 and 300 s, one wrong reading and noise). `Kp` / `Ti` 2 / 120, 4 / 60, 1 / 300, `Td` 0 and 10, `FiltT` 0, 2 and 10 s, calls of 0.1 and 1 s, a self-regulating and an integrating process, load +-15 %:

| Set value | While bad | Load | Mean sum, EU s: 2.0.0 / 1.3 / plain law | Worse than 1.3 | Most, EU s | Peak, most, EU |
|---|---|---|---|---|---|---|
| kept | held | stays | 1112 / 1326 / 1561 | 6 | +31 | +0.83 |
| kept | held | gone | 267 / 307 / 462 | 190 | +296 | +0.20 |
| kept | safe value | stays | 1606 / 2015 / 2620 | 58 | +396 | +2.67 |
| kept | safe value | gone | 1612 / 2013 / 2620 | 39 | +395 | +2.06 |
| to where the process is | held | stays | 848 / 596 / 810 | 170 | +1841 | +7.86 |
| to where the process is | held | gone | 258 / 569 / 292 | 2 | +33 | +0.14 |
| to where the process is | safe value | stays | 1246 / 851 / 1235 | 148 | +4024 | +15.75 |
| to where the process is | safe value | gone | 1242 / 980 / 1236 | 142 | +3845 | +15.27 |
| to 60 | held | stays | 1172 / 1660 / 1798 | 69 | +1796 | +7.69 |
| to 60 | held | gone | 672 / 1417 / 1444 | 5 | +207 | +0.34 |
| to 60 | safe value | stays | 2102 / 3435 / 4063 | 0 | none | +1.61 |
| to 60 | safe value | gone | 2061 / 3430 / 4063 | 0 | none | +1.36 |

**What a client can do with a write into the new memories.** ONE wrong number in `rest`, `rest2`, `rest3` or `e1`, `e2`, `e3` does nothing. TWO copies in one write win the vote (offline, `results/2027-01-02-offline-two-copies-written.log`):
- `rest` and `rest2`: it comes in through the integral, so the time constant does NOT limit how long it lasts; only `Ti` takes it out again. The output was more than 1 % off for 65 s at least, **with `Ti` 0 for good**, and the process up to 50 EU off.
- `e1` and `e2`, in a fault: what comes in behind it is at most `Kp` x the error, for 18 s at most.
- Two copies of the integral itself (`iAcc`, `iAcc2`) with a finite wrong number are as bad: off for good, as in 1.3.

**Known limits behind a fault:**
- **Noise**: the filter begins at ONE middle value. Process not moved, noise of 2 EU (standard deviation): `Pv` up to 2.8 EU off when `Bad` goes, in 1.3 0.3 to 0.7.
- **A signal that is bad in every third call never gets `Bad` FALSE again**; in every second call neither, as in 1.3; in every fourth `Bad` is FALSE in a quarter of the calls (`results/2027-01-02-offline-known-limits.log`).
- **Both copies of the mark that `LibAnalog` waits (`wait`, `wait2`) written FALSE in one write**: not covered, the old value can be shown as good.

**Not covered: `LibPid` alone, a CPU start into a fault, one wrong reading in the call in which the fault ends.** The D part stands still for two good calls there, where it happened to push back: 11 of 1 008 loops with one wrong reading are worse than 1.3 and than a plain law. The largest by its share: 58.5 against 34.9 % s (+68 %), with a peak of 2.56 against 1.98 % (0.1 s calls, integrating process, `Kp` 1, `Ti` 300, `Td` 10); the largest peak 6.14 against 5.32 %.
In 196 of the 1 008 the block is better and in nothing worse. Behind `LibAnalog` one wrong reading does not reach the controller. Record: `results/2027-01-02-offline-every-start.log`, rows C4.

One wrong reading behind a hang just under the edge of a pause (3.4 steps; 1 % wrong, `Kp` 1, `Td` 30) moves the output by 9.98 %, without a hang by 10.68 %. This is another measure than the one the CODESYS library gives for the same edge. Numbers written by a client into nine memories of `LibPid` while `Pv` moves were tried before every seventh statement
of a call, not every one: the output moves at most 0.43 %, in 1.3 61 %. Record of both: `results/2027-01-02-offline-single-blocks.log`, rows C7 and D4p.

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
- **P13** looks at the output 10 s after the start. Its wanted numbers are those of the form as it is now. Not every row can fail on a fault of the blocks: nothing wrong at all (row 0), a pause in Auto (row 11) and a moving value (row 13) are controls that only show a gross fault, and `Sim` switched off (row 15)
  fails by 20 % when `PvAlt` is not connected. **Changed on purpose for 2.0.0** (the missed P action comes in): "bad 2 s, value moved" 6.32 / 6.13 / 6.13 % alone / behind `LibAnalog` / with a filter (before 0), "first good one wrong" -1.04 / 6.13 / 6.13 (before -20 / 0 / 0), "wrong before and after bad" -7.36 alone (before -20). Changed once more after a run with one failed row (`results/2027-01-01_4-cpu-2.0.0.log`): the rig reads after 100 calls, which took 10.1 to 10.5 s, while the part was still coming in; it now measures the seconds and the wanted number is that of this time, limit +-0.3 as before. Offline, 1.3 and a form without the missed part fail these three rows by the new rule as by the old one (`results/2027-01-02-offline-start-rows-other-forms.log`). A form whose fade begins at 1 s in place of 5 s passes P13, for its `Ti` is 1200 s; test L6 (`Ti` 0) catches that one.
- **P14** looks at the output in EVERY call after a pause in Auto, a bad signal and a CPU start, called every 0.1 s and every 0.9 s, beside version 1.2 in the same CPU (`src/24_rig_lib12.scl`, for this test only) and beside 1.2 without the wrong reading. The limits
  were fixed before its first run on a CPU: not more than 0.5 % outside the band between the reference of this call and of the call before; never more than 1.2 is; at most `Kp` x the move (10.5 %) for the two prices above. **Changed on purpose for 2.0.0:** behind a fault, without a filter, 6.25 % (calls of 0.1 s) and 9.19 % (0.9 s), +-0.3, where at most 0.5 was wanted: that is the missed P action. With `FiltT` 2 s the limit behind a fault is only an upper one (10.5 %, seen 3.1 and 5.0): that arm does NOT check that the missed part comes in, a block without it would pass there. The arm without a filter checks it, and P13 and L6.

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
| `LibPid` `pvOld` (last measured value, for the D part), `dFilt` (the D part) | One of the three copies wrong: nothing (up to 1.3 ONE write of a wrong number near the span held the output at a limit for seconds, `Td` above 0). Two or three copies written with the same number win | one copy, 5 and 95, `Td` 10 and 30: on the simulated CPU 0 calls at a limit, version 1.2 beside it up to 107 (test L3). Two copies: by reading |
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
   in name order, a block must come before its callers. The types carry `VERSION : 2.0`; a later version adds pins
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
| M1 | Man start, feedback blocked; RunFb lost | code 1 at 5 s +-0.5, code 3 at 1 s +-0.2; reset: off | PASS (4 of 4): no feedback: FaultCode 1 after 5.066 s from the start (5 +-0.5, + 1 cycle), Out off; reset: fault cleared, stays off (Man command dropped); running after 1.3 s; RunFb lost: FaultCode 3 after 1.114 s (1 +-0.2, + 1 cycle); reset: stays off |
| M2 | Auto; PrcIlk2 0, 0.5 s later SafIlk1 0 | off in 1 cycle, FirstOut 6; no start before reset | PASS (3 of 3): running after 1 s; off 0 s after PrcIlk2 (1 cycle), FirstOut 6 (6), Tripped; healed: no start before reset, still Tripped, FirstOut kept; reset in Auto: runs again after 1 s (reset = restart decision), FirstOut 0 |
| M3 | Auto -> Man stop -> Local start -> PrcIlk1 0 -> SafIlk1 0 | Local runs on PrcIlk1 0; SafIlk1 stops | PASS (5 of 5): Auto -> Man keeps the run state, Status bit 3 (manual): 9; Local start: running after 1.2 s, Mode 3; Local runs on with PrcIlk1 0; SafIlk1 0 stops it in Local: Tripped, FirstOut 1 (1); reset in Local: no start |
| M4 | `StartWin` 120 s, `MaxStarts` 6, 7 starts within 60 s | 7th refused, `StartInh`, wait + age of the 1st = 120 +-0.5; accepted at 120 s | PASS (3 of 3): six starts done, StartInh True, Status bit 8; 7th refused 41.5 s after the 1st start (within 60): off, wait shown 77.457 s, first start 42.5 s ago (sum 120 +-0.5); accepted 120.3 s after the 1st start (120 .. 121.5) |
| M5 | since-service 3999.95 h, run 4 min | MaintDue; OpSvcDone resets since-service only | PASS (3 of 3): since-service 3999.95 h, not due; after 4 min: since-service 4000.019 h, MaintDue, Status bit 7; service done: since-service 0 h / 0 starts; totals kept: 0.035 -> 0.104 h (+0.069 as since-service, at least 0.0667), starts 5 -> 6 |
| M6 | `MaxStarts` 20 (P01 size), `StartWin` 300 s, 21 starts; then `MaxStarts` 0, -1, 40 | 21st refused, wait + age of the oldest = 300 +-0.5; accepted at 300 s; 0 = no limit; -1 and 40 limited with `ParLim`, bit 10 | PASS (7 of 7): 20 starts in 127 s, StartInh True; 21st refused: off, wait 163.837 s + age of the oldest of the 20 136.2 s = 300 (300 +-0.5); accepted 300.5 s after the oldest start (300 .. 301.5); MaxStarts 0 with 21 starts in the window: StartInh False, a start accepted (0 s), ParLim False; MaxStarts -1: taken as 0 (StartInh False) and shown: ParLim, Status 1032 bit 10; MaxStarts 40 (above the history of 32): taken as 32, the 22 starts in the window do not hold it (StartInh False), shown: ParLim, Status bit 10; MaxStarts 0: ParLim gone |
| M7 | Man: feedback stuck on, stop; then overload relay while running; a new fault acknowledged through `AckIn` | code 2 at `FbTime` 5 s +-0.5 after the stop; code 4 in 1 cycle; reset refused while the cause stays; `AckIn` acknowledges and is cleared, `AckCtl` 0 -> 16#FFFF | PASS (7 of 7): feedback stuck after the stop: FaultCode 2 (2) 5.166 s after the stop (FbTime 5 +-0.5, + 1 cycle), Out off; reset with the feedback still there: fault stays; feedback gone, reset: cleared, off; overload relay: FaultCode 4 (4) 0.097 s after it opened (at once: 1 cycle), Out off; reset with the relay still open: fault stays; relay closed, reset: cleared, Man: stays off; new fault: Status bit 6 True, AckCtl 0 (0); AckIn bit 2 written: bit 6 cleared, AckIn 0 (0), AckCtl 65535 (65535), the fault stays |
| M8 | `Perm2` 0 in Man and Auto, then 0 while running; Local: `LocStop`; start limit 2 per 60 s on local starts | no start; runs on; off within 0.3 s and stays off; 3rd local start refused, `StartInh` | PASS (5 of 5): Man, Perm2 0: OpStart refused; Auto, AutoCmd 1, Perm2 0: no start; Perm2 1: starts (1.1 s); Perm2 0 while running: runs on, FirstOut 0 (0); Local start (1.2 s); LocStop pressed: Out False (off within 0.3 s), released: stays off; start limit 2 per 60 s in Local: 2nd start True, 3rd refused (Out False), StartInh, wait 45.829 s |
| M9 | Local, `LocStart` held through a trip and its reset; `ResetIn` held while the cause stays, then healthy | no start without a new edge; `ResetIn` resets on its rising edge only | PASS (6 of 6): Local start (1.2 s), SafIlk1 0: Tripped, off; LocStart still held; reset with LocStart held: trip cleared, stays off (no edge); released and pressed again: starts (0 s); stopped motor, SafIlk2 0: Tripped, FirstOut 2 (2, recorded while stopped); ResetIn pressed while SafIlk2 is still 0: stays Tripped; SafIlk2 healthy, ResetIn still held: stays Tripped (edge only); ResetIn released and pressed: trip cleared, FirstOut 0, Man: no start |
| V1 | Auto open, ZSO stuck 0 | code 1 at 15 s +-1, fail position | PASS (3 of 3): FaultCode 1 after 15.093 s (15 +-1), Out to fail position (de-energised); closed 7.7 s later; reset at the fail position: cleared |
| V2 | Man open, Ilk2 0, then 1 | fail position in 1 cycle, FirstOut 2, waits for OpOpen | PASS (3 of 3): opened after 7.7 s; Ilk2 0: Out to fail position 0 s later (1 cycle), FirstOut 2 (2); Ilk2 1: stays closed (Man waits for the operator); OpOpen: opened after 7.5 s, FirstOut 0 |
| V3 | both limits; reached limit lost | code 3 at 1 s, code 4 at 2 s (each + 1 cycle, rig stopwatch) | PASS (4 of 4): both limits: FaultCode 3 (3) 1.112 s after both made (1 s, + 1 cycle); reset with both still made: stays; cause gone (closed limit back), reset: cleared; open limit lost uncommanded: FaultCode 4 (4) 2.129 s after it was lost (2 s, + 1 cycle) |
| V4 | Auto close with `ZSC` never made | code 2 at 15 s +-1, reset refused without the closed limit | PASS (3 of 3): FaultCode 2 (2) 15 s after the close command (15 +-1), Out at fail position; reset without the closed limit: fault stays; closed limit back, ResetIn rising edge: cleared, acknowledged (Status bit 6 off) |
| V5 | `FailPos` 1: Auto closed, `Ilk1` 0, healed; `TravTime` 0.05 | energised while closed, opens de-energised, `FirstOut` 1; closes again; `TravTime` 0.05 limited to 0.1 s, `ParLim`, bit 10 | PASS (4 of 4): fail open, Auto closed: solenoid energised (Out True), Closed; Ilk1 0: de-energised (False) and opens to its fail position after 6.8 s, FirstOut 1 (1); healed: Auto closes again after 7.8 s, energised, FirstOut 0; TravTime 0.05 (below one cycle): taken as 0.1 s and shown: ParLim, Status 1024 bit 10 |
| A1 | Raw 4 / 12 / 20 mA; step | 0 / 50 / 100 +-0.1; 63 % at 2 s +-0.2 | PASS (2 of 2): scaling: 4 mA -> 0.002 12 mA -> 49.999 20 mA -> 99.999 (0 / 50 / 100 +-0.1); 63.2 % of the step after 2.027 s (2 +-0.2, + 1 cycle) |
| A2 | FiltT 0; 81, 79.5, 81, 79.5, 78.9 | no H at 4 s; H at 5 s; held; cleared | PASS (4 of 4): 81 % for 4 s: no H; dip to 79.5 restarted the delay: H 5.156 s after the second 81 % (5 +-0.2, + 1 cycle); 79.5 % (within the hysteresis): H held; 78.9 %: H cleared |
| A3 | 91 for 1.5 s; Supp, 91 for 3 s | no HH; HH without AlmHH | PASS (2 of 2): 91 % for 1.5 s (scale 1): no HH; suppressed, 91 % for 3 s: HH 1 after 2.13 s, AlmHH 0, Status bit 8 |
| A4 | Raw 3.0 mA | Bad at 0.5 s +-0.2, Pv held, AlmBad, no limit alarm | PASS (2 of 2): Bad after 0.504 s (0.5 +-0.2), Pv held 50 -> 50, AlmBad, no limit alarm; healed: good again after 1.2 s |
| A5 | `SubstMode` 1, `SubstVal` 10 with H set; wire break 10 s, healed; `RawHi` = `RawLo`; `LimH` > `LimHH` | `Pv` 10, H held, no L (delays stop while bad); measured again; `Pv` = `EuLo` and `ParLim`; `ParLim` | PASS (5 of 5): bad, SubstMode 1: Pv 10 (10), H held (True), L False (no delay runs while bad, DlyHL 5 s over), AlmBad; healed: Pv 85 (85, measured), H still set, L 0; RawHi = RawLo: Pv 0 = EuLo (0), ParLim, Status bit 10; LimH 95 above LimHH 90: ParLim, Status bit 10; parameters back: ParLim gone |
| P1 | LIC01 Auto, LT01 wire break, healed (in D4) | SafeOut within 1 s; resumes, step < 0.5 % | PASS (2 of 2): P01 off (FirstOut 6, 6), LIC01 forced, Out 0 % = SafeOut 0.609 s after the break (<= 1); healed: LIC01 Auto again from the forced output (not Forced), largest step 0.075 % (< 0.5), P01 running |
| P2 | Man 40 %, Pv 10 off -> Auto -> Man | step < 0.5 % both ways | PASS (2 of 2): Man -> Auto: largest step 0.018 % (< 0.5), Out 40.658; Auto -> Man: largest step 0.017 %, OpOut takes Out 44.458 |
| P3 | at OutHi 300 s, then reversed | leaves within 5 s; I frozen | PASS (2 of 2): at OutHi after 29.6 s, held 300 s: I 60.014 -> 60.014 (frozen), AtLim; reversed: leaves OutHi after 0 s (< 5) |
| P4 | OpSp 50 -> 70 | Sp 70 at 120 s +-6, no jump | PASS (1 of 1): Sp at 70 after 118.4 s (120 +-6), largest output step 0.065 % (no jump) |
| P5 | `Dir` 0 (reverse): Auto at `Pv` = `Sp`, then `Pv` +10 % | e -10, P step -20, I lowers further | PASS (1 of 1): reverse: e -10 (-10), Out 50 -> 29.68 (P step -20) -> 27.941 after 10 s (I lowers it further) |
| P6 | `Ti` 0, `Td` 0: `Pv` step 5 %; then `Td` 10 s | Out 60 and I fixed for 30 s; D on the PV kicks the output, back at 60 within 8 s | PASS (2 of 2): Ti 0, Td 0: Out 60 (60 = 50 + 2 x 5), highest 60, I 50 -> 50 (fixed) after 30 s; Td 10 s: D on the PV kicks the output to 100 (well above 60), back within 0.5 of 60 after 5 s (D filter Td / 10 = 1 s) |
| P7 | `Out` at `OutLo` 300 s by a fixed error, then reversed; `OutLo` 60 > `OutHi` 40 | leaves `OutLo` within 5 s, I frozen; Out 40, `ParLim`, bit 10 | PASS (3 of 3): at OutLo after 29.5 s, held 300 s: I 39.977 -> 39.977 (frozen), AtLim; reversed: leaves OutLo after 0 s (< 5); OutLo 60 above OutHi 40: Out 40 (40), ParLim, Status bit 10 |
| P8 | e 11 % in Auto (`DevLim` 10, `DevDly` 60 s); 9 %; dip restarts; Man | `AlmDev` at 60 s +-0.1 + 1 cycle; clears at 9 % (no deadband); restarted delay; none in Man; `OpReset` clears bit 6 | PASS (5 of 5): e 11 %: AlmDev 60.044 s after the PV change (60 +-0.1, + 1 cycle), Status bit 6; e 9 %: AlmDev cleared at once (no deadband, as the brief); OpReset: unacknowledged bit cleared (Status 0); a dip below DevLim restarts the delay: AlmDev 60.093 s after the last change (60); Man with e 11 % for 70 s: no AlmDev |
| P9 | `BadAct` 0: Auto, PV bad, healed | `Forced`, Status bit 2, `Mode` stays 2, output held; back to Auto without a jump | PASS (2 of 2): PvBad with BadAct 0: Mode 2 (2), Forced, Status bit 2, Out held 60.473 -> 60.464 -> 60.464; healed: Auto again from the held output, largest step 0.009 % (< 0.5) |
| P10 | `LawRig`: 32 cases beside the plain law; a jump 0.3 s before the integral is set, later one bad sample | never more than 0.5 % off the plain law | PASS (3 of 3): ran to the end: 32 cases (32), 32 jumps (32), 32 bad samples (32), 8 writes into the integral (8); after the jump: 0 cases wrong, worst 0 % (0.5); after one bad sample: 0 cases wrong, worst 0 % (0.5), case 30 |
| P11 | `VoteRig`: one write of no number, infinity, 1E13, 1E11, 0 into each copy of the integral and into the output | 75 cases, never more than 0.5 % off a twin without the write | PASS (3 of 3): ran to the end: 75 cases (75), 75 writes (75), of them 15 no number (15), 15 infinity (15); the output was at its limit at the write in 50 cases (50), free at the end in 75 (75); off the twin: 0 cases above 0.5 %, worst 0.128 % (case 45); output staying at its limit 0.043 %, free 0.128 %, at its limit and jump to a free one 0.057 %; run again because the two blocks had counted different times: 0 (at most 3) |
| P12 | `VoteRig`: two copies written with no number, infinity or 1E13 in one write | 27 cases, the same | PASS (3 of 3): ran to the end: 27 cases (27), 27 writes (27), of them 9 no number (9), 9 infinity (9); the output was at its limit at the write in 18 cases (18), free at the end in 27 (27); off the twin: 0 cases above 0.5 %, worst 0.032 % (case 22); output staying at its limit 0.024 %, free 0.013 %, at its limit and jump to a free one 0.032 %; run again because the two blocks had counted different times: 0 (at most 3) |
| P13 | `StartRig`: 16 ways to start, one value 10 too high and too low; `LibPid` alone, behind `LibAnalog`, with a filter | off the right twin 10 s after the start as worked out before the run, +-0.3 | PASS (17 of 17): ran to the end: last case 63 (63), calls with a wrong value 44 (44), with a bad signal 400 (400), left out 680 (680); Man to Auto, nothing wrong: off the right twin, plain law / LibPid / behind LibAnalog / with FiltT 2 s, %: +10: 0 / 0 / 0 / 0; -10: 0 / 0 / 0 / 0 (wanted +-0.3: 0 / 0 / 0 / 0, signs turned for -10); Man to Auto, wrong in the call that starts: off the right twin, plain law / LibPid / behind LibAnalog / with FiltT 2 s, %: +10: -20 / 0 / 0 / 0; -10: 20 / 0 / 0 / 0 (wanted +-0.3: -20 / 0 / 0 / 0, signs turned for -10); Man to Auto, wrong one call before: off the right twin, plain law / LibPid / behind LibAnalog / with FiltT 2 s, %: +10: 0 / 0 / 0 / 0; -10: 0 / 0 / 0 / 0 (wanted +-0.3: 0 / 0 / 0 / 0, signs turned for -10); Man to Auto, wrong in both (limit of LibPid alone): off the right twin, plain law / LibPid / behind LibAnalog / with FiltT 2 s, %: +10: -20 / -20 / 0.002 / 0.016; -10: 20 / 20 / -0.002 / -0.016 (wanted +-0.3: -20 / -20 / 0 / 0, signs turned for -10); end of tracking, wrong in the call that starts: off the right twin, plain law / LibPid / behind LibAnalog / with FiltT 2 s, %: +10: -20 / 0 / 0 / 0; -10: 20 / 0 / 0 / 0 (wanted +-0.3: -20 / 0 / 0 / 0, signs turned for -10); bad 2 s, value moved: off the right twin, plain law / LibPid / behind LibAnalog / with FiltT 2 s, %: +10: 0 / 6.378 / 6.185 / 6.174; -10: 0 / -6.363 / -6.169 / -6.181 (wanted +-0.3: 0 / 6.32 / 6.13 / 6.13, signs turned for -10; for the seconds measured 10.16 s: 0 / 6.38 / 6.19 / 6.18; 10.12 s: 0 / 6.36 / 6.18 / 6.19;); bad 2 s, value moved, first good one wrong: off the right twin, plain law / LibPid / behind LibAnalog / with FiltT 2 s, %: +10: -20 / -0.867 / 6.184 / 6.175; -10: 20 / 0.882 / -6.179 / -6.175 (wanted +-0.3: -20 / -1.04 / 6.13 / 6.13, signs turned for -10; for the seconds measured 10.15 s: -20 / -0.87 / 6.19 / 6.18; 10.14 s: -20 / -0.88 / 6.19 / 6.18;); last value before bad wrong: off the right twin, plain law / LibPid / behind LibAnalog / with FiltT 2 s, %: +10: 20.002 / -0.001 / -0.001 / -0.001; -10: -20.002 / 0.001 / 0.001 / 0.001 (wanted +-0.3: 20 / 0 / 0 / 0, signs turned for -10); first call of a CPU start wrong (made by the rig): off the right twin, plain law / LibPid / behind LibAnalog / with FiltT 2 s, %: +10: -20.018 / -0.02 / -0.02 / -0.019; -10: 20.018 / 0.019 / 0.019 / 0.019 (wanted +-0.3: -20 / 0 / 0 / 0, signs turned for -10); not called 5 s in Man, value moved: off the right twin, plain law / LibPid / behind LibAnalog / with FiltT 2 s, %: +10: 0 / -0.003 / -0.003 / 9.41; -10: 0 / 0.003 / 0.003 / -9.42 (wanted +-0.3: 0 / 0 / 0 / 9.4, signs turned for -10); the same, first value after it wrong: off the right twin, plain law / LibPid / behind LibAnalog / with FiltT 2 s, %: +10: -20 / -0.003 / -0.003 / 9.419; -10: 20 / 0.003 / 0.003 / -9.428 (wanted +-0.3: -20 / 0 / 0 / 9.4, signs turned for -10); not called 5 s in Auto, value moved: off the right twin, plain law / LibPid / behind LibAnalog / with FiltT 2 s, %: +10: -0.063 / -0.048 / -0.056 / -0.135; -10: 0.063 / 0.048 / 0.056 / 0.135 (wanted +-0.3: 0 / 0 / 0 / 0, signs turned for -10); bad 2 s, set value + 1 in the second good call (price): off the right twin, plain law / LibPid / behind LibAnalog / with FiltT 2 s, %: +10: 0 / -0.001 / 2 / 2; -10: 0 / 0.001 / -2.001 / -2 (wanted +-0.3: 0 / 0 / 2 / 2, signs turned for -10); value moves 0.5 per s through the start (price): off the right twin, plain law / LibPid / behind LibAnalog / with FiltT 2 s, %: +10: 0 / 0.1 / 0.2 / 1.382; -10: 0 / -0.1 / -0.2 / -1.376 (wanted +-0.3: 0 / 0.1 / 0.2 / 1.5, signs turned for -10); wrong before and after bad: off the right twin, plain law / LibPid / behind LibAnalog / with FiltT 2 s, %: +10: 0.002 / -7.264 / -0.001 / -0.001; -10: -0.002 / 7.265 / 0.001 / 0.001 (wanted +-0.3: 0 / -7.36 / 0 / 0, signs turned for -10; for the seconds measured 10.13 s: 0 / -7.26 / 0 / 0; 10.13 s: 0 / -7.26 / 0 / 0;); Sim switched off in the call that starts: off the right twin, plain law / LibPid / behind LibAnalog / with FiltT 2 s, %: +10: 0 / -0.002 / -0.002 / -0.002; -10: 0 / 0.002 / 0.002 / 0.002 (wanted +-0.3: 0 / 0 / 0 / 0, signs turned for -10) |
| P14 | `EveryRig`: 88 cases, the output in every call after a pause, a fault and a CPU start; calls of 0.1 and 0.9 s | beside 1.2 and beside 1.2 without the wrong reading: limits under "The start of `LibPid`" | PASS (12 of 12): ran to the end: last case 87 (87), wrong readings 56 (56), calls with a bad signal 1344 (1344), calls compared 5808 (5808); pause in Auto: off the reference, largest in any call % (added up, % x s), this library against 1.2: 0.1 s, FiltT 0: 0 (0) against 0 (0); 0.1 s, FiltT 2: 0.001 (0.001) against 0.001 (0.002); 0.9 s, FiltT 0: 0 (0) against 0 (0); 0.9 s, FiltT 2: 0.001 (0.002) against 0.001 (0.001); pause in Auto, first reading wrong: off the reference, largest in any call % (added up, % x s), this library against 1.2: 0.1 s, FiltT 0: 0 (0) against 30 (3.033); 0.1 s, FiltT 2: 0.001 (0.002) against 0.001 (0.002); 0.9 s, FiltT 0: 0 (0) against 30 (27.381); 0.9 s, FiltT 2: 0.001 (0.004) against 0.001 (0.001); bad, safe value: off the reference, largest in any call % (added up, % x s), this library against 1.2: 0.1 s, FiltT 0: 6.3 (36.762) against 0 (0); 0.1 s, FiltT 2: 4.988 (40.194) against 0.001 (0.01); 0.9 s, FiltT 0: 9.207 (166.917) against 0 (0); 0.9 s, FiltT 2: 3.058 (48.713) against 0 (0); bad, safe value, first good one wrong: off the reference, largest in any call % (added up, % x s), this library against 1.2: 0.1 s, FiltT 0: 6.293 (36.63) against 29.999 (303.857); 0.1 s, FiltT 2: 4.977 (40.152) against 1.482 (11.41); 0.9 s, FiltT 0: 9.206 (166.859) against 29.992 (820.422); 0.9 s, FiltT 2: 3.056 (48.746) against 10.983 (277.377); bad, held: off the reference, largest in any call % (added up, % x s), this library against 1.2: 0.1 s, FiltT 0: 6.294 (36.651) against 0 (0); 0.1 s, FiltT 2: 4.984 (40.167) against 0 (0); 0.9 s, FiltT 0: 9.207 (166.895) against 0 (0); 0.9 s, FiltT 2: 3.057 (48.658) against 0 (0.002); bad, held, first good one wrong: off the reference, largest in any call % (added up, % x s), this library against 1.2: 0.1 s, FiltT 0: 6.292 (36.616) against 29.999 (303.805); 0.1 s, FiltT 2: 4.985 (40.219) against 1.463 (11.25); 0.9 s, FiltT 0: 9.206 (166.773) against 29.992 (820.072); 0.9 s, FiltT 2: 3.065 (48.681) against 10.979 (277.09); true step in the call of Man to Auto (price): off the reference, largest in any call % (added up, % x s), this library against 1.2: 0.1 s, FiltT 0: 10 (101.334) against 0 (0); 0.1 s, FiltT 2: 0.494 (4.142) against 0.001 (0.007); 0.9 s, FiltT 0: 10 (273.597) against 0 (0); 0.9 s, FiltT 2: 3.672 (94.504) against 0 (0.005); first reading after a CPU start wrong (made by the rig): off the reference, largest in any call % (added up, % x s), this library against 1.2: 0.1 s, FiltT 0: 0.001 (0.008) against 29.999 (304.305); 0.1 s, FiltT 2: 0.001 (0.008) against 29.763 (245.864); 0.9 s, FiltT 0: 0.008 (0.201) against 29.992 (820.43); 0.9 s, FiltT 2: 0.008 (0.203) against 29.953 (772.421); pause in Auto, first one wrong against the movement: off the reference, largest in any call % (added up, % x s), this library against 1.2: 0.1 s, FiltT 0: 10 (1.021) against 20 (2.15); 0.1 s, FiltT 2: 0.023 (0.01) against 0.001 (0.001); 0.9 s, FiltT 0: 10 (9.155) against 20 (18.444); 0.9 s, FiltT 2: 0.002 (0.005) against 0 (0); bad, safe value, first good one wrong against the movement: off the reference, largest in any call % (added up, % x s), this library against 1.2: 0.1 s, FiltT 0: 6.295 (36.671) against 30 (303.938); 0.1 s, FiltT 2: 4.988 (40.213) against 1.463 (12.041); 0.9 s, FiltT 0: 9.207 (166.961) against 30 (820.289); 0.9 s, FiltT 2: 3.075 (48.723) against 11.027 (283.908); bad, held, first good one wrong against the movement: off the reference, largest in any call % (added up, % x s), this library against 1.2: 0.1 s, FiltT 0: 6.294 (36.657) against 30 (303.965); 0.1 s, FiltT 2: 4.976 (40.142) against 1.485 (12.265); 0.9 s, FiltT 0: 9.208 (166.998) against 30 (821.082); 0.9 s, FiltT 2: 3.061 (48.771) against 10.97 (283.073) |
| C1 | cascade TstPidM -> TstPid | tracking, Cas without a jump, OpSp := Sp on leaving | PASS (4 of 4): slave Auto: master tracks the slave set value (Status 256: bit 8, Mode 2 stays 2, Out 50); slave to Cas: Sp 50 -> 50 (no jump), Status bit 9, master in Auto (not tracking), output step 0; master error +10 %: master Out 80.361, slave Sp follows (ramped) to 60.361; slave leaves Cas: OpSp takes Sp (60.48 / 60.48), master tracks again (Status bit 8) |
| T1 | tracking 30 %, released | Out 30; back without a jump | PASS (2 of 2): tracking: Out 30 = 30, Mode 2 (2, the operator's), Status bit 8; released: back in Auto from 30 % without a jump (largest step 0.009 %), bit 8 gone |
| L1 | `StepRig`: what `LibTotal` counts in calls 1 to 6 after a start, every 0.1, 0.5, 1, 2 and 5 s; behind gaps of 0.3 to 31 s at calls of 0.1 s | first call 0, second at most 1 s, then all, +-0.01 s; a gap at most 1 s | PASS (11 of 11): ran to the end, 3300 cycles (3300); LibTotal every 0.1 s, calls 1 to 6: counted 0 / 0.102 / 0.102 / 0.101 / 0.102 / 0.1 s of 0.101 / 0.102 / 0.102 / 0.101 / 0.102 / 0.1 s gone (first 0, second at most 1, then all, +-0.01); LibTotal every 0.5 s, calls 1 to 6: counted 0 / 0.503 / 0.507 / 0.508 / 0.509 / 0.509 s of 0.508 / 0.503 / 0.507 / 0.508 / 0.509 / 0.509 s gone (first 0, second at most 1, then all, +-0.01); LibTotal every 1 s, calls 1 to 6: counted 0 / 1 / 1.019 / 1.014 / 1.01 / 1.02 s of 1.012 / 1.016 / 1.019 / 1.014 / 1.01 / 1.02 s gone (first 0, second at most 1, then all, +-0.01); LibTotal every 2 s, calls 1 to 6: counted 0 / 1 / 2.03 / 2.027 / 2.025 / 2.026 s of 2.027 / 2.033 / 2.03 / 2.026 / 2.025 / 2.026 s gone (first 0, second at most 1, then all, +-0.01); LibTotal every 5 s, calls 1 to 6: counted 0 / 1 / 5.054 / 5.056 / 5.073 / 5.058 s of 5.07 / 5.071 / 5.054 / 5.056 / 5.073 / 5.058 s gone (first 0, second at most 1, then all, +-0.01); every 0.1 s, then a gap of 0.304 s: counted 0.304 s (all up to 1.0, +-0.01), the next call 0.102 s (0.1); every 0.1 s, then a gap of 0.612 s: counted 0.612 s (all up to 1.0, +-0.01), the next call 0.102 s (0.1); every 0.1 s, then a gap of 1.111 s: counted 1 s (all up to 1.0, +-0.01), the next call 0.107 s (0.1); every 0.1 s, then a gap of 5.065 s: counted 1 s (all up to 1.0, +-0.01), the next call 0.102 s (0.1); every 0.1 s, then a gap of 31.404 s: counted 1 s (all up to 1.0, +-0.01), the next call 0.105 s (0.1) |
| L2 | `StepRig`: 48 rows of readings around a fault, some with a write of a client into the counts | the good call in which `Bad` goes, from the rule; the wrong value never out with `Bad` FALSE | PASS (1 of 1): 48 of 48 rows as the rule says (good call in which Bad goes . good call with the wrong value out): 3.0 3.0 3.0 3.0 3.0 3.0 3.0 3.0 6.0 6.0 3.0 3.0 3.0 3.0 3.0 3.0 3.0 6.0 3.0 3.0 3.0 3.0 3.0 3.0 3.0 3.0 3.0 3.0 3.0 3.0 3.0 3.0 3.0 3.0 2.0 4.0 4.0 3.0 3.0 3.0 3.0 3.0 3.0 0.0 0.0 0.0 0.0 3.0 |
| L5 | `StepRig`: the process goes from 50 to 80 % during a fault, one wrong reading in good call 1, 2, 3 or none; `BadDly` 0, `FiltT` 0 | `Bad` goes in good call 3 with `Pv` 80 +-0.1 | PASS (4 of 4): wrong reading in good call -: Bad goes in good call 3 (3) with Pv 80 (80 +-0.1, not the 50 from before the fault); wrong reading in good call 1: Bad goes in good call 3 (3) with Pv 80 (80 +-0.1, not the 50 from before the fault); wrong reading in good call 2: Bad goes in good call 3 (3) with Pv 80 (80 +-0.1, not the 50 from before the fault); wrong reading in good call 3: Bad goes in good call 3 (3) with Pv 80 (80 +-0.1, not the 50 from before the fault) |
| L6 | `RelRig`: `LibPid`, 12 ways a fault ends: held and safe value, error smaller behind it, a second fault, a pause of 1 s, set value changed, `Ti` 0, `Td` 10, one client write, Man and a CPU start in the fault | the output in 4 steps as worked out from the rule before the run, +-0.2 | PASS (13 of 13): ran to the end, step 161 (161); output held: output before, in the call that takes over, 2 and 10 s later: 50.29 / 50.28 / 54.915 / 64.969 % (wanted +-0.2: 50.29 / 50.28 / 54.92 / 64.97); safe value: output before, in the call that takes over, 2 and 10 s later: 50.29 / 30 / 34.634 / 44.689 % (wanted +-0.2: 50.29 / 30 / 34.64 / 44.69); Man in the fault: output before, in the call that takes over, 2 and 10 s later: 50.29 / 50.28 / 50.947 / 53.613 % (wanted +-0.2: 50.29 / 50.28 / 50.95 / 53.61); tracking in the fault: output before, in the call that takes over, 2 and 10 s later: 50.29 / 40 / 40.666 / 43.333 % (wanted +-0.2: 50.29 / 40 / 40.67 / 43.33); not called for 1 s in the fault: output before, in the call that takes over, 2 and 10 s later: 50.29 / 50.28 / 54.915 / 64.969 % (wanted +-0.2: 50.29 / 50.28 / 54.92 / 64.97); a second fault 0.3 s behind the first: output before, in the call that takes over, 2 and 10 s later: 50.29 / 50.28 / 53.399 / 64.229 % (wanted +-0.2: 50.29 / 50.28 / 53.4 / 64.23); Ti 0, output held: output before, in the call that takes over, 2 and 10 s later: 50 / 50 / 54.615 / 62.105 % (wanted +-0.2: 50 / 50 / 54.62 / 62.11); no number written into e2 in the fault: output before, in the call that takes over, 2 and 10 s later: 50.29 / 50.28 / 54.915 / 64.969 % (wanted +-0.2: 50.29 / 50.28 / 54.92 / 64.97); 1E11 written into rest while it comes in: output before, in the call that takes over, 2 and 10 s later: 50.29 / 50.28 / 54.914 / 64.969 % (wanted +-0.2: 50.29 / 50.28 / 54.92 / 64.97); -50 written into e1 in the fault: output before, in the call that takes over, 2 and 10 s later: 50.29 / 50.28 / 54.915 / 64.969 % (wanted +-0.2: 50.29 / 50.28 / 54.92 / 64.97); another source of Pv in the fault: output before, in the call that takes over, 2 and 10 s later: 50.29 / 50.28 / 50.947 / 53.613 % (wanted +-0.2: 50.29 / 50.28 / 50.95 / 53.61); bad from the first call on: output before, in the call that takes over, 2 and 10 s later: 0 / 0 / 0.666 / 3.333 % (wanted +-0.2: 0 / 0 / 0.67 / 3.33) |
| L7 | `RelRig`: `LibAnalog`, 50 % before the fault, 80 % behind it; `Sim` on in it or before it, `Bad` or one copy of the mark written FALSE | never the old value with `Bad` FALSE | PASS (6 of 6): nothing else: a value from before the fault or of Sim shown as good in 0 calls (0), good from step 65 on (signal back in step 60); Sim on in the fault, off in good call 2: a value from before the fault or of Sim shown as good in 0 calls (0), good from step 67 on (signal back in step 60); Sim on before the fault, off in good call 4: a value from before the fault or of Sim shown as good in 0 calls (0), good from step 63 on (signal back in step 60); Bad := FALSE in the fault and in good call 2: a value from before the fault or of Sim shown as good in 0 calls (0), good from step 65 on (signal back in step 60); wait := FALSE in good call 2: a value from before the fault or of Sim shown as good in 0 calls (0), good from step 65 on (signal back in step 60); wait2 := FALSE in the fault: a value from before the fault or of Sim shown as good in 0 calls (0), good from step 65 on (signal back in step 60) |
| L3 | `StepRig`: `LibPid` every 2 and 5 s beside the plain law; 5 or 95 written once into `pvOld` or `dFilt`, `Td` 10 and 30 | 0.1 %; at a limit for one call at most | PASS (10 of 10): LibPid every 2 s, Td 10: at most 0.001 % from the plain law (0.1), whose output moved by 6.533 % (above 3: the rig sees something); LibPid every 5 s, Td 10: at most 0.001 % from the plain law (0.1), whose output moved by 8.467 % (above 3: the rig sees something); pvOld := 95, Td 10: output at a limit in 0 calls (at most 1), moved by 0 %; version 1.2: 37 calls, 50 %; pvOld := 95, Td 30: output at a limit in 0 calls (at most 1), moved by 0 %; version 1.2: 107 calls, 50 %; pvOld := 5, Td 10: output at a limit in 0 calls (at most 1), moved by 0 %; version 1.2: 37 calls, 50 %; pvOld := 5, Td 30: output at a limit in 0 calls (at most 1), moved by 0 %; version 1.2: 107 calls, 50 %; dFilt := 95, Td 10: output at a limit in 0 calls (at most 1), moved by 0 %; version 1.2: 6 calls, 50 %; dFilt := 95, Td 30: output at a limit in 0 calls (at most 1), moved by 0 %; version 1.2: 19 calls, 50 %; dFilt := 5, Td 10: output at a limit in 0 calls (at most 1), moved by 0 %; version 1.2: 0 calls, 4.537 %; dFilt := 5, Td 30: output at a limit in 0 calls (at most 1), moved by 0 %; version 1.2: 0 calls, 4.835 % |
| L4 | the memory of `RUNTIME` in a `LibTotal` written by a client, 8 ways | one call counts 0 to 1.0 s, the next ones right | PASS (8 of 8): moved by 5 s: one call counts 0.1 to 1 s (0 to 1.0), then again 0.1 to 0.104 s (0.1); moved by 40 s: one call counts 0.1 to 1 s (0 to 1.0), then again 0.1 to 0.103 s (0.1); moved by 2147484 s: one call counts 0.1 to 1 s (0 to 1.0), then again 0.1 to 0.103 s (0.1); moved by -5 s: one call counts 0.1 to 1 s (0 to 1.0), then again 0.1 to 0.107 s (0.1); moved by -40 s: one call counts 0.1 to 1 s (0 to 1.0), then again 0.1 to 0.102 s (0.1); 0 written: one call counts 0 to 0.103 s (0 to 1.0), then again 0.1 to 0.103 s (0.1); 1.0 written: one call counts 0.1 to 1 s (0 to 1.0), then again 0.1 to 0.104 s (0.1); no number written: one call counts 0.1 to 1 s (0 to 1.0), then again 0.1 to 0.103 s (0.1) |
| S1..S3 | Sim on motor, valve, analog | as the brief's Sim lines | PASS (6 of 6): simulated feedback after 1.1 s (1 s +-0.1, + 1 cycle and one read: 0.9 .. 1.3, scale 1), Out held 0, Status bit 5, no fault; counters frozen; simulated ZSO after 5.8 s (5), Out held 0, rig stem not moved; simulated ZSC after 5.6 s, no fault; Pv = SimVal 85, not Bad, Status bit 5; limits work on the simulated value: H 5.1 s after Sim on (5 +-0.2, + 1 cycle, scale 1) |
| D1 | empty tank, plant run | 50 +-2 % within 15 min, never above 60 % | PASS (2 of 2): start: level 0 %, LL, XV01 closed by its interlock, LIC01 tracking 0 % (Status bit 8); level within 50 +-2 % from 471.2 s for 120 s (limit 900 s), highest 57.372 % (<= 60), FCV01 71.728 % (about 71) |
| D2 | LIC01 Man 0 % | H, HH stops P01 (FirstOut 5); Auto: P01 below 89 % | PASS (2 of 2): H after 84.4 s, HH stops P01 21.5 s later, FirstOut 5 (5), not tripped; LIC01 Auto: P01 runs again after 36.4 s at level 88.983 % (< 89), FirstOut cleared |
| D3 | LSHH01 | P01 tripped until reset; then runs, or (start limit due by the rig's own start record) stays off with the wait the rig gives +-1 s | PASS (4 of 4): P01 tripped, off, FirstOut 1 (1); switch healthy again: P01 stays tripped until reset; reset: trip cleared, FirstOut 0; 3 starts in the last 3600 s by the rig (MaxStarts 20): no limit due, P01 runs again after 0 s (Auto) |
| D4 | LT01 wire break | P01 off, LIC01 0 % | PASS (2 of 2): P01 off (FirstOut 6, 6), LIC01 forced, Out 0 % = SafeOut 0.609 s after the break (<= 1); healed: LIC01 Auto again from the forced output (not Forced), largest step 0.075 % (< 0.5), P01 running |
| P02 | spare from one entry | exists, Off | PASS (1 of 1): exists, Off (Mode 0), no output, no fault, Status 0 |
| R1 | 3 starts (MaxStarts 3), trip of the running motor, CPU STOP -> RUN, no reset | trip, FirstOut, start limit, Man and counters kept; reset after it: no start | PASS (3 of 3): before the stop: Tripped, FirstOut 1, StartInh with 575.799 s to wait, Man; after STOP -> RUN, no reset: Tripped True, FirstOut 1, OpMode 1 (1), start limit still holds (575.799 -> 571.536 s: only CPU run time counts, the waits around the restart are about 100 s of it at scale 20), RunHrs 0.14 -> 0.14, Starts 45 -> 45, off; reset after the restart clears the trip, no start (Man) |
| R2 | valve fault, analog `LimH` / `Supp`, PID `OpMode` / `OpSp` / `Kp`, and a motor and a valve as multi-instances in a unit FB (motor tripped while stopped); CPU STOP -> RUN | all kept; the unit's motor still tripped with its first-out | PASS (4 of 4): before: valve fault 1, unit motor Tripped True FirstOut 3 (3, tripped while stopped), Starts 1; valve: Fault True code 1 (1), OpMode 1 (1), TravTime 12 (12) kept; analog: LimH 77 (77), Supp True kept; PID: OpMode 2 (2), OpSp 42 (42), Kp 3 (3) kept; multi-instance in the unit: Tripped True, FirstOut 3 (3), OpMode 1 (1), MaxStarts 9 (9), Starts 1 (1); valve OpMode 1 (1) |
| BAD_Pid | no number, infinity, 3E38 into every Real pin and memory of the PID, one after the other (the same for each other type: BAD_Motor, BAD_Vsd, BAD_Valve, BAD_Vpos, BAD_Analog, BAD_Tot) | outputs kept, the value repaired, nothing left | PASS (7 of 7): Pid, 236 of 236 writes: outputs kept, value repaired, nothing left (0 wrong); Pv = NaN: Forced True, Out 0 = SafeOut 0; Pv back at 50: Out 0 is a number within 0..100; Pv = Infinity: Forced True, Out 0 = SafeOut 0; Pv back at 50: Out 0 is a number within 0..100; Pv = 3E+38: Forced True, Out 0 = SafeOut 0; Pv back at 50: Out 0 is a number within 0..100 |
| BAD_Restart | no number written into pins and retentive memory while the CPU is in STOP, then RUN | none left | PASS (4 of 4): in Stop (Stop); restarted: calls counted 46596 before, 564 after; written while in STOP (2 of 2 read back as no number); after the restart: tags that are no number: 0 ; PID OpMode 2 (2), Kp 2, Out 0 |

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
| X1 | Auto start at 50 %, then 80, then 20 with `RampDn` 30 %/s; AutoCmd 0 | 0->50 in 5.0 s, 50->80 in 3.0 s, 80->20 in 2.0 s (each +-0.1 + 1 cycle), Spd follows; stop: `SpdRef` 0 at once | PASS (4 of 4): start: SpdRef 0 -> 50 in 5.061 s (5.0 +-0.1, + 1 cycle), running, Spd 50 (drive feedback, 50); AutoSpd 80: 50 -> 80 in 3.034 s (3.0 +-0.1, + 1 cycle); RampDn 30 %/s, AutoSpd 20: 80 -> 20 in 2.026 s (2.0 +-0.1, + 1 cycle), Spd 20; AutoCmd 0: Out off and SpdRef 0 at once (0) |
| X2 | Auto at 50 %, `DrvOk` 0; reset while 0; healed, reset | code 5 within 1 cycle, Out off, `SpdRef` 0, bits 1 and 6; stays; cleared, runs again and ramps 0->50 in 5.0 s | PASS (3 of 3): drive trip: FaultCode 5 (5) 0.091 s later (at once: 1 cycle), Out off, SpdRef 0 (0), Status bits 1 and 6; reset with DrvOk still 0: fault stays, off; drive healthy, reset in Auto: cleared, runs again, SpdRef 0 -> 50 in 5.063 s (5.0) |
| X3 | no ramps; `AutoSpd` 150 / 5, `SpdMax` 90; Man; `OpSpd` 10; `SpdMax` 25 < `SpdMin` 30 | 100 / 20 / 90; Man keeps 90 (`OpSpd` := `SpdSp`); 20; 30 | PASS (3 of 3): Auto (RampUp / RampDn 0 = step): request 150 -> SpdRef 100 (100), 5 -> 20 (20), SpdMax 90 and 95 -> 90 (90); Auto -> Man: runs on, OpSpd takes 90 (90), SpdRef 90 (90); Man: OpSpd 10 -> 20 (20, SpdMin); SpdMax 25 below SpdMin 30 -> 30 (30) |
| X4 | Sim, Man start, drive tripped in the field | feedback after 1 s, Out 0, no fault, `Spd` = `SpdRef` 50, bit 5, counters frozen; stopped: Spd 0 | PASS (3 of 3): simulated running after 1 s (1 s, 0.9 .. 1.3 at scale 1), Out held 0, DrvOk taken as 1 (no fault), Spd 50 = SpdRef (50), Status bit 5; counters frozen; stopped: Spd 0 (0) |
| X5 | Local, `LocStart` held; `LocStop` pressed and released; fault 5 reset with the button held; pressed again | starts on the edge; no restart without a new edge; starts | PASS (4 of 4): Local start on the rising edge: running after 1.2 s, Mode 3 (3), Local speed OpSpd 50; LocStop pressed and released with LocStart still held: stays off (no edge); drive fault 5 reset with LocStart still held: cleared, stays off; released and pressed again: starts (0 s) |
| Y1 | Auto 0->60 %; Man; `OpPos` 25 (positioner 20 %/s) | `Pos` 60 in 3.0 s +-0.3, `Track` 0; Man: `OpPos` = 60, `Track` 1; 25 in 1.75 s | PASS (3 of 3): Auto: Pos 60 within 0.5 of 60 after 2.934 s (3.0 at 20 %/s, + 1 cycle), PosRef 60, no fault, Status bit 0, Track 0; Man: OpPos takes PosRef 60 (60), Track 1, Status bit 3; Man OpPos 25: Pos 25 after 1.719 s (1.75, + 1 cycle) |
| Y2 | Auto 40, stem stuck, `AutoPos` 80 | code 1 at 15 s +-0.1 + 1 cycle, `PosRef` to `FailPos`; reset refused while stuck at 40; freed, at 0, reset: Auto to 80 | PASS (3 of 3): FaultCode 1 (1) 15.197 s after the deviation began (15 +-0.1, + 1 cycle), PosRef to FailPos 0, Status bits 1 and 6; reset with the stem stuck at 40 % (not at FailPos): fault stays; stem free, at FailPos, reset: cleared, Auto follows 80 again (3.4 s) |
| Y3 | Auto 60: `Ilk3` 0, 0.5 s later `Ilk1` 0; healed; Man: `Ilk2` 0 and 1 | `FailPos` in the same cycle, `FirstOut` 3 kept; held while `Ilk3` 0; Auto follows again, `FirstOut` 0; Man stays at `FailPos` with `FirstOut` 2 until `OpPos` 30 | PASS (5 of 5): PosRef to FailPos 0 s after Ilk3 (1 cycle), Out 0 (0), FirstOut 3 (3, kept on Ilk1), Status bit 2, Track 1; Ilk1 healed, Ilk3 still 0: PosRef 0 (0), FirstOut 3; all healed: Auto follows AutoPos again (3.9 s), FirstOut 0 (cleared by the move away), Track 0; Man: Ilk2 0 then 1: stays at FailPos (PosRef 0, OpPos 0), FirstOut 2 (2) until the operator moves it; OpPos 30: PosRef 30, FirstOut 0 (0) |
| Y4 | Auto 40 -> Man; `OpPos` 70; `PosRate` 10, Man -> Auto (`AutoPos` 30) | step < 0.5 %, `OpPos` 40; ramped 70->30, largest step <= 1.5 % per cycle | PASS (2 of 2): Auto -> Man: largest PosRef step 0 % (< 0.5), OpPos 40 (40); Man -> Auto: PosRef 70 -> 30 ramped, largest step 1.041 % (10 %/s x 0.1 s = 1, cycle jitter: <= 1.5), at 30 after 4.2 s (4, outside poll) |
| Y5 | Sim, stem stuck, `AutoPos` 0->100 | `Pos` 63.2 % after 2.0 s +-0.2 + 1 cycle, > 99 % at 12 s, `Out` held at `FailPos`, stem not moved, no fault | PASS (1 of 1): simulated Pos at 63.2 % 2.033 s after the step (SimLag 2 +-0.2, + 1 cycle), Pos 99.942 after 12 s, Out held at FailPos 0, field stem 0, no fault, Status bit 5 |
| Z1 | 2.5 units/s for 60 s, `PulseQty` 1; `OpReset` | `TotalDay` 150 within 0.5 %, gate 60 +-0.15 s; Total grew the same; pulses floor(`TotalDay`) +-1, each seen as an edge; reset: `TotalDay` 0, Total kept | PASS (4 of 4): TotalDay 150.188 (from 0) for 2.5 units/s x 60 s = 150 (within 0.5 %); gate open 60.075 s, rig volume 150.188; Total grew by 150.188 (= TotalDay 150.188); 150 pulses given (floor(150.188 / 1) +-1), 150 seen as rising edges by the rig; OpReset: TotalDay 0 (0), Total kept 150.188 |
| Z2 | `Cutoff` 1: 0.8 for 20 s, 1.5 for 20 s, -2 for 10 s | 0 (bit 8); 30 within 0.5 %; reverse not counted | PASS (3 of 3): 0.8 (below the cutoff) for 20 s: TotalDay 0 (0), FlowAct 0 (0), Status 256 (bit 8); 1.5 (above the cutoff) for 20 s: TotalDay 30.119 (30 within 0.5 %); -2 (reverse) for 10 s: not counted, TotalDay 30.119 (30.119) |
| Z3 | `FlowBad`: 2 for 20 s; good: 2 for 20 s; Sim 10 s at 3 with `FlowBad` | 0 held (bits 1 2 6); 40 within 0.5 %; +30 +-3 (outside timing), bit 5 | PASS (3 of 3): FlowBad, 2 units/s for 20 s: TotalDay 0 (0, held), Status 70 (bits 1, 2, 6); good again, 2 units/s for 20 s: TotalDay 40.127 (40 within 0.5 %); Sim for 10 s at SimFlow 3 with FlowBad: TotalDay grew by 31.87 (30, +-3 outside timing), Status 97 (bit 5, not bit 1) |
| D5 | plant steady | FCV01 Auto, `PosRef` = LIC01.Out, `Pos` = T01.FcvPos, no fault; FQ01 `FlowAct` = Qout, 30 s: Qout x 30 +-10 %; P03 Off | PASS (3 of 3): FCV01 Auto (Mode 2), PosRef 70.711 = LIC01.Out 70.711, Pos 70.711 = T01.FcvPos 70.711 (+-2), no fault; FQ01: FlowAct 4 = Qout 4 l/s; TotalDay 130.337 l after 30 s (Qout x 30, +-10 % outside timing), 13 pulses of 10 l; P03 exists, Off (Mode 0), no output, no fault, SpdRef 0 |
| D6 | plant steady; the open switch of XV01 reads wrong for one call, then 1.5 s | LIC01.Out and the level at most 1 % off in 120 s, XV01 no fault | PASS (2 of 2): one call: the hook has run out (-0.102), LIC01.Out 70.711 %, at most 0 % off in 120 s (1), level at most 0 % off (1), XV01 no fault; 1.5 s: the hook has run out (-0.028), LIC01.Out 70.711 %, at most 0 % off in 120 s (1), level at most 0 % off (1), XV01 no fault |
| X6 | (optional, alone) VSD Man, two starts in 600 s with `MaxStarts` 2, trip, `OpSpd` 70, `RampUp` 25; STOP -> RUN | trip, `OpMode`, `OpSpd`, `RampUp`, `MaxStarts` and the start history kept; reset: no start in Man | PASS (3 of 3): after the restart: Tripped True (kept, still needs its reset), OpMode 1 (1), OpSpd 70 (70), RampUp 25 (25), MaxStarts 2 (2); start history kept: StartInh True, wait 581.012 s (before the stop 585.615 s; CPU run time, the stop does not count); reset: trip cleared, Man: no start |
| Y6 | (optional, alone) valve Man, deviation fault with `DevTime` 5; STOP -> RUN | fault, `OpMode` 1, `DevTime` 5 kept, `PosRef` at `FailPos`; reset clears | PASS (2 of 2): after the restart: Fault True code 1 (kept), OpMode 1 (1), DevTime 5 (5), PosRef 0 (FailPos 0); reset at FailPos: cleared, Man OpPos 30 -> Pos 30 |
| Z4 | (optional, alone) 10 units, `Cutoff` 0.2, `PulseQty` 5; STOP -> RUN | totals, pulses, `Cutoff`, `PulseQty` kept | PASS (1 of 1): Total 262.316 -> 262.316, TotalDay 10.015 -> 10.015 (= the rig volume 10.015, 1 unit/s for 10 s, the gate +-1 cycle), Pulses 162 -> 162, Cutoff 0.2 (0.2), PulseQty 5 (5) kept |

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
- **Times below one cycle**: `FbTime`, `FbLoss`, `StartWin`, `TravTime` below 0.1 s are taken as 0.1 s with `ParLim`; below 0.95 times the block's own step they set `ParLim` too (since 2.0.0).
  `FiltT` 0 (no filter) and a limit or bad delay of 0 (at once) are valid settings; below 0 they are 0 with `ParLim`.
- **Limits out of order** (`LimLL` <= `LimL` <= `LimH` <= `LimHH`): shown with `ParLim`; the limits work as set (each
  limit is checked on its own, no value is safer than the one the engineer typed).
- **PID deviation alarm without deadband**: as the brief (`|e| > DevLim` for `DevDly`, clears at once). The 60 s
  on-delay is the chatter guard; a deadband is a candidate for version 1.1 (P8 shows the clear and
  the restarted delay).
- **`RawHi` = `RawLo`**: `Pv` = `EuLo` with `ParLim` (not `Bad`: the signal is fine, the parameter is not).
- **Analog start**: after a CPU start or a download `Pv` is the value as it is for two in-range calls and the middle one of three
  from the third on; the filter runs from there. After a fault it begins anew (2.0.0). After a pause it goes on from the value it held: with `FiltT` 2 s a value that moved
  meanwhile comes back with the filter's own speed, as in 1.2 (5 % of span moved during the pause, `Kp` 2: output 9.4 % off, 1.2 9.4 %).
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
