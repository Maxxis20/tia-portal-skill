# Batch mixer with cleaning in place on TIA Portal

A recipe-driven batch mixing skid in the ISA-88 spirit (ANSI/ISA-88.01, IEC 61512-1), kept simple: phases with ONE
shared state model, a recipe procedure that runs them with parameters, cleaning in place (CIP), a batch report. SCL
and GRAPH for an S7-1500 (CPU 1511-1 PN) simulated by PLCSIM Advanced, the plant model on the same CPU, a WinCC
Unified page (MTP1000, 1280 x 800). Everything runs on a simulated CPU: no real I/O, no real panel.

The plant: a 1000 l vessel on load cells; liquids A and B (coarse + fine dosing valve each, pumped ring main), a minor
ingredient C (dosing pump at 100 / 20 %); an agitator; a jacket with steam shut-off, heating control valve and cooling
water valve; bottom outlet, transfer pump, routes to product tanks P1 / P2; CIP supply and return with conductivity
and temperature. The devices are the library of `../devlib` (copied unchanged into `src/10..19`).

**Known fault in this version:** this example has GRAPH charts; one write into their data from outside can keep a sequence from stopping (not measured here): `reference/findings.md` of the skill, section "STL, GRAPH, CEM", and the edit that closes it.

**Known fault in this version: one wrong temperature sample can cost the controller its integral part.** When the soak begins,
`FB_Temp` drops the integral that the ramp has built up, once, as soon as the vessel temperature is within 1 K of the set value. One single
sample is enough. When the vessel still lags the ramp (up to 3 K, with a large batch or a fast ramp) and one sample of 0.1 s reads
within that band by mistake, the integral goes too early. Measured offline beside a twin without the wrong sample, 600 and 1000 kg, 60 and
75 degC, 1 to 3 K/min: in the 9 of 12 cases in which the vessel still lagged by more than 1 K the controller output was 40 to 75 % off and stayed more than 1 % off for 27 to 29
minutes; the vessel was at most 0.7 K off. The over-temperature trip is not affected. A repair (the temperature must stay in the band for
10 s) is made and tested offline; it comes with the next version.

**Known fault in this version: one wrong temperature sample when TEMP starts a ramp moves the whole ramp.** At START, at a new set value while the
phase runs, and at RESTART after a hold the ramp starts from the actual temperature, taken from one single sample. A sample inside the sensor range is not
seen as a fault. Measured offline beside a twin without the wrong sample, one sample of 0.1 s:

- cooling step from 75 to 35 degC, sample 10 K too high: **the jacket heats first**, the vessel reaches 81.4 degC with 800 kg and 83.8 degC with
  300 kg, up to 12 K off the twin; 3 K too high: 76.5 degC;
- RESTART in a ramp to 75 degC, sample reads 75: **the ramp is skipped**, the vessel is up to 26 K ahead of the twin (300 kg);
- START of a ramp from 20 to 60 degC, sample 10 K too low: up to 13.8 K behind; 10 K too high: up to 4.8 K ahead.

2 s and 10 s of the wrong value do the same. The over-temperature trip at 95 degC is not affected. A repair (the ramp starts from a value that follows the
sensor slowly) is made and tested offline; it comes with the next version.

**Known fault in this version: the running feedback of the agitator missing for ONE call costs the temperature controller its integral part.**
Heating needs the agitator at 20 % or more. One call (0.1 s) without its running and speed feedback makes that condition false, the controller
tracks 0 for this call and the interlock takes the steam valves out for it. Measured offline beside a twin without the gap, 1000 kg, end of a
ramp of 2 K/min to 60 degC: the integral went from 40 to -60 %, the controller output was up to 100 % off and the vessel up to 1.9 K colder in the next
15 minutes. A gap of 0.5 s does the same. The phase is not held. A repair (the condition falls after 1.5 s, and at once
when the drive is off or in fault) is made and tested offline; it comes with the next version.

**The bumpless start of the controller rests on one sample of the measured value:** wrong in exactly that call, the output is wrong for many minutes. Size and
conditions: the README of `examples/devlib`, "The bumpless start of `LibPid`".

**Known fault in this version: inputs of the library blocks that this example does not use are not assigned in the call.** Such an
input keeps whatever a client writes into it, for good. Each BOOL input of that kind was written once, while its device was at
work in a batch, a cleaning or a transfer: 150 of 151 writes stayed (the program sets `TrkOn` of `TIC01`).
(Corrected 2026-12-27: the first version of this note left out `CT01` and five interlocks of `XV_CS`, `XV_P1` and `XV_P2`, and had written `TT02`
outside the cleaning.)

