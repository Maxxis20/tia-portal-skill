#!/usr/bin/env python3
"""fill_results.py: rewrite the test table of README.md (between <!-- results:start --> and <!-- results:end -->)
from results/<id>.txt, the files test.ps1 wrote (PsSave), so the README quotes the last run and nothing else.

Result file format: line 1 `test <id> <name>`, `stimulus: ...`, `started: <date>T<time>`, `model time: ...`,
`warp: ...`, then `PASS ...` / `FAIL ...` lines (and indented notes), last `verdict: ...`. One row per test of the
task (P1..P3, S1..S11, N1..N3): what the task asks, verdict, checks passed / total, the one or two most telling
lines (the first FAIL lines if any, else the PASS lines with the most measured numbers, shortened), the model time
span and the run. A missing file gives "not run".

    python3 fill_results.py          # prints the rows it changed
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, 'results')
README = os.path.join(HERE, 'README.md')
BEGIN, END = '<!-- results:start -->', '<!-- results:end -->'
CUT = 110                      # characters per quoted check

# the test table of the task (PROMPT.md, full prompt): stimulus -> pass condition
TESTS = [
    ('P1', 'One pump, dry-weather inflow: starts 1.20 +- 0.02 m, stops 0.60 +- 0.02 m, speed never below n_min'),
    ('P2', 'Rag r = 1.0 sticky: 3 anti-ragging cycles in 30 min, then "blocked", next pump within 30 s'),
    ('P3', 'Thermal trip: stop at once, lockout after the 3rd in 24 h; seal leak: warning only'),
    ('S1', 'Inflow 38 l/s: duty 1.20, assist 1.50 (10 s stagger), never three pumps'),
    ('S2', '12 cycles: duty 1-2-3-1..; hours mode picks the lowest hours; faulted pump skipped'),
    ('S3', 'Start limit 1/h: 4th station start withheld until 2.10 m'),
    ('S4', 'Transmitter 3.0 mA, later frozen at 1.0 m: fault in 10 s / by the high float; 2 h in 0.30..2.40 m'),
    ('S5', 'Storm: storm mode; overflow start / end within 60 s, volume within 20 % of the model'),
    ('S6', '4 h dry weather: inflow estimate within 10 % or 0.5 l/s; daily totals at midnight'),
    ('S7', 'Rag r = 0.4 on Pump02 after its baseline: capacity warning within 10 starts, no anti-ragging'),
    ('S8', 'Mains failure at 1.0 m, back after 20 min: stop; max 1 on generator after 60 s; staggered restart'),
    ('S9', '03:00: pump-down to 0.35 +- 0.03 m or stop on current, within 180 s'),
    ('S10', '7 days at x60: VSD flush every 6 h of low-speed running; kWh/m3 0.08..0.14'),
    ('S11', 'High float with the transmitter at 1.0 m: float backup starts a pump, contradiction alarm'),
    ('N1', 'Link of Station 1 cut 30 min: same levels, stale + alarm within 180 s plus one call, back within 60 s'),
    ('N2', 'Station 2 forced to 2.20 m: Station 1 holds (start 1.80) within 60 s, normal past its own 2.10'),
    ('N3', 'Storm at 02:00 on Station 1, one day: Stations 2 and 3 never overflow; each balances within 5 %'),
]

NUM = re.compile(r'-?\d+\.\d+|\d{2,}')


def short(t):
    t = t.replace('|', '/').strip()
    if len(t) <= CUT:
        return t
    cut = t[:CUT].rsplit(' ', 1)[0]
    return cut.rstrip(',;:(') + ' ...'


def parse(path):
    lines = open(path, encoding='utf-8-sig').read().splitlines()
    r = {'pass': [], 'fail': [], 'run': '', 'span': '', 'warp': ''}
    for ln in lines:
        if ln.startswith('PASS '):
            r['pass'].append(ln[5:])
        elif ln.startswith('FAIL '):
            r['fail'].append(ln[5:])
        elif ln.startswith('started:'):
            m = re.search(r'(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2})', ln)
            r['run'] = '%s %s' % m.groups() if m else ln[8:].strip()
        elif ln.startswith('model time:'):
            m = re.search(r'=\s*([\d.]+)\s*h', ln)
            r['span'] = (m.group(1) + ' h') if m else ''
        elif ln.startswith('warp:'):
            m = re.search(r'warp:\s*([^m]+?)\s*model', ln)
            r['warp'] = m.group(1).strip() if m else ''
    return r


def telling(r):
    if r['fail']:
        return ['FAIL: ' + short(t) for t in r['fail'][:2]]
    ranked = sorted(range(len(r['pass'])), key=lambda i: -len(NUM.findall(r['pass'][i])))[:2]
    return [short(r['pass'][i]) for i in sorted(ranked)]


def row(tid, what):
    path = os.path.join(RES, tid + '.txt')
    if not os.path.exists(path):
        return '| %s | %s | not run | | | | |' % (tid, what)
    r = parse(path)
    np_, nf = len(r['pass']), len(r['fail'])
    verdict = 'PASS' if nf == 0 and np_ > 0 else 'FAIL'
    model = r['span'] + (' (Warp %s)' % r['warp'] if r['warp'] else '')
    return '| %s | %s | %s | %d / %d | %s | %s | %s |' % (tid, what, verdict, np_, np_ + nf, '<br>'.join(telling(r)),
                                                        model, r['run'])


STUB = """# Wastewater pumping stations on TIA Portal

Three stations in a chain (the task: PROMPT.md): contract in DESIGN.md, sources in src/, stations in
stations.json, tests in test.ps1 (results/*.txt, table below by `python3 fill_results.py`).

## Test results

%s
%s
""" % (BEGIN, END)


def main():
    if not os.path.exists(README):
        open(README, 'w', encoding='utf-8').write(STUB)
        print('README.md created (stub with the results markers)')
    text = open(README, encoding='utf-8').read()
    if BEGIN not in text or END not in text:
        sys.exit('README.md has no %s ... %s block' % (BEGIN, END))
    head, rest = text.split(BEGIN, 1)
    old, tail = rest.split(END, 1)
    rows = ['| Test | Stimulus: pass (task) | Verdict | Checks | Telling lines (from the result file) | Model time | Run |',
            '|---|---|---|---|---|---|---|'] + [row(t, w) for t, w in TESTS]
    block = '\n' + '\n'.join(rows) + '\n'
    changed = [r for r in rows[2:] if r not in old]
    open(README, 'w', encoding='utf-8').write(head + BEGIN + block + END + tail)
    print('rows changed: %d' % len(changed))
    for r in changed:
        print('  ' + r[:120])


if __name__ == '__main__':
    main()
