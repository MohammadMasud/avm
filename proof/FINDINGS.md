# Findings from the first proof runs (2026-12-22)

## 1. Direct bytecode works for typical business CLI programs

With Claude Opus 5.5 (through Claude Code), **24 of 24** direct-bytecode builds across 8
requirements passed **177 of 177** hidden human-written acceptance tests. Every build
passed on its **first** attempt. The programs ranged from 68 to about 520 instructions and
covered exact money arithmetic with `BigDecimal`, FIFO queues, sorted maps, a custom
`Comparator` class, a `String.format` and `Locale` round trip, and validation with
precise error codes. No Java source existed at any point. See [REPORT.md](REPORT.md).

## 2. Cost compared with the classic path

| Path | Builds | Hidden tests | Mean time per build | Mean LLM cost per build | Mean class size |
|---|---|---|---|---|---|
| Direct bytecode (`--via asm`) | 24/24 | 177/177 | 71 s | $0.21 | 3.5 KB |
| Via Java + javac (`--via java`) | 8/8 | 59/59 | 36 s | $0.12 | 4.3 KB |

Bytecode costs about twice as much and takes about twice as long. That makes sense: a
bytecode listing has 3–5× more tokens than the equivalent Java. Correctness was the same
in this sample. The bytecode classes are smaller because they have no debug tables beyond
line numbers, and the model writes tight code.

## 3. The weak link is writing the tests, not writing the bytecode

A smaller model (Claude Haiku 5.5, [haiku/REPORT.md](haiku/REPORT.md)) wrote correct
bytecode in 5 of 6 builds. In the sixth (`07-loan-schedule`, run 1), the **analyst** step
computed a wrong expected output for one of its own tests (payment 507.46 instead of
507.51 for a 2-month 12% loan). The **program was correct**: it printed 507.51, matching
the human oracle. It "failed" the wrong test six times in a row, and the build was
correctly refused rather than shipping something unverified.

Lessons:
* Human-supplied acceptance tests (`--tests`) are the strongest input. Treat them as part
  of the requirement.
* Roadmap: a "dispute" channel, where the coder can flag a test it believes is wrong, plus
  an independent recomputation of the disputed expectation by a second model.

## 4. The repair loop with a live model

None of the Opus builds needed a repair, so with a live model the repair path has only
handled the situation above. Its mechanics (assembler error → fix, wrong output → fix,
budget exhaustion) are covered offline by `tests/test_agent.py` with a scripted model.
Harder requirements are needed to measure repair efficiency.
