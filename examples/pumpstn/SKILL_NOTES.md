# What this example taught the skill

Found while building the pumping stations (TIA Portal V21, S7-PLCSIM Advanced, WinCC Unified PC Runtime,
2026-12-12). Each item says whether it was merged into `SKILL.md` / `reference/findings.md`.

## Program and sources

1. **A time-warp of your own beside `sim-speed`** (merged, SKILL.md "Run tests on fast time"). One global
   `"G".Dts` = CPU seconds of the tick x `"G".Warp`, used by every timer of the program and by the plant model,
   multiplies with the simulator's `sim-speed`: Warp 10 x speed 20 = 200x, 7 model days in 39 minutes, a whole
   day in a few minutes. What does NOT follow the warp and has to be scaled by hand each tick: the library blocks'
   own `RUNTIME` timers (ramp `RampUp`/`RampDn` x Warp, analog filter `FiltT` / Warp, PID `Ti` / Warp) and every
   GRAPH step time `.T` (keep step times in SCL on the model clock and hand GRAPH Bools; the page shows the SCL
   seconds). Feedback supervision times of the library (CPU seconds) stay as they are: the model answers in one
   tick.
2. **GRAPH as a step holder, SCL computes the transitions** (already the batchmixer pattern) scaled to 21 GRAPH
   instances of five types (one per pump, four per station): each SCL block computes exclusive transition Bools
   from the step of the last tick; the generated unit block calls the GRAPH DB right after its owner. A step chain
   with only Bools has no priority problem: make the alternatives out of one step mutually exclusive in SCL.
3. **One-tick lag between a GRAPH step and the owner's outputs** (merged, SKILL.md GRAPH section). The owner reads `S_NO` of the
   last tick, so its command follows the new step one tick later; anything that must act in the step's first
   tick (a forced 100 % speed when storm mode starts) is computed in SCL from the same condition as the
   transition, not from the step number.
4. **Nested start values of multi-instance members in a generated instance DB** (merged, findings, proven):
   `DATA_BLOCK "S1P1" "FB_Pump" BEGIN Drv.OpMode := 2; END_DATA_BLOCK` and `LIC.OpMode := 2;` start the library
   drive in Auto and the library PID in Auto after a download. Array start values in a declaration: `HF :
   Array[0..23] of Real := [0.60, 0.45, ...];` (square brackets).
5. **First build without errors at 3,600 generated lines** when names TIA refuses were avoided from the start
   (merged, SKILL.md name list): besides the known `dt`, `n`, `ref` also kept away from `Tod` (TIME_OF_DAY),
   `T2` (timer operand), one-letter names `C`, `c`, `k` (not proven to fail; cheap to avoid).
6. **A changed struct type used as an FB input** (`"PumpCmd"`) re-initialised every instance DB of the FBs that
   use it on `load sw`, and the start values of the generated instance DBs (`Area`, `IsVsd`, `QNom`, modes) WERE
   kept even though their source file was not re-imported. Checked by reading them back (seen once; findings).

## Tests on the simulator

7. **Reads are not atomic with the program cycle** (merged, SKILL.md tests). A write followed at once by reads of
   two blocks can straddle a tick: the model's feedback read before the tick, the pump's command after it ("run
   feedback True, command False" right after a thermal trip). Wait for the program's tick counter to advance by
   two (`G.Ticks`) after a write before reading its effect. Read a step-synchronous value from the block that owns
   it (`FB_Pump.SeqStep`, `SeqSec`), not from the GRAPH DB's `S_NO`, which changes in the same cycle as the
   owner's other members are still from the step before.
8. **A test that waits for "the last read before midnight"** must re-read the day after the values: the loop's
   time-of-day can be one cycle old.
9. **Openness access question after a VM restart**: the dialog belongs to the "Siemens" window, so `tia.sh dialog
   press "Openness" "Yes"` does not find it, and the waiting host times out. Click Yes from a screenshot, then
   `tia.sh start` again (it attaches) and click Yes once more for the new host.

## Control design (examples, not skill rules)

10. **A float backup must add pumps, never take them away.** The first version let the backup's pump count
    replace the level control's while the transmitter was healthy: at the high float during a storm it stopped two
    of three pumps. `want := MAX(level want, backup want)`.
11. **A measurement window that starts at a pump start must not check the speed during the ramp.** The capacity
    measurement discarded every run because the VSD was below 99 % in its first seconds.
12. **Dry running needs water near the intake.** On a long rising main a VSD at 90 % beside a running fixed-speed
    pump is at shut-off (check valve shut) and draws little current; a dry-run check on current alone stopped it.
    The current check now works below the duty start level only.
13. **A level held constant by a test looks like a frozen transmitter** to the station's own supervision after
    10 min with a pump at full speed: the model's forced level carries a 1 cm wave.
14. **Inflow while pumping**: a volume balance over the window (meter mean, trapezoid, + area x level change over
    the same 120 s) is exact where the regression slope is biased by a PI moving the speed inside the window.

## Fault round of 2026-12 (offline)

15. **Repairs bring faults.** Of six must-fix findings of the reader after the first round, four came from the repairs; the
    second read found two more, one of them from the reader's own proposal. Read repairs again, and again.
16. **A test must fail without its repair.** 11 guards were taken out one at a time; three tests did not notice. Two of
    them compared a counter that could not see the event (a gap of one cycle): watch the pump, not its counter.
17. **A strange number in a test is worth a look.** A backup came after 340 s instead of 300: a wave at the low float
    started the second pump again for 40 s, because stop requests were dropped one after the other while the wired stop
    takes all at once. Whatever stops by wire must also clear every request in the same cycle.
18. **A run feedback alone must not hold a shared place** (generator, changeover): a hanging contact then stops the
    station for good. Drive fault plus no current = the pump does not run.
19. **An array index must not hang on a number that a client can write.** All members of a block are writable by default over
    OPC UA and from a page, also the inner ones: a pointer of a ring buffer, a counter, the number of the station. Out of
    range means a program error, and without its OB the CPU stops. Limit the index in the line before it is used. To find
    them, write -1, 0, 33 and 32767 into every whole number of the running program and see whether it goes on.
20. **Two pumps running dry together hide from a check that looks at a pump alone.** If all running pumps draw too little and
    nothing knows the level, they are dry.
21. **A dry stop that is the normal end of an emptying must not count towards the lock** of the pump.
22. **Loss of several feedbacks at once is one event with one cause**: look for the common cause before latching a fault in
    each drive.

23. **offline**: a repair against drive faults after a voltage dip hides the pump that causes the dip: the station restarted 109
times in 6 h. A limit on the number of dips made it worse (all three drives in fault). What works: note which pump started
last before each dip, and keep that one out after the second time, never more than one pump.

24. **offline**: "all running pumps draw little current" means a dry well or a shut main. Ask a second signal (the high
float) before stopping them.

25. **offline**: in the first call after a CPU start a library block has not restored its own latched state yet. A caller that
reads it before the call (`IF ready AND NOT #Drv.Tripped THEN #Drv.OpReset := TRUE`) resets a trip nobody has looked at. Leave
such decisions out of the first call.
