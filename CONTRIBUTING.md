# Contributing

Thanks for helping with the Pixel Starships battle simulator. The project is
an offline, deterministic simulator: a change is useful when it makes a battle
more faithful to the client or makes the simulator easier to verify.

## Before you start

- Open an issue for a bug, a missing mechanic or a feature. Describe the
  scenario, seed and expected/actual result.
- For a large mechanic or balance change, discuss the approach in the issue
  first so two people do not implement the same thing twice.
- Keep pull requests small and focused. One concern per PR.

## Never commit

- `data/cache/` or full game client files.
- Extracted game assets, full copyrighted XML dumps or account data. The tiny
  hand-maintained files under `tests/fixtures/game/` are the only allowed XML
  fixtures; do not add more game data.
- Personal ship layouts, Steam/account identifiers, tokens or credentials.
- Generated output: `out/`, `build/`, `dist/`, screenshots or logs unless a
  maintainer explicitly asks for a small fixture.
- A real player's private scenario. Use the neutral fixtures in
  `scenarios/` and `tests/fixtures/`.

The public repository intentionally contains only neutral examples. The cache
is fetched locally and ignored by git.

## Setup

```bash
git clone https://github.com/carlonox/pss-battle-sim.git
cd pss-battle-sim
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
python -m pip install -e .
```

For the desktop shell only:

```bash
python -m pip install -e ".[desktop]"
```

The tests use the small fixtures under `tests/fixtures` and do not need the
game client:

```bash
python -m unittest discover -s tests -v
```

The suite currently has **140 tests** and also passes in
`python:3.11-slim`:

```bash
docker run --rm -v "$PWD:/workspace" -w /workspace \
  -e PYTHONPATH=src python:3.11-slim \
  python -m unittest discover -s tests -v
```

To run a battle locally:

```bash
python -m pss_sim.cli \
  --scenario scenarios/level5-smoke.json \
  --out out/local \
  --data-cache data/cache \
  --seed 12345
```

Start with `python -m pss_sim.desktop` for the editor and replay.

## Project map

- `src/pss_sim/` — engine, data adapters, AI, reports and visualizer.
- `scenarios/` — neutral smoke scenarios; no personal layouts.
- `tests/` — unit and regression tests, fixture catalogs.
- `docs/client-mechanics.md` — what is recovered from the client and what is
  provisional.
- `docs/sources.md` — source policy and evidence.

## Pull requests

1. Fork the repository and create a branch:
   `fix/short-description` or `feat/short-description`.
2. Keep the change focused. Update the README, scenario or docs when the
   behavior is user-visible.
3. Add a regression test for a bug fix or a new non-trivial mechanic. A visual
   change should include a short description of the replay frame and seed.
4. Run the full test command above.
5. Open a pull request against `main`. CI runs the same test suite. The
   maintainer reviews and merges; contributors do not need push access.

For mechanics, cite the evidence: game XML (`RoomDesigns.txt`,
`CraftDesigns.txt`, `MissileDesigns.txt`), a recovered client symbol or a
reproducible battle replay. If a value is still a guess, label it provisional
in code, in `docs/client-mechanics.md` and in the PR description.

Do not force-push a shared branch or rewrite history without maintainer
approval.

## Code and tests

- Python 3.11, standard library first.
- Keep new dependencies out unless they solve a concrete problem; explain the
  cost in the PR.
- Keep the simulator deterministic: seeded RNG, stable room ids and no
  wall-clock time in battle logic.
- Preserve error handling, validation at input boundaries and accessibility in
  the HTML UI.

## Security and privacy

Do not put secrets or personal data in an issue, a test, a scenario or a
screenshot. If a report needs private data, redact it first. For a security
issue, use GitHub's private security advisory instead of a public issue.

## License

The original simulator code is licensed under the Apache License 2.0; see
`LICENSE` and `NOTICE`. By opening a pull request you agree that your original
code contribution is licensed under the same terms. Do not contribute game
client assets, game artwork, account data or personal ship layouts. Pixel
Starships and its game assets remain the property of SavySoda and their
respective owners.
