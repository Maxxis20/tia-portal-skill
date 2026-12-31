#!/usr/bin/env python3
"""Tests F1..F22 and R1..R15 of the pump stations: faults that other builds of this task held after their tests had passed.
Each test makes the stimulus and checks what is wanted; it fails while the fault is present.

    python3 faults.py                     list of the tests
    python3 faults.py all | F3 F4 ...     the sources in src/ on this computer (scripts/sclsim.py), some seconds each
    python3 faults.py --src <folder> F3   other sources (an older build)

Offline is not the CPU: a result counts when the same test ran on the simulated CPU (README). Each test starts from a
fresh program; times are model seconds; results go to results/offline/<test>.json. Conditions are texts with the
tag names in braces, "{S1.NRun} == 0 and not {S1.Storm}"."""
import ctypes, random
import json, math, os, pathlib, re, sys, time
from concurrent.futures import ProcessPoolExecutor

HERE = pathlib.Path(__file__).resolve().parent
for _d in (HERE.parents[1] / "scripts", HERE.parents[1] / "skill" / "scripts"):      # the skill's scripts folder
    sys.path.insert(0, str(_d))
from sclsim import Sim, SclTrap                                # noqa: E402

SRC = str(HERE / "src")
CFG = json.load(open(HERE / "stations.json"))
P3 = (1, 2, 3)
STA = {1: "overflow", 2: "high level", 3: "high float", 4: "no pump", 5: "transmitter signal", 6: "transmitter frozen",
       7: "contradiction", 8: "mains", 9: "no generator", 10: "link", 11: "storm", 12: "float backup", 13: "hold",
       14: "flow meter", 15: "supply at the pumps", 16: "low float", 17: "pressure signal", 18: "set value refused"}
PMP = {1: "fault", 2: "blocked", 3: "thermal lockout", 4: "thermal trip", 5: "capacity -25 %", 6: "capacity -15 %",
       7: "seal leak", 8: "dry run", 9: "start limit", 10: "dry-run fault", 11: "pump signals", 12: "set value refused"}


class Offline:
    def __init__(self, src=None, midwrite=False):
        self.s = Sim(src or SRC, dt=0.1, midwrite=midwrite)
        self.code, self.tracks = {}, []
        self.warp(10)
        self.s.cycle(2)

    def ex(self, text):
        f = self.code.get(text)
        if f is None:
            f = self.code[text] = eval("lambda v: (" + re.sub(r"\{([^}]+)\}", r"v['\1']", text) + ")")
        return f(self.s)

    def v(self, tag):
        return self.s[tag]

    def set(self, _d=None, **kv):
        for k, x in {**(_d or {}), **kv}.items():
            self.s[k] = x

    def warp(self, w):
        self.w = float(w)
        self.s["G.Warp"] = self.w

    @property
    def t(self):
        return self.s["G.Clock"]

    def track(self, how, text):
        """how: max, min, any, set, edges (times of rising edges). Returns the holder, .x is the value so far"""
        h = Track(how, text)
        self.tracks.append(h)
        return h

    def run(self, sec, until=None, warp=None):
        """sec model seconds, or until the condition holds: then the seconds it took, else None"""
        if warp:
            self.warp(warp)
        n = max(1, round(sec / self.w / self.s.dt))
        if not until and not self.tracks:
            self.s.cycle(n)
            return None
        for k in range(n):
            self.s.cycle()
            for h in self.tracks:
                h.take(self.ex(h.text), self.s["G.Clock"])
            if until and self.ex(until):
                return round((k + 1) * self.w * self.s.dt, 1)
        return None

    def restart(self):
        """STOP -> RUN: retained members keep their values, the plant (its own level) goes on"""
        keep = {n: self.s[n] for n in ("S1W.vol", "S2W.vol", "S3W.vol")}
        self.s.restart()
        for k, x in keep.items():
            self.s[k] = x
            self.s[k[:3] + ".init"] = True
        self.warp(self.w)


class Track:
    def __init__(self, how, text):
        self.how, self.text, self.x = how, text, {"max": -math.inf, "min": math.inf, "any": False, "set": set(), "edges": []}[how]
        self.old = None

    def take(self, x, t):
        if self.how == "max":
            self.x = max(self.x, x)
        elif self.how == "min":
            self.x = min(self.x, x)
        elif self.how == "any":
            self.x = self.x or bool(x)
        elif self.how == "set":
            self.x.add(x)
        elif x and self.old is False:
            self.x.append(round(t, 1))
        self.old = bool(x)


class R:
    def __init__(self, s):
        self.s, self.c, self.n = s, [], []

    def check(self, what, want, got, ok):
        self.c.append({"check": what, "expected": want, "got": got, "ok": bool(ok)})

    def note(self, x):
        self.n.append(x)


def alarms(s, st=1):
    """active alarms of a station: [(name, pump or 0, priority)]"""
    def get(db, names, p):
        for i, n in names.items():
            try:
                if s.v("%s.Alm[%d]" % (db, i)):
                    yield n, p, s.v("%s.Prio[%d]" % (db, i))
            except (KeyError, IndexError, ValueError):
                pass                                   # a build with fewer alarms
    return list(get("S%d" % st, STA, 0)) + [a for p in P3 for a in get("S%dP%d" % (st, p), PMP, p)]


def level(s, lvl, inq=None, st=1):
    s.set({"S%dW.SetLvl" % st: lvl})
    if inq is not None:
        s.set({"S%dW.InQ" % st: inq})
    s.run(5, warp=10)


def rested(s, warp=10):
    """station 1 held below the stop level until every pump may start again, start history kept"""
    s.set({"S1W.ForceLvl": 0.5})
    s.run(1500, "{S1.NRun} == 0 and not ({S1P1.Resting} or {S1P2.Resting} or {S1P3.Resting})", warp=warp)
    s.run(20)
    s.set({"S1W.ForceLvl": -1.0})


def starts(s, st=1):
    return [s.v("S%dP%d.Starts" % (st, p)) for p in P3]


# ----------------------------------------------------------------------------------------------------------------------
def F1(s, r):
    """five dry days of the chain, all pumps healthy: no capacity alarm; each reading within 15 % of the true flow"""
    al = {(st, p): s.track("any", "{S%dP%d.Alm[5]} or {S%dP%d.Alm[6]}" % (st, p, st, p)) for st in P3 for p in P3}
    cap = {st: s.track("set", " , ".join("({S%dP%d.CapN} and {S%dP%d.CapLast})" % (st, p, st, p) for p in P3)) for st in P3}
    s.run(5 * 86400, warp=30)
    bad = ["S%dP%d" % k for k, h in al.items() if h.x]
    r.check("capacity warning or alarm in 5 dry days", "none", bad, not bad)
    for st in P3:
        q = CFG["stations"][st - 1].get("QNom") or s.v("S%dP1.QNom" % st)
        x = sorted({round(c, 1) for tup in cap[st].x for c in tup if c})
        r.check("Station %d single readings (one pump alone %.1f l/s)" % (st, q), "%.1f..%.1f" % (0.85 * q, 1.15 * q),
                "%s..%s (%d values)" % (x[0], x[-1], len(x)) if x else "none", x and 0.85 * q <= x[0] and x[-1] <= 1.15 * q)


def F2(s, r):
    """the inflow equal to the pumped flow with every pump at 100 %: no 'transmitter frozen' in 2 h; a transmitter that
    freezes while the pumped flow changes is still found, also with the converter pump in control"""
    level(s, 1.9, 60.0)
    t = s.run(3600, "{S1.Storm} and {S1W.Level} >= 2.2")
    r.check("storm reached", "within 1 h", t, t is not None)
    s.set({"S1W.SetLvl": 2.15, "S1W.InQ": s.v("S1W.Qtot")})
    s.run(5)
    s.set({"S1W.InQ": s.v("S1W.Qtot")})
    a = s.track("set", "{S1.LtCode}")
    s.run(2 * 3600, warp=10)
    r.check("inflow = pumped flow %.1f l/s, %d pumps, %.2f m, 2 h: transmitter codes" % (s.v("S1W.Qtot"), s.v("S1.NRun"), s.v("S1W.Level")), [0], sorted(a.x), a.x == {0})
    s = r.s = Offline()
    level(s, 1.0, 12.0)
    s.run(3600, "{S1.NRun} == 1 and {S1P1.St.RunSec} > 90", warp=10)
    s.set({"S1W.LtFreezeAt": s.v("S1.Level"), "S1W.LtMode": 1})
    t = s.run(5400, "{S1.LtCode} != 0", warp=10)
    r.check("transmitter frozen at %.2f m, inflow 12 l/s, one converter pump: found" % s.v("S1W.LtFreezeAt"), "code 2 or 3 within 90 min", (s.v("S1.LtCode"), t), t is not None)


def F3(s, r):
    """a converter pump beside the fixed-speed pump runs at 100 % (below that it gives no flow), no dry run"""
    s.set({"S1P2.Drv.OpMode": 0})
    level(s, 1.19, 38.0)
    both = "({S1P1.St.RunSec} >= 15 and {S1P3.St.RunSec} >= 15)"
    n = s.track("any", both)
    lo = s.track("min", "{S1W.SpdFb[1]} if %s else 100" % both)
    q = s.track("min", "{S1W.Qp[1]} if %s else 100" % both)
    dry = s.track("any", "{S1P1.dryWait} or {S1P3.dryWait}")
    s.run(3 * 3600, warp=10)
    r.check("Pump01 and Pump03 ran together", True, n.x, n.x)
    r.check("lowest speed of Pump01 beside Pump03", ">= 99 %", round(lo.x, 1), lo.x >= 99.0)
    r.check("lowest flow of Pump01 beside Pump03", "> 5 l/s", round(q.x, 1), q.x > 5)
    r.check("dry-run stops", False, dry.x, not dry.x)


def F4(s, r):
    """Man pressed during the reverse run of a cleaning: the pump stops; the operator's next start is forwards"""
    s.set({"S1P2.Drv.OpMode": 0, "S1P3.Drv.OpMode": 0, "S1W.Rag[1]": 1.0, "S1W.RagSticky[1]": True})
    level(s, 1.19, 15.0)
    t = s.run(1800, "{S1P1_Rag.S_NO} == 4 and {S1P1.Rev} and {S1W.RunFb[1]}", warp=1)
    r.check("Pump01 runs in reverse", "within 1800 s", t, t is not None)
    s.run(3, warp=1)
    s.set({"S1P1.Drv.OpMode": 1})
    s.run(10, warp=1)
    g = [s.v("S1W.RunFb[1]"), s.v("S1P1.Rev")]
    r.check("Man in the reverse run, 10 s later: running, reverse", [False, False], g, g == [False, False])
    s.set({"S1W.Rag[1]": 0.0, "S1W.RagSticky[1]": False})
    s.run(200)
    s.set({"S1P1.Drv.OpSpd": 100.0, "S1P1.Drv.OpStart": True})
    s.run(20, warp=1)
    g = [s.v("S1W.RunFb[1]"), s.v("S1P1.Rev"), round(s.v("S1W.SpdFb[1]"))]
    r.check("operator's start in Man, 20 s later: running, reverse, speed", [True, False, 100], g, g[0] and not g[1] and g[2] > 90)


