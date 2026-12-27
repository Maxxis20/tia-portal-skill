#!/usr/bin/env python3
"""Tests A4c and A4d of the device library, each block ALONE (no program around it that puts numbers right): NaN,
infinity and 3E38 into every Real pin and every Real memory of a block, one after the other, then a restart.

    python3 lib_numbers.py            # all blocks that have a rig here
    python3 lib_numbers.py --tags     # the Real and LReal tags of the bench devices, for test_bad.ps1 (bad_tags.txt)

OFFLINE (the skill's scripts/sclsim.py), not a CPU."""
import math, pathlib, sys, tempfile
from concurrent.futures import ProcessPoolExecutor
HERE = pathlib.Path(__file__).resolve().parent
for _d in (HERE.parents[1] / "scripts", HERE.parents[1] / "skill" / "scripts"):      # the skill's scripts folder
    sys.path.insert(0, str(_d))
from sclsim import Sim, SclTrap                                              # noqa: E402

BAD = [math.nan, math.inf, -math.inf, 3e38]
SRC = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1] != "--tags" else HERE / "src"          # an older copy: its folder


def rig(block, call, extra=""):
    d = pathlib.Path(tempfile.mkdtemp())
    (d / "rig.scl").write_text('DATA_BLOCK "D"\n{ S7_Optimized_Access := \'TRUE\' }\n"%s"\nBEGIN\nEND_DATA_BLOCK\n%s'
                               'ORGANIZATION_BLOCK "Main"\n{ S7_Optimized_Access := \'TRUE\' }\nBEGIN\n   %s\nEND_ORGANIZATION_BLOCK\n' % (block, extra, call))
    files = [f for f in (SRC / "08_LibFix.scl",) if f.exists()] + [next(SRC.glob("*_%s.scl" % block))]
    return Sim([str(f) for f in files] + [str(d / "rig.scl")], 0.1)


def reals(s):
    """(input pins, everything else) of D that is Real or LReal, RUNTIME's own memory last"""
    st = s.pr.types[s.pr.dbs["D"]["t"][1]]
    pins, mem = [], []
    for n, a, t, r in s.leaves():
        if t in ("REAL", "LREAL"):
            m = n.split(".", 1)[1]
            f = {k.upper(): x for k, x in st.f.items()}[m.split("[")[0].split(".")[0].upper()]
            (pins if f["sec"] == "VAR_INPUT" else mem).append(n)
    return pins, mem


def close(a, b, tol):
    return math.isfinite(a) and abs(a - b) <= tol


def pid():
    """LibPid in Auto on a steady PV: the output may not move by more than 0.5 %"""
    out, s = [], rig("LibPid", '"D"();')
    signals = {"D.Pv", "D.TrkVal", "D.SpExt"}
    base = {"D.OpMode": 2, "D.Pv": 52.0, "D.OpSp": 50.0, "D.Ti": 1.0e6, "D.Td": 10.0, "D.SpRate": 5.0}
    for k, v in base.items():
        s[k] = v
    s.run(120)
    u0 = s["D.Out"]
    pins, mem = reals(s)
    for n in pins + mem:
        for x in BAD:
            old = s[n]
            s[n] = x
            s.cycle(1)
            if n in signals:
                ok = n != "D.Pv" or (s["D.Forced"] and s["D.Out"] == s["D.SafeOut"])
                s[n] = old
                s.cycle(2)
                s["D.TrkOn"], s["D.TrkVal"] = True, u0             # back to the old point without the PV's bump
                s.cycle(1)
                s["D.TrkOn"], s["D.TrkVal"] = False, 0.0
                s.cycle(1)
            else:
                ok = close(s["D.Out"], u0, 0.5) and (n not in pins or (close(s[n], old, 1e-3) and s["D.ParLim"]))
            left = [m for m in s.nonfinite() if m != "D.mem"]
            s.cycle(5)
            if not ok or left or not close(s["D.Out"], u0, 0.5) or s.nonfinite():
                out.append((n, x, round(s["D.Out"], 3), left[:3]))
                s[n] = old
                for m in s.nonfinite():
                    s[m] = 0.0
                s["D.TrkOn"], s["D.TrkVal"] = True, u0
                s.cycle(2)
                s["D.TrkOn"], s["D.TrkVal"] = False, 0.0
                s.cycle(2)
    for n in ("D.rPar[2]", "D.Kp"):                                # spoiled at the moment of the restart
        s[n] = math.nan
    s.restart()
    s["D.Pv"] = 52.0
    s.cycle(20)
    if s.nonfinite() or s["D.OpMode"] != 2 or not 0 <= s["D.Out"] <= 100:
        out.append(("restart", s.nonfinite()[:4]))
    return len(pins) + len(mem), out


