"""Animated glowing cursor drawn on top of the circuit view."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Tuple

import pygame

from .animations import CLOCK, Pulse, Tween, ease_out_cubic
from .theme import ACCENT_CYAN, CURSOR_COLOR, RGB, TIMINGS
from .widgets import draw_glow, draw_rounded_rect


@dataclass
class CircuitCursor:
    """Cyan halo + rounded outline that highlights the active grid cell.

    The cursor tweens smoothly to its target grid position (so keyboard
    navigation feels fluid rather than teleport-y) and pulses continuously to
    draw the eye.

    :meth:`set_target` should be called whenever the cursor position changes;
    the tweened rectangle is exposed via :meth:`current_rect`.
    """

    color: RGB = CURSOR_COLOR
    tile_size: int = 60
    _target: pygame.Rect = field(default_factory=lambda: pygame.Rect(0, 0, 0, 0))
    _current: pygame.Rect = field(default_factory=lambda: pygame.Rect(0, 0, 0, 0))
    _tween_x: Tween = field(init=False, repr=False)
    _tween_y: Tween = field(init=False, repr=False)
    _pulse: Pulse = field(default_factory=lambda: Pulse(period_ms=TIMINGS.cursor_pulse))

    def __post_init__(self) -> None:
        self._tween_x = Tween(0.0, 0.0, 180, ease_out_cubic)
        self._tween_y = Tween(0.0, 0.0, 180, ease_out_cubic)

    # ------------------------------------------------------------------ API

    def set_target(self, rect: pygame.Rect, snap: bool = False) -> None:
        """Move the cursor toward ``rect``. Use ``snap=True`` for teleport."""
        if snap or (self._current.width == 0 and self._current.height == 0):
            self._current = rect.copy()
            self._target = rect.copy()
            return
        self._target = rect.copy()
        self._tween_x = Tween(self._current.x, rect.x, 180, ease_out_cubic)
        self._tween_y = Tween(self._current.y, rect.y, 180, ease_out_cubic)
        self._tween_x.start()
        self._tween_y.start()
        # Keep the size aligned to the target immediately.
        self._current.width = rect.width
        self._current.height = rect.height

    def current_rect(self) -> pygame.Rect:
        self._current.x = int(self._tween_x.value() if self._tween_x.running else self._target.x)
        self._current.y = int(self._tween_y.value() if self._tween_y.running else self._target.y)
        self._current.width = self._target.width
        self._current.height = self._target.height
        return self._current

    def draw(self, surface: pygame.Surface) -> None:
        """Draw a camera-reticle-style cursor: soft glow + outline + corner
        ticks. No opaque fill -- the gate underneath must remain fully visible.
        """
        rect = self.current_rect()
        if rect.width == 0 or rect.height == 0:
            return

        pulse_value = self._pulse.value()  # 0..1
        radius = max(6, rect.width // 8)

        # Subtle outer glow only -- gentle so gates aren't washed out.
        draw_glow(
            surface, rect, self.color, radius=radius,
            spread=int(6 + pulse_value * 6),
            intensity=0.22 + pulse_value * 0.18,
        )

        # Outline ring -- thin but bright, breathing with the pulse.
        border_alpha = int(200 + pulse_value * 55)
        border_layer = pygame.Surface(rect.size, pygame.SRCALPHA)
        pygame.draw.rect(
            border_layer,
            (self.color[0], self.color[1], self.color[2], border_alpha),
            pygame.Rect(0, 0, rect.width, rect.height),
            width=2, border_radius=radius,
        )
        surface.blit(border_layer, rect.topleft)

        # Corner ticks (camera-focus reticle) for extra readability.
        tick = max(6, rect.width // 8)
        for cx, cy, dx, dy in (
            (rect.left, rect.top, +1, +1),
            (rect.right - 1, rect.top, -1, +1),
            (rect.left, rect.bottom - 1, +1, -1),
            (rect.right - 1, rect.bottom - 1, -1, -1),
        ):
            pygame.draw.line(
                surface, self.color,
                (cx, cy), (cx + dx * tick, cy), 3,
            )
            pygame.draw.line(
                surface, self.color,
                (cx, cy), (cx, cy + dy * tick), 3,
            )


__all__ = ["CircuitCursor"]
