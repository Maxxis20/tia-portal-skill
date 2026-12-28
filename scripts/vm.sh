#!/usr/bin/env bash
# vm.sh - reach the machine that runs TIA Portal. Three transports (scripts/config.sh):
#   local    the scripts run on that Windows machine itself, in Git Bash: PowerShell is started directly
#   ssh      the machine is reached with OpenSSH (key login, PowerShell as the remote shell, an administrator)
#   proxmox  the machine is a Windows VM on a Proxmox host, reached through the qemu guest agent (no password, no RDP)
#
#   vm.sh ps  '<powershell>' | -      run PowerShell, no desktop needed (proxmox: as SYSTEM). '-' = script on stdin
#   vm.sh ui  '<powershell>' | - [s]  run in the logged-on user's desktop session, wait up to s seconds (120)
#   vm.sh pipe <s> '<powershell>'     run PowerShell with this command's stdin as its stdin (passwords travel this way)
#   vm.sh put <local> <win path>      copy a file to the TIA machine
#   vm.sh get <win path> <local>      copy a file from it
#   vm.sh shot [png]                  screenshot of the whole screen; prints the path, Read it
#   vm.sh gui 'click x y' 'keys {F5}' ...   mouse/keyboard on the desktop (see win/gui.ps1), then a screenshot path
#   vm.sh key <qemu key> ...          proxmox only: console keys, e.g. ret, esc, ctrl-alt-delete (key names only)
#   vm.sh stopui                      ssh / proxmox: end a ui script that hangs (after BUSY), in the middle of its work
#
# 'ui' needs a user logged on at the screen. One ui command at a time.
# Over ssh or proxmox a lost answer has its own message and exit code (SKILL.md, "When the answer is lost"):
# MAY HAVE STARTED 121, TIMEOUT 124, WRONG ANSWER / BUSY 125, ALREADY STARTED 126. Look before you send it again.
set -euo pipefail
S=$(cd "$(dirname "$0")" && pwd); . "$S/config.sh"
WORK=$TIA_WORK
# the time limits go into command lines (proxmox: of a root shell on the host): a whole number of seconds only
case "${1:-}" in ps|ui) lim=${3:-120} ;; pipe) lim=${2:-} ;; *) lim=1 ;; esac
[[ $lim =~ ^[1-9][0-9]{0,4}$ ]] || { echo "vm.sh $1: the time limit must be a number of seconds, nothing was started: $(printf '%q' "$lim")" >&2; exit 2; }

if [ "$TIA_TRANSPORT" = local ]; then            # ---- on the TIA machine itself ---------------------------------
  w() { cygpath -w "$1" 2>/dev/null || printf '%s\n' "$1"; }
  u() { cygpath -u "$1" 2>/dev/null || printf '%s\n' "$1"; }
  script() { local s=${1:-}; [ "$s" = - ] && s=$(cat); printf '%s' "$s"; }
  runps() { local t; t=$(mktemp); mv "$t" "$t.ps1"; printf '\xef\xbb\xbftry { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}\n%s\n' "$1" > "$t.ps1"   # with BOM: read as UTF-8
            powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$(w "$t.ps1")" </dev/null | tr -d '\r'; local rc=${PIPESTATUS[0]}; rm -f "$t.ps1"; return $rc; }
  case "${1:-}" in
    ps|ui) runps "$(script "${2:-}")" ;;
    pipe)  powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -EncodedCommand "$(printf '%s' "$3" | iconv -f utf-8 -t utf-16le | base64 | tr -d '\n')" | tr -d '\r' ;;
    put)   mkdir -p "$(dirname "$(u "$3")")"; cp "$2" "$(u "$3")" ;;
    get)   cp "$(u "$2")" "$3" ;;
    shot)  out=${2:-${TMPDIR:-/tmp}/tia-$(date +%H%M%S).png}
           powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$(w "$S/win/shot.ps1")" "$(w "$out")" </dev/null >/dev/null; echo "$out" ;;
    gui)   shift; powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$(w "$S/win/gui.ps1")" "$@" </dev/null | tr -d '\r'; sleep 1
           "$0" shot "${TIAVM_SHOT:-${TMPDIR:-/tmp}/tia-gui.png}" ;;
    key)   echo "vm.sh key: only with the proxmox transport" >&2; exit 2 ;;
    stopui) echo "vm.sh stopui: only with the ssh and proxmox transports" >&2; exit 2 ;;
    *) sed -n 2,19p "$0"; exit 2 ;;
  esac
  exit
