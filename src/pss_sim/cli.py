"""Command-line entry point."""

from __future__ import annotations

import argparse
from pathlib import Path

from .builder import BuilderError, LayoutError
from .data import DataError, DataStore
from .engine import BattleEngine
from .model import TICKS_PER_SECOND
from .report import write_report
from .scenario import ScenarioError, load_scenario


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pss-sim")
    parser.add_argument(
        "--scenario",
        type=Path,
        default=Path("scenarios/level4-smoke.json"),
    )
    parser.add_argument("--out", type=Path, default=Path("out"))
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--data-cache", type=Path, default=Path("data/cache"))
    parser.add_argument("--game-data", type=Path, default=None)
    parser.add_argument("--manifest", type=Path, default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        data = DataStore(
            args.data_cache,
            game_data_dir=args.game_data,
            manifest_path=args.manifest,
        )
        scenario = load_scenario(args.scenario, data)
        if args.seed is not None:
            scenario.seed = args.seed
        result = BattleEngine(scenario, data).run()
        write_report(result, args.out, data)
    except (ScenarioError, DataError, BuilderError, LayoutError) as exc:
        print(f"error: {exc}")
        return 2
    except Exception as exc:  # noqa: BLE001 - CLI boundary
        print(f"error: {exc}")
        return 1

    print(f"Outcome: {result.outcome}")
    print(
        f"Frames: {result.frames} "
        f"({result.frames / TICKS_PER_SECOND:.1f} s at "
        f"{TICKS_PER_SECOND} fps)"
    )
    print(
        f"Attacker hull: {result.attacker.hull / 100:.2f} / "
        f"{result.attacker.hull_max / 100:.2f}"
    )
    print(
        f"Defender hull: {result.defender.hull / 100:.2f} / "
        f"{result.defender.hull_max / 100:.2f}"
    )
    print(f"Reports written to: {args.out}")
    print(f"Visualizer: {args.out / 'visualizer.html'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
