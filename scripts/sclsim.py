#!/usr/bin/env python3
"""sclsim.py - run the SCL and GRAPH sources of a project on this computer, without TIA Portal and without a CPU.

The sources (*.scl, *.graph) are translated to C, compiled with the C compiler of the machine (cc) and loaded, so a day
of plant time takes seconds. For finding faults early and for long runs. NOT a proof: a program counts as tested when
it ran on the (simulated) CPU. What the translator refuses, TIA may accept, and the other way round.

    from sclsim import Sim
    s = Sim("src", dt=0.1)                 # folder or list of files; every cycle is dt seconds of CPU time
    s["Tank.TestOutflow"] = 7.5            # names as in the simulator's tag list, letter case does not matter
    s.run(60)                              # 60 s of CPU time
    t = s.until(lambda: s["Tank.Level"] < 48, 120)   # CPU seconds until true, -1 = never
    s.restart()                            # STOP -> RUN: retained members kept, everything else at its start value; an
                                           # error when nothing changed by it
    s.warnings()                           # integer overflow, division by zero, conversion out of range: where, how often
    s.nonfinite()                          # members that hold NaN or infinity

    s = Sim("src", midwrite=True)          # a client that writes in the MIDDLE of a cycle:
    n = s.cycle_write("Tank.Level", float("nan"), 120)   # one cycle, the write lands before statement 120; returns the
                                           # number of statements of the cycle (at = -1: only count, no write)

    python3 sclsim.py <folder>             # only translate and compile: a quick check of the sources; prints the notes

As on the CPU: Real is 32 bit, Int 16 bit and wraps, AND / OR evaluate both sides, a comparison with NaN is false
(<> is true), an array index out of its limits stops the program (here: SclTrap), LIMIT / MIN / MAX give NaN when any
input is NaN, a sign before a power belongs to the base (-x ** 2 is x * x), an elementary VAR_IN_OUT of a function block is
copied in at the call and back at its end (a client's write to the original in between is lost); of a function it is
passed by reference here, a CPU was not asked. Not checked against a CPU: the result of a
conversion out of range (here the most negative number).
Left out: ladder, FBD and STL sources, PLC tags, PID_Compact, communication blocks, Variant, REF_TO, Array[*]."""
import ctypes, hashlib, itertools, json, math, os, pathlib, re, struct, subprocess, sys, tempfile

CT = {"BOOL": "uint8_t", "BYTE": "uint8_t", "WORD": "uint16_t", "DWORD": "uint32_t", "LWORD": "uint64_t", "SINT": "int8_t",
      "INT": "int16_t", "DINT": "int32_t", "LINT": "int64_t", "USINT": "uint8_t", "UINT": "uint16_t", "UDINT": "uint32_t",
      "ULINT": "uint64_t", "REAL": "float", "LREAL": "double", "TIME": "int32_t", "CHAR": "uint8_t", "STRING": "str_t"}
PK = {"BOOL": "B", "BYTE": "B", "WORD": "H", "DWORD": "I", "LWORD": "Q", "SINT": "b", "INT": "h", "DINT": "i", "LINT": "q",
      "USINT": "B", "UINT": "H", "UDINT": "I", "ULINT": "Q", "REAL": "f", "LREAL": "d", "TIME": "i", "CHAR": "B"}
RANK = {"SINT": 1, "USINT": 1, "INT": 2, "UINT": 2, "DINT": 3, "UDINT": 3, "LINT": 4, "ULINT": 4}
BITS = {"BYTE": 8, "WORD": 16, "DWORD": 32, "LWORD": 64}
TIMERS = {"TON_TIME": 0, "TOF_TIME": 1, "TP_TIME": 2, "IEC_TIMER": 0}
FN1 = {"SQRT": "sqrt", "EXP": "exp", "LN": "log", "SIN": "sin", "COS": "cos", "TAN": "tan", "ASIN": "asin", "ACOS": "acos",
       "ATAN": "atan"}


REFUSED = {"DT", "NT", "REF", "EN", "FC"}     # as names of variables, in any case of letters (seen in TIA Portal V21)
DOUBTFUL = {"N", "FB", "FF", "OVL"}


class SclError(Exception):
    pass


class SclTrap(Exception):
    pass


TOK = re.compile(r"""\s+|//[^\n]*|\(\*.*?\*\)|/\*.*?\*/
 |(?P<real>\d[\d_]*\.\d+(?:[eE][-+]?\d+)?|\d+[eE][-+]?\d+)
 |(?P<typed>(?:(?:BYTE|WORD|DWORD|LWORD|byte|word|dword|lword|Byte|Word|DWord|LWord)\#(?=(?:2|8|16)\#))?(?:[A-Za-z_]+|2|8|16)\#[-+]?[0-9A-Za-z_.]+)
 |(?P<int>\d[\d_]*)
 |(?P<loc>\#(?:"[^"]+"|[A-Za-z_]\w*))
 |(?P<glob>"[^"]+")
 |(?P<name>[A-Za-z_]\w*)
 |(?P<str>'(?:[^'$]|\$.)*')
 |(?P<op>:=|=>|<=|>=|<>|\+=|-=|\*=|/=|\*\*|\.\.|[-+*/()\[\],;:=<>.{}&%])""", re.S | re.X)


def tokens(text, fname):
    out, pos, line = [], 0, 1
    while pos < len(text):
        m = TOK.match(text, pos)
        if not m:
            raise SclError("%s:%d: cannot read %r" % (fname, line, text[pos:pos + 30]))
        k = m.lastgroup
        if k:
            v = m.group(k)
            out.append((k, v if k in ("str", "glob", "loc") else v.upper(), line, v))
        line += m.group(0).count("\n")
        pos = m.end()
    return out


class Struct:
    """a data type, a function block or an anonymous Struct"""

    def __init__(self, name, kind):
        self.name, self.kind, self.f, self.order = name, kind, {}, []
        self.c = "T_" + re.sub(r"\W", "_", name).lower()

    def add(self, name, typ, init, sec, retain=False, line=0):
        k = name.lower()
        if k in self.f:
            raise SclError("%s: %s and %s are one name (letter case does not count), line %d" % (self.name, name, self.f[k]["name"], line))
        self.f[k] = {"name": name, "t": typ, "init": init, "sec": sec, "retain": retain}
        self.order.append(k)


class Pou:
    def __init__(self, name, kind, file):
        self.name, self.kind, self.file, self.st, self.loc, self.ret, self.body = name, kind, file, None, {}, None, []
        self.c = "F_" + re.sub(r"\W", "_", name).lower()
        self.graph = None


def cfield(k):
    return "m_" + re.sub(r"\W", "_", k)


