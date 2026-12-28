# Prompt for this example

The prompts a user with the public `tia-portal` skill installed would give an agent to get this example or
something like it. The example was built from a longer brief with the same content; these prompts are **not yet
replayed by a fresh agent**.

## Short

> With the TIA Portal skill, build a recipe-driven batch mixer in the ISA-88 spirit on a simulated S7-1500: a 1000 l
> vessel on load cells dosing liquids A, B and a minor ingredient C by weight, an agitator, a heating / cooling jacket,
> transfer to two product tanks and cleaning in place. One shared phase state model, GRAPH sequences, recipes from a
> JSON file, a batch report, the device library of the earlier example, a plant model with fault inputs, scripted
> tests with result files, and a WinCC Unified page.

## Full

> Using the TIA Portal skill (TIA Portal V21, PLCSIM Advanced, WinCC Unified), build a batch mixing skid on a
> simulated S7-1500 in SCL and GRAPH, ISA-88 spirit kept simple. Use the device library of `examples/devlib` (motor,
> VSD motor, valve, position valve, analog, PID, totaliser) unchanged; no device blocks of your own.
>
> - Plant: raw tanks A, B (5000 l) and C (200 l); dosing valves A and B as coarse + fine pairs (A 3.0 / 0.4 kg/s,
>   B 2.0 / 0.3 kg/s), C a dosing pump 0..0.2 kg/s; a 1000 l vessel on load cells; agitator 10..100 %; jacket with
>   steam shut-off, heating control valve and cooling water valve; bottom outlet, transfer pump 3 kg/s, routes to
>   product tanks P1 / P2; CIP supply and return with conductivity and temperature. Write a plant model on the CPU
>   (valve lags, pipe delay, load cell noise, a heat balance, CIP media) with fault inputs: stuck or partly blocked
>   valve, empty raw tank, load cell jump, agitator trip.
> - Phases DOSE_A, DOSE_B, DOSE_C (one dosing type, instances from `materials.json`), AGITATE, TEMP, TRANSFER, CIP and
>   a recipe procedure, all on ONE state model block: IDLE, RUNNING, HOLDING, HELD, RESTARTING, COMPLETE, STOPPING,
>   STOPPED, ABORTING, ABORTED; commands START, HOLD, RESTART, STOP, ABORT, RESET; a refused command is logged with
>   its reason; a fault holds the phase, never completes it; after a power loss active phases come back HELD.
> - Dosing by weight: tare, coarse until target minus pre-act, fine until target minus a learned in-flight (learned
>   after each good dose, limited), settle, tolerance check with fine pulses and an operator decision; time-out, no
>   flow and weighing fault each hold the phase.
> - TEMP: ramp with holdback, soak timed only within +-1 K, one PI in split range heating / cooling, never both open,
>   heating only with the agitator at >= 20 %, over-temperature alarm and a trip at 95 degC independent of the
>   controller. TRANSFER with route reservation and dry-run detection. CIP from `cip.json` (rinse, caustic, rinse,
>   optional acid, final rinse, drain) setting a clean flag that expires.
> - Recipes in `recipes.json` (BASE-SYRUP 800 kg, LIGHT-BLEND 600 kg, COOKED-MIX 700 kg) with parameter limits; a
>   control recipe scaled to the batch size; a start check tick list; a batch report with per-step deviations,
>   holds and consumption, the last ten kept.
> - Interlocks in every mode: outlet closed while dosing, no dosing during CIP, CIP only on an empty vessel, one owner
>   per route.
>
> Test on fast time (`sim-speed 20`) with times measured in the PLC: one dose, in-flight learning over three doses,
> hold / restart, abort, stuck valve, empty tank, load cell jump, the other doses, ramp and soak with a disturbance,
> hold in the soak, agitator limits and trip, a stuck-open heating valve, a full batch of each recipe, a scaled batch,
> power loss mid-dose and mid-soak, report sums, the outlet interlock, heating and cooling never together, CIP and the
> clean flag, CIP against a full vessel and a busy route, abort mid-batch. Write a result file per test and fill the
> README's test table from the files. Then generate a WinCC Unified page: process picture, recipe page with the
> start checks, sequence view with the operator decision, batch report, trend and CIP panel, alarms.

## Added by hand

Skill version: the `tia-portal` skill of this repository as of 2026-12-11, TIA Portal V21, PLCSIM Advanced, WinCC
Unified PC runtime. Not in the prompts and decided during the build: the controller tuning (20 %/K, 400 s), the
pre-act values 12 / 9 / 1 kg, the integral drop at the soak, COOKED-MIX's smallest size 310 kg, and the split of the
long tests into Start / Poll / Check calls (README, deviations).

Added 2026-12-26, a second prompt on the finished example:

> Rebuild what a dose does with its weight over a hold. There is one scale; the block must not guess whether a change is
> material or a lying scale. Store the weight at the hold (what is still falling is known from the open feed), compare at
> RESTART in a narrow band, outside it stay HELD, show both weights and let the operator say "the material is in the
> vessel" or "the scale is wrong"; weigh dosing by hand with the own valves; hold on a valve of another material; book the
> last sure weight at STOP / ABORT with a bad scale, and take the consumption from the tank level when the weight is in
> doubt. The question survives a CPU start. Also: the over-temperature trip stays until acknowledged, no TRANSFER while
> cleaning liquid may be in the vessel, the content of an aborted batch needs a release. Write a test for each case first
> and see it fail.
