#!/usr/bin/env python3
"""test_sclsim.py - the offline runner against small programs whose result is known. Needs only Python and cc.

It proves that sclsim.py does what its head says (16-bit Int, 32-bit Real, NaN, FOR, CASE, timers, retained members, GRAPH
steps), not that a CPU does the same."""
import math, pathlib, sys, tempfile, unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import sclsim
from sclsim import Sim, SclError, SclTrap                                    # noqa: E402

HEAD = "{ S7_Optimized_Access := 'TRUE' }\nVERSION : 0.1\n"


def fb(var, body, main="", more=""):
    """one block T with an instance T1, called from OB1"""
    return ('FUNCTION_BLOCK "T"\n%s%s\nBEGIN\n%s\nEND_FUNCTION_BLOCK\n\n%s\nDATA_BLOCK "T1"\n{ S7_Optimized_Access := \'TRUE\' }\n"T"\nBEGIN\nEND_DATA_BLOCK\n\n'
            'ORGANIZATION_BLOCK "Main"\n%sBEGIN\n   "T1"();\n%s\nEND_ORGANIZATION_BLOCK\n' % (HEAD, var, body, more, HEAD, main))


class Runner(unittest.TestCase):
    def sim(self, text, midwrite=False, **files):
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        p = pathlib.Path(self.d.name)
        (p / "10_t.scl").write_text(text)
        for n, t in files.items():
            (p / n.replace("__", ".")).write_text(t)
        return Sim(str(p), dt=0.1, midwrite=midwrite)

    def test_whole_numbers(self):
        s = self.sim(fb("VAR\n a : Int := 32767; b : Int := -7; q : Int; r : Int; d : DInt; n : Int;\nEND_VAR",
                        "#n := #n + 1;\n#a := #a + 1;\n#q := #b / 2;\n#r := #b MOD 4;\n#d := INT_TO_DINT(#b) * 100000;"))
        s.cycle(1)
        self.assertEqual([s["T1.a"], s["T1.q"], s["T1.r"], s["T1.d"], s["T1.n"]], [-32768, -3, -3, -700000, 1])
        self.assertTrue(s.warnings(), "an overflow is reported")

    def test_a_day_less(self):
        s = self.sim(fb("VAR\n ret : Int; m : Int; d : Int; h : Int; w : Int; h2 : Int;\nEND_VAR\nVAR_TEMP\n a : DTL; b : DTL;\nEND_VAR",
                        "#ret := RD_LOC_T(OUT => #a);\n#b := T_SUB(IN1 := #a, IN2 := T#24H);\n#m := USINT_TO_INT(#b.MONTH);\n#d := USINT_TO_INT(#b.DAY);\n"
                        "#h := USINT_TO_INT(#b.HOUR);\n#w := USINT_TO_INT(#a.WEEKDAY) - USINT_TO_INT(#b.WEEKDAY);\n#b := T_ADD(IN1 := #a, IN2 := T#2H);\n#h2 := USINT_TO_INT(#b.HOUR);"))
        s.wall(28 * 86400 + 5 * 3600)                    # the first day of the second month (28 days each), 05:00
        s.cycle(1)
        self.assertEqual([s["T1.m"], s["T1.d"], s["T1.h"], s["T1.w"], s["T1.h2"]], [1, 28, 5, 1, 7])

    def test_real_is_32_bit(self):
        s = self.sim(fb("VAR\n x : Real := 16777216.0; y : LReal := 16777216.0; i : Int; k : Int;\nEND_VAR",
                        "#x := #x + 1.0;\n#y := #y + 1.0;\n#i := REAL_TO_INT(2.5);\n#k := REAL_TO_INT(3.5);"))
        s.cycle(3)
        self.assertEqual([s["T1.x"], s["T1.y"], s["T1.i"], s["T1.k"]], [16777216.0, 16777219.0, 2, 4])

    def test_sign_and_power(self):
        """as measured on the simulated CPU: a sign before a power belongs to the base"""
        s = self.sim(fb("VAR\n x : Real := 2.0; a : Real; b : Real; c : Real; d : Real;\nEND_VAR",
                        "#a := -#x ** 2.0;\n#b := (-#x) ** 2.0;\n#c := 1.0 - #x ** 2.0;\n#d := 3.0 * #x ** (-1.0);"))
        s.cycle(1)
        self.assertEqual([s["T1.a"], s["T1.b"], s["T1.c"], s["T1.d"]], [4.0, 4.0, -3.0, 1.5])
        for x in ("#x ** 2.0 ** 2.0",):
            with self.assertRaises(SclError):
                self.sim(fb("VAR\n x : Real; a : Real;\nEND_VAR", "#a := %s;" % x))

    def test_nan_in_limits(self):
        """as measured on the simulated CPU: NaN in any input of LIMIT, MIN, MAX comes out"""
        for f in ("LIMIT(MN := 0.0, IN := #n, MX := 100.0)", "LIMIT(MN := #n, IN := 50.0, MX := 100.0)", "LIMIT(MN := 0.0, IN := 50.0, MX := #n)",
                  "LIMIT(MN := 0.0, IN := 500.0, MX := #n)", "MIN(IN1 := #n, IN2 := 50.0)", "MIN(IN1 := 50.0, IN2 := #n)", "MAX(IN1 := #n, IN2 := 50.0)", "MAX(IN1 := 50.0, IN2 := #n)"):
            s = self.sim(fb("VAR\n n : Real; a : Real;\nEND_VAR", "#a := %s;" % f))
            s["T1.n"] = math.nan
            s.cycle(1)
            self.assertTrue(math.isnan(s["T1.a"]), f)

    def test_every_sim_is_new(self):
        """a Sim made after another one is gone has a library of its own (a file name never used before in this process), its own memory, a clock at 0"""
        # an address comes again when an object is gone, but only now and then: here it always does, so a name made from it shows at once
        sclsim.id = lambda o: 7
        self.addCleanup(lambda: delattr(sclsim, "id"))
        names = []
        for _ in range(10):
            a, b = (self.sim(fb("VAR\n n : Int;\nEND_VAR", "#n := #n + 1;")) for _ in "ab")
            names += [str(a.priv), str(b.priv)]
            self.assertEqual([a.now, b.now, a["T1.n"], b["T1.n"]], [0.0, 0.0, 0, 0])
            a.cycle(3)
            self.assertEqual([a["T1.n"], b["T1.n"]], [3, 0])
            b.cycle(2)
            del a, b
        self.assertEqual(len(set(names)), len(names), "a file name came twice")

    def test_nan(self):
        s = self.sim(fb("VAR\n x : Real; lt : Bool; ge : Bool; ne : Bool; good : Bool;\nEND_VAR",
                        "#lt := #x < 1.0;\n#ge := #x >= 1.0;\n#ne := #x <> #x;\n#good := ABS(#x) <= 1.0E12;"))
        s["T1.x"] = math.nan
        s.cycle(1)
        self.assertEqual([s["T1.lt"], s["T1.ge"], s["T1.ne"], s["T1.good"]], [False, False, True, False])
        self.assertEqual([n.upper() for n in s.nonfinite()], ["T1.X"])

    def test_loops_case_and_index(self):
        v = "VAR\n a : Array[1..5] of Int; sum : Int; c : Int := 3; w : Int; ix : Int := 1;\nEND_VAR\nVAR_TEMP\n i : Int;\nEND_VAR"
        s = self.sim(fb(v, "#sum := 0;\nFOR #i := 5 TO 1 BY -2 DO\n #a[#i] := #i;\n IF #i = 3 THEN CONTINUE; END_IF;\n #sum := #sum + #i;\nEND_FOR;\n"
                        "CASE #c OF\n 1, 2: #w := 1;\n 3..5: #w := 2;\nELSE\n #w := 3;\nEND_CASE;\n#a[#ix] := #a[#ix] + 10;"))
        s.cycle(1)
        self.assertEqual([s["T1.a[%d]" % i] for i in range(1, 6)] + [s["T1.sum"], s["T1.w"]], [11, 0, 3, 0, 5, 6, 2])
        s["T1.c"], s["T1.ix"] = 9, 6
        with self.assertRaises(SclTrap):
            s.cycle(1)

    def test_calls(self):
        more = ('FUNCTION "Add" : Real\n' + HEAD + "VAR_INPUT\n a : Real; b : Real;\nEND_VAR\nVAR_IN_OUT\n n : Int;\nEND_VAR\nBEGIN\n #n := #n + 1;\n #Add := #a + #b;\nEND_FUNCTION\n")
        s = self.sim(fb("VAR\n z : Real; n : Int;\nEND_VAR", '#z := "Add"(a := 1.5, b := 2.0, n := #n);', more=more))
        s.cycle(4)
        self.assertEqual([s["T1.z"], s["T1.n"]], [3.5, 4])

    def test_timer(self):
        s = self.sim(fb("VAR\n go : Bool; q : Bool; t {InstructionName := 'TON_TIME'; LibVersion := '1.0'} : TON_TIME;\nEND_VAR", "#t(IN := #go, PT := T#2s);\n#q := #t.Q;"))
        s.run(5)
        self.assertFalse(s["T1.q"])
        s["T1.go"] = True
        self.assertAlmostEqual(s.until(lambda: s["T1.q"], 10), 2.0, delta=0.15)
        s["T1.go"] = False
        s.cycle(1)
        self.assertFalse(s["T1.q"])

    def test_string_index(self):
        s = self.sim(fb("VAR\n a : String[10] := 'abcd'; c : Char; past : Char := 'x'; i : Int := 3; code : Int;\nEND_VAR",
                        "#c := #a[#i];\n#a[#i - 1] := INT_TO_CHAR(90);\n#a[7] := 'q';\n#past := #a[5];\n#code := CHAR_TO_INT(#c);"))
        s.cycle(1)
        self.assertEqual([s["T1.a"], s["T1.code"], s["T1.past"]], ["aZcd", 99, 0])

    def test_restart(self):
        s = self.sim(fb("VAR RETAIN\n keep : Int;\nEND_VAR\nVAR\n lose : Int := 5;\nEND_VAR", "#keep := #keep + 1;\n#lose := #lose + 1;"))
        s.cycle(3)
        s.restart()
        self.assertEqual([s["T1.keep"], s["T1.lose"]], [3, 5])

    def test_names_and_refusal(self):
        s = self.sim(fb("VAR\n Level : Real := 4.5;\nEND_VAR", "#level := #LEVEL + 1.0;"))
        s.cycle(1)
        self.assertEqual(s["t1.LEVEL"], 5.5)
        with self.assertRaises(SclError):
            self.sim(fb("VAR\n a : Int;\nEND_VAR", "#a := #nowhere;"))
        with self.assertRaises(SclError):                            # a name TIA refuses
            self.sim(fb("VAR_TEMP\n dt : Real;\nEND_VAR", "#dt := 1.0;"))
        with self.assertRaises(SclError):
            self.sim(fb("VAR_TEMP\n last_ : Real;\nEND_VAR", "#last_ := 1.0;"))
        with self.assertRaises(SclError):
            self.sim(fb("VAR_TEMP\n fC : Real;\nEND_VAR", "#fC := 1.0;"))
        with self.assertRaises(SclError):                            # a write into a constant
            self.sim(fb("VAR CONSTANT\n LIM : Real := 2.0;\nEND_VAR\nVAR\n a : Real;\nEND_VAR", "#a := #LIM;\n#LIM := #a;"))

    def test_write_in_the_middle_of_a_cycle(self):
        """a write between the check and the use gets past a check in place, not past a checked copy"""
        body = ("IF #v > 10.0 THEN #v := 0.0; END_IF;\n#place := #v;\n#x := #w;\nIF #x > 10.0 THEN\n   #x := 0.0;\nEND_IF;\n#copy := #x;")
        s = self.sim(fb("VAR\n v : Real; w : Real; place : Real; copy : Real;\nEND_VAR\nVAR_TEMP\n x : Real;\nEND_VAR", body), midwrite=True)
        s.cycle(1)
        steps = s.cycle_write(None, 0, -1)
        place, copy = set(), set()
        for at in range(steps):
            s["T1.v"] = s["T1.w"] = 0.0
            s.cycle_write("T1.v", 1e9, at)
            place.add(s["T1.place"])
            s.cycle_write("T1.w", 1e9, at)
            copy.add(s["T1.copy"])
        self.assertEqual([place, copy], [{0.0, 1e9}, {0.0}])
        with self.assertRaises(SclError):
            self.sim(fb("VAR\n a : Int;\nEND_VAR", "#a := 1;")).cycle_write("T1.a", 1, 0)

    def test_in_out_is_copied(self):
        """a client's write to a number passed as VAR_IN_OUT is lost while the block runs, though the block never writes it; one passed as an input stays"""
        inner = ('FUNCTION_BLOCK "Inner"\n{ S7_Optimized_Access := \'TRUE\' }\nVAR_INPUT\n b : Real;\nEND_VAR\nVAR_IN_OUT\n a : Real;\nEND_VAR\nVAR\n n : Int;\n sum : Real;\nEND_VAR\nBEGIN\n'
                 '#n := #n + 1;\n#sum := #a + #b;\n#n := #n + 1;\nEND_FUNCTION_BLOCK\n')
        s = self.sim(inner + fb("VAR\n i : \"Inner\"; a : Real; b : Real; z : Int;\nEND_VAR", "#i(a := #a, b := #b);\n#z := #z + 1;"), midwrite=True)
        s.cycle(1)
        steps, lost = s.cycle_write(None, 0, -1), {"a": 0, "b": 0}
        for at in range(steps):
            for k in lost:
                s["T1." + k] = 1.0
                s.cycle_write("T1." + k, 2.0, at)
                lost[k] += s["T1." + k] != 2.0
        self.assertEqual(lost, {"a": 6, "b": 0})                     # 3 statements in the block, the runner counts each ; as one more

    def test_graph(self):
        graph = ('GRAPH "Seq" 100\nIN Go : Bool\nIN Stop : Bool\nOUT Motor : Bool\nSTEP Idle\nSTEP Run\n  N #Motor\nSTEP Rest\n'
                 "T Idle -> Run : #Go AND NOT #Stop\nT Run -> Rest : #Stop\nT Rest -> Idle : #Rest.T > T#2s\n")
        s = self.sim(fb("VAR\n go : Bool; stop : Bool; seen : Int;\nEND_VAR", '#seen := "S1".S_NO;', '   "S1"(Go := "T1".go, Stop := "T1".stop);',
                        'DATA_BLOCK "S1"\n{ S7_Optimized_Access := \'TRUE\' }\n"Seq"\nBEGIN\nEND_DATA_BLOCK\n'), t__graph=graph)
        s.cycle(3)
        self.assertEqual([s["S1.S_NO"], s["S1.Motor"]], [1, False])
        s["T1.go"] = True
        s.cycle(3)
        self.assertEqual([s["S1.S_NO"], s["S1.Motor"], s["S1.Run.X"]], [2, True, True])
        s["T1.stop"] = True
        s.cycle(3)
        self.assertEqual([s["S1.S_NO"], s["S1.Motor"]], [3, False])
        self.assertAlmostEqual(s.until(lambda: s["S1.S_NO"] == 1, 10), 1.8, delta=0.3)

    def test_runtime_memory(self):
        """RUNTIME as measured on the simulated CPU on 2027-01-01: the memory is a count (3.312E9 per s there) without sign, kept in the place of an LReal"""
        import struct
        rate = sclsim.RUNTIME_RATE
        count = lambda s: struct.unpack("<Q", struct.pack("<d", s["T1.m"]))[0]
        put = lambda s, n: s.__setitem__("T1.m", struct.unpack("<d", struct.pack("<Q", n % 2 ** 64))[0])
        new = lambda: self.sim(fb("VAR\n m : LReal; r : LReal;\nEND_VAR", "#r := RUNTIME(#m);"))
        s = new()
        s.cycle(1)
        self.assertEqual(s["T1.r"], 0.0, "the first call, memory 0")
        for _ in range(50):
            s.cycle(1)
            self.assertEqual(s["T1.r"], 0.1, "an ordinary call")
        for x in (0.05, 1.0, 5.0, 40.0, 1728000.0, 2592000.0):               # moved back: longer by just that, once
            put(s, count(s) - round(x * rate))
            s.cycle(1)
            self.assertAlmostEqual(s["T1.r"], 0.1 + x, places=6)
            s.cycle(1)
            self.assertEqual(s["T1.r"], 0.1)
        put(s, count(s) + round(0.05 * rate))                                # forward by less than the interval: shorter
        s.cycle(1)
        self.assertAlmostEqual(s["T1.r"], 0.05, places=6)
        for x in (1.0, 40.0, 2592000.0):                                     # forward past now: 2**64 counts less that, never negative
            put(s, count(s) + round(x * rate))
            s.cycle(1)
            self.assertAlmostEqual(s["T1.r"] / (2 ** 64 / rate - x + 0.1), 1.0, places=9)
            s.cycle(1)
            self.assertEqual(s["T1.r"], 0.1)
        for v, want in ((0.0, 0.0), (1.0, 4.17867861e9), (-1.0, 1.39384442e9), (1e11, 4.12910749e9), (math.inf, 2.78626152e9), (1e-300, 5.53392009e9)):
            s["T1.m"] = v
            s.cycle(1)
            self.assertAlmostEqual(s["T1.r"], want, delta=1e5)               # the CPU had run for less than a day: 1E5 s
            s.cycle(1)
            self.assertEqual(s["T1.r"], 0.1)
        s["T1.m"] = math.nan                                                 # Python's NaN is the positive one, the CPU was given the negative one: 2**51 counts from 2**64
        put(s, 0xFFF8000000000000)
        s.cycle(1)
        self.assertAlmostEqual(s["T1.r"], 2 ** 51 / rate, delta=1e5)


if __name__ == "__main__":
    unittest.main()
