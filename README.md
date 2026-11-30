# PSS Battle Simulator

Offline deterministic battle simulator for Pixel Starships.

The simulator parses two ship designs from the pixyship builder, runs a frame-based battle using the game's rooms, crew, weapons and AI scripts, and produces a result that can be compared with real battle reports. It never launches or modifies the game.

Status: working tactical v1 for ship levels 4-5 with the base AI and Python Lv1 (research 94). Levels 1-3 are rejected because the game requires manual commands there; level 6+ needs Python 2.0, which is not implemented yet. Python 2.0, Python 3.x and Quantum Programming commands are rejected at scenario load. Command Center Lv1 is the reported AI unlock; the simulator enforces only the verified ship-level requirement, not CMD presence. Phase 0 is partial: the 40-frame unit and the damage-reduction formula are recovered from the client; reload, AI order and missile timing remain provisional. See `docs/client-mechanics.md`.

- Design spec: `docs/specs/2026-11-29-pss-battle-sim-design.md`
- Implementation plan: `docs/plans/2026-11-29-pss-battle-sim.md`
- Source policy and evidence: `docs/sources.md`

## What works

- pixyship builder URL parsing and hull validation.
- Scenario files with crew, equipment, power and AI scripts.
- Frame-based reload, power, armor, shield, hull and damage.
- Room AI and crew AI for the supported condition/action subset.
- Missiles with flight time, volley data and dodge hooks.
- Native report, PSS-BattleStats-compatible report and JSONL timeline.
- CLI, level 4 and level 5 smoke scenarios, HTML visualizer and calibration comparison.
- Defender hull mask mirrored correctly in the visualizer; the smoke includes a repair crew that moves when a room takes damage.
- Click any room in the HTML visualizer to inspect its room and crew AI; lasers use one continuous overlay beam with a glow and impact point.
- Desktop layout editor: paste attacker/defender pixyship URLs, load the hulls and rooms, see hull name/level/HP, edit room power/ammo/AI, drag crew from the catalog into an origin room, and inspect crew stats, ability and AI. Crew HP bars update in the replay when weapons hit a room.

## Not in v1

- Crafts, anti-craft rooms and carriers.
- Boarding, teleport and enemy crew on the player's ship.
- Drones, cloaking, radar and security gates.
- EMP, fire and breach status effects.
- Fully animated game-like replays; the HTML visualizer is a step-based schematic.

## Windows executable

A prebuilt Windows executable is generated at `dist/pss-sim.exe`. Double-click it, choose a scenario, data cache and optional game data, set the seed, then press `Run battle`. The replay appears inline. The exe bundles the level 4 and level 5 smoke scenarios plus the current catalog cache, so it can run without a command line; it uses WebView2 through pywebview.

Rebuild it with:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/build_exe.ps1
```

`dist/` and `build/` are build artifacts and are ignored by git.

The desktop shell is `pywebview`: it hosts a control page with scenario, data cache, optional game data and seed, runs the battle and shows the generated HTML replay in an iframe. Tkinter has been removed. See `docs/decisions/0002-desktop-shell.md`.

Run it from a source checkout:

```bash
python -m pip install -e ".[desktop]"
python -m pss_sim.desktop
```

## Docker visualizer

The Linux container can run the battle and serve the HTML visualizer; it does not run the Windows GUI.

```bash
docker compose up --build -d
```

Then open:

```text
http://localhost:8080/visualizer.html
```

The container runs `scenarios/level4-smoke.json`, writes the report and visualizer to `out/docker` on the host, and then serves that directory with Python's standard HTTP server. The image contains the code, scenarios and the `data/cache` snapshot; the game client files are not needed at runtime. Rebuild after refreshing the cache.

Use level 5 or another seed from PowerShell:

```powershell
$env:SCENARIO = "scenarios/level5-smoke.json"
$env:SEED = "12345"
docker compose up --build -d
```

If port 8080 is busy, set `PORT` to a free port and use the same port in the URL. Stop the service with `docker compose down`.

## Architecture

- `src/pss_sim/`: simulation domain, data adapters, AI, reports and the static
  visualizer generator. It has no Docker or HTTP dependency.
- `scenarios/`: declarative battle inputs.
- `Dockerfile`, `docker-compose.yml` and `scripts/docker-entrypoint.sh`: an
  infrastructure adapter that runs the CLI and serves its output. The cache is
  mounted read-only and only `out/docker` is writable.
- Decision record: `docs/decisions/0001-docker-visualizer.md`.

## Setup

```bash
python -m pip install -e .
# desktop shell only:
python -m pip install -e ".[desktop]"
```

## Fetch data

The simulator needs the pixyship catalogs and the game's local design XML **only to build or refresh the cache**. Runtime battles use `data/cache`; the exe and Docker image already contain a snapshot.

```bash
python -m pss_sim.fetch \
  --cache data/cache \
  --game-data "<path-to-Pixel-Starships>/Data/Prod"
```

This writes the cache and `data/cache/manifest.json`. The cache is ignored by git.

## Run a battle

```bash
python -m pss_sim.cli \
  --scenario scenarios/level4-smoke.json \
  --out out \
  --seed 12345
```

Outputs:

- `out/report.json`: readable native report.
- `out/game_report.json`: PSS-BattleStats-compatible report.
- `out/timeline.jsonl`: one event per line.
- `out/visualizer.html`: two ship layouts, hull/shield/power, crew, room damage, shots and AI log.

The battle ends when one hull reaches zero. If neither hull is destroyed before 7200 frames (3 minutes at 40 fps), the result is a draw.

`scenarios/level4-smoke.json` and `scenarios/level5-smoke.json` are the reference layouts for the current scope. Both were checked in the pixyship builder; rooms are inside the hull and the builder reports no layout error.

## Calibrate against a real report

```bash
python -m pss_sim.calibrate \
  --expected path/to/real_report.json \
  --actual out/game_report.json
```

The comparison prints outcome, frame, hull, shield and shot-count errors, plus any missing fields.

## Determinism

The engine advances one frame at a time, uses fixed-point HP and damage, stable room ids and a seeded PRNG. The same scenario, seed and data manifest produce a byte-identical report.

## Tests

```bash
python -m unittest discover -s tests -v
```
