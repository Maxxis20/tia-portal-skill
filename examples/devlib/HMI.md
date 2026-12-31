# Operator screens of the demo plant T01 (WinCC Unified, MTP1000 1280 x 800)

Status 2026-12-10 (evening): **built and run on the machine** with the final library build (simulated CPU, WinCC
Unified PC runtime in the browser): 551 items per overview screen (with the stage 5 views), 0 findings, panel compile 0 errors.
Built again on 2026-12-31 with the present library 1.3: 552 items per screen, 0 findings, compile 0 errors. New on the page, both seen: the view of a measurement
lists `LIC01 PvAlt = LT01.Sim`, and the tracking of LIC01 reads `not XV01.Out`, as the program has it.

## Seen on the page (shots in `shots/`, all of this build; the nine overview shots retaken after the pump
symbols were turned to point along the flow, the two alarm page shots are the earlier ones)

The pump change on the machine: both overview screens were built again from the generator with the symbols turned;
the square box and the hand icon switched off were then set on the four pump items by a short Openness command with
the same values the generator now writes (`hmi_ov1.ps1` / `hmi_ov2.ps1`), not by a second full build.

| shot | what it shows |
|---|---|
| `ov1_letters.png` | style 1, one state with the letters: P01 in Local and Sim (`L`, `S`, symbol blue = simulated) with maintenance due (`MNT`), P02 and XV01 in Man (`M`), LIC01 in Cas while tracking (`C`, `T`, bubble `Track`); the alarm strip with one time column and the text wide, nothing cut |
| `ov1_P01_view_unacked.png`, `ov1_P01_view_acked.png` | **one acknowledgement, view -> list**: P01's maintenance alarm `Incoming`; `Acknowledge` in P01's view (`OpAck`): the strip shows `Incoming/Acknowledged` (the block's `AckCtl` rose, the alarm's control tag); the flashing square is gone, the steady yellow square (alarm still active, low priority) stays |
| `alarms_P02_unacked.png`, `alarms_P02_acked.png` | **one acknowledgement, list -> block**: a new P02 fault `Incoming` on the Alarms screen; acknowledged in the list: P02's Status bit 6 cleared in the CPU (74 -> 10, `AckIn` back to 0), the row `Incoming/Acknowledged` |
| `ov2_letters_P02_fault.png` | style 2, the same letters in colour (`L` grey, `S` blue, `MNT` and `M` yellow, `C` `T` grey); P02's view: `FAULT: no feedback after start` and `Fault: no feedback after start (code 1)`, Man |
| `ov2_LT01_bad.png` | style 2, LT01 wire break: bubble `BAD` red, LT01's view `BAD: value held`, `quality: BAD`, LIC01 tracking (XV01 closed), three alarms in the strip with their state |
| `ov1_LIC01_trend.png` | style 1, LIC01's trend tab after the plant start with the set value ramping to 45 %: PV near black, SP grey, output blue (no alarm colours), four time labels readable; the deviation alarm in the strip |
| `ov1_P03_vsd_speed.png` | stage 5: P03 (`LibMotorVsd`) simulated in Man, its Speed tab: set value, reference and actual 60 %, drive ready; `+5` there wrote `P03.OpSpd` 65 (reference 65, P01 untouched) |
| `ov1_FCV01_vpos.png` | stage 5: FCV01 (`LibValvePos`), opened by its symbol: `OPEN 80 %`, Auto, reference = position = Auto request 79.5 % |
| `ov1_FQ01_total.png` | stage 5: FQ01 (`LibTotal`): day total and grand total in litres, flow 4.67 l/s, pulses; `Day total to 0` there set `FQ01.TotalDay` to 0 (24.9 l a few seconds later), the grand total kept |

Also seen: a tap on a device opens its view and writes only to that device (P01, P02, LT01, LIC01 in turn); the
LT01 / LIC01 bubbles open their view; the flashing square takes its priority's colour (yellow for P01's maintenance,
red for P02's fault).


