#!/usr/bin/env python3
"""Building schedule and pressure reset, each block ALONE: a client's write between two statements, and the normal behaviour.

    S1  a whole number written into every Int of the schedule before every statement of its call: no index leaves its table
        (on a CPU that is a STOP), and three calls later the outputs are those of a schedule nobody wrote to
    S2  the week table: normal, over midnight, holidays, override, against a second calculation in Python
    P1  no number, infinity, +-1E11 into every Real of the pressure reset before every statement: the set value stays a
        number inside P_Min..P_Max and still moves afterwards
    P2  the pressure reset: freeze, raise, hold, trim, limits
    H1  AHU01, a cold start: the choice "pre-heat", made once at the start, written away in each step of the start: the unit
        still pre-heats; a mild start is not turned into one with pre-heat. Its three ladder and STL blocks are not
        translated: the same conditions stand in for them here as SCL

    I1  the PI of the rooms and the PI of AHU01 beside the plain law without a limit on the integral: from tracking to Auto with an
        error, then one bad sample of the measurement; and 1E11, 300, no number written into the integral

    R1  one room, heating and cooling at 15 and 50 %, beside a plain PI controller: a temperature 3 to 15 K off but INSIDE the sensor
        range, for one call and held 2, 10 and 60 s: 1 % apart at most afterwards
    R2  heating to cooling and back, a sensor fault, a valve by hand, a restart: the wait for the other valve breaks none of it

    R3  one wrong temperature in the last call before the sensor is lost, in the first one after it, or in the call in which the valve
        goes from hand to automatic: 1 % apart at most from 5 s after, beside the same room without it

    python3 lessons.py [folder of the sources] [S1 ..]

OFFLINE (the skill's scripts/sclsim.py), not a CPU."""
import math, os, pathlib, re, sys, tempfile
from concurrent.futures import ProcessPoolExecutor
HERE = pathlib.Path(__file__).resolve().parent
for up in HERE.parents:
    for d in (up / "scripts", up / "skill" / "scripts"):
        if (d / "sclsim.py").exists():
            sys.path.insert(0, str(d))
from sclsim import Sim, SclTrap                                              # noqa: E402

SRC = pathlib.Path(next((a for a in sys.argv[1:] if os.path.isdir(a)), HERE / ("src" if (HERE / "src").is_dir() else "lib")))
DAY = 86400
OUT = ("InUse", "Auto_InUse", "Holiday", "Hol_Yday", "WDay", "Month", "Day", "Hour", "Minute", "NextSwitch")


def base():
    """AHU01's basic blocks: the rooms use its small functions"""
    return next(d / "10_base.scl" for d in (SRC, HERE / "ahu01" / "src", HERE.parent / "ahu01" / "src") if (d / "10_base.scl").exists())


def rig(block, mid=False, dt=0.1):
    d = pathlib.Path(tempfile.mkdtemp())
    (d / "rig.scl").write_text('DATA_BLOCK "D"\n{ S7_Optimized_Access := \'TRUE\' }\n"%s"\nBEGIN\nEND_DATA_BLOCK\n'
                               'ORGANIZATION_BLOCK "Main"\n{ S7_Optimized_Access := \'TRUE\' }\nBEGIN\n   "D"();\nEND_ORGANIZATION_BLOCK\n' % block)
    return Sim([str(SRC / "54_FB_Schedule.scl"), str(d / "rig.scl")], dt, midwrite=mid)


def week(s):
    s.cycle(1)                                                               # the block writes its own defaults first
    for i in range(1, 11):
        s["D.Hol[%d].M1" % i] = 0
    for i in range(1, 8):
        s["D.Week[%d].On" % i], s["D.Week[%d].OnMin" % i], s["D.Week[%d].OffMin" % i] = i != 7, 420, 1080
    s["D.Week[5].OnMin"], s["D.Week[5].OffMin"] = 1200, 120                  # Friday 20:00 to 02:00


def state(s):
    return {p: s[p] for p, a, t, r in s.leaves("D")}


