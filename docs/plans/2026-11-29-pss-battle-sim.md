# PSS Battle Simulator Implementation Plan

> **Historical plan (2026-12-02):** this records the original v1 build plan.
> The current code includes crafts, teleporter boarding, Docker, a desktop
> shell and an HTML replay; the unchecked boxes below are historical and do
> not mean those tasks are still pending. Current behavior and limits are in
> `README.md`; where this plan and the code disagree, the README and code win.
>
> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build an offline, deterministic, frame-based battle simulator for Pixel Starships levels 1 to 5, with pixyship builder input and a PSS-BattleStats-shaped output subset.

**Architecture:** A Python package with a data layer (pixyship cache plus local game XML), a scenario layer (ship URLs, crew, equipment, AI scripts), a mechanics layer (client, fallback and provisional formulas), and a frame engine that updates rooms, weapons, crew and AI in a fixed order. Reports are derived from the final state plus the event timeline.

**Tech Stack:** Python 3.11, standard library only for runtime. `unittest` for tests. JSON for data and output.

**Spec:** `docs/specs/2026-11-29-pss-battle-sim-design.md`

## Global Constraints

- All artifacts are in English.
- Python 3.11. Runtime code uses the standard library only.
- The simulation tick is one frame. `TICKS_PER_SECOND = 40` is display-only; the current code tags it `client`, not `wiki-fallback` (this plan line is stale).
- HP and damage are fixed-point integers in hundredths.
- The engine is deterministic: same scenario, seed and data manifest produce a byte-identical report.
- Game files are never committed. Only manifests, hashes and small fixtures are committed.
- v1 scope was ship levels 1 to 5 with no crafts or boarding; crafts and boarding were added later in v0.2/v0.3.
- Every mechanics value carries a source tag: `client`, `pixyship`, `report`, `wiki-fallback` or `provisional`.
- Use conventional commits, one task per commit.

## Review Focus

These are the input classes and failure modes most likely to bite a user. Each line has a test in the task that owns the code.

1. Unknown room design id in a builder URL: must raise `BuilderError` naming the id, never a bare `KeyError`.
2. Overlapping or out-of-mask room placement: must raise `LayoutError` and refuse to build a partial ship.
3. Non-powered room with zero power: must not get zero HP; it uses `default_defence_bonus`, or `BASE_ROOM_HP` when that value is also zero, until Phase 0 says otherwise.
4. Unsupported AI condition or action: must be skipped safely, logged once, and must not crash the battle.
5. Missing or mismatched data cache: must raise `DataError` with the missing path or hash, not silently use stale data.
6. Overkill damage: room and hull HP must clamp at zero, while damage counters still record the full amount.

---

## Shared Interfaces

These names and types are used by every task. Define them once in `src/pss_sim/model.py` and reuse them.

```python
@dataclass(frozen=True)
class Hull:
    hull_id: int
    name: str
    level: int
    columns: int
    rows: int
    mask: str
    hp: int

@dataclass(frozen=True)
class RoomDesign:
    design_id: int
    name: str
    short_name: str
    room_type: str
    level: int
    width: int
    height: int
    power_use: int
    power_gen: int
    hp: int
    capacity: int
    default_defence_bonus: int
    reload_frames: int
    system_damage: int
    hull_damage: int
    shield_damage: int
    character_damage: int
    direct_system_damage: int
    volley: int
    volley_delay_frames: int
    min_ship_level: int

@dataclass(frozen=True)
class CrewStats:
    hp: int
    attack: int
    repair: int
    weapon: int
    science: int
    pilot: int
    engine: int
    ability: int
    fire_resist: int

@dataclass(frozen=True)
class CrewDesign:
    design_id: int
    name: str
    max_level: int
    hp: tuple[int, int]
    attack: tuple[int, int]
    repair: tuple[int, int]
    weapon: tuple[int, int]
    science: tuple[int, int]
    pilot: tuple[int, int]
    engine: tuple[int, int]
    ability: tuple[int, int]
    fire_resist: int

@dataclass(frozen=True)
class ItemDesign:
    design_id: int
    name: str
    hp: int
    attack: int
    repair: int
    weapon: int
    science: int
    pilot: int
    engine: int
    ability: int

@dataclass(frozen=True)
class MissileDesign:
    design_id: int
    name: str
    system_damage: int
    hull_damage: int
    shield_damage: int
    character_damage: int
    direct_system_damage: int
    speed: int
    volley: int
    volley_delay_frames: int

@dataclass(frozen=True)
class ConditionType:
    type_id: int
    name: str
    category: str
    comparison: str
    parameter_value: int

@dataclass(frozen=True)
class ActionType:
    type_id: int
    name: str
    category: str
    key: str
    parameter_value: int

@dataclass
class AICommand:
    condition_type_id: int
    action_type_id: int
    condition_params: dict[str, int] = field(default_factory=dict)
    action_params: dict[str, int] = field(default_factory=dict)

@dataclass
class Room:
    instance_id: str
    design: RoomDesign
    x: int
    y: int
    hp_max: int
    hp: int
    assigned_power: int
    reload_remaining: int
    target_instance_id: str | None
    ai: list[AICommand]
    ammo_design_id: int = 0

@dataclass
class Crew:
    instance_id: str
    design: CrewDesign
    level: int
    hp_max: int
    hp: int
    room_instance_id: str
    target_room_instance_id: str | None
    ai: list[AICommand]
    attack: int
    repair: int
    weapon: int
    science: int
    pilot: int
    engine: int
    ability: int
    fire_resist: int
    ability_used: bool = False

@dataclass
class Ship:
    side: str
    hull: Hull
    rooms: dict[str, Room]
    crew: list[Crew]
    hull_max: int
    hull: int
    shield_max: int
    shield: int
    room_graph: dict[str, set[str]]
    missiles: list = field(default_factory=list)

@dataclass(frozen=True)
class Event:
    frame: int
    type: str
    side: str
    room: str | None = None
    target: str | None = None
    data: dict[str, int | str] = field(default_factory=dict)

@dataclass
class BattleResult:
    outcome: str
    frames: int
    attacker: Ship
    defender: Ship
    events: list[Event]
```

