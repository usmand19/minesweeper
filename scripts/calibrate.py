"""Parallel 100-board calibration for every (difficulty, grid_size)."""

from __future__ import annotations

import concurrent.futures
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import config  # noqa: E402
import generator  # noqa: E402


def _one(args):
    difficulty, size, boards, start = args
    t = time.time()
    pct = generator.calibrate(size, difficulty, seed=12345, validation_boards=boards, start=start)
    return difficulty, size, pct, time.time() - t


def main() -> None:
    boards = int(sys.argv[1]) if len(sys.argv) > 1 else 100
    start = float(sys.argv[2]) if len(sys.argv) > 2 else None
    tasks = [
        (difficulty, size, boards, start)
        for difficulty in config.DIFFICULTIES
        for size in config.GRID_SIZES
    ]
    results = {}
    with concurrent.futures.ProcessPoolExecutor(max_workers=9) as pool:
        for difficulty, size, pct, elapsed in pool.map(_one, tasks):
            results[f"{difficulty}_{size}"] = pct
            print(f"{difficulty:7s} {size:2d}x{size:<2d} -> {pct:.2f}  ({elapsed:.1f}s)", flush=True)
    out = os.path.join(ROOT, "calibration_result.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(results, fh, indent=2)
    print("saved", out)


if __name__ == "__main__":
    main()
