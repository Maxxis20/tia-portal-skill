#!/usr/bin/env python3
"""pins_list.py <folder of the sources> [prefix = Lib]: the BOOL inputs of every library block instance, one tag per line, for pins.ps1.
The operator's inputs (Op.., AckIn) are left out: they are meant to be written."""
import pathlib, re, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from sclsim import Sim
s = Sim(sys.argv[1], 0.1)
for n, t in s.inputs(sys.argv[2] if len(sys.argv) > 2 else "Lib"):
    if t == "BOOL" and not re.search(r"\.(Op[A-Z]\w*|AckIn)$", n):
        print(n)
