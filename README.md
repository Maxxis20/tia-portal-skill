# tia-portal: a Claude skill for Siemens TIA Portal

Lets an AI coding agent (Claude Code) work in Siemens TIA Portal V21 without hand clicking: make a project from
SCL text files, add an S7-1500 CPU, compile and read the error list as text, load a simulated CPU (S7-PLCSIM
Advanced), bring it to RUN, read and write its values for tests, and build a WinCC Unified operator screen by
script and run it in the browser.

It uses the official interfaces: TIA Openness (.NET) for the engineering side and the PLCSIM Advanced API for the
simulated CPU. One PowerShell process stays attached to each; the scripts feed them commands as text and return
text. The TIA Portal window stays on the screen and shows what happens.

What is in the skill:

- `SKILL.md`: what the agent reads first: setup, the loop of verbs, SCL sources, tests by values, the operator
  screen, the few things that still need a click, the rules.
- `reference/findings.md`: every fact found out, marked proven, seen or untested, and the traps with their
  symptoms.
- `scripts/tia.sh`: the verbs (`build`, `sim-on`, `load`, `sim`, `hmi`, `hmi-start`, `run`, ...).
  `scripts/vm.sh`: the machine (PowerShell, files, screenshot, mouse and keys). `scripts/win/`: the PowerShell
  side.

## What you need

- A Windows machine with TIA Portal V21 (STEP 7 Professional, WinCC Unified), S7-PLCSIM V21 with PLCSIM
  Advanced, and for an operator screen WinCC Unified PC Runtime. Licences or the 21-day trials. No Siemens
  software is part of this repository.
- The agent either runs on that machine (Git Bash), or on another one that reaches it over ssh or through the
  guest agent of a Proxmox VM (`scripts/config.sh`).
- A user logged on at the console of that machine, member of the Windows groups `Siemens TIA Openness`,
  `PlcSimUsers` and `SIMATIC HMI`.

## Install

```bash
git clone https://github.com/Maxxis20/tia-portal-skill ~/.claude/skills/tia-portal
```

## Limits, plainly

- Worked out on one installation: TIA Portal V21 on Windows 11 in a virtual machine, with trial licences.
  Everything ran against a simulated CPU 1511-1 PN. **No real controller and no real HMI panel was ever loaded.**
- Programs are SCL from text; ladder and function block diagram as text documents are proven for contacts,
  coils, AND and OR only.
- A few steps have no interface and are done with screenshots and clicks: activating trial licences, one
  checkbox on a new HMI device, the browser's first run. `SKILL.md` lists them.
- A simulated CPU is not a plant. Check what the agent built before it goes anywhere near a real one; the skill
  tells the agent never to write to a real controller unless the user named it and asked for it.

## Not affiliated

An independent project, not made, endorsed or supported by Siemens. SIMATIC, STEP 7, TIA Portal and WinCC are
trademarks of Siemens AG. No Siemens software or files are included.

MIT licence.