def S1():
    s, bad, n = rig("FB_Schedule", True), {}, 0
    week(s)
    s.wall(11 * DAY + 3600)                                                  # after midnight: yesterday's entry counts too
    s.cycle(3)
    base = state(s)
    ref = [s["D." + o] for o in OUT]
    steps = s.cycle_write(None, 0, -1)
    ints = [p for p, a, t, r in s.leaves("D") if t == "INT"]
    for p in ints:
        for x in (0, -1, 8, 11, 32767, -32768):
            for at in range(steps):
                for q, v in base.items():
                    s[q] = v
                s.wall(11 * DAY + 3600)
                n += 1
                try:
                    s.cycle_write(p, x, at)
                    s[p] = base[p]                                           # the client puts an entered value right again
                    s.cycle(3)
                    if [s["D." + o] for o in OUT] != ref:
                        bad.setdefault("%s := %d" % (p, x), "outputs differ")
                except SclTrap as e:
                    bad.setdefault("%s := %d" % (p, x), "STOP at statement %d: %s" % (at, str(e)[:70]))
    return n, ["%s: %s" % b for b in bad.items()]


def S2():
    s, bad, n = rig("FB_Schedule"), [], 0
    week(s)
    s["D.Hol[3].M1"], s["D.Hol[3].D1"], s["D.Hol[3].M2"], s["D.Hol[3].D2"] = 1, 20, 1, 21
    tab = {i: (i != 7, 420, 1080) for i in range(1, 8)}
    tab[5] = (True, 1200, 120)
    for day in range(28, 56):                                                # the simulator's calendar: 28 days a month
        for mi in (0, 60, 119, 120, 419, 420, 700, 1079, 1080, 1199, 1200, 1439):
            for hol in (False, True):
                s["D.Hol[3].M1"] = 2 if hol else 0
                s["D.Hol[3].M2"] = 2
                s.wall(day * DAY + mi * 60 + 1)
                s.cycle(1)
                wd = (day + 1) % 7 or 7
                yd = wd - 1 or 7
                dom = day % 28 + 1
                h, hy = hol and dom in (20, 21), hol and dom in (21, 22)
                on, a, b = tab[wd]
                yon, ya, yb = tab[yd]
                early = yon and not hy and ya > yb and mi < yb
                want = on and not h and (a <= mi < b if a <= b else mi >= a) or early
                nxt = yb if early else -1 if h or not on else a if mi < a else b if mi < b else -1
                got = (s["D.InUse"], s["D.Auto_InUse"], s["D.WDay"], s["D.Holiday"], s["D.Hol_Yday"], s["D.NextSwitch"], s["D.Hour"] * 60 + s["D.Minute"])
                n += 1
                if got != (want, want, wd, h, hy, nxt, mi):
                    bad.append("day %d minute %d holiday %s: %s, wanted %s" % (day, mi, hol, got, (want, want, wd, h, hy, nxt, mi)))
    for o, w in ((1, True), (2, False)):
        s["D.Ovr"] = o
        s.cycle(1)
        n += 1
        if s["D.InUse"] != w:
            bad.append("override %d" % o)
    return n, bad


def P1():
    s, bad, n = rig("FB_PressReset", True, 1.0), {}, 0
    s["D.TS"], s["D.AHU_Run"], s["D.Damper_Max"] = 1.0, True, 95.0
    s.cycle(330)
    base = state(s)
    steps = s.cycle_write(None, 0, -1)
    for p in [p for p, a, t, r in s.leaves("D") if t in ("REAL", "LREAL")]:
        for x in (math.nan, math.inf, 1.0e11, -1.0e11):
            for at in range(steps):
                for q, v in base.items():
                    s[q] = v
                s.cycle_write(p, x, at)
                if p != "D.P_SP" and p[2:] in s_par:
                    s[p] = base[p]
                s.cycle(1)
                sp = s["D.P_SP"]
                s.cycle(460)                                                 # a new freeze and a period at most
                n += 1
                up = s["D.P_SP"]
                if not (math.isfinite(sp) and 50 <= up <= 150 and (up > 80 or x == -1.0e11 and p == "D.P_SP") and s["D.Steps"] > 0):
                    bad.setdefault("%s := %g" % (p, x), "statement %d: set value %g, later %g, steps %d" % (at, sp, up, s["D.Steps"]))
    return n, ["%s: %s" % b for b in bad.items()]