Room HP helper, defined in `model.py`:

```python
BASE_ROOM_HP = 100

def room_hp_max(design: RoomDesign) -> int:
    if design.power_use or design.power_gen:
        return max(design.power_use, design.power_gen) * 100
    return max(design.default_defence_bonus, BASE_ROOM_HP)
```

Data and input interfaces:

```python
class DataError(Exception): ...
class BuilderError(Exception): ...
class LayoutError(Exception): ...
class ScenarioError(Exception): ...

class DataStore:
    def __init__(
        self,
        cache_dir: Path,
        game_data_dir: Path | None = None,
        manifest_path: Path | None = None,
    ): ...
    def room(self, design_id: int) -> RoomDesign: ...
    def hull(self, hull_id: int) -> Hull: ...
    def crew(self, design_id: int) -> CrewDesign: ...
    def item(self, design_id: int) -> ItemDesign: ...
    def missile(self, design_id: int) -> MissileDesign: ...
    def condition(self, type_id: int) -> ConditionType: ...
    def action(self, type_id: int) -> ActionType: ...

@dataclass(frozen=True)
class RoomPlacement:
    x: int
    y: int
    design_id: int

@dataclass(frozen=True)
class ParsedBuilderURL:
    hull_id: int
    placements: tuple[RoomPlacement, ...]

def parse_builder_url(url: str) -> ParsedBuilderURL: ...
def build_ship(spec: ShipSpec, data: DataStore, side: str) -> Ship: ...
```

Mechanics interface:

```python
class Mechanics(Protocol):
    def reload_modifier(self, room: Room, crew: list[Crew]) -> int: ...
    def damage_reduction(self, room: Room, ship: Ship) -> int: ...
    def shield_recharge(self, room: Room) -> int: ...
    def repair_per_frame(self, crew: Crew) -> int: ...
    def missile_dodge_chance(self, ship: Ship) -> int: ...
```

`ProvisionalMechanics` lives in `src/pss_sim/mechanics/provisional.py`. It returns neutral values until Phase 0 replaces them:

- `reload_modifier`: 100 (percent).
- `damage_reduction`: `armor * 100 // (100 + armor)` in hundredths of a percent.
- `shield_recharge`: 100 (one point in hundredths).
- `repair_per_frame`: `crew.repair`.
- `missile_dodge_chance`: current code uses the current evasion pool, capped by alive/powered engine capacity scaled by HP and assigned power, with a provisional refill of one point per 40 frames; the exact client formula and regeneration rate remain Phase 0 work. Trackers and direct evasion damage are not modeled.

---

## Task 1: Project scaffold and data store

**Files:**
- Create: `pyproject.toml`
- Create: `src/pss_sim/__init__.py`
- Create: `src/pss_sim/model.py`
- Create: `src/pss_sim/data.py`
- Create: `tests/__init__.py`
- Create: `tests/fixtures/rooms.json`
- Create: `tests/fixtures/ships.json`
- Create: `tests/fixtures/crew.json`
- Create: `tests/fixtures/items.json`
- Create: `tests/fixtures/missiles.json`
- Create: `tests/fixtures/conditions.json`
- Create: `tests/fixtures/actions.json`
- Create: `tests/fixtures/manifest.json`
- Create: `tests/test_data.py`

**Interfaces:**
- Consumes: nothing.
- Produces: dataclasses from "Shared Interfaces"; `room_hp_max`, `DataStore`, `DataError`.

- [ ] **Step 1: Write the failing tests**

```python
class DataStoreTest(unittest.TestCase):
    def test_loads_room_and_converts_to_hundredths(self):
        store = DataStore(FIXTURES)
        room = store.room(6)
        self.assertEqual(room.short_name, "MLZ:1")
        self.assertEqual(room.reload_frames, 240)
        self.assertEqual(room.system_damage, 100)
        self.assertEqual(room.shield_damage, 50)

    def test_unknown_design_raises_data_error(self):
        store = DataStore(FIXTURES)
        with self.assertRaises(DataError):
            store.room(999999)

    def test_loads_hull_crew_and_missile(self):
        store = DataStore(FIXTURES)
        self.assertEqual(store.hull(2).columns, 16)
        self.assertEqual(store.crew(1).name, "Laura")
        self.assertEqual(store.crew(1).hp, (200, 600))
        self.assertEqual(store.item(1).weapon, 500)
        self.assertEqual(store.missile(4).shield_damage, 500)

    def test_shield_room_capacity_is_kept_in_points(self):
        store = DataStore(FIXTURES)
        self.assertEqual(store.room(8).capacity, 2)

    def test_manifest_mismatch_raises_data_error(self):
        with self.assertRaises(DataError):
            DataStore(FIXTURES, manifest_path=BAD_MANIFEST)
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m unittest tests.test_data -v`

Expected: FAIL with `ModuleNotFoundError` or `NameError`.

- [ ] **Step 3: Implement the models and the data store**

