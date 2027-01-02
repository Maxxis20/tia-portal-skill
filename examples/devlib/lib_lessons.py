#!/usr/bin/env python3
"""Tests A5 to A16 of the device library, each block ALONE (A12: the demo plant):

    A5  a client's write (NaN, infinity) lands between any two statements of a block: into every Real pin, memory value
        and output, before every statement of the call; also a button press and an entered value: none may be lost
    A6  slow sums at a cycle of 1 ms with real time constants (filter, integral, ramps, delays of 900 s and more)
    A7  numbers that are finite but far out of the range of their function (1E11): how long until all is right again
    A9  numbers JUST outside the range of their function; SpLo / SpHi moved past the set value; alarm delays far below 0
    A10 the PID beside the plain law without any limit on the integral: Man to Auto with a large error, one bad sample of Pv
    A11 the same inside the program (src/21_rig_law.scl): a jump of the measurement 0.3 s before the integral is set, at each place where it is set
    A13 one write of no number, infinity, 1E13, 1E11, 0 into each copy of the integral and into the output, beside a twin without it (src/22_rig_vote.scl)
    A14 the open switch of XV01 wrong for one call and 1.5 s in the demo plant: LIC01 beside a twin without it
    A15 one wrong value at the start of the PID, before and after a bad signal, after a CPU start and after a pause in the calls, LibPid alone and
        behind LibAnalog, beside the plain law and a twin that sees no wrong value (src/23_rig_start.scl); what counts as a pause
    A12 every BOOL input of the devices of the demo plant written once from outside: none may keep it
    A8  the start history and Sim, a gain below 0, set values that cannot work, the start of the integral

    python3 lib_lessons.py                 # all
    python3 lib_lessons.py <folder> [A5]   # another copy of the sources, one group

OFFLINE (the skill's scripts/sclsim.py), not a CPU."""
import ctypes, math, os, pathlib, sys, tempfile
from concurrent.futures import ProcessPoolExecutor
HERE = pathlib.Path(__file__).resolve().parent
for _d in (HERE.parents[1] / "scripts", HERE.parents[1] / "skill" / "scripts"):      # the skill's scripts folder
    sys.path.insert(0, str(_d))
import sclsim                                                                # noqa: E402
from sclsim import Sim, SclTrap                                              # noqa: E402

_program, _known = sclsim.Program, {}


def program(files, patch=None, midwrite=False):
    """each text is translated once in a process: most groups start the same block many times"""
    if patch:
        return _program(files, patch, midwrite)
    k = tuple(pathlib.Path(f).read_text() for f in files), midwrite
    if k not in _known:
        _known[k] = _program(files, patch, midwrite)
    return _known[k]


sclsim.Program = program

SRC = pathlib.Path(next((a for a in sys.argv[1:] if os.path.isdir(a)), HERE / "src"))
NAN, INF = math.nan, math.inf


POOL = {}


def rig(block, base=None, dt=0.1, midwrite=False):
    """a rig nobody holds any more is used again, all its memory back at the start: macOS looks at each newly loaded library for 0.1 s and more"""
    pool = POOL.setdefault((block, dt, midwrite), [])
    s = next((x for x in pool if sys.getrefcount(x) <= 3), None)                # the pool, x, the argument of getrefcount
    if s is None:
        s = new_rig(block, dt, midwrite)
        pool.append(s)
    else:
        s.lib.sim_poke(-1, None, bytes(8), 0)
        s.lib.sim_now()[0] = s.lib.sim_wall()[0] = 0.0
        s.lib.sim_clear()
        s.lib.sim_init()
    for k, v in (base or {}).items():
        s["D." + k] = v
    return s


def new_rig(block, dt, midwrite):
    d = pathlib.Path(tempfile.mkdtemp())
    (d / "rig.scl").write_text('DATA_BLOCK "D"\n{ S7_Optimized_Access := \'TRUE\' }\n"%s"\nBEGIN\nEND_DATA_BLOCK\n'
                               'ORGANIZATION_BLOCK "Main"\n{ S7_Optimized_Access := \'TRUE\' }\nBEGIN\n   "D"();\nEND_ORGANIZATION_BLOCK\n' % block)
    s = Sim([str(next(SRC.glob("*_LibFix.scl"))), str(next(SRC.glob("*_%s.scl" % block))), str(d / "rig.scl")], dt, midwrite=midwrite)
    return s


class Shot:
    """the whole state of a rig, put back in microseconds"""
    def __init__(self, s):
        self.s, lv = s, list(s.leaves())
        self.a = min(a for _, a, _, _ in lv)
        self.n = max(a for _, a, _, _ in lv) + 8 - self.a
        self.b, self.t = ctypes.string_at(self.a, self.n), s.now

    def back(self):
        ctypes.memmove(self.a, self.b, self.n)
        self.s.lib.sim_now()[0] = self.t


class Check:
    def __init__(self):
        self.n, self.bad = 0, []

    def want(self, what, ok, got=None):
        self.n += 1
        if not ok:
            self.bad.append((what, got))

    def near(self, what, got, want, tol):
        self.want(what, math.isfinite(got) and abs(got - want) <= tol, "%.5g, wanted %.5g +- %.3g" % (got, want, tol))


# ---- A5 ----------------------------------------------------------------------------------------------------------------
MOT = {"OvlOk": True, "OpMode": 2, "AutoCmd": True, "RunFb": True, "MaxStarts": 3}
STATES = {                       # block: [(state, watched outputs with tolerance, signals: their own reaction is allowed)]
    "LibPid": [({"OpMode": 2, "Pv": 52.0, "Ti": 1.0e6, "Td": 10.0, "SpRate": 5.0}, {"Out": 0.5, "Sp": 0.1}, {"Pv"}),
               ({"OpMode": 3, "SpExt": 40.0, "Pv": 41.0, "Ti": 1.0e6}, {"Out": 0.5, "Sp": 0.1}, {"Pv"}),
               ({"TrkOn": True, "TrkVal": 33.0, "Pv": 41.0}, {"Out": 0.5}, {"Pv"}),
               ({"OpMode": 1, "OpOut": 25.0, "Pv": 41.0}, {"Out": 0.5}, {"Pv"})],
    "LibAnalog": [({"Raw": 12.0}, {"Pv": 0.01, "Bad": 0, "H": 0, "L": 0}, set()),
                  ({"Raw": 18.0}, {"Pv": 0.01, "Bad": 0, "H": 0, "HH": 0}, set())],
    "LibMotor": [(MOT, {"Out": 0, "Fault": 0, "RunHrs": 0.002}, set()), (dict(MOT, AutoCmd=False, RunFb=False), {"Out": 0, "Fault": 0}, set())],
    "LibMotorVsd": [(dict(MOT, AutoSpd=60.0, SpdFb=60.0), {"Out": 0, "Fault": 0, "SpdRef": 1.0, "SpdSp": 0.1}, {"SpdFb"})],
    "LibValve": [({"AutoCmd": True, "ZSO": True}, {"Out": 0, "Fault": 0}, set())],
    "LibTotal": [({"Flow": 5.0, "PulseQty": 50.0}, {"FlowAct": 0.01, "Total": 1.5}, {"Flow"})],
    "LibValvePos": [({"AutoPos": 60.0, "PosFb": 60.0, "PosRate": 5.0}, {"PosRef": 0.6, "Out": 0.6, "Fault": 0}, {"PosFb"})],
}


