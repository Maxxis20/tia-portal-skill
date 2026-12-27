# DH-ex2 on TIA Portal: a district heating substation in SCL, function block diagram and ladder

The same example as in the sister skills for Schneider EcoStruxure Building Operation and Phoenix Contact
PLCnext: domestic hot water and heating, one control valve and one pump each, after example connection 2 of
Finnish Energy publication K1/2013. Here on a simulated CPU 1511-1 PN (S7-PLCSIM Advanced) with a WinCC Unified
operator screen, TIA Portal V21.

Prompt to reproduce: [PROMPT.md](PROMPT.md)

Everything in this folder was written by a fresh AI agent that had the task, `DESCRIPTION.md` and this skill, and
nothing else: no ready-made code. It took 33 min 41 s from the start to its final report, with TIA Portal closed at
the start. The controller is there three times, each version with its own plant model, all running on one CPU.

**Proven** on 2026-11-29 on the simulated CPU: first compile 0 errors, the agent's tests passed 83 of 83 checks, the
three versions agree to 0.001 degrees and 0.001 % of valve position once settled; pump trips and resets and an input
field operated from the screen and read back from the CPU. The end values were read from the CPU once more by hand
after the run. Nothing here ran on a real CPU or panel. The plant model is made up: it shows that the loops work,
not how a real substation behaves.

**Known fault in this version: one wrong sample of a temperature sensor costs the controller its integral part.** `TE1` or `TE2A` out of range
switches its controller off at once and clears the integral. One call of the program is enough. Heating: valve 23 % off, more than 1 % off for 208 s,
supply temperature 4.8 K off. Hot water at 0.1 l/s: valve 31 % off, 65 s, 9 K; at 0.2 l/s 61 %, 131 s, 13 K. Measured offline on the SCL version beside a twin without the wrong
sample; the block diagram and the ladder version have the same rule. The repair (the controller goes on with the last good value, and the
fault and the closed valve come after a delay) comes with the next version.

| File | Language | What |
|---|---|---|
| `DESCRIPTION.md` | | the description of operation, written for another make of controller (two lines naming that controller reworded) |
| `src/10_blocks.scl` | SCL | used by all three: `FB_Filter`, `FB_PI`, `FB_Delay`, `FC_Curve` and the plant model `FB_Plant` |
| `src/20_DH_ST.scl` | SCL | the controller `DH_ST` |
| `src/30_DH_FBD.s7dcl` | function block diagram | the controller `DH_FBD`, 30 networks |
| `src/40_DH_LD.s7dcl` | ladder | the controller `DH_LD`, 25 networks: faults, pumps, enables, summer stop and common alarm as rungs, filter, PI, curve and delays as boxes |
| `src/50_main.scl` | SCL | the three instance data blocks and their calls |
| `gen.py` | | writes `src/` from one list of inputs and outputs, so that the three have the same members |
| `screen.ps1` | | the operator screen: one function `DhPanel`, called three times; 219 items, 69 tags |
| `test.ps1` | | the tests, on the CPU's clock (run at `sim-speed 20`) |

Added to the description: one motor protection input per pump. P1 fault: alarm only, the hot water valve keeps
controlling. P2 fault: alarm, and the heating valve closes. Both go into the common alarm.

```bash
T=../../scripts/tia.sh
$T start && $T sim-start
$T build . DHex2 && $T sim-on dhex2 192.168.10.1 && $T load
$T hmi && $T run - < screen.ps1        # then the hand step for a new panel (SKILL.md, "By hand"), and:
$T hmi-start
../../scripts/vm.sh put test.ps1 'C:\agentwork\tia\run\dh5_test.ps1'
$T sim-speed 20 && $T sim ". 'C:\agentwork\tia\run\dh5_test.ps1'"     # defines DhT1 ... DhT9, DhResult: run a few per command
$T sim-speed 1
```

## What the tests showed

The numbers were the same on all three versions.

| Test | Result |
|---|---|
| settled (outdoor -5, tapping 0.1 l/s) | TE1 57.75 at set value 58 (TV1 32.0 %); heating set value 45.25, TE2A 45.00 (TV2 23.3 %); no alarm |
| trip P2 | at once fault, common alarm, P2 off, TV2 0.0 %; TE2A falls to 20; after reset back at the set value in about 5 min |
| trip P1 | fault, common alarm, P1 off, TV1 keeps controlling |
| hot water, tapping 0.1 -> 0.2 l/s | TE1 dips to 52.4, back at 58 after about 144 s, TV1 32.8 -> 61.4 % |
| heating, outdoor -5 -> -15 -> +10 | set value 53.75 then 30.50, TE2A and TV2 follow |
| outdoor sensor out of range | fault and common alarm at once, the fallback value in use, fault off when back in range |
| summer stop | active after its delay above 18 degC (P2 off, TV2 0 %, no alarm), resumes below 16 |

Not checked: sensor faults of TE1 and TE2A (the plant model cannot produce them), the heating temperature alarm,
the delays at their default lengths, a CPU restart. The set values have no limits.

Choices where the description is open: the dead band of 0.5 degC is taken as the whole width; the PI controller is
computed every cycle with the measured cycle time; the curve is flat outside -20 ... +20 degC.
