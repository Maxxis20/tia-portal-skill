#!/usr/bin/env python3
"""AHU01, offline: values a client, a broken sensor or a typing error can leave behind.

    A1  every number in the memory of the unit and its modules (plant model apart) written ONCE to no number, infinity, -1E9 and
        1E9 while the unit runs: 40 min later it runs as before, with TE2, the pressures and the outputs as in a run nobody touched
    A2  a set value that is no number, or absurd: the freeze and fire limits stay inside their range, no output is no number
    A3  the coil water or the supply air sensor out of range, or no number, for one step and 2 s: nothing happens (beside a twin);
        20 s: no freeze latch, the unit stops in order, pump on and heating valve open while the coil water is not measured;
        one step inside the range below the limit: the freeze latch at once
    A4  Reset pressed at any place of a call is never lost

    A5  one supply air temperature 8 K off in the call in which the controller of the heating valve begins or in the one before it, or in the
        last call before the sensor is lost for 3 s: valve within 1 % of a twin without it from 0.5 s after, air within 0.2 K

    A6  a CPU start at 8.5 to 12 degC outdoors, the outdoor sensor reading 0 or -30 for 1 to 20 steps: pre-heat only below PH_ST

    A7  one client's write into each of the 12 manual pins (speed, position, command), before EVERY statement of one call that works: in Auto and in
        Manual none is lost. In a call that puts a number out of limits back, one place is left, between the caller's comparison and its write; in
        the call in which Auto turns to Manual the running state is taken over, on purpose, and most writes before that are lost (printed only)

    python3 lessons.py [folder of the sources] [A1 ..]

OFFLINE (scripts/sclsim.py of the skill), not a CPU; SCL stand-ins for the ladder, FBD and STL blocks."""
import ctypes, importlib.util, math, os, pathlib, sys, tempfile
from concurrent.futures import ProcessPoolExecutor
HERE = pathlib.Path(__file__).resolve().parent
SRC = pathlib.Path(next((a for a in sys.argv[1:] if os.path.isdir(a)), HERE / "src"))
spec = importlib.util.spec_from_file_location("floor", HERE.parent / "confroom" / "lessons.py")
floor = importlib.util.module_from_spec(spec); spec.loader.exec_module(floor)
NAN, INF = float("nan"), float("inf")
SHOW = ("TE2", "PE1", "PE2", "SF_SPD", "EF_SPD", "RO_SPD", "TV1_POS", "TV2_POS")
# what the operator or the test sets, and the model: not memory of the unit
SETV = set("""SP_PE1 SP_PE2 SP_PE1_EXT RESET_MIN RESET_MAX FAN_KP FAN_TI FAN_MIN FAN_MAX ET_X1 SP_Y1 ET_X2 SP_Y2 ST_FAULT_SP HRU_KP HRU_TI HC_KP
HC_TI COOL_KP COOL_TI T_DZ NZ STAGE_UP STAGE_DN COOL_REC_H PH_ST PH_VALVE HRU_HOLD_S FROST_LIM COIL_ST COIL_KP COIL_TI FREEZE_SP FIRE_T_SUP
FIRE_T_EXT P1_START_OT P1_STOP_OT P1_START_TE1 P1_STOP_TE1 P1_OFF_DELAY RUNON_S TOUT DT_LOAD FF FILT_DLY DEV_DLY SF_MSPD EF_MSPD RO_MSPD P1_MSPD
TV1_MPOS TV2_MPOS""".split())


def unit(tout=0.0, mid=False):
    d = pathlib.Path(tempfile.mkdtemp())
    (d / "05_stand_ins.scl").write_text(floor.stand_ins(SRC))
    t = (SRC / "40_ahu.scl").read_text(encoding="utf-8-sig").replace('"FC_AhuMqtt"();', "").replace("RD_SYS_T(#tNow)", "RD_SYS_T(OUT => #tNow)")
    (d / "40_ahu.scl").write_text(t)
    s = floor.Sim([str(d / "05_stand_ins.scl")] + [str(SRC / f) for f in ("10_base.scl", "20_plant.scl", "30_Seq_AHU.graph")] + [str(d / "40_ahu.scl")], 0.1, midwrite=mid)
    s["AHU.TOUT"], s["AHU.FF"], s["AHU.SEASON_SEL"], s["AHU.AOM"] = tout, 20.0, 1, 1
    s.run(1800)
    return s


