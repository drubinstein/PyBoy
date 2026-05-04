# Autoresearch — PyBoy Speed

Karpathy-style autoresearch loop targeting maximum PyBoy emulator speed.
Runs autonomously for 24 hours, dispatching parallel agents to test
optimization hypotheses, keeping only those that improve the locked benchmark.

## What's here

| File | Purpose |
| --- | --- |
| `program.md` | Per-iteration instructions for the orchestrator agent. |
| `ideas.md` | Hypothesis backlog. Updated as ideas are tried. |
| `state.json` | Current best metric, baseline, started_at, iteration count. |
| `log.md` | Append-only iteration log (winners + losers). |
| `run_benchmark.py` | The **locked** benchmark. Do not edit during the run. |
| `correctness_gate.sh` | The fast pytest correctness gate. |

## How it runs

The user starts a `/loop 30m <prompt>` that fires every 30 minutes. Each firing
is a fresh Claude Code session that bootstraps from `program.md` and:

1. Reads `state.json`. If 24h has elapsed, writes summary and exits.
2. Picks 1–4 unexplored hypotheses from `ideas.md`.
3. Spawns parallel general-purpose agents in git worktrees, each implementing
   one hypothesis and running the benchmark + correctness gate.
4. Picks the fastest variant that beats the current best by ≥2% and passes
   correctness, then cherry-picks its commit onto `autoresearch/speed`.
5. Logs everything to `log.md` and updates `state.json`.

## How to inspect progress

```bash
git checkout autoresearch/speed
cat autoresearch/state.json | python -m json.tool
tail -100 autoresearch/log.md
git log --oneline autoresearch/speed ^master
```

## How to abort

Cancel the running `/loop` in the Claude Code UI (Ctrl+C twice). On-disk state
is consistent at every commit boundary — no cleanup needed beyond:

```bash
git worktree list
# remove any leftover /tmp/pyboy-experiments/ worktrees
```

## How to keep results

`autoresearch/speed` is a regular branch. Merge interesting commits onto master
manually once you've reviewed them. The state/log/ideas files in this directory
are part of the autoresearch metadata — feel free to discard them in the merge
to master if you don't want them archived in the main history.
