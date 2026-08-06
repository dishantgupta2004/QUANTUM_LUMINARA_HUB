"""Enhanced circuit rendering that reads directly from qcge's grid model.

Rather than relying on ``qcge.QuantumCircuitGrid.draw`` (which composites the
built-in gate PNGs at their native 24 x 24 size and has some documented visual
bugs), :class:`CircuitView` walks ``qc_grid.qc_grid_model.nodes`` on every
frame and paints its own polished circuit:

    * Rounded card background with soft radial vignette + subtle grid dots.
    * Wire lines with a coloured glow underlay.
    * Gate tiles: pill-shaped, gate-tinted, with shadow + fade-in animation.
    * Controlled-gate wiring: control dot + connecting vertical line.

Gate placement / removal animations are driven by :meth:`sync_from_model`,
which the game loop calls after every input event.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, Optional, Set, Tuple

import pygame

from qcge.configs import GATES
from qcge.quantum_circuit import QuantumCircuitGrid

from .animations import CLOCK, Tween, ease_out_back, ease_out_cubic
from .theme import (
    BG_MID,
    CARD_BG,
    CARD_BORDER,
    CARD_BORDER_STRONG,
    GATE_COLORS,
    GRID_DOT,
    RADIUS_LG,
    RADIUS_MD,
    RGB,
    SPACE_LG,
    SPACE_MD,
    SPACE_SM,
    TEXT_ON_ACCENT,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    TIMINGS,
    WIRE_COLOR,
    WIRE_GLOW,
    font_body,
    font_h1,
    font_h3,
    font_label,
)
from .widgets import (
    draw_glow,
    draw_rounded_rect,
    draw_soft_shadow,
    mix,
    render_text,
    render_text_centered,
    scale_color,
    with_alpha,
)


# ---------------------------------------------------------------------------
# Gate-glyph mapping.  We reuse the same short labels as the palette chips.
# ---------------------------------------------------------------------------

_GATE_GLYPH_BY_INT = {
    GATES["X"]: ("X", "X"),
    GATES["Y"]: ("Y", "Y"),
    GATES["Z"]: ("Z", "Z"),
    GATES["H"]: ("H", "H"),
    GATES["S"]: ("S", "S"),
    GATES["T"]: ("T", "T"),
    GATES["SDG"]: ("S†", "SDG"),
    GATES["TDG"]: ("T†", "TDG"),
    GATES["SWAP"]: ("⨯", "SWAP"),
    GATES["IDENTITY"]: ("I", "IDENTITY"),
}


@dataclass
class _GateAnim:
    """Tracks one gate cell's placement or removal animation."""

    tween: Tween
    is_removing: bool = False


