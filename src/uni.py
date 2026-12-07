import json
import pennylane as qp
import pennylane.numpy as np

# The unitary sizes your circuit is graded on, and the wire budget.
TEST_SIZES = (2, 3, 4, 5)
MAX_TOTAL_WIRES = 8
# The grader has to finish inside the challenge platform's time limit, so a decomposed
# circuit may hold at most this many gates, which is more than a good solution should need.
MAX_GATES = 100_000

ATOL = 1e-8
GRADES = {"Bronze": 5.0, "Silver": 20.0, "Gold": 60.0}  # minimum saving at TEST_SIZES[-1]

# ---------------------------------------------------------------------------------------
# The cost model. You do not need to change any of this, but read it: it is the scoring.
#
# 1. Your circuit is decomposed with qp.decompose into the gate set below.
#
# 2. Every surviving gate must be one of these exact PennyLane classes. Anything else, a
#    subclass, a look-alike with a borrowed name, or an operator with no decomposition,
#    is rejected rather than charged.
#
# 3. Each gate is charged in T-gate equivalents: a rotation 44, a T gate 1, the rest 0.
#
# 4. Qubits are charged too. Every wire beyond the n data wires multiplies the whole cost
#    by AUX_WIRE_FACTOR. A circuit on more than MAX_TOTAL_WIRES wires is rejected without
#    being simulated.
# ---------------------------------------------------------------------------------------
GATE_COSTS = {
    qp.RX: 44, qp.RY: 44, qp.RZ: 44,  
    qp.T: 1,
    qp.S: 0, qp.Hadamard: 0, qp.PauliX: 0, qp.PauliY: 0, qp.PauliZ: 0,
    qp.CNOT: 0, qp.GlobalPhase: 0,
}
TARGET_GATE_SET = {"RX", "RY", "RZ", "T", "S", "H", "X", "Y", "Z", "CNOT", "GlobalPhase"}
ROTATION_COST = 44
AUX_WIRE_FACTOR = 2


class IllegalGateError(ValueError):
    """Raised when a decomposed circuit contains a gate outside the cost model."""


def compile_circuit(circuit, u_mat):
    """Decomposes `circuit(u_mat)` into the target gate set and checks every gate.

    Returns:
        qp.tape.QuantumScript: the decomposed circuit, which is what is charged and
            what is simulated.
    """
    tape = qp.tape.make_qscript(circuit)(u_mat)
    (decomposed,), _ = qp.decompose(tape, gate_set=TARGET_GATE_SET)
    for op in decomposed.operations:
        if type(op) not in GATE_COSTS:
            raise IllegalGateError(
                f"{type(op).__name__} on wires {list(op.wires)} is not in the gate set. Only "
                "the exact PennyLane classes RX, RY, RZ, T, S, H, X, Y, Z, CNOT and "
                "GlobalPhase are accepted after decomposition; subclasses and custom "
                "operators are rejected, whatever they are called."
            )
    return decomposed


def wire_usage(tape, num_qubits):
    """(total wires, auxiliary wires) used by a tape whose data wires are 0 to num_qubits-1."""
    data = set(range(num_qubits))
    used = set(tape.wires.tolist())
    return len(used | data), len(used - data)


def tape_cost(tape, num_qubits):
    """The T-gate-equivalent cost of an already compiled tape, (44 N_rot + N_T) * 2**N_aux.
    A tape on more than MAX_TOTAL_WIRES wires is not charged: the grader rejects it."""
    gates = sum(GATE_COSTS[type(op)] for op in tape.operations)
    _, aux_wires = wire_usage(tape, num_qubits)
    return int(gates * AUX_WIRE_FACTOR ** aux_wires)


def cost_of(circuit, u_mat):
    """The T-gate-equivalent cost of `circuit(u_mat)`. Call this on your own circuit."""
    num_qubits = int(round(np.log2(len(u_mat))))
    return tape_cost(compile_circuit(circuit, u_mat), num_qubits)