def F5(s, r):
    """the high float hangs: the start limit holds (at most 10 starts per pump in the hour)"""
    rested(s)
    c0 = starts(s)
    s.set({"S1W.HfForce": True})
    top = s.track("max", "{S1W.Level}")
    s.run(3600)
    d = [a - b for a, b in zip(starts(s), c0)]
    r.check("starts per pump in 1 h with the high float stuck", "<= 10 each", d, max(d) <= 10)
    r.check("highest level", "< 2.70 m", round(top.x, 2), top.x < 2.70)
    r.check("high float alarm", True, s.v("S1.Alm[3]"), s.v("S1.Alm[3]"))


def F6(s, r):
    """the flow meter reads 0: no cleaning of healthy pumps, none blocked; an alarm for the meter; it clears"""
    level(s, 1.0, 17.0)
    r0 = [s.v("S1P%d.RagTotal" % p) for p in P3]
    s.set({"S1W.FlowZero": True})
    al = s.track("any", "{S1.Alm[14]}")
    bl = s.track("any", " or ".join("{S1P%d.Blocked}" % p for p in P3))
    s.run(4 * 3600)
    d = [s.v("S1P%d.RagTotal" % p) - a for p, a in zip(P3, r0)]
    r.check("meter at 0 for 4 h at 17 l/s: cleanings, a pump blocked", [[0, 0, 0], False], [d, bl.x], sum(d) == 0 and not bl.x)
    r.check("flow meter alarm", True, al.x, al.x)
    s.set({"S1W.FlowZero": False})
    s.run(1800)
    r.check("meter back for 30 min: its alarm", False, s.v("S1.Alm[14]"), not s.v("S1.Alm[14]"))


def F7(s, r):
    """voltage at the pumps lost, mains signal on: an alarm; when it is back 60 s wait, then 30 s apart"""
    s.set({"S1W.ForceLvl": 1.9})
    t = s.run(900, "{S1.NRun} == 3")
    r.check("three pumps run", "within 900 s", t, t is not None)
    s.set({"S1W.PumpVLoss": True})
    s.run(60)
    a = alarms(s)
    r.check("60 s without voltage at the pumps", "an alarm that names the supply", a, any(x[0] in ("supply at the pumps", "mains", "no generator") for x in a))
    s.run(240)
    t0 = s.t
    e = [s.track("edges", "{S1W.RunFb[%d]}" % p) for p in P3]
    s.run(1, warp=1)
    s.set({"S1W.PumpVLoss": False})
    s.run(300, warp=2)
    g = sorted(round(x - t0 - 1, 1) for h in e for x in h.x)
    r.check("starts after the voltage is back, s", "3, first >= 55, then >= 25 apart", g,
            len(g) == 3 and g[0] >= 55 and all(b - a >= 25 for a, b in zip(g, g[1:])))


def F8(s, r):
    """on the generator with one pump allowed: pumps in Man count, a second one is not started by hand"""
    s.set({"S1W.ForceLvl": 1.3, "S1W.MainsOff": True})
    t = s.run(900, "{S1.NRun} == 1")
    r.check("one pump runs on the generator", "within 900 s", t, t is not None)
    s.run(10)
    for p in P3:
        if not s.v("S1W.RunFb[%d]" % p):
            s.set({"S1P%d.Drv.OpMode" % p: 1, "S1P%d.Drv.OpSpd" % p: 100.0})
            s.run(2, warp=1)
            s.set({"S1P%d.Drv.OpStart" % p: True})
            s.run(10, warp=1)
    g = [s.v("S1W.RunFb[%d]" % p) for p in P3]
    r.check("running after two starts by hand", "1 pump", g, sum(g) == 1)
    s.set({"S1P%d.Drv.OpMode" % p: 0 for p in P3})
    s.run(60, "{S1.NRun} == 0")
    s.set({"S1P2.Drv.OpMode": 1, "S1P3.Drv.OpMode": 1, "S1P2.Drv.OpSpd": 100.0, "S1P3.Drv.OpSpd": 100.0})
    s.run(2, warp=1)
    s.set({"S1P2.Drv.OpStart": True, "S1P3.Drv.OpStart": True})
    s.run(20, warp=1)
    g = [s.v("S1W.RunFb[%d]" % p) for p in P3]
    r.check("two starts by hand in the same moment", "1 pump", g, sum(g) == 1)


def F9(s, r):
    """the wire of the low float breaks at a normal level: a priority 1 alarm within 10 s"""
    s.set({"S1W.ForceLvl": 1.0})
    s.run(60)
    s.set({"S1W.LfBroken": True})
    t = s.run(60, "{S1.MaxPrio} == 1", warp=1)
    r.check("priority 1 alarm", "within 10 s", t, t is not None and t <= 12)
    r.note("alarms: %s" % alarms(s))
    s.set({"S1W.LfBroken": False})
    s.run(30)
    r.check("the wire is back 30 s: alarms", "none", alarms(s), not alarms(s))


def F10(s, r):
    """(a) a pump in Man at 100 % beside a converter pump on level control, (b) a downstream hold beside the running
    fixed pump: no dry-run stop"""
    s.set({"S1P3.Drv.OpMode": 0, "S1P1.Drv.OpMode": 1, "S1P1.Drv.OpSpd": 100.0})
    level(s, 1.21, 17.0)
    s.run(60, "{S1W.RunFb[2]}")
    s.set({"S1P1.Drv.OpStart": True})
    s.run(5)
    s.set({"S1W.ForceLvl": 0.75})
    d = s.track("any", " or ".join("{S1P%d.dryWait}" % p for p in P3))
    s.run(240)
    g = [s.v("S1W.RunFb[1]"), s.v("S1W.RunFb[2]"), d.x]
    r.check("(a) Pump01 by hand at 100 %, Pump02 on level control, 240 s: both run, dry-run stop", [True, True, False], g, g == [True, True, False])
    s = r.s = Offline()
    s.set({"S1P1.Drv.OpMode": 0})
    level(s, 1.55, 34.0)
    t = s.run(900, "{S1W.RunFb[2]} and {S1W.RunFb[3]}")
    s.run(10)
    d = s.track("any", " or ".join("{S1P%d.dryWait}" % p for p in P3))
    s.set({"S2W.ForceLvl": 2.3})
    h = s.run(400, "{S1.Hold}")
    q = s.track("max", "{S1W.Qp[2]} if {S1W.RunFb[2]} and {S1W.RunFb[3]} else 0")
    s.run(300)
    g = [t is not None, h is not None, d.x]
    r.check("(b) hold while Pump02 (converter) and Pump03 (fixed) run: both ran, hold came, dry-run stop", [True, True, False], g, g == [True, True, False])


def F11(s, r):
    """the feedback hangs during a cleaning: it is given up within 60 s, the pump is locked, another takes over; a pump
    that never comes free is locked as blocked and another takes over"""
    s.set({"S1W.Rag[1]": 1.0, "S1W.RagSticky[1]": True})
    level(s, 1.19, 15.0)
    t = s.run(900, "{S1P1_Rag.S_NO} == 1 and {S1P1.ragS} > 20", warp=1)
    r.check("a cleaning is about to begin", "within 900 s", t, t is not None)
    s.set({"S1W.RunStick[1]": True})
    c0 = starts(s)
    s.run(100, warp=2)
    g = [s.v("S1P1.St.RagBusy"), s.v("S1P1.St.Avail")]
    r.check("run feedback hangs, 90 s after the cleaning began: cleaning on, pump available", [False, False], g, g == [False, False])
    s.run(300)
    d = [a - b for a, b in zip(starts(s), c0)]
    r.check("another pump started", "Pump02 or Pump03", d, d[1] + d[2] > 0)
    s = r.s = Offline()
    s.set({"S1W.Rag[1]": 1.0, "S1W.RagSticky[1]": True})
    level(s, 1.19, 15.0)
    s.run(900, "{S1P1_Rag.S_NO} == 1 and {S1P1.ragS} > 20", warp=1)
    s.set({"S1W.SpdStick[1]": True})
    s.run(100, warp=2)
    r.check("speed feedback hangs at 100 %, 90 s later: cleaning on", "ended or in its flush (6), no standstill in steps 2, 3, 5",
            s.v("S1P1_Rag.S_NO"), s.v("S1P1_Rag.S_NO") in (1, 6, 7) or not s.v("S1P1.St.Avail"))
    s = r.s = Offline()
    s.set({"S1W.Rag[1]": 1.0, "S1W.RagSticky[1]": True, "S1P2.Drv.OpMode": 0, "S1P3.Drv.OpMode": 0})
    level(s, 1.19, 15.0)
    t = s.run(3600, "{S1P1.Blocked}", warp=5)
    s.set({"S1P2.Drv.OpMode": 2, "S1P3.Drv.OpMode": 2})
    r.check("a pump that never comes free: locked as blocked", "within 1 h", t, t is not None)
    t = s.run(600, "{S1W.RunFb[2]} or {S1W.RunFb[3]}")
    r.check("another pump runs", "within 600 s", t, t is not None)


def reals(s, dbs):
    return [n for d in dbs for n, a, t, ret in s.s.leaves(d) if t in ("REAL", "LREAL")]


CONTROL = ["S1", "S1P1", "S1P2", "S1P3", "Net"]


def bad_values(s):
    """members of the control that are no number (beyond +-1.0E30, infinity, NaN)"""
    skip = re.compile(r"\.(mA|Meter|Press|Amps|SpdFb|KwIn|Raw|Cm\.Meter)$", re.I)        # the signals as they come in
    return [n for n in reals(s, CONTROL) if not abs(s.v(n)) < 1e30 and not skip.search(n)]


def F12(s, r):
    """a NaN in a signal: the program runs on, an alarm says so, nothing behind the signal becomes NaN"""
    s.set({"S1P2.Drv.OpMode": 0, "S1P3.Drv.OpMode": 0, "S1W.ForceLvl": 1.4})
    t = s.run(600, "{S1W.RunFb[1]}")
    r.check("Pump01 runs", "within 600 s", t, t is not None)
    s.run(60)
    for k, what in {1: "transmitter", 2: "flow meter", 3: "pressure", 4: "current of Pump01", 5: "speed of Pump01"}.items():
        a0 = set(alarms(s))
        s.set({"S1W.NanAt": k})
        s.run(30, warp=2)
        b = bad_values(s)
        r.check("NaN in the %s for 30 s: members of the control that are no number" % what, "none", b[:6] + (["... %d" % len(b)] if len(b) > 6 else []), not b)
        a = set(alarms(s)) - a0
        r.check("NaN in the %s: alarm" % what, "a new alarm", sorted(a), bool(a))
        s.set({"S1W.NanAt": 0})
        s.run(60)
        b = bad_values(s)
        r.check("signal back 60 s: no number", "none", b[:6], not b)
        s = r.s = Offline()
        s.set({"S1P2.Drv.OpMode": 0, "S1P3.Drv.OpMode": 0, "S1W.ForceLvl": 1.4})
        s.run(600, "{S1W.RunFb[1]}")
        s.run(60)


