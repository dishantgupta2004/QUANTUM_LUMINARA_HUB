"""Design tokens for the whole UI.

Everything visual references this module -- colours, fonts, radii, paddings,
easing durations. Change a token here and the entire game re-skins.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple

import pygame


RGB = Tuple[int, int, int]
RGBA = Tuple[int, int, int, int]


# ---------------------------------------------------------------------------
# Colour palette -- dark "deep-space" theme with cyan/violet accents.
# ---------------------------------------------------------------------------

# Background layers, from deepest to top-most surface.
BG_DEEP: RGB = (7, 10, 20)
BG_MID: RGB = (14, 18, 34)
BG_SURFACE: RGB = (22, 27, 46)

# Card / panel colours.
CARD_BG: RGB = (32, 38, 58)
CARD_BG_HOVER: RGB = (40, 47, 70)
CARD_BORDER: RGB = (58, 68, 100)
CARD_BORDER_STRONG: RGB = (92, 108, 160)

# Text.
TEXT_PRIMARY: RGB = (238, 242, 252)
TEXT_SECONDARY: RGB = (176, 186, 214)
TEXT_MUTED: RGB = (120, 130, 158)
TEXT_ON_ACCENT: RGB = (10, 14, 24)

# Accents (used for the title, active elements, focus rings).
ACCENT_CYAN: RGB = (94, 214, 255)
ACCENT_VIOLET: RGB = (168, 132, 255)
ACCENT_PINK: RGB = (255, 128, 198)
ACCENT_AMBER: RGB = (255, 196, 96)

# Semantic colours for the status banner + validation feedback.
FEEDBACK_SUCCESS: RGB = (86, 220, 140)
FEEDBACK_ERROR: RGB = (255, 106, 128)
FEEDBACK_INFO: RGB = (94, 178, 255)
FEEDBACK_WARNING: RGB = (255, 190, 110)

# Circuit wire + grid.
WIRE_COLOR: RGB = (196, 214, 245)     # bright lavender-white -- reads well
WIRE_GLOW: RGB = (94, 214, 255)       # cyan aura underneath the wire
GRID_DOT: RGB = (44, 54, 82)          # subtle -- must not compete with wires

# Per-gate accent colours (used for chips + gate tiles).
GATE_COLORS: dict[str, RGB] = {
    "X": (255, 118, 118),        # red    -- Pauli-X (bit flip)
    "Y": (255, 190, 110),        # amber  -- Pauli-Y
    "Z": (168, 132, 255),        # violet -- Pauli-Z (phase flip)
    "H": (94, 214, 255),         # cyan   -- Hadamard (superposition)
    "CTRL": (176, 186, 214),     # muted  -- control dot
    "SWAP": (255, 128, 198),     # pink   -- swap
    "S": (140, 226, 190),
    "T": (140, 226, 190),
    "SDG": (110, 190, 160),
    "TDG": (110, 190, 160),
    "IDENTITY": (100, 110, 140),
}

CURSOR_COLOR: RGB = ACCENT_CYAN


# ---------------------------------------------------------------------------
# Spacing scale (in pixels). 4 / 8 / 12 / 16 / 24 / 32 / 48.
# ---------------------------------------------------------------------------

SPACE_XS = 4
SPACE_SM = 8
SPACE_MD = 12
SPACE_LG = 16
SPACE_XL = 24
SPACE_2XL = 32
SPACE_3XL = 48

# Corner radii.
RADIUS_SM = 6
RADIUS_MD = 10
RADIUS_LG = 16
RADIUS_XL = 22

# Shadow.
SHADOW_OFFSET = (0, 6)
SHADOW_ALPHA = 90
SHADOW_SPREAD = 14


# ---------------------------------------------------------------------------
# Font handling. We lazily initialise pygame font objects because Font()
# construction requires pygame.font.init() to have been called first.
# ---------------------------------------------------------------------------

_FONT_CACHE: dict[Tuple[int, bool], pygame.font.Font] = {}
_PREFERRED_FONTS = [
    "Inter",
    "SF Pro Display",
    "Segoe UI",
    "Helvetica Neue",
    "Roboto",
    "Ubuntu",
    "Arial",
]


def font(size: int, bold: bool = False) -> pygame.font.Font:
    """Return a cached SysFont, preferring modern UI faces when available."""
    if not pygame.font.get_init():
        pygame.font.init()
    key = (size, bold)
    if key not in _FONT_CACHE:
        _FONT_CACHE[key] = pygame.font.SysFont(",".join(_PREFERRED_FONTS), size, bold=bold)
    return _FONT_CACHE[key]


def font_mono(size: int, bold: bool = False) -> pygame.font.Font:
    """Return a monospaced font for state-vector displays."""
    if not pygame.font.get_init():
        pygame.font.init()
    key = (-size, bold)  # separate namespace from proportional font()
    if key not in _FONT_CACHE:
        _FONT_CACHE[key] = pygame.font.SysFont(
            "Consolas,Menlo,DejaVu Sans Mono,Courier New", size, bold=bold,
        )
    return _FONT_CACHE[key]


# ---------------------------------------------------------------------------
# Typography scale -- one function per role, so callers stay declarative.
# ---------------------------------------------------------------------------


def font_display() -> pygame.font.Font:   return font(48, bold=True)
def font_title() -> pygame.font.Font:     return font(30, bold=True)
def font_h1() -> pygame.font.Font:        return font(24, bold=True)
def font_h2() -> pygame.font.Font:        return font(20, bold=True)
def font_h3() -> pygame.font.Font:        return font(16, bold=True)
def font_body() -> pygame.font.Font:      return font(18, bold=False)
def font_caption() -> pygame.font.Font:   return font(14, bold=False)
def font_label() -> pygame.font.Font:     return font(13, bold=True)


# ---------------------------------------------------------------------------
# Animation timings (milliseconds).
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Timings:
    hover: int = 140
    press: int = 90
    gate_place: int = 260
    gate_remove: int = 200
    cursor_pulse: int = 1400        # full pulse cycle
    banner_slide: int = 320
    banner_hold: int = 2400
    banner_fade: int = 420
    level_fade: int = 420
    popup_enter: int = 460
    popup_hold: int = 1800
    popup_exit: int = 380


TIMINGS = Timings()


__all__ = [
    "RGB", "RGBA",
    "BG_DEEP", "BG_MID", "BG_SURFACE",
    "CARD_BG", "CARD_BG_HOVER", "CARD_BORDER", "CARD_BORDER_STRONG",
    "TEXT_PRIMARY", "TEXT_SECONDARY", "TEXT_MUTED", "TEXT_ON_ACCENT",
    "ACCENT_CYAN", "ACCENT_VIOLET", "ACCENT_PINK", "ACCENT_AMBER",
    "FEEDBACK_SUCCESS", "FEEDBACK_ERROR", "FEEDBACK_INFO", "FEEDBACK_WARNING",
    "WIRE_COLOR", "WIRE_GLOW", "GRID_DOT",
    "GATE_COLORS", "CURSOR_COLOR",
    "SPACE_XS", "SPACE_SM", "SPACE_MD", "SPACE_LG",
    "SPACE_XL", "SPACE_2XL", "SPACE_3XL",
    "RADIUS_SM", "RADIUS_MD", "RADIUS_LG", "RADIUS_XL",
    "SHADOW_OFFSET", "SHADOW_ALPHA", "SHADOW_SPREAD",
    "font", "font_mono",
    "font_display", "font_title", "font_h1", "font_h2", "font_h3",
    "font_body", "font_caption", "font_label",
    "TIMINGS",
]
