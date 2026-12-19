"""Perfect-information route planner.

The planner knows every mine and coin.  It produces a concrete action list
that is replayed through the real ``Board`` rules in tests.  It is bounded by
step and time budgets so generation cannot hang.
"""

from __future__ import annotations

import heapq
import time
from dataclasses import dataclass

import config
from board import Board, Pos, neighbours8


def _offsets(area: config.Area) -> list[tuple[int, int]]:
    out = []
    for dy in range(area.offset_y, area.offset_y + area.height):
        for dx in range(area.offset_x, area.offset_x + area.width):
            if area.exclude_center and dx == 0 and dy == 0:
                continue
            out.append((dx, dy))
    return out


@dataclass
class PlanResult:
    route: list[tuple] | None
    final_actions: int = 0
    reason: str = ""


class Planner:
    def __init__(self, board: Board, max_steps: int | None = None, max_seconds: float | None = None) -> None:
        self.b = board
        self.max_steps = max_steps or config.PLANNER_MAX_STEPS
        self.deadline = time.monotonic() + (max_seconds or config.PLANNER_MAX_SECONDS)
        self.route: list[tuple] = []
        self.reserved: Pos | None = None
        self.flag_offsets = _offsets(config.FLAG_AREA)
        self.flag_offset_set = set(self.flag_offsets)
        self.reveal_offsets = _offsets(config.REVEAL_AREA)

    # ------------------------------------------------------------------
    def plan(self) -> PlanResult:
        b = self.b
        if not b.mines:
            return PlanResult([], b.actions, "no mines")
        self.reserved = self._choose_reserved_mine()
        steps = 0
        while steps < self.max_steps:
            steps += 1
            if time.monotonic() > self.deadline:
                return PlanResult(None, b.actions, "timeout")
            if b.status == "win":
                return PlanResult(self.route, b.actions, "win")
            if b.status == "lose":
                return PlanResult(None, b.actions, b.loss_reason or "lost")

            self._flag_in_range()
            remaining = b.mines - b.flags - ({self.reserved} if self.reserved else set())
            if not remaining:
                if self._finish_reserved():
                    if b.status == "win":
                        return PlanResult(self.route, b.actions, "win")
                    return PlanResult(None, b.actions, "finish failed")
                if not self._farm():
                    return PlanResult(None, b.actions, "cannot fund final flag")
                continue

            if not self._advance(remaining):
                if not self._farm():
                    return PlanResult(None, b.actions, "no affordable route or coin farm")
        return PlanResult(None, b.actions, "step budget")

    # ------------------------------------------------------------------
    def _choose_reserved_mine(self) -> Pos:
        start = self.b.start
        return min(
            self.b.mines,
            key=lambda p: (
                abs(p[0] - start[0]) + abs(p[1] - start[1]),
                p[1],
                p[0],
            ),
        )

    def _in_flag_range(self, pos: Pos) -> bool:
        b = self.b
        return (pos[0] - b.player[0], pos[1] - b.player[1]) in self.flag_offset_set

    def _flag_in_range(self) -> None:
        b = self.b
        for mine in sorted(b.mines - b.flags):
            if mine == self.reserved:
                continue
            if self._in_flag_range(mine):
                r = b.flag_toggle(mine)
                if r.ok:
                    self.route.append(("flag", mine))
                if b.status != "playing":
                    return

    # ------------------------------------------------------------------
    # Movement graph
    # ------------------------------------------------------------------
    def _distance_map(self) -> tuple[dict[Pos, int], dict[Pos, Pos]]:
        b = self.b
        width, height = b.width, b.height
        mines = b.mines
        visited = b.visited
        dist: dict[Pos, int] = {b.player: 0}
        prev: dict[Pos, Pos] = {}
        heap: list[tuple[int, int, int]] = [(0, b.player[1], b.player[0])]
        while heap:
            d, y, x = heapq.heappop(heap)
            if d > dist.get((x, y), 10**9):
                continue
            for dy in (-1, 0, 1):
                ny = y + dy
                if ny < 0 or ny >= height:
                    continue
                for dx in (-1, 0, 1):
                    if dx == 0 and dy == 0:
                        continue
                    nx = x + dx
                    if nx < 0 or nx >= width:
                        continue
                    nxt = (nx, ny)
                    if nxt in mines:
                        continue
                    if dx and dy and ((x + dx, y) in mines or (x, y + dy) in mines):
                        continue
                    nd = d + (0 if nxt in visited else 1)
                    if nd < dist.get(nxt, 10**9):
                        dist[nxt] = nd
                        prev[nxt] = (x, y)
                        heapq.heappush(heap, (nd, ny, nx))
        return dist, prev

    def _reconstruct(self, prev: dict[Pos, Pos], target: Pos) -> list[Pos]:
        path: list[Pos] = []
        cur = target
        while cur != self.b.player:
            path.append(cur)
            cur = prev[cur]
        path.reverse()
        return path

    def _path_affordable(self, path: list[Pos], extra_cost: int = 0) -> bool:
        b = self.b
        a = b.actions
        for step in path:
            cost = 0 if step in b.visited else 1
            if a < cost:
                return False
            a -= cost
            if step in b.coins:
                a += config.COIN_VALUE
            if a <= 0:
                return False
        return a >= extra_cost

    def _walk(self, path: list[Pos]) -> bool:
        b = self.b
        for step in path:
            r = b.move(step)
            if not r.ok:
                return False
            self.route.append(("move", step))
            self._flag_in_range()
            if b.status != "playing":
                return b.status == "win"
        return True

    # ------------------------------------------------------------------
    # Cover non-reserved mines
    # ------------------------------------------------------------------
    def _advance(self, remaining: set[Pos]) -> bool:
        b = self.b
        dist, prev = self._distance_map()

        coverage: dict[Pos, int] = {}
        for mine in remaining:
            for dx, dy in self.flag_offsets:
                post = (mine[0] - dx, mine[1] - dy)
                if not b.in_bounds(post) or post in b.mines:
                    continue
                coverage[post] = coverage.get(post, 0) + 1

        candidates = [
            (count, dist.get(post, 10**9), post)
            for post, count in coverage.items()
            if dist.get(post, 10**9) < 10**9
        ]
        if not candidates:
            return False
        candidates.sort(key=lambda c: (-c[0], c[1], c[2][1], c[2][0]))

        for _cov, _d, post in candidates[:40]:
            path = self._reconstruct(prev, post)
            if not self._path_affordable(path):
                continue
            if not self._walk(path):
                return b.status == "win"
            return True
        return False

    # ------------------------------------------------------------------
    # Final reserved mine
    # ------------------------------------------------------------------
    def _finish_reserved(self) -> bool:
        b = self.b
        if self.reserved is None or self.reserved in b.flags:
            return True
        dist, prev = self._distance_map()
        posts = []
        for dx, dy in self.flag_offsets:
            post = (self.reserved[0] - dx, self.reserved[1] - dy)
            if b.in_bounds(post) and post not in b.mines:
                posts.append(post)
        posts.sort(key=lambda p: (dist.get(p, 10**9), p[1], p[0]))
        for post in posts:
            d = dist.get(post, 10**9)
            if d >= 10**9:
                continue
            path = self._reconstruct(prev, post)
            if not self._path_affordable(path):
                continue
            if b.actions - sum(0 if s in b.visited else 1 for s in path) < b.spare_target:
                continue
            if not self._walk(path):
                return b.status == "win"
            if not self._in_flag_range(self.reserved):
                continue
            r = b.flag_toggle(self.reserved)
            if r.ok:
                self.route.append(("flag", self.reserved))
            return b.status == "win"
        return False

    # ------------------------------------------------------------------
    # Coin farming with REVEAL
    # ------------------------------------------------------------------
    def _reveal_gain(self, center: Pos) -> tuple[int, bool]:
        """Cheap estimate: coins in the initial area.  The real reveal may
        collect more through the cascade, which only helps."""
        b = self.b
        cx, cy = center
        initial = []
        for dx, dy in self.reveal_offsets:
            p = (cx + dx, cy + dy)
            if b.in_bounds(p):
                initial.append(p)
        if not initial:
            return 0, False
        if any(p in b.mines and p not in b.flags for p in initial):
            return 0, False
        if not any(p not in b.revealed and p not in b.flags for p in initial):
            return 0, False
        coins = sum(1 for p in initial if p in b.coins and p not in b.flags)
        return coins, True

    def _farm(self) -> bool:
        b = self.b
        dist, prev = self._distance_map()

        gain, safe = self._reveal_gain(b.player)
        if safe and gain >= 2 and b.actions >= config.REVEAL_COST:
            r = b.reveal()
            if r.ok:
                self.route.append(("reveal",))
                return b.status == "playing"
            return False

        candidates: list[tuple[int, int, int, int]] = []
        for (x, y), d in dist.items():
            if d >= 10**9 or (x, y) == b.player:
                continue
            gain, safe = self._reveal_gain((x, y))
            if safe and gain >= 2:
                candidates.append((-gain, d, y, x))
        candidates.sort()

        best: tuple[int, int, Pos] | None = None
        for _neg_gain, d, y, x in candidates[:80]:
            pos = (x, y)
            path = self._reconstruct(prev, pos)
            if not self._path_affordable(path, config.REVEAL_COST):
                continue
            gain = -_neg_gain
            score = gain - 1 - d
            if best is None or score > best[0] or (score == best[0] and d < best[1]):
                best = (score, d, pos)
                if gain >= 5:
                    break
        if best is None:
            return False
        _score, _d, pos = best
        path = self._reconstruct(prev, pos)
        if not self._walk(path):
            return False
        if b.actions < config.REVEAL_COST:
            return False
        r = b.reveal()
        if not r.ok:
            return False
        self.route.append(("reveal",))
        return b.status == "playing"


def find_route(board: Board) -> PlanResult:
    """Convenience wrapper.  ``board`` is consumed by the simulation."""
    return Planner(board).plan()
