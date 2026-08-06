"""QuantumCircuitPuzzleGame -- entry point.

Run:
    python main.py

Architecture
------------
This module is deliberately thin: it wires together the qcge backend, the
level manager, and the classes in the :mod:`ui` package into one game loop.
All rendering lives inside ``ui/``. All puzzle / validation logic lives in
``level_manager.py``. Nothing here touches qcge internals except through the
supported public API.
"""

from __future__ import annotations

import sys
from pathlib import Path

# --------------------------------------------------------------------------
# Path bootstrap so `python main.py` works from anywhere.
# --------------------------------------------------------------------------
_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import pygame  # noqa: E402

# --------------------------------------------------------------------------
# qcge asset path patch (must run before creating any grid).
# --------------------------------------------------------------------------
import qcge  # noqa: E402
import qcge.configs  # noqa: E402
import qcge.quantum_circuit  # noqa: E402

_QCGE_GRAPHICS = str(Path(qcge.__file__).resolve().parent / "graphics")
qcge.configs.ASSETS_PATH = _QCGE_GRAPHICS
qcge.quantum_circuit.ASSETS_PATH = _QCGE_GRAPHICS

from qcge.configs import GATES  # noqa: E402
from qcge.quantum_circuit import QuantumCircuitGrid  # noqa: E402

# Install local rendering fix for qcge's controlled-X typo.
import qcge_patches  # noqa: E402
qcge_patches.apply()

from level_manager import (  # noqa: E402
    LevelManager,
    NAVIGATION_KEYS,
    cycle_control_on_current_node,
)

from ui.animations import CLOCK, Fade  # noqa: E402
from ui.background import AnimatedBackground  # noqa: E402
from ui.button import Button  # noqa: E402
from ui.circuit_view import CircuitView  # noqa: E402
from ui.cursor import CircuitCursor  # noqa: E402
from ui.layout import DEFAULT_WINDOW_SIZE, Layout, compute_layout  # noqa: E402
from ui.particles import ConfettiSystem  # noqa: E402
from ui.popups import GameCompletePopup, LevelCompletePopup  # noqa: E402
from ui.sidebar import Sidebar  # noqa: E402
from ui.sound import SoundEvent, SoundManager  # noqa: E402
from ui.statusbar import BannerKind, StatusBar  # noqa: E402
from ui.theme import ACCENT_CYAN, ACCENT_VIOLET  # noqa: E402


WINDOW_TITLE = "Quantum Circuit Puzzle -- learn quantum computing by playing"
MIN_WINDOW_SIZE = (1024, 720)
FPS = 60


