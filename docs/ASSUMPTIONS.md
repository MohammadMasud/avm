# Assumptions and decisions to review

I built this overnight without being able to ask you questions. Each item below is a
decision I made on your behalf. They are grouped by how much they matter.

## A. Decisions that shape the experiment

1. **The agent writes JVM bytecode, not Java.** You said you didn't care whether the agent
   went through `.java` first. Your stated goal is to remove the intermediate high-level
   language, so the default path (`--via asm`) has the LLM emit JVM instructions directly.
   A tiny assembler turns them into a `.class` with no compiler involved. I kept a
   `--via java` baseline (LLM → Java → javac) so you can compare the two honestly.
   *Check:* are you comfortable calling a textual instruction listing "no
   intermediary"? It is a one-to-one spelling of the bytecode, like hex with mnemonics,
   not a language with its own semantics. The next step you described (emitting bytes
   directly) would only swap the spelling. See `docs/ARCHITECTURE.md` §"Why a textual
   listing and not raw bytes".

2. **Class-file version 49 (Java 5 format).** Newer formats require StackMapTable frames,
   which are hard to get right by hand and add nothing to the experiment. Version 49
   classes run and are verified on every current JVM (tested here on Java 8). The trade-off is that
   the agent cannot use `invokedynamic` (lambdas), so it writes comparators as
   small classes and builds strings with StringBuilder. *Check:* if you need Java 21
   class files, the next step is computing stack-map frames in the assembler. That is
   about 300 more lines; see the roadmap.

3. **"Program" means a command-line program.** It takes input from arguments and stdin,
   writes output to stdout, and reports status through its exit code. This is the smallest
   interface that can be tested end to end. HTTP services, GUIs, files and databases are
   out of scope for v0.1.

4. **Correctness means passing acceptance tests on a real JVM.** The agent first turns the
   requirement into a contract plus acceptance tests (the "analyst" step). It then loops
   until its program passes those tests. To keep the agent from grading its own work,
   every example also has **hidden tests** that I wrote from the requirement text alone.
   The agent never sees them. `scripts/prove.py` grades against those.
   *Check:* I generated the hidden-test expectations with a throwaway Python oracle so the
   arithmetic was not done by hand. That oracle is deliberately not in the repo.

5. **LLM backend.** No `ANTHROPIC_API_KEY` was set on this machine, but Claude Code was
   logged in. The default backend therefore runs Claude Code headless (`claude -p`, all tools
   disabled), so it acts purely as a model. The proof runs used whichever model your Claude
   Code is configured with; `proof/REPORT.md` records it (Claude Opus 5.5). There is also an
   `anthropic` SDK backend (default model `claude-opus-5-6`, adaptive thinking, streaming).
   **It is untested**, because there was no key and this machine's Python 3.8 is too old for
   the current SDK. *Check:* try `--backend anthropic` on Python ≥ 3.10 with
   `ant auth login` or `ANTHROPIC_API_KEY` set.

6. **Proof runs cost real money.** I ran 38 builds overnight through your Claude Code login:
   24 bytecode builds and 8 Java-baseline builds on Opus 5.5 (about $5.85, as reported by
   Claude Code), plus 6 Haiku 5.5 builds (about $0.08). The reports list per-build costs.

## B. Implementation choices

7. **Output comparison ignores trailing whitespace** at line ends and trailing blank lines.
   Everything else must match exactly, including the exit code (default 0).
8. **The assembler computes `max_stack`/`max_locals`** and adds a default constructor when a
   class has none. This removes two of the most common hand-written bytecode mistakes
   without changing the program's meaning.
9. **Attempt budget of 6** per build (one generation plus up to five repairs). Each repair
   prompt is stateless: requirement, contract, last listing and diagnostics. There is no
   long chat history.
10. **The analyst can be wrong.** If it writes a wrong expected output, the coder will try to
    match the wrong test. Mitigations: tests you pass with `--tests` replace the generated
    ones, and the analyst is told to copy examples verbatim. There is no "dispute this test"
    channel yet (roadmap). **This did happen once**, with Haiku. See `proof/FINDINGS.md` §3.
11. **Traces are kept** (prompts, responses, listings, diagnostics per attempt) next to the
    output in `<out>.trace/`. The output directory contains only `.class` files and
    `avm.json`.
12. **Python ≥ 3.8, standard library only** for the core. That matches this machine and your
    `agentascompiler` project.
13. **License: MIT.** Change `LICENSE` if you prefer something else before publishing.
14. **Name and wording.** I used "AVM: Agent Virtual Machine" as you described it. The README
    says plainly what it is today: an agent plus an assembler that targets the real JVM, not
    a virtual machine yet.
15. **Not committed to git.** I ran `git init`, but nothing is committed. Review the files,
    then make the first commit and push yourself.

## C. Things I noticed but did not do

* There is no sandbox. Generated programs run on your machine as your user, like
  `agentascompiler`'s `--trusted-host-demo`. Before running untrusted requirements, run
  builds in a container (your `agentascompiler` Docker worker would fit).
* I tested only on Java 8 (the only JVM installed here). Version-49 classes are supported by
  Java 11/17/21/25 as well, but I could not run them on those versions tonight.
* The proof set has eight requirements. That is enough to show the idea works, not enough to
  measure how reliable it is. Add harder examples (state machines, recursion, larger domain
  models) to `examples/` and rerun `scripts/prove.py`.
