from __future__ import annotations

import os

import pygame
import pytest

import config
import generator
from board import Board
from ui import theme
from ui.app import (
    App,
    ARMED_HELP,
    DEFAULT_HELP,
    HOVER_BOUNCE,
    HOVER_MOVE,
    HOVER_REVEAL,
    HOVER_SCAN,
)


@pytest.fixture
def app():
    application = App()
    yield application
    pygame.quit()


def _click(app: App, pos, button=1):
    app.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"pos": pos, "button": button}))


def _key(app: App, key):
    app.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": key}))


def _tile_center(app: App, pos):
    return app._tile_rect(pos).center


def _controlled_board(mines=((0, 0),), coins=()):
    return Board(10, 10, "easy", seed=1, mines=mines, coins=coins)


def _assign_board(app: App, board: Board):
    app.board = board
    app.grid_size = board.grid_size
    app.state = "PLAYING"
    app.move_armed = False
    app.selected = None
    app.timer_start = None
    app.timer_stopped = None
    app.flashes = []
    app.confirm_menu = False
    app._layout()


# ---------------------------------------------------------------------------
# Menu
# ---------------------------------------------------------------------------

def test_menu_render_and_selection(app):
    app.render()
    _click(app, app.grid_options[1].rect.center)
    _click(app, app.difficulty_options[2].rect.center)
    assert app.grid_size == 20
    assert app.difficulty == "hard"
    app.render()


def test_start_button_starts_game(app, monkeypatch):
    monkeypatch.setitem(config.COIN_PERCENTAGE, ("medium", 20), 1.0)
    _click(app, app.grid_options[1].rect.center)
    _click(app, app.difficulty_options[1].rect.center)
    _click(app, app.start_button.rect.center)
    assert app.state == "PLAYING"
    assert app.board is not None
    assert app.board.grid_size == 20
    assert len(app.board.mines) == 40
    assert app.board.actions == 3
    assert len(app.board.flags) == 0
    app.render()


def test_start_game_recomputes_layout_for_20x20(app, monkeypatch):
    board = Board(20, 20, "easy", seed=1, mines={(0, 0)})
    monkeypatch.setattr(
        generator,
        "generate_board",
        lambda *args, **kwargs: generator.GenerationResult(board, [], 1.0),
    )
    _click(app, app.grid_options[1].rect.center)  # 20x20
    _click(app, app.start_button.rect.center)
    assert app.state == "PLAYING"
    assert app.grid_size == 20
    assert app.tile_size == 32
    assert app.board_rect.size == (640, 640)
    assert app._tile_at(_tile_center(app, (0, 0))) == (0, 0)
    assert app._tile_at(_tile_center(app, (19, 19))) == (19, 19)
    assert app._tile_at(_tile_center(app, (10, 10))) == (10, 10)

    # The far (lower-right) region must actually be playable.
    board.player = (18, 18)
    board.revealed.add((18, 18))
    board.visited.add((18, 18))
    board.actions = 3
    app.move_armed = True
    _click(app, _tile_center(app, (19, 19)))
    assert app.selected == (19, 19)
    _click(app, _tile_center(app, (19, 19)))
    assert board.player == (19, 19)
    assert board.actions == 2
    app.render()


def test_start_each_grid_and_difficulty(app, monkeypatch):
    real = generator.generate_board
    calls = []

    def fake(size, difficulty, seed=None, percentage=None, require_solvable=True):
        calls.append((size, difficulty))
        return real(size, difficulty, seed=7, percentage=1.0)

    monkeypatch.setattr(generator, "generate_board", fake)
    for gi, (size, _height, mines) in enumerate(config.GRID_OPTIONS):
        for di, difficulty in enumerate(config.DIFFICULTIES):
            app.go_menu()
            _click(app, app.grid_options[gi].rect.center)
            _click(app, app.difficulty_options[di].rect.center)
            _click(app, app.start_button.rect.center)
            assert calls[-1] == (size, difficulty)
            assert app.state == "PLAYING"
            assert app.board is not None
            assert app.board.grid_size == size
            assert len(app.board.mines) == mines
            assert app.board.difficulty == difficulty
            assert app.board.actions == config.START_ACTIONS
            app.render()


def test_no_guess_toggle_is_disabled(app):
    app.render()
    before = (app.grid_size, app.difficulty)
    _click(app, app.no_guess_rect.center)
    assert (app.grid_size, app.difficulty) == before
    assert config.NO_GUESS_MODE_AVAILABLE is False


# ---------------------------------------------------------------------------
# Explanation pane
# ---------------------------------------------------------------------------

def test_hover_explains_actions(app):
    _assign_board(app, _controlled_board())
    app.render()
    for name, expected in (
        ("move", HOVER_MOVE),
        ("bounce", HOVER_BOUNCE),
        ("scan", HOVER_SCAN),
        ("reveal", HOVER_REVEAL),
    ):
        app._on_motion(app.toolbar_buttons[name].rect.center)
        assert app.hover_button == name
        assert app._explanation_text() == expected
    app._on_motion((0, 0))
    assert app._explanation_text() == DEFAULT_HELP


