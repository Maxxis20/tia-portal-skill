# mqtt-publish: an MQTT client block in SCL, no library needed

Prompt to reproduce: [PROMPT.md](PROMPT.md)

An S7-1500 has no MQTT client of its own. Siemens offers a library block (`LMQTT_Client`, a download from Siemens
Industry Online Support that needs a login). This example needs nothing but the CPU's open TCP communication
(`TCON`, `TSEND`, `TRCV`): one function block, about 270 lines of SCL, that publishes a table of values and takes set
values. On one simulated CPU 1511-1 PN (S7-PLCSIM Advanced in TCP/IP mode), TIA Portal V21, Mosquitto 2.1 as the
broker. Built with this skill only.

**Proven** on 2026-11-28 on the simulated CPU against Mosquitto: compile 0 errors, `test.ps1` passed 22 of 22 checks
(`results.txt`): values at the broker, set values into the CPU, the broker stopped and started, the block switched off
and on. Nothing here ran on a real CPU. Not tested: other brokers, a broker behind a router, long runs.
**Limit of this record:** run before the test transport checked which call an answer belongs to (since 2026-12-26 each answer carries a mark of its call); not run again since. A later look through 45 logs of the examples in this repository and four newer ones (the script that counted is not published) found 957 of 1406 answers that name their test, none of them under another command; the other answers carry no name. This record lists no commands and was not part of that look.

| File | What |
|---|---|
| `src/10_mqtt.scl` | type `MqttItem` (topic, value) and `FB_Mqtt`, the client |
| `src/20_plant.scl` | a small tank to have something to publish, the instance `Mqtt_DB`, the call, one set value |
| `test.ps1` | the tests: reads the CPU through the simulator, the broker through `mosquitto_sub` / `mosquitto_pub` |

```bash
T=../../scripts/tia.sh
$T start && $T sim-start
$T build . MqttPub && $T sim-on mqtt1 192.168.10.1 && $T load
../../scripts/vm.sh put test.ps1 'C:\agentwork\tia\run\mqtt_test.ps1'
$T sim ". 'C:\agentwork\tia\run\mqtt_test.ps1'" 400
```

## The block

```
"Mqtt_DB"(Enable := TRUE, Ip1 := 192, Ip2 := 168, Ip3 := 10, Ip4 := 2, ClientId := 'tank1', Base := 'tank1',
          Items := "Plant".Items);                       // Items : Array[0..3] of "MqttItem"
IF "Mqtt_DB".RxNew AND "Mqtt_DB".RxName = 'TempSet' THEN
   "Plant".TempSet := LIMIT(MN := 5.0, IN := "Mqtt_DB".RxValue, MX := 40.0);
END_IF;
```

- **Out:** every `Period` (1 s) one message per row of `Items`, topic `<Base>/<Topic>`, payload the value as text
  with two decimals (`tank1/Level 46.82`). All rows go out in one `TSEND`.
- **In:** the block subscribes to `<Base>/set/#`. A number published to `tank1/set/TempSet` comes out as
  `RxName = 'TempSet'`, `RxValue`, with `RxNew` true for one cycle. The program decides what to do with it and limits
  it: the block accepts any name and any number.
- **Outputs:** `Connected`, `Sent` (rounds sent), `Fails` (connections lost or refused), `State`, `LastStatus` (the
  last error status of `TCON` / `TSEND`), `RxCount`.
- **States:** 0 rest, 1 `TCON`, 2 CONNECT sent, 3 waiting for CONNACK, 4 SUBSCRIBE, 5 connected, 6 sending, 9 close,
  wait, start again. A lost broker shows as state 9 then 1 again and again; it reconnects and subscribes again by
  itself.
- **Not in it:** TLS, user name and password, QoS 1 and 2, retained messages, a last-will message, packets longer than
  127 bytes (so keep `Base` + topic short), text payloads. For a broker that asks for a login or TLS use the Siemens
  library block.
- The connection is described in the block (`TCON_IP_v4`, `InterfaceId` 64 = the CPU's first PROFINET interface,
  `ConnectionType` 16#0B = TCP, active): nothing to configure in the device view. Each instance needs its own
  `ConnId`.

## The broker

Mosquitto on the PC that runs the simulator, listening on the simulator's network only. In `mosquitto.conf`:

```
listener 1883 192.168.10.2
listener 1883 localhost
allow_anonymous true
```

and an inbound firewall rule for TCP 1883 on that address. Anonymous access is for a closed test network only.

Test 3 stops and starts the broker's service. The simulator host does not run as administrator, so allow the
logged-on user to do that, once, from an administrator PowerShell:

```powershell
$s = (sc.exe sdshow mosquitto | ? { $_ }) -join ''
sc.exe sdset mosquitto ($s -replace 'S:\(', '(A;;RPWPDTLO;;;IU)S:(')
```

## Found on the way

- The simulated CPU in TCP/IP mode reaches a server on the PC's simulator adapter (192.168.10.2) with `TCON`: no
  routing, no extra setting.
- The broker's CONNACK can arrive before `TSEND` reports DONE for the CONNECT packet: take it in both states, or
  the first connection after every load fails once (seen, fixed: flag `ack`).
- `TRCV` with `ADHOC := TRUE` and `LEN := 0` hands over whatever arrived, which is what a byte protocol needs.
- The simulator API reads numbers and bits of a data block; a `String` gives "NotSupported". Check a string in the
  program and read the result.
- `mosquitto_sub -W <s>` prints "Timed out" on the error stream: in the PowerShell host run it through
  `cmd /c "... 2>nul"`, or the line counts as an error.
