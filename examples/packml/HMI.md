# Operator screens of the bottling line (WinCC Unified, MTP1000 1280 x 800)

Status: generated, checked locally (layout, tag paths, scripts in a mock runtime), built on the panel and looked at
in the running page (WinCC Unified PC runtime in the browser).

## How the pages are made

`make_hmi.py` reads `machines.json`, `line.json`, `products.json` and the program sources and writes `hmi/*.ps1`.
Each file is one command for the TIA host and needs the HMI device (`tia.sh hmi`) first. Every screen file deletes
and rebuilds its screen and prints `items N, findings M`; a line `NOT SET (n): ...` lists properties or events the
machine refused (the rest of the file still runs). Run them in this order:

```sh
python3 make_hmi.py                       # writes hmi/, checks it, runs the node checks
tia.sh run - 900 < hmi/hmi_tags1.ps1      # HMI tags (522), in two files
tia.sh run - 900 < hmi/hmi_tags2.ps1
tia.sh run - 900 < hmi/hmi_alarm_defs.ps1 # discrete alarms; needs the members of "Alarms" below
tia.sh run - 900 < hmi/hmi_line.ps1       # screen 'Line' anew: ALWAYS follow it with the next file
tia.sh run - 900 < hmi/hmi_line_view.ps1  # the shared machine view and the Loaded timers of 'Line'
tia.sh run - 900 < hmi/hmi_oee.ps1
tia.sh run - 900 < hmi/hmi_shift.ps1
tia.sh run - 900 < hmi/hmi_alarms.ps1     # alarm list; start screen 'Line', compile, save
tia.sh hmi-start
```

A new machine is one entry in `machines.json` (and its conveyor in `line.json`): the generator draws one more block
and conveyor, adds its tags, its alarms, its column in the shift records and its button on the OEE screen.

The checks before writing: every HMI tag resolves to a member of `src/*.scl` (data blocks, FB interfaces, user
types, arrays with their bounds); item names unique per screen; every item inside the screen, its card or the view
panel, and no item half under the view panel; texts fit their box (Arial metrics); no two texts, buttons or fields
overlap; no diagram line runs through a state box; ASCII only. Then node runs every Loaded script against a mock of
all tags: each machine selected in each of the 17 states, the box of that state lit in the state colour, each
command button coloured and acting exactly as the sequence allows (it writes `CntrlCmd`, then `CmdChangeRequest`,
or nothing), the mode buttons only in Stopped or Aborted, every other button once.

## Colour convention (this example's, not the standard's)

| PackML state | colour |
|---|---|
| Execute | green |
| Idle, Complete (and Completing) | light blue |
| Suspending, Suspended, Unsuspending | yellow, with `starved` or `blocked` from the PackTags interlock bits |
| Holding, Held, Unholding | orange |
| Stopped, Stopping, Resetting, Starting | grey |
| Aborting, Aborted, Clearing | red |

Acting states (those with a state-complete transition in `Seq_PackML`) get a slow pulsing outline: a dark frame
behind the block, shown one second, hidden one second, by the screen timer. Execute is left out: it is the steady
producing state, and a pulse there would pulse the whole running line. Completing is not named in the convention;
it takes the colour of Complete.

## The shared machine view (one view for all machines)

WinCC Unified gives no tag prefix to a screen window, and a faceplate type cannot be written by Openness. So the
machine view is ordinary items (`mv_*`) on the Line screen, drawn once, hidden at the start, covering exactly the
lower area of the screen; the line picture above it stays visible. A tap on a machine block writes its index into
the `Left` of a hidden item `msel`. The screen's Loaded timer (500 ms) reads that index, shows the view, hides the
line control under it, and fills every view item from `Tags(<machine> + '_' + <member>)`. Every button reads the
selection at the press, so it acts on the machine shown. The selection is per operator station.

## What each screen shows

- **Line**: source, the conveyors with moving flow marks (speed from the conveyor drive feedback, still at 0), buffer
  count and fill bar, the machines as blocks in the state colour (name, mode, state, starved / blocked, speed and set
  value, processed and defective counts, stop reason), the cases packed. Line control: line state, sequence and
  changeover step, line OEE with A, P, Q, good and total, product in use, buttons Start, Run out, Stop, Emergency
  stop, Reset, next product A / B / C, Changeover, No order. Apart and labelled: the simulation inputs (drive fault
  per machine, jam per conveyor, random faults, auto repair, source cut).
- **Machine view**: the PackML state diagram drawn (17 boxes laid out like the standard's figure, lines between
  neighbours, the current state lit); the nine commands enabled only where the sequence has a transition for them
  (greyed and without action elsewhere; the table is read from `src/32_Seq_PackML.graph`); unit mode Production /
  Maintenance / Manual (taken in Stopped or Aborted only) with a hold-to-run Jog in Manual; time in state, stop
  reason, speed, set value, design speed, the operator speed limit (input), counts of the shift and lifetime, the
  first alarm and warning slots (id and message), rejected commands with the last one; by kind: filler fill count,
  missed pockets, bowl level; labeller labels left and a "Reel replaced" button; packer cases and the open case.
- **OEE**: A, P, Q and OEE of the shift as bars per machine and for the line, the running hour's OEE beside; the
  stop-reason Pareto of the selected machine or the line (seconds per reason, sorted in the screen script); good
  bottles per hour of the shift (8 bars) against the target line rate x 60 (red line), the running hour green. A note:
  the machines after the filler are faster by design (V-profile), so their performance P reads lower.
- **Shift**: clock, shift number and hours, break, a button to close the shift now; this shift's processed, good,
  defective, OEE with A, P, Q and top reason per machine and line; the last six shift records (newest first) with
  line totals, line OEE, each machine's OEE and the line's three largest stop reasons with seconds.
- **Alarms**: the alarm list (one time column, class, text, state).

## Alarms: one Bool per alarm

The program keeps its alarms as PackTags slots (`PT.Admin.Alarm[0..7]`, `Warning[0..7]`, an id per slot); a WinCC
discrete alarm needs one Bool per alarm. `FB_Machine` therefore also keeps `AlmOn : Array[10..16] of Bool` and
`WarnOn : Array[101..102] of Bool`, TRUE while a slot holds that id; `hmi_alarm_defs.ps1` makes one discrete alarm
per member.

Per machine: its kind's hold reasons (filler 10, capper 11, labeller 12 and 13), 14 jam, 15 machine fault, 16
emergency stop (class Alarm); 101 label reel low (labeller), 102 count mismatch (class Warning); texts from `FB_Machine`.

## Seen on the running page, and not

- Seen: the state colours, the shared view opened by a tap on a machine, the state diagram with the current state
  lit, command buttons enabled by state (Hold and Unhold pressed: the command arrived at the CPU, so the two
  writes `CntrlCmd`, then `CmdChangeRequest` come in that order), a rectangle's `FillLevel` and `Width` set from a
  screen script (OEE bars, Pareto, hour bars), the alarm list with alarms and a warning.
- Not pressed: the Jog button (its events `Down` and `Up` were accepted when the screen was built; closing the
  view writes Jog FALSE as well), the line, changeover and simulation buttons, the operator speed limit field.
