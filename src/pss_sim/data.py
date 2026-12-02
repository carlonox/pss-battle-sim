"""Data access for pixyship catalogs and local game XML."""

from __future__ import annotations

import hashlib
import json
import xml.etree.ElementTree as ET
from pathlib import Path

from .model import (
    ActionType,
    ConditionType,
    CraftDesign,
    CrewDesign,
    Hull,
    ItemDesign,
    MissileDesign,
    RoomDesign,
)

CATALOG_FILES = (
    "rooms",
    "ships",
    "crew",
    "items",
    "missiles",
    "conditions",
    "actions",
)

_ABILITY_NAME_TO_ID = {
    "First Aid": 1,
    "Healing Rain": 2,
    "Rush": 3,
    "System Hack": 4,
    "Urgent Repair": 5,
    "Ultra Dismantle": 6,
    "Gas": 7,
    "Critical Strike": 8,
    "Arson": 9,
    "Freeze": 11,
    "Fire Walk": 12,
    "Bloodlust": 19,
    "Stasis Shield": 17,
    "Phase Shift": 17,
    "Poison Blast": 24,
}
_ABILITY_ID_TO_NAME = {value: key for key, value in _ABILITY_NAME_TO_ID.items()}

_ITEM_STAT_FIELDS = {
    "hp": "hp",
    "attack": "attack",
    "repair": "repair",
    "weapon": "weapon",
    "science": "science",
    "pilot": "pilot",
    "engine": "engine",
    "ability": "ability",
    "fireresistance": "fire_resist",
    "fire_resistance": "fire_resist",
}


class DataError(Exception):
    """Raised when a catalog file or design is missing or invalid."""


def _hundredths(value: float | int | str | None) -> int:
    return int(round(float(value or 0) * 100))


def _points(value: float | int | str | None) -> int:
    return int(round(float(value or 0)))


def _stat_range(value: object) -> tuple[int, int]:
    if isinstance(value, (list, tuple)) and len(value) >= 2:
        return (_hundredths(value[0]), _hundredths(value[1]))
    single = _hundredths(value)
    return (single, single)


def _file_hash(path: Path) -> str:
    data = path.read_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def _raw_range(value: object) -> tuple[int, int]:
    if isinstance(value, (list, tuple)) and len(value) >= 2:
        return (int(value[0]), int(value[1]))
    single = int(value or 0)
    return (single, single)


