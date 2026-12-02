"""Core data model shared by input, engine and reports."""

from __future__ import annotations

from dataclasses import dataclass, field

BASE_ROOM_HP = 100

# client: BattleFrameController.FRAME_SIZE = 40 in the static constructor.
TICKS_PER_SECOND = 40
BATTLE_TIME_LIMIT_FRAMES = 3 * 60 * TICKS_PER_SECOND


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
    healing: int = 0
    cooldown_frames: int = 0
    sprite_source: int = 0
    sprite_x: int = 0
    sprite_y: int = 0
    sprite_width: int = 0
    sprite_height: int = 0
    range_units: int = 0
    min_range_units: int = 0
    manufacture_type: str = "None"
    craft_design_id: int = 0
    manufacture_capacity: int = 0
    missile_design_id: int = 0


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
    ability_type: int
    fire_resist: int
    progression_type: str = "Linear"
    special_ability: str = ""
    portrait: str = ""
    portrait_source: int = 0
    portrait_x: int = 0
    portrait_y: int = 0
    portrait_width: int = 0
    portrait_height: int = 0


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
    fire_resist: int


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
    craft_damage: int = 0
    sprite_id: int = 0
    sprite_source: int = 0
    sprite_x: int = 0
    sprite_y: int = 0
    sprite_width: int = 0
    sprite_height: int = 0


@dataclass(frozen=True)
class CraftDesign:
    """Craft design from CraftDesigns.txt; hp and damage are in hundredths."""

    design_id: int
    name: str
    hp: int
    flight_speed: int
    attack_distance: int
    attack_range: int
    reload: int
    cooldown: int
    sprite_id: int
    missile_design_id: int
    volley: int
    volley_delay: int
    attack_type: str
    target_type: str
    pathing_type: str


@dataclass(frozen=True)
class ConditionType:
    type_id: int
    name: str
    category: str
    comparison: str
    parameter_value: int
    required_research: int = -1
    room_type: str = "None"
    room_category: str = "None"


@dataclass(frozen=True)
class ActionType:
    type_id: int
    name: str
    category: str
    key: str
    parameter_value: int
    required_research: int = -1
    room_type: str = "None"
    room_category: str = "None"


@dataclass
class AICommand:
    condition_type_id: int
    action_type_id: int
    condition_params: dict[str, int] = field(default_factory=dict)
    action_params: dict[str, int] = field(default_factory=dict)


@dataclass
class RoomOverride:
    power: int = 0
    ammo: int = 0
    ai: list[AICommand] = field(default_factory=list)


@dataclass
class CrewSpec:
    design_id: int
    level: int
    room: str
    equipment: list[int] = field(default_factory=list)
    ai: list[AICommand] = field(default_factory=list)


@dataclass
class ShipSpec:
    builder_url: str
    room_overrides: dict[str, RoomOverride] = field(default_factory=dict)
    crew: list[CrewSpec] = field(default_factory=list)


@dataclass(frozen=True)
class DamagePacket:
    system: int = 0
    hull: int = 0
    shield: int = 0
    character: int = 0
    direct_system: int = 0


@dataclass
class MissileInFlight:
    side: str
    source_room: str
    target_room: str
    remaining_frames: int
    packet: DamagePacket
    sprite_id: int = 0
    sprite_source: int = 0
    sprite_x: int = 0
    sprite_y: int = 0
    sprite_width: int = 0
    sprite_height: int = 0


@dataclass
class Craft:
    instance_id: str
    side: str
    design: CraftDesign
    carrier_room: str
    hp: int
    distance: int
    target_room: str | None = None
    reload_remaining: int = 0
    attack_delay: int = 0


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
    damage_taken: int = 0
    repaired: int = 0
    shots_fired: int = 0
    missiles_fired: int = 0
    volley_remaining: int = 0
    volley_interval: int = 0
    volley_delay_remaining: int = 0
    hp_initial: int = 0
    power_initial: int = 0
    ammo_initial: int = 0
    ammo_name: str = ""
    desired_power: int = -1
    heal_cooldown: int = 0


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
    ability_type: int
    fire_resist: int
    ability_used: bool = False
    move_cooldown: int = 0
    repair_cooldown: int = 0
    initial_room_instance_id: str = ""
    side: str = ""
    on_enemy_ship: bool = False
    combat_cooldown: int = 0
    stun_frames: int = 0


@dataclass
class Ship:
    side: str
    hull_design: Hull
    rooms: dict[str, Room]
    crew: list[Crew]
    hull_max: int
    hull: int
    shield_max: int
    shield: int
    room_graph: dict[str, set[str]]
    missiles: list[MissileInFlight] = field(default_factory=list)
    crafts: list[Craft] = field(default_factory=list)
    shield_damage_taken: int = 0
    hull_damage_taken: int = 0
    evasion: int = 0
    evasion_max: int = 0
    evasion_initial: int = 0
    evasion_max_initial: int = 0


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
    seed: int = 0
    data_manifest_hash: str = ""


def room_hp_max(design: RoomDesign) -> int:
    """Return the room's maximum HP in hundredths.

    Powered rooms use their power value. Rooms without power use their innate
    defense, with BASE_ROOM_HP as a non-zero floor until Phase 0 confirms the
    client rule.
    """
    if design.power_use or design.power_gen:
        return max(design.power_use, design.power_gen) * 100
    return max(design.default_defence_bonus, BASE_ROOM_HP)
