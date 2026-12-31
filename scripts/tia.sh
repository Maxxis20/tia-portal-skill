#!/usr/bin/env bash
# tia.sh - drive TIA Portal through TIA Openness (its .NET interface) and the simulated CPU through the PLCSIM
# Advanced API, without clicking.
#
#   tia.sh start [ui|noui]            start the TIA host: attaches to a running TIA Portal, else starts one
#   tia.sh run '<powershell>' | - [s] run PowerShell in the TIA host: $tia, $proj, svc, msgs, [TiaCb]; wait up to s (300)
#   tia.sh sim-start                  start the simulator host (its own process)
#   tia.sh sim '<powershell>' | - [s] run PowerShell in the simulator host: $SimMgr, SimOn <name>, then $sim
#   tia.sh sim-speed [factor]        the simulated CPU's time against the wall clock (1 real time, 20 for tests)
#   tia.sh sim-on <name> [address]    power on the simulated CPU <name> and answer its licence notice; with an
#                                     address (e.g. 192.168.10.1) the simulator runs in TCP/IP mode (see net), and
#                                     the call ends when the CPU answers there (at most 240 s; prints the wait)
#   tia.sh net <pc address>           once per machine, for TCP/IP mode: address of the simulator's Windows adapter
#                                     (e.g. 192.168.10.2) and the access point S7ONLINE on that adapter
#   tia.sh build <folder> [name]      new project <name> from <folder>/src (or <folder>): *.scl, *.awl, *.xml, *.s7dcl, *.graph in name order; CPU, blocks, compile
#   tia.sh sources <folder>           the sources again into the open project, compile (after a change)
#   tia.sh load                       hardware and program into the simulated CPU, CPU to RUN
#   tia.sh hmi [hmi address]          add a WinCC Unified panel connected to the CPU: then $hmi in tia.sh run
#   tia.sh hmi-start | hmi-stop | hmi-state   compile and load the HMI into the local runtime and open its page /
#                                     stop it / list the runtime's projects
#   tia.sh dialog list | press "<title part>" "<button>" [wait s]   dialogs on the screen, by name
#   tia.sh status                     both hosts, TIA Portal, last log lines
#   tia.sh last [tia|sim] [n]         the output of the command that ended last (n = 2: the one before it), or "still running"
#   tia.sh last tia|sim <number>      the output of THAT command; its number is printed when the answer is lost. 124: not ended yet, 3: no trace of it
#   tia.sh stop [tia|sim]             stop a host (sim: powers the simulated CPU off; tia: leaves TIA Portal open)
#
# One command at a time per host. A host keeps its variables between commands.
set -euo pipefail
S=$(cd "$(dirname "$0")" && pwd); . "$S/config.sh"
W=$TIA_WORK
hstart() { # hstart <kind> <mode>
  local H="$W\\host-$1"
  "$S/vm.sh" put "$S/win/host.ps1" "$W\\run\\host.ps1"
  "$S/vm.sh" ps "if(Test-Path '$H\\host.pid'){ \$p = Get-Process -Id (Get-Content '$H\\host.pid') -ErrorAction SilentlyContinue; if(\$p -and \$p.Name -eq 'powershell'){ '$1 host already running, pid ' + \$p.Id; exit 3 } }; Remove-Item '$H\\host.ready','$H\\host.failed' -ErrorAction SilentlyContinue; if('$1' -eq 'tia' -and -not (Get-Process Siemens.Automation.Portal -ErrorAction SilentlyContinue)){ Get-Process Siemens.Automation.ObjectFrame.FileStorage.Server -ErrorAction SilentlyContinue | % { 'removing a file storage server left by an earlier TIA Portal (pid ' + \$_.Id + ')'; Stop-Process -Id \$_.Id -Force } }"
  "$S/vm.sh" ui "Start-Process powershell -WindowStyle Hidden -ArgumentList '-NoProfile','-NonInteractive','-ExecutionPolicy','Bypass','-File','$W\\run\\host.ps1','-Kind','$1','-Work','$W','-Mode','$2'; '$1 host starting'" 30
}
hwait() { # hwait <kind> <seconds>: until ready or failed
  local H="$W\\host-$1"
  "$S/vm.sh" ps "\$end=(Get-Date).AddSeconds($2); while((Get-Date) -lt \$end -and -not (Test-Path '$H\\host.ready') -and -not (Test-Path '$H\\host.failed')){ Start-Sleep 1 }; if(Test-Path '$H\\host.failed'){ Get-Content '$H\\host.failed'; exit 1 }; if(-not (Test-Path '$H\\host.ready')){ 'not ready yet: ' + (Get-Content '$H\\host.log' -Tail 1); exit 124 }; Get-Content '$H\\host.log' -Tail 1" $(( $2 + 20 ))
}
hrun() { # hrun <kind> <script> <seconds>
  local H="$W\\host-$1" s=$2 secs=$3 rc=0 id; id=$(date +%m%d%H%M%S)-$$-$RANDOM      # the command's own number: tia.sh last <kind> <number>
  printf '%s' "$s" | base64 | tr -d '\n' | "$S/vm.sh" pipe $((secs + 30)) "\$c='$H\\cmd'; \$a=\$false; if(Test-Path '$H\\host.pid'){ \$a=[bool](Get-Process -Id (Get-Content '$H\\host.pid') -ErrorAction SilentlyContinue) }; if(-not \$a -or -not (Test-Path '$H\\host.ready')){ 'the $1 host is not running: tia.sh $([ "$1" = tia ] && echo start || echo sim-start)'; exit 3 }; try { [IO.File]::WriteAllText(\"\$c\\$id.tmp\", [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String([Console]::In.ReadToEnd())), (New-Object Text.UTF8Encoding \$true)); Rename-Item \"\$c\\$id.tmp\" '$id.ps1' -ErrorAction Stop } catch { 'the command could not be given to the host, nothing was run: ' + \$_.Exception.Message; exit 1 }; \$end=(Get-Date).AddSeconds($secs); while(-not (Test-Path \"\$c\\$id.done\") -and (Get-Date) -lt \$end){ Start-Sleep -Milliseconds 200; if(-not (Get-Process -Id (Get-Content '$H\\host.pid') -ErrorAction SilentlyContinue)){ 'THE $1 HOST PROCESS DIED during this command'; exit 5 } }; if(Test-Path \"\$c\\$id.done\"){ Get-Content \"\$c\\$id.out\" -Encoding UTF8 } else { 'TIMEOUT: still running in the host (output will be in ' + \"\$c\\$id.out\" + ')'; exit 124 }" || rc=$?
  case $rc in 121|124|125|126) echo "tia.sh: command number $id, read its own output later: tia.sh last $1 $id" >&2;; esac; return $rc
}
quiet() { local o rc=0; o=$("$@") || { rc=$?; printf '%s\n' "$o" >&2; return $rc; }; }   # output only when it fails
arg() { local s=${1:-}; [ "$s" = - ] && s=$(cat); printf '%s' "$s"; }
case "${1:-}" in
  start) mode=WithUserInterface; [ "${2:-ui}" = noui ] && mode=WithoutUserInterface
     hstart tia $mode; hwait tia 150 || { rc=$?; [ $rc = 124 ] && echo "TIA Portal may be asking on its screen whether the program may access it: tia.sh dialog list"; exit $rc; } ;;
  sim-start) hstart sim x; hwait sim 60 ;;
  run) hrun tia "$(arg "${2:-}")" "${3:-300}" ;;
  sim) hrun sim "$(arg "${2:-}")" "${3:-120}" ;;
  sim-on) n=${2:?name of the simulated CPU}; ip=${3:-}
     # the power-on call may not return while a licence notice waits on the screen: that is answered next
     hrun sim "SimOn '$n' 8000 '$ip'" 60 2>&1 | grep -v '^TIMEOUT\|^tia.sh: command number' || true
     "$S/vm.sh" put "$S/win/dialog.ps1" "$W\\run\\dialog.ps1"
     "$S/vm.sh" ui "& '$W\\run\\dialog.ps1' press 'PLCSIM Advanced' 'OK' 25" 60 || true
     hrun sim "SimUp '$ip' 90 240" 380 ;;
  net) ip=${2:?address for the Windows adapter of the simulator, e.g. 192.168.10.2}
     "$S/vm.sh" put "$S/win/net.ps1" "$W\\run\\net.ps1"; "$S/vm.sh" ps "& '$W\\run\\net.ps1' '$ip'" ;;
  build) d=${2:?folder with the sources}; n=${3:-$(basename "$(cd "$d" && pwd)" | tr -c 'A-Za-z0-9_\n' '_')_$(date +%H%M%S)}
     sd=$d; [ -d "$d/src" ] && sd=$d/src
     "$S/vm.sh" ps "Remove-Item '$W\\src\\$n' -Recurse -Force -ErrorAction SilentlyContinue; 'sources -> $W\\src\\$n'"
     for f in "$sd"/*.scl "$sd"/*.awl "$sd"/*.xml "$sd"/*.s7dcl; do if [ -f "$f" ]; then "$S/vm.sh" put "$f" "$W\\src\\$n\\$(basename "$f")"; fi; done
     for f in "$sd"/*.graph; do if [ -f "$f" ]; then g="${TMPDIR:-/tmp}/$(basename "${f%.graph}").xml"; python3 "$S/graph.py" "$f" "$g"; "$S/vm.sh" put "$g" "$W\\src\\$n\\$(basename "$g")"; fi; done
     hrun tia "\$global:SrcDir = '$W\\src\\$n'; TiaBuild '$n' \$SrcDir" 400 ;;
  sources) d=${2:?folder with the sources}; sd=$d; [ -d "$d/src" ] && sd=$d/src
     quiet hrun tia "if(-not \$global:SrcDir){ \$global:SrcDir = '$W\\src\\' + \$proj.Name }; \$SrcDir" 30
     quiet "$S/vm.sh" ps "Remove-Item '$W\\src\\_cur' -Recurse -Force -ErrorAction SilentlyContinue; 'ok'"
     for f in "$sd"/*.scl "$sd"/*.awl "$sd"/*.xml "$sd"/*.s7dcl; do if [ -f "$f" ]; then "$S/vm.sh" put "$f" "$W\\src\\_cur\\$(basename "$f")"; fi; done
     for f in "$sd"/*.graph; do if [ -f "$f" ]; then g="${TMPDIR:-/tmp}/$(basename "${f%.graph}").xml"; python3 "$S/graph.py" "$f" "$g"; "$S/vm.sh" put "$g" "$W\\src\\_cur\\$(basename "$g")"; fi; done
     hrun tia "TiaSources '$W\\src\\_cur'; TiaCompile; \$proj.Save(); 'saved'" 400 ;;
  load) hrun tia "TiaLoad $([ "${2:-}" = sw ] && echo -Soft)" 400 ;;   # load sw: software only, unchanged data blocks keep their values
  sim-speed) hrun sim "SimSpeed ${2:-0}" 30 ;;
  hmi) hrun tia "TiaHmi $([ -n "${2:-}" ] && echo "'$2'")" 300 ;;
  hmi-state) "$S/vm.sh" put "$S/win/rt.ps1" "$W\\run\\rt.ps1"; "$S/vm.sh" ui "& '$W\\run\\rt.ps1' state ${2:-RUNNING}" 90 ;;
  hmi-stop) "$S/vm.sh" put "$S/win/rt.ps1" "$W\\run\\rt.ps1"; "$S/vm.sh" ui "& '$W\\run\\rt.ps1' stop" 200 ;;
  hmi-start) "$0" hmi-stop || true
     # the HMI's station in the editor makes it the object of "start simulation"; then the key in the TIA window
     # "Start simulation" acts on the device selected in the project tree: open the device's editor (that puts TIA
     # into the project view), click into the tree, type the device's name (the tree jumps to it), then the key
     n=$(hrun tia "TiaCompile \$hdev | Out-Null; \$hdev.ShowInEditor([Siemens.Engineering.HW.View]::Device); \$hdev.Name" 300) || { rc=$?; printf '%s\n' "$n" >&2; exit $rc; }
     case "$n" in *ERROR*|'') printf 'tia.sh hmi-start: no device to start: %s\n' "$n" >&2; exit 1 ;; esac   # else the error text would be typed into TIA
     n=$(printf '%s\n' "$n" | tail -1)
     quiet "$S/vm.sh" gui 'front Siemens.Automation.Portal' 'sleep 1500' 'click 200 183' 'sleep 500' "text $n" 'sleep 800' 'keys ^+x'
     "$S/vm.sh" ui "& '$W\\run\\rt.ps1' wait 240" 300 ;;
  dialog) shift; "$S/vm.sh" put "$S/win/dialog.ps1" "$W\\run\\dialog.ps1"
     a=""; for x in "$@"; do a="$a '${x//\'/\'\'}'"; done
     "$S/vm.sh" ui "& '$W\\run\\dialog.ps1' $a" 90 ;;
  status) "$S/vm.sh" ps "foreach(\$k in 'tia','sim'){ \$H='$W\\host-' + \$k; \$a=\$false; if(Test-Path \"\$H\\host.pid\"){ \$a=[bool](Get-Process -Id (Get-Content \"\$H\\host.pid\") -ErrorAction SilentlyContinue) }; \$k + ' host: ' + \$(if(\$a){'running'}else{'not running'}) + \$(if(Test-Path \"\$H\\host.log\"){ ' | ' + (Get-Content \"\$H\\host.log\" -Tail 1) }) }; 'TIA Portal processes: ' + @(Get-Process Siemens.Automation.Portal -ErrorAction SilentlyContinue).Count + ' | simulated CPUs running: ' + @(Get-Process Siemens.Simatic.Simulation.Runtime.Instance* -ErrorAction SilentlyContinue).Count" ;;
  stop) for k in ${2:-tia sim}; do "$S/vm.sh" ps "\$H='$W\\host-$k'; if(Test-Path \"\$H\\host.pid\"){ Set-Content \"\$H\\cmd\\stop.ps1\" ''; Start-Sleep 6; if(Get-Process -Id (Get-Content \"\$H\\host.pid\" -ErrorAction SilentlyContinue) -ErrorAction SilentlyContinue){ Stop-Process -Id (Get-Content \"\$H\\host.pid\") -Force }; Remove-Item \"\$H\\host.pid\",\"\$H\\host.ready\" -ErrorAction SilentlyContinue }; '$k host stopped'"; done ;;
  last) k=${2:-tia}; nth=${3:-1}
     if [[ $nth =~ ^[0-9]{10}-[0-9]+-[0-9]+$ ]]; then rc=0
       "$S/vm.sh" ps "\$c='$W\\host-$k\\cmd\\$nth'; if(Test-Path \"\$c.done\"){ Get-Content \"\$c.out\" -Encoding UTF8 } elseif(Test-Path \"\$c.run.ps1x\"){ 'still running in the $k host'; exit 124 } elseif(Test-Path \"\$c.ps1\"){ 'waiting in the $k host, not begun'; exit 124 } else { 'no trace of command $nth in the $k host: it did not arrive, or the host was started again, or more than 20 commands ended since'; exit 3 }" || rc=$?
       exit $rc
     fi
     [[ $nth =~ ^[1-9][0-9]?$ ]] || { echo "tia.sh last: 1 = newest, 2 = the one before it ..." >&2; exit 2; }
     "$S/vm.sh" ps "\$c='$W\\host-$k\\cmd'; if(Test-Path \"\$c\\*.run.ps1x\"){ 'still running in the $k host' } else { \$f = Get-ChildItem \"\$c\\*.out\" -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -Skip $((nth - 1)) -First 1; if(\$f){ '(output of a command that ended ' + \$f.LastWriteTime.ToString('yyyy-MM-dd HH:mm:ss') + ', the machine''s clock is now ' + (Get-Date).ToString('yyyy-MM-dd HH:mm:ss') + ')'; Get-Content \$f.FullName -Encoding UTF8 } else { 'the $k host has no such output' } }" ;;
  *) sed -n 2,28p "$0"; exit 2 ;;
esac
