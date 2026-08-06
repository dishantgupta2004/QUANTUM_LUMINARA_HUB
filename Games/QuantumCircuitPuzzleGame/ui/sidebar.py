"""Right-hand sidebar composed of themed cards.

Layout, top to bottom:

    * Level header (large number + name + progress dots)
    * Objective card
    * Target state card (monospace, tinted)
    * Allowed gates card (colourful chips)
    * Lesson card ("why it matters")
    * (Submit button rendered on top of the sidebar by main.py)

The sidebar itself doesn't own the Submit button -- that lives in main.py so
the same button can be triggered by the Enter key.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Tuple

import pygame

from .gate_chips import GateChipRow
from .panel import Card
from .theme import (
    ACCENT_CYAN,
    ACCENT_PINK,
    ACCENT_VIOLET,
    BG_MID,
    BG_SURFACE,
    CARD_BG,
    CARD_BORDER,
    RADIUS_LG,
    RADIUS_MD,
    RGB,
    SPACE_LG,
    SPACE_MD,
    SPACE_SM,
    SPACE_XL,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    font_body,
    font_caption,
    font_display,
    font_h1,
    font_h3,
    font_label,
    font_mono,
    font_title,
)
from .widgets import (
    draw_glow,
    draw_icon_gates,
    draw_icon_lightbulb,
    draw_icon_state,
    draw_icon_target,
    draw_rounded_rect,
    draw_soft_shadow,
    draw_vertical_gradient,
    render_text,
    render_text_centered,
    wrap_text,
)


@dataclass
class Sidebar:
    """Container that draws the right-hand information panel."""

    rect: pygame.Rect
    padding: int = SPACE_LG
    _chips: GateChipRow = field(default_factory=GateChipRow, init=False)
    _tooltip: Optional[str] = field(default=None, init=False, repr=False)
    _level = None
    _total_levels: int = 0
    _current_index: int = 0

    # ------------------------------------------------------------------ API

    def set_rect(self, rect: pygame.Rect, submit_button_rect: pygame.Rect) -> None:
        self.rect = rect
        self._submit_reserve = submit_button_rect

    def set_level(self, level, current_index: int, total_levels: int) -> None:
        self._level = level
        self._current_index = current_index
        self._total_levels = total_levels
        # Rebuild gate chips against a temp area; they'll be repositioned
        # during draw() when we know the "allowed gates" card's inner rect.
        self._chips.set_gates(level.allowed_gates, pygame.Rect(0, 0, 0, 0))

    def handle_mouse_motion(self, pos: Tuple[int, int]) -> Optional[str]:
        self._tooltip = self._chips.handle_mouse_motion(pos)
        return self._tooltip

    def tooltip(self) -> Optional[str]:
        return self._tooltip

    # ---------------------------------------------------------------- draw

    def draw(self, surface: pygame.Surface, submit_button_rect: pygame.Rect) -> None:
        if self._level is None:
            return

        # Base fill with a soft vertical gradient.
        pygame.draw.rect(surface, BG_SURFACE, self.rect)
        draw_vertical_gradient(
            surface,
            pygame.Rect(self.rect.x, self.rect.y, self.rect.width, 220),
            BG_SURFACE, BG_MID,
        )
        # Left edge divider (thin cyan seam).
        pygame.draw.line(
            surface, CARD_BORDER,
            (self.rect.x, self.rect.y),
            (self.rect.x, self.rect.bottom), 1,
        )

        pad = self.padding
        content_left = self.rect.x + pad
        content_right = self.rect.right - pad
        content_width = content_right - content_left
        y = self.rect.y + pad

        # ---------------- Level header ----------------------------------
        y = self._draw_header(surface, content_left, content_width, y)

        # Cards -- height-adaptive.  We compute each card's height from its
        # content, then draw.
        cards_bottom = submit_button_rect.top - SPACE_LG

        y = self._draw_objective_card(surface, content_left, content_width, y)
        y = self._draw_target_state_card(surface, content_left, content_width, y)
        y = self._draw_gates_card(surface, content_left, content_width, y)
        if self._level.lesson and y + 90 <= cards_bottom:
            y = self._draw_lesson_card(surface, content_left, content_width,
                                       y, cards_bottom)

        # Tooltip (from gate chip hover) rendered as a floating pill above
        # the submit button.
        if self._tooltip:
            self._draw_tooltip(surface, submit_button_rect)

    # ---------------------------------------------------------- header

    def _draw_header(
        self, surface: pygame.Surface, x: int, width: int, y: int,
    ) -> int:
        # "LEVEL 3 / 5" small caption.
        caption = f"LEVEL {self._level.number}  /  {self._total_levels}"
        render_text(
            surface, caption, font_label(), ACCENT_CYAN, (x, y),
        )
        y += font_label().get_height() + 2

        # Big level name.
        name_surf = font_title().render(self._level.name, True, TEXT_PRIMARY)
        surface.blit(name_surf, (x, y))
        y += name_surf.get_height() + SPACE_SM

        # Progress dots -- one per level.  Filled for completed, ringed for
        # current, dim for future.
        dot_r = 4
        gap = 8
        for i in range(self._total_levels):
            cx = x + dot_r + i * (dot_r * 2 + gap)
            if i < self._current_index:
                pygame.draw.circle(surface, ACCENT_CYAN, (cx, y + dot_r), dot_r)
            elif i == self._current_index:
                pygame.draw.circle(surface, ACCENT_CYAN, (cx, y + dot_r), dot_r, 2)
            else:
                pygame.draw.circle(surface, CARD_BORDER, (cx, y + dot_r), dot_r, 1)
        y += dot_r * 2 + SPACE_LG

        return y

    # ---------------------------------------------------------- cards

    def _draw_card_with_body(
        self,
        surface: pygame.Surface,
        x: int, width: int, y: int,
        title: str,
        icon,
        icon_color: RGB,
        accent: RGB,
        body_lines: List[str],
        body_font: pygame.font.Font,
        body_color: RGB = TEXT_PRIMARY,
        line_gap: int = 4,
        min_body_height: int = 0,
    ) -> int:
        line_h = body_font.get_height()
        body_h = max(min_body_height,
                     max(len(body_lines), 1) * line_h + (len(body_lines) - 1) * line_gap)
        card_h = SPACE_LG + 20 + SPACE_MD + body_h + SPACE_LG
        rect = pygame.Rect(x, y, width, card_h)
        card = Card(title=title, rect=rect, icon=icon, icon_color=icon_color,
                    accent=accent, padding=SPACE_LG)
        content = card.draw_frame(surface)
        cy = content.y
        for line in body_lines:
            render_text(surface, line, body_font, body_color, (content.x, cy))
            cy += line_h + line_gap
        return rect.bottom + SPACE_MD

    def _draw_objective_card(self, surface, x, width, y) -> int:
        lines = wrap_text(self._level.description, font_body(), width - SPACE_LG * 2)
        return self._draw_card_with_body(
            surface, x, width, y,
            title="Objective",
            icon=draw_icon_target,
            icon_color=ACCENT_CYAN,
            accent=ACCENT_CYAN,
            body_lines=lines,
            body_font=font_body(),
            body_color=TEXT_PRIMARY,
        )

    def _draw_target_state_card(self, surface, x, width, y) -> int:
        display = self._level.goal_display or "-"
        # Monospaced so bra-ket notation aligns.
        mono = font_mono(18, bold=True)
        lines = wrap_text(display, mono, width - SPACE_LG * 2)
        return self._draw_card_with_body(
            surface, x, width, y,
            title="Target State",
            icon=draw_icon_state,
            icon_color=ACCENT_VIOLET,
            accent=ACCENT_VIOLET,
            body_lines=lines or [display],
            body_font=mono,
            body_color=ACCENT_VIOLET,
        )

    def _draw_gates_card(self, surface, x, width, y) -> int:
        # We need to reserve enough vertical space for chip rows.  Because
        # chips are 56px + 10px gap, and up to 4 fit per row at 340px width,
        # compute number of rows based on chip count and card width.
        chip_size = 56
        chip_gap = 10
        cols_per_row = max(1, (width - SPACE_LG * 2 + chip_gap) // (chip_size + chip_gap))
        rows = (len(self._level.allowed_gates) + cols_per_row - 1) // cols_per_row
        body_h = rows * chip_size + max(0, rows - 1) * chip_gap

        # Draw the card frame first.
        card_h = SPACE_LG + 20 + SPACE_MD + body_h + SPACE_LG
        rect = pygame.Rect(x, y, width, card_h)
        card = Card(title="Allowed Gates", rect=rect, icon=draw_icon_gates,
                    icon_color=ACCENT_PINK, accent=ACCENT_PINK, padding=SPACE_LG)
        content = card.draw_frame(surface)

        # Reposition chips inside the content area, then draw.
        self._chips.set_gates(self._level.allowed_gates, content)
        self._chips.draw(surface)

        return rect.bottom + SPACE_MD

    def _draw_lesson_card(self, surface, x, width, y, cards_bottom) -> int:
        max_h = cards_bottom - y
        font = font_body()
        lines = wrap_text(self._level.lesson, font, width - SPACE_LG * 2)
        # Truncate lines that don't fit.
        line_h = font.get_height()
        max_lines = max(1, (max_h - (SPACE_LG + 20 + SPACE_MD + SPACE_LG)) // (line_h + 4))
        if len(lines) > max_lines:
            lines = lines[: max_lines - 1] + [lines[max_lines - 1] + " ..."]
        return self._draw_card_with_body(
            surface, x, width, y,
            title="Why it matters",
            icon=draw_icon_lightbulb,
            icon_color=ACCENT_PINK,
            accent=ACCENT_PINK,
            body_lines=lines,
            body_font=font,
            body_color=TEXT_SECONDARY,
        )

    # ---------------------------------------------------------- tooltip

    def _draw_tooltip(self, surface: pygame.Surface, submit_rect: pygame.Rect) -> None:
        text = self._tooltip
        if not text:
            return
        font = font_caption()
        # Constrain to the sidebar width.
        max_w = self.rect.width - SPACE_LG * 2
        lines = wrap_text(text, font, max_w - SPACE_MD * 2)
        line_h = font.get_height()
        pill_w = max((font.size(line)[0] for line in lines), default=0) + SPACE_MD * 2
        pill_h = len(lines) * line_h + SPACE_SM * 2

        tip_rect = pygame.Rect(
            self.rect.x + (self.rect.width - pill_w) // 2,
            submit_rect.y - pill_h - SPACE_SM,
            pill_w, pill_h,
        )
        draw_soft_shadow(surface, tip_rect, RADIUS_MD, offset=(0, 3),
                         spread=6, alpha=110)
        draw_rounded_rect(surface, CARD_BG, tip_rect, RADIUS_MD,
                          border=1, border_color=CARD_BORDER)
        cy = tip_rect.y + SPACE_SM
        for line in lines:
            render_text(surface, line, font, TEXT_PRIMARY,
                        (tip_rect.x + SPACE_MD, cy))
            cy += line_h


__all__ = ["Sidebar"]
