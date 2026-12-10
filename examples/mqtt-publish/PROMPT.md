# Prompt to reproduce: mqtt-publish

The prompt a user with the TIA Portal skill installed would give their agent to get this example, or one like it.

**Skill version**: the skill has no version number or tag; this prompt fits the skill as of 2026-12-09. The
example itself was built on 2026-11-28 with the skill of that day.

## Short

> Use the TIA Portal skill. I need an S7-1500 to publish values to an MQTT broker without the Siemens MQTT library.
> Write an MQTT client function block in SCL on top of TCON / TSEND / TRCV, publish a small table of values once a
> second and take set values back from the broker. Try it on a simulated CPU against a Mosquitto broker on this
> PC and show me that it reconnects when the broker goes away.

## Full

> Use the TIA Portal skill. New project, one CPU 1511-1 PN on S7-PLCSIM Advanced in TCP/IP mode, no hardware.
> Mosquitto runs on the PC that runs the simulator, on the simulator's network adapter, anonymous, port 1883.
>
> **The block**: one function block in SCL, MQTT 3.1.1 over the CPU's open TCP communication only (`TCON`,
> `TSEND`, `TRCV`), no library.
>
> - Inputs: enable, broker address (four bytes), client id, a base topic, and a table of rows (topic, Real value).
> - Every second, one PUBLISH per row, topic `<base>/<topic>`, payload the value as text with two decimals
>   (`tank1/Level 46.82`). All rows in one send.
> - Subscribe to `<base>/set/#`. A number published to `<base>/set/<name>` comes out as name, value and a "new"
>   flag for one cycle; the calling program decides what to do with it and limits it.
> - Outputs: connected, rounds sent, connection failures, the state number, the last error status, messages
>   received.
> - A lost broker: close, wait, connect again and subscribe again by itself. Switching the block off is not a
>   failure.
> - QoS 0 only, no TLS, no login, packets up to 127 bytes. Say so in the README.
>
> **Something to publish**: a small tank model (level filled by a pump between 30 and 70 %, temperature, a set
> value, pump on) and its data block; the set
> value `TempSet` comes back from the broker, limited to 5 ... 40 degC.
>
> **Tests**, with `mosquitto_sub` / `mosquitto_pub` on the PC and the simulator's API on the CPU side, each
> PASS / FAIL with numbers:
>
> 1. connects and publishes: all topics arrive, values match the CPU;
> 2. a set value published to the broker reaches the CPU, one out of range is limited, an unknown name changes
>    nothing;
> 3. broker stopped: the block notices and counts a failure; broker started: it reconnects and publishes again;
> 4. block switched off and on: disconnects cleanly, no failure counted, then reconnects.
>
> Keep the sources as text files in this folder, write a README with the block's interface, what was proven and
> what was not tested.

## Added by hand

What the prompt alone did not produce, or what needed a person:

- **Trial licences** for STEP 7 and PLCSIM Advanced: activated once per machine, before this example.
- **The broker**: installing Mosquitto needed the machine owner's permission (the installer is not code-signed and
  the agent's permission check refused it). Then, by hand from an administrator shell: the two `listener` lines and
  `allow_anonymous` in `mosquitto.conf`, an inbound firewall rule for TCP 1883 on the simulator's adapter, and the
  right for the logged-on user to stop and start the service (test 3). See README.md, "The broker".
- Two faults found by the tests, not by the prompt: switching the block off counted as a failure; the broker's
  CONNACK could arrive before `TSEND` reported DONE and was dropped, so the first connection after every load
  failed once.
- No operator screen: the example has none.
