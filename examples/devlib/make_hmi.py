#!/usr/bin/env python3
"""Generate the WinCC Unified operator screens of the device library's demo plant T01 (MTP1000, 1280 x 800).

Reads devices.json and the pins of the library types from src/*.scl, writes one PowerShell command per step (each
runs alone: tia.sh run - 900 < <file>), in this order:

    hmi_tags.ps1            HMI tags <TAG>_<member> for every device (members by type), T01_*, Demo_PlantRun
    hmi_alarms.ps1          discrete alarms per device (classes by type) and the screen 'Alarms'
    hmi_ov1.ps1             screen 'Ov1_HP' (style 1, high performance), part 1: the overview of T01 (start screen)
    hmi_ov1_views<n>.ps1    'Ov1_HP' parts 2..: the shared device views (one per type), the last one the Loaded timer
    hmi_ov2.ps1             screen 'Ov2_Trad' (style 2, traditional), part 1
    hmi_ov2_views<n>.ps1    'Ov2_Trad' parts 2..

Both overviews are drawn by ONE function (overview) with a style table (STYLES); the motor view too (view_motor);
the valve, analog and PID views use one neutral style on both screens.

The device views are route B (HMI.md, as examples/confroom): one overlay per type on each overview, hidden at
start; the selected device is the Left of the hidden item 'dv_sel' (index into the device list D), the tab the Left of
'dv_tab'. Both are properties of this station's own screen, so each operator station selects for itself. The screen's
Loaded timer fills the view from Tags(<tag> + '_<member>'); every button reads the selection when it is pressed.

    python3 make_hmi.py                 # write the files and check them (text fit, overlap, inside screen, ASCII)
    python3 make_hmi.py --preview DIR   # also draw ov1.png / ov2.png and one picture per view (static layout)
    python3 make_hmi.py --no-node       # skip the node checks (parse of every script, two-station mock run)

See HMI.md.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, 'src')
SW, SH = 1280, 800
MAX_ITEMS = 150                    # per command file (each well under 200)

# ---- the view panel (right of the overview) and the overview area ----
VX, VY, VW, VH = 760, 64, 512, 612
OVR = (8, 64, 744, 612)            # overview area
TREND_PARK = 1300                  # Left of a trend control not shown: outside the 1280 px screen

TYPEV = {'LibMotor': 'motor', 'LibValve': 'valve', 'LibAnalog': 'analog', 'LibPid': 'pid',
         'LibMotorVsd': 'vsd', 'LibValvePos': 'vpos', 'LibTotal': 'total'}           # stage 5 types too
PRE = {'motor': 'vm_', 'valve': 'vv_', 'analog': 'va_', 'pid': 'vp_', 'vsd': 'vd_', 'vpos': 'vq_', 'total': 'vz_'}

# ---- members of each type the screens use (HMI tag <TAG>_<member> on "<TAG>".<member>), checked against src ----
ILK_M = ['SafIlk%d' % i for i in range(1, 5)] + ['PrcIlk%d' % i for i in range(1, 5)] + ['Perm%d' % i for i in range(1, 5)]
ILK_V = ['Ilk%d' % i for i in range(1, 5)]
MEMBERS = {
    'motor': ['Status', 'Mode', 'OpMode', 'OpStart', 'OpStop', 'OpReset', 'OpAck', 'OpSvcDone', 'Sim', 'AutoCmd',
              'LocRem', 'Out', 'Running', 'Fault', 'FaultCode', 'Tripped', 'FirstOut', 'StartInh', 'StartWait',
              'RunHrs', 'Starts', 'RunHrsSvc', 'StartsSvc', 'MaintDue', 'FbTime', 'FbLoss', 'MaxStarts', 'StartWin',
              'MaintHrs', 'MaintStarts', 'AckIn', 'AckCtl'] + ILK_M,
    'valve': ['Status', 'Mode', 'OpMode', 'OpOpen', 'OpClose', 'OpReset', 'OpAck', 'Sim', 'AutoCmd', 'ZSO', 'ZSC',
              'Out', 'Opened', 'Closed', 'Fault', 'FaultCode', 'FirstOut', 'FailPos', 'TravTime', 'AckIn', 'AckCtl'] + ILK_V,
    'analog': ['Status', 'Pv', 'Bad', 'HH', 'H', 'L', 'LL', 'AlmHH', 'AlmH', 'AlmL', 'AlmLL', 'AlmBad', 'Supp', 'Sim',
               'SimVal', 'OpAck', 'Raw', 'RawLo', 'RawHi', 'EuLo', 'EuHi', 'BadLo', 'BadHi', 'BadDly', 'FiltT',
               'LimHH', 'LimH', 'LimL', 'LimLL', 'Hyst', 'DlyHL', 'DlyHHLL', 'SubstMode', 'SubstVal', 'AckIn', 'AckCtl'],
    'pid': ['Status', 'Pv', 'PvBad', 'Sp', 'Out', 'Mode', 'OpMode', 'OpSp', 'OpOut', 'OpAck', 'Forced', 'AtLim',
            'Err', 'Integ', 'AlmDev', 'TrkOn', 'TrkVal', 'Kp', 'Ti', 'Td', 'Dir', 'SpLo', 'SpHi', 'SpRate', 'OutLo',
            'OutHi', 'BadAct', 'SafeOut', 'DevLim', 'DevDly', 'PvLo', 'PvHi', 'AckIn', 'AckCtl'],
}
MEMBERS['vsd'] = MEMBERS['motor'] + ['AutoSpd', 'OpSpd', 'SpdMin', 'SpdMax', 'RampUp', 'RampDn', 'SpdSp', 'SpdRef', 'Spd', 'DrvOk']
MEMBERS['vpos'] = ['Status', 'Mode', 'OpMode', 'OpPos', 'OpReset', 'OpAck', 'Sim', 'AutoPos', 'PosRef', 'Pos', 'Out',
                   'Fault', 'FaultCode', 'FirstOut', 'Track', 'FailPos', 'PosRate', 'DevLim', 'DevTime', 'AckIn', 'AckCtl'] + ILK_V
MEMBERS['total'] = ['Status', 'Total', 'TotalDay', 'FlowAct', 'Pulses', 'FlowBad', 'Run', 'Cutoff', 'PulseQty',
                    'OpReset', 'OpAck', 'Sim', 'SimFlow', 'ParLim', 'AckIn', 'AckCtl']
PLANT_MEMBERS = {'PlantTank': ['LevelPct', 'Level', 'Qin', 'Qout', 'FcvPos', 'SupplyOk', 'LSHH01Ok']}
DEMO_TAGS = [('Demo_PlantRun', '"Demo".PlantRun')]

# ---- alarms per type (HMI.md "Alarms"): member, text, class, priority 1 high / 2 medium / 3 low ----
# Only the classes Alarm and Warning are proven (examples/confroom): low (maintenance) is mapped to Warning.
ALARMS = {
    'motor': [('Fault', 'fault (cause in the faceplate)', 'Alarm', 1), ('Tripped', 'safety trip', 'Alarm', 1),
              ('MaintDue', 'maintenance due', 'Warning', 3)],
    'valve': [('Fault', 'fault (cause in the faceplate)', 'Alarm', 1)],
    'analog': [('AlmHH', 'high high', 'Alarm', 1), ('AlmLL', 'low low', 'Alarm', 1),
               ('AlmBad', 'measurement bad', 'Alarm', 1), ('AlmH', 'high', 'Warning', 2), ('AlmL', 'low', 'Warning', 2)],
    'pid': [('AlmDev', 'control deviation', 'Warning', 2), ('Forced', 'output forced by a bad PV', 'Warning', 2)],
    'vpos': [('Fault', 'fault: position deviation', 'Alarm', 1)],
    'total': [('FlowBad', 'flow measurement bad: totals held', 'Warning', 2)],
}
ALARMS['vsd'] = ALARMS['motor']
# ---- status letter markers (HMI.md "The overview"), bit per type: the Status bits differ between the types ----
MARKERS = {
    'motor': [('M', 3), ('L', 4), ('I', 2), ('S', 5), ('MNT', 7)],
    'valve': [('M', 3), ('I', 2), ('S', 5)],
    'analog': [('S', 5)],
    'pid': [('M', 3), ('C', 9), ('T', 8)],
    'vpos': [('M', 3), ('I', 2), ('S', 5)],
    'total': [('S', 5)],
}
MARKERS['vsd'] = MARKERS['motor']
TABS = {
    'motor': [('op', 'Operation'), ('ilk', 'Interlocks'), ('alm', 'Alarms / limits'), ('mnt', 'Maintenance')],
    'valve': [('op', 'Operation'), ('ilk', 'Interlocks'), ('alm', 'Alarms / limits'), ('mnt', 'Maintenance')],
    'analog': [('op', 'Operation'), ('ilk', 'Interlocks'), ('alm', 'Alarms/limits'), ('mnt', 'Maintenance'), ('trd', 'Trend')],
    'pid': [('op', 'Operation'), ('ilk', 'Interlocks'), ('alm', 'Alarms/limits'), ('mnt', 'Maintenance'), ('trd', 'Trend')],
    'vsd': [('op', 'Operation'), ('spd', 'Speed'), ('ilk', 'Interlocks'), ('alm', 'Alarms/limits'), ('mnt', 'Maintenance')],
    'vpos': [('op', 'Operation'), ('ilk', 'Interlocks'), ('alm', 'Alarms / limits'), ('mnt', 'Maintenance')],
    'total': [('op', 'Operation'), ('alm', 'Alarms / limits'), ('mnt', 'Maintenance')],
}
# pens: no alarm colours (red / amber / yellow stay for alarms, ISA-101): PV near black, SP mid grey, output blue
TREND_PENS = {'analog': [('Pv', '#1E2830')], 'pid': [('Sp', '#8A949E'), ('Out', '#2F6FD6'), ('Pv', '#1E2830')]}
MOTOR_FAULTS = MOTOR_FAULTS_ = ['', 'no feedback after start', 'feedback after stop', 'feedback lost while running', 'overload']
VALVE_FAULTS = ['', 'not opened in the travel time', 'not closed in the travel time', 'both limit switches',
                'left its end position']

# ---- styles: 1 high performance (ISA-101), 2 traditional; NEUTRAL for the valve, analog and PID views ----
STYLES = [
    dict(n=1, scr='Ov1_HP', name='style 1: high performance (ISA-101)', other='Ov2_Trad', other_t='Style 2: traditional',
         page='#D5D9DD', hdr='#3B4651', hdr_ink='#FFFFFF', ink='#1E2830', ink2='#3E4C59',
         run='#4A5561', stop='#E6E9EC', trav='#9AA4AE', hi='#D0201B', med='#E8900C', low='#E6CF00', sim='#3B78D8',
         ilk=None, man=None, pipe='#7D8791', pipe_w=3, liquid='#AEBCCA', flow='#3B4651', bubble='#E6E9EC',
         edge='#4A5561', mk_bg='#ECEEF0', mk_ink='#1E2830', mk_col={}, flash_alt='#D5D9DD',
         v_bg='#ECEEF0', v_band='#3B4651', v_edge='#4A5561', b_on='#3B4651', b_on_ink='#FFFFFF', b_off='#DCE0E4', b_off_ink='#1E2830',
         legend=['dark = running / open, light = stopped / closed, mid = travelling',
                 'colour only when abnormal: red high, amber medium, yellow low priority',
                 'blue = simulated; a flashing square = not acknowledged']),
    dict(n=2, scr='Ov2_Trad', name='style 2: traditional', other='Ov1_HP', other_t='Style 1: high performance',
         page='#C9D1D9', hdr='#1F3A5A', hdr_ink='#FFFFFF', ink='#111820', ink2='#2E3A46',
         run='#1E9E3E', stop='#9AA5B1', trav='#A8DDB5', hi='#E0201B', med='#F2A21B', low='#F2D21B', sim='#3B78D8',
         ilk='#F28C28', man='#F2D21B', pipe='#2F6FD6', pipe_w=5, liquid='#4A90E2', flow='#FFFFFF', bubble='#FFFFFF',
         edge='#2E3A46', mk_bg='#FFFFFF', mk_ink='#111820',
         mk_col={'M': ('#F2D21B', '#111820'), 'I': ('#F28C28', '#111820'), 'S': ('#3B78D8', '#FFFFFF'),
                 'MNT': ('#F2D21B', '#111820'), 'L': ('#7A8794', '#FFFFFF'), 'C': ('#7A8794', '#FFFFFF'),
                 'T': ('#7A8794', '#FFFFFF')},
         flash_alt='#FFFFFF',
         v_bg='#F4F6F8', v_band='#1F3A5A', v_edge='#2E3A46', b_on='#1E9E3E', b_on_ink='#FFFFFF', b_off='#E4E8EC', b_off_ink='#111820',
         legend=['green = running / open, grey = stopped / closed, light green = travelling',
                 'red = fault, orange = interlocked, yellow = manual, blue = simulated',
                 'a flashing square = not acknowledged']),
]
NEUTRAL = dict(STYLES[0], v_bg='#F4F6F8', v_band='#22313F', v_edge='#5A6672', b_on='#22313F', b_on_ink='#FFFFFF',
               b_off='#E4E8EC', b_off_ink='#22313F', ink='#22313F', ink2='#3E4C59')
RED, AMBER_TXT, GREEN_TXT = '#C62828', '#8A4B00', '#1E7E34'


def js_col(h):
    return '0xFF' + h.lstrip('#').upper()


def ps(s):
    """PowerShell single-quoted string."""
    return "'" + str(s).replace("'", "''") + "'"


def js_str(s):
    return "'" + str(s).replace('\\', '\\\\').replace("'", "\\'") + "'"


def js_val(x):
    return json.dumps(x, separators=(',', ':'))


# =====================================================================================================================
def interfaces():
    """FB name -> {pin: (section, type, default)} of VAR_INPUT / VAR_OUTPUT from src/*.scl (SRC, set by --src)."""
    res = {}
    for fn in sorted(os.listdir(SRC)):
        if not fn.endswith('.scl'):
            continue
        txt = open(os.path.join(SRC, fn)).read()
        for m in re.finditer(r'FUNCTION_BLOCK "(\w+)"(.*?)\nBEGIN', txt, re.S):
            pins, sec = {}, None
            for line in m.group(2).splitlines():
                s = line.split('//')[0].strip()
                if s.startswith('END_VAR'):
                    sec = None
                    continue
                if s.startswith('VAR'):
                    sec = s
                    continue
                mm = re.match(r'(\w+)\s*:\s*([^;:=]+?)\s*(?::=\s*(.+?))?\s*;', s)
                if sec in ('VAR_INPUT', 'VAR_OUTPUT') and mm:
                    d = mm.group(3)
                    if d is not None:
                        d = d.strip().strip("'")
                    pins[mm.group(1)] = (sec, mm.group(2).strip(), d)
            res[m.group(1)] = pins
    return res


# a plain assignment the program makes only on a condition, so that a press on the page counts otherwise: (source file, member) -> the condition,
# in words. Every other assignment makes the control dead. Set by the caller for its own plant
OWN_WRITES = {}


def written_by_program():
    """(device tag, member) -> where the program writes it: tied in a call "TAG"(Member := ...), or assigned "TAG".Member := ...
    A control for such an input does nothing: the value is back in the next cycle."""
    why = {}
    for fn in sorted(os.listdir(SRC)):
        if not fn.endswith('.scl'):
            continue
        code = open(os.path.join(SRC, fn)).read()
        code = re.sub(r"\(\*.*?\*\)|//[^\n]*|'(?:[^'$\n]|\$.)*'", lambda m: "''" if m.group(0)[0] == "'" else ' ', code, flags=re.S)
        for m in re.finditer(r'"(\w+)"\s*\(', code):
            depth, i, args = 1, m.end(), []
            while depth and i < len(code):
                c = code[i]
                depth += (c == '(') - (c == ')')
                if depth == 1 and (c.isalpha() or c == '_') and not re.match(r'[\w"#.]', code[i - 1]):
                    a = re.match(r'(\w+)\s*:=', code[i:])
                    if a:
                        args.append(a.group(1))
                i += 1
            for a in args:
                why.setdefault((m.group(1), a), 'tied in the call, ' + fn)
        for m in re.finditer(r'"(\w+)"\.(\w+)\s*:=', code):
            if (fn, m.group(2)) not in OWN_WRITES:
                why.setdefault((m.group(1), m.group(2)), 'assigned, ' + fn)
    return why


def dead_controls(plant, scripts):
    """controls of a page that write an input the program writes itself: [(item, tag, member, where)]. scripts: (item, kind, code) of a screen"""
    pre = {PRE[t]: t for t in PRE}
    res = []
    for n, kind, code in scripts:
        if kind != 'tap' or '.Write(' not in code:
            continue
        typ = pre.get(n[:3])
        for m in sorted(set(re.findall(r"Tags\(p \+ '(\w+)'\)(?=\.Write\(|;)", code))) if typ else ():
            for d in plant.devs:
                if plant.typ(d) == typ and (d['tag'], m) in plant.why:
                    res.append((n, d['tag'], m, plant.why[d['tag'], m]))
        for tg in sorted(set(re.findall(r"Tags\('(\w+)'\)(?=\.Write\(|;)", code))):
            for d in plant.devs:
                if tg.startswith(d['tag'] + '_') and (d['tag'], tg[len(d['tag']) + 1:]) in plant.why:
                    res.append((n, d['tag'], tg[len(d['tag']) + 1:], plant.why[d['tag'], tg[len(d['tag']) + 1:]]))
    return res


class Plant:
    """devices.json with the type interfaces: the device list D of the screens, bindings, texts, units."""

    def __init__(self, path=None, demo=True):
        self.cfg = json.load(open(path or os.path.join(HERE, 'devices.json')))
        self.ifs = interfaces()
        self.all = self.cfg['devices']
        self.by_tag = {d['tag']: d for d in self.all}
        # devices of a type without a view (stage 5: LibMotorVsd, LibValvePos, LibTotal) are left out of the screens:
        # no tags, no alarms, no button (a button would select a view that does not exist); listed by main()
        self.devs = [d for d in self.all if d.get('role') == 'device' and d['type'] in TYPEV]
        self.noview = [d for d in self.all if d.get('role') == 'device' and d['type'] not in TYPEV]
        for d in self.noview:
            if d['type'] not in self.ifs:
                raise SystemExit('%s: unknown type %s' % (d['tag'], d['type']))
        for typ, mem in MEMBERS.items():
            fb = [k for k, v in TYPEV.items() if v == typ][0]
            for m in mem:
                if m not in self.ifs.get(fb, {}):
                    raise SystemExit('%s has no input or output %s (MEMBERS)' % (fb, m))
        for fb, mem in PLANT_MEMBERS.items():
            for m in mem:
                if m not in self.ifs.get(fb, {}):
                    raise SystemExit('%s has no input or output %s (PLANT_MEMBERS)' % (fb, m))
        self.tags = []                 # (hmi tag, plc tag)
        self.ttype = {}                # hmi tag -> (data type, start value) for the mock
        for d in self.devs:
            for m in MEMBERS[TYPEV[d['type']]]:
                self.tags.append(('%s_%s' % (d['tag'], m), '"%s".%s' % (d['tag'], m)))
                self.ttype['%s_%s' % (d['tag'], m)] = (self.ifs[d['type']][m][1], self.par(d, m))
        for d in self.all:
            for m in PLANT_MEMBERS.get(d['type'], []):
                self.tags.append(('%s_%s' % (d['tag'], m), '"%s".%s' % (d['tag'], m)))
                self.ttype['%s_%s' % (d['tag'], m)] = (self.ifs[d['type']][m][1], self.par(d, m))
        if demo:                       # the T01 drawing's plant run button (not in another task)
            self.tags += DEMO_TAGS
            self.ttype['Demo_PlantRun'] = ('Bool', False)
        self.demo = demo
        self.tagset = {t for t, _ in self.tags}
        self.why = written_by_program()
        for d in self.devs:
            for m in d.get('bind', {}):
                self.why.setdefault((d['tag'], m), 'wired, devices.json')

    def typ(self, d):
        return TYPEV[d['type']]

    def idx(self, tag):
        return [d['tag'] for d in self.devs].index(tag) + 1

    def par(self, d, pin):
        """start value of a pin: devices.json par, else the default in the type's source."""
        if pin in d.get('par', {}):
            return d['par'][pin]
        dflt = self.ifs[d['type']][pin][2]
        try:
            return float(dflt)
        except (TypeError, ValueError):
            return dflt

    def unit(self, d):
        if d['type'] in ('LibAnalog', 'LibTotal'):
            return str(self.par(d, 'Unit') or '%')
        if d['type'] == 'LibPid':        # the unit of the measurement wired to Pv
            m = re.match(r'(\w+)\.Pv$', d.get('bind', {}).get('Pv', ''))
            if m and m.group(1) in self.by_tag:
                return self.unit(self.by_tag[m.group(1)])
        return '%'

    def used_by(self, d):
        """bindings of other entries that read this device: [(text, member, inverted)] (member: the one shown live; inverted: 0 no, 1 the
        input is `not` this signal, 2 the same and the input is an interlock or permissive, which blocks at 0)."""
        out = []
        for o in self.all:
            for pin, e in o.get('bind', {}).items():
                for m in re.finditer(r'\b%s\.(\w+)' % re.escape(d['tag']), e):
                    t = '%s %s = %s' % (o['tag'], pin, e)
                    txt = o.get('ilk_text', {}).get(pin)
                    if txt:
                        t += ': ' + txt
                    neg = re.fullmatch(r'not\s+%s\.\w+' % re.escape(d['tag']), e.strip(), re.I)
                    out.append((t, m.group(1) if m.group(1) in MEMBERS[self.typ(d)] else '',
                                0 if not neg else 2 if re.match(r'(Saf|Prc)?Ilk\d|Perm\d', pin) else 1))
        return out


# =====================================================================================================================
PRELUDE = r"""# GENERATED by make_hmi.py from devices.json - do not edit, change make_hmi.py and run it again.
if(-not $hmi){ [void](TiaVars) }
if(-not $hmi){ throw 'no HMI device in the open project: tia.sh hmi first' }
$global:HmiT0 = Get-Date
$global:HmiMiss = @()
function Fnt($i, [double]$s, [bool]$b = $false){ try { $i.Font.Size = $s; if($b){ $i.Font.Weight = 'Bold' } } catch { } }
function Tx($n, $x, $y, $w, $h, [string]$t, [string]$c, [double]$s, [bool]$b = $false, [string]$al = 'Left'){
  $i = HmiItem $scr HmiText $n @{ Left=$x; Top=$y; Width=$w; Height=$h; Text=$t; ForeColor=$c; HorizontalTextAlignment=$al }; Fnt $i $s $b; $i }
function Rc($n, $x, $y, $w, $h, [string]$f, [string]$e = '', [int]$bw = 1){
  if(-not $e){ $e = $f }; HmiItem $scr HmiRectangle $n @{ Left=$x; Top=$y; Width=$w; Height=$h; BackColor=$f; BorderColor=$e; BorderWidth=$bw } }
function Bt($n, $x, $y, $w, $h, [string]$t, [string]$js, [double]$s = 12){
  $b = HmiItem $scr HmiButton $n @{ Left=$x; Top=$y; Width=$w; Height=$h; Text=$t }; Fnt $b $s; HmiEvent $b Tapped $js; $b }
function Js($i, [string]$p, [string]$code, [string[]]$tags){ HmiScript $i $p $code $tags }
# not proven yet: a property or parameter that is missing is listed at the end (HmiMiss) instead of stopping the file
function Opt($i, [hashtable]$p){ foreach($k in $p.Keys){ try { HmiSet $i @{ $k = $p[$k] } } catch { $global:HmiMiss += ($i.Name + '.' + $k) } } }
function JsOpt($i, [string]$p, [string]$code, [string[]]$tags){ try { HmiScript $i $p $code $tags } catch { $global:HmiMiss += ($i.Name + '.' + $p + ' (script)') } }
function WOpt($o, [string]$k, $v){ $q = $o.Interface | ? PropertyName -eq $k; if(-not $q){ $global:HmiMiss += ($o.Name + '.' + $k); return }
  try { if($q.Value -is [Drawing.Color]){ $q.Value = [Drawing.ColorTranslator]::FromHtml([string]$v) } elseif($q.Value -is [bool]){ $q.Value = [bool]$v } elseif($q.Value -is [string]){ $q.Value = [string]$v } else { $q.Value = $v } }
  catch { $global:HmiMiss += ($o.Name + '.' + $k + ': ' + $_.Exception.Message) } }
function Wd($n, [string]$wid, $x, $y, $w, $h, [hashtable]$p = @{}){ $o = HmiWidget $scr $wid $n @{ Left=$x; Top=$y; Width=$w; Height=$h }
  foreach($k in $p.Keys){ WOpt $o $k $p[$k] }; $o }
function Ci($n, $cx, $cy, $r, [string]$f, [string]$e = ''){ $c = HmiItem $scr HmiCircle $n @{ CenterX=$cx; CenterY=$cy; Radius=$r; BackColor=$f }
  if($e){ Opt $c @{ BorderColor=$e; BorderWidth=2 } }; $c }
function Ln($n, $x1, $y1, $x2, $y2, [string]$c, $w = 3){ HmiItem $scr HmiLine $n @{ X1=$x1; Y1=$y1; X2=$x2; Y2=$y2; LineColor=$c; LineWidth=$w } }
function FlashBack($i, [string]$c1, [string]$c2){ $f = HmiGen $i.Dynamizations (HmiType 'FlashingDynamization') @('BackColor')
  $f.Color = [Drawing.ColorTranslator]::FromHtml($c1); $f.AlternateColor = [Drawing.ColorTranslator]::FromHtml($c2); $f.FlashingRate = 'Medium'; $f.FlashingCondition = 'Always' }
function NewScreen([string]$n, $w, $h, [string]$bg){ $o = $hmi.Screens.Find($n); if($o){ $o.Delete() }
  $global:scr = $hmi.Screens.Create($n); $scr.Width = $w; $scr.Height = $h; $scr.BackColor = [Drawing.ColorTranslator]::FromHtml($bg); $scr }
# alarm list columns: one time column (raised), class, state, the text wide; no area, origin, modification time
function AlarmCols($a, [int]$textW){ try { foreach($c in $a.AlarmView.Columns){ $b = $c.AlarmBlock.ToString()
    $w = @{ RaiseTime = 170; Class = 90; StateText = 190; EventText = $textW }[$b]
    if($w){ $c.Visible = $true; $c.Width = $w } else { $c.Visible = $false } } } catch { $global:HmiMiss += ('alarm columns: ' + $_.Exception.Message) } }
function OldScreen([string]$n){ $global:scr = $hmi.Screens.Find($n); if(-not $scr){ throw "no screen $n`: run its part 1 first" }; $scr }
function Done([string]$what){ $what + ': items ' + $scr.ScreenItems.Count + ', findings ' + @($scr.Validate()).Count + ', ' + [int]((Get-Date) - $global:HmiT0).TotalSeconds + ' s' +
  $(if($global:HmiMiss.Count){ "`nNOT SET (" + $global:HmiMiss.Count + '): ' + ($global:HmiMiss -join '; ') } else { '' }) }
"""

TREND_PS = r"""function Trend($n, $x, $y, $w, $h, [string[]]$src, [string[]]$col, [double]$lo, [double]$hi, [int]$div){
  $tc = HmiItem $scr HmiTrendControl $n @{ Left=$x; Top=$y; Width=$w; Height=$h }
  $a = $tc.TrendAreas[0]; for($k = 0; $k -lt $src.Count; $k++){ $t = if($k -eq 0){ $a.Trends[0] } else { $a.Trends.Create() }
    $t.DataSourceY.Source = $src[$k]; $t.LineColor = [Drawing.ColorTranslator]::FromHtml($col[$k]); try { $t.LineWidth = $(if($k -eq $src.Count - 1){ 3 } else { 2 }) } catch { } }
  $tc.ToolBar.Visible = $false; $tc.Legend.Visible = $false; $tc.StatusBar.Visible = $false; $tc.ShowRuler = $false
  $tc.WindowFlags = [Enum]::Parse($tc.WindowFlags.GetType(), 'None')
  $a.BottomTimeAxes[0].TimeRangeFactor = 10; $yx = $a.LeftValueAxes[0]; $yx.AutoRange = $false; $yx.AutoScaling = $false
  $yx.BeginValue = $lo; $yx.EndValue = $hi; $yx.OutputFormat = '{F1}'; $yx.DivisionCount = $div
  $a.BottomTimeAxes[0].OutputFormat = '{T}'; $tc }"""


class Screen:
    """PowerShell lines for one command on a screen, and a model of its items (preview, checks, mock)."""

    def __init__(self, name, w=SW, h=SH, bg='#FFFFFF'):
        self.name, self.w, self.h, self.bg = name, w, h, bg
        self.lines, self.items, self.names = [], [], set()
        self.layer = ('ov', 'base')
        self.scripts = []              # (item, kind, code): kind 'dyn' / 'tap'

    def _add(self, kind, name, geo, **k):
        if name in self.names:
            raise SystemExit('item name twice on %s: %s' % (self.name, name))
        self.names.add(name)
        x, y, w, h = geo
        if kind != 'hidden' and (x < 0 or y < 0 or x + w > self.w + 0.5 or y + h > self.h + 0.5):
            raise SystemExit('%s: item %s %s outside the screen %dx%d' % (self.name, name, geo, self.w, self.h))
        self.items.append(dict(kind=kind, name=name, geo=geo, layer=self.layer, **k))

    def ps(self, line):
        self.lines.append(line)

    def rect(self, n, x, y, w, h, fill, edge='', bw=1, var='i'):
        self._add('rect', n, (x, y, w, h), fill=fill, edge=edge or fill, bw=bw)
        self.ps('$%s = Rc %s %d %d %d %d %s %s %d' % (var, ps(n), x, y, w, h, ps(fill), ps(edge), bw))

    def text(self, n, x, y, w, h, t, col, size=12, bold=False, al='Left', sample=None, var='i'):
        self._add('text', n, (x, y, w, h), text=sample if sample is not None else t, col=col, size=size, bold=bold, al=al)
        self.ps('$%s = Tx %s %d %d %d %d %s %s %s %s %s' % (var, ps(n), x, y, w, h, ps(t), ps(col), size,
                                                         '$true' if bold else '$false', ps(al)))

    def button(self, n, x, y, w, h, t, js, size=12, var='i'):
        self._add('button', n, (x, y, w, h), text=t, size=size)
        self.scripts.append((n, 'tap', js))
        self.ps('$%s = Bt %s %d %d %d %d %s %s %s' % (var, ps(n), x, y, w, h, ps(t), ps(js), size))

    def circle(self, n, cx, cy, r, fill, edge=''):
        self._add('circle', n, (cx - r, cy - r, 2 * r, 2 * r), fill=fill, edge=edge or fill)
        self.ps('$i = Ci %s %d %d %d %s %s' % (ps(n), cx, cy, r, ps(fill), ps(edge)))

    def line(self, n, x1, y1, x2, y2, col, w=3):
        self._add('line', n, (min(x1, x2), min(y1, y2), abs(x2 - x1), abs(y2 - y1)), p=(x1, y1, x2, y2), col=col, lw=w)
        self.ps('Ln %s %d %d %d %d %s %d | Out-Null' % (ps(n), x1, y1, x2, y2, ps(col), w))

    def widget(self, n, wid, x, y, w, h, params, label):
        self._add('widget', n, (x, y, w, h), label=label)
        self.ps('$i = Wd %s %s %d %d %d %d @{ %s }' % (ps(n), ps(wid), x, y, w, h,
                                                     '; '.join('%s=%s' % (k, ('$true' if v else '$false') if isinstance(v, bool) else ps(v)) for k, v in params.items())))

    def dyn(self, prop, code, tags, opt=False):
        """script dynamization of the last item ($i); tags: its trigger"""
        self.scripts.append((self.items[-1]['name'], 'dyn', code))
        self.ps('%s $i %s %s @(%s)' % ('JsOpt' if opt else 'Js', prop, ps(code), ', '.join(ps(t) for t in tags)))

    def tap(self, js):
        self.scripts.append((self.items[-1]['name'], 'tap', js))
        self.ps('HmiEvent $i Tapped %s' % ps(js))

    def count(self):
        return len([i for i in self.items if i['kind'] != 'model'])


def ovcode(plant, body):
    """overview script: R('P01_Status') -> Tags('P01_Status').Read(); returns code and its trigger tags"""
    tags = []

    def rep(mo):
        t = mo.group(1)
        if t not in plant.tagset:
            raise SystemExit('overview script reads %s: no such HMI tag' % t)
        if t not in tags:
            tags.append(t)
        return "Tags('%s').Read()" % t
    return re.sub(r"R\('(\w+)'\)", rep, body), tags


# =====================================================================================================================
# state colour, alarm priority, per type (Status bits as in the sources)
def prio_js(typ, R):
    """JS expression: 1 high, 2 medium, 3 low, 0 no alarm. R(member) -> read expression."""
    out = '0'
    for p in (3, 2, 1):
        ms = [m for m, _, _, pr in ALARMS[typ] if pr == p]
        if ms:
            out = '(%s ? %d : %s)' % (' || '.join(R(m) for m in ms), p, out)
    return out


def state_col_js(st, typ, R):
    """symbol colour by state (Status bits), style st: fault, (interlocked), simulated, (travelling), on, off"""
    parts = ['(s & 2) ? %s' % js_col(st['hi'])]
    if st['ilk']:
        parts.append('(s & 4) ? %s' % js_col(st['ilk']))
    parts.append('(s & 32) ? %s' % js_col(st['sim']))
    if typ == 'valve':
        parts.append('(s & 256) ? %s' % js_col(st['trav']))
    parts.append('(s & 1) ? %s' % js_col(st['run']))
    return 'let s = %s; return %s : %s;' % (R('Status'), ' : '.join(parts), js_col(st['stop']))


# =====================================================================================================================
def build_tags(plant):
    L = [PRELUDE, '# HMI tags: <TAG>_<member> on "<TAG>".<member> for every device of devices.json (members by type), the plant, Demo',
         '$n0 = $hmi.Tags.Count']
    for typ in ('motor', 'valve', 'analog', 'pid', 'vsd', 'vpos', 'total'):
        ds = [d['tag'] for d in plant.devs if plant.typ(d) == typ]
        if ds:
            L.append('$mem = @(%s)' % ', '.join(ps(m) for m in MEMBERS[typ]))
            L.append("foreach($d in @(%s)){ foreach($m in $mem){ HmiTag $hmi ($d + '_' + $m) ('\"' + $d + '\".' + $m) | Out-Null } }"
                     % ', '.join(ps(t) for t in ds))
    for d in plant.all:
        for m in PLANT_MEMBERS.get(d['type'], []):
            L.append('HmiTag $hmi %s %s | Out-Null' % (ps('%s_%s' % (d['tag'], m)), ps('"%s".%s' % (d['tag'], m))))
    for n, plc in (DEMO_TAGS if plant.demo else []):
        L.append('HmiTag $hmi %s %s | Out-Null' % (ps(n), ps(plc)))
    # tags of a device that no longer exist in this list (a pin renamed: SvcHrs -> RunHrsSvc ...): away, else the
    # panel's compile stops at their PLC tag
    keep = sorted([t for t, _ in plant.tags] + ['%s_%s%d' % (d['tag'], w, k) for d in plant.devs
                                                  for k in range(len(ALARMS[plant.typ(d)])) for w in ('AckIn', 'AckCtl')])
    devs = sorted({d['tag'] for d in plant.devs} | {d['tag'] for d in plant.all if d['type'] in PLANT_MEMBERS})
    L.append('$keep = @{}; foreach($k in @(%s)){ $keep[$k] = 1 }' % ', '.join(ps(t) for t in keep))
    L.append("$gone = @(); foreach($t in @($hmi.Tags)){ $p = $t.Name.Split('_')[0]; if(@(%s) -contains $p -and -not $keep.ContainsKey($t.Name)){ $gone += $t.Name; $t.Delete() } }"
             % ', '.join(ps(t) for t in devs))
    L.append("'removed: ' + ($gone -join ' ')")
    L.append("'tags before ' + $n0 + ', now ' + $hmi.Tags.Count + ', ' + [int]((Get-Date) - $global:HmiT0).TotalSeconds + ' s'")
    return '\n'.join(L) + '\n'


def build_alarms(plant):
    L = [PRELUDE, '# discrete alarms per device (classes by type, HMI.md; low = maintenance mapped to Warning), text "<TAG> <desc>: <alarm>"']
    rows = []
    for d in plant.devs:
        for k, (m, t, c, _) in enumerate(ALARMS[plant.typ(d)]):     # k: the alarm's bit in AckIn / AckCtl
            rows.append('@(%s, %s, %s, %s, %s, %s)' % (ps('%s_%s' % (d['tag'], m)), ps('%s %s: %s' % (d['tag'], d.get('desc', ''), t)), ps(c),
                                                       ps('%s_AckIn%d' % (d['tag'], k)), ps('%s_AckCtl%d' % (d['tag'], k)), ps(d['tag'])))
    L.append('$al = @(\n  %s)' % ',\n  '.join(rows))
    L.append(r"""foreach($a in $al){ $x = $hmi.DiscreteAlarms.Find($a[0]); if(-not $x){ $x = $hmi.DiscreteAlarms.Create($a[0]) }
  $x.RaisedStateTag = $a[0]; try { $x.AlarmClass = $a[2] } catch { $x.AlarmClass = 'Alarm' }
  $x.EventText.Items[0].Text = '<body><p>' + $a[1] + '</p></body>'
  # one acknowledgement (ISA-18.2): Unified takes for these only an integer tag, bit 0 (other bit numbers refused),
  # and no tag twice: so each alarm gets its own HMI tags <TAG>_AckIn<k> / <TAG>_AckCtl<k> on the device's words.
  # The list's acknowledge sets AckIn (the block acknowledges and clears it); AckCtl (16#FFFF while acknowledged)
  # rising acknowledges the alarm in the list
  HmiTag $hmi $a[3] ('"' + $a[5] + '".AckIn') | Out-Null; HmiTag $hmi $a[4] ('"' + $a[5] + '".AckCtl') | Out-Null
  try { $x.AcknowledgmentStateTag = $a[3] } catch { $global:HmiMiss += ($a[0] + '.AcknowledgmentStateTag: ' + $_.Exception.Message) }
  try { $x.AcknowledgmentControlTag = $a[4] } catch { $global:HmiMiss += ($a[0] + '.AcknowledgmentControlTag: ' + $_.Exception.Message) } }
'discrete alarms ' + $hmi.DiscreteAlarms.Count + $(if($global:HmiMiss.Count){ ', NOT SET: ' + ($global:HmiMiss -join '; ') } else { '' })""")
    s = Screen('Alarms', bg='#EEF1F4')
    s.rect('hdr', 0, 0, SW, 56, '#22313F')
    s.text('title', 16, 13, 500, 30, '%s - alarms' % ('Tank T01' if plant.demo else TITLE), '#FFFFFF', 18, True)
    s.button('nav_ov1', 900, 11, 180, 34, 'Style 1: high performance', "HMIRuntime.UI.SysFct.ChangeScreen('Ov1_HP', '~');")
    s.button('nav_ov2', 1090, 11, 180, 34, 'Style 2: traditional', "HMIRuntime.UI.SysFct.ChangeScreen('Ov2_Trad', '~');")
    s.ps("$a = HmiItem $scr HmiAlarmControl 'alarms1' @{ Left=10; Top=66; Width=1260; Height=724 }; AlarmCols $a 760")
    s._add('alarmctl', 'alarms1', (10, 66, 1260, 724))
    L.append("NewScreen 'Alarms' %d %d '#EEF1F4' | Out-Null" % (SW, SH))
    L += s.lines
    L.append("Done 'Alarms'")
    return '\n'.join(L) + '\n', s, len(rows)


# =====================================================================================================================
def select_js(plant, tag):
    return "Screen.Items('dv_tab').Left = 1; Screen.Items('dv_sel').Left = %d;" % plant.idx(tag)


def markers(s, plant, st, tag, x, y):
    """letter boxes beside a symbol, each visible on its Status bit"""
    d = plant.by_tag[tag]
    for letter, bit in MARKERS[plant.typ(d)]:
        w = 34 if len(letter) > 1 else 18
        bg, ink = st['mk_col'].get(letter, (st['mk_bg'], st['mk_ink']))
        code, tg = ovcode(plant, "return (R('%s_Status') & %d) != 0;" % (tag, 1 << bit))
        s.rect('o_%s_mk%s' % (tag, letter), x, y, w, 18, bg, st['edge'], 1)
        s.dyn('Visible', code, tg)
        s.text('o_%s_mt%s' % (tag, letter), x, y, w, 18, letter, ink, 11, True, 'Center')
        s.dyn('Visible', code, tg)
        x += w + 3
    return x


def alarm_ind(s, plant, st, tag, x, y):
    """alarm square by priority, and over it a flashing one while not acknowledged (Status bit 6)"""
    d = plant.by_tag[tag]
    typ = plant.typ(d)
    R = lambda m: "R('%s_%s')" % (tag, m)
    pr = prio_js(typ, R)
    s.rect('o_%s_ai' % tag, x, y, 16, 16, st['hi'], st['edge'], 1)
    code, tg = ovcode(plant, 'let p = %s; return p == 1 ? %s : (p == 2 ? %s : %s);' % (pr, js_col(st['hi']), js_col(st['med']), js_col(st['low'])))
    s.dyn('BackColor', code, tg)
    code, tg = ovcode(plant, 'return %s > 0;' % pr)
    s.dyn('Visible', code, tg)
    # flashing while not acknowledged, in the colour of its priority (one square per priority, one visible)
    for p, col in ((1, st['hi']), (2, st['med']), (3, st['low'])):
        s.rect('o_%s_af%d' % (tag, p), x, y, 16, 16, col, st['edge'], 1)
        s.ps("FlashBack $i %s %s" % (ps(col), ps(st['flash_alt'])))
        code, tg = ovcode(plant, "return (R('%s_Status') & 64) != 0 && (%s) == %d;" % (tag, pr, p))
        s.dyn('Visible', code, tg)


def tag_button(s, plant, tag, x, y, w=64):
    s.button('o_%s_b' % tag, x, y, w, 26, tag, select_js(plant, tag), 12)


def overview(plant, st):
    """ONE function for both styles: the overview of T01, style table st. Returns the Screen (part 1)."""
    s = Screen(st['scr'], bg=st['page'])
    P = st['pipe']
    pw = st['pipe_w']
    s.rect('dv_sel', 0, 0, 1, 1, st['page'], st['page'], 0)       # the selection of this station: Left = device index
    s.rect('dv_tab', 2, 0, 1, 1, st['page'], st['page'], 0)       # its tab: Left = 1..5
    # ---- header
    s.rect('h_band', 0, 0, SW, 56, st['hdr'])
    s.text('h_title', 16, 13, 600, 30, 'Tank T01 - %s' % st['name'], st['hdr_ink'], 18, True)
    s.button('h_style', 900, 11, 200, 34, st['other_t'], "HMIRuntime.UI.SysFct.ChangeScreen('%s', '~');" % st['other'])
    s.button('h_alarms', 1110, 11, 160, 34, 'Alarms', "HMIRuntime.UI.SysFct.ChangeScreen('Alarms', '~');")
    # ---- right: hint and legend (the device view lies over them while a device is selected)
    s.layer = ('legend', 'base')
    s.text('lg_hint', VX + 16, VY + 16, VW - 32, 24, 'Tap a device (symbol or tag) to open its faceplate.', st['ink'], 14, True)
    y = VY + 56
    for k, t in enumerate(st['legend']):
        s.text('lg_%d' % k, VX + 16, y, VW - 32, 20, t, st['ink2'], 12)
        y += 24
    y += 10
    s.text('lg_mk', VX + 16, y, VW - 32, 20, 'Letters: M manual, L local, C cascade, T tracking,', st['ink2'], 12)
    s.text('lg_mk2', VX + 16, y + 24, VW - 32, 20, 'I interlocked, S simulated, MNT maintenance due', st['ink2'], 12)
    s.layer = ('ov', 'base')
    # ---- feed: supply header, P01 and P02 side by side (one above the other), collector to the tank top
    s.text('o_feed_t', 16, 126, 110, 20, 'Feed supply', st['ink'], 12, True)
    s.line('o_p1', 20, 170, 60, 170, P, pw)
    s.line('o_p2', 60, 170, 60, 350, P, pw)
    s.line('o_p3', 60, 170, 110, 170, P, pw)
    s.line('o_p4', 60, 350, 110, 350, P, pw)
    s.line('o_p5', 182, 170, 240, 170, P, pw)
    s.line('o_p6', 182, 350, 240, 350, P, pw)
    s.line('o_p7', 240, 350, 240, 120, P, pw)
    s.line('o_p8', 240, 120, 400, 120, P, pw)
    s.line('o_p9', 400, 120, 400, 160, P, pw)
    # tank T01: fill from LT01 (0..100 %), value, the model's level in m, LSHH01
    TX, TY, TW, TH = 330, 160, 160, 360
    s.ps('# tank: a rectangle with ShowFillLevel; FillLevel on LT01_Pv (0..100 %)')
    s._add('rect', 'o_tank', (TX, TY, TW, TH), fill=st['liquid'], edge=st['edge'], bw=2)
    s.ps("$i = HmiItem $scr HmiRectangle 'o_tank' @{ Left=%d; Top=%d; Width=%d; Height=%d; BackColor=%s; BorderColor=%s; BorderWidth=2; ShowFillLevel=$true }"
         % (TX, TY, TW, TH, ps(st['liquid']), ps(st['edge'])))
    lt = next((d for d in plant.devs if d['type'] == 'LibAnalog'), None)
    if lt:
        lo, hi = float(plant.par(lt, 'EuLo')), float(plant.par(lt, 'EuHi'))
        if (lo, hi) == (0.0, 100.0):
            s.ps("HmiBind $i FillLevel '%s_Pv'" % lt['tag'])
        else:
            code, tg = ovcode(plant, "return Math.max(0, Math.min(100, (R('%s_Pv') - %g) * 100 / %g));" % (lt['tag'], lo, hi - lo))
            s.dyn('FillLevel', code, tg)
        s.text('o_lvl', TX + 10, TY + 140, TW - 20, 36, '--', st['ink'], 26, True, 'Center', sample='100.0 %')
        code, tg = ovcode(plant, "return R('%s_Pv').toFixed(1) + ' %s';" % (lt['tag'], plant.unit(lt)))
        s.dyn('Text', code, tg)
    s.text('o_lvlm', TX + 10, TY + 180, TW - 20, 20, '--', st['ink'], 12, False, 'Center', sample='model 2.00 m')
    code, tg = ovcode(plant, "return 'model ' + R('T01_Level').toFixed(2) + ' m';")
    s.dyn('Text', code, tg)
    s.text('o_tank_t', TX, TY + TH + 6, 130, 20, 'T01 tank', st['ink'], 12, True)
    s.text('o_lshh', TX + TW + 6, TY + 4, 80, 20, 'LSHH01', st['ink2'], 11, True, sample='LSHH01')
    code, tg = ovcode(plant, "return R('T01_LSHH01Ok') ? %s : %s;" % (js_col(st['ink2']), js_col(st['hi'])))
    s.dyn('ForeColor', code, tg)
    # inflow marks and value
    s.text('o_qin', 250, 94, 140, 20, '--', st['ink'], 12, sample='Qin 4.00 l/s')
    code, tg = ovcode(plant, "return 'Qin ' + R('T01_Qin').toFixed(2) + ' l/s';")
    s.dyn('Text', code, tg)
    for k, x in enumerate((262, 302, 342)):
        s.rect('o_fi%d' % k, x, 117, 14, 6, st['flow'], st['flow'], 0)
        code, tg = ovcode(plant, "return R('T01_Qin') > 0.05;")
        s.dyn('Visible', code, tg)
    # ---- outlet: tank bottom, XV01, FCV01, to the drain
    s.line('o_q1', 460, TY + TH, 460, 600, P, pw)
    s.line('o_q2', 460, 600, 744, 600, P, pw)
    for k, (x, y, w, h) in enumerate(((457, 540, 6, 14), (457, 566, 6, 14), (690, 597, 14, 6), (716, 597, 14, 6))):
        s.rect('o_fo%d' % k, x, y, w, h, st['flow'], st['flow'], 0)
        code, tg = ovcode(plant, "return R('T01_Qout') > 0.05;")
        s.dyn('Visible', code, tg)
    s.text('o_qout', 676, 618, 68, 20, '--', st['ink'], 12, sample='4.00 l/s')
    code, tg = ovcode(plant, "return R('T01_Qout').toFixed(2) + ' l/s';")
    s.dyn('Text', code, tg)
    s.text('o_drain', 690, 574, 54, 20, 'drain', st['ink2'], 11)
    placed = set()

    def motor(tag, x, top):
        if tag not in plant.by_tag:
            return
        placed.add(tag)
        R = lambda m: "R('%s_%s')" % (tag, m)
        tag_button(s, plant, tag, x + 20, top - 32)
        alarm_ind(s, plant, st, tag, x, top - 27)
        # the library symbol's triangle points up: turned 90 degrees clockwise about its centre it points along the
        # flow (right, to the tank line). A square box keeps the circle round; the symbol's own hand icon would lie
        # on its side, so manual is shown by the letter M only
        s.widget('o_%s' % tag, 'PumpSymbol', x + 3, top - 3, 66, 66, {'PumpType': '1', 'ShowBackground': False,
                                                                        'ShowSmallIndicator': False, 'ShowIconLock': False,
                                                                        'ShowIconMaintenance': False, 'ShowIconAlarm': '3',
                                                                        'ShowIconManual': False}, tag)
        s.ps('$i.RotationAngle = [int16]90')
        code, tg = ovcode(plant, state_col_js(st, 'motor', R))
        s.dyn('ColorSymbol', code, tg, opt=True)
        s.tap(select_js(plant, tag))
        s.text('o_%s_st' % tag, x, top + 68, 130, 20, '--', st['ink'], 12, sample='START BLOCKED')
        code, tg = ovcode(plant, "let s = %s; return (s & 2) ? (%s ? 'TRIPPED' : 'FAULT') : ((s & 1) ? 'running' : ((s & 256) ? 'START BLOCKED' : 'stopped'));"
                          % (R('Status'), R('Tripped')))
        s.dyn('Text', code, tg)
        markers(s, plant, st, tag, x, top + 90)

    motor('P01', 110, 149)
    motor('P02', 110, 329)

    def valve(tag, x, top, label=None, sel=None, pos=None):
        R = lambda m: "R('%s_%s')" % (tag, m)
        s.widget('o_%s' % (label or tag), 'ValveSymbol', x, top, 72, 60, {'ActuatorType': '6', 'ShowBackground': False,
                 'ShowSmallIndicator': False, 'ShowIconLock': False, 'ShowIconMaintenance': False, 'ShowIconAlarm': '3',
                 'ShowIconManual': False}, label or tag)
        if pos:     # a control valve without a block of its own: by its position
            code, tg = ovcode(plant, "return R('%s') > 1 ? %s : %s;" % (pos, js_col(st['run']), js_col(st['stop'])))
        else:
            code, tg = ovcode(plant, state_col_js(st, 'valve', R))
        s.dyn('ColorSymbol', code, tg, opt=True)
        if sel:
            s.tap(select_js(plant, sel))

    if 'XV01' in plant.by_tag:
        placed.add('XV01')
        valve('XV01', 480, 579)
        tag_button(s, plant, 'XV01', 500, 545)
        alarm_ind(s, plant, st, 'XV01', 480, 550)
        s.text('o_XV01_st', 480, 642, 104, 20, '--', st['ink'], 12, sample='travelling')
        code, tg = ovcode(plant, "let s = R('XV01_Status'); return (s & 2) ? 'FAULT' : ((s & 1) ? 'open' : ((s & 256) ? 'travelling' : 'closed'));")
        s.dyn('Text', code, tg)
        markers(s, plant, st, 'XV01', 480, 664)
    pid = next((d for d in plant.devs if d['type'] == 'LibPid'), None)
    fcv = 'FCV01' if 'FCV01' in plant.by_tag and plant.by_tag['FCV01'] in plant.devs else None
    if fcv:
        placed.add(fcv)
    valve('FCV01', 600, 579, sel=fcv or (pid['tag'] if pid else None), pos='T01_FcvPos')
    s.text('o_fcv_t', 600, 641, 40, 18, 'FCV01', st['ink'], 11, True)
    s.text('o_fcv_v', 600, 660, 40, 16, '--', st['ink'], 11, sample='100 %')
    code, tg = ovcode(plant, "return R('T01_FcvPos').toFixed(0) + ' %';")
    s.dyn('Text', code, tg)

    # ---- bubbles LT01 and LIC01, signal lines
    def bubble(tag, cx, cy, prio_typ):
        placed.add(tag)
        R = lambda m: "R('%s_%s')" % (tag, m)
        s.circle('o_%s_c' % tag, cx, cy, 30, st['bubble'], st['edge'])
        code, tg = ovcode(plant, 'let p = %s; return p == 1 ? %s : (p == 2 ? %s : (p == 3 ? %s : %s));'
                          % (prio_js(prio_typ, R), js_col(st['hi']), js_col(st['med']), js_col(st['low']), js_col(st['bubble'])))
        s.dyn('BackColor', code, tg)
        s.tap(select_js(plant, tag))                              # the bubble opens the view, as the tag does

    if lt:
        t = lt['tag']
        s.line('o_s1', TX + TW, 260, 560 - 30, 260, st['edge'], 1)
        bubble(t, 560, 260, 'analog')
        s.text('o_%s_v' % t, 532, 250, 56, 20, '--', st['ink'], 12, True, 'Center', sample='100.0')
        code, tg = ovcode(plant, "return R('%s_Bad') ? 'BAD' : R('%s_Pv').toFixed(1);" % (t, t))
        s.dyn('Text', code, tg)
        s.tap(select_js(plant, t))
        tag_button(s, plant, t, 600, 230)
        alarm_ind(s, plant, st, t, 672, 235)
        s.text('o_%s_u' % t, 600, 260, 120, 20, plant.unit(lt) + ' level', st['ink2'], 11)
        markers(s, plant, st, t, 600, 282)
    if pid:
        t = pid['tag']
        R = lambda m: "R('%s_%s')" % (t, m)
        if lt:
            s.line('o_s2', 560, 290, 560, 370, st['edge'], 1)
        bubble(t, 560, 400, 'pid')
        s.text('o_%s_m' % t, 532, 390, 56, 20, '--', st['ink'], 12, True, 'Center', sample='Auto')
        code, tg = ovcode(plant, "let s = %s; return (s & 4) ? 'FORCED' : ((s & 256) ? 'Track' : (['', 'Man', 'Auto', 'Cas'][%s] || ''));" % (R('Status'), R('Mode')))
        s.dyn('Text', code, tg)
        s.tap(select_js(plant, t))
        tag_button(s, plant, t, 600, 340, 70)
        alarm_ind(s, plant, st, t, 676, 345)
        u = plant.unit(pid)
        for k, (m, lab, un) in enumerate((('Pv', 'PV', u), ('Sp', 'SP', u), ('Out', 'Out', '%'))):
            s.text('o_%s_%s' % (t, m.lower()), 600, 372 + 20 * k, 140, 20, '--', st['ink'], 12, sample='Out 100.0 %')
            code, tg = ovcode(plant, "return '%s ' + %s.toFixed(1) + ' %s';" % (lab, R(m), un))
            s.dyn('Text', code, tg)
        markers(s, plant, st, t, 600, 436)
        s.line('o_s3', 560, 430, 560, 540, st['edge'], 1)
        s.line('o_s4', 560, 540, 636, 540, st['edge'], 1)
        s.line('o_s5', 636, 540, 636, 579, st['edge'], 1)
    # ---- plant run and feed supply: toggle buttons with lamps
    for k, (key, lab, tagn, on_t, off_t) in enumerate((('run', 'Plant run', 'Demo_PlantRun', 'running', 'stopped'),
                                                         ('sup', 'Feed supply', 'T01_SupplyOk', 'available', 'LOST'))):
        y = 590 + 42 * k
        s.button('o_%s_b' % key, 16, y, 130, 34, lab, "let t = Tags('%s'); t.Write(!t.Read());" % tagn)
        s.circle('o_%s_l' % key, 164, y + 17, 10, st['stop'], st['edge'])
        code, tg = ovcode(plant, "return R('%s') ? %s : %s;" % (tagn, js_col(st['run']), js_col(st['stop'])))
        s.dyn('BackColor', code, tg)
        s.text('o_%s_t' % key, 182, y + 7, 120, 20, '--', st['ink'], 12, True, sample='available')
        code, tg = ovcode(plant, "return R('%s') ? '%s' : '%s';" % (tagn, on_t, off_t))
        s.dyn('Text', code, tg)
        if key == 'sup':
            code, tg = ovcode(plant, "return R('%s') ? %s : %s;" % (tagn, js_col(st['ink']), js_col(st['hi'])))
            s.dyn('ForeColor', code, tg)
    # devices without a place on the drawing: a button each (adding a device needs no drawing to be usable)
    x = 330
    for d in plant.devs:
        if d['tag'] not in placed:
            s.button('o_%s_b' % d['tag'], x, 650, 72, 26, d['tag'], select_js(plant, d['tag']))
            x += 78
            if x > 560:
                raise SystemExit('too many devices without a place on the overview')
    # ---- alarm strip
    # no window frame (its title bar held maximise / close), header + 3 whole rows of 28 px (+ border): nothing cut
    s.ps("$a = HmiItem $scr HmiAlarmControl 'o_alarms' @{ Left=8; Top=684; Width=1264; Height=114 }; "
         "foreach($k in 'ToolBar','StatusBar'){ try { $a.$k.Visible = $false } catch { $global:HmiMiss += ('o_alarms.' + $k) } }; "
         "try { $a.WindowFlags = [Enum]::Parse($a.WindowFlags.GetType(), 'None') } catch { $global:HmiMiss += 'o_alarms.WindowFlags' }; AlarmCols $a 740")
    s._add('alarmctl', 'o_alarms', (8, 684, 1264, 114))
    return s


def grid_overview(plant, st):
    """The overview for ANOTHER task (--overview grid): no drawing, one row per device of its devices.json: tag
    (opens the shared view), description, state lamp and text, the value of a measurement or controller, the letter
    markers and the alarm square; the alarm strip and the view panel as on the T01 overview. Draw your own plant
    picture later in the area left of the view panel; the device rows stay usable without it."""
    s = Screen(st['scr'], bg=st['page'])
    s.rect('dv_sel', 0, 0, 1, 1, st['page'], st['page'], 0)
    s.rect('dv_tab', 2, 0, 1, 1, st['page'], st['page'], 0)
    s.rect('h_band', 0, 0, SW, 56, st['hdr'])
    s.text('h_title', 16, 13, 600, 30, '%s - %s' % (TITLE, st['name']), st['hdr_ink'], 18, True)
    s.button('h_style', 900, 11, 200, 34, st['other_t'], "HMIRuntime.UI.SysFct.ChangeScreen('%s', '~');" % st['other'])
    s.button('h_alarms', 1110, 11, 160, 34, 'Alarms', "HMIRuntime.UI.SysFct.ChangeScreen('Alarms', '~');")
    s.layer = ('legend', 'base')
    s.text('lg_hint', VX + 16, VY + 16, VW - 32, 24, 'Tap a device tag to open its faceplate.', st['ink'], 14, True)
    y = VY + 56
    for k, t in enumerate(st['legend']):
        s.text('lg_%d' % k, VX + 16, y, VW - 32, 20, t, st['ink2'], 12)
        y += 24
    s.text('lg_mk', VX + 16, y + 10, VW - 32, 20, 'Letters: M manual, L local, C cascade, T tracking,', st['ink2'], 12)
    s.text('lg_mk2', VX + 16, y + 34, VW - 32, 20, 'I interlocked, S simulated, MNT maintenance due', st['ink2'], 12)
    s.layer = ('ov', 'base')
    rows = (684 - 72) // 34
    if len(plant.devs) > rows:
        raise SystemExit('grid overview: %d devices, room for %d rows' % (len(plant.devs), rows))
    for k, d in enumerate(plant.devs):
        t, typ, y = d['tag'], plant.typ(d), 72 + 34 * k
        R = lambda m, t=t: "R('%s_%s')" % (t, m)
        tag_button(s, plant, t, 12, y, 80)
        s.text('o_%s_d' % t, 100, y + 3, 230, 20, d.get('desc', '')[:30], st['ink'], 12)
        s.circle('o_%s_l' % t, 344, y + 13, 9, st['stop'], st['edge'])
        code, tg = ovcode(plant, state_col_js(st, typ, R))
        s.dyn('BackColor', code, tg)
        if typ == 'analog':
            body = "return %s.toFixed(1) + ' %s';" % (R('Pv'), plant.unit(d))
        elif typ == 'pid':
            body = "return 'PV ' + %s.toFixed(1) + ' SP ' + %s.toFixed(1);" % (R('Pv'), R('Sp'))
        elif typ == 'motor':
            body = "let s = %s; return (s & 2) ? 'FAULT / TRIP' : ((s & 1) ? 'running' : ((s & 256) ? 'start blocked' : 'stopped'));" % R('Status')
        else:
            body = "let s = %s; return (s & 2) ? 'FAULT' : ((s & 1) ? 'open' : ((s & 256) ? 'travelling' : 'closed'));" % R('Status')
        s.text('o_%s_v' % t, 360, y + 3, 170, 20, '--', st['ink'], 12, True, sample='PV -8888.8 SP -8888.8')
        code, tg = ovcode(plant, body)
        s.dyn('Text', code, tg)
        markers(s, plant, st, t, 536, y + 4)
        alarm_ind(s, plant, st, t, 728, y + 5)
    s.ps("$a = HmiItem $scr HmiAlarmControl 'o_alarms' @{ Left=8; Top=684; Width=1264; Height=114 }; "
         "foreach($k in 'ToolBar','StatusBar'){ try { $a.$k.Visible = $false } catch { $global:HmiMiss += ('o_alarms.' + $k) } }; "
         "try { $a.WindowFlags = [Enum]::Parse($a.WindowFlags.GetType(), 'None') } catch { $global:HmiMiss += 'o_alarms.WindowFlags' }; AlarmCols $a 740")
    s._add('alarmctl', 'o_alarms', (8, 684, 1264, 114))
    return s


OVERVIEW = {'t01': overview, 'grid': grid_overview}
OV_FN = overview
TITLE = 'Plant'


# =====================================================================================================================
class View:
    """ONE device view of a type on a screen: items 'v?_*' at (VX, VY), groups 'base' + one per tab.
    Timer bodies use V('X') (value of member X of the selected device), k (device index), t (tab), tag, and the
    tables DESC WIRED ILK USED UNIT EU of the Loaded script."""

    def __init__(self, s, plant, typ, st):
        self.s, self.plant, self.typ, self.st = s, plant, typ, st
        self.pre = PRE[typ]
        self.ups = []          # (item, prop, body, group)
        self.groups = {}
        self.g = 'base'
        self.trends = []       # (item, tag)

    def _reg(self):
        it = self.s.items[-1]
        self.groups.setdefault(self.g, []).append(it['name'])

    def group(self, g):
        self.g = g
        self.s.layer = (self.typ, g)

    def chk(self, body):
        for m in re.findall(r"[VG]\('(\w+)'\)", body):
            if m not in MEMBERS[self.typ]:
                raise SystemExit('%s view: member %s not in MEMBERS' % (self.typ, m))
        return body

    def D(self, prop, body):
        self.ups.append((self.s.items[-1]['name'], prop, self.chk(body), self.g))

    def code(self, body):
        """a button: the device of this station's selection at the press; no write to a pin wired in the call"""
        self.chk(body)
        guard = ''
        bad = sorted({self.plant.idx(d['tag']) for d in self.plant.devs if self.plant.typ(d) == self.typ
                      for m in re.findall(r"G\('(\w+)'\)", body) if m in d.get('bind', {})})
        if bad:
            guard = 'if(%s.indexOf(k) >= 0){ return; } ' % js_val(bad)
        out = re.sub(r"V\('(\w+)'\)", r"Tags(p + '\1').Read()", body)
        out = re.sub(r"G\('(\w+)'\)", r"Tags(p + '\1')", out)
        D = js_list([d['tag'] for d in self.plant.devs])
        return ("let k = Screen.Items('dv_sel').Left; let p = %s[k - 1]; if(!p){ return; } %sp += '_'; " % (D, guard)) + out

    # ---- parts
    def rect(self, key, x, y, w, h, f, e='', bw=1):
        self.s.rect(self.pre + key, VX + x, VY + y, w, h, f, e, bw)
        self._reg()

    def txt(self, key, x, y, w, sample, body, size=12, col=None, bold=False, colbody=None, h=22, al='Left'):
        self.s.text(self.pre + key, VX + x, VY + y, w, h, '', col or self.st['ink'], size, bold, al, sample=sample)
        self._reg()
        self.D('Text', body)
        if colbody:
            self.D('ForeColor', colbody)

    def stat(self, key, x, y, w, t, size=11, col=None, bold=False, h=20):
        self.s.text(self.pre + key, VX + x, VY + y, w, h, t, col or self.st['ink2'], size, bold)
        self._reg()

    def hdr(self, key, y, t):
        self.stat(key, 12, y, 488, t, 13, self.st['ink'], True, 22)

    def fixed(self, *members):
        """TRUE when the program writes one of these inputs itself, for every device of this type: a control for it would do nothing. (For some
        of them only: the control is made, and dead_controls() refuses the page.)"""
        own = [d for d in self.plant.devs if self.plant.typ(d) == self.typ]
        return bool(own) and any(all((d['tag'], m) in self.plant.why for d in own) for m in members)

    def btn(self, key, x, y, w, label, body, h=32, sel=None):
        if '.Write(' in body and self.fixed(*re.findall(r"G\('(\w+)'\)", body)):
            if w >= 150:               # room for it: say why there is no button
                self.stat(key, x, y + 6, w, 'set by the program')
            return
        self.s.button(self.pre + key, VX + x, VY + y, w, h, label, self.code(body), 12)
        self._reg()
        if sel:
            st = self.st
            self.D('BackColor', 'return (%s) ? %s : %s;' % (sel, js_col(st['b_on']), js_col(st['b_off'])))
            self.D('ForeColor', 'return (%s) ? %s : %s;' % (sel, js_col(st['b_on_ink']), js_col(st['b_off_ink'])))

    def num(self, key, y, label, m, unit, step, lo, hi, dec=1, only=None):
        """value with -step / +step buttons; lo / hi: numbers or JS expressions; only: the input that must be on for the value to be used
        (when the program writes that one itself, no buttons: the value would be kept and never used)"""
        u = "' ' + UNIT[k - 1]" if unit == 'EU' else "'%s'" % ((' ' + unit) if unit else '')
        self.txt(key, 12, y + 5, 316, '%s -8888.%s %s' % (label, '8' * max(dec, 1), 'mbar' if unit == 'EU' else unit),
                 "return '%s ' + Number(V('%s')).toFixed(%d) + %s;" % (label, m, dec, u))
        if self.fixed(m):
            self.stat(key + '_fix', 334, y + 5, 154, 'set by the program')
            return
        if only and self.fixed(only):
            return
        stp = ('%g' % step)
        wr = "let t = G('%s'); t.Write(Math.max(%s, Math.min(%s, Math.round((t.Read() %%s %s) * 1000) / 1000)));" % (m, lo, hi, stp)
        self.btn(key + '_dn', 334, y, 74, '-' + stp, wr % '-', 30)
        self.btn(key + '_up', 414, y, 74, '+' + stp, wr % '+', 30)

    def frame(self, tabs):
        st = self.st
        self.group('base')
        self.rect('bg', 0, 0, VW, VH, st['v_bg'], st['v_edge'], 2)
        self.rect('band', 0, 0, VW, 44, st['v_band'], st['v_band'], 1)
        self.txt('title', 12, 9, 396, 'LIC01  Tank level control on FCV01',
                 "return D[k - 1] + '  ' + DESC[k - 1];", 16, '#FFFFFF', True, h=26)
        self.s.button(self.pre + 'close', VX + VW - 92, VY + 6, 84, 32, 'Close', "Screen.Items('dv_sel').Left = 0;", 12)
        self._reg()
        x = 12
        n = len(tabs)
        ws = [text_w(lab, 12) * 1.06 + 16 for _, lab in tabs]
        extra = (488 - 6 * (n - 1) - sum(ws)) / n
        for j, (key, lab) in enumerate(tabs, 1):
            w = int(ws[j - 1] + extra)
            self.s.button(self.pre + 'tab_' + key, VX + x, VY + 86, w, 32, lab, "Screen.Items('dv_tab').Left = %d;" % j, 12)
            self._reg()
            self.D('BackColor', 'return t == %d ? %s : %s;' % (j, js_col(st['b_on']), js_col(st['b_off'])))
            self.D('ForeColor', 'return t == %d ? %s : %s;' % (j, js_col(st['b_on_ink']), js_col(st['b_off_ink'])))
            x += w + 6
        mk = MARKERS[self.typ]
        self.txt('mk', 340, 52, 160, ' '.join(m for m, _ in mk),
                 "let s = V('Status'); return [%s].filter(String).join(' ');"
                 % ', '.join("(s & %d) ? '%s' : ''" % (1 << b, m) for m, b in mk), 13, st['ink'], True, al='Right')

    def state(self, sample, body, colbody):
        self.txt('state', 12, 50, 320, sample, body, 14, self.st['ink'], True, colbody, h=26)

    def ack_reset(self, y, reset=True):
        x = 12
        if reset:
            self.btn('reset_' + self.g, x, y, 140, 'Reset', "G('OpReset').Write(true);")
            x += 148
        self.btn('ack_' + self.g, x, y, 140, 'Acknowledge', "G('OpAck').Write(true);")

    def ilk_rows(self, y, pins, head, kind, fo_base):
        """one row per interlock pin: state and text (devices.json ilk_text, else the binding), first-out marked"""
        self.hdr('ih_' + pins[0], y, head)
        y += 26
        for j, pin in enumerate(pins):
            bad_word = {'saf': 'TRIP', 'prc': 'ACTING', 'perm': 'MISSING', 'vlv': 'ACTING'}[kind]
            self.txt('il_' + pin, 24, y, 476, '[%s] LT01 level measurement bad (PrcIlk2)  << FIRST OUT' % bad_word,
                     "let w = WIRED[k - 1]['%s']; if(w === undefined) return '[--] %s not used'; let x = ILK[k - 1]['%s'] || w; "
                     "return (V('%s') ? '[ok] ' : '[%s] ') + x + ' (%s)' + (V('FirstOut') == %d ? '  << FIRST OUT' : '');"
                     % (pin, pin, pin, pin, bad_word, pin, fo_base + j),
                     12, None, False,
                     "if(WIRED[k - 1]['%s'] === undefined) return 0xFF7A8794; return V('%s') ? %s : %s;"
                     % (pin, pin, js_col(self.st['ink']), js_col(RED if kind == 'saf' else AMBER_TXT)))
            y += 24
        return y + 4


def js_list(xs):
    return '[' + ', '.join(js_str(x) if isinstance(x, str) else str(x) for x in xs) + ']'


# ---- the four views ------------------------------------------------------------------------------------------------
def view_motor(s, plant, st, typ='motor'):
    """motor view, drawn in the screen's style (style 1 or 2); typ 'vsd': LibMotorVsd, + drive fault 5, + Speed tab"""
    v = View(s, plant, typ, st)
    v.frame(TABS[typ])
    MOTOR_FAULTS = MOTOR_FAULTS_ + (['drive fault (DrvOk 0)'] if typ == 'vsd' else [])
    v.state('FAULT: feedback lost while running',
            "let s = V('Status'); if(V('Tripped')) return 'TRIPPED (safety interlock)'; "
            "if(V('Fault')) return 'FAULT: ' + %s[V('FaultCode')]; return (s & 1) ? 'RUNNING' : ((s & 256) ? 'STOPPED, start blocked' : 'STOPPED');"
            % js_list(MOTOR_FAULTS),
            "let s = V('Status'); return (s & 2) ? %s : ((s & 32) ? %s : %s);" % (js_col(RED), js_col(st['sim']), js_col(st['ink'])))
    modes = "['Off', 'Man', 'Auto', 'LOCAL']"
    # operation
    v.group('op')
    v.txt('mode', 12, 128, 488, 'Mode: LOCAL (buttons at the motor), operator: Auto',
          "let m = %s; let s = 'Mode: ' + m[V('Mode')]; if(V('Mode') == 3) s += ' (buttons at the motor)'; return s + ', operator: ' + (m[V('OpMode')] || '?');" % modes,
          13, None, True)
    for j, lab in enumerate(('Off', 'Man', 'Auto')):
        v.btn('m%d' % j, 12 + 116 * j, 156, 110, lab, "G('OpMode').Write(%d);" % j, sel="V('OpMode') == %d" % j)
    v.txt('run', 12, 200, 488, 'Motor: running (feedback), contactor on (simulated)',
          "return 'Motor: ' + (V('Running') ? 'running (feedback)' : 'stopped') + ', contactor ' + (V('Out') ? 'on' : 'off') + (V('Sim') ? ' (simulated)' : '');")
    v.btn('start', 12, 226, 110, 'Start', "G('OpStart').Write(true);")
    v.btn('stop', 128, 226, 110, 'Stop', "G('OpStop').Write(true);")
    v.stat('mannote', 248, 232, 250, 'start and stop act in Man')
    v.txt('flt', 12, 270, 488, 'Fault: feedback lost while running (code 3)',
          "return V('Fault') ? 'Fault: ' + %s[V('FaultCode')] + ' (code ' + V('FaultCode') + ')' : 'Fault: none';" % js_list(MOTOR_FAULTS),
          12, None, True, "return V('Fault') ? %s : %s;" % (js_col(RED), js_col(st['ink2'])))
    v.txt('trp', 12, 294, 488, 'Safety trip: TRIPPED, reset when the interlock is healthy',
          "return V('Tripped') ? 'Safety trip: TRIPPED, reset when the interlock is healthy' : 'Safety trip: none';",
          12, None, True, "return V('Tripped') ? %s : %s;" % (js_col(RED), js_col(st['ink2'])))
    v.txt('sti', 12, 318, 488, 'Start limit: next start in 3600 s',
          "return V('StartInh') ? 'Start limit: next start in ' + Math.ceil(V('StartWait')) + ' s' : 'Start limit: a start is allowed';",
          12, None, False, "return V('StartInh') ? %s : %s;" % (js_col(AMBER_TXT), js_col(st['ink2'])))
    v.txt('auto', 12, 342, 488, 'Auto request (program): on; control place: remote',
          "return 'Auto request (program): ' + (V('AutoCmd') ? 'on' : 'off') + '; control place: ' + (V('LocRem') ? 'remote' : 'LOCAL');")
    v.ack_reset(380)
    # interlocks
    v.group('ilk')
    y = v.ilk_rows(126, ILK_M[0:4], 'Safety interlocks: trip, latched until reset', 'saf', 1)
    y = v.ilk_rows(y, ILK_M[4:8], 'Process interlocks: stop in Man and Auto', 'prc', 5)
    y = v.ilk_rows(y, ILK_M[8:12], 'Start permissives: block a start, never stop', 'perm', 99)
    # alarms / limits
    v.group('alm')
    v.hdr('ah', 126, 'Alarms (HMI alarm classes)')
    for j, (m, t, c, _) in enumerate(ALARMS[typ]):
        v.txt('a_' + m, 24, 152 + 24 * j, 476, '%s (%s): ACTIVE' % (t, c),
              "return '%s (%s): ' + (V('%s') ? 'ACTIVE' : 'no');" % (t, c, m), 12, None, False,
              "return V('%s') ? %s : %s;" % (m, js_col(RED if c == 'Alarm' else AMBER_TXT), js_col(st['ink2'])))
    v.hdr('sh', 230, 'Feedback supervision')
    v.num('fbt', 256, 'Feedback time', 'FbTime', 's', 0.5, 0.5, 30)
    v.num('fbl', 290, 'Feedback loss', 'FbLoss', 's', 0.5, 0.5, 10)
    v.hdr('lh', 330, 'Start limit')
    v.num('mxs', 356, 'Starts per window', 'MaxStarts', '', 1, 1, 32, 0)
    v.num('swn', 390, 'Window', 'StartWin', 's', 300, 300, 86400, 0)
    v.ack_reset(434, reset=False)
    v.stat('acknote', 160, 440, 340, 'clears the block\'s own flag (Status bit 6)')
    # maintenance
    v.group('mnt')
    v.hdr('ch', 126, 'Counters')
    v.txt('hrs', 24, 152, 476, 'Running hours 88888.88 h total, 88888.88 h since service',
          "return 'Running hours ' + V('RunHrs').toFixed(2) + ' h total, ' + V('RunHrsSvc').toFixed(2) + ' h since service';")
    v.txt('sts', 24, 176, 476, 'Starts 8888888 total, 8888888 since service',
          "return 'Starts ' + V('Starts') + ' total, ' + V('StartsSvc') + ' since service';")
    v.txt('due', 24, 200, 476, 'Service DUE (at 88888 h or 8888888 starts)',
          "return 'Service ' + (V('MaintDue') ? 'DUE' : 'not due') + ' (at ' + V('MaintHrs').toFixed(0) + ' h or ' + V('MaintStarts') + ' starts)';",
          12, None, True, "return V('MaintDue') ? %s : %s;" % (js_col(AMBER_TXT), js_col(st['ink'])))
    v.num('mh', 228, 'Service interval', 'MaintHrs', 'h', 500, 500, 100000, 0)
    v.num('ms', 262, 'Service interval', 'MaintStarts', 'starts', 1000, 1000, 1000000, 0)
    v.btn('svc', 12, 302, 160, 'Service done', "G('OpSvcDone').Write(true);")
    v.stat('svcnote', 182, 308, 318, 'sets the since-service counters to 0')
    v.hdr('lh2', 346, 'Start limit')
    v.txt('wait', 24, 372, 476, 'Next start in 3600 s (limit 16 starts in 86400 s)',
          "let n = V('MaxStarts'); let lim = n <= 0 ? 'no start limit' : 'limit ' + n + (n == 1 ? ' start' : ' starts') + ' in ' + V('StartWin').toFixed(0) + ' s'; "
          "return (V('StartInh') ? 'Next start in ' + Math.ceil(V('StartWait')) + ' s' : 'A start is allowed') + ' (' + lim + ')';",
          12, None, True, "return V('StartInh') ? %s : %s;" % (js_col(AMBER_TXT), js_col(st['ink'])))
    v.hdr('simh', 410, 'Simulation')
    v.txt('sim', 24, 436, 476, 'ON: contactor held off, feedback simulated',
          "return V('Sim') ? 'ON: contactor held off, feedback simulated' : 'off: the contactor is driven';",
          12, None, True, "return V('Sim') ? %s : %s;" % (js_col(st['sim']), js_col(st['ink2'])))
    v.btn('simb', 12, 462, 180, 'Simulation on / off', "let t = G('Sim'); t.Write(!t.Read());", sel="V('Sim')")
    if typ == 'vsd':
        v.group('spd')
        v.hdr('sph', 126, 'Speed, % of the drive range')
        v.txt('spv', 24, 152, 476, 'Set value 100.0 %, reference 100.0 %, actual 100.0 %',
              "return 'Set value ' + V('SpdSp').toFixed(1) + ' %, reference ' + V('SpdRef').toFixed(1) + ' %, actual ' + V('Spd').toFixed(1) + ' %';", 12, None, True)
        v.txt('spa', 24, 176, 476, 'Auto request (program) 100.0 %; drive ready: NO',
              "return 'Auto request (program) ' + V('AutoSpd').toFixed(1) + ' %; drive ready: ' + (V('DrvOk') ? 'yes' : 'NO');")
        v.num('ops', 204, 'Operator speed (Man, Local)', 'OpSpd', '%', 5, 0, 100)
        v.num('smn', 238, 'Lowest speed', 'SpdMin', '%', 5, 0, 100)
        v.num('smx', 272, 'Highest speed', 'SpdMax', '%', 5, 0, 100)
        v.num('rup', 306, 'Ramp up', 'RampUp', '%/s', 1, 0, 100)
        v.num('rdn', 340, 'Ramp down', 'RampDn', '%/s', 1, 0, 100)
        v.stat('rnote', 12, 378, 488, 'a stop sets the reference to 0 at once (the drive\'s own stop ramp applies)')
    return v


def view_vpos(s, plant, st):
    """position valve (LibValvePos): reference and position in %, Man / Auto, fault 1 position deviation"""
    v = View(s, plant, 'vpos', st)
    v.frame(TABS['vpos'])
    v.state('FAULT: position deviation',
            "let s = V('Status'); if(V('Fault')) return 'FAULT: position deviation'; "
            "return (s & 256) ? 'TRAVELLING' : ((s & 1) ? 'OPEN ' + V('Pos').toFixed(0) + ' %' : 'CLOSED');",
            "let s = V('Status'); return (s & 2) ? %s : ((s & 32) ? %s : %s);" % (js_col(RED), js_col(st['sim']), js_col(st['ink'])))
    v.group('op')
    v.txt('mode', 12, 128, 488, 'Mode: Auto', "return 'Mode: ' + ['', 'Man', 'Auto'][V('Mode')];", 13, None, True)
    for j, lab in ((1, 'Man'), (2, 'Auto')):
        v.btn('m%d' % j, 12 + 116 * (j - 1), 156, 110, lab, "G('OpMode').Write(%d);" % j, sel="V('OpMode') == %d" % j)
    v.txt('pos', 12, 200, 488, 'Reference 100.0 %, position 100.0 %, Auto request 100.0 %',
          "return 'Reference ' + V('PosRef').toFixed(1) + ' %, position ' + V('Pos').toFixed(1) + ' %, Auto request ' + V('AutoPos').toFixed(1) + ' %';", 12, None, True)
    v.num('opp', 226, 'Manual position', 'OpPos', '%', 5, 0, 100)
    v.txt('trk', 12, 266, 488, 'The feeding controller should track (Man, interlock or fault)',
          "return V('Track') ? 'The feeding controller should track (Man, interlock or fault)' : 'Follows the Auto request';")
    v.txt('flt', 12, 290, 488, 'Fault: position deviation (code 1)',
          "return V('Fault') ? 'Fault: position deviation (code 1)' : 'Fault: none';",
          12, None, True, "return V('Fault') ? %s : %s;" % (js_col(RED), js_col(st['ink2'])))
    v.ack_reset(328)
    v.group('ilk')
    y = v.ilk_rows(126, ILK_V, 'Interlocks: drive the valve to its fail position', 'vlv', 1)
    v.group('alm')
    v.hdr('ah', 126, 'Alarms (HMI alarm classes)')
    v.txt('a_Fault', 24, 152, 476, 'fault: position deviation (Alarm): ACTIVE',
          "return 'fault: position deviation (Alarm): ' + (V('Fault') ? 'ACTIVE' : 'no');",
          12, None, False, "return V('Fault') ? %s : %s;" % (js_col(RED), js_col(st['ink2'])))
    v.hdr('sh', 190, 'Supervision')
    v.num('dvl', 216, 'Deviation limit', 'DevLim', '%', 1, 0.5, 50)
    v.num('dvt', 250, 'Deviation time', 'DevTime', 's', 1, 1, 300)
    v.num('prt', 284, 'Rate limit (0 = none)', 'PosRate', '%/s', 1, 0, 100)
    v.txt('fail', 24, 324, 476, 'Fail position 100 % on interlock and fault',
          "return 'Fail position ' + V('FailPos').toFixed(0) + ' % on interlock and fault';")
    v.group('mnt')
    v.hdr('simh', 126, 'Simulation')
    v.txt('sim', 24, 152, 476, 'ON: output held at the fail position, position simulated',
          "return V('Sim') ? 'ON: output held at the fail position, position simulated' : 'off: the positioner is driven';",
          12, None, True, "return V('Sim') ? %s : %s;" % (js_col(st['sim']), js_col(st['ink2'])))
    v.btn('simb', 12, 178, 180, 'Simulation on / off', "let t = G('Sim'); t.Write(!t.Read());", sel="V('Sim')")
    return v


def view_total(s, plant, st):
    """totaliser (LibTotal): totals, flow in effect, pulses; OpReset = day total to 0"""
    v = View(s, plant, 'total', st)
    v.frame(TABS['total'])
    v.state('HELD: flow measurement bad',
            "let s = V('Status'); if(s & 2) return 'HELD: flow measurement bad'; "
            "return (s & 32) ? 'SIMULATED' : ((s & 1) ? 'COUNTING' : 'not counting');",
            "let s = V('Status'); return (s & 2) ? %s : ((s & 32) ? %s : %s);" % (js_col(AMBER_TXT), js_col(st['sim']), js_col(st['ink'])))
    v.group('op')
    v.txt('tday', 12, 128, 488, 'Day total 8888888.8 l', "return 'Day total ' + V('TotalDay').toFixed(1) + ' ' + UNIT[k - 1];", 20, None, True, h=32)
    v.txt('ttot', 12, 166, 488, 'Grand total 8888888.8 l', "return 'Grand total ' + V('Total').toFixed(1) + ' ' + UNIT[k - 1];", 13, None, True)
    v.txt('flow', 12, 192, 488, 'Flow in effect 888.88 l/s, pulses given 8888888',
          "return 'Flow in effect ' + V('FlowAct').toFixed(2) + ' ' + UNIT[k - 1] + '/s, pulses given ' + V('Pulses');")
    v.btn('rst', 12, 230, 200, 'Day total to 0', "G('OpReset').Write(true);")
    v.btn('ack', 218, 230, 140, 'Acknowledge', "G('OpAck').Write(true);")
    v.group('alm')
    v.hdr('ah', 126, 'Alarms (HMI alarm classes)')
    v.txt('a_bad', 24, 152, 476, 'flow measurement bad: totals held (Warning): ACTIVE',
          "return 'flow measurement bad: totals held (Warning): ' + (V('FlowBad') ? 'ACTIVE' : 'no');",
          12, None, False, "return V('FlowBad') ? %s : %s;" % (js_col(AMBER_TXT), js_col(st['ink2'])))
    v.hdr('ph', 190, 'Parameters')
    v.num('cut', 216, 'Low-flow cutoff', 'Cutoff', 'per s', 0.05, 0, 100, 2)
    v.num('pq', 250, 'Units per pulse', 'PulseQty', '', 1, 0, 100000)
    v.txt('pl', 24, 290, 476, 'a parameter was limited (ParLim)',
          "return V('ParLim') ? 'a parameter was limited (ParLim)' : '';", 12, None, False, "return %s;" % js_col(AMBER_TXT))
    v.group('mnt')
    v.hdr('simh', 126, 'Simulation')
    v.txt('sim', 24, 152, 476, 'ON: the simulated flow is totalled, the measurement ignored',
          "return V('Sim') ? 'ON: the simulated flow is totalled, the measurement ignored' : 'off: the measured flow is totalled';",
          12, None, True, "return V('Sim') ? %s : %s;" % (js_col(st['sim']), js_col(st['ink2'])))
    v.btn('simb', 12, 178, 180, 'Simulation on / off', "let t = G('Sim'); t.Write(!t.Read());", sel="V('Sim')")
    return v


def view_valve(s, plant, st):
    v = View(s, plant, 'valve', st)
    v.frame(TABS['valve'])
    v.state('FAULT: not closed in the travel time',
            "let s = V('Status'); if(V('Fault')) return 'FAULT: ' + %s[V('FaultCode')]; "
            "return (s & 1) ? 'OPEN' : ((s & 256) ? 'TRAVELLING' : 'CLOSED');" % js_list(VALVE_FAULTS),
            "let s = V('Status'); return (s & 2) ? %s : ((s & 32) ? %s : %s);" % (js_col(RED), js_col(st['sim']), js_col(st['ink'])))
    v.group('op')
    v.txt('mode', 12, 128, 488, 'Mode: Auto', "return 'Mode: ' + ['', 'Man', 'Auto'][V('Mode')];", 13, None, True)
    for j, lab in ((1, 'Man'), (2, 'Auto')):
        v.btn('m%d' % j, 12 + 116 * (j - 1), 156, 110, lab, "G('OpMode').Write(%d);" % j, sel="V('OpMode') == %d" % j)
    v.txt('pos', 12, 200, 488, 'Position: open limit and closed limit, solenoid on (simulated)',
          "let a = []; if(V('ZSO')) a.push('open limit'); if(V('ZSC')) a.push('closed limit'); "
          "return 'Position: ' + (a.length ? a.join(' and ') : 'between the limits') + ', solenoid ' + (V('Out') ? 'on' : 'off') + (V('Sim') ? ' (simulated)' : '');")
    v.btn('open', 12, 226, 110, 'Open', "G('OpOpen').Write(true);")
    v.btn('close2', 128, 226, 110, 'Close', "G('OpClose').Write(true);")
    v.stat('mannote', 248, 232, 250, 'open and close act in Man')
    v.txt('flt', 12, 270, 488, 'Fault: not closed in the travel time (code 2)',
          "return V('Fault') ? 'Fault: ' + %s[V('FaultCode')] + ' (code ' + V('FaultCode') + ')' : 'Fault: none';" % js_list(VALVE_FAULTS),
          12, None, True, "return V('Fault') ? %s : %s;" % (js_col(RED), js_col(st['ink2'])))
    v.txt('auto', 12, 294, 488, 'Auto request (program): open',
          "return 'Auto request (program): ' + (V('AutoCmd') ? 'open' : 'close');")
    v.ack_reset(332)
    v.group('ilk')
    y = v.ilk_rows(126, ILK_V, 'Interlocks: drive the valve to its fail position', 'vlv', 1)
    v.stat('ilknote', 12, y + 4, 488, 'In Man the valve then waits for the operator; in Auto it follows the program again.')
    v.group('alm')
    v.hdr('ah', 126, 'Alarms (HMI alarm classes)')
    v.txt('a_Fault', 24, 152, 476, 'fault (cause in the faceplate) (Alarm): ACTIVE',
          "return 'fault (Alarm): ' + (V('Fault') ? 'ACTIVE, ' + %s[V('FaultCode')] : 'no');" % js_list(VALVE_FAULTS),
          12, None, False, "return V('Fault') ? %s : %s;" % (js_col(RED), js_col(st['ink2'])))
    v.hdr('sh', 190, 'Supervision')
    v.num('trv', 216, 'Travel time', 'TravTime', 's', 1, 1, 300)
    v.txt('fail', 24, 256, 476, 'Fail position: open (spring), on interlock and fault',
          "return 'Fail position: ' + (V('FailPos') ? 'open' : 'closed') + ' (spring), on interlock and fault';")
    v.ack_reset(296, reset=False)
    v.group('mnt')
    v.hdr('fh', 126, 'Field signals')
    v.txt('zs', 24, 152, 476, 'Limit switch open ZSO 1, closed ZSC 1; solenoid 1',
          "return 'Limit switch open ZSO ' + (V('ZSO') ? 1 : 0) + ', closed ZSC ' + (V('ZSC') ? 1 : 0) + '; solenoid ' + (V('Out') ? 1 : 0);")
    v.hdr('simh', 190, 'Simulation')
    v.txt('sim', 24, 216, 476, 'ON: solenoid held off, limits follow the command',
          "return V('Sim') ? 'ON: solenoid held off, limits follow the command' : 'off: the solenoid is driven';",
          12, None, True, "return V('Sim') ? %s : %s;" % (js_col(st['sim']), js_col(st['ink2'])))
    v.btn('simb', 12, 242, 180, 'Simulation on / off', "let t = G('Sim'); t.Write(!t.Read());", sel="V('Sim')")
    return v


def view_analog(s, plant, st):
    v = View(s, plant, 'analog', st)
    v.frame(TABS['analog'])
    v.state('BAD: value held (substituted)',
            "let s = V('Status'); if(V('Bad')) return 'BAD: ' + (V('SubstMode') == 1 ? 'substitute value' : 'value held'); "
            "return (s & 32) ? 'SIMULATED' : ((V('HH') || V('H') || V('L') || V('LL')) ? 'LIMIT ACTIVE' : 'good');",
            "let q = %s; return q == 1 ? %s : (q == 2 ? %s : %s);" % (prio_js('analog', lambda m: "V('%s')" % m), js_col(RED), js_col(AMBER_TXT), js_col(st['ink'])))
    v.group('op')
    v.txt('pv', 12, 128, 240, '-8888.8 mbar', "return V('Pv').toFixed(1) + ' ' + UNIT[k - 1];", 28, None, True, h=40)
    v.txt('q', 260, 138, 240, 'quality: BAD (held)',
          "return 'quality: ' + (V('Bad') ? 'BAD' : (V('Sim') ? 'simulated' : 'good'));", 13, None, True,
          "return V('Bad') ? %s : %s;" % (js_col(RED), js_col(st['ink2'])))
    v.txt('lim', 12, 180, 488, 'Limit states: HH H L LL (interlocks, never suppressed)',
          "let a = []; if(V('HH')) a.push('HH'); if(V('H')) a.push('H'); if(V('L')) a.push('L'); if(V('LL')) a.push('LL'); "
          "return 'Limit states: ' + (a.length ? a.join(' ') : 'none') + ' (interlocks, never suppressed)';")
    v.txt('alm', 12, 204, 488, 'Alarms: HH, H, L, LL, BAD',
          "let a = []; if(V('AlmHH')) a.push('HH'); if(V('AlmH')) a.push('H'); if(V('AlmL')) a.push('L'); if(V('AlmLL')) a.push('LL'); if(V('AlmBad')) a.push('BAD'); "
          "return 'Alarms: ' + (a.length ? a.join(', ') : 'none') + (V('Supp') ? ' (SUPPRESSED)' : '');",
          12, None, True, "return V('AlmHH') || V('AlmLL') || V('AlmBad') ? %s : ((V('AlmH') || V('AlmL')) ? %s : %s);"
          % (js_col(RED), js_col(AMBER_TXT), js_col(st['ink2'])))
    v.ack_reset(240, reset=False)
    v.group('ilk')
    v.hdr('uh', 126, 'Wired to this measurement (interlocks and loops)')
    used = [u for d in plant.devs if plant.typ(d) == 'analog' for u in plant.used_by(d)]
    n = max([len(plant.used_by(d)) for d in plant.devs if plant.typ(d) == 'analog'] + [1])
    sample = max([u[0] + (' (now 100.0)', ' (signal 1, input 0)', ' (signal 1, input 0: blocks)')[u[2]] for u in used] + [''], key=lambda x: text_w(x, 11))
    for j in range(min(n, 16)):
        v.txt('u%d' % j, 24, 152 + 24 * j, 476, sample,
              "let u = USED[k - 1][%d]; if(!u) return ''; if(u[1] && u[2]){ let q = Tags(p + u[1]).Read() ? 1 : 0; "
              "return u[0] + ' (signal ' + q + ', input ' + (1 - q) + (q && u[2] == 2 ? ': blocks' : '') + ')'; } return u[0] + (u[1] ? ' (now ' + Number(Tags(p + u[1]).Read()).toFixed(u[1] == 'Pv' ? 1 : 0) + ')' : '');" % j,
              11)
    v.group('alm')
    v.hdr('lh', 126, 'Limits in the unit of the value')
    for j, (m, lab) in enumerate((('LimHH', 'High high'), ('LimH', 'High'), ('LimL', 'Low'), ('LimLL', 'Low low'))):
        v.num('l' + m, 150 + 34 * j, lab, m, 'EU', 1, "V('EuLo')", "V('EuHi')")
    v.num('hy', 286, 'Hysteresis', 'Hyst', 'EU', 0.5, 0, 50)
    v.num('dhl', 320, 'Delay H / L', 'DlyHL', 's', 1, 0, 600)
    v.num('dhh', 354, 'Delay HH / LL', 'DlyHHLL', 's', 1, 0, 600)
    v.txt('sup', 12, 398, 316, 'Alarm suppression: ON', "return 'Alarm suppression: ' + (V('Supp') ? 'ON' : 'off');",
          12, None, True, "return V('Supp') ? %s : %s;" % (js_col(AMBER_TXT), js_col(st['ink2'])))
    v.btn('supb', 334, 392, 154, 'Suppress on / off', "let t = G('Supp'); t.Write(!t.Read());", sel="V('Supp')")
    v.ack_reset(436, reset=False)
    v.group('mnt')
    v.hdr('sgh', 126, 'Signal')
    v.txt('raw', 24, 152, 476, 'Raw 88.88 mA, bad below 3.6 or above 21.0 mA for 0.5 s',
          "return 'Raw ' + V('Raw').toFixed(2) + ' mA, bad below ' + V('BadLo').toFixed(1) + ' or above ' + V('BadHi').toFixed(1) + ' mA for ' + V('BadDly').toFixed(1) + ' s';")
    v.txt('scl', 24, 176, 476, 'Scaling 4.0 ... 20.0 mA = -8888.8 ... 8888.8 mbar',
          "return 'Scaling ' + V('RawLo').toFixed(1) + ' ... ' + V('RawHi').toFixed(1) + ' mA = ' + V('EuLo').toFixed(1) + ' ... ' + V('EuHi').toFixed(1) + ' ' + UNIT[k - 1];")
    v.num('flt', 202, 'Filter time', 'FiltT', 's', 0.5, 0, 60)
    v.txt('sub', 12, 246, 316, 'On bad: substitute -8888.8',
          "return 'On bad: ' + (V('SubstMode') == 1 ? 'substitute ' + V('SubstVal').toFixed(1) : 'hold the last value');")
    v.btn('subb', 334, 240, 154, 'Hold / substitute', "let t = G('SubstMode'); t.Write(t.Read() == 1 ? 0 : 1);", sel="V('SubstMode') == 1")
    v.hdr('simh', 286, 'Simulation')
    v.txt('sim', 12, 318, 316, 'Simulation: ON', "return 'Simulation: ' + (V('Sim') ? 'ON' : 'off');",
          12, None, True, "return V('Sim') ? %s : %s;" % (js_col(st['sim']), js_col(st['ink2'])))
    v.btn('simb', 334, 312, 154, 'Simulation on / off', "let t = G('Sim'); t.Write(!t.Read());", sel="V('Sim')")
    v.num('simv', 352, 'Simulated value', 'SimVal', 'EU', 5, "V('EuLo')", "V('EuHi')", only='Sim')
    trend_tab(v, 'analog')
    return v


def view_pid(s, plant, st):
    v = View(s, plant, 'pid', st)
    v.frame(TABS['pid'])
    mode_names = "['', 'Man', 'Auto', 'Cas']"
    # Mode is the operator's 1..3; tracking and forced are Status bits 8 and 2 (contract)
    eff = "let s = V('Status'); let e = (s & 4) ? 'FORCED (bad PV)' : ((s & 256) ? 'TRACKING' : (%s[V('Mode')] || '?'));" % mode_names
    v.state('FORCED (bad PV), output 100.0 %',
            eff + " return e + ', output ' + V('Out').toFixed(1) + ' %';",
            "return (V('Status') & 4) ? %s : (V('AlmDev') ? %s : %s);" % (js_col(RED), js_col(AMBER_TXT), js_col(st['ink'])))
    v.group('op')
    v.txt('mode', 12, 128, 488, 'Mode in effect: FORCED (bad PV), operator: Auto',
          eff + " return 'Mode in effect: ' + e + ', operator: ' + (%s[V('OpMode')] || '?');" % mode_names, 13, None, True)
    if v.fixed('OpMode'):
        v.stat('mfix', 12, 162, 488, 'mode set by the program')
    for j, lab in ((1, 'Man'), (2, 'Auto'), (3, 'Cas')):
        v.btn('m%d' % j, 12 + 116 * (j - 1), 156, 110, lab, "G('OpMode').Write(%d);" % j, sel="V('OpMode') == %d" % j)
    for j, (m, lab) in enumerate((('Pv', 'PV'), ('Sp', 'SP'), ('Out', 'Out'))):
        u = "' %'" if m == 'Out' else "' ' + UNIT[k - 1]"
        v.txt('v' + m, 12 + 164 * j, 200, 158, '%s -888.8 mbar' % lab, "return '%s ' + V('%s').toFixed(1) + %s;" % (lab, m, u), 18, None, True, h=28)
    v.num('sp', 240, 'Set value', 'OpSp', 'EU', 1, "V('SpLo')", "V('SpHi')")
    v.num('out', 274, 'Manual output', 'OpOut', '%', 5, 0, 100)
    if not v.fixed('OpOut', 'OpSp'):
        v.stat('outnote', 12, 306, 488, 'the manual output acts in Man; the set value in Auto (Cas: the master)')
    v.txt('err', 12, 332, 488, 'Error -888.8 % of span, output at its limit',
          "return 'Error ' + V('Err').toFixed(1) + ' % of span' + (V('AtLim') ? ', output at its limit' : '');")
    v.ack_reset(366, reset=False)
    v.group('ilk')
    v.hdr('th', 126, 'Tracking')
    v.txt('trk', 24, 152, 476, 'Tracking ON: output 100.0 % (wired: not XV01.Opened)',
          "let w = WIRED[k - 1]['TrkOn']; return 'Tracking ' + (V('TrkOn') ? 'ON: output ' + V('TrkVal').toFixed(1) + ' %' : 'off') + (w ? ' (wired: ' + w + ')' : '');",
          12, None, True, "return V('TrkOn') ? %s : %s;" % (js_col(AMBER_TXT), js_col(st['ink'])))
    v.hdr('bh', 186, 'Bad process value')
    v.txt('pvb', 24, 212, 476, 'PV quality BAD (wired: LT01.Bad)',
          "let w = WIRED[k - 1]['PvBad']; return 'PV quality ' + (V('PvBad') ? 'BAD' : 'good') + (w ? ' (wired: ' + w + ')' : '');",
          12, None, True, "return V('PvBad') ? %s : %s;" % (js_col(RED), js_col(st['ink'])))
    v.txt('bad', 24, 236, 476, 'In Auto / Cas a bad PV forces: safe output 100.0 %',
          "return 'In Auto / Cas a bad PV forces: ' + (V('BadAct') == 1 ? 'safe output ' + V('SafeOut').toFixed(1) + ' %' : 'hold the output');")
    v.txt('frc', 24, 260, 476, 'Forced now: YES', "return 'Forced now: ' + (V('Forced') ? 'YES' : 'no');",
          12, None, True, "return V('Forced') ? %s : %s;" % (js_col(RED), js_col(st['ink2'])))
    v.txt('pvw', 24, 294, 476, 'PV from LT01.Pv', "let w = WIRED[k - 1]['Pv']; return w ? 'PV from ' + w : 'PV not wired';")
    v.group('alm')
    v.hdr('dh', 126, 'Deviation alarm (Warning)')
    v.txt('dev', 24, 152, 476, 'Deviation alarm: ACTIVE', "return 'Deviation alarm: ' + (V('AlmDev') ? 'ACTIVE' : 'no');",
          12, None, True, "return V('AlmDev') ? %s : %s;" % (js_col(AMBER_TXT), js_col(st['ink2'])))
    v.num('dvl', 176, 'Deviation limit', 'DevLim', '% span', 1, 1, 100)
    v.num('dvd', 210, 'Deviation delay', 'DevDly', 's', 10, 0, 3600, 0)
    v.hdr('lh', 250, 'Set value and output limits')
    v.num('spl', 276, 'Set value low', 'SpLo', 'EU', 5, "V('PvLo')", "V('SpHi')")
    v.num('sph', 310, 'Set value high', 'SpHi', 'EU', 5, "V('SpLo')", "V('PvHi')")
    v.num('spr', 344, 'Set value ramp', 'SpRate', '/min', 1, 0, 1000)
    v.num('ol', 378, 'Output low', 'OutLo', '%', 5, 0, "V('OutHi')")
    v.num('oh', 412, 'Output high', 'OutHi', '%', 5, "V('OutLo')", 100)
    v.ack_reset(452, reset=False)
    v.group('mnt')
    v.hdr('tuh', 126, 'Tuning')
    v.num('kp', 150, 'Gain Kp', 'Kp', '', 0.1, 0, 50, 2)
    v.num('ti', 184, 'Integral time Ti', 'Ti', 's', 10, 0, 3600, 0)
    v.num('td', 218, 'Derivative time Td', 'Td', 's', 1, 0, 600, 0)
    v.txt('dir', 24, 258, 476, 'Action: reverse (output rises as the PV falls)',
          "return V('Dir') ? 'Action: direct (output rises with the PV)' : 'Action: reverse (output rises as the PV falls)';")
    v.txt('ip', 24, 282, 476, 'Integral part -888.8 %', "return 'Integral part ' + V('Integ').toFixed(1) + ' %';")
    v.num('so', 312, 'Safe output', 'SafeOut', '%', 5, 0, 100)
    trend_tab(v, 'pid')
    return v


def trend_tab(v, typ):
    """one trend control per instance (a trend's source is fixed at engineering), 10 min; parked outside the
    screen while not shown (a hidden trend control records nothing)"""
    v.group('trd')
    s, plant = v.s, v.plant
    tx, ty, tw, th = VX + 12, VY + 126, 488, 476
    v.trend_geo = (tx, ty, tw, th)
    pens = TREND_PENS[typ]
    for d in plant.devs:
        if plant.typ(d) != typ:
            continue
        if typ == 'analog':
            lo, hi = float(plant.par(d, 'EuLo')), float(plant.par(d, 'EuHi'))
        else:
            lo, hi = float(plant.par(d, 'PvLo')), float(plant.par(d, 'PvHi'))
            lo, hi = min(lo, 0.0), max(hi, 100.0)          # the output is 0..100 %
        nm = 'vt_' + d['tag']
        s.ps('$i = Trend %s %d %d %d %d @(%s) @(%s) %g %g 5' % (ps(nm), tx, ty, tw, th,
                                                               ', '.join(ps('%s_%s' % (d['tag'], m)) for m, _ in pens),
                                                               ', '.join(ps(c) for _, c in pens), lo, hi))
        s.names.add(nm)
        s.items.append(dict(kind='hidden', name=nm, geo=(tx, ty, tw, th), layer=(typ, 'trd'), trend=True))
        v.trends.append((nm, d['tag']))
    # after the trends: over their 'Selected Trend' box, with the legend line
    v.rect('tr_cov', 2, 124, VW - 4, 64, v.st['v_bg'], v.st['v_bg'], 0)
    leg = {'analog': 'value (black), last 10 min, since the page opened',
           'pid': 'PV (black, thick), SP (grey), output in % (blue), last 10 min'}[typ]
    v.stat('tr_leg', 12, 130, 488, leg, 12, v.st['ink'])


VIEW_FN = {'motor': view_motor, 'valve': view_valve, 'analog': view_analog, 'pid': view_pid,
           'vsd': lambda s, plant, st: view_motor(s, plant, st, 'vsd'), 'vpos': view_vpos, 'total': view_total}


# =====================================================================================================================
def loaded_js(plant, views):
    """the Loaded timer of a screen: shows the view of the selected device and its tab, fills it (writes only
    what changed), moves the selected device's trend in"""
    D = [d['tag'] for d in plant.devs]
    T = [plant.typ(d) for d in plant.devs]
    WIRED = [d.get('bind', {}) for d in plant.devs]
    ILK = [d.get('ilk_text', {}) for d in plant.devs]
    USED = [[list(u) for u in plant.used_by(d)] for d in plant.devs]
    UNIT = [plant.unit(d) for d in plant.devs]
    VI = {v.typ: v.groups for v in views}
    TB = {v.typ: [k for k, _ in TABS[v.typ]] for v in views}
    TRN = {tag: nm for v in views for nm, tag in v.trends}
    trx = next((v.trend_geo[0] for v in views if v.trends), 0)
    L = ['var D = %s, T = %s;' % (js_val(D), js_val(T)),
         'var DESC = %s;' % js_val([d.get('desc', '') for d in plant.devs]),
         'var WIRED = %s;' % js_val(WIRED), 'var ILK = %s;' % js_val(ILK), 'var USED = %s;' % js_val(USED),
         'var UNIT = %s;' % js_val(UNIT),
         'var VI = %s;' % js_val(VI), 'var TB = %s;' % js_val(TB), 'var TRN = %s;' % js_val(TRN),
         'var S = { k: -1, t: -1, c: {} };',
         'function rv(n, pr, v){ var x = n + "." + pr; if(S.c[x] !== v){ S.c[x] = v; Screen.Items(n)[pr] = v; } }',
         'function dvUpdate(){',
         "  var k = Screen.Items('dv_sel').Left; if(!(k >= 1 && k <= D.length)) k = 0;",
         "  var ty = k ? T[k - 1] : '';",
         "  var t = Screen.Items('dv_tab').Left; if(!(ty && TB[ty] && t >= 1 && t <= TB[ty].length)) t = 1;",
         "  var tab = (ty && TB[ty]) ? TB[ty][t - 1] : '';",
         '  if(k != S.k || t != S.t){ S.k = k; S.t = t; S.c = {};',
         "    for(var v in VI){ for(var g in VI[v]){ var on = v == ty && (g == 'base' || g == tab); var a = VI[v][g]; for(var i = 0; i < a.length; i++){ Screen.Items(a[i]).Visible = on; } } }",
         "    for(var d in TRN){ Screen.Items(TRN[d]).Left = (k && D[k - 1] == d && tab == 'trd') ? %d : %d; } }" % (trx, TREND_PARK),
         '  if(!k || !VI[ty]) return;',
         "  var tag = D[k - 1], p = tag + '_';"]
    for v in views:
        L.append("  if(ty == '%s'){" % v.typ)
        groups = ['base'] + [k for k, _ in TABS[v.typ]]
        for g in groups:
            ups = [u for u in v.ups if u[3] == g]
            if not ups:
                continue
            ind = '    '
            if g != 'base':
                L.append("    if(tab == '%s'){" % g)
                ind = '      '
            for n, prop, body, _ in ups:
                b = re.sub(r"V\('(\w+)'\)", r"Tags(p + '\1').Read()", body)
                L.append('%srv(%s, %s, (function(){ %s })());' % (ind, js_str(n), js_str(prop), b))
            if g != 'base':
                L.append('    }')
        L.append('  }')
    L += ['}', 'HMIRuntime.Timers.SetInterval(dvUpdate, 500);']
    return '\n'.join(L)


def build_screen(plant, st, preview_only=False):
    """part 1 (overview) and the view parts of one style's screen"""
    p1 = OV_FN(plant, st)
    types = []
    for d in plant.devs:
        if plant.typ(d) not in types:
            types.append(plant.typ(d))
    order = [t for t in ('motor', 'valve', 'analog', 'pid', 'vsd', 'vpos', 'total') if t in types]
    parts, views = [], []
    cur = None
    for typ in order:
        s = Screen(st['scr'], bg=st['page'])
        v = VIEW_FN[typ](s, plant, st if typ == 'motor' else NEUTRAL)
        views.append(v)
        s.ps("foreach($o in @($scr.ScreenItems | ? { $_.Name -like '%s*' -and $_.Name -notlike 'vt_*' })){ $o.Visible = $false }" % v.pre)
        if v.trends:
            s.ps("foreach($o in @($scr.ScreenItems | ? { @(%s) -contains $_.Name })){ $o.Left = %d }" % (', '.join(ps(n) for n, _ in v.trends), TREND_PARK))
        if cur is not None and cur.count() + s.count() <= MAX_ITEMS:
            cur.lines += s.lines
            cur.items += s.items
            cur.names |= s.names
            cur.scripts += s.scripts
            cur.types.append(typ)
        else:
            cur = s
            cur.types = [typ]
            parts.append(cur)
    names = set(p1.names)
    for p in parts:
        if names & p.names:
            raise SystemExit('item names twice on %s: %s' % (st['scr'], sorted(names & p.names)))
        names |= p.names
    js = loaded_js(plant, views)
    files = []
    f1 = [PRELUDE, "# screen '%s' (%s), part 1 of %d: the overview of T01. Makes the screen anew: run the view parts after it"
          % (st['scr'], st['name'], 1 + len(parts)),
          "NewScreen %s %d %d %s | Out-Null" % (ps(st['scr']), SW, SH, ps(st['page']))] + p1.lines
    if st['n'] == 1:
        f1.append("$hmi.RuntimeSettings.StartScreen = %s" % ps(st['scr']))
    f1.append("Done %s" % ps('%s part 1' % st['scr']))
    files.append(('hmi_ov%d.ps1' % st['n'], '\n'.join(f1) + '\n', p1))
    for j, p in enumerate(parts, 2):
        pres = '|'.join(PRE[t] for t in p.types)
        L = [PRELUDE, "# screen '%s', part %d of %d: the shared device view(s) %s (route B, per station)"
             % (st['scr'], j, 1 + len(parts), ', '.join(p.types)),
             "OldScreen %s | Out-Null" % ps(st['scr']),
             "# a second run of this part alone: its own items away first (UNPROVEN: Delete of a screen item)",
             "foreach($o in @($scr.ScreenItems | ? { $_.Name -match '^(%s)' %s})){ $o.Delete() }"
             % (pres, ''.join("-or $_.Name -eq %s " % ps(n) for v in views if v.typ in p.types for n, _ in v.trends))]
        if any(v.trends for v in views if v.typ in p.types):
            L.append(TREND_PS)
        L += p.lines
        if j == 1 + len(parts):
            L += ["# Loaded: one timer (500 ms) fills the view of the selected device (all views of this screen)",
                  "foreach($o in @($scr.EventHandlers)){ $o.Delete() }",
                  "$scr.EventHandlers.Create([Enum]::Parse((HmiType 'HmiScreenEventType'), 'Loaded')).Script.ScriptCode = @'",
                  js, "'@"]
        L.append("Done %s" % ps('%s part %d' % (st['scr'], j)))
        files.append(('hmi_ov%d_views%d.ps1' % (st['n'], j - 1), '\n'.join(L) + '\n', p))
    return files, p1, parts, views, js


# =====================================================================================================================
_FONT = {}


def font(size, bold=False):
    from PIL import ImageFont
    k = (size, bold)
    if k not in _FONT:
        for f in (('/System/Library/Fonts/Supplemental/Arial Bold.ttf' if bold else '/System/Library/Fonts/Supplemental/Arial.ttf'),
                  'DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf'):
            try:
                _FONT[k] = ImageFont.truetype(f, size)
                break
            except OSError:
                pass
        else:
            _FONT[k] = ImageFont.load_default()
    return _FONT[k]


def text_w(t, size, bold=False):
    try:
        return font(size, bold).getlength(t)
    except Exception:
        return len(t) * size * 0.62


def clash(a, b):
    """two items that may be on the page at the same time"""
    la, lb = a['layer'], b['layer']
    if la[0] != lb[0]:
        return False
    return la[1] == lb[1] or la[1] == 'base' or lb[1] == 'base'


def check(items, name, problems):
    texts = [it for it in items if it['kind'] in ('text', 'button')]
    for it in texts:
        x, y, w, h = it['geo']
        tw = text_w(it['text'], it['size'], it.get('bold', False)) * 1.06 + (12 if it['kind'] == 'button' else 0)
        if tw > w:
            problems.append('%s: %s "%s" needs %d px, has %d' % (name, it['name'], it['text'], tw, w))
        if it['size'] + 4 > h:
            problems.append('%s: %s font %s in a box %d high' % (name, it['name'], it['size'], h))
        if it['kind'] == 'text' and it['size'] < 11:
            problems.append('%s: %s font below 11' % (name, it['name']))
    solid = texts + [it for it in items if it['kind'] in ('widget', 'alarmctl')]
    for i, a in enumerate(solid):
        for b in solid[i + 1:]:
            if not clash(a, b):
                continue
            ax, ay, aw, ah = a['geo']
            bx, by, bw, bh = b['geo']
            if ax < bx + bw and bx < ax + aw and ay < by + bh and by < ay + ah:
                problems.append('%s: %s overlaps %s' % (name, a['name'], b['name']))
    for it in items:      # the overview stays left of the view panel (no block needed: a tap never reaches under it)
        if it['layer'][0] == 'ov' and it['kind'] not in ('alarmctl',) and not it['name'].startswith(('h_', 'dv_')):
            x, y, w, h = it['geo']
            if x + w > VX - 4 and y + h > VY and y < VY + VH:
                problems.append('%s: overview item %s reaches into the view panel' % (name, it['name']))


def preview(path, items, bg, w=SW, h=SH):
    from PIL import Image, ImageDraw
    im = Image.new('RGB', (w, h), bg)
    d = ImageDraw.Draw(im)
    for it in items:
        x, y, ww, hh = it['geo']
        k = it['kind']
        if k == 'rect':
            d.rectangle([x, y, x + ww - 1, y + hh - 1], fill=it['fill'], outline=it['edge'], width=max(1, it['bw']))
        elif k == 'circle':
            d.ellipse([x, y, x + ww, y + hh], fill=it['fill'], outline=it['edge'], width=2)
        elif k == 'line':
            d.line(it['p'], fill=it['col'], width=it['lw'])
        elif k == 'widget':
            d.rectangle([x, y, x + ww - 1, y + hh - 1], fill='#BFC6CD', outline='#4A5561')
            d.text((x + 4, y + 4), it['label'], fill='#1E2830', font=font(11))
        elif k == 'button':
            d.rectangle([x, y, x + ww - 1, y + hh - 1], fill='#E4E8EC', outline='#8A96A3')
            fnt = font(it['size'])
            tw = fnt.getlength(it['text'])
            d.text((x + (ww - tw) / 2, y + (hh - it['size']) / 2), it['text'], fill='#22313F', font=fnt)
        elif k == 'text':
            fnt = font(it['size'], it['bold'])
            tw = fnt.getlength(it['text'])
            tx = x if it['al'] == 'Left' else (x + (ww - tw) / 2 if it['al'] == 'Center' else x + ww - tw)
            d.text((tx, y + (hh - it['size']) / 2), it['text'], fill=it['col'], font=fnt)
        elif k in ('alarmctl',) or it.get('trend'):
            d.rectangle([x, y, x + ww - 1, y + hh - 1], fill='#FAFAFA', outline='#8A96A3')
            d.text((x + 8, y + 8), 'trend' if it.get('trend') else 'alarm control', fill='#22313F', font=font(12))
    im.save(path)


# =====================================================================================================================
def node_checks(plant, screens):
    """every script parses (new Function); a mock run of the Loaded timer and the buttons on two stations"""
    node = shutil.which('node')
    if not node:
        return ['node not found: script checks skipped'], 0
    init = {}
    for t, (typ, v) in plant.ttype.items():      # start values from devices.json / the sources, by data type
        if typ == 'Bool':
            init[t] = (str(v).upper() == 'TRUE') if not isinstance(v, bool) else v
        elif typ in ('Int', 'DInt', 'Word'):
            init[t] = (int(v[3:], 16) if str(v).startswith('16#') else int(float(v))) if v not in (None, '') else 0
        else:
            init[t] = float(v) if v not in (None, '') else 0.0
    for t in plant.tagset:
        if t.endswith(('_Pv', '_Sp', '_LevelPct')):
            init[t] = 50.0
    for t, v in (('P01_Mode', 2), ('LIC01_Mode', 2), ('XV01_Mode', 2), ('LT01_Raw', 12.0), ('T01_SupplyOk', True),
                 ('T01_LSHH01Ok', True)):
        init[t] = v
    scr = []
    for name, items, scripts, js in screens:
        scr.append(dict(name=name, js=js,
                        items={it['name']: dict(Left=TREND_PARK if it.get('trend') else it['geo'][0], Visible=not it['name'].startswith(('vm_', 'vv_', 'va_', 'vp_')),
                                                Text='', BackColor=0, ForeColor=0) for it in items},
                        scripts=[[n, k, c] for n, k, c in scripts]))
    harness = r"""
const INIT = %s, SCR = %s;
let fails = 0, oks = 0;
function ok(c, msg){ if(c){ oks++; } else { fails++; console.log('FAIL ' + msg); } }
function mkTags(store){ return function(n){ if(!(n in store)) throw new Error('no HMI tag ' + n);
  return { Read: () => store[n], Write: v => { store[n] = v; } }; }; }
function station(sc, store){ const it = JSON.parse(JSON.stringify(sc.items));
  const Screen = { Items: n => { if(!(n in it)) throw new Error('no item ' + n + ' on ' + sc.name); return it[n]; } };
  let cb = null; const HMIRuntime = { Timers: { SetInterval: (f, ms) => { cb = f; } }, UI: { SysFct: { ChangeScreen: () => {} } } };
  const Tags = mkTags(store);
  const run = code => new Function('Screen', 'Tags', 'HMIRuntime', code)(Screen, Tags, HMIRuntime);
  run(sc.js);
  return { it, run, tick: () => cb(), tap: n => { const s = sc.scripts.find(x => x[0] == n && x[1] == 'tap'); if(!s) throw new Error('no tap script ' + n); run(s[2]); } };
}
// 1. every script parses
let n = 0;
for(const sc of SCR){ for(const s of sc.scripts){ try { new Function('Screen', 'Tags', 'HMIRuntime', s[2]); n++; } catch(e){ fails++; console.log('FAIL parse ' + sc.name + ' ' + s[0] + ': ' + e.message); } }
  try { new Function('Screen', 'Tags', 'HMIRuntime', sc.js); n++; } catch(e){ fails++; console.log('FAIL parse Loaded ' + sc.name + ': ' + e.message); } }
console.log('scripts parsed: ' + n);
// 2. every dynamization runs against the tags and returns a value
for(const sc of SCR){ const st = station(sc, Object.assign({}, INIT));
  for(const s of sc.scripts){ if(s[1] != 'dyn') continue; let r; try { r = st.run(s[2]); } catch(e){ r = e.message; }
    ok(r !== undefined && !(typeof r == 'string' && r.indexOf('no HMI tag') >= 0) && !(typeof r == 'number' && isNaN(r)), sc.name + ' dyn ' + s[0] + ' -> ' + r); } }
// 3. two stations on each screen, one tag store
for(const sc of SCR){ try {
  const store = Object.assign({}, INIT); const A = station(sc, store), B = station(sc, store);
  const vis = (st, pre) => Object.keys(st.it).filter(n => n.startsWith(pre) && !n.startsWith('vt_') && st.it[n].Visible).length;
  A.tap('o_P01_b'); B.tap('o_LIC01_b'); A.tick(); B.tick();
  ok(vis(A, 'vm_') > 10 && vis(A, 'vp_') == 0 && vis(A, 'va_') == 0, sc.name + ' A shows the motor view only');
  ok(vis(B, 'vp_') > 10 && vis(B, 'vm_') == 0, sc.name + ' B shows the PID view only');
  ok(A.it['vm_title'].Text.indexOf('P01') == 0 && B.it['vp_title'].Text.indexOf('LIC01') == 0, sc.name + ' titles ' + A.it['vm_title'].Text + ' / ' + B.it['vp_title'].Text);
  ok(A.it['vm_ilk_SafIlk1'] === undefined, 'item names');
  ok(!A.it['vm_il_SafIlk1'].Visible && A.it['vm_m2'].Visible, sc.name + ' A: tab operation only');
  ok(A.it['vm_m2'].BackColor != A.it['vm_m0'].BackColor, sc.name + ' A: Auto button marked');
  A.tap('vm_start'); ok(store.P01_OpStart === true && store.P02_OpStart === false, sc.name + ' A Start wrote P01_OpStart only');
  B.tap('vp_sp_up'); ok(store.LIC01_OpSp == 51, sc.name + ' B +1 wrote LIC01_OpSp = ' + store.LIC01_OpSp);
  A.tap('o_P02_b'); A.tick(); A.tap('vm_m1'); ok(store.P02_OpMode == 1 && store.P01_OpMode == 2, sc.name + ' A selected P02, Man wrote P02_OpMode only');
  ok(A.it['vm_title'].Text.indexOf('P02') == 0, sc.name + ' A title P02');
  // interlocks tab, first out
  A.tap('o_P01_b'); A.tap('vm_tab_ilk'); store.P01_PrcIlk1 = false; store.P01_FirstOut = 5; A.tick();
  ok(A.it['vm_il_PrcIlk1'].Visible && !A.it['vm_m2'].Visible, sc.name + ' A interlock tab shown, operation hidden');
  ok(A.it['vm_il_PrcIlk1'].Text.indexOf('FIRST OUT') > 0 && A.it['vm_il_PrcIlk1'].Text.indexOf('LT01 level high high') > 0, sc.name + ' first out: ' + A.it['vm_il_PrcIlk1'].Text);
  ok(A.it['vm_il_SafIlk2'].Text.indexOf('not used') > 0, sc.name + ' unused pin: ' + A.it['vm_il_SafIlk2'].Text);
  // maintenance: start limit
  store.P01_StartInh = true; store.P01_StartWait = 12.3; A.tap('vm_tab_mnt'); A.tick();
  ok(A.it['vm_wait'].Text.indexOf('Next start in 13 s') == 0, sc.name + ' ' + A.it['vm_wait'].Text);
  // trend: B to the trend tab moves LIC01's trend in, A's selection keeps it parked for A
  B.tap('vp_tab_trd'); B.tick(); A.tick();
  ok(B.it['vt_LIC01'].Left < 1280 && B.it['vt_LT01'].Left == 1300 && A.it['vt_LIC01'].Left == 1300, sc.name + ' trend placed for B only');
  // analog: B selects LT01, alarms tab, a limit step, suppression
  B.tap('o_LT01_b'); B.tick(); ok(B.it['vt_LIC01'].Left == 1300 && vis(B, 'va_') > 5 && vis(B, 'vp_') == 0, sc.name + ' B on LT01, PID view hidden, trend parked');
  B.tap('va_tab_alm'); B.tick(); B.tap('va_lLimHH_up'); ok(store.LT01_LimHH == 91, sc.name + ' LimHH +1 -> ' + store.LT01_LimHH);
  B.tap('va_supb'); ok(store.LT01_Supp === true, sc.name + ' suppression on');
  B.tap('va_tab_ilk'); B.tick(); ok(B.it['va_u0'].Text.length > 10, sc.name + ' used-by row: ' + B.it['va_u0'].Text);
  // valve
  A.tap('o_XV01_b'); A.tick(); A.tap('vv_m1'); A.tap('vv_open'); ok(store.XV01_OpMode == 1 && store.XV01_OpOpen === true, sc.name + ' valve Man + Open');
  // close
  A.tap('vv_close'); A.tick(); ok(vis(A, 'vv_') == 0 && vis(A, 'vm_') == 0, sc.name + ' Close hides the view');
  // overview: unacknowledged flashes, marker
  store.P01_Status = 64 | 8 | 2; store.P01_Fault = true;   // a high-priority alarm, not acknowledged
  const ov = sc.scripts.filter(s => s[1] == 'dyn' && (s[0] == 'o_P01_af1' || s[0] == 'o_P01_mkM'));
  ok(ov.length == 2 && ov.every(s => A.run(s[2]) === true), sc.name + ' P01 flash square and M marker visible');
} catch(e){ fails++; console.log('FAIL ' + sc.name + ': ' + e.message + ' ' + (e.stack || '').split('\\n')[1]); } }
console.log('mock checks: ' + oks + ' passed, ' + fails + ' failed');
process.exit(fails ? 1 : 0);
""" % (json.dumps(init), json.dumps(scr))
    with tempfile.NamedTemporaryFile('w', suffix='.js', delete=False) as f:
        f.write(harness)
        fn = f.name
    r = subprocess.run([node, fn], capture_output=True, text=True)
    os.unlink(fn)
    out = (r.stdout + r.stderr).strip().splitlines()
    return out, r.returncode


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--preview', help='folder for ov1.png, ov2.png and the views')
    ap.add_argument('--no-node', action='store_true')
    # the callable part for another task: its own devices.json and library sources, files into its own folder,
    # a generic overview (one row per device) instead of the T01 drawing; see HMI.md "Calling make_hmi.py"
    ap.add_argument('--devices', help='devices.json of another task (default: this example)')
    ap.add_argument('--src', help='folder with the library sources LibMotor .. LibPid (default: ./src)')
    ap.add_argument('--out', help='folder for the hmi_*.ps1 files (default: here)')
    ap.add_argument('--overview', choices=sorted(OVERVIEW), help='t01 (default here) or grid (default with --devices)')
    ap.add_argument('--title', default='Plant', help='header text of the grid overview')
    a = ap.parse_args()
    global SRC, OV_FN, TITLE
    if a.src:
        SRC = os.path.abspath(a.src)
    ovk = a.overview or ('grid' if a.devices else 't01')
    OV_FN, TITLE = OVERVIEW[ovk], a.title
    outdir = os.path.abspath(a.out) if a.out else HERE
    os.makedirs(outdir, exist_ok=True)
    plant = Plant(a.devices, demo=(ovk == 't01'))
    if ovk != 't01':
        a.no_node = True               # the node checks drive the T01 drawing (P01, LT01, LIC01 ...)
    out = [('hmi_tags.ps1', build_tags(plant), None)]
    txt, al, nal = build_alarms(plant)
    out.append(('hmi_alarms.ps1', txt, al))
    problems, report, node_in = [], [], []
    check(al.items, 'Alarms', problems)
    for st in STYLES:
        files, p1, parts, views, js = build_screen(plant, st)
        out += files
        items = p1.items + [i for p in parts for i in p.items]
        check(items, st['scr'], problems)
        scripts = p1.scripts + [x for p in parts for x in p.scripts]
        node_in.append((st['scr'], items, scripts, js))
        if a.preview:
            os.makedirs(a.preview, exist_ok=True)
            preview(os.path.join(a.preview, 'ov%d.png' % st['n']), p1.items, st['page'])
            for v in views:
                for g in [k for k, _ in TABS[v.typ]]:
                    its = p1.items + [i for i in items if i['layer'][0] == v.typ and i['layer'][1] in ('base', g)]
                    preview(os.path.join(a.preview, 'ov%d_%s_%s.png' % (st['n'], v.typ, g)), its, st['page'])
    for scn, _, scripts, _ in node_in:
        problems += ['%s: control %s writes %s.%s, which the program writes itself (%s)' % ((scn,) + x) for x in dead_controls(plant, scripts)]
    for k, v, _ in out:
        if any(ord(ch) > 127 for ch in v):
            raise SystemExit('%s: non-ASCII characters %s' % (k, sorted({ch for ch in v if ord(ch) > 127})))
        with open(os.path.join(outdir, k), 'w', newline='\r\n') as f:
            f.write(v)
    print('devices: %s' % ' '.join('%s(%s)' % (d['tag'], plant.typ(d)) for d in plant.devs))
    if plant.noview:
        print('no view (type not in TYPEV, left out): %s' % ' '.join('%s(%s)' % (d['tag'], d['type']) for d in plant.noview))
    print('%-22s %d tags' % ('hmi_tags.ps1', len(plant.tags)))
    print('%-22s %d discrete alarms, screen Alarms: %d items' % ('hmi_alarms.ps1', nal, al.count()))
    for k, _, s in out[2:]:
        extra = ''
        if s and getattr(s, 'types', None):
            extra = ' (views: %s)' % ', '.join(s.types)
        print('%-22s %d items%s' % (k, s.count(), extra))
    if not a.no_node:
        lines, rc = node_checks(plant, node_in)
        for ln in lines:
            print('node: ' + ln)
        if rc:
            problems.append('node checks failed')
    if problems:
        print('PROBLEMS:')
        for p in problems:
            print('  ' + p)
        raise SystemExit(1)
    print('checks: every text fits its box, no texts overlap, all items inside their screen, ASCII only')


if __name__ == '__main__':
    main()
