"""Lightweight tweens and a shared clock for time-driven animations.

The animation system deliberately avoids maintaining a global list of active
tweens. Instead, each visual component owns its own Tween/Pulse instances and
polls them by calling ``.value(now_ms)``. This keeps the render loop cheap
and makes state trivial to reason about (no hidden state elsewhere).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable, Optional

import pygame


# ---------------------------------------------------------------------------
# Easing functions -- input t in [0, 1], output in [0, 1] (or slightly beyond
# for elastic / back easings).
# ---------------------------------------------------------------------------


def ease_linear(t: float) -> float:
    return t


def ease_out_cubic(t: float) -> float:
    return 1.0 - (1.0 - t) ** 3


def ease_in_out_cubic(t: float) -> float:
    if t < 0.5:
        return 4 * t * t * t
    return 1 - (-2 * t + 2) ** 3 / 2


def ease_out_back(t: float, s: float = 1.70158) -> float:
    """Overshoots slightly then settles -- great for pop-in effects."""
    t -= 1
    return t * t * ((s + 1) * t + s) + 1


def ease_out_elastic(t: float) -> float:
    if t == 0 or t == 1:
        return t
    p = 0.3
    return math.pow(2, -10 * t) * math.sin((t - p / 4) * (2 * math.pi) / p) + 1


# ---------------------------------------------------------------------------
# Clock -- one call to update_clock() per frame keeps everything in sync.
# ---------------------------------------------------------------------------


class AnimationClock:
    """Thin wrapper around pygame's tick clock used by all animations."""

    def __init__(self) -> None:
        self._now_ms: int = 0

    def tick(self) -> None:
        self._now_ms = pygame.time.get_ticks()

    @property
    def now(self) -> int:
        return self._now_ms


CLOCK = AnimationClock()


# ---------------------------------------------------------------------------
# Tween -- interpolate between two float values over a fixed duration.
# ---------------------------------------------------------------------------


@dataclass
class Tween:
    """Interpolates ``start`` -> ``end`` over ``duration_ms``.

    Call :meth:`start` (optionally with a delay) to (re)arm the tween.
    Call :meth:`value` on every frame to get the current value.

    Lifecycle for :meth:`value`:
      * before any ``start()`` call  -> returns ``start_value``
      * while running                -> returns eased interpolation
      * after natural completion     -> returns ``end_value`` (sticky)
    """

    start_value: float = 0.0
    end_value: float = 1.0
    duration_ms: int = 300
    easing: Callable[[float], float] = ease_out_cubic
    _t0: int = 0
    _running: bool = False
    _completed: bool = False

    def start(self, at_ms: Optional[int] = None) -> None:
        self._t0 = CLOCK.now if at_ms is None else at_ms
        self._running = True
        self._completed = False

    def value(self) -> float:
        # Sticky-end: once we've finished, keep returning end_value so callers
        # that don't gate on ``.running`` still see the final state.
        if self._completed:
            return self.end_value
        if not self._running:
            return self.start_value
        t = (CLOCK.now - self._t0) / max(1, self.duration_ms)
        if t >= 1.0:
            self._running = False
            self._completed = True
            return self.end_value
        return self.start_value + (self.end_value - self.start_value) * self.easing(max(0.0, t))

    @property
    def done(self) -> bool:
        return self._completed

    @property
    def running(self) -> bool:
        return self._running


# ---------------------------------------------------------------------------
# Pulse -- infinite oscillation used for the cursor and other "breathing" UI.
# ---------------------------------------------------------------------------


@dataclass
class Pulse:
    period_ms: int = 1400
    lo: float = 0.0
    hi: float = 1.0
    phase: float = 0.0  # radians offset

    def value(self) -> float:
        theta = (CLOCK.now / max(1, self.period_ms)) * 2 * math.pi + self.phase
        # Map sin from [-1, 1] to [lo, hi].
        s = (math.sin(theta) + 1) * 0.5
        return self.lo + (self.hi - self.lo) * s


# ---------------------------------------------------------------------------
# Fade helper -- used by the status banner + level transition.
# ---------------------------------------------------------------------------


@dataclass
class Fade:
    """Convenience wrapper: (fade-in) -> (hold) -> (fade-out)."""

    enter_ms: int = 300
    hold_ms: int = 1500
    exit_ms: int = 300
    _t0: int = 0
    _armed: bool = False

    def start(self) -> None:
        self._t0 = CLOCK.now
        self._armed = True

    def alpha(self) -> float:
        """Return the current alpha in [0, 1]; 0 once the fade is done."""
        if not self._armed:
            return 0.0
        dt = CLOCK.now - self._t0
        if dt < self.enter_ms:
            return dt / max(1, self.enter_ms)
        if dt < self.enter_ms + self.hold_ms:
            return 1.0
        exit_dt = dt - self.enter_ms - self.hold_ms
        if exit_dt < self.exit_ms:
            return 1.0 - exit_dt / max(1, self.exit_ms)
        self._armed = False
        return 0.0

    @property
    def active(self) -> bool:
        return self._armed


__all__ = [
    "CLOCK", "AnimationClock",
    "Tween", "Pulse", "Fade",
    "ease_linear", "ease_out_cubic", "ease_in_out_cubic",
    "ease_out_back", "ease_out_elastic",
]