class Program:
    def __init__(self, files, patch=None, midwrite=False):
        self.midwrite = midwrite
        self.types, self.pous, self.dbs, self.notes, self.anon = {}, {}, {}, [], 0
        for nm, code in (("TON_TIME", 0), ("TOF_TIME", 1), ("TP_TIME", 2)):
            t = Struct(nm, "timer")
            for n, ty in (("IN", "BOOL"), ("PT", "TIME"), ("Q", "BOOL"), ("ET", "TIME"), ("t0", "LREAL"), ("act", "BOOL"), ("old", "BOOL")):
                t.add(n, ("e", ty), None, "VAR_INPUT" if n in ("IN", "PT") else "VAR_OUTPUT")
            self.types[nm] = t
        self.types["IEC_TIMER"] = self.types["TON_TIME"]
        for nm in ("R_TRIG", "F_TRIG"):
            t = Struct(nm, "trig")
            for n in ("CLK", "Q", "old"):
                t.add(n, ("e", "BOOL"), None, "VAR_INPUT" if n == "CLK" else "VAR_OUTPUT")
            self.types[nm] = t
        t = Struct("DTL", "type")
        for n, ty in (("YEAR", "UINT"), ("MONTH", "USINT"), ("DAY", "USINT"), ("WEEKDAY", "USINT"), ("HOUR", "USINT"), ("MINUTE", "USINT"),
                      ("SECOND", "USINT"), ("NANOSECOND", "UDINT")):
            t.add(n, ("e", ty), None, "")
        self.types["DTL"] = t
        texts = []
        for f in files:
            s = f.read_text(encoding="utf-8-sig")
            for a, b in (patch or {}).get(f.name, []):
                if s.count(a) != 1:
                    raise SclError("patch for %s: %d places match %r" % (f.name, s.count(a), a[:60]))
                s = s.replace(a, b)
            texts.append((f, s))
        for f, s in texts:
            if f.suffix == ".graph":
                self.graph(s, f.name)
            else:
                self.parse(s, f.name)

    # ---- declarations ------------------------------------------------------------------------------------------------
    def parse(self, text, fname):
        self.t, self.i, self.file = tokens(text, fname), 0, fname
        while self.peek()[0] != "eof":
            k = self.take()
            if k[1] == "TYPE":
                while self.peek()[1] != "END_TYPE":
                    self.one_type()
                self.take()
            elif k[1] in ("FUNCTION_BLOCK", "FUNCTION", "ORGANIZATION_BLOCK"):
                self.pou(k[1])
            elif k[1] == "DATA_BLOCK":
                self.db()
            elif k[1] == ";":
                pass
            else:
                self.err("block expected, got " + k[3])

    def err(self, msg):
        raise SclError("%s:%d: %s" % (self.file, self.peek()[2] if self.i < len(self.t) else -1, msg))

    def peek(self, n=0):
        return self.t[self.i + n] if self.i + n < len(self.t) else ("eof", "", 0, "")

    def take(self, v=None):
        tk = self.peek()
        if v is not None and tk[1] != v:
            self.err("expected %s, got %s" % (v, tk[3]))
        self.i += 1
        return tk

    def opt(self, v):
        if self.peek()[1] == v:
            self.i += 1
            return True
        return False

    def ident(self):
        k = self.take()
        if k[0] not in ("name", "glob"):
            self.i -= 1
            self.err("name expected, got " + k[3])
        return k[3].strip('"')

    def attrs(self):
        while self.opt("{"):
            while not self.opt("}"):
                self.i += 1

    def header(self):
        """attributes and VERSION / TITLE / AUTHOR ... lines"""
        ret = None
        while True:
            self.attrs()
            if self.peek()[1] in ("VERSION", "AUTHOR", "FAMILY", "NAME") and self.peek(1)[1] == ":":
                self.i += 3
            elif self.peek()[1] == "TITLE":
                ln = self.peek()[2]
                while self.peek()[2] == ln and self.peek()[0] != "eof":
                    self.i += 1
            elif self.peek()[1] in ("NON_RETAIN", "RETAIN"):
                ret = self.take()[1] == "RETAIN"
            else:
                return ret

    def one_type(self):
        t = Struct(self.ident(), "type")
        self.header()
        self.take("STRUCT")
        self.fields(t, "END_STRUCT", "", False)
        self.opt(";")
        self.types[t.name.upper()] = t

    def typ(self, consts):
        k = self.take()
        u = k[1].strip('"').upper()
        if u == "ARRAY":
            self.take("[")
            dims = []
            while True:
                lo = self.cint(consts)
                self.take("..")
                dims.append((lo, self.cint(consts)))
                if not self.opt(","):
                    break
            self.take("]")
            self.take("OF")
            return ("a", tuple(dims), self.typ(consts))
        if u == "STRUCT":
            self.anon += 1
            t = Struct("anon%d" % self.anon, "type")
            self.fields(t, "END_STRUCT", "", False)
            self.types[t.name.upper()] = t
            return ("s", t.name.upper())
        if u == "STRING":
            if self.opt("["):
                self.i += 1
                self.take("]")
            return ("e", "STRING")
        if u in CT and k[0] != "glob":
            return ("e", u)
        return ("s", u)

    def cint(self, consts):
        neg = self.opt("-")
        k = self.take()
        if k[0] == "int":
            v = int(k[1].replace("_", ""))
        else:
            nm = k[3].strip('#"').lower()
            if nm not in consts:
                self.err("constant expected, got " + k[3])
            v = consts[nm]
        return -v if neg else v

    def init_tokens(self):
        a, depth = self.i, 0
        while not (self.peek()[1] == ";" and depth == 0):
            if self.peek()[0] == "eof":
                self.err("; expected")
            depth += {"[": 1, "(": 1, "]": -1, ")": -1}.get(self.peek()[1], 0)
            self.i += 1
        return self.t[a:self.i]

    def fields(self, st, end, sec, retain, consts=None):
        consts = {} if consts is None else consts
        while self.peek()[1] != end:
            names = []
            while True:
                ln = self.peek()[2]
                names.append(self.ident())
                self.attrs()
                if not self.opt(","):
                    break
            self.take(":")
            t = self.typ(consts)
            init = None
            if self.opt(":="):
                init = self.init_tokens()
                if sec == "CONST" and len(init) == 1 and init[0][0] == "int":
                    consts[names[0].lower()] = int(init[0][1])
            self.opt(";")
            for n in names:
                st.add(n, t, init, sec, retain, ln)
        self.take(end)

    def pou(self, kind):
        p = Pou(self.ident(), kind, self.file)
        if kind == "FUNCTION":
            self.take(":")
            p.ret = None if self.opt("VOID") else self.typ({})
        self.header()
        p.st = Struct(p.name, "fb")
        consts, cnames = {}, set()
        while self.peek()[1].startswith("VAR"):
            sec = self.take()[1]
            retain = False
            while self.peek()[1] in ("CONSTANT", "RETAIN", "NON_RETAIN", "DB_SPECIFIC") and self.peek(1)[1] != ":":
                m = self.take()[1]
                if m == "CONSTANT":
                    sec = "CONST"
                retain = retain or m == "RETAIN"
            n0 = len(p.st.order)
            self.fields(p.st, "END_VAR", sec, retain, consts)
            if sec == "CONST":
                cnames |= {v.strip('"').lower() for v in list(p.st.order)[n0:]}
        for v in p.st.order:
            if v.upper() in REFUSED or v.endswith("_"):          # a name that ends in _ : syntax error in TIA, the whole block is not made
                raise SclError("%s: block %s: TIA refuses the variable name %s" % (self.file, p.name, v))
            if v.upper() in DOUBTFUL:
                self.notes.append("%s: block %s: variable name %s was refused by TIA in one source, taken in another: better another name" % (self.file, p.name, v))
        self.take("BEGIN")
        end = "END_" + kind
        a = self.i
        while self.peek()[1] != end:
            if self.peek()[0] == "eof":
                self.err(end + " expected")
            self.i += 1
        p.body = self.t[a:self.i]
        for k, nx in zip(p.body, p.body[1:]):                    # a write into a VAR CONSTANT: "A constant is not permitted here"
            if k[0] == "loc" and nx[1] in (":=", "+=", "-=", "*=", "/=") and k[1][1:].strip('"').lower() in cnames:
                raise SclError("%s:%d: block %s: TIA refuses a write into the constant %s" % (self.file, k[2], p.name, k[1]))
        self.i += 1
        if p.name.upper() in self.pous:
            raise SclError("%s: block %s is there twice" % (self.file, p.name))
        self.pous[p.name.upper()] = p
        if kind == "FUNCTION_BLOCK":
            self.types[p.name.upper()] = p.st

    def db(self):
        name = self.ident()
        ret = self.header()
        st = None
        if self.peek()[0] == "glob":
            typ = ("s", self.ident().upper())
        elif self.peek()[1] in ("VAR", "STRUCT"):
            st = Struct("db_" + name, "type")
            while self.peek()[1] in ("VAR", "STRUCT"):
                e = "END_" + self.take()[1]
                r = bool(ret)
                if self.peek()[1] in ("RETAIN", "NON_RETAIN"):
                    r = self.take()[1] == "RETAIN"
                self.fields(st, e, "", r)
                self.opt(";")
            self.types[st.name.upper()] = st
            typ = ("s", st.name.upper())
        else:
            self.err("data block without a type")
        ret2 = self.header()
        self.take("BEGIN")
        a = self.i
        while self.peek()[1] != "END_DATA_BLOCK":
            if self.peek()[0] == "eof":
                self.err("END_DATA_BLOCK expected")
            self.i += 1
        self.dbs[name.upper()] = {"name": name, "t": typ, "init": self.t[a:self.i], "file": self.file, "retain": bool(ret or ret2)}
        self.i += 1

    # ---- GRAPH text form (graph.py) ----------------------------------------------------------------------------------
    def graph(self, text, fname):
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import graph as G
        q = G.parse(text)
        p = Pou(q["name"], "FUNCTION_BLOCK", fname)
        p.graph = q
        st = p.st = Struct(q["name"], "fb")
        for k, n, t in q["vars"]:
            m = re.match(r"(\w+)(?:\s*:=\s*(.*))?$", t)
            st.add(n, ("e", m.group(1).upper()), tokens(m.group(2), fname) if m.group(2) else None,
                   {"IN": "VAR_INPUT", "OUT": "VAR_OUTPUT", "VAR": "VAR"}[k])
        for n in ("INIT_SQ", "ACK_EF"):
            st.add(n, ("e", "BOOL"), None, "VAR_INPUT")
        st.add("S_NO", ("e", "INT"), None, "VAR_OUTPUT")
        st.add("ERR_FLT", ("e", "BOOL"), None, "VAR_OUTPUT")
        for s in q["steps"]:
            x = Struct("step_%s_%s" % (q["name"], s["name"]), "type")
            x.add("X", ("e", "BOOL"), None, "")
            x.add("T", ("e", "TIME"), None, "")
            x.add("t0", ("e", "LREAL"), None, "")
            self.types[x.name.upper()] = x
            st.add(s["name"], ("s", x.name.upper()), None, "VAR")
        self.pous[q["name"].upper()] = p
        self.types[q["name"].upper()] = st

    # ---- C -------------------------------------------------------------------------------------------------------------
    def ctype(self, t):
        if t[0] == "e":
            return CT[t[1]]
        if t[0] == "s":
            if t[1] not in self.types:
                raise SclError("unknown data type %s" % t[1])
            return "struct " + self.types[t[1]].c
        return self.ctype(t[2])

    def cdecl(self, t, name, ptr=False):
        if t[0] == "a":
            n = "".join("[%d]" % (hi - lo + 1) for lo, hi in t[1])
            return "%s (*%s)%s" % (self.ctype(t), name, n) if ptr else "%s %s%s" % (self.ctype(t), name, n)
        return "%s %s%s" % (self.ctype(t), "*" if ptr else "", name)

    def to_c(self):
        done, order = set(), []

        def visit(u, path=()):
            if u in done:
                return
            if u in path:
                raise SclError("type %s contains itself" % u)
            for f in self.types[u].f.values():
                t = f["t"]
                while t[0] == "a":
                    t = t[2]
                if t[0] == "s":
                    if t[1] not in self.types:
                        raise SclError("%s.%s: unknown data type %s" % (self.types[u].name, f["name"], t[1]))
                    visit(t[1], path + (u,))
            done.add(u)
            if self.types[u] not in order:
                order.append(self.types[u])
        for u in list(self.types):
            visit(u)
        out = [PRE]
        for st in order:
            out.append("struct %s {" % st.c)
            for k in st.order:
                f = st.f[k]
                if f["sec"] in ("VAR_TEMP", "CONST"):
                    continue
                out.append("  %s;" % self.cdecl(f["t"], cfield(k), f["sec"] == "VAR_IN_OUT"))
            out.append("  uint8_t pad_;\n};")
        for d in self.dbs.values():
            d["c"] = "D_" + re.sub(r"\W", "_", d["name"]).lower()
            out.append("static %s;" % self.cdecl(d["t"], d["c"]))
        for p in self.pous.values():
            out.append(self.proto(p) + ";")
        g = Gen(self)
        for st in order:
            out.append("static void I_%s(struct %s *s) { memset(s, 0, sizeof *s);" % (st.c, st.c))
            for k in st.order:
                f = st.f[k]
                if f["sec"] in ("VAR_TEMP", "CONST", "VAR_IN_OUT"):
                    continue
                out += g.init("s->" + cfield(k), f["t"], f["init"], "%s.%s" % (st.name, f["name"]))
            out.append("}")
        for p in self.pous.values():
            out.append(g.pou(p))
        out.append("static void init_dbs(void) {")
        for d in self.dbs.values():
            out.append("  I_%s(&%s);" % (self.types[d["t"][1]].c, d["c"]))
            out += g.db(d)
        out.append("}")
        out.append("typedef struct { const char *n; void *p; } dbrow; static dbrow dbtab[] = {%s{0,0}};" %
                   "".join('{"%s",&%s},' % (d["name"].upper(), d["c"]) for d in self.dbs.values()))
        rows = []
        for st in order:
            for k in st.order:
                f = st.f[k]
                if f["sec"] in ("VAR_TEMP", "CONST", "VAR_IN_OUT"):
                    continue
                t = f["t"]
                rows.append('{"%s","%s",offsetof(struct %s,%s),sizeof(%s)},' % (st.c, k, st.c, cfield(k), self.ctype(t)))
        out.append("typedef struct { const char *s, *f; size_t off, size; } memrow; static memrow memtab[] = {%s{0,0,0,0}};" % "\n".join(rows))
        main = self.pous.get("MAIN")
        obs = [main] if main else [p for p in self.pous.values() if p.kind == "ORGANIZATION_BLOCK"]
        out.append(POST % "".join("%s();" % p.c for p in obs))
        self.lay = {st.c: st for st in order}
        return "\n".join(out)

    def proto(self, p):
        if p.kind == "FUNCTION_BLOCK":
            return "static void %s(struct %s *s)" % (p.c, p.st.c)
        args = []
        for k in p.st.order:
            f = p.st.f[k]
            if f["sec"] in ("VAR_INPUT", "VAR_OUTPUT", "VAR_IN_OUT"):
                ptr = f["sec"] != "VAR_INPUT" or f["t"][0] == "a"
                args.append(self.cdecl(f["t"], "l_" + cfield(k), ptr))
        return "static %s %s(%s)" % (self.ctype(p.ret) if p.ret else "void", p.c, ", ".join(args) or "void")


