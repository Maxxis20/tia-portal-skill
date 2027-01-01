# host.ps1 - a PowerShell process that stays alive in the desktop session and runs the command files it is given.
# Two kinds (tia.sh starts them):
#   -Kind tia   attached to one TIA Portal through TIA Openness: $tia. It attaches to a TIA Portal that is already
#               running, else starts one. Helpers: svc <object> <type> (= GetService<T>()), msgs <result> (message
#               tree of a compile or download as text), [TiaCb] (answers to the questions of a download),
#               HmiItem / HmiBind / HmiScript / HmiEvent / HmiTag for WinCC Unified screens.
#   -Kind sim   the PLCSIM Advanced API: $SimMgr (SimulationRuntimeManager), $sim after SimOn <name>.
# Commands: <work>\host-<kind>\cmd\<id>.ps1 -> <id>.out, then <id>.done. Variables a command sets with $global:
# are there for the next command. A command that throws keeps the output it made before.
param([string]$Kind = 'tia', [string]$Work = 'C:\agentwork\tia', [string]$Mode = 'WithUserInterface')
$ErrorActionPreference = 'Stop'
$h = "$Work\host-$Kind"; $cmd = "$h\cmd"; New-Item -ItemType Directory -Force $cmd | Out-Null
Remove-Item "$cmd\*" -ErrorAction SilentlyContinue
function Log($m){ Add-Content "$h\host.log" ((Get-Date -Format 'HH:mm:ss') + ' ' + $m) }
function err($e){ $x = $e.Exception; while($x){ 'ERROR ' + $x.GetType().Name + ': ' + $x.Message; $x = $x.InnerException } }
Set-Content "$h\host.log" ((Get-Date -Format 'HH:mm:ss') + " start $Kind pid $PID"); Set-Content "$h\host.pid" $PID
Remove-Item "$h\host.ready","$h\host.failed" -ErrorAction SilentlyContinue
try {
  if($Kind -eq 'tia'){
    $Api = (Get-ChildItem 'C:\Program Files\Siemens\Automation\Portal V*\PublicAPI\V*\net48' | sort FullName | select -Last 1).FullName
    Get-ChildItem $Api -Filter 'Siemens.Engineering*.dll' | ? Name -notmatch 'AddIn' | % { try { [void][Reflection.Assembly]::LoadFrom($_.FullName) } catch { Log ("load failed " + $_.Exception.Message) } }
    function svc($obj, [type]$t){ [Siemens.Engineering.IEngineeringServiceProvider].GetMethod('GetService').MakeGenericMethod($t).Invoke($obj, @()) }
    function msgs($r, [switch]$All){
      $r.State.ToString() + ': errors ' + $r.ErrorCount + ', warnings ' + $r.WarningCount
      function walk($m, $i){ foreach($x in $m){
        $t = if($x.PSObject.Properties['Description']){ (($x.Path + ' ' + $x.Description).Trim()) } else { $x.Message }
        if($All -or ($x.State -notmatch 'Success|Information')){ ('  ' * $i) + $x.State + ' ' + $t }
        walk $x.Messages ($i + 1) } }
      walk $r.Messages 1 }
    $refs = [AppDomain]::CurrentDomain.GetAssemblies() | ? { $_.GetName().Name -match '^Siemens\.Engineering\.(Base|Step7)$' } | % Location
    Add-Type -ReferencedAssemblies $refs -TypeDefinition @'
using System; using System.Collections.Generic; using System.Reflection;
using Siemens.Engineering.Download; using Siemens.Engineering.Download.Configurations;
using Siemens.Engineering.Online; using Siemens.Engineering.Online.Configurations;
// Answers to what TIA Portal asks during a download. Compiled, because TIA calls these from its own thread and
// a PowerShell script block is never called there.
public static class TiaCb {
  public static List<string> Log = new List<string>();
  public static Dictionary<string,string> Pick = new Dictionary<string,string>{
    {"StopModules","StopAll"},{"AlarmTextLibrariesDownload","ConsistentDownload"},{"ConsistentBlocksDownload","ConsistentDownload"},
    {"OverwriteSystemData","Overwrite"},{"DifferentTargetConfiguration","AcceptAll"},{"InitializeMemory","AcceptAll"},
    {"ResetModule","DeleteAll"},{"StartModules","StartModule"},
    {"DataBlockReinitializationOrKeepActualValues","KeepActualValues"},{"DataBlockReinitialization","StopPlcAndReinitialize"},{"UpgradeTargetDevice","Upgrade"},{"DowngradeTargetDevice","Downgrade"} };
  static void Handle(string phase, object c){
    Type t = c.GetType(); string line = phase + ": " + t.Name;
    try { PropertyInfo m = t.GetProperty("Message"); if(m != null) line += " | " + m.GetValue(c, null); } catch {}
    try {
      PropertyInfo chk = t.GetProperty("Checked"), sel = t.GetProperty("CurrentSelection");
      if(chk != null && chk.CanWrite){ chk.SetValue(c, true, null); line += " -> Checked"; }
      else if(sel != null && sel.CanWrite){
        string[] names = Enum.GetNames(sel.PropertyType); string want;
        if(Pick.TryGetValue(t.Name, out want) && Array.IndexOf(names, want) >= 0){ sel.SetValue(c, Enum.Parse(sel.PropertyType, want), null); line += " -> " + want; }
        else line += " (left at " + sel.GetValue(c, null) + "; options " + string.Join("/", names) + ")";
      }
    } catch(Exception e){ line += " SET FAILED: " + (e.InnerException != null ? e.InnerException.Message : e.Message); }
    Log.Add(line);
  }
  public static void Pre(DownloadConfiguration c){ Handle("before", c); }
  public static void Post(DownloadConfiguration c){ Handle("after", c); }
  public static void Online(OnlineConfiguration c){
    string line = "connect: " + c.GetType().Name;
    try { TlsVerificationConfiguration t = c as TlsVerificationConfiguration;
      if(t != null){ t.CurrentSelection = TlsVerificationConfigurationSelection.Trusted; line += " | " + t.PlcName + " -> Trusted"; } else line += " (not answered)";
    } catch(Exception e){ line += " FAILED: " + (e.InnerException != null ? e.InnerException.Message : e.Message); }
    Log.Add(line);
  }
  public static DownloadConfigurationDelegate PreD(){ return new DownloadConfigurationDelegate(Pre); }
  public static DownloadConfigurationDelegate PostD(){ return new DownloadConfigurationDelegate(Post); }
  public static OnlineConfigurationDelegate OnlineD(){ return new OnlineConfigurationDelegate(Online); }
}
'@
    # ---- WinCC Unified helpers (screens are built through the object model: there is no import of a screen file) ----
    function HmiType([string]$n){ [Siemens.Engineering.HmiUnified.HmiSoftware].Assembly.GetTypes() | ? Name -eq $n | select -First 1 }
    function HmiGen($coll, [type]$t, [object[]]$a){ ($coll.GetType().GetMethods() | ? { $_.Name -eq 'Create' -and $_.IsGenericMethod -and $_.GetParameters().Count -eq $a.Count } | select -First 1).MakeGenericMethod($t).Invoke($coll, $a) }
    function HmiSet($x, [hashtable]$p){ foreach($k in $p.Keys){ $v = $p[$k]; $pi = $x.GetType().GetProperty($k)
        if(-not $pi){ throw "$($x.GetType().Name) has no property '$k'. It has: " + (($x.GetType().GetProperties() | ? CanWrite | % Name) -join ', ') }
        if($pi.PropertyType.Name -eq 'MultilingualText'){ foreach($i in $pi.GetValue($x, $null).Items){ $i.Text = '<body><p>' + $v + '</p></body>' } }
        elseif($pi.PropertyType -eq [Drawing.Color]){ $pi.SetValue($x, [Drawing.ColorTranslator]::FromHtml([string]$v), $null) }
        elseif($pi.PropertyType.IsEnum){ $pi.SetValue($x, [Enum]::Parse($pi.PropertyType, [string]$v), $null) }
        else { $pi.SetValue($x, [Convert]::ChangeType($v, $pi.PropertyType), $null) } } }
    # HmiItem <screen> <type> <name> @{ Left=..; Top=..; Width=..; Height=..; Text='..'; BackColor='#RRGGBB' ... }
    #   types: HmiText HmiRectangle HmiCircle (CenterX CenterY Radius) HmiLine (X1 Y1 X2 Y2) HmiIOField HmiButton HmiBar ...
    function HmiItem($screen, [string]$type, [string]$name, [hashtable]$p = @{}){ $x = HmiGen $screen.ScreenItems (HmiType $type) @($name); HmiSet $x $p; $x }
    # HmiBind <item> <property> <hmi tag>: the property shows the tag (an I/O field: property ProcessValue)
    # a property of the item itself, or (library widget) one of its parameters: where its dynamization goes
    function HmiDyn($x, [string]$prop){ if($x.GetType().GetProperty($prop)){ return ,$x.Dynamizations }
        $q = $null; if($x.GetType().GetProperty('Interface')){ $q = $x.Interface | ? PropertyName -eq $prop }
        if(-not $q){ throw "$($x.Name) has no property or parameter '$prop'" }; return ,$q.Dynamizations }
    function HmiBind($x, [string]$prop, [string]$tag){ (HmiGen (HmiDyn $x $prop) (HmiType 'TagDynamization') @($prop)).Tag = $tag }
    # HmiScript <item> <property> <javascript> <tags...>: the property is what the script returns; it runs when a tag changes
    function HmiScript($x, [string]$prop, [string]$code, [string[]]$tags){ $d = HmiGen (HmiDyn $x $prop) (HmiType 'ScriptDynamization') @($prop); $d.ScriptCode = $code
        if($tags){ $d.Trigger.Type = [Enum]::Parse((HmiType 'TriggerType'), 'Tags'); $d.Trigger.Tags = (New-Object 'Collections.Generic.List[string]' (,[string[]]$tags)) } }
    # HmiWidget <screen> <widget> <name> @{ Left=..; Top=..; Width=..; Height=..; <parameter>=.. }: a ready symbol of
    #   the Industry Graphic Library (pump, valve, motor, tank, pipe ...). <widget> is the file name without
    #   extension under Data\Hmi\SvgControls of the TIA Portal folder (HmiWidgets lists them, HmiWidgets Pump the
    #   parameters of those that match). Colours '#RRGGBB', enum parameters by number.
    function HmiWidget($screen, [string]$widget, [string]$name, [hashtable]$p = @{}){ if($widget -notlike '*.*'){ $widget = 'extended.' + $widget }
        $x = HmiGen $screen.ScreenItems (HmiType 'HmiCustomWidgetContainer') @($name, $widget); $own = @{}
        foreach($k in $p.Keys){ if($x.GetType().GetProperty($k)){ $own[$k] = $p[$k]; continue }
            $q = $x.Interface | ? PropertyName -eq $k; if(-not $q){ throw "$widget has no parameter '$k'. It has: " + (($x.Interface | % PropertyName) -join ', ') }
            $v = $p[$k]; if($q.Value -is [Drawing.Color]){ $q.Value = [Drawing.ColorTranslator]::FromHtml([string]$v) } elseif($q.Value -is [bool]){ $q.Value = [bool]$v } elseif($q.Value -is [string]){ $q.Value = [string]$v } else { $q.Value = $v } }
        HmiSet $x $own; $x }
    function HmiWidgets([string]$like = ''){ $r = (Split-Path (Split-Path ([Diagnostics.Process]::GetProcessesByName('Siemens.Automation.Portal') | select -First 1).Path)) + '\Data\Hmi\SvgControls'
        $f = Get-ChildItem $r -Recurse -Filter *.svghmi
        if(-not $like){ return ($f | Group-Object { $_.Directory.Name } | % { $_.Name + ': ' + (($_.Group | % BaseName) -join ' ') }) }
        foreach($x in ($f | ? BaseName -like "*$like*")){ $t = Get-Content $x.FullName -Raw
            $x.Directory.Name + '\' + $x.BaseName + ': ' + (([regex]::Matches($t, '<hmi:paramDef\s+name="(\w+)"\s+type="(\w+)"\s+default="([^"]*)"') | % { $_.Groups[1].Value + '(' + $_.Groups[2].Value + ')=' + $_.Groups[3].Value }) -join ', ')
            $e = [regex]::Matches($t, '(?s)<hmi:paramDef name="(\w+)" type="enum".*?</hmi:paramDef>') | % { $_.Groups[1].Value + ': ' + (([regex]::Matches($_.Value, 'enum-member name="([^"]+)" value="(\d+)"') | % { $_.Groups[2].Value + ' ' + $_.Groups[1].Value }) -join ', ') }; if($e){ '  ' + ($e -join ' | ') } } }
    # HmiEvent <item> <event> <javascript>: e.g. HmiEvent $button Tapped "Tags('X').Write(true);"
    function HmiEvent($x, [string]$event, [string]$code){ $et = $null; try { $et = HmiType ($x.GetType().Name + 'EventType') } catch { }
        $h = if($et){ $x.EventHandlers.Create([Enum]::Parse($et, $event)) } else { $x.EventHandlers.Create($event) }; $h.Script.ScriptCode = $code }   # a library widget names its events by text
    # HmiTag <hmi software> <name> <plc tag, e.g. '"DB".Member'> [connection]: an HMI tag on the integrated connection
    function HmiTag($hmi, [string]$name, [string]$plcTag, [string]$conn){ if(-not $conn){ $conn = ($hmi.Connections | ? Partner | select -First 1).Name }; $t = $hmi.Tags.Find($name); if(-not $t){ $t = $hmi.Tags.Create($name) }; $t.Connection = $conn; $t.PlcTag = $plcTag; $t }
    # ---- whole steps (tia.sh build / load / hmi call these) ----------------------------------------------------------
    $global:TNet = [Siemens.Engineering.HW.Features.NetworkInterface]
    function TiaNodes($items){ foreach($it in $items){ $f = svc $it $TNet; if($f){ foreach($n in $f.Nodes){ $n } }; TiaNodes $it.DeviceItems } }
    # TiaBuild <name> <folder with *.scl> [cpu type identifier] [cpu address]: a new project with one CPU, its
    # protection off (a simulated lab CPU), the sources as blocks, compiled and saved. Sets $proj $dev $cpu $plc.
    function TiaBuild([string]$name, [string]$src, [string]$cpuType = 'OrderNumber:6ES7 511-1AK02-0AB0/V2.9', [string]$ip = '192.168.10.1', [string]$dir = "$env:USERPROFILE\Documents\Automation"){
      $d = New-Object IO.DirectoryInfo $dir; if(-not $d.Exists){ $d.Create() }
      foreach($p in @($tia.Projects)){ $p.Close() }
      $global:proj = $tia.Projects.Create($d, $name); 'project ' + $proj.Path.FullName
      (svc $proj ([Siemens.Engineering.SW.PlcSimulationSettingsProvider])).IsSimulationDuringBlockCompilationEnabled = $true
      $global:dev = $proj.Devices.CreateWithItem($cpuType, 'PLC_1', 'PLC_1'); $global:cpu = $dev.DeviceItems | ? Name -eq 'PLC_1'
      if($cpu.GetAttributeInfos() | ? Name -eq 'PlcAccessControlConfiguration'){ $v = $cpu.GetAttribute('PlcAccessControlConfiguration'); $cpu.SetAttribute('PlcAccessControlConfiguration', [Enum]::Parse($v.GetType(), 'Disabled')) }
      else { (svc $cpu ([Siemens.Engineering.HW.Features.PlcMasterSecretConfigurator])).Unprotect(); (svc $cpu ([Siemens.Engineering.HW.Features.PlcAccessLevelProvider])).PlcProtectionAccessLevel = [Siemens.Engineering.HW.PlcProtectionAccessLevel]::FullAccess }
      (TiaNodes $dev.DeviceItems | select -First 1).SetAttribute('Address', $ip)
      $global:plc = (svc $cpu ([Siemens.Engineering.HW.Features.SoftwareContainer])).Software
      TiaSources $src; TiaCompile; $proj.Save(); 'saved'
    }
    # TiaSources <folder> [-All]: every *.scl, *.awl, *.xml, *.s7dcl there, in name order, becomes blocks (a block of the
    # same name is replaced). A file whose text is the same as at its last import into this project is skipped (hashes in
    # srchash.json next to the project): its blocks stay as they are, so a data block keeps its actual values in the CPU
    # at the next load. A regenerated data block is a new block and loads with its start values. -All imports every file.
    function TiaSources([string]$src, [switch]$All){
      $hf = Join-Path $proj.Path.DirectoryName 'srchash.json'; $hs = @{}
      if(-not $All -and (Test-Path $hf)){ (Get-Content $hf -Raw | ConvertFrom-Json).PSObject.Properties | % { $hs[$_.Name] = [string]$_.Value } }
      $kept = @(); $global:SrcMissed = @()
      foreach($f in Get-ChildItem $src | ? Extension -in '.scl','.awl','.xml','.s7dcl' | sort Name){
        $h = (Get-FileHash $f.FullName -Algorithm SHA256).Hash
        $there = if($f.Extension -in '.scl','.awl'){ [bool]$plc.ExternalSourceGroup.ExternalSources.Find($f.Name) } else { $true }   # xml/s7dcl: file name is not the block name
        if($there -and $hs[$f.Name] -eq $h){ $kept += $f.Name; continue }
        $hs.Remove($f.Name)
        try {
          if($f.Extension -in '.scl','.awl'){   # SCL or STL source: every block in the file
            $old = $plc.ExternalSourceGroup.ExternalSources.Find($f.Name); if($old){ $old.Delete() }
            [void]$plc.ExternalSourceGroup.ExternalSources.CreateFromFile($f.Name, $f.FullName).GenerateBlocksFromSource(); 'source ' + $f.Name + ': blocks generated' }
          elseif($f.Extension -eq '.xml'){      # one block in TIA's XML form (ladder, FBD, an OB of another kind)
            $r = $plc.BlockGroup.Blocks.Import((New-Object IO.FileInfo $f.FullName), [Siemens.Engineering.ImportOptions]::Override); 'xml ' + $f.Name + ': ' + (($r | % { $_.Name + ' (' + $_.ProgrammingLanguage + ')' }) -join ', ') }
          else {                                # one block as a text document (.s7dcl): ladder and FBD as text
            $r = $plc.BlockGroup.Blocks.ImportFromDocuments($f.Directory, $f.BaseName, [Siemens.Engineering.SW.ImportDocumentOptions]::Override)
            'document ' + $f.Name + ': ' + $r.State; if("$($r.State)" -ne 'Success'){ $r.Messages | % { '  ' + $_.Message }; $global:SrcMissed += $f.Name; continue } }   # no hash kept: the next call takes it again
          $hs[$f.Name] = $h }
        catch { $global:SrcMissed += $f.Name; $e = $_.Exception; $m = ''; while($e){ if($e.Message.Length -gt $m.Length){ $m = $e.Message }; $e = $e.InnerException }   # the rows are in an outer one
          'source ' + $f.Name + ': ' + (($m -replace '\s+', ' ') -replace ' (Row \d+:)', "`n  `$1") } }
      $o = [ordered]@{}; foreach($k in ($hs.Keys | sort)){ $o[$k] = $hs[$k] }; ConvertTo-Json $o | Set-Content $hf
      if($kept.Count){ 'unchanged, kept (' + $kept.Count + '): ' + ($kept -join ' ') }
      'blocks: ' + (($plc.BlockGroup.Blocks | % { $_.Name + ' (' + $_.GetType().Name + ')' }) -join ', ') }
    # TiaExport <block> <folder>: the block as <name>.xml and as text document <name>.s7dcl (to read, or as a pattern)
    function TiaExport([string]$name, [string]$dir){ $bk = $plc.BlockGroup.Blocks.Find($name); if(-not $bk){ "no block $name"; return }
      [void](New-Item -ItemType Directory -Force $dir); Remove-Item "$dir\$name.xml","$dir\$name.s7dcl" -ErrorAction SilentlyContinue
      $bk.Export((New-Object IO.FileInfo "$dir\$name.xml"), [Siemens.Engineering.ExportOptions]::WithDefaults)
      try { [void]$bk.ExportAsDocuments((New-Object IO.DirectoryInfo $dir), $name) } catch { 'no text document: ' + $_.Exception.InnerException.Message }
      Get-ChildItem $dir -Filter "$name.*" | % { $_.FullName } }
    # TiaTag <name> <type> <address> [table]: a PLC tag (%I0.0, %Q0.0, %IW64, %M10.0) in a tag table (made if missing)
    function TiaTag([string]$name, [string]$type, [string]$addr, [string]$table = 'IO'){ $tt = $plc.TagTableGroup.TagTables.Find($table); if(-not $tt){ $tt = $plc.TagTableGroup.TagTables.Create($table) }
      $o = $tt.Tags.Find($name); if($o){ $o.Delete() }; $t = $tt.Tags.Create($name, $type, $addr); $t.Name + ' ' + $t.DataTypeName + ' ' + $t.LogicalAddress }
    # TiaCompile [device]: hardware and software of the device (default: the CPU's), result as text. Source files that the last TiaSources could not
    # import are named after it: the compile knows nothing of them and says errors 0
    function TiaCompile($device = $dev){ 'compile ' + $device.Name + ':'; msgs ((svc $device ([Siemens.Engineering.Compiler.ICompilable])).Compile())
      if($SrcMissed -and $device -eq $dev){ 'ERROR not imported (' + @($SrcMissed).Count + '), so not in the compile above: ' + ($SrcMissed -join ' ') } }
    # TiaLoad: hardware and software into the simulated CPU that is powered on (network adapter of the simulator
    # when the simulator is in TCP/IP mode, else its internal bus), CPU started afterwards
    # TiaLoad -Soft: software, only the changes (SoftwareOnlyChanges); data blocks that did not change keep their actual
    # values, a changed one is asked as 'reinitialize or keep actual values' -> KeepActualValues. Without -Soft:
    # hardware and software, a consistent download of all blocks: every data block starts from its start values.
    function TiaLoad([switch]$Soft) {
      [TiaCb]::Log.Clear(); $dl = svc $cpu ([Siemens.Engineering.Download.DownloadProvider])
      if(-not $global:TrustD){ $global:TrustD = [TiaCb]::OnlineD() }
      try { $dl.Configuration.add_OnlineLegitimation($TrustD) } catch { }
      $target = $null; $via = ''
      foreach($want in 'Siemens PLCSIM Virtual Ethernet Adapter', 'PLCSIM'){ foreach($m in $dl.Configuration.Modes){ foreach($p in $m.PcInterfaces){ if(-not $target -and $p.Name -eq $want){ foreach($t in $p.TargetInterfaces){ if(-not $target){ $target = $t; $via = $p.Name } } } } } }
      if(-not $target){ 'no simulated CPU to load: power one on first (tia.sh sim-on). Interfaces offered: ' + (($dl.Configuration.Modes | % { $_.PcInterfaces | % Name }) -join ', '); return }
      $opt = if($Soft){ [Siemens.Engineering.Download.DownloadOptions]::SoftwareOnlyChanges }
             else { [Siemens.Engineering.Download.DownloadOptions]::Hardware -bor [Siemens.Engineering.Download.DownloadOptions]::Software }
      $sw = [Diagnostics.Stopwatch]::StartNew()
      # the first load after a power-on can fail with "Connect to module ... failed" although the CPU answers: once more
      foreach($try in 1, 2){
        $out = @(try { $r = $dl.Download($target, [TiaCb]::PreD(), [TiaCb]::PostD(), $opt); ('load over ' + $via + ' ({0:n0} s):' -f $sw.Elapsed.TotalSeconds); msgs $r } catch { err $_ })
        if($try -eq 1 -and (($out -join ' ') -match 'Connect to module .* failed')){ 'no connection at the first try, loading once more'; Start-Sleep 5; [TiaCb]::Log.Clear(); $sw.Restart() } else { break } }
      $out
      'questions answered: ' + (([TiaCb]::Log) -join ' ; ')
    }
    # TiaHmi [hmi address] [name] [type]: a WinCC Unified Comfort Panel (default MTP1000, 1280x800) on one subnet
    # with the CPU and an integrated connection to it. Sets $hdev and $hmi (the HMI program: Tags, Screens,
    # RuntimeSettings). A panel, because a Unified PC station cannot be made through Openness (TIA Portal dies).
    function TiaHmi([string]$ip = '192.168.10.2', [string]$name = 'HMI_1', [string]$type = ''){
      $global:hdev = $proj.Devices | ? Name -eq $name | select -First 1
      if(-not $hdev){ if(-not $type){ $type = @($tia.HardwareCatalog.Find('MTP1000 Unified Comfort')) | sort TypeIdentifier | select -Last 1 | % TypeIdentifier }
        $global:hdev = $proj.Devices.CreateWithItem($type, $name, $name) }
      $item = $hdev.DeviceItems | ? { try { [bool](svc $_ ([Siemens.Engineering.HW.Features.SoftwareContainer])) } catch { $false } } | select -First 1
      $global:hmi = (svc $item ([Siemens.Engineering.HW.Features.SoftwareContainer])).Software
      $pn = TiaNodes $dev.DeviceItems | select -First 1; $hn = TiaNodes $hdev.DeviceItems | select -First 1
      $sn = $proj.Subnets | select -First 1; if(-not $sn){ $sn = $proj.Subnets.Create('System:Subnet.Ethernet', 'PN/IE_1') }
      if(-not $pn.ConnectedSubnet){ $pn.ConnectToSubnet($sn) }; if(-not $hn.ConnectedSubnet){ $hn.ConnectToSubnet($sn) }
      $hn.SetAttribute('Address', $ip)
      if(-not ($hmi.Connections | ? Partner)){ $cm = svc $item ([Siemens.Engineering.HW.Features.CommunicationManagement])
        [void]$cm.Connections.GetType().GetMethod('Create').MakeGenericMethod([Siemens.Engineering.HW.CommunicationConnections.HmiConnection]).Invoke($cm.Connections, [object[]]@($hn.PSObject.BaseObject, $cpu.PSObject.BaseObject, $pn.PSObject.BaseObject)) }
      'HMI ' + $hdev.Name + ' / ' + $item.Name + ', address ' + $hn.GetAttribute('Address') + ', connection ' + (($hmi.Connections | ? Partner | % { $_.Name + ' -> ' + $_.Partner }) -join ', ')
    }
    # TiaVars: $dev $cpu $plc (the first CPU) and $hdev $hmi (the HMI device) of the open project
    function TiaVars { $global:dev = $null; $global:hdev = $null
      foreach($d in $proj.Devices){ foreach($it in $d.DeviceItems){ try { $sw = (svc $it ([Siemens.Engineering.HW.Features.SoftwareContainer])).Software } catch { $sw = $null }
        if($sw -and $sw.GetType().Name -eq 'PlcSoftware' -and -not $dev){ $global:dev = $d; $global:cpu = $it; $global:plc = $sw }
        if($sw -and $sw.GetType().Name -eq 'HmiSoftware'){ $global:hdev = $d; $global:hmi = $sw } } }
      'project ' + $proj.Name + ': CPU ' + $(if($dev){ $cpu.Name } else { '-' }) + ', HMI ' + $(if($hdev){ $hdev.Name } else { '-' }) }
    # TiaOpen <path of the .ap21 file>: open a project (others are closed) and set the variables
    function TiaOpen([string]$path){ foreach($p in @($tia.Projects)){ $p.Close() }; $global:proj = $tia.Projects.Open((New-Object IO.FileInfo $path)); TiaVars }
    $run = @([Siemens.Engineering.TiaPortal]::GetProcesses())
    if($run.Count){ Log ('attaching to the running TIA Portal, pid ' + $run[0].Id); $global:tia = $run[0].Attach() }
    else { Log 'starting TIA Portal (answer the Openness access question on the screen if it shows)'; $global:tia = New-Object Siemens.Engineering.TiaPortal ([Siemens.Engineering.TiaPortalMode]::$Mode) }
    $global:proj = $tia.Projects | select -First 1
    if($proj){ [void](TiaVars) }
    Log ('ready, TIA pid ' + $tia.GetCurrentProcess().Id + $(if($proj){ ', project ' + $proj.Name }))
  } else {
    $dll = (Get-ChildItem 'C:\Program Files (x86)\Common Files\Siemens\PLCSIMADV\API\*\Siemens.Simatic.Simulation.Runtime.Api.x64.dll' | sort { [version]$_.Directory.Name } | select -Last 1).FullName
    [void][Reflection.Assembly]::LoadFrom($dll)
    $global:SimMgr = [Siemens.Simatic.Simulation.Runtime.SimulationRuntimeManager]
    # SimOn <name>: the instance of that name (made if missing), powered on. The power-on call itself may end with an
    # error while a licence notice waits on the screen (tia.sh sim-on answers it); the state tells the truth.
    # With an address the simulator is switched to TCP/IP mode (needed for an HMI; the load is also much faster).
    function SimOn([string]$name, [int]$ms = 60000, [string]$ip = ''){
      if($ip -and $SimMgr::NetworkMode -ne 'TCPIPSingleAdapter'){ $SimMgr::NetworkMode = [Enum]::Parse($SimMgr::NetworkMode.GetType(), 'TCPIPSingleAdapter') }
      # one simulated CPU at a time: another instance left in Run would keep the same address
      if($global:sim -and $global:sim.Name -ne $name -and $global:sim.OperatingState -ne 'Off'){ try { $global:sim.PowerOff(); 'powered off: ' + $global:sim.Name } catch { } }
      if(-not $global:sim -or $global:sim.Name -ne $name){ $global:sim = if($SimMgr::RegisteredInstanceInfo | ? Name -eq $name){ $SimMgr::CreateInterface($name) } else { $SimMgr::RegisterInstance($name) } }
      if($sim.OperatingState -eq 'Off'){ try { [void]$sim.PowerOn($ms) } catch { 'PowerOn: ' + $_.Exception.InnerException.Message } }
      'state: ' + $sim.OperatingState }
    # SimUp [address] [seconds] [seconds]: wait until the CPU has booted, give it its address (TCP/IP mode), report; then wait until it
    # answers a ping there: it says its address long before (seen: up to 140 s), and a load before that fails
    function SimUp([string]$ip = '', [int]$secs = 90, [int]$netSecs = 240){
      $end = (Get-Date).AddSeconds($secs); while($sim.OperatingState -in 'Off','Booting' -and (Get-Date) -lt $end){ Start-Sleep 1 }
      # the address can be set in Stop only; an instance may come up in Run (seen with a new instance)
      if($ip -and $sim.OperatingState -eq 'Run' -and (($sim.ControllerIP) -join ',') -ne $ip){ $sim.Stop(); $e2 = (Get-Date).AddSeconds(20); while($sim.OperatingState -ne 'Stop' -and (Get-Date) -lt $e2){ Start-Sleep -Milliseconds 300 } }
      if($ip -and $sim.OperatingState -notin 'Off','Booting' -and (($sim.ControllerIP) -join ',') -ne $ip){ try { $sim.SetIPSuite(0, (New-Object Siemens.Simatic.Simulation.Runtime.SIPSuite4 $ip, '255.255.255.0', '0.0.0.0'), $true) } catch { 'ERROR the address was not set: ' + $_.Exception.InnerException.Message } }
      try { $sim.UpdateTagList() } catch { }
      'state: ' + $sim.OperatingState + ' | mode ' + $sim.CommunicationInterface + $(if($ip){ ' | address ' + (($sim.ControllerIP) -join ',') })
      if($ip -and $sim.OperatingState -notin 'Off','Booting'){ $t0 = Get-Date; $ok = 0
        while($ok -lt 3 -and ((Get-Date) - $t0).TotalSeconds -lt $netSecs){
          $r = try { "$((New-Object Net.NetworkInformation.Ping).Send($ip, 1000).Status)" } catch { '' }
          if($r -eq 'Success'){ $ok++ } else { $ok = 0 }; Start-Sleep -Milliseconds 500 }
        $n = [int]((Get-Date) - $t0).TotalSeconds; $up = [int]((Get-Date) - (Get-Process -Id $PID).StartTime).TotalSeconds
        if($ok -ge 3){ "network: $ip answers, waited $n s, $up s after the start of this host" } else { "ERROR network: $ip does not answer, waited $n s: a load will fail (is the Windows adapter of the simulator in the same subnet? tia.sh net)" } } }
    # SimSpeed [factor]: the CPU's time against the wall clock (1 = real time; 20 is good for tests of slow loops)
    function SimSpeed([double]$f = 0){ if($f -gt 0){ $sim.ScaleFactor = $f }; 'time scale ' + $sim.ScaleFactor }
    # SimWait {condition} [seconds = 300] [hold = 5]: waits, on the CPU's clock, until the condition has been true
    # for <hold> seconds without a break. Returns the CPU seconds until it became true, or -1 after <seconds>.
    function SimWait([scriptblock]$cond, [double]$secs = 300, [double]$hold = 5){
      $t0 = $sim.SystemTime; $since = $null
      while($true){ $el = ($sim.SystemTime - $t0).TotalSeconds
        if(& $cond){ if($null -eq $since){ $since = $el }; if($el - $since -ge $hold){ return [Math]::Round($since, 1) } } else { $since = $null }
        if($el -gt $secs){ return -1 }
        Start-Sleep -Milliseconds 40 } }
    # SimSleep <seconds>: that many seconds of the CPU's time
    function SimSleep([double]$secs){ $t0 = $sim.SystemTime; while(($sim.SystemTime - $t0).TotalSeconds -lt $secs){ Start-Sleep -Milliseconds 40 } }
    # SimRestart ['DB.Ticks'] ['DB.Mark' <value>]: CPU STOP -> RUN, and proof that it happened, printed as one line (also in $SimRestartSaid).
    # DB.Ticks: a DInt, Real or LReal that only rises while the program runs and is NOT retentive: it has to be lower afterwards.
    # DB.Mark: for a program without such a counter: a Real that is not retentive and that the program does not write; <value> is written
    # before the stop, not its start value, and has to be gone afterwards. Without both only the states Stop and Run are proven, and the line says so.
    # Throws if the proof fails: a test of what survives a restart must not pass without one.
    function SimCount([string]$n){ try { [double]$sim.ReadInt32($n) } catch { try { [double]$sim.ReadDouble($n) } catch { [double]$sim.ReadFloat($n) } } }
    function SimRestart([string]$ticks = '', [string]$mark = '', [double]$value = 0){
      $global:SimRestartSaid = ''; $say = @(); $c0 = $sim.SystemTime
      if($mark){ $sim.WriteFloat($mark, [single]$value); Start-Sleep -Milliseconds 300; $m0 = $sim.ReadFloat($mark); if($m0 -ne [single]$value){ throw "SimRestart: $mark did not take ${value}: $m0" } }
      $n0 = $(if($ticks){ SimCount $ticks } else { 0 }); $sim.Stop(); $e = (Get-Date).AddSeconds(30)
      while("$($sim.OperatingState)" -ne 'Stop' -and (Get-Date) -lt $e){ Start-Sleep -Milliseconds 100 }
      # seen once: the CPU ran on for 30 s after the first stop command
      if("$($sim.OperatingState)" -ne 'Stop'){ 'SimRestart: no stop in 30 s, commanded once more'; $sim.Stop(); $e = (Get-Date).AddSeconds(30); while("$($sim.OperatingState)" -ne 'Stop' -and (Get-Date) -lt $e){ Start-Sleep -Milliseconds 100 } }
      if("$($sim.OperatingState)" -ne 'Stop'){ throw "SimRestart: the CPU did not stop: $($sim.OperatingState)" }
      if($ticks){ $n0 = [Math]::Max($n0, (SimCount $ticks)) }       # what it stood at in STOP
      Start-Sleep 1; $sim.Run(); $e = (Get-Date).AddSeconds(60)
      while("$($sim.OperatingState)" -ne 'Run' -and (Get-Date) -lt $e){ Start-Sleep -Milliseconds 100 }
      if("$($sim.OperatingState)" -ne 'Run'){ throw "SimRestart: the CPU does not run again: $($sim.OperatingState)" }
      if($ticks){ $n1 = SimCount $ticks; if($n1 -ge $n0){ throw "SimRestart: $ticks went on from $n0 to ${n1}: nothing was restarted, or it is retentive" }; $say += "$ticks $([Math]::Round($n0, 1)) before, $([Math]::Round($n1, 1)) after" }
      if($mark){ $m1 = $sim.ReadFloat($mark); if($m1 -eq $m0){ throw "SimRestart: $mark still has the $m0 written before the stop: nothing was restarted, or it is retentive" }; $say += "$mark $m0 written before, $m1 after" }
      if(-not $say.Count){ $say += 'no counter and no mark given: only the states are proven' }
      $global:SimRestartSaid = "RESTART: STOP and RUN seen; $($say -join '; '); CPU clock $($c0.ToString('s')) before, $($sim.SystemTime.ToString('s')) after"
      $global:SimRestartSaid }
    Log ('ready, api ' + $dll)
  }
  Set-Content "$h\host.ready" 'ready'
} catch { Log ((err $_) -join ' | '); Set-Content "$h\host.failed" ((err $_) -join "`r`n"); exit 1 }
while($true){
  $f = Get-ChildItem $cmd -Filter '*.ps1' | sort Name | select -First 1
  if(-not $f){ Start-Sleep -Milliseconds 200; continue }
  $id = $f.BaseName
  if($id -eq 'stop'){ Remove-Item $f.FullName; if($Kind -eq 'sim' -and $global:sim){ try { $sim.PowerOff() } catch {} }; if($Kind -eq 'tia'){ try { $tia.Dispose() } catch {} }; Log 'stopped'; Remove-Item "$h\host.ready","$h\host.pid" -ErrorAction SilentlyContinue; break }
  # claim the command by renaming it: a command file that shows up twice (a repeated delivery) runs once
  $job = "$cmd\$id.run.ps1x"; Remove-Item $job -ErrorAction SilentlyContinue
  try { Rename-Item $f.FullName ($id + '.run.ps1x') } catch { continue }
  if(Test-Path "$cmd\$id.done"){ Remove-Item $job; continue }
  Log "run $id"
  # numbers as text with a decimal point, whatever the machine's language
  [Threading.Thread]::CurrentThread.CurrentCulture = [Globalization.CultureInfo]::InvariantCulture
  Copy-Item $job "$h\last.ps1" -Force
  $out = . { try { . "$h\last.ps1" } catch { err $_ } } 2>&1 | Out-String -Width 250
  [IO.File]::WriteAllText("$cmd\$id.out", [string]$out, (New-Object Text.UTF8Encoding $false))
  Remove-Item $job; Set-Content "$cmd\$id.done" 'done'
  # the last 20 outputs stay, also those that were fetched: an answer can get lost on the way (tia.sh last)
  Get-ChildItem $cmd -Filter '*.out' | sort LastWriteTime -Descending | select -Skip 20 | % { Remove-Item $_.FullName, ($_.FullName -replace '\.out$','.done') -ErrorAction SilentlyContinue }
}
