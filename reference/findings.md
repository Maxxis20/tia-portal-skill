# Findings

Marks: **proven** (done and checked), **seen** (observed once), **untested** (documented recipe, never run).
Version: TIA Portal V21 (2100.0.121.1), STEP 7 Professional, on Windows 11 Pro. Dated 2026-11-27 unless said.

## Silent installation

- **proven** `Start.exe /qn REBOOT=Suppress INSTALLLANGUAGE=1033 INSTALLLEVEL=Typical ONERROR=Suppress` installs TIA
  Portal as the SYSTEM account with no desktop. The manual is on the DVD: `Documents\Readme\English\PEAutoInstallenUS.pdf`.
  The same switches install WinCC Unified PC RT and S7-PLCSIM (which brings PLCSIM Advanced); the WinCC Unified MQTT
  add-in takes them without `INSTALLLEVEL`.
- **proven** Exit codes: 13010 = reboot needed before anything is installed (pending file renames), run again after
  the reboot; 3010 = installed, reboot needed. Every product ended with 3010.
- **proven** Result log: newest `SIA_*_summary.log` in `C:\ProgramData\Siemens\Automation\Logfiles\Setup`.
- **proven** "0 errors" is not proof after an interrupted run. A setup that was cut off and started again skips the
  after-steps of units it finds installed ("Skip executing step ... parent step was not or not successfully
  executed") and still ends with 3010 and 0 errors. One skipped step is `InstallRootCertificate.exe`; without the
  Siemens root certificates in the Windows store TIA Portal stops at start with "Signature for the following
  assemblies is not correct: Siemens.Automation.Basics.dll". Check: `Select-String 'Skip executing step'` over the
  `SIA_*.log`. Cure: `Start.exe /qn REINSTALL=ALL REBOOT=Suppress` (about 50 minutes).
- **seen** PLC simulation is not on the two TIA DVDs: S7-PLCSIM is its own download.

## Starting TIA Portal

- **proven** First start asks "Improve TIA Portal" (usage data): two buttons, then the portal view.
- **proven** TIA Portal runs as the logged-on user without elevation. A TIA Portal started elevated leaves
  `Siemens.Automation.ObjectFrame.FileStorage.Server.exe` behind; the next TIA Portal started without elevation
  then dies at `Projects.Create` (Openness: NonRecoverableException; TIA's error report: "Access is denied" in
  OpenProcess). Remove a left-over file storage server before a start (`tia.sh start` does).
- **proven** Error reports of TIA Portal: `C:\ProgramData\Siemens\Automation\Portal V21\Diagnostics\<version>\<id>\<id>.dr`
  is a zip with `ErrorReport.xml` (stack and message). The Windows event log had nothing.

## Licence

- **proven** (2026-12-26) After the 21 days: TIA Portal starts, creates empty projects, opens and saves old ones, and the
  unchanged program of an old project compiles with 0 errors. Refused: `Devices.CreateWithItem` (`LicenseNotFoundException`,
  "Necessary license 'STEP 7 Professional' is missing", for a panel 'WinCC Unified Comfort'), so `tia.sh build` and
  `tia.sh hmi` stop there; the simulated CPU's PowerOn gives "Error Code: -30, LicenseNotFound".
- **proven** Without a licence key TIA Portal starts and creates a project. The first licensed action in the window
  (Add new device) opens "Automation License Management: No valid License Key was found" with the trial keys
  (STEP 7 Professional, STEP 7 Professional combo): select one, Activate. 21 days.
- **proven** Openness does not offer the trial: `Devices.CreateWithItem` throws `LicenseNotFoundException`
  ("Necessary license 'STEP 7 Professional' is missing") until the trial was activated in the window and one device
  was added there. After that the same call works.

## Openness (the .NET interface)

- **proven** (2026-12-26) A project on a network share (UNC path): create 5 s, close 3 s, `SaveAs` of a small project with
  CPU and panel 12 s; not refused. **untested** there: compile, long sessions, a connection lost while saving.
- **proven** (2026-12-10) A helper function in a generated PowerShell file must not be named like a built-in alias:
  `function Fl(...)` is never called, `fl` is Format-List (aliases win over functions), and the call fails with
  "A positional parameter cannot be found that accepts argument ...". Others to avoid: `ft`, `fw`, `gc`, `gci`,
  `gm`, `gp`, `ls`, `rd`, `ri`, `si`, `sl`, `sp`, `iex`, `icm`. Check with `Get-Alias <name>`.
- **proven** (2026-12-26) The same trap with one letter: `function h(...)` is never called, `h` is Get-History. And
  PowerShell variables ignore case: `foreach($d in $dirs)` overwrites a `$D` set earlier; a copy script then wrote to a
  wrong folder and reported success. After a copy compare the target, not the exit code.

- **proven** DLLs: `C:\Program Files\Siemens\Automation\Portal V21\PublicAPI\V21\net48\Siemens.Engineering.*.dll`
  (Base, Step7, WinCC, WinCCUnified, Safety, ...). .NET Framework 4.8, so Windows PowerShell 5.1 can load them.
- **proven** `Add-Type -Path ...Base.dll` fails (ReflectionTypeLoadException: it lists all types and
  `Siemens.Engineering.Contract` is not there). `[Reflection.Assembly]::LoadFrom(...)` works.
- **proven** The Windows user must be in the local group `Siemens TIA Openness` (new logon after adding).
- **proven** `New-Object Siemens.Engineering.TiaPortal(WithUserInterface)` starts a TIA Portal (about 95 s on the
  lab machine). TIA then asks on its screen "Openness access: The application 'powershell.exe' ... Yes / Yes to all /
  No". Unanswered it times out and the constructor throws `EngineeringSecurityException` ("The operation has timed
  out"). "Yes" holds for that TIA Portal process. "Yes to all" has a shield: it needs elevation. **untested**
- **proven** A TIA Portal started through Openness ends when the calling process ends. So the driver keeps one
  PowerShell process alive (`win/host.ps1`) and feeds it command files.
- **proven** That TIA Portal inherits the caller's open file handles (a redirected output file stays locked as long
  as TIA runs).
- **proven** A modal dialog in the TIA window (the PLC security wizard) blocks Openness calls until it is closed.
- **proven** `GetService<T>()` from PowerShell:
  `[Siemens.Engineering.IEngineeringServiceProvider].GetMethod('GetService').MakeGenericMethod($t).Invoke($obj,@())`.
- **proven** The chain, all by Openness, 17 s for the last three steps:
  `$tia.Projects.Create(dir, name)` -> `.ap21`;
  `$tia.HardwareCatalog.Find('CPU 1511-1 PN')` -> type identifiers like `OrderNumber:6ES7 511-1AL03-0AB0/V4.1`;
  `$proj.Devices.CreateWithItem(typeId, 'PLC_1', 'PLC_1')`;
  `SoftwareContainer` service of the device item -> `PlcSoftware`;
  `$plc.ExternalSourceGroup.ExternalSources.CreateFromFile(name, 'x.scl')` then `.GenerateBlocksFromSource()` ->
  block `FB_Hello (FB, SCL)`;
  `ICompilable` service of the PlcSoftware, `.Compile()` -> `State`, `ErrorCount`, `WarningCount` and a tree of
  `Messages` (`State`, `Path`, `Description`) = the error list as text;
  `$proj.Save()`.
- **seen** A type identifier that is not in the catalog: "No hardware object found with the TypeIdentifer ...".

## Simulation: S7-PLCSIM Advanced V8.0

- **proven** API: `C:\Program Files (x86)\Common Files\Siemens\PLCSIMADV\API\8.0\Siemens.Simatic.Simulation.Runtime.Api.x64.dll`,
  loads into the same PowerShell as Openness. `SimulationRuntimeManager.RegisterInstance('name')` gives an instance
  (CPU type CPU1500_Unspecified, communication Softbus, state Off); `PowerOn(ms)` starts it (state Stop).
  The instance has `ReadBool/ReadInt16/...` and `WriteBool/...` by tag name, `Run`, `Stop`, `PowerOff`,
  `MemoryReset`, `UpdateTagList`. **untested**: reading and writing values.
- **proven** The first `PowerOn` without a licence times out ("Error Code: -11, Timeout") while a dialog waits behind
  the TIA window: "Automation License Management - PLCSIM Advanced: No valid License Key was found", trial key
  "PLCSIM Advanced", Activate; then a notice "You are currently working with a trial license ... 21 days", OK.
- **proven** With an instance powered on, TIA's download offers the PC interface `PLCSIM` (target `1 X1`) and only
  that one; without an instance it offers the network adapters.
- **proven** Load: a running instance takes more than one CPU core all the time (priority AboveNormal). On a
  4-core virtual machine the guest agent then stops answering for up to two minutes. Power the instance off when
  it is not needed; give the machine more cores.

## Download (TIA window, done by hand once)

- **proven** Ctrl+L on the selected PLC: "Extended download to device" finds "CPU-1500 Simulation" at 192.168.0.1
  over PLCSIM; Load; then "Establish connection to device: PLC_1 might not be a trustworthy device" (self-signed
  certificate): Connect; then "Load preview".
