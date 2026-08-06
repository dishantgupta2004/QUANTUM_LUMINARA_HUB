# QuantumCircuitPuzzleGame

A level-based Pygame puzzle inspired by [Human Resource Machine](https://tomorrowcorporation.com/humanresourcemachine),
but for **quantum computing**. Each level hands you an objective, a starting
state, and a **restricted palette of quantum gates**. Your job is to place the
gates on a circuit grid so that the resulting state matches the target.

Powered by:

- **[Pygame](https://www.pygame.org/)** for rendering and input.
- **[Qiskit](https://qiskit.org/)** for statevector simulation and equivalence
  checking.
- The in-repo **`qcge` (Quantum Circuit Game Engine)** for the interactive
  circuit grid, gate sprites, and keyboard bindings.

---

## Educational objective

The goal isn't just to teach the syntax of a specific SDK -- it's to build
intuition for how a small number of primitive gates compose into meaningful
quantum operations. By the end of the five starter levels the player will have
hands-on experience with:

| Concept | Level |
| --- | --- |
| Basis-state flips (`X` = quantum NOT) | 1 |
| Superposition via the Hadamard gate | 2 |
| Two-qubit entanglement (Bell state) | 3 |
| Multi-qubit entanglement (GHZ state) | 4 |
| Phase kickback -- the trick behind Deutsch-Jozsa and Shor | 5 |

Each level's sidebar displays a "Why it matters" note that connects the puzzle
back to the physics/algorithm it exemplifies.

---

## Requirements

- Python 3.10+
- `pygame >= 2.5`
- `qiskit >= 1.0`

From the repository root:

```bash
pip install pygame qiskit
```

## Running the game

From this folder:

```bash
cd Games/QuantumCircuitPuzzleGame
python main.py
```

`main.py` bootstraps `sys.path` so the sibling `qcge/` package is importable
regardless of your working directory. It also patches
`qcge.quantum_circuit.ASSETS_PATH` to an absolute path so gate sprites load
correctly.

---

## Controls

| Key | Action |
| --- | --- |
| **W A S D** | Move the circuit cursor (up/left/down/right) |
| **X** | Place a Pauli-X gate (if allowed) |
| **Y** | Place a Pauli-Y gate (if allowed) |
| **Z** | Place a Pauli-Z gate (if allowed) |
| **H** | Place a Hadamard gate (if allowed) |
| **C** | Cycle a *control qubit* onto the gate under the cursor. Each press moves the control to the next available wire; cycling past the last wire removes the control. |
| **Backspace** | Delete the gate under the cursor |
| **Delete** | Clear the entire circuit |
| **Enter** | Submit / validate the circuit against the goal state |
| **R** | Reset the current level (rebuild an empty grid) |
| **Esc** | Quit |
| Left-click "Submit (Enter)" | Same as pressing Enter |

If you press a gate key that isn't allowed on the current level, the status
bar tells you and the gate is not placed.

---

## How validation works

1. When you press **Enter** (or click **Submit**), the game reads the current
   grid via `qc_grid.qc_grid_model.nodes` and rebuilds a `qiskit.QuantumCircuit`
   (see `level_manager.extract_circuit`).
2. The circuit is simulated with
   `qiskit.quantum_info.Statevector.from_instruction(qc)`.
3. The result is compared to the level's target with
   `state.equiv(goal_state)` -- equality **up to a global phase**, which is the
   physically meaningful notion of "same quantum state".
4. On success, the sidebar shows a green message and, after a short pause,
   loads the next level's fresh grid.

Goal states are themselves defined by tiny Qiskit "reference solution"
circuits (see the private helpers in `level_manager.py`), which keeps the
level definitions readable and guarantees Qiskit's little-endian ordering is
respected.

---

## Levels shipped

| # | Name | Start | Goal | Allowed Gates |
| - | ---- | ----- | ---- | ------------- |
| 1 | The Bit Flip | \|0> | \|1> | `X` |
| 2 | Superposition | \|0> | (\|0> + \|1>) / sqrt(2) | `H` |
| 3 | The Bell State | \|00> | (\|00> + \|11>) / sqrt(2) | `H`, `X`, `CTRL` |
| 4 | The GHZ State | \|000> | (\|000> + \|111>) / sqrt(2) | `H`, `X`, `CTRL` |
| 5 | Phase Kickback | \|00> | (\|00> - \|01> - \|10> + \|11>) / 2 = \|-> tensor \|-> | `H`, `X`, `CTRL` |

### Reference solutions (spoilers)

<details>
<summary>Click to reveal</summary>

- **Level 1:** `X` on wire 0.
- **Level 2:** `H` on wire 0.
- **Level 3:** `H` on wire 0, then `X` on wire 1 and `C` to attach a control from wire 0 (i.e. CNOT with control q0, target q1).
- **Level 4:** `H` on wire 0, `CX(q0->q1)`, `CX(q1->q2)`. (Place the second X on wire 2 and press `C` twice to move the control from q0 to q1.)
- **Level 5:** `X` on wire 1 (prepare ancilla \|1>), `H` on both wires (data goes to \|+>, ancilla to \|->), then `CX(q0->q1)` -- the kickback turns \|+> into \|->.

</details>

---

## Adding new levels

Levels live in the `LEVELS` list at the bottom of `level_manager.py`. To add
one, append a `Level(...)` dataclass instance:

```python
Level(
    number=6,
    name="Your level name",
    description="Short instruction shown in the sidebar.",
    num_qubits=2,
    num_columns=6,
    allowed_gates=["H", "X", "CTRL"],   # keys from GATE_TO_KEYS
    goal_state=_state_from(2, lambda qc: (qc.h(0), qc.cx(0, 1))),
    goal_display="(|00> + |11>) / sqrt(2)",
    lesson="A one-liner that connects this puzzle to a real concept.",
),
```

Guidelines:

- Prefer defining the target via a small Qiskit solution circuit
  (`_state_from(...)`); it's more readable than raw amplitudes and matches
  Qiskit's little-endian ordering automatically.
- `allowed_gates` accepts the string keys in `GATE_TO_KEYS`
  (`"X"`, `"Y"`, `"Z"`, `"H"`, `"CTRL"`, plus rotation variants). The union
  of their pygame keys plus the always-on `NAVIGATION_KEYS` is what the
  player can press.
- Pick `num_columns` generously -- extra empty columns don't affect the goal
  (they compile to no-ops), but a too-narrow grid can lock the player out of
  a valid solution.

---

## File map

```
Games/QuantumCircuitPuzzleGame/
  main.py            # entry point: window, event loop, glue
  level_manager.py   # Level dataclass, LEVELS list, LevelManager, extract_circuit
  qcge_patches.py    # local runtime fix for qcge's controlled-X render typo
  README.md          # this file
  ui/
    __init__.py
    theme.py         # colours, fonts, spacing, radii, timings
    layout.py        # responsive rectangles for sidebar / circuit / statusbar
    animations.py    # Tween / Pulse / Fade + easing functions
    widgets.py       # rounded rects, shadows, glows, gradients, icons
    panel.py         # Card container with title + icon + shadow
    button.py        # animated push-button with hover / press / glow
    sidebar.py       # composed sidebar (header + objective/target/gates/lesson cards)
    statusbar.py     # bottom bar with slide-in notification banner
    gate_chips.py    # colourful gate palette chips with tooltips + disabled state
    circuit_view.py  # enhanced circuit renderer reading qcge's model directly
    cursor.py        # animated glowing cursor with pulse + corner reticle
    popups.py        # level-complete + game-complete celebratory popups
    particles.py     # ConfettiSystem + AmbientParticles
    background.py    # animated gradient + aurora + starfield backdrop
    sound.py         # SoundManager architecture (no audio assets bundled)
```

---

## Known engine caveats

The shared `qcge` engine in the repository root has a couple of typos on its
multi-qubit code paths:

- `QuantumCircuitGridGate.load_gate` references `node.ctrl_a` / `node.ctrl_b`
  instead of `first_ctrl` / `second_ctrl` when drawing a CNOT.
- `QuantumCircuitGridModel.create_quantum_circuit` uses `self.first_ctrl` and
  a misspelled `frist_ctrl` when building controlled gates.
- `handle_input_ctrl` / `handle_input_move_ctrl` never actually attach the
  control to the target node.

This game works around all of the above **without modifying qcge**:

- `qcge_patches.apply()` (called once at startup) monkey-patches
  `load_gate` with a fixed version.
- `level_manager.extract_circuit` reads `qc_grid.qc_grid_model.nodes`
  directly, so it never goes through the buggy upstream extractor.
- The `C` key is intercepted in `main.py` and routed to
  `cycle_control_on_current_node`, which writes to `qc_grid_model` in a way
  the rest of the engine understands.

If those bugs get fixed upstream, `qcge_patches.py` and the C-key intercept
can be deleted without further changes.
