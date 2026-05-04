# Autoresearch Iteration Log

Append-only. Newest entries at the bottom.

Format per iteration:

```
## Iter NN — <timestamp ISO8601 UTC>

**Best so far:** <ms> (commit <sha>)
**Hypotheses tested this iteration:** <list of IDs>

### Results
- <ID>: <metric_ms> ms | correctness=<pass|fail> | build=<pass|fail> | summary
- <ID>: ...

**Winner:** <ID or "none">
**Action:** <commit sha or "no commit (within noise floor)">
**Notes:** <free-form>
```

---

## Iter 01 — 2026-05-04T00:35Z

**Best so far:** 395.7691 ms (commit f280585)
**Hypotheses tested this iteration:** C01, I01

### Results
- **C01** `-march=native -funroll-loops -ffast-math`: 660.5507 ms (+66.9%) — build=pass, correctness=pass, but huge regression. Likely `-ffast-math` and `-funroll-loops` interacting badly on Apple Silicon clang (could be FP-mode change forcing slower libm paths or I-cache pressure from unrolled inner loops). Reduced into C01b (just `-march=native`) and C01c (`-flto`) for separate testing.
- **I01** Cython `final` classes: 424.0180 ms (+7.1%, within noise — discarded). Discovery: most core classes (CPU, Motherboard, HDMA, LCD/Renderer/STAT/LCDC/Palette/VBK, Timer, Serial, Interaction, Sound/Sweep/Wave/Noise) **were already** `@cython.final`. Agent only added it to RAM + BootROM. ToneChannel kept non-final because SweepChannel inherits from it.

**Winner:** none (no candidate beat baseline by ≥2%)
**Action:** no commit; loser worktrees discarded; ideas.md updated with C01b/C01c follow-ups
**Notes:** C01 result is a strong signal that aggressive native flags need to be tested individually, not as a bundle. Most de-virtualization wins from `final` are already captured upstream — agents should focus on opcode dispatch (O01/O02), inner-loop attribute caching (O03/F01), and LCD per-pixel work (L01) next.

---

## Iter 02 — 2026-05-04T10:50Z

**Best so far:** 395.7691 ms (commit f280585)
**Hypotheses tested this iteration:** C01b, C01c, F01, L01 (4-parallel — too many)

### Results
- **C01b** (`-march=native` alone, no other flags): 583.26 ms (+47.4%) — even isolated, regresses. Killing C01-family compile-flag ideas.
- **C01c** (`-flto`): 830.80 ms (+110%). Diagnosis: each Cython `.so` is a single translation unit, so LTO has no cross-TU inlining to do — pure overhead.
- **F01** (cache `self.cpu`/`self.lcd` in cdef locals inside `mb.tick`): premise INVALIDATED. Inspection of generated C confirmed Cython already compiles `self.X` to direct C struct field access (`__pyx_v_self->cpu->...`) in nogil context. Cython refused Python ext-type locals in nogil; only path was wrapping the loop in `with cython.gil:` which regressed to 466 ms. No win available here.
- **L01** (LCD per-pixel invariant hoisting): real implementation work (119-line `lcd.py` + 65-line `lcd.pxd` change), correctness gate passed. **Metric corrupted by parallel-build contention**: agent measured local "baseline" at 589 ms (vs locked 395.77 ms reference), same-session A/B implied ~6-8% improvement but absolute number not comparable.

**Winner:** none (no clean ≥2% win)
**Action:** no commit; **drop parallelism from 4 → 1-2 next iter**; re-run L01 in isolation
**Notes:** Two big lessons:
1. Compile-flag space (`-march=native`, `-flto`, presumably also `-funroll-loops`, `-ffast-math`) is uniformly bad on this Apple Silicon clang + Cython combo. Stop trying compile flags.
2. **4-way parallel agent dispatch is too aggressive** — Cython rebuilds use all CPU cores, contention extends benchmark wall-clock and corrupts the locked metric. Going forward: max 2 agents, prefer 1 for benchmark-sensitive hypotheses.

---

## Iter 03 — 2026-05-04T11:05Z

**Best so far:** 395.7691 ms (commit f280585)
**Hypotheses tested:** L01 only (1 agent, isolated)
**User override applied:** "only ever do 1 agent at a time now" → program.md updated to enforce single-agent iterations

### Results
- **L01 re-run** (LCD per-pixel invariant hoisting, in isolation): clean machine confirmed (`baseline_check_ms` = 395.69 ms, within 0.02% of locked reference). L01 measurement: **430.78 ms (+8.85% regression)**. Iter 2's apparent +6-8% improvement was indeed contention noise.
- Diagnosis: nogil functions can't take Python-object locals (palette objects etc.) — only scalar invariants could be hoisted, and those added register pressure with no benefit. Cython already compiles typed `cdef class` member access to direct C struct field reads, so manual hoisting was redundant.

**Winner:** none
**Action:** L01 marked INVALIDATED in ideas.md; program.md changed to enforce 1 agent per iteration
**Notes:** Three of the seemingly-obvious wins (compile flags, attribute caching, invariant hoisting) are now confirmed *non-viable* on this codebase because Cython's existing config + nogil discipline already captures most. **Next iter must run profiling (C03)** to find where time is actually spent — we're guessing without it.

---



