#!/usr/bin/env python3
"""WinCC Unified operator screens of the wastewater pumping stations (MTP1000 Unified Comfort, 1280 x 800).

Reads stations.json and the program sources (src/*.scl, src/*.graph) and writes hmi/*.ps1, each ONE command for the
TIA host (needs the HMI device first: tia.sh hmi). The run order (also in README.md, "Build and run"):

    python3 make_hmi.py                         # writes hmi/, checks it (exit 1 with the list of problems)
    tia.sh run - 900 < hmi/hmi_tags1.ps1        # HMI tags, in several files: G_, Net_, S<n>_<member>,
    tia.sh run - 900 < hmi/hmi_tags2.ps1        #   S<n>P<p>_<member> (dots and brackets of the PLC path become _),
    tia.sh run - 900 < hmi/hmi_tags3.ps1        #   and the internal tag HmiSt (station selection across screens)
    tia.sh run - 900 < hmi/hmi_alarms_st.ps1    # discrete alarms on S<n>.Alm[b] (json text, priority, action)
    tia.sh run - 900 < hmi/hmi_alarms_pu.ps1    # discrete alarms on S<n>P<p>.Alm[b]
    tia.sh run - 900 < hmi/hmi_network.ps1      # screen 'Network' part 1 (anew): top bar, station tiles
    tia.sh run - 900 < hmi/hmi_network2.ps1     #   part 2: treatment plant tile, mains, Loaded timer
    tia.sh run - 900 < hmi/hmi_station.ps1      # screen 'Station' part 1 (anew): the wet well in section
    tia.sh run - 900 < hmi/hmi_station2.ps1     #   part 2: cards (station, level controller, four sequences)
    tia.sh run - 900 < hmi/hmi_station3.ps1     #   part 3: the ONE pump view of all pumps, Loaded timers
    tia.sh run - 900 < hmi/hmi_kpi.ps1          # screen 'KPI': per station today / yesterday, overflow log
    tia.sh run - 900 < hmi/hmi_trends.ps1       # screen 'Trends': level and flow trend controls, capacity per pump
    tia.sh run - 900 < hmi/hmi_styles.ps1       # screen 'Styles': three numbered versions of the well picture
    tia.sh run - 900 < hmi/hmi_alarms.ps1       # screen 'Alarms' (alarm list); start screen 'Network', compile, save
    tia.sh hmi-start

A part 1 file deletes and rebuilds its screen: ALWAYS run the later parts of that screen after it. A later part
deletes its own items first, so it can run alone again. Every screen file ends with 'items N, findings M'; a line
'NOT SET (n): ...' lists properties or events the machine refused (the rest of the file still ran).

Selection (no tag prefix on screen windows in Unified, and no faceplate type by Openness): the station page is
ONE page for all stations. The selected station lives in the hidden item 'ssel' (its Left) on the page and in the
HMI internal tag 'HmiSt', so a tap on a network tile can open the page on that station; the page's timer takes a
change of HmiSt into 'ssel' and builds every tag name at run time ('S' + k + '_Level'). The pump view is ONE set
of items (pv_*) over the right column of the station page; a tap on a pump writes 1..3 into the hidden item 'psel'
(0 = closed). Every button reads 'ssel' / 'psel' at the press.

Checks before writing: every HMI tag resolves to a member of src/*.scl (GRAPH instance data blocks: S_NO); item
names unique per screen; every item inside 1280 x 800, inside its card, and inside or outside the pump view panel
(never half under it); no two texts / buttons / lamps overlap unless stacked on purpose; texts fit their box
(Arial metrics + 6 %); every tag and item a script names literally exists; ASCII only; node: every Loaded timer and
button runs against a mock of all tags, every station x every pump x every state value, and the buttons write the
expected tags.

    python3 make_hmi.py              # write and check
    python3 make_hmi.py --no-node    # skip the node checks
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
MAX_ITEMS = 160                    # per command file (an item costs 0.2 .. 0.9 s on the machine; ~3 min max)
TAG_CHUNK = 240


def _load(name, path):
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


# the batch mixer's generator (and through it examples/devlib): PowerShell prelude, source parser, text metric
bm = _load('batchmixer_make_hmi', BATCH_PY)
dm = bm.dm
ps, js_str, js_val, js_col = dm.ps, dm.js_str, dm.js_val, dm.js_col
text_w, tagname, Scl = bm.text_w, bm.tagname, bm.Scl

# ---- colours ------------------------------------------------------------------------------------------------------
PAGE, CARD, EDGE, HDR = '#E9EDF1', '#FFFFFF', '#C3CCD5', '#1F2A36'
INK, INK2, MUTED, HINK = '#1E2830', '#4A5866', '#7A8794', '#C9D3DD'
BLUE_T, RED_T, AMBER_T, GREEN_T = '#1F5FA8', '#C62828', '#8A4B00', '#1E7E34'
ON, ON_INK, BTN, BTN_INK, OFF, OFF_INK = '#13808A', '#FFFFFF', '#E4E8EC', '#22313F', '#F3F5F7', '#B3BAC2'
CHIP, CHIP_INK = '#E9EDF1', '#4A5866'
GREEN, RED, AMBER, YELLOW, PURPLE, BLUEC = '#1E9E3E', '#D0201B', '#E8900C', '#E2B400', '#7B4FC9', '#3B78D8'
STOPC, OFFC, DARKC, PALE = '#8C97A3', '#4A5866', '#5F6B78', '#C9D0D7'
WATER, WALL, PIPE, MARK, INSIDE, STALE = '#9CC3EC', '#B8C1CA', '#5F6B78', '#FFFFFF', '#F4F7FA', '#DDE2E7'
PENS = ['#1F5FA8', '#1E9E3E', '#E8900C', '#7B4FC9', '#C62828']

STN = ['Idle', 'Pumping', 'Storm', 'Float backup', 'Pump-down', 'No supply', 'Hold', 'No pump available']
STC = [STOPC, GREEN, BLUEC, AMBER, ON, RED, AMBER, RED]
# pump PState 0..13 (DESIGN.md): long name (pump view), short name (under the pump), colour
PSN = ['Stopped', 'Running', 'Fault', 'Blocked', 'Thermal wait', 'Thermal lockout', 'Dry-run wait', 'Dry-run fault',
       'Anti-ragging', 'Resting', 'Start limit', 'Off', 'Manual', 'No supply']
PSW = ['stopped', 'running', 'fault', 'blocked', 'thermal wait', 'th. lockout', 'dry-run wait', 'dry-run fault',
       'anti-ragging', 'resting', 'start limit', 'off', 'manual', 'no supply']
PSC = [STOPC, GREEN, RED, RED, AMBER, RED, AMBER, RED, PURPLE, '#6F9FD8', AMBER, OFFC, BLUEC, DARKC]
PRN = ['none', 'call-out (1)', 'priority 2', 'priority 3']
PRC = [PALE, RED, AMBER, YELLOW]
PDEND = ['-', 'snore level', 'low current', 'time', 'abort', 'start failed']
LTN = ['ok', 'signal fault', 'frozen', 'contradiction']
UPRIO = {1: 12, 2: 8, 3: 4}            # json priority (1 call-out) -> Unified alarm Priority (higher = more urgent)
NAV = [('Network', 'Network'), ('Station', 'Station'), ('KPI', 'KPI'), ('Trends', 'Trends'), ('Alarms', 'Alarms'),
       ('Styles', 'Styles')]
SCREENS = {n for n, _ in NAV}
WARPS = [1, 10, 60]

# =====================================================================================================================
# inputs
J = json.load(open(os.path.join(HERE, 'stations.json')))
STA = J['stations']
IDS = [s['id'] for s in STA]
if IDS != list(range(1, len(IDS) + 1)):
    raise SystemExit('stations.json: ids must be 1..n in order')
NS = len(IDS)
if any(len(s['pumps']) != 3 for s in STA):
    raise SystemExit('the pictures draw three pumps per station')
if NS > 3:
    raise SystemExit('the network page has room for three station tiles')
SNAME = {s['id']: s['name'] for s in STA}
PNAME = {(s['id'], p): pm['name'] for s in STA for p, pm in enumerate(s['pumps'], 1)}
DOWN = {s['id']: s['down'] for s in STA}
TY, PU, MO = J['type'], J['pump'], J['model']
ALM_S, ALM_P = J['alarms']['station'], J['alarms']['pump']


def down_name(n):
    d = DOWN[n]
    return SNAME[d] if d else 'the treatment plant'


def graph(fn):
    txt = open(os.path.join(SRC, fn)).read()
    name = re.search(r'^GRAPH "(\w+)"', txt, re.M).group(1)
    steps = re.findall(r'^STEP (\w+)', txt, re.M)
    trans = [(a, b, c.strip()) for a, b, c in re.findall(r'^T (\w+) -> (\w+) : (.+)$', txt, re.M)]
    return name, steps, trans


def join_or(ph):
    return ph[0] if len(ph) == 1 else ', '.join(ph[:-1]) + ' or ' + ph[-1]


def waits(fn, phrases, means=None):
    """'waits for' text per step number (index 0 unused), from the transitions of the GRAPH source"""
    _, steps, trans = graph(fn)
    out = ['']
    for s in steps:
        if means is not None:
            out.append('means: ' + means[s])
            continue
        ph = []
        for a, b, c in trans:
            if a == s:
                if c not in phrases:
                    raise SystemExit('%s: no phrase for the condition %s' % (fn, c))
                if phrases[c] not in ph:
                    ph.append(phrases[c])
        out.append('waits for: ' + join_or(ph) if ph else '')
    return steps, out


def g(v):
    return ('%g' % v)


# the four station sequences (key, GRAPH file, DB suffix, title, chip labels, step-time tag after 'S<k>_', waits)
SEQS = []
for key, fn, suf, title, chips, sec, phr, means in [
    ('sup', '42_Seq_Supply.graph', 'Sup', 'SUPPLY', ['Normal', 'No supply', 'Stabilise', 'Release', 'Generator', 'Transfer'],
     'SupSec', {'#Lost': 'mains lost', '#SupplyOn': 'mains or generator ready', '#NoPower': 'no supply',
                '#Stable': 'supply stable %s s' % g(TY['PwrStable']), '#AllOnMains': 'all pumps released (mains)',
                '#AllOnGen': 'generator pumps released', '#RelLost': 'source lost', '#MainsBack': 'mains back',
                '#Moved': 'pumps stopped, switch moved (%s s)' % g(TY['TransferGap'])}, None),
    ('pd', '44_Seq_PDown.graph', 'Pd', 'PUMP-DOWN', ['Idle', 'Start', 'Pumping down', 'Stop'], 'PdSec',
     {'#Go': '%02d:00 or operator, station free, a pump ready' % int(TY['PdHour']), '#AtSpeed': 'the pump at 100 %',
      '#StartFail': 'no full speed in 30 s', '#Ended': 'snore level, low current, %s s or abort' % g(TY['PdMax']),
      '#Stopped': 'pump stopped (or 10 s)'}, None),
    ('spd', '46_Seq_Speed.graph', 'Spd', 'VSD SPEED PHASE',
     ['None', 'Full %s s' % g(TY['FullT']), 'Level ctrl', 'Flush', 'Forced 100 %', 'Held n_min'], 'SpdSec', None,
     {'None': 'no VSD pump running', 'Full': '100 %% for %s s after a start' % g(TY['FullT']),
      'Ctrl': 'speed from the level controller (PI on the level)',
      'Flush': '100 %% for %s s: flushing the rising main' % g(TY['FlushT']),
      'Forced': '100 %: storm, float backup or pump-down', 'HeldMin': 'n_min: the downstream station is full'}),
    ('flt', '48_Seq_Float.graph', 'Flt', 'FLOAT BACKUP', ['Off', 'One pump', 'Two pumps'], 'FltT_StepSec',
     {'#HF AND NOT #LF': 'high float made', '#HF AND #Wait2': 'high float still made after 120 s',
      '#LF': 'low float (water below %s m)' % g(MO['LowFloatAt'])}, None)]:
    steps, wt = waits(fn, phr, means)
    if len(steps) != len(chips):
        raise SystemExit('%s: %d steps, %d chip labels' % (fn, len(steps), len(chips)))
    SEQS.append(dict(key=key, fn=fn, suf=suf, title=title, chips=chips, sec=sec, waits=wt))

RAG_CHIPS = ['Normal', 'Stopping', 'Rest', 'Reverse', 'Rev. stop', 'Flush', 'Blocked']
_rs, RAG_WAITS = waits('40_Seq_Rag.graph', {
    '#Detect': 'blockage: flow < %s %% of baseline %s s at >= %s %% speed' % (g(PU['RagFlowRel']), g(PU['RagTime']), g(PU['RagSpd'])),
    '#GiveUp': '%d cycles in %s min (blocked)' % (PU['RagMax'], g(PU['RagWin'] / 60)),
    '#Stopped': 'drive stopped', '#Abort': 'abort', '#RestDone': 'rest %s s' % g(PU['RagRest']),
    '#RestFixed': 'rest %s s (fixed pump: flush next)' % g(PU['RagRest']),
    '#RevDone': 'reverse %s s at %s %%' % (g(PU['RagRevT']), g(PU['RagRevSpd'])),
    '#FlushDone OR #Abort': 'flush %s s at 100 %% (or abort)' % g(PU['RagFlushT']), '#Reset': 'operator reset'})
if len(_rs) != len(RAG_CHIPS):
    raise SystemExit('Seq_Rag: step count')
GRAPH_FBS = [graph(f)[0] for f in sorted(os.listdir(SRC)) if f.endswith('.graph')]

# =====================================================================================================================
# tags
NET_RX = ['Level', 'State', 'Pumps', 'RunMask', 'Flow', 'Press', 'Hold', 'AlmCnt', 'MaxPrio', 'VolToday', 'KwhToday']
ST_M = ['Level', 'LevelOk', 'NMin', 'Speed', 'NWant', 'NAllowed', 'NRun', 'Lead', 'State', 'Inflow', 'InflowOk',
        'Storm', 'Hold', 'Backup', 'LtFault', 'LtCode', 'FlushAccH', 'Flushes', 'PdCount', 'PdEnd', 'SupSec', 'PdSec',
        'SpdSec', 'OvfActive', 'OvfVolNow', 'OvfStart', 'OvfCount', 'OvfToday', 'VolToday', 'VolYday', 'KwhToday',
        'KwhYday', 'KwhM3Today', 'KwhM3Yday', 'InToday', 'InYday', 'RunHToday', 'StartsToday', 'StartsYday', 'AlmCnt',
        'MaxPrio',
        # inputs: set values the page shows, operator commands, field signals
        'LvlStop', 'LvlVsd', 'LvlDuty', 'LvlAssist', 'LvlAssist2', 'LvlHigh', 'AltHours', 'OpPdNow', 'OpReset', 'Mains',
        'GenReady', 'Powered', 'Meter', 'Press', 'HighFloat', 'LowFloat', 'LIC.Sp', 'LIC.Out']
OVF_M = ['StartS', 'EndS', 'DurS', 'Vol', 'NoLevel']
PU_M = ['PState', 'SeqSec', 'SeqStep', 'RunHrs', 'Starts', 'StartsHour', 'StartsToday', 'VolToday', 'RagCycles',
        'RagTotal', 'ThTripsWin', 'DryCnt', 'DryWaitS', 'ThWaitS', 'CapLast', 'CapMean', 'CapBase', 'CapPct', 'CapN',
        'RestS', 'Resting', 'AlmCnt', 'MaxStarts', 'OpReset', 'St.Spd', 'St.Cur', 'St.Kw', 'St.CurRel', 'St.IsVsd',
        'St.MaxPrio', 'St.Running', 'St.RunSec', 'Drv.OpMode', 'Drv.Mode', 'Drv.OpStart', 'Drv.OpStop', 'Drv.OpSpd']
SEL_TAG = 'HmiSt'                 # HMI internal tag: the station the Station page shows (written by the network tiles)


def own_tags():
    P = ['"G".%s' % m for m in ('Hour', 'Minute', 'Day', 'Warp')]
    for n in IDS:
        P += ['"Net".Rx[%d].%s' % (n, m) for m in NET_RX] + ['"Net".Age[%d]' % n, '"Net".Stale[%d]' % n]
        P += ['"S%d".%s' % (n, m) for m in ST_M]
        P += ['"S%d_%s".S_NO' % (n, q['suf']) for q in SEQS] + ['"S%d_FltT".StepSec' % n]
        P += ['"S%d".Ovf[%d].%s' % (n, k, m) for k in range(1, 9) for m in OVF_M]
        for p in (1, 2, 3):
            P += ['"S%dP%d".%s' % (n, p, m) for m in PU_M]
    return [(tagname(p), p) for p in P]


def alarm_rows():
    """(hmi tag, plc tag, event text, info text (action), Unified priority, origin) per discrete alarm"""
    st, pu = [], []
    for n in IDS:
        for b, pr, _dly, txt, act in ALM_S:
            st.append(('S%d_Alm%d' % (n, b), '"S%d".Alm[%d]' % (n, b), '[%d] %s: %s' % (pr, SNAME[n], txt), act,
                       UPRIO[pr], SNAME[n]))
        for p in (1, 2, 3):
            for b, pr, _dly, txt, act in ALM_P:
                pu.append(('S%dP%d_Alm%d' % (n, p, b), '"S%dP%d".Alm[%d]' % (n, p, b),
                           '[%d] %s %s: %s' % (pr, SNAME[n], PNAME[(n, p)], txt), act, UPRIO[pr], SNAME[n]))
    return st, pu


TAGSET = set()


# =====================================================================================================================
# PowerShell
EXTRA_PS = r"""function Fr($n, $x, $y, $w, $h, [string]$f, [string]$e){
  HmiItem $scr HmiRectangle $n @{ Left=$x; Top=$y; Width=$w; Height=$h; BackColor=$f; BorderColor=$e; BorderWidth=1; ShowFillLevel=$true } }
