# Bottling line with PackML states, line balancing and OEE on TIA Portal

A four-machine bottling line in the spirit of OMAC PackML (ISA-TR88.00.02): one machine type with the 17-state model,
unit modes and a reduced set of PackTags, instantiated four times from a JSON file; buffers between the machines,
suspend on starved / blocked, a V-profile speed trim, a line control (start, run-out, stop, emergency stop,
changeover), OEE per machine and for the line, shifts with records. SCL and GRAPH for an S7-1500 (CPU 1511-1 PN)
**simulated by PLCSIM Advanced**, with a **simulated plant** (bottle flow, drives, faults) on the same CPU, and WinCC
Unified pages (MTP1000, 1280 x 800). Everything ran on a simulated CPU: no real I/O, no real drives, no real panel.

The line: source -> C0 (200 bottles) -> FILLER (24 valves) -> C1 (300) -> CAPPER -> C2 (150) -> LABELLER (with vision
reject) -> C3 (300) -> PACKER (case packer placeholder) -> cases. Each conveyor is the infeed of the machine after it
and belongs to that machine. Products A 0.33 l (fill 2.8 s, line rate 300 bottles/min, 24 per case), B 0.5 l (4.0 s,
240, 24), C 1.0 l (7.6 s, 150, 12); a label reel holds 3000 labels. The drives and the filler's bowl valve and level
are the device library of the skill's examples (VSD motor, valve, analog), copied unchanged into `src/08..18` (version 2.0.0).

**Every input of a library block that this example does not use is assigned in every call.** An input that a call leaves out keeps for good what a client writes into it. One write of `LocRem` = FALSE let a drive or a conveyor
run on after the line STOP; `LT_FILL.Sim` held the filling valve open with the bowl full. Test L9 of `lessons.py` writes each of the 180 BOOL
inputs once and fails on the sources before; on the simulated CPU (`results/2026-12-31-cpu.log`) none of the 180 keeps the value either (`scripts/pins.ps1`; the list of the inputs comes from `scripts/pins_list.py`). The parameters stay open to a client that may write the instance data blocks (ramps, speed limits, alarm limits, filter, start limit): let no client write there except through the page.
Whether an OPC UA client may by default was not measured.

**The data of the GRAPH charts is read-only for clients** (`ExternalWritable` off, set by `scripts/graph.py`). TIA's default leaves it writable, and one write can keep a sequence from stopping. That a page's write is
refused was measured on the charts of `pump-sequence`, `ahu01` and `confroom`, not here; the attribute is the same.

**Repaired on 2026-12-31: a client's write into `TstRejRow` could be lost without a message** (the test input "reject the next N bottles", one per machine). Until then the program copied the number to the plant model at the start of its cycle and the rest back a little later, in every cycle; a write between the two copies was overwritten.
Now it writes the input only in a cycle in which the plant has used up rejects, and only while the input still holds the number that was read. On the simulated CPU, single writes at random moments, line running: before 45 of 4741 lost (0.9 %), now 0 of 4783; line stopped: before 10 of 1407, now 0 of 1411 (`results/2026-12-31_6-lost-writes-before-after.log`).
0 of 4783 says at most 0.07 % (95 % confidence), not never: offline one place of the cycle is left, between the comparison and the assignment, and only in a cycle that uses up a reject (`lessons.py` L10). More: "A client's write that was lost, and test 7".

**Known fault: the test input `Plant.TstClear` leaves the machines' own bottle counts standing, and the next run-out never ends.** It empties the plant model (buffers, bottles inside the machines, all counts of the model),
but each machine block counts the bottles inside it for itself (`Inside`: in minus out), and the clear does not reach that count. A machine completes in a run-out only when its `Inside` is 0, so one that still counts bottles that are gone waits for good, and the machines after it wait with it.
What it looks like: line step 7 (running out), all buffers empty, one machine in Execute (6) whose `Inside` is above 0 while `Plant.Wip` of the same machine is 0, or stands above it; the machines before it are Complete (17), those after it Suspended (5) with their last bottles.
Shown on the offline model (`scripts/sclsim.py`, the sources of this version), not on a CPU: line stopped with 23 / 5 / 7 / 0 bottles in FILLER / CAPPER / LABELLER / PACKER, `TstClear`, start, 3 minutes, run-out. Not ended after 1500 s, states 6 5 5 5; with only the CAPPER's count left standing 17 6 5 5, with only the LABELLER's 17 17 6 5.
With `Inside` set to 0 in every machine after the clear, the run-out ended in Stopped after 76.8 s.
**After `TstClear`, with the line stopped, write 0 into `Inside` of FILLER, CAPPER, LABELLER and PACKER, wait two cycles, read it back and write it again until it stays 0**: the block writes its own copy back at the end of its call, so a single write can be overwritten.
`TstClear` is a test input: no page has it, and no command of the program sets it (searched in the sources and the page files). **Not repaired in this version.**

## Files

