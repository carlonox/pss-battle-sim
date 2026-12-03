# PSS Battle Simulator - Design Spec

- Status: historical v1 design; the v0.3 implementation extends it. Current behavior and limits are in `README.md`.
- Date: 2026-11-29
- Version: 0.3.0 design; working-tree package version 0.4.5
- Owner: Carlos
- Repository: `https://github.com/carlonox/pss-battle-sim`

> Divergence note (2026-12-02): this document records the original v1 plan.
> The current code also implements crafts, teleporter boarding, an HTML replay,
> Docker and a desktop shell. The current data manifest is
> `data/cache/manifest.json` and is validated only when `--manifest` is passed;
> there is no `--allow-data-change` flag. `game_report.json` is a
> PSS-BattleStats-shaped subset, not a fully validated codec. Where this
> document and `README.md` disagree, the README and code win.

## 1. Summary

An offline, deterministic battle simulator for Pixel Starships. It takes two ship designs from the pixyship builder plus a scenario file containing crew, equipment, power and AI scripts, runs a frame-based battle, and produces a result that can be compared with real battle reports.

The target is ship levels 4-5 with the base AI and Python Lv1 (research 94). Levels 1-3 are out of scope because those battles are manual; level 6+ needs Python 2.0, which is not implemented yet. Python 2.0, Python 3.x and Quantum Programming commands are rejected at scenario load. The simulator never launches or modifies the game.

## 2. Goals and non-goals

### Goals

- Parse a pixyship builder URL into a complete ship layout.
- Load room, crew, missile and item stats from the local game data and the pixyship API.
- Execute room AI and crew AI from the game's condition/action catalog.
- Model power, room HP, reload, shield, armor, hull, crew repair and missiles.
- Produce a deterministic result for a given scenario and seed.
- Emit a report shaped like the PSS-BattleStats battle report schema, with unmodeled fields present as zero.
- Provide a timeline that explains why a battle ended the way it did.
- Measure fidelity against real battle reports instead of claiming exactness.

### Non-goals for v1

- Crafts, anti-craft rooms and carriers. (Later implemented; see the divergence note.)
- Boarding, teleport and enemy crew on the player's ship. (Basic boarding was later implemented.)
- Drones, cloaking, radar, security gates and revivers.
- EMP, fire, breach and other status effects.
- Live game integration, matchmaking or automation.
- A fully animated game-like renderer. The HTML visualizer is a step-based schematic.
- Ship levels 1-3. They have no AI and depend on manual commands.
- Exact server-side behavior. The client is the reference until a conflict is proven.

## 3. Evidence and source policy

### Source hierarchy

1. Local game client files: `GameAssembly.dll`, `global-metadata.dat` and `Data/Prod` design XML files. Authoritative for formulas and constants when decompiled or read directly.
2. Pixyship: builder URL format, room and ship catalog, API stats.
3. PSS-BattleStats: battle report schema, decoder and real report samples.
4. Fallback wiki: only when the first three sources do not cover a mechanic. Every value taken from a wiki is tagged and isolated.

### Rules

- Every mechanics constant or formula carries a source tag: `client`, `pixyship`, `report`, `wiki-fallback` or `provisional`.
- Wiki-derived values live in one module and are listed in `docs/sources.md`.
- A conflict between sources is reported, not silently resolved.
- No Fandom or third-party strategy guide is used for stats or strategy.
- Game files are not committed. Only derived manifests, hashes and small fixtures are committed.

### Verified evidence available today

- `<steam>/steamapps/common/Pixel Starships/GameAssembly.dll` exists and is 79,985,664 bytes.
- `<steam>/steamapps/common/Pixel Starships/Pixel Starships_Data/il2cpp_data/Metadata/global-metadata.dat` exists and is 22 MB.
- The metadata contains battle-related class and method names, including:
  - `BattleFrameController`
  - `BattleManager`
  - `CalculateDamageReductionPercent`
  - `CalculateReloadModifier`
  - `GetConnectedRoomArmorContributions`
  - `ApplyEvasionDamage`
  - `DealDamage`
  - `FireWeaponAtTarget`
  - `GetRandomRoomTarget`
