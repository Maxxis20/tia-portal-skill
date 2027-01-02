# pidtune: a PID auto-tuner beside every control loop (TIA Portal)

**On a real plant a person must be present during a test.** The tuner steps the valve up and down for some minutes and the
measured value swings. It only proposes: the controller keeps its tuning until somebody presses Apply, and Undo puts the old
values back.

> **State.** Built in TIA Portal (0 errors) and tested on the simulated CPU (S7-PLCSIM Advanced). The sources shipped here, with library 2.0.0 (`c16ab409`), ran on 2027-01-01 in one run on one load at 10 times real time: the 26 tests, 116 of 116 checks, `results/2027-01-01-lib-2.0.0-cpu.log`; the program only, no page. The states before, with library 1.3: `589ddcf0` passed the five tests that look at the district heating loops, on 2027-01-01. The whole set of 26 ran in one run on `badcd05b` on 2026-12-31, which differs in that one source file; 25 passed, T3 failed there and passed in four repeats on 2027-01-01. See
> "Results on the simulated CPU". 74 of 74 tests pass offline on these sources (2027-01-02): the sources translated to C and run on a PC by the skill's
> `scripts/sclsim.py`. The page was built new and opened in the panel runtime on 2026-12-31 with the version before (`12cb6cae`; only `src/46_dh.scl` changed since), simulated CPU, real time while it was looked at: a whole test of loop A started, watched, applied and undone from it (`Ku` 6.67, `Tu` 48.0 s; after Apply the CPU had 2.085 / 105.5, after Undo 2 / 120 again), another one aborted from it (tuning untouched, output back within 1 %); a result with 20 s dead time and one with noise of 0.3 % show "no PID: dead time or noise" and no button for the PID rule;
> the pop-ups of loop B and TC1 and the light page opened. The other two loops were not opened. The two pictures below are of 2026-12-28; the page of 2026-12-31 differs from them in numbers and times only. Not done: a real CPU.

One block, `FB_Tune`, measures a loop with a relay test (Astrom and Hagglund, 1984) and works out `Kp`, `Ti` and `Td`. Five
loops use it here: three plant models with `LibPid` of the library [devlib](../devlib/README.md), and the two loops of the
district heating example `dh-ex2`. One pop-up serves all of them. [PROMPT.md](PROMPT.md) says the task in a user's words.

| Plant page, a loop being tuned (marker TUNE) | The pop-up with a proposal |
|---|---|
| ![plant page](img/page_plant.png) | ![result](img/page_result.png) |

## What it does for a loop

![T6](img/T6.png)

Model B with a gain that is too high for it, a set value step of 10 %: overshoot 23 % before and 0 % after, inside +-0.5 % for
good after 112 s instead of 184 s. The curves are of the offline run; on the simulated CPU: 24 % before, 0 % after.

## How a test runs

The steps are a real GRAPH sequence (`src/30_Seq_Tune.graph`), one instance per loop.

| Step | What happens | Goes on when |
|---|---|---|
| 1 Check | in Auto, PV good, no interlock, no other test in the group, room for the relay | all true; otherwise "not started" and the reason |
| 2 Settle | nothing is moved; the output is averaged, the noise measured | the PV stayed within 2 % of the set value for 30 s |
| 3 Relay | the output steps between mean + 10 % and mean - 10 %, each time the PV passes the set value by the hysteresis `h` | the last three cycles agree within 10 %; the first is dropped |
| 4 Result | the controller has the loop again; `Ku`, `Tu` and the proposal are shown | Apply, Discard (its own command, `OpDiscard`; `OpClose` only closes a message), or a new start |

`Ku = 4 d / (pi * sqrt(a2 - h2))` with a2, h2 = squares; `Tu` = length of a cycle, `d` = relay step, `a` = half of the PV
swing. `h` is 0.5 % of span, or three times the measured noise if that is more. A result needs `a >= 2 h`.