def F13(s, r):
    """a pump rests: its place is not kept, a pump put to Auto takes it within the stagger"""
    s.set({"S1P2.Drv.OpMode": 0, "S1P3.Drv.OpMode": 0, "S1W.ForceLvl": 1.3})
    s.run(120, "{S1W.RunFb[1]}")
    s.run(150)
    s.set({"S1W.ForceLvl": 0.5})
    s.run(60, "not {S1W.RunFb[1]}")
    s.run(5)
    s.set({"S1W.ForceLvl": 1.3})
    s.run(20)
    r.check("Pump01 rests at 1.3 m", False, s.v("S1W.RunFb[1]"), not s.v("S1W.RunFb[1]"))
    s.set({"S1P2.Drv.OpMode": 2})
    t = s.run(40, "{S1W.RunFb[2]}", warp=1)
    r.check("Pump02 put to Auto runs", "within 15 s", t, t is not None and t <= 15)
    # a pump that has used up its starts while it is asked for
    s = r.s = Offline()
    s.set({"S1P1.MaxStarts": 1, "S1P3.Drv.OpMode": 0})
    s.set({"S1W.ForceLvl": 1.3})
    s.run(120, "{S1W.RunFb[1]}")
    s.set({"S1W.PumpVLoss": True})
    s.run(10)
    s.set({"S1W.PumpVLoss": False})
    t = s.run(400, "{S1W.RunFb[2]}")
    r.check("Pump01 at its start limit after a voltage dip: Pump02 runs", "within 400 s", t, t is not None)


def F14(s, r):
    """two pump-downs one after the other: each runs to the snore level"""
    s.set({"S1P1.Drv.OpMode": 0, "S1P2.Drv.OpMode": 0})
    level(s, 0.8, 2.0)
    e = []
    for i in range(2):
        n = s.v("S1.PdCount")
        s.set({"S1.OpPdNow": True})
        s.run(300, "{S1.PdCount} > %d" % n, warp=1)
        e.append((s.v("S1.PdEnd"), round(s.v("S1.PdLevel"), 3)))
        s.set({"S1W.ForceLvl": 0.8})
        s.run(400)
        s.set({"S1W.ForceLvl": -1.0})
    r.check("two pump-downs: end code, level", "(1, 0.35 +- 0.03) twice", e, all(a == 1 and abs(b - 0.35) <= 0.03 for a, b in e))


def F15(s, r):
    """a restart of the CPU during an overflow: the model clock goes on, the event is kept and logged with its true
    start and volume; counters, totals and the clean state of the pumps stay"""
    s.run(3600)
    s.set({"S1W.InQ": 80.0})
    t = s.run(3 * 3600, "{S1.OvfActive}")
    r.check("overflow event running", "within 3 h", t, t is not None)
    s.run(300)
    names = ["S1.OvfVolNow", "S1.VolToday", "S1.KwhToday", "S1.StartsToday", "S1P1.Starts", "S1P1.RunHrs", "S1P1.StartsHour"]
    b = {n: s.v(n) for n in names}
    clk, n0, st = s.t, s.v("S1.OvfCount"), s.v("S1.OvfStart")
    s.restart()
    s.run(2, warp=1)
    r.check("model clock after the restart", "%.0f s (+- 60)" % clk, round(s.t), abs(s.t - clk) <= 60)
    r.check("overflow event after the restart", "running, volume >= %.1f m3" % b["S1.OvfVolNow"], [s.v("S1.OvfActive"), round(s.v("S1.OvfVolNow"), 1)],
            s.v("S1.OvfActive") and s.v("S1.OvfVolNow") >= b["S1.OvfVolNow"] - 0.1)
    lost = [n for n in names[1:] if s.v(n) < b[n] * 0.99]
    r.check("totals and counters after the restart", "kept", "lost: " + ", ".join(lost) if lost else "kept", not lost)
    s.set({"S1W.InQ": 0.0})
    s.run(1800)
    g = [s.v("S1.OvfCount") - n0, round(s.v("S1.Ovf[1].StartS")), round(s.v("S1.Ovf[1].Vol"), 1)]
    r.check("logged once with its start and volume", [1, round(st), ">= %.1f" % b["S1.OvfVolNow"]], g,
            g[0] == 1 and abs(g[1] - st) <= 1 and g[2] >= b["S1.OvfVolNow"] - 0.1)


def F16(s, r):
    """the flow meter stuck at 0 with a good signal while the inflow is near one pump's capacity: found from the
    pressure of the rising main"""
    level(s, 1.0, 30.0)
    s.run(1200, "{S1.NRun} > 0")
    s.run(300)
    r0 = [s.v("S1P%d.RagTotal" % p) for p in P3]
    s.set({"S1W.FlowZero": True})
    t = s.run(1200, "{S1.Alm[14]}")
    r.check("meter at 0, inflow 30 l/s: flow meter alarm", "within 20 min", t, t is not None)
    s.run(1800)
    d = [s.v("S1P%d.RagTotal" % p) - a for p, a in zip(P3, r0)]
    r.check("cleanings", [0, 0, 0], d, sum(d) == 0)
    r.check("level held, no transmitter fault", "0.5..1.6 m, code 0", [round(s.v("S1W.Level"), 2), s.v("S1.LtCode")], 0.5 <= s.v("S1W.Level") <= 1.6 and s.v("S1.LtCode") == 0)
    s.set({"S1W.FlowZero": False})
    s.run(1800)
    r.check("meter back for 30 min: its alarm", False, s.v("S1.Alm[14]"), not s.v("S1.Alm[14]"))


def F17(s, r):
    """a valve on the rising main almost shut, then half shut, the meter healthy: the meter is not blamed; with the main
    half shut a meter at 0 is still found"""
    level(s, 1.3, 17.0)
    s.set({"S1W.MainK": 5000.0})
    a = s.track("any", "{S1.Alm[14]}")
    s.run(600, "{S1W.Level} > 2.0")
    r.check("main almost shut (meter %.2f l/s, true): flow meter alarm" % s.v("S1W.Meter"), False, a.x, not a.x)
    s.set({"S1W.MainK": 4.0, "S1W.SetLvl": 1.0})
    s.run(2 * 3600)
    r.check("main half shut 2 h: flow meter alarm", False, a.x, not a.x)
    s.set({"S1W.FlowZero": True})
    t = s.run(1800, "{S1.Alm[14]}")
    r.check("then the meter at 0: flow meter alarm", "within 30 min", t, t is not None)


def F18(s, r):
    """a steady overflow, then a pump trips: no transmitter fault"""
    s.set({"S1W.InQ": 80.0})
    t = s.run(3 * 3600, "{S1.OvfActive}")
    r.check("overflow", "within 3 h", t, t is not None)
    s.run(900)
    s.set({"S1W.Therm[2]": True})
    a = s.track("set", "{S1.LtCode}")
    s.run(3600)
    r.check("Pump02 tripped in the overflow, 1 h: transmitter codes", [0], sorted(a.x), a.x == {0})


def F19(s, r):
    """alarms that stay on over a restart: their bits do not go off and come again (the alarm list would raise them as
    new, unacknowledged); a dead link and a dead transmitter"""
    s.set({"Net.Cut[1]": True, "S1W.LtMode": 2})
    t = s.run(900, "{S1.Alm[10]} and {S1.Alm[5]}")
    r.check("link and transmitter alarm on", "within 900 s", t, t is not None)
    s.run(60)
    s.restart()
    s.set({"Net.Cut[1]": True, "S1W.LtMode": 2})
    a = s.track("any", "not {S1.Alm[10]}")
    b = s.track("any", "not {S1.Alm[5]}")
    s.run(400, warp=1)
    r.check("400 s after the restart: the link alarm, the transmitter alarm were off for a moment", [False, False], [a.x, b.x], not a.x and not b.x)
    s.set({"Net.Cut[1]": False, "S1W.LtMode": 0})
    s.run(700)
    r.check("both causes gone: alarms", [False, False], [s.v("S1.Alm[10]"), s.v("S1.Alm[5]")], not s.v("S1.Alm[10]") and not s.v("S1.Alm[5]"))


def F20(s, r):
    """a dead transmitter and an almost shut main together: the flow meter is not blamed"""
    level(s, 1.3, 17.0)
    s.set({"S1W.LtMode": 2, "S1W.MainK": 5000.0})
    a = s.track("any", "{S1.Alm[14]}")
    b = s.track("any", "{S1.Alm[5]}")
    s.run(900)
    r.check("15 min: transmitter alarm, flow meter alarm", [True, False], [b.x, a.x], b.x and not a.x)
    # the transmitter dies at 2.0 m and holds it, the true level is 0.6 m, Pump01 runs by hand
    s = r.s = Offline()
    s.set({"S1P2.Drv.OpMode": 0, "S1P3.Drv.OpMode": 0, "S1P1.Drv.OpMode": 1, "S1W.ForceLvl": 2.0})
    s.run(120)
    s.set({"S1W.LtMode": 2})
    s.run(30)
    s.set({"S1W.ForceLvl": 0.6, "S1W.MainK": 5000.0, "S1P1.Drv.OpSpd": 100.0, "S1P1.Drv.OpStart": True})
    a = s.track("any", "{S1.Alm[14]}")
    ran = s.track("any", "{S1W.RunFb[1]}")
    s.run(120, warp=1)
    r.check("held 2.0 m, true 0.6 m, Pump01 by hand into the almost shut main: ran, flow meter alarm", [True, False], [ran.x, a.x], ran.x and not a.x)


def set_values(s):
    """the set values an operator or a bus client can write: every Real input that is not a signal"""
    skip = re.compile(r"\.(mA|Meter|Press|DnAge|Amps|SpdFb|KwIn|Raw|Pv|Ff|TrkVal|AutoSpd|Spd)$|\.(P|Cm)[.\[]", re.I)
    out = []
    for db in ("S1", "S1P1"):
        st = s.s.pr.types[s.s.pr.dbs[db]["t"][1]]
        inp = {st.f[k]["name"].lower() for k in st.order if st.f[k]["sec"] == "VAR_INPUT"}
        out += [n for n in reals(s, [db]) if re.split(r"[.\[]", n)[1].lower() in inp and not skip.search(n)]
    return out + ["S1.LIC.OpSp", "S1.LIC.OpOut", "S1P1.Drv.OpSpd"]


