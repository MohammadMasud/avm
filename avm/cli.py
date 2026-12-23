"""Command line interface: python3 -m avm <command> ...

  build   REQUIREMENT -o OUT   English requirement (file or text) -> .class files
  asm     LISTING.avm -o OUT   assemble a hand-written AVM-ASM listing
  verify  OUT TESTS.json       run built classes against acceptance tests
  run     OUT [args...]        run a build (reads main class from OUT/avm.json)
  dis     FILE.class           show the bytecode (wraps javap -c -v)
"""

import argparse
import json
import os
import subprocess
import sys

from . import assembler, runner


def _read_requirement(arg):
    if os.path.isfile(arg):
        with open(arg) as fh:
            name = os.path.splitext(os.path.basename(arg))[0]
            if name.lower() in ("requirement", "requirements", "readme"):
                name = os.path.basename(os.path.dirname(os.path.abspath(arg)))
            return fh.read(), name
    return arg, "program"


def cmd_build(a):
    from .agent import Agent, BuildFailed
    from .llm import make_backend, LLMError
    requirement, name = _read_requirement(a.requirement)
    tests = runner.load_tests(a.tests) if a.tests else None
    try:
        llm = make_backend(a.backend, a.model)
    except LLMError as e:
        print("error: %s" % e, file=sys.stderr)
        return 2
    print("AVM build: %s  (via %s, backend %s)" % (name, a.via, llm.name))
    agent = Agent(llm, via=a.via, attempts=a.attempts)
    try:
        m = agent.build(requirement, a.out, tests=tests, trace_root=a.trace, name=name)
    except (BuildFailed, LLMError) as e:
        print("BUILD FAILED: %s" % e, file=sys.stderr)
        return 1
    print("run it with:  %s" % m["run"])
    return 0


def cmd_asm(a):
    with open(a.listing) as fh:
        src = fh.read()
    try:
        classes = assembler.assemble(src)
    except assembler.AsmError as e:
        print("%s: %s" % (a.listing, e), file=sys.stderr)
        return 1
    for p in assembler.write_classes(classes, a.out):
        print("wrote %s" % p)
    return 0


def _main_class(out):
    with open(os.path.join(out, "avm.json")) as fh:
        return json.load(fh)["main_class"]


def cmd_verify(a):
    main = a.main or _main_class(a.out)
    tests = runner.load_tests(a.tests)
    results = runner.run_tests(a.out, main, tests)
    for r in results:
        print(r.describe())
    passed = sum(r.passed for r in results)
    print("%d/%d passed" % (passed, len(results)))
    if a.json:
        with open(a.json, "w") as fh:
            json.dump([{"name": r.test.get("name"), "passed": r.passed, "reason": r.reason,
                        "stdout": r.stdout, "stderr": r.stderr[-2000:]} for r in results],
                      fh, indent=2)
    return 0 if passed == len(results) else 1


def cmd_run(a):
    main = _main_class(a.out)
    return subprocess.call([runner.java_exe(), "-cp", a.out, main] + a.args)


def cmd_dis(a):
    return subprocess.call(["javap", "-c", "-v", "-p", a.classfile])


def main(argv=None):
    p = argparse.ArgumentParser(prog="avm", description="AVM - Agent Virtual Machine: "
                                "English requirements in, JVM .class files out.")
    sub = p.add_subparsers(dest="cmd")

    b = sub.add_parser("build", help="requirement -> .class files")
    b.add_argument("requirement", help="path to a requirement file, or the requirement text")
    b.add_argument("-o", "--out", required=True, help="output directory for .class files")
    b.add_argument("--via", choices=["asm", "java"], default="asm",
                   help="asm: LLM writes JVM bytecode directly (default); "
                        "java: baseline that goes through Java source + javac")
    b.add_argument("--tests", help="JSON acceptance tests to use instead of generated ones")
    b.add_argument("--backend", default=None, help="claude-cli | anthropic | auto (default)")
    b.add_argument("--model", default=None, help="model id (backend default if omitted)")
    b.add_argument("--attempts", type=int, default=6, help="generate+repair budget (default 6)")
    b.add_argument("--trace", default=None, help="trace directory (default OUT.trace)")
    b.set_defaults(fn=cmd_build)

    s = sub.add_parser("asm", help="assemble an AVM-ASM listing")
    s.add_argument("listing")
    s.add_argument("-o", "--out", default=".")
    s.set_defaults(fn=cmd_asm)

    v = sub.add_parser("verify", help="run built classes against a tests JSON file")
    v.add_argument("out")
    v.add_argument("tests")
    v.add_argument("--main", default=None)
    v.add_argument("--json", default=None, help="write results JSON here")
    v.set_defaults(fn=cmd_verify)

    r = sub.add_parser("run", help="run a build")
    r.add_argument("out")
    r.add_argument("args", nargs=argparse.REMAINDER)
    r.set_defaults(fn=cmd_run)

    d = sub.add_parser("dis", help="disassemble a .class (javap)")
    d.add_argument("classfile")
    d.set_defaults(fn=cmd_dis)

    a = p.parse_args(argv)
    if not getattr(a, "fn", None):
        p.print_help()
        return 2
    return a.fn(a)
