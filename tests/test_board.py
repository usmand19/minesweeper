from __future__ import annotations

import config
from board import Board


def make_board(mines=((0, 0),), coins=(), actions=None, difficulty="easy"):
    b = Board(10, 10, difficulty, seed=1, mines=mines, coins=coins)
    if actions is not None:
        b.actions = actions
    return b


# ---------------------------------------------------------------------------
# Start state and basic helpers
# ---------------------------------------------------------------------------


def test_start_state():
    b = make_board()
    assert b.player == (5, 5)
    assert b.start == (5, 5)
    assert b.player in b.revealed and b.player in b.visited
    assert b.start not in b.coins
    assert b.is_empty(b.start)
    assert b.actions == config.START_ACTIONS == 3
    assert b.status == "playing"


def test_scan_does_not_reveal_or_collect():
    b = make_board(mines={(6, 6)}, coins={(6, 5)})
    r = b.scan()
    assert r.ok and r.coins_collected == 0
    assert b.revealed == {(5, 5)}
    assert (6, 5) in b.coins
    assert b.actions == 2


def test_warning_and_empty_helpers():
    b = make_board(mines={(6, 6)})
    assert b.adjacent_mines((5, 5)) == 1
    assert b.is_warning((5, 5))
    assert not b.is_empty((5, 5))
    b2 = make_board(mines={(0, 0)})
    assert b2.is_empty((5, 5))
    assert not b2.is_warning((5, 5))


# ---------------------------------------------------------------------------
# Area parameterisation
# ---------------------------------------------------------------------------

def test_default_area_is_eight_neighbours():
    b = make_board()
    tiles = b.area_tiles((5, 5), config.DEFAULT_AREA)
    assert len(tiles) == 8
    assert (5, 5) not in tiles


def test_four_by_four_area_and_clipping(monkeypatch):
    b = make_board()
    area = config.Area(4, 4, -1, -1, True)
    tiles = b.area_tiles((5, 5), area)
    assert len(tiles) == 15
    assert (5, 5) not in tiles
    assert (4, 4) in tiles and (7, 7) in tiles
    assert len(b.area_tiles((0, 0), config.DEFAULT_AREA)) == 3
    monkeypatch.setattr(config, "MOVE_AREA", area)
    assert len(b.legal_move_targets()) == 15


# ---------------------------------------------------------------------------
# MOVE
# ---------------------------------------------------------------------------

def test_paid_move_reveals_and_collects_coin():
    b = make_board(coins={(6, 6)})
    r = b.move((6, 5))
    assert r.ok and r.cost == 1 and not r.coins_collected
    assert b.actions == 2
    assert (6, 5) in b.revealed and (6, 5) in b.visited
    assert b.revealed == {(5, 5), (6, 5)}  # no cascade on MOVE

    r = b.move((6, 6))
    assert r.ok and r.cost == 1 and r.coins_collected == 1
    assert b.actions == 2  # 2 - 1 + 1
    assert (6, 6) not in b.coins
    assert (6, 6) in b.revealed and (6, 6) in b.visited


def test_adjacent_visited_move_is_free():
    b = make_board()
    b.move((6, 5))
    assert b.actions == 2
    r = b.move((5, 5))
    assert r.ok and r.cost == 0
    assert b.actions == 2
    r = b.move((6, 5))
    assert r.ok and r.cost == 0
    assert b.actions == 2


def test_diagonal_return_to_adjacent_visited_is_free_even_with_flags_on_sides():
    b = make_board()
    b.move((6, 6))
    assert b.player == (6, 6)
    assert b.move_cost((5, 5)) == 0
    assert (5, 5) in b.legal_move_targets()
    b.flag_toggle((6, 5))  # side tile on the diagonal supercover
    assert not b.move_blocked_by_flag((5, 5))
    r = b.move((5, 5))
    assert r.ok and r.cost == 0 and b.player == (5, 5)
    assert b.actions == 2


