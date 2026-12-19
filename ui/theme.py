"""Palette, bevels, LEDs, and sprite loading."""

from __future__ import annotations

import os

import pygame

import config


def _rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return tuple(int(value[i : i + 2], 16) for i in (0, 2, 4))


COLORS = {name: _rgb(value) for name, value in config.COLORS.items()}

_font_cache: dict[tuple[int, bool], pygame.font.Font] = {}


def reset_fonts() -> None:
    _font_cache.clear()


def font(size: int, bold: bool = False) -> pygame.font.Font:
    key = (size, bold)
    if key not in _font_cache:
        _font_cache[key] = pygame.font.SysFont("segoeui,arial", size, bold=bold)
    return _font_cache[key]


def draw_bevel(
    surface: pygame.Surface,
    rect: pygame.Rect,
    pressed: bool = False,
    fill: tuple[int, int, int] | None = None,
) -> None:
    fill = fill or COLORS["face"]
    pygame.draw.rect(surface, fill, rect)
    light = COLORS["bevel_shadow"] if pressed else COLORS["bevel_light"]
    dark = COLORS["bevel_light"] if pressed else COLORS["bevel_shadow"]
    t = 3
    pygame.draw.line(surface, light, rect.topleft, rect.topright, t)
    pygame.draw.line(surface, light, rect.topleft, rect.bottomleft, t)
    pygame.draw.line(surface, dark, rect.bottomleft, rect.bottomright, t)
    pygame.draw.line(surface, dark, rect.topright, rect.bottomright, t)
    pygame.draw.rect(surface, COLORS["bevel_outline"], rect, 1)


def draw_flat_tile(surface: pygame.Surface, rect: pygame.Rect, colour: tuple[int, int, int]) -> None:
    pygame.draw.rect(surface, colour, rect)
    pygame.draw.rect(surface, COLORS["revealed_grid"], rect, 1)


# ---------------------------------------------------------------------------
# Seven-segment LEDs
# ---------------------------------------------------------------------------

# Segment order: top, top-right, bottom-right, bottom, bottom-left, top-left, middle
_SEGMENTS = {
    "0": "abcdef",
    "1": "bc",
    "2": "abged",
    "3": "abgcd",
    "4": "fgbc",
    "5": "afgcd",
    "6": "afgedc",
    "7": "abc",
    "8": "abcdefg",
    "9": "abcdfg",
    "-": "g",
    " ": "",
}


def _segment_rects(x: int, y: int, w: int, h: int, t: int) -> dict[str, pygame.Rect]:
    return {
        "a": pygame.Rect(x + t, y, w - 2 * t, t),
        "b": pygame.Rect(x + w - t, y + t, t, h // 2 - t),
        "c": pygame.Rect(x + w - t, y + h // 2, t, h // 2 - t),
        "d": pygame.Rect(x + t, y + h - t, w - 2 * t, t),
        "e": pygame.Rect(x, y + h // 2, t, h // 2 - t),
        "f": pygame.Rect(x, y + t, t, h // 2 - t),
        "g": pygame.Rect(x + t, y + h // 2 - t // 2, w - 2 * t, t),
    }


def led_text(value: int, signed: bool = False, digits: int = 3) -> str:
    limit = 10**digits - 1
    if signed and value < 0:
        return "-" + str(min(abs(value), limit)).zfill(digits)
    return str(min(max(value, 0), limit)).zfill(digits)


def draw_led_panel(
    surface: pygame.Surface,
    rect: pygame.Rect,
    value: int,
    signed: bool = False,
    digits: int = 3,
    left_inset: int = 0,
) -> None:
    pygame.draw.rect(surface, COLORS["led_bg"], rect)
    pygame.draw.rect(surface, COLORS["bevel_shadow"], rect, 2)

    text = led_text(value, signed=signed, digits=digits)

    h = rect.height - 10
    w = max(6, int(h * 0.52))
    gap = max(2, w // 5)
    total = len(text) * w + (len(text) - 1) * gap
    x = rect.x + left_inset + (rect.width - left_inset - total) // 2
    y = rect.centery - h // 2
    t = max(2, h // 9)
    for char in text:
        rects = _segment_rects(x, y, w, h, t)
        for name, seg in rects.items():
            pygame.draw.rect(surface, COLORS["led_ghost"], seg)
        for name in _SEGMENTS.get(char, ""):
            pygame.draw.rect(surface, COLORS["led_red"], rects[name])
        x += w + gap


# ---------------------------------------------------------------------------
# Sprites
# ---------------------------------------------------------------------------

class Sprites:
    def __init__(self, root: str) -> None:
        self.original: dict[str, pygame.Surface] = {}
        folder = os.path.join(root, config.ASSET_DIR)
        for key, name in config.ASSETS.items():
            path = os.path.join(folder, name)
            self.original[key] = pygame.image.load(path).convert_alpha()
        self._scaled: dict[tuple[str, int], pygame.Surface] = {}

    def get(self, key: str, size: int) -> pygame.Surface:
        size = max(1, int(size))
        cache_key = (key, size)
        if cache_key not in self._scaled:
            self._scaled[cache_key] = pygame.transform.scale(self.original[key], (size, size))
        return self._scaled[cache_key]
