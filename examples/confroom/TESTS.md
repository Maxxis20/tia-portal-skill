# Conference room floor: tests

`test.ps1` holds the tests for the simulated CPU, which runs AHU01 and the floor. The top of the file gives the call order for a full run
and explains how each test saves and restores its state. Each test is one function with the prefix `Cr`, run
one per `tia.sh sim` command at sim-speed 20. A test runs for at most about 2400 CPU seconds, which is about
2 minutes of wall time. Tests marked a/b/c (or `...On`) are one test split over several calls; a call that prints
"again" is called once more. Every check prints `PASS <name>: <numbers>` or `FAIL <name>: <numbers>`.

The room list, the seats (`people`), the bindings and the sensor names come from `rooms.json` (next to `test.ps1`,
or `$global:CrRoomsFile` set before loading, or `C:\agentwork\tia\run\rooms.json`). Rooms in `rooms.json` that the
CPU does not have are left out at load (`CrRoomsPresent`). Room counts in the checks (N, N-1) and the `Floor.*_Room`
indices (1-based order of the rooms present) follow from that list. Tests that need several rooms pick them with
`CrPick` (the named ones if present, else other model rooms).

Single-room tests use CR103 "Pine" (8 seats, 24 m2). They do not use CR105, because its temperature comes from
the live Modbus sensor. The status inputs `T_BadIn` / `RH_BadIn` / `CO2_BadIn` of a quantity bound to the model have
no status binding (only a real source has a status to bind): only the tests write them.

Every test starts with `CrBegin`, which saves about 450 values and writes the start state. Every test ends with
`CrDone`, which writes the saved values back and reads them back. This gives one `... restore` line per test.
So every test sets its own stage and leaves the CPU as it found it.

## Run order

```
CrZero
CrT1Unocc CrT2Occ CrT3CO2 CrT4aSeq CrT4bSeq CrT4cSeq CrT5Standby
CrT6aCO2Alm CrT6bSensAlm CrT6cTempAlm CrT6dVavAlm CrT6eSpikeCool
CrT7Ilk CrT8aNightForced CrT8bNightPir CrT9Freeze CrT10Rate CrT11Rogue CrT13Ovr CrT14OvrTime
CrT15aCond CrT15bCond CrT16Offset CrT17Assist CrT18RH CrT19Holiday
CrT20aCrowd CrT20bCrowd CrT20bCrowd CrT20bCrowd
CrT21aFlat CrT21bFlat CrT21bFlatOn CrT21bFlatOn CrT21cStatus
CrT25aAhuOff CrT25bAhuOff
CrT22aSetValues  (redeploy: ninth room added, tia.sh sources, tia.sh load sw)  CrT22bSetValues  (ninth room removed the same way)
CrT23Guards CrT24Clock CrT22cRestart        (power-cycle the simulated CPU before CrT24Clock)
CrF1Two CrF2Sched CrF3Agg CrF4aSupply CrF4bSupply CrF4cSupply
CrF5aLive CrF5bLive CrF5bLive CrF5cDead
CrEnd
```

Across a redeploy (operator values survive a redeploy): `CrT22aSetValues`, add a ninth room to `rooms.json` (the
copy next to `test.ps1` too), `make_src.py`, `tia.sh sources`, `tia.sh load sw`, then `CrT22bSetValues`. A plain
`tia.sh load` (hardware and all blocks) puts every data block back at its start values and T22b2 fails: that was
found in the first two redeploy attempts (see "How the tests got here").

## The tests

