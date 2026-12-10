# Prompt to reproduce: pump-sequence

The prompt a user with the TIA Portal skill installed would give their agent to get this example, or one like it.

**Skill version**: the skill has no version number or tag; this prompt fits the skill as of 2026-12-09. The
example itself was built on 2026-11-28 with the skill of that day.

## Short

> Use the TIA Portal skill. Make a new project with a simulated S7-1500 and build a pump start sequence as a GRAPH
> step chain: idle, pre-check, start drive, running, stopping, with a supervision time on the steps. Interlocks in
> ladder, a simulated drive in SCL, and a WinCC Unified screen with the step flow, the interlocks, a speed trend
> and an alarm list. Test it on the simulated CPU and tell me what passed.

## Full

> Use the TIA Portal skill. New project, one CPU 1511-1 PN on S7-PLCSIM Advanced, no hardware.
>
> **What to build**: one pump with a start / stop sequence.
>
> - The sequence is a GRAPH block with five steps: IDLE, PRECHECK, START DRIVE, RUNNING, STOPPING.
>   - IDLE -> PRECHECK on Start.
>   - PRECHECK -> START DRIVE when the start permissives have held for 3 s (and the step has lasted 3 s); back to
>     IDLE on Stop. Alarm if it is still waiting after 15 s.
>   - START DRIVE: run command on. On to RUNNING when the drive reports running and 1 s has passed; to STOPPING on
>     Stop. Alarm after 10 s without running feedback, or at once when a forced-stop interlock drops.
>   - RUNNING: run command on until Stop. Alarm at once when a forced-stop interlock drops.
>   - STOPPING: run command off; back to IDLE at standstill plus 1 s. Alarm after 15 s.
>   - On an alarm the step is held, the run command goes off and the run request is cleared. Reset acknowledges,
>     puts the chain back to IDLE and gives the drive a 1 s reset pulse.
> - Interlocks in ladder, one rung each (TRUE = fulfilled): safety chain closed and no drive fault give "forced
>   stop OK"; drive ready, drive not in Local and room temperature below 30 degC give "start permissive OK".
> - A drive and safety chain simulator in SCL, since there is no I/O: speed ramps at 200 per mille a second to the
>   set value, "running" at 90 % of it, a latched drive fault, test switches for trip, emergency stop, no
>   feedback and Local. Speed set value 600 per mille, shown in rpm with 1450 rpm nominal (so 870 rpm).
> - Everything the screen and the tests use in one data block; commands as one integer (1 start, 2 stop, 6 reset).
>
> **Screen** (WinCC Unified, one page): the step flow as five boxes, the active one green, the step in alarm red,
> with a flashing "sequence alarm" box; a row per interlock with a lamp; the drive with a blade that turns while it
> runs and a speed gauge; Start, Stop, Reset buttons; the test switches; a trend of the speed; an alarm list.
>
> **Tests** on the simulated CPU, by writing and reading values (fast time is fine), each PASS / FAIL with numbers:
> idle state; normal start (time per step, 870 rpm at the end); orderly stop; no running feedback (alarm after
> 10 s, step held, Reset to IDLE); safety chain opens while running (alarm at once, run off; Reset with the chain
> still open gives IDLE but no permissive; a new start waits in PRECHECK and alarms after 15 s); drive fault
> while running (fault stays latched until Reset); room too warm (no permissive, held in PRECHECK, starts 3 s
> after it cools); Stop during START DRIVE; drive in Local. Also operate Start, a safety chain trip and Reset from
> the screen itself and read the result back from the CPU.
>
> Keep the sources as text files in this folder, write a README with what was proven and what was not tested.

## Added by hand

What the prompt alone did not produce, or what needed a person:

- **Trial licences** for STEP 7, WinCC Unified and PLCSIM Advanced: activated once per machine, before this
  example (see SKILL.md, "By hand").
- **"Activate encrypted transfer"** unticked once for the new HMI device after its first compile failed on the
  password rules (SKILL.md, "By hand").
- The demo-mode notice of the runtime page closed before clicking on the page.
- The design came from an earlier version of the same pump sequence for another controller (step list, interlocks,
  numbers); the prompt above carries those numbers instead.
- Left out on purpose, not asked for: the GRAPH block's own manual modes, a "feedback lost" supervision in the
  running step, a real room sensor. The screen is drawn with plain shapes, not with library symbols.
- Screenshots were taken by hand; they show the machine name in the address bar and are not part of the skill.
