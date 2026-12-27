#!/usr/bin/env python3
"""The filter, the delay and the PI controller of 10_blocks.scl, each ALONE:

    slow   a cycle of 1 ms with real time constants: filter 900 s, delays 3600 s and 20 000 s, integral time 3600 s
    write  a client's write (no number, infinity, 1E11) lands between any two statements of a call, into every Real pin,
           memory value and output: ten cycles later the output is right again, and at no time it is no number

    sample the PI beside the plain law, integral free: large error, one bad sample of the measurement, the output is as before

    sensor the whole controller in SCL: TE1 or TE2A out of range for one call, 2 s and 10 s, beside a twin without it

    python3 test_lessons.py [folder with 10_blocks.scl]

OFFLINE (the skill's scripts/sclsim.py), not a CPU."""
import math, pathlib, sys, tempfile
HERE = pathlib.Path(__file__).resolve().parent
for _d in HERE.parents:                                                      # the skill's scripts folder
    for _e in (_d / "scripts", _d / "skill" / "scripts"):
        if (_e / "sclsim.py").exists():
            sys.path.insert(0, str(_e))
from sclsim import Sim                                                       # noqa: E402

SRC = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else HERE / "src") / "10_blocks.scl"
NEW = '"FB_Filter"' in SRC.read_text()                                       # two versions of the example, two sets of names
N = ({"F": ("FB_Filter", "Xin", "Tc", "Yout"), "D": ("FB_Delay", "Sig", "Secs", "Outp"),
      "P": ("FB_PI", "PV", "SP", "Enable", "Pband", "Tint", "Dband", "OUT")} if NEW else
     {"F": ("FB_LAG1", "X", "TAU", "Y"), "D": ("FB_DELAY", "X", "DELAY", "Q"),
      "P": ("FB_PI", "PV", "SP", "ENABLE", "PBAND", "TI", "DZ", "Y")})
bad = 0


def rig(k, dt, mid=False, **pins):
    d = pathlib.Path(tempfile.mkdtemp())
    (d / "rig.scl").write_text('DATA_BLOCK "D"\n{ S7_Optimized_Access := \'TRUE\' }\n"%s"\nBEGIN\nEND_DATA_BLOCK\n'
                               'ORGANIZATION_BLOCK "Main"\n{ S7_Optimized_Access := \'TRUE\' }\nBEGIN\n   "D"();\nEND_ORGANIZATION_BLOCK\n' % N[k][0])
    s = Sim([str(SRC), str(d / "rig.scl")], dt, midwrite=mid)
    for i, v in pins.items():
        s["D." + N[k][int(i[1:])]] = v
    if not NEW:
        s["D.TS"] = dt
    return s


def check(what, got, want, tol):
    global bad
    ok = got is not None and math.isfinite(got) and abs(got - want) <= tol
    bad += not ok
    print("%s  %s: %s, wanted %g +- %g" % ("PASS" if ok else "FAIL", what, "never" if got is None else "%.5g" % got, want, tol))


def slow():
    s = rig("F", 0.001, _1=40.0, _2=900.0)
    s.cycle(10)
    s["D." + N["F"][1]] = 50.0
    s.cycle(900000)
    check("filter 900 s at 1 ms, 40 to 50, after 900 s", s["D." + N["F"][3]], 50 - 10 / math.e, 0.02)
    for t in (3600, 20000):
        s, n = rig("D", 0.001, _1=True, _2=float(t)), 0
        while not s["D." + N["D"][3]] and n < 1.1 * t:
            s.cycle(1000)
            n += 1
        check("delay %d s at 1 ms, comes after" % t, n if n < 1.1 * t else None, t, 2)
    s = rig("P", 0.001, _1=40.0, _2=50.0, _3=True, _4=40.0, _5=3600.0, _6=0.0)
    s.cycle(3600000)
    check("PI, integral time 3600 s at 1 ms, output after 3600 s", s["D." + N["P"][7]], 50.0, 0.1)


