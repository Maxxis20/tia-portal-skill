# Prompt to reproduce: confroom

The prompt a user with the TIA Portal skill installed would give their agent to get this example, or one like it.
The result is a floor of eight conference rooms on one simulated S7-1500, every room an instance of one SCL
function block, generated with its data block from a room list (`rooms.json`). Each room has a room sensor
(temperature, RH, CO2, PIR), a VAV box and heating and cooling radiators with valves, occupied / standby /
unoccupied modes, a heating - dead band - cooling sequence, CO2 / RH / cooling demand on the airflow, alarms with
inhibits and a plant model. The floor adds a weekly schedule with holidays, min / avg / max aggregates, a duct
pressure reset for the air handling unit AHU01 (its sources in `ahu01/src`, on the same CPU), a GRAPH start / stop
sequence for the floor, a WinCC Unified floor page and one room view shared by all rooms. Tests run on the CPU's
clock at 20 times real time, one room first, then the floor.

The same task was built on other building automation platforms too. The first builds came from a short prompt and
follow-ups; two rounds of checking then listed requirements no prompt had produced. The Full prompt below asks for
all of them.

**Skill version**: the skill has no version number or tag; this prompt fits the skill as of 2026-12-10.
Results: see [README.md](README.md).

## Short

> Use the TIA Portal skill. Build a repeatable conference room program on my simulated S7-1500: room sensor
> (temperature, RH, CO2, PIR), a VAV box and heating and cooling radiators with valves. One SCL block per room,
> generated from a room list. Test one room first, then make a floor of eight rooms with their own bindings, fed by
> my AHU01 on the same CPU. WinCC Unified: a floor plan with averages, highs and lows, and one room pop-up for all
> rooms. Test on fast time and report what passed.

## Full

> Use the TIA Portal skill. Same project as my AHU01: CPU 1511-1 PN on S7-PLCSIM Advanced, WinCC Unified panel
> MTP1000 (1280 x 800), no I/O. SCL for the rooms and the floor, GRAPH for the floor's start / stop.
>
> **One room = one function block** `FB_Room`, one instance data block per room, generated with the floor's call
> code from a JSON room list by a script. A new room is one entry and a regenerate. Every input is a binding in the
> list: the room's plant model, the building schedule, a member of the AHU data block, a Modbus sensor, or any SCL
> expression. Inputs: temperature, RH, CO2, PIR, airflow, damper, supply air temperature, duct pressure.
> Outputs: VAV airflow set value (l/s), heating and cooling valve 0..100 %.
>
> **Room control**: occupied while the PIR is held (15 min off-delay), standby while the schedule says in use, else
> unoccupied; movement at night makes the room occupied. Set values heating / cooling: occupied 21 / 24, standby
> 19 / 26, unoccupied 16 / 28 degC, offset +-3 K (not in unoccupied). Heating valve - dead band - cooling valve,
> two PI loops (band 5 K, Ti 300 s). Command chain per valve: PI -> operator manual -> sensor fault safe position
> -> condensation guard -> interlock "never both open", acting on the value that goes to the valve; "open" is
> above 0.5 % everywhere; show on the plan when an interlock acts. A held loop tracks its real valve, never winds
> up and never steps open when the hold ends; with no demand it shuts at once. The loops never see a bad
> temperature (last good value); a 3 s spike of -40 degC moves no valve more than 2 %; a temperature fault acts
> after 5 s (heating 30 %, cooling shut) and returns bumpless.
>
> **Airflow** = the largest of CO2 demand (mode minimum at 800 ppm to maximum at 1000 ppm), cooling assist (cooling
> valve 80 -> 100 %), RH demand (60 -> 70 %RH) and the mode minimum. Maximum 12 l/s per seat, occupied minimum 40 %
> of it, standby about 0.5 l/s per m2, unoccupied 0. A sensor fault is out of range, not-a-number or bad status
> (every bound value brings its status). A flat line (no change for 60 min of occupied time) is only a maintenance
> WARNING, shown on the page, never a fault and never a rogue zone; a crowded room with high CO2 is NOT a fault. CO2 or RH fault: a
> fixed fallback airflow. The CO2 limit stays 50 ppm above the CO2 set value whatever the operator writes.
>
> **Also per room**: mode override 1 / 2 / 3 (anything else = auto), expires after 4 h (0 = never). Condensation
> guard: dew point (Magnus) within 2 K of the chilled water (15 degC) shuts cooling, with an alarm; 0.5 K
> hysteresis, 60 s on and off, on at once when temperature or RH is faulted. Alarms as panel alarms in two classes:
> CO2 above 1200 ppm for 10 min (50 ppm hysteresis, never from a faulted value), temperature 2 K off its band for
> 15 min (held off 60 min after a mode change), sensor fault 30 s, airflow 20 % off for 5 min (not while the AHU
> is stopped, the duct pressure is low, or 5 min after its start), two valve fault placeholders. Operator set
> values RETAIN. A plant model per room with test inputs for people, extra heat, extra RH, a broken sensor and a
> blocked VAV box.
>
> **The floor**: CR101..CR108 (20, 16, 8, 8, 4, 4, 10, 6 seats; 60, 45, 24, 24, 12, 12, 30, 16 m2), north and south
> rows, one room west, corridor ring, core, lounge. One room's temperature from my live Modbus TCP room sensor
> (float in an input register) through MB_CLIENT, stale after 30 s; the rest from their models. Aggregates: min /
> avg / max of temperature, CO2 and RH over good values only, with the count ("7 of 8"); occupied rooms, rooms in
> alarm, total airflow. AHU01 supplies the rooms' supply air temperature and duct pressure. A weekly schedule
> Mon-Fri 07:00-18:00 with holidays (New Year, May Day, 24-26 Dec) on local time with daylight saving.
>
> **Start / stop as a GRAPH sequence** `Seq_Floor`: Idle -> Request (schedule in use or a room occupied after
> hours; AHU run request) -> Hold (AHU in its run step; 5 min, reset frozen, airflow alarms held) -> Released ->
> RunOn (15 min after an after-hours request, none at the end of the schedule) -> Idle. Duct pressure reset, trim
> and respond every 2 min: most open damper above 90 % -> +4 Pa, below 70 % -> -2 Pa, 50..150 Pa, never a step,
> frozen outside Released. A rogue zone (damper above 95 % for 30 min with its airflow alarm, or a sensor fault) is
> left out and named; all rogue -> hold. Regenerating with a ninth room keeps the operators' values and overrides.
>
> **HMI**: a floor page with each room filled blue / green / orange by its temperature band, borders for occupied
> and alarm, name, temperature, CO2, RH, mode, airflow, valve bars scaled to the room's own maximum; "fault" in
> place of a faulted value, never a number; forced mode, interlock, dew guard and rogue zone marked. Air marks run
> along the main duct while the AHU runs and into each room while it gets air, with its damper blade drawn. A side
> card: aggregates, after hours, rogue zones, supply air, reset, the sequence step and what it waits for. A tap on
> a room opens ONE room view shared by all rooms, which room is chosen per operator station, never shared: mode
> and override, set values with +/- buttons, valves with Auto / 0 / 100 %, airflow, alarms, a trend. Text at least
> 11 px, nothing overlapping or cut off; screenshots.
>
> **Tests** at sim-speed 20, each PASS / FAIL with numbers, each setting its own start state and restoring and
> reading back what it changed. One room: unoccupied holds 16 degC; occupied set values and airflow; CO2 raises
> the airflow; heating -> dead band -> cooling -> heating with a "both open" latch in the controller; standby after
> the off-delay; each alarm delay proven from both sides. Then one test per requirement above (spike, override
> against the interlock, guard, crowded room, flat line, night occupancy and run-on, reset rate and freeze, rogue
> zone, holiday, daylight-saving dates with a test clock, ninth room, restart), and the floor: two rooms occupied
> and only they respond, schedule closed stops everything, aggregates recomputed by the test, a supply air change
> seen in three rooms, the live sensor read. README with what passed, what failed and why.

