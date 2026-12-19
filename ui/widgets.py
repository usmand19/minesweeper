"""Reusable pygame widgets drawn in the classic style."""

from __future__ import annotations

import math

import pygame

from . import theme


class Button:
    def __init__(self, rect: pygame.Rect, label: str, icon: str | None = None) -> None:
        self.rect = pygame.Rect(rect)
        self.label = label
        self.icon = icon
        self.enabled = True
        self.armed = False
        self.hovered = False
        self.pressed = False

    def hit(self, pos: tuple[int, int]) -> bool:
        return self.rect.collidepoint(pos)

    def draw(self, surface: pygame.Surface, sprites: theme.Sprites) -> None:
        if not self.enabled:
            fill = theme.COLORS["face"]
        elif self.armed or self.pressed:
            fill = theme.COLORS["button_pressed"]
        else:
            fill = theme.COLORS["face"]
        theme.draw_bevel(surface, self.rect, pressed=self.armed or self.pressed, fill=fill)
        if self.hovered and self.enabled and not self.armed:
            pygame.draw.rect(surface, theme.COLORS["bevel_light"], self.rect, 2)

        icon_size = min(self.rect.width - 18, self.rect.height - 30)
        text_colour = theme.COLORS["text"] if self.enabled else theme.COLORS["text_disabled"]
        if self.icon and icon_size > 8:
            img = sprites.get(self.icon, icon_size)
            surface.blit(
                img,
                (self.rect.centerx - icon_size // 2, self.rect.y + 6),
            )
            label = theme.font(14, bold=True).render(self.label, True, text_colour)
            surface.blit(label, (self.rect.centerx - label.get_width() // 2, self.rect.bottom - 22))
        else:
            label = theme.font(16, bold=True).render(self.label, True, text_colour)
            surface.blit(
                label,
                (self.rect.centerx - label.get_width() // 2, self.rect.centery - label.get_height() // 2),
            )


class OptionButton:
    def __init__(self, rect: pygame.Rect, title: str, subtitle: str = "") -> None:
        self.rect = pygame.Rect(rect)
        self.title = title
        self.subtitle = subtitle
        self.selected = False
        self.hovered = False

    def hit(self, pos: tuple[int, int]) -> bool:
        return self.rect.collidepoint(pos)

    def draw(self, surface: pygame.Surface) -> None:
        theme.draw_bevel(surface, self.rect, pressed=self.selected)
        if self.hovered and not self.selected:
            pygame.draw.rect(surface, theme.COLORS["bevel_light"], self.rect, 2)
        title = theme.font(18, bold=True).render(self.title, True, theme.COLORS["text"])
        surface.blit(title, (self.rect.x + 16, self.rect.y + 12))
        if self.subtitle:
            sub = theme.font(13).render(self.subtitle, True, theme.COLORS["text"])
            surface.blit(sub, (self.rect.x + 16, self.rect.y + 38))


def draw_smiley(surface: pygame.Surface, rect: pygame.Rect, state: str, pressed: bool = False) -> None:
    theme.draw_bevel(surface, rect, pressed=pressed)
    cx, cy = rect.center
    r = min(rect.width, rect.height) // 2 - 8
    face = theme.COLORS["smiley_face"]
    ink = theme.COLORS["smiley_ink"]
    pygame.draw.circle(surface, ink, (cx, cy), r + 2)
    pygame.draw.circle(surface, face, (cx, cy), r)
    eye_dx = max(3, r // 3)
    eye_y = cy - r // 4
    eye_r = max(2, r // 7)

    if state == "dead":
        for dx in (-eye_dx, eye_dx):
            pygame.draw.line(surface, ink, (cx + dx - 4, eye_y - 4), (cx + dx + 4, eye_y + 4), 3)
            pygame.draw.line(surface, ink, (cx + dx - 4, eye_y + 4), (cx + dx + 4, eye_y - 4), 3)
        pygame.draw.arc(surface, ink, (cx - r // 2, cy + r // 5, r, r // 2), 0.2, math.pi - 0.2, 3)
    elif state == "cool":
        pygame.draw.rect(surface, ink, (cx - eye_dx - 6, eye_y - 4, 12, 7), border_radius=2)
        pygame.draw.rect(surface, ink, (cx + eye_dx - 6, eye_y - 4, 12, 7), border_radius=2)
        pygame.draw.line(surface, ink, (cx - eye_dx + 6, eye_y - 1), (cx + eye_dx - 6, eye_y - 1), 2)
        pygame.draw.arc(surface, ink, (cx - r // 2, cy + r // 8, r, r // 2), math.pi + 0.3, 2 * math.pi - 0.3, 3)
    elif state == "worried":
        for dx in (-eye_dx, eye_dx):
            pygame.draw.circle(surface, ink, (cx + dx, eye_y), eye_r)
        pygame.draw.circle(surface, ink, (cx, cy + r // 3), max(2, r // 5))
    else:
        for dx in (-eye_dx, eye_dx):
            pygame.draw.circle(surface, ink, (cx + dx, eye_y), eye_r)
        pygame.draw.arc(surface, ink, (cx - r // 2, cy - r // 4, r, r // 2), math.pi + 0.3, 2 * math.pi - 0.3, 3)


def draw_gear(surface: pygame.Surface, rect: pygame.Rect, hovered: bool = False) -> None:
    theme.draw_bevel(surface, rect)
    if hovered:
        pygame.draw.rect(surface, theme.COLORS["bevel_light"], rect, 2)
    cx, cy = rect.center
    r = min(rect.width, rect.height) // 2 - 8
    colour = theme.COLORS["text"]
    teeth = 8
    for i in range(teeth):
        angle = 2 * math.pi * i / teeth
        tx = cx + math.cos(angle) * r
        ty = cy + math.sin(angle) * r
        tooth = pygame.Rect(0, 0, 8, 8)
        tooth.center = (int(tx), int(ty))
        pygame.draw.rect(surface, colour, tooth)
    pygame.draw.circle(surface, colour, (cx, cy), r - 2)
    pygame.draw.circle(surface, theme.COLORS["face"], (cx, cy), max(3, r // 2))
