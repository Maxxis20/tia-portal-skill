# Wastewater pumping stations on TIA Portal: three pumps per station, three stations in a chain

A sewage pumping station with three submersible pumps (Pump01 and Pump02 on variable speed drives, Pump03 fixed
speed on a soft starter), built ONCE as a station type and a pump type and instantiated three times from
`stations.json`: Station 1 pumps into Station 2's wet well, Station 2 into Station 3, Station 3 to the treatment
plant. SCL and GRAPH for an S7-1500 (CPU 1511-1 PN) **simulated by S7-PLCSIM Advanced**, with a **plant model per
station on the same CPU** (wet well, diurnal inflow, storm, pumps on their curves against the rising main, weir,
injectable faults), a time-warp so a model week runs in 40 minutes, and WinCC Unified pages (MTP1000, 1280 x 800).
The step-wise parts are **real GRAPH sequences**: anti-ragging (per pump), supply change-over, pump-down, VSD speed
phase and float backup (per station); the pages show each one's active step, what it waits for and its step time.
Built from a written task; "the task" below means its full prompt in [PROMPT.md](PROMPT.md), with the numbers and
the pass limits of every test. Everything ran on a simulated CPU: no real I/O, drives, floats, panel or telemetry link.

**Known fault in this version:** this example has GRAPH charts; one write into their data from outside can keep a sequence from stopping (not measured here): `reference/findings.md` of the skill, section "STL, GRAPH, CEM", and the edit that closes it.

**Known fault in this version: the running feedback of a converter pump missing for ONE call takes the level controller out.** The station
takes the gap for a stop and a new start: the level controller loses its integral, the pump runs at full speed for a minute, and a start is
counted that never was (it uses up one of the 10 starts per hour). Measured offline beside a twin without the gap, one pump in control at 28 l/s
and 90 % speed: speed up to 10 % off, more than 1 % off for 386 s, full speed for 65 s, one start too many; a gap of 0.5 s does the same. Where the
pump runs in cycles (14 to 20 l/s) they shift. A gap of more than 1 s is the drive's own feedback fault,
as intended. A repair (a gap shorter than that is no stop) is made and tested offline; it comes with the next version.

**Known fault in this version: a pump's capacity baseline that is cleared is never measured again, and its capacity warning and alarm are dead from then on.** The baseline (`CapBase`) is made
only at the pump's 10th capacity measurement. If it is set to 0 (or to a value that is no number) after that, for example by a client to have a repaired pump measured anew, a warning that is up goes, `CapPct` reads 100 % and the page shows "n/a (12 of 10)".
Nothing in the program clears it, and no button of the pages; it takes a client with write access to the instance data blocks. Offline, on these sources: baseline cleared after 12 measurements, pump then fouled (rag 0.4): no warning in 25 model hours and
36 further measurements; without the write the warning came after 5.5 hours. What brings it back: write `CapN` := 0 together with `CapBase` := 0, or restart the CPU (STOP, RUN: this version keeps neither value); ten new measurements then make the
baseline, and a pump that is already worn is measured as good. Seen on the simulated CPU in the program of the next version before the repair, which has the same lines (a test cleared both values and one of the writes was lost: no warning within 12 starts); on these sources offline only. The repair (a count of 10 or more without a baseline starts again at 0) comes with the
next version.

**The bumpless start of the controller rests on one sample of the measured value:** wrong in exactly that call, the output is wrong for many minutes. Size and
conditions: the README of `examples/devlib`, "The bumpless start of `LibPid`".

**Known fault in this version: inputs of the library blocks that this example does not use are not assigned in the call.** Such an
input keeps whatever a client writes into it, for good. Each BOOL input of that kind was written once (drive of pump 1,
transmitter, level controller; station at 20 l/s): 18 of 19 writes stayed, the program itself sets only `LIC.Dir`.

- `Drv.LocRem` = FALSE on a running pump puts the drive in Local: **the pump runs on past the low float**. It was still running after
  6 hours, at 0.29 m with the float made; with no inflow it ran on at 0.2 m, dry. The station shows dry run and dry-run fault but
  does not stop it. Without the write the pump stops at 0.6 m.