| File | What |
|---|---|
| `src/12_LibValve.scl`, `src/14_LibAnalog.scl`, `src/18_LibMotorVsd.scl` | the device library (copy, never changed here) |
| `src/30_g.scl` | types (`PackTags`, `PackAlarm`, the machine interface `MxIf`, buffer, product, log record), the global block `"G"`, the event log (ring of 200) |
| `src/32_Seq_PackML.graph` | the PackML state model: ONE GRAPH sequence, one instance per machine |
| `src/34_FB_Oee.scl` | `FB_Oee`: A, P, Q, OEE per shift and running hour, stop-reason seconds, top three, stops, MTBS |
| `src/36_FB_Machine.scl` | the kind parts `FB_ExecFill`, `FB_ExecCap`, `FB_ExecLabel`, `FB_ExecPack`, then `FB_Machine` |
| `src/40_FB_Plant.scl` | plant model with fault and test inputs, the bottle balance |
| `src/44_Seq_Line.graph`, `src/45_Seq_Chg.graph`, `src/46_FB_Line.scl` | line control: start / run-out / stop sequence, changeover sequence, line state, line OEE |
| `src/48_FB_Shift.scl` | shift clock, breaks, planned downtime, the last six shift records |
| `src/60_db_products.scl`, `src/70_db_devices.scl`, `src/80_unit.scl` | GENERATED by `make_src.py`: products, device instances, per machine its sequence and machine instance, the unit block |
| `src/90_main.scl` | `Main`: calls `"Unit"` |
| `machines.json`, `line.json`, `products.json` | the line as data |
| `make_src.py` | generator and checks for the three generated sources |
| `make_hmi.py`, `hmi/*.ps1`, `HMI.md` | the pages, generated and checked (layout, tag paths, scripts in a mock runtime); page notes |
| `test.ps1`, `test2.ps1`, `results/` | tests 1..3 (one FILLER on a bench) and the helpers; tests 4..12 (the line); one result file per test |
| `lessons.py`, `results/offline/` | offline tests (`scripts/sclsim.py`, no CPU): the line for ten minutes, writes of a client in the middle of a cycle, indices, buttons, slow sums |
| `PROMPT.md`, `shots/` | the task as a prompt; pictures of the pages |

One 100 ms tick of the CPU clock (`FB_Unit`, a `RUNTIME` gate) drives everything; timers count ticks into seconds,
never `TON` or GRAPH step times. Cross-block data goes only through `"G"`: the plant model, the line control and the
shift block address a machine as `"G".Mx[i]` and never name its data block. A GRAPH sequence only keeps the step:
every transition is a Bool computed in SCL. Bottles are whole numbers (`DInt`) moved per tick with a fractional carry.
**Do not move the call into a slow task** (by reading): the gate gives one tick of 0.1 s per call at most, so called less often than every 0.1 s all times of the program run slow (in a task of 0.5 s five times), and
above 1 s between two calls it stands still without a message. The library blocks count up to 30 s between two calls since version 2.0.0 ([devlib](../devlib/README.md), "What 2.0.0 changes"); the limit here is the one of this program.

## Build and run

```
python3 make_src.py; python3 make_hmi.py                       # generate + check
tia.sh start; tia.sh sim-start; tia.sh build <folder> packml
tia.sh sim-on packml 192.168.10.1; tia.sh load; tia.sh sim-speed 20
```

After a change of the sources: `tia.sh sources <folder>`, then `tia.sh load sw`.

Tests: copy `test.ps1` and `test2.ps1` to one folder on the Windows machine with TIA Portal, define the functions
once (`tia.sh sim ". '<dir>\test.ps1'; . '<dir>\test2.ps1'"`), then one call each: `Pk1 1` and `Pk1 2` (test 1 in
two parts), `Pk2`, `Pk3`, `Pk4`, `Pk5`, `Pk7`, `Pk8`, `Pk11`. The long ones (6: 2 h, 9, 10: 60 min, 12) are
`Pk<n>Start`, then `Pk<n>Poll` until it says done, then `Pk<n>Check`. Each test starts from its own home state (plant
model cleared, faults off, every machine Stopped in Production, product A, shift clock at 08:00). Each call returns
within about two minutes of real time. Fetch `results/`.

The pages: `tia.sh hmi`, then `tia.sh run - 900 < hmi/<file>` in this order:

```
hmi_tags1, hmi_tags2          HMI tags (522)
hmi_alarm_defs                discrete alarms per machine
hmi_line                      screen 'Line' anew: ALWAYS follow it with the next file
hmi_line_view                 the shared machine view and the screen timers of 'Line'
hmi_oee, hmi_shift
hmi_alarms                    alarm list; start screen 'Line', compile, save
```

Then `tia.sh hmi-start`. One hand step for a new panel: its first compile fails on the runtime settings; open the
panel's runtime settings, untick "Activate encrypted transfer", compile again. Each screen file deletes and rebuilds
its screen and prints `items N, findings M`.

After a change of a block's interface (a new member in `FB_Machine`, for example) the panel must be compiled and
loaded again with `tia.sh hmi-start`: until then the panel keeps the old layout of that block and shows stale or
wrong values for it.

## The machine

`FB_Machine` is the one machine type. The unit block calls it, then its own `Seq_PackML` instance, every tick.

