# PSS Battle Simulator

Offline deterministic battle simulator for Pixel Starships.

The simulator parses two ship designs from the pixyship builder, runs a frame-based battle using the game's rooms, crew, weapons and AI scripts, and produces a result that can be compared with real battle reports. It never launches or modifies the game.

Status: working tactical v1 for ship levels 4-5 with the base AI and Python Lv1 (research 94). It includes crew AI, Launch Pad fighters, Anti-Craft rooms and an animated craft replay. The smoke scenarios carry three crew each, but the simulator does not enforce the game's bedroom/crew-capacity limit. Levels 1-3 are rejected because the game requires manual commands there; level 6+ needs Python 2.0, which is not implemented yet. Python 2.0, Python 3.x and Quantum Programming commands are rejected at scenario load. Command Center Lv1 is the reported AI unlock; the simulator enforces only the verified ship-level requirement, not CMD presence. Phase 0 is partial: the 40-frame unit and the damage-reduction formula are recovered from the client; reload, AI order and missile timing remain provisional. See `docs/client-mechanics.md`.

- Design spec: `docs/specs/2026-11-29-pss-battle-sim-design.md`
- Implementation plan: `docs/plans/2026-11-29-pss-battle-sim.md`
- Source policy and evidence: `docs/sources.md`

## What works

- pixyship builder URL parsing and hull validation.
- Scenario files with crew, equipment, power and AI scripts.
- Frame-based reload, power, armor, shield, hull and damage.
- Room AI and crew AI for the supported condition/action subset.
- Missiles with a measured ~3970 px field (live Federation Assault Titan screenshot) and the game's `speed=35` from `MissileDesigns.txt` (about 2.84 s), volley data and the exact engine dodge formula.
- Launch Pad Lv1 (`LP:1`, Carrier room): fields **Scout Fighters only**, max 2 live, `ReloadTime=280` and `Range=2` = MaxDeploy. The Scout (CraftDesign 41) uses a beam, HP 3, FlightSpeed 5, AttackDistance 150, AttackRange 500, reload 140.
- Anti-Craft Laser Lv1 (`AA:1`): range 400, reload 140, hits only crafts; the replay draws its laser from the AA room to the craft.
- Craft flight: leaves the hangar continuously, crosses the panel boundary, orbits at its `AttackRange` (Scout 500, Corsair 850), and rotates tangentially along that orbit. The provisional distances are 3500 px for kamikazes and 4070 px for orbit craft. Bombshell Lv4 at speed 17 takes ~5.2 s; Corsair Lv6 at speed 7 takes ~11.5 s to its 850-unit orbit; Scout at speed 5 takes ~17.85 s to its 500-unit orbit. The replay draws the orbit at the attack range, enters at the top center of the enemy hull, and takes ~25 s per lap. It keeps firing at its last target and damages hull after that room is destroyed.
- Shields absorb ordinary system/hull damage before room damage; direct-system damage is applied first and bypasses shields. Craft beams show a sprite and an impact burst on the targeted room.
- Teleporters: every Teleport room uses the same boarding rule (a charged room, a crew inside and an enemy-room target). Only its reload/charge speed changes between designs. The scenario uses `TLP:1`; multiple teleporters are not exhaustively tested yet. A boarding crew gets a 20-frame (0.5 s) stun, runs its own AI on the host ship and fights enemy crew in the same room only when both are stationary. After killing the room crew it damages that room; it does not damage hull and stays put when the room is destroyed unless its AI targets another room. Crew blows are provisional 80 frames apart.
- Crew dots are colored by owner: attacker red, defender blue; boarded crews keep their owner color on the enemy ship. A small dot shows ability readiness (`READY`/`USED`), and using an ability draws a short pulse around the crew. Healing Rain, First Aid, Rush, Urgent Repair and System Hack are implemented; unsupported abilities are logged as consumed.
- All rooms start with reload bars empty/discharged at frame 0; shield HP starts at maximum. Room power, destroyed-room power and shield recharge update live in the replay.
- Native report, a PSS-BattleStats-shaped subset in `game_report.json` (not a full
  codec reimplementation) and JSONL timeline.
