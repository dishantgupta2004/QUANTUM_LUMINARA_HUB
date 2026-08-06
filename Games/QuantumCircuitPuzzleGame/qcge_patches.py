"""Runtime monkey-patches for known bugs in the shared qcge engine.

Rationale
---------
The upstream ``qcge`` package (see ``qcge/quantum_circuit.py``) contains a few
typos on the multi-qubit code paths:

  * ``QuantumCircuitGridGate.load_gate`` references ``node.ctrl_a`` and
    ``node.ctrl_b`` when rendering a CNOT, but ``QuantumCircuitGridNode`` only
    defines ``first_ctrl`` and ``second_ctrl``.  That AttributeError trips as
    soon as any controlled X is drawn (levels 3-5).

  * ``QuantumCircuitGridModel.create_quantum_circuit`` uses ``self.first_ctrl``
    and ``node.frist_ctrl`` in its controlled-gate branches, which similarly
    breaks CX / CY / CZ / CH / Toffoli extraction.  We already bypass that
    method via :func:`level_manager.extract_circuit`, so we don't patch it
    here -- but a fix would look symmetric to the rendering patch below.

Rather than editing the shared engine (which lives outside this game folder),
we install a local rendering patch here.  ``main.py`` imports this module
once, right after qcge, before creating any grids.
"""

from __future__ import annotations

import numpy as np
import pygame

from qcge import quantum_circuit as _qc
from qcge.configs import GATES


def _patched_load_gate(self: _qc.QuantumCircuitGridGate) -> None:
    """Replacement for QuantumCircuitGridGate.load_gate with the ctrl typos fixed.

    Behaviourally identical to the upstream method for every code path we
    exercise; the only material change is that the controlled-X branch reads
    from ``node.first_ctrl`` / ``node.second_ctrl`` (the real attributes)
    instead of the non-existent ``ctrl_a`` / ``ctrl_b``.
    """
    gate = self.qc_grid_model.get_gate_at_node(self.wire, self.column)

    if gate == GATES["IDENTITY"]:
        self.image, self.rect = self.import_gate("iden_gate.png", -1)

    elif gate == GATES["X"]:
        node = self.qc_grid_model.get_node(self.wire, self.column)
        if node and (node.first_ctrl >= 0 or node.second_ctrl >= 0):
            # Controlled X (CX / CCX): choose the correct target image based
            # on whether the target wire sits above or below the control(s).
            control_wires = [c for c in (node.first_ctrl, node.second_ctrl) if c >= 0]
            max_ctrl = max(control_wires)
            if self.wire > max_ctrl:
                self.image, self.rect = self.import_gate("not_gate_below_ctrl.png", -1)
            else:
                self.image, self.rect = self.import_gate("not_gate_above_ctrl.png", -1)
        elif node and node.rotation_angle != 0:
            self.image, self.rect = self.import_gate("rx_gate.png", -1)
            pygame.draw.arc(
                self.image, self.gate_phase_angle_color, self.rect,
                0, node.rotation_angle % (2 * np.pi), 4,
            )
        else:
            self.image, self.rect = self.import_gate("x_gate.png", -1)

    elif gate == GATES["Y"]:
        node = self.qc_grid_model.get_node(self.wire, self.column)
        if node and node.rotation_angle != 0:
            self.image, self.rect = self.import_gate("ry_gate.png", -1)
            pygame.draw.arc(
                self.image, self.gate_phase_angle_color, self.rect,
                0, node.rotation_angle % (2 * np.pi), 4,
            )
        else:
            self.image, self.rect = self.import_gate("y_gate.png", -1)

    elif gate == GATES["Z"]:
        node = self.qc_grid_model.get_node(self.wire, self.column)
        if node and node.rotation_angle != 0:
            self.image, self.rect = self.import_gate("rz_gate.png", -1)
            pygame.draw.arc(
                self.image, self.gate_phase_angle_color, self.rect,
                0, node.rotation_angle % (2 * np.pi), 4,
            )
        else:
            self.image, self.rect = self.import_gate("z_gate.png", -1)

    elif gate == GATES["S"]:
        self.image, self.rect = self.import_gate("s_gate.png", -1)
    elif gate == GATES["SDG"]:
        self.image, self.rect = self.import_gate("sdg_gate.png", -1)
    elif gate == GATES["T"]:
        self.image, self.rect = self.import_gate("t_gate.png", -1)
    elif gate == GATES["TDG"]:
        self.image, self.rect = self.import_gate("tdg_gate.png", -1)
    elif gate == GATES["H"]:
        self.image, self.rect = self.import_gate("h_gate.png", -1)
    elif gate == GATES["SWAP"]:
        self.image, self.rect = self.import_gate("swap_gate.png", -1)

    elif gate == GATES["CTRL"]:
        # Draw the control dot on top of / below the wire it lives on.
        target_wire = self.qc_grid_model.get_wire_for_control_node_at(
            self.wire, self.column,
        )
        if self.wire > target_wire:
            self.image, self.rect = self.import_gate("ctrl_gate_bottom_wire.png", -1)
        else:
            self.image, self.rect = self.import_gate("ctrl_gate_top_wire.png", -1)

    elif gate == GATES["CTRL_LINE"]:
        self.image, self.rect = self.import_gate("ctrl_line_gate.png", -1)

    else:
        # Empty slot -- draw a transparent placeholder that still consumes space.
        self.image = pygame.Surface([self.gate_dimensions[0], self.gate_dimensions[1]])
        self.image.set_alpha(0)
        self.rect = self.image.get_rect()

    self.image.convert()


def apply() -> None:
    """Install the patches. Safe to call multiple times."""
    _qc.QuantumCircuitGridGate.load_gate = _patched_load_gate


__all__ = ["apply"]
