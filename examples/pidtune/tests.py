#!/usr/bin/env python3
"""Tests of the PID tuner: T1..T14 of the task, G1..G17 (faults other builds held), X.. (more of the same kind),
Y.., Z.. (found by a second reader of the finished blocks), L1..L5 (a client's write in the middle of a cycle, times at 1 ms),
D1..D5 (dead time long against the lag: the PID rule would swing up).

    python3 tests.py                     # list
    python3 tests.py all | T1 G3 ...     # results as results/offline/<test>.json

OFFLINE: the sources run in the skill's scripts/sclsim.py, not on a CPU. Every test starts from a fresh program.
Times are model seconds; one cycle is 0.1 s and every cycle is looked at."""
import ctypes, json, math, os, pathlib, re, sys, tempfile, time
from concurrent.futures import ProcessPoolExecutor

HERE = pathlib.Path(__file__).resolve().parent
for _d in (HERE.parents[1] / "scripts", HERE.parents[1] / "skill" / "scripts"):      # the skill's scripts folder
    sys.path.insert(0, str(_d))
from sclsim import Sim, SclTrap                                              # noqa: E402

SRC = os.environ.get("PIDTUNE_SRC", str(HERE / "src"))
NUM = {"A": 1, "B": 2, "C": 3, "T1": 4, "T2": 5}
NAN, INF = math.nan, math.inf


def rnd(v):
    if isinstance(v, float):
        return float("%.5g" % v) if math.isfinite(v) else str(v)
    if isinstance(v, (list, tuple)):
        return [rnd(x) for x in v]
    return v


