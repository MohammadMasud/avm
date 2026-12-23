# AVM: Agent Virtual Machine

**Business requirement in human language in. Runnable JVM `.class` file out. No programming language in between.**

```
$ python3 -m avm build examples/05-invoice/requirement.md -o out/invoice
AVM build: 05-invoice  (via asm, backend claude-cli)
[1/5] analyzing requirement
    analyze-1: 32s, $0.088
      main class InvoiceCalculator, 8 acceptance tests (derived by analyst from requirement)
[2/5] generating bytecode (attempt 1)
    generate: 41s, $0.140
[3/5] assembling
[4/5] running 8 tests on the JVM
      -> PASS (8/8 tests)
done: 1 class file(s) in out/invoice (1 attempt(s), 75s)

$ printf 'Widget;3;19.99\nGadget deluxe;1;5\n' | java -cp out/invoice InvoiceCalculator
Widget x3 @ 19.99 = 59.97
Gadget deluxe x1 @ 5.00 = 5.00
Subtotal: 64.97
Discount: 0.00
Tax: 5.36
Total: 70.33
```

(This is a real run from `proof/runs/05-invoice/asm-run1/`. The 221-line bytecode listing the
agent wrote is in `final-listing.avm` next to it.)

Nobody wrote Java, Kotlin or any other source code, and no compiler ran. An LLM read the
requirement and wrote the program **as JVM instructions**. AVM encoded them into a class
file, and the real JVM verified it, ran it and judged it.

## The idea

Today, software has three layers: **intent** (requirements), **source code** (Java,
Python…), and the **executable** (bytecode or machine code). The middle layer exists because
humans can't write bytecode productively. An AI agent can. AVM is an experiment that removes
the middle layer:

```
classic:  requirement ──human──► Java source ──javac──► bytecode ──► JVM
AVM:      requirement ──agent───────────────────────► bytecode ──► JVM
```

The durable artifacts become the **requirement** (what people want) and the **executable**
(what the machine runs). Everything the agent produces along the way is a disposable trace.

## Does it work? (the proof)

`scripts/prove.py` builds eight business requirements, from a greeting up to a bank ledger,
an invoice calculator, a loan amortization schedule and FIFO inventory costing. Each is built several times, and every
build is graded against **hidden acceptance tests written by a human**. The agent never sees
those tests.

| | Builds passing | Hidden tests passed | First-attempt passes | Mean time / cost per build |
|---|---|---|---|---|
| **Direct bytecode** (Claude Opus 5.5, 3 runs × 8 requirements) | **24 / 24** | **177 / 177** | 24 / 24 | 71 s / $0.21 |
| Baseline via Java + javac (1 run × 8) | 8 / 8 | 59 / 59 | 8 / 8 | 36 s / $0.12 |
| Direct bytecode with a small model (Claude Haiku 5.5, 2 runs × 3 hardest) | 5 / 6 | 34 / 34 | 5 / 6 | n/a |

The single failure is instructive. The small model's *program* was right, but its own
analyst step had computed a wrong expected value. The build was refused instead of shipped.
See [`proof/FINDINGS.md`](proof/FINDINGS.md).

Full report: [`proof/REPORT.md`](proof/REPORT.md). Every artifact is committed under
`proof/runs/`, including the `.class` files, the bytecode listing the agent wrote, `javap`
disassembly, the hidden-test results, and a full trace of each prompt and response.

Check the proof without any LLM:

```sh
python3 scripts/regrade.py   # re-runs the committed .class files against the hidden tests
```

## How it works

```
requirement ─► 1 ANALYZE ─► 2 GENERATE ─► 3 ASSEMBLE ─► 4 EXECUTE on JVM ─► .class
                (contract     (JVM           (pure Python,      │
                 + tests)      instructions)   no javac)         │ failures, VerifyErrors,
                                   ▲                             │ wrong output
                                   └────────── 5 REPAIR ◄────────┘
```

1. **Analyze.** The LLM turns the requirement into a precise contract: main class, I/O
   format, exit codes, the assumptions it had to make, and acceptance tests.
2. **Generate.** The LLM writes the program in **AVM-ASM**, a line-per-instruction spelling
   of JVM bytecode (`iload_1`, `invokevirtual …`, `if_icmpge Loop`). See
   [`avm/isa_reference.md`](avm/isa_reference.md).
