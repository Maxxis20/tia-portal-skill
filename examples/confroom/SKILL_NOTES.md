# Skill notes from the office floor (TIA Portal V21, S7-PLCSIM Advanced, WinCC Unified)

What the skill lacked or got wrong while building `examples/confroom`, with proposed skill text. Each item says
whether it is **proven** here (done and checked) or **seen**.
All items are merged into the skill: `SKILL.md` ("Run tests on fast time", "Durations and the clock", "Local
time", "Plant models for tests", the shared view under "Operator screen") and `reference/findings.md`.

## 1. More names TIA refuses (SCL sources)

**proven**: `dt`, `nT` (statics / temps of an FB) and `ref` were refused: "Syntax error: The specified value "dt" is
invalid", and the whole block was not created (`GenerateBlocksFromSource` says only "Error when calling method";
the row and the name come only in the long message). Earlier builds had `Dt`, `n`, `rEf` refused too.

Proposed text for SKILL.md "SCL sources": *Names TIA refuses in any case of letters, seen so far: `dt`, `n`, `nT`,
`ref`. Use two-part names (`dtS`, `cntT`, `refVal`). When `build` or `sources` prints "Error when calling method
'GenerateBlocksFromSource'" for a file, read the long message under it: it gives the row and the name.*

## 2. A static named like a parameter of the block it calls

**proven**: a static `req : Bool` passed as `REQ := #req` to MB_CLIENT gave "Invalid data type" on that line.
Renamed to `bReq` the line compiled. Proposed: *Do not give a variable the name of a parameter of the block it is
passed to (`req` for `REQ`): the call is refused with "Invalid data type".*

## 3. MB_CLIENT (and probably other system FBs with Variant in-outs) called from SCL

**proven**: `#mb(REQ := ..., DISCONNECT := ..., MB_MODE := ..., MB_DATA_PTR := #regs, CONNECT := #conn)` with a
multi-instance `mb : MB_CLIENT` (version 6.0) kept failing on DISCONNECT and MB_MODE with "Invalid data type",
also with typed variables. The same call in an STL wrapper block (`lib/55_FB_MbCall.awl`, `CALL #mb (...)`)
compiled at once; the SCL block calls the wrapper. Assigning instance inputs before a call without them gives
"Parameter 'REQ' has to be used". Proposed: *For MB_CLIENT / MB_SERVER, put the call into a small STL block
(example `confroom/lib/55_FB_MbCall.awl`) and call that from SCL.*
How the interface was read: an FB with only `mb : MB_CLIENT;` compiled and exported (`TiaExport`) shows every
member with its section and type (`Version="6.0"`); an inconsistent block cannot be exported.

## 4. The CPU's time zone through Openness

