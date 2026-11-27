# net.ps1 <address> - once per machine, as administrator, for a simulated CPU in TCP/IP mode: gives the Windows
# adapter of the simulator an address (same subnet as the CPU, /24) and points the access point S7ONLINE at that
# adapter (the PC runtime of WinCC Unified reaches the CPU through S7ONLINE).
param([string]$ip)
$a = Get-NetAdapter | ? InterfaceDescription -like '*PLCSIM Virtual Ethernet*' | select -First 1
if(-not $a){ 'no "Siemens PLCSIM Virtual Ethernet Adapter": is S7-PLCSIM installed?'; exit 1 }
Get-NetIPAddress -InterfaceAlias $a.Name -AddressFamily IPv4 -ErrorAction SilentlyContinue | Remove-NetIPAddress -Confirm:$false -ErrorAction SilentlyContinue
New-NetIPAddress -InterfaceAlias $a.Name -IPAddress $ip -PrefixLength 24 | Out-Null
'adapter ' + $a.Name + ': ' + ((Get-NetIPAddress -InterfaceAlias $a.Name -AddressFamily IPv4 | % IPAddress) -join ',')
$f = 'C:\ProgramData\Siemens\Automation\Simatic OAM\data\LogNames\S7ONLINE.xml'
$t = [IO.File]::ReadAllText($f)
$n = [regex]::Replace($t, '(<Name>LogDevice</Name>\s*<Value>)[^<]*(</Value>)', '${1}Siemens PLCSIM Virtual Ethernet Adapter.TCPIP.1${2}')
if($n -ne $t){ if(-not (Test-Path "$f.orig")){ Copy-Item $f "$f.orig" }; [IO.File]::WriteAllText($f, $n, (New-Object Text.UTF8Encoding $false)) }
'access point S7ONLINE -> ' + [regex]::Match($n, '<Name>LogDevice</Name>\s*<Value>([^<]*)</Value>').Groups[1].Value