- `TT01.Sim` = TRUE while heating: the controller sees 0 degC for good and **the steam stays open**. The vessel passed 100 degC after 58
  minutes and was at 135.6 degC after 200 (75.7 degC at most without the write; the model does not boil). The over-temperature trip at
  95 degC reads the same transmitter and did not act. ABORT shuts the steam.
- `CT01.Sim` = TRUE in a cleaning: the conductivity reads 0 for good, the rinses end after their minimum time and **the vessel is
  released as clean without the conductivity check**. After the acid clean the return water stood at 1.5 mS/cm, after the caustic clean at
  0.65; the limit is 0.2. `TT02.Sim` = TRUE in a cleaning: the return reads 0 degC, no contact time is counted, and the
  cleaning is held after an hour.
- `LocRem` = FALSE on a running motor puts it in Local, where it ignores the sequence and its process interlocks. `P_C` **fed 145 kg of C
  instead of 20**, until its tank was at 5 kg; HOLD and ABORT did not stop it. `P_TR` ran on with the vessel empty, `AG01`, `P_CR` and
  `P_CS` ran on after the end of the batch or the cleaning.
- An unused interlock = FALSE (`Ilk`, `PrcIlk`) or `Sim` = TRUE stops the device. Mostly the phase is then held with a cause, but at `XV_ST`,
  `TCV_H` and `TCV_C`, and with the interlocks of `AG01`, the batch stood in RUN without a hold or a device fault for the 200 minutes
  looked at. The transfer waited the same way with the interlocks of `P_TR`, `XV_OUT`, `XV_P1`, `XV_P2`.
- `SafIlk1..4` = FALSE and `FailPos` = TRUE: device out, phase held; with `FailPos` of `XV_P1` and `XV_P2` the transfer waited without a hold.
- `AG01.Sim` = TRUE: the batch is heated and ends as complete **with the agitator standing**; the interlocks "agitator below 20 %" see the
  simulated speed. `TIC01.Dir` = FALSE: no heating, the batch stood in RUN. `WT01.Sim` = TRUE: the dose is held.
- No effect in these runs: `LocStart`, `LocStop`, `ResetIn`, `Supp`, the permissives of a motor that already runs, `Sim` of `LT_A` to `LT_C`. The
  inputs of `FQ_CS` stop its total, the cleaning goes on.

It takes a client with write access to the instance data blocks: let no client write there except through the page. The pages have
buttons that write into these data blocks (mode, start, stop); whether an OPC UA client may write there by default was not
measured. Measured offline with the plant model, not on a CPU. The repair follows.

**Known fault in this version: a product tank can be overfilled. A full tank stops nothing.** The room in tank P1 or P2 (3000 kg) is looked at only while TRANSFER waits for its route; after that nothing looks at it, and by hand nothing does at all. Offline only, on these sources: by hand (route valve open, transfer pump started) 600 kg
into a tank at 2800 kg end at 3398 kg, and the pump runs on with the vessel empty; a running TRANSFER of 600 kg into a tank at 2300 kg, while 400 kg come from elsewhere, ends COMPLETE at 3298 kg. No alarm in either case: the picture shows the kg of the tank, and that is all there is to see.
What stops it is the operator, not the program: HOLD, STOP or ABORT of TRANSFER, or by hand the pump's stop or closing the route or outlet valve; each stopped the flow within 0.6 kg. The tank content is a number of the plant model here, not a measurement. A real tank needs an overfill switch that is wired to the pump, not through this
program. The repair (a full tank shuts its route valve and stops the pump, by hand too, and holds a running TRANSFER) comes with the next version.

**Known weak point: this program cannot stop the feed when a dosing valve is stuck open.** In the plant as described nothing stands behind the dosing valves: the coarse and the fine valve of a liquid are side by side, there is no shut-off valve, and the program has no hand on the ring main pump. All it can do is
take the command away from a valve that does not follow. Measured offline, not on the CPU: the coarse valve of A stuck open at about 190 kg in a dose, then ABORT or STOP, or no command at all (the program then holds the dose):

