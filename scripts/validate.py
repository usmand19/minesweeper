"""Validate generated boards at the configured (settled) coin percentages.

For each (difficulty, grid_size) combination, generate ``boards`` boards with
the runtime generator, assert geometry, replay the planner route through a
fresh Board, and check the spare-action target and determinism.
"""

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
from board import Board  # noqa: E402


def replay(board: Board, route: list[tuple]) -> None:
    for action in route:
        kind = action[0]
        if kind == "move":
            r = board.move(action[1])
        elif kind == "flag":
            r = board.flag_toggle(action[1])
        elif kind == "reveal":
            r = board.reveal()
        elif kind == "scan":
            r = board.scan()
        else:
            raise AssertionError(f"unknown action {action!r}")
        if not r.ok:
            raise AssertionError(f"replay failed at {action}: {r.message}")


def validate_combo(args):
    difficulty, size, boards, seed0 = args
    p = config.COIN_PERCENTAGE[(difficulty, size)]
    t0 = time.time()
    failures: list[str] = []
    escalated = 0

    for i in range(boards):
        seed = seed0 + i
        try:
            result = generator.generate_board(size, difficulty, seed=seed, percentage=p)
        except Exception as exc:  # noqa: BLE001
            failures.append(f"seed {seed}: generation raised {exc}")
            continue
        if result.coin_percentage != p:
            escalated += 1
        board = result.board
        if board.actions != config.START_ACTIONS:
            failures.append(f"seed {seed}: starting actions {board.actions}")
        if board.flags:
            failures.append(f"seed {seed}: flags at start")
        if not generator.valid_mine_layout(size, size, board.mines):
            failures.append(f"seed {seed}: invalid mine geometry")
        if len(board.mines) != config.MINE_COUNTS[size]:
            failures.append(f"seed {seed}: wrong mine count")
        if board.start in board.coins or (board.coins & board.mines):
            failures.append(f"seed {seed}: bad coin placement")

        fresh = Board(
            size,
            size,
            difficulty,
            seed=seed,
            mines=set(board.mines),
            coins=set(board.coins),
        )
        try:
            replay(fresh, list(result.route))
        except AssertionError as exc:
            failures.append(f"seed {seed}: {exc}")
            continue
        if fresh.status != "win":
            failures.append(f"seed {seed}: replay status {fresh.status}")
        elif fresh.flags != fresh.mines:
            failures.append(f"seed {seed}: flags do not equal mines after replay")
        elif fresh.actions < fresh.spare_target:
            failures.append(
                f"seed {seed}: actions {fresh.actions} < spare target {fresh.spare_target}"
            )

        # Determinism spot check on the first board of each combination.
        if i == 0:
            again = generator.generate_board(size, difficulty, seed=seed, percentage=p)
            if (
                again.board.mines != board.mines
                or again.board.coins != board.coins
                or again.route != result.route
                or again.coin_percentage != result.coin_percentage
            ):
                failures.append(f"seed {seed}: generation not deterministic")

    elapsed = time.time() - t0
    return {
        "difficulty": difficulty,
        "grid_size": size,
        "percentage": p,
        "boards": boards,
        "failures": failures[:10],
        "failure_count": len(failures),
        "escalated_boards": escalated,
        "seconds": round(elapsed, 1),
    }


def main() -> None:
    boards = int(sys.argv[1]) if len(sys.argv) > 1 else config.CALIBRATION_VALIDATION_BOARDS
    seed0 = int(sys.argv[2]) if len(sys.argv) > 2 else 50_000
    tasks = [
        (difficulty, size, boards, seed0)
        for difficulty in config.DIFFICULTIES
        for size in config.GRID_SIZES
    ]
    results = []
    ok = True
    with concurrent.futures.ProcessPoolExecutor(max_workers=9) as pool:
        for res in pool.map(validate_combo, tasks):
            results.append(res)
            status = "PASS" if res["failure_count"] == 0 else "FAIL"
            ok = ok and res["failure_count"] == 0
            print(
                f"{status} {res['difficulty']:7s} {res['grid_size']:2d}x{res['grid_size']:<2d} "
                f"p={res['percentage']:.2f} boards={res['boards']} "
                f"escalated={res['escalated_boards']} ({res['seconds']}s)",
                flush=True,
            )
            for failure in res["failures"]:
                print("   ", failure, flush=True)
    out = os.path.join(ROOT, "validation_result.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(results, fh, indent=2)
    print("saved", out)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
