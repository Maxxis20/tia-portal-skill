# ahu01: an air handling unit in five languages, with GRAPH step chain, device pop-ups, trend and alarm list

An air handling unit (supply and extract fan, rotary heat recovery, heating coil with pump, cooling coil, two
dampers) on one simulated CPU 1511-1 PN (S7-PLCSIM Advanced) with a WinCC Unified operator panel, TIA Portal V21.
The unit has no I/O: a plant model in the controller closes every loop. Written by an AI agent with this skill,
from a description of operation and an earlier version of the same unit for another controller.

Prompt to reproduce: [PROMPT.md](PROMPT.md)

![Overview: the unit drawn with library symbols, live values, set values](img/overview.png)

**Every stop acts on the fans and dampers beside the GRAPH chart, since this version.** Before, an orderly stop went through the chart alone: while the chart was held in its step (manual, halt or step mode, set from the engineering tool), the stop command stopped neither fan and a fan fault only
one of the two. Now `FB_AHU` works out itself whether the fans may run (`FAN_EN`: demand, no alarm of the chain, no fan fault) and shuts the dampers when the fans have stood for the run-on time and 5 s more. A project built from an earlier version has the fault: **take the new `40_ahu.scl`.**
"Repaired" below has each fault with its test, before and after.

**A client can no longer hold it: the data of the chart is read-only for clients since 2026-12-27** (`ExternalWritable` off on every member, set by `scripts/graph.py`; clients can still read it). TIA's default leaves 49 values writable, and a project built with an earlier version of this skill has that fault too:
**build it again.** Measured on the simulated CPU, page and chart as built on 2026-12-27: a WinCC Unified page wrote each of the 11 values that did harm into the running chart; none arrived, the unit ran on undisturbed, both fans stood 4 s after the stop command, and the unit started again.

What a held chart did **in the version before**, measured on the simulated CPU on 2026-12-27, by TRUE written once into `SW_MAN`, `SW_TAP`, `RT_DATA.MOP.MAN`, `RT_DATA.MOP.TAP` or `RT_DATA.MOP.HALT` of `Seq_AHU_DB` through the interface of the simulator:

- **A fan fault** (the running feedback of one fan lost) **stops only the fan that has it. The other fan keeps its command and the dampers stay open** (watched for 60 s); the alarm is up. Without the write both fans stand after 23 s (supply fan's
  fault) and 24 s (extract fan's), and the dampers shut. Measured with each of the five values.
- **The stop command does not stop the fans** (watched for 120 s and 120 s more), without an alarm. All five values.
- Freeze, fire and emergency stop still stop both fans and shut the dampers, because they act on the devices directly: both fans stand 36 s after the freeze begins and 4 s after the fire (38 s and 4 s without the write), with each of the five; the emergency stop
  takes the command from both fans within 1.1 s and the dampers are shut 30 s later at most, after a write into each of the 49.
- Why: a fan fault stops the unit in order, through the chart (its input `Abort`), and the chart does not move. **Every stop that went only through the chart was open to the same**: a requirement of a start step not met in its
  time (dampers not open, extract fan, supply fan, duct pressures, pre-heat; alarm 16), the sensor TE1 or TE2 failed (alarm 20, `SENS_L`), the end of the time program or of the extended run. A damper lost while running held both fans off directly, but
  the rest of that stop went through the chart too.
- Six more of the 49 did something else: `OFF_SQ` and `RT_DATA.MOP.OFF` stopped the unit without an alarm and the next start did not run; `RT_DATA.MOP.INIT` stopped the fans and the chain started again by itself; `RT_DATA.MOP.OPS_ZERO` stopped the unit with
  an alarm and the next start did not run; with `RT_DATA.MOP.TMS_HALT` TRUE or `SACT_DISP` FALSE the unit ran on, and after the stop command or a fan fault the fans stood but the chart did not get back to step 0 and the dampers stayed open. The other 38: no change seen
  in the run, the emergency stop, the stop and the next start. These were not measured again on the new version.

**Proven** on the simulated CPU on 2026-12-31: `test.ps1`, all 37 tests in one run at 20 times real time, 254 of 254 checks
(`results-16.txt`, sources 19ba7406 by `scripts/srcid.py`, read back from the CPU before the first test; the version before, a4e0c08c, gave the same count: `results-14.txt`; the runs of the versions before: "Changed on 2026-12-26 and 27"). A first try the same day was stopped by the runner after the first test (3 of 3 checks): its look at the call counter asked for a name that AHU01 does not have; the name was put right and the whole run started again. **This run loaded the program only, with no page;
the pages were not built or opened with this program, last with that of 2026-12-27.** On 2026-11-28 the screens were operated on the runtime page at real time (a device switched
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
| 6 Run | | stays | a fan (module fault) or a damper that holds the fans off (below) at once; a damper lost for 5 s |
| 7 Fans off | dampers stay open | both fans without feedback, 2 s | 40 s |
| 8 Run-on, dampers | dampers open for the run-on time (`RUNON_S`, 10 s), then closed | run-on over and both closed | 70 s |

- Every step leaves to step 0 on a **trip**; steps 1 to 6 leave to step 7 when the demand goes.
- **A fan fault** in any of the steps 1 to 6 stops both fans at once and latches the alarm. The fans start again only after the Reset and after the chain has been in step 0.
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
  - The pre-heat can be taken back: 30 s without a break at `PH_ST` + 0.5 K (9.5 degC) or more, in the steps 1 to 4, and the start goes on without it.
  - What happens *when a step is entered* (decide the pre-heat at step 1, store the step times) is SCL on the
    change of `S_NO`; the outputs of the actions (`DmpCmd`, `EfCmd`, `SfCmd`, `TempOn`, `RunOnAct`) are read from
    the block's data block and go to the device modules as automatic commands.
- A trip in the run step passes through step 7 for one logic step (0.1 s, the stop branch is the first
  alternative there); the interlocks have everything off in the same step.
- **If the chain does not follow** (still in a start step or the run step 5 s after a stop, not in step 0 after 130 s, or 10 s over the time of a step), alarm 16 comes with the number of the step it stands in.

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
without TE00 the unit goes on with 0 degC (and so pre-heats at a start, in mild weather too), without TE7 with the fixed set value `ST_FAULT_SP`. A value inside the range at or below the limit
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

**When a damper counts as shut for the fans**: at once when its module no longer commands it open; when the "open" switch is gone, whatever
the "closed" switch says, after `DMP_DLY` (3 s, 0.2 to 10). So one wrong sample of the switches does not stop the fans.
The 3 s are safe because a damper needs 30 s to shut: one that runs shut by itself is still 88 % open when the fans stop, 3.5 s after it began
to move (offline). Do not set `DMP_DLY` near the running time of a faster damper.
When a damper holds the fans off in the steps 2 to 6, the alarm of the chain comes with it: the unit stops in order and waits for the Reset. The fans never
start again by themselves after it.
Both end switches of a damper wrong at once ("closed" on and "open" off) count through `DMP_DLY` too since this version.

**Alarms**: 25 bits `AL01` ... `AL25` (8 class A = the latches, 13 class B, 4 class C), counted in `N_A`, `N_B`,
`N_C`, each a discrete alarm of the panel. Acknowledging is the alarm list's own; Reset is the controller's.

**Time**: the logic of `FB_AHU` runs every 100 ms of the CPU's clock (the block adds up `RUNTIME` and returns
until 0.1 s have passed), so the numbers are the same at any time scale of the simulator.
**Do not move the call into a slow task** (by reading): `FB_AHU` counts at most 0.5 s per call, so called less often than that all its times run slow, and above 1 s between two calls it stands still without a message.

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

## Repaired: what was wrong, the test, before and after

"Before" is the version published before, with one test hook added (`results-10.txt`); "after" is the version of 2026-12-27 (`results-9.txt`). Both on the simulated CPU, the same tests. The present version passes them all again (`results-14.txt`); what it changed: the last two rows.

| Fault | Test | Before | After |
|---|---|---|---|
| Chart held in the run step: the stop command, a fan fault, TE1 or TE2 out of range, a damper lost | 19a to 19e: seven stops, the chart held in five ways | 35 of 35 fail: a fan runs on or the dampers stay open | 35 of 35 pass: both fans off after 0 s (stop), 14.8 to 15.7 s (fan fault: the 15 s supervision of the fan), 4.8 to 5.8 s (sensor), 2.9 to 3.6 s (damper); dampers shut at most 48 s later, alarm up; a Reset with the chart still held starts nothing |
| A fan fault in a start step: the other fan ran on until the time of the step was over | 19f, chart free, both fans in the steps 2 to 5 | 3 of 7 fail: a fault in step 3 (extract fan) and step 4 (both) | 7 of 7: both fans off after 14.8 to 15.4 s |
| Outdoor sensor out of range, or far too cold, in the first 2 s after a CPU start: a needless pre-heat. **Repaired from 9.5 degC outdoors up** ("Known weak points") | 18b at 12 and 15 degC | pre-heat, supply air up to 27.7 degC | no pre-heat, supply air at most 19.6 degC |
| One warm first reading at 10 degC outdoors left the season on cooling | 18b | cooling | heating |
| The hold of the rotor (20 min) stayed after a pre-heat that was taken back, and kept the cooling season away. Found by the CPU run of the other repairs | 18b, 12 degC, -30 read for 2 s | season not cooling after 700 s | cooling |
| `otmT` written with 0 or less started the outdoor mean again | 18c | mean from -8.6 to 12 degC, season to cooling | mean unchanged |
| Both end switches of a damper wrong at once stopped the unit until a Reset | 18a, run again with 0.3 s (`results-11.txt` after, `results-12.txt` before) | both dampers: the unit stops, alarm | both dampers: supply fan moves by at most 0.2 %, no alarm |
| The same needless pre-heat between 9.5 and 11 degC outdoors | 18b at 10 and 9.8 degC (`results-14.txt`); before: offline only, A6 of `lessons.py` | pre-heat, supply air up to 27.3 degC | no pre-heat, supply air at most 19.6 degC |
| The last supply air temperature before the sensor is lost for 3 s is 8 K wrong: it was held | 20 (`results-14.txt`); before: offline only | heating valve up to 16.4 % off in the gap | at most 0.2 % in the gap, 0.8 % after it |

18a first lasted one step (0.1 s) in `results-9.txt` and `results-10.txt`. It passed on the version before too and proved nothing, so it was made longer; the program is the same.

19f allows 17 s now (the 15 s supervision of a fan and 2 s for the poll). It allowed 22 s in `results-9.txt` and `results-10.txt`, and three cases of the version before passed it at 20.4 to 21.1 s: with 17 s they fail, by that record. In `results-14.txt`: 14.5 to 15.7 s.

With the trips (freeze, fire, emergency stop, heat supply, pump) the chart was held in the same five ways, 40 cases, and the time of each of the five start steps with a held chart, 25 cases: all pass after (19a2 to 19e3); not run on the version before.

## Known weak points

- After a start with pre-heat the supply air overshoots (to 22 ... 26 degC for some minutes, the more the warmer
  the unit already is): the heating valve is loaded with 75 % whatever the temperature, and the coil controller
  winds down from there with its 90 s integral time. The 5 K deviation alarm has a
  300 s delay and did not come in the tests.
- **Repaired on 2026-12-31: a manual value written by a client could be lost now and then.** The manual commands, speeds and valve positions (`..._MCMD`, `..._MSPD`, `..._MPOS`) were in-out parameters of `FB_Motor`, `FB_Valve` and `FB_Damper`, copied in at the call and back
  at its end; a write in between was overwritten without a message. Now they are inputs; the block says when it has a new value (change to Manual, a value out of limits), and the caller writes it, only while the pin still holds what the block was given: copy these lines with the call.
  Measured on the simulated CPU, single writes at random moments, 20 times real time, four pins (`results-15.txt`, AHU01 as part of the example `confroom`): before 1 of 5369 lost (`RO_MSPD`), now 0 of 5380 and, measured a second time, 0 of 5371. **One in 5369 is so rare that 0 of 10 751 alone does not show the repair** (without it 0 would come about one time in seven);
  offline, one write before every statement of a call, it does (`lessons.py` A7, `results-17.txt`): in Auto and in Manual lost at 30 to 46 of about 2520 places before, at 0 of about 2650 now, on each of the 12 pins.
  **One place is left:** in a call in which the block itself puts a speed or position out of limits back into them, a write between the caller's comparison and its assignment is still lost (1 of about 2650 places, only in such a call; before, 44 to 46). In the cycle in which a device changes from Auto to Manual it still takes over the running state, and a write just before that is overwritten: that is the purpose.
- **At 9.0 to 9.5 degC outdoors two wrong readings (0.2 s) at a CPU start still give a needless pre-heat: supply air up to 13.9 K too warm, more than 2 K for 11 minutes** (offline, not in `lessons.py`: 0 degC read at 9.2 and 9.4 degC, for example from inputs that are not yet up after a power return; one reading does nothing). The pre-heat is taken back after 30 s at `PH_ST` + 0.5 K (9.5 degC) or more. In the version before it was taken back only at 11 degC: two readings (0.2 s) or more of 9 degC or less
  between 9 and 11 degC gave a supply air of up to 27.3 degC (offline, 18 of the 40 cases of A6). On the CPU: 18b at 10 and 9.8 degC.
- **The outdoor sensor wrong for longer at a CPU start still gives needless heat in mild weather** (offline, 12 degC outdoors): out of range for good, it counts as 0 degC after 5 s, by design, and the unit starts after 5.2 s with a pre-heat, supply air up to 27.4 degC; -30 degC read for the first
  60 s: also up to 27.4 degC, the pre-heat step itself is left out. On the CPU 2 s of either were tested, not more.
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

**The start of a PI takes the middle one of three values.** Up to the version before it rested on one sample: one call of 0.1 s wrong by 10 K and the valve was more than 5 % off for 57 to 62 minutes, the temperature
up to 1.8 K (offline, simple heating model, 5 %/K, 120 s).
Now `FB_PI` begins only when it has three good values from three calls in a row; until then the output stays. Then it begins like a plain PI that has followed the output: P of the middle one of the three goes onto the output at once, on top of the integral of the
tracking, which is worked out from the middle one too. A value held through a sensor fault is the middle one of the last three good ones. The block has an input `GOOD` for this: FALSE while a value is held in front of it. Offline (`lessons.py`, A5) the valve was up to
16.5 % off beside a twin before, now at most 1 %; on the CPU test 20. The return water controller after a CPU start, first `TE1` 60 degC where 18.5 is right (offline): valve to 100 % before, now it stays at 0.

**The price, with nothing wrong: the start comes two calls later when control begins in the very first call or in the call in which the value comes back after a fault.** Offline, block alone, two simple processes: **at calls of 1 s the largest deviation was 19.1 instead of 18.1
in the very first call and 13.7 instead of 12.9 after a fault** (added up 2.4 and 2.8 % more); at calls of 0.1 s, as in this unit, the deviation added up at most 0.3 % more. In 58 runs of the whole unit beside the version before (a bench that is not shipped), none with right readings was worse.

**Worse than the published version in this case: `TE1` out of range (reads 200 degC) in the first step after a CPU start.** The protection opens the heating valve to 100 %, and it now comes down from there with the controller: **return water up to 9.3 K off its set value,
8.5 K before** (offline, too warm; the same bench, not shipped). The version before shut the valve at once only because its integral was taken from the wrong value. The unit inside `confroom` is the same program and has this too.

**What stays:** two wrong values among the three still win. A value read wrong while the loop is in control acts through P in that call, as in every PI. The trips do not depend on any of this: the protection chain reads the sensors itself.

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
- **The same at a CPU start** (the version before this one): the 1 h mean of the outdoor temperature began at the first reading. 15 degC read there put the automatic season to cooling for 11 to 17
  minutes, and with it the pre-heat away: 7.2 degC, or the freeze trip. Now the mean is the plain average of all readings until an hour is full, so a wrong first one fades from the mean in seconds; no start is given before the third 0.1 s step of the block, which counts steps, not good readings; and a start in the cold pre-heats whatever the mean of the last hour says (`SEASON_SEL` 2, cooling chosen by hand, still does not).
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

**The version published before this one ran all tests in one run: 134 of 135 checks** (`results-6.txt`). New in it:

- Test 17, a CPU start (STOP, RUN) in automatic season with the first outdoor readings wrong: 15 degC at -10 and -20 degC, for one step and 10 s: pre-heat each time, supply air never below 19.4 degC, no
  freeze latch; -30 degC for one step at +12: no pre-heat. On the program before (`results-7.txt`) all five fail: no pre-heat, supply air down to 7.1 degC at -10, freeze trip at -20.
- Test 15 now loses the "open" switch for 4 s too and asks for the alarm: both fans off 3.0 to 3.8 s after the loss, alarm at once, the unit stops in order and stays off until the Reset.

**15d failed: a fault of the test, not of the program.** It wrote "Manual" and "close" for a damper in the same moment. A block that goes to Manual takes over the running command in its first 100 ms step, so that
nothing jumps, and a command written in that same step is lost. The test now waits 1 s between the two, as the others do, and test 15 passed again: 18 of 18 (`results-8.txt`). A client that writes both at once has the same: write the mode first.

Tested offline only (`lessons.py`, A1 to A7: `python3 lessons.py`; it uses parts of `../confroom/lessons.py`): writes in the middle of a call (H1 of the confroom example, with SCL stand-ins for the ladder and STL blocks) the bad sample beside the
plain law, and a client's write before every statement of a call (A7); an outside program cannot aim at a place inside a call.

## Not tested

A real CPU, drive, damper, valve or panel; a CPU restart in the middle of the chain; the GRAPH block's own
operating modes beyond the five of test 19; the rotor frost limit (the model makes no ice); a fault of TE00 or TE7 on the CPU (`BAD_TE00`,
`BAD_TE7`; TE1 and TE2 are test 14); valve position faults, the rotor drive fault injection, the
deviation alarms; cooling without cooling recovery; the season in automatic beyond the tests 17 and 18; the trend and alarm list beyond
looking at them; six of the eight pop-ups (TV1 and TF01 were operated); the flashing alarm step of the step flow
on the page; class C alarms in the alarm list. The time program was tested by moving its window, not by
waiting for the clock.

The screenshots are taken in a browser window without an address bar (`msedge --app=...`) and cut to the page, 1280 x 800: they show the panel and nothing of the machine.

## MQTT

`src/35_mqtt.scl` (the client block of the example `mqtt-publish`, unchanged) and `src/38_ahu_mqtt.scl` (data block
`AhuMqtt`, function `FC_AhuMqtt`, called from Main) publish 24 values once a second, one topic each:
`ahu01/AHU_TE00` ... `ahu01/AHU_DMP_OPEN`. Seen at a Mosquitto broker on the simulator's network: all 24 topics.
`AhuMqtt.On` switches it off.
