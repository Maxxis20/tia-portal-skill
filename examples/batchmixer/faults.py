#!/usr/bin/env python3
"""Faults found in batch mixers built the same way: B1..B4, the weight of a dose over a hold (H1..), and what a second reader broke (R1..).

    python3 faults.py                    # list
    python3 faults.py all | B1 H3 ...    [--src folder]    results as results/offline/<test>.json

OFFLINE: the sources run in the skill's scripts/sclsim.py, not on a CPU. Every test starts from a fresh program."""
import ctypes, json, math, os, pathlib, random, re, sys, tempfile, time
from concurrent.futures import ProcessPoolExecutor

HERE = pathlib.Path(__file__).resolve().parent
for _d in (HERE.parents[1] / "scripts", HERE.parents[1] / "skill" / "scripts"):      # the skill's scripts folder
    sys.path.insert(0, str(_d))
from sclsim import Sim, SclTrap                                              # noqa: E402

SRC = os.environ.get("MIXER_SRC", str(HERE / "src"))
IDLE, RUN, HOLDING, HELD, RESTARTING, COMPLETE, STOPPING, STOPPED, ABORTING, ABORTED = range(10)
A, B, C, AGIT, TEMP, XFER, CIP, PROC = range(1, 9)


def rnd(v):
    if isinstance(v, float):
        return float("%.5g" % v) if math.isfinite(v) else str(v)
    return [rnd(x) for x in v] if isinstance(v, (list, tuple)) else v


class Bench:
    def __init__(self, vessel=0.0, temp=20.0):
        self.checks, self.notes = [], {}
        self.fresh(vessel, temp)

    def fresh(self, vessel=0.0, temp=20.0):
        self.s = Sim(SRC, dt=0.1)
        self.s["Plant.Vessel"], self.s["Plant.VesselT"] = vessel, temp
        self.run(20)

    def w(self, n, v):
        self.s[n] = v

    def g(self, n):
        return self.s[n]

    def run(self, secs):
        self.s.cycle(max(1, round(secs / 0.1)))

    def until(self, cond, most):
        for k in range(round(most / 0.1)):
            self.s.cycle(1)
            if cond():
                return round((k + 1) * 0.1, 1)
        return None

    def cmd(self, ph, c):
        self.w("G.Ph[%d].Cmd%s" % (ph, c), True)

    def ph(self, ph, n="State"):
        return self.g("G.Ph[%d].%s" % (ph, n))

    def start(self, ph, *par):
        for i, v in enumerate(par, 1):
            self.w("G.Ph[%d].P[%d]" % (ph, i), float(v))
        self.cmd(ph, "Start")
        self.run(0.3)
        if self.ph(ph) == IDLE:
            raise RuntimeError("phase %d not started: %s" % (ph, self.ph(ph, "Refused")))

    def hand(self, valve, on):
        """a valve by hand: opened, or shut and back to automatic"""
        if on:
            self.w(valve + ".OpMode", 1)
            self.run(0.2)
            self.w(valve + ".OpOpen", True)
        else:
            self.w(valve + ".OpClose", True)
            self.run(0.2)
            self.w(valve + ".OpMode", 2)

    def check(self, what, got, lo, hi=None):
        ok = got == lo if hi is None else (got is not None and lo <= got <= hi)
        self.checks.append({"check": what, "expected": rnd(lo) if hi is None else "%s to %s" % (rnd(lo), rnd(hi)), "got": rnd(got), "ok": bool(ok)})


    def held(self, kg=300.0, at=150.0, ph=A):
        """a dose held in coarse feed, settled"""
        self.start(ph, kg, 0.0)
        if self.until(lambda: self.g("G.Net") >= at, 900) is None:
            raise RuntimeError("no feed: state %s cause %s" % (self.ph(ph), self.ph(ph, "HoldCause")))
        self.cmd(ph, "Hold")
        self.until(lambda: self.ph(ph) == HELD, 20)
        self.run(10)

    def restart(self, ph=A, most=600):
        self.cmd(ph, "Ack")
        self.run(0.3)
        self.cmd(ph, "Restart")
        self.run(3)
        return self.until(lambda: self.ph(ph) in (COMPLETE, HELD, STOPPED, ABORTED), most)

    def batch(self, rcp=1, size=800.0, dest=None):
        self.w("Ilk.SetClean", True)
        self.w("Rcp.SelId", rcp)
        self.w("Rcp.SelSize", size)
        self.w("Rcp.OpLoad", True)
        self.run(1)
        self.cmd(PROC, "Start")
        self.run(1)
        if self.ph(PROC) != RUN:
            raise RuntimeError("batch not started: %s" % [self.g("Proc.ChkWhy[%d]" % i) for i in range(1, 9)])


def B1():
    """HOLD and RESTART of a batch in a dose, also with a valve that hangs: no dose feeds while the batch shows HELD"""
    b = Bench()
    for name, valve in (("nothing broken", None), ("coarse valve hangs open", "XV_A1"), ("fine valve hangs open", "XV_A2"), ("coarse valve hangs shut", "XV_A1")):
        b.fresh()
        b.batch()
        b.until(lambda: b.g("G.Net") > 60 and b.g("G.DoseACoarse"), 900)
        b.cmd(PROC, "Hold")
        b.until(lambda: b.ph(PROC) == HELD, 30)
        if valve:
            b.w("Plant.%s_Stuck" % valve, 3)
            b.w("Plant.%s_StuckPos" % valve, 0.0 if "shut" in name else 60.0)
        b.cmd(PROC, "Restart")
        bad = 0
        for k in range(900):
            b.s.cycle(1)
            if b.ph(PROC) == HELD and (b.ph(A) in (RUN, RESTARTING) or b.g("G.DoseACoarse") or b.g("G.DoseAFine")):
                bad += 1
            if k == 450 and b.ph(PROC) == HELD:
                b.cmd(A, "Ack")
                b.cmd(PROC, "Restart")
        b.check(name + ": s of a dose under HELD in 90 s", bad / 10, 0, 0.5)
    return b


def B2():
    """the fine valve of B opened by hand during a dose of A, and P_C: nothing uncounted; the dose of A is A"""
    b = Bench()
    b.start(A, 300, 0)
    b.until(lambda: b.g("G.Net") > 100, 300)
    a0, b0 = b.g("Plant.StockA"), b.g("Plant.StockB")
    b.w("XV_B1.OpMode", 1)
    b.run(0.2)
    b.w("XV_B1.OpOpen", True)
    b.run(15)
    b.w("XV_B1.OpClose", True)
    b.run(5)
    b.w("XV_B1.OpMode", 2)
    t = b.until(lambda: b.ph(A) in (COMPLETE, HELD), 600)
    b.notes["B into the vessel, kg"] = b0 - b.g("Plant.StockB")
    foreign = b0 - b.g("Plant.StockB")
    b.check("B into the vessel uncounted, dose COMPLETE", foreign > 1.0 and b.ph(A) == COMPLETE, False)
    b.check("the dose holds, or the valve does not open: state, B kg", b.ph(A) == HELD or foreign < 1.0, True)
    return b


def B3():
    """over-temperature trip while TEMP is held: it stays until acknowledged below 90 degC; without it no heating"""
    b = Bench(600.0, 60.0)
    b.start(AGIT, 50)
    b.run(10)
    b.start(TEMP, 80, 1, 10)
    b.run(60)
    b.cmd(TEMP, "Hold")
    b.run(5)
    b.w("Plant.VesselT", 97.0)
    b.run(60)
    b.check("trip at 97 degC in HELD", b.g("G.OtTrip"), True)
    b.w("Plant.VesselT", 70.0)
    b.run(120)
    b.check("cooled, not acknowledged: trip still on", b.g("G.OtTrip"), True)
    b.cmd(TEMP, "Restart")
    b.run(5)
    b.check("RESTART without acknowledge: heating", b.g("G.HeatOn"), False)
    b.run(20)
    b.check("state", b.ph(TEMP), HELD)
    b.cmd(TEMP, "Ack")
    b.run(1)
    b.check("acknowledged below 90: trip", b.g("G.OtTrip"), False)
    # with TEMP idle too: it does not clear itself
    b.fresh(600.0, 97.0)
    b.run(60)
    b.w("Plant.VesselT", 70.0)
    b.run(120)
    b.check("TEMP idle, cooled, nobody acknowledged: trip still on", b.g("G.OtTrip"), True)
    b.cmd(TEMP, "Ack")
    b.run(1)
    b.check("acknowledged", b.g("G.OtTrip"), False)
    return b


def B4():
    """cleaning broken off in the caustic, then TRANSFER: refused, nothing in a product tank; also by hand; also after a CPU start"""
    b = Bench()
    b.start(CIP, 1)
    b.until(lambda: b.ph(CIP, "StepNo") == 4, 1200)
    b.w("Plant.RetBlocked", True)
    b.until(lambda: b.g("Plant.Vessel") > 20, 300)
    b.cmd(CIP, "Abort")
    b.run(20)
    b.w("Plant.RetBlocked", False)
    b.notes["cleaning liquid in the vessel, kg"] = b.g("Plant.Vessel")
    b.cmd(CIP, "Ack")
    b.run(0.5)
    b.cmd(CIP, "Reset")
    b.run(1)
    for name in ("", "after a CPU start: "):
        if name:
            b.s.restart()
            b.run(20)
        b.w("G.Ph[6].P[1]", 1.0)
        b.cmd(XFER, "Start")
        b.run(60)
        b.check(name + "TRANSFER refused", b.ph(XFER) == IDLE, True)
        b.check(name + "in product tank P1, kg", b.g("Plant.P1"), 0.0)
        b.cmd(XFER, "Abort")
        b.run(15)
    b.hand("XV_P1", True)
    b.run(5)
    b.check("route to a product tank by hand: open", b.g("XV_P1.Opened"), False)
    b.hand("XV_P1", False)
    b.run(5)
    b.w("Plant.Vessel", 0.0)
    b.start(CIP, 0)
    b.until(lambda: b.ph(CIP) == COMPLETE, 6000)
    b.cmd(CIP, "Reset")
    b.w("Plant.Vessel", 300.0)
    b.run(5)
    b.start(XFER, 1)
    b.until(lambda: b.ph(XFER) == COMPLETE, 600)
    b.check("cleaned, then product: TRANSFER runs, kg in P1", b.g("Plant.P1"), 290, 301)
    return b


def step_case(b, kg, what):
    """a step of the scale in the hold: the dose must not go on by itself"""
    b.fresh()
    b.held()
    b.w("Plant.WJump", kg)
    b.run(10)
    a0 = b.g("Plant.Vessel")
    b.restart()
    b.check(what + ": the dose goes on without a question", b.ph(A) in (COMPLETE, RUN), False)
    b.check(what + ": fed after RESTART, kg", b.g("Plant.Vessel") - a0, 0, 0.5)


def H1():
    """a step of the scale during a hold, up and down: RESTART does not go on"""
    b = Bench()
    for kg in (15.0, -15.0, 8.0, -8.0, 40.0, -40.0):
        step_case(b, kg, "%+.0f kg" % kg)
    return b


def H2():
    """inside the band it goes on; HOLD at any moment of a dose, in coarse and fine feed, A, B and C: no question, the dose ends right"""
    b = Bench()
    b.held()
    b.w("Plant.WJump", 0.3)
    b.run(10)
    b.restart()
    b.check("+0.3 kg: ends", b.ph(A), COMPLETE)
    b.fresh()                                              # a blocked valve: less falls than the numbers say
    b.w("Plant.XV_A1_Stuck", 4)
    b.w("Plant.XV_A1_Block", 0.4)
    b.held(100.0, 40.0)
    b.check("blocked valve: refusal", b.ph(A, "RestWhy"), 0)
    bad = []
    for ph, kg, tol, stock in ((A, 60.0, 1.0, "A"), (B, 40.0, 1.0, "B"), (C, 3.0, 0.1, "C")):
        for t in [0.4, 1.0, 1.6, 2.3, 3.1, 4.0] + list(range(5, 50, 4)):
            b.fresh()
            b.start(ph, kg, 0.0)
            b.run(t)
            if b.ph(ph) != RUN:
                continue
            v0 = b.g("Plant.Vessel")
            b.cmd(ph, "Hold")
            b.run(14)
            why, dec = b.ph(ph, "RestWhy"), b.ph(ph, "Decision")
            b.restart(ph)
            if why or dec or b.ph(ph) != COMPLETE or abs(b.g("Plant.Vessel") - kg) > tol + 0.15:
                bad.append([stock, t, why, dec, b.ph(ph), b.g("Plant.Vessel"), b.g("G.Hw[%d].ExpKg" % ph), b.g("G.Hw[%d].Got" % ph)])
    b.check("holds with a question, or a wrong end", bad, [])
    return b


def ask(b, kg, ch, ph=A):
    """a question answered: the scale steps by kg in the hold; ch = In or Off"""
    b.w("Plant.WJump", kg)
    b.run(10)
    b.cmd(ph, "Ack")
    b.run(0.3)
    b.cmd(ph, "Restart")
    b.run(1)
    if b.ph(ph, "Decision") == 4:
        b.cmd(ph, "Wt" + ch)
        b.run(1)
        b.cmd(ph, "Restart")
        b.run(3)
    return b.until(lambda: b.ph(ph) in (COMPLETE, HELD), 900)


def H3():
    """both decisions, as a batch: what is in the vessel, and the report"""
    b = Bench()
    for ch, kg, code in (("In", 15.0, 1), ("Off", 15.0, 2), ("Off", -40.0, 2)):
        b.fresh()
        b.batch()
        b.until(lambda: b.g("G.Net") > 100, 900)
        b.cmd(PROC, "Hold")
        b.run(12)
        n0 = b.ph(A, "OpActs")
        if ch == "In":
            b.w("Plant.Vessel", b.g("Plant.Vessel") + kg)
        else:
            b.w("Plant.WJump", kg)
        b.run(10)
        b.cmd(PROC, "Restart")
        b.run(1)
        nm = "%s %+.0f kg: " % (ch, kg)
        b.check(nm + "batch and dose stay HELD, refused, question", [b.ph(PROC), b.ph(A), b.ph(PROC, "Refused"), b.ph(A, "Decision")], [HELD, HELD, 318, 4])
        b.check(nm + "both weights shown, difference, kg", b.g("G.Hw[1].Now") - b.g("G.Hw[1].WHold"), kg - 0.6, kg + 0.6)
        b.cmd(A, "Wt" + ch)
        b.run(1)
        b.check(nm + "operator action", b.ph(A, "OpActs"), n0 + 1)
        b.cmd(PROC, "Restart")
        b.until(lambda: b.g("Rep.Cur.NSteps") >= 1, 900)
        r = "Rep.Cur.Stp[1]."
        b.check(nm + "A in the vessel by the plant, kg", b.g("Plant.Vessel"), 517, 523)
        b.check(nm + "reported: actual, kg", b.g(r + "Actual"), 517, 523)
        b.check(nm + "reported: choice, decisions", [b.g(r + "Hw.Choice"), b.g(r + "Hw.NDec")], [code, 1])
        b.check(nm + "reported: difference of both weights, kg", b.g(r + "Hw.DecNow") - b.g(r + "Hw.DecWas"), kg - 0.6, kg + 0.6)
        b.check(nm + "reported: added / off, kg", b.g(r + "Hw.Added") + b.g(r + "Hw.Off"), kg - 0.6, kg + 0.6)
        b.check(nm + "taken from the tank against its drop, kg", b.g(r + "Hw.Used") - (520 - (kg if ch == "In" else 0)), -3, 3)
    return b