s_par = ("Damper_Max", "TS", "Band_Lo", "Band_Hi", "Period", "Respond", "Trim", "Freeze", "P_Min", "P_Max", "P_Start")


def P2():
    s, bad, n = rig("FB_PressReset", False, 1.0), [], 0
    s["D.TS"], s["D.AHU_Run"] = 1.0, True

    def want(what, sp, d, steps):
        nonlocal n
        n += 1
        got = (round(s["D.P_SP"], 3), s["D.Dir"], s["D.Steps"])
        if got != (sp, d, steps):
            bad.append("%s: %s, wanted %s" % (what, got, (sp, d, steps)))
    s["D.Damper_Max"] = 95.0
    s.cycle(415)
    want("frozen 300 s, no step before 120 s more", 80.0, 0, 0)
    s.cycle(10)
    want("raised", 84.0, 1, 1)
    s["D.Damper_Max"] = 80.0
    s.cycle(120)
    want("inside the band: held", 84.0, 0, 2)
    s["D.Damper_Max"] = 50.0
    s.cycle(120)
    want("trimmed", 82.0, -1, 3)
    s.cycle(120 * 30)
    want("lower limit", 50.0, -1, 33)
    s["D.Damper_Max"] = 95.0
    s.cycle(120 * 40)
    want("upper limit", 150.0, 1, 73)
    s["D.AHU_Run"] = False
    s.cycle(600)
    want("AHU off: held", 150.0, 1, 73)
    return n, bad


def I1():
    n, bad = 0, []
    for name, f, kp in (("FB_RoomPI", "48_room_lib.scl", 20.0), ("FB_PI", "10_base.scl", 2.0)):
        d = next(d for d in (SRC, HERE / "ahu01" / "src", HERE.parent / "ahu01" / "src") if (d / f).exists())
        t = (d / f).read_text(encoding="utf-8-sig")
        i = t.index('FUNCTION_BLOCK "%s"' % name)
        d = pathlib.Path(tempfile.mkdtemp())
        fun = "".join(re.findall(r'FUNCTION "FC_(?:Mid|GoodRow)".*?END_FUNCTION\n', base().read_text(encoding="utf-8-sig"), re.S))
        (d / "rig.scl").write_text(fun + t[i:t.index("END_FUNCTION_BLOCK", i) + 18] + '\nDATA_BLOCK "D"\n{ S7_Optimized_Access := \'TRUE\' }\n"%s"\nBEGIN\nEND_DATA_BLOCK\n'
                                   'ORGANIZATION_BLOCK "Main"\n{ S7_Optimized_Access := \'TRUE\' }\nBEGIN\n   "D"();\nEND_ORGANIZATION_BLOCK\n' % name)
        for rev in (False, True):
            for e0 in (90.0 / kp, 10.0 / kp, -10.0 / kp, -90.0 / kp):
                for what, x in (("sample", 120.0 / kp), ("sample", -120.0 / kp), ("integ", 1.0e11), ("integ", 300.0), ("integ", math.nan)):
                    s = Sim([str(d / "rig.scl")], 0.1)
                    pv = lambda e: 50.0 + e if rev else 50.0 - e
                    for k, v in {"SP": 50.0, "PV": pv(e0), "KP": kp, "TI": 600.0, "TS": 0.1, "TRK": 50.0, "ACT": False, "REV": rev}.items():
                        s["D." + k] = v
                    s.cycle(5)
                    s["D.ACT"] = True
                    s.cycle(20)
                    out, integ = s["D.OUTV"], s["D.OUTV"] - kp * e0          # the plain law goes on from here
                    if what == "integ":
                        s["D.integ"] = x
                    for e in [e0 + (x if what == "sample" else 0.0)] + [e0] * 50:
                        s["D.PV"] = pv(e)
                        s.cycle(1)
                        if not (kp * e + integ >= 100 and e > 0 or kp * e + integ <= 0 and e < 0):
                            integ += kp * 0.1 / 600.0 * e
                        out = min(100.0, max(0.0, kp * e + integ))
                    n += 1
                    if not abs(s["D.OUTV"] - out) <= 0.1:
                        bad.append("%s error %g, %s %g: output %.4g, plain law %.4g" % (name, e0, what, x, s["D.OUTV"], out))
    return n, bad