- `Data/Prod` contains `RoomDesigns.txt`, `CharacterDesigns.txt`, `MissileDesigns.txt`, `CraftDesigns.txt`, `ConditionTypes.txt` and `ActionTypes.txt`; the current cache snapshot contains 610 conditions and 96 actions (catalog counts can change with the client).
- A real battle report from PSS-BattleStats was decoded: level 26 ships, `last_frame=1917`, attacker won with 22/22 hull.
- Phase 0 recovered `BattleFrameController.FRAME_SIZE = 40` and `RoomBattleEntity.get_DamageReduction() = 100 * defence / (100 + defence)` from the client. Details in `docs/client-mechanics.md`.
- Reload values are frames, not seconds:
  - `BT:10` has `ReloadTime=110`; it fired 17 times in 1917 frames. `floor(1917/110)=17`.
  - `MLZ:10` has `ReloadTime=195`; it fired 9 times. `floor(1917/195)=9`.
- Some rooms fired more than their base reload allows because of crew reload modifiers. This must be modeled separately.

## 4. Inputs

### 4.1 Ship design: pixyship builder URL

Format:

```
https://pixyship.com/builder?ship=<hull_id>&rooms=<x>,<y>,<room_id>-<x>,<y>,<room_id>-...
```

- `ship` identifies the hull in the pixyship `/api/ships` catalog.
- Each `rooms` item is the top-left cell of a placed room and the pixyship room id.
- Room ids include level, for example `LB:1` and `LB:5` are different ids.
- The URL does not include crew, equipment, power assignment or AI scripts. Those come from the scenario file.

Validation:

- Every room design must exist in the catalog.
- Every room must fit inside the hull mask.
- No room may overlap another room.
- Room `min_ship_level` must be less than or equal to the hull level.
- Lifts and vents are parsed as layout elements even when they have no combat effect.

### 4.2 Scenario file

A JSON file with a stable schema. All identifiers are the game's design ids from `Data/Prod` or pixyship.

```json
{
  "schema_version": 1,
  "seed": 12345,
  "max_frames": 7200,
  "attacker": {
    "builder_url": "https://pixyship.com/builder?ship=2&rooms=...",
    "rooms": {
      "3,4": {
        "power": 2,
        "ammo": 0,
        "ai": [
          {"condition": 18, "action": 6},
          {"condition": 1, "action": 3}
        ]
      }
    },
    "crew": [
      {
        "design_id": 1,
        "level": 5,
        "room": "3,4",
        "equipment": [1, 2],
        "ai": [
          {"condition": 33, "action": 29}
        ]
      }
    ]
  },
  "defender": {
    "builder_url": "https://pixyship.com/builder?ship=3&rooms=...",
    "rooms": {},
    "crew": []
  }
}
```

Rules:

- `rooms` keys are `"x,y"` of the room's top-left cell. This is unambiguous when a ship has several rooms of the same design.
- `condition` and `action` are the game's `ConditionTypeId` and `ActionTypeId`.
- `condition_params` and `action_params` are optional objects carrying parameters when a condition or action needs them.
- `power` is the initial assigned power. The AI may change it during the battle.
- `ammo` is the selected missile or ammo design id. `0` means no ammo.
- `equipment` is a list of item design ids. v1 applies only stat bonuses.
- `seed` controls every random decision in the simulation.
- `max_frames` is the timeout. `0` means the engine default.

### 4.3 Data manifest

`data/cache/manifest.json` records:

- `schema_version`.
- `created_at`.
- `files`: SHA-256 for each cached JSON file and the local game XML files.

The cache itself lives outside git. A manifest mismatch is a hard error when the caller passes `--manifest`; there is no `--allow-data-change` flag.

## 5. Data model

### Ship

- `hull_id`, `name`, `level`, `columns`, `rows`.
- `mask`: string of `columns * rows` characters, `1` inside the hull.
- `rooms`: ordered list of room instances.
- `room_graph`: adjacency for crew movement.

### Room instance

- `instance_id`: deterministic, assigned in builder URL order.
- `design_id`, `short_name`, `type`, `level`.
- `x`, `y`, `width`, `height`.
- `power_use`, `power_gen`.
- `hp_max`: `power_use` for consumers, `power_gen` for reactors. Rooms with no power use a base value from `default_defence_bonus` or a client-derived constant; this is provisional until Phase 0.
- `default_defence_bonus`: innate defense value from the room design.
- `hp_current`.
- `reload_frames`, `reload_remaining`.
- `system_damage`, `hull_damage`, `shield_damage`, `character_damage`, `ap_damage`.
- `volley`, `volley_delay_frames`.
- `capacity`, `defense`.
- `armor_contributions`: adjacent armor cells.
- `assigned_power`.
- `ai_commands`.

### Crew instance

