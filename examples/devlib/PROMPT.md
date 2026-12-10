# Prompt for this example

These are the prompts a user with the public `tia-portal` skill installed would give an agent to get this example
or something similar. The example was built from them and runs (README, 2026-12-10); the prompts are **not yet replayed by a fresh agent**.

## Short

> With the TIA Portal skill, build a small reusable device library for an S7-1500 in SCL: a direct-on-line motor, an
> on/off valve with limit switches, an analog measurement and a PID, each as one function block with interlocks,
> first-out, latched faults, Off/Man/Auto modes, simulation mode and a status word. Prove each block with scripted
> tests on PLCSIM Advanced, then use them in a small tank demo (feed pump, outlet valve, level transmitter, level
> controller) generated from a JSON file.

## Full

> Using the TIA Portal skill (TIA Portal V21, PLCSIM Advanced, WinCC Unified), build a device library version 1.0 in
> SCL with four function block types, `LibMotor`, `LibValve`, `LibAnalog` and `LibPid`. These pin names are fixed
> for later projects. One instance data block per device. Operator commands and set values are inputs with defaults,
> so the HMI and tests can write them. Every block runs every 100 ms.
>
> - Motor: Off / Man / Auto / Local. Four safety interlocks that latch a trip, four process interlocks that don't
>   latch, four start permissives, all 1 = healthy. First-out of the first stopping cause. Feedback faults: none 5 s
>   after start, still there 5 s after stop, lost 1 s while running, and overload at once. Reset clears only what has
>   no cause and never starts in Man or Local. Start limit of 6 starts per hour (sliding window). Retentive run hours
>   and starts, total and since service, with a maintenance-due flag at 4000 h or 10000 starts. Simulation mode.
> - Valve: single solenoid, spring return, fail position closed or open, open and closed limit switches, Man / Auto,
>   four interlocks, faults for not opened / not closed within 15 s, both limits, end position lost.
> - Analog: 4..20 mA scaling, NAMUR NE 43 bad detection with 0.5 s debounce, 2 s filter, HH / H / L / LL with
>   hysteresis and on-delays (5 s, 2 s for HH / LL), hold or substitute value on bad, alarm suppression, simulation.
> - PID: positional, error in % of span, Man / Auto / Cascade, tracking, bad-PV safe output, bumpless transfers,
>   set value ramp 10 per minute, conditional integration, deviation alarm. Write your own SCL instead of PID_Compact
>   if PID_Compact can't do these rules.
>
>
> For every type: an operator command or a button acts on its rising edge (a held or stuck button never starts
> again); a parameter the block cannot use is limited and shown (output `ParLim`, status bit 10); after a CPU stop /
> start the latches, first-out, start history, counters, operator mode and operator-set values are kept and a latched
> trip still needs its reset.
>
> Test one of each with a scripted test bench, with times measured in the PLC: feedback faults at 5 s and 1 s, an
> interlock stopping in one cycle with the right first-out, the 7th start in a short window refused, maintenance due
> after 4 min from 3999.95 h, the valve's travel fault at 15 s, filter 63 % at 2 s, the limit delays and hysteresis,
> wire break, bumpless Man/Auto, anti-windup at the output limit, ramp 50 -> 70 in 120 s, cascade and tracking.
> Also test every rule that list leaves out (motor faults 2 and 4, permissives, local stop and the start limit on
> a local start, the reset input's edge, fail-open valve, substitute value, PID reverse action, Ti 0, Td, the
> anti-windup at the low limit, the deviation alarm, hold on a bad PV) and a restart of each type. Write each result
> as a JSON file and fill the README's result column from the files.
>
> Then build a demo tank from a `devices.json` file: tank 0.5 m2 x 2 m, feed pump 4 l/s, outlet on/off valve plus a
> control valve (8 l/s full open, square root of level), level transmitter, level controller at 50 %, high-high
> switch at 95 %. Wire it: the pump stops on level HH, trips on the switch, and stops on bad level; the valve closes on
> level LL; the controller tracks 0 % while the valve is closed. Tests: fill from empty to 50 +-2 % within 15 min
> without passing 60 %, HH stop and restart, the high-high switch trip, wire break. Add a spare pump with one JSON
> entry. Last, plan (or build) a WinCC Unified overview with one shared faceplate per device type in two styles: ISA-101
> high performance and traditional colours.

## Added by hand

Skill version: the `tia-portal` skill of this repository as of 2026-12-10, TIA Portal V21, PLCSIM
Advanced, WinCC Unified PC runtime.

What the prompts alone did not produce, done by hand or by a later instruction:
- The **encrypted-transfer** step of the new HMI panel (one untick in the TIA window, as the skill's "By hand" says).
- **No faceplate type** was drawn: a Unified faceplate type cannot be generated (its content is neither exported nor
  written by Openness), so each overview has one shared view per type filled from the selected device (README,
  deviations). A user who wants real faceplate types draws them by hand.
- The **restart, edge and `ParLim` rules** and the extra tests were added after the first build, not in the
  first prompt; they are now in the Full prompt above.
- The **contract decisions** (Status bits per type, PID `Mode` 1..3, `RunHrsSvc` / `StartsSvc`, `ResetIn` on the
  valve, first-out of a trip while stopped) were added after the first build; the pin tables are a fixed contract for
  later versions.