class Bench:
    """one loop of a fresh program; g / p read and write the tuner's core, pid the controller, pl the plant"""

    def __init__(self, loop="A", settle=60, dt=0.1):
        self.dt = dt
        self.s = Sim(SRC, dt=dt)
        self.checks, self.notes, self.data = [], {}, {}
        self.tr = None
        self.use(loop)
        self.run(settle)

    def use(self, loop):
        self.L = loop
        self.dh = loop.startswith("T")
        n = loop[1:]
        self.sig = (("DH.TE%s" % ("1" if n == "1" else "2A"), "DH.DHW_SP" if n == "1" else "DH.HEAT_SP", "DH.TV" + n) if self.dh
                    else tuple("PID_%s.%s" % (loop, k) for k in ("Pv", "Sp", "Out")))

    def fresh(self, loop="A", settle=60):
        """a new program, the checks go on"""
        self.s = Sim(SRC, dt=self.dt)
        self.tr = None
        self.use(loop)
        self.run(settle)

    def g(self, n):
        return self.s["T_%s.Core.%s" % (self.L, n)]

    def p(self, n, v):
        self.s["T_%s.Core.%s" % (self.L, n)] = v

    def pid(self, n, v=None):
        if v is None:
            return self.s["PID_%s.%s" % (self.L, n)]
        self.s["PID_%s.%s" % (self.L, n)] = v

    def pl(self, n, v):
        self.s["PL_%s.%s" % (self.L, n)] = v

    def step(self):
        return self.g("Step")

    def clear(self):
        self.tr = []

    def run(self, secs, until=None):
        """secs, or until the condition is true: the seconds it took, None = never"""
        for k in range(max(1, round(secs / self.dt))):
            self.s.cycle(1)
            if self.tr is not None:
                self.tr.append((*(self.s[x] for x in self.sig), self.g("Step"), self.g("Drv")))
            if until and until():
                return round((k + 1) * self.dt, 1)
        return None

    def test(self, most=2500):
        self.p("OpStart", True)
        self.run(0.5)
        self.run(most, lambda: self.step() in (0, 4, 9))
        return self.step()

    def relay(self, cycles=1):
        self.p("OpStart", True)
        self.run(0.5)
        if self.run(600, lambda: self.step() == 3 and self.g("Cycle") >= cycles) is None:
            raise RuntimeError("no swing: step %s, reason %s, refused %s" % (self.step(), self.g("Reason"), self.g("Refused")))
        self.run(3)

    def high(self):
        """on to the high half of the relay"""
        self.run(200, lambda: self.g("Drv") and self.g("Val") > self.g("Out0") + 1)

    def tune(self):
        return [self.pid(k) for k in ("Kp", "Ti", "Td")]

    def spstep(self, tag, size, secs, keep=None, wide=0.5):
        """set value step: overshoot in % of it, s until inside +-wide for good, peak to peak in the last third"""
        self.clear()
        self.run(2)
        self.s[tag] = self.s[tag] + size
        self.run(secs)
        t = self.tr[20:]
        sp = t[-1][1]
        out = [i for i, x in enumerate(t) if abs(x[0] - sp) > wide]
        tail = [x[0] for x in t[-len(t) // 3:]]
        if keep:
            self.data[keep] = [[round(i / 10, 1), *(round(x, 3) for x in t[i][:3])] for i in range(0, len(t), 10)]
        return max(0.0, max(x[0] for x in t) - sp) / size * 100, (out[-1] + 1) / 10 if out else 0.0, max(tail) - min(tail)

    def check(self, what, got, lo, hi=None):
        """got == lo, or lo <= got <= hi"""
        ok = got == lo if hi is None else (lo <= got <= hi)
        self.checks.append({"check": what, "expected": rnd(lo) if hi is None else "%s to %s" % (rnd(lo), rnd(hi)), "got": rnd(got), "ok": bool(ok)})

    def result(self, ku, tu):
        self.check("Ku", self.g("Ku"), *ku)
        self.check("Tu, s", self.g("Tu"), *tu)
        self.notes.update({k: self.g(k) for k in ("Amp", "Hz", "Dz", "PKp", "PTi")})

    def ended(self, reason, out=None):
        self.check("step", self.step(), 9)
        self.check("reason", self.g("Reason"), reason)
        self.check("not driven any more, not running", [self.g("Drv"), self.g("Running")], [False, False])
        if not self.dh:
            self.check("Kp, Ti, Td untouched", self.tune(), [2.0, 120.0, 0.0])
        if out is not None:
            e = max(k for k, x in enumerate(self.tr) if x[4])
            self.check("output handed back at, %", self.tr[e][2], out - 0.01, out + 0.01)

    def bad(self):
        """members of the example that are no number (without RUNTIME's own memory)"""
        # not counted: the loop data (Par; the tuner works with its own copies, Lim), SpExt (read in Cas only)
        return [n for n, a, t, r in self.s.leaves() if t in ("REAL", "LREAL") and not n.lower().endswith((".mem", ".rtmem")) and "_%s.par." % self.L.lower() not in n.lower() and "core.par." not in n.lower() and not n.endswith(".SpExt")
                and not abs(self.s[n]) <= 1.0e12]


# ------------------------------------------------------------------------------------------------- the task's tests
def one_test(loop):
    b = Bench(loop)
    b.clear()
    b.check("last step", b.test(), 4)
    st = [x[3] for x in b.tr]
    b.check("steps in order", [x for i, x in enumerate(st) if i == 0 or st[i - 1] != x], [0, 1, 2, 3, 4])
    b.result((5.5, 11), (36, 56))
    b.check("lowest PV, %", min(x[0] for x in b.tr), 45, 55)
    b.check("highest PV, %", max(x[0] for x in b.tr), 45, 55)
    b.check("duration, s", b.g("RunS"), 0, 600)
    return b


def T1():
    """model A: steps in order, Ku, Tu, PV within 5 %, under 10 min"""
    return one_test("A")


def T2():
    """model B"""
    b = Bench("B")
    b.check("last step", b.test(), 4)
    b.result((1.9, 3.8), (17, 27))
    return b


def T3():
    """no jump at the start and at the end, tuning untouched"""
    b = Bench()
    b.clear()
    b.check("last step", b.test(), 4)
    b.run(30)
    t, out0 = b.tr, b.g("Out0")
    i, e = min(k for k, x in enumerate(t) if x[4]), max(k for k, x in enumerate(t) if x[4])
    b.check("first move of the output, %", abs(t[i][2] - t[i - 1][2]), 9.9, 10.1)
    b.check("last driven output minus Out0, %", t[e][2] - out0, -0.001, 0.001)
    b.check("first output of the PID minus Out0, %", t[e + 1][2] - out0, -1, 1)
    b.check("largest move in a cycle in the 30 s after, %", max(abs(x[2] - y[2]) for x, y in zip(t[e + 1:], t[e + 2:])), 0, 1)
    b.check("Kp, Ti, Td", b.tune(), [2.0, 120.0, 0.0])
    b.check("mode Auto, not tracked", [b.pid("OpMode"), b.pid("TrkOn")], [2, False])
    return b


def tuned(rule):
    b = Bench()
    b.p("Rule", rule)
    b.check("last step", b.test(), 4)
    want = [b.g(k) for k in ("PKp", "PTi", "PTd")]
    b.p("OpApply", True)
    b.run(0.5)
    b.check("in the controller", rnd(b.tune()), rnd(want))
    b.notes.update(Kp=want[0], Ti=want[1], Td=want[2])
    b.run(600)
    return b, b.g("Tu")


def after(b, over, inside):
    o, ins, tail = b.spstep("PID_A.OpSp", 10, 700, "after")
    b.check("overshoot, % of the step", o, 0, over)
    b.check("s until inside +-0.5 % for good", ins, 0, inside)
    b.check("peak to peak at the end, %", tail, 0, 0.5)
    return b


def T4():
    """calm PI applied on model A, set value step of 10 %"""
    b, tu = tuned(1)
    return after(b, 5, 6 * tu)


def T5():
    """fast PI applied on model A, set value step of 10 %"""
    b, tu = tuned(2)
    return after(b, 25, 3 * tu)


def T5b():
    """PID rule applied on model A, set value step of 10 %"""
    b, tu = tuned(3)
    b.check("Td = Tu / 6.3, s", b.pid("Td"), tu / 6.3 - 0.01, tu / 6.3 + 0.01)
    return after(b, 25, 6 * tu)


def T6():
    """model B before (2.0 / 120 s) and after calm PI: the set value step of 10 %"""
    b = Bench("B")
    o, ins, _ = b.spstep("PID_B.OpSp", 10, 400, "before")
    b.check("overshoot before, % of the step", o, 15, 35)
    b.notes["inside before, s"] = ins
    b.pid("OpSp", 50.0)
    b.run(600)
    b.check("last step", b.test(), 4)
    b.p("OpApply", True)
    b.run(600)
    b.notes.update(Kp=b.pid("Kp"), Ti=b.pid("Ti"))
    o, ins, tail = b.spstep("PID_B.OpSp", 10, 400, "after")
    b.check("overshoot after, % of the step", o, 0, 5)
    b.check("peak to peak at the end, %", tail, 0, 0.5)
    b.notes["inside after, s"] = ins
    return b


def T7():
    """plant gain x 5: a result with a fifth of Ku; x 8: PV guard within 1 s"""
    b = Bench()
    b.p("OpStart", True)
    b.run(5)
    b.pl("GF", 5.0)
    b.run(1500, lambda: b.step() in (0, 4, 9))
    b.check("x 5: last step", b.step(), 4)
    b.check("x 5: Ku", b.g("Ku"), 1.0, 2.0)
    b.notes["x 5: half swing, %"] = b.g("Amp")
    b.fresh()
    b.clear()
    b.relay()
    b.pl("GF", 8.0)
    b.run(1000, lambda: b.step() != 3)
    b.run(1)
    b.ended(3, b.g("Out0"))
    x = min(k for k, v in enumerate(b.tr) if abs(v[0] - v[1]) > 10)
    b.check("s from the crossing to the hand-back", (max(k for k, v in enumerate(b.tr) if v[4]) - x) / 10, 0, 1)
    return b


def T8():
    """stuck valve (gain 0): time-out, TMax set to 240 s for the test"""
    b = Bench()
    b.s["T_A.Par.TMax"] = 240.0
    b.pl("GF", 0.0)
    b.clear()
    b.test()
    b.run(1)
    b.ended(4, b.g("Out0"))
    b.check("s to the time-out", b.g("RunS"), 239, 241)
    return b


def T9():
    """Abort; then Man with a manual output of 40 % in the test, the output 0, 1 and 2 cycles after the mode"""
    b = Bench()
    b.clear()
    b.relay()
    b.p("OpAbort", True)
    b.run(1)
    b.ended(1, b.g("Out0"))
    for k in range(3):
        b.fresh()
        b.clear()
        b.relay()
        b.pid("OpMode", 1)
        if k:
            b.run(0.1 * k)
        b.pid("OpOut", 40.0)
        b.run(5)
        b.ended(5)
        b.check("output %d cycles after the mode: output, mode" % k, [b.pid("Out"), b.pid("OpMode")], [40.0, 1])
    b.fresh()
    b.relay()
    b.pid("OpMode", 1)
    b.run(5)
    b.check("Man without an output: that of before the test, %", b.pid("Out"), b.g("Out0") - 0.01, b.g("Out0") + 0.01)
    return b


def T10():
    """PV bad in the test: the controller's own action (safe output 0)"""
    b = Bench()
    b.clear()
    b.relay()
    b.pl("BadOn", True)
    b.run(1)
    b.ended(2)
    b.check("output, forced", [b.pid("Out"), b.pid("Forced")], [0.0, True])
    return b


def T11():
    """noise of +-0.3 % on the PV"""
    b = Bench()
    b.pl("Noise", 0.3)
    b.run(120)
    b.check("last step", b.test(), 4)
    b.check("noise measured, %", b.g("Noise"), 0.2, 0.4)
    b.check("hysteresis / noise", b.g("Hz") / b.g("Noise"), 2.99, 3.01)
    b.check("shortest half cycle, s", b.g("HalfMin"), 10, 100)
    b.result((5.5 * 0.75, 11 * 1.25), (36 * 0.75, 56 * 1.25))
    return b


def T12():
    """output at 95 %: d cut to 5 %; at 99 %: refused; direct acting loop; Undo; result and proposal over a restart"""
    b = Bench()
    b.pid("OpSp", 95.0)
    b.run(1500)
    b.check("95 %: last step", b.test(), 4)
    b.check("d, %", b.g("Dz"), 4.8, 5.2)
    b.pid("OpSp", 99.0)
    b.run(1500)
    b.p("OpDiscard", True)
    b.run(1)
    b.p("OpStart", True)
    b.run(2)
    b.check("99 %: step, refused", [b.step(), b.g("Refused")], [0, 14])
    c = one_test("C")
    b.checks += [{**x, "check": "direct acting: " + x["check"]} for x in c.checks]
    b.fresh()
    b.test()
    old = [b.g(k) for k in ("Ku", "Tu", "PKp", "PTi")]
    b.s.restart()
    b.run(60)
    b.check("after a restart: Ku, Tu, Kp, Ti proposed; still to apply", [rnd([b.g(k) for k in ("Ku", "Tu", "PKp", "PTi")]), b.g("Fresh")], [rnd(old), True])
    b.p("OpApply", True)
    b.run(1)
    b.check("applied Kp", b.pid("Kp"), old[2] - 1e-4, old[2] + 1e-4)
    b.s.restart()
    b.run(60)
    b.check("after another restart: Kp in use, a way back", [rnd(b.pid("Kp")), b.g("CanUndo")], [rnd(old[2]), True])
    b.p("OpUndo", True)
    b.run(1)
    b.check("Undo", b.tune(), [2.0, 120.0, 0.0])
    return b


def T13():
    """district heating with dead time (3 s and 10 s added in the wiring): both loops tuned, applied, set value steps of 5 K"""
    b = Bench("T1", 1500)
    for l, sp in (("T1", "DH.DHW_SP"), ("T2", None)):
        b.use(l)
        pb = "DH.DHW_PID_" if l == "T1" else "DH.HEAT_PID_"

        def sstep(size, key):
            if sp:
                return b.spstep(sp, size, 900, key, 0.6)
            for t in ("DH.CRV_0", "DH.CRV_N20"):        # heating: the curve is the set value
                b.s[t] = b.s[t] + size
            b.clear()
            b.run(900)
            t = b.tr
            out = [i for i, x in enumerate(t) if abs(x[0] - t[-1][1]) > 0.6]
            b.data[key] = [[round(i / 10, 1), *(round(x, 3) for x in t[i][:3])] for i in range(0, len(t), 10)]
            tail = [x[0] for x in t[-300:]]
            return max(0.0, max(x[0] for x in t) - t[-1][1]) / size * 100, (out[-1] + 1) / 10 if out else 0.0, max(tail) - min(tail)
        o, ins, _ = sstep(5.0, l + " before")
        b.notes[l + " before: band K, Ti s, overshoot %, inside s"] = [b.s[pb + "P"], b.s[pb + "I"], o, ins]
        sstep(-5.0, l + " back")
        b.check(l + ": last step", b.test(), 4)
        ku, tu = b.g("Ku"), b.g("Tu")
        b.notes[l + " Ku, Tu"] = [ku, tu]
        b.p("OpApply", True)
        b.run(600)
        b.check(l + ": band applied, K", b.s[pb + "P"], 100 / b.g("PKp") - 0.01, 100 / b.g("PKp") + 0.01)
        o, ins, tail = sstep(5.0, l + " after")
        b.notes[l + " after: band K, Ti s, overshoot %, inside s"] = [b.s[pb + "P"], b.s[pb + "I"], o, ins]
        b.check(l + ": overshoot, % of the step", o, 0, 10)
        b.check(l + ": peak to peak at the end, K", tail, 0, 0.5)
        b.notes[l + " Tu"] = tu
    b.check("the hot water loop is the faster one: Tu T1 / T2", b.notes["T1 Tu"] / b.notes["T2 Tu"], 0, 0.8)
    return b


def T13a():
    """district heating as it is, without dead time: nothing to measure, said so"""
    b = Bench("T1", 1)
    b.s = Sim(SRC, dt=0.1, patch={"46_dh.scl": [("Dead := 3.0,", "Dead := 0.0,"), ("Dead := 10.0,", "Dead := 0.0,")]})
    b.run(1500)
    for l in ("T1", "T2"):
        b.use(l)
        b.check(l + ": last step", b.test(), 9)
        b.check(l + ": reason (swing no wider than the hysteresis)", b.g("Reason"), 10)
        b.notes[l + " half swing / hysteresis"] = b.g("SwA") / b.g("hzT")
        b.run(300)
    return b


def T14():
    """one loop in its test does not move another; the other loop of the group is refused; a second start is refused"""
    b = Bench("T1", 1500)
    t0 = b.s.now
    b.relay()
    n = Bench("T1", 1500)                                    # the same plant, the same time, no test
    n.run(b.s.now - t0)
    b.check("time of the two plants apart, s", abs(b.s.now - n.s.now), 0, 0.11)
    b.check("outputs of the others beside a plant without a test, %", max(abs(b.s["DH.TV2"] - n.s["DH.TV2"]), abs(b.s["PID_A.Out"] - n.s["PID_A.Out"])), 0, 0.2)
    b.p("OpStart", True)
    b.run(1)
    b.check("second start: refused, the test goes on", [b.g("Refused"), b.step()], [17, 3])
    b.use("T2")
    b.p("OpStart", True)
    b.run(1)
    b.check("the other loop of the plant: step, refused, who", [b.step(), b.g("Refused"), b.g("Holder")], [0, 16, NUM["T1"]])
    b.use("A")
    b.p("OpStart", True)
    b.run(1)
    b.check("a loop of another plant: step", b.step(), 2)
    b.use("T1")
    b.run(2000, lambda: b.step() in (0, 4, 9))
    b.use("T2")
    b.p("OpStart", True)
    b.run(1)
    b.check("after it the other one: step", b.step(), 2)
    return b


# ------------------------------------------------------------------------------------- faults other builds held (brief, 6)
def G1():
    """output limit narrowed during the relay: no result"""
    b = Bench("B")
    b.relay()
    b.pid("OutHi", 27.0)
    b.run(1000, lambda: b.step() in (0, 4, 9))
    b.check("step, reason, valid", [b.step(), b.g("Reason"), b.g("Valid")], [9, 9, False])
    return b


def G2():
    """PV bad in the test, controller set to hold: it holds the output of before the test"""
    b = Bench()
    b.pid("BadAct", 0)
    b.relay()
    b.high()
    b.pl("BadOn", True)
    b.run(5)
    b.check("reason", b.g("Reason"), 2)
    b.check("output held, %", b.pid("Out"), 49.9, 50.1)
    return b


def G3():
    """a start that is refused while a result waits: the result stays and can be applied"""
    b = Bench()
    b.check("last step", b.test(), 4)
    b.pl("Ilk", True)
    b.p("OpStart", True)
    b.run(1)
    b.check("refused, step, result still to apply", [b.g("Refused"), b.step(), b.g("Fresh")], [15, 4, True])
    b.pl("Ilk", False)
    b.p("OpApply", True)
    b.run(1)
    b.check("applied Kp", b.pid("Kp"), 2.05, 2.15)
    return b


def G4():
    """a second start in a test: its message is gone at the result"""
    b = Bench()
    b.relay()
    b.p("OpStart", True)
    b.run(1)
    b.check("refused", b.g("Refused"), 17)
    b.run(1000, lambda: b.step() in (0, 4, 9))
    b.check("step, refused, reason", [b.step(), b.g("Refused"), b.g("Reason")], [4, 0, 0])
    return b


def G5():
    """Abort, Man and a manual output in one cycle: it stands; PV bad and Man in one cycle: the output of before the test"""
    b = Bench()
    b.relay()
    b.p("OpAbort", True)
    b.pid("OpMode", 1)
    b.pid("OpOut", 40.0)
    b.run(5)
    b.check("manual output, %", b.pid("Out"), 40.0)
    b.fresh()
    b.relay()
    b.high()
    b.pl("BadOn", True)
    b.pid("OpMode", 1)
    b.run(5)
    b.check("PV bad and Man, %", b.pid("Out"), 49.9, 50.1)
    return b


def G6():
    """Abort 0 to 3 cycles after a refused start does not end the next test"""
    b = Bench("T2", 1500)
    b.use("T1")
    b.p("OpStart", True)
    b.run(1)
    b.use("T2")
    got = []
    for k in range(4):
        b.use("T2")
        b.p("OpStart", True)
        if k:
            b.run(0.1 * k)
        b.p("OpAbort", True)
        b.run(1)
        got.append(b.step())
    b.use("T1")
    b.p("OpAbort", True)
    b.run(1)
    b.use("T2")
    b.p("OpStart", True)
    b.run(5)
    b.check("steps after the refused starts; the next test", [got, b.step()], [[0] * 4, 2])
    return b


def G7():
    """heating switched off in its test: the valve is shut in the same cycle; an interlock at a LibPid the same"""
    b = Bench("T2", 1500)
    b.relay()
    b.high()
    b.clear()
    b.s["DH.HEAT_ENABLE"] = False
    b.run(5)
    b.check("reason", b.g("Reason"), 5)
    b.check("highest valve position from then on, %", max(x[2] for x in b.tr), 0.0)
    b.fresh()
    b.relay()
    b.high()
    b.clear()
    b.pl("Ilk", True)
    b.run(5)
    b.check("interlock: reason, highest output from then on", [b.g("Reason"), max(x[2] for x in b.tr)], [6, 0.0])
    return b


def G8():
    """tuning written past the pop-up after an Apply, then a restart: the last written one is there"""
    b = Bench("T1", 1500)
    b.test()
    b.p("OpApply", True)
    b.run(5)
    b.s["DH.DHW_PID_P"], b.s["DH.DHW_PID_I"] = 55.0, 21.0
    b.run(5)
    b.s.restart()
    b.run(5)
    b.check("hot water: band, Ti", [b.s["DH.DHW_PID_P"], b.s["DH.DHW_PID_I"]], [55.0, 21.0])
    b.fresh("T1", 5)
    b.s["DH.DHW_PID_P"] = 52.0
    b.run(5)
    b.s.restart()
    b.run(5)
    b.check("hot water, never applied before: band", b.s["DH.DHW_PID_P"], 52.0)
    b.fresh()
    b.test()
    b.p("OpApply", True)
    b.run(5)
    b.pid("Kp", 1.5)
    b.run(5)
    b.s.restart()
    b.run(5)
    b.check("LibPid: Kp", b.pid("Kp"), 1.5)
    return b


def G9():
    """noise of +-2.4 %, the band made wider: refused before the valve moves"""
    b = Bench()
    b.s["T_A.Par.Band"] = 6.0
    b.pl("Noise", 2.4)
    b.run(60)
    b.clear()
    b.check("last step", b.test(), 9)
    b.check("reason, ever driven", [b.g("Reason"), any(x[4] for x in b.tr)], [19, False])
    return b


def G10():
    """cycles that differ are not counted as alike, and end the test at ten"""
    b = Bench()
    b.relay()
    f, n, most = 2.5, b.g("Cycle"), 0
    while b.step() == 3:
        most = max(most, b.g("Good"))
        if b.g("Cycle") != n:
            n = b.g("Cycle")
            b.pl("GF", f)
            f = 3.5 - f
        b.run(0.5)
    b.check("most cycles shown as alike (each differs from the one before)", most, 0, 1)
    b.check("reason, cycles", [b.g("Reason"), b.g("Cycle")], [7, 10])
    return b


def G11():
    """Ti below 0 or 0; PID rule at a controller without a D part"""
    b = Bench()
    b.s["T_A.HTi"] = -5.0
    b.run(1)
    b.check("typed -5: the least one, s", b.pid("Ti"), 5.0)
    b.s["T_A.HTi"] = 0.0
    b.run(1)
    b.check("typed 0 at LibPid: no I part", b.pid("Ti"), 0.0)
    b.fresh("T1", 1500)
    b.s["T_T1.HTi"] = 0.0
    b.run(1)
    b.check("typed 0 at the PI of the district heating: the least one, s", b.s["DH.DHW_PID_I"], 5.0)
    b.p("Rule", 3)
    b.run(1)
    b.check("PID rule there: calm PI instead", b.g("Rule"), 1)
    return b


def G12():
    """no number as PV, typed, or written straight into the pins, at rest and in the relay"""
    b = Bench()
    for k in ("HKp", "HTi", "HTd"):
        for v in (NAN, INF, 3e38):
            b.s["T_A." + k] = v
            b.run(0.3)
    b.check("typed: tuning", b.tune(), [2.0, 120.0, 0.0])
    b.s["T_A.HKp"] = 99.0
    b.run(1)
    b.check("typed above its limit", b.pid("Kp"), 20.0)
    b.s["T_A.HKp"] = 2.0
    b.run(300)
    good = {"Kp": 2.0, "Ti": 120.0, "Td": 0.0, "PvLo": 0.0, "PvHi": 100.0, "OutLo": 0.0, "OutHi": 100.0}
    for when in ("at rest", "in the relay"):
        for k in good:
            for v in (NAN, INF, -INF, 3e38):
                b.pid(k, v)
                b.run(0.2)
        b.check(when + ": pins, step, numbers that are none", [[b.pid(k) for k in good], b.step(), b.bad()], [list(good.values()), 0 if when == "at rest" else 3, []])
        if when == "at rest":
            b.check("output, %", b.pid("Out"), 49.9, 50.1)
            b.relay()
    b.run(1000, lambda: b.step() in (0, 4, 9))
    b.check("Ku as ever", b.g("Ku"), 6.0, 7.5)
    b.run(300)
    b.relay()
    b.pl("NanOn", True)
    b.run(1)
    b.check("PV: reason, output, numbers that are none", [b.g("Reason"), b.pid("Out"), [x for x in b.bad() if x.lower() not in ("pl_a.y", "pid_a.pv", "t_a.pv")]], [2, 0.0, []])
    b.pl("NanOn", False)
    b.run(900)
    b.check("PV healed, %", b.pid("Pv"), 49, 51)
    b.use("T1")
    old = [b.s["DH.DHW_PID_P"], b.s["DH.DHW_PID_I"]]
    for v in (NAN, INF):
        b.s["DH.DHW_PID_P"], b.s["DH.DHW_PID_I"] = v, v
        b.run(1)
        b.check("district heating, band and Ti = %s" % v, [b.s["DH.DHW_PID_P"], b.s["DH.DHW_PID_I"]], old)
    return b


def G13():
    """span or direction changed while a result waits, and in the relay"""
    for n, v in (("PvHi", 50.0), ("Dir", True)):
        b = Bench() if n == "PvHi" else b
        if n == "Dir":
            b.fresh()
        b.check("last step", b.test(), 4)
        b.pid(n, v)
        b.run(0.2)
        b.p("OpApply", True)
        b.run(0.5)
        b.check("%s changed: Kp, result, reason" % n, [b.pid("Kp"), b.g("Fresh"), b.g("Reason")], [2.0, False, 21])
        b.fresh()
        b.relay()
        b.pid(n, v)
        b.run(1)
        b.check("%s changed in the relay: step, reason" % n, [b.step(), b.g("Reason")], [9, 21])
    return b


def G14():
    """the tuning was no number when Apply kept it; an old value spoiled later: no Undo with it"""
    b = Bench()
    b.check("last step", b.test(), 4)
    b.pid("Kp", NAN)
    b.p("OpApply", True)
    b.run(1)
    b.p("OpUndo", True)
    b.run(1)
    b.check("Undo: the last good tuning", b.tune(), [2.0, 120.0, 0.0])
    b.check("test again", b.test(), 4)
    b.p("OpApply", True)
    b.run(1)
    kp = b.pid("Kp")
    b.p("OldKp", NAN)
    b.p("OpUndo", True)
    b.run(1)
    b.check("spoiled old value: Kp stays, no way back", [b.pid("Kp") == kp, b.g("CanUndo")], [True, False])
    return b


def G15():
    """a place in the group written by a client while no test runs: a start works two cycles later"""
    b = Bench("T1", 1500)
    b.s["Tunes.Bus.Run[%d]" % NUM["T2"]] = True
    b.s["Tunes.Bus.Grp[%d]" % NUM["T2"]] = b.s["T_T1.Par.Grp"]
    b.run(0.2)
    b.p("OpStart", True)
    b.run(1)
    b.check("step", b.step(), 2)
    b.s["Tunes.Bus.Run[%d]" % NUM["T1"]] = False         # and the place of the running one taken away
    b.run(0.2)
    b.use("T2")
    b.p("OpStart", True)
    b.run(1)
    b.check("the other loop: refused", b.g("Refused"), 16)
    return b


def G17():
    """no number written into every Real of the tuner, its binding and the controller in the relay: the test ends or goes on
    right, the loop is given back, everything is a number, a test afterwards gives the same Ku"""
    b = Bench()
    names = [n for n, a, t, r in b.s.leaves() if t in ("REAL", "LREAL") and n.upper().startswith(("T_A.", "PID_A."))
             and ".TRE[" not in n.upper() and ".TRU[" not in n.upper()]
    have = {n for n, *_ in b.s.leaves()}
    wrong, ends = [], 0
    b.relay()
    for k, n in enumerate(names):
        if b.step() != 3:
            b.p("OpAbort", True)
            b.run(0.5)
            b.run(900, lambda: abs(b.pid("Pv") - b.pid("Sp")) < 0.3)
            b.relay()
        out0 = b.g("Out0")
        b.s[n] = (NAN, INF, -INF, 3e38)[k % 4]
        b.run(0.3)
        st, bad = b.step(), b.bad()
        b.run(1)
        if st == 9:
            ends += 1
        fine = (st == 3 and abs(b.g("Val") - 50) < 12) or (st == 9 and b.g("Reason") in (20, 18, 21, 9, 3) and not b.g("Running") and abs(b.pid("Out") - out0) < 6)
        if bad or not fine or b.pid("Kp") != 2.0:
            wrong.append([n, st, b.g("Reason"), rnd(b.pid("Out")), rnd(b.pid("Kp")), bad[:3]])
            b.fresh()
            b.relay()
    b.check("%d numbers, %d ended the test: wrong" % (len(names), ends), wrong[:12], [])
    wrong = []
    for k, n in enumerate("Out0 out0K dzT hzT sp0 hi lo tR tSw tUp aP[0] aA[2] %s HalfMin".replace("%s", "runT" if "T_A.Core.runT" in have else "RunS").split()):
        b.fresh()
        b.relay(2)
        b.p(n, (NAN, INF, -INF, 3e38)[k % 4])
        b.run(0.3)
        if [b.step(), b.g("Reason")] != [9, 20]:
            wrong.append([n, b.step(), b.g("Reason")])
    b.check("a number the measurement needs: the test ends with reason 20; not so", wrong, [])
    # numbers after which the test goes on: its result is right
    for n in [x for x in names if ".CORE." not in x.upper() or ".LIM." in x.upper()][::4]:
        b.fresh()
        b.relay()
        b.s[n] = NAN
        b.run(900, lambda: b.step() != 3)
        if b.step() == 4 and not 6.0 <= b.g("Ku") <= 7.5:
            wrong.append([n, b.g("Ku")])
    b.check("results of tests that went on: wrong", wrong, [])
    b.fresh()
    b.check("a test afterwards", b.test(), 4)
    b.check("Ku as ever", b.g("Ku"), 6.0, 7.5)
    return b


# --------------------------------------------------------------------------------------------------------- more
def X1():
    """Apply only from a new result, once, without a jump; Undo without a jump, once; a close button"""
    b = Bench("B")
    b.p("OpApply", True)
    b.run(1)
    b.check("Apply without a result", b.tune(), [2.0, 120.0, 0.0])
    b.check("last step", b.test(), 4)
    b.run(4)
    b.clear()
    b.run(0.2)
    b.p("OpApply", True)
    b.run(1)
    new = b.tune()
    b.check("Kp changed; step", [abs(new[0] - 2.0) > 0.5, b.step()], [True, 0])
    b.check("largest move of the output in a cycle, %", max(abs(x[2] - y[2]) for x, y in zip(b.tr, b.tr[1:])), 0, 0.5)
    b.p("OpApply", True)
    b.run(1)
    b.check("second Apply", b.tune(), new)
    b.clear()
    b.p("OpUndo", True)
    b.run(1)
    b.check("Undo", b.tune(), [2.0, 120.0, 0.0])
    b.check("largest move of the output in a cycle at Undo, %", max(abs(x[2] - y[2]) for x, y in zip(b.tr, b.tr[1:])), 0, 0.5)
    b.run(600)
    b.test()
    b.p("OpDiscard", True)
    b.run(1)
    b.p("OpApply", True)
    b.run(1)
    b.check("closed, then Apply: tuning, step", [b.tune(), b.step()], [[2.0, 120.0, 0.0], 0])
    return b


def X2():
    """set value changed in the relay; swing below twice the hysteresis; never steady; refused in Man and on a bad PV"""
    b = Bench()
    b.clear()
    b.relay()
    b.pid("OpSp", 53.0)
    b.run(1)
    b.ended(18, b.g("Out0"))
    b.fresh()
    b.s["T_A.Par.D0"] = 2.5
    b.check("d 2.5 %: last step", b.test(), 9)
    b.check("reason, result", [b.g("Reason"), b.g("Valid")], [10, False])
    b.fresh()
    b.s["T_A.Par.TMax"] = 200.0
    b.pl("Noise", 4.0)
    b.clear()
    b.test()
    b.check("never steady: reason, ever driven", [b.g("Reason"), any(x[4] for x in b.tr)], [8, False])
    b.fresh()
    b.pid("OpMode", 1)
    b.p("OpStart", True)
    b.run(1)
    b.check("Man: refused, step", [b.g("Refused"), b.step()], [11, 0])
    b.pid("OpMode", 2)
    b.pl("BadOn", True)
    b.p("OpStart", True)
    b.run(1)
    b.check("PV bad: refused, step", [b.g("Refused"), b.step()], [12, 0])
    return b


def X3():
    """a CPU restart in the relay: no test, no result, the controller has the loop"""
    b = Bench()
    b.relay()
    b.s.restart()
    b.run(5)
    b.check("step, running, driven, result, mode", [b.step(), b.g("Running"), b.g("Drv"), b.g("Fresh"), b.pid("OpMode")], [0, False, False, False, 2])
    b.run(900)
    b.check("PV, %", b.pid("Pv"), 49.5, 50.5)
    return b


def X4():
    """the steps moved or stopped from outside: the test ends, the loop is given back"""
    b = Bench()
    b.relay()
    b.s["Q_A.S_NO"] = 1
    b.run(8)
    b.check("running, driven", [b.g("Running"), b.g("Drv")], [False, False])
    b.check("output, %", b.pid("Out"), 45, 55)
    return b


def X5():
    """a proposal outside its limits is cut and says so; the log"""
    b = Bench()
    b.s["T_A.Par.KpMax"] = 1.0
    b.check("last step", b.test(), 4)
    b.check("Kp, cut", [b.g("PKp"), b.g("Clamp")], [1.0, True])
    b.p("OpApply", True)
    b.run(1)
    b.p("OpUndo", True)
    b.run(1)
    b.check("log, newest first: undone, applied, result, started", [b.s["TuneLog.Ev[%d].What" % i] for i in (1, 2, 3, 4)], [6, 5, 2, 1])
    return b


def C1():
    """the curve for the page: what the four strings say is what the tuner holds, with noise in its memory too"""
    b = Bench("A")
    b.relay()
    n, far = b.s["C_A.Cnt"], 0.0
    for k in range(20000):                                 # until the points are halved: nothing old in the strings then
        b.s.cycle(1)
        m = b.s["C_A.Cnt"]
        if m < n:
            for i in range(m):
                x = b.s["C_A.U%d" % (1 + i // 120)]
                x = x if isinstance(x, str) else x.decode("latin1")
                p = 2 * (i % 120)
                far = max(far, abs(((ord(x[p]) - 48) * 64 + ord(x[p + 1]) - 48) / 40.95 - b.g("TrU[%d]" % i)))
            break
        n = m
    b.check("halved, and in the same call the output curve right, %", [m < 200, far < 0.025], [True, True])
    b.fresh()
    b.test()
    for wreck in (False, True):
        if wreck:
            b.s["C_A.k"] = -5
            b.s["T_A.Core.TrE[7]"] = NAN
        b.run(4)
        cnt = b.s["C_A.Cnt"]
        b.check("points", cnt, b.g("TrN"))
        far = [0.0, 0.0]
        for i in range(cnt):
            for j, (k, m, lo) in enumerate((("E", 40.95, -50.0), ("U", 40.95, 0.0))):
                x = b.s["C_A.%s%d" % (k, 1 + i // 120)]
                x = x if isinstance(x, str) else x.decode("latin1")
                p = 2 * (i % 120)
                v = ((ord(x[p]) - 48) * 64 + ord(x[p + 1]) - 48) / m + lo
                far[j] = max(far[j], abs(v - b.g("Tr%s[%d]" % (k, i))))
        b.check("PV curve, largest difference, %", far[0], 0, 0.025)
        b.check("output curve, largest difference, %", far[1], 0, 0.025)
        b.check("length of the strings", [len(b.s["C_A.%s" % k]) for k in ("E1", "E2", "U1", "U2")], [240] * 4)
    return b


def C2():
    """an Abort that comes too late costs nothing; Close takes a refusal first, then the result; Undo has its own time"""
    b = Bench("A")
    b.test()
    b.check("result", b.g("Fresh"), True)
    b.p("OpAbort", True)
    b.run(1)
    b.check("late Abort: result, step", [b.g("Fresh"), b.g("Step")], [True, 4])
    b.pid("OpMode", 1)
    b.run(1)
    b.p("OpStart", True)
    b.run(1)
    b.check("start in manual: refused, result", [b.g("Refused"), b.g("Fresh")], [11, True])
    b.p("OpClose", True)
    b.run(1)
    b.check("Close: refusal, result", [b.g("Refused"), b.g("Fresh")], [0, True])
    b.pid("OpMode", 2)
    b.p("OpApply", True)
    b.run(1)
    t0 = [b.g("TApp." + x) for x in ("HOUR", "MINUTE", "SECOND")]
    b.run(90)
    b.p("OpUndo", True)
    b.run(1)
    b.check("Undo: time of its own", [b.g("TApp." + x) for x in ("HOUR", "MINUTE", "SECOND")] != t0, True)
    b.fresh("A")
    b.test()
    b.p("OpClose", True)
    b.run(1)
    b.check("Close without a refusal: result, step", [b.g("Fresh"), b.g("Step")], [True, 4])
    b.p("OpDiscard", True)
    b.run(1)
    b.check("Discard: result, step", [b.g("Fresh"), b.g("Step")], [False, 0])
    b.fresh("A")
    b.relay()
    b.p("OpClose", True)
    b.run(1)
    b.check("Close in a test: goes on", [b.g("Running"), b.g("Step")], [True, 3])
    b.p("OpStart", True)
    b.run(0.2)
    b.check("second start: refused", b.g("Refused"), 17)
    b.p("OpAbort", True)
    b.run(1)
    b.check("aborted: the old refusal gone, reason", [b.g("Refused"), b.g("Reason")], [0, 1])
    return b


def Y1():
    """the sequence held or moved from outside: held in Relay after an abort, then a start; Settle to Relay too early; held in Check"""
    b = Bench()
    b.relay()
    b.p("OpAbort", True)
    b.s.cycle(1)
    for _ in range(3):
        b.s["Q_A.S_NO"] = 4
        b.p("OpStart", True)
        b.s.cycle(1)
        b.check("start while the sequence is still in Relay: driven, refused", [b.g("Drv"), b.g("Refused")], [False, 17])
    b.fresh()
    b.p("OpStart", True)
    b.run(5)
    b.clear()
    b.s["Q_A.S_NO"] = 4
    b.run(3)
    b.check("Settle to Relay before it was settled: lowest output, %", min(x[2] for x in b.tr), 45, 55)
    b.fresh()
    b.p("OpStart", True)
    b.s.cycle(1)
    b.check("accepted", b.g("Running"), True)
    for k in range(200):
        b.s["Q_A.S_NO"] = 2
        b.s.cycle(1)
        if k == 20:
            b.p("OpAbort", True)
        if k == 25:
            b.check("held in Check, 0.5 s after the abort: running, reason", [b.g("Running"), b.g("Reason")], [False, 1])
    b.check("held in Check, abort after 2 s: running, place in the group", [b.g("Running"), b.s["Tunes.Bus.Run[1]"]], [False, False])
    return b


def Y2():
    """to Cas in the relay, with and without a manual value typed before: handed back at the output of before the test"""
    b = Bench()
    for typed in (False, True):
        b.fresh()
        b.s["PID_A.SpExt"] = 50.0
        b.relay()
        b.high()
        if typed:
            b.pid("OpOut", 20.0)
            b.run(0.5)
        o = b.g("Out0")
        b.pid("OpMode", 3)
        b.run(0.3)
        b.check("typed %s: output minus Out0, %%; reason" % typed, abs(b.pid("Out") - o), 0, 1)
        b.check("reason", b.g("Reason"), 5)
    return b


def Y3():
    """limits in the loop data that are no number: a typed value is still checked, the loop keeps its last good data and says so"""
    b = Bench()
    b.s["T_A.Par.KpMax"] = NAN
    b.run(0.5)
    b.s["T_A.HKp"] = 500.0
    b.run(0.5)
    b.check("typed 500: Kp", b.pid("Kp"), 20.0)
    b.check("said", b.g("ParBad"), True)
    b.fresh()
    b.s["T_A.Par.D0"] = 3.0
    b.run(0.5)
    b.s["T_A.Par.D0"] = NAN
    b.relay()
    b.high()
    b.check("relay step of a loop with 3 %", b.g("Val") - b.g("Out0"), 2.99, 3.01)
    b.fresh("T1", 60)
    b.s["T_T1.Par.TiMin"] = NAN
    b.run(0.5)
    b.s["T_T1.HTi"] = -5.0
    b.run(0.5)
    b.check("district heating, typed -5: Ti, s", b.s["DH.DHW_PID_I"], 5.0)
    return b


def Y4():
    """district heating, a temperature that is no number: held, a fault after 5 s, the valve does not run open; one sample out of range: a running test ends, the controller goes on"""
    b = Bench("T1", 1500)
    b.s["DH.DHW_SP"] = 62.0
    b.run(10)
    v, pv = b.s["DH.TV1"], b.s["DH.TE1"]
    for _ in range(3000):
        b.s["DH.fbDead1.a[%d]" % ((b.s["DH.fbDead1.ix"] + 1 - 30 + 601) % 601)] = NAN
        b.s["DH.fbPlant.TE1"] = NAN
        b.s.cycle(1)
    b.check("valve after 300 s, %", b.s["DH.TV1"], 0.0, v + 1)
    b.check("PV given to the controller: the last good one", b.s["T_T1.PvPi"], pv - 0.5, pv + 0.5)
    b.check("fault, sum alarm", [b.s["DH.TE1_FAULT"], b.s["DH.ALARM_SUM"]], [True, True])
    b.fresh("T1", 1500)
    b.relay()
    b.s["DH.fbPlant.rBad1"] = 0.0001                       # one call; it comes out of the dead time 3 s later
    b.check("relay test, one sample out of range: it ends", b.run(5, lambda: b.step() != 3) is not None, True)
    b.check("reason: the measurement", b.g("Reason"), 2)
    low, fault = 100.0, False
    for _ in range(600):
        b.s.cycle(1)
        low, fault = min(low, b.s["DH.TV1"]), fault or b.s["DH.TE1_FAULT"]
    b.check("the controller goes on: no fault, lowest valve in 60 s, %", [fault, low > 5.0], [False, True])
    return b


def Y5():
    """a CPU start in every step, in Auto and in Man: no move of the output, no test, a result that waits is kept"""
    b = Bench()
    b.pid("OpMode", 1)
    b.run(1)                                              # entering Man takes the output over
    b.pid("OpOut", 30.0)
    b.run(300)
    b.s.restart()
    b.run(5)
    b.check("Man at 30 %: output, manual value", [b.pid("Out"), b.pid("OpOut")], [30.0, 30.0])
    for step, how in ((1, 0.2), (2, 10), (3, None), (4, None), (9, None)):
        b.fresh()
        if step in (1, 2):
            b.p("OpStart", True)
            b.run(how)
        elif step == 3:
            b.relay()
        else:
            b.test()
            if step == 9:
                b.relay()
                b.p("OpAbort", True)
                b.run(1)
        f, o = b.g("Fresh"), 50.0
        b.s.restart()
        b.run(1)
        b.check("in step %d: step, driven, result waits" % step, [b.step(), b.g("Drv"), b.g("Fresh")], [0, False, f])
        b.check("in step %d: output, %%" % step, b.pid("Out"), o - 1.5, o + 1.5)
    return b


def Y6():
    """an interlock whose value is no number: the relay's level does not stay"""
    b = Bench()
    b.s = Sim(SRC, dt=0.1, patch={"80_unit.scl": [('HeldVal := SEL(G := "PL_A".Ilk, IN0 := "PL_A".U0, IN1 := 0.0)', 'HeldVal := "PL_A".Load')]})
    b.pl("Load", 0.0)
    b.run(1500)
    b.relay()
    b.high()
    b.pl("Load", NAN)
    b.pl("Ilk", True)
    b.run(1)
    b.check("reason", b.g("Reason"), 6)
    b.check("output: the last good value of the interlock, %", b.pid("Out"), 0.0)
    return b


def Y7():
    """a load that comes in the relay: the result is right within 15 %, or there is none"""
    b = Bench()
    for q in (2.0, 5.0, 8.0, 9.0):
        for sign in (1, -1):
            b.fresh()
            b.relay(1)
            b.pl("Load", sign * q)
            b.run(2500, lambda: b.step() in (0, 4, 9))
            b.notes["%+.0f %%" % (sign * q)] = [b.step(), b.g("Reason"), b.g("Tu"), b.g("Skew")]
            b.check("load %+.0f %%: a result that is wrong" % (sign * q), b.step() == 4 and not (41 <= b.g("Tu") <= 55 and 5.7 <= b.g("Ku") <= 7.7), False)
    b.fresh()
    b.pl("Load", 5.0)                                     # there before the test: no harm
    b.run(900)
    b.check("load of before the test: last step", b.test(), 4)
    b.check("Tu, s", b.g("Tu"), 41, 55)
    return b


def Y8():
    """a loop too fast for the calls; calls too seldom: no result instead of a wrong one; cycle 0.5 s: right"""
    b = Bench()
    b.s["PL_A.K"], b.s["PL_A.Tau"], b.s["PL_A.Dead"], b.s["PL_A.Bias"] = 4.0, 1.0, 0.0, 50.0 - 4.0 * 50.0
    b.pid("Kp", 0.1)
    b.run(300)
    b.s["T_A.Par.Guard"] = 50.0
    b.test()
    b.check("time constant 1 s, no dead time: last step, reason", [b.step(), b.g("Reason")], [9, 23])
    c = b.checks
    b = Bench(dt=1.5, settle=300)
    b.p("OpStart", True)
    b.run(10)
    b.check("a call every 1.5 s: step, refused", [b.step(), b.g("Refused")], [0, 23])
    c += b.checks
    b = Bench(dt=0.5, settle=300)
    b.s["PL_A.Dead"] = 2.0                                # the model's line counts calls: 20 of 0.5 s = 10 s
    b.run(900)
    b.check("a call every 0.5 s: last step", b.test(), 4)
    b.check("Tu, s", b.g("Tu"), 40, 60)
    b.checks = c + b.checks
    return b


def Y9():
    """a program that writes Kp in every cycle: the controller still controls"""
    b = Bench()
    b.pid("OpSp", 55.0)
    for k in range(6000):
        b.pid("Kp", 2.0 + 0.001 * (k % 2))
        b.s.cycle(1)
    b.check("PV after 600 s, %", b.pid("Pv"), 54, 56)
    return b


def Y10():
    """accepted, but not possible any more one cycle later: the result that waits stays, the refusal is in the log"""
    b = Bench()
    b.check("last step", b.test(), 4)
    b.p("OpStart", True)
    b.s.cycle(1)
    b.pl("Ilk", True)
    b.run(1)
    b.check("refused, result still to apply, newest event, its code", [b.g("Refused"), b.g("Fresh"), b.s["TuneLog.Ev[1].What"], b.s["TuneLog.Ev[1].Code"]], [15, True, 4, 15])
    return b


def Y11():
    """Undo: not after a change of the span; a proportional band of 0 comes back as 0; Ti 0 (P only) stays over a restart"""
    b = Bench()
    b.test()
    b.p("OpApply", True)
    b.run(1)
    kp = b.pid("Kp")
    b.pid("PvHi", 50.0)
    b.run(1)
    b.p("OpUndo", True)
    b.run(1)
    b.check("span changed: Kp stays, no way back", [b.pid("Kp") == kp, b.g("CanUndo")], [True, False])
    b.fresh("T1", 1500)
    b.test()
    b.s["DH.DHW_PID_P"] = 0.0
    b.run(0.2)
    b.p("OpApply", True)
    b.run(1)
    b.p("OpUndo", True)
    b.run(1)
    b.check("band of before the Apply", b.s["DH.DHW_PID_P"], 0.0)
    b.s["DH.DHW_PID_P"], b.s["DH.DHW_PID_I"] = 60.0, 0.0
    b.run(1)
    b.s.restart()
    b.run(1)
    b.check("after a restart: band, Ti", [b.s["DH.DHW_PID_P"], b.s["DH.DHW_PID_I"]], [60.0, 0.0])
    return b


def Y12():
    """two starts of one plant in the same cycle; at least four cycles; the PI of the district heating stands while the tuner drives"""
    b = Bench("T1", 1500)
    b.s["T_T1.Core.OpStart"] = True
    b.s["T_T2.Core.OpStart"] = True
    b.run(1)
    b.check("steps; refused", [[b.s["T_%s.Core.Step" % x] for x in ("T1", "T2")], b.s["T_T2.Core.Refused"]], [[2, 0], 16])
    b.run(600, lambda: b.step() == 3 and b.g("Cycle") >= 1)
    n = [x for x, a, t, r in b.s.leaves() if x.upper().startswith("DH.FBPI1.") and t in ("REAL", "LREAL")]
    y = b.s["DH.fbPI1.Y"]
    b.clear()
    b.run(20)
    b.check("output of the PI behind the tuner moved, %", abs(b.s["DH.fbPI1.Y"] - y), 0, 0.5)
    b.notes["numbers of the PI"] = len(n)
    b.run(900, lambda: b.step() != 3)
    b.check("step, cycles", [b.step(), b.g("Cycle") >= 4], [4, True])
    return b


def Z1():
    """two values typed 0.5 s apart, at a standing error: neither moves the output by a jump"""
    b = Bench()
    b.s["T_A.HTi"] = 0.0
    b.run(300)
    b.pid("OpSp", b.pid("Pv") + 1.0)
    b.run(30)
    for kp in (3.0, 10.0):
        o = b.pid("Out")
        b.s["T_A.HKp"] = kp
        b.s.cycle(2)
        b.check("Kp typed %g: output moved, %%" % kp, abs(b.pid("Out") - o), 0, 0.5)
        b.check("Kp typed %g: in use" % kp, b.pid("Kp"), kp)
        b.run(0.3)
    return b


def Z2():
    """district heating called every 1.5 s: refused; calls that become slow during the relay: the test ends"""
    b = Bench("T1", 900, dt=1.5)
    b.p("OpStart", True)
    b.run(10)
    b.check("every 1.5 s: step, refused", [b.step(), b.g("Refused")], [0, 23])
    c = b.checks
    for lp in ("A", "T1"):
        b = Bench(lp, 60 if lp == "A" else 1500)
        b.relay()
        b.s.dt = b.dt = 1.5
        b.run(6)
        c.append({})
        b.check("%s, slow in the relay: step, reason" % lp, [b.step(), b.g("Reason")], [9, 23])
        c[-1] = b.checks[-1]
    b.checks = c
    return b


def Z3():
    """the cleaned limits spoiled and a value typed in the same cycle; the sequence moved from Idle to Settle by hand after a test"""
    b = Bench()
    b.s["T_A.Core.Lim.KpMax"] = NAN
    b.s["T_A.HKp"] = 500.0
    b.run(0.5)
    b.check("typed 500 with a spoiled limit: Kp", b.pid("Kp"), 0.0, 20.0)
    b.fresh("T1", 60)
    b.s["T_T1.Core.Lim.KpMax"] = NAN
    b.s["T_T1.HKp"] = 500.0
    b.run(0.5)
    b.check("district heating: band, K", b.s["DH.DHW_PID_P"], 5.0, 1000.0)
    b.fresh()
    b.test()
    b.p("OpAbort", True)
    b.pl("Load", 15.0)
    b.run(900)
    b.p("OpStart", True)
    b.s.cycle(1)
    b.s["Q_A.S_NO"] = 3
    b.run(5)
    b.check("5 s after: step", b.step(), 2)
    b.run(60, lambda: b.step() != 2)
    b.check("output of before the test, %", b.g("Out0"), 34, 36)
    return b


def Z5():
    """every BOOL input of the three controllers and tuners of the library written ONCE from outside: none keeps it (Dir was open: heating turned into cooling for good)"""
    b = Bench()
    n, bad = b.s.stay()
    b.check("BOOL inputs written", n, 9, 99)
    b.check("inputs that keep it", len(bad), 0)
    return b


def Z4():
    """cycles alike in swing, not in period: not counted as alike"""
    b = Bench()
    b.relay()
    n, most, k = b.g("Cycle"), 0, 0
    while b.step() == 3:
        most = max(most, b.g("Good"))
        if b.g("Cycle") != n:
            n, k = b.g("Cycle"), 1 - k
            b.pl("Dead", (14.0, 7.0)[k])
            b.pl("GF", (0.72, 1.4)[k])
        b.run(0.5)
    b.notes["periods, half swings"] = [[b.s["T_A.Core.%s[%d]" % (x, i)] for i in range(3)] for x in ("aP", "aA")]
    b.check("most cycles shown as alike", most, 0, 1)
    b.check("reason", b.g("Reason"), 7)
    return b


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


def ticks(b):
    """statement counts of a cycle that works (every cycle here is one tick of 0.1 s)"""
    return b.s.cycle_write(None, 0, -1)


def sweep(b, dbs, want, places=20, part=0, of=1, skip=()):
    """a client's write (no number, infinity, 1E11, -1E11) between two statements of the cycle, into every Real of dbs; want(b) names
    what is wrong after it, None = nothing; part, of: only every of-th value"""
    import random
    r, bad, writes = random.Random(5 + part), {}, 0
    steps, shot = ticks(b), Shot(b.s)
    lv = [(n, t) for d in dbs for n, a, t, ret in b.s.leaves(d) if t in ("REAL", "LREAL") and not re.search(r"\.(mem|TrE|TrU|a)\b", n) and n not in skip][part::of]
    for n, t in lv:
        for x in (NAN, INF, 1e11, -1e11):
            for k in range(places):
                shot.back()
                at = r.randrange(steps)
                b.s.cycle_write(n, x, at)
                writes += 1
                w = want(b, n, x)
                if w:
                    bad.setdefault("%s := %g" % (n, x), [0, at, w])[0] += 1
    b.check("%d writes into %d values, at %d statements of the cycle: wrong" % (writes, len(lv), steps), ["%s: %d times, first at %d: %s" % (n, *v) for n, v in list(bad.items())[:12]] + (["%d in all" % len(bad)] if len(bad) > 12 else []), [])


def fits(b, n, x, lo, hi):
    """valve and set value are numbers in this and the next two cycles, the valve inside lo..hi"""
    for k in range(3):
        u = b.pid("Out")
        if not lo <= u <= hi:
            return "valve %g %%" % u
        b.s.cycle(1)


def L1(part=0):
    """a client writes into tuner, binding and unit in the middle of a cycle, no test on: valve stands, tuning stands, result stays (every third value)"""
    b = Bench("A", 0)
    b.s = Sim(SRC, dt=0.1, midwrite=True)
    b.run(60)
    b.test()
    b.s.cycle(5)
    u, t = b.pid("Out"), b.tune()
    skip = re.compile(r"Par\.|HKp|HTi|HTd|\.k(Kp|Ti|Td)$|Kp$|Ti$|Td$|hKpS|hTiS|hTdS")

    def want(b, n, x):
        w = fits(b, n, x, u - 1.0, u + 1.0)
        if not w and not skip.search(n) and b.tune() != t:
            w = "tuning %s, was %s" % (b.tune(), t)
        if not w and any(not abs(v) <= 1e12 for v in b.tune()):
            w = "tuning %s" % b.tune()
        if not w:
            b.s.cycle(1)
            none = [m for m in b.bad() if m != n and m != "PID_A.TrkVal"]        # the pin of the controller is only stored while TrkOn is off
            w = none and "no number: %s" % none[:3]
        return w
    sweep(b, ("T_A", "Unit"), want, 12, part, 3)
    return b


def L1b():
    """L1, the second third of the values"""
    return L1(1)


def L1c():
    """L1, the last third of the values"""
    return L1(2)


def L2():
    """the same with the relay on: the valve never leaves the two levels of the relay (or the level of before), and a test that ends gives it back; TrkVal, which the controller reads, is in L2d"""
    b = Bench("A", 0)
    b.s = Sim(SRC, dt=0.1, midwrite=True)
    b.run(60)
    b.relay(2)
    o, d = b.g("Out0"), b.g("dzT")

    def want(b, n, x):
        if n.endswith(("OpOut", "HeldVal")):
            return None
        for k in range(3):
            u = b.pid("Out")
            if not o - d - 0.6 <= u <= o + d + 0.6:
                return "valve %g %%, the relay has %g +- %g" % (u, o, d)
            b.s.cycle(1)
        return None
    sweep(b, ("T_A", "Unit"), want, 12, skip=("T_A.TrkVal",))
    return b


def L2b():
    """with the relay on, the value the tuner gives and the output limits, written far outside a percentage before every second statement: the valve never leaves the relay's levels"""
    b = Bench("A", 0)
    b.s = Sim(SRC, dt=0.1, midwrite=True)
    b.run(60)
    b.relay(2)
    o, d, bad, steps, shot = b.g("Out0"), b.g("dzT"), {}, ticks(b), Shot(b.s)
    for n in ("T_A.Core.Val", "T_A.OutHi", "T_A.OutLo"):
        for x in (1e11, -1e11):
            for at in range(0, steps, 2):
                shot.back()
                b.s.cycle_write(n, x, at)
                for k in range(2):
                    if not o - d - 0.6 <= b.pid("Out") <= o + d + 0.6:
                        bad.setdefault("%s := %g" % (n, x), "before statement %d: valve %g %%" % (at, b.pid("Out")))
                    b.s.cycle(1)
    b.check("valve outside %g +- %g %%" % (o, d), bad, {})
    return b


def L2c():
    """a number that looks right written into what the relay rests on (output of before the test, hysteresis, relay height, each at every fourth statement of a cycle): the test ends with reason 20, no new result, the valve goes back to where it was"""
    b = Bench("A", 0)
    b.s = Sim(SRC, dt=0.1, midwrite=True)
    b.run(60)
    b.relay(2)
    o, bad, steps, shot = b.g("Out0"), {}, ticks(b), Shot(b.s)
    for n in ("Out0", "out0K", "hzT", "dzT"):
        x = b.g(n) * 0.5 + 1.0
        for at in range(0, steps, 4):
            shot.back()
            if b.s.cycle_write("T_A.Core." + n, x, at) <= at:
                continue
            b.s.cycle(2)
            got = b.g("Running"), b.g("Reason"), b.g("Fresh"), round(b.g("Val") - o, 2)
            if b.g(n) != x and got[0]:                       # the block wrote its own value over it in the same call
                continue
            if got != (False, 20, False, 0.0):
                bad.setdefault(n, "%s := %.3g before statement %d: running, reason, new result, valve off by = %s" % (n, x, at, got))
    b.check("test goes on or ends elsewhere", bad, {})
    return b


def L2d():
    """with the relay on, TrkVal (the tuner's output that the controller reads) written before EVERY statement of a call: seen only between the tuner's end and the controller's start, and gone in the next call"""
    b = Bench("A", 0)
    b.s = Sim(SRC, dt=0.1, midwrite=True)
    b.run(60)
    b.relay(2)
    o, d, steps, shot = b.g("Out0"), b.g("dzT"), ticks(b), Shot(b.s)
    for x in (NAN, INF, 1e11, -1e11):
        out, late = [], 0
        for at in range(steps):
            shot.back()
            b.s.cycle_write("T_A.TrkVal", x, at)
            for k in range(3):
                u = b.pid("Out")
                if not o - d - 0.6 <= u <= o + d + 0.6:
                    out.append(at) if k == 0 else None
                    late += k > 0
                b.s.cycle(1)
        b.check("TrkVal := %g: places where the valve leaves the relay's levels" % x, len(out), 0, 100 if abs(x) < 1e30 else 0)
        b.check("TrkVal := %g: these places are one piece" % x, not out or out[-1] - out[0] + 1 == len(out), True)
        b.check("TrkVal := %g: still outside one or two calls later" % x, late, 0)
        b.notes["%g" % x] = [len(out), out[:1], out[-1:], steps]
    return b


def L3():
    """buttons and typed values of the pop-up that land anywhere in the cycle: none is lost, none is doubled"""
    import random
    r, lost = random.Random(3), []
    b = Bench("A", 0)
    b.s = Sim(SRC, dt=0.1, midwrite=True)
    b.run(60)
    c = "T_A.Core."
    for what, go, pin, v, ok in (("start", None, c + "OpStart", True, lambda: b.g("Running")), ("abort", b.relay, c + "OpAbort", True, lambda: b.g("Reason") == 1),
                                 ("typed Kp", lambda: (b.p("OpAbort", True), b.run(60)), "T_A.HKp", 3.5, lambda: b.pid("Kp") == 3.5), ("typed Ti", None, "T_A.HTi", 77.0, lambda: b.pid("Ti") == 77.0),
                                 ("rule", None, c + "Rule", 2, lambda: b.g("Rule") == 2), ("apply", b.test, c + "OpApply", True, lambda: b.g("CanUndo") and not b.g("Fresh")),
                                 ("undo", lambda: (b.p("OpApply", True), b.run(5)), c + "OpUndo", True, lambda: not b.g("CanUndo"))):
        if go:
            go()
        shot, steps, n = Shot(b.s), ticks(b), 0
        for at in [r.randrange(steps) for _ in range(400)]:
            shot.back()
            if b.s.cycle_write(pin, v, at) <= at:
                continue
            b.s.cycle(3)
            n += not ok()
        shot.back()
        if n:
            lost.append("%s: %d of 400" % (what, n))
    b.check("lost", lost, [])
    return b


def L4():
    """a cycle of 1 ms: the times of the tuner run right (10 h of a test that waits for a steady loop)"""
    b = Bench("A", 0)
    d = pathlib.Path(tempfile.mkdtemp())
    (d / "rig.scl").write_text('DATA_BLOCK "T"\n{ S7_Optimized_Access := \'TRUE\' }\n"FB_TunePid"\nBEGIN\nEND_DATA_BLOCK\nDATA_BLOCK "Q"\n{ S7_Optimized_Access := \'TRUE\' }\n"Seq_Tune"\nBEGIN\nEND_DATA_BLOCK\n'
                               'DATA_BLOCK "K"\n{ S7_Optimized_Access := \'TRUE\' }\n   VAR\n      Kp : Real := 2.0; Ti : Real := 120.0; Td : Real; Pv : Real := 50.0;\n   END_VAR\nBEGIN\nEND_DATA_BLOCK\n'
                               'ORGANIZATION_BLOCK "Main"\n{ S7_Optimized_Access := \'TRUE\' }\nBEGIN\n   "K".Pv := 103.0 - "K".Pv;\n   "T"(TS := 0.001, SNo := "Q".S_NO, Pv := "K".Pv, Sp := 50.0, Out := 40.0, OpMode := 2, Kp := "K".Kp, Ti := "K".Ti, Td := "K".Td, Bus := "Tunes".Bus);\n'
                               '   "Q"(Start := "T".Core.tStart, CheckOk := "T".Core.tCheckOk, Refused := "T".Core.tRefused, Settled := "T".Core.tSettled, Done := "T".Core.tDone, Abort := "T".Core.tAbort, Close := "T".Core.tClose);\nEND_ORGANIZATION_BLOCK\n')
    src = pathlib.Path(SRC)
    s = b.s = Sim([str(src / f) for f in ("10_LibFix.scl", "20_types.scl", "30_Seq_Tune.graph", "40_FB_Tune.scl", "42_bind.scl")] + [str(d / "rig.scl")], dt=0.001)
    s["T.Par.TMax"] = 36000.0
    s["T.Par.TSet"] = 30.0
    s.cycle(10)
    s["T.Core.OpStart"] = True
    n = 0
    while n < 37000 and not (n and s["T.Core.Reason"]):
        s.cycle(1000)
        n += 1
    b.check("not steady in time (reason 8)", s["T.Core.Reason"], 8)
    b.check("after, s", n, 35990, 36010)
    return b


def L5():
    """one client's write past the page into Kp, Ti, Td, band before EVERY statement of a call, loop with an error: none is lost; the output jumps only for a Kp written just before the controller reads it"""
    bs, b = [], None
    for name, v, out, sp in (("PID_A.Kp", 6.0, "PID_A.Out", "PID_A.OpSp"), ("PID_A.Ti", 40.0, "PID_A.Out", "PID_A.OpSp"), ("PID_A.Td", 9.0, "PID_A.Out", "PID_A.OpSp"),
                             ("PID_C.Kp", 6.0, "PID_C.Out", "PID_C.OpSp"), ("DH.DHW_PID_P", 30.0, "DH.TV1", "DH.DHW_SP"), ("DH.DHW_PID_I", 33.0, "DH.TV1", "DH.DHW_SP"),
                             ("DH.HEAT_PID_P", 25.0, "DH.TV2", "DH.CRV_0"), ("DH.HEAT_PID_I", 33.0, "DH.TV2", "DH.CRV_0")):
        for sign in (5.0, -5.0):
            b = b or Bench("A", 0)
            s = b.s = Sim(SRC, dt=0.1, midwrite=True)
            s.run(600)
            s[sp] = s[sp] + sign
            s.run(3)
            shot, steps = Shot(s), ticks(b)
            shot.back()
            u0, lost, far = s[out], [], []
            for at in range(steps):
                shot.back()
                s.cycle_write(name, v, at)
                u = [abs(s[out] - u0)]
                for _ in range(2):
                    s.cycle(1)
                    u.append(abs(s[out] - u0))
                if abs(s[name] - v) > 1e-3:
                    lost.append(at)
                else:
                    far.append(max(u))
            big = [x for x in far if x > 2 * min(far) + 0.2]
            b.check("%s, error %+g: places where the write is lost" % (name, sign), len(lost), 0)
            b.notes["%s, error %+g" % (name, sign)] = {"statements": steps, "lost": len(lost), "output moves more than twice the least at": len(big), "at most, %": max(far)}
    return b


def longdead(dead, noise=0.0, tau=5.0, rule=3):
    """model A made a loop with a long dead time (by writes, as on a CPU), a calm tuning before the test, then the test"""
    b = Bench()
    for k, v in (("Kp", 0.3), ("Ti", 40.0 + dead)):
        b.pid(k, v)
    for k, v in (("K", 0.8), ("Tau", tau), ("Dead", dead)):
        b.pl(k, v)
    b.pl("Noise", noise)
    b.run(2000)
    b.p("Rule", rule)
    b.check("dead %g s, lag %g s, noise %g %%: last step" % (dead, tau, noise), b.test(), 4)
    b.run(0.3)
    return b


def swing(b, secs, size=5):
    """a set value step; peak to peak of the PV in the second and in the last fifth"""
    b.clear()
    b.pid("OpSp", b.pid("OpSp") + size)
    b.run(secs)
    v, n = [x[0] for x in b.tr], len(b.tr) // 5
    return [max(x) - min(x) for x in (v[n:2 * n], v[-n:])]


def join(bs):
    for x in bs[1:]:
        bs[0].checks += x.checks
        bs[0].notes.update(x.notes)
    return bs[0]


def D1():
    """dead time 3, 4, 6 and 10 times the lag, noise 0, 0.6 and 1.2 %: no PID rule, whatever is asked for; the proposal applied and the loop closed"""
    bs = []
    for dead in (15.0, 20.0, 30.0, 50.0):
        for noise in (0.0, 0.6, 1.2):
            b = longdead(dead, noise)
            b.check("PID not offered, rule", [b.g("NoPid"), b.g("Rule")], [True, 1])
            b.check("turn of the PV / Tu", b.g("DeadF") * 0.34, dead / b.g("Tu") - 0.03, dead / b.g("Tu") + 0.06)     # one lag: it turns after the dead time
            b.p("Rule", 3)
            b.run(0.3)
            b.check("asked for again: rule, Td proposed", [b.g("Rule"), b.g("PTd")], [1, 0.0])
            b.p("Rule", 3)
            b.p("OpApply", True)
            b.run(0.5)
            b.check("asked for in the call of Apply: Td in use", b.pid("Td"), 0.0)
            b.check("Kp in use = Ku / 3.2", b.pid("Kp"), b.g("Ku") / 3.2 - 0.001, b.g("Ku") / 3.2 + 0.001)
            b.run(600)
            b.pl("Noise", 0.0)
            b.check("set value step: peak to peak in the last fifth, %", swing(b, 40 * dead)[1], 0, 0.5)
            b.notes["dead %g, noise %g: DeadF, Ku, Tu" % (dead, noise)] = [b.g(k) for k in ("DeadF", "Ku", "Tu")]
            bs.append(b)
    return join(bs)


def D2():
    """what D1 keeps away: the PID rule written by hand into the same loops swings up; the same Kp and Ti without Td do not"""
    bs = []
    for dead in (30.0, 50.0):
        for td in (True, False):
            b = longdead(dead)
            ku, tu = b.g("Ku"), b.g("Tu")
            for k, v in (("Kp", ku / 2.2), ("Ti", 2.2 * tu), ("Td", tu / 6.3 if td else 0.0)):
                b.pid(k, v)
            b.run(5)
            a, e = swing(b, 60 * dead)
            b.notes["dead %g, Td %s: peak to peak, second and last fifth" % (dead, td)] = [a, e]
            b.check("dead %g s, Td %s: peak to peak in the last fifth, %%" % (dead, "Tu / 6.3" if td else "0"), e, *((5, 100) if td else (0, 0.5)))
            bs.append(b)
    return join(bs)


def D3():
    """the PID rule stays where it is good: dead time up to the lag, also with a little noise; applied, it settles"""
    bs = []
    for dead, tau, noises in ((5.0, 20.0, (0.0, 0.05)), (20.0, 20.0, (0.0, 0.15)), (15.0, 20.0, (0.0, 0.1))):     # more noise: D6
        for noise in noises:
            b = longdead(dead, noise, tau)
            b.check("PID offered, rule", [b.g("NoPid"), b.g("Rule")], [False, 3])
            b.p("OpApply", True)
            b.run(600)
            b.check("Td in use = Tu / 6.3, s", b.pid("Td"), b.g("Tu") / 6.3 - 0.01, b.g("Tu") / 6.3 + 0.01)
            b.pl("Noise", 0.0)
            b.check("set value step: peak to peak in the last fifth, %", swing(b, 40 * (dead + tau))[1], 0, 0.5)
            b.notes["dead %g, lag %g, noise %g: DeadF" % (dead, tau, noise)] = b.g("DeadF")
            bs.append(b)
    return join(bs)


def D4():
    """fast PI on a long dead time settles; DeadF not known (0, no number) = no PID rule"""
    b = longdead(30.0, rule=2)
    b.check("fast PI stays", b.g("Rule"), 2)
    b.p("OpApply", True)
    b.run(600)
    b.check("set value step: peak to peak in the last fifth, %", swing(b, 1200)[1], 0, 0.5)
    b.fresh()
    b.p("Rule", 3)
    b.test()
    b.run(0.3)
    b.check("model A: offered", [b.g("NoPid"), b.g("Rule")], [False, 3])
    for v in (0.0, NAN, INF):
        b.p("DeadF", v)
        b.run(0.3)
        b.check("DeadF %s: not offered, rule" % v, [b.g("NoPid"), b.g("Rule")], [True, 1])
        b.p("DeadF", 0.5)
        b.p("Rule", 3)
        b.run(0.3)
    return b


def D5():
    """nothing of the last test in the next one: "settled" written from outside right after the start, the set value moved between"""
    b = Bench()
    b.test()
    b.p("OpDiscard", True)
    b.pid("OpSp", 30.0)
    b.run(1500)
    out = b.pid("Out")
    b.p("OpStart", True)
    b.run(200, lambda: b.step() == 2)
    b.clear()
    for _ in range(30):
        b.p("sDone", True)
        b.run(0.1)
    b.run(5)
    b.check("step, reason", [b.step(), b.g("Reason")], [9, 20])
    b.check("largest distance of the output from its place, %", max(abs(x[2] - out) for x in b.tr), 0, 1)
    return b


TESTS = "C1 C2 T1 T2 T3 T4 T5 T5b T6 T7 T8 T9 T10 T11 T12 T13 T13a T14 G1 G2 G3 G4 G5 G6 G7 G8 G9 G10 G11 G12 G13 G14 G15 G17 G18 G19 X1 X2 X3 X4 X5 Y1 Y2 Y3 Y4 Y5 Y6 Y7 Y8 Y9 Y10 Y11 Y12 Z1 Z2 Z3 Z4 Z5 L1 L1b L1c L2 L2b L2c L2d L3 L4 L5 D1 D2 D3 D4 D5 D6".split()


def D6():
    """a noisy PV, dead time up to the lag: the PID rule would shake the valve by more than 5 %, so it is not offered; the calm PI applied moves it little"""
    bs = []
    for dead, tau, noise in ((5.0, 20.0, 0.2), (5.0, 20.0, 0.3), (15.0, 20.0, 0.3), (20.0, 20.0, 0.6)):
        b = longdead(dead, noise, tau)
        b.check("PID not offered, rule", [b.g("NoPid"), b.g("Rule")], [True, 1])
        b.p("Rule", 3)
        b.p("OpApply", True)
        b.run(600)
        b.clear()
        b.run(200)
        u = [x[2] for x in b.tr]
        b.check("asked for, then applied: swing of the valve with a steady loop, %", max(u) - min(u), 0, 2.5)
        bs.append(b)
    return join(bs)


def G18():
    """group and number of a loop written once by a client, for good: the lock of the group stays"""
    for n, v in (("Grp", 99), ("Id", 9), ("Grp", -32768), ("Id", 1)):
        b = Bench("T1", 1500) if n + str(v) == "Grp99" else b
        b.fresh("T1", 1500)
        b.s["T_T2.Par." + n] = v
        b.run(1)
        b.relay()
        b.use("T2")
        b.p("OpStart", True)
        b.run(3)
        b.check("T_T2.Par.%s := %d, start beside a running test: refused, runs" % (n, v), [b.g("Refused"), b.g("Running")], [16, False])
    return b


def G19():
    """a kept number changed by a client between a test and Apply, or between Apply and Undo: a plausible one too, no way into the controller"""
    b = Bench()
    b.test()
    b.run(0.3)
    good = [b.g("Ku"), b.g("Tu")]
    for n, v in (("Tu", 1e9), ("Tu", -50.0), ("Tu", good[1] * 2), ("Ku", good[0] * 3), ("Ku", -1.0), ("Ku", 1e5)):
        b.fresh()
        b.test()
        b.run(0.3)
        was = b.tune()
        b.p(n, v)
        b.p("OpApply", True)
        b.run(1)
        b.check("%s := %g, Apply: tuning in use" % (n, v), b.tune(), was)
    for n, v in (("OldKp", 50.0), ("OldKp", -3.0), ("OldTi", 0.01), ("OldTd", 1e5)):
        b.fresh()
        b.test()
        b.p("OpApply", True)
        b.run(1)
        was = b.tune()
        b.p(n, v)
        b.p("OpUndo", True)
        b.run(1)
        b.check("%s := %g, Undo: tuning in use" % (n, v), b.tune(), was)
    b.fresh()                                                        # flags without numbers behind them
    was = b.tune()
    for f, o in (("Fresh", "OpApply"), ("CanUndo", "OpUndo")):
        b.p("Valid", True)
        b.p(f, True)
        b.p(o, True)
        b.run(1)
        b.check("%s written without a test, %s: tuning in use" % (f, o), b.tune(), was)
    return b


def one(n):
    t0 = time.time()
    try:
        b = globals()[n]()
        c, notes, data, w = b.checks, b.notes, b.data, b.s.warnings()
    except (SclTrap, RuntimeError, ArithmeticError, ValueError, KeyError) as e:
        c, notes, data, w = [{"check": "runs to its end", "expected": "yes", "got": "%s: %s" % (type(e).__name__, e), "ok": False}], {}, {}, []
    return {"test": n, "what": " ".join(globals()[n].__doc__.split()), "bench": "offline (sclsim.py), not a CPU; cycle 0.1 s",
            "pass": bool(c) and all(x["ok"] for x in c), "checks": c, "notes": {k: rnd(v) for k, v in notes.items()}, "warnings": w, "data": data, "wall_s": round(time.time() - t0, 1)}


def main():
    a = sys.argv[1:]
    if not a:
        for n in TESTS:
            print("%-5s %s" % (n, " ".join(globals()[n].__doc__.split())))
        return 0
    names = TESTS if a == ["all"] else a
    Sim(SRC, dt=0.1)                                     # compile once
    out = pathlib.Path(os.environ.get("PIDTUNE_RES", HERE / "results" / "offline"))
    out.mkdir(parents=True, exist_ok=True)
    fail = 0
    with ProcessPoolExecutor(min(6, len(names))) as ex:
        run = {n: ex.submit(one, n) for n in sorted(names, key=lambda n: (n[:2] != "L1", n != "G17"))}     # the long ones first
        for d in (run[n].result() for n in names):
            (out / (d["test"] + ".json")).write_text(json.dumps(d, indent=1) + "\n")
            print("%s %s  (%s s) %s" % (d["test"], "PASS" if d["pass"] else "FAIL", d["wall_s"], d["what"]))
            for c in d["checks"]:
                if not c["ok"] or "-v" in os.environ.get("PIDTUNE_OPT", ""):
                    print("   %s %s: expected %s, got %s" % ("ok " if c["ok"] else "BAD", c["check"], c["expected"], c["got"]))
            for x in d["warnings"]:
                print("       " + str(x))
            fail += not d["pass"]
    print("%d of %d pass" % (len(names) - fail, len(names)))
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main())