## What the prompt alone did not produce

What the builder had to add by hand or work out on this platform, by measuring (see `SKILL_NOTES.md`, `HMI.md`):

- **AHU stop with the floor's dampers open**: AHU01's fan stopped so fast that its motor supervision tripped while
  the room dampers stood open; a fan ramp-down of 10 s fixed it.
- **PI release**: the first active cycle after tracking sets the integral again from that cycle's measured value
  (a value that jumped while held gives no P step); with no demand the valve shuts at once and never steps open.
- **Simulation speed**: scale 50 stops this CPU (cycle time exceeded with eight rooms and AHU01); the tests use 20,
  so a long test (the crowded room, 2 h of CPU time) is split over several calls.
- **Daylight saving**: `RD_LOC_T` with the CPU's time zone set to a UTC+2 zone (33) still switched at
  the CET hours 2 / 3. The switch hours 3 / 4 had to be set through Openness
  (`TimeOfDayDaylightSavingTimeStartHour`, `TimeOfDayStandardTimeStartHour`).
- **One room view in Unified**: a pop-up shared by many rooms needs a faceplate type, which cannot be made by
  script, and a screen window has no tag prefix. The room view is an overlay on the floor page; a hidden item's
  property holds the chosen room, so each operator station has its own, and every button writes the room of the
  station that pressed it.
- **Modbus**: MB_CLIENT would not compile when called from SCL; it is called from a small STL block. The simulated
  CPU reaches only the simulator's own network: a real sensor elsewhere needs a route or a forward on that PC.
- **Names TIA refuses** in SCL sources (`dt`, `nT`, `ref`, `fb`, `ovl`, a static named like the called block's parameter) were
  found one compile at a time.
- The two checking rounds (faulted sensors in the aggregates, interlock bypassed by manual, no air at night, alarm
  inhibits, stepping reset, no fallback for CO2 / RH faults, crowded room taken for a fault, tests that sample
  instead of latching) came as written requirements; the Full prompt above includes them.

## What you need

- TIA Portal with STEP 7, WinCC Unified and S7-PLCSIM Advanced (trial licences activated once, by hand).
- The TIA Portal skill installed in your agent, with access to the engineering PC as its README describes.
- AHU01 in the same project (its sources ship in `ahu01/src`), or say that stand-in supply air and duct pressure
  values will do.
- Optional: one Modbus TCP room sensor to prove a live binding. No other I/O: the plant models stand in for it.

## Add to the Full prompt

> **Deploy without losing operator values**: adding a room or changing one block must keep every other room's set
> values, overrides, the week table, holidays, run-on and reset values in the CPU. Write one source file per
> instance data block, import only the files that changed, and load only the changes (not hardware + all blocks).
> Test it: change values, add a ninth room, redeploy, compare every value, remove the room again.