def H4():
    """by hand in the hold with the valve of the own material: tare, counted, W_hold moves; also right after START, twice, and past the target"""
    b = Bench()
    for name, at in (("hold at 150 kg", 150.0), ("while it still falls", 100.0), ("hold 1 s after START", None)):
        b.fresh()
        if at == 150.0:
            b.held(300.0, at)
        elif at:
            b.start(A, 300.0, 0.0)
            b.until(lambda: b.g("G.Net") > at, 200)
            b.cmd(A, "Hold")
            b.until(lambda: b.ph(A) == HELD, 20)
        else:
            b.start(A, 300.0, 0.0)
            b.run(0.7)
            b.cmd(A, "Hold")
            b.run(1)
        s0 = b.g("Plant.StockA")
        for v, sec in (("XV_A2", 20), ("XV_A1", 8)):
            b.hand(v, True)
            b.run(sec)
            b.hand(v, False)
            b.run(12)
        b.check(name + ": kg by hand", b.g("G.Hw[1].Hand"), 29, 34)
        b.check(name + ": by hand minus taken from the tank meanwhile, kg", b.g("G.Hw[1].Hand") - (s0 - b.g("Plant.StockA")), -0.9, 0.9)
        b.check(name + ": question, refusal", [b.ph(A, "Decision") == 4, b.ph(A, "RestWhy")], [False, 0])
        b.restart()
        b.check(name + ": ends", b.ph(A), COMPLETE)
        b.check(name + ": A in the vessel, kg", b.g("Plant.Vessel"), 298.4, 301.6)
        b.check(name + ": taken from the tank, kg", b.g("G.Hw[1].Used"), 298, 302)
    b.fresh()
    b.held(300.0, 270.0)
    b.hand("XV_A1", True)
    b.run(20)
    b.hand("XV_A1", False)
    b.run(12)
    b.restart()
    b.check("past the target: over tolerance, a decision", [b.ph(A), b.ph(A, "Decision")], [RUN, 2])
    return b


def H5():
    """the valve of another material by hand in the hold: not counted, a question at RESTART, also when the scale hides it; B from START"""
    b = Bench()
    b.held()
    b.hand("XV_B2", True)
    b.run(20)
    b.cmd(A, "Ack")
    b.cmd(A, "Restart")
    b.run(1)
    b.check("RESTART with the valve open: state, refused", [b.ph(A), b.ph(A, "Refused")], [HELD, 320])
    b.hand("XV_B2", False)
    b.run(12)
    b.check("counted by hand, kg", b.g("G.Hw[1].Hand"), 0.0)
    b.check("other material, estimated, kg", b.g("G.Hw[1].Other"), 5, 8)
    b.w("Plant.WJump", -(b.g("Plant.Vessel") - 0.0) + b.g("G.Hw[1].WHold"))        # the scale hides it
    b.run(10)
    b.cmd(A, "Restart")
    b.run(1)
    b.check("RESTART: state, refused, question", [b.ph(A), b.ph(A, "Refused"), b.ph(A, "Decision")], [HELD, 318, 4])
    b.fresh()
    b.start(A, 100.0, 0.0)
    b.until(lambda: b.g("G.Net") > 40, 100)
    b.w("XV_B2.OpMode", 1)
    b.run(0.2)
    b.w("XV_B2.OpOpen", True)
    b.run(2)
    b.check("opened during the dose: held, cause", [b.ph(A) in (HOLDING, HELD), b.ph(A, "HoldCause")], [True, 13])
    b.hand("XV_B2", False)
    b.fresh()
    b.hand("XV_B2", True)
    b.run(5)
    b.w("G.Ph[1].P[1]", 100.0)
    b.cmd(A, "Start")
    b.run(0.5)
    b.check("START with B open: state, refused", [b.ph(A), b.ph(A, "Refused")], [IDLE, 104])
    return b


def H6():
    """RESTART while the own valve is still open by hand, and right after it was shut"""
    b = Bench()
    b.held()
    b.hand("XV_A2", True)
    b.run(10)
    b.cmd(A, "Restart")
    b.run(1)
    b.check("valve open: state, refused", [b.ph(A), b.ph(A, "Refused")], [HELD, 320])
    b.hand("XV_A2", False)
    b.cmd(A, "Restart")
    b.run(1)
    b.check("just shut: state, refused (not at rest, or not proven shut)", [b.ph(A), b.ph(A, "Refused") in (317, 320)], [HELD, True])
    b.run(12)
    b.restart()
    b.check("then: ends, vessel kg", [b.ph(A), abs(b.g("Plant.Vessel") - 300) < 1.6], [COMPLETE, True])
    return b


def H7():
    """ACK, early and late, answers nothing; ACCEPT not while the question is open; after the answer it is"""
    b = Bench()
    b.start(A, 300.0, 0.0)
    b.until(lambda: b.g("G.Net") > 100, 200)
    b.w("Plant.WJump", 40.0)
    b.until(lambda: b.ph(A) == HELD, 30)
    b.check("cause: weighing fault", b.ph(A, "HoldCause"), 3)
    b.run(60)
    for c in ("Ack", "Accept", "Ack", "Accept"):
        b.cmd(A, c)
        b.run(20)
    b.check("ACK, ACCEPT: state, question", [b.ph(A), b.ph(A, "Decision")], [HELD, 4])
    b.cmd(A, "WtOff")
    b.run(1)
    b.check("answered: question closed, fault decision back", b.ph(A, "Decision"), 3)
    b.cmd(A, "Accept")
    b.until(lambda: b.ph(A) == COMPLETE, 30)
    b.check("ACCEPT: state; actual minus vessel, kg", [b.ph(A), abs(b.ph(A, "Actual") - b.g("Plant.Vessel")) < 1.1], [COMPLETE, True])
    b.fresh()                                              # ACCEPT pressed too early is not remembered
    b.start(A, 300.0, 0.0)
    b.until(lambda: b.g("G.Net") > 100, 200)
    b.w("Plant.WJump", 40.0)
    b.run(30)
    b.cmd(A, "Accept")
    b.run(1)
    b.cmd(A, "WtOff")
    b.run(1)
    b.restart()
    b.check("ACCEPT during the question, answer, RESTART: vessel, kg", b.g("Plant.Vessel"), 298.4, 301.6)
    return b


def H8():
    """the question stays open over a CPU start and is answered after it; both commands at once answer nothing"""
    b = Bench()
    b.held()
    b.w("Plant.WJump", 15.0)
    b.run(10)
    b.cmd(A, "Restart")
    b.run(1)
    w0 = b.g("G.Hw[1].WHold")
    b.s.restart()
    b.run(0.2)
    b.cmd(A, "WtIn")                                       # not at rest yet
    b.run(15)
    b.check("after the CPU start: state, question, W_hold moved", [b.ph(A), b.ph(A, "Decision"), abs(b.g("G.Hw[1].WHold") - w0) < 0.1], [HELD, 4, True])
    b.cmd(A, "WtIn")
    b.cmd(A, "WtOff")
    b.run(1)
    b.check("both at once: still open", [b.ph(A, "Decision"), b.g("G.Hw[1].NDec")], [4, 0])
    b.cmd(A, "WtOff")
    b.run(1)
    b.restart()
    b.check("ends, vessel kg", [b.ph(A), abs(b.g("Plant.Vessel") - 300) < 1.6], [COMPLETE, True])
    return b


def H9():
    """a bad scale during the question: no answer taken, no RESTART; good again: the question; a cable break in the feed: RESTART goes on"""
    b = Bench()
    b.held()
    b.w("Plant.WJump", 15.0)
    b.run(10)
    b.cmd(A, "Restart")
    b.run(1)
    b.w("Plant.WJump", 4000.0)
    b.run(10)
    b.cmd(A, "WtIn")
    b.run(1)
    b.cmd(A, "Restart")
    b.run(1)
    b.check("bad: state, refused, shown, decisions", [b.ph(A), b.ph(A, "Refused"), b.g("G.Hw[1].Say"), b.g("G.Hw[1].NDec")], [HELD, 319, 5, 0])
    b.w("Plant.WJump", 15.0)
    b.run(20)
    b.check("good again: question", b.ph(A, "Decision"), 4)
    b.fresh()
    b.start(A, 300.0, 0.0)
    b.until(lambda: b.g("G.Net") > 100, 200)
    b.w("Plant.WJump", 4000.0)
    b.run(20)
    b.w("Plant.WJump", 0.0)
    b.run(20)
    b.check("cable break in coarse feed, repaired: state, refusal", [b.ph(A), b.ph(A, "RestWhy")], [HELD, 0])
    b.restart()
    b.check("ends, vessel kg", [b.ph(A), abs(b.g("Plant.Vessel") - 300) < 1.6], [COMPLETE, True])
    return b


def H10():
    """a power loss in the feed: no question by itself, the end is right; with a step of the scale meanwhile: the question"""
    b = Bench()
    for at in (20.0, 100.0, 291.0):
        for kg in (0.0, 15.0, -15.0):
            b.fresh()
            b.start(A, 300.0, 0.0)
            b.until(lambda: b.g("G.Net") > at, 300)
            b.s.restart()
            b.w("Plant.WJump", kg)
            b.run(20)
            b.cmd(A, "Ack")
            b.cmd(A, "Restart")
            b.run(1)
            if kg:
                b.check("at %g kg, %+.0f kg: question" % (at, kg), [b.ph(A), b.ph(A, "Decision")], [HELD, 4])
            else:
                b.check("at %g kg: goes on, question" % at, [b.ph(A) in (RESTARTING, RUN), b.ph(A, "Decision") == 4], [True, False])
                b.until(lambda: b.ph(A) in (COMPLETE, HELD), 400)
                b.check("at %g kg: vessel, kg" % at, b.g("Plant.Vessel"), 298.4, 301.6)
    return b


def H11():
    """STOP and ABORT: the end weight is that of the scale at rest; with a broken cable, or a step, the last sure one, marked; tank level for the stock"""
    b = Bench()
    for c, end in (("Stop", STOPPED), ("Abort", ABORTED)):
        for name, kg in (("scale good", 0.0), ("cable broken", 4000.0), ("step of 40 kg", 40.0)):
            b.fresh()
            b.start(A, 300.0, 0.0)
            s0 = b.g("Plant.StockA")
            b.until(lambda: b.g("G.Net") > 100, 200)
            b.w("Plant.WJump", kg)
            b.cmd(A, c)
            b.until(lambda: b.ph(A) == end, 100)
            b.check("%s, %s: final when it shows its end" % (c, name), b.g("G.Hw[1].Pend"), False)
            b.run(30)
            v = b.g("Plant.Vessel")
            b.check("%s, %s: booked minus vessel, kg" % (c, name), b.ph(A, "Actual") - v, -1.6, 1.6)
            b.check("%s, %s: marked, source" % (c, name), [b.g("G.Hw[1].Last"), b.g("G.Hw[1].Src")], [kg != 0, 1 if kg else 0])
            b.check("%s, %s: tank minus booked use, kg" % (c, name), s0 - b.g("Plant.StockA") - b.g("G.Hw[1].Used"), -3, 3)
    b.fresh()
    b.start(A, 300.0, 0.0)
    b.until(lambda: b.g("G.Net") > 100, 200)
    b.cmd(A, "Stop")
    b.run(4)
    b.s.restart()
    b.run(30)
    b.check("power loss while stopping: state, final, booked minus vessel within 1.6 kg", [b.ph(A), b.g("G.Hw[1].Pend"), abs(b.ph(A, "Actual") - b.g("Plant.Vessel")) < 1.6], [STOPPED, False, True])
    x = b.ph(A, "Actual")
    b.s.restart()
    b.run(5)
    b.check("kept over another one", b.ph(A, "Actual") == x, True)
    return b


def H12():
    """a valve that does not shut, STOP: nothing final while the scale moves, RESET refused, the batch record waits; then the scale, marked"""
    b = Bench()
    b.batch()
    b.until(lambda: b.g("G.Net") > 100, 900)
    s0 = b.g("Plant.StockA") + b.g("Plant.Vessel")
    b.w("Plant.XV_A1_Stuck", 3)
    b.w("Plant.XV_A1_StuckPos", 30.0)
    b.cmd(PROC, "Stop")
    b.run(40)
    b.check("40 s: dose, batch, history", [b.ph(A), b.ph(PROC), b.g("Rep.NHist")], [STOPPING, STOPPING, 0])
    b.w("Plant.XV_A1_Stuck", 0)
    b.run(30)
    b.check("shut: dose, batch, history", [b.ph(A), b.ph(PROC), b.g("Rep.NHist")], [STOPPED, STOPPED, 1])
    r = "Rep.Hist[0].Stp[1]."
    b.check("reported minus vessel, kg", b.g(r + "Actual") - b.g("Plant.Vessel"), -1, 1)
    b.check("leak, source", [b.g(r + "Hw.Leak"), b.g(r + "Hw.Src")], [True, 1])
    b.check("consumption of the batch minus vessel, kg", b.g("Rep.Hist[0].ConsA") - b.g("Plant.Vessel"), -12, 12)
    return b


def H13():
    """a weighing by hand that was spoilt by a step, also one that cancels the kg by hand: the question, only an answer closes it"""
    b = Bench()
    for kg in (15.0, -4.0, None):
        b.fresh()
        b.held()
        b.hand("XV_A2", True)
        b.run(10)
        if kg is not None:
            b.w("Plant.WJump", kg)
        b.run(5)
        b.hand("XV_A2", False)
        b.run(4)
        if kg is None:                                     # cancels it in one step, before the scale is at rest
            b.w("Plant.WJump", b.g("G.Hw[1].WHold") - b.g("Plant.Vessel"))
        b.run(15)
        b.cmd(A, "Ack")
        b.cmd(A, "Restart")
        b.run(1)
        b.check("step %s: state, question, by hand booked" % kg, [b.ph(A), b.ph(A, "Decision"), b.g("G.Hw[1].Hand")], [HELD, 4, 0.0])
        b.check("step %s: shown as not weighed, kg" % kg, b.g("G.Hw[1].HandNo"), 5, 7)
    b.fresh()
    s0 = b.g("Plant.StockA")
    b.held()
    b.hand("XV_A1", True)
    b.run(10)
    b.w("Plant.WJump", -20.0)
    b.run(5)
    b.hand("XV_A1", False)
    b.run(15)
    b.cmd(A, "Stop")
    b.run(30)
    b.check("STOP after it: marked, source", [b.ph(A), b.g("G.Hw[1].Last"), b.g("G.Hw[1].Src")], [STOPPED, True, 1])
    b.check("STOP after it: tank minus booked use, kg", s0 - b.g("Plant.StockA") - b.g("G.Hw[1].Used"), -3, 3)
    return b


