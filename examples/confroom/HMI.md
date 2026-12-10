# Operator screens of the conference room floor (WinCC Unified, MTP1000 1280 x 800)

`make_hmi.py` reads `rooms.json` and writes the commands below. Each file is one self-contained command for the
TIA host (it needs `$hmi`: after `tia.sh hmi`, or `TiaVars` after `TiaOpen`). Run them in this order:

```sh
python3 make_hmi.py                 # mode B (default); --only CR103 for the one-room floor of make_src.py --only CR103
tia.sh run - 900 < hmi_tags.ps1
tia.sh run - 900 < hmi_alarms.ps1
tia.sh run - 900 < hmi_floor.ps1          # makes 'Floor' anew: always follow it with the next two
tia.sh run - 900 < hmi_floor_rooms.ps1
tia.sh run - 900 < hmi_room.ps1
tia.sh run 'TiaCompile $hdev; $proj.Save()'
```

Every screen file prints `items N, findings N, seconds`. Each part stays well under 200 items, so it fits in one
command at 0.2 to 0.9 s per item.

| file | what | items (8 rooms) | items (`--only CR103`) |
|---|---|---|---|
| `hmi_tags.ps1` | HMI tags `<room>_<member>` on `"<room>".<member>` (50 members a room), `Floor_*` (incl. `T/CO2/RH_Valid`, `Duct_K`), `Sched_*`, `PReset_*`, `AHU_*` (TE2 PE1 UNIT_RUN UNIT_ST SP_PE1_ACT), `Seq_*` (`"Seq_Floor_DB"`: S_NO, ERR_FLT, AhuReq, ResetRel, RoomsRel, `<Step>.T`) | 453 tags | 103 tags |
| `hmi_alarms.ps1` | 7 discrete alarms per room on the `Alm_*` bits, text `"<room> <label>: <alarm>"` (CO2, temperature, condensation: class Warning; the rest: Alarm); screen `Alarms` (alarm control, back button) | 56 alarms, 4 items | 7 alarms |
| `hmi_floor.ps1` | `Floor` part 1: header (schedule, clock, AHU01 state, outdoor model +-5, Alarms, AHU01 = screen `Overview` of the ahu01 example), card, corridors, core, lounge, main duct and its air marks. Sets the start screen | 99 | 99 |
| `hmi_floor_rooms.ps1` | `Floor` part 2: per room the fill, border, name button, texts, 3 bars, branch with diffuser, damper blade, 2 air marks. The `Loaded` timer moves the air marks | 121 | 15 |
| `hmi_room.ps1` | mode B: `Floor` part 3, the ONE room view (an overlay over the plan, 74 items + 8 trend controls). It replaces the `Loaded` script with one timer for the air marks plus the room view | 82 | 74 |

`Floor` total: 302 items. Preview pictures of the static layout with the longest sample texts:
`python3 make_hmi.py --preview <dir>` writes `floor.png`, `floor_room.png` (B) and `room_A.png` (A).

## What the floor shows

- **Room fill by temperature band:** blue below the heating set value, green comfortable, orange above the cooling
  set value. Grey means the temperature sensor is faulted.
- **Border:** red 4 px while an alarm is active, green 4 px while the mode is occupied.
- **Name button:** amber while the mode is forced, light green while a person is present (PIR held). A tap
  opens the room.
- **Texts:** `21.6 °C`, `612 ppm  41 %RH`, `occupied  96 l/s [damper %]`. An amber line lists forced mode,
  interlock, dew guard and manual valve. A red line shows `ALARM (n)` and rogue zone.
- **Faulted sensors:** a faulted value is replaced by `T fault` / `CO2 fault` / `RH fault`. It is never shown as
  a number. A flat line is a maintenance warning, not a fault: the value stays and the amber line says `flat T`
  (or CO2 / RH).
- **Bars:** heating valve, cooling valve, and airflow as a share of the room's own `Q_Max`.
- **Animation:** air marks run along the main duct while `AHU.UNIT_RUN` is true, and along a room's branch while
  the room's `Flow > 1`. Each branch has its VAV damper blade: across the duct = shut, along it = open (the angle is
  `Damper * 0.9`), green above 5 %.
