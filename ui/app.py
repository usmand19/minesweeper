"""Menu, game screen, input handling, and rendering."""

from __future__ import annotations

import math
import os
import time

import pygame

import config
import generator
from board import Board
from . import theme
from .widgets import Button, OptionButton, draw_gear, draw_smiley

DEFAULT_HELP = "Hover an action. Right-click a covered tile to flag or unflag."
HOVER_MOVE = (
    "Move to a highlighted tile. Green = free revisit, amber = 1 action. "
    "Click to select, click again to confirm."
)
HOVER_BOUNCE = (
    "Bounce returns to your previous square for free when it is an adjacent "
    "visited tile, including diagonals. Backspace/B also bounces."
)
HOVER_SCAN = (
    "Scan the surrounding area. First scan of a square costs 1; repeat scans are free. "
    "The banner shows the exact mine count."
)
HOVER_REVEAL = (
    "Reveal the surrounding area for 1 action. Flags are skipped. A mine ends the game. "
    "Coins revealed are collected."
)
ARMED_HELP = "Click a highlighted tile to select. Click again to confirm. Right-click still flags."
SELECTED_HELP = (
    "Selected ({x}, {y}). Cost: {cost}. Click again to confirm; click another tile to change; "
    "click MOVE to cancel."
)
NO_ACTIONS_HELP = "Not enough actions. You can still move to green visited tiles, flag, or unflag."
ZERO_HELP = "No actions left. Flag the remaining mines within reach to win."


