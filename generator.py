"""Board generation, coin placement, and calibration."""

from __future__ import annotations

import random
from collections import deque
from dataclasses import dataclass

import config
from board import Board, Pos, neighbours8
from planner import Planner


@dataclass
class GenerationResult:
    board: Board
    route: list[tuple]
    coin_percentage: float


def _start_clear_cells(width: int, height: int) -> set[Pos]:
    sx, sy = config.start_center(width, height)
    return {(x, y) for y in range(sy - 1, sy + 2) for x in range(sx - 1, sx + 2)}


def _safe_region_connected(width: int, height: int, mines: set[Pos], start: Pos) -> bool:
    total_safe = width * height - len(mines)
    seen = {start}
    queue = deque([start])
    while queue:
        x, y = queue.popleft()
        for nxt in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            nx, ny = nxt
            if not (0 <= nx < width and 0 <= ny < height):
                continue
            if nxt in seen or nxt in mines:
                continue
            seen.add(nxt)
            queue.append(nxt)
    return len(seen) == total_safe


def valid_mine_layout(width: int, height: int, mines: set[Pos]) -> bool:
    if len(mines) != config.MINE_COUNTS.get(width, round(width * height * config.MINE_PERCENTAGE)):
        return False
    start = config.start_center(width, height)
    if any(m in _start_clear_cells(width, height) for m in mines):
        return False
    for mine in mines:
        if not any(n not in mines for n in neighbours8(mine)):
            return False
    return _safe_region_connected(width, height, mines, start)


def generate_mines(width: int, height: int, rng: random.Random) -> set[Pos] | None:
    count = config.MINE_COUNTS.get(width, round(width * height * config.MINE_PERCENTAGE))
    clear = _start_clear_cells(width, height)
    allowed = [
        (x, y)
        for y in range(height)
        for x in range(width)
        if (x, y) not in clear
    ]
    for _ in range(config.MINE_LAYOUT_ATTEMPTS):
        mines = set(rng.sample(allowed, count))
        if valid_mine_layout(width, height, mines):
            return mines
    return None


def coin_count(width: int, height: int, mines: set[Pos], percentage: float) -> int:
    safe = width * height - len(mines)
    return round(percentage * (safe - 1))


def place_coins(
    width: int,
    height: int,
    mines: set[Pos],
    percentage: float,
    rng: random.Random,
) -> set[Pos]:
    start = config.start_center(width, height)
    candidates = [
        (x, y)
        for y in range(height)
        for x in range(width)
        if (x, y) not in mines and (x, y) != start
    ]
    n = min(coin_count(width, height, mines, percentage), len(candidates))
    return set(rng.sample(candidates, n))


def _layout_seed(seed: int, attempt: int) -> int:
    return (seed * 1_000_003 + attempt * 97_409 + 17) & 0x7FFFFFFF


def build_board(
    grid_size: int,
    difficulty: str,
    seed: int,
    percentage: float,
    attempt: int = 0,
) -> GenerationResult | None:
    """Build one board at a fixed coin percentage and require a winning route."""
    rng = random.Random(_layout_seed(seed, attempt))
    mines = generate_mines(grid_size, grid_size, rng)
    if mines is None:
        return None
    coins = place_coins(grid_size, grid_size, mines, percentage, rng)
    simulated = Board(grid_size, grid_size, difficulty, seed, mines, coins)
    result = Planner(simulated).plan()
    if result.route is None or simulated.status != "win":
        return None
    if simulated.actions < simulated.spare_target:
        return None
    playable = Board(grid_size, grid_size, difficulty, seed, mines, coins)
    return GenerationResult(playable, result.route, percentage)


def generate_board(
    grid_size: int,
    difficulty: str,
    seed: int | None = None,
    percentage: float | None = None,
    require_solvable: bool = True,
) -> GenerationResult:
    """Generate a playable board, raising coins in 1% steps if needed."""
    if seed is None:
        seed = random.randrange(1, 2**31 - 1)
    p = config.COIN_PERCENTAGE[(difficulty, grid_size)] if percentage is None else percentage
    if not require_solvable:
        rng = random.Random(_layout_seed(seed, 0))
        mines = generate_mines(grid_size, grid_size, rng)
        if mines is None:
            raise RuntimeError("Could not generate a valid mine layout")
        coins = place_coins(grid_size, grid_size, mines, p, rng)
        return GenerationResult(Board(grid_size, grid_size, difficulty, seed, mines, coins), [], p)

    p = round(p, 4)
    while p <= 1.0:
        for attempt in range(config.COIN_LAYOUT_ATTEMPTS):
            built = build_board(grid_size, difficulty, seed, p, attempt)
            if built is not None:
                return built
        p = round(p + 0.01, 4)
    raise RuntimeError(
        f"No solvable board for {difficulty} {grid_size}x{grid_size} even at 100% coins"
    )


def board_passes(
    grid_size: int,
    difficulty: str,
    seed: int,
    percentage: float,
    attempts: int | None = None,
) -> bool:
    """True if any of the layout attempts yields a winning route at this percentage."""
    attempts = attempts or config.COIN_LAYOUT_ATTEMPTS
    for attempt in range(attempts):
        if build_board(grid_size, difficulty, seed, percentage, attempt) is not None:
            return True
    return False


def calibrate(
    grid_size: int,
    difficulty: str,
    seed: int = 12345,
    validation_boards: int | None = None,
    start: float | None = None,
) -> float:
    """Find the lowest 1%-step coin percentage that passes every validation board.

    At each percentage, a board is accepted when its first layout passes the
    planner and the spare target.  The runtime generator keeps the same
    stricter guarantee: a settled percentage is expected to pass on the first
    attempt, and ``generate_board`` still retries and raises coins if needed.
    """
    validation_boards = validation_boards or config.CALIBRATION_VALIDATION_BOARDS
    p = config.CALIBRATION_START[(difficulty, grid_size)] if start is None else start
    p = round(p, 4)
    while p <= 1.0:
        if board_passes(grid_size, difficulty, seed, p, attempts=1):
            ok = True
            for i in range(1, validation_boards + 1):
                if not board_passes(grid_size, difficulty, seed + i, p, attempts=1):
                    ok = False
                    break
            if ok:
                return p
        p = round(p + 0.01, 4)
    return 1.0


def calibrate_all(validation_boards: int | None = None) -> dict[tuple[str, int], float]:
    results: dict[tuple[str, int], float] = {}
    for difficulty in config.DIFFICULTIES:
        for grid_size in config.GRID_SIZES:
            results[(difficulty, grid_size)] = calibrate(
                grid_size, difficulty, validation_boards=validation_boards
            )
    return results


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "calibrate":
        boards = int(sys.argv[2]) if len(sys.argv) > 2 else 20
        for (difficulty, size), pct in calibrate_all(boards).items():
            print(f"{difficulty:7s} {size:2d}x{size:<2d} -> {pct:.0%}")
    else:
        print("usage: python generator.py calibrate [validation_boards]")
