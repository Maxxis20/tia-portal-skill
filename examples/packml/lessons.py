"""Bottling line: what a client can write, in any place of the cycle, and what the program makes of it.
Runs on the offline simulator (scripts/sclsim.py of the skill), not on a CPU: this is no proof for the CPU.
  python3 lessons.py [L1 L2 ..] [--src folder] [--out folder]      exit code 0 when every test passes"""
import ctypes, json, math, pathlib, random, re, sys, time
from concurrent.futures import ProcessPoolExecutor

HERE = pathlib.Path(__file__).resolve().parent
for up in HERE.parents:
    for d in (up / "scripts", up / "skill" / "scripts"):
        if (d / "sclsim.py").exists():
            sys.path.insert(0, str(d))
from sclsim import Sim

M = ["FILLER", "CAPPER", "LABELLER", "PACKER"]
SRC = HERE / "src"


class Line:
    def __init__(self, src, mid=True):
        self.s, self.checks, self.notes = Sim(src, dt=0.1, midwrite=mid), [], {}
        self.run(2)
        self.s["Shift.OfsSec"] = 8 * 3600 - self.s["Shift.SecOfDay"]          # 08:00, no break near
        self.run(1)

    def run(self, sec):
        self.s.cycle(round(sec * 10))

    def until(self, f, sec):
        for k in range(round(sec * 10)):
            if f():
                return k / 10
            self.s.cycle(1)
        return None

    def st(self):
        return [self.s["%s.PT.Status.StateCurrent" % m] for m in M]

    def up(self):
        self.s["Line.OpStart"] = True
        t = self.until(lambda: self.st() == [6] * 4 and self.s["Line.SeqStep"] == 6, 900)
        self.run(20)
        return t

    def check(self, text, got, exp):
        self.checks.append({"check": text, "expected": exp, "got": got, "ok": got == exp})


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


def L0(src):
    """the line itself: start, ten minutes of production, run-out, stop; no bottle lost"""
    b = Line(src, False)
    b.s["Plant.AutoRepair"] = True                           # the model changes the label reel after 3000 labels
    b.check("the line comes up", b.up() is not None, True)
    b.run(600)
    b.check("ten minutes later every machine in Execute within 120 s", b.until(lambda: b.st() == [6] * 4, 120) is not None, True)
    b.check("bottles counted at the labeller", b.s["Line.Total"] > 1000, True)
    b.s["Line.OpRunOut"] = True
    b.check("run-out ends in Stopped", b.until(lambda: b.st() == [2] * 4, 1500) is not None, True)
    b.check("balance, ticks with it off", [b.s["Plant.Balance"], b.s["Plant.BalanceBad"]], [0, 0])
    b.notes = {k: b.s[k] for k in ("Line.Total", "Line.Good", "Plant.Packed", "Plant.Rejects", "Line.LineOee.OEE", "FILLER.Oee.A", "G.LogN")}
    return b


def sweep(src, part):
    b = Line(src)
    b.check("the line comes up", b.up() is not None, True)
    s = b.s

    def pin(n):                                              # a pin or an interface tag may keep what was written; records too
        if n.startswith(("G.", "Shift.Rec", "Products.")) or ".PT." in n:
            return True
        ty = s.pr.dbs[n.split(".")[0].upper()]["t"][1]
        for k in re.sub(r"\[[^\]]*\]", "", n).split(".")[1:]:
            f = next(f for m, f in s.pr.types[ty].f.items() if m.upper() == k.upper())
            if f["sec"] == "VAR_INPUT":
                return True
            ty = f["t"]
            while ty[0] == "a":
                ty = ty[2]
            ty = ty[1]
        return False

    own = tuple(m + "." for m in M) + ("Line.", "Plant.", "Unit", "G.Clock", "G.Prod", "Shift.")
    lv = [(n, a, t) for n, a, t, r in s.leaves() if t in ("REAL", "LREAL") and n.startswith(own) and not re.search(r"\.mem$|Shift\.Rec|Plant\..*\[[5-8]\]", n)]
    every = [(n, a, t) for n, a, t, r in s.leaves() if t in ("REAL", "LREAL")]
    shot, steps = Shot(s), s.cycle_write(None, 0, -1)
    s.cycle(3)
    none = {n for n, a, t in every if not math.isfinite(s.read(a, ("e", t), 0))}
    rnd, bad, writes = random.Random(part), {}, 0
    for n, a, t in lv[part::3]:
        for x in (math.nan, math.inf, 1e11, -1e11):
            for _ in range(8):
                shot.back()
                at = rnd.randrange(steps)
                s.cycle_write(n, x, at)
                s.cycle(3)
                writes += 1
                w = [o for o, c, u in every if o not in none and not ((o == n or "." in o and not o.startswith("G.") and ".PT." not in o) and pin(o)) and not math.isfinite(s.read(c, ("e", u), 0))]
                if any(q not in (6, 13, 5) for q in b.st()):
                    w.append("states %s" % b.st())
                if w:
                    bad.setdefault("%s := %g" % (n, x), [0, at, w[:3]])[0] += 1
    b.notes["wrong"] = ["%s: %d times, first at %d: %s" % (n, *v) for n, v in bad.items()]
    b.check("%d writes into %d values, %d statements in a cycle: wrong" % (writes, len(lv[part::3]), steps), b.notes["wrong"][:10], [])
    return b


