# ahu01: an air handling unit in five languages, with GRAPH step chain, device pop-ups, trend and alarm list

An air handling unit (supply and extract fan, rotary heat recovery, heating coil with pump, cooling coil, two
dampers) on one simulated CPU 1511-1 PN (S7-PLCSIM Advanced) with a WinCC Unified operator panel, TIA Portal V21.
The unit has no I/O: a plant model in the controller closes every loop. Written by an AI agent with this skill,
from a description of operation and an earlier version of the same unit for another controller.

Prompt to reproduce: [PROMPT.md](PROMPT.md)

![Overview: the unit drawn with library symbols, live values, set values](img/overview.png)

**Known fault in this version: one write from outside into the data of the GRAPH chart, and a fan fault stops only one of the two fans, and the stop command stops neither.** TIA leaves 49 values of a chart's instance data block writable for clients
(HMI, web API, OPC UA), besides the chart's own inputs and outputs, and this version does not change that. TRUE written once into `SW_MAN`, `SW_TAP`, `RT_DATA.MOP.MAN`, `RT_DATA.MOP.TAP` or `RT_DATA.MOP.HALT` of `Seq_AHU_DB` holds the chart in
its run step. Measured on the simulated CPU on 2026-12-27, written through the interface of the simulator:

- **A fan fault** (the running feedback of one fan lost) **stops only the fan that has it. The other fan keeps its command and the dampers stay open** (watched for 60 s); the alarm is up. Without the write both fans stand after 23 s (supply fan's
  fault) and 24 s (extract fan's), and the dampers shut. Measured with each of the five values.
- **The stop command does not stop the fans** (watched for 120 s and 120 s more), without an alarm. All five values.
- Freeze, fire and emergency stop still stop both fans and shut the dampers, because they act on the devices directly: both fans stand 36 s after the freeze begins and 4 s after the fire (38 s and 4 s without the write), with each of the five; the emergency stop
  takes the command from both fans within 1.1 s and the dampers are shut 30 s later at most, after a write into each of the 49.
- Why: a fan fault stops the unit in order, through the chart (its input `Abort`), and the chart does not move. **Every stop that goes only through the chart is open to the same.** By the source, not measured: a requirement of a start step not met in its
  time (dampers not open, extract fan, supply fan, duct pressures, pre-heat; alarm 16), the sensor TE1 or TE2 failed (alarm 20, `SENS_L`), the end of the time program or of the extended run. A damper lost while running holds both fans off directly, but
  the rest of that stop goes through the chart too.
- Six more of the 49 do something else: `OFF_SQ` and `RT_DATA.MOP.OFF` stop the unit without an alarm and the next start does not run; `RT_DATA.MOP.INIT` stops the fans and the chain starts again by itself; `RT_DATA.MOP.OPS_ZERO` stops the unit with
  an alarm and the next start does not run; with `RT_DATA.MOP.TMS_HALT` TRUE or `SACT_DISP` FALSE the unit runs on, and after the stop command the fans stand but the chart does not get back to step 0 and the dampers stay open; the same
  after a fan fault. `OFF_SQ`, `RT_DATA.MOP.OFF` and `RT_DATA.MOP.OPS_ZERO` have stopped the unit already when a fan fault comes. A fan fault while the unit starts again after `INIT`: "Known weak points". The other 38: no change seen in the run, the emergency stop, the stop and the next start.

Who can do it: any client that may write the CPU's data, for example a page with a tag on such a value, or a program of your own. The page of this example does not write there. The ways in that were tried are in the README of `pump-sequence`.
**What to do today:** in `scripts/graph_pattern.xml` set every `<BooleanAttribute Name="ExternalWritable" SystemDefined="true">` from `true` to `false` (24 places), build and load again. Clients can still read the
chart. Tried on `pump-sequence` only. Until then: no write access for clients to `Seq_AHU_DB`. **The edit closes the write; it does not make a held chart safe.** Until the repair, treat an orderly stop through the chart as not guaranteed
while the chart is in manual, halt or step mode.

**Proven** on the simulated CPU on 2026-12-27: `test.ps1`, all tests in one run at 20 times real time, 134 of 135 checks
(`results-6.txt`); the failed one, 15d, was a fault of the test and passed after its repair (`results-8.txt`; the runs before: "Changed on 2026-12-26 and 27"); on 2026-11-28 the screens were operated on the runtime page at real time (a device switched
to Manual from its pop-up and back, a fan the same, stop and start, a trip set and reset). Nothing here ran on a
real CPU, drive, valve or panel. The plant model is made up: it shows that the logic works, not how a real unit
behaves.

A click on a device opens its pop-up; the Sequences screen shows every step with its requirements:

![Device pop-up of the heating coil pump](img/device-popup.png)

![Sequences: the step chain during a start](img/sequences.png)

![Failed supply air sensor: alarm 20 (class B) in the alarm list, the unit stops in order](img/alarm.png)

| File | Language | What |
|---|---|---|
| `src/10_base.scl` | SCL | `FB_Lag`, `FB_Ramp`, `FB_PI` (positional PI with tracking); device modules `FB_Motor`, `FB_Valve`, `FB_Damper`: Off / Manual / Auto, interlock over every mode, feedback supervision with a latched fault, hours and starts, bumpless Auto to Manual |
| `src/12_FB_FilterGuard.awl` | STL | filter guard: limit of the pressure drop = 10 Pa + 1.4 x fan speed, "dirty" above it while the unit runs (three instances) |
| `src/14_FB_Limits.s7dcl` | FBD | the four limit checks of the protection chain (freeze on TE1 and TE2, fire temperature on TE2 and TE7) |
| `src/16_FB_Protect.s7dcl` | ladder | the protection chain, 27 networks: calls `FB_Limits`, eight causes, eight latches (set by the cause, reset by Reset only while the cause is gone), trip and freeze group |
| `src/20_plant.scl` | SCL | `FB_AHU_Plant`: the plant model with nine fault injections |
| `src/30_Seq_AHU.graph` | GRAPH | the start / stop step chain in the skill's text form: 9 steps, 22 transitions, a supervision in every step, alternative branches for trip, stop and pre-heat |
| `src/40_ahu.scl` | SCL | `FB_AHU`: clock and time program, the calls, what the GRAPH block needs around it, the supply temperature sequence, pump logic, device calls, 25 alarms. Data block `AHU` holds everything the screens and the tests use; `Main` calls it |
| `screen.ps1` | | the operator screens: Overview, Sequences, Alarms, Trend, Test, and a pop-up screen per device (13 screens, about 900 items, 244 tags, 25 alarms) |
| `test.ps1` | | the tests, on the CPU's clock |
| `results.txt`, `results-2.txt` ... `results-8.txt` | | their output: the run of all tests, test 13 again after a change of that test, all tests on the build with the sensor block, all tests on the build before this version, test 3 again after a change of that test, all tests on the build of this version, test 17 on the program before (it fails, as it must), test 15 again after a change of its part d |
| `img/` | | the runtime page: overview, a device pop-up, sequences during a start, a failed sensor (taken 2026-12-27 on the simulated CPU, on an earlier build of that day; the screens have not changed since) |

```bash
T=../../scripts/tia.sh; V=../../scripts/vm.sh
$T start && $T sim-start
$T build . AHU01 && $T sim-on ahu01sim 192.168.10.1 && $T load
$T hmi && $T run - 1500 < screen.ps1       # about 14 minutes (0.9 s an item); or part by part, see the head of screen.ps1
# then the hand step for a new panel (SKILL.md, "By hand": untick "Activate encrypted transfer"), and:
$T run 'TiaCompile $hdev; $proj.Save()' && $T hmi-start
$V put test.ps1 'C:\agentwork\tia\run\ahu_test.ps1'
$T sim ". 'C:\agentwork\tia\run\ahu_test.ps1'; AhuZero; SimSpeed 20"
for t in 'AhuT0; AhuT1' 'AhuT2; AhuT3' 'AhuT4; AhuT5' AhuT6 AhuT6b AhuT7 AhuT8 AhuT9 AhuT10 AhuT11 AhuT12 AhuEnd; do $T sim "$t" 200; done
$T sim-speed 1
```

One test command takes up to two and a half minutes of waiting (up to 50 minutes of the CPU's time).

## How it works

**Unit mode** (`AHU.AOM`, the band on top of every screen): Off / Manual run / Auto. Auto follows a time program:
one daily window from `SCH_START` to `SCH_STOP` (hours, default 6 to 22) on the CPU's system time plus `TZ_H`
hours. No weekly calendar, no extended-run button. A class A alarm stops the unit in every mode.

**Inputs for a building around it** (all off by default, so the unit alone behaves as tested here; the office floor
of `../confroom` uses them): `BLDG_SCHED` (FALSE stops the unit in Auto), `EXT_RUN` (run request over the time
program, e.g. rooms occupied after hours), `UseLocal` (the CPU's local time with daylight saving instead of
`TZ_H`), `P_RESET_EN` + `SP_PE1_EXT` (supply duct pressure set value from a reset outside, held within
`RESET_MIN` ... `RESET_MAX`; `SP_PE1_ACT` is the value in force), and in the plant model `DUCT_K` (duct resistance).
The fan and rotor drives ramp up in 30 s and down in 10 s.

**Start / stop step chain** (GRAPH block `Seq_AHU`; `AHU.SQ_STEP` is its step number minus one):

| Step | Does | Goes on when | Supervision (alarm) |
|---|---|---|---|
| 0 Stopped | | demand, no trip, no alarm of the chain | |
| 1 Dampers open | both dampers open | both end switches "open", 2 s in the step | 60 s |
| 2 Extract fan | + extract fan PF01 | running, PE2 at least 10 Pa, 3 s | 20 s |
| 3 Supply fan | + supply fan TF01 | running, PE1 at least 10 Pa, 3 s | 20 s |
| 4 Pressure up | + temperature sequence | both duct pressures within 20 % of their set values, 5 s; to step 5 when it was cold at the start, else to step 6 | 120 s |
| 5 Pre-heat | (heating valve at 75 %, rotor at 100 % since step 1) | pump running, supply air at set value - 2 K, 3 s | 300 s |
| 6 Run | | stays | a fan (module fault) or a damper lost for 5 s; a damper that holds the fans off (below) at once |
| 7 Fans off | dampers stay open | both fans without feedback, 2 s | 40 s |
| 8 Run-on, dampers | dampers open for the run-on time (`RUNON_S`, 10 s), then closed | run-on over and both closed | 70 s |

- Every step leaves to step 0 on a **trip**; steps 1 to 6 leave to step 7 when the demand goes.
- **A requirement not met in its time** (class B): the supervision of the step answers. The alarm is latched
  (`SQ_ALARM`, `AL_STEP`, `AL_T`), the chain stops the unit in order (step 7, step 8, step 0) and waits for Reset.
- **Around the GRAPH block, in SCL** (`40_ahu.scl`), because the text form or the block cannot do it:
  - A supervision fault of a GRAPH block *holds* its step with the actions on. Here the unit must stop in order
    instead: the SCL code latches the alarm, gives it to the block as input `Abort` (every supervision of the
    start steps carries `AND NOT #Abort`, so the fault condition goes), acknowledges the block (`ACK_EF`, an edge
    every other cycle while `ERR_FLT` is on) and the chain leaves over its `Abort` branch. In the two stop steps
    the fault does hold the step until Reset. A trip during a held fault puts the block back with `INIT_SQ`.
  - Conditions the text form cannot say: a compare of two variables, ABS, a time from a variable. The pressure
    band, "supply air warm", "lost for 5 s" and the run-on time are computed in SCL and come in as Bool inputs.
  - What happens *when a step is entered* (decide the pre-heat at step 1, store the step times) is SCL on the
    change of `S_NO`; the outputs of the actions (`DmpCmd`, `EfCmd`, `SfCmd`, `TempOn`, `RunOnAct`) are read from
    the block's data block and go to the device modules as automatic commands.
- A trip in the run step passes through step 7 for one logic step (0.1 s, the stop branch is the first
  alternative there); the interlocks have everything off in the same step.

**Supply temperature sequence** (section 4.10 of the description, SCL): one PI per stage on TE2, set value from
the extract air (21.5 degC at 18, 16 at 23). Heating side: rotor, then heating coil; cooling side (cooling
season): rotor when the outdoor air is at least 2 K warmer than the extract air, then cooling coil. A stage at
100 % for 30 s releases the next, at 0 % for 30 s it hands back; 0.5 K neutral zone between the sides. Pre-heat,
the 20 min rotor hold after it, the rotor frost limit, the coil return water control (TE1 above 10 degC at all
times) and the freeze group (heating valve 100 %, pump on). A controller whose stage is not in control, or whose
device is not in Auto, follows: both switches are bumpless.

**Protection chain** (ladder, with the limit checks in FBD): freeze (TE1 at or below 6 degC, or TE2 while running),
fire alarm contact FA01, emergency stop SB01, pump P1 fault, heat supply pressure and
temperature, supply and extract air fire temperature (50 degC). Any latch = trip; freeze or pump latch = freeze
group.

**Sensor faults**: the specification names the causes of the freeze latch as "freeze (coil return water at or below 6 degC)" and says nothing
of a broken sensor; a sensor out of range is therefore not frost. TE00, TE1, TE2 and TE7 go through `FB_Sensor`: outside -120..120 degC, or no
number, the last good value counts for `SENS_DLY` (5 s), so one bad sample changes nothing. After that it is a fault (alarm 20, class B): with TE1
or TE2 the unit stops in order and waits for the Reset (`SENS_L`), and while TE1 is not measured the pump runs and the heating valve is open;
without TE00 the unit goes on with 0 degC (and so pre-heats at a start, in mild weather too: "Known weak points"), without TE7 with the fixed set value `ST_FAULT_SP`. A value inside the range at or below the limit
latches at once: one wrong sample of that kind costs a stopped unit until a Reset, by design. The same holds for the fire limits: TE2 or
TE7 at 50 degC or more in one sample trips the unit. Until 2026-12-27 one sample out of range
set the freeze latch.

The price: **for those 5 s the freeze protection does not see the coil water**. What is left in that time: the supply air sensor TE2 still
latches at the same limit while the unit runs; the pump goes on when it is cold (outdoor air at or below 9 degC, or the heating valve open);
the heating valve stays under the control of the supply air and of the last good TE1. Nothing opens the valve further on purpose before
the 5 s are over. With a last good TE1 at or below the limit the latch is already set. Where 5 s is too long for a coil, `SENS_DLY` can be
set shorter (0 = a fault with the first bad sample), or a freeze thermostat wired to the pump and the valve does it without the controller.

**Device modules and interlocks**: fans stop on a trip or when a damper is shut (below), the rotor
stops without supply air, the freeze group forces the pump on and the heating valve to 100 %, a trip closes the
cooling valve and the dampers. All of that also in Manual. Supervision: fans and pump 15 s, rotor 40 s, dampers
45 s, valves 150 s at more than 5 % deviation.

**When a damper counts as shut for the fans**: at once when its module no longer commands it open, or when the "closed" switch is on without the
"open" switch; when only the "open" switch is gone, after `DMP_DLY` (3 s, 0.2 to 10). So one wrong sample of the "open" switch alone does not stop the fans.
The 3 s are safe because a damper needs 30 s to shut: one that runs shut by itself is still 88 % open when the fans stop, 3.5 s after it began
to move (offline). Do not set `DMP_DLY` near the running time of a faster damper.
When a damper holds the fans off in the steps 2 to 6, the alarm of the chain comes with it: the unit stops in order and waits for the Reset. The fans never
start again by themselves after it.
**Known: both end switches of a damper wrong in ONE call ("closed" on and "open" off) stop the unit until a Reset** (offline). "Closed without open" acts at once, and since this version the alarm
latches with it; in the version before, the fans stopped and started again by themselves. First on the list for the next version: this path waits `DMP_DLY` too, only the module's own command acts at once.

**Alarms**: 25 bits `AL01` ... `AL25` (8 class A = the latches, 13 class B, 4 class C), counted in `N_A`, `N_B`,
`N_C`, each a discrete alarm of the panel. Acknowledging is the alarm list's own; Reset is the controller's.

**Time**: the logic of `FB_AHU` runs every 100 ms of the CPU's clock (the block adds up `RUNTIME` and returns
until 0.1 s have passed), so the numbers are the same at any time scale of the simulator.

**Screens**: Overview (the unit as a schematic: fans and pump turning with their speed and coloured by state,
rotor lines moving with its speed, damper blades turning with the position, valve bars, live values, set values;
a click on a device name opens its pop-up with mode, manual controls and state), Sequences (the step flow with
the active step green and an alarm step red and flashing; all steps with what they do, their requirements and
whether each is met now, the last duration; commands; temperature stages), Alarms (alarm list; cause and latch
of the protection chain; device faults), Trend (temperatures and outputs in one control), Test (fault injections, model inputs).

## Two faults the tests found

Both were in the earlier version this one was written from, and both were found by a test, not by reading:

- **The heating coil never handed back to the rotor**: the "rotor at 100 %" timer went on counting while the coil
  stage held the rotor at 100 %, so the coil stage was released again in the same cycle it was given back. The
  timer now runs only while the rotor stage itself is in control (test 6).
- **The rotor stage swung** by +-0.45 K with a period of 24 minutes in mild weather: the rotor's efficiency curve
  is steep between 17.5 and 40 % speed and flat above. The stage output is now the wanted share of the full
  recovery and the speed comes from the inverse of the curve; integral time 90 s instead of 30 s (test 6c).

Left out: a weekly calendar, night modes, a low speed mode, alarm acknowledgement in the controller.
Time program and season can be tested at any time of day: the tests set the window around the CPU's hour.

## Known weak points

- **A fan fault during the start: the other fan runs on until the time of the step is over.** Without any write from outside, measured on the simulated CPU on 2026-12-27: the running feedback of one fan lost in step 4 (duct pressures): that fan goes off after
  15 s, the other one keeps its command until the 120 s of the step are over; only then alarm 16 comes and the unit stops in order. The supply fan's feedback lost in step 3: the same until its 20 s are over. Only the run step watches the fans.
  A repair (a fan fault stops both fans at once, in every step) comes with a later version.
- After a start with pre-heat the supply air overshoots (to 22 ... 26 degC for some minutes, the more the warmer
  the unit already is): the heating valve is loaded with 75 % whatever the temperature, and the coil controller
  winds down from there with its 90 s integral time. The 5 K deviation alarm has a
  300 s delay and did not come in the tests.
- **The outdoor sensor wrong or missing at a CPU start: one needless pre-heat in mild weather.** Three cases do it: two readings or more (0.2 s) far too cold; two readings or more out of range; a sensor
  dead from the start. For the last two the reason is that `FB_Sensor` has no last good value yet at a CPU start and holds 0 degC, which is below `PH_ST` (9 degC). The unit does not wait for a good reading: it
  can start 0.5 s after the CPU, with 0 degC. Size, offline, at 12 and 15 degC outdoors, beside a twin with right readings: supply air up to 27.4 and 27.9 degC, 13.0 and 11.9 K above the twin, more than 2 K above it for
  12 and 14 minutes; the season is forced to heating for 1326 s. One wrong reading (0.1 s) costs 0.5 K at most. The likely case in practice is inputs that are zero or out of range in the first cycles after a
  power return. Not repaired in this version.
- **One wrong warm first reading at a CPU start can leave the automatic season on cooling for hours**, when it is between 9 and 11 degC outdoors. The mean begins at the raw first reading, so 25 degC read once
  switches the season to cooling (at 11 degC and above); the mean itself is right again within seconds, but the season goes back only at 9 degC or below. Offline at 10 and 10.5 degC: still cooling when the run ended after 3 h, the
  twin on heating. Some seconds of wrong readings in the first minute do the same. No effect on supply air or valves was measured in this plant model (within 0.2 K and 0.9 %). A start in the cold pre-heats all the same. Not repaired in this version.
- **`otmT` written with 0 or less** (the time the outdoor mean has run) starts the mean again from the present outdoor value, and the season can jump with it. Offline, after 1 h at -10 degC and 2 min at 12 degC: the mean
  went from -4.57 to 12.00 degC and the season to cooling. A value that is no number does nothing. Not repaired in this version.
- **The test inputs of the plant model** (`SBAD_*`, `INJ_*`, `BOOT*`) can be written by any client: a wrong sensor for up to an hour. They go with the model.
- **One wrong sample of a fan's feedback** still counts (by reading, not tested): the supply fan's stops the rotor for that call and counts a start of it;
  both fans' feedbacks gone in one call of step 7, later than 2 s, begin the run-on, so the dampers close 10 s later while a fan may still run down.
- **A written integral of `FB_PI`.** The second copy shows the write and the block starts again from its output. Free, that costs nothing; while the output stands at a limit
  the integral is not known from it, and a set value step back then leaves the output up to 42 % off, more than 1 % for 5 min. Both copies
  written with the same number (300): 33 % for 13 min free, 58 % for 18 min from a limit. Offline, 5 %/K, 120 s, beside a twin.
- GRAPH's own step time and the block's 100 ms sum differ by up to 2 % (an alarm of the 60 s supervision was
  stored at 60.98 and 61.25 s).

**What the second copy of the integral costs:** 8 bytes per `FB_PI`, not retained. In time nothing that could be measured: 0.79 us per call with it and
0.81 us without, on average over about 6000 cycles of 500 calls on the simulated CPU (a PC: take the ratio, not the microseconds). The choice of the pre-heat is
kept twice as well (one Bool): a start in the cold without pre-heat can end in the freeze trip.

**The bumpless start of a PI rests on one sample.** While a stage is not in control, `FB_PI` sets its integral in every call so that the output will
not jump at the take-over; the last of these calls counts. If the temperature is wrong in exactly that call, the integral is wrong by gain times
error and comes back only with the integral time. Measured offline on the bare block with a simple heating model (a bench of the lab, not shipped), not on a CPU, beside a twin without the wrong sample
(5 %/K, 120 s, one call of 0.1 s wrong by 10 K): the valve was more than 5 % off for 57 to 62 minutes, the temperature up to 1.8 K off. The same sample 5 s
after the take-over costs 10 s at most. The trips do not depend on it: the protection chain reads the sensors itself. The repair is chosen (the median of three good values) and not in this version.

## Changed on 2026-12-26 and 27, run on the simulated CPU on 2026-12-27

The alarm page shows three columns now (text, raise time, state), so that the whole alarm text can be read; seen on the page.

**One run of all tests: 97 of 98 checks, 13h failed** (`results.txt`). After it the TEST was changed, not the program: 13h asked for the live
cause of the freeze group (`C_FRZ`), which goes as soon as the trip has stopped the unit; the unit did trip in both runs. It now reads the
latch (`FRZ_L`). Test 13 alone, second run on the same program: 22 of 22 (`results-2.txt`).

**A new build with the sensor block (`FB_Sensor`, "Sensor faults" above) ran all tests in one run: 110 of 110 checks** (`results-3.txt`). New
in it is test 14: TE1 and TE2 out of range for one step and for 2 s: no fault, latch or trip, the unit stays in its run step; for 20 s: sensor
latch after 5.1 and 5.3 s, stopped in order, pump on, running again only after the Reset; one step at 3 degC: freeze latch at once.

- Whether a start pre-heats (`PH_NEED`) is decided once, in the first step. A client that wrote it away made a cold start go on without the
  pre-heat. It is kept twice (`phNeed2`) and decided again when the two differ.
- **One wrong sample of the outdoor sensor** at the start (15 degC) did the same: supply air down to 7.2 degC at -10 degC outdoors, freeze trip at -20.
  The outdoor value is now the middle one of the last three, and a start that turns out cold in the steps 1 to 4 pre-heats after all.
- **The same at a CPU start**: the 1 h mean of the outdoor temperature began at the first reading. 15 degC read there put the automatic season to cooling for 11 to 17
  minutes, and with it the pre-heat away: 7.2 degC, or the freeze trip. Now the mean is the plain average of all readings until an hour is full, so a wrong first one fades from the mean in seconds (not
  always from the season: "Known weak points"); no start is given before the third 0.1 s step of the block, which counts steps, not good readings; and a start in the cold pre-heats whatever the mean of the last hour says (`SEASON_SEL` 2, cooling chosen by hand, still does not).
- **One wrong sample of a damper's "open" switch** stopped both fans: the supply fan from 45.9 to 20 %, more than 1 % off for 125 s, PE1 from 79 to 38 Pa, a start counted
  on each. Now the switch must be gone for 3 s ("When a damper counts as shut", above).
- The PI controller `FB_PI` held its integral inside limits worked out from P in the same call: one bad sample of the measurement moved the
  output from 50 % to 0 or 100 %, back only with the integral time. The integral is now free and stops while the output stands at a limit
  and the error pushes further; a second copy shows a write from outside.
- A value from outside that is no number, or absurd, no longer stays in the unit: time memories, lags and ramps of the model, limits, set values
  and the inputs of the blocks nobody drives are checked or written in every call (test 13: each written once while the unit runs).

**The next build ran all tests in one run: 125 of 126 checks** (`results-4.txt`). New in it are test 15 (the "open" switch of either damper gone for one step, 0.5 s and
2 s: no fan moves by more than 0.2 %, no start counted; for longer: both fans off after 3.0 and 3.2 s, the unit stops in order) and test 16 (outdoor sensor at 15 degC
for one step and 10 s at the start, at -10 and -20 degC: pre-heat, supply air never below 20.9 degC, no freeze latch; the unit was still warm from the tests before). **3d failed: a fault of the test, not of the program.**
The hour ended during the test, the time window it had set began, and the unit started again as it must. The old test fails the same way when the clock is set one minute before the
hour; the repaired one (window two hours away) passes there and at another time (`results-5.txt`).

**The build of this version ran all tests in one run: 134 of 135 checks** (`results-6.txt`). New in it:

- Test 17, a CPU start (STOP, RUN) in automatic season with the first outdoor readings wrong: 15 degC at -10 and -20 degC, for one step and 10 s: pre-heat each time, supply air never below 19.4 degC, no
  freeze latch; -30 degC for one step at +12: no pre-heat. On the program before (`results-7.txt`) all five fail: no pre-heat, supply air down to 7.1 degC at -10, freeze trip at -20.
- Test 15 now loses the "open" switch for 4 s too and asks for the alarm: both fans off 3.0 to 3.8 s after the loss, alarm at once, the unit stops in order and stays off until the Reset.

**15d failed: a fault of the test, not of the program.** It wrote "Manual" and "close" for a damper in the same moment. A block that goes to Manual takes over the running command in its first 100 ms step, so that
nothing jumps, and a command written in that same step is lost. The test now waits 1 s between the two, as the others do, and test 15 passed again: 18 of 18 (`results-8.txt`). A client that writes both at once has the same: write the mode first.

Tested offline only: writes in the middle of a call (`lessons.py` of the confroom example, H1, with SCL stand-ins for the ladder and STL blocks) and the bad sample beside the
plain law; an outside program cannot aim at a place inside a call.

## Not tested

A real CPU, drive, damper, valve or panel; a CPU restart in the middle of the chain; the GRAPH block's own
operating modes (`SW_MAN`, `S_SEL` ...); the rotor frost limit (the model makes no ice); a fault of TE00 or TE7 on the CPU (`BAD_TE00`,
`BAD_TE7`; TE1 and TE2 are test 14); valve position faults, the rotor drive fault injection, the
deviation alarms; cooling without cooling recovery; the season in automatic; the trend and alarm list beyond
looking at them; six of the eight pop-ups (TV1 and TF01 were operated); the flashing alarm step of the step flow
on the page; class C alarms in the alarm list. The time program was tested by moving its window, not by
waiting for the clock.

The screenshots are taken in a browser window without an address bar (`msedge --app=...`) and cut to the page, 1280 x 800: they show the panel and nothing of the machine.

## MQTT

`src/35_mqtt.scl` (the client block of the example `mqtt-publish`, unchanged) and `src/38_ahu_mqtt.scl` (data block
`AhuMqtt`, function `FC_AhuMqtt`, called from Main) publish 24 values once a second, one topic each:
`ahu01/AHU_TE00` ... `ahu01/AHU_DMP_OPEN`. Seen at a Mosquitto broker on the simulator's network: all 24 topics.
`AhuMqtt.On` switches it off.
