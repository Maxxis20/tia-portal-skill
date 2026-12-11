State: merged into `SKILL.md` and `reference/findings.md` (2026-12-11)

# Skill notes from the bottling line (TIA Portal V21, S7-PLCSIM Advanced, WinCC Unified)

What the skill lacked or got wrong while building `examples/packml`, each with the skill text it got.
**proven** = done and checked here, **seen** = observed once.

## 1. A function's String parameter takes no length

**proven**: `FUNCTION "PackAlmSet" ... VAR_INPUT Msg : String[40];` is refused at import: "Interface: Please remove
the length specification. It is not necessary at this location." The whole source file then makes no block, and
every later file that uses its blocks fails too ("Could not find type ..."), so the compile reports only the last
symptom (`Tag "Unit" not defined`). In a function (FC) declare `Msg : String;`; a length is fine in a data type, a
data block and the statics of a function block.

Merged: `SKILL.md` "SCL sources".

## 2. When the compile names a missing block, read the import lines first

**proven**: the compile tree showed one error (`Tag "Unit" not defined`) while the real error was two files earlier
in the import. `build` and `sources` print one line per source that failed (`source <file>: ...`) BEFORE the compile
tree; with 200 warning lines after it the line scrolls away. Send the output to a file and look for `^source`
lines first: `tia.sh sources <folder> > log 2>&1; grep '^source' log`.

Merged: `SKILL.md` "The loop".

## 3. A state model as GRAPH: wide alternatives, commands as one-cycle pulses

**proven**: a GRAPH block with 17 steps and 46 transitions, five alternatives out of one step, no actions (the
sequence only keeps the state; SCL gives every condition as a Bool and reads `S_NO`). A command input held as a
level walks through several steps in a row (Reset -> Resetting -> ... as long as the next step also has a
transition on a true input): give each command for ONE cycle. That also gives a cheap "command rejected" check with
the table kept in one place: if `S_NO` is unchanged in the cycle after the pulse, the sequence had no transition
for that command in that state.

Merged: `SKILL.md` "Step sequences (GRAPH)".

## 4. After a change of a block's interface the panel shows stale values of that block

**proven**: an input added to a function block, `sources`, `load`: the running panel went on showing the old
values of that block's instance DB (plausible numbers, not hatched, slowly wrong) while the tags of every other
block were live. `tia.sh hmi-start` again (compile and load the panel) cured it. After every PLC change that
touches a block the panel reads: `hmi-start` before looking at the page.

Merged: `SKILL.md` "Operator screen".

## 5. Bars drawn by the screen script; hold-to-run button

**proven** on the runtime page: a screen `Loaded` timer may set a rectangle's `FillLevel` (a bar chart from an
array, eight bars from eight tags) and `Width` (a sorted Pareto chart: the script sorts and writes text and width
per row). About 70 `Visible` writes when a shared view opens or closes show no lag. An alarm list fed from `Bool`
members of an `Array[10..16] of Bool` (HMI tag on `"Block".AlmOn[12]`) works as discrete alarms.
**seen** (set without an error, not pressed on the page): a button has the events `Down` and `Up` besides `Tapped`:
`HmiEvent $b Down "Tags('Jog').Write(true);"`, `HmiEvent $b Up "Tags('Jog').Write(false);"` for hold-to-run.

Merged: `SKILL.md` "Operator screen".

## 6. Seen compiling and running, not written down before

**proven**: a DTL and a `String[40]` inside a data type, an `Array[0..0] of "<type>"` (PackTags style
`Product[0].ProductID`), `RD_LOC_T` called inside a function, start values in the `BEGIN` part of a global data
block, a seeded random generator in `LInt` arithmetic, a function with an `IN_OUT` array of a data type, reading a
multi-instance member's values from the simulator (`FILLER.Oee.A`, `Line.LineOee.Top[1]`).

Merged: `findings.md`.

## 7. A check tied to a plant time must read the plant's clock

**seen**: a test polled "60 minutes done" once a minute of waiting; at scale 20 the read came 47 s of plant time
late and a count check against the hand value failed while every ratio was right. Compare counts against a value
computed from the time the program itself reports (run time x rate), or let the program freeze the numbers.

Merged: `SKILL.md` "Values and tests".

## 8. A drive block's start limit and a machine that suspends often

**seen**: the motor library's default of six starts per hour would block a machine that suspends and resumes many
times an hour; the generated drive instances set `MaxStarts := 0`. A device library default is a plant decision:
check it against how the unit uses the device.

Merged: `findings.md`.