def L1(src):
    """a write (no number, infinity, +-1E11) between two statements of the cycle, line running: three cycles later no other
    value is none and no machine has left Execute but by a Suspend"""
    return sweep(src, 0)


def L1b(src):
    """as L1, the second third of the values"""
    return sweep(src, 1)


def L1c(src):
    """as L1, the last third"""
    return sweep(src, 2)


def L2(src):
    """numbers far out of range in the memory of timers, sums, clock and tick: every machine still goes through its states"""
    b, bad = Line(src), []
    s = b.s
    shot = Shot(s)
    for n in ("Unit.acc", "Unit.Clock", "G.Clock", "FILLER.StateSec", "FILLER.TAct[3]", "FILLER.TAct[15]", "FILLER.Rate", "FILLER.SpdFactor", "Line.rdySec", "Line.cmdAge[1]", "Line.stopSec",
              "Line.estopSec", "Line.rstSec", "Plant.spdFb[1]", "Plant.carry[1]", "Plant.srcCarry", "Plant.BowlLvl", "Plant.ValvePos"):
        for x in (math.nan, 1e11, -1e11):
            shot.back()
            if n not in {q for q, *_ in s.leaves()}:
                bad.append("no variable " + n)
                break
            s["Line.OpStart"] = True
            s.cycle(1)
            t0 = s["G.Clock"]
            s[n] = x
            t = b.until(lambda: b.st() == [6] * 4 and s["Line.SeqStep"] == 6, 400)
            dc = s["G.Clock"] - t0
            if t is None or not math.isfinite(dc) or (n not in ("Unit.Clock", "G.Clock") and not 1 < dc < 450):
                bad.append("%s := %g: line %s, clock +%g s" % (n, x, "not up" if t is None else "up", dc))
    b.check("line up within 400 s; not so", bad, [])
    return b


def L3(src):
    """an index a client can write (hour of the OEE, line events, machine number): never outside its array"""
    b, bad = Line(src), []
    b.up()
    s = b.s
    shot, steps, rnd = Shot(s), s.cycle_write(None, 0, -1), random.Random(3)
    names = [(n, t) for n, a, t, r in s.leaves() if t in ("INT", "DINT") and (re.search(r"HrIdx|LogN$|\.NM$|\.Idx$|BufIn|BufOut|StartIdx|SinkBuf|\.Kind$|Band$|\.St$|StateCurrent$|UnitModeCurrent$|\.CntrlCmd$|\.nStored$|Prod\.Id$|OfsSec$|\.stCur$|\.ID$", n)) and ".Rec" not in n]
    for n, t in names:
        for x in (-1, 7, 9, 200, 32767, -32768) + ((65537, 2**31 - 1, -2**31) if t == "DINT" else ()):
            for _ in range(12):
                shot.back()
                at = rnd.randrange(steps)
                try:
                    s.cycle_write(n, x, at)
                    s.cycle(3)
                except Exception as e:
                    bad.append("%s := %d at %d: %s" % (n, x, at, str(e)[:90]))
                    break
    b.notes["wrong"] = bad
    b.check("%d indexes and numbers; the CPU would stop" % len(names), bad[:12], [])
    return b


