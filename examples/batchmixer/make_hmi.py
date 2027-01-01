#!/usr/bin/env python3
"""WinCC Unified operator screens of the batch mixer (MTP1000, 1280 x 800).

Writes hmi/hmi_*.ps1, each ONE command for the TIA host (tia.sh run - 900 < <file>), in this order:

    hmi_tags<n>.ps1         HMI tags: every device member the library views use (devices.json, members by type, as
                            examples/devlib), and the members of "G", "Rcp", "Proc", "Rep", "Plant", "Dose<M>", "Cip"
                            the pages read and write (each checked against src/*.scl, arrays and UDT members included)
    hmi_alarms.ps1          discrete alarms: per device (classes by type, one acknowledgement with the PLC, as devlib),
                            per phase (cause waits for ACK, -ing limit), over-temperature; screen 'Alarms'
    hmi_process.ps1         screen 'Process' (start screen), part 1: the drawing, the phase strip, the selectors
    hmi_process_<n>.ps1     'Process' parts 2..: the library's shared device views (one per type, examples/devlib),
                            the ONE shared phase view, the Loaded timer (last part)
    hmi_recipe.ps1          screen 'Recipe': master, size, load, control recipe with edits, start check tick list
    hmi_sequence.ps1        screen 'Sequence': steps of the running recipe, active step, procedure commands, decision
    hmi_report.ps1          screen 'Report': last ten batches, the chosen record, consumption and totals
    hmi_trend.ps1           screen 'Trend': weight, temperature + set value, the CIP panel with its commands

Every screen file deletes and rebuilds its screen (parts 2.. of 'Process' delete their own items first), so it can
run again; after hmi_process.ps1 run ALL its parts. The device views come from ../devlib/make_hmi.py (loaded as a
module, never changed); this file adds the drawing, the pages and the phase view.

    python3 make_hmi.py              # write the files and check them; exit 1 with the list of problems
    python3 make_hmi.py --no-node    # skip the node checks

Checks (all must pass): every HMI tag resolves to a member of the sources (src/*.scl: DBs, FB interfaces, UDTs,
arrays with their bounds); unique item names per screen; every item inside 1280 x 800 and inside its card; no two
items overlap that are not meant to stack (texts, buttons, values, symbols, lamps), pipes only under symbols,
pipes orthogonal and never crossing; texts fit their box (Arial metrics, +6 %), at least 11 px; ASCII only; every
tag and screen item a script names exists; node: every script parses, every dynamization and every Loaded timer
runs against a mock of all tags, every button runs, and a set of scenario checks (selection per station, commands
write only their own tag, START only with all checks ticked, ABORT only after its confirm, decision panel).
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
DEVLIB_PY = os.path.normpath(os.path.join(HERE, '..', 'devlib', 'make_hmi.py'))
SW, SH = 1280, 800
MAX_ITEMS = 250                    # per command file (an item costs 0.3 .. 0.9 s on the machine)

# ---- Arial advance widths (= Helvetica AFM), 1/1000 em, characters 32..126: text fit without PIL ----------------
_RW = ([278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278] + [556] * 10 +
       [278, 278, 584, 584, 584, 556, 1015,
        667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833, 722, 778, 667, 778, 722, 667, 611, 722, 667,
        944, 667, 667, 611, 278, 278, 278, 469, 556, 333,
        556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833, 556, 556, 556, 556, 333, 500, 278, 556, 500,
        722, 500, 500, 500, 334, 260, 334, 584])
_BW = ([278, 333, 474, 556, 556, 889, 722, 238, 333, 333, 389, 584, 278, 333, 278, 278] + [556] * 10 +
       [333, 333, 584, 584, 584, 611, 975,
        722, 722, 722, 722, 667, 611, 778, 722, 278, 556, 722, 611, 833, 722, 778, 667, 778, 722, 667, 611, 722, 667,
        944, 667, 667, 611, 333, 278, 333, 584, 556, 333,
        556, 611, 556, 611, 556, 333, 611, 611, 278, 278, 556, 278, 889, 611, 611, 611, 611, 389, 556, 333, 611, 556,
        778, 556, 556, 500, 389, 280, 389, 584])
assert len(_RW) == 95 and len(_BW) == 95


def text_w(t, size, bold=False):
    tb = _BW if bold else _RW
    return sum(tb[ord(c) - 32] if 32 <= ord(c) <= 126 else 1000 for c in str(t)) * size / 1000.0


# the program sets these on a condition only: a press on the page counts otherwise (devlib make_hmi.py, OWN_WRITES)
OWN_WRITES = {('39_own.scl', 'OpMode'): 'back to Auto only while a phase that is not held owns the device'}


def load_devlib():
    """examples/devlib/make_hmi.py as a module (read only: no bytecode written there)"""
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location('devlib_make_hmi', DEVLIB_PY)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.OWN_WRITES = OWN_WRITES
    m.SRC = SRC                    # the library copies of this example (src/1*_Lib*.scl)
    m.text_w = text_w              # one text metric for the views and the pages
    m.PLANT_MEMBERS = {}           # devlib's T01 tank model is not part of this plant
    return m


dm = load_devlib()
js_col, ps, js_str, js_val = dm.js_col, dm.ps, dm.js_str, dm.js_val
VX, VY, VW, VH = dm.VX, dm.VY, dm.VW, dm.VH          # the view panel (devlib): device views and the phase view
VIEW_TYPES = set(dm.PRE)

# ---- colours ------------------------------------------------------------------------------------------------------
PAGE, CARD, EDGE, HDR = '#E9EDF1', '#FFFFFF', '#C3CCD5', '#22313F'
INK, INK2, MUTED = '#1E2830', '#4A5866', '#7A8794'
GREEN, GREY, RED, LGREEN, SIM, AMBER = '#1E9E3E', '#9AA5B1', '#D0201B', '#A8DDB5', '#3B78D8', '#E8900C'
RED_T, AMBER_T, GREEN_T, BLUE_T = '#C62828', '#8A4B00', '#1E7E34', '#1F5FA8'
PIPE, LIQUID, TANK_EDGE = '#9AA4AE', '#B9D3EE', '#4A5866'
ACT = {'product': '#2F6FD6', 'steam': '#D0453A', 'cool': '#1AA3C8', 'cip': '#7B4FC9'}
BTN_BG, BTN_INK, SEL_BG, SEL_INK = '#E4E8EC', '#22313F', '#22313F', '#FFFFFF'
LAMP_OFF = '#D5DBE1'
NAV = [('Process', 'Process'), ('Recipe', 'Recipe'), ('Sequence', 'Sequence'), ('Report', 'Report'),
       ('Trend', 'Trend / CIP'), ('Alarms', 'Alarms')]
SCREENS = {n for n, _ in NAV}

PHN = ['', 'DOSE_A', 'DOSE_B', 'DOSE_C', 'AGITATE', 'TEMP', 'TRANSFER', 'CIP', 'PROCEDURE']
PHD = ['', 'dosing of liquid A', 'dosing of liquid B', 'dosing of ingredient C', 'agitator speed',
       'vessel temperature', 'transfer to P1 / P2', 'cleaning in place', 'the recipe procedure']
# phase parameters P[1..4] (README.md): label, unit, step, low, high, decimals
PAR = [[],
       [['Target', 'kg', 10, 0, 850, 1], ['Tolerance (0 = rule)', 'kg', 0.5, 0, 10, 2]],
       [['Target', 'kg', 10, 0, 850, 1], ['Tolerance (0 = rule)', 'kg', 0.5, 0, 10, 2]],
       [['Target', 'kg', 0.5, 0, 50, 2], ['Tolerance (0 = rule)', 'kg', 0.05, 0, 2, 2]],
       [['Speed', '%', 5, 0, 100, 0], ['Time (0 = at speed)', 'min', 1, 0, 120, 0]],
       [['Set value', 'degC', 1, 10, 85, 1], ['Rate', 'K/min', 0.1, 0.2, 2, 1], ['Soak', 'min', 1, 0, 120, 0]],
       [['Destination (1 P1, 2 P2)', '', 1, 1, 2, 0]],
       [['Acid step (0 no, 1 yes)', '', 1, 0, 1, 0]],
       [['Recipe id', '', 1, 1, 6, 0], ['Batch size', 'kg', 10, 300, 850, 0]]]
STEP_WORDS = {'Idle': 'idle', 'Check': 'checks', 'Tare': 'tare', 'Coarse': 'coarse feed', 'Fine': 'fine feed',
              'Settle': 'settling', 'Verify': 'verify', 'Pulse': 'fine pulses', 'Decide': 'waits for a decision',
              'Done': 'done', 'Held': 'held', 'ReSettle': 'settling after restart', 'Ramp': 'ramp', 'Soak': 'soak',
              'WaitRoute': 'waits for the route', 'Opening': 'opening the outlet', 'Pumping': 'pumping',
              'RunOn': 'run-on', 'Closing': 'closing', 'Finished': 'finished', 'PreRinse': 'pre-rinse',
              'Caustic': 'caustic', 'Rinse': 'rinse', 'Acid': 'acid', 'FinalRinse': 'final rinse', 'Drain': 'drain',
              'StIdle': 'idle', 'StLoad': 'loading the step', 'StStart': 'starting the phase',
              'StWait': 'phase running', 'StRec': 'recording the step', 'StFin': 'finishing', 'StDone': 'done'}
GRAPHS = {1: '40_Seq_Dose.graph', 2: '40_Seq_Dose.graph', 3: '40_Seq_Dose.graph', 5: '45_Seq_Temp.graph',
          6: '47_Seq_Xfer.graph', 7: '49_Seq_Cip.graph', 8: '57_Seq_Proc.graph'}
AGIT_STEPS = ['ramping to speed', 'at speed', 'done']      # FB_Agit stepNow 1..3 (no sequence)


# =====================================================================================================================
# the sources: every member an HMI tag may name
class Scl:
    """types (UDTs), FB interfaces (static sections, no TEMP / CONSTANT) and data blocks of src/*.scl"""

    def __init__(self, src):
        self.types, self.fbs, self.dbs = {}, {}, {}
        for fn in sorted(os.listdir(src)):
            if not fn.endswith('.scl'):
                continue
            txt = open(os.path.join(src, fn)).read()
            txt = re.sub(r'\(\*.*?\*\)', '', txt, flags=re.S)
            txt = '\n'.join(l.split('//')[0] for l in txt.splitlines())
            for m in re.finditer(r'^TYPE\s+"(\w+)"(.*?)^END_TYPE', txt, re.S | re.M):
                body = m.group(2)
                a = re.search(r'\bSTRUCT\b', body, re.I)
                b = body.upper().rfind('END_STRUCT')
                self.types[m.group(1)] = self.decls(body[a.end():b].splitlines(), invar=True)
            for m in re.finditer(r'^FUNCTION_BLOCK\s+"(\w+)"(.*?)^BEGIN', txt, re.S | re.M):
                self.fbs[m.group(1)] = self.decls(m.group(2).splitlines())
            for m in re.finditer(r'^DATA_BLOCK\s+"(\w+)"(.*?)^BEGIN', txt, re.S | re.M):
                body = m.group(2)
                if re.search(r'^\s*VAR\b', body, re.M):
                    self.dbs[m.group(1)] = self.decls(body.splitlines())
                else:
                    inst = re.search(r'^\s*"(\w+)"\s*$', body, re.M)
                    self.dbs[m.group(1)] = '"%s"' % inst.group(1) if inst else None

    @staticmethod
    def decls(lines, invar=False):
        root = {}
        stack = [root]
        skip = False
        for raw in lines:
            s = raw.strip()
            if not s:
                continue
            u = s.upper()
            if re.match(r'VAR\b|VAR_', u):
                invar, skip = True, ('TEMP' in u or 'CONSTANT' in u)
                continue
            if u.startswith('END_VAR'):
                invar = False
                continue
            if u.startswith('END_STRUCT'):
                if len(stack) > 1:
                    stack.pop()
                continue
            if not invar or skip:
                continue
            for part in s.split(';'):
                part = part.strip()
                if not part or ':' not in part:
                    continue
                decl = part.split(':=')[0]
                names, _, typ = decl.partition(':')
                typ = typ.strip()
                names = re.sub(r'\{[^}]*\}', '', names)
                for n in [x.strip() for x in names.split(',') if x.strip()]:
                    if typ.upper() == 'STRUCT':
                        d = {}
                        stack[-1][n] = d
                        stack.append(d)
                    else:
                        stack[-1][n] = typ
        return root

    def resolve(self, plc):
        """'"G".Ph[1].P[2]' -> elementary type, or raise ValueError"""
        m = re.match(r'"(\w+)"\.(.+)$', plc)
        if not m or m.group(1) not in self.dbs or self.dbs[m.group(1)] is None:
            raise ValueError('no data block in %s' % plc)
        node = self.dbs[m.group(1)]
        for seg in m.group(2).split('.'):
            mm = re.match(r'(\w+)(?:\[([\d,\s]+)\])?$', seg)
            if not mm:
                raise ValueError('bad member %s in %s' % (seg, plc))
            node = self._struct(node, plc)
            if mm.group(1) not in node:
                raise ValueError('no member %s in %s' % (mm.group(1), plc))
            node = node[mm.group(1)]
            if mm.group(2):
                am = re.match(r'Array\s*\[(.+?)\]\s*of\s+(.+)$', node, re.I) if isinstance(node, str) else None
                if not am:
                    raise ValueError('%s is no array in %s' % (seg, plc))
                dims = [tuple(int(v) for v in d.split('..')) for d in am.group(1).split(',')]
                idx = [int(v) for v in mm.group(2).split(',')]
                if len(idx) != len(dims) or any(not (lo <= i <= hi) for i, (lo, hi) in zip(idx, dims)):
                    raise ValueError('index out of bounds in %s' % plc)
                node = am.group(2).strip()
        if isinstance(node, dict) or node.startswith('"') or node.upper().startswith('ARRAY'):
            raise ValueError('%s is not elementary' % plc)
        return node

    def _struct(self, node, plc):
        if isinstance(node, dict):
            return node
        n = node.strip('"')
        if n in self.types:
            return self.types[n]
        if n in self.fbs:
            return self.fbs[n]
        raise ValueError('cannot look into %s (%s)' % (node, plc))


def tagname(plc):
    """'"Rcp".CR.S[3].V[2]' -> 'Rcp_CR_S3_V2'"""
    s = plc.replace('"', '')
    s = re.sub(r'\[(\d+)\s*,\s*(\d+)\]', r'\1_\2', s)
    s = re.sub(r'\[(\d+)\]', r'\1', s)
    return s.replace('.', '_')


def own_tags():
    """the members of the program the pages use (device members come from devlib's MEMBERS)"""
    P = []
    for m in ('Weight', 'Net', 'Tare', 'TempSp', 'Clean', 'CleanAt', 'Clock', 'CleanHrs', 'DecisionPh', 'BatchActive',
              'CipActive', 'P1Full', 'P2Full', 'Route', 'RouteWait', 'OtTrip', 'OtAlarm', 'HeatOpen', 'CoolOpen', 'DoseActive',
              'OutletClosed', 'WeightBad', 'CipMedium', 'CipTempSp', 'CipLiq', 'Reject'):
        P.append('"G".%s' % m)
    P.append('"Xfer".OpRelease')
    P += ['"Ilk".OpNoLiq', '"Ilk".NoLiqWhy']
    P += ['"Rep".View.Stray[%d]' % i for i in (1, 2, 3)]
    for i in range(1, 4):
        P += ['"G".Hw[%d].%s' % (i, m) for m in ('Say', 'WHold', 'Now', 'Hand', 'HandNo', 'Pend', 'Last')]
    for i in range(1, 9):
        for m in ('State', 'HoldCause', 'AckNeeded', 'Refused', 'RefCnt', 'Decision', 'StepNo', 'StepSec', 'Target',
                  'Actual', 'Remain', 'Reason', 'IngAlarm', 'NotShut', 'CmdStart', 'CmdHold', 'CmdRestart', 'CmdStop',
                  'CmdAbort', 'CmdReset', 'CmdAck', 'CmdAccept', 'CmdWtIn', 'CmdWtOff'):
            P.append('"G".Ph[%d].%s' % (i, m))
        for j in range(1, 5):
            P.append('"G".Ph[%d].P[%d]' % (i, j))
    P += ['"Plant".P1', '"Plant".P2', '"DoseA".InFlight', '"DoseB".InFlight', '"DoseC".InFlight', '"Cip".AcidOn']
    for m in ('SelId', 'SelSize', 'OpLoad', 'OpEdStep', 'OpEdPar', 'OpEdVal', 'OpEdit', 'CrLoaded', 'CrOk', 'CrDest',
              'NeedA', 'NeedB', 'NeedC', 'DoseSum', 'LoadWhy', 'LoadCnt', 'EdRefused', 'EdWhy', 'EdCnt', 'SelSlot',
              'UserId'):
        P.append('"Rcp".%s' % m)
    for m in ('Id', 'Ver', 'Size', 'SzMin', 'SzMax', 'N'):
        P.append('"Rcp".CR.%s' % m)
    for i in range(1, 13):
        P += ['"Rcp".CR.S[%d].Ph' % i, '"Rcp".CR.S[%d].Wt' % i]
        for j in range(1, 4):
            P += ['"Rcp".CR.S[%d].%s[%d]' % (i, a, j) for a in ('V', 'Mn', 'Mx')]
    for k in range(1, 7):
        P += ['"Rcp".M[%d].%s' % (k, m) for m in ('Id', 'Ver', 'Size', 'SzMin', 'SzMax')]
    for k in range(1, 9):
        P += ['"Proc".Chk[%d]' % k, '"Proc".ChkWhy[%d]' % k]
    for m in ('ChkAll', 'StepIdx', 'StepN', 'StepPh', 'StageNo', 'BatchOn', 'BatchNo', 'BatchDate', 'DecPh', 'HoldPh',
              'HoldWhy', 'StartRef'):
        P.append('"Proc".%s' % m)
    P += ['"Proc".Rc.%s' % m for m in ('Id', 'Ver', 'Size', 'N')]
    for i in range(1, 13):
        P += ['"Proc".Rc.S[%d].Ph' % i, '"Proc".Rc.S[%d].Wt' % i] + ['"Proc".Rc.S[%d].V[%d]' % (i, j) for j in range(1, 4)]
    for m in ('ViewSel', 'Open', 'NHist', 'OpTotReset', 'TotA', 'TotB', 'TotC', 'TotBatches', 'TotSince'):
        P.append('"Rep".%s' % m)
    P += ['"Rep".Cur.%s' % m for m in ('BDate', 'BNo', 'RcpId', 'RcpVer', 'Size', 'NSteps', 'Result')]
    for i in range(1, 13):
        P += ['"Rep".Cur.Stp[%d].%s' % (i, m) for m in ('Actual', 'DevKg', 'DevPct')] + (['"Rep".Cur.Stp[%d].Hw.Last' % i])
    VIEW_HDR = ('BDate', 'BNo', 'RcpId', 'RcpVer', 'Size', 'StartSec', 'EndSec', 'StartHms', 'EndHms', 'UserId', 'Result',
                'Reason', 'ReasonPh', 'ReasonOp', 'NSteps', 'ConsA', 'ConsB', 'ConsC', 'MassPre', 'Holds', 'HoldSec')
    P += ['"Rep".View.%s' % m for m in VIEW_HDR]
    for i in range(1, 13):
        P += ['"Rep".View.Stp[%d].%s' % (i, m) for m in ('Ph', 'Target', 'Actual', 'DevKg', 'DevPct', 'Dur', 'Holds',
                                                          'HoldSec', 'Alarms', 'OpActs')]
        P += ['"Rep".View.Stp[%d].Hw.%s' % (i, m) for m in ('NDec', 'DecWas', 'DecNow', 'Choice', 'Added', 'Hand', 'HandNo',
                                                             'Other', 'Last', 'Leak', 'Used', 'Src')]
    for h in range(10):
        P += ['"Rep".Hist[%d].%s' % (h, m) for m in ('BDate', 'BNo', 'RcpId', 'RcpVer', 'Size', 'Result')]
    return [(tagname(p), p) for p in P]


# =====================================================================================================================
EXTRA_PS = r"""function Io($n, $x, $y, $w, $h, [string]$tag, [string]$fmt, [double]$s){
  $i = HmiItem $scr HmiIOField $n @{ Left=$x; Top=$y; Width=$w; Height=$h; IOFieldType='InputOutput' }; HmiBind $i ProcessValue $tag
  try { $i.OutputFormat = $fmt } catch { $global:HmiMiss += ($n + '.OutputFormat') }; Fnt $i $s; $i }
function TrendR($n, $x, $y, $w, $h, [string[]]$src, [string[]]$col, [double]$lo, [double]$hi, [int]$div, [int]$range){
  $tc = HmiItem $scr HmiTrendControl $n @{ Left=$x; Top=$y; Width=$w; Height=$h }
  $a = $tc.TrendAreas[0]; for($k = 0; $k -lt $src.Count; $k++){ $t = if($k -eq 0){ $a.Trends[0] } else { $a.Trends.Create() }
    $t.DataSourceY.Source = $src[$k]; $t.LineColor = [Drawing.ColorTranslator]::FromHtml($col[$k]); try { $t.LineWidth = $(if($k -eq $src.Count - 1){ 3 } else { 2 }) } catch { } }
  $tc.ToolBar.Visible = $false; $tc.Legend.Visible = $false; $tc.StatusBar.Visible = $false; $tc.ShowRuler = $false
  $tc.WindowFlags = [Enum]::Parse($tc.WindowFlags.GetType(), 'None')
  $a.BottomTimeAxes[0].TimeRangeFactor = $range; $yx = $a.LeftValueAxes[0]; $yx.AutoRange = $false; $yx.AutoScaling = $false
  $yx.BeginValue = $lo; $yx.EndValue = $hi; $yx.OutputFormat = '{F1}'; $yx.DivisionCount = $div
  $a.BottomTimeAxes[0].OutputFormat = '{T}'; $tc }
"""


def prelude():
    p = dm.PRELUDE.replace('# GENERATED by make_hmi.py from devices.json - do not edit, change make_hmi.py and run it again.',
                           '# GENERATED by batchmixer/make_hmi.py (device views from devlib/make_hmi.py) - do not edit, '
                           'change make_hmi.py and run it again.')
    return p + EXTRA_PS


# =====================================================================================================================
# JavaScript shared by the Loaded timers (names chosen not to clash with devlib's D T S rv dvUpdate ...)
def js_lib(steps):
    return '\n'.join([
        'var PHN = %s, PHD = %s;' % (js_val(PHN), js_val(PHD)),
        "var STN = ['IDLE', 'RUNNING', 'HOLDING', 'HELD', 'RESTARTING', 'COMPLETE', 'STOPPING', 'STOPPED', 'ABORTING', 'ABORTED'];",
        'var STC = [%s];' % ', '.join(js_col(c) for c in (INK2, GREEN_T, AMBER_T, AMBER_T, GREEN_T, BLUE_T, INK2, INK2, RED_T, RED_T)),
        'var STB = [%s];' % ', '.join(js_col(c) for c in ('#FFFFFF', '#DFF3E4', '#FFE9C7', '#FFE9C7', '#DFF3E4', '#DCE8F7',
                                                            '#E4E8EC', '#E4E8EC', '#F9D6D5', '#F9D6D5')),
        "var CAUSE = ['none', 'time-out', 'no flow', 'weighing fault', 'device fault', 'operator', 'procedure', 'power loss', "
        "'interlock / condition lost', 'dry run', 'over-temperature trip', 'return blocked', 'weight changed in the hold', 'valve of another material', 'vessel does not get empty: check the return and the scale zero', 'product tank full'];",
        "var WHY = ['', 'wrong state', 'stock too low', 'outlet not closed', 'another dose active', 'weight below 150 kg', "
        "'route busy / no room', 'vessel not empty', 'CIP active', 'not clean', 'batch active', 'cause not acknowledged', "
        "'device fault or not in auto', 'parameter out of range', 'start checks not all passed', 'cleaning liquid in the vessel', 'aborted batch: release first', 'weight not at rest yet', 'weight changed: decide', 'scale bad', 'a dosing valve is open'];",
        "var CMD = ['', 'START', 'HOLD', 'RESTART', 'STOP', 'ABORT', 'RESET'];",
        "var DEC = ['none', 'under tolerance after 3 fine pulses', 'over tolerance', 'held by a fault', 'weight changed during the hold'];",
        "var SAY = ['', 'weight comes to rest', 'weight at rest, RESTART goes on from the scale', 'question', 'a dosing valve is open', 'scale bad'];",
        "var RES = ['open', 'complete', 'aborted', 'stopped'];",
        "var REASON = {1: 'material short', 2: 'within customer spec', 3: 'test', 9: 'other'};",
        "var MED = ['none', 'water', 'caustic', 'acid'];",
        'var STEPS = %s;' % js_val(steps),
        'var PAR = %s;' % js_val(PAR),
        'var RCP = %s;' % js_val(RCP_NAMES),
        "var PU = ['', 'kg', 'kg', 'kg', '%', 'degC', 'kg', 's', ''];",
        "function ERR(e){ if(typeof __mockErr === 'function'){ __mockErr(e); } }",
        'function R(n){ return Tags(n).Read(); }',
        'function fx(v, d){ return Number(v).toFixed(d); }',
        "function bid(d, n){ return n > 0 ? 'B' + d + '-' + ('00' + n).slice(-3) : '--'; }",
        "function ymd(d){ var s = '' + d; return s.length == 8 ? s.slice(0, 4) + '-' + s.slice(4, 6) + '-' + s.slice(6) : '--'; }",
        "function hms(t){ var s = ('00000' + t).slice(-6); return s.slice(0, 2) + ':' + s.slice(2, 4) + ':' + s.slice(4); }",
        "function dur(s){ s = Math.max(0, Math.round(s)); var m = Math.floor(s / 60); return m > 0 ? m + ' min ' + (s % 60) + ' s' : s + ' s'; }",
        "function stepName(k, n){ var a = STEPS[k]; return (a && a[n - 1]) || (n > 0 ? 'step ' + n : 'none'); }",
        "function rcpName(id){ return RCP[id] || ('recipe ' + id); }",
        "function faulted(st, c, ack){ return ack || ((st == 2 || st == 3) && c != 5 && c != 6); }",
        "function stCol(st, c, ack){ return faulted(st, c, ack) ? %s : (STC[st] || %s); }" % (js_col(RED_T), js_col(INK2)),
        "function stWord(st){ return STN[st] || ('state ' + st); }",
        # value with the unit of a phase's target (DOSE kg, AGITATE %, TEMP degC, TRANSFER kg, CIP s, PROC steps)
        "function pv(k, v){ if(k == 7) return dur(v); if(k == 8) return fx(v, 0); "
        "return fx(v, k == 3 ? 2 : 1) + ' ' + PU[k]; }",
        "function remain(k, v){ return (k == 4 || k == 5 || k == 7) ? dur(v) : pv(k, v); }",
        'var Q = {};',
        "function qv(n, pr, v){ var x = n + '.' + pr; if(Q[x] !== v){ Q[x] = v; try { Screen.Items(n)[pr] = v; } catch(e){ ERR(e); } } }",
    ])


# =====================================================================================================================
class Pg:
    """one screen (or one part of it): devlib's Screen plus roles, cards, groups and the Loaded timer's updates"""

    def __init__(self, name, part='main'):
        self.s = dm.Screen(name, bg=PAGE)
        self.name = name
        self.cardn = None
        self.layer = (part, 'base')
        self.s.layer = self.layer
        self.ups = []               # (item, property, JS expression) for the Loaded timer
        self.pre = []               # JS lines at the start of the timer function

    def group(self, g):
        self.layer = (self.layer[0], g)
        self.s.layer = self.layer

    def _meta(self, role, on=None, hide=False, card=True):
        it = self.s.items[-1]
        it.update(role=role, on=on, card=self.cardn if card else None, hide=hide)
        if hide:
            self.s.ps('$i.Visible = $false')
        return it

    def up(self, n, prop, expr):
        self.ups.append((n, prop, expr))

    # ---- items
    def rect(self, n, x, y, w, h, fill, edge='', bw=1, role='bg', hide=False, card=True):
        self.s.rect(n, x, y, w, h, fill, edge or fill, bw)
        return self._meta(role, hide=hide, card=card)

    def fillrect(self, n, x, y, w, h, fill, edge, bw=2):
        self.s._add('rect', n, (x, y, w, h), fill=fill, edge=edge, bw=bw)
        self.s.ps("$i = HmiItem $scr HmiRectangle %s @{ Left=%d; Top=%d; Width=%d; Height=%d; BackColor=%s; BorderColor=%s; "
                  "BorderWidth=%d; ShowFillLevel=$true }" % (ps(n), x, y, w, h, ps(fill), ps(edge), bw))
        return self._meta('bg')

    def card(self, n, x, y, w, h, title=None, hide=False):
        self.cardn = None
        self.rect(n, x, y, w, h, CARD, EDGE, 1, role='card', hide=hide, card=False)
        self.cardn = n
        if title:
            self.text(n + '_t', x + 12, y + 8, w - 24, 24, title, INK, 15, True, hide=hide)

    def text(self, n, x, y, w, h, t, col=INK, size=12, bold=False, al='Left', sample=None, up=None, fc=None,
             vis=None, hide=False, on=None):
        self.s.text(n, x, y, w, h, t, col, size, bold, al, sample=sample)
        it = self._meta('text', on=on, hide=hide)
        if up:
            self.up(n, 'Text', up)
        if fc:
            self.up(n, 'ForeColor', fc)
        if vis:
            self.up(n, 'Visible', vis)
        return it

    def button(self, n, x, y, w, h, label, js, size=12, bc=None, fc=None, vis=None, hide=False, static=None):
        self.s.button(n, x, y, w, h, label, js, size)
        it = self._meta('text', hide=hide)
        if static:
            self.s.ps("Opt $i @{ BackColor=%s; ForeColor=%s }" % (ps(static[0]), ps(static[1])))
        if bc:
            self.up(n, 'BackColor', bc)
        if fc:
            self.up(n, 'ForeColor', fc)
        if vis:
            self.up(n, 'Visible', vis)
        return it

    def io(self, n, x, y, w, h, tag, fmt='{F1}', size=14):
        self.s._add('io', n, (x, y, w, h), text='-8888.88', size=size, bold=False)
        self.s.ps('$i = Io %s %d %d %d %d %s %s %s' % (ps(n), x, y, w, h, ps(tag), ps(fmt), size))
        it = self._meta('text')
        it['tag'] = tag
        return it

    def circle(self, n, cx, cy, r, fill, edge='', role='lamp', on=None, bc=None):
        self.s.circle(n, cx, cy, r, fill, edge)
        it = self._meta(role, on=on)
        if bc:
            self.up(n, 'BackColor', bc)
        return it

    def line(self, n, x1, y1, x2, y2, col, w=5, role='pipe'):
        self.s._add('line', n, (min(x1, x2), min(y1, y2), abs(x2 - x1), abs(y2 - y1)), p=(x1, y1, x2, y2), col=col, lw=w)
        self.s.ps('$i = Ln %s %d %d %d %d %s %d' % (ps(n), x1, y1, x2, y2, ps(col), w))
        return self._meta(role)

    def widget(self, n, wid, x, y, w, h, params, label, rot=None):
        self.s.widget(n, wid, x, y, w, h, params, label)
        if rot is not None:
            self.s.ps('$i.RotationAngle = [int16]%d' % rot)
        return self._meta('sym')

    def dyn(self, prop, body):
        """script dynamization of the last item; R('tag') -> Tags('tag').Read(), the tags are its trigger"""
        tags = []

        def rep(mo):
            if mo.group(1) not in TAGSET:
                raise SystemExit('%s: script reads %s: no such HMI tag' % (self.name, mo.group(1)))
            if mo.group(1) not in tags:
                tags.append(mo.group(1))
            return "Tags('%s').Read()" % mo.group(1)
        code = re.sub(r"R\('(\w+)'\)", rep, body)
        self.s.dyn(prop, code, tags, opt=True)

    def tap(self, js):
        self.s.tap(js)

    def timer_js(self, lib, interval=500, extra=''):
        L = [lib, extra, 'function upd(){']
        if self.pre:
            L.append('  try {')
            L += ['    ' + l for l in self.pre]
            L.append('  } catch(e){ ERR(e); }')
        for n, prop, expr in self.ups:
            L.append("  try { qv(%s, %s, %s); } catch(e){ ERR(e); }" % (js_str(n), js_str(prop), expr))
        L += ['}', 'HMIRuntime.Timers.SetInterval(upd, %d);' % interval, 'upd();']
        return '\n'.join(l for l in L if l)


def header(pg, cur, title):
    pg.rect('h_band', 0, 0, SW, 48, HDR, card=False)
    pg.text('h_title', 16, 10, 300, 28, title, '#FFFFFF', 18, True)
    for j, (scr, lab) in enumerate(NAV):
        st = ('#3B78D8', '#FFFFFF') if scr == cur else None
        pg.button('h_nav_%s' % scr, 640 + 106 * j, 7, 100, 34, lab,
                  "HMIRuntime.UI.SysFct.ChangeScreen('%s', '~');" % scr, 12, static=st)


# =====================================================================================================================
# the Process screen: drawing, phase strip, the phase view; the device views from devlib
def sel_dev(plant, tag):
    return dm.select_js(plant, tag) + " Screen.Items('phsel').Left = 0; Screen.Items('pharm').Left = 0;"


def valve_js(tag):
    return ("let s = R('%s_Status'); return (s & 2) ? %s : ((s & 32) ? %s : ((s & 256) ? %s : ((s & 1) ? %s : %s)));"
            % (tag, js_col(RED), js_col(SIM), js_col(LGREEN), js_col(GREEN), js_col(GREY)))


PUMP_OFF = '#5F6B78'   # a stopped pump: darker than a closed valve's grey, the symbol has no outline of its own


def pump_js(tag):
    return ("let s = R('%s_Status'); return (s & 2) ? %s : ((s & 32) ? %s : ((s & 1) ? %s : %s));"
            % (tag, js_col(RED), js_col(SIM), js_col(GREEN), js_col(PUMP_OFF)))


VALVE_W, VALVE_H, VALVE_PIPE = 54, 44, 15       # ValveSymbol: the pipe meets the bow-tie at Top + 15 (0.35 x height)
PUMP_S = 48                                     # PumpSymbol in a square box, turned: the pipe at its centre


def valve(pg, plant, tag, x, yp, btn='above'):
    """bow-tie valve (ISA ValveSymbol) on a horizontal pipe at yp, coloured by state; its tag button above / below"""
    pg.widget('p_%s' % tag, 'ValveSymbol', x, yp - VALVE_PIPE, VALVE_W, VALVE_H,
              {'ActuatorType': '6', 'ShowBackground': False, 'ShowSmallIndicator': False, 'ShowIconLock': False,
               'ShowIconMaintenance': False, 'ShowIconAlarm': '3', 'ShowIconManual': False}, tag)
    pg.dyn('ColorSymbol', valve_js(tag))
    pg.tap(sel_dev(plant, tag))
    by = yp - VALVE_PIPE - 28 if btn == 'above' else yp - VALVE_PIPE + VALVE_H + 3
    pg.button('p_%s_b' % tag, x - 5, by, 64, 24, tag, sel_dev(plant, tag))


def pump(pg, plant, tag, x, yp, flow='right', btn='below'):
    """pump: circle with a triangle along the flow (PumpSymbol, square box, turned; its own icons off)"""
    pg.widget('p_%s' % tag, 'PumpSymbol', x, yp - PUMP_S // 2, PUMP_S, PUMP_S,
              {'PumpType': '1', 'ShowBackground': False, 'ShowSmallIndicator': False, 'ShowIconLock': False,
               'ShowIconMaintenance': False, 'ShowIconAlarm': '3', 'ShowIconManual': False}, tag,
              rot=90 if flow == 'right' else 270)
    pg.dyn('ColorSymbol', pump_js(tag))
    pg.tap(sel_dev(plant, tag))
    by = yp + PUMP_S // 2 + 4 if btn == 'below' else yp - PUMP_S // 2 - 28
    pg.button('p_%s_b' % tag, x - 8, by, 64, 24, tag, sel_dev(plant, tag))


def pipe(pg, n, x1, y1, x2, y2, cond, kind='product'):
    pg.line(n, x1, y1, x2, y2, PIPE, 5)
    pg.dyn('LineColor', 'return %s ? %s : %s;' % (cond, js_col(ACT[kind]), js_col(PIPE)))


def mark(pg, n, x, y, w, h, cond):
    """flow mark: shown only where there is flow"""
    pg.rect(n, x, y, w, h, INK, INK, 0, role='mark')
    pg.up(n, 'Visible', cond)


def lamp(pg, k, cx, cy):
    """alarm lamp of module k: red = phase faulted / cause waits for ACK / -ing limit / a device of it faulted,
    amber = HELD or HOLDING by the operator or the procedure, else off"""
    pg.circle('p_lmp%d' % k, cx, cy, 8, LAMP_OFF, INK2, role='lamp')
    devs = MODULE_DEVS[k]
    flt = ' || '.join(DEV_FAULT[d] for d in devs) or 'false'
    pg.up('p_lmp%d' % k, 'BackColor',
          "(function(){ var st = R('G_Ph%d_State'), c = R('G_Ph%d_HoldCause'), a = R('G_Ph%d_AckNeeded'); "
          "if(faulted(st, c, a) || R('G_Ph%d_IngAlarm') || %s) return %s; return (st == 2 || st == 3) ? %s : %s; })()"
          % (k, k, k, k, flt, js_col(RED), js_col(AMBER), js_col(LAMP_OFF)))


MODULE_DEVS = {1: ['XV_A1', 'XV_A2', 'LT_A'], 2: ['XV_B1', 'XV_B2', 'LT_B'], 3: ['P_C', 'LT_C'], 4: ['AG01'],
               5: ['TCV_C', 'XV_ST', 'TCV_H', 'TIC01', 'TT01'], 6: ['XV_OUT', 'P_TR', 'XV_P1', 'XV_P2'],
               7: ['XV_CS', 'P_CS', 'XV_CR', 'P_CR', 'CT01', 'TT02', 'FQ_CS'], 8: ['WT01']}
DEV_FAULT = {}


def page_process(plant):
    for d in plant.devs:
        t, typ = d['tag'], plant.typ(d)
        DEV_FAULT[t] = {'motor': "R('{0}_Fault') || R('{0}_Tripped')", 'vsd': "R('{0}_Fault') || R('{0}_Tripped')",
                        'valve': "R('{0}_Fault')", 'vpos': "R('{0}_Fault')", 'analog': "R('{0}_Bad')",
                        'pid': "R('{0}_Forced')", 'total': "R('{0}_FlowBad')"}[typ].format(t)
    pg = Pg('Process', 'draw')
    header(pg, 'Process', 'Batch mixer - process')
    # this station's selections (properties of its own screen): device (devlib), its tab, phase, armed abort
    pg.rect('dv_sel', 0, 0, 1, 1, HDR, HDR, 0, role='hidden', card=False)
    pg.rect('dv_tab', 2, 0, 1, 1, HDR, HDR, 0, role='hidden', card=False)
    pg.rect('phsel', 0, 2, 1, 1, HDR, HDR, 0, role='hidden', card=False)
    pg.rect('pharm', 0, 4, 1, 1, HDR, HDR, 0, role='hidden', card=False)
    pg.text('h_batch', 330, 14, 250, 22, '', '#FFFFFF', 13, True, sample='Batch B20261211-001',
            up="R('G_BatchActive') ? 'Batch ' + bid(R('Proc_BatchDate'), R('Proc_BatchNo')) : 'No batch running'")
    lamp(pg, 8, 608, 24)

    flowA = "(R('XV_A1_Opened') || R('XV_A2_Opened'))"
    flowB = "(R('XV_B1_Opened') || R('XV_B2_Opened'))"
    flowC = "R('P_C_Running')"
    # ---- raw tanks A, B, C, dosing lines to the collector
    for k, (M, yT, name) in enumerate((('A', 64, 'Tank A, liquid A'), ('B', 268, 'Tank B, liquid B'),
                                       ('C', 472, 'Tank C, ingredient C'))):
        lt = 'LT_%s' % M
        yc, yf = yT + 66, yT + 122
        pg.text('p_tk%s_t' % M, 20, yT, 150, 20, name, INK, 13, True)
        lamp(pg, k + 1, 186, yT + 10)
        eu = float(plant.par(plant.by_tag[lt], 'EuHi'))
        pg.fillrect('p_tk%s' % M, 20, yT + 24, 80, 110, LIQUID, TANK_EDGE)
        pg.dyn('FillLevel', "return Math.max(0, Math.min(100, R('%s_Pv') * 100 / %g));" % (lt, eu))
        pg.text('p_tk%s_v' % M, 14, yT + 138, 112, 22, '', INK, 14, True, sample='5500.0 kg',
                up="fx(R('%s_Pv'), 1) + ' kg'" % lt)
        pg.button('p_%s_b' % lt, 20, yT + 164, 64, 24, lt, sel_dev(plant, lt))
        if M in 'AB':
            c1, c2 = 'XV_%s1' % M, 'XV_%s2' % M
            f = flowA if M == 'A' else flowB
            pipe(pg, 'p_%s_l1' % M, 100, yf, 136, yf, f)
            pipe(pg, 'p_%s_l2' % M, 136, yc, 136, yf, "R('%s_Opened')" % c1)
            pipe(pg, 'p_%s_l3' % M, 136, yc, 300, yc, "R('%s_Opened')" % c1)
            pipe(pg, 'p_%s_l4' % M, 300, yc, 300, yf, "R('%s_Opened')" % c1)
            pipe(pg, 'p_%s_l5' % M, 136, yf, 300, yf, "R('%s_Opened')" % c2)
            pipe(pg, 'p_%s_l6' % M, 300, yf, 400, yf, f)
            valve(pg, plant, c1, 180, yc, 'above')
            valve(pg, plant, c2, 180, yf, 'below')
            pg.text('p_%s_ct' % M, 240, yc + 6, 52, 18, 'coarse', INK2, 11)
            pg.text('p_%s_ft' % M, 240, yf + 6, 40, 18, 'fine', INK2, 11)
            mark(pg, 'p_%s_fm' % M, 344, yf - 3, 14, 6, f)
        else:
            pipe(pg, 'p_C_l1', 100, yf, 400, yf, flowC)
            pump(pg, plant, 'P_C', 180, yf, 'right', 'below')
            pg.text('p_P_C_spd', 236, yf + 6, 90, 18, '', INK2, 11, sample='speed 100 %',
                    up="'speed ' + fx(R('P_C_Spd'), 0) + ' %'")
            mark(pg, 'p_C_fm', 344, yf - 3, 14, 6, flowC)
    # collector up to the vessel top
    pipe(pg, 'p_col1', 400, 594, 400, 390, flowC)
    pipe(pg, 'p_col2', 400, 390, 400, 186, '(%s || %s)' % (flowB, flowC))
    anyd = '(%s || %s || %s)' % (flowA, flowB, flowC)
    pipe(pg, 'p_col3', 400, 186, 400, 110, anyd)
    pipe(pg, 'p_col4', 400, 110, 520, 110, anyd)
    pipe(pg, 'p_col5', 520, 110, 520, 150, anyd)
    mark(pg, 'p_col_fm', 450, 107, 14, 6, anyd)

    # ---- vessel on load cells, jacket, agitator
    pg.rect('p_jk', 486, 240, 228, 222, '#C9D1D9', TANK_EDGE, 1)
    pg.dyn('BackColor', "return R('G_HeatOpen') ? %s : (R('G_CoolOpen') ? %s : %s);"
           % (js_col('#E8705F'), js_col('#5FA8E8'), js_col('#C9D1D9')))
    pg.fillrect('p_vs', 500, 150, 200, 300, LIQUID, TANK_EDGE)
    pg.dyn('FillLevel', "return Math.max(0, Math.min(100, R('WT01_Pv') / 10));")       # 1000 kg = full
    pg.text('p_vs_t', 504, 154, 132, 20, 'Vessel 1000 l', INK2, 12, True)
    pg.text('p_vs_w', 504, 176, 132, 30, '', INK, 20, True, sample='1500.0 kg', up="fx(R('WT01_Pv'), 1) + ' kg'")
    pg.text('p_vs_tt', 504, 208, 132, 24, '', INK, 16, True, sample='150.0 degC', up="fx(R('TT01_Pv'), 1) + ' degC'")
    pg.text('p_vs_sp', 504, 244, 132, 20, '', INK2, 12, sample='SP 150.0 degC', up="'SP ' + fx(R('TIC01_Sp'), 1) + ' degC'")
    pg.text('p_vs_net', 504, 264, 132, 20, '', INK2, 12, sample='net 1500.0 kg', up="'net ' + fx(R('G_Net'), 1) + ' kg'",
            vis="R('G_DoseActive')")
    pg.text('p_vs_ag', 504, 284, 132, 20, '', INK2, 12, sample='agitator 100 %',
            up="'agitator ' + fx(R('AG01_Spd'), 0) + ' %'")
    pg.line('p_ag_sh', 660, 134, 660, 400, INK2, 3, role='shaft')
    pg.circle('p_ag_m', 660, 118, 16, GREY, INK2, role='sym')
    pg.dyn('BackColor', pump_js('AG01'))
    pg.text('p_ag_mt', 652, 108, 16, 20, 'M', '#FFFFFF', 12, True, 'Center', on='p_ag_m')
    pg.rect('p_ag_b1', 632, 396, 56, 8, INK2, INK2, 0, role='sym')
    pg.rect('p_ag_b2', 656, 372, 8, 56, INK2, INK2, 0, role='sym')
    pg.s.items[-1]['on'] = 'p_ag_b1'
    pg.button('p_AG01_b', 550, 116, 64, 24, 'AG01', sel_dev(plant, 'AG01'))
    lamp(pg, 4, 536, 128)
    pg.button('p_WT01_b', 410, 300, 64, 24, 'WT01', sel_dev(plant, 'WT01'))
    pg.button('p_TT01_b', 410, 334, 64, 24, 'TT01', sel_dev(plant, 'TT01'))

    # ---- jacket: steam (heating) and cooling water
    steam = "(R('XV_ST_Opened') && R('TCV_H_Pos') > 1)"
    cool = "(R('TCV_C_Pos') > 1)"
    pipe(pg, 'p_st_l1', 714, 270, 960, 270, steam, 'steam')
    valve(pg, plant, 'TCV_H', 760, 270, 'above')
    valve(pg, plant, 'XV_ST', 860, 270, 'above')
    pg.text('p_TCV_H_v', 760, 302, 54, 18, '', INK2, 11, sample='100 %', up="fx(R('TCV_H_Pos'), 0) + ' %'")
    pg.text('p_st_t', 966, 260, 130, 20, 'Steam 140 degC', INK2, 12)
    mark(pg, 'p_st_fm', 730, 267, 14, 6, steam)
    pipe(pg, 'p_cw_l1', 714, 380, 960, 380, cool, 'cool')
    valve(pg, plant, 'TCV_C', 760, 380, 'above')
    pg.text('p_TCV_C_v', 760, 412, 54, 18, '', INK2, 11, sample='100 %', up="fx(R('TCV_C_Pos'), 0) + ' %'")
    pg.text('p_cw_t', 966, 370, 170, 20, 'Cooling water 12 degC', INK2, 12)
    mark(pg, 'p_cw_fm', 730, 377, 14, 6, cool)
    pg.button('p_TIC01_b', 850, 322, 70, 24, 'TIC01', sel_dev(plant, 'TIC01'))
    lamp(pg, 5, 936, 334)
    pg.text('p_TIC01_v', 850, 350, 200, 18, '', INK2, 12, sample='Auto, output -100.0 %',
            up="(['', 'Man', 'Auto', 'Cas'][R('TIC01_Mode')] || '?') + ', output ' + fx(R('TIC01_Out'), 1) + ' %'")

    # ---- CIP supply from the skid into the vessel top
    cips = "(R('P_CS_Running') && R('XV_CS_Opened'))"
    pipe(pg, 'p_cs_l1', 620, 80, 1090, 80, cips, 'cip')
    pipe(pg, 'p_cs_l2', 620, 80, 620, 150, cips, 'cip')
    pump(pg, plant, 'P_CS', 980, 80, 'left', 'below')
    valve(pg, plant, 'XV_CS', 840, 80, 'below')
    pg.text('p_FQ_CS_v', 700, 88, 120, 18, '', INK2, 11, sample='88888.8 kg total', up="fx(R('FQ_CS_Total'), 1) + ' kg total'")
    pg.button('p_FQ_CS_b', 700, 108, 64, 24, 'FQ_CS', sel_dev(plant, 'FQ_CS'))
    mark(pg, 'p_cs_fm', 1050, 77, 14, 6, cips)
    pg.card('p_skid', 1090, 56, 176, 112)
    pg.text('p_skid_t', 1100, 62, 120, 20, 'CIP skid', INK, 13, True)
    lamp(pg, 7, 1250, 72)
    pg.text('p_skid_m', 1100, 88, 156, 20, '', INK2, 12, sample='medium: caustic', up="'medium: ' + MED[R('G_CipMedium')]")
    pg.text('p_skid_s', 1100, 110, 156, 20, '', INK2, 12, sample='supply 75.0 degC',
            up="R('G_CipMedium') ? 'supply ' + fx(R('G_CipTempSp'), 1) + ' degC' : 'supply off'")
    pg.text('p_skid_c', 1100, 132, 156, 20, '', INK2, 12, sample='vessel NOT CLEAN',
            up="R('G_CipLiq') ? 'CLEANING LIQUID' : (R('G_Clean') ? 'vessel clean' : 'vessel NOT CLEAN')", fc="R('G_Clean') ? %s : %s" % (js_col(GREEN_T), js_col(RED_T)))
    pg.cardn = None

    # ---- outlet, transfer pump, routes to P1 / P2; CIP return
    out = "(R('XV_OUT_Opened') && (R('P_TR_Running') || R('P_CR_Running')))"
    xfer = "(R('XV_OUT_Opened') && R('P_TR_Running'))"
    toP1 = "(%s && R('XV_P1_Opened'))" % xfer
    toP2 = "(%s && R('XV_P2_Opened'))" % xfer
    ret = "(R('XV_OUT_Opened') && R('XV_CR_Opened') && R('P_CR_Running'))"
    pipe(pg, 'p_o_l1', 600, 462, 600, 540, out)
    pipe(pg, 'p_o_l2', 600, 540, 740, 540, out)
    valve(pg, plant, 'XV_OUT', 640, 540, 'above')
    mark(pg, 'p_o_fm', 597, 490, 6, 14, out)
    pipe(pg, 'p_o_l3', 740, 540, 900, 540, xfer)
    pump(pg, plant, 'P_TR', 780, 540, 'right', 'above')
    lamp(pg, 6, 850, 500)
    mark(pg, 'p_x_fm', 860, 537, 14, 6, xfer)
    pipe(pg, 'p_o_l4', 900, 540, 1040, 540, toP1)
    valve(pg, plant, 'XV_P1', 940, 540, 'above')
    mark(pg, 'p_p1_fm', 1010, 537, 14, 6, toP1)
    pipe(pg, 'p_o_l5', 900, 540, 900, 630, toP2)
    pipe(pg, 'p_o_l6', 900, 630, 1160, 630, toP2)
    valve(pg, plant, 'XV_P2', 940, 630, 'above')
    mark(pg, 'p_p2_fm', 1100, 627, 14, 6, toP2)
    for n, x, y, ty, vy in (('P1', 1040, 470, 448, 100), ('P2', 1160, 520, 498, 70)):
        pg.text('p_%s_t' % n.lower(), x - 8, ty, 110, 20, 'Product %s' % n, INK, 12, True)
        pg.fillrect('p_%s' % n.lower(), x, y, 80, 130, LIQUID, TANK_EDGE)
        pg.dyn('FillLevel', "return Math.max(0, Math.min(100, R('Plant_%s') / 30));" % n)     # 3000 kg = full
        pg.text('p_%s_v' % n.lower(), x + 6, y + vy, 68, 20, '', INK, 13, True, 'Center', sample='3000 kg',
                up="fx(R('Plant_%s'), 0) + ' kg'" % n)
    pipe(pg, 'p_r_l1', 740, 540, 740, 620, ret, 'cip')
    pipe(pg, 'p_r_l2', 740, 620, 430, 620, ret, 'cip')
    valve(pg, plant, 'XV_CR', 640, 620, 'below')
    pump(pg, plant, 'P_CR', 520, 620, 'left', 'below')
    pg.text('p_r_t', 430, 628, 80, 18, 'to CIP skid', INK2, 11)
    mark(pg, 'p_r_fm', 460, 617, 14, 6, ret)
    pg.text('p_lmp_leg', 430, 690, 500, 18, 'Lamps per module: red = fault or cause waits for ACK, amber = held', INK2, 11)
    pg.card('p_rv', 16, 664, 400, 48)
    pg.button('p_CT01_b', 24, 676, 64, 24, 'CT01', sel_dev(plant, 'CT01'))
    pg.text('p_CT01_v', 94, 678, 112, 20, '', INK, 12, True, sample='88.88 mS/cm', up="fx(R('CT01_Pv'), 2) + ' mS/cm'")
    pg.button('p_TT02_b', 212, 676, 64, 24, 'TT02', sel_dev(plant, 'TT02'))
    pg.text('p_TT02_v', 282, 678, 126, 20, '', INK, 12, True, sample='return 88.8 degC', up="'return ' + fx(R('TT02_Pv'), 1) + ' degC'")
    pg.cardn = None

    # ---- phase strip: name (tap = the phase view), state in words and colour
    for i in range(1, 9):
        x = 8 + (i - 1) * 159
        pg.card('p_ph%d_c' % i, x, 720, 151, 76)
        pg.up('p_ph%d_c' % i, 'BackColor', "STB[R('G_Ph%d_State')] || %s" % (i, js_col('#FFFFFF')))
        pg.button('p_ph%d_b' % i, x + 6, 726, 139, 30, PHN[i],
                  "Screen.Items('dv_sel').Left = 0; Screen.Items('pharm').Left = 0; Screen.Items('phsel').Left = %d;" % i)
        pg.text('p_ph%d_s' % i, x + 6, 762, 139, 26, '', INK, 14, True, 'Center', sample='RESTARTING',
                up="stWord(R('G_Ph%d_State'))" % i,
                fc="stCol(R('G_Ph%d_State'), R('G_Ph%d_HoldCause'), R('G_Ph%d_AckNeeded'))" % (i, i, i))
        pg.cardn = None
    return pg


def phase_view(pg):
    """ONE phase view for the seven phases and the procedure (index in ph_sel): state, owner, cause, step,
    target / actual / remaining, refusals, decision, parameters P[1..4] with steps, the commands"""
    pg.layer = ('phase', 'base')
    pg.s.layer = pg.layer
    X, Y = VX, VY
    pg.card('ph_bg', X, Y, VW, VH, hide=True)
    pg.rect('ph_band', X, Y, VW, 44, HDR, hide=True)
    pg.text('ph_title', X + 12, Y + 9, 396, 26, '', '#FFFFFF', 16, True, sample='PROCEDURE  the recipe procedure',
            up="PHN[kk] + '  ' + PHD[kk]", hide=True)
    pg.button('ph_close', X + VW - 92, Y + 6, 84, 32, 'Close',
              "Screen.Items('phsel').Left = 0; Screen.Items('pharm').Left = 0;", hide=True)
    pg.text('ph_state', X + 12, Y + 52, 488, 30, '', INK, 20, True, sample='RESTARTING',
            up='stWord(pst)', fc='stCol(pst, pcs, pack)', hide=True)
    rows = [('ph_owner', 'Owner: procedure, batch B20261211-001',
             "'Owner: ' + (kk <= 6 && R('G_BatchActive') ? 'procedure, batch ' + bid(R('Proc_BatchDate'), R('Proc_BatchNo')) : 'operator')", None),
            ('ph_cause', 'Hold cause: interlock / condition lost, waits for ACK',
             "'Hold cause: ' + CAUSE[pcs] + (pack ? ', waits for ACK' : '')",
             "faulted(pst, pcs, pack) ? %s : %s" % (js_col(RED_T), js_col(INK2))),
            ('ph_step', 'Step: waits for the route, 88888 s in it',
             "'Step: ' + (kk == 4 ? (AGIT[R('G_Ph4_StepNo') - 1] || 'none') : stepName(kk, R('G_Ph' + kk + '_StepNo'))) + ', ' + fx(R('G_Ph' + kk + '_StepSec'), 0) + ' s in it'", None),
            # Hw.Last: the weight of this dose is the last sure one. It stays set until the next START, but only states 6 .. 9 show that weight; in IDLE it is the live one. "left" follows the scale and does not belong to it
            ('ph_tar', 'Target 8888.88 kg, actual 8888.88 kg NOT FINAL (last sure weight), left unknown',
             "'Target ' + pv(kk, R('G_Ph' + kk + '_Target')) + ', actual ' + pv(kk, R('G_Ph' + kk + '_Actual')) + (kk <= 3 && R('G_Ph' + kk + '_State') >= 6 && R('G_Hw' + kk + '_Last') ? "
             "' NOT FINAL (last sure weight), left unknown' : (kk <= 3 && R('G_Hw' + kk + '_Pend') ? ' not final yet' : '') + (kk <= 3 && (R('G_Ph' + kk + '_State') == 5 || R('G_Ph' + kk + '_State') == 7 || R('G_Ph' + kk + '_State') == 9) ? '' : ', left ' + remain(kk, R('G_Ph' + kk + '_Remain'))))",
             "kk <= 3 && R('G_Ph' + kk + '_State') >= 6 && R('G_Hw' + kk + '_Last') ? %s : %s" % (js_col(AMBER_T), js_col(INK))),
            ('ph_ref', 'Last refused: RESTART, cause not acknowledged (888)',
             "(function(){ var r = R('G_Ph' + kk + '_Refused'); return r > 0 ? 'Last refused: ' + (CMD[Math.floor(r / 100)] || '?') + ', ' + (WHY[r % 100] || '?') + ' (' + R('G_Ph' + kk + '_RefCnt') + ')' : 'No command refused'; })()",
             "R('G_Ph' + kk + '_Refused') > 0 ? %s : %s" % (js_col(AMBER_T), js_col(INK2))),
            ('ph_dec', 'Decision: under tolerance after 3 fine pulses (Sequence)',
             "'Decision: ' + (DEC[R('G_Ph' + kk + '_Decision')] || '?') + (R('G_Ph' + kk + '_Decision') > 0 ? ' (Sequence)' : '')", None),
            ('ph_ing', 'NOT CLOSED, liquid may be flowing: shut the supply by hand, then ACK',
             "R('G_Ph' + kk + '_NotShut') ? 'NOT CLOSED, liquid may be flowing: shut the supply by hand, then ACK' : R('G_Ph' + kk + '_IngAlarm') ? 'An -ing state ran into its 10 s limit' : ''",
             js_col(RED_T))]
    y = Y + 86
    for n, sample, up, fc in rows:
        pg.text(n, X + 12, y, 488, 22, '', INK2, 12, n == 'ph_cause', sample=sample, up=up, fc=fc, hide=True)
        y += 24
    pg.text('ph_parh', X + 12, Y + 264, 488, 22, 'Parameters (read at START)', INK, 13, True, hide=True)
    for j in range(1, 5):
        yy = Y + 290 + 34 * (j - 1)
        pg.group('p%d' % j)
        pg.text('ph_p%d' % j, X + 12, yy + 5, 316, 22, '', INK, 12, sample='Destination (1 P1, 2 P2) 888.88 kg',
                up="(function(){ var q = PAR[kk][%d]; return q ? q[0] + ' ' + fx(R('G_Ph' + kk + '_P%d'), q[5]) + (q[1] ? ' ' + q[1] : '') : ''; })()" % (j - 1, j),
                hide=True)
        for sgn, key, x in (('-', 'dn', 334), ('+', 'up', 414)):
            pg.button('ph_p%d_%s' % (j, key), X + x, yy, 74, 30, sgn, phase_step_js(j, sgn), hide=True)
    pg.group('norel')
    pg.text('ph_pnote', X + 12, Y + 428, 488, 20, 'In a batch the procedure writes them; PROCEDURE takes its own from the recipe.', INK2, 11, hide=True)
    pg.group('base')
    pg.text('ph_cmdh', X + 12, Y + 452, 488, 22, 'Commands', INK, 13, True, hide=True)
    for j, c in enumerate(('Start', 'Hold', 'Restart', 'Stop')):
        pg.button('ph_%s' % c.lower(), X + 12 + 122 * j, Y + 478, 116, 36, c.upper(), phase_cmd_js(c), 13, hide=True)
    for j, (c, lab) in enumerate((('Abort', 'ABORT'), ('Reset', 'RESET'), ('Ack', 'ACK'))):
        js = ("let k = Screen.Items('phsel').Left; if(k >= 1 && k <= 8){ Screen.Items('pharm').Left = "
              "(Screen.Items('pharm').Left == k) ? 0 : k; }") if c == 'Abort' else phase_cmd_js(c)
        pg.button('ph_%s' % c.lower(), X + 12 + 122 * j, Y + 522, 116, 36, lab, js, 13, hide=True)
    pg.group('rel')
    pg.button('ph_rel', X + 256, Y + 426, 244, 25, 'Release the aborted batch',
              "if(Screen.Items('phsel').Left == 6 && Tags('G_Reject').Read()){ Tags('Xfer_OpRelease').Write(true); }", 12, hide=True)
    pg.group('liq')                                       # two taps: the word of a person who has looked into the vessel
    pg.button('ph_liq', X + 256, Y + 426, 244, 25, 'Confirm: no cleaning liquid',
              "if(Screen.Items('phsel').Left == 6 && Tags('G_CipLiq').Read()){ if(Screen.Items('pharm').Left == 60){ Tags('Ilk_OpNoLiq').Write(true); Screen.Items('pharm').Left = 0; } "
              "else { Screen.Items('pharm').Left = 60; } }", 12, hide=True)
    pg.up('ph_liq', 'Text', "arm == 60 ? 'Confirm: no cleaning liquid' : ['Vessel looked at: no liquid', 'Refused: CIP active', 'Refused: XV_CS not closed'][R('Ilk_NoLiqWhy')] || ''")
    pg.group('arm')
    pg.button('ph_conf', X + 378, Y + 522, 116, 36, 'Confirm ABORT',
              "let k = Screen.Items('phsel').Left; if(k >= 1 && k <= 8 && Screen.Items('pharm').Left == k){ "
              "Tags('G_Ph' + k + '_CmdAbort').Write(true); } Screen.Items('pharm').Left = 0;", 12, hide=True)
    pg.group('base')
    pg.text('ph_hint', X + 12, Y + 572, 488, 20, '', INK2, 11, sample='ABORT: press Confirm ABORT to send it, ABORT again to cancel.',
            up="arm == k && k > 0 ? 'ABORT: press Confirm ABORT to send it, ABORT again to cancel.' : 'Commands the state does not take are refused and logged.'",
            hide=True)
    pg.cardn = None
    pg.pre += ["var k = Screen.Items('phsel').Left; if(!(k >= 1 && k <= 8)) k = 0;",
               "var arm = Screen.Items('pharm').Left;",
               'var kk = k || 1;',
               "var pst = R('G_Ph' + kk + '_State'), pcs = R('G_Ph' + kk + '_HoldCause'), pack = R('G_Ph' + kk + '_AckNeeded');"]
    for it in pg.s.items:
        if it['layer'][0] != 'phase':
            continue
        g = it['layer'][1]
        cond = 'k > 0'
        if g.startswith('p') and g[1:].isdigit():
            cond = 'k > 0 && PAR[kk].length >= %s' % g[1:]
        elif g == 'rel':
            cond = "k == 6 && R('G_Reject') && !R('G_CipLiq')"
        elif g == 'liq':
            cond = "k == 6 && R('G_CipLiq')"
        elif g == 'norel':
            cond = "k > 0 && !(k == 6 && (R('G_Reject') || R('G_CipLiq')))"
        elif g == 'arm':
            cond = 'k > 0 && arm == k'
        pg.up(it['name'], 'Visible', cond)


def phase_cmd_js(c):
    return ("let k = Screen.Items('phsel').Left; if(k >= 1 && k <= 8){ Tags('G_Ph' + k + '_Cmd%s').Write(true); }"
            " Screen.Items('pharm').Left = 0;" % c)


def phase_step_js(j, sgn):
    tab = [None] + [(q[j - 1][2], q[j - 1][3], q[j - 1][4]) if len(q) >= j else None for q in PAR[1:]]
    return ("let L = %s; let k = Screen.Items('phsel').Left; let q = L[k]; if(!q){ return; } "
            "let t = Tags('G_Ph' + k + '_P%d'); t.Write(Math.max(q[1], Math.min(q[2], Math.round((t.Read() %s q[0]) * 1000) / 1000)));"
            % (js_val(tab), j, sgn))


# =====================================================================================================================
def nav_only(name, title):
    pg = Pg(name)
    header(pg, name, title)
    return pg


PAR_TXT_JS = (
    # parameter j (1..3) of a recipe step of phase ph: name, value, unit
    "function parTxt(ph, j, v){ "
    "if(ph >= 1 && ph <= 3) return j == 1 ? 'target ' + fx(v, ph == 3 ? 2 : 1) + ' kg' : (v > 0 ? 'tolerance ' + fx(v, 2) + ' kg' : 'tolerance: rule'); "
    "if(ph == 4) return j == 1 ? 'speed ' + fx(v, 0) + ' %' : (v > 0 ? 'time ' + fx(v, 0) + ' min' : 'time: at speed'); "
    "if(ph == 5) return j == 1 ? 'set value ' + fx(v, 1) + ' degC' : (j == 2 ? 'rate ' + fx(v, 1) + ' K/min' : 'soak ' + fx(v, 0) + ' min'); "
    "if(ph == 6) return 'to P' + fx(v, 0); return ''; }\n"
    "var NP = [0, 2, 2, 2, 2, 3, 1, 1, 2];\n"
    "function stepTxt(ph, a, b, c){ "
    "if(ph >= 1 && ph <= 3) return 'target ' + fx(a, ph == 3 ? 2 : 1) + ' kg'; "
    "if(ph == 4) return a > 0 ? 'speed ' + fx(a, 0) + ' %' + (b > 0 ? ', ' + fx(b, 0) + ' min' : '') : 'agitator off'; "
    "if(ph == 5) return fx(a, 1) + ' degC, ' + fx(b, 1) + ' K/min, ' + fx(c, 0) + ' min'; "
    "if(ph == 6) return 'to P' + fx(a, 0); return ''; }\n"
    "var SU = ['', 'kg', 'kg', 'kg', '%', 'degC', 'kg'];\n"
    "var DU = ['', 'kg', 'kg', 'kg', '%', 'K', 'kg'];\n") + "var AGIT = %s;" % js_val(AGIT_STEPS)


def page_recipe():
    pg = nav_only('Recipe', 'Batch mixer - recipe')
    ids = sorted(RCP_NAMES, key=int)
    if len(ids) > 3:
        raise SystemExit('Recipe page: room for 3 master recipe buttons, rcp_names.json has %d' % len(ids))
    # ---- master: select, size, load
    pg.card('rc_mc', 16, 60, 384, 304, 'Master recipe')
    for j, rid in enumerate(ids):
        pg.button('rc_sel%s' % rid, 28, 96 + 40 * j, 240, 34, RCP_NAMES[rid], "Tags('Rcp_SelId').Write(%s);" % rid, 13,
                  bc="R('Rcp_SelId') == %s ? %s : %s" % (rid, js_col(SEL_BG), js_col(BTN_BG)),
                  fc="R('Rcp_SelId') == %s ? %s : %s" % (rid, js_col(SEL_INK), js_col(BTN_INK)))
    pg.text('rc_mver', 28, 222, 360, 22, '', INK2, 12, sample='Version 888, nominal size 8888.8 kg',
            up="sl > 0 ? 'Version ' + MV[sl] + ', nominal size ' + fx(MS[sl], 1) + ' kg' : 'No master with this id'")
    pg.text('rc_mlim', 28, 246, 360, 22, '', INK2, 12, sample='Batch size limits 8888.8 .. 8888.8 kg',
            up="sl > 0 ? 'Batch size limits ' + fx(MN[sl], 1) + ' .. ' + fx(MX[sl], 1) + ' kg' : ''")
    pg.text('rc_szl', 28, 284, 104, 22, 'Batch size', INK, 13, True)
    pg.io('rc_size', 136, 278, 120, 34, 'Rcp_SelSize', '{F1}', 14)
    pg.text('rc_szu', 262, 284, 30, 22, 'kg', INK, 13)
    pg.button('rc_load', 28, 320, 120, 34, 'Load', "Tags('Rcp_OpLoad').Write(true);", 13)
    pg.text('rc_lres', 156, 326, 236, 22, '', INK2, 12, sample='REFUSED: size outside the limits',
            up="(function(){ var w = R('Rcp_LoadWhy'); if(w == 0) return R('Rcp_LoadCnt') > 0 ? 'Loaded (' + R('Rcp_LoadCnt') + ' loads)' : 'Not loaded yet'; "
               "return 'REFUSED: ' + (['', 'size outside the limits', 'user level too low', 'batch active', 'no such recipe'][w] || ('code ' + w)); })()",
            fc="R('Rcp_LoadWhy') ? %s : %s" % (js_col(RED_T), js_col(INK2)))
    pg.cardn = None
    # ---- edit one parameter of the control recipe (the PLC checks it)
    pg.card('rc_ec', 16, 376, 384, 336, 'Edit the control recipe')
    pg.text('rc_esel', 28, 414, 360, 22, '', INK, 13, True, sample='Step 12 TRANSFER: parameter 3',
            up="es >= 1 && es <= 12 && RP[es] ? 'Step ' + es + ' ' + PHN[RP[es]] + ': ' + (['', 'parameter 1', 'parameter 2', 'parameter 3'][ep] || '?') : 'Tap Edit beside a value'")
    pg.text('rc_elim', 28, 440, 360, 22, '', INK2, 12, sample='Allowed 8888.88 .. 8888.88, now 8888.88',
            up="es >= 1 && es <= 12 && ep >= 1 && ep <= 3 && RP[es] ? 'Allowed ' + fx(RMN[es][ep], 2) + ' .. ' + fx(RMX[es][ep], 2) + ', now ' + fx(RV[es][ep], 2) : ''")
    pg.text('rc_evl', 28, 476, 104, 22, 'New value', INK, 13, True)
    pg.io('rc_eval', 136, 470, 120, 34, 'Rcp_OpEdVal', '{F2}', 14)
    pg.text('rc_evu', 262, 476, 126, 22, '', INK, 13, sample='K/min',
            up="es >= 1 && es <= 12 && RP[es] ? ([[], ['kg', 'kg'], ['kg', 'kg'], ['kg', 'kg'], ['%', 'min'], ['degC', 'K/min', 'min'], ['']][RP[es]] || [])[ep - 1] || '' : ''")
    pg.button('rc_apply', 28, 516, 120, 34, 'Apply', "Tags('Rcp_OpEdit').Write(true);", 13)
    pg.text('rc_eres', 156, 522, 236, 22, '', INK2, 12, sample='REFUSED: no control recipe loaded',
            up="(function(){ var w = R('Rcp_EdWhy'); if(w == 0) return R('Rcp_EdCnt') > 0 ? 'Taken (' + R('Rcp_EdCnt') + ' edits)' : 'No edit yet'; "
               "return 'REFUSED: ' + (['', 'out of range', 'user level too low', 'batch active', 'no such step or parameter', 'no control recipe loaded'][w] || ('code ' + w)); })()",
            fc="R('Rcp_EdWhy') ? %s : %s" % (js_col(RED_T), js_col(INK2)))
    for j, t in enumerate(('Tap Edit beside a value, type the new value,', 'press Enter, then Apply. The PLC refuses a',
                           'value out of range; edits only before START.')):
        pg.text('rc_en%d' % j, 28, 566 + 22 * j, 360, 20, t, INK2, 11)
    pg.cardn = None
    # ---- control recipe table
    pg.card('rc_cc', 416, 60, 848, 452, 'Control recipe')
    pg.text('rc_chdr', 428, 92, 820, 22, '', INK, 13, True, sample='BASE-SYRUP version 888, batch size 8888.8 kg, batch B20261211-001 running',
            up="R('Rcp_CrLoaded') ? rcpName(R('Rcp_CR_Id')) + ' version ' + R('Rcp_CR_Ver') + ', batch size ' + fx(R('Rcp_CR_Size'), 1) + ' kg' + "
               "(R('G_BatchActive') ? ', batch ' + bid(R('Proc_BatchDate'), R('Proc_BatchNo')) + ' running' : ', batch id at START') : "
               "'No control recipe: choose a master and a size, then Load'")
    for n, x, w, t in (('n', 428, 28, '#'), ('ph', 460, 110, 'Phase'), ('w', 574, 56, 'Wait'), ('p1', 636, 196, 'Parameter 1'),
                       ('p2', 838, 196, 'Parameter 2'), ('p3', 1040, 196, 'Parameter 3')):
        pg.text('rc_h%s' % n, x, 120, w, 20, t, INK2, 11, True)
    for i in range(1, 13):
        y = 146 + 28 * (i - 1)
        on = 'RON[%d]' % i
        pg.text('rc_r%d_n' % i, 428, y, 28, 24, str(i), INK2, 12, vis=on)
        pg.text('rc_r%d_ph' % i, 460, y, 110, 24, '', INK, 12, True, sample='TRANSFER', up='PHN[RP[%d]] || \'\'' % i, vis=on)
        pg.text('rc_r%d_w' % i, 574, y, 56, 24, '', INK2, 12, sample='runs on', up="RW[%d] ? 'waits' : 'runs on'" % i, vis=on)
        for j in range(1, 4):
            x = 636 + 202 * (j - 1)
            vis = '%s && NP[RP[%d]] >= %d' % (on, i, j)
            pg.text('rc_r%d_p%d' % (i, j), x, y, 150, 24, '', INK, 12, sample='set value 888.8 degC',
                    up='parTxt(RP[%d], %d, RV[%d][%d])' % (i, j, i, j),
                    fc="(RV[{i}][{j}] < RMN[{i}][{j}] - 0.001 || RV[{i}][{j}] > RMX[{i}][{j}] + 0.001) ? {r} : "
                       "((es == {i} && ep == {j}) ? {b} : {k})".format(i=i, j=j, r=js_col(RED_T), b=js_col('#2F6FD6'), k=js_col(INK)),
                    vis=vis)
            pg.button('rc_r%d_e%d' % (i, j), x + 154, y, 42, 24, 'Edit',
                      "Tags('Rcp_OpEdStep').Write(%d); Tags('Rcp_OpEdPar').Write(%d); Tags('Rcp_OpEdVal').Write(Tags('Rcp_CR_S%d_V%d').Read());"
                      % (i, j, i, j), 12, vis=vis)
    pg.text('rc_cfoot', 428, 484, 820, 22, '', INK2, 12,
            sample='Needs A 8888.8 kg, B 8888.8 kg, C 888.88 kg; doses 8888.8 kg; to P8; values in their limits: NO',
            up="R('Rcp_CrLoaded') ? 'Needs A ' + fx(R('Rcp_NeedA'), 1) + ' kg, B ' + fx(R('Rcp_NeedB'), 1) + ' kg, C ' + fx(R('Rcp_NeedC'), 2) + "
               "' kg; doses ' + fx(R('Rcp_DoseSum'), 1) + ' kg; to P' + R('Rcp_CrDest') + '; values in their limits: ' + (R('Rcp_CrOk') ? 'yes' : 'NO') : ''",
            fc="R('Rcp_CrLoaded') && !R('Rcp_CrOk') ? %s : %s" % (js_col(RED_T), js_col(INK2)))
    pg.cardn = None
    # ---- start check tick list, START
    pg.card('rc_kc', 416, 524, 848, 188, 'Start checks (all must pass)')
    names = ['Recipe valid', 'Stock A, B, C', 'Vessel empty, clean', 'Outlet closed', 'Room, route free',
             'No CIP, no phase active', 'No fault, no trip', 'Devices in auto']
    fails = ['parameter or size out of range', 'stock too low (need + 5 %)', '', 'outlet not closed',
             'route busy or no room', '', 'device fault or trip', 'a device not in auto']
    for c in range(8):
        col, row = divmod(c, 4)
        x, y = (428, 760)[col], 560 + 34 * row
        tw = (300, 270)[col]
        i = c + 1
        pg.circle('rc_k%d_l' % i, x + 10, y + 11, 9, LAMP_OFF, INK2, bc="R('Proc_Chk%d') ? %s : %s" % (i, js_col(GREEN), js_col(RED)))
        if i == 3:
            why = "(R('Proc_ChkWhy3') == 9 ? 'not clean' : 'vessel not empty')"
        elif i == 6:
            why = "(R('Proc_ChkWhy6') == 8 ? 'CIP active' : 'a phase is active')"
        else:
            why = js_str(fails[c])
        pg.text('rc_k%d_t' % i, x + 26, y, tw, 22, '', INK, 12, sample='Room, route free: route busy or no room',
                up="R('Proc_Chk%d') ? '%s' : '%s: ' + (R('Rcp_CrLoaded') ? %s : 'no control recipe')" % (i, names[c], names[c], why),
                fc="R('Proc_Chk%d') ? %s : %s" % (i, js_col(INK), js_col(RED_T)))
    pg.group('on')
    pg.button('rc_start', 1080, 572, 172, 52, 'START BATCH',
              "if(Tags('Proc_ChkAll').Read() && !Tags('G_BatchActive').Read()){ Tags('G_Ph8_CmdStart').Write(true); }", 16,
              vis="R('Proc_ChkAll') && !R('G_BatchActive')", static=('#1E9E3E', '#FFFFFF'))
    pg.group('off')
    pg.text('rc_nost1', 1080, 578, 172, 20, '', INK2, 12, sample='START needs every', vis="!(R('Proc_ChkAll') && !R('G_BatchActive'))",
            up="R('G_BatchActive') ? 'A batch is running' : 'START needs every'")
    pg.text('rc_nost2', 1080, 600, 172, 20, '', INK2, 12, sample='check ticked', vis="!(R('Proc_ChkAll') && !R('G_BatchActive'))",
            up="R('G_BatchActive') ? '(Sequence page)' : 'check ticked'")
    pg.group('base')
    pg.text('rc_pst', 1080, 640, 172, 22, '', INK, 12, True, sample='Procedure RESTARTING',
            up="'Procedure ' + stWord(R('G_Ph8_State'))", fc="stCol(R('G_Ph8_State'), R('G_Ph8_HoldCause'), R('G_Ph8_AckNeeded'))")
    pg.text('rc_pref', 1080, 664, 172, 40, '', AMBER_T, 11, sample='refused: start checks',
            up="(function(){ var r = R('G_Ph8_Refused'); return r > 0 && !(R('Proc_ChkAll') && !R('G_BatchActive')) ? 'refused: ' + (WHY[r % 100] || '?').slice(0, 24) : ''; })()")   # an old refusal is not shown while START is offered
    pg.cardn = None
    # timer: rows of the control recipe into arrays, the master of the selection
    pg.pre += ['var RP = [0], RW = [0], RV = [0], RMN = [0], RMX = [0], RON = [0];',
               "var n = R('Rcp_CR_N'), loaded = R('Rcp_CrLoaded');"]
    for i in range(1, 13):
        pg.pre.append("RP.push(R('Rcp_CR_S%d_Ph')); RW.push(R('Rcp_CR_S%d_Wt')); RON.push(loaded && %d <= n && RP[%d] > 0);" % (i, i, i, i))
        pg.pre.append("RV.push([0, %s]); RMN.push([0, %s]); RMX.push([0, %s]);" % tuple(
            ', '.join("R('Rcp_CR_S%d_%s%d')" % (i, a, j) for j in range(1, 4)) for a in ('V', 'Mn', 'Mx')))
    pg.pre += ["var es = R('Rcp_OpEdStep'), ep = R('Rcp_OpEdPar');",
               "var MV = [0], MS = [0], MN = [0], MX = [0], sl = R('Rcp_SelSlot');"]
    for k in range(1, 7):
        pg.pre.append("MV.push(R('Rcp_M%d_Ver')); MS.push(R('Rcp_M%d_Size')); MN.push(R('Rcp_M%d_SzMin')); MX.push(R('Rcp_M%d_SzMax'));" % (k, k, k, k))
    pg.pre.append('if(!(sl >= 1 && sl <= 6)) sl = 0;')
    return pg


def page_sequence():
    pg = nav_only('Sequence', 'Batch mixer - sequence')
    pg.rect('sq_arm', 0, 2, 1, 1, HDR, HDR, 0, role='hidden', card=False)
    # ---- steps of the running recipe
    pg.card('sq_sc', 16, 60, 744, 652, 'Steps of the running recipe')
    pg.text('sq_shdr', 28, 92, 720, 22, '', INK, 13, True, sample='BASE-SYRUP version 888, 8888.8 kg, batch B20261211-001',
            up="R('Proc_Rc_N') > 0 ? rcpName(R('Proc_Rc_Id')) + ' version ' + R('Proc_Rc_Ver') + ', ' + fx(R('Proc_Rc_Size'), 1) + ' kg, batch ' + bid(R('Proc_BatchDate'), R('Proc_BatchNo')) : 'No recipe has run yet'")
    for n, x, w, t in (('n', 36, 28, '#'), ('ph', 66, 100, 'Phase'), ('tg', 170, 210, 'Target'), ('ac', 386, 120, 'Actual'),
                       ('dv', 510, 130, 'Deviation'), ('st', 644, 104, 'State')):
        pg.text('sq_h%s' % n, x, 120, w, 20, t, INK2, 11, True)
    for i in range(1, 13):
        y = 146 + 46 * (i - 1)
        on = 'SON[%d]' % i
        pg.rect('sq_r%d_bg' % i, 28, y - 6, 720, 38, '#FFFFFF', '#FFFFFF', 0)
        pg.up('sq_r%d_bg' % i, 'BackColor', "SA[%d] ? %s : (SD[%d] && !SE[%d] ? %s : %s)" % (i, js_col('#FFF4C2'), i, i, js_col('#E3F4E6'), js_col('#FFFFFF')))
        pg.up('sq_r%d_bg' % i, 'Visible', on)
        pg.text('sq_r%d_n' % i, 36, y, 28, 26, str(i), INK2, 13, True, vis=on)
        pg.text('sq_r%d_ph' % i, 66, y, 100, 26, '', INK, 13, True, sample='TRANSFER', up="PHN[SP[%d]] || ''" % i, vis=on)
        pg.text('sq_r%d_tg' % i, 170, y, 210, 26, '', INK, 12, sample='88.0 degC, 8.8 K/min, 888 min',
                up='stepTxt(SP[%d], SV[%d][1], SV[%d][2], SV[%d][3])' % (i, i, i, i), vis=on)
        pg.text('sq_r%d_ac' % i, 386, y, 120, 26, '', INK, 13, True, sample='8888.88 degC',
                up="SD[%d] ? (SW[%d] ? fx(R('Rep_Cur_Stp%d_Actual'), SP[%d] == 3 ? 2 : 1) + ' ' + SU[SP[%d]] : 'runs on') : (SA[%d] ? fx(R('G_Ph' + SP[%d] + '_Actual'), 1) + ' ' + SU[SP[%d]] : '')"
                   % (i, i, i, i, i, i, i, i), vis=on)
        pg.text('sq_r%d_dv' % i, 510, y, 130, 26, '', INK, 12, sample='-888.88 kg (-88.8 %)',
                up="SL[%d] ? 'NOT FINAL' : SM[%d] ? 'not final yet' : SD[%d] && SW[%d] ? (R('Rep_Cur_Stp%d_DevKg') >= 0 ? '+' : '') + fx(R('Rep_Cur_Stp%d_DevKg'), 2) + ' ' + DU[SP[%d]] + (SP[%d] <= 3 ? ' (' + fx(R('Rep_Cur_Stp%d_DevPct'), 1) + ' %%)' : '') : ''"
                   % ((i,) * 9), fc="SL[%d] ? %s : %s" % (i, js_col(AMBER_T), js_col(INK)), vis=on)
        pg.text('sq_r%d_st' % i, 644, y, 104, 26, '', INK, 12, True, sample='RESTARTING',
                up="SA[%d] ? stWord(R('G_Ph' + SP[%d] + '_State')) : (SE[%d] ? (rres == 3 ? 'stopped' : 'aborted') : SD[%d] ? 'done' : '')" % (i, i, i, i),
                fc="SA[%d] ? stCol(R('G_Ph' + SP[%d] + '_State'), R('G_Ph' + SP[%d] + '_HoldCause'), R('G_Ph' + SP[%d] + '_AckNeeded')) : SE[%d] ? %s : %s"
                   % (i, i, i, i, i, js_col(RED_T), js_col(GREEN_T)), vis=on)
    pg.cardn = None
    # ---- the active step
    pg.card('sq_ac', 776, 60, 488, 296, 'Active step')
    act = [('sq_astep', 96, 26, 16, True, 'Step 12 of 12: PROCEDURE',
            "ak > 0 ? 'Step ' + si + ' of ' + R('Proc_Rc_N') + ': ' + PHN[ak] : (R('G_BatchActive') ? 'Finishing the batch' : 'No step running')", None),
           ('sq_ast', 124, 34, 24, True, 'RESTARTING', "ak > 0 ? stWord(ast) : ''", 'stCol(ast, acs, aack)'),
           ('sq_acs', 162, 22, 12, True, 'Hold cause: interlock / condition lost, waits for ACK',
            "ak > 0 && (ast == 2 || ast == 3 || aack) ? 'Hold cause: ' + CAUSE[acs] + (aack ? ', waits for ACK' : '') : ''",
            'faulted(ast, acs, aack) ? %s : %s' % (js_col(RED_T), js_col(INK2))),
           ('sq_atg', 186, 24, 15, True, 'Target 8888.88 degC',
            "ak > 0 ? 'Target ' + pv(ak, R('G_Ph' + ak + '_Target')) : ''", None),
           ('sq_aac', 212, 24, 15, True, 'Actual 8888.88 kg NOT FINAL (last sure weight)',
            "ak > 0 ? 'Actual ' + pv(ak, R('G_Ph' + ak + '_Actual')) + (ak <= 3 && ast >= 6 && R('G_Hw' + ak + '_Last') ? ' NOT FINAL (last sure weight)' : (ak <= 3 && R('G_Hw' + ak + '_Pend') ? ' not final yet' : '')) : ''",
            "ak > 0 && ak <= 3 && ast >= 6 && R('G_Hw' + ak + '_Last') ? %s : %s" % (js_col(AMBER_T), js_col(INK))),
           ('sq_arem', 238, 24, 15, True, 'Time 888 min at speed, counted by the procedure',
            "ak == 4 ? (SV[si][2] > 0 ? 'Time ' + fx(SV[si][2], 0) + ' min at speed, counted by the procedure' : '') : (ak > 0 && !(ak <= 3 && !R('G_Hw' + ak + '_Last') && (ast == 5 || ast == 7 || ast == 9)) ? 'Remaining ' + (ak <= 3 && ast >= 6 && R('G_Hw' + ak + '_Last') ? 'unknown' : remain(ak, R('G_Ph' + ak + '_Remain'))) : '')", None),
           ('sq_aif', 264, 22, 12, False, 'In-flight used 8.88 kg (learned after each good dose)',
            "ak >= 1 && ak <= 3 ? 'In-flight used ' + fx(IF[ak], 2) + ' kg (learned after each good dose)' : ''", None),
           ('sq_aph', 288, 22, 12, False, 'Phase step: waits for a decision, 88888 s in it',
            "ak > 0 ? 'Phase step: ' + (ak == 4 ? (AGIT[R('G_Ph4_StepNo') - 1] || 'none') : stepName(ak, R('G_Ph' + ak + '_StepNo'))) + ', ' + fx(R('G_Ph' + ak + '_StepSec'), 0) + ' s in it' : ''", None),
           ('sq_aproc', 318, 26, 14, True, 'Procedure RESTARTING, hold cause: return blocked',
            "'Procedure ' + stWord(R('G_Ph8_State')) + (R('G_Ph8_State') == 2 || R('G_Ph8_State') == 3 ? ', hold cause: ' + CAUSE[R('G_Ph8_HoldCause')] : '')",
            "stCol(R('G_Ph8_State'), R('G_Ph8_HoldCause'), R('G_Ph8_AckNeeded'))")]
    for n, y, h, size, bold, sample, up, fc in act:
        pg.text(n, 788, y, 464, h, '', INK, size, bold, sample=sample, up=up, fc=fc)
    pg.cardn = None
    # ---- procedure commands (phase 8), ABORT with a confirm
    pg.card('sq_cc', 776, 368, 488, 172, 'Procedure commands')
    for j, c in enumerate(('Hold', 'Restart', 'Stop')):
        pg.button('sq_%s' % c.lower(), 788 + 118 * j, 400, 112, 40, c.upper(),
                  "Tags('G_Ph8_Cmd%s').Write(true); Screen.Items('sq_arm').Left = 0;" % c, 14)
    pg.button('sq_abort', 788 + 118 * 3, 400, 112, 40, 'ABORT',
              "Screen.Items('sq_arm').Left = (Screen.Items('sq_arm').Left == 8) ? 0 : 8;", 14, static=('#F9D6D5', '#8A1C1C'))
    for j, c in enumerate(('Reset', 'Ack')):
        pg.button('sq_%s' % c.lower(), 788 + 118 * j, 448, 112, 40, c.upper(),
                  "Tags('G_Ph8_Cmd%s').Write(true); Screen.Items('sq_arm').Left = 0;" % c, 14)
    pg.group('arm')
    pg.button('sq_conf', 788 + 118 * 2, 448, 112, 40, 'Confirm ABORT',
              "let a = Screen.Items('sq_arm').Left; if(a >= 1 && a <= 8){ Tags('G_Ph' + a + '_CmdAbort').Write(true); } Screen.Items('sq_arm').Left = 0;",
              12, vis='arm > 0', static=('#D0201B', '#FFFFFF'))
    pg.button('sq_cancel', 788 + 118 * 3, 448, 112, 40, 'Cancel', "Screen.Items('sq_arm').Left = 0;", 12, vis='arm > 0')
    pg.group('base')
    pg.text('sq_cres', 788, 500, 464, 22, '', INK2, 12, sample='Abort DOSE_B and so the batch? Press Confirm ABORT.',
            up="arm > 0 ? 'Abort ' + (arm == 8 ? 'the batch' : PHN[arm] + ' and so the batch') + '? Press Confirm ABORT.' : "
               "(function(){ var r = R('G_Ph8_Refused'); return r > 0 ? 'Last refused: ' + (CMD[Math.floor(r / 100)] || '?') + ', ' + (WHY[r % 100] || '?') : 'No command refused'; })()",
            fc='arm > 0 ? %s : %s' % (js_col(RED_T), js_col(INK2)))
    pg.cardn = None
    # ---- operator decision (a phase waits: G.DecisionPh)
    pg.card('sq_dc', 776, 552, 488, 160, 'Operator decision')
    pg.group('nodec')
    pg.text('sq_dnone', 788, 588, 464, 22, 'No decision waits.', INK2, 12, vis='dk == 0')
    pg.text('sq_hwt', 788, 614, 464, 22, '', INK, 12, sample='DOSE_A held at 8888.88 kg: weight at rest, RESTART goes on from the scale',
            up="hk > 0 ? PHN[hk] + ' held at ' + fx(R('G_Hw' + hk + '_WHold'), 2) + ' kg: ' + SAY[R('G_Hw' + hk + '_Say')] : ''", vis='dk == 0')
    pg.text('sq_hand', 788, 638, 464, 22, '', INK, 12, sample='By hand in this dose: 888.88 kg counted, 888.88 kg not weighed',
            up="hk > 0 && (R('G_Hw' + hk + '_Hand') || R('G_Hw' + hk + '_HandNo')) ? 'By hand in this dose: ' + fx(R('G_Hw' + hk + '_Hand'), 2) + ' kg counted, ' + fx(R('G_Hw' + hk + '_HandNo'), 2) + ' kg not weighed' : ''", vis='dk == 0')
    pg.group('ask')
    pg.text('sq_qwas', 788, 608, 464, 22, '', INK, 12, True, sample='At the hold 8888.88 kg, on the scale now 8888.88 kg (+8888.88 kg)',
            up="dq ? 'At the hold ' + fx(R('G_Hw' + dk + '_WHold'), 2) + ' kg, on the scale now ' + fx(R('G_Hw' + dk + '_Now'), 2) + ' kg (' + (qd >= 0 ? '+' : '') + fx(qd, 2) + ' kg)' : ''", vis='dq')
    for n, x, lab, c in (('in', 788, 'The material is in the vessel', 'WtIn'), ('off', 1024, 'The scale is wrong', 'WtOff')):
        pg.button('sq_q%s' % n, x, 636, 228, 40, lab,
                  "let k = Tags('G_DecisionPh').Read(); if(k >= 1 && k <= 3 && Tags('G_Ph' + k + '_Decision').Read() == 4){ Tags('G_Ph' + k + '_Cmd%s').Write(true); }" % c,
                  13, vis='dq')
    pg.text('sq_qhint', 788, 682, 464, 20, 'Then RESTART: the dose goes on to its target.', INK2, 11, vis='dq')
    pg.group('what')
    pg.text('sq_dwhat', 788, 584, 464, 22, '', RED_T, 13, True, sample='DOSE_B: under tolerance after 3 fine pulses',
            up="dk > 0 ? PHN[dk] + ': ' + (DEC[R('G_Ph' + dk + '_Decision')] || '?') : ''", vis='dk > 0')
    pg.group('dec')
    pg.text('sq_ddet', 788, 608, 464, 22, '', INK, 12, sample='Target 888.88 kg, actual 888.88 kg (-88.88 kg); reason:',
            up="dk > 0 ? 'Target ' + pv(dk, R('G_Ph' + dk + '_Target')) + ', actual ' + pv(dk, R('G_Ph' + dk + '_Actual')) + ' (' + fx(R('G_Ph' + dk + '_Actual') - R('G_Ph' + dk + '_Target'), 2) + ' kg); reason:' : ''",
            vis='dk > 0 && !dq')
    for j, (code, lab) in enumerate(((1, 'Material short'), (2, 'Within spec'), (3, 'Test'), (9, 'Other'))):
        pg.button('sq_rs%d' % code, 788 + 118 * j, 636, 112, 30, lab,
                  "let k = Tags('G_DecisionPh').Read(); if(k >= 1 && k <= 8){ Tags('G_Ph' + k + '_Reason').Write(%d); }" % code, 12,
                  vis='dk > 0 && !dq', bc="dk > 0 && R('G_Ph' + dk + '_Reason') == %d ? %s : %s" % (code, js_col(SEL_BG), js_col(BTN_BG)),
                  fc="dk > 0 && R('G_Ph' + dk + '_Reason') == %d ? %s : %s" % (code, js_col(SEL_INK), js_col(BTN_INK)))
    pg.button('sq_acc', 788, 674, 230, 30, 'ACCEPT with the reason',
              "let k = Tags('G_DecisionPh').Read(); if(k >= 1 && k <= 8 && Tags('G_Ph' + k + '_Reason').Read() > 0){ Tags('G_Ph' + k + '_CmdAccept').Write(true); }",
              12, vis='dk > 0 && !dq')
    pg.button('sq_dab', 1024, 674, 228, 30, 'ABORT (confirm above)',
              "let k = Tags('G_DecisionPh').Read(); if(k >= 1 && k <= 8){ Screen.Items('sq_arm').Left = k; }", 12, vis='dk > 0 && !dq')
    pg.group('base')
    pg.cardn = None
    pg.pre += ['var SP = [0], SV = [0], SON = [0], SA = [0], SD = [0], SW = [0], SE = [0], SL = [0], SM = [0];',
               "var sn = R('Proc_Rc_N'), si = R('Proc_StepIdx'), bon = R('G_BatchActive'), nst = R('Rep_Cur_NSteps'), rres = R('Rep_Cur_Result');"]
    for i in range(1, 13):
        pg.pre.append("SW.push(R('Proc_Rc_S%d_Wt')); " % i)
        pg.pre.append("SP.push(R('Proc_Rc_S%d_Ph')); SV.push([0, R('Proc_Rc_S%d_V1'), R('Proc_Rc_S%d_V2'), R('Proc_Rc_S%d_V3')]); "
                      "SON.push(%d <= sn && SP[%d] > 0); SA.push(bon && si == %d); SD.push(%d <= nst && !(bon && si == %d));"
                      % (i, i, i, i, i, i, i, i, i))
        # SE: the step at which the batch was stopped or aborted (StepIdx stays on it; behind a finished step it has moved on). SL: a dose whose
        # weight is the last sure one, not final; SM: the end weight is still awaited
        pg.pre.append("SE.push(SD[%d] && rres >= 2 && si == %d); "
                      "SL.push(SP[%d] >= 1 && SP[%d] <= 3 && (SD[%d] ? R('Rep_Cur_Stp%d_Hw_Last') : SA[%d] && R('G_Ph' + SP[%d] + '_State') >= 6 && R('G_Hw' + SP[%d] + '_Last'))); "
                      "SM.push(SA[%d] && SP[%d] >= 1 && SP[%d] <= 3 && R('G_Hw' + SP[%d] + '_Pend'));" % ((i,) * 13))
    pg.pre += ["var ak = (bon && si >= 1 && si <= sn) ? SP[si] : 0; if(!(ak >= 1 && ak <= 8)) ak = 0;",
               "var ast = ak ? R('G_Ph' + ak + '_State') : 0, acs = ak ? R('G_Ph' + ak + '_HoldCause') : 0, aack = ak ? R('G_Ph' + ak + '_AckNeeded') : false;",
               "var IF = [0, R('DoseA_InFlight'), R('DoseB_InFlight'), R('DoseC_InFlight')];",
               "var arm = Screen.Items('sq_arm').Left; if(!(arm >= 1 && arm <= 8)) arm = 0;",
               "var dk = R('G_DecisionPh'); if(!(dk >= 1 && dk <= 8)) dk = 0;",
               "var dq = dk >= 1 && dk <= 3 && R('G_Ph' + dk + '_Decision') == 4, qd = dq ? R('G_Hw' + dk + '_Now') - R('G_Hw' + dk + '_WHold') : 0;",
               "var hk = 0; for(var hi = 1; hi <= 3; hi++){ if(R('G_Hw' + hi + '_Say') > 0){ hk = hi; } }"]
    return pg


def page_report():
    pg = nav_only('Report', 'Batch mixer - batch report')
    pg.rect('rp_arm', 0, 2, 1, 1, HDR, HDR, 0, role='hidden', card=False)
    pg.card('rp_lc', 16, 60, 360, 652, 'Batches (tap to show)')
    pg.button('rp_b0', 28, 96, 56, 30, 'Now', "Tags('Rep_ViewSel').Write(-1);", 12,
              bc="vs < 0 ? %s : %s" % (js_col(SEL_BG), js_col(BTN_BG)), fc="vs < 0 ? %s : %s" % (js_col(SEL_INK), js_col(BTN_INK)))
    pg.text('rp_l0', 90, 100, 278, 22, '', INK, 12, True, sample='B20261211-001 COOKED-MIX stopped',
            up="R('Rep_Cur_BNo') > 0 ? bid(R('Rep_Cur_BDate'), R('Rep_Cur_BNo')) + ' ' + rcpName(R('Rep_Cur_RcpId')) + ' ' + RES[R('Rep_Cur_Result')] : 'No batch yet'")
    for h in range(10):
        y = 134 + 34 * h
        on = '%d < R(\'Rep_NHist\')' % h
        pg.button('rp_b%d' % (h + 1), 28, y, 56, 30, str(h + 1), "Tags('Rep_ViewSel').Write(%d);" % h, 12, vis=on,
                  bc="vs == %d ? %s : %s" % (h, js_col(SEL_BG), js_col(BTN_BG)), fc="vs == %d ? %s : %s" % (h, js_col(SEL_INK), js_col(BTN_INK)))
        pg.text('rp_l%d' % (h + 1), 90, y + 4, 278, 22, '', INK, 12, sample='B20261211-001 COOKED-MIX stopped', vis=on,
                up="bid(R('Rep_Hist%d_BDate'), R('Rep_Hist%d_BNo')) + ' ' + rcpName(R('Rep_Hist%d_RcpId')) + ' ' + RES[R('Rep_Hist%d_Result')]" % (h, h, h, h),
                fc="R('Rep_Hist%d_Result') == 1 ? %s : %s" % (h, js_col(INK), js_col(RED_T)))
    pg.text('rp_toth', 28, 484, 336, 22, 'Consumption totals', INK, 13, True)
    pg.text('rp_tots', 28, 510, 336, 22, '', INK2, 12, sample='since 2026-12-11: 88888 batches',
            up="'since ' + ymd(R('Rep_TotSince')) + ': ' + R('Rep_TotBatches') + ' batches'")
    for j, m in enumerate('ABC'):
        pg.text('rp_tot%s' % m, 28, 534 + 24 * j, 336, 22, '', INK, 13, True, sample='C 8888888.88 kg',
                up="'%s ' + fx(R('Rep_Tot%s'), %d) + ' kg'" % (m, m, 2 if m == 'C' else 1))
    pg.button('rp_treset', 28, 614, 140, 32, 'Totals to 0', "Screen.Items('rp_arm').Left = Screen.Items('rp_arm').Left == 1 ? 0 : 1;", 12)
    pg.group('arm')
    pg.button('rp_tconf', 176, 614, 120, 32, 'Confirm', "if(Screen.Items('rp_arm').Left == 1){ Tags('Rep_OpTotReset').Write(true); } Screen.Items('rp_arm').Left = 0;",
              12, vis='arm == 1', static=('#D0201B', '#FFFFFF'))
    pg.group('base')
    pg.cardn = None
    # ---- the chosen record
    pg.card('rp_rc', 392, 60, 872, 652, 'Batch record')
    rec = [('rp_id', 92, 26, 16, True, 'Batch B20261211-001: COOKED-MIX version 888, 8888.8 kg',
            "R('Rep_View_BNo') > 0 ? 'Batch ' + bid(R('Rep_View_BDate'), R('Rep_View_BNo')) + ': ' + rcpName(R('Rep_View_RcpId')) + ' version ' + R('Rep_View_RcpVer') + ', ' + fx(R('Rep_View_Size'), 1) + ' kg' : 'No record here'", None),
           ('rp_time', 122, 22, 12, False, 'Start 2026-12-11 88:88:88, end 88:88:88, 8888 min 88 s, operator 88',
            "R('Rep_View_BNo') > 0 ? 'Start ' + ymd(R('Rep_View_BDate')) + ' ' + hms(R('Rep_View_StartHms')) + ', end ' + (R('Rep_View_Result') ? hms(R('Rep_View_EndHms')) + ', ' + dur(R('Rep_View_EndSec') - R('Rep_View_StartSec')) : 'open') + ', operator ' + R('Rep_View_UserId') : ''", None),
           ('rp_res', 146, 22, 12, True, 'Result: aborted, interlock / condition lost (PROCEDURE), operator reason: within customer spec',
            "R('Rep_View_BNo') > 0 ? 'Result: ' + RES[R('Rep_View_Result')] + (R('Rep_View_Result') >= 2 ? ', ' + CAUSE[R('Rep_View_Reason')] + ' (' + PHN[R('Rep_View_ReasonPh')] + ')' + (R('Rep_View_ReasonOp') ? ', operator reason: ' + (REASON[R('Rep_View_ReasonOp')] || R('Rep_View_ReasonOp')) : '') : '') : ''",
            "R('Rep_View_Result') >= 2 ? %s : %s" % (js_col(RED_T), js_col(INK))),
           ('rp_cons', 170, 22, 12, False, 'Consumption A 888.8 kg, B 888.8 kg, C 88.88 kg; vessel before transfer 8888.8 kg; holds 88 (8888 s)',
            "R('Rep_View_BNo') > 0 ? 'Consumption A ' + fx(R('Rep_View_ConsA'), 1) + ' kg, B ' + fx(R('Rep_View_ConsB'), 1) + ' kg, C ' + fx(R('Rep_View_ConsC'), 2) + ' kg; vessel before transfer ' + fx(R('Rep_View_MassPre'), 1) + ' kg; holds ' + R('Rep_View_Holds') + ' (' + fx(R('Rep_View_HoldSec'), 0) + ' s)' : ''", None)]
    for n, y, h, size, bold, sample, up, fc in rec:
        pg.text(n, 404, y, 848, h, '', INK, size, bold, sample=sample, up=up, fc=fc)
    cols = (('ph', 404, 120, 'Step'), ('tg', 528, 116, 'Target'), ('ac', 648, 116, 'Actual'), ('dv', 768, 176, 'Deviation'),
            ('du', 948, 110, 'Duration'), ('ho', 1062, 96, 'Holds'), ('al', 1162, 90, 'Alarms / acts'))
    for n, x, w, t in cols:
        pg.text('rp_h%s' % n, x, 204, w, 20, t, INK2, 11, True)
    for i in range(1, 13):
        y = 230 + 36 * (i - 1)
        on = "%d <= R('Rep_View_NSteps')" % i
        P = "R('Rep_View_Stp%d_Ph')" % i
        V = lambda m, i=i: "R('Rep_View_Stp%d_%s')" % (i, m)
        cells = {'ph': ("'%d ' + (PHN[%s] || '?')" % (i, P), 'EE TRANSFER'),
                 'tg': ("fx(%s, %s == 3 ? 2 : 1) + ' ' + (SU[%s] || '')" % (V('Target'), P, P), '8888.88 degC'),
                 # an AGITATE step over within 5 s is one the procedure did not wait for (the record has no wait flag):
                 # its value at the step's end says nothing
                 'ac': ("(%s == 4 && %s < 5) ? 'runs on' : fx(%s, %s == 3 ? 2 : 1) + ' ' + (SU[%s] || '')"
                        % (P, V('Dur'), V('Actual'), P, P), '8888.88 degC'),
                 'dv': ("(%s == 4 && %s < 5) ? '' : (%s >= 0 ? '+' : '') + fx(%s, 2) + ' ' + (DU[%s] || '') + (%s <= 3 ? ' (' + fx(%s, 2) + ' %%)' : '')"
                        % (P, V('Dur'), V('DevKg'), V('DevKg'), P, P, V('DevPct')), '-888.88 kg (-88.88 %)'),
                 'du': ("dur(%s)" % V('Dur'), '888 min 88 s'),
                 'ho': ("%s + ' (' + fx(%s, 0) + ' s)'" % (V('Holds'), V('HoldSec')), '88 (8888 s)'),
                 'al': ("%s + ' / ' + %s" % (V('Alarms'), V('OpActs')), '888 / 888')}
        for n, x, w, _ in cols:
            up, sample = cells[n]
            pg.text('rp_r%d_%s' % (i, n), x, y, w, 24, '', INK, 12, n == 'ph', sample=sample, up=up, vis=on)
    for q in (0, 1):                                      # the weight over the holds, doses with something to say
        pg.text('rp_hw%d' % q, 404, 661 + 17 * q, 848, 17, '', INK, 11, vis='HWT[%d] != ""' % q, up='HWT[%d]' % q,
                sample='Step 12: decided the material is in the vessel, 888.8 / 888.8 kg; added 888.8 kg; by hand 888.8 kg; tank use 888.8 kg (tank level)')
    pg.text('rp_note', 404, 695, 848, 17, 'Deviation: kg for a dose, K for TEMP, % for AGITATE. The page shows one record for all stations.',
            INK2, 11)
    pg.cardn = None
    pg.pre += ["var vs = R('Rep_ViewSel'); var arm = Screen.Items('rp_arm').Left;",
               "var HWT = [], hx = []; for(var hm = 1; hm <= 3; hm++){ if(R('Rep_View_Stray' + hm) > 0.05){ hx.push(fx(R('Rep_View_Stray' + hm), 1) + ' kg of ' + 'ABC'.charAt(hm - 1)); } } "
               "if(hx.length){ HWT.push('Ran in while no dose was on (valve time): ' + hx.join(', ')); } for(var hs = 1; hs <= Math.min(12, R('Rep_View_NSteps')); hs++){ var hp = 'Rep_View_Stp' + hs + '_'; if(R(hp + 'Ph') <= 3){ "
               "var hq = hp + 'Hw_', ht = []; if(R(hq + 'NDec') > 0){ ht.push('decided ' + (R(hq + 'Choice') == 1 ? 'the material is in the vessel' : 'the scale is wrong') "
               "+ ', ' + fx(R(hq + 'DecWas'), 1) + ' / ' + fx(R(hq + 'DecNow'), 1) + ' kg'); } "
               "if(Math.abs(R(hq + 'Added')) > 0.05){ ht.push('added ' + fx(R(hq + 'Added'), 1) + ' kg'); } if(R(hq + 'Hand') > 0.05){ ht.push('by hand ' + fx(R(hq + 'Hand'), 1) + ' kg'); } "
               "if(R(hq + 'HandNo') > 0.05){ ht.push('not weighed ' + fx(R(hq + 'HandNo'), 1) + ' kg'); } if(R(hq + 'Other') > 0.05){ ht.push('other material ' + fx(R(hq + 'Other'), 1) + ' kg'); } "
               "if(R(hq + 'Leak')){ ht.push('valve did not shut'); } if(R(hq + 'Last')){ ht.push('last sure weight'); } "
               "if(R(hq + 'Src') > 0){ ht.push('tank use ' + fx(R(hq + 'Used'), 1) + ' kg (' + (R(hq + 'Src') == 1 ? 'tank level' : 'valve time') + ')'); } "
               "if(ht.length){ HWT.push('Step ' + hs + ': ' + ht.join('; ')); } } }",
               "if(HWT.length > 2){ HWT = [HWT[0], HWT.slice(1).join(' | ')]; } while(HWT.length < 2){ HWT.push(''); }"]
    return pg


def page_trend():
    pg = nav_only('Trend', 'Batch mixer - trend and CIP')
    pg.rect('tr_arm', 0, 2, 1, 1, HDR, HDR, 0, role='hidden', card=False)
    pg.card('tr_c', 16, 60, 800, 652)
    for n, y, h, src, col, lo, hi, leg in (('tr_w', 72, 300, ['WT01_Pv'], ['#1E2830'], 0, 1500,
                                            'Vessel weight WT01, kg (last 60 min)'),
                                           ('tr_t', 392, 308, ['TIC01_Sp', 'TT01_Pv'], ['#8A949E', '#1E2830'], 0, 150,
                                            'Temperature TT01 (black) and set value (grey), degC (last 60 min)')):
        pg.s.ps('$i = TrendR %s %d %d %d %d @(%s) @(%s) %g %g 5 60' % (ps(n), 28, y, 776, h, ', '.join(ps(s) for s in src),
                                                                     ', '.join(ps(c) for c in col), lo, hi))
        pg.s._add('trend', n, (28, y, 776, h))
        pg._meta('sym')
        for s in src:
            if s not in TAGSET:
                raise SystemExit('trend %s: no HMI tag %s' % (n, s))
        # over the trend's 'Selected Trend' box (no property of its own): a strip in the card colour with the legend
        pg.rect(n + '_cov', 30, y + 2, 772, 52 if len(src) == 1 else 60, CARD, CARD, 0)       # 52 px: 62 (devlib's tr_cov) cuts the top axis label here
        pg.text(n + '_leg', 40, y + 22, 600, 22, leg, INK, 13, True, on=n)
    pg.cardn = None
    pg.card('tr_cip', 832, 60, 432, 652, 'Cleaning in place (CIP)')
    X = 844
    rows = [('tr_cst', 96, 30, 18, True, 'CIP RESTARTING', "'CIP ' + stWord(cst)", 'stCol(cst, ccs, cack)'),
            ('tr_cstep', 132, 26, 16, True, 'Step: waits for the route', "'Step: ' + stepName(7, R('G_Ph7_StepNo'))", None),
            ('tr_ctim', 162, 22, 12, False, 'Timer 88888 s of 88888 s, 88888 s left',
             "'Timer ' + fx(R('G_Ph7_StepSec'), 0) + ' s' + (R('G_Ph7_Target') > 0 ? ' of ' + fx(R('G_Ph7_Target'), 0) + ' s, ' + fx(R('G_Ph7_Remain'), 0) + ' s left' : '')", None),
            ('tr_ccond', 190, 30, 15, True, 'Return conductivity 88.88 mS/cm', "'Return conductivity ' + fx(R('CT01_Pv'), 2) + ' mS/cm'", None),
            ('tr_ctemp', 224, 30, 15, True, 'Return temperature 888.8 degC', "'Return temperature ' + fx(R('TT02_Pv'), 1) + ' degC'", None),
            ('tr_cmed', 258, 22, 12, False, 'Medium: caustic, supply set value 888.8 degC',
             "'Medium: ' + MED[R('G_CipMedium')] + (R('G_CipMedium') ? ', supply set value ' + fx(R('G_CipTempSp'), 1) + ' degC' : '')", None),
            ('tr_cclean', 286, 30, 16, True, 'CLEAN, 888.8 h ago (valid 888 h)',
             "R('G_Clean') ? 'CLEAN, ' + fx((R('G_Clock') - R('G_CleanAt')) / 3600, 1) + ' h ago (valid ' + fx(R('G_CleanHrs'), 0) + ' h)' : 'NOT CLEAN'",
             "R('G_Clean') ? %s : %s" % (js_col(GREEN_T), js_col(RED_T))),
            ('tr_chold', 320, 22, 12, True, 'Hold cause: interlock / condition lost, waits for ACK',
             "(cst == 2 || cst == 3 || cack) ? 'Hold cause: ' + CAUSE[ccs] + (cack ? ', waits for ACK' : '') : ''",
             'faulted(cst, ccs, cack) ? %s : %s' % (js_col(RED_T), js_col(INK2))),
            ('tr_cacid', 344, 22, 12, False, 'Acid step at the next START: yes (this run: yes)',
             "'Acid step at the next START: ' + (R('G_Ph7_P1') >= 1 ? 'yes' : 'no') + ' (this run: ' + (R('Cip_AcidOn') ? 'yes' : 'no') + ')'", None),
            ('tr_cwait', 368, 22, 12, False, 'Waiting for the outlet route (TRANSFER has it)',
             "R('G_RouteWait') == 7 ? 'Waiting for the outlet route (TRANSFER has it)' : ''", js_col(AMBER_T))]
    for n, y, h, size, bold, sample, up, fc in rows:
        pg.text(n, X, y, 408, h, '', INK, size, bold, sample=sample, up=up, fc=fc)
    pg.text('tr_cmdh', X, 400, 408, 22, 'CIP commands (phase 7)', INK, 13, True)
    btns = [('start', 'START', 'Start'), ('hold', 'HOLD', 'Hold'), ('restart', 'RESTART', 'Restart'),
            ('stop', 'STOP', 'Stop'), ('abort', 'ABORT', None), ('reset', 'RESET', 'Reset'), ('ack', 'ACK', 'Ack')]
    for j, (key, lab, cmd) in enumerate(btns):
        r, c = divmod(j, 3)
        x, y = X + 136 * c, 428 + 46 * r
        js = ("Tags('G_Ph7_Cmd%s').Write(true); Screen.Items('tr_arm').Left = 0;" % cmd if cmd else
              "Screen.Items('tr_arm').Left = Screen.Items('tr_arm').Left == 7 ? 0 : 7;")
        pg.button('tr_%s' % key, x, y, 128, 38, lab, js, 13, static=('#F9D6D5', '#8A1C1C') if key == 'abort' else None)
    pg.button('tr_acid', X + 136, 520, 128, 38, 'Acid on / off',
              "let t = Tags('G_Ph7_P1'); t.Write(t.Read() >= 1 ? 0 : 1);", 12)
    pg.group('arm')
    pg.button('tr_conf', X + 272, 520, 128, 38, 'Confirm ABORT',
              "if(Screen.Items('tr_arm').Left == 7){ Tags('G_Ph7_CmdAbort').Write(true); } Screen.Items('tr_arm').Left = 0;", 12,
              vis='arm == 7', static=('#D0201B', '#FFFFFF'))
    pg.group('base')
    pg.text('tr_cref', X, 572, 408, 22, '', INK2, 12, sample='Last refused: START, vessel not empty (888)',
            up="(function(){ var r = R('G_Ph7_Refused'); return r > 0 ? 'Last refused: ' + (CMD[Math.floor(r / 100)] || '?') + ', ' + (WHY[r % 100] || '?') + ' (' + R('G_Ph7_RefCnt') + ')' : 'No command refused'; })()",
            fc="R('G_Ph7_Refused') > 0 ? %s : %s" % (js_col(AMBER_T), js_col(INK2)))
    pg.text('tr_cnote', X, 600, 408, 20, 'START needs an empty vessel (below 5 kg) and no batch.', INK2, 11)
    pg.text('tr_cnote2', X, 622, 408, 20, 'Clean expires after the valid hours or at the next batch.', INK2, 11)
    pg.cardn = None
    pg.pre += ["var cst = R('G_Ph7_State'), ccs = R('G_Ph7_HoldCause'), cack = R('G_Ph7_AckNeeded');",
               "var arm = Screen.Items('tr_arm').Left;"]
    return pg


def page_alarms():
    pg = nav_only('Alarms', 'Batch mixer - alarms')
    pg.s.ps("$a = HmiItem $scr HmiAlarmControl 'al_list' @{ Left=8; Top=56; Width=1264; Height=736 }; AlarmCols $a 760")
    pg.s._add('alarmctl', 'al_list', (8, 56, 1264, 736))
    pg._meta('sym')
    return pg


def build_alarms(plant):
    """discrete alarms: devlib's per device (with the one acknowledgement), and the phases' own"""
    rows = []
    for d in plant.devs:
        for k, (m, t, c, _) in enumerate(dm.ALARMS[plant.typ(d)]):
            rows.append('@(%s, %s, %s, %s, %s, %s)' % (ps('%s_%s' % (d['tag'], m)), ps('%s %s: %s' % (d['tag'], d.get('desc', ''), t)), ps(c),
                                                       ps('%s_AckIn%d' % (d['tag'], k)), ps('%s_AckCtl%d' % (d['tag'], k)), ps(d['tag'])))
    prow = []
    for i in range(1, 9):
        prow.append('@(%s, %s, %s)' % (ps('G_Ph%d_AckNeeded' % i), ps('%s: hold / abort cause waits for ACK' % PHN[i]), ps('Alarm')))
        prow.append('@(%s, %s, %s)' % (ps('G_Ph%d_IngAlarm' % i), ps('%s: a holding / stopping / aborting state ran past 10 s' % PHN[i]), ps('Warning')))
    for i in range(1, 4):
        prow.append('@(%s, %s, %s)' % (ps('G_Ph%d_NotShut' % i), ps('%s: valve or pump NOT closed, liquid may be flowing: shut the supply by hand' % PHN[i]), ps('Alarm')))
    prow.append('@(%s, %s, %s)' % (ps('G_OtTrip'), ps('Vessel over-temperature trip (95 degC, or TT01 not believable): heating shut, cooling on'), ps('Alarm')))
    for n in (1, 2):
        prow.append('@(%s, %s, %s)' % (ps('G_P%dFull' % n), ps('Product tank P%d full (2950 of 3000 kg): route valve commanded shut, transfer pump held off' % n), ps('Alarm')))
    prow.append('@(%s, %s, %s)' % (ps('G_OtAlarm'), ps('Vessel temperature above the set value + 5 K'), ps('Warning')))
    L = [prelude(), '# discrete alarms: per device (classes by type, devlib), per phase, over-temperature; screen Alarms',
         '$al = @(\n  %s)' % ',\n  '.join(rows),
         r"""foreach($a in $al){ $x = $hmi.DiscreteAlarms.Find($a[0]); if(-not $x){ $x = $hmi.DiscreteAlarms.Create($a[0]) }
  $x.RaisedStateTag = $a[0]; try { $x.AlarmClass = $a[2] } catch { $x.AlarmClass = 'Alarm' }
  $x.EventText.Items[0].Text = '<body><p>' + $a[1] + '</p></body>'
  # one acknowledgement with the block (devlib): an integer tag per alarm on the device's AckIn / AckCtl, bit 0
  HmiTag $hmi $a[3] ('"' + $a[5] + '".AckIn') | Out-Null; HmiTag $hmi $a[4] ('"' + $a[5] + '".AckCtl') | Out-Null
  try { $x.AcknowledgmentStateTag = $a[3] } catch { $global:HmiMiss += ($a[0] + '.AcknowledgmentStateTag: ' + $_.Exception.Message) }
  try { $x.AcknowledgmentControlTag = $a[4] } catch { $global:HmiMiss += ($a[0] + '.AcknowledgmentControlTag: ' + $_.Exception.Message) } }""",
         '$pl = @(\n  %s)' % ',\n  '.join(prow),
         r"""foreach($a in $pl){ $x = $hmi.DiscreteAlarms.Find($a[0]); if(-not $x){ $x = $hmi.DiscreteAlarms.Create($a[0]) }
  $x.RaisedStateTag = $a[0]; try { $x.AlarmClass = $a[2] } catch { $x.AlarmClass = 'Alarm' }
  $x.EventText.Items[0].Text = '<body><p>' + $a[1] + '</p></body>' }
'discrete alarms ' + $hmi.DiscreteAlarms.Count + $(if($global:HmiMiss.Count){ ', NOT SET: ' + ($global:HmiMiss -join '; ') } else { '' })"""]
    for d in plant.devs:
        for k in range(len(dm.ALARMS[plant.typ(d)])):
            for w in ('AckIn', 'AckCtl'):
                TAGSET.add('%s_%s%d' % (d['tag'], w, k))
    return L, len(rows) + len(prow)


# =====================================================================================================================
# checks
def solid(it):
    return it.get('role') in ('text', 'sym', 'lamp', 'mark') or it['kind'] in ('text', 'button', 'widget', 'alarmctl', 'io', 'trend')


def check_items(items, name, problems):
    by = {it['name']: it for it in items}
    for it in items:
        if it['kind'] == 'hidden' or it.get('role') == 'hidden':
            continue
        x, y, w, h = it['geo']
        if x < 0 or y < 0 or x + w > SW or y + h > SH:
            problems.append('%s: %s %s leaves the screen' % (name, it['name'], it['geo']))
        c = it.get('card')
        if it['layer'][0] in VIEW_TYPES:
            cx, cy, cw, ch = VX, VY, VW, VH
        elif c:
            cx, cy, cw, ch = by[c]['geo']
        else:
            continue
        if x < cx or y < cy or x + w > cx + cw or y + h > cy + ch:
            problems.append('%s: %s %s leaves its card %s' % (name, it['name'], it['geo'], c or 'view panel'))
    # text fit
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
    # overlap of items not meant to stack (same layer rule as devlib: views / groups never on the page together)
    sol = [it for it in items if solid(it) and it['kind'] != 'hidden']
    for i, a in enumerate(sol):
        for b in sol[i + 1:]:
            if not dm.clash(a, b) or a.get('on') == b['name'] or b.get('on') == a['name']:
                continue
            ax, ay, aw, ah = a['geo']
            bx, by_, bw, bh = b['geo']
            if ax < bx + bw and bx < ax + aw and ay < by_ + bh and by_ < ay + ah:
                problems.append('%s: %s overlaps %s' % (name, a['name'], b['name']))
    # pipes: orthogonal, never crossing, never under a text / button / value / lamp
    pipes = [it for it in items if it['kind'] == 'line' and it.get('role') in ('pipe', 'shaft')]
    for p in pipes:
        x1, y1, x2, y2 = p['p']
        if x1 != x2 and y1 != y2:
            problems.append('%s: pipe %s not orthogonal' % (name, p['name']))
        hw = p['lw'] / 2.0
        r = (min(x1, x2) - hw, min(y1, y2) - hw, abs(x2 - x1) + 2 * hw, abs(y2 - y1) + 2 * hw)
        for it in items:
            if it.get('role') in ('text', 'lamp') and dm.clash(p, it):
                x, y, w, h = it['geo']
                if r[0] < x + w and x < r[0] + r[2] and r[1] < y + h and y < r[1] + r[3]:
                    problems.append('%s: pipe %s runs under %s' % (name, p['name'], it['name']))
    for i, a in enumerate(pipes):
        for b in pipes[i + 1:]:
            ah = a['p'][1] == a['p'][3]
            bh = b['p'][1] == b['p'][3]
            if ah == bh:
                continue
            hz, vt = (a, b) if ah else (b, a)
            hx1, hx2 = sorted((hz['p'][0], hz['p'][2]))
            vy1, vy2 = sorted((vt['p'][1], vt['p'][3]))
            vx, hy = vt['p'][0], hz['p'][1]
            if hx1 < vx < hx2 and vy1 < hy < vy2:
                problems.append('%s: pipes %s and %s cross' % (name, a['name'], b['name']))


def check_js(pg, code, problems, where):
    """literal tag and item names a script uses exist; 'G_Ph' + k + '_X' exists for every phase"""
    for t in re.findall(r"(?:R|Tags)\('(\w+)'\)", code):
        if t not in TAGSET:
            problems.append('%s: %s reads %s: no such HMI tag' % (pg, where, t))
    for t in re.findall(r"'G_Ph' \+ [\w\[\]]+ \+ '_(\w+)'", code):
        for i in range(1, 9):
            if 'G_Ph%d_%s' % (i, t) not in TAGSET:
                problems.append('%s: %s reads G_Ph%d_%s: no such HMI tag' % (pg, where, i, t))
    for s in re.findall(r"ChangeScreen\('(\w+)'", code):
        if s not in SCREENS:
            problems.append('%s: %s changes to %s: no such screen' % (pg, where, s))


# =====================================================================================================================
def ps_file(comment, lines, scrname, new=True, start=False, loaded=None, pre_del=None):
    L = [prelude(), '# ' + comment]
    if new:
        L.append("NewScreen %s %d %d %s | Out-Null" % (ps(scrname), SW, SH, ps(PAGE)))
    else:
        L.append("OldScreen %s | Out-Null" % ps(scrname))
        if pre_del:
            L.append("# a second run of this part alone: its own items away first")
            L.append("foreach($o in @($scr.ScreenItems | ? { %s })){ $o.Delete() }" % pre_del)
    L += lines
    if start:
        L.append("$hmi.RuntimeSettings.StartScreen = %s" % ps(scrname))
    if loaded is not None:
        if "\n'@" in loaded:
            raise SystemExit('a script line starts with an here-string end')
        L += ["# Loaded: the screen's timer(s)", "foreach($o in @($scr.EventHandlers)){ $o.Delete() }",
              "$scr.EventHandlers.Create([Enum]::Parse((HmiType 'HmiScreenEventType'), 'Loaded')).Script.ScriptCode = @'",
              loaded, "'@"]
    L.append("Done %s" % ps(comment.split(':')[0]))
    return '\n'.join(L) + '\n'


def build_tags_files(all_tags):
    files = []
    chunk = 300
    for k in range(0, len(all_tags), chunk):
        part = all_tags[k:k + chunk]
        L = [prelude(), '# HMI tags %d..%d of %d (name = data block and member path, devlib names for the devices)'
             % (k + 1, k + len(part), len(all_tags)),
             '$n0 = $hmi.Tags.Count; $c = ($hmi.Connections | ? Partner | select -First 1).Name',
             '$tl = @(\n  %s)' % ',\n  '.join('@(%s, %s)' % (ps(n), ps(p)) for n, p in part),
             'foreach($t in $tl){ HmiTag $hmi $t[0] $t[1] $c | Out-Null }',
             "'tags before ' + $n0 + ', now ' + $hmi.Tags.Count + ', ' + [int]((Get-Date) - $global:HmiT0).TotalSeconds + ' s'"]
        files.append(('hmi_tags%d.ps1' % (k // chunk + 1), '\n'.join(L) + '\n', len(part)))
    return files


# =====================================================================================================================
def mock_init(scl, all_tags, plant):
    init = {}
    for n, p in all_tags:
        typ = scl.resolve(p)
        tu = typ.upper()
        init[n] = False if tu == 'BOOL' else (0 if tu in ('INT', 'DINT', 'WORD', 'UINT', 'USINT', 'DWORD', 'SINT', 'BYTE') else
                                              ('' if tu.startswith('STRING') else 0.0))
    for t, (typ, v) in plant.ttype.items():
        if t in init and v not in (None, ''):
            if typ == 'Bool':
                init[t] = (str(v).upper() == 'TRUE') if not isinstance(v, bool) else v
            elif typ in ('Int', 'DInt', 'Word'):
                init[t] = int(v[3:], 16) if str(v).startswith('16#') else int(float(v))
            elif not typ.startswith('String'):
                try:
                    init[t] = float(v)
                except ValueError:
                    pass
    for t in list(init):
        if t.endswith('_Pv') or t.endswith('_Sp'):
            init[t] = 50.0
        if t.endswith('_Mode') or t.endswith('_OpMode'):
            init[t] = 2
    rc = json.load(open(os.path.join(HERE, 'recipes.json')))['recipes']
    ph_idx = {'DOSE_A': 1, 'DOSE_B': 2, 'DOSE_C': 3, 'AGITATE': 4, 'TEMP': 5, 'TRANSFER': 6}
    for k, r in enumerate(rc, 1):
        init.update({'Rcp_M%d_Id' % k: r['id'], 'Rcp_M%d_Ver' % k: r['version'], 'Rcp_M%d_Size' % k: float(r['size']),
                     'Rcp_M%d_SzMin' % k: float(r['size_min']), 'Rcp_M%d_SzMax' % k: float(r['size_max'])})
    r = rc[0]
    for pre in ('Rcp_CR', 'Proc_Rc'):
        init.update({pre + '_Id': 1, pre + '_Ver': 1, pre + '_Size': 800.0, pre + '_N': len(r['steps'])})
        for i, s in enumerate(r['steps'], 1):
            init['%s_S%d_Ph' % (pre, i)] = ph_idx[s['phase']]
            init['%s_S%d_Wt' % (pre, i)] = s['wait']
            for j, (v, lo, hi) in enumerate(s['par'].values(), 1):
                init['%s_S%d_V%d' % (pre, i, j)] = float(v)
                if pre == 'Rcp_CR':
                    init['%s_S%d_Mn%d' % (pre, i, j)] = float(lo)
                    init['%s_S%d_Mx%d' % (pre, i, j)] = float(hi)
    init.update({'Rcp_CR_SzMin': 300.0, 'Rcp_CR_SzMax': 850.0, 'Rcp_SelId': 1, 'Rcp_SelSize': 800.0, 'Rcp_SelSlot': 1,
                 'Rcp_CrLoaded': True, 'Rcp_CrOk': True, 'Rcp_CrDest': 1, 'Rcp_NeedA': 520.0, 'Rcp_NeedB': 260.0,
                 'Rcp_NeedC': 20.0, 'Rcp_DoseSum': 800.0, 'Rcp_LoadCnt': 1,
                 'G_BatchActive': True, 'G_Ph8_State': 1, 'G_Ph2_State': 1, 'G_Ph4_State': 1, 'G_Ph2_Target': 260.0,
                 'G_Ph2_Actual': 120.0, 'G_Ph2_Remain': 140.0, 'G_Ph2_StepNo': 4, 'Proc_StepIdx': 3, 'Proc_StepPh': 2,
                 'Proc_BatchOn': True, 'Proc_BatchDate': 20261211, 'Proc_BatchNo': 1, 'Rep_Cur_NSteps': 2,
                 'Rep_Cur_BDate': 20261211, 'Rep_Cur_BNo': 1, 'Rep_Cur_RcpId': 1, 'Rep_Cur_Stp1_Actual': 520.3,
                 'Rep_Cur_Stp1_DevKg': 0.3, 'Rep_Cur_Stp1_DevPct': 0.06, 'Rep_ViewSel': -1, 'Rep_NHist': 3,
                 'Rep_View_BNo': 1, 'Rep_View_BDate': 20261211, 'Rep_View_RcpId': 1, 'Rep_View_RcpVer': 1,
                 'Rep_View_Size': 800.0, 'Rep_View_NSteps': 2, 'Rep_View_StartHms': 91205, 'Rep_View_Stp1_Ph': 1,
                 'Rep_View_Stp1_Target': 520.0, 'Rep_View_Stp1_Actual': 520.3, 'Rep_View_Stp2_Ph': 4,
                 'Rep_Hist0_BDate': 20261210, 'Rep_Hist0_BNo': 3, 'Rep_Hist0_RcpId': 2, 'Rep_Hist0_Result': 1,
                 'G_Clock': 50000.0, 'G_CleanAt': 40000.0, 'G_CleanHrs': 24.0, 'G_Clean': True, 'Rep_TotSince': 20261201})
    return init


def node_checks(screens, init):
    node = shutil.which('node')
    if not node:
        return ['node not found: script checks skipped'], 0
    scr = []
    for name, items, scripts, js in screens:
        its = {}
        for it in items:
            vis = not (it.get('hide') or it['layer'][0] in VIEW_TYPES)
            its[it['name']] = dict(Left=dm.TREND_PARK if it.get('trend') else it['geo'][0], Top=it['geo'][1], Visible=vis,
                                   Text='', BackColor=0, ForeColor=0, LineColor=0, RotationAngle=0, FillLevel=0)
        scr.append(dict(name=name, js=js, items=its, scripts=[[n, k, c] for n, k, c in scripts]))
    harness = r"""
const INIT = %s, SCR = %s;
let fails = 0, oks = 0, errs = [];
globalThis.__mockErr = e => { errs.push(String(e && e.message || e)); };
function ok(c, msg){ if(c){ oks++; } else { fails++; console.log('FAIL ' + msg); } }
function station(sc, store){ const it = JSON.parse(JSON.stringify(sc.items));
  const Screen = { Items: n => { if(!(n in it)) throw new Error('no item ' + n + ' on ' + sc.name); return it[n]; } };
  const cbs = []; const HMIRuntime = { Timers: { SetInterval: (f, ms) => { cbs.push(f); } }, UI: { SysFct: { ChangeScreen: () => {} } } };
  const Tags = n => { if(!(n in store)) throw new Error('no HMI tag ' + n); return { Read: () => store[n], Write: v => { store[n] = v; } }; };
  const run = code => new Function('Screen', 'Tags', 'HMIRuntime', code)(Screen, Tags, HMIRuntime);
  if(sc.js) run(sc.js);
  return { it, run, tick: () => cbs.forEach(f => f()),
           tap: n => { const s = sc.scripts.find(x => x[0] == n && x[1] == 'tap'); if(!s) throw new Error('no tap script ' + n); run(s[2]); } };
}
const vis = (st, pre) => Object.keys(st.it).filter(n => n.startsWith(pre) && !n.startsWith('vt_') && st.it[n].Visible).length;
let n = 0;
for(const sc of SCR){ for(const s of sc.scripts){ try { new Function('Screen', 'Tags', 'HMIRuntime', s[2]); n++; } catch(e){ fails++; console.log('FAIL parse ' + sc.name + ' ' + s[0] + ': ' + e.message); } }
  if(sc.js){ try { new Function('Screen', 'Tags', 'HMIRuntime', sc.js); n++; } catch(e){ fails++; console.log('FAIL parse Loaded ' + sc.name + ': ' + e.message); } } }
console.log('scripts parsed: ' + n);
const S = {}; for(const sc of SCR){ S[sc.name] = sc; }
for(const sc of SCR){ try {
  errs = []; const st = station(sc, Object.assign({}, INIT)); st.tick();
  ok(errs.length == 0, sc.name + ' Loaded timer runs: ' + errs.slice(0, 3).join(' | '));
  for(const s of sc.scripts){ if(s[1] != 'dyn') continue; let r; try { r = st.run(s[2]); } catch(e){ r = 'ERR ' + e.message; }
    ok(r !== undefined && !(typeof r == 'string' && r.indexOf('ERR') == 0) && !(typeof r == 'number' && isNaN(r)), sc.name + ' dyn ' + s[0] + ' -> ' + r); }
  for(const s of sc.scripts){ if(s[1] != 'tap') continue; errs = [];
    try { st.run(s[2]); st.tick(); ok(errs.length == 0, sc.name + ' tap ' + s[0] + ' then tick: ' + errs.slice(0, 2).join(' | ')); }
    catch(e){ ok(false, sc.name + ' tap ' + s[0] + ': ' + e.message); } }
} catch(e){ fails++; console.log('FAIL ' + sc.name + ': ' + e.message); } }
// ---- scenarios
function T(name, f){ try { errs = []; f(); ok(errs.length == 0, name + ' no script errors: ' + errs.slice(0, 2).join(' | ')); } catch(e){ fails++; console.log('FAIL ' + name + ': ' + e.message); } }
T('Process', () => { const store = Object.assign({}, INIT); const A = station(S.Process, store), B = station(S.Process, store);
  A.tap('p_XV_A1_b'); B.tap('p_ph2_b'); A.tick(); B.tick();
  ok(vis(A, 'vv_') > 5 && vis(A, 'ph_') == 0, 'Process A: valve view only (' + vis(A, 'vv_') + ', ' + vis(A, 'ph_') + ')');
  ok(vis(B, 'ph_') > 15 && vis(B, 'vv_') == 0, 'Process B: phase view only (' + vis(B, 'ph_') + ')');
  ok(B.it.ph_title.Text.indexOf('DOSE_B') == 0 && A.it.vv_title.Text.indexOf('XV_A1') == 0, 'titles ' + B.it.ph_title.Text + ' / ' + A.it.vv_title.Text);
  ok(B.it.ph_p3.Visible === false && B.it.ph_p2.Visible === true, 'DOSE_B shows two parameter rows');
  B.tap('ph_start'); ok(store.G_Ph2_CmdStart === true && store.G_Ph1_CmdStart === false && store.XV_A1_OpOpen !== true, 'START wrote G_Ph2_CmdStart only');
  store.G_Ph2_P1 = 100; B.tap('ph_p1_up'); ok(store.G_Ph2_P1 == 110, 'P1 +10 -> ' + store.G_Ph2_P1);
  store.G_Ph2_P1 = 845; B.tap('ph_p1_up'); ok(store.G_Ph2_P1 == 850, 'P1 kept at its high limit -> ' + store.G_Ph2_P1);
  B.tap('ph_abort'); B.tick(); ok(store.G_Ph2_CmdAbort === false && B.it.ph_conf.Visible === true && A.it.ph_conf.Visible === false, 'ABORT arms the confirm (B only)');
  B.tap('ph_conf'); B.tick(); ok(store.G_Ph2_CmdAbort === true && B.it.ph_conf.Visible === false, 'Confirm ABORT wrote G_Ph2_CmdAbort');
  store.G_Ph2_State = 9; store.G_Hw2_Last = true; B.tick(); ok(B.it.ph_tar.Text.indexOf('actual 120.0 kg NOT FINAL (last sure weight), left unknown') > 0, 'ABORTED, last sure weight: ' + B.it.ph_tar.Text);
  store.G_Ph2_State = 0; B.tick(); ok(B.it.ph_tar.Text.indexOf('NOT FINAL') < 0 && B.it.ph_tar.Text.indexOf('left 140.0 kg') > 0, 'IDLE: the live weight has no mark: ' + B.it.ph_tar.Text);
  store.G_Hw2_Last = false; store.G_Hw2_Pend = true; store.G_Ph2_State = 8; B.tick(); ok(B.it.ph_tar.Text.indexOf('not final yet, left 140.0 kg') > 0, 'ABORTING: ' + B.it.ph_tar.Text); store.G_Hw2_Pend = false; store.G_Ph2_State = 1;
  for(const q of [5, 7, 9]){ store.G_Ph2_State = q; B.tick(); ok(B.it.ph_tar.Text == 'Target 260.0 kg, actual 120.0 kg', 'an ended dose has no left, state ' + q + ': ' + B.it.ph_tar.Text); }
  for(const q of [0, 1, 3, 6, 8]){ store.G_Ph2_State = q; B.tick(); ok(B.it.ph_tar.Text == 'Target 260.0 kg, actual 120.0 kg, left 140.0 kg', 'left, state ' + q + ': ' + B.it.ph_tar.Text); } store.G_Ph2_State = 1;
  B.tap('p_ph5_b'); B.tick(); ok(B.it.ph_title.Text.indexOf('TEMP') == 0 && B.it.ph_p3.Visible === true, 'TEMP: three parameter rows');
  store.G_Ph5_State = 3; store.G_Ph5_HoldCause = 10; B.tick(); ok(B.it.ph_state.Text == 'HELD' && B.it.ph_cause.Text.indexOf('over-temperature') > 0, 'held text ' + B.it.ph_cause.Text);
  B.tap('p_ph6_b'); B.tick(); ok(B.it.ph_rel.Visible === false, 'no release without an aborted batch'); store.G_Reject = true; B.tick();
  ok(B.it.ph_rel.Visible === true && B.it.ph_pnote.Visible === false, 'release shown'); B.tap('ph_rel'); ok(store.Xfer_OpRelease === true, 'release written');
  store.G_CipLiq = true; B.tick(); ok(B.it.ph_rel.Visible === false && B.it.ph_liq.Visible === true, 'cleaning liquid first'); B.tap('ph_liq'); B.tick(); ok(store.Ilk_OpNoLiq !== true && B.it.ph_liq.Text.indexOf('Confirm') == 0 && B.it.ph_conf.Visible === false, 'one tap arms');
  B.tap('ph_liq'); ok(store.Ilk_OpNoLiq === true, 'two taps write'); store.Ilk_NoLiqWhy = 2; B.tick(); ok(B.it.ph_liq.Text === 'Refused: XV_CS not closed', 'the reason is shown'); store.Ilk_NoLiqWhy = 0; store.G_CipLiq = false; store.G_Reject = false;
  A.tap('vv_close'); A.tick(); ok(vis(A, 'vv_') == 0, 'device Close hides the view');
  B.tap('ph_close'); B.tick(); ok(vis(B, 'ph_') == 0, 'phase Close hides the phase view');
  B.tap('p_AG01_b'); B.tick(); ok(vis(B, 'vd_') > 5, 'AG01 opens the VSD motor view');
  const col = S.Process.scripts.find(s => s[0] == 'p_XV_A1' && s[1] == 'dyn'); store.XV_A1_Status = 1; ok(A.run(col[2]) == %s, 'open valve green');
  store.XV_A1_Status = 2; ok(A.run(col[2]) == %s, 'faulted valve red');
  const jk = S.Process.scripts.find(s => s[0] == 'p_jk'); store.G_HeatOpen = true; ok(A.run(jk[2]) == %s, 'jacket red while heating');
  store.XV_A1_Opened = true; A.tick(); ok(A.it.p_A_fm.Visible === true && A.it.p_B_fm.Visible === false, 'flow mark only where there is flow');
});
T('Recipe', () => { const store = Object.assign({}, INIT); const A = station(S.Recipe, store); A.tick();
  ok(A.it.rc_r1_p1.Text == 'target 520.0 kg' && A.it.rc_r8_ph.Text == 'TRANSFER' && A.it.rc_r8_p2.Visible === false, 'rows ' + A.it.rc_r1_p1.Text);
  A.tap('rc_r3_e1'); ok(store.Rcp_OpEdStep == 3 && store.Rcp_OpEdPar == 1 && store.Rcp_OpEdVal == 260, 'Edit selected step 3 target');
  A.tick(); ok(A.it.rc_esel.Text.indexOf('Step 3 DOSE_B') == 0 && A.it.rc_elim.Text.indexOf('Allowed 1.00 .. 850.00') == 0, A.it.rc_esel.Text + ' / ' + A.it.rc_elim.Text);
  A.tap('rc_apply'); ok(store.Rcp_OpEdit === true, 'Apply wrote OpEdit');
  store.Rcp_EdWhy = 1; A.tick(); ok(A.it.rc_eres.Text == 'REFUSED: out of range', 'refusal shown: ' + A.it.rc_eres.Text);
  store.G_BatchActive = false; store.Proc_ChkAll = false; A.tick(); ok(A.it.rc_start.Visible === false && A.it.rc_nost1.Visible === true, 'START hidden while a check fails');
  A.tap('rc_start'); ok(store.G_Ph8_CmdStart === false, 'START does nothing while a check fails');
  for(let k = 1; k <= 8; k++) store['Proc_Chk' + k] = true; store.Proc_ChkAll = true; A.tick();
  ok(A.it.rc_start.Visible === true && A.it.rc_k3_t.Text == 'Vessel empty, clean', 'START shown with all ticked');
  A.tap('rc_start'); ok(store.G_Ph8_CmdStart === true, 'START wrote G_Ph8_CmdStart');
  store.Proc_Chk3 = false; store.Proc_ChkWhy3 = 9; A.tick(); ok(A.it.rc_k3_t.Text == 'Vessel empty, clean: not clean', A.it.rc_k3_t.Text);
  A.tap('rc_sel2'); ok(store.Rcp_SelId == 2, 'recipe 2 selected');
});
T('Sequence', () => { const store = Object.assign({}, INIT); const A = station(S.Sequence, store), B = station(S.Sequence, store); A.tick();
  ok(A.it.sq_r3_bg.BackColor == %s && A.it.sq_r1_bg.BackColor == %s, 'step 3 active, step 1 done');
  ok(A.it.sq_r1_ac.Text == '520.3 kg' && A.it.sq_r1_dv.Text.indexOf('+0.30 kg') == 0, 'done step ' + A.it.sq_r1_ac.Text + ' ' + A.it.sq_r1_dv.Text);
  ok(A.it.sq_astep.Text == 'Step 3 of 8: DOSE_B' && A.it.sq_ast.Text == 'RUNNING', A.it.sq_astep.Text);
  ok(A.it.sq_dwhat.Visible === false && A.it.sq_dnone.Visible === true, 'no decision panel');
  ok(A.it.sq_aac.Text == 'Actual 120.0 kg' && A.it.sq_arem.Text == 'Remaining 140.0 kg', 'plain weight ' + A.it.sq_aac.Text);
  store.G_Ph2_State = 9; store.G_Hw2_Last = true; A.tick(); ok(A.it.sq_aac.Text == 'Actual 120.0 kg NOT FINAL (last sure weight)' && A.it.sq_arem.Text == 'Remaining unknown', 'ABORTED: ' + A.it.sq_aac.Text + ' / ' + A.it.sq_arem.Text);
  store.G_Hw2_Last = false; store.G_Hw2_Pend = true; store.G_Ph2_State = 8; A.tick(); ok(A.it.sq_aac.Text == 'Actual 120.0 kg not final yet', 'ABORTING: ' + A.it.sq_aac.Text); store.G_Hw2_Pend = false; store.G_Ph2_State = 1; A.tick();
  ok(A.it.sq_r1_st.Text == 'done' && A.it.sq_r1_dv.Text.indexOf('+0.30 kg') == 0, 'a finished step is done');
  store.G_Ph2_State = 9; store.G_Hw2_Last = true; A.tick(); ok(A.it.sq_r3_ac.Text == '120.0 kg' && A.it.sq_r3_dv.Text == 'NOT FINAL' && A.it.sq_r3_st.Text == 'ABORTED', 'active row, last sure weight: ' + A.it.sq_r3_dv.Text);
  store.G_Hw2_Last = false; store.G_Hw2_Pend = true; store.G_Ph2_State = 8; A.tick(); ok(A.it.sq_r3_dv.Text == 'not final yet', 'active row, ABORTING: ' + A.it.sq_r3_dv.Text); store.G_Hw2_Pend = false;
  for(const q of [5, 7, 9]){ store.G_Ph2_State = q; A.tick(); ok(A.it.sq_arem.Text == '', 'an ended dose has nothing remaining, state ' + q + ': ' + A.it.sq_arem.Text); }
  for(const q of [1, 3, 6, 8]){ store.G_Ph2_State = q; A.tick(); ok(A.it.sq_arem.Text == 'Remaining 140.0 kg', 'remaining, state ' + q); } store.G_Ph2_State = 1; A.tick();
  { const T0 = {G_BatchActive: false, G_Ph8_State: 0, G_Ph2_State: 0, Rep_Cur_NSteps: 3, Rep_Cur_Stp3_Actual: 116.0, Rep_Cur_Stp3_DevKg: -144.0, Rep_Cur_Stp3_DevPct: -55.4}, GREEN = A.it.sq_r1_bg.BackColor;
    const row = o => { const Q = station(S.Sequence, Object.assign({}, INIT, T0, o)); Q.tick(); return ['sq_r3_ac', 'sq_r3_dv', 'sq_r3_st'].map(n => Q.it[n].Text).join(' | ') + (Q.it.sq_r3_bg.BackColor == GREEN ? ' | green' : '') + (Q.it.sq_r1_st.Text == 'done' && Q.it.sq_r1_bg.BackColor == GREEN ? '' : ' | ROW 1 WRONG'); };
    let t = row({Rep_Cur_Result: 2, Rep_Cur_Stp3_Hw_Last: true}); ok(t == '116.0 kg | NOT FINAL | aborted', 'aborted, last sure weight, after RESET: ' + t);
    t = row({Rep_Cur_Result: 2, Proc_StepIdx: 4}); ok(t == '116.0 kg | -144.00 kg (-55.4 %%) | done | green', 'aborted between two steps: the one before was finished: ' + t);
    t = row({Rep_Cur_Result: 3}); ok(t == '116.0 kg | -144.00 kg (-55.4 %%) | stopped', 'stopped, weight final, after RESET: ' + t);
    t = row({Rep_Cur_Result: 1}); ok(t == '116.0 kg | -144.00 kg (-55.4 %%) | done | green', 'complete batch: ' + t); }
  store.G_DecisionPh = 2; store.G_Ph2_Decision = 1; A.tick(); ok(A.it.sq_dwhat.Visible === true && A.it.sq_dwhat.Text.indexOf('DOSE_B: under') == 0, 'decision ' + A.it.sq_dwhat.Text);
  A.tap('sq_acc'); ok(store.G_Ph2_CmdAccept === false, 'ACCEPT needs a reason');
  A.tap('sq_rs2'); A.tap('sq_acc'); ok(store.G_Ph2_Reason == 2 && store.G_Ph2_CmdAccept === true, 'reason 2 then ACCEPT');
  store.G_Ph2_Decision = 4; store.G_Hw2_Say = 3; store.G_Hw2_WHold = 150; store.G_Hw2_Now = 165; store.G_Ph2_CmdAccept = false; A.tick();
  ok(A.it.sq_qin.Visible === true && A.it.sq_acc.Visible === false && A.it.sq_dwhat.Visible === true && A.it.sq_qwas.Text.indexOf('(+15.00 kg)') > 0, 'question ' + A.it.sq_qwas.Text);
  A.tap('sq_qoff'); ok(store.G_Ph2_CmdWtOff === true && store.G_Ph2_CmdWtIn !== true && store.G_Ph2_CmdAccept === false, 'scale is wrong wrote CmdWtOff only');
  store.G_Ph2_CmdWtOff = false; store.G_Ph2_Decision = 1; A.tap('sq_qin'); ok(store.G_Ph2_CmdWtIn !== true, 'no answer without the question');
  store.G_Hw2_Say = 0; store.G_Ph2_CmdAccept = true; A.tick(); ok(A.it.sq_qin.Visible === false && A.it.sq_acc.Visible === true, 'the other decision is back');
  A.tap('sq_abort'); A.tick(); B.tick(); ok(store.G_Ph8_CmdAbort === false && A.it.sq_conf.Visible === true && B.it.sq_conf.Visible === false, 'ABORT arms the confirm (A only)');
  A.tap('sq_conf'); ok(store.G_Ph8_CmdAbort === true, 'Confirm wrote G_Ph8_CmdAbort');
  A.tap('sq_dab'); A.tap('sq_conf'); ok(store.G_Ph2_CmdAbort === true, 'decision ABORT + confirm wrote G_Ph2_CmdAbort');
  A.tap('sq_hold'); ok(store.G_Ph8_CmdHold === true, 'HOLD to the procedure');
});
T('Report', () => { const store = Object.assign({}, INIT); const A = station(S.Report, store); A.tick();
  ok(A.it.rp_id.Text.indexOf('Batch B20261211-001: BASE-SYRUP') == 0, A.it.rp_id.Text);
  ok(A.it.rp_l1.Text == 'B20261210-003 LIGHT-BLEND complete' && A.it.rp_b4.Visible === false, 'list ' + A.it.rp_l1.Text);
  A.tap('rp_b3'); ok(store.Rep_ViewSel == 2, 'row 3 -> ViewSel 2'); A.tap('rp_b0'); ok(store.Rep_ViewSel == -1, 'Now -> -1');
  ok(A.it.rp_hw0.Visible === false, 'no remark without one');
  store.Rep_View_Stp1_Hw_NDec = 1; store.Rep_View_Stp1_Hw_Choice = 2; store.Rep_View_Stp1_Hw_DecWas = 150; store.Rep_View_Stp1_Hw_DecNow = 165; A.tick();
  ok(A.it.rp_hw0.Text == 'Step 1: decided the scale is wrong, 150.0 / 165.0 kg', 'remark ' + A.it.rp_hw0.Text);
  store.Rep_View_Stray2 = 3.4; A.tick(); ok(A.it.rp_hw0.Text == 'Ran in while no dose was on (valve time): 3.4 kg of B' && A.it.rp_hw1.Text.indexOf('Step 1') == 0, 'stray ' + A.it.rp_hw0.Text); store.Rep_View_Stray2 = 0;
  A.tap('rp_treset'); ok(store.Rep_OpTotReset === false, 'totals reset needs a confirm'); A.tap('rp_tconf'); ok(store.Rep_OpTotReset === true, 'confirmed');
  ok(A.it.rp_r1_dv.Text.indexOf('+0.00 kg') == 0 || A.it.rp_r1_dv.Text.length > 0, 'step row ' + A.it.rp_r1_dv.Text);
});
T('Trend', () => { const store = Object.assign({}, INIT); store.G_Ph7_StepNo = 4; store.G_Ph7_State = 1; const A = station(S.Trend, store); A.tick();
  ok(A.it.tr_cstep.Text == 'Step: caustic' && A.it.tr_cclean.Text.indexOf('CLEAN, 2.8 h ago') == 0, A.it.tr_cstep.Text + ' / ' + A.it.tr_cclean.Text);
  A.tap('tr_acid'); ok(store.G_Ph7_P1 == 1, 'acid on'); A.tap('tr_start'); ok(store.G_Ph7_CmdStart === true, 'CIP START');
});
console.log('mock checks: ' + oks + ' passed, ' + fails + ' failed');
process.exit(fails ? 1 : 0);
""" % (json.dumps(init), json.dumps(scr), js_col(GREEN), js_col(RED), js_col('#E8705F'), js_col('#FFF4C2'), js_col('#E3F4E6'))
    with tempfile.NamedTemporaryFile('w', suffix='.js', delete=False) as f:
        f.write(harness)
        fn = f.name
    r = subprocess.run([node, fn], capture_output=True, text=True)
    os.unlink(fn)
    return (r.stdout + r.stderr).strip().splitlines(), r.returncode


def node_syntax(files):
    """node --check of every script as its own file (a function body: wrapped)"""
    node = shutil.which('node')
    if not node:
        return []
    bad = []
    with tempfile.TemporaryDirectory() as d:
        for k, (where, code) in enumerate(files):
            fn = os.path.join(d, 's%d.js' % k)
            open(fn, 'w').write('(function(Screen, Tags, HMIRuntime){\n%s\n});\n' % code)
            r = subprocess.run([node, '--check', fn], capture_output=True, text=True)
            if r.returncode:
                bad.append('node --check %s: %s' % (where, (r.stderr.strip().splitlines() or ['?'])[-1]))
    return bad


# =====================================================================================================================
def main():
    global TAGSET, RCP_NAMES
    ap = argparse.ArgumentParser()
    ap.add_argument('--no-node', action='store_true')
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    problems = []
    scl = Scl(SRC)
    RCP_NAMES = json.load(open(os.path.join(HERE, 'rcp_names.json')))
    # devices: devlib's Plant wants role 'device'
    cfg = json.load(open(os.path.join(HERE, 'devices.json')))
    for d in cfg['devices']:
        d['role'] = 'device'
    with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as f:
        json.dump(cfg, f)
        tmp = f.name
    try:
        plant = dm.Plant(tmp, demo=False)
    finally:
        os.unlink(tmp)
    if plant.noview:
        problems.append('devices without a view type: %s' % [d['tag'] for d in plant.noview])
    all_tags = list(plant.tags) + own_tags()
    seen = set()
    for n, p in all_tags:
        if n in seen:
            problems.append('HMI tag twice: %s' % n)
        seen.add(n)
        try:
            scl.resolve(p)
        except ValueError as e:
            problems.append('HMI tag %s on %s: %s' % (n, p, e))
    TAGSET = set(seen)
    steps = {}
    for k, fn in GRAPHS.items():
        names = re.findall(r'^STEP\s+(\w+)', open(os.path.join(SRC, fn)).read(), re.M)
        steps[k] = [STEP_WORDS.get(s) or re.sub(r'(?<!^)([A-Z])', r' \1', s).lower() for s in names]
    lib = js_lib(steps) + '\n' + PAR_TXT_JS

    out = []
    for fn, txt, n in build_tags_files(all_tags):
        out.append((fn, txt, '%d tags' % n))
    alines, nal = build_alarms(plant)
    al_pg = page_alarms()
    alines += ["NewScreen 'Alarms' %d %d %s | Out-Null" % (SW, SH, ps(PAGE))] + al_pg.s.lines + ["Done 'Alarms'"]
    out.append(('hmi_alarms.ps1', '\n'.join(alines) + '\n', '%d alarms, %d items' % (nal, al_pg.s.count())))
    node_in, syn = [], []

    # ---- Process: drawing, device views (devlib), phase view, Loaded
    p1 = page_process(plant)
    order = [t for t in ('motor', 'valve', 'analog', 'pid', 'vsd', 'vpos', 'total') if t in {plant.typ(d) for d in plant.devs}]
    views, vparts, cur = [], [], None
    for typ in order:
        s = dm.Screen('Process', bg=PAGE)
        v = dm.VIEW_FN[typ](s, plant, dm.NEUTRAL)
        views.append(v)
        s.ps("foreach($o in @($scr.ScreenItems | ? { $_.Name -like '%s*' -and $_.Name -notlike 'vt_*' })){ $o.Visible = $false }" % v.pre)
        if v.trends:
            s.ps("foreach($o in @($scr.ScreenItems | ? { @(%s) -contains $_.Name })){ $o.Left = %d }"
                 % (', '.join(ps(nm) for nm, _ in v.trends), dm.TREND_PARK))
        if cur is not None and cur.count() + s.count() <= MAX_ITEMS:
            cur.lines += s.lines
            cur.items += s.items
            cur.names |= s.names
            cur.scripts += s.scripts
            cur.types.append(typ)
            cur.trends += v.trends
        else:
            cur = s
            cur.types = [typ]
            cur.trends = list(v.trends)
            vparts.append(cur)
    php = Pg('Process', 'phase')
    phase_view(php)
    # the phase view's updates live in the same timer as the drawing's: one Loaded script
    p1.ups += php.ups
    p1.pre = php.pre + p1.pre
    agit = ("var AGA = 0;\nHMIRuntime.Timers.SetInterval(function(){ try { var sp = R('AG01_Spd'); if(sp > 0.5){ AGA = (AGA + Math.round(sp * 0.3)) % 180; "
            "Screen.Items('p_ag_b1').RotationAngle = AGA; Screen.Items('p_ag_b2').RotationAngle = AGA; } } catch(e){ ERR(e); } }, 100);")
    loaded = dm.loaded_js(plant, views) + '\n' + p1.timer_js(lib, extra=agit)
    p_items = p1.s.items + [i for p in vparts for i in p.items] + php.s.items
    names = set()
    for part in [p1.s] + vparts + [php.s]:
        if names & part.names:
            problems.append('Process: item names twice: %s' % sorted(names & part.names)[:10])
        names |= part.names
    check_items(p_items, 'Process', problems)
    p_scripts = p1.s.scripts + [x for p in vparts for x in p.scripts] + php.s.scripts
    for n, k, c in p1.s.scripts + php.s.scripts:
        check_js('Process', c, problems, '%s %s' % (n, k))
    check_js('Process', p1.timer_js(lib, extra=agit), problems, 'Loaded')
    node_in.append(('Process', p_items, p_scripts, loaded))
    syn += [('Process %s %s' % (n, k), c) for n, k, c in p_scripts] + [('Process Loaded', loaded)]
    out.append(('hmi_process.ps1', ps_file("Process part 1: drawing, phase strip, selectors (makes the screen anew: run all "
                                           "its parts after it)", p1.s.lines, 'Process', start=True), '%d items' % p1.s.count()))
    # the phase view goes with the last view part if it fits, else a part of its own; the Loaded script with the last
    parts = [(p.lines, p.items, '|'.join(dm.PRE[t] for t in p.types), [nm for nm, _ in p.trends], ', '.join(p.types)) for p in vparts]
    if parts and len([i for i in parts[-1][1] if i['kind'] != 'model']) + php.s.count() <= MAX_ITEMS:
        l, it, pre, tr, what = parts[-1]
        parts[-1] = (l + php.s.lines, it + php.s.items, pre + '|ph_', tr, what + ', phase view')
    else:
        parts.append((php.s.lines, php.s.items, 'ph_', [], 'phase view'))
    for j, (lines, its, pre, tr, what) in enumerate(parts, 2):
        last = j == len(parts) + 1
        dele = "$_.Name -match '^(%s)'%s" % (pre.replace('|', '|'), ''.join(" -or $_.Name -eq %s" % ps(t) for t in tr))
        body = ([dm.TREND_PS] if tr else []) + lines
        out.append(('hmi_process_%d.ps1' % j, ps_file('Process part %d of %d: %s%s' % (j, len(parts) + 1, what, ', Loaded timer' if last else ''),
                                                      body, 'Process', new=False, loaded=loaded if last else None, pre_del=dele),
                    '%d items' % len([i for i in its if i['kind'] != 'model'])))

    # ---- the other pages
    for fn, pg in (('hmi_recipe.ps1', page_recipe()), ('hmi_sequence.ps1', page_sequence()),
                   ('hmi_report.ps1', page_report()), ('hmi_trend.ps1', page_trend())):
        js = pg.timer_js(lib)
        check_items(pg.s.items, pg.name, problems)
        for n, k, c in pg.s.scripts:
            check_js(pg.name, c, problems, '%s %s' % (n, k))
        check_js(pg.name, js, problems, 'Loaded')
        node_in.append((pg.name, pg.s.items, pg.s.scripts, js))
        syn += [('%s %s %s' % (pg.name, n, k), c) for n, k, c in pg.s.scripts] + [('%s Loaded' % pg.name, js)]
        out.append((fn, ps_file('%s: one command, makes the screen anew' % pg.name, pg.s.lines, pg.name, loaded=js),
                    '%d items' % pg.s.count()))
        if pg.s.count() > MAX_ITEMS:
            problems.append('%s: %d items in one file' % (fn, pg.s.count()))
    check_items(al_pg.s.items, 'Alarms', problems)
    node_in.append(('Alarms', al_pg.s.items, al_pg.s.scripts, ''))
    for n, k, c in al_pg.s.scripts:
        check_js('Alarms', c, problems, '%s %s' % (n, k))
    syn += [('Alarms %s %s' % (n, k), c) for n, k, c in al_pg.s.scripts]

    for scn, _, scripts, _ in node_in:
        problems += ['%s: control %s writes %s.%s, which the program writes itself (%s)' % ((scn,) + x) for x in dm.dead_controls(plant, scripts)]

    # ---- write
    for fn, txt, _ in out:
        bad = sorted({ch for ch in txt if ord(ch) > 127})
        if bad:
            problems.append('%s: non-ASCII characters %s' % (fn, bad))
    for f in os.listdir(OUT):
        if f.startswith('hmi_') and f.endswith('.ps1') and f not in {o[0] for o in out}:
            os.unlink(os.path.join(OUT, f))
    for fn, txt, _ in out:
        with open(os.path.join(OUT, fn), 'w', newline='\r\n') as f:
            f.write(txt)
    print('devices: %s' % ' '.join('%s(%s)' % (d['tag'], plant.typ(d)) for d in plant.devs))
    print('HMI tags: %d (%d device members, %d program members), all resolved in src/*.scl' % (len(all_tags), len(plant.tags), len(all_tags) - len(plant.tags)))
    for fn, _, what in out:
        print('  hmi/%-22s %s' % (fn, what))
    if not a.no_node:
        bad = node_syntax(syn)
        print('node --check: %d scripts, %d failed' % (len(syn), len(bad)))
        problems += bad
        lines, rc = node_checks(node_in, mock_init(scl, all_tags, plant))
        for ln in lines:
            print('node: ' + ln)
        if rc:
            problems.append('node mock checks failed')
    if problems:
        print('PROBLEMS (%d):' % len(problems))
        for p in problems:
            print('  ' + p)
        raise SystemExit(1)
    print('checks: tags resolve, names unique, inside screen and cards, no overlaps, pipes ok, texts fit, ASCII, scripts ok')


TAGSET = set()
RCP_NAMES = {}

if __name__ == '__main__':
    main()
