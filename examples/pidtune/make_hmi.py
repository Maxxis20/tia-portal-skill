#!/usr/bin/env python3
"""WinCC Unified page of the PID tuner (MTP1000 Unified Comfort, 1280 x 800): all loops of loops.json on one page, a
button "i" beside every controller, ONE pop-up for all of them.

    python3 make_hmi.py                       # writes hmi/, checks it (exit 1 with the list of problems)
    python3 make_hmi.py --look <folder>       # also draws the pages as .svg from values of the offline runner
    tia.sh run - 900 < hmi/hmi_tags1.ps1      # HMI tags (all hmi_tags*.ps1)
    tia.sh run - 900 < hmi/hmi_loops.ps1      # screen 'Loops' part 1 (made anew: always run the other parts after it)
    tia.sh run - 900 < hmi/hmi_loops2.ps1     #   part 2: the pop-up, values and tuner
    tia.sh run - 900 < hmi/hmi_loops3.ps1     #   part 3: the pop-up, trend; Loaded timer, start screen, compile, save
    tia.sh hmi-start

Three hidden items hold what belongs to ONE browser or panel, so two stations can work on two loops at the same time:
'lsel' (its Left = number of the loop in the pop-up, 0 = closed), 'ask' (the loop whose start is being asked),
'sty' (0 dark, 1 light). Every script builds the tag names from the loop's id at run time; only the fields one can type
into (an IO field has a fixed tag) exist once per loop, on the same place, one set visible.

The curve: 120 narrow rectangles for the PV and 120 for the output. Each covers two points of the tuner's trend, from the
lowest to the highest and on to the point before, so the curve has no gaps. The points come packed in four strings per
loop (src/43_FB_TuneCurve.scl): the whole test is there when the pop-up opens in the middle of it.

Checks as in ../pumpstn/make_hmi.py, whose item model is used here: tags resolve in src/, names unique, inside screen and
cards, no overlap, texts fit, ASCII, every script runs against a mock and the buttons write what they should."""
import argparse
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SRC, OUT = os.path.join(HERE, 'src'), os.path.join(HERE, 'hmi')


def _load(name, path):
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


pu = _load('pumpstn_make_hmi', os.path.normpath(os.path.join(HERE, '..', 'pumpstn', 'make_hmi.py')))
ps, js_val, tagname, Scl = pu.ps, pu.js_val, pu.tagname, pu.Scl
SW, SH = 1280, 800
LOOPS = json.load(open(os.path.join(HERE, 'loops.json')))['loops']
IDS = [l['id'] for l in LOOPS]
PID = [l['bind'] == 'LibPid' for l in LOOPS]
if len(LOOPS) > 5:
    raise SystemExit('the plant page has room for five loops and the events: add a page')

# ---- colours: name, light, dark. Dark is in use, the button in the header changes it on this station only
COL = {'page': ('#EEF2F5', '#12181F'), 'card': ('#FFFFFF', '#1C252F'), 'line': ('#C9D3DC', '#34424F'),
       'ink': ('#1F2933', '#E6EDF3'), 'dim': ('#5F6F7D', '#8FA1B1'), 'pipe': ('#8AA0B4', '#465666'),
       'btn': ('#E2E8EE', '#2A3642'), 'accent': ('#2F6FD0', '#4F9DFF'), 'on': ('#FFFFFF', '#10161C'),
       'air': ('#F4F8FB', '#0D1218'), 'run': ('#2E9E4F', '#35C46A'), 'warn': ('#E8820C', '#FF9F1C'),
       'dark': ('#10161C', '#10161C'), 'fault': ('#C4121F', '#FF5A5C'), 'pv': ('#2F6FD0', '#4F9DFF'),
       'sp': ('#1E7E3C', '#35C46A'), 'out': ('#A85808', '#FFB347'), 'off': ('#D3DAE0', '#3A4754')}
DARK = {k: v[1] for k, v in COL.items()}
POP = (8, 64, 1264, 728)
PX, PW, NCOL = 660, 600, 120                       # the plots: left edge, width, columns
Y1, H1, Y2, H2 = 104, 332, 508, 220                # upper plot (PV minus set value), lower plot (output)
STEPS = ['Check', 'Settle', 'Relay', 'Result']
WAITS = ['idle', 'next: loop in Auto, PV good, no interlock, no other test in the group',
         'next: PV close to the set value and quiet for # s; nothing is moved',
         'next: three cycles in a row that agree within 10 %', 'next: apply the proposal, or discard it']
WHY = ['', 'aborted by the operator', 'the PV is bad', 'the PV went too far from the set value', 'no oscillation in time',
       'the loop was taken out of Auto', 'an interlock took the output', 'the cycles differ too much',
       'the loop did not become steady', 'no room for the relay between the output limits',
       'the swing is no wider than the hysteresis', 'the loop is not in Auto', 'the PV is bad', '',
       'the output is too near its limit', 'an interlock has the output', 'another loop of the group is being tested',
       'a test is running', 'the set value was changed', 'the PV is too noisy',
       'a number in the memory of the test was none', 'span or direction of the controller changed',
       'the two halves of a cycle differ too much', 'the swing is too fast for the calls of the tuner']
EVT = ['', 'started', 'result', 'aborted', 'refused', 'applied', 'undone']
RULES = ['', 'the calmest, slower', 'faster, more overshoot', 'only where the PV is quiet']
NOPID = 'no PID here: long dead time'


