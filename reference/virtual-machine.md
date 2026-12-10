# TIA Portal and PLCSIM Advanced in a virtual machine: what it took

Everything in this skill was worked out in one Windows 11 guest on a KVM host (Proxmox VE). Siemens lists only
VMware and Hyper-V for virtual machines, so this is an unsupported setup that works. Each line below cost a
failure first; the symptom is given so that you recognise it. On VMware or Hyper-V some of it may not apply:
**untested**.

## The machine

| Setting | Value | Why |
|---|---|---|
| Virtual CPUs | 8 | With 4 the simulated CPU in RUN takes the machine: the guest agent stops answering for up to two minutes and commands time out |
| Memory | 16 GB | TIA Portal, the simulator and the WinCC Unified runtime together. Memory ballooning on or off made no difference |
| Disk | 128 GB | TIA Portal with WinCC Unified and PLCSIM takes about 33 GB, the installers another 17 GB |
| Display | 1600x1200, scaling 100 % | Clicks by coordinates and screenshots depend on it (`scripts/win/disp.ps1`); a fresh guest came up at 1024x768 |

## The time base (the simulated CPU ends itself at RUN without it)

Symptom: the instance goes to RUN and is Off at once or within 30 s; no Windows error event; TIA says "The online
connection ... could not be established after loading"; a crash dump of 2 to 8 GB per fault under
`Documents\Siemens\Simatic\Simulation\Runtime\Persistence\<instance>\CrashDump` (delete them: they fill the disk).
Six of six tries, two firmware versions, also with an empty program.

What cured it, set on the hypervisor for this guest:

- an invariant time stamp counter passed to the guest: CPU type `host` with the flag `+invtsc`;
- the Hyper-V enlightenment `hv_frequencies`;
- the virtual CPUs kept on fixed physical cores (CPU affinity).

All three were set in one step: which of them alone would do is **untested**. Three further Hyper-V flags tried
at the same time hung the boot and were taken out again.

## Windows in the guest

- **Memory integrity (VBS / HVCI) off.** Windows 11 switched it on by itself during the first day. Windows then
  runs its own hypervisor inside the virtual machine, and the whole guest froze under load. Check:
  `(Get-CimInstance -Namespace root\Microsoft\Windows\DeviceGuard -ClassName Win32_DeviceGuard).VirtualizationBasedSecurityStatus`
  must be 0. What was done here: registry values `Enabled` = 0 under
  `HKLM\SYSTEM\CurrentControlSet\Control\DeviceGuard\Scenarios\HypervisorEnforcedCodeIntegrity` and
  `EnableVirtualizationBasedSecurity` = 0 under `...\Control\DeviceGuard` (the switch "Memory integrity" in Windows
  Security does the first), `bcdedit /set {current} hypervisorlaunchtype off`, reboot. A snapshot taken before this carries the old state:
  check again after every rollback.
- **A user logged on at the console**, all the time: TIA Portal, the simulator's notices and the browser need a
  desktop. Switch automatic logon on, or log on by hand after every boot.
- **That user in three Windows groups**: `Siemens TIA Openness`, `PlcSimUsers`, `SIMATIC HMI`. Log off and on (or
  reboot) after adding them.
- **Openness access question**: the first program that attaches to TIA Portal gets a dialog; "Yes to all" writes an
  allow-list entry and the question does not come again (`findings.md`).
- If you send keys to the guest through the hypervisor's console: the UAC prompt sits on a separate desktop that
  those keys do not reach, until `PromptOnSecureDesktop` is set to 0.

## The simulator's network

- For an operator screen, or for anything that talks to the simulated CPU over TCP (MQTT, open communication), the
  simulator runs in TCP/IP mode on its own adapter "Siemens PLCSIM Virtual Ethernet Adapter". Give that adapter an
  address of a subnet that is not your LAN (192.168.10.2 here, the CPU 192.168.10.1) and point the access point
  S7ONLINE at it: `tia.sh net 192.168.10.2`, once per machine.
- The CPU's factory default 192.168.0.1 is often a router's address: do not leave it there.
- A broker or server for the simulated CPU listens on that adapter's address; nothing needs to be opened to the
  LAN.

## Snapshots

Take one after the installation and **before** the trial licences are started (they run 21 days from first use),
with the machine powered off. After a rollback the hypervisor settings above stay, the guest settings (memory
integrity, groups, access point) are those of the snapshot.

## What was not needed

Nested virtualization, a pass-through network card, a graphics card, a second disk.