Create the dataclasses from "Shared Interfaces". `DataStore` reads JSON files whose top-level object is the pixyship `data` mapping keyed by id. Convert every HP, defense and damage value to hundredths with `round(value * 100)`; this includes `DefaultDefenceBonus`. Keep room `capacity` and shield capacity in points. Convert crew stat ranges `[min, max]` to `(min * 100, max * 100)` and use `max_level` from the game XML when available, otherwise 40. `room()` resolves damage fields from the room record; when a field is missing, fall back to the linked missile design if the game XML path is available. Raise `DataError` with the missing id and file path.

When `manifest_path` is given, verify the SHA-256 of every cache file before using it. A missing file or hash mismatch raises `DataError` naming the file and the expected hash.

Add `pyproject.toml` with the package under `src/`, then install it editable:

```toml
[project]
name = "pss-battle-sim"
version = "0.1.0"
requires-python = ">=3.11"
```

Run: `python -m pip install -e .`

- [ ] **Step 4: Run the tests to verify they pass**

Run: `python -m unittest tests.test_data -v`

Expected: PASS, 5 tests.

- [ ] **Step 5: Commit**

Message: `feat: add data store and core models`

---

## Task 1b: Data acquisition and manifest generation

**Files:**
- Create: `src/pss_sim/fetch.py`
- Create: `tests/test_fetch.py`

**Interfaces:**
- Consumes: `DataStore`, `DataError`.
- Produces: `fetch_pixyship(cache_dir: Path, opener=urlopen) -> dict[str, str]`, `build_manifest(cache_dir: Path, game_data_dir: Path) -> dict`.

- [ ] **Step 1: Write the failing tests**

```python
class FetchTest(unittest.TestCase):
    def test_fetch_writes_api_data_and_returns_hashes(self):
        hashes = fetch_pixyship(TMP_DIR, opener=FakeOpener())
        self.assertTrue((TMP_DIR / "rooms.json").exists())
        self.assertEqual(len(hashes["rooms.json"]), 64)

    def test_build_manifest_hashes_cache_and_game_xml(self):
        manifest = build_manifest(TMP_DIR, GAME_FIXTURES)
        self.assertIn("rooms.json", manifest["files"])
        self.assertIn("RoomDesigns.txt", manifest["files"])
        self.assertEqual(manifest["schema_version"], 1)

    def test_missing_game_xml_raises_data_error(self):
        with self.assertRaises(DataError):
            build_manifest(TMP_DIR, EMPTY_DIR)
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m unittest tests.test_fetch -v`

Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement the fetcher**

`fetch_pixyship` downloads `rooms`, `ships`, `crew`, `missiles` and `items` from `https://pixyship.com/api/<name>` with the required JSON headers, extracts the `data` mapping and writes one JSON file per endpoint. It returns a SHA-256 per file. `build_manifest` hashes every cache file plus `RoomDesigns.txt`, `CharacterDesigns.txt`, `MissileDesigns.txt`, `ConditionTypes.txt` and `ActionTypes.txt`, and writes `data/cache/manifest.json` with `schema_version`, `created_at` and `files`. Tests inject a fake opener and never touch the network.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `python -m unittest tests.test_fetch -v`

Expected: PASS, 3 tests.

- [ ] **Step 5: Commit**

Message: `feat: fetch and pin data snapshots`

---

## Task 2: Builder URL parser and layout validation

**Files:**
- Create: `src/pss_sim/builder.py`
- Create: `tests/test_builder.py`
- Modify: `tests/fixtures/ships.json` if the hull mask fixture is incomplete.

**Interfaces:**
- Consumes: `DataStore`, `Hull`, `RoomDesign`, `Ship`.
- Produces: `parse_builder_url`, `build_ship`, `build_room_graph`, `BuilderError`, `LayoutError`.

- [ ] **Step 1: Write the failing tests**

```python
class BuilderTest(unittest.TestCase):
    def test_parses_ship_and_room_placements(self):
        parsed = parse_builder_url("https://pixyship.com/builder?ship=2&rooms=3,4,6-5,4,6")
        self.assertEqual(parsed.hull_id, 2)
        self.assertEqual(parsed.placements[0], RoomPlacement(3, 4, 6))

    def test_unknown_room_design_names_the_id(self):
        spec = make_ship_spec("https://pixyship.com/builder?ship=2&rooms=3,4,999999")
        with self.assertRaises(BuilderError) as ctx:
            build_ship(spec, STORE, "attacker")
        self.assertIn("999999", str(ctx.exception))

    def test_overlapping_rooms_raise_layout_error(self):
        spec = make_ship_spec("https://pixyship.com/builder?ship=2&rooms=3,4,6-3,4,6")
        with self.assertRaises(LayoutError):
            build_ship(spec, STORE, "attacker")

    def test_room_outside_hull_raises_layout_error(self):
        spec = make_ship_spec("https://pixyship.com/builder?ship=2&rooms=15,8,6")
        with self.assertRaises(LayoutError):
            build_ship(spec, STORE, "attacker")

    def test_shield_max_comes_from_shield_room_capacity(self):
        ship = build_ship(SHIELD_SPEC, STORE, "attacker")
        self.assertEqual(ship.shield_max, 200)
        self.assertEqual(ship.shield, 200)
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m unittest tests.test_builder -v`

Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement the parser and validator**

`parse_builder_url` reads `ship` and `rooms` query parameters. Reject missing values, non-integers, negative coordinates, duplicate placements and malformed room triplets with `BuilderError`. `build_ship`:
1. Loads the hull and every design.
2. Rejects unknown ids with `BuilderError` naming the id.
3. Rejects overlap, out-of-mask and `min_ship_level > hull.level` with `LayoutError`.
4. Assigns instance ids `"<side>-<index>"` in placement order.
5. Sets `hp_max` with `room_hp_max(design)`.
6. Sets `shield_max` to the sum of `capacity * 100` of Shield rooms and starts the shield full.
7. Calls `build_room_graph` to create side-by-side floor edges, lift edges and vent edges.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `python -m unittest tests.test_builder -v`

