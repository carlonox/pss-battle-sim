"""Pure helpers for the desktop launcher."""

from __future__ import annotations

import os
from pathlib import Path

from .model import BattleResult, TICKS_PER_SECOND


def default_game_data() -> str:
    """Return the optional local game-data directory from the environment."""
    return os.environ.get("PSS_GAME_DATA", "")


def default_paths(
    base_dir: Path,
    bundle_dir: Path | None = None,
) -> dict[str, str]:
    base = Path(base_dir)
    bundle = Path(bundle_dir) if bundle_dir is not None else base

    def pick(relative: str) -> str:
        bundled = bundle / relative
        if bundled.exists():
            return str(bundled)
        return str(base / relative)

    scenario = ""
    for relative in (
        "scenarios/level5-smoke.json",
        "scenarios/level4-smoke.json",
    ):
        candidate = bundled = bundle / relative
        if not bundled.exists():
            candidate = base / relative
        if candidate.exists():
            scenario = str(candidate)
            break
    return {
        "scenario": scenario,
        "data_cache": pick("data/cache"),
        "game_data": default_game_data(),
        "output": str(base / "out"),
    }


def format_summary(result: BattleResult, output_dir: Path | None = None) -> str:
    seconds = result.frames / TICKS_PER_SECOND
    lines = [
        f"Outcome: {result.outcome}",
        f"Frames: {result.frames} ({seconds:.1f} s at {TICKS_PER_SECOND} fps)",
        f"Attacker hull: {result.attacker.hull / 100:.2f} / "
        f"{result.attacker.hull_max / 100:.2f}",
        f"Defender hull: {result.defender.hull / 100:.2f} / "
        f"{result.defender.hull_max / 100:.2f}",
        "Attacker rooms destroyed: "
        f"{sum(1 for room in result.attacker.rooms.values() if room.hp <= 0)}",
        "Defender rooms destroyed: "
        f"{sum(1 for room in result.defender.rooms.values() if room.hp <= 0)}",
    ]
    if output_dir is not None:
        lines.append(f"Reports: {output_dir}")
        lines.append(f"Visualizer: {output_dir / 'visualizer.html'}")
    return "\n".join(lines)
