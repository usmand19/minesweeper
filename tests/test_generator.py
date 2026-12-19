from __future__ import annotations

import random

import pytest

import config
import generator


def _neighbours(pos):
    x, y = pos
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if dx or dy:
                yield x + dx, y + dy


@pytest.mark.parametrize("size", [10, 20, 40])
def test_generated_mine_layout_constraints(size):
    rng = random.Random(1234 + size)
    mines = generator.generate_mines(size, size, rng)
    assert mines is not None
    assert len(mines) == config.MINE_COUNTS[size]
    start = config.start_center(size, size)
    sx, sy = start
    for y in range(sy - 1, sy + 2):
        for x in range(sx - 1, sx + 2):
            assert (x, y) not in mines
    for mine in mines:
        assert any(n not in mines for n in _neighbours(mine))
    assert generator.valid_mine_layout(size, size, mines)


def test_generation_is_deterministic():
    a = generator.generate_board(10, "hard", seed=42, percentage=1.0)
    b = generator.generate_board(10, "hard", seed=42, percentage=1.0)
    assert a.board.mines == b.board.mines
    assert a.board.coins == b.board.coins
    assert a.route == b.route
    assert a.board.actions == 3


def test_coin_placement_never_on_start_or_mine():
    rng = random.Random(7)
    mines = generator.generate_mines(10, 10, rng)
    coins = generator.place_coins(10, 10, mines, 0.5, rng)
    start = config.start_center(10, 10)
    assert start not in coins
    assert not (coins & mines)
    assert len(coins) == generator.coin_count(10, 10, mines, 0.5)


def test_coin_count_matches_formula():
    for size in (10, 20, 40):
        mines = set()
        expected = round(0.6 * (size * size - 1))
        assert generator.coin_count(size, size, mines, 0.6) == expected


def test_generator_returns_fresh_playable_board():
    result = generator.generate_board(10, "easy", seed=11, percentage=1.0)
    board = result.board
    assert result.route
    assert board.status == "playing"
    assert board.actions == config.START_ACTIONS
    assert not board.flags
    assert board.player == board.start
    assert board.start in board.revealed and board.start in board.visited
    assert board.start not in board.coins
    assert not (board.coins & board.mines)