# ---------------------------------------------------------------------------
# MOVE, SCAN, REVEAL, FLAG, arrows
# ---------------------------------------------------------------------------

def test_move_arm_select_confirm_and_free_move(app):
    board = _controlled_board()
    _assign_board(app, board)
    app.render()
    _click(app, app.toolbar_buttons["move"].rect.center)
    assert app.move_armed
    assert app._explanation_text() == ARMED_HELP

    _click(app, _tile_center(app, (6, 5)))
    assert app.selected == (6, 5)
    _click(app, _tile_center(app, (6, 5)))
    assert board.player == (6, 5)
    assert board.actions == 2
    assert not app.move_armed

    _click(app, app.toolbar_buttons["move"].rect.center)
    _click(app, _tile_center(app, (5, 5)))
    _click(app, _tile_center(app, (5, 5)))
    assert board.player == (5, 5)
    assert board.actions == 2  # free revisit


def test_bounce_button_and_keyboard_return_diagonally(app):
    board = _controlled_board()
    _assign_board(app, board)
    app.render()
    assert not board.can_bounce()
    app._activate_button("bounce")  # disabled: no previous square
    assert board.player == (5, 5)
    assert board.actions == 3

    app._activate_button("move")
    _click(app, _tile_center(app, (6, 6)))
    _click(app, _tile_center(app, (6, 6)))
    assert board.player == (6, 6)
    assert board.actions == 2
    assert board.can_bounce()

    app._on_motion(app.toolbar_buttons["bounce"].rect.center)
    assert app._explanation_text() == HOVER_BOUNCE
    _click(app, app.toolbar_buttons["bounce"].rect.center)
    assert board.player == (5, 5)
    assert board.actions == 2
    assert board.prev_player == (6, 6)

    _key(app, pygame.K_BACKSPACE)
    assert board.player == (6, 6)
    assert board.actions == 2
    _key(app, pygame.K_b)
    assert board.player == (5, 5)
    assert board.actions == 2
    app.render()


def test_blank_revealed_tile_is_light_gray_not_green(app):
    board = _controlled_board(mines={(0, 0)})
    _assign_board(app, board)
    board.reveal()
    assert (6, 6) in board.revealed
    assert (6, 6) not in board.visited
    assert board.is_empty((6, 6))
    app.render()
    colour = tuple(app.screen.get_at(_tile_center(app, (6, 6)))[:3])
    assert colour == theme.COLORS["blank_revealed"]
    assert colour != theme.COLORS["traversed"]
    assert colour != theme.COLORS["revealed"]


def test_move_click_without_arming_does_nothing(app):
    board = _controlled_board()
    _assign_board(app, board)
    _click(app, _tile_center(app, (6, 5)))
    assert board.player == (5, 5)
    assert board.actions == 3
    assert (6, 5) not in board.revealed


def test_blocked_move_preview_cannot_be_confirmed(app):
    board = _controlled_board(mines={(6, 5), (0, 0)})
    _assign_board(app, board)
    _click(app, _tile_center(app, (6, 5)), button=3)
    assert (6, 5) in board.flags
    _click(app, app.toolbar_buttons["move"].rect.center)
    _click(app, _tile_center(app, (6, 6)))
    assert app.selected == (6, 6)
    _click(app, _tile_center(app, (6, 6)))
    assert board.player == (5, 5)
    assert board.actions == 3
    assert app.selected is None
    assert "blocked" in app.feedback.lower()
    app.render()


def test_disabled_reveal_click_does_not_spend(app):
    board = _controlled_board(mines={(0, 0)})
    board.actions = 0
    _assign_board(app, board)
    app._activate_button("reveal")
    assert board.actions == 0
    assert "not enough" in app.feedback.lower()


def test_scan_and_reveal_buttons(app):
    board = _controlled_board(mines={(0, 0)}, coins={(6, 6)})
    _assign_board(app, board)
    _click(app, app.toolbar_buttons["scan"].rect.center)
    assert board.scanned_counts[(5, 5)] == 0
    assert board.actions == 2
    _click(app, app.toolbar_buttons["scan"].rect.center)
    assert board.actions == 2  # repeat scan free

    _click(app, app.toolbar_buttons["reveal"].rect.center)
    assert board.actions == 2  # 2 - 1 + 1 coin
    assert (6, 6) not in board.coins
    assert app.flashes  # pickup flash recorded


def test_right_click_flags_and_unflags(app):
    board = _controlled_board(mines={(6, 6), (0, 0)})
    _assign_board(app, board)
    _click(app, _tile_center(app, (6, 6)), button=3)
    assert (6, 6) in board.flags
    _click(app, _tile_center(app, (6, 6)), button=3)
    assert (6, 6) not in board.flags