def test_bounce_returns_to_previous_diagonal_square_for_free():
    b = make_board()
    assert not b.can_bounce()
    assert not b.bounce().ok
    b.move((6, 6))
    assert b.prev_player == (5, 5) and b.player == (6, 6)
    assert b.can_bounce()
    r = b.bounce()
    assert r.ok and r.cost == 0 and b.player == (5, 5)
    assert b.prev_player == (6, 6)
    assert b.actions == 2  # paid move was 3 -> 2; bounce is free
    r = b.bounce()
    assert r.ok and b.player == (6, 6) and b.actions == 2


def test_arrow_step_updates_bounce_history():
    b = make_board()
    b.move((6, 5))
    r = b.arrow_step("left")
    assert r.ok and b.player == (5, 5) and b.prev_player == (6, 5)
    assert b.can_bounce()
    r = b.bounce()
    assert r.ok and r.cost == 0 and b.player == (6, 5)
    assert b.actions == 2


def test_far_visited_tile_is_not_a_free_target(monkeypatch):
    monkeypatch.setattr(config, "MOVE_AREA", config.Area(5, 5, -2, -2, True))
    b = make_board()
    b.move((6, 5))
    b.move((7, 5))
    assert b.player == (7, 5)
    assert (5, 5) in b.visited
    assert (5, 5) not in b.legal_move_targets()
    assert b.move((5, 5)).ok is False
    # Adjacent visited is still free.
    r = b.move((6, 5))
    assert r.ok and r.cost == 0


def test_move_to_unvisited_requires_action():
    b = make_board(actions=0)
    r = b.move((6, 5))
    assert not r.ok
    assert b.player == (5, 5) and b.actions == 0


def test_arrow_keys_only_visited_four_directions():
    b = make_board()
    assert not b.arrow_step("right").ok
    b.move((6, 5))
    r = b.arrow_step("left")
    assert r.ok and r.cost == 0 and b.player == (5, 5)
    assert b.actions == 2
    assert not b.arrow_step("up").ok
    assert not b.arrow_step("diagonal").ok


def test_supercover_includes_diagonal_sides():
    b = make_board()
    assert set(b.supercover((0, 0), (1, 1))) == {(0, 0), (1, 0), (0, 1), (1, 1)}
    assert b.supercover((0, 0), (2, 1)) == [(0, 0), (1, 0), (1, 1), (2, 1)]
    assert b.supercover((0, 0), (0, 2)) == [(0, 0), (0, 1), (0, 2)]


def test_move_explodes_first_unflagged_mine_on_line():
    b = make_board(mines={(6, 5)})
    r = b.move((6, 6))
    assert r.ok and r.game_over and r.loss_reason == "mine"
    assert b.actions == 2
    assert b.player == (6, 5)
    assert b.exploded_mine == (6, 5)
    assert b.status == "lose" and b.loss_reason == "mine"


def test_move_onto_mine_loses():
    b = make_board(mines={(6, 6)})
    r = b.move((6, 6))
    assert r.loss_reason == "mine"
    assert b.player == (6, 6)
    assert b.exploded_mine == (6, 6)


def test_flag_blocks_move_path_without_spending_action():
    b = make_board(mines={(6, 5), (0, 0)})
    fr = b.flag_toggle((6, 5))
    assert fr.ok and (6, 5) in b.flags
    r = b.move((6, 6))
    assert not r.ok
    assert "blocked" in r.message.lower()
    assert b.actions == 3
    assert b.status == "playing"
    assert b.move_blocked_by_flag((6, 6))


def test_flagged_target_is_not_selectable():
    b = make_board()
    b.flag_toggle((6, 6))
    assert (6, 6) not in b.legal_move_targets()
    assert not b.move((6, 6)).ok


def test_move_to_revealed_but_unvisited_tile_marks_visited():
    b = make_board(mines={(0, 0)})
    b.reveal()
    assert (6, 6) in b.revealed and (6, 6) not in b.visited
    r = b.move((6, 6))
    assert r.ok and r.cost == 1
    assert (6, 6) in b.visited
    assert r.revealed == []


