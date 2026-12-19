from __future__ import annotations

import pytest

import config
import generator
from board import Board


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
        assert r.ok, f"replay failed at {action}: {r.message}"


@pytest.mark.parametrize("difficulty", config.DIFFICULTIES)
@pytest.mark.parametrize("grid_size", config.GRID_SIZES)
def test_planner_route_replays_through_real_rules(grid_size, difficulty):
    result = generator.generate_board(grid_size, difficulty, seed=7, percentage=1.0)
    board = result.board
    assert board.status == "playing"
    assert board.actions == config.START_ACTIONS
    assert not board.flags
    assert board.mines
    assert len(board.mines) == config.MINE_COUNTS[grid_size]

    replay(board, result.route)
    assert board.status == "win"
    assert board.flags == board.mines
    assert board.actions >= board.spare_target


def test_planner_route_is_deterministic():
    a = generator.generate_board(20, "medium", seed=99, percentage=1.0)
    b = generator.generate_board(20, "medium", seed=99, percentage=1.0)
    assert a.board.mines == b.board.mines
    assert a.board.coins == b.board.coins
    assert a.route == b.route


def test_generated_board_geometry():
    for size in config.GRID_SIZES:
        for difficulty in config.DIFFICULTIES:
            result = generator.generate_board(size, difficulty, seed=3, percentage=1.0)
            board = result.board
            assert generator.valid_mine_layout(size, size, board.mines)
            start = board.start
            assert start not in board.coins
            assert not (board.coins & board.mines)