# a chip: a button without an event (coloured by the screen timer)
function Ch($n, $x, $y, $w, $h, [string]$t, [double]$s, [string]$bg, [string]$fg){
  $b = HmiItem $scr HmiButton $n @{ Left=$x; Top=$y; Width=$w; Height=$h; Text=$t }; Fnt $b $s; Opt $b @{ BackColor=$bg; ForeColor=$fg }; $b }
function Tap($i, [string]$js){ HmiEvent $i Tapped $js }
# a tap on an item kind not proven for Tapped yet (circle): listed instead of stopping the file
function TapOpt($i, [string]$js){ try { HmiEvent $i Tapped $js } catch { $global:HmiMiss += ($i.Name + ' Tapped') } }
function TrendR($n, $x, $y, $w, $h, [string[]]$src, [string[]]$col, [double]$lo, [double]$hi, [int]$div, [int]$range){
  $tc = HmiItem $scr HmiTrendControl $n @{ Left=$x; Top=$y; Width=$w; Height=$h }
  $a = $tc.TrendAreas[0]; for($k = 0; $k -lt $src.Count; $k++){ $t = if($k -eq 0){ $a.Trends[0] } else { $a.Trends.Create() }
    $t.DataSourceY.Source = $src[$k]; $t.LineColor = [Drawing.ColorTranslator]::FromHtml($col[$k]); try { $t.LineWidth = 2 } catch { } }
  $tc.ToolBar.Visible = $false; $tc.Legend.Visible = $false; $tc.StatusBar.Visible = $false; $tc.ShowRuler = $false
  $tc.WindowFlags = [Enum]::Parse($tc.WindowFlags.GetType(), 'None')
  $a.BottomTimeAxes[0].TimeRangeFactor = $range; $yx = $a.LeftValueAxes[0]; $yx.AutoRange = $false; $yx.AutoScaling = $false
  $yx.BeginValue = $lo; $yx.EndValue = $hi; $yx.OutputFormat = '{F1}'; $yx.DivisionCount = $div
  $a.BottomTimeAxes[0].OutputFormat = '{T}'; $tc }
# alarm list: raise time, text (carries [priority] and station / pump), state, info text (operator action)
function AlarmColsP($a){ $seen = @(); try { foreach($c in $a.AlarmView.Columns){ $b = $c.AlarmBlock.ToString()
    $w = @{ RaiseTime = 160; EventText = 560; StateText = 180; InfoText = 340 }[$b]
    if($w){ $c.Visible = $true; $c.Width = $w; $seen += $b } else { $c.Visible = $false } } } catch { $global:HmiMiss += ('alarm columns: ' + $_.Exception.Message) }
  foreach($b in @('RaiseTime', 'EventText', 'StateText', 'InfoText')){ if(-not ($seen -contains $b)){ $global:HmiMiss += ('alarm column ' + $b) } } }
