"""Sound manager architecture (no audio assets bundled).

Public API is intentionally decoupled from pygame.mixer so that:

    * The game runs cleanly on machines without audio drivers (dummy driver).
    * Callers can request event sounds by name without knowing whether an
      asset exists yet.

To wire in real audio later, drop WAV/OGG files into an ``assets/sounds/``
folder and edit :attr:`SoundManager.PATHS`. Everything else keeps working.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, Optional

try:
    import pygame
    import pygame.mixer  # noqa: F401
    _HAS_PYGAME = True
except Exception:  # pragma: no cover
    _HAS_PYGAME = False


class SoundEvent(str, Enum):
    """Symbolic names for every sound the game can trigger."""

    UI_CLICK = "ui_click"
    UI_HOVER = "ui_hover"
    GATE_PLACE = "gate_place"
    GATE_REMOVE = "gate_remove"
    CURSOR_MOVE = "cursor_move"
    LEVEL_SUCCESS = "level_success"
    LEVEL_FAIL = "level_fail"
    LEVEL_COMPLETE = "level_complete"
    GAME_COMPLETE = "game_complete"
    BLOCKED_INPUT = "blocked_input"


@dataclass
class SoundManager:
    """Lightweight sound broker.

    * :meth:`play(event)` triggers a sound if one is registered; otherwise
      the call is a silent no-op.
    * :meth:`set_enabled(bool)` mutes globally without unloading assets.
    * :meth:`register(event, path)` loads a WAV/OGG asset and associates it
      with an event name.

    The class does not preload anything by default -- when no assets exist,
    the game runs silently but every :meth:`play` call is still safe.
    """

    _enabled: bool = True
    _volume: float = 0.7
    _sounds: Dict[SoundEvent, "pygame.mixer.Sound"] = field(default_factory=dict, init=False)
    _initialised: bool = field(default=False, init=False)

    # ---- default asset paths: fill these in later, keep events named -----
    PATHS: Dict[SoundEvent, str] = field(default_factory=dict)

    # ------------------------------------------------------------------ API

    def initialise(self) -> None:
        """Prepare pygame.mixer. Safe to call more than once."""
        if self._initialised or not _HAS_PYGAME:
            return
        try:
            pygame.mixer.pre_init(frequency=44100, size=-16, channels=2, buffer=512)
            pygame.mixer.init()
            self._initialised = True
        except pygame.error:
            # Audio device unavailable (headless CI, dummy driver, etc.).
            self._initialised = False

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = enabled

    def toggle(self) -> bool:
        self._enabled = not self._enabled
        return self._enabled

    def set_volume(self, volume: float) -> None:
        self._volume = max(0.0, min(1.0, volume))
        for sound in self._sounds.values():
            sound.set_volume(self._volume)

    def register(self, event: SoundEvent, path: str) -> None:
        """Associate a sound file with an event name.

        Silently ignored when pygame/audio isn't available or the file is
        missing. This keeps the game shippable without any audio work done.
        """
        if not _HAS_PYGAME or not self._initialised:
            return
        try:
            sound = pygame.mixer.Sound(path)
            sound.set_volume(self._volume)
            self._sounds[event] = sound
        except (pygame.error, FileNotFoundError):
            pass

    def register_defaults(self) -> None:
        """Register any asset paths listed in :attr:`PATHS`.

        This lets consumers do ``mgr.PATHS = {...}; mgr.register_defaults()``
        as a one-shot setup step.
        """
        for event, path in self.PATHS.items():
            self.register(event, path)

    def play(self, event: SoundEvent) -> None:
        """Play the sound associated with *event*, if any.

        Safe to call even when audio isn't initialised or the event has no
        registered asset.
        """
        if not self._enabled:
            return
        sound = self._sounds.get(event)
        if sound is not None:
            try:
                sound.play()
            except pygame.error:
                pass


__all__ = ["SoundManager", "SoundEvent"]
