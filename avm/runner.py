"""Run compiled classes on a real JVM against acceptance tests.

A test is a JSON object:
    {"name": "...", "args": ["..."], "stdin": "...", "expected_stdout": "...",
     "expected_exit": 0}
Only "expected_stdout" is required. Output comparison ignores trailing
whitespace on each line and trailing blank lines (see docs/ASSUMPTIONS.md).
"""

import json
import os
import shutil
import subprocess


def java_exe():
    home = os.environ.get("JAVA_HOME")
    if home and os.path.exists(os.path.join(home, "bin", "java")):
        return os.path.join(home, "bin", "java")
    exe = shutil.which("java")
    if not exe:
        raise RuntimeError("java not found (install a JDK/JRE or set JAVA_HOME)")
    return exe


def normalize(text):
    lines = [ln.rstrip() for ln in text.replace("\r\n", "\n").split("\n")]
    while lines and lines[-1] == "":
        lines.pop()
    return "\n".join(lines)


class Result(object):
    def __init__(self, test, passed, stdout, stderr, exit_code, reason=""):
        self.test = test
        self.passed = passed
        self.stdout = stdout
        self.stderr = stderr
        self.exit_code = exit_code
        self.reason = reason

    def describe(self, limit=1500):
        t = self.test
        parts = ["TEST %s: %s" % (t.get("name", "?"), "PASS" if self.passed else "FAIL")]
        if not self.passed:
            parts.append("  args: %s" % json.dumps(t.get("args", [])))
            if t.get("stdin"):
                parts.append("  stdin:\n%s" % _indent(t["stdin"][:limit]))
            parts.append("  expected stdout:\n%s" % _indent(t.get("expected_stdout", "")[:limit]))
            parts.append("  actual stdout:\n%s" % _indent(self.stdout[:limit]))
            if self.stderr.strip():
                parts.append("  stderr:\n%s" % _indent(self.stderr[:limit]))
            parts.append("  exit code: %s   reason: %s" % (self.exit_code, self.reason))
        return "\n".join(parts)


def _indent(s):
    return "\n".join("    | " + ln for ln in s.split("\n"))


def run_class(classpath, main_class, args=None, stdin="", timeout=15):
    cmd = [java_exe(), "-Xss8m", "-Dfile.encoding=UTF-8", "-cp", classpath, main_class.replace("/", ".")] + list(args or [])
    try:
        proc = subprocess.run(cmd, input=stdin.encode("utf-8"), stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, timeout=timeout,
                              env=dict(os.environ, LC_ALL="en_US.UTF-8"))
        return (proc.stdout.decode("utf-8", "replace"), proc.stderr.decode("utf-8", "replace"),
                proc.returncode)
    except subprocess.TimeoutExpired as e:
        out = (e.stdout or b"").decode("utf-8", "replace")
        return out, "TIMEOUT after %ss" % timeout, None


def run_tests(classpath, main_class, tests, timeout=15):
    results = []
    for t in tests:
        out, err, code = run_class(classpath, main_class, t.get("args", []), t.get("stdin", ""),
                                   timeout)
        expected_exit = t.get("expected_exit", 0)
        reason = ""
        if code is None:
            reason = "timeout (infinite loop or waiting for input?)"
        elif "VerifyError" in err or "ClassFormatError" in err:
            reason = "the JVM rejected the bytecode"
        elif normalize(out) != normalize(t.get("expected_stdout", "")):
            reason = "stdout differs"
        elif expected_exit is not None and code != expected_exit:
            reason = "exit code %s, expected %s" % (code, expected_exit)
        results.append(Result(t, reason == "", out, err, code, reason))
    return results


def load_tests(path):
    with open(path) as fh:
        data = json.load(fh)
    if isinstance(data, dict):
        data = data.get("tests", [])
    return data