- `instance_id`, `design_id`, `name`, `level`.
- Final stats: HP, attack, pilot, repair, weapon, science, engine, ability, fire resistance.
- Equipment bonuses.
- `room_instance_id`, `target_room_instance_id`.
- `hp_current`, `hp_max`.
- `ai_commands`.

### AI command

- `condition_type_id`, `condition_params`.
- `action_type_id`, `action_params`.
- `order`: position in the script.

### Battle state

- `frame`.
- Two `ShipState` objects.
- `rng` state.
- `events`: timeline event list.
- `report`: aggregate counters matching the game report fields.

## 6. Simulation model

### 6.1 Time unit

The simulation tick is one frame. Room reload, volley delay and all design timings are frame counts.

- `TICKS_PER_SECOND = 40` is a display constant and a conversion for stats that arrive in seconds.
- It is confirmed by `BattleFrameController.FRAME_SIZE = 40` in the client static constructor. Tag: `client`.
- Core outcomes are frame-based and do not depend on the display constant.

### 6.2 Update order per frame

Provisional order, to be verified in Phase 0:

1. Evaluate room AI and crew AI.
2. Apply power assignment changes.
3. Advance reload counters.
4. Fire ready weapons and create damage packets.
5. Apply damage packets to shields, rooms, crew and hull.
6. Move crew, repair rooms, resolve crew combat.
7. Apply status effects. v1 has none.
8. Check battle outcome.

The order is a mechanics constant and must not be scattered through the code.

### 6.3 Power and room HP

- Reactors produce `power_gen`.
- Consumers request `assigned_power` up to `power_use`.
- The sum of assigned power must not exceed current generation.
- A damaged room can use at most `floor(hp_current)` power.
- For powered rooms, maximum HP is power use or generation. For rooms with no power, maximum HP comes from `DefaultDefenceBonus` or a client constant; this is provisional until Phase 0.
- Invalid AI power actions are skipped, not clamped silently.

### 6.4 Weapons and reload

- `reload_remaining` decreases by one per frame.
- Base reload comes from the room design.
- Crew in the room modifies reload through `CalculateReloadModifier`. The formula is provisional until Phase 0.
- When `reload_remaining <= 0`, the weapon fires and resets.
- A volley fires `volley` shots with `volley_delay_frames` between shots.
- Lasers and cannons are hitscan in v1, tagged `provisional`; the final model uses the projectile speed from the design data when available. Missiles travel for a computed number of frames.
- Damage is a packet with system, hull, shield, character and AP components.
- A missile uses the missile design's damage values, not the launcher's.

### 6.5 Armor and damage reduction

- Armor protects only rooms it touches side by side. Diagonals, lifts and corridors do not count.
- Only armor cells inside the hull mask count.
- The room's innate `DefaultDefenceBonus` contributes to its defense in addition to adjacent armor cells. The exact combination is a Phase 0 item.
- The client-derived formula is `DR% = 100 * armor / (100 + armor)`; `combat.damage_reduction_percent` implements it with integer rounding.
- `DefaultDefenceBonus` plus adjacent armor cells provide the defense total; the caller's channel selection remains provisional.
- AP damage ignores armor.
- Armor cells are consumed only if the game model says so. v1 treats them as persistent until destroyed.

### 6.6 Shield

- A ship has a shield pool with a maximum from the shield room.
- The shield room recharges the pool on its reload.
- Provisional recharge: one point per shield room reload. Tagged `provisional`.
- Shield damage is applied to the pool. System, hull and crew damage are applied independently, matching the separate report fields.
- The exact absorption order is a Phase 0 item.

### 6.7 Crew

- Final stats come from the character design, level and equipment.
- Crew move on a room graph. Edges are:
  - Side-by-side rooms whose floor cells touch.
  - Lifts that connect floors.
  - Vents on the floor row.
- Movement cost is derived from walking speed and grid distance. v1 has no collision.
- Repair rate uses the crew repair stat. The per-frame formula is provisional until Phase 0.
- Basic crew combat is reachable through teleporter boarding; see `README.md` for the current limits.
- Special abilities supported in v1 are the ones that affect room HP, crew HP or reload without teleport, clone or summon. Unsupported abilities are logged once and do nothing.

### 6.8 AI processing

Every frame, for every room and crew member:

1. Sort commands by action priority: power, ammo and special power first; targeting second. Preserve script order inside a priority group.
2. Process commands from top to bottom.
3. Skip a command if an action of the same type already executed this frame.
4. Evaluate the condition. If false, skip.
5. Validate the action. If invalid, skip.
6. Execute the action.
7. Remember the last valid target for the next frame.

Targeting rules:

- Only rooms with HP greater than zero are valid targets.
- The target category must match the action or the condition.
- A previously valid target is kept if it is still valid.
- Otherwise a target is selected at random from the valid set.
- All targeting actions of the same category in the same frame use the same random target.
- Crew targeting is limited by room capacity.
- The rule set is tagged `wiki-fallback` and must be verified in Phase 0.

### 6.9 Outcome

- A ship is destroyed when hull HP reaches zero or below.
- The battle ends when one ship is destroyed or the 3-minute limit is reached.
- The limit is 7200 frames at 40 fps. A timeout is a draw.
- Surrender is not modeled in v1.

### 6.10 AI unlock

- AI scripts require ship level 4 or 5. Levels 1-3 are rejected; level 6+ needs Python 2.0 and is rejected for now.
- AI commands are limited to `RequiredResearchDesignId` 0 (always available) and 94 (Python). Python 2.0 (95), Python 3.x (96) and Quantum Programming (213) are rejected at load.
- The skip/gate actions require Quantum Programming, so they are out of the current scope; the simulator does not expose them.
- Command Center Lv1 is the reported AI unlock, but the client rule is not verified. The simulator does not enforce CMD presence; it enforces only the ship level.

## 7. Determinism

- All HP and damage values use fixed-point integers in hundredths.
- Room and crew iteration order is deterministic and based on instance id.
- Random decisions use a seeded PRNG. The seed is part of the report.
- No wall clock, threads or external state affect the result.
- Same scenario, same seed, same data manifest produces a byte-identical report.
- Monte Carlo mode was planned but is not implemented in the current CLI.

## 8. Outputs

### 8.1 Native report

`report.json` contains:

- `engine_version`
- `data_manifest_hash`
- `seed`
- `frames`
- `outcome`: `attacker_won`, `defender_won` or `draw`
- Per-ship: hull, shield, rooms, crew, shots, damage dealt and damage taken.
- Per-room: damage, repairs, shots, missiles, destruction frame.
- Per-crew: damage, healing, deaths, ability uses.

### 8.2 PSS-BattleStats-shaped report

`game_report.json` maps the native report to the PSS-BattleStats schema:

- `battleReport.a` and `battleReport.b` ship reports.
- `battleReport.e` outcome.
- `battleReport.f` last frame.
- Single-letter fields for rooms, crew, modules, crafts and missiles.
- Fields not modeled in v1 are present with zero values.

The current adapter emits a schema-shaped subset and is tested for the keys the calibrator consumes; it has not been validated against the full Rust model.

### 8.3 Timeline

`timeline.jsonl`, one event per line. The event list below was planned; the
current engine also emits craft, boarding, ability and reload events. Use the
actual timeline for the supported vocabulary.

```json
{"frame": 110, "type": "weapon_fire", "side": "attacker", "room": "A-3", "target": "B-1", "damage": {"system": 200, "shield": 100}}
```

Event types:

- `power_change`
- `weapon_ready`
- `weapon_fire`
- `missile_launch`
- `missile_hit`
- `damage`
- `room_destroyed`
- `crew_move`
- `crew_repair`
- `crew_ability`
- `ship_destroyed`
- `timeout`

### 8.4 Visualizer

`visualizer.html` is a standalone schematic replay generated from the native report and the timeline. It shows both ship layouts, hull and shield bars, room HP and power, crew positions, weapon beams and hits, room destruction and an event log. It does not need the game or a server.

### 8.5 CLI summary

The current CLI prints the outcome, frame count, both hull values and output
paths. The richer summary below is illustrative of the original plan.

```
Attacker won in 1917 frames (47.9 s at 40 fps)
Attacker hull: 22.00 / 22.00   shield: 0.00
Defender hull: 0.00 / 22.00    shield: 0.00
Rooms destroyed: attacker 0, defender 6
Shots: attacker 61, defender 33
```

The seconds value is display only and is marked as depending on the frame-rate constant.

## 9. Fidelity program

### Phase 0: client mechanics extraction

- Use Cpp2IL or Il2CppDumper plus Ghidra on the installed client.
- Target methods:
  - `BattleFrameController` for frame rate and update order.
  - `CalculateDamageReductionPercent` for armor.
  - `CalculateReloadModifier` for crew reload bonuses.
  - `DealDamage` and `FireWeaponAtTarget` for damage application.
  - `GetConnectedRoomArmorContributions` for armor adjacency.
  - `ApplyEvasionDamage` for missile dodge.
