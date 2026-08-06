"""Animated background layer painted before everything else.

The background has three components:

    * A vertical gradient from :data:`ui.theme.BG_DEEP` to :data:`ui.theme.BG_MID`.
    * A slow radial "aurora" that drifts across the top-third of the screen.
    * The :class:`ui.particles.AmbientParticles` starfield, drawn on top.

None of these are essential to gameplay -- the goal is purely visual polish.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Tuple

import pygame

from .animations import CLOCK
from .particles import AmbientParticles
from .theme import (
    ACCENT_CYAN,
    ACCENT_VIOLET,
    BG_DEEP,
    BG_MID,
    RGB,
)
from .widgets import draw_vertical_gradient, mix


@dataclass
class AnimatedBackground:
    """Full-screen animated backdrop composed of gradient + aurora + stars."""

    size: Tuple[int, int]
    _gradient_cache: pygame.Surface = field(init=False, repr=False)
    _aurora_cache: pygame.Surface = field(init=False, repr=False)
    _stars: AmbientParticles = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._build_cache()

    # ------------------------------------------------------------------ API

    def resize(self, size: Tuple[int, int]) -> None:
        if size == self.size:
            return
        self.size = size
        self._build_cache()

    def update(self, dt_ms: int) -> None:
        self._stars.update(dt_ms)

    def draw(self, surface: pygame.Surface) -> None:
        surface.blit(self._gradient_cache, (0, 0))
        # Aurora drifts horizontally over time.
        drift = int(math.sin(CLOCK.now / 4200.0) * (self.size[0] * 0.15))
        surface.blit(self._aurora_cache, (drift - self.size[0] // 2, -80))
        self._stars.draw(surface)

    # ---------------------------------------------------------- internals

    def _build_cache(self) -> None:
        w, h = self.size
        # -- gradient background ------------------------------------------
        grad = pygame.Surface((w, h))
        # Two-stop vertical gradient: deep at top, mid at bottom, then a
        # gentle fade back at the very bottom for depth.
        draw_vertical_gradient(grad, pygame.Rect(0, 0, w, int(h * 0.7)),
                               BG_DEEP, BG_MID)
        draw_vertical_gradient(
            grad, pygame.Rect(0, int(h * 0.7), w, h - int(h * 0.7)),
            BG_MID, BG_DEEP,
        )
        self._gradient_cache = grad.convert()

        # -- aurora: soft radial glow blob in cyan+violet -----------------
        au_w, au_h = w * 2, 380
        aurora = pygame.Surface((au_w, au_h), pygame.SRCALPHA)
        cx, cy = au_w // 2, au_h // 2
        max_r = min(au_w, au_h) // 2
        steps = 40
        for i in range(steps, 0, -1):
            t = i / steps
            color = mix(ACCENT_CYAN, ACCENT_VIOLET, 0.5 + 0.5 * math.sin(t * 4))
            alpha = int((1 - t) ** 2 * 55)
            r = int(max_r * t)
            layer = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
            pygame.draw.ellipse(
                layer, (color[0], color[1], color[2], alpha),
                pygame.Rect(0, 0, r * 2, int(r * 1.2)),
            )
            aurora.blit(layer, (cx - r, cy - int(r * 0.6)))
        self._aurora_cache = aurora

        self._stars = AmbientParticles(self.size, density=int(w * h / 12000))


__all__ = ["AnimatedBackground"]