def _plain(array):
    """A plain NumPy array, without pennylane.numpy's autodiff bookkeeping (faster)."""
    array = np.array(array, dtype=complex, requires_grad=False)
    return array.unwrap() if hasattr(array, "unwrap") else array


_FIXED_GATES = {
    qp.T: _plain([[1, 0], [0, np.exp(1j * np.pi / 4)]]),
    qp.S: _plain([[1, 0], [0, 1j]]),
    qp.Hadamard: _plain([[2 ** -0.5, 2 ** -0.5], [2 ** -0.5, -(2 ** -0.5)]]),
    qp.PauliX: _plain([[0, 1], [1, 0]]),
    qp.PauliY: _plain([[0, -1j], [1j, 0]]),
    qp.PauliZ: _plain([[1, 0], [0, -1]]),
    qp.CNOT: _plain([[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 0, 1], [0, 0, 1, 0]]),
}


def _gate_matrix(op):
    """The grader's own matrix for each gate. Gates are never asked for their matrices."""
    kind = type(op)
    if kind in (qp.RX, qp.RY, qp.RZ):
        half = float(op.data[0]) / 2
        c, s = float(np.cos(half)), float(np.sin(half))
        if kind is qp.RX:
            return _plain([[c, -1j * s], [-1j * s, c]])
        if kind is qp.RY:
            return _plain([[c, -s], [s, c]])
        return _plain([[complex(c, -s), 0], [0, complex(c, s)]])
    return _FIXED_GATES[kind]


def tape_matrix(tape, num_qubits):
    """The matrix a compiled tape implements on wires 0 to num_qubits-1, every other
    wire starting in |0>. Simulated with the grader's own gate matrices.

    Runs of single-qubit gates on a wire are multiplied together before they are applied,
    and a CNOT is applied as a swap of two slices, which keeps grading fast."""
    order = list(range(num_qubits)) + sorted(
        (w for w in tape.wires.tolist() if w not in range(num_qubits)), key=str
    )
    position = {wire: k for k, wire in enumerate(order)}
    dim = 2 ** num_qubits
    states = _plain(np.zeros((dim,) + (2,) * len(order)))
    for column in range(dim):
        bits = [(column >> (num_qubits - 1 - k)) & 1 for k in range(num_qubits)]
        states[(column, *bits) + (0,) * (len(order) - num_qubits)] = 1.0
    every = [slice(None)] * states.ndim

    def axis_slice(fixed):
        index = list(every)
        for axis, value in fixed.items():
            index[axis] = value
        return tuple(index)

    def apply_single(gate, axis):
        zero, one = states[axis_slice({axis: 0})], states[axis_slice({axis: 1})]
        new_zero = gate[0, 0] * zero + gate[0, 1] * one
        one *= gate[1, 1]
        one += gate[1, 0] * zero
        zero[...] = new_zero

    pending = {}  # wire -> product of the single-qubit gates not applied yet

    def flush(wire):
        gate = pending.pop(wire, None)
        if gate is not None:
            apply_single(gate, 1 + position[wire])

    phase = 1.0 + 0j
    for op in tape.operations:
        kind = type(op)
        if kind is qp.GlobalPhase:
            phase *= complex(np.exp(-1j * float(op.data[0])))
            continue
        wires = op.wires.tolist()
        if len(wires) == 1:
            gate = _gate_matrix(op)
            pending[wires[0]] = gate @ pending[wires[0]] if wires[0] in pending else gate
            continue
        for wire in wires:
            flush(wire)
        axes = [1 + position[w] for w in wires]
        if kind is qp.CNOT:
            low = axis_slice({axes[0]: 1, axes[1]: 0})
            high = axis_slice({axes[0]: 1, axes[1]: 1})
            swapped = states[low].copy()
            states[low] = states[high]
            states[high] = swapped
        else:
            gate = _gate_matrix(op).reshape((2,) * (2 * len(axes)))
            states = np.tensordot(gate, states, axes=(list(range(len(axes), 2 * len(axes))), axes))
            states = np.moveaxis(states, list(range(len(axes))), axes)
    for wire in list(pending):
        flush(wire)
    kept = states.reshape(dim, dim, -1)[:, :, 0]
    return np.array(phase * kept.T, requires_grad=False)


