#!/usr/bin/env python3
"""WinCC Unified operator screens of the bottling line with PackML states (MTP1000, 1280 x 800).

Reads machines.json, line.json, products.json and the program sources (src/*.scl, src/32_Seq_PackML.graph) and
writes hmi/*.ps1, each ONE command for the TIA host (tia.sh run - 900 < <file>), run in this order:

    hmi_tags1.ps1 ..        HMI tags: every member the pages read or write ('"FILLER".PT.Status.StateCurrent' ->
                            FILLER_PT_Status_StateCurrent), each checked against src/*.scl (UDTs, FB interfaces,
                            arrays with their bounds)
    hmi_alarm_defs.ps1      discrete alarms per machine (hold reasons by kind, emergency stop, label reel low,
                            count mismatch); needs the program members AlmOn / WarnOn (see ALARM_MEMBERS below)
    hmi_line.ps1            screen 'Line' part 1: the drawn line (source, conveyors, machines, cases), line control,
                            simulation inputs. Makes the screen anew: ALWAYS run hmi_line_view.ps1 after it
    hmi_line_view.ps1       screen 'Line' part 2: the ONE machine view shared by all machines (PackML state diagram,
                            commands, mode, values, alarms), hidden until a machine is tapped; the Loaded timers
    hmi_oee.ps1             screen 'OEE': A P Q OEE bars per machine and line, stop-reason Pareto, good per hour
    hmi_shift.ps1           screen 'Shift': clock, shift, this shift's counts, the last six shift records
    hmi_alarms.ps1          screen 'Alarms' (alarm list); sets the start screen, compiles the panel and saves

Every screen file deletes and rebuilds its screen and ends with 'items N, findings M'. The command table of the
machine view (which command is allowed in which state) is derived from the transitions of Seq_PackML, not typed.

    python3 make_hmi.py              # write the files and check them; exit 1 with the list of problems
    python3 make_hmi.py --no-node    # skip the node checks

Checks: every HMI tag resolves to a member of the sources; unique item names; every item inside 1280 x 800, inside
its card or panel; no two texts / buttons / fields overlap unless stacked on purpose; texts fit their box (Arial
metrics, +6 %); ASCII only; node: every script parses, the Loaded timers run against a mock of all tags with
every machine selected in every state, every button runs, a command button writes CntrlCmd then
CmdChangeRequest only in the states the sequence allows.
"""
import argparse
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, 'src')
OUT = os.path.join(HERE, 'hmi')
BATCH_PY = os.path.normpath(os.path.join(HERE, '..', 'batchmixer', 'make_hmi.py'))
SW, SH = 1280, 800
MAX_ITEMS = 350                    # per command file (an item costs 0.2 .. 0.9 s on the machine)


def _load(name, path):
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


# the batch mixer's generator (and through it examples/devlib): PowerShell prelude and item writer, the source
# parser, the text metric; read only
bm = _load('batchmixer_make_hmi', BATCH_PY)
dm = bm.dm
ps, js_str, js_val, js_col = dm.ps, dm.js_str, dm.js_val, dm.js_col
text_w, tagname, Scl = bm.text_w, bm.tagname, bm.Scl

# ---- colours ------------------------------------------------------------------------------------------------------
PAGE, CARD, EDGE, HDR = '#E9EDF1', '#FFFFFF', '#C3CCD5', '#22313F'
INK, INK2, MUTED = '#1E2830', '#4A5866', '#7A8794'
RED_T, AMBER_T, GREEN_T, BLUE_T = '#C62828', '#8A4B00', '#1E7E34', '#1F5FA8'
BTN, BTN_INK, ON, ON_INK, OFF, OFF_INK = '#E4E8EC', '#22313F', '#3B78D8', '#FFFFFF', '#F3F5F7', '#B3BAC2'
ESTOP, ESTOP_INK, TEST_ON = '#C62828', '#FFFFFF', '#E8900C'
PALE, PALE_INK = '#F1F3F5', '#8A949E'
BELT, MARK = '#5A6672', '#FFFFFF'
# the PackML colour convention of this example (state name -> fill, text)
GREEN, LBLUE, YELLOW, ORANGE, GREY, RED = '#2E9E4F', '#A9D2F2', '#F4D03F', '#F39C3D', '#B4BCC5', '#D63B2F'
SCOL = {'Execute': (GREEN, '#FFFFFF'),
        'Idle': (LBLUE, INK), 'Complete': (LBLUE, INK), 'Completing': (LBLUE, INK),
        'Suspending': (YELLOW, INK), 'Suspended': (YELLOW, INK), 'Unsuspending': (YELLOW, INK),
        'Holding': (ORANGE, INK), 'Held': (ORANGE, INK), 'Unholding': (ORANGE, INK),
        'Stopped': (GREY, INK), 'Stopping': (GREY, INK), 'Resetting': (GREY, INK), 'Starting': (GREY, INK),
        'Aborting': (RED, '#FFFFFF'), 'Aborted': (RED, '#FFFFFF'), 'Clearing': (RED, '#FFFFFF')}
METRIC = [('A', 'availability', '#3B78D8'), ('P', 'performance', '#1AA3C8'), ('Q', 'quality', '#7B4FC9'),
          ('OEE', 'OEE', '#1E7E34')]
NAV = [('Line', 'Line'), ('OEE', 'OEE'), ('Shift', 'Shift'), ('Alarms', 'Alarms')]
SCREENS = {n for n, _ in NAV}

# stop reasons (PackTags Admin.StopReason.ID) and the Pareto slots of FB_Oee (slot 3..9 = reasons 10..16)
RSN = {0: 'none', 1: 'starved', 2: 'blocked', 10: 'short fill', 11: 'capper torque', 12: 'label out',
       13: 'vision 5 in a row', 14: 'jam', 15: 'machine fault', 16: 'emergency stop', 20: 'operator Hold',
       30: 'changeover', 31: 'no order', 32: 'break'}
SLOT = ['other', 'starved', 'blocked'] + [RSN[r] for r in range(10, 17)] + ['operator Hold', 'changeover',
                                                                          'no order / break']
TOPN = dict(RSN)
TOPN[0] = 'other'
TOPN[31] = 'no order / break'          # FB_Oee Top: slot 12 (no order and break) comes back as 31
MODES = ['', 'Production', 'Maintenance', 'Manual']

# discrete alarms: hold reasons by kind, the ones of every machine, warnings (ids as in FB_Machine)
KIND_ALARMS = {'fill': [10], 'cap': [11], 'label': [12, 13], 'pack': []}
ALL_ALARMS = [14, 15, 16]
KIND_WARN = {'label': [101], 'fill': [], 'cap': [], 'pack': []}
ALL_WARN = [102]
# the program members the alarms need in FB_Machine (HMI.md, 'Alarms'); without them hmi_alarm_defs.ps1 cannot run
ALARM_MEMBERS = {'AlmOn': 'Array[10..16] of Bool', 'WarnOn': 'Array[101..102] of Bool'}


# =====================================================================================================================
# inputs
def jload(n):
    return json.load(open(os.path.join(HERE, n)))


MJ = jload('machines.json')['machines']
LJ = jload('line.json')
PJ = jload('products.json')['products']
MACH = [m['id'] for m in MJ]
KIND = [m['kind'] for m in MJ]
N = len(MACH)
BUFS = [b['id'] for b in LJ['buffers']]
CONV = []                                  # per buffer b: (b, machine index 1.. whose infeed it is)
for b, bid in enumerate(BUFS):
    users = [i + 1 for i, m in enumerate(MJ) if m['buf_in'] == bid]
    if len(users) != 1:
        raise SystemExit('buffer %s is the infeed of %d machines' % (bid, len(users)))
    CONV.append((b, users[0]))
if [c[1] for c in CONV] != list(range(1, N + 1)):
    raise SystemExit('the buffers of line.json are not in machine order')
PACK = [i + 1 for i, k in enumerate(KIND) if k == 'pack']
PROD = {p['id']: p for p in PJ}


def camel_words(s):
    return re.sub(r'(?<=[a-z])(?=[A-Z])', ' ', s).lower()


def packml_model():
    """the state model from src/32_Seq_PackML.graph and the command numbers from the PackTags type"""
    g = open(os.path.join(SRC, '32_Seq_PackML.graph')).read()
    comments = '\n'.join(l for l in g.splitlines() if l.startswith('//'))
    num = {name: int(n) for _, name, n in re.findall(r'(\d+) (\w+)=(\d+)', comments)}
    steps = re.findall(r'^STEP (\w+)', g, re.M)
    trans = re.findall(r'^T (\w+) -> (\w+) : #(\w+)\s*$', g, re.M)
    if set(steps) != set(num) or len(steps) != 17:
        raise SystemExit('Seq_PackML: steps and state numbers in its comment do not match')
    gs = open(os.path.join(SRC, '30_g.scl')).read()
    m = re.search(r'CntrlCmd\s*:\s*DInt;\s*//(.*)', gs)
    cmds = {int(n): w for n, w in re.findall(r'(\d+) (\w+)', m.group(1))}
    cnum = {'Cmd' + w: n for n, w in cmds.items()}
    allow = {num[s]: [] for s in steps}
    acting = set()
    edges = []
    for a, b, c in trans:
        if c == 'StDone':
            acting.add(num[a])
            edges.append((a, b))
        elif c in cnum:
            allow[num[a]].append(cnum[c])
            if c not in ('CmdStop', 'CmdAbort'):
                edges.append((a, b))
        else:
            raise SystemExit('Seq_PackML: unknown condition %s' % c)
    for k in allow:
        allow[k] = sorted(set(allow[k]))
    for s in steps:
        if s not in SCOL:
            raise SystemExit('no colour for state %s' % s)
    stop_from = [s for s in steps if 3 in allow[num[s]]]
    abort_from = [s for s in steps if 8 in allow[num[s]]]
    return dict(num=num, steps=steps, allow=allow, acting=acting, cmds=cmds, edges=edges,
                stop_from=stop_from, abort_from=abort_from, mode_states=[num['Stopped'], num['Aborted']])


PM = packml_model()
NUM = PM['num']
NAME = {v: k for k, v in NUM.items()}
# Execute is acting in the standard but it is the steady producing state: no pulse there (HMI.md)
PULSE = sorted(s for s in PM['acting'] if NAME[s] != 'Execute')


def graph_steps(fn):
    return [camel_words(s) for s in re.findall(r'^STEP (\w+)', open(os.path.join(SRC, fn)).read(), re.M)]


LSEQ = graph_steps('44_Seq_Line.graph')
CSEQ = graph_steps('45_Seq_Chg.graph')


def alarm_texts():
    t = open(os.path.join(SRC, '36_FB_Machine.scl')).read()
    out = {int(i): m for i, m in re.findall(r"Id := (\d+), Value := [^,]+, Msg := '([^']*)'", t)}
    w = re.search(r"Id := #kWarn, Value := [^,]+, Msg := '([^']*)'", t)
    out[101] = w.group(1)
    return out


ALM_TXT = alarm_texts()