- `Drv.PrcIlk2..4` or `Drv.Perm1..4` = FALSE, or `Drv.Sim` = TRUE: the pump stops, or does not start again, and stays available and
  on duty **without an alarm of that pump**. The high float starts the others: level up to 2.64 m instead of 1.22 m, no overflow in 6 h,
  station alarms high level, high float, float backup.
- `Drv.SafIlk1..4` = FALSE: the pump is out and not available, the others take over at the normal level; no alarm.
- `LT.Sim` = TRUE: the level signal stands still; alarms and float backup, level up to 2.32 m.
- No effect in these runs: `Drv.LocStart`, `Drv.LocStop`, `Drv.ResetIn`, `LT.Supp`.

It takes a client with write access to the instance data blocks: let no client write there except through the page. The pages have
buttons that write into these data blocks (mode, start, stop); whether an OPC UA client may write there by default was not
measured. Measured offline with the plant model, not on a CPU. The repair follows.

<!-- status:start -->
## Status

TIA Portal V21, S7-PLCSIM Advanced (CPU 1511-1 PN), WinCC Unified PC Runtime, 2026-12-12. First build 0 errors
(60 blocks, about 3,600 source lines of which 1,030 generated). **17 of 17 tests pass** (table under Tests). The last
two fixes (restart stagger of the supply change-over; dry-run check only for a pump running alone) came after the
first full run; the tests they touch reran on the final program (S8, S4, S9, N3); the others kept the build before.
Ten program faults were found by the tests and the page walk on the way (History).
<!-- status:end -->

## Files

