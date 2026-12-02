"""Room and crew AI command evaluation."""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from .abilities import use_ability
from .crew import shortest_path
from .data import DataError, DataStore
from .model import ActionType, AICommand, Crew, Event, Room, Ship


@dataclass
class AIContext:
    data: DataStore
    ship: Ship
    enemy: Ship
    frame: int
    rng: random.Random
    target_cache: dict[str, str] = field(default_factory=dict)
    unsupported_conditions: set[int] = field(default_factory=set)
    unsupported_actions: set[int] = field(default_factory=set)
    reported: set[tuple[str, int]] = field(default_factory=set)


SUPPORTED_CONDITIONS = {
    1,
    18,
    21,
    22,
    26,
    27,
    28,
    32,
    33,
    34,
    35,
    36,
    37,
    38,
    39,
    52,
    53,
    643,
    644,
}

SUPPORTED_ACTION_KEYS = {
    "IncreasePowerBy1",
    "DecreasePowerBy1",
    "SetMaximumPower",
    "SetZeroPower",
    "SetOnePower",
    "SetTwoPower",
    "SetThreePower",
    "TargetEnemyShields",
    "TargetEnemyReactors",
    "TargetEnemyLaser",
    "TargetEnemyMissiles",
    "TargetEnemyTeleport",
    "TargetEnemyEngines",
    "TargetRandomEnemyRoom",
    "TargetAnotherTarget",
    "TargetConditionRoom",
    "TargetYourShields",
    "TargetYourReactors",
    "TargetYourLaser",
    "TargetYourMissiles",
    "TargetYourTeleport",
    "TargetYourHangar",
    "TargetYourAntiCraft",
    "TargetCurrentRoom",
    "TargetOriginRoom",
    "UseSpecialPower",
    "DoNotUseSpecialPower",
}

NON_TARGETABLE_ROOM_TYPES = {
    "Command",
    "Lift",
    "Wall",
    "Armor",
    "Storage",
    "Mineral",
    "Gas",
    "Bedroom",
    "Corridor",
    "Vent",
}


def is_targetable(room: Room) -> bool:
    return room.hp > 0 and room.design.room_type not in NON_TARGETABLE_ROOM_TYPES


def _log_unsupported(
    ctx: AIContext,
    kind: str,
    type_id: int,
) -> Event | None:
    key = (kind, type_id)
    if key in ctx.reported:
        return None
    ctx.reported.add(key)
    return Event(
        frame=ctx.frame,
        type="ai_unsupported",
        side=ctx.ship.side,
        data={"kind": kind, "id": type_id},
    )


def _condition_true(condition_id: int, owner: Room, ctx: AIContext) -> bool:
    if condition_id == 1:
        return True
    if condition_id == 18:
        return ctx.enemy.shield > 0
    if condition_id == 21:
        return ctx.enemy.shield == 0
    if condition_id == 22:
        return ctx.enemy.shield >= ctx.enemy.shield_max
    if condition_id == 26:
        return ctx.ship.shield == 0
    if condition_id == 27:
        return ctx.ship.shield > 0
    if condition_id == 28:
        return ctx.ship.shield >= ctx.ship.shield_max
    if condition_id == 32:
        return any(room.hp > 0 for room in ctx.enemy.rooms.values())
    if condition_id == 33:
        return any(room.hp < room.hp_max for room in ctx.ship.rooms.values())
    if condition_id == 34:
        return any(
            room.design.room_type == "Engine" and room.hp > 0
            for room in ctx.enemy.rooms.values()
        )
    if condition_id == 35:
        return any(
            room.design.room_type == "Shield" and room.hp > 0
            for room in ctx.enemy.rooms.values()
        )
    if condition_id == 36:
        return any(
            room.design.room_type == "Missile" and room.hp > 0
            for room in ctx.enemy.rooms.values()
        )
    if condition_id == 37:
        return any(
            room.design.room_type == "Teleport" and room.hp > 0
            for room in ctx.enemy.rooms.values()
        )
    if condition_id == 38:
        return any(
            room.design.room_type == "Reactor" and room.hp > 0
            for room in ctx.enemy.rooms.values()
        )
    if condition_id == 39:
        return any(
            room.design.room_type in ("Laser", "Cannon") and room.hp > 0
            for room in ctx.enemy.rooms.values()
        )
    if condition_id == 52:
        return owner.hp < owner.hp_max
    if condition_id == 53:
        return owner.hp * 100 <= owner.hp_max * 50
    return False