RUNTIME_RATE = 3.312e9                                                       # counts per s in the memory of RUNTIME, on the simulated CPU of 2027-01-01
PRE = "#define RUNTIME_RATE %r\n" % RUNTIME_RATE + r"""
#include <stdint.h>
#include <string.h>
#include <stddef.h>
#include <math.h>
#include <setjmp.h>
#include <stdio.h>
#pragma STDC FP_CONTRACT OFF
typedef struct { uint8_t max, len; char d[254]; } str_t;
static long scount_, pat_ = -1, pn_; static void *pp_; static char pv_[8];      /* a client write between two statements */
#define S_ do { if (scount_++ == pat_) memcpy(pp_, pv_, pn_); } while (0)
static double now_; static double cpu0_ = 1000.0; static double wall_; static jmp_buf jb_; static char trap_[200];
typedef struct { const char *b; int line; const char *k; long n; } note; static note notes_[400]; static int nnotes_;
static void warn_(const char *b, int l, const char *k) { for (int i = 0; i < nnotes_; i++) if (notes_[i].line == l && notes_[i].b == b && notes_[i].k == k) { notes_[i].n++; return; }
  if (nnotes_ < 400) notes_[nnotes_++] = (note){b, l, k, 1}; }
static const char w_ov[] = "integer overflow", w_div[] = "division by zero", w_conv[] = "conversion out of range";
static void trapf(const char *b, int l, const char *m, long i) { snprintf(trap_, sizeof trap_, "%s:%d: %s %ld", b, l, m, i); longjmp(jb_, 1); }
static inline long ix_(int64_t i, long lo, long hi, const char *b, int l) { if (i < lo || i > hi) trapf(b, l, "array index out of limits:", (long)i); return (long)i - lo; }
#define WRAP(n, T, LO, HI) static inline T n(int64_t v, const char *b, int l) { if (v < (LO) || v > (HI)) warn_(b, l, w_ov); return (T)v; }
WRAP(wr_SINT, int8_t, INT8_MIN, INT8_MAX) WRAP(wr_INT, int16_t, INT16_MIN, INT16_MAX) WRAP(wr_DINT, int32_t, INT32_MIN, INT32_MAX) WRAP(wr_LINT, int64_t, INT64_MIN, INT64_MAX)
WRAP(wr_USINT, uint8_t, 0, UINT8_MAX) WRAP(wr_UINT, uint16_t, 0, UINT16_MAX) WRAP(wr_UDINT, uint32_t, 0, UINT32_MAX) WRAP(wr_TIME, int32_t, INT32_MIN, INT32_MAX)
#define wr_ULINT(v,b,l) ((uint64_t)(v))
static inline int64_t div_(int64_t a, int64_t c, const char *b, int l) { if (!c) { warn_(b, l, w_div); return 0; } return a / c; }
static inline int64_t mod_(int64_t a, int64_t c, const char *b, int l) { if (!c) { warn_(b, l, w_div); return 0; } return a % c; }
static inline int64_t rnd_(double x, double lo, double hi, const char *b, int l) { double r = nearbyint(x); if (!(r >= lo && r <= hi)) { warn_(b, l, w_conv); return (int64_t)(lo < 0 ? lo : 0); } return (int64_t)r; }
static inline float b2f(uint32_t u) { float f; memcpy(&f, &u, 4); return f; }
static inline uint32_t f2b(float f) { uint32_t u; memcpy(&u, &f, 4); return u; }
static inline double b2d(uint64_t u) { double f; memcpy(&f, &u, 8); return f; }
static inline uint64_t d2b(double f) { uint64_t u; memcpy(&u, &f, 8); return u; }
#define LIM(T, n) static inline T n(T a, T x, T c) { return x < a ? a : x > c ? c : x; }
#define LIMN(T, n) static inline T n(T a, T x, T c) { return a != a ? a : c != c ? c : x < a ? a : x > c ? c : x; }
LIMN(float, limf) LIMN(double, limd) LIM(int64_t, limi)
/* RUNTIME's memory is no time but a count without sign in the place of an LReal; 0 gives 0 s; a memory ahead of now gives a huge time, never a negative one.
   Measured on the simulated CPU 1511-1 PN, 2027-01-01; the rate is that of the PC it ran on */
static inline double runtime_(double *m) { uint64_t t = (uint64_t)((cpu0_ + now_) * RUNTIME_RATE + 0.5), o; memcpy(&o, m, 8); memcpy(m, &t, 8); return o ? (double)(t - o) / RUNTIME_RATE : 0.0; }
static str_t str_(const char *c) { str_t s; memset(&s, 0, sizeof s); size_t n = strlen(c); if (n > 254) n = 254; s.max = 254; s.len = (uint8_t)n; memcpy(s.d, c, n); return s; }
static str_t cat_(str_t a, str_t b) { int n = b.len; if (a.len + n > 254) n = 254 - a.len; memcpy(a.d + a.len, b.d, n); a.len = (uint8_t)(a.len + n); return a; }
static uint8_t *sch_(str_t *s, int64_t i) { static uint8_t none; none = 0; return i >= 1 && i <= s->len ? (uint8_t *)s->d + i - 1 : &none; }
static int seq_(str_t a, str_t b) { return a.len == b.len && !memcmp(a.d, b.d, a.len); }
"""
# the simulator's calendar: 28 days in every month
DTL_SET = ("{ double t_ = %s; int64_t w_ = (int64_t)floor(t_), d_ = w_ / 86400, r_ = w_ %% 86400; %s.m_hour = r_ / 3600; %s.m_minute = r_ / 60 %% 60; %s.m_second = r_ %% 60;"
           " %s.m_nanosecond = (uint32_t)((t_ - w_) * 1e9); %s.m_weekday = (d_ + 1) %% 7 + 1; %s.m_day = d_ %% 28 + 1; %s.m_month = d_ / 28 %% 12 + 1; %s.m_year = 2024 + d_ / 336; }")
DTL_SEC = "((((x_.m_year - 2024) * 336.0 + (x_.m_month - 1) * 28 + x_.m_day - 1) * 24 + x_.m_hour) * 3600 + x_.m_minute * 60 + x_.m_second + x_.m_nanosecond * 1e-9)"
POST = r"""
void sim_poke(long at, void *p, const void *v, long n) { pat_ = at; pp_ = p; pn_ = n; memcpy(pv_, v, n); scount_ = 0; }
long sim_count(void) { return scount_; }
double *sim_now(void) { return &now_; }
double *sim_wall(void) { return &wall_; }
void sim_init(void) { init_dbs(); }
int sim_cycle(double dt, long n) { if (setjmp(jb_)) return 1; for (long i = 0; i < n; i++) { now_ += dt; wall_ += dt; %s } return 0; }
const char *sim_trap(void) { return trap_; }
int sim_db(int i, const char **n, void **p) { if (!dbtab[i].n) return 0; *n = dbtab[i].n; *p = dbtab[i].p; return 1; }
int sim_mem(int i, const char **s, const char **f, size_t *o, size_t *z) { if (!memtab[i].s) return 0; *s = memtab[i].s; *f = memtab[i].f; *o = memtab[i].off; *z = memtab[i].size; return 1; }
int sim_note(int i, const char **b, int *l, const char **k, long *n) { if (i >= nnotes_) return 0; *b = notes_[i].b; *l = notes_[i].line; *k = notes_[i].k; *n = notes_[i].n; return 1; }
void sim_clear(void) { nnotes_ = 0; }
"""