"""


def prelude():
    p = dm.PRELUDE.replace('# GENERATED by make_hmi.py from devices.json - do not edit, change make_hmi.py and run it again.',
                           '# GENERATED by pumpstn/make_hmi.py from stations.json - do not edit, change make_hmi.py and run it again.')
    return p + EXTRA_PS


# =====================================================================================================================
# the item model of one command file
SOLID_KINDS = ('text', 'button', 'chip', 'alarmctl', 'trend')


class Pg:
    def __init__(self, name, names=None):
        self.name = name
        self.lines, self.items, self.taps = [], [], []
        self.names = names if names is not None else set()
        self.group, self.cardn = 'base', None

    def _add(self, kind, n, geo, role, stack=None, card=True, **k):
        if n in self.names:
            raise SystemExit('item name twice on %s: %s' % (self.name, n))
        if not re.match(r'^\w+$', n):
            raise SystemExit('bad item name %s' % n)
        self.names.add(n)
        x, y, w, h = geo
        if kind != 'hidden' and (x < 0 or y < 0 or x + w > SW or y + h > SH):
            raise SystemExit('%s: item %s %s outside the screen' % (self.name, n, geo))
        it = dict(kind=kind, name=n, geo=geo, role=role, group=self.group, card=self.cardn if card else None,
                  stack=stack, **k)
        self.items.append(it)
        return it

    def _post(self, n, hide, tap, opt_tap=False):
        if hide:
            self.lines.append('$i.Visible = $false')
        if tap:
            self.taps.append((n, tap))
            self.lines.append('%s $i %s' % ('TapOpt' if opt_tap else 'Tap', ps(tap)))

    def rect(self, n, x, y, w, h, fill, edge='', bw=1, role='bg', hide=False, tap=None, card=True):
        self._add('rect', n, (x, y, w, h), role, card=card, fill=fill)
        self.lines.append('$i = Rc %s %d %d %d %d %s %s %d' % (ps(n), x, y, w, h, ps(fill), ps(edge or fill), bw))
        self._post(n, hide, tap)

    def fill(self, n, x, y, w, h, fill, edge=EDGE, hide=False):
        """a rectangle with ShowFillLevel: the filled part in its BackColor, from the bottom (FillLevel by timer)"""
        self._add('rect', n, (x, y, w, h), 'bg', fill=fill)
        self.lines.append('$i = Fr %s %d %d %d %d %s %s' % (ps(n), x, y, w, h, ps(fill), ps(edge)))
        self._post(n, hide, None)

    def card(self, n, x, y, w, h, title=None, fill=CARD, edge=EDGE, tcol=MUTED):
        self.cardn = None
        self.rect(n, x, y, w, h, fill, edge, 1, role='card')
        self.cardn = n
        if title:
            self.text(n + '_t', x + 12, y + 6, int(text_w(title, 12, True) * 1.06) + 6, 18, title, tcol, 12, True)

    def text(self, n, x, y, w, h, t, col=INK, size=12, bold=False, al='Left', sample=None, hide=False, tap=None,
             stack=None):
        self._add('text', n, (x, y, w, h), 'text', stack=stack, text=sample if sample is not None else t, size=size,
                  bold=bold)
        self.lines.append('$i = Tx %s %d %d %d %d %s %s %s %s %s' % (ps(n), x, y, w, h, ps(t), ps(col), size,
                                                                   '$true' if bold else '$false', ps(al)))
        self._post(n, hide, tap)

    def button(self, n, x, y, w, h, label, js, size=12, static=None, hide=False, stack=None, sample=None):
        self._add('button', n, (x, y, w, h), 'text', stack=stack, text=sample or label, size=size, bold=False)
        self.taps.append((n, js))
        self.lines.append('$i = Bt %s %d %d %d %d %s %s %s' % (ps(n), x, y, w, h, ps(label), ps(js), size))
        if static:
            self.lines.append('Opt $i @{ BackColor=%s; ForeColor=%s }' % (ps(static[0]), ps(static[1])))
        self._post(n, hide, None)

    def chip(self, n, x, y, w, h, label, size=12, hide=False):
        self._add('chip', n, (x, y, w, h), 'text', text=label, size=size, bold=False)
        self.lines.append('$i = Ch %s %d %d %d %d %s %s %s %s' % (ps(n), x, y, w, h, ps(label), size, ps(CHIP),
                                                                ps(CHIP_INK)))
        self._post(n, hide, None)

    def circle(self, n, cx, cy, r, fill, edge='', hide=False, tap=None, stack=None, flash=None):
        self._add('circle', n, (cx - r, cy - r, 2 * r, 2 * r), 'lamp', stack=stack, fill=fill)
        self.lines.append('$i = Ci %s %d %d %d %s %s' % (ps(n), cx, cy, r, ps(fill), ps(edge)))
        if flash:
            self.lines.append('FlashBack $i %s %s' % (ps(flash[0]), ps(flash[1])))
        self._post(n, hide, tap, opt_tap=True)

    def line(self, n, x1, y1, x2, y2, col, w=2, hide=False):
        self._add('line', n, (min(x1, x2), min(y1, y2), abs(x2 - x1), abs(y2 - y1)), 'line', p=(x1, y1, x2, y2))
        self.lines.append('$i = Ln %s %d %d %d %d %s %d' % (ps(n), x1, y1, x2, y2, ps(col), w))
        self._post(n, hide, None)

    def hidden(self, n, left):
        """the selection item: a hidden 1 x 1 rectangle whose Left holds the selection (devlib's dv_sel)"""
        self._add('hidden', n, (left, 0, 1, 1), 'hidden', card=False)
        self.lines.append('$i = Rc %s %d 0 1 1 %s %s 0; $i.Visible = $false' % (ps(n), left, ps(HDR), ps(HDR)))

    def trend(self, n, x, y, w, h, src, cols, lo, hi, div, rng):
        for s in src:
            if s not in TAGSET:
                raise SystemExit('trend %s: no HMI tag %s' % (n, s))
        self._add('trend', n, (x, y, w, h), 'sym')
        self.lines.append('$i = TrendR %s %d %d %d %d @(%s) @(%s) %g %g %d %d' % (
            ps(n), x, y, w, h, ', '.join(ps(s) for s in src), ', '.join(ps(c) for c in cols), lo, hi, div, rng))

    def alarmctl(self, n, x, y, w, h):
        self._add('alarmctl', n, (x, y, w, h), 'sym')
        self.lines.append("$a = HmiItem $scr HmiAlarmControl %s @{ Left=%d; Top=%d; Width=%d; Height=%d }; AlarmColsP $a"
                          % (ps(n), x, y, w, h))

    def tri(self, base, cx, cy, r, col='#FFFFFF', w=2, hide=False):
        """the triangle of a pump symbol (three lines, pointing up) inside a circle of radius r"""
        a = (cx, cy - int(round(0.62 * r)))
        b = (cx - int(round(0.55 * r)), cy + int(round(0.36 * r)))
        c = (cx + int(round(0.55 * r)), cy + int(round(0.36 * r)))
        self.line(base + '_a', a[0], a[1], b[0], b[1], col, w, hide)
        self.line(base + '_b', b[0], b[1], c[0], c[1], col, w, hide)
        self.line(base + '_c', c[0], c[1], a[0], a[1], col, w, hide)

    def count(self):
        return len(self.items)


def names_of(pg, group):
    return [i['name'] for i in pg.items if i['group'] == group and i['kind'] != 'hidden']


# =====================================================================================================================
# JavaScript shared by every Loaded timer
def js_lib():
    snames = [''] + [SNAME[n] for n in IDS]
    pnames = [[]] + [[''] + [PNAME[(n, p)] for p in (1, 2, 3)] for n in IDS]
    return '\n'.join([
        "function ERR(e){ if(typeof __mockErr === 'function'){ __mockErr(e); } }",
        'function R(n){ return Tags(n).Read(); }',
        'function fx(v, d){ return Number(v).toFixed(d); }',
        "function two(v){ v = Math.floor(Number(v)); return (v < 10 ? '0' : '') + v; }",
        "function clk(s){ s = Number(s); var d = Math.floor(s / 86400), r = s - d * 86400; return 'd' + d + ' ' + two(r / 3600) + ':' + two((r % 3600) / 60); }",
        "function dur(s){ s = Math.max(0, Number(s)); return s < 120 ? fx(s, 0) + ' s' : (s < 7200 ? fx(s / 60, 0) + ' min' : fx(s / 3600, 1) + ' h'); }",
        'function clamp(v, lo, hi){ v = Number(v); return v < lo ? lo : (v > hi ? hi : v); }',
        'var Q = {};',
        "function qv(n, pr, v){ var x = n + '.' + pr; if(Q[x] !== v){ Q[x] = v; try { Screen.Items(n)[pr] = v; } catch(e){ ERR(e); } } }",
        'var NS = %d;' % NS,
        'var SNAME = %s, PNAME = %s;' % (js_val(snames), js_val(pnames)),
        'var STN = %s, STC = %s;' % (js_val(STN), '[' + ', '.join(js_col(c) for c in STC) + ']'),
        'var PSN = %s, PSW = %s, PSC = %s;' % (js_val(PSN), js_val(PSW), '[' + ', '.join(js_col(c) for c in PSC) + ']'),
        'var PRN = %s, PRC = %s;' % (js_val(PRN), '[' + ', '.join(js_col(c) for c in PRC) + ']'),
        'var ON = %s, ON_INK = %s, BTN = %s, BTN_INK = %s, OFF = %s, OFF_INK = %s;' % tuple(
            js_col(c) for c in (ON, ON_INK, BTN, BTN_INK, OFF, OFF_INK)),
        'var INK = %s, INK2 = %s, MUTED = %s, BLUE_T = %s, RED_T = %s, AMBER_T = %s, GREEN_T = %s;' % tuple(
            js_col(c) for c in (INK, INK2, MUTED, BLUE_T, RED_T, AMBER_T, GREEN_T)),
        'var GREEN = %s, RED = %s, AMBER = %s, GREYC = %s, PALE = %s, CARDC = %s, STALEC = %s, WATER = %s;' % tuple(
            js_col(c) for c in (GREEN, RED, AMBER, STOPC, PALE, CARD, STALE, WATER)),
        'function TOP(){',
        '  var n = 0, mp = 0;',
        '  for(var s = 1; s <= NS; s++){',
        "    n += Number(R('S' + s + '_AlmCnt'));",
        "    for(var p = 1; p <= 3; p++){ n += Number(R('S' + s + 'P' + p + '_AlmCnt')); }",
        "    var m = Number(R('S' + s + '_MaxPrio')); if(m > 0 && (mp == 0 || m < mp)){ mp = m; }",
        '  }',
        "  qv('h_ac', 'Text', '' + n);",
        "  qv('h_lamp', 'BackColor', PRC[mp] || PRC[0]);",
        "  qv('h_flash', 'Visible', mp == 1);",
        "  qv('h_al2', 'Text', mp ? PRN[mp] : 'no alarm');",
        "  qv('h_clk', 'Text', two(R('G_Hour')) + ':' + two(R('G_Minute')));",
        "  qv('h_clk_l', 'Text', 'MODEL TIME, DAY ' + R('G_Day'));",
        "  var w = Number(R('G_Warp'));",
        "  qv('h_wv', 'Text', 'x ' + fx(w, 0));",
    ] + ["  qv('h_w%d', 'BackColor', Math.abs(w - %d) < 0.5 ? ON : BTN); qv('h_w%d', 'ForeColor', Math.abs(w - %d) < 0.5 ? ON_INK : BTN_INK);"
         % (v, v, v, v) for v in WARPS] + ['}'])


def loaded(page_js, timers):
    return '\n'.join([js_lib(), page_js] + ['HMIRuntime.Timers.SetInterval(%s, %d);' % (f, ms) for f, ms in timers] +
                     ['%s();' % timers[0][0]])


# =====================================================================================================================
# the top bar of every page
def topbar(pg, cur):
    pg.group, pg.cardn = 'top', None
    pg.rect('h_band', 0, 0, SW, 56, HDR)
    pg.text('h_title', 12, 14, 152, 28, 'Pumping stations', '#FFFFFF', 15, True)
    for j, (scr, lab) in enumerate(NAV):
        pg.button('h_nav_%s' % scr, 170 + 88 * j, 10, 84, 36, lab, "HMIRuntime.UI.SysFct.ChangeScreen('%s', '~');" % scr,
                  13, static=(ON, ON_INK) if scr == cur else None)
    pg.text('h_clk_l', 704, 4, 150, 16, 'MODEL TIME, DAY 0', HINK, 11, True, sample='MODEL TIME, DAY 888')
    pg.text('h_clk', 704, 20, 150, 32, '00:00', '#FFFFFF', 22, True, sample='88:88')
    pg.text('h_wl', 858, 4, 68, 16, 'TIME-WARP', HINK, 11, True)
    pg.text('h_wv', 858, 20, 68, 32, 'x 1', '#FFFFFF', 18, True, sample='x 120')
    for j, w in enumerate(WARPS):
        pg.button('h_w%d' % w, 930 + 56 * j, 10, 52, 36, 'x%d' % w, "Tags('G_Warp').Write(%d);" % w, 13)
    pg.circle('h_lamp', 1114, 28, 13, PALE, stack='alamp')
    pg.circle('h_flash', 1114, 28, 13, RED, hide=True, stack='alamp', flash=(RED, '#6A0E0E'))
    pg.text('h_ac', 1130, 12, 44, 32, '0', '#FFFFFF', 22, True, sample='888')
    pg.text('h_al1', 1176, 8, 96, 18, 'active alarms', HINK, 11)
    pg.text('h_al2', 1176, 28, 96, 18, 'no alarm', '#FFFFFF', 11, True, sample='call-out (1)')
    pg.group = 'base'


# =====================================================================================================================
# screen 'Network'
TILE_W, TILE_Y, TILE_H = 304, 64, 576
NB_TOP, NB_H, NB_M = 112, 360, 3.5          # tile level bar: top, height, metres at the top


def tile_x(j):
    return 8 + 316 * j


def page_network():
    pg1 = Pg('Network')
    topbar(pg1, 'Network')
    for j, n in enumerate(IDS):
        x0 = tile_x(j)
        b = 'n%d' % n
        tap = "try { Tags('%s').Write(%d); } catch(e){ } HMIRuntime.UI.SysFct.ChangeScreen('Station', '~');" % (SEL_TAG, n)
        pg1.card(b, x0, TILE_Y, TILE_W, TILE_H)
        pg1.taps.append((b, tap))
        pg1.lines.append('Tap $i %s' % ps(tap))
        pg1.text(b + '_name', x0 + 12, 74, 186, 26, SNAME[n], INK, 17, True, tap=tap)
        pg1.rect(b + '_hold', x0 + 204, 76, 60, 22, AMBER, hide=True)
        pg1.text(b + '_holdt', x0 + 204, 76, 60, 22, 'HOLD', '#FFFFFF', 12, True, 'Center', hide=True)
        pg1.circle(b + '_lamp', x0 + 280, 87, 11, PALE)
        pg1.fill(b + '_bar', x0 + 16, NB_TOP, 44, NB_H, WATER)
        for m in (0, 1, 2, 3):
            y = int(round(NB_TOP + NB_H - m * NB_H / NB_M))
            pg1.text('%s_sc%d' % (b, m), x0 + 64, y - 8, 30, 16, '%d m' % m, MUTED, 11)
        yh = int(round(NB_TOP + NB_H - TY['LvlHigh'] * NB_H / NB_M))
        pg1.rect(b + '_hi', x0 + 16, yh - 1, 44, 2, RED)
        X, W = x0 + 104, 188
        pg1.text(b + '_lvl_l', X, 112, W, 16, 'LEVEL', MUTED, 11, True)
        pg1.text(b + '_lvl', X, 128, W, 34, '', BLUE_T, 24, True, 'Right', sample='-0.05 m')
        pg1.rect(b + '_pill', X, 170, W, 34, STOPC)
        pg1.text(b + '_pillt', X, 170, W, 34, '', '#FFFFFF', 15, True, 'Center', sample='No pump available')
        pg1.text(b + '_pu_l', X, 212, W, 16, 'PUMPS', MUTED, 11, True)
        for p in (1, 2, 3):
            cx = X + 14 + 34 * (p - 1)
            pg1.circle('%s_p%d' % (b, p), cx, 246, 13, STOPC)
            pg1.tri('%s_p%d' % (b, p), cx, 246, 13)
        pg1.text(b + '_run', X + 102, 236, 86, 20, '', INK, 12, False, 'Right', sample='3 running')
        rows = [('flow', 'FLOW', 272, 30, 20, '123.4 l/s'), ('press', 'PRESSURE', 326, 26, 16, '888 kPa'),
                ('vol', 'PUMPED TODAY', 380, 26, 16, '12345 m3'), ('kwh', 'ENERGY TODAY', 434, 26, 16, '12345 kWh')]
        for key, lab, y, h, size, smp in rows:
            pg1.text('%s_%s_l' % (b, key), X, y, W, 16, lab, MUTED, 11, True)
            pg1.text('%s_%s' % (b, key), X, y + 16, W, h, '', INK, size, True, 'Right', sample=smp)
        pg1.text(b + '_alm', x0 + 16, 496, 276, 20, '', INK2, 12, False, 'Center', sample='12 alarms, highest call-out (1)')
        pg1.text(b + '_stale', x0 + 16, 520, 276, 20, '', RED_T, 13, True, 'Center', hide=True,
                 sample='STALE: no data for 23.5 h')
        pg1.text(b + '_age', x0 + 16, 544, 276, 18, '', MUTED, 11, False, 'Center', sample='data age 88888 s')
        pg1.button(b + '_open', x0 + 16, 580, 272, 44, 'Open ' + SNAME[n], tap, 14)
        pg1.cardn = None
    # part 2: treatment plant tile, mains, timer
    pg2 = Pg('Network', pg1.names)
    x0 = tile_x(NS)
    last = [n for n in IDS if DOWN[n] == 0]
    pg2.card('np', x0, TILE_Y, TILE_W, TILE_H)
    pg2.text('np_name', x0 + 12, 74, 280, 26, 'Treatment plant', INK, 17, True)
    pg2.text('np_in_l', x0 + 12, 112, 280, 16, 'INFLOW FROM ' + ' + '.join(SNAME[n] for n in last).upper(), MUTED, 11, True)
    pg2.text('np_in', x0 + 12, 128, 280, 34, '', BLUE_T, 24, True, 'Right', sample='123.4 l/s')
    pg2.rect('np_sep', x0 + 12, 172, 280, 1, EDGE)
    pg2.text('np_al_l', x0 + 12, 184, 280, 16, 'NETWORK ALARMS', MUTED, 11, True)
    pg2.text('np_act', x0 + 12, 204, 280, 22, '', INK, 14, False, sample='888 active (stations and pumps)')
    pg2.text('np_co', x0 + 12, 230, 280, 22, '', INK, 14, False, sample='3 stations with a call-out')
    pg2.text('np_st', x0 + 12, 256, 280, 22, '', INK, 14, False, sample='3 stale telemetry links')
    pg2.button('np_list', x0 + 12, 292, 280, 40, 'Alarm list', "HMIRuntime.UI.SysFct.ChangeScreen('Alarms', '~');", 14)
    for k, t in enumerate(['Tiles show what the overview receives', 'over telemetry; a grey tile has had no',
                           'message for %s s (stale). Tap a tile' % g(J['telemetry']['StaleT']),
                           'for its station page.']):
        pg2.text('np_note%d' % k, x0 + 12, 348 + 20 * k, 280, 18, t, INK2, 11)
    pg2.cardn = None
    mains = []
    for j, n in enumerate(IDS):
        d = DOWN[n]
        dj = IDS.index(d) if d else NS
        xa = tile_x(j) + 232
        xb = tile_x(dj) + 68
        if xb <= xa + 60:
            raise SystemExit('main of %s: the downstream tile must lie to the right' % SNAME[n])
        b = 'nm%d' % n
        pg2.rect(b + '_a', xa, 640, 8, 84, PIPE)
        pg2.rect(b + '_h', xa, 716, xb + 8 - xa, 8, PIPE)
        pg2.rect(b + '_b', xb, 640, 8, 84, PIPE)
        L = xb - xa - 14
        for q in range(4):
            pg2.rect('%s_f%d' % (b, q), xa + 6 + q * (L // 4), 718, 10, 4, MARK, hide=True)
        pg2.text(b + '_t', xa, 732, xb + 8 - xa, 16, 'Main to ' + (SNAME[d] if d else 'treatment plant'), INK2, 11,
                 False, 'Center')
        mains.append((n, xa + 6, L))
    # timer
    L = []
    L.append('var MAINS = %s;' % js_val([[n, x, l] for n, x, l in mains]))
    L.append('var LAST = %s;' % js_val(last))
    L.append('var FL = {}, PH = 0;')
    L.append('function UPD(){')
    L.append('  TOP();')
    L.append('  var act = 0, co = 0, stc = 0, inq = 0;')
    L.append('  for(var n = 1; n <= NS; n++){')
    L.append("    var b = 'n' + n, x = 'Net_Rx' + n + '_';")
    L.append("    var stale = !!R('Net_Stale' + n), age = Number(R('Net_Age' + n));")
    L.append("    var lv = Number(R(x + 'Level')), st = Number(R(x + 'State')), mp = Number(R(x + 'MaxPrio')), ac = Number(R(x + 'AlmCnt'));")
    L.append("    var flow = Number(R(x + 'Flow')), mask = Number(R(x + 'RunMask'));")
    L.append('    act += ac; if(mp == 1){ co++; } if(stale){ stc++; }')
    L.append('    if(LAST.indexOf(n) >= 0){ inq += stale ? 0 : flow; }')
    L.append('    FL[n] = !stale && flow > 0.5;')
    L.append("    qv(b, 'BackColor', stale ? STALEC : CARDC);")
    L.append("    qv(b + '_bar', 'FillLevel', clamp(lv / %s * 100, 0, 100));" % g(NB_M))
    L.append("    qv(b + '_bar', 'BackColor', stale ? GREYC : WATER);")
    L.append("    qv(b + '_lvl', 'Text', fx(lv, 2) + ' m'); qv(b + '_lvl', 'ForeColor', stale ? MUTED : BLUE_T);")
    L.append("    qv(b + '_pill', 'BackColor', stale ? GREYC : (STC[st] || GREYC)); qv(b + '_pillt', 'Text', STN[st] || ('state ' + st));")
    L.append("    var nr = 0; for(var p = 1; p <= 3; p++){ var on = (Math.floor(mask / Math.pow(2, p - 1)) % 2) == 1; if(on){ nr++; } qv(b + '_p' + p, 'BackColor', on && !stale ? GREEN : GREYC); }")
    L.append("    qv(b + '_run', 'Text', R(x + 'Pumps') + ' running');")
    L.append("    qv(b + '_flow', 'Text', fx(flow, 1) + ' l/s'); qv(b + '_press', 'Text', fx(R(x + 'Press'), 0) + ' kPa');")
    L.append("    qv(b + '_vol', 'Text', fx(R(x + 'VolToday'), 0) + ' m3'); qv(b + '_kwh', 'Text', fx(R(x + 'KwhToday'), 0) + ' kWh');")
    L.append("    var vals = ['_flow', '_press', '_vol', '_kwh', '_run']; for(var i = 0; i < vals.length; i++){ qv(b + vals[i], 'ForeColor', stale ? MUTED : INK); }")
    L.append("    qv(b + '_lamp', 'BackColor', PRC[mp] || PRC[0]);")
    L.append("    qv(b + '_alm', 'Text', ac > 0 ? ac + ' alarms, highest ' + PRN[mp] : (mp > 0 ? 'pump alarm, ' + PRN[mp] : 'No alarm'));")
    L.append("    var hold = !!R(x + 'Hold'); qv(b + '_hold', 'Visible', hold); qv(b + '_holdt', 'Visible', hold);")
    L.append("    qv(b + '_stale', 'Visible', stale); qv(b + '_stale', 'Text', 'STALE: no data for ' + dur(age));")
    L.append("    qv(b + '_age', 'Text', 'data age ' + fx(age, 0) + ' s');")
    L.append('  }')
    L.append("  qv('np_in', 'Text', fx(inq, 1) + ' l/s');")
    L.append("  qv('np_act', 'Text', act + ' active (stations)');")
    L.append("  qv('np_co', 'Text', co + (co == 1 ? ' station' : ' stations') + ' with a call-out');")
    L.append("  qv('np_co', 'ForeColor', co > 0 ? RED_T : INK);")
    L.append("  qv('np_st', 'Text', stc + ' stale telemetry ' + (stc == 1 ? 'link' : 'links'));")
    L.append("  qv('np_st', 'ForeColor', stc > 0 ? AMBER_T : INK);")
    L.append('}')
    L.append('function ANI(){')
    L.append('  PH = (PH + 1) % 100000;')
    L.append('  for(var i = 0; i < MAINS.length; i++){')
    L.append('    var n = MAINS[i][0], x = MAINS[i][1], l = MAINS[i][2];')
    L.append("    for(var q = 0; q < 4; q++){ var f = 'nm' + n + '_f' + q; qv(f, 'Visible', !!FL[n]); if(FL[n]){ qv(f, 'Left', x + Math.round((PH * 6 + q * l / 4) % l)); } }")
    L.append('  }')
    L.append('}')
    return pg1, pg2, loaded('\n'.join(L), [('UPD', 500), ('ANI', 250)])


# =====================================================================================================================
# screen 'Station'
WK, WY0, WHM = 150, 740, 3.2               # px per m, y of the well floor (0 m), interior height in m
IX0, IX1 = 170, 470                         # interior x
PX = [230, 320, 410]                        # pump centres
PCY, PR = 712, 22
HDR_Y = 140                                 # rising main header (top), 10 px
INLET_M = 2.0
RB, RL = 670, 450                           # riser flow marks: lowest Top, travel
HX0, HL = 236, 390                          # header flow marks
INX0, INL = 22, 120                         # inlet flow marks
OVX0, OVL = 490, 136                        # overflow flow marks
RIGHT = (656, 64, 616, 728)                 # right column = the pump view panel
MARKS = [('stop', 'LvlStop', 'Stop', PIPE), ('vsd', 'LvlVsd', 'Set (VSD)', ON), ('duty', 'LvlDuty', 'Start 1', PIPE),
         ('as1', 'LvlAssist', 'Start 2', PIPE), ('as2', 'LvlAssist2', 'Start 3', PIPE),
         ('high', 'LvlHigh', 'High alarm', RED)]
FIXED_MARKS = [('hf', MO['HighFloatAt'], 'High float', '#9AA4AE'), ('lf', MO['LowFloatAt'], 'Low float', '#9AA4AE')]


def wy(m):
    return int(round(WY0 - WK * m))


def station_part1():
    pg = Pg('Station')
    topbar(pg, 'Station')
    pg.hidden('ssel', 1)
    pg.hidden('psel', 0)
    pg.group = 'well'
    pg.card('w_card', 8, 64, 640, 728)
    pg.text('w_title', 20, 72, 230, 24, SNAME[1] + ' - wet well', INK, 15, True, sample='Station 8 - wet well')
    for j, n in enumerate(IDS):
        pg.button('w_s%d' % n, 258 + 44 * j, 70, 40, 30, 'S%d' % n,
                  "Screen.Items('ssel').Left = %d; Screen.Items('psel').Left = 0; try { Tags('%s').Write(%d); } catch(e){ }"
                  % (n, SEL_TAG, n), 13)
    for key, cx, lab, w in (('mains', 424, 'Mains', 44), ('gen', 494, 'Generator', 64), ('pwr', 584, 'Power', 46)):
        pg.circle('w_l_' + key, cx, 85, 7, PALE)
        pg.text('w_l_%s_t' % key, cx + 12, 76, w, 18, lab, INK2, 12)
    # banners (left top)
    for j, (key, txt) in enumerate((('storm', 'STORM: all pumps 100 %'), ('flt', 'FLOAT BACKUP RUNNING'),
                                    ('hold', 'HOLD: downstream full'), ('lt', 'TRANSMITTER: contradiction'))):
        y = 104 + 30 * j
        pg.rect('w_b_' + key, 16, y, 204, 26, {'storm': BLUEC, 'flt': AMBER, 'hold': AMBER, 'lt': RED}[key], hide=True)
        pg.text('w_b_%s_t' % key, 16, y, 204, 26, txt, '#FFFFFF', 12, True, 'Center', hide=True)
    # well: interior (the water is its fill level), walls with the inlet and the weir openings
    top = wy(WHM)
    pg.fill('w_water', IX0, top, IX1 - IX0, WY0 - top, WATER, INSIDE)
    yin = wy(INLET_M)
    ycr = wy(TY['LvlCrest'])
    pg.rect('w_cv', 156, top - 14, 328, 14, WALL)
    pg.rect('w_wl1', 156, top, 14, yin - 16 - top, WALL)
    pg.rect('w_wl2', 156, yin, 14, WY0 + 14 - yin, WALL)
    pg.rect('w_wr1', IX1, top, 14, ycr - 16 - top, WALL)
    pg.rect('w_wr2', IX1, ycr, 14, WY0 + 14 - ycr, WALL)
    pg.rect('w_fl', 156, WY0, 328, 14, WALL)
    # level marks (moved by the timer to the set values), the floats' heights fixed
    for key, mem, lab, col in MARKS:
        y = wy(TY[mem])
        pg.rect('w_m_' + key, IX0, y - 1, IX1 - IX0, 2, col)
        pg.text('w_ml_' + key, 490, y - 9, 150, 18, '%s %.2f m' % (lab, TY[mem]), RED_T if key == 'high' else (
            BLUE_T if key == 'vsd' else INK2), 12, sample='%s 8.88 m' % lab)
    for key, m, lab, col in FIXED_MARKS:
        y = wy(m)
        pg.rect('w_m_' + key, IX0, y - 1, IX1 - IX0, 2, col)
        pg.text('w_ml_' + key, 490, y - 9, 150, 18, '%s %.2f m' % (lab, m), MUTED, 12)
    # overflow over the weir to the receiving water
    pg.rect('w_ovf', IX1 + 14, ycr - 16, 640 - IX1 - 14, 16, PIPE)
    for q in range(3):
        pg.rect('w_of%d' % q, OVX0 + q * (OVL // 3), ycr - 10, 10, 4, MARK, hide=True)
    pg.text('w_weir', 490, ycr - 38, 150, 18, 'Weir %.2f m: overflow' % TY['LvlCrest'], INK2, 12)
    pg.text('w_weir2', 490, ycr + 4, 150, 16, 'to receiving water', MUTED, 11)
    # inlet sewer
    pg.text('w_in_t', 20, yin - 38, 130, 18, 'Inlet sewer', INK2, 12)
    pg.rect('w_in', 16, yin - 16, 140, 16, PIPE)
    for q in range(3):
        pg.rect('w_if%d' % q, INX0 + q * (INL // 3), yin - 10, 8, 4, MARK, hide=True)
    pg.text('w_inq_l', 20, yin + 8, 130, 16, 'INFLOW (EST.)', MUTED, 11, True)
    pg.text('w_inq', 20, yin + 26, 134, 28, '', BLUE_T, 20, True, sample='123.4 l/s')
    pg.text('w_lv_l', 20, 270, 130, 16, 'LEVEL', MUTED, 11, True)
    pg.text('w_lv', 20, 288, 134, 36, '', BLUE_T, 26, True, sample='-0.05 m')
    # floats on their cables (tilted and lifted by the timer)
    for key, cxl, m, lab in (('lf', 184, MO['LowFloatAt'], 'LF'), ('hf', 208, MO['HighFloatAt'], 'HF')):
        yf = wy(m)
        pg.line('w_%s_c' % key, cxl, top + 2, cxl, yf - 10, INK2, 1)
        pg.rect('w_' + key, cxl - 5, yf - 10, 10, 20, '#F2C200', '#8A6D00')
        pg.text('w_%s_t' % key, cxl - 10, top + 2, 20, 16, lab, INK2, 11, False, 'Center')
    # rising main header, flow marks, its label, flow and pressure
    pg.text('w_main_t', 420, 118, 220, 18, 'Rising main to ' + down_name(1), INK2, 12, False, 'Right',
            sample='Rising main to the treatment plant')
    pg.rect('w_hdr', PX[0] - 4, HDR_Y, 640 - PX[0] + 4, 10, PIPE)
    for q in range(5):
        pg.rect('w_hm%d' % q, HX0 + q * (HL // 5), HDR_Y + 3, 10, 4, MARK, hide=True)
    pg.text('w_q_l', 490, 158, 150, 16, 'FLOW', MUTED, 11, True)
    pg.text('w_q', 490, 174, 150, 28, '', BLUE_T, 20, True, sample='123.4 l/s')
    pg.text('w_pr_l', 490, 206, 150, 16, 'PRESSURE', MUTED, 11, True)
    pg.text('w_pr', 490, 222, 150, 24, '', INK, 16, True, sample='888 kPa')
    # pumps: riser, flow marks, check valve (bow-tie), circle with triangle, lead badge, labels
    for p, cx in enumerate(PX, 1):
        tap = "Screen.Items('psel').Left = %d;" % p
        pg.rect('w_r%d' % p, cx - 4, HDR_Y + 10, 8, PCY - PR - HDR_Y - 10, PIPE)
        for q in range(4):
            pg.rect('w_r%d_%d' % (p, q), cx - 2, RB - q * (RL // 4), 4, 10, MARK, hide=True)
        pg.rect('w_vb%d' % p, cx - 10, 184, 20, 24, CARD)
        for q, (a, b2, c, d) in enumerate(((cx - 8, 186, cx + 8, 186), (cx - 8, 206, cx + 8, 206),
                                           (cx - 8, 186, cx + 8, 206), (cx + 8, 186, cx - 8, 206))):
            pg.line('w_v%d_%d' % (p, q), a, b2, c, d, INK, 2)
        pg.circle('w_p%d' % p, cx, PCY, PR, STOPC, '#FFFFFF', tap=tap, stack='pump%d' % p)
        pg.tri('w_p%d' % p, cx, PCY, PR)
        pg.circle('w_pl%d' % p, cx + 20, PCY - 20, 8, ON, '#FFFFFF', hide=True, stack='pump%d' % p)
        pg.text('w_plt%d' % p, cx + 14, PCY - 28, 12, 16, 'L', '#FFFFFF', 11, True, 'Center', hide=True,
                stack='pump%d' % p)
        pg.text('w_pn%d' % p, cx - 40, 756, 80, 16, 'P%d' % p, INK, 12, True, 'Center', tap=tap, sample='P8 100 %')
        pg.text('w_ps%d' % p, cx - 44, 773, 88, 16, '', INK2, 11, False, 'Center', tap=tap, sample='dry-run fault')
    pg.cardn = None
    return pg


def station_part2(names):
    pg = Pg('Station', names)
    pg.group = 'right'
    X0 = 668
    pg.card('c_a', 656, 64, 616, 164, 'STATION')
    pg.rect('c_pill', X0, 92, 250, 40, STOPC)
    pg.text('c_pill_t', X0, 92, 250, 40, '', '#FFFFFF', 18, True, 'Center', sample='No pump available')
    pg.text('c_lead_l', 934, 72, 110, 16, 'LEAD PUMP', MUTED, 11, True)
    pg.text('c_lead', 934, 90, 110, 34, '', INK, 24, True, sample='P8')
    pg.text('c_alm_l', 1056, 72, 204, 16, 'ALARMS (STATION + PUMPS)', MUTED, 11, True)
    pg.circle('c_alm_c', 1068, 110, 10, PALE)
    pg.text('c_alm', 1084, 100, 176, 22, '', INK, 13, sample='12 active, call-out (1)')
    for key, x, lab, smp in (('run', 668, 'RUNNING / WANTED', '3 / 3'), ('in', 816, 'INFLOW (EST.)', '123.4 l/s'),
                             ('vol', 964, 'PUMPED TODAY', '12345 m3'), ('kwh', 1112, 'ENERGY TODAY', '0.123 kWh/m3')):
        w = 148 if key == 'kwh' else 140
        pg.text('c_%s_l' % key, x, 138, w, 16, lab, MUTED, 11, True)
        pg.text('c_%s' % key, x, 154, w, 28, '', INK, 18, True, sample=smp)
    sel = "var k = Screen.Items('ssel').Left; if(k >= 1 && k <= %d){ %%s }" % NS
    pg.button('c_pd', X0, 190, 140, 30, 'Pump down now', sel % "Tags('S' + k + '_OpPdNow').Write(true);", 12)
    pg.button('c_rst', 816, 190, 100, 30, 'Reset', sel % "Tags('S' + k + '_OpReset').Write(true);", 12)
    pg.button('c_alt', 924, 190, 120, 30, 'Alternation', sel % "var t = Tags('S' + k + '_AltHours'); t.Write(!t.Read());", 12)
    pg.text('c_alt_t', 1052, 194, 208, 22, '', INK2, 12, sample='by fewest run hours')
    pg.cardn = None
    pg.card('c_b', 656, 236, 616, 112, 'LEVEL CONTROLLER (VSD SPEED)')
    pg.text('c_lc_m', 1000, 242, 260, 18, '', ON, 12, True, 'Right', sample='phase: Forced 100 %')
    for key, x, lab, smp in (('sp', 668, 'SET VALUE', '8.88 m'), ('out', 816, 'OUTPUT', '100.0 %'),
                             ('nmin', 964, 'N_MIN', '100.0 %'), ('spd', 1112, 'SPEED SET', '100.0 %')):
        pg.text('c_lc_%s_l' % key, x, 264, 140, 16, lab, MUTED, 11, True)
        pg.text('c_lc_%s' % key, x, 280, 140, 30, '', INK, 20, True, sample=smp)
    pg.rect('c_bar_bg', X0, 318, 592, 12, '#E1E6EB')
    pg.rect('c_bar', X0, 318, 592, 12, ON)
    pg.cardn = None
    pg.card('c_c', 656, 356, 616, 436, 'SEQUENCES')
    for j, q in enumerate(SEQS):
        y0 = 386 + 100 * j
        pg.text('c_q_%s_n' % q['key'], X0, y0, 300, 20, q['title'], INK, 13, True)
        pg.text('c_q_%s_s' % q['key'], 1000, y0, 260, 20, '', INK2, 12, False, 'Right', sample='in step 23.5 h')
        n = len(q['chips'])
        cw = (592 - 6 * (n - 1)) // n
        for c, lab in enumerate(q['chips'], 1):
            pg.chip('c_q_%s_%d' % (q['key'], c), X0 + (cw + 6) * (c - 1), y0 + 24, cw, 30, lab, 12)
        pg.text('c_q_%s_w' % q['key'], X0, y0 + 62, 592, 18, '', INK2, 12,
                sample=max(q['waits'], key=lambda t: text_w(t, 12)))
    pg.cardn = None
    return pg


CAP_X, CAP_W, CAP_MAX = 668, 440, 120.0


def station_part3(names):
    pg = Pg('Station', names)
    pg.group = 'pv'
    px, py, pw, ph = RIGHT
    H = True
    pg.rect('pv_bg', px, py, pw, ph, '#F7F9FB', ON, 2, hide=H)
    pg.rect('pv_band', px + 2, py + 2, pw - 4, 44, HDR, hide=H)
    pg.text('pv_title', 668, 74, 370, 28, '', '#FFFFFF', 16, True, hide=H, sample='Station 8 - Pump01 (P8)')
    pg.text('pv_kind', 1040, 80, 120, 18, '', HINK, 12, False, 'Right', hide=H, sample='variable speed')
    pg.button('pv_close', 1168, 72, 92, 32, 'Close', "Screen.Items('psel').Left = 0;", 13, hide=H)
    pg.circle('pv_sym', 690, 142, 20, STOPC, '#FFFFFF', hide=H)
    pg.tri('pv_sym', 690, 142, 20, hide=H)
    pg.text('pv_st', 720, 124, 316, 36, '', INK, 22, True, hide=H, sample='Thermal lockout')
    pg.text('pv_prio', 1040, 132, 220, 20, '', INK2, 12, False, 'Right', hide=H, sample='alarm: call-out (1)')
    # mode, manual speed
    sp = ("var k = Screen.Items('ssel').Left, p = Screen.Items('psel').Left; "
          "if(k >= 1 && k <= %d && p >= 1 && p <= 3){ var pp = 'S' + k + 'P' + p + '_'; %%s }" % NS)
    pg.text('pv_mode_l', 668, 184, 48, 18, 'MODE', MUTED, 11, True, hide=H)
    for m, lab in enumerate(('Off', 'Man', 'Auto')):
        pg.button('pv_m%d' % m, 720 + 74 * m, 176, 70, 34, lab, sp % ("Tags(pp + 'Drv_OpMode').Write(%d);" % m), 13, hide=H)
    pg.text('pv_ms_l', 950, 184, 82, 18, 'MAN. SPEED', MUTED, 11, True, hide=H)
    step = "var t = Tags(pp + 'Drv_OpSpd'); t.Write(Math.max(0, Math.min(100, Number(t.Read()) %s 5)));"
    pg.button('pv_sm', 1036, 176, 44, 34, '-5', sp % (step % '-'), 13, hide=H)
    pg.text('pv_sv', 1084, 176, 90, 34, '', INK, 18, True, 'Center', hide=H, sample='100 %')
    pg.button('pv_sp', 1178, 176, 44, 34, '+5', sp % (step % '+'), 13, hide=H)
    man = "if(Tags(pp + 'Drv_Mode').Read() == 1){ Tags(pp + 'Drv_%s').Write(true); }"
    pg.button('pv_start', 668, 220, 140, 34, 'Start', sp % (man % 'OpStart'), 13, hide=H)
    pg.button('pv_stop', 816, 220, 140, 34, 'Stop', sp % (man % 'OpStop'), 13, hide=H)
    pg.button('pv_reset', 964, 220, 140, 34, 'Reset', sp % "Tags(pp + 'OpReset').Write(true);", 13, hide=H)
    pg.text('pv_mannote', 1112, 228, 148, 18, 'Start / Stop in Man', MUTED, 11, False, 'Right', hide=H)
    for key, x, lab, smp in (('spd', 668, 'SPEED', '100.0 %'), ('cur', 816, 'CURRENT', '88.8 A'),
                             ('kw', 964, 'POWER', '88.8 kW'), ('hrs', 1112, 'RUN HOURS', '88888.8 h')):
        pg.text('pv_%s_l' % key, x, 266, 140, 16, lab, MUTED, 11, True, hide=H)
        pg.text('pv_%s' % key, x, 282, 140, 30, '', INK, 20, True, hide=H, sample=smp)
    pg.text('pv_sts_l', 668, 320, 290, 16, 'STARTS  HOUR / TODAY / TOTAL', MUTED, 11, True, hide=H)
    pg.text('pv_sts', 668, 336, 290, 28, '', INK, 18, True, hide=H, sample='10 of 10 / 888 / 888888')
    pg.text('pv_cr_l', 964, 320, 140, 16, 'CURRENT REL.', MUTED, 11, True, hide=H)
    pg.text('pv_cr', 964, 336, 140, 28, '', INK, 18, True, hide=H, sample='100 %')
    pg.text('pv_vt_l', 1112, 320, 148, 16, 'PUMPED TODAY', MUTED, 11, True, hide=H)
    pg.text('pv_vt', 1112, 336, 148, 28, '', INK, 18, True, hide=H, sample='88888 m3')
    # capacity bar (0..120 % of the baseline) with the warning / alarm marks
    pg.text('pv_cap_l', 668, 376, 440, 16, 'CAPACITY AGAINST BASELINE (MEAN OF 10)', MUTED, 11, True, hide=H)
    pg.rect('pv_cap_bg', CAP_X, 398, CAP_W, 24, '#E1E6EB', hide=H)
    pg.rect('pv_cap_f', CAP_X, 398, CAP_W, 24, GREEN, hide=H)
    for key, pct, col, lab in (('a', 100 - PU['CapAlm'], RED, '-%s %%' % g(PU['CapAlm'])),
                               ('w', 100 - PU['CapWarn'], AMBER, '-%s %%' % g(PU['CapWarn'])), ('b', 100, INK, 'base')):
        x = int(round(CAP_X + CAP_W * pct / CAP_MAX))
        pg.rect('pv_cap_m' + key, x - 1, 394, 2, 32, col, hide=H)
        pg.text('pv_cap_t' + key, x - 17, 428, 34, 16, lab, col if key != 'b' else MUTED, 11, False, 'Center', hide=H)
    pg.text('pv_cap', 1120, 390, 140, 36, '', INK, 24, True, 'Right', hide=H, sample='120 %')
    for key, x, lab, smp in (('mean', 668, 'MEAN', '88.8 l/s'), ('base', 816, 'BASELINE', '88.8 l/s'),
                             ('last', 964, 'LAST', '88.8 l/s'), ('n', 1112, 'MEASUREMENTS', 'none yet')):
        pg.text('pv_c%s_l' % key, x, 448, 140, 16, lab, MUTED, 11, True, hide=H)
        pg.text('pv_c%s' % key, x, 464, 140, 26, '', INK, 16, True, hide=H, sample=smp)
    # anti-ragging sequence
    pg.text('pv_rag_l', 668, 498, 130, 18, 'ANTI-RAGGING', INK, 12, True, hide=H)
    pg.text('pv_rag_c', 800, 498, 300, 18, '', INK2, 12, hide=H, sample='cycles in 30 min: 3 of 3, total 8888')
    pg.text('pv_rag_s', 1104, 498, 156, 18, '', INK2, 12, False, 'Right', hide=H, sample='in step 23.5 h')
    n = len(RAG_CHIPS)
    cw = (592 - 6 * (n - 1)) // n
    for c, lab in enumerate(RAG_CHIPS, 1):
        pg.chip('pv_rg%d' % c, 668 + (cw + 6) * (c - 1), 520, cw, 30, lab, 12, hide=H)
    pg.text('pv_rag_w', 668, 556, 592, 18, '', INK2, 12, hide=H, sample=max(RAG_WAITS, key=lambda t: text_w(t, 12)))
    # waiting for
    pg.text('pv_wt_l', 668, 582, 300, 16, 'WAITING FOR (S)', MUTED, 11, True, hide=H)
    for j, (key, lab) in enumerate((('rest', 'Minimum rest'), ('th', 'Thermal reset'), ('dry', 'Dry-run retry'),
                                    ('run', 'Running for'))):
        x = 668 + 150 * j
        pg.rect('pv_w%s_b' % key, x, 600, 142, 54, '#EEF2F5', hide=H)
        pg.text('pv_w%s_l' % key, x + 8, 604, 126, 16, lab, INK2, 11, hide=H)
        pg.text('pv_w%s' % key, x + 8, 622, 126, 28, '0', INK, 20, True, 'Right', hide=H, sample='888888')
    pg.text('pv_th', 668, 664, 290, 18, '', INK2, 12, hide=H, sample='Thermal trips in 24 h: 3 of 3')
    pg.text('pv_dry', 964, 664, 296, 18, '', INK2, 12, hide=H, sample='Dry-run stops in a row: 3 of 3')
    pg.text('pv_al_l', 668, 690, 300, 16, 'ACTIVE ALARMS OF THIS PUMP', MUTED, 11, True, hide=H)
    longest = max(['[%d] %s' % (a[1], a[3]) for a in ALM_P], key=lambda t: text_w(t, 12))
    for j in range(4):
        pg.text('pv_al%d' % j, 668, 708 + 20 * j, 592, 18, '', INK, 12, hide=H, sample=longest)
    return pg


def station_js(p1, p2, p3):
    right = names_of(p2, 'right')
    dyn = {'pv_sm', 'pv_sv', 'pv_sp', 'pv_ms_l'}
    pvi = [n for n in names_of(p3, 'pv') if n not in dyn]
    seqs = [[q['key'], q['suf'], len(q['chips']), q['sec'], q['waits']] for q in SEQS]
    palm = [''] + ['[%d] %s' % (a[1], a[3]) for a in sorted(ALM_P)]
    down = [''] + ['Rising main to ' + down_name(n) for n in IDS]
    L = [
        'var K0 = %d, KM = %d, HM = %s;' % (WY0, WK, g(WHM)),
        'function Y(m){ return Math.round(K0 - KM * clamp(m, 0, HM)); }',
        'var MARKS = %s;' % js_val([[k, m, lab] for k, m, lab, _ in MARKS]),
        'var SEQS = %s;' % js_val(seqs),
        'var RAGW = %s, PALM = %s, DOWNT = %s;' % (js_val(RAG_WAITS), js_val(palm), js_val(down)),
        'var RIGHT = %s;' % js_val(right),
        'var PVI = %s;' % js_val(pvi),
        'var SPDN = %s;' % js_val([''] + SEQS[2]['chips']),
        'var MINREST = %s, RAGMAX = %d, THTRIPS = %d, DRYF = %d, CAPALM = %s, CAPWARN = %s;' % (
            g(PU['MinRest']), PU['RagMax'], PU['ThTrips'], PU['DryFaults'], g(PU['CapAlm']), g(PU['CapWarn'])),
        'var LTN = %s;' % js_val(LTN),
        'var LF_T = %d, HF_T = %d;' % (wy(MO['LowFloatAt']) - 10, wy(MO['HighFloatAt']) - 10),
        'var RUN = [false, false, false, false], FLOW = false, INF = false, OVF = false, PH = 0, SL = -1;',
        "var VRUN = %s, VOFF = %s, CHIP = %s, CHIP_INK = %s, ACT = %s;" % tuple(
            js_col(c) for c in (GREEN, INK, CHIP, CHIP_INK, ON)),
        'function selK(){',
        "  var k = Number(Screen.Items('ssel').Left), t = -1;",
        "  try { t = Number(R('%s')); } catch(e){ t = -1; }" % SEL_TAG,
        "  if(t >= 1 && t <= NS && t != SL){ SL = t; if(t != k){ Screen.Items('ssel').Left = t; Screen.Items('psel').Left = 0; k = t; } }",
        '  if(!(k >= 1 && k <= NS)){ k = 1; }',
        '  return k;',
        '}',
        'function UPD(){',
        '  TOP();',
        "  var k = selK(), s = 'S' + k + '_';",
        '  var V = function(m){ return R(s + m); };',
        "  qv('w_title', 'Text', SNAME[k] + ' - wet well');",
        "  for(var j = 1; j <= NS; j++){ qv('w_s' + j, 'BackColor', j == k ? ON : BTN); qv('w_s' + j, 'ForeColor', j == k ? ON_INK : BTN_INK); }",
        "  qv('w_main_t', 'Text', DOWNT[k]);",
        # well
        "  var lv = Number(V('Level')), lok = !!V('LevelOk');",
        "  qv('w_water', 'FillLevel', clamp(lv / HM * 100, 0, 100));",
        "  qv('w_lv', 'Text', fx(lv, 2) + ' m'); qv('w_lv', 'ForeColor', lok ? BLUE_T : RED_T);",
        '  for(var i = 0; i < MARKS.length; i++){',
        '    var mv = Number(V(MARKS[i][1])), y = Y(mv);',
        "    qv('w_m_' + MARKS[i][0], 'Top', y - 1); qv('w_ml_' + MARKS[i][0], 'Top', y - 9);",
        "    qv('w_ml_' + MARKS[i][0], 'Text', MARKS[i][2] + ' ' + fx(mv, 2) + ' m');",
        '  }',
        "  var lfUp = !V('LowFloat'), hfUp = !!V('HighFloat');",
        "  qv('w_lf', 'RotationAngle', lfUp ? 60 : 0); qv('w_lf', 'Top', lfUp ? LF_T - 8 : LF_T);",
        "  qv('w_hf', 'RotationAngle', hfUp ? 60 : 0); qv('w_hf', 'Top', hfUp ? HF_T - 8 : HF_T);",
        "  var inq = Number(V('Inflow')); INF = inq > 0.5; qv('w_inq', 'Text', fx(inq, 1) + ' l/s'); qv('w_inq', 'ForeColor', V('InflowOk') ? BLUE_T : MUTED);",
        "  var q = Number(V('Meter')); FLOW = q > 0.5; qv('w_q', 'Text', fx(q, 1) + ' l/s'); qv('w_pr', 'Text', fx(V('Press'), 0) + ' kPa');",
        "  OVF = !!V('OvfActive');",
        "  qv('w_l_mains', 'BackColor', V('Mains') ? GREEN : RED); qv('w_l_gen', 'BackColor', V('GenReady') ? GREEN : PALE); qv('w_l_pwr', 'BackColor', V('Powered') ? GREEN : RED);",
        "  qv('w_b_storm', 'Visible', !!V('Storm')); qv('w_b_storm_t', 'Visible', !!V('Storm'));",
        "  qv('w_b_flt', 'Visible', !!V('Backup')); qv('w_b_flt_t', 'Visible', !!V('Backup'));",
        "  qv('w_b_hold', 'Visible', !!V('Hold')); qv('w_b_hold_t', 'Visible', !!V('Hold'));",
        "  var lt = !!V('LtFault'); qv('w_b_lt', 'Visible', lt); qv('w_b_lt_t', 'Visible', lt); qv('w_b_lt_t', 'Text', 'TRANSMITTER: ' + (LTN[V('LtCode')] || 'fault'));",
        "  var lead = Number(V('Lead'));",
        '  for(var p = 1; p <= 3; p++){',
        "    var pp = s.substring(0, s.length - 1) + 'P' + p + '_';",
        "    var st = Number(R(pp + 'PState')), run = !!R(pp + 'St_Running'), vsd = !!R(pp + 'St_IsVsd');",
        '    RUN[p] = run;',
        "    qv('w_p' + p, 'BackColor', PSC[st] || GREYC);",
        "    for(var j2 = 0; j2 < 4; j2++){ qv('w_v' + p + '_' + j2, 'LineColor', run ? VRUN : VOFF); }",
        "    qv('w_pn' + p, 'Text', 'P' + p + (vsd ? ' ' + fx(R(pp + 'St_Spd'), 0) + ' %' : ' fixed'));",
        "    qv('w_ps' + p, 'Text', PSW[st] || ('state ' + st));",
        "    qv('w_pl' + p, 'Visible', lead == p); qv('w_plt' + p, 'Visible', lead == p);",
        '  }',
        # cards
        "  var stt = Number(V('State'));",
        "  qv('c_pill', 'BackColor', STC[stt] || GREYC); qv('c_pill_t', 'Text', STN[stt] || ('state ' + stt));",
        "  qv('c_lead', 'Text', lead > 0 ? 'P' + lead : '-');",
        "  var ac = Number(V('AlmCnt')), mp = Number(V('MaxPrio'));",
        "  for(var p2 = 1; p2 <= 3; p2++){ ac += Number(R('S' + k + 'P' + p2 + '_AlmCnt')); }",
        "  qv('c_alm_c', 'BackColor', PRC[mp] || PRC[0]);",
        "  qv('c_alm', 'Text', ac > 0 ? ac + ' active, ' + PRN[mp] : 'none');",
        "  qv('c_run', 'Text', V('NRun') + ' / ' + V('NWant') + (Number(V('NAllowed')) < Number(V('NWant')) ? ' (' + V('NAllowed') + ' allowed)' : ''));",
        "  qv('c_in', 'Text', fx(inq, 1) + ' l/s'); qv('c_vol', 'Text', fx(V('VolToday'), 0) + ' m3'); qv('c_kwh', 'Text', fx(V('KwhM3Today'), 3) + ' kWh/m3');",
        "  qv('c_alt_t', 'Text', V('AltHours') ? 'by fewest run hours' : 'next pump every start');",
        "  var spd = Number(V('Speed'));",
        "  qv('c_lc_sp', 'Text', fx(R(s + 'LIC_Sp'), 2) + ' m'); qv('c_lc_out', 'Text', fx(R(s + 'LIC_Out'), 1) + ' %');",
        "  qv('c_lc_nmin', 'Text', fx(V('NMin'), 1) + ' %'); qv('c_lc_spd', 'Text', fx(spd, 1) + ' %');",
        "  qv('c_bar', 'Width', Math.max(1, Math.round(592 * clamp(spd, 0, 100) / 100)));",
        '  for(var a = 0; a < SEQS.length; a++){',
        "    var sq = SEQS[a], sn = Number(R(s + sq[1] + '_S_NO'));",
        "    for(var c = 1; c <= sq[2]; c++){ qv('c_q_' + sq[0] + '_' + c, 'BackColor', c == sn ? ACT : CHIP); qv('c_q_' + sq[0] + '_' + c, 'ForeColor', c == sn ? ON_INK : CHIP_INK); }",
        "    qv('c_q_' + sq[0] + '_s', 'Text', 'in step ' + dur(R(s + sq[3])));",
        "    qv('c_q_' + sq[0] + '_w', 'Text', sq[4][sn] || '');",
        "    if(sq[0] == 'spd'){ qv('c_lc_m', 'Text', 'phase: ' + (SPDN[sn] || '-')); }",
        '  }',
        # pump view
        "  var pv = Number(Screen.Items('psel').Left), open = pv >= 1 && pv <= 3;",
        "  for(var i2 = 0; i2 < PVI.length; i2++){ qv(PVI[i2], 'Visible', open); }",
        "  for(var i3 = 0; i3 < RIGHT.length; i3++){ qv(RIGHT[i3], 'Visible', !open); }",
        "  var pvsd = false;",
        '  if(open){',
        "    var P = 'S' + k + 'P' + pv + '_';",
        '    var W = function(m){ return R(P + m); };',
        "    var ps = Number(W('PState')); pvsd = !!W('St_IsVsd');",
        "    qv('pv_title', 'Text', SNAME[k] + ' - ' + PNAME[k][pv] + ' (P' + pv + ')');",
        "    qv('pv_kind', 'Text', pvsd ? 'variable speed' : 'fixed speed');",
        "    qv('pv_sym', 'BackColor', PSC[ps] || GREYC); qv('pv_st', 'Text', PSN[ps] || ('state ' + ps));",
        "    var pm = Number(W('St_MaxPrio')); qv('pv_prio', 'Text', 'alarm: ' + PRN[pm]); qv('pv_prio', 'ForeColor', pm == 1 ? RED_T : (pm == 2 ? AMBER_T : INK2));",
        "    var md = Number(W('Drv_Mode'));",
        "    for(var m = 0; m <= 2; m++){ qv('pv_m' + m, 'BackColor', md == m ? ON : BTN); qv('pv_m' + m, 'ForeColor', md == m ? ON_INK : BTN_INK); }",
        "    qv('pv_sv', 'Text', fx(W('Drv_OpSpd'), 0) + ' %');",
        "    qv('pv_start', 'BackColor', md == 1 ? BTN : OFF); qv('pv_start', 'ForeColor', md == 1 ? BTN_INK : OFF_INK);",
        "    qv('pv_stop', 'BackColor', md == 1 ? BTN : OFF); qv('pv_stop', 'ForeColor', md == 1 ? BTN_INK : OFF_INK);",
        "    qv('pv_mannote', 'Text', md == 1 ? 'Start / Stop active' : (md == 3 ? 'Local at the panel' : 'Start / Stop in Man'));",
        "    qv('pv_spd', 'Text', fx(W('St_Spd'), 1) + ' %'); qv('pv_cur', 'Text', fx(W('St_Cur'), 1) + ' A');",
        "    qv('pv_kw', 'Text', fx(W('St_Kw'), 1) + ' kW'); qv('pv_hrs', 'Text', fx(W('RunHrs'), 1) + ' h');",
        "    qv('pv_sts', 'Text', W('StartsHour') + ' of ' + W('MaxStarts') + ' / ' + W('StartsToday') + ' / ' + W('Starts'));",
        "    qv('pv_cr', 'Text', fx(W('St_CurRel'), 0) + ' %'); qv('pv_vt', 'Text', fx(W('VolToday'), 0) + ' m3');",
        "    var base = Number(W('CapBase')), pct = Number(W('CapPct')), nm = Number(W('CapN'));",
        "    var ok = base > 0;",
        "    qv('pv_cap_f', 'Width', ok ? Math.max(1, Math.round(%d * clamp(pct, 0, %s) / %s)) : 1);" % (CAP_W, g(CAP_MAX), g(CAP_MAX)),
        "    qv('pv_cap_f', 'BackColor', pct < 100 - CAPALM ? RED : (pct < 100 - CAPWARN ? AMBER : GREEN));",
        "    qv('pv_cap', 'Text', ok ? fx(pct, 0) + ' %' : 'n/a');",
        "    qv('pv_cmean', 'Text', fx(W('CapMean'), 1) + ' l/s'); qv('pv_cbase', 'Text', ok ? fx(base, 1) + ' l/s' : 'not yet');",
        "    qv('pv_clast', 'Text', fx(W('CapLast'), 1) + ' l/s'); qv('pv_cn', 'Text', nm > 0 ? '' + nm : 'none yet');",
        "    var rs = Number(W('SeqStep'));",
        "    for(var c2 = 1; c2 <= %d; c2++){ qv('pv_rg' + c2, 'BackColor', c2 == rs ? (rs == %d ? RED : ACT) : CHIP); qv('pv_rg' + c2, 'ForeColor', c2 == rs ? ON_INK : CHIP_INK); }"
        % (len(RAG_CHIPS), len(RAG_CHIPS)),
        "    qv('pv_rag_c', 'Text', 'cycles in 30 min: ' + W('RagCycles') + ' of ' + RAGMAX + ', total ' + W('RagTotal'));",
        "    qv('pv_rag_s', 'Text', rs > 1 ? 'in step ' + dur(W('SeqSec')) : '');",
        "    qv('pv_rag_w', 'Text', RAGW[rs] || '');",
        "    qv('pv_wrest', 'Text', W('Resting') ? fx(Math.max(0, MINREST - Number(W('RestS'))), 0) : '0');",
        "    qv('pv_wth', 'Text', fx(W('ThWaitS'), 0)); qv('pv_wdry', 'Text', fx(W('DryWaitS'), 0)); qv('pv_wrun', 'Text', fx(W('St_RunSec'), 0));",
        "    qv('pv_th', 'Text', 'Thermal trips in 24 h: ' + W('ThTripsWin') + ' of ' + THTRIPS);",
        "    qv('pv_dry', 'Text', 'Dry-run stops in a row: ' + W('DryCnt') + ' of ' + DRYF);",
        '    var al = [];',
        "    for(var b = 1; b < PALM.length; b++){ if(W('Alm' + b)){ al.push(PALM[b]); } }",
        "    for(var j3 = 0; j3 < 4; j3++){ qv('pv_al' + j3, 'Text', j3 < al.length ? (j3 == 3 && al.length > 4 ? '... and ' + (al.length - 3) + ' more' : al[j3]) : (j3 == 0 ? 'none' : '')); }",
        '  }',
        "  var sv = open && pvsd; qv('pv_sm', 'Visible', sv); qv('pv_sv', 'Visible', sv); qv('pv_sp', 'Visible', sv); qv('pv_ms_l', 'Visible', sv);",
        '}',
        'function ANI(){',
        '  PH = (PH + 1) % 100000;',
        '  for(var p = 1; p <= 3; p++){',
        "    for(var j = 0; j < 4; j++){ var n = 'w_r' + p + '_' + j; qv(n, 'Visible', RUN[p]); if(RUN[p]){ qv(n, 'Top', %d - Math.round((PH * 10 + j * %d) %% %d)); } }"
        % (RB, RL // 4, RL),
        '  }',
        "  for(var q = 0; q < 5; q++){ qv('w_hm' + q, 'Visible', FLOW); if(FLOW){ qv('w_hm' + q, 'Left', %d + Math.round((PH * 8 + q * %d) %% %d)); } }"
        % (HX0, HL // 5, HL),
        "  for(var q2 = 0; q2 < 3; q2++){ qv('w_if' + q2, 'Visible', INF); if(INF){ qv('w_if' + q2, 'Left', %d + Math.round((PH * 6 + q2 * %d) %% %d)); } }"
        % (INX0, INL // 3, INL),
        "  for(var q3 = 0; q3 < 3; q3++){ qv('w_of' + q3, 'Visible', OVF); if(OVF){ qv('w_of' + q3, 'Left', %d + Math.round((PH * 6 + q3 * %d) %% %d)); } }"
        % (OVX0, OVL // 3, OVL),
        '}',
    ]
    return loaded('\n'.join(L), [('UPD', 500), ('ANI', 250)])


# =====================================================================================================================
# screen 'KPI'
KPI_ROWS = [('Pumped today / yesterday, m3', "fx(V('VolToday'), 0) + ' / ' + fx(V('VolYday'), 0)", '88888 / 88888'),
            ('Energy today / yesterday, kWh', "fx(V('KwhToday'), 1) + ' / ' + fx(V('KwhYday'), 1)", '8888.8 / 8888.8'),
            ('Specific energy today / yesterday, kWh/m3', "fx(V('KwhM3Today'), 3) + ' / ' + fx(V('KwhM3Yday'), 3)",
             '0.888 / 0.888'),
            ('Inflow (estimate) today / yesterday, m3', "fx(V('InToday'), 0) + ' / ' + fx(V('InYday'), 0)", '88888 / 88888'),
            ('Inflow now, l/s', "fx(V('Inflow'), 1)", '888.8'),
            ('Pump run hours today, h', "fx(V('RunHToday'), 2)", '88.88'),
            ('Pump starts today / yesterday', "V('StartsToday') + ' / ' + V('StartsYday')", '888 / 888'),
            ('Overflows today / since start', "V('OvfToday') + ' / ' + V('OvfCount')", '88 / 8888'),
            ('Pump-downs, how the last one ended', "V('PdCount') + ', ' + (PDEND[V('PdEnd')] || '-')", '8888, start failed'),
            ('Main flushes, VSD hours since the last', "V('Flushes') + ', ' + fx(V('FlushAccH'), 1) + ' h'", '8888, 88.8 h')]


def page_kpi():
    pg = Pg('KPI')
    topbar(pg, 'KPI')
    pg.card('k_c', 8, 64, 1264, 320, 'PER STATION')
    for j, n in enumerate(IDS):
        pg.text('k_h%d' % n, 400 + 290 * j, 92, 280, 22, SNAME[n], INK, 14, True, 'Right')
    for r, (lab, _, smp) in enumerate(KPI_ROWS):
        y = 122 + 26 * r
        pg.text('k_r%d' % r, 20, y, 370, 20, lab, INK2, 13)
        for j, n in enumerate(IDS):
            pg.text('k_v%d_%d' % (n, r), 400 + 290 * j, y, 280, 20, '', INK, 13, True, 'Right', sample=smp)
    pg.cardn = None
    pg.card('k_o', 8, 392, 1264, 400, 'OVERFLOW LOG: START - END, DURATION, VOLUME (NEWEST FIRST)')
    for j, n in enumerate(IDS):
        x = 20 + 416 * j
        pg.text('k_oh%d' % n, x, 422, 404, 20, SNAME[n], INK, 14, True)
        pg.text('k_on%d' % n, x, 446, 404, 18, '', INK2, 12, sample='Overflow running since d888 88:88, 8888.8 m3')
        for r in range(8):
            pg.text('k_o%d_%d' % (n, r), x, 472 + 26 * r, 404, 20, '', INK, 12,
                    sample='8. d888 88:88 - d888 88:88, 888 min, 8888.8 m3')
    pg.text('k_note', 20, 760, 1240, 18, 'Today and yesterday roll over at midnight of the model clock. Overflow '
            'volume from the weir formula on the level; "no level" when the transmitter failed during the event.',
            MUTED, 11)
    pg.cardn = None
    L = ['var PDEND = %s;' % js_val(PDEND), 'function UPD(){', '  TOP();', '  for(var n = 1; n <= NS; n++){',
         "    var s = 'S' + n + '_';", '    var V = function(m){ return R(s + m); };']
    for r, (_, expr, _) in enumerate(KPI_ROWS):
        L.append("    qv('k_v' + n + '_%d', 'Text', %s);" % (r, expr))
    L += ["    qv('k_on' + n, 'Text', V('OvfActive') ? 'Overflow running since ' + clk(V('OvfStart')) + ', ' + fx(V('OvfVolNow'), 1) + ' m3' : 'No overflow running');",
          "    qv('k_on' + n, 'ForeColor', V('OvfActive') ? RED_T : INK2);",
          '    for(var r = 1; r <= 8; r++){',
          "      var o = s + 'Ovf' + r + '_', st = Number(R(o + 'StartS'));",
          "      var t = st > 0 ? r + '. ' + clk(st) + ' - ' + (Number(R(o + 'EndS')) > 0 ? clk(R(o + 'EndS')) : 'running') + ', ' + dur(R(o + 'DurS')) + ', ' + (R(o + 'NoLevel') ? 'no level' : fx(R(o + 'Vol'), 1) + ' m3') : (r == 1 ? 'no overflow recorded' : '');",
          "      qv('k_o' + n + '_' + (r - 1), 'Text', t);",
          '    }', '  }', '}']
    return pg, loaded('\n'.join(L), [('UPD', 1000)])


# =====================================================================================================================
# screen 'Trends'
def page_trends():
    pg = Pg('Trends')
    topbar(pg, 'Trends')
    pens = [PENS[(n - 1) % len(PENS)] for n in IDS]
    pen_txt = ', '.join('%s %s' % (SNAME[n], ['blue', 'green', 'orange', 'purple', 'red'][(n - 1) % 5]) for n in IDS)
    for key, y, src, lo, hi, leg in (('lv', 64, ['S%d_Level' % n for n in IDS], 0, 3.5, 'Level, m'),
                                     ('q', 432, ['S%d_Meter' % n for n in IDS], 0, 120, 'Flow in the rising main, l/s')):
        pg.card('tr_%s_c' % key, 8, y, 800, 360)
        pg.trend('tr_' + key, 16, y + 8, 784, 344, src, pens, lo, hi, 5, 60)
        # over the trend's 'Selected Trend' box (no property of its own): a strip in the card colour with the legend
        pg.rect('tr_%s_cov' % key, 18, y + 10, 780, 60, CARD)
        pg.text('tr_%s_leg' % key, 28, y + 22, 760, 20, leg + ' (last 60 min): ' + pen_txt, INK, 13, True,
                stack='trend_' + key)
        pg.text('tr_%s_leg2' % key, 28, y + 44, 760, 18, 'Only what the page saw while it was open: no data log on '
                'this panel.', MUTED, 11, stack='trend_' + key)
        [i for i in pg.items if i['name'] == 'tr_' + key][0]['stack'] = 'trend_' + key
        pg.cardn = None
    pg.card('tr_cap', 816, 64, 456, 728, 'CAPACITY PER PUMP (MEAN OF 10 / BASELINE)')
    # No 30-day capacity trend: that needs a data log (logging tags, a storage medium set by hand in the runtime
    # settings, findings.md); the bars show the PLC's mean of the last ten measurements against the baseline.
    pg.text('tr_cap_n', 828, 90, 432, 16, 'No 30-day trend: this panel keeps no data log.', MUTED, 11)
    rows = [(n, p) for n in IDS for p in (1, 2, 3)]
    for r, (n, p) in enumerate(rows):
        y0 = 116 + 70 * r
        b = 'tr_c%d_%d' % (n, p)
        pg.text(b + '_n', 828, y0, 180, 18, '%s %s' % (SNAME[n], PNAME[(n, p)]), INK, 12, True)
        pg.rect(b + '_bg', 828, y0 + 24, 300, 20, '#E1E6EB')
        pg.rect(b + '_f', 828, y0 + 24, 300, 20, GREEN)
        pg.text(b + '_v', 1150, y0 + 20, 110, 26, '', INK, 16, True, 'Right', sample='n/a (8 of 10)')
    ymax = 116 + 70 * (len(rows) - 1) + 50
    for key, pct, col in (('a', 100 - PU['CapAlm'], RED), ('w', 100 - PU['CapWarn'], AMBER)):
        x = int(round(828 + 300 * pct / CAP_MAX))
        pg.rect('tr_cm' + key, x - 1, 136, 2, ymax - 136, col)
    xa = int(round(828 + 300 * (100 - PU['CapAlm']) / CAP_MAX))
    xw = int(round(828 + 300 * (100 - PU['CapWarn']) / CAP_MAX))
    pg.text('tr_cl_a', xa - 36, ymax + 4, 34, 16, '-%s %%' % g(PU['CapAlm']), RED_T, 11, False, 'Right')
    pg.text('tr_cl_w', xw + 3, ymax + 4, 34, 16, '-%s %%' % g(PU['CapWarn']), AMBER_T, 11)
    pg.text('tr_cms', 1090, ymax + 4, 170, 16, 'bar 0..120 % of the baseline', MUTED, 11, False, 'Right')
    pg.cardn = None
    L = ['var ROWS = %s;' % js_val([[n, p] for n, p in rows]),
         'function UPD(){', '  TOP();', '  for(var i = 0; i < ROWS.length; i++){',
         "    var n = ROWS[i][0], p = ROWS[i][1], P = 'S' + n + 'P' + p + '_', b = 'tr_c' + n + '_' + p;",
         "    var base = Number(R(P + 'CapBase')), pct = Number(R(P + 'CapPct'));",
         "    qv(b + '_f', 'Width', base > 0 ? Math.max(1, Math.round(300 * clamp(pct, 0, %s) / %s)) : 1);" % (g(CAP_MAX), g(CAP_MAX)),
         "    qv(b + '_f', 'BackColor', pct < %s ? RED : (pct < %s ? AMBER : GREEN));" % (g(100 - PU['CapAlm']), g(100 - PU['CapWarn'])),
         "    qv(b + '_v', 'Text', base > 0 ? fx(pct, 0) + ' %' : 'n/a (' + R(P + 'CapN') + ' of 10)');",
         '  }', '}']
    return pg, loaded('\n'.join(L), [('UPD', 1000)])


# =====================================================================================================================
# screen 'Styles': three numbered versions of the well picture, live from station 1
STYLES = [
    dict(name='Style 1: section, light (used)', d1='Walls in section, water as a blue fill, pumps filled', d2='in the state colour with a white triangle.',
         card=CARD, ink=INK, ink2=INK2, wall=WALL, wall_w=10, water=WATER, inside=INSIDE, pipe=PIPE, pump='fill'),
    dict(name='Style 2: dark, high contrast', d1='Dark card for a control room wall; bright water,', d2='pumps outlined, the triangle in the state colour.',
         card='#1E2830', ink='#FFFFFF', ink2='#C9D3DD', wall='#4A5866', wall_w=10, water='#2F6FD6', inside='#26323E',
         pipe='#9AA4AE', pump='outline'),
    dict(name='Style 3: outline, ISA-like', d1='Thin outlines, pale water, white pumps with a', d2='state-coloured triangle; the least ink.',
         card=CARD, ink=INK, ink2=INK2, wall=INK2, wall_w=3, water='#D6E6F7', inside='#FFFFFF', pipe=INK2, pump='white')]


def page_styles():
    pg = Pg('Styles')
    topbar(pg, 'Styles')
    K2, Y2 = 100, 620
    for j, st in enumerate(STYLES, 1):
        x0 = 8 + 424 * (j - 1)
        b = 'y%d' % j
        pg.card(b, x0, 64, 416, 728, fill=st['card'], edge=EDGE)
        pg.text(b + '_n', x0 + 12, 72, 392, 22, st['name'], st['ink'], 15, True)
        pg.text(b + '_d1', x0 + 12, 98, 392, 18, st['d1'], st['ink2'], 12)
        pg.text(b + '_d2', x0 + 12, 118, 392, 18, st['d2'], st['ink2'], 12)
        ix0, ix1, top = x0 + 108, x0 + 308, Y2 - int(3.2 * K2)
        ww = st['wall_w']
        pg.fill(b + '_water', ix0, top, ix1 - ix0, Y2 - top, st['water'], st['inside'])
        pg.rect(b + '_cv', ix0 - ww, top - ww, ix1 - ix0 + 2 * ww, ww, st['wall'])
        pg.rect(b + '_wl', ix0 - ww, top, ww, Y2 - top, st['wall'])
        pg.rect(b + '_wr', ix1, top, ww, Y2 - top, st['wall'])
        pg.rect(b + '_fl', ix0 - ww, Y2, ix1 - ix0 + 2 * ww, ww, st['wall'])
        for key, m, col in (('stop', TY['LvlStop'], st['pipe']), ('duty', TY['LvlDuty'], st['pipe']),
                            ('high', TY['LvlHigh'], RED)):
            yy = int(round(Y2 - K2 * m))
            pg.rect('%s_m%s' % (b, key), ix0, yy - 1, ix1 - ix0, 2, col)
        pg.rect(b + '_hdr', x0 + 145, 170, 259, 8, st['pipe'])
        for p in (1, 2, 3):
            cx = x0 + 148 + 60 * (p - 1)
            pg.rect('%s_r%d' % (b, p), cx - 3, 178, 6, Y2 - 24 - 16 - 178, st['pipe'])
            fill = {'fill': STOPC, 'outline': st['card'], 'white': '#FFFFFF'}[st['pump']]
            edge = {'fill': '#FFFFFF', 'outline': '#FFFFFF', 'white': INK}[st['pump']]
            pg.circle('%s_p%d' % (b, p), cx, Y2 - 24, 16, fill, edge)
            pg.tri('%s_p%d' % (b, p), cx, Y2 - 24, 16, '#FFFFFF' if st['pump'] == 'fill' else STOPC, 2)
        pg.text(b + '_lv', x0 + 12, 650, 392, 24, '', st['ink'], 14, True, sample='Station 8, live: 8.88 m, 3 running')
        pg.text(b + '_used', x0 + 12, 690, 392, 20, 'Used on the station page.' if j == 1 else 'Not used (choice open).',
                GREEN_T if j == 1 and st['card'] == CARD else st['ink2'], 12, True)
        pg.cardn = None
    L = ['var STY = %s;' % js_val([s['pump'] for s in STYLES]),
         'function UPD(){', '  TOP();',
         "  var lv = Number(R('S1_Level')), nr = 0;",
         '  for(var p = 1; p <= 3; p++){',
         "    var st = Number(R('S1P' + p + '_PState')), c = PSC[st] || GREYC; if(st == 1){ nr++; }",
         '    for(var j = 1; j <= STY.length; j++){',
         "      var b = 'y' + j + '_p' + p;",
         "      if(STY[j - 1] == 'fill'){ qv(b, 'BackColor', c); }",
         "      else { qv(b + '_a', 'LineColor', c); qv(b + '_b', 'LineColor', c); qv(b + '_c', 'LineColor', c); }",
         '    }', '  }',
         '  for(var j2 = 1; j2 <= STY.length; j2++){',
         "    qv('y' + j2 + '_water', 'FillLevel', clamp(lv / 3.2 * 100, 0, 100));",
         "    qv('y' + j2 + '_lv', 'Text', SNAME[1] + ', live: ' + fx(lv, 2) + ' m, ' + nr + ' running');",
         '  }', '}']
    return pg, loaded('\n'.join(L), [('UPD', 500)])


# =====================================================================================================================
# screen 'Alarms'
def page_alarms():
    pg = Pg('Alarms')
    topbar(pg, 'Alarms')
    pg.text('al_note', 16, 62, 1248, 18, 'Text: [priority 1 call-out, 2 next working hours, 3 log] station, pump, cause. '
            'Info: what to do. Acknowledge in the list toolbar.', INK2, 12)
    pg.alarmctl('al_list', 8, 86, 1264, 706)
    return pg, loaded('function UPD(){ TOP(); }', [('UPD', 1000)])


# =====================================================================================================================
# files
def ps_file(comment, pg, new=True, js=None, pre_del=None, tail=None):
    L = [prelude(), '# ' + comment]
    if new:
        L.append('NewScreen %s %d %d %s | Out-Null' % (ps(pg.name), SW, SH, ps(PAGE)))
    else:
        L.append('OldScreen %s | Out-Null' % ps(pg.name))
        if pre_del:
            L.append('# a second run of this part alone: its own items away first')
            L.append('foreach($o in @($scr.ScreenItems | ? { %s })){ $o.Delete() }' % pre_del)
    L += pg.lines
    if js is not None:
        if "\n'@" in js or js.startswith("'@"):
            raise SystemExit('a script line starts with a here-string end')
        L += ["# Loaded: the screen's timer(s)", 'foreach($o in @($scr.EventHandlers)){ $o.Delete() }',
              "$scr.EventHandlers.Create([Enum]::Parse((HmiType 'HmiScreenEventType'), 'Loaded')).Script.ScriptCode = @'",
              js, "'@"]
    if tail:
        L += tail
    L.append('Done %s' % ps(comment.split(':')[0]))
    return '\n'.join(L) + '\n'


def build_tags_files(all_tags):
    files = []
    for k in range(0, len(all_tags), TAG_CHUNK):
        part = all_tags[k:k + TAG_CHUNK]
        L = [prelude(), '# HMI tags %d..%d of %d (name = data block and member path, dots and brackets as _)'
             % (k + 1, k + len(part), len(all_tags)),
             '$n0 = $hmi.Tags.Count; $c = ($hmi.Connections | ? Partner | select -First 1).Name',
             '$tl = @(\n  %s)' % ',\n  '.join('@(%s, %s)' % (ps(n), ps(p)) for n, p in part),
             "foreach($t in $tl){ try { HmiTag $hmi $t[0] $t[1] $c | Out-Null } catch { $global:HmiMiss += ($t[0] + ': ' + $_.Exception.Message) } }"]
        if k == 0:
            L += ['# the HMI internal tag of the station selection (no connection): a network tile writes it, the',
                  '# station page follows it',
                  "$t = $hmi.Tags.Find('%s'); if(-not $t){ try { $t = $hmi.Tags.Create('%s') } catch { $global:HmiMiss += ('%s: ' + $_.Exception.Message) } }"
                  % (SEL_TAG, SEL_TAG, SEL_TAG),
                  "if($t){ try { HmiSet $t @{ DataType = 'Int' } } catch { $global:HmiMiss += ('%s.DataType: ' + $_.Exception.Message) } }" % SEL_TAG]
        L.append("'tags before ' + $n0 + ', now ' + $hmi.Tags.Count + ', ' + [int]((Get-Date) - $global:HmiT0).TotalSeconds + ' s' + "
                 "$(if($global:HmiMiss.Count){ \"`nNOT SET (\" + $global:HmiMiss.Count + '): ' + ($global:HmiMiss -join '; ') } else { '' })")
        files.append(('hmi_tags%d.ps1' % (k // TAG_CHUNK + 1), '\n'.join(L) + '\n'))
    return files


def build_alarm_file(rows, what):
    L = [prelude(), '# discrete alarms on the %s bits: text "[json priority] station (pump): cause", info text = the' % what,
         '# operator action, Unified Priority %s (json 1 / 2 / 3), class Alarm (needs an acknowledgement)' %
         ' / '.join(str(UPRIO[k]) for k in (1, 2, 3)),
         '$al = @(\n  %s)' % ',\n  '.join('@(%s, %s, %s, %s, %d, %s)' % (ps(a), ps(b), ps(c), ps(d), e, ps(f))
                                         for a, b, c, d, e, f in rows),
         r"""foreach($a in $al){ try { HmiTag $hmi $a[0] $a[1] | Out-Null } catch { $global:HmiMiss += ($a[0] + ' tag: ' + $_.Exception.Message); continue }
  $x = $hmi.DiscreteAlarms.Find($a[0]); if(-not $x){ $x = $hmi.DiscreteAlarms.Create($a[0]) }
  $x.RaisedStateTag = $a[0]; try { $x.AlarmClass = 'Alarm' } catch { $global:HmiMiss += 'AlarmClass' }
  $x.EventText.Items[0].Text = '<body><p>' + $a[2] + '</p></body>'
  try { $x.Priority = $a[4] } catch { $global:HmiMiss += ('Priority: ' + $_.Exception.Message) }
  try { $x.InfoText.Items[0].Text = '<body><p>' + $a[3] + '</p></body>' } catch { $global:HmiMiss += ('InfoText: ' + $_.Exception.Message) }
  try { $x.Origin = $a[5] } catch { $global:HmiMiss += 'Origin' } }
$u = @($global:HmiMiss | Sort-Object -Unique)
'discrete alarms ' + $hmi.DiscreteAlarms.Count + ', ' + [int]((Get-Date) - $global:HmiT0).TotalSeconds + ' s' + $(if($u.Count){ "`nNOT SET (" + $u.Count + '): ' + ($u -join '; ') } else { '' })"""]
    for r in rows:
        if '<' in r[2] or '<' in r[3] or '&' in r[2] + r[3]:
            raise SystemExit('alarm text with < or &: %s' % r[2])
    return '\n'.join(L) + '\n'


# =====================================================================================================================
# checks
def solid(it):
    return it['kind'] in SOLID_KINDS or it['role'] == 'lamp'


def check_items(items, name, problems, panel=None):
    by = {it['name']: it for it in items}
    for it in items:
        if any(ord(c) > 126 for c in str(it.get('text', ''))):
            problems.append('%s: %s is not ASCII' % (name, it['name']))
        if it['kind'] == 'hidden':
            continue
        x, y, w, h = it['geo']
        if x < 0 or y < 0 or x + w > SW or y + h > SH:
            problems.append('%s: %s %s leaves the screen' % (name, it['name'], it['geo']))
        if it.get('card') and it['card'] in by:
            cx, cy, cw, ch = by[it['card']]['geo']
            if x < cx or y < cy or x + w > cx + cw or y + h > cy + ch:
                problems.append('%s: %s %s leaves its card %s' % (name, it['name'], it['geo'], it['card']))
        if panel:
            px, py, pw, ph = panel
            inside = x >= px and y >= py and x + w <= px + pw and y + h <= py + ph
            outside = x + w <= px or x >= px + pw or y + h <= py or y >= py + ph
            if it['group'] == 'pv' and not inside:
                problems.append('%s: %s %s leaves the pump view panel' % (name, it['name'], it['geo']))
            if it['group'] != 'pv' and not (inside or outside):
                problems.append('%s: %s lies half under the pump view' % (name, it['name']))
    for it in items:
        if it['kind'] in ('text', 'button', 'chip'):
            x, y, w, h = it['geo']
            tw = text_w(it['text'], it['size'], it.get('bold', False)) * 1.06 + (12 if it['kind'] != 'text' else 0)
            if tw > w:
                problems.append('%s: %s "%s" needs %d px, has %d' % (name, it['name'], it['text'], tw, w))
            if it['size'] + 4 > h:
                problems.append('%s: %s font %s in a box %d high' % (name, it['name'], it['size'], h))
            if it['size'] < 11:
                problems.append('%s: %s font below 11' % (name, it['name']))
    sol = [it for it in items if solid(it)]
    for i, a in enumerate(sol):
        for b in sol[i + 1:]:
            if (a['group'] == 'pv') != (b['group'] == 'pv'):
                continue                    # the pump view is drawn over the right column on purpose
            if a.get('stack') and a.get('stack') == b.get('stack'):
                continue
            ax, ay, aw, ah = a['geo']
            bx, by_, bw, bh = b['geo']
            if ax < bx + bw and bx < ax + aw and ay < by_ + bh and by_ < ay + ah:
                problems.append('%s: %s overlaps %s' % (name, a['name'], b['name']))


def check_scripts(scr, code, names, problems, where):
    for t in re.findall(r"(?:R|Tags)\('(\w+)'\)", code):
        if t not in TAGSET:
            problems.append('%s: %s reads %s: no such HMI tag' % (scr, where, t))
    for s in re.findall(r"ChangeScreen\('(\w+)'", code):
        if s not in SCREENS:
            problems.append('%s: %s changes to %s: no such screen' % (scr, where, s))
    for n in re.findall(r"(?:Screen\.Items|qv)\('(\w+)'\s*[,)]", code):
        if n not in names:
            problems.append('%s: %s uses item %s: not on the screen' % (scr, where, n))


# =====================================================================================================================
# node: every script parses; the timers run against a mock; the buttons write what they should
MOCK = r"""
const vm = require('vm');
const D = JSON.parse(require('fs').readFileSync(process.argv[2], 'utf8'));
let fails = [];
for(const scr of D.screens){
  const items = {};
  for(const n of scr.items) items[n] = {Left: scr.left[n] || 0, Visible: true};
  let tags = Object.assign({}, D.init);
  let writes = [];
  let timers = [];
  const ctx = {
    Tags: (n) => { if(!(n in tags)) throw new Error('no tag ' + n); return {Read: () => tags[n], Write: (v) => { tags[n] = v; writes.push([n, v]); }}; },
    Screen: {Items: (n) => { if(!(n in items)) throw new Error('no item ' + n); return items[n]; }},
    HMIRuntime: {Timers: {SetInterval: (f, ms) => { timers.push(f); }}, UI: {SysFct: {ChangeScreen: (s) => { writes.push(['screen', s]); }, OpenScreenInPopup: () => {}}}},
    __mockErr: (e) => { throw e; }, Math, Number, String, JSON
  };
  vm.createContext(ctx);
  try { vm.runInContext('(function(){\n' + scr.loaded + '\n})()', ctx); } catch(e){ fails.push(scr.name + ' Loaded: ' + e.message); continue; }
  const tick = (n) => { for(let r = 0; r < n; r++) for(const f of timers) f(); };
  for(const sc of (D.scen[scr.name] || [{}])){
    for(const k in sc.tags || {}) tags[k] = sc.tags[k];
    for(const k in sc.items || {}) items[k].Left = sc.items[k];
    try { tick(3); } catch(e){ fails.push(scr.name + ' timer (' + JSON.stringify(sc.items || {}) + ' ' + JSON.stringify(sc.tags || {}).slice(0, 200) + '): ' + e.message); break; }
    for(const chk of sc.expect || []){
      const v = items[chk[0]][chk[1]];
      if(v !== chk[2]) fails.push(scr.name + ' ' + JSON.stringify(sc.items || {}) + ': ' + chk[0] + '.' + chk[1] + ' = ' + v + ', expected ' + chk[2]);
    }
    for(const b in sc.writes || {}){
      writes = [];
      try { vm.runInContext('(function(){\n' + scr.taps[b] + '\n})()', ctx); } catch(e){ fails.push(scr.name + ' button ' + b + ': ' + e.message); continue; }
      const want = sc.writes[b];
      if(JSON.stringify(writes) !== JSON.stringify(want)) fails.push(scr.name + ' ' + b + ' ' + JSON.stringify(sc.items || {}) + ': wrote ' + JSON.stringify(writes) + ', expected ' + JSON.stringify(want));
      for(const w of writes) if(w[0] in D.init) tags[w[0]] = D.init[w[0]];
      for(const k in sc.items || {}) items[k].Left = sc.items[k];
    }
  }
  for(const b in scr.taps){
    try { vm.runInContext('(function(){\n' + scr.taps[b] + '\n})()', ctx); } catch(e){ fails.push(scr.name + ' button ' + b + ': ' + e.message); }
  }
  try { tick(2); } catch(e){ fails.push(scr.name + ' timer after buttons: ' + e.message); }
}
if(fails.length){ console.log(fails.slice(0, 40).join('\n')); process.exit(1); }
console.log('node checks: ok');
"""


def mock_init(scl, all_tags, alarm_tags):
    init = {}
    for n, p in all_tags:
        typ = scl.resolve(p).lower()
        init[n] = False if typ == 'bool' else (12.5 if 'real' in typ else 2)
    for n in alarm_tags:
        init[n] = False
    init[SEL_TAG] = 1
    for n in IDS:
        init['S%d_Lead' % n] = 1
        for p in (1, 2, 3):
            init['S%dP%d_St_IsVsd' % (n, p)] = p < 3
            init['S%dP%d_CapPct' % (n, p)] = 92.0
    return init


def node_checks(screens, init):
    if not shutil.which('node'):
        return ['node not found: scripts not checked']
    scen = {}
    S = []
    for k in IDS:
        for p in (0, 1, 2, 3):
            for v in range(14):
                tags = {SEL_TAG: k, 'S%d_State' % k: v % 8, 'S%d_Lead' % k: v % 4, 'S%d_MaxPrio' % k: v % 4,
                        'S%d_LtCode' % k: v % 4, 'S%d_LtFault' % k: v % 2 == 1, 'S%d_Storm' % k: v % 3 == 0,
                        'S%d_HighFloat' % k: v % 2 == 0, 'S%d_LowFloat' % k: v % 3 == 1, 'S%d_PdEnd' % k: v % 6}
                for q in SEQS:
                    tags['S%d_%s_S_NO' % (k, q['suf'])] = v % len(q['chips']) + 1
                for pp in (1, 2, 3):
                    tags['S%dP%d_PState' % (k, pp)] = v
                    tags['S%dP%d_SeqStep' % (k, pp)] = v % len(RAG_CHIPS) + 1
                    tags['S%dP%d_St_Running' % (k, pp)] = v % 2 == 1
                    tags['S%dP%d_Drv_Mode' % (k, pp)] = v % 4
                    tags['S%dP%d_St_MaxPrio' % (k, pp)] = v % 4
                    tags['S%dP%d_Alm%d' % (k, pp, v % 10 + 1)] = True
                    tags['S%dP%d_CapBase' % (k, pp)] = 0.0 if v == 0 else 34.7
                exp = [['w_s%d' % k, 'BackColor', int(js_col(ON), 16)], ['pv_bg', 'Visible', p > 0],
                       ['c_a', 'Visible', p == 0], ['w_p1', 'BackColor', int(js_col(PSC[v]), 16)],
                       ['c_pill_t', 'Text', STN[v % 8]]]
                if p:
                    exp += [['pv_st', 'Text', PSN[v]], ['pv_sm', 'Visible', p < 3], ['pv_kind', 'Text',
                            'variable speed' if p < 3 else 'fixed speed']]
                pp_ = 'S%dP%d_' % (k, p)
                wr = {'c_pd': [['S%d_OpPdNow' % k, True]], 'c_rst': [['S%d_OpReset' % k, True]],
                      'pv_m0': [[pp_ + 'Drv_OpMode', 0]] if p else [], 'pv_m2': [[pp_ + 'Drv_OpMode', 2]] if p else [],
                      'pv_reset': [[pp_ + 'OpReset', True]] if p else [],
                      'pv_start': [[pp_ + 'Drv_OpStart', True]] if p and v % 4 == 1 else []}
                S.append({'items': {'ssel': k, 'psel': p}, 'tags': tags, 'expect': exp, 'writes': wr})
    scen['Station'] = S
    N = []
    for v in range(4):
        tags = {}
        for n in IDS:
            tags.update({'Net_Stale%d' % n: v % 2 == 1, 'Net_Rx%d_State' % n: v * 2, 'Net_Rx%d_MaxPrio' % n: v,
                         'Net_Rx%d_RunMask' % n: v * 2 + 1, 'Net_Rx%d_Hold' % n: v == 2, 'Net_Rx%d_Flow' % n: 10.0 * v})
        N.append({'tags': tags, 'expect': [['n1_stale', 'Visible', v % 2 == 1]],
                  'writes': {'n1_open': [[SEL_TAG, 1], ['screen', 'Station']]}})
    scen['Network'] = N
    scen['KPI'] = [{'tags': {'S1_Ovf1_StartS': 0.0}}, {'tags': {'S1_Ovf1_StartS': 90000.0, 'S1_OvfActive': True}}]
    data = {'init': init, 'scen': scen, 'screens': []}
    for name, (items, taps, js) in screens.items():
        left = {i['name']: i['geo'][0] for i in items if i['kind'] == 'hidden'}
        tp = {}
        for n, code in taps:
            tp[n if n not in tp else n + '#2'] = code
        data['screens'].append({'name': name, 'items': [i['name'] for i in items], 'left': left, 'loaded': js,
                                'taps': tp})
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
    for gname in GRAPH_FBS:                      # GRAPH instance data blocks: the active step number
        scl.fbs[gname] = {'S_NO': 'Int'}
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
    TAGSET.add(SEL_TAG)
    ast, apu = alarm_rows()
    for t, p, *_ in ast + apu:
        try:
            if scl.resolve(p).lower() != 'bool':
                problems.append('alarm %s: %s is not a Bool' % (t, p))
        except ValueError as e:
            problems.append('alarm tag %s: %s' % (t, e))
        TAGSET.add(t)

    nw1, nw2, js_nw = page_network()
    st1 = station_part1()
    st2 = station_part2(st1.names)
    st3 = station_part3(st1.names)
    js_st = station_js(st1, st2, st3)
    kpi, js_kpi = page_kpi()
    tr, js_tr = page_trends()
    sty, js_sty = page_styles()
    al, js_al = page_alarms()

    screens = {'Network': (nw1.items + nw2.items, nw1.taps + nw2.taps, js_nw),
               'Station': (st1.items + st2.items + st3.items, st1.taps + st2.taps + st3.taps, js_st),
               'KPI': (kpi.items, kpi.taps, js_kpi), 'Trends': (tr.items, tr.taps, js_tr),
               'Styles': (sty.items, sty.taps, js_sty), 'Alarms': (al.items, al.taps, js_al)}
    for nm, (items, taps, js) in screens.items():
        check_items(items, nm, problems, RIGHT if nm == 'Station' else None)
        names = {i['name'] for i in items}
        check_scripts(nm, js, names, problems, 'Loaded')
        for it, code in taps:
            check_scripts(nm, code, names, problems, it)
    parts = [('hmi_network.ps1', nw1), ('hmi_network2.ps1', nw2), ('hmi_station.ps1', st1), ('hmi_station2.ps1', st2),
             ('hmi_station3.ps1', st3), ('hmi_kpi.ps1', kpi), ('hmi_trends.ps1', tr), ('hmi_styles.ps1', sty),
             ('hmi_alarms.ps1', al)]
    for fn, pg in parts:
        if pg.count() > MAX_ITEMS:
            problems.append('%s: %d items, more than %d' % (fn, pg.count(), MAX_ITEMS))

    files = build_tags_files(all_tags)
    files.append(('hmi_alarms_st.ps1', build_alarm_file(ast, 'station')))
    files.append(('hmi_alarms_pu.ps1', build_alarm_file(apu, 'pump')))
    files.append(('hmi_network.ps1', ps_file('Network part 1: top bar, station tiles. Makes the screen anew: run '
                                             'hmi_network2.ps1 after it', nw1)))
    files.append(('hmi_network2.ps1', ps_file('Network part 2: treatment plant tile, mains, Loaded timer', nw2, new=False,
                                              js=js_nw, pre_del="$_.Name -like 'np*' -or $_.Name -like 'nm*'")))
    files.append(('hmi_station.ps1', ps_file('Station part 1: top bar, the wet well in section. Makes the screen anew: '
                                             'run hmi_station2.ps1 and hmi_station3.ps1 after it', st1)))
    files.append(('hmi_station2.ps1', ps_file('Station part 2: cards (station, level controller, sequences)', st2,
                                              new=False, pre_del="$_.Name -like 'c_*'")))
    files.append(('hmi_station3.ps1', ps_file('Station part 3: the shared pump view (pv_*) and the Loaded timers', st3,
                                              new=False, js=js_st, pre_del="$_.Name -like 'pv_*'")))
    files.append(('hmi_kpi.ps1', ps_file('KPI: per station today / yesterday, overflow log', kpi, js=js_kpi)))
    files.append(('hmi_trends.ps1', ps_file('Trends: level and flow per station, capacity per pump', tr, js=js_tr)))
    files.append(('hmi_styles.ps1', ps_file('Styles: three numbered versions of the well picture', sty, js=js_sty)))
    files.append(('hmi_alarms.ps1', ps_file('Alarms: the alarm list; start screen, compile, save', al, js=js_al,
                                            tail=["$hmi.RuntimeSettings.StartScreen = 'Network'", 'TiaCompile $hdev',
                                                  '$proj.Save()'])))
    for fn, txt in files:
        if any(ord(c) > 126 for c in txt.replace('\n', '')):
            problems.append('%s: not ASCII' % fn)

    if not a.no_node:
        init = mock_init(scl, all_tags, [r[0] for r in ast + apu])
        problems += node_checks(screens, init)

    os.makedirs(OUT, exist_ok=True)
    for f in os.listdir(OUT):
        if f.endswith('.ps1'):
            os.remove(os.path.join(OUT, f))
    for fn, txt in files:
        open(os.path.join(OUT, fn), 'w', newline='\n').write(txt)
    print('tags %d in %d files (+ internal %s), discrete alarms %d station + %d pump'
          % (len(all_tags), len(build_tags_files(all_tags)), SEL_TAG, len(ast), len(apu)))
    for fn, pg in parts:
        print('%-20s %4d items' % (fn, pg.count()))
    if problems:
        print('\n'.join(problems[:80]))
        print('%d problems' % len(problems))
        sys.exit(1)
    print('checks: ok')


if __name__ == '__main__':
    main()