def H14():
    """a step of the scale between 10 and 26 kg in the feed holds the dose; the normal feed does not; a step after RESTART, before the feed"""
    b = Bench()
    for kg in (12.0, 20.0, -12.0, -20.0, 40.0):
        b.fresh()
        b.start(A, 300.0, 0.0)
        b.until(lambda: b.g("G.Net") > 100, 200)
        b.w("Plant.WJump", kg)
        b.run(3)
        b.check("%+.0f kg: held, cause" % kg, [b.ph(A) in (HOLDING, HELD), b.ph(A, "HoldCause")], [True, 3])
        b.run(20)
        b.cmd(A, "Ack")
        b.cmd(A, "Restart")
        b.run(1)
        b.check("%+.0f kg: question" % kg, b.ph(A, "Decision"), 4)
    b.fresh()
    b.held()
    b.cmd(A, "Restart")
    b.run(1)
    v = b.g("Plant.Vessel")
    b.w("Plant.WJump", 6.0)
    b.run(15)
    b.check("6 kg between RESTART and feed: state, question, kg fed", [b.ph(A), b.ph(A, "Decision"), b.g("Plant.Vessel") - v < 0.2], [HELD, 4, True])
    return b


def H15(part=0):
    """no number as weight, in the feed, in the hold and in the question; in the memory of the hold"""
    b = Bench()
    nan = float("nan")
    b.start(A, 300.0, 0.0)
    b.until(lambda: b.g("G.Net") > 100, 200)
    b.s["WT01.filt"] = nan                                      # the library puts its own memory right: the dose goes on
    b.until(lambda: b.ph(A) != RUN, 200)
    b.check("filter spoiled in the feed: complete", b.ph(A), COMPLETE, COMPLETE)
    b.check("kg", b.g("Plant.Vessel"), 298.5, 301.5)
    b.fresh()
    b.start(A, 300.0, 0.0)
    b.until(lambda: b.g("G.Net") > 100, 200)
    b.w("Plant.WJump", nan)                                     # the signal itself is no number
    b.s.cycle(2)
    b.check("signal no number: weight taken as bad at once", b.g("DoseA.WtOut"), True, True)
    b.run(5)
    b.check("signal no number in the feed: held, feeding", [b.ph(A) in (HOLDING, HELD), b.g("G.DoseACoarse")], [True, False])
    b.w("Plant.WJump", 0.0)
    names = [n for n, a, t, r in b.s.leaves() if n.upper().startswith("DOSEA.W.") and t in ("REAL", "LREAL") and ".BLANK." not in n.upper()]
    b.notes["numbers of the hold"] = len(names)
    wrong = []
    for n in names[part::3]:
        b.fresh()
        b.held(60.0, 30.0)
        b.s[n] = nan
        b.run(20)
        b.cmd(A, "Ack")
        b.cmd(A, "Restart")
        b.run(1)
        if b.ph(A, "Decision") == 4:
            b.cmd(A, "WtIn")
            b.run(1)
            b.cmd(A, "Restart")
        b.until(lambda: b.ph(A) == COMPLETE, 200)
        if b.ph(A) != COMPLETE or abs(b.g("Plant.Vessel") - 60) > 1.6 or not math.isfinite(b.ph(A, "Actual")):
            wrong.append([n, b.ph(A), b.g("Plant.Vessel"), b.ph(A, "Actual")])
    b.check("one number after the other spoiled: wrong ends", wrong, [])
    return b


def H15b():
    """H15, the second third of the numbers"""
    return H15(1)


def H15c():
    """H15, the last third"""
    return H15(2)


def H16():
    """CIP broken off: the clean flag is gone, no batch; the next CIP takes the liquid; opened by hand it counts too; heating and trip acknowledged by the batch reset"""
    b = Bench()
    b.w("Ilk.SetClean", True)
    b.run(1)
    b.check("clean", b.g("G.Clean"), True)
    b.start(CIP, 0)
    b.until(lambda: b.ph(CIP, "StepNo") == 3, 60)
    b.w("Plant.RetBlocked", True)
    b.until(lambda: b.g("Plant.Vessel") > 30, 300)
    b.cmd(CIP, "Abort")
    b.run(20)
    b.w("Plant.RetBlocked", False)
    b.check("broken off: clean flag, liquid", [b.g("G.Clean"), b.g("G.CipLiq")], [False, True])
    b.cmd(CIP, "Ack")
    b.run(0.5)
    b.cmd(CIP, "Reset")
    b.run(1)
    b.start(CIP, 0)
    b.until(lambda: b.ph(CIP) in (COMPLETE, HELD), 6000)
    b.check("a new CIP: state, clean, liquid", [b.ph(CIP), b.g("G.Clean"), b.g("G.CipLiq")], [COMPLETE, True, False])
    b.cmd(CIP, "Reset")
    b.run(1)
    b.hand("XV_CS", True)
    b.run(5)
    b.hand("XV_CS", False)
    b.run(10)
    b.check("supply valve by hand: clean, liquid", [b.g("G.Clean"), b.g("G.CipLiq")], [False, True])
    b.s.restart()
    b.run(5)
    b.check("after a CPU start", b.g("G.CipLiq"), True)
    return b


def H17():
    """the content of an aborted batch: TRANSFER needs a release, logged, for one START; a finished batch none"""
    b = Bench()
    b.batch()
    b.until(lambda: b.g("G.Net") > 100, 900)
    b.cmd(PROC, "Abort")
    b.until(lambda: b.ph(PROC) == ABORTED, 60)
    b.cmd(PROC, "Ack")
    b.run(1)
    b.cmd(PROC, "Reset")
    b.run(6)
    b.s.restart()
    b.run(5)
    b.w("G.Ph[6].P[1]", 1.0)
    b.cmd(XFER, "Start")
    b.run(1)
    b.check("without release: state, refused", [b.ph(XFER), b.ph(XFER, "Refused")], [IDLE, 116])
    b.w("Xfer.OpRelease", True)
    b.run(1)
    b.cmd(XFER, "Start")
    b.until(lambda: b.ph(XFER) == COMPLETE, 300)
    b.check("released: state, still marked", [b.ph(XFER), b.g("G.Reject")], [COMPLETE, False])
    return b


def H18(part=0):
    """a dosing valve stuck open, then ABORT, STOP or nothing: alarm within 11 s, never ABORTED or STOPPED while it is open, however the scale stands; a person's ACK ends it, the procedure's does not, and the alarm stays"""
    b = Bench()
    for cmd, pos in ((("Abort", 100.0), ("Abort", 30.0)), (("Stop", 100.0), ("Abort", 5.0)), (("", 30.0), ("Stop", 5.0)))[part]:
        b.fresh()
        b.start(A, 300.0, 0.0)
        b.run(60)
        b.w("Plant.XV_A1_StuckPos", pos)
        b.w("Plant.XV_A1_Stuck", 3)
        b.run(2)
        if cmd:
            b.cmd(A, cmd)
        w = "%s, %g %% open: " % (cmd or "no command", pos)
        b.check(w + "alarm after, s", b.until(lambda: b.ph(A, "NotShut"), 30), 7, 11)
        want = {"Abort": ABORTING, "Stop": STOPPING, "": HELD}[cmd]
        seen = set()
        for i in range(240):
            b.run(10)
            seen.add(b.ph(A))
            if i == 100:
                b.w("G.Ph[1].AckProc", True)
        b.check(w + "states in 40 min", sorted(seen), [want])
        b.check(w + "alarm still there", b.ph(A, "NotShut"), True)
        if cmd:
            b.cmd(A, "Ack")
            b.run(1)
            b.check(w + "a person's ACK ends it, alarm stays", [b.ph(A), b.ph(A, "NotShut")], [want + 1, True])
        b.w("Plant.XV_A1_Stuck", 0)
        b.run(20)
        b.check(w + "valve shut: alarm gone", b.ph(A, "NotShut"), False)
    return b


def H18b():
    """as H18"""
    return H18(1)


def H18c():
    """as H18"""
    return H18(2)


def H19():
    """after a person's ACK ended a dose whose valve is still open: no dose, transfer, cleaning or batch starts, with the valve's fault reset in every tick too; agitate and temperature, which add nothing, do"""
    b = Bench()
    par = {A: (100, 0), B: (100, 0), C: (5, 0), AGIT: (50,), TEMP: (40, 1, 10), XFER: (1,), CIP: (0,), PROC: ()}
    for pos in (100.0, 5.0):
        for ph, want in ((A, 112), (B, 104), (C, 104), (XFER, 104), (CIP, 104), (PROC, 114), (AGIT, None), (TEMP, None)):
            b.fresh()
            b.start(A, 300.0, 0.0)
            b.run(60)
            b.w("Plant.XV_A1_StuckPos", pos)
            b.w("Plant.XV_A1_Stuck", 3)
            b.run(2)
            b.cmd(A, "Abort")
            b.run(30)
            b.cmd(A, "Ack")
            b.run(1)
            b.cmd(A, "Reset")
            b.run(1)
            w = "%g %% open, START of phase %d: " % (pos, ph)
            b.check(w + "dose A was reset", b.ph(A), IDLE)
            empty = ph in (CIP, PROC)
            b.w("Plant.Vessel", 0.0 if empty else 200.0)
            b.run(10 if not empty else 1)
            if ph == PROC:
                b.w("Rcp.SelId", 1)
                b.w("Rcp.SelSize", 800.0)
                b.w("Rcp.OpLoad", True)
            started = False
            for i in range(300):
                b.w("XV_A1.OpReset", True)
                if empty:
                    b.w("Plant.Vessel", 0.0)
                    b.w("Ilk.SetClean", True)
                for j, v in enumerate(par[ph], 1):
                    b.w("G.Ph[%d].P[%d]" % (ph, j), float(v))
                b.cmd(ph, "Start")
                b.s.cycle(1)
                started = started or b.ph(ph) != IDLE
            if want is None:
                b.check(w + "starts", started, True)
            else:
                b.check(w + "started, refused", [started, b.ph(ph, "Refused")], [False, want])
            if ph == PROC:
                b.check(w + "the only check that fails is the devices", [b.g("Proc.ChkWhy[%d]" % i) for i in range(1, 9)], [0, 0, 0, 0, 0, 0, 12, 0])
            b.check(w + "alarm", b.ph(A, "NotShut"), True)
    for shut in (False, True):                              # emptying by hand: only when the dosing valve is proven closed
        b.fresh()
        b.start(A, 300.0, 0.0)
        b.run(60)
        b.w("Plant.XV_A1_StuckPos", 5.0)
        b.w("Plant.XV_A1_Stuck", 3)
        b.run(2)
        b.cmd(A, "Abort")
        b.run(30)
        b.cmd(A, "Ack")
        b.run(1)
        b.cmd(A, "Reset")
        b.run(2)
        if shut:
            b.w("Plant.XV_A1_Stuck", 0)
            b.run(20)
        v0 = b.g("Plant.Vessel")
        b.hand("XV_OUT", True)
        b.hand("XV_P1", True)
        b.run(20)
        b.w("P_TR.OpMode", 1)
        b.run(0.3)
        b.w("P_TR.OpStart", True)
        b.run(60)
        b.check("by hand, dosing valve %s: outlet open, pump runs, vessel gets emptier" % ("closed" if shut else "open"),
                [b.g("XV_OUT.Opened"), b.g("Plant.P_TR_Run"), b.g("Plant.Vessel") < v0 - 50], [shut] * 3)
    return b


def H20():
    """a full product tank: its route valve shuts and the transfer pump stops, by hand too; a running TRANSFER is held, and goes on after the tank is emptied, only by a person's RESTART"""
    b = Bench()
    for tank, n in (("P1", 1), ("P2", 2)):
        b.fresh()                                             # by hand
        b.w("Plant." + tank, 2800.0)
        b.w("Plant.Vessel", 600.0)
        b.run(10)
        b.hand("XV_OUT", True)
        b.hand("XV_" + tank, True)
        b.run(20)
        b.w("P_TR.OpMode", 1)
        b.run(0.3)
        b.w("P_TR.OpStart", True)
        b.run(20)
        b.check(tank + " by hand: the pump runs before", b.g("Plant.P_TR_Run"), True)
        b.run(300)
        b.check(tank + " by hand: kg in the tank", b.g("Plant." + tank), 2940.0, 2960.0)
        b.check(tank + " by hand: pump runs, route valve shut", [b.g("Plant.P_TR_Run"), b.g("XV_%s.Closed" % tank)], [False, True])
        b.w("Plant." + tank, 2000.0)
        b.run(60)
        b.check(tank + " by hand, tank emptied: the pump starts by itself", b.g("Plant.P_TR_Run"), False)
        b.fresh()                                             # TRANSFER, the tank fills from elsewhere too
        b.w("Plant." + tank, 2300.0)
        b.w("Plant.Vessel", 600.0)
        b.run(10)
        b.start(XFER, n)
        b.until(lambda: b.g("Plant.P_TR_Run"), 60)
        b.run(20)
        b.w("Plant." + tank, b.g("Plant." + tank) + 400.0)
        b.until(lambda: b.ph(XFER) == HELD, 300)
        b.run(30)
        b.check(tank + " TRANSFER: held, cause, pump runs", [b.ph(XFER), b.ph(XFER, "HoldCause"), b.g("Plant.P_TR_Run")], [HELD, 15, False])
        b.check(tank + " TRANSFER: kg in the tank", b.g("Plant." + tank), 2940.0, 2960.0)
        b.cmd(XFER, "Ack")
        b.run(0.3)
        b.cmd(XFER, "Restart")
        b.run(60)
        b.check(tank + " RESTART with the tank still full: held, kg", [b.ph(XFER), round(b.g("Plant." + tank)) <= 2960], [HELD, True])
        b.w("Plant." + tank, 1000.0)
        b.run(60)
        b.check(tank + " emptied: goes on by itself", b.ph(XFER), HELD)
        b.cmd(XFER, "Ack")
        b.run(0.3)
        b.cmd(XFER, "Restart")
        b.until(lambda: b.ph(XFER) == COMPLETE, 600)
        b.check(tank + " RESTART after that: COMPLETE, rest in the vessel", [b.ph(XFER), b.g("Plant.Vessel") < 6.0], [COMPLETE, True])
        b.fresh()                                             # just enough room: no alarm
        b.w("Plant." + tank, 2300.0)
        b.w("Plant.Vessel", 600.0)
        b.run(10)
        b.start(XFER, n)
        b.until(lambda: b.ph(XFER) in (COMPLETE, HELD), 900)
        b.check(tank + " 600 kg into 2300: COMPLETE, alarms", [b.ph(XFER), b.ph(XFER, "Alarms")], [COMPLETE, 0])
        b.fresh()                                             # a content that is no number counts as full
        b.w("Plant.Vessel", 600.0)
        b.run(10)
        b.start(XFER, n)
        b.until(lambda: b.g("Plant.P_TR_Run"), 60)
        b.w("Plant." + tank, float("nan"))
        b.run(30)
        b.check(tank + " no number: held, pump runs", [b.ph(XFER), b.g("Plant.P_TR_Run")], [HELD, False])
    return b


