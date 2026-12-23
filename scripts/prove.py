#!/usr/bin/env python3
"""Reproduce the AVM proof.

For every example requirement in examples/, build it with the AVM agent N
times, then grade each build against the example's *hidden* acceptance tests.
Those tests were written by a human, and the agent never sees them. Writes
proof/REPORT.md and keeps every artifact under proof/runs/.

    python3 scripts/prove.py                       # 3 bytecode runs per example
    python3 scripts/prove.py --runs 1 --via asm,java
    python3 scripts/prove.py --examples 04-bank-ledger --runs 5
"""

import argparse
import concurrent.futures as cf
import datetime
import json
import os
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from avm import runner  # noqa: E402


def sh(cmd, **kw):
    return subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **kw)


def one_run(example, via, k, args):
    ex_dir = os.path.join(ROOT, "examples", example)
    run_dir = os.path.join(args.out, "runs", example, "%s-run%d" % (via, k))
    if os.path.isdir(run_dir):
        shutil.rmtree(run_dir)
    os.makedirs(run_dir)
    out = os.path.join(run_dir, "classes")
    rel = lambda p: os.path.relpath(p, ROOT)  # keep absolute paths out of artifacts
    cmd = [sys.executable, "-m", "avm", "build", rel(os.path.join(ex_dir, "requirement.md")),
           "-o", rel(out), "--via", via, "--attempts", str(args.attempts),
           "--trace", rel(os.path.join(run_dir, "trace"))]
    if args.backend:
        cmd += ["--backend", args.backend]
    if args.model:
        cmd += ["--model", args.model]
    t0 = time.time()
    proc = sh(cmd, cwd=ROOT)
    log = proc.stdout.decode("utf-8", "replace")
    with open(os.path.join(run_dir, "build.log"), "w") as fh:
        fh.write(log)
    rec = {"example": example, "via": via, "run": k, "built": proc.returncode == 0,
           "seconds": round(time.time() - t0, 1), "dir": os.path.relpath(run_dir, args.out)}
    if not rec["built"]:
        rec.update(hidden_passed=0, hidden_total=None, attempts=None)
        return rec
    with open(os.path.join(out, "avm.json")) as fh:
        m = json.load(fh)
    rec.update(attempts=len(m["attempts"]), cost=m.get("llm_cost_usd"), models=m.get("models"),
               main_class=m["main_class"], agent_tests=m["tests_passed"],
               class_bytes=sum(c["bytes"] for c in m["classes"]),
               class_files=len(m["classes"]),
               class_versions=sorted(set(c["class_version"] for c in m["classes"])))
    # Only .class files and the manifest may be in the output directory.
    stray = []
    for root, _, files in os.walk(out):
        stray += [f for f in files if not (f.endswith(".class") or f == "avm.json")]
    rec["non_class_outputs"] = stray
    # Grade against hidden tests.
    tests = runner.load_tests(os.path.join(ex_dir, "hidden-tests.json"))
    results = runner.run_tests(out, m["main_class"], tests)
    rec["hidden_total"] = len(results)
    rec["hidden_passed"] = sum(r.passed for r in results)
    with open(os.path.join(run_dir, "hidden-test-results.txt"), "w") as fh:
        fh.write("\n\n".join(r.describe() for r in results) + "\n")
    # Evidence: final listing and javap disassembly.
    last = sorted(d for d in os.listdir(os.path.join(run_dir, "trace")))[-1]
    tdir = os.path.join(run_dir, "trace", last)
    attempts = sorted((d for d in os.listdir(tdir) if d.startswith("attempt-")),
                      key=lambda d: int(d.split("-")[1]))
    src = os.path.join(tdir, attempts[-1], "program." + ("avm" if via == "asm" else "java"))
    if via == "asm":
        shutil.copyfile(src, os.path.join(run_dir, "final-listing.avm"))
    jp = sh(["javap", "-c", "-p", "-v", "-cp", out, m["main_class"]])
    with open(os.path.join(run_dir, "javap.txt"), "w") as fh:
        fh.write(jp.stdout.decode("utf-8", "replace"))
    return rec


