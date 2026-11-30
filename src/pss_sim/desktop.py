"""pywebview desktop adapter and layout/AI editor bridge."""

from __future__ import annotations

import argparse
import html
import json
import sys
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from .ai import SUPPORTED_ACTION_KEYS, SUPPORTED_CONDITIONS
from .builder import BuilderError, LayoutError, build_ship, parse_builder_url
from .crew_stats import resolve_crew_stats
from .data import DataError, DataStore
from .engine import BattleEngine
from .gui_model import default_paths, format_summary
from .model import BATTLE_TIME_LIMIT_FRAMES, CrewDesign, ShipSpec
from .scenario import ScenarioError, load_scenario

CONTROL_TEMPLATE = (
    Path(__file__).with_name("desktop.html").read_text(encoding="utf-8")
)

ROOM_CONDITIONS = sorted(SUPPORTED_CONDITIONS - {643, 644})
CREW_CONDITIONS = {1, 18, 21, 33, 35, 38, 39, 52, 53, 643, 644}
ROOM_ACTION_CATEGORIES = {"SetPower", "SetItem", "Target"}
CREW_ACTION_CATEGORIES = {"Target", "UseSpecialPower"}


class DesktopApi:
    """Bridge exposed to the pywebview page."""

    output_dir: Path
    defaults: dict[str, str]

    def __init__(self, output_dir: Path, defaults: dict[str, str]) -> None:
        self.output_dir = Path(output_dir)
        self.defaults = defaults

    def _data(self, config: dict[str, object]) -> DataStore:
        cache = Path(str(config.get("data_cache") or self.defaults["data_cache"]))
        game_raw = str(config.get("game_data") or "").strip()
        game_data = Path(game_raw) if game_raw else None
        return DataStore(cache, game_data_dir=game_data)

    @staticmethod
    def _room_conditions(data: DataStore) -> list[dict[str, object]]:
        result = []
        for condition_id in ROOM_CONDITIONS:
            try:
                condition = data.condition(condition_id)
            except DataError:
                continue
            if condition.required_research in (0, 94):
                result.append({"id": condition.type_id, "name": condition.name})
        return result

    @staticmethod
    def _crew_conditions(data: DataStore) -> list[dict[str, object]]:
        result = []
        for condition_id in sorted(CREW_CONDITIONS):
            try:
                condition = data.condition(condition_id)
            except DataError:
                continue
            if condition.required_research in (0, 94):
                result.append({"id": condition.type_id, "name": condition.name})
        return result

    @staticmethod
    def _room_actions(
        data: DataStore,
        room_type: str,
    ) -> list[dict[str, object]]:
        result = []
        for action in data.actions():
            if action.key not in SUPPORTED_ACTION_KEYS:
                continue
            if action.required_research not in (0, 94):
                continue
            if action.category not in ROOM_ACTION_CATEGORIES:
                continue
            if action.room_type not in ("", "None") and action.room_type != room_type:
                continue
            result.append(
                {
                    "id": action.type_id,
                    "name": action.name,
                    "key": action.key,
                }
            )
        return result

    @staticmethod
    def _crew_actions(data: DataStore) -> list[dict[str, object]]:
        result = []
        for action in data.actions():
            if action.key not in SUPPORTED_ACTION_KEYS:
                continue
            if action.required_research not in (0, 94):
                continue
            if action.category not in CREW_ACTION_CATEGORIES:
                continue
            result.append(
                {
                    "id": action.type_id,
                    "name": action.name,
                    "key": action.key,
                }
            )
        return result

    @staticmethod
    def _crew_payload(
        design: CrewDesign,
        data: DataStore,
        level: int = 1,
    ) -> dict[str, object]:
        stats = resolve_crew_stats(design, level, [], data)
        return {
            "id": design.design_id,
            "name": design.name,
            "max_level": design.max_level,
            "ability_type": design.ability_type,
            "ability": design.special_ability
            or DataStore.ability_name(design.ability_type),
            "portrait": {
                "url": design.portrait,
                "x": design.portrait_x,
                "y": design.portrait_y,
                "width": design.portrait_width,
                "height": design.portrait_height,
            },
            "stats": {
                "hp": stats.hp,
                "attack": stats.attack,
                "repair": stats.repair,
                "weapon": stats.weapon,
                "science": stats.science,
                "pilot": stats.pilot,
                "engine": stats.engine,
                "ability": stats.ability,
            },
        }

    def scan_layouts(self, config: dict[str, object] | None = None) -> dict:
        config = config or {}
        attacker_url = str(config.get("attacker_url") or "").strip()
        defender_url = str(config.get("defender_url") or "").strip()
        if not attacker_url or not defender_url:
            return {"ok": False, "error": "both builder URLs are required"}
        try:
            data = self._data(config)
            result: dict[str, object] = {
                "ok": True,
                "conditions": self._room_conditions(data),
                "crew_conditions": self._crew_conditions(data),
                "crew_actions": self._crew_actions(data),
                "crews": [self._crew_payload(design, data) for design in data.crews()],
            }
            for side, url in (
                ("attacker", attacker_url),
                ("defender", defender_url),
            ):
                parsed = parse_builder_url(url)
                ship = build_ship(ShipSpec(builder_url=url), data, side)
                if ship.hull_design.level not in (4, 5):
                    return {
                        "ok": False,
                        "error": f"{side} hull level {ship.hull_design.level} is outside 4-5",
                    }
                rooms = []
                for index, placement in enumerate(parsed.placements):
                    room = ship.rooms[f"{side}-{index}"]
                    rooms.append(
                        {
                            "key": f"{placement.x},{placement.y}",
                            "instance_id": room.instance_id,
                            "short_name": room.design.short_name,
                            "type": room.design.room_type,
                            "x": room.x,
                            "y": room.y,
                            "width": room.design.width,
                            "height": room.design.height,
                            "power_use": room.design.power_use,
                            "power_gen": room.design.power_gen,
                            "min_ship_level": room.design.min_ship_level,
                            "hp": room.hp_max,
                            "armor": room.design.default_defence_bonus // 100,
                            "reload_frames": room.design.reload_frames,
                            "sprite": {
                                "url": (
                                    f"https://pixyship.com/sprites/"
                                    f"{room.design.sprite_source}.png"
                                    if room.design.sprite_source
                                    else ""
                                ),
                                "x": room.design.sprite_x,
                                "y": room.design.sprite_y,
                                "width": room.design.sprite_width,
                                "height": room.design.sprite_height,
                            },
                            "ai_enabled": room.design.room_type
                            not in {"Command", "Reactor", "Lift", "Corridor"},
                            "actions": self._room_actions(
                                data, room.design.room_type
                            ),
                        }
                    )
                result[side] = {
                    "builder_url": url,
                    "draft_rooms": {},
                    "draft_crew": [],
                    "hull": {
                        "name": ship.hull_design.name,
                        "level": ship.hull_design.level,
                        "hp": ship.hull_design.hp,
                        "columns": ship.hull_design.columns,
                        "rows": ship.hull_design.rows,
                        "mask": ship.hull_design.mask,
                    },
                    "rooms": rooms,
                }
            scenario_path = Path(
                str(config.get("scenario") or self.defaults["scenario"])
            )
            try:
                raw = json.loads(scenario_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                raw = {}
            for side, url in (
                ("attacker", attacker_url),
                ("defender", defender_url),
            ):
                side_raw = raw.get(side, {}) if isinstance(raw, dict) else {}
                if side_raw.get("builder_url") == url:
                    result[side]["draft_rooms"] = side_raw.get("rooms", {})
                    result[side]["draft_crew"] = side_raw.get("crew", [])
            return result
        except (BuilderError, LayoutError, DataError, OSError) as exc:
            return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        except Exception as exc:  # pragma: no cover - desktop boundary
            return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

    def crew_stats(self, config: dict[str, object] | None = None) -> dict:
        config = config or {}
        try:
            data = self._data(config)
            design = data.crew(int(str(config.get("design_id") or 0)))
            level = int(str(config.get("level") or 1))
            return {"ok": True, **self._crew_payload(design, data, level)}
        except (DataError, ScenarioError, ValueError) as exc:
            return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

    def run_battle(self, config: dict[str, object] | None = None) -> dict:
        config = config or {}
        try:
            seed = int(str(config.get("seed") or self.defaults["seed"]))
            if seed <= 0:
                raise ValueError("seed must be positive")
            data = self._data(config)
            draft = config.get("draft")
            if isinstance(draft, dict):
                scenario_path = self._write_draft(draft, seed)
            else:
                scenario_path = Path(
                    str(config.get("scenario") or self.defaults["scenario"])
                )
            if not scenario_path.is_file():
                raise FileNotFoundError(f"scenario not found: {scenario_path}")
            scenario = load_scenario(scenario_path, data)
            scenario.seed = seed
            result = BattleEngine(scenario, data).run()
            from .report import write_report

            write_report(result, self.output_dir, data)
            return {
                "ok": True,
                "summary": format_summary(result, self.output_dir),
                "visualizer": "/visualizer.html",
            }
        except (
            ScenarioError,
            DataError,
            BuilderError,
            LayoutError,
            OSError,
            ValueError,
        ) as exc:
            return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        except Exception as exc:  # pragma: no cover - desktop boundary
            return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

    def _write_draft(self, draft: dict, seed: int) -> Path:
        payload: dict[str, object] = {
            "schema_version": 1,
            "seed": seed,
            "max_frames": BATTLE_TIME_LIMIT_FRAMES,
        }
        for side in ("attacker", "defender"):
            side_data = draft.get(side)
            if not isinstance(side_data, dict):
                raise ValueError(f"missing {side} draft")
            builder_url = str(side_data.get("builder_url") or "").strip()
            if not builder_url:
                raise ValueError(f"missing {side} builder URL")
            payload[side] = {
                "builder_url": builder_url,
                "rooms": side_data.get("rooms") or {},
                "crew": side_data.get("crew") or [],
            }
        path = self.output_dir / "draft-scenario.json"
        path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        return path

    def browse(self, kind: str) -> str:
        import webview

        window = webview.windows[0]
        if kind == "scenario":
            result = window.create_file_dialog(
                webview.OPEN_DIALOG,
                file_types=("Scenario files (*.json)", "All files (*.*)"),
            )
        else:
            result = window.create_file_dialog(webview.FOLDER_DIALOG)
        return result[0] if result else ""


class _ControlHandler(SimpleHTTPRequestHandler):
    control_html: str = ""

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path in ("/", "/index.html"):
            body = self.control_html.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if path == "/visualizer.html":
            self.path = path
            super().do_GET()
            return
        self.send_error(404)

    def log_message(self, format: str, *args: object) -> None:
        return


def _control_html(defaults: dict[str, str]) -> str:
    values = {
        "__SCENARIO__": defaults["scenario"],
        "__ATTACKER_URL__": defaults.get("attacker_url", ""),
        "__DEFENDER_URL__": defaults.get("defender_url", ""),
        "__DATA_CACHE__": defaults["data_cache"],
        "__GAME_DATA__": defaults["game_data"],
        "__SEED__": str(defaults["seed"]),
        "__OUTPUT__": defaults["output"],
    }
    result = CONTROL_TEMPLATE
    for marker, value in values.items():
        result = result.replace(marker, html.escape(value, quote=True))
    return result


def start_control_server(
    output_dir: Path,
    defaults: dict[str, str],
) -> tuple[ThreadingHTTPServer, str]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    _ControlHandler.control_html = _control_html(defaults)

    def handler(*args, **kwargs):
        return _ControlHandler(*args, directory=str(output_dir), **kwargs)

    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{server.server_port}/"


def _scenario_urls(path: Path) -> tuple[str, str]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        attacker = raw.get("attacker", {}).get("builder_url", "")
        defender = raw.get("defender", {}).get("builder_url", "")
        return str(attacker), str(defender)
    except (OSError, json.JSONDecodeError, AttributeError):
        return "", ""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pss-desktop")
    parser.add_argument("--scenario", type=Path, default=None)
    parser.add_argument("--data-cache", type=Path, default=None)
    parser.add_argument("--game-data", type=Path, default=None)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--seed", type=int, default=12345)
    args = parser.parse_args(argv)

    try:
        import webview
    except ImportError:
        print('pywebview is not installed. Install with: pip install -e ".[desktop]"')
        return 2

    if getattr(sys, "frozen", False):
        base = Path(sys.executable).resolve().parent
    else:
        base = Path.cwd()
    bundle = Path(getattr(sys, "_MEIPASS", base))
    paths = default_paths(base, bundle)
    scenario_path = Path(args.scenario or paths["scenario"]).resolve()
    attacker_url, defender_url = _scenario_urls(scenario_path)
    output = Path(args.output or (Path(paths["output"]) / "desktop")).resolve()
    defaults = {
        "scenario": str(scenario_path),
        "attacker_url": attacker_url,
        "defender_url": defender_url,
        "data_cache": str(Path(args.data_cache or paths["data_cache"]).resolve()),
        "game_data": str(Path(args.game_data).resolve()) if args.game_data else "",
        "output": str(output),
        "seed": str(args.seed),
    }
    output.mkdir(parents=True, exist_ok=True)
    server, url = start_control_server(output, defaults)
    api = DesktopApi(output, defaults)
    try:
        webview.create_window(
            "PSS Battle Simulator",
            url,
            js_api=api,
            width=1280,
            height=900,
            min_size=(980, 680),
            maximized=True,
        )
        webview.start()
    finally:
        server.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