def _category_for_target(action: ActionType) -> str | None:
    mapping = {
        "TargetEnemyShields": "Shield",
        "TargetEnemyReactors": "Reactor",
        "TargetEnemyLaser": "Laser",
        "TargetEnemyMissiles": "Missile",
        "TargetEnemyTeleport": "Teleport",
        "TargetEnemyEngines": "Engine",
        "TargetRandomEnemyRoom": "Any",
        "TargetAnotherTarget": "Any",
        "TargetConditionRoom": "Any",
    }
    return mapping.get(action.key)


def choose_target(
    rooms: list[Room],
    category: str,
    ctx: AIContext,
) -> str | None:
    valid = []
    for room in rooms:
        if not is_targetable(room):
            continue
        if category == "Any":
            valid.append(room)
        elif category == "Laser":
            if room.design.room_type in ("Laser", "Cannon"):
                valid.append(room)
        elif room.design.room_type == category:
            valid.append(room)
    valid_ids = {room.instance_id for room in valid}
    cached = ctx.target_cache.get(category)
    if cached in valid_ids:
        return cached
    if not valid:
        return None
    chosen = ctx.rng.choice(valid).instance_id
    ctx.target_cache[category] = chosen
    return chosen


def _execute_action(action: ActionType, room: Room, ctx: AIContext) -> Event | None:
    category = action.category
    if category == "SetPower":
        if action.key == "IncreasePowerBy1":
            value = room.assigned_power + 1
        elif action.key == "DecreasePowerBy1":
            value = room.assigned_power - 1
        elif action.key == "SetMaximumPower":
            value = room.design.power_use
        elif action.key == "SetZeroPower":
            value = 0
        elif action.key in (
            "SetOnePower",
            "SetTwoPower",
            "SetThreePower",
            "SetFourPower",
            "SetFivePower",
            "SetSixPower",
        ):
            value = action.parameter_value
        else:
            return None
        room.assigned_power = max(0, min(value, room.design.power_use))
        room.desired_power = room.assigned_power
        return Event(
            frame=ctx.frame,
            type="power_change",
            side=ctx.ship.side,
            room=room.instance_id,
            data={"power": room.assigned_power},
        )
    if category == "SetItem":
        if action.key.startswith("SetItem"):
            room.ammo_design_id = action.parameter_value
            try:
                room.ammo_name = ctx.data.missile(room.ammo_design_id).name
            except DataError:
                room.ammo_name = ""
            return Event(
                frame=ctx.frame,
                type="ammo_change",
                side=ctx.ship.side,
                room=room.instance_id,
                data={
                    "ammo": room.ammo_design_id,
                    "ammo_name": room.ammo_name,
                },
            )
        return None
    if category == "Target":
        target_category = _category_for_target(action)
        if target_category is None:
            return None
        target = choose_target(list(ctx.enemy.rooms.values()), target_category, ctx)
        if target is None:
            return None
        room.target_instance_id = target
        return Event(
            frame=ctx.frame,
            type="target_change",
            side=ctx.ship.side,
            room=room.instance_id,
            target=target,
        )
    return None


def _command_priority(command: AICommand, data: DataStore) -> int:
    try:
        action = data.action(command.action_type_id)
    except DataError:
        return 1
    return 2 if action.category == "Target" else 1


def process_room_ai(
    room: Room,
    enemy: Ship,
    commands: list[AICommand],
    ctx: AIContext,
) -> list[Event]:
    events: list[Event] = []
    performed: set[str] = set()
    ordered = sorted(commands, key=lambda command: _command_priority(command, ctx.data))
    for command in ordered:
        try:
            action = ctx.data.action(command.action_type_id)
        except DataError:
            event = _log_unsupported(ctx, "action", command.action_type_id)
            if event is not None:
                events.append(event)
            continue
        if action.key not in SUPPORTED_ACTION_KEYS:
            event = _log_unsupported(ctx, "action", command.action_type_id)
            if event is not None:
                events.append(event)
            continue
        if action.category in performed:
            continue
        try:
            ctx.data.condition(command.condition_type_id)
        except DataError:
            event = _log_unsupported(ctx, "condition", command.condition_type_id)
            if event is not None:
                events.append(event)
            continue
        if command.condition_type_id not in SUPPORTED_CONDITIONS:
            event = _log_unsupported(ctx, "condition", command.condition_type_id)
            if event is not None:
                events.append(event)
            continue
        if not _condition_true(command.condition_type_id, room, ctx):
            continue
        event = _execute_action(action, room, ctx)
        if event is not None:
            events.append(event)
            performed.add(action.category)
    return events