Expected: PASS, 5 tests.

- [ ] **Step 5: Commit**

Message: `feat: parse and validate pixyship builder layouts`

---

## Task 3: Scenario parser

**Files:**
- Create: `src/pss_sim/scenario.py`
- Create: `tests/fixtures/level1-scenario.json`
- Create: `tests/test_scenario.py`

**Interfaces:**
- Consumes: `DataStore`, `AICommand`.
- Produces: `Scenario`, `ShipSpec`, `RoomOverride`, `CrewSpec`, `load_scenario`, `ScenarioError`.

- [ ] **Step 1: Write the failing tests**

```python
class ScenarioTest(unittest.TestCase):
    def test_loads_two_ships_and_ai_scripts(self):
        scenario = load_scenario(SCENARIO_PATH, STORE)
        self.assertEqual(scenario.seed, 12345)
        self.assertEqual(scenario.attacker.room_overrides["3,4"].power, 2)
        self.assertEqual(scenario.attacker.crew[0].design_id, 1)
        self.assertEqual(scenario.attacker.room_overrides["3,4"].ai[0].condition_type_id, 18)

    def test_unknown_condition_raises_scenario_error(self):
        with self.assertRaises(ScenarioError):
            load_scenario(BAD_CONDITION_PATH, STORE)
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m unittest tests.test_scenario -v`

Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement the parser**

Parse the JSON schema from the spec. Validate required keys, positive `seed`, non-negative `max_frames`, known condition and action ids, known crew and item ids, and room keys that exist in the built ship. Raise `ScenarioError` with the JSON path.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `python -m unittest tests.test_scenario -v`

Expected: PASS, 2 tests.

- [ ] **Step 5: Commit**

Message: `feat: load scenarios with crew and AI scripts`

---

## Task 3b: Crew stats by level and equipment

**Files:**
- Create: `src/pss_sim/crew_stats.py`
- Create: `tests/test_crew_stats.py`

**Interfaces:**
- Consumes: `CrewDesign`, `CrewSpec`, `ItemDesign`, `DataStore`, `CrewStats`.
- Produces: `resolve_crew_stats(design: CrewDesign, level: int, equipment: list[int], data: DataStore) -> CrewStats`, `build_crew(spec: CrewSpec, data: DataStore, side: str, index: int) -> Crew`.

- [ ] **Step 1: Write the failing tests**

```python
class CrewStatsTest(unittest.TestCase):
    def test_level_scales_linearly_between_min_and_max(self):
        design = STORE.crew(1)
        self.assertEqual(resolve_crew_stats(design, 1, [], STORE).hp, 200)
        self.assertEqual(resolve_crew_stats(design, 20, [], STORE).hp, 395)
        self.assertEqual(resolve_crew_stats(design, 40, [], STORE).hp, 600)

    def test_equipment_adds_stat_bonuses(self):
        stats = resolve_crew_stats(STORE.crew(1), 1, [2], STORE)
        self.assertEqual(stats.hp, 700)

    def test_unknown_item_raises_data_error(self):
        with self.assertRaises(DataError):
            resolve_crew_stats(STORE.crew(1), 1, [999999], STORE)

    def test_level_out_of_range_raises_scenario_error(self):
        with self.assertRaises(ScenarioError):
            resolve_crew_stats(STORE.crew(1), 41, [], STORE)
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m unittest tests.test_crew_stats -v`

Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement the resolver**

Linear interpolation with rounding: `value = low + ((high - low) * (level - 1) + (max_level - 1) // 2) // (max_level - 1)`, using integer arithmetic. All values are hundredths. Add item bonuses from `DataStore.item`. Reject levels below 1 or above `max_level` with `ScenarioError`. `build_crew` calls the resolver, copies the stats into the `Crew` fields and sets `room_instance_id`. Tag the interpolation `provisional` until Phase 0 confirms the client progression curve. Add fixture item 2 with `hp=500` (5.00 HP) so the equipment test is exact.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `python -m unittest tests.test_crew_stats -v`

Expected: PASS, 4 tests.

- [ ] **Step 5: Commit**

Message: `feat: resolve crew stats by level and equipment`

---

## Task 4: Frame-based reload scheduler

**Files:**
- Create: `src/pss_sim/engine.py`
- Create: `tests/test_reload.py`

**Interfaces:**
- Consumes: `Room`, `RoomDesign`, `Mechanics`, `Crew`.
- Produces: `tick_weapon(room: Room, mechanics: Mechanics, crew: list[Crew]) -> bool`.

- [ ] **Step 1: Write the failing tests**

```python
class ReloadTest(unittest.TestCase):
    def test_bt10_fires_17_times_in_1917_frames(self):
        room = make_room(reload_frames=110)
        shots = sum(tick_weapon(room, NEUTRAL, []) for _ in range(1917))
        self.assertEqual(shots, 17)

    def test_mlz10_fires_9_times_in_1917_frames(self):
        room = make_room(reload_frames=195)
        shots = sum(tick_weapon(room, NEUTRAL, []) for _ in range(1917))
        self.assertEqual(shots, 9)

    def test_zero_reload_never_fires(self):
        room = make_room(reload_frames=0)
        self.assertFalse(any(tick_weapon(room, NEUTRAL, []) for _ in range(100)))

    def test_reload_modifier_changes_the_interval(self):
        room = make_room(reload_frames=110)
        shots = sum(tick_weapon(room, FixedMechanics(reload_modifier=200), []) for _ in range(1917))
        self.assertEqual(shots, 34)
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m unittest tests.test_reload -v`

