"""Battle timeline serialization."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from .model import Event


def write_timeline(events: list[Event], path: Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for event in events:
            handle.write(json.dumps(asdict(event), sort_keys=True) + "\n")