| Test | What it proves | Requirement |
|---|---|---|
| CrT1Unocc | Schedule closed and nobody in: the room is unoccupied with set values 16 / 28 and airflow 0. Heating holds 16 degC within 0.5 K for 300 s. No alarm. | unoccupied mode |
| CrT2Occ | People come in: the room turns occupied within 5 s, with set values 21 / 24 and Q_Min = Q_Occ. The airflow reaches Q_Occ within 10 %. T reaches 21 degC. | occupied mode |
| CrT3CO2 | With 8 people, the airflow rises above Q_Occ + 10. CO2 is held between 800 and 1000 ppm for 300 s. Dem_CO2 matches the ramp computed from CO2. | CO2 demand |
| CrT4aSeq / b / c | Both_Reset runs at the start. The room goes heating (HV > 20 %), dead band (both shut for 60 s), cooling (CV > 20 %), dead band, heating. Both_Open is still false at the end. | heating / dead band / cooling sequence, never both open (one 0.5 % threshold) |
| CrT5Standby | PIR_Delay is shortened to 120 s. After the room is left, it turns standby between 0.95 and 1.05 x 120 s. Set values go to 19 / 26 and airflow to Q_Stby. | standby after the off-delay; delays bounded |
| CrT6aCO2Alm | The CO2 alarm comes 600 s after CO2 crosses 1200 ppm, not earlier. It holds inside the 50 ppm hysteresis and clears below 1150 ppm. | CO2 alarm with hysteresis; delays bounded |
| CrT6bSensAlm | Heating stage: a -40 degC spike for 3 s gives no safe positions and moves no valve by more than 2 %. A real fault gives safe positions after 5 s (bounded), with HV 30 / CV 0 and the condensation guard on. The sensor alarm comes after 30 s (bounded). Safe positions win over manual. Return is bumpless: no step above 2 %. | sensor debounce, safe positions, bumpless return, interlock on the final command, condensation guard on a fault |
| CrT6cTempAlm | The hold after a mode change is set to 600 s and the delay to 300 s. The alarm comes 900 s after the change (bounded) while T stays below SP_H - 2. | temperature alarm inhibit after a mode change |
| CrT6dVavAlm | The airflow alarm comes 300 s after the VAV box fails. It goes away while the AHU is stopped and stays away at rest. After a restart it comes back only 600 s after the run step (floor hold 300 + delay 300). | airflow alarm inhibits (AHU stopped, after its start) |
| CrT6eSpikeCool | **New.** Cooling stage (extra heat, CV > 20 %, settled at SP_C): a -40 degC spike for 3 s gives no fault, CV moves at most 2 %, and the condensation guard is never on during the spike and 70 s after (no Alm_Cond). | spike while cooling: no condensation guard |
| CrT7Ilk | Manual cooling against heat demand: cooling 50, heating shut, Ilk_Act on. Both valves manual: heating wins. Manual to auto: no step. A hot room with heating forced open: cooling shut and Ilk_Act on. A safe position wins over manual. An outside write to the HV output is overwritten in the next cycle. Both_Open never latches. | interlock on the final command, manual against the interlock, no wind-up |
| CrT8aNightForced | At night with the AHU in Auto, a room forced occupied gives Request, then the AHU's run step, then Hold for 5 min (bounded), then Released and airflow. When the override goes, RunOn lasts 900 s (bounded) with the AHU running throughout, then Idle and the AHU stops. | air for a room occupied after hours, run-on, Seq_Floor |
| CrT8bNightPir | The same with people (PIR): the off-delay is shortened to 60 s and the run-on to 120 s. Both are measured and their sum is shown. | after hours by PIR: off-delay plus run-on |
| CrT9Freeze | With the AHU stopped, the reset makes no decision in 300 s. After the run step it stays frozen for 300 s (bounded). The first decision comes 120 s later (bounded) and is no larger than 4 Pa. | reset frozen outside Released |
| CrT10Rate | Empty floor from 100 Pa with Trim set to 10: three trims of -4 Pa (limited), 120 s apart. Trim set back to 2 gives -2. Three full rooms (CrPick, seats from rooms.json) from 50 Pa with Respond set to 10: +4 Pa per step, and the AHU follows. | reset rate: trim and respond |
| CrT11Rogue | A failed VAV box gives the airflow alarm. The damper must read above 95 %. After Rogue_Time (shortened to 120 s, bounded) the room is a rogue zone, named (index of CR103 in the room list), and left out of Damper_Max. After the repair it counts again. A temperature fault makes the room rogue at once, and Damper_Valid drops by one. | rogue zone left out of the reset |
| CrT13Ovr | Overrides 1, 2 and 3 give the right mode, set values, Q_Min and Floor.Forced. The values 7, -1 and 4 read back as 0 (auto). | override enumeration |
| CrT14OvrTime | Ovr_Time 120 s: the time left is shown and the override ends after 120 s (bounded). Ovr_Time 0: the room is still forced after 300 s. | override timeout |
| CrT15aCond / b | The dew point matches Magnus. With CW_Flow at dew point + 1.5, the guard is on after 60 s (bounded), CV is 0 and the alarm is on. At + 2.3 it stays on (hysteresis). After 10 min on with the room too warm, CV stayed 0 and the loop does not wind up. Guard off after 60 s: CV starts from 0 with no step above 10 %. **Changed:** with T bad the guard comes on with the debounced fault, not before 0.95 x T_FaultDelay and within T_FaultDelay + 1 s. Manual cooling is still shut by the guard (Cond_Act). | condensation guard, no wind-up, guard follows the debounced fault |
| CrT16Offset | Offset +2 moves the set values and the room follows. Offset 5 or -5 is limited to 3 or -3. In unoccupied mode the offset is not used. | set value offset |
| CrT17Assist | CV_Man 90 gives Dem_Cool = Q_Min + half the span; CV_Man 70 gives Q_Min. In automatic with 3500 W extra heat, Dem_Cool follows the ramp and drives the airflow. The other valve is set explicitly in each step. | cooling assist |
| CrT18RH | Below RH_Lim, Dem_RH = Q_Min. With RH_Add 30 and RH > 62, Dem_RH follows the ramp and the airflow follows it. | RH demand |
| CrT19Holiday | Today's week entry is set to all day and any holiday entry for today is cleared. Adding today, a month range, a range over the year end, or another month (not a holiday) behaves as expected. **New:** an empty list (all 10 entries off) is no holiday; a range over a month end that ends today is a holiday; one over a month end ahead of today is not. After removal the room is in use again. | holiday calendar, edge cases |
| CrT20aCrowd / b | 24 people in 8 seats for 7200 CPU s (scale 20, CrT20bCrowd called up to three times; scale 50 stops this CPU). The airflow stays at maximum throughout and the CO2 alarm comes on and is never lost. There is no CO2_Bad or sensor alarm, and the room stays in the CO2 aggregate; a flat-line warning is shown, not a fault. | crowded room is not a fault |
| CrT21aFlat | **Rewritten.** Room forced occupied and settled; Flat_Time shortened from 28800 to 600 s (T / RH bands 0.01 so only CO2 can warn). CO2 frozen: CO2_Flat and Warn_Flat after 600 s (bounded), NOT CO2_Bad, no sensor alarm, not rogue; VAV_SP unchanged (within 0.5 l/s at every reading, Dem_CO2 = Q_Occ, no fallback), HV within 5 %, CV within 2 %, no safe positions, still counted in Floor.CO2_Count. Half a band (0.5 ppm) leaves the warning, one band (1 ppm) clears it. | flat line is a warning only, while occupied |
| CrT21bFlat / CrT21bFlatOn | **Rewritten.** Standby, T / RH / CO2 held steady by the model (T_Fix, RH_Fix, CO2_Fix) for 7200 CPU s, Flat_Time 600 s: at no reading a sensor fault, T or RH fault, flat warning or sensor alarm; the room stays standby. | steady values are no fault |
| CrT21cStatus | **New** (was T21c flat in unoccupied). T_BadIn true for 10 s with a good value: T_Bad at once, safe positions after T_FaultDelay 5 s (bounded), cleared at once with the status, no sensor alarm. RH_BadIn: RH_Fault after 5 s (bounded), condensation guard on with it, RH demand at the fallback; status good: guard off after Cond_Delay 60 s (bounded). CO2_BadIn: CO2_Bad at once, fallback demand, out of the floor CO2 count and back. T21c3b: no dew point while RH is faulted (`DewPoint_Valid` false, page: "dew point: no value"); T21c4 needs it true again. | faults only from status, range, NaN; dew point without value |
| CrT22aSetValues / b | Two room set values changed and one override set; the floor's run-on, the reset period, a week table entry and a holiday entry changed too. All operator values of all rooms and those floor values are recorded to `%TEMP%\confroom_setvalues.json`. The runner then adds a ninth room (`rooms.json`, `make_src.py`, `tia.sh sources`, `tia.sh load sw`). T22b: the new room is found among the rooms present (b1), every recorded room value is equal and the override in force (b2), the floor / schedule / reset values are equal (b3), then every changed value is written back to its value before T22a and read back. The runner then removes the ninth room the same way. | operator values survive a redeploy |
| CrT22cRestart | STOP -> RUN: the rooms' RETAIN values (now with Flat_Time and the flat bands) are kept. The week table, holidays, RunOn and reset period are checked too. T22c3: CR104 standby override with 4 h, 12 s run: after STOP -> RUN still forced, `Ovr_Left` not above the value before (the time runs on, `ovrLast`/`ovrT` RETAIN). | operator values survive a restart |
| CrT23Guards | CO2_Lim of 800 or 700 with CO2_SP 800 uses 850, with no division by zero and no negative slope. With every temperature bad (live sensors switched off), T_Valid is false and the count is 0. With every room rogue, the reset holds and does not trim. | operator guards |
| CrT24Clock | A test clock (`$sim.SystemTime`, UTC; the CPU's time zone is EET / EEST) sets the last Sundays of March and October on both sides of the switch, a Monday the 1st across midnight, and 31 Dec -> 1 Jan. Each case checks WDay / Month / Day / Hour, and 07:30 in summer time counts as in use. The clock is then set back to start + elapsed CPU time, and that is checked. T24k-o: Tuesday 22:00-02:00, Wednesday off: Tuesday 23:00 in use; Wednesday 01:00 in use by Tuesday's period with NextSwitch 02:00; a Wednesday holiday keeps 01:00 in use, a Tuesday holiday (`Hol_Yday`) takes it out; 02:30 not in use. | local time, daylight saving, periods over midnight |
| CrT25aAhuOff / b | **New.** Floor Released; AHU01 switched off (AOM 0): Request at once, ERR_FLT after the 15 min supervision (bounded), still Request after 16 min. AHU01 on again (AOM 1): run step, Hold, ERR_FLT cleared with no operator action, Released 300 s later (bounded). | sequence does not stick in Request |
| CrF1Two | Two rooms occupied: only they reach Q_Occ and rising CO2. The N-2 others are standby with Q_Stby and outdoor CO2. The aggregates are computed from the rooms. | two rooms occupied, aggregates |
| CrF2Sched | Closed: Seq_Floor goes Idle at once (no run-on at the end of the schedule), all N rooms are unoccupied with airflow 0, there is no AHU request, and the AHU stops. In use: standby, the AHU runs, and Released follows after 300 s (bounded). | schedule closed stops the floor, Seq_Floor |
| CrF3Agg | All rooms good: average, lowest, highest, count and valid flag of T / CO2 / RH, Occupied, In_Alarm and Flow_Total / Flow_SP_Total are computed from the N rooms (tolerance 0.1, CPU slowed to 0.1 while reading). With CR103 at -40 degC: left out, count N-1 of N, lowest not -40. With CO2 at 6000 ppm: CO2 count N-1. | faulted sensor out of the aggregates |
| CrF4aSupply / b / c | The model rooms (all but the one on the live sensor) occupied and settled at 21 degC. TE2 is the T_Sup of every room. With SP_Y1 / SP_Y2 lowered by 4 K, TE2 drops 2.5 K or more and the heating valves open 3 % or more in at least 3 rooms, with temperatures held. After the set values are restored, TE2 and the valves come back. | supply air change seen in three rooms |
| CrF5aLive / CrF5bLive | **Restored** (an earlier F5b had been weakened to pass). F5a: the live sensor is read every 2 s with no errors, good and fresh; the room's T equals the sensor value with a good status. F5b: the room forced standby (Mode_Ovr 2, Ovr_Time 0, Flat_Time 600 s) for 7200 CPU s: never T_Bad, T_Fault or Warn_Flat, status never bad, T never off the sensor value two readings in a row, and at the end T = sensor value with a good status. The old INFO line F5c is gone; the dead-sensor case is CrF5cDead. | live sensor, no fault on a steady value |
| CrF5cDead | The live sensor's connection is cut (port 503, `On` off 1 s so the reconnect goes there); its last value stays (plausible). F5c1: the sensor goes Bad when its `Age` passes Stale (Age at that moment Stale ... Stale + 2 s), the room's `T_Bad` with it, `T_Fault` after T_FaultDelay (bounded). F5c2: the cut was seen, port back: the sensor is good again (reconnect up to 1200 CPU s: real seconds) and the room's fault clears. | a plausible last value must not hide a bad status |

Every delay has a lower and an upper bound, so a zero delay fails. That is checked with
`CrDelayOk` (0.95 d - 0.5 ... 1.05 d + 2.5 s). It covers the T fault (5), RH fault (5), sensor alarm (30), CO2
alarm (600), temperature hold + delay, airflow alarm (300, 600 after the start), rogue (120), PIR off-delay,
Ovr_Time, flat-line warning (600), Cond_Delay (on and off), run-on (900, 120), floor hold (300), Request
supervision (900), reset freeze (300) and reset period (120). T15b3 uses a tighter bound
(0.95 x T_FaultDelay ... T_FaultDelay + 1 s).

## Results (2026-12-10, simulated CPU 1511-1 PN, scale 20)

Final build, one uninterrupted full run: 216 of 217 (F5c1 failed on its own measurement at scale 20; the changed test then passed alone, 3 of 3). All tests above in the order above, in one go, including the
redeploy and F5cDead. The runner is a shell loop that calls one test per command, repeats a test that prints
"again", and does the two redeploys and the power cycle itself.

How the tests got here, oldest first, each on the build of its day:

- one room alone, then the first full floor: 175 of 176 (T11e counted from a fixed 7 rooms);
- the moisture-content room model: 162 of 176 (simulator clock drift, CR105 on the live sensor; both below), then
  reruns with the clock write corrected and `T_Air` for the live-sensor room;
- a later build: 198 of 199 (F5b showed the flat warning outside occupied time, fixed in FB_Flat), then a rerun
  after that fix: 16 of 17 (T21a3 asserted the wrong thing, now HV = HV_Auto);
- T22a/b alone: failed twice, then passed (README "Results");
- 209 of 209 without T22a/b;
- F5cDead alone: 3 of 3 on the fifth attempt (below).

Findings on the way:

- **Clock drift**: after hours at scale 20 the simulator's `SystemTime` write landed 7 to 15 h off and the CPU's
  daylight saving decision followed a time some 13 h ahead. `CrClkWrite` corrects the write; the DST decision
  needs a power cycle of the simulated CPU before CrT24Clock (SKILL_NOTES 4b).
- **CR105 on the live sensor**: with RH from moisture content, CR105's model room (never heated: the loops see the
  real 21.8 degC) cooled to 10 degC and its RH rose to 62 %, raising its airflow by RH demand. The model now takes
  the measured temperature (`T_Air`).
- **F5cDead, how the test came about**: attempt 2 changed the sensor's port only and bounded "cut to
  Bad" by Stale + 10 s; an open MB_CLIENT connection may keep reading after a port change (attempt 4: never cut) or
  read on for some seconds (attempt 3: Bad 43 s after the change). The final test disconnects (`On` off 1 s) so
  the reconnect goes to the dead port, and judges Bad by the sensor's own `Age` at that moment (Stale ... Stale +
  2 s), not by the time since the change. F5c2 now also asserts that the cut was seen (attempts 2 and 4 had passed
  F5c2 with nothing happening). The reconnect after the port is back takes real seconds: up to 1200 CPU s waited.

All names used by `test.ps1` exist in the sources as of this date (`lib/48..58`, `src/60_db_*.scl`,
`src/62_floor.scl`, AHU01 `40_ahu.scl`). The GRAPH step flags are read as `Seq_Floor_DB.<step>.X`.