**Not looked at on the page** (by name): XV01's view with an interlock and its tabs (interlocks, alarms / limits,
maintenance), LT01's limits / maintenance tabs (the limits tab was seen in an earlier build), LIC01's operation,
interlocks, limits and maintenance tabs, P01's interlock tab in this build (seen in the earlier build with the
first-out), a valve travelling, two operator stations at the same time (simulated locally only, see below), the
grid overview of `--overview grid` (generator only).

**Open:** the trend's first or last time label is cut when a tick falls on the plot's edge (Unified's own axis; a
shorter format `{t}` printed raw numbers, so `{T}` stays).

`make_hmi.py` reads `devices.json` and the pins of the four types from `src/1*_Lib*.scl` and writes the commands
below. Each file is one command for the TIA host (it needs `$hmi`: after `tia.sh hmi`, or `TiaVars` after
`TiaOpen`). The panel needs `tia.sh hmi` and the hand step for encrypted transfer first (the skill's SKILL.md, "By hand"). Run them in
this order:

```sh
python3 make_hmi.py                       # writes the files, checks them, runs the node checks
tia.sh run - 900 < hmi_tags.ps1
tia.sh run - 900 < hmi_alarms.ps1
tia.sh run - 900 < hmi_ov1.ps1            # makes 'Ov1_HP' anew: always follow it with its two view parts
tia.sh run - 900 < hmi_ov1_views1.ps1
tia.sh run - 900 < hmi_ov1_views2.ps1
tia.sh run - 900 < hmi_ov1_views3.ps1
tia.sh run - 900 < hmi_ov1_views4.ps1
tia.sh run - 900 < hmi_ov2.ps1            # makes 'Ov2_Trad' anew: always follow it with its two view parts
tia.sh run - 900 < hmi_ov2_views1.ps1
tia.sh run - 900 < hmi_ov2_views2.ps1
tia.sh run - 900 < hmi_ov2_views3.ps1
tia.sh run - 900 < hmi_ov2_views4.ps1
tia.sh run 'TiaCompile $hdev; $proj.Save()'
tia.sh hmi-start
```

Every screen file prints `items N, findings N, seconds`. A line `NOT SET (n): ...` lists the properties and symbol
parameters that are not proven and that the machine refused (see "Not proven"); the rest of the file still runs.

## Calling make_hmi.py from another task (batch mixer, pump station)

The view, tag and alarm parts take any `devices.json`; only the overview drawing is the T01 tank. Another task runs:

```sh
python3 <this folder>/make_hmi.py --devices <task>/devices.json --src <task>/src --out <task>/hmi --title 'Batch mixer'
```

- `--devices`: the task's device list (same form as here: `tag`, `type`, `desc`, `role` `device`, `bind`, `par`,
  `ilk_text`; types `LibMotor`, `LibValve`, `LibAnalog`, `LibPid`). Devices of other types get no view.
- `--src`: the folder with the library sources the task copied (the pins are read from there).
- `--out`: where the `hmi_*.ps1` files go; they run in the order of the list above.
- With `--devices` the overview is `grid` (or `--overview grid`): one row per device (tag button that opens the
  shared view, description, state lamp, value, letter markers, alarm square), the view panel on the right and the
  alarm strip, in both styles. The task's own plant drawing goes into the free area left of the view panel, by its
  own function beside `grid_overview` (and the `OVERVIEW` table), or by hand-placed items in a later script.
- Up to 18 devices fit the grid; the T01-specific node checks are skipped there (the generator's own checks, texts
  fit and do not overlap, still run).
- Proven: the generator for this `devices.json` with `--overview grid` (all checks pass, preview picture). Not yet
  built on the machine with another task's devices.


