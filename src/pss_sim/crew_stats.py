"""Resolve crew stats from level and equipment."""

from __future__ import annotations

from .data import DataStore
from .model import Crew, CrewDesign, CrewSpec, CrewStats
from .scenario import ScenarioError


def _interpolate(
    pair: tuple[int, int],
    level: int,
    max_level: int,
    progression_type: str,
) -> int:
    low, high = pair
    if max_level <= 1:
        return low
    exponent = {"EaseIn": 2.0, "EaseOut": 0.5}.get(progression_type, 1.0)
    fraction = ((level - 1) / (max_level - 1)) ** exponent
    return int(round(low + (high - low) * fraction))


def resolve_crew_stats(
    design: CrewDesign,
    level: int,
    equipment: list[int],
    data: DataStore,
) -> CrewStats:
    if level < 1 or level > design.max_level:
        raise ScenarioError(
            f"crew level {level} is outside 1..{design.max_level}"
        )
    progression = design.progression_type
    values = {
        "hp": _interpolate(design.hp, level, design.max_level, progression),
        "attack": _interpolate(design.attack, level, design.max_level, progression),
        "repair": _interpolate(design.repair, level, design.max_level, progression),
        "weapon": _interpolate(design.weapon, level, design.max_level, progression),
        "science": _interpolate(
            design.science, level, design.max_level, progression
        ),
        "pilot": _interpolate(design.pilot, level, design.max_level, progression),
        "engine": _interpolate(design.engine, level, design.max_level, progression),
        "ability": _interpolate(design.ability, level, design.max_level, progression),
        "fire_resist": design.fire_resist,
    }
    for item_id in equipment:
        item = data.item(item_id)
        values["hp"] += item.hp
        values["attack"] += item.attack
        values["repair"] += item.repair
        values["weapon"] += item.weapon
        values["science"] += item.science
        values["pilot"] += item.pilot
        values["engine"] += item.engine
        values["ability"] += item.ability
        values["fire_resist"] += item.fire_resist
    return CrewStats(**values)


def build_crew(
    spec: CrewSpec,
    data: DataStore,
    side: str,
    index: int,
) -> Crew:
    design = data.crew(spec.design_id)
    stats = resolve_crew_stats(design, spec.level, spec.equipment, data)
    return Crew(
        instance_id=f"{side}-{index}",
        design=design,
        level=spec.level,
        hp_max=stats.hp,
        hp=stats.hp,
        room_instance_id=spec.room,
        target_room_instance_id=None,
        ai=list(spec.ai),
        attack=stats.attack,
        repair=stats.repair,
        weapon=stats.weapon,
        science=stats.science,
        pilot=stats.pilot,
        engine=stats.engine,
        ability=stats.ability,
        ability_type=design.ability_type,
        fire_resist=stats.fire_resist,
        initial_room_instance_id=spec.room,
        side=side,
    )