class Gen(Program):
    """statements and expressions of one block to C"""

    def __init__(self, pr):
        self.pr, self.types, self.pous, self.dbs = pr, pr.types, pr.pous, pr.dbs
        self.t, self.i, self.file, self.p = [], 0, "", None

    def note(self, msg):
        s = "%s:%d: %s" % (self.file, self.peek(-1)[2], msg)
        if s not in self.pr.notes:
            self.pr.notes.append(s)

    def at(self):
        return '"%s",%d' % (self.p.name if self.p else self.file, self.peek(-1)[2])

    # -- types ---------------------------------------------------------------------------------------------------------
    def conv(self, c, t, to, implicit=True):
        """the value c of type t as type `to` (an elementary type), as an assignment does it"""
        if t == to:
            return c
        if t[0] != "e" or to[0] != "e":
            if t[0] == to[0] == "s" and self.types[t[1]] is self.types[to[1]]:
                return c
            if t[0] == to[0] == "a" and self.ctype(t) == self.ctype(to):
                return c
            self.err("type %s where %s is wanted" % (t, to))
        a, b = t[1], to[1]
        if a == "NUM":
            if b in ("REAL", "LREAL"):
                return "((%s)%s)" % (CT[b], c)
            if b in RANK or b == "TIME" or b in BITS:
                return "((%s)%s)" % (CT[b], c)
            self.err("number where %s is wanted" % b)
        if a == "FNUM":
            if b in ("REAL", "LREAL"):
                return "((%s)%s)" % (CT[b], c)
            self.err("real number where %s is wanted" % b)
        if b in ("REAL", "LREAL") and (a in RANK or a in ("REAL", "LREAL")):
            if (a == "LREAL" and b == "REAL") or (a in RANK and RANK[a] > 2 and b == "REAL") or (a in RANK and RANK[a] > 3):
                self.err("no implicit conversion %s to %s" % (a, b))
            return "((%s)%s)" % (CT[b], c)
        if a in RANK and b in RANK:
            if RANK[a] > RANK[b] or (RANK[a] == RANK[b] and a != b) or (not a.startswith("U") and b.startswith("U")):
                self.err("no implicit conversion %s to %s" % (a, b))
            return "((%s)%s)" % (CT[b], c)
        if a in BITS and b in BITS and BITS[a] <= BITS[b]:
            return "((%s)%s)" % (CT[b], c)
        m = re.fullmatch(r'str_\("(\\?.)"\)', c)
        if (a, b) == ("STRING", "CHAR") and m:                       # 'x' is a character where one is wanted
            return "((uint8_t)%d)" % ord(m.group(1)[-1])
        if {a, b} == {"CHAR", "STRING"}:
            self.err("Char and String")
        self.err("no implicit conversion %s to %s" % (a, b))

    def common(self, a, b):
        """the type two operands meet in"""
        x, y = a[1], b[1]
        if a[0] != "e" or b[0] != "e":
            self.err("structure in an expression")
        if x == y:
            return a
        if x == "NUM":
            return b
        if y == "NUM":
            return a
        if x == "FNUM":
            return b if y in ("REAL", "LREAL") else ("e", "FNUM") if y == "FNUM" else ("e", "REAL")
        if y == "FNUM":
            return self.common(b, a)
        if "LREAL" in (x, y):
            return ("e", "LREAL")
        if "REAL" in (x, y):
            return ("e", "REAL")
        if x in RANK and y in RANK:
            return a if RANK[x] >= RANK[y] else b
        if x in BITS and y in BITS:
            return a if BITS[x] >= BITS[y] else b
        self.err("types %s and %s in one operation" % (x, y))

    # -- references ----------------------------------------------------------------------------------------------------
    def ref(self):
        k = self.take()
        if k[0] == "loc":
            nm = k[3][1:].strip('"').lower()
            if self.p.ret is not None and nm == self.p.name.lower() and nm not in self.p.st.f:
                c, t = "ret_", self.p.ret
            else:
                f = self.p.st.f.get(nm)
                if f is None:
                    self.i -= 1
                    self.err("%s is not declared" % k[3])
                t, sec = f["t"], f["sec"]
                if sec in ("VAR_TEMP", "CONST"):
                    c = "l_" + cfield(nm)
                elif self.p.kind == "FUNCTION_BLOCK":
                    c = "s->" + cfield(nm)
                    if sec == "VAR_IN_OUT":
                        c = "(*%s)" % c
                else:
                    c = "l_" + cfield(nm)
                    if sec != "VAR_INPUT" or t[0] == "a":
                        c = "(*%s)" % c
        else:
            u = k[3].strip('"').upper()
            if u not in self.dbs:
                self.i -= 1
                self.err("%s: no such data block (PLC tags are not supported)" % k[3])
            c, t = self.dbs[u]["c"], self.dbs[u]["t"]
        return self.tail(c, t)

    def tail(self, c, t):
        while True:
            if self.peek()[1] == "[":
                if t == ("e", "STRING"):                    # one character, 1 = the first; past the length: $00, a write is lost
                    self.take()
                    x, xt = self.expr()
                    if xt[0] != "e" or (xt[1] not in RANK and xt[1] != "NUM"):
                        self.err("index of type %s" % xt[1])
                    self.take("]")
                    c, t = "(*sch_(&(%s),%s))" % (c, x), ("e", "CHAR")
                    continue
                if t[0] != "a":
                    self.err("index on something that is no array")
                self.take()
                for n, (lo, hi) in enumerate(t[1]):
                    if n:
                        self.take(",")
                    x, xt = self.expr()
                    if xt[0] != "e" or (xt[1] not in RANK and xt[1] != "NUM"):
                        self.err("index of type %s" % xt[1])
                    c += "[ix_(%s,%d,%d,%s)]" % (x, lo, hi, self.at())
                self.take("]")
                t = t[2]
            elif self.peek()[1] == "." and t[0] == "s" and self.peek(1)[0] in ("name", "glob"):
                st = self.types[t[1]]
                nm = self.peek(1)[3].strip('"').lower()
                if nm not in st.f:
                    if st.kind == "timer" and nm in ("ton", "tof", "tp"):
                        return c, t
                    self.i += 1
                    self.err("%s has no %s" % (st.name, nm))
                self.i += 2
                c, t = c + "." + cfield(nm), st.f[nm]["t"]
            else:
                return c, t

    # -- expressions ---------------------------------------------------------------------------------------------------
    def expr(self):
        c, t = self.xor()
        while self.peek()[1] == "OR":
            self.take()
            c, t = self.bit(c, t, "|", *self.xor())
        return c, t

    def xor(self):
        c, t = self.conj()
        while self.peek()[1] == "XOR":
            self.take()
            c, t = self.bit(c, t, "^", *self.conj())
        return c, t

    def conj(self):
        c, t = self.eq()
        while self.peek()[1] in ("AND", "&"):
            self.take()
            c, t = self.bit(c, t, "&", *self.eq())
        return c, t

    def bit(self, c, t, op, c2, t2):
        r = self.common(t, t2)
        if r[1] != "BOOL" and r[1] not in BITS:
            self.err("%s on %s" % (op, r[1]))
        return "(%s %s %s)" % (self.conv(c, t, r), op, self.conv(c2, t2, r)), r

    def eq(self):
        c, t = self.rel()
        while self.peek()[1] in ("=", "<>"):
            op = {"=": "==", "<>": "!="}[self.take()[1]]
            c, t = self.compare(c, t, op, *self.rel())
        return c, t

    def rel(self):
        c, t = self.add()
        while self.peek()[1] in ("<", ">", "<=", ">="):
            op = self.take()[1]
            c, t = self.compare(c, t, op, *self.add())
        return c, t

    def compare(self, c, t, op, c2, t2):
        r = self.common(t, t2)
        if r[1] == "STRING":
            return "(%sseq_(%s,%s))" % ("" if op == "==" else "!", c, c2), ("e", "BOOL")
        if r[1] not in ("NUM", "FNUM"):
            c, c2 = self.conv(c, t, r), self.conv(c2, t2, r)
        return "((uint8_t)(%s %s %s))" % (c, op, c2), ("e", "BOOL")

    def arith(self, c, t, op, c2, t2):
        r = self.common(t, t2)
        if r[1] in ("REAL", "LREAL"):
            return "((%s)(%s %s %s))" % (CT[r[1]], self.conv(c, t, r), op, self.conv(c2, t2, r)), r
        if r[1] == "FNUM":
            return "(%s %s %s)" % (c, op, c2), r
        if r[1] == "NUM":
            return "(%s %s %s)" % (c, op, c2) if op != "/" else "div_(%s,%s,%s)" % (c, c2, self.at()), r
        if r[1] in BITS or r[1] in ("BOOL", "STRING", "CHAR"):
            self.err("%s on %s" % (op, r[1]))
        x = "div_(%s,%s,%s)" % (c, c2, self.at()) if op == "/" else "mod_(%s,%s,%s)" % (c, c2, self.at()) if op == "%" else "(int64_t)%s %s (int64_t)%s" % (c, op, c2)
        return "wr_%s(%s,%s)" % (r[1], x, self.at()), r

    def add(self):
        c, t = self.mul()
        while self.peek()[1] in ("+", "-"):
            op = self.take()[1]
            c, t = self.arith(c, t, op, *self.mul())
        return c, t

    def mul(self):
        c, t = self.power()
        while self.peek()[1] in ("*", "/", "MOD"):
            op = self.take()[1]
            c, t = self.arith(c, t, "%" if op == "MOD" else op, *self.power())
        return c, t

    def power(self):                                                 # as TIA V21: a sign binds tighter, -x ** 2 is (-x) ** 2 (measured, 2026-12-27)
        c, t = self.un()
        if self.peek()[1] == "**":
            self.take()
            c2, t2 = self.un()
            r = t if t[1] in ("REAL", "LREAL") else ("e", "REAL")
            return "((%s)pow(%s,%s))" % (CT[r[1]], c, c2), r
        return c, t

    def un(self):
        k = self.peek()
        if k[1] == "-":
            self.take()
            c, t = self.un()
            return ("(-%s)" % c if t[1] not in RANK else "wr_%s(-(int64_t)%s,%s)" % (t[1], c, self.at())), t
        if k[1] == "+":
            self.take()
            return self.un()
        if k[1] == "NOT":
            self.take()
            c, t = self.un()
            if t[1] == "BOOL":
                return "((uint8_t)!%s)" % c, t
            if t[1] in BITS:
                return "((%s)~%s)" % (CT[t[1]], c), t
            self.err("NOT on %s" % t[1])
        return self.atom()

    def atom(self):
        k = self.peek()
        if k[1] == "(":
            self.take()
            c, t = self.expr()
            self.take(")")
            return "(%s)" % c, t
        if k[0] in ("int", "real", "typed", "str"):
            self.take()
            return self.lit(k)
        if k[1] in ("TRUE", "FALSE"):
            self.take()
            return ("1" if k[1] == "TRUE" else "0"), ("e", "BOOL")
        if k[0] == "loc":
            return self.ref()
        if k[0] == "glob":
            if self.peek(1)[1] == "(" and k[3].strip('"').upper() in self.pous:
                return self.fc(k[3].strip('"').upper())
            return self.ref()
        if k[0] == "name" and self.peek(1)[1] == "(":
            return self.builtin()
        self.err("unexpected " + (k[3] or "end"))

    def lit(self, k):
        v = k[1].replace("_", "") if k[0] != "str" else k[1]
        if k[0] == "int":
            return v + ("LL" if int(v) > 2147483647 else ""), ("e", "NUM")
        if k[0] == "real":
            return v, ("e", "FNUM")
        if k[0] == "str":
            s = re.sub(r"\$(.)", r"\1", v[1:-1])
            return 'str_("%s")' % s.replace("\\", "\\\\").replace('"', '\\"'), ("e", "STRING")
        pre, x = v.split("#", 1)
        if pre in BITS and "#" in x:
            b, x = x.split("#")
            return "((%s)0x%XULL)" % (CT[pre], int(x, int(b))), ("e", pre)
        if pre in ("16", "2", "8"):
            n = int(x, int(pre))
            return "0x%XULL" % n, ("e", "WORD" if n <= 0xFFFF else "DWORD" if n <= 0xFFFFFFFF else "LWORD")
        if pre in ("T", "TIME"):
            ms, unit = 0.0, {"D": 864e5, "H": 36e5, "M": 6e4, "S": 1e3, "MS": 1.0}
            for a, b in re.findall(r"([\d.]+)(MS|D|H|M|S)", x):
                ms += float(a) * unit[b]
            return "((int32_t)%d)" % (-ms if x.startswith("-") else ms), ("e", "TIME")
        if pre in CT:
            if pre == "BOOL":
                return ("1" if x in ("1", "TRUE") else "0"), ("e", "BOOL")
            return "((%s)%s)" % (CT[pre], x), ("e", pre)
        self.err("literal " + k[3])

    def args(self):
        """( a := x, b => y ) -> list of (NAME or None, op, token position)"""
        self.take("(")
        out = []
        while not self.opt(")"):
            nm = None
            op = ":="
            if self.peek()[0] in ("name", "glob") and self.peek(1)[1] in (":=", "=>"):
                nm = self.take()[3].strip('"').lower()
                op = self.take()[1]
            out.append((nm, op) + self.expr())
            self.opt(",")
        return out

    def builtin(self):
        if self.peek()[1] in ("RD_LOC_T", "RD_SYS_T"):
            save, self.o = self.o, []
            self.time_call()
            c, self.o = " ".join(self.o), save
            return "({ %s (int16_t)0; })" % c, ("e", "INT")
        n = self.take()[1]
        a = self.args()
        v = {(x[0] or "#%d" % i): (x[2], x[3]) for i, x in enumerate(a)}
        c0, t0 = (a[0][2], a[0][3]) if a else ("", None)
        if n == "RUNTIME":
            if t0 != ("e", "LREAL"):
                self.err("RUNTIME: only with an LReal memory")
            return "runtime_(&%s)" % c0, ("e", "LREAL")
        if n in FN1:
            r = t0 if t0[1] in ("REAL", "LREAL") else ("e", "REAL")
            return "((%s)%s(%s))" % (CT[r[1]], FN1[n], self.conv(c0, t0, r)), r
        if n == "ABS":
            if t0[1] in ("REAL", "LREAL", "FNUM"):
                return ("fabsf(%s)" if t0[1] == "REAL" else "fabs(%s)") % c0, t0
            return "wr_%s(%s < 0 ? -(int64_t)%s : (int64_t)%s,%s)" % (t0[1], c0, c0, c0, self.at()), t0
        if n in ("MIN", "MAX", "LIMIT"):
            if n == "LIMIT":
                vs = [v[k] if k in v else v["#%d" % i] for i, k in enumerate(("mn", "in", "mx"))]
            else:
                vs = [(x[2], x[3]) for x in a]
            r = vs[0][1]
            for x in vs[1:]:
                r = self.common(r, x[1])
            if r[1] == "FNUM":
                r = ("e", "REAL")
            cs = [self.conv(x, t, r) if r[1] != "NUM" else x for x, t in vs]
            f = {"REAL": "limf", "LREAL": "limd"}.get(r[1], "limi")
            ct = CT.get(r[1], "int64_t")
            if n == "LIMIT":
                return "((%s)%s(%s))" % (ct, f, ",".join(cs)), r
            c = cs[0]
            for x in cs[1:]:
                c = "({ %s a_ = %s, b_ = %s; b_ %s a_ || b_ != b_ ? b_ : a_; })" % (ct, c, x, "<" if n == "MIN" else ">")
            return c, r
        if n == "SEL":
            g, x, y = (v[k] if k in v else v["#%d" % i] for i, k in enumerate(("g", "in0", "in1")))
            r = self.common(x[1], y[1]) if x[1][0] == "e" else x[1]
            if r[1] in ("NUM", "FNUM"):
                return "(%s ? %s : %s)" % (g[0], y[0], x[0]), r
            return "(%s ? %s : %s)" % (g[0], self.conv(y[0], y[1], r), self.conv(x[0], x[1], r)), r
        if n in ("SHL", "SHR"):
            return "((%s)(%s %s %s))" % (CT[t0[1]], c0, "<<" if n == "SHL" else ">>", a[1][2]), t0
        if n in ("ROUND", "TRUNC", "CEIL", "FLOOR"):
            f = {"ROUND": "nearbyint", "TRUNC": "trunc", "CEIL": "ceil", "FLOOR": "floor"}[n]
            return "((int32_t)rnd_(%s(%s),-2147483648.0,2147483647.0,%s))" % (f, c0, self.at()), ("e", "DINT")
        if n == "CONCAT":
            c = c0
            for x in a[1:]:
                c = "cat_(%s,%s)" % (c, x[2])
            return c, ("e", "STRING")
        if n == "LEN":
            return "((int16_t)%s.len)" % c0, ("e", "INT")
        m = re.match(r"([A-Z]+)_TO_([A-Z]+)$", n)
        if m and m.group(1) in CT and m.group(2) in CT:
            return self.x_to_y(m.group(1), m.group(2), c0, t0)
        if n in ("T_ADD", "T_SUB") and t0 == ("s", "DTL"):
            return "({ %s x_ = %s; %s x_; })" % (self.pr.ctype(t0), c0, DTL_SET % (("%s %s (%s) / 1000.0" % (DTL_SEC, "+-"[n == "T_SUB"], a[1][2]),) + ("x_",) * 8)), t0
        self.err("instruction %s is not supported" % n)

    def x_to_y(self, a, b, c, t):
        if t[1] != a:
            c = self.conv(c, t, ("e", a))
        r = ("e", b)
        lims = {"SINT": (-128, 127), "INT": (-32768, 32767), "DINT": (-2147483648, 2147483647), "LINT": (-9.2e18, 9.2e18), "USINT": (0, 255),
                "UINT": (0, 65535), "UDINT": (0, 4294967295), "ULINT": (0, 9.2e18), "TIME": (-2147483648, 2147483647)}
        if a in ("REAL", "LREAL"):
            if b in lims:
                return "((%s)rnd_(%s,%.1f,%.1f,%s))" % (CT[b], c, lims[b][0], lims[b][1], self.at()), r
            if (a, b) == ("REAL", "DWORD"):
                return "f2b(%s)" % c, r
            if (a, b) == ("LREAL", "LWORD"):
                return "d2b(%s)" % c, r
            if b in ("REAL", "LREAL"):
                return "((%s)%s)" % (CT[b], c), r
            self.err("%s_TO_%s" % (a, b))
        if b in ("REAL", "LREAL"):
            if a == "DWORD" and b == "REAL":
                return "b2f(%s)" % c, r
            if a == "LWORD" and b == "LREAL":
                return "b2d(%s)" % c, r
            return "((%s)%s)" % (CT[b], c), r
        if "STRING" in (a, b):
            self.err("%s_TO_%s is not supported" % (a, b))
        if a in BITS or b in BITS or a == "BOOL" or a == "CHAR" or b == "CHAR":        # bit pattern
            return "((%s)%s)" % (CT[b], c), r
        return "wr_%s(%s,%s)" % (b, c, self.at()), r

    def fc(self, u):
        """call of a function: an expression"""
        p = self.pous[u]
        self.take()
        a = {}
        for i, (nm, op, c, t) in enumerate(self.args()):
            a[nm] = (c, t)
        cs = []
        ins = [p.st.f[k] for k in p.st.order if p.st.f[k]["sec"] in ("VAR_INPUT", "VAR_OUTPUT", "VAR_IN_OUT")]
        if None in a and len(ins) == 1:
            a[ins[0]["name"].lower()] = a.pop(None)
        dummy = 0
        for f in ins:
            k = f["name"].lower()
            if k not in a:
                if f["sec"] == "VAR_OUTPUT":
                    cs.append("&(%s){0}" % self.ctype(f["t"]))
                    dummy += 1
                    continue
                self.err("%s: parameter %s is missing" % (p.name, f["name"]))
            c, t = a.pop(k)
            if f["sec"] == "VAR_INPUT" and f["t"][0] != "a":
                cs.append(self.conv(c, t, f["t"]))
            else:
                if t != f["t"] and self.ctype(t) != self.ctype(f["t"]):
                    self.err("%s: %s has another type" % (p.name, f["name"]))
                cs.append("&" + c)
        if a:
            self.err("%s has no parameter %s" % (p.name, ", ".join(map(str, a))))
        return "%s(%s)" % (p.c, ", ".join(cs)), p.ret or ("e", "VOID")

    # -- statements ----------------------------------------------------------------------------------------------------
    def block(self, ends):
        while self.peek()[1] not in ends:
            if self.peek()[0] == "eof":
                self.err("%s expected" % " / ".join(ends))
            if self.pr.midwrite:
                self.o.append("S_;")
            self.stmt()

    def cond(self):
        c, t = self.expr()
        if t[1] != "BOOL":
            self.err("condition of type %s" % t[1])
        return c

    def assign(self, c, t, x, xt):
        if t[0] == "a":
            if xt[0] != "a":
                self.err("array expected")
            self.o.append("memcpy(&%s, &%s, sizeof %s);" % (c, x, c))
        else:
            self.o.append("%s = %s;" % (c, self.conv(x, xt, t)))

    def stmt(self):
        k = self.peek()
        w = k[1]
        o = self.o
        if w == ";":
            self.take()
        elif w == "REGION":
            ln = self.take()[2]
            while self.peek()[2] == ln:
                self.i += 1
            self.block(("END_REGION",))
            self.take()
            self.opt(";")
        elif w == "IF":
            self.take()
            o.append("if (%s) {" % self.cond())
            self.take("THEN")
            self.block(("ELSIF", "ELSE", "END_IF"))
            while self.opt("ELSIF"):
                o.append("} else if (%s) {" % self.cond())
                self.take("THEN")
                self.block(("ELSIF", "ELSE", "END_IF"))
            if self.opt("ELSE"):
                o.append("} else {")
                self.block(("END_IF",))
            self.take("END_IF")
            o.append("}")
        elif w == "CASE":
            self.take()
            c, t = self.expr()
            self.take("OF")
            o.append("{ int64_t c_ = %s; if (0) {" % c)
            while self.peek()[1] not in ("ELSE", "END_CASE"):
                lab = []
                while True:
                    a = self.label()
                    lab.append("(c_ >= %s && c_ <= %s)" % (a, self.label()) if self.opt("..") else "c_ == %s" % a)
                    if not self.opt(","):
                        break
                self.take(":")
                o.append("} else if (%s) {" % " || ".join(lab))
                while not self.is_label() and self.peek()[1] not in ("ELSE", "END_CASE"):
                    if self.pr.midwrite:
                        self.o.append("S_;")
                    self.stmt()
            if self.opt("ELSE"):
                self.opt(":")
                o.append("} else {")
                self.block(("END_CASE",))
            self.take("END_CASE")
            o.append("} }")
        elif w == "FOR":
            self.take()
            v, vt = self.ref()
            self.take(":=")
            a = self.expr()[0]
            self.take("TO")
            b = self.expr()[0]
            st = self.expr()[0] if self.opt("BY") else "1"
            self.take("DO")
            o.append("{ int64_t e_ = %s, d_ = %s; for (int64_t i_ = %s; d_ > 0 ? i_ <= e_ : i_ >= e_; i_ += d_) { %s = (%s)i_;" % (b, st, a, v, CT[vt[1]]))
            self.block(("END_FOR",))
            self.take()
            o.append("} }")
        elif w == "WHILE":
            self.take()
            o.append("for (long g_ = 0; %s; g_++) { if (g_ > 10000000) trapf(%s,\"WHILE runs away\",g_);" % (self.cond(), self.at()))
            self.take("DO")
            self.block(("END_WHILE",))
            self.take()
            o.append("}")
        elif w == "REPEAT":
            self.take()
            o.append("do {")
            self.block(("UNTIL",))
            self.take()
            o.append("} while (!(%s));" % self.cond())
            self.opt(";")
            self.take("END_REPEAT")
        elif w in ("RETURN", "EXIT", "CONTINUE"):
            self.take()
            o.append({"RETURN": "goto end_;", "EXIT": "break;", "CONTINUE": "continue;"}[w])
        elif k[0] == "name" and w in ("RD_LOC_T", "RD_SYS_T"):
            self.time_call()
        elif k[0] == "glob" and self.peek(1)[1] == "(" and k[3].strip('"').upper() in self.pous:
            c, t = self.fc(k[3].strip('"').upper())
            o.append(c + ";")
        elif k[0] in ("loc", "glob"):
            c, t = self.ref()
            nx = self.peek()[1]
            if nx == "(" or (nx == "." and t[0] == "s"):
                kind = None
                if nx == ".":
                    self.take()
                    kind = self.take()[1]
                self.call(c, t, kind)
            elif nx in ("+=", "-=", "*=", "/="):
                self.take()
                x, xt = self.expr()
                self.assign(c, t, *self.arith(c, t, nx[0], x, xt))
            else:
                self.take(":=")
                self.assign(c, t, *self.expr())
        else:
            self.err("statement expected, got " + k[3])

    def label(self):
        neg = self.opt("-")
        k = self.take()
        if k[0] == "loc":
            return "l_" + cfield(k[3][1:].lower())
        if k[0] != "int":
            self.i -= 1
            self.err("CASE label")
        return ("-" if neg else "") + k[1]

    def is_label(self):
        i = 1 if self.peek()[1] == "-" else 0
        return self.peek(i)[0] in ("int", "loc") and self.peek(i + 1)[1] in (":", ",", "..")

    def time_call(self):
        self.take()
        self.take("(")
        while not self.opt(")"):
            self.take()
            self.take("=>")
            c, t = self.ref()
            self.o.append(DTL_SET % (("wall_",) + (c,) * 8))
            self.opt(",")

    def call(self, c, t, kind):
        st = self.types.get(t[1]) if t[0] == "s" else None
        if st is None or st.kind not in ("fb", "timer", "trig"):
            self.err("call of something that is no function block")
        back, inout = [], []
        for nm, op, x, xt in self.args():
            f = st.f.get(nm)
            if f is None:
                self.err("%s has no %s" % (st.name, nm))
            m = c + "." + cfield(nm)
            if op == "=>":
                back.append((x, xt, m, f["t"]))
            elif f["sec"] == "VAR_IN_OUT" and f["t"][0] == "e" and f["t"][1] != "STRING":
                n = len(inout)                                  # an elementary in-out of an FB: copied in at the call, back at its end
                y = self.ctype(f["t"])
                inout.append("*oa%d_ = io%d_;" % (n, n))
                self.o.append("{ %s *oa%d_ = &%s; %s io%d_ = *oa%d_; %s = &io%d_;" % (y, n, x, y, n, n, m, n))
            elif f["sec"] == "VAR_IN_OUT":
                self.o.append("%s = &%s;" % (m, x))
            else:
                self.assign(m, f["t"], x, xt)
        if st.kind == "timer":
            ty = {"TON": 0, "TOF": 1, "TP": 2}[kind] if kind else TIMERS[st.name]
            self.o.append("""{ struct %s *q_ = &%s; double e_; uint8_t in_ = q_->m_in;
 if (%d == 0) { if (!in_) { q_->m_act = 0; q_->m_et = 0; q_->m_q = 0; } else { if (!q_->m_act) { q_->m_act = 1; q_->m_t0 = now_; } e_ = (now_ - q_->m_t0) * 1000.0 + 1e-6; q_->m_q = e_ >= q_->m_pt; q_->m_et = q_->m_q ? q_->m_pt : (int32_t)e_; } }
 else if (%d == 1) { if (in_) { q_->m_act = 0; q_->m_et = 0; q_->m_q = 1; } else if (q_->m_q) { if (!q_->m_act) { q_->m_act = 1; q_->m_t0 = now_; } e_ = (now_ - q_->m_t0) * 1000.0 + 1e-6; if (e_ >= q_->m_pt) { q_->m_q = 0; q_->m_et = q_->m_pt; } else q_->m_et = (int32_t)e_; } }
 else { if (in_ && !q_->m_old && !q_->m_q) { q_->m_q = 1; q_->m_t0 = now_; } if (q_->m_q) { e_ = (now_ - q_->m_t0) * 1000.0 + 1e-6; if (e_ >= q_->m_pt) { q_->m_q = 0; q_->m_et = q_->m_pt; } else q_->m_et = (int32_t)e_; } else if (!in_) q_->m_et = 0; q_->m_old = in_; } }""" % (st.c, c, ty, ty))
        elif st.kind == "trig":
            self.o.append("%s.m_q = %s; %s.m_old = %s.m_clk;" % (c, ("%s.m_clk && !%s.m_old" if st.name == "R_TRIG" else "!%s.m_clk && %s.m_old") % (c, c), c, c))
        else:
            self.o.append("%s(&%s);" % (self.pous[st.name.upper()].c, c))
        self.o += [w + " }" for w in reversed(inout)]
        for x, xt, m, mt in back:
            self.assign(x, xt, m, mt)

    # -- blocks and start values ---------------------------------------------------------------------------------------
    def pou(self, p):
        self.p, self.file, self.o = p, p.file, []
        o = self.o
        o.append(self.pr.proto(p) + " {")
        if p.graph:
            self.graph_body(p)
            o.append("}")
            return "\n".join(o)
        if p.ret:
            o.append("%s; memset(&ret_, 0, sizeof ret_);" % self.cdecl(p.ret, "ret_"))
        for k in p.st.order:
            f = p.st.f[k]
            loc = f["sec"] in ("VAR_TEMP", "CONST") or (p.kind != "FUNCTION_BLOCK" and f["sec"] == "VAR")
            if loc:
                n = "l_" + cfield(k)
                o.append("%s; memset(&%s, 0, sizeof %s);" % (self.cdecl(f["t"], n), n, n))
                o += self.init(n, f["t"], f["init"], f["name"])
        self.t, self.i = p.body, 0
        while self.peek()[0] != "eof":
            if self.pr.midwrite:
                self.o.append("S_;")
            self.stmt()
        o.append("goto end_; end_: return%s; }" % (" ret_" if p.ret else ""))
        return "\n".join(o)

    def graph_body(self, p):
        o, q = self.o, p.graph
        idx = {s["name"].lower(): n + 1 for n, s in enumerate(q["steps"])}
        X = lambda n: "s->" + cfield(q["steps"][n]["name"].lower())
        enter = lambda n: "s->m_s_no = %d; %s.m_x = 1; %s.m_t0 = now_; %s.m_t = 0;" % (n + 1, X(n), X(n), X(n))

        def cond(txt):
            self.t, self.i = tokens(re.sub(r"\bNOT\s+(#[\w.]+|\"[^\"]+\"[\w.]*)", r"(NOT \1)", txt), p.file), 0
            c = self.cond()
            if self.peek()[0] != "eof":
                self.err("condition: " + txt)
            return c
        o.append("if (s->m_s_no == 0 || s->m_init_sq) { s->m_err_flt = 0;")
        for n in range(len(q["steps"])):
            o.append("%s.m_x = 0;" % X(n))
        o.append(enter(0) + " } else { if (s->m_ack_ef) s->m_err_flt = 0; int go_ = 0;")
        for n, s in enumerate(q["steps"]):
            o.append("%sif (s->m_s_no == %d) { %s.m_t = (int32_t)((now_ - %s.m_t0) * 1000.0 + 1e-6);" % ("" if n == 0 else "else ", n + 1, X(n), X(n)))
            if s.get("sup"):
                o.append("if (%s) s->m_err_flt = 1;" % cond(s["sup"]))
            o.append("if (!s->m_err_flt) {")
            for t in q["trans"]:
                if t["from"] == s["name"]:
                    o.append("if (!go_ && %s) go_ = %d;" % (cond(t["cond"]), idx[t["to"].lower()]))
            o.append("} if (go_) %s.m_x = 0; }" % X(n))
        o.append("switch (go_) {")
        for n in range(len(q["steps"])):
            o.append("case %d: %s break;" % (n + 1, enter(n)))
        o.append("} }")
        ns = {}
        for n, s in enumerate(q["steps"]):
            for a, op in s["actions"]:
                self.t, self.i = tokens(op, p.file), 0
                c, t = self.ref()
                if a.upper() == "N":
                    ns.setdefault(c, []).append(n + 1)
                elif a.upper() in ("S", "R"):
                    o.append("if (s->m_s_no == %d) %s = %d;" % (n + 1, c, a.upper() == "S"))
                else:
                    raise SclError("%s: action %s is not supported" % (p.file, a))
        for c, l in ns.items():
            o.append("%s = %s;" % (c, " || ".join("s->m_s_no == %d" % n for n in l)))

    def init(self, c, t, tk, what):
        """C lines that set c (memory already zero) to its start value"""
        out = []
        if t[0] == "s":
            out.append("I_%s(&%s);" % (self.types[t[1]].c, c))
        elif t[0] == "a" and t[2][0] == "s":
            n = len(t[1])
            loop = "".join("for (int x%d = 0; x%d < %d; x%d++) " % (d, d, hi - lo + 1, d) for d, (lo, hi) in enumerate(t[1]))
            out.append("%sI_%s(&%s%s);" % (loop, self.types[t[2][1]].c, c, "".join("[x%d]" % d for d in range(n))))
        elif t == ("e", "STRING"):
            out.append("%s.max = 254;" % c)
        if tk:
            save = (self.t, self.i, self.p, self.file)
            self.t, self.i = tk, 0
            self.p = self.p if tk is not None and self.p else None
            if t[0] == "a":
                vals = []
                self.listing(vals, t[2])
                sizes = [hi - lo + 1 for lo, hi in t[1]]
                if len(vals) > math.prod(sizes):
                    raise SclError("%s: %d start values for %d elements" % (what, len(vals), math.prod(sizes)))
                for n, v in enumerate(vals):
                    ixs, r = [], n
                    for z in reversed(sizes):
                        ixs.append(r % z)
                        r //= z
                    out.append("%s%s = %s;" % (c, "".join("[%d]" % x for x in reversed(ixs)), v))
            else:
                x, xt = self.expr()
                out.append("%s = %s;" % (c, self.conv(x, xt, t)))
            self.t, self.i, self.p, self.file = save
        return out

    def listing(self, vals, t):
        self.take("[")
        while not self.opt("]"):
            if self.peek()[1] == "[":
                self.listing(vals, t)
            elif self.peek()[0] == "int" and self.peek(1)[1] == "(":
                n = int(self.take()[1])
                self.take("(")
                x, xt = self.expr()
                self.take(")")
                vals += [self.conv(x, xt, t)] * n
            else:
                x, xt = self.expr()
                vals.append(self.conv(x, xt, t))
            self.opt(",")

    def db(self, d):
        self.p, self.file, self.t, self.i, self.o = None, d["file"], d["init"], 0, []
        st = self.types[d["t"][1]]
        while self.peek()[0] != "eof":
            if self.opt(";"):
                continue
            k = self.take()
            nm = k[3].strip('"').lower()
            if nm not in st.f:
                self.i -= 1
                self.err("%s has no %s" % (d["name"], k[3]))
            c, t = self.tail(d["c"] + "." + cfield(nm), st.f[nm]["t"])
            self.take(":=")
            if t[0] == "a":
                self.o += self.init(c, t, self.init_tokens(), nm)
            else:
                self.assign(c, t, *self.expr())
        return self.o