- CLI, the `level4-smoke` and `level5-smoke` scenarios, HTML replay and
  calibration comparison; GitHub Actions runs the test suite for pull requests.
- Defender hull mask mirrored correctly in the replay; scenarios include three crew per ship with distinct AI and a `BED:3` bedroom fixture; crew-capacity limits are not enforced.
- Click any room in the HTML replay to inspect its room and crew AI; zoom controls, animated shield aura, craft flight and laser impact are rendered in the replay.
- Desktop layout editor: paste attacker/defender pixyship URLs, load the hulls and rooms, see hull name/level/HP, edit room power/ammo/AI, drag crew from the catalog into an origin room, and inspect crew stats, ability and AI. Crew HP bars update in the replay when weapons hit a room.

## Not in v1

- Hangar/Drone/Decoy/other carrier families beyond the generic carrier/Interceptor path; only Launch Pad Scout Fighters are covered by the scenarios and tests.
- Advanced boarder pathing, multi-teleporter coordination and teleporter interdictors; basic boarding and same-room crew combat are implemented.
- Drones, cloaking, radar and security gates.
- EMP, fire and breach status effects.
- Fully game-identical animation timing; the HTML replay animates crafts, beams, trails and auras from a deterministic timeline, but remains schematic.

## Releases and Docker image