ROOM = '''
DATA_BLOCK "R"
{ S7_Optimized_Access := 'TRUE' }
"FB_Room"
BEGIN
END_DATA_BLOCK
DATA_BLOCK "S1"
{ S7_Optimized_Access := 'TRUE' }
"FB_RoomSim"
BEGIN
END_DATA_BLOCK
DATA_BLOCK "S2"
{ S7_Optimized_Access := 'TRUE' }
"FB_RoomSim"
BEGIN
END_DATA_BLOCK
DATA_BLOCK "X"
{ S7_Optimized_Access := 'TRUE' }
  VAR
    OT : Real := 0.0; Add : Real; Tsup : Real := 19.0; H2 : Real; C2 : Real; T2 : Real; iH : LReal; iC : LReal; p : LReal; o : LReal; d : LReal; On : Bool; Gain : Real; Heat : Bool := TRUE;
  END_VAR
BEGIN
END_DATA_BLOCK
ORGANIZATION_BLOCK "Main"
{ S7_Optimized_Access := 'TRUE' }
BEGIN
  "S1"(OT := "X".OT, T_Sup := "X".Tsup, CO2_Out := 420.0, RH_Base := 30.0, P_Duct := 80.0, VAV_SP := "R".VAV_SP, HV := "R".HV, CV := "R".CV, Q_Max := 100.0, TS := 0.1, Gain_W := "X".Gain);
  "S2"(OT := "X".OT, T_Sup := "X".Tsup, CO2_Out := 420.0, RH_Base := 30.0, P_Duct := 80.0, VAV_SP := "R".VAV_SP, HV := "X".H2, CV := "X".C2, Q_Max := 100.0, TS := 0.1, Gain_W := "X".Gain);
  "R"(T := "S1".T + "X".Add, RH := "S1".RH, CO2 := 500.0, Flow := "S1".Flow, Damper := 50.0, T_Sup := "X".Tsup, P_Duct := 80.0, AHU_Run := TRUE, Sched := TRUE, TS := 0.1);
  "X".T2 := "S2".T + "X".Add;
  IF "X".Heat THEN "X".d := "R".SP_H - "X".T2; ELSE "X".d := "X".T2 - "R".SP_C; END_IF;
  "X".p := 20.0 * "X".d;
  IF NOT "X".On THEN
    IF "X".Heat THEN "X".iH := "R".HV - "X".p; ELSE "X".iH := "R".CV - "X".p; END_IF;
  END_IF;
  "X".o := "X".p + "X".iH;
  IF NOT (("X".o >= 100.0 AND "X".d > 0.0) OR ("X".o <= 0.0 AND "X".d < 0.0)) THEN "X".iH := "X".iH + "X".p * 0.1 / 300.0; "X".o := "X".p + "X".iH; END_IF;
  "X".o := LIMIT(MN := 0.0, IN := "X".o, MX := 100.0);
  IF "X".Heat THEN "X".H2 := LREAL_TO_REAL("X".o); "X".C2 := 0.0; ELSE "X".C2 := LREAL_TO_REAL("X".o); "X".H2 := 0.0; END_IF;
END_ORGANIZATION_BLOCK
'''


