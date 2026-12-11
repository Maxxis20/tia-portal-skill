State: merged into `SKILL.md` and `reference/findings.md` (2026-12-11)

# Skill notes from the batch mixer (TIA Portal V21, S7-PLCSIM Advanced, WinCC Unified)

What the skill lacked or got wrong while building `examples/batchmixer`, each with the skill text it should get.
**proven** = done and checked here, **seen** = observed once. "Already in" = the skill says it, checked against
`SKILL.md` and `reference/findings.md` of 2026-12-11. Each note says below its heading where it went.

## 1. Names that differ only in letter case are one variable, without an error

Merged: `SKILL.md` "SCL sources" (reserved names paragraph); `findings.md` already had it (batchmixer data types section).

**proven**: `holds : Int;` and `holdS : Real;` in one block compile with no error or warning; both names are the
first variable. Already in `findings.md` (data types section), not in `SKILL.md`. Proposed for `SKILL.md`, "SCL
sources", after the reserved names:

> SCL names are not case sensitive, and the compile does NOT report two declarations that differ only in letter case
> (`holds`, `holdS`): both are the first one. Lint every block before the first build: lower-case the declared names,
> look for duplicates.

## 2. Changing a multi-instance FB's interface: `sources` twice, and the load re-initializes

Merged: `SKILL.md` "The loop" (re-initialized bullet); `findings.md` "Data types, struct arrays and GRAPH jumps" (re-initialized load, value lost).

**proven**: after a change of `FB_PhaseState` (a member of every phase FB), an instance DB in another changed file is
refused at import, the compile then says 0 errors but that DB keeps its old start values (already in `findings.md`).
**seen**: the following `tia.sh load sw` answers "data blocks re-initialized": every instance DB of the changed FB
goes back to its start values (already in `findings.md` as `StopPlcAndReinitialize`), and a model value written by a
test right after such a load was lost once. Proposed for `SKILL.md`, after `tia.sh load sw`:

> After changing the interface of an FB that is used as a multi-instance, run `tia.sh sources` twice (the second run
> brings the instance DBs of the other files up to date) and expect `load sw` to say "data blocks re-initialized":
> every instance goes back to its start values (retained data too). Put the bench in its home state first and write
> test inputs again after the load.

## 3. `SimWait { }` shadows some variable names

Merged: `SKILL.md` "Values and tests" (after the SimWait example); `findings.md` "From the second fresh-agent run, and virtual time".

**proven**: a condition `SimWait { $t0 ... }` using a variable named `$t0`, `$el`, `$since`, `$cond`, `$secs` or
`$hold` reads SimWait's own local of that name ("Multiple ambiguous overloads for op_Subtraction"). Not in the skill.
Proposed for `SKILL.md`, after the `SimWait` example:

> Inside a `SimWait { }` condition, do not use variables named `$t0`, `$el`, `$since`, `$cond`, `$secs`, `$hold`:
> SimWait's own locals of those names hide yours. Use `$global:` names for values the condition needs.

## 4. LReal members are read with `ReadDouble`

Merged: `SKILL.md` "Values and tests" (read lines); `findings.md` "PLCSIM Advanced: values, licence notice, virtual machines".

**proven**: `$sim.ReadFloat('G.Clock')` on an `LReal` fails with TypeMismatch (-29); `$sim.ReadDouble` works (writing an
LReal was not needed here). Not in the skill. Proposed for `SKILL.md` "Values and tests", the read line:

> `ReadFloat` is for `Real` only; an `LReal` member needs `$sim.ReadDouble` (else TypeMismatch -29).

## 5. User data types, struct arrays in `VAR RETAIN`, nested start values

Merged: nothing new; already in both.

**proven** again (types `PhIf`, `RcpRec`, `RepRec`; masters as nested start values from JSON). Already in `SKILL.md`
("A data type of your own ...") and `findings.md`. No new text.

## 6. `INIT_SQ` to put a sequence back; `Resume` after power back

Merged: nothing new; already in `SKILL.md` (GRAPH) and `findings.md`.

**proven** again on five sequences. Already in `SKILL.md` (GRAPH, "Stop and restart"). No new text.

## 7. A model on / off valve must stop its flow when its closed limit switch is made

Merged: `SKILL.md` "Plant models for tests"; `findings.md` "Data types, struct arrays and GRAPH jumps".

**proven**: with flow = actuator position, the last 5 % of travel still passed while the valve reported closed, so
"heating proven closed, then cooling opens" tests counted ticks with both flowing. Not in the skill. Proposed for
`SKILL.md`, "Plant models for tests":

> A first-order model valve must pass nothing once its closed limit switch is made (plug on the seat); otherwise the
> tail of the stroke flows while the valve reports closed, and a "proven closed" interlock test counts overlap.

## 8. A PI on a ramp carries the ramp's load into the soak

Merged: `SKILL.md` "Plant models for tests"; `findings.md` "Data types, struct arrays and GRAPH jumps".

**proven**: at the end of a 1 K/min heating ramp the integral part still held the ramp's load (about 65 % output)
and pushed the vessel 2.5 K past the set value, so the soak band was left for minutes. One tick of tracking at the P
part alone when the actual first enters the band dropped it. The tuning (8 %/K, 300 s too slow; 20 %/K, 400 s) is
already in `findings.md`; the integral drop is not. Proposed for `SKILL.md`, "Plant models for tests" or a control
note:

> A PI following a ramp holds the ramp's load in its integral part and overshoots at the end of the ramp. When the
> actual first enters the soak band, track for one cycle at `Kp x error` (library PID: `TrkOn`, `TrkVal`), so the
> integral part restarts from the proportional part alone.

## 9. A test longer than the tool's command limit: Start / Poll / Check

Merged: `SKILL.md` "Values and tests" (Start / Poll / Check); `findings.md` "From the second fresh-agent run, and virtual time".

**proven**: a full batch is up to 2.5 h of plant time (about 8 min at scale 20), longer than one command may run.
Split it into `BmT13Start` (home, load, START), `BmT13Poll` (waits up to about 75 s of real time, answers `running`,
`held` or `done`) called until `done`, and `BmT13Check`, sharing `$global:` state. `SKILL.md` already says to define
the functions once and call one per command; the pattern for one test longer than the limit is not there. Proposed:

> A test longer than one command may run: write it as three functions sharing `$global:` state, `<T>Start`,
> `<T>Poll` (waits a bounded time and answers `running`, `held` or `done`), `<T>Check`; call Poll until it says done.

## 10. Found on the runtime page on 2026-12-11

Merged straight into the skill, no proposal text here:

- Demo-mode licence notice about a minute after `hmi-start`, modal, eats clicks, dims screenshots: `SKILL.md`
  "Operator screen" (hmi-start bullets); `findings.md` "WinCC Unified by Openness".
- Moving items of a built screen with `ScreenItems.Find`: `SKILL.md` "Operator screen" (rebuild bullet);
  `findings.md` "WinCC Unified by Openness".
- Trend control cover strip 52 px (one pen) / 60 px (two pens), trend empty after `hmi-start`: `findings.md`
  "WinCC Unified logging, trend controls, download questions".
- Items half under a pop-up panel's edge show as a sliver: `findings.md` same section.
- Report step value of a step that runs on: show "runs on", no deviation: `findings.md` same section.
- "guest exec failed ... timeout" on the Proxmox transport while the script finishes: `SKILL.md` "The loop"
  (wait bullet); `findings.md` "From the air handling unit port".