| file | what | items |
|---|---|---|
| `hmi_tags.ps1` | HMI tags `<TAG>_<member>` on `"<TAG>".<member>` for every device of `devices.json`, members by type (`MEMBERS`: motor 42, valve 23, analog 34, PID 32), `T01_*` (LevelPct Level Qin Qout FcvPos SupplyOk LSHH01Ok), `Demo_PlantRun` | 181 tags |
| `hmi_alarms.ps1` | discrete alarms per device from `devices.json`, text `"<TAG> <desc>: <alarm>"`; screen `Alarms` (alarm control, buttons to both styles) | 14 alarms, 5 items |
| `hmi_ov1.ps1` | `Ov1_HP` part 1: overview of T01 in style 1, alarm strip, the two hidden selectors. Sets the start screen | 117 |
| `hmi_ov1_views1.ps1` | `Ov1_HP` part 2: motor view (style 1), valve view (neutral) | 116 |
| `hmi_ov1_views2.ps1` | `Ov1_HP` part 3: analog and PID views (neutral) with one trend control per instance; the `Loaded` timer | 141 |
| `hmi_ov2*.ps1` | the same for `Ov2_Trad` (style 2; its motor view in style 2) | 117 / 116 / 141 |

Each screen: 374 items. Pictures of the static layout with the longest sample texts:
`python3 make_hmi.py --preview <dir>` writes `ov1.png`, `ov2.png` and one picture per view and tab.

**Adding a device** = an entry in `devices.json` (role `device`), `python3 make_src.py`, `python3 make_hmi.py`, then
all files again. Tags, alarms, the device list of the views and the trends follow the file. The overview drawing has
places for P01, P02, XV01, LT01 and LIC01 (FCV01 belongs to LIC01); a device without a place gets a tag button at the
bottom of the overview that opens its view (checked with a copy that had P03 and TT01 added).

## The overview (one function, two styles)

`overview(plant, st)` draws both screens from the style table `STYLES`; the motor view (`view_motor`) too.

- **Left (x < 756):** feed supply, P01 and P02 one above the other (ISA `PumpSymbol`, circle with triangle, turned 90 degrees
  clockwise so the triangle points along the flow; a square box keeps it round, its own hand icon is off because it
  would lie on its side: manual is the letter M) with the
  collector to the tank top; tank T01 (rectangle with `ShowFillLevel`, `FillLevel` bound to `LT01_Pv`, value in
  26 px, model level in m, `LSHH01` red when the switch is not healthy); outlet with XV01 and FCV01 (ISA
  `ValveSymbol`, bow-tie with actuator) to the drain; LT01 and LIC01 bubbles (circles, PV inside, LIC01 with its mode
  inside and PV / SP / Out beside it) with signal lines. Flow marks along the inlet are visible only while
  `T01.Qin > 0.05`, along the outlet only while `T01.Qout > 0.05`; the flows in l/s beside them.