def R1(s, r):
    """over a restart: a blocked pump stays blocked until it is reset, the start limit still counts the old starts"""
    s.set({"S1W.RagSticky[1]": True, "S1W.Rag[1]": 1.0, "S1W.InQ": 14.0, "S1W.SetLvl": 1.15})
    t = s.run(1800, "{S1P1.Blocked}", warp=2)
    r.check("Pump01 blocked", "within 1800 s", t, t is not None)
    s.run(60)
    s.restart()
    s.set({"S1W.InQ": 14.0, "S1W.SetLvl": 1.15})
    ran = s.track("any", "{S1W.Run[1]}")
    off = s.track("any", "not {S1P1.Blocked}")
    s.run(1800, warp=2)
    r.check("30 min after the restart: Pump01 was started, its block was off", [False, False], [ran.x, off.x], not ran.x and not off.x)
    s.set({"S1P1.OpReset": True})
    s.run(30)
    r.check("after the reset: blocked", False, s.v("S1P1.Blocked"), not s.v("S1P1.Blocked"))
    s = r.s = Offline()
    s.set({"S1P%d.MaxStarts" % p: 1 for p in P3})
    s.set({"S1W.InQ": 15.0})
    t = s.run(3000, "{S1P1.St.AtLimit} and {S1P2.St.AtLimit}")
    r.check("Pump01 and Pump02 at their start limit", "within 3000 s", t, t is not None)
    s.restart()
    s.run(5)
    r.check("after the restart: at the limit", [True, True], [s.v("S1P1.St.AtLimit"), s.v("S1P2.St.AtLimit")], s.v("S1P1.St.AtLimit") and s.v("S1P2.St.AtLimit"))


def R2(s, r):
    """two faults together: the high float hangs and the transmitter is dead: the backup goes on, no overflow"""
    s.set({"S1W.HfForce": True, "S1W.LtMode": 2, "S1W.InQ": 20.0})
    m = s.track("max", "{S1W.Level}")
    s.run(4 * 3600)
    n = [s.v("S1P%d.StartsHour" % p) for p in P3]
    r.check("4 h: highest level, overflow", "< 2.6 m, 0 m3", [round(m.x, 2), round(s.v("S1W.VolOvf"), 1)], m.x < 2.6 and s.v("S1W.VolOvf") < 0.1)
    r.check("starts in the last hour", "<= 10 each", n, max(n) <= 10)
    s = r.s = Offline()
    s.set({"S1W.HfForce": True, "S1W.LtMode": 2, "S1W.InQ": 20.0})
    s.run(3 * 3600, "{S1_FltT.HfStuck}")
    s.run(3 * 3600, "{S1_Flt.S_NO} == 1")
    s.run(3 * 3600, "not {S1W.LowFloat} and {S1.NRun} == 0")       # the float may make again while the pump runs down
    t = s.run(1200, "{S1_Flt.S_NO} == 2")
    u = s.run(1200, "{S1_Flt.S_NO} == 3")
    r.check("20 l/s: the next backup after the low float, its second pump, s", "290..330, 110..130", [t, u], t is not None and u is not None and 290 <= t <= 330 and 110 <= u <= 130)
    s = r.s = Offline()
    s.set({"S1W.HfForce": True, "S1W.InQ": 20.0})
    s.run(3 * 3600)
    s.set({"S1W.LtMode": 2})
    m = s.track("max", "{S1W.Level}")
    s.run(2 * 3600)
    r.check("the transmitter dies 3 h later: highest level", "< 2.6 m", m.x, m.x < 2.6)
    s = r.s = Offline()
    s.set({"S1W.LtMode": 2, "S1W.InQ": 60.0, "S1W.SetLvl": 2.35})
    s.run(120)
    for _ in range(2):
        s.set({"S1W.LfBroken": True})
        s.run(1, warp=1)
        s.set({"S1W.LfBroken": False})
        s.run(100, warp=10)
    t = s.run(900, "{S1.NRun} >= 1")
    r.check("storm, dead transmitter, the low float's wire flickers twice: a pump runs again", "within 360 s", t, t is not None and t <= 360)


def R3(s, r):
    """a motor trip with its contact still open, then CPU restarts: counted once, no lockout"""
    s.set({"S1W.Therm[1]": True})
    s.run(20)
    out = [s.v("S1P1.ThTripsWin")]
    for _ in range(3):
        s.restart()
        s.set({"S1W.Therm[1]": True})
        s.run(20)
        out.append(s.v("S1P1.ThTripsWin"))
    r.check("trips counted after 0, 1, 2, 3 restarts", [1, 1, 1, 1], out, out == [1, 1, 1, 1])
    r.check("locked out", False, s.v("S1P1.ThLock"), not s.v("S1P1.ThLock"))


def R4(s, r):
    """the meter fails while the level stands still (inflow = pumped flow, three pumps): a meter fault, no transmitter fault,
    and the flow worked out from the pressure is right"""
    for k, f in enumerate(({"S1W.NanAt": 2}, {"S1W.FlowZero": True})):
        s = r.s = Offline()
        s.set({"S1W.SetLvl": 1.9, "S1W.InQ": 60.0})
        s.run(3600, "{S1.Storm} and {S1W.Level} >= 2.2")
        s.set({"S1W.SetLvl": 2.15, "S1W.InQ": s.v("S1W.Qtot")})
        s.run(5)
        s.set({"S1W.InQ": s.v("S1W.Qtot")})
        s.run(900)
        s.set(f)
        t = s.run(1800, "{S1.LtCode} != 0")
        name = ("NaN", "0")[k]
        r.check("meter %s, 30 min: transmitter code, meter alarm" % name, [0, True], [s.v("S1.LtCode"), s.v("S1.Alm[14]")], t is None and s.v("S1.Alm[14]"))
        q, e = s.v("S1W.Qtot"), s.v("S1.Flow")
        r.check("meter %s: flow in use (true %.1f l/s)" % (name, q), "+- 10 %", e, abs(e - q) <= 0.1 * q)


def R5(s, r):
    """the pump limit on the generator while a pump without a request is in its minimum run, and with a pump in Man"""
    s.set({"S1W.ForceLvl": 1.3, "S1W.MainsOff": True})
    s.run(900, "{S1.NRun} == 1")
    s.run(15, warp=1)
    m = s.track("max", "{S1.NRun}")
    s.set({"S1W.LtMode": 2})
    s.run(3)
    s.set({"S1W.LtMode": 0})
    s.run(100, warp=1)
    r.check("limit 1, a 3 s glitch of the transmitter just after the start: running at most", 1, m.x, m.x == 1)
    s = r.s = Offline()
    s.set({"S1W.ForceLvl": 1.3, "S1W.MainsOff": True})
    s.run(900, "{S1.NRun} == 1")
    s.run(10, warp=1)
    s.set({"S1W.ForceLvl": 0.5})
    s.run(8, warp=1)
    m = s.track("max", "{S1.NRun}")
    s.set({"S1W.ForceLvl": 1.3})
    s.run(60, warp=1)
    r.check("limit 1, level down and up in the minimum run: running at most", 1, m.x, m.x == 1)
    out = []
    for k in range(16):
        s = r.s = Offline()
        s.set({"S2W.ForceLvl": 1.0, "S2W.MainsOff": True})
        s.run(900, "{S2_Sup.S_NO} == 5")
        s.set({"S2P1.Drv.OpMode": 1, "S2P2.Drv.OpMode": 1})
        s.run(2, warp=1)
        s.set({"S2P1.Drv.OpStart": True})
        s.run(30, warp=1)
        m = s.track("max", "{S2.NRun}")
        s.set({"S2W.ForceLvl": 1.4})
        if k:
            s.run(0.1 * k, warp=1)
        s.set({"S2P2.Drv.OpStart": True})
        s.run(60, warp=1)
        out.append(m.x)
    r.check("Station 2, limit 2, one in Man, a second start by hand 0 to 1.5 s after the level start: running at most", 2, max(out), max(out) == 2)


def R6(s, r):
    """on the generator a run feedback hangs, then the mains returns: the change-over goes on"""
    s.set({"S1W.InQ": 20.0, "S1W.MainsOff": True})
    s.run(3600, "{S1.NRun} == 1 and {S1P1.St.RunSec} + {S1P2.St.RunSec} + {S1P3.St.RunSec} > 20")
    p = [s.v("S1W.RunFb[%d]" % i) for i in P3].index(True) + 1
    s.set({"S1W.RunStick[%d]" % p: True})
    s.run(5)
    s.set({"S1W.MainsOff": False})
    t = s.run(1800, "{S1_Sup.S_NO} == 1")
    r.check("back on the mains", "within 1800 s", t, t is not None)
    s.run(3 * 3600)
    r.check("overflow in 3 h, m3", 0, s.v("S1W.VolOvf"), s.v("S1W.VolOvf") < 0.1)


def R7(s, r):
    """no number written into the time base and into set values of the library blocks inside"""
    for n in ("G.Warp", "G.SetClock"):
        for x in (math.nan, math.inf):
            s = r.s = Offline()
            s.run(100)
            s.set({n: x, "G.SetClockCmd": n == "G.SetClock"})
            s.s.cycle(3)
            s.set({"G.Warp": 10.0})
            s.run(100)
            b = bad_values(s)
            c = s.v("G.Clock")
            r.check("%s = %s: members that are no number, clock" % (n, x), "none, about 29000", "%d, %.0f" % (len(b), c), not b and 28800 < c < 30000)
    for n in ("S1P1.Drv.SpdMax", "S1.LIC.Td"):
        for x in (math.nan, math.inf, 3.0e38):
            s = r.s = Offline()
            s.set({"S1P2.Drv.OpMode": 0, "S1P3.Drv.OpMode": 0, "S1W.InQ": 20.0, "S1W.SetLvl": 1.19})
            s.run(300)
            s.set({n: x})
            s.run(1500)
            b, l = bad_values(s), s.v("S1W.Level")
            r.check("%s = %s, 25 min: no number, level" % (n, x), "none, < 1.6 m", "%d, %.2f" % (len(b), l), not b and l < 1.6)


def R8(s, r):
    """the drives lose their ready contact with the voltage: after the outage the pumps run without a reset"""
    s.set({"S1W.InQ": 20.0})
    s.run(1200, "{S1.NRun} == 1")
    s.set({"S1W.MainsOff": True, "S1W.GenOff": True})
    s.set({"S1W.DrvFail[%d]" % p: True for p in P3})
    s.run(300)
    s.set({"S1W.DrvFail[%d]" % p: False for p in P3})
    s.set({"S1W.MainsOff": False})
    t = s.run(900, "{S1.NRun} >= 1")
    r.check("a pump runs again", "within 900 s", t, t is not None)
    r.check("drive faults", [False] * 3, [s.v("S1P%d.Drv.Fault" % p) for p in P3], not any(s.v("S1P%d.Drv.Fault" % p) for p in P3))


