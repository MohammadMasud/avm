"""The AVM agent loop: requirement -> contract -> bytecode -> verified .class.

    1. ANALYZE   an LLM turns the English requirement into a contract (main class,
                 I/O contract, assumptions) and acceptance tests. Tests you
                 supply yourself replace the generated ones.
    2. GENERATE  an LLM writes the program as JVM instructions (AVM-ASM).
                 With via="java" it writes Java instead (baseline mode).
    3. ASSEMBLE  the AVM assembler turns AVM-ASM into .class bytes (or javac compiles).
    4. EXECUTE   each acceptance test runs on a real JVM, which also verifies the bytecode.
    5. REPAIR    on any failure, the diagnostics go back to the LLM, and the loop
                 returns to step 3 until all tests pass or attempts run out.

Only .class files and a manifest (avm.json) are written to the output directory.
Everything else (prompts, responses, listings, diagnostics) goes to a trace
directory for auditing.
"""

import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time

from . import assembler, prompts, runner


class BuildFailed(Exception):
    pass


def _now():
    return datetime.datetime.now().strftime("%Y%m%d-%H%M%S")


def _sha256(data):
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


_FENCE = re.compile(r"```([A-Za-z0-9_+-]*)[ \t]*\n(.*?)```", re.S)


def extract_block(text, langs):
    blocks = [(lang.lower(), body) for lang, body in _FENCE.findall(text)]
    wanted = [body for lang, body in blocks if lang in langs]
    if wanted:
        return "\n".join(wanted)
    if blocks:
        return max((b for _, b in blocks), key=len)
    return text  # model ignored the fence instruction; try the raw text


def extract_json(text):
    body = extract_block(text, ("json",))
    start, end = body.find("{"), body.rfind("}")
    if start < 0 or end < 0:
        raise ValueError("no JSON object in analyst response")
    return json.loads(body[start:end + 1])


