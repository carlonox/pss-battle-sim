"""Standalone HTML battle visualizer."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from .model import BattleResult

TEMPLATE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>PSS Battle Visualizer</title>
<style>
:root { color-scheme: dark; --bg:#0b1020; --panel:#141a2e; --line:#2a3550; --fg:#dbe4ff; --muted:#8c9ab8; --ok:#6ee7a8; --bad:#ff7a90; --warn:#ffd166; --shield:#5aa9e6; --shield-glow:rgba(90,169,230,.35); }
* { box-sizing: border-box; }
body { margin:0; background:var(--bg); color:var(--fg); font:14px/1.4 system-ui,Segoe UI,Roboto,sans-serif; }
header { padding:14px 18px; border-bottom:1px solid var(--line); display:flex; gap:14px; align-items:center; flex-wrap:wrap; background:var(--panel); position:sticky; top:0; z-index:2; }
h1 { font-size:16px; margin:0 12px 0 0; letter-spacing:.04em; }
button { background:#243154; color:var(--fg); border:1px solid #3b4d7a; border-radius:6px; padding:6px 12px; cursor:pointer; }
button:hover { background:#2e3d68; }
input[type=range] { width:min(46vw,560px); accent-color:#7aa2ff; }
main { padding:16px; display:grid; gap:16px; }
.ships { position:relative; display:flex; gap:0; align-items:stretch; background:#080c17; border:1px solid var(--line); border-radius:10px; overflow:hidden; }
.ship { flex:1; min-width:0; background:transparent; border:0; padding:12px 0 0; overflow:hidden; }
.viewport { overflow:hidden; }
.stage { position:relative; transform-origin:center; transition:transform .15s ease; }
.shield-aura { position:absolute; inset:7% 2%; border:2px solid currentColor; border-radius:50%; color:var(--shield); pointer-events:none; opacity:0; z-index:1; background:radial-gradient(ellipse at center, transparent 48%, rgba(90,169,230,.08) 62%, rgba(90,169,230,.22) 78%, transparent 82%); box-shadow:inset 0 0 26px var(--shield-glow), 0 0 24px var(--shield-glow), 0 0 42px rgba(90,169,230,.16); transition:opacity .25s; }
.shield-aura.on { opacity:.85; animation:shield-pulse 2.2s ease-in-out infinite; }
.shield-aura.flash { animation:shield-flash .45s ease-out; }
@keyframes shield-pulse { 0%,100% { opacity:.55; filter:brightness(.95); } 50% { opacity:1; filter:brightness(1.25); } }
@keyframes shield-flash { 0% { opacity:1; filter:brightness(2.2); } 100% { opacity:.5; filter:brightness(1); } }
.ship h2, .bars { padding-left:12px; padding-right:12px; }
.ship svg { border-radius:0; }
#beams { position:absolute; inset:0; width:100%; height:100%; pointer-events:none; z-index:4; background:transparent; }
.room-hit { cursor:pointer; }
.crew-hit { cursor:pointer; }
.ability-ready { color:var(--ok); font-weight:700; }
.ability-used { color:var(--muted); }
.inspector { background:var(--panel); border:1px solid var(--line); border-radius:10px; padding:10px 12px; color:var(--muted); min-height:54px; }
.inspector strong { color:var(--fg); }
.inspector .ai { color:var(--fg); font:12px/1.55 ui-monospace,Consolas,monospace; }
.ship h2 { font-size:14px; margin:0 0 8px; }
.bars { display:grid; gap:6px; margin-bottom:10px; }
.bar { height:10px; background:#0a0f1d; border:1px solid var(--line); border-radius:99px; overflow:hidden; }
.bar > i { display:block; height:100%; width:0; background:var(--ok); transition:width .15s linear; }
.small { color:var(--muted); font-size:12px; }
svg { width:100%; height:auto; display:block; background:transparent; }
.log { background:var(--panel); border:1px solid var(--line); border-radius:10px; padding:10px; max-height:220px; overflow:auto; font:12px/1.45 ui-monospace,Consolas,monospace; white-space:pre-wrap; }
.outcome { font-weight:700; color:var(--warn); }
</style>
</head>
<body>
<header>
  <h1>PSS Battle Visualizer</h1>
  <span class="outcome" id="outcome"></span>
  <button id="play">Play</button>
  <select id="speed" title="Playback speed">
    <option value="0.5">0.5×</option>
    <option value="1" selected>1×</option>
    <option value="2">2×</option>
    <option value="4">4×</option>
    <option value="8">8×</option>
  </select>
  <span class="small">Zoom</span>
  <button id="zoom-out" title="Zoom out" aria-label="Zoom out">−</button>
  <button id="zoom-reset" title="Reset ship zoom">Reset</button>
  <button id="zoom-in" title="Zoom in" aria-label="Zoom in">+</button>
  <span class="small" id="zoom-level">100%</span>
  <input id="slider" type="range" min="0" max="1" value="0">
  <span class="small" id="frame"></span>
</header>
<main>
  <div class="ships" id="ships">
    <section class="ship"><h2>Attacker</h2><div class="bars" id="bars-a"></div><div class="viewport"><div class="stage" id="stage-a"><div class="shield-aura" id="aura-a" aria-hidden="true"></div><div id="ship-a"></div></div></div></section>
    <section class="ship"><h2>Defender</h2><div class="bars" id="bars-b"></div><div class="viewport"><div class="stage" id="stage-b"><div class="shield-aura" id="aura-b" aria-hidden="true"></div><div id="ship-b"></div></div></div></section>
    <svg id="beams" aria-hidden="true"></svg>
  </div>
  <div class="inspector" id="inspector">Click a room or crew member to inspect its AI configuration.</div>
  <div class="log" id="log"></div>
</main>
<script>
const DATA = __DATA__;
const REPORT = DATA.report;
const TIMELINE = DATA.timeline;
const COLORS = {Laser:"#e05a6a",Cannon:"#e05a6a",Missile:"#f08a4b",Shield:"#5aa9e6",Reactor:"#ffd166",Command:"#b48cff",Bridge:"#b48cff",Bedroom:"#6ee7a8",Storage:"#8c9ab8",Mineral:"#8c9ab8",Gas:"#8c9ab8",Armor:"#4a5678",Wall:"#4a5678",Lift:"#4f7dc9",Vent:"#2f3b5c",AntiCraft:"#5aa9e6",Medical:"#6ee7a8",Android:"#b48cff"};
const CELL = 18;
const PAD = 80;
let state, frame = 0, index = 0, playing = false, lastTs = 0, acc = 0, speed = 1;
const effects = [];
let shieldFlash = { attacker: -1, defender: -1 };

function initialShip(ship, crew) {
  const rooms = {};
  for (const r of ship.rooms) {
    rooms[r.instance_id] = {...r, hp: r.hp_initial || r.hp_max, power: r.power_initial || 0, ammo: r.ammo_initial || 0, ammo_name: r.ammo_initial ? r.ammo_name : "", reload: r.reload_frames || 0};
  }
  return { ...ship, hull: ship.hull_max, shield: ship.shield_max,
    evasion: ship.evasion_initial ?? ship.evasion_max,
    evasion_max: ship.evasion_max_initial ?? ship.evasion_max,
    rooms,
    crew: crew.map(c => ({...c, hp: c.hp_max, room: c.initial_room_instance_id || c.room_instance_id, dead: false, reload: c.reload_frames || 0, side: c.side || ship.side, abilityUsed: false, abilityPulse: -1})),
    crafts: [] };
}
function reset() {
  const allCrew = [];
  for (const side of ["attacker", "defender"]) {
    for (const c of (REPORT[side].crew || [])) allCrew.push({...c, side: c.side || side});
  }
  const crewFor = side => allCrew.filter(c => c.side === side);
  state = { attacker: initialShip(REPORT.attacker, crewFor("attacker")), defender: initialShip(REPORT.defender, crewFor("defender")) };
  effects.length = 0; frame = 0; index = 0;
  shieldFlash = { attacker: -1, defender: -1 };
}
function other(side) { return side === "attacker" ? "defender" : "attacker"; }
function roomOf(ship, id) { return id ? ship.rooms[id] : null; }
function effect(side, from, to, kind, sprite, duration = 12) {
  effects.push({side, from, to, kind, sprite: sprite || "", duration, until: frame + duration});
  if (effects.length > 40) effects.shift();
}
function eventSprite(data) {
  if (data.projectile_sprite) return data.projectile_sprite;
  if (data.missile_sprite) return data.missile_sprite;
  if (data.projectile_sprite_url) return data.projectile_sprite_url;
  if (data.missile_sprite_url) return data.missile_sprite_url;
  const source = data.missile_sprite_source || data.projectile_sprite_source;
  if (source) {
    return {
      url: `https://pixyship.com/sprites/${source}.png`,
      x: data.missile_sprite_x || data.projectile_sprite_x || 0,
      y: data.missile_sprite_y || data.projectile_sprite_y || 0,
      w: data.missile_sprite_width || data.projectile_sprite_width || 0,
      h: data.missile_sprite_height || data.projectile_sprite_height || 0,
    };
  }
  const id = data.projectile_sprite_id || data.missile_sprite_id;
  return id ? `https://pixyship.com/sprites/${id}.png` : "";
}
function applyEvent(e) {
  const ship = state[e.side];
  const enemy = state[other(e.side)];
  if (!ship || !enemy) return;
  if (e.type === "damage") {
    const room = roomOf(enemy, e.target);
    if (room) {
      if (typeof e.data.room_hp === "number") room.hp = e.data.room_hp;
      if (room.hp <= 0) room.power = 0;
      if (typeof e.data.character === "number" && room) {
        for (const c of enemy.crew) if (c.room === room.instance_id) { c.hp = Math.max(0, c.hp - e.data.character); c.dead = c.hp <= 0; }
      }
    }
    if (typeof e.data.hull_hp === "number") enemy.hull = e.data.hull_hp;
    if (typeof e.data.shield_hp === "number") {
      enemy.shield = e.data.shield_hp;
      shieldFlash[other(e.side)] = frame + 10;
    }
  } else if (e.type === "power_change") {
    const room = roomOf(ship, e.room); if (room) room.power = e.data.power;
  } else if (e.type === "ammo_change") {
    const room = roomOf(ship, e.room); if (room) { room.ammo = e.data.ammo; room.ammo_name = e.data.ammo_name || ""; }
  } else if (e.type === "crew_move") {
    const c = ship.crew.find(x => x.instance_id === e.data.crew); if (c) c.room = e.room;
  } else if (e.type === "crew_repair") {
    const room = roomOf(ship, e.room); if (room && typeof e.data.hp === "number") room.hp = e.data.hp;
  } else if (e.type === "crew_teleport") {
    const boarded = ship.crew.find(c => c.instance_id === e.data.crew);
    if (boarded) {
      ship.crew = ship.crew.filter(c => c.instance_id !== boarded.instance_id);
      boarded.room = e.target;
      boarded.on_enemy_ship = true;
      enemy.crew.push(boarded);
      effect(e.side, e.room, e.target, "crew_teleport");
    }
  } else if (e.type === "crew_room_attack") {
    const room = roomOf(enemy, e.room) || roomOf(ship, e.room);
    if (room) {
      room.hp = e.data.room_hp;
      room.hitFlash = frame;
    }
  } else if (e.type === "crew_attack") {
    const allCrew = [...ship.crew, ...enemy.crew];
    const attacker = allCrew.find(c => c.instance_id === e.data.crew);
    const target = allCrew.find(c => c.instance_id === e.data.target);
    if (attacker) attacker.hp = attacker.hp;
    if (target) { target.hp = e.data.hp; target.dead = target.hp <= 0; }
  } else if (e.type === "crew_heal") {
    const healed = ship.crew.find(x => x.instance_id === e.data.crew);
    if (healed) { healed.hp = e.data.hp; healed.dead = healed.hp <= 0; }
  } else if (e.type === "crew_ability" || e.type === "ability_unsupported") {
    const allCrew = [...ship.crew, ...enemy.crew];
    const c = allCrew.find(x => x.instance_id === e.data.crew);
    if (c) {
      c.abilityUsed = true;
      if (e.type === "crew_ability") c.abilityPulse = frame;
    }
  } else if (e.type === "shield_recharge") {
    ship.shield = e.data.shield;
    const shieldRoom = roomOf(ship, e.room);
    if (shieldRoom) shieldRoom.reload = shieldRoom.reload_frames || 0;
  } else if (e.type === "weapon_fire" || e.type === "missile_launch") {
    const shotRoom = roomOf(ship, e.room);
    if (shotRoom) shotRoom.reload = shotRoom.reload_frames || 0;
    const data = e.data || {};
    effect(
      e.side, e.room, e.target, e.type, eventSprite(data),
      e.type === "missile_launch" ? Math.max(1, Number(data.flight) || 12) : 12
    );
  } else if (e.type === "missile_hit" || e.type === "missile_dodged") {
    effect(e.side, e.room, e.target, e.type, eventSprite(e.data || {}));
  } else if (e.type === "craft_launch") {
    const d = e.data || {};
    ship.crafts = ship.crafts || [];
    ship.crafts.push({instance_id: d.craft, design: d.design, name: d.name || "craft", sprite_id: d.sprite_id || 0, sprite_url: d.sprite_url || "", hp: d.hp || 0, max_hp: d.max_hp || d.hp || 0, attack_distance: d.attack_distance || 0, attack_range: d.attack_range || 0, carrier_room: e.room, hangar: d.hangar || e.room, start_distance: d.distance || 1400, speed: d.speed || 5, launch_frame: frame, orbit_phase: (((e.side === "attacker") ? Math.PI : 0) + ship.crafts.length * 0.35) % (Math.PI * 2), lastShot: -1, lastHit: -1, hitTarget: null, target: null});
  } else if (e.type === "craft_attack") {
    const craft = (ship.crafts || []).find(c => c.instance_id === e.data.craft);
    if (craft) { craft.lastShot = frame; craft.target = e.target; craft.projectile_sprite_url = eventSprite(e.data || {}); }
  } else if (e.type === "craft_hit") {
    const target = roomOf(enemy, e.target);
    if (target) {
      if (typeof e.data.room_hp === "number") target.hp = e.data.room_hp;
    }
    if (typeof e.data.hull_hp === "number") enemy.hull = e.data.hull_hp;
    if (typeof e.data.shield_hp === "number") enemy.shield = e.data.shield_hp;
    const hitCraft = (ship.crafts || []).find(c => c.instance_id === e.data.craft);
    if (hitCraft) { hitCraft.lastHit = frame; hitCraft.hitTarget = e.target; }
  } else if (e.type === "aa_fire") {
    const craft = (enemy.crafts || []).find(c => c.instance_id === e.target);
    if (craft) {
      craft.hp = e.data.hp;
      craft.lastAA = frame;
      craft.aaRoom = e.room;
      craft.aaSprite = eventSprite(e.data || {});
    }
  } else if (e.type === "craft_destroyed") {
    ship.crafts = (ship.crafts || []).filter(c => c.instance_id !== e.target);
  }
}
function seek(target) {
  reset();
  for (const e of TIMELINE) {
    if (e.frame > target) break;
    frame = e.frame; applyEvent(e); index++;
  }
  frame = target;
  document.getElementById("slider").value = String(target);
  document.getElementById("frame").textContent = `frame ${target} / ${REPORT.frames}`;
  render();
}
function bar(label, value, max, color) {
  const pct = max > 0 ? Math.max(0, Math.min(100, 100 * value / max)) : 0;
  return `<div class="small">${label}: ${(value/100).toFixed(2)} / ${(max/100).toFixed(2)}</div><div class="bar"><i style="width:${pct}%;background:${color}"></i></div>`;
}
function shipSvg(side) {
  const s = state[side];
  const enemy = state[other(side)];
  const mirror = side === "defender";
  const cols = s.columns, rows = s.rows, cell = CELL;
  const w = cols * cell, h = rows * cell;
  let out = `<svg viewBox="${-PAD} ${-PAD} ${w + PAD*2} ${h + PAD*2}" role="img" aria-label="${side} ship">`;
  for (let y = 0; y < rows; y++) for (let x = 0; x < cols; x++) {
    if (s.mask[y * cols + x] === "1") {
      const mx = mirror ? cols - 1 - x : x;
      out += `<rect x="${mx*cell}" y="${y*cell}" width="${cell}" height="${cell}" fill="#0f1626" stroke="#1b2540" stroke-width="0.5"/>`;
      const edge = "#3d527a";
      if (y === 0 || s.mask[(y-1) * cols + x] !== "1") {
        out += `<line x1="${mx*cell}" y1="${y*cell}" x2="${(mx+1)*cell}" y2="${y*cell}" stroke="${edge}" stroke-width="1.2"/>`;
      }
      if (y === rows-1 || s.mask[(y+1) * cols + x] !== "1") {
        out += `<line x1="${mx*cell}" y1="${(y+1)*cell}" x2="${(mx+1)*cell}" y2="${(y+1)*cell}" stroke="${edge}" stroke-width="1.2"/>`;
      }
      const leftMaskX = mirror ? x + 1 : x - 1;
      if (leftMaskX < 0 || leftMaskX >= cols || s.mask[y * cols + leftMaskX] !== "1") {
        out += `<line x1="${mx*cell}" y1="${y*cell}" x2="${mx*cell}" y2="${(y+1)*cell}" stroke="${edge}" stroke-width="1.2"/>`;
      }
      const rightMaskX = mirror ? x - 1 : x + 1;
      if (rightMaskX < 0 || rightMaskX >= cols || s.mask[y * cols + rightMaskX] !== "1") {
        out += `<line x1="${(mx+1)*cell}" y1="${y*cell}" x2="${(mx+1)*cell}" y2="${(y+1)*cell}" stroke="${edge}" stroke-width="1.2"/>`;
      }
    }
  }
  for (const r of Object.values(s.rooms)) {
    const x = (mirror ? cols - (r.x + r.width) : r.x) * cell;
    const y = r.y * cell;
    const destroyed = r.hp <= 0;
    const color = destroyed ? "#2b2f3d" : (COLORS[r.type] || "#6b7894");
    out += `<g class="room-hit" data-side="${side}" data-room="${esc(r.instance_id)}">`;
    out += `<title>${esc(r.short_name || r.type)}: click to inspect AI</title>`;
    const isWall = r.type === "Wall";
    out += `<rect x="${x+2}" y="${y+2}" width="${r.width*cell-4}" height="${r.height*cell-4}" rx="${isWall ? 0 : 4}" fill="${isWall ? "#182238" : color}" fill-opacity="${destroyed ? .25 : (isWall ? 1 : .78)}" stroke="${isWall ? "none" : (destroyed ? "#ff7a90" : "#eef3ff")}" stroke-width="1" stroke-opacity=".65"/>`;
    const roomSprite = r.sprite && r.sprite.url ? r.sprite : null;
    if ((r.type === "Lift" || isWall) && roomSprite) {
      out += spriteMarkup(roomSprite, x, y, r.width*cell, r.height*cell);
    } else if (r.type === "Lift") {
      const cx = x + r.width * cell / 2;
      out += `<line x1="${cx}" y1="${y+4}" x2="${cx}" y2="${y+r.height*cell-4}" stroke="#dbe4ff" stroke-width="2"/>`;
      out += `<path d="M${cx-3} ${y+7} L${cx} ${y+4} L${cx+3} ${y+7}" fill="none" stroke="#dbe4ff" stroke-width="1.4"/>`;
      out += `<path d="M${cx-3} ${y+r.height*cell-7} L${cx} ${y+r.height*cell-4} L${cx+3} ${y+r.height*cell-7}" fill="none" stroke="#dbe4ff" stroke-width="1.4"/>`;
    } else if (r.type !== "Wall") {
      out += `<text x="${x+r.width*cell/2}" y="${y+cell*.95}" text-anchor="middle" font-size="9" fill="#07101f" font-weight="700">${esc(r.short_name || r.type)}</text>`;
      if (r.hp_max > 0) {
        const hp = Math.max(0, Math.min(1, r.hp / r.hp_max));
        out += `<rect x="${x+4}" y="${y+r.height*cell-6}" width="${(r.width*cell-8)*hp}" height="3" fill="${destroyed ? "#ff7a90" : "#6ee7a8"}"/>`;
      }
      if (r.power_use > 0 || r.power_gen > 0) {
        const powerLabel = r.power_gen > 0
          ? `G${Math.floor(r.power_gen * (r.hp_max ? Math.max(0, Math.min(1, r.hp / r.hp_max)) : 0))}`
          : `P${r.power}`;
        out += `<text x="${x+4}" y="${y+r.height*cell-8}" font-size="8" fill="#0b1020">${powerLabel}</text>`;
      }
      if (r.power_use > 0 && r.power <= 0 && r.hp > 0) {
        out += `<rect x="${x+r.width*cell-21}" y="${y+2}" width="18" height="8" rx="2" fill="#3a1420" stroke="#ff5c7a"/>`;
        out += `<text x="${x+r.width*cell-12}" y="${y+7.5}" text-anchor="middle" font-size="5.5" fill="#ff9db1" font-weight="700">OFF</text>`;
      }
    }
    if (r.hitFlash && frame - r.hitFlash < 12) {
      out += `<rect x="${x+2}" y="${y+2}" width="${r.width*cell-4}" height="${r.height*cell-4}" rx="4" fill="#ffd166" fill-opacity="${0.22*(1-(frame-r.hitFlash)/12)}"/>`;
    }
    if (r.reload_frames > 0) {
      const ready = 1 - Math.max(0, Math.min(1, (r.reload || 0) / r.reload_frames));
      out += `<rect x="${x+4}" y="${y+r.height*cell-3}" width="24" height="2" fill="#2b2f3d"/>`;
      out += `<rect x="${x+4}" y="${y+r.height*cell-3}" width="${24*ready}" height="2" fill="#7aa2ff"/>`;
    }
    if (destroyed) out += `<text x="${x+r.width*cell/2}" y="${y+r.height*cell/2+4}" text-anchor="middle" font-size="14" fill="#ff7a90" font-weight="700">X</text>`;
    out += "</g>";
  }
  const offsets = {};
  const nameTotals = {};
  for (const c of s.crew) {
    const base = (c.name || "?").slice(0, 2);
    nameTotals[base] = (nameTotals[base] || 0) + 1;
  }
  const nameSeen = {};
  for (const c of s.crew) {
    const r = s.rooms[c.room]; if (!r) continue;
    const k = offsets[c.room] = (offsets[c.room] || 0) + 1;
    const x = (mirror ? cols - (r.x + r.width) : r.x) * cell + r.width*cell - 8 - ((k - 1) % 2) * 10;
    const y = r.y * cell + 8 + Math.floor((k - 1) / 2) * 10;
    const base = (c.name || "?").slice(0, 2);
    const label = nameTotals[base] > 1 ? base + (++nameSeen[base]) : base;
    out += `<g class="crew-hit" data-side="${side}" data-crew="${esc(c.instance_id)}">`;
    const abilityState = c.ability_type ? (c.abilityUsed ? "used" : "ready") : "";
    out += `<title>${esc(c.name)}${abilityState ? `: ability ${abilityState}` : ""}; click for stats and crew AI</title>`;
    const hpRatio = c.hp_max > 0 ? Math.max(0, Math.min(1, c.hp / c.hp_max)) : 0;
    const sideColor = c.side === "attacker" ? "#ff5c7a" : "#5aa9e6";
    if (c.dead) {
      out += `<circle cx="${x}" cy="${y}" r="5" fill="#dbe4ff" stroke="#0b1020"/>`;
      out += `<circle cx="${x-2}" cy="${y-1}" r="1.2" fill="#0b1020"/>`;
      out += `<circle cx="${x+2}" cy="${y-1}" r="1.2" fill="#0b1020"/>`;
      out += `<rect x="${x-2}" y="${y+2}" width="4" height="2" fill="#0b1020"/>`;
      out += `<circle cx="${x}" cy="${y}" r="6" fill="none" stroke="${sideColor}"/>`;
    } else if (c.portrait && c.portrait.url) {
      const p = c.portrait;
      out += `<svg x="${x-6}" y="${y-6}" width="12" height="12" viewBox="${p.x} ${p.y} ${p.width} ${p.height}" preserveAspectRatio="xMidYMid slice" style="pointer-events:none"><image href="${esc(p.url)}" x="0" y="0"/></svg>`;
      out += `<circle cx="${x}" cy="${y}" r="6" fill="none" stroke="${sideColor}"/>`;
    } else {
      out += `<circle cx="${x}" cy="${y}" r="4" fill="${c.dead ? "#4a5678" : sideColor}" stroke="#0b1020"/>`;
      out += `<text x="${x}" y="${y+2.5}" text-anchor="middle" font-size="5" fill="#0b1020" font-weight="700">${esc(label)}</text>`;
    }
    if (c.ability_type) {
      out += `<circle cx="${x+7}" cy="${y-7}" r="2.2" fill="${c.abilityUsed ? "#4a5678" : "#6ee7a8"}" stroke="#0b1020" stroke-width=".7"/>`;
    }
    if (c.abilityPulse >= 0 && frame - c.abilityPulse < 18) {
      const age = Math.max(0, Math.min(1, (frame - c.abilityPulse) / 18));
      out += `<circle cx="${x}" cy="${y}" r="${8 + 16*age}" fill="none" stroke="#ffd166" stroke-width="2" stroke-opacity="${1-age}"/>`;
      out += `<circle cx="${x}" cy="${y}" r="${3 + 5*age}" fill="#fff4c2" fill-opacity="${1-age}"/>`;
    }
    out += `<rect x="${x-5}" y="${y+5}" width="10" height="2" fill="#2b2f3d"/>`;
    out += `<rect x="${x-5}" y="${y+5}" width="${10*hpRatio}" height="2" fill="${hpRatio > .5 ? "#6ee7a8" : "#ff7a90"}"/>`;
    out += "</g>";
  }
  // Own crafts: animate from the hangar to the ship's edge.
  for (const craft of (s.crafts || [])) {
    const orbit = (craft.attack_distance || 0) + 50;
    const speed = Math.max(1, craft.speed || 5);
    const travel = Math.max(1, (craft.start_distance - orbit) / speed);
    const elapsed = frame - (craft.launch_frame || 0);
    const half = travel / 2;
    if (elapsed >= half) continue;
    const t = Math.max(0, Math.min(1, elapsed / half));
    const hangar = s.rooms[craft.hangar] || s.rooms[craft.carrier_room];
    const startX = hangar ? (mirror ? w - (hangar.x + hangar.width/2) * cell : (hangar.x + hangar.width/2) * cell) : w/2;
    const startY = hangar ? (hangar.y + hangar.height/2) * cell : h/2;
    const x = startX + ((mirror ? 0 : w) - startX) * t;
    const y = startY + (h/2 - startY) * t;
    const heading = Math.atan2((h/2 - startY), ((mirror ? 0 : w) - startX)) * 180 / Math.PI;
    out += `<line x1="${startX}" y1="${startY}" x2="${x}" y2="${y}" stroke="#7fd7ff" stroke-width="1.2" stroke-opacity=".28" stroke-dasharray="3 4"/>`;
    const sprite = craft.sprite_url || (craft.sprite_id ? `https://pixyship.com/sprites/${craft.sprite_id}.png` : "");
    if (sprite) out += `<image href="${esc(sprite)}" x="${x-9}" y="${y-9}" width="18" height="18" preserveAspectRatio="xMidYMid meet" transform="rotate(${heading} ${x} ${y})"/>`;
    else out += `<circle cx="${x}" cy="${y}" r="5" fill="#ffd166" stroke="#07101f"/>`;
  }
  // Enemy crafts orbit this ship only after they arrive.
  for (const [i, craft] of (enemy.crafts || []).entries()) {
    const attackRange = Math.max(0, craft.attack_range || 0);
    const orbit = attackRange;
    const speed = Math.max(1, craft.speed || 5);
    const travel = Math.max(1, (craft.start_distance - orbit) / speed);
    const elapsed = frame - (craft.launch_frame || 0);
    const cx = w / 2, cy = h / 2;
    const orbitScale = attackRange > 0 ? attackRange / 850 : 0;
    const rx = w * 0.58 * orbitScale;
    const ry = (h * 0.78 + 18) * orbitScale;
    const phase = -Math.PI / 2;
    const arrival = (craft.launch_frame || 0) + travel;
    const orbitAngle = phase + Math.max(0, frame - arrival) * 0.0063;
    const approachX = cx;
    const approachY = attackRange > 0 ? cy - ry : cy;
    const orbitX = cx + Math.cos(orbitAngle) * rx;
    const orbitY = cy + Math.sin(orbitAngle) * ry;
    if (attackRange > 0 && frame >= arrival) {
      out += `<ellipse cx="${cx}" cy="${cy}" rx="${rx}" ry="${ry}" fill="none" stroke="#7fd7ff" stroke-opacity=".18" stroke-dasharray="4 7"/>`;
    }
    let x = attackRange > 0 ? orbitX : approachX;
    let y = attackRange > 0 ? orbitY : approachY;
    let heading = attackRange > 0
      ? Math.atan2(Math.cos(orbitAngle) * ry, -Math.sin(orbitAngle) * rx) * 180 / Math.PI
      : Math.atan2(approachY - h/2, approachX - (mirror ? 0 : w)) * 180 / Math.PI;
    if (elapsed < travel) {
      const entryX = mirror ? 0 : w;
      const t = Math.max(0, Math.min(1, elapsed / travel));
      x = entryX + (approachX - entryX) * t;
      y = (h/2) + (approachY - h/2) * t;
      heading = Math.atan2(approachY - h/2, approachX - entryX) * 180 / Math.PI;
      out += `<line x1="${entryX}" y1="${h/2}" x2="${x}" y2="${y}" stroke="#7fd7ff" stroke-width="1.2" stroke-opacity=".22" stroke-dasharray="3 4"/>`;
    }
    const sprite = craft.sprite_url || (craft.sprite_id ? `https://pixyship.com/sprites/${craft.sprite_id}.png` : "");
    if (sprite) {
      out += `<image href="${esc(sprite)}" x="${x-9}" y="${y-9}" width="18" height="18" preserveAspectRatio="xMidYMid meet" transform="rotate(${heading} ${x} ${y})"/>`;
    } else {
      out += `<circle cx="${x}" cy="${y}" r="5" fill="#ffd166" stroke="#07101f"/>`;
    }
    if (elapsed < travel) continue;
    const ratio = craft.max_hp > 0 ? Math.max(0, Math.min(1, craft.hp / craft.max_hp)) : 0;
    out += `<rect x="${x-8}" y="${y+10}" width="16" height="2" fill="#2b2f3d"/>`;
    out += `<rect x="${x-8}" y="${y+10}" width="${16*ratio}" height="2" fill="#ffd166"/>`;
    if (craft.lastShot >= 0 && frame - craft.lastShot < 12) {
      const targetRoom = s.rooms[craft.target];
      if (targetRoom) {
        const tx = mirror ? w - (targetRoom.x + targetRoom.width/2) * cell : (targetRoom.x + targetRoom.width/2) * cell;
        const ty = (targetRoom.y + targetRoom.height/2) * cell;
        out += `<line x1="${x}" y1="${y}" x2="${tx}" y2="${ty}" stroke="#7fd7ff" stroke-width="2" stroke-opacity=".55" stroke-linecap="round"/>`;
        out += `<line x1="${x}" y1="${y}" x2="${tx}" y2="${ty}" stroke="#eafaff" stroke-width=".8" stroke-opacity=".9" stroke-linecap="round"/>`;
        if (craft.projectile_sprite_url) out += `<image href="${esc(craft.projectile_sprite_url)}" x="${(x+tx)/2-18}" y="${(y+ty)/2-6}" width="36" height="12" preserveAspectRatio="xMidYMid meet" style="filter:drop-shadow(0 0 4px #6bd6ff)"/>`;
      }
    }
    if (craft.lastAA >= 0 && frame - craft.lastAA < 12) {
      const aaRoom = s.rooms[craft.aaRoom];
      if (aaRoom) {
        const ax = mirror ? w - (aaRoom.x + aaRoom.width/2) * cell : (aaRoom.x + aaRoom.width/2) * cell;
        const ay = (aaRoom.y + aaRoom.height/2) * cell;
        out += `<line x1="${ax}" y1="${ay}" x2="${x}" y2="${y}" stroke="#ff9db1" stroke-width="1.6" stroke-opacity=".8"/>`;
        if (craft.aaSprite) out += `<image href="${esc(craft.aaSprite)}" x="${(ax+x)/2-14}" y="${(ay+y)/2-4}" width="28" height="8" preserveAspectRatio="xMidYMid meet" style="filter:drop-shadow(0 0 3px #ff7a90)"/>`;
      }
    }
    if (craft.lastHit >= 0 && frame - craft.lastHit < 10) {
      const hitRoom = s.rooms[craft.hitTarget];
      if (hitRoom) {
        const hx = mirror ? w - (hitRoom.x + hitRoom.width/2) * cell : (hitRoom.x + hitRoom.width/2) * cell;
        const hy = (hitRoom.y + hitRoom.height/2) * cell;
        const age = Math.max(0, Math.min(1, (frame - craft.lastHit) / 10));
        out += `<circle cx="${hx}" cy="${hy}" r="${8 + 18*age}" fill="none" stroke="#ffd166" stroke-width="2" stroke-opacity="${1-age}"/>`;
        out += `<circle cx="${hx}" cy="${hy}" r="${3 + 7*age}" fill="#fff4c2" fill-opacity="${1-age}"/>`;
      }
    }
  }
  return out + "</svg>";
}
function roomGeometry(side, room) {
  const s = state[side];
  const svg = document.getElementById(side === "attacker" ? "ship-a" : "ship-b").querySelector("svg");
  const host = document.getElementById("ships");
  if (!svg || !host) return null;
  const hostRect = host.getBoundingClientRect();
  const rect = svg.getBoundingClientRect();
  const cols = s.columns;
  const vbW = cols * CELL + PAD*2, vbH = s.rows * CELL + PAD*2;
  const scaleX = rect.width / vbW, scaleY = rect.height / vbH;
  const mirror = side === "defender";
  const rx = PAD + (mirror ? cols - (room.x + room.width) : room.x) * CELL;
  const ry = PAD + room.y * CELL;
  return {
    cx: rect.left - hostRect.left + (rx + room.width * CELL / 2) * scaleX,
    cy: rect.top - hostRect.top + (ry + room.height * CELL / 2) * scaleY,
    hw: room.width * CELL * scaleX / 2,
    hh: room.height * CELL * scaleY / 2,
  };
}
function spriteMarkup(sprite, x, y, width, height, angle = 0) {
  if (!sprite) return "";
  let content;
  if (typeof sprite === "string") {
    content = `<image href="${esc(sprite)}" x="${x}" y="${y}" width="${width}" height="${height}" preserveAspectRatio="xMidYMid meet"/>`;
  } else {
    const sw = sprite.w || sprite.width || 0;
    const sh = sprite.h || sprite.height || 0;
    content = `<svg x="${x}" y="${y}" width="${width}" height="${height}" viewBox="${sprite.x} ${sprite.y} ${sw} ${sh}" preserveAspectRatio="xMidYMid meet"><image href="${esc(sprite.url)}" x="0" y="0"/></svg>`;
  }
  return angle ? `<g transform="rotate(${angle} ${x+width/2} ${y+height/2})">${content}</g>` : content;
}
function renderBeams() {
  const host = document.getElementById("ships");
  const svg = document.getElementById("beams");
  if (!host || !svg) return;
  const rect = host.getBoundingClientRect();
  svg.setAttribute("viewBox", `0 0 ${rect.width} ${rect.height}`);
  svg.setAttribute("preserveAspectRatio", "none");
  let out = "";
  for (const fx of effects) {
    if (fx.until < frame) continue;
    const src = state[fx.side].rooms[fx.from];
    const tgt = state[other(fx.side)].rooms[fx.to];
    if (!src || !tgt) continue;
    const a = roomGeometry(fx.side, src), b = roomGeometry(other(fx.side), tgt);
    if (!a || !b) continue;
    const remaining = Math.max(0, fx.until - frame);
    const alpha = Math.min(1, 0.35 + remaining / 12);
    const dx = b.cx - a.cx, dy = b.cy - a.cy;
    const len = Math.hypot(dx, dy) || 1;
    const ux = dx / len, uy = dy / len;
    const tx = Math.abs(ux) > 0.0001 ? a.hw / Math.abs(ux) : Infinity;
    const ty = Math.abs(uy) > 0.0001 ? a.hh / Math.abs(uy) : Infinity;
    const edge = Math.min(tx, ty);
    const x1 = a.cx + ux * edge, y1 = a.cy + uy * edge;
    const isMissile = fx.kind.startsWith("missile");
    const dodged = fx.kind === "missile_dodged";
    const inFlight = fx.kind === "missile_launch";
    const color = isMissile ? "#f08a4b" : "#ff5f7a";
    const duration = Math.max(1, fx.duration || 12);
    const t = 1 - remaining / duration;
    let mx = a.cx + (b.cx - a.cx) * t;
    let my = a.cy + (b.cy - a.cy) * t;
    const endX = dodged ? b.cx + ux * 220 : (inFlight ? mx : b.cx);
    const endY = dodged ? b.cy + uy * 220 : (inFlight ? my : b.cy);
    if (dodged) {
      mx = x1 + (endX - x1) * t;
      my = y1 + (endY - y1) * t;
    }
    const sprite = fx.sprite || (isMissile ? "https://pixyship.com/sprites/1557.png" : "");
    if (isMissile) {
      const angle = Math.atan2(b.cy - y1, b.cx - x1) * 180 / Math.PI;
      out += `<line x1="${x1}" y1="${y1}" x2="${endX}" y2="${endY}" stroke="${color}" stroke-width="2.5" stroke-dasharray="6 5" stroke-opacity="${0.45*alpha}" stroke-linecap="round"/>`;
      if (sprite) out += spriteMarkup(sprite, mx-10, my-4, 20, 8, angle);
      if (!dodged && !inFlight) out += `<circle cx="${b.cx}" cy="${b.cy}" r="5" fill="${color}" fill-opacity="${0.35*alpha}"/>`;
    } else {
      out += `<line x1="${x1}" y1="${y1}" x2="${b.cx}" y2="${b.cy}" stroke="${color}" stroke-width="8" stroke-opacity="${0.16*alpha}" stroke-linecap="round"/>`;
      out += `<line x1="${x1}" y1="${y1}" x2="${b.cx}" y2="${b.cy}" stroke="#fff4f7" stroke-width="1.7" stroke-opacity="${0.95*alpha}" stroke-linecap="round"/>`;
      if (sprite) out += spriteMarkup(sprite, mx-10, my-4, 20, 8);
      out += `<circle cx="${b.cx}" cy="${b.cy}" r="5.5" fill="${color}" fill-opacity="${0.42*alpha}" stroke="#fff" stroke-opacity="${0.7*alpha}"/>`;
    }
  }
  svg.innerHTML = out;
}
function aiText(commands) {
  const lines = (commands || []).map(c => `${esc(c.condition_name || ("C" + c.condition))} → ${esc(c.action_name || ("A" + c.action))}`);
  return lines.length ? lines.join("<br>") : "no AI";
}
function showRoom(side, id) {
  const ship = state[side];
  const room = ship && ship.rooms[id];
  if (!room) return;
  const crew = ship.crew.filter(c => c.room === id).map(c =>
    `<div class="small">${esc(c.name)} · crew AI</div><div class="ai">${aiText(c.ai)}</div>`
  ).join("");
  const power = room.power_gen > 0
    ? `generates ${Math.floor(room.power_gen * (room.hp_max ? Math.max(0, Math.min(1, room.hp / room.hp_max)) : 0))}`
    : `power ${room.power} / ${room.power_use}`;
  const ammo = room.ammo_name ? ` · ammo ${esc(room.ammo_name)}` : "";
  document.getElementById("inspector").innerHTML =
    `<strong>${esc(side)} · ${esc(room.short_name || room.type)}</strong> ` +
    `<span class="small">HP ${(room.hp/100).toFixed(1)} / ${(room.hp_max/100).toFixed(1)} · armor ${(room.armor || 0).toFixed(2)} · ${power}${ammo}</span>` +
    `<div class="ai">${aiText(room.ai)}</div>${crew}`;
}
function showCrew(side, id) {
  const ship = state[side];
  const c = ship && ship.crew.find(member => member.instance_id === id);
  if (!c) return;
  const stat = (label, value) => `<span class="small">${label} ${(value/100).toFixed(2)}</span>`;
  const ability = c.ability_name || c.special_ability || ("type " + c.ability_type);
  const abilityStatus = c.ability_type
    ? (c.abilityUsed ? '<span class="ability-used">USED</span>' : '<span class="ability-ready">READY</span>')
    : "";
  document.getElementById("inspector").innerHTML =
    `<strong>${esc(side)} · ${esc(c.name)} · L${c.level}</strong> ` +
    `<span class="small">HP ${(c.hp/100).toFixed(1)} / ${(c.hp_max/100).toFixed(1)} · ability ${esc(ability)} ${abilityStatus}</span>` +
    `<div class="small">${stat("ATK", c.attack)} · ${stat("RPR", c.repair)} · ${stat("WPN", c.weapon)} · ` +
    `${stat("SCI", c.science)} · ${stat("PLT", c.pilot)} · ${stat("ENG", c.engine)} · ${stat("ABL", c.ability)}</div>` +
    `<div class="ai">${aiText(c.ai)}</div>`;
}
function shipBars(side, el) {
  const s = state[side];
  const used = Object.values(s.rooms).reduce((a, r) => a + ((r.hp > 0 ? r.power : 0) || 0), 0);
  const gen = Object.values(s.rooms).reduce((a, r) => a + (r.power_gen || 0) * (r.hp_max ? Math.max(0, Math.min(1, r.hp / r.hp_max)) : 0), 0);
  el.innerHTML = bar("Hull", s.hull, s.hull_max, "#6ee7a8") + bar("Shield", s.shield, s.shield_max, "#5aa9e6") +
    `<div class="small">Evasion: ${(s.evasion/100).toFixed(1)}% (cap ${(s.evasion_max/100).toFixed(1)}%)</div>` +
    `<div class="small">Power: ${used} used / ${gen} generated</div>`;
}
function renderAura(side) {
  const el = document.getElementById("aura-" + (side === "attacker" ? "a" : "b"));
  if (!el) return;
  const active = state[side].shield > 0;
  el.classList.toggle("on", active);
  el.classList.toggle("flash", active && frame <= shieldFlash[side]);
}
for (const id of ["aura-a", "aura-b"]) {
  document.getElementById(id).addEventListener("animationend", (e) => {
    if (e.animationName !== "shield-flash") return;
    e.currentTarget.classList.remove("flash");
    shieldFlash[e.currentTarget.id === "aura-a" ? "attacker" : "defender"] = -1;
  });
}
function render() {
  document.getElementById("ship-a").innerHTML = shipSvg("attacker");
  document.getElementById("ship-b").innerHTML = shipSvg("defender");
  renderAura("attacker");
  renderAura("defender");
  shipBars("attacker", document.getElementById("bars-a"));
  shipBars("defender", document.getElementById("bars-b"));
  const lines = [];
  for (const e of TIMELINE) {
    if (e.frame > frame) break;
    lines.push(`F${e.frame} ${e.type}${e.room ? " " + e.room : ""}${e.target ? " -> " + e.target : ""}${e.data && Object.keys(e.data).length ? " " + JSON.stringify(e.data) : ""}`);
  }
  const log = document.getElementById("log");
  log.textContent = lines.slice(-45).join("\n");
  log.scrollTop = log.scrollHeight;
  document.querySelectorAll(".room-hit").forEach(el => {
    el.addEventListener("click", () => showRoom(el.dataset.side, el.dataset.room));
  });
  document.querySelectorAll(".crew-hit").forEach(el => {
    el.addEventListener("click", () => showCrew(el.dataset.side, el.dataset.crew));
  });
  renderBeams();
}
function esc(value) { return String(value).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c])); }
function tick(ts) {
  if (!playing) return;
  if (!lastTs) lastTs = ts;
  acc += ts - lastTs; lastTs = ts;
  const step = 1000 / (40 * speed);
  while (acc >= step) {
    acc -= step;
    if (frame >= REPORT.frames) { playing = false; document.getElementById("play").textContent = "Play"; break; }
    frame++;
    for (const ship of Object.values(state)) {
      for (const room of Object.values(ship.rooms)) {
        if (room.reload > 0) room.reload--;
      }
    }
    while (index < TIMELINE.length && TIMELINE[index].frame <= frame) applyEvent(TIMELINE[index++]);
  }
  document.getElementById("slider").value = String(frame);
  document.getElementById("frame").textContent = `frame ${frame} / ${REPORT.frames}`;
  render();
  if (playing) requestAnimationFrame(tick);
}
document.getElementById("play").onclick = () => {
  playing = !playing;
  document.getElementById("play").textContent = playing ? "Pause" : "Play";
  if (playing) { lastTs = 0; acc = 0; requestAnimationFrame(tick); }
};
document.getElementById("slider").max = String(REPORT.frames);
document.getElementById("slider").oninput = (e) => { playing = false; document.getElementById("play").textContent = "Play"; seek(Number(e.target.value)); };
document.getElementById("speed").onchange = (e) => { speed = Number(e.target.value); lastTs = 0; acc = 0; };
const ZOOM_MIN = 0.5, ZOOM_MAX = 3, ZOOM_STEP = 0.25;
let zoom = 1;
function applyZoom() {
  zoom = Math.max(ZOOM_MIN, Math.min(ZOOM_MAX, zoom));
  for (const id of ["stage-a", "stage-b"]) {
    const stage = document.getElementById(id);
    if (stage) stage.style.transform = `scale(${zoom})`;
  }
  document.getElementById("zoom-level").textContent = `${Math.round(zoom * 100)}%`;
}
document.getElementById("zoom-in").onclick = () => { zoom += ZOOM_STEP; applyZoom(); };
document.getElementById("zoom-out").onclick = () => { zoom -= ZOOM_STEP; applyZoom(); };
document.getElementById("zoom-reset").onclick = () => { zoom = 1; applyZoom(); };
document.getElementById("outcome").textContent = REPORT.outcome;
window.addEventListener("resize", renderBeams);
reset();
render();
</script>
</body>
</html>
"""


def write_viewer(
    result: BattleResult,
    out_dir: Path,
    data=None,
) -> Path:
    from .report import build_native_report

    payload = {
        "report": build_native_report(result, data),
        "timeline": [asdict(event) for event in result.events],
    }
    encoded = json.dumps(payload, ensure_ascii=True).replace("</", "<\\/")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "visualizer.html"
    path.write_text(TEMPLATE.replace("__DATA__", encoded), encoding="utf-8")
    return path