def R8b(s, r):
    """the ready contacts of the drives come late, or go before the mains signal: no fault, a pump runs again"""
    for name, dip, late, early in (("dip 1 s, ready 5 s later", 1, 5, 0), ("dip 2 s, ready 5 s later", 2, 5, 0), ("ready gone 0.2 s before the mains", 60, 20, 0.2)):
        s = r.s = Offline()
        s.set({"S1W.InQ": 20.0})
        s.run(1200, "{S1.NRun} == 1")
        s.run(20, warp=1)
        s.set({"S1W.DrvFail[%d]" % p: True for p in P3})
        if early:
            s.run(early, warp=1)
        s.set({"S1W.PumpVLoss": True} if dip < 5 else {"S1W.MainsOff": True, "S1W.GenOff": True})
        s.run(dip, warp=1)
        s.set({"S1W.PumpVLoss": False, "S1W.MainsOff": False})
        s.run(late, warp=1)
        s.set({"S1W.DrvFail[%d]" % p: False for p in P3})
        t = s.run(900, "{S1.NRun} >= 1", warp=2)
        f = [s.v("S1P%d.Drv.Fault" % p) for p in P3]
        r.check(name + ": a pump runs again, drive faults", "within 900 s, none", [t, f], t is not None and not any(f))
    s = r.s = Offline()
    s.set({"S1W.InQ": 20.0})
    s.run(1200, "{S1.NRun} == 1")
    p = [s.v("S1W.RunFb[%d]" % i) for i in P3].index(True) + 1
    s.set({"S1W.DrvFail[%d]" % p: True})
    t = s.run(60, "{S1P%d.Alm[1]}" % p, warp=1)
    u = s.run(120, "{S1.NRun} == 1 and not {S1W.RunFb[%d]}" % p, warp=1)
    r.check("a real drive fault: its alarm, another pump runs", "within 20 s, within 120 s", [t, u], t is not None and t <= 20 and u is not None)
    s = r.s = Offline()
    s.set({"S1W.InQ": 20.0})
    s.run(1200, "{S1.NRun} == 1")
    s.run(20, warp=1)
    a = s.track("any", "{S1.Alm[4]}")
    s.set({"S1W.PumpVLoss": True, **{"S1W.DrvFail[%d]" % p: True for p in P3}})
    s.run(2, warp=1)
    s.set({"S1W.PumpVLoss": False})
    s.run(10, warp=1)
    s.set({"S1W.DrvFail[%d]" % p: False for p in P3})
    s.run(60, warp=1)
    r.check("drives ready 10 s after a dip: call-out 'all pumps unavailable'", False, a.x, not a.x)
    a = s.track("any", "{S1P1.Alm[1]}")
    for _ in range(30):
        s.set({"S1W.DrvFail[1]": True})
        s.run(10, warp=1)
        s.set({"S1W.DrvFail[1]": False})
        s.run(50, warp=1)
    r.check("ready contact gone 10 s in every minute, 30 min: drive fault reported", True, a.x, a.x)
    s = r.s = Offline()
    s.set({"S1W.InQ": 20.0})
    s.run(1200, "{S1.NRun} == 1")
    s.run(20, warp=1)
    p = [s.v("S1W.RunFb[%d]" % i) for i in P3].index(True) + 1
    s.set({"S1W.DrvFail[%d]" % p: True})
    s.run(5, warp=1)
    r.check("5 s not ready: that pump available, its fault", [False, False], [s.v("S1P%d.St.Avail" % p), s.v("S1P%d.Drv.Fault" % p)], not s.v("S1P%d.St.Avail" % p) and not s.v("S1P%d.Drv.Fault" % p))


def R12(s, r):
    """a hanging run feedback on the generator (one pump allowed) while the mains stays off: another pump runs; also with that
    pump switched Off by the operator"""
    for off in (False, True, "thermal trip"):
        s = r.s = Offline()
        s.set({"S1W.InQ": 20.0, "S1W.MainsOff": True})
        s.run(3600, "{S1.NRun} == 1 and {S1P1.St.RunSec} + {S1P2.St.RunSec} + {S1P3.St.RunSec} > 20")
        p = [s.v("S1W.RunFb[%d]" % i) for i in P3].index(True) + 1
        s.set({"S1W.RunStick[%d]" % p: True})
        if off == "thermal trip":
            s.set({"S1W.Therm[%d]" % p: True})
        s.run(900)
        if off is True:
            s.set({"S1P%d.Drv.OpMode" % p: 0})
        s.run(3 * 3600)
        r.check("3 h%s: overflow, m3" % ({False: "", True: ", that pump Off"}.get(off, ", its thermal contact open too")), 0, s.v("S1W.VolOvf"), s.v("S1W.VolOvf") < 0.1)


def R14(s, r):
    """dead transmitter, two pumps down to the low float: a wave that frees the float again starts no pump"""
    s.set({"S1W.HfForce": True, "S1W.LtMode": 2, "S1W.InQ": 20.0})
    s.run(3 * 3600, "{S1_FltT.HfStuck}")                      # before that the high float is still believed and starts them
    n = 0
    for k in range(6):
        if k:                                                    # the first low float is the one that found it out
            s.run(3600, "{S1.NRun} == 2")
            s.run(3600, "{S1W.LowFloat}")
        down = s.run(60, "{S1.NRun} == 0")
        a = s.track("any", "{S1.NRun} > 0")
        s.run(150)
        n += 1 if down is None or a.x else 0
    r.check("low floats, of six, after which a pump ran again within 150 s", 0, n, n == 0)


def R13(s, r):
    """hours after a storm, and hours after a high float was found hanging, a glitch of 1 s of the transmitter does not start
    the float backup"""
    s.set({"S1W.SetLvl": 2.35, "S1W.InQ": 5.0})
    s.run(3 * 3600)
    r.check("3 h after: backup steps at rest", 1, s.v("S1_Flt.S_NO"), s.v("S1_Flt.S_NO") == 1)
    for hang in (False, True):
        if hang:
            s = r.s = Offline()
            s.set({"S1W.HfForce": True, "S1W.InQ": 5.0})
            s.run(4 * 3600)
        s.set({"S1W.ForceLvl": 1.0})
        s.run(30)
        a = s.track("any", "{S1.Backup}")
        s.set({"S1W.LtMode": 2})
        s.run(1, warp=1)
        s.set({"S1W.LtMode": 0})
        s.run(120, warp=1)
        r.check("glitch%s: backup" % (" with a hanging high float" if hang else ""), False, a.x, not a.x)


def R9(s, r):
    """the totals go on counting after years"""
    s.set({"S1P2.Drv.OpMode": 0, "S1P3.Drv.OpMode": 0, "S1W.ForceLvl": 1.4})
    s.run(100)
    for a, b, x in (("RunHrs", "hrs", 3000.0), ("VolTotal", "vol", 400000.0), ("KwhTotal", "kwh", 60000.0)):
        try:
            s.set({"S1P1." + b: x})
        except (KeyError, ValueError):
            s.set({"S1P1." + a: x})                      # a build that counts in the output itself
    s.run(3600, warp=1)
    d = [s.v("S1P1.RunHrs") - 3000.0, s.v("S1P1.VolTotal") - 400000.0, s.v("S1P1.KwhTotal") - 60000.0]
    r.check("one hour more: run hours, m3, kWh", "about 1, > 60, > 8", [round(x, 2) for x in d], 0.98 < d[0] < 1.02 and d[1] > 60 and d[2] > 8)


def R10(s, r):
    """a low float that never makes: the backup does not run the pumps dry; a broken low float wire with a dead transmitter
    gives a call-out"""
    s.set({"S1W.LowFloatAt": -1.0, "S1W.SetLvl": 2.35, "S1W.InQ": 5.0})
    m = s.track("min", "{S1W.Level}")
    d = s.track("max", "{S1P1.DryCnt} + {S1P2.DryCnt} + {S1P3.DryCnt}")
    s.run(3 * 3600)
    r.check("lowest level, dry-run stops", ">= 0.32 m, 0", [round(m.x, 2), d.x], m.x >= 0.32 and d.x == 0)
    s = r.s = Offline()
    s.set({"S1W.InQ": 4.0, "S1W.LtMode": 2, "S1W.LfBroken": True})
    t = s.run(3 * 3600, "{S1.Alm[16]}")
    r.check("(the high float is still off)", False, s.v("S1W.HighFloat"), not s.v("S1W.HighFloat"))
    r.check("dead transmitter and broken wire: low float alarm (priority 1)", "within 35 min", t, t is not None and t <= 2100)
    s = r.s = Offline()
    s.set({"S1W.InQ": 5.0, "S1W.LtMode": 2})
    a = s.track("any", "{S1.Alm[16]}")
    s.run(6 * 3600)
    r.check("healthy floats, dead transmitter, 6 h: low float alarm", False, a.x, not a.x)


def R11(s, r):
    """Man pressed in the reverse run, then Start without a new speed: 100 %, not the 30 % of the reverse run"""
    s.set({"S1P2.Drv.OpMode": 0, "S1P3.Drv.OpMode": 0, "S1W.Rag[1]": 1.0, "S1W.RagSticky[1]": True, "S1W.SetLvl": 1.19, "S1W.InQ": 15.0})
    s.run(1800, "{S1P1_Rag.S_NO} == 4 and {S1P1.Rev} and {S1W.RunFb[1]}", warp=1)
    s.run(3, warp=1)
    s.set({"S1P1.Drv.OpMode": 1})
    s.run(20, warp=1)
    s.set({"S1P1.Drv.OpStart": True})
    s.run(20, warp=1)
    got = [s.v("S1W.RunFb[1]"), s.v("S1P1.Rev"), round(s.v("S1P1.SpdRef"))]
    r.check("20 s later: running, reverse, speed", [True, False, 100], got, got == [True, False, 100])


def F21(s, r):
    """NaN, + and - infinity and 3E38 written into every set value (Real): each keeps its last number, the program runs
    on, no member of the control becomes no number"""
    s.run(120)
    names, bad, worst = set_values(s), {}, []
    for n in names:
        for what, x in (("NaN", math.nan), ("+inf", math.inf), ("-inf", -math.inf), ("3E38", 3.0e38)):
            old = s.v(n)
            s.set({n: x})
            s.run(3, warp=10)
            if not abs(s.v(n) - old) <= 1e-3 * max(1.0, abs(old)):
                bad.setdefault(n, []).append(what)
                s.set({n: old})
    r.check("%d set values x 4: changed" % len(names), "none", "%d of them, e.g. %s" % (len(bad), list(bad.items())[:4]) if bad else "none", not bad)
    s.run(120)
    b = bad_values(s)
    r.check("120 s later: members of the control that are no number", "none", "%d, e.g. %s" % (len(b), b[:5]) if b else "none", not b)
    s = r.s = Offline()
    old = s.v("S1.LvlDuty")
    s.set({"S1.LvlDuty": math.nan})
    s.run(1, warp=1)
    s.restart()
    s.run(30)
    r.check("NaN into the duty level, then a restart: duty level", old, s.v("S1.LvlDuty"), abs(s.v("S1.LvlDuty") - old) < 1e-3)


def R8c(s, r):
    """a dip of 3 s that the voltage signal does not show: two or three pumps running together: no drive fault, they run again
    without a reset; one pump alone: its own fault, the next one runs"""
    for n, lvl in ((3, 2.3), (2, 1.9)):
        s = r.s = Offline()
        if n == 2:
            s.set({"S1P3.Drv.OpMode": 0})
        s.set({"S1W.ForceLvl": lvl})
        t = s.run(1800, "{S1.NRun} == %d" % n)
        s.run(20, warp=1)
        r.check("%d pumps run" % n, "within 1800 s", t, t is not None and s.v("S1.NRun") == n)
        s.set({"S1W.DipHid": True})
        s.run(3, warp=1)
        s.set({"S1W.DipHid": False})
        t = s.run(900, "{S1.NRun} == %d" % n, warp=2)
        f = [s.v("S1P%d.Drv.Fault" % p) for p in P3]
        r.check("%d pumps, dip 3 s: all run again, drive faults" % n, "within 900 s, none", [t, f], t is not None and not any(f))
    s = r.s = Offline()
    s.set({"S1W.InQ": 20.0})
    s.run(1200, "{S1.NRun} == 1")
    s.run(20, warp=1)
    p = [s.v("S1W.RunFb[%d]" % i) for i in P3].index(True) + 1
    s.set({"S1W.DipHid": True})
    s.run(3, warp=1)
    s.set({"S1W.DipHid": False})
    t = s.run(300, "{S1.NRun} == 1", warp=1)
    r.check("one pump alone: its fault, another runs", "fault, within 300 s", [s.v("S1P%d.Drv.Fault" % p), t], s.v("S1P%d.Drv.Fault" % p) and t is not None)