def H21():
    """the OTHER tank is full and its route valve stands half open: a running TRANSFER is held with cause 15 instead of standing in Pumping without a word; RESTART after the valve is right. A valve only on its way costs nothing"""
    b = Bench()
    for own, oth, n in (("P1", "P2", 1), ("P2", "P1", 2)):
        b.fresh()
        b.w("Plant.Vessel", 600.0)
        b.run(10)
        b.start(XFER, n)
        b.until(lambda: b.g("Plant.P_TR_Run"), 60)
        b.run(20)
        b.w("Plant.XV_%s_StuckPos" % oth, 50.0)
        b.w("Plant.XV_%s_Stuck" % oth, 3)
        b.w("Plant." + oth, 2960.0)
        t = b.until(lambda: b.ph(XFER) in (HOLDING, HELD), 1800)
        b.check("to %s, %s full and its valve half open: held after, s" % (own, oth), t, 8, 20)
        b.run(20)
        b.check("... state, cause, alarms, pump runs", [b.ph(XFER), b.ph(XFER, "HoldCause"), b.ph(XFER, "Alarms") > 0, b.g("Plant.P_TR_Run")], [HELD, 15, True, False])
        b.w("Plant.XV_%s_Stuck" % oth, 0)
        b.run(20)
        b.w("XV_%s.OpReset" % oth, True)
        b.run(5)
        b.cmd(XFER, "Ack")
        b.run(0.3)
        b.cmd(XFER, "Restart")
        b.until(lambda: b.ph(XFER) == COMPLETE, 900)
        b.check("... valve right again, RESTART: COMPLETE, rest in the vessel below 6 kg", [b.ph(XFER), b.g("Plant.Vessel") < 6.0], [COMPLETE, True])
        b.fresh()
        b.w("Plant.Vessel", 600.0)
        b.run(10)
        b.start(XFER, n)
        b.until(lambda: b.g("Plant.P_TR_Run"), 60)
        b.run(20)
        b.w("Plant." + oth, 2960.0)                             # full, its valve closed all the time
        b.until(lambda: b.ph(XFER) in (COMPLETE, HELD), 900)
        b.check("to %s, %s full, its valve closed: COMPLETE, alarms" % (own, oth), [b.ph(XFER), b.ph(XFER, "Alarms")], [COMPLETE, 0])
    return b


def H22():
    """a dosing valve stuck open in ABORTING or STOPPING: an ACK of a person on the procedure does not end it, an ACK on the dose does"""
    b = Bench()
    for cmd, want in (("Abort", ABORTING), ("Stop", STOPPING)):
        b.fresh()
        b.start(A, 300.0, 0.0)
        b.run(60)
        b.w("Plant.XV_A1_StuckPos", 100.0)
        b.w("Plant.XV_A1_Stuck", 3)
        b.run(2)
        b.cmd(A, cmd)
        b.run(60)
        for _ in range(5):
            b.cmd(PROC, "Ack")
            b.run(2)
        b.check(cmd + ", ACK on the procedure: dose", b.ph(A), want)
        b.cmd(A, "Ack")
        b.run(1)
        b.check(cmd + ", ACK on the dose: dose", b.ph(A), want + 1)
    return b


def H23():
    """a tank content below zero is no content: no TRANSFER into it, a running one is held, no batch for it"""
    b = Bench()
    for tank, n in (("P1", 1), ("P2", 2)):
        for x in (-1e30, -50.0):
            b.fresh()
            b.w("Plant.Vessel", 600.0)
            b.w("Plant." + tank, x)
            b.run(10)
            b.start(XFER, n)
            b.run(60)
            b.check("%s := %g before START: pump runs, tank counts as full" % (tank, x), [b.g("Plant.P_TR_Run"), b.g("G.%sFull" % tank)], [False, True])
            b.fresh()
            b.w("Plant.Vessel", 600.0)
            b.run(10)
            b.start(XFER, n)
            b.until(lambda: b.g("Plant.P_TR_Run"), 60)
            b.w("Plant." + tank, x)
            b.run(30)
            b.check("%s := %g in Pumping: state, cause, pump runs" % (tank, x), [b.ph(XFER), b.ph(XFER, "HoldCause"), b.g("Plant.P_TR_Run")], [HELD, 15, False])
    return b


def cip_off(b, kg):
    """a CIP broken off with kg of cleaning liquid in the vessel, everything reset"""
    b.start(CIP, 0)
    b.until(lambda: b.ph(CIP, "StepNo") == 3, 60)
    b.w("Plant.RetBlocked", True)
    b.until(lambda: b.g("Plant.Vessel") > min(kg, 45.0), 600)
    b.cmd(CIP, "Abort")
    b.run(20)
    b.cmd(CIP, "Ack")
    b.run(0.5)
    b.cmd(CIP, "Reset")
    b.run(1)
    b.w("Plant.Vessel", kg)
    b.run(10)


def R1():
    """a valve that hangs at the end of the feed: no dose COMPLETE, no ACCEPT, while a device is not proven closed; what is booked is in the vessel"""
    b = Bench()
    for v, pos, net in (("XV_A2", 30.0, 295.0), ("XV_A2", 60.0, None), ("XV_A1", 10.0, 280.0), ("XV_A1", 60.0, None)):
        b.fresh()
        b.start(A, 300.0, 0.0)
        if net:
            b.until(lambda: b.g("G.Net") > net, 400)
        else:
            b.until(lambda: b.ph(A, "StepNo") == 5, 400)
            if v == "XV_A2":
                b.until(lambda: not b.g("G.DoseAFine"), 100)
        b.w("Plant.%s_Stuck" % v, 3)
        b.w("Plant.%s_StuckPos" % v, pos)
        early = 0
        for k in range(400):
            b.s.cycle(1)
            if b.ph(A, "StepNo") == 9:
                b.cmd(A, "Accept")
            if b.ph(A) == COMPLETE and not (b.g("XV_A1.Closed") and b.g("XV_A2.Closed")):
                early += 1
        nm = "%s at %g %%: " % (v, pos)
        b.check(nm + "ticks COMPLETE with the valve open; state, cause", [early, b.ph(A), b.ph(A, "HoldCause")], [0, HELD, 4])
        b.w("Plant.%s_Stuck" % v, 0)
        b.run(15)
        b.cmd(A, "Ack")
        b.cmd(A, "Restart")
        b.run(1)
        b.check(nm + "shut, RESTART: the question", b.ph(A, "Decision"), 4)
        b.cmd(A, "WtIn")
        b.run(1)
        b.w(v + ".OpReset", True)                          # the valve's own fault is latched
        b.run(0.5)
        b.cmd(A, "Restart")
        b.until(lambda: b.ph(A, "StepNo") == 9 or b.ph(A) == COMPLETE, 60)
        b.cmd(A, "Accept")
        b.until(lambda: b.ph(A) == COMPLETE, 60)
        b.check(nm + "accepted: actual minus vessel, kg", [b.ph(A), abs(b.ph(A, "Actual") - b.g("Plant.Vessel")) < 1.1], [COMPLETE, True])
    return b


def acc_batch(b):
    """the dose of a batch held by a fault and accepted while the batch is HELD"""
    b.fresh()
    b.batch()
    b.until(lambda: b.g("G.Net") > 100, 900)
    for v in ("XV_A1", "XV_A2"):
        b.w("Plant.%s_Stuck" % v, 1)
    b.until(lambda: b.ph(PROC) == HELD, 60)
    for v in ("XV_A1", "XV_A2"):
        b.w("Plant.%s_Stuck" % v, 0)
    b.run(15)
    b.cmd(A, "Accept")
    b.run(8)


def R2():
    """ACCEPT in a held batch, then by hand, or a step of the scale with both answers; HOLD in every tick round the end of a dose: the end weight is what is in the vessel"""
    b = Bench()
    for how in ("nothing", "by hand", "In", "Off"):
        acc_batch(b)
        v0 = b.g("Plant.Vessel")
        if how == "by hand":
            b.hand("XV_A1", True)
            b.run(10)
            b.hand("XV_A1", False)
        elif how == "In":
            b.w("Plant.Vessel", v0 + 20.0)
        elif how == "Off":
            b.w("Plant.WJump", 20.0)
        b.run(15)
        b.cmd(PROC, "Restart")
        b.run(1)
        if how in ("In", "Off"):
            b.check(how + ": the question", b.ph(A, "Decision"), 4)
            b.cmd(A, "Wt" + how)
            b.run(1)
            b.check(how + ": accepted again?", b.ph(A, "Decision"), 3)
            if how == "In":
                b.cmd(A, "Accept")
                b.run(8)
            b.cmd(PROC, "Restart")
        b.until(lambda: b.g("Rep.Cur.NSteps") >= 1, 600)
        r = "Rep.Cur.Stp[1]."
        if how == "Off":
            b.check("Off, not accepted again: the dose goes on to its target, kg", b.g(r + "Actual"), 517, 523)
            continue
        b.check(how + ": reported minus vessel at the end of the dose, kg", b.g(r + "Actual") - (v0 + {"by hand": b.g(r + "Hw.Hand"), "In": 20.0}.get(how, 0.0)), -1.1, 1.1)
        b.check(how + ": by hand counted", b.g(r + "Hw.Hand") > 20, how == "by hand")
    b.fresh()
    b.start(A, 20.0, 0.0)
    n = 0
    while b.ph(A) == RUN and n < 3000:
        b.s.cycle(1)
        n += 1
    bad = []
    for d in range(0, 8):
        b.fresh()
        b.start(A, 20.0, 0.0)
        b.s.cycle(n - d)
        b.cmd(A, "Hold")
        b.run(12)
        if b.ph(A) != HELD:
            continue
        b.hand("XV_A1", True)
        b.run(8)
        b.hand("XV_A1", False)
        b.run(15)
        b.cmd(A, "Restart")
        b.until(lambda: b.ph(A) == COMPLETE or b.ph(A, "StepNo") == 9, 60)
        if abs(b.ph(A, "Actual") - b.g("Plant.Vessel")) > 1.1 or b.ph(A) == COMPLETE:
            bad.append([d, b.ph(A), b.ph(A, "Actual"), b.g("Plant.Vessel")])
    b.check("HOLD round the end, then 25 kg by hand: over tolerance must be decided", bad, [])
    return b


def R3():
    """a dose whose START was refused books nothing of the batch before it"""
    b = Bench()
    b.batch(3, 700.0)
    b.until(lambda: b.g("Rep.Cur.NSteps") >= 1, 1500)
    b.run(5)
    b.cmd(PROC, "Stop")
    b.until(lambda: b.ph(PROC) == STOPPED, 100)
    b.cmd(PROC, "Ack")
    b.run(1)
    b.cmd(PROC, "Reset")
    b.run(8)
    b.w("Plant.Vessel", 0.0)
    b.run(20)
    first = [b.g("Rep.Hist[0].Cons" + m) for m in "ABC"]
    b.check("the first batch took something", max(first) > 10, True)
    tot = [b.g("Rep.Tot" + m) for m in "ABC"]
    b.w("Ilk.SetClean", True)
    b.w("Rcp.OpLoad", True)
    b.run(1)
    b.cmd(PROC, "Start")
    b.s.cycle(1)
    ph = b.g("Rcp.CR.S[1].Ph")
    v = {A: "XV_A1", B: "XV_B1"}[ph]
    b.w(v + ".OpMode", 1)
    b.run(10)
    b.check("START of the dose refused, batch held: cause", [b.ph(ph), b.ph(PROC), b.ph(PROC, "HoldCause")], [IDLE, HELD, 8])
    b.cmd(PROC, "Stop")
    b.run(20)
    h = "Rep.Hist[0]."
    b.check("records", [b.ph(PROC), b.g("Rep.NHist")], [STOPPED, 2])
    b.check("actual, consumption, totals moved", [b.g(h + "Stp[1].Actual"), [b.g(h + "Cons" + m) for m in "ABC"], [b.g("Rep.Tot" + m) for m in "ABC"] == tot], [0.0, [0.0, 0.0, 0.0], True])
    return b


def R4():
    """STOP and ABORT of a dose, and of a batch, while a valve of another material has lost its closed limit: they end; the weight marked"""
    b = Bench()
    for c, end in (("Stop", STOPPED), ("Abort", ABORTED)):
        for pos in (0.0, 30.0):
            b.fresh()
            b.start(A, 300.0, 0.0)
            b.until(lambda: b.g("G.Net") > 100, 300)
            b.w("Plant.XV_B1_Stuck", 3)
            b.w("Plant.XV_B1_StuckPos", pos)
            b.run(20)
            v = b.g("G.Net") if pos else None
            b.cmd(A, c)
            t = b.until(lambda: b.ph(A) == end, 100)
            b.check("%s, valve at %g %%: ends after s; marked" % (c, pos), [t is not None, b.g("G.Hw[1].Pend"), b.g("G.Hw[1].Last")], [True, False, True])
            if not pos:
                b.check("%s: booked minus vessel, kg" % c, b.ph(A, "Actual") - b.g("Plant.Vessel"), -1.6, 1.6)
    b.fresh()
    b.batch()
    b.until(lambda: b.g("G.Net") > 100, 900)
    b.w("Plant.XV_B1_Stuck", 3)
    b.w("Plant.XV_B1_StuckPos", 0.0)
    b.run(20)
    b.cmd(PROC, "Stop")
    b.until(lambda: b.ph(PROC) == STOPPED, 200)
    b.check("batch: state, records", [b.ph(PROC), b.g("Rep.NHist")], [STOPPED, 1])
    return b


def R5():
    """more than 50 kg of cleaning liquid: the next CIP drains first, supplies nothing before, and ends clean with an empty vessel; a return that is blocked at the end: no clean flag"""
    b = Bench()
    for kg in (30.0, 300.0):
        b.fresh()
        cip_off(b, kg)
        b.w("Plant.RetBlocked", False)
        b.start(CIP, 0)
        sup = 0
        for k in range(6000):
            b.s.cycle(10)
            if b.g("G.Weight") > 6 and b.g("Cip.DrFirst") and b.g("P_CS.Out"):
                sup += 1
            if b.ph(CIP) in (COMPLETE, HELD):
                break
        b.check("%g kg: supplied while it drains; state, clean, liquid" % kg, [sup, b.ph(CIP), b.g("G.Clean"), b.g("G.CipLiq")], [0, COMPLETE, True, False])
        b.check("%g kg: vessel, kg" % kg, b.g("Plant.Vessel"), 0, 5)
    b.fresh()                                               # blocked in the drain step
    b.start(CIP, 0)
    b.until(lambda: b.ph(CIP, "StepNo") == 7, 6000)
    b.until(lambda: b.ph(CIP, "StepNo") == 8 or b.g("Cip.CntSec") > 165, 1500)
    b.w("Plant.RetBlocked", True)
    b.until(lambda: b.ph(CIP, "StepNo") == 8 or b.ph(CIP) == HELD, 1500)
    b.w("Plant.Vessel", max(40.0, b.g("Plant.Vessel")))
    b.until(lambda: b.ph(CIP) in (COMPLETE, HELD), 1500)
    b.check("blocked: state, cause (vessel not empty), clean, liquid", [b.ph(CIP), b.ph(CIP, "HoldCause") in (11, 14), b.g("G.Clean"), b.g("G.CipLiq")], [HELD, True, False, True])
    b.w("Plant.RetBlocked", False)
    b.run(60)
    b.cmd(CIP, "Ack")
    b.cmd(CIP, "Restart")
    b.until(lambda: b.ph(CIP) == COMPLETE, 2000)
    b.check("free again, RESTART: state, clean, liquid", [b.ph(CIP), b.g("G.Clean"), b.g("G.CipLiq")], [COMPLETE, True, False])
    return b