class Agent(object):
    def __init__(self, llm, via="asm", attempts=6, log=print, test_timeout=15):
        if via not in ("asm", "java"):
            raise ValueError("via must be 'asm' or 'java'")
        self.llm = llm
        self.via = via
        self.attempts = attempts
        self.log = log
        self.test_timeout = test_timeout
        self.cost = 0.0
        self.models = set()

    # -- LLM helper --------------------------------------------------------
    def _ask(self, system, prompt, trace_dir, tag):
        with open(os.path.join(trace_dir, tag + ".prompt.txt"), "w") as fh:
            fh.write("=== SYSTEM ===\n%s\n\n=== USER ===\n%s" % (system, prompt))
        c = self.llm.complete(system, prompt)
        with open(os.path.join(trace_dir, tag + ".response.txt"), "w") as fh:
            fh.write(c.text)
        if c.cost_usd:
            self.cost += c.cost_usd
        if c.model:
            self.models.add(c.model)
        self.log("    %s: %.0fs%s" % (tag, c.seconds or 0,
                                     (", $%.3f" % c.cost_usd) if c.cost_usd else ""))
        return c.text

    # -- Step 1 ------------------------------------------------------------
    def analyze(self, requirement, trace_dir):
        prompt = prompts.ANALYST_TEMPLATE.format(requirement=requirement)
        last_err = None
        for k in range(3):
            text = self._ask(prompts.ANALYST_SYSTEM, prompt, trace_dir, "analyze-%d" % (k + 1))
            try:
                c = extract_json(text)
                if not re.match(r"^[A-Za-z_$][\w$]*$", c.get("main_class", "")):
                    raise ValueError("main_class is not a valid identifier")
                if not isinstance(c.get("tests"), list) or not c["tests"]:
                    raise ValueError("no tests")
                for t in c["tests"]:
                    t.setdefault("args", [])
                    t.setdefault("stdin", "")
                    t["args"] = [str(a) for a in t["args"]]
                    if "expected_stdout" not in t:
                        raise ValueError("test without expected_stdout")
                c.setdefault("assumptions", [])
                c.setdefault("io_contract", "")
                return c
            except (ValueError, KeyError, TypeError) as e:
                last_err = e
                self.log("    analyst output unusable (%s), retrying" % e)
        raise BuildFailed("could not obtain a contract from the analyst: %s" % last_err)

    # -- Steps 3+4 ---------------------------------------------------------
    def _materialize(self, source, main_class, class_dir):
        """Turn source into .class files in class_dir. Returns (ok, stage, diagnostics)."""
        if self.via == "asm":
            try:
                classes = assembler.assemble(source)
            except assembler.AsmError as e:
                return False, "assembler", str(e)
            names = [n for n, _ in classes]
            if main_class not in names:
                return False, "assembler", "listing defines %s but the main class must be %s" % (
                    ", ".join(names), main_class)
            assembler.write_classes(classes, class_dir)
            return True, None, None
        # Java baseline
        src_dir = tempfile.mkdtemp(prefix="avm-java-")
        try:
            path = os.path.join(src_dir, main_class + ".java")
            with open(path, "w") as fh:
                fh.write(source)
            proc = subprocess.run(["javac", "-nowarn", "-encoding", "UTF-8", "-d", class_dir, path],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            if proc.returncode != 0:
                return False, "javac compiler", (proc.stdout + proc.stderr).decode(
                    "utf-8", "replace")[-4000:]
            return True, None, None
        finally:
            shutil.rmtree(src_dir, ignore_errors=True)

    # -- Main loop ---------------------------------------------------------
    def build(self, requirement, out_dir, tests=None, trace_root=None, name=None):
        t0 = time.time()
        name = name or "program"
        trace_root = trace_root or (os.path.abspath(out_dir).rstrip("/") + ".trace")
        trace_dir = os.path.join(trace_root, _now())
        os.makedirs(trace_dir)
        with open(os.path.join(trace_dir, "requirement.md"), "w") as fh:
            fh.write(requirement)

        self.log("[1/5] analyzing requirement")
        contract = self.analyze(requirement, trace_dir)
        if tests:
            contract["tests"] = tests
            contract["tests_source"] = "supplied by user"
        else:
            contract["tests_source"] = "derived by analyst from requirement"
        with open(os.path.join(trace_dir, "contract.json"), "w") as fh:
            json.dump(contract, fh, indent=2, ensure_ascii=False)
        main_class = contract["main_class"]
        self.log("      main class %s, %d acceptance tests (%s)" % (
            main_class, len(contract["tests"]), contract["tests_source"]))

        lang = "avm" if self.via == "asm" else "java"
        system = prompts.ASM_SYSTEM.replace("{isa}", prompts.isa_reference()) \
            if self.via == "asm" else prompts.JAVA_SYSTEM
        fields = dict(requirement=requirement, main_class=main_class,
                      io_contract=contract.get("io_contract", ""),
                      assumptions=prompts.format_assumptions(contract.get("assumptions")),
                      tests=prompts.format_tests(contract["tests"]))
        history = []
        source = None
        for attempt in range(1, self.attempts + 1):
            adir = os.path.join(trace_dir, "attempt-%d" % attempt)
            os.makedirs(adir)
            if source is None:
                self.log("[2/5] generating %s (attempt %d)" % (
                    "bytecode" if self.via == "asm" else "Java", attempt))
                tmpl = prompts.ASM_TEMPLATE if self.via == "asm" else prompts.JAVA_TEMPLATE
                text = self._ask(system, tmpl.format(**fields), adir, "generate")
            else:
                self.log("[5/5] repairing (attempt %d) after %s failure" % (attempt, stage))
                text = self._ask(system, prompts.REPAIR_TEMPLATE.format(
                    attempt=attempt, lang=lang, previous=source, stage=stage,
                    diagnostics=diagnostics[:12000], **fields), adir, "repair")
            source = extract_block(text, ("avm", "jasm", "jasmin", "asm", "jvm") if lang == "avm"
                                   else ("java",))
            with open(os.path.join(adir, "program." + lang), "w") as fh:
                fh.write(source)

            class_dir = os.path.join(adir, "classes")
            os.makedirs(class_dir)
            self.log("[3/5] %s" % ("assembling" if self.via == "asm" else "compiling"))
            ok, stage, diagnostics = self._materialize(source, main_class, class_dir)
            results = []
            if ok:
                self.log("[4/5] running %d tests on the JVM" % len(contract["tests"]))
                results = runner.run_tests(class_dir, main_class, contract["tests"],
                                           self.test_timeout)
                failed = [r for r in results if not r.passed]
                if failed:
                    ok, stage = False, "acceptance tests (JVM)"
                    diagnostics = "%d of %d tests failed.\n\n%s" % (
                        len(failed), len(results), "\n\n".join(r.describe() for r in failed))
            passed = sum(1 for r in results if r.passed)
            history.append({"attempt": attempt, "ok": ok, "stage": stage,
                            "tests_passed": passed, "tests_total": len(contract["tests"])})
            with open(os.path.join(adir, "diagnostics.txt"), "w") as fh:
                fh.write(diagnostics or "all tests passed\n")
            self.log("      -> %s" % ("PASS (%d/%d tests)" % (passed, len(results)) if ok else
                                      "%s: %s" % (stage, (diagnostics or "").splitlines()[0][:160])))
            if ok:
                return self._publish(requirement, contract, class_dir, out_dir, trace_dir,
                                     history, source, t0, name)
        raise BuildFailed("no passing program after %d attempts; see trace %s" % (
            self.attempts, trace_dir))

    def _publish(self, requirement, contract, class_dir, out_dir, trace_dir, history, source,
                 t0, name):
        if os.path.isdir(out_dir):
            for f in os.listdir(out_dir):
                p = os.path.join(out_dir, f)
                if f.endswith(".class") or f == "avm.json":
                    os.remove(p)
        else:
            os.makedirs(out_dir)
        classes = []
        for root, _, files in os.walk(class_dir):
            for f in sorted(files):
                if not f.endswith(".class"):
                    continue
                src = os.path.join(root, f)
                rel = os.path.relpath(src, class_dir)
                dst = os.path.join(out_dir, rel)
                if not os.path.isdir(os.path.dirname(dst)):
                    os.makedirs(os.path.dirname(dst))
                shutil.copyfile(src, dst)
                with open(dst, "rb") as fh:
                    data = fh.read()
                classes.append({"file": rel, "bytes": len(data), "sha256": _sha256(data),
                                "class_version": "%d.%d" % (data[6] << 8 | data[7],
                                                            data[4] << 8 | data[5])})
        manifest = {
            "avm": "0.1.0",
            "name": name,
            "main_class": contract["main_class"],
            "run": "java -cp %s %s" % (out_dir, contract["main_class"]),
            "via": "direct bytecode (AVM-ASM)" if self.via == "asm" else "java baseline",
            "requirement_sha256": _sha256(requirement),
            "summary": contract.get("summary"),
            "io_contract": contract.get("io_contract"),
            "assumptions": contract.get("assumptions"),
            "tests_source": contract.get("tests_source"),
            "tests_passed": len(contract["tests"]),
            "attempts": history,
            "backend": getattr(self.llm, "name", "?"),
            "models": sorted(self.models),
            "llm_cost_usd": round(self.cost, 4) if self.cost else None,
            "build_seconds": round(time.time() - t0, 1),
            "classes": classes,
            "trace": os.path.relpath(trace_dir),
        }
        with open(os.path.join(out_dir, "avm.json"), "w") as fh:
            json.dump(manifest, fh, indent=2, ensure_ascii=False)
        self.log("done: %d class file(s) in %s (%d attempt(s), %.0fs)" % (
            len(classes), out_dir, len(history), manifest["build_seconds"]))
        return manifest
