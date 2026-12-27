# Office floor of conference rooms (TIA Portal V21, S7-1500 on PLCSIM Advanced, WinCC Unified)

Eight conference rooms CR101..CR108 on one simulated CPU 1511-1 PN, together with the air handling unit AHU01
that supplies them (its sources in `ahu01/src`). One room program (`FB_Room`, SCL) is instantiated per room from
`rooms.json` by a generator; a plant model per room (`FB_RoomSim`) closes every loop, and CR105 takes its
temperature from a live Modbus TCP room sensor. The floor's start / stop order is a GRAPH sequence (`Seq_Floor`).
The prompt a stranger would give their agent for this: [PROMPT.md](PROMPT.md).

**Known fault in this version: one wrong sample of an input disturbs the air handling unit (`ahu01/src/40_ahu.scl`), in two ways.**

- **The end switch "open" of a damper (FZ01 or FZ02) reads wrong for ONE call (0.1 s): both fans stop** and start again from their
  lowest speed. The supply fan goes from 45.9 to 20 % and is more than 1 % off for 125 s, the supply duct pressure falls from 79 to 38 Pa and is
  more than 1 Pa off for 166 s, and each fan counts a start. The rooms' air boxes work on that pressure.
- **Whether a start pre-heats is decided from ONE sample of the outdoor sensor.** If it reads 15 degC in the call in which the start is given, the
  pre-heat is left out: at -10 degC outdoors the supply air falls to 7.2 degC (19.4 with the pre-heat), at -20 degC the freeze protection
  trips the unit, which then stands until a Reset.

Measured in an offline simulator (it ships with the next version), the unit alone with its plant model, not on a CPU. The repair
comes with the next version.

**Known fault in this version: a wrong room temperature INSIDE the sensor range (0 to 50 degC) disturbs the room controllers
for minutes.** There are two ways:

- **One call is enough to move the integral.** One call (100 ms) with a value 10 K too low, at a cooling load of 17 %: the cooling
  valve then stood up to 83 % too far open, more than 5 % off for 5.3 minutes, the room 3.2 K away. One call 10 K too high at
  66 % heating: 34 % too far open, 3 minutes. 3 K was enough at 17 % cooling (43 %).
- **A wrong value that is held lets the other valve take over**, and the controller that was at work loses its integral. It took
  1.5 s at 10 K off, 2 s at 8 K, 3 s at 6 K, 10 s at 5 K. CR105 reads its bus sensor every 2 s: there ONE bad read is
  enough. Heating at 66 % closed, up to 66 % below a plain PI controller for 3.3 minutes, the room 2.3 K away;
  cooling at 51 % the same, 3.9 minutes, 2.0 K.

These times belong to the bench model, whose room is fast (time constant 5 minutes); a real room takes longer. A value outside the
range, or one with a bad status, IS handled: the last good value holds, after 5 s the safe positions. The spike tests below use
-40 degC and could not see this. `FB_PI` in `ahu01/src` has the first way too: one call 10 K off moves a coil valve from 10 to 20 %.
Measured offline, on the block and its model beside a plain PI controller, not on a CPU. The repair follows.

Status 2026-12-10: program and floor tested on the simulator: one uninterrupted full run on the build before the last
change incl. the redeploy test T22a/b, the changed and new tests on the current build (results below); floor page and room view running in the browser; screenshots in `shots/`
(list under "Page"). Room-view button write proven by a click on the page: CO2 set value `+50` in the CR101 view ->
`"CR101".CO2_SP` 800 -> 850 with `"CR103".CO2_SP` unchanged, `-50` -> 800.

## What was asked

- One repeatable room program: room sensor (temperature, RH, CO2, PIR), VAV box, heating and cooling radiators
  with valves; occupied / standby / unoccupied modes, a heating - dead band - cooling sequence that never opens both
  valves, CO2 / RH / cooling demand on the airflow, overrides, a condensation guard, alarms with inhibits, operator
  set values that survive a restart and a redeploy. Tested on one room first.
- A floor of eight rooms, each with its own bindings, one of them on a live sensor; min / avg / max aggregates
  over good values only; a weekly schedule with holidays on local time with daylight saving.