def R6():
    """the closed limit of the CIP supply valve: 1 s without it changes nothing, 5 s mark the vessel; a person's word releases it, not in a CIP; SetClean only with an empty vessel"""
    b = Bench()
    for sec, liq in ((1, False), (5, True)):
        b.fresh()
        b.batch()
        b.until(lambda: b.g("G.Net") > 100, 900)
        b.w("Plant.XV_CS_Stuck", 3)
        b.w("Plant.XV_CS_StuckPos", 2.0)
        b.run(sec)
        b.w("Plant.XV_CS_Stuck", 0)
        b.run(15)
        b.check("%d s: liquid, batch" % sec, [b.g("G.CipLiq"), b.ph(PROC)], [liq, HELD if liq else RUN])
    b.check("cause of the dose", b.ph(A, "HoldCause"), 8)
    b.cmd(PROC, "Restart")
    b.run(1)
    b.check("RESTART refused, why", [b.ph(PROC), b.ph(PROC, "Refused")], [HELD, 315])
    n = b.g("G.LogN")
    b.w("Ilk.OpNoLiq", True)
    b.run(1)
    b.check("released, logged", [b.g("G.CipLiq"), b.g("G.Log[%d].Code" % (n % 200)), b.g("Ilk.OpNoLiq")], [False, 19, False])
    b.cmd(PROC, "Ack")
    b.cmd(A, "Ack")
    b.run(0.3)
    b.cmd(PROC, "Restart")
    b.until(lambda: b.g("Rep.Cur.NSteps") >= 1, 900)
    b.check("goes on: steps, A kg", [b.g("Rep.Cur.NSteps") >= 1, abs(b.g("Rep.Cur.Stp[1].Actual") - 520) < 3], [True, True])
    b.w("Ilk.SetClean", True)
    b.run(1)
    b.check("SetClean with product in the vessel: clean", [b.g("G.Clean"), b.g("Ilk.SetClean")], [False, False])
    b.fresh()
    b.start(CIP, 0)
    b.until(lambda: b.ph(CIP, "StepNo") == 3, 60)
    b.run(20)
    b.w("Ilk.OpNoLiq", True)
    b.run(1)
    b.check("release in a CIP: liquid", b.g("G.CipLiq"), True)
    b.until(lambda: b.ph(CIP, "StepNo") == 8, 6000)
    b.run(8)
    b.w("Ilk.OpNoLiq", True)
    b.run(1)
    b.check("release while it drains, supply shut: liquid", [b.g("XV_CS.Closed"), b.g("G.CipLiq")], [True, True])
    return b


def R7():
    """a raw valve by hand while no dose runs holds the batch and is booked; the way to a product tank by hand: not before TRANSFER, not from an aborted batch without a release"""
    b = Bench()
    for m, v in (("A", "XV_A1"), ("C", "P_C")):
        b.fresh()
        b.batch(3, 700.0)
        b.until(lambda: b.ph(TEMP) == RUN, 1500)
        s0 = b.g("Plant.Stock" + m)
        if m == "C":
            b.w("P_C.OpMode", 1)
            b.run(0.3)
            b.w("P_C.OpSpd", 100.0)
            b.w("P_C.OpStart", True)
        else:
            b.hand(v, True)
        b.run(8)
        b.check(m + ": batch, cause, by", [b.ph(PROC) in (HOLDING, HELD), b.ph(PROC, "HoldCause"), b.g("Proc.HoldPh")], [True, 13, "ABC".index(m) + 1])
        b.cmd(PROC, "Restart")
        b.run(1)
        b.check(m + ": RESTART with it open", b.ph(PROC, "Refused"), 320)
        if m == "C":
            b.w("P_C.OpStop", True)
            b.run(1)
            b.w("P_C.OpMode", 2)
        else:
            b.hand(v, False)
        b.run(15)
        took = s0 - b.g("Plant.Stock" + m)
        b.check(m + ": something ran in", took > 0.3, True)
        b.check(m + ": booked by time and rate / really", b.g("Rep.Cur.Stray[%d]" % ("ABC".index(m) + 1)) / took, 0.6, 1.4)
        b.cmd(PROC, "Ack")
        b.cmd(PROC, "Restart")
        b.run(5)
        b.check(m + ": goes on", b.ph(PROC), RUN)
        u = sum(b.g("Rep.Cur.Stp[%d].Hw.Used" % i) for i in range(1, b.g("Rep.Cur.NSteps") + 1) if b.g("Rep.Cur.Stp[%d].Ph" % i) == "ABC".index(m) + 1)
        x = b.g("Rep.Cur.Stray[%d]" % ("ABC".index(m) + 1))
        b.cmd(PROC, "Stop")
        b.until(lambda: b.g("Rep.NHist") == 1, 60)
        b.check(m + ": in the consumption", abs(b.g("Rep.Hist[0].Cons" + m) - u - x) < 0.01, True)
    for w in ("temp", "reject"):
        b.fresh()
        b.batch(3, 700.0)
        if w == "temp":
            b.until(lambda: b.ph(TEMP) == RUN, 1500)
        else:
            b.until(lambda: b.g("G.Weight") > 200, 900)
            b.cmd(PROC, "Abort")
            b.run(40)
            b.cmd(PROC, "Ack")
            b.run(1)
            b.cmd(PROC, "Reset")
            b.run(8)
        for x in ("XV_OUT", "XV_P1"):
            b.hand(x, True)
            b.run(3)
        b.w("P_TR.OpMode", 1)
        b.run(0.3)
        b.w("P_TR.OpStart", True)
        b.run(30)
        b.check(w + ": in P1 by hand, kg", b.g("Plant.P1"), 0.0)
    return b


def R8():
    """no number as target, tolerance or recipe value: refused; a DOSE into cleaning liquid: refused"""
    b = Bench()
    nan = float("nan")
    for i, what in ((1, "target"), (2, "tolerance")):
        b.fresh()
        b.w("G.Ph[1].P[1]", 100.0)
        b.w("G.Ph[1].P[2]", 0.0)
        b.w("G.Ph[1].P[%d]" % i, nan)
        b.cmd(A, "Start")
        b.run(5)
        b.check(what + ": state, refused, vessel", [b.ph(A), b.ph(A, "Refused"), b.g("Plant.Vessel")], [IDLE, 113, 0.0])
    b.fresh()
    b.start(A, 300.0, 0.0)
    b.until(lambda: b.g("G.Net") > 100, 200)
    for n in ("TareW", "kTareWA", "kTareWB"):              # all three copies; one alone comes back from the other two (L6)
        b.w("DoseA." + n, nan)
    b.run(20)
    b.cmd(A, "Ack")
    b.cmd(A, "Restart")
    b.run(1)
    b.check("tare lost in the feed: held, the question", [b.ph(A), b.ph(A, "Decision")], [HELD, 4])
    b.fresh()
    b.w("Rcp.SelId", 1)
    b.w("Rcp.SelSize", 800.0)
    b.w("Rcp.OpLoad", True)
    b.run(1)
    v0 = b.g("Rcp.CR.S[1].V[1]")
    b.w("Rcp.OpEdStep", 1)
    b.w("Rcp.OpEdPar", 1)
    b.w("Rcp.OpEdVal", nan)
    b.w("Rcp.OpEdit", True)
    b.run(1)
    b.check("typed into the recipe: value, refused", [b.g("Rcp.CR.S[1].V[1]") == v0, b.g("Rcp.EdRefused")], [True, True])
    b.w("Rcp.CR.S[1].V[1]", nan)
    b.run(1)
    b.check("in the memory of the recipe: valid", b.g("Rcp.CrOk"), False)
    b.w("Rcp.SelSize", nan)
    b.w("Rcp.OpLoad", True)
    b.run(1)
    b.check("as batch size: refused", b.g("Rcp.LoadWhy"), 1)
    b.fresh()
    cip_off(b, 30.0)
    b.w("G.Ph[1].P[1]", 100.0)
    b.w("G.Ph[1].P[2]", 0.0)
    b.cmd(A, "Start")
    b.run(20)
    b.check("cleaning liquid: state, refused, vessel gained", [b.ph(A), b.ph(A, "Refused"), b.g("Plant.Vessel") < 31], [IDLE, 115, True])
    return b


