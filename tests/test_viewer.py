import tempfile
import unittest
from pathlib import Path

from pss_sim.builder import build_ship
from pss_sim.data import DataStore
from pss_sim.model import BattleResult, Event, ShipSpec
from pss_sim.viewer import write_viewer

FIXTURES = Path(__file__).parent / "fixtures"
STORE = DataStore(FIXTURES)
ATTACKER = build_ship(
    ShipSpec(
        builder_url="https://pixyship.com/builder?ship=2&rooms=3,4,6-3,2,5"
    ),
    STORE,
    "attacker",
)
DEFENDER = build_ship(
    ShipSpec(
        builder_url="https://pixyship.com/builder?ship=2&rooms=3,4,8-3,2,5"
    ),
    STORE,
    "defender",
)
RESULT = BattleResult(
    outcome="attacker_won",
    frames=80,
    attacker=ATTACKER,
    defender=DEFENDER,
    events=[
        Event(
            frame=10,
            type="weapon_fire",
            side="attacker",
            room="attacker-0",
            target="defender-0",
        )
    ],
    seed=7,
)


class ViewerTest(unittest.TestCase):
    def test_writes_html_with_embedded_report_and_timeline(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write_viewer(RESULT, Path(tmp))
            text = path.read_text(encoding="utf-8")
            self.assertIn("PSS Battle Visualizer", text)
            self.assertIn("attacker_won", text)
            self.assertIn("TIMELINE", text)
            self.assertIn('id="beams"', text)
            self.assertIn('id="inspector"', text)
            self.assertIn("evasion_initial", text)
            self.assertIn("missile_sprite_source", text)
            self.assertIn("missile_dodged", text)
            self.assertIn("visualizer.html", str(path))

    def test_zoom_controls_transform_both_ship_stages(self):
        with tempfile.TemporaryDirectory() as tmp:
            text = write_viewer(RESULT, Path(tmp)).read_text(encoding="utf-8")
            for control in ('id="zoom-in"', 'id="zoom-out"', 'id="zoom-reset"'):
                self.assertIn(control, text)
            self.assertIn('id="stage-a"', text)
            self.assertIn('id="stage-b"', text)
            self.assertIn("transform-origin:center", text)
            self.assertIn("scale(${zoom})", text)
            self.assertIn('class="viewport"', text)

    def test_shield_aura_animates_and_flashes_on_shield_damage(self):
        with tempfile.TemporaryDirectory() as tmp:
            text = write_viewer(RESULT, Path(tmp)).read_text(encoding="utf-8")
            self.assertIn('class="shield-aura"', text)
            self.assertIn("@keyframes shield-pulse", text)
            self.assertIn("@keyframes shield-flash", text)
            self.assertIn("shieldFlash[other(e.side)] = frame + 10", text)
            self.assertIn('classList.toggle("flash"', text)
            self.assertIn('animationName !== "shield-flash"', text)
            self.assertIn('shieldFlash[e.currentTarget.id === "aura-a" ? "attacker" : "defender"] = -1', text)

    def test_crew_ability_events_mark_ready_used_and_render_pulse(self):
        with tempfile.TemporaryDirectory() as tmp:
            text = write_viewer(RESULT, Path(tmp)).read_text(encoding="utf-8")
            self.assertIn('e.type === "crew_ability"', text)
            self.assertIn("c.abilityUsed = true", text)
            self.assertIn("c.abilityPulse = frame", text)
            self.assertIn('class="ability-ready"', text)
            self.assertIn('class="ability-used"', text)
            self.assertIn("c.abilityPulse >= 0", text)

    def test_craft_events_create_orbit_sprites_and_destruction(self):
        result = BattleResult(
            outcome=RESULT.outcome,
            frames=RESULT.frames,
            attacker=ATTACKER,
            defender=DEFENDER,
            events=[
                Event(
                    frame=10,
                    type="craft_launch",
                    side="attacker",
                    room="attacker-0",
                    target="attacker-0-craft0",
                    data={
                        "craft": "attacker-0-craft0",
                        "design": 1,
                        "name": "Interceptor Lv1",
                        "sprite_id": 32599,
                        "sprite_url": "https://pixelstarships.s3.amazonaws.com/10431.png",
                        "hp": 300,
                        "max_hp": 300,
                        "attack_distance": 100,
                        "attack_range": 500,
                    },
                ),
                Event(
                    frame=12,
                    type="craft_destroyed",
                    side="attacker",
                    room="attacker-0",
                    target="attacker-0-craft0",
                    data={"craft": "attacker-0-craft0"},
                ),
            ],
            seed=RESULT.seed,
        )
        with tempfile.TemporaryDirectory() as tmp:
            text = write_viewer(result, Path(tmp)).read_text(encoding="utf-8")
            self.assertIn("craft_launch", text)
            self.assertIn("enemy.crafts", text)
            self.assertIn("sprite_url", text)
            self.assertIn("craft_destroyed", text)
            self.assertIn("https://pixelstarships.s3.amazonaws.com/10431.png", text)

    def test_projectile_sprites_render_images_with_line_fallback(self):
        projectile = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAAB"
        missile = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAAC"
        result = BattleResult(
            outcome=RESULT.outcome,
            frames=RESULT.frames,
            attacker=ATTACKER,
            defender=DEFENDER,
            events=[
                Event(
                    frame=10,
                    type="weapon_fire",
                    side="attacker",
                    room="attacker-0",
                    target="defender-0",
                    data={"projectile_sprite": projectile},
                ),
                Event(
                    frame=12,
                    type="missile_launch",
                    side="defender",
                    room="defender-0",
                    target="attacker-0",
                    data={"missile_sprite": missile},
                ),
            ],
            seed=RESULT.seed,
        )
        with tempfile.TemporaryDirectory() as tmp:
            text = write_viewer(result, Path(tmp)).read_text(encoding="utf-8")
            self.assertIn(projectile, text)
            self.assertIn(missile, text)
            self.assertIn("eventSprite(data)", text)
            self.assertIn("data.projectile_sprite", text)
            self.assertIn("data.missile_sprite", text)
            self.assertIn("data.projectile_sprite_id || data.missile_sprite_id", text)
            self.assertIn("https://pixyship.com/sprites/${id}.png", text)
            self.assertIn('<image href="${esc(sprite)}"', text)
            self.assertIn('stroke="#fff4f7"', text)
            self.assertIn('stroke-dasharray="6 5"', text)


if __name__ == "__main__":
    unittest.main()
