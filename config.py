"""Central configuration for the turn-based Minesweeper game.

Every tunable number and colour lives here.  The board/generator/planner modules
must not import pygame; the UI reads the constants below.
"""

from __future__ import annotations

from dataclasses import dataclass


# ---------------------------------------------------------------------------
# Grid and mines
# ---------------------------------------------------------------------------

# (width, height, mine_count)
GRID_OPTIONS: list[tuple[int, int, int]] = [
    (10, 10, 10),
    (20, 20, 40),
    (40, 40, 160),
]
GRID_SIZES: tuple[int, ...] = tuple(w for w, _h, _m in GRID_OPTIONS)
MINE_COUNTS: dict[int, int] = {w: m for w, _h, m in GRID_OPTIONS}
MINE_PERCENTAGE = 0.10


def start_center(width: int, height: int) -> tuple[int, int]:
    """The player's starting tile.  Floor centre for even-sized grids."""
    return width // 2, height // 2


# ---------------------------------------------------------------------------
# Action economy
# ---------------------------------------------------------------------------

START_ACTIONS = 3

COIN_VALUE = 1
COIN_COLLECT_ON_STEP = True
COIN_COLLECT_ON_REVEAL = True
COIN_COLLECT_ON_MOVE_PATH = False

MOVE_COST = 1
SCAN_COST = 1
REVEAL_COST = 1
FLAG_COST = 0
UNFLAG_COST = 0


@dataclass(frozen=True)
class Area:
    """A rectangular action area relative to the player.

    ``offset_x``/``offset_y`` are added to the player's coordinates.  The
    rectangle spans ``width`` x ``height`` tiles starting at that offset.
    ``exclude_center`` removes the player's own tile from the target set.
    """

    width: int
    height: int
    offset_x: int
    offset_y: int
    exclude_center: bool = True


DEFAULT_AREA = Area(3, 3, -1, -1, True)
MOVE_AREA = DEFAULT_AREA
SCAN_AREA = DEFAULT_AREA
REVEAL_AREA = DEFAULT_AREA
FLAG_AREA = DEFAULT_AREA


# Chebyshev radius for the REVEAL cascade, keyed by grid size.
CASCADE_RADIUS: dict[int, int] = {10: 2, 20: 4, 40: 8}


# ---------------------------------------------------------------------------
# Difficulty
# ---------------------------------------------------------------------------

DIFFICULTIES: tuple[str, ...] = ("easy", "medium", "hard")
SPARE_ACTIONS_PER_MINE: dict[str, int] = {
    "easy": 3,
    "medium": 2,
    "hard": 1,
}

# Original provisional seeds from the requirements.  Calibration starts here and
# raises by 1 percentage point until every validation board passes.
# Keys are (difficulty, grid_size).
CALIBRATION_START: dict[tuple[str, int], float] = {
    ("easy", 10): 0.20,
    ("easy", 20): 0.18,
    ("easy", 40): 0.16,
    ("medium", 10): 0.14,
    ("medium", 20): 0.12,
    ("medium", 40): 0.10,
    ("hard", 10): 0.10,
    ("hard", 20): 0.08,
    ("hard", 40): 0.06,
}

# Settled 1%-step calibrated percentages.  Each value passed the planner,
# fresh-Board replay, and spare-action target on 100 validation boards.
# Keys are (difficulty, grid_size).
COIN_PERCENTAGE: dict[tuple[str, int], float] = {
    ("easy", 10): 0.80,
    ("easy", 20): 0.78,
    ("easy", 40): 0.74,
    ("medium", 10): 0.66,
    ("medium", 20): 0.63,
    ("medium", 40): 0.67,
    ("hard", 10): 0.57,
    ("hard", 20): 0.62,
    ("hard", 40): 0.67,
}

SOLVABILITY_MODE = "omniscient"
NO_GUESS_MODE_AVAILABLE = False


# ---------------------------------------------------------------------------
# Generation and planning limits
# ---------------------------------------------------------------------------

MINE_LAYOUT_ATTEMPTS = 2000
COIN_LAYOUT_ATTEMPTS = 50
CALIBRATION_VALIDATION_BOARDS = 100
PLANNER_MAX_STEPS = 6000
PLANNER_MAX_SECONDS = 8.0


# ---------------------------------------------------------------------------
# UI
# ---------------------------------------------------------------------------

DEFAULT_WINDOW = (1280, 1000)
MIN_WINDOW = (900, 880)
MIN_TILE_SIZE = 12
MAX_TILE_SIZE = 32

HEADER_HEIGHT = 84
BANNER_HEIGHT = 48
TOOLBAR_HEIGHT = 104
EXPLANATION_HEIGHT = 112
MARGIN = 16

TIMER_MAX = 999
ACTIONS_DISPLAY_MAX = 999
MINES_DISPLAY_MAX = 999
MINES_DISPLAY_MIN = -99

BANNER_PULSE_HZ = 0.6

ASSET_DIR = "assets"
ASSETS = {
    "coin": "coin.png",
    "flag": "flag.png",
    "mine": "mine.png",
    "player": "player.png",
    "warning": "warning.png",
}

# Palette: mirrors the requirements document section 5.1.
COLORS = {
    "face": "#C0C0C0",
    "bevel_light": "#FFFFFF",
    "bevel_shadow": "#808080",
    "bevel_outline": "#000000",
    "revealed": "#C0C0C0",
    "blank_revealed": "#DCDCDC",
    "revealed_grid": "#A8A8A8",
    "traversed": "#E5F5E0",
    "led_bg": "#000000",
    "led_red": "#FF0000",
    "led_ghost": "#5A0000",
    "banner_bg": "#180000",
    "banner_glow": "#FF2020",
    "exploded": "#D00000",
    "wrong_flag": "#E00000",
    "move_paid": "#FFD24A",
    "move_free": "#42C85A",
    "selected": "#FFFFFF",
    "text": "#000000",
    "text_disabled": "#707070",
    "smiley_face": "#FFFF00",
    "smiley_ink": "#000000",
    "button_pressed": "#B8B8B8",
}