- **Card:**
  - avg / min / max of temperature, CO2 and RH with `(7 of 8)` (faulted values left out). `no value` shows when
    `Floor.<q>_Valid` is false (no valid room).
  - Occupied rooms, rooms in alarm, overrides, and `AFTER HOURS: AHU runs ...` / `... run-on n min`.
  - `ROGUE: CR10x <label>, not in reset`.
  - Airflow measured and set, supply air from AHU01 with fan state, the duct pressure set by the reset, PE1, the
    last reset step (respond / trim / hold / frozen), the most open damper and its room, `Floor.Duct_K`.
  - **Start / stop sequence (GRAPH `Seq_Floor`):** `step k <name>  m:ss` (S_NO and `<Step>.T`), `waits for: ...`
    (a fixed text per step), the outputs, or `SEQUENCE FAULT` on ERR_FLT.
  - Legend.
- **Text sizes:** at least 11 px, dark text (`#22313F` / `#3E4C59`) on white or the light fills. Font sizes
  are px: on the AHU01 runtime page, "AHU01" at size 22 is about 70 px wide.

## The ONE room view, and the per-station selection

**Mode B (default, `--prefix-mode B`)**, per operator station.
- The room view is part of the `Floor` screen: 73 items named `pw_*` and one trend control per room, all hidden at
  the start. The first of them, `pw_block`, is a filled rectangle over the whole page below the header. It is shown
  with the view, so no tap reaches a room's name button under the view (the header stays usable).
- Valves: each has its position, a bar, and Auto / 0 % / 100 % buttons. These write `<room>_HV_Man` /
  `<room>_CV_Man` (-1 = auto), and the selected button is dark. Next to them, `INTERLOCK` lights red while
  `Ilk_Act` is true.
- A room's name button runs `Screen.Items('pw_sel').Left = <index>`. `pw_sel` is a hidden 1 x 1 rectangle.
- The `Loaded` timer of `Floor` reads `pw_sel` every 500 ms and does the following:
  - shows or hides the view and the selected room's trend;
  - fills the view from `Tags(<room> + '_<member>')`;
  - writes an item property only when it changed.
- Every button of the view reads the room from `pw_sel` at the moment it is pressed, for example
  `let p = [...][Screen.Items('pw_sel').Left - 1]; Tags(p + '_CO2_SP').Write(...)`. So **every write carries the room
  of the station that pressed it**.
- **Why this is per station:** `pw_sel` is a property of an item of the screen this client has open. Every browser
  or panel has its own screen instance, so its own `Left`. No PLC tag and no HMI tag holds the selection. An
  internal HMI tag is shared by all clients, and no documentation or forum source we found shows a client-local
  internal tag in Unified. So no tag is used.
- **Simulated locally:** two mock stations ran the generated `Loaded` script and button scripts in node. Each showed
  its own room (CR103 / CR105), with only its own trend visible. Station A's `+50` wrote `CR103_CO2_SP`. After
  selecting CR102, its `100 %` wrote `CR102_HV_Man` = 100 (that button turned dark) and cooling `Auto` wrote
  `CR102_CV_Man` = -1. `Ilk_Act` lit `INTERLOCK` red. Close hid the view.
- **Why not one pop-up screen:** a script dynamization's trigger names fixed tags, so values read through a name
  built at runtime would not refresh. A pop-up screen also cannot know which room opened it without a shared tag.
  The overlay on the plan does both with calls the skill has already proven: screen timer, `Screen.Items(..).Left`,
  `Top`, `Visible` and `Text`.
- **Trends:** a trend's source is fixed at engineering, so there is one trend control per room. All eight stay
  visible (a hidden trend control records nothing); the ones not selected wait at `Left = 1300`, outside the
  1280 px screen, and keep recording from the page's start; the timer moves the selected one in. Pens: heating and
  cooling set value, then the room temperature last (drawn on top) and 3 px wide. No logged history: see README. Each is a bare chart: `ToolBar`, `Legend`, `StatusBar` hidden, `ShowRuler` off,
  `WindowFlags = None`; y axis `AutoRange` off (with it on, `BeginValue`/`EndValue` are ignored and the axis follows
  the curves), range from the room's set values -1 / +1 K, `OutputFormat '{F1}'`, `DivisionCount` for 2 K steps;
  time axis `OutputFormat '{T}'` (time only; `{t}`, `{HH:mm}`, `{0:HH:mm}`, `HH:mm` print a raw number or hex).
  The control's 'Selected Trend' box stays with the legend hidden and has no property: the card-coloured strip
  `pw_tr_cov`, made after the trends, covers it and carries the legend line.

**Mode A (`--prefix-mode A`)** is only a probe.
- It builds a screen `Room` whose scripts read plain names (`Tags('T')`), and a hidden screen window `roomwin` on
  `Floor`.