def circuit_matrix(circuit, u_mat):
    """The matrix of `circuit(u_mat)` on wires 0 to n-1, every other wire starting in |0>."""
    num_qubits = int(round(np.log2(len(u_mat))))
    return tape_matrix(compile_circuit(circuit, u_mat), num_qubits)


def baseline_cost(num_qubits):
    """The cost of the 2006 Shannon-decomposition baseline, 44 * (21/16 * 4**n - 3 * 2**(n-1))."""
    return ROTATION_COST * ((21 * 4 ** num_qubits) // 16 - 3 * 2 ** (num_qubits - 1))


def haar_unitary(num_qubits, seed):
    """A Haar-random unitary of dimension 2**num_qubits. You do not need to change this."""
    rng = np.random.default_rng(seed)
    dim = 2 ** num_qubits
    ginibre = (rng.normal(size=(dim, dim)) + 1j * rng.normal(size=(dim, dim))) / np.sqrt(2)
    q_mat, r_mat = np.linalg.qr(ginibre)
    diagonal = np.diag(r_mat)
    return np.array(q_mat * (diagonal / np.abs(diagonal)), requires_grad=False)


# Two pieces of linear algebra you are given. You do not need to change these.
_TOL = 1e-8
_MIXERS = (0.6180339887498949, 1.3027756377319946, 0.2360679774997896, 2.7320508075688772)


def diagonalize_unitary(d_mat):
    """Eigendecomposes a unitary in an orthonormal basis. Returns (v_mat, phases) with

        d_mat == v_mat @ diag(exp(1j * phases)) @ v_mat.conj().T
    """
    herm = d_mat + d_mat.conj().T
    skew = -1j * (d_mat - d_mat.conj().T)
    # herm and skew are Hermitian and commute with d_mat, so an eigenbasis of a generic
    # real combination of the two is an orthonormal eigenbasis of d_mat itself.
    best = None
    for mixer in _MIXERS:
        _, v_mat = np.linalg.eigh(herm + mixer * skew)
        rotated = v_mat.conj().T @ d_mat @ v_mat
        residual = np.abs(rotated - np.diag(np.diag(rotated))).max()
        if best is None or residual < best[0]:
            best = (residual, v_mat, np.angle(np.diag(rotated)))
        if residual < 1e-13:
            break
    return best[1], best[2]


def cs_decomposition(u_mat):
    """Cosine-sine decomposition of a unitary of even dimension 2m. Returns
    (l_0, l_1, theta, r_0, r_1) such that, in m x m blocks,

        u_mat == [[l_0, 0], [0, l_1]] @ [[C, -S], [S, C]] @ [[r_0, 0], [0, r_1]]

    with C = diag(cos(theta)) and S = diag(sin(theta)).
    """
    half = len(u_mat) // 2
    u_00, u_01 = u_mat[:half, :half], u_mat[:half, half:]
    u_10, u_11 = u_mat[half:, :half], u_mat[half:, half:]
    l_0, cosines, r_0 = np.linalg.svd(u_00)
    lower = u_10 @ r_0.conj().T
    sines = np.linalg.norm(lower, axis=0)
    theta = np.arctan2(sines, cosines)
    big_s, big_c = sines > _TOL, cosines > _TOL
    l_1 = _complete_basis(lower / np.where(big_s, sines, 1.0), big_s)
    r_1 = np.where(
        big_s[:, None],
        -(l_0.conj().T @ u_01) / np.where(big_s, sines, 1.0)[:, None],
        (l_1.conj().T @ u_11) / np.where(big_c, cosines, 1.0)[:, None],
    )
    # l_1 and r_1 come from dividing by small sines, so they drift from unitarity; snap
    # each to the nearest unitary so the drift is not amplified by a deep recursion.
    return l_0, _nearest_unitary(l_1), theta, r_0, _nearest_unitary(r_1)


def _nearest_unitary(mat):
    """The unitary closest to `mat` in Frobenius norm (its polar factor)."""
    left, _, right = np.linalg.svd(mat)
    return left @ right


def _complete_basis(partial, mask):
    """Fills the columns of `partial` where `mask` is False with an orthonormal completion."""
    missing = int((~mask).sum())
    if missing == 0:
        return partial
    good = partial[:, mask]
    extra, _, _ = np.linalg.svd(np.eye(len(partial)) - good @ good.conj().T)
    out = np.array(partial, dtype=complex)
    out[:, ~mask] = extra[:, :missing]
    return out


def submission_circ(u_mat):
    """Queues a circuit equal to u_mat to within ATOL, global phase included, at low cost.

    Args:
        u_mat (np.ndarray): A 2**n x 2**n unitary matrix, with n in TEST_SIZES. It is
            Haar-random, so you may assume no special structure whatsoever.

    Returns:
        None. The gates you queue on wires 0 to n-1 are the answer. Auxiliary wires are
        allowed, up to MAX_TOTAL_WIRES in total, but each one doubles your cost.
    """
    # Method: a quantum Shannon decomposition that wastes no rotations.
    #
    # 1. Cosine-sine split on a "top" qubit, then demultiplex both block-diagonal halves:
    #       U = (I x A2) D_l (I x A1) . CS . (I x B2) D_r (I x B1),
    #    four (k-1)-qubit unitaries and three multiplexed rotations (2**(k-1) each).
    # 2. Every sub-unitary except the last one is synthesised only up to a diagonal
    #    (B = diag(d) B'). The diagonal commutes with D_r, CS and D_l, so it is folded into
    #    the next sub-unitary for free. Only the final one of each level is done exactly.
    # 3. A block that is itself only needed up to a diagonal (mode "L") gets one more free
    #    relative phase F between its two halves. F is chosen by a small root-finding
    #    problem so that the left demultiplexing diagonal becomes a FIXED gate K made of
    #    S, T (and one rotation when the block has 4 qubits) instead of 2**(k-1) rotations.
    #    If no F exists for one choice of top qubit, another qubit is tried as the top.
    #
    # Rotation count: 15, 63, 255 for 2, 3, 4 qubits (the 4**n - 1 parameter minimum) and
    # 1026 at 5 qubits, plus fewer than 20 T gates. No auxiliary wires.
    import numpy as onp

    u = onp.array(u_mat, dtype=complex)
    n = int(round(onp.log2(len(u))))
    gates = []  # (name, wires, angle), queued at the end
    rng = onp.random.default_rng(2024)

    def rz(t):
        return onp.array([[onp.exp(-0.5j * t), 0], [0, onp.exp(0.5j * t)]])

    def ry(t):
        c, s = onp.cos(t / 2), onp.sin(t / 2)
        return onp.array([[c, -s], [s, c]], dtype=complex)

    def multiplexed(kind, target, controls, angles):
        """Rotation `kind` on `target` by angles[j] when the controls are in state |j>
        (controls[0] is the most significant bit). Gray-code form: 2**k rotations."""
        k = len(controls)
        size = 2 ** k
        gray = [i ^ (i >> 1) for i in range(size)]
        signs = onp.array([[(-1) ** bin(gray[i] & j).count("1") for j in range(size)]
                           for i in range(size)], dtype=float)
        alphas = signs @ onp.asarray(angles, dtype=float) / size
        for i in range(size):
            gates.append((kind, [target], float(alphas[i])))
            bit = (gray[i] ^ gray[(i + 1) % size]).bit_length() - 1
            gates.append(("CNOT", [controls[k - 1 - bit], target], None))

    def zyz(v):
        """v == e^{i alpha} RZ(a) RY(b) RZ(c); returns (a, b, c)."""
        v = v / onp.sqrt(onp.linalg.det(v))
        b = 2 * onp.arctan2(abs(v[1, 0]), abs(v[0, 0]))
        s_ac = 2 * onp.angle(v[1, 1]) if abs(v[1, 1]) > 1e-12 else 0.0
        d_ac = 2 * onp.angle(v[1, 0]) if abs(v[1, 0]) > 1e-12 else 0.0
        return (s_ac + d_ac) / 2, b, (s_ac - d_ac) / 2

    def demux(x1, x2):
        """x1 (+) x2 == (I x a) (D (+) D^dag) (I x w), D = e^{i delta}; returns (a, delta, w)."""
        a, phases = diagonalize_unitary(x1 @ x2.conj().T)
        delta = phases / 2
        w = onp.exp(1j * delta)[:, None] * (a.conj().T @ x2)
        return a, delta, w

    # The fixed gate K. Each term is diag(1, e^{i phi}) applied to the parity
    # (top XOR lower bit `idx`), so K1 (top = 0) carries e^{i phi x} and
    # K2 (top = 1) carries e^{i phi (1 - x)}. Lambda = K1 K2^dag then has eigenphases
    # sum phi (2 x - 1): the 2**k distinct roots of x**(2**k) = -1.
    term_phases = {1: [onp.pi / 2], 2: [onp.pi / 4, onp.pi / 2],
                   3: [onp.pi / 8, onp.pi / 4, onp.pi / 2]}

    def k_tables(k):
        states = onp.arange(2 ** k)
        k1 = onp.zeros(2 ** k)
        lam = onp.zeros(2 ** k)
        for idx, phi in enumerate(term_phases[k]):
            bits = (states >> idx) & 1
            k1 += phi * bits
            lam += phi * (2 * bits - 1)
        return onp.exp(1j * k1), onp.exp(1j * lam)

    def emit_k(top, lower):
        k = len(lower)
        for idx, phi in enumerate(term_phases[k]):
            wire = lower[k - 1 - idx]
            gates.append(("CNOT", [wire, top], None))
            if onp.isclose(phi, onp.pi / 2):
                gates.append(("S", [top], None))
            elif onp.isclose(phi, onp.pi / 4):
                gates.append(("T", [top], None))
            else:  # RZ(phi) = e^{-i phi/2} diag(1, e^{i phi}); the phase is global
                gates.append(("RZ", [top], float(phi)))
            gates.append(("CNOT", [wire, top], None))

    def relative_phase(m_mat, lam):
        """Diagonal phases f with spec(m_mat diag(e^{i f})) == lam, or None if none found."""
        size = len(lam)
        if size == 2:  # closed form: trace 0 and determinant lam0 * lam1
            sigma = onp.angle(lam[0] * lam[1] / onp.linalg.det(m_mat))
            if abs(m_mat[0, 0]) < 1e-12:
                return onp.array([sigma / 2, sigma / 2])
            dlt = onp.angle(-m_mat[1, 1] / m_mat[0, 0])
            f = onp.array([(sigma + dlt) / 2, (sigma - dlt) / 2])
        else:
            if onp.max(abs(onp.diag(m_mat))) > 0.5 * onp.sum(abs(onp.diag(m_mat))):
                return None  # trace(m_mat F) can never vanish
            targets = onp.array([onp.sum(lam ** p) for p in range(1, size + 1)])

            def residual(phases):
                x = m_mat * onp.exp(1j * phases)[None, :]
                powers, cur = [], onp.eye(size, dtype=complex)
                for _ in range(size):
                    cur = cur @ x
                    powers.append(cur)
                return onp.array([onp.trace(pw) for pw in powers]) - targets, powers

            f = None
            for attempt in range(12):
                g = rng.uniform(0, 2 * onp.pi, size) if attempt else onp.zeros(size)
                res, powers = residual(g)
                err, damp = onp.linalg.norm(res), 1e-3
                for _ in range(60):
                    if err < 1e-13:
                        break
                    jac = onp.array([1j * (p + 1) * onp.diag(powers[p]) for p in range(size)])
                    jr = onp.vstack([jac.real, jac.imag])
                    rr = onp.concatenate([res.real, res.imag])
                    jtj, jtr = jr.T @ jr, jr.T @ rr
                    while damp < 1e8:
                        step = onp.linalg.solve(jtj + damp * onp.eye(size), -jtr)
                        res2, powers2 = residual(g + step)
                        if onp.linalg.norm(res2) < err:
                            break
                        damp *= 10
                    if damp >= 1e8:
                        break
                    g, res, powers = g + step, res2, powers2
                    err, damp = onp.linalg.norm(res), max(damp / 10, 1e-12)
                if err < 1e-13:
                    f = g
                    break
            if f is None:
                return None
        x = m_mat * onp.exp(1j * f)[None, :]
        if onp.max(abs(onp.sort(onp.angle(onp.linalg.eigvals(x))) -
                       onp.sort(onp.angle(lam)))) > 1e-9:
            return None
        return f

    def permute(v, perm):
        """v with its qubit axes reordered so that new qubit a is old qubit perm[a]."""
        k = len(perm)
        t = v.reshape((2,) * (2 * k)).transpose(list(perm) + [k + p for p in perm])
        return t.reshape(2 ** k, 2 ** k)

    def synth(v, qubits, mode):
        """mode "F": emit v exactly, up to global phase.
        mode "L": emit v' with v == diag(delta) v'; return delta."""
        k = len(qubits)
        if k == 1:
            a, b, c = zyz(v)
            gates.append(("RZ", [qubits[0]], float(c)))
            gates.append(("RY", [qubits[0]], float(b)))
            if mode == "F":
                gates.append(("RZ", [qubits[0]], float(a)))
                return None
            return onp.diag(v @ (ry(b) @ rz(c)).conj().T)

        # Pick the top qubit. In mode "L" it must admit the fixed gate K.
        plan = None
        if mode == "L" and k - 1 in term_phases:
            k_1, lam = k_tables(k - 1)
            for c in range(k):
                perm = [c] + [p for p in range(k) if p != c]
                vp = permute(v, perm)
                parts = cs_decomposition(vp)
                f = relative_phase(parts[0] @ parts[1].conj().T, lam)
                if f is not None:
                    plan = (perm, vp, parts, f)
                    break
        if plan is None:
            perm = list(range(k))
            plan = (perm, v, cs_decomposition(v), None)
        perm, vp, (l_0, l_1, theta, r_0, r_1), f = plan
        qs = [qubits[p] for p in perm]
        top, lower = qs[0], qs[1:]

        # Right half: (I x B2) D_r (I x B1), then the cosine-sine multiplexed RY.
        b2, delta_r, b1 = demux(r_0, r_1)
        d1 = synth(b1, lower, "L")
        multiplexed("RZ", top, lower, -2 * delta_r)
        d2 = synth(b2 * d1[None, :], lower, "L")
        multiplexed("RY", top, lower, 2 * theta)
        x1, x2 = l_0 * d2[None, :], l_1 * d2[None, :]  # d2 commutes through CS

        if f is not None:
            # x1 (+) x2 == (I (+) F) (I x A) K (I x B), with A from eig(x1 x2^dag F).
            vecs, phases = diagonalize_unitary((x1 @ x2.conj().T) * onp.exp(1j * f)[None, :])
            eig = onp.exp(1j * phases)
            a_mat = vecs[:, [int(onp.argmin(abs(eig - val))) for val in lam]]
            b_mat = k_1.conj()[:, None] * (a_mat.conj().T @ x1)
            d3 = synth(b_mat, lower, "L")
            emit_k(top, lower)
            d4 = synth(a_mat * d3[None, :], lower, "L")
            delta = onp.concatenate([d4, onp.exp(1j * f) * d4])
        else:
            a2, delta_l, a1 = demux(x1, x2)
            d3 = synth(a1, lower, "L")
            multiplexed("RZ", top, lower, -2 * delta_l)
            if mode == "F":
                synth(a2 * d3[None, :], lower, "F")
                return None
            d4 = synth(a2 * d3[None, :], lower, "L")
            delta = onp.concatenate([d4, d4])
        inverse = onp.argsort(perm)
        return delta.reshape((2,) * k).transpose(inverse).reshape(-1)

    synth(u, list(range(n)), "F")

    # Exact global phase, from the circuit's own matrix.
    fixed = {"T": onp.diag([1, onp.exp(0.25j * onp.pi)]), "S": onp.diag([1, 1j])}
    mat = onp.eye(2 ** n, dtype=complex).reshape((2,) * n + (2 ** n,))
    for name, wires, angle in gates:
        if name == "CNOT":
            c, t = wires
            index = [slice(None)] * (n + 1)
            index[c] = 1
            mat[tuple(index)] = onp.flip(mat[tuple(index)], axis=t - (t > c))
        else:
            g = rz(angle) if name == "RZ" else ry(angle) if name == "RY" else fixed[name]
            mat = onp.moveaxis(onp.tensordot(g, mat, axes=([1], [wires[0]])), 0, wires[0])
    mat = mat.reshape(2 ** n, 2 ** n)
    phase = onp.angle(onp.trace(mat.conj().T @ u))

    ops = {"RZ": qp.RZ, "RY": qp.RY, "T": qp.T, "S": qp.S, "CNOT": qp.CNOT}
    for name, wires, angle in gates:
        if angle is None:
            ops[name](wires=wires)
        else:
            ops[name](angle, wires=wires)
    qp.GlobalPhase(-phase)


# These functions are responsible for testing the solution.
def _measure(seed, num_samples):
    """Mean cost and auxiliary wires per size, and the largest error. Raises ValueError on
    a circuit the grader cannot accept (illegal gate, too many gates, too many wires)."""
    costs, aux_by_size, max_error = [], [], 0.0
    for num_qubits in TEST_SIZES:
        total, size_aux = 0, 0
        for sample in range(num_samples):
            sample_seed = seed + 1000 * num_qubits + sample
            try:
                tape = compile_circuit(submission_circ, haar_unitary(num_qubits, sample_seed))
            except IllegalGateError as exc:
                raise ValueError(f"Illegal gate. {exc}") from None
            if len(tape.operations) > MAX_GATES:
                raise ValueError(
                    f"Too many gates: {len(tape.operations):,} at {num_qubits} qubits, and "
                    f"the limit is {MAX_GATES:,}."
                )
            total_wires, aux_wires = wire_usage(tape, num_qubits)
            if total_wires > MAX_TOTAL_WIRES:  # rejected, and never simulated
                raise ValueError(
                    f"Too many wires: {total_wires} at {num_qubits} qubits, and the limit is "
                    f"{MAX_TOTAL_WIRES}."
                )
            size_aux = max(size_aux, aux_wires)
            total += tape_cost(tape, num_qubits)
            u_mat = haar_unitary(num_qubits, sample_seed)
            matrix = tape_matrix(tape, num_qubits)
            if not np.all(np.isfinite(matrix)):
                raise ValueError(
                    f"Not accurate: the matrix of your circuit at {num_qubits} qubits has NaN "
                    "or infinite entries. Check your rotation angles."
                )
            max_error = max(max_error, float(np.abs(matrix - u_mat).max()))
        costs.append(total / num_samples)
        aux_by_size.append(size_aux)
    return costs, aux_by_size, max_error


def _percent(value):
    """A percentage rounded down to one decimal, so the display never overstates a saving."""
    return f"{np.floor(10 * value) / 10:.1f}%"


def _shown(saving, cost, base):
    """A saving for display; a circuit at or past twice the baseline shows its multiple."""
    return _percent(saving) if saving > -100 else f"none, {cost / base:.1f}x the baseline"


def run(test_case_input: str) -> str:
    seed, num_samples = json.loads(test_case_input)
    try:
        costs, aux_by_size, max_error = _measure(seed, num_samples)
    except ValueError as exc:
        return json.dumps({"grade": "None", "reason": str(exc)})

    baseline = [baseline_cost(n) for n in TEST_SIZES]
    savings = [100 * (1 - c / b) for c, b in zip(costs, baseline)]
    saving = savings[-1]
    over = [(n, c, b, a) for n, c, b, a in zip(TEST_SIZES, costs, baseline, aux_by_size)
            if c > b]
    shrinks = [i for i in range(1, len(TEST_SIZES)) if savings[i] < savings[i - 1] - 1e-9]
    if max_error > ATOL:
        reason = (f"Not accurate: the largest entrywise error is {max_error:.1e}, above "
                  f"{ATOL:.0e}. Check the global phase, and that every auxiliary wire comes "
                  "back to |0>.")
    elif over:
        n, c, b, a = over[0]
        reason = f"Over the baseline at {n} qubits: cost {c:,.0f} against {b:,}."
        if a:
            reason += f" Your {a} auxiliary wire(s) multiply the cost by {AUX_WIRE_FACTOR ** a}."
    elif shrinks:
        i = shrinks[0]
        small, large = TEST_SIZES[i - 1], TEST_SIZES[i]
        reason = (f"Does not scale: you save {savings[i - 1]:.2f}% at {small} qubits but only "
                  f"{savings[i]:.2f}% at {large}. Your cost grows by a factor of "
                  f"{costs[i] / costs[i - 1]:.3f} from {small} to {large} qubits, and the "
                  f"baseline's by {baseline[i] / baseline[i - 1]:.3f}.")
    else:
        reason = None

    valid = reason is None
    reached = [g for g, need in GRADES.items() if valid and saving >= need]
    grade = max(reached, key=GRADES.get) if reached else "None"
    if valid and not reached:
        reason = (f"Valid, but below Bronze: it saves {_percent(saving)} against the baseline "
                  f"at {TEST_SIZES[-1]} qubits.")
    report = {"grade": grade}
    if reason:
        report["reason"] = reason
    accurate = max_error <= ATOL
    report["saving_at_%d_qubits" % TEST_SIZES[-1]] = (
        _shown(saving, costs[-1], baseline[-1]) if accurate
        else "not graded, the circuit is not accurate"
    )
    better = [(g, need) for g, need in GRADES.items() if need > saving]
    if better and valid:
        nxt, need = min(better, key=lambda item: item[1])
        report["next_grade"] = f"{nxt} needs {need:g}%"
    if accurate:
        report["saving_by_size"] = [_shown(s, c, b) for s, c, b in zip(savings, costs, baseline)]
    report["cost"] = [round(c, 1) if c % 1 else int(c) for c in costs]
    report["baseline"] = baseline
    report["max_error"] = f"{max_error:.1e}"
    report["aux_wires"] = max(aux_by_size)
    return json.dumps(report)


def check(solution_output: str, expected_output: str) -> None:
    report = json.loads(solution_output)
    required = json.loads(expected_output)["required_grade"]
    ranks = {"None": -1, **{g: i for i, g in enumerate(sorted(GRADES, key=GRADES.get))}}
    grade = report["grade"]
    if grade == "None":
        raise AssertionError(f"{required} needed, and your circuit has no grade. "
                             + report["reason"])
    key = "saving_at_%d_qubits" % TEST_SIZES[-1]
    assert ranks[grade] >= ranks[required], (
        f"{required} needed, you reached {grade}: you save {report[key]} against the "
        f"baseline at {TEST_SIZES[-1]} qubits, and {required} needs {GRADES[required]:g}%."
    )


# These are the public test cases
test_cases = [
    ('[2026, 2]', '{"required_grade": "Gold"}'),
    ('[7, 2]', '{"required_grade": "Gold"}')
]

# This will run the public test cases locally
for i, (input_, expected_output) in enumerate(test_cases):
    print(f"Running test case {i} with input '{input_}'...")

    try:
        output = run(input_)

    except Exception as exc:
        print(f"Runtime Error. {exc}")

    else:
        if message := check(output, expected_output):
            print(f"Wrong Answer. Have: '{output}'. Want: '{expected_output}'.")

        else:
            print("Correct!")