# config.sh - settings shared by the scripts; sourced, not run.
#
# Where the scripts run:
#   - on the Windows machine that runs TIA Portal, in Git Bash (what Claude Code uses there): nothing to set.
#   - on another machine, reaching the Windows machine over ssh (OpenSSH server there, key login, PowerShell as
#     the remote shell, the user an administrator): TIA_TRANSPORT=ssh, TIA_SSH="ssh -i <key> <user>@<host>" and
#     TIAVM_USER (the Windows user logged on at the screen).
#   - on another machine, reaching a Windows VM on a Proxmox host through the qemu guest agent: TIA_TRANSPORT=proxmox
#     and TIAVM_NODE, TIAVM_NODE_IP, TIAVM_ID, TIAVM_USER (root ssh by key to the host).
# TIA_CONFIG names another settings file than <work folder>/config (to switch between machines).
# Settings come from the environment or from the file <work folder>/config (plain NAME=value lines, shell syntax);
# the work folder is ~/.tia-portal (TIA_HOME).
TIA_HOME=${TIA_HOME:-$HOME/.tia-portal}
if [ -n "${TIA_CONFIG:-}" ]; then . "$TIA_CONFIG"; elif [ -f "$TIA_HOME/config" ]; then . "$TIA_HOME/config"; fi
TIA_WORK=${TIA_WORK:-'C:\agentwork\tia'}               # work folder on the TIA machine
if [ -z "${TIA_TRANSPORT:-}" ]; then
  case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*) TIA_TRANSPORT=local;; *) TIA_TRANSPORT=proxmox;; esac
fi
PY=python3                                             # one that really runs: on Windows "python3" may be the Store's stub
for c in python3 python py; do "$c" -c 'import sys' >/dev/null 2>&1 && { PY=$c; break; }; done
export TIA_HOME TIA_WORK TIA_TRANSPORT PY
if [ -n "${TIA_SSH:-}" ]; then export TIA_SSH; fi