Expected: FAIL with `NameError`.

- [ ] **Step 3: Implement `tick_weapon`**

Compute `modifier = max(1, mechanics.reload_modifier(room, crew))` and `effective = max(1, design.reload_frames * 100 // modifier)`. Clamp `reload_remaining` to `effective`, then decrement by one. When it reaches zero or below, set it back to `effective` and return `True`. A design with `reload_frames == 0` never fires.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `python -m unittest tests.test_reload -v`

Expected: PASS, 4 tests.

- [ ] **Step 5: Commit**

Message: `feat: implement frame-based reload scheduling`

---

## Task 5: Power allocation and room HP

**Files:**
- Create: `src/pss_sim/power.py`
- Create: `tests/test_power.py`

**Interfaces:**
- Consumes: `Ship`, `Room`, `room_hp_max` from Task 1.
- Produces: `allocate_power(ship: Ship) -> None`, `max_usable_power(room: Room) -> int`.

- [ ] **Step 1: Write the failing tests**

```python
class PowerTest(unittest.TestCase):
    def test_damaged_room_cannot_use_more_power_than_hp(self):
        ship = make_ship(rooms=[make_room(power_use=3, hp=250)])
        allocate_power(ship)
        self.assertEqual(ship.rooms["A-0"].assigned_power, 2)

    def test_non_powered_room_gets_defence_bonus_not_zero_hp(self):
        design = make_design(power_use=0, power_gen=0, default_defence_bonus=400)
        self.assertEqual(room_hp_max(design), 40000)

    def test_zero_defence_room_gets_base_hp(self):
        design = make_design(power_use=0, power_gen=0, default_defence_bonus=0)
        self.assertEqual(room_hp_max(design), 100)

    def test_power_never_exceeds_generation(self):
        ship = make_ship(reactor=2, rooms=[make_room(power_use=3), make_room(power_use=3)])
        allocate_power(ship)
        total = sum(r.assigned_power for r in ship.rooms.values())
        self.assertLessEqual(total, 2)
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m unittest tests.test_power -v`

Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement the power rules**

Total generation is the sum of `power_gen` of living reactor rooms. Total assigned power is capped at generation. A consumer's usable power is `min(assigned_power, floor(hp / 100), power_use)`. `room_hp_max` returns `max(power_use, power_gen) * 100` for powered rooms and `max(default_defence_bonus, BASE_ROOM_HP)` for rooms with no power. `default_defence_bonus` is already stored in hundredths.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `python -m unittest tests.test_power -v`

Expected: PASS, 4 tests.

- [ ] **Step 5: Commit**

Message: `feat: add power allocation and room HP rules`

---

## Task 6: Armor, shield and damage application

**Files:**
- Create: `src/pss_sim/combat.py`
- Create: `src/pss_sim/mechanics/__init__.py`
- Create: `src/pss_sim/mechanics/provisional.py`
- Create: `tests/test_combat.py`

**Interfaces:**
- Consumes: `Ship`, `Room`, `Mechanics`, `DamagePacket`.
- Produces: `DamagePacket`, `armor_contributions(ship: Ship, room: Room) -> int`, `recharge_shield(ship: Ship, mechanics: Mechanics) -> None`, `apply_damage(ship: Ship, room: Room, packet: DamagePacket, mechanics: Mechanics) -> None`.

```python
@dataclass(frozen=True)
class DamagePacket:
    system: int = 0
    hull: int = 0
    shield: int = 0
    character: int = 0
    direct_system: int = 0
```

- [ ] **Step 1: Write the failing tests**

```python
class CombatTest(unittest.TestCase):
    def test_armor_only_counts_adjacent_rooms(self):
        ship = make_ship_with_armor(adjacent=2, diagonal=1)
        self.assertEqual(armor_contributions(ship, ship.rooms["A-1"]), 200)

    def test_ap_damage_ignores_armor(self):
        room = make_room(hp=300)
        apply_damage(SHIP, room, DamagePacket(direct_system=100), MECHANICS)
        self.assertEqual(room.hp, 200)

    def test_shield_absorbs_shield_damage_and_clamps_at_zero(self):
        ship = make_ship(shield=50)
        apply_damage(ship, ship.rooms["A-0"], DamagePacket(shield=80), MECHANICS)
        self.assertEqual(ship.shield, 0)

    def test_surplus_system_damage_becomes_hull_damage(self):
        ship = make_ship(hull=500)
        room = make_room(hp=0)
        apply_damage(ship, room, DamagePacket(system=200), MECHANICS)
        self.assertEqual(ship.hull, 300)
        self.assertEqual(room.hp, 0)

    def test_shield_recharges_and_clamps_at_max(self):
        ship = make_ship(shield=0, shield_max=200)
        recharge_shield(ship, MECHANICS)
        self.assertEqual(ship.shield, 100)
        recharge_shield(ship, MECHANICS)
        recharge_shield(ship, MECHANICS)
        self.assertEqual(ship.shield, 200)
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m unittest tests.test_combat -v`

Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement the damage model**

Apply direct system damage first, ignoring armor. Then apply armor-reduced system damage. A destroyed room converts surplus system damage to hull damage. Shield damage reduces the shield pool and discards surplus. `recharge_shield` adds `mechanics.shield_recharge` to the shield pool and clamps at `shield_max`. Hull damage reduces hull HP and clamps at zero. Character damage is recorded for crew later. Keep damage counters separate from current HP.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `python -m unittest tests.test_combat -v`

Expected: PASS, 5 tests.

- [ ] **Step 5: Commit**

Message: `feat: add armor, shield and damage application`

---

## Task 7: AI condition and action engine

