# tia-portal: a Claude skill for Siemens TIA Portal

Lets an AI coding agent (Claude Code) work in Siemens TIA Portal V21 without hand clicking: make a project from
SCL text files, add an S7-1500 CPU, compile and read the error list as text, load a simulated CPU (S7-PLCSIM
Advanced), bring it to RUN, read and write its values for tests, and build a WinCC Unified operator screen by
script and run it in the browser.

It uses the official interfaces: TIA Openness (.NET) for the engineering side and the PLCSIM Advanced API for the
simulated CPU. One PowerShell process stays attached to each; the scripts feed them commands as text and return
text. The TIA Portal window stays on the screen and shows what happens.

What it has been used for, all on a simulated S7-1500:

- programs in SCL, ladder, function block diagram, statement list and GRAPH step sequences, all from text files;
- WinCC Unified operator screens by script: values, buttons, input fields, trend, alarm list, pop-ups, and the
  ready symbols of the library (pumps, valves, pipes, heat exchangers, lamps) with their colours bound to tags;
- tests that write and read values on the simulated CPU, on fast time when the plant is slow;
- MQTT from the CPU, with a client block in SCL.

What is in the skill:

- `SKILL.md`: what the agent reads first: setup, the loop of verbs, sources in each language, tests by values, the
  operator screen, the few things that still need a click, the rules.
- `reference/virtual-machine.md`: the settings a virtual machine needs.
- `reference/findings.md`: every fact found out, marked proven, seen or untested, and the traps with their
  symptoms.
- `scripts/tia.sh`: the verbs (`build`, `sim-on`, `load`, `sim`, `hmi`, `hmi-start`, `run`, ...).
  `scripts/vm.sh`: the machine (PowerShell, files, screenshot, mouse and keys). `scripts/win/`: the PowerShell
  side. `scripts/graph.py`: a GRAPH sequence from a short text file.

## What it looks like

Operator pages of four of the examples, made by script and shown in the browser by WinCC Unified, with values from the
simulated CPU:

| | |
|---|---|
| ![Pumping station page: wet well with three pumps, level lines, sequences](examples/pumpstn/shots/station1.png) `pumpstn`: one station of the chain | ![Batch mixer process page while liquid A is dosed](examples/batchmixer/shots/dosing.png) `batchmixer`: dosing by weight |
| ![Office floor with eight conference rooms and the supply air duct](examples/confroom/shots/floor.png) `confroom`: the floor with its rooms | ![Bottling line with four machines and the buffers between them](examples/packml/shots/line.png) `packml`: the line, two machines held |

## Examples

