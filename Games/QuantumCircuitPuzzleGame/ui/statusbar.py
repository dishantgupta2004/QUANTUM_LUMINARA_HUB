"""Slide-in notification banner shown at the bottom of the window.

Rather than a single always-visible text strip, the status bar renders:

    * A subtle base bar with cheat-sheet controls.
    * Optionally, a notification banner (success / error / hint) that slides
      up from below and fades away after ``TIMINGS.banner_hold`` ms.

Only one banner is shown at a time. Calling :meth:`show` replaces the current
banner (if any) with a fresh one.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, Tuple

import pygame

from .animations import CLOCK, ease_out_cubic
from .theme import (
    ACCENT_CYAN,
    BG_SURFACE,
    CARD_BORDER,
    FEEDBACK_ERROR,
    FEEDBACK_INFO,
    FEEDBACK_SUCCESS,
    FEEDBACK_WARNING,
    RADIUS_LG,
    RGB,
    SPACE_LG,
    SPACE_MD,
    SPACE_SM,
    TEXT_MUTED,
    TEXT_ON_ACCENT,
    TEXT_PRIMARY,
    TIMINGS,
    font_body,
    font_caption,
)
from .widgets import (
    draw_icon_check,
    draw_rounded_rect,
    draw_soft_shadow,
    render_text,
    render_text_centered,
    scale_color,
)


class BannerKind(str, Enum):
    """Semantic classification of a status message."""

    SUCCESS = "success"
    ERROR = "error"
    INFO = "info"
    WARNING = "warning"


_KIND_COLORS: dict[BannerKind, RGB] = {
    BannerKind.SUCCESS: FEEDBACK_SUCCESS,
    BannerKind.ERROR: FEEDBACK_ERROR,
    BannerKind.INFO: FEEDBACK_INFO,
    BannerKind.WARNING: FEEDBACK_WARNING,
}

_KIND_LABELS: dict[BannerKind, str] = {
    BannerKind.SUCCESS: "SUCCESS",
    BannerKind.ERROR: "TRY AGAIN",
    BannerKind.INFO: "HINT",
    BannerKind.WARNING: "NOT ALLOWED",
}


@dataclass
class _Banner:
    kind: BannerKind
    text: str
    started_ms: int


@dataclass
class StatusBar:
    """Bottom notification strip -- always drawn, banners appear on demand."""

    rect: pygame.Rect
    _banner: Optional[_Banner] = field(default=None, init=False, repr=False)

    # ------------------------------------------------------------------ API

    def set_rect(self, rect: pygame.Rect) -> None:
        self.rect = rect

    def show(self, text: str, kind: BannerKind = BannerKind.INFO) -> None:
        self._banner = _Banner(kind=kind, text=text, started_ms=CLOCK.now)

    def clear(self) -> None:
        self._banner = None

    @property
    def active(self) -> bool:
        return self._banner is not None

    # ---------------------------------------------------------------- draw

    def draw(self, surface: pygame.Surface) -> None:
        self._draw_base(surface)
        if self._banner is not None:
            self._draw_banner(surface, self._banner)
            # Auto-dismiss after the full slide/hold/fade duration.
            elapsed = CLOCK.now - self._banner.started_ms
            if elapsed > TIMINGS.banner_slide + TIMINGS.banner_hold + TIMINGS.banner_fade:
                self._banner = None

    # ------------------------------------------------------------ helpers

    def _draw_base(self, surface: pygame.Surface) -> None:
        pygame.draw.rect(surface, BG_SURFACE, self.rect)
        pygame.draw.line(
            surface, CARD_BORDER,
            (self.rect.x, self.rect.y),
            (self.rect.right, self.rect.y), 1,
        )
        # Left: brand mark; Right: controls cheat sheet.
        brand = "QUANTUM CIRCUIT PUZZLE"
        render_text(
            surface, brand, font_caption(), TEXT_MUTED,
            (SPACE_LG, self.rect.y + (self.rect.height - font_caption().get_height()) // 2),
        )
        cheats = "WASD move · X/H/C place · Backspace delete · R reset · Enter submit · Esc quit"
        cheat_surf = font_caption().render(cheats, True, TEXT_MUTED)
        surface.blit(
            cheat_surf,
            (self.rect.right - cheat_surf.get_width() - SPACE_LG,
             self.rect.y + (self.rect.height - cheat_surf.get_height()) // 2),
        )

    def _draw_banner(self, surface: pygame.Surface, banner: _Banner) -> None:
        elapsed = CLOCK.now - banner.started_ms
        # Slide-in: y offset starts below the bar and eases to 0.
        if elapsed < TIMINGS.banner_slide:
            t = elapsed / max(1, TIMINGS.banner_slide)
            slide = int((1 - ease_out_cubic(t)) * 60)
            alpha_norm = ease_out_cubic(t)
        elif elapsed < TIMINGS.banner_slide + TIMINGS.banner_hold:
            slide = 0
            alpha_norm = 1.0
        else:
            fade_dt = elapsed - TIMINGS.banner_slide - TIMINGS.banner_hold
            t = fade_dt / max(1, TIMINGS.banner_fade)
            slide = int(t * -20)   # gently rises as it fades
            alpha_norm = max(0.0, 1.0 - t)

        color = _KIND_COLORS[banner.kind]

        # Banner geometry: centred horizontally, sitting on top of the status
        # bar (with slide offset applied vertically).
        max_w = min(700, self.rect.width - SPACE_LG * 4)
        text_font = font_body()
        # Reserve room for label pill + icon.
        text_max_w = max_w - 220
        text_surf = text_font.render(banner.text, True, TEXT_PRIMARY)
        banner_w = min(max_w, text_surf.get_width() + 220)
        banner_h = 52
        banner_rect = pygame.Rect(
            self.rect.centerx - banner_w // 2,
            self.rect.y - banner_h - 12 + slide,
            banner_w, banner_h,
        )

        alpha = int(alpha_norm * 255)

        # Shadow.
        if alpha > 40:
            draw_soft_shadow(surface, banner_rect, RADIUS_LG,
                             offset=(0, 6), spread=10,
                             alpha=int(alpha_norm * 110))
        # Fill with subtle border in the kind's colour.
        draw_rounded_rect(
            surface, (28, 32, 48), banner_rect, RADIUS_LG,
            border=2, border_color=color, alpha=alpha,
        )

        # Label pill on the left.
        label = _KIND_LABELS[banner.kind]
        label_font = font_caption()
        label_w = label_font.size(label)[0] + 24
        label_rect = pygame.Rect(
            banner_rect.x + SPACE_MD,
            banner_rect.y + (banner_h - 24) // 2,
            label_w, 24,
        )
        draw_rounded_rect(surface, color, label_rect, 12, alpha=alpha)
        render_text_centered(
            surface, label, label_font, TEXT_ON_ACCENT, label_rect.center,
            alpha=alpha,
        )

        # Icon for success (checkmark) -- decorative.
        if banner.kind == BannerKind.SUCCESS:
            icon_center = (label_rect.right + SPACE_LG + 8, banner_rect.centery)
            draw_icon_check(surface, icon_center, 16, TEXT_PRIMARY)
            text_x = icon_center[0] + 14
        else:
            text_x = label_rect.right + SPACE_LG

        # Message text.
        text_surf = text_font.render(banner.text, True, TEXT_PRIMARY)
        text_surf.set_alpha(alpha)
        surface.blit(
            text_surf,
            (text_x, banner_rect.centery - text_surf.get_height() // 2),
        )


__all__ = ["StatusBar", "BannerKind"]
