# Tests of the MQTT client block against a Mosquitto broker on the simulator's network.
# Run: tia.sh sim ". 'C:\<folder>\test.ps1'" 300   (at sim-speed 1)
# Test 3 stops and starts the broker's service: the simulator host does not run as administrator, so allow it once,
# from an administrator shell (README.md, "The broker").
$mq = 'C:\Program Files\mosquitto'; $broker = '192.168.10.2'
$sim.UpdateTagList()
function MqB([string]$k){ [bool]$sim.ReadBool("Plant.$k") }
function MqN([string]$k){ [int64](($sim.Read("Plant.$k").ToString()) -replace ".*Value: ", "") }
function MqF([string]$k){ [double]$sim.ReadFloat("Plant.$k") }
function MqLine { 'state {0} connected {1} sent {2} fails {3} received {4} | TempSet {5:N2}' -f (MqN MqttState), (MqB Connected), (MqN Sent), (MqN Fails), (MqN RxCount), (MqF TempSet) }
function MqCheck([string]$what, [bool]$ok){ $script:n++; if(-not $ok){ $script:bad++ }; $(if($ok){ 'PASS ' } else { 'FAIL ' }) + $what + ' | ' + (MqLine) }
function MqUntil([scriptblock]$c, [int]$secs){ $end = (Get-Date).AddSeconds($secs); while((Get-Date) -lt $end){ if(& $c){ return $true }; Start-Sleep -Milliseconds 300 }; $false }
function MqSub([string]$topic, [int]$count, [int]$secs){ @(cmd /c "`"$mq\mosquitto_sub.exe`" -h $broker -t $topic -v -C $count -W $secs 2>nul") }
$script:n = 0; $script:bad = 0

$sim.WriteBool('Plant.MqttOn', $true); $sim.WriteFloat('Plant.TempSet', [single]21)
if((Get-Service mosquitto).Status -ne 'Running'){ Start-Service mosquitto }

'TEST 1 connect and publish'
MqCheck '1.1 connected, state 5' ((MqUntil { (MqB Connected) -and (MqN MqttState) -eq 5 } 30))
$got = MqSub 'tank1/#' 8 15; $got | % { '  ' + $_ }
foreach($t in 'Level','Temp','TempSet','PumpOn'){ MqCheck "1.2 topic tank1/$t seen at the broker" ([bool]($got -match "^tank1/$t ")) }
$ts = ($got -match '^tank1/TempSet ' | select -First 1) -replace '.* ', ''
MqCheck "1.3 TempSet at the broker ($ts) is the CPU's value" ($ts -eq '21.00')
$s0 = MqN Sent; Start-Sleep 5; $d = (MqN Sent) - $s0
MqCheck "1.4 one round a second ($d rounds in 5 s)" ($d -ge 4 -and $d -le 6)

'TEST 2 set value from the broker'
$r0 = MqN RxCount
& "$mq\mosquitto_pub.exe" -h $broker -t tank1/set/TempSet -m 35.5
MqCheck '2.1 TempSet 35.5 in the CPU' ((MqUntil { [math]::Abs((MqF TempSet) - 35.5) -lt 0.01 } 10))
MqCheck '2.2 received counter went up by one' (((MqN RxCount) - $r0) -eq 1)
$got = MqSub 'tank1/TempSet' 1 8
MqCheck "2.3 published back: $got" ($got -contains 'tank1/TempSet 35.50')
& "$mq\mosquitto_pub.exe" -h $broker -t tank1/set/TempSet -m 12.75
MqCheck '2.4 TempSet 12.75' ((MqUntil { [math]::Abs((MqF TempSet) - 12.75) -lt 0.01 } 10))
& "$mq\mosquitto_pub.exe" -h $broker -t tank1/set/TempSet -m -4.25
MqCheck '2.5 -4.25 arrives and the program limits it to 5.00' ((MqUntil { [math]::Abs((MqF TempSet) - 5) -lt 0.01 } 10))
& "$mq\mosquitto_pub.exe" -h $broker -t tank1/set/Nothing -m 30; Start-Sleep 2
MqCheck '2.6 a name the program does not know changes nothing' ([math]::Abs((MqF TempSet) - 5) -lt 0.01)
& "$mq\mosquitto_pub.exe" -h $broker -t tank1/set/TempSet -m 21

'TEST 3 broker away and back'
$f0 = MqN Fails; Stop-Service mosquitto
MqCheck '3.1 not connected after the broker stops' ((MqUntil { -not (MqB Connected) } 30))
Start-Sleep 10
MqCheck '3.2 failure counter went up' ((MqN Fails) -gt $f0)
Start-Service mosquitto
MqCheck '3.3 connected again by itself' ((MqUntil { (MqB Connected) } 60))
$got = MqSub 'tank1/Level' 2 15
MqCheck '3.4 values at the broker again' ($got.Count -eq 2)
& "$mq\mosquitto_pub.exe" -h $broker -t tank1/set/TempSet -m 22.5
MqCheck '3.5 set values work again (subscribed again)' ((MqUntil { [math]::Abs((MqF TempSet) - 22.5) -lt 0.01 } 10))

'TEST 4 switch off and on'
$sim.WriteBool('Plant.MqttOn', $false)
$f0 = MqN Fails
MqCheck '4.1 Enable off: not connected, state 0' ((MqUntil { -not (MqB Connected) -and (MqN MqttState) -eq 0 } 20))
MqCheck '4.1b switching off is not counted as a failure' ((MqN Fails) -eq $f0)
$got = MqSub 'tank1/Level' 1 4
MqCheck '4.2 nothing at the broker while off' ($got.Count -eq 0)
$sim.WriteBool('Plant.MqttOn', $true)
MqCheck '4.3 Enable on: connected' ((MqUntil { (MqB Connected) } 30))
$sim.WriteFloat('Plant.TempSet', [single]21)

"RESULT $($script:n - $script:bad) of $($script:n) passed"