def room(heat, load):
    """a room settled in one stage, beside it a plain PI (the same law, never tracked) on a second copy of the room model"""
    d = pathlib.Path(tempfile.mkdtemp())
    (d / "rig.scl").write_text(ROOM)
    s = Sim([str(base())] + [str(SRC / f) for f in ("48_room_lib.scl", "50_FB_Room.scl", "52_FB_RoomSim.scl")] + [str(d / "rig.scl")], 0.1)
    s["R.Mode_Ovr"], s["R.Ovr_Time"], s["X.Heat"] = 1, 0.0, heat
    if heat:
        s["X.OT"] = {15: 18.0, 50: 7.6}[load]
    else:
        s["X.OT"], s["X.Tsup"], s["X.Gain"] = 22.0, 20.0, {15: 600.0, 50: 1250.0}[load]
    s.run(8000)
    s["X.On"] = True
    for k in ("t_acc", "hv_acc", "cv_acc", "q_acc", "simT"):
        s["S2." + k] = s["S1." + k]
    return s


def R1():
    """a wrong temperature inside the sensor range, for one call and held"""
    n, bad = 0, []
    for heat in (True, False):
        for load in (15, 50):
            s0 = room(heat, load)
            v, w = ("R.HV", "X.H2") if heat else ("R.CV", "X.C2")
            if not abs(s0[v] - load) < 6:
                bad.append("the stage is not at %d %%: %.1f" % (load, s0[v]))
            for add in (3.0, 10.0, 15.0, -10.0):
                for hold in (0.1, 2.0, 10.0, 60.0):
                    s = room(heat, load)
                    s["X.Add"] = add if heat else -add
                    s.run(hold)
                    s["X.Add"], worst = 0.0, 0.0
                    for _ in range(600):
                        s.run(1)
                        worst = max(worst, abs(s[v] - s[w]))
                    n += 1
                    if worst > 1.0:
                        bad.append("%s %d %%, %+g K for %g s: %.0f %% from the plain law" % ("heating" if heat else "cooling", load, add if heat else -add, hold, worst))
    return n, bad


def R2():
    """what the wait for the other valve must not break"""
    n, bad = 0, []

    def ok(what, x):
        nonlocal n
        n += 1
        if not x:
            bad.append(what)
    s = room(True, 50)                                                       # a real change: heating, 4 kW of heat, cooling, and back
    s["X.Gain"] = 4000.0
    shut = opened = both = None
    for k in range(3600):
        s.run(1)
        both = both or (s["R.HV"] > 0.5 and s["R.CV"] > 0.5)
        shut = k if s["R.HV"] > 0.5 else shut
        opened = k if opened is None and s["R.CV"] > 0.5 else opened
    ok("cooling took over", opened is not None and opened >= shut + 119 and s["R.CV"] > 20)
    s["X.Gain"] = 0.0
    s.run(5400)
    ok("heating is back", s["R.HV"] > 20 and s["R.CV"] <= 0.5)
    ok("never both open", not both and not s["R.Both_Open"])
    s = room(False, 50)                                                      # a sensor fault in cooling: safe positions, then back
    s["X.Add"] = 100.0
    s.run(10)
    ok("fault: heating at its safe position, cooling shut", s["R.HV"] == s["R.HV_FaultPos"] and s["R.CV"] == 0.0)
    s["X.Add"] = 0.0
    s.run(1)
    ok("after the fault: heating shut within 1 s", s["R.HV"] <= 0.5)
    s.run(89)
    ok("... cooling opens again without the wait for the other valve", s["R.CV"] > 0.5)
    s.run(811)
    ok("... and cooling at work", s["R.CV"] > 20)
    s = room(True, 50)                                                       # cooling valve by hand, then automatic again
    s["R.CV_Man"] = 40.0
    s.run(30)
    ok("cooling by hand holds heating shut", s["R.HV"] <= 0.5 and s["R.CV"] == 40.0)
    s["R.CV_Man"] = -1.0
    s.run(1)
    ok("automatic again: the cooling valve shuts at once", s["R.CV"] <= 0.5)
    s.run(60)
    ok("automatic again: heating opens without a wait", s["R.HV"] > 0.5)
    s = room(False, 50)
    s["R.HV_Man"] = 40.0
    s.run(30)
    s["R.HV_Man"] = -1.0
    s.run(1)
    ok("heating by hand in a warm room, automatic again: shut at once", s["R.HV"] <= 0.5)
    s.run(60)
    ok("... and cooling opens without a wait", s["R.CV"] > 0.5)
    s = room(True, 50)
    s.restart()
    s["R.Mode_Ovr"], s["X.OT"], s["S1.started"], s["S1.t_acc"] = 1, 7.6, True, 18.0
    s.run(30)
    ok("after a restart: heating opens without a wait", s["R.HV"] > 0.5)
    return n, bad


