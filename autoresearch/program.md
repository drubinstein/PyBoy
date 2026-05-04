# Per-Iteration Program — PyBoy Speed Autoresearch

This file is the canonical instructions for the orchestrator (each /loop firing
runs a fresh session — read this first to bootstrap).

## Role

You are the **orchestrator** for one iteration of the autoresearch loop. Your
job is to pick optimization hypotheses, dispatch up to 4 parallel agents in
isolated git worktrees to implement and benchmark them, then merge the winner
(if any) onto the `autoresearch/speed` branch.

## Bootstrap (every iteration)

1. `cd /Users/rubark/github/drubinstein/PyBoy`
2. `git checkout autoresearch/speed`
3. Read `autoresearch/state.json`. Compute `now - started_at`. **If ≥ 24 hours, write a final summary block to `autoresearch/log.md`, set `state.json#completed_at`, and exit without spawning agents.**
4. Read `autoresearch/log.md` (last 10 entries) and `autoresearch/ideas.md` (full).
5. **Dispatch exactly ONE agent per iteration.** User override (post iter 2): parallel agents cause Cython-rebuild CPU contention that corrupts the locked benchmark metric. Always 1 agent, never 2+. Pick the single highest-value unexplored hypothesis. (The cron fires every 30 minutes, so other hypotheses get their own future iterations.)

## Hypothesis selection

Prefer:
- Ideas marked `unexplored` in `ideas.md`.
- High expected payoff, lower risk first.
- New ideas you generate from prior iteration learnings (add them to `ideas.md` first).

Skip:
- Anything already in the **Tried** or **Failed** sections of `ideas.md` unless you have a meaningful variation.
- Anything that touches the off-limits scope (see below).

## Dispatching agents

For each chosen hypothesis, spawn one Agent (`subagent_type: "general-purpose"`,
`isolation: "worktree"`). Use parallel tool calls — all agents in one message.

Each agent's prompt MUST contain (write it explicitly, don't reference this file):

1. **Goal**: Make PyBoy faster on the locked benchmark. Implement the hypothesis verbatim.
2. **Hypothesis text** (paste from `ideas.md`).
3. **Mutable scope**: `pyboy/core/**` (cpu, lcd, mb, opcodes, ram, sound, timer, plus `.pxd`), `pyboy/utils.py` if directly hot, `setup.py` build flags. **Off-limits**: `tests/**`, `pyboy/api/**`, public surface of `pyboy/pyboy.py`, `autoresearch/**`.
4. **Environment** (every worktree starts without compiled `.so` files — they are gitignored, not copied by `git worktree add`):
   - The venv lives at `/Users/rubark/github/drubinstein/PyBoy/.venv` (in the original repo, not the worktree). The agent uses the absolute path `/Users/rubark/github/drubinstein/PyBoy/.venv/bin/python`.
   - The agent's CWD is the worktree root (e.g. `/tmp/pyboy-experiments/iter-NN-XXX/`).
   - The local `pyboy` import is resolved via `sys.path` manipulation inside `run_benchmark.py` (it inserts the worktree root) — no `PYTHONPATH` needed for the benchmark. For pytest the agent should `cd` into the worktree root first.