def cc(out, src, sdk=None):
    env = dict(os.environ, SDKROOT=str(sdk)) if sdk else None
    return subprocess.run([os.environ.get("CC", "cc"), "-O2", "-std=gnu11", "-w", "-ffp-contract=off", "-shared", "-fPIC", "-o", str(out), str(src), "-lm"], capture_output=True, text=True, env=env)


def compiled(out, src):
    """macOS: a new SDK beside an older linker ("unknown architecture" in a .tbd file) breaks every link; then the older SDKs are tried, newest first"""
    r = cc(out, src)
    if r.returncode and sys.platform == "darwin" and "SDKROOT" not in os.environ and ".tbd" in r.stderr:
        sdks = [p for p in pathlib.Path("/Library/Developer/CommandLineTools/SDKs").glob("MacOSX*.*.sdk") if re.fullmatch(r"MacOSX[\d.]+\.sdk", p.name)]
        for s in sorted(sdks, key=lambda p: [int(x) for x in p.name[6:-4].split(".")], reverse=True):
            o = cc(out, src, s)
            if not o.returncode:
                os.environ["SDKROOT"] = str(s)                       # for the next programs of this run
                return o
    return r


def compiler_works(d):
    f = d / ("empty.%d.c" % os.getpid())
    f.write_text("int sim_empty(void) { return 0; }\n")
    try:
        return compiled(f.with_suffix(".tmp"), f).returncode == 0
    finally:
        f.unlink(); f.with_suffix(".tmp").unlink(missing_ok=True)