| Valve stuck | 1000 kg in the vessel (it holds 1000 l) | first weight alarm, 1300 kg | second, 1450 kg | scale at the end of its range, "measurement bad" |
|---|---|---|---|---|
| fully open | after 269 s | 375 s | 422 s | 468 s |
| 30 % open | after 898 s | 1237 s | 1401 s | 1558 s |

- **The vessel is over full BEFORE the first weight alarm.** Both limits are settings of this program (`LimH` and `LimHH` of `WT01` in `devices.json`), not limits of the scale, which reads to 1500 kg and a little above.
- **After 10 s the phase says ABORTED or STOPPED (HELD without a command) although the liquid still flows.** What the operator gets by then are two messages, the fault of the valve and "a holding / stopping / aborting state ran past 10 s". Neither they nor the weight alarms stop anything.
- What a real plant needs: a shut-off valve in series, or the contactor of the ring main pump, driven by a high level switch, WIRED and not through this program. A weight alarm just above the weight that the batch may reach would tell earlier; it stops nothing either.

## Files

| File | What |
|---|---|
| `src/10..19_Lib*.scl` | the device library (copy, never changed here) |
| `src/30_g.scl`, `src/32_FB_PhaseState.scl` | types, the global block `"G"`, the event log (ring of 200); the ONE state model |
| `src/36_FB_Plant.scl`, `src/38_FB_Ilk.scl` | plant model with fault inputs; shared interlocks, over-temperature trip, clean expiry |
| `src/40_Seq_Dose.graph`, `src/41_FB_Dose.scl` | the ONE dosing type |
| `src/44..50_*` | AGITATE; TEMP, TRANSFER, CIP (each a GRAPH sequence + an SCL block) |
| `src/54..58_*` | recipes (master, control recipe), batch report, procedure (GRAPH + SCL) |
| `src/34`, `39`, `80_*.scl`; `src/51`, `55_*.scl` | GENERATED by `make_src.py`; by `make_cip.py`, `make_rcp.py` |
| `devices.json`, `materials.json`, `recipes.json`, `cip.json` | the plant as data |
| `make_hmi.py`, `hmi/*.ps1` | the page, generated and checked (texts fit, no overlap, scripts run against a mock) |
| `test.ps1`, `test2.ps1`, `test3.ps1`, `results/` | tests 1..8; 9..12, 21, 22; 13..20, 23; their result files |
| `fill_results.py`, `PROMPT.md`, `SKILL_NOTES.md`, `shots/` | test table writer; the task as a prompt; skill notes; pictures |

One 100 ms tick (`FB_Unit`, a `RUNTIME` gate) drives everything; phase timers count ticks of the CPU clock.
Cross-block data goes only through `"G"`. A GRAPH sequence only keeps the step: every transition is a Bool computed
in SCL, and devices are driven by SCL outputs gated by the phase state. What survives a power loss is `VAR RETAIN`.

## Build and run

```
python3 make_src.py; python3 make_rcp.py; python3 make_cip.py; python3 make_hmi.py   # generate + check
tia.sh start; tia.sh sim-start; tia.sh build <folder> batchmixer
tia.sh sim-on batchmixer <address>; tia.sh load; tia.sh sim-speed 20
```

Tests: copy `test*.ps1` and `rcp_names.json` to one folder on the Windows machine with TIA Portal, define the
functions once (`tia.sh sim ". '<dir>\test.ps1'; . '<dir>\test2.ps1'; . '<dir>\test3.ps1'"`), then one call each:
`BmT1` .. `BmT8`, `BmT9a` .. `BmT9d`, `BmT10` .. `BmT12`, `BmT16`, `BmT19`, `BmT20`, `BmT21a`, `BmT21b`, `BmT22`,
`BmT23`. A full batch is up to 2.5 h of plant time, so 13, 14, 15, 17, 18 are `BmT<n>Start`, `BmT<n>Poll` until it
says `done`, `BmT<n>Check`. Each test starts from `BmHome`. Fetch `results/`, run `python3 fill_results.py`.