def midwrite(block):
    """how many of the writes got a number that is none into an output, or moved an output that must stand"""
    c, writes, first = Check(), 0, {}
    for base, watch, signals in STATES[block]:
        s = rig(block, base, midwrite=True)
        s.cycle(300)
        st = s.pr.types[s.pr.dbs["D"]["t"][1]]
        sec = {k.upper(): f["sec"] for k, f in st.f.items()}
        lv = [(n, a, t) for n, a, t, r in s.leaves() if t in ("REAL", "LREAL") and not (n.endswith("]") and int(n[n.rindex("[") + 1:-1]) > 3)]
        outs = [(n, a, ("e", t)) for n, a, t in lv if sec[n[2:].split("[")[0].upper()] == "VAR_OUTPUT"]
        shot = Shot(s)
        steps = s.cycle_write(None, 0, -1)
        ref = {w: float(s["D." + w]) for w in watch}
        for n, a, t in lv:
            nm = n[2:].split("[")[0]
            if nm == "mem":
                continue                                    # RUNTIME writes it itself
            for x in (NAN, INF):
                for at in range(steps):
                    shot.back()
                    old = s[n]
                    s.cycle_write(n, x, at)
                    writes += 1
                    why = [o for o, b, u in outs if o != n and not math.isfinite(s.read(b, u, 0))]
                    if nm in signals:
                        s[n] = old
                    s.cycle(1)
                    why += [o for o, b, u in outs if not math.isfinite(s.read(b, u, 0))]
                    if nm not in signals:
                        why += ["%s %.4g, was %.4g" % (w, s["D." + w], ref[w]) for w, tol in watch.items() if not abs(float(s["D." + w]) - ref[w]) <= tol]
                    if why:
                        first.setdefault((n, "NaN" if x != x else "inf"), [0, at, why[:2]])[0] += 1
    c.n = writes
    c.bad = [(k[0], k[1], "%d of the places, first %d: %s" % (v[0], v[1], v[2])) for k, v in first.items()]
    return c


def presses():
    """a button press or an entered value that lands anywhere in the call must act"""
    c = Check()
    man = {"OvlOk": True, "OpMode": 1}
    cases = [("LibMotor", man, "OpStart", True, lambda s: s["D.Out"]), ("LibMotorVsd", man, "OpStart", True, lambda s: s["D.Out"]),
             ("LibMotor", dict(man, OvlOk=False), "OpReset", True, None), ("LibValve", {"OpMode": 1, "ZSC": True}, "OpOpen", True, lambda s: s["D.Out"]),
             ("LibTotal", {"Flow": 5.0}, "OpReset", True, lambda s: s["D.TotalDay"] < 2.0),
             ("LibPid", {"OpMode": 1, "OpOut": 130.0, "Pv": 50.0}, "OpOut", 40.0, lambda s: s["D.Out"] == 40.0),
             ("LibPid", {"OpMode": 1, "OpOut": 30.0, "Pv": 50.0}, "OpOut", 40.0, lambda s: s["D.Out"] == 40.0),
             ("LibPid", {"OpMode": 2, "Pv": 50.0, "SpRate": 0.0}, "OpSp", 61.0, lambda s: s["D.Sp"] == 61.0),
             ("LibValvePos", {"OpMode": 1, "OpPos": 20.0, "PosFb": 20.0}, "OpPos", 35.0, lambda s: s["D.PosRef"] == 35.0)]
    for block, base, pin, v, ok in cases:
        s = rig(block, base, midwrite=True)
        s.cycle(30)
        if ok is None:                                      # reset of an overload that is healthy again
            s["D.OvlOk"] = True
            ok = lambda s: not s["D.Fault"]
        shot = Shot(s)
        lost = []
        steps = s.cycle_write(None, 0, -1)
        for at in range(steps):
            shot.back()
            s.cycle_write("D." + pin, v, at)
            s.cycle(2)
            if not ok(s):
                lost.append(at)
        c.want("%s %s: lost when it lands before statement" % (block, pin), not lost, "%d of %d places, first %s" % (len(lost), steps, lost[:3]))
    # the trip written away in the middle of the call while the safety interlock is open: no cycle with Out
    for block in ("LibMotor", "LibMotorVsd"):
        s = rig(block, MOT, midwrite=True)
        s.cycle(30)
        s["D.SafIlk2"] = False
        s.cycle(3)
        shot, on = Shot(s), []
        for at in range(s.cycle_write(None, 0, -1)):
            shot.back()
            s.cycle_write("D.Tripped", False, at)
            if s["D.Out"]:
                on.append(at)
        c.want(block + ": Out with an open safety interlock", not on, on[:3])
    return c


