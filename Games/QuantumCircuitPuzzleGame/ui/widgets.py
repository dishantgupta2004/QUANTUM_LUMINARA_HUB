"""Low-level drawing primitives used everywhere in the UI.

None of these helpers own state -- they are pure draw calls that operate on a
target ``pygame.Surface``. Keep everything here small and composable.
"""

from __future__ import annotations

from typing import Iterable, List, Optional, Tuple

import pygame

from .theme import (
    CARD_BORDER,
    RGB,
    RGBA,
    SHADOW_ALPHA,
    SHADOW_OFFSET,
    SHADOW_SPREAD,
    TEXT_PRIMARY,
    font_body,
    font_caption,
)


# ---------------------------------------------------------------------------
# Colour helpers
# ---------------------------------------------------------------------------


def with_alpha(color: RGB, alpha: int) -> RGBA:
    return (color[0], color[1], color[2], max(0, min(255, alpha)))


def mix(a: RGB, b: RGB, t: float) -> RGB:
    """Linear interpolation of two RGB colours."""
    t = max(0.0, min(1.0, t))
    return (
        int(a[0] + (b[0] - a[0]) * t),
        int(a[1] + (b[1] - a[1]) * t),
        int(a[2] + (b[2] - a[2]) * t),
    )


def scale_color(color: RGB, factor: float) -> RGB:
    return (
        max(0, min(255, int(color[0] * factor))),
        max(0, min(255, int(color[1] * factor))),
        max(0, min(255, int(color[2] * factor))),
    )


# ---------------------------------------------------------------------------
# Rounded rectangles and shadows
# ---------------------------------------------------------------------------


def draw_rounded_rect(
    surface: pygame.Surface,
    color: RGB,
    rect: pygame.Rect,
    radius: int,
    border: int = 0,
    border_color: Optional[RGB] = None,
    alpha: int = 255,
) -> None:
    """Filled rounded rect (optionally with a border). Supports alpha < 255."""
    if rect.width <= 0 or rect.height <= 0:
        return
    if alpha >= 255:
        pygame.draw.rect(surface, color, rect, border_radius=radius)
        if border and border_color is not None:
            pygame.draw.rect(surface, border_color, rect, width=border, border_radius=radius)
        return

    # Off-screen surface so we can honour the alpha channel.
    layer = pygame.Surface(rect.size, pygame.SRCALPHA)
    pygame.draw.rect(
        layer, (color[0], color[1], color[2], alpha),
        pygame.Rect(0, 0, rect.width, rect.height),
        border_radius=radius,
    )
    if border and border_color is not None:
        pygame.draw.rect(
            layer,
            (border_color[0], border_color[1], border_color[2], alpha),
            pygame.Rect(0, 0, rect.width, rect.height),
            width=border, border_radius=radius,
        )
    surface.blit(layer, rect.topleft)


def draw_soft_shadow(
    surface: pygame.Surface,
    rect: pygame.Rect,
    radius: int,
    offset: Tuple[int, int] = SHADOW_OFFSET,
    spread: int = SHADOW_SPREAD,
    alpha: int = SHADOW_ALPHA,
) -> None:
    """Blitting a stack of translucent rounded rects fakes a Gaussian shadow.

    Cheap, no per-frame per-pixel blur required.
    """
    if rect.width <= 0 or rect.height <= 0:
        return
    steps = max(3, spread)
    for i in range(steps, 0, -1):
        expand = i
        step_alpha = int(alpha * (i / steps) * 0.35)
        step_rect = pygame.Rect(
            rect.x - expand + offset[0],
            rect.y - expand + offset[1],
            rect.width + expand * 2,
            rect.height + expand * 2,
        )
        layer = pygame.Surface(step_rect.size, pygame.SRCALPHA)
        pygame.draw.rect(
            layer, (0, 0, 0, step_alpha),
            pygame.Rect(0, 0, step_rect.width, step_rect.height),
            border_radius=radius + expand,
        )
        surface.blit(layer, step_rect.topleft)


