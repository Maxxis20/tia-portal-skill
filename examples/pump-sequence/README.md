# pump-sequence: a pump start sequence in GRAPH, with ladder interlocks, trend and alarm list

A pump start sequence on one simulated CPU 1511-1 PN (S7-PLCSIM Advanced) with a WinCC Unified operator screen,
TIA Portal V21. Built with this skill only.

Prompt to reproduce: [PROMPT.md](PROMPT.md)

**The data of the GRAPH chart is read-only for clients since 2026-12-27** (`ExternalWritable` off on every member; `scripts/graph.py` and `scripts/graph_pattern.xml` set it, so a chart you build gets it too). Clients can still read the chart.
TIA's default leaves 49 values of a chart's instance data block writable for clients (HMI, web API, OPC UA), besides the chart's own inputs and outputs, and one write can keep the pump from stopping. A project built with an earlier version of this skill has that fault: **build it again.**

Measured on the simulated CPU, page and chart as built now: a WinCC Unified page wrote each of the 11 values that did harm into the running chart. None arrived, the pump ran on undisturbed, stopped on the stop command after 3 s and started again. The same page
changed 9 of the 11 in the chart as it was before. The scripts and the four result lines (also `ahu01` and `confroom`): `page-write/`. What one write did there, each of the 49 written once through the interface of the simulator:

- **TRUE in `SW_MAN`, `SW_TAP`, `RT_DATA.MOP.MAN`, `RT_DATA.MOP.TAP` or `RT_DATA.MOP.HALT`: the pump ran on and did not stop on the stop command** (watched for 60 s), without an alarm. The three in `MOP` written back to FALSE: it stopped. `SW_MAN`
  and `SW_TAP` written back: it still ran. The safety chain (`SIM_ESTOP`) stopped it at once in all five cases, and after a CPU start the chart was right again.
- TRUE in `OFF_SQ` or `RT_DATA.MOP.OFF`: the chart went off and the pump stopped, without an alarm. `RT_DATA.MOP.INIT`: it stopped and started again by itself.
- `RT_DATA.MOP.OPS_ZERO`: the run command went off while the chart stayed in its run step; the next start ended in the alarm. `RT_DATA.MOP.TMS_HALT` TRUE or `SACT_DISP` FALSE: it ran on and stopped, but the next start did not get to running.
- The other 38: no change seen in the run, the stop and the next start.

The attribute closes the write; **a chart held in another way (manual, halt or step mode from the engineering tool) still does not follow the stop command.** Only the safety chain acts on the pump directly.
S7 PUT/GET cannot reach the block, switched on or off. Web API: not tested. OPC UA: not tested, the server needs a licence type declared in the project.

**Proven** on 2026-11-28 on the simulated CPU: first compile 0 errors, `test.ps1` passed 23 of 23 checks
(`results.txt`), Start, a safety chain trip and Reset operated from the screen and read back from the CPU. Nothing here ran on a real CPU, drive or panel.
**Limit of this record:** run before the test transport checked which call an answer belongs to (since 2026-12-26 each answer carries a mark of its call); not run again since. A later look through 45 logs of the examples in this repository and four newer ones (the script that counted is not published) found 957 of 1406 answers that name their test, none of them under another command; the other answers carry no name. This record lists no commands and was not part of that look.

| File | Language | What |
|---|---|---|
| `src/10_blocks.scl` | SCL | `FB_DriveSim`: the drive and the safety chain, simulated (ramp 200 per mille a second, "running" at 90 %, latched fault, test switches) |
| `src/20_FB_Interlocks.s7dcl` | ladder | one rung per interlock, `FS_OK` (forced stop) and `PERM_OK` (start permissive) |
| `src/30_Seq_Pump.graph` | GRAPH | the sequence, written in the skill's text form: IDLE, PRECHECK, START DRIVE, RUNNING, STOPPING, with supervision conditions |
| `src/40_pump.scl` | SCL | `FB_Pump`: commands, the calls, the alarm; data block `Pump` holds everything the screen and the tests use |
| `screen.ps1` | | the operator screen: step flow, interlock rows, drive with a turning blade and a gauge, test switches, trend of the speed, alarm list |
| `test.ps1` | | the tests, on the CPU's clock (run at `sim-speed 5`) |

```bash
T=../../scripts/tia.sh
$T start && $T sim-start
$T build . PumpSeq && $T sim-on pumpseq 192.168.10.1 && $T load
$T hmi && $T run - < screen.ps1        # then the hand step for a new panel (SKILL.md, "By hand"), and:
$T hmi-start
../../scripts/vm.sh put test.ps1 'C:\agentwork\tia\run\pump_test.ps1'
$T sim-speed 5 && $T sim ". 'C:\agentwork\tia\run\pump_test.ps1'" 400; $T sim-speed 1
```

## The sequence

| Step | Does | Goes on when | Alarm (supervision) |
|---|---|---|---|
| 1 IDLE | | Start (`CMD` 1) | |
| 2 PRECHECK | | the start permissive has held 3 s and the step has lasted 3 s; back to IDLE on Stop | after 15 s |
| 3 START DRIVE | run command | running feedback and 1 s in the step; to STOPPING on Stop | after 10 s, or a forced stop interlock lost |
| 4 RUNNING | run command | Stop (`CMD` 2) | a forced stop interlock lost |
| 5 STOPPING | | no feedback, speed 0, 1 s in the step | after 15 s |

- **Alarm**: the step is held, the run command goes off, the run request is taken away. `SQ_ALARM`, `AL_STEP`.
  **Reset** (`CMD` 6) acknowledges, puts the sequence back to IDLE and gives the drive a 1 s reset pulse.
- **Interlocks** (TRUE = fulfilled): `IL_SIS` safety chain closed, `IL_DRVF` no drive fault -> `FS_OK`; with
  `IL_RDY` drive ready, `IL_REM` drive not in Local, `IL_TEMP` room below `TEMP_MAX` -> `PERM_OK`.
- Speed in per mille of nominal speed, shown in rpm (1450 rpm nominal); `SPEED_SP` 600 = 870 rpm.

## Left out on purpose

- The GRAPH block's own operating modes (manual, step selection: `SW_MAN`, `S_SEL`, `S_ON` ...) are not wired.
- The running step has no "feedback lost" supervision; the room temperature is a value to write, not a sensor.

## Not tested

A real CPU, drive, safety chain or panel; a CPU restart in the middle of the sequence; the GRAPH block's own
manual modes; the gauge's scale and the trend's value axis on the screen (as the screen script leaves them).