def memory(s):
    return [(p, t) for p, a, t, r in s.leaves("AHU") if t in ("REAL", "LREAL") and ".fbPlant." not in p and p.split(".")[1].split("[")[0] not in SETV]


def part(k):
    s = unit()
    assert s["AHU.SQ_STEP"] == 6, "the unit does not run: step %s" % s["AHU.SQ_STEP"]
    snap = [(p, s[p]) for p, a, t, r in s.leaves() if t != "STRING"]
    t0, todo, bad, n = s.now, memory(s)[k::8], [], 0

    def back():
        for p, v in snap:
            s[p] = v
        s.lib.sim_now()[0] = t0
    s.run(2400)
    right = {p: s["AHU." + p] for p in SHOW}
    for p, t in todo:
        for x in (NAN, INF, -1e9, 1e9):
            back(); s[p] = x; n += 1
            s.run(2400)
            off = [q for q in SHOW if not abs(s["AHU." + q] - right[q]) <= (2.0 if q in ("TE2",) else 6.0)]
            if off or s["AHU.SQ_STEP"] != 6 or s["AHU.N_A"] or s["AHU.N_B"]:
                bad.append("%s := %g: step %d, class A %d, B %d, %s" % (p, x, s["AHU.SQ_STEP"], s["AHU.N_A"], s["AHU.N_B"], ", ".join("%s %.4g for %.4g" % (q, s["AHU." + q], right[q]) for q in off)))
    return n, bad


def A2():
    s, bad, n = unit(), [], 0
    lim = {"FREEZE_SP": ("FREEZE_SP", 3, 12), "FIRE_T_SUP": ("FIRE_T_SUP", 10, 90), "FIRE_T_EXT": ("FIRE_T_EXT", 10, 90)}
    snap, t0 = [(p, s[p]) for p, a, t, r in s.leaves() if t != "STRING"], s.now
    for v in sorted(SETV - {"TOUT", "DT_LOAD", "FF"}):
        for x in (NAN, -1e9, 1e9):
            for p, y in snap:
                s[p] = y
            s.lib.sim_now()[0] = t0
            s["AHU." + v] = x; s.run(5); n += 1
            for q in SHOW[3:]:
                if not 0 <= s["AHU." + q] <= 100:
                    bad.append("%s := %g: %s %g" % (v, x, q, s["AHU." + q]))
            if v in lim and not lim[v][1] <= s["AHU.fbProt." + v] <= lim[v][2]:
                bad.append("%s := %g: the protection works with %g" % (v, x, s["AHU.fbProt." + v]))
    return n, bad


def A3():
    bad, n = [], 0
    for te in ("TE1", "TE2"):
        for val in (200.0, NAN):
            for secs in (0.0001, 2.0, 20.0):                                 # one step, 2 s, longer than SENS_DLY (5 s)
                a, b = unit(-5.0), unit(-5.0)
                b["AHU.fbPlant.SBAD_VAL"], b["AHU.fbPlant.SBAD_" + te] = val, secs
                off, seen, pump, frz = 0.0, False, True, False
                for k in range(int(max(secs, 1) * 10) + 20):
                    a.cycle(1); b.cycle(1)
                    off = max([off] + [abs(a["AHU." + q] - b["AHU." + q]) for q in SHOW[1:]])
                    frz = frz or b["AHU.FRZ_L"] or b["AHU.TRIP"]
                    if b["AHU.BAD_" + te]:
                        seen = True
                        if te == "TE1" and k * 0.1 > 10:
                            pump = pump and b["AHU.P1_CMD"] and b["AHU.TV1_POS"] > 99.0
                b.run(120)
                w = "%s reads %g for %g s" % (te, val, secs)
                if secs < 5:
                    ok = not frz and not b["AHU.SENS_L"] and b["AHU.SQ_STEP"] == 6 and off < 1.0
                    bad += [] if ok else ["%s: latch %s, step %d, outputs %.3g off the twin" % (w, frz, b["AHU.SQ_STEP"], off)]
                else:
                    ok = not frz and seen and pump and b["AHU.SENS_L"] and b["AHU.AL20"] and b["AHU.SQ_STEP"] == 0
                    bad += [] if ok else ["%s: freeze latch or trip %s, fault %s, pump on and valve open %s, step %d" % (w, frz, seen, pump, b["AHU.SQ_STEP"])]
                    b["AHU.RESET_CMD"] = True; b.run(1800); n += 1
                    if b["AHU.SQ_STEP"] != 6 or b["AHU.AL20"]:
                        bad.append(w + ": not running again after the Reset")
                n += 1
        s = unit(-5.0)                                                       # inside the range and below the limit: frost, at once
        s["AHU.fbPlant.SBAD_VAL"], s["AHU.fbPlant.SBAD_" + te] = 3.0, 0.0001
        s.cycle(3); n += 1
        if not (s["AHU.FRZ_L"] and s["AHU.TRIP"]):
            bad.append("%s reads 3 degC for one step: no freeze latch" % te)
    return n, bad