def report(records, args):
    jv = sh([runner.java_exe(), "-version"]).stdout.decode().strip().splitlines()
    lines = ["# AVM proof report", "",
             "Generated %s by `scripts/prove.py`." % datetime.datetime.now().strftime(
                 "%Y-%m-%d %H:%M"), "",
             "* JVM: `%s`" % " / ".join(jv[:2]),
             "* Backend: `%s`, models: `%s`" % (
                 args.backend or "auto",
                 ", ".join(sorted(set(m for r in records for m in (r.get("models") or []))))),
             "* Attempt budget per build: %d (one generation plus repairs)" % args.attempts,
             "* **Hidden tests** were written by a human from the requirement text. The agent never "
             "sees them. The agent writes and passes its own tests first, then grading happens "
             "separately.", ""]
    for via in ("asm", "java"):
        rs = [r for r in records if r["via"] == via]
        if not rs:
            continue
        title = "Direct bytecode (no high-level language)" if via == "asm" else \
            "Baseline: via Java source + javac"
        lines += ["## %s" % title, "",
                  "| Example | Run | Built | Attempts | Hidden tests | Class files | Bytes | Time (s) | Cost ($) |",
                  "|---|---|---|---|---|---|---|---|---|"]
        for r in sorted(rs, key=lambda r: (r["example"], r["run"])):
            ht = "%d/%s" % (r["hidden_passed"], r["hidden_total"]) if r["built"] else "-"
            ok = r["built"] and r["hidden_passed"] == r["hidden_total"]
            lines.append("| %s | %d | %s | %s | %s%s | %s | %s | %s | %s |" % (
                r["example"], r["run"], "yes" if r["built"] else "**no**",
                r.get("attempts") or "-", ht, "" if ok else " ⚠️",
                r.get("class_files", "-"), r.get("class_bytes", "-"), r["seconds"],
                r.get("cost") if r.get("cost") is not None else "-"))
        built = [r for r in rs if r["built"]]
        perfect = [r for r in built if r["hidden_passed"] == r["hidden_total"]]
        tot_p = sum(r["hidden_passed"] for r in built)
        tot_t = sum(r["hidden_total"] for r in built)
        lines += ["",
                  "**Summary:** %d/%d builds produced a passing program. %d/%d builds pass "
                  "every hidden test. Across built programs, %d/%d hidden tests passed. "
                  "Mean attempts %.2f. Total LLM cost $%.2f." % (
                      len(built), len(rs), len(perfect), len(rs), tot_p, tot_t,
                      (sum(r["attempts"] for r in built) / len(built)) if built else 0,
                      sum(r.get("cost") or 0 for r in rs)), ""]
        stray = [r for r in built if r.get("non_class_outputs")]
        if via == "asm":
            lines += ["Output directories hold only `.class` files and `avm.json`: %s." % (
                "confirmed for every build" if not stray else "**NOT** for %d builds" % len(stray)),
                ""]
    lines += ["## Where to look", "",
              "* `runs/<example>/<via>-runN/classes/`: the deliverable (`.class` files and `avm.json`)",
              "* `runs/<example>/asm-runN/final-listing.avm`: the bytecode the agent wrote",
              "* `runs/<example>/<via>-runN/javap.txt`: the JDK's own disassembly of the class file",
              "* `runs/<example>/<via>-runN/hidden-test-results.txt`: grading details",
              "* `runs/<example>/<via>-runN/trace/`: every prompt, response, listing and diagnostic, per attempt",
              ""]
    with open(os.path.join(args.out, "REPORT.md"), "w") as fh:
        fh.write("\n".join(lines))
    with open(os.path.join(args.out, "results.json"), "w") as fh:
        json.dump(records, fh, indent=2)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--runs", type=int, default=3)
    p.add_argument("--via", default="asm", help="comma list: asm,java")
    p.add_argument("--examples", default=None, help="comma list (default: all)")
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--attempts", type=int, default=6)
    p.add_argument("--backend", default=None)
    p.add_argument("--model", default=None)
    p.add_argument("--out", default=os.path.join(ROOT, "proof"))
    args = p.parse_args()
    args.via = args.via.split(",")
    args.out = os.path.abspath(args.out)
    examples = args.examples.split(",") if args.examples else sorted(
        d for d in os.listdir(os.path.join(ROOT, "examples"))
        if os.path.isfile(os.path.join(ROOT, "examples", d, "requirement.md")))
    jobs = [(e, v, k) for v in args.via for e in examples for k in range(1, args.runs + 1)]
    records = []
    with cf.ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futs = {pool.submit(one_run, e, v, k, args): (e, v, k) for e, v, k in jobs}
        for f in cf.as_completed(futs):
            e, v, k = futs[f]
            try:
                r = f.result()
            except Exception as ex:  # keep going; record the crash
                r = {"example": e, "via": v, "run": k, "built": False, "seconds": 0,
                     "error": repr(ex), "hidden_passed": 0, "hidden_total": None}
            records.append(r)
            print("%-22s %-4s run%d  built=%-5s hidden=%s/%s attempts=%s %.0fs" % (
                e, v, k, r["built"], r.get("hidden_passed"), r.get("hidden_total"),
                r.get("attempts"), r["seconds"]), flush=True)
    # merge with earlier results for other examples/vias so the report is complete
    prev_path = os.path.join(args.out, "results.json")
    if os.path.exists(prev_path):
        with open(prev_path) as fh:
            prev = json.load(fh)
        keys = {(r["example"], r["via"], r["run"]) for r in records}
        records += [r for r in prev if (r["example"], r["via"], r["run"]) not in keys]
    report(records, args)
    print("wrote %s" % os.path.join(args.out, "REPORT.md"))


if __name__ == "__main__":
    main()