def _crew_condition_true(
    condition_id: int,
    crew: Crew,
    ctx: AIContext,
) -> bool:
    if condition_id == 1:
        return True
    if condition_id == 18:
        return ctx.enemy.shield > 0
    if condition_id == 21:
        return ctx.enemy.shield == 0
    if condition_id == 33:
        return any(room.hp < room.hp_max for room in ctx.ship.rooms.values())
    if condition_id == 35:
        return any(
            room.design.room_type == "Shield" and room.hp > 0
            for room in ctx.enemy.rooms.values()
        )
    if condition_id == 38:
        return any(
            room.design.room_type == "Reactor" and room.hp > 0
            for room in ctx.enemy.rooms.values()
        )
    if condition_id == 39:
        return any(
            room.design.room_type in ("Laser", "Cannon") and room.hp > 0
            for room in ctx.enemy.rooms.values()
        )
    if condition_id == 52:
        return crew.hp < crew.hp_max
    if condition_id == 53:
        return crew.hp * 100 <= crew.hp_max * 50
    if condition_id == 643:
        return any(member.hp < member.hp_max for member in ctx.ship.crew)
    if condition_id == 644:
        return any(member.hp >= member.hp_max for member in ctx.ship.crew)
    return False


def _crew_target_category(
    action: ActionType,
    condition_id: int,
) -> str | None:
    mapping = {
        "TargetYourShields": "Shield",
        "TargetYourReactors": "Reactor",
        "TargetYourLaser": "Laser",
        "TargetYourMissiles": "Missile",
        "TargetYourTeleport": "Teleport",
        "TargetYourMedicals": "Medical",
        "TargetYourHangar": "Carrier",
        "TargetYourAntiCraft": "AntiCraft",
        "TargetYourCannon": "Cannon",
        "TargetCurrentRoom": "Current",
        "TargetOriginRoom": "Origin",
        "TargetAnotherTarget": "Current",
        "TargetEnemyShields": "EnemyShield",
        "TargetEnemyReactors": "EnemyReactor",
        "TargetEnemyLaser": "EnemyLaser",
        "TargetEnemyMissiles": "EnemyMissile",
        "TargetEnemyTeleport": "EnemyTeleport",
        "TargetEnemyEngines": "EnemyEngine",
        "TargetRandomEnemyRoom": "EnemyAny",
    }
    if action.key == "TargetConditionRoom":
        if condition_id == 33:
            return "FriendlyDamaged"
        if condition_id in (52, 53, 643, 644):
            return "Current"
        return None
    return mapping.get(action.key)


def choose_friendly_target(
    ship: Ship,
    crew: Crew,
    category: str,
    ctx: AIContext,
) -> str | None:
    if category == "Current":
        if crew.room_instance_id in ship.rooms:
            return crew.room_instance_id
        return None
    if category == "Origin":
        if crew.initial_room_instance_id in ship.rooms:
            return crew.initial_room_instance_id
        return None
    valid = []
    for room in ship.rooms.values():
        if room.hp <= 0 and category != "FriendlyDamaged":
            continue
        if category == "FriendlyDamaged":
            if room.hp < room.hp_max:
                valid.append(room)
        elif category == "Any":
            valid.append(room)
        elif category == "Laser" and room.design.room_type in ("Laser", "Cannon"):
            valid.append(room)
        elif room.design.room_type == category:
            valid.append(room)
    best: str | None = None
    best_length = 1_000_000
    for room in valid:
        path = shortest_path(ship.room_graph, crew.room_instance_id, room.instance_id)
        if path and len(path) < best_length:
            best = room.instance_id
            best_length = len(path)
    return best


