"""QuantumCircuitPuzzleGame UI package.

Each submodule owns a single presentation concern. Nothing in ``ui/`` touches
the level definitions or Qiskit validation -- it only reads game state and
renders it. See individual modules for details:

    theme        design tokens (colours, fonts, spacing, radii, timings)
    layout       responsive rectangles derived from window size + level shape
    animations   tweens + easing functions + a global AnimationClock
    widgets      low-level drawing helpers (rounded rects, shadows, gradients)
    panel        rounded card container with title, icon and shadow
    button       animated push-button widget
    sidebar      right-hand sidebar composed of themed cards
    statusbar    slide-in notification banner
    gate_chips   colourful gate palette shown inside the sidebar
    circuit_view enhanced circuit renderer that reads qcge's model directly
    cursor       animated glowing cursor drawn on top of the circuit
    popups       level-complete popup with stars and XP
    particles    confetti + ambient background particle system
    background   full-screen animated background layer
    sound        SoundManager (architecture only, no audio assets)
"""
