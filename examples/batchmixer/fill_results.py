#!/usr/bin/env python3
"""fill_results.py: rewrite the test table of README.md (between <!-- tests:begin --> and <!-- tests:end -->) from
results/results-<n>-<name>.txt, the files the tests wrote, so the README quotes the last run and nothing else.

Result file format (test.ps1 BmSave): line 1 `test <n> <name>`, `stimulus: ...`, `started: <date>T<time> (plant
clock ...)`, an optional `build: ...` line, then `PASS ...` / `FAIL ...` lines (and indented notes), last
`verdict: ...`. One row per test 1..23: what, verdict, checks passed / total, the one or two most
telling numbers (the first FAIL line if any, else the PASS lines with the most measured numbers, shortened), and the
run (the `build:` line if the file has one, else the start time). A missing file gives "not run".

    python3 fill_results.py          # prints the rows it changed
"""
import glob
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, 'results')
README = os.path.join(HERE, 'README.md')
BEGIN, END = '<!-- tests:begin -->', '<!-- tests:end -->'
CUT = 95                       # characters per quoted check

# what each test proves, in short
WHAT = {
    1: 'Dose 300 kg A: in +-1.5 kg, COMPLETE within 150 s, no alarm',
    2: 'Three doses of 300 kg A from in-flight 0: error falls, learned 0.4..1.0 kg',
    3: 'HOLD in coarse feed, 60 s, RESTART: valves shut, final in tolerance, hold recorded',
    4: 'ABORT in coarse feed: safe within 1 s, START refused until ACK + RESET',
    5: 'Coarse valve A stuck closed / partly blocked / stuck at 30 %',
    6: 'Tank A emptied mid-dose; START with too little stock refused',
    7: 'Load-cell jump +50 kg in fine feed: weighing fault, never COMPLETE',
    8: 'DOSE_B 250 kg within 180 s, DOSE_C 5 kg within 60 s',
    9: 'TEMP 25 -> 75 degC at 1 K/min, soak 10 min, disturbance pauses the soak',
    10: 'HOLD in the soak at minute 4, 2 min, RESTART: soak ends 6 min later',
    11: 'AGITATE limits 150 / 130 kg; agitator trip during TEMP',
    12: 'Heating stuck open: alarm SP + 5 K, trip 95 degC, cooling after',
    13: 'Full batch BASE-SYRUP 800 kg',
    14: 'Full batch LIGHT-BLEND 600 kg',
    15: 'Full batch COOKED-MIX 700 kg',
    16: 'BASE-SYRUP at 500 kg: scaled targets, in tolerance',
    17: 'Power loss mid-dose and mid-soak: HELD, data kept, RESTART completes',
    18: 'Report sums: doses = totals = raw tank drop; vessel = sum of doses',
    19: 'Outlet open (auto and manual) during dosing refused and logged',
    20: 'Heating and cooling never together (tests 9..15 and a manual try)',
    21: 'CIP sets clean; START refused when not clean and after expiry',
    22: 'CIP refused with 20 kg; TRANSFER refused during and after a broken off CIP',
    23: 'ABORT mid-batch: safe, record closed "aborted" with the reason',
}

NUM = re.compile(r'-?\d+\.\d+|\d{2,}')


def short(t):
    t = t.replace('|', '/').strip()
    if len(t) <= CUT:
        return t
    cut = t[:CUT].rsplit(' ', 1)[0]
    return cut.rstrip(',;:(') + ' ...'


def parse(path):
    lines = open(path, encoding='utf-8-sig').read().splitlines()
    r = {'pass': [], 'fail': [], 'run': '', 'build': ''}
    for ln in lines:
        if ln.startswith('PASS '):
            r['pass'].append(ln[5:])
        elif ln.startswith('FAIL '):
            r['fail'].append(ln[5:])
        elif ln.startswith('started:'):
            m = re.search(r'(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2})', ln)
            r['run'] = '%s %s' % m.groups() if m else ln[8:].strip()
        elif ln.startswith('build:'):
            r['build'] = ln[6:].strip()
    return r


def telling(r):
    if r['fail']:
        out = ['FAIL: ' + short(r['fail'][0])]
        if len(r['fail']) > 1:
            out.append('FAIL: ' + short(r['fail'][1]))
        return out
    ranked = sorted(range(len(r['pass'])), key=lambda i: -len(NUM.findall(r['pass'][i])))[:2]
    return [short(r['pass'][i]) for i in sorted(ranked)]


def row(n):
    files = sorted(glob.glob(os.path.join(RES, 'results-%d-*.txt' % n)), key=os.path.getmtime)
    if not files:
        return '| %d | %s | not run | | | |' % (n, WHAT[n])
    r = parse(files[-1])
    np, nf = len(r['pass']), len(r['fail'])
    verdict = 'PASS' if nf == 0 and np > 0 else 'FAIL'
    return '| %d | %s | %s | %d / %d | %s | %s |' % (n, WHAT[n], verdict, np, np + nf, '<br>'.join(telling(r)),
                                                   r['build'] or r['run'])


def main():
    text = open(README, encoding='utf-8').read()
    if BEGIN not in text or END not in text:
        sys.exit('README.md has no %s ... %s block' % (BEGIN, END))
    head, rest = text.split(BEGIN, 1)
    old, tail = rest.split(END, 1)
    rows = ['| n | What | Verdict | Checks | Telling numbers (from the result file) | Run |',
            '|---|---|---|---|---|---|'] + [row(n) for n in range(1, 24)]
    block = '\n' + '\n'.join(rows) + '\n'
    changed = [r for r in rows[2:] if r not in old]
    open(README, 'w', encoding='utf-8').write(head + BEGIN + block + END + tail)
    print('rows changed: %d' % len(changed))
    for r in changed:
        print('  ' + r[:120])


if __name__ == '__main__':
    main()