**proven**: `$cpu.GetAttribute('TimeOfDayLocalTimeZone')` (UInt64; a new CPU has 22 = UTC with EU daylight saving),
`TimeOfDayActivateDaylightSavingTime`, `...DaylightSavingTimeStartMonth/Week/Weekday/Hour`, `...StandardTime...`.
`SetAttribute('TimeOfDayLocalTimeZone', [UInt64]33)` + load: `RD_LOC_T` gave the local time UTC+2 at once. Proposed
section "Time": *A time program reads `RD_LOC_T` (the CPU's time zone with daylight saving), not system time plus
a fixed offset. Set the zone once: `tia.sh run '$cpu.SetAttribute("TimeOfDayLocalTimeZone",[UInt64]33)'` (33 = UTC+2 with EU daylight saving, 22 = UTC+0 with it, the default), then load.*

**proven** (2026-12-10, CrT24Clock): zone 33 keeps the CENTRAL European switch hours: daylight saving from 02:00
local, back at 03:00 local, i.e. at 00:00 UTC both times, one hour early (the EU switch is at 01:00 UTC). Seen as
00:30 UTC on the last Sunday of March reading 03:30 instead of 02:30. Fix: `$t = $cpu.GetAttribute(
'TimeOfDayDaylightSavingTimeStartHour').GetType()` (UInt64; `[UInt32]` is refused "type of the argument ...
invalid"), then `SetAttribute('TimeOfDayDaylightSavingTimeStartHour', [Convert]::ChangeType(3,$t))` and
`...StandardTimeStartHour` 4; load. After that the four switch cases pass. Proposed: *after setting a zone other
than 22, set the switch hours to the zone's local hours of 01:00 UTC (EET: 3 and 4; CET: 2 and 3).*

## 4b. PLCSIM Advanced: `$sim.SystemTime` writes land off after long fast-time runs

**proven**: shortly after the simulated CPU starts, the setter is exact (at scale 1 and 20). After a few hours of scale 20 with scale
changes (0.1 / 20 in some tests) a write landed 7, 11 and 15 h off, at scale 1 too, and the CPU clock had drifted
two days BEHIND real time although it had run at 20 times. The error is a constant offset: write, read back,
write again target + error lands within 2 ms. Proposed for SKILL.md "Values and tests": *To set the CPU clock:
`$sim.SystemTime = $u; $e = ($u - $sim.SystemTime).TotalSeconds; if([Math]::Abs($e) -gt 2){ $sim.SystemTime =
$u.AddSeconds($e) }`.*
The same drift reaches the CPU's daylight saving decision: with the write corrected, `RD_LOC_T` still judged
summer / winter as if the clock were some 13 h ahead (00:30 UTC on the last Sunday of March read 03:30, noon on the
Saturday before the last Sunday of October read +2). Powering the simulated CPU off and on (`$sim.PowerOff()`, then
`tia.sh sim-on <name>`; the CPU came back in RUN with its program) reset it: all six switch cases right at once. Proposed:
*before a test that sets the clock, after a long fast-time run, power-cycle the simulated CPU.*

## 4c. Simulation scale 50 stops a CPU with a big program

**proven**: with AHU01 and the floor on one CPU 1511-1 PN, `sim-speed 50` put the CPU into STOP within about 20 s
(cycle time exceeded). 20 runs everything. After a STOP: `tia.sh sim '$sim.Run()'`. Proposed for SKILL.md: *"proven at
10, 20 and 50" holds for a small program; a large one may STOP at 50: stay at 20 and split a long test over
several calls.*

## 4d. A plant model's fan stop must be faster than the motor supervision

**proven**: with the floor's dampers open (Duct_K 0.67) the AHU fan ran at about 55 % and, ramping down at the same
rate as up (30 s for 100 %), took more than 15 s to fall below its feedback threshold: FB_Motor's supervision
(15 s) latched a supply fan FAULT and the AHU never restarted. The model's fans now ramp down in 10 s. Not a skill
fault; a modelling trap worth one line in the examples.

## 4e. A room model's humidity must follow its temperature

**proven**: with RH from people and airflow only, a warm room keeps its RH, its dew point rises and the condensation
guard can latch. `FB_RoomSim` now keeps the moisture as a content (`rh_acc` = %RH at 21 degC) and gives RH =
rh_acc * es(21) / es(T) (Magnus): the same numbers at 21 degC, 21 %RH at 29.5 degC. A room whose temperature comes
from a live sensor passes that temperature in (`T_Air`), else its model room, never heated by the loops, cooled to
the model's floor of 10 degC (read: 9.95) and its RH climbed to 62 %: RH demand raised its airflow and the floor tests F1 / F2 failed.

## 5. Retentive set values from a source

**proven** (CrT22cRestart, STOP -> RUN: 320 room values, week table, holidays, run-on and reset period kept):
`VAR RETAIN ... END_VAR` in an FB is accepted from an SCL source;
instance DB start values for those members can be given in `DATA_BLOCK ... BEGIN Q_Max := 240.0; END_DATA_BLOCK`.

## 6. GRAPH: a second sequence in one project, step times from SCL

**proven** (compile, load, run on the simulator): `lib/58_Seq_Floor.graph` (5 steps, 11 transitions) beside the
AHU's sequence; each needs its own block number (101 here). SCL reads `"Seq_Floor_DB".RunOn.T` (Time) and `.X`
and writes `ACK_EF`. A time from a variable is computed in SCL and handed in as a Bool (`RunOnOver`).

## 7. Shared pop-up in WinCC Unified

See `HMI.md`: Unified has no tag prefix on a screen window and a faceplate type cannot be made by Openness. The
shared room view is one set of items driven by scripts that build tag names at runtime from a per-station
selection. It ran in the browser; a button press in one room's view wrote only that room (README).

## 8. Windows port proxy to a field device outside the simulator's network

**proven** (proxy and firewall rule made; the Modbus read itself see README): the simulated CPU reaches only the
simulator adapter's subnet. `netsh interface portproxy add v4tov4 listenaddress=<adapter address> listenport=502
connectaddress=<device> connectport=502` plus an inbound firewall rule on that local address brings a Modbus TCP
device on another network to the CPU, without routing.