def alone(block, bases, watch, signals, steady=40):
    """one block by itself in each of the given states. watch: outputs with the tolerance they must keep (Bools: 0).
    signals: {pin: check of the outputs while it is no number}"""
    out, count, one_rig = [], 0, rig(block, '"D"();')
    for name, base, act in bases:
        if len(out) > 12:
            break                                       # enough to see that the block is not guarded
        def fresh():
            s = one_rig
            s.lib.sim_init()
            for k, v in base.items():
                s["D." + k] = v
            s.cycle(steady)
            if act:
                act(s)
            return s
        s = fresh()
        pins, mem = reals(s)
        for n in pins + mem if len(out) <= 12 else []:
            for x in BAD:
                count += 1
                want = {w: s["D." + w] for w in watch}
                old = s[n]
                s[n] = x
                s.cycle(1)
                m = n.split(".", 1)[1]
                why = []
                if m in signals:
                    why += [] if signals[m](s) and s.nonfinite() in ([], [n]) else ["the signal does not show"]
                    s[n] = old
                    s = fresh()
                    continue
                if n in pins and not (close(s[n], old, 1e-3) and s["D.ParLim"]):
                    why.append("pin %s, ParLim %s" % (s[n], s["D.ParLim"]))
                for k in (1, 8):
                    why += ["%s %s, was %s" % (w, s["D." + w], want[w]) for w, tol in watch.items() if not close(float(s["D." + w]), float(want[w]), tol)]
                    why += ["left " + q for q in s.nonfinite() if q != "D.mem" or k > 1][:3]
                    s.cycle(k)
                if why:
                    out.append((name, n, x, why[:3]))
                    s = fresh()
        for n in [q for q in pins + mem if "[" not in q or q.endswith("[1]")]:            # spoiled at the moment of the restart
            count += 1
            s[n] = math.nan
            s.restart()
            for k, v in base.items():
                if k in ("RunFb", "PosFb", "Raw", "Flow", "ZSC", "ZSO", "AutoCmd", "OvlOk", "AutoPos", "SpdFb"):
                    s["D." + k] = v
            s.cycle(3)
            left = s.nonfinite()
            if left or not s["D.started"]:
                out.append((name, "restart with " + n, left[:3]))
            s = fresh()
    return count, out


def motor(block="LibMotor", **more):
    feed = {"OvlOk": True, "OpMode": 2, "MaxStarts": 3}
    def run(s):
        s["D.AutoCmd"] = True
        s.cycle(2)
        s["D.RunFb"] = True
        s.cycle(60)
    def used_up(s):                                     # three starts, stopped: the limit must hold, whatever is spoiled
        for _ in range(3):
            run(s)
            s["D.AutoCmd"], s["D.RunFb"] = False, False
            s.cycle(5)
        s["D.AutoCmd"] = True
        s.cycle(5)
        assert s["D.StartInh"] and not s["D.Out"]
    w = {"Out": 0, "Fault": 0, "Starts": 0, "RunHrs": 0.002, "RunHrsSvc": 0.002, "StartInh": 0}
    sig = {}
    if more:
        w.update({"SpdRef": 1.0, "Spd": 1.0})
        sig = {"AutoSpd": lambda s: s["D.ParLim"] and (not s["D.Out"] or abs(s["D.SpdRef"] - 60) < 1), "SpdFb": lambda s: s["D.ParLim"] and s["D.Spd"] == 0.0}
    feed.update(more)
    return alone(block, [("stopped", feed, None), ("running", feed, run), ("start limit used up", feed, used_up)], w, sig)


def valve():
    feed = {"OpMode": 2, "ZSC": True}
    def opened(s):
        s["D.AutoCmd"], s["D.ZSC"] = True, False
        s.cycle(20)
        s["D.ZSO"] = True
        s.cycle(40)
    w = {"Out": 0, "Fault": 0, "Opened": 0, "Closed": 0}
    return alone("LibValve", [("closed", feed, None), ("open", feed, opened)], w, {})


