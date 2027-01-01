#!/usr/bin/env python3
"""The filter, the delay and the PI controller of 10_blocks.scl, each ALONE:

    slow   a cycle of 1 ms with real time constants: filter 900 s, delays 3600 s and 20 000 s, integral time 3600 s
    write  a client's write (no number, infinity, 1E11) lands between any two statements of a call, into every Real pin,
           memory value and output: ten cycles later the output is right again, and at no time it is no number

    sample the PI beside the plain law, integral free: large error, one bad sample of the measurement, the output is as before

    sensor the whole controller in SCL: TE1 or TE2A out of range for one call, 2 s and 10 s, beside a twin without it
    start  the whole controller: the first or the second outdoor value 30 K wrong, the sensor late by 10 s, a step after 2 h beside the plain law
    trip   the motor protection of P2 for one call, 0.5 s, 0.9 s, 5 s, bouncing, beside a twin without it
    bounce the same contact bouncing for 60 s and 600 s, nowhere worse than the version of 2026-12-27, which shut the valve at every trip
    price  a trip of 0.9 s every 61 s for 1 h, each of them bridged, at several loads: above the set value, where the version of 2026-12-27 stayed below
    memory one client write into the memory of the last trip
    number the outdoor sensor gives no number for 2 h: fault, alarm, fallback value
    wild   the last value before TE1 or TE2A goes out of range is wild but inside the range
    band   a client writes the dead band of a controller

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
    s.cycle(910000)                                                          # longer than its time: before that it is a mean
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


def unit(first=None, **pins):
    """the controller in SCL with its plant; first = what the outdoor sensor reads in the first call"""
    m = pathlib.Path(tempfile.mkdtemp()) / "m.scl"
    m.write_text('DATA_BLOCK "DH"\n"DH_ST"\nBEGIN\nEND_DATA_BLOCK\nORGANIZATION_BLOCK "Main"\nBEGIN\n  "DH"();\nEND_ORGANIZATION_BLOCK\n')
    s = Sim([str(SRC), str(SRC.parent / "20_DH_ST.scl"), str(m)], 0.1)
    true = pins.get("SIM_TOUT", -5.0)
    for k, v in pins.items():
        s["DH." + k] = v
    if first is not None:
        s["DH.SIM_TOUT"] = first
        s.cycle(1)
        s["DH.SIM_TOUT"] = true
    return s


def start():
    for off in (30.0, -30.0):
        a, b = unit(-5.0), unit(-5.0 + off)
        for t, was in ((1, 0), (60, 1), (900, 60), (3600, 900)):
            a.run(t - was); b.run(t - was)
            check("first outdoor value %+g K wrong, set value off after %d s, K" % (off, t), b["DH.HEAT_SP"] - a["DH.HEAT_SP"], 0.0, 0.1)
        a, b = unit(-5.0), unit(-5.0)
        b["DH.SIM_TOUT"] = -5.0 + off
        a.cycle(1); b.cycle(1)
        b["DH.SIM_TOUT"] = -5.0
        was = 0
        for t, lim in ((1, 3.0), (10, 0.3), (60, 0.05)):
            a.run(t - was); b.run(t - was); was = t
            check("second outdoor value %+g K wrong, set value off after %d s, K" % (off, t), b["DH.HEAT_SP"] - a["DH.HEAT_SP"], 0.0, lim)
        a, b = unit(-5.0), unit(-5.0)
        a.run(7200); b.run(7200)
        b["DH.SIM_TOUT"] = -5.0 + off / 3
        y, worst = b["DH.TE2B_F"], 0.0
        for _ in range(9000):
            b.cycle(1)
            y += (-5.0 + off / 3 - y) * 0.1 / 900.0
            worst = max(worst, abs(b["DH.TE2B_F"] - y))
        check("outdoor step of %+g K after 2 h: filter beside the plain law, K" % (off / 3), worst, 0.0, 0.01)
    a, b = unit(-20.0, SIM_TOUT=-20.0), unit(200.0, SIM_TOUT=200.0)
    a.run(10); b.run(10)
    b["DH.SIM_TOUT"] = -20.0
    a.run(890); b.run(890)
    check("outdoor sensor comes 10 s late, -20 degC: set value off after 15 min, K", b["DH.HEAT_SP"] - a["DH.HEAT_SP"], 0.0, 0.3)


def trip():
    for moving in (0, 1, -1):
        for calls, lim in ((1, 1.0), (5, 2.0), (9, 4.0)):
            a, b = unit(), unit()
            for s in (a, b):
                s.run(3000)
                if moving:
                    s["DH.CRV_0"] = 41.0 + 9.0 * moving
                    s.run(5)
            b["DH.P2_TRIP"] = True
            off, seen = 0.0, True
            for i in range(3000):
                a.cycle(1); b.cycle(1)
                if i < calls:
                    seen = seen and b["DH.P2_FAULT"] and b["DH.ALARM_SUM"] and not b["DH.P2_RUN"]
                if i == calls - 1:
                    b["DH.P2_TRIP"] = False
                off = max(off, abs(a["DH.TV2"] - b["DH.TV2"]))
            n = "P2 trip for %d calls, %s: " % (calls, ("at rest", "set value rising", "set value falling")[moving])
            check(n + "TV2 off the twin, %", off, 0.0, lim)
            check(n + "pump off and alarm while it lasts", float(seen), 1.0, 0.0)
    b = unit()
    b.run(3000)
    b["DH.P2_TRIP"], shut = True, None
    for i in range(50):
        b.cycle(1)
        if i == 0:
            check("P2 trip 5 s: pump off and alarm in the first call", float(b["DH.P2_FAULT"] and b["DH.ALARM_SUM"] and not b["DH.P2_RUN"]), 1.0, 0.0)
        if shut is None and b["DH.TV2"] == 0.0:
            shut = (i + 1) * 0.1
    check("P2 trip 5 s: valve shut after, s", shut, 1.1, 0.11)
    b["DH.P2_TRIP"], back = False, None
    for i in range(12000):
        b.cycle(1)
        if back is None and abs(b["DH.TE2A"] - b["DH.HEAT_SP"]) <= 0.4 and i > 100:
            back = i * 0.1
    check("then back at the set value within 20 min", float(back is not None), 1.0, 0.0)


# on s, off s, for s, set value (0 rest, 1 rising, -1 falling), and what the version of 2026-12-27 gave: highest above, lowest below the set value, K; sum, K s
BOUNCE = (
    (0.1, 0.1, 60, 0, 0.00, 11.45, 1569),
    (0.1, 0.1, 60, 1, 0.00, 15.82, 2182),
    (0.1, 0.1, 60, -1, 4.57, 7.46, 1090),
    (0.1, 0.1, 600, 0, 0.00, 11.53, 7776),
    (0.5, 0.5, 60, 0, 0.00, 11.57, 1565),
    (0.5, 0.5, 60, 1, 0.00, 15.96, 2176),
    (0.5, 0.5, 60, -1, 4.57, 7.56, 1087),
    (0.5, 0.5, 600, 0, 0.00, 11.66, 7764),
    (0.9, 0.1, 60, 0, 0.00, 20.82, 1929),
    (0.9, 0.1, 60, 1, 0.00, 27.07, 2634),
    (0.9, 0.1, 60, -1, 4.57, 14.70, 1348),
    (0.9, 0.1, 600, 0, 0.00, 21.64, 13552),
    (0.9, 10.1, 600, 0, 0.00, 6.64, 4653),
    (0.9, 61.1, 600, 0, 0.00, 5.32, 3541),
)


def bounce():
    for on, off, secs, m, over0, under0, area0 in BOUNCE:
        s = unit()
        s["DH.SIM_TOUT"] = -5.0
        s.run(7200)
        if m:
            s["DH.CRV_0"] = 41.0 + 9.0 * m
            s.run(5)
        n, p, k1, over, under, area = round(secs * 10), round((on + off) * 10), round(on * 10), 0.0, 0.0, 0.0
        for i in range(n + 18000):
            s["DH.P2_TRIP"] = i < n and i % p < k1
            s.cycle(1)
            e = s["DH.TE2A"] - s["DH.HEAT_SP"]
            over, under, area = max(over, e), max(under, -e), area + abs(e) * 0.1
        t = "P2 bouncing %g s on, %g s off for %d s, %s: " % (on, off, secs, ("at rest", "set value rising", "set value falling")[m])
        check(t + "highest above the set value, K (before: %g)" % over0, over, 0.0, over0 + 0.35)       # half the dead band and 0.1
        check(t + "lowest below it, K (before: %g)" % under0, under, 0.0, under0 + 0.1)
        check(t + "summed up, K s (before: %g)" % area0, area, 0.0, area0 * 1.01)
    for gap, shut in ((120, 0), (30, 1)):                                    # the second short trip
        s = unit()
        s.run(7200)
        for w in (0.5, gap):
            s["DH.P2_TRIP"] = True
            s.cycle(5)
            v = s["DH.TV2"]
            s["DH.P2_TRIP"] = False
            s.run(gap)
        check("a second trip of 0.5 s, %d s after the first: valve shut" % gap, float(v == 0.0), float(shut), 0.0)


# outdoor, CRV_0, 1 = the trips begin 5 s after CRV_0 moved; the version of 2026-12-27: highest and lowest beside the set value, K; sum, K s
PRICE = ((-5, 41, 0, -0.25, -5.32, 17403), (10, 41, 0, 0.25, -2.79, 9103), (-15, 41, 0, -0.25, -6.99, 23157), (-20, 41, 0, -0.25, -7.95, 26572),
         (-5, 65, 0, -0.25, -12.28, 41863), (-5, 32, 0, 0.25, -3.22, 10482),
         (-5, 50, 1, -0.25, -7.68, 25478), (-5, 60, 1, -0.25, -12.88, 36002), (-5, 65, 1, -0.25, -16.14, 41963))


def price():
    for tout, crv, moving, hi0, lo0, area0 in PRICE:
        s = unit()
        s["DH.SIM_TOUT"] = -5.0
        s.run(7200)
        s["DH.SIM_TOUT"] = float(tout)
        s.run(7200)
        if crv != 41:
            s["DH.CRV_0"] = float(crv)
            s.run(5 if moving else 1200)
        hi, lo, area = -99.0, 99.0, 0.0
        for i in range(54000):
            s["DH.P2_TRIP"] = i < 36000 and i % 610 < 9
            s.cycle(1)
            e = s["DH.TE2A"] - s["DH.HEAT_SP"]
            hi, lo, area = max(hi, e), min(lo, e), area + abs(e) * 0.1
        t = "P2 trip of 0.9 s every 61 s for 1 h, outdoor %d, set value %s%.4g: " % (tout, "rising to " if moving else "", s["DH.HEAT_SP"])
        check(t + "highest beside the set value, K (before: %+g)" % hi0, max(hi, 0.0), 0.0, 0.6)
        check(t + "lowest, K (before: %g)" % lo0, min(lo, 0.0), 0.0, -lo0 + 0.1)
        check(t + "summed up, K s (before: %g)" % area0, area, 0.0, area0 * 1.01)


def memory():
    """one client write into the memory of the last trip: it looks old (the next short trip is bridged, once) or fresh (the valve shuts at once)"""
    if "dlyCalm" not in (SRC.parent / "20_DH_ST.scl").read_text():
        print("      memory of the last trip: this version has none, the check is left out")
        return
    old = (("dlyCalm.acc", 100.0), ("dlyCalm.acc", 9.9e6), ("dlyCalm.Outp", True), ("p2Calm", True), ("p2Brid", True))
    fresh = (("dlyCalm.acc", 0.0), ("dlyCalm.acc", -1.0), ("dlyCalm.acc", float("nan")), ("dlyCalm.Outp", False), ("p2Calm", False), ("p2Brid", False))
    worst = {"TV2": 0.0, "TE2A": 0.0, "over": 0.0, "bridged": 0, "secs": 0.0}
    for m in (0, 1, -1):
        for at in (3000, 3004, 3008, 3009):                                  # 0.9 s on, 0.1 s off: first call, middle and last call of a trip, the call without one
            for name, v in old:
                a, b = unit(), unit()
                for s in (a, b):
                    s["DH.SIM_TOUT"] = -5.0
                    s.run(7200)
                    if m:
                        s["DH.CRV_0"] = 41.0 + 9.0 * m
                        s.run(5)
                trips, n = set(), 0
                for i in range(12000):
                    if i == at:
                        b["DH." + name] = v
                    for s in (a, b):
                        s["DH.P2_TRIP"] = i < 6000 and i % 10 < 9
                        s.cycle(1)
                    if i >= 20 and b["DH.P2_TRIP"] and b["DH.en2"]:          # the loop goes on in a trip
                        trips.add(i // 10)
                        n += 1
                    if i >= at:
                        worst["TV2"] = max(worst["TV2"], abs(a["DH.TV2"] - b["DH.TV2"]))
                        worst["TE2A"] = max(worst["TE2A"], abs(a["DH.TE2A"] - b["DH.TE2A"]))
                        if not m:
                            worst["over"] = max(worst["over"], b["DH.TE2A"] - b["DH.HEAT_SP"])
                worst["bridged"], worst["secs"] = max(worst["bridged"], len(trips)), max(worst["secs"], n * 0.1)
    t = "one write into the memory of the last trip, bounce 0.9 / 0.1 s, "
    check(t + "looks old: trips bridged at most", float(worst["bridged"]), 0.0, 1.0)
    check(t + "looks old: the loop goes on in a trip for at most, s", worst["secs"], 0.0, 0.95)
    check(t + "looks old: TE2A off the twin without the write, K", worst["TE2A"], 0.0, 1.5)
    check(t + "looks old: highest above the set value, K", worst["over"], 0.0, 0.35)
    print("      largest difference of TV2 beside the twin: %.1f %%" % worst["TV2"])
    for name, v, lim in (("dlyCalm.acc", 100.0, 0.1), ("p2Brid", True, 0.1)):    # the first minute of the bounce, where the loop is still near its set value
        tv, te, more, most = 0.0, 0.0, 0.0, 0
        for at in range(0, 600, 7):
            a, b = unit(), unit()
            for s in (a, b):
                s.run(7200)
            trips, ha, hb = set(), -99.0, -99.0
            for i in range(3600):
                if i == at:
                    b["DH." + name] = v
                for s in (a, b):
                    s["DH.P2_TRIP"] = i < 600 and i % 10 < 9
                    s.cycle(1)
                if i >= 10 and b["DH.P2_TRIP"] and b["DH.en2"]:
                    trips.add(i // 10)
                tv, te = max(tv, abs(a["DH.TV2"] - b["DH.TV2"])), max(te, abs(a["DH.TE2A"] - b["DH.TE2A"]))
                ha, hb = max(ha, a["DH.TE2A"] - a["DH.HEAT_SP"]), max(hb, b["DH.TE2A"] - b["DH.HEAT_SP"])
            more, most = max(more, hb - ha), max(most, len(trips))
        t = "one write %s = %g at 86 moments of the first minute, bounce 0.9 / 0.1 s: " % (name, v)
        check(t + "trips bridged at most", float(most), 0.0, 1.0)
        check(t + "TE2A off the twin without the write, K", te, 0.0, lim)
        check(t + "higher above the set value than the twin, K", max(more, 0.0), 0.0, 0.01)
        print("      largest difference of TV2 beside the twin: %.1f %%" % tv)
    for name, v in fresh:                                                    # written in a call without a trip; the trip comes in the call after the next one
        s = unit()
        s.run(7200)
        s["DH." + name] = v
        s.cycle(1)
        got = []
        for _ in range(2):
            s["DH.P2_TRIP"] = True
            s.cycle(1)
            got.append(s["DH.TV2"] == 0.0)
            s["DH.P2_TRIP"] = False
            s.run(300)
        t = "one write %s = %g at rest: " % (name, v)
        check(t + "the next trip shuts the valve at once", float(got[0]), float(name == "dlyCalm.acc"), 0.0)      # the others are worked out again before the trip
        check(t + "the trip 300 s later is bridged", float(not got[1]), 1.0, 0.0)


def number():
    a, b = unit(SIM_TOUT=-20.0), unit(SIM_TOUT=-20.0)
    a.run(7200); b.run(7200)
    b["DH.SIM_TOUT"] = math.nan
    b.cycle(1)
    check("outdoor sensor no number: fault and alarm in the first call", float(b["DH.TE2B_FAULT"] and b["DH.ALARM_SUM"]), 1.0, 0.0)
    b.run(7200)
    check("2 h later: filter at the fallback value 0", b["DH.TE2B_F"], 0.0, 0.1)
    b["DH.SIM_TOUT"] = -20.0
    b.cycle(1)
    check("number back: fault gone in the first good call", float(b["DH.TE2B_FAULT"]), 0.0, 0.0)
    check("number back: no alarm at all, the supply temperature is a number", float(b["DH.ALARM_SUM"] or b["DH.TE2A"] != b["DH.TE2A"]), 0.0, 0.0)


def wild():
    for te, tv, k, sid in (("TE1", "TV1", "s1", 1), ("TE2A", "TV2", "s2", 2)):
        for off in (40.0, -30.0):
            a, b = unit(), unit()
            a.run(3000); b.run(3000)
            good = b["DH.plant." + k]
            b["DH.plant." + k] = good + off                                  # one value: the plant's own memory is put right again
            a.cycle(1); b.cycle(1)
            b["DH.plant." + k] = good
            b["DH.plant.bad%d" % sid] = 4.0
            worst = 0.0
            for i in range(600):
                a.cycle(1); b.cycle(1)
                worst = max(worst, abs(a["DH." + tv] - b["DH." + tv]))
            check("%s %+g K wild, then out of range for 4 s: %s off the twin from the second call on, %%" % (te, off, tv), worst, 0.0, 3.0)


def band():
    s = unit()
    s.run(3000)
    s["DH.pi1.Dband"], s["DH.pi2.Dband"] = 1000.0, 1000.0
    s.cycle(1)
    check("dead band written by a client, 1000 K: in the next call, K", max(s["DH.pi1.Dband"], s["DH.pi2.Dband"]), 0.5, 0.0)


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


for f in (slow, write, sensor, time_none, sample) + ((start, trip, bounce, price, memory, number, wild, band) if NEW else ()):
    f()
print("OFFLINE, no CPU:", "all pass" if not bad else "%d fail" % bad)
sys.exit(bool(bad))