**Files:**
- Create: `src/pss_sim/ai.py`
- Create: `tests/test_ai.py`

**Interfaces:**
- Consumes: `AICommand`, `Ship`, `Room`, `Crew`, `DataStore`.
- Produces: `AIContext`, `process_room_ai(room: Room, enemy: Ship, commands: list[AICommand], ctx: AIContext) -> list[Event]`, `process_ship_ai(ship: Ship, enemy: Ship, frame: int, data: DataStore, rng: random.Random) -> list[Event]`, `choose_target(rooms: list[Room], category: str, ctx: AIContext) -> str | None`.

- [ ] **Step 1: Write the failing tests**

```python
class AITest(unittest.TestCase):
    def test_power_action_precedes_targeting(self):
        commands = [AICommand(1, 3), AICommand(1, 6)]
        events = process_room_ai(room, enemy, commands, ctx)
        self.assertEqual(events[0].type, "power_change")

    def test_only_one_action_per_type_per_frame(self):
        commands = [AICommand(1, 3), AICommand(1, 3)]
        events = process_room_ai(room, enemy, commands, ctx)
        self.assertEqual(len([e for e in events if e.type == "power_change"]), 1)

    def test_unsupported_condition_is_skipped_once(self):
        commands = [AICommand(999999, 3)]
        events = process_room_ai(room, enemy, commands, ctx)
        self.assertEqual(events, [])

    def test_same_random_target_for_same_category_in_one_frame(self):
        ctx = AIContext(rng=random.Random(7), frame=0)
        first = choose_target([room_a, room_b], "Laser", ctx)
        second = choose_target([room_a, room_b], "Laser", ctx)
        self.assertEqual(first, second)
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m unittest tests.test_ai -v`

Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement the AI engine**

Actions are grouped by priority: power, ammo and special power first; targeting second. Walk commands in script order. Skip a command when its action type already executed this frame. Evaluate conditions against the current state. Validate actions. Execute valid actions. Keep the last valid target. Select random targets with the provided `rng`, sharing the choice across same-category actions in the same frame. Unsupported conditions or actions return false, emit one `ai_unsupported` event per type id, and never raise.

Support the condition and action ids used by the fixtures first. Add a registry so new ids can be added without changing the loop.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `python -m unittest tests.test_ai -v`

Expected: PASS, 4 tests.

- [ ] **Step 5: Commit**

Message: `feat: evaluate room and crew AI commands`

---

## Task 8: Crew movement and repair

**Files:**
- Create: `src/pss_sim/crew.py`
- Create: `tests/test_crew.py`

**Interfaces:**
- Consumes: `Ship`, `Crew`, `Room`, `Mechanics`, `build_room_graph` from Task 2.
- Produces: `shortest_path(graph, start, goal) -> list[str]`, `tick_crew(ship: Ship, mechanics: Mechanics, frame: int) -> list[Event]`.

- [ ] **Step 1: Write the failing tests**

```python
class CrewTest(unittest.TestCase):
    def test_side_by_side_rooms_are_connected(self):
        graph = build_room_graph(make_ship_with_two_rooms(3, 4, 5, 4))
        self.assertIn("A-1", graph["A-0"])

    def test_lift_connects_floors_but_vents_do_not(self):
        graph = build_room_graph(make_ship_with_lift())
        self.assertIn("A-2", graph["A-1"])
        self.assertNotIn("A-3", graph["A-1"])

    def test_repair_increases_hp_but_not_above_max(self):
        room = make_room(hp=100, hp_max=300)
        crew = make_crew(repair=50, room="A-0")
        tick_crew(make_ship(rooms=[room], crew=[crew]), MECHANICS, 0)
        self.assertEqual(room.hp, 150)

    def test_unreachable_target_is_not_moved_to(self):
        crew = make_crew(room="A-0")
        crew.target_room_instance_id = "A-9"
        events = tick_crew(make_ship(rooms=[make_room()], crew=[crew]), MECHANICS, 0)
        self.assertEqual(events, [])
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m unittest tests.test_crew -v`

Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement movement and repair**

Build the room graph from geometry: side-by-side rooms with floors on the same row, lifts stacked vertically on the same column, and vents on a floor row. Movement uses BFS. A crew member moves one room per `walking_interval` frames; use a provisional interval of 40 frames and tag it `provisional`. When the crew is in the target room and the target is friendly, repair `mechanics.repair_per_frame(crew)` per room frame and clamp at `hp_max`. Emit `crew_move` and `crew_repair` events.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `python -m unittest tests.test_crew -v`

Expected: PASS, 4 tests.

- [ ] **Step 5: Commit**

Message: `feat: add crew movement and repair`

---

## Task 8b: Supported crew special abilities

**Files:**
- Create: `src/pss_sim/abilities.py`
- Create: `tests/test_abilities.py`

**Interfaces:**
- Consumes: `Crew`, `Ship`, `Event`, `Crew.ability_used`.
- Produces: `use_ability(crew: Crew, ship: Ship, enemy: Ship, frame: int) -> list[Event]`.

- [ ] **Step 1: Write the failing tests**

```python
class AbilitiesTest(unittest.TestCase):
    def test_heal_room_ability_restores_target_room_hp(self):
        crew = make_crew(ability=100, room="A-0")
        crew.target_room_instance_id = "A-0"
        room = make_room(hp=100, hp_max=300)
        events = use_ability(crew, make_ship(rooms=[room], crew=[crew]), ENEMY, 0)
        self.assertEqual(room.hp, 200)
        self.assertTrue(crew.ability_used)

    def test_unsupported_ability_is_logged_and_consumed(self):
        crew = make_crew(ability=13, room="A-0")
        crew.target_room_instance_id = "A-0"
        events = use_ability(crew, make_ship(crew=[crew]), ENEMY, 0)
        self.assertEqual(events[0].type, "ability_unsupported")

    def test_ability_does_not_fire_twice(self):
        crew = make_crew(ability=5, room="A-0")
        crew.ability_used = True
        self.assertEqual(use_ability(crew, SHIP, ENEMY, 0), [])
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m unittest tests.test_abilities -v`

Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement the supported ability subset**