def A4():
    s, bad = unit(mid=True), []
    steps = max(s.cycle_write(None, 0, -1) for k in range(5))                # a call in which 100 ms are not over yet is short
    for k in range(steps):
        s["AHU.SQ_ALARM"], s["AHU.RESET_CMD"] = False, False
        s.cycle(2); s["AHU.AL_STEP"] = 3
        while s.cycle_write("AHU.RESET_CMD", True, k) <= k:                  # 100 ms not over in this call: it ended before this place, nothing was written
            pass
        s.cycle(3)
        if s["AHU.AL_STEP"] != 0:
            bad.append("Reset at place %d of %d is lost" % (k, steps))
    return steps, bad


def A5():
    """one wrong supply air temperature when the controller of the heating valve begins, or in the last call before the sensor is lost: beside a twin, signed"""
    n, bad = 0, []
    for what in ("valve from hand to automatic, wrong in that call", "valve from hand to automatic, wrong in the call before", "last value before 3 s out of range wrong"):
        for x in (8.0, -8.0):
            a, b = unit(-15.0), unit(-15.0)
            assert a["AHU.HC_ACT"] and 5.0 < a["AHU.TV1_POS"] < 95.0, "the heating valve does not control: %s" % a["AHU.TV1_POS"]
            for s, w in ((a, 0.0), (b, x)):
                s["AHU.fbPlant.SBAD_VAL"] = s["AHU.TE2"] + w
                if "hand" in what:
                    s["AHU.TV1_MPOS"], s["AHU.TV1_MODE"] = s["AHU.TV1_POS"], 1
                    s.cycle(50)                                           # the unit works in every second cycle: 2 = one step
                    s["AHU.fbPlant.SBAD_VAL"] = s["AHU.TE2"] + w
                    if "before" in what:
                        s["AHU.fbPlant.SBAD_TE2"] = 0.0001
                        s.cycle(2)
                    s["AHU.TV1_MODE"] = 2
                if "before" not in what or "last" in what:
                    s["AHU.fbPlant.SBAD_TE2"] = 0.0001
                s.cycle(2)
                if "last" in what:
                    s["AHU.fbPlant.SBAD_VAL"], s["AHU.fbPlant.SBAD_TE2"] = 200.0, 3.0
            d = []
            a.cycle(6); b.cycle(6)
            for k in range(600):
                d.append((b["AHU.TV1_AV"] - a["AHU.TV1_AV"], b["AHU.TE2"] - a["AHU.TE2"]))
                a.run(1); b.run(1)
            u, v = [x for x, y in d], [y for x, y in d[4:]]                      # the measured value itself is the wrong one for those 3 s
            n += 1
            if not (min(u) >= -1.0 and max(u) <= 1.0 and min(v) >= -0.2 and max(v) <= 0.2 and b["AHU.SQ_STEP"] == 6):
                bad.append("%s, %+g K: valve %+.1f .. %+.1f %%, supply air %+.2f .. %+.2f K beside the twin, from 0.5 s after" % (what, x, min(u), max(u), min(v), max(v)))
    return n, bad