- AHU01 on the same CPU as the supply: its supply air temperature and duct pressure reach every room, the floor
  requests it (also for a room occupied after hours, with a run-on), and a trim and respond duct pressure reset
  that leaves rogue zones out.
- A start / stop sequence for the floor in GRAPH.
- A WinCC Unified floor page and ONE room view shared by all rooms, chosen per operator station.
- Tests with numbers for every requirement, each setting its own stage and restoring it, and an honest README.

The full list, as a prompt: [PROMPT.md](PROMPT.md).

## Files

| file | what |
|---|---|
| `rooms.json` | the floor: rooms (seats, area, airflow limits, place on the plan, bindings), sensors, defaults |
| `lib/48_room_lib.scl` | small blocks: FB_RoomPI (PI with tracking and the release rule), FB_Flat (flat-line warning), FB_Delay (on / off delay) |
| `lib/49_FB_RoomWatch.scl` | test rig, one instance per room (`CR101_W` ...): stopwatches in the CPU from each delay's own condition edge to its effect, and a record of the first minute after a start (valves, fault cycles) |
| `lib/50_FB_Room.scl` | the room: modes, set values, sequence heating / dead band / cooling with interlock, airflow demand (CO2, RH, cooling assist), sensor checks, condensation guard, alarms with inhibits, rogue zone |
| `lib/52_FB_RoomSim.scl` | room model: heat balance, CO2 and moisture from people diluted by airflow, RH from moisture content and temperature (Magnus), VAV box on duct pressure; test inputs |
| `lib/54_FB_Schedule.scl` | weekly table with holidays, local time with daylight saving (`RD_LOC_T`); `FB_PressReset` (trim and respond) |
| `lib/55_FB_MbCall.awl`, `lib/56_FB_MbSensor.scl` | Modbus TCP client (MB_CLIENT in an STL wrapper), read every 2 s, status and age |
| `lib/58_Seq_Floor.graph` | GRAPH: Idle -> Request -> Hold (5 min) -> Released -> RunOn -> Idle |
| `make_src.py` | writes `src/`: AHU01 sources + lib + `60_db_<name>.scl` (one file per instance data block: room, model, sensor, schedule, reset, sequence; an unchanged file is not imported again) + `62_floor.scl` (FB_Floor: calls, bindings, aggregates, sequence, reset) + Main. `--only CR103` = a floor of one room |
| `cpu_time.ps1` | the CPU's time zone (UTC+2 with EU daylight saving) and its switch hours; run before a load |
| `make_hmi.py` -> `hmi_*.ps1` | WinCC Unified: tags, alarms, floor page in three parts, the room view (`HMI.md`) |
| `test.ps1`, `TESTS.md` | the tests (one function per test, pass / fail with numbers, state saved and restored) |
| `SKILL_NOTES.md` | what the skill lacked or got wrong, with proposed text |

## Build and run

```sh
CONFROOM_ROOMSENSOR_IP=a.b.c.d python3 make_src.py     # src/ from rooms.json, with the live sensor's real address
tia.sh build examples/confroom ConfRoom                # project, CPU, compile (first time; later: tia.sh sources)
tia.sh run - < examples/confroom/cpu_time.ps1          # time zone and daylight saving hours
tia.sh sim-on confroom 192.168.10.1; tia.sh load          # the simulator's test network (tia.sh net)
python3 make_hmi.py; tia.sh hmi; then the hmi_*.ps1 files in HMI.md's order; StartScreen 'Floor'; tia.sh hmi-start
vm.sh put test.ps1 and rooms.json; tia.sh sim-speed 20; tia.sh sim ". '<dir>\test.ps1'"; one test per call
```

- **AHU01's sources**: `make_src.py` takes them from `ahu01/src` next to it (a copy in the published example), else
  from `../ahu01/src` (an `ahu01` example beside this one).
- **The live sensor's address** comes from the environment, never from a file: `rooms.json` holds `192.0.2.10`, a
  documentation address. The tested build used a port proxy on the simulator PC, so the address given was the
  simulator's own address on its test network (see "Not tested" below). Without a sensor the build still runs: CR105
  shows a sensor fault once the sensor's value is older than its stale time (30 s).