- **Each device:** a tag button (tap = select; the symbol's own tap does the same), the symbol coloured by `Status`,
  the letter markers from `Status` (only the letters the type has, because the bits differ per type:
  motor M 3, L 4, I 2, S 5, MNT 7; valve M 3, I 2, S 5; analog S 5; PID M 3, C 9, T 8), and an alarm square: colour by
  the highest active alarm (red high, amber medium, yellow low), visible while one is active; over it a second square
  flashing red (`FlashingDynamization`, Always) visible while `Status` bit 6 (unacknowledged) is set.
- **Plant run** (`Demo.PlantRun`) and **Feed supply** (`T01.SupplyOk`) are toggle buttons with a lamp and a text.
- **Alarm strip:** an alarm control across the bottom (1264 x 108). Header: style switch button (to the other
  screen) and `Alarms`.

| | style 1, high performance (ISA-101) | style 2, traditional |
|---|---|---|
| page, equipment | grey `#D5D9DD`, equipment dark grey | blue-grey, blue pipes, blue liquid |
| running / open | dark grey fill | green |
| stopped / closed | light fill (looks as outline) | grey |
| travelling (valve) | mid grey (a half fill is not possible on the library symbol) | light green |
| fault / interlocked | red / no colour (letter I) | red / orange |
| manual, simulated | letter M; blue | yellow letter M; blue |
| markers | neutral boxes | coloured boxes (M yellow, I orange, S blue, MNT yellow) |

## The shared device views (route B, per station)

Planned first: one faceplate type per device type, drawn by hand (route A). Built instead: route B below; the alarm
classes and letter markers of the plan are as built (sections "Alarms" and "The overview").

Route A (one faceplate type per type) is out: the content of a Unified faceplate type can neither be created nor
exported by Openness in V21 (the skill's `reference/findings.md`, WinCC Unified). Route B is the proven confroom pattern.

- **One view per type** on each overview screen (`vm_*` motor, `vv_*` valve, `va_*` analog, `vp_*` PID), all
  hidden at the start, at the right of the overview (760, 64, 512 x 612). The overview does not reach into that
  panel (the generator checks it), so no blocking rectangle is needed: the view only covers the legend.
- **Selection:** a tap writes `Screen.Items('dv_tab').Left = 1; Screen.Items('dv_sel').Left = <index>`. `dv_sel` and
  `dv_tab` are hidden 1 x 1 rectangles; the index runs over the devices of `devices.json` in file order
  (`LT01 P01 XV01 LIC01 P02`). They are properties of this client's own screen, so **each station selects for
  itself**; no PLC or HMI tag holds a selection.
- **The `Loaded` timer** (500 ms) reads both, shows the view of the selected device's type and the items of the
  selected tab (`VI` lists the items per type and tab), and fills them from `Tags(<tag> + '_<member>')`, writing a
  property only when it changed. Only the selected tab is read (about 15 to 30 tags each time).
- **Every button reads the selection when it is pressed:**
  `let k = Screen.Items('dv_sel').Left; let p = D[k - 1]; if(!p){ return; } p += '_'; Tags(p + 'OpStart').Write(true);`
  A button that writes a pin wired in the call (`devices.json` `bind`) does nothing for that device (none today).
- **Header:** tag and `desc`, state text (`FAULT: <cause from FaultCode>`, `TRIPPED`, `RUNNING`, `STOPPED, start
  blocked`, `TRAVELLING`, `BAD: value held`, `FORCED (bad PV)` ...), the active marker letters, Close.
- **Tabs:**
  - **Operation:** mode buttons (motor Off / Man / Auto, valve Man / Auto, PID Man / Auto / Cas; the selected one
    dark), Start / Stop or Open / Close pulses, set value `OpSp` and output `OpOut` by -/+ buttons (limits read at
    the press: `SpLo`..`SpHi`, 0..100 %), fault with its code text, start-limit line, Reset, Acknowledge (`OpAck`).
  - **Interlocks:** motor: 4 safety, 4 process, 4 permissive rows; valve: 4 rows. Each row is `[ok]` / `[TRIP]` /
    `[ACTING]` / `[MISSING]` with the `ilk_text` of `devices.json` (else the binding), `<< FIRST OUT` on the
    `FirstOut` one, `[--] not used` for a pin that is not wired. Analog: the bindings of other devices that read it
    (`LIC01 Pv = LT01.Pv (now 50.0)`), taken from `devices.json`. Behind a `not` the line names both sides: `P01 PrcIlk1 = not LT01.HH: LT01 level high high (signal 1, input 0: blocks)`
    (since 2026-12-31; before, it said `(now 1)`, the value of the signal, which read the wrong way round. Checked against the mock, not yet looked at on a panel). A control for an input that the program writes itself is left out, the value stays with "set by the program"; here there is none, see [batchmixer](../batchmixer/README.md). PID: tracking, bad PV and
    forcing, where PV comes from.
  - **Alarms / limits:** alarm states with their class; motor feedback times and start limit; valve travel time and
    fail position; analog HH / H / L / LL, hysteresis, the two delays, suppression on / off; PID deviation limit and
    delay, set value and output limits, ramp; Acknowledge.
  - **Maintenance:** motor running hours and starts (total, since service), service interval, Service done
    (`OpSvcDone`), `Next start in n s` from `StartInh` / `StartWait`, simulation on / off; valve limit switches and
    simulation; analog raw mA, scaling, filter, hold / substitute, simulation with its value; PID Kp, Ti, Td, action,
    integral part, safe output.
  - **Trend** (analog, PID): one trend control per instance (`vt_LT01`: Pv; `vt_LIC01`: Sp, Out, Pv), 10 min, bare
    chart as in confroom (tool bar, legend, status bar off, no ruler, `WindowFlags None`, y axis fixed 0..100, `{F1}`,
    time `{T}`), the selected one moved in by the timer, the others parked at `Left = 1300` (they keep recording;
    a hidden trend control records nothing). A view-coloured strip `tr_cov` covers the 'Selected Trend' box.
- The motor view is drawn in the screen's style (style 1 on `Ov1_HP`, style 2 on `Ov2_Trad`), the valve, analog and
  PID views in one neutral style on both.

## Alarms

| class | bits (per device of the type) |
|---|---|
| Alarm (high) | motor `Fault` (text "fault (cause in the faceplate)": the view shows the `FaultCode` text), `Tripped`; valve `Fault`; analog `AlmHH`, `AlmLL`, `AlmBad` |
| Warning (medium) | analog `AlmH`, `AlmL`; PID `AlmDev`, `Forced` |
| Warning (low, maintenance) | motor `MaintDue`: **mapped to Warning** because only `Alarm` and `Warning` are proven (confroom). A third class for maintenance would be `AlarmClass = '<name>'` if the panel has one; the script falls back to `Alarm` on an unknown class |

Acknowledging on the HMI is separate from the block's `OpAck` (the view's Acknowledge button); they are not linked.

## Proven in the skill or seen on the confroom page

`HmiTag`, `HmiItem` (text, rectangle, circle, line, button, trend and alarm control), `HmiBind` of `FillLevel`,
script dynamizations of `Text`, `BackColor`, `ForeColor`, `ColorSymbol` (on `PumpSymbol`), `Tapped` on a button and on
a library symbol, `ChangeScreen`, discrete alarms with the classes Alarm and Warning, `FlashingDynamization` Always,
the screen's `Loaded` timer, and from a script: `Tags(<name built at runtime>)`, reading `Screen.Items(..).Left` and
writing `Left`, `Visible`, `Text`, `BackColor`, `ForeColor` (confroom room view, per station, seen on the page),
`Visible = $false` set at engineering, the bare trend control parked outside the screen.

## Not proven (used here, not yet seen on the machine)

- **`ValveSymbol`:** only named in SKILL.md (`ActuatorType '6'`, `SymbolOrientation`). That it takes `ColorSymbol`
  and `ShowBackground` like `PumpSymbol` is assumed; both are set through `JsOpt` / `WOpt`, so a refusal lands in
  `NOT SET` and the valve stays in its default colour. `ActuatorType '6'` (motor actuator) is used for XV01 and
  FCV01; a solenoid or diaphragm value would be better (`HmiWidgets ValveSymbol` lists the enum).
- **Where the pipe meets a symbol:** pipes are drawn at `Top + 21` of a 72 x 60 symbol (the symbol fills about 0.7
  of the item, with the icon row below). Check in the screenshot and shift if needed.
- **`PumpSymbol` with `ShowIconAlarm '3'` etc.:** copied from SKILL.md; the meaning of '3' is not documented there.
- **Script dynamization of `Visible`** (markers, alarm squares, flow marks): `Visible` by tag is proven, by script it
  is not. The flashing square has a `FlashingDynamization` on `BackColor` and a script on `Visible` (the skill's pattern
  binds `Visible` to a tag).
- **`Status` (Word) as an HMI tag:** `Read()` is assumed to return a number, so `(s & 64) != 0` works.
- **`HmiCircle` `BorderColor` / `BorderWidth`** (bubbles, lamps): set through `Opt`; a refusal lands in `NOT SET`.
- **Trend:** `TimeRangeFactor = 10` taken as 10 minutes (confroom: 30 = 30 min); three pens in one control.
- **Alarm control 108 px high:** assumed to show about three lines; no line property is set.
- `$scr.ScreenItems | ... .Delete()` and `$scr.EventHandlers | .Delete()`: only when a view part runs a second time on
  its own; after part 1 the screen is new.
- **Writes to block inputs from the HMI:** `OpMode`, set values and limits are inputs not wired in the call, so a
  write holds; the pulses (`OpStart` ...) are cleared by the block. The interlock pins are read back as the value
  passed in the last call (a pin not wired shows its start value TRUE).
- `MaxStarts` -/+ keeps 1..32 (0 = no limit is set in `devices.json`, not on the view).
- Time: 374 items per screen in three commands of at most 141 items (0.2 to 0.9 s each); 181 tags.

## Checked locally (no machine)

- `make_hmi.py` checks every file: every text (with the longest text its script can write, Arial at the px size
  plus 6 %) fits its box and its box is at least font + 4 px high; no two texts, buttons or symbols overlap where both
  can be visible at once (the views overlap each other and the legend, the tabs of one view each other); every item
  is inside its screen; every text at least 11 px; the overview stays out of the view panel; ASCII only; the pins in
  `MEMBERS` exist in the sources; every tag an overview script reads is generated.
- **node** (run by `make_hmi.py`): all 404 scripts parse (`new Function`); every overview dynamization runs against
  a mock of all 181 tags (start values from `devices.json` and the sources) and returns a value; then per screen two
  mock stations with one shared tag store run the generated `Loaded` script and the generated buttons: A selects P01
  and sees only the motor view, B selects LIC01 and sees only the PID view; A's Start writes `P01_OpStart` only; B's
  `+1` writes `LIC01_OpSp` 51; A selects P02 and its Man writes `P02_OpMode` only; the interlock tab shows
  `PrcIlk1` with its text and `<< FIRST OUT`, `SafIlk2` as not used; `Next start in 13 s` from `StartWait` 12.3;
  B's trend tab moves `vt_LIC01` in for B only; B on LT01: `LimHH` +1, suppression on, the used-by rows; A on XV01:
  Man and Open; Close hides the view; `Status` 64 + 8 makes P01's flashing square and M marker visible. 206 checks,
  0 failed. A misspelt tag or item name throws in the mock (it found a shadowed variable in one script).

## The stage 5 types (views added 2026-12-10 evening)

- **`LibMotorVsd` (`P03`)**: the motor view (same tabs, modes, start / stop, faults with code 5 `drive fault`,
  interlocks, start limit, counters) plus a **Speed** tab: set value, reference and actual speed, the Auto request
  and drive ready, operator speed, lowest / highest speed and both ramps with -/+ steps.
- **`LibValvePos` (`FCV01`)**: state (open with its %, travelling, closed, fault), Man / Auto, reference, position
  and Auto request, manual position -/+, the tracking hint (`Track`), the fault, interlocks with first-out,
  deviation limit / time and rate limit, the fail position, simulation. The FCV01 symbol on the drawing now opens
  this view (it opened LIC01 before); LIC01 opens from its bubble and tag.
- **`LibTotal` (`FQ01`)**: day total (large), grand total, flow in effect and pulses, `Day total to 0` (`OpReset`),
  acknowledge, the bad-flow warning, cutoff and units per pulse, `ParLim`, simulation.
- P03 and FQ01 have no place on the drawing: a tag button each under the tank (the generic rule for a device
  without a drawing). Alarms: P03 as a motor (fault, trip, maintenance), FCV01 fault (Alarm), FQ01 bad flow
  (Warning); all with the one acknowledgement (`AckIn` / `AckCtl`).
- The screens now have four view parts each (`hmi_ov1_views1..4.ps1`, `hmi_ov2_views1..4.ps1`): run them all
  after part 1.

## Open questions

- Per-device alarm filter in the view: the view shows the device's alarm bits as texts; the alarm strip and
  `Alarms` show all.
- The timer reads the selected device's tags every 500 ms (one tab only). A tag set (`HMIRuntime.Tags.CreateTagSet`)
  may be lighter on a Comfort Panel.
- `hmi_ov<n>_views2.ps1` writes the `Loaded` script for all views of its screen: rerun the view parts in order.