# the number in the file name of every Sim's own library. It was id(self): the id of a Sim that is gone comes again, macOS then gave the new
# Sim the old library in memory, its clock running on (5 of 240 in one process)
COUNT = itertools.count()


class Sim:
    def __init__(self, src, dt=0.1, patch=None, skip=(), midwrite=False):
        src = [src] if isinstance(src, (str, pathlib.Path)) else list(src)
        files = []
        for p in map(pathlib.Path, src):
            files += sorted(f for f in p.iterdir() if f.suffix in (".scl", ".graph", ".awl", ".s7dcl", ".xml")) if p.is_dir() else [p]
        left = [f.name for f in files if f.suffix not in (".scl", ".graph")]
        files = [f for f in files if f.suffix in (".scl", ".graph") and f.name not in skip]
        self.dt = dt
        pr = self.pr = Program(files, patch, midwrite)
        if left:
            pr.notes.append("left out (no translator): " + ", ".join(left))
        c = pr.to_c()
        d = pathlib.Path(tempfile.gettempdir()) / "sclsim"
        d.mkdir(exist_ok=True)
        h = hashlib.sha256(c.encode()).hexdigest()[:20]
        lib = d / (h + ".so")
        if not lib.exists():
            (d / (h + ".c")).write_text(c)
            tmp = d / ("%s.%d.tmp" % (h, os.getpid()))
            r = compiled(tmp, d / (h + ".c"))
            if r.returncode:
                raise SclError("%s:\n%s" % ("the C compiler does not work here, not even with an empty program (macOS: set SDKROOT to an older folder of /Library/Developer/CommandLineTools/SDKs)"
                                            if not compiler_works(d) else "the C compiler refused the translation (a fault of sclsim.py)", r.stderr[:3000]))
            os.replace(tmp, lib)
        self.priv = d / ("%s.%d.%d.so" % (h, os.getpid(), next(COUNT)))      # its own copy: two Sims do not share their memory
        self.priv.write_bytes(lib.read_bytes())
        self.lib = ctypes.CDLL(str(self.priv))
        self.priv.unlink()
        L = self.lib
        L.sim_poke.argtypes = [ctypes.c_long, ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long]
        L.sim_poke.restype, L.sim_count.restype = None, ctypes.c_long
        L.sim_cycle.argtypes = [ctypes.c_double, ctypes.c_long]
        L.sim_trap.restype = ctypes.c_char_p
        L.sim_now.restype = L.sim_wall.restype = ctypes.POINTER(ctypes.c_double)
        if L.sim_now()[0] != 0.0:
            raise SclError("this Sim got the memory of another one (a fault of sclsim.py)")
        self.db, self.off = {}, {}
        n, p, i = ctypes.c_char_p(), ctypes.c_void_p(), 0
        while L.sim_db(i, ctypes.byref(n), ctypes.byref(p)):
            self.db[n.value.decode()] = p.value
            i += 1
        s, f, o, z, i = ctypes.c_char_p(), ctypes.c_char_p(), ctypes.c_size_t(), ctypes.c_size_t(), 0
        while L.sim_mem(i, ctypes.byref(s), ctypes.byref(f), ctypes.byref(o), ctypes.byref(z)):
            self.off[(s.value.decode(), f.value.decode())] = (o.value, z.value)
            i += 1
        self.cache = {}
        L.sim_init()

    # -- members by name
    def find(self, path):
        r = self.cache.get(path)
        if r:
            return r
        parts = re.findall(r'"[^"]+"|[^.\[\]]+|\[[^\]]*\]', path)
        u = parts[0].strip('"').upper()
        if u not in self.db:
            raise KeyError("no data block " + parts[0])
        a, t, z = self.db[u], self.pr.dbs[u]["t"], 0
        for x in parts[1:]:
            if x[0] == "[":
                if t[0] != "a":
                    raise KeyError(path)
                k = 0
                for (lo, hi), v in zip(t[1], x[1:-1].split(",")):
                    if not lo <= int(v) <= hi:
                        raise KeyError("%s: index %s" % (path, v))
                    k = k * (hi - lo + 1) + int(v) - lo
                a, t = a + k * z, t[2]
            else:
                st = self.pr.types[t[1]] if t[0] == "s" else None
                nm = x.strip('"').lower()
                if st is None or nm not in st.f:
                    raise KeyError("%s: no member %s" % (path, x))
                o, z = self.off[(st.c, nm)]
                a, t = a + o, st.f[nm]["t"]
        self.cache[path] = (a, t, z)
        return a, t, z

    def __getitem__(self, path):
        a, t, z = self.find(path)
        return self.read(a, t, z)

    def read(self, a, t, z):
        if t[0] == "a":
            return [self.read(a + k * z, t[2], z) for k in range(math.prod(hi - lo + 1 for lo, hi in t[1]))]
        if t[0] == "s":
            st = self.pr.types[t[1]]
            return {st.f[k]["name"]: self.read(a + self.off[(st.c, k)][0], st.f[k]["t"], self.off[(st.c, k)][1]) for k in st.order if (st.c, k) in self.off}
        if t[1] == "STRING":
            b = ctypes.string_at(a, 256)
            return b[2:2 + b[1]].decode("latin-1")
        v = struct.unpack(PK[t[1]], ctypes.string_at(a, struct.calcsize(PK[t[1]])))[0]
        return bool(v) if t[1] == "BOOL" else v

    def __setitem__(self, path, v):
        a, t, z = self.find(path)
        if t[0] == "a":
            for k, x in enumerate(v):
                self.poke(a + k * z, t[2], x)
        else:
            self.poke(a, t, v)

    def poke(self, a, t, v):
        if t[0] != "e":
            raise KeyError("write the single members")
        if t[1] == "STRING":
            b = str(v).encode("latin-1")[:254]
            ctypes.memmove(a, bytes([254, len(b)]) + b, 2 + len(b))
            return
        b = struct.pack(PK[t[1]], v if t[1] in ("REAL", "LREAL") else int(v))
        ctypes.memmove(a, b, len(b))

    # -- time
    @property
    def now(self):
        return self.lib.sim_now()[0]

    def wall(self, seconds):
        """the CPU's local time, seconds since day 0 (a Monday) 00:00"""
        self.lib.sim_wall()[0] = seconds

    def cycle(self, n=1):
        if self.lib.sim_cycle(self.dt, n):
            raise SclTrap(self.lib.sim_trap().decode())

    def cycle_write(self, path, v, at):
        """one cycle in which a client writes v to path just before statement number `at` (0 = the first one). Returns the
        number of statements the cycle ran; needs Sim(..., midwrite=True). at = -1: no write, only the count"""
        if not self.pr.midwrite:
            raise SclError("cycle_write needs Sim(..., midwrite=True)")
        a, t, z = self.find(path) if path else (None, ("e", "BYTE"), 0)
        if t[0] != "e" or t[1] == "STRING":
            raise KeyError("write one elementary member, no string")
        b = struct.pack(PK[t[1]], v if t[1] in ("REAL", "LREAL") else int(v))
        self.lib.sim_poke(at, a, b, len(b))
        try:
            self.cycle(1)
        finally:
            n = self.lib.sim_count()
            self.lib.sim_poke(-1, None, b"", 0)
        return n

    def run(self, seconds):
        self.cycle(max(1, int(round(seconds / self.dt))))

    def until(self, cond, seconds, every=1):
        t0 = self.now
        while not cond():
            if self.now - t0 >= seconds:
                return -1
            self.cycle(every)
        return self.now - t0

    # -- leaves, restart, checks
    def leaves(self, db=None):
        """(name, address, elementary type, retained) of every elementary member"""
        def walk(n, a, t, z, r, whole):
            if t[0] == "a":
                k = 0
                import itertools
                for ix in itertools.product(*(range(lo, hi + 1) for lo, hi in t[1])):
                    yield from walk("%s[%s]" % (n, ",".join(map(str, ix))), a + k * z, t[2], z, r, whole)
                    k += 1
            elif t[0] == "s":
                st = self.pr.types[t[1]]
                for k in st.order:
                    if (st.c, k) in self.off:
                        o, zz = self.off[(st.c, k)]
                        yield from walk(n + "." + st.f[k]["name"], a + o, st.f[k]["t"], zz, r or st.f[k]["retain"], whole)
            else:
                yield n, a, t[1], r
        for u, d in self.pr.dbs.items():
            if db is None or u == db.upper():
                yield from walk(d["name"], self.db[u], d["t"], 0, d["retain"], None)

    def inputs(self, prefix="Lib"):
        """(path, elementary type) of every plain input of each instance of a block whose name starts with prefix"""
        def walk(n, t, ins):
            if t[0] == "a":
                for ix in itertools.product(*(range(lo, hi + 1) for lo, hi in t[1])):
                    yield from walk("%s[%s]" % (n, ",".join(map(str, ix))), t[2], ins)
            elif t[0] == "s":
                st = self.pr.types[t[1]]
                lib = t[1].upper().startswith(prefix.upper())
                for k in st.order:
                    f = st.f[k]
                    if (st.c, k) in self.off:
                        yield from walk(n + "." + f["name"], f["t"], lib and f["sec"] == "VAR_INPUT")
            elif ins:
                yield n, t[1]
        import itertools
        for d in self.pr.dbs.values():
            yield from walk(d["name"], d["t"], False)

    def stay(self, types=("BOOL",), skip=r"\.(Op[A-Z]\w*|AckIn)$", prefix="Lib", cycles=3):
        """each input of a library block (inputs) written ONCE from outside, BOOL turned round, a number set to 1E11 or 32767:
        (number of inputs written, the ones that keep the written value). skip: the operator's inputs. The state is put back."""
        pins = [(n, t) for n, t in self.inputs(prefix) if t in types and not re.search(skip, n)]
        lv = list(self.leaves())
        a0 = min(a for _, a, _, _ in lv)
        size = max(a for _, a, _, _ in lv) + 256 - a0 if lv[-1][2] == "STRING" else max(a for _, a, _, _ in lv) + 8 - a0
        shot, now, out = ctypes.string_at(a0, size), self.now, []
        for n, t in pins:
            x = (not self[n]) if t == "BOOL" else 1e11 if t in ("REAL", "LREAL") else 32767
            self[n] = x
            self.cycle(cycles)
            if self[n] == x or t in ("REAL", "LREAL") and abs(self[n] / x - 1.0) < 1e-6:
                ctypes.memmove(a0, shot, size)                 # a live signal may have changed by itself: compare
                self.lib.sim_now()[0] = now
                self.cycle(cycles)
                if self[n] != x:
                    out.append(n)
            ctypes.memmove(a0, shot, size)
            self.lib.sim_now()[0] = now
        return len(pins), out

    def restart(self):
        keep = [(a, ctypes.string_at(a, 256 if t == "STRING" else struct.calcsize(PK[t]))) for n, a, t, r in self.leaves() if r]
        rest = [(a, struct.calcsize(PK[t])) for n, a, t, r in self.leaves() if not r and t != "STRING"]
        old = [ctypes.string_at(a, k) for a, k in rest]
        self.lib.sim_init()
        for a, b in keep:
            ctypes.memmove(a, b, len(b))
        # a restart that did not happen must not pass as one that was survived: some memory that is not retained starts again
        if self.now > 1.0 and rest and old == [ctypes.string_at(a, k) for a, k in rest]:
            raise RuntimeError("restart: no value that is not retained has changed: nothing was restarted")

    def nonfinite(self):
        return [n for n, a, t, r in self.leaves() if t in ("REAL", "LREAL") and not math.isfinite(self.read(a, ("e", t), 0))]

    def warnings(self, clear=False):
        b, l, k, n, i, out = ctypes.c_char_p(), ctypes.c_int(), ctypes.c_char_p(), ctypes.c_long(), 0, []
        while self.lib.sim_note(i, ctypes.byref(b), ctypes.byref(l), ctypes.byref(k), ctypes.byref(n)):
            out.append("%s:%d: %s, %d x" % (b.value.decode(), l.value, k.value.decode(), n.value))
            i += 1
        if clear:
            self.lib.sim_clear()
        return out


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    try:
        s = Sim(sys.argv[1:], 0.1)
        s.cycle(10)
    except (SclError, SclTrap) as e:
        sys.exit("sclsim: %s" % e)
    print("translated and run for 10 cycles: %d blocks, %d data blocks" % (len(s.pr.pous), len(s.pr.dbs)))
    for x in s.pr.notes + s.warnings():
        print("  " + x)
