# Prompt to reproduce: pidtune

The prompt a user with the TIA Portal skill installed would give their agent. Not replayed by a fresh agent yet.

## Short

> Use the TIA Portal skill. Build a PID auto-tuner as a block of its own that I can put beside any control loop. It measures
> the loop with a relay test and proposes Kp, Ti and Td; nothing changes until I press Apply, and Undo puts the old values
> back. One pop-up for all loops, dark and light.

## Full

> Use the TIA Portal skill, the library devlib and a simulated CPU, no hardware. All loops come from a data file.
>
> - Tuner: check, settle, relay with hysteresis, result, as a GRAPH sequence. Hysteresis three times the noise. A result needs
>   three cycles alike and a swing of at least twice the hysteresis. Three rules: calm PI, fast PI, PID.
> - Every way a test can end gives the output back as it was before the test, without a jump, and says why. Bad PV, interlock
>   and a manual output are stronger than the tuner.
> - Bindings: for the library's PID through its tracking inputs, and for a PI with a proportional band. Loops of one plant share
>   a lock that cannot be left over.
> - Tuning, old values, result and log survive a restart. A value that is no number never gets into a controller, whoever
>   writes it.
> - Plant models with dead time, noise, gain change; numbers for each test.
> - Pop-up: on the left values and tuner, on the right the trend of the test, complete even when the pop-up is opened late. A
>   marker on the plant page while a loop is tuned. Two panels can look at two loops.
> - Run everything offline first (`scripts/sclsim.py`), then on the simulated CPU. A second agent reads the finished blocks and
>   then the repairs; add a test for each finding.
