# Office floor of conference rooms (TIA Portal V21, S7-1500 on PLCSIM Advanced, WinCC Unified)

Eight conference rooms CR101..CR108 on one simulated CPU 1511-1 PN, together with the air handling unit AHU01
that supplies them (its sources in `ahu01/src`). One room program (`FB_Room`, SCL) is instantiated per room from
`rooms.json` by a generator; a plant model per room (`FB_RoomSim`) closes every loop, and CR105 takes its
temperature from a live Modbus TCP room sensor. The floor's start / stop order is a GRAPH sequence (`Seq_Floor`).
The prompt a stranger would give their agent for this: [PROMPT.md](PROMPT.md).

**The data of both GRAPH charts, `Seq_Floor` and the air handling unit's `Seq_AHU`, is read-only for clients since 2026-12-27** (`ExternalWritable` off on every member, set by `scripts/graph.py`; clients can still read it). TIA's default leaves 49 values of a chart writable for clients (HMI, web API, OPC UA), and one write
can hold a chart in its step; a project built with an earlier version of this skill has that fault: **build it again.** Measured on the simulated CPU, page and charts as built on 2026-12-27: a WinCC Unified page wrote the 11 values that did harm in `ahu01` into each of the two running charts (22 writes); none arrived, floor and unit ran on
undisturbed, both fans stood 4 s after the stop command, and the floor started again.

**Every stop of the air handling unit acts on its fans and dampers beside its chart, since this version.** Before, the stop command stopped neither fan while the chart was held in its step (manual, halt or step mode, set from the engineering tool), and a fan fault stopped only the fan that had it. Measured before and after in
`ahu01`, which has the same program ("Repaired" in its README); here the tests that need the unit ran again (sixth run). A project built from an earlier version has the fault: take the new `40_ahu.scl`. What a held `Seq_Floor` does was not measured.

**Changed on 2026-12-26, run on the simulated CPU on 2026-12-27** ("Results" below; offline: `python3 lessons.py`, a C compiler is enough):
a wrong room temperature INSIDE the sensor range (0 to 50 degC) disturbed the room controllers for minutes. One call 10 K off left the cooling valve up to 83 %
too far open; held for 1.5 to 10 s, or for one read of a bus sensor, it let the other valve take over, and the controller at work
lost its integral (up to 66 % below a plain PI controller). Now the integral has no limit worked out from P, and a controller may open its
shut valve only when the other one has been shut for `Chg_Delay` (120 s). R1: 3 to 15 K off, for one call and up to 60 s, heating and
cooling at 15 and 50 %: at most 1 % from the plain PI afterwards; 26 of these 64 cases failed before. What stays:

- A wrong value held longer than `Chg_Delay` is a real change for the program. A real change from heating to cooling comes up to 2 minutes later.
- **After a CPU restart the valve opens through the integral alone**, on purpose without a step: at 66 % heating up to 66 % below a controller that
  had gone on, more than 5 % for 3.3 minutes, the room 2.3 K colder (bench model, time constant 5 minutes; a real room takes longer). A mode change
  (unoccupied to occupied) costs nothing against the plain PI: the controller is not tracked there.