- **AHU01's own screens** are not part of this example. The floor header's AHU01 button opens the screen
  `Overview` of a separate AHU01 example (not published here yet); without those screens in the HMI the button
  does nothing. With that example at hand: run its screen parts (overview, sequences, trend, pops, test; not its Alarms part, which would
  replace the floor's) before setting the start screen.

Adding a room: one entry in `rooms.json`, `make_src.py`, `tia.sh sources`, `tia.sh load sw` (keeps the operator
values); `make_hmi.py` and the screen files for the page. The tests read the room list from `rooms.json`.

## Results

**Current build** (linked inputs with a status, no start values for the last good T / RH, the condensation alarm
only for a wanted cooling, the stopwatch rig): the changed and new tests were run on it one by one, each test alone: T5, T6a, T6b, T6c, T6d, T6f, T11, T14, T15a, T15b, T15c, T21c, T26 (after
STOP -> RUN, and after a `tia.sh load`), T27: **all pass**. On the way: the delay checks timed from outside first
read about 2 % short in nine checks, while the rig measured every delay within 0.1 s of its value: the simulator's
`SystemTime` runs slow against the CPU's own clock (the earlier lower bound 0.95 x delay had hidden it); the tests
now time on the CPU's clock and pass. T27d had compared the floor's airflow total with one read 35 s earlier, and
T11c timed from an alarm seen by a poll; both checks were corrected and pass. The other tests did not change and
last passed on the build before (the run below); no whole run on the current build is reported here.

**Build before, one uninterrupted full run: 217 of 217 checks passed.** The run covers every test of `TESTS.md`
incl. the redeploy (T22a, a ninth room added by `rooms.json` + `make_src.py` + `tia.sh sources` + `tia.sh load sw`,
T22b with room, floor, schedule and reset values, then the ninth room removed the same way) and F5cDead; scale 20,
the simulated CPU power-cycled once before the clock test (the run does it itself). F5c1: sensor Bad at Age 30.1 s,
fault 4.9 s after it. The run before it, on the same build with the earlier F5cDead, passed 216 of 217. Its one FAIL was F5c1: the room's
fault came 4.1 s after the sensor's Bad was SEEN, bound 4.25 ... 6 s (T_FaultDelay 5 s). The cause was in the
test: at scale 20 one 40 ms poll is 0.8 CPU s, so Bad was seen late. The test now runs the cut at scale 1 and
waits out the Bad of its own On-off pulse. F5cDead alone after that change: 3 of 3 (fault 4.9 s after Bad, Age
30.1 s at Bad), after one more failed try on the pulse; then the whole run above.

How the tests got here, oldest first, each on the build of its day:

- One room alone (`make_src.py --only CR103`), then the first full floor: 175 of 176 (T11e counted from a fixed 7
  rooms).
- The room model with RH from moisture content: 162 of 176. It and the reruns after it found the simulator clock drift and the side
  effect on the live-sensor room (its model room cooled and its RH rose; see TESTS.md).
- A later build: 198 of 199. F5b showed the flat warning outside occupied time; fixed in FB_Flat.
- Rerun after that fix: 16 of 17. T21a3 asserted the wrong thing; it now checks HV = HV_Auto.
- T22a/b (redeploy with a ninth room): the first two attempts FAILED, the redeploy reset room values (every source
  regenerated, load = consistent download of all blocks). Now one source file per data block and `tia.sh load sw`.
  The third attempt passed, on the build before a later change of FB_Room / FB_Schedule; its restore wrote back a
  value left from a manual check, set back by hand.
- 209 of 209 on the build before the last page changes, without T22a/b.
- F5cDead: 3 of 3 on the fifth attempt; attempts 2-4 failed on the test's own assumptions (an open MB_CLIENT
  connection keeps reading after a port change, a reconnect takes real seconds). Stimulus and assertion changed,
  see TESTS.md.