fi

# ---- another machine: over ssh, or a Windows VM on a Proxmox host through the guest agent -----------------------------
WUSER=${TIAVM_USER:?TIAVM_USER: Windows user at the screen}
if [ "$TIA_TRANSPORT" = ssh ]; then
  : "${TIA_SSH:?TIA_SSH: the ssh command that reaches the machine, e.g. \"ssh -i ~/.ssh/key admin@host\" (in $TIA_HOME/config)}"
  VMID=ssh-$(printf '%s' "$TIA_SSH" | shasum | cut -c1-8)      # for file names on this side: one per machine
  upload() { # upload <local> <name> : scp into the home folder there, with the options of TIA_SSH (its -p is scp's -P)
    local a=() w n; for w in $TIA_SSH; do [ "$w" = -p ] && w=-P; a+=("$w"); done
    n=${#a[@]}; perl -e 'alarm shift; exec @ARGV' 180 "${a[0]%ssh}scp" -q "${a[@]:1:n-2}" "$1" "${a[n-1]}:$2" </dev/null
  }
  # run a command line there with this call's stdin, print its stdout, return its exit code
  gx() { # gx <timeout> <command...>
    local t=$1 err rc res in far="" cmd; shift; err=$(mktemp); res=$(mktemp); in=$(mktemp)
    # OpenSSH on Windows loses the end of a longer standard input now and then, and the command waits for ever (measured: 4 kB
    # 8 of 8 good, 16 kB 5 of 8, 140 kB 2 of 8). So more than 3000 bytes go over as a file, and the command reads that (pse).
    # Shorter input, a password for example, is never written to a disk there
    cat > "$in"; cmd="$* ; exit \$LASTEXITCODE"
    if [ "$(wc -c < "$in")" -gt 3000 ]; then
      far="in-$(date +%s)-$$-$RANDOM.txt"
      upload "$in" "$far" 2>"$err" || { echo "vm.sh: the input could not be copied to the TIA machine, nothing was started: $(tail -1 "$err")" >&2; rm -f "$err" "$res" "$in"; return 1; }
      cmd="\$env:TIA_IN=(Join-Path \$HOME '$far'); $* ; \$r=\$LASTEXITCODE; Remove-Item -LiteralPath \$env:TIA_IN -Force -ErrorAction SilentlyContinue; exit \$r"; : > "$in"
    fi
    perl -e 'alarm shift; exec @ARGV' $((t + 20)) $TIA_SSH "$cmd" <"$in" >"$res" 2>"$err" && rc=0 || rc=$?
    rm -f "$in"
    [ "$rc" = 142 ] && { rm -f "$err" "$res"
      echo "vm.sh: TIMEOUT, no answer from the TIA machine within $((t + 20)) s; the command may still run there, its output is lost" >&2; return 124; }
    # 255 is ssh's own exit code: no connection, or a connection lost on the way, then the output may be cut off. A
    # script that ends with 255 itself reads the same: ssh does not always say why, so the two cannot be told apart
    local lost='^(Connection (to .* )?(closed|reset)|Read from remote|client_loop|Timeout, server)|Broken pipe|not responding'
    if [ "$rc" = 255 ]; then
      # only what ssh says before a session exists proves that nothing ran, and only when no session was lost after it
      if [ ! -s "$res" ] && ! grep -qE "$lost" "$err" && grep -qE "^ssh: (connect to host|Could not resolve)|^[^ ]+: Permission denied \(|^Host key verification failed" "$err"; then
        echo "vm.sh: ssh failed, nothing was started: $(tail -1 "$err")" >&2; rm -f "$err" "$res"; return 1; fi
      echo "vm.sh: MAY HAVE STARTED: the ssh connection failed ($(tail -1 "$err")). The command may have run:" \
           "look at the state it was meant to change before you send it again" >&2
      [ -s "$res" ] && { echo "vm.sh: output that came before that, perhaps cut off:"; cat "$res"; } >&2; rm -f "$err" "$res"; return 121; fi
    answer "$rc" "$err" "$*" < "$res" && rc=0 || rc=$?
    rm -f "$err" "$res"; return "$rc"
  }
  answer() { # answer <exit code> <stderr file> <command> : stdin = the raw output; the marker line off, the rest through
    python3 -c '
import sys, re, base64, html
rc, raw = int(sys.argv[1]), open(sys.argv[2], encoding="utf-8", errors="replace").read()
out = sys.stdin.buffer.read().decode("utf-8", "surrogateescape").replace("\r", "")
err = "\n".join(l for l in raw.splitlines() if not l.startswith(("#< CLIXML", "<Objs")))
# PowerShell writes its own errors as CLIXML when nobody watches: keep their text, readable
err += "".join(html.unescape(t).replace("_x000D__x000A_", "\n") for t in re.findall(r"<S S=.Error.>(.*?)</S>", raw, re.S))
want = re.search(r"#ans-\d+-\d+-\d+", base64.b64decode(re.search(r"-EncodedCommand (\S+)", sys.argv[3]).group(1)).decode("utf-16le")).group(0)
# a profile of the remote shell may print something first; the marker is unique, so everything up to it is dropped
m = re.search(r"(?m)^\ufeff?" + want + r" *(\n|\Z)", out)
rest = out[m.end():] if m else ""
if not m:
    sys.stderr.write("vm.sh: WRONG ANSWER: no marker of this command came back; it may have run (its output is lost),"
                     " or it did not parse and never ran (the PowerShell error, if any, follows)\n" + err + "\n"); sys.exit(125)
sys.stdout.buffer.write(rest.encode("utf-8", "surrogateescape"))
if err.strip(): sys.stderr.write(err + "\n")
sys.exit(rc)' "$@"
  }
else
  : "${TIAVM_NODE_IP:?set TIAVM_NODE_IP (and TIAVM_NODE, TIAVM_ID, TIAVM_USER) in $TIA_HOME/config, see scripts/config.sh}"
  NODE=${TIAVM_NODE:?TIAVM_NODE: name of the Proxmox node}; VMID=${TIAVM_ID:?TIAVM_ID: number of the VM}; IP=$TIAVM_NODE_IP
  # All that reaches the host's root shell is these three, the time limit, key names (both checked) and base64 text
  [[ $VMID =~ ^[1-9][0-9]*$ && $NODE =~ ^[A-Za-z0-9][A-Za-z0-9-]*$ && $IP =~ ^[A-Za-z0-9][A-Za-z0-9.:-]*$ ]] || {
    echo "vm.sh: TIAVM_ID must be a number, TIAVM_NODE and TIAVM_NODE_IP plain names or addresses; nothing was sent" >&2; exit 2; }
  SSH=(ssh -o BatchMode=yes -o ControlMaster=auto -o "ControlPath=/tmp/tiavm-%r@%h" -o ControlPersist=120 "root@$IP")   # one connection, reused

  # guest exec with stdin, prints stdout, stderr to stderr, returns the guest exit code
  gx() { # gx <timeout> <command...>   (stdin is passed to the command)
    local t=$1 in out err try quiet=0; shift; in=$(cat); err=$(mktemp)
    # "guest agent is not running" usually means the command was not given, but under load the agent can also go quiet
    # after it has started it. Asking again within this call is safe only because of the token (guard).
    for try in 1 2 3 4 5 6; do
      out=$(printf '%s' "$in" | "${SSH[@]}" "qm guest exec $VMID --pass-stdin 1 --timeout $t -- $*" 2>"$err") && break
      grep -q "guest agent is not running" "$err" || break
      quiet=1                                       # from here on an earlier try may have started the command
      [ $try = 6 ] || sleep 10
    done
    if [ -z "$out" ] && [ -s "$err" ] && ! grep -q "guest agent is not running" "$err"; then
      # refused by the node before it asked the guest. Not in this list: "VM n is not running" and "PID n does not exist",
      # which qm also says when the machine or its agent went away while it waited for the end of the command
      if [ $quiet = 0 ] && grep -qE "Configuration file .* does not exist|No QEMU guest agent configured|^ssh: (connect to host|Could not resolve)" "$err"; then
        echo "vm.sh: guest exec failed, nothing was started: $(head -1 "$err")" >&2; rm -f "$err"; return 1; fi
      # any other failure (the connection to the node lost, qm ended badly) can come after the request reached the guest
      echo "vm.sh: MAY HAVE STARTED: guest exec failed ($(head -1 "$err")). The request may have reached the TIA machine:" \
           "look at the state the command was meant to change before you send it again" >&2; rm -f "$err"; return 121; fi
    grep -v "guest agent is not running" "$err" >&2 || true; rm -f "$err"
    printf '%s' "$out" | python3 -c '
import sys, json, re, base64, html
try: d = json.load(sys.stdin)
except ValueError:   # the first request may still have started the command, and a new call has a new token
    if sys.argv[2] != "1": sys.stderr.write("vm.sh: MAY HAVE STARTED: the answer of the TIA machine could not be read. The command"
                                            " may have run: look at the state it was meant to change before you send it again\n"); sys.exit(121)
    sys.stderr.write("vm.sh: MAY HAVE STARTED: the TIA machine does not answer (guest agent not running for a minute: the VM is off,"
                     " starting, hung or under load). The first request may have started the command before the agent went quiet:"
                     " look at the state it was meant to change before you send it again\n"); sys.exit(121)
if "exitcode" not in d and not d.get("exited"):
    sys.stderr.write("vm.sh: TIMEOUT, the command still runs in the guest (pid %s), its output is lost\n" % d.get("pid")); sys.exit(124)
out = d.get("out-data", "").replace("\r\n", "\n")
raw = d.get("err-data", "")
err = "\n".join(l for l in raw.splitlines() if not l.startswith(("#< CLIXML", "<Objs")))
# PowerShell writes its own errors as CLIXML when nobody watches: keep their text, readable
err += "".join(html.unescape(t).replace("_x000D__x000A_", "\n") for t in re.findall(r"<S S=.Error.>(.*?)</S>", raw, re.S))
# The result of a command that timed out stays in the guest agent; a later command that gets the same process id was
# answered with it once. Every script therefore prints its own marker first (pse), and another answer is refused.
m = re.search(r"-EncodedCommand (\S+)", sys.argv[1])
want = m and re.search(r"#ans-\d+-\d+-\d+", base64.b64decode(m.group(1)).decode("utf-16le"))
if want:
    first, _, rest = out.partition("\n")
    if first.strip().lstrip("\ufeff") != want.group(0):     # a byte-order mark may come before the first line
        sys.stderr.write("vm.sh: WRONG ANSWER: the guest agent gave no marker of this command; it may have run (its output is lost),"
                         " or it did not parse and never ran (the PowerShell error, if any, follows)\n" + err + "\n"); sys.exit(125)
    out = rest
sys.stdout.write(out)
if err.strip(): sys.stderr.write(err + "\n")
if d.get("out-truncated") or d.get("err-truncated"): sys.stderr.write("vm.sh: OUTPUT TRUNCATED by the guest agent\n")
sys.exit(d.get("exitcode", 1))' "$*" "$quiet"
  }
fi

# The guest agent can go quiet under load after it has started a command, and gx then asks again. The token, one per call,
# makes the second request a refusal instead of a second run (a setup once started three times without it).
guard() { cat <<PS
\$t='$WORK\\run\\tok-$(date +%s)-$$-$RANDOM'; New-Item -ItemType Directory -Force (Split-Path \$t) | Out-Null
try { [IO.File]::Open(\$t,'CreateNew').Close() } catch { if(Test-Path \$t){ 'ALREADY STARTED: the guest agent lost contact after the start; this command was not run twice, its output is lost'; exit 126 }; 'the token file could not be written, nothing was run: ' + \$_.Exception.Message; exit 125 }
Get-ChildItem (Split-Path \$t) -Filter 'tok-*' | ? { \$_.LastWriteTime -lt (Get-Date).AddDays(-1) } | Remove-Item -Force -ErrorAction SilentlyContinue
PS
}
enc() { printf '%s' "$1" | iconv -f utf-8 -t utf-16le | base64 | tr -d '\n'; }
pse() { echo "powershell -NoProfile -NonInteractive -ExecutionPolicy Bypass -EncodedCommand $(enc "$FROMFILE$(mark)$1")"; }
# over ssh a longer input comes as a file (gx): the command then reads that as its standard input
FROMFILE=""; if [ "$TIA_TRANSPORT" = ssh ]; then FROMFILE='if($env:TIA_IN){ $x=[IO.File]::ReadAllText($env:TIA_IN); $env:TIA_IN=$null; [Console]::SetIn((New-Object IO.StringReader $x)) }; '; fi
mark() { echo "[Console]::Out.WriteLine('#ans-$(date +%s)-$$-$RANDOM'); "; }

put() { # put <local> <win path>: base64 over stdin in 700 kB pieces
  local src=$1 dst=$2 part off=0 want have
  local tmp; tmp=$(mktemp -d); split -b 700000 "$src" "$tmp/p."   # the guest agent takes 1 MiB of input per call: 700 kB is 933 kB as base64
  for part in "$tmp"/p.*; do   # each piece goes to its own offset and none cuts the file: a repeated or late piece does no harm
    [ -e "$part" ] || continue                       # an empty file has no pieces
    base64 < "$part" | tr -d '\n' | gx 120 "$(pse "\$d=[Convert]::FromBase64String([Console]::In.ReadToEnd()); New-Item -ItemType Directory -Force (Split-Path '$dst') | Out-Null; \$f=[IO.File]::Open('$dst','OpenOrCreate'); \$null=\$f.Seek($off,'Begin'); \$f.Write(\$d,0,\$d.Length); \$f.Close()")" || { rm -rf "$tmp"; echo "vm.sh put: $dst is not complete" >&2; return 1; }
    off=$((off + $(wc -c < "$part")))
  done
  rm -rf "$tmp"
  # what an older, longer file left behind is cut off; then the content is compared: the size alone would hide a missing piece
  want=$(shasum -a 256 "$src" | cut -c1-64)
  have=$(: | gx 120 "$(pse "New-Item -ItemType Directory -Force (Split-Path '$dst') | Out-Null; \$f=[IO.File]::Open('$dst','OpenOrCreate'); \$f.SetLength($off); \$f.Close(); (Get-FileHash -LiteralPath '$dst' -Algorithm SHA256).Hash.ToLower()")" | tr -d '\r\n ')
  [ "$want" = "$have" ] || { echo "vm.sh put: $dst differs from $src after the copy" >&2; return 1; }
}
get() { # get <win path> <local>: base64 in 240 kB pieces
  local src=$1 dst=$2 off=0 n=240000 len rc=0   # small pieces: the guest agent drops larger outputs
  len=$(: | gx 60 "$(pse "(Get-Item -LiteralPath '$src' -ErrorAction Stop).Length")" | tr -d '\r\n ') || rc=$?
  case "$rc,$len" in 0,|0,*[!0-9]*|[!0]*) echo "vm.sh get: cannot read $src there" >&2; return $(( rc ? rc : 1 ));; esac
  : > "$dst"
  while [ "$off" -lt "$len" ]; do
    : | gx 120 "$(pse "\$f=[IO.File]::OpenRead('$src'); \$null=\$f.Seek($off,'Begin'); \$b=New-Object byte[] $n; \$r=\$f.Read(\$b,0,$n); \$f.Close(); [Convert]::ToBase64String(\$b,0,\$r)")" | base64 -d >> "$dst" || { rc=$?; echo "vm.sh get: $dst is not complete" >&2; return $rc; }
    off=$((off + n))
  done
  [ "$(wc -c < "$dst" | tr -d ' ')" = "$len" ] || { echo "vm.sh get: $dst has $(wc -c < "$dst" | tr -d ' ') bytes, expected $len" >&2; return 1; }
}
once() { # once <local> <win path>: put, unless this exact file went up in the last hour
  local h m; h=$(shasum "$1" | cut -c1-16); m="/tmp/tiavm-$VMID-$(basename "$1")-$h"
  [ -n "$(find "$m" -mmin -60 2>/dev/null)" ] && return 0
  put "$1" "$2" && touch "$m"
}
script() { local s=${1:-}; [ "$s" = - ] && s=$(cat); printf '%s' "$s"; }