Status 2026-12-31: program and floor tested on the simulator. The whole test set ran in one go on the build of this version: 248 of 248 checks, incl. the redeploy test T22a/b.
Earlier runs and what failed in them: "Results". **This run loaded the program only, with no page; the pages were not built or opened with this program.** They were last used with the program of 2026-12-27 (the write test above); the pages were walked through on the build of 2026-12-10, screenshots in `shots/`
(list under "Page"). There a click on the page proved the write of a room-view button: CO2 set value `+50` in the CR101 view ->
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
| `lessons.py` | schedule and pressure reset alone, offline (the skill's `sclsim.py`, no CPU): a client's write in the middle of a call; see "Repairs of 2026-12-26" |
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

**2026-12-31, one run over the whole floor on the build of this version: 248 of 248 checks passed** (`results/2026-12-31_5-cpu.log`, sources fc559b35 by `scripts/srcid.py`; to get this id here, run `CONFROOM_ROOMSENSOR_IP=192.168.10.2 python3 make_src.py` first: the sources are not shipped, and the sensor's address is in them).
Every test of `TESTS.md`, 8 rooms, scale 20, with the redeploy to nine rooms and back, a power cycle and the restarts. The log's own last line says 247 of 247: its counter is cleared after the first check, T26a, which runs right after the load. So the last line of each whole-floor log since 2026-12-30 counts one check less than this text (227 of 247 is 228 of 248 here). The live sensor was a stand-in here too.
Before the first test and after both redeploys the program was read back from the CPU: every block equal to the project, every source file equal to the folder (lines `ONCPU` in the log). The two lines `ONCPU NO` were read just before each redeploy, when the project already differed from the CPU: expected. The return to eight rooms deletes the ninth room's data blocks `CR109` and `CR109_Sim`, but not its watch block `CR109_W`: that is why 100 objects are compared after it and 99 before the first test, and why the last line `ONCPU` still names three source files of that room as built in before. No program calls the block.

**The run before it on the same sources failed on its set-up: 228 of 248** (`results/2026-12-31_4-cpu-setup-faults.log`), with two causes, neither in the program. The script that sets the CPU's time zone was left out before the load,
so the CPU's clock ran on UTC: 19 checks of T24 failed. One source file did not reach the TIA machine at the redeploy, so the ninth room was not built, and the runner went on: T22b1 failed. The runner now stops there;
program, tests and limits were not changed between the two runs.

**2026-12-31, the version before (sources 77266263): 248 of 248** (`results/2026-12-31-cpu.log`), before the repair of the manual values.

**2026-12-30, two runs on the sources before (d2845c8a).** The first gave 226 of 248 (`results/2026-12-30_1-cpu-setup-faults.log`): 20 failures came from the set-up (the CPU's time zone was not set before the load, and a wrong `rooms.json` lay
beside the test), 2 from tests (T6f did not wait for the occupied airflow, T21a gave the room too little time to settle); both tests were corrected, the program was not. The second passed 248 of 248; its log is not published.

**The runs before it, on earlier builds.**

**2026-12-27, one run over the whole floor: 238 of 242 checks passed, 4 failed: T9c, T15b1, T18a and F4c**
(`results/2026-12-27_1-floor-full.log`). Every test of `TESTS.md`, 8 rooms, scale 20, with the redeploy to nine rooms and back, a power
cycle and the restarts. The printed answer of T1 was lost on the way from the test machine. Its 4 checks ran and are in
the count of 242 (the log shows 238 of them line by line), without a fault, but their values are not on record; so T1 was run again.

**After that run four TESTS were changed, the program was not.** The changed tests and T1 then passed in a second run of 29 checks on the
same program (`results/2026-12-27_2-rerun-staging.log`; both runs: source state `61ad7c0f` of the private repository). The whole floor has not been run in one go
with the changed tests. The four, and why the fault is in the test:

| check | recorded in the first run | why it is the test and not the program | changed |
|---|---|---|---|
| T9c | first decision 118.1 s after the freeze, 118.5 to 128.5 allowed, period 120 | the test starts its clock when a poll SEES the freeze end, and at scale 20 a poll 0.1 s late is 2 CPU s; read at scale 5 the same program takes 119.9 s | the end of the freeze and the decision are read at scale 5 |
| T15b1 | cooling valve up to 51.8 % while the guard should be on | the test had left the water at the old dew point + 2.3 K; the room warmed for 90 s, the dew point fell from 5.14 to 4.86 degC (from the logged T and RH), so the water stood 2.58 K above it, and above 2.5 K the guard has to let go. That it did let go between the two commands is worked out from these values, not logged | part a ends with the water 1 K above the dew point, part b waits until the guard is on |
| T18a | airflow 39.5 l/s, minimum 38 expected | the room was not dry: 12.5 degC and RH 60.3 %, and the RH demand has to begin at 60 % | the test first waits until the room is at its heating set value |
| F4c | supply air not back at 22.33 degC, valves not back | 22.33 degC was no resting value: the air came back to 18.94 degC, where it also rests in the other runs (18.6 to 19.0). The likely reason for the warm start is AHU01's heat wheel, held at 100 % for 20 min after a pre-heat; the wheel was not logged | F4a waits until the supply air is within 0.7 K of its set value |

T18a needed the change because the PROGRAM got slower here: see "The price of `Chg_Delay`" below. F4b passed in the first run from the same
wrong start value as F4c, so count its pass from the second run.

**Third run, on the next build: 47 of 47 checks passed** (`results/2026-12-27_3-ahu-changed.log`, sources of `010d0ca4`). Between the runs above and this build
only the air handling unit changed (sensor faults and the freeze latch, a wrong sample no longer switches a controller off). So this run
holds only the tests that need AHU01: T2, T9, T11, T27, T25a, T25b, F1, F3 and F4a to c. 
**Fourth run, on the build before this version: 80 of 81 checks passed** (`results/2026-12-27_4-ahu-repair.log`, sources of `89bcfc24`). Changed since: the fan
interlock and the pre-heat of AHU01, and one line of `FB_RoomPI` (how it starts again after a write from outside). It holds the tests that need AHU01 or the
controller of a room: T1, T2, T4a to c, T7, T9, T11, T13, T17, T27, T25a, T25b, F1, F3 and F4a to c. T11c failed on the test's second stopwatch, which starts when a poll
sees the alarm: 118.4 s, its limit is 118.5 s; the stopwatch in the CPU read 119.89 s for 120 s. The other tests were not run on that build.
**Fifth run, on the build before this version: 83 of 83 checks passed** (`results/2026-12-27_5-ahu-start.log`, sources of `ad9ca070`). Changed since: AHU01 after a CPU start in the cold and its alarm
when a damper holds the fans off, and one line of `FB_RoomPI` (a tracking value that is no number). The tests are those of the fourth run and T26a, the restart. T11c,
unchanged, passed: 119 s, in the CPU 119.94 s for 120 s. The other tests have not been run on this build; their results are those of the first two runs.

**Sixth run, on the build before this version: 83 of 83 checks passed** (`results/2026-12-27_6-ahu-stops.log`, sources ef3eee80). Changed since the fifth: AHU01 only (every stop acts beside its chart; the outdoor sensor and the damper switches). The tests are those of the fifth run; the others have not been run on this build.

The commit ids in the heads of the logs (such as `ad9ca070`) are of the author's working repository and cannot be looked up here.

**The live sensor of all these runs was a stand-in**: the real room sensor's gateway was off, a small Modbus TCP server on the test machine
answered in its place with a steady 21.8 degC. The runs of 2026-12-10 below used the real sensor.

**Build of 2026-12-10** (linked inputs with a status, no start values for the last good T / RH, the condensation alarm
only for a wanted cooling, the stopwatch rig): the changed and new tests were run on it one by one, each test alone: T5, T6a, T6b, T6c, T6d, T6f, T11, T14, T15a, T15b, T15c, T21c, T26 (after
STOP -> RUN, and after a `tia.sh load`), T27: **all pass**. On the way: the delay checks timed from outside first
read about 2 % short in nine checks, while the rig measured every delay within 0.1 s of its value: the simulator's
`SystemTime` runs slow against the CPU's own clock (the earlier lower bound 0.95 x delay had hidden it); the tests
now time on the CPU's clock and pass. T27d had compared the floor's airflow total with one read 35 s earlier, and
T11c timed from an alarm seen by a poll; both checks were corrected and pass. The other tests did not change and
last passed on the build before (the run below).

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

## Repairs of 2026-12-26

`FB_Schedule` used its own output `WDay` as the index of the week table. An HMI or OPC UA client that writes a number outside 1..7
there, between two statements of the call, stopped the CPU. `FB_PressReset` froze for good after one value that is no number in its
time memory or set value. Both now read each value once, check the copy and write their outputs once. `python3 lessons.py`: 6 of 6 pass
offline; on the blocks before S1 (the index), P1 (the pressure reset), I1 and H1 fail, S2 and P2 (the normal behaviour) pass on both.
H1 is about AHU01: whether a start pre-heats is decided once, in its first step (`PH_NEED`). Written away, a cold start went on
without pre-heat. The choice is now kept twice and decided again when the two differ. H1 runs with SCL stand-ins for the
three ladder and STL blocks, which the offline simulator does not translate. These writes in the middle of a call are tested offline
only: an outside program cannot aim at a place inside a call. The full run of 2026-12-27 has all repairs in it.

`FB_RoomPI` and the `FB_PI` of AHU01 held their integral inside limits worked out from P in the same call. One bad sample of the
measurement then moved the valve from 50 % to 0 or 100 %, and it came back only with the integral time. The integral is now free; it
stops while the output stands at a limit and the error pushes further, and a second copy shows a write from outside (test I1: both
blocks beside the plain law). What such a write still costs: after a write to one copy the block starts again from its output. Free, that is nothing; while the output stands at a
limit, a set value step back then leaves it up to 42 % off, more than 1 % for 5 min. Both copies written with the same number (300): 33 % for 13 min
free, 58 % for 18 min from a limit (offline, 5 %/K, 120 s, beside a twin; `FB_RoomPI` and `FB_PI` the same).

**One wrong sample of an input of AHU01** no longer disturbs it in two places where the version before did: the end switch "open" of a damper for one
call stopped both fans (supply fan 45.9 to 20 %, more than 1 % off for 125 s, duct pressure 79 to 38 Pa), and the outdoor sensor at 15 degC in the call of the start left
out the pre-heat (supply air down to 7.2 degC at -10 degC outdoors, a freeze trip at -20), also as the first reading after a CPU start. What the unit does now: the README of `ahu01`.
**Repaired in AHU01 with this version**, each with its test before and after in the README of `ahu01`: a fan fault during the start stops both fans at once; an outdoor sensor out of range or far too cold in the first 2 s after a CPU start gives no needless pre-heat from 9.5 degC outdoors up; one warm first reading no longer leaves the
season on cooling; both end switches of a damper wrong at once count only after 3 s; `otmT` written with 0 or less changes nothing. **What stays:** between 9.0 and 9.5 degC outdoors two readings (0.2 s) of 9 degC or less at a CPU start, for example 0 degC from inputs that are not yet up, still give a full pre-heat, supply air up to 13.9 K too warm, more than 2 K for 11 minutes (offline, not in `lessons.py`; one reading does nothing). A sensor wrong for longer at a CPU start (dead for good, or far too cold for a minute) still gives supply air up to 27.4 degC at 12 degC outdoors, offline.

**A slow room.** The room model of the tests has a time constant of 300 s, a real room 30 minutes or more. Offline, 24 h from a cold start (14 degC) or a warm one (28 degC)
with 300 s, 30 min and 1 h, heating and cooling at about 15 and 50 %: in the last 4 h the room stays within 0.07 K of the set value, the valve within 3 %, the same as a plain PI
controller beside it (the 0.05 K of sensor noise is in it). Not run on a CPU.

**The price of `Chg_Delay`**: after full cooling the heating waits 120 s too. T17 ends in full cooling; when T18 began, the room was at 19.4 and
19.7 degC in two runs before this change and at 12.5 degC in the run after it.

**What the second copy of the integral costs:** 8 bytes per `FB_PI`, not retained. In time nothing that could be measured: 0.79 us per call with it and
0.81 us without, on average over about 6000 cycles of 500 calls on the simulated CPU (a PC: take the ratio, not the microseconds). `FB_RoomPI` has the same
second copy; it was not measured by itself.

**The start of a PI takes the middle one of three values.** Up to the version before it rested on one sample: one call of 0.1 s wrong by 10 K and the valve was more than 5 % off for 46 to 52 minutes,
the room up to 3.7 K (offline, simple heating model, 20 %/K, 300 s).
Now `FB_RoomPI` goes on tracking until it has three good values from three calls in a row and starts from the middle one; a value held through a sensor fault is the middle one of the last three good ones.
The block has an input `GOOD` for this: FALSE while a value is held in front of it. Offline (R3) the valve was up to 99.6 % off in 15 of 20 cases before, now in none; on the CPU T6h. Two wrong values among the three still win. No trip depends on it.
**The price and what it buys (offline): with nothing wrong the start comes two calls later; of 20 runs of the block alone one is worse for it (calls of 1 s, after a sensor fault, a process without self-regulation: largest deviation 19.7 instead of 19.0), of 16 runs of the
whole room none. In return, heating, sensor lost for 20 s, first value back 10 K too low: the room is off by up to 1.75 K instead of 5.46 K, added up 757 instead of 3283 K*s; cooling, 10 K too high: 2.82 K instead of 9.07 K, 1138 instead of 4871 K*s.**
`FB_PI` of the air handling unit waits in the same way and then begins differently; its price, and one case in which it is worse than the published version (`TE1` out of range in the first step after a CPU start), are in the README of `ahu01` and hold here too.

**Status inputs left open on purpose**: the rooms' `*_BadIn`, `HV_Fault` and `CV_Fault` that no source drives are not wired in the call
(the tests write them). One write from outside therefore stays until the next one. Wire every one of them, or give it FALSE, in a real plant.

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

**The restart in T22c and T26**: shown in `results/2027-01-01-restart.log` (2027-01-01): the clock of the room watch, which is not retained, stood at 254.7 s and 414.7 s before and at 1.7 s and 0.1 s after. T26 reads what the CPU recorded in the minute after its last start, so the test now writes a wrong number (99) into every recorder before the stop: a recording of an earlier start would fail (`results/2027-01-01-restart-control.log`). The room with the real sensor had none in that run; its status was bad. The logs before do not show the restart: from 2026-12-27 on the script stopped with an error unless it saw the CPU in STOP and then in RUN, on 2026-12-10 it did not check that yet.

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

Screenshots in `shots/`, taken on 2026-12-10 after the last generator change and before the repairs of 2026-12-26 and 27. The marks were set by hand for the
shot and reset afterwards: CR101 and CR107 forced occupied, CR101 flat T warning (Flat_Time 30 s, band 5 K), CR102
forced standby, CR103 both valves manual 100 % (interlock), CR104 temperature status bad (fault, alarm, rogue
zone).

- `shots/floor.png`: the floor in use, with forced mode, interlock, sensor fault, flat warning and rogue zone
  marked where the state allowed.
- `shots/room_CR101.png`, `shots/room_CR105.png`: two rooms' views, each with its own values and the trend with
  history.

## Not tested, and what differs from a real plant

- **Do not move the call into a slow task** (by reading): the floor's gate takes more than 1 s between two calls as 0 s and then stands still without a message; `FB_AHU` counts at most 0.5 s per call, so called less often than that all its times run slow.
- **Repaired on 2026-12-31: a manual value written by a client could be lost now and then.** The manual commands, speeds and valve positions (`..._MCMD`, `..._MSPD`, `..._MPOS`) of AHU01 were in-out parameters of `FB_Motor`, `FB_Valve` and `FB_Damper`, copied in at the call and back
  at its end; a write in between was overwritten without a message. Now they are inputs; the block says when it has a new value (change to Manual, a value out of limits), and the caller writes it, only while the pin still holds what the block was given: copy these lines with the call.
  Measured on the simulated CPU, single writes at random moments, 20 times real time, four pins (`results/2026-12-31_3-lost-writes.log`): before 1 of 5369 lost (`RO_MSPD`), now 0 of 5380 and, measured a second time, 0 of 5371. **One in 5369 is so rare that 0 of 10 751 alone does not show the repair** (without it 0 would come about one time in seven);
  offline, one write before every statement of a call, it does (`lessons.py` A7 and `results-17.txt` of the example [ahu01](../ahu01/README.md), whose sources are the same): in Auto and in Manual lost at 30 to 46 of about 2520 places before, at 0 of about 2650 now, on each of the 12 pins.
  **One place is left:** in a call in which the block itself puts a speed or position out of limits back into them, a write between the caller's comparison and its assignment is still lost (1 of about 2650 places, only in such a call; before, 44 to 46). In the cycle in which a device changes from Auto to Manual it still takes over the running state, and a write just before that is overwritten: that is the purpose.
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
