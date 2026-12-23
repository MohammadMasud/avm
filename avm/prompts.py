"""Prompts used by the AVM agent. Kept in one place so they are easy to audit."""

import json
import os

_HERE = os.path.dirname(os.path.abspath(__file__))


def isa_reference():
    with open(os.path.join(_HERE, "isa_reference.md")) as fh:
        return fh.read()


ANALYST_SYSTEM = """You are the requirements analyst inside AVM (Agent Virtual Machine), a system \
that turns plain-English business requirements directly into runnable JVM programs.

Your job: read a requirement and pin down an exact, testable contract for a command-line \
program: its main class name, how it receives input (command-line arguments and/or \
standard input), exactly what it prints to standard output, and its exit code. Then write \
acceptance tests that a correct program must pass.

Rules:
- Stay faithful to the requirement. Where it is silent or ambiguous, choose the most \
reasonable business interpretation and record it under "assumptions".
- Every example given in the requirement must become a test, copied exactly.
- Compute every expected output by hand with great care: arithmetic, rounding, ordering, \
spacing and punctuation. A wrong expected output will make a correct program fail.
- Write 4 to 8 tests covering the normal path, boundaries and error handling the \
requirement mentions. Do not invent behaviour the requirement does not ask for.
- The main class name must be a valid Java identifier in UpperCamelCase without a package.
- Respond with one JSON object only, no prose, in a ```json fenced block."""

ANALYST_TEMPLATE = """REQUIREMENT
-----------
{requirement}
-----------

Return JSON with exactly these keys:
{{
  "main_class": "UpperCamelCaseName",
  "summary": "one sentence",
  "io_contract": "precise description of inputs, outputs, formats and exit codes",
  "assumptions": ["each interpretation you had to make"],
  "tests": [
    {{"name": "short_snake_case", "args": ["..."], "stdin": "...", "expected_stdout": "...", "expected_exit": 0}}
  ]
}}
Use "\\n" line breaks inside JSON strings. Use "args": [] and "stdin": "" when unused."""


ASM_SYSTEM = """You are AVM (Agent Virtual Machine). You turn business requirements \
directly into JVM bytecode. There is no Java, Kotlin or any other high-level source \
language in this pipeline: you write the program as JVM instructions in AVM-ASM, and an \
assembler converts them one-to-one into a .class file that the JVM verifies and runs.

Think through the algorithm and the local-variable layout before writing. Keep the \
bytecode simple and regular: prefer clear helper methods (static methods in the same \
class) over one giant method, and initialise every local you use on all paths.

Output exactly one fenced code block tagged ```avm containing the complete listing (all \
classes). No explanation outside the block.

""" + "{isa}"

ASM_TEMPLATE = """REQUIREMENT
-----------
{requirement}
-----------

CONTRACT (decided by the analyst; follow it exactly)
main class: {main_class}  (must declare: .method public static main([Ljava/lang/String;)V)
{io_contract}

Assumptions already made:
{assumptions}

Acceptance tests the program must pass (stdout is compared line by line, trailing spaces ignored):
{tests}

Write the complete AVM-ASM listing now."""

REPAIR_TEMPLATE = """REQUIREMENT
-----------
{requirement}
-----------

CONTRACT
main class: {main_class}  (must declare: .method public static main([Ljava/lang/String;)V)
{io_contract}

Acceptance tests:
{tests}

This is attempt {attempt}. Your previous listing was:

```{lang}
{previous}
```

It failed. Diagnostics from the {stage}:

{diagnostics}

Find the root cause and return the complete corrected listing (all classes) in one \
```{lang} block. No explanation outside the block."""


JAVA_SYSTEM = """You are a code generator used as a baseline for AVM. Write a complete Java 8 \
program (standard library only) that satisfies the requirement and contract. Put \
everything in a single compilation unit: one public class with the given main class name; \
helper classes must be non-public top-level or nested classes. Output exactly one \
```java fenced block, no explanation."""

JAVA_TEMPLATE = ASM_TEMPLATE.replace("Write the complete AVM-ASM listing now.",
                                     "Write the complete Java source now.")


def format_tests(tests):
    return json.dumps(tests, indent=2, ensure_ascii=False)


def format_assumptions(items):
    if not items:
        return "(none)"
    return "\n".join("- " + a for a in items)