def R9(part=0):
    """HOLD in every fifth tick of the feed, A, three seeds of the noise side by side: no question that nobody can answer, no wrong end"""
    b = Bench()
    ph, kg, cyc = ((A, 300.0, 5), (B, 300.0, 11), (C, 10.0, 5))[part // 3]
    q, n = [], 0
    for seed in (0x2545F491, 12345, 99991)[part % 3:part % 3 + 1]:
        for k in range(2 + part // 3, 400, cyc):
            b.fresh()
            b.w("Plant.seed", seed)
            b.start(ph, kg, 0.0)
            b.until(lambda: b.ph(ph, "StepNo") == 4, 60)
            b.s.cycle(k)
            if b.ph(ph, "StepNo") not in (4, 5):
                break
            b.cmd(ph, "Hold")
            b.run(14)
            n += 1
            if b.ph(ph, "RestWhy"):
                q.append([seed, k, b.ph(ph, "RestWhy"), b.g("G.Hw[%d].ExpKg" % ph), b.g("G.Hw[%d].Got" % ph)])
    b.notes["holds"] = n
    b.check("holds with a question", q, [])
    return b


def R9b():
    """R9 for A, seed 2"""
    return R9(1)


def R9c():
    """R9 for A, seed 3"""
    return R9(2)


def R9d():
    """R9 for B, seed 1"""
    return R9(3)


def R9e():
    """R9 for B, seed 2"""
    return R9(4)


def R9f():
    """R9 for B, seed 3"""
    return R9(5)


def R9g():
    """R9 for C, seed 1"""
    return R9(6)


def R9h():
    """R9 for C, seed 2"""
    return R9(7)


def R9i():
    """R9 for C, seed 3"""
    return R9(8)


def R10():
    """CPU starts while HELD, one to three, A, B and C: no question; with the own valve open by hand: counted"""
    b = Bench()
    for ph, kg, at in ((C, 20.0, 8.0), (A, 300.0, 150.0), (B, 100.0, 50.0)):
        for n in (1, 2, 3):
            b.fresh()
            b.held(kg, at, ph)
            for i in range(n):
                b.s.restart()
                b.run(15)
            b.check("phase %d, %d starts: refusal, kg of others" % (ph, n), [b.ph(ph, "RestWhy"), b.g("G.Hw[%d].Other" % ph)], [0, 0.0])
            b.restart(ph)
            b.check("phase %d, %d starts: ends right" % (ph, n), [b.ph(ph), abs(b.g("Plant.Vessel") - kg) < (0.2 if ph == C else 1.6)], [COMPLETE, True])
    for v in ("XV_A2", "XV_A1"):
        b.fresh()
        b.held()
        b.hand(v, True)
        b.run(10)
        b.s.restart()
        b.run(0.5)
        b.w(v + ".OpClose", True)
        b.run(0.3)
        b.w(v + ".OpMode", 2)
        b.run(25)
        q = b.ph(A, "Decision") == 4 or b.ph(A, "RestWhy") == 18
        h = b.g("G.Hw[1].Hand")
        real = b.g("Plant.Vessel") - b.g("G.Hw[1].WHold")
        b.check(v + " open over the start: counted, or asked", (h > 1 and abs(real) < 1.6) or q, True)
        if q:
            b.cmd(A, "Restart")
            b.run(1)
            b.cmd(A, "WtIn")
            b.run(1)
        b.restart()
        b.check(v + ": vessel, kg", b.g("Plant.Vessel"), 298.4, 301.6)
    return b


def R11():
    """ABORT one to three ticks after STOP books the same weight; an old late valve does not take the mark from a later doubt"""
    b = Bench()
    for n in (1, 2, 3, 30):
        b.fresh()
        b.held()
        b.w("Plant.WJump", 40.0)
        b.run(10)
        b.cmd(A, "Restart")
        b.run(1)
        b.cmd(A, "Stop")
        b.s.cycle(n)
        b.cmd(A, "Abort")
        b.run(30)
        b.check("%d ticks: booked minus vessel, kg" % n, b.ph(A, "Actual") - b.g("Plant.Vessel"), -1.6, 1.6)
        b.check("%d ticks: marked" % n, b.g("G.Hw[1].Last"), True)
    b.fresh()
    b.start(A, 300.0, 0.0)
    b.until(lambda: b.g("G.Net") > 80, 100)
    b.w("Plant.XV_A1_Stuck", 3)
    b.w("Plant.XV_A1_StuckPos", 30.0)
    b.cmd(A, "Hold")
    b.run(7)
    b.w("Plant.XV_A1_Stuck", 0)
    b.run(12)
    b.cmd(A, "Restart")
    b.run(1)
    b.cmd(A, "WtIn")
    b.run(1)
    b.cmd(A, "Restart")
    b.until(lambda: b.g("G.Net") > 200, 200)
    b.cmd(A, "Hold")
    b.run(15)
    b.w("Plant.WJump", 8.0)
    b.run(10)
    b.cmd(A, "Restart")
    b.run(1)
    b.check("late valve once, later a step of 8 kg: question", b.ph(A, "Decision"), 4)
    b.cmd(A, "Stop")
    b.run(20)
    b.check("STOP: marked; booked minus vessel within 1.6 kg", [b.g("G.Hw[1].Last"), abs(b.ph(A, "Actual") - b.g("Plant.Vessel")) < 1.6], [True, True])
    return b


def R12(part=0):
    """no number in the dose's own memory and set values, in the feed and in the hold: it holds, or ends right; never a wrong end"""
    b = Bench()
    nan = float("nan")
    names = [n for n, a, t, r in b.s.leaves() if n.upper().startswith("DOSEA.") and not n.upper().startswith(("DOSEA.W.", "DOSEA.SM.")) and t in ("REAL", "LREAL")]
    b.notes["numbers of the dose"] = len(names)
    wrong, held = [], []
    for n in names[part::4]:
        for where in ("feed", "hold", "settling"):
            b.fresh()
            if where == "hold":
                b.held(100.0, 40.0)
            else:
                b.start(A, 100.0, 0.0)
                b.until(lambda: b.g("G.Net") > 40 if where == "feed" else b.ph(A, "StepNo") == 6, 200)
            b.w(n, nan)
            b.run(20)
            for k in range(3):
                if b.ph(A) == HELD:
                    b.cmd(A, "Ack")
                    b.cmd(A, "Restart")
                    b.run(1)
                    if b.ph(A, "Decision") == 4:
                        b.cmd(A, "WtIn")
                        b.run(1)
                        b.cmd(A, "Restart")
                b.until(lambda: b.ph(A) in (COMPLETE, HELD), 300)
            v, act = b.g("Plant.Vessel"), b.ph(A, "Actual")
            if b.ph(A) == HELD and v < 101.6 and b.ph(A, "RestWhy") == 13:
                held.append(n + " " + where)
            elif b.ph(A) != COMPLETE or abs(v - 100) > 1.6 or not abs(act - v) < 1.6:
                wrong.append([n, where, b.ph(A), b.ph(A, "StepNo"), b.ph(A, "HoldCause"), b.ph(A, "RestWhy"), v, act])
    b.notes["held until the set value is there again"] = " ".join(held)
    b.check("wrong ends", wrong, [])
    return b


def R12b():
    """R12, the second quarter of the numbers"""
    return R12(1)


def R12c():
    """R12, the third"""
    return R12(2)


def R12d():
    """R12, the last"""
    return R12(3)


def R13(rcp=1, size=800.0):
    """each recipe as a whole batch from new, nothing touched: complete, no hold, every dose within its tolerance"""
    b = Bench()
    b.batch(rcp, size)
    for k in range(1400):
        b.run(10)
        if b.ph(PROC) != RUN or b.g("G.DecisionPh"):
            break
    r = "Rep.Hist[0]."
    b.check("recipe %d: state, decision, holds, records" % rcp, [b.ph(PROC), b.g("G.DecisionPh"), b.g(r + "Holds"), b.g("Rep.NHist")], [COMPLETE, 0, 0, 1])
    d = [(b.g(r + "Stp[%d].Target" % i), b.g(r + "Stp[%d].DevKg" % i), b.g(r + "Stp[%d].Ph" % i)) for i in range(1, b.g(r + "NSteps") + 1)]
    b.check("doses out of tolerance", [x for x in d if x[2] <= 3 and abs(x[1]) > (max(0.02 * x[0], 0.1) if x[2] == C else max(0.005 * x[0], 1.0))], [])
    b.check("consumption minus doses, kg", sum(b.g(r + "Cons" + m) for m in "ABC") - sum(x[0] + x[1] for x in d if x[2] <= 3), -0.01, 0.01)
    return b


def R13b():
    """R13, the second recipe"""
    return R13(2, 800.0)


def R13c():
    """R13, the third"""
    return R13(3, 700.0)


def R15():
    """a closed limit lost on a shut valve for 10 min while no dose of it runs: the batch holds, nothing is booked"""
    b = Bench()
    for name, go, v, i in (("TEMP, valve A", lambda: (b.batch(3, 700.0), b.until(lambda: b.ph(5) == RUN, 1500)), "A", 1),
                           ("dose A, valve B", lambda: (b.batch(1, 800.0), b.until(lambda: b.g("G.Net") > 100, 900)), "B", 2)):
        b.fresh()
        go()
        s0 = b.g("Plant.Stock" + v)
        b.w("Plant.XV_%s1_Stuck" % v, 3)
        b.w("Plant.XV_%s1_StuckPos" % v, 0.0)
        b.run(600)
        b.check(name + ": batch held, cause", [b.ph(PROC), b.ph(PROC, "HoldCause") in (6, 13)], [HELD, True])
        b.check(name + ": really gone, booked", [round(s0 - b.g("Plant.Stock" + v), 1), round(b.g("Rep.Cur.Stray[%d]" % i), 1)], [0.0, 0.0])
        b.w("Plant.XV_%s1_Stuck" % v, 0)
        b.run(5)
        b.cmd(PROC, "Stop")
        b.until(lambda: b.g("Rep.NHist") == 1, 100)
        b.check(name + ": consumption of it, kg", b.g("Rep.Hist[0].Cons" + v) - (b.g("Rep.Hist[0].Stp[1].Actual") if i == 1 and v == "A" and b.g("Rep.Hist[0].Stp[1].Ph") == 1 else 0.0), -1.0, 1.0)
    b.fresh()                                                       # and a real one is booked, also while the tank is filled
    b.batch(3, 700.0)
    b.until(lambda: b.ph(5) == RUN, 1500)
    s0 = b.g("Plant.StockA")
    b.w("Plant.XV_A1_Stuck", 3)
    b.w("Plant.XV_A1_StuckPos", 30.0)
    b.run(40)
    b.w("Plant.StockA", b.g("Plant.StockA") + 300.0)
    b.run(40)
    real = s0 + 300.0 - b.g("Plant.StockA")
    b.check("a valve really open: kg gone", real, 20.0, 400.0)
    b.check("booked minus gone, share", b.g("Rep.Cur.Stray[1]") / real - 1.0, -0.35, 3.0)
    b.fresh()                                                       # the tank rises all the time: its loss cannot be seen
    b.batch(3, 700.0)
    b.until(lambda: b.ph(5) == RUN, 1500)
    s0 = b.g("Plant.StockA")
    b.w("Plant.XV_A1_Stuck", 3)
    b.w("Plant.XV_A1_StuckPos", 30.0)
    for _ in range(60):
        b.run(1)
        b.w("Plant.StockA", b.g("Plant.StockA") + 12.0)
    real = s0 + 720.0 - b.g("Plant.StockA")
    b.check("a valve open while the tank is filled: booked minus gone, share", b.g("Rep.Cur.Stray[1]") / real - 1.0, -0.35, 3.0)
    return b


def L5():
    """what is chosen when a step starts and then written away comes right again: the question about the tolerance, the route"""
    b = Bench()
    b.batch(1, 800.0)
    b.until(lambda: b.ph(A, "StepNo") == 6, 900)
    b.w("Plant.WJump", 6.0)
    b.until(lambda: b.ph(A, "StepNo") == 9, 200)
    b.run(1)
    q = b.ph(A, "Decision")
    b.check("the dose asks: over the tolerance", q, 2)
    for x in (0, 1, 3, 77):
        b.w("DoseA.Decision", x)
        b.run(0.5)
        b.check("Decision := %d, asked again" % x, b.ph(A, "Decision"), q)
    b.cmd(A, "Accept")
    b.run(10)
    b.check("ACCEPT: step 1 done, batch", [b.g("Rep.Cur.NSteps") >= 1, b.ph(PROC)], [True, RUN])
    for x in (1, 5, -1, 32767):
        b.w("G.Route", x)
        b.w("G.RouteWait", x)
        b.run(1)
        b.check("route := %d, nobody's: free again" % x, [b.g("G.Route"), b.g("G.RouteWait")], [0, 0])
    return b


def L6():
    """what is set once at a start (dose target, tare, route, the running copy of the recipe, the weights of a hold) and then written from outside, by a number that looks right: it comes back"""
    b = Bench()

    def sweep(where, pat, secs=0.3):
        """every value of the pattern and its copies, one at a time: secs later all of them are as before"""
        lv = {n: t for n, a, t, r in b.s.leaves()}
        names = [n for n in lv if re.fullmatch(pat, n)]
        good, bad = {n: b.g(n) for n in names}, []
        for n in names:
            v = good[n]
            b.w(n, (not v) if lv[n] == "BOOL" else v * 0.5 + 3.0 if lv[n] == "REAL" else v + 1)
            b.run(secs)
            now = [m for m in names if b.g(m) != good[m]]
            if now:
                bad.append("%s: %s" % (n, now[:3]))
                for m in now:
                    b.w(m, good[m])
                b.run(secs)
        b.check("%s: %d values written, wrong after %g s" % (where, len(names), secs), [bool(names), bad], [True, []])

    b.batch(1, 800.0)
    b.until(lambda: b.ph(A, "StepNo") == 4, 900)
    b.run(5)
    sweep("dose A feeding", r"DoseA\.(k?(Tgt|Tol|TareW|IsTared|ToLim|AccAsIs)[AB]?)")
    sweep("procedure", r"Proc\.(bOn|kBOn[AB]|bNo|kBNo[AB]|bDate|kBDate[AB]|refused|kRefused[AB]|shP\[.*|kShP[AB]\[.*|shKeep\[.*|kShKeep[AB]\[.*)")
    sweep("recipe copy", r"Proc\.(Rc|kRc[AB])\.(Id|Ver|N|Size|SzMin|SzMax|S\[.*)")
    b.check("the batch still runs", b.ph(PROC), RUN)
    b.fresh()
    b.start(A, 300.0, 0.0)
    b.until(lambda: b.g("G.Net") > 100, 200)
    b.w("DoseA.Tgt", 150.0)
    b.until(lambda: b.ph(A) in (COMPLETE, HELD), 900)
    b.check("target 300 kg, 150 written in the feed: state, final kg", [b.ph(A), abs(b.g("DoseA.FinalW") - 300.0) < 3.0], [COMPLETE, True])
    b.fresh()
    b.held(300.0, 150.0)
    sweep("dose A held", r"DoseA\.W\.(rWHold|rWas|rExp|rTankH|rTank0|xRefill|k(RWHold|RWas|RExp|RTankH|RTank0|XRefill)[AB])")
    b.fresh()
    b.start(CIP, 1)
    b.until(lambda: b.ph(CIP, "StepNo") == 3, 1200)
    b.run(10)
    sweep("CIP with acid", r"Cip\.(AcidOn|OwnRoute|CleanSet|WorkNo|k(AcidOn|OwnRoute|CleanSet|WorkNo)[AB])")
    b.cmd(CIP, "Hold")
    b.until(lambda: b.ph(CIP) == HELD, 60)
    sweep("CIP held", r"Cip\.(AcidOn|OwnRoute|CleanSet|WorkNo|k(AcidOn|OwnRoute|CleanSet|WorkNo)[AB])")
    b.fresh(vessel=300.0)
    b.start(XFER, 1)
    b.until(lambda: b.g("Seq_Xfer_DB.Pumping.X"), 200)
    sweep("transfer", r"Xfer\.(OwnRoute|Dest|WStart|k(OwnRoute|Dest|WStart)[AB])")
    b.check("the transfer still runs", [b.ph(XFER), b.g("Seq_Xfer_DB.Pumping.X")], [RUN, True])
    b.w("Xfer.Dest", 2)
    b.run(10)
    b.check("to product tank 1, 2 written: route valves 1, 2", [b.g("G.RouteP1"), b.g("G.RouteP2")], [True, False])
    b.fresh(vessel=600.0)
    b.start(AGIT, 50, 120)
    b.run(25)
    b.start(TEMP, 40.0, 2.0, 30.0)
    b.until(lambda: b.g("Seq_Temp_DB.Soak.X"), 3000)
    b.run(5)
    sweep("soak", r"Temp\.(SpSet|RampRate|SoakMin|SoakBegun|k(SpSet|RampRate|SoakMin|SoakBegun)[AB])")
    b.check("still in the soak", b.g("Seq_Temp_DB.Soak.X"), True)
    return b


def L6b():
    """as L6, one of the three copies written before EVERY statement of the cycle: a write that lands while they are compared does not go into all three"""
    b = mid()
    b.batch(1, 800.0)
    b.until(lambda: b.ph(A, "StepNo") == 4, 900)
    b.run(5)
    shot, steps = Shot(b.s), b.s.cycle_write(None, 0, -1)
    for names in (("DoseA.Tgt", "DoseA.kTgtA", "DoseA.kTgtB"), ("Proc.Rc.S[1].V[1]", "Proc.kRcA.S[1].V[1]", "Proc.kRcB.S[1].V[1]"), ("Proc.shP[1,1]", "Proc.kShPA[1,1]", "Proc.kShPB[1,1]")):
        good, bad = b.g(names[0]), []
        for n in names:
            for at in range(0, steps):
                shot.back()
                if b.s.cycle_write(n, good * 0.5 + 3.0, at) <= at:
                    continue
                b.s.cycle(1)
                if [b.g(m) for m in names] != [good] * 3:
                    bad.append("%s at %d" % (n, at))
        shot.back()
        b.check("%s and its copies, %d statements: wrong one cycle later" % (names[0], steps), [steps > 1000, len(bad), bad[:3]], [True, 0, []])
    return b


def R16():
    """the question about the tolerance waits, then HOLD or a power loss: the batch RESTART goes on, no loop"""
    b = Bench()
    for jump in (6.0, -8.0):
        for how in ("hold", "power"):
            b.fresh()
            b.batch(1, 800.0)
            b.until(lambda: b.ph(A, "StepNo") == 6, 900)
            b.w("Plant.WJump", jump)
            b.until(lambda: b.ph(A, "StepNo") == 9, 200)
            if how == "hold":
                b.cmd(PROC, "Hold")
            else:
                b.s.restart()
            b.run(15)
            for _ in range(3):
                b.cmd(PROC, "Ack")
                b.run(0.5)
                b.cmd(PROC, "Restart")
                b.run(25)
                if b.ph(A, "Decision") == 4:
                    b.cmd(A, "WtIn")
                    b.run(1)
                if b.ph(A, "Decision") in (1, 2) and b.ph(A) == RUN:
                    break
            b.cmd(A, "Accept")
            b.run(10)
            b.check("jump %g kg, %s: step 1 done, batch" % (jump, how), [b.g("Rep.Cur.NSteps") >= 1, b.ph(PROC)], [True, RUN])
    return b


def R17():
    """ACCEPT refused (cleaning liquid) in a held dose: not remembered, the dose goes on to its target"""
    b = Bench()
    b.start(A, 300.0, 0.0)
    b.until(lambda: b.g("G.Net") > 120, 200)
    b.w("Ilk.rLiq", True)
    b.run(10)
    b.cmd(A, "Ack")
    b.cmd(A, "Accept")
    b.run(5)
    b.check("ACCEPT with liquid: state, refused", [b.ph(A), b.ph(A, "Refused") % 100], [HELD, 15])
    b.w("Ilk.OpNoLiq", True)
    b.run(1)
    b.cmd(A, "Restart")
    b.until(lambda: b.ph(A) == COMPLETE, 300)
    b.check("complete, final kg", b.ph(A, "Actual"), 298.5, 301.5)
    b.fresh()                                                        # the button says why it does nothing
    b.w("Ilk.rLiq", True)
    b.w("Plant.XV_CS_Stuck", 3)
    b.run(5)
    b.w("Ilk.OpNoLiq", True)
    b.run(1)
    b.check("supply valve open: why", b.g("Ilk.NoLiqWhy"), 2, 2)
    b.w("Plant.XV_CS_Stuck", 0)
    b.run(5)
    b.check("closed again: no reason, liquid flag", [b.g("Ilk.NoLiqWhy"), b.g("G.CipLiq")], [0, True])
    b.fresh()                                                        # a scale 6 kg off: the cause says vessel, not only time
    b.w("Plant.WJump", 6.0)
    b.w("Ilk.rLiq", True)
    b.run(5)
    b.cmd(7, "Start")
    b.until(lambda: b.ph(7) == HELD, 1500)
    b.check("vessel never below 5 kg: cause", b.ph(7, "HoldCause"), 14, 14)
    b.check("a decision is asked for", b.ph(7, "Decision"), 3)
    b.fresh()                                                        # ACCEPT pressed in every tick until it is taken
    b.start(A, 300.0, 0.0)
    b.until(lambda: b.g("G.Net") > 120, 200)
    b.w("Plant.XV_A2_Stuck", 3)
    b.w("Plant.XV_A2_StuckPos", 0.0)
    b.until(lambda: b.ph(A) in (HOLDING, HELD), 90)
    b.w("Plant.XV_A2_Stuck", 0)
    b.until(lambda: b.ph(A) == HELD, 60)
    b.w("XV_A1.OpReset", True)
    b.w("XV_A2.OpReset", True)
    b.cmd(A, "Ack")
    for _ in range(600):
        b.cmd(A, "Accept")
        b.s.cycle(1)
        if b.g("DoseA.HadDec"):
            break
    net = b.g("G.Net")
    b.until(lambda: b.ph(A) == COMPLETE, 300)
    b.check("ACCEPT in the first tick it is taken: kg more than accepted", [b.g("DoseA.HadDec"), abs(b.ph(A, "Actual") - net) < 3.0], [True, True])
    return b


def R14(first=0):
    """every whole number of every block (an array index is made of some) and every Real of the blocks written with values
    out of any range, while the batch doses, waits, is held, cleans: the program runs on"""
    states = [("dose A", lambda b: b.run(40)), ("stirring", lambda b: b.until(lambda: b.g("Proc.StepIdx") == 5, 900)),
              ("held", lambda b: (b.run(40), b.cmd(PROC, "Hold"), b.run(20))), ("empty", None)][first]
    b = Bench()

    def go():
        b.fresh()
        b.w("Ilk.SetClean", True)
        b.run(1)
        if states[1]:
            b.batch(1, 800.0)
            states[1](b)
        else:
            b.cmd(7, "Start")
            b.run(60)
    go()
    names = re.findall(r'^DATA_BLOCK "(\w+)"', "\n".join(p.read_text() for p in sorted(pathlib.Path(SRC).glob("*.scl"))), re.M)
    lv = [(n, t) for d in names for n, a, t, ret in b.s.leaves(d) if not re.search(r"Hist\[[2-9]\]|\[\d\d+\]", n)]
    jobs = [(n, x) for n, t in lv if t in ("INT", "DINT") for x in (-1, 0, 33, 32767)]
    if first < 1:
        jobs += [(n, x) for n, t in lv if t in ("REAL", "LREAL") for x in (float("nan"), -1e9, 3e38)]
    bad = []
    for n, x in jobs:
        try:
            old = b.g(n)
            b.w(n, x)
            b.run(0.6)
            b.w(n, old)
            b.run(0.2)
        except SclTrap as e:
            bad.append("%s = %s: %s" % (n, x, str(e)[:80]))
            go()
    b.check("%s: %d writes, the program stopped at" % (states[0], len(jobs)), bad[:8], [])
    return b


def R14b():
    """R14 while the batch stirs"""
    return R14(1)


def R14c():
    """R14 while the batch is held"""
    return R14(2)


def R14d():
    """R14 in a cleaning"""
    return R14(3)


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


def W1():
    """every BOOL input of every device written ONCE from outside, in a batch and in a cleaning: none keeps it (the operator's inputs aside), nor do scaling, fail position and supervision times"""
    b = Bench()
    b.batch()
    b.until(lambda: b.g("G.Net") > 100, 900)
    n, bad = b.s.stay()
    b.check("dosing: BOOL inputs that keep a write, of %d" % n, bad, [])
    m, num = b.s.stay(("REAL", "INT"))
    wired = r"\.(RawLo|RawHi|EuLo|EuHi|BadLo|BadHi|FbTime|FbLoss|TravTime|FailPos|DevTime|TrkVal)$|(XV|TCV)_\w+\.DevLim$"
    b.check("numbers that are wired and keep a write, of %d" % m, [x for x in num if re.search(wired, x)], [])
    b.notes = {"parameters a client can change for good": sorted({x.split(".")[1] for x in num})}
    b.fresh()
    b.start(CIP, 1)
    b.run(400)
    b.check("cleaning: BOOL inputs that keep a write, of %d" % n, b.s.stay()[1], [])
    return b


def W2(only=None):
    """what such a write did before: one write of Sim into the vessel temperature while heating, Local into the pump of C in its dose, Sim into the conductivity in a cleaning"""
    b = Bench()
    b.batch()
    b.until(lambda: b.g("XV_ST.Out"), 9000)
    b.run(3)
    b.w("TT01.Sim", True)
    top = 0.0
    for _ in range(9000):
        b.run(1)
        top = max(top, b.g("Plant.VesselT"))
    b.check("TT01.Sim while heating: highest vessel temperature in 150 min, degC", top, 70, 80)
    b.fresh()
    b.batch()
    b.until(lambda: b.g("P_C.Out"), 9000)
    b.run(3)
    c = b.g("Plant.StockC")
    b.w("P_C.LocRem", False)
    b.run(1200)
    b.check("P_C.LocRem in the dose of 20 kg: kg of C gone", c - b.g("Plant.StockC"), 18, 21)
    b.fresh()
    b.start(CIP, 1)
    b.run(5)
    b.w("CT01.Sim", True)
    b.until(lambda: b.ph(CIP) == COMPLETE, 6000)
    b.check("CT01.Sim in a cleaning: clean, conductivity of the return", [b.g("G.Clean"), b.g("Plant.RetCond") < 0.25], [True, True])
    return b


def W3():
    """the over-temperature trip does not trust "TT01" alone: the wiring of W1 taken out (sources changed for this test), then TT01 simulated, or its span wrong, while heating"""
    b = Bench()
    call = '"TT01"(Raw := "Plant".TT01_mA,'
    for name, a, x in (("Sim on", "Sim := FALSE,", "Sim := TRUE,"), ("span 0 to 40 degC", "EuHi := 150.0,", "EuHi := 40.0,")):
        txt = next(pathlib.Path(SRC).glob("80_unit.scl")).read_text()
        i = txt.index(call)
        one = txt[i:txt.index(");", i)]
        b.check(name + ": the wiring is there", one.count(a), 1)
        b.s = Sim(SRC, dt=0.1, patch={"80_unit.scl": [(one, one.replace(a, 'Sim := "G".CoolOpen OR "XV_ST".Out,' if name == "Sim on" else 'EuHi := SEL(G := "XV_ST".Out, IN0 := 150.0, IN1 := 40.0),'))]})
        b.run(20)
        b.batch()
        b.until(lambda: b.g("XV_ST.Out"), 9000)
        top = 0.0
        t = b.until(lambda: b.g("G.OtTrip"), 3000)
        for _ in range(1200):
            b.run(1)
            top = max(top, b.g("Plant.VesselT"))
        b.check(name + ": trip, s after the steam opened", t, 0.1, 900)
        b.check(name + ": steam shut, vessel below 95 degC for 20 min", [b.g("XV_ST.Out"), top < 95], [False, True])
    return b


def mid():
    b = Bench()
    b.s = Sim(SRC, dt=0.1, midwrite=True)
    b.run(2)
    return b


def L1(part=0):
    """a client's write (no number, infinity, +-1E11) lands between two statements of the cycle, in a batch: into every Real of
    phases, sequence, interlocks and unit; three cycles later no other value is none and the batch still runs or holds"""
    b = mid()
    b.batch()
    go = [("dose A in coarse feed", lambda: b.ph(A) == RUN and b.g("G.Net") > 100, ("DoseA", "Proc", "Unit", "Ilk")),
          ("heating", lambda: b.ph(TEMP) == RUN and b.g("Temp.StepSec") > 20, ("Temp", "Agit", "G")),
          ("transfer", lambda: b.ph(XFER) == RUN and b.g("G.XferPump"), ("Xfer", "Rep"))][part]
    t = b.until(go[1], 16000)
    b.check("%s reached" % go[0], t is not None, True)
    if t is None:
        return b
    b.run(3)
    def pin(n):                                              # a pin may keep what was written: the block works with a checked copy;
                                                             # so may a place in the rings of the last 5 s (read only through DzNum)
                                                             # and the running recipe: each phase checks what it is given
        ty = b.s.pr.dbs[n.split(".")[0].upper()]["t"][1]
        for k in re.sub(r"\[[^\]]*\]", "", n).split(".")[1:]:
            f = next((f for m, f in b.s.pr.types[ty].f.items() if m.upper() == k.upper()), None)
            if n.startswith("G.") or f["sec"] == "VAR_INPUT":
                return True
            ty = f["t"]
            while ty[0] == "a":
                ty = ty[2]
            ty = ty[1]
        return False
    lv = [(n, a, ty) for d in go[2] for n, a, ty, r in b.s.leaves(d) if ty in ("REAL", "LREAL") and not re.search(r"\.(Hist|View|blank|Stp|mem|rLog)\b", n)]
    q, rnd_, steps, bad, writes = b.s, random.Random(9), b.s.cycle_write(None, 0, -1), {}, 0
    shot = Shot(q)
    q.cycle(3)
    none = {n for n, a, ty in lv if not math.isfinite(q.read(a, ("e", ty), 0))}
    st = [b.ph(i) for i in range(1, 9)]
    for n, a, ty in lv:
        for x in (math.nan, math.inf, 1e11, -1e11):
            for _ in range(8):
                shot.back()
                at = rnd_.randrange(steps)
                q.cycle_write(n, x, at)
                q.cycle(3)
                writes += 1
                w = [o for o, c, u in lv if o not in none and not (o == n and (pin(n) or re.search(r"\.(a(Pipe|Sh|Wt)|xHist)\[|^Proc\.(Rc|shP)\b", n))) and not math.isfinite(q.read(c, ("e", u), 0))]
                if b.ph(PROC) not in (RUN, HOLDING, HELD):
                    w.append("batch in state %d" % b.ph(PROC))
                if w:
                    bad.setdefault("%s := %g" % (n, x), [0, at, w[:3]])[0] += 1
    b.notes["wrong values"] = sorted({"%s > %s" % (n.split(" :=")[0], ", ".join(x for x in v[2] if not n.startswith(x + " "))) for n, v in bad.items()})
    b.check("%d writes into %d values, %d statements in a cycle: wrong" % (writes, len(lv), steps), ["%s: %d times, first at %d: %s" % (n, *v) for n, v in list(bad.items())[:12]] + (["%d in all" % len(bad)] if len(bad) > 12 else []), [])
    return b


def L1b():
    """as L1, while heating"""
    return L1(1)


def L1c():
    """as L1, in the transfer"""
    return L1(2)


def L2():
    """a number far out of range in the memory of tick, clock and phase timers: the plant goes on, and a second batch is made"""
    b = Bench()
    b.batch()
    b.until(lambda: b.ph(A) == RUN and b.g("G.Net") > 100, 900)
    shot, bad = Shot(b.s), []
    for n in ("Unit.acc", "G.TS", "Unit.Clock", "G.Clock", "DoseA.StepSec", "DoseA.strT", "DoseA.nfT", "DoseA.tStab", "DoseA.setT", "DoseA.jmpT", "Agit.RunSec", "Temp.OffSec", "Temp.AgLostSec", "Proc.stepSec", "Proc.wSec"):
        for x in (math.nan, 1e11, -1e11):
            shot.back()
            b.w(n, x)
            b.run(1)
            t0, tick = b.g("G.Clock"), b.g("Unit.Ticks")
            end = b.until(lambda: b.ph(A) in (COMPLETE, IDLE, HELD), 900)
            if end is None or b.g("Unit.Ticks") - tick < 10 or not 0 < b.g("G.Clock") - t0 < 1000:
                bad.append("%s := %g: dose %s, clock +%g s" % (n, x, "not ended" if end is None else end, b.g("G.Clock") - t0))
    b.check("dose A ends within 900 s after a write; not so", bad, [])
    return b


def L3():
    """buttons that land anywhere in the cycle act, once: phase commands, load of a recipe, an edit"""
    b, lost = mid(), []
    rnd_ = random.Random(4)
    b.w("Ilk.SetClean", True)
    b.run(1)
    held = lambda: (b.w("Rcp.OpLoad", True), b.run(1), b.cmd(PROC, "Start"), b.until(lambda: b.g("G.Net") > 50, 900))
    for what, go, pin, v, ok in (("load", None, "Rcp.OpLoad", True, lambda: b.g("Rcp.LoadCnt") == n0 + 1), ("hold", held, "G.Ph[8].CmdHold", True, lambda: b.ph(PROC) in (HOLDING, HELD)),
                                 ("abort", None, "G.Ph[8].CmdAbort", True, lambda: b.ph(PROC) in (ABORTING, ABORTED)), ("hold of a dose", None, "G.Ph[1].CmdHold", True, lambda: b.ph(A) in (HOLDING, HELD))):
        if go:
            go()
        n0 = b.g("Rcp.LoadCnt")
        shot, steps, k = Shot(b.s), b.s.cycle_write(None, 0, -1), 0
        for at in [rnd_.randrange(steps) for _ in range(400)]:
            shot.back()
            if b.s.cycle_write(pin, v, at) <= at:
                continue
            b.s.cycle(3)
            k += not ok()
        shot.back()
        if k:
            lost.append("%s: %d of 400" % (what, k))
    b.check("lost", lost, [])
    return b


def L3b():
    """as L3, HOLD and ACK of the batch and the answer ACCEPT of a dose before EVERY statement of the cycle: none is lost"""
    b = mid()

    def feeding():
        b.w("Ilk.SetClean", True)
        b.run(1)
        b.w("Rcp.OpLoad", True)
        b.run(1)
        b.cmd(PROC, "Start")
        b.until(lambda: b.g("G.Net") > 50, 900)

    def asks():
        b.s = mid().s
        feeding()
        b.until(lambda: b.ph(A, "StepNo") == 6, 900)
        b.w("Plant.WJump", 6.0)
        b.until(lambda: b.ph(A, "StepNo") == 9, 200)
        b.run(1)

    for what, go, pin, ok in (("HOLD", feeding, "G.Ph[8].CmdHold", lambda: b.ph(PROC) in (HOLDING, HELD)),
                              ("ACK", lambda: (b.cmd(PROC, "Abort"), b.until(lambda: b.ph(PROC, "AckNeeded"), 60), b.run(5)), "G.Ph[8].CmdAck", lambda: not b.ph(PROC, "AckNeeded")),
                              ("ACCEPT", asks, "G.Ph[1].CmdAccept", lambda: b.ph(A, "Decision") == 0)):
        go()
        b.check(what + ": to be done", ok(), False)
        shot, steps, lost = Shot(b.s), b.s.cycle_write(None, 0, -1), []
        for at in range(steps):
            shot.back()
            if b.s.cycle_write(pin, True, at) <= at:
                continue
            b.s.cycle(2)
            if not ok():
                lost.append(at)
        shot.back()
        b.check("%s before each of %d statements: lost at" % (what, steps), [steps > 1000, lost[:8]], [True, []])
    return b


def L4():
    """whole numbers (indices are made of some) written between two statements of the cycle: the program runs on"""
    b, bad, n = mid(), {}, 0
    b.batch()
    b.until(lambda: b.ph(A) == RUN and b.g("G.Net") > 100, 900)
    q, rnd_, steps = b.s, random.Random(6), b.s.cycle_write(None, 0, -1)
    shot = Shot(q)
    ints = [m for m, a, t, r in q.leaves() if t in ("INT", "DINT") and not re.search(r"\[(?!0\]|1\]|1,1\])[^\]]*\]", m)]
    ptr = [m for m in ints if re.search(r"Ptr$|LogN$|\.k[PHW]$|Idx$", m)]
    for m, k in [(m, 1500) for m in ptr] + [(m, 4) for m in ints if m not in ptr]:
        for x in (-1, 32767):
            for _ in range(k):
                shot.back()
                at = rnd_.randrange(steps)
                n += 1
                try:
                    q.cycle_write(m, x, at)
                    q.cycle(1)
                except SclTrap as e:
                    bad.setdefault(m, "%s := %d at %d: %s" % (m, x, at, e))
    b.check("%d writes into %d numbers, %d of them indices by name; stops" % (n, len(ints), len(ptr)), list(bad.values())[:12], [])
    return b


def soak(kg, sp, rate, wrong=None):
    """a bench at the start of the soak; the raw signal of TT01 has "Inj".Add on top (mA)"""
    b = Bench()
    b.s = Sim(SRC, dt=0.1, patch={"80_unit.scl": [('"TT01"(Raw := "Plant".TT01_mA', '"TT01"(Raw := "Plant".TT01_mA + "Inj".Add')],
                                  "36_FB_Plant.scl": [('FUNCTION_BLOCK "FB_Plant"', 'DATA_BLOCK "Inj"\nVAR\n  Add : Real;\nEND_VAR\nBEGIN\nEND_DATA_BLOCK\nFUNCTION_BLOCK "FB_Plant"')]})
    b.s["Plant.Vessel"], b.s["Plant.VesselT"] = kg, 20.0
    b.run(20)
    b.start(AGIT, 50, 240)
    b.run(25)
    b.start(TEMP, sp, rate, 60.0)
    b.until(lambda: b.g("Seq_Temp_DB.Soak.X"), 12000)
    b.run(1)
    return b


def D1():
    """the temperature controller tracks when the TEMP phase says so: the ramp's integral is dropped once in the soak; no wind-up while the agitator is off"""
    b = soak(600.0, 60.0, 1.0)
    i0 = b.g("TIC01.iAcc")
    b.run(12)
    b.notes = {"integral 1 s after the start of the soak, %": i0}
    b.check("600 kg, 60 degC, 1 K/min: integral 13 s after the start of the soak, %", b.g("TIC01.iAcc"), -5, 5)
    top = 0.0
    for _ in range(3000):
        b.run(1)
        top = max(top, b.g("Plant.VesselT"))
    b.check("highest vessel temperature in 50 min, degC", top, 60, 61.2)
    b.fresh(vessel=600.0)
    b.start(AGIT, 50, 240)
    b.run(25)
    b.start(TEMP, 60.0, 1.0, 60.0)
    b.run(600)
    b.cmd(AGIT, "Stop")
    b.until(lambda: not b.g("G.AgitOk20"), 60)
    b.run(1)
    top = 0.0
    for _ in range(600):
        b.run(1)
        if b.ph(TEMP) == RUN:
            top = max(top, b.g("TIC01.Out"))
    b.check("agitator stopped while heating: highest controller output while the phase still runs, %", top, 0, 0.1)
    return b


def D2():
    """one wrong sample, and two in a row, of the vessel temperature, inside +-1 K of the set value, at the start of the soak while the vessel still lags: beside a twin without it"""
    b = Bench()
    for kg, sp, rate, wrong in [x + (w,) for x in ((600.0, 60.0, 2.0), (600.0, 75.0, 3.0), (1000.0, 60.0, 2.0), (1000.0, 75.0, 1.0)) for w in (1, 2)]:
        q = [soak(kg, sp, rate), soak(kg, sp, rate)]
        pv = q[0].g("TT01.Pv")
        q[1].w("Inj.Add", (sp - pv) * 16.0 / 150.0)
        q[0].run(0.1 * wrong)
        q[1].run(0.1 * wrong)
        n = "%d kg, %d degC, %d K/min, %d wrong: " % (kg, sp, rate, wrong)
        # LibAnalog 1.3 keeps ONE wrong sample out; two in a row come out and must meet the phase
        b.check(n + "the vessel lags; the wrong sample is in the band behind TT01", [sp - pv > 1.0, abs(q[1].g("TT01.Pv") - sp) < 0.5], [True, wrong == 2])
        q[1].w("Inj.Add", 0.0)
        off = 0
        for _ in range(1800):
            q[0].run(1)
            q[1].run(1)
            off += abs(q[0].g("TIC01.Out") - q[1].g("TIC01.Out")) > 1.0
        b.check(n + "s with the output more than 1 % off the twin, in 30 min", off, 0, 60)
    return b


def D3():
    """run and speed feedback of the agitator missing for one tick and for 0.5 s at the end of the ramp, beside a twin without it; for 5 s the phase holds"""
    b = Bench()
    for secs in (0.1, 0.5, 5.0):
        q = [soak(1000.0, 60.0, 2.0), soak(1000.0, 60.0, 2.0)]
        q[1].w("Plant.AgSecs", secs - 0.05)
        i0, far, cold, low, held = q[0].g("TIC01.iAcc"), 0.0, 0.0, 1e9, False
        for k in range(9000):
            q[0].run(0.1)
            q[1].run(0.1)
            if k < 80:
                low = min(low, q[1].g("TIC01.iAcc"))
            held = held or q[1].g("G.Ph[5].State") in (2, 3)
            far = max(far, abs(q[0].g("TIC01.Out") - q[1].g("TIC01.Out")))
            cold = max(cold, abs(q[0].g("Plant.VesselT") - q[1].g("Plant.VesselT")))
        n = "missing for %g s: " % secs
        b.notes[n + "integral before, lowest in 8 s, %; controller output off the twin, %; vessel off the twin in 15 min, K"] = [i0, low, far, cold]
        b.check(n + "the phase was held", held, secs > 1.5)
        if secs < 1.5:
            b.check(n + "controller output off the twin, %", far, 0, 1)
            b.check(n + "vessel off the twin, K", cold, 0, 0.1)
    return b


def ramp_start(kind, kg, add, secs, late):
    """the vessel temperature over a pass in which TEMP takes the start of its ramp: add K on TT01 for secs, from late ticks after the command on.
    kind: start (20 to 60 degC, 1 K/min), cool (75 to 35 degC, 0.5 K/min), restart (after a hold in a ramp to 75 degC; add None: the sample reads 75)"""
    b = Bench()
    b.s = Sim(SRC, dt=0.1, patch={"36_FB_Plant.scl": [("#TT01_mA := 4.0 + 16.0 * LREAL_TO_REAL(#tSens) / 150.0;", "#TT01_mA := 4.0 + 16.0 * LREAL_TO_REAL(#tSens) / 150.0 + \"Inj\".Add;"), ('FUNCTION_BLOCK "FB_Plant"', 'DATA_BLOCK "Inj"\nVAR\n  Add : Real;\nEND_VAR\nBEGIN\nEND_DATA_BLOCK\nFUNCTION_BLOCK "FB_Plant"')]})
    b.s["Plant.Vessel"], b.s["Plant.VesselT"] = kg, 75.0 if kind == "cool" else 20.0
    b.run(20)
    b.start(AGIT, 50, 240)
    b.run(25)
    if kind == "cool":
        b.start(TEMP, 75.0, 2.0, 600.0)
        b.run(600)
        b.w("G.Ph[5].P[2]", 0.5)
        b.w("G.Ph[5].P[1]", 35.0)
    elif kind == "start":
        for i, v in enumerate((60.0, 1.0, 60.0), 1):
            b.w("G.Ph[5].P[%d]" % i, v)
        b.cmd(TEMP, "Start")
    else:
        b.start(TEMP, 75.0, 1.0, 60.0)
        b.run(900)
        b.cmd(TEMP, "Hold")
        b.until(lambda: b.ph(TEMP) == HELD, 60)
        b.run(60)
        b.cmd(TEMP, "Ack")
        b.run(0.3)
        b.cmd(TEMP, "Restart")
    x = 75.0 - b.g("TT01.Pv") if add is None else add
    if late:
        b.run(late * 0.1)
    b.w("Inj.Add", x * 16.0 / 150.0)
    b.run(secs)
    b.w("Inj.Add", 0.0)
    y = []
    for _ in range(240):
        y.append((b.g("Plant.VesselT"), b.g("G.TempSp")))
        b.run(10)
    return y


def D4(part=0):
    """a wrong temperature, inside the sensor range, for one tick, 2 s and 10 s in the pass in which TEMP takes the start of its ramp: at START, at a new set value, at RESTART; beside a twin without it"""
    b = Bench()
    for kind, kg, adds in ((("start", 800.0, (10.0, -10.0)),), (("cool", 800.0, (10.0, 3.0)),), (("cool", 800.0, (-10.0,)), ("cool", 300.0, (10.0,))), (("restart", 300.0, (None, 10.0, -10.0)),))[part]:
        base = ramp_start(kind, kg, 0.0, 0.1, 0)
        for add in adds:
            for secs, lates in ((0.1, (0, 1, 2, 3)), (2.0, (0,)), (10.0, (0,))):
                worst = (0.0, 0.0, 0.0)
                for late in lates:
                    y = ramp_start(kind, kg, add, secs, late)
                    off = max(abs(p[0] - q[0]) for p, q in zip(y, base))
                    worst = max(worst, (off, max(p[0] for p in y), max(abs(p[1] - q[1]) for p, q in zip(y, base))))
                n = "%s, %g kg, %s for %g s: " % (kind, kg, "reads 75 degC" if add is None else "%+g K" % add, secs)
                b.notes[n + "vessel off the twin K, hottest degC (twin %.1f), set value off K" % max(q[0] for q in base)] = list(worst)
                b.check(n + "vessel off the twin, K", worst[0], 0, 0.5 if secs < 5 else 2.5)
    return b


def D4b():
    """the same: at a new, lower set value, too high"""
    return D4(1)


def D4c():
    """the same: at a new, lower set value, too low, and with a small batch"""
    return D4(2)


def D4d():
    """the same: at RESTART"""
    return D4(3)


def L7():
    """two of the three copies of a number written with no number, infinity or 1E13 in one write: the good third is kept"""
    b = Bench()
    d = pathlib.Path(tempfile.mkdtemp()) / "90_vote.scl"
    f = (pathlib.Path(SRC) / "40_FB_WtHold.scl").read_text()
    f = f[f.index('FUNCTION "VoteR"'):f.index('FUNCTION "VoteB"')]
    d.write_text(f + 'DATA_BLOCK "Vt"\nVAR\n  V : Real; A : Real; B : Real; Q : Real; Big : Real;\nEND_VAR\nBEGIN\nEND_DATA_BLOCK\nORGANIZATION_BLOCK "Main"\nBEGIN\n'
                 '  "Vt".Q := "VoteR"(V := "Vt".V, A := "Vt".A, B := "Vt".B);\nEND_ORGANIZATION_BLOCK\n')
    s = Sim([str(d)], 0.1)
    for name, x in (("no number", float("nan")), ("infinity", float("inf")), ("1E13", 1e13)):
        for bad in ("VA", "VB", "AB", "V", "A", "B"):
            for k in "VAB":
                s["Vt." + k] = x if k in bad else 300.0
            s.cycle(1)
            b.check("%s in %s: the vote, kg" % (name, " and ".join(bad)), s["Vt.Q"], 300, 300)
    return b


TESTS = ("B1 B2 B3 B4 H1 H2 H3 H4 H5 H6 H7 H8 H9 H10 H11 H12 H13 H14 H15 H15b H15c H16 H17 H18 H18b H18c H19 H20 H21 H22 H23 R1 R2 R3 R4 R5 R6 R7 R8 R9 R9b R9c R9d R9e R9f R9g R9h R9i R10 R11 R12 R12b R12c R12d R13 R13b R13c R14 R14b R14c R14d R15 R16 R17" + " L1 L1b L1c L2 L3 L3b L4 L5 L6 L6b W1 W2 W3 D1 D2 D3 D4 D4b D4c D4d L7").split()


def one(n):
    t0 = time.time()
    try:
        b = globals()[n]()
        c, notes, w = b.checks, b.notes, b.s.warnings()
    except (SclTrap, RuntimeError, ArithmeticError, ValueError, KeyError, TypeError) as e:
        c, notes, w = [{"check": "runs to its end", "expected": "yes", "got": "%s: %s" % (type(e).__name__, e), "ok": False}], {}, []
    return {"test": n, "what": " ".join(globals()[n].__doc__.split()), "bench": "offline (sclsim.py), not a CPU; cycle 0.1 s",
            "pass": bool(c) and all(x["ok"] for x in c), "checks": c, "notes": {k: rnd(v) for k, v in notes.items()}, "warnings": w, "wall_s": round(time.time() - t0, 1)}


def main():
    global SRC
    a = sys.argv[1:]
    if "--src" in a:
        i = a.index("--src")
        SRC = os.environ["MIXER_SRC"] = str(pathlib.Path(a[i + 1]).resolve())
        del a[i:i + 2]
    if not a:
        for n in TESTS:
            print("%-4s %s" % (n, " ".join(globals()[n].__doc__.split())))
        return 0
    names = TESTS if a == ["all"] else a
    Sim(SRC, dt=0.1)                                     # compile once
    out = pathlib.Path(os.environ.get("MIXER_RES", HERE / "results" / "offline"))
    out.mkdir(parents=True, exist_ok=True)
    fail = 0
    with ProcessPoolExecutor(min(8, len(names))) as ex:
        for d in ex.map(one, names):
            (out / (d["test"] + ".json")).write_text(json.dumps(d, indent=1) + "\n")
            print("%s %s  (%s s) %s" % (d["test"], "PASS" if d["pass"] else "FAIL", d["wall_s"], d["what"]))
            for c in d["checks"]:
                if not c["ok"] or os.environ.get("MIXER_V"):
                    print("   %s %s: expected %s, got %s" % ("ok " if c["ok"] else "BAD", c["check"], c["expected"], c["got"]))
            for x in d["warnings"]:
                print("       " + str(x))
            fail += not d["pass"]
    print("%d of %d pass" % (len(names) - fail, len(names)))
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main())
