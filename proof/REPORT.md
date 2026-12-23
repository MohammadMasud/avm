# AVM proof report

Generated 2026-12-22 22:37 by `scripts/prove.py`.

* JVM: `java version "1.8.0_191" / Java(TM) SE Runtime Environment (build 1.8.0_191-b12)`
* Backend: `claude-cli`, models: `claude-opus-5-5, claude-opus-5-6`
* Attempt budget per build: 6 (one generation plus repairs)
* **Hidden tests** were written by a human from the requirement text. The agent never sees them. The agent writes and passes its own tests first, then grading happens separately.

## Direct bytecode (no high-level language)

| Example | Run | Built | Attempts | Hidden tests | Class files | Bytes | Time (s) | Cost ($) |
|---|---|---|---|---|---|---|---|---|
| 01-greeting | 1 | yes | 1 | 5/5 | 1 | 1115 | 31.6 | 0.0622 |
| 01-greeting | 2 | yes | 1 | 5/5 | 1 | 1203 | 31.9 | 0.0633 |
| 01-greeting | 3 | yes | 1 | 5/5 | 1 | 1081 | 29.3 | 0.0575 |
| 02-shipping-cost | 1 | yes | 1 | 12/12 | 1 | 2425 | 54.1 | 0.1471 |
| 02-shipping-cost | 2 | yes | 1 | 12/12 | 1 | 1956 | 39.6 | 0.112 |
| 02-shipping-cost | 3 | yes | 1 | 12/12 | 1 | 2039 | 41.2 | 0.1195 |
| 03-password-policy | 1 | yes | 1 | 5/5 | 1 | 3024 | 62.1 | 0.1901 |
| 03-password-policy | 2 | yes | 1 | 5/5 | 1 | 2475 | 51.4 | 0.1504 |
| 03-password-policy | 3 | yes | 1 | 5/5 | 1 | 2443 | 51.4 | 0.14 |
| 04-bank-ledger | 1 | yes | 1 | 6/6 | 1 | 5741 | 115.0 | 0.3578 |
| 04-bank-ledger | 2 | yes | 1 | 6/6 | 1 | 5851 | 108.9 | 0.3302 |
| 04-bank-ledger | 3 | yes | 1 | 6/6 | 1 | 5769 | 109.3 | 0.3219 |
| 05-invoice | 1 | yes | 1 | 9/9 | 1 | 3078 | 74.7 | 0.2273 |
| 05-invoice | 2 | yes | 1 | 9/9 | 1 | 3090 | 71.7 | 0.2065 |
| 05-invoice | 3 | yes | 1 | 9/9 | 1 | 3133 | 69.8 | 0.2047 |
| 06-word-frequency | 1 | yes | 1 | 6/6 | 2 | 3863 | 56.2 | 0.1708 |
| 06-word-frequency | 2 | yes | 1 | 6/6 | 2 | 4211 | 58.5 | 0.168 |
| 06-word-frequency | 3 | yes | 1 | 6/6 | 2 | 4907 | 71.4 | 0.1958 |
| 07-loan-schedule | 1 | yes | 1 | 10/10 | 1 | 2822 | 91.7 | 0.2309 |
| 07-loan-schedule | 2 | yes | 1 | 10/10 | 1 | 3110 | 93.8 | 0.2386 |
| 07-loan-schedule | 3 | yes | 1 | 10/10 | 1 | 2922 | 91.8 | 0.2218 |
| 08-inventory-fifo | 1 | yes | 1 | 6/6 | 1 | 5306 | 115.3 | 0.3266 |
| 08-inventory-fifo | 2 | yes | 1 | 6/6 | 3 | 6667 | 98.9 | 0.3531 |
| 08-inventory-fifo | 3 | yes | 1 | 6/6 | 2 | 6054 | 95.3 | 0.3275 |

**Summary:** 24/24 builds produced a passing program. 24/24 builds pass every hidden test. Across built programs, 177/177 hidden tests passed. Mean attempts 1.00. Total LLM cost $4.92.

Output directories hold only `.class` files and `avm.json`: confirmed for every build.

## Baseline: via Java source + javac

| Example | Run | Built | Attempts | Hidden tests | Class files | Bytes | Time (s) | Cost ($) |
|---|---|---|---|---|---|---|---|---|
| 01-greeting | 1 | yes | 1 | 5/5 | 1 | 1322 | 18.3 | 0.0531 |
| 02-shipping-cost | 1 | yes | 1 | 12/12 | 1 | 2145 | 25.4 | 0.0831 |
| 03-password-policy | 1 | yes | 1 | 5/5 | 1 | 2854 | 33.9 | 0.1062 |
| 04-bank-ledger | 1 | yes | 1 | 6/6 | 1 | 5872 | 47.9 | 0.1656 |
| 05-invoice | 1 | yes | 1 | 9/9 | 2 | 4735 | 38.5 | 0.1302 |
| 06-word-frequency | 1 | yes | 1 | 6/6 | 1 | 5512 | 34.7 | 0.1041 |
| 07-loan-schedule | 1 | yes | 1 | 10/10 | 1 | 3974 | 49.0 | 0.1513 |
| 08-inventory-fifo | 1 | yes | 1 | 6/6 | 4 | 8294 | 42.7 | 0.1319 |

**Summary:** 8/8 builds produced a passing program. 8/8 builds pass every hidden test. Across built programs, 59/59 hidden tests passed. Mean attempts 1.00. Total LLM cost $0.93.

## Where to look

* `runs/<example>/<via>-runN/classes/`: the deliverable (`.class` files and `avm.json`)
* `runs/<example>/asm-runN/final-listing.avm`: the bytecode the agent wrote
* `runs/<example>/<via>-runN/javap.txt`: the JDK's own disassembly of the class file
* `runs/<example>/<via>-runN/hidden-test-results.txt`: grading details
* `runs/<example>/<via>-runN/trace/`: every prompt, response, listing and diagnostic, per attempt
