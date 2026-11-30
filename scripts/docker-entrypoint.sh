#!/bin/sh
set -eu

SCENARIO="${SCENARIO:-scenarios/level4-smoke.json}"
OUT="${OUT:-out/docker}"
DATA_CACHE="${DATA_CACHE:-data/cache}"
SEED="${SEED:-12345}"
PORT="${PORT:-8080}"

if [ "$(id -u)" = "0" ]; then
    mkdir -p "$OUT"
    # Bind mounts on Docker Desktop may not support chown; a 0777 mount still works.
    chown -R app:app "$OUT" 2>/dev/null || true
    exec setpriv --reuid=app --regid=app --init-groups "$0" "$@"
fi

if [ ! -f "$DATA_CACHE/rooms.json" ]; then
    echo "missing data cache at $DATA_CACHE" >&2
    echo "run: python -m pss_sim.fetch --cache data/cache --game-data <game-data-dir>" >&2
    exit 2
fi

mkdir -p "$OUT"
set -- --scenario "$SCENARIO" --out "$OUT" --data-cache "$DATA_CACHE" --seed "$SEED"

if [ -n "${MANIFEST:-}" ]; then
    if [ -z "${GAME_DATA:-}" ]; then
        echo "MANIFEST requires GAME_DATA" >&2
        exit 2
    fi
    set -- "$@" --manifest "$MANIFEST" --game-data "$GAME_DATA"
fi

python -m pss_sim.cli "$@"
exec python -m http.server "$PORT" --directory "$OUT"
