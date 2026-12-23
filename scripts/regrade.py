#!/usr/bin/env python3
"""Re-grade the committed proof artifacts without any LLM.

Runs every .class build under proof/runs/ against its example's hidden tests on
whatever JVM is on PATH. Use it to check the proof yourself, or to confirm that
the version-49 class files run on another JVM (CI does this on Java 8, 17 and 21).
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from avm import runner  # noqa: E402

runs_root = os.path.join(ROOT, "proof", "runs")
total = bad = 0
for example in sorted(os.listdir(runs_root)):
    tests = runner.load_tests(os.path.join(ROOT, "examples", example, "hidden-tests.json"))
    for run in sorted(os.listdir(os.path.join(runs_root, example))):
        out = os.path.join(runs_root, example, run, "classes")
        manifest = os.path.join(out, "avm.json")
        if not os.path.exists(manifest):
            continue
        with open(manifest) as fh:
            main = json.load(fh)["main_class"]
        res = runner.run_tests(out, main, tests)
        ok = sum(r.passed for r in res)
        total += 1
        bad += ok != len(res)
        print("%-22s %-10s %d/%d" % (example, run, ok, len(res)))
        for r in res:
            if not r.passed:
                print(r.describe())
print("%d builds re-graded, %d with failures" % (total, bad))
sys.exit(1 if bad else 0)
