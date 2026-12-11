# Prompt for this example

The prompts a user with the public `tia-portal` skill installed would give to get this example or something like
it. They carry the same content the example was built to; they have **not yet been replayed** from scratch.

## Short

> With the TIA Portal skill, build a bottling line on a simulated S7-1500 in the spirit of OMAC PackML: FILLER,
> CAPPER, LABELLER and PACKER as four instances of ONE machine type with the 17-state PackML model, unit modes and
> PackTags, conveyors as buffers between them, suspend on starved / blocked, a V-profile speed trim, a line control
> with start, run-out, stop, emergency stop and changeover, OEE per machine and for the line, shifts with records.
> A plant model on the CPU that never loses a bottle, scripted tests with result files, and WinCC Unified pages.

## Full

> Using the TIA Portal skill (TIA Portal V21, PLCSIM Advanced, WinCC Unified), build a bottling line on a simulated
> S7-1500 in SCL and GRAPH, following OMAC PackML (ISA-TR88.00.02) and simplifying where you say so. Use the device
> library from the skill's examples (VSD motor, valve, analog) unchanged for the drives, conveyor drives and the
> filler's bowl valve and level.
>
> - Line: source -> C0 (200 bottles) -> FILLER -> C1 (300) -> CAPPER -> C2 (150) -> LABELLER with vision reject ->
>   C3 (300) -> PACKER (a case packer placeholder). Each conveyor is the infeed of the machine after it. Data in
>   `machines.json` (id, kind fill / cap / label / pack, infeed and outfeed buffer, speed factor, bottles inside
>   24 / 6 / 8 / 0, MTBF / MTTR in minutes 45/3, 60/2, 40/2, 30/3, reject probability 0.001 / 0.002 / 0.003 / 0,
>   random seed), `line.json` (buffers, reel size 3000, acting state times) and `products.json` (A 0.33 l, fill
>   2.8 s, 300 bottles/min, 24 per case; B 0.5 l, 4.0 s, 240, 24; C 1.0 l, 7.6 s, 150, 12). A new machine must be
>   one entry plus running your generators.
> - ONE machine type: the 17 PackML states with the standard's StateCurrent numbers; commands 1 Reset, 2 Start,
>   3 Stop, 4 Hold, 5 Unhold, 6 Suspend, 7 Unsuspend, 8 Abort, 9 Clear. Stop acts everywhere except Stopped,
>   Stopping, Aborting, Aborted, Clearing; Abort everywhere except Aborting and Aborted; otherwise Reset in Stopped
>   and Complete, Start in Idle, Hold and Suspend in Execute only, Unhold in Held, Unsuspend in Suspended, Clear in
>   Aborted. Acting states end on state-complete (Resetting 2 s, Starting 3 s, Completing 2 s, Holding 2 s,
>   Unholding 2 s, Suspending 1 s, Unsuspending 2 s, Stopping 3 s, Aborting 1 s, Clearing 2 s); Execute completes
>   only when a run-out is done. A command not allowed in the state is ignored, counted and logged as rejected.
> - Unit modes Production, Maintenance (alone, no suspend, at most 30 % of design speed, no OEE counts) and Manual
>   (hold-to-run jog), changed only in Stopped or Aborted. PackTags in the standard's style: Command (CntrlCmd,
>   UnitMode, ProductID, MachSpeed, change requests), Status (StateCurrent, UnitModeCurrent, CurMachSpeed,
>   MachSpeed, Starved / Blocked interlock bits), Admin (processed and defective counts per shift, lifetime totals,
>   first-out StopReason, MachDesignSpeed, eight alarm and eight warning slots). Stop reasons: 1 starved, 2 blocked,
>   10 short fill, 11 capper torque, 12 label out, 13 vision 5 in a row, 14 jam, 15 machine fault, 16 emergency
>   stop, 20 operator Hold, 30 changeover, 31 no order.
> - Kind parts: the FILLER has 24 valves, speed = 24 x 60 / (fill time + 2 s), no bottle no fill, short fills
>   rejected; CAPPER: 3 torque rejects in a row -> Hold; LABELLER: labels counted down from the reel, warning at
>   5 %, Hold when empty until "reel replaced", 5 vision rejects in a row -> Hold with an alarm; PACKER: good bottles
>   into cases. Jam: the infeed exit passes no bottle for 3 s while bottles wait -> Hold; a 10 s count check on each
>   infeed (off by more than 3 -> warning).
> - Plant model on the CPU, 100 ms cycle, integer bottle counts with a fractional carry; bottles from the source =
>   buffers + inside + rejects + packed at every cycle. Random faults from MTBF / MTTR (exponential, seeded), each
>   fault also injectable; jams, source cut, label reel running out.
> - Suspend: starved = infeed at most 2 bottles for 3 s, back above 10 %; blocked = outfeed above 95 % for 2 s,
>   back below 70 %. Speed V-profile: FILLER at line rate R, CAPPER 1.10 R, LABELLER 1.15 R, PACKER 1.20 R, source
>   1.20 R; downstream machines trim by their infeed (above 50 % their design speed, 20..50 % R, below 20 % 0.9 R),
>   the FILLER by its outfeed (below 80 % R, from 80 % 0.9 R); 5 % hysteresis, clamp 50..100 % of design. The source
>   runs below 80 % C0 fill and stops above 95 %.
> - Line control: start downstream to upstream (PACKER, LABELLER, CAPPER, FILLER, source), each once the one after
>   it is in Execute or Suspended-starved, 2 s apart; run-out (source off, each machine completes once its infeed is
>   empty and the one before it is Complete, then Stop); stop now; emergency stop = Abort to all. A line summary
>   state, line counts and line OEE at the labeller's output.
> - OEE per machine and line in Production only: A = run time / planned time (planned downtime: break, changeover,
>   no order), P = total / (run time x ideal rate, the machine's design speed, the line's R), Q = good / total,
>   per running hour and per shift; time per stop reason, mean time between stops. Shifts 06-14, 14-22, 22-06 with
>   a 30 min break; at shift change close a record, reset the counters, keep the last six records.
> - Changeover to the next product only from a stopped line: load speeds, fill time and case size, a 10 min format
>   change, restart; booked as planned downtime (reason 30).
>
> Test on fast time (`sim-speed 20`), FILLER alone first: every one of the 9 commands in every one of the 17 states
> against the table, then state-complete of each acting state; modes; starved with the fill count frozen. Then the
> line: blocked chain from a held PACKER (back in Execute within 120 s after Unhold), starved chain, conservation
> over 2 h with random faults, 4 and 5 vision rejects in a row, a jam on C2, line start order and run-out, OEE by
> hand (FILLER 60 min at 270 bottles/min, a 6 min fault, every 90th bottle rejected: A 0.900, P 0.900, Q 0.9889,
> OEE 0.801 within 0.005), shift roll-over at 14:00, changeover A -> C. One result file per test, no bottle lost in
> any of them. Then WinCC Unified pages: a line overview with the machines as blocks coloured by PackML state,
> moving flow marks on the conveyors, buffer fill bars, line control; ONE machine view shared by all machines with
> the PackML state diagram drawn, commands enabled only where the table allows, mode, counts, alarms and kind data;
> an OEE page with bars, a stop-reason Pareto and good bottles per hour against target; a shift report; alarms.
> Stretch: publish the PackTags over OPC UA or MQTT, and a counter set in the style of the Weihenstephan Standards.

## Added by hand

Skill version: the `tia-portal` skill of this repository as of 2026-12-11, TIA Portal V21, PLCSIM Advanced, WinCC
Unified PC runtime. Not in the prompts and decided during the build: 5 short fills in a row hold the filler
(reason 10); the break as its own reason 32; drive ramps 50 %/s up, 100 %/s down; "drive stopped" as speed below
2 %; a model technician that resets faulted drives and replaces label reels; the changeover only from an already
stopped line; the shared machine view as items on the Line screen rather than a faceplate. The stretch goals were
not built (README, deviations).
