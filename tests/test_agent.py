"""Agent-loop tests with a scripted fake LLM (no network, no credentials).

Checks that the loop analyzes, generates, feeds assembler, verifier and
test failures back, repairs, and publishes only .class files.
"""

import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from avm.agent import Agent, BuildFailed  # noqa: E402
from avm.llm import Completion  # noqa: E402

HAVE_JAVA = shutil.which("java") is not None

CONTRACT = {
    "main_class": "Doubler",
    "summary": "prints twice the number given as the first argument",
    "io_contract": "args[0] is an int; print 2*n on one line",
    "assumptions": [],
    "tests": [
        {"name": "two", "args": ["2"], "stdin": "", "expected_stdout": "4\n"},
        {"name": "neg", "args": ["-21"], "stdin": "", "expected_stdout": "-42\n"},
    ],
}

HEAD = """.class public Doubler
.method public static main([Ljava/lang/String;)V
    getstatic java/lang/System/out Ljava/io/PrintStream;
    aload_0
    iconst_0
    aaload
    invokestatic java/lang/Integer/parseInt(Ljava/lang/String;)I
"""
SYNTAX_ERROR = HEAD + "    ishl2\n    return\n.end method\n"
WRONG = HEAD + "    iconst_3\n    imul\n    invokevirtual java/io/PrintStream/println(I)V\n" \
               "    return\n.end method\n"
RIGHT = HEAD + "    iconst_2\n    imul\n    invokevirtual java/io/PrintStream/println(I)V\n" \
               "    return\n.end method\n"


class FakeLLM(object):
    name = "fake"

    def __init__(self, replies):
        self.replies = list(replies)
        self.prompts = []

    def complete(self, system, prompt):
        self.prompts.append(prompt)
        return Completion(self.replies.pop(0), model="fake-model", seconds=0)


def fence(lang, body):
    return "Here you go.\n```%s\n%s```\n" % (lang, body)


@unittest.skipUnless(HAVE_JAVA, "java not installed")
class AgentLoop(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="avm-agent-")
        self.out = os.path.join(self.tmp, "out")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_repairs_until_tests_pass(self):
        llm = FakeLLM([fence("json", json.dumps(CONTRACT)), fence("avm", SYNTAX_ERROR),
                       fence("avm", WRONG), fence("avm", RIGHT)])
        m = Agent(llm, attempts=4, log=lambda *_: None).build(
            "Double a number.", self.out, trace_root=os.path.join(self.tmp, "trace"))
        self.assertEqual([a["stage"] for a in m["attempts"]],
                         ["assembler", "acceptance tests (JVM)", None])
        # The assembler error and the failing test both reached the model.
        self.assertIn("unknown instruction 'ishl2'", llm.prompts[2])
        self.assertIn("expected stdout", llm.prompts[3])
        self.assertEqual(sorted(os.listdir(self.out)), ["Doubler.class", "avm.json"])
        with open(os.path.join(self.out, "Doubler.class"), "rb") as fh:
            self.assertEqual(fh.read(8)[6:8], b"\x00\x31")  # version 49

    def test_user_supplied_tests_override_generated(self):
        mine = [{"name": "ten", "args": ["10"], "expected_stdout": "20"}]
        llm = FakeLLM([fence("json", json.dumps(CONTRACT)), fence("avm", RIGHT)])
        m = Agent(llm, log=lambda *_: None).build("Double a number.", self.out, tests=mine,
                                                  trace_root=os.path.join(self.tmp, "t"))
        self.assertEqual(m["tests_source"], "supplied by user")
        self.assertEqual(m["tests_passed"], 1)

    def test_gives_up_after_budget(self):
        llm = FakeLLM([fence("json", json.dumps(CONTRACT))] + [fence("avm", WRONG)] * 2)
        with self.assertRaises(BuildFailed):
            Agent(llm, attempts=2, log=lambda *_: None).build(
                "Double a number.", self.out, trace_root=os.path.join(self.tmp, "t"))
        self.assertFalse(os.path.exists(self.out))

    def test_java_baseline_mode(self):
        if not shutil.which("javac"):
            self.skipTest("javac not installed")
        java = ("public class Doubler { public static void main(String[] a) {"
                " System.out.println(2 * Integer.parseInt(a[0])); } }\n")
        llm = FakeLLM([fence("json", json.dumps(CONTRACT)), fence("java", java)])
        Agent(llm, via="java", log=lambda *_: None).build(
            "Double a number.", self.out, trace_root=os.path.join(self.tmp, "t"))
        self.assertEqual(sorted(os.listdir(self.out)), ["Doubler.class", "avm.json"])


if __name__ == "__main__":
    unittest.main()
