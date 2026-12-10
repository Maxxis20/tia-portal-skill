# Prompt to reproduce: dh-ex2

The prompt a user with the TIA Portal skill installed would give their agent to get this example, or one like it.
It goes with `DESCRIPTION.md` of this folder (the description of operation; copy it next to the prompt).

**Skill version**: the skill has no version number or tag; this prompt fits the skill as of 2026-12-09. The
example itself was built on 2026-11-29 by a fresh agent with the skill of that day, in 33 min 41 s.

## Short

> Use the TIA Portal skill. Build the district heating substation in DESCRIPTION.md (hot water loop and heating
> loop with an outdoor curve) on a simulated S7-1500, three times: once in SCL, once as FBD, once as ladder, all
> running at once, each with its own small plant model. One WinCC Unified screen with three panels side by side
> drawn with the library symbols. Test all three the same way, show me they agree, and screenshot it.

## Full

> Use the TIA Portal skill. New project, one CPU 1511-1 PN on S7-PLCSIM Advanced, no hardware. Build the
> controller in DESCRIPTION.md. It was written for another make of controller: take its functions, signal names,
> set values and limits, ignore its block names, file names and Modbus map.
>
> - **Three times**, all on the CPU at once, each with its own instance data block and the same member names:
>   `DH_ST` in SCL, `DH_FBD` as a function block diagram, `DH_LD` as ladder (pumps, alarms and enables as rungs,
>   the curve and the PI controllers as boxes on the same sheet). Filter, PI, curve, delay and plant model may be
>   written once in SCL and shared.
> - The numbers that matter: hot water at 58 degC; heating supply from a three-point curve, 58 / 41 / 20 degC at
>   -20 / 0 / +20 degC outdoor, cut to 18 ... 70; outdoor sensor valid -45 ... +50 degC, fallback 0 degC, filter
>   900 s; summer stop above 18 degC for 3600 s, back below 16 at once; PI dead band 0.5 degC; high / low alarms
>   with their delays from the description; one common alarm, not latched.
> - **Add pump faults** (not in the description): one motor protection input per pump. Hot water pump fault: alarm
>   only, the hot water valve keeps controlling (water still flows when a tap opens). Heating pump fault: alarm
>   and the heating valve closes to 0 %. Both into the common alarm.
> - **A plant model per controller** (there is no I/O): turns valve and pump commands, outdoor temperature and hot
>   water tapping flow into the three temperatures, so both loops settle at plausible values.
> - **Screen**: three panels side by side headed "SCL", "Function block diagram", "Ladder" with their data block,
>   drawn by one function called three times. Each panel: both loops as a schematic (district heating side, heat
>   exchanger, control valve, pump, sensors), live temperatures, set values, valve positions, the alarms by name,
>   inputs for that plant's outdoor temperature and tapping, trip and reset buttons per pump. Use the ready symbols
>   of the WinCC Unified library, not home-made circles; pumps green running, red stopped or tripped; a tripped
>   pump's alarm lamp flashes.
> - **Tests**, the same on all three, by writing and reading values on the simulated CPU (fast time is fine), with
>   numbers: settled state; heating pump trip and reset; hot water pump trip and reset; a tapping step (the valve
>   reacts, the temperature comes back); an outdoor step (curve, valve and supply temperature follow); the outdoor
>   sensor out of range (fault, fallback used); summer stop. The three must agree within 0.5 degC and 2 % valve
>   once settled; a difference is a fault in one of them: find and fix it. Operate one trip and one reset from the
>   screen and read them back from the CPU.
> - Deliver: the sources (or a generator that writes them), screen and test scripts, two screenshots the agent
>   takes itself (`shot-normal.png` with all six loops settled, `shot-p2-fault.png` with all three heating pumps
>   tripped), and a short README: what was
>   built, what was checked, what was not, where the skill cost a retry.

## Added by hand

What the prompt alone did not produce, or what needed a person:

- **Trial licences** for STEP 7, WinCC Unified and PLCSIM Advanced: activated on the machine before the run.
- **"Activate encrypted transfer"** unticked for the new HMI device after its first compile (SKILL.md, "By
  hand"); the agent did it itself with the skill's screenshot-and-click helpers, as the skill describes.
- The demo-mode notice of the runtime page and old browser tabs were closed before clicking on the page.
- After the run the end values were read from the CPU once more by hand, to check the report's numbers.
- The screenshots were cropped after the run (the browser's address bar shows the machine name; they are not part
  of this folder), and the README of this folder was written after the run from the agent's report.
- Not produced by the run: the agent's tests left out the hot water and heating temperature alarms, the TE1 and
  TE2A sensor faults and the delays at their default lengths (the plant model cannot make those faults); the
  set value limits of the description are not enforced.
