# Prompt to reproduce: ahu01

The prompt a user with the TIA Portal skill installed would give their agent to get this example, or one like it.
The original builder had a written description of operation and an earlier version of the same unit for another
controller; the Full prompt below carries the numbers that matter instead.

**Skill version**: the skill has no version number or tag; this prompt fits the skill as of 2026-12-09. The
example itself was built on 2026-11-28 (tests run again on 2026-11-29) with the skill of those days.

## Short

> Use the TIA Portal skill. Build a supply / extract air handling unit with rotary heat recovery, heating and
> cooling coil on a simulated S7-1500 with a plant model, so it runs without I/O. Start / stop as a GRAPH step
> chain, the protection chain in ladder, the rest in SCL. WinCC Unified screens: overview with the unit drawn,
> a pop-up per device, the step chain, alarms, trend. Test it on fast time and report what passed.

## Full

> Use the TIA Portal skill. New project, one CPU 1511-1 PN on S7-PLCSIM Advanced and a WinCC Unified panel
> (1280 x 800), no hardware. Use each language where it fits: GRAPH for the start / stop chain, ladder for the
> protection chain, FBD for its limit checks, STL for a small filter guard, SCL for the rest.
>
> **The unit**: supply fan TF01 and extract fan PF01 on duct pressure (80 / 60 Pa), rotary heat recovery, heating
> coil with valve and pump P1, cooling coil with valve, outdoor and exhaust dampers with end switches. A plant
> model in the CPU closes every loop, with fault injections: freeze, fire contact, emergency stop, pump without
> feedback, each fan's feedback lost, dirty filter, rotor drive fault, damper stuck.
>
> **Modes**: Off / Manual run / Auto; Auto follows a daily time window (6 to 22 h). Device modules for motors,
> valves and dampers: Off / Manual / Auto, interlocks that work in every mode, feedback supervision with a latched
> fault (fans and pump 15 s, rotor 40 s, dampers 45 s, valves 150 s at more than 5 % deviation), running hours
> and starts, bumpless Auto to Manual.
>
> **Start / stop chain** (each step with a supervision time; on a timeout: latched alarm, stop in order, wait for
> Reset): stopped -> dampers open (both end switches, 60 s) -> extract fan (running and at least 10 Pa, 20 s) ->
> supply fan (same, 20 s) -> pressure up (both within 20 % of set value, 120 s) -> pre-heat when it is cold
> (outdoor at or below 9 degC: heating valve 75 %, rotor 100 %, until the supply air is 2 K below its set value,
> 300 s) -> run (watch fans and dampers) -> fans off (40 s) -> run-on with dampers open 10 s, then closed (70 s).
> A trip goes straight to stopped from any step; loss of demand goes to the stop steps.
>
> **Supply temperature**: set value from the extract air (21.5 degC at 18, 16 degC at 23). Heating side: rotor,
> then heating coil; cooling side: cooling recovery when the outdoor air is 2 K warmer than the extract air, then
> the cooling coil. A stage at 100 % for 30 s releases the next, at 0 % for 30 s it hands back; 0.5 K neutral zone.
> Rotor held at 100 % for 20 min after a pre-heat; coil return water kept above 10 degC at all times.
>
> **Protection chain** (latched, Reset only when the cause is gone): freeze (coil return water at or below 6 degC),
> fire contact, emergency stop, pump fault, heat supply pressure and temperature, supply and extract air above
> 50 degC. Any latch trips the unit; freeze or pump fault also forces the pump on and the heating valve to 100 %.
> Filter guard: dirty when the pressure drop exceeds 10 Pa + 1.4 x fan speed.
>
> **Alarms**: about 25, in classes A (trip), B (stops the unit in order), C (notice), as alarms of the panel.
>
> **Screens**: an Overview with the unit drawn from the library symbols (fans and pump turning and coloured by
> state, damper blades and valve positions moving, live and set values); a click on a device opens its pop-up
> with mode, manual controls and state; Sequences with every step, what it does, its requirements and whether
> each is met now, the active step green and an alarm step red and flashing; Alarms with the alarm list and the
> protection latches; Trend; a Test page with the fault injections. A mode band with Off / Manual / Auto and
> Reset on every screen.
>
> **Tests** on the CPU's clock at 20 times real time, each PASS / FAIL with numbers: at rest; start at 0 degC
> (time of each step); orderly stop; Auto with the time window; heating at -5 degC; set value + 2 K; -5 -> +18 degC
> (the coil must hand back to the rotor, the rotor stage must not swing); cooling at +28 degC; freeze trip and
> Reset; every other trip; each start step timing out; Manual on a valve and a fan, interlocks in Manual, dirty
> filter. Operate a pop-up, a stop and start and a trip and Reset on the runtime page. README with what was
> proven, the known weak points and what was not tested.

## Added by hand

What the prompt alone did not produce, or what needed a person:

- **Trial licences** for STEP 7, WinCC Unified and PLCSIM Advanced: activated once per machine, before this
  example.
- **"Activate encrypted transfer"** unticked once for the new HMI panel after its first compile (SKILL.md, "By
  hand"); worked as written.
- Two control faults were found by the tests, not asked for: the heating coil never handed back to the rotor,
  and the rotor stage swung in mild weather (see README.md). One source was refused for a variable named like an
  SCL keyword (`rEf`) and renamed.
- **Library symbols** on the overview came in a second pass, after asking whether TIA has ready symbols; the
  first overview was drawn with plain shapes. The prompt above asks for them at once.
- **MQTT** (24 values once a second, `src/35_mqtt.scl`, `src/38_ahu_mqtt.scl`) was a separate, later request,
  with a broker installed by hand on the simulator's network (see the `mqtt-publish` example).
- Asked for, not built: one shared pop-up per device kind (one pop-up screen per device instead), manual stepping
  of the chain (Continue / Next). The flashing alarm step was compiled but not seen on the page.
- The pictures in `img/` were cropped after the run (the address bar shows the machine name); the README was
  rewritten for publication from the builder's report.
