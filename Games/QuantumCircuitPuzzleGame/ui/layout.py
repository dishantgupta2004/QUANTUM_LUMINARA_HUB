"""Responsive layout for the game window.

The UI is composed of three primary regions plus overlays:

    +------------------------------------------------+
    |                                     |          |
    |      main / circuit area            | sidebar  |
    |                                     |          |
    +------------------------------------------------+
    |               status bar                        |
    +-------------------------------------------------+

Each region is expressed as a ``pygame.Rect``. Sizes scale smoothly with the
window: sidebar width grows with the window (clamped between 300 and 440),
status bar height grows with vertical space (clamped between 60 and 84).

Circuit tile size is chosen so the grid uses ~78% of the available main area,
regardless of qubit count or column count.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple

import pygame

from .theme import SPACE_2XL, SPACE_LG, SPACE_XL


@dataclass(frozen=True)
class Layout:
    """Pre-computed rectangles for one frame at a given window size + level."""

    window: pygame.Rect
    main: pygame.Rect
    sidebar: pygame.Rect
    statusbar: pygame.Rect

    circuit_panel: pygame.Rect
    circuit_tile_size: int
    circuit_origin: Tuple[int, int]      # top-left of the wire grid inside the panel

    # Sidebar internal metrics.
    sidebar_padding: int
    submit_button: pygame.Rect


def _clamp(value: int, lo: int, hi: int) -> int:
    return max(lo, min(hi, value))


def compute_layout(
    window_size: Tuple[int, int],
    num_qubits: int,
    num_columns: int,
) -> Layout:
    """Return a :class:`Layout` sized for the given window and puzzle."""
    win_w, win_h = window_size
    window_rect = pygame.Rect(0, 0, win_w, win_h)

    # --- sidebar + statusbar dimensions ----------------------------------
    sidebar_w = _clamp(int(win_w * 0.28), 300, 440)
    status_h = _clamp(int(win_h * 0.09), 60, 84)

    sidebar_rect = pygame.Rect(win_w - sidebar_w, 0, sidebar_w, win_h - status_h)
    main_rect = pygame.Rect(0, 0, win_w - sidebar_w, win_h - status_h)
    status_rect = pygame.Rect(0, win_h - status_h, win_w, status_h)

    # --- circuit panel + tile size --------------------------------------
    panel_pad = SPACE_2XL
    panel_rect = main_rect.inflate(-panel_pad * 2, -panel_pad * 2)

    # Reserve some breathing space inside the panel.
    inner_w = panel_rect.width - SPACE_XL * 2
    inner_h = panel_rect.height - SPACE_XL * 2 - 40  # 40 for panel title strip

    # QCGE's wire grid needs (num_columns + 2) tiles wide and (num_qubits + 1)
    # tiles tall (see qcge.QuantumCircuitGridBackground).
    tile_w = inner_w // (num_columns + 2)
    tile_h = inner_h // (num_qubits + 1)
    tile_size = _clamp(min(tile_w, tile_h), 44, 132)

    # Centre the grid inside the panel.
    grid_pixel_w = tile_size * (num_columns + 2)
    grid_pixel_h = tile_size * (num_qubits + 1)
    origin_x = panel_rect.x + (panel_rect.width - grid_pixel_w) // 2
    origin_y = panel_rect.y + 40 + (panel_rect.height - 40 - grid_pixel_h) // 2

    # --- submit button (bottom of the sidebar) --------------------------
    submit_h = _clamp(int(win_h * 0.075), 52, 72)
    submit_pad = SPACE_LG
    submit_rect = pygame.Rect(
        sidebar_rect.x + submit_pad,
        sidebar_rect.bottom - submit_h - submit_pad,
        sidebar_rect.width - submit_pad * 2,
        submit_h,
    )

    return Layout(
        window=window_rect,
        main=main_rect,
        sidebar=sidebar_rect,
        statusbar=status_rect,
        circuit_panel=panel_rect,
        circuit_tile_size=tile_size,
        circuit_origin=(origin_x, origin_y),
        sidebar_padding=SPACE_LG,
        submit_button=submit_rect,
    )


# Supported window sizes hinted in the docs / CLI.
SUPPORTED_WINDOW_SIZES: list[Tuple[int, int]] = [
    (1024, 768),
    (1280, 720),
    (1600, 900),
    (1920, 1080),
]

DEFAULT_WINDOW_SIZE: Tuple[int, int] = (1280, 800)


__all__ = ["Layout", "compute_layout", "DEFAULT_WINDOW_SIZE", "SUPPORTED_WINDOW_SIZES"]