def R8d(s, r):
    """Pump02 pulls the supply down 5 s after each of its starts, the voltage signal does not show it: it is kept out, the others
    pump on; after a reset it runs again. The same dips without a link to a start keep no pump out"""
    s.set({"S1W.InQ": 40.0})
    n, t0 = 0, s.t
    while s.t < t0 + 6 * 3600:
        if s.run(1800, "{S1W.RunFb[2]} and {S1P2.St.RunSec} > 5", warp=2) is None:
            continue
        n += 1
        s.set({"S1W.DipHid": True})
        s.run(2, warp=1)
        s.set({"S1W.DipHid": False})
        if n > 20:
            break
    r.check("dips in 6 h", "1..4", n, 1 <= n <= 4)
    r.check("tripped, faults", "Pump02 alone", [[s.v("S1P%d.Drv.Tripped" % p) for p in P3], [s.v("S1P%d.Drv.Fault" % p) for p in P3]],
            [s.v("S1P%d.Drv.Tripped" % p) for p in P3] == [False, True, False] and not any(s.v("S1P%d.Drv.Fault" % p) for p in P3))
    r.check("Pump02: alarm 1; pumps running", "true, 2", [s.v("S1P2.Alm[1]"), s.v("S1.NRun")], s.v("S1P2.Alm[1]") and s.v("S1.NRun") == 2)
    r.check("overflow m3", "< 100", s.v("S1W.VolOvf"), s.v("S1W.VolOvf") < 100)
    s.set({"S1W.Therm[2]": True})
    s.run(60)
    s.set({"S1W.Therm[2]": False})
    s.run(1800)
    r.check("a thermal trip and its automatic reset leave it out", "true", s.v("S1P2.Drv.Tripped"), s.v("S1P2.Drv.Tripped"))
    s.s.restart()
    s.run(60)
    r.check("CPU restart: still out, and known to the station", "true, 2", [s.v("S1P2.Drv.Tripped"), s.v("S1.outIx")], s.v("S1P2.Drv.Tripped") and s.v("S1.outIx") == 2)
    s.set({"S1P2.OpReset": True})
    t = s.run(3600, "{S1W.RunFb[2]}")
    r.check("after the reset it runs", "within 1 h", t, t is not None)
    s = r.s = Offline()                                 # two dips just after a start, good runs in between: not in a row
    for k in range(2):
        s.set({"S1W.ForceLvl": 1.9})
        s.run(1800, "{S1.NRun} == 2", warp=1)
        s.run(3, warp=1)
        s.set({"S1W.DipHid": True})
        s.run(2, warp=1)
        s.set({"S1W.DipHid": False})
        s.run(1800, "{S1.NRun} == 2", warp=1)
        s.run(200, warp=1)
        s.set({"S1W.ForceLvl": 0.4})
        s.run(900, "{S1.NRun} == 0", warp=1)
    x = [s.v("S1P%d.Drv.Tripped" % p) for p in P3]
    r.check("two dips with good runs of 200 s in between: none kept out", "none", x, not any(x))
    s = r.s = Offline()
    s.set({"S1W.ForceLvl": 2.3})
    for k in range(6):
        s.run(1800, "{S1.NRun} == 3")
        s.run(60, warp=1)
        s.set({"S1W.DipHid": True})
        s.run(2, warp=1)
        s.set({"S1W.DipHid": False})
        s.run(60, warp=1)
    t = s.run(1800, "{S1.NRun} == 3")
    r.check("six dips 60 s after the last start: all three run", "within 1800 s", t, t is not None)
    s.set({"S1P1.MaxStarts": 0, "S1P2.MaxStarts": 0, "S1P3.MaxStarts": 0})
    for k in range(12):
        s.run(900, "{S1.NRun} == 2", warp=1)
        s.run(3, warp=1)
        s.set({"S1W.DipHid": True})
        s.run(2, warp=1)
        s.set({"S1W.DipHid": False})
        s.run(20, warp=1)
    s.run(1800, "{S1.NRun} >= 2")
    x = [s.v("S1P%d.Drv.Tripped" % p) for p in P3]
    r.check("a dip after every second start, whichever pump: at most one kept out, two run", "<= 1, >= 2", [x, s.v("S1.NRun")], sum(x) <= 1 and s.v("S1.NRun") >= 2)
    for g in (3.0, 10.0):
        s = r.s = Offline()
        s.set({"S1.TransferGap": g, "S1W.ForceLvl": 2.2})
        s.run(1800, "{S1.NRun} == 3")
        s.run(60, warp=1)
        a = s.track("edges", "{S1.Alm[15]}")
        s.set({"S1W.DipHid": True})
        s.run(3, warp=1)
        s.set({"S1W.DipHid": False})
        t = s.run(900, "{S1.NRun} == 3", warp=1)
        r.check("transfer gap %g s: alarm 15, all run again" % g, "yes, within 900 s", [len(a.x), t], len(a.x) > 0 and t is not None)


def R12b(s, r):
    """a welded contactor on the generator (one pump allowed): it turns, with current, and keeps the place: no second pump"""
    s.set({"S1W.InQ": 20.0, "S1W.MainsOff": True})
    s.run(3600, "{S1.NRun} == 1 and {S1P1.St.RunSec} + {S1P2.St.RunSec} + {S1P3.St.RunSec} > 20")
    p = [s.v("S1W.RunFb[%d]" % i) for i in P3].index(True) + 1
    s.set({"S1W.Weld[%d]" % p: True, "S1W.SetLvl": 0.7})
    s.run(120)
    s.set({"S1W.SetLvl": 1.5})
    m = s.track("max", "({S1W.Run[1]} or {S1W.Weld[1]}) + ({S1W.Run[2]} or {S1W.Weld[2]}) + ({S1W.Run[3]} or {S1W.Weld[3]})")
    s.run(3600)
    r.check("pumps on the generator at a time", 1, m.x, m.x == 1)
    r.check("the welded pump turns", True, s.v("S1W.RunFb[%d]" % p), s.v("S1W.RunFb[%d]" % p))


def R10b(s, r):
    """a low float that never makes AND a dead transmitter: the first dry stop ends the emptying, no pump locks, no overflow"""
    for q in (8.0, 40.0):
        s = r.s = Offline()
        s.set({"S1W.InQ": q, "S1W.LtMode": 2, "S1W.LowFloatAt": -1.0})
        h = s.track("edges", "{S1W.HighFloat} and {S1.Backup}")
        d = [s.track("edges", "{S1P%d.Alm[8]}" % p) for p in P3]
        a = s.track("any", "{S1.Alm[16]}")
        dry = s.track("max", "{S1W.Level} < 0.2 and {S1.NRun}")
        if q > 10:                       # two pumps come, and hold the well at the snore level as long as this inflow lasts; then both are dry
            s.run(3 * 3600)
            r.check("%g l/s: pumps running, level" % q, "2, no dry stop", [s.v("S1.NRun"), round(s.v("S1W.Level"), 2), sum(len(x.x) for x in d)], s.v("S1.NRun") == 2 and not sum(len(x.x) for x in d))
            s.set({"S1W.InQ": 8.0})
        s.run(24 * 3600)
        n = sum(len(x.x) for x in d)
        r.check("%g l/s: overflow m3, pumps locked" % q, "0, none", [round(s.v("S1W.VolOvf"), 1), [s.v("S1P%d.DryFault" % p) for p in P3]],
                s.v("S1W.VolOvf") < 0.1 and not any(s.v("S1P%d.DryFault" % p) for p in P3))
        r.check("%g l/s: dry stops for %d fillings" % (q, len(h.x)), "at most one a filling", n, len(h.x) >= 3 and n <= len(h.x) + 1)
        r.check("%g l/s: low float alarm" % q, True, a.x, a.x)


def R10c(s, r):
    """float backup with two pumps and the main partly shut: little current with a full well is not dry: no dry stop at the high
    float, no more overflow than the pumps cannot help"""
    for k, q in ((3.5, 25.0), (4.0, 24.0), (5.0, 25.0)):
        s = r.s = Offline()
        s.set({"S1W.InQ": q, "S1W.LtMode": 2, "S1W.MainK": k, "S1W.SetLvl": 2.35})
        n = s.track("edges", "{S1W.HighFloat} and ({S1P1.St.DryNew} or {S1P2.St.DryNew} or {S1P3.St.DryNew})")
        s.run(8 * 3600)
        r.check("main x %g, %g l/s: dry stops at the high float, pumps running" % (k, q), "0, 2", [len(n.x), s.v("S1.NRun")], not n.x and s.v("S1.NRun") == 2)


def R15(s, r):
    """a transmitter that was dead while pumps ran and comes back at the same reading: not frozen, no reset needed"""
    s.set({"S1W.InQ": 20.0})
    s.run(3600)
    for hold in (900, 5400):
        s.run(3600, "{S1.NRun} == 1")
        s.run(60)
        x = s.v("S1W.Level")
        s.set({"S1W.LtMode": 2})
        s.run(hold)
        s.run(3600, "{S1.NRun} == 0")
        s.set({"S1W.InQ": 0.0, "S1W.SetLvl": x, "S1W.LtMode": 0})
        a = s.track("any", "{S1.LtCode} == 2")
        s.run(1800)
        r.check("dead %d s, back at %.2f m: code, alarm 'frozen', level believed" % (hold, x), "0, False, True", [s.v("S1.LtCode"), a.x, s.v("S1.LevelOk")],
                s.v("S1.LtCode") == 0 and not a.x and s.v("S1.LevelOk"))
        s.set({"S1W.InQ": 20.0})


