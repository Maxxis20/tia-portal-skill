# Batch mixer with cleaning in place on TIA Portal

A recipe-driven batch mixing skid in the ISA-88 spirit (ANSI/ISA-88.01, IEC 61512-1), kept simple: phases with ONE
shared state model, a recipe procedure that runs them with parameters, cleaning in place (CIP), a batch report. SCL
and GRAPH for an S7-1500 (CPU 1511-1 PN) simulated by PLCSIM Advanced, the plant model on the same CPU, a WinCC
Unified page (MTP1000, 1280 x 800). Everything runs on a simulated CPU: no real I/O, no real panel.

> **State of this version.** Compiled in TIA Portal and run on the simulated CPU on 2027-01-01 with library 2.0.0: all tests in ONE run on one load (sources 02f6402a by `scripts/srcid.py`), 227 of 227 checks, the check of the inputs among them, `results/2027-01-01-lib-2.0.0-cpu.log`. The state before, with library 1.3 (6866f932), gave 227 of 227 on 2026-12-30 (`results/2026-12-30_2-cpu.log`); the result tables below are of that run. **Both runs loaded the program only, with no page; the pages were opened on 2026-12-30, before the last changes of the library ("Operator pages").** Commit ids in the heads of logs are of the author's working repository and cannot be looked up here; the fingerprint in the second line can be compared. What only the offline tests (`faults.py`) show is marked "offline". The pictures are of the version before.

The plant: a 1000 l vessel on load cells; liquids A and B (coarse + fine dosing valve each, pumped ring main), a minor
ingredient C (dosing pump at 100 / 20 %); an agitator; a jacket with steam shut-off, heating control valve and cooling
water valve; bottom outlet, transfer pump, routes to product tanks P1 / P2; CIP supply and return with conductivity
and temperature. The devices are the library of `../devlib` (version 2.0.0, copied unchanged into `src/08..19`).

**Every input of a library block that this example does not use is assigned in every call.** An input that a call leaves out keeps for good what a client writes into it. One write did this before (offline): `TT01.Sim` = TRUE while
heating kept the steam open, 135.6 degC after 200 minutes; `P_C.LocRem` = FALSE fed 145 kg of C instead of 20, HOLD and ABORT did not stop the
pump; `CT01.Sim` = TRUE released the vessel as clean at 1.5 mS/cm (limit 0.2). Scaling, fail positions and supervision times are assigned too.
Tests W1 and W2 of `faults.py` fail on the sources before; W3 needs the new wiring and cannot run on them. On the simulated CPU each of the 232 BOOL inputs was written once: none keeps the value (`scripts/pins.ps1`; the list of the inputs comes from `scripts/pins_list.py`).

**One wrong temperature sample no longer costs the controller its integral part.** At the start of the soak `FB_Temp` drops
the integral that the ramp built up, once, when the temperature is within 1 K of the set value. One sample of 0.1 s was enough: read by mistake while the
vessel still lagged, it put the output more than 1 % off for 27 to 29 minutes (40 to 75 % at worst; the vessel at most 0.7 K off). Now the temperature must stay
in the band for 10 s (test D2, beside a twin without the wrong sample. D2 sends one wrong sample and two in a row: since version 1.3 `LibAnalog` passes on the middle one of the last three values, so a single one
no longer reaches `FB_Temp` and would test nothing there; two do, and the 10 s have to hold them off; on the CPU `BmF41`: two wrong samples in a row leave the integral at 40 %, it is dropped 122 s later, when the vessel is there). The controller's tracking input goes through `"G".TempTrk`, bound in the
call; `make_src.py` stops if a block writes an input that the call sets to a constant, because the constant would win (test D1).

**The over-temperature trip must not rest on the one transmitter its controller uses.** It did: `TT01` simulated meant no trip. It now works out
the temperature from the current itself, and trips as well when `TT01` is simulated or stands more than 5 K away from the current for 2 s
(W3, offline, with the wiring taken out: 2 s; on the CPU `BmF42`, a build of its own with `TT01` scaled 0 to 40 degC: trip 2.1 s after the steam opened, `results/2026-12-27-cpu-w3.log`). It is still the same ONE sensor: one that reads low is not seen. A real plant needs a
second sensor with its own trip, outside this program.

