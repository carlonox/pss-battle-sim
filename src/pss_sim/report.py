"""Native and PSS-BattleStats-shaped battle report subset."""

from __future__ import annotations

import json
from pathlib import Path

from . import __version__
from .data import DataError, DataStore
from .model import AICommand, BattleResult, Room, Ship

OUTCOME_IDS = {
    "attacker_won": 1,
    "defender_won": 2,
    "draw": 4,
}

ROOM_TYPE_IDS = {
    "None": 0,
    "Laser": 1,
    "Bridge": 2,
    "Engine": 3,
    "Lift": 4,
    "Bedroom": 5,
    "Shield": 6,
    "Storage": 7,
    "Reactor": 8,
    "Missile": 9,
    "Teleport": 10,
    "Mineral": 11,
    "Gas": 12,
    "Command": 13,
    "Research": 14,
    "Wall": 15,
    "Armor": 15,
    "Council": 16,
    "Carrier": 17,
    "AntiCraft": 18,
    "Medical": 19,
    "Trap": 20,
    "Radar": 21,
    "Stealth": 22,
    "Training": 23,
    "Cannon": 24,
    "Corridor": 25,
    "StationMissile": 26,
    "Android": 27,
}

CATEGORY_IDS = {
    "Laser": 0,
    "Cannon": 0,
    "Missile": 0,
    "StationMissile": 0,
    "Shield": 1,
    "AntiCraft": 1,
    "Wall": 1,
    "Armor": 1,
    "Trap": 1,
    "Reactor": 2,
    "Bridge": 2,
    "Engine": 2,
    "Command": 2,
    "Research": 2,
    "Medical": 2,
    "Bedroom": 2,
    "Lift": 2,
    "Training": 2,
    "Council": 2,
    "Corridor": 2,
    "Storage": 3,
    "Mineral": 3,
    "Gas": 3,
}


def _ai_commands(commands: list[AICommand], data: DataStore | None) -> list[dict]:
    result = []
    for command in commands:
        item = {
            "condition": command.condition_type_id,
            "action": command.action_type_id,
            "condition_name": "",
            "action_name": "",
        }
        if data is not None:
            try:
                item["condition_name"] = data.condition(
                    command.condition_type_id
                ).name
                item["action_name"] = data.action(command.action_type_id).name
            except DataError:
                pass
        result.append(item)
    return result


def _native_room(room: Room, data: DataStore | None) -> dict:
    return {
        "instance_id": room.instance_id,
        "design_id": room.design.design_id,
        "short_name": room.design.short_name,
        "type": room.design.room_type,
        "x": room.x,
        "y": room.y,
        "width": room.design.width,
        "height": room.design.height,
        "sprite": {
            "url": (
                f"https://pixyship.com/sprites/{room.design.sprite_source}.png"
                if room.design.sprite_source
                else ""
            ),
            "x": room.design.sprite_x,
            "y": room.design.sprite_y,
            "width": room.design.sprite_width,
            "height": room.design.sprite_height,
        },
        "power_use": room.design.power_use,
        "power_gen": room.design.power_gen,
        "hp": room.hp,
        "hp_max": room.hp_max,
        "hp_initial": room.hp_initial,
        "armor": room.design.default_defence_bonus // 100,
        "reload_frames": room.design.reload_frames,
        "reload_remaining": room.reload_remaining,
        "power": room.assigned_power,
        "power_initial": room.power_initial,
        "ammo": room.ammo_design_id,
        "ammo_initial": room.ammo_initial,
        "ammo_name": room.ammo_name,
        "destroyed": room.hp <= 0,
        "damage_taken": room.damage_taken,
        "repaired": room.repaired,
        "shots_fired": room.shots_fired,
        "missiles_fired": room.missiles_fired,
        "ai": _ai_commands(room.ai, data),
    }


