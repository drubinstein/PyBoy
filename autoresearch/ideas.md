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
| C03 | Profile with `cProfile` on `default_rom` + `cpu_instrs` for one round of the benchmark, dump top 30 functions, target the hottest with subsequent iterations | research | none | DONE iter 4 — cProfile is BLIND to Cython nogil hot path (reports 2 calls in 0.000s for 600 ticks). Used Apple Instruments xctrace at 1kHz instead with `GITHUB_ACTIONS=1` build to keep symbols. Top leaf hot funcs: Motherboard.getitem 13.4%, LCD.tick 11.8%, opcodes.execute_opcode dispatch 10.9%, Motherboard.getitem_io_ports 4.5%, Motherboard.setitem 4.2%. See `autoresearch/profile_iter4.md` for full report + new candidate hypotheses MB01/O01b/MB02/L01b/S01b/G01 |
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
| MB01 | Replace `Motherboard.getitem`/`setitem` if/elif chain with a 16-entry page-dispatch table indexed by `(i >> 12)`. #1 leaf func at 13.4% per iter 4 profile | high | mishandling MBC banks if dispatch table is wrong — must preserve cart bank-switching writes | **WINNER iter 5** — Shape A (chained `if page == N` after `cdef int page = i >> 12`) compiled by Cython→clang to dense switch jump table. Locked metric 353.84 ms (verified post-merge), **10.6% improvement** over 395.77 baseline. Commit 703b8f7. All 5 ROMs improved. Correctness gate clean. Best win in 5 iterations — confirms the iter 4 profile call. |
| O01b | Replace 512-way if/elif in `opcodes.execute_opcode` (opcodes.py:5591) with C function-pointer table or computed-goto. Touches `opcodes_gen.py` + `opcodes.py`. 10.9% leaf, 49% inclusive per iter 4 profile | high | regenerated opcode code may diverge from existing Cython optimizations; also 0xCB prefix needs handling | INCONCLUSIVE iter 6 — implementation works (build/correctness pass), but verification on loaded machine (load avg 20-29) showed huge round-to-round variance (single-run ranges 418-459 ms baseline, 361-420 / 423-437 with patch). Same-session A/B suggested ~5% improvement on loaded system but 2nd run showed neutral. Cannot verify ≥2% over locked 353.84 best because both conditions sat at 400-430 ms abs. Patch saved at `autoresearch/o01b_pending.patch` for clean re-test in future iteration when load drops. |
| MB02 | Inline `getitem_io_ports`/`setitem_io_ports` (4.5%+2.2% leaf) into `LDH_E0`/`LDH_F0`/`LD_FA`/`LD_EA` opcode handlers, eliminating a function-call boundary on the most-common I/O ops | medium | code duplication if I/O paths drift | unexplored |
| L01b | Refactor `LCD.tick` (lcd.pyx) at 11.8% leaf — heavier than the entire CPU subsystem. Sub-target: `Renderer.scanline_sprites`. **Not** the invalidated L01 (per-pixel hoisting); this is structural | medium-high | dmg_acid2 sensitive | unexplored |
| S01b | Vectorize per-channel `Sound.tick`/`ToneChannel.tick`/`NoiseChannel.tick`/`WaveChannel.tick` — combined ~9% leaf. Replace per-cycle iteration with a single arithmetic update per `tick(N)` call | medium | sound timing accuracy | unexplored |
| G01 | GIL acquire/release accounts for 4.5% in tick chain (PyGILState_Ensure 2.25% + take_gil 1.69% + pthread_mutex_lock 0.6%). `pyboy.py:613` re-acquires GIL for breakpoint handling — fast-path that stays nogil end-to-end when no breakpoints set | medium | breakpoint feature regression | unexplored |
| C02b | Move 0xCB-prefix branch out of `CPU.fetch_and_execute`'s hot path — let dispatch indices 0x100-0x1FF directly handle CB-prefixed opcodes (the table already supports it; entry-point branch is what's hot) | low-medium | none | unexplored |

## Tried (chronological)

(empty — fill via log.md as iterations complete)

## Failed (with reason)

(empty)