def R3():
    """one wrong temperature at the moment in which the loop begins or its value is held: beside the same room without it, signed"""
    n, bad = 0, []
    for heat in (True, False):
        g, v = (1.0, "R.HV") if heat else (-1.0, "R.CV")
        for what, out, man, at in (("last value before 2 s without the sensor", 20, False, -1), ("last value before 20 s without it", 200, False, -1), ("first good value after 20 s without it", 200, False, 0),
                                   ("last one before and first one after", 200, False, None), ("valve by hand to automatic, that call", 0, True, 0)):
            for x in (10.0, -10.0):
                U = []
                for wrong in (0.0, x):
                    s = room(heat, 50)
                    if man:
                        s[v + "_Man"] = 50.0
                        s.cycle(20)
                    for k in range(-1, out + 1):                                 # -1: last call before, 0 .. out - 1 without the sensor, out: first call after
                        w = (k == -1 and at in (-1, None)) or (k == out and at in (0, None))
                        s["X.Add"] = 100.0 if 0 <= k < out else g * wrong if w else 0.0
                        if man and k == out:
                            s[v + "_Man"] = -1.0
                        s.cycle(1)
                    s["X.Add"], u = 0.0, []
                    for _ in range(300):
                        s.run(1)
                        u.append(s[v])
                    U.append(u)
                d = [b - a for a, b in zip(*U)][5:]
                n += 1
                if not (min(d) >= -1.0 and max(d) <= 1.0):
                    bad.append("%s, %s, %+g K: valve %+.1f .. %+.1f %% beside the right one, from 5 s after" % ("heating" if heat else "cooling", what, g * x, min(d), max(d)))
    return n, bad


def stand_ins(src):
    def pins(name, sec):
        return re.search(sec + r"\s*\n(.*?)END_VAR", (src / name).read_text(encoding="utf-8-sig"), re.S).group(1)

    def fb(name, i, o, v, body):
        return 'FUNCTION_BLOCK "%s"\n{ S7_Optimized_Access := \'TRUE\' }\nVAR_INPUT\n%s\nEND_VAR\nVAR_OUTPUT\n%s\nEND_VAR\n%sBEGIN\n%s\nEND_FUNCTION_BLOCK\n' % (
            name, i, o, "VAR\n%s\nEND_VAR\n" % v if v else "", body)
    lim, pro = "14_FB_Limits.s7dcl", "16_FB_Protect.s7dcl"
    cond = {"FRZ": "#TE1 <= #FREEZE_SP AND NOT #BAD_TE1 OR #RUN AND #TE2 <= #FREEZE_SP AND NOT #BAD_TE2", "FIRE": "NOT #FA01", "STOP": "NOT #SB01", "P1": "#P1_FAULT",
            "HNP": "#HN_PRES", "HNT": "#HN_TEMP", "SFIRE": "#TE2 >= #FIRE_T_SUP", "EFIRE": "#TE7 >= #FIRE_T_EXT"}
    body = "".join("#C_%s := %s;\n#%s_L := #C_%s OR #%s_L AND NOT #RESET;\n" % (k, c, k, k, k) for k, c in cond.items())
    return (fb("FB_FilterGuard", "PDE : Real; FANSPD : Real; ACTIVE : Bool;", "LIM : Real; DIRTY : Bool;", "", "#LIM := 10.0 + 1.4 * #FANSPD;\n#DIRTY := #PDE > #LIM AND #ACTIVE;")
            + fb("FB_Limits", pins(lim, "VAR_INPUT"), pins(lim, "VAR_OUTPUT"), "", "#TE1_LOW := #TE1 <= #FREEZE_SP;")
            + fb("FB_Protect", pins(pro, "VAR_INPUT"), pins(pro, "VAR_OUTPUT"), "", body
                 + "#TRIP := " + " OR ".join("#%s_L" % k for k in cond) + ";\n#FREEZE_GRP := #FRZ_L OR #P1_L;"))