v1 supports `HealRoomHp` (5), `HealSelfHp` (1), `HealSameRoomCharacters` (2) and `DeductReload` (4), using the ability value from the crew design as a hundredths amount. Teleport, clone, summon, polymorph, mimic and other board/craft abilities are unsupported: emit one `ability_unsupported` event, set `ability_used = True` and do not change state. Every ability fires at most once per battle.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `python -m unittest tests.test_abilities -v`

Expected: PASS, 3 tests.

- [ ] **Step 5: Commit**

Message: `feat: add supported crew special abilities`

---

## Task 9: Battle loop, missiles and outcome

**Files:**
- Modify: `src/pss_sim/engine.py`
- Create: `tests/test_engine.py`

**Interfaces:**
- Consumes: everything above.
- Produces: `MissileInFlight`, `launch_missile(ship: Ship, enemy: Ship, room: Room, missile: MissileDesign) -> MissileInFlight`, `tick_missiles(ship: Ship, enemy: Ship, mechanics: Mechanics, frame: int) -> list[Event]`, `BattleEngine(scenario, data, mechanics).run() -> BattleResult`.

```python
@dataclass
class MissileInFlight:
    side: str
    source_room: str
    target_room: str
    remaining_frames: int
    packet: DamagePacket
```

- [ ] **Step 1: Write the failing tests**

```python
class EngineTest(unittest.TestCase):
    def test_laser_destroys_unarmed_ship(self):
        result = run_fixture("laser_vs_dummy")
        self.assertEqual(result.outcome, "attacker_won")
        self.assertEqual(result.defender.hull, 0)

    def test_timeout_is_a_draw(self):
        result = run_fixture("no_weapons", max_frames=100)
        self.assertEqual(result.outcome, "draw")

    def test_same_seed_produces_identical_result(self):
        a = run_fixture("laser_vs_dummy", seed=7)
        b = run_fixture("laser_vs_dummy", seed=7)
        self.assertEqual(a, b)

    def test_hp_never_goes_negative(self):
        result = run_fixture("overkill")
        self.assertGreaterEqual(result.defender.hull, 0)
        self.assertGreaterEqual(result.defender.shield, 0)

    def test_missile_launch_creates_flight_event(self):
        missile = launch_missile(ATTACKER, DEFENDER, WEAPON_ROOM, ROCKET)
        self.assertGreater(missile.remaining_frames, 0)
        self.assertEqual(missile.side, "attacker")

    def test_missile_applies_damage_after_flight(self):
        missile = launch_missile(ATTACKER, DEFENDER, WEAPON_ROOM, ROCKET)
        for _ in range(missile.remaining_frames):
            events = tick_missiles(ATTACKER, DEFENDER, MECHANICS, 0)
        self.assertIn("missile_hit", [e.type for e in events])

    def test_missile_dodge_is_seeded_and_can_skip_damage(self):
        dodging = FixedMechanics(dodge_chance=10000)
        result = run_fixture("missile_vs_dummy", mechanics=dodging, seed=7)
        self.assertEqual(result.defender.hull, result.defender.hull_max)
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m unittest tests.test_engine -v`

Expected: FAIL with `ModuleNotFoundError` or `AttributeError`.

- [ ] **Step 3: Implement the frame loop**

Each frame, in order: room AI, crew AI, power allocation, reload ticks, weapon fire, missile flight, damage application, crew movement and repair, status effects (none in v1), outcome check. Stop when hull reaches zero or `max_frames` is reached. Record every event with the frame number. Use a single `random.Random(seed)` for all random decisions.

Build every `Crew` with `build_crew` so level and equipment stats are applied. Tick each weapon with `tick_weapon(room, mechanics, crew_in_room)`. When a Shield room's reload completes, call `recharge_shield(ship, mechanics)`.

Missile flight frames are provisional: `distance_px = (attacker.hull.columns + defender.hull.columns) * 25`, `flight_frames = max(1, distance_px // missile.speed)`. `launch_missile` appends the missile to `ship.missiles`. Missile damage is a `DamagePacket` built from the missile design. Before applying it, call `mechanics.missile_dodge_chance(defender)` and skip the hit when `rng.randrange(10000) < chance`.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `python -m unittest tests.test_engine -v`

Expected: PASS, 7 tests.

- [ ] **Step 5: Commit**

Message: `feat: run frame-based battles to completion`

---

## Task 10: Reports and timeline

**Files:**
- Create: `src/pss_sim/report.py`
- Create: `src/pss_sim/timeline.py`
- Create: `tests/test_report.py`

**Interfaces:**
- Consumes: `BattleResult`, `Event`.
- Produces: `build_native_report(result) -> dict`, `to_game_report(result) -> dict`, `write_report(result, out_dir) -> None`, `write_timeline(events, path) -> None`.

- [ ] **Step 1: Write the failing tests**