def F22(s, r):
    """every whole number and every Real of station 1, its pump and the clock written with values out of any range (an array
    index is made of some): the program runs on"""
    lv = [(n, t) for d in F22_DBS for n, a, t, ret in s.s.leaves(d)]
    jobs = [(n, v) for n, t in lv if t in ("INT", "DINT", "UINT", "UDINT") for v in (-1, 0, 33, 32767)]
    jobs += [(n, v) for n, t in lv if t in ("REAL", "LREAL") for v in (math.nan, -1e9, 3e38)]
    bad = []
    s.set({"S1W.InQ": 20.0})
    s.run(600)
    for n, v in jobs:
        try:
            old = s.v(n)
            s.set({n: v})
            s.run(2)
            s.set({n: old})
            s.run(1)
        except SclTrap as e:
            bad.append("%s = %s: %s" % (n, v, str(e)[:90]))
            s = r.s = Offline()
            s.set({"S1W.InQ": 20.0})
            s.run(300)
    r.check("%d writes: the program stopped at" % len(jobs), "none", bad[:8] + (["... %d" % len(bad)] if len(bad) > 8 else []), not bad)
    s = r.s = Offline()
    s.set({"S1P2.Drv.OpMode": 0, "S1P3.Drv.OpMode": 0, "S1W.InQ": 20.0, "S1P1.CapN": -5})
    s.run(3 * 3600, "{S1P1.CapLast} > 0")
    for x in (-1, 32767):
        s.set({"S1P2.Drv.OpMode": 2, "S1P3.Drv.OpMode": 2, "S1W.SetLvl": 0.8, "S1W.InQ": 0.0})
        s.run(900, "{S1.NRun} == 0")
        s.set({"S1W.ForceLvl": 2.3})
        s.run(900, "{S1.NRun} == 1", warp=1)
        s.set({"S1.Lead": x})
        t = s.run(900, "{S1.NRun} == 3")
        r.check("duty pump written with %d: three pumps come" % x, "within 900 s", t, t is not None)
        s.set({"S1W.ForceLvl": -1.0})
    for x in (0, 5):
        s = r.s = Offline()
        s.set({"S1W.ForceLvl": 1.6})
        s.run(900, "{S1.NRun} == 1", warp=1)
        s.set({"S1.Lead": x})
        t = s.run(600, "{S1.NRun} == 2", warp=1)
        r.check("duty pump written with %d at 1.6 m: the assist pump comes by level" % x, "within 600 s", t, t is not None)
        s.run(60, warp=1)
        s.set({"S2_Tlm.Id": x})
        s.run(400)
        r.check("telemetry number written with %d: station 2 still sends" % x, "age < 180 s", s.v("Net.Age[2]"), s.v("Net.Age[2]") < 180)
    r.check("number of capacity readings written with -5: the next reading comes", "1..10", s.v("S1P1.CapN"), 1 <= s.v("S1P1.CapN") <= 10)


def F24(s, r):
    """the run feedback of the pump in control missing for one tick and for 0.5 s: beside a twin without it; 2 s: the drive's fault"""
    for gap in (0.0001, 0.5, 2.0):
        q = [Offline(), Offline()]
        for x in q:
            x.set({"S1P2.Drv.OpMode": 0, "S1P3.Drv.OpMode": 0, "S1W.InQ": 28.0})
            x.warp(1)
            x.run(6000, "{S1_Spd.S_NO} == 3")
            x.run(600)
        n = "one tick" if gap < 0.1 else "%g s" % gap
        n0 = [x.v("S1P1.Starts") for x in q]
        q[1].set({"S1W.RunGap[1]": gap})
        off, phase = 0.0, set()
        for _ in range(3000):
            q[0].run(0.1)
            q[1].run(0.1)
            off = max(off, abs(q[0].v("S1P1.SpdRef") - q[1].v("S1P1.SpdRef")))
            phase.add(q[1].v("S1_Spd.S_NO"))
        got = [round(off, 2), sorted(phase), q[1].v("S1P1.Starts") - n0[1], q[1].v("S1P1.Drv.Fault")]
        if gap < 1:
            r.check(n + ": speed off the twin %, phases, starts counted, fault", "< 1, [3], 0, False", got, off < 1 and phase == {3} and got[2] == 0 and not got[3])
        else:
            r.check(n + ": the drive's fault", True, got[3], got[3])


def F25(s, r):
    """the capacity baseline written to 0 after its ten measurements: it is measured again, and a rag then gives the capacity warning"""
    s.set({"S1W.InQ": 12.0})
    s.warp(10)
    t = s.run(90000, "{S1P2.CapN} >= 12")
    r.check("twelve measurements, a baseline, l/s", "> 30", s.v("S1P2.CapBase"), t is not None and s.v("S1P2.CapBase") > 30)
    s.set({"S1P2.CapBase": 0.0})
    t = s.run(90000, "{S1P2.CapBase} > 0.1")
    r.check("a baseline again, l/s", "> 30", s.v("S1P2.CapBase"), t is not None and s.v("S1P2.CapBase") > 30)
    s.set({"S1W.Rag[2]": 0.4})
    t = s.run(90000, "{S1P2.Alm[6]} or {S1P2.Alm[5]}")
    r.check("capacity warning with the rag", True, t is not None, t is not None)


def F26(s, r):
    """the number of capacity readings is an index: written with 32760, or grown to it in some years, it stays below 32767 and the program runs on"""
    s.set({"S1W.InQ": 12.0})
    s.warp(10)
    s.run(90000, "{S1P2.CapN} >= 11")
    s.set({"S1P1.CapN": 32760, "S1P2.CapN": 32760, "S1P3.CapN": 32760})
    n0 = s.v("S1P2.Starts")
    s.run(40000)
    n, k = [s.v("S1P%d.CapN" % i) for i in (1, 2, 3)], s.v("S1P2.Starts") - n0
    r.check("numbers of readings 11 h later, starts of pump 2 in between", "all 1 .. 32766, 8 or more", [n, k], all(1 <= x <= 32766 for x in n) and k >= 8)
    r.check("baseline and capacity %", "> 30, 80 .. 120", [s.v("S1P2.CapBase"), s.v("S1P2.CapPct")], s.v("S1P2.CapBase") > 30 and 80 <= s.v("S1P2.CapPct") <= 120)


def F27(s, r):
    """a capacity baseline written with a number that is one, but far from the pump: measured again, no alarm that stays and no warning that is dead"""
    for x in (9000.0, 0.2, 110.0, 9.0):
        s = r.s = Offline()
        s.set({"S1W.InQ": 12.0})
        s.warp(10)
        s.run(90000, "{S1P2.CapN} >= 11")
        s.set({"S1P2.CapBase": x})
        s.run(60)
        r.check("%g l/s written: capacity alarm or warning" % x, "none", [s.v("S1P2.Alm[5]"), s.v("S1P2.Alm[6]")], not s.v("S1P2.Alm[5]") and not s.v("S1P2.Alm[6]"))
        t = s.run(90000, "{S1P2.CapBase} > 25 and {S1P2.CapBase} < 45")
        r.check("... a baseline of its own again, l/s", "25 .. 45", s.v("S1P2.CapBase"), t is not None)
        s.set({"S1W.Rag[2]": 0.4})
        t = s.run(90000, "{S1P2.Alm[6]} or {S1P2.Alm[5]}")
        r.check("... capacity warning with a rag", True, t is not None, t is not None)


def F23(s, r):
    """every BOOL input of the drives, transmitters and level controllers written ONCE from outside: none keeps it (the
    operator's inputs aside); Local on a running pump, Sim, a permissive: the station pumps on and the pump stops at the low float"""
    s.set({"S1W.InQ": 20.0, "S1W.SetLvl": 1.15})
    t = s.run(3000, "{S1P1.St.RunSec} > 60 and {S1.NRun} == 1")
    r.check("a pump runs", "within 3000 s", t, t is not None)
    n, bad = s.s.stay()
    r.check("BOOL inputs that keep a write, of %d" % n, "none", bad[:20], not bad and n > 100)
    m, num = s.s.stay(("REAL", "INT"))
    wired = [x for x in num if re.search(r"\.(FbTime|FbLoss|RampUp|RampDn|SpdMin|SpdMax|MaxStarts|RawLo|RawHi|EuLo|EuHi|TrkVal)$", x)]
    r.check("numbers assigned by the program that keep a write, of %d" % m, "none", wired[:20], not wired)
    r.note("parameters a client can change for good: " + ", ".join(sorted({x.split(".")[-1] for x in num})))
    for pin, x in (("LocRem", False), ("Sim", True), ("Perm4", False)):
        s = r.s = Offline()
        s.set({"S1W.InQ": 20.0, "S1W.SetLvl": 1.15})
        s.run(3000, "{S1P1.St.RunSec} > 60 and {S1.NRun} == 1")
        s.set({"S1P1.Drv." + pin: x})
        top, n0 = s.track("max", "{S1W.Level}"), s.v("S1P1.Starts")
        s.run(2 * 3600)
        r.check("%s written once: highest level in 2 h, pump 1 starts again" % pin, "< 1.3 m, yes", [round(top.x, 2), s.v("S1P1.Starts") > n0], top.x < 1.3 and s.v("S1P1.Starts") > n0)
        s.set({"S1W.ForceLvl": 0.05})
        s.run(60)
        r.check("%s, then no water: pumps that run" % pin, 0, s.v("S1.NRun"), s.v("S1.NRun") == 0)


class Shot:
    """the whole state of the program, put back in microseconds"""
    def __init__(self, sim):
        self.s, lv = sim, list(sim.leaves())
        self.a = min(a for _, a, _, _ in lv)
        self.n = max(a for _, a, _, _ in lv) + 8 - self.a
        self.b, self.t = ctypes.string_at(self.a, self.n), sim.now

    def back(self):
        ctypes.memmove(self.a, self.b, self.n)
        self.s.lib.sim_now()[0] = self.t




def L1(s, r, dbs=("S1",)):
    """a client's write (NaN, infinity) lands between two statements of the cycle, into every Real of station 1, its
    transmitter and its level controller, at 24 places each: no speed reference may be none, and three cycles later no number at all (but the written one, if it is only stored), and the pumps asked for stay the same"""
    s = r.s = Offline(midwrite=True)
    s.set({"S1W.InQ": 45.0, "S1W.SetLvl": 1.3})
    t = s.run(3000, "{S1.NRun} == 2 and {S1.SnoSpd} == 3")
    s.run(120)
    q = s.s
    lv = [(n, a, ty) for d in dbs for n, a, ty, ret in q.leaves(d) if ty in ("REAL", "LREAL")]
    own = {n for n, a, ty in lv if re.search(r"Ovf\[|OvfVolNow|Yday|rTot|rOvf|SetClock|Hist|capFirst|sorted|keepV|\.DurS|OvfStart|smp[LQ]|Net\.Rx|_Tlm\.last|LIC\.SpExt", n)}   # stored or sent, not used
    out = [(n, a, ("e", ty)) for n, a, ty in lv if "rOvf[" not in n]
    shot, rnd, writes, bad = Shot(q), random.Random(7), 0, {}
    steps = q.cycle_write(None, 0, -1)
    q.cycle(2)
    ref = [q[x] for x in ("S1.ReqMask", "S1.LtCode", "S1.State")]
    none = {n for n, b, u in out if not math.isfinite(q.read(b, u, 0))}
    for n, a, ty in lv:
        for x in (math.nan, math.inf):
            for k in range(24):
                at = rnd.randrange(steps)
                shot.back()
                q.cycle_write(n, x, at)
                q.cycle(1)
                writes += 1
                w = [o for o, b, u in out if o != n and o.endswith(".SpdRef") and not math.isfinite(q.read(b, u, 0))]
                q.cycle(2)
                w += [o for o, b, u in out if o not in none and not (o == n and n in own) and not math.isfinite(q.read(b, u, 0))]
                got = [q[x] for x in ("S1.ReqMask", "S1.LtCode", "S1.State")]
                if got != ref:
                    w.append("pumps, transmitter code, state %s, were %s" % (got, ref))
                if w:
                    bad.setdefault(n, [0, x, at, w[:3]])[0] += 1
    r.check("two pumps on level control", "within 3000 s", t, t is not None)
    r.check("%d writes in a cycle of %d statements: values that spread or stay, or a pump that stops" % (writes, steps), "none",
            ["%s: %d times, first %s at %d: %s" % (n, *b) for n, b in list(bad.items())[:12]] + (["... %d values" % len(bad)] if len(bad) > 12 else []), not bad)
    if dbs != ("S1",):
        return
    lost = []
    for tag in ("S1.OpPdNow", "S1.OpReset", "S1P1.OpReset"):
        for k in range(200):
            shot.back()
            at = rnd.randrange(steps)
            if tag == "S1.OpPdNow":
                ok = "S1.PdReq"
            else:                                           # the reset must clear a latch
                ok = None
                s.set({"S1.frozen": True} if tag == "S1.OpReset" else {"S1P1.ThLock": True})
            if q.cycle_write(tag, True, at) <= at:
                continue                                    # this cycle was shorter: not written
            q.cycle(2)
            done = s.v(ok) if ok else not s.v("S1.frozen") if tag == "S1.OpReset" else not s.v("S1P1.ThLock")
            if not done:
                lost.append((tag, at))
    r.check("600 operator presses that land in the middle of a cycle: lost", "none", lost[:5], not lost)


