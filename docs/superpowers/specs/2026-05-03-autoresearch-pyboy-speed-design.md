# Autoresearch Loop for PyBoy Speed — Design

**Date:** 2026-05-03
**Author:** drubinstein + Claude
**Goal:** Use Karpathy-style autoresearch (mutate → benchmark → keep-if-better → loop) to maximize PyBoy emulator speed over a 24-hour autonomous run, with up to 4 parallel agent worktrees per iteration.

## Pattern

Every iteration:

1. Read state of prior attempts.
2. Generate or pick 1–4 candidate hypotheses for speeding up PyBoy.
3. Spawn one general-purpose agent per hypothesis in an isolated git worktree.
4. Each agent: implement the change, rebuild Cython, run the locked benchmark, run the correctness gate, report `{metric_ms, correctness_pass, diff_summary}`.
5. Pick the winner: fastest variant that passes correctness AND beats current best by ≥2% (noise floor).
6. Cherry-pick winner's diff onto `autoresearch/speed`, commit with metric in message. Discard losers' worktrees. Append all results (winners + losers) to `autoresearch/log.md`.
7. Update `autoresearch/state.json` (best metric, iterations, last commit).

## Cadence

- Driven by `/loop 30m <prompt>` — fires every 30 minutes.
- Each iteration's prompt reads `autoresearch/state.json#started_at`. If 24 hours have elapsed, write a final summary block to `autoresearch/log.md` and exit. The `/loop` itself keeps firing until the user cancels; later wakeups become no-ops once the budget is exhausted.

## Workspace Isolation

- All work happens on a fresh `autoresearch/speed` branch cut from `master` at loop start.
- Each accepted improvement is a commit on this branch. `master` is untouched.
- Per-iteration experiments live in `/tmp/pyboy-experiments/iter-NN-hyp-MM/` git worktrees, deleted after the iteration completes.

## Locked Benchmark (the metric)

- Workload: `pyboy.tick(600, False)` per ROM (≈10 s of Game Boy game-time per ROM, ≈36k CPU instructions per frame).
- ROM mix:
  - `pyboy/default_rom.gb` (bundled bootstrap + tile demo)
  - `blargg/cpu_instrs/cpu_instrs.gb` (every CPU opcode + flags)
  - `blargg/instr_timing/instr_timing.gb` (precise instruction timing)
  - `dmg_acid2.gb` (PPU rendering edge cases)
  - One per-instruction Blargg sub-ROM: `cpu_instrs/individual/06-ld r,r.gb` (tight load loop)
- Optional, only if commercial ROMs are present in `test_roms/secrets/`: `tetris` replay run.
- Auto-downloaded ROMs use the existing `blargg_dir` / `dmg_acid_file` fixtures (mirrored at pyboy.dk).
- Configuration: `window="null"`, `set_emulation_speed(0)`, single thread, ≥5 rounds, take **median total wall-clock time** (lower = better).
- Implemented as a standalone script `autoresearch/run_benchmark.py` — the loop and agents call this directly, not via pytest.

## Correctness Gate

- `pytest tests/test_basics.py tests/test_external_api.py -x` (~tens of seconds).
- Reject any change that fails. No exceptions.

## Mutable Scope

- **In-bounds:** `pyboy/core/**` (cpu, lcd, mb, opcodes, ram, sound, timer + `.pxd` files), `setup.py` build flags, `pyboy/utils.py` if directly hot.
- **Off-limits:** `tests/**`, `pyboy/api/**`, public surface of `pyboy/pyboy.py`, anything in `autoresearch/**` (state files), CI/build infrastructure beyond `setup.py` flags.

## Parallelism

Up to 4 worktrees per iteration. Each worktree compiles Cython independently (~30–60 s build). The 30-minute cadence accommodates: pick hypotheses (≤2 min) → 4 parallel agents each taking ≤25 min (build + benchmark + correctness + report) → pick winner + commit (≤2 min).

## State Files (committed on `autoresearch/speed`)

```
autoresearch/
├── state.json          # {baseline_ms, best_ms, best_commit, started_at, iterations, last_iter_at}
├── log.md              # append-only per-iteration entries (winners + losers + reasons)
├── ideas.md            # backlog of optimization hypotheses + tried/failed list
├── program.md          # detailed instructions loaded by the per-iteration agent prompt
├── run_benchmark.py    # standalone benchmark, prints metric_ms as last line of stdout
├── correctness_gate.sh # one-line wrapper for the pytest correctness command
└── README.md           # explains the directory and how to inspect / abort the run
```

## Per-Iteration Prompt (the /loop fires this)

The prompt instructs the orchestrator agent (the main session) to:

1. `cd /Users/rubark/github/drubinstein/PyBoy && git checkout autoresearch/speed`
2. Read `autoresearch/state.json`. If `now - started_at >= 24h`, write summary, exit.
3. Read `autoresearch/log.md` (last 10 entries) and `autoresearch/ideas.md`.
4. Pick 1–4 hypotheses (favor unexplored ideas with high expected payoff).
5. For each hypothesis, spawn a general-purpose Agent with isolation=worktree giving it: the hypothesis text, the mutable-scope rules, the path to `run_benchmark.py` and `correctness_gate.sh`, and instructions to report `{metric_ms, correctness_pass, summary, files_changed}`.
6. Wait for all agents. Pick winner. If winner beats current best by ≥2% AND passes correctness: cherry-pick winner's commit onto `autoresearch/speed`, update `state.json`. Otherwise: skip commit.
7. Append iteration entry to `log.md`.
8. Discard worktrees.

## Success Criteria

- The loop runs for 24 h without manual intervention.
- `autoresearch/log.md` contains ≥30 iteration entries with clear winner/loser results.
- `autoresearch/state.json#best_ms` < baseline (any improvement is a win; we expect 5–30%).
- `autoresearch/speed` branch contains a clean, commit-by-commit history of accepted improvements.
- All commits on the branch pass the correctness gate.

## Risks & Mitigations

| Risk | Mitigation |
|---|---|
| Optimization breaks game accuracy in a way the fast correctness gate misses | Periodic deeper check every 6 iterations: also run `test_blargg.py -k cpu_instrs` (slow but authoritative). |
| Agents stuck in build failures | Each agent has a 25-min timeout; on timeout, treat as loser and log. |
| Worktree disk usage | `/tmp/pyboy-experiments/` cleaned at iteration end. |
| Noise floor | 2% improvement threshold + median-of-5 runs in benchmark. |
| Agents discovering the same dead-end repeatedly | Tried/failed list in `ideas.md` updated each iteration; agent is instructed to read it. |

## Out of Scope

- GPU acceleration / SIMD beyond what stdlib + Cython expose.
- Algorithmic changes that alter emulator timing semantics (e.g., dropping cycle-accurate PPU).
- Multi-machine / distributed runs.
- Rewriting the build system.
