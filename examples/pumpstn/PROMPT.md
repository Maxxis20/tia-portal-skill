# The prompt for this example

What a user with the public `tia-portal` skill installed would type to get this example or one like it.

## Short

> With TIA Portal and a simulated S7-1500: build a wastewater pumping station with three submersible pumps
> (two on VSDs, one fixed speed) as one station type, and three stations in a chain (1 pumps into 2, 2 into 3,
> 3 to the treatment plant), all from a JSON file. Duty / assist on the wet-well level, PI speed control,
> anti-ragging, pump-down and the supply change-over as GRAPH sequences, a plant model so it runs without I/O,
> scripted tests, and WinCC Unified pages: network overview, one station page, one shared pump view, KPIs,
> trends, alarms.

## Full

> Use the tia-portal skill. Build a sewage pumping station example on the simulated S7-1500 with WinCC Unified.
>
> **Types.** One PUMP type and one STATION type, three pumps per station, three stations, everything from a
> `stations.json` (well area, inflow, rising main, pump curve, generator size, which station it pumps into). Build
> the pump drive and the level transmitter / controller from the device library types (LibMotorVsd, LibAnalog,
> LibPid) if they are in the project. Pump01 and Pump02 on VSDs, Pump03 fixed speed.
>
> **Levels** (from the floor): pump intake 0.20, low float 0.30 (stops pumps in every mode), snore 0.35, stop
> 0.60, VSD set value 0.90, duty / assist / second assist 1.20 / 1.50 / 1.80, high alarm 2.10, high float 2.30,
> overflow weir 2.70. Staggered starts 10 s, stops 5 s apart; VSD pumps 100 % for 60 s after a start, then a PI
> level controller (200 %/m, Ti 600 s) down to a minimum speed computed from 0.7 m/s in the rising main.
>
> **Pump protection**: thermal trip with 15 min auto reset and lockout after 3 trips in 24 h, dry run on low
> current, seal leak warning, at most 10 starts per hour (unless the level is above the high alarm), 120 s minimum
> run, 180 s minimum rest, anti-ragging (blockage = low flow at full speed with normal current: stop, rest, reverse
> 10 s at 30 %, flush 60 s at 100 %; three cycles in 30 min, then "blocked" and the next pump takes over).
> Alternation on every start or by fewest run hours. Capacity per pump from the level drop 15..60 s after a
> single-pump start, baseline = median of the first ten, warnings at 15 % and 25 % below.
>
> **Station**: transmitter supervision (NAMUR signal limits, frozen, high float against a low reading) with a
> float backup that only sees the floats; storm mode; overflow log with the volume by the Francis formula; mains
> failure with a generator for one pump (two at the bigger stations), staggered restart and transfer back; daily
> pump-down at 03:00 to the snore level; VSD flush after 6 h of low-speed running; inflow estimate; daily totals;
> alarms with priorities 1..3 and an operator action each. Downstream hold: while the next station is in high
> alarm, start the duty pump at 1.80 m only and hold the VSD at minimum speed, unless your own level reaches 2.10 m
> or the downstream data is 5 min old.
>
> **Sequences**: the anti-ragging cycle, the supply change-over, the pump-down, the VSD speed phase and the float
> backup as real GRAPH sequences; the pages show the active step, what it waits for and the step time.
>
> **Plant model** per station (well volume, diurnal inflow, storm, pumps on their curves with the affinity laws
> against the main, weir, rag torque, injectable faults) and a time-warp so a day runs in minutes.
>
> **Tests** with result files: one pump cycle, rag, thermal / seal leak, two pumps on 38 l/s, alternation, start
> limit, transmitter failures, storm and overflow log, inflow estimate, capacity warning, mains failure, pump-down,
> a week for the flush and kWh/m3, float backup; for the chain: link loss, downstream hold, a storm through all
> three stations with a mass balance.
>
> **Numbers the tests hold you to**: minimum speed n_min about 82 % for Station 1 (0.7 m/s in a 0.20 m main at the
> stop level, plus a 2 % margin); a bad transmitter signal (below 3.6 or above 21 mA) is a fault after 10 s; on the
> float backup the level stays between 0.30 and 2.40 m; dry run = current below 50 % of baseline for 10 s at speed
> >= n_min; alarms with a delay each (overflow 10 s, high level 30 s, all pumps unavailable 5 s, pump faults 2 s,
> transmitter and mains failure 10 s, mains failure without generator 5 min, communication loss 180 s, too many
> starts 60 s) and an operator action each. Telemetry over the platform's normal data path (on change plus a 60 s
> heartbeat, stale after 180 s); the float backup ideally outside the PLC (a relay circuit); trends: level and flow
> per station over 24 h and capacity per pump over 30 days; pumped volume per pump split by baseline capacity when
> several run. Stretch: tariff-aware pumping (start later and run lower in expensive hours, never in a storm).
>
> **Tests** (Station 1 unless named; model time; each with a result file):
>
> | Test | Stimulus: pass |
> |---|---|
> | P1 | One pump, dry-weather inflow: starts 1.20 +- 0.02 m, stops 0.60 +- 0.02 m, speed never below n_min |
> | P2 | Rag r = 1.0 sticky: 3 anti-ragging cycles in 30 min, then "blocked", next pump within 30 s |
> | P3 | Thermal trip: stop at once, lockout after the 3rd in 24 h; seal leak: warning only |
> | S1 | Inflow 38 l/s: duty 1.20, assist 1.50 (10 s stagger), never three pumps |
> | S2 | 12 cycles: duty 1-2-3-1..; hours mode picks the lowest hours; faulted pump skipped |
> | S3 | Start limit 1/h: 4th station start withheld until 2.10 m |
> | S4 | Transmitter 3.0 mA, later frozen at 1.0 m: fault in 10 s / by the high float; 2 h in 0.30..2.40 m |
> | S5 | Storm: storm mode; overflow start / end within 60 s, volume within 20 % of the model |
> | S6 | 4 h dry weather: inflow estimate within 10 % or 0.5 l/s; daily totals at midnight |
> | S7 | Rag r = 0.4 on Pump02 after its baseline: capacity warning within 10 starts, no anti-ragging |
> | S8 | Mains failure at 1.0 m, back after 20 min: stop; max 1 on generator after 60 s; staggered restart |
> | S9 | 03:00: pump-down to 0.35 +- 0.03 m or stop on current, within 180 s |
> | S10 | 7 days at x60: VSD flush every 6 h of low-speed running; kWh/m3 0.08..0.14 |
> | S11 | High float with the transmitter at 1.0 m: float backup starts a pump, contradiction alarm |
> | N1 | Link of Station 1 cut 30 min: same levels, stale + alarm within 180 s, back within 60 s |
> | N2 | Station 2 forced to 2.20 m: Station 1 holds (start 1.80) within 60 s, normal past its own 2.10 |
> | N3 | Storm at 02:00 on Station 1, one day: Stations 2 and 3 never overflow; each balances within 5 % |
>
> **Pages** (1280x800): network overview with three station tiles, one station page for all stations (wet well in
> section with level fill, level marks, floats, pumps coloured by state, flow marks only where water flows, cards
> with the sequences), one pump view shared by all nine pumps, KPI page with the overflow log, trends, alarm list.
> Show me two or three style versions of the station picture first.

## Tried with

Skill version of 2026-12-12 (this repository), TIA Portal V21, S7-PLCSIM Advanced, WinCC Unified PC
Runtime. What the builder added that the prompt alone did not produce: see README "Deviations" and the notes in
`SKILL_NOTES.md`.
