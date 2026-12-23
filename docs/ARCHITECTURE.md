# AVM architecture

```
 English requirement
        │
        ▼
 ┌──────────────┐  contract: main class, I/O contract, assumptions, acceptance tests
 │ 1. ANALYZE   │────────────────────────────────────────────────────────────┐
 └──────────────┘                                                            │
        │                                                                    │
        ▼                                                                    │
 ┌──────────────┐  AVM-ASM listing: JVM instructions, one per line           │
 │ 2. GENERATE  │◄──────────────────────────────┐                            │
 └──────────────┘                               │ diagnostics:               │
        │                                       │  • assembler errors        │
        ▼                                       │    (line + reason)         │
 ┌──────────────┐  .class bytes (version 49)    │  • VerifyError from JVM    │
 │ 3. ASSEMBLE  │───────────────────────────────┤  • exceptions / stderr     │
 └──────────────┘  (pure Python, no javac)      │  • expected vs actual      │
        │                                       │    stdout per failing test │
        ▼                                       │                            │
 ┌──────────────┐  real JVM: load, verify, run  │                            │
 │ 4. EXECUTE   │───────────────────────────────┘                            │
 └──────────────┘          ▲                                                 │
        │ all pass         └─────────────────────────────────────────────────┘
        ▼
 out/*.class + out/avm.json          (trace of every step in out.trace/)
```

## Components

| File | Role |
|---|---|
| `avm/assembler.py` | AVM-ASM to `.class`. Constant pool, all JVM opcodes except jsr/ret/invokedynamic, labels, switches, exception tables, automatic `wide`/`ldc_w`, stack-depth data-flow analysis (computes `max_stack` and reports underflow or inconsistent merges with line numbers), `max_locals`, default constructors, LineNumberTable (so JVM stack traces point at listing lines) |
| `avm/isa_reference.md` | The instruction-set reference the model receives as its system prompt. It doubles as human documentation |
| `avm/prompts.py` | Analyst, generator and repair prompts |
| `avm/agent.py` | The loop above, plus trace and manifest writing |
| `avm/runner.py` | Runs a class on the JVM with args and stdin, then compares output |
| `avm/llm.py` | Backends: Claude Code headless CLI, or the Anthropic SDK |
| `scripts/prove.py` | Builds every example N times and grades it against hidden tests |

## Why the JVM is a good first target

The JVM has a **verifier**. Before running a class, it proves type safety and stack
discipline, which gives the agent a precise, free correctness signal ("Expecting to find
integer on stack", "Accessing value from uninitialized register 4") that a raw machine-code
target would not. The JVM also gives the agent the whole Java standard library
(BigDecimal, collections, text formatting) without any source language, because a library call is just an
`invokevirtual`/`invokestatic` instruction.

## Why a textual listing and not raw bytes

LLMs produce text tokens. A byte-exact class file needs a constant pool with
cross-referencing indices, big-endian offsets and computed branch distances. A model would
spend its effort on bookkeeping that a ~1,200-line deterministic program does perfectly. The
listing keeps every *decision* with the model: which opcodes, in what order, which locals,
which library calls. The assembler only does the *encoding*. Nothing is optimized, reordered
or inferred, and each line becomes exactly one opcode. That is the line between an
assembler and a compiler, and it is why this counts as "no intermediary language".

A raw-bytes or machine-code target (your next step) would keep this design. Only the
encoder and the ISA reference change. The x86-64/ARM64 equivalent of the JVM verifier
would have to come from execution under a sandbox plus tests.

## Why class-file version 49

From version 50 onward the JVM's type-checking verifier needs `StackMapTable` frames at
every branch target. These are derived data (the types of every local and stack slot), so
writing them by hand is error-prone. Version 49 classes are checked by the
type-*inferencing* verifier, which derives the frames itself. The verification is just as
strict; the JVM simply does the inference. Every modern JVM still accepts version 49.

Roadmap item: compute frames in the assembler (the stack analysis already exists; it needs
type tracking added) and emit version 52/61/65 classes.

## Failure handling

* Assembler errors carry the listing line and a reason written for the model (e.g. "stack
  underflow: iadd needs 2 stack slot(s) but only 1 available").
* JVM `VerifyError`s are passed through verbatim. LineNumberTable entries map bytecode
  offsets back to listing lines, so runtime exceptions also point at the line.
* Test failures show args, stdin, expected stdout, actual stdout, stderr and exit code.
* After `--attempts` failures the build stops with a non-zero exit. Nothing is written to
  the output directory.

## Security

Generated programs run as the current user, with no sandbox in v0.1. Run untrusted
requirements inside a container.