| File | What |
|---|---|
| `stations.json` | the stations (well, inflow, rising main, pump curve, generator, downstream), the type set values, alarm texts / priorities / delays / operator actions |
| `make_src.py` | generates `src/80_unit.scl` (all instance data blocks and the call chain) and `src/90_main.scl`; computes each pump's nominal flow and current from the curves |
| `src/14_LibAnalog.scl`, `16_LibPid.scl`, `18_LibMotorVsd.scl` | the skill's device library (`examples/devlib`), copied unchanged |
| `src/30_g.scl` | types `PumpSt`, `PumpCmd`, `OvfRec`, `TlmRec`; the time base `"G"`; the overview's telemetry block `"Net"` |
| `src/36_FB_Well.scl` | `FB_Well`: plant model of one station with every test input |
| `src/40_Seq_Rag.graph` .. `48_Seq_Float.graph` | the five GRAPH sequences (text form of the skill, turned into GRAPH XML at import) |
| `src/50_FB_Pump.scl` | `FB_Pump`: the PUMP type around `LibMotorVsd` |
| `src/52_FB_FloatBk.scl` | `FB_FloatBk` (the float backup's step time) and `FB_Tlm` (telemetry of one station) |
| `src/54_FB_Station.scl` | `FB_Station`: the STATION type with `LibAnalog` (level transmitter) and `LibPid` (level controller) |
| `make_hmi.py` -> `hmi/*.ps1` | HMI tags, alarms and the screens, one script per `tia.sh run` command |
| `test.ps1`, `fill_results.py`, `results/` | the tests (one result file each) and the table below |
| `DESIGN.md` | the member names the pages and the tests use |
| `SKILL_NOTES.md` | what this example taught the skill |

## Build and run

```
python3 make_src.py                          # src/80_unit.scl from stations.json
scripts/tia.sh start; scripts/tia.sh sim-start
scripts/tia.sh build <this folder> pumpstn   # 60 blocks, 0 errors
scripts/tia.sh sim-on pumpstn 192.168.10.1; scripts/tia.sh load
scripts/tia.sh hmi                           # the panel; then the hmi scripts in the order of make_hmi.py's docstring
scripts/tia.sh run - 900 < hmi/hmi_tags1.ps1 ...  # tags, alarms, Network, Station, KPI, Trends, Styles, Alarms
scripts/tia.sh hmi-start                     # the hand step "encrypted transfer" of a new panel first (SKILL.md)
scripts/tia.sh sim-speed 20                  # tests: copy test.ps1 to the machine, dot-source it, call PsP1 ...
```

## The types

**PUMP = `FB_Pump`** (nine instances `S<n>P<p>`), around the library drive `LibMotorVsd` (member `Drv`: modes Off /
Man / Auto, start / stop, feedback supervision, overload trip, speed reference and ramp). The fixed-speed pump uses
the same drive type with its speed held at 100 % and no reverse. The block adds:
- **Protection**: thermal trip (the drive's overload input) stops at once; auto reset 15 min after the contact
  clears; 3 trips in 24 h = lockout until the operator resets. Seal leak: warning only. Dry run: current below 50 %
  of the expected current at this speed (baseline x n^3) for 10 s at speed >= n_min, only below the duty start level
  (see Deviations), or the low float while running -> stop, retry after 10 min, the third time a fault.
- **Start limits**: 10 starts per rolling hour (ring of start times on the model clock), minimum run 120 s, minimum
  rest 180 s. A limited pump is skipped for duty unless the level is above the high alarm or the high float is on.
- **Anti-ragging** (`Seq_Rag`, GRAPH, one per pump): blockage = flow below 50 % of the baseline for 30 s at speed
  >= 95 % with current >= 80 % of baseline. Steps: 1 Normal -> 2 Stopping (drive off) -> 3 Rest (15 s) -> 4 Reverse
  (VSD, 10 s at 30 %) -> 5 RevStop -> 6 Flush (100 % for 60 s) -> 1. Fixed pump: Rest -> Flush (a restart). Three
  cycles in 30 min, then the next detection goes to 7 Blocked (fault, the next pump takes over, operator reset).
- **Counters**: run hours (total, today), starts (total, last hour, today), m3 (meter while alone, else split by
  baseline x speed), kWh, anti-ragging cycles.
- **Capacity**: after a single-pump start at full speed, flow = area x level drop from 15 to 60 s + the inflow
  estimate frozen at the start; baseline = median of the first ten; mean of the last ten; warning 15 %, alarm 25 %
  below the baseline.

**STATION = `FB_Station`** (three instances `S<n>`): level transmitter 4..20 mA = 0..4 m (`LibAnalog`), level
controller (`LibPid`, 200 %/m = Kp 8 on the 4 m span, Ti 600 s, output n_min..100 %), duty / assist, alternation,
speed, transmitter supervision, storm, hold, inflow estimate, overflow log, daily totals, 13 station alarms. Its
sequences, each a GRAPH instance per station called right after it:

| Sequence | Steps (S_NO) | Waits for |
|---|---|---|
| `Seq_Supply` | 1 Normal, 2 NoSupply, 3 Stabilise, 4 Release, 5 Generator, 6 Transfer | mains lost; mains or generator ready; supply stable 60 s; one pump released per 30 s up to 3 (mains) or `gen_max_pumps` (generator); mains back -> Transfer (pumps stopped, switch moved 2 s) -> Stabilise |
| `Seq_PDown` | 1 Idle, 2 Start, 3 Down, 4 Stop | 03:00 (or operator) with the station idle and a pump ready; pump at 100 %; snore level 0.35 m, current < 70 % of baseline for 5 s, 180 s or an abort; pump stopped |
| `Seq_Speed` | 1 None, 2 Full, 3 Ctrl, 4 Flush, 5 Forced, 6 HeldMin | a VSD running; 60 s at 100 % after each start; PI level control; flush 180 s at 100 % after 6 h of running below 90 %; storm / float backup / pump-down / transmitter fault = 100 %; downstream hold = n_min |
| `Seq_Float` | 1 Off, 2 One, 3 Two | high float -> one pump; still high after 120 s -> two; low float -> off. Sees only the floats |

- **Duty / assist**: duty at 1.20 m, assist at 1.50 m once the duty pump has run 60 s at 100 %, second assist at
  1.80 m; starts 10 s apart, stops 5 s apart (last started first), common stop 0.60 m. The duty moves on every
  station start (1-2-3-1) or to the available pump with the fewest hours (`AltHours`).
- **n_min** from the self-cleansing velocity: Q_min = 0.7 m/s x pi D^2 / 4, n where one pump gives Q_min at the stop
  level (worst static head), + 2 %: Station 1 22.0 l/s, 84.0 %; Station 2 34.4 l/s, 82.8 %; Station 3 79.1 %.
- **Transmitter**: signal < 3.6 or > 21 mA for 10 s (timed on the raw signal), frozen (change < 5 mm in 10 min with
  a pump at full speed, paused while the overflow sensor is on), contradiction (high float with the transmitter
  below 2.0 m for 2 s). Then the level control stops and the float backup alone runs the well. The float backup
  also starts on the high float while the transmitter is healthy; then it only adds pumps.
- **Storm**: above 1.80 m with all available pumps running and the level still rising for 5 min; all pumps 100 %,
  alarm; ends below 1.20 m. **Overflow**: sensor 10 s on = start, 60 s off = end; volume = integral of
  1.84 x 1.0 x (L - 2.70)^1.5 from the transmitter; with the transmitter failed, the event is flagged "no level".
- **Downstream hold**: the next station's high-level alarm (from telemetry, younger than 300 s): duty start 1.80 m,
  assists blocked, VSD at n_min; ends at the own 2.10 m and stays off until the level is back below 1.20 m.
- **Inflow estimate**: all pumps off: area x the regression slope of the level over 120 s (25 samples, 5 s);
  pumping: the meter's mean over the same window + area x the level change over it (a volume balance).

## Time base

`"G".Dts` = CPU seconds of the 100 ms tick x `"G".Warp` (1..120, buttons x1 / x10 / x60 on the pages). The model and
every timer of the program use it. The tests also run the simulated CPU at 20x (`tia.sh sim-speed 20`): Warp 10 =
200x real time (one-second model steps, used for every test with a level tolerance), Warp 60 = 1200x (S10, 7 days in
about 40 minutes). The library blocks' own times are scaled per tick (drive ramp x Warp, analog filter / Warp, PID
integral time / Warp); their feedback supervision stays in CPU seconds (the model answers within one tick).

## Binding scheme

One instance set per station, named by its id: `S<n>W` (model), `S<n>` (station), `S<n>_Sup` / `_Pd` / `_Spd` /
`_Flt` (sequences), `S<n>_FltT`, `S<n>_Tlm`, `S<n>P<p>` and `S<n>P<p>_Rag` (pumps). The generated `FB_Unit` wires them
in this order each tick: model (with the upstream stations' pumped flow as its `Qup`), float backup, station (pump
states in `P[1..3]`, field signals, the sequences' steps, the downstream station's telemetry), the station's three
sequences, each pump (`Cm` = `S<n>.Cmd[p]`, field signals) and its anti-ragging sequence, telemetry. HMI tags are
`S<n>_<member>` and `S<n>P<p>_<member>`, so one page and one pump view serve every station by building tag names
at run time.

## Adding a station or a pump

- **A station**: one entry in `stations.json` (id, well, inflow, main, pump curve, generator, `down`), `python3
  make_src.py`, `tia.sh sources`, `tia.sh load`, `python3 make_hmi.py` and the HMI scripts. The overview's arrays
  (`"Net"`, three stations) and the Network page's tiles are sized for three: widen `"Net"` in `src/30_g.scl` first
  (the generator refuses more than three until then).
- **A pump**: `FB_Station` is written for three pumps (`P`, `Cmd`, the drawing): a fourth needs the arrays and the
  page widened; `make_src.py` refuses another count.

## Telemetry and the overview

Each station's `FB_Tlm` sends its record (level, state, pumps, flow, pressure, high alarm, hold, alarm count and
highest priority, daily totals) into `"Net".Rx[n]` on change (level 5 cm, any state) and as a 60 s heartbeat, unless
the link is cut (`"Net".Cut[n]`). The overview ages each record; stale after 180 s (station alarm 10). The upstream
station's hold reads the downstream record. Local first: a station's control never waits for it.