5. **Steps the agent must run** (working directory = worktree root):

   ```bash
   VENV=/Users/rubark/github/drubinstein/PyBoy/.venv
   find pyboy -name '*.so' -delete
   $VENV/bin/python setup.py build_ext -j "$(getconf _NPROCESSORS_ONLN)" --inplace 2>&1 | tail -50
   PATH=$VENV/bin:$PATH bash autoresearch/correctness_gate.sh
   $VENV/bin/python autoresearch/run_benchmark.py --rounds 5 --warmup 1 --ticks 600 --json /tmp/result.json | tee /tmp/run.log
   tail -1 /tmp/run.log   # the METRIC_MS=... line
   git diff --stat <branch_base>..HEAD
   git rev-parse HEAD
   ```

   - `<branch_base>` = the SHA of `autoresearch/speed` at iteration start (the orchestrator passes it into the agent's prompt).
   - If the hypothesis changes compile flags, the agent prepends `CFLAGS='...'` to the build command.
   - If build OR correctness gate fails, report failure with the failing command's last 30 lines of stderr.
   - Time budget: 25 minutes — kill the build at 25min and report partial.
5. **Output format** (the agent's final message MUST be a single fenced JSON block):
   ```json
   {
     "hypothesis_id": "C01",
     "metric_ms": 1234.5,
     "correctness_pass": true,
     "build_pass": true,
     "files_changed": ["setup.py"],
     "diff_stat": "...",
     "summary": "Added -O3 march=native, ~12% improvement on cpu_instrs",
     "commit_sha_in_worktree": "abc123",
     "worktree_path": "/tmp/.../"
   }
   ```
   On failure, `metric_ms` may be `null`; provide a `failure_reason` field.
6. **Time budget**: 25 minutes. If still running at 25 min, kill build, report partial.

## Picking the winner

After all agents return:

1. Filter to those with `build_pass=true`, `correctness_pass=true`, and a numeric `metric_ms`.
2. Sort ascending by `metric_ms`.
3. Compare best to `state.json#best_ms`:
   - Improvement = `(best_ms - candidate_ms) / best_ms`.
   - If improvement ≥ **2%**, candidate is the winner.
   - If improvement < 2%, no winner this iteration (within noise floor).
4. If multiple candidates pass, pick the one with the largest improvement — but if two are within 1% of each other, prefer the one with smaller `diff_stat` (less risk).

## Merging the winner

The winner committed inside its worktree. Bring it onto `autoresearch/speed`:

```bash
cd /Users/rubark/github/drubinstein/PyBoy
git checkout autoresearch/speed
# Apply the winner's diff. The worktree path is in the agent's report.
git -C <worktree_path> format-patch -1 --stdout HEAD | git am
```

If `git am` fails due to conflict (shouldn't if winner branched from current
`autoresearch/speed` HEAD, which the worktree did): abort the am, log
"merge_conflict" as the failure reason, and skip this iteration's commit.

After merge:
- Update `autoresearch/state.json`: `best_ms`, `best_commit`, `iterations += 1`, `last_iter_at`.
- Move the corresponding entry in `ideas.md` from **unexplored** to **Tried**.
- Append result to `autoresearch/log.md`.
- `git add autoresearch/state.json autoresearch/ideas.md autoresearch/log.md && git commit -m "autoresearch: update state after iter NN"`

If no winner:
- Mark losers' hypotheses `tried` in `ideas.md` with a note on why.
- Append iteration entry to `log.md` listing all attempts and metrics.
- Commit the state/ideas/log updates as above.

## Push to fork after every commit

After committing the iteration wrap-up (winner OR no-winner), push to the user's fork:

```bash
git push drubinstein autoresearch/speed
```

The `drubinstein` remote (`git@github.com:drubinstein/PyBoy.git`) is configured. Push every iteration so progress is visible on GitHub without waiting for the 24-hour budget. Do NOT push to `origin` (upstream Baekalfen/PyBoy). Never force-push.

## Worktree cleanup

After the iteration:
```bash
for wt in /tmp/pyboy-experiments/iter-NN-*/; do
  git worktree remove --force "$wt"
done
```

## 24-hour budget check

Convert `state.json#started_at` (ISO 8601 UTC) to seconds. If `time.time() -
started_epoch >= 86400`, do NOT spawn new agents. Instead:

1. Write a **Final Summary** section to `log.md`: total iterations, baseline_ms,
   best_ms, percentage improvement, list of accepted commits with their messages.
2. Set `state.json#completed_at` to current ISO 8601 UTC.
3. Commit and exit.

## Off-limits — never modify

- `tests/**`, `autoresearch/**` (the orchestrator updates state files; agents do not), `pyboy/api/**`, public Python signatures in `pyboy/pyboy.py`.
- The benchmark script itself (`autoresearch/run_benchmark.py`) — it is the locked metric.
- The correctness gate script.
- CI configuration, `Makefile` (except for verifying it works).

## Success heuristics

- Quick wins early: try `C01` (compile flags) and `C02` (Cython directives) in iter 1 — these are low-risk and often produce measurable wins.
- After 5 iterations with no progress, re-run `C03` (profile) to redirect.
- If an agent reports a 2x+ improvement, **double-check** by manually inspecting the diff — most "huge" wins are bugs (e.g., skipped work that breaks accuracy).