- **State model as GRAPH**: `Seq_PackML` has the 17 states as steps and the table below as its transitions, nothing
  else: no actions, no conditions of its own. Its inputs are the nine one-hot commands and `StDone` (state-complete).
  `FB_Machine` maps the step number to the PackML `StateCurrent`.
- **Commands**: an operator (or the page, or a test) writes `PT.Command.CntrlCmd` (1 Reset, 2 Start, 3 Stop, 4 Hold,
  5 Unhold, 6 Suspend, 7 Unsuspend, 8 Abort, 9 Clear) and then `PT.Command.CmdChangeRequest` TRUE; the line control
  passes its command; the machine's own logic adds Hold, Unhold, Suspend, Unsuspend. One command per tick goes to
  the sequence as a one-hot Bool for ONE tick, priority Abort > Stop > own Hold > operator / line Hold > own
  Suspend / Unsuspend / Unhold > line > operator. An operator command that lost waits for the next tick.
- **Rejected command**: `FB_Machine` never checks whether a command is allowed. It remembers the step at which it
  gave the command; if the step number did not change by the next tick, the sequence had no transition for it, and
  the command is counted (`RejCmdCnt`), kept (`RejCmdLast`, `RejCmdState`) and logged. A `CntrlCmd` outside 1..9 is
  rejected at once. One extra rule: Unhold of a machine held for a drive fault is rejected while the drive is still
  faulted.
- **State-complete**: the acting states end after their acting time (from `line.json`: Resetting 2 s, Starting 3 s,
  Completing 2 s, Holding 2 s, Unholding 2 s, Suspending 1 s, Unsuspending 2 s, Stopping 3 s, Aborting 1 s,
  Clearing 2 s); Holding, Suspending, Stopping and Aborting also wait until the main drive has stopped (actual speed
  below 2 % of design). Execute completes only on a run-out: the line runs out, everything before the machine is
  done, its infeed is empty and nothing is inside (bottles in minus out) for 2 s. Test inputs: `TstHoldDone` keeps
  acting states from completing, `TstDone` forces state-complete once.
- **Unit modes** (`PT.Command.UnitMode` + `UnitModeChangeRequest`, taken only in Stopped or Aborted, else refused,
  counted and logged): 1 Production (full model, line coupling, counts to OEE); 2 Maintenance (no Suspend, no
  speed trim, at most 30 % of design speed, nothing to OEE); 3 Manual (the drive runs only while `Jog` is held, at
  20 % of design; the state stays where it is; nothing to OEE).
