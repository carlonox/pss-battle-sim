"""Load battle scenarios with ships, crew, equipment and AI scripts."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .builder import BuilderError, LayoutError, build_ship, parse_builder_url
from .data import DataError, DataStore
from .model import (
    AICommand,
    BATTLE_TIME_LIMIT_FRAMES,
    CrewSpec,
    RoomOverride,
    ShipSpec,
)


class ScenarioError(Exception):
    """Raised when a scenario file is malformed or references unknown data."""


# Base AI and the first Python research tier. Higher tiers are out of scope.
ALLOWED_AI_RESEARCH = {0, 94}


def _validate_ai_research(
    item,
    kind: str,
    index: int,
    path: Path,
) -> None:
    if item.required_research < 0:
        raise ScenarioError(
            f"{path}: ai[{index}] {kind} {item.type_id} has no research metadata; "
            "regenerate the data cache"
        )
    if item.required_research not in ALLOWED_AI_RESEARCH:
        raise ScenarioError(
            f"{path}: ai[{index}] {kind} {item.type_id} requires AI research "
            f"{item.required_research}; only base AI and Python Lv1 are in scope"
        )


@dataclass
class Scenario:
    seed: int
    max_frames: int
    attacker: ShipSpec
    defender: ShipSpec


def _require_dict(value: object, field: str, path: Path) -> dict:
    if not isinstance(value, dict):
        raise ScenarioError(f"{path}: {field} must be an object")
    return value


def _require_int(value: object, field: str, path: Path) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ScenarioError(f"{path}: {field} must be an integer")
    return value


def _parse_ai(raw: object, data: DataStore, path: Path) -> list[AICommand]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ScenarioError(f"{path}: ai must be a list")
    commands: list[AICommand] = []
    for index, item in enumerate(raw):
        item = _require_dict(item, f"ai[{index}]", path)
        condition_id = _require_int(
            item.get("condition"), f"ai[{index}].condition", path
        )
        action_id = _require_int(item.get("action"), f"ai[{index}].action", path)
        try:
            condition = data.condition(condition_id)
            action = data.action(action_id)
        except DataError as exc:
            raise ScenarioError(
                f"{path}: ai[{index}] references unknown condition or action"
            ) from exc
        _validate_ai_research(condition, "condition", index, path)
        _validate_ai_research(action, "action", index, path)
        condition_params = item.get("condition_params", {})
        action_params = item.get("action_params", {})
        if not isinstance(condition_params, dict) or not isinstance(
            action_params, dict
        ):
            raise ScenarioError(f"{path}: ai[{index}] params must be objects")
        commands.append(
            AICommand(
                condition_type_id=condition_id,
                action_type_id=action_id,
                condition_params={
                    str(key): int(value)
                    for key, value in condition_params.items()
                },
                action_params={
                    str(key): int(value) for key, value in action_params.items()
                },
            )
        )
    return commands


def _parse_ship(
    raw: object,
    data: DataStore,
    side: str,
    path: Path,
) -> ShipSpec:
    raw = _require_dict(raw, side, path)
    builder_url = raw.get("builder_url")
    if not isinstance(builder_url, str) or not builder_url:
        raise ScenarioError(f"{path}: {side}.builder_url is required")

    room_overrides: dict[str, RoomOverride] = {}
    raw_rooms = raw.get("rooms", {})
    if not isinstance(raw_rooms, dict):
        raise ScenarioError(f"{path}: {side}.rooms must be an object")
    for key, value in raw_rooms.items():
        value = _require_dict(value, f"{side}.rooms.{key}", path)
        room_overrides[str(key)] = RoomOverride(
            power=_require_int(
                value.get("power", 0), f"{side}.rooms.{key}.power", path
            ),
            ammo=_require_int(
                value.get("ammo", 0), f"{side}.rooms.{key}.ammo", path
            ),
            ai=_parse_ai(value.get("ai"), data, path),
        )

    crew_specs: list[CrewSpec] = []
    raw_crew = raw.get("crew", [])
    if not isinstance(raw_crew, list):
        raise ScenarioError(f"{path}: {side}.crew must be a list")
    for index, item in enumerate(raw_crew):
        item = _require_dict(item, f"{side}.crew[{index}]", path)
        design_id = _require_int(
            item.get("design_id"), f"{side}.crew[{index}].design_id", path
        )
        level = _require_int(
            item.get("level", 1), f"{side}.crew[{index}].level", path
        )
        room = item.get("room")
        if not isinstance(room, str) or not room:
            raise ScenarioError(f"{path}: {side}.crew[{index}].room is required")
        try:
            design = data.crew(design_id)
        except DataError as exc:
            raise ScenarioError(
                f"{path}: {side}.crew[{index}] references unknown crew design"
            ) from exc
        if level < 1 or level > design.max_level:
            raise ScenarioError(
                f"{path}: {side}.crew[{index}].level is outside 1..{design.max_level}"
            )
        equipment_raw = item.get("equipment", [])
        if not isinstance(equipment_raw, list):
            raise ScenarioError(
                f"{path}: {side}.crew[{index}].equipment must be a list"
            )
        equipment = [
            _require_int(value, f"{side}.crew[{index}].equipment", path)
            for value in equipment_raw
        ]
        for item_id in equipment:
            try:
                data.item(item_id)
            except DataError as exc:
                raise ScenarioError(
                    f"{path}: {side}.crew[{index}] references unknown item"
                ) from exc
        crew_specs.append(
            CrewSpec(
                design_id=design_id,
                level=level,
                room=room,
                equipment=equipment,
                ai=_parse_ai(item.get("ai"), data, path),
            )
        )

    spec = ShipSpec(
        builder_url=builder_url,
        room_overrides=room_overrides,
        crew=crew_specs,
    )
    try:
        ship = build_ship(spec, data, side)
    except (BuilderError, LayoutError) as exc:
        raise ScenarioError(f"{path}: {side} layout is invalid: {exc}") from exc
    if ship.hull_design.level < 4:
        raise ScenarioError(
            f"{path}: {side} ship level {ship.hull_design.level} is below 4; "
            "levels 1-3 are out of scope"
        )
    if ship.hull_design.level > 5:
        raise ScenarioError(
            f"{path}: {side} ship level {ship.hull_design.level} needs "
            "Python 2.0, which is not implemented yet"
        )
    _validate_ai_unlock(spec, ship, path, side)

    parsed = parse_builder_url(builder_url)
    key_to_instance = {
        f"{placement.x},{placement.y}": f"{side}-{index}"
        for index, placement in enumerate(parsed.placements)
    }
    for key, override in room_overrides.items():
        instance_id = key_to_instance.get(key)
        if instance_id is None or not override.ai:
            continue
        if ship.rooms[instance_id].design.room_type in {
            "Command",
            "Reactor",
            "Lift",
            "Corridor",
        }:
            raise ScenarioError(
                f"{path}: {side}.rooms.{key} is a "
                f"{ship.rooms[instance_id].design.room_type} room and cannot use AI"
            )
    for index, crew in enumerate(crew_specs):
        if crew.room not in key_to_instance:
            raise ScenarioError(
                f"{path}: {side}.crew[{index}].room does not match a placement"
            )
        instance_id = key_to_instance[crew.room]
        if instance_id not in ship.rooms:
            raise ScenarioError(
                f"{path}: {side}.crew[{index}].room was not built"
            )
        crew.room = instance_id
    return spec


def _uses_ai(spec: ShipSpec) -> bool:
    if any(override.ai for override in spec.room_overrides.values()):
        return True
    return any(crew.ai for crew in spec.crew)


def _validate_ai_unlock(spec: ShipSpec, ship, path: Path, side: str) -> None:
    # Command Center Lv1 is the reported AI unlock. The client rule is not
    # verified, so only the ship-level requirement is enforced.
    if _uses_ai(spec) and ship.hull_design.level < 4:
        raise ScenarioError(
            f"{path}: {side} uses AI but AI requires level 4"
        )


def load_scenario(path: Path, data: DataStore) -> Scenario:
    path = Path(path)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ScenarioError(f"cannot read scenario: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ScenarioError(f"invalid JSON in scenario: {path}") from exc
    raw = _require_dict(raw, "scenario", path)
    seed = _require_int(raw.get("seed"), "seed", path)
    if seed <= 0:
        raise ScenarioError(f"{path}: seed must be positive")
    max_frames = _require_int(
        raw.get("max_frames", BATTLE_TIME_LIMIT_FRAMES),
        "max_frames",
        path,
    )
    if max_frames == 0:
        max_frames = BATTLE_TIME_LIMIT_FRAMES
    if max_frames != BATTLE_TIME_LIMIT_FRAMES:
        raise ScenarioError(
            f"{path}: max_frames must be {BATTLE_TIME_LIMIT_FRAMES} "
            "(3 minutes at 40 fps)"
        )
    attacker = _parse_ship(raw.get("attacker"), data, "attacker", path)
    defender = _parse_ship(raw.get("defender"), data, "defender", path)
    return Scenario(seed=seed, max_frames=max_frames, attacker=attacker, defender=defender)
