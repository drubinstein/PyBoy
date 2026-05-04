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