- The name button sets `roomwin.TagPrefix = 'CR10x_'`, `roomwin.Screen = 'Room'` and `Visible` in this client's
  script, so it would also be per station.
- A search of the documentation found **no tag prefix in Unified**: not in the screen window's properties in the docs, not in the
  Openness V17 property table, and not in `OpenScreenInPopup`. So A most likely fails at `TagPrefix`.
- The A files print that error together with the writable property list, so the probe is the generator run itself.

### Probe A on the machine in two minutes

```powershell
# tia.sh run - < this: does a Unified screen window have a tag prefix?
$t = HmiType 'HmiScreenWindow'; ($t.GetProperties() | ? CanWrite | % { $_.Name + ':' + $_.PropertyType.Name }) -join ', '
$s = $hmi.Screens.Find('Floor'); $w = HmiItem $s HmiScreenWindow 'probe_win' @{ Left=0; Top=0; Width=100; Height=100 }
try { HmiSet $w @{ TagPrefix='CR101_' }; 'TagPrefix set' } catch { $_.Exception.Message }; $w.Delete()
```

If the list has no `TagPrefix` (expected), A is out: keep B. If it has one, `python3 make_hmi.py --prefix-mode A`,
run the five files, and check on the page that two rooms opened in turn show their own values. A `TagPrefix`
written at runtime also has to take effect, which is the second thing to watch.

## Not proven (used here, not yet seen on the machine)

- **Script dynamizations of properties not yet dynamized in the skill:** `BorderColor` and `BorderWidth` of a
  rectangle (room border), `FillLevel` by script (bars; FillLevel by tag is proven), `RotationAngle` by script of a
  small rectangle (damper blade; RotationAngle by script is in SKILL.md). The blade is assumed to rotate about its
  centre (`RotationCenterPlacement` was not set).
- **Runtime writes from a script:** `Width` (bars of the view), `BackColor` / `ForeColor` (texts, buttons), and
  reading `Screen.Items('pw_sel').Left` back. Writing `Text`, `Top`, `Left` and `Visible` is proven.
- `Tags(<name built at runtime>)`: seen in blog posts only, not in the documentation. It is the base of mode B. If the Comfort Panel
  refuses it, the fallback is PLC multiplexing (an index tag in the CPU), which shares the selection and is not per station.
- **A Time member as an HMI tag** (`"Seq_Floor_DB".<Step>.T`): the script assumes `Read()` returns milliseconds as a
  number. Otherwise the time is left out of the line.
- Whether the GRAPH instance's `S_NO`, `ERR_FLT` and `<Step>.T` can be reached from the HMI. In ahu01 the step went
  through a copy, `SQ_STEP`. If the tags do not compile, copy them in FB_Floor.
- `$scr.ScreenItems | ... .Delete()` and `$scr.EventHandlers | .Delete()`. They are only used when part 2 or part 3
  runs a second time on its own; after `hmi_floor.ps1` the screen is new.
- Item `Visible = $false` set at engineering through Openness. `Visible` by tag is proven; the plain property
  should be there too.
- Tag cost: 453 `HmiTag` calls, time unknown. 900 s is given.

## Checked locally (no machine)

- `make_hmi.py` checks every generated file:
  - every text (with the longest text its script can write, measured in Arial at the px size plus 6 %) fits its
    box, and its box is at least font + 4 px high;
  - no two texts overlap on a screen (the room view is allowed to lie over the plan);
  - every item is inside its screen;
  - every text is at least 11 px;
  - the files are ASCII only (`°` is `$deg` in PowerShell and `\u00B0` in scripts).
- All 206 (B) / 270 (A) generated scripts parse in node (`new Function`). The mode B `Loaded` script and the view's
  buttons ran against mocks, as described above.

## Open questions

- Per-room alarm filter in the view: the view shows the room's alarm bits as texts. The alarm control on `Alarms`
  shows all rooms.
- `pw_block` assumes a visible filled rectangle takes a tap and does not pass it to the items below. Check this
  on the page: with a room open, tap where another room's name button lies under the block.
- The timer reads about 50 tags of the selected room every 500 ms, plus 9 for the marks every 250 ms. On a Comfort
  Panel a tag set (`HMIRuntime.Tags.CreateTagSet`) may be lighter. Watch the CPU load of the page.
- `hmi_room.ps1` (mode B) replaces the `Loaded` script that `hmi_floor_rooms.ps1` wrote. Rerun both in order.