- **proven** A CPU with firmware V4.1 added with the security wizard ended early does not compile its hardware:
  "Users and roles: At least one user must have the following runtime right: Full access". Compiling the software
  alone (`ICompilable` of the PlcSoftware) does not show it. Compile the device too before a download.

## Download by Openness

- **proven** (2026-11-27, CPU 1511-1 PN V4.1 and V2.9, into PLCSIM Advanced) Hardware and software load by script:
  `DownloadProvider.Download(targetInterface, pre, post, Hardware|Software)`. Result as a message tree: "Hardware
  configuration was loaded successfully", "'Main' was loaded successfully", ... 100 to 110 s.
- **proven** TIA calls back from its own thread. PowerShell script blocks given as delegates are never called and
  the download ends with "Connect to module PLC_1 failed". The delegates must be compiled code (`Add-Type`, C#):
  `[TiaCb]` in `win/host.ps1`.
- **proven** The certificate question ("might not be a trustworthy device") does not come through the download
  delegates. It is the event `OnlineLegitimation` of `DownloadProvider.Configuration`, handler type
  `Siemens.Engineering.Online.OnlineConfigurationDelegate`; the object is a `TlsVerificationConfiguration`; set
  `CurrentSelection = Trusted`. Subscribing a second handler throws ("Error when calling method 'Subscribe'").
- **proven** Questions seen before the load: `ConsistentBlocksDownload`, `AlarmTextLibrariesDownload`,
  `UserManagementDownload` (V4.1); after it: `StartModules` (answer `StartModule`).
- **proven** (2026-12-10, PLCSIM Advanced, S7-1511) A load with `Hardware|Software`, and also with `Software` alone,
  is a consistent download of ALL blocks even when nothing changed: every data block, RETAIN or not, is back at its
  start values (a value written as 21.5 reads 21 after a load with no change; `DownloadDate` of every block is new).
  `DownloadOptions.SoftwareOnlyChanges` loads only the changed blocks, without STOP, and the unchanged data blocks
  keep their actual values (21.5 kept). A changed data block then asks `DataBlockReinitializationOrKeepActualValues`
  (`NoAction/StopPlcAndReinitialize/KeepActualValues`). `tia.sh load sw` uses it. Online compare first needs
  `OnlineProvider.GoOnline()` (`CompareToOnline` throws "not permitted in offline mode").
- **proven** (2026-12-10) A data block generated again from an unchanged source is a new block and loads with its
  start values. `TiaSources` therefore skips a source whose hash is the same as at its last import (`srchash.json`
  next to the project; `TiaSources <dir> -All` imports all). A generator should write one file per instance data
  block, without a header that lists the others, so that adding one block leaves the files of the rest unchanged.
- **proven** The target interface: walk `Configuration.Modes` -> `PcInterfaces` -> `TargetInterfaces` with
  `foreach` and take the PC interface named `PLCSIM`. `Modes.Find('PN/IE')` gives an object whose `PcInterfaces`
  is empty in PowerShell.
- **proven** Blocks "cannot be simulated" until the project option "Support simulation during block compilation"
  is on: service `Siemens.Engineering.SW.PlcSimulationSettingsProvider` of the **project**,
  `IsSimulationDuringBlockCompilationEnabled = $true`, then compile again.

## CPU security settings by Openness

- **proven** Firmware V4.1: attribute `PlcAccessControlConfiguration` of the CPU device item, default
  `EnabledWithAccessControl` (hardware compile error "At least one user must have ... Full access"); set to
  `Disabled` and the hardware compiles.
- **proven** Firmware V2.9: no such attribute. Compile errors about the password for confidential PLC data and the
  access level go away with the services of the CPU device item `PlcMasterSecretConfigurator.Unprotect()` and
  `PlcAccessLevelProvider.PlcProtectionAccessLevel = FullAccess`.
- **proven** Compile the device (`ICompilable` of the Device), not only the PlcSoftware: only that shows hardware
  errors.

## Openness access without the question

- **proven** "Yes to all" in the access question starts "TIA Portal Openness Firewall" elevated (a UAC prompt) and
  writes `HKLM\SOFTWARE\Siemens\Automation\Openness\AllowList\<exe name>\Entry` with `Path`, `DateModified`
  (`yyyy/MM/dd HH:mm:ss.fff`, UTC of the file's last write time) and `FileHash` (SHA-256 of the exe, base64).
- **proven** With that entry present the question does not come: TIA Portal started and a host attached with
  nobody at the screen.
- **untested** Writing that key yourself as administrator instead of pressing "Yes to all" (same values; the key
  name is `AllowList`, not versioned; an entry under `...\Openness\21.0\Whitelist` is ignored).
- **proven** A host process that attaches to a running TIA Portal (`TiaPortal.GetProcesses()[0].Attach()`) is asked
  again, and gets the open project back: `$tia.Projects`.

## PLCSIM Advanced: values, licence notice, virtual machines

- **proven** After a download: `UpdateTagList()`, then `TagInfos` lists `DB_Hello.Count:DInt` etc.;
  `ReadInt32('DB_Hello.Count')`, `WriteBool('DB_Hello.Enable', $false)` work in RUN (the counter climbed 521 ->
  1862 in one second and stood still after the write). Without `UpdateTagList`: "Error Code: -47, NotUpToDate".
- **proven** (examples/batchmixer) `ReadFloat` is for `Real` only: on an `LReal` member it fails with "TypeMismatch"
  (-29); `$sim.ReadDouble('G.Clock')` reads it. (Writing an LReal not tried.)
- **proven** Every power-on shows a notice "You are currently working with a trial license" in a window of its own
  behind TIA; the instance stays Off (the `PowerOn` call ends with -11 Timeout or -10 ConnectionError) until OK is
  pressed, then it boots to Stop by itself. The window shows no buttons to UI Automation and does not come to the
  front: press its button with the BM_CLICK window message (`win/dialog.ps1`).
- **proven** Instance names need more than two characters ("h2": "Error Code: -8, WrongArgument").
- **proven** A fault in the PLCSIM API can end the process that called it. Keep it in a process of its own
  (`tia.sh sim-start`), apart from the Openness host.
- **proven** In a virtual machine the simulated CPU needs a sound time base. On the lab machine (a KVM guest) it
  ended itself with an internal fault whenever it went to RUN, at once or within 30 s, with firmware V4.1 and V2.9
  and with a trivial program (6 of 6). There is no Windows error event: the instance is simply Off and TIA says
  "The online connection ... could not be established after loading". Evidence:
  `Documents\Siemens\Simatic\Simulation\Runtime\Persistence\<instance>\CrashDump\V_<fw>-<date>.dmp` plus a
  `-full.dmp` of 2 to 8 GB **per fault** (delete them: they fill the disk, and writing one stalls the machine for a
  minute). After the hypervisor was told to give the guest an invariant TSC (`+invtsc`, `hv_frequencies`) and to
  keep the virtual CPUs on fixed cores, the same CPU ran and the control loops settled. Memory ballooning made no
  difference. Siemens lists only VMware and Hyper-V for virtual machines.
- **proven** Windows 11 had switched memory integrity (VBS / HVCI) on by itself in that guest during the day
  (`Win32_DeviceGuard.VirtualizationBasedSecurityStatus` = 2, registry `WasEnabledBy` = 1). Windows then runs its
  own hypervisor inside the virtual machine; the whole guest froze under load. Check it before blaming the
  simulator: `(Get-CimInstance -Namespace root\Microsoft\Windows\DeviceGuard -ClassName Win32_DeviceGuard).VirtualizationBasedSecurityStatus`
  must be 0. **untested**: whether the simulator's fault was this alone (the time-base settings came first).

## WinCC Unified by Openness (2026-11-27)

- **proven** Licence: `Devices.CreateWithItem` of a Unified device throws `LicenseNotFoundException` ("Necessary
  license 'WinCC Unified' is missing") until the trial "WinCC Unified PC (1k) ES Trial" was activated in the TIA
  window (Add new device > PC systems > SIMATIC HMI application: the dialog comes when the folder is opened) and one
  Unified device was added there by hand.
- **proven** Catalog: `OrderNumber:6AV2 155-xxxxx-xxxx/21.0.0.0` = WinCC Unified PC RT (a PC station `System:Device.PC`
  with the rack `System:Rack.PC` and the item `HMI_RT_1`); panels e.g. `OrderNumber:6AV2 128-3KB06-0AXx/21.0.0.0`
  (MTP1000 Unified Comfort). `$tia.HardwareCatalog.Find('Unified')` lists them.
- **proven** The HMI program: `SoftwareContainer` service of the item `HMI_RT_1` -> `Siemens.Engineering.HmiUnified.HmiSoftware`
  with `Connections`, `Tags`, `TagTables`, `Screens`, `RuntimeSettings` (`StartScreen`, `ScreenResolution`), alarms, logs.
- **proven** An integrated connection (tags by name, no addresses) is made on the hardware side, not in
  `HmiSoftware.Connections` (there `Partner`, `Station`, `Node` are read-only and a created connection is not
  integrated; its driver is set with `CommunicationDriver = 'SIMATIC S7 1200/1500'`):
  1. a network card in the PC station: `$rack.PlugNew('OrderNumber:IE_CP/SW V8.2 ...', 'IE general_1', 2)` (the
     three dots belong to the identifier);
  2. a subnet: `$proj.Subnets.Create('System:Subnet.Ethernet', 'PN/IE_1')`; the `Nodes` of the `NetworkInterface`
     service of the CPU's and the card's interface items: `.ConnectToSubnet($subnet)`; give the PC node its own
     address (`SetAttribute('Address', '192.168.0.2')`: both default to 192.168.0.1);
  3. `CommunicationManagement` service of the item `HMI_RT_1`: `Connections.Create<HmiConnection>(pcNode, cpuItem,
     plcNode)` (type `Siemens.Engineering.HW.CommunicationConnections.HmiConnection`). It then shows in
     `HmiSoftware.Connections` as `HMI_Connection_<n>` with partner `PLC_1`.
  From PowerShell the three arguments must be unwrapped (`$x.PSObject.BaseObject`) or the call fails with "Object of
  type PSObject cannot be converted".
- **proven** HMI tags: `$t = $hmi.Tags.Create('Level'); $t.Connection = 'HMI_Connection_2'; $t.PlcTag = '"Tank".Level'`
  -> data type Real taken from the PLC, access mode SymbolicAccess. Without an integrated connection: "The
  controller tag ... was not found". On a connection that is not integrated only `Address` works (`%DB100.DBD0`,
  absolute, needs a data block without optimized access) and the type must be set (`DataType = 'Real'`).
- **proven** Screens: `$scr = $hmi.Screens.Create('Main'); $scr.Width = 1280; $scr.Height = 800`. Items:
  `ScreenItems.Create<T>(name)` with T from `Siemens.Engineering.HmiUnified.UI.Shapes` (HmiText, HmiRectangle,
  HmiCircle, HmiLine, HmiPolyline, ...) or `.Widgets` (HmiIOField, HmiButton, HmiBar, HmiSlider, HmiToggleSwitch,
  ...). A circle has `CenterX`, `CenterY`, `Radius` and no `Left`/`Top`; a line `X1 Y1 X2 Y2`. Text is a
  MultilingualText: set `Items[n].Text = '<body><p>...</p></body>'`. Colours are `System.Drawing.Color`.
- **proven** A property follows a tag: `item.Dynamizations.Create<TagDynamization>('ProcessValue').Tag = 'Level'`
  (`Siemens.Engineering.HmiUnified.UI.Dynamization.TagDynamization`). By script:
  `Create<ScriptDynamization>('BackColor')`, `.ScriptCode = "return Tags('PumpOn').Read() ? 0xFF00C000 : 0xFFE00000;"`,
  `.Trigger.Type = Tags`, `.Trigger.Tags = <list of tag names>`. A button:
  `button.EventHandlers.Create([HmiButtonEventType]::Tapped).Script.ScriptCode = "Tags('X').Write(true);"` (the event
  enums are in `...UI.Enum`). `$scr.Validate()` returned no findings. **untested**: all of it in a running runtime.
- **proven** The helpers `HmiItem`, `HmiBind`, `HmiScript`, `HmiEvent`, `HmiTag` (`win/host.ps1`) do the above.
- **proven** Compile: `ICompilable` of the **device** (the PC station); the item `HMI_RT_1` has none and
  `GetService` on `HmiSoftware` throws "Object does not match target type". A new Unified PC does not compile:
  "Runtime settings: The entered password does not comply ..." = "Activate encrypted transfer" is ticked with no
  password (Runtime settings > General). Openness has no property for it: untick it in the window once (double-click
  the error line to get there). After that: 0 errors.
- **proven** Windows PowerShell names are not case sensitive: `$ni = svc $it $NI` overwrites `$NI`.
- **proven** HMI simulation: select `HMI_RT_1` in the project tree of the TIA window, Ctrl+Shift+X (Online >
  Simulation > Start). TIA compiles and loads the local runtime ("Loading completed (errors: 0; warnings: 0)") and
  opens `https://<computer name>/WebRH` in the browser. First time Windows asks which browser, and Edge shows its
  first-run pages. The page says "Runtime not active. Automatic reconnect" for about a minute, then shows the start
  screen. **No login was asked.** A notice "Licenses are missing. The software will run in demo mode": Close.
  There is no Openness call for starting the simulation (searched: no type with "Simulat" for HMI).
- **proven** In the running page the script-built screen shows: the text, the I/O field, the circle with its
  script colour, the button. An I/O field without data from the CPU is hatched and shows 0.00.
- **proven** The simulated CPU for an HMI: the simulator's network mode is a setting of the whole simulator,
  `[SimulationRuntimeManager]::NetworkMode = TCPIPSingleAdapter` (while no instance runs; an instance's
  `CommunicationInterface` is read-only and then reads TCPIP). After power-on:
  `$sim.SetIPSuite(0, (New-Object ...Runtime.SIPSuite4 '192.168.10.1','255.255.255.0','0.0.0.0'), $true)`. Give the
  Windows adapter "Siemens PLCSIM Virtual Ethernet Adapter" an address in the same subnet
  (`New-NetIPAddress -InterfaceAlias 'Ethernet 2' -IPAddress 192.168.10.2 -PrefixLength 24`, as administrator); use a
  subnet that is not the office LAN (the CPU's default 192.168.0.1 is often the router). The CPU then answers ping
  and port 102.
- **proven** Download in that mode: PC interface `Siemens PLCSIM Virtual Ethernet Adapter` instead of `PLCSIM`:
  **10 s, "Success: errors 0"**, CPU in RUN. (Over Softbus the same load took 100 s and ended with "The online
  connection ... could not be established after loading".) Prefer TCP/IP mode.
- **proven** (18:29) The HMI gets its values from the simulated CPU and writes to it: the I/O field showed 58.50
  (a temperature), the circle went green (a pump's state), the button's script set a trip bit in a data block and the controller reacted (read
  back through the simulator API: pump off, valve 0 %, alarm). Three things had to be right first, each found in a log:
  1. **Windows groups.** The runtime starts its S7 driver through the scheduled task `\Siemens\RTIL\WCCILrun@PlcSimUsers`,
     which runs as "a member of the group `PlcSimUsers`" in the desktop session. Setup puts the installing user into
     `PlcSimUsers` and `SIMATIC HMI`; after a silent setup as SYSTEM the desktop user is in neither. Symptom: the
     screen shows, every field is hatched; `C:\ProgramData\Siemens\Automation\Logfiles\WinCC_Unified_PC\WCCILpmon*.Core.csv`
     says "could not start Windows Task Siemens\RTIL\WCCILrun@PlcSimUsers for WCCILS7pComDrv" and no process
     `WCCILS7pComDrv` runs. Cure: `Add-LocalGroupMember PlcSimUsers <user>`, same for `SIMATIC HMI`, log on again.
  2. **Access point.** The connection uses the access point S7ONLINE, and that pointed at `PLCSIM.TCPIP.1` (the
     simulator's internal bus; it had been saved as default interface by a download dialog). For a CPU in TCP/IP
     mode it must be the adapter: in `C:\ProgramData\Siemens\Automation\Simatic OAM\data\LogNames\S7ONLINE.xml`
     the parameter `LogDevice` = `Siemens PLCSIM Virtual Ethernet Adapter.TCPIP.1` (the device names are the files
     in `...\data\LogDevices`). Edited as administrator, then the runtime restarted. Proof of a working link:
     `Get-NetTCPConnection -RemoteAddress <cpu>` shows port 102 Established.
  3. **Addresses.** CPU node, PC station node and the Windows adapter in one subnet (192.168.10.1 / .2 / the
     adapter .2).
- **proven** Loading changes into a running simulation ("delta download") failed with "An internal error occurs
  ... changes are rolled back" while the driver was not running. Online > "Stop runtime/simulation", then start
  again, loads everything.
- **proven** Every start of the runtime shows the demo-mode notice in the page; it is a page element (Close button),
  not a Windows dialog.
- **proven** (2026-12-11) The notice reads "Error retrieving the license in WinCC Unified Runtime: Licenses are
  missing. The software will run in demo mode" and comes about a minute after `hmi-start`. It is modal: while it is
  up every click on the page goes nowhere (a HOLD pressed then was lost) and a screenshot shows the page dimmed.
  After each `hmi-start` wait for it and press Close before clicking or taking pictures.
- **proven** (2026-12-11) Moving or resizing a few items of a built screen needs no rerun of the screen's script:
  `$s = $hmi.Screens.Find('Process'); $i = $s.ScreenItems.Find('<name>'); $i.Top = 244; $proj.Save()`, then
  `hmi-start`. Make the same change in the generator, or its next run puts the item back.

## HMI device and runtime, by script (2026-11-27 evening)

- **proven** A Unified **Comfort Panel** is created by Openness:
  `$proj.Devices.CreateWithItem('OrderNumber:6AV2 128-3KB06-0AXx/21.0.0.0', 'HMI_1', 'HMI_1')` (MTP1000 Unified
  Comfort, 1280x800). It has the item `HMI_RT_1` with the `HmiSoftware` and its own PROFINET interface (node X1), so
  no network card has to be plugged: subnet, address and `Connections.Create<HmiConnection>` as for the PC station.
  It runs in the local simulation runtime like the PC station. `TiaHmi` does all of it.
- **proven** A Unified **PC station** cannot be created by Openness in V21: `CreateWithItem(<PC RT type>, 'HMI_RT_1',
  'PC-System_1')` answers "Invalid 'Name' parameter" for any item name; an empty item name, and
  `rack.PlugNew(<PC RT type>, ...)` into a station made with `Devices.Create('System:Device.PC', ...)`, end TIA
  Portal (NonRecoverableException; afterwards every call fails on a null object). Made by hand in the window it can
  then be used through Openness.
- **proven** The local runtime has a command line: `SIMATICRuntimeManager.exe -s -quiet -o <file> [-sim] -c <command>
  <value>` (in `C:\Program Files\Siemens\Automation\WinCCUnified\bin`; commands start, stop, projectlist ALL|RUNNING,
  projectstate, remove, fulldownload, deltadownload, setautostart; the usage text is inside the exe, `-?` prints
  nothing). `projectlist` gives name, device, type and project ID; `-sim -c stop <ID>` stopped the simulation
  ("processing result: stopped"). `win/rt.ps1` wraps it. In PowerShell do not call a function `RM`: `rm` is an alias
  of Remove-Item and names are not case sensitive.
- **proven** Loading the runtime cannot be done through Openness: `DownloadProvider.Download(<folder>, pre)` of the
  HMI item ends with "Download has been aborted due to an unsupported configuration ... 'Download project data to
  external storage medium'". `RHDownloadProvider` is not offered by the item. So the load is TIA's "Start
  simulation".
- **proven** "Start simulation" (Ctrl+Shift+X, or Online > Simulation > Start) acts on the device that is selected
  **in the project tree**; with only the device's editor open, or the device selected in the device view, the key
  does nothing. The tree shows nothing to UI Automation (TIA's window is 123 panes). Without item positions:
  `$hdev.ShowInEditor(View.Device)` (puts TIA into the project view), click anywhere into the tree, type the
  device's name (the tree jumps to it), then the key. `tia.sh hmi-start` does that after stopping the running
  simulation by command line; proven twice.
- **proven** Bringing a window to the front from a background process: Alt down, SetForegroundWindow, Alt up; the
  Alt leaves TIA's menu bar active and the next key combination goes to the menu: send Esc after it (`gui front`).
- **proven** The verbs `build` (49 s for a two-loop example: project, CPU, 7 blocks, compile), `sim-on <name> <address>`,
  `load` (8 s), `hmi`, `hmi-start`, `hmi-stop`, `hmi-state`, `net` on a fresh project, in that order.

## From the first fresh-agent run (2026-11-27 night)

- **seen** SCL: a variable name that ends in `_` is a syntax error and the whole block is not made (`meterBad_`: "Syntax error at letter ''").
- **seen** SCL: `Dt` and `n` as variable names are refused ("Syntax error: The specified value "Dt" is invalid");
  the source then generates no blocks and `build` leaves a project with only Main.
- **seen** A simulated CPU can come up in Run at power-on (a new instance did, once, with the default address
  192.168.0.1); `SetIPSuite` then fails with "Error Code: -39, InvalidOperatingState". **proven** `SimUp` stops
  the CPU first when the address differs; an instance with a program ended at the asked address. An empty CPU
  cannot go to Run ("-52, IsEmpty").
- **proven** Host output: only pipeline output comes back (`Write-Host` is lost). Numbers used the machine's
  language (decimal comma, a thousands separator that came out as `ÿ`); the hosts now set the invariant culture
  before each command.
- **seen** PowerShell aliases win over functions of the same name: `r` (Invoke-History), `rm`, `h`.
- **seen** `HmiText` centres its text (`HorizontalTextAlignment='Left'`); a rectangle with `ShowFillLevel` draws
  the filled part in `BackColor`.
- **seen** The demo-mode notice of the runtime page can come minutes after the page and takes the next click.

## Blocks as XML and as text documents, tags, PID_Compact (2026-11-27 night)

- **proven** `block.Export(FileInfo, ExportOptions.WithDefaults)` writes SimaticML (`<Document><Engineering
  version="V21" />...`); an SCL block of 20 lines is 37 kB. `Blocks.Import(FileInfo, ImportOptions.Override)` takes a
  hand-written file: a ladder FB with one network (`FlgNet` namespace `.../NetworkSource/FlgNet/v5`, interface
  namespace `.../SW/Interface/v5`; parts `Contact`, `Coil`, `O` with `Card` 2, `<Negated Name="operand" />`; wires
  with `Powerrail`, `IdentCon`, `NameCon`) imported and compiled first time, the same as FBD (parts `O`, `A`,
  `<Negated Name="in2" />`, `Coil`).
- **proven** `Blocks.CreateFB(name, auto, number, language)` only makes ProDiag blocks ("The action "Create block"
  only supports the programming language 'ProDiag'"): an empty ladder block comes from an import.
- **proven** Text documents ("SIMATIC SD"): `block.ExportAsDocuments(DirectoryInfo, name)` writes `<name>.s7dcl`;
  `Blocks.ImportFromDocuments(DirectoryInfo, name, ImportDocumentOptions.Override)` reads it; result has `State`
  and `Messages`. Ladder and FBD networks as text (syntax in SKILL.md) written by hand imported and compiled with
  0 errors. A document without `S7_PreferredLanguage` or `S7_EditorMode` in its header is refused.
- **proven** An OB imported as XML with `<SecondaryType>CyclicInterrupt</SecondaryType>` and number 30 is a cyclic
  interrupt block (EventClass "Cyclic interrupt", 100 ms). Importing a `.s7dcl` of the same name over it made it a
  program cycle block with number 1: the document does not carry the kind. **untested**: an SCL body inside the
  XML form; the cycle time by script.
- **proven** Tag tables: `$plc.TagTableGroup.TagTables.Create('IO')`, `.Tags.Create('Start', 'Bool', '%I0.0')`;
  `tagTable.Export(...)` gives XML. `TiaTag` does it.
- **proven** `PID_Compact` and `TON_TIME` as members of an SCL block (multi-instances), no technology object in the
  project: compiled, loaded, and on the simulated CPU the controller started with `State` 4 (manual), went to 3
  (automatic) after `Mode` = 3 and `ModeActivate` = TRUE were written, and its output climbed (7.5 % after 3 s,
  20.0 % after 8 s at set value 50, input 0, default parameters); the timer's output came after its time.
  **untested**: tuning (pretuning, fine tuning), the technology object's configuration screens.
- **proven** PowerShell again: `$b` and `$B` are one variable.

## From the second fresh-agent run, and virtual time

- **proven** `$sim.ScaleFactor` (PLCSIM Advanced, 0.01...100 by its documentation; tried 10 and 50): the CPU's
  clock ran 99 s in 10 s of wall time at 10. A load step on a temperature loop came back to
  its set value after 110 s at 1, after 11.0 s at 10, after 2.9 s at 50, lowest temperature 52.8 / 52.7 / 52.9:
  the same behaviour, sampled more coarsely from outside. CPU stayed in Run, the runtime's S7 driver stayed up.
  In the second run 38 of 67 minutes were waits for loops in real time; this is the cure.
- **proven** (2027-01-01, five examples) `SimRestart ['DB.Ticks'] ['DB.Mark' <value>]` (simulator host): STOP, then RUN, and one line with the
  proof: the counter before and after, or a mark written before the stop and gone after it, and the CPU clock. It throws when a state is not
  reached, the counter went on or the mark is still there. A test of what survives a restart passes just as well without one, so the log must show it.
  Look first whether the counter is retained: `"G".Ticks` of examples/pumpstn is, went on from 20655 to 20671 over a real restart, and was
  refused (its `results/2027-01-01-restart-control.log`); that example uses the mark. At 20 times real time a large program may not go to STOP at all (examples/pidtune); 10 times does.
- **proven** helpers on the CPU's clock: `SimSpeed`, `SimWait {cond} seconds hold`, `SimSleep` (simulator host),
  `tia.sh sim-speed`. At scale 20 a load step and its return (106 s of CPU time) took 6 s.
- **proven** (examples/batchmixer) A `SimWait { }` condition that uses a variable named `$t0`, `$el`, `$since`,
  `$cond`, `$secs` or `$hold` reads SimWait's own local of that name ("Multiple ambiguous overloads found for
  op_Subtraction"). Give values the condition needs `$global:` names.
- **proven** (examples/batchmixer) A test longer than one command may run (a full batch: up to 2.5 h of plant time,
  about 8 min at scale 20): three functions sharing `$global:` state, `<T>Start` (home state, load, start),
  `<T>Poll` (waits about 75 s of real time, answers `running`, `held` or `done`), called until `done`, then
  `<T>Check`.
- **seen, measured twice, cause not known** The simulated CPU gives its address long before it answers there: about 98 s and up to 138 s after the simulator host was started. A `load` in that time fails with "Connect to module PLC_1 failed", and starting the simulator afresh only begins the wait again. `sim-on <name> <address>` therefore waits until the CPU answers a ping, at most 240 s, and prints the seconds; `load` still tries twice.
- **seen** after `start` / `build` TIA is in the portal view: no compile list to double-click. `ShowInEditor` of
  the device brings the project view.
- **seen** `ShowFillLevel` fills from the bottom up. The runtime page sits at about x + 4, y + 82 in a 1600x1200
  screenshot with the browser maximised. An 'InputOutput' field takes click, Ctrl+A, text, Enter.

## Ladder and FBD text: calls, compare, timers (found by trying, then by XML round trip)

- **proven (compile)** in `.s7dcl`: FB call `#inst( In := .., Out => .. )`, FC call `"FC"( a := .., Ret_Val => .. )`,
  `MOVE( in :=, out1 => )`, `S_Coil` / `R_Coil`, `ADD( in1, in2, out => )`, all as guessed.
- **proven** compare and timer need a template line: `{ S7_Templates := "SrcType := Real" }` then `GT_Contact(...)`
  (ladder) or `GT(...)` (FBD); `{ S7_Templates := "time_type := Time" }` then `#tmr.TON( pt := T#5s, et => #x )`.
  Wrong guesses and their messages: `GT( ... )` in ladder and `#tmr( PT := .. )` compile to "Please select a data
  type" / "The referenced block TON_TIME no longer exists"; `GT_Real(...)` imports as a call of a block that is not
  there; `GT<Real>` and `Contact( #X > 5.0 )` are syntax errors; a timer without `et` says "Pin 'ET' connection is
  missing".
- **how the form was found**: a ladder network written as XML (`Part Name="Gt"` with `TemplateValue SrcType`,
  `Part Name="TON" Version="1.0"` with an `Instance` and `TemplateValue time_type`, the open ET pin as `OpenCon`),
  imported, exported with `TiaExport`.
- **proven on the runtime page** WinCC Unified by script: trend control (`HmiTrendControl`, its first area has one
  trend, one time axis, one value axis; `Trends.Create()`, `DataSourceY.Source = '<HMI tag>'`), alarm control with
  discrete and analog alarms (`$hmi.DiscreteAlarms.Create`, `RaisedStateTag`, `EventText.Items[0].Text =
  '<body><p>text</p></body>'`), flashing (`FlashingDynamization` on `BackColor`), `Visible` by tag, `RotationAngle`
  and `Left` by script, a spinning part from a timer in the screen's `Loaded` script, pop-up and screen change
  buttons, gauge, bar. A data log needs a storage setting first ("Database of the log must be on the same medium").
  `LinearMovement` of an item is null through Openness.

## STL, GRAPH, CEM

- **proven on the simulated CPU, a fault of every chart built with `graph.py` before 2026-12-27; build such a project again**: TIA's default leaves 49 values of a GRAPH instance data block writable for clients, besides the chart's own inputs and outputs (`pump-sequence`; read through Openness: `ExternalWritable`). ONE write of TRUE
  into `SW_MAN`, `SW_TAP`, `RT_DATA.MOP.MAN`, `RT_DATA.MOP.TAP` or `RT_DATA.MOP.HALT` of the running chart: it no longer left its step on the stop command, no alarm. Closed: `graph.py` and `graph_pattern.xml` write `ExternalWritable` = false on every member (612 of 612 in `pump-sequence`). The page test: `examples/pump-sequence/page-write/`. A page still reads them all; its 11 harmful writes
  did not arrive in `pump-sequence`, `ahu01` and `confroom` (`LastError` read right after such a write was 0 all the same). The charts of the other examples get the same attribute and were not tested with a page.
- **proven on the simulated CPU**: a chart that is held (manual, halt or step mode) takes **every stop that goes only through the chart** with it. In `ahu01` a fan fault then stopped only the fan that had it, the other one ran on, and the stop command stopped neither; what acts on the devices directly (freeze, fire, emergency stop)
  still stopped both. So a protection must act on the device, not only on the chart.
- **proven** STL: an `.awl` file through `ExternalSources.CreateFromFile` + `GenerateBlocksFromSource`, like SCL
  (load/transfer, real arithmetic, compare, call of a TON member). The source's name must carry the extension.
- **proven** `CreateFB(..., GRAPH)` and `(..., CEM)` are refused ("only supports the programming language
  'ProDiag'"), a `.s7dcl` with GRAPH says "Invalid/missing S7_Language pragma". An empty GRAPH block made once by
  hand (Add new block, language GRAPH; then a jump from the open end back to step 1, else it is inconsistent and
  cannot be exported) gave the XML pattern `scripts/graph_pattern.xml` (Graph/v6, GraphVersion 6.0).
- **proven** what a generated GRAPH XML needs: one `G7_StepPlus_V6` member per step and one
  `G7_TransitionPlus_V6` member per transition in the Static section (copies of the pattern's, with the number as
  start value of SNO / TNO); steps, transitions, connections (`Direct`, `Jump`); an alternative branch is
  `<Branch Number Type="AltBegin" Cardinality>` with `BranchRef In="0"` / `Out="n"`; an action is
  `<Action Qualifier="N"><Token Text="#Motor" /></Action>`, and every action line of a step but the last must end
  with a line break inside the token text (`&#10;`). Wrong forms and their messages: `<Token Text="N" />` plus an
  Access compiles to "Action identifier missing"; `<NewLine />` and `<Blank />` are "not supported".
- **proven on the simulated CPU** a four-step sequence from `graph.py`: start, 3 s timed step (measured 3 s),
  feedback, trip branch and abort branch back to the first step; `S_NO` and `<Step>.X` read through the simulator
  (the pattern's system members were made accessible from outside; in a block made by hand they are not).
- **proven** CEM: a block can be made by hand, but "The export of block ... is not permitted": no road.
- The action table of the GRAPH editor closes when another program takes the focus: type into it within one
  `vm.sh gui` call.

## From the air handling unit port (five languages, 1,860 source lines, 13 screens)

- **proven** One project with SCL, STL, FBD, ladder (27 networks) and a GRAPH sequence of 9 steps and 22
  transitions with a supervision in every step: 76 of 76 checks on the simulated CPU at time scale 20.
- **proven** GRAPH: three- and four-way alternative branches, Real compares, OR in transitions; a held supervision
  fault left by an `Abort` input in the supervision and a pulse on `ACK_EF` (SKILL.md).
- **proven** Ladder: a function block call directly at the power rail, eight branches joined on one wire. FBD: a
  compare wired directly to a coil, `LE` / `GE`. Source files may carry a number before the block name
  (`16_FB_Protect.s7dcl`). STL: `TITLE`, `+R`, `A` after a compare.
- **seen** SCL name `rEf` refused like `Dt`; `"$n: none"` is a PowerShell parse error (`"${n}: none"`).
- **seen** `build` 3 min 36 s; screen items 0.9 s each; `tia.sh last` fetches the output of a command that
  outlived the caller's patience.
- **seen** (2026-12-11) With the Proxmox transport a long `tia.sh run - 900 < <screen script>` ended with "guest exec
  failed ... guest-exec-status ... timeout" while the script went on in the host and finished. Check the result
  (`tia.sh last`, or the screen's item count) before running it again. (Since 2026-12-26 the message begins with
  `MAY HAVE STARTED`, exit code 121: section "The transport".)
- **seen** Times measured from outside at scale 20 are coarse (a poll every 0.8 CPU seconds; printing 15 values
  costs 2 to 3 CPU seconds): measure a duration in the program (a member that holds the step time) and read that.
  A check that sleeps a fixed second and then reads fails now and then under load: wait for the state instead.
- **seen** The CPU clock runs with the time scale: after tests at scale 20 it is hours ahead. A time program is
  tested by moving its window around the CPU's hour.
- **proven** `sim-on <other name>` powers the earlier simulated CPU off first; an instance keeps its program
  over power off and on.
- **seen** Device pop-ups opened from the page and operated (valve to Manual, +10, back to Auto; read back from
  the CPU). Not seen on the page: the flashing of an alarm step.
- **seen** The demo-mode notice swallowed a click twice: press its Close before a click that matters.

## Library symbols on a Unified screen

- **proven** `ScreenItems.Create[HmiCustomWidgetContainer](<name>, 'extended.<Symbol>')` makes a symbol of the
  Industry Graphic Library; the symbols are the `.svghmi` files under `Data\Hmi\SvgControls` of the TIA Portal
  folder, their parameters the `hmi:paramDef` lines in them. Helpers `HmiWidget`, `HmiWidgets`.
- **proven** A parameter is an entry of the item's `Interface` (`PropertyName`, `Value`); its dynamization is made
  in that entry's own `Dynamizations` under the parameter's name (tag, script, flashing). On the item itself:
  "Dynamization type not supported".
- **proven** Events of a symbol are created by name (`EventHandlers.Create('Tapped')`), not by an enum.
- **seen** On the runtime page: 36 symbols drawn, colour and icons following CPU values, a click opening a pop-up,
  rotation from a screen timer. An air handling unit overview went from 206 to 191 items.
- **untested** The project's own graphics collection (`HmiGraphicView.Graphic` takes a name; no way found to add a
  picture file by script).

## MQTT from the simulated CPU (`examples/mqtt-publish`)

- Open TCP communication works from PLCSIM Advanced in TCP/IP mode: `TCON` with a `TCON_IP_v4` (`InterfaceId` 64,
  `ConnectionType` 16#0B, `ActiveEstablished`) reached a broker on the PC's simulator adapter at the first load.
- `TRCV` with `ADHOC := TRUE`, `LEN := 0` returns whatever arrived; several MQTT packets can sit in one receive.
- A stopped broker shows as an error status of `TSEND` or `TCON`; `TDISCON`, a wait of some seconds, `TCON` again
  brings the connection back. The subscription is gone after that: subscribe again after every CONNACK.
- The simulator API cannot read a `String` of a data block ("NotSupported").
- Mosquitto 2.1 on Windows installs silently with `/S` and runs as a service that listens on the local machine only
  until `mosquitto.conf` names a listener.

## The transport (`scripts/vm.sh`), when an answer is lost

Faults found 2026-12-25 on machines of other skills that use the same transport; repaired here 2026-12-26.

- **A command could run twice.** Under load the guest agent sometimes takes a command, starts it and then stops
  answering. `vm.sh` read the silence as "not taken" and sent it again (one installer was started three times).
  Now every call of `ps`, `ui` and `pipe` carries its own token: the script first creates a file named after it and
  refuses to go on when the file is there (`ALREADY STARTED`, exit code 126). The first run goes on.
- **Quiet through every try** (six in a minute): `vm.sh` said "does not answer (the VM is off, starting or hung)",
  which reads as "nothing ran". It cannot know that, and a new call has a new token. Now `MAY HAVE STARTED`, 121; the
  same when the connection is lost during the call or the answer cannot be read. Only a refusal that
  comes before the machine is asked (no such VM, no ssh connection to the machine or the node) says `nothing was started`, 1. "VM is not
  running" is none: the node also says it when the machine goes down during the command.
- **A call could print the output of an earlier command, with exit code 0**: the guest agent keeps the result of a
  command that timed out. Now every command prints its own marker first and an answer without it is refused
  (`WRONG ANSWER`, 125). A command whose time is up ends with `TIMEOUT`, 124 (before: exit code 1, no word).
- Limits of the marker: a `pipe` script that does not parse prints none and also ends with `WRONG ANSWER`, although
  it never ran (PowerShell's error follows); a `pipe` script cannot begin with `using` or `#requires`.
- `put` writes each piece at its own offset, stops at the first piece that fails and compares a SHA-256 of the whole
  file (a size check would hide a missing piece: zeros fill it). `get` checks the size.
- `ps` and `ui` wrote every script to one file: two `ps` calls at a time could run one script twice and the other
  never, and a failed write ran the script of the call before. Now each call has its own file and stops when it
  cannot write it.
- `ui`, plain and elevated, share one start file, so only one runs at a time: `BUSY`, 125. `vm.sh stopui` ends a hung
  one by its process; stopping the scheduled task alone leaves the script running (measured on another machine).
- `tia.sh last` now says when the command ended whose output it prints: after a lost answer an older output would
  otherwise pass for the new one. The host keeps the last 20 outputs; before, the output was deleted as soon as it was
  read there, so an answer lost on the way was lost for good.
- `vm.sh key` takes key names only and the time limits digits only: both go into a root shell on the Proxmox host.
- **Over ssh on a TIA machine since 2026-12-27** (OpenSSH server of Windows, PowerShell 5.1 as its shell): commands, timeouts, scripts in the desktop session, files up to 1.5 MB, 100 of 100
  short calls right with four at a time. No answer has been lost, where the guest agent under load lost some.
- **OpenSSH on Windows can lose the end of a longer standard input**; the command there then waits for ever. Measured, five at a time: 4 kB 8 of 8 good, 16 kB 5 of 8, 40 kB 6 of 8, 140 kB 2 of 8;
  `scp` of 1.5 MB 8 of 8. So `vm.sh` sends more than 3000 bytes by `scp` as a file and the command reads that (then 32 of 32 copies of 2 to 200 kB). Shorter input, a password, stays on standard
  input and never lands on a disk there. The remote shell must be PowerShell.

## Not tested yet

Counters and other instructions as ladder text; GRAPH simultaneous branches; an SCL body in a
block's XML form; MQTT with TLS or a login (`LMQTT_Client`); TIA Portal without window; projects on a network share; a real controller or panel.

## From the office floor (examples/confroom, 2026-12-09)

- **proven** (2026-12-27) A write into a `VAR CONSTANT` ("A constant is not permitted here") stops the compile; the offline runner `sclsim.py`
  let it through until then and refuses it now, like the names. Compile in TIA before a source counts as finished.
- **proven** (2026-12-27) A variable named `fC` (the block word `FC`) gives "The specified value "fC" is invalid" and no block is made; `fF`
  beside it got the same message, while `ff` in another block compiled. The later error then names only the caller ("Tag ... not defined").
- **proven** More names refused in any case of letters: `dt`, `nT`, `ref` (with `Dt`, `n`, `rEf` from before). The
  whole block is then not made; `build` / `sources` print "Error when calling method 'GenerateBlocksFromSource'"
  and, in the long message under it, the row and the name ("The specified value "dt" is invalid").
- **proven** A variable named like a parameter of the block it is passed to (`REQ := #req`) gives "Invalid data
  type" on that line.
- **proven** MB_CLIENT (version 6.0) called from SCL as a multi-instance refused DISCONNECT and MB_MODE with "Invalid
  data type" (also with typed variables); assigning the instance's inputs before a call without them gives
  "Parameter 'REQ' has to be used". The same call in a small STL block (`CALL #mb ( REQ := ..., MB_DATA_PTR :=
  #Data, CONNECT := #Conn )`, `examples/confroom/lib/55_FB_MbCall.awl`) compiles; call that block from SCL.
- **proven** (2026-12-10) An array named `en` (any case: `EN` is the enable parameter) is refused as "Tag #en not
  defined" at every use. Names in a block are not case sensitive: a static array `t` beside an input `T` compiles in
  the declaration but every `#t[...]` gives "Invalid ARRAY tag" (it is the Real `T`). The block is made; the compile
  prints the error rows.
- **proven** (2026-12-10, scale 20) The simulator's `SystemTime` and the CPU's own time base (`RUNTIME`, what a
  program's delays count) differ: 60.4 s of RUNTIME were 59.1 s of `SystemTime`, a 900 s delay timed by
  `SystemTime` read 881.7 s. Time delays on the CPU's clock (a block that sums RUNTIME and exposes it, read by the
  test), not on `SystemTime`, or allow 2 % on the early side.
- **proven** The interface of a system FB: an FB with only `mb : MB_CLIENT;` compiled and exported with `TiaExport`
  lists every member with section, type and version. An inconsistent block cannot be exported.
- **proven** CPU time zone through Openness: `$cpu.GetAttribute('TimeOfDayLocalTimeZone')` (UInt64; a new CPU has
  22 = UTC+0 with EU daylight saving), `TimeOfDayActivateDaylightSavingTime`, `...StartMonth/Week/Weekday/
  Hour`. `$cpu.SetAttribute('TimeOfDayLocalTimeZone',[UInt64]33)` and a load: `RD_LOC_T` gives the local time of the configured zone (UTC+2 with EU daylight saving).
  A time program uses `RD_LOC_T`, not system time plus a fixed offset.
- **proven** `VAR RETAIN ... END_VAR` in an FB from an SCL source is accepted and keeps its values over CPU STOP ->
  RUN (examples/devlib test R1; a full load starts them at 0); start values per instance in
  `DATA_BLOCK "X" "FB" BEGIN Member := 1.0; END_DATA_BLOCK`.
- **proven** A second GRAPH block in one project (own block number, 101); SCL reads `"<DB>".<Step>.T` (Time) and
  `.X`, writes `ACK_EF`; a time from a variable is computed in SCL and handed in as a Bool.
- **proven** A multi-instance inside another block's instance DB is reachable from outside in SCL:
  `"AHU".fbPlant.DUCT_K := ...`.
- **proven** Field device outside the simulator's subnet: `netsh interface portproxy add v4tov4 listenaddress=<sim
  adapter address> listenport=502 connectaddress=<device> connectport=502` plus an inbound firewall rule on that
  address; the simulated CPU then connects to the adapter address. (Modbus read itself not yet run.)
- **seen** WinCC Unified: no tag prefix on screen windows, and a faceplate type cannot be made by Openness (no
  interface for it was found); a shared pop-up is items driven by scripts that build tag names at runtime.
- **seen** V21 Openness (types listed by reflection, nothing called yet): `HmiFaceplateContainer` (with `Interface`,
  `ContainedType`, `EventHandlers`), `FaceplateLibraryType` / `FaceplateLibraryTypeVersion`, and on library types
  `LibraryTypeVersion.ExportAsDocuments(dir, name, format, options)`, `LibraryType.GetSupportedExportFormats()`,
  `LibraryTypeComposition.CreateFromDocuments(dir, name, [target,] options)`. So a faceplate type might be written
  as a document once one exists to learn the format from. No shipped V21 library holds a Unified faceplate (`Lib\Sys`:
  Buttons-and-Switches, Long Functions, Monitoring-and-control-objects, PrintingSysLib; `Combining` only).
- **proven** (2026-12-10) It cannot: a Unified faceplate type made in the GUI (Libraries > Project library > Types >
  Add new type > Faceplate, device "Unified Panels / WinCC Unified PC") with a text in it has NO supported export
  format (`GetSupportedExportFormats()` empty); `ExportAsDocuments` in any format writes nothing; `Export` (XML, only
  a released version) writes the version's author, number and comment, no content. `Release(...)` and `Edit()` on
  the version work by Openness. So a faceplate type is drawn by hand in the editor or not at all; a shared pop-up
  that builds tag names at runtime is the scripted way (examples/confroom room view).

## WinCC Unified logging, trend controls, download questions (2026-12-10)

- **proven** A WinCC Unified data log can be made by Openness (`$hmi.DataLogs.Create('RoomLog')`, per tag
  `$tag.LoggingTags.Create('Log')`, which takes the first data log; trend source `'<tag>:Log'` is accepted), but the
  HMI then does not compile: first "Database of the log must be on the same medium as the main database"
  (`Settings.StorageDevice` defaults to `SDX51`), with `Default` / `Local`: "No logs are allowed if logging is
  switched off ... specifying a main database location". That location is a runtime setting that
  `$hmi.RuntimeSettings` does not expose (no storage attribute there, nor on the device items). Hand step in the
  editor: HMI device -> Runtime settings -> Storage system.
- **proven** A trend control with `Visible = false` records nothing: shown again, it starts empty. Moving it out of
  the screen (`Left` beyond the screen width) keeps it recording; move it back to show it.
- **proven** Trend time axis `OutputFormat`: only `'{T}'` gives a time (browser locale, 12 h on en-US);
  `'{t}'`, `'{HH:mm}'`, `'{0:HH:mm}'`, `'HH:mm'` print a raw number or hex. Value axis `'{F1}'` works. The "Selected
  Trend" box above the chart stays when `Legend.Visible = $false` and has no property of its own.
- **proven** (2026-12-11, examples/batchmixer) A strip (a rectangle in the screen's colour) over that box: 52 px high
  from the trend control's top for a trend with one pen (62 px cut the top axis label in half), 60 px for two pens
  (at 52 a thin line of the box still shows).
- **proven** (2026-12-11) Without logging the trend control shows only values since the runtime started (after
  `hmi-start` it is empty) and only what it saw while its screen was open: a batch run with another screen shown
  appears as one straight line from the last point to now. A trend that must show history needs logging tags.
- **proven** (2026-12-11) A device view or pop-up panel drawn over the process picture: an item that lies half under
  the panel's edge shows as a sliver beside it. Keep every item fully inside or fully outside the panel's
  rectangle; worth a check in the screen generator.
- **proven** (2026-12-11) A step value shown from a batch report record, for a step the procedure does not wait for
  (an agitator that runs on into later steps), is the value at the moment the step ended (0.6 % of 30 %, deviation
  -29 %): show "runs on" and no deviation for such steps.
- **proven** In a screen script, an HMI tag on a PLC `TIME` (e.g. a GRAPH step's `.T`) does not read as a JS number:
  give the page a `DInt` of seconds from the PLC instead.
- **seen** The download callback in `win/host.ps1` answers `DataBlockReinitialization` with
  `StopPlcAndReinitialize`: a change of an FB's interface during `tia.sh load sw` stops the CPU and puts every
  instance of it at its start values, without a further question. Save and restore operator values around such a
  load if they matter.
- **proven** `fb` and `ovl` are refused as names in SCL sources ("The specified value "fb" is invalid"). The rows
  of a failed generation are in the OUTER exception's message; `TiaSources` now prints them.

## WinCC Unified alarm acknowledgement linked to the PLC, alarm columns, multi-instance retain (2026-12-10 evening)

- **proven** A discrete alarm's `AcknowledgmentStateTag` (the HMI writes it when the alarm is acknowledged in the
  list) and `AcknowledgmentControlTag` (a rising bit acknowledges the alarm from the PLC) take a tag by name.
  The compile refuses a `Bool` tag ("The data type of the tag is not permitted for this type of alarm") and the same
  tag on two alarms ("The tag/bit combination is also used for other HMI alarms"); Openness refuses every
  `...BitNumber` other than 0 ("The number of the status bit ... is invalid"). What works: an integer PLC member
  (`Word`), one HMI tag per alarm on it (`P01_AckIn0`, `P01_AckIn1` ... all on `"P01".AckIn`), bit 0. Seen on the
  page both ways: the list's acknowledge set the PLC word (the block took it as its acknowledge and cleared it), and
  the PLC word going 0 -> 16#FFFF acknowledged the alarm in the list (`examples/devlib`, `AckIn` / `AckCtl`).
- **proven** The columns of an alarm control are `$a.AlarmView.Columns` (49 parts, `AlarmBlock` names them:
  `RaiseTime`, `Class`, `EventText`, `StateText`, `Origin`, `Area`, `ModificationTime` ...), each with `Visible`
  and `Width`. Default visible: class, origin, area, alarm text, modification time, raise time, state text: in a
  1264 px strip the text is cut. One time column, class, text, state (`StateText` needs about 190 px for
  `Incoming/Acknowledged`) fit.
- **proven** The alarm classes of Unified by Openness: `$hmi.AlarmClasses` (`Alarm`, `Warning`, ..., and `No
  Acknowledgement` with `StateMachine` `RaiseClear`); each with its `StateMachine`.
- **proven** A library FB with `VAR RETAIN` members, used as a multi-instance in a plain `VAR` section of another FB
  (`M1 : "LibMotor";`), keeps its retain members over CPU STOP -> RUN in the caller's data block (PLCSIM Advanced
  V21, optimized blocks; `examples/devlib` test R2).

## Data types, struct arrays and GRAPH jumps (2026-12-10 night, examples/batchmixer probe)

- **proven** A user data type from an SCL source (`TYPE "PStep" VERSION : 0.1 STRUCT ... END_STRUCT; END_TYPE`), used
  as `Array[1..3] of "PStep"` in a global data block (`NON_RETAIN`, `VAR ... END_VAR`) and inside an anonymous
  `Struct` array in an FB's `VAR RETAIN`; whole-struct assignment `#CR := #M[#Sel].S;`; nested start values in the
  instance data block (`M[1].S[2].V[1] := 520.0;`); a `FUNCTION "LogEv" : Void` writing the global block. The
  simulator API reads and writes the elements by name (`Rcp.M[1].S[2].V[1]`, `G.Ph[1].V[1]`); the retained counter
  went on over CPU STOP -> RUN.
- **proven** `graph.py` before this date made a transition a direct link only when it was the FIRST one written
  from its step and led to the next step in the list; a step reached only through a second alternative was
  refused by the import ("The sequencer already contains the step "Idle" without a preceding item, therefore step
  "Two" requires a preceding step"). Now each step takes its direct link from any step written before it (the step
  just before it if possible). The seven older sequences convert to the same XML as before.
- **proven** `INIT_SQ` written TRUE before the call: back to step 1 from any step. A transition from the first
  step straight into a later hold step (`T Idle -> Held : #Resume`) works. After CPU STOP -> RUN `S_NO` is 1.

- **proven** (examples/batchmixer) Two declarations in one block that differ only in letter case (`holds : Int;` and
  `holdS : Real;`) compile WITHOUT an error or warning: both names are the first variable. Symptom: a seconds
  counter that stays at a small whole number; the simulator says "DoesNotExist" for the second name. Lint your
  sources for it before the first build (lower-case every declared name per block, look for duplicates).
- **proven** `tia.sh sources` after changing a block that is a MEMBER of other blocks (a state model used as a
  multi-instance): an instance data block in another changed file is refused at import ("The interface of data type
  FB_Dose has been changed. Block could not be compiled") because the unchanged user block is only brought up to
  date by the compile that follows. The compile then reports 0 errors, but that data block kept its OLD start
  values. Run `sources` a second time for that file (change it trivially: unchanged files are skipped), then load.
  **seen** The `load sw` after it says "data blocks re-initialized" (see `StopPlcAndReinitialize` above): every
  instance of the changed FB, retained data too, is back at its start values, and a model value a test wrote right
  after that load was lost once. Home state before such a load, test inputs written again after it.
- **proven** A first-order model of an on / off valve with flow = actuator position still passed flow over the last
  5 % of travel while it reported closed, so "heating proven closed, then cooling opens" tests counted ticks with
  both flowing. A model valve must pass nothing once its closed limit switch is made.
- **proven** (offline) A ramp that starts from the actual value takes ONE sample as its start, and a wrong one moves the whole ramp: 10 K
  too high at the start of a cooling step heated the vessel by 6 K; at a restart a sample that read the target skipped the ramp. Start it
  from a copy of the value that follows by at most a rate the plant cannot reach, take a value that stands for some seconds, and let the
  controller take over only when the two agree: the bumpless start of its integral part uses the same sample (`examples/batchmixer`, D4).
- **proven** A PI following a 1 K/min heating ramp held the ramp's load in its integral part (about 65 % output) at
  the end of the ramp and pushed the vessel 2.5 K past the set value, out of the soak band for minutes. One cycle of
  tracking at `Kp x error` when the actual first enters the band (library PID: `TrkOn`, `TrkVal`) restarts the
  integral part from the proportional part alone and stopped the overshoot.
- **seen** 30 source files, 5 GRAPH sequences, 26 library devices, about 6,000 lines: 0 errors at the first build
  when every block was written against one interface contract (one global data block for everything that crosses
  blocks, device data blocks declared before the phases). A jacketed-vessel temperature loop tuned by the rule of
  thumb (8 %/K, 300 s) lagged a 1 K/min ramp by 3 K; 20 %/K and 400 s kept it within 2 K.

## From the bottling line (examples/packml, 2026-12-11)

- **proven** A String parameter of a function: `Msg : String[40]` in `VAR_INPUT` of an FC is refused at import
  ("Interface: Please remove the length specification. It is not necessary at this location"); `Msg : String;`
  works. The file then makes no block and later files fail with "Could not find type ...".
- **proven** Compile and run: DTL and `String[40]` inside a data type; `Array[0..0] of "<type>"`; `RD_LOC_T` inside
  a function; start values in `BEGIN` of a global data block; `LInt` arithmetic for a seeded random generator; a
  function with an `IN_OUT` array of a data type called inside an `IF`; members named `Fill`, `Cap`, `Pack`;
  simulator reads of multi-instance members (`FILLER.Oee.A`, `Line.LineOee.Top[1]`, `...Alarm[0].DateTime.YEAR`
  as `ReadUInt16`); a `FOR` with a `DInt` counter.
- **proven** GRAPH: 17 steps, 46 transitions, five alternatives out of one step, no actions. A command input held
  as a level walks through several steps; one-cycle pulses.
- **proven** WinCC Unified: after an interface change of an FB and a load, the running panel shows stale values of
  that FB's instance DB until the panel is compiled and loaded again (`hmi-start`). A screen timer sets
  `FillLevel` and `Width` of rectangles (bar charts). HMI tags on elements of `Array[10..16] of Bool` as discrete
  alarm triggers. **seen** button events `Down`, `Up` exist (set, not pressed).
- **seen** A `tia.sh sim` call in a shell loop once returned the output of an old TIA host command (a compile tree
  of another project) instead of its own; the project and the CPU were untouched and the repeat was right.
- **seen** The motor library's `MaxStarts` default (six per hour) would stop a machine that suspends and resumes
  often: the bottling line sets 0 on its drives.

## From the pumping stations (examples/pumpstn, 2026-12-12)

- **proven** 3,600 lines of SCL in 13 sources plus five GRAPH sequences (21 instance data blocks, generated):
  0 errors at the first build. 60 blocks, CPU 1511-1 at sim-speed 20 with a 100 ms tick: no cycle problem.
- **proven** Nested start values of multi-instance members in a generated instance DB: `Drv.OpMode := 2;` (a
  LibMotorVsd member) and `LIC.OpMode := 2;` (LibPid) start in Auto after a download. Array start values in a
  declaration with square brackets: `HF : Array[0..23] of Real := [0.60, 0.45, ...];`.
- **seen** A changed struct type used as an FB input re-initialised every instance DB of the FBs that use it on
  `load sw`; the start values of generated instance DBs whose source was not re-imported were right (read back).
- **proven** Simulator reads are not atomic with the cycle: right after writing a thermal trip into the model,
  the model's run feedback still read True and the pump's command already False (two reads straddling a tick).
  Waiting for the program's tick counter to advance by two fixed the test.
- **proven** A program time-warp (`"G".Warp`) times sim-speed 20: Warp 10 for level tolerances of 2 cm, Warp 60
  for 7 days (S10 in 39 min). Library ramps, filters and PID integral time scaled per tick by the warp.
- **seen** The "Openness access" question after a fresh TIA start is inside the TIA window (`dialog press` does
  not find it); the first host timed out, `tia.sh start` again attached after a second Yes.
- **seen** WinCC Unified: 689 HMI tags and 129 discrete alarms generated in five commands (33..77 s each),
  six screens with 74..303 items (24..83 s per part); compile reported "used tags 137" of 818 configured.

## The offline runner (`scripts/sclsim.py`, 2026-12-26)

- **seen** Two tests of the pumping stations that had run on the simulated CPU gave the same in the runner: pump start and
  stop times within 1 %, the steps of a cleaning within 3 s of model time. That is the whole comparison so far.
- **proven** on the simulated CPU 1511-1 PN, V21 (2026-12-27, a small program with run time values): `LIMIT` gives NaN when ANY of MN, IN, MX is NaN; `MIN` and `MAX`
  give NaN when either input is NaN, in Real and LReal. So LIMIT does not catch a number that is none: check with `IF NOT (x >= lo)`.
- **proven** (the same program) A sign before a power belongs to the base: `-x ** 2.0` with x = 2 is +4, not -4. `1.0 - x ** 2.0` is -3. Write `-(x ** 2.0)`.
  The runner does both the same way.
- **untested** on a CPU: a conversion out of range, a block
  input passed on as VAR_IN_OUT, `VAR RETAIN` in a global data block. The runner accepts all four.
- **proven** (runner's own test) Int wraps at 16 bit, Real has 32 bit, comparisons with NaN are false and `<>` is true, an
  index out of limits stops the program, `T_ADD` / `T_SUB` with a DTL (its calendar has 28 days in every month), TON, retained members, GRAPH steps with `.X`, `.T` and N actions.
- **proven** on the simulated CPU 1511-1 PN, V21 (2026-12-30): `Kp` and `Ti` of a controller, passed as VAR_IN_OUT (Real) to a block of optimized access (a development build of `examples/pidtune`), lost 6
  of 1223 writes made at random moments of the cycle; numbers of the same controller that were not passed on lost 0 of 1522. 3304 writes
  made always just after the end of the program lost none, so a check that waits for a new cycle before it writes does not see it. (Corrected on 2026-12-31: this line said that a read right after such a write gave the new value. That was wrong. Four of the six were read at once
  and none showed the new value; the other two were not read at once.)
- **proven** on the same CPU (2026-12-31, 20 times real time): the published `examples/pidtune` with these in-outs lost 56 of 4450 writes at random moments, the version with inputs and a write by the caller
  0 of 4225; a number of the same controller that no block writes 0 of 2224 and 0 of 2112. None of the 56 lost writes showed the new value when read at once (`examples/pidtune/results/2026-12-31-lost-writes.log`), so a lost write was already gone at the first read there; read again two cycles later all the same. `scripts/sclsim.py` copies elementary in-outs of function
  blocks since then, so `cycle_write()` shows such places offline; those of functions it still passes by reference (a CPU was not asked).

## Sources and test host (2026-12-27)

- **A file that changes a block's interface and holds its instance data block** was refused at the first `sources` ("The interface of data
  type ... has been changed"); the second pass took it. The compile in between says 0 errors, with the OLD block in the project. Read the
  `source ...` lines, not only the compile result.
- **`sources` imports changed files only.** Two files that both have a `Main` (an example's own and the one of the program it was copied into): a change in
  the first alone puts its `Main` over the other, and the rest of the program is never called. One `Main` per folder of sources.
- **Four guest calls at a time lose answers** through a Proxmox guest agent, and so does a guest busy with a simulated CPU at scale 20. Two at a time was
  reliable enough; a lost answer of a test is in the host: `tia.sh last sim`.
- **A poll at scale 20 is coarse**: a reading 0.1 s late is 2 CPU s. Set the scale to 5 or lower for the moment that is timed.
- **A mode and a manual command written in the same moment**: a block that takes over the running state when it goes to Manual (no jump) overwrites the command written in that same step. In a test, and in
  any client: the mode first, the command a cycle of the block later. It passed in one run and failed in the next.
- **The first reading after STOP to RUN is a case of its own**: a mean, a filter or a "last good value" that starts from it carries one wrong sample for as long as its time. Test it on the CPU
  with a hook of the plant model in RETAIN memory: only such a hook is still there after the start.
