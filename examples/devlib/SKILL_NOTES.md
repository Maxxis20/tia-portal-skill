# Skill notes from the device library (TIA Portal V21, S7-PLCSIM Advanced, WinCC Unified)

What the skill lacked or got wrong while building `examples/devlib`, with the skill text it led to. Each item says
whether it is **proven** here (done and checked) or **seen**. All items are merged into `SKILL.md` or
`reference/findings.md` (2026-12-10).

## 1. A shared faceplate cannot be generated; a shared view per type can

**proven**: a Unified faceplate type can be made in the editor (Libraries > Project library > Types > Add new type >
Faceplate, device "Unified Panels / WinCC Unified PC"), and Openness releases and edits its version
(`Release(...)`, `Edit()`), but its content has no export format (`GetSupportedExportFormats()` empty,
`ExportAsDocuments` writes nothing, `Export` gives only author / number / comment). So no faceplate from a spec.
The generated way: one view per device type on the screen, hidden at the start, filled by the screen's `Loaded`
timer from `Tags(sel + '_' + member)`, with the selection in a hidden item's `Left` (per operator station). Proven on
the page here for motor, valve, analog and PID views in two styles: writes go to the selected device only.
Merged: SKILL.md "A pop-up per device" paragraph, findings "WinCC Unified by Openness".

## 2. A helper named like a PowerShell alias is never called

**proven**: `function Fl(...)` in a generated file: `Fl` is Format-List, aliases win over functions, the call fails
with "A positional parameter cannot be found that accepts argument ...". Merged: findings "Openness".

## 3. Two more names TIA refuses: `fb`, `ovl`

**proven**: temps `fb` and `ovl` were refused at the first compile ("The specified value ... is invalid"); renamed
they compiled. Merged: SKILL.md "SCL sources" list.

## 4. `VAR RETAIN` from a source keeps its values over STOP -> RUN

**proven** (test R1): counters declared `VAR RETAIN` in the FB kept their values over a CPU STOP -> RUN; the other
members went back to their start values. A full load starts them at 0. Merged: findings (the earlier "seen").

## 5. An outside check at scale 20 is 0.8 CPU s coarse

**proven** (tests A3a, S3b, M5c): a check like "no HH after 1.5 s" or "H 5 s after Sim on" made from outside at
scale 20 can be 0.8 s late per read. Measure durations in the program (a rig with a stopwatch on the CPU clock), or
run the short window at scale 1. Merged: SKILL.md simulation paragraph.

## 6. A rig that watches a block must allow for the call order

**proven** (test P3b): the watched block ran before the rig in the same cycle, so in the cycle the input changed
the rig already saw the new output and missed the edge. Judge "before" by the previous cycle's value.

## 7. Library symbols show their state icons by default

**seen** on the page: `ValveSymbol` and `PumpSymbol` show their alarm / lock / manual / maintenance icons unless the
`ShowIcon*` parameters are set off; the pump's hand icon by script only in Man (SKILL.md pattern).

## 8. A guard against NaN needs a last good number that starts as none

**offline**: the retained copy of a set value starts at 0 after a download, and 0 is a good number. A pin that is spoiled in
the very first call would become 0 (`RawHi` 0, `Kp` 0) instead of its default. Fill the copies with 1E30 as long as nothing
was kept.

## 9. Test the block alone, one number after the other

**offline**: a program that puts good numbers in front of every call hides a block without guards. `lib_numbers.py` calls each
block by itself, writes four bad numbers into every Real it has, looks for what is left in the next call, and starts the CPU
again with each of them spoiled.

## 10. The first call after a start has nothing to hold

**offline**: with a wire break at the start the measurement was "good" for the debounce time, value 0. A low-level interlock saw
0, a high-level one saw nothing. Without a value yet: bad at once.
