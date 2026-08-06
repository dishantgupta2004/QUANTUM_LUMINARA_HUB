"""Modal-style celebratory popups.

Two popup flavours are provided:

    * :class:`LevelCompletePopup` -- shown immediately after a correct
      submission. Displays "Level Complete!", three star icons that animate
      in one at a time, and an "+XP" pill.
    * :class:`GameCompletePopup` -- shown after the last level is cleared.

Both slide/scale in with an ease-out-back curve, then hold, then slide out.
While a popup is active it darkens the background with a translucent veil so
the player's attention lands on the celebration.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

import pygame

from .animations import CLOCK, Tween, ease_out_back, ease_out_cubic, ease_out_elastic
from .theme import (
    ACCENT_AMBER,
    ACCENT_CYAN,
    ACCENT_VIOLET,
    BG_DEEP,
    CARD_BG,
    CARD_BORDER,
    CARD_BORDER_STRONG,
    FEEDBACK_SUCCESS,
    RADIUS_LG,
    RGB,
    SPACE_LG,
    SPACE_MD,
    SPACE_SM,
    SPACE_XL,
    TEXT_MUTED,
    TEXT_ON_ACCENT,
    TEXT_PRIMARY,
    TIMINGS,
    font_body,
    font_caption,
    font_display,
    font_h1,
    font_h2,
    font_h3,
    font_title,
)
from .widgets import (
    draw_glow,
    draw_icon_star,
    draw_rounded_rect,
    draw_soft_shadow,
    render_text_centered,
)


@dataclass
class LevelCompletePopup:
    """Celebratory popup shown when a level is solved.

    Call :meth:`show` with the completed level's info and a callback that will
    fire once the popup finishes its exit animation (typically "advance to the
    next level").
    """

    _active: bool = False
    _started_ms: int = 0
    _level_number: int = 0
    _level_name: str = ""
    _xp: int = 100
    _star_count: int = 3
    _on_dismiss: Optional[callable] = None
    _dismissed_fired: bool = False

    total_duration_ms: int = field(init=False)

    def __post_init__(self) -> None:
        self.total_duration_ms = TIMINGS.popup_enter + TIMINGS.popup_hold + TIMINGS.popup_exit

    # ------------------------------------------------------------------ API

    def show(
        self, level_number: int, level_name: str, xp: int = 100,
        star_count: int = 3, on_dismiss: Optional[callable] = None,
    ) -> None:
        self._active = True
        self._started_ms = CLOCK.now
        self._level_number = level_number
        self._level_name = level_name
        self._xp = xp
        self._star_count = star_count
        self._on_dismiss = on_dismiss
        self._dismissed_fired = False

    @property
    def active(self) -> bool:
        return self._active

    # ---------------------------------------------------------------- draw

    def draw(self, surface: pygame.Surface, window_rect: pygame.Rect) -> None:
        if not self._active:
            return
        elapsed = CLOCK.now - self._started_ms
        if elapsed >= self.total_duration_ms:
            self._active = False
            if not self._dismissed_fired and self._on_dismiss is not None:
                self._dismissed_fired = True
                self._on_dismiss()
            return

        # Compute a single normalised "openness" value: 0 -> hidden, 1 -> full.
        if elapsed < TIMINGS.popup_enter:
            openness = ease_out_back(elapsed / max(1, TIMINGS.popup_enter))
        elif elapsed < TIMINGS.popup_enter + TIMINGS.popup_hold:
            openness = 1.0
        else:
            exit_dt = elapsed - TIMINGS.popup_enter - TIMINGS.popup_hold
            openness = 1.0 - ease_out_cubic(exit_dt / max(1, TIMINGS.popup_exit))

        openness = max(0.0, min(1.0, openness))

        # Veil the whole window.
        veil = pygame.Surface(window_rect.size, pygame.SRCALPHA)
        veil.fill((0, 0, 0, int(openness * 140)))
        surface.blit(veil, window_rect.topleft)

        # Popup card geometry.
        card_w = min(560, int(window_rect.width * 0.6))
        card_h = 340
        cx, cy = window_rect.center
        card_rect = pygame.Rect(cx - card_w // 2, cy - card_h // 2, card_w, card_h)
        # Scale in from 70% -> 100% based on openness.
        scale = 0.7 + 0.3 * openness
        scaled_w = int(card_w * scale)
        scaled_h = int(card_h * scale)
        card_rect = pygame.Rect(cx - scaled_w // 2, cy - scaled_h // 2,
                                scaled_w, scaled_h)

        draw_soft_shadow(surface, card_rect, RADIUS_LG, offset=(0, 14),
                         spread=28, alpha=int(openness * 160))
        draw_glow(surface, card_rect, ACCENT_AMBER, RADIUS_LG,
                  spread=int(20 * openness), intensity=0.5 * openness)
        draw_rounded_rect(surface, CARD_BG, card_rect, RADIUS_LG,
                          border=2, border_color=CARD_BORDER_STRONG,
                          alpha=int(openness * 255))

        # ---------- text stack -----------------------------------------
        # Small caption.
        render_text_centered(
            surface, f"LEVEL {self._level_number} COMPLETE",
            font_caption(), FEEDBACK_SUCCESS,
            (card_rect.centerx, card_rect.y + 40),
            alpha=int(openness * 255),
        )
        # Big headline.
        render_text_centered(
            surface, "Nicely done!",
            font_title(), TEXT_PRIMARY,
            (card_rect.centerx, card_rect.y + 76),
            alpha=int(openness * 255),
        )
        # Level name subtitle.
        render_text_centered(
            surface, self._level_name,
            font_h2(), TEXT_MUTED,
            (card_rect.centerx, card_rect.y + 116),
            alpha=int(openness * 255),
        )

        # Stars.
        star_y = card_rect.y + 176
        star_r = 26
        gap = 68
        total_w = self._star_count * gap
        start_x = card_rect.centerx - total_w // 2 + gap // 2
        stagger_ms = 140
        for i in range(self._star_count):
            # Each star has its own entrance animation, staggered by index.
            offset = TIMINGS.popup_enter // 2 + i * stagger_ms
            t = (elapsed - offset) / max(1, 400)
            if t <= 0:
                continue
            t = max(0.0, min(1.0, t))
            local_scale = ease_out_elastic(t)
            star_size = int(star_r * local_scale)
            star_center = (start_x + i * gap, star_y)
            draw_glow(surface,
                      pygame.Rect(star_center[0] - star_size, star_center[1] - star_size,
                                  star_size * 2, star_size * 2),
                      ACCENT_AMBER, radius=star_size, spread=10, intensity=0.4)
            draw_icon_star(surface, star_center, star_size, ACCENT_AMBER)

        # XP pill.
        xp_pill_w = 160
        xp_pill_h = 40
        xp_rect = pygame.Rect(
            card_rect.centerx - xp_pill_w // 2,
            card_rect.bottom - xp_pill_h - 26,
            xp_pill_w, xp_pill_h,
        )
        draw_rounded_rect(surface, ACCENT_CYAN, xp_rect, xp_pill_h // 2,
                          alpha=int(openness * 255))
        render_text_centered(
            surface, f"+{self._xp} XP",
            font_h3(), TEXT_ON_ACCENT, xp_rect.center,
            alpha=int(openness * 255),
        )


@dataclass
class GameCompletePopup:
    """Shown when the last level is cleared. Very similar to LevelCompletePopup
    but with a longer copy line and no per-level number.
    """

    _active: bool = False
    _started_ms: int = 0

    def show(self) -> None:
        self._active = True
        self._started_ms = CLOCK.now

    @property
    def active(self) -> bool:
        return self._active

    def draw(self, surface: pygame.Surface, window_rect: pygame.Rect) -> None:
        if not self._active:
            return
        elapsed = CLOCK.now - self._started_ms
        openness = min(1.0, ease_out_back(elapsed / max(1, TIMINGS.popup_enter)))

        veil = pygame.Surface(window_rect.size, pygame.SRCALPHA)
        veil.fill((0, 0, 0, int(openness * 180)))
        surface.blit(veil, window_rect.topleft)

        card_w = min(620, int(window_rect.width * 0.6))
        card_h = 260
        cx, cy = window_rect.center
        rect = pygame.Rect(cx - card_w // 2, cy - card_h // 2, card_w, card_h)
        draw_soft_shadow(surface, rect, RADIUS_LG, offset=(0, 14),
                         spread=28, alpha=int(openness * 160))
        draw_glow(surface, rect, ACCENT_CYAN, RADIUS_LG,
                  spread=int(24 * openness), intensity=0.55 * openness)
        draw_rounded_rect(surface, CARD_BG, rect, RADIUS_LG,
                          border=2, border_color=CARD_BORDER_STRONG,
                          alpha=int(openness * 255))

        render_text_centered(surface, "ALL LEVELS CLEARED",
                             font_caption(), FEEDBACK_SUCCESS,
                             (rect.centerx, rect.y + 42),
                             alpha=int(openness * 255))
        render_text_centered(surface, "You're a Quantum Engineer!",
                             font_title(), TEXT_PRIMARY,
                             (rect.centerx, rect.y + 90),
                             alpha=int(openness * 255))
        render_text_centered(
            surface,
            "Bell, GHZ, and phase kickback -- all mastered. Press Esc to quit.",
            font_body(), TEXT_MUTED,
            (rect.centerx, rect.y + 150),
            alpha=int(openness * 255),
        )


__all__ = ["LevelCompletePopup", "GameCompletePopup"]
