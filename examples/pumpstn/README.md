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

**Every input of a library block that this example does not use is assigned in every call.** An input that a call leaves out keeps for good what a client writes into it. One write of `Drv.LocRem` = FALSE let a pump run
on past the low float for the 6 hours looked at; `Drv.Sim` or a permissive kept it from starting without an alarm of that pump, level up
to 2.64 m instead of 1.22 m. Those numbers are offline (test F23, fails on the sources before). On the simulated CPU each of the 207 BOOL inputs was written once: none keeps the value (`scripts/pins.ps1`; the list of the inputs comes from `scripts/pins_list.py`). The parameters stay open to a client that may write the instance data blocks (alarm delays, service interval, limits of the deviation alarm): let no client write there except through the page.
Whether an OPC UA client may by default was not measured.

**A gap in the running feedback of a pump that is shorter than the drive's own supervision (1 s) is no stop any more.**
Before (offline), one call without it took the level controller out: beside a twin without the gap, one converter pump in control at 28 l/s, the speed was up to
10 % off and more than 1 % off for 386 s, the pump ran at full speed for 65 s, and a start was counted that never was. Now `FB_Pump` keeps a pump
as running while its feedback was there and the drive still holds its command; a longer gap is the drive's fault, as before. The drive's own start
counter (`Drv.Starts`, for the service) still counts the return. Two pumps that lose the feedback together still count as a loss of voltage
at once. On the simulated CPU (`PfF24`): a gap of one call and of 0.5 s moves the speed by at most 0.1 % and counts no start; 2 s is the drive's fault.

**A capacity baseline that was cleared is measured again.** It is made at a pump's 10th measurement only. Set to 0 after that, it stayed 0, and the capacity warning and alarm of that pump were dead until a restart of the CPU. Found when the CPU test S7 lost one of its two writes. Now a count of 10 or more
without a baseline starts again at 0. Test F25, offline: fails before, passes now; on the CPU S7 shows the normal case only, both values cleared.
So check it on your CPU: after you clear a baseline (`CapBase` := 0), `CapN` counts from the start again and `CapBase` is above 0 after ten measurements, about 6 model hours; until then no capacity warning of that pump can come.
**A pump that is already worn is then measured as good:** cleared with a rag in the pump, the new baseline was 28.2 l/s (35.0 in a clean twin) and the alarm went. **A baseline outside 0.3 to 3 times the pump's nominal flow `QNom` is thrown away and measured again** (F27; 9000 gave an alarm that stayed, 0.2 no warning any more). So `QNom` must be right within that band; a wrong baseline inside it is not found. **If `QNom` itself is wrong by more than that (m3/h typed in where l/s is meant is a factor of 3.6), every measured baseline is thrown away, for good and without a message, and the capacity is judged against the wrong `QNom`** (by reading).


**The capacity counter `CapN` stays below 30002** from the next capacity measurement on; a number written by a client stands until then. In the versions before it had no upper limit: past 32767 it wrapped to -32768, was used as an array index, and the program stopped, after about 2.2 years of running or 4.4 model hours after 32760 was written (offline; whether a real S7-1500 wraps in the same way was not measured).
If you run one of those, take this one. F26 offline, `PfF26` on the simulated CPU: counters put at 32760, ten starts of each pump later 30001, CPU in Run.

**The start of the controller takes the middle one of three values of the measurement**: the README of `examples/devlib`, "The start of `LibPid`".

**The data of the GRAPH charts is read-only for clients** (`ExternalWritable` off, set by `scripts/graph.py`). TIA's default leaves it writable, and one write can keep a sequence from stopping. That a page's write is refused was measured on the charts of `pump-sequence`, `ahu01` and `confroom`, not here; the attribute is the same.

<!-- status:start -->
## Status

TIA Portal V21, S7-PLCSIM Advanced (CPU 1511-1 PN) at 20 times real time, 2027-01-01, with device library 2.0.0, one state of the sources (04c154a3 by `scripts/srcid.py`): the 17 tests of the task, the fault tests that can be driven from outside and the check of the inputs, in ONE run on one load: **136 of 136 checks (`results/2027-01-01_4-lib-2.0.0-cpu.log`)**.
It is the fourth whole run with this version, and **three tests were changed on the way** (S6, F26, F27; why, what was shown and what not: items 11 and 12 under "History"). The program is the same in all four.
**This run loaded the program only, with no page; the pages were not built or opened with this program.** They were last walked through on 2026-12-12, on the program of that day.
The records in `results/*.txt` are of this run, without a fingerprint of their own (tables under "Fault tests" and "Tests").