The public source tree intentionally **does not ship `data/cache`** or full game
client files. The last published Windows release is `v0.3.0`; the current source
version is `0.4.5` and includes the unreleased boarding fix and ability replay
updates. See [Releases](https://github.com/carlonox/pss-battle-sim/releases).

A Docker image that includes the catalog/cache must be built from a machine
with the local game data (or a prepared cache):

```bash
docker build -t pss-battle-sim:local .
docker run --rm -p 8080:8080 -e SCENARIO=scenarios/level5-smoke.json pss-battle-sim:local
```

No prebuilt GHCR image is published yet because the public repository cannot
reproduce the ignored cache without the game client. Contributors should use
`docker compose up --build` with a local cache.

## Windows executable

A prebuilt Windows executable is generated at `dist/pss-sim.exe`. Double-click it, choose a scenario, data cache and optional game data, set the seed, then press `Run battle`. The replay appears inline. The exe bundles the `level4-smoke` and `level5-smoke` scenarios plus the current catalog cache, so it can run without a command line; it uses WebView2 through pywebview.

Rebuild it with:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/build_exe.ps1
```

`dist/` and `build/` are build artifacts and are ignored by git.

The desktop shell is `pywebview`: it hosts a control page with scenario, data cache, optional game data and seed, runs the battle and shows the generated HTML replay in an iframe. Tkinter has been removed. The HTML/JS replay is the renderer embedded in the executable, not a separate application; the CLI and Docker paths can also write or serve the same file. See `docs/decisions/0002-desktop-shell.md`.

Run it from a source checkout:

```bash
python -m pip install -e ".[desktop]"
python -m pss_sim.desktop
```

## Docker visualizer

The Linux container can run the battle and serve the HTML replay; it does not run the Windows GUI.

```bash
docker compose up --build -d
```

Then open:

```text
http://localhost:8080/visualizer.html
```

The container runs `scenarios/level4-smoke.json` by default, writes the report and visualizer to `out/docker` on the host, and then serves that directory with Python's standard HTTP server. The image contains the code, scenarios and the `data/cache` snapshot; the game client files are not needed at runtime. Rebuild after refreshing the cache.

Use level 5 (Launch Pad + Anti-Craft) or another seed from PowerShell:

```powershell
$env:SCENARIO = "scenarios/level5-smoke.json"
$env:SEED = "12345"
docker compose up --build -d
```

If port 8080 is busy, set `PORT` to a free port and use the same port in the URL. Stop the service with `docker compose down`.

## Architecture

- `src/pss_sim/`: simulation domain, data adapters, AI, reports and the static
  replay generator. The simulation core has no Docker dependency; the optional
  desktop adapter uses stdlib `http.server` and pywebview.
- `scenarios/`: declarative battle inputs.
- `Dockerfile`, `docker-compose.yml` and `scripts/docker-entrypoint.sh`: an
  infrastructure adapter that runs the CLI and serves its output. The cache is
  baked into the image; only `out/docker` is a host bind mount. The container
  is not run with a read-only root filesystem.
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
- `out/game_report.json`: PSS-BattleStats-shaped subset; it is not a full codec
  reimplementation.
- `out/timeline.jsonl`: one event per line.
- `out/visualizer.html`: two ship layouts, hull/shield/power, crew, room damage, shots and AI log.

The battle ends when one hull reaches zero. If neither hull is destroyed before 7200 frames (3 minutes at 40 fps), the result is a draw.

`scenarios/level4-smoke.json` and `scenarios/level5-smoke.json` are neutral reference layouts that both use the level-5 Pirate Destroyer hull. `level4-smoke.json` is the leaner loadout: it omits the Launch Pad, Teleporter and Anti-Craft rooms; despite its filename it is not a level-4 hull. The level-4 hull path is covered by `tests/fixtures/level4-scenario.json`. Level 5 adds the Launch Pad and Teleporter to the attacker, the Anti-Craft Laser plus a Bolter to the defender; both have three crew, a `BED:3` bedroom and a connected lift shaft. Each side also carries an `MSL:5` missile launcher loaded with Penetrator Lv5 (`ammo: 39`), an `ENG:5` engine, **10 `Armor Lv5` blocks**, and **2 storage rooms: one `GST:1` Gas Storage and one `MST:1` Mineral Storage**. The armor forms a connected central belt; the storage rooms are layout and strategy fixtures, not resource-economy mechanics. Evasion follows the client formula: `EngineDodge = BaseDodge × (100 + Engine crew stat in that room) / 100 × currentPower / maxPower`; `CombinedDodge` is the sum of engines; `Evasion = floor(100 × (1 − exp(CombinedDodge/100 × ln(0.2))))`. The shown percentage is that chance, not a regenerating pool. Power, destruction and crew placement therefore change it immediately; partial HP damage does not affect the formula, and tracker-specific evasion damage is not modeled. Missiles bypass the shield pool and use the target's current evasion; a dodged missile continues straight instead of impacting. Only the level-5 loadout includes Small Reactor Lv7s and a Shield Generator Lv7 (both legal at ship level 5); the leaner scenario uses lower-tier reactors and shield. Crew 2 is Bobby (Rush), stands in the missile room and has `Use Special Power` in its AI, so the replay shows the ability-ready marker and the use pulse; the level-5 attacker also puts Laura in the teleporter with a boarding ability.

## Calibrate against a real report

```bash
python -m pss_sim.calibrate \
  --expected path/to/real_report.json \
  --actual out/game_report.json
```

The comparison prints outcome, frame, hull, shield and shot-count errors, plus any missing fields.

## Determinism

The engine advances one frame at a time, uses fixed-point HP and damage, stable room ids and a seeded PRNG. The same scenario, seed and data manifest produce a byte-identical report.

## License

The original simulator code is licensed under the **Apache License 2.0**. See
[LICENSE](LICENSE) and [NOTICE](NOTICE).

Pixel Starships and its game assets, data, XML and trademarks belong to
SavySoda and their respective owners; they are not covered by the Apache
license. This project is not affiliated with or endorsed by SavySoda.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for setup, pull-request rules, evidence
requirements and the data/privacy restrictions. Issues and PRs are welcome;
fork first and keep changes focused.

## Tests

```bash
python -m unittest discover -s tests -v
```

The current suite has **146 tests** and also passes inside `python:3.11-slim` (Docker).