def test_arrow_keys_move_to_visited(app):
    board = _controlled_board()
    _assign_board(app, board)
    app.move_armed = True
    board.move((6, 5))
    _key(app, pygame.K_LEFT)
    assert board.player == (5, 5)
    assert not app.move_armed


def test_move_detonation_shows_loss_overlay(app):
    board = _controlled_board(mines={(6, 6)})
    _assign_board(app, board)
    app._activate_button("move")
    _click(app, _tile_center(app, (6, 6)))
    _click(app, _tile_center(app, (6, 6)))
    assert app.state == "LOSE"
    assert board.loss_reason == "mine"
    app.render()


def test_gear_confirm_and_smiley_reset(app):
    board = _controlled_board()
    _assign_board(app, board)
    _click(app, app.gear_rect.center)
    assert app.confirm_menu
    app.render()  # confirmation modal renders
    _click(app, app.confirm_buttons["no"].rect.center)
    assert not app.confirm_menu
    _click(app, app.gear_rect.center)
    _click(app, app.confirm_buttons["yes"].rect.center)
    assert app.state == "MENU"

    _assign_board(app, _controlled_board())
    app.board.move((6, 5))
    _click(app, app.smiley_rect.center)
    assert app.state == "PLAYING"
    assert app.board.player == (5, 5)
    assert app.board.actions == 3


# ---------------------------------------------------------------------------
# Rendering, scaling, screenshots
# ---------------------------------------------------------------------------

def test_render_all_sizes_and_save_screenshots(app):
    folder = os.path.join(os.path.dirname(__file__), "screenshots")
    os.makedirs(folder, exist_ok=True)
    app.go_menu()
    app.render()
    pygame.image.save(app.screen, os.path.join(folder, "menu.png"))

    for size in (10, 20, 40):
        result = generator.generate_board(size, "easy", seed=5, percentage=1.0)
        _assign_board(app, result.board)
        app.render()
        assert app.tile_size >= config.MIN_TILE_SIZE
        assert app.board_rect.right <= app.screen.get_width()
        assert app.board_rect.bottom <= app.screen.get_height()
        pygame.image.save(app.screen, os.path.join(folder, f"game_{size}.png"))

    # Win and loss visuals
    result = generator.generate_board(10, "easy", seed=5, percentage=1.0)
    board = result.board
    _assign_board(app, board)
    for action in result.route:
        if action[0] == "move":
            board.move(action[1])
        elif action[0] == "flag":
            board.flag_toggle(action[1])
        elif action[0] == "reveal":
            board.reveal()
    app.state = "WIN"
    app.render()
    pygame.image.save(app.screen, os.path.join(folder, "win.png"))

    board = _controlled_board(mines={(6, 6)})
    _assign_board(app, board)
    board.reveal()
    app.state = "LOSE"
    app.render()
    pygame.image.save(app.screen, os.path.join(folder, "loss.png"))


def test_minimum_window_keeps_40x40_tile_at_least_12(app):
    app.screen = pygame.display.set_mode(config.MIN_WINDOW, pygame.RESIZABLE)
    app.grid_size = 40
    app._layout()
    assert app.tile_size >= config.MIN_TILE_SIZE


def test_led_panel_formats_without_error(app):
    assert theme.led_text(0) == "000"
    assert theme.led_text(7) == "007"
    assert theme.led_text(42) == "042"
    assert theme.led_text(9999) == "999"
    assert theme.led_text(-5, signed=True) == "-005"
    assert theme.led_text(-1234, signed=True) == "-999"
    surface = pygame.Surface((300, 100))
    for value, signed in ((0, False), (7, False), (42, False), (999, False), (-5, True), (-99, True)):
        theme.draw_led_panel(surface, pygame.Rect(10, 10, 120, 46), value, signed=signed)


def test_timer_starts_on_first_paid_action_and_stops(app):
    board = _controlled_board(mines={(0, 0)})
    _assign_board(app, board)
    _click(app, _tile_center(app, (6, 6)), button=3)  # free flag
    assert app.timer_start is None
    board.flag_toggle((6, 6))  # remove flag
    _click(app, app.toolbar_buttons["scan"].rect.center)
    assert app.timer_start is not None
    app.timer_start = app.timer_start - 5
    assert app._elapsed() >= 4
    app.timer_stopped = 7.0
    assert app._elapsed() == 7


def test_gear_returns_to_menu_after_game_over(app):
    board = _controlled_board(mines={(6, 6)})
    _assign_board(app, board)
    board.reveal()
    app.state = "LOSE"
    _click(app, app.gear_rect.center)
    assert app.state == "MENU"


def test_overlay_reason_matches_loss_detail(app):
    board = _controlled_board(mines={(6, 6)})
    _assign_board(app, board)
    board.reveal()
    app.state = "LOSE"
    assert board.loss_detail == "revealed_mine"
    assert app._explanation_text() == "Revealed a mine."