case "${1:-}" in
  ps)  s=$(script "${2:-}")
       printf '%s' "$s" | base64 | tr -d '\n' | gx "${3:-120}" "$(pse "$(guard)"$'\n''# a script file of its own per call (named after the token): with a shared one two calls at a time ran one script twice
$f="$t.ps1"; try { [IO.File]::WriteAllText($f, [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String([Console]::In.ReadToEnd())), (New-Object Text.UTF8Encoding $true)) } catch { "the script file could not be written, nothing was run: " + $_.Exception.Message; exit 125 }
try { & $f; $rc=$LASTEXITCODE } finally { Remove-Item -LiteralPath $f -Force -ErrorAction SilentlyContinue }; exit $rc')" ;;
  ui)  s=$(script "${2:-}")                        # the script travels on stdin of the same guest call that runs it
       # as the user without elevation (the user's mapped drives and stored share logins are there); TIA_UI_ELEVATED=1: elevated
       if [ "${TIA_UI_ELEVATED:-0}" = 1 ]; then lvl=Highest task=tia-agent-ui-high; else lvl=Limited task=tia-agent-ui; fi
       lane=ui busy='tia-agent-ui*'                # a picture (shot over ssh) has a lane of its own: it must work while a ui script hangs
       if [ "${TIAVM_LANE:-}" = shot ]; then lane=pic lvl=Limited task=tia-agent-pic busy=tia-agent-pic; fi
       wrap=$(sed -e "s/@USER@/$WUSER/" -e "s/@SECS@/${3:-120}/" -e "s/@LEVEL@/$lvl/" -e "s/@TASK@/$task/g" -e "s/@LANE@/$lane/g" -e "s/@BUSY@/$busy/" <<'PS'
$w='C:\agentwork\tia\run'; New-Item -ItemType Directory -Force $w | Out-Null
# fresh files per call, named after the token: a program started by the script (TIA Portal through Openness) inherits the handle
# of the output file and keeps it open for as long as it runs, so a fixed name could not be replaced
$id = (Split-Path $t -Leaf).Substring(4); $ps = "$w\@LANE@-$id.ps1"; $out = "$w\@LANE@-$id.out"; $done = "$w\@LANE@-$id.done"
Get-ChildItem $w -Filter '@LANE@-*' | ? { $_.LastWriteTime -lt (Get-Date).AddHours(-6) } | Remove-Item -Force -ErrorAction SilentlyContinue
# one ui script at a time, plain or elevated (both use the same ui.cmd), and none of its files is touched while one runs.
# The lock file covers the time between this check and the start; Windows frees it when this process ends
$lock = $null; try { $lock = [IO.File]::Open("$w\@LANE@.lock",'OpenOrCreate','ReadWrite','None') } catch [IO.IOException] { } catch { 'the lock file could not be opened, nothing was run: ' + $_.Exception.Message; exit 125 }
if(-not $lock -or (Get-ScheduledTask -TaskName '@BUSY@' -ErrorAction SilentlyContinue | ? State -eq 'Running')){ 'BUSY: the previous ui command is still running in the desktop session; this one started nothing. Look with: vm.sh shot. If the old one hangs, end it in the middle of its work with: vm.sh stopui'; exit 125 }
try {
[IO.File]::WriteAllText($ps, [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String([Console]::In.ReadToEnd())), (New-Object Text.UTF8Encoding $true))
# hidden through wscript: a visible console would take the focus and sit on top of what the script clicks
Set-Content "$w\@LANE@.vbs" ('CreateObject("WScript.Shell").Run "cmd /c " & WScript.Arguments(0), 0, True') -Encoding ASCII -ErrorAction Stop
Set-Content "$w\@LANE@.cmd" ('powershell -NoProfile -ExecutionPolicy Bypass -File "' + $ps + '" > "' + $out + '" 2>&1 & echo done > "' + $done + '"') -Encoding ASCII -ErrorAction Stop
} catch { 'the script files could not be written, nothing was run: ' + $_.Exception.Message; exit 125 }
if(-not (Get-ScheduledTask -TaskName '@TASK@' -ErrorAction SilentlyContinue)){
  $a = New-ScheduledTaskAction -Execute 'wscript.exe' -Argument ('//B //Nologo "' + $w + '\@LANE@.vbs" "' + $w + '\@LANE@.cmd"')
  $p = New-ScheduledTaskPrincipal -UserId '@USER@' -LogonType Interactive -RunLevel @LEVEL@
  Register-ScheduledTask -TaskName '@TASK@' -Action $a -Principal $p -Force | Out-Null
}
Start-ScheduledTask -TaskName '@TASK@'
$end=(Get-Date).AddSeconds(@SECS@)
while(-not (Test-Path $done) -and (Get-Date) -lt $end){ Start-Sleep -Milliseconds 150 }
if(Test-Path $out){ Get-Content $out }
if(-not (Test-Path $done)){ "TIMEOUT (still running in the desktop session; its output so far is above, the rest goes to $out)"; exit 124 }
PS
)
       printf '%s' "$s" | base64 | tr -d '\n' | gx $(( ${3:-120} + 30 )) "$(pse "$(guard)"$'\n'"$wrap")" ;;
  pipe) gx "$2" "$(pse "$(guard)"$'\n'"$3")" ;;   # caller's stdin -> the PowerShell process
  stopui) # ends the script itself: stopping only the scheduled task frees ui but leaves the script running (and clicking).
       # Programs the script started stay. The task then ends by itself.
       : | gx 40 "$(pse "\$p = @(Get-CimInstance Win32_Process -Filter \"Name='powershell.exe'\" | ? CommandLine -like '*\\agentwork\\tia\\run\\ui*.ps1*'); \$p | % { Stop-Process -Id \$_.ProcessId -Force -ErrorAction SilentlyContinue }; \"ended: \$(\$p.Count)\"")" ;;
  put) put "$2" "$3" ;;
  get) get "$2" "$3" ;;
  shot) out=${2:-${TMPDIR:-/tmp}/vm$VMID-$(date +%H%M%S).png}
       if [ "$TIA_TRANSPORT" = ssh ]; then        # taken inside the desktop session, then fetched
         S=$(cd "$(dirname "$0")" && pwd); once "$S/win/shot.ps1" "$WORK\\run\\shot.ps1"
         TIAVM_LANE=shot "$0" ui "& '$WORK\\run\\shot.ps1' '$WORK\\run\\shot.png' | Out-Null" 40 >&2; get "$WORK\\run\\shot.png" "$out"
       else
         "${SSH[@]}" "pvesh create /nodes/$NODE/qemu/$VMID/monitor --command 'screendump /tmp/vm$VMID.ppm' >/dev/null && cat /tmp/vm$VMID.ppm" \
           | python3 -c 'import sys,PIL.Image as I; I.open(sys.stdin.buffer).save(sys.argv[1])' "$out"
       fi; echo "$out" ;;
  gui) shift; S=$(cd "$(dirname "$0")" && pwd); once "$S/win/gui.ps1" "$WORK\\run\\gui.ps1"
       args=""; for a in "$@"; do args="$args '${a//\'/\'\'}'"; done
       "$0" ui "& '$WORK\\run\\gui.ps1' $args" 90; sleep 1
       "$0" shot "${TIAVM_SHOT:-${TMPDIR:-/tmp}/vm$VMID-gui.png}" ;;
  key) [ "$TIA_TRANSPORT" = proxmox ] || { echo "vm.sh key: only with the proxmox transport" >&2; exit 2; }
       shift   # the name goes into a root shell on the Proxmox host: nothing but a key name may pass, checked before the first one is sent
       for k in "$@"; do [[ $k =~ ^[a-z0-9][a-z0-9_-]*$ ]] || { echo "vm.sh key: bad key name, nothing was sent: $(printf '%q' "$k")" >&2; exit 2; }; done
       for k in "$@"; do "${SSH[@]}" "qm sendkey $VMID $k"; done ;;
  *) sed -n 2,19p "$0"; exit 2 ;;
esac
