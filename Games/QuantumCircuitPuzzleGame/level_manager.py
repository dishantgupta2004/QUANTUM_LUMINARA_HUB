"""Level definitions and progression logic for QuantumCircuitPuzzleGame.

The LevelManager owns:
  * The list of puzzle levels (target Statevector, allowed gates, grid size).
  * Input filtering so the player can only place gates permitted by the level.
  * A safe circuit extractor that reads from qcge's QuantumCircuitGridModel and
    hands back a qiskit.QuantumCircuit (the built-in extractor in qcge has a
    couple of typos in its multi-qubit branches, so we roll our own here to
    keep the puzzle game self-contained).
  * Validation via Statevector.from_instruction + Statevector.equiv, which
    compares up to a global phase.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, List, Optional, Set

import numpy as np
import pygame
from qiskit import QuantumCircuit, QuantumRegister
from qiskit.quantum_info import Statevector

from qcge.configs import GATES
from qcge.quantum_circuit import QuantumCircuitGrid, QuantumCircuitGridNode


# ---------------------------------------------------------------------------
# Gate key symbols used both for UI display and input filtering.
# ---------------------------------------------------------------------------

# Human-readable labels shown in the "Allowed Gates" panel of the UI.
GATE_LABELS: dict[str, str] = {
    "X": "X",
    "Y": "Y",
    "Z": "Z",
    "H": "H",
    "CTRL": "C (control)",
    "SWAP": "SWAP",
    "RX": "RX (Q/E)",
    "RY": "RY (Q/E)",
    "RZ": "RZ (Q/E)",
}

# Pygame keys that correspond to placing each gate on the circuit grid.
# These are the keys the underlying qcge engine listens for in handle_input().
GATE_TO_KEYS: dict[str, Set[int]] = {
    "X": {pygame.K_x},
    "Y": {pygame.K_y},
    "Z": {pygame.K_z},
    "H": {pygame.K_h},
    # C attaches (or cycles) a control qubit to the gate under the cursor.
    # (qcge's R/F "move control up/down" handlers have bugs we don't use.)
    "CTRL": {pygame.K_c},
    # Rotation gates re-use the base X/Y/Z key plus Q/E to change the angle.
    "RX": {pygame.K_x, pygame.K_q, pygame.K_e},
    "RY": {pygame.K_y, pygame.K_q, pygame.K_e},
    "RZ": {pygame.K_z, pygame.K_q, pygame.K_e},
}

# Keys that are always available: movement, deletion, clearing the board.
NAVIGATION_KEYS: Set[int] = {
    pygame.K_w,
    pygame.K_a,
    pygame.K_s,
    pygame.K_d,
    pygame.K_BACKSPACE,
    pygame.K_DELETE,
}


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------


@dataclass
class Level:
    """One puzzle: describe the starting state, the goal, and the allowed gates.

    The starting state is implicit: qcge always initialises the grid to |0...0>,
    so any preparation the player needs (e.g. flipping to |01>) is done by
    placing gates within the level.
    """

    number: int
    name: str
    description: str
    num_qubits: int
    num_columns: int
    allowed_gates: List[str]
    goal_state: Statevector
    # Optional human-readable hint about the goal state (rendered in the UI).
    goal_display: str = ""
    # A short pedagogical note explaining *why* the puzzle matters.
    lesson: str = ""

    def allowed_keys(self) -> Set[int]:
        """Return the union of pygame keys accepted for this level."""
        keys: Set[int] = set(NAVIGATION_KEYS)
        for gate in self.allowed_gates:
            keys |= GATE_TO_KEYS.get(gate, set())
        return keys

    def allowed_gate_labels(self) -> List[str]:
        return [GATE_LABELS.get(g, g) for g in self.allowed_gates]


# ---------------------------------------------------------------------------
# Helpers to build reference "goal" statevectors from Qiskit solution circuits.
# Keeping the goals defined by a small solution circuit (rather than by raw
# amplitude arrays) means the levels stay readable and match Qiskit's little-
# endian convention automatically.
# ---------------------------------------------------------------------------


def _state_from(num_qubits: int, build: Callable[[QuantumCircuit], None]) -> Statevector:
    """Run *build* on a fresh QuantumCircuit and snapshot its statevector."""
    qc = QuantumCircuit(num_qubits)
    build(qc)
    return Statevector.from_instruction(qc)


def _goal_bit_flip() -> Statevector:
    # |0> --X--> |1>
    return _state_from(1, lambda qc: qc.x(0))


def _goal_superposition() -> Statevector:
    # |0> --H--> |+> = (|0> + |1>) / sqrt(2)
    return _state_from(1, lambda qc: qc.h(0))


def _goal_bell() -> Statevector:
    # |00> --H(q0)--CX(q0->q1)--> (|00> + |11>) / sqrt(2)
    def build(qc: QuantumCircuit) -> None:
        qc.h(0)
        qc.cx(0, 1)

    return _state_from(2, build)


def _goal_ghz() -> Statevector:
    # |000> --H(q0)--CX(q0->q1)--CX(q1->q2)--> (|000> + |111>) / sqrt(2)
    def build(qc: QuantumCircuit) -> None:
        qc.h(0)
        qc.cx(0, 1)
        qc.cx(1, 2)

    return _state_from(3, build)


def _goal_phase_kickback() -> Statevector:
    # Deutsch-style phase kickback:
    #   q0 (data qubit) starts in |0>, q1 (ancilla) is prepared in |1>.
    #   H on both puts them in |+>|->; a CX(q0->q1) with target in |->
    #   kicks a Z-phase back onto the control, turning |+>|-> into |->|->.
    # Final state expected: (|00> - |01> - |10> + |11>) / 2  (== |-> tensor |->).
    def build(qc: QuantumCircuit) -> None:
        qc.x(1)         # prepare ancilla in |1>
        qc.h(0)         # data qubit into |+>
        qc.h(1)         # ancilla into |->
        qc.cx(0, 1)     # oracle: this is where the kickback happens

    return _state_from(2, build)


# ---------------------------------------------------------------------------
# The concrete level list.  Add new puzzles by appending Level(...) here.
# ---------------------------------------------------------------------------


LEVELS: List[Level] = [
    Level(
        number=1,
        name="The Bit Flip",
        description="Turn a single qubit from |0> into |1>.",
        num_qubits=1,
        num_columns=6,
        allowed_gates=["X"],
        goal_state=_goal_bit_flip(),
        goal_display="|1>",
        lesson="The Pauli-X gate is the quantum analogue of a classical NOT.",
    ),
    Level(
        number=2,
        name="Superposition",
        description="Put a single qubit into an equal superposition |+>.",
        num_qubits=1,
        num_columns=6,
        allowed_gates=["H"],
        goal_state=_goal_superposition(),
        goal_display="(|0> + |1>) / sqrt(2)",
        lesson="The Hadamard gate creates equal superposition from a basis state.",
    ),
    Level(
        number=3,
        name="The Bell State",
        description="Entangle two qubits into the Bell state (|00> + |11>) / sqrt(2).",
        num_qubits=2,
        num_columns=6,
        allowed_gates=["H", "X", "CTRL"],
        goal_state=_goal_bell(),
        goal_display="(|00> + |11>) / sqrt(2)",
        lesson=(
            "H on one qubit + CNOT (control on that qubit, target on the other) "
            "produces genuine two-qubit entanglement."
        ),
    ),
    Level(
        number=4,
        name="The GHZ State",
        description="Spread entanglement across three qubits: (|000> + |111>) / sqrt(2).",
        num_qubits=3,
        num_columns=7,
        allowed_gates=["H", "X", "CTRL"],
        goal_state=_goal_ghz(),
        goal_display="(|000> + |111>) / sqrt(2)",
        lesson=(
            "GHZ generalises the Bell state to N qubits; a single H seeds the "
            "superposition and a chain of CNOTs propagates it."
        ),
    ),
    Level(
        number=5,
        name="Phase Kickback",
        description=(
            "Prepare an ancilla in |-> and use a CNOT to kick a phase back "
            "onto the control qubit. Aim for |-> tensor |->."
        ),
        num_qubits=2,
        num_columns=7,
        allowed_gates=["H", "X", "CTRL"],
        goal_state=_goal_phase_kickback(),
        goal_display="(|00> - |01> - |10> + |11>) / 2",
        lesson=(
            "Phase kickback is the core trick powering Deutsch, Deutsch-Jozsa, "
            "and Shor: an oracle acting on an ancilla in |-> imprints its "
            "phase on the control qubit."
        ),
    ),
]


# ---------------------------------------------------------------------------
# Safe circuit extraction from a QuantumCircuitGrid.
# ---------------------------------------------------------------------------


def extract_circuit(qc_grid: QuantumCircuitGrid) -> QuantumCircuit:
    """Read the grid's node model and build a qiskit.QuantumCircuit.

    We reimplement qcge.QuantumCircuitGridModel.create_quantum_circuit here
    because the upstream method has a couple of attribute typos
    (``frist_ctrl``, ``self.first_ctrl``) that raise AttributeError as soon as
    any controlled gate appears -- which is exactly what levels 3-5 need.
    """
    model = qc_grid.qc_grid_model
    qr = QuantumRegister(model.num_qubits, "q")
    qc = QuantumCircuit(qr)

    for column in range(model.num_columns):
        for wire in range(model.num_qubits):
            node = model.nodes[wire][column]

            # Skip empty slots.  Also skip CTRL / CTRL_LINE / SWAP nodes -- they
            # are companions of another node and get handled when we hit that
            # gate's primary wire.
            if not node:
                continue
            gate_type = node.gate_type
            if gate_type in (
                GATES["EMPTY"],
                GATES["CTRL"],
                GATES["CTRL_LINE"],
                GATES["SWAP"],
            ):
                continue

            controls: List[int] = []
            if node.first_ctrl is not None and node.first_ctrl >= 0:
                controls.append(int(node.first_ctrl))
            if node.second_ctrl is not None and node.second_ctrl >= 0:
                controls.append(int(node.second_ctrl))

            if gate_type == GATES["IDENTITY"]:
                qc.i(qr[wire])

            elif gate_type == GATES["X"]:
                if node.rotation_angle:
                    qc.rx(node.rotation_angle, qr[wire])
                elif len(controls) == 2:
                    qc.ccx(qr[controls[0]], qr[controls[1]], qr[wire])
                elif len(controls) == 1:
                    qc.cx(qr[controls[0]], qr[wire])
                else:
                    qc.x(qr[wire])

            elif gate_type == GATES["Y"]:
                if node.rotation_angle:
                    qc.ry(node.rotation_angle, qr[wire])
                elif len(controls) == 1:
                    qc.cy(qr[controls[0]], qr[wire])
                else:
                    qc.y(qr[wire])

            elif gate_type == GATES["Z"]:
                if node.rotation_angle:
                    qc.rz(node.rotation_angle, qr[wire])
                elif len(controls) == 1:
                    qc.cz(qr[controls[0]], qr[wire])
                else:
                    qc.z(qr[wire])

            elif gate_type == GATES["S"]:
                qc.s(qr[wire])
            elif gate_type == GATES["SDG"]:
                qc.sdg(qr[wire])
            elif gate_type == GATES["T"]:
                qc.t(qr[wire])
            elif gate_type == GATES["TDG"]:
                qc.tdg(qr[wire])

            elif gate_type == GATES["H"]:
                if len(controls) == 1:
                    qc.ch(qr[controls[0]], qr[wire])
                else:
                    qc.h(qr[wire])

    return qc


# ---------------------------------------------------------------------------
# Direct control-placement helper.  Bypasses qcge.handle_input_ctrl, which is
# buggy: it never actually sets `first_ctrl` on the target node.
# ---------------------------------------------------------------------------


_CONTROLLABLE_GATES = {GATES["X"], GATES["Y"], GATES["Z"], GATES["H"]}


def cycle_control_on_current_node(qc_grid: QuantumCircuitGrid) -> Optional[str]:
    """Cycle the control-wire attachment of the gate under the cursor.

    Sequence per press:
      no control  ->  control on wire 0
      control on wire k  ->  control on next valid wire (skipping the gate's
                            own wire)
      control on last valid wire  ->  no control  (cycle restarts)

    Also lays down / erases CTRL_LINE nodes between the gate and its control so
    the wire is drawn correctly.
    Returns a short status string (for the UI) or None if there's nothing to do.
    """
    model = qc_grid.qc_grid_model
    wire = qc_grid.current_wire
    column = qc_grid.current_column
    node = model.get_node(wire, column)

    if not node or node.gate_type not in _CONTROLLABLE_GATES:
        return "Move to an X/Y/Z/H gate before pressing C."

    def _clear_lines(prev_ctrl: int) -> None:
        for w in range(min(wire, prev_ctrl) + 1, max(wire, prev_ctrl)):
            existing = model.nodes[w][column]
            if existing and existing.gate_type == GATES["CTRL_LINE"]:
                model.set_node(w, column, QuantumCircuitGridNode(GATES["EMPTY"]))

    def _draw_lines(new_ctrl: int) -> None:
        for w in range(min(wire, new_ctrl) + 1, max(wire, new_ctrl)):
            existing = model.nodes[w][column]
            if not existing or existing.gate_type == GATES["EMPTY"]:
                model.set_node(w, column, QuantumCircuitGridNode(GATES["CTRL_LINE"]))

    # Compute the next candidate control wire.
    current_ctrl = node.first_ctrl if node.first_ctrl is not None else -1
    candidate = current_ctrl + 1
    if candidate == wire:
        candidate += 1

    if candidate >= model.num_qubits:
        # We've walked off the bottom -- remove the control entirely.
        if current_ctrl >= 0:
            _clear_lines(current_ctrl)
        node.first_ctrl = -1
        model.set_node(wire, column, node)
        qc_grid.run()  # rebuild sprite tiles so the CTRL disappears visually
        return "Control removed."

    # Refuse to overwrite a non-empty node that isn't our own line.
    target_node = model.nodes[candidate][column]
    if target_node and target_node.gate_type not in (
        GATES["EMPTY"],
        GATES["CTRL_LINE"],
    ):
        return f"Wire {candidate} is occupied; can't put a control there."

    if current_ctrl >= 0:
        _clear_lines(current_ctrl)

    node.first_ctrl = candidate
    model.set_node(wire, column, node)
    # The control marker itself is rendered on the control wire; clear that node.
    model.set_node(candidate, column, QuantumCircuitGridNode(GATES["EMPTY"]))
    _draw_lines(candidate)

    qc_grid.run()  # regenerate sprite tiles so CTRL / CTRL_LINE appear
    return f"Control placed on wire {candidate}."


# ---------------------------------------------------------------------------
# The main manager class consumed by main.py.
# ---------------------------------------------------------------------------


@dataclass
class LevelManager:
    """Tracks which level the player is on and validates their submissions."""

    levels: List[Level] = field(default_factory=lambda: LEVELS)
    current_index: int = 0

    @property
    def current(self) -> Level:
        return self.levels[self.current_index]

    @property
    def is_finished(self) -> bool:
        return self.current_index >= len(self.levels)

    def is_key_allowed(self, key: int) -> bool:
        """Return True if this pygame key should be forwarded to the grid."""
        return key in self.current.allowed_keys()

    def validate(self, qc_grid: QuantumCircuitGrid) -> tuple[bool, str]:
        """Extract the player's circuit and compare against the goal state.

        Returns (success, message).  ``message`` is safe to render in the UI --
        it explains the outcome, and on failure includes the extraction error
        (if any) so the player has some hope of debugging.
        """
        try:
            qc = extract_circuit(qc_grid)
        except Exception as exc:  # noqa: BLE001 -- surface any grid issue to the UI
            return False, f"Circuit build error: {exc}"

        # No gates placed at all -- silently reject rather than misreport.
        if len(qc.data) == 0:
            return False, "Empty circuit -- place some gates first!"

        try:
            state = Statevector.from_instruction(qc)
        except Exception as exc:  # noqa: BLE001
            return False, f"Simulation error: {exc}"

        if state.equiv(self.current.goal_state):
            return True, f"Level {self.current.number} complete! {self.current.name}."
        return False, "Not quite -- the resulting state doesn't match the goal."

    def advance(self) -> bool:
        """Move to the next level.  Returns True on success, False when done."""
        self.current_index += 1
        return not self.is_finished

    def reset(self) -> None:
        self.current_index = 0
