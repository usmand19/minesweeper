"""Pure game rules for the turn-based Minesweeper variant.

No pygame imports.  The UI reads state and calls the public action methods.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

import config

Pos = tuple[int, int]

DIRECTIONS_4 = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}


def neighbours8(pos: Pos) -> Iterable[Pos]:
    x, y = pos
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if dx or dy:
                yield x + dx, y + dy


@dataclass
class ActionResult:
    ok: bool = False
    cost: int = 0
    coins_collected: int = 0
    revealed: list[Pos] = field(default_factory=list)
    game_over: bool = False
    win: bool = False
    loss_reason: str | None = None
    message: str = ""


class Board:
    """All game state and rules.

    ``mines`` and ``coins`` are supplied by the generator.  When they are
    omitted the board is empty of mines/coins, which is useful for unit tests.
    """

    def __init__(
        self,
        width: int,
        height: int,
        difficulty: str = "easy",
        seed: int | None = None,
        mines: Iterable[Pos] | None = None,
        coins: Iterable[Pos] | None = None,
    ) -> None:
        self.width = width
        self.height = height
        self.difficulty = difficulty
        self.grid_size = width
        self.seed = seed
        self.spare_target = config.SPARE_ACTIONS_PER_MINE.get(difficulty, 1) * (
            config.MINE_COUNTS.get(width, 0)
        )

        self.start: Pos = config.start_center(width, height)
        self.mines: set[Pos] = set(mines or ())
        self.coins: set[Pos] = set(coins or ())
        self.flags: set[Pos] = set()
        self.revealed: set[Pos] = {self.start}
        self.visited: set[Pos] = {self.start}
        self.scanned_counts: dict[Pos, int] = {}
        self.player: Pos = self.start
        self.prev_player: Pos | None = None
        self.actions: int = config.START_ACTIONS
        self.status: str = "playing"
        self.loss_reason: str | None = None
        self.loss_detail: str | None = None
        self.exploded_mine: Pos | None = None
        self.paid_actions_taken: int = 0

    # ------------------------------------------------------------------
    # Geometry helpers
    # ------------------------------------------------------------------
    def in_bounds(self, pos: Pos) -> bool:
        x, y = pos
        return 0 <= x < self.width and 0 <= y < self.height

    def area_tiles(self, center: Pos, area: config.Area) -> list[Pos]:
        cx, cy = center
        tiles: list[Pos] = []
        for y in range(cy + area.offset_y, cy + area.offset_y + area.height):
            for x in range(cx + area.offset_x, cx + area.offset_x + area.width):
                pos = (x, y)
                if not self.in_bounds(pos):
                    continue
                if area.exclude_center and pos == center:
                    continue
                tiles.append(pos)
        return tiles

    def adjacent_mines(self, pos: Pos) -> int:
        return sum(1 for n in neighbours8(pos) if n in self.mines)

    def is_mine(self, pos: Pos) -> bool:
        return pos in self.mines

    def is_safe(self, pos: Pos) -> bool:
        return pos not in self.mines

    def is_warning(self, pos: Pos) -> bool:
        return pos in self.revealed and self.adjacent_mines(pos) > 0

    def is_empty(self, pos: Pos) -> bool:
        return pos not in self.mines and self.adjacent_mines(pos) == 0

    def is_covered(self, pos: Pos) -> bool:
        return pos not in self.revealed and pos not in self.flags

    def supercover(self, start: Pos, end: Pos) -> list[Pos]:
        """Every tile the centre-to-centre line touches.

        Includes the start and the end.  Exact corner crossings include both
        orthogonal side tiles (a true supercover).
        """
        x0, y0 = start
        x1, y1 = end
        dx, dy = x1 - x0, y1 - y0
        nx, ny = abs(dx), abs(dy)
        sign_x = 1 if dx > 0 else -1
        sign_y = 1 if dy > 0 else -1
        x, y = x0, y0
        ix = iy = 0
        path: list[Pos] = [(x, y)]
        while ix < nx or iy < ny:
            if ix < nx and iy < ny:
                # Compare (ix + .5) / nx and (iy + .5) / ny exactly.
                left = (2 * ix + 1) * ny
                right = (2 * iy + 1) * nx
            elif ix < nx:
                left, right = 0, 1  # force x step
            else:
                left, right = 1, 0  # force y step

            if left < right:
                x += sign_x
                ix += 1
                path.append((x, y))
            elif right < left:
                y += sign_y
                iy += 1
                path.append((x, y))
            else:
                sx, sy = x + sign_x, y + sign_y
                path.append((sx, y))
                path.append((x, sy))
                path.append((sx, sy))
                x, y = sx, sy
                ix += 1
                iy += 1
        return path

    # ------------------------------------------------------------------
    # MOVE
    # ------------------------------------------------------------------
    def is_adjacent_visited(self, pos: Pos) -> bool:
        if pos not in self.visited:
            return False
        px, py = self.player
        return max(abs(pos[0] - px), abs(pos[1] - py)) == 1

    def move_cost(self, target: Pos) -> int:
        return 0 if self.is_adjacent_visited(target) else config.MOVE_COST

    def move_blocked_by_flag(self, target: Pos) -> bool:
        # Retracing to an adjacent visited tile is a known safe step and does
        # not check the supercover or its flags.
        if self.is_adjacent_visited(target):
            return False
        return any(
            p in self.flags for p in self.supercover(self.player, target)[1:]
        )

    def legal_move_targets(self) -> set[Pos]:
        """Tiles MOVE can select right now (excluding action affordability)."""
        if self.status != "playing":
            return set()
        targets: set[Pos] = set()
        for pos in self.area_tiles(self.player, config.MOVE_AREA):
            if pos in self.flags:
                continue
            if pos in self.visited:
                if self.is_adjacent_visited(pos):
                    targets.add(pos)
            else:
                targets.add(pos)
        return targets

    def move(self, target: Pos) -> ActionResult:
        result = ActionResult()
        if self.status != "playing":
            result.message = "The game is over."
            return result
        if target not in self.legal_move_targets():
            result.message = "That tile cannot be selected."
            return result

        if self.is_adjacent_visited(target):
            self.prev_player = self.player
            self.player = target
            result.ok = True
            result.cost = 0
            result.message = "Moved to a visited tile."
            self._finish_action(result)
            return result

        if self.actions < config.MOVE_COST:
            result.message = "Not enough actions."
            return result
        if self.move_blocked_by_flag(target):
            result.message = "That path is blocked by a flag."
            return result

        previous = self.player
        path = self.supercover(self.player, target)
        self.actions -= config.MOVE_COST
        self.paid_actions_taken += 1
        result.cost = config.MOVE_COST

        for pos in path[1:]:
            if pos in self.mines and pos not in self.flags:
                self.prev_player = previous
                self.player = pos
                self.exploded_mine = pos
                self.status = "lose"
                self.loss_reason = "mine"
                self.loss_detail = "move_mine"
                result.ok = True
                result.game_over = True
                result.loss_reason = "mine"
                result.message = "Mine detonated."
                return result

        self.prev_player = previous
        self.player = target
        opened: list[Pos] = []
        if target not in self.revealed and target not in self.flags:
            self.revealed.add(target)
            opened.append(target)
        collected = self._collect_coins([target])
        self.visited.add(target)
        result.ok = True
        result.revealed = opened
        result.coins_collected = collected
        result.message = "Moved."
        self._finish_action(result)
        return result

    def arrow_step(self, direction: str) -> ActionResult:
        result = ActionResult()
        if self.status != "playing":
            result.message = "The game is over."
            return result
        delta = DIRECTIONS_4.get(direction)
        if delta is None:
            result.message = "Unknown direction."
            return result
        target = (self.player[0] + delta[0], self.player[1] + delta[1])
        if not self.in_bounds(target) or target not in self.visited:
            result.message = "You can only step onto a visited tile."
            return result
        self.prev_player = self.player
        self.player = target
        result.ok = True
        result.message = "Moved to a visited tile."
        self._finish_action(result)
        return result

    def can_bounce(self) -> bool:
        """True when the previous square is an adjacent visited tile."""
        if self.status != "playing" or self.prev_player is None:
            return False
        if self.prev_player not in self.visited or self.prev_player == self.player:
            return False
        px, py = self.player
        qx, qy = self.prev_player
        return max(abs(px - qx), abs(py - qy)) == 1

    def bounce(self) -> ActionResult:
        """Free return to the previous square (including a diagonal step)."""
        result = ActionResult()
        if self.status != "playing":
            result.message = "The game is over."
            return result
        if not self.can_bounce():
            result.message = "No previous square to bounce to."
            return result
        old = self.player
        self.player = self.prev_player  # type: ignore[assignment]
        self.prev_player = old
        result.ok = True
        result.cost = 0
        result.message = "Bounced back."
        self._finish_action(result)
        return result

    # ------------------------------------------------------------------
    # SCAN
    # ------------------------------------------------------------------
    def scan(self) -> ActionResult:
        result = ActionResult()
        if self.status != "playing":
            result.message = "The game is over."
            return result
        if self.player in self.scanned_counts:
            count = self.scanned_counts[self.player]
            result.ok = True
            result.message = f"Already scanned: {count} mines nearby."
            return result
        if self.actions < config.SCAN_COST:
            result.message = "Not enough actions."
            return result

        self.actions -= config.SCAN_COST
        self.paid_actions_taken += 1
        count = sum(
            1
            for pos in self.area_tiles(self.player, config.SCAN_AREA)
            if pos in self.mines
        )
        self.scanned_counts[self.player] = count
        result.ok = True
        result.cost = config.SCAN_COST
        result.message = f"Scanned: {count} mines nearby."
        self._finish_action(result)
        return result

    # ------------------------------------------------------------------
    # REVEAL
    # ------------------------------------------------------------------
    def reveal_available(self) -> bool:
        if self.status != "playing":
            return False
        return any(
            pos not in self.revealed and pos not in self.flags
            for pos in self.area_tiles(self.player, config.REVEAL_AREA)
        )

    def reveal(self) -> ActionResult:
        result = ActionResult()
        if self.status != "playing":
            result.message = "The game is over."
            return result
        if self.actions < config.REVEAL_COST:
            result.message = "Not enough actions."
            return result
        if not self.reveal_available():
            result.message = "Nothing to reveal here."
            return result

        self.actions -= config.REVEAL_COST
        self.paid_actions_taken += 1
        result.cost = config.REVEAL_COST

        initial = self.area_tiles(self.player, config.REVEAL_AREA)
        mine_hit = next(
            (p for p in sorted(initial, key=lambda p: (p[1], p[0])) if p in self.mines and p not in self.flags),
            None,
        )
        safe_initial = [p for p in initial if p not in self.mines and p not in self.flags]
        for pos in safe_initial:
            if pos not in self.revealed:
                self.revealed.add(pos)
                result.revealed.append(pos)
        result.coins_collected += self._collect_coins(safe_initial)

        if mine_hit is not None:
            self.exploded_mine = mine_hit
            self.status = "lose"
            self.loss_reason = "mine"
            self.loss_detail = "revealed_mine"
            result.ok = True
            result.game_over = True
            result.loss_reason = "mine"
            result.message = "Revealed a mine."
            return result

        # Cascade through empty tiles only, within Chebyshev radius.
        radius = config.CASCADE_RADIUS.get(self.grid_size, 2)
        px, py = self.player
        frontier = [
            p for p in safe_initial if self.is_empty(p) and p in self.revealed
        ]
        seen = set(frontier)
        opened: list[Pos] = []
        while frontier:
            pos = frontier.pop()
            for nxt in neighbours8(pos):
                if nxt in seen or not self.in_bounds(nxt):
                    continue
                if max(abs(nxt[0] - px), abs(nxt[1] - py)) > radius:
                    continue
                if nxt in self.flags or nxt in self.mines:
                    continue
                if not self.is_empty(nxt):
                    continue
                seen.add(nxt)
                if nxt not in self.revealed:
                    self.revealed.add(nxt)
                    opened.append(nxt)
                frontier.append(nxt)
        result.revealed.extend(opened)
        result.coins_collected += self._collect_coins(opened)

        result.ok = True
        result.message = (
            f"Revealed {len(result.revealed)} tiles; "
            f"collected {result.coins_collected} coins."
        )
        self._finish_action(result)
        return result

    # ------------------------------------------------------------------
    # FLAG
    # ------------------------------------------------------------------
    def flag_toggle(self, pos: Pos) -> ActionResult:
        result = ActionResult()
        if self.status != "playing":
            result.message = "The game is over."
            return result
        if not self.in_bounds(pos):
            result.message = "Outside the board."
            return result
        if pos not in self.area_tiles(self.player, config.FLAG_AREA):
            result.message = "That tile is out of flagging range."
            return result
        if pos in self.revealed:
            result.message = "That tile is already revealed."
            return result

        if pos in self.flags:
            if self.actions < config.UNFLAG_COST:
                result.message = "Not enough actions."
                return result
            self.actions -= config.UNFLAG_COST
            if config.UNFLAG_COST:
                self.paid_actions_taken += 1
            self.flags.discard(pos)
            result.ok = True
            result.cost = config.UNFLAG_COST
            result.message = f"Flag removed. Mines minus flags: {self.mines_remaining()}."
        else:
            if self.actions < config.FLAG_COST:
                result.message = "Not enough actions."
                return result
            self.actions -= config.FLAG_COST
            if config.FLAG_COST:
                self.paid_actions_taken += 1
            self.flags.add(pos)
            result.ok = True
            result.cost = config.FLAG_COST
            result.message = f"Flag placed. Mines minus flags: {self.mines_remaining()}."

        self._finish_action(result)
        return result

    def mines_remaining(self) -> int:
        return len(self.mines) - len(self.flags)

    # ------------------------------------------------------------------
    # Win / loss resolution
    # ------------------------------------------------------------------
    def check_win(self) -> bool:
        return self.flags == self.mines

    def free_reach_tiles(self) -> set[Pos]:
        reachable = {self.player}
        frontier = [self.player]
        while frontier:
            pos = frontier.pop()
            for nxt in neighbours8(pos):
                if nxt in self.visited and nxt not in reachable:
                    reachable.add(nxt)
                    frontier.append(nxt)
        return reachable

    def free_reach_win_possible(self) -> bool:
        """Can zero-cost actions still reach a win state?"""
        reachable = self.free_reach_tiles()
        flag_positions: set[Pos] = set()
        for pos in reachable:
            flag_positions.update(self.area_tiles(pos, config.FLAG_AREA))

        wrong_flags = self.flags - self.mines
        if config.UNFLAG_COST > 0 and wrong_flags:
            return False
        for flag in wrong_flags:
            if flag not in flag_positions:
                return False

        needed = self.mines - self.flags
        if not needed:
            return True
        if config.FLAG_COST > 0:
            # At zero actions no new paid flags can be placed.
            return not needed
        return needed.issubset(flag_positions)

    def _collect_coins(self, tiles: Iterable[Pos]) -> int:
        collected = 0
        for pos in tiles:
            if pos in self.coins:
                self.coins.discard(pos)
                self.actions += config.COIN_VALUE
                collected += 1
        return collected

    def _finish_action(self, result: ActionResult) -> None:
        if self.check_win():
            self.status = "win"
            result.win = True
            result.game_over = True
            return
        if self.actions <= 0 and not self.free_reach_win_possible():
            self.status = "lose"
            self.loss_reason = "out_of_actions"
            self.loss_detail = "out_of_actions"
            result.game_over = True
            result.loss_reason = "out_of_actions"
            if not result.message:
                result.message = "Out of actions."

    # ------------------------------------------------------------------
    # Read-only helpers for the UI
    # ------------------------------------------------------------------
    def scanned_count(self, pos: Pos) -> int | None:
        return self.scanned_counts.get(pos)

    def elapsed_banner_value(self) -> int | None:
        return self.scanned_counts.get(self.player)
