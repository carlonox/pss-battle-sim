# ADR-002: Desktop shell for the battle UI

## Status
Accepted

## Date
2026-11-29

## Context

The battle view is already an HTML/JS visualizer: two ship grids, room
inspector, crew movement, beams and AI log. The Tkinter window only launches a
battle and opens that HTML. It is serviceable but dated, and it is not the
battle interface.

The project needs one main interface that can select a scenario and seed, run
the battle, show it and expose room AI. Reimplementing the canvas in a native
toolkit would duplicate the existing HTML renderer.

## Decision

Use `pywebview` as the desktop shell: it hosts the existing HTML visualizer in
a native Windows window using WebView2. The shell adds the scenario, data-cache,
game-data and seed form, pixyship attacker/defender URLs, a clickable layout
grid with room and crew AI editors, a draggable crew pool, and the generated
replay in an iframe. Keep the browser and Docker paths unchanged.

If native controls become a hard requirement, use PySide6/Qt and treat the
HTML renderer as a separate surface. Do not keep Tkinter as the long-term main
interface.

## Alternatives Considered

### PySide6 / Qt
- Pros: polished native widgets, strong desktop integration.
- Cons: the ship canvas, inspector and playback would need a second renderer.

### Electron / Tauri
- Pros: best fit for a web UI.
- Cons: a second runtime and toolchain for a local Python simulator.

### Flet
- Pros: Python-only, modern widgets.
- Cons: custom canvas and playback are less direct than the existing HTML.

### Keep Tkinter
- Pros: no new dependency.
- Cons: dated UX and a second UI layer that does not own the battle view.

## Consequences

- The desktop build gains the `pywebview` dependency; the engine and tests do
  not depend on it.
- The HTML visualizer remains the single battle renderer.
- WebView2 must be present on Windows (current Windows builds include it).
- The Docker/browser interface remains the portable fallback.