| Folder | What |
|---|---|
| `examples/dh-ex2` | a district heating substation (domestic hot water and heating) three times, in SCL, function block diagram and ladder, each with its own plant model, one operator screen with three panels, tests. Written by a fresh agent with this skill in 33 min 41 s, repaired later; 92 of 92 checks |
| `examples/ahu01` | an air handling unit in five languages (SCL, statement list, function block diagram, ladder, GRAPH step chain): fans, heat recovery rotor, coils, dampers, protection chain, 25 alarms, 13 screens with a pop-up per device and a view of the sequence, MQTT; 254 of 254 checks in one run |
| `examples/pump-sequence` | a pump start sequence in GRAPH with ladder interlocks, supervision alarms, a screen with trend and alarm list; 23 of 23 checks |
| `examples/confroom` | an office floor of eight conference rooms on one CPU with the air handling unit that supplies them: one SCL room block generated per room from a room list, plant models, a live Modbus TCP room sensor, weekly schedule, duct pressure reset, GRAPH start / stop, a WinCC Unified floor page with one shared room view; screenshots in `shots/`, tests with numbers in its README |
| `examples/devlib` | a device library of seven SCL block types (motor, VSD motor, valve, position valve, analog measurement, PID, totaliser) with a demo tank plant and two operator screen styles in WinCC Unified, one shared view per device type, alarm acknowledgement linked to the PLC; 237 of 237 checks in one run on one load (program only, no page); screenshots in `shots/` |
| `examples/batchmixer` | a recipe-driven batch mixing skid in the ISA-88 spirit: dosing by weight with in-flight learning, agitator, heating / cooling jacket, transfer, cleaning in place; seven phases on one shared state model, GRAPH sequences, recipes from a JSON file, a batch report, a plant model with fault inputs, a WinCC Unified page of six screens; uses the device library of `examples/devlib`; 23 of 23 tests, screenshots in `shots/` |
| `examples/packml` | a four-machine bottling line in the spirit of OMAC PackML: one machine type with the 17-state model as a GRAPH sequence, unit modes and PackTags, instantiated from a JSON file; buffers, suspend on starved / blocked, line start / run-out / changeover, OEE per machine and line, shift records; plant model with bottle conservation; WinCC Unified pages with one shared machine view; 12 of 12 tests, screenshots in `shots/` |
| `examples/pumpstn` | wastewater pumping stations in a chain: one station type and one pump type (library VSD drive, level transmitter, PID) generated per station from a JSON file; anti-ragging, supply change-over, pump-down, VSD speed phase and float backup as GRAPH sequences; plant model with a time-warp (7 days in 40 minutes); WinCC Unified network overview, one station page and one pump view for all; 17 of 17 tests of the task and the fault tests, 130 of 130 checks in one run on the simulated CPU (program only, no page), screenshots in `shots/` |
| `examples/pidtune` | a PID auto-tuner beside every control loop: a relay test as a GRAPH sequence measures the loop and proposes Kp, Ti and Td; Apply and Undo by the operator, one pop-up for five loops (three plant models with the controller of `examples/devlib`, two loops of a district heating substation) |
| `examples/mqtt-publish` | an MQTT client block in SCL over open TCP communication: publishes a table of values, takes set values; 22 of 22 checks against Mosquitto |

![Air handling unit example: the overview screen](examples/ahu01/img/overview.png)

![Air handling unit example: the start / stop sequence with its requirements](examples/ahu01/img/sequences.png)

The district heating example is the same plant as in the sister skills for
[Schneider EcoStruxure Building Operation](https://github.com/Maxxis20/ebo-workstation-skill) and
[Phoenix Contact PLCnext](https://github.com/Maxxis20/plcnext-engineer-skill).

## What you need

- A Windows machine with TIA Portal V21 (STEP 7 Professional, WinCC Unified), S7-PLCSIM V21 with PLCSIM
  Advanced, and for an operator screen WinCC Unified PC Runtime. Licences or the 21-day trials. No Siemens
  software is part of this repository.
- The agent either runs on that machine (Git Bash), or on another one that reaches it over ssh or through the
  guest agent of a Proxmox VM (`scripts/config.sh`).
- A user logged on at the console of that machine, member of the Windows groups `Siemens TIA Openness`,
  `PlcSimUsers` and `SIMATIC HMI`.

Running it in a virtual machine works, on settings that took a day to find (the simulated CPU ends itself at RUN
without a sound time base; 8 cores; memory integrity off): [`reference/virtual-machine.md`](reference/virtual-machine.md).

## Install

```bash
git clone https://github.com/Maxxis20/tia-portal-skill ~/.claude/skills/tia-portal
```

## Limits, plainly

- Worked out on one installation: TIA Portal V21 on Windows 11 in a virtual machine, with trial licences.
  Everything ran against a simulated CPU 1511-1 PN. **No real controller and no real HMI panel was ever loaded.**
- Ladder and function block diagram are written as text documents: contacts, coils, compares, timers, set/reset,
  moves, math and calls are proven; simultaneous branches in GRAPH and cause-effect matrix blocks are not.
- MQTT is plain: no TLS, no login, QoS 0.
- A few steps have no interface and are done with screenshots and clicks: activating trial licences, one
  checkbox on a new HMI device, the browser's first run. `SKILL.md` lists them.
- A simulated CPU is not a plant. Check what the agent built before it goes anywhere near a real one; the skill
  tells the agent never to write to a real controller unless the user named it and asked for it.

## Not affiliated

An independent project, not made, endorsed or supported by Siemens. SIMATIC, STEP 7, TIA Portal and WinCC are
trademarks of Siemens AG. No Siemens software or files are included.

MIT licence.
