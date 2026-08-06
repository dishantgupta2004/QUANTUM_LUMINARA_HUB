"""Rounded card panel with title, icon, subtle shadow and hover state.

Cards compose vertically inside the sidebar. Each card exposes a
:meth:`draw_frame` that paints the shell (shadow + fill + border + title +
optional icon), returning the inner content rect. Subclasses / callers then
draw their own body inside that rect.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Optional, Tuple

import pygame

from .theme import (
    CARD_BG,
    CARD_BG_HOVER,
    CARD_BORDER,
    RADIUS_LG,
    RGB,
    SPACE_LG,
    SPACE_MD,
    SPACE_SM,
    TEXT_MUTED,
    TEXT_SECONDARY,
    font_h3,
    font_label,
)
from .widgets import (
    draw_rounded_rect,
    draw_soft_shadow,
    render_text,
)


# Type: (surface, center_xy, size_px, colour) -> None
IconDrawer = Callable[[pygame.Surface, Tuple[int, int], int, Tuple[int, int, int]], None]


@dataclass
class Card:
    """One themed panel inside the sidebar.

    Attributes
    ----------
    title:
        Small label rendered along the top of the card.
    rect:
        Full outer rectangle occupied by the card.
    icon:
        Optional drawer callable (see :mod:`ui.widgets`) used for the
        title-row icon. If ``None`` no icon is drawn.
    icon_color:
        Colour applied to the icon drawer.
    accent:
        Colour used for the tiny accent bar to the left of the title. Falls
        back to :data:`ui.theme.CARD_BORDER` when omitted.
    """

    title: str
    rect: pygame.Rect
    icon: Optional[IconDrawer] = None
    icon_color: RGB = TEXT_SECONDARY
    accent: Optional[RGB] = None
    padding: int = SPACE_LG
    _hovered: bool = field(default=False, init=False, repr=False)

    # ------------------------------------------------------------------ API

    def set_hover(self, mouse_pos: Tuple[int, int]) -> None:
        self._hovered = self.rect.collidepoint(mouse_pos)

    def draw_frame(self, surface: pygame.Surface) -> pygame.Rect:
        """Paint shadow + fill + title strip; return the inner content rect."""
        draw_soft_shadow(surface, self.rect, RADIUS_LG)
        fill = CARD_BG_HOVER if self._hovered else CARD_BG
        draw_rounded_rect(surface, fill, self.rect, RADIUS_LG,
                          border=1, border_color=CARD_BORDER)

        # Accent bar to the left of the title (only if we have an accent).
        if self.accent is not None:
            bar = pygame.Rect(
                self.rect.x + self.padding,
                self.rect.y + self.padding + 2,
                3,
                18,
            )
            pygame.draw.rect(surface, self.accent, bar, border_radius=2)
            title_x = bar.right + SPACE_SM
        else:
            title_x = self.rect.x + self.padding

        # Title row: icon + label.
        title_y = self.rect.y + self.padding
        if self.icon is not None:
            icon_size = 16
            self.icon(
                surface,
                (title_x + icon_size // 2, title_y + icon_size // 2),
                icon_size, self.icon_color,
            )
            title_x += icon_size + SPACE_SM

        title_font = font_label()
        title_rect = render_text(
            surface, self.title.upper(), title_font, TEXT_MUTED,
            (title_x, title_y),
        )

        # Content area sits below the title strip with a little breathing room.
        content_top = title_rect.bottom + SPACE_MD
        return pygame.Rect(
            self.rect.x + self.padding,
            content_top,
            self.rect.width - self.padding * 2,
            self.rect.bottom - self.padding - content_top,
        )


__all__ = ["Card", "IconDrawer"]