def L4(src):
    """buttons and commands that land anywhere in the cycle: none is lost"""
    b, lost = Line(src), []
    b.up()
    s = b.s
    rnd, shot, steps = random.Random(4), Shot(s), s.cycle_write(None, 0, -1)

    def cmd(c):
        s["FILLER.PT.Command.CntrlCmd"] = c
    for what, before, pinname, ok in (
            ("line stop", None, "Line.OpStop", lambda: all(q in (7, 2) for q in b.st())),
            ("emergency stop", None, "Line.OpEstop", lambda: all(q in (8, 9) for q in b.st())),
            ("run-out", None, "Line.OpRunOut", lambda: s["Line.SeqStep"] == 7),
            ("line OEE reset", None, "Line.OpShiftReset", lambda: s["Line.LineOee.ShiftSec"] < 1),
            ("machine counts reset", None, "FILLER.OpShiftReset", lambda: s["FILLER.PT.Admin.ProdProcessedCount"] < 10),
            ("new reel", lambda: s.__setitem__("LABELLER.Labels", 100), "LABELLER.ReelReplaced", lambda: s["LABELLER.Labels"] > 2900),
            ("shift close", None, "Shift.OpClose", lambda: s["Shift.Closed"] == n0 + 1),
            ("machine hold", lambda: cmd(4), "FILLER.PT.Command.CmdChangeRequest", lambda: b.st()[0] in (10, 11)),
            ("state done", lambda: (s.__setitem__("FILLER.TstHoldDone", True), cmd(4), s.__setitem__("FILLER.PT.Command.CmdChangeRequest", True), b.run(5)), "FILLER.TstDone", lambda: b.st()[0] == 11)):
        shot.back()
        if before:
            before()
        one, k, n0 = Shot(s), 0, s["Shift.Closed"]
        for _ in range(400):
            one.back()
            at = rnd.randrange(steps)
            if s.cycle_write(pinname, True, at) <= at:
                continue
            s.cycle(3)
            k += not ok()
        if k:
            lost.append("%s: %d of 400" % (what, k))
    b.check("lost", lost, [])
    return b


def L5(src):
    """a shift of 8 h in planned downtime: the seconds of the stop reason are the seconds of the shift"""
    b = Line(src, False)
    b.s["Line.NoOrder"] = True
    b.run(1)
    for m in M:
        b.s[m + ".OpShiftReset"] = True
    b.s["Line.OpShiftReset"] = True
    b.run(1)
    for h in range(4):                                       # the clock is put back: no change of shift in between
        b.run(7100)
        b.s["Shift.OfsSec"] = b.s["Shift.OfsSec"] - 7100
    for o in ("FILLER.Oee", "Line.LineOee"):
        t, r = b.s[o + ".ShiftSec"], b.s[o + ".ReasonSec[12]"]
        b.notes[o] = [round(t, 1), round(r, 1)]
        b.check("%s: shift %.0f s, reason 31 %.0f s, within 2 s" % (o, t, r), t > 28000 and abs(t - r) <= 2, True)
    return b


def L6(src):
    """the number of the machine being started, chosen when a step starts and then written away: the line still comes up"""
    b = Line(src, False)
    s = b.s
    s["Line.OpStart"] = True
    for k in (4, 3, 2, 1):
        for step in (3, 4):
            ok = b.until(lambda: s["Line.SeqStep"] == step and s["Line.StartIdx"] == k, 300) is not None
            shot, bad = Shot(s), []
            for x in (0, 5, 9, -1, 32767):
                shot.back()
                s["Line.StartIdx"] = x
                if b.until(lambda: b.st() == [6] * 4 and s["Line.SeqStep"] == 6, 200) is None:
                    bad.append(x)
            shot.back()
            b.check("step %d, machine %d reached; written numbers after which the line is not up within 200 s" % (step, k), [ok, bad], [True, []])
    return b