class DataStore:
    """Loads the pixyship JSON catalogs and optional local game XML."""

    def __init__(
        self,
        cache_dir: Path,
        game_data_dir: Path | None = None,
        manifest_path: Path | None = None,
    ) -> None:
        self.cache_dir = Path(cache_dir)
        self.game_data_dir = Path(game_data_dir) if game_data_dir else None
        self.manifest_path = Path(manifest_path) if manifest_path else None
        self.manifest_hash = ""
        if self.manifest_path is not None:
            self._validate_manifest()
            self.manifest_hash = _file_hash(self.manifest_path)
        self._catalogs: dict[str, dict[str, object]] = {
            name: self._read_catalog(name) for name in CATALOG_FILES
        }
        self._room_cache: dict[int, RoomDesign] = {}
        self._hull_cache: dict[int, Hull] = {}
        self._crew_cache: dict[int, CrewDesign] = {}
        self._item_cache: dict[int, ItemDesign] = {}
        self._missile_cache: dict[int, MissileDesign] = {}
        self._condition_cache: dict[int, ConditionType] = {}
        self._action_cache: dict[int, ActionType] = {}
        self._craft_cache: dict[int, CraftDesign] = {}
        self._crafts: dict[str, dict[str, object]] = self._read_craft_designs()
        self._xml_missiles: dict[int, dict[str, object]] | None = None
        self._xml_room_missiles: dict[int, int] | None = None

    def _read_craft_designs(self) -> dict[str, dict[str, object]]:
        """Load crafts.json if pinned, else the local CraftDesigns.txt XML."""
        path = self.cache_dir / "crafts.json"
        if path.is_file():
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                raise DataError(f"cannot read craft file: {path}") from exc
            data = (
                payload.get("data", payload)
                if isinstance(payload, dict)
                else payload
            )
            if not isinstance(data, dict):
                raise DataError(f"craft file is not an object: {path}")
            return data
        if self.game_data_dir is None:
            return {}
        xml_path = self.game_data_dir / "CraftDesigns.txt"
        if not xml_path.is_file():
            return {}
        try:
            root = ET.parse(xml_path).getroot()
        except (OSError, ET.ParseError) as exc:
            raise DataError(f"cannot read craft XML: {xml_path}") from exc
        crafts: dict[str, dict[str, object]] = {}
        for element in root:
            if element.tag != "CraftDesign":
                continue
            design_id = element.get("CraftDesignId")
            if design_id is None:
                continue
            crafts[design_id] = {
                "id": int(design_id),
                "name": element.get("CraftName", ""),
                "hp": element.get("Hp", "0"),
                "flight_speed": element.get("FlightSpeed", "0"),
                "attack_distance": element.get("AttackDistance", "0"),
                "attack_range": element.get("AttackRange", "0"),
                "reload": element.get("Reload", "0"),
                "cooldown": element.get("Cooldown", "0"),
                "sprite_id": element.get("SpriteId", "0"),
                "missile_design_id": element.get("MissileDesignId", "0"),
                "volley": element.get("Volley", "0"),
                "volley_delay": element.get("VolleyDelay", "0"),
                "attack_type": element.get("CraftAttackType", "Default"),
                "target_type": element.get("CraftTargetType", "Single"),
                "pathing_type": element.get("CraftPathingType", "Attack"),
            }
        return crafts

    def _validate_manifest(self) -> None:
        manifest_path = self.manifest_path
        if manifest_path is None:
            return
        try:
            payload = json.loads(manifest_path.read_text(encoding="utf-8"))
        except OSError as exc:
            raise DataError(f"cannot read manifest: {manifest_path}") from exc
        except json.JSONDecodeError as exc:
            raise DataError(f"invalid manifest: {manifest_path}") from exc
        files = payload.get("files")
        if not isinstance(files, dict):
            raise DataError(f"manifest has no files mapping: {manifest_path}")
        for name, expected in files.items():
            path = self.cache_dir / name
            if not path.is_file() and self.game_data_dir is not None:
                path = self.game_data_dir / name
            if not path.is_file():
                if self.game_data_dir is None and name not in CATALOG_FILES:
                    continue
                raise DataError(f"missing data file: {path}")
            actual = _file_hash(path)
            if actual != expected:
                raise DataError(
                    f"hash mismatch for {path}: expected {expected}, got {actual}"
                )

    def _read_catalog(self, name: str) -> dict[str, object]:
        path = self.cache_dir / f"{name}.json"
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as exc:
            raise DataError(f"cannot read catalog file: {path}") from exc
        try:
            payload = json.loads(text)
        except json.JSONDecodeError as exc:
            raise DataError(f"invalid JSON in catalog file: {path}") from exc
        data = payload.get("data", payload) if isinstance(payload, dict) else payload
        if not isinstance(data, dict):
            raise DataError(f"catalog file is not an object: {path}")
        return data

    def _lookup(self, catalog: str, design_id: int) -> dict[str, object]:
        raw = self._catalogs[catalog].get(str(design_id))
        if not isinstance(raw, dict):
            raise DataError(f"design {design_id} not found in {catalog}.json")
        return raw

    def room(self, design_id: int) -> RoomDesign:
        cached = self._room_cache.get(design_id)
        if cached is not None:
            return cached
        raw = self._lookup("rooms", design_id)
        room_type = str(raw.get("type", ""))
        if room_type == "Armor":
            room_type = "Wall"
        sprite = raw.get("sprite") or {}
        if not isinstance(sprite, dict):
            sprite = {}
        design = RoomDesign(
            design_id=int(raw.get("id", design_id)),
            name=str(raw.get("name", "")),
            short_name=str(raw.get("short_name") or raw.get("name", "")),
            room_type=room_type,
            level=int(raw.get("level", 1)),
            width=int(raw.get("width", 1)),
            height=int(raw.get("height", 1)),
            power_use=int(raw.get("power_use", 0)),
            power_gen=int(raw.get("power_gen", 0)),
            hp=_hundredths(raw.get("hp", 0)),
            capacity=_points(raw.get("capacity", 0)),
            healing=_hundredths(raw.get("capacity", 0)) if room_type == "Medical" else 0,
            cooldown_frames=int(raw.get("cooldown_time", 0)),
            default_defence_bonus=_hundredths(raw.get("defense", 0)),
            reload_frames=int(raw.get("reload", 0)),
            system_damage=_hundredths(raw.get("system_damage", 0)),
            hull_damage=_hundredths(raw.get("hull_damage", 0)),
            shield_damage=_hundredths(raw.get("shield_damage", 0)),
            character_damage=_hundredths(raw.get("character_damage", 0)),
            direct_system_damage=_hundredths(raw.get("direct_system_damage", 0)),
            volley=int(raw.get("volley", 0)),
            volley_delay_frames=int(raw.get("volley_delay", 0)),
            min_ship_level=int(raw.get("min_ship_level", 1)),
            sprite_source=int(sprite.get("source", 0)),
            sprite_x=int(sprite.get("x", 0)),
            sprite_y=int(sprite.get("y", 0)),
            sprite_width=int(sprite.get("width", 0)),
            sprite_height=int(sprite.get("height", 0)),
            range_units=int(raw.get("range", 0)),
            min_range_units=int(raw.get("min_range", 0)),
            manufacture_type=str(raw.get("manufacture_type", "None") or "None"),
            craft_design_id=int(raw.get("craft_design_id") or 0),
            manufacture_capacity=_points(raw.get("manufacture_capacity", 0)),
            missile_design_id=int(
                raw.get("missile_design_id")
                or self._xml_room_missile_ids().get(design_id, 0)
            ),
        )
        self._room_cache[design_id] = design
        return design

    def _xml_room_missile_ids(self) -> dict[int, int]:
        """Pixyship omits MissileDesignId; read it from local RoomDesigns.txt."""
        if self._xml_room_missiles is not None:
            return self._xml_room_missiles
        ids: dict[int, int] = {}
        if self.game_data_dir is not None:
            path = self.game_data_dir / "RoomDesigns.txt"
            if path.is_file():
                try:
                    root = ET.parse(path).getroot()
                except (OSError, ET.ParseError) as exc:
                    raise DataError(f"cannot read room XML: {path}") from exc
                for element in root:
                    if element.tag != "RoomDesign":
                        continue
                    room_id = element.get("RoomDesignId")
                    if room_id is None:
                        continue
                    ids[int(room_id)] = int(element.get("MissileDesignId", "0") or 0)
        self._xml_room_missiles = ids
        return ids

    def hull(self, hull_id: int) -> Hull:
        cached = self._hull_cache.get(hull_id)
        if cached is not None:
            return cached
        raw = self._lookup("ships", hull_id)
        columns = int(raw.get("columns", 0))
        rows = int(raw.get("rows", 0))
        mask = str(raw.get("mask", ""))
        if len(mask) != columns * rows:
            raise DataError(
                f"hull {hull_id} mask has {len(mask)} cells, expected {columns * rows}"
            )
        hull = Hull(
            hull_id=int(raw.get("id", hull_id)),
            name=str(raw.get("name", "")),
            level=int(raw.get("level", 1)),
            columns=columns,
            rows=rows,
            mask=mask,
            hp=_hundredths(raw.get("hp", 0)),
        )
        self._hull_cache[hull_id] = hull
        return hull

    def crew(self, design_id: int) -> CrewDesign:
        cached = self._crew_cache.get(design_id)
        if cached is not None:
            return cached
        raw = self._lookup("crew", design_id)
        head = raw.get("head_sprite") or {}
        portrait_id = int(head.get("id", 0)) if isinstance(head, dict) else 0
        design = CrewDesign(
            design_id=int(raw.get("id", design_id)),
            name=str(raw.get("name", "")),
            max_level=int(raw.get("max_level", raw.get("MaxCharacterLevel", 40))),
            hp=_stat_range(raw.get("hp", 0)),
            attack=_stat_range(raw.get("attack", 0)),
            repair=_stat_range(raw.get("repair", 0)),
            weapon=_stat_range(raw.get("weapon", 0)),
            science=_stat_range(raw.get("science", 0)),
            pilot=_stat_range(raw.get("pilot", 0)),
            engine=_stat_range(raw.get("engine", 0)),
            ability=_raw_range(raw.get("ability", 0)),
            ability_type=_ABILITY_NAME_TO_ID.get(
                str(raw.get("special_ability", "")), 0
            ),
            fire_resist=_hundredths(raw.get("fire_resist", 0)),
            progression_type=str(raw.get("progression_type", "Linear")),
            special_ability=str(raw.get("special_ability", "")),
            portrait=(
                f"https://pixyship.com/sprites/{int(head.get('source', 0))}.png"
                if isinstance(head, dict) and int(head.get("source", 0))
                else ""
            ),
            portrait_source=(
                int(head.get("source", 0)) if isinstance(head, dict) else 0
            ),
            portrait_x=int(head.get("x", 0)) if isinstance(head, dict) else 0,
            portrait_y=int(head.get("y", 0)) if isinstance(head, dict) else 0,
            portrait_width=(
                int(head.get("width", 0)) if isinstance(head, dict) else 0
            ),
            portrait_height=(
                int(head.get("height", 0)) if isinstance(head, dict) else 0
            ),
        )
        self._crew_cache[design_id] = design
        return design

    def item(self, design_id: int) -> ItemDesign:
        cached = self._item_cache.get(design_id)
        if cached is not None:
            return cached
        raw = self._lookup("items", design_id)
        stats = {
            "hp": 0,
            "attack": 0,
            "repair": 0,
            "weapon": 0,
            "science": 0,
            "pilot": 0,
            "engine": 0,
            "ability": 0,
            "fire_resist": 0,
        }
        field = _ITEM_STAT_FIELDS.get(str(raw.get("enhancement", "")).lower())
        if field is not None:
            if field == "ability":
                stats[field] = _points(raw.get("bonus", 0))
            else:
                stats[field] = _hundredths(raw.get("bonus", 0))
        design = ItemDesign(
            design_id=int(raw.get("id", design_id)),
            name=str(raw.get("name", "")),
            **stats,
        )
        self._item_cache[design_id] = design
        return design

    def missile(self, design_id: int) -> MissileDesign:
        cached = self._missile_cache.get(design_id)
        if cached is not None:
            return cached
        raw = self._catalogs["missiles"].get(str(design_id))
        xml_raw = self._xml_missile_designs().get(design_id, {})
        if not isinstance(raw, dict):
            if not xml_raw:
                raise DataError(f"design {design_id} not found in missiles.json")
            raw = xml_raw
        design = MissileDesign(
            design_id=int(raw.get("id", design_id)),
            name=str(raw.get("name", "")),
            system_damage=_hundredths(raw.get("system_damage", 0)),
            hull_damage=_hundredths(raw.get("hull_damage", 0)),
            shield_damage=_hundredths(raw.get("shield_damage", 0)),
            character_damage=_hundredths(raw.get("character_damage", 0)),
            direct_system_damage=_hundredths(raw.get("direct_system_damage", 0)),
            speed=max(1, _points(raw.get("speed", 0))),
            volley=int(raw.get("volley", 0)),
            volley_delay_frames=int(raw.get("volley_delay", 0)),
            craft_damage=_hundredths(
                raw["craft_damage"]
                if "craft_damage" in raw
                else xml_raw.get("craft_damage", 0)
            ),
            sprite_id=_points(
                raw.get("sprite", {}).get("id", 0)
                if isinstance(raw.get("sprite"), dict)
                else xml_raw.get("sprite_id", 0)
            ),
            sprite_source=_points(
                raw.get("sprite", {}).get("source", 0)
                if isinstance(raw.get("sprite"), dict)
                else 0
            ),
            sprite_x=_points(
                raw.get("sprite", {}).get("x", 0)
                if isinstance(raw.get("sprite"), dict)
                else 0
            ),
            sprite_y=_points(
                raw.get("sprite", {}).get("y", 0)
                if isinstance(raw.get("sprite"), dict)
                else 0
            ),
            sprite_width=_points(
                raw.get("sprite", {}).get("width", 0)
                if isinstance(raw.get("sprite"), dict)
                else 0
            ),
            sprite_height=_points(
                raw.get("sprite", {}).get("height", 0)
                if isinstance(raw.get("sprite"), dict)
                else 0
            ),
        )
        self._missile_cache[design_id] = design
        return design

    def _xml_missile_designs(self) -> dict[int, dict[str, object]]:
        """The pixyship missile catalog is partial; craft/AA missiles live in XML."""
        if self._xml_missiles is not None:
            return self._xml_missiles
        missiles: dict[int, dict[str, object]] = {}
        if self.game_data_dir is not None:
            path = self.game_data_dir / "MissileDesigns.txt"
            if path.is_file():
                try:
                    root = ET.parse(path).getroot()
                except (OSError, ET.ParseError) as exc:
                    raise DataError(f"cannot read missile XML: {path}") from exc
                for element in root:
                    if element.tag != "MissileDesign":
                        continue
                    design_id = element.get("MissileDesignId")
                    if design_id is None:
                        continue
                    missiles[int(design_id)] = {
                        "id": int(design_id),
                        "name": element.get("MissileDesignName", ""),
                        "system_damage": element.get("SystemDamage", "0"),
                        "hull_damage": element.get("HullDamage", "0"),
                        "shield_damage": element.get("ShieldDamage", "0"),
                        "character_damage": element.get("CharacterDamage", "0"),
                        "direct_system_damage": element.get("DirectSystemDamage", "0"),
                        "craft_damage": element.get("CraftDamage", "0"),
                        "sprite_id": element.get("SpriteId", "0"),
                        "speed": element.get("Speed", "0"),
                        "volley": element.get("Volley", "0"),
                        "volley_delay": element.get("VolleyDelay", "0"),
                    }
        self._xml_missiles = missiles
        return missiles

    def craft(self, design_id: int) -> CraftDesign:
        cached = self._craft_cache.get(design_id)
        if cached is not None:
            return cached
        raw = self._crafts.get(str(design_id))
        if not isinstance(raw, dict):
            raise DataError(f"craft design {design_id} not found")
        design = CraftDesign(
            design_id=int(raw.get("id", design_id)),
            name=str(raw.get("name", "")),
            hp=_hundredths(raw.get("hp", 0)),
            flight_speed=max(1, _points(raw.get("flight_speed", 0))),
            attack_distance=_points(raw.get("attack_distance", 0)),
            attack_range=_points(raw.get("attack_range", 0)),
            reload=_points(raw.get("reload", 0)),
            cooldown=_points(raw.get("cooldown", 0)),
            sprite_id=_points(raw.get("sprite_id", 0)),
            missile_design_id=_points(raw.get("missile_design_id", 0)),
            volley=_points(raw.get("volley", 0)),
            volley_delay=_points(raw.get("volley_delay", 0)),
            attack_type=str(raw.get("attack_type", "Default") or "Default"),
            target_type=str(raw.get("target_type", "Single") or "Single"),
            pathing_type=str(raw.get("pathing_type", "Attack") or "Attack"),
        )
        self._craft_cache[design_id] = design
        return design

    def crafts(self) -> list[CraftDesign]:
        return [self.craft(int(key)) for key in sorted(self._crafts, key=int)]

    def conditions(self) -> list[ConditionType]:
        return [
            self.condition(int(key))
            for key in sorted(self._catalogs["conditions"], key=int)
        ]

    def actions(self) -> list[ActionType]:
        return [
            self.action(int(key))
            for key in sorted(self._catalogs["actions"], key=int)
        ]

    def crews(self) -> list[CrewDesign]:
        return [
            self.crew(int(key))
            for key in sorted(self._catalogs["crew"], key=int)
        ]

    @staticmethod
    def ability_name(type_id: int) -> str:
        return _ABILITY_ID_TO_NAME.get(type_id, "")

    def condition(self, type_id: int) -> ConditionType:
        cached = self._condition_cache.get(type_id)
        if cached is not None:
            return cached
        raw = self._lookup("conditions", type_id)
        condition = ConditionType(
            type_id=int(raw.get("id", type_id)),
            name=str(raw.get("name", "")),
            category=str(raw.get("category", "")),
            comparison=str(raw.get("comparison", "")),
            parameter_value=int(raw.get("parameter_value", 0)),
            required_research=int(raw.get("required_research", -1)),
            room_type=str(raw.get("room_type", "None") or "None"),
            room_category=str(raw.get("room_category", "None") or "None"),
        )
        self._condition_cache[type_id] = condition
        return condition

    def action(self, type_id: int) -> ActionType:
        cached = self._action_cache.get(type_id)
        if cached is not None:
            return cached
        raw = self._lookup("actions", type_id)
        action = ActionType(
            type_id=int(raw.get("id", type_id)),
            name=str(raw.get("name", "")),
            category=str(raw.get("category", "")),
            key=str(raw.get("key", "")),
            parameter_value=int(raw.get("parameter_value", 0)),
            required_research=int(raw.get("required_research", -1)),
            room_type=str(raw.get("room_type", "None") or "None"),
            room_category=str(raw.get("room_category", "None") or "None"),
        )
        self._action_cache[type_id] = action
        return action
