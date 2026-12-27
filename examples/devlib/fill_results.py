#!/usr/bin/env python3
"""fill_results.py: write the Result column of README.md's test tables from results/<test>.json (the files the last
run wrote), so the README quotes the run and nothing else. A row '| ID | stimulus | pass | result |' gets
'PASS (n of n): <check texts>' from results/ID.json; 'S1..S3' takes S1, S2, S3; 'P1' is checked inside D4.
A row whose file is missing gets 'not run'. Prints the rows it changed."""
import json, pathlib, re

HERE = pathlib.Path(__file__).resolve().parent
RES = HERE / "results"
ALIAS = {"S1..S3": ["S1", "S2", "S3"], "P1": ["D4"]}


def checks(tid):
    f = RES / (tid + ".json")
    if not f.exists():
        return None
    d = json.loads(f.read_text(encoding="utf-8-sig"))
    c = d.get("checks") or []
    if isinstance(c, dict):
        c = [c]
    return d.get("verdict", "?"), c


def cell(row_id):
    ids = ALIAS.get(row_id, [row_id])
    parts, n_ok, n_all, verdicts = [], 0, 0, []
    for tid in ids:
        r = checks(tid)
        if r is None:
            return "not run"
        verdict, cs = r
        verdicts.append(verdict)
        for c in cs:
            if row_id == "P1" and not c["check"].startswith(("D4a/P1a", "P1b")):
                continue
            n_all += 1
            n_ok += bool(c["pass"])
            txt = re.sub(r"^[A-Z][0-9A-Z]*[a-z]?[0-9]?(/[A-Z0-9]+[a-z])? ", "", c["check"]).replace("|", "/")
            parts.append(txt.strip())
    word = "PASS" if n_ok == n_all and n_all else "FAIL"
    return "%s (%d of %d): %s" % (word, n_ok, n_all, "; ".join(parts))


readme = HERE / "README.md"
out, changed = [], 0
for line in readme.read_text(encoding="utf-8").split("\n"):
    m = re.match(r"^\| ([A-Z][0-9A-Z]*(?:_[A-Z][a-z]+)?(?:\.\.[A-Z][0-9])?) \|(.*)\|(.*)\|(.*)\|$", line)
    if m and (m.group(1) in ALIAS or (RES / (m.group(1) + ".json")).exists() or re.match(r"^[A-Z]+[0-9]+$", m.group(1))):
        new = "| %s |%s|%s| %s |" % (m.group(1), m.group(2), m.group(3), cell(m.group(1)))
        if new != line:
            changed += 1
        line = new
    out.append(line)
readme.write_text("\n".join(out), encoding="utf-8")
print("rows filled:", changed)