def L7(src):
    """the reason of a suspend, set when the machine leaves Execute and then written away: it runs again by itself"""
    b = Line(src, False)
    s = b.s
    b.up()
    k = M.index("CAPPER")
    s["FILLER.PT.Command.CntrlCmd"], s["FILLER.PT.Command.CmdChangeRequest"] = 4, True             # the filler is held: the capper starves
    b.check("the capper is suspended, starved", b.until(lambda: s["CAPPER.SuspWhy"] == 1 and b.st()[k] == 5, 600) is not None, True)
    b.run(5)
    shot = Shot(s)
    for n, x in (("no write", None), ("CAPPER.SuspWhy", 0), ("CAPPER.SuspWhy", 77), ("CAPPER.PT.Admin.StopReason.ID", 0), ("CAPPER.PT.Admin.StopReason.ID", 77)):
        shot.back()
        if x is not None:
            s[n] = x
        b.run(1)
        s["FILLER.PT.Command.CntrlCmd"], s["FILLER.PT.Command.CmdChangeRequest"] = 5, True         # unhold
        b.check("%s %s: the capper runs again by itself" % (n, "" if x is None else ":= %d" % x), b.until(lambda: b.st()[k] == 6, 300) is not None, True)
    return b


def L8(src):
    """the product in use, loaded only at the start and in a changeover, written from outside (line running, between two statements): it comes back"""
    b = Line(src, True)
    s = b.s
    b.up()
    keep = [n for n, a, t, r in s.leaves() if re.fullmatch(r"G\.Prod\.\w+|UNIT\w*\.prod[AB]\.\w+", n, re.I)]
    good = {n: s[n] for n in keep}
    shot, steps, bad = Shot(s), s.cycle_write(None, 0, -1), {}
    for n in keep:
        for at in range(0, steps, max(1, steps // 40)):
            shot.back()
            s.cycle_write(n, 7 if n.endswith(("Id", "CaseSz")) else good[n] * 0.5 + 1.0, at)
            s.cycle(2)
            now = {k: s[k] for k in keep}
            if now != good:
                bad.setdefault(n, "before statement %d: %s" % (at, {k: v for k, v in now.items() if v != good[k]}))
    b.check("%d values written: wrong two cycles later" % len(keep), bad, {})
    shot.back()
    b.s["Line.OpStop"] = True
    b.run(60)
    b.s["Line.NextProd"], b.s["Line.OpChange"] = 2, True
    b.check("a changeover still loads the next product", b.until(lambda: s["G.Prod.Id"] == 2, 900) is not None, True)
    b.run(1)
    b.check("and it stays", [s["G.Prod.Id"], s["G.Prod.Rate"] != good["G.Prod.Rate"]], [2, True])
    return b


def L9(src):
    """every BOOL input of every drive, the filling valve and the bowl level written ONCE from outside in production and stopped: none keeps it (the operator's inputs aside); Local on a running drive, then STOP: it stops"""
    b = Line(src, False)
    b.s["Plant.AutoRepair"] = True
    b.up()
    n, bad = b.s.stay()
    b.check("in production: inputs that keep a write, of %d" % n, bad, [])
    m, num = b.s.stay(("REAL", "INT"))
    b.check("scaling and supervision times that keep a write", [x for x in num if re.search(r"\.(RawLo|RawHi|EuLo|EuHi|BadLo|BadHi|FbTime|FbLoss|TravTime)$", x)], [])
    b.notes = {"parameters a client can change for good": sorted({x.split(".")[1] for x in num})}
    for d in ("M_FILLER", "M_C0", "M_PACKER", "M_C3"):
        b.s[d + ".LocRem"] = False
    b.s["LT_FILL.Sim"] = True
    b.run(5)
    b.s["Line.OpStop"] = True
    b.run(120)
    b.check("STOP after Local at four drives: states, drives that still run", [b.st(), [d for d in ("M_FILLER", "M_C0", "M_PACKER", "M_C3") if b.s[d + ".Out"]], b.s["XV_FILL.Out"]], [[2] * 4, [], False])
    b.check("stopped: inputs that keep a write", b.s.stay()[1], [])
    return b


def L10(src):
    """5 written ONCE into LABELLER.TstRejRow at every place of one cycle, line running: the program copies the number to the
    model and back in every cycle; a write between the two copies is lost, any other one arrives. A lost one looks as in test 7 on the CPU
    (2026-12-30): no Hold, reason 0"""
    b = Line(src)
    b.s["Plant.AutoRepair"] = True
    b.check("the line comes up", b.up() is not None, True)
    s, tag = b.s, "LABELLER.TstRejRow"
    shot, steps, lost = Shot(s), s.cycle_write(None, 0, -1), []
    for at in range(steps):
        shot.back()
        r0 = s["Plant.RejM[3]"]
        s.cycle_write(tag, 5, at)
        s.cycle(1)
        if s[tag] == 0 and s["Plant.RejM[3]"] == r0:
            lost.append(at)

    def after(at):                                           # 60 s later: rejected, Holding or Held seen, reason
        shot.back()
        r0 = s["Plant.RejM[3]"]
        s.cycle_write(tag if at >= 0 else None, 5 if at >= 0 else 0, at)
        held = b.until(lambda: b.st()[2] in (10, 11), 60) is not None
        return [s["Plant.RejM[3]"] - r0, held, s["G.Mx[3].Reason"]]

    b.notes = {"statements in the cycle": steps, "places where the write is lost": len(lost), "first and last": [lost[0], lost[-1]] if lost else [],
               "share of the statements, %": round(100 * len(lost) / steps, 1)}
    b.check("there are places where the write is lost", len(lost) > 0, True)
    if lost:
        a, z, none = lost[0], lost[-1], after(-1)            # none: 60 s without any write (the line rejects a bottle by itself now and then)
        b.notes["60 s without a write: rejects, Hold, reason"] = none
        b.check("60 s without a write: Hold, reason", none[1:], [False, 0])
        b.check("they are one piece of the cycle, without a gap", len(lost) == z - a + 1, True)
        b.check("written at the first, middle and last of them, 60 s: rejects, Hold, reason as without a write", [after(x) for x in (a, (a + z) // 2, z)], [none] * 3)
        b.check("written just before and just after them: rejects, Hold, reason", [after(x) for x in (a - 1, z + 1)], [[5, True, 13]] * 2)
        shot.back()
        s.cycle_write(tag, 5, a)
        s.cycle(2)
        got = s[tag]
        s.cycle_write(tag, 5, 0)
        b.check("read back two cycles later: 0; written again, it arrives", [got, b.until(lambda: b.st()[2] in (10, 11), 60) is not None], [0, True])
    return b


TESTS = "L0 L1 L1b L1c L2 L3 L4 L5 L6 L7 L8 L9 L10".split()


def one(a):
    n, src = a
    t0 = time.time()
    try:
        b = globals()[n](src)
        c, notes = b.checks, b.notes
    except Exception as e:
        c, notes = [{"check": "runs to its end", "expected": "yes", "got": "%s: %s" % (type(e).__name__, e), "ok": False}], {}
    return {"test": n, "what": " ".join(globals()[n].__doc__.split()), "bench": "offline (sclsim.py), not a CPU; cycle 0.1 s",
            "pass": all(x["ok"] for x in c), "checks": c, "notes": notes, "wall_s": round(time.time() - t0, 1)}


def main():
    av, src, out = sys.argv[1:], SRC, HERE / "results" / "offline"
    for o in ("--src", "--out"):
        if o in av:
            i = av.index(o)
            v = pathlib.Path(av[i + 1])
            src, out = (v, out) if o == "--src" else (src, v)
            del av[i:i + 2]
    out.mkdir(parents=True, exist_ok=True)
    good, names = 0, av or TESTS
    with ProcessPoolExecutor(max_workers=4) as ex:
        for r in ex.map(one, [(n, str(src)) for n in names]):
            good += r["pass"]
            (out / (r["test"] + ".json")).write_text(json.dumps(r, indent=1) + "\n")
            print("%s %s  (%.1f s) %s" % (r["test"], "PASS" if r["pass"] else "FAIL", r["wall_s"], r["what"]))
            for x in r["checks"]:
                if not x["ok"]:
                    print("   BAD %(check)s: expected %(expected)s, got %(got)s" % x)
    print("%d of %d pass" % (good, len(names)))
    sys.exit(good != len(names))


if __name__ == "__main__":
    main()