```python
class ReportTest(unittest.TestCase):
    def test_native_report_has_outcome_and_frames(self):
        report = build_native_report(RESULT)
        self.assertEqual(report["outcome"], "attacker_won")
        self.assertEqual(report["frames"], 1917)

    def test_game_report_matches_battlestats_keys(self):
        report = to_game_report(RESULT)
        self.assertIn("battleReport", report)
        self.assertIn("a", report["battleReport"])
        self.assertIn("e", report["battleReport"])
        self.assertIn("f", report["battleReport"])

    def test_timeline_is_one_json_object_per_line(self):
        write_timeline(RESULT.events, TMP_PATH)
        lines = TMP_PATH.read_text().splitlines()
        self.assertTrue(all(json.loads(line) for line in lines))
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m unittest tests.test_report -v`

Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement the report adapters**

The native report uses readable keys from the spec. The game report uses the PSS-BattleStats single-letter schema: `a` and `b` for ships, `e` for outcome, `f` for last frame. Map outcome values: attacker win 1, defender win 2, draw 4. Fill unmodeled fields with zero. Write `report.json`, `game_report.json` and `timeline.jsonl`.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `python -m unittest tests.test_report -v`

Expected: PASS, 3 tests.

- [ ] **Step 5: Commit**

Message: `feat: emit native and game-compatible reports`

---

## Task 11: CLI and level 1 smoke scenario

**Files:**
- Create: `src/pss_sim/cli.py`
- Create: `scenarios/level1-smoke.json`
- Create: `tests/test_cli.py`

**Interfaces:**
- Consumes: `load_scenario`, `BattleEngine`, `write_report`, `write_timeline`.
- Produces: `main(argv: list[str]) -> int`.

- [ ] **Step 1: Write the failing tests**

```python
class CliTest(unittest.TestCase):
    def test_cli_writes_reports_and_prints_winner(self):
        code = main(["--scenario", str(SCENARIO), "--out", str(TMP_DIR), "--seed", "7"])
        self.assertEqual(code, 0)
        self.assertTrue((TMP_DIR / "report.json").exists())
        self.assertTrue((TMP_DIR / "game_report.json").exists())
        self.assertTrue((TMP_DIR / "timeline.jsonl").exists())

    def test_cli_rejects_unknown_room_with_clear_error(self):
        code = main(["--scenario", str(BAD_SCENARIO), "--out", str(TMP_DIR)])
        self.assertEqual(code, 2)
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m unittest tests.test_cli -v`

Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement the CLI**

`--scenario`, `--out`, `--seed`, `--data-cache`, `--game-data`. Default data cache is `data/cache`, default game data is the local Steam path. Print the summary from the spec. Return 0 on success, 2 on validated input error, 1 on unexpected error. Create `scenarios/level1-smoke.json` with a real level 1 hull and at least one reactor and one weapon.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `python -m unittest tests.test_cli -v`

Expected: PASS, 2 tests.

- [ ] **Step 5: Commit**

Message: `feat: add CLI and level 1 smoke scenario`

---

## Task 12: Calibration harness

**Files:**
- Create: `src/pss_sim/calibrate.py`
- Create: `tests/test_calibrate.py`

**Interfaces:**
- Consumes: PSS-BattleStats JSON, `BattleResult`.
- Produces: `compare_reports(expected: dict, actual: dict) -> dict`, `format_comparison(metrics: dict) -> str`.

- [ ] **Step 1: Write the failing tests**

```python
class CalibrateTest(unittest.TestCase):
    def test_identical_reports_have_zero_error(self):
        metrics = compare_reports(REPORT, REPORT)
        self.assertEqual(metrics["hull_damage_abs_error"], 0)

    def test_shot_count_mismatch_is_reported(self):
        expected = copy.deepcopy(REPORT)
        expected["battleReport"]["a"]["a"]["1"]["o"] = 17
        actual = copy.deepcopy(REPORT)
        actual["battleReport"]["a"]["a"]["1"]["o"] = 16
        metrics = compare_reports(expected, actual)
        self.assertEqual(metrics["shot_count_abs_error"], 1)

    def test_missing_field_is_reported_not_raised(self):
        metrics = compare_reports({}, REPORT)
        self.assertIn("missing_fields", metrics)
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m unittest tests.test_calibrate -v`

Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement the comparison**

Compare outcome, last frame, hull damage, shield damage, per-room damage and shot counts. Return absolute and relative errors, plus a `missing_fields` list. `format_comparison` prints a table. Add a CLI subcommand `calibrate --expected report.json --actual game_report.json`.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `python -m unittest tests.test_calibrate -v`

Expected: PASS, 3 tests.

- [ ] **Step 5: Commit**

Message: `feat: add battle report calibration harness`

---

## Phase 0 spike (runs in parallel, not a code task)

The engine uses `ProvisionalMechanics` until this spike returns. It does not block Tasks 1 to 12.

- [ ] Download Cpp2IL or Il2CppDumper.
- [ ] Dump `GameAssembly.dll` with `global-metadata.dat`.
- [ ] Locate `BattleFrameController`, `CalculateDamageReductionPercent`, `CalculateReloadModifier`, `DealDamage` and `FireWeaponAtTarget`.
- [ ] Write `docs/client-mechanics.md` with each recovered formula, its method and its evidence level.
- [ ] Replace the matching `ProvisionalMechanics` methods with `ClientMechanics` and add a regression test for each formula.

Acceptance: armor, reload, damage application, shield recharge and frame update order are documented or explicitly marked unrecoverable. If unrecoverable, keep `ProvisionalMechanics` and record the limitation in the spec.

## Final verification

- [ ] Run `python -m unittest discover -s tests -v`. Expected: all tests pass.
- [ ] Run the level 1 smoke scenario twice with the same seed. Expected: identical `report.json`.
- [ ] Run the scenario with two seeds. Expected: valid reports, possibly different outcomes.
- [ ] Parse `game_report.json` with the PSS-BattleStats model or the Python mirror. Expected: no schema errors.
- [ ] Check `git status`. Expected: clean.