def analog():
    """also A4b: out of range or no number in the very first call: Bad at once"""
    w = {"Pv": 0.01, "Bad": 0, "HH": 0, "H": 0, "L": 0, "LL": 0}
    n, out = alone("LibAnalog", [("normal", {"Raw": 12.0}, None), ("high", {"Raw": 18.0}, lambda s: s.cycle(80)),
                                 ("wire broken", {"Raw": 12.0}, lambda s: (s.__setitem__("D.Raw", 3.0), s.cycle(20)))], w, {})
    out = [o for o in out if not (o[1] == "D.Raw" and o[2] != "restart")]          # the signal has its own checks here
    for x in BAD + [3.0, 22.0]:
        n += 2
        s = rig("LibAnalog", '"D"();')
        s["D.Raw"] = x
        s.cycle(1)
        if not s["D.Bad"] or s["D.Pv"] != 0.0 or not s["D.AlmBad"] or s.nonfinite() not in ([], ["D.Raw"]):
            out.append(("first call", x, s["D.Bad"], s["D.Pv"], s.nonfinite()))
        s["D.Raw"] = 12.0
        s.cycle(10)
        if s["D.Bad"] or abs(s["D.Pv"] - 50.0) > 0.1:
            out.append(("first call, healed", x, s["D.Bad"], s["D.Pv"]))
        s["D.Raw"] = x
        s.cycle(1)
        early = s["D.Bad"]
        s.cycle(8)
        if early or not s["D.Bad"] or abs(s["D.Pv"] - 50.0) > 0.1:
            out.append(("in operation: Bad after BadDly, Pv held", x, early, s["D.Bad"], s["D.Pv"]))
        s.restart()
        s["D.Raw"] = x
        s.cycle(1)
        if not s["D.Bad"]:
            out.append(("first call after a restart", x))
    return n, out


def total():
    feed = {"Flow": 0.0, "PulseQty": 50.0}
    def filled(s):
        s["D.Flow"] = 100.0
        s.cycle(300)
        s["D.Flow"] = 0.0
        s.cycle(20)
    sig = {"Flow": lambda s: s["D.FlowAct"] == 0.0 and s["D.Status"] & 2}
    n, out = alone("LibTotal", [("filled", feed, filled)], {"Total": 0.01, "TotalDay": 0.01, "Pulses": 0}, sig)
    s = rig("LibTotal", '"D"();')                                                  # a large pulse quantity keeps its remainder
    s["D.PulseQty"], s["D.Flow"] = 5.0e6, 1.0e6
    s.cycle(301)
    n += 1
    if not 5 <= s["D.Pulses"] <= 6:
        out.append(("PulseQty 5E6: pulses", s["D.Pulses"]))
    return n, out


def valvepos():
    w = {"PosRef": 0.5, "Pos": 0.5, "Out": 0.5, "Fault": 0}
    sig = {"AutoPos": lambda s: s["D.ParLim"] and abs(s["D.PosRef"] - s["D.PosFb"]) < 0.5,
           "PosFb": lambda s: s["D.ParLim"] and abs(s["D.PosRef"] - s["D.AutoPos"]) < 0.5}
    b = [("fail closed", {"AutoPos": 60.0, "PosFb": 60.0, "PosRate": 5.0}, lambda s: s.cycle(200)),
         ("fail open", {"AutoPos": 60.0, "PosFb": 60.0, "PosRate": 5.0, "FailPos": 100.0}, lambda s: s.cycle(200))]
    n, out = alone("LibValvePos", b, w, sig)
    s = rig("LibValvePos", '"D"();')                                               # a feedback that is no number does not stay unseen
    s["D.AutoPos"] = s["D.PosFb"] = 60.0
    s.cycle(20)
    s["D.PosFb"] = math.nan
    s.cycle(170)
    n += 1
    if not s["D.Fault"] or s["D.PosRef"] != 0.0:
        out.append(("PosFb no number for 17 s: fault, fail position", s["D.Fault"], s["D.PosRef"]))
    return n, out


def motorvsd():
    return motor("LibMotorVsd", AutoSpd=60.0, SpdFb=60.0, RampUp=0.0)