| Rule | Kp | Ti | Td | Measured on model A, step of 10 % |
|---|---|---|---|---|
| Calm PI (default) | Ku / 3.2 | 2.2 Tu | 0 | no overshoot here (no promise for another loop), settled in 201 s |
| Fast PI | 0.45 Ku | Tu / 1.2 | 0 | overshoot 17 %, 80 s |
| PID | Ku / 2.2 | 2.2 Tu | Tu / 6.3 | no overshoot, 92 s; not offered where the controller has no D part, or for a long dead time (below) |

**The measured `Ku` is about a third below the true one** on these models (6.70 against 10.1, 2.63 against 3.5), because the
hysteresis makes the relay switch late, so the proposal is calmer. The measured `Tu` is too long: 27 % on model A, 8 % on model B (a reader's offline model, not run on the CPU). That is not so everywhere: with a dead time much longer than
the lag the relay shows `Ku` too HIGH, by 17 % at 6 times the lag and 23 % at 10 times.

**No PID rule where the dead time rules the loop.** `LibPid` filters its D part with Td / 10, which lets 11 times `Kp` through at
high frequency. A loop with dead time passes -180 degrees again and again, and with a long dead time the second and third pass
lie above gain 1: the loop swings up, though the first pass looks safe. With a lag of 5 s and a dead time of 30 s the PID rule
swings by 37 % peak to peak after a set value step of 5 %; the same `Kp` and `Ti` without `Td` settle (D2). So the relay test
also measures how late the PV turns after a switch: 0.5 `Tu` would be dead time only, and above 0.34 `Tu` there is no PID rule
(`DeadF` = turn / 0.34 Tu, above 1). The turn is the LAST moment at which the PV is within 0.7 h of its extreme: noise puts the
highest point anywhere on a flat top, mostly too early, and `h` is at least three times the noise.

The limit comes from a calculation over 36 plants (one to four lags, dead time 0.1 to 10 times the lag) with this filter and
noise up to 1.2 %: the worst loop gain let through is 0.59, and no plant where the PID rule is calm is refused. For one lag the PID
rule stays up to a dead time equal to the lag and is gone at twice the lag; between them gain and noise decide. The tuner refuses it in the PLC, whatever the page writes, and
falls back to the calm PI. **Another controller with another D filter needs its own limit.**

**What ends a test** without a result: Abort; a bad PV; the PV more than 10 % of span from the set value; the time limit;
leaving Auto; an interlock; a changed set value, span or direction; output limits that would cut the relay; a loop that does
not become steady; cycles that differ; two halves of a cycle that differ by more than 30 % of their sum (one about 1.9 times
the other: a load came in, or the valve works on one side only); a swing whose half `a` is below twice the hysteresis; too much noise; a swing
too fast for the calls of the tuner. The output then goes back to its value before the test, in the same call. The
controller's own action on a bad PV, an interlock and a manual output are stronger.

**Noise makes the proposal calmer, or ends the test.** With about 0.3 % noise `Ku` comes out 13 to 28 % lower and `Tu` longer; from about +-0.5 % the test ends with reason 10, whose message speaks of the hysteresis and does not name noise. **The PID rule is not offered when noise would swing the valve by more than 5 %** (10 x `Ku` x noise): the tuner falls back to the calm PI and says so. In the version before it was offered and shook the valve by 9 to 19 % (D6, offline); the PI moves it by less than 2.5 %.



**Kept over a CPU start**: the applied tuning, the old values for Undo, a result that waits, times and the log. A test that was
running is over; nothing is applied by itself.

## The page

`make_hmi.py` writes it: one screen, dark with a button for light. Every loop has a button **i** beside its controller. The
pop-up is ONE set of items for all loops: values and tuner on the left, the trend of the test on the right.

- **Which loop, the question before a start, dark or light belong to the station**, in three hidden items. Two panels can
  work on two loops at the same time.
- **Start asks first**, and the answer is a button at another place: a double click cannot start a test.
- `Kp`, `Ti`, `Td` can be typed: each inside its limits, none while a test runs, a value that is no number is thrown away.
- **The whole curve is there when the pop-up opens** in the middle of a test, which a trend control cannot do without a data
  log. `FB_TuneCurve` packs the 240 points into four strings per loop; narrow rectangles draw them.
- **No users and roles are set up**: anybody at the panel can start a test and apply. On a plant give Start, Apply and Undo to
  the service role, and log who applied.

## One conversion worked out

`LibPid` counts in % of output per % of span: no conversion. The district heating controller wants a proportional band in
kelvin; its span is 100 K. `Ku` 7.00, calm PI: `Kp` = 7.00 / 3.2 = 2.19 % per %. Band = span / Kp = 100 K / 2.19 = **45.7 K**;
a smaller band is a higher gain. `Ti` is in seconds on both sides: 2.2 x 13.1 s = 28.8 s.

## The two district heating loops (T13)

| | TC1 hot water | TC2 heating |
|---|---|---|
| dead time added in the copy | 3 s | 10 s |
| Ku, Tu | 7.00, 13.1 s | 6.46, 43.3 s |
| before: band, Ti | 60.0 K, 15 s | 40.0 K, 60 s |
| applied (calm PI): band, Ti | 45.7 K, 28.8 s | 49.5 K, 95.3 s |
| overshoot of the step, before / after | 0 / 0 % | 0 / 0 % |
| settled, before / after | 52 / 77 s | 143 / 264 s |

![T13](img/T13.png)

Table and curves are of the offline run; on the simulated CPU (T13, T13b) the bands came out at 46.1 K and 49.7 K.

**Both loops rest about 0.5 K from the set value, before and after tuning.** That is the dead band of this example's controller, not the tuning: `FB_PI` takes a difference of less than 0.5 K as zero, so its integral stops there. Coming from below, TC1 rests 0.47 K under the set value, on the way back from above 0.47 K over it; TC2
0.43 to 0.47 K. **It also hides overshoot in the checks:** they measure against the set value, so up to 0.47 K (9.4 % of the 5 K step) is not seen, and the limit of 10 % lets about 19 % through. "Settled" means within 0.6 K of the end value.

TE1 or TE2A out of range: the controller goes on with the last good value and only 5 s of it are a fault (`FB_SENSOR` of dh-ex2, since
2026-12-27). A tuner test ends with the first such sample, so that nothing is measured on a held value (test Y4, offline only).

**The new values are not better here.** Both loops were calm before, and the calm rule makes them slower. The test shows that
the tuner measures and binds correctly. As it is, the plant model of dh-ex2 has no dead time: the swing is only as wide as the
hysteresis and both tests end with "the swing is no wider than the hysteresis" (T13a). So the copy here delays the measured
value for controller and tuner alike. The hot water loop needs a steady draw: without one its test ends as "not steady".

## Bind it to your loop

- **LibPid**: `FB_TunePid`, called between the measured value and the controller, the sequence after them. The lines are at
  the top of `src/42_bind.scl`; `src/80_unit.scl` has them for three loops. The tracking inputs of the controller then belong
  to the tuner: an interlock goes in at the tuner (`Held`, `HeldVal`) and is stronger than a test.
- **Another controller**: a binding like `FB_TunePb`. It gives the tuner PV and set value in % of span, the output and its
  limits, Auto and a bad PV, drives the output while `Drv` is TRUE, and converts `Kp` and `Ti` both ways.
- **Call it in every cycle**, better in a cyclic interrupt. A tuner that is no longer called in the middle of a test leaves the
  output at the last level of the relay.
- **Loops that influence each other** get the same `group` in `loops.json`: only one of them can be tested at a time.

## Files

| File | What |
|---|---|
| `loops.json` | every loop with its model, limits and times |
| `make_src.py` | writes `10_*`, `11_*` (copies of the library), `46_dh.scl` (from `dh_src/`, an earlier state of the district heating program that `../dh-ex2` does not have), `80_unit.scl`, `90_main.scl` |
| `src/20_types.scl`, `30_Seq_Tune.graph`, `40_FB_Tune.scl`, `42_bind.scl` | **the tuner**: data and log, the steps, the block, the bindings |
| `src/43_FB_TuneCurve.scl` | the curve for the page |
| `src/44_model.scl` | plant models, for the demo and the tests |
| `make_hmi.py`, `hmi/*.ps1` | the page and its checks |
| `tests.py`, `results/offline/`, `plot.py`, `img/` | the tests, one result file each, the pictures |

## Build and test

```
python3 make_src.py; python3 make_hmi.py            # needs ../devlib, ../batchmixer, ../pumpstn (page tools)
python3 tests.py all                                # offline, a C compiler is enough
scripts/tia.sh build <this folder> pidtune          # 0 errors
scripts/tia.sh sim-on pidtune 192.168.10.1; scripts/tia.sh load   # then test.ps1
scripts/tia.sh hmi                                  # the page; its hand step: SKILL.md, "By hand"
scripts/tia.sh run - 900 < hmi/hmi_tags1.ps1        # then hmi_tags2, hmi_loops, hmi_loops2, hmi_loops3
```

## Called too seldom: the test ends, by design

The swing gives `Tu` from times that the block adds up call by call. If one call comes more than **1.0 s** after the one before (CPU time), a
turn of the measured value can lie anywhere in the gap, so the tuner gives no result: a running test ends with reason 23, the output goes back
to the controller and the old tuning stays; a start in such a call is refused with the same number. That is the answer it is meant to give,
not a fault. On a real CPU it takes a call every second or slower.

On the simulated CPU it is met sooner: at 20 times real time 1.0 s is a gap of 50 ms on the PC. In one whole run at that speed two tests, T7
and T11, ended this way (`results/2026-12-27-cpu-4.log`, kept as the record that the refusal works on the CPU; T7 prints the reason and shows that the old
tuning stayed, T11 fails there without printing it). `test.ps1` therefore runs at 10 times real time now.

## Results on the simulated CPU

`test.ps1`, CPU 1511-1 PN, 10 times real time. Fingerprints are of `src/` by `scripts/srcid.py`:

| Sources | What ran on them | Difference to the next newer ones |
|---|---|---|
| `589ddcf0`, shipped here | T13, T13b, T14, T15, G18 on 2027-01-01: **5 of 5 pass, 27 of 27 checks**; T12c again, 4 of 4 | |
| `badcd05b` | all 26 tests in one run, 2026-12-31: **25 of 26 pass, 112 of 115 checks. T3 failed there, with 3 of its 4 checks, and passed when repeated on the same load: four times, 4 of 4 each time.** The check of the inputs (`scripts/pins.ps1`, list from `scripts/pins_list.py`) passes | `src/46_dh.scl` only: a second short trip of P2 within 60 s closes TV2 at once |
| `12cb6cae`, called "present" or "new" in the logs 1 to 5 | all 116 checks pass, in parts, because the simulated CPU stood still twice in those runs | `src/46_dh.scl` only: outdoor filter starts as a mean, one trip of P2 under 1 s is bridged, the middle one of the last three values is held while a sensor is out of range |

`src/46_dh.scl` holds the district heating program and its plant model. T13, T13b, T14, T15 and G18 are the only tests of the 26 that read or write it or the tuners of its two loops; the others work on the loops A, B and C. What happened in T3: "Probably a second kind of standstill" below.
None of the 26 tests makes the P2 contact bounce. Offline, 0.5 s on and 0.5 s off for 60 s: no overshoot with these sources and with `12cb6cae`, 3.7 K with `badcd05b`. What the bridge of one short trip costs: a trip of 0.9 s every 61 s brings TE2A 0.37 K above its set value (`12cb6cae`: 0.28 K below at the highest), lowest 1.2 K below (7.6 K); more at a higher load, see `../dh-ex2`. All of it in `results/2027-01-01-offline-bounce.txt`, made with a bench script that is not shipped. On the simulated CPU the same rule was tested in `../dh-ex2` (`DhT13`).

| Log in `results/` | What is in it |
|---|---|
| `2026-12-31-cpu-1-stopped-in-T12.log` | 19 tests pass (89 checks). In T12 the CPU stops calling the program: T12, T12b, T12c and D1, D1b, D1c, D3 behind it are not valid, the FAIL lines stay in the log |
| `2026-12-31-cpu-2.log` | T12 four times on a new load, each time 3 of 3; then once on the sources before (`75106174`): the CPU stands still again |
| `2026-12-31-cpu-3.log` | T12 on the sources before passes; T12b, T12c, D1, D1b, D1c, D3 on `12cb6cae` pass |
| `2026-12-31-cpu-4-inputs.log` | the check of the inputs: 12 written, none keeps the value |
| `2026-12-31-cpu-6.log` | `badcd05b`, all 26 tests in one run: 25 pass, T3 fails with 3 checks |
| `2027-01-01-cpu-7-T3-repeats.log` | `badcd05b`, the same load: T3 three times more, passes each time |
| `2027-01-01-cpu-8.log` | `badcd05b`, the same load: T3 a fourth time, passes, and the check of the inputs: 12 written, none keeps the value |
| `2027-01-01-cpu-9.log` | `589ddcf0`, the sources shipped here: T13, T13b, T14, T15, G18 |
| `2027-01-01-offline-bounce.txt` | offline: the P2 contact bounces, on all three versions of the sources |
| `2027-01-01-restart.log` | `589ddcf0`: T12c, with the proof of both restarts |
| `2027-01-01-T3-readings.txt` | `badcd05b`: the readings behind the missed T3 (real time, starts, time factor, diagnostic buffer) |
| `2026-12-31-cpu-5-wait-series.log` | no test: only T12's wait after set value 95, 20 times, to see where the CPU stands still. `HANG.md` and `hang.sh`, named in it, are the author's bench files and are not shipped |

The sources `75106174` passed all 116 checks in one run (`2026-12-30_3-cpu.log`). The test writes `Kp` and `Ti` once now and ends with an error when the value is gone; before, it wrote until the value stayed ("Limits": writes past the page).
A log line "time scale 20" is from before the first test; `test.ps1` then sets 10. The picture of the result above is of a test by hand and has no log. Commit ids in the heads of the older logs are of the author's working repository and cannot be looked up here.

**The simulated CPU can stop calling the program and still say Run.** Seen five times on 2026-12-31, all at 10 times real time: four times with `12cb6cae`, once with the sources before it (`75106174`). The third was in the evening, in a run of T12 alone whose log is not published; the fourth and fifth in a series made to look for it (`results/2026-12-31-cpu-5-wait-series.log`).
The state stays Run, reads and writes are answered, the clock runs, but the call counter stands. The diagnostic buffer, read every time but the first, says the same: "Maximum program cycle time exceeded" (limit 150 ms, the cycle 60 001 to 60 004 ms), then "CPU changes to STOP mode", which it never reached. By the values left behind, no tuner, controller or model block ran in that cycle, and the sources have no loop without a limit.
**The cause is not known.** The first three were all in T12's wait of 1500 s after set value 95, and this page called that a pointer. **A series made for it does not bear that out**: that wait was run 20 times, with the limit set before (4 or more stops: the wait matters; 0 or 1: chance). It stopped once, 1271 s after the set value with the loop settled, and once outside the wait, on the way back to 50. All of that day together: 5 stops in about 120 000 s of CPU time, one in about 24 000 s or 40 minutes of real time at this speed; a rough figure from five events, and none for other speeds. Since the first standstill the author's runner looks at the counter after every test (`Unit.Ticks` must move; lines `ALIVE` in the logs), and a test counts only if it does. `test.ps1` does not do this, and part 1 of the run (the first log, 19 tests) ran without it. Do it by hand: read `Unit.Ticks` twice. If it stands: power the simulated CPU off and on and run that test again.
Probably the same, not shown: at 20 times real time the CPU did not go to STOP within 30 s of the command in T12c (`results/2026-12-27-cpu-4.log`); the same on 2027-01-01, twice 30 s, again at 20 times and not at 10 (`results/2027-01-01-restart-at-20-times-no-stop.log`); and once, right after the time factor was changed from 10 to 2, it went to STOP on a cycle time of 60 020 ms. Do not change the time factor while a test runs.

**Probably a second kind of standstill: a few seconds, and it goes on by itself.** Seen once, in T3 of log 6, and only afterwards, in the numbers; nobody watched it. The readings are in `results/2027-01-01-T3-readings.txt`:

- T3 took 49.8 s of real time. Its waits in full need about 48 s (405 s of CPU time at 10 times, 30 s at 4 times real time).
- The CPU's clock moved 390 s from the start of the test to its end, about 45 s less than those waits. The program's counter `Unit.Ticks` agrees with the clock. So both seem to have stood for about 4.5 s of real time.
- The test waits 400 s on that same clock before it starts, so the clock it read must have been ahead for a moment and set back later. That is the only way found to fit the numbers.
- **The diagnostic buffer does not show it.** Read afterwards on the same load, it has no entry at that time, and none about the cycle time (limit 150 ms) in the whole run. So the CPU itself saw no long cycle: this is not a short form of the standstill above, and the explanation stays a conclusion from three numbers.

What a test sees of it is a wrong reading. The numbers fit a start that was written while the step still read 0: the test took that for the end and looked at a loop that had not begun; the relay test then ran behind it (a driven output of "0 %" and a move of 10 % in the log). A slow start is not the reason: 60 starts measured afterwards were taken after 0.13 to 0.25 s of CPU time, the test allows 0.5 s. The change of the time factor is not it either: 49 changes in 75 s, no step in the clock.
**`test.ps1` does not guard against it**, and the check of the counter after a test does not find it, because the program runs again by then. When a single test fails with values of a loop at rest, repeat it before you look at the program.

| Test | What | Checks |
|---|---|---|
| T13 | district heating, hot water loop: tuned, applied, steps of 5 K | 4 |
| T13b | district heating, heating loop: tuned, applied, steps of 5 K | 5 |
| T14 | one loop in its test does not move another, group lock | 6 |
| T15 | district heating, a temperature out of range for one call, 2 s, 10 s; in a relay test | 10 |
| T1 | model A: steps, Ku, Tu, PV within 5 %, under 10 min | 7 |
| T2 | model B | 3 |
| T3 | no jump at the start and at the end (time scale 4) | 4 |
| T4 | rule 1 applied on model A, set value step of 10 % | 5 |
| T5 | rule 2 applied on model A, set value step of 10 % | 5 |
| T5b | rule 3 applied on model A, set value step of 10 % | 5 |
| T6 | model B before and after calm PI, set value step of 10 % | 4 |
| T7 | plant gain x 5: a result; x 8: the PV guard | 4 |
| T8 | stuck valve: time-out, TMax 240 s | 3 |
| T9 | Abort; Man with 40 % in the test | 7 |
| T10 | PV bad in the test | 3 |
| T11 | noise of +-0.3 % on the PV | 6 |
| T12 | output at 95 %: d cut to 5 %; at 99 %: refused | 3 |
| T12b | direct acting loop | 7 |
| T12c | a result and an applied tuning over CPU STOP -> RUN, Undo | 4 |
| D1 | dead time 20 s, lag 5 s: PID rule offered False; applied, a set value step settles | 3 |
| D1b | dead time 30 s, lag 5 s: PID rule offered False; applied, a set value step settles | 3 |
| D1c | dead time 50 s, lag 5 s: PID rule offered False; applied, a set value step settles | 3 |
| D3 | dead time 20 s, lag 20 s: PID rule offered True; applied, a set value step settles | 3 |
| D6 | noise of 0.3 % on the PV, lag 20 s, dead time 5 s: PID rule not offered, the calm PI moves the valve little | 3 |
| G18 | group and number of a loop written by a client: the group lock stays | 2 |
| G19 | `Tu`, `Ku` or `OldKp` changed between the test and Apply or Undo: the controller's tuning is not touched by it | 3 |

**The restart in T12c**: shown in `results/2027-01-01-restart.log` (sources `589ddcf0`, 4 of 4 checks): `Unit.Ticks`, a counter of calls that is not retained, stood at 7642 and 645 before the two restarts and at 11 and 10 after. The logs before do not show it; there the script stopped with an error unless it saw STOP, then RUN, and the counter start again. For the run of 2026-12-31 (log 6) the diagnostic buffer shows both restarts too (`results/2027-01-01-T3-readings.txt`).

Runs before it found these, and their logs are kept (`results/2026-12-27-cpu-1.log` to `-4.log`):

- **One fault of the program**: `Dir` (the direction of the controller) was not assigned in the call of the three `LibPid`, so one write from outside stayed for good and would turn a heating controller into a cooling one. The offline tests had not asked for it.
  Repaired (offline test Z5); on 2026-12-30 none of the then 9 BOOL inputs kept a write, on 2026-12-31 none of 12.
- **T3**, a fault of the test: it asked that the output stays within 2 % of its value from before the test for 30 s after it. The controller is in control again by then and rightly works off what is left of the swing: 3.11 % here, 3.09 % offline. The test now
  checks the hand-over itself: the first output after the test, and no jump between two reads.
- **T8**, a fault of the test: it ran on a spoiled plant model. T7 turns up the gain of the model, which turns its line round the point where it stands; back at gain 1 the line did not go through its first point any more, and 50 % was out of reach. `PtHome` now
  puts that point back too.
- **T7 and T11 at 20 times real time**: ended by reason 23, as designed ("Called too seldom" above).

## Tests (offline)

T1 to T14 test the functions, G1 to G19 faults known from builds of the same task on other platforms (G16, two pages at the
same time, is checked with two copies of the page scripts in `make_hmi.py`), X, Y and Z more of the same kind, most of them found by a second agent that read the
finished blocks twice; C1 the curve; L1 to L5 a client that writes in the middle of a cycle (no test on, relay on, buttons and typed
values) and ten hours at a cycle of 1 ms (the first five failed on the sources of their time, L5 on those published until 2026-12-31; L1 was cut into three parts afterwards). **L2 was changed for library 2.0.0:** it writes at places drawn by chance, and with the new number of statements one of them was the 61 statements between the tuner and the controller, where a finite number in `TrkVal` reaches the valve for one call. Writing before every statement shows the same 61 places with library 1.3: L2 had passed by luck. `TrkVal` now has its own test, L2d, at every place (`results/2027-01-02-offline-TrkVal.log`). L2c: what the relay rests on is set once,
when the loop has settled. A number written into it that looks right gave a wrong `Ku`, or put the valve back to a wrong place. The
output of before the test is now kept three times, hysteresis and relay height twice, and the test ends with reason 20. Measured values in `results/offline/<test>.json`.

| Test | What | Measured |
|---|---|---|
| T1, T2 | models A and B | Ku 6.70, Tu 47.8 s; Ku 2.63, Tu 19.8 s |
| T4 to T6 | what the proposals do | above |
| T7 | plant gain times 5 and times 8 | a result at x5 (Ku 1.57); at x8 the PV guard ends the test |
| T11 | noise of +-0.3 % | h 0.94 %, Ku 5.81, Tu 52.7 s |
| T12 | output near its limit; cooling; restart | step cut or refused; as T1; result and proposal are back |
| D1 | dead time 3, 4, 6, 10 times the lag, noise 0, 0.6 and 1.2 %, PID asked for | not offered; calm PI applied, the loop settles |
| D2 | the same loops with the PID rule written by hand | swings of 37 % and 53 % peak to peak; without Td they settle |
| D3, D4 | dead time 0.25 to 1 times the lag; fast PI on a long dead time | PID offered, settles; settles |
| D5 | "settled" written by a client right after a start | the test ends (20), the valve stands; before, it was driven around the output of the LAST test |
| T13, T13a, T14 | district heating; group lock | above; the other loop does not move |

## Limits

- **Do not move the call into a slow task** (by reading): the gate of the example lets up to 10 s between two calls through, and since version 2.0.0 `LibPid` counts up to 30 s (up to 1.3 it was a P controller only above 1 s, without a message; [devlib](../devlib/README.md)). The tuner itself refuses above 1.0 s ("Called too seldom").
- **Let no client write into the tuner except through the page.** `Par.D0` and `Par.Guard` = 50 still give a relay of 0 to 100 % (offline). Closed in this version: `T_T2.Par.Grp` and `Id` no longer lift the group lock (literals in every call; G18), and `Tu`, `Ku` and `Old*` changed
  between the test and Apply or Undo do not reach the controller (second copies; G19). Before, `Tu` -50 gave `Ti` 5 s and `OldKp` 50 passed `KpMax` 20 (offline); each made the loop swing from 0 to 100 %.
- Two quick changes of the tuning from OUTSIDE the page, less than 2 s apart: the second can move the valve (the controller is
  made to follow its own output once per 2 s at most, so that a program writing `Kp` all the time does not stop the control).
- **A number written into `TrkVal` of the tuner while it tracks can reach the valve for ONE call**, when it lands between the tuner and the call of the controller (61 of about 12 700 statements; test L2d, offline): 1E11 opened the valve to 100 % for that call, in the next one it was right again. No number and infinity do nothing. The controller cannot tell such a number from the tuner's own.
- The proportional band controller has no tracking input: a new band moves its output by the change of its P part.
- **`Kp`, `Ti` and `Td` written straight into the controller's data block, past the page: not lost in 4225 writes** (`Kp` and `Ti`; repaired on 2026-12-31). Before, they were in-out parameters of the tuner: the CPU copies such
  a number in at the call and back at its end, so a write that landed in between was lost without a message. Measured on the simulated CPU, writes at random moments, 20 times real time:
  56 of 4450 lost before, 0 of 4225 now, 0 of 2224 and 0 of 2112 on a number the tuner does not share (0 of 4225 still allows 0.07 %; `results/2026-12-31-lost-writes.log`). Offline, one write before every statement of a call: lost at 1466 to 1616 of about 12 058 places before, at none of about 12 704 now (test L5, `results/2027-01-01-offline-writes-every-place.log`). Now they are inputs; the tuner says `WrKp` when it has a new value, and the
  CALLER writes it, only while the controller still holds what the tuner was given: copy these lines with the call. Keep the `HoldOk` part of the controller's call too: without it a `Kp` written while the
  tuner runs reaches the controller one call before the tuner sees it, and the output jumped by 20 % (offline). With it such a jump is left at 91 of 12 706 places of a cycle, just before the controller reads
  its own `Kp` (91 of 12 058 before; the same test and log). When a client and the page write the same number in the same cycle, one of the two wins and the page shows which (by reading).
  By reading, two things more: `TrkVal` of the tuner now carries the controller's output in every call, also when not tracking (the controller looks at it only with `TrkOn`); and `Td` is not part of the `HoldOk` comparison, so a `Td` written past the page reaches the controller in the same call without a hold.
- A value typed in the very moment the CPU copies the fields: 400 writes spread over the cycle, none lost (L3), offline only.
- The PID rule is refused by one sign in the swing, tried on models with one to four lags. `Td` typed by hand is not checked: on a loop
  with a long dead time leave it 0. Near the limit, where PID is still
  offered, it leaves less margin than the two PI rules.
- Not tested: a real valve with dead band and stiction, integrating processes such as a level, a noisy flow loop, real I/O.
- The auto-tuning of PID_Compact was not compared.
- Not built: step test, correction for uneven half cycles, integrating processes, two parameter sets, loop report.