class Game:
    """Owns all runtime state for one launch of the game.

    Public entry point is :meth:`run`. Everything else is internal state
    management or one-per-event handlers.
    """

    # ---------------------------------------------------------------- init

    def __init__(self) -> None:
        pygame.init()
        pygame.display.set_caption(WINDOW_TITLE)

        self.screen = pygame.display.set_mode(
            DEFAULT_WINDOW_SIZE, pygame.RESIZABLE,
        )
        self.clock = pygame.time.Clock()

        # Backend.
        self.manager = LevelManager()
        self.qc_grid: QuantumCircuitGrid = self._build_grid_for_current_level(fresh_layout=True)

        # Sound.
        self.sound = SoundManager()
        self.sound.initialise()
        self.sound.register_defaults()  # no-op unless assets are added

        # Layout + UI (initialised in _relayout).
        self.layout: Layout = compute_layout(
            self.screen.get_size(),
            self.manager.current.num_qubits,
            self.manager.current.num_columns,
        )
        self.background = AnimatedBackground(self.screen.get_size())
        self.sidebar = Sidebar(rect=self.layout.sidebar)
        self.statusbar = StatusBar(rect=self.layout.statusbar)
        self.cursor = CircuitCursor()
        self.circuit_view = CircuitView(
            panel_rect=self.layout.circuit_panel,
            grid_origin=self.layout.circuit_origin,
            tile_size=self.layout.circuit_tile_size,
            num_qubits=self.manager.current.num_qubits,
            num_columns=self.manager.current.num_columns,
            title="Quantum Circuit",
        )
        self.submit_button = Button(
            rect=self.layout.submit_button,
            label="Run Circuit",
            shortcut="Enter",
            color=ACCENT_CYAN,
            secondary_color=ACCENT_VIOLET,
            on_click=self._on_submit_clicked,
        )
        self.level_popup = LevelCompletePopup()
        self.game_popup = GameCompletePopup()
        self.confetti = ConfettiSystem()

        # Transition + timing state.
        self.level_fade = Fade(enter_ms=260, hold_ms=160, exit_ms=260)
        self.game_won = False

        # Push level info into subwidgets.
        self._on_level_changed(reveal=True)

    # ---------------------------------------------------------- lifecycle

    def run(self) -> None:
        """Main game loop -- runs until the window is closed."""
        running = True
        while running:
            dt_ms = self.clock.tick(FPS)
            CLOCK.tick()
            running = self._process_events()
            self._update(dt_ms)
            self._draw()
            pygame.display.flip()

        pygame.quit()

    # ------------------------------------------------------------ helpers

    def _build_grid_for_current_level(self, fresh_layout: bool) -> QuantumCircuitGrid:
        """Create a new qcge grid for the current level.

        We still instantiate the qcge grid (for input handling + the model)
        but never call its ``.draw()``: the :class:`CircuitView` renders the
        board from ``qc_grid.qc_grid_model`` directly.
        """
        lvl = self.manager.current
        grid = QuantumCircuitGrid(
            position=(0, 0),
            num_qubits=lvl.num_qubits,
            num_columns=lvl.num_columns,
        )
        grid.run()  # populate sprites (harmless even though we don't blit them)
        return grid

    def _relayout(self, size: tuple[int, int]) -> None:
        """Recompute layout for a new window size and propagate to widgets."""
        self.layout = compute_layout(
            size,
            self.manager.current.num_qubits,
            self.manager.current.num_columns,
        )
        self.background.resize(size)
        self.sidebar.set_rect(self.layout.sidebar, self.layout.submit_button)
        self.statusbar.set_rect(self.layout.statusbar)
        self.submit_button.set_rect(self.layout.submit_button)
        self.circuit_view.resize(
            panel_rect=self.layout.circuit_panel,
            grid_origin=self.layout.circuit_origin,
            tile_size=self.layout.circuit_tile_size,
            num_qubits=self.manager.current.num_qubits,
            num_columns=self.manager.current.num_columns,
        )
        # Snap the cursor to the newly-sized target cell.
        self._sync_cursor(snap=True)

    def _on_level_changed(self, reveal: bool = False) -> None:
        """Update all subwidgets after the current level changes."""
        lvl = self.manager.current
        self._relayout(self.screen.get_size())
        self.sidebar.set_level(lvl, self.manager.current_index, len(self.manager.levels))
        self.circuit_view.title = f"Level {lvl.number} — {lvl.name}"
        # Reset the CircuitView's shadow so we don't animate "removed" gates
        # that never existed in this level.
        self.circuit_view._shadow_model.clear()
        self.circuit_view._anims.clear()
        self._sync_cursor(snap=True)
        if reveal:
            self.level_fade.start()

    def _sync_cursor(self, snap: bool = False) -> None:
        """Move the animated cursor to the qcge current wire/column."""
        cell_rect = self._cell_pixel_rect(
            self.qc_grid.current_wire, self.qc_grid.current_column,
        )
        self.cursor.set_target(cell_rect, snap=snap)

    def _cell_pixel_rect(self, wire: int, column: int) -> pygame.Rect:
        cx, cy = self.circuit_view.tile_center(wire, column)
        size = int(self.layout.circuit_tile_size * 0.9)
        return pygame.Rect(cx - size // 2, cy - size // 2, size, size)

    # --------------------------------------------------------- input flow

    def _process_events(self) -> bool:
        """Handle every pending pygame event. Returns False to quit."""
        mouse_pos = pygame.mouse.get_pos()

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return False

            if event.type == pygame.VIDEORESIZE:
                new_size = (max(MIN_WINDOW_SIZE[0], event.w),
                            max(MIN_WINDOW_SIZE[1], event.h))
                self.screen = pygame.display.set_mode(new_size, pygame.RESIZABLE)
                self._relayout(new_size)
                continue

            if event.type == pygame.MOUSEMOTION:
                mouse_pos = event.pos
                self.submit_button.handle_mouse_motion(event.pos)
                self.sidebar.handle_mouse_motion(event.pos)
                continue

            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                self.submit_button.handle_mouse_down(event.pos)
                continue

            if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                self.submit_button.handle_mouse_up(event.pos)
                continue

            if event.type == pygame.KEYDOWN:
                if not self._process_key(event.key):
                    return False

        # Passive hover updates (in case no MOUSEMOTION fires this frame).
        self.submit_button.handle_mouse_motion(mouse_pos)
        return True

    def _process_key(self, key: int) -> bool:
        """Handle a single KEYDOWN. Return False if the game should exit."""
        if key == pygame.K_ESCAPE:
            return False

        # While a celebratory popup is active, ignore gameplay input.
        if self.level_popup.active or self.game_won:
            return True

        if key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self.submit_button.flash()
            self._on_submit_clicked()
            return True

        if key == pygame.K_r:
            self._reset_level()
            return True

        if key == pygame.K_c and self.manager.is_key_allowed(pygame.K_c):
            self._snapshot_and_apply(
                lambda: cycle_control_on_current_node(self.qc_grid),
            )
            return True

        if key in NAVIGATION_KEYS:
            self.qc_grid.handle_input(key)
            self._sync_cursor()
            self.sound.play(SoundEvent.CURSOR_MOVE)
            return True

        if self.manager.is_key_allowed(key):
            self._snapshot_and_apply(lambda: self.qc_grid.handle_input(key))
            return True

        # Key represents a gate not permitted on this level.
        gate_hint = self._describe_disallowed_key(key)
        if gate_hint:
            self.statusbar.show(
                f"That gate isn't allowed on level {self.manager.current.number}: {gate_hint}",
                kind=BannerKind.WARNING,
            )
            self.sound.play(SoundEvent.BLOCKED_INPUT)
        return True

    def _describe_disallowed_key(self, key: int) -> str:
        """Map a rejected key back to a human label for the warning banner."""
        for name, k in (
            ("X", pygame.K_x), ("Y", pygame.K_y), ("Z", pygame.K_z),
            ("H", pygame.K_h), ("C (control)", pygame.K_c),
            ("Q (rotation)", pygame.K_q), ("E (rotation)", pygame.K_e),
        ):
            if key == k:
                return name
        return ""

    def _snapshot_and_apply(self, apply_fn) -> None:
        """Run *apply_fn*, then diff the model to trigger place/remove animations."""
        # sync_from_model diffs against its own shadow; we just call it after
        # the input mutates the model.
        apply_fn()
        self.circuit_view.sync_from_model(self.qc_grid)
        self._sync_cursor()
        self.sound.play(SoundEvent.GATE_PLACE)

    def _reset_level(self) -> None:
        self.qc_grid = self._build_grid_for_current_level(fresh_layout=False)
        self.circuit_view._shadow_model.clear()
        self.circuit_view._anims.clear()
        self._sync_cursor(snap=True)
        self.statusbar.show("Level reset.", kind=BannerKind.INFO)
        self.sound.play(SoundEvent.UI_CLICK)

    # ---------------------------------------------------------- validation

    def _on_submit_clicked(self) -> None:
        if self.level_popup.active or self.game_won:
            return
        self.sound.play(SoundEvent.UI_CLICK)
        success, message = self.manager.validate(self.qc_grid)
        if success:
            self.statusbar.show(message, kind=BannerKind.SUCCESS)
            self.sound.play(SoundEvent.LEVEL_SUCCESS)
            self._start_level_complete()
        else:
            self.statusbar.show(message, kind=BannerKind.ERROR)
            self.sound.play(SoundEvent.LEVEL_FAIL)

    def _start_level_complete(self) -> None:
        current = self.manager.current
        # Confetti bursts from the top of the circuit panel.
        origin = (self.layout.circuit_panel.centerx,
                  self.layout.circuit_panel.centery)
        self.confetti.burst(origin=origin, count=90)
        self.confetti.burst(
            (self.layout.circuit_panel.centerx, self.layout.circuit_panel.y + 40),
            count=60,
        )
        # Popup dismisses itself after popup_hold + popup_exit, at which point
        # this callback advances the level.
        self.level_popup.show(
            level_number=current.number,
            level_name=current.name,
            xp=100 + current.number * 20,
            star_count=3,
            on_dismiss=self._advance_after_popup,
        )

    def _advance_after_popup(self) -> None:
        if self.manager.advance():
            # Fresh grid + fade the new level in.
            self.qc_grid = self._build_grid_for_current_level(fresh_layout=False)
            self._on_level_changed(reveal=True)
            self.sound.play(SoundEvent.LEVEL_COMPLETE)
        else:
            self.game_won = True
            self.game_popup.show()
            self.sound.play(SoundEvent.GAME_COMPLETE)

    # ------------------------------------------------------------- update

    def _update(self, dt_ms: int) -> None:
        self.background.update(dt_ms)
        self.confetti.update(dt_ms)

    # -------------------------------------------------------------- draw

    def _draw(self) -> None:
        self.background.draw(self.screen)
        self.circuit_view.draw(self.screen, self.qc_grid)
        if not self.game_won and not self.level_popup.active:
            self.cursor.draw(self.screen)
        self.sidebar.draw(self.screen, self.submit_button.rect)
        self.submit_button.draw(self.screen)
        self.statusbar.draw(self.screen)

        # Fade veil over the circuit area during level transitions.
        alpha = self.level_fade.alpha() if self.level_fade.active else 0
        if alpha > 0:
            veil = pygame.Surface(self.layout.main.size, pygame.SRCALPHA)
            veil.fill((7, 10, 20, int(alpha * 200)))
            self.screen.blit(veil, self.layout.main.topleft)

        # Confetti + popups render on top of everything else.
        self.confetti.draw(self.screen)
        self.level_popup.draw(self.screen, self.layout.window)
        if self.game_won:
            self.game_popup.draw(self.screen, self.layout.window)


def main() -> None:
    Game().run()


if __name__ == "__main__":
    main()