What the tests prove, per test: `TESTS.md`. Delays are bounded on both sides: in the CPU from the condition's own
edge by the rig `FB_RoomWatch` (`CrRigOk`, delay +- one floor cycle) and from outside (`CrDelayOk`, delay - 1.5 s ...
1.05 x delay + 2.5 s, on the CPU's clock; TESTS.md "Delays" lists which test uses which), "never both open" is a
latch in the room (`Both_Open`), the aggregates are computed by the test from the rooms and compared, every test
restores and reads back about 480 values.

## Requirements, one by one

| requirement | how | test |
|---|---|---|
| one room type, repeatable | `FB_Room` + `FB_RoomSim`, instances generated from `rooms.json` | T1-T6, F1 |
| verify one room first | `make_src.py --only CR103`, the same tests | first run, one room |
| floor, individual bindings, live sensor | 8 rooms, CR105 on Modbus TCP, AHU01 TE2 / PE1 as supply air and duct pressure | F1-F5 |
| schedule, AHU run, reset | `FB_Schedule`, `Seq_Floor` (GRAPH), `FB_PressReset` trim and respond | F2, T8-T11, T19 |
| HMI | floor page + one room view, per station (`HMI.md`) | screenshots |
| faulted sensor out of the aggregates | count per quantity, `*_Valid` | F3 |
| interlock on the final command, shown | `Ilk_Act`, `Both_Open` latch | T4, T7 |
| a room occupied after hours gets air | `occAny` -> Seq_Floor Request -> AHU; run-on 15 min. Night total after the last movement: PIR off-delay 15 min + run-on 15 min = **30 min** | T8a, T8b |
| alarm inhibits | airflow alarm held with AHU stopped, 5 min after its start, low pressure; temperature 60 min after a mode change | T6c, T6d |
| slow reset, rogue zones | +4 / -2 Pa per 2 min, freeze 5 min, rogue left out, all rogue = hold | T9, T10, T11, T23 |
| crowded room, flat line | crowded = max air + CO2 alarm, never a fault; flat line = warning only while occupied | T20, T21a-c |
| override enumeration, timeout | 1-3 only, Ovr_Time | T13, T14 |
| condensation guard | Magnus, 2 K margin, 0.5 K hysteresis, 60 s, safe side on a debounced fault | T15, T6e |
| sensor debounce, no wind-up | last good value, 5 s, tracking, release rule (shut at once without demand, never steps open) | T6b, T7, T15b |
| one "open" threshold, 0.5 % | interlock and `Both_Open` on the final commands | T4, T7 |
| AHU request from the room's mode | `occAny` from the mode, run-on not doubled | T8b |
| local time with daylight saving | `RD_LOC_T`, zone and switch hours in `cpu_time.ps1`; AHU01 on the same local time | T24 |
| operator guards | CO2_Lim >= CO2_SP + 50, no valid room, all rogue | T23 |
| the room view writes the right room | the room is read from the station's own screen item at the press | HMI.md (mock test); page: see screenshots |
| operator set values survive a restart and a redeploy | RETAIN (rooms, week table, holidays, run-on, reset); redeploy: one source file per data block, `tia.sh load sw` | T22c; T22a/b in the full run |
| every test sets its own stage | `CrBegin` / `CrDone`, ~480 values restored and read back | every test |
| total airflow is what the AHU delivers | the AHU model's duct resistance follows the floor's dampers (`Floor.Duct_K`) | F4, T10 |
| RH follows temperature | moisture content, RH by Magnus; a live-sensor room passes its real temperature (`T_Air`) | T15, T18, F1 |
| faults only from status, range, NaN; every value with its status | a `sensor:<name>` binding wires the sensor's `Bad` to `<sig>_BadIn` (only CR105's T is bound that way); the model rooms (`sim`) have no status of their own: the tests write `T/RH/CO2_BadIn` of the instance; an SCL-expression binding cannot carry a status | T21c, F5, F5cDead |
| a plausible last value must not hide a bad status | the live sensor goes Bad after its stale time, the room's `T_Bad` / `T_Fault` follow | F5cDead |
| sequence must not stick in Request | acknowledge also when the AHU runs again | T25 |
| no condensation guard from a spike while cooling | guard from the last good T / RH, forced only by the debounced fault | T6e |
| flat line shown as a warning | `Warn_Flat` only while occupied, never a fault, never a rogue zone; on the page: `flat T` in the room's amber line, `MAINTENANCE: T sensor flat` in its view | T21a-c, F5b |
| schedule period over midnight | the after-midnight part is judged by the entry and holiday of the day it started (`Hol_Yday`, yesterday by `T_SUB`) | T24k-o |
| override time across a restart, dew point without value | `ovrLast` / `ovrT` RETAIN: a restart continues the running override; `DewPoint_Valid` false while T or RH is faulted, page "dew point: no value" | T22c3, T21c3b |
| FB_Flat on not-a-number | `48_room_lib.scl` FB_Flat takes a new reference when its reference is not-a-number | no test of its own |
| no fallback value on a linked input | every linked input has a status input (`<q>_BadIn`) and a range / not-a-number check; `Link_Bad`; what each does: table below | T27, T21c, F5cDead |
| release rule back from the fault position and after a restart | no start value for the last good T / RH (`tOk`, `rhOk`: before the first good value the loops do not run, the guard is on); the fault position is left at once without demand | T6f, T26 (after STOP -> RUN and after a load) |
| every delay from its own edge, never early by more than a sample | the rig `FB_RoomWatch` times each delay in the CPU from its condition's edge (`CrRigOk`: delay +- one floor cycle); timed from outside: `CrDelayOk` | see "Delays" in TESTS.md |
| condensation alarm only when a wanted cooling is held back | `Cond_Risk` (real dew point risk) and `Cool_Want`; `Alm_Cond` = risk AND good T / RH AND cooling wanted; the guard `Cond_On` stays fail-safe | T15a2, T15b3, T15b4, T15c, T6b3, T21c3 |