def A6():
    """a CPU start in the cold season, the outdoor sensor wrong in its first reading or readings: the pre-heat belongs to the outdoor air of now"""
    n, bad = 0, []
    for tout in (9.6, 10.0, 10.9, 12.0, 8.5):
        for val in (0.0, -30.0):
            for steps in (1, 2, 3, 20):
                s = unit(tout)                                               # running, then a CPU start with the hook of the model
                s["AHU.fbPlant.BOOT_S"], s["AHU.fbPlant.BOOT_VAL"], s["AHU.fbPlant.BOOT"] = 0.1999 * steps, val, True
                s.restart()
                s["AHU.TOUT"], s["AHU.SEASON_SEL"], s["AHU.AOM"] = tout, 1, 1
                hot, pre = -99.0, False
                for _ in range(700):
                    s.run(1)
                    pre = pre or s["AHU.SQ_STEP"] == 5
                    hot = max(hot, s["AHU.TE2"]) if s["AHU.SQ_STEP"] >= 3 else hot
                n += 1
                if pre != (tout < 9.0) or s["AHU.SQ_STEP"] != 6 or (tout > 9.0 and hot > 24.0):
                    bad.append("%g degC outdoors, %g for %d steps at the start: pre-heat step %s, supply air highest %.1f, step %d" % (tout, val, steps, pre, hot, s["AHU.SQ_STEP"]))
    return n, bad


PINS = [("SF", "MCMD"), ("SF", "MSPD"), ("EF", "MCMD"), ("EF", "MSPD"), ("RO", "MCMD"), ("RO", "MSPD"), ("P1", "MCMD"), ("P1", "MSPD"), ("TV1", "MPOS"), ("TV2", "MPOS"),
        ("FZ1", "MCMD"), ("FZ2", "MCMD")]


def shot(s):
    """the whole state of the program; the function returned puts it back in microseconds"""
    lv = [(a, t) for _, a, t, _ in s.leaves()]
    a = min(x for x, _ in lv)
    n = max(x + (256 if t == "STRING" else 8) for x, t in lv) - a
    b, t = ctypes.string_at(a, n), s.now

    def back():
        ctypes.memmove(a, b, n)
        s.lib.sim_now()[0] = t
    return back


def pin(k):
    d, p = PINS[k]
    s, name, mode, bad, out = unit(mid=True), "AHU.%s_%s" % (d, p), "AHU.%s_MODE" % d, [], []

    def work():                                              # just before a call that works (every 0.5 s; the calls between return at once)
        while True:
            back = shot(s)
            if s.cycle_write(None, 0, -1) > 1000:
                back()
                return back

    def count(what, start, most):
        start()
        s.cycle(1)                                           # a command that differs from what the call itself leaves in the pin, else a loss cannot be seen
        v = 77.0 if p != "MCMD" else 1 - s[name]
        start()
        n, lost = s.cycle_write(None, 0, -1), 0
        for at in range(n):
            start()
            s.cycle_write(name, v, at)
            s.cycle(2)
            lost += abs(s[name] - v) > 1e-3
        out.append("%s %d of %d" % (what, lost, n))
        if most is not None and lost > most:
            bad.append("%s %s: lost at %d of %d places, at most %d allowed" % (name[4:], what, lost, n, most))
    auto = work()
    count("Auto", auto, 0)
    s[mode] = 1
    s.cycle(20)
    man = work()
    count("Manual", man, 0)
    if p != "MCMD":
        def off():
            man()
            s[name] = 150.0
        count("150 put back into limits", off, 1)

    def turn():
        auto()
        s[mode] = 1
    count("Auto to Manual (on purpose)", turn, None)
    return len(out) - 1, bad, ["%-9s places lost: %s" % (name[4:], "; ".join(out))]


def one(t):
    return (t,) + (part(int(t[3:])) if t.startswith("A1.") else pin(int(t[3:])) if t.startswith("A7.") else globals()[t]())


if __name__ == "__main__":
    pick = [a for a in sys.argv[1:] if not os.path.isdir(a)] or ["A1", "A2", "A3", "A4", "A5", "A6", "A7"]
    jobs = [j for t in pick for j in (["A1.%d" % k for k in range(8)] if t == "A1" else ["A7.%d" % k for k in range(len(PINS))] if t == "A7" else [t])]
    sums = {}
    with ProcessPoolExecutor(8) as ex:
        for t, n, bad, *more in ex.map(one, jobs):
            o = sums.setdefault(t.split(".")[0], [0, [], []]); o[0] += n; o[1] += bad; o[2] += more[0] if more else []
    for t, (n, bad, more) in sums.items():
        print("%s %s: %d checks, wrong: %d" % ("FAIL" if bad else "PASS", t, n, len(bad)))
        for b in bad[:60] + more:
            print("   ", b)
    sys.exit(any(b for n, b, _ in sums.values()))