# ---- A6 ----------------------------------------------------------------------------------------------------------------
def slow_time():
    """1 ms cycle: a delay may be wrong by 0.1 %, not more"""
    c, T = Check(), 9000.0

    def delay(what, block, base, go, done, t=T):
        s = rig(block, base, 0.001)
        s.cycle(1500)
        go(s)
        s.run(t * 0.999 - 1)
        early = done(s)
        t1 = s.until(lambda: done(s), t * 0.002 + 2, 100)
        c.want(what, not early and t1 >= 0, "early" if early else "not after %.0f s, set %.0f s" % (t * 1.001, t))
    put = lambda **k: (lambda s: [s.__setitem__("D." + a, b) for a, b in k.items()])
    is_ = lambda n: (lambda s: bool(s["D." + n]))
    delay("LibAnalog BadDly", "LibAnalog", {"Raw": 12.0, "BadDly": T}, put(Raw=3.0), is_("Bad"))
    delay("LibAnalog DlyHL (H)", "LibAnalog", {"Raw": 12.0, "DlyHL": T, "FiltT": 0.0}, put(Raw=18.0), is_("H"))
    delay("LibAnalog DlyHL (L)", "LibAnalog", {"Raw": 12.0, "DlyHL": T, "FiltT": 0.0}, put(Raw=5.0), is_("L"))
    delay("LibAnalog DlyHHLL (HH)", "LibAnalog", {"Raw": 12.0, "DlyHHLL": T, "FiltT": 0.0}, put(Raw=19.9), is_("HH"))
    delay("LibAnalog DlyHHLL (LL)", "LibAnalog", {"Raw": 12.0, "DlyHHLL": T, "FiltT": 0.0}, put(Raw=4.1), is_("LL"))
    delay("LibPid DevDly", "LibPid", {"OpMode": 2, "Pv": 50.0, "DevDly": T}, put(Pv=80.0), is_("AlmDev"))
    for b in ("LibMotor", "LibMotorVsd"):
        delay(b + " FbTime, no feedback", b, {"OvlOk": True, "OpMode": 2, "FbTime": T}, put(AutoCmd=True), is_("Fault"))
        delay(b + " FbLoss", b, {"OvlOk": True, "OpMode": 2, "FbLoss": T, "AutoCmd": True, "RunFb": True}, put(RunFb=False), is_("Fault"))
        delay(b + " FbTime, does not stop", b, {"OvlOk": True, "OpMode": 2, "FbTime": T, "AutoCmd": True, "RunFb": True}, put(AutoCmd=False), is_("Fault"))
        delay(b + " StartWin 9000 s", b, {"OvlOk": True, "OpMode": 2, "MaxStarts": 1, "StartWin": T, "AutoCmd": True, "RunFb": True},
              lambda s: (put(AutoCmd=False, RunFb=False)(s), s.cycle(2), put(AutoCmd=True)(s)), is_("Out"))
    delay("LibValve TravTime", "LibValve", {"ZSC": True, "TravTime": T}, put(AutoCmd=True, ZSC=False), is_("Fault"))
    delay("LibValvePos DevTime", "LibValvePos", {"AutoPos": 50.0, "PosFb": 50.0, "DevTime": T}, put(PosFb=90.0), is_("Fault"))
    return c


def slow_sums():
    c = Check()
    # until 1.3 this row had FiltT 900 s, 10 calls before the step and 50.632 after 900 s. Changed because the block changed: 2.0.0 takes 60 s at
    # most and gives the plain mean until FiltT is over (the old row gives 51.0 on it)
    s = rig("LibAnalog", {"Raw": 12.0, "FiltT": 60.0}, 0.001)
    s.run(61)
    s["D.Raw"] = 12.16                                                          # + 1 %
    s.run(60)
    c.near("LibAnalog FiltT 60 s, step 1 %, after 60 s", s["D.Pv"], 50 + 1 - math.exp(-1), 0.005)
    s = rig("LibPid", {"OpMode": 2, "Pv": 50.0, "Kp": 1.0, "Ti": 3600.0, "SpRate": 0.0, "Dir": False}, 0.001)
    s["D.OpOut"] = 0.0
    s["D.TrkOn"], s["D.TrkVal"], s["D.Pv"] = True, 50.0, 49.9                   # e = 0.1 %
    s.cycle(5)
    s["D.TrkOn"] = False
    s.run(3600)
    c.near("LibPid Ti 3600 s, e 0.1 %, I after 3600 s", s["D.Integ"], 50.0, 0.01)
    s = rig("LibPid", {"OpMode": 2, "Pv": 50.0, "SpRate": 0.05}, 0.001)
    s.cycle(5)
    s["D.OpSp"] = 80.0
    s.run(3600)
    c.near("LibPid SpRate 0.05 per min, after 1 h", s["D.Sp"], 53.0, 0.005)
    s = rig("LibMotorVsd", dict(MOT, AutoSpd=50.0, RampUp=0.0, RampDn=0.0), 0.001)
    s.cycle(5)
    s["D.RampUp"], s["D.RampDn"], s["D.AutoSpd"] = 0.003, 0.003, 90.0
    s.run(3600)
    c.near("LibMotorVsd RampUp 0.003 %/s, after 1 h", s["D.SpdRef"], 60.8, 0.02)
    s["D.AutoSpd"] = 20.0
    s.run(3600)
    c.near("LibMotorVsd RampDn 0.003 %/s, after 1 h", s["D.SpdRef"], 50.0, 0.04)
    s = rig("LibValvePos", {"AutoPos": 50.0, "PosFb": 50.0}, 0.001)
    s.cycle(5)
    s["D.PosRate"], s["D.AutoPos"], s["D.DevLim"] = 0.003, 90.0, 100.0
    s.run(3600)
    c.near("LibValvePos PosRate 0.003 %/s, after 1 h", s["D.PosRef"], 60.8, 0.02)
    s = rig("LibValvePos", {"AutoPos": 50.0, "PosFb": 50.0, "SimLag": 900.0, "DevLim": 100.0}, 0.001)
    s.cycle(5)
    s["D.Sim"] = True
    s["D.AutoPos"] = 51.0
    s.run(900)
    c.near("LibValvePos SimLag 900 s, step 1 %, after 900 s", s["D.Pos"], 50 + 1 - math.exp(-1), 0.005)
    s = rig("LibTotal", {"Flow": 0.01}, 0.001)
    s["D.totSum"] = s["D.totK"] = 1.0e6
    s.run(3600)
    c.near("LibTotal 0.01 units/s at 1E6, 1 h", s["D.totSum"], 1.0e6 + 36, 0.05)
    for b in ("LibMotor", "LibMotorVsd"):
        s = rig(b, MOT, 0.001)
        s["D.runSec"] = s["D.runK"] = 3.6e8                                     # 100 000 h
        s.run(3600)
        c.near(b + " running hours at 100 000 h, 1 h", s["D.runSec"] - 3.6e8, 3600.0, 0.1)
    return c


# ---- A7 ----------------------------------------------------------------------------------------------------------------
def far_out():
    """1E11 into the memory that has a range of its own"""
    c = Check()

    def poke(block, base, what, out, tol, wait, settle=300, x=(1.0e11, -1.0e11)):
        for v in x:
            s = rig(block, base)
            s.cycle(settle)
            ref = s["D." + out]
            for n in what:
                s["D." + n] = v
            s.run(wait)
            c.near("%s %s := %g, %s after %g s" % (block, "+".join(what), v, out, wait), s["D." + out], ref, tol)
    lic = {"OpMode": 2, "Pv": 52.0, "Ti": 1.0e6, "SpRate": 10.0}
    poke("LibPid", lic, ["spAcc"], "Sp", 0.01, 300)
    poke("LibPid", lic, ["iAcc"], "Out", 1.0, 1)
    poke("LibPid", dict(lic, Td=3600.0), ["dFilt"], "Out", 1.0, 1)
    poke("LibPid", dict(lic, Td=3600.0), ["pvOld"], "Out", 1.0, 1)
    poke("LibPid", {"OpMode": 2, "Pv": 52.0, "PvBad": True, "BadAct": 0}, ["outK"], "Out", 100.0, 1)
    poke("LibAnalog", {"Raw": 12.0, "FiltT": 60.0}, ["filt"], "Pv", 0.5, 300)
    poke("LibMotorVsd", dict(MOT, AutoSpd=60.0, SpdFb=60.0), ["refK", "SpdRef"], "SpdRef", 0.1, 10)
    poke("LibValvePos", {"AutoPos": 60.0, "PosFb": 60.0, "PosRate": 5.0}, ["refK", "PosRef"], "PosRef", 0.1, 15)
    return c


