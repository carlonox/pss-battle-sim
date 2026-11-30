"""Compare simulated battle reports with real PSS-BattleStats reports."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def _number(report: dict, path: tuple[str, ...], missing: set[str]) -> float:
    current: object = report
    for key in path:
        if not isinstance(current, dict) or key not in current:
            missing.add(".".join(path))
            return 0
        current = current[key]
    if isinstance(current, (int, float)):
        return float(current)
    missing.add(".".join(path))
    return 0


def compare_reports(expected: dict, actual: dict) -> dict:
    missing: set[str] = set()
    expected_battle = expected.get("battleReport", {})
    actual_battle = actual.get("battleReport", {})
    if not isinstance(expected_battle, dict):
        expected_battle = {}
    if not isinstance(actual_battle, dict):
        actual_battle = {}

    expected_outcome = int(_number(expected_battle, ("e",), missing))
    actual_outcome = int(_number(actual_battle, ("e",), missing))
    last_frame = abs(
        _number(expected_battle, ("f",), missing)
        - _number(actual_battle, ("f",), missing)
    )
    hull_damage = 0.0
    shield_damage = 0.0
    for side in ("a", "b"):
        hull_damage += abs(
            _number(expected_battle, (side, "i"), missing)
            - _number(actual_battle, (side, "i"), missing)
        )
        shield_damage += abs(
            _number(expected_battle, (side, "h"), missing)
            - _number(actual_battle, (side, "h"), missing)
        )

    def shots_by_design(battle: dict, side: str) -> dict[int, list[int]]:
        rooms = battle.get(side, {}).get("a", {})
        grouped: dict[int, list[int]] = {}
        if not isinstance(rooms, dict):
            missing.add(f"{side}.a")
            return grouped
        for room in rooms.values():
            if not isinstance(room, dict):
                continue
            design = room.get("b")
            shots = room.get("o", 0)
            if isinstance(design, int) and isinstance(shots, (int, float)):
                grouped.setdefault(design, []).append(int(shots))
        for values in grouped.values():
            values.sort()
        return grouped

    shot_error = 0.0
    for side in ("a", "b"):
        expected_shots = shots_by_design(expected_battle, side)
        actual_shots = shots_by_design(actual_battle, side)
        for design in sorted(set(expected_shots) | set(actual_shots)):
            expected_values = expected_shots.get(design, [])
            actual_values = actual_shots.get(design, [])
            for index in range(max(len(expected_values), len(actual_values))):
                expected_value = (
                    expected_values[index] if index < len(expected_values) else 0
                )
                actual_value = (
                    actual_values[index] if index < len(actual_values) else 0
                )
                shot_error += abs(expected_value - actual_value)

    return {
        "outcome_match": int(expected_outcome == actual_outcome),
        "last_frame_abs_error": last_frame,
        "hull_damage_abs_error": hull_damage,
        "shield_damage_abs_error": shield_damage,
        "shot_count_abs_error": shot_error,
        "missing_fields": sorted(missing),
    }


def format_comparison(metrics: dict) -> str:
    lines = []
    for key in sorted(metrics):
        value = metrics[key]
        if isinstance(value, list):
            value = ", ".join(str(item) for item in value) or "none"
        lines.append(f"{key}: {value}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pss-sim calibrate")
    parser.add_argument("--expected", required=True, type=Path)
    parser.add_argument("--actual", required=True, type=Path)
    args = parser.parse_args(argv)
    expected = json.loads(args.expected.read_text(encoding="utf-8"))
    actual = json.loads(args.actual.read_text(encoding="utf-8"))
    print(format_comparison(compare_reports(expected, actual)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
