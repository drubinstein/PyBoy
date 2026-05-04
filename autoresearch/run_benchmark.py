"""Locked PyBoy speed benchmark for the autoresearch loop.

Runs a fixed multi-ROM workload N rounds and prints the median total wall-clock
time as the last line of stdout in milliseconds.

Workload per round (ticks are ~10s of in-game time per ROM):
    default_rom.gb           tick(600)
    blargg cpu_instrs.gb     tick(600)
    blargg instr_timing.gb   tick(600)
    blargg 06-ld_r,r.gb      tick(600)
    dmg_acid2.gb             tick(600)

Run with:
    python autoresearch/run_benchmark.py [--rounds N] [--json out.json]

Last stdout line is always: METRIC_MS=<median_ms>
"""

import argparse
import io
import json
import os
import statistics
import sys
import time
import urllib.request
import urllib.error
from pathlib import Path
from zipfile import ZipFile

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
ROMS_DIR = REPO_ROOT / "test_roms"
BLARGG_DIR = ROMS_DIR / "blargg"
ACID_PATH = ROMS_DIR / "dmg_acid2.gb"
DEFAULT_ROM = REPO_ROOT / "pyboy" / "default_rom.gb"

BLARGG_ARCHIVES = ["cpu_instrs", "instr_timing"]


def _http_get(url: str) -> bytes:
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:77.0) "
            "Gecko/20100101 Firefox/77.0"
        )
    }
    last_err = None
    for _ in range(5):
        try:
            req = urllib.request.Request(url, headers=headers)
            return urllib.request.urlopen(req, timeout=60).read()
        except urllib.error.URLError as ex:
            last_err = ex
            time.sleep(2)
    raise RuntimeError(f"failed to download {url}: {last_err}")


def ensure_test_roms() -> None:
    BLARGG_DIR.mkdir(parents=True, exist_ok=True)
    for name in BLARGG_ARCHIVES:
        marker = BLARGG_DIR / name / f"{name}.gb"
        if marker.exists():
            continue
        data = _http_get(f"https://pyboy.dk/mirror/blargg/{name}.zip")
        with ZipFile(io.BytesIO(data)) as zf:
            zf.extractall(BLARGG_DIR)
    if not ACID_PATH.exists():
        ACID_PATH.write_bytes(_http_get("https://pyboy.dk/mirror/dmg-acid2.gb"))


def benchmark_targets() -> list[tuple[str, Path]]:
    return [
        ("default_rom", DEFAULT_ROM),
        ("blargg_cpu_instrs", BLARGG_DIR / "cpu_instrs" / "cpu_instrs.gb"),
        ("blargg_instr_timing", BLARGG_DIR / "instr_timing" / "instr_timing.gb"),
        ("blargg_06_ld_r_r", BLARGG_DIR / "cpu_instrs" / "individual" / "06-ld r,r.gb"),
        ("dmg_acid2", ACID_PATH),
    ]


def run_one_round(targets: list[tuple[str, Path]], ticks: int) -> dict[str, float]:
    from pyboy import PyBoy

    per_rom_ms: dict[str, float] = {}
    for label, rom in targets:
        if not rom.exists():
            raise FileNotFoundError(f"missing ROM: {rom}")
        pb = PyBoy(str(rom), window="null", log_level="ERROR")
        pb.set_emulation_speed(0)
        t0 = time.perf_counter()
        pb.tick(ticks, True, True)
        elapsed = (time.perf_counter() - t0) * 1000.0
        pb.stop(save=False)
        per_rom_ms[label] = elapsed
    return per_rom_ms


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rounds", type=int, default=5)
    ap.add_argument("--ticks", type=int, default=600)
    ap.add_argument("--json", type=str, default=None)
    ap.add_argument("--warmup", type=int, default=1)
    args = ap.parse_args()

    ensure_test_roms()
    targets = benchmark_targets()

    for _ in range(args.warmup):
        run_one_round(targets, args.ticks)

    rounds: list[dict[str, float]] = []
    totals_ms: list[float] = []
    for i in range(args.rounds):
        per_rom = run_one_round(targets, args.ticks)
        total = sum(per_rom.values())
        rounds.append(per_rom)
        totals_ms.append(total)
        print(
            f"[round {i + 1}/{args.rounds}] total_ms={total:.2f}",
            flush=True,
        )

    median_total_ms = statistics.median(totals_ms)
    mean_per_rom = {
        label: statistics.mean(r[label] for r in rounds) for label, _ in targets
    }
    payload = {
        "ticks_per_rom": args.ticks,
        "rounds": args.rounds,
        "warmup": args.warmup,
        "totals_ms": totals_ms,
        "median_total_ms": median_total_ms,
        "mean_per_rom_ms": mean_per_rom,
        "rounds_per_rom_ms": rounds,
    }
    if args.json:
        Path(args.json).write_text(json.dumps(payload, indent=2))
    print(json.dumps(payload, indent=2), flush=True)
    print(f"METRIC_MS={median_total_ms:.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