# ---- A8 ----------------------------------------------------------------------------------------------------------------
def starts():
    c = Check()
    for b in ("LibMotor", "LibMotorVsd"):
        for mode in (1, 2):
            s = rig(b, {"OvlOk": True, "OpMode": mode, "StartWin": 1.0e12})

            def go(on):
                if mode == 2:
                    s["D.AutoCmd"] = on
                else:
                    s["D.OpStart" if on else "D.OpStop"] = True
                s.cycle(2)
            go(True)
            c.want("%s mode %d: StartWin parked at 1E12: the first start is accepted" % (b, mode), s["D.Out"])
            c.want("%s: StartWin 1E12 shows ParLim, waits 1E6 s at most" % b, s["D.ParLim"] and s["D.StartWait"] <= 1.0e6, s["D.ParLim"])
            s = rig(b, {"OvlOk": True, "OpMode": mode, "Sim": True, "MaxStarts": 3})
            for _ in range(3):
                go(True); s.cycle(15); go(False); s.cycle(15)
            c.want("%s mode %d: 3 starts in Sim, no Out" % (b, mode), not s["D.Out"] and s["D.Starts"] == 0)
            s["D.Sim"] = False
            s.cycle(2)
            go(True)
            c.want("%s mode %d: 3 starts in Sim do not use up the start limit of the real motor" % (b, mode), s["D.Out"], s["D.StartWait"])
            # Sim off while the motor runs in Sim
            for what, pre, ok in (("all healthy", {}, True), ("Perm1 0", {"Perm1": False}, False), ("start limit used up", None, False)):
                s = rig(b, {"OvlOk": True, "OpMode": mode, "MaxStarts": 1, "FbLoss": 0.1})
                s.cycle(2)
                if pre is None:
                    go(True); s["D.RunFb"] = True; s.cycle(20); go(False); s["D.RunFb"] = False; s.cycle(5)
                    s["D.MaxStarts"] = 2                                       # room for the start in Sim ...
                s["D.Sim"] = True
                s.cycle(2)
                go(True); s.cycle(20)
                assert s["D.Running"] and not s["D.Out"]
                s["D.MaxStarts"] = 1
                for k, v in (pre or {}).items():
                    s["D." + k] = v
                s["D.Sim"] = False
                on = 0
                for k in range(20):
                    s.cycle(1)
                    on += s["D.Out"]
                    s["D.RunFb"] = bool(s["D.Out"]) and k > 5                  # the contactor's feedback comes after 0.6 s
                c.want("%s mode %d: Sim off while it runs, %s: %s" % (b, mode, what, "starts, no fault" if ok else "stops"),
                       (on == 20 and not s["D.Fault"]) if ok else on == 0, "Out in %d of 20 cycles, FaultCode %d" % (on, s["D.FaultCode"]))
                if ok:
                    c.want("%s mode %d: ... and that start is in the history" % (b, mode), s["D.StartWait"] > 0)
    s = rig("LibValve", {"ZSC": True, "Sim": True, "AutoCmd": True})
    s.run(10)
    s["D.Sim"], s["D.ZSC"] = False, False
    s.run(8)
    s["D.ZSO"] = True
    s.run(5)
    c.want("LibValve: Sim off while it is open in Sim, the real valve needs 8 s: no fault", not s["D.Fault"], s["D.FaultCode"])
    return c


def gain():
    c = Check()
    s = rig("LibPid", {"OpMode": 2, "Pv": 50.0, "Kp": -2.0, "Ti": 20.0, "Dir": False, "SpRate": 0.0})
    s["D.TrkOn"], s["D.TrkVal"] = True, 60.0
    s.cycle(3)
    s["D.TrkOn"] = False
    s["D.Pv"] = 30.0
    s.run(3600)
    c.want("Kp -2, one hour of error: ParLim", s["D.ParLim"])
    c.near("Kp -2, one hour of error: the integral stands", s["D.Integ"], 60.0, 0.01)
    s["D.Pv"] = 70.0
    s.run(600)
    c.near("... the error turned: still", s["D.Out"], 60.0, 0.01)
    s["D.Kp"], s["D.Pv"] = 2.0, 50.0
    s.run(5)
    c.near("... Kp good again", s["D.Out"], 60.0, 0.5)
    # the integral starts from inside OutLo..OutHi
    for lo, hi, man, pv, side in ((40.0, 100.0, 0.0, 20.0, 40.0), (0.0, 60.0, 100.0, 80.0, 60.0)):
        s = rig("LibPid", {"OpMode": 1, "OpOut": man, "Pv": pv, "Kp": 1.0, "Ti": 60.0, "Dir": False, "OutLo": lo, "OutHi": hi, "SpRate": 0.0})
        s.cycle(5)
        s["D.OpMode"] = 2
        s.run(5)
        c.want("Man %g to Auto, limits %g..%g: the output leaves the limit within 5 s" % (man, lo, hi), abs(s["D.Out"] - side) > 1.0, s["D.Out"])
    return c