def draw_glow(
    surface: pygame.Surface,
    rect: pygame.Rect,
    color: RGB,
    radius: int,
    spread: int = 12,
    intensity: float = 0.75,
) -> None:
    """Soft coloured glow around a rounded rect (used for cursor + focus)."""
    if rect.width <= 0 or rect.height <= 0:
        return
    steps = max(3, spread)
    for i in range(steps, 0, -1):
        expand = i
        step_alpha = int(intensity * 255 * (i / steps) ** 2 * 0.35)
        step_rect = pygame.Rect(
            rect.x - expand,
            rect.y - expand,
            rect.width + expand * 2,
            rect.height + expand * 2,
        )
        layer = pygame.Surface(step_rect.size, pygame.SRCALPHA)
        pygame.draw.rect(
            layer, (color[0], color[1], color[2], step_alpha),
            pygame.Rect(0, 0, step_rect.width, step_rect.height),
            border_radius=radius + expand,
        )
        surface.blit(layer, step_rect.topleft)


# ---------------------------------------------------------------------------
# Gradients
# ---------------------------------------------------------------------------


def draw_vertical_gradient(
    surface: pygame.Surface,
    rect: pygame.Rect,
    top: RGB,
    bottom: RGB,
) -> None:
    """Fill *rect* with a vertical linear gradient from top to bottom."""
    if rect.width <= 0 or rect.height <= 0:
        return
    for y in range(rect.height):
        t = y / max(1, rect.height - 1)
        color = mix(top, bottom, t)
        pygame.draw.line(surface, color, (rect.x, rect.y + y), (rect.right, rect.y + y))


def draw_radial_vignette(
    surface: pygame.Surface,
    center: Tuple[int, int],
    inner_color: RGBA,
    outer_color: RGBA,
    radius: int,
    steps: int = 32,
) -> None:
    """Cheap ring-based radial gradient. Useful as an ambient light source."""
    for i in range(steps, 0, -1):
        t = i / steps
        color = (
            int(inner_color[0] + (outer_color[0] - inner_color[0]) * t),
            int(inner_color[1] + (outer_color[1] - inner_color[1]) * t),
            int(inner_color[2] + (outer_color[2] - inner_color[2]) * t),
            int(inner_color[3] + (outer_color[3] - inner_color[3]) * t),
        )
        r = int(radius * t)
        layer = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
        pygame.draw.circle(layer, color, (r, r), r)
        surface.blit(layer, (center[0] - r, center[1] - r))


# ---------------------------------------------------------------------------
# Text helpers
# ---------------------------------------------------------------------------


def render_text(
    surface: pygame.Surface,
    text: str,
    font: pygame.font.Font,
    color: RGB,
    pos: Tuple[int, int],
    alpha: int = 255,
) -> pygame.Rect:
    """Blit ``text`` at ``pos`` (top-left) with optional alpha; return its rect."""
    if not text:
        return pygame.Rect(pos[0], pos[1], 0, 0)
    text_surface = font.render(text, True, color)
    if alpha < 255:
        text_surface = text_surface.copy()
        text_surface.set_alpha(alpha)
    rect = text_surface.get_rect(topleft=pos)
    surface.blit(text_surface, rect)
    return rect


def render_text_centered(
    surface: pygame.Surface,
    text: str,
    font: pygame.font.Font,
    color: RGB,
    center: Tuple[int, int],
    alpha: int = 255,
) -> pygame.Rect:
    if not text:
        return pygame.Rect(center[0], center[1], 0, 0)
    text_surface = font.render(text, True, color)
    if alpha < 255:
        text_surface = text_surface.copy()
        text_surface.set_alpha(alpha)
    rect = text_surface.get_rect(center=center)
    surface.blit(text_surface, rect)
    return rect


def wrap_text(text: str, font: pygame.font.Font, max_width: int) -> List[str]:
    """Word-wrap *text* into lines that fit within *max_width* pixels."""
    words = text.split()
    if not words:
        return []
    lines: List[str] = []
    current = words[0]
    for word in words[1:]:
        candidate = f"{current} {word}"
        if font.size(candidate)[0] <= max_width:
            current = candidate
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return lines


