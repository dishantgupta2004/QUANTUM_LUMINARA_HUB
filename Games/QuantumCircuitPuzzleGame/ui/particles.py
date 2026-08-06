"""Confetti + ambient particle systems.

Two systems are provided:

    * :class:`ConfettiSystem` -- short-lived, colourful, gravity-affected
      particles emitted from a point. Used on level-complete popups.
    * :class:`AmbientParticles` -- slow, twinkling background dots that
      drift across the screen forever. Used as a subtle animated backdrop.

Both are self-contained: the game loop calls ``update()`` once per frame and
``draw(surface)`` inside the render pass.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

import pygame

from .animations import CLOCK
from .theme import (
    ACCENT_AMBER,
    ACCENT_CYAN,
    ACCENT_PINK,
    ACCENT_VIOLET,
    FEEDBACK_SUCCESS,
    RGB,
)

_CONFETTI_COLORS = [ACCENT_CYAN, ACCENT_VIOLET, ACCENT_PINK, ACCENT_AMBER, FEEDBACK_SUCCESS]


@dataclass
class _Particle:
    x: float
    y: float
    vx: float
    vy: float
    life_ms: int
    start_ms: int
    color: RGB
    size: float
    spin: float
    angle: float = 0.0

    def alive(self, now_ms: int) -> bool:
        return (now_ms - self.start_ms) < self.life_ms


class ConfettiSystem:
    """Confetti burst emitter.

    Call :meth:`burst` to spawn N particles from a screen coordinate; then
    :meth:`update` / :meth:`draw` each frame.
    """

    def __init__(self) -> None:
        self._particles: List[_Particle] = []

    def burst(self, origin: Tuple[int, int], count: int = 80,
              speed_range: Tuple[float, float] = (200.0, 520.0),
              life_range_ms: Tuple[int, int] = (900, 1800)) -> None:
        for _ in range(count):
            angle = random.uniform(-math.pi, 0)  # upward hemisphere
            speed = random.uniform(*speed_range)
            self._particles.append(_Particle(
                x=float(origin[0]),
                y=float(origin[1]),
                vx=math.cos(angle) * speed,
                vy=math.sin(angle) * speed,
                life_ms=random.randint(*life_range_ms),
                start_ms=CLOCK.now,
                color=random.choice(_CONFETTI_COLORS),
                size=random.uniform(3.0, 6.5),
                spin=random.uniform(-6.0, 6.0),
            ))

    def update(self, dt_ms: int) -> None:
        dt = dt_ms / 1000.0
        gravity = 780.0
        drag = 0.995
        for p in self._particles:
            p.vy += gravity * dt
            p.vx *= drag
            p.vy *= drag
            p.x += p.vx * dt
            p.y += p.vy * dt
            p.angle += p.spin * dt
        now = CLOCK.now
        self._particles = [p for p in self._particles if p.alive(now)]

    def draw(self, surface: pygame.Surface) -> None:
        now = CLOCK.now
        for p in self._particles:
            age = (now - p.start_ms) / max(1, p.life_ms)
            alpha = max(0, int(255 * (1 - age)))
            size = int(p.size * (1 + math.sin(p.angle) * 0.4))
            size = max(1, size)
            layer = pygame.Surface((size * 2, size * 2), pygame.SRCALPHA)
            pygame.draw.rect(
                layer,
                (p.color[0], p.color[1], p.color[2], alpha),
                pygame.Rect(0, 0, size * 2, size), border_radius=1,
            )
            surface.blit(layer, (int(p.x - size), int(p.y - size)))

    @property
    def active(self) -> bool:
        return bool(self._particles)


@dataclass
class _Star:
    x: float
    y: float
    vx: float
    vy: float
    base_alpha: int
    twinkle_phase: float
    size: float


class AmbientParticles:
    """Slow-moving background stars for a "living" backdrop.

    Regenerates its particle field whenever :meth:`configure` is called with a
    new screen size (typically after a window resize).
    """

    def __init__(self, screen_size: Tuple[int, int], density: int = 90) -> None:
        self._stars: List[_Star] = []
        self._size = screen_size
        self._density = density
        self.configure(screen_size, density)

    def configure(self, screen_size: Tuple[int, int], density: Optional[int] = None) -> None:
        self._size = screen_size
        if density is not None:
            self._density = density
        self._stars = []
        w, h = screen_size
        for _ in range(self._density):
            self._stars.append(_Star(
                x=random.uniform(0, w),
                y=random.uniform(0, h),
                vx=random.uniform(-6, 6),
                vy=random.uniform(-3, 3),
                base_alpha=random.randint(40, 140),
                twinkle_phase=random.uniform(0, math.tau),
                size=random.uniform(1.0, 2.4),
            ))

    def update(self, dt_ms: int) -> None:
        dt = dt_ms / 1000.0
        w, h = self._size
        for s in self._stars:
            s.x += s.vx * dt
            s.y += s.vy * dt
            if s.x < -5: s.x = w + 5
            if s.x > w + 5: s.x = -5
            if s.y < -5: s.y = h + 5
            if s.y > h + 5: s.y = -5

    def draw(self, surface: pygame.Surface) -> None:
        now = CLOCK.now / 1000.0
        for s in self._stars:
            twinkle = 0.6 + 0.4 * math.sin(now * 1.5 + s.twinkle_phase)
            alpha = int(s.base_alpha * twinkle)
            size = max(1, int(s.size))
            if size == 1:
                surface.set_at((int(s.x), int(s.y)),
                               (ACCENT_CYAN[0], ACCENT_CYAN[1], ACCENT_CYAN[2]))
            else:
                layer = pygame.Surface((size * 2, size * 2), pygame.SRCALPHA)
                pygame.draw.circle(
                    layer,
                    (ACCENT_CYAN[0], ACCENT_CYAN[1], ACCENT_CYAN[2], alpha),
                    (size, size), size,
                )
                surface.blit(layer, (int(s.x - size), int(s.y - size)))


__all__ = ["ConfettiSystem", "AmbientParticles"]