def parlim():
    """every set value that cannot work shows (Status bit 10), a good one does not"""
    c = Check()
    bad = {"LibAnalog": [{"LimL": 5.0}, {"RawHi": 4.0}, {"FiltT": -1.0}, {"BadDly": -1.0}, {"DlyHL": -1.0}, {"DlyHHLL": -1.0}, {"Hyst": -1.0}, {"BadLo": 22.0}],
           "LibPid": [{"OutLo": 101.0}, {"SpLo": 95.0}, {"PvHi": 0.0}, {"Ti": -1.0}, {"Td": -1.0}, {"SpRate": -1.0}, {"DevDly": -1.0}, {"Kp": -1.0}, {"DevLim": -1.0},
                      {"SafeOut": -1.0}, {"SafeOut": 101.0}, {"OutHi": 101.0}, {"OutLo": -101.0}],
           "LibValve": [{"TravTime": -1.0}, {"TravTime": 0.05}], "LibTotal": [{"Cutoff": -1.0}, {"PulseQty": -1.0}],
           "LibValvePos": [{"FailPos": -1.0}, {"FailPos": 101.0}, {"DevLim": 0.4}, {"DevTime": -1.0}, {"PosRate": -1.0}, {"SimLag": -1.0}]}
    m = [{"FbTime": -1.0}, {"FbLoss": -1.0}, {"StartWin": -1.0}, {"StartWin": 2.0e6}, {"MaxStarts": 33}, {"MaxStarts": -1}, {"MaintHrs": -1.0}, {"MaintStarts": -1}]
    bad["LibMotor"], bad["LibMotorVsd"] = m, m + [{"SpdMin": -5.0}, {"SpdMax": 10.0}, {"RampUp": -1.0}, {"RampDn": -1.0}]
    for b, sets in bad.items():
        s = rig(b)
        s.cycle(3)
        c.want(b + ": defaults, no ParLim", not s["D.ParLim"])
        for d in sets:
            s = rig(b, d)
            s.cycle(3)
            c.want("%s %s: ParLim" % (b, d), s["D.ParLim"] and s["D.Status"] & 1024)
            if "SpdMin" in d:
                s["D.OvlOk"], s["D.OpMode"], s["D.AutoCmd"], s["D.AutoSpd"], s["D.RampUp"] = True, 2, True, -50.0, 0.0
                s.cycle(3)
                c.want("LibMotorVsd: no reference below 0", s["D.SpdRef"] >= 0.0, s["D.SpdRef"])
    return c


# ---- A9 ----------------------------------------------------------------------------------------------------------------
def just_out():
    """a number JUST outside the range of its function: cut back in the next call, not only 1E11"""
    c = Check()
    for td in (0.0, 10.0):
        for up in (True, False):                             # the error drives the output away from the limit it was sent to
            pv, lim, tail = (48.0, 100.0, 1.0) if up else (52.0, 0.0, -1.0)
            for x in (101.0, 150.0, 300.0, 1000.0, 2000.0, 4000.0):
                s = rig("LibPid", {"OpMode": 2, "Pv": pv, "Kp": 10.0, "Ti": 120.0, "Td": td, "Dir": True, "OpSp": 50.0})
                s.cycle(50)
                was = s["D.Out"]
                s["D.iAcc"] = x if up else -x
                s.cycle(1)
                c.near("integral %g, Td %g: the output of the next call goes on" % (x * tail, td), s["D.Out"], was, 0.1)
                s.run(30)
                c.want("integral %g, Td %g: the output is not at the limit after 30 s" % (x * tail, td), abs(s["D.Out"] - lim) > 1.0, s["D.Out"])
    # the operator tightens the limits of the set value: it follows at once, a step (decided, README); back: by the ramp
    for hi in (True, False):
        s = rig("LibPid", {"OpMode": 2, "Pv": 50.0, "OpSp": 50.0, "SpRate": 10.0})
        s.cycle(20)
        s["D.SpHi" if hi else "D.SpLo"] = 40.0 if hi else 60.0
        s.cycle(1)
        c.near("%s moved past the set value: Sp in the next call" % ("SpHi" if hi else "SpLo"), s["D.Sp"], 40.0 if hi else 60.0, 1e-3)
        s["D.SpHi" if hi else "D.SpLo"] = 90.0 if hi else 10.0
        s.run(30)
        c.near("moved back: Sp half way by the ramp after 30 s", s["D.Sp"], 45.0 if hi else 55.0, 0.1)
    # filter memory: no further than the measuring range (BadLo to BadHi) allows
    for x in (107.0, 130.0, 400.0, -7.0, -40.0):
        s = rig("LibAnalog", {"Raw": 12.0, "FiltT": 900.0})
        s.cycle(20)
        s["D.filt"] = x
        s.cycle(1)
        c.near("filter memory %g: Pv next call" % x, s["D.Pv"], 50.0, 57.0)
    for b, base, o in (("LibMotorVsd", dict(MOT, AutoSpd=60.0, SpdFb=60.0, RampUp=0.5, RampDn=0.5), "SpdRef"),
                       ("LibValvePos", {"AutoPos": 60.0, "PosFb": 60.0, "PosRate": 0.5}, "PosRef")):
        for x in (100.5, 130.0, 400.0, -0.5, -30.0):
            s = rig(b, base)
            s.cycle(3000)
            s["D.refK"] = x
            s.cycle(1)
            c.want("%s reference %g: inside 0..100 next call" % (b, x), 0.0 <= s["D." + o] <= 100.0, s["D." + o])
    # the running time of an alarm delay, written far below 0 or to no number, does not hide the alarm
    for b, base, tm, al, wait in (("LibPid", {"OpMode": 2, "Pv": 80.0, "DevLim": 10.0, "DevDly": 20.0, "Ti": 1.0e6}, "tDev", "AlmDev", 21), ("LibAnalog", {"Raw": 19.0, "LimH": 80.0, "DlyHL": 20.0}, "tH", "H", 21)):
        for x in (-1.0e9, -5.0, NAN):
            s = rig(b, base)
            s.run(3)
            s["D." + tm] = x
            s.run(wait)
            c.want("%s %s := %g: alarm %s after its delay" % (b, tm, x, al), s["D." + al])
    return c


# ---- A10 ---------------------------------------------------------------------------------------------------------------
class Plain:
    """the law of the block, positional, no limit on the integral: it only stops while the output is at a limit"""
    def __init__(self, kp, ti, td, out, e):
        self.kp, self.ti, self.td, self.out, self.e, self.d, self.i = kp, ti, td, out, e, 0.0, out - kp * e

    def step(self, e, dt=0.1):
        if self.td:
            self.d += (-self.kp * self.td * (e - self.e) / dt - self.d) * dt / (self.td / 10 + dt)
        self.e = e
        if not (self.out >= 100 and e > 0 or self.out <= 0 and e < 0):
            self.i += self.kp * dt / self.ti * e
        self.out = min(100.0, max(0.0, self.kp * e + self.i - self.d))