## Pages

<!-- pages:start -->
Six screens on the MTP1000 (1280 x 800), built by `make_hmi.py`: 689 HMI tags, 129 discrete alarms, 6 screens with
22..303 items. Walked through in the browser at Warp 10 (real-time CPU), pictures below (browser frame cut off).

- **Network**: three station tiles along the mains to the treatment plant: level bar with the high alarm mark,
  state, pumps coloured by state, flow, pressure, m3 and kWh today, alarm lamp by the highest priority, data age;
  a stale tile greys out. Everything on it comes over telemetry (`"Net"`). Open Station n.
- **Station** (ONE page for all stations, S1 / S2 / S3 buttons): the wet well in section with the water as a fill,
  every level mark with its value, the two floats on their cables (tilted when the water lifts them), inlet sewer,
  weir, three risers with check valves (green while open) and flow marks only on a running pump's riser, the rising
  main with flow and pressure, mains / generator / power lamps. Cards: station state, lead pump, inflow, pumped
  today, kWh/m3, pump-down now / reset / alternation; the level controller (set value, output, n_min, speed set,
  phase); the four station sequences as step chips with the active step, its time and what it waits for.
- **Pump view** (ONE view for all nine pumps, opened by a tap on a pump): state, mode Off / Man / Auto, start / stop
  in Man, speed +- 5 %, reset; speed, current, kW, run hours, starts (last hour of the limit / today / total), current against
  the expected, pumped today; capacity mean against baseline as a bar with the -25 % / -15 % marks, last and
  baseline, measurements; the anti-ragging sequence as chips with what it waits for; waits (minimum rest, thermal
  reset, dry-run retry, running for), thermal trips in 24 h, dry-run stops, the pump's active alarms.