# =====================================================================================================================
# the tags
def own_tags():
    P = []
    pt = ['Command.CntrlCmd', 'Command.UnitMode', 'Command.MachSpeed', 'Command.CmdChangeRequest',
          'Command.UnitModeChangeRequest', 'Status.StateCurrent', 'Status.UnitModeCurrent', 'Status.CurMachSpeed',
          'Status.MachSpeed', 'Status.EquipmentInterlock.Starved', 'Status.EquipmentInterlock.Blocked',
          'Admin.ProdProcessedCount', 'Admin.ProdDefectiveCount', 'Admin.StopReason.ID', 'Admin.MachDesignSpeed']
    pt += ['Admin.Alarm[%d].%s' % (s, x) for s in range(3) for x in ('ID', 'Message')]
    pt += ['Admin.Warning[%d].%s' % (s, x) for s in range(2) for x in ('ID', 'Message')]
    oee = ['A', 'P', 'Q', 'OEE', 'HrA', 'HrP', 'HrQ', 'HrOEE', 'Stops', 'Mtbs', 'HrIdx']
    oee += ['ReasonSec[%d]' % s for s in range(13)] + ['HrCnt[%d]' % h for h in range(8)]
    oee += ['Top[%d]' % j for j in range(3)] + ['TopSec[%d]' % j for j in range(3)]
    for i, (mid, kind) in enumerate(zip(MACH, KIND), 1):
        P += ['"%s".PT.%s' % (mid, m) for m in pt]
        P += ['"%s".%s' % (mid, m) for m in ('StateSec', 'SuspCnt', 'RejCmdCnt', 'RejCmdLast', 'RejCmdState',
                                              'ModeRefCnt', 'Jog', 'ProdProcessedTotal', 'ProdDefectiveTotal',
                                              'RejRow')]
        P += ['"%s".%s' % (mid, m) for m in {'fill': ['FillCnt', 'MissedCnt'], 'cap': [],
                                              'label': ['Labels', 'ReelReplaced'],
                                              'pack': ['Cases', 'CaseFill']}[kind]]
        P += ['"%s".Oee.%s' % (mid, m) for m in oee]
        P += ['"G".Mx[%d].ConvSpdFb' % i, '"G".Mx[%d].ConvFb' % i, '"Plant".TstFault[%d]' % i,
              '"Plant".FaultCnt[%d]' % i]
    P += ['"Line".%s' % m for m in ('OpStart', 'OpRunOut', 'OpStop', 'OpEstop', 'OpReset', 'OpChange', 'NextProd',
                                    'NoOrder', 'LineState', 'Good', 'Total', 'SeqStep', 'ChgStep', 'Refused',
                                    'ChgBusy')]
    P += ['"Line".LineOee.%s' % m for m in oee]
    P += ['"G".Prod.%s' % m for m in ('Id', 'Rate', 'CaseSz', 'Vol')] + ['"G".SrcRun', '"G".ReelSize']
    for b in range(len(BUFS)):
        P += ['"G".Buf[%d].%s' % (b, m) for m in ('Cnt', 'Cap', 'Fill')] + ['"Plant".JamBuf[%d]' % b]
    P += ['"Plant".%s' % m for m in ('RandOn', 'AutoRepair', 'SrcCut', 'Packed', 'Rejects', 'Balance', 'FmtLeft',
                                     'FmtBusy', 'TechResets', 'TechReels')]
    P += ['"Shift".%s' % m for m in ('Hour', 'Minute', 'Second', 'ShiftNo', 'Break', 'NRec', 'Closed', 'OpClose')]
    for r in range(6):
        P += ['"Shift".Rec[%d].%s' % (r, m) for m in ('ShiftNo', 'DateNum', 'CloseHm')]
        P += ['"Shift".Rec[%d].Kpi[0].%s' % (r, m) for m in ('Total', 'Good', 'A', 'P', 'Q', 'OEE')]
        P += ['"Shift".Rec[%d].Kpi[0].Top[%d]' % (r, j) for j in range(3)]
        P += ['"Shift".Rec[%d].Kpi[0].TopSec[%d]' % (r, j) for j in range(3)]
        P += ['"Shift".Rec[%d].Kpi[%d].OEE' % (r, i) for i in range(1, N + 1)]
    if 'fill' in KIND:
        P.append('"LT_FILL".Pv')
    return [(tagname(p), p) for p in P]


def alarm_rows():
    """(hmi tag, plc tag, text, class) of the discrete alarms"""
    rows = []
    for mid, kind in zip(MACH, KIND):
        for a in KIND_ALARMS[kind] + ALL_ALARMS:
            rows.append(('%s_AlmOn%d' % (mid, a), '"%s".AlmOn[%d]' % (mid, a), '%s: %s (%d)' % (mid, ALM_TXT[a], a),
                         'Alarm'))
        for w in KIND_WARN[kind] + ALL_WARN:
            rows.append(('%s_WarnOn%d' % (mid, w), '"%s".WarnOn[%d]' % (mid, w), '%s: %s (%d)' % (mid, ALM_TXT[w], w),
                         'Warning'))
    return rows


TAGSET = set()


# =====================================================================================================================
EXTRA_PS = r"""function Io($n, $x, $y, $w, $h, [string]$tag, [string]$fmt, [double]$s){
  $i = HmiItem $scr HmiIOField $n @{ Left=$x; Top=$y; Width=$w; Height=$h; IOFieldType='InputOutput' }; HmiBind $i ProcessValue $tag
  try { $i.OutputFormat = $fmt } catch { $global:HmiMiss += ($n + '.OutputFormat') }; Fnt $i $s; $i }
function Fr($n, $x, $y, $w, $h, [string]$f, [string]$e){
  HmiItem $scr HmiRectangle $n @{ Left=$x; Top=$y; Width=$w; Height=$h; BackColor=$f; BorderColor=$e; BorderWidth=1; ShowFillLevel=$true } }
# a button event that is not proven yet (press / release of a hold-to-run button): the first name the enum knows
function EvOpt($i, [string[]]$evs, [string]$code){ foreach($e in $evs){ try { HmiEvent $i $e $code; return } catch { } }
  $global:HmiMiss += ($i.Name + ' event ' + ($evs -join '/')) }
"""


def prelude():
    p = dm.PRELUDE.replace('# GENERATED by make_hmi.py from devices.json - do not edit, change make_hmi.py and run it again.',
                           '# GENERATED by packml/make_hmi.py - do not edit, change make_hmi.py and run it again.')
    return p + EXTRA_PS


JS_LIB = '\n'.join([
    "function ERR(e){ if(typeof __mockErr === 'function'){ __mockErr(e); } }",
    'function R(n){ return Tags(n).Read(); }',
    'function fx(v, d){ return Number(v).toFixed(d); }',
    'var Q = {};',
    "function qv(n, pr, v){ var x = n + '.' + pr; if(Q[x] !== v){ Q[x] = v; try { Screen.Items(n)[pr] = v; } catch(e){ ERR(e); } } }",
    'function pct(v){ return Math.max(0, Math.min(100, Number(v) * 100)); }',
    'var RSN = %s;' % js_val({str(k): v for k, v in RSN.items()}),
    'var TOPN = %s;' % js_val({str(k): v for k, v in TOPN.items()}),
    "function rsn(id){ return RSN[id] || ('reason ' + id); }",
    "function topn(id){ return id < 0 ? '' : (TOPN[id] || ('reason ' + id)); }",
])


# =====================================================================================================================
class Pg:
    """one screen part: devlib's Screen (PowerShell lines and item model) plus roles, cards, groups, timer updates"""

    def __init__(self, name, title=None):
        self.s = dm.Screen(name, bg=PAGE)
        self.name = name
        self.title = title
        self.ups = []               # (item, property, JS expression): the screen's timer
        self.vups = []              # the same, run only while a machine is selected (p = its tag prefix)
        self.groups = {}
        self.g = 'base'
        self.cardn = None

    def group(self, g):
        self.g = g

    def _reg(self, role, card=True, hide=False, stack=None, on=None):
        it = self.s.items[-1]
        it.update(role=role, group=self.g, card=self.cardn if card else None, stack=stack, on=on)
        self.groups.setdefault(self.g, []).append(it['name'])
        if hide:
            self.s.ps('$i.Visible = $false')
        return it

    def up(self, n, prop, expr, view=False):
        (self.vups if view else self.ups).append((n, prop, expr))

    def rect(self, n, x, y, w, h, fill, edge='', bw=1, role='bg', card=True, hide=False, tap=None, stack=None):
        self.s.rect(n, x, y, w, h, fill, edge or fill, bw)
        it = self._reg(role, card, hide, stack)
        if tap:
            self.s.tap(tap)
        return it

    def fill(self, n, x, y, w, h, fill, edge=EDGE, tag=None):
        self.s._add('rect', n, (x, y, w, h), fill=fill, edge=edge, bw=1)
        self.s.ps('$i = Fr %s %d %d %d %d %s %s' % (ps(n), x, y, w, h, ps(fill), ps(edge)))
        if tag:
            self.s.ps('HmiBind $i FillLevel %s' % ps(tag))
        return self._reg('bg')

    def card(self, n, x, y, w, h, title=None, size=15):
        self.cardn = None
        self.rect(n, x, y, w, h, CARD, EDGE, 1, role='card', card=False)
        self.cardn = n
        if title:
            self.text(n + '_t', x + 12, y + 8, w - 24, 24, title, INK, size, True)

    def text(self, n, x, y, w, h, t, col=INK, size=12, bold=False, al='Left', sample=None, hide=False, tap=None,
             stack=None, on=None):
        self.s.text(n, x, y, w, h, t, col, size, bold, al, sample=sample)
        it = self._reg('text', hide=hide, stack=stack, on=on)
        if tap:
            self.s.tap(tap)
        return it

    def button(self, n, x, y, w, h, label, js, size=12, static=None, hide=False, stack=None):
        self.s.button(n, x, y, w, h, label, js, size)
        if static:
            self.s.ps('Opt $i @{ BackColor=%s; ForeColor=%s }' % (ps(static[0]), ps(static[1])))
        return self._reg('text', hide=hide, stack=stack)

    def io(self, n, x, y, w, h, tag, fmt='{F1}', size=14, hide=False, stack=None):
        self.s._add('io', n, (x, y, w, h), text='8888.8', size=size, bold=False)
        self.s.ps('$i = Io %s %d %d %d %d %s %s %s' % (ps(n), x, y, w, h, ps(tag), ps(fmt), size))
        it = self._reg('text', hide=hide, stack=stack)
        it['tag'] = tag
        return it

    def circle(self, n, cx, cy, r, fill, edge=''):
        self.s.circle(n, cx, cy, r, fill, edge)
        return self._reg('lamp')

    def line(self, n, x1, y1, x2, y2, col, w=2, hide=False):
        self.s._add('line', n, (min(x1, x2), min(y1, y2), abs(x2 - x1), abs(y2 - y1)), p=(x1, y1, x2, y2), col=col, lw=w)
        self.s.ps('$i = Ln %s %d %d %d %d %s %d' % (ps(n), x1, y1, x2, y2, ps(col), w))
        return self._reg('line', hide=hide)

    def hidden(self, n):
        """the selection item: a hidden 1 x 1 rectangle whose Left holds the selection (devlib's dv_sel)"""
        self.s._add('hidden', n, (0, 0, 1, 1))
        self.s.ps('$i = Rc %s 0 0 1 1 %s %s 0; $i.Visible = $false' % (ps(n), ps(HDR), ps(HDR)))
        return self._reg('hidden', card=False)

    def ev(self, names, js):
        """an extra event of the last button (press / release)"""
        self.s.scripts.append((self.s.items[-1]['name'], 'tap', js))
        self.s.ps('EvOpt $i @(%s) %s' % (', '.join(ps(e) for e in names), ps(js)))

    def count(self):
        return len(self.s.items)


def header(pg, cur):
    pg.cardn = None
    pg.rect('h_band', 0, 0, SW, 48, HDR, card=False)
    pg.text('h_title', 16, 10, 560, 28, pg.title, '#FFFFFF', 18, True)
    x0 = SW - 8 - len(NAV) * 104 - (len(NAV) - 1) * 6
    for j, (scr, lab) in enumerate(NAV):
        st = (ON, ON_INK) if scr == cur else None
        pg.button('h_nav_%s' % scr, x0 + 110 * j, 7, 104, 34, lab,
                  "HMIRuntime.UI.SysFct.ChangeScreen('%s', '~');" % scr, 13, static=st)


def timer_js(pg, extra_vars='', anim=None, view=None, interval=500):
    """the Loaded script: JS_LIB, the page's tables, upd() (every 500 ms) and an optional animation timer"""
    L = [JS_LIB, extra_vars]
    if anim:
        L.append(anim)
    L.append('function upd(){')
    if view:
        L.append(view['pre'])
    for n, prop, expr in pg.ups:
        L.append('  try { qv(%s, %s, %s); } catch(e){ ERR(e); }' % (js_str(n), js_str(prop), expr))
    if view and pg.vups:
        L.append('  if(k){')
        L.append(view['vpre'])
        for n, prop, expr in pg.vups:
            L.append('    try { qv(%s, %s, %s); } catch(e){ ERR(e); }' % (js_str(n), js_str(prop), expr))
        L.append(view['vpost'])
        L.append('  }')
    L += ['}', 'HMIRuntime.Timers.SetInterval(upd, %d);' % interval, 'upd();']
    return '\n'.join(l for l in L if l)


def B(tag):
    """JS read of a fixed tag, checked"""
    if tag not in TAGSET:
        raise SystemExit('script reads %s: no such HMI tag' % tag)
    return "R('%s')" % tag


# =====================================================================================================================
# screen 'Line', part 1: the drawn line, line control, simulation inputs
PIC = (8, 56, 1264, 288)             # the line picture card
LOW = (8, 352, 1264, 440)            # the lower area; the machine view covers exactly this
VX, VY, VW, VH = LOW
MW, MH, MY = 168, 184, 96            # machine block width, height, top
BELT_Y, BELT_H = 176, 14
SRC_W, CASE_W, OUTL = 64, 84, 24


def line_geometry():
    x_src = PIC[0] + 8
    x_case = PIC[0] + PIC[2] - 8 - CASE_W
    mw = MW if N <= 4 else int((x_case - x_src - SRC_W - OUTL - N * 70) / N)
    cl = (x_case - (x_src + SRC_W) - OUTL - N * mw) // N
    if cl < 70 or mw < 120:
        raise SystemExit('%d machines do not fit the line picture' % N)
    x = x_src + SRC_W
    conv, blocks = [], []
    for i in range(N):
        conv.append((x, cl))
        x += cl
        blocks.append(x)
        x += mw
    return x_src, x_case, mw, conv, blocks, x


