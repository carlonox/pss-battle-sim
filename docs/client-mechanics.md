# Client Mechanics Extraction - Phase 0

Status: partial. The client structure is dumped, two mechanics are recovered, and the remaining formulas still need native decompilation.

## Toolchain used

- Il2CppDumper 6.7.46 (net7, rolled forward to the installed runtime).
- Cpp2IL 2022.1.0-pre-release.21.
- Game: Pixel Starships on Steam, Unity 6000.0.84f1, IL2CPP metadata version 31.
- Inputs: `GameAssembly.dll` and `global-metadata.dat` from the local Steam install.
- Outputs: `DummyDll`, `dump.cs`, `script.json`, `il2cpp.h`, C# stubs and ISIL dumps in the local temp directory. Not committed.

## Recovered mechanics

### Frame size

`BattleFrameController` static constructor (`.cctor`) initializes the static field `FRAME_SIZE` to `40`.

ISIL evidence:

```
013 Move [rcx+4], 40
```

The class also has `currentFrame`, `framesPerSecond`, `frameTime`, `HazardIntervalFrames` and frame iterators for ships, rooms, lifts, crew, missiles and crafts.

Conclusion: the game advances in frames and uses 40 frames per unit used by the design stats. This confirms the frame-based engine and removes the wiki dependency for the tick constant.

### Damage reduction

`RoomBattleEntity.get_DamageReduction()` calls `PSRoom.get_TotalDefenceBonus()` and computes:

```
ratio = 1 - (100 / (100 + TotalDefenceBonus))
damage_reduction = ratio * 100
```

Equivalently:

```
DR% = 100 * TotalDefenceBonus / (100 + TotalDefenceBonus)
```

This matches `damage_reduction_percent(armor) = armor * 100 / (100 + armor)` in `src/pss_sim/combat.py`, rounded to an integer percentage. Source tag: `client`.

### Crew ability type ids

`SpecialAbilityType` in the client metadata defines the numeric ids. The supported display-name mapping used by the data layer is:

| Display name | Id | Effect |
|---|---|---|
| First Aid | 1 | HealSelfHp |
| Healing Rain | 2 | HealSameRoomCharacters |
| Rush | 3 | AddReload |
| System Hack | 4 | DeductReload |
| Urgent Repair | 5 | HealRoomHp |
| Ultra Dismantle | 6 | DamageToRoom |

The client id mapping lists `Ultra Dismantle` (6), but the current engine supports only ids 1-5 and logs id 6 as unsupported; do not assume every recoverable id is implemented.

`DoNotUseSpecialPower` (58) and `SkipSpecialPower` (88) share the `UseSpecialPower` action category but must not fire the ability.

Heal arguments are HP points and are multiplied by 100 into fixed-point HP. AddReload and DeductReload arguments are frame counts and stay raw.

### Damage channels and armor

The simulator keeps the damage channels separate, matching the game's damage
categories (see `https://pixelstarships.fandom.com/wiki/Category:Damage`):

| Channel | Current model |
|---|---|
| System | Room HP and room modules/barriers; surplus can spill to hull |
| Direct system (armor piercing) | Room damage that bypasses damage reduction |
| Hull | Direct ship hull damage |
| Shield | Shield pool damage, independent of room armor |
| Character | Crew HP in the room |

The client formula `DR% = 100 * defence / (100 + defence)` is verified. The
caller that chooses which channel receives the reduction is not decoded yet.
The shipped provisional rule is: ordinary rooms use the reduction on system
damage; a `Command` room is indestructible and its defence reduces hull damage
instead (400 defence -> 80% reduction). That Command behavior comes from
user-reported game behavior and remains provisional until the native caller is
decompiled.

## Present but not decoded

The following members exist and are the next Phase 0 targets:

- `RoomBattleEntity.CalculateReloadModifier()` - native body is large; Cpp2IL IL recovery produced `throw null`, while ISIL is available.
- `RoomBattleEntity.ReloadRate`, `ReloadRateWithoutReloadModifier`, `ReloadRateWithoutPower`, `MaxReload`, `ReloadProgress`.
- `RoomBattleEntity.DamageReduction` and `TotalDefenceBonus`.
- `BattleFrameController.FrameHandler`, `UpdateNextFrame`, `UpdateAllBattleObjectsFrames`.
- `CharacterBattleEntity.DealDamage`, `FireWeaponAtTarget`, `AddDamageReductionToQueue`.
- `ShipBattleEntity` damage and shield paths.

## Current source tags

- `client`: frame size 40, damage reduction formula.
- `provisional`: reload modifier curve, AI update order, missile flight model, no-room hull fallback, crew walking interval, shield recharge. Engine evasion now follows the client formula: base dodge × (100 + Engine crew stat in that room)/100 × power ratio, summed across engines, then converted with `100 × (1 - exp(combined/100 × ln(0.2)))`.
- `pixyship`: room, hull, crew, missile and item stats.
- `report`: reload values are frames and observed shot counts.

## Next step

Run Ghidra or IDA against `GameAssembly.dll` with `script.json` and `il2cpp.h`, decompile the target methods, and replace the provisional formulas one at a time with a regression test per formula.
