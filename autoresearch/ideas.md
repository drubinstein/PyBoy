# Optimization Ideas — PyBoy Speed Autoresearch

This is the agent's hypothesis backlog. Each iteration the orchestrator picks
1–4 unexplored ideas, spawns parallel worktree agents to test them, and records
outcomes. Update the **Status** column after each test.

| ID  | Hypothesis (one mutable target ideal) | Expected Payoff | Risk | Status |
| --- | --- | --- | --- | --- |
| C01 | Add `-march=native -funroll-loops -ffast-math` to `setup.py` `extra_compile_args` (on top of `-O3`) | high | breaks portability of wheels | TRIED iter 1 — REGRESSION 660.55ms (+66.9%); -ffast-math + -funroll-loops hurt; isolate `-march=native` alone next |
| C01b | Just `-march=native` alone (no `-funroll-loops`, no `-ffast-math`) appended to cflags | high | none | TRIED iter 2 — REGRESSION 583.26ms (+47.4%); -march=native alone still hurts on Apple Silicon clang |
| C01c | Just `-flto` (link-time optimization) appended to cflags + extra_link_args | medium | longer build | TRIED iter 2 — REGRESSION 830.80ms (+110%); each Cython .so is single TU so LTO has nothing to inline cross-TU and adds overhead |
| C02 | Add `cython: boundscheck=False, wraparound=False, cdivision=True, initializedcheck=False, language_level=3` directives at top of all `.py` files in `pyboy/core/` that compile to Cython | high | masks real bugs if added blindly — verify each file individually | already-applied-globally (setup.py compiler_directives covers all of these); only worth file-level overrides for new directives |
| C03 | Profile with `cProfile` on `default_rom` + `cpu_instrs` for one round of the benchmark, dump top 30 functions, target the hottest with subsequent iterations | research | none | unexplored |
| O01 | In `cpu.py`, replace per-opcode dispatch with a precomputed C function-pointer table (or Cython `cdef` opcode handlers + indexed array) — current dispatch is via Python opcode lookup | high | requires touching `opcodes_gen.py` | unexplored |
| O02 | Inline the hottest opcodes (LD r,r ; NOP ; JR ; INC r) directly in the fetch-decode loop in `cpu.py` instead of dispatching | medium | code bloat | unexplored |
| O03 | Cache `mb.cpu`, `mb.lcd`, `mb.timer` lookups in local `cdef` variables inside the per-tick inner loop in `mb.py` | medium | none | unexplored |
| M01 | Type-narrow `uint8_t` / `uint16_t` declarations in `cpu.pxd`, `mb.pxd`, `lcd.pxd` — find any `int` declarations that should be sized | medium | wraparound bugs if narrowing is wrong | unexplored |
| M02 | Replace any Python-list backing in `ram.py` / `lcd.py` with `cdef uint8_t[:]` memoryviews | medium | API changes if these are exported | unexplored |
| L01 | In `lcd.py` PPU rendering, lift loop-invariants out of the per-pixel inner loop (palette lookups, sprite-flag tests) | medium | none | unexplored |
| L02 | Skip per-pixel work when the entire scanline has not changed (dirty-line caching) — only valid if game does not rely on mid-scanline changes for the test ROMs | medium | breaks acid2 if implemented carelessly | unexplored |
| S01 | Sound: avoid sample-rate-down-conversion when sound is disabled or when no audio sink is connected (`window="null"`) | low-medium | none | unexplored |
| T01 | Timer: replace per-tick branch-heavy DIV/TIMA accumulator with a precomputed cycle-bucket increment | low-medium | none | unexplored |
| I01 | Use Cython `final` on classes in `core/` to enable de-virtualization | medium | minor — class extension breaks | TRIED iter 1 — most classes (CPU, MB, LCD, Renderer, Timer, Serial, Interaction, Sound family) already had `@cython.final`; only RAM + BootROM unmarked, marking those gave 424ms (no improvement, within noise) |
| I02 | Add `@cython.cfunc` / `cpdef` annotations on hot helper methods in `cpu.py` that are currently `def` | medium | none | unexplored |
| B01 | Try LLVM/Clang via `CC=clang CXX=clang++` for the Cython build (vs. system gcc) | low | none | unexplored |
| P01 | Profile-guided optimization (PGO): two-stage build, train on benchmark, recompile with `-fprofile-use` | high | complex; only tractable if base build pipeline cooperates | unexplored |
| F01 | Find and eliminate Python attribute access (`self.x`) that should be local in the per-tick loops | medium | none | INVALIDATED iter 2 — Cython already compiles `self.X` to direct C struct field access in nogil context (verified by reading generated C); Python locals for ext types disallowed in nogil; no win possible here |
| L01 | LCD per-pixel inner-loop invariant hoisting (palette base, scroll regs, sprite-flag tests) | medium-high | dmg_acid2 sensitive | INVALIDATED iter 3 — re-ran in isolation with clean baseline_check 395.69ms; L01 result 430.78ms (+8.85% regression). Scalar-only hoists (after dropping invalid Python-object hoists in nogil) added register pressure with no benefit; Cython already does direct C struct field access on typed members. Iter 2's apparent win was contention noise. |
| F02 | Replace any `dict` lookups in hot paths with C arrays | low-medium | none | unexplored |

## Tried (chronological)

(empty — fill via log.md as iterations complete)

## Failed (with reason)

(empty)