- **Kind parts**, small blocks called by `CASE Kind` in Execute:
  - fill: design speed = 24 x 60 / (fill time + 2.0 s); only bottles that pass the filler count as fills ("no
    bottle, no fill": a pocket without a bottle is counted as missed, not as a defect); short fills are rejected at
    the discharge, 5 in a row -> Hold, reason 10; bowl valve two-point on the level, open below 60 %, closed above
    80 %.
  - cap: torque out of window = reject; 3 in a row -> Hold, reason 11.
  - label: one label per bottle counted down from the reel; below 5 % warning 101; reel empty -> Hold, reason 12,
    alarm "Replace label reel"; the "reel replaced" input fills the reel and the machine unholds itself; vision
    rejects 5 in a row -> Hold, reason 13.
  - pack: good bottles into cases of the product's case size; cases and the open case counted.
- **Jam** (any kind): in Execute, drive above 5 %, bottles on the infeed and room in the outfeed, but no bottle
  through the infeed exit for 3 s -> Hold, reason 14. **Count mismatch**: over a 10 s window, bottles put on the
  infeed minus bottles taken minus the change of the infeed count; off by more than 3 -> warning 102.
- **Suspend** (Production and coupled only): starved = infeed at most 2 bottles for 3 s -> Suspend (reason 1),
  Unsuspend above 10 % infeed fill; blocked = outfeed above 95 % for 2 s -> Suspend (reason 2), Unsuspend below
  70 %. During a run-out starved is inhibited, and a starved machine unsuspends to empty itself.
  `PT.Status.EquipmentInterlock.Starved` / `.Blocked` show which.
- **Speed trim, V-profile**: design speed = speed factor x line rate R (FILLER 1.00, CAPPER 1.10, LABELLER 1.15,
  PACKER 1.20; the source feeds at 1.20 R). The FILLER trims by its outfeed: R below 80 %, 0.9 R from 80 %. The
  others trim by their infeed: 0.9 R below 20 %, R from 20 to 50 %, their design speed above 50 %. Bands with 5 %
  hysteresis. The set value is the trim, limited by the operator's `PT.Command.MachSpeed` when that is above 0,
  clamped to 50..100 % of design (Maintenance: at most 30 %, no lower clamp).
- **Hold causes and stop reasons**: 1 starved, 2 blocked, 10 short fill, 11 capper torque, 12 label out, 13 vision 5
  in a row, 14 jam, 15 machine (drive) fault, 16 emergency stop (Abort), 20 operator Hold, 30 changeover, 31 no
  order, 32 break. `PT.Admin.StopReason.ID` is first-out: the reason of the command that ended Execute, captured on
  leaving it, cleared on entering it again; a machine stopped in planned downtime gets the planned reason.
- **PackTags** (member `PT`, reduced set in the standard's style): Command `CntrlCmd`, `UnitMode`,
  `Product[0].ProductID`, `MachSpeed`, `CmdChangeRequest`, `UnitModeChangeRequest`; Status `StateCurrent`,
  `UnitModeCurrent`, `CurMachSpeed`, `MachSpeed`, `EquipmentInterlock.Starved` / `.Blocked`; Admin
  `ProdProcessedCount`, `ProdDefectiveCount` (this shift), `StopReason.ID`, `MachDesignSpeed`, `Alarm[0..7]` and
  `Warning[0..7]` (`ID`, `Value` = state when raised, `Message`, `DateTime`). Extra tags: `ProdProcessedTotal`,
  `ProdDefectiveTotal` (retained, never reset), rejected-command counters, time in state, Suspends since Reset.
  Alarms and warnings clear in Execute once their cause is gone.
- **OEE** (`FB_Oee`, member `Oee` of each machine, one more for the line): counts only in Production. Planned time =
  time outside planned downtime (changeover, no order, break); run time = time in Execute outside planned downtime;
  A = run / planned, P = total / (run time x ideal rate), Q = good / total, OEE = A x P x Q, for the shift and for
  the running hour. Ideal rate = the machine's design speed, for the line R. Seconds outside Execute per stop
  reason (13 slots), the three largest, unplanned exits from Execute, mean time between stops, good bottles per hour
  of the shift.

## The state table as built

From `src/32_Seq_PackML.graph`. No = PackML `StateCurrent`; step = the GRAPH step number. A command not in a row
leaves the state unchanged and is counted as rejected.

| No | Step | State | Kind | Stop | Abort | Other commands | State-complete -> |
|---|---|---|---|---|---|---|---|
| 2 | 1 | Stopped | wait | - | yes | Reset -> Resetting | |
| 15 | 2 | Resetting | acting | yes | yes | | Idle |
| 4 | 3 | Idle | wait | yes | yes | Start -> Starting | |
| 3 | 4 | Starting | acting | yes | yes | | Execute |
| 6 | 5 | Execute | acting | yes | yes | Hold -> Holding, Suspend -> Suspending | Completing (run-out done) |
| 16 | 6 | Completing | acting | yes | yes | | Complete |
| 17 | 7 | Complete | wait | yes | yes | Reset -> Resetting | |
| 10 | 8 | Holding | acting | yes | yes | | Held |
| 11 | 9 | Held | wait | yes | yes | Unhold -> Unholding | |
| 12 | 10 | Unholding | acting | yes | yes | | Execute |
| 13 | 11 | Suspending | acting | yes | yes | | Suspended |
| 5 | 12 | Suspended | wait | yes | yes | Unsuspend -> Unsuspending | |
| 14 | 13 | Unsuspending | acting | yes | yes | | Execute |
| 7 | 14 | Stopping | acting | - | yes | | Stopped |
| 8 | 15 | Aborting | acting | - | - | | Aborted |
| 9 | 16 | Aborted | wait | - | - | Clear -> Clearing | |
| 1 | 17 | Clearing | acting | - | yes | | Stopped |

Stop goes to Stopping, Abort to Aborting. Aborting raises alarm 16 "Emergency stop (Abort)".

## Plant model, line control, shifts

- **Plant model** (`FB_Plant`, no I/O): a machine whose drive runs moves drive speed x design speed / 60 x 0.1 s
  bottles per tick, with a carry: intake from its infeed (conveyor running, exit not jammed, room inside, up to
  `wip` bottles: 24 / 6 / 8 / 0), discharge once full (or draining in a run-out), limited by room in the outfeed.
  A discharged bottle is rejected with the machine's `p_reject` (seeded generator per machine), or by a test input
  (the next N, or every Nth). The source feeds C0 at 1.20 R, on below 80 % fill, off above 95 %. Drive feedback
  follows the reference with a 0.5 s lag. Random drive faults: time to the next fault exponential from `mtbf_min`
  of Execute time, duration exponential from `mttr_min`, seeded; a fault can also be held on by hand per machine.
  A model technician (input `AutoRepair`) resets the drive 1 s after it is healthy and unholds, and replaces an
  empty label reel after 60 s. Jam per conveyor, source cut, a bench sink. Filler bowl level and product valve
  (1 s travel, 4..20 mA). Format change: all machines "format ready" 10 min after the start.
- **Conservation**: bottles only move from one count to another, so `Balance` = bottles from the source - (buffers
  + inside the machines + rejects + packed + sink) is computed every tick and must be 0; `BalanceBad` counts every
  tick where it is not.
- **Line control** (`FB_Line`, GRAPH `Seq_Line`): Idle -> Preparing (Reset to machines in Stopped or Complete, wait
  until all are Idle) -> start downstream to upstream: Start to the last machine, wait until it is in Execute or
  Suspended-starved for 2 s, then the next one up, then the source -> Running. **Run-out**: source off, `RunOut` to
  all; a machine completes when its infeed is empty, nothing is inside and the one before it is Complete; when all
  are Complete, Stop to all -> Idle. **Stop now**: Stop to all, buffers stay. **Emergency stop**: Abort to all;
  Reset then gives Clear and Reset. A command a machine has not taken after 1 s is given again. **Line state** (a
  summary, not a PackML state): Aborted if any machine is Aborted; Held if any is Holding or Held; else the
  FILLER's Execute or Suspended; Stopped, Idle, Complete when all are; else 0 "changing". Line counts and line OEE
  at the LABELLER's output.
- **Changeover** (GRAPH `Seq_Chg`): only when the line sequence is idle and every machine is Stopped, else refused,
  counted and logged. Loading (the product's speeds, fill time and case size into `"G".Prod`) -> format change
  (10 min in the model) -> the line starts again. The whole time is planned downtime, reason 30.
- **Shifts** (`FB_Shift`): clock = CPU local time plus an offset; shifts 06-14, 14-22, 22-06; a 30 min break 4 h
  into each shift as planned downtime (reason 32). Planned downtime priority: changeover, then no order (reason
  31, a line input), then break. At a change of shift (or "close shift now") the shift closes into a record
  (retained: shift, date, close time; per machine and line total, good, A, P, Q, OEE, top three reasons with
  seconds); the last six are kept, newest first; then every machine's shift counters and OEE restart.
- **Unit block** (`FB_Unit`, generated): per tick, in this order: constants from the JSON files into `"G"`; the
  test reject inputs to the plant; `"Plant"()`; per machine in line order: technician actions, the machine block,
  its `Seq_PackML` instance, its results back into `"G"`; `"Line"()`, then the product load it asks for; `"Shift"()`;
  the devices (main drive and infeed conveyor per machine, the filler's bowl valve and level), whose feedback goes
  back into `"G"` for the plant model of the next tick. All drives start in Auto.

## How to add a machine

1. Add one entry to `machines.json` in line order: `id` (capitals, digits, `_`), `kind` (`fill`, `cap`, `label`,
   `pack`), `buf_in`, `buf_out` (`null` for the machine that packs into cases), `speed_factor`, `wip`,
   `mtbf_min`, `mttr_min`, `p_reject`, `seed`. Add its infeed conveyor to `line.json` (`id`, `cap`), buffers in
   machine order.
2. `python3 make_src.py`. It checks ids, buffers (each the infeed of exactly one machine, each outfeed used once),
   kinds, at most 8 machines, one filler only, and that every pin and `"G"` member the unit block uses exists; then
   writes the machine's sequence and machine instance, its drive and conveyor drive, and its place in the unit block.
3. `tia.sh sources <folder>`, `tia.sh load` (new data blocks).
4. `python3 make_hmi.py`, then all `hmi/*.ps1` again and `tia.sh hmi-start`: the generator draws one more block and
   conveyor, adds the tags, the machine's alarms, its column in the shift records and its button on the OEE page.

What else: the line picture fits a few more machines (the generator narrows the blocks and stops when they no
longer fit); a new kind is not an entry: it needs a kind block like `FB_ExecFill`, a branch in `FB_Machine`'s
`CASE Kind`, its hold reasons and alarm texts, and its data in the machine view. The tests name the four machines of
this line.

## Operator pages

The runtime page in the browser, cut to the panel (1280 x 800). Checked on the running panel on 2026-12-11, with the first version of the program: a tap on a machine
opens the shared machine view, Hold and Unhold pressed on the page arrived at the CPU, the OEE bars and the Pareto
(sized by screen scripts) work.

| Picture | |
|---|---|
| ![line](shots/line.png) | Line overview during a run with random faults: FILLER Execute, CAPPER Suspended blocked, LABELLER Held (label out), PACKER Held (machine fault); buffers with fill bars, line OEE, line commands, the simulation inputs apart |
| ![line held](shots/line_held_starved.png) | FILLER Held by an operator Hold, the three machines after it Suspended starved, source off |
| ![filler view](shots/machine_filler_held.png) | The shared machine view for the FILLER in Held: state diagram with Held lit, only Stop, Unhold and Abort enabled, stop reason operator Hold (20), fills, missed pockets, bowl level |
| ![labeller view](shots/machine_labeller.png) | The same view for the LABELLER in Execute: Stop, Hold, Suspend, Abort enabled; labels left on the reel, "Reel replaced" button |
| ![oee](shots/oee.png) | OEE page: A, P, Q, OEE bars per machine and line, the line's stop-reason Pareto, good bottles per hour against the target (line rate x 60) |
| ![shift](shots/shift.png) | Shift page: shift clock, this shift per machine and line, the last six records (shift 1 closed at 14:00) with the line's top reasons |
| ![alarms](shots/alarms.png) | Alarm list: label reel below 5 % (warning), PACKER machine fault, LABELLER replace label reel |

- **Line**: source, conveyors with moving flow marks (pace from the conveyor drive, still at 0), buffer count and
  fill bar, the machines as blocks in the state colour (name, state, starved / blocked, speed and set value,
  processed and defective counts, stop reason), cases packed. Line control: line state, sequence and changeover
  step, line OEE with A, P, Q, good and total, product in use, Start, Run out, Stop, Emergency stop, Reset, next
  product A / B / C, Changeover, No order. Apart: the simulation inputs (drive fault per machine, jam per conveyor,
  random faults, auto repair, source cut).
- **Machine view** (one for all machines): the PackML state diagram drawn with the current state lit; the nine
  commands, enabled only where the sequence has a transition (the table is read from the GRAPH source by the
  generator); unit mode buttons, taken in Stopped or Aborted only, with a hold-to-run Jog in Manual; time in
  state, stop reason, speed, set value, design speed, an operator speed limit, shift and lifetime counts, the first
  alarm and warning slots, rejected commands; by kind: fills, missed pockets, bowl level; labels left, "Reel
  replaced"; cases and the open case.
- **OEE**: bars per machine and line, the running hour beside; the Pareto of the selected machine or the line; good
  bottles per hour of the shift against the target. A note on the page: the machines after the filler are faster by
  design, so their P reads lower.
- **Shift**: clock, shift, break, "Close shift now"; this shift per machine and line; the last six records.
- **Alarms**: per machine its kind's hold reasons, jam, machine fault and emergency stop (class Alarm); label reel
  low and count mismatch (class Warning).

Colour convention (this example's, not the standard's): Execute green; Idle, Complete (and Completing) light blue;
Suspending, Suspended, Unsuspending yellow with "starved" or "blocked"; Holding, Held, Unholding orange; Stopped,
Stopping, Resetting, Starting grey; Aborting, Aborted, Clearing red. Acting states other than Execute get a slow
pulsing outline (one second on, one off).

## Tests

**The sources shipped here, with library 2.0.0 (fingerprint `e14c0be4`), ran on 2027-01-01 at `sim-speed 20` in one go on one loaded program: 234 of 234 checks**, the check of the library inputs among them, log `results/2027-01-01-lib-2.0.0-cpu.log`; the program only, no page.
The state before, with library 1.3, ran on 2026-12-31 in the same way (fingerprint `7254c613`: `python3 scripts/srcid.py <this folder>` works it
out): **234 of 234 checks**, the check of the library inputs (above) among them, log `results/2026-12-31_4-cpu.log`. **This run loaded the program only, with no page; the pages were not built or opened with this program, last on 2026-12-11 with the first version.**
**The run before it, on the same sources, gave 229 of 234** (`results/2026-12-31_5-cpu-test-9-stuck-by-the-test.log`): the run-out of test 9 never ended. Most likely a write of the test was lost, not a fault of the machine, see "Test 9, stuck by a write of the test".
The numbers in the log names are not the order of the runs: `_5` ran before `_4`. The sources before this repair (`b5818411`) gave 234 of 234 too (`results/2026-12-31-cpu.log`).
The numbers in the table are those of an earlier run, with library 1.2 (2026-12-27, `6c2cee88`, plant clock up to 15 672 s, `results/2026-12-27-cpu.log`). Durations are
read from the plant clock `"G".Clock`; one read from outside costs about 0.8 s of CPU time, so delay checks are loose
on purpose: they show that a delay exists and roughly fits.

| n | What | Verdict | Checks | Telling numbers (from the result file) |
|---|---|---|---|---|
| 1 | FILLER alone: from each of the 17 states each of the 9 commands (153 cases, acting states held by `TstHoldDone`), then state-complete from each acting state | PASS | 163 / 163 | every command not in the table left the state unchanged and counted +1 as rejected; every listed one went to the table's state; state-complete after 2.5 .. 3.8 s for acting times of 1 .. 3 s |
| 2 | Unit modes: refused outside Stopped / Aborted; Maintenance at 30 %, no Suspend, nothing to OEE; Manual jog | PASS | 9 / 9 | Maintenance refused in Idle (log code 4), Manual refused in Execute; Maintenance set value 90 bottles/min = 30 % of 300; infeed empty 8 s: still Execute, Suspends 0; processed 0 -> 181 but OEE shift time stays 24.9 s; Jog: drive on at 20 %, state Stopped |
| 3 | FILLER starved: source cut -> Suspended, no fills meanwhile, source back; Abort, Clear, Reset, Start | PASS | 9 / 9 | Suspended 6.2 s after C0 ran empty, reason 1; fill count 696 -> 696 over 10 s Suspended; back in Execute 6 s after the source returned, balance 0; Aborted in 2.2 s (reason 16), Stopped 2.2 s, Idle 2.9 s, Execute 3.9 s |
| 4 | Blocked chain: PACKER Hold, Unhold | PASS | 6 / 6 | PACKER Held after 2.2 s, reason 20; LABELLER, CAPPER, FILLER Suspended blocked (reason 2) in that order at plant clock 1708 / 1733 / 1781 s, source off, C0..C3 at 95.5 / 98.3 / 100 / 98.7 %; every machine in Execute 46 s after Unhold (<= 120 s); balance 0 |
| 5 | Starved chain: source cut on the running line | PASS | 5 / 5 | all four Suspended starved 47.4 s after the cut, front to back at 2132 / 2144 / 2150 / 2159 s; one Suspend each; balance 0 |
| 6 | Conservation: 2 h of the line with random faults and the model technician | PASS | 5 / 5 | 120 minute reads, balance 0 at each; 0 ticks off; faults per machine 0 / 0 / 1 / 2, 3 technician resets, 10 label reels; by hand at the end: source 33 087 = buffers 499 + inside 35 + rejects 178 + packed 32 375 |
| 7 | Vision rejects at the LABELLER: 4 in a row, then 5 | PASS | 2 / 2 | 4 in a row: still Execute, never Holding; 5 in a row: Held after 1.3 s, reason 13, alarm 13 in a slot |
| 8 | Jam: exit of C2 blocked | PASS | 3 / 3 | LABELLER Holding 4.1 s after the jam, then Held, reason 14; C2 kept its bottles (47 -> 67); balance 0 |
| 9 | Line start order, then a run-out after 3 min | PASS | 8 / 8 | Starting entered: PACKER 10 559, LABELLER 10 564, CAPPER 10 570, FILLER 10 575, source 10 580 s (gaps of 5 to 6 s); Complete front to back 10 812 / 10 826 / 10 833 / 10 844 s; all buffers and machines empty; then all Stopped, run-out 1.3 min; 1094 bottles from the source = 1087 packed + 7 rejected |
| 10 | OEE by hand: FILLER 60 min planned at 270 bottles/min, a 6 min drive fault, every 90th bottle rejected (hand values A 0.900, P 0.900, Q 0.9889, OEE 0.801, each +-0.005) | PASS | 8 / 8 | A 0.9037, P 0.8995, Q 0.9889, OEE 0.8039; planned 62.88 min, run 56.82 min, total 15 334, good 15 164 (hand values 14 580 / 14 418 at exactly 54 min); out of Execute 363 s, booked under reason 15 363.2 s |
| 11 | Shift roll-over at 14:00 | PASS | 5 / 5 | shift 1 -> 2 at 14:00; record of shift 1 closed at 1400 with FILLER total 588; shift counters 543 -> 1, OEE shift time 0.2 s; lifetime total kept (5005 -> 5051); records 2 -> 3, the earlier two moved down |
| 12 | Changeover A -> C | PASS | 10 / 10 | refused while running (Refused 0 -> 1); after Stop now accepted at once; product C: fill 7.6 s, 150 bottles/min, case 12; planned downtime reason 30 on every machine; done 10.4 min after the request; design speeds 150 / 165 / 172.5 / 180; changeover reason time +621.4 s, planned time +0.7 s; FILLER A 0.0883 before, 0.098 after (no availability loss) |

## Deviations and simplifications

- **Hold acts from Execute only.** The published model also allows Hold from some states around Suspended; here
  the table above is the model, and test 1 checks exactly it.
- The machine's own commands (Suspend, Unsuspend, Hold, Unhold) use the same one-tick road as operator commands,
  so a rejected own command would be counted like an operator's.
- **Drive stopped** (the condition of Holding, Suspending, Stopping, Aborting) = actual speed below 2 % of design.
  The jam check needs the drive above 5 %.
- Drive ramps: up 50 %/s, **down 100 %/s**, minimum speed 10 %. No start limit on the drives (the state tests
  start and stop a drive many times an hour).
- Short fills: 5 in a row -> Hold (reason 10) is this example's own number.
- The break has its own reason number 32; in the Pareto it shares a slot with no order (31).
- `PT.Command.Product[0].ProductID` exists but does not act: the product is chosen at the line (next product +
  Changeover).
- The changeover starts from a stopped line; running out or stopping the line before it is the operator's step
  (test 12 used Stop now). The format change model is **10 min for all machines at once**.
- **While a forced every-Nth reject is set, random rejects are off** (so test 10's Q is exact).
- **OEE performance**: P of the machines after the filler reads lower **by design** (their ideal rate is their V-profile
  design speed, above R); the OEE page says so.
- The line state is a summary with its own value 0 "changing"; it is not a PackML state.
- **Count mismatch warning** (102) appears when the plant model is cleared under a machine (the test home state
  does that): the infeed count jumps without a bottle moving. It clears in Execute once the window is right again.
- Delay checks in the tests are **loose on purpose** (one outside read costs about 0.8 s of CPU time at scale 20).
- No time-warp input of its own: the speed-up is the simulator's time scale, which every timer follows.
- One filler per line only (its bowl signals are single members of `"G"`); at most 8 machines and 8 buffers.
- Page: the starved / blocked indication is the text "starved" / "blocked" in the machine block, **not an arrow**;
  **Execute has no pulsing outline** (it is the steady producing state; a pulse there would pulse the whole running
  line). Completing takes the colour of Complete.
- Page: the machine view is ordinary items on the Line screen, filled by a screen script from the selected
  machine's tags, not a faceplate or a screen window (WinCC Unified gives a screen window no tag prefix, and a
  faceplate type cannot be written by the scripting interface). The selection is per operator station.
- Page: a WinCC discrete alarm needs one Bool per alarm, so `FB_Machine` keeps `AlmOn[10..16]` and `WarnOn[101..102]`
  next to the PackTags alarm slots.

## A client's write that was lost, and test 7

The fault and its repair of 2026-12-31 are stated near the top of this page. How it was seen and measured, **all on the sources before the repair**:

- **Seen in test 7 on the simulated CPU, twice.** 2026-12-30 (`results/2026-12-30_3-cpu.log`, 233 of 234 checks): 5 forced rejects written at the LABELLER, no Hold within 60 s, reason 0; neither the input nor the number of rejects was printed. 2026-12-31 (`results/2026-12-31-cpu.log`): the first write had no effect again, the second one gave the Hold.
- **Shown offline** (`lessons.py` L10 as it was then; it now asks for 0 lost): 5 written once at each of the 13 264 statements of a cycle. At 1000 of them, one piece without a gap, the write is lost, and the line goes on as without a write: no Hold, reason 0. Written just before or just after that piece: 5 rejects, Hold, reason 13.
- **Measured on the simulated CPU** (`results/2026-12-31_2-lost-writes.log`; 2026-12-31, the load of the run above, 20 times real time). Line running: 23 of 1082 writes at random moments lost (2.1 %), all of them written 2.0 to 3.4 ms after the start of a 5 ms cycle was seen; straight after the reads test 7 makes, 5 of 140 (3.6 %). Line stopped: 2 of 709 (0.3 %), and 0 of 709 on `TstRejEvery`, which the program does not write back.
  In real time, line stopped, 0 of 118; the running line was not measured in real time. The share of the statements (1 in 13) is therefore not the share of the writes. A lost write already read 0 right after it was written. The operator commands were not affected offline: line stop, emergency stop, run-out, machine hold, new reel, shift close and the resets, each at 400 random places of the cycle, none lost (L4; line start was not in that test). Test 7 made 20 such writes in its last ten runs (2026-12-27, two on 2026-12-30, one of them without a shipped log, 2026-12-31 and the six below) and lost two: at 3.6 % each, two or more losses have a chance of about 16 % (7 % at 2.1 %). So no other cause is needed for the two misses, though none is excluded.
- **Test 7 was changed after the first miss**: it writes the 5 again when the input is 0 and fewer than 5 bottles were rejected, at most three times, and prints the number of rejects and of writes. Run six more times on the same load, it passed each time with the first write (the same log).

## Test 9, stuck by a write of the test

Test 9 starts the line and runs it out. On 2026-12-31 the run-out stood still for good in one run: line step 7, FILLER Complete (17), CAPPER in Execute (6), LABELLER and PACKER Suspended (5), 7 bottles in the LABELLER, all buffers empty.
The machine did what its count told it. The home routine of the tests (`PkHome`) empties the plant model and then sets each machine's own count of bottles inside (`Inside`) to 0, until then with one write. The block reads its memory at the start of its call and writes it back at the end; a write in between is lost, and the CAPPER then waits for bottles that are gone.

- **The likely cause, checked on the simulated CPU afterwards** (`results/2026-12-31_7-inside-count.log`): with the CAPPER's `Inside` set 5 too high the line stops in the same states with the same 7 bottles, not ended after 600 s. Single writes of 0 into it at random moments, machine stopped, 20 times real time: **31 of 6357 lost (0.5 %)**. In the failed run itself `Inside` was not read.
- **Whoever runs the tests of an earlier version can meet it**, there `PkHome` writes once. It needs bottles left in FILLER, CAPPER or LABELLER from the test before. Run the test again.
- **Changed after the miss: the test, not the program.** `PkHome` now writes until the value stays and stops the test when it does not. The run after that passed 234 of 234.
- `FB_Machine` writes other counters back at its end the same way (`Labels`, `Cases`, `CaseFill`, `FillCnt`, `MissedCnt`, `RejRow`), so a client's write into them can be lost too (by reading).
- No page and no command of the program writes `Inside`. The same picture comes every time after `Plant.TstClear` alone ("Known fault" near the top).

## Changed on 2026-12-26

The blocks now read each pin and memory value once, check the copy and work with it, because a client can write in the middle
of a cycle. `python3 lessons.py` passes 13 of 13 offline; on the sources before, 11 of the first 12 fail (L10 is newer: "A client's write that was lost"): a write into the running hour of
the OEE (`HrIdx`) could stop the program, no number in an acting time left a machine standing in that state, a button pressed
at the wrong moment was lost, and the seconds per stop reason were 73 s short after a shift of 8 h (now summed in LReal). Two values were set only when a step started: a write into the number
of the machine being started left the line standing half started, one into the reason of a suspend left a machine suspended for good. The product in use (`"G".Prod`: rate, fill time, case size) is loaded
only at the start and in a changeover, so a write into it stayed until the next changeover; it is now kept three times (L8). Without such writes
the line makes the same bottles, rejects and OEE as before (L0). The writes in the middle of a cycle are
offline tests; the twelve tests above ran on the simulated CPU with these blocks.

## Not tested

- A real CPU, real drives and I/O, panel hardware: everything ran on PLCSIM Advanced with the plant model and the
  WinCC Unified PC runtime in a browser.
- Publishing the PackTags for a line-level MES over OPC UA (PackML companion specification) or MQTT: not built.
- A counter set in the style of the Weihenstephan Standards: not built.
- A long run with random faults beyond the 2 h of test 6.
- On the page: the Manual Jog button was not pressed; the line command buttons, product selection, Changeover and
  No order were not pressed on the page (only Hold and Unhold were, see "Operator pages").