# ---------------------------------------------------------------------------
# SCAN
# ---------------------------------------------------------------------------

def test_scan_first_cost_and_repeat_free():
    b = make_board(mines={(6, 6)})
    r = b.scan()
    assert r.ok and r.cost == 1
    assert b.actions == 2
    assert b.scanned_counts[(5, 5)] == 1
    assert b.revealed == {(5, 5)}
    r = b.scan()
    assert r.ok and r.cost == 0
    assert b.actions == 2


def test_scan_counts_flagged_mines_and_excludes_own_tile():
    b = make_board(mines={(6, 6), (0, 0)})
    b.flag_toggle((6, 6))
    r = b.scan()
    assert r.ok
    assert b.scanned_counts[(5, 5)] == 1


def test_scan_zero_at_empty_square():
    b = make_board(mines={(0, 0)})
    b.scan()
    assert b.scanned_counts[(5, 5)] == 0


def test_scan_zero_actions_rules():
    b = make_board(mines={(0, 0)}, actions=0)
    assert not b.scan().ok
    b.scanned_counts[(5, 5)] = 0
    r = b.scan()
    assert r.ok and r.cost == 0


# ---------------------------------------------------------------------------
# REVEAL
# ---------------------------------------------------------------------------

def test_reveal_initial_area_collects_coins_and_cascades_within_radius():
    b = make_board(mines={(0, 0)}, coins={(6, 6), (7, 7)})
    r = b.reveal()
    assert r.ok and r.cost == 1
    assert r.coins_collected == 2
    assert b.actions == 4  # 3 - 1 + 2
    assert b.coins == set()
    assert (7, 7) in b.revealed  # cascade, Chebyshev 2
    assert (8, 8) not in b.revealed  # beyond Chebyshev 2
    assert (5, 5) not in r.revealed  # player tile excluded/initial
    assert (6, 6) in r.revealed


def test_reveal_cascade_does_not_open_warning_boundary():
    b = make_board(mines={(5, 2)})
    r = b.reveal()
    assert r.ok
    assert (5, 4) in b.revealed
    assert (5, 3) not in b.revealed
    assert b.adjacent_mines((5, 3)) == 1
    assert (5, 7) in b.revealed
    assert (5, 2) not in b.revealed


def test_reveal_initial_area_opens_warning_tiles():
    b = make_board(mines={(4, 3)})
    r = b.reveal()
    assert r.ok
    assert (4, 4) in b.revealed
    assert b.is_warning((4, 4))
    # Warning tile outside the initial area is not cascaded into.
    assert (5, 3) not in b.revealed


def test_reveal_hits_mine_collects_safe_coins_and_stops_cascade():
    b = make_board(mines={(6, 6)}, coins={(6, 5)})
    r = b.reveal()
    assert r.ok and r.game_over and r.loss_reason == "mine"
    assert b.status == "lose"
    assert b.exploded_mine == (6, 6)
    assert b.actions == 3  # 3 - 1 + 1
    assert (6, 5) in b.revealed
    assert (6, 5) not in b.coins
    assert (7, 7) not in b.revealed  # no cascade on detonation


def test_cascade_radius_scales_with_grid_size():
    for size, radius in ((10, 2), (20, 4), (40, 8)):
        b = Board(size, size, "easy", seed=1, mines={(0, 0)})
        r = b.reveal()
        assert r.ok
        sx, sy = b.player
        assert (sx + radius, sy + radius) in b.revealed
        assert (sx + radius + 1, sy + radius + 1) not in b.revealed


def test_reveal_skips_flagged_mine():
    b = make_board(mines={(6, 6), (0, 0)})
    b.flag_toggle((6, 6))
    r = b.reveal()
    assert r.ok and not r.game_over
    assert b.status == "playing"
    assert (6, 6) in b.flags and (6, 6) not in b.revealed
    assert b.actions == 2