class Page(pu.Pg):
    """the item model of the pumping stations, colours by name: made in dark, painted again by the timer"""

    def __init__(self, name, names=None, paint=None):
        super().__init__(name, names)
        self.paint = paint if paint is not None else []

    def _c(self, n, prop, key):
        if key:
            self.paint.append((n, prop, key))
        return DARK[key] if key else ''

    def rect(self, n, x, y, w, h, fill, edge='', bw=1, **k):
        if fill == pu.HDR:                                   # hidden(): no colour of ours
            return super().rect(n, x, y, w, h, fill, edge, bw, **k)
        super().rect(n, x, y, w, h, self._c(n, 'BackColor', fill), self._c(n, 'BorderColor', edge or fill), bw, **k)

    def card(self, n, x, y, w, h, title=None, fill='card', edge='line', tcol='ink', size=16):
        self.cardn = None
        self.rect(n, x, y, w, h, fill, edge, 1, role='card')
        self.cardn = n
        if title:
            self.text(n + '_t', x + 12, y + 10, int(pu.text_w(title, size, True) * 1.06) + 8, size + 8, title, tcol, size, True)

    def text(self, n, x, y, w, h, t, col='ink', *a, **k):
        super().text(n, x, y, w, h, t, self._c(n, 'ForeColor', col), *a, **k)
        self.items[-1].update(label=t, al=a[2] if len(a) > 2 else k.get('al', 'Left'))

    def button(self, n, x, y, w, h, label, js, size=13, bg='btn', fg='ink', **k):
        super().button(n, x, y, w, h, label, js, size, static=(self._c(n, 'BackColor', bg), self._c(n, 'ForeColor', fg)), **k)
        self.items[-1]['label'] = label

    def tag(self, n, x, y, w, h, label, size=12, bg='off', fg='ink', **k):
        """a coloured word: rectangle and text"""
        self.rect(n + '_b', x, y, w, h, bg, bg, 1, hide=k.get('hide', False))
        self.text(n, x + 2, y + (h - size - 6) // 2, w - 4, size + 6, label, fg, size, True, 'Center', **k)

    def circle(self, n, cx, cy, r, fill, edge='', **k):
        super().circle(n, cx, cy, r, self._c(n, 'BackColor', fill), self._c(n, 'BorderColor', edge), **k)

    def line(self, n, x1, y1, x2, y2, col, w=2, hide=False):
        super().line(n, x1, y1, x2, y2, self._c(n, 'LineColor', col), w, hide)

    def io(self, n, x, y, w, h, tag, fmt, size=15, stack=None):
        if tag not in pu.TAGSET:
            raise SystemExit('field %s: no HMI tag %s' % (n, tag))
        self._add('io', n, (x, y, w, h), 'text', stack=stack, text='8888.88', size=size, bold=False, tag=tag)
        self.lines.append('$i = Io %s %d %d %d %d %s %s %s' % (ps(n), x, y, w, h, ps(tag), ps(fmt), size))
        self.lines.append('Opt $i @{ BackColor=%s; ForeColor=%s; BorderColor=%s }' % tuple(
            ps(self._c(n, p, c)) for p, c in (('BackColor', 'air'), ('ForeColor', 'ink'), ('BorderColor', 'line'))))
        self.lines.append('$i.Visible = $false')


def own_tags():
    core = ['OpStart', 'OpAbort', 'OpClose', 'OpDiscard', 'OpApply', 'OpUndo', 'Running', 'Step', 'StepS', 'Reason', 'Refused', 'Holder', 'Cycle',
            'Good', 'Progress', 'PKp', 'PTi', 'PTd', 'DKp', 'DTi', 'Clamp', 'Win', 'TrMid', 'Lim.Guard', 'Lim.D0', 'Lim.TSet', 'Rule', 'NoPid', 'Valid', 'Fresh',
            'Ku', 'Tu', 'Amp', 'Hz', 'Dz', 'CanUndo', 'OldKp', 'OldTi', 'OldTd']
    core += ['%s.%s' % (t, m) for t in ('TRes', 'TApp') for m in ('YEAR', 'MONTH', 'DAY', 'HOUR', 'MINUTE')]
    P = []
    for l, pid in zip(LOOPS, PID):
        i = l['id']
        P += ['"T_%s".Core.%s' % (i, m) for m in core]
        P += ['"T_%s".%s' % (i, m) for m in (('Pv', 'Sp', 'Out', 'PvBad', 'HKp', 'HTi', 'HTd') if pid
                                             else ('Pv', 'Sp', 'U', 'Bad', 'IsOn', 'Span', 'PropB', 'HKp', 'HTi'))]
        if pid:
            P += ['"PID_%s".%s' % (i, m) for m in ('OpMode', 'OpOut', 'OutLo', 'OutHi', 'Dir')]
        P += ['"C_%s".%s' % (i, m) for m in ('Cnt', 'E1', 'E2', 'U1', 'U2')]
    for k in range(1, 9):
        P += ['"TuneLog".Ev[%d].%s' % (k, m) for m in ('T.HOUR', 'T.MINUTE', 'T.SECOND', 'Loop', 'What', 'Code', 'Kp', 'Ti')]
    return [(tagname(p), p) for p in P]


# =====================================================================================================================
def tap(body):
    """a button of the pop-up: k = its loop; nothing happens when the pop-up is closed"""
    return ("let L = %s; let k = Screen.Items('lsel').Left; if(k >= 1 && k <= L.length){ let T = 'T_' + L[k - 1] + '_'; let C = T + 'Core_'; %s }"
            % (js_val(IDS), body))


def page_plant():
    pg = Page('Loops')
    pg.hidden('lsel', 0)
    pg.hidden('ask', 0)
    pg.hidden('sty', 0)
    pg.group = 'top'
    pg.rect('bg', 0, 0, SW, SH, 'page', card=False)
    pg.rect('h_band', 0, 0, SW, 56, 'card', 'line', card=False)
    pg.text('h_title', 16, 14, 420, 28, 'PID auto-tuner, one for each loop', 'ink', 19, True)
    pg.text('h_note', 460, 20, 330, 18, 'the i beside a controller opens its settings', 'dim', 12)
    pg.button('h_sty', 1160, 10, 104, 36, 'Light', "let s = Screen.Items('sty'); s.Left = s.Left == 1 ? 0 : 1;")
    pg.group = 'base'
    for k, l in enumerate(LOOPS, 1):
        x, y = 8 + 424 * ((k - 1) % 3), 64 + 352 * ((k - 1) // 3)
        b = 'l%d_' % k
        pg.card(b + 'c', x, y, 416, 344)
        pg.text(b + 'tag', x + 14, y + 10, 110, 26, l['tag'], 'ink', 18, True)
        pg.text(b + 'tx', x + 126, y + 14, 278, 18, l['text'], 'dim', 12, False, 'Right')
        pg.tag(b + 'tune', x + 14, y + 48, 72, 26, 'TUNE', 13, 'warn', 'dark', hide=True)
        # pipe, valve (two triangles), measuring point, controller
        pg.rect(b + 'pipe', x + 14, y + 134, 388, 8, 'pipe')
        for s, dx in (('a', 0), ('b', 22), ('c', 44)):
            pg.line(b + 'v' + s, x + 78 + dx, y + 124, x + 78 + (44 - dx), y + 152, 'out', 3) if s != 'b' else \
                pg.line(b + 'v' + s, x + 100, y + 80, x + 100, y + 138, 'dim', 2)
        pg.line(b + 'vl', x + 78, y + 124, x + 78, y + 152, 'out', 3)
        pg.line(b + 'vr', x + 122, y + 124, x + 122, y + 152, 'out', 3)
        pg.line(b + 'w1', x + 100, y + 80, x + 226, y + 80, 'dim', 2)
        pg.line(b + 'w2', x + 260, y + 114, x + 260, y + 134, 'dim', 2)
        pg.circle(b + 'ctl', x + 260, y + 80, 34, 'air', 'dim', stack=b + 'ctl')
        pg.text(b + 'ctx', x + 232, y + 71, 56, 18, l['tag'], 'ink', 12, True, 'Center', stack=b + 'ctl')
        pg.button(b + 'i', x + 310, y + 60, 44, 40, 'i', "Screen.Items('ask').Left = 0; Screen.Items('lsel').Left = %d;" % k, 18, 'accent', 'on')
        for j, (s, t, c) in enumerate((('pv', 'PV', 'pv'), ('sp', 'Set value', 'sp'), ('ou', 'Output', 'out'))):
            pg.text(b + s + 'l', x + 14 + 132 * j, y + 172, 124, 18, t, 'dim', 12)
            pg.text(b + s, x + 14 + 132 * j, y + 192, 126, 34, '', c, 22, True, sample='100.0 %')
        pg.line(b + 'ln', x + 14, y + 240, x + 402, y + 240, 'line', 1)
        pg.tag(b + 'mo', x + 14, y + 252, 96, 28, 'AUTO', 13, 'run', 'dark')
        pg.text(b + 'tu', x + 130, y + 256, 272, 20, '', 'ink', 14, False, 'Right', sample='Kp 88.88, Ti 8888.8 s')
        pg.text(b + 'st', x + 14, y + 294, 388, 36, '', 'dim', 12, sample='no result: a number in the memory of the test was none')
    x, y = 8 + 424 * (len(LOOPS) % 3), 64 + 352 * (len(LOOPS) // 3)
    pg.card('ev', x, y, 416, 344, 'Events')
    for r in range(1, 9):
        yy = y + 42 + 36 * (r - 1)
        pg.text('ev%d_a' % r, x + 14, yy, 66, 18, '', 'dim', 12, sample='88:88:88')
        pg.text('ev%d_b' % r, x + 82, yy, 60, 18, '', 'ink', 12, True, sample='TIC A')
        pg.text('ev%d_c' % r, x + 144, yy, 60, 18, '', 'ink', 12, sample='aborted')
        pg.text('ev%d_d' % r, x + 206, yy, 204, 32, '', 'dim', 11, sample='Kp 88.88, Ti 8888.8 s')
    pg.cardn = None
    pg.text('note', 16, 768, 900, 20, 'Tuning on a real plant needs a person present: the test moves the valve, and the PV swings.', 'dim', 12)
    return pg


def page_values(names, paint):
    pg = Page('Loops', names, paint)
    pg.group = 'pv'
    X = 24
    pg.rect('p_bg', *POP, 'card', 'line', 2, role='card')
    pg.cardn = 'p_bg'
    pg.rect('p_hd', 10, 66, 1260, 34, 'btn')
    pg.text('p_tag', X, 70, 120, 28, '', 'ink', 18, True, sample='TIC A')
    pg.text('p_txt', 150, 75, 420, 20, '', 'ink', 13, sample='Model A as cooling: more output, lower PV')
    pg.button('p_close', 1168, 68, 96, 30, 'Close', "Screen.Items('ask').Left = 0; Screen.Items('lsel').Left = 0;")
    for j, (s, t, c) in enumerate((('pv', 'PV', 'pv'), ('sp', 'Set value', 'sp'), ('ou', 'Output to the valve', 'out'))):
        pg.rect('p_%s_b' % s, X + 196 * j, 108, 188, 60, 'air', 'line')
        pg.text('p_%s_l' % s, X + 8 + 196 * j, 111, 172, 18, t, 'dim', 12)
        pg.text('p_' + s, X + 8 + 196 * j, 130, 172, 34, '', c, 23, True, 'Right', sample='-888.8 %')
    # mode and tuning in use
    pg.tag('p_mode', X, 178, 84, 30, 'NOT AUTO', 12, 'off', 'dark')
    pg.button('p_man', X + 92, 178, 78, 30, 'Manual', tap("if(%s[k - 1]){ Tags('PID_' + L[k - 1] + '_OpMode').Write(1); }" % js_val(PID)))
    pg.button('p_auto', X + 174, 178, 78, 30, 'Auto', tap("if(%s[k - 1]){ Tags('PID_' + L[k - 1] + '_OpMode').Write(2); }" % js_val(PID)))
    pg.text('p_mol', X + 260, 184, 92, 18, 'Manual output', 'dim', 12)
    pg.text('p_info', X + 92, 213, 484, 18, '', 'dim', 12, False, 'Right', sample='proportional band 1888.8 K, proposal 1888.8 K; output 0 to 100 %')
    for j, t in enumerate(('Gain Kp, % / %', 'Integral time Ti, s', 'Derivative time Td, s')):
        pg.text('p_l%d' % j, X + 140 * j, 236, 134, 18, t, 'dim', 12)
    pg.text('p_appl', X + 424, 236, 152, 18, 'Last Apply or Undo', 'dim', 12, False, 'Right')
    pg.text('p_app', X + 424, 258, 152, 20, '', 'ink', 13, False, 'Right', sample='2026-12-26 88:88')
    for k, (l, pid) in enumerate(zip(LOOPS, PID), 1):
        i = l['id']
        F = [('p_f%d_kp' % k, X, 254, 126, 'T_%s_HKp' % i, '{F3}'), ('p_f%d_ti' % k, X + 140, 254, 126, 'T_%s_HTi' % i, '{F1}')]
        if pid:
            F += [('p_f%d_td' % k, X + 280, 254, 126, 'T_%s_HTd' % i, '{F1}'), ('p_f%d_mo' % k, X + 356, 178, 84, 'PID_%s_OpOut' % i, '{F1}')]
        for n, x, y, w, tag, fmt in F:
            pg.io(n, x, y, w, 30, tag, fmt, stack=n.split('_')[2])
    pg.text('p_notd', X + 280, 260, 134, 18, 'no D part', 'dim', 12, stack='td')
    pg.line('p_ln1', X, 292, X + 576, 292, 'line', 1)
    # the tuner: one button place for each job, so a double click cannot answer the question
    pg.button('p_start', X, 300, 112, 34, 'Start test', "let k = Screen.Items('lsel').Left; Screen.Items('ask').Left = k;", 13, 'accent', 'on')
    pg.button('p_abort', X, 300, 112, 34, 'Abort', tap("Tags(C + 'OpAbort').Write(true);"), 13, 'fault', 'on', stack='p_start')
    [i for i in pg.items if i['name'] == 'p_start'][0]['stack'] = 'p_start'
    for j, t in enumerate(STEPS):
        pg.tag('p_s%d' % (j + 1), X + 120 + 115 * j, 300, 110, 34, t, 13, 'off', 'ink')
    pg.rect('p_stb', X, 342, 576, 48, 'air', 'line')
    pg.text('p_st', X + 10, 346, 450, 20, '', 'ink', 14, True, sample='3  Relay: cycle 88, alike 3 of 3')
    pg.text('p_ss', X + 466, 346, 100, 20, '', 'ink', 13, False, 'Right', sample='88888 s')
    pg.text('p_sw', X + 10, 368, 556, 18, '', 'dim', 12, sample=max(WAITS, key=len).replace('#', '888'))
    pg.rect('p_pb', X, 394, 576, 6, 'off')
    pg.rect('p_pf', X, 394, 576, 6, 'accent')
    pg.text('p_rt', X, 406, 576, 20, '', 'ink', 13, True, sample='Last result, 2026-12-26 88:88 (the swing of this test without a result: 88.88 %)')
    for j, (s, t) in enumerate((('ku', 'Ku, ultimate gain'), ('tu', 'Tu, period'), ('a', 'a, swing'), ('d', 'd, relay'), ('h', 'h, hysteresis'))):
        pg.text('p_m%s_l' % s, X + 116 * j, 428, 112, 18, t, 'dim', 12)
        pg.text('p_m' + s, X + 116 * j, 446, 112, 24, '', 'ink', 16, True, sample='8888.8 s')
    pg.line('p_ln2', X, 474, X + 576, 474, 'line', 1)
    pg.text('p_rl', X, 486, 40, 18, 'Rule', 'dim', 12)
    for r, (t, w) in enumerate((('Calm PI', 92), ('Fast PI', 92), ('PID', 72)), 1):
        pg.button('p_r%d' % r, X + 44 + 98 * (r - 1), 480, w, 30, t,
                  tap("if(%s[k - 1]){ Tags(C + 'Rule').Write(3); }" % js_val(PID)
                      if r == 3 else "Tags(C + 'Rule').Write(%d);" % r))
    pg.text('p_rx', X + 322, 486, 254, 18, '', 'dim', 12, False, 'Right', sample=max(RULES + [NOPID], key=len))
    # present, proposed, change, before the last Apply
    pg.rect('p_th', X, 516, 456, 24, 'btn')
    cx = [(X + 60, 92, 'present'), (X + 156, 92, 'proposed'), (X + 252, 92, 'change'), (X + 348, 104, 'before Apply')]
    for j, (x, w, t) in enumerate(cx):
        pg.text('p_th%d' % j, x, 519, w, 18, t, 'ink', 12, False, 'Right')
    for r, t in enumerate(('Kp', 'Ti, s', 'Td, s')):
        y = 544 + 26 * r
        pg.text('p_t%d' % r, X + 8, y, 50, 20, t, 'ink', 13)
        for j, (x, w, _) in enumerate(cx):
            pg.text('p_t%d%d' % (r, j), x, y, w, 20, '', 'accent' if j == 1 else 'ink', 14, j == 1, 'Right', sample='-8888.8')
    pg.button('p_apply', X + 468, 516, 108, 48, 'Apply', tap("if(Tags(C + 'Fresh').Read()){ Tags(C + 'OpApply').Write(true); }"), 15, 'run', 'dark')
    pg.button('p_undo', X + 468, 572, 108, 34, 'Undo', tap("if(Tags(C + 'CanUndo').Read()){ Tags(C + 'OpUndo').Write(true); }"))
    # what happened, or the question before a start
    pg.rect('p_mb', X, 628, 576, 126, 'air', 'line')
    pg.text('p_m1', X + 14, 638, 548, 24, '', 'ink', 15, True, sample='No result: a number in the memory of the test was none')
    pg.text('p_m2', X + 14, 664, 548, 36, '', 'dim', 12, sample='The output will step +-88 %; the PV may swing, the test ends at')
    pg.button('p_yes', X + 14, 708, 190, 36, 'Yes, start the test', tap("if(Screen.Items('ask').Left == k){ Tags(C + 'OpStart').Write(true); } Screen.Items('ask').Left = 0;"), 13, 'accent', 'on')
    pg.button('p_no', X + 216, 708, 100, 36, 'No', "Screen.Items('ask').Left = 0;")
    # two buttons in two places: a double tap on a message must not reach the result behind it
    pg.button('p_msgok', X + 324, 708, 120, 36, 'Close message', tap("Tags(C + 'OpClose').Write(true);"))
    pg.button('p_disc', X + 452, 708, 110, 36, 'Discard result', tap("if(Tags(C + 'Fresh').Read() && !Tags(C + 'Refused').Read()){ Tags(C + 'OpDiscard').Write(true); }"))
    pg.text('p_note', X, 764, 576, 18, 'A person must be present: the test moves the valve, and the PV swings.', 'dim', 12)
    return pg


def page_curve(names, paint):
    pg = Page('Loops', names, paint)
    pg.group, pg.cardn = 'pv', None
    pg.text('q_t', PX, 80, 10, 18, '', 'ink', 12)                          # keeps the name order of part 3 (q_*)
    pg.text('q_wl', PX + 420, Y1 + H1 + 4, 180, 18, '', 'dim', 12, False, 'Right', sample='width 88888 s')
    for s, y, h, div in (('e', Y1, H1, 4), ('u', Y2, H2, 4)):
        pg.rect('q_%s_bg' % s, PX, y, PW, h, 'air', 'line')
        for j in range(1, div):
            pg.line('q_%s_h%d' % (s, j), PX, y + h * j // div, PX + PW, y + h * j // div, 'line', 1)
        for j in range(1, 5):
            pg.line('q_%s_v%d' % (s, j), PX + PW * j // 5, y, PX + PW * j // 5, y + h, 'line', 1)
        for j, yy in enumerate((y, y + h // 2 - 8, y + h - 16)):
            pg.text('q_%s_y%d' % (s, j), 612, yy, 44, 16, '', 'dim', 11, False, 'Right', sample='+88.8')
    pg.line('q_zero', PX, Y1 + H1 // 2, PX + PW, Y1 + H1 // 2, 'sp', 2)
    pg.text('q_el', PX, Y1 + H1 + 4, 410, 18, 'PV minus set value, % of span. At the edges the test aborts.', 'pv', 12)
    pg.text('q_ul', PX, Y2 + H2 + 4, 410, 18, 'Output to the valve, %', 'out', 12)
    w = PW // NCOL
    for s, y, h, c in (('e', Y1, H1, 'pv'), ('u', Y2, H2, 'out')):
        for j in range(NCOL):
            pg.rect('q%s%d' % (s, j), PX + w * j, y + h // 2, w, 2, c, bw=0, hide=True)
    return pg


def page_js(paint):
    static = [(n, p, c) for n, p, c in paint]
    return '\n'.join([
        "function ERR(e){ if(typeof __mockErr === 'function'){ __mockErr(e); } }",
        'function R(n){ return Tags(n).Read(); }',
        "function fx(v, d){ v = v === null || v === undefined ? NaN : Number(v); return isFinite(v) ? v.toFixed(d) : '--'; }",
        "function two(v){ v = Math.floor(Number(v)); return (v < 10 ? '0' : '') + v; }",
        'var Q = {};',
        "function qv(n, pr, v){ var x = n + '.' + pr; if(Q[x] !== v){ try { Screen.Items(n)[pr] = v; Q[x] = v; } catch(e){ ERR(e); } } }",
        'var ID = %s, TAG = %s, TXT = %s, PIDL = %s, UNIT = %s;' % (js_val(IDS), js_val([l['tag'] for l in LOOPS]), js_val([l['text'] for l in LOOPS]),
                                                            js_val(PID), js_val(['%' if p else 'degC' for p in PID])),
        'var WHY = %s;' % js_val(WHY), 'var WAITS = %s;' % js_val(WAITS), 'var STEPS = %s, EVT = %s, RULES = %s;' % (js_val(STEPS), js_val(EVT), js_val(RULES)),
        'var TH = [{%s}, {%s}];' % tuple(', '.join('%s: %s' % (k, pu.js_col(v[j])) for k, v in COL.items()) for j in (1, 0)),
        'var PAINT = %s;' % js_val([list(p) for p in static]),
        'var sty = -1, C = TH[0], open0 = -1;',
        "var BASE = %s, POPUP = %s;" % ('@BASE@', '@POPUP@'),
        # shown by POP() alone: were they shown with the rest, an error in between would leave the fields of all loops open
        "var OWN = /^(p_f[0-9]+_|p_(yes|no|disc|start|abort|man|auto|mol|notd|r3)$|q[eu][0-9])/;",
        # dynamic colours are written through col(), which the painter does not touch afterwards
        'function col(n, pr, key){ qv(n, pr, C[key]); }',
        "function when(t){ return Number(R(t + 'YEAR')) < 2000 ? '--' : R(t + 'YEAR') + '-' + two(R(t + 'MONTH')) + '-' + two(R(t + 'DAY')) + ' ' + two(R(t + 'HOUR')) + ':' + two(R(t + 'MINUTE')); }",
        "function tuning(k){ var T = 'T_' + ID[k - 1] + '_'; return [Number(R(T + 'HKp')), Number(R(T + 'HTi')), PIDL[k - 1] ? Number(R(T + 'HTd')) : 0]; }",
        "function outp(k){ return Number(R('T_' + ID[k - 1] + (PIDL[k - 1] ? '_Out' : '_U'))); }",
        "function modeOf(k){ if(!PIDL[k - 1]){ return R('T_' + ID[k - 1] + '_IsOn') ? 'ON' : 'OFF'; } return ['OFF', 'MANUAL', 'AUTO', 'CASCADE'][Number(R('PID_' + ID[k - 1] + '_OpMode'))] || '?'; }",
        "function modeCol(n, m){ qv(n, 'Text', m); col(n + '_b', 'BackColor', m == 'AUTO' || m == 'ON' || m == 'CASCADE' ? 'run' : 'warn'); }",
        # one line on the state of a tuner, for the plant page
        "function line(k){ var K = 'T_' + ID[k - 1] + '_Core_', s = Number(R(K + 'Step'));",
        "  if(s == 3){ return 'tuner: Relay, cycle ' + R(K + 'Cycle') + ', alike ' + R(K + 'Good') + ' of 3'; }",
        "  if(s == 1 || s == 2){ return 'tuner: ' + STEPS[s - 1]; }",
        "  if(R(K + 'Refused') > 0){ return 'not started: ' + (WHY[R(K + 'Refused')] || '?'); }",
        "  if(R(K + 'Fresh')){ return 'tuner: a proposal waits'; }",
        "  if(R(K + 'Reason') > 0){ return 'no result: ' + (WHY[R(K + 'Reason')] || '?'); }",
        "  return ''; }",
        'function PLANT(){',
        '  for(var k = 1; k <= ID.length; k++){',
        "    var b = 'l' + k + '_', T = 'T_' + ID[k - 1] + '_', u = ' ' + UNIT[k - 1], t = tuning(k), bad = R(T + (PIDL[k - 1] ? 'PvBad' : 'Bad'));",
        "    qv(b + 'pv', 'Text', fx(R(T + 'Pv'), 1) + u); col(b + 'pv', 'ForeColor', bad ? 'fault' : 'pv'); qv(b + 'sp', 'Text', fx(R(T + 'Sp'), 1) + u); qv(b + 'ou', 'Text', fx(outp(k), 1) + ' %');",
        "    modeCol(b + 'mo', modeOf(k)); qv(b + 'tu', 'Text', 'Kp ' + fx(t[0], 2) + ', Ti ' + fx(t[1], 1) + ' s'); qv(b + 'st', 'Text', line(k));",
        "    var on = !!R(T + 'Core_Running'); qv(b + 'tune', 'Visible', on); qv(b + 'tune_b', 'Visible', on);",
        '  }',
        "  for(var r = 1; r <= 8; r++){ var E = 'TuneLog_Ev' + r + '_', w = Number(R(E + 'What')), lp = Number(R(E + 'Loop')), v = w >= 1 && w <= 6;",
        "    qv('ev' + r + '_a', 'Text', v ? two(R(E + 'T_HOUR')) + ':' + two(R(E + 'T_MINUTE')) + ':' + two(R(E + 'T_SECOND')) : '');",
        "    qv('ev' + r + '_b', 'Text', v ? (TAG[lp - 1] || '?') : ''); qv('ev' + r + '_c', 'Text', v ? EVT[w] : '');",
        "    qv('ev' + r + '_d', 'Text', !v ? '' : (w == 3 || w == 4 ? (WHY[R(E + 'Code')] || '?') : (w == 1 ? '' : (w == 2 ? 'Ku ' : 'Kp ') + fx(R(E + 'Kp'), 2) + (w == 2 ? ', Tu ' : ', Ti ') + fx(R(E + 'Ti'), 1) + ' s'))); }",
        '}',
        # ---- the pop-up of loop k
        'function POP(k){',
        "  var i = ID[k - 1], pid = PIDL[k - 1], T = 'T_' + i + '_', K = T + 'Core_', u = ' ' + UNIT[k - 1], s = Number(R(K + 'Step')), run = !!R(K + 'Running');",
        "  var fresh = !!R(K + 'Fresh'), valid = !!R(K + 'Valid'), rea = Number(R(K + 'Reason')), ref = Number(R(K + 'Refused')), t = tuning(k), j;",
        "  if(run){ ref = 0; } else { s = fresh ? 4 : (s == 9 ? 9 : 0); }",
        "  qv('p_tag', 'Text', TAG[k - 1]); qv('p_txt', 'Text', TXT[k - 1]);",
        "  qv('p_pv', 'Text', fx(R(T + 'Pv'), 1) + u); col('p_pv', 'ForeColor', R(T + (pid ? 'PvBad' : 'Bad')) ? 'fault' : 'pv'); qv('p_sp', 'Text', fx(R(T + 'Sp'), 1) + u); qv('p_ou', 'Text', fx(outp(k), 1) + ' %');",
        "  var m = modeOf(k); modeCol('p_mode', m); qv('p_man', 'Visible', pid); qv('p_auto', 'Visible', pid); qv('p_mol', 'Visible', pid && m == 'MANUAL');",
        "  for(j = 1; j <= ID.length; j++){ var f = 'p_f' + j + '_', me = j == k; qv(f + 'kp', 'Visible', me); qv(f + 'ti', 'Visible', me); if(PIDL[j - 1]){ qv(f + 'td', 'Visible', me); qv(f + 'mo', 'Visible', me && m == 'MANUAL'); } }",
        "  qv('p_notd', 'Visible', !pid);",
        "  if(pid){ qv('p_info', 'Text', (R('PID_' + i + '_Dir') ? 'direct: more output, lower PV' : 'reverse: more output, higher PV') + '; output ' + fx(R('PID_' + i + '_OutLo'), 0) + ' to ' + fx(R('PID_' + i + '_OutHi'), 0) + ' %'); }",
        "  else { qv('p_info', 'Text', 'proportional band ' + fx(R(T + 'Span') / Math.max(t[0], 0.001), 1) + ' K' + (valid ? ', proposal ' + fx(R(T + 'PropB'), 1) + ' K' : '') + '; output 0 to 100 %'); }",
        "  qv('p_app', 'Text', when(K + 'TApp_'));",
        "  qv('p_start', 'Visible', !run); qv('p_abort', 'Visible', run);",
        "  for(j = 1; j <= 4; j++){ col('p_s' + j + '_b', 'BackColor', s == j ? 'accent' : 'off'); col('p_s' + j, 'ForeColor', s == j ? 'on' : 'ink'); }",
        "  qv('p_st', 'Text', s >= 1 && s <= 4 ? s + '  ' + STEPS[s - 1] + (s == 3 ? ': cycle ' + R(K + 'Cycle') + ', alike ' + R(K + 'Good') + ' of 3' : '') : (s == 9 ? 'Aborted' : 'Idle'));",
        "  qv('p_ss', 'Text', s > 0 ? fx(R(K + 'StepS'), 0) + ' s' : ''); qv('p_sw', 'Text', s >= 1 && s <= 4 ? WAITS[s].replace('#', fx(R(K + 'Lim_TSet'), 0)) : 'the tuner only proposes: nothing changes before Apply');",
        "  qv('p_pf', 'Width', Math.max(1, Math.round(576 * Math.max(0, Math.min(100, Number(R(K + 'Progress')) || 0)) / 100)));",
        "  qv('p_rt', 'Text', valid ? (fresh ? 'Result of this test, ' : 'Last result, ') + when(K + 'TRes_') : 'No result yet');",
        "  qv('p_mku', 'Text', valid ? fx(R(K + 'Ku'), 2) : '--'); qv('p_mtu', 'Text', valid ? fx(R(K + 'Tu'), 1) + ' s' : '--'); qv('p_ma', 'Text', valid ? fx(R(K + 'Amp'), 2) + ' %' : '--');",
        "  qv('p_md', 'Text', valid ? fx(R(K + 'Dz'), 1) + ' %' : '--'); qv('p_mh', 'Text', valid ? fx(R(K + 'Hz'), 2) + ' %' : '--');",
        "  var ru = Number(R(K + 'Rule')); for(j = 1; j <= 3; j++){ col('p_r' + j, 'BackColor', ru == j ? 'accent' : 'btn'); col('p_r' + j, 'ForeColor', ru == j ? 'on' : 'ink'); } var np = pid && valid && !!R(K + 'NoPid'); qv('p_r3', 'Visible', pid && !np);",
        "  qv('p_rx', 'Text', (np ? %s : RULES[ru] || '') + (valid && R(K + 'Clamp') ? '; cut to its limits' : ''));" % js_val(NOPID),
        "  var p = [R(K + 'PKp'), R(K + 'PTi'), R(K + 'PTd')], o = [R(K + 'OldKp'), R(K + 'OldTi'), R(K + 'OldTd')], ch = [R(K + 'DKp'), R(K + 'DTi')], un = !!R(K + 'CanUndo');",
        "  for(j = 0; j < 3; j++){ var d = j ? 1 : 2, no = j == 2 && !pid; qv('p_t' + j + '0', 'Text', no ? '-' : fx(t[j], d)); qv('p_t' + j + '1', 'Text', valid && !no ? fx(p[j], d) : '');",
        "    qv('p_t' + j + '2', 'Text', valid && j < 2 ? (!(t[j] > 0) ? '--' : (Number(ch[j]) > 0 ? '+' : '') + fx(ch[j], 0) + ' %') : ''); qv('p_t' + j + '3', 'Text', un && !no ? fx(o[j], d) : ''); }",
        "  col('p_apply', 'BackColor', fresh ? 'run' : 'btn'); col('p_apply', 'ForeColor', fresh ? 'dark' : 'dim'); col('p_undo', 'ForeColor', un && !run ? 'ink' : 'dim');",
        # the message field: the question, or how the last test ended
        "  var a = Screen.Items('ask'); if(a.Left != 0 && (a.Left != k || run)){ a.Left = 0; } var q = a.Left == k; qv('p_yes', 'Visible', q); qv('p_no', 'Visible', q);",
        "  qv('p_disc', 'Visible', !q && !run && fresh && !ref); qv('p_msgok', 'Visible', !q && !run && (ref > 0 || (rea > 0 && !fresh)));",
        "  var m1 = '', m2 = '';",
        "  if(q){ m1 = 'Start the test of ' + TAG[k - 1] + '?'; m2 = 'The output will step +- ' + fx(R(K + 'Lim_D0'), 0) + ' %. The PV will swing; beyond +- ' + fx(R(K + 'Lim_Guard'), 0) + ' % of its span the test ends by itself.' + (fresh ? ' The proposal that waits is lost.' : ''); }",
        "  else if(ref > 0){ m1 = 'Not started: ' + (WHY[ref] || '?'); m2 = ref == 16 ? 'It is ' + (TAG[R(K + 'Holder') - 1] || '?') + '. Loops that disturb each other are tested one after the other.' : 'Nothing was moved.'; if(fresh){ m2 += ' The result before still waits.'; } }",
        "  else if(run){ m1 = 'The test is running'; m2 = s == 3 ? 'The valve steps up and down on purpose. Abort gives the output back as it was.' : 'Nothing is moved yet.'; }",
        "  else if(fresh){ m1 = 'A proposal waits'; m2 = 'Choose a rule, compare, then Apply. The controller keeps its values until then.'; }",
        "  else if(rea > 0){ m1 = 'No result: ' + (WHY[rea] || '?'); m2 = rea == 21 ? 'The result of before does not fit any more and was taken back. Nothing was moved.' : 'The output is back at its value before the test, or with whoever took it. The tuning is untouched.'; }",
        "  qv('p_m1', 'Text', m1); qv('p_m2', 'Text', m2); col('p_m1', 'ForeColor', !q && !run && (ref > 0 || (rea > 0 && !fresh)) ? 'warn' : 'ink');",
        "  CURVE('C_' + i + '_', K);",
        '}',
        "function PT(a, b, i){ var s = i < 120 ? a : b, j = 2 * (i % 120); return s.length >= j + 2 ? (s.charCodeAt(j) - 48) * 64 + s.charCodeAt(j + 1) - 48 : NaN; }",
        'function CURVE(T, K){',
        "  var n = Math.max(0, Math.min(240, Number(R(T + 'Cnt')))), gd = Number(R(K + 'Lim_Guard')) || 10, mid = Math.round((Number(R(K + 'TrMid')) || 0) / 5) * 5, lo = Math.max(0, Math.min(50, mid - 25));",
        "  var S = {e: [String(R(T + 'E1')), String(R(T + 'E2'))], u: [String(R(T + 'U1')), String(R(T + 'U2'))]};",
        "  qv('q_e_y0', 'Text', '+' + fx(gd, gd < 10 ? 1 : 0)); qv('q_e_y1', 'Text', '0'); qv('q_e_y2', 'Text', '-' + fx(gd, gd < 10 ? 1 : 0)); qv('q_wl', 'Text', 'width ' + fx(R(K + 'Win'), 0) + ' s');",
        "  qv('q_u_y0', 'Text', fx(lo + 50, 0)); qv('q_u_y1', 'Text', fx(lo + 25, 0)); qv('q_u_y2', 'Text', fx(lo, 0));",
        "  for(var c in S){ var e = c == 'e', y0 = e ? %d : %d, h = e ? %d : %d, last = NaN;" % (Y1, Y2, H1, H2),
        "    for(var j = 0; j < %d; j++){ var hi = -1, low = 1e9, b = 'q' + c + j;" % NCOL,
        "      if(!isNaN(last)){ hi = low = last; }",
        "      for(var g = 2 * j; g < 2 * j + 2 && g < n; g++){ var v = PT(S[c][0], S[c][1], g); if(isNaN(v)){ continue; }",
        "        v = e ? (gd - (v / 40.95 - 50)) / (2 * gd) : (lo + 50 - v / 40.95) / 50; last = y0 + Math.round(Math.max(0, Math.min(1, v)) * (h - 2)); hi = Math.max(hi, last); low = Math.min(low, last); }",
        "      if(2 * j < n && hi >= 0){ qv(b, 'Top', low); qv(b, 'Height', hi - low + 2); qv(b, 'Visible', true); } else { qv(b, 'Visible', false); } } }",
        '}',
        'function UPD(){ try {',
        "  var s = Screen.Items('sty').Left == 1 ? 1 : 0; if(s != sty){ sty = s; C = TH[s]; for(var j = 0; j < PAINT.length; j++){ qv(PAINT[j][0], PAINT[j][1], C[PAINT[j][2]]); } qv('h_sty', 'Text', s ? 'Dark' : 'Light'); }",
        "  var k = Screen.Items('lsel').Left; if(!(k >= 1 && k <= ID.length)){ k = 0; }",
        # what the page itself shows and hides is left alone when the pop-up only changes its loop
        "  if((k > 0) != (open0 > 0) || open0 < 0){ for(j = 0; j < BASE.length; j++){ qv(BASE[j], 'Visible', k == 0); } for(j = 0; j < POPUP.length; j++){ qv(POPUP[j], 'Visible', k > 0 && !OWN.test(POPUP[j])); } }",
        '  open0 = k; if(k){ POP(k); } else { PLANT(); }',
        '} catch(e){ ERR(e); } }'])


# =====================================================================================================================
MOCK_IO = "('text', 'button', 'chip')"


def mock_init(scl, tags):
    init = {}
    for n, p in tags:
        t = scl.resolve(p).lower()
        init[n] = False if t == 'bool' else '0' * 240 if 'string' in t else 12.5 if 'real' in t else 0
    for l, pid in zip(LOOPS, PID):
        T = 'T_%s_' % l['id']
        init[T + 'Core_Rule'] = 1
        if pid:
            init['PID_%s_OpMode' % l['id']] = 2
        else:
            init[T + 'IsOn'] = True
    return init


def scenarios():
    S = [{'items': {'lsel': 0}, 'expect': [['p_bg', 'Visible', False], ['l1_c', 'Visible', True], ['l1_tune', 'Visible', False], ['p_f1_kp', 'Visible', False]]}]
    dark = lambda k: int(pu.js_col(COL[k][1]), 16)
    for k, (i, pid) in enumerate(zip(IDS, PID), 1):
        T, K = 'T_%s_' % i, 'T_%s_Core_' % i
        o = k % len(IDS) + 1
        S.append({'items': {'lsel': 0}, 'tags': {K + 'Running': True, K + 'Step': 3, K + 'Cycle': 2, K + 'Good': 1},
                  'expect': [['l%d_tune' % k, 'Visible', True], ['l%d_tune' % o, 'Visible', False], ['l%d_st' % k, 'Text', 'tuner: Relay, cycle 2, alike 1 of 3']]})
        S.append({'items': {'lsel': k}, 'expect': [['p_bg', 'Visible', True], ['l1_c', 'Visible', False], ['l%d_tune' % k, 'Visible', False], ['p_abort', 'Visible', True], ['p_start', 'Visible', False],
                                                  ['p_s3_b', 'BackColor', dark('accent')], ['p_f%d_kp' % k, 'Visible', True], ['p_f%d_kp' % o, 'Visible', False], ['p_r3', 'Visible', pid]],
                  'writes': {'p_abort': [[K + 'OpAbort', True]], 'p_yes': [], 'p_apply': []}})
        S.append({'items': {'lsel': k, 'ask': k}, 'tags': {K + 'Running': False, K + 'Step': 0}, 'expect': [['p_yes', 'Visible', True], ['p_disc', 'Visible', False], ['p_m1', 'Text', 'Start the test of %s?' % LOOPS[k - 1]['tag']]],
                  'writes': {'p_yes': [[K + 'OpStart', True]], 'p_no': []}})
        S.append({'items': {'lsel': k, 'ask': o}, 'expect': [['p_yes', 'Visible', False]]})
        S.append({'items': {'lsel': k, 'ask': 0}, 'tags': {K + 'Step': 4, K + 'Fresh': True, K + 'Valid': True, K + 'DKp': -59.0, K + 'CanUndo': True},
                  'expect': [['p_m1', 'Text', 'A proposal waits'], ['p_t02', 'Text', '-59 %'], ['p_disc', 'Visible', True], ['p_msgok', 'Visible', False], ['p_apply', 'BackColor', dark('run')]],
                  'writes': {'p_apply': [[K + 'OpApply', True]], 'p_undo': [[K + 'OpUndo', True]], 'p_r2': [[K + 'Rule', 2]], 'p_r3': [[K + 'Rule', 3]] if pid else [],
                             'p_disc': [[K + 'OpDiscard', True]], 'p_start': [], 'p_man': [['PID_%s_OpMode' % i, 1]] if pid else []}})
        for np in (True, False):
            S.append({'items': {'lsel': k}, 'tags': {K + 'NoPid': np}, 'expect': [['p_r3', 'Visible', pid and not np], ['p_rx', 'Text', NOPID if pid and np else RULES[1]]]})
        for v in range(1, len(WHY)):
            S.append({'items': {'lsel': k}, 'tags': {K + 'Fresh': False, K + 'Step': 9, K + 'Reason': v, K + 'Refused': 0}, 'expect': [['p_m1', 'Text', 'No result: ' + (WHY[v] or '?')]]})
        S.append({'items': {'lsel': k}, 'tags': {K + 'Reason': 0, K + 'Step': 0, K + 'Refused': 16, K + 'Holder': o}, 'expect': [['p_m1', 'Text', 'Not started: ' + WHY[16]]]})
        S.append({'items': {'lsel': k}, 'tags': {K + 'Refused': 0, K + 'Valid': False, K + 'CanUndo': False, 'C_%s_Cnt' % i: 3, 'C_%s_E1' % i: 'OooooO' + '0' * 234},
                  'expect': [['qe0', 'Visible', True], ['qe1', 'Visible', True], ['qe2', 'Visible', False]]})
    S.append({'items': {'lsel': 0, 'sty': 1}, 'expect': [['bg', 'BackColor', int(pu.js_col(COL['page'][0]), 16)], ['h_sty', 'Text', 'Dark'], ['p_bg', 'Visible', False]]})
    return S


def look(folder, items, names_vis, state, name):
    """the page as a picture (.svg) from the state the scripts left in the mock: no runtime, no panel"""
    o = ['<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="800" font-family="Arial, Helvetica, sans-serif">']
    hx = lambda v: '#%06X' % (int(v) & 0xFFFFFF)
    esc = lambda t: str(t).replace('&', '&amp;').replace('<', '&lt;')
    for it in items:
        st = state[it['name']]
        if it['kind'] == 'hidden' or not st.get('Visible', True):
            continue
        x, y, w, h = it['geo']
        y, h, w = st.get('Top', y), st.get('Height', h), st.get('Width', w)
        bc, fc = hx(st.get('BackColor', 0x808080)), hx(st.get('ForeColor', 0x808080))
        if it['kind'] == 'rect':
            o.append('<rect x="%s" y="%s" width="%s" height="%s" fill="%s" stroke="%s" stroke-width="%d"/>' % (x, y, w, h, bc, hx(st.get('BorderColor', 0)), it['name'][:2] not in ('qe', 'qu')))
        elif it['kind'] == 'circle':
            o.append('<circle cx="%s" cy="%s" r="%s" fill="%s" stroke="%s" stroke-width="2"/>' % (x + w / 2, y + h / 2, w / 2, bc, hx(st.get('BorderColor', 0))))
        elif it['kind'] == 'line':
            o.append('<line x1="%s" y1="%s" x2="%s" y2="%s" stroke="%s" stroke-width="%s"/>' % (*it['p'], hx(st.get('LineColor', 0)), 2))
        else:
            sz, txt = it['size'], st.get('Text', it.get('label', ''))
            if it['kind'] in ('button', 'io'):
                o.append('<rect x="%s" y="%s" width="%s" height="%s" rx="3" fill="%s" stroke="%s"/>' % (x, y, w, h, bc, hx(st.get('BorderColor', 0x7A8794))))
                an, tx, ty = 'middle', x + w / 2, y + h / 2 + sz * 0.36
            else:
                al = it.get('al', 'Left')
                an, tx = {'Left': ('start', x), 'Center': ('middle', x + w / 2), 'Right': ('end', x + w)}[al]
                ty = y + sz * 1.05
            # a long text wraps in its box, as the text item does
            lines, cur = [], ''
            for wd in str(txt).split(' '):
                if cur and pu.text_w(cur + ' ' + wd, sz, it.get('bold', False)) > w and h > 1.9 * sz:
                    lines.append(cur)
                    cur = wd
                else:
                    cur = (cur + ' ' + wd) if cur else wd
            for j, t in enumerate(lines + [cur]):
                o.append('<text x="%s" y="%.1f" font-size="%s" fill="%s" text-anchor="%s"%s xml:space="preserve">%s</text>'
                         % (tx, ty + j * sz * 1.25, sz, fc, an, ' font-weight="bold"' if it.get('bold') else '', esc(t)))
    o.append('</svg>')
    open(os.path.join(folder, name + '.svg'), 'w').write('\n'.join(o))


PAIR_JS = r"""
// two stations at the same time (G16), and a read or a write that fails while the pop-up opens
const vm = require('vm'); const D = JSON.parse(require('fs').readFileSync(process.argv[2], 'utf8')); const bad = [];
const ok = (c, t) => { if(!c) bad.push('pair: ' + t); }; const store = Object.assign({}, D.init); let failRead = '', failWrite = '';
const page = () => { const items = {}, timers = [];
  for(const n of D.items){ const o = {Left: 0, Name: n}; let v = true; Object.defineProperty(o, 'Visible', {get: () => v, set: (x) => { if(n === failWrite) throw new Error('write'); v = x; }}); items[n] = o; }
  const ctx = {Tags: (n) => ({Read: () => { if(!(n in store)) throw new Error('no tag ' + n); if(n === failRead) throw new Error('read'); return store[n]; }, Write: (x) => { if(!(n in store)) throw new Error('no tag ' + n); store[n] = x; }}),
    Screen: {Items: (n) => items[n]}, HMIRuntime: {Timers: {SetInterval: (f) => timers.push(f)}}, Math, Number, String, isFinite, isNaN};
  vm.createContext(ctx); vm.runInContext('(function(){\n' + D.js + '\n})()', ctx);
  return {it: items, tick: () => timers.forEach(f => f()), tap: (n) => vm.runInContext('(function(){\n' + D.taps[n] + '\n})()', ctx)}; };
const A = page(), B = page(), I = D.ids, K = (k, m) => 'T_' + I[k - 1] + '_Core_' + m;
A.it.lsel.Left = 1; B.it.lsel.Left = 4; A.tick(); B.tick();
ok(A.it.p_tag.Text === D.tag[0] && B.it.p_tag.Text === D.tag[3], 'each station its loop');
A.tap('p_start'); A.tick(); B.tick(); ok(A.it.p_yes.Visible && !B.it.p_yes.Visible, 'the question only where it was asked');
B.tap('p_yes'); ok(!store[K(4, 'OpStart')] && !store[K(1, 'OpStart')], 'no yes from the other station');
A.tap('p_yes'); ok(store[K(1, 'OpStart')] === true && !store[K(4, 'OpStart')], 'start of the loop asked for'); store[K(1, 'OpStart')] = false;
A.tap('p_yes'); ok(!store[K(1, 'OpStart')], 'one yes, one start');
store[K(1, 'Running')] = true; store[K(1, 'Step')] = 3; A.tick(); B.tick(); ok(A.it.p_abort.Visible && !B.it.p_abort.Visible, 'Abort only at the running loop');
A.tap('p_abort'); ok(store[K(1, 'OpAbort')] === true && !store[K(4, 'OpAbort')], 'Abort to its loop');
store[K(1, 'Refused')] = 17; A.tick(); ok(A.it.p_m1.Text === 'The test is running', 'a refused second start does not hide the test'); store[K(1, 'Refused')] = 0;
store[K(1, 'Running')] = false; store[K(1, 'Step')] = 0; store[K(1, 'Fresh')] = true; A.tick(); ok(A.it.p_st.Text === '4  Result', 'a result kept over a CPU start: ' + A.it.p_st.Text);
store[K(1, 'Refused')] = 16; A.tick(); ok(A.it.p_msgok.Visible && !A.it.p_disc.Visible && /still waits/.test(A.it.p_m2.Text), 'a refusal is closed, not the result');
store[K(1, 'Refused')] = 0; store[K(1, 'Fresh')] = false; store[K(1, 'Step')] = 4; store[K(1, 'Reason')] = 21; A.tick(); ok(A.it.p_st.Text === 'Idle', 'step 4 without a result: ' + A.it.p_st.Text);
A.it.lsel.Left = 0; A.tick(); ok(A.it.l1_st.Text.startsWith('no result'), 'the plant page too: ' + A.it.l1_st.Text);
const fields = (P) => D.items.filter(n => /^p_f[0-9]+_/.test(n) && P.it[n].Visible);
const C = page(); C.tick(); failRead = K(1, 'Step'); C.it.lsel.Left = 1; C.tick(); ok(fields(C).length === 0, 'a read fails: fields shown ' + fields(C)); ok(!C.it.p_yes.Visible, 'no Yes');
failRead = ''; C.tick(); ok(fields(C).every(n => n.startsWith('p_f1_')) && fields(C).length > 1, 'then the fields of the loop');
failWrite = 'p_f1_kp'; C.it.lsel.Left = 4; C.tick(); failWrite = ''; C.tick(); ok(fields(C).every(n => n.startsWith('p_f4_')), 'a write fails once: ' + fields(C));
if(bad.length){ console.log(bad.join('\n')); process.exit(1); }
"""

LOOK_JS = r"""
const vm = require('vm'); const D = JSON.parse(require('fs').readFileSync(process.argv[2], 'utf8')); const out = {};
for(const sh of D.shots){ const items = {}; for(const n in D.items) items[n] = Object.assign({}, D.items[n]);
  for(const k in sh.sel) items[k].Left = sh.sel[k];
  const timers = []; const ctx = {Tags: (n) => ({Read: () => sh.tags[n], Write: () => {}}), Screen: {Items: (n) => items[n]},
    HMIRuntime: {Timers: {SetInterval: (f) => timers.push(f)}}, Math, Number, String, isFinite, isNaN, __mockErr: (e) => { throw e; }};
  vm.createContext(ctx); vm.runInContext('(function(){\n' + D.js + '\n})()', ctx); timers.forEach(f => f()); out[sh.name] = items; }
console.log(JSON.stringify(out));
"""


def looks(folder, tags, items, js):
    """five pictures with values of the program in the offline runner"""
    for d in (os.path.join(HERE, '..', '..', 'scripts'), os.path.join(HERE, '..', '..', 'skill', 'scripts')):
        sys.path.insert(0, d)
    from sclsim import Sim
    os.makedirs(folder, exist_ok=True)
    s = Sim(SRC, dt=0.1)

    def snap(name, sel=0, ask=0, sty=0):
        v = {}
        for n, p in tags:
            x = s[p.replace('"', '')]
            v[n] = x.decode('latin1') if isinstance(x, bytes) else x if x == x else 0.0
        shots.append({'name': name, 'sel': {'lsel': sel, 'ask': ask, 'sty': sty}, 'tags': v})
    shots = []
    s.run(60)
    snap('question', 1, 1)
    s['T_B.Core.OpStart'] = True
    s.until(lambda: s['T_B.Core.Step'] == 4, 900)
    s.run(4)
    snap('result', 2)
    s['T_B.Core.OpApply'] = True
    s['T_A.Core.OpStart'] = True
    s.run(2)
    s['T_T1.Core.OpStart'] = True
    s.until(lambda: s['T_A.Core.Step'] == 3 and s['T_A.Core.Cycle'] >= 2, 900)
    s.run(4)
    s['T_T2.Core.OpStart'] = True
    s.run(4)
    snap('plant')
    snap('plant_light', sty=1)
    snap('relay', 1)
    snap('relay_light', 1, sty=1)
    s['T_T1.Core.OpStart'] = True
    s.run(4)
    snap('refused', 4)
    s['T_A.Core.OpAbort'] = True
    s.run(4)
    snap('abort', 1)
    st = {}
    for it in items:
        d = {'Visible': True}
        if it['kind'] == 'io':
            d['io'] = 1
        st[it['name']] = d
        if it.get('text') is not None and it.get('label') is not None:
            d['Text'] = it['label']
    with tempfile.TemporaryDirectory() as d:
        fj, fm = os.path.join(d, 'd.json'), os.path.join(d, 'm.js')
        json.dump({'shots': shots, 'items': st, 'js': js}, open(fj, 'w'))
        open(fm, 'w').write(LOOK_JS)
        r = subprocess.run(['node', fm, fj], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(r.stderr[-1500:])
    res = json.loads(r.stdout)
    for sh in shots:
        for it in items:
            if it['kind'] == 'io':
                res[sh['name']][it['name']]['Text'] = '%.2f' % sh['tags'][it['tag']]
        look(folder, items, None, res[sh['name']], sh['name'])
    print('pictures: %s' % ', '.join(x['name'] for x in shots))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--look')
    a = ap.parse_args()
    scl = Scl(SRC)
    dtl = {'YEAR': 'UInt', 'MONTH': 'USInt', 'DAY': 'USInt', 'HOUR': 'USInt', 'MINUTE': 'USInt', 'SECOND': 'USInt'}
    scl.types['DTL'] = dtl
    for d in list(scl.types.values()) + list(scl.fbs.values()) + [x for x in scl.dbs.values() if isinstance(x, dict)]:
        for m, t in d.items():
            if t == 'DTL':
                d[m] = '"DTL"'
    tags, problems = own_tags(), []
    for n, p in tags:
        try:
            scl.resolve(p)
        except ValueError as e:
            problems.append('tag %s: %s' % (n, e))
    if len({n for n, _ in tags}) != len(tags):
        problems.append('HMI tag names twice')
    pu.TAGSET.clear()
    pu.TAGSET.update(n for n, _ in tags)
    if problems:
        raise SystemExit('\n'.join(problems))
    p1 = page_plant()
    p2 = page_values(p1.names, p1.paint)
    p3 = page_curve(p1.names, p1.paint)
    items, taps = p1.items + p2.items + p3.items, p1.taps + p2.taps + p3.taps
    dyn = ['l%d_tune%s' % (k, s) for k in range(1, len(LOOPS) + 1) for s in ('', '_b')]
    base = [i['name'] for i in p1.items if i['group'] == 'base' and i['name'] not in dyn]
    pop = [i['name'] for i in p2.items + p3.items]
    js = page_js(p1.paint).replace('@BASE@', js_val(base + dyn)).replace('@POPUP@', js_val(pop))
    js += '\nHMIRuntime.Timers.SetInterval(UPD, 500);\nUPD();'

    pu.check_items([dict(i, kind='button') if i['kind'] == 'io' else i for i in items if i['name'] != 'bg'], 'Loops', problems, POP)
    pu.check_scripts('Loops', js, p1.names, problems, 'Loaded')
    for n, code in taps:
        pu.check_scripts('Loops', code, p1.names, problems, n)
    files = pu.build_tags_files(tags)
    # no internal tag here: the selection belongs to the page of each station
    files = [(fn, '\n'.join(x for x in t.split('\n') if pu.SEL_TAG not in x and 'station selection' not in x and '# station page follows' not in x)) for fn, t in files]
    files.append(('hmi_loops.ps1', pu.ps_file('Loops part 1: the loops and the events. Makes the screen anew: run hmi_loops2.ps1 and hmi_loops3.ps1 after it', p1)))
    files.append(('hmi_loops2.ps1', pu.ps_file('Loops part 2: the pop-up, values and tuner', p2, new=False, pre_del="$_.Name -like 'p_*'")))
    files.append(('hmi_loops3.ps1', pu.ps_file('Loops part 3: the pop-up, trend; Loaded timer, start screen, compile, save', p3, new=False, js=js, pre_del="$_.Name -like 'q*'",
                                               tail=["$hmi.RuntimeSettings.StartScreen = 'Loops'", 'TiaCompile $hdev', '$proj.Save()'])))
    io_ps = pu.bm.EXTRA_PS[:pu.bm.EXTRA_PS.index('function TrendR')]
    out = []
    for fn, t in files:
        t = t.replace('pumpstn/make_hmi.py from stations.json', 'pidtune/make_hmi.py from loops.json').replace(pu.EXTRA_PS, pu.EXTRA_PS + io_ps)
        if any(ord(c) > 126 for c in t.replace('\n', '')):
            problems.append('%s: not ASCII' % fn)
        out.append((fn, t))

    scr = {'name': 'Loops', 'items': [i['name'] for i in items], 'left': {}, 'loaded': js, 'taps': dict(taps)}
    with tempfile.TemporaryDirectory() as d:
        fj, fm = os.path.join(d, 'd.json'), os.path.join(d, 'm.js')
        json.dump({'init': mock_init(scl, tags), 'scen': {'Loops': scenarios()}, 'screens': [scr]}, open(fj, 'w'))
        open(fm, 'w').write(pu.MOCK)
        if shutil.which('node'):
            r = subprocess.run(['node', fm, fj], capture_output=True, text=True)
            problems += ['node: ' + x for x in (r.stdout + r.stderr).strip().splitlines()] if r.returncode else []
            json.dump({'init': mock_init(scl, tags), 'items': [i['name'] for i in items], 'js': js, 'taps': dict(taps), 'ids': IDS, 'tag': [l['tag'] for l in LOOPS]}, open(fj, 'w'))
            open(fm, 'w').write(PAIR_JS)
            r = subprocess.run(['node', fm, fj], capture_output=True, text=True)
            problems += (r.stdout + r.stderr).strip().splitlines()[:20] if r.returncode else []
        else:
            problems.append('node not found: scripts not checked')
    os.makedirs(OUT, exist_ok=True)
    for f in os.listdir(OUT):
        if f.startswith('hmi_') and f.endswith('.ps1'):
            os.remove(os.path.join(OUT, f))
    for fn, t in out:
        open(os.path.join(OUT, fn), 'w', newline='\n').write(t)
    print('%d tags, items %d + %d + %d, %d scenarios' % (len(tags), p1.count(), p2.count(), p3.count(), len(scenarios())))
    if a.look:
        looks(a.look, tags, items, js)
    if problems:
        print('\n'.join(problems[:60]))
        print('%d problems' % len(problems))
        sys.exit(1)
    print('checks: ok')


if __name__ == '__main__':
    main()
