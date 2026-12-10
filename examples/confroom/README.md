# Office floor of conference rooms (TIA Portal V21, S7-1500 on PLCSIM Advanced, WinCC Unified)

Eight conference rooms CR101..CR108 on one simulated CPU 1511-1 PN, together with the air handling unit AHU01
that supplies them (its sources in `ahu01/src`). One room program (`FB_Room`, SCL) is instantiated per room from
`rooms.json` by a generator; a plant model per room (`FB_RoomSim`) closes every loop, and CR105 takes its
temperature from a live Modbus TCP room sensor. The floor's start / stop order is a GRAPH sequence (`Seq_Floor`).
The prompt a stranger would give their agent for this: [PROMPT.md](PROMPT.md).

Status 2026-12-10: program and floor tested on the simulator, one uninterrupted full run on the final build incl.
the redeploy test T22a/b (results below); floor page and room view running in the browser; screenshots in `shots/`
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

**Final build, one uninterrupted full run: 216 of 217 checks passed.** The run covers every test of `TESTS.md`
incl. the redeploy (T22a, a ninth room added by `rooms.json` + `make_src.py` + `tia.sh sources` + `tia.sh load sw`,
T22b with room, floor, schedule and reset values, then the ninth room removed the same way) and F5cDead; scale 20,
the simulated CPU power-cycled once before the clock test (the run does it itself). The one FAIL was F5c1: the room's
fault came 4.1 s after the sensor's Bad was SEEN, bound 4.25 ... 6 s (T_FaultDelay 5 s). The cause was in the
test: at scale 20 one 40 ms poll is 0.8 CPU s, so Bad was seen late. The test now runs the cut at scale 1 and
waits out the Bad of its own On-off pulse. F5cDead alone after that change: 3 of 3 (fault 4.9 s after Bad, Age
30.1 s at Bad), after one more failed try on the pulse. A whole run with the changed test has not been done yet.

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

What the tests prove, per test: `TESTS.md`. Delays are bounded on both sides (`CrDelayOk`), "never both open" is a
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
