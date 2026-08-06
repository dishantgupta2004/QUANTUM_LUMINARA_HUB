"""Animated push-button widget.

Tracks its own hover / press state via mouse events and interpolates a "lift"
value that drives shadow depth + colour brightness + glow intensity. Also
renders a keyboard-shortcut hint in the bottom-right corner.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Optional, Tuple

import pygame

from .animations import CLOCK, Tween, ease_out_cubic
from .theme import (
    ACCENT_CYAN,
    ACCENT_VIOLET,
    RADIUS_LG,
    RGB,
    SPACE_MD,
    SPACE_SM,
    TEXT_MUTED,
    TEXT_ON_ACCENT,
    TIMINGS,
    font_caption,
    font_h2,
)
from .widgets import (
    draw_glow,
    draw_rounded_rect,
    draw_soft_shadow,
    mix,
    render_text,
    render_text_centered,
    scale_color,
)


@dataclass
class Button:
    """A rounded, colour-accented button with hover, press and glow animation.

    Parameters
    ----------
    rect:
        Bounding rectangle. Update by calling :meth:`set_rect` when the layout
        changes (e.g. on window resize).
    label:
        Text painted in the centre of the button.
    on_click:
        Optional zero-arg callable invoked when the button is released while
        the mouse is still inside the rect.
    shortcut:
        Optional shortcut hint drawn in the bottom-right corner (e.g. "Enter").
    color:
        Primary tint. The button lightens/darkens this base colour based on
        interaction state.
    """

    rect: pygame.Rect
    label: str
    on_click: Optional[Callable[[], None]] = None
    shortcut: Optional[str] = None
    color: RGB = ACCENT_CYAN
    secondary_color: RGB = ACCENT_VIOLET

    _hover: bool = field(default=False, init=False, repr=False)
    _pressed: bool = field(default=False, init=False, repr=False)
    _lift: Tween = field(init=False, repr=False)
    _last_click_ms: int = field(default=0, init=False, repr=False)

    def __post_init__(self) -> None:
        self._lift = Tween(0.0, 0.0, TIMINGS.hover, ease_out_cubic)

    # -------------------------------------------------------------- layout

    def set_rect(self, rect: pygame.Rect) -> None:
        self.rect = rect

    # -------------------------------------------------------------- events

    def handle_mouse_motion(self, pos: Tuple[int, int]) -> None:
        was_hovering = self._hover
        self._hover = self.rect.collidepoint(pos)
        if self._hover != was_hovering:
            target = 1.0 if self._hover else 0.0
            self._lift = Tween(self._lift.value(), target, TIMINGS.hover, ease_out_cubic)
            self._lift.start()

    def handle_mouse_down(self, pos: Tuple[int, int]) -> bool:
        if self.rect.collidepoint(pos):
            self._pressed = True
            self._lift = Tween(self._lift.value(), 0.35, TIMINGS.press, ease_out_cubic)
            self._lift.start()
            return True
        return False

    def handle_mouse_up(self, pos: Tuple[int, int]) -> bool:
        was_pressed = self._pressed
        self._pressed = False
        target = 1.0 if self.rect.collidepoint(pos) else 0.0
        self._lift = Tween(self._lift.value(), target, TIMINGS.hover, ease_out_cubic)
        self._lift.start()

        if was_pressed and self.rect.collidepoint(pos):
            self._last_click_ms = CLOCK.now
            if self.on_click is not None:
                self.on_click()
            return True
        return False

    def flash(self) -> None:
        """Trigger a visual pulse (used when Enter fires the button)."""
        self._last_click_ms = CLOCK.now

    # --------------------------------------------------------------- draw

    def draw(self, surface: pygame.Surface) -> None:
        lift = self._lift.value()

        # Shadow depth scales with lift.
        shadow_offset = (0, int(6 + lift * 6))
        shadow_alpha = int(90 + lift * 40)
        draw_soft_shadow(
            surface, self.rect, RADIUS_LG,
            offset=shadow_offset, spread=int(14 + lift * 6), alpha=shadow_alpha,
        )

        # Hover glow behind the button.
        if lift > 0.05:
            draw_glow(
                surface, self.rect, self.color, RADIUS_LG,
                spread=int(10 + lift * 12), intensity=0.35 + lift * 0.35,
            )

        # Base fill with a subtle two-colour interpolation.
        base_color = mix(self.color, self.secondary_color, 0.15 + lift * 0.35)
        if self._pressed:
            base_color = scale_color(base_color, 0.85)
        draw_rounded_rect(surface, base_color, self.rect, RADIUS_LG)

        # Highlight strip along the top edge (fake specular).
        highlight = pygame.Rect(
            self.rect.x + 6, self.rect.y + 4, self.rect.width - 12, 4,
        )
        draw_rounded_rect(surface, scale_color(base_color, 1.25), highlight,
                          RADIUS_LG // 2, alpha=180)

        # Click pulse -- expanding ring during the first 300ms after a click.
        since_click = CLOCK.now - self._last_click_ms
        if 0 < since_click < 320:
            t = since_click / 320
            ring_expand = int(2 + t * 12)
            ring_alpha = int(180 * (1 - t))
            ring_rect = self.rect.inflate(ring_expand * 2, ring_expand * 2)
            layer = pygame.Surface(ring_rect.size, pygame.SRCALPHA)
            pygame.draw.rect(
                layer, (self.color[0], self.color[1], self.color[2], ring_alpha),
                pygame.Rect(0, 0, ring_rect.width, ring_rect.height),
                width=2, border_radius=RADIUS_LG + ring_expand,
            )
            surface.blit(layer, ring_rect.topleft)

        # Label + shortcut.
        render_text_centered(
            surface, self.label, font_h2(), TEXT_ON_ACCENT, self.rect.center,
        )
        if self.shortcut:
            hint = f"[{self.shortcut}]"
            render_text(
                surface, hint, font_caption(),
                (TEXT_ON_ACCENT[0], TEXT_ON_ACCENT[1], TEXT_ON_ACCENT[2]),
                (self.rect.right - SPACE_MD - font_caption().size(hint)[0],
                 self.rect.bottom - SPACE_SM - font_caption().get_height()),
                alpha=200,
            )


__all__ = ["Button"]
