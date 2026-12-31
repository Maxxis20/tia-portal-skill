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
| `test_lessons.py` | | `FB_Filter`, `FB_Delay` and `FB_PI` alone, offline (`scripts/sclsim.py`): slow sums at 1 ms, writes in the middle of a call, one bad sample of the measurement beside the plain law |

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

## Changed after the tests (2026-12-26)

`FB_Filter`, `FB_Delay` and `FB_PI` now read each input and memory value once and check the copy: a client that writes "not a number"
in the middle of a call could leave their memory spoiled for good. The three controllers themselves still use their set values and
outputs in place: such a write can give one wrong call. `test_lessons.py` passes offline and its three write tests fail on the blocks
before. They ran on the simulated CPU on 2026-12-27, with the change below: all tests in one run, 92 of 92 checks (`results.txt`).

## Changed on 2026-12-27: one bad sample of a sensor

Before, TE1 or TE2A outside -20..120 degC was a fault in the same call: the controller was switched off, its integral cleared and the valve
sent to 0 %. One bad sample at a steady plant cost the heating 23 % of valve position, 208 s and 4.8 K, and the hot water at 0.1 l/s 31 %,
65 s and 9 K (offline). Now `FB_Sensor` gives the controller the last good value, and only a sensor out of range for `SENS_DLY` (5 s) is
a fault that closes the valve. One call and 2 s cost nothing beside a twin without them (`test_lessons.py`, `sensor`); 10 s are the fault, as before.
`DhT9` of `test.ps1` does the same on the simulated CPU with the three controllers as each other's twin: 0 % off for one call and for 2 s, for 10 s
the fault after 5 s, valve closed; all settled again after 291 s.

## What the tests showed

The numbers were the same on all three versions.

| Test | Result |
|---|---|
| settled (outdoor -5, tapping 0.1 l/s) | TE1 57.75 at set value 58 (TV1 32.0 %); heating set value 45.25, TE2A 45.00 (TV2 23.3 %); no alarm |
| trip P2 | at once fault, common alarm, P2 off, TV2 0.0 %; TE2A falls to 20; after reset back at the set value in about 5 min. **One sample is enough**: see "What one sample can still do" |
| trip P1 | fault, common alarm, P1 off, TV1 keeps controlling |
| hot water, tapping 0.1 -> 0.2 l/s | TE1 dips to 52.4, back at 58 after about 144 s, TV1 32.8 -> 61.4 % |
| heating, outdoor -5 -> -15 -> +10 | set value 53.75 then 30.50, TE2A and TV2 follow |
| outdoor sensor out of range | fault and common alarm at once, the fallback value in use, fault off when back in range |
| summer stop | active after its delay above 18 degC (P2 off, TV2 0 %, no alarm), resumes below 16 |

## What one sample, or one write, can still do

- **One sample of `P2_TRIP`** (0.1 s): the pump is off and the controller of the heating is switched off in the same call, its integral
  cleared. TV2 is up to 23 % off for 208 s and TE2A up to 4.8 K, as long as one bad sensor sample cost before `FB_Sensor`. It is not delayed on purpose: the contact
  is the motor protection. Where it bounces, delay it in the input, not here. `P1_TRIP`: nothing, that controller goes on. Offline, beside a twin; the same logic in all three programs.
- **An outdoor sensor that delivers not-a-number raises no fault.** The range check is written with `<` and `>`, which are both false for
  it. The filter keeps its last value, so nothing jumps, but the outdoor temperature stands still without an alarm as long as it lasts:
  not-a-number for 2 hours while it is truly -20 degC leaves the set value at 45.25 instead of 58.0 degC; it recovers afterwards. Write the
  check as `NOT (TE2B >= -45.0 AND TE2B <= 50.0)`. SCL program offline; function block diagram and ladder by reading (the same comparison).
- **The outdoor filter starts from one sample.** A first value 30 K too high after a CPU start leaves the heating set value 25 K off at once
  and 11 K after 15 minutes. SCL program offline; the filter block is the same in all three.
- **`FB_Sensor` holds the LAST value inside the range, whatever it was** (by reading). A sensor that breaks often gives one wild value inside the range on its way out; that one is then held for up to `SENS_DLY` (5 s) and the controller works on it.
  `FB_Sensor` of the `ahu01` example holds the middle one of the last three good values instead.
- **`Dband` of the two PI controllers is not wired in the call.** A client that writes it (up to 1000 K is accepted) changes the dead band until somebody
  writes it back: with a large one the controller stands still. In a plant give it `Dband := 0.5` in the call.

Not checked on a CPU: the heating temperature alarm,
the delays at their default lengths, a CPU restart. The set values have no limits.

Choices where the description is open: the dead band of 0.5 degC is taken as the whole width; the PI controller is
computed every cycle with the measured cycle time; the curve is flat outside -20 ... +20 degC.