def _native_ship(ship: Ship, data: DataStore | None) -> dict:
    return {
        "side": ship.side,
        "hull": ship.hull,
        "hull_max": ship.hull_max,
        "shield": ship.shield,
        "shield_max": ship.shield_max,
        "evasion": ship.evasion,
        "evasion_max": ship.evasion_max,
        "evasion_initial": ship.evasion_initial,
        "evasion_max_initial": ship.evasion_max_initial,
        "columns": ship.hull_design.columns,
        "rows": ship.hull_design.rows,
        "mask": ship.hull_design.mask,
        "shield_damage_taken": ship.shield_damage_taken,
        "hull_damage_taken": ship.hull_damage_taken,
        "rooms": [_native_room(room, data) for room in ship.rooms.values()],
        "crew": [
            {
                "instance_id": member.instance_id,
                "design_id": member.design.design_id,
                "name": member.design.name,
                "level": member.level,
                "hp": member.hp,
                "hp_max": member.hp_max,
                "attack": member.attack,
                "repair": member.repair,
                "weapon": member.weapon,
                "science": member.science,
                "pilot": member.pilot,
                "engine": member.engine,
                "ability": member.ability,
                "ability_type": member.ability_type,
                "ability_name": data.ability_name(member.ability_type) if data else "",
                "special_ability": member.design.special_ability,
                "portrait": {
                    "url": member.design.portrait,
                    "x": member.design.portrait_x,
                    "y": member.design.portrait_y,
                    "width": member.design.portrait_width,
                    "height": member.design.portrait_height,
                },
                "fire_resist": member.fire_resist,
                "room_instance_id": member.room_instance_id,
                "initial_room_instance_id": member.initial_room_instance_id,
                "side": member.side,
                "on_enemy_ship": member.on_enemy_ship,
                "ability_used": member.ability_used,
                "ai": _ai_commands(member.ai, data),
            }
            for member in ship.crew
        ],
    }


def build_native_report(
    result: BattleResult,
    data: DataStore | None = None,
) -> dict:
    return {
        "engine_version": __version__,
        "data_manifest_hash": result.data_manifest_hash,
        "seed": result.seed,
        "frames": result.frames,
        "outcome": result.outcome,
        "attacker": _native_ship(result.attacker, data),
        "defender": _native_ship(result.defender, data),
    }


def _game_ship(ship: Ship) -> dict:
    rooms = {}
    for index, room in enumerate(ship.rooms.values()):
        rooms[str(index)] = {
            "a": index,
            "b": room.design.design_id,
            "c": ROOM_TYPE_IDS.get(room.design.room_type, 0),
            "d": CATEGORY_IDS.get(room.design.room_type, 5),
            "e": room.damage_taken,
            "f": room.repaired,
            "g": room.hp <= 0,
            "h": 0,
            "i": 0,
            "j": 0,
            "k": 0,
            "l": 0,
            "m": 0,
            "n": 0,
            "o": room.shots_fired,
            "p": room.missiles_fired,
            "q": 0,
            "r": 0,
        }
    crew = {}
    for index, member in enumerate(ship.crew):
        crew[str(index)] = {
            "a": index,
            "b": member.design.design_id,
            "c": member.hp <= 0,
            "d": 0,
            "e": 0,
            "f": 0,
            "g": 0,
            "h": False,
            "i": False,
            "j": False,
            "k": 0,
            "l": 0,
        }
    return {
        "a": rooms,
        "b": crew,
        "c": {},
        "d": {},
        "e": {},
        "f": 0,
        "g": ship.hull_design.hull_id,
        "h": ship.shield_damage_taken,
        "i": ship.hull_damage_taken,
        "j": ship.hull,
        "k": ship.hull_max,
        "l": len(ship.crew),
        "m": 0,
        "n": 0,
        "o": 0,
        "p": {},
    }


def to_game_report(result: BattleResult) -> dict:
    return {
        "battleReport": {
            "a": _game_ship(result.attacker),
            "b": _game_ship(result.defender),
            "c": {},
            "d": {},
            "e": OUTCOME_IDS.get(result.outcome, 0),
            "f": result.frames,
        }
    }


def _write_json(path: Path, payload: dict) -> None:
    path.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def write_report(
    result: BattleResult,
    out_dir: Path,
    data: DataStore | None = None,
) -> None:
    from .timeline import write_timeline
    from .viewer import write_viewer

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    _write_json(out_dir / "report.json", build_native_report(result, data))
    _write_json(out_dir / "game_report.json", to_game_report(result))
    write_timeline(result.events, out_dir / "timeline.jsonl")
    write_viewer(result, out_dir, data)