- **KPI**: per station m3, kWh, kWh/m3, inflow (today / yesterday), inflow now, run hours, starts, overflows,
  pump-downs, flushes; the overflow log per station (start, end, duration, m3, newest first).
- **Trends**: level and rising-main flow of the three stations (the trend control shows what the page saw while
  open: the panel keeps no data log), capacity per pump as bars against the baseline.
- **Alarms**: the alarm list (text with `[priority] station pump: cause`, raise time, state), acknowledgement in its toolbar.
  The operator action of `stations.json` is set as the alarm's info text; the list refused an info-text column, so it
  is not shown there (not checked further).
- **Styles**: three numbered versions of the well picture side by side (1 light section, used; 2 dark high
  contrast; 3 outline): the choice is open.

![Network overview](shots/network.png)
![Station 1, one pump in level control](shots/station1.png)
![Station 2](shots/station2.png)
![Pump view, Station 1 Pump01 running](shots/pump-s1p1.png)
![Pump view, Station 2 Pump03 waiting for the thermal auto reset](shots/pump-s2p3-thermal.png)
![KPI page with the overflow log](shots/kpi.png)
![Trends and capacity bars](shots/trends.png)
![Alarm list](shots/alarms.png)
![Three style versions](shots/styles.png)
<!-- pages:end -->

## Tests

`test.ps1` (on the simulator host): `PsP1` .. `PsN2` one command each; `PsS4`, `S5`, `S6`, `S7`, `S10`, `N3` as
`...Start`, `PsPoll` until `done`, `...Check`. Each test sets its own home state (all model inputs, resets, level),
writes `results/<id>.txt` with every PASS / FAIL line and its numbers; `fill_results.py` makes the table.