def _crew_priority(command: AICommand, data: DataStore) -> int:
    try:
        action = data.action(command.action_type_id)
    except DataError:
        return 3
    # Ability first: a target assignment must not move the crew away from the
    # room where a heal/Rush/system-hack is meant to fire this frame.
    if action.category == "UseSpecialPower":
        return 1
    if action.category == "Target":
        return 2
    return 3


def process_crew_ai(
    crew: Crew,
    ship: Ship,
    enemy: Ship,
    ctx: AIContext,
) -> list[Event]:
    events: list[Event] = []
    performed: set[str] = set()
    ordered = sorted(crew.ai, key=lambda command: _crew_priority(command, ctx.data))
    for command in ordered:
        try:
            action = ctx.data.action(command.action_type_id)
        except DataError:
            event = _log_unsupported(ctx, "action", command.action_type_id)
            if event is not None:
                events.append(event)
            continue
        if action.key not in SUPPORTED_ACTION_KEYS:
            event = _log_unsupported(ctx, "action", command.action_type_id)
            if event is not None:
                events.append(event)
            continue
        if action.category in performed:
            continue
        try:
            ctx.data.condition(command.condition_type_id)
        except DataError:
            event = _log_unsupported(ctx, "condition", command.condition_type_id)
            if event is not None:
                events.append(event)
            continue
        if command.condition_type_id not in SUPPORTED_CONDITIONS:
            event = _log_unsupported(ctx, "condition", command.condition_type_id)
            if event is not None:
                events.append(event)
            continue
        if not _crew_condition_true(command.condition_type_id, crew, ctx):
            continue
        if action.category == "Target":
            category = _crew_target_category(action, command.condition_type_id)
            if category is None:
                continue
            if category.startswith("Enemy") and not crew.on_enemy_ship:
                room = ship.rooms.get(crew.room_instance_id)
                if room is None or room.design.room_type != "Teleport":
                    # Crew target actions are boarding orders; outside a
                    # teleporter they would select an unreachable room.
                    continue
            if category.startswith("Enemy"):
                target = choose_target(
                    list(enemy.rooms.values()), category[5:], ctx
                )
            else:
                target = choose_friendly_target(ship, crew, category, ctx)
            if target is None:
                continue
            crew.target_room_instance_id = target
            events.append(
                Event(
                    frame=ctx.frame,
                    type="crew_target_change",
                    side=ship.side,
                    room=crew.room_instance_id,
                    target=target,
                    data={"crew": crew.instance_id},
                )
            )
            performed.add(action.category)
        elif action.category == "UseSpecialPower":
            if action.key != "UseSpecialPower":
                continue
            ability_events = use_ability(crew, ship, enemy, ctx.frame)
            if ability_events:
                events.extend(ability_events)
                performed.add(action.category)
    return events


def process_boarder_ai(
    ship: Ship,
    frame: int,
    data: DataStore,
    rng: random.Random,
    reported: set[tuple[str, int]] | None = None,
) -> list[Event]:
    """Run a boarded crew's own AI in the host ship's room graph."""
    if reported is None:
        reported = set()
    ctx = AIContext(
        data=data, ship=ship, enemy=ship, frame=frame, rng=rng, reported=reported
    )
    events: list[Event] = []
    for member in ship.crew:
        if member.hp <= 0 or not member.side or member.side == ship.side or member.stun_frames > 0:
            continue
        events.extend(process_crew_ai(member, ship, ship, ctx))
    return events


def process_ship_ai(
    ship: Ship,
    enemy: Ship,
    frame: int,
    data: DataStore,
    rng: random.Random,
    reported: set[tuple[str, int]] | None = None,
) -> list[Event]:
    if reported is None:
        reported = set()
    ctx = AIContext(
        data=data,
        ship=ship,
        enemy=enemy,
        frame=frame,
        rng=rng,
        reported=reported,
    )
    events: list[Event] = []
    for room in ship.rooms.values():
        events.extend(process_room_ai(room, enemy, room.ai, ctx))
    for member in ship.crew:
        if member.hp <= 0 or (member.side and member.side != ship.side):
            continue
        events.extend(process_crew_ai(member, ship, enemy, ctx))
    return events