def page_line():
    pg = Pg('Line', 'Bottling line - overview')
    header(pg, 'Line')
    pg.hidden('msel')
    x_src, x_case, mw, conv, blocks, x_out = line_geometry()
    pg.group('pic')
    pg.card('ln_card', *PIC)
    pg.text('ln_t', PIC[0] + 12, PIC[1] + 6, 300, 22, 'Line: tap a machine for its view', INK2, 12, True)
    pg.text('ln_prod', PIC[0] + 640, PIC[1] + 6, PIC[2] - 652, 22, '', INK2, 12, False, 'Right',
            sample='Product B 0.5 l, line rate 240 bpm, 24 per case')
    pg.up('ln_prod', 'Text', "prodTxt(%s)" % B('G_Prod_Id'))
    # belts first (under the machine frames), with their flow marks, labels and fill bars
    for (b, mi), (x0, cl) in zip(CONV, conv):
        bid = BUFS[b]
        pg.rect('ln_c%d_belt' % b, x0, BELT_Y, cl, BELT_H, BELT)
        for q in range(4):
            pg.rect('ln_c%d_f%d' % (b, q), x0 + 4 + q * (cl // 4), BELT_Y + 3, 8, 8, MARK, role='mark')
        pg.text('ln_c%d_l' % b, x0 + 2, BELT_Y + BELT_H + 8, cl - 4, 18, '', INK, 12, True, 'Center',
                sample='%s 300 / 300' % bid)
        pg.up('ln_c%d_l' % b, 'Text', "'%s ' + %s + ' / ' + %s" % (bid, B('G_Buf%d_Cnt' % b), B('G_Buf%d_Cap' % b)))
        pg.fill('ln_c%d_bar' % b, x0 + cl // 2 - 9, BELT_Y + BELT_H + 32, 18, 60, '#2F6FD6', EDGE, 'G_Buf%d_Fill' % b)
        pg.text('ln_c%d_p' % b, x0 + 2, BELT_Y + BELT_H + 96, cl - 4, 18, '', INK2, 11, False, 'Center',
                sample='100 %')
        pg.up('ln_c%d_p' % b, 'Text', "fx(%s, 0) + ' %%'" % B('G_Buf%d_Fill' % b))
    pg.rect('ln_out', x_out, BELT_Y, x_case - x_out, BELT_H, BELT)
    # source and cases
    pg.rect('ln_src', x_src, 140, SRC_W, 86, '#F4F6F8', INK2, 1)
    pg.text('ln_src_t', x_src + 2, 150, SRC_W - 4, 20, 'Source', INK, 12, True, 'Center')
    pg.text('ln_src_s', x_src + 2, 194, SRC_W - 4, 20, '', INK2, 11, False, 'Center', sample='feeding')
    pg.up('ln_src_s', 'Text', "%s ? 'feeding' : 'off'" % B('G_SrcRun'))
    pg.up('ln_src_s', 'ForeColor', "%s ? %s : %s" % (B('G_SrcRun'), js_col(GREEN_T), js_col(INK2)))
    pg.rect('ln_case', x_case, 132, CASE_W, 102, '#F4F6F8', INK2, 1)
    pg.text('ln_case_t', x_case + 2, 140, CASE_W - 4, 20, 'Cases', INK, 12, True, 'Center')
    pg.text('ln_case_n', x_case + 2, 166, CASE_W - 4, 26, '', INK, 16, True, 'Center', sample='88888')
    pg.text('ln_case_b', x_case + 2, 204, CASE_W - 4, 20, '', INK2, 11, False, 'Center', sample='open 24/24')
    if PACK:
        pk = MACH[PACK[-1] - 1]
        pg.up('ln_case_n', 'Text', "'' + %s" % B('%s_Cases' % pk))
        pg.up('ln_case_b', 'Text', "'open ' + %s + '/' + %s" % (B('%s_CaseFill' % pk), B('G_Prod_CaseSz')))
    else:
        pg.up('ln_case_n', 'Text', "'' + %s" % B('Plant_Packed'))
        pg.up('ln_case_b', 'Text', "'bottles'")
    # machines: pulse frame, block, texts (a tap anywhere on the block opens the view), selection strip
    for i, (mid, x) in enumerate(zip(MACH, blocks), 1):
        p = mid + '_'
        tap = "Screen.Items('msel').Left = %d;" % i
        pg.rect('ln_m%d_pl' % i, x - 5, MY - 5, mw + 10, MH + 10, HDR, role='bg', hide=True)
        pg.rect('ln_m%d' % i, x, MY, mw, MH, GREY, INK2, 1, role='block', tap=tap)
        rows = [('n', 6, 22, 14, True, 'LABELLER MANUAL'), ('s', 30, 24, 15, True, 'UNSUSPENDING'),
                ('w', 56, 18, 12, True, 'starved'), ('v', 80, 18, 12, False, 'Speed 330 / 330 bpm'),
                ('pc', 102, 18, 12, False, 'Processed 1234567'), ('dc', 122, 18, 12, False, 'Defective 123456'),
                ('r', 150, 18, 12, False, 'Stop: vision 5 in a row')]
        for key, dy, h, size, bold, sample in rows:
            pg.text('ln_m%d_%s' % (i, key), x + 6, MY + dy, mw - 12, h, mid if key == 'n' else '', INK, size, bold,
                    'Center', sample=sample, tap=tap, on='ln_m%d' % i)
        st = "R('%sPT_Status_StateCurrent')" % p
        for tg in ('PT_Status_StateCurrent', 'PT_Status_UnitModeCurrent', 'PT_Status_CurMachSpeed',
                   'PT_Status_MachSpeed', 'PT_Admin_ProdProcessedCount', 'PT_Admin_ProdDefectiveCount',
                   'PT_Admin_StopReason_ID', 'PT_Status_EquipmentInterlock_Starved',
                   'PT_Status_EquipmentInterlock_Blocked'):
            B(p + tg)
        pg.up('ln_m%d' % i, 'BackColor', 'stB(%s)' % st)
        for key, *_ in rows:
            pg.up('ln_m%d_%s' % (i, key), 'ForeColor', 'stF(%s)' % st)
        pg.up('ln_m%d_n' % i, 'Text', "'%s' + modeTag(R('%sPT_Status_UnitModeCurrent'))" % (mid, p))
        pg.up('ln_m%d_s' % i, 'Text', 'stN(%s)' % st)
        pg.up('ln_m%d_w' % i, 'Text', "suspWhy('%s')" % p)
        pg.up('ln_m%d_v' % i, 'Text', "'Speed ' + fx(R('%sPT_Status_CurMachSpeed'), 0) + ' / ' + fx(R('%sPT_Status_MachSpeed'), 0) + ' bpm'" % (p, p))
        pg.up('ln_m%d_pc' % i, 'Text', "'Processed ' + R('%sPT_Admin_ProdProcessedCount')" % p)
        pg.up('ln_m%d_dc' % i, 'Text', "'Defective ' + R('%sPT_Admin_ProdDefectiveCount')" % p)
        pg.up('ln_m%d_r' % i, 'Text', "'Stop: ' + rsn(R('%sPT_Admin_StopReason_ID'))" % p)
        pg.rect('ln_m%d_sel' % i, x, MY + MH + 8, mw, 6, ON, role='mark', hide=True)
        pg.up('ln_m%d_sel' % i, 'Visible', 'k == %d' % i)

    # ---- lower area: line control (left), simulation inputs (right); hidden while the machine view is open
    pg.group('lower')
    lx, ly = LOW[0], LOW[1]
    pg.card('lo_card', lx, ly, 812, LOW[3], 'Line control')
    pg.text('lo_st_l', lx + 12, ly + 40, 120, 18, 'Line state', INK2, 12)
    pg.rect('lo_st_sw', lx + 12, ly + 62, 30, 30, GREY, INK2, 1, role='lamp')
    pg.up('lo_st_sw', 'BackColor', "%s == 0 ? %s : stB(%s)" % (B('Line_LineState'), js_col('#FFFFFF'), B('Line_LineState')))
    pg.text('lo_st', lx + 50, ly + 58, 300, 36, '', INK, 24, True, sample='UNSUSPENDING')
    pg.up('lo_st', 'Text', "%s == 0 ? 'CHANGING' : stN(%s)" % (B('Line_LineState'), B('Line_LineState')))
    pg.text('lo_seq', lx + 360, ly + 40, 440, 18, '', INK2, 12, sample='Sequence: running out')
    pg.up('lo_seq', 'Text', "'Sequence: ' + (LSEQ[%s - 1] || '-')" % B('Line_SeqStep'))
    pg.text('lo_chg', lx + 360, ly + 62, 440, 18, '', INK2, 12, sample='Changeover: format change, 600 s left')
    pg.up('lo_chg', 'Text', "'Changeover: ' + (CSEQ[%s - 1] || '-') + (%s ? ', ' + fx(%s, 0) + ' s left' : '')"
          % (B('Line_ChgStep'), B('Plant_FmtBusy'), B('Plant_FmtLeft')))
    pg.text('lo_pd', lx + 360, ly + 84, 440, 18, '', INK2, 12, sample='Planned downtime: no order (OEE paused)')
    pg.up('lo_pd', 'Text', "%s ? 'Planned downtime: no order (not counted in OEE)' : (%s ? 'Changeover: planned downtime' : '')"
          % (B('Line_NoOrder'), B('Line_ChgBusy')))
    # KPI tiles
    tiles = [('oee', 'Line OEE, shift', '100.0 %', 'A 100 P 100 Q 100 %'), ('good', 'Good, shift', '8888888', 'at the labeller'),
             ('tot', 'Total, shift', '8888888', 'rejected 888888'), ('prod', 'Product in use', 'B 0.5 l', '240 bpm, 24 per case')]
    for j, (key, title, s1, s2) in enumerate(tiles):
        tx = lx + 12 + 198 * j
        pg.rect('lo_k_%s' % key, tx, ly + 104, 190, 84, '#F4F6F8', EDGE, 1)
        pg.text('lo_k_%s_t' % key, tx + 8, ly + 110, 174, 18, title, INK2, 12)
        pg.text('lo_k_%s_v' % key, tx + 8, ly + 130, 174, 32, '', INK, 22, True, sample=s1)
        pg.text('lo_k_%s_s' % key, tx + 8, ly + 164, 174, 18, '', INK2, 11, sample=s2)
    pg.up('lo_k_oee_v', 'Text', "fx(pct(%s), 1) + ' %%'" % B('Line_LineOee_OEE'))
    pg.up('lo_k_oee_s', 'Text', "'A ' + fx(pct(%s), 0) + '  P ' + fx(pct(%s), 0) + '  Q ' + fx(pct(%s), 0) + ' %%'"
          % (B('Line_LineOee_A'), B('Line_LineOee_P'), B('Line_LineOee_Q')))
    pg.up('lo_k_good_v', 'Text', "'' + %s" % B('Line_Good'))
    pg.up('lo_k_good_s', 'Text', "'at the line counting point'")
    pg.up('lo_k_tot_v', 'Text', "'' + %s" % B('Line_Total'))
    pg.up('lo_k_tot_s', 'Text', "'rejected ' + (%s - %s)" % (B('Line_Total'), B('Line_Good')))
    pg.up('lo_k_prod_v', 'Text', "prodName(%s)" % B('G_Prod_Id'))
    pg.up('lo_k_prod_s', 'Text', "fx(%s, 0) + ' bpm, ' + %s + ' per case'" % (B('G_Prod_Rate'), B('G_Prod_CaseSz')))
    # line commands
    pg.text('lo_cmd_l', lx + 12, ly + 198, 300, 18, 'Line commands', INK2, 12, True)
    x = lx + 12
    for key, lab, tag, w in (('start', 'Start', 'Line_OpStart', 140), ('runout', 'Run out', 'Line_OpRunOut', 140),
                             ('stop', 'Stop', 'Line_OpStop', 140), ('estop', 'Emergency stop', 'Line_OpEstop', 180),
                             ('reset', 'Reset', 'Line_OpReset', 140)):
        B(tag)
        pg.button('lo_%s' % key, x, ly + 220, w, 44, lab, "Tags('%s').Write(true);" % tag, 14,
                  static=(ESTOP, ESTOP_INK) if key == 'estop' else None)
        x += w + 8
    # product selection and changeover
    pg.text('lo_np_l', lx + 12, ly + 278, 300, 18, 'Next product and changeover', INK2, 12, True)
    x = lx + 12
    for pid in sorted(PROD):
        pr = PROD[pid]
        n = 'lo_np%d' % pid
        pg.button(n, x, ly + 300, 112, 40, '%s %g l' % (pr['name'], pr['vol']), "Tags('Line_NextProd').Write(%d);" % pid, 13)
        pg.up(n, 'BackColor', "%s == %d ? %s : %s" % (B('Line_NextProd'), pid, js_col(ON), js_col(BTN)))
        pg.up(n, 'ForeColor', "%s == %d ? %s : %s" % (B('Line_NextProd'), pid, js_col(ON_INK), js_col(BTN_INK)))
        x += 120
    pg.button('lo_chgb', x, ly + 300, 150, 40, 'Changeover', "Tags('Line_OpChange').Write(true);", 13)
    x += 158
    pg.button('lo_noord', x, ly + 300, 150, 40, 'No order', "let t = Tags('Line_NoOrder'); t.Write(!t.Read());", 13)
    pg.up('lo_noord', 'BackColor', "%s ? %s : %s" % (B('Line_NoOrder'), js_col(TEST_ON), js_col(BTN)))
    pg.text('lo_np_n', lx + 12, ly + 348, 788, 18, '', INK2, 12,
            sample='Changeover only from a stopped line; refused so far: 888. Format parts: 600 s.')
    pg.up('lo_np_n', 'Text', "'A changeover acts only on a stopped line; refused so far: ' + %s" % B('Line_Refused'))
    pg.text('lo_bal', lx + 12, ly + 372, 788, 18, '', INK2, 12,
            sample='Packed 8888888 bottles, rejected 888888, bottle balance 0')
    pg.up('lo_bal', 'Text', "'Packed ' + %s + ' bottles, rejected ' + %s + ', bottle balance ' + %s"
          % (B('Plant_Packed'), B('Plant_Rejects'), B('Plant_Balance')))
    pg.up('lo_bal', 'ForeColor', "%s != 0 ? %s : %s" % (B('Plant_Balance'), js_col(RED_T), js_col(INK2)))
    pg.text('lo_hint', lx + 12, ly + 400, 788, 18,
            'The line control commands the machines; each machine acts through its own PackML state model.', MUTED, 11)
    # simulation inputs
    tx, tw = lx + 820, LOW[2] - 820
    pg.card('lo_sim', tx, ly, tw, LOW[3], 'Simulation inputs')
    pg.text('lo_sim_n', tx + 12, ly + 34, tw - 24, 18, 'test only: they act on the plant model', MUTED, 11)
    bw = (tw - 24 - (N - 1) * 6) // N
    pg.text('lo_flt_l', tx + 12, ly + 60, tw - 24, 18, 'Drive fault, held while on', INK2, 12, True)
    for i, mid in enumerate(MACH, 1):
        tg = 'Plant_TstFault%d' % i
        n = 'lo_flt%d' % i
        pg.button(n, tx + 12 + (bw + 6) * (i - 1), ly + 82, bw, 36, mid, "let t = Tags('%s'); t.Write(!t.Read());" % tg, 12)
        pg.up(n, 'BackColor', "%s ? %s : %s" % (B(tg), js_col(TEST_ON), js_col(BTN)))
    nb = len(BUFS)
    bw2 = (tw - 24 - (nb - 1) * 6) // nb
    pg.text('lo_jam_l', tx + 12, ly + 132, tw - 24, 18, 'Jam: the conveyor exit passes nothing', INK2, 12, True)
    for b, bid in enumerate(BUFS):
        tg = 'Plant_JamBuf%d' % b
        n = 'lo_jam%d' % b
        pg.button(n, tx + 12 + (bw2 + 6) * b, ly + 154, bw2, 36, bid, "let t = Tags('%s'); t.Write(!t.Read());" % tg, 12)
        pg.up(n, 'BackColor', "%s ? %s : %s" % (B(tg), js_col(TEST_ON), js_col(BTN)))
    pg.text('lo_mod_l', tx + 12, ly + 204, tw - 24, 18, 'Plant model', INK2, 12, True)
    bw3 = (tw - 24 - 12) // 3
    for j, (key, lab, tg) in enumerate((('rand', 'Random faults', 'Plant_RandOn'), ('rep', 'Auto repair', 'Plant_AutoRepair'),
                                        ('cut', 'Source cut', 'Plant_SrcCut'))):
        n = 'lo_%s' % key
        pg.button(n, tx + 12 + (bw3 + 6) * j, ly + 226, bw3, 36, lab, "let t = Tags('%s'); t.Write(!t.Read());" % tg, 12)
        pg.up(n, 'BackColor', "%s ? %s : %s" % (B(tg), js_col(TEST_ON), js_col(BTN)))
    pg.text('lo_fc', tx + 12, ly + 278, tw - 24, 18, '', INK2, 12, sample='Random faults so far: 888 888 888 888')
    pg.up('lo_fc', 'Text', "'Random faults so far: ' + [%s].join(' ')" % ', '.join(B('Plant_FaultCnt%d' % i) for i in range(1, N + 1)))
    pg.text('lo_tech', tx + 12, ly + 300, tw - 24, 18, '', INK2, 12, sample='Technician: 888 drive resets, 888 reels')
    pg.up('lo_tech', 'Text', "'Technician: ' + %s + ' drive resets, ' + %s + ' reels'" % (B('Plant_TechResets'), B('Plant_TechReels')))
    pg.text('lo_sim_h', tx + 12, ly + 330, tw - 24, 18, 'orange = input on', MUTED, 11)
    return pg, mw, conv, blocks


# =====================================================================================================================
# screen 'Line', part 2: the ONE machine view (items 'mv_*'), over the lower area, hidden until a machine is tapped
DCOL, DROW, DBW, DBH = 124, 72, 100, 36
DX0, DY0 = VX + 16, VY + 52
LAYOUT = {'Unholding': (1, 0), 'Held': (2, 0), 'Holding': (3, 0),
          'Idle': (0, 1), 'Starting': (1, 1), 'Execute': (2, 1), 'Completing': (3, 1), 'Complete': (4, 1),
          'Resetting': (0, 2), 'Unsuspending': (1, 2), 'Suspended': (2, 2), 'Suspending': (3, 2),
          'Stopped': (0, 3), 'Stopping': (1, 3),
          'Clearing': (0, 4), 'Aborted': (1, 4), 'Aborting': (2, 4)}


def box(name):
    c, r = LAYOUT[name]
    return DX0 + DCOL * c, DY0 + DROW * r, DBW, DBH


def edge_pts(a, b):
    """a line from box a to box b, between their nearest edges (both boxes are neighbours in the grid)"""
    ax, ay, aw, ah = box(a)
    bx, by, bw, bh = box(b)
    dc = (bx > ax) - (bx < ax)
    dr = (by > ay) - (by < ay)
    if dr == 0:
        y = ay + ah // 2
        return (ax + aw, y, bx, y) if dc > 0 else (ax, y, bx + bw, y)
    if dc == 0:
        x = ax + aw // 2
        return (x, ay + ah, x, by) if dr > 0 else (x, ay, x, by + bh)
    x1 = ax + aw if dc > 0 else ax
    y1 = ay + ah if dr > 0 else ay
    x2 = bx if dc > 0 else bx + bw
    y2 = by if dr > 0 else by + bh
    return x1, y1, x2, y2


def name_list(names, width, size=11):
    """words wrapped into lines of a given pixel width"""
    lines, cur = [], ''
    for w in names:
        t = (cur + ', ' + w) if cur else w
        if text_w(t, size) * 1.06 > width and cur:
            lines.append(cur + ',')
            cur = w
        else:
            cur = t
    lines.append(cur)
    return lines


def view_part(pg):
    pg.group('view')
    pg.cardn = None
    allowed_states = {c: sorted(s for s, cs in PM['allow'].items() if c in cs) for c in PM['cmds']}
    MJS = js_val(MACH)
    pg.rect('mv_bg', VX, VY, VW, VH, '#F4F6F8', '#5A6672', 2, role='panel', card=False, hide=True)
    pg.rect('mv_band', VX, VY, VW, 40, HDR, card=False, hide=True)
    pg.text('mv_title', VX + 12, VY + 8, 900, 24, '', '#FFFFFF', 16, True, hide=True,
            sample='LABELLER (label) - UNSUSPENDING - Maintenance')
    pg.up('mv_title', 'Text', "M[k - 1] + ' (' + KIND[k - 1] + ') - ' + stN(st) + (mode != 1 ? ' - ' + (MODES[mode] || mode) : '')", view=True)
    pg.button('mv_close', VX + VW - 108, VY + 5, 100, 30, 'Close',
              "let k = Screen.Items('msel').Left; let M = %s; if(M[k - 1]){ Tags(M[k - 1] + '_Jog').Write(false); } "
              "Screen.Items('msel').Left = 0;" % MJS, 12, hide=True)
    # the state diagram
    for a, b in PM['edges']:
        if a not in LAYOUT or b not in LAYOUT:
            continue
        (ca, ra), (cb, rb) = LAYOUT[a], LAYOUT[b]
        if abs(ca - cb) > 1 or abs(ra - rb) > 1:
            continue                    # far apart: named in the caption instead
        pg.line('mv_e_%s_%s' % (a, b), *edge_pts(a, b), col='#8A949E', w=2, hide=True)
    for s in PM['steps']:
        x, y, w, h = box(s)
        n = NUM[s]
        pg.rect('mv_b%d' % n, x, y, w, h, PALE, '#8A949E', 1, role='bg', card=False, hide=True)
        pg.text('mv_t%d' % n, x + 2, y + 9, w - 4, 18, s, PALE_INK, 12, True, 'Center', hide=True, on='mv_b%d' % n)
    far = [(a, b) for a, b in PM['edges'] if a in LAYOUT and b in LAYOUT and
           (abs(LAYOUT[a][0] - LAYOUT[b][0]) > 1 or abs(LAYOUT[a][1] - LAYOUT[b][1]) > 1)]
    cx, cy, cw = DX0 + DCOL * 3, DY0 + DROW * 3, DCOL + DBW
    no_stop = [s for s in PM['steps'] if s not in PM['stop_from']]
    no_abort = [s for s in PM['steps'] if s not in PM['abort_from']]
    lines = name_list(['Stop acts in all but: ' + no_stop[0]] + no_stop[1:], cw)
    lines += name_list(['Abort acts in all but: ' + no_abort[0]] + no_abort[1:], cw)
    lines += ['%s -> %s by %s' % (a, b, 'Reset' if b == 'Resetting' else 'state-complete') for a, b in far]
    for j, t in enumerate(lines):
        pg.text('mv_cap%d' % j, cx, cy + 20 * j, cw, 18, t, INK2, 11, hide=True)
    if cy + 20 * len(lines) > VY + VH - 4:
        raise SystemExit('the diagram caption does not fit: %d lines' % len(lines))
    # commands, a 3 x 3 grid in CntrlCmd order
    mx = VX + 640
    pg.text('mv_cmd_h', mx, VY + 48, 300, 20, 'Commands', INK, 13, True, hide=True)
    for c, cname in sorted(PM['cmds'].items()):
        r, q = divmod(c - 1, 3)
        n = 'mv_c%d' % c
        js = ("let k = Screen.Items('msel').Left; let M = %s; let p = M[k - 1]; if(!p){ return; } p += '_'; "
              "let st = Tags(p + 'PT_Status_StateCurrent').Read(); if(%s.indexOf(st) < 0){ return; } "
              "Tags(p + 'PT_Command_CntrlCmd').Write(%d); Tags(p + 'PT_Command_CmdChangeRequest').Write(true);"
              % (MJS, js_val(allowed_states[c]), c))
        pg.button(n, mx + 102 * q, VY + 72 + 40 * r, 96, 34, cname, js, 13, hide=True)
        pg.up(n, 'BackColor', "cmdOk(st, %d) ? %s : %s" % (c, js_col(ESTOP if cname == 'Abort' else BTN), js_col(OFF)), view=True)
        pg.up(n, 'ForeColor', "cmdOk(st, %d) ? %s : %s" % (c, js_col(ESTOP_INK if cname == 'Abort' else BTN_INK), js_col(OFF_INK)), view=True)
    pg.text('mv_cmd_n', mx, VY + 192, 300, 18, 'grey: not allowed in this state (no action)', MUTED, 11, hide=True)
    # unit mode
    pg.text('mv_mode_h', mx, VY + 218, 300, 20, 'Unit mode', INK, 13, True, hide=True)
    pg.text('mv_mode', mx, VY + 240, 300, 18, '', INK2, 12, hide=True, sample='Maintenance; change in Stopped or Aborted')
    pg.up('mv_mode', 'Text', "(MODES[mode] || mode) + (modeOk(st) ? '; may change now' : '; change in Stopped or Aborted')", view=True)
    for m in (1, 2, 3):
        n = 'mv_m%d' % m
        js = ("let k = Screen.Items('msel').Left; let M = %s; let p = M[k - 1]; if(!p){ return; } p += '_'; "
              "let st = Tags(p + 'PT_Status_StateCurrent').Read(); if(%s.indexOf(st) < 0){ return; } "
              "Tags(p + 'PT_Command_UnitMode').Write(%d); Tags(p + 'PT_Command_UnitModeChangeRequest').Write(true);"
              % (MJS, js_val(PM['mode_states']), m))
        pg.button(n, mx + 102 * (m - 1), VY + 262, 96, 32, MODES[m], js, 12, hide=True)
        pg.up(n, 'BackColor', "mode == %d ? %s : (modeOk(st) ? %s : %s)" % (m, js_col(ON), js_col(BTN), js_col(OFF)), view=True)
        pg.up(n, 'ForeColor', "mode == %d ? %s : (modeOk(st) ? %s : %s)" % (m, js_col(ON_INK), js_col(BTN_INK), js_col(OFF_INK)), view=True)
    jog_on = "let k = Screen.Items('msel').Left; let M = %s; let p = M[k - 1]; if(!p){ return; } Tags(p + '_Jog').Write(%%s);" % MJS
    # hold-to-run: no Tapped event, press writes TRUE, release FALSE (event names not proven: EvOpt)
    pg.s._add('button', 'mv_jog', (mx, VY + 304, 140, 34), text='Jog (hold)', size=13)
    pg.s.ps("$i = HmiItem $scr HmiButton 'mv_jog' @{ Left=%d; Top=%d; Width=140; Height=34; Text='Jog (hold)' }; Fnt $i 13"
            % (mx, VY + 304))
    pg._reg('text', hide=True)
    pg.ev(['Down', 'Press', 'Pressed'], jog_on % 'true')
    pg.ev(['Up', 'Release', 'Released'], jog_on % 'false')
    pg.up('mv_jog', 'Visible', 'mode == 3', view=True)
    pg.text('mv_jog_n', mx + 148, VY + 312, 152, 18, 'runs while pressed', MUTED, 11, hide=True)
    pg.up('mv_jog_n', 'Visible', 'mode == 3', view=True)
    pg.text('mv_rej', mx, VY + 352, 300, 18, '', INK2, 12, hide=True, sample='Commands rejected: 8888')
    pg.up('mv_rej', 'Text', "'Commands rejected: ' + V('RejCmdCnt')", view=True)
    pg.text('mv_rejl', mx, VY + 374, 300, 18, '', INK2, 12, hide=True, sample='last: Unsuspend in Unsuspending')
    pg.up('mv_rejl', 'Text', "V('RejCmdCnt') > 0 ? 'last: ' + (CMDN[V('RejCmdLast')] || V('RejCmdLast')) + ' in ' + stT(V('RejCmdState')) : ''", view=True)
    pg.text('mv_modref', mx, VY + 396, 300, 18, '', INK2, 12, hide=True, sample='Mode changes refused: 8888')
    pg.up('mv_modref', 'Text', "'Mode changes refused: ' + V('ModeRefCnt')", view=True)
    # values
    rx, rw = VX + 956, VW - 956 - 12
    pg.text('mv_val_h', rx, VY + 48, rw, 20, 'Machine', INK, 13, True, hide=True)
    pg.text('mv_sec', rx, VY + 70, rw, 18, '', INK2, 12, hide=True, sample='In this state 88888 s, starved; suspends 888')
    pg.up('mv_sec', 'Text', "'In this state ' + fx(V('StateSec'), 0) + ' s' + (suspWhy(p) ? ', ' + suspWhy(p) : '') + '; suspends ' + V('SuspCnt')", view=True)
    pg.text('mv_rsn', rx, VY + 92, rw, 18, '', INK, 12, True, hide=True, sample='Stop reason: vision 5 in a row (13)')
    pg.up('mv_rsn', 'Text', "'Stop reason: ' + rsn(V('PT_Admin_StopReason_ID')) + ' (' + V('PT_Admin_StopReason_ID') + ')'", view=True)
    pg.text('mv_spd', rx, VY + 114, rw, 18, '', INK2, 12, hide=True, sample='Speed 330.0 bpm, set 330.0, design 330.0')
    pg.up('mv_spd', 'Text', "'Speed ' + fx(V('PT_Status_CurMachSpeed'), 1) + ' bpm, set ' + fx(V('PT_Status_MachSpeed'), 1) + ', design ' + fx(V('PT_Admin_MachDesignSpeed'), 1)", view=True)
    pg.text('mv_lim_l', rx, VY + 142, 196, 18, 'Operator limit, bpm (0 none)', INK2, 12, hide=True)
    for i, mid in enumerate(MACH, 1):
        n = 'mv_lim%d' % i
        pg.io(n, rx + 200, VY + 136, rw - 200, 30, '%s_PT_Command_MachSpeed' % mid, '{F1}', 14, hide=True, stack='lim')
        pg.up(n, 'Visible', 'k == %d' % i, view=True)
    pg.text('mv_cnt', rx, VY + 174, rw, 18, '', INK2, 12, hide=True, sample='Shift: processed 8888888, defective 888888')
    pg.up('mv_cnt', 'Text', "'Shift: processed ' + V('PT_Admin_ProdProcessedCount') + ', defective ' + V('PT_Admin_ProdDefectiveCount')", view=True)
    pg.text('mv_tot', rx, VY + 196, rw, 18, '', INK2, 12, hide=True, sample='Lifetime: 88888888 / 8888888')
    pg.up('mv_tot', 'Text', "'Lifetime: ' + V('ProdProcessedTotal') + ' / ' + V('ProdDefectiveTotal')", view=True)
    pg.text('mv_al_h', rx, VY + 222, rw, 20, 'Alarms (first slots)', INK, 13, True, hide=True)
    for s in range(3):
        n = 'mv_al%d' % s
        pg.text(n, rx, VY + 244 + 20 * s, rw, 18, '', RED_T, 12, hide=True, sample='16 Emergency stop (Abort)  [Aborting]')
        pg.up(n, 'Text', "almTxt(p, 'Alarm', %d)" % s, view=True)
    pg.text('mv_wn_h', rx, VY + 310, rw, 20, 'Warnings', INK, 13, True, hide=True)
    for s in range(2):
        n = 'mv_wn%d' % s
        pg.text(n, rx, VY + 332 + 20 * s, rw, 18, '', AMBER_T, 12, hide=True, sample='102 Count mismatch on the infeed')
        pg.up(n, 'Text', "almTxt(p, 'Warning', %d)" % s, view=True)
    pg.text('mv_k1', rx, VY + 378, rw, 18, '', INK2, 12, hide=True, sample='Filled 8888888, missed pockets 88888')
    pg.up('mv_k1', 'Text', 'kindTxt(p, KIND[k - 1], 1)', view=True)
    pg.text('mv_k2', rx, VY + 402, 150, 18, '', INK2, 12, hide=True, sample='Bowl level 100.0 %')
    pg.up('mv_k2', 'Text', 'kindTxt(p, KIND[k - 1], 2)', view=True)
    labels = [m for m, kd in zip(MACH, KIND) if kd == 'label']
    if labels:
        js = ("let k = Screen.Items('msel').Left; let M = %s; let p = M[k - 1]; if(%s.indexOf(p) < 0){ return; } "
              "Tags(p + '_ReelReplaced').Write(true);" % (MJS, js_val(labels)))
        pg.button('mv_reel', rx + 156, VY + 396, rw - 156, 32, 'Reel replaced', js, 12, hide=True)
        pg.up('mv_reel', 'Visible', "KIND[k - 1] == 'label'", view=True)


def view_js_tables():
    st_tab = {str(n): s.upper() for s, n in NUM.items()}
    stt = {str(n): s for s, n in NUM.items()}
    stb = {str(n): js_col(SCOL[s][0]) for s, n in NUM.items()}
    stf = {str(n): js_col(SCOL[s][1]) for s, n in NUM.items()}
    L = ['var M = %s, KIND = %s;' % (js_val(MACH), js_val(KIND)),
         'var STN = %s, STT = %s;' % (js_val(st_tab), js_val(stt)),
         'var STB = {%s};' % ', '.join("'%s': %s" % (k, v) for k, v in stb.items()),
         'var STF = {%s};' % ', '.join("'%s': %s" % (k, v) for k, v in stf.items()),
         'var ALLOW = %s;' % js_val({str(k): v for k, v in PM['allow'].items()}),
         'var PULSE = %s, MODEOK = %s;' % (js_val(PULSE), js_val(PM['mode_states'])),
         'var MODES = %s, CMDN = %s;' % (js_val(MODES), js_val([''] + [PM['cmds'][c] for c in sorted(PM['cmds'])])),
         "var SUSP = %s;" % js_val([NUM['Suspending'], NUM['Suspended'], NUM['Unsuspending']]),
         'var LSEQ = %s, CSEQ = %s;' % (js_val(LSEQ), js_val(CSEQ)),
         'var PRODN = %s;' % js_val({str(k): '%s %g l' % (p['name'], p['vol']) for k, p in PROD.items()}),
         'function stN(s){ return STN[s] || (\'STATE \' + s); }',
         'function stT(s){ return STT[s] || (\'state \' + s); }',
         'function stB(s){ return STB[s] || %s; }' % js_col(PALE),
         'function stF(s){ return STF[s] || %s; }' % js_col(INK),
         'function cmdOk(s, c){ return (ALLOW[s] || []).indexOf(c) >= 0; }',
         'function modeOk(s){ return MODEOK.indexOf(s) >= 0; }',
         "function modeTag(m){ return m == 2 ? ' MAINT' : (m == 3 ? ' MANUAL' : ''); }",
         "function prodName(id){ return PRODN[id] || ('product ' + id); }",
         "function prodTxt(id){ return 'Product ' + prodName(id); }",
         "function suspWhy(p){ var s = R(p + 'PT_Status_StateCurrent'); if(SUSP.indexOf(s) < 0) return ''; "
         "return R(p + 'PT_Status_EquipmentInterlock_Starved') ? 'starved' : (R(p + 'PT_Status_EquipmentInterlock_Blocked') ? 'blocked' : ''); }",
         "function almTxt(p, w, s){ var id = R(p + 'PT_Admin_' + w + s + '_ID'); "
         "if(!id) return s == 0 ? 'none' : ''; return id + '  ' + R(p + 'PT_Admin_' + w + s + '_Message'); }"]
    # kind lines of the view
    kt = ["function kindTxt(p, kd, j){",
          "  if(kd == 'fill') return j == 1 ? 'Filled ' + R(p + 'FillCnt') + ', missed pockets ' + R(p + 'MissedCnt') : "
          + ("'Bowl level ' + fx(R('LT_FILL_Pv'), 1) + ' %';" if 'fill' in KIND else "'';"),
          "  if(kd == 'cap') return j == 1 ? 'Torque rejects in a row: ' + R(p + 'RejRow') : '';",
          "  if(kd == 'label') return j == 1 ? 'Labels left ' + R(p + 'Labels') + ' of ' + R('G_ReelSize') : 'rejects in a row ' + R(p + 'RejRow');",
          "  if(kd == 'pack') return j == 1 ? 'Cases ' + R(p + 'Cases') + ', open case ' + R(p + 'CaseFill') + ' / ' + R('G_Prod_CaseSz') : '';",
          "  return ''; }"]
    return '\n'.join(L + kt)


def line_js(pg1, pv, conv, blocks):
    view_items = pv.groups.get('view', [])
    lower = pg1.groups.get('lower', [])
    special = {n for n, prop, _ in pv.vups if prop == 'Visible'}
    tables = view_js_tables() + '\n' + '\n'.join([
        'var VIEW = %s;' % js_val([n for n in view_items if n not in special]),
        'var VSPEC = %s;' % js_val(sorted(special)),
        'var LOWER = %s;' % js_val(lower),
        'var CONV = %s;' % js_val([{'b': b, 'm': mi, 'x': x0 + 4, 'span': cl - 16} for (b, mi), (x0, cl) in zip(CONV, conv)]),
        'var T = 0, OFS = %s, selOld = -1, k = 0;' % js_val([0] * len(CONV))])
    anim = '\n'.join([
        '// flow marks: 4 per conveyor, 40 px/s at 100 % conveyor speed, still at 0; slow pulse of acting states',
        'function anim(){',
        '  T++;',
        '  for(var j = 0; j < CONV.length; j++){ try {',
        "    var c = CONV[j]; var v = R('G_Mx' + c.m + '_ConvFb') ? Number(R('G_Mx' + c.m + '_ConvSpdFb')) : 0;",
        '    if(!(v > 0)) v = 0;',
        '    OFS[j] = (OFS[j] + v * 0.1) % c.span;',
        "    for(var q = 0; q < 4; q++){ qv('ln_c' + c.b + '_f' + q, 'Left', c.x + Math.round((OFS[j] + q * c.span / 4) % c.span)); }",
        '  } catch(e){ ERR(e); } }',
        '  var on = Math.floor(T / 4) % 2 == 0;',
        "  for(var i = 1; i <= M.length; i++){ try { var s = R(M[i - 1] + '_PT_Status_StateCurrent'); qv('ln_m' + i + '_pl', 'Visible', PULSE.indexOf(s) >= 0 && on); } catch(e){ ERR(e); } }",
        '}',
        'HMIRuntime.Timers.SetInterval(anim, 250);'])
    pre = '\n'.join([
        "  k = Screen.Items('msel').Left; if(!(k >= 1 && k <= M.length)) k = 0;",
        '  if(k != selOld){ selOld = k; Q = {};',
        '    for(var a = 0; a < VIEW.length; a++){ try { Screen.Items(VIEW[a]).Visible = k > 0; } catch(e){ ERR(e); } }',
        '    if(!k){ for(var a2 = 0; a2 < VSPEC.length; a2++){ try { Screen.Items(VSPEC[a2]).Visible = false; } catch(e){ ERR(e); } } }',
        '    for(var b = 0; b < LOWER.length; b++){ try { Screen.Items(LOWER[b]).Visible = k == 0; } catch(e){ ERR(e); } } }'])
    vpre = '\n'.join([
        "    var p = M[k - 1] + '_';",
        '    var V = function(m){ return R(p + m); };',
        "    var st = V('PT_Status_StateCurrent'), mode = V('PT_Status_UnitModeCurrent');",
        "    for(var sn in STN){ try { qv('mv_b' + sn, 'BackColor', sn == st ? stB(st) : %s); qv('mv_t' + sn, 'ForeColor', sn == st ? stF(st) : %s); } catch(e){ ERR(e); } }"
        % (js_col(PALE), js_col(PALE_INK))])
    pg1.ups += pv.ups
    pg1.vups = pv.vups
    return timer_js(pg1, tables, anim, dict(pre=pre, vpre=vpre, vpost=''))


# =====================================================================================================================
# screen 'OEE'
def page_oee():
    pg = Pg('OEE', 'Bottling line - OEE')
    header(pg, 'OEE')
    pg.hidden('osel')
    units = MACH + ['LINE']
    pre = ['%s_Oee_' % m for m in MACH] + ['Line_LineOee_']
    for p in pre:
        for m in ('A', 'P', 'Q', 'OEE', 'HrOEE', 'Stops', 'Mtbs', 'HrIdx'):
            B(p + m)
    # bars per unit
    cx, cy, cw, ch = 8, 56, 620, 380
    pg.card('oe_card', cx, cy, cw, ch, 'OEE this shift (bars 0..100 %)')
    for j, (m, word, col) in enumerate(METRIC):
        lx = cx + 12 + 150 * j
        pg.rect('oe_lg%d' % j, lx, cy + 40, 14, 14, col, col, 1, role='lamp')
        pg.text('oe_lgt%d' % j, lx + 20, cy + 38, 124, 18, '%s %s' % (m, word) if m != 'OEE' else 'OEE = A x P x Q', INK2, 11)
    gw = (cw - 24) // len(units)
    for u, name in enumerate(units):
        gx = cx + 12 + gw * u + (gw - 4 * 22 - 3 * 4) // 2
        for j, (m, word, col) in enumerate(METRIC):
            bx = gx + 26 * j
            n = 'oe_b%d_%d' % (u, j)
            pg.fill(n, bx, cy + 68, 22, 200, col, EDGE)
            pg.up(n, 'FillLevel', 'pct(%s)' % B(pre[u] + m))
            pg.text('oe_v%d_%d' % (u, j), bx - 2, cy + 272, 26, 16, '', INK, 11, False, 'Center', sample='100')
            pg.up('oe_v%d_%d' % (u, j), 'Text', 'fx(pct(%s), 0)' % B(pre[u] + m))
        pg.text('oe_n%d' % u, cx + 12 + gw * u, cy + 292, gw - 4, 20, name, INK, 12, True, 'Center')
        pg.text('oe_o%d' % u, cx + 12 + gw * u, cy + 314, gw - 4, 18, '', INK, 13, True, 'Center', sample='OEE 100.0 %')
        pg.up('oe_o%d' % u, 'Text', "'OEE ' + fx(pct(%s), 1) + ' %%'" % B(pre[u] + 'OEE'))
        pg.text('oe_h%d' % u, cx + 12 + gw * u, cy + 334, gw - 4, 18, '', INK2, 11, False, 'Center', sample='hour 100 %')
        pg.up('oe_h%d' % u, 'Text', "'hour ' + fx(pct(%s), 0) + ' %%'" % B(pre[u] + 'HrOEE'))
    sf = max(m['speed_factor'] for m in MJ)
    pg.text('oe_vnote', cx + 12, cy + 356, cw - 24, 18,
            'V-profile: later machines are faster by design (x%.2f), so their P reads lower.' % sf, MUTED, 11)
    # Pareto
    px, py, pw, ph = 636, 56, 636, 380
    pg.card('oe_pa', px, py, pw, ph)
    pg.text('oe_pa_t', px + 12, py + 8, pw - 24, 24, '', INK, 15, True, sample='Stop reasons this shift: LABELLER, seconds')
    pg.up('oe_pa_t', 'Text', "'Stop reasons this shift: ' + UN[sel] + ', seconds'")
    order = [len(units) - 1] + list(range(len(MACH)))         # selection index: 0 line, i machine i
    bw = (pw - 24 - (len(units) - 1) * 6) // len(units)
    for j, u in enumerate(order):
        sel = 0 if u == len(units) - 1 else u + 1
        n = 'oe_s%d' % sel
        pg.button(n, px + 12 + (bw + 6) * j, py + 38, bw, 30, units[u], "Screen.Items('osel').Left = %d;" % sel, 12)
        pg.up(n, 'BackColor', 'sel == %d ? %s : %s' % (sel, js_col(ON), js_col(BTN)))
        pg.up(n, 'ForeColor', 'sel == %d ? %s : %s' % (sel, js_col(ON_INK), js_col(BTN_INK)))
    BARX, BARW = px + 186, 300
    for r in range(13):
        y = py + 78 + 21 * r
        pg.text('oe_pl%d' % r, px + 12, y, 170, 18, '', INK, 12, sample='vision 5 in a row')
        pg.up('oe_pl%d' % r, 'Text', "PS[%d] ? SLOT[PS[%d][0]] : ''" % (r, r))
        pg.rect('oe_pb%d' % r, BARX, y + 2, BARW, 14, '#D63B2F', '#D63B2F', 1, role='bar')
        pg.up('oe_pb%d' % r, 'Width', "PS[%d] ? Math.max(2, Math.round(PS[%d][1] / PMAX * %d)) : 2" % (r, r, BARW))
        pg.up('oe_pb%d' % r, 'Visible', "!!PS[%d] && PS[%d][1] > 0" % (r, r))
        pg.text('oe_pv%d' % r, BARX + BARW + 6, y, pw - (BARX - px) - BARW - 18, 18, '', INK2, 12, False, 'Right',
                sample='88888 s')
        pg.up('oe_pv%d' % r, 'Text', "PS[%d] ? fx(PS[%d][1], 0) + ' s' : ''" % (r, r))
    pg.text('oe_stops', px + 12, py + 354, pw - 24, 18, '', INK2, 12,
            sample='Stops 8888, mean time between stops 8888.8 min of run time')
    pg.up('oe_stops', 'Text', "'Stops ' + R(UP[sel] + 'Stops') + ', mean time between stops ' + fx(R(UP[sel] + 'Mtbs'), 1) + ' min of run time'")
    # hour by hour
    hx, hy, hw, hh = 8, 444, 1264, 348
    pg.card('oe_hr', hx, hy, hw, hh)
    pg.text('oe_hr_t', hx + 12, hy + 8, 640, 24, '', INK, 15, True, sample='Good bottles per hour of the shift: LABELLER')
    pg.up('oe_hr_t', 'Text', "'Good bottles per hour of the shift: ' + UN[sel]")
    pg.text('oe_hr_tg', hx + 660, hy + 10, hw - 672, 20, '', RED_T, 12, True, 'Right',
            sample='Target 18000 per hour (line rate x 60, red line)')
    pg.up('oe_hr_tg', 'Text', "'Target ' + fx(R('G_Prod_Rate') * 60, 0) + ' per hour (line rate x 60, red line)'")
    B('G_Prod_Rate')
    gw = (hw - 24) // 8
    top, hbar = hy + 48, 220
    for h in range(8):
        bx = hx + 12 + gw * h + (gw - 72) // 2
        n = 'oe_hb%d' % h
        pg.fill(n, bx, top, 72, hbar, '#3B78D8', EDGE)
        pg.up(n, 'FillLevel', "Math.min(100, R(UP[sel] + 'HrCnt%d') / Math.max(1, R('G_Prod_Rate') * 60 * 1.25) * 100)" % h)
        pg.up(n, 'BackColor', "%d == R(UP[sel] + 'HrIdx') ? %s : %s" % (h, js_col('#1E7E34'), js_col('#3B78D8')))
        pg.text('oe_hv%d' % h, hx + 12 + gw * h, top + hbar + 4, gw - 4, 18, '', INK, 12, True, 'Center', sample='88888')
        pg.up('oe_hv%d' % h, 'Text', "'' + R(UP[sel] + 'HrCnt%d')" % h)
        pg.text('oe_hl%d' % h, hx + 12 + gw * h, top + hbar + 24, gw - 4, 18, '', INK2, 12, False, 'Center',
                sample='Hour 8 (now)')
        pg.up('oe_hl%d' % h, 'Text', "'Hour %d' + (%d == R(UP[sel] + 'HrIdx') ? ' (now)' : '')" % (h + 1, h))
    ty = top + hbar - int(hbar * 0.8)
    pg.line('oe_tgt', hx + 12, ty, hx + hw - 12, ty, RED_T, 2)
    pg.text('oe_hr_n', hx + 12, top + hbar + 48, hw - 24, 18,
            'Bar height: good bottles in that hour; the red line is the target (bars scaled to 125 % of it). '
            'Green: the running hour. Counted in Production mode only.', MUTED, 11)
    tables = '\n'.join([
        'var UN = %s;' % js_val(['LINE'] + MACH),
        'var UP = %s;' % js_val(['Line_LineOee_'] + ['%s_Oee_' % m for m in MACH]),
        'var SLOT = %s;' % js_val(SLOT),
        'var PS = [], PMAX = 1, sel = 0;'])
    for p in ['Line_LineOee_'] + ['%s_Oee_' % m for m in MACH]:
        for s in range(13):
            B('%sReasonSec%d' % (p, s))
        for h in range(8):
            B('%sHrCnt%d' % (p, h))
    pre = '\n'.join([
        "  sel = Screen.Items('osel').Left; if(!(sel >= 0 && sel < UN.length)) sel = 0;",
        '  try { PS = []; PMAX = 1;',
        "    for(var s = 0; s < SLOT.length; s++){ var v = Number(R(UP[sel] + 'ReasonSec' + s)); PS.push([s, v > 0 ? v : 0]); }",
        '    PS.sort(function(a, b){ return b[1] - a[1] || a[0] - b[0]; });',
        '    PMAX = Math.max(1, PS[0][1]);',
        '  } catch(e){ ERR(e); }'])
    return pg, timer_js(pg, tables, None, dict(pre=pre, vpre='', vpost=''))


# =====================================================================================================================
# screen 'Shift'
def page_shift():
    pg = Pg('Shift', 'Bottling line - shift report')
    header(pg, 'Shift')
    for m in ('Hour', 'Minute', 'Second', 'ShiftNo', 'Break', 'NRec', 'Closed', 'OpClose'):
        B('Shift_' + m)
    pg.card('sh_clk', 8, 56, 400, 200, 'Shift clock')
    pg.text('sh_time', 20, 88, 376, 50, '', INK, 36, True, sample='88:88:88')
    pg.up('sh_time', 'Text', "two(R('Shift_Hour')) + ':' + two(R('Shift_Minute')) + ':' + two(R('Shift_Second'))")
    pg.text('sh_no', 20, 144, 376, 22, '', INK, 14, True, sample='Shift 3 (22:00 to 06:00)')
    pg.up('sh_no', 'Text', "'Shift ' + R('Shift_ShiftNo') + ' (' + (SHT[R('Shift_ShiftNo')] || '') + ')'")
    pg.circle('sh_brk_l', 28, 186, 8, '#D5DBE1')
    pg.up('sh_brk_l', 'BackColor', "R('Shift_Break') ? %s : %s" % (js_col('#E8900C'), js_col('#D5DBE1')))
    pg.text('sh_brk', 44, 177, 200, 18, '', INK2, 12, sample='Break now (planned downtime)')
    pg.up('sh_brk', 'Text', "R('Shift_Break') ? 'Break now (planned)' : 'No break now'")
    pg.button('sh_close', 264, 172, 132, 32, 'Close shift now', "Tags('Shift_OpClose').Write(true);", 12)
    pg.text('sh_rec', 20, 214, 376, 18, '', INK2, 12, sample='Records kept 6 of 6, shifts closed 8888')
    pg.up('sh_rec', 'Text', "'Records kept ' + R('Shift_NRec') + ' of 6, shifts closed ' + R('Shift_Closed')")
    # this shift
    cx = 416
    pg.card('sh_cur', cx, 56, 856, 200, 'This shift so far')
    cols = [('Unit', 100), ('Processed', 104), ('Good', 104), ('Defective', 94), ('OEE (A, P, Q)', 210), ('Top reason', 216)]
    x = cx + 12
    xs = []
    for j, (t, w) in enumerate(cols):
        pg.text('sh_ch%d' % j, x, 88, w - 6, 18, t, INK2, 12, True)
        xs.append((x, w - 6))
        x += w
    rows = [('LINE', 'Line_Total', 'Line_Good', 'Line_LineOee_', None)] + \
           [(m, '%s_PT_Admin_ProdProcessedCount' % m, None, '%s_Oee_' % m, '%s_PT_Admin_ProdDefectiveCount' % m) for m in MACH]
    for r, (name, tot, good, op, dfc) in enumerate(rows):
        y = 112 + 24 * r
        vals = [
            ("'%s'" % name, name),
            ("'' + %s" % B(tot), '8888888'),
            ("'' + %s" % (B(good) if good else '(%s - %s)' % (B(tot), B(dfc))), '8888888'),
            ("'' + %s" % ('(%s - %s)' % (B(tot), B(good)) if good else B(dfc)), '888888'),
            ("fx(pct(%s), 1) + ' %% (' + fx(pct(%s), 0) + ', ' + fx(pct(%s), 0) + ', ' + fx(pct(%s), 0) + ')'"
             % (B(op + 'OEE'), B(op + 'A'), B(op + 'P'), B(op + 'Q')), '100.0 % (100, 100, 100)'),
            ("topn(%s) + (%s >= 0 ? ' ' + fx(%s, 0) + ' s' : '')" % (B(op + 'Top0'), B(op + 'Top0'), B(op + 'TopSec0')),
             'vision 5 in a row 88888 s')]
        for j, (expr, sample) in enumerate(vals):
            n = 'sh_c%d_%d' % (r, j)
            pg.text(n, xs[j][0], y, xs[j][1], 18, name if j == 0 else '', INK, 12, j == 0, sample=sample)
            if j:
                pg.up(n, 'Text', expr)
    # last six shifts
    pg.card('sh_hist', 8, 264, 1264, 528, 'Last six shifts (newest first)')
    hcols = [('Closed', 170), ('Shift', 70), ('Total', 110), ('Good', 110), ('Line OEE (A, P, Q)', 220)]
    mcw = (1264 - 24 - sum(w for _, w in hcols)) // N
    hcols += [('%s OEE' % m, mcw) for m in MACH]
    x = 20
    hx = []
    for j, (t, w) in enumerate(hcols):
        pg.text('sh_hh%d' % j, x, 296, w - 6, 18, t, INK2, 12, True)
        hx.append((x, w - 6))
        x += w
    for r in range(6):
        y = 322 + 76 * r
        if r % 2:
            pg.rect('sh_rb%d' % r, 14, y - 6, 1252, 70, '#F4F6F8', '#F4F6F8', 1)
        p = 'Shift_Rec%d_' % r
        for m in ('ShiftNo', 'DateNum', 'CloseHm'):
            B(p + m)
        k0 = p + 'Kpi0_'
        exprs = [
            ("recWhen(%d)" % r, '2026-12-31 23:59'),
            ("R('%sShiftNo') ? 'Shift ' + R('%sShiftNo') : ''" % (p, p), 'Shift 3'),
            ("R('%sShiftNo') ? '' + %s : ''" % (p, B(k0 + 'Total')), '8888888'),
            ("R('%sShiftNo') ? '' + %s : ''" % (p, B(k0 + 'Good')), '8888888'),
            ("R('%sShiftNo') ? fx(pct(%s), 1) + ' %% (' + fx(pct(%s), 0) + ', ' + fx(pct(%s), 0) + ', ' + fx(pct(%s), 0) + ')' : ''"
             % (p, B(k0 + 'OEE'), B(k0 + 'A'), B(k0 + 'P'), B(k0 + 'Q')), '100.0 % (100, 100, 100)')]
        exprs += [("R('%sShiftNo') ? fx(pct(%s), 1) + ' %%' : ''" % (p, B('%sKpi%d_OEE' % (p, i))), '100.0 %')
                  for i in range(1, N + 1)]
        for j, (expr, sample) in enumerate(exprs):
            n = 'sh_r%d_%d' % (r, j)
            pg.text(n, hx[j][0], y, hx[j][1], 18, '', INK, 12, j == 0, sample=sample)
            pg.up(n, 'Text', expr)
        for j in range(3):
            B(k0 + 'Top%d' % j)
            B(k0 + 'TopSec%d' % j)
        n = 'sh_r%d_top' % r
        pg.text(n, hx[1][0], y + 24, 1252 - hx[1][0], 18, '', INK2, 12,
                sample='Top reasons of the line: 1. vision 5 in a row 88888 s   2. emergency stop 88888 s   3. no order / break 88888 s')
        pg.up(n, 'Text', "recTop(%d)" % r)
    tables = '\n'.join([
        "var SHT = {1: '06:00 to 14:00', 2: '14:00 to 22:00', 3: '22:00 to 06:00'};",
        "function two(v){ return ('0' + v).slice(-2); }",
        "function recWhen(r){ var p = 'Shift_Rec' + r + '_'; if(!R(p + 'ShiftNo')) return r == 0 ? 'no shift closed yet' : '--'; "
        "var d = '' + R(p + 'DateNum'); var hm = ('0000' + R(p + 'CloseHm')).slice(-4); "
        "return d.slice(0, 4) + '-' + d.slice(4, 6) + '-' + d.slice(6, 8) + ' ' + hm.slice(0, 2) + ':' + hm.slice(2); }",
        "function recTop(r){ var p = 'Shift_Rec' + r + '_Kpi0_'; if(!R('Shift_Rec' + r + '_ShiftNo')) return ''; var a = [];",
        "  for(var j = 0; j < 3; j++){ var t = R(p + 'Top' + j); if(t >= 0) a.push((j + 1) + '. ' + topn(t) + ' ' + fx(R(p + 'TopSec' + j), 0) + ' s'); }",
        "  return 'Top reasons of the line: ' + (a.length ? a.join('   ') : 'none'); }"])
    return pg, timer_js(pg, tables, None, None, 1000)


# =====================================================================================================================
# screen 'Alarms' and the alarm definitions
def page_alarms():
    pg = Pg('Alarms', 'Bottling line - alarms')
    header(pg, 'Alarms')
    pg.text('al_note', 16, 54, 1248, 18,
            'Hold reasons and the emergency stop per machine (class Alarm), label reel low and count mismatch (class Warning).',
            INK2, 12)
    pg.s.ps("$a = HmiItem $scr HmiAlarmControl 'al_list' @{ Left=8; Top=76; Width=1264; Height=716 }; AlarmCols $a 760")
    pg.s._add('alarmctl', 'al_list', (8, 76, 1264, 716))
    pg._reg('sym', card=False)
    return pg


def build_alarm_defs(rows):
    L = [prelude(), '# discrete alarms per machine on the program members AlmOn[id] / WarnOn[id] (one Bool per id):',
         '# hold reasons by kind, jam, machine fault, emergency stop (Alarm); label reel low, count mismatch (Warning)',
         '$al = @(\n  %s)' % ',\n  '.join('@(%s, %s, %s, %s)' % (ps(t), ps(p), ps(x), ps(c)) for t, p, x, c in rows),
         r"""foreach($a in $al){ HmiTag $hmi $a[0] $a[1] | Out-Null
  $x = $hmi.DiscreteAlarms.Find($a[0]); if(-not $x){ $x = $hmi.DiscreteAlarms.Create($a[0]) }
  $x.RaisedStateTag = $a[0]; try { $x.AlarmClass = $a[3] } catch { $x.AlarmClass = 'Alarm'; $global:HmiMiss += ($a[0] + ' class ' + $a[3]) }
  $x.EventText.Items[0].Text = '<body><p>' + $a[2] + '</p></body>' }
'discrete alarms ' + $hmi.DiscreteAlarms.Count + $(if($global:HmiMiss.Count){ ', NOT SET: ' + ($global:HmiMiss -join '; ') } else { '' })"""]
    return '\n'.join(L) + '\n'


# =====================================================================================================================
# files
def ps_file(comment, pg, new=True, loaded=None, pre_del=None, tail=None):
    L = [prelude(), '# ' + comment]
    if new:
        L.append("NewScreen %s %d %d %s | Out-Null" % (ps(pg.name), SW, SH, ps(PAGE)))
    else:
        L.append("OldScreen %s | Out-Null" % ps(pg.name))
        if pre_del:
            L.append('# a second run of this part alone: its own items away first')
            L.append("foreach($o in @($scr.ScreenItems | ? { %s })){ $o.Delete() }" % pre_del)
    L += pg.s.lines
    if loaded is not None:
        if "\n'@" in loaded or loaded.startswith("'@"):
            raise SystemExit('a script line starts with a here-string end')
        L += ["# Loaded: the screen's timer(s)", "foreach($o in @($scr.EventHandlers)){ $o.Delete() }",
              "$scr.EventHandlers.Create([Enum]::Parse((HmiType 'HmiScreenEventType'), 'Loaded')).Script.ScriptCode = @'",
              loaded, "'@"]
    if tail:
        L += tail
    L.append("Done %s" % ps(comment.split(':')[0]))
    return '\n'.join(L) + '\n'


def build_tags_files(all_tags):
    files = []
    chunk = 300
    for k in range(0, len(all_tags), chunk):
        part = all_tags[k:k + chunk]
        L = [prelude(), '# HMI tags %d..%d of %d (name = data block and member path)' % (k + 1, k + len(part), len(all_tags)),
             '$n0 = $hmi.Tags.Count; $c = ($hmi.Connections | ? Partner | select -First 1).Name',
             '$tl = @(\n  %s)' % ',\n  '.join('@(%s, %s)' % (ps(n), ps(p)) for n, p in part),
             'foreach($t in $tl){ HmiTag $hmi $t[0] $t[1] $c | Out-Null }',
             "'tags before ' + $n0 + ', now ' + $hmi.Tags.Count + ', ' + [int]((Get-Date) - $global:HmiT0).TotalSeconds + ' s'"]
        files.append(('hmi_tags%d.ps1' % (k // chunk + 1), '\n'.join(L) + '\n'))
    return files


# =====================================================================================================================
# checks
SOLID = ('text', 'button', 'io', 'alarmctl')


def check_items(items, name, problems, panels):
    by = {it['name']: it for it in items}
    for it in items:
        s = ''.join(str(v) for v in (it.get('text', ''),))
        if any(ord(c) > 126 for c in s):
            problems.append('%s: %s is not ASCII' % (name, it['name']))
        if it['kind'] == 'hidden':
            continue
        x, y, w, h = it['geo']
        if x < 0 or y < 0 or x + w > SW or y + h > SH:
            problems.append('%s: %s %s leaves the screen' % (name, it['name'], it['geo']))
        box_ = None
        if it.get('group') in panels and it['name'] not in ('mv_bg',):
            box_ = panels[it['group']]
        elif it.get('card'):
            box_ = by[it['card']]['geo']
        if box_:
            cx, cy, cw, ch = box_
            if x < cx or y < cy or x + w > cx + cw or y + h > cy + ch:
                problems.append('%s: %s %s leaves its card / panel %s' % (name, it['name'], it['geo'], box_))
    for it in items:
        if it['kind'] in ('text', 'button', 'io'):
            x, y, w, h = it['geo']
            tw = text_w(it['text'], it['size'], it.get('bold', False)) * 1.06 + (12 if it['kind'] != 'text' else 0)
            if tw > w:
                problems.append('%s: %s "%s" needs %d px, has %d' % (name, it['name'], it['text'], tw, w))
            if it['size'] + 4 > h:
                problems.append('%s: %s font %s in a box %d high' % (name, it['name'], it['size'], h))
            if it['kind'] == 'text' and it['size'] < 11:
                problems.append('%s: %s font below 11' % (name, it['name']))
    sol = [it for it in items if it['kind'] in SOLID or it.get('role') in ('lamp',)]
    for i, a in enumerate(sol):
        for b in sol[i + 1:]:
            if (a.get('group') == 'view') != (b.get('group') == 'view'):
                continue                    # the view is drawn over the lower area on purpose
            if a.get('stack') and a.get('stack') == b.get('stack'):
                continue
            ax, ay, aw, ah = a['geo']
            bx, by_, bw, bh = b['geo']
            if ax < bx + bw and bx < ax + aw and ay < by_ + bh and by_ < ay + ah:
                problems.append('%s: %s overlaps %s' % (name, a['name'], b['name']))
    # the view panel: everything of the lower area fully under it (no sliver at its edge)
    if 'view' in panels:
        px, py, pw, ph = panels['view']
        for it in items:
            if it.get('group') in ('view',) or it['kind'] == 'hidden':
                continue
            x, y, w, h = it['geo']
            inside = x >= px and y >= py and x + w <= px + pw and y + h <= py + ph
            outside = x + w <= px or x >= px + pw or y + h <= py or y >= py + ph
            if not (inside or outside):
                problems.append('%s: %s lies half under the machine view' % (name, it['name']))
    # diagram lines do not run through a state box
    boxes = [it for it in items if re.match(r'mv_b\d+$', it['name'])]
    for ln in [it for it in items if it['kind'] == 'line' and it['name'].startswith('mv_e_')]:
        x1, y1, x2, y2 = ln['p']
        for t in [i / 20.0 for i in range(1, 20)]:
            px_, py_ = x1 + (x2 - x1) * t, y1 + (y2 - y1) * t
            for bx_ in boxes:
                x, y, w, h = bx_['geo']
                if x + 1 < px_ < x + w - 1 and y + 1 < py_ < y + h - 1:
                    problems.append('%s: line %s runs through %s' % (name, ln['name'], bx_['name']))
                    break


def check_scripts(pg, code, problems, where):
    for t in re.findall(r"(?:R|Tags)\('(\w+)'\)", code):
        if t not in TAGSET:
            problems.append('%s: %s reads %s: no such HMI tag' % (pg, where, t))
    for s in re.findall(r"ChangeScreen\('(\w+)'", code):
        if s not in SCREENS:
            problems.append('%s: %s changes to %s: no such screen' % (pg, where, s))
    for n in re.findall(r"Screen\.Items\('(\w+)'\)", code):
        if n not in pg_names[pg]:
            problems.append('%s: %s uses item %s: not on the screen' % (pg, where, n))


pg_names = {}


# =====================================================================================================================
# node: every script parses; the timers run against a mock; buttons; command table
MOCK = r"""
const vm = require('vm');
const D = JSON.parse(require('fs').readFileSync(process.argv[2], 'utf8'));
let fails = [];
function run(){
  for(const scr of D.screens){
    const items = {};
    for(const n of scr.items) items[n] = {Left: 0, Visible: true};
    let tags = Object.assign({}, D.init);
    let writes = [];
    let timers = [];
    const ctx = {
      Tags: (n) => { if(!(n in tags)) throw new Error('no tag ' + n); return {Read: () => tags[n], Write: (v) => { tags[n] = v; writes.push([n, v]); }}; },
      Screen: {Items: (n) => { if(!(n in items)) throw new Error('no item ' + n); return items[n]; }},
      HMIRuntime: {Timers: {SetInterval: (f, ms) => { timers.push(f); }}, UI: {SysFct: {ChangeScreen: () => {}, OpenScreenInPopup: () => {}}}},
      __mockErr: (e) => { throw e; }, Math, Number, String, JSON
    };
    vm.createContext(ctx);
    try { vm.runInContext('(function(){\n' + scr.loaded + '\n})()', ctx); } catch(e){ fails.push(scr.name + ' Loaded: ' + e.message); continue; }
    const tick = (n) => { for(let r = 0; r < n; r++) for(const f of timers) f(); };
    const scen = D.scen[scr.name] || [{}];
    for(const sc of scen){
      for(const k in sc.tags || {}) tags[k] = sc.tags[k];
      if('sel' in sc) items[sc.selItem].Left = sc.sel;
      try { tick(3); } catch(e){ fails.push(scr.name + ' timer (' + JSON.stringify(sc) + '): ' + e.message); break; }
      for(const chk of sc.expect || []){
        const v = items[chk[0]][chk[1]];
        if(v !== chk[2]) fails.push(scr.name + ' ' + JSON.stringify(sc.tags || {}) + ' sel ' + sc.sel + ': ' + chk[0] + '.' + chk[1] + ' = ' + v + ', expected ' + chk[2]);
      }
      for(const b of sc.press || []){
        writes = [];
        try { vm.runInContext('(function(){\n' + scr.taps[b] + '\n})()', ctx); } catch(e){ fails.push(scr.name + ' button ' + b + ': ' + e.message); continue; }
        const want = sc.writes[b];
        if(JSON.stringify(writes) !== JSON.stringify(want)) fails.push(scr.name + ' ' + b + ' in ' + JSON.stringify(sc.tags) + ': wrote ' + JSON.stringify(writes) + ', expected ' + JSON.stringify(want));
        for(const w of writes) tags[w[0]] = D.init[w[0]];
      }
    }
    // every button once
    for(const b in scr.taps){
      try { vm.runInContext('(function(){\n' + scr.taps[b] + '\n})()', ctx); } catch(e){ fails.push(scr.name + ' button ' + b + ': ' + e.message); }
    }
    try { tick(2); } catch(e){ fails.push(scr.name + ' timer after buttons: ' + e.message); }
  }
}
run();
if(fails.length){ console.log(fails.slice(0, 40).join('\n')); process.exit(1); }
console.log('node checks: ok');
"""


def mock_init(scl, all_tags):
    init = {}
    for n, p in all_tags:
        typ = scl.resolve(p).lower()
        if typ == 'bool':
            init[n] = False
        elif typ.startswith('string'):
            init[n] = ''
        elif 'real' in typ:
            init[n] = 12.5
        else:
            init[n] = 3
    for m in MACH:
        init['%s_PT_Status_StateCurrent' % m] = NUM['Stopped']
        init['%s_PT_Status_UnitModeCurrent' % m] = 1
        init['%s_PT_Admin_Alarm0_ID' % m] = 12
        init['%s_PT_Admin_Alarm0_Message' % m] = 'Replace label reel'
        init['%s_PT_Admin_Alarm1_ID' % m] = 0
        init['%s_PT_Admin_Alarm2_ID' % m] = 0
        init['%s_PT_Admin_Warning0_ID' % m] = 0
        init['%s_PT_Admin_Warning1_ID' % m] = 0
        for t in range(3):
            init['%s_Oee_Top%d' % (m, t)] = [1, 14, -1][t]
    for r in range(6):
        init['Shift_Rec%d_ShiftNo' % r] = 2 if r < 2 else 0
        init['Shift_Rec%d_DateNum' % r] = 20261211
        init['Shift_Rec%d_CloseHm' % r] = 1400
        for t in range(3):
            init['Shift_Rec%d_Kpi0_Top%d' % (r, t)] = [31, 1, -1][t]
    init['Line_LineState'] = 6
    init['Line_SeqStep'] = 6
    init['Line_ChgStep'] = 1
    init['G_Prod_Id'] = 1
    return init


def node_checks(screens, init, pv_taps):
    if not shutil.which('node'):
        return ['node not found: scripts not checked']
    scen = {}
    # Line: every machine selected in every state; command buttons in an allowed and a refused state
    L = []
    for i, mid in enumerate(MACH, 1):
        p = mid + '_'
        for s in PM['steps']:
            n = NUM[s]
            sc = {'sel': i, 'selItem': 'msel', 'tags': {p + 'PT_Status_StateCurrent': n},
                  'expect': [['mv_b%d' % n, 'BackColor', int(js_col(SCOL[s][0]), 16)],
                             ['ln_m%d' % i, 'BackColor', int(js_col(SCOL[s][0]), 16)],
                             ['mv_bg', 'Visible', True], ['lo_card', 'Visible', False]],
                  'press': [], 'writes': {}}
            for c in sorted(PM['cmds']):
                b = 'mv_c%d' % c
                ok = c in PM['allow'][n]
                sc['expect'].append([b, 'BackColor', int(js_col((ESTOP if PM['cmds'][c] == 'Abort' else BTN) if ok else OFF), 16)])
                sc['press'].append(b)
                sc['writes'][b] = [[p + 'PT_Command_CntrlCmd', c], [p + 'PT_Command_CmdChangeRequest', True]] if ok else []
            for m in (1, 2, 3):
                b = 'mv_m%d' % m
                sc['press'].append(b)
                sc['writes'][b] = ([[p + 'PT_Command_UnitMode', m], [p + 'PT_Command_UnitModeChangeRequest', True]]
                                   if n in PM['mode_states'] else [])
            L.append(sc)
    L.append({'sel': 0, 'selItem': 'msel', 'expect': [['mv_bg', 'Visible', False], ['lo_card', 'Visible', True]]})
    scen['Line'] = L
    scen['OEE'] = [{'sel': s, 'selItem': 'osel'} for s in range(N + 1)]
    data = {'init': init, 'scen': scen, 'screens': []}
    for name, (pg, js) in screens.items():
        taps = {}
        for it, kind, code in pg.s.scripts:
            taps[it if it not in taps else it + '#2'] = code
        data['screens'].append({'name': name, 'items': [i['name'] for i in pg.s.items], 'loaded': js or '', 'taps': taps})
    d = tempfile.mkdtemp()
    fj, fm = os.path.join(d, 'data.json'), os.path.join(d, 'mock.js')
    json.dump(data, open(fj, 'w'))
    open(fm, 'w').write(MOCK)
    r = subprocess.run(['node', fm, fj], capture_output=True, text=True)
    shutil.rmtree(d, ignore_errors=True)
    if r.returncode:
        return ['node: ' + l for l in (r.stdout + r.stderr).strip().splitlines()]
    print(r.stdout.strip())
    return []


# =====================================================================================================================
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--no-node', action='store_true')
    a = ap.parse_args()
    scl = Scl(SRC)
    all_tags = own_tags()
    problems = []
    for n, p in all_tags:
        try:
            scl.resolve(p)
        except ValueError as e:
            problems.append('tag %s: %s' % (n, e))
    if len({n for n, _ in all_tags}) != len(all_tags):
        problems.append('HMI tag names twice')
    TAGSET.update(n for n, _ in all_tags)
    arows = alarm_rows()
    fbm = scl.fbs['FB_Machine']
    missing = [m for m in ALARM_MEMBERS if m not in fbm]
    if not missing:
        for t, p, _, _ in arows:
            try:
                scl.resolve(p)
            except ValueError as e:
                problems.append('alarm tag %s: %s' % (t, e))

    pg1, mw, conv, blocks = page_line()
    pv = Pg('Line')
    pv.s.names = set(pg1.s.names)        # one screen: names unique across both parts
    view_part(pv)
    pv.s.items = [i for i in pv.s.items]
    js_line = line_js(pg1, pv, conv, blocks)
    pg_oee, js_oee = page_oee()
    pg_sh, js_sh = page_shift()
    pg_al = page_alarms()

    # checks of the item models
    both = Pg('Line')
    both.s.items = pg1.s.items + pv.s.items
    both.s.scripts = pg1.s.scripts + pv.s.scripts
    for nm, pg in (('Line', both), ('OEE', pg_oee), ('Shift', pg_sh), ('Alarms', pg_al)):
        pg_names[nm] = {i['name'] for i in pg.s.items}
        check_items(pg.s.items, nm, problems, {'view': (VX, VY, VW, VH)} if nm == 'Line' else {})
    for nm, pg, js in (('Line', both, js_line), ('OEE', pg_oee, js_oee), ('Shift', pg_sh, js_sh), ('Alarms', pg_al, '')):
        check_scripts(nm, js, problems, 'Loaded')
        for it, kind, code in pg.s.scripts:
            check_scripts(nm, code, problems, it)
    for nm, pg in (('Line part 1', pg1), ('Line part 2', pv), ('OEE', pg_oee), ('Shift', pg_sh), ('Alarms', pg_al)):
        if pg.count() > MAX_ITEMS:
            problems.append('%s: %d items, more than %d' % (nm, pg.count(), MAX_ITEMS))

    files = build_tags_files(all_tags)
    files.append(('hmi_alarm_defs.ps1', build_alarm_defs(arows)))
    files.append(('hmi_line.ps1', ps_file("Line part 1: the drawn line, line control, simulation inputs. Makes the screen anew: run hmi_line_view.ps1 after it", pg1)))
    files.append(('hmi_line_view.ps1', ps_file("Line part 2: the shared machine view (items mv_*) and the Loaded timers", pv,
                                               new=False, loaded=js_line, pre_del="$_.Name -like 'mv_*'")))
    files.append(('hmi_oee.ps1', ps_file('OEE: bars per machine and line, stop-reason Pareto, good per hour', pg_oee, loaded=js_oee)))
    files.append(('hmi_shift.ps1', ps_file('Shift: clock, this shift, the last six records', pg_sh, loaded=js_sh)))
    files.append(('hmi_alarms.ps1', ps_file('Alarms: the alarm list; start screen, compile, save', pg_al,
                                            tail=["$hmi.RuntimeSettings.StartScreen = 'Line'", 'TiaCompile $hdev', '$proj.Save()'])))
    for fn, txt in files:
        if any(ord(c) > 126 for c in txt.replace('\n', '')):
            problems.append('%s: not ASCII' % fn)

    if not a.no_node:
        init = mock_init(scl, all_tags)
        screens = {'Line': (both, js_line), 'OEE': (pg_oee, js_oee), 'Shift': (pg_sh, js_sh), 'Alarms': (pg_al, '')}
        problems += node_checks(screens, init, None)

    os.makedirs(OUT, exist_ok=True)
    for f in os.listdir(OUT):
        if f.endswith('.ps1'):
            os.remove(os.path.join(OUT, f))
    for fn, txt in files:
        open(os.path.join(OUT, fn), 'w', newline='\n').write(txt)
    print('tags %d in %d files, discrete alarms %d' % (len(all_tags), len(build_tags_files(all_tags)), len(arows)))
    for nm, pg in (('hmi_line.ps1', pg1), ('hmi_line_view.ps1', pv), ('hmi_oee.ps1', pg_oee), ('hmi_shift.ps1', pg_sh),
                   ('hmi_alarms.ps1', pg_al)):
        print('%-20s %4d items' % (nm, pg.count()))
    print('command table (state: allowed CntrlCmd) from Seq_PackML: ' +
          ', '.join('%s %s' % (NAME[s], PM['allow'][s]) for s in sorted(PM['allow'])))
    if missing:
        print('NOTE: FB_Machine has no %s: hmi_alarm_defs.ps1 needs them (HMI.md, "Alarms")' % ' / '.join(missing))
    if problems:
        print('\n'.join(problems[:80]))
        print('%d problems' % len(problems))
        sys.exit(1)
    print('checks: ok')


if __name__ == '__main__':
    main()