## What a dead link does, input by input

In this build every input except CR105's temperature is read from the same CPU in the same cycle (AHU01's instance
`AHU`, the room's plant model): there is no link that can die, and a dead one could not be shown on the simulator.
The status inputs are there for a real plant: `make_src.py` binds one wherever the source has a status (a live
sensor's `Bad`; AHU01's `BAD_TE2` for the supply air), the others are free and the tests write them (T27, T21c). A
status that nothing sets reads good, so where a real link has no status of its own, the range check is the only
guard and a dead link that reads a plausible number (0 l/s, 0 %) is **not** caught by it. Every bad input below also
counts for the room's sensor alarm (`Alm_Sensor`, "sensor fault" on the page) after `Sens_AlmDelay` 30 s.

| input | bound to (this build) | bad when | what follows |
|---|---|---|---|
| `T` | model; CR105: live Modbus TCP sensor | status (CR105: the sensor's `Bad` = no good answer for 30 s, and from a start until the first answer), not-a-number, outside 0 .. 50 degC | `T_Bad` at once: loops on the last good value (none since the start: the loops do not run, the valves stay where they are, shut after a start); after `T_FaultDelay` 5 s `T_Fault`: heating at `HV_FaultPos` 30 %, cooling 0, guard on (no condensation alarm), out of the aggregates, rogue zone |
| `RH` | model | status, not-a-number, outside 0 .. 100 %RH | `RH_Bad`: RH demand at the fallback, out of the aggregates; after 5 s `RH_Fault`: guard on (no condensation alarm), dew point "no value" |
| `CO2` | model | status, not-a-number, outside 0 .. 5000 ppm | `CO2_Bad`: CO2 demand at the fallback, no CO2 alarm, out of the aggregates |
| `Flow` | model (VAV box) | status, not-a-number, outside -1 .. 5000 l/s | `Flow_Bad`: no airflow judgement, rogue zone (out of the reset), out of the floor's total airflow |
| `Damper` | model (VAV box) | status, not-a-number, outside -1 .. 101 % | `Damper_Bad`: rogue zone (a damper that is not known does not trim the pressure), no pinned-damper judgement |
| `T_Sup` | AHU01 `TE2`, status `BAD_TE2` | status, not-a-number, outside -40 .. 80 degC | `T_Sup_Bad`; the room loops do not use it |
| `P_Duct` | AHU01 `PE1` (no status of its own) | status, not-a-number, outside -50 .. 2000 Pa | `P_Duct_Bad`: the airflow alarm is not judged (inhibit holds); below `VAV_PMin` 20 Pa the same |
| `AHU_Run` | the floor sequence's `RoomsRel` | status `AHU_BadIn` | `AHU_Bad`: treated as stopped, airflow alarm inhibited |
| `PIR`, `Sched` | model, the floor's schedule | binary, no status | 0 = nobody / closed: standby or unoccupied after the PIR off-delay |

## Page

Screenshots in `shots/`, taken on 2026-12-10 after the last generator change. The marks were set by hand for the
shot and reset afterwards: CR101 and CR107 forced occupied, CR101 flat T warning (Flat_Time 30 s, band 5 K), CR102
forced standby, CR103 both valves manual 100 % (interlock), CR104 temperature status bad (fault, alarm, rogue
zone).

- `shots/floor.png`: the floor in use, with forced mode, interlock, sensor fault, flat warning and rogue zone
  marked where the state allowed.
- `shots/room_CR101.png`, `shots/room_CR105.png`: two rooms' views, each with its own values and the trend with
  history.

## Not tested, and what differs from a real plant

- A simulated CPU, not a real one; no I/O. The plant models stand in for rooms, valves and VAV boxes. Tests run at
  20 times real time (`sim-speed 20`); a real CPU has no such switch. Scale 50 stopped this CPU (cycle time).
- The live sensor reaches the simulated CPU through a port proxy on the simulator PC (the simulated CPU sees only
  its own network). The address given to `make_src.py` in the tested build was the simulator's own address on the
  simulator's private test network (`tia.sh net`), not the device's. `rooms.json` holds a documentation address.
- The simulator's clock drifts after hours of fast time (SKILL_NOTES 4b): the clock test needs a power cycle of
  the simulated CPU before it. A real CPU's clock does not do this.
- **Room view is an overlay, not a faceplate type.** The ONE view is 82 items on the floor screen, filled for the
  selected room by the floor's timer (`HMI.md`); WinCC Unified faceplate types cannot be made by Openness.
- **Trend: no logged history.** A data log with logging tags can be made by script (`DataLogs.Create`,
  `<tag>.LoggingTags.Create`), but the HMI then does not compile ("No logs are allowed if logging is switched
  off"): the runtime's main logging database is a runtime setting Openness does not expose. **Hand step** that would
  give history: HMI device -> Runtime settings -> Storage system -> logging: set the location of the main database;
  then the log and the eight rooms' logging tags by script, trend sources `<tag>:Log`. Instead there is one trend
  control per room, all eight visible all the time; the ones not shown wait outside the screen's right edge and
  record from the page's start (a hidden trend control records nothing), so a room's view shows up to the last
  30 min the page was open. The time axis is in the browser PC's clock and its 12 h form (`{T}`: the only time
  format the control took; `{t}`, `{HH:mm}` print garbage), while the header shows the CPU's clock: the simulated
  CPU's clock is set by the tests and runs 20 times fast, so the two differ. On a real CPU they would agree.
- **Download and operator values.** `tia.sh load` (hardware and all blocks) puts every data block at its start
  values, as a first load does. `tia.sh load sw` loads only the changes and keeps the actual values of unchanged
  data blocks (T22a/b). A change of `FB_Room`'s interface changes every room's instance: the skill's download
  callback answers TIA's question `DataBlockReinitialization` with `StopPlcAndReinitialize`, so the CPU stops and
  every room's operator values go back to start values without a further question. Remedy (not built here): save
  the operator values before such a download and write them back after it (a build of the same task on another
  platform does this by script).
- **Design values and operator values share the room's retentive instance.** A changed design value of an existing
  room in `rooms.json` (Q_Max, area ...) changes that room's source file: the file is imported again and that
  room's operator values go back to start values too (the other rooms keep theirs).
- AHU01 follows local time because the floor writes `UseLocal := TRUE` every cycle; its own default stays FALSE
  and the AHU side has no daylight-saving test of its own.
- Pressing the same override mode again does not restart its time (only a different mode does).
- The 11 px grey labels on the green room fill are at the limit of the task's minimum text size (11 px).
- WinCC Unified runs in demo mode (no runtime licence): a notice lies over the page at start.
