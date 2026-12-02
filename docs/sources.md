# Sources and Evidence Policy

This project uses four source levels. The order is strict: a lower level never overrides a higher level without a documented conflict.

## 1. Local game client

Authoritative for formulas and constants when read or decompiled directly.

| Source | Path | Use |
|---|---|---|
| Native game assembly | `<steam>/steamapps/common/Pixel Starships/GameAssembly.dll` | Combat method bodies and constants after decompilation |
| IL2CPP metadata | `<steam>/steamapps/common/Pixel Starships/Pixel Starships_Data/il2cpp_data/Metadata/global-metadata.dat` | Class and method names, string literals |
| Room designs | `<game-data-dir>/RoomDesigns.txt` | Room stats, reload, power, level gates |
| Character designs | `<game-data-dir>/CharacterDesigns.txt` | Crew stats and abilities |
| Missile designs | `<game-data-dir>/MissileDesigns.txt` | Missile damage and effects |
| Craft designs | `<game-data-dir>/CraftDesigns.txt` | Craft flight, HP and attack stats |
| Conditions | `<game-data-dir>/ConditionTypes.txt` | AI condition catalog; the current cache contains 610 entries |
| Actions | `<game-data-dir>/ActionTypes.txt` | AI action catalog; the current cache contains 96 entries |

Verified class and method names in the metadata include `BattleFrameController`, `BattleManager`, `CalculateDamageReductionPercent`, `CalculateReloadModifier`, `GetConnectedRoomArmorContributions`, `ApplyEvasionDamage`, `DealDamage`, `FireWeaponAtTarget` and `GetRandomRoomTarget`.

Game client files and full XML dumps are not committed. Only the tiny hand-maintained fixtures under `tests/fixtures/game/` are included for tests; do not add more game data.

## 2. Pixyship

Primary catalog and builder source.

| Source | URL | Use |
|---|---|---|
| Builder | `https://pixyship.com/builder` | Ship URL format and layout geometry |
| Ships API | `https://pixyship.com/api/ships` | Hull masks, columns, rows, HP |
| Rooms API | `https://pixyship.com/api/rooms` | Room stats, power, reload, damage, minimum level |
| Crew API | `https://pixyship.com/api/crew` | Crew stat ranges, abilities, equipment slots |
| Missiles API | `https://pixyship.com/api/missiles` | Missile damage, speed, effects |
| Items API | `https://pixyship.com/api/items` | Equipment bonuses |

The API requires `Accept: application/json` plus browser-like `Referer` and `Origin` headers. Snapshots are cached outside git and pinned by SHA-256 in `data/cache/manifest.json`. The CLI validates the manifest only when `--manifest` is passed; it is not enforced by default.

## 3. PSS-BattleStats

Reference for the battle report schema, decoder and real samples.

| Source | URL | Use |
|---|---|---|
| Repository | `https://github.com/TounSec/PSS-BattleStats` | MIT-licensed Rust implementation and schema |
| Codec | `crates/pss-codec/src/lib.rs` | LZ4 block decompression, base64 JSON decoding |
| Model | `crates/pss-model/src/lib.rs` | `battleReport` field mappings and enums |
| Sample | PSS-BattleStats upstream sample | One real level-26 report was decoded during development; it is not redistributed in this repository |

The decoded sample produced `last_frame=1917`, attacker victory and 22/22 attacker hull. It is not a level 1-5 fixture and is only used for schema and reload-scheduler tests.

## 4. Wiki fallback

Used only when the first three levels do not cover a mechanic.

| Source | URL | Use |
|---|---|---|
| Herzbube PSSCombat | `https://wiki.herzbube.ch/wiki/PSSCombat` | Frame-based timing, damage categories and crew combat hypotheses |
| Herzbube PSSAI | `https://wiki.herzbube.ch/wiki/PSSAI` | AI command loop, action priority and target selection hypotheses |

Rules:

- Every wiki-derived value is tagged `wiki-fallback` in code.
- No wiki fallback module is currently shipped. If a wiki value is used, it must be isolated in `src/pss_sim/mechanics/` and tagged; provisional formulas currently live in `src/pss_sim/mechanics/provisional.py`.
- A wiki value is replaced by a client-derived value as soon as Phase 0 recovers one.
- Wiki pages are not used for stats, room data or strategy.

## Conflict log

| Date | Topic | Sources | Resolution |
|---|---|---|---|
| 2026-11-29 | Reload unit | `RoomDesigns.txt`, PSS-BattleStats sample | Reload is in frames. `BT:10` reload 110 fired 17 times in 1917 frames; `MLZ:10` reload 195 fired 9 times. |
| 2026-11-29 | Tick rate | `BattleFrameController` static constructor | 40 frames per unit, confirmed by `FRAME_SIZE = 40`. The wiki fallback is superseded. |
| 2026-11-29 | Damage reduction | `RoomBattleEntity.get_DamageReduction()` | `DR% = 100 * defence / (100 + defence)`, confirmed from ISIL. The provisional formula matches. |
| 2026-11-29 | Non-powered room HP | `RoomDesigns.txt`, wiki fallback | `DefaultDefenceBonus=400` exists for bridge, bedroom and storage rooms. The wiki previously described 150-300 innate armor. The client value wins; the exact HP/defense use is a Phase 0 item. |

## Source tagging

Every mechanics constant or formula must carry one of these tags; the tag is required when a value is added, not retroactively on every module:

- `client`: read from local game files or decompiled code.
- `pixyship`: read from the pixyship API or builder.
- `report`: inferred from a real battle report.
- `wiki-fallback`: taken from the fallback wiki.
- `provisional`: an explicit placeholder pending Phase 0.

`provisional` values are listed in `docs/client-mechanics.md` as they are replaced.