@dataclass
class CircuitView:
    """Beautiful, model-driven circuit renderer.

    The view does *not* store the circuit itself -- it always reads the current
    state from ``qc_grid.qc_grid_model``. Only per-cell animation state lives
    here (``_anims``), keyed by ``(wire, column)``.
    """

    panel_rect: pygame.Rect
    grid_origin: Tuple[int, int]
    tile_size: int
    num_qubits: int
    num_columns: int
    title: str = "Quantum Circuit"

    _anims: Dict[Tuple[int, int], _GateAnim] = field(default_factory=dict, repr=False)
    _shadow_model: Dict[Tuple[int, int], int] = field(default_factory=dict, repr=False)
    _reveal_tween: Tween = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._reveal_tween = Tween(0.0, 1.0, TIMINGS.level_fade, ease_out_cubic)
        self._reveal_tween.start()

    # ---------------------------------------------------------------- API

    def resize(
        self,
        panel_rect: pygame.Rect,
        grid_origin: Tuple[int, int],
        tile_size: int,
        num_qubits: int,
        num_columns: int,
    ) -> None:
        """Reconfigure geometry (usually on window resize / new level)."""
        self.panel_rect = panel_rect
        self.grid_origin = grid_origin
        self.tile_size = tile_size
        self.num_qubits = num_qubits
        self.num_columns = num_columns
        self._reveal_tween = Tween(0.0, 1.0, TIMINGS.level_fade, ease_out_cubic)
        self._reveal_tween.start()

    def tile_center(self, wire: int, column: int) -> Tuple[int, int]:
        """Return the pixel centre of the given grid cell."""
        return (
            self.grid_origin[0] + int(self.tile_size * (column + 1.5)),
            self.grid_origin[1] + int(self.tile_size * (wire + 1)),
        )

    def tile_rect(self, wire: int, column: int) -> pygame.Rect:
        cx, cy = self.tile_center(wire, column)
        size = int(self.tile_size * 0.78)
        return pygame.Rect(cx - size // 2, cy - size // 2, size, size)

    def sync_from_model(self, qc_grid: QuantumCircuitGrid) -> None:
        """Diff the grid model against our shadow copy and start animations."""
        model = qc_grid.qc_grid_model
        for wire in range(model.num_qubits):
            for column in range(model.num_columns):
                node = model.nodes[wire][column]
                gate_type = node.gate_type if node else GATES["EMPTY"]
                key = (wire, column)
                previous = self._shadow_model.get(key, GATES["EMPTY"])
                if gate_type != previous:
                    if gate_type != GATES["EMPTY"] and previous == GATES["EMPTY"]:
                        # Gate appeared -- pop-in animation.
                        tw = Tween(0.0, 1.0, TIMINGS.gate_place, ease_out_back)
                        tw.start()
                        self._anims[key] = _GateAnim(tween=tw, is_removing=False)
                    elif gate_type == GATES["EMPTY"] and previous != GATES["EMPTY"]:
                        # Gate removed -- fade-out animation.
                        tw = Tween(1.0, 0.0, TIMINGS.gate_remove, ease_out_cubic)
                        tw.start()
                        # We store the OLD gate type in the shadow so we can
                        # draw the fade-out.
                        self._anims[key] = _GateAnim(tween=tw, is_removing=True)
                        # keep the shadow's old value until animation is done
                        continue
                    self._shadow_model[key] = gate_type

    # ---------------------------------------------------------------- draw

    def draw(self, surface: pygame.Surface, qc_grid: QuantumCircuitGrid) -> None:
        reveal = self._reveal_tween.value()

        # -- Panel: shadow + rounded fill + subtle inner gradient ---------
        panel = self.panel_rect
        draw_soft_shadow(surface, panel, RADIUS_LG, offset=(0, 10),
                         spread=22, alpha=110)
        draw_rounded_rect(surface, CARD_BG, panel, RADIUS_LG,
                          border=1, border_color=CARD_BORDER)

        # A darker interior region to make the circuit "board" pop.
        board = pygame.Rect(
            panel.x + SPACE_MD,
            panel.y + 44,
            panel.width - SPACE_MD * 2,
            panel.height - 44 - SPACE_MD,
        )
        draw_rounded_rect(surface, BG_MID, board, RADIUS_MD)

        # Grid dots background pattern -- gently indicates cell positions.
        self._draw_grid_dots(surface, board)

        # Wire glow underlay + wire lines.
        self._draw_wires(surface)

        # Gates on top.
        self._draw_gates(surface, qc_grid)

        # Title strip along the top of the panel.
        title_font = font_h3()
        render_text(
            surface, self.title, title_font, TEXT_SECONDARY,
            (panel.x + SPACE_LG, panel.y + SPACE_MD),
        )
        # Circuit meta on the right (qubits × columns).
        meta = f"{self.num_qubits} qubit{'s' if self.num_qubits != 1 else ''}  •  {self.num_columns} columns"
        meta_font = font_label()
        meta_surf = meta_font.render(meta, True, TEXT_SECONDARY)
        surface.blit(meta_surf, (panel.right - SPACE_LG - meta_surf.get_width(),
                                 panel.y + SPACE_MD + 2))

        # Level-reveal fade -- veil the panel while reveal < 1.
        if reveal < 1.0:
            veil = pygame.Surface(panel.size, pygame.SRCALPHA)
            veil.fill((*BG_MID, int(255 * (1 - reveal))))
            surface.blit(veil, panel.topleft)

    # ------------------------------------------------------------ internals

    def _draw_grid_dots(self, surface: pygame.Surface, board: pygame.Rect) -> None:
        step = max(24, self.tile_size // 2)
        # Restrict dots to inside the board.
        for x in range(board.x + step // 2, board.right, step):
            for y in range(board.y + step // 2, board.bottom, step):
                surface.set_at((x, y), GRID_DOT)

    def _draw_wires(self, surface: pygame.Surface) -> None:
        """Draw each qubit wire: cyan glow underlay + bright crisp line +
        end-cap dots + a leading qubit label like "q0", "q1", ...
        """
        x_start = self.grid_origin[0] + self.tile_size // 2
        x_end = self.grid_origin[0] + self.tile_size * (self.num_columns + 1) + self.tile_size // 2
        wire_length = max(1, x_end - x_start)

        for wire in range(self.num_qubits):
            y = self.grid_origin[1] + self.tile_size * (wire + 1)

            # Soft cyan glow underlay -- three passes of decreasing width so
            # the wire feels "lit" without blurring away the crisp line above.
            for thickness, alpha in ((9, 26), (6, 55), (4, 95)):
                glow_h = thickness * 2 + 2
                glow_line = pygame.Surface((wire_length, glow_h), pygame.SRCALPHA)
                pygame.draw.line(
                    glow_line,
                    (WIRE_GLOW[0], WIRE_GLOW[1], WIRE_GLOW[2], alpha),
                    (0, glow_h // 2),
                    (wire_length, glow_h // 2),
                    thickness,
                )
                surface.blit(glow_line, (x_start, y - glow_h // 2))

            # Crisp central wire -- 3px, high-contrast lavender-white.
            pygame.draw.line(surface, WIRE_COLOR, (x_start, y), (x_end, y), 3)

            # End-cap dots so the wire clearly reads as a qubit line.
            pygame.draw.circle(surface, WIRE_COLOR, (x_start, y), 4)
            pygame.draw.circle(surface, WIRE_COLOR, (x_end, y), 4)
            pygame.draw.circle(surface, WIRE_GLOW, (x_start, y), 2)
            pygame.draw.circle(surface, WIRE_GLOW, (x_end, y), 2)

            # Qubit label on the left ("q0", "q1", ...).
            label = f"q{wire}"
            font = font_label()
            label_surf = font.render(label, True, TEXT_PRIMARY)
            surface.blit(
                label_surf,
                (self.grid_origin[0] + 4,
                 y - label_surf.get_height() // 2),
            )

    def _draw_gates(self, surface: pygame.Surface, qc_grid: QuantumCircuitGrid) -> None:
        model = qc_grid.qc_grid_model

        # -- Pass 1: draw controlled-gate vertical connectors -------------
        for column in range(model.num_columns):
            for wire in range(model.num_qubits):
                node = model.nodes[wire][column]
                if not node:
                    continue
                if node.first_ctrl is None or node.first_ctrl < 0:
                    continue
                self._draw_control_line(surface, wire, column, node.first_ctrl,
                                        gate_type=node.gate_type)

        # -- Pass 2: gate tiles + control dots ----------------------------
        for column in range(model.num_columns):
            for wire in range(model.num_qubits):
                node = model.nodes[wire][column]
                gate_type = node.gate_type if node else GATES["EMPTY"]

                # If a placement/removal animation is running here, honour it.
                key = (wire, column)
                anim = self._anims.get(key)
                scale = 1.0
                alpha = 255
                display_type = gate_type
                if anim is not None:
                    if anim.tween.running:
                        v = anim.tween.value()
                    else:
                        v = anim.tween.end_value
                        # Animation finished -- clean up if removing.
                        if anim.is_removing:
                            self._shadow_model[key] = GATES["EMPTY"]
                            del self._anims[key]
                            continue
                        else:
                            del self._anims[key]
                    if anim.is_removing:
                        display_type = self._shadow_model.get(key, gate_type)
                        scale = max(0.05, v)
                        alpha = int(255 * v)
                    else:
                        scale = 0.4 + 0.6 * v  # pop from 40% -> 100%
                        alpha = int(255 * min(1.0, v * 1.3))

                if display_type == GATES["EMPTY"]:
                    continue

                self._draw_gate_tile(surface, wire, column, display_type, node,
                                     scale=scale, alpha=alpha)

    def _draw_gate_tile(
        self,
        surface: pygame.Surface,
        wire: int,
        column: int,
        gate_type: int,
        node,
        scale: float = 1.0,
        alpha: int = 255,
    ) -> None:
        cx, cy = self.tile_center(wire, column)
        size = int(self.tile_size * 0.78 * scale)
        rect = pygame.Rect(cx - size // 2, cy - size // 2, size, size)

        # Special-case: CTRL dot (small filled circle on its own wire).
        if gate_type == GATES["CTRL"] or gate_type == GATES["CTRL_LINE"]:
            self._draw_control_dot(surface, cx, cy, size, alpha)
            return

        gate_name = self._gate_name(gate_type)
        color = GATE_COLORS.get(gate_name, WIRE_GLOW)

        # Subtle shadow.
        if alpha > 40:
            draw_soft_shadow(surface, rect, RADIUS_MD, offset=(0, 3),
                             spread=6, alpha=int(120 * alpha / 255))
        # Fill with vertical highlight.
        draw_rounded_rect(
            surface, color, rect, RADIUS_MD,
            border=2, border_color=scale_color(color, 1.2),
            alpha=alpha,
        )
        # Faint upper highlight (fake 3D).
        highlight = pygame.Rect(rect.x + 3, rect.y + 3, rect.width - 6, size // 5)
        draw_rounded_rect(
            surface, scale_color(color, 1.3), highlight,
            max(3, RADIUS_MD // 2), alpha=min(alpha, 140),
        )

        # Label.
        label, _canonical = _GATE_GLYPH_BY_INT.get(gate_type, ("?", "?"))
        # For CX target we still label it "X" but with tighter styling.
        text_color = TEXT_ON_ACCENT
        text_surf = font_h1().render(label, True, text_color)
        text_surf.set_alpha(alpha)
        surface.blit(text_surf, text_surf.get_rect(center=(cx, cy - 1)))

        # If the gate has a rotation angle, draw a small arc indicating theta.
        if hasattr(node, "rotation_angle") and node and node.rotation_angle:
            angle = node.rotation_angle % (2 * math.pi)
            arc_rect = rect.inflate(-6, -6)
            pygame.draw.arc(
                surface, scale_color(color, 1.4),
                arc_rect, 0, angle, 3,
            )

    def _draw_control_dot(
        self, surface: pygame.Surface, cx: int, cy: int,
        size: int, alpha: int,
    ) -> None:
        color = GATE_COLORS["CTRL"]
        r = max(4, size // 4)
        # Outer glow.
        for i in range(3, 0, -1):
            ring = pygame.Surface((r * 2 + i * 4, r * 2 + i * 4), pygame.SRCALPHA)
            pygame.draw.circle(
                ring, (color[0], color[1], color[2], int(60 * alpha / 255) // i),
                (ring.get_width() // 2, ring.get_height() // 2),
                r + i * 2,
            )
            surface.blit(ring, (cx - ring.get_width() // 2, cy - ring.get_height() // 2))
        dot = pygame.Surface((r * 2 + 2, r * 2 + 2), pygame.SRCALPHA)
        pygame.draw.circle(dot,
                           (color[0], color[1], color[2], alpha),
                           (dot.get_width() // 2, dot.get_height() // 2), r)
        surface.blit(dot, (cx - dot.get_width() // 2, cy - dot.get_height() // 2))

    def _draw_control_line(
        self, surface: pygame.Surface, target_wire: int, column: int,
        control_wire: int, gate_type: int,
    ) -> None:
        target_cx, target_cy = self.tile_center(target_wire, column)
        _, ctrl_cy = self.tile_center(control_wire, column)
        color = GATE_COLORS.get("CTRL", WIRE_GLOW)
        # Draw glow line + crisp line.
        for alpha, thickness in ((40, 4), (100, 2)):
            glow = pygame.Surface((thickness * 2 + 6, abs(ctrl_cy - target_cy) + 4),
                                  pygame.SRCALPHA)
            pygame.draw.line(
                glow, (color[0], color[1], color[2], alpha),
                (glow.get_width() // 2, 0),
                (glow.get_width() // 2, glow.get_height()),
                thickness,
            )
            surface.blit(glow, (target_cx - glow.get_width() // 2,
                                min(ctrl_cy, target_cy) - 2))

        # Also draw the control dot at ctrl_wire (needed when qcge's model
        # leaves that node empty).
        self._draw_control_dot(surface, target_cx, ctrl_cy,
                               int(self.tile_size * 0.78), 255)

    def _gate_name(self, gate_type: int) -> str:
        for name, code in GATES.items():
            if code == gate_type:
                return name
        return "X"


__all__ = ["CircuitView"]