**A gap in the running feedback of the agitator no longer costs the controller its integral part.** Heating needs the
agitator at 20 % or more. One call without its feedback made that condition false, and the controller tracked 0: at the end of a ramp with 1000 kg the
integral went from 40 to -60 % and the vessel was up to 2.0 K colder than a twin without the gap in the next 15 minutes. Now the condition falls after 1.5 s, and at once
when the drive is off, in fault or tripped (the drive's own feedback supervision, 1 s, comes first). Test D3; on the CPU `BmF43`: a gap of one call or 0.5 s leaves the integral where it is, 5 s holds the phase.

**One wrong temperature sample no longer moves the whole ramp.** TEMP starts a ramp from the actual temperature: at START, at a new
set value, at a RESTART. It took it from one sample. Beside a twin without the wrong sample: 10 K too high at the start of a cooling step from 75 to
35 degC heated the vessel to 81.4 degC (800 kg; 83.8 with 300 kg); a RESTART in a ramp with one sample that read the target skipped the ramp, vessel up to
26 K off; 10 K too low at START left it 13.8 K behind. Now the ramp starts from a value that follows `TT01` by at most 0.2 K/s and takes a value that
stands for 15 s; the controller takes over only when the two agree within 1 K. For one tick, 2 s and 10 s the vessel stays within
0.4 K of the twin (test D4, offline). On the CPU (`BmF44`, 2 s and 10 s): the set value in use starts within 0.6 K of the vessel, and the cooling step warms it by at most 1.2 K. A wrong value that stands longer than 15 s is a real one for the program.
The over-temperature trip reads the same transmitter as the controller: a transmitter that reads too low without a fault blinds both. A plant needs a
second, independent sensor or a thermostat for the trip.

The parameters stay open to a client that may write the instance data blocks (tuning and set value limits of TIC01, alarm limits, filters, ramps, speed limits; the whole list is in `results/offline/W1.json`): let no client write there except through the page.
Whether an OPC UA client may by default was not measured.

**The data of the GRAPH charts is read-only for clients** (`ExternalWritable` off, set by `scripts/graph.py`). TIA's default leaves it writable, and one write can keep a sequence from stopping. That a page's write is
refused was measured on the charts of `pump-sequence`, `ahu01` and `confroom`, not here; the attribute is the same.

**The start of the controller takes the middle one of three values** (the README of `examples/devlib`, "The start of `LibPid`"). TEMP lets the controller go at a moment of its own choice, so it waits for three good calls itself (`TvGood` in `FB_Temp`). When the agitator comes back
above 20 % the controller is let go by the library's rule (by reading, not tested here).

**A full product tank stops the flow, by hand too.** In the version before, the room in P1 or P2 was looked at only while TRANSFER waited for its route: by hand 600 kg into a tank at 2800 of 3000 kg ended at 3398 kg with the pump running on, and a running TRANSFER while 400 kg came from elsewhere ended COMPLETE at
3298 kg, no alarm (offline, on those sources). Now a tank counts as full at 2950 kg, or when its content is no number, and as free again below 2900 kg: its route valve shuts, the transfer pump stops, an alarm comes, and a running TRANSFER is held (cause 15). Nothing starts again by itself: TRANSFER goes on with ACK and RESTART, by hand
the operator opens and starts anew. Test H20, offline: 2950 kg in all these cases; on the simulated CPU (`BmF46`): 2950 kg, pump off and route shut by hand, TRANSFER held with cause 15 and complete after the tank was emptied and RESTART, both tanks. **The tank content is a number of the plant model here, not a measurement.** A real tank needs a level measurement for this, and an overfill switch that is wired to the pump, not through this program.
The version before was shown to overfill offline only; if you run it, take this one. A tank content below -1 kg is no content: the tank counts as full, no TRANSFER into it, no batch for it (H23, `BmF49`).
**A TRANSFER no longer stands still without a message.** With P2 full and `XV_P2` stuck half open, a TRANSFER to P1 stayed RUNNING in step 4 with no alarm, for the 1800 s looked at (offline). Now it is held after 10 s with cause 15 (H21, `BmF47`); put the valve right, then ACK and RESTART.
A broken level of raw tank C (`LT_C`) refuses the START of a dose of C but does not stop one that runs: the vessel's scale doses it, and it ends at its target.

**Known weak point: this program cannot stop the feed when a dosing valve is stuck open.** In the plant as described nothing stands behind the dosing valves: the coarse and the fine valve of a liquid are side by side, there is no shut-off valve, and the program has no hand on the ring main pump. All it can do is
take the command away from a valve that does not follow. Measured offline: the coarse valve of A stuck open at about 190 kg in a dose, then ABORT or STOP, or no command at all (the program then holds the dose):

| Valve stuck | 1000 kg in the vessel (it holds 1000 l) | first weight alarm, 1300 kg | second, 1450 kg | scale at the end of its range, "measurement bad" |
|---|---|---|---|---|
| fully open | after 269 s | 375 s | 422 s | 468 s |
| 30 % open | after 898 s | 1237 s | 1401 s | 1558 s |

- **The vessel is over full BEFORE the first weight alarm.** Both limits are settings of this program (`LimH` and `LimHH` of `WT01` in `devices.json`), not limits of the scale, which reads to 1500 kg and a little above.
- **What the state says, and why.** ABORTED and STOPPED mean "it is over, the weight is final". While a valve is not proven closed that is not true, so the phase stays in ABORTING / STOPPING, with no time limit. The program does not end it by itself, not even when the scale stands
  still: a scale at the end of its range stands still while liquid runs, and so does one that sees only a trickle. (The version before ended after 10 s and said ABORTED with the feed running.)
- **What the operator gets**: 10 s after the command went away an alarm of its own, "valve or pump NOT closed, liquid may be flowing: shut the supply by hand", on the alarm list and in the phase's window. It comes in every state, also in HELD and after the end, and goes only when the valve is proven closed.
- **The way out is a person**: shut the supply by hand, look, then ACK of the dose phase. An ACK of the procedure does not end it (H22, `BmF48`). The phase goes to ABORTED / STOPPED, the alarm stays, and the weight is marked "not final" when the scale was bad or still moving. The program cannot check what the person says. An ACK that the batch procedure gives does not count.
- **What the unit may do after that ACK**: the ACK ends the state and nothing else. As long as the valve is not proven closed no dose, no TRANSFER, no CIP and no batch starts, and a reset of the valve's fault does not help, because the fault stays while its cause stays. AGITATE and TEMP do start. That is a decision: they bring no liquid,
  and whether to stir or heat a vessel that may be filling over its rim is the operator's call; the program does not take it away and does not warn about it.
- **Emptying the vessel by hand: no, not in that state.** The outlet valve `XV_OUT` is interlocked with "Dosing active" in manual operation too, a dosing valve that is not proven closed counts as that, and the transfer pump does not run without an open outlet. The only way is to close the supply first
  and to get the dosing valve proven closed; then outlet, route and pump work by hand (offline test `H19`; the refused starts also on the CPU, in `BmF45`).
- **On the simulated CPU** (`BmF45`, A stuck fully open, ABORT): the alarm after 10.5 s; ABORTING for the 15 minutes looked at, the scale at the end of its range and "bad" the whole time; after a person's ACK ABORTED within 1.2 s; the starts refused as above.
- None of these messages stops the liquid, and neither do the weight alarms.
- What a real plant needs: a shut-off valve in series, or the contactor of the ring main pump, driven by a high level switch, WIRED and not through this program. A weight alarm just above the weight that the batch may reach would tell earlier; it stops nothing either.

## Files

| File | What |
|---|---|
| `src/10..19_Lib*.scl` | the device library (copy, never changed here) |
| `src/30_g.scl`, `src/32_FB_PhaseState.scl` | types, the global block `"G"`, the event log (ring of 200); the ONE state model |
| `src/36_FB_Plant.scl`, `src/38_FB_Ilk.scl` | plant model with fault inputs; shared interlocks, over-temperature trip, clean expiry |
| `src/40_FB_WtHold.scl` | the weight of a dose over a hold: what must still fall, dosing by hand, the question |
| `src/40_Seq_Dose.graph`, `src/41_FB_Dose.scl` | the ONE dosing type |
| `src/44..50_*` | AGITATE; TEMP, TRANSFER, CIP (each a GRAPH sequence + an SCL block) |
| `src/54..58_*` | recipes (master, control recipe), batch report, procedure (GRAPH + SCL) |
| `src/34`, `39`, `80_*.scl`; `src/51`, `55_*.scl` | GENERATED by `make_src.py`; by `make_cip.py`, `make_rcp.py` |
| `devices.json`, `materials.json`, `recipes.json`, `cip.json` | the plant as data |
| `make_hmi.py`, `hmi/*.ps1` | the page, generated and checked (texts fit, no overlap, scripts run against a mock) |
| `test.ps1`, `test2.ps1`, `test3.ps1`, `test4.ps1`, `results/` | tests 1..8; 9..12, 21, 22; 13..20, 23; fault tests `BmF31` .. `BmF49`; their result files |
| `faults.py`, `results/offline/` | offline tests without TIA: faults of other builds (B1..B4), the weight over a hold and what stands around it (H1..H23), what a second reader broke (R1..R17), writes in the middle of a cycle (L1..L4) |
| `fill_results.py`, `PROMPT.md`, `SKILL_NOTES.md`, `shots/` | test table writer; the task as a prompt; skill notes; pictures |

One 100 ms tick (`FB_Unit`, a `RUNTIME` gate) drives everything; phase timers count ticks of the CPU clock.
Cross-block data goes only through `"G"`. A GRAPH sequence only keeps the step: every transition is a Bool computed
in SCL, and devices are driven by SCL outputs gated by the phase state. What survives a power loss is `VAR RETAIN`.
**Do not move the call into a slow task** (by reading): the gate gives one tick of 0.1 s per call at most, so called less often than every 0.1 s all times of the program run slow (in a task of 0.5 s five times), and
above 1 s between two calls it stands still without a message. The library blocks count up to 30 s between two calls since version 2.0.0 ([devlib](../devlib/README.md), "What 2.0.0 changes"); the limit here is the one of this program.

## Build and run

```
python3 make_src.py; python3 make_rcp.py; python3 make_cip.py; python3 make_hmi.py   # generate + check
tia.sh start; tia.sh sim-start; tia.sh build <folder> batchmixer
tia.sh sim-on batchmixer <address>; tia.sh load; tia.sh sim-speed 20
```

Tests: copy `test*.ps1` and `rcp_names.json` to one folder on the Windows machine with TIA Portal, define the
functions once (`tia.sh sim ". '<dir>\test.ps1'; . '<dir>\test2.ps1'; . '<dir>\test3.ps1'; . '<dir>\test4.ps1'"`), then one call each:
`BmT1` .. `BmT8`, `BmT9a` .. `BmT9d`, `BmT10` .. `BmT12`, `BmT16`, `BmT19`, `BmT20`, `BmT21a`, `BmT21b`, `BmT22`,
`BmT23`. A full batch is up to 2.5 h of plant time, so 13, 14, 15, 17, 18 are `BmT<n>Start`, `BmT<n>Poll` until it
says `done`, `BmT<n>Check`. Each test starts from `BmHome`. Fetch `results/`, run `python3 fill_results.py`.

The page: `tia.sh hmi`, then `tia.sh run - 900 < hmi/<file>` in this order: `hmi_tags1` .. `hmi_tags7`, `hmi_alarms`,
`hmi_process`, `hmi_process_2` .. `_4`, `hmi_recipe`, `hmi_sequence`, `hmi_report`, `hmi_trend`; then
`tia.sh hmi-start` (the skill's hand step for encrypted transfer). Each file rebuilds its screen. Pictures at
`sim-speed 1`.

## Phases and the state model

Index: 1 DOSE_A, 2 DOSE_B, 3 DOSE_C, 4 AGITATE, 5 TEMP, 6 TRANSFER, 7 CIP, 8 PROCEDURE. Each phase holds one
`FB_PhaseState` working on `"G".Ph[idx]` and adds only its acting logic.

- **States**: 0 IDLE, 1 RUNNING, 2 HOLDING, 3 HELD, 4 RESTARTING, 5 COMPLETE, 6 STOPPING, 7 STOPPED, 8 ABORTING,
  9 ABORTED. An "-ing" state ends when its action is done, or after 10 s with an alarm (STOPPING and ABORTING of a dose
  go on until its end weight is final; with a valve that stays open only a person's ACK ends it: "Known weak point").
- **Commands** (pulses): START (IDLE, with the phase's start checks), HOLD (RUNNING, RESTARTING), RESTART (HELD), STOP
  (RUNNING, HOLDING, HELD, RESTARTING), ABORT (any active), RESET (COMPLETE, STOPPED, ABORTED, once the cause is
  acknowledged with ACK). Priority ABORT > STOP > HOLD.
- **Hold causes**: 1 time-out, 2 no flow, 3 weighing fault, 4 device fault, 5 operator, 6 procedure, 7 power loss,
  8 interlock / condition lost, 9 dry run, 10 over-temperature trip, 11 return blocked, 12 weight changed during the
  hold, 13 a dosing valve of another material open, 14 the vessel does not get empty (CIP: check the return and the zero of
  the scale), 15 product tank full (TRANSFER). A fault holds, never completes.
- **Refused** = command x 100 + why (1 START .. 6 RESET; why: 1 wrong state, 2 stock too low, 3 outlet not closed,
  4 another dose, 5 weight below 150 kg, 6 route busy / no room, 7 vessel not empty, 8 CIP active, 9 not clean, 10 batch
  active, 11 cause not acknowledged, 12 device fault or not in auto, 13 parameter out of range, 14 start checks,
  15 cleaning liquid in the vessel, 16 aborted batch without a release, 17 weight not at rest, 18 weight changed: decide,
  19 scale bad, 20 a dosing valve is open; in the log only: 21 supply valve not proven closed).
  Refusals, state changes, causes and decisions go to the event log.
- **Power back**: RUNNING / HOLDING / RESTARTING come back HELD (cause 7), outputs off; RESTART goes on.
- **Ownership**: a phase owns its devices while not IDLE; the generated `FB_Own` puts an owned device back to auto
  unless its owner is HELD (manual use then logged and counted). Interlocks sit in the device blocks, in every mode.

## Dosing (one type for A, B, C)

Check (devices proven closed, outlet closed) -> Tare (stable within 0.5 kg for 3 s) -> Coarse (coarse + fine; pump
100 %) -> Fine (fine; pump 20 %) -> Settle (3 s with both devices proven closed) -> Verify -> Done. Under tolerance: up to 3 fine pulses of 1 s, then an
operator decision; over: decision (accept with a reason, or abort). START needs: no CIP, no other dose (one scale),
outlet closed, stock above heel >= target + 5 %, devices healthy and in auto, no cleaning liquid in the vessel, target and
tolerance a number in their range. A device that is not proven closed after the feed holds the dose; it is never COMPLETE and
cannot be accepted with a valve open.

- Coarse closes at net >= target - pre-act (A 12, B 9, C 1 kg), fine at net >= target - in-flight; both on the
  filtered weight plus the filter's lag (1 s x nominal rate); the learned in-flight covers pipe and closing time.
- **In-flight learning** after a good dose (no hold, pulse or decision, |error| < 3 x tolerance): `inflight += 0.5 x
  error`, at most 0.3 kg per dose, limits A / B 0..3 kg, C 0..0.3 kg; start 0, C 0.07 kg
  (fine rate x fall and closing time: more than half its tolerance); retained.
- Time-out = 1.5 x ((target - pre-act) / coarse rate + pre-act / fine rate) + 30 s of feed; no flow = open by feedback
  but < 20 % of the expected gain in 5 s (and at least 0.4 kg expected: less is lost in the scale's noise); weighing fault = a step > 10 kg in 0.5 s that the flow does not explain.
  Each holds the phase and offers "accept as is" or abort.
- Hold: outputs off at once. Restart: settle 3 s, then fine if the remainder is below the pre-act, else coarse.

### The weight over a hold: the block does not guess

There is one scale. Whether a change during a hold is material or a lying scale, `FB_WtHold` never decides:

- **At the hold** it knows how much is still on its way (kg sent less kg shown, through valve closing time, fall and the
  filter of the scale). At rest, 5 s after the valves are proven shut, the scale must show that amount, both ways within
  the tolerance of the dose; then it is the weight of the hold. After a power loss the last weight kept takes its place.
- **RESTART** goes on only when the scale is within `band` (0.5 kg, C 0.1 kg) of that weight. It is refused while the
  scale is not at rest, is bad, or a dosing valve is open.
- **Outside the band** the dose stays HELD and the page shows both weights and two buttons. *The material is in the
  vessel*: the scale is believed, the difference is reported as "added", the dose goes on to its target. *The scale is
  wrong*: the weight of the hold is believed, the rest is dosed by difference. Each answer is an operator action in the
  report with time, both weights and the choice. Nothing answers it by itself: no time, no ACK, no CPU start. ACCEPT is
  offered again only after it.
- **By hand** in a hold with a valve of the dose's own material: tare, weighed, counted for the target. Spoilt by a step
  of the scale it books nothing, and the question comes.
- **A valve of another material** opened during a dose holds it (cause 13); its kg, estimated from valve time and rate, are
  in the report, and the question comes at RESTART even if the scale looks right.
- **ACCEPT** of a held dose keeps nothing of the weight: what is on the scale when it goes on is booked, and when the weight
  was decided anew it must be accepted again.
- **While no dose runs** a dosing device that is not closed holds the batch (cause 13); its kg, by valve time and rate and never
  more than the raw tank has lost (a limit switch that is lost on a shut valve is no flow; while the tank is being filled
  its loss cannot be seen, then valve time alone counts, more than really ran through a half open valve), are in
  the report ("ran in while no dose was on") and in the consumption.
- **STOP / ABORT** book the weight at rest; with a bad scale or a step the last sure weight, marked. A valve that does not
  shut keeps the dose in STOPPING / ABORTING until it is proven closed or a person acknowledges; a valve of another material that does not shut ends it after 60 s,
  with the last sure weight, marked. The batch record closes after that.
- **Consumption** is the weighed amount less "added". When the weight is in doubt it is the drop of the raw tank's own
  level, marked "tank level" (range 5500 kg for A and B, 200 kg for C: a level signal of 0.2 % is worth 11 kg and
  0.4 kg); only if that is bad or the tank was filled meanwhile, valve time x nominal rate, marked "valve time".

Known limits: a limit switch that blinks for more than 0.5 s on a shut valve books a few kg each time. a step of the scale below 10 kg while a valve feeds is not noticed; a slow drift neither. Kg by a leaking
valve of another material that reports "closed" are not seen until the scale shows them.

## AGITATE, TEMP, TRANSFER, CIP

**AGITATE**: 10..100 %, drive ramp 20 %/s, new set values while running; START at >= 150 kg, orderly STOP below
130 kg. Hold keeps the speed unless the agitator caused it; power loss and abort stop it.

**TEMP**: the set value ramps from the actual value with holdback (waits while the actual lags > 3 K); the soak timer
counts only within +-1 K. One PI (library TIC01 in cascade), output -100..+100 % split range: +5..+100 heating, -5..-100
cooling, dead band both closed. Change-over: the open side closes, the other opens only once that is proven closed
and after 5 s; "heating open" = shut-off AND control valve; each side is interlocked on the other. Heating needs the
agitator >= 20 % (interlock, 1.5 s for a missing feedback; the PI tracks 0 meanwhile). After the first 10 s without a break in the soak band one tick of tracking
takes the ramp's load out of the integral part. Over-temperature: alarm at the set value in use + 5 K; trip latched at
95 degC, independent of the controller: heating off, cooling 100 % once heating is proven closed, TEMP holds (cause
10). The trip stays until a person acknowledges it (ACK on TEMP, in any state, or on the procedure) below 90 degC; the
procedure's own acknowledgements do not reset it. A jacket valve fault holds TEMP (cause 4). Hold: ramp and soak frozen, the controller keeps the frozen set value.
Restart: back to the soak with the kept timer when in the band, else a new ramp from the actual value.

**TRANSFER**: waits for the route (free, product tank with room for the content + 5 % below 2950 kg; else "route busy"), opens
route valve and outlet, starts the pump 5 s after both open feedbacks, runs to < 5 kg plus 20 s, closes, frees the
route. Refused while cleaning liquid may be in the vessel; the content of an aborted or stopped batch needs the button
*Release the aborted batch* first (logged, for one START within 60 s: there is no drain or reject route). By hand the valves to P1 and P2 open only when no batch is on
and nothing waits for a release. Dry run (not falling 15 kg in 15 s): alarm, hold. Hold: pump off, then valves; restart in reverse order.

**CIP** (`cip.json`): pre-rinse water 5 min; caustic 15 min counted with the return >= 72 degC; rinse to < 0.5 mS/cm;
acid 60 degC 10 min if `P[1]` = 1; final rinse to < 0.2 mS/cm, at least 3 min; drain 2 min and until the vessel is empty (< 5 kg, else cause 14 after 15 min). START with < 5 kg (or
cleaning liquid), no batch, no dose. Holds on > 50 kg while it supplies (cause 11) or a step over its maximum time (cause 1). Hold: supply stops, the return
drains, timer frozen; held > 10 min repeats the step. As soon as the supply can bring any liquid (valve commanded, or not closed with the pump on, or not closed for 3 s)
the vessel counts as "cleaning liquid" (retained) and as not clean, until a CIP has finished: the valves to P1 and P2 stay
shut, by hand too. A CIP that was broken off is started again and first drains what is there, any amount. For a limit switch that lied there
is a button in the TRANSFER view (two taps, logged): a person has looked, no cleaning liquid inside. Done: clean with a time stamp, expired after 24 h or used by
the next batch.

## Recipes, procedure, report

`recipes.json`: per recipe `id`, `name`, `version`, `size` (nominal kg), `size_min`, `size_max`, `steps`; a step is
`{"phase": DOSE_A|DOSE_B|DOSE_C|AGITATE|TEMP|TRANSFER, "wait": true|false, "par": {name: [value, min, max]}}` with
DOSE `target` (kg at nominal size), `tol` (0 = the material's rule); AGITATE `speed` (0 = stop), `time` min; TEMP `sp`,
`rate` K/min, `soak` min; TRANSFER `dest` 1 / 2. `wait: false` lets a phase run on (AGITATE) until a later step
changes or stops it. `make_rcp.py` checks ranges, scaled doses at both size limits, sum = nominal size, at most 6
recipes of 12 steps, the last step a TRANSFER, >= 152 kg at the first agitation, agitation >= 20 % before a TEMP.

- **Master and control recipe**: the operator picks a master and a size and loads it; the control recipe (this batch's
  copy) has masses scaled linearly, temperatures, rates and times not. Edits within min / max, else refused and
  logged; none while a batch runs. A master edit (`OpEdMaster`) needs `UserLevel` >= 2 and raises the version.
- **Start checks**: recipe valid; stock A, B, C >= need + 5 %; vessel < 5 kg and clean; outlet closed; destination
  with room, route free; no CIP or phase active; no fault or trip; all devices in auto. Batch id `B<yyyymmdd>-<nnn>`.
- **Procedure** (GRAPH `Seq_Proc`): per step load parameters, START the phase, wait for COMPLETE (or Done of a running
  AGITATE / TEMP), write the step record; before a TRANSFER it stops AGITATE and TEMP. HOLD / RESTART / STOP / ABORT
  go to every active phase; a phase holding itself holds the procedure (cause 6).
- **Batch report** (`"Rep"`, retained): the open record and the last ten; id, recipe and version, size, start / end,
  operator, result with cause and reason; per step target, actual, deviation (kg and %, K for TEMP), duration, holds,
  alarms, operator actions; consumption of A, B, C and totals since a reset. Tests dump `results/report-<test>.txt`.

## What the values kept three times cost

What is set once at a start and used until the end is kept three times (L6 below). Measured on the simulated CPU, the sources just before and just after that change, three runs of 600 ticks each: one tick takes 0.88 ms before and 0.96 ms after on average, 9 % more. Take the ratio, not the milliseconds: the simulated CPU runs on a PC.
Retained memory, by the declarations: 504 bytes more. What it buys: a dose that stops at a wrong weight, or a transfer into the wrong tank, needs two wrong writes instead of one.

Apart from that, every block works on a copy of its data, checked at the start of the call and written back at the end. **A write from outside that lands while the block runs is lost** when the block writes its copy back. The buttons are safe (L3b, offline); a program that writes into the data blocks should read back.

## Offline tests

`python3 faults.py all` (Python 3 and a C compiler, no TIA) runs the sources of `src/` with the skill's
`scripts/sclsim.py`. It is a first look, not a CPU. 85 tests, a few minutes on eight cores.

L1..L4 write into the program in the middle of a cycle, as an HMI or OPC UA client can: numbers that are none and +-1E11 into
every Real of phases, sequence and interlocks, whole numbers into everything an index is made of, and the buttons. On the
sources before, a write into one of eleven indices could stop the program, and a wrong tick or clock stood still for good. The blocks now work
with checked copies. L5: the question about
the tolerance was asked only when its step started, and a route number of nobody blocked the transfer; both come right again now. L6: what is
set once at a start and used until the end (dose target, tolerance and tare, route ownership, product tank of a transfer, acid step
and work step of a CIP, set values of the heating, the running copy of the recipe, the weights of a hold) is kept three times, and one written from outside is overruled by the two that agree; of a real number, copies that are no number or out of range have no vote (L7); (L6b: also when the write lands while they are compared). On the
sources before, 150 written into the target of a 300 kg dose ended it at 150 kg as COMPLETE, and a 2 written into the
destination of a running transfer opened the valve to the other product tank. The program's own step pointers
and state numbers are not protected that way.
L3b presses HOLD, ACK and ACCEPT before every statement of the cycle: before, all commands were cleared after they were read, so one
that landed in between was lost (HOLD: at 14 of 22448 places). Times stay in Real: the plant runs on a tick of 0.1 s, where a time of 3600 s is about 0.1 % wrong at most.

## How to add a material

`materials.json` drives the three dosing slots (phase indices 1..3). To change a material (tank, valves or pump,
rates, pre-act, heel, tolerance, in-flight start and limits): edit its entry, `python3 make_src.py` (checks devices,
types, `"G"` members), `tia.sh sources <folder>`, `tia.sh load sw` with no batch running. The changed instance DB is
re-initialized: the learned in-flight starts again from the json.

A fourth material is not one entry here: it needs a phase index (`"G".Ph` 1..8 are all used), the index check in
`make_src.py`, the other-dose loops in `41_FB_Dose.scl` and `38_FB_Ilk.scl`, `"G"` command members, devices, its flow
in the model, the phase name in `make_rcp.py`, needs / stocks / consumption in `FB_Recipes`, `FB_Proc`, `FB_Report`,
and the page.

## How to add a recipe

1. Append an entry to `recipes.json` with a new `id` (at most 6 recipes, 12 steps each).
2. `python3 make_rcp.py` (checks it; writes `src/55_db_rcp.scl` and `rcp_names.json`).
3. `tia.sh sources <folder>`, `tia.sh load sw` with no batch running: `"Rcp"` is re-initialized, so master edits made
   in the CPU go back to the json.
4. The recipe page has three master buttons: a fourth recipe needs room in `make_hmi.py`'s recipe card, then
   `python3 make_hmi.py` and `hmi_tags*`, `hmi_recipe` again. Copy `rcp_names.json` to the tests.

## Operator pages

**Looked at on 2026-12-31 with the present program and the page as it was before the last repair of 2027-01-01 below (built new in TIA Portal, 0 errors, opened in the panel runtime; simulated CPU at real time):** one whole batch of LIGHT-BLEND, 800 kg, loaded, started, held for 93 s in the dose of A and restarted from the pages: A 720.4 kg of 720, B 76.5 of 76, C 3.96 of 4, transfer to P2, and its report. Further every tab but the trend
in the windows of a valve, a pump, TT01, WT01 and TIC01, and the window of DOSE_A with the valve stuck open and its ACK button. Record: `results/page-repair-2026-12-31.txt`. Earlier the same day, with the same program and the page before this repair: the alarm page with "DOSE_A: valve or pump NOT closed" and "Product tank P1 full", and the window of TRANSFER, held with "product tank full". Not opened that day: the trend and CIP page, a cleaning, a recipe with heating, the Edit buttons of the recipe.

**Repaired on 2026-12-31: a weight that is not final now says so.** When a valve stays open and a person's ACK ends the dose, the program shows the last sure weight. The page showed it as plain "actual" (115.6 kg with 420 kg in the vessel) and a "left" beside it that did not belong to it (-70.4 kg for a target of 300).
Now the window of the dose says "actual 116.0 kg NOT FINAL (last sure weight), left unknown", the Sequence page the same; while the end weight is still awaited both say "not final yet". After RESET the dose is IDLE and "actual" is the scale's live weight again, without a mark.

**Repaired on 2027-01-01: the step table and "left" of a dose that has ended.** Until then the step table of the Sequence page showed a weight that is not final without the mark, and after RESET of the procedure a step at which the batch was stopped or aborted stood there green as "done", with a deviation. "left" and "Remaining" of a dose in COMPLETE, STOPPED or ABORTED went on with the live scale while "actual" was fixed.
Now such a step says "aborted" or "stopped" in red and is not green; a weight that is not final has "NOT FINAL" (or "not final yet") in place of a deviation; and an ended dose shows no "left". Looked at on the panel runtime in three batches (`results/page-repair-2027-01-01.txt`): aborted with the valve stuck open "116.1 kg, NOT FINAL, aborted"; stopped "112.0 kg, -608.05 kg (-84.5 %), stopped"; and in a batch that ran on, the window of DOSE_A while B was dosed: "Target 720.0 kg, actual 720.7 kg" (the program's own `Remain` was -74.2 kg then).
A batch that ended between two steps leaves the step before it as "done": checked with the page's script against a mock only.
**Known fault of the page: STOP or ABORT between two steps.** Until RESET of the procedure the next step, which never started, is shown as the active one: its row is yellow and says "IDLE" with the weight of the moment, and the card "Active step" shows "Remaining" from the last target of that phase. Nothing runs (mock only, not looked at on the panel). `Remain` in `"G".Ph[1..3]` is still the target less the live weight in every state: read it only while the dose runs.

**Repaired on 2026-12-31: buttons that did nothing are gone.** Seven kinds of buttons ("Simulation on / off", "Suppress on / off", the -/+ of `FbTime`, `FbLoss`, `TravTime`, `DevTime`, `DevLim`) wrote into inputs that the program assigns in every call ("Every input of a library block ..." above), and so did Man, Auto, Cas, the set value and the manual output in the window of TIC01.
The value was back in the next cycle and the page did not say so; the page had this since it was published (2026-12-11). Now the value stands as text with "set by the program". The -/+ of the simulated value went with them: nothing uses it while simulation cannot be switched on. To change one of these values, change it in the source.
`make_hmi.py` now reads the sources and refuses a page with a button for an input that the program writes in one of three forms: as an argument in the call of a device (`"TT01"(Sim := ...)`), by name (`"TIC01".OpMode := ...`), or by a wire in `devices.json`. **It does not see** a write through an in-out parameter, from inside another block (`#fb.Member`), in a function or by a pointer, nor a value that is kept and never used.
A write that happens only on a condition is excepted by hand, by source file and member (`OWN_WRITES`; here `OpMode` in `39_own.scl`), and the exception then counts for every device in that file. With the present sources this makes no difference: every write to an input of a device has one of the three forms.
**So the temperature cannot be run by hand from this page.** TEMP sets the mode of TIC01 in every call: Cas while it controls, Man with output 0 otherwise. Set the temperature with the parameters of TEMP (its window, or the recipe) and stop heating with STOP or ABORT of TEMP; HOLD does not stop it, it holds the temperature. The tuning in the window of TIC01 (`Kp`, `Ti`, `Td`) is taken over, and so are limits, hysteresis, alarm delays and the filter time.

- **Process**: tanks with level fill and stock; the vessel with weight, net of the active dose, temperature, set value,
  agitator speed; jacket red heating, blue cooling; pipes highlighted and flow marks only where there is flow; the
  library's valve and pump symbols; P1 / P2 contents, CIP supply, return and skid; a lamp per module. A device opens
  the library's shared view of its type; the phase strip opens the ONE shared phase view (state, owner, cause, step,
  target / actual / remaining, refusals, parameters, commands, ABORT with confirm).
- **Recipe**: master, size, Load; the control recipe with an Edit button per value (the PLC refuses out-of-range
  values); needs of A, B, C; the start check tick list green / red with the reason; START only when all are ticked.
- **Sequence**: the recipe's steps, the active one marked, done ones with actual and deviation; the active step's
  state in words and colour, cause, target / actual / remaining, in-flight used; HOLD / RESTART / STOP / RESET / ACK,
  ABORT with confirm; the operator decision with a reason, ACCEPT or ABORT.
- **Report**: the current batch and the last ten, the chosen record step by step, totals with a confirmed reset.
- **Trend**: weight, temperature and set value (last 60 min); the CIP panel (step, timer, conductivity, return
  temperature, medium, clean and its age, cause, acid choice, commands).
- **Alarms**: the alarm list (device alarms acknowledged with the PLC as in the library, phase causes, over-temperature).

## Pictures

Of the present page, 2026-12-31. The runtime page in the browser, cut to the panel (1280 x 800), from one LIGHT-BLEND batch of 800 kg started,
held and restarted on the page at real-time speed; the last one from the batch before it, with the valve stuck open.

| Picture | File |
|---|---|
| Dosing A: open valves green, the pipe with flow highlighted, net weight | ![dosing](shots/dosing.png) |
| Transfer to P2: outlet, pump and route valve, P2 filling | ![transfer](shots/transfer.png) |
| Recipe page: control recipe, all start checks passed, START BATCH | ![recipe](shots/recipe.png) |
| Sequence view in HELD (HOLD pressed on the page) | ![sequence](shots/sequence_held.png) |
| Batch report of that batch (one hold of 93 s recorded); the two aborted batches in the list were made for the repair above | ![report](shots/report.png) |
| Device view (transfer pump), opened by a tap on the symbol | ![device](shots/device_view.png) |
| Phase view (TRANSFER), opened from the phase strip | ![phase](shots/phase_view.png) |
| DOSE_A ended by a person's ACK with the valve still open: the weight is not final | ![not final](shots/dose_not_final.png) |

**Done on the page (2026-12-11, the page of that day)**: recipe picked and loaded, START BATCH, HOLD, RESTART, RESET (Sequence page); a valve's and a
pump's device view and two phase views opened and closed; Report list and record; every screen looked at for cut or
overlapping items; a second batch (COOKED-MIX, 700 kg, heating and cooling) started on the page and run to its end. Corrected after looking: the set value text sat on the jacket's edge; a tag button showed as a
sliver under the view panel; the trend's legend strip cut the top axis label; a step the procedure does not wait for
(AGITATE "runs on") showed its value at the step's end as a deviation of -29 %: now "runs on", no deviation.

**Not done on the page then**: a trend picture (no logging is configured: the trend control draws only what it saw while
its screen was open), control recipe edits, the operator decision panel (no decision came up), ABORT with
confirm, CIP started from the page, Totals to 0, manual commands in a device view, an alarm in the alarm list (the
list was empty), the phase view's parameter +/-. "Last refused" keeps the last refusal until the next one. The
AGITATE time of a recipe step is counted by the procedure: the Sequence page shows the time, not a countdown.

## Tests

At `sim-speed 20`; durations are measured in the program (`"G".Clock`, stopwatches in the phase blocks), since one
outside read costs about 0.8 s of CPU time. Written by `fill_results.py` from `results/`:

<!-- tests:begin -->
| n | What | Verdict | Checks | Telling numbers (from the result file) | Run |
|---|---|---|---|---|---|
| 1 | Dose 300 kg A: in +-1.5 kg, COMPLETE within 150 s, no alarm | PASS | 5 / 5 | final 300.72 kg within 300 +-1.5 (error 0.72 kg, tolerance 1.5)<br>COMPLETE within 150 s: 106.299 s from START (measured in the program) | 2026-12-30 22:09 |
| 2 | Three doses of 300 kg A from in-flight 0: error falls, learned 0.4..1.0 kg | PASS | 5 / 5 | dose 2: COMPLETE (state 5), final 300.414 kg, error 0.414 kg, in-flight used 0.3 -> learned ...<br>learned in-flight 0.6 kg within 0.4 .. 1.0 (steps of at most 0.3 kg: 0.3 -> 0.507 -> 0.6) | 2026-12-30 22:09 |
| 3 | HOLD in coarse feed, 60 s, RESTART: valves shut, final in tolerance, hold recorded | PASS | 6 / 6 | weight at HOLD 51.756, 3 s later 60.897 (material in flight <= 10 kg: 9.14), 60 s later 63.134 ...<br>hold recorded: Holds 1 (1), HoldSec 65.1 s (60 s HELD + HOLDING + reads: 60 .. 75) | 2026-12-30 22:09 |
| 4 | ABORT in coarse feed: safe within 1 s, START refused until ACK + RESET | PASS | 4 / 4 | ABORTED (8.4 s); outputs off 0.2 s after ABORT (<= 1 s, stopwatch in the program); now: XV_A1 ...<br>START in ABORTED refused: state 9 (9), Refused 101 (101), RefCnt 0 -> 1 | 2026-12-30 22:10 |
| 5 | Coarse valve A stuck closed / partly blocked / stuck at 30 % | PASS | 3 / 3 | b) blocked x 0.3: HELD (220.8 s), cause 1 (1 time-out) after 219.004 s of feed (formula 219 s ...<br>c) stuck at 30 % without limits: hold (0.9 s), cause 4 (4 device fault), XV_A1 Fault True code ... | 2026-12-30 22:10 |
| 6 | Tank A emptied mid-dose; START with too little stock refused | PASS | 2 / 2 | HELD (13.1 s), cause 2 (2 no flow), decision 3 (3) offered, DecisionPh 1 (1)<br>stock 172.625 kg (needs 50 + 315): START refused, state 0 (0), Refused 102 (102 = START, stock ... | 2026-12-30 22:10 |
| 7 | Load-cell jump +50 kg in fine feed: weighing fault, never COMPLETE | PASS | 1 / 1 | fine feed reached (88 s); jump: hold (1.1 s), cause 3 (3 weighing fault), 20 s later state 3 ... | 2026-12-30 22:10 |
| 8 | DOSE_B 250 kg within 180 s, DOSE_C 5 kg within 60 s | PASS | 2 / 2 | B: COMPLETE (state 5) in 129.299 s (<= 180), final 250.622 kg, error 0.622 within +-1.25 ...<br>C: COMPLETE (state 5) in 45.2 s (<= 60), final 4.989 kg, error -0.011 within +-0.1, pulses 0 ... | 2026-12-30 22:10 |
| 9 | TEMP 25 -> 75 degC at 1 K/min, soak 10 min, disturbance pauses the soak | PASS | 11 / 11 | disturbance 150 kW: out of the +-1 K band after 43.1 s; soak timer 164.801 -> 164.801 s over ...<br>disturbance off: back in the band after 222.6 s; soak timer 170.501 -> 201.203 s over 30.7 s ... | 2026-12-30 22:17 |
| 10 | HOLD in the soak at minute 4, 2 min, RESTART: soak ends 6 min later | PASS | 7 / 7 | 2 min HELD: soak timer frozen 240.705 -> 240.705 s, actual 74.804 (controller keeps 75)<br>soak ended 359.2 s after RESTART (360 s +-10 s, poll grain about 1 s); remaining at RESTART ... | 2026-12-30 22:21 |
| 11 | AGITATE limits 150 / 130 kg; agitator trip during TEMP | PASS | 9 / 9 | START at 100 kg refused: state 0, Refused 105 (105 = START, below 150 kg), RefCnt 0 -> 1<br>START at 200 kg: state 1, speed 58.471, Done True | 2026-12-30 22:21 |
| 12 | Heating stuck open: alarm SP + 5 K, trip 95 degC, cooling after | PASS | 10 / 10 | over-temperature alarm after 283.4 s at 75.287 degC, set value in use 70.269 degC (frozen by ...<br>trip after 976.3 s more at 95.001 degC (95 degC, 94.5..96.5) | 2026-12-30 22:22 |
| 13 | Full batch BASE-SYRUP 800 kg | PASS | 10 / 10 | step 1 DOSE_A: 520.126 kg for 520 kg, deviation 0.126 kg within +-2.6 kg<br>step 3 DOSE_B: 260.296 kg for 260 kg, deviation 0.296 kg within +-1.3 kg | 2026-12-30 22:23 |
| 14 | Full batch LIGHT-BLEND 600 kg | PASS | 8 / 8 | step 1 DOSE_A: 540.034 kg for 540 kg, deviation 0.034 kg within +-2.7 kg<br>duration 792 s <= 1.3 x sum of step times 836 s = 1087 s (rough rates, a loose bound) | 2026-12-30 22:31 |
| 15 | Full batch COOKED-MIX 700 kg | PASS | 10 / 10 | step 1 DOSE_B: 350.045 kg for 350 kg, deviation 0.045 kg within +-1.75 kg<br>step 3 TEMP: 84.982 degC at the end for 85 degC (within 2 K), step 5103.328 s >= soak 1200 s | 2026-12-30 22:31 |
| 16 | BASE-SYRUP at 500 kg: scaled targets, in tolerance | PASS | 8 / 8 | control recipe (taken: recipe 1 size 500 kg, CrOk True): A 325 (325), B 162.5 (162.5), C 12.5 ...<br>dosing steps done (proc RUNNING, step 5/8 AGITATE stage 0 (phase RUNNING, target 80, actual ... | 2026-12-30 22:38 |
| 17 | Power loss mid-dose and mid-soak: HELD, data kept, RESTART completes | PASS | 17 / 17 | tare kept 0.032 (0.032), dosed mass kept 165.11 kg (153.254 kg, + what flowed until the stop ...<br>soak timer kept: 144 s (144 s before), remaining shown 456 s (456.1 before; both within 15 s) | 2026-12-30 22:38 |
| 18 | Report sums: doses = totals = raw tank drop; vessel = sum of doses | PASS | 6 / 6 | A: step doses 360.07 = consumption 360.066 = totals added 360.07 = raw tank drop 360.11 kg (1 ...<br>B: step doses 38.11 = consumption 38.106 = totals added 38.11 = raw tank drop 38.12 kg (1 % ... | 2026-12-30 22:46 |
| 19 | Outlet open (auto and manual) during dosing refused and logged | PASS | 6 / 6 | DOSE_A running in coarse feed (net 21.821 kg after 12.8 s)<br>auto: TRANSFER START refused (state IDLE, refused 104, count 1 -> 2), outlet still closed (Out ... | 2026-12-30 22:47 |
| 20 | Heating and cooling never together (tests 9..15 and a manual try) | PASS | 5 / 5 | heating open by hand (3.4 s, TCV_H 49.96 %), cooling commanded 50 %: TCV_C stays closed (0 % ...<br>cooling open by hand (4 s, TCV_C 49.973 %), heating commanded: TCV_H stays closed (0 %) or the ... | 2026-12-30 22:47 |
| 21 | CIP sets clean; START refused when not clean and after expiry | PASS | 10 / 10 | pre-rinse and caustic done after 27.4 min (5 + 15 min + heating of the return: 20..35 min) ...<br>clean set: Clean True, CleanAt 48831.5 s at clock 48832.5 s (within 5 s), logged 14: 1 | 2026-12-30 22:47 |
| 22 | CIP refused with 20 kg; TRANSFER refused during and after a broken off CIP | PASS | 4 / 4 | CIP START at 20 kg refused: state 0, Refused 107 (107 = START, vessel not empty)<br>CIP aborted, route free after 1.2 s: TRANSFER still refused, state 0 (0), Refused 115 (115) ... | 2026-12-30 22:49 |
| 23 | ABORT mid-batch: safe, record closed "aborted" with the reason | PASS | 7 / 7 | DOSE_B running in coarse feed after 184.8 s (proc RUNNING, step 3/8 DOSE_B stage 2 (phase ...<br>all outputs safe 0.7 s of plant time after the ABORT command (within about 1 s; an outside ... | 2026-12-30 22:49 |
<!-- tests:end -->

What the tests of the first version found in the program, all repaired before the run above:

- TEMP: the integral part carried the ramp's load into the soak (2.5 K overshoot, the soak timer waited six
  minutes); a jacket valve fault did not hold the phase; the remaining soak time showed 0 while held.
- Procedure: a counter of 100 ms ticks in an `Int` wrapped after 3276 s, so a step longer than that ended only
  after 6553 s (both TEMP steps of BASE-SYRUP: batch 13833 s instead of 9404 s); on the tick of START the step
  pointer of the batch before was still in use, so after a stopped batch the first step's parameters went to the
  wrong phase and the first START was refused.
- Model: a shut-off valve still passed its last 5 % of travel while its closed switch was made (7 ticks of heating
  and cooling together counted in test 12).
- Tests themselves: test 12's first set-up (plug passing with the switch saying closed) cannot be detected by any
  program and was changed to stems stuck open; the home state now empties the product tanks (the fourth batch to P1
  was rightly refused for room); the 1 % of test 18 has a floor of 0.2 kg (scale noise on a 2 kg dose).

## Deviations and choices

- No x1 / x10 / x50 input of its own: the speed-up is the simulator's time scale, which every timer follows.
- Pre-act A 12, B 9, C 1 kg. With 12 kg the time-out of test 5b is 219 s by the formula (a hand estimate of 205 s came
  from 8 kg); the test allows +-5 s.
- Test 5b uses a partly blocked valve (open limit made, flow x 0.3): a valve stuck at 30 % trips the library valve's
  travel fault first (run as 5c: device fault).
- Test 12 sticks both TCV_H and XV_ST open: the shut-off alone closes on the controller's demand, so one stuck
  control valve cannot overheat the vessel. TEMP then holds with cause 4 (valve fault), and the alarm limit follows the
  set value frozen by the hold.
- TIC01 Kp 30 (= 20 %/K), Ti 400 s instead of the start values 8 %/K, 300 s (they lagged the 1 K/min ramp by 3 K).
- After 10 s in the soak band the ramp's load leaves the integral part by one tick of tracking (else 2.5 K
  overshoot and minutes of waiting).
- The model's shut-off valves pass nothing once the closed limit switch is made.
- P_C (VSD motor) has the dosing interlocks on `PrcIlk1..3`, not on the latching safety interlocks.
- COOKED-MIX smallest size 310 kg (its first dose is half the batch: at 300 kg the agitator starts on its edge).
- The procedure stops AGITATE and TEMP before TRANSFER. CIP step maximum times hold CIP with cause 1.
- Master edits exist in the CPU with a user level, but no user management, and the page edits the control recipe only.
- The trend is a fixed 60 min window, not "since batch start". Product tank contents come from the model.
- A new material is one entry only within the three slots; the recipe page shows three masters.
- Power loss (test 17, and one leg of test 38) is a CPU STOP -> RUN, not a power-off. In test 17 batch and phase come back HELD with the outputs off, without a HOLD from the test. Both tests ran again on 2027-01-01 with the proof of each restart in the log (`results/2027-01-01-restart.log`): the counter of calls, which is not retained, stood at 1625 / 38308 / 63099 before and at 14 / 10 / 14 after. In the logs before that the restart of test 38 is not shown; the script had checked the same counter without printing it. The report lives in the CPU, no file or database.
- Stretch goals (two vessels, electronic signature, lot numbers) not built.

## Not tested

Fine pulses and the over / under decision on a live dose; control recipe edits and master edits; TRANSFER dry run;
CIP acid step, return blocked, the 10 min hold repeat; the 10 s "-ing" limit; manual use of an owned device in HELD;
a real power-off; the 24 h clean expiry (shortened in test 21); on the page what "Not done on the page" lists above.