The page: `tia.sh hmi`, then `tia.sh run - 900 < hmi/<file>` in this order: `hmi_tags1` .. `hmi_tags6`, `hmi_alarms`,
`hmi_process`, `hmi_process_2` .. `_4`, `hmi_recipe`, `hmi_sequence`, `hmi_report`, `hmi_trend`; then
`tia.sh hmi-start` (the skill's hand step for encrypted transfer). Each file rebuilds its screen. Pictures at
`sim-speed 1`.

## Phases and the state model

Index: 1 DOSE_A, 2 DOSE_B, 3 DOSE_C, 4 AGITATE, 5 TEMP, 6 TRANSFER, 7 CIP, 8 PROCEDURE. Each phase holds one
`FB_PhaseState` working on `"G".Ph[idx]` and adds only its acting logic.

- **States**: 0 IDLE, 1 RUNNING, 2 HOLDING, 3 HELD, 4 RESTARTING, 5 COMPLETE, 6 STOPPING, 7 STOPPED, 8 ABORTING,
  9 ABORTED. An "-ing" state ends when its action is done, or after 10 s with an alarm.
- **Commands** (pulses): START (IDLE, with the phase's start checks), HOLD (RUNNING, RESTARTING), RESTART (HELD), STOP
  (RUNNING, HOLDING, HELD, RESTARTING), ABORT (any active), RESET (COMPLETE, STOPPED, ABORTED, once the cause is
  acknowledged with ACK). Priority ABORT > STOP > HOLD.
- **Hold causes**: 1 time-out, 2 no flow, 3 weighing fault, 4 device fault, 5 operator, 6 procedure, 7 power loss,
  8 interlock / condition lost, 9 dry run, 10 over-temperature trip, 11 return blocked. A fault holds, never completes.
- **Refused** = command x 100 + why (1 START .. 6 RESET; why: 1 wrong state, 2 stock too low, 3 outlet not closed,
  4 another dose, 5 weight below 150 kg, 6 route busy / no room, 7 vessel not empty, 8 CIP active, 9 not clean, 10 batch
  active, 11 cause not acknowledged, 12 device fault or not in auto, 13 parameter out of range, 14 start checks).
  Refusals, state changes, causes and decisions go to the event log.
- **Power back**: RUNNING / HOLDING / RESTARTING come back HELD (cause 7), outputs off; RESTART goes on.
- **Ownership**: a phase owns its devices while not IDLE; the generated `FB_Own` puts an owned device back to auto
  unless its owner is HELD (manual use then logged and counted). Interlocks sit in the device blocks, in every mode.

## Dosing (one type for A, B, C)

Check (devices proven closed, outlet closed) -> Tare (stable within 0.5 kg for 3 s) -> Coarse (coarse + fine; pump
100 %) -> Fine (fine; pump 20 %) -> Settle 3 s -> Verify -> Done. Under tolerance: up to 3 fine pulses of 1 s, then an
operator decision; over: decision (accept with a reason, or abort). START needs: no CIP, no other dose (one scale),
outlet closed, stock above heel >= target + 5 %, devices healthy and in auto.

- Coarse closes at net >= target - pre-act (A 12, B 9, C 1 kg), fine at net >= target - in-flight; both on the
  filtered weight plus the filter's lag (1 s x nominal rate); the learned in-flight covers pipe and closing time.
- **In-flight learning** after a good dose (no hold, pulse or decision, |error| < 3 x tolerance): `inflight += 0.5 x
  error`, at most 0.3 kg per dose, limits A / B 0..3 kg, C 0..0.3 kg; start 0; retained.
- Time-out = 1.5 x ((target - pre-act) / coarse rate + pre-act / fine rate) + 30 s of feed; no flow = open by feedback
  but < 20 % of the expected gain in 5 s; weighing fault = a step > 10 kg in 0.5 s that the flow does not explain.
  Each holds the phase and offers "accept as is" or abort.
- Hold: outputs off at once, target, tare, dosed mass frozen. Restart: settle 3 s, then fine if the remainder is below
  the pre-act, else coarse; never a new tare.

## AGITATE, TEMP, TRANSFER, CIP

**AGITATE**: 10..100 %, drive ramp 20 %/s, new set values while running; START at >= 150 kg, orderly STOP below
130 kg. Hold keeps the speed unless the agitator caused it; power loss and abort stop it.

**TEMP**: the set value ramps from the actual value with holdback (waits while the actual lags > 3 K); the soak timer
counts only within +-1 K. One PI (library TIC01 in cascade), output -100..+100 % split range: +5..+100 heating, -5..-100
cooling, dead band both closed. Change-over: the open side closes, the other opens only once that is proven closed
and after 5 s; "heating open" = shut-off AND control valve; each side is interlocked on the other. Heating needs the
agitator >= 20 % (interlock; the PI tracks 0 meanwhile). At the first entry into the soak band one tick of tracking
takes the ramp's load out of the integral part. Over-temperature: alarm at the set value in use + 5 K; trip latched at
95 degC, independent of the controller: heating off, cooling 100 % once heating is proven closed, TEMP holds (cause
10). A jacket valve fault holds TEMP (cause 4). Hold: ramp and soak frozen, the controller keeps the frozen set value.
Restart: back to the soak with the kept timer when in the band, else a new ramp from the actual value.

**TRANSFER**: waits for the route (free, product tank with room for the content + 5 %; else "route busy"), opens
route valve and outlet, starts the pump 5 s after both open feedbacks, runs to < 5 kg plus 20 s, closes, frees the
route. Dry run (not falling 15 kg in 15 s): alarm, hold. Hold: pump off, then valves; restart in reverse order.

**CIP** (`cip.json`): pre-rinse water 5 min; caustic 15 min counted with the return >= 72 degC; rinse to < 0.5 mS/cm;
acid 60 degC 10 min if `P[1]` = 1; final rinse to < 0.2 mS/cm, at least 3 min; drain 2 min. START with < 5 kg, no
batch, no dose. Holds on > 50 kg (cause 11) or a step over its maximum time (cause 1). Hold: supply stops, the return
drains, timer frozen; held > 10 min repeats the step. Done: clean with a time stamp, expired after 24 h or used by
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

The runtime page in the browser, cut to the panel (1280 x 800), from one LIGHT-BLEND batch of 800 kg started,
held, restarted and reset on the page at real-time speed.

| Picture | File |
|---|---|
| Dosing A: open valves green, the pipe with flow highlighted, net weight | ![dosing](shots/dosing.png) |
| Transfer to P2: outlet, pump and route valve, P2 filling | ![transfer](shots/transfer.png) |
| Recipe page: control recipe, all start checks passed, START BATCH | ![recipe](shots/recipe.png) |
| Sequence view in HELD (HOLD pressed on the page) | ![sequence](shots/sequence_held.png) |
| Batch report of that batch (one hold of 247 s recorded) | ![report](shots/report.png) |
| Device view (transfer pump), opened by a tap on the symbol | ![device](shots/device_view.png) |
| Phase view (TRANSFER), opened from the phase strip | ![phase](shots/phase_view.png) |

**Done on the page**: recipe picked and loaded, START BATCH, HOLD, RESTART, RESET (Sequence page); a valve's and a
pump's device view and two phase views opened and closed; Report list and record; every screen looked at for cut or
overlapping items; a second batch (COOKED-MIX, 700 kg, heating and cooling) started on the page and run to its end. Corrected after looking: the set value text sat on the jacket's edge; a tag button showed as a
sliver under the view panel; the trend's legend strip cut the top axis label; a step the procedure does not wait for
(AGITATE "runs on") showed its value at the step's end as a deviation of -29 %: now "runs on", no deviation.

**Not done on the page**: a trend picture (no logging is configured: the trend control draws only what it saw while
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
| 1 | Dose 300 kg A: in +-1.5 kg, COMPLETE within 150 s, no alarm | PASS | 5 / 5 | final 300.513 kg within 300 +-1.5 (error 0.513 kg, tolerance 1.5)<br>COMPLETE within 150 s: 105.899 s from START (measured in the program) | 2026-12-11 03:54 |
| 2 | Three doses of 300 kg A from in-flight 0: error falls, learned 0.4..1.0 kg | PASS | 5 / 5 | dose 2: COMPLETE (state 5), final 300.267 kg, error 0.267 kg, in-flight used 0.262 -> learned ...<br>learned in-flight 0.485 kg within 0.4 .. 1.0 (steps of at most 0.3 kg: 0.262 -> 0.396 -> 0.485) | 2026-12-10 23:26 |
| 3 | HOLD in coarse feed, 60 s, RESTART: valves shut, final in tolerance, hold recorded | PASS | 6 / 6 | weight at HOLD 51.159, 3 s later 60.121 (material in flight <= 10 kg: 8.96), 60 s later 62.311 ...<br>hold recorded: Holds 1 (1), HoldSec 65 s (60 s HELD + HOLDING + reads: 60 .. 75) | 2026-12-10 23:27 |
| 4 | ABORT in coarse feed: safe within 1 s, START refused until ACK + RESET | PASS | 4 / 4 | START in ABORTED refused: state 9 (9), Refused 101 (101), RefCnt 0 -> 1<br>RESET before ACK refused: state 9 (9), Refused 611 (611 = RESET, cause not acknowledged) | 2026-12-10 23:19 |
| 5 | Coarse valve A stuck closed / partly blocked / stuck at 30 % | PASS | 3 / 3 | b) blocked x 0.3: HELD (221 s), cause 1 (1 time-out) after 219.004 s of feed (formula 219 s ...<br>c) stuck at 30 % without limits: hold (1.1 s), cause 4 (4 device fault), XV_A1 Fault True code ... | 2026-12-10 23:28 |
| 6 | Tank A emptied mid-dose; START with too little stock refused | PASS | 2 / 2 | HELD (13 s), cause 2 (2 no flow), decision 3 (3) offered, DecisionPh 1 (1)<br>stock 174.177 kg (needs 50 + 315): START refused, state 0 (0), Refused 102 (102 = START, stock ... | 2026-12-10 23:27 |
| 7 | Load-cell jump +50 kg in fine feed: weighing fault, never COMPLETE | PASS | 1 / 1 | fine feed reached (87.5 s); jump: hold (1.1 s), cause 3 (3 weighing fault), 20 s later state 3 ... | 2026-12-10 23:27 |
| 8 | DOSE_B 250 kg within 180 s, DOSE_C 5 kg within 60 s | PASS | 2 / 2 | B: COMPLETE (state 5) in 127.699 s (<= 180), final 250.436 kg, error 0.436 within +-1.25 ...<br>C: COMPLETE (state 5) in 46.5 s (<= 60), final 5.021 kg, error 0.021 within +-0.1, pulses 0 ... | 2026-12-10 23:27 |
| 9 | TEMP 25 -> 75 degC at 1 K/min, soak 10 min, disturbance pauses the soak | PASS | 11 / 11 | disturbance 150 kW: out of the +-1 K band after 41.2 s; soak timer 162.901 -> 162.901 s over ...<br>disturbance off: back in the band after 219.6 s; soak timer 169.301 -> 200.203 s over 31 s ... | 2026-12-11 03:34 |
| 10 | HOLD in the soak at minute 4, 2 min, RESTART: soak ends 6 min later | PASS | 7 / 7 | 2 min HELD: soak timer frozen 240.405 -> 240.405 s, actual 74.804 (controller keeps 75)<br>soak ended 358.6 s after RESTART (360 s +-10 s, poll grain about 1 s); remaining at RESTART ... | 2026-12-11 03:38 |
| 11 | AGITATE limits 150 / 130 kg; agitator trip during TEMP | PASS | 9 / 9 | START at 100 kg refused: state 0, Refused 105 (105 = START, below 150 kg), RefCnt 0 -> 1<br>START at 200 kg: state 1, speed 58.998, Done True | 2026-12-10 23:28 |
| 12 | Heating stuck open: alarm SP + 5 K, trip 95 degC, cooling after | PASS | 10 / 10 | over-temperature alarm after 282.8 s at 75.266 degC, set value in use 70.258 degC (frozen by ...<br>trip after 976.6 s more at 95.012 degC (95 degC, 94.5..96.5) | 2026-12-11 03:54 |
| 13 | Full batch BASE-SYRUP 800 kg | PASS | 10 / 10 | step 1 DOSE_A: 519.988 kg for 520 kg, deviation -0.012 kg within +-2.6 kg<br>step 3 DOSE_B: 259.876 kg for 260 kg, deviation -0.124 kg within +-1.3 kg | 2026-12-11 05:06 |
| 14 | Full batch LIGHT-BLEND 600 kg | PASS | 8 / 8 | step 1 DOSE_A: 540.051 kg for 540 kg, deviation 0.051 kg within +-2.7 kg<br>duration 790 s <= 1.3 x sum of step times 836 s = 1087 s (rough rates, a loose bound) | 2026-12-11 04:31 |
| 15 | Full batch COOKED-MIX 700 kg | PASS | 10 / 10 | step 1 DOSE_B: 350.065 kg for 350 kg, deviation 0.065 kg within +-1.75 kg<br>step 3 TEMP: 84.978 degC at the end for 85 degC (within 2 K), step 5103.328 s >= soak 1200 s | 2026-12-11 04:40 |
| 16 | BASE-SYRUP at 500 kg: scaled targets, in tolerance | PASS | 8 / 8 | control recipe (taken: recipe 1 size 500 kg, CrOk True): A 325 (325), B 162.5 (162.5), C 12.5 ...<br>dosing steps done (proc RUNNING, step 5/8 AGITATE stage 1 (phase RUNNING, target 80, actual ... | 2026-12-11 04:47 |
| 17 | Power loss mid-dose and mid-soak: HELD, data kept, RESTART completes | PASS | 17 / 17 | tare kept 0.014 (0.014), dosed mass kept 159.83 kg (151.547 kg, + what flowed until the stop ...<br>step 1 DOSE_A: 520.05 kg for 520 kg, deviation 0.05 kg within +-2.6 kg | 2026-12-11 04:57 |
| 18 | Report sums: doses = totals = raw tank drop; vessel = sum of doses | PASS | 5 / 5 | A: step doses 360 = consumption 360.002 = totals added 360 = raw tank drop 360.22 kg (1 %, at ...<br>B: step doses 38.04 = consumption 38.042 = totals added 38.04 = raw tank drop 38.11 kg (1 % ... | 2026-12-11 05:06 |
| 19 | Outlet open (auto and manual) during dosing refused and logged | PASS | 6 / 6 | DOSE_A running in coarse feed (net 21.132 kg after 12.5 s)<br>auto: TRANSFER START refused (state IDLE, refused 104, count 0 -> 1), outlet still closed (Out ... | 2026-12-11 05:06 |
| 20 | Heating and cooling never together (tests 9..15 and a manual try) | PASS | 5 / 5 | heating open by hand (3.9 s, TCV_H 49.976 %), cooling commanded 50 %: TCV_C stays closed (0 % ...<br>cooling open by hand (3.7 s, TCV_C 49.972 %), heating commanded: TCV_H stays closed (0 %) or ... | 2026-12-11 05:14 |
| 21 | CIP sets clean; START refused when not clean and after expiry | PASS | 10 / 10 | clean flag expired 4.5 s after CleanHrs 0.002 h (7.2 s)<br>pre-rinse and caustic done after 27.3 min (5 + 15 min + heating of the return: 20..35 min) ... | 2026-12-11 03:42 |
| 22 | CIP refused with 20 kg; TRANSFER waits while CIP owns the route | PASS | 6 / 6 | CIP START at 20 kg refused: state 0, Refused 107 (107 = START, vessel not empty)<br>TRANSFER COMPLETE after 33.3 s (near-empty vessel, 20 s run-on), Route 0 (0), outlet closed ... | 2026-12-11 03:56 |
| 23 | ABORT mid-batch: safe, record closed "aborted" with the reason | PASS | 7 / 7 | DOSE_B running in coarse feed after 185.7 s (proc RUNNING, step 3/8 DOSE_B stage 2 (phase ...<br>all outputs safe 0.8 s of plant time after the ABORT command (within about 1 s; an outside ... | 2026-12-11 05:06 |
<!-- tests:end -->

No whole run on one build: after a fault the block was corrected and that test run again. Tests 2..8 and 11 ran on
the first build; 1, 9, 10, 12, 21, 22 after the TEMP and model corrections; 13..20 and 23 after the procedure
corrections; 13 and 20 once more on the last build. What the tests found in the program:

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
- At the first entry into the soak band the ramp's load leaves the integral part by one tick of tracking (else 2.5 K
  overshoot and minutes of waiting).
- The model's shut-off valves pass nothing once the closed limit switch is made.
- P_C (VSD motor) has the dosing interlocks on `PrcIlk1..3`, not on the latching safety interlocks.
- COOKED-MIX smallest size 310 kg (its first dose is half the batch: at 300 kg the agitator starts on its edge).
- The procedure stops AGITATE and TEMP before TRANSFER. CIP step maximum times hold CIP with cause 1.
- Master edits exist in the CPU with a user level, but no user management, and the page edits the control recipe only.
- The trend is a fixed 60 min window, not "since batch start". Product tank contents come from the model.
- A new material is one entry only within the three slots; the recipe page shows three masters.
- Power loss (test 17) is a CPU STOP -> RUN, not a power-off. The report lives in the CPU, no file or database.
- Stretch goals (two vessels, electronic signature, lot numbers) not built.

## Not tested

Fine pulses and the over / under decision on a live dose; control recipe edits and master edits; TRANSFER dry run;
CIP acid step, return blocked, the 10 min hold repeat; the 10 s "-ing" limit; manual use of an owned device in HELD;
a real power-off; the 24 h clean expiry (shortened in test 21); on the page what "Not done on the page" lists above.