Earlier runs, kept in `results/`:
- `2027-01-01-lib-2.0.0-cpu.log`, the same program: 129 of 130, S6 failed; `2027-01-01_2-lib-2.0.0-cpu.log`: 129 of 130, F26 failed. Both are faults of the tests (items 11 and 12).
- `2027-01-01_3-lib-2.0.0-void-F26-F27.log`, the same program: 129 of 136, all 7 failures in F26 and F27. **Void for these two:** the first change to them was itself wrong (a function's name taken twice, so the numbers were not written as the test says). Five lines of F26 and F27 in it say PASS and count as little, one of them on an empty list: 124 real passes, all in the other tests, none of which failed.
- `2026-12-31-cpu.log`, the program with library 1.3 (aeda95c6): 130 of 130.
- `2026-12-30-cpu.log`, the sources before (ebc12640): 126 of 132 lines. The 6 failures were faults of the tests S2, S5, N1 and S10; corrected, these four passed on a second load, 18 of 18 (`2026-12-30_2-rerun.log`). S2 and S5 could not write a note before the test was open, which printed one FAIL line more in each (so 132 lines there and 130 now); N1 read the message counter before it had cut the link; in S10 a command got lost, and the run went on into a second week that was not sampled (317 h and 13 pump-downs in place of 168 h and 7). A fourth change to the tests: the home step before each test now also clears the plant faults of `test_faults.ps1`; left standing (the rising main 3.5 times as stiff) they spoiled S2 in a run that is not shipped.
- `2026-12-30_3-cpu-incomplete-test-list.log`, the sources of 2026-12-31: 17 FAIL lines, no verdict on the program. The list of commands had left out most of the waiting steps (`PsPoll`), so long tests were checked before they had ended.
<!-- status:end -->

## Files

| File | What |
|---|---|
| `stations.json` | the stations (well, inflow, rising main, pump curve, generator, downstream), the type set values, alarm texts / priorities / delays / operator actions |
| `make_src.py` | generates `src/80_unit.scl` (all instance data blocks and the call chain) and `src/90_main.scl`; computes each pump's nominal flow and current from the curves |
| `src/08_LibFix.scl`, `14_LibAnalog.scl`, `16_LibPid.scl`, `18_LibMotorVsd.scl` | the skill's device library 2.0.0 (`examples/devlib`), copied unchanged |
| `src/30_g.scl` | types `PumpSt`, `PumpCmd`, `OvfRec`, `TlmRec`; the time base `"G"`; the overview's telemetry block `"Net"` |
| `src/36_FB_Well.scl` | `FB_Well`: plant model of one station with every test input |
| `src/40_Seq_Rag.graph` .. `48_Seq_Float.graph` | the five GRAPH sequences (text form of the skill, turned into GRAPH XML at import) |
| `src/50_FB_Pump.scl` | `FB_Pump`: the PUMP type around `LibMotorVsd` |
| `src/52_FB_FloatBk.scl` | `FB_FloatBk` (the float backup's step time) and `FB_Tlm` (telemetry of one station) |
| `src/54_FB_Station.scl` | `FB_Station`: the STATION type with `LibAnalog` (level transmitter) and `LibPid` (level controller) |
| `faults.py` -> `results/offline/` | 54 fault tests (F1..F27, L1..L5, R1..R15), run offline by the skill's `scripts/sclsim.py`; see "Fault tests" |
| `make_hmi.py` -> `hmi/*.ps1` | HMI tags, alarms and the screens, one script per `tia.sh run` command |
| `test_faults.ps1`, `fault_tags.txt` | the fault tests that run on the simulated CPU, and the list of numbers in `scripts/sclsim.py`, which F22 compares with the CPU's own |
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
- **Capacity**: after a single-pump start at full speed, flow = mean of the flow meter from 15 to 60 s after the start, only while
  the station believes the meter; baseline = median of the first ten; mean of the last ten; warning 15 %, alarm 25 %
  below the baseline.

**STATION = `FB_Station`** (three instances `S<n>`): level transmitter 4..20 mA = 0..4 m (`LibAnalog`), level
controller (`LibPid`, 200 %/m = Kp 8 on the 4 m span, Ti 600 s, output n_min..100 %), duty / assist, alternation,
speed, transmitter supervision, storm, hold, inflow estimate, overflow log, daily totals, 18 station alarms. Its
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
- **Transmitter**: signal < 3.6 or > 21 mA for 10 s (timed on the raw signal), frozen (the pumped flow changed by 5 l/s or
  more, and the level stayed within 5 mm for 180 s before and 180 s after it; a pump that stops earlier starts the second time anew; not
  judged while the overflow sensor is on or the flow meter is in doubt), contradiction (high float with the transmitter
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

**Do not move the call into a slow task** (by reading): the gate counts at most 0.5 s per call, so called less often than that all times of the program run slow, and above 1 s between two calls it stands
still without a message. The library blocks count up to 30 s between two calls since version 2.0.0 ([devlib](../devlib/README.md), "What 2.0.0 changes"); the limit here is the one of this program.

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
Six screens on the MTP1000 (1280 x 800), built by `make_hmi.py`: 689 HMI tags, 162 discrete alarms, 6 screens with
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

## Fault tests

The program was later checked against a list of 21 faults found in pumping stations built the same way (F1..F21); 16 of
them were in it. They are repaired, and so are the faults that reading the repairs brought up (R1..R14). Three more, with five tests, came from
the checks of the same station on another make of controller (F22, R8c, R8d, R10b, R10c), and F23 to F27 later. `python3 faults.py all` runs all 54 tests in
about two minutes. The tests of the 16 faults, of these three, R1..R14 and F23..F27 failed on the sources before the repair;
F10, F11, F14, F18, F20, R12b and R15 passed from the start.

**What this proves and what not**: the tests run in `scripts/sclsim.py`, which translates the SCL and GRAPH sources to C on your computer. It is not a CPU. The part that can be
driven from outside also runs on the simulated CPU (`test_faults.ps1`), on the same program as the table under "Tests"; the rest (F1 to F21, F25, L1 to L5, R2 to R7, R8b, R9 to R14 without R10b and R10c) is offline only.

| On the simulated CPU | Result |
|---|---|
| R1, R1b: a pump that is blocked, or at its start limit, over a restart of the CPU | still blocked, not started; starts of the last hour kept |
| R8c: a dip of the voltage of 3 s that its signal does not show, three and two pumps running | all come back staggered (198 s and 188 s), no drive fault; one pump alone goes into fault and the next runs |
| R8d: a pump that pulls the supply down at each start | kept out after 2 dips, alarm 1, still out after a restart of the CPU, until the operator's reset |
| R15: a dead transmitter for 900 s and 5400 s that comes back | believed again, no "frozen" |
| F24 | above |
| F26: `CapN` := 32760 in all three pumps, then ten starts each | **numbers stay in 1 to 32766**: 30001 in all three after ten starts each, CPU in Run. A single write of such a number can be lost, see item 12 under "History" |
| F27: `CapBase` := 9000, 110, 9, 0.2 and 38 l/s | **the four wrong ones are thrown away** (baseline 0 and no readings on the CPU, measuring starts again; the new one, 25 to 45 l/s, was seen offline only, capacity 100 %, no alarm); 38 l/s stays: capacity 91.8 % |
| F22: every number of the program that the CPU serves in the 13 data blocks of station 1, pump 1 and the clock (1193 of the 4801 tags served there), written out of any range: 3785 writes | the CPU ran on after each. Not written: the 2883 Bool and 6 String of these blocks. In the run of 2026-12-30 one step of the preparation gave up (`S1.leadOld not writable`: the duty pump was not set to Pump01; the test prints that and does not count it as a failure); on 2026-12-31 and 2027-01-01 it did not |
| F22g: the 499 writes into the numbers TIA keeps in the data of ONE chart (`S1_Sup`), through the simulator's interface, which passes by the write protection | **the CPU stopped 18 times, only on `RT_DATA.MAX_SACT` and `RT_DATA.OFFSETS`.** By the attribute no client can write them in this build (not measured here); whoever can (an older build, the engineering tool) stops the CPU |
| F22b: duty pump written with -1 and 32767, telemetry number with 0 and 5 | the pumps come, the telemetry goes on |
| R10b: float backup, transmitter dead AND a low float that never makes, inflow 8 l/s | one dry stop per emptying, 34 for 34, by design: running dry is then the only sign of an empty well. No pump locked, no overflow, alarm 16 |
| the same, 40 l/s for 3 h first | two pumps hold the well, no dry stop; then 36 dry stops for 35 emptyings (the last one still going on) |
| R10c: two pumps on the float backup, the main partly shut | no dry-run alarm at the high float |

One thing it let through: two names in `54_FB_Station.scl` ended in `_`. All tests passed offline while TIA refused the names and made no station block
(found at the first build, 2026-12-27). The names are changed, and the runner refuses such a name now. It still does not know every rule of the compiler.

L1..L5 test what a client can write in the middle of a cycle (every Real of the station, and the numbers used as an index,
before statements all over the cycle), and slow sums; all of them fail on the sources before. Repaired: every block works with a
checked copy of its pins and memory; the hour of the plant model and an index of the station could stop the program;
the day totals, summed in Real, were 1 to 4 % wrong and are LReal inside. Times of up to 3600 s stay in Real: the station
runs on a tick of 0.1 s, where they are about 0.1 % wrong at most.

What changed for the operator and on site:

- The flow meter is checked against the pressure of the main and the pump curves (alarm 14). While it is in doubt the
  station uses the calculated flow, and neither cleaning nor capacity measurement starts.
- No voltage at the pumps although the mains is there: alarm 15, then the staggered restart as after a mains failure.
- Low float on at a high level: alarm 16. A low float that NEVER makes: by the level the backup ends at the snore level;
  without a level the first pump that runs dry ends the emptying, the others are kept for the next filling, and alarm 16
  comes. (It was: all three pumps ran dry in turn, locked, and the well overflowed.)
- A dip of the voltage that its signal does not show: two or more pumps that lose their feedback together, none left
  running, count as a loss of voltage; they come back one after the other. One pump alone goes into fault and the next runs.
- A pump that pulls the supply down each time it starts (twice in a row such a dip within 30 s of its start) is kept out: its
  drive trips, pump alarm 1, operator reset. Only one pump at a time, so that dips with another cause never stop the
  station; a second pump with the same fault goes on pulling it down until the first is reset and in Auto.
- **Telemetry number, duty pump and sample pointer are checked before they are used as an array index.** Out of its range each stopped the program.
  The capacity counter is checked at both ends.
- A set value that is no number is refused, the last good one stays (alarm 18, pump alarm 12). A signal that is no number
  counts as failed: transmitter alarm 5, meter alarm 14 (flow calculated), pressure alarm 17, current and speed pump
  alarm 11.
- A drive that is not ready is passed over at once; it is a fault after 15 s (`FB_Pump`), so that a voltage dip does not
  leave three drives to be reset by hand. **If your drives need longer to start, make this time longer.**
- Hand operation counts for the generator's limit.
- Totals, counters, blockings and set values survive a CPU restart. **After changing numbers in `stations.json`, load with
  reinitialisation of the data blocks**: otherwise the set values kept in the CPU win over the new start values.

Accepted, not repaired: when the high float hangs AND the low float never makes while the transmitter is healthy, two
floats stand against one transmitter. Two pumps then draw the well down to 0.24 m and go on running there; the dry-run
check works only for a pump on its own, so nothing stops them. Alarm 7 is on: someone must stop them.

## Tests

`test.ps1` (on the simulator host): `PsP1` .. `PsN2` one command each; `PsS4`, `S5`, `S6`, `S7`, `S10`, `N3` as
`...Start`, `PsPoll` until `done`, `...Check`. Each test sets its own home state (all model inputs, resets, level),
writes `results/<id>.txt` with every PASS / FAIL line and its numbers; `fill_results.py` makes the table.

<!-- results:start -->
| Test | Stimulus: pass (task) | Verdict | Checks | Telling lines (from the result file) | Model time | Run |
|---|---|---|---|---|---|---|
| P1 | One pump, dry-weather inflow: starts 1.20 +- 0.02 m, stops 0.60 +- 0.02 m, speed never below n_min | PASS | 8 / 8 | start P1 at 1.201..1.201 m (t 224.1..224.2 s): start at 1.20 +- 0.02 m<br>start P2 at 1.201..1.201 m (t 943.7..943.7 s): start at 1.20 +- 0.02 m | 0.37 h (Warp 10, 0.5) | 2027-01-01 20:28 |
| P2 | Rag r = 1.0 sticky: 3 anti-ragging cycles in 30 min, then "blocked", next pump within 30 s | PASS | 5 / 5 | every cycle reversed: 3 reverse steps seen (3); speed / reverse samples 6.1744%/True 10.276%/True ...<br>next pump P2 runs 0.5928 s after the block (Pump01 SeqSec 1 s in Blocked - P2 RunSec 0.4072 s; <= 30 s) ... | 0.12 h (Warp 2) | 2027-01-01 20:28 |
| P3 | Thermal trip: stop at once, lockout after the 3rd in 24 h; seal leak: warning only | PASS | 9 / 9 | trip 1 while running (ran after 5.1 s): first reads 0.6 s after the trip: run feedback False, run command ...<br>auto reset 900..900.1 s after the contact cleared (15 min = 900 s, +- 5 s) | 0.85 h (Warp 10, 2, 1) | 2027-01-01 20:29 |
| S1 | Inflow 38 l/s: duty 1.20, assist 1.50 (10 s stagger), never three pumps | PASS | 5 / 5 | duty start at 1.20 +- 0.02 m: start P1 at 1.203..1.203 m (t 20.7..20.8 s)<br>assist start at 1.50 +- 0.02 m: add P2 at 1.500..1.500 m (t 732.5..732.5 s) (loop: done) | 0.71 h (Warp 10, 0.5) | 2027-01-01 20:29 |
| S2 | 12 cycles: duty 1-2-3-1..; hours mode picks the lowest hours; faulted pump skipped | PASS | 3 / 3 | rotation: duty pumps of 12 station starts 1-2-3-1-2-3-1-2-3-1-2-3 (expected 1-2-3-1-2-3-1-2-3-1-2-3; loop ...<br>drive fault on Pump02 (PState 2, 2 fault): duty pumps of 4 starts 1-3-1-3 (4, alternating 1 / 3), Pump02 ... | 3.39 h (Warp 20) | 2027-01-01 20:30 |
| S3 | Start limit 1/h: 4th station start withheld until 2.10 m | PASS | 5 / 5 | three station starts by three pumps 1-2-3 at about 1.20 m: 1.19 / 1.18 / 1.20 m<br>4th start (loop: done): start P1 at 2.101..2.101 m (t 2707.8..2707.9 s): withheld until 2.10 m (first read ... | 1.53 h (Warp 10, 60, 0.5) | 2027-01-01 20:30 |
| S4 | Transmitter 3.0 mA, later frozen at 1.0 m: fault in 10 s / by the high float; 2 h in 0.30..2.40 m | PASS | 4 / 4 | a) 2 h on the float backup: true level 0.2999 .. 2.3119 m in 5364 samples (task 0.30 .. 2.40; the low float ...<br>b) 2 h after the fault: true level 0.2999 .. 2.3107 m in 5036 samples (0.30 .. 2.40 as in a), 4 pump starts | 4.55 h (Warp 10, 0.5, 1) | 2027-01-01 20:34 |
| S5 | Storm: storm mode; overflow start / end within 60 s, volume within 20 % of the model | PASS | 6 / 6 | start logged 1721 s, model (water over the crest) 1719.8..1720 s: off by at most 1.2 s (<= 60)<br>end logged 5727.8 s, model 5752.9..5753.1 s: off by at most 25.3 s (<= 60; the sensor sits 2 mm above the ... | 2.24 h (Warp 10, 1) | 2027-01-01 20:33 |
| S6 | 4 h dry weather: inflow estimate within 10 % or 0.5 l/s; daily totals at midnight | PASS | 5 / 5 | inflow estimate in steady samples (no pump start / stop and no speed phase change in the 120 s window + 5 s) ...<br>inflow m3: today 1376.088 -> yesterday 1376.0912; starts: today 120 -> yesterday 120 (+0..1), today 0; run ... | 4.28 h (Warp 10, 1) | 2027-01-01 20:37 |
| S7 | Rag r = 0.4 on Pump02 after its baseline: capacity warning within 10 starts, no anti-ragging | PASS | 3 / 3 | baseline from the first 10 measurements: CapBase 34.9719 l/s (nominal 34.74 l/s: one pump alone at 100 %)<br>capacity warning at Pump02 start 8 after the rag (within 10), after 8 measurements with the rag, CapPct ... | 10.96 h (Warp 10) | 2027-01-01 20:39 |
| S8 | Mains failure at 1.0 m, back after 20 min: stop; max 1 on generator after 60 s; staggered restart | PASS | 5 / 5 | first pump (P3) on the generator 120.2 s after the loss (>= 120 = generator ready at 60 s + 60 s stable ...<br>staggered restart after the return (loop: done): P1 at 60.3 s, P2 at 90.5 s (first >= 60 s: 60 s stable mains ... | 0.37 h (Warp 10, 1) | 2027-01-01 20:31 |
| S9 | 03:00: pump-down to 0.35 +- 0.03 m or stop on current, within 180 s | PASS | 5 / 5 | pump-down started at 03:00: step Start at 10800.4 s of the day (10800 .. 10830; loop: done)<br>lowest true level 0.348 m (not below 0.32), pump P1 at 100 % (100 %) from 12 s after its start | 0.06 h (Warp 2, 0.5) | 2027-01-01 20:32 |
| S10 | 7 days at x60: VSD flush every 6 h of low-speed running; kWh/m3 0.08..0.14 | PASS | 3 / 3 | flushes 6 for 36 h of VSD running below 90 % (sampled, incl. 2.8 h at the start): one per 6 h = 5 (+- 1) ...<br>specific energy 0.0977 kWh/m3 (0.08 .. 0.14) from 611.059 kWh / 6252.7061 m3 | 169.89 h (Warp 60) | 2027-01-01 20:42 |
| S11 | High float with the transmitter at 1.0 m: float backup starts a pump, contradiction alarm | PASS | 4 / 4 | float backup started P1 0.2 s after the high float (backup step after 0.1 s; loop: done)<br>backup pump at full speed: 100 % (100) | 0.04 h (Warp 1) | 2027-01-01 20:32 |
| N1 | Link of Station 1 cut 30 min: same levels, stale + alarm within 180 s plus one call, back within 60 s | PASS | 6 / 6 | same levels as without the cut: every start at 1.20 +- 0.02 m, every stop at 0.60 +- 0.02 m (events above)<br>communication-loss alarm (station alarm 10) between 157.5 and 157.6 s after the cut (<= 180) | 0.51 h (Warp 10, 0.5, 1) | 2027-01-01 20:32 |
| N2 | Station 2 forced to 2.20 m: Station 1 holds (start 1.80) within 60 s, normal past its own 2.10 | PASS | 5 / 5 | Station 1 holds 32.8 s after Station 2 was forced to 2.20 m (<= 60; 30 s high-level alarm delay at Station 2 ...<br>duty start under the hold at 1.80 +- 0.02 m: start P1 at 1.802..1.803 m (t 288..288.1 s) | 0.29 h (Warp 1, 10, 0.5) | 2027-01-01 20:33 |
| N3 | Storm at 02:00 on Station 1, one day: Stations 2 and 3 never overflow; each balances within 5 % | PASS | 5 / 5 | Station 1 balance from its own measurements: inflow estimate 1154.2 m3 = pumped (meter) 1155.9 + overflow ...<br>Station 2 balance from its own measurements: inflow estimate 1864.3 m3 = pumped (meter) 1864.4 + overflow ... | 24.3 h (Warp 10) | 2027-01-01 20:51 |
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

11. S6 on 2027-01-01, with library 2.0.0: one of 573 steady samples was 0.705 l/s off (5.49 against 4.79, limit 0.5, "pumps none"), so the
    run had one FAIL (`results/2027-01-01-lib-2.0.0-cpu.log`, kept). **It is the test:** it read which pumps run, and the estimate 3 to 4 s of model
    time later; a pump that starts between the two makes a transient count as steady. Shown with eight runs of S6 on the blocks
    before (library 1.3) and eight on these, with the pumps read a second time behind the estimate: one sample out of tolerance, on the
    blocks BEFORE, 0.721 l/s, no pump at the first read and pump 3 at the second; the largest error of all samples without such a change was
    0.253 l/s (1.3) and 0.225 (2.0.0), of 8 821 samples. **Not shown:** the second read of the failed sample itself, for that run
    did not keep one; the cause rests on the sample of the same size. The S6 published before this version has the single read and can fail in this way:
    1 of 8 runs on 1.3, 0 of 8 on 2.0.0, and 2 of 23 with the failed run and six older ones.
    S6 now reads the pumps again, does not judge a sample with a change and counts it: 0 to 2 were seen in a run, more than 6 is a FAIL. The
    limit is as before. It still finds a wrong estimate: with a part of the estimate made 20 % too large in the program, pumps off or pumps
    running, it failed with 512 of 569 and 62 of 550 samples out (`results/2027-01-01-faulty-programs.log`). The sixteen runs: `results/2027-01-01-s6-twice-read.log`.
12. F26 on 2027-01-01, with library 2.0.0: 32760 written into `CapN` of the three pumps, and one read back 0, so the next whole run had one FAIL
    (`results/2027-01-01_2-lib-2.0.0-cpu.log`, kept). **It is the test, and a property of this program that a client should know: a single write into a
    number the program itself keeps can be lost.** `FB_Pump` copies what it keeps at the start of its call and writes it back at the end; what a
    client writes in between is gone, without an error. Counted with `CapBase`, `CapMean` and `CapN` written once into a pump, 600 times with
    each version: **21 of 600 not held with library 1.3 (the version published before), 18 of 600 with 2.0.0**, the same within chance. In 12 and 13 of them the write of
    `CapBase` was lost (the program then clears `CapN`, as designed), in 9 and 5 that of `CapN`. Written again until the value stayed: 180 of
    180 held in both (`results/2027-01-01-writes-once.log`). So **write, read back after the next call, and write again if it is not there.** These counts belong to
    the simulated CPU at 20 times real time and to the simulator's interface; on a real CPU, or with an OPC UA or HMI client, the rate was not
    measured. The inputs of `FB_Pump` (set values, `MaxStarts`, `OpReset`) are not copied back in this way. Not shown: which of the writes was lost in the failed run.
    F26 and F27 now write until the value stays, at most 3 times, and print the tries; a value that does not stay is a FAIL. F27 had the same
    gap the other way round: a wrong baseline whose write was lost looked like one thrown away.
    Both fail on a program that puts its own number back at each call; without the bound of the number F26 fails (the CPU stopped at 32767), without the
    check of the baseline F27 fails on all four wrong ones (`results/2027-01-01-faulty-programs.log`). In the run of 136 one write of `CapN` was lost again and the second held.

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
2. **Float backup in the same CPU**: `Seq_Float` and `FB_FloatBk` see the floats and whether the transmitter is believed
   (to tell a hanging high float from a real one), but the pumps they start go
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
- The fault tests that are offline only (list under "Fault tests"), on a CPU.
- Real I/O, drives, floats, panel, telemetry: everything ran on the simulated CPU with the plant model.
- Tests ran on Station 1 (and the chain in N1..N3); Stations 2 and 3 ran alongside under normal control, their
  pump protection, rag, capacity and supply sequences were not exercised on their own.
- Generator lost while pumps run on it, a second mains failure during the restart, mains back during Stabilise.
- A pump-down aborted by inflow, the pump-down request lapsing after an hour.
- A power cycle of the CPU; retention over STOP -> RUN beyond blocking, start counts and the pump kept out (R1, R1b, R8d; offline also R3, F15, F19).
- The restart in R1, R1b and R8d is shown in `results/2027-01-01-restart.log` (2027-01-01, 10 of 10 checks). `"G".Ticks` is retained and goes on over a restart (`results/2027-01-01-restart-control.log`), so the test writes a mark into an input of the plant model that is not retained: 0.25 before the stop, 0.3, its start value, after. The logs before do not show it; there the script stopped with an error unless it saw the CPU in STOP and then in RUN.
- Warp values other than 1, 5, 10, 60; the CPU cycle above sim-speed 20.
- Capacity measurement in Stations 2 and 3: seen on the alarm page, capacity warnings and alarms there during the
  chain tests (upstream pumps start and stop inside the 15..60 s window, the inflow frozen at the start is then
  wrong); S7 ran on Station 1 only.
- Two browsers on the station page at once; the alarm acknowledgement from the page by click (the list was looked
  at, see Pages).
<!-- nottested:end -->