def plain_law():
    c = Check()
    for td in (0.0, 10.0):
        for err in (45.0, -45.0):
            for off in (60.0, -60.0):
                for wait in (0, 1, 50):                      # calls between Auto and the bad sample
                    s = rig("LibPid", {"OpMode": 1, "OpOut": 40.0, "OpSp": 50.0, "Pv": 50.0 + err, "Kp": 2.0, "Ti": 1200.0, "Td": td, "SpRate": 0.0, "Dir": True})
                    s.cycle(20)
                    s["D.OpMode"] = 2
                    s.cycle(1)
                    m = Plain(2.0, 1200.0, td, 40.0, err)
                    c.near("Man to Auto, error %g, Td %g: bumpless" % (err, td), s["D.Out"], 40.0, 0.01)
                    pv = [err] * wait + [err + off] + [err] * int(100 + 100 * td)
                    for k, e in enumerate(pv):
                        s["D.Pv"] = 50.0 + e
                        s.cycle(1)
                        m.step(e)
                        if k == wait:
                            c.near("the bad sample itself", s["D.Out"], m.out, 0.1)
                    c.near("error %g, Td %g, one sample %g off after %d calls: output beside the plain law" % (err, td, off, wait), s["D.Out"], m.out, 0.1)
                    if not td:
                        c.want("... and it is back", abs(s["D.Out"] - 40.0) < 3.0, s["D.Out"])
    # a client's write into one of the three integrals during a kick of the derivative part, output free (jump 0.3) or at a limit (10)
    for jump in (0.3, -0.3, 10.0, -10.0):
        for v in ("iAcc", "iAcc2", "iAcc3", "outK"):
            for x in (300.0, 1.0e11, NAN):
                s = rig("LibPid", {"OpMode": 1, "OpOut": 40.0, "OpSp": 50.0, "Pv": 60.0, "Kp": 2.0, "Ti": 1200.0, "Td": 10.0, "SpRate": 0.0, "Dir": True})
                s.cycle(20)
                s["D.OpMode"] = 2
                s.cycle(1)
                m, have = Plain(2.0, 1200.0, 10.0, 40.0, 10.0), {p for p, a, t, r in s.leaves()}
                s["D.Pv"] = 60.0 + jump
                for k in range(120):
                    if k == 3 and "D." + v in have:
                        s["D." + v] = x
                    s.cycle(1)
                    m.step(10.0 + jump)
                c.near("jump %g, 0.3 s later %s := %g: output beside the plain law" % (jump, v, x), s["D.Out"], m.out, 0.1)
    return c



# ---- A11 ---------------------------------------------------------------------------------------------------------------
def law_rig():
    c = Check()
    d = pathlib.Path(tempfile.mkdtemp())
    (d / "m.scl").write_text('ORGANIZATION_BLOCK "Main"\n{ S7_Optimized_Access := \'TRUE\' }\nBEGIN\n   "LawRig"();\nEND_ORGANIZATION_BLOCK\n')
    s = Sim([str(next(SRC.glob("*_LibFix.scl"))), str(next(SRC.glob("*_LibPid.scl"))), str(HERE / "src" / "21_rig_law.scl"), str(d / "m.scl")], 0.1)
    s["LawRig.Run"] = True
    s.run(660)
    g = lambda k: s["LawRig." + k]
    c.want("32 cases ran; jumps, bad samples, writes made", [g(k) for k in ("Done", "Case", "Jumps", "Samples", "Writes")] == [True, 32, 32, 32, 8], [g(k) for k in ("Done", "Case", "Jumps", "Samples", "Writes")])
    c.want("cases wrong after the jump", g("BadJump") == 0, "%d of 32, worst %.1f %%" % (g("BadJump"), g("WorstJump")))
    c.want("cases wrong after one bad sample", g("BadSample") == 0, "%d of 32, worst %.1f %%, case %d" % (g("BadSample"), g("WorstSample"), g("WorstCase")))
    return c


# ---- A13 ---------------------------------------------------------------------------------------------------------------
VOTE_BLIND = [("  #ok%d := ABS(#%s) <= 1.0E12;\n" % (i, x), "  #ok%d := TRUE;\n" % i) for i, x in ((1, "xIAcc"), (2, "xI2"), (3, "xI3"))]
GUARD_FIRST = [("  IF #ok2 AND (#xI2 = #xI3 OR (NOT #ok1 AND NOT #ok3)) THEN\n", """  IF NOT (ABS(#iAcc) <= 1.0E12 AND ABS(#xI2) <= 1.0E12 AND ABS(#xI3) <= 1.0E12 AND ABS(#Out) <= 1.0E12) THEN
    #xIAcc := REAL_TO_LREAL(#xOut);  #fxI := TRUE;
  ELSIF #ok2 AND (#xI2 = #xI3 OR (NOT #ok1 AND NOT #ok3)) THEN\n""")]


def vote_rig(patch=None, pairs=False):
    d = pathlib.Path(tempfile.mkdtemp())
    (d / "m.scl").write_text('ORGANIZATION_BLOCK "Main"\n{ S7_Optimized_Access := \'TRUE\' }\nBEGIN\n   "VoteRig"();\nEND_ORGANIZATION_BLOCK\n')
    pid = next(SRC.glob("*_LibPid.scl"))
    s = Sim([str(next(SRC.glob("*_LibFix.scl"))), str(pid), str(HERE / "src" / "22_rig_vote.scl"), str(d / "m.scl")], 0.1, patch={pid.name: patch} if patch else None)
    s["VoteRig.Pairs"], s["VoteRig.Run"] = pairs, True
    s.run(400 if pairs else 1080)
    return s


