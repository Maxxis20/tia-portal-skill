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
| `src/40_DH_LD.s7dcl` | ladder | the controller `DH_LD`, 27 networks: faults, pumps, enables, summer stop and common alarm as rungs, filter, PI, curve and delays as boxes |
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
$T sim-speed 20 && $T sim ". 'C:\agentwork\tia\run\dh5_test.ps1'"     # defines DhT1 ... DhT13, DhResult: run a few per command
$T sim-speed 1
```

## Changed after the tests (2026-12-26)

`FB_Filter`, `FB_Delay` and `FB_PI` now read each input and memory value once and check the copy: a client that writes "not a number"
in the middle of a call could leave their memory spoiled for good. The three controllers themselves still use their set values and
outputs in place: such a write can give one wrong call. `test_lessons.py` passes offline and its three write tests fail on the blocks
before. They ran on the simulated CPU on 2026-12-27, with the change below: all tests in one run, 92 of 92 checks (`results-before.txt`).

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
| trip P2 | at once fault, common alarm, P2 off, TV2 0.0 %; TE2A falls to 20; after reset back at the set value in about 5 min. In this test TV2 closes 1 s after the pump: the trip is the first one for 60 s |
| trip P1 | fault, common alarm, P1 off, TV1 keeps controlling |
| hot water, tapping 0.1 -> 0.2 l/s | TE1 dips to 52.4, back at 58 after about 144 s, TV1 32.8 -> 61.4 % |
| heating, outdoor -5 -> -15 -> +10 | set value 53.75 then 30.50, TE2A and TV2 follow |
| outdoor sensor out of range | fault and common alarm at once, the fallback value in use, fault off when back in range |
| summer stop | active after its delay above 18 degC (P2 off, TV2 0 %, no alarm), resumes below 16 |

## What one sample, or one write, can still do

- **One trip of P2 shorter than 1 s** stops the pump and raises the alarm in the same call, and the controller of the heating goes on: TV2 is at most 0.4 % off for one call of 0.1 s and 3.5 % for 0.9 s, because no water flows that long.
  This holds only for a trip after 60 s without one. Such a trip closes the valve and clears the integral when it lasts 1 s, so then the valve closes 1 s later than the pump stops. **Every other trip closes the valve in the same call**: a second one within 60 s, and any in the first 60 s after a start.
- **A contact that bounces** therefore costs what it did in the version of 2026-12-27: 0.5 s on, 0.5 s off for 60 s, TE2A falls 11.6 K and is back after 222 s without an overshoot; 0.9 / 0.1 s: 20.8 K. Put it right at the contact.
  **The price of the bridge** (offline, `offline.txt`): trips of 0.9 s every 61 s for an hour, each of them bridged. TE2A then goes above its set value, by more the higher the load; the version of 2026-12-27 shut the valve at each trip and mostly stayed below:

  | Outdoor, heating set value | Highest beside the set value, now / before | Lowest, now / before | Deviation summed up over 90 min, now / before |
  |---|---|---|---|
  | +10 degC, 30.5 | +0.25 / +0.25 K | -0.2 / -2.8 K | 970 / 9 100 K s |
  | -5 degC, 45.25 | +0.34 / -0.25 K | -1.4 / -5.3 K | 1 430 / 17 400 K s |
  | -15 degC, 53.75 | +0.41 / -0.25 K | -1.7 / -7.0 K | 1 720 / 23 200 K s |
  | -20 degC, 58 | +0.46 / -0.25 K | -1.9 / -8.0 K | 1 880 / 26 600 K s |
  | -5 degC, 63.25 | +0.55 / -0.25 K | -2.2 / -12.3 K | 2 110 / 41 900 K s |
  | -5 degC, rising from 45.25 to 63.25 meanwhile | +0.55 / -0.25 K | -16.1 / -16.1 K (the rise itself) | 3 270 / 42 000 K s |

  0.25 K of it is the dead band. The test's limit of 0.6 K was set after these numbers were known: it guards against getting worse and proves nothing by itself.
- **One client write into the memory of the last trip** can bridge one trip more, under 1 s, once. The memory is in two places, neither with a copy: `dlyCalm.acc` (how long there was no trip) made to look old, and `p2Brid` (this trip is bridged) written TRUE during a trip. Worst of the test (bounce 0.9 / 0.1 s, written at 86 moments of the first minute, `dlyCalm.acc` also later): while the pump is off for up to 0.9 s, TV2 stands at up to 70 % (`dlyCalm.acc`) or 52 % (`p2Brid`) instead of 0 %; TE2A moves by 0.001 K or 0.07 K; no overshoot.
  Made to look fresh, the next trip closes the valve at once (23 % of valve position and 4.8 K at rest, as in the version of 2026-12-27); 60 s later it is right again.
- `P1_TRIP`: nothing, that controller goes on.
- **The first outdoor value after a CPU start** drives the heating set value in that one call and nothing after it. Until the filter time (900 s) is over the filter is the mean of all values since the start, so one wrong
  value among the first few still shows: the second value 30 K wrong puts the set value 2.3 K off after 1 s, 0.25 K after 10 s, 0.04 K after 60 s.
- **`FB_Sensor` holds the middle one of the last three good values**, so one wild value inside the range on the way out does not count. Two in a row do.
- An outdoor sensor out of range, or one that gives no number, is a fault in the same call and the fallback value goes into the filter. That costs heat in the cold: at -20 degC outdoors and a fallback of 0, after 2 h the set value is 41 instead of 58 and TE2A 17 K lower. Before, a sensor that gave no number was no fault and the filter stood still. Set `TOUT_FALLBACK` for your climate.

All numbers offline, SCL program, cycle 0.1 s, beside a twin without the fault (`test_lessons.py`).

## Changed on 2026-12-31

**What changed in the control:** the outdoor filter (it divides by the time since its start until the filter time is over, then it is the filter as before), the moment a trip of P2 switches the heating controller off (after 1 s for one short trip, see above; before at once), the value held while a sensor is out of range (the middle of three, before the last one), the dead band (0.5 K, wired in the call now, the same value as before).
The law of `FB_PI` and the way every block measures its own call interval are as before; the filter only takes its first call as no time.

**Beside the version before on the simulated CPU:** the same tests ran on both, each in its own run (`results-before.txt`, `results.txt`), not side by side on one CPU. Steps in both directions:

| Step | Before | Now |
|---|---|---|
| outdoor -5 to -15: settled after, TV2 | 234.9 s, 34.3 % | 235.2 s, 34.3 % |
| outdoor -15 to +10: settled after, TV2 | 237.9 s, 11.0 % | 237.1 s, 11.0 % |
| tapping 0.1 to 0.2 l/s: lowest TE1, settled after, TV1 | 52.4, 102.6 s, 61.4 % | 52.4, 102.6 s, 61.4 % |
| tapping 0.2 to 0.1 l/s: settled after, TV1 | 116.4 s, 32.9 % | 116.6 s, 32.9 % |
| P2 tripped, reset: settled after | 295.7 s | 294.7 s |
| filter 900 s, step -5 to +5, after 90 s | -4.02 | -4.02 |

Values are of the SCL program. The course of the valves between these points was not recorded on the CPU. A start of the CPU was not compared there; offline it was (table below).

Measured the same way on the version before (published until then, `offline-before.txt`) and on this one (`offline.txt`). `DhT10` to `DhT12` of `test.ps1` look at the first, second and third row on the CPU, `DhT13` at the bouncing contact, in all three languages.
**On the simulated CPU, 2027-01-01: all thirteen tests in one run, 120 of 120 checks** (`results.txt`), 20 times real time; the three languages 0.000 apart in every comparison (degC and % of valve position). The two tables here are offline numbers: on the CPU the filtered value was 0.04 K or less beside the controller in the next language, which did not get the wrong value, 60 s after a wrong first value, and TV2 at most 0.8 % off for a trip of 0.35 to 0.5 s.
The contact bouncing for 60 s (`DhT13`, 64 trips, the longest 0.50 s): no overshoot, lowest 11.3 K below the set value in all three languages; offline 0.00 and 11.6 K.
**Two runs came before it.** The second (`results-second-run.txt`, 110 of 110) had no test of a bouncing contact, and its version was worse there: it bridged every trip shorter than 1 s, the integral ran on with the pump off, and TE2A went up to 12.5 K above the set value (offline). Since then only the first trip is bridged.
The first missed three checks (`results-first-run.txt`, 107 of 110): after the outdoor sensor had given no number, the common alarm stayed on. All three were the plant model of the test stand (`FB_Plant`), not the controller: it took the missing number as its weather and kept it, so TE2A was no number either and its fault was right. The model now keeps its last outdoor temperature. No controller block changed between the first and the second run. The offline check "number back: no alarm at all, the supply temperature is a number" (`test_lessons.py`, `number`) fails on the old model and passes on this one. `DhT12` was made stricter at the same time (the heating must also settle on the fallback value).

| Case | Before | Now |
|---|---|---|
| first outdoor value 30 K too high / too low | set value 25.3 / 12.8 K off after 1 s, 10.6 / 9.4 K after 15 min, 0.47 K after 1 h | 0 from the second call on |
| P2 trip for one call | TV2 23 % off at rest, 38 % while the set value rises | 0.3 %, 0.4 % |
| outdoor sensor gives no number | no fault, the filter stands still | fault, alarm and fallback value in the same call |
| TE2A reads 40 K too high / 30 K too low once, then is out of range for 4 s | TV2 23 / 77 % off | 0.2 / 0.1 % |
| `Dband` of a controller written by a client | stays, with 1000 K the controller stands still | 0.5 K again in the next call |

**Not checked on a CPU**: the heating temperature alarm, the delays at their default lengths, a CPU restart. The set values have no limits.

**Choices where the description is open**: the dead band of 0.5 degC is taken as the whole width; the PI controller is computed every cycle with the measured cycle time; the curve is flat outside -20 ... +20 degC.