def L1b(s, r):
    """as L1, into a pump with its drive, the floats, the telemetry, the clock"""
    L1(s, r, ("S1P1", "S1_FltT", "S1_Tlm", "G", "Net", "Unit"))


def L2(s, r):
    """windows parked at 1E12 s (start limit, thermal trips, cleanings): no pump has started or tripped yet, so the pumps run"""
    for name, tag in (("start window", "StartWin"), ("thermal window", "ThWin"), ("cleaning window", "RagWin")):
        s = r.s = Offline()
        s.set({"S1P%d.%s" % (p, tag): 1.0e12 for p in P3})
        s.set({"S1W.InQ": 20.0, "S1W.SetLvl": 1.15})
        t = s.run(1800, "{S1.NRun} >= 1")
        r.check("%s 1E12: a pump starts" % name, "within 1800 s", t, t is not None)
        r.check("%s 1E12: starts counted, trips counted, cleanings" % name, "<= 1, 0, 0", [s.v("S1P1.StartsHour"), s.v("S1P1.ThTripsWin"), s.v("S1P1.RagCycles")],
                s.v("S1P1.StartsHour") <= 1 and s.v("S1P1.ThTripsWin") == 0 and s.v("S1P1.RagCycles") == 0)


def L3(s, r):
    """totals of the day at the real tick (0.1 s, no warp) against the same sums in double precision: 2 h near the end of a day"""
    names = {"S1.VolToday": 2400.0, "S1.KwhToday": 260.0, "S1.InToday": 2400.0, "S1.RunHToday": 40.0, "S1P1.VolToday": 1200.0, "S1P1.KwhToday": 130.0, "S1P1.RunHrsToday": 20.0}
    mem = {"S1.VolToday": "S1.dVol", "S1.KwhToday": "S1.dKwh", "S1.InToday": "S1.dIn", "S1.RunHToday": "S1.dRunH", "S1P1.VolToday": "S1P1.dVol", "S1P1.KwhToday": "S1P1.dKwh",
           "S1P1.RunHrsToday": "S1P1.dHrs"}
    s.set({"S1W.InQ": 25.0, "S1P2.Drv.OpMode": 0, "S1P3.Drv.OpMode": 0})
    t = s.run(1800, "{S1P1.St.RunSec} > 60")
    s.warp(1)
    have = {n for d in ("S1", "S1P1") for n, *_ in s.s.leaves(d)}
    for n, v in names.items():
        s.set({mem[n] if mem[n] in have else n: v})
    s.s.cycle(1)
    start, sums = {n: s.v(n) for n in names}, dict.fromkeys(names, 0.0)
    for _ in range(72000):
        s.s.cycle(1)
        run = s.v("S1P1.St.Running")
        sums["S1.VolToday"] += s.v("S1.Flow") * 1e-4
        sums["S1.KwhToday"] += s.v("S1P1.St.Kw") / 36000
        sums["S1.InToday"] += s.v("S1.Inflow") * 1e-4 if s.v("S1.InflowOk") else 0.0
        sums["S1.RunHToday"] += run / 36000
        sums["S1P1.VolToday"] += s.v("S1P1.St.FlowShare") * 1e-4
        sums["S1P1.KwhToday"] += s.v("S1P1.St.Kw") / 36000
        sums["S1P1.RunHrsToday"] += run / 36000
    r.check("one pump runs", "within 1800 s", t, t is not None)
    for n in names:
        got, want = s.v(n) - start[n], sums[n]
        r.check("%s, 2 h from %g: error" % (n, names[n]), "<= 0.1 %% of %.4g" % want, "%.2f %%" % (100 * (got / want - 1)), abs(got / want - 1) <= 0.001)


def L4(s, r):
    """a finite number far out of its range (+-1E11) in the memory of a time or of a measured value: the station pumps again and
    the pump comes back within 20 min (alarm times, delays, dry-run wait, voltage gone, baseline, the clock of the tick)"""
    tags = ["S1.onS", "S1.offS", "S1.dipS", "S1.stS", "S1.pvS", "S1.stormS", "S1.supS", "S1.stabS", "S1.relS", "S1.pdS", "S1.spdS", "S1.smpS", "S1.bkOffS", "S1.lfS", "S1.badS", "S1.mtLowS",
            "S1.mtOkS", "S1.conS", "S1.frzS", "S1.frzA", "S1P1.RestS", "S1P1.runS", "S1P1.dryS", "S1P1.ragS", "S1P1.drvS", "S1P1.seqS", "S1P1.CapBase", "Unit.acc", "G.Dts", "S1.LIC.spAcc",
            "S1.LIC.iAcc", "S1.LT.filt"]
    s = r.s = Offline()
    s.set({"S1P2.Drv.OpMode": 0, "S1P3.Drv.OpMode": 0, "S1W.InQ": 0.0, "S1W.SetLvl": 0.7})
    s.run(1200)
    shot, bad = Shot(s.s), []
    for n in tags:
        for x in (1e11, -1e11, math.nan):
            shot.back()
            s.set({n: x})
            s.s.cycle(1)
            s.set({"S1W.InQ": 20.0, "S1W.SetLvl": 1.15})
            t = s.run(1200, "{S1.NRun} == 1 and {S1.LevelOk} and {S1W.Meter} > 10")
            if t is None:
                bad.append("%s := %g" % (n, x))
    r.check("%d values written: no pump after 20 min above the start level" % (3 * len(tags)), "none", bad, not bad)


def L5(s, r):
    """whole numbers (indices are made of some) written between two statements of the cycle: the program runs on"""
    s = r.s = Offline(midwrite=True)
    s.run(30)
    q, rnd, steps, bad, n = s.s, random.Random(6), s.s.cycle_write(None, 0, -1), {}, 0
    shot = Shot(q)
    ints = [m for m, a, t, u in q.leaves() if t in ("INT", "DINT") and not re.search(r"\[(?!0\]|1\]|1,1\])[^\]]*\]", m)]
    ptr = [m for m in ints if re.search(r"Ptr$|LogN$|Idx$|Hour$|\.\w*N$|\.k\w$", m)]
    for m, k in [(m, 1500 if m == "G.Hour" else 150) for m in ptr] + [(m, 4) for m in ints if m not in ptr]:
        for x in (-1, 32767):
            for _ in range(k):
                shot.back()
                at = rnd.randrange(steps)
                n += 1
                try:
                    q.cycle_write(m, x, at)
                    q.cycle(1)
                except SclTrap as e:
                    bad.setdefault(m, "%s := %d at %d: %s" % (m, x, at, e))
    r.check("%d writes into %d numbers, %d of them indices by name; stops" % (n, len(ints), len(ptr)), [], list(bad.values())[:12], not bad)


TESTS = ["F%d" % i for i in range(1, 28)] + "L1 L1b L2 L3 L4 L5 R1 R2 R3 R4 R5 R6 R7 R8 R8b R8c R8d R9 R10 R10b R10c R11 R12 R12b R13 R14 R15".split()


F22_DBS = ["G", "Net", "Unit", "S1", "S1_Sup", "S1_Pd", "S1_Spd", "S1_Flt", "S1_FltT", "S1_Tlm", "S1P1", "S1P1_Rag", "S1W"]


def tags():
    """the whole numbers and Reals of F22 with their types, for test_faults.ps1 (fault_tags.txt)"""
    s = Offline()
    for d in F22_DBS:
        for n, a, t, ret in s.s.leaves(d):
            if t in ("INT", "DINT", "UINT", "UDINT", "REAL", "LREAL") and not n.endswith(".t0"):   # t0: the simulator's own part of a timer, not in TIA
                print(n, t)


def one(n):
    t0 = time.time()
    s = Offline()
    r = R(s)
    try:
        globals()[n](s, r)
    except SclTrap as e:
        r.check("the program runs on", "yes", "STOP: %s" % e, False)
    w = r.s.s.warnings()
    ok = bool(r.c) and all(c["ok"] for c in r.c)
    return {"test": n, "doc": " ".join(globals()[n].__doc__.split()), "where": "offline (sclsim.py), not a CPU", "pass": ok, "checks": r.c, "notes": r.n, "warnings": w,
            "wall_s": round(time.time() - t0, 1)}


def main():
    if sys.argv[1:] == ["--tags"]:
        return tags()
    global SRC
    a = sys.argv[1:]
    if "--src" in a:
        i = a.index("--src")
        SRC = os.environ["PUMPSTN_SRC"] = a[i + 1]
        del a[i:i + 2]
    out = pathlib.Path(os.environ.get("PUMPSTN_RES", HERE / "results" / "offline"))
    if not a:
        for n in TESTS:
            print("%-4s %s" % (n, " ".join(globals()[n].__doc__.split())))
        return 0
    names = TESTS if a == ["all"] else a
    Offline()                                      # compile once
    out.mkdir(parents=True, exist_ok=True)
    fail = 0
    with ProcessPoolExecutor(min(6, len(names))) as ex:
        for d in ex.map(one, names):
            (out / (d["test"] + ".json")).write_text(json.dumps(d, indent=1, default=str) + "\n")
            print("%s %s  (%s s)" % (d["test"], "PASS" if d["pass"] else "FAIL", d["wall_s"]))
            for c in d["checks"]:
                print("   %s %s: expected %s, got %s" % ("ok " if c["ok"] else "BAD", c["check"], c["expected"], c["got"]))
            for x in d["notes"] + d["warnings"]:
                print("       " + str(x))
            fail += not d["pass"]
    return 1 if fail else 0


SRC = os.environ.get("PUMPSTN_SRC", SRC)
if __name__ == "__main__":
    sys.exit(main())
