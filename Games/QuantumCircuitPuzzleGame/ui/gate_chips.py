"""Colorful gate chips displayed inside the sidebar 'Allowed Gates' card.

Each chip is drawn from scratch (no PNG assets) so we can tint, animate and
disable them cleanly. Chips wrap onto multiple rows when the sidebar is narrow.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import pygame

from .animations import CLOCK, Pulse, Tween, ease_out_cubic
from .theme import (
    ACCENT_CYAN,
    CARD_BG,
    CARD_BORDER,
    GATE_COLORS,
    RADIUS_MD,
    RGB,
    SPACE_MD,
    SPACE_SM,
    SPACE_XS,
    TEXT_MUTED,
    TEXT_ON_ACCENT,
    TEXT_PRIMARY,
    font_caption,
    font_h3,
    font_label,
)
from .widgets import (
    draw_glow,
    draw_rounded_rect,
    draw_soft_shadow,
    mix,
    render_text_centered,
    scale_color,
)


# Human-readable one-line tooltip per gate (surfaced on hover).
GATE_TOOLTIPS: Dict[str, str] = {
    "X": "Pauli-X. Flips |0> to |1> and vice versa.",
    "Y": "Pauli-Y. Combines a bit flip with a phase flip.",
    "Z": "Pauli-Z. Adds a phase of -1 to |1>.",
    "H": "Hadamard. Creates equal superposition |+> / |->.",
    "CTRL": "Control qubit. Turns X/Y/Z/H into a controlled gate.",
    "SWAP": "Exchanges the states of two qubits.",
    "S": "sqrt(Z) phase gate.",
    "T": "sqrt(S) phase gate (pi/4).",
    "SDG": "S-dagger, inverse of S.",
    "TDG": "T-dagger, inverse of T.",
}

GATE_SHORTCUTS: Dict[str, str] = {
    "X": "X",
    "Y": "Y",
    "Z": "Z",
    "H": "H",
    "CTRL": "C",
    "SWAP": "V",
    "S": "S",
    "T": "T",
    "SDG": "s",
    "TDG": "t",
}

GATE_DISPLAY_LABELS: Dict[str, str] = {
    "X": "X",
    "Y": "Y",
    "Z": "Z",
    "H": "H",
    "CTRL": "•",  # bullet -- like a control dot
    "SWAP": "⨯",
    "S": "S",
    "T": "T",
    "SDG": "S†",
    "TDG": "T†",
}


@dataclass
class GateChip:
    """One chip in the palette. Draws its own hover pulse + tooltip anchor."""

    gate_key: str
    rect: pygame.Rect
    enabled: bool = True
    _hover_tween: Tween = field(init=False, repr=False)
    _pulse: Pulse = field(default_factory=lambda: Pulse(period_ms=1600, lo=0.85, hi=1.0))
    _hovered: bool = field(default=False, init=False)

    def __post_init__(self) -> None:
        self._hover_tween = Tween(0.0, 0.0, 160, ease_out_cubic)

    # ------------------------------------------------------------------ API

    def set_hover(self, pos: Tuple[int, int]) -> bool:
        should = self.enabled and self.rect.collidepoint(pos)
        if should != self._hovered:
            self._hovered = should
            target = 1.0 if should else 0.0
            self._hover_tween = Tween(self._hover_tween.value(), target, 160, ease_out_cubic)
            self._hover_tween.start()
        return self._hovered

    def tooltip(self) -> Optional[str]:
        if self._hovered:
            return GATE_TOOLTIPS.get(self.gate_key)
        return None

    # ---------------------------------------------------------------- draw

    def draw(self, surface: pygame.Surface) -> None:
        base = GATE_COLORS.get(self.gate_key, ACCENT_CYAN)
        hover_amount = self._hover_tween.value()

        if not self.enabled:
            fill = scale_color(base, 0.35)
            text_color = TEXT_MUTED
            border_color = CARD_BORDER
        else:
            pulse = self._pulse.value() if self._hovered else 1.0
            fill = scale_color(base, 0.85 + hover_amount * 0.15) if self.enabled else base
            fill = mix(fill, (255, 255, 255), hover_amount * 0.08 * pulse)
            text_color = TEXT_ON_ACCENT
            border_color = scale_color(base, 1.15)

        # Subtle shadow behind enabled chips.
        if self.enabled:
            draw_soft_shadow(
                surface, self.rect, RADIUS_MD,
                offset=(0, int(3 + hover_amount * 3)),
                spread=int(6 + hover_amount * 6),
                alpha=int(70 + hover_amount * 30),
            )
            if hover_amount > 0.05:
                draw_glow(
                    surface, self.rect, base, radius=RADIUS_MD,
                    spread=int(8 + hover_amount * 8),
                    intensity=0.35 + hover_amount * 0.4,
                )

        draw_rounded_rect(surface, fill, self.rect, RADIUS_MD,
                          border=1, border_color=border_color)

        # Gate glyph in the centre.
        label = GATE_DISPLAY_LABELS.get(self.gate_key, self.gate_key)
        render_text_centered(
            surface, label, font_h3(), text_color,
            (self.rect.centerx, self.rect.centery - 3),
        )

        # Keyboard shortcut in the bottom-right corner.
        shortcut = GATE_SHORTCUTS.get(self.gate_key)
        if shortcut:
            hint = f"[{shortcut}]"
            hint_font = font_label()
            hint_size = hint_font.size(hint)
            surf = hint_font.render(hint, True, text_color)
            surf.set_alpha(180 if self.enabled else 120)
            surface.blit(
                surf,
                (self.rect.right - hint_size[0] - 6,
                 self.rect.bottom - hint_size[1] - 4),
            )


class GateChipRow:
    """Wrap-flow container of :class:`GateChip` widgets.

    Given a list of gate keys and a bounding rect, computes chip positions,
    tracks hover state, and provides a single ``draw`` entry point.
    """

    CHIP_SIZE = 56
    CHIP_GAP = 10

    def __init__(self) -> None:
        self.chips: List[GateChip] = []
        self._area: pygame.Rect = pygame.Rect(0, 0, 0, 0)

    # ------------------------------------------------------------------ API

    def set_gates(self, gate_keys: List[str], area: pygame.Rect) -> None:
        """Rebuild chips for a new level / new sidebar rect."""
        self._area = area
        self.chips = []
        x = area.x
        y = area.y
        for gate_key in gate_keys:
            if x + self.CHIP_SIZE > area.right:
                x = area.x
                y += self.CHIP_SIZE + self.CHIP_GAP
            chip = GateChip(
                gate_key=gate_key,
                rect=pygame.Rect(x, y, self.CHIP_SIZE, self.CHIP_SIZE),
                enabled=True,
            )
            self.chips.append(chip)
            x += self.CHIP_SIZE + self.CHIP_GAP

    def set_disabled(self, disabled_keys: set[str]) -> None:
        for chip in self.chips:
            chip.enabled = chip.gate_key not in disabled_keys

    def handle_mouse_motion(self, pos: Tuple[int, int]) -> Optional[str]:
        tip: Optional[str] = None
        for chip in self.chips:
            if chip.set_hover(pos):
                tip = chip.tooltip()
        return tip

    def draw(self, surface: pygame.Surface) -> None:
        for chip in self.chips:
            chip.draw(surface)

    def bottom(self) -> int:
        if not self.chips:
            return self._area.y
        return max(chip.rect.bottom for chip in self.chips)


__all__ = ["GateChip", "GateChipRow", "GATE_TOOLTIPS", "GATE_SHORTCUTS"]