def write():
    global bad
    for k, pins, o in (("F", {"_1": 40.0, "_2": 900.0}, 3), ("D", {"_1": True, "_2": 1.0e6}, 3),
                       ("P", {"_1": 49.0, "_2": 50.0, "_3": True, "_4": 40.0, "_5": 1.0e6, "_6": 0.0}, 7)):
        s, out = rig(k, 0.1, True, **pins), "D." + N[k][o]
        s.cycle(50)
        ref, n, wrong = s[out], 0, {}
        steps = s.cycle_write(None, 0, -1)
        real = [p for p, a, t, r in s.leaves("D") if t in ("REAL", "LREAL")]
        base = {p: s[p] for p, a, t, r in s.leaves("D")}
        pin = {"D." + x for x in N[k][1:o]} | {"D.TS"}
        for p in real:
            for x in (math.nan, math.inf, 1.0e11, -1.0e11):
                for at in range(steps):
                    for q, v in base.items():
                        s[q] = v
                    s.cycle_write(p, x, at)
                    fin = p == out or math.isfinite(s[out])
                    if p in pin:
                        s[p] = base[p]                       # the client puts the pin right again
                    s.cycle(10)
                    n += 1
                    if not fin or not math.isfinite(s[out]) or abs(s[out] - ref) > 0.5 or any(not math.isfinite(s[q]) for q in real if q not in pin):
                        wrong[p] = wrong.get(p, 0) + 1
        bad += bool(wrong)
        print("%s  %s: %d writes between the %d statements of a cycle, wrong afterwards: %s" % ("FAIL" if wrong else "PASS", N[k][0], n, steps, wrong or "none"))


def time_none():
    """the time constant / integral time is no number for one call: nothing jumps"""
    s = rig("F", 0.1, _1=40.0, _2=900.0)
    s.cycle(10)
    s["D." + N["F"][1]], s["D." + N["F"][2]] = 90.0, math.nan
    s.cycle(1)
    check("filter, its time no number for one call, input 40 to 90", s["D." + N["F"][3]], 40.0, 0.1)
    s = rig("P", 0.1, _1=49.0, _2=50.0, _3=True, _4=40.0, _5=60.0, _6=0.0)
    s.cycle(600)
    ref = s["D." + N["P"][7]]
    s["D." + N["P"][5]] = math.nan
    s.cycle(1)
    check("PI, integral time no number for one call, output", s["D." + N["P"][7]], ref, 0.1)



def sample():
    """gain 2.5 %/K, integral 60 % when the measurement jumps for one call"""
    for e0 in (5.0, -5.0):
        for off in (60.0, -60.0):
            s = rig("P", 0.1, _1=48.0, _2=50.0, _3=True, _4=40.0, _5=60.0, _6=0.0)
            while s["D." + N["P"][7]] < 65.0:
                s.cycle(1)
            integ = s["D." + N["P"][7]] - 5.0
            for e in [e0] * 10 + [e0 + off] + [e0] * 50:
                s["D." + N["P"][1]] = 50.0 - e
                s.cycle(1)
                if not (2.5 * e + integ >= 100 and e > 0 or 2.5 * e + integ <= 0 and e < 0):
                    integ += 2.5 * 0.1 / 60.0 * e
            check("PI, error %g, one sample %g off, output beside the plain law" % (e0, off), s["D." + N["P"][7]], min(100.0, max(0.0, 2.5 * e0 + integ)), 0.3)


def sensor():
    m = pathlib.Path(tempfile.mkdtemp()) / "m.scl"
    m.write_text('DATA_BLOCK "DH"\n"DH_ST"\nBEGIN\nEND_DATA_BLOCK\nORGANIZATION_BLOCK "Main"\nBEGIN\n  "DH"();\nEND_ORGANIZATION_BLOCK\n')
    for k, te, tv in ((1, "TE1", "TV1"), (2, "TE2A", "TV2")):
        for moving in (False, True):
            for secs in (0.0001, 2.0, 10.0):
                a, b = (Sim([str(SRC), str(SRC.parent / "20_DH_ST.scl"), str(m)], 0.1) for _ in range(2))
                for s in (a, b):
                    s.run(3000)
                    if moving:                                               # the loop is at work when it happens
                        s["DH.SIM_TAP"], s["DH.CRV_0"] = 0.2, 50.0
                        s.run(5)
                b["DH.plant.bad%d" % k] = secs
                off, fault = 0.0, False
                for _ in range(1200):
                    a.cycle(1)
                    b.cycle(1)
                    off, fault = max(off, abs(a["DH." + tv] - b["DH." + tv])), fault or b["DH.%s_FAULT" % te]
                n = "%s out of range for %s, %s: " % (te, "one call" if secs < 1 else "%g s" % secs, "loop moving" if moving else "at rest")
                if secs < 5:
                    check(n + "%s off the twin, %%" % tv, off, 0.0, 6.0 if moving and secs > 1 else 1.0)
                check(n + "fault", float(fault), float(secs > 5), 0.0)


slow()
write()
sensor()
time_none()
sample()
print("OFFLINE, no CPU:", "all pass" if not bad else "%d fail" % bad)
sys.exit(bool(bad))