def H1():
    src = next(d for d in (SRC, HERE / "ahu01" / "src", HERE.parent / "ahu01" / "src") if (d / "40_ahu.scl").exists())
    d = pathlib.Path(tempfile.mkdtemp())
    (d / "05_stand_ins.scl").write_text(stand_ins(src))
    t = (src / "40_ahu.scl").read_text(encoding="utf-8-sig").replace('"FC_AhuMqtt"();', "").replace("RD_SYS_T(#tNow)", "RD_SYS_T(OUT => #tNow)")
    if "ORGANIZATION_BLOCK" not in t:
        t += 'ORGANIZATION_BLOCK "Main"\n{ S7_Optimized_Access := \'TRUE\' }\nBEGIN\n  "AHU"();\nEND_ORGANIZATION_BLOCK\n'
    (d / "40_ahu.scl").write_text(t)
    files = [str(d / "05_stand_ins.scl")] + [str(src / f) for f in ("10_base.scl", "20_plant.scl", "30_Seq_AHU.graph")] + [str(d / "40_ahu.scl")]
    bad, n = [], 0
    for tout, cold in ((-10.0, True), (15.0, False)):
        for step in (0, 1, 2, 3, 4) + ((5,) if cold else ()):                # 0: nothing written
            s = Sim(files, 0.1)
            s["AHU.TOUT"], s["AHU.FF"], s["AHU.AOM"] = tout, 20.0, 0
            s.run(60)
            s["AHU.AOM"] = 1
            seen, wrote, ran = False, step == 0, False
            for k in range(9000):
                s.cycle(1)
                st = s["AHU.SQ_STEP"]
                if st == step and not wrote:
                    s.cycle(1)                                               # the choice of the start step is made
                    s["AHU.PH_NEED"], wrote = not cold, True
                    s.cycle(3)                                               # the unit computes every 100 ms, not in every call
                    if s["AHU.PH_NEED"] != cold or s["AHU.PREHEAT"] != cold:
                        bad.append("outdoor %g, step %d: PH_NEED stays %s" % (tout, step, s["AHU.PH_NEED"]))
                seen = seen or st == 5
                ran = ran or st == 6
                if ran:
                    break
            n += 1
            if not (ran and wrote and seen == cold):
                bad.append("outdoor %g, written in step %d: written %s, pre-heat step seen %s, running %s" % (tout, step, wrote, seen, ran))
    return n, bad


def one(t):
    try:
        return (t, *globals()[t]())
    except SclTrap as e:
        return t, 0, ["STOP: %s" % e]


if __name__ == "__main__":
    every = ("S1", "S2", "P1", "P2", "I1", "R1", "R2", "R3", "H1")
    pick = [a for a in sys.argv[1:] if a in every] or every
    fail = 0
    with ProcessPoolExecutor(min(4, len(pick))) as ex:
        for t, n, bad in ex.map(one, pick):
            print("%s %s: %d checks, wrong: %d" % ("PASS" if not bad else "FAIL", t, n, len(bad)))
            for b in bad[:6]:
                print("      ", b)
            fail += bool(bad)
    print("OFFLINE, no CPU")
    sys.exit(bool(fail))