def test_reveal_unavailable_when_area_fully_open_or_flagged():
    b = make_board()
    assert b.reveal_available()
    b.reveal()
    assert not b.reveal_available()
    r = b.reveal()
    assert not r.ok
    assert b.actions == 2  # no extra cost


# ---------------------------------------------------------------------------
# FLAG / UNFLAG
# ---------------------------------------------------------------------------

def test_flag_range_and_toggle():
    b = make_board(mines={(0, 0)})
    assert not b.flag_toggle((2, 2)).ok  # out of range
    assert not b.flag_toggle((5, 5)).ok  # own revealed tile
    r = b.flag_toggle((6, 6))
    assert r.ok and (6, 6) in b.flags and b.actions == 3
    r = b.flag_toggle((6, 6))
    assert r.ok and (6, 6) not in b.flags


def test_mines_minus_flags_can_go_negative():
    b = make_board(mines={(0, 0)})
    b.flag_toggle((6, 6))
    b.flag_toggle((6, 5))
    assert b.mines_remaining() == -1


def test_flag_cost_constants_support_future_costs(monkeypatch):
    monkeypatch.setattr(config, "FLAG_COST", 1)
    monkeypatch.setattr(config, "UNFLAG_COST", 1)
    b = make_board()
    r = b.flag_toggle((6, 6))
    assert r.ok and r.cost == 1 and b.actions == 2
    r = b.flag_toggle((6, 6))
    assert r.ok and r.cost == 1 and b.actions == 1
    b.actions = 0
    assert not b.flag_toggle((6, 6)).ok


# ---------------------------------------------------------------------------
# Win / loss and zero-action reach
# ---------------------------------------------------------------------------

def test_win_requires_exact_flag_set():
    b = make_board(mines={(6, 6), (6, 5)})
    b.flag_toggle((6, 6))
    assert b.status == "playing"
    b.flag_toggle((6, 4))
    assert b.status == "playing" and not b.check_win()
    b.flag_toggle((6, 4))
    r = b.flag_toggle((6, 5))
    assert r.win and b.status == "win"
    assert b.check_win()


def test_win_takes_precedence_over_zero_actions():
    b = make_board(mines={(6, 6)}, actions=0)
    r = b.flag_toggle((6, 6))
    assert r.ok and r.win
    assert b.status == "win"


def test_zero_action_free_reach_cases(monkeypatch):
    # Mine in range of the current tile: free flag can win.
    b = make_board(mines={(6, 6)}, actions=0)
    assert b.free_reach_win_possible()

    # Mine out of range: out-of-actions loss on the next state change.
    b = make_board(mines={(0, 0)}, actions=0)
    assert not b.free_reach_win_possible()
    r = b.flag_toggle((6, 6))
    assert r.game_over and b.status == "lose" and b.loss_reason == "out_of_actions"
    assert b.exploded_mine is None

    # Reachable through a visited neighbour.
    b = make_board(mines={(7, 5)}, actions=0)
    b.visited.add((6, 5))
    assert b.free_reach_win_possible()

    # Disconnected visited component cannot help.
    b = make_board(mines={(6, 6)}, actions=0)
    b.player = (8, 8)
    b.visited.add((8, 8))
    assert not b.free_reach_win_possible()

    # Wrong flag that is out of reach cannot be removed.
    b = make_board(mines={(0, 0)}, actions=0)
    b.player = (8, 8)
    b.visited.add((8, 8))
    b.flags.add((6, 6))
    assert not b.free_reach_win_possible()


def test_zero_action_reach_with_nonzero_flag_cost(monkeypatch):
    monkeypatch.setattr(config, "FLAG_COST", 1)
    b = make_board(mines={(6, 6)}, actions=0)
    assert not b.free_reach_win_possible()


def test_free_reach_allows_free_unflag(monkeypatch):
    monkeypatch.setattr(config, "UNFLAG_COST", 0)
    b = make_board(mines={(6, 6)}, actions=0)
    b.flags.add((6, 4))  # wrong flag within range
    assert b.free_reach_win_possible()
