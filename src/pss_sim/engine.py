"""Frame-based battle engine."""

from __future__ import annotations

import random

from .ai import is_targetable, process_boarder_ai, process_ship_ai
from .builder import build_ship
from .combat import apply_damage, recharge_shield, tick_evasion
from .crafts import tick_crafts
from .crew import tick_crew, tick_medical
from .boarding import tick_crew_combat, tick_teleport
from .crew_stats import build_crew
from .data import DataError, DataStore
from .mechanics import Mechanics
from .mechanics.provisional import ProvisionalMechanics
from .model import (
    BattleResult,
    Crew,
    DamagePacket,
    Event,
    MissileDesign,
    MissileInFlight,
    Room,
    Ship,
    ShipSpec,
)
from .power import allocate_power
from .scenario import Scenario


def tick_weapon(room: Room, mechanics: Mechanics, crew: list[Crew]) -> bool:
    """Advance one frame; return True when the weapon fires."""
    base = room.design.reload_frames
    if base <= 0:
        return False
    modifier = max(1, mechanics.reload_modifier(room, crew))
    effective = max(1, base * 100 // modifier)
    if room.reload_remaining > effective:
        room.reload_remaining = effective
    room.reload_remaining -= 1
    if room.reload_remaining <= 0:
        room.reload_remaining = effective
        return True
    return False


def build_ship_with_crew(spec: ShipSpec, data: DataStore, side: str) -> Ship:
    ship = build_ship(spec, data, side)
    for index, crew_spec in enumerate(spec.crew):
        ship.crew.append(build_crew(crew_spec, data, side, index))
    from .combat import evasion_chance_bp

    ship.evasion = evasion_chance_bp(ship)
    ship.evasion_max = ship.evasion
    ship.evasion_initial = ship.evasion
    ship.evasion_max_initial = ship.evasion_max
    return ship


def _first_alive_room(ship: Ship) -> Room | None:
    for room in ship.rooms.values():
        if is_targetable(room):
            return room
    return None


def _select_target(room: Room, enemy: Ship) -> Room | None:
    if room.target_instance_id is not None:
        target = enemy.rooms.get(room.target_instance_id)
        if target is not None and target.hp > 0:
            return target
    return _first_alive_room(enemy)


# PSSCombat gives 12 px/frame for missiles. The user's battle observation is
# ~3 s for a 29-column hull, so scale the front distance by the two hull widths
# instead of forcing the old 3500 px fixed field.
MISSILE_CELL_PIXELS = 25
MISSILE_PIXELS_PER_FRAME = 12


def launch_missile(
    ship: Ship,
    enemy: Ship,
    room: Room,
    missile: MissileDesign,
) -> MissileInFlight:
    target = _select_target(room, enemy)
    distance = (
        ship.hull_design.columns + enemy.hull_design.columns
    ) * MISSILE_CELL_PIXELS
    flight_frames = max(
        1, round(distance / MISSILE_PIXELS_PER_FRAME)
    )
    packet = DamagePacket(
        system=missile.system_damage,
        hull=missile.hull_damage,
        shield=missile.shield_damage,
        character=missile.character_damage,
        direct_system=missile.direct_system_damage,
    )
    in_flight = MissileInFlight(
        side=ship.side,
        source_room=room.instance_id,
        target_room=target.instance_id if target is not None else "",
        remaining_frames=flight_frames,
        packet=packet,
        sprite_id=missile.sprite_id,
        sprite_source=missile.sprite_source,
        sprite_x=missile.sprite_x,
        sprite_y=missile.sprite_y,
        sprite_width=missile.sprite_width,
        sprite_height=missile.sprite_height,
    )
    ship.missiles.append(in_flight)
    room.missiles_fired += 1
    return in_flight


def tick_missiles(
    ship: Ship,
    enemy: Ship,
    mechanics: Mechanics,
    frame: int,
    rng: random.Random | None = None,
) -> list[Event]:
    rng = rng or random.Random(0)
    events: list[Event] = []
    remaining: list[MissileInFlight] = []
    for missile in ship.missiles:
        missile.remaining_frames -= 1
        if missile.remaining_frames > 0:
            remaining.append(missile)
            continue
        target = enemy.rooms.get(missile.target_room)
        if target is None or target.hp <= 0:
            target = _first_alive_room(enemy)
        dodge = mechanics.missile_dodge_chance(enemy)
        if rng.randrange(10000) < dodge:
            events.append(
                Event(
                    frame=frame,
                    type="missile_dodged",
                    side=ship.side,
                    room=missile.source_room,
                    target=target.instance_id if target else None,
                    data={
                        "missile_sprite_id": missile.sprite_id,
                        "missile_sprite_source": missile.sprite_source,
                        "missile_sprite_x": missile.sprite_x,
                        "missile_sprite_y": missile.sprite_y,
                        "missile_sprite_width": missile.sprite_width,
                        "missile_sprite_height": missile.sprite_height,
                    },
                )
            )
            continue
        if target is None:
            amount = max(
                0,
                missile.packet.system
                + missile.packet.hull
                + missile.packet.shield,
            )
            applied = min(amount, enemy.hull)
            enemy.hull -= applied
            enemy.hull_damage_taken += amount
            events.append(
                Event(
                    frame=frame,
                    type="missile_hit",
                    side=ship.side,
                    room=missile.source_room,
                    data={"hull": applied},
                )
            )
            events.append(
                Event(
                    frame=frame,
                    type="damage",
                    side=ship.side,
                    room=missile.source_room,
                    data={"hull": amount, "hull_hp": enemy.hull},
                )
            )
            continue
        result = apply_damage(
            enemy, target, missile.packet, mechanics, bypass_shields=True
        )
        events.append(
            Event(
                frame=frame,
                type="missile_hit",
                side=ship.side,
                room=missile.source_room,
                target=target.instance_id,
            )
        )
        events.append(
            Event(
                frame=frame,
                type="damage",
                side=ship.side,
                room=missile.source_room,
                target=target.instance_id,
                data={
                    "system": result.room_damage,
                    "hull": result.hull_damage,
                    "shield": result.shield_damage,
                    "character": result.character_damage,
                    "room_hp": target.hp,
                    "hull_hp": enemy.hull,
                    "shield_hp": enemy.shield,
                },
            )
        )
    ship.missiles = remaining
    return events


class BattleEngine:
    def __init__(
        self,
        scenario: Scenario,
        data: DataStore,
        mechanics: Mechanics | None = None,
    ) -> None:
        self.scenario = scenario
        self.data = data
        self.mechanics = mechanics or ProvisionalMechanics()

    def run(self) -> BattleResult:
        attacker = build_ship_with_crew(
            self.scenario.attacker, self.data, "attacker"
        )
        defender = build_ship_with_crew(
            self.scenario.defender, self.data, "defender"
        )
        rng = random.Random(self.scenario.seed)
        ai_reported: set[tuple[str, int]] = set()
        allocate_power(attacker)
        allocate_power(defender)
        events: list[Event] = []
        frame = 0
        for frame in range(1, self.scenario.max_frames + 1):
            events.extend(
                process_ship_ai(
                    attacker, defender, frame, self.data, rng, ai_reported
                )
            )
            events.extend(
                process_ship_ai(
                    defender, attacker, frame, self.data, rng, ai_reported
                )
            )
            events.extend(process_boarder_ai(attacker, frame, self.data, rng, ai_reported))
            events.extend(process_boarder_ai(defender, frame, self.data, rng, ai_reported))
            allocate_power(attacker)
            allocate_power(defender)
            events.extend(self._tick_weapons(attacker, defender, frame, rng))
            events.extend(self._tick_weapons(defender, attacker, frame, rng))
            tick_evasion(attacker, frame)
            tick_evasion(defender, frame)
            events.extend(
                tick_missiles(attacker, defender, self.mechanics, frame, rng)
            )
            events.extend(
                tick_missiles(defender, attacker, self.mechanics, frame, rng)
            )
            events.extend(
                tick_crafts(attacker, defender, self.data, self.mechanics, frame, rng)
            )
            events.extend(
                tick_crafts(defender, attacker, self.data, self.mechanics, frame, rng)
            )
            events.extend(tick_teleport(attacker, defender, self.mechanics, frame))
            events.extend(tick_teleport(defender, attacker, self.mechanics, frame))
            events.extend(tick_crew(attacker, self.mechanics, frame))
            events.extend(tick_crew(defender, self.mechanics, frame))
            events.extend(tick_medical(attacker, frame))
            events.extend(tick_medical(defender, frame))
            events.extend(tick_crew_combat(attacker, frame, self.mechanics))
            events.extend(tick_crew_combat(defender, frame, self.mechanics))
            if attacker.hull <= 0 or defender.hull <= 0:
                break

        if attacker.hull <= 0 and defender.hull <= 0:
            outcome = "draw"
        elif defender.hull <= 0:
            outcome = "attacker_won"
        elif attacker.hull <= 0:
            outcome = "defender_won"
        else:
            outcome = "draw"
        return BattleResult(
            outcome=outcome,
            frames=frame,
            attacker=attacker,
            defender=defender,
            events=events,
            seed=self.scenario.seed,
            data_manifest_hash=self.data.manifest_hash,
        )

    def _fire_room(
        self,
        ship: Ship,
        enemy: Ship,
        room: Room,
        frame: int,
    ) -> list[Event]:
        events: list[Event] = []
        if room.design.room_type == "Shield":
            recharge_shield(ship, self.mechanics)
            events.append(
                Event(
                    frame=frame,
                    type="shield_recharge",
                    side=ship.side,
                    room=room.instance_id,
                    data={"shield": ship.shield},
                )
            )
            return events
        if room.design.room_type == "Missile":
            if room.ammo_design_id <= 0:
                return events
            try:
                missile = self.data.missile(room.ammo_design_id)
            except DataError:
                return events
            in_flight = launch_missile(ship, enemy, room, missile)
            events.append(
                Event(
                    frame=frame,
                    type="missile_launch",
                    side=ship.side,
                    room=room.instance_id,
                    target=in_flight.target_room,
                    data={
                        "flight": in_flight.remaining_frames,
                        "missile_sprite_id": missile.sprite_id,
                        "missile_sprite_source": missile.sprite_source,
                        "missile_sprite_x": missile.sprite_x,
                        "missile_sprite_y": missile.sprite_y,
                        "missile_sprite_width": missile.sprite_width,
                        "missile_sprite_height": missile.sprite_height,
                    },
                )
            )
            return events
        has_damage = any(
            (
                room.design.system_damage,
                room.design.hull_damage,
                room.design.shield_damage,
                room.design.character_damage,
                room.design.direct_system_damage,
            )
        )
        if not has_damage:
            return events
        target = _select_target(room, enemy)
        packet = DamagePacket(
            system=room.design.system_damage,
            hull=room.design.hull_damage,
            shield=room.design.shield_damage,
            character=room.design.character_damage,
            direct_system=room.design.direct_system_damage,
        )
        room.shots_fired += 1
        if target is None:
            amount = max(0, packet.system + packet.hull)
            applied = min(amount, enemy.hull)
            enemy.hull -= applied
            enemy.hull_damage_taken += amount
            events.append(
                Event(
                    frame=frame,
                    type="weapon_fire",
                    side=ship.side,
                    room=room.instance_id,
                    data={"hull": applied},
                )
            )
            events.append(
                Event(
                    frame=frame,
                    type="damage",
                    side=ship.side,
                    room=room.instance_id,
                    data={"hull": amount, "hull_hp": enemy.hull},
                )
            )
            return events
        result = apply_damage(enemy, target, packet, self.mechanics)
        events.append(
            Event(
                frame=frame,
                type="weapon_fire",
                side=ship.side,
                room=room.instance_id,
                target=target.instance_id,
            )
        )
        events.append(
            Event(
                frame=frame,
                type="damage",
                side=ship.side,
                room=room.instance_id,
                target=target.instance_id,
                data={
                    "system": result.room_damage,
                    "hull": result.hull_damage,
                    "shield": result.shield_damage,
                    "character": result.character_damage,
                    "room_hp": target.hp,
                    "hull_hp": enemy.hull,
                    "shield_hp": enemy.shield,
                },
            )
        )
        return events

    def _volley_params(self, room: Room) -> tuple[int, int]:
        if room.design.room_type == "Missile":
            if room.ammo_design_id <= 0:
                return (1, 0)
            try:
                missile = self.data.missile(room.ammo_design_id)
            except DataError:
                return (1, 0)
            return (missile.volley, missile.volley_delay_frames)
        return (room.design.volley, room.design.volley_delay_frames)

    def _tick_weapons(
        self,
        ship: Ship,
        enemy: Ship,
        frame: int,
        rng: random.Random,
    ) -> list[Event]:
        events: list[Event] = []
        for room in list(ship.rooms.values()):
            if room.hp <= 0 or room.design.reload_frames <= 0:
                continue
            # Carriers and anti-craft rooms reload in crafts.tick_crafts.
            if room.design.room_type in ("Carrier", "AntiCraft", "Teleport"):
                continue
            if room.design.power_use > 0 and room.assigned_power <= 0:
                continue
            if room.volley_remaining > 0:
                room.volley_delay_remaining -= 1
                if room.volley_delay_remaining <= 0:
                    events.extend(self._fire_room(ship, enemy, room, frame))
                    room.volley_remaining -= 1
                    room.volley_delay_remaining = room.volley_interval
                continue
            crew = [
                member
                for member in ship.crew
                if member.room_instance_id == room.instance_id
            ]
            if not tick_weapon(room, self.mechanics, crew):
                continue
            events.extend(self._fire_room(ship, enemy, room, frame))
            volley, delay = self._volley_params(room)
            if volley > 1:
                room.volley_remaining = volley - 1
                room.volley_interval = delay
                room.volley_delay_remaining = delay
        return events