class App:
    def __init__(self) -> None:
        pygame.init()
        theme.reset_fonts()
        pygame.display.set_caption("Minesweeper: Action Economy")
        self.screen = pygame.display.set_mode(config.DEFAULT_WINDOW, pygame.RESIZABLE)
        try:
            pygame.display.set_minimum_size(*config.MIN_WINDOW)
        except Exception:
            pass
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.sprites = theme.Sprites(root)
        self.clock = pygame.time.Clock()
        self.running = True

        self.state = "MENU"
        self.grid_size = 10
        self.difficulty = "easy"
        self.board: Board | None = None
        self.route: list[tuple] = []
        self.move_armed = False
        self.selected: tuple[int, int] | None = None
        self.hover_tile: tuple[int, int] | None = None
        self.hover_button: str | None = None
        self.feedback = ""
        self.confirm_menu = False
        self.timer_start: float | None = None
        self.timer_stopped: float | None = None
        self.flashes: list[tuple[tuple[int, int], float]] = []
        self.last_tick = time.monotonic()

        self.grid_options: list[OptionButton] = []
        self.difficulty_options: list[OptionButton] = []
        self.start_button: Button | None = None
        self.toolbar_buttons: dict[str, Button] = {}
        self.overlay_buttons: dict[str, Button] = {}
        self.confirm_buttons: dict[str, Button] = {}
        self._layout()

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------
    def _layout(self) -> None:
        w, h = self.screen.get_size()
        m = config.MARGIN
        self.header_rect = pygame.Rect(0, 0, w, config.HEADER_HEIGHT)
        self.banner_rect = pygame.Rect(m, config.HEADER_HEIGHT + 2, w - 2 * m, config.BANNER_HEIGHT - 8)
        self.toolbar_rect = pygame.Rect(0, h - config.EXPLANATION_HEIGHT - config.TOOLBAR_HEIGHT, w, config.TOOLBAR_HEIGHT)
        self.explanation_rect = pygame.Rect(m, h - config.EXPLANATION_HEIGHT + 4, w - 2 * m, config.EXPLANATION_HEIGHT - 8)

        self.gear_rect = pygame.Rect(16, 18, 48, 48)
        self.smiley_rect = pygame.Rect(w // 2 - 24, 16, 48, 48)
        self.mines_led_rect = pygame.Rect(w // 2 - 236, 20, 112, 42)
        self.timer_led_rect = pygame.Rect(w // 2 + 124, 20, 112, 42)

        board_top = config.HEADER_HEIGHT + config.BANNER_HEIGHT
        board_bottom = h - config.EXPLANATION_HEIGHT - config.TOOLBAR_HEIGHT
        self.board_area = pygame.Rect(m, board_top, w - 2 * m, max(1, board_bottom - board_top))

        cols = rows = self.grid_size
        tile = min(
            config.MAX_TILE_SIZE,
            self.board_area.width // cols,
            self.board_area.height // rows,
        )
        tile = max(1, tile)
        self.tile_size = tile
        bw, bh = tile * cols, tile * rows
        self.board_rect = pygame.Rect(
            self.board_area.centerx - bw // 2,
            self.board_area.centery - bh // 2,
            bw,
            bh,
        )

        # Toolbar
        actions_led = pygame.Rect(m + 26, self.toolbar_rect.y + 30, 152, 46)
        self.actions_led_rect = actions_led
        bw_button, bh_button = 108, 84
        gap = 16
        total = 4 * bw_button + 3 * gap
        start_x = w // 2 - total // 2
        y = self.toolbar_rect.y + 10
        self.toolbar_buttons = {
            "bounce": Button(pygame.Rect(start_x, y, bw_button, bh_button), "BOUNCE"),
            "move": Button(pygame.Rect(start_x + bw_button + gap, y, bw_button, bh_button), "MOVE", "player"),
            "scan": Button(pygame.Rect(start_x + 2 * (bw_button + gap), y, bw_button, bh_button), "SCAN", "warning"),
            "reveal": Button(pygame.Rect(start_x + 3 * (bw_button + gap), y, bw_button, bh_button), "REVEAL", "mine"),
        }

        # Menu
        panel_w = min(980, w - 80)
        panel_x = w // 2 - panel_w // 2
        top = 190
        col_w = (panel_w - 40) // 2
        self.menu_panel = pygame.Rect(panel_x, 110, panel_w, h - 150)
        self.menu_columns = [
            pygame.Rect(panel_x + 20, top, col_w, 3 * 74),
            pygame.Rect(panel_x + 20 + col_w + 20, top, col_w, 3 * 74),
        ]
        self.grid_options = []
        for i, (gw, gh, mines) in enumerate(config.GRID_OPTIONS):
            rect = pygame.Rect(panel_x + 20, top + 40 + i * 74, col_w, 64)
            self.grid_options.append(OptionButton(rect, f"{gw} x {gh}", f"{mines} mines"))
        self.difficulty_options = []
        for i, diff in enumerate(config.DIFFICULTIES):
            rect = pygame.Rect(panel_x + 20 + col_w + 20, top + 40 + i * 74, col_w, 64)
            spare = config.SPARE_ACTIONS_PER_MINE[diff]
            self.difficulty_options.append(
                OptionButton(rect, diff.title(), f"{spare} spare actions per mine")
            )
        self.start_button = Button(
            pygame.Rect(w // 2 - 140, top + 40 + 3 * 74 + 34, 280, 64), "START"
        )
        self.no_guess_rect = pygame.Rect(w // 2 - 190, top + 40 + 3 * 74 + 114, 380, 40)

        # Overlays
        self.overlay_panel = pygame.Rect(w // 2 - 210, h // 2 - 150, 420, 300)
        self.overlay_buttons = {
            "again": Button(pygame.Rect(w // 2 - 180, h // 2 + 66, 170, 50), "Play again"),
            "menu": Button(pygame.Rect(w // 2 + 10, h // 2 + 66, 170, 50), "Menu"),
        }
        self.confirm_panel = pygame.Rect(w // 2 - 230, h // 2 - 110, 460, 220)
        self.confirm_buttons = {
            "yes": Button(pygame.Rect(w // 2 - 190, h // 2 + 35, 160, 52), "Yes"),
            "no": Button(pygame.Rect(w // 2 + 30, h // 2 + 35, 160, 52), "No"),
        }
        self._sync_option_selection()

    def _sync_option_selection(self) -> None:
        for opt, (gw, _gh, _m) in zip(self.grid_options, config.GRID_OPTIONS):
            opt.selected = gw == self.grid_size
        for opt, diff in zip(self.difficulty_options, config.DIFFICULTIES):
            opt.selected = diff == self.difficulty

    # ------------------------------------------------------------------
    # Game lifecycle
    # ------------------------------------------------------------------
    def start_game(self) -> None:
        self.feedback = "Generating board..."
        self.render()
        pygame.display.flip()
        try:
            result = generator.generate_board(self.grid_size, self.difficulty)
        except Exception as exc:  # pragma: no cover - defensive UI path
            self.feedback = f"Could not generate a board: {exc}"
            return
        self.board = result.board
        self.route = result.route
        self.grid_size = result.board.grid_size
        self.state = "PLAYING"
        self.move_armed = False
        self.selected = None
        self.hover_tile = None
        self.feedback = "Board ready. Right-click to flag, or choose an action."
        self.timer_start = None
        self.timer_stopped = None
        self.flashes = []
        self.confirm_menu = False
        self._layout()

    def new_board(self) -> None:
        self.start_game()

    def go_menu(self) -> None:
        self.state = "MENU"
        self.board = None
        self.move_armed = False
        self.selected = None
        self.confirm_menu = False
        self.feedback = ""
        self._sync_option_selection()

    # ------------------------------------------------------------------
    # Event handling
    # ------------------------------------------------------------------
    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.QUIT:
            self.running = False
        elif event.type == pygame.VIDEORESIZE:
            w = max(config.MIN_WINDOW[0], event.w)
            h = max(config.MIN_WINDOW[1], event.h)
            self.screen = pygame.display.set_mode((w, h), pygame.RESIZABLE)
            self._layout()
        elif event.type == pygame.MOUSEMOTION:
            self._on_motion(event.pos)
        elif event.type == pygame.MOUSEBUTTONDOWN:
            if event.button == 1:
                self._on_left_click(event.pos)
            elif event.button == 3:
                self._on_right_click(event.pos)
        elif event.type == pygame.KEYDOWN:
            self._on_key(event)

    def _on_motion(self, pos: tuple[int, int]) -> None:
        self.hover_button = None
        self.hover_tile = None
        if self.state == "MENU":
            for opt in self.grid_options + self.difficulty_options:
                opt.hovered = opt.hit(pos)
            if self.start_button:
                self.start_button.hovered = self.start_button.hit(pos)
            return

        for name, button in self.toolbar_buttons.items():
            button.hovered = button.hit(pos)
            if button.hovered:
                self.hover_button = name
                self.feedback = ""
        if self.board and self.state in ("PLAYING", "WIN", "LOSE"):
            self.hover_tile = self._tile_at(pos)

    def _on_left_click(self, pos: tuple[int, int]) -> None:
        if self.state == "MENU":
            for i, opt in enumerate(self.grid_options):
                if opt.hit(pos):
                    self.grid_size = config.GRID_OPTIONS[i][0]
                    self._sync_option_selection()
                    return
            for i, opt in enumerate(self.difficulty_options):
                if opt.hit(pos):
                    self.difficulty = config.DIFFICULTIES[i]
                    self._sync_option_selection()
                    return
            if self.start_button and self.start_button.hit(pos):
                self.start_game()
            return

        if self.confirm_menu:
            if self.confirm_buttons["yes"].hit(pos):
                self.go_menu()
            elif self.confirm_buttons["no"].hit(pos):
                self.confirm_menu = False
            return

        if self.gear_rect.collidepoint(pos):
            if self.state == "PLAYING":
                self.confirm_menu = True
            else:
                self.go_menu()
            return
        if self.smiley_rect.collidepoint(pos):
            self.new_board()
            return

        if self.state in ("WIN", "LOSE"):
            if self.overlay_buttons["again"].hit(pos):
                self.new_board()
            elif self.overlay_buttons["menu"].hit(pos):
                self.go_menu()
            return

        for name, button in self.toolbar_buttons.items():
            if button.hit(pos):
                self._activate_button(name)
                return

        tile = self._tile_at(pos)
        if tile is not None and self.move_armed:
            self._select_move_target(tile)

    def _on_right_click(self, pos: tuple[int, int]) -> None:
        if self.state != "PLAYING" or self.board is None or self.confirm_menu:
            return
        tile = self._tile_at(pos)
        if tile is None:
            return
        before = set(self.board.coins)
        result = self.board.flag_toggle(tile)
        self._collect_flashes(before)
        self.feedback = result.message
        if self.move_armed and self.selected is not None:
            legal = self.board.legal_move_targets()
            if self.selected not in legal or self.board.move_blocked_by_flag(self.selected):
                self.selected = None
        self._after_action(result)

    def _on_key(self, event: pygame.event.Event) -> None:
        if event.key == pygame.K_ESCAPE:
            if self.confirm_menu:
                self.confirm_menu = False
            elif self.state == "PLAYING":
                self.confirm_menu = True
            elif self.state in ("WIN", "LOSE"):
                self.go_menu()
            return

        if self.state == "MENU":
            if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self.start_game()
            return

        if self.state != "PLAYING" or self.board is None or self.confirm_menu:
            return

        if event.key in (pygame.K_BACKSPACE, pygame.K_b):
            self.move_armed = False
            self.selected = None
            if self.board.can_bounce():
                result = self.board.bounce()
                self.feedback = result.message
                self._after_action(result)
            else:
                self.feedback = "No previous square to bounce to."
            return

        directions = {
            pygame.K_UP: "up",
            pygame.K_DOWN: "down",
            pygame.K_LEFT: "left",
            pygame.K_RIGHT: "right",
        }
        if event.key in directions:
            self.move_armed = False
            self.selected = None
            before = set(self.board.coins)
            result = self.board.arrow_step(directions[event.key])
            self._collect_flashes(before)
            self.feedback = result.message
            self._after_action(result)

    def _activate_button(self, name: str) -> None:
        if self.board is None or self.state != "PLAYING":
            return
        if name == "move":
            self.move_armed = not self.move_armed
            self.selected = None
            self.feedback = ARMED_HELP if self.move_armed else ""
            return

        if name == "bounce":
            if not self.board.can_bounce():
                self.feedback = "No previous square to bounce to."
                return
            self.move_armed = False
            self.selected = None
            result = self.board.bounce()
            self.feedback = result.message
            self._after_action(result)
            return

        if name == "scan":
            if self.board.player not in self.board.scanned_counts and self.board.actions < config.SCAN_COST:
                self.feedback = "Not enough actions."
                return
        elif name == "reveal":
            if self.board.actions < config.REVEAL_COST:
                self.feedback = "Not enough actions."
                return
            if not self.board.reveal_available():
                self.feedback = "Nothing to reveal here."
                return

        self.move_armed = False
        self.selected = None
        before = set(self.board.coins)
        if name == "scan":
            result = self.board.scan()
        else:
            result = self.board.reveal()
        self._collect_flashes(before)
        self.feedback = result.message
        self._after_action(result)

    def _select_move_target(self, tile: tuple[int, int]) -> None:
        assert self.board is not None
        legal = self.board.legal_move_targets()
        if tile not in legal:
            return
        if self.selected != tile:
            self.selected = tile
            return
        if self.board.move_blocked_by_flag(tile):
            self.feedback = "That path is blocked by a flag."
            self.selected = None
            return
        before = set(self.board.coins)
        result = self.board.move(tile)
        self._collect_flashes(before)
        self.feedback = result.message
        if result.ok:
            self.move_armed = False
            self.selected = None
        elif "blocked" in result.message.lower():
            self.selected = None
        self._after_action(result)

    def _after_action(self, result) -> None:
        if self.board is None:
            return
        if self.board.paid_actions_taken > 0 and self.timer_start is None:
            self.timer_start = time.monotonic()
        if self.board.status == "win":
            self.state = "WIN"
            if self.timer_start is not None and self.timer_stopped is None:
                self.timer_stopped = time.monotonic() - self.timer_start
            self.move_armed = False
            self.selected = None
        elif self.board.status == "lose":
            self.state = "LOSE"
            if self.timer_start is not None and self.timer_stopped is None:
                self.timer_stopped = time.monotonic() - self.timer_start
            self.move_armed = False
            self.selected = None
        elif self.board.actions <= 0:
            self.feedback = ZERO_HELP

    def _collect_flashes(self, before: set[tuple[int, int]]) -> None:
        if self.board is None:
            return
        now = time.monotonic()
        for pos in before - self.board.coins:
            self.flashes.append((pos, now))

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _tile_at(self, pos: tuple[int, int]) -> tuple[int, int] | None:
        if self.board is None:
            return None
        x, y = pos
        rect = self.board_rect
        if not rect.collidepoint(x, y):
            return None
        col = (x - rect.x) // self.tile_size
        row = (y - rect.y) // self.tile_size
        if 0 <= col < self.board.width and 0 <= row < self.board.height:
            return int(col), int(row)
        return None

    def _tile_rect(self, pos: tuple[int, int]) -> pygame.Rect:
        return pygame.Rect(
            self.board_rect.x + pos[0] * self.tile_size,
            self.board_rect.y + pos[1] * self.tile_size,
            self.tile_size,
            self.tile_size,
        )

    def _elapsed(self) -> int:
        if self.timer_stopped is not None:
            return int(min(config.TIMER_MAX, self.timer_stopped))
        if self.timer_start is None:
            return 0
        return int(min(config.TIMER_MAX, time.monotonic() - self.timer_start))

    def _explanation_text(self) -> str:
        if self.confirm_menu:
            return "Abandon the current game and return to the menu?"
        if self.state == "WIN":
            return "You win! Every mine is flagged."
        if self.state == "LOSE":
            if self.board is not None and self.board.loss_detail == "revealed_mine":
                return "Revealed a mine."
            if self.board is not None and self.board.loss_detail == "move_mine":
                return "Mine detonated."
            return "Out of actions."
        if self.move_armed:
            if self.selected is not None and self.board is not None:
                cost = self.board.move_cost(self.selected)
                cost_text = "free" if cost == 0 else f"{cost} action"
                return SELECTED_HELP.format(x=self.selected[0], y=self.selected[1], cost=cost_text)
            return ARMED_HELP
        if self.hover_button == "move":
            return HOVER_MOVE
        if self.hover_button == "bounce":
            return HOVER_BOUNCE
        if self.hover_button == "scan":
            return HOVER_SCAN
        if self.hover_button == "reveal":
            return HOVER_REVEAL
        if self.feedback:
            return self.feedback
        if self.board and self.board.actions <= 0:
            return ZERO_HELP
        return DEFAULT_HELP

    # ------------------------------------------------------------------
    # Rendering
    # ------------------------------------------------------------------
    def render(self) -> None:
        self.screen.fill(theme.COLORS["face"])
        if self.state == "MENU":
            self._render_menu()
        else:
            self._render_game()
        pygame.display.flip()

    def _render_menu(self) -> None:
        w, h = self.screen.get_size()
        theme.draw_bevel(self.screen, self.menu_panel)
        title = theme.font(44, bold=True).render("MINESWEEPER", True, theme.COLORS["text"])
        self.screen.blit(title, (w // 2 - title.get_width() // 2, 130))
        sub = theme.font(17).render("Turn-based action economy", True, theme.COLORS["text"])
        self.screen.blit(sub, (w // 2 - sub.get_width() // 2, 182))

        for label, x in (("GRID SIZE", self.menu_columns[0].x), ("DIFFICULTY", self.menu_columns[1].x)):
            text = theme.font(16, bold=True).render(label, True, theme.COLORS["text"])
            self.screen.blit(text, (x + 4, 208))

        for opt in self.grid_options + self.difficulty_options:
            opt.draw(self.screen)
        if self.start_button:
            self.start_button.enabled = True
            self.start_button.draw(self.screen, self.sprites)

        pygame.draw.rect(self.screen, theme.COLORS["bevel_shadow"], self.no_guess_rect, 2)
        pygame.draw.rect(self.screen, theme.COLORS["face"], self.no_guess_rect.inflate(-6, -6))
        box = pygame.Rect(self.no_guess_rect.x + 10, self.no_guess_rect.y + 10, 18, 18)
        pygame.draw.rect(self.screen, theme.COLORS["bevel_light"], box)
        pygame.draw.rect(self.screen, theme.COLORS["bevel_shadow"], box, 2)
        text = theme.font(15).render(
            "No-guess mode (coming soon)", True, theme.COLORS["text_disabled"]
        )
        self.screen.blit(text, (box.right + 10, self.no_guess_rect.y + 11))

    def _render_game(self) -> None:
        board = self.board
        if board is None:
            return
        self._render_header(board)
        self._render_banner(board)
        self._render_board(board)
        self._render_toolbar(board)
        self._render_explanation()
        if self.state in ("WIN", "LOSE"):
            self._render_overlay(board)
        if self.confirm_menu:
            self._render_confirm()

    def _render_header(self, board: Board) -> None:
        theme.draw_bevel(self.screen, self.header_rect)
        draw_gear(self.screen, self.gear_rect, self.gear_rect.collidepoint(pygame.mouse.get_pos()))
        draw_smiley(
            self.screen,
            self.smiley_rect,
            "cool" if self.state == "WIN" else "dead" if self.state == "LOSE" else "worried" if self.move_armed else "happy",
        )
        theme.draw_led_panel(self.screen, self.mines_led_rect, board.mines_remaining(), signed=True)
        theme.draw_led_panel(self.screen, self.timer_led_rect, self._elapsed())

    def _render_banner(self, board: Board) -> None:
        rect = self.banner_rect
        pygame.draw.rect(self.screen, theme.COLORS["banner_bg"], rect)
        warning = board.is_warning(board.player)
        if warning:
            pulse = (math.sin(time.monotonic() * 2 * math.pi * config.BANNER_PULSE_HZ) + 1) / 2
            colour = (
                int(theme.COLORS["banner_glow"][0] * (0.45 + 0.55 * pulse)),
                int(theme.COLORS["banner_glow"][1] * (0.2 + 0.5 * pulse)),
                int(theme.COLORS["banner_glow"][2] * (0.2 + 0.5 * pulse)),
            )
            pygame.draw.rect(self.screen, colour, rect, 4)
        else:
            pygame.draw.rect(self.screen, theme.COLORS["bevel_shadow"], rect, 2)

        count = board.scanned_count(board.player)
        text = "-" if count is None else str(count)
        rendered = theme.font(30, bold=True).render(text, True, theme.COLORS["led_red"])
        self.screen.blit(rendered, (rect.centerx - rendered.get_width() // 2, rect.centery - rendered.get_height() // 2))
        label = theme.font(12, bold=True).render("SURROUNDING MINES", True, theme.COLORS["banner_glow"])
        self.screen.blit(label, (rect.x + 12, rect.y + 6))

    def _render_board(self, board: Board) -> None:
        size = self.tile_size
        loss = self.state == "LOSE"
        move_targets = board.legal_move_targets() if (self.state == "PLAYING" and self.move_armed) else set()
        move_area: set[tuple[int, int]] = set()
        if self.state == "PLAYING" and self.move_armed:
            move_area = set(board.area_tiles(board.player, config.MOVE_AREA))
        selected_path: set[tuple[int, int]] = set()
        selected_blocked = False
        if self.selected is not None and self.state == "PLAYING":
            selected_path = set(board.supercover(board.player, self.selected)[1:])
            selected_blocked = board.move_blocked_by_flag(self.selected)

        for y in range(board.height):
            for x in range(board.width):
                pos = (x, y)
                rect = self._tile_rect(pos)
                mine = pos in board.mines
                flagged = pos in board.flags
                revealed = pos in board.revealed

                if loss and mine:
                    fill = theme.COLORS["exploded"] if pos == board.exploded_mine else theme.COLORS["face"]
                    theme.draw_flat_tile(self.screen, rect, fill)
                    if size >= 8:
                        self.screen.blit(self.sprites.get("mine", size), rect.topleft)
                    if flagged and size >= 8:
                        self.screen.blit(self.sprites.get("flag", size), rect.topleft)
                    if pos == board.player and size >= 8:
                        self.screen.blit(self.sprites.get("player", size), rect.topleft)
                    continue

                if flagged and not mine:
                    if loss:
                        theme.draw_bevel(self.screen, rect)
                        self.screen.blit(self.sprites.get("flag", size), rect.topleft)
                        pygame.draw.line(self.screen, theme.COLORS["wrong_flag"], rect.topleft, rect.bottomright, 3)
                        pygame.draw.line(self.screen, theme.COLORS["wrong_flag"], rect.topright, rect.bottomleft, 3)
                    else:
                        theme.draw_bevel(self.screen, rect)
                        self.screen.blit(self.sprites.get("flag", size), rect.topleft)
                        if pos in move_area:
                            overlay = pygame.Surface((size, size), pygame.SRCALPHA)
                            overlay.fill((*theme.COLORS["wrong_flag"], 65))
                            self.screen.blit(overlay, rect.topleft)
                            pygame.draw.rect(self.screen, theme.COLORS["wrong_flag"], rect, 2)
                    continue

                if flagged:
                    theme.draw_bevel(self.screen, rect)
                    self.screen.blit(self.sprites.get("flag", size), rect.topleft)
                    if pos in move_area:
                        overlay = pygame.Surface((size, size), pygame.SRCALPHA)
                        overlay.fill((*theme.COLORS["wrong_flag"], 65))
                        self.screen.blit(overlay, rect.topleft)
                        pygame.draw.rect(self.screen, theme.COLORS["wrong_flag"], rect, 2)
                    continue

                if revealed:
                    if pos in board.visited:
                        fill = theme.COLORS["traversed"]
                    elif board.is_empty(pos):
                        # Revealed blank, not yet travelled: light grey so it
                        # is distinct from covered grey and visited green.
                        fill = theme.COLORS["blank_revealed"]
                    else:
                        fill = theme.COLORS["revealed"]
                    theme.draw_flat_tile(self.screen, rect, fill)
                    if board.adjacent_mines(pos) > 0 and size >= 8:
                        self.screen.blit(self.sprites.get("warning", size), rect.topleft)
                else:
                    theme.draw_bevel(self.screen, rect)

                if pos == board.player and size >= 8:
                    self.screen.blit(self.sprites.get("player", size), rect.topleft)

                if pos in move_targets:
                    colour = theme.COLORS["move_free"] if board.move_cost(pos) == 0 else theme.COLORS["move_paid"]
                    overlay = pygame.Surface((size, size), pygame.SRCALPHA)
                    overlay.fill((*colour, 70))
                    self.screen.blit(overlay, rect.topleft)
                    pygame.draw.rect(self.screen, colour, rect, 2)
                elif pos in move_area:
                    # Visited tiles farther than one step are not selectable.
                    overlay = pygame.Surface((size, size), pygame.SRCALPHA)
                    overlay.fill((*theme.COLORS["bevel_outline"], 45))
                    self.screen.blit(overlay, rect.topleft)
                    pygame.draw.rect(self.screen, theme.COLORS["bevel_shadow"], rect, 1)
                if pos in selected_path:
                    overlay = pygame.Surface((size, size), pygame.SRCALPHA)
                    if selected_blocked:
                        overlay.fill((*theme.COLORS["wrong_flag"], 80))
                    else:
                        overlay.fill((*theme.COLORS["selected"], 55))
                    self.screen.blit(overlay, rect.topleft)
                if pos == self.selected:
                    pygame.draw.rect(
                        self.screen,
                        theme.COLORS["wrong_flag"] if selected_blocked else theme.COLORS["selected"],
                        rect,
                        3,
                    )
                elif pos == self.hover_tile and self.state == "PLAYING":
                    pygame.draw.rect(self.screen, theme.COLORS["bevel_light"], rect, 1)

        now = time.monotonic()
        self.flashes = [(p, t) for p, t in self.flashes if now - t < 0.55]
        for pos, started in self.flashes:
            if 0 <= pos[0] < board.width and 0 <= pos[1] < board.height:
                rect = self._tile_rect(pos)
                self.screen.blit(self.sprites.get("coin", size), rect.topleft)

        pygame.draw.rect(self.screen, theme.COLORS["bevel_outline"], self.board_rect, 2)

    def _render_toolbar(self, board: Board) -> None:
        pygame.draw.rect(self.screen, theme.COLORS["face"], self.toolbar_rect)
        label = theme.font(12, bold=True).render("ACTIONS", True, theme.COLORS["text"])
        self.screen.blit(label, (self.actions_led_rect.x, self.actions_led_rect.y - 18))
        theme.draw_led_panel(
            self.screen, self.actions_led_rect, board.actions, left_inset=40
        )
        self.screen.blit(
            self.sprites.get("coin", 30),
            (self.actions_led_rect.x + 6, self.actions_led_rect.centery - 15),
        )

        self.toolbar_buttons["move"].enabled = True
        self.toolbar_buttons["move"].armed = self.move_armed
        self.toolbar_buttons["bounce"].enabled = board.can_bounce()
        self.toolbar_buttons["scan"].enabled = (
            board.player in board.scanned_counts or board.actions >= config.SCAN_COST
        )
        self.toolbar_buttons["reveal"].enabled = (
            board.actions >= config.REVEAL_COST and board.reveal_available()
        )
        for button in self.toolbar_buttons.values():
            button.draw(self.screen, self.sprites)

    def _render_explanation(self) -> None:
        theme.draw_bevel(self.screen, self.explanation_rect)
        text = self._explanation_text()
        self._draw_wrapped(text, self.explanation_rect.inflate(-24, -16))

    def _draw_wrapped(self, text: str, rect: pygame.Rect) -> None:
        f = theme.font(16)
        words = text.split()
        lines: list[str] = []
        current = ""
        for word in words:
            trial = (current + " " + word).strip()
            if f.size(trial)[0] <= rect.width:
                current = trial
            else:
                if current:
                    lines.append(current)
                current = word
        if current:
            lines.append(current)
        y = rect.y + 4
        for line in lines[:4]:
            img = f.render(line, True, theme.COLORS["text"])
            self.screen.blit(img, (rect.x, y))
            y += img.get_height() + 4

    def _render_overlay(self, board: Board) -> None:
        dim = pygame.Surface(self.screen.get_size(), pygame.SRCALPHA)
        dim.fill((*theme.COLORS["bevel_outline"], 150))
        self.screen.blit(dim, (0, 0))
        theme.draw_bevel(self.screen, self.overlay_panel)
        win = self.state == "WIN"
        title = "You win!" if win else "Game over."
        img = theme.font(30, bold=True).render(title, True, theme.COLORS["text"])
        self.screen.blit(img, (self.overlay_panel.centerx - img.get_width() // 2, self.overlay_panel.y + 22))

        if win:
            reason = "Every mine is flagged."
        elif board.loss_detail == "out_of_actions":
            reason = "Out of actions."
        elif board.loss_detail == "revealed_mine":
            reason = "Revealed a mine."
        elif board.loss_detail == "move_mine":
            reason = "Mine detonated."
        else:
            reason = ""
        img = theme.font(17).render(reason, True, theme.COLORS["text"])
        self.screen.blit(img, (self.overlay_panel.centerx - img.get_width() // 2, self.overlay_panel.y + 68))

        lines = [
            f"Time: {self._elapsed()} s",
            f"Actions remaining: {board.actions}",
            f"Mines flagged: {len(board.flags)} / {len(board.mines)}",
        ]
        y = self.overlay_panel.y + 102
        for line in lines:
            img = theme.font(17).render(line, True, theme.COLORS["text"])
            self.screen.blit(img, (self.overlay_panel.centerx - img.get_width() // 2, y))
            y += 25

        for button in self.overlay_buttons.values():
            button.draw(self.screen, self.sprites)

    def _render_confirm(self) -> None:
        dim = pygame.Surface(self.screen.get_size(), pygame.SRCALPHA)
        dim.fill((*theme.COLORS["bevel_outline"], 140))
        self.screen.blit(dim, (0, 0))
        theme.draw_bevel(self.screen, self.confirm_panel)
        img = theme.font(24, bold=True).render("Abandon current game?", True, theme.COLORS["text"])
        self.screen.blit(img, (self.confirm_panel.centerx - img.get_width() // 2, self.confirm_panel.y + 38))
        img = theme.font(16).render("Your progress will be lost.", True, theme.COLORS["text"])
        self.screen.blit(img, (self.confirm_panel.centerx - img.get_width() // 2, self.confirm_panel.y + 82))
        for button in self.confirm_buttons.values():
            button.draw(self.screen, self.sprites)

    # ------------------------------------------------------------------
    def tick(self) -> None:
        self.clock.tick(60)