# ---------------------------------------------------------------------------
# Icon rendering -- pure vector glyphs, no external assets.
# ---------------------------------------------------------------------------


def draw_icon_target(surface: pygame.Surface, center: Tuple[int, int], size: int, color: RGB) -> None:
    """Concentric circles + centre dot -- 'target/objective' icon."""
    r = size // 2
    for i, factor in enumerate([1.0, 0.66, 0.33]):
        pygame.draw.circle(surface, color, center, int(r * factor), 2 if i < 2 else 0)


def draw_icon_state(surface: pygame.Surface, center: Tuple[int, int], size: int, color: RGB) -> None:
    """A small |psi> ket glyph rendered from strokes."""
    r = size // 2
    left = center[0] - r
    right = center[0] + r
    top = center[1] - r
    bottom = center[1] + r
    # vertical bar on the left
    pygame.draw.line(surface, color, (left, top), (left, bottom), 2)
    # forward-slash + close bracket forming the ">"
    pygame.draw.line(surface, color, (center[0], top), (right, center[1]), 2)
    pygame.draw.line(surface, color, (right, center[1]), (center[0], bottom), 2)


def draw_icon_gates(surface: pygame.Surface, center: Tuple[int, int], size: int, color: RGB) -> None:
    """Two overlapping rounded squares -- 'gate palette' icon."""
    r = size // 2
    box_a = pygame.Rect(center[0] - r, center[1] - r, size - 4, size - 4)
    box_b = pygame.Rect(center[0] - r + 4, center[1] - r + 4, size - 4, size - 4)
    pygame.draw.rect(surface, color, box_a, 2, border_radius=3)
    pygame.draw.rect(surface, color, box_b, 2, border_radius=3)


def draw_icon_lightbulb(surface: pygame.Surface, center: Tuple[int, int], size: int, color: RGB) -> None:
    """Lightbulb glyph -- 'lesson / why it matters' icon."""
    r = size // 2
    pygame.draw.circle(surface, color, (center[0], center[1] - 1), r - 2, 2)
    pygame.draw.line(
        surface, color,
        (center[0] - r // 3, center[1] + r - 1),
        (center[0] + r // 3, center[1] + r - 1), 2,
    )
    pygame.draw.line(
        surface, color,
        (center[0] - r // 4, center[1] + r + 2),
        (center[0] + r // 4, center[1] + r + 2), 2,
    )


def draw_icon_star(
    surface: pygame.Surface,
    center: Tuple[int, int],
    radius: int,
    color: RGB,
    inner_ratio: float = 0.45,
) -> None:
    """5-pointed filled star (used for the level-complete popup)."""
    import math
    points: List[Tuple[float, float]] = []
    for i in range(10):
        angle = -math.pi / 2 + i * math.pi / 5
        r = radius if i % 2 == 0 else radius * inner_ratio
        points.append((center[0] + math.cos(angle) * r, center[1] + math.sin(angle) * r))
    pygame.draw.polygon(surface, color, points)


def draw_icon_check(surface: pygame.Surface, center: Tuple[int, int], size: int, color: RGB) -> None:
    """A checkmark icon rendered as two connected line segments."""
    r = size // 2
    p1 = (center[0] - r + 2, center[1] + 1)
    p2 = (center[0] - r // 3, center[1] + r - 3)
    p3 = (center[0] + r - 2, center[1] - r + 3)
    pygame.draw.lines(surface, color, False, [p1, p2, p3], 3)


__all__ = [
    "with_alpha", "mix", "scale_color",
    "draw_rounded_rect", "draw_soft_shadow", "draw_glow",
    "draw_vertical_gradient", "draw_radial_vignette",
    "render_text", "render_text_centered", "wrap_text",
    "draw_icon_target", "draw_icon_state", "draw_icon_gates",
    "draw_icon_lightbulb", "draw_icon_star", "draw_icon_check",
]