<!-- results:start -->
| Test | Stimulus: pass (task) | Verdict | Checks | Telling lines (from the result file) | Model time | Run |
|---|---|---|---|---|---|---|
| P1 | One pump, dry-weather inflow: starts 1.20 +- 0.02 m, stops 0.60 +- 0.02 m, speed never below n_min | PASS | 8 / 8 | start P1 at 1.201..1.201 m (t 232.6..232.6 s): start at 1.20 +- 0.02 m<br>start P2 at 1.201..1.201 m (t 949.6..949.7 s): start at 1.20 +- 0.02 m | 0.37 h (Warp 10, 0.5) | 2026-12-12 13:33 |
| P2 | Rag r = 1.0 sticky: 3 anti-ragging cycles in 30 min, then "blocked", next pump within 30 s | PASS | 5 / 5 | every cycle reversed: 3 reverse steps seen (3); speed / reverse samples 6.1352%/True 10.1607%/True ...<br>next pump P2 runs 0.5732 s after the block (Pump01 SeqSec 1 s in Blocked - P2 RunSec 0.4268 s; <= 30 s) ... | 0.12 h (Warp 2) | 2026-12-12 13:34 |
| P3 | Thermal trip: stop at once, lockout after the 3rd in 24 h; seal leak: warning only | PASS | 9 / 9 | trip 1 while running (ran after 4.1 s): first reads 0.8 s after the trip: run feedback False, run command ...<br>auto reset 899.8..899.9 s after the contact cleared (15 min = 900 s, +- 5 s) | 0.85 h (Warp 10, 2, 1) | 2026-12-12 13:34 |
| S1 | Inflow 38 l/s: duty 1.20, assist 1.50 (10 s stagger), never three pumps | PASS | 5 / 5 | duty start at 1.20 +- 0.02 m: start P1 at 1.203..1.203 m (t 17.6..17.6 s)<br>assist start at 1.50 +- 0.02 m: add P2 at 1.500..1.500 m (t 717.6..717.7 s) (loop: done) | 0.71 h (Warp 10, 0.5) | 2026-12-12 13:34 |
| S2 | 12 cycles: duty 1-2-3-1..; hours mode picks the lowest hours; faulted pump skipped | PASS | 3 / 3 | rotation: duty pumps of 12 station starts 1-2-3-1-2-3-1-2-3-1-2-3 (expected 1-2-3-1-2-3-1-2-3-1-2-3; loop ...<br>drive fault on Pump02 (PState 2, 2 fault): duty pumps of 4 starts 1-3-1-3 (4, alternating 1 / 3), Pump02 ... | 3.33 h (Warp 20) | 2026-12-12 13:35 |
| S3 | Start limit 1/h: 4th station start withheld until 2.10 m | PASS | 5 / 5 | three station starts by three pumps 1-2-3 at about 1.20 m: 1.19 / 1.20 / 1.18 m<br>4th start (loop: done): start P1 at 2.101..2.101 m (t 2694.1..2694.2 s): withheld until 2.10 m (first read ... | 1.65 h (Warp 10, 60, 0.5) | 2026-12-12 13:35 |
| S4 | Transmitter 3.0 mA, later frozen at 1.0 m: fault in 10 s / by the high float; 2 h in 0.30..2.40 m | PASS | 4 / 4 | a) 2 h on the float backup: true level 0.2999 .. 2.312 m in 4530 samples (task 0.30 .. 2.40; the low float ...<br>b) 2 h after the fault: true level 0.2999 .. 2.3106 m in 4348 samples (0.30 .. 2.40 as in a), 5 pump starts | 4.4 h (Warp 10, 0.5, 1) | 2026-12-12 14:12 |
| S5 | Storm: storm mode; overflow start / end within 60 s, volume within 20 % of the model | PASS | 6 / 6 | start logged 1724.1 s, model (water over the crest) 1722.9..1723.2 s: off by at most 1.2 s (<= 60)<br>end logged 5728.9 s, model 5753.8..5754.2 s: off by at most 25.3 s (<= 60; the sensor sits 5 mm above the ... | 2.11 h (Warp 10, 1) | 2026-12-12 13:43 |
| S6 | 4 h dry weather: inflow estimate within 10 % or 0.5 l/s; daily totals at midnight | PASS | 5 / 5 | inflow estimate in steady samples (no pump start / stop and no speed phase change in the 120 s window + 5 s) ...<br>inflow m3: today 479.1587 -> yesterday 479.1614; starts: today 37 -> yesterday 37 (+0..1), today 0; run hours ... | 4.11 h (Warp 10, 1) | 2026-12-12 13:44 |
| S7 | Rag r = 0.4 on Pump02 after its baseline: capacity warning within 10 starts, no anti-ragging | PASS | 3 / 3 | baseline from the first 10 measurements: CapBase 35.0528 l/s (nominal 34.74 l/s: one pump alone at 100 %)<br>capacity warning at Pump02 start 8 after the rag (within 10), after 8 measurements with the rag, CapPct ... | 10.74 h (Warp 10) | 2026-12-12 13:46 |
| S8 | Mains failure at 1.0 m, back after 20 min: stop; max 1 on generator after 60 s; staggered restart | PASS | 5 / 5 | first pump (P2) on the generator 120.4 s after the loss (>= 120 = generator ready at 60 s + 60 s stable ...<br>staggered restart after the return (loop: done): P3 at 60.4 s, P1 at 90.6 s (first >= 60 s: 60 s stable mains ... | 0.37 h (Warp 10, 1) | 2026-12-12 13:39 |
| S9 | 03:00: pump-down to 0.35 +- 0.03 m or stop on current, within 180 s | PASS | 5 / 5 | pump-down started at 03:00: step Start at 10800.4 s of the day (10800 .. 10830; loop: done)<br>lowest true level 0.3482 m (not below 0.32), pump P1 at 100 % (100 %) from 12 s after its start | 0.06 h (Warp 2, 0.5) | 2026-12-12 14:12 |
| S10 | 7 days at x60: VSD flush every 6 h of low-speed running; kWh/m3 0.08..0.14 | PASS | 3 / 3 | flushes 5 for 34.1 h of VSD running below 90 % (sampled, incl. 3.2 h at the start): one per 6 h = 5 (+- 1) ...<br>specific energy 0.0983 kWh/m3 (0.08 .. 0.14) from 613.6704 kWh / 6242.1299 m3 | 169.65 h (Warp 60) | 2026-12-12 13:57 |
| S11 | High float with the transmitter at 1.0 m: float backup starts a pump, contradiction alarm | PASS | 4 / 4 | float backup started P1 0.2 s after the high float (backup step after 0.1 s; loop: done)<br>backup pump at full speed: 100 % (100) | 0.04 h (Warp 1) | 2026-12-12 13:37 |
| N1 | Link of Station 1 cut 30 min: same levels, stale + alarm within 180 s, back within 60 s | PASS | 6 / 6 | same levels as without the cut: every start at 1.20 +- 0.02 m, every stop at 0.60 +- 0.02 m (events above)<br>communication-loss alarm (station alarm 10) between 177.9 and 178 s after the cut (<= 180) | 0.51 h (Warp 10, 0.5, 1) | 2026-12-12 13:37 |
| N2 | Station 2 forced to 2.20 m: Station 1 holds (start 1.80) within 60 s, normal past its own 2.10 | PASS | 5 / 5 | Station 1 holds 32.7 s after Station 2 was forced to 2.20 m (<= 60; 30 s high-level alarm delay at Station 2 ...<br>duty start under the hold at 1.80 +- 0.02 m: start P1 at 1.802..1.803 m (t 287.1..287.2 s) | 0.29 h (Warp 1, 10, 0.5) | 2026-12-12 13:38 |
| N3 | Storm at 02:00 on Station 1, one day: Stations 2 and 3 never overflow; each balances within 5 % | PASS | 5 / 5 | Station 1 balance from its own measurements: inflow estimate 1153.3 m3 = pumped (meter) 1153.7 + overflow ...<br>Station 2 balance from its own measurements: inflow estimate 1862.3 m3 = pumped (meter) 1860.4 + overflow ... | 24.17 h (Warp 10) | 2026-12-12 14:15 |
<!-- results:end -->

### History (what the tests found)

<!-- history:start -->
Program faults the tests found, fixed, and the tests rerun:

1. The pump-down started right after the load at 08:00: the first tick saw a time-of-day crossing of 03:00 from 0.
   Now a jump of the clock is no crossing.
2. S4: the signal fault came after 10.2 s: the library's own 0.5 s CPU-time debounce sat before the 10 s delay.
   The 10 s are now timed on the raw mA signal.
3. S5: storm mode never came: at the high float (2.30 m) the float backup's pump count REPLACED the level control's
   and stopped two of three pumps. The backup now only adds pumps.
4. S7: no capacity measurement in 53 model hours: the window was discarded while the VSD ramped up (speed < 99 %
   in its first seconds). The speed is now checked from 15 s on.
5. S6: one sample in 516 was 11 % off while pumping: the regression slope is biased while the PI moves the speed.
   Pumping now uses a volume balance over the window.
6. S5: two samples at the start of storm mode were below 100 %: the speed followed the new step one tick late.
   Forced 100 % now acts in the tick the condition comes.
7. N2: the hold ended early: the test's constant forced level at Station 2 tripped Station 2's own frozen-
   transmitter check, which dropped its high-level alarm. The model's forced level now carries a 1 cm wave.
8. N2 trace: with the fixed pump running, the PI took the VSD pumps to about 90 %, where on Station 1's long main
   they run at shut-off (no flow, low current) and the dry-run check stopped them. The current check now works only
   below the duty start level.
9. S8: the second pump on the mains restarted 29.8 s after the first: the 30 s were counted from the release step,
   not from the first pump's actual start. Fixed.
10. Seen on the alarm page after the chain tests: Station 3 Pump02 "dry run fault" (three dry-run stops) at a low
    level with the fixed pump running beside it: the same shut-off as in 8, below the duty start. The low-current
    check now also needs the pump to run alone; S4, S9 and N3 reran after it.

Test script faults (reads that straddled a program tick, a stale time-of-day in the midnight read) were fixed in
`test.ps1` without changing a pass limit; four faults found by reading the program while writing the tests (flush cut
off at the stop level, the backup's own low-float stop counted as a dry run, the overflow sensor 5 mm above the
crest, the hold flapping at 2.10 m) were fixed before the first run of those tests.
<!-- history:end -->

## Deviations from the task

<!-- deviations:start -->
1. **Telemetry inside one CPU**: one `FB_Tlm` per station writing into an overview block (on change + 60 s
   heartbeat, link switch, age, stale), not MQTT or S7 communication between three controllers: the bench has one
   simulated CPU. An S7-1500 has no MQTT client built in (the skill's `examples/mqtt-publish` has one in SCL).
2. **Float backup in the same CPU**: `Seq_Float` and `FB_FloatBk` see only the floats, but the pumps they start go
   through the station's pump choice and the pump blocks; a PLC that stops stops the backup too (on a real
   station: a relay circuit).
3. **Dry-run check by current only with the pump running alone and below the duty start level** (1.20 m), against
   the expected current at the speed (baseline x n^3): on a long main a VSD pump beside the fixed one sits at
   shut-off at about 90 % (check valve shut, low current) with plenty of water; the task's rule alone stopped it.
   The low float stops a pump in every case. Not solved: the shared VSD speed lets a VSD pump idle at shut-off
   beside the fixed pump (energy, not safety); a minimum speed that depends on the pumps running would fix it.
4. **n_min 84 %** for Station 1 (82 % + the task's own 2 % margin; the task writes "about 82 %").
5. **The fixed-speed pump** uses the library's VSD drive type with the speed held at 100 % (one pump type).
6. **Alarm delays and the pump alarms** live in the PLC (delay on the model clock, `stations.json`); the WinCC
   alarms trigger on the delayed bits, the text prefixed `[1]`, `[2]`, `[3]` (the list shows it); the script also sets
   the alarm's Priority property (1 -> 12, 2 -> 8, 3 -> 4), not checked on the page (no priority column chosen).
7. **Capacity trend over 30 days**: not built (no data log on the panel); the trends page shows each pump's mean
   against its baseline as bars, the pump view the last ten measurements.
8. **Pumped volume per pump** split by baseline x speed, not by the measured baseline alone.
9. **Station selection on the pages**: kept per browser in a hidden item; a tap on a Network tile passes it through
   an internal tag (see Pages).
10. **Stretch (tariff-aware pumping)**: not built.
<!-- deviations:end -->

## Not tested, not proven

<!-- nottested:start -->
- Real I/O, drives, floats, panel, telemetry: everything ran on the simulated CPU with the plant model.
- Tests ran on Station 1 (and the chain in N1..N3); Stations 2 and 3 ran alongside under normal control, their
  pump protection, rag, capacity and supply sequences were not exercised on their own.
- Generator lost while pumps run on it, a second mains failure during the restart, mains back during Stabilise.
- A pump-down aborted by inflow, the pump-down request lapsing after an hour.
- Retention over CPU STOP -> RUN or a power cycle (the library's retain is proven in `examples/devlib`; the pump
  and station counters here are not `RETAIN`).
- Warp values other than 1, 5, 10, 60; the CPU cycle above sim-speed 20.
- Capacity measurement in Stations 2 and 3: seen on the alarm page, capacity warnings and alarms there during the
  chain tests (upstream pumps start and stop inside the 15..60 s window, the inflow frozen at the start is then
  wrong); S7 ran on Station 1 only.
- Two browsers on the station page at once; the alarm acknowledgement from the page by click (the list was looked
  at, see Pages).
<!-- nottested:end -->