def vote():
    c = Check()
    s = vote_rig()
    g = lambda k: s["VoteRig." + k]
    c.want("75 cases ran, one write in each, 15 no number, 15 infinity", [g(k) for k in ("Done", "Case", "Writes", "NoNum", "Infin")] == [True, 75, 75, 15, 15], [g(k) for k in ("Done", "Case", "Writes", "NoNum", "Infin")])
    c.want("the output was at its limit at the write in 50 cases, free at the end in all 75", g("AtLimit") == 50 and g("Free") == 75, (g("AtLimit"), g("Free")))
    for k in range(75):
        c.near("write %s := %s, situation %d: %% off the twin" % (("iAcc", "iAcc2", "iAcc3", "Out", "outK")[k % 5], ("no number", "infinity", "1E13", "1E11", "0")[k // 5 % 5], k // 25), s["VoteRig.DevC[%d]" % k], 0.0, 0.5)
    s = vote_rig(pairs=True)
    c.want("two copies in one write: 27 cases ran, 9 no number, 9 infinity", [g(k) for k in ("Done", "Case", "Writes", "NoNum", "Infin", "AtLimit", "Free")] == [True, 27, 27, 9, 9, 18, 27], [g(k) for k in ("Done", "Case", "Writes", "NoNum", "Infin", "AtLimit", "Free")])
    for k in range(27):
        c.near("%s good, the other two := %s, situation %d: %% off the twin" % (("iAcc3", "iAcc2", "iAcc")[k % 3], ("no number", "infinity", "1E13")[k // 3 % 3], k // 9), s["VoteRig.DevC[%d]" % k], 0.0, 0.5)
    s = vote_rig(VOTE_BLIND, True)
    c.want("the rig finds a block that lets such copies vote, in all 27", s["VoteRig.BadCases"] == 27 and s["VoteRig.Worst"] > 50.0, (s["VoteRig.BadCases"], s["VoteRig.Worst"]))
    s = vote_rig(GUARD_FIRST)
    c.want("the rig finds a block whose number guard comes before the vote", s["VoteRig.Done"] and s["VoteRig.BadCases"] > 0 and s["VoteRig.Worst"] > 5.0, (s["VoteRig.BadCases"], s["VoteRig.Worst"]))
    if __name__ == "__main__" and "show" in sys.argv:
        print("guard first: %d cases wrong, worst %.1f %%" % (s["VoteRig.BadCases"], s["VoteRig.Worst"]))
    return c


# ---- A12 ---------------------------------------------------------------------------------------------------------------
def open_inputs():
    c = Check()
    s = Sim(SRC, dt=0.1)
    s.cycle(20)
    s["T01.SetLevel"], s["Demo.PlantRun"] = 50.0, True
    s.run(300)
    free = r"\.(Op[A-Z]\w*|AckIn|Sim|Supp)$|^(Tst\w+|Unit|Law\w+|Vote\w+|Start\w+|Ev\w+|Step\w+|RelRig)\."      # the operator's, the faceplate's; the test bench
    n, bad = s.stay(skip=free)
    c.want("demo plant: BOOL inputs that keep one write from outside, of %d" % n, n > 60 and not bad, bad[:20])
    s["P01.LocRem"] = False
    s.cycle(5)
    s["FCV01.OpMode"] = 1
    s.cycle(5)
    s["FCV01.OpPos"] = 0.0
    top = 0.0
    for _ in range(1800):
        s.cycle(10)
        top = max(top, s["T01.LevelPct"])
    c.near("P01.LocRem written 0, outlet shut: the pump stops at the high-high level, top %", top, 92.0, 1.0)
    return c


def wrong_switch():
    """the open switch of XV01 wrong: LIC01 beside a twin without it (it tracked on the switch, not on the command, before)"""
    c = Check()
    for secs, name in ((0.0001, "one call"), (1.5, "1.5 s")):
        a, b = Sim(SRC, dt=0.1), Sim(SRC, dt=0.1)
        for s in (a, b):
            s.cycle(20)
            s["T01.SetLevel"], s["Demo.PlantRun"] = 50.0, True
            s.run(1500)
        b["XV01_Rig.ZsoSecs"] = secs
        off, seen = 0.0, False
        for _ in range(3000):
            a.cycle(1)
            b.cycle(1)
            off, seen = max(off, abs(a["LIC01.Out"] - b["LIC01.Out"])), seen or not b["XV01.Opened"]
        c.want("%s: the valve module saw it" % name, seen)
        c.near("%s: LIC01.Out off the twin, %%" % name, off, 0.0, 1.0)
    return c


# ---- A15 ---------------------------------------------------------------------------------------------------------------
# kind of 23_rig_start.scl: (what, % of output off the twin that is right: plain law, LibPid, behind LibAnalog without filter, with FiltT 2 s), for a wrong value too high.
# 9.4 after a PAUSE: the filter goes on from the value it held while the process moved 5; 1.2 has the same 9.4 to 9.9 (checked offline against 1.2). After a FAULT it was 9.4 as well up to 1.3; CHANGED to 0 with 2.0.0, whose filter begins anew there. LibPid alone does not wait after a fault: -20 as in 1.2.
# After a fault, CHANGED with 2.0.0: the P action missed in it comes in with Ti / 10, here 10 s (up to 1.3 it never came, wanted 0, -20, -20 in the column LibPid and 0 behind LibAnalog).
# 10 s behind the start, missed Kp x 5 = 10 %: 10 x (1 - exp(-1)) = 6.32, behind BadDly after 9.5 s 6.13; the wrong first one 10 too high: -20 + 30 x 0.632 = -1.04, and with the value not moved -20 + 20 x 0.632 = -7.36.
START = [("Man to Auto, nothing wrong", 0, 0, 0, 0), ("Man to Auto, wrong in the call that starts", -20, 0, 0, 0), ("Man to Auto, wrong one call before", 0, 0, 0, 0),
         ("Man to Auto, wrong in both (limit of LibPid alone)", -20, -20, 0, 0), ("end of tracking, wrong in the call that starts", -20, 0, 0, 0), ("bad 2 s, value moved", 0, 6.32, 6.13, 6.13),
         ("bad 2 s, value moved, first good one wrong", -20, -1.04, 6.13, 6.13), ("last value before bad wrong", 20, 0, 0, 0), ("first call of a CPU start wrong", -20, 0, 0, 0),
         ("not called 5 s in Man, value moved", 0, 0, 0, 9.4), ("the same, first value after it wrong", -20, 0, 0, 9.4), ("not called 5 s in Auto, value moved", 0, 0, 0, 0),
         ("bad 2 s, set value + 1 in the second good call (price)", 0, 0, 2, 2), ("value moves 0.5 per s through the start (price)", 0, 0.1, 0.2, 1.5), ("wrong before and after bad", 0, -7.36, 0, 0),
         ("Sim switched off in the call that starts", 0, 0, 0, 0)]


def start_rig():
    c = Check()
    d = pathlib.Path(tempfile.mkdtemp())
    (d / "m.scl").write_text('ORGANIZATION_BLOCK "Main"\n{ S7_Optimized_Access := \'TRUE\' }\nBEGIN\n   "StartRig"();\nEND_ORGANIZATION_BLOCK\n')
    s = Sim([str(next(SRC.glob("*_%s.scl" % b))) for b in ("LibFix", "LibAnalog", "LibPid")] + [str(HERE / "src" / "23_rig_start.scl"), str(d / "m.scl")], 0.1)
    s["StartRig.Run"] = True
    s.run(1100)
    got = [s["StartRig." + k] for k in ("Done", "Case", "Wrongs", "Bads", "Pauses")]
    c.want("64 cases ran; calls with a wrong value, with a bad signal, left out", got == [True, 63, 44, 400, 680], got)
    for k, (what, pl, p1, a0, a2) in enumerate(START):
        for sg, n in ((1, "+"), (-1, "-")):
            i = 4 * k + (sg < 0)
            for o, j, w in (("OffP", i, pl), ("Off1", i, p1), ("Off2", i, a0), ("Off2", i + 2, a2)):
                c.near("%s, %s10, %s[%d]" % (what, n, o, j), s["StartRig.%s[%d]" % (o, j)], sg * w, 0.2)
    return c


def pauses():
    """LibPause: calls of very different length still let the controller begin; a pause shorter and longer than 1 s is one"""
    c = Check()
    for name, dts in (("1 ms and 250 ms in turn", (0.001, 0.25)), ("1 ms and 900 ms in turn", (0.001, 0.9)), ("ten of 5 ms, one of 150 ms", (0.005,) * 10 + (0.15,)), ("0.9 s", (0.9,)), ("1.5 s", (1.5,)), ("1 ms", (0.001,))):
        s = rig("LibPid", {"OpMode": 2, "Pv": 60.0, "Kp": 1.0, "Ti": 100.0, "SpRate": 0.0})
        t = n = 0
        while s["D.modeOld"] != 2 and n < 400:
            t, n = t + dts[n % len(dts)], n + 1
            s.lib.sim_cycle(dts[n % len(dts)], 1)
        c.want("%s: begins after at most 12 calls" % name, n <= 12, n)
    for gap, want in ((0.3, 0.0), (0.6, 5.0), (0.9, 5.0), (1.5, 5.0), (60.0, 5.0)):                # 0.3 s: too short to tell from a long call
        s = rig("LibPid", {"OpMode": 1, "OpOut": 40.0, "Pv": 50.0, "Kp": 1.0, "Ti": 1.0e6, "SpRate": 0.0})
        s.cycle(30)
        s["D.Pv"], s["D.OpMode"] = 55.0, 2
        s.lib.sim_cycle(gap, 1)
        s.cycle(5)
        c.near("not called for %g s, value moved by 5: Out" % gap, s["D.Out"], 45.0 - want, 0.01)
    for gap in (1.5, 60.0):                                                                       # the derivative part does not see the pause as one step
        s = rig("LibPid", {"OpMode": 1, "OpOut": 40.0, "Dir": False, "Pv": 50.0, "Kp": 1.0, "Ti": 1.0e6, "Td": 60.0, "SpRate": 0.0})
        s.cycle(30)
        s["D.OpMode"] = 2
        s.cycle(30)
        out = s["D.Out"]
        s["D.Pv"] = 45.0
        s.lib.sim_cycle(gap, 1)
        off = [abs(s["D.Out"] - out - 5.0)]
        for k in range(20):
            s.cycle(1)
            off.append(abs(s["D.Out"] - out - 5.0))
        c.near("in Auto with Td 60 s, not called for %g s, value moved by 5: off the P part" % gap, max(off), 0.0, 0.01)
    return c


def every():
    """A16: rig 25_rig_every.scl, the output in every call beside version 1.2; the limits of test P14 on the CPU, fixed before its first run"""
    c = Check()
    d = pathlib.Path(tempfile.mkdtemp())
    (d / "m.scl").write_text('ORGANIZATION_BLOCK "Main"\n{ S7_Optimized_Access := \'TRUE\' }\nBEGIN\n   "EveryRig"();\nEND_ORGANIZATION_BLOCK\n')
    s = Sim([str(next(SRC.glob("*_%s.scl" % b))) for b in ("LibFix", "LibAnalog", "LibPid")] + [str(HERE / "src" / f) for f in ("24_rig_lib12.scl", "25_rig_every.scl")] + [str(d / "m.scl")], 0.1)
    s["EveryRig.Run"] = True
    s.run(3000)
    got = [s["EveryRig." + k] for k in ("Done", "Case", "Wrongs", "Bads", "Seen")]
    c.want("88 cases ran; wrong readings, bad calls, calls compared", got == [True, 87, 56, 1344, 5808], got)
    for i in range(88):
        k, j = i // 8, i // 2 % 4
        n, sn, o, so = (s["EveryRig.%s[%d]" % (a, i)] for a in ("MaxN", "SumN", "MaxO", "SumO"))
        if k == 6:
            c.want("case %d, true step at Man to Auto: at most Kp x step" % i, n <= 10.5, n)
            continue
        if k in (2, 3, 4, 5, 9, 10) and j % 2:       # CHANGED with 2.0.0: after a fault the filter of 1.2 creeps from the old value and is no reference; at most Kp x the 5 that the value moved
            c.want("case %d (kind %d): filter begun anew, at most Kp x the movement beside the creeping 1.2" % (i, k), n <= 10.5, n)
            continue
        if k in (2, 3, 4, 5):                        # CHANGED with 2.0.0 (was: at most 0.5, and not worse than 1.2): the missed P action, Kp x 5 = 10 %, comes in with 10 s; the last call is 9.8 and 25.2 s behind the start
            c.near("case %d (kind %d): the missed P action and nothing else" % (i, k), n, 10.0 * (1.0 - math.exp(-(0.98 if j < 2 else 2.52))), 0.1)
            if k in (3, 5):
                c.want("case %d: the rig sees the wrong reading in 1.2" % i, o >= 15.0, o)
            continue
        c.want("case %d (kind %d): not worse than 1.2" % (i, k), n <= o + 0.5 and sn <= 1.05 * so + 5.0, (n, sn, o, so))
        c.want("case %d (kind %d): largest in any call" % (i, k), n <= (0.5 if k <= 7 else 10.5), n)
        if k in (1, 3, 5, 7, 8, 9, 10) and j % 2 == 0:
            c.want("case %d: the rig sees the wrong reading in 1.2" % i, o >= 15.0, o)
    return c


GROUPS = {**{"A5 write in the middle of the call, " + b: (midwrite, b) for b in STATES}, "A5 presses and entered values": (presses,), "A6 delays at 1 ms": (slow_time,),
          "A6 sums at 1 ms": (slow_sums,), "A7 1E11 into memory": (far_out,), "A8 start history and Sim": (starts,), "A8 gain below 0, start of the integral": (gain,),
          "A8 set values that cannot work": (parlim,), "A9 just outside the range": (just_out,), "A10 beside the plain law": (plain_law,), "A11 beside the plain law, inside the program": (law_rig,),
          "A13 one write into a copy of the integral, inside the program": (vote,),
          "A14 one wrong sample of a feedback": (wrong_switch,),
          "A15 the start of the PID, inside the program": (start_rig,), "A15 a block that is not called": (pauses,), "A16 the output in every call, beside version 1.2": (every,),
          "A12 inputs the plant does not use": (open_inputs,)}


def one(n):
    try:
        c = GROUPS[n][0](*GROUPS[n][1:])
        return c.n, c.bad
    except SclTrap as e:
        return 0, [("STOP", str(e))]


if __name__ == "__main__":
    pick = [n for n in GROUPS if not [a for a in sys.argv[1:] if a[0] == "A"] or any(n.startswith(a) for a in sys.argv[1:])]
    fail = 0
    with ProcessPoolExecutor(8) as ex:
        for n, (k, bad) in zip(pick, ex.map(one, pick)):
            print("%s %s: %d checks, %d wrong" % ("PASS" if not bad else "FAIL", n, k, len(bad)))
            for b in bad[:6]:
                print("      ", b)
            fail += bool(bad)
    sys.exit(1 if fail else 0)
