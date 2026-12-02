"""Fetch and pin pixyship catalogs and local game XML."""

from __future__ import annotations

import argparse
import hashlib
import json
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from .data import DataError

PIXYSHIP_ENDPOINTS = ("rooms", "ships", "crew", "missiles", "items")
GAME_XML_FILES = (
    "RoomDesigns.txt",
    "CharacterDesigns.txt",
    "MissileDesigns.txt",
    "CraftDesigns.txt",
    "ConditionTypes.txt",
    "ActionTypes.txt",
)

HEADERS = {
    "Accept": "application/json",
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/126 Safari/537.36"
    ),
    "Referer": "https://pixyship.com/",
    "Origin": "https://pixyship.com",
}

Opener = Callable[[str, dict[str, str]], bytes]


def _default_opener(url: str, headers: dict[str, str]) -> bytes:
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read()


def _sha256(path: Path) -> str:
    data = path.read_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def _write_json(path: Path, payload: object) -> None:
    path.write_text(
        json.dumps(payload, indent=1, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def fetch_pixyship(
    cache_dir: Path,
    opener: Opener | None = None,
) -> dict[str, str]:
    """Download the five pixyship catalogs and return their hashes."""
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    opener = opener or _default_opener
    hashes: dict[str, str] = {}
    for name in PIXYSHIP_ENDPOINTS:
        raw = opener(f"https://pixyship.com/api/{name}", HEADERS)
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise DataError(f"invalid JSON from pixyship endpoint {name}") from exc
        data = payload.get("data", payload) if isinstance(payload, dict) else payload
        if not isinstance(data, dict):
            raise DataError(f"pixyship endpoint {name} did not return an object")
        path = cache_dir / f"{name}.json"
        _write_json(path, data)
        hashes[path.name] = _sha256(path)
    return hashes


def parse_condition_types(path: Path) -> dict[str, dict]:
    root = ET.parse(path).getroot()
    conditions: dict[str, dict] = {}
    for element in root:
        if element.tag != "ConditionType":
            continue
        type_id = element.get("ConditionTypeId")
        if type_id is None:
            continue
        conditions[type_id] = {
            "id": int(type_id),
            "name": element.get("ConditionTypeName", ""),
            "category": element.get("ConditionTypeCategory", ""),
            "comparison": element.get("ConditionTypeComparison", ""),
            "parameter_value": int(
                float(element.get("ConditionTypeParameterValue", "0") or 0)
            ),
            "required_research": int(
                element.get("RequiredResearchDesignId", "-1") or -1
            ),
            "room_type": element.get("RoomType", "None") or "None",
            "room_category": element.get("RoomCategoryType", "None") or "None",
        }
    if not conditions:
        raise DataError(f"no ConditionType entries in {path}")
    return conditions


def parse_action_types(path: Path) -> dict[str, dict]:
    root = ET.parse(path).getroot()
    actions: dict[str, dict] = {}
    for element in root:
        if element.tag != "ActionType":
            continue
        type_id = element.get("ActionTypeId")
        if type_id is None:
            continue
        actions[type_id] = {
            "id": int(type_id),
            "name": element.get("ActionTypeName", ""),
            "category": element.get("ActionTypeCategory", ""),
            "key": element.get("ActionTypeKey", ""),
            "parameter_value": int(
                float(element.get("ActionTypeParameterValue", "0") or 0)
            ),
            "required_research": int(
                element.get("RequiredResearchDesignId", "-1") or -1
            ),
            "room_type": element.get("RoomType", "None") or "None",
            "room_category": element.get("RoomCategoryType", "None") or "None",
        }
    if not actions:
        raise DataError(f"no ActionType entries in {path}")
    return actions


def parse_craft_designs(path: Path) -> dict[str, dict]:
    root = ET.parse(path).getroot()
    crafts: dict[str, dict] = {}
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
    if not crafts:
        raise DataError(f"no CraftDesign entries in {path}")
    return crafts


def fetch_game_xml(cache_dir: Path, game_data_dir: Path) -> dict[str, str]:
    """Parse the AI and craft catalogs from local game files into the cache."""
    cache_dir = Path(cache_dir)
    game_data_dir = Path(game_data_dir)
    required = ("ConditionTypes.txt", "ActionTypes.txt", "CraftDesigns.txt")
    for name in required:
        if not (game_data_dir / name).is_file():
            raise DataError(f"missing game data file: {game_data_dir / name}")
    cache_dir.mkdir(parents=True, exist_ok=True)
    hashes: dict[str, str] = {}
    for name, parser, source in (
        ("conditions", parse_condition_types, "ConditionTypes.txt"),
        ("actions", parse_action_types, "ActionTypes.txt"),
        ("crafts", parse_craft_designs, "CraftDesigns.txt"),
    ):
        path = cache_dir / f"{name}.json"
        _write_json(path, parser(game_data_dir / source))
        hashes[path.name] = _sha256(path)
    return hashes


def build_manifest(cache_dir: Path, game_data_dir: Path) -> dict:
    """Hash the cache and the local XML files and write manifest.json."""
    cache_dir = Path(cache_dir)
    game_data_dir = Path(game_data_dir)
    for name in GAME_XML_FILES:
        path = game_data_dir / name
        if not path.is_file():
            raise DataError(f"missing game data file: {path}")
    files: dict[str, str] = {}
    for path in sorted(cache_dir.glob("*.json")):
        if path.name == "manifest.json":
            continue
        files[path.name] = _sha256(path)
    for name in GAME_XML_FILES:
        files[name] = _sha256(game_data_dir / name)
    manifest = {
        "schema_version": 1,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "files": files,
    }
    _write_json(cache_dir / "manifest.json", manifest)
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pss-sim fetch")
    parser.add_argument("--cache", type=Path, default=Path("data/cache"))
    parser.add_argument("--game-data", required=True, type=Path)
    args = parser.parse_args(argv)
    fetch_pixyship(args.cache)
    fetch_game_xml(args.cache, args.game_data)
    manifest = build_manifest(args.cache, args.game_data)
    print(f"cache: {args.cache}")
    print(f"files: {len(manifest['files'])}")
    print(f"manifest: {args.cache / 'manifest.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
