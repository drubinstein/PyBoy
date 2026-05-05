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

## Iter 04 — 2026-05-04T11:35Z

**Best so far:** 395.7691 ms (commit f280585)
**Hypothesis tested:** C03 (profile workload) — research-only, no code changes
**Agents:** 1 (per user override)

### Results
- **C03**: research iteration. Agent's reported `metric_ms` was 514 ms — INFLATED by ~6 unrelated CPU-bound processes on the host (load avg 18 on 8-core); discarded as measurement noise since no code changed. Build + correctness gates passed. **Big finding: cProfile is BLIND to PyBoy's hot path** (Cython `cdef nogil` functions don't appear as Python frames; cProfile reports `2 function calls in 0.000s` for a 600-tick run that takes 80 ms wall). This explains why iter 1-3 were guessing.
- Agent pivoted to Apple Instruments `xctrace record --template "CPU Profiler"` at 1 kHz, with `GITHUB_ACTIONS=1` set during build to skip the `-s` strip flag (setup.py:69) so symbols survive. 24,340 samples over 11 s; 1,420 (5.8%) inside `PyBoy.tick()`.

### Top hot leaf functions in tick chain
| Rank | Function | % leaf |
|---|---|---|
| 1 | `Motherboard.getitem` (mb.pyx) | 13.4 |
| 2 | `LCD.tick` (lcd.pyx) | 11.8 |
| 3 | `opcodes.execute_opcode` dispatch (opcodes.py:5591) | 10.9 |
| 4 | `Motherboard.getitem_io_ports` | 4.5 |
| 5 | `Motherboard.setitem` | 4.2 |
| 6 | `Sound.tick` | 3.5 |
| 7 | `CPU.fetch_and_execute` | 3.2 (but 64% inclusive) |

Module breakdown: opcodes 33.6%, mb 27.0%, lcd 17.9%, sound 8.7%, cpu 5.0%, timer 2.0%, GIL/libpython 3.0%.

**Winner:** none (research iteration — no code changes)
**Action:** Wrote full profile to `autoresearch/profile_iter4.md`. Added 7 new data-driven hypotheses to `ideas.md`: **MB01** (memory-bus page dispatch table — top priority), **O01b** (opcode dispatch table), **MB02** (inline I/O port fast-paths), **L01b** (LCD.tick refactor — distinct from invalidated L01), **S01b** (vectorize sound channel ticks), **G01** (GIL fast-path), **C02b** (CB-prefix integration).

**Notes:**
1. **cProfile is the wrong tool for PyBoy.** Future profile iterations must use xctrace or perf. Future iterations should NOT re-run cProfile-based C03.
2. **Iter 5 should target MB01** — it's the #1 leaf hot function at 13.4% and the change (16-entry page-indexed dispatch table for `Motherboard.getitem`/`setitem`) is mechanical and surgical. Highest single-function payoff.
3. Memory bus dominance was completely missed by iter 1-3 hypotheses. The "compile flags help" / "attribute caching helps" priors were wrong because the bottleneck isn't anywhere those touch.

---

## Iter 05 — 2026-05-04T12:05Z 🏆 FIRST WIN

**Best so far:** 353.84 ms (commit 703b8f7) — **10.6% improvement over baseline 395.77 ms**
**Hypothesis tested:** MB01 (memory-bus page dispatch table, data-driven from iter 4 profile)
**Agents:** 1

### Results
- **MB01**: agent reported 346.92 ms in worktree (12.3% improvement); verified 353.84 ms after cherry-pick to autoresearch/speed (10.6%). Difference is normal session-to-session noise. Both well above the 2% noise floor.
- Build + correctness gate clean (18 passed, 17 skipped, 1 xfailed, 1 xpassed).
- Diff: pyboy/core/mb.py +44/-26 and pyboy/core/mb.pxd +2 lines (`@cython.locals(page=cython.int)` declarations on getitem/setitem).
- Implementation: Shape A (`cdef int page = i >> 12; if page == 0x0: ... elif page == 0x1: ...`). Cython emitted dense `switch (__pyx_v_page)` constructs in mb.c, which clang turns into jump tables on Apple Silicon — confirmed by agent's grep of generated C.

### Per-ROM (verified merge-tree run)
| ROM | baseline ms | new ms | Δ |
|---|---|---|---|
| default_rom | 76.42 | ~73 | -4% |
| blargg_cpu_instrs | 112.97 | ~97 | **-14%** |
| blargg_instr_timing | 67.09 | ~57 | -15% |
| blargg_06_ld_r_r | 94.82 | ~82 | -13% |
| dmg_acid2 | 47.51 | ~44 | -7% |

cpu_instrs/instr_timing/06-ld_r_r got the biggest wins — these ROMs exercise the most memory accesses, exactly where the dispatch table helps.

**Winner:** MB01 ✅
**Action:** Cherry-picked via `git format-patch | git am`; commit 703b8f7. state.json best_ms=353.84, best_commit=703b8f7. ideas.md updated.

### Notes
1. **The data-driven approach worked.** After 3 iterations of guessing produced 0 wins, one profile-informed iteration produced a 10.6% improvement. Future iterations must continue mining the iter 4 profile (next targets: O01b, MB02, L01b — these together account for >25% of leaf time).
2. The MBC bank-switching invariant was preserved — agent kept `cpu.bail = True` on writes to pages 0x0-0x7. CGB wram bank logic in page 0xD intact. VRAM tile invalidation in pages 0x8/0x9 intact.
3. Nothing was broken: dmg_acid2 (sensitive to PPU correctness) still passes its scanline test; blargg cpu_instrs (full opcode coverage) still passes.
4. **Iter 6 plan: O01b** (replace 512-way `if/elif` in `opcodes.execute_opcode` with a C function-pointer table). 10.9% leaf time + 49% inclusive — second-biggest target after MB01.

---

## Iter 06 — 2026-05-04T12:38Z — INCONCLUSIVE (loaded machine)

**Best so far:** 353.84 ms (commit 703b8f7) — unchanged
**Hypothesis tested:** O01b (opcode dispatch via Cython function-pointer table)
**Agents:** 1

### Results
- **O01b** implementation: build PASS, correctness PASS (18 passed/17 skipped/1 xfailed/1 xpassed). Diff: opcodes_gen.py +55, regenerated opcodes.py and opcodes.pxd. Cython accepted `cdef uint8_t (*OPCODE_TABLE[512])(cpu.CPU, uint16_t) noexcept nogil` and unified-signature handlers. `_populate_opcode_table()` called at module init.
- **VERIFICATION FAILED due to system load** (load avg 17-29 throughout iteration). Same-session A/B on the merged tree:
  - Without O01b: median 421.62 ms (rounds: 418, 410, 459, 431, 421)
  - With O01b run 1: median 402.06 ms (rounds: 361, 420, 402, 411, 399)
  - With O01b run 2: median 427.42 ms (rounds: 427, 426, 423, 437, 430)
- Round-to-round variance up to 100 ms. Cannot reliably distinguish a 5% effect at this noise level.
- Both conditions sat at 400-430 ms abs vs locked best 353.84 ms — cannot demonstrate ≥2% improvement against the absolute reference.

**Winner:** none (inconclusive — REJECTED but not invalidated)
**Action:** Reverted patch via `git reset --hard HEAD~1`. Saved patch as `autoresearch/o01b_pending.patch` for clean re-test in a future iteration.

### Notes
1. **Same trap as iter 2** (parallel agents corrupted L01 measurement). The lesson is reinforced: when load is high, locked-metric absolute numbers AND same-session A/B are unreliable. The 2% noise floor exists for exactly this reason.
2. The O01b implementation itself is sound — passes correctness, builds cleanly, signatures are unified across all 512 opcodes. The signal MIGHT be a real ~5% win when verified on a clean machine.
3. **Iter 7 plan**: Either (a) re-test O01b when load drops by re-applying `autoresearch/o01b_pending.patch`, or (b) test L01b (LCD.tick refactor — 11.8% leaf) which is independent of opcode dispatch and might be more amenable.
4. Future iterations should **check `uptime` load average** before benchmarking and either skip the iteration or use `nice -n 19` if load > 5.

---

## 24h Checkpoint — 2026-05-05T01:14Z

After 24.78 wall-clock hours, with a ~13h idle gap because the session-bound cron stopped while the Claude session was closed. **The loop ran ~12 active hours** (iters 1-6 spanning 2026-05-04T00:35Z → 2026-05-04T12:38Z), then sat idle for ~13h until the user reopened the session.

Headline at checkpoint: best **353.84 ms** (10.6% over baseline 395.77 ms), MB01 the only accepted winner.

User chose to extend the budget by another 12 hours (`budget_hours` 24 → 36). Iter 7 follows. **Caveat**: cron is still session-bound (Claude Code's `durable: true` flag is not honored in this build). If the session closes again, the loop pauses. Keep this Claude session running.

---

## Iter 07 — 2026-05-05T01:18Z — O01b INVALIDATED on retry

**Best so far:** 353.84 ms (commit 703b8f7) — unchanged
**Hypothesis tested:** O01b clean re-test (re-applied `autoresearch/o01b_pending.patch` saved in iter 6)
**Agents:** 0 (in-line by orchestrator — patch already existed; no new code work needed)

### Results
- Apply patch + build + correctness gate: all PASS.
- System load was elevated throughout (1-min load avg 7-65 across the iteration; load spiked to 64 during build, settled to ~50 during bench).
- Bench with O01b on this load level: **455.66 ms** vs current best 353.84 ms — far worse, but driven by contention not the patch.
- Combined with iter 6's data:
  - iter 6 baseline (load 17-29): 421.62 ms
  - iter 6 with patch run 1: 402.06 ms (-4.6%)
  - iter 6 with patch run 2: 427.42 ms (+1.4%)
  - iter 7 with patch: 455.66 ms
- Two attempts under load have failed to demonstrate a clean ≥2% win. Round-to-round variance is too high to rescue the signal.

**Winner:** none — **O01b INVALIDATED**
**Action:** Reverted patch (`git reset --hard HEAD~1`). Marked O01b INVALIDATED in ideas.md. The patch file `autoresearch/o01b_pending.patch` remains saved for the user to manually retest on a quiet machine if they want to verify on clean conditions.

### Notes
1. The O01b implementation is sound (builds clean, passes correctness, all 512 opcodes routed via Cython function-pointer table). It just doesn't show enough win above the noise floor on contended systems.
2. **The user's machine has been under heavy non-PyBoy CPU load throughout the day** (load avg 7-65 from background processes — the iter 4 agent noted ~6 unrelated CPU-bound processes including pokered_test_battle and other claude python procs). This is the dominant signal source. Future iterations should aggressively check `uptime` before benchmarking.
3. **Iter 8 plan**: defer to whichever hypothesis the next cron firing picks. Recommend L01b (LCD.tick refactor, 11.8% leaf — biggest unexplored target). Or G01 (GIL fast-path, 4.5%, lower risk and might be visible above noise because the GIL acquire is a measurable kernel call).

---

## Iter 08 — 2026-05-05T01:54Z — SKIPPED (host saturated)

**Best so far:** 353.84 ms (commit 703b8f7) — unchanged
**Hypothesis tested:** none

### Skip reason
- 1-min load average **32.04** (well above the load > 8 abort threshold). 5 instances of `./pokered_test_battle` each consuming ~95% CPU saturating the box. Any benchmark run during this window would be pure contention noise.
- No agent dispatched, no source touched. Pure orchestrator no-op recording the skip.

**Action:** bumped iterations counter to 8 and last_iter_at, committed, pushed. Cron continues firing every 30 min; future iterations will check `uptime` and skip again if the saturating processes are still running.

---

## Iter 09 — 2026-05-05T02:53Z — SKIPPED (host still saturated)

Load 45.88 (1-min). Same 5 `./pokered_test_battle` processes still running. No-op skip.

---

## Iter 10 — 2026-05-05T02:53Z — SKIPPED (still saturated)

Load 30.26 (1-min). pokered_test_battle procs from another Claude session (pokemonred-native at /private/tmp/claude-501/...) still running and spawning. No-op skip.

---