3. **Assemble.** [`avm/assembler.py`](avm/assembler.py) encodes each line into exactly one
   opcode: constant pool, branch offsets, exception tables, stack-depth analysis. It does
   no compilation, optimization or inference.
4. **Execute.** Every test runs on a real JVM. The JVM's bytecode verifier is a free,
   strict correctness check.
5. **Repair.** Assembler errors (with line numbers), `VerifyError`s, exceptions and
   expected-vs-actual output go back to the LLM until all tests pass.

The output directory contains **only `.class` files and `avm.json`** (a manifest with
hashes, contract, assumptions and attempt history).

More detail: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## Quick start

Requirements: Python ≥ 3.8 (standard library only), and a JDK or JRE (`java`; `javap` is
optional). For the LLM, you need one of:

* [Claude Code](https://claude.com/claude-code), logged in. This is the default: AVM runs
  `claude -p` with all tools disabled.
* The Anthropic SDK: `pip install anthropic`, then
  `ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart`.
  Use `--backend anthropic`.

```sh
git clone <this repo> avm && cd avm

# offline: assembler + agent-loop tests (scripted model, no network)
python3 -m unittest discover -s tests -v

# build a requirement
python3 -m avm build examples/04-bank-ledger/requirement.md -o out/bank
printf 'OPEN alice 100\nWITHDRAW alice 30.5\nBALANCE alice\n' | java -cp out/bank BankLedger

# or write a requirement inline
python3 -m avm build "Read integers from stdin, one per line, and print their median with one decimal." -o out/median

# grade a build against your own tests
python3 -m avm verify out/bank examples/04-bank-ledger/hidden-tests.json

# compare with the classic path (LLM writes Java, javac compiles it)
python3 -m avm build examples/04-bank-ledger/requirement.md -o out/bank-java --via java

# see the bytecode
python3 -m avm dis out/bank/BankLedger.class
```

The main class name is chosen by the analyst; `out/<x>/avm.json` records it, and
`python3 -m avm run out/<x> [args]` uses it.

### Write your own requirement

Plain English or Markdown. Be explicit about input format, output format and error
messages, the same way you would brief a contractor. If you also have acceptance tests,
pass them with `--tests tests.json` (same format as `examples/*/hidden-tests.json`); they
replace the agent-generated ones.

## What this is, and what it isn't (yet)

* ✅ A working pipeline from English to a verified, runnable `.class`, with no source language and no compiler.
* ✅ A real assembler covering the JVM instruction set (except `jsr`/`ret`/`invokedynamic`), with diagnostics designed for an agent to act on.
* ✅ An honest evaluation: hidden tests, repeat runs, and every trace committed.
* ⚠️ Command-line programs only (args, stdin, stdout, exit code).
* ⚠️ Emits class-file version 49 (no lambdas or `invokedynamic`; runs on every modern JVM). See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md#why-class-file-version-49).
* ⚠️ No sandbox: generated programs run as your user.
* ⚠️ Not a virtual machine yet. Today, the "VM" is the agent plus the JVM.

## Roadmap

1. Compute StackMapTable frames and emit modern class files (Java 21+).
2. Multi-class domain models, file and HTTP I/O, and packaging as a runnable JAR.
3. A "dispute the test" channel, so the coder can challenge a wrong expected output.
4. Sandboxed execution (container worker).
5. Next target: drop the JVM and emit native machine code (x86-64 / ARM64) or WebAssembly,
   using the same loop with a different encoder and ISA reference.

Findings so far, including cost against the Java path and where it breaks:
[`proof/FINDINGS.md`](proof/FINDINGS.md).

## Repository layout

```
avm/assembler.py        AVM-ASM → .class encoder (pure Python)
avm/isa_reference.md    the instruction-set reference given to the model
avm/agent.py            analyze → generate → assemble → execute → repair loop
avm/prompts.py          all prompts in one place
avm/runner.py           JVM test runner
avm/llm.py              model backends (Claude Code CLI, Anthropic SDK)
avm/cli.py              `python3 -m avm …`
examples/               requirements + hidden tests (+ a hand-written listing)
proof/                  REPORT.md and every artifact from the proof runs
scripts/prove.py        reproduce the proof
scripts/regrade.py      re-grade committed artifacts without an LLM
docs/                   architecture and assumptions
tests/                  offline test suite
```

## License

MIT
