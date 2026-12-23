# AVM proof report

Generated 2026-12-22 22:42 by `scripts/prove.py`.

* JVM: `java version "1.8.0_191" / Java(TM) SE Runtime Environment (build 1.8.0_191-b12)`
* Backend: `claude-cli`, models: `claude-haiku-5-5`
* Attempt budget per build: 6 (one generation plus repairs)
* **Hidden tests** were written by a human from the requirement text. The agent never sees them. The agent writes and passes its own tests first, then grading happens separately.

## Direct bytecode (no high-level language)

| Example | Run | Built | Attempts | Hidden tests | Class files | Bytes | Time (s) | Cost ($) |
|---|---|---|---|---|---|---|---|---|
| 04-bank-ledger | 1 | yes | 1 | 6/6 | 1 | 6427 | 104.8 | 0.0151 |
| 04-bank-ledger | 2 | yes | 1 | 6/6 | 1 | 6028 | 126.9 | 0.0174 |
| 07-loan-schedule | 1 | **no** | - | - ⚠️ | - | - | 269.0 | - |
| 07-loan-schedule | 2 | yes | 1 | 10/10 | 1 | 3694 | 87.2 | 0.0115 |
| 08-inventory-fifo | 1 | yes | 1 | 6/6 | 1 | 6183 | 141.0 | 0.0203 |
| 08-inventory-fifo | 2 | yes | 1 | 6/6 | 1 | 5827 | 117.5 | 0.0162 |

**Summary:** 5/6 builds produced a passing program. 5/6 builds pass every hidden test. Across built programs, 34/34 hidden tests passed. Mean attempts 1.00. Total LLM cost $0.08.

Output directories hold only `.class` files and `avm.json`: confirmed for every build.

## Where to look

* `runs/<example>/<via>-runN/classes/`: the deliverable (`.class` files and `avm.json`)
* `runs/<example>/asm-runN/final-listing.avm`: the bytecode the agent wrote
* `runs/<example>/<via>-runN/javap.txt`: the JDK's own disassembly of the class file
* `runs/<example>/<via>-runN/hidden-test-results.txt`: grading details
* `runs/<example>/<via>-runN/trace/`: every prompt, response, listing and diagnostic, per attempt