def edges():
    """what a reader found in the guards themselves"""
    out, n = [], 0
    def want(what, got, ok):
        nonlocal n
        n += 1
        if not ok:
            out.append((what, got))
    s = rig("LibTotal", '"D"();')                                    # a large total is a right one
    s["D.totSum"] = s["D.totK"] = 9.999e14
    s["D.Flow"], s["D.PulseQty"] = 1.0e9, 0.0
    s.run(200)
    want("total beyond 1E15", s["D.Total"], s["D.Total"] > 1.0e15)
    s.lib.sim_init()
    s["D.PulseQty"], s["D.Flow"] = 5.0e6, 1.0e6
    s.cycle(48)
    p = s["D.pulSum"]
    s["D.pulSum"] = math.nan
    s.cycle(1)
    want("pulse remainder", s["D.pulSum"], abs(s["D.pulSum"] - p) < 2.1e5)
    for x in (-2147483648, 2147483647):
        s["D.pulOwed"] = x
        s.cycle(1)
        want("pulOwed %d" % x, s["D.ParLim"], s["D.ParLim"] and 0 <= s["D.pulOwed"] < 100)
    for block in ("LibMotor", "LibMotorVsd"):
        s = rig(block, '"D"();')
        s["D.OvlOk"], s["D.OpMode"], s["D.MaxStarts"] = True, 2, 3
        on = 0
        for k in range(10):
            s["D.AutoCmd"] = True
            s.cycle(2)
            on += s["D.Out"]
            s["D.AutoCmd"] = False
            s.cycle(2)
            if k == 5:
                s["D.nSt"] = -1000
        want(block + " nSt -1000: starts", on, on == 3)
        s["D.AutoCmd"] = False
    s = rig("LibPid", '"D"();')
    pins = {"SpRate": 10, "Kp": 2, "SpLo": 10, "SpHi": 90, "OpSp": 50, "Ti": 120, "OutHi": 100, "PvHi": 100, "DevLim": 10, "DevDly": 60}
    for k in pins:
        s["D." + k] = math.nan
    s.cycle(1)
    want("LibPid first call, defaults", {k: s["D." + k] for k in pins if s["D." + k] != pins[k]}, all(s["D." + k] == v for k, v in pins.items()))
    s["D.BadAct"], s["D.OpMode"], s["D.PvBad"] = 0, 2, True
    s.cycle(3)
    for d in ({"Out": 500.0}, {"Out": math.nan, "outK": math.nan, "SafeOut": 1.0e6}):
        for k, v in d.items():
            s["D." + k] = v
        s.cycle(2)
        want("LibPid held output", s["D.Out"], 0 <= s["D.Out"] <= 100)
    s = rig("LibAnalog", '"D"();')
    s["D.Sim"], s["D.SimVal"], s["D.Raw"] = True, 77.0, 3.0
    s.cycle(5)
    s["D.Sim"] = False
    s.cycle(20)
    want("LibAnalog after Sim with a broken wire", s["D.Pv"], s["D.Bad"] and s["D.Pv"] == 0.0)
    s = rig("LibValve", '"D"();')
    s["D.AutoCmd"], s["D.ZSC"] = True, True
    s.cycle(3)
    s["D.tTrav"], s["D.tNum"] = -1.0e11, 1.0e11
    s.run(100)
    want("LibValve times out of range: fault, sign gone", [s["D.Fault"], s["D.ParLim"]], s["D.Fault"] and not s["D.ParLim"])
    return n, out


RIGS = {"after the read": edges, "LibPid": pid, "LibMotor": motor, "LibMotorVsd": motorvsd, "LibValve": valve, "LibAnalog": analog, "LibTotal": total, "LibValvePos": valvepos}

BENCH = {"LibMotor": "TstMotor", "LibValve": "TstValve", "LibAnalog": "TstAnalog", "LibPid": "TstPid", "LibMotorVsd": "TstVsd", "LibValvePos": "TstVpos", "LibTotal": "TstTot"}

def tags():
    """bench tag, pin or mem, REAL or LREAL; RUNTIME's own memory (mem) left out: the CPU owns it"""
    for block, db in BENCH.items():
        s = rig(block, '"D"();')
        kind = {n: t for n, a, t, r in s.leaves()}
        for what, names in zip(("pin", "mem"), reals(s)):
            for n in names:
                if n != "D.mem":
                    print(db + n[1:], what, kind[n])


def one(n):
    try:
        return RIGS[n]()
    except SclTrap as e:
        return 0, [("STOP", str(e))]


if __name__ == "__main__":
    if sys.argv[1:] == ["--tags"]:
        sys.exit(tags())
    fail = 0
    with ProcessPoolExecutor(5) as ex:
        res = list(ex.map(one, RIGS))
    for n, (k, bad) in zip(RIGS, res):
        print("%s %s: %d checks, %d wrong %s" % ("PASS" if not bad else "FAIL", n, k, len(bad), bad[:12]))
        fail += bool(bad)
    sys.exit(1 if fail else 0)