- Deliverable: `docs/client-mechanics.md` with the recovered formula, the method it came from and the evidence level.
- Gate: armor, reload, damage packet application, shield recharge and AI order are documented or explicitly marked unrecoverable.

### Phase 1: engine and tests

- Implement the data loader, scenario parser, engine and reports.
- Unit tests and golden reload tests.
- No calibration claims yet.

### Phase 2: calibration

- Decode real reports from PSS-BattleStats or its exported JSON.
- Run the same scenario through the simulator.
- Compare: outcome, last frame, hull damage, shield damage, per-room damage and shot counts.
- Metrics are reported as a table. Acceptance targets are set after the first corpus is measured; the initial goal is exact shot counts for undamaged rooms and at least 80 percent outcome accuracy on a corpus of 50 or more reports.

### Phase 3: optional viewer

- A static HTML viewer for the timeline and ship layout. (Later implemented; it is now generated by the CLI and embedded in the desktop shell.)

## 10. Testing

- Unit tests:
  - Builder URL parsing and validation.
  - Design lookup and data manifest.
  - Hull mask and room overlap.
  - Armor adjacency.
  - Power allocation and HP truncation.
  - Reload and volley scheduling.
  - AI priority, condition evaluation and target persistence.
  - Damage packet application.
- Golden tests:
  - `BT:10` with reload 110 fires 17 times in 1917 frames.
  - `MLZ:10` with reload 195 fires 9 times in 1917 frames.
  - The same scenario and seed produce identical JSON.
- Invariant tests:
  - HP never goes below zero.
  - Shield never goes below zero or above its maximum.
  - Armor never applies to a non-adjacent room.
  - Assigned power never exceeds generation.
- Schema test:
  - `game_report.json` is checked for the subset of PSS-BattleStats keys the calibrator consumes; full-model validation is not implemented.
- No test requires the game to be running.

## 11. Repository layout

This is the original planned tree, not the current tree. The current package
includes `viewer.py`, `desktop.py`, `desktop.html`, `boarding.py`, `crafts.py`
and scripts; `data/manifest.json`, `scenarios/level1-smoke.json`,
`mechanics/client.py` and `mechanics/fallback.py` do not exist.

```
pss-battle-sim/
  docs/
    specs/
      2026-11-29-pss-battle-sim-design.md
    sources.md
    client-mechanics.md        # Phase 0
  data/
    manifest.json
  scenarios/
    level1-smoke.json
  src/
    pss_sim/
      __init__.py
      cli.py
      data.py
      model.py
      builder.py
      ai.py
      engine.py
      mechanics/
        __init__.py
        client.py
        fallback.py
        provisional.py
      report.py
      timeline.py
  tests/
    test_builder.py
    test_engine.py
    test_ai.py
    test_report.py
  pyproject.toml
  README.md
```

## 12. Tooling and versions

- Python 3.11.
- Standard library first. `unittest` for tests. No runtime dependency unless a concrete need appears.
- `ruff` is optional and not a runtime dependency.
- Semantic versioning. The first implementation is `0.1.0`.
- The data manifest pins catalog snapshots so a game update cannot silently change results.

## 13. Risks

- The client may not expose readable battle logic after decompilation. Mitigation: fall back to calibrated mechanics and report the error.
- There is no level 4-5 report corpus yet. Only one level-26 sample is available. Mitigation: build the calibration harness now and collect reports later.
- Frame rate and seconds-based stats may be wrong. Mitigation: keep the core frame-based and verify the constant in Phase 0.
- Game updates change stats and formulas. Mitigation: pin the data manifest and engine version.
- Scope creep into crafts, boarding and status effects. (Crafts and basic boarding were later implemented; status effects remain out of scope.)
- Game files and catalog dumps may have licensing constraints. Mitigation: do not commit game files; commit only manifests, hashes and derived data needed for tests.

## 14. Decisions

- Separate repository, all artifacts in English.
- Repository visibility: originally private; it is now public (later decision).
- No game runtime in the simulator.
- Frame-based engine, not seconds-based.
- Python 3.11 and the standard library first.
- Level 4 and above first; levels 1-3 are rejected for AI scenarios.
- v1 originally excluded crafts and boarding; both were added later. Status effects remain excluded.
- Client files outrank pixyship, pixyship outranks PSS-BattleStats, and wiki is fallback only.

## 15. Open items

- Battle report corpus for levels 4 and 5.
- GitHub visibility (now public).
- Phase 0 tool choice: Cpp2IL versus Il2CppDumper plus Ghidra.

These items do not block Phase 0 or Phase 1.
