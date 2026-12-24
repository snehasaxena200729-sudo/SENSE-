// Home map: the floor plan as a 3D model the guardian can look around, and a 2D
// editor to fix room sizes and where things stand. Sense uses the same shapes to
// answer "what is in the kitchen?" and "how big is this room?". The walking routes
// (home_plan.json) never change here, so directions keep working whatever is drawn.
import * as api from '../api.js';
import { h, icon, mount, loading, errorState, section, row, wide, shelf, badge, toast, modal, ago, dateTime, confirmDialog } from '../ui.js';
import { forGuardian, many } from '../words.js';
import { ROOM_COLOURS as COLOURS } from './homemap_colours.js';
import { openImport } from './homemap_import.js';

const SVGNS = 'http://www.w3.org/2000/svg';
const SNAP = 0.5;

const clone = (o) => JSON.parse(JSON.stringify(o));
const snap = (v, q = SNAP) => Math.round(v / q) * q;
const cap = (s) => String(s || '').replace(/^\w/, (c) => c.toUpperCase());
const theRoom = (n) => (/^my /i.test(n) ? n : `the ${n}`);
const stepsWord = (n) => `${n} step${n === 1 ? '' : 's'}`;
// "the middle of the hall" stands alone; "by the kitchen sink" needs a noun.
const spotName = (label) => (/^the /i.test(label) ? label : `the spot ${label}`);
const metres = (steps, s) => `${(Math.round(steps * s * 10) / 10).toFixed(1)} m`;

function svg(tag, attrs, ...kids) {
  const el = document.createElementNS(SVGNS, tag);
  for (const [k, v] of Object.entries(attrs || {})) if (v !== null && v !== undefined) el.setAttribute(k, String(v));
  for (const k of kids.flat()) if (k) el.append(k instanceof Node ? k : document.createTextNode(String(k)));
  return el;
}

function vec(deg) { const r = (deg * Math.PI) / 180; return [Math.sin(r), Math.cos(r)]; }

// Same rule as mapping/home_model.py: a door sits on the nearest wall of its room.
function onWall(r, x, y, width) {
  const walls = [['y', Math.abs(x - r.x), r.x, null], ['y', Math.abs(x - r.x - r.w), r.x + r.w, null],
    ['x', Math.abs(y - r.y), null, r.y], ['x', Math.abs(y - r.y - r.h), null, r.y + r.h]];
  walls.sort((a, b) => a[1] - b[1]);
  const [wall, , wx, wy] = walls[0];
  if (wall === 'y') return { wall, x: wx, y: Math.min(Math.max(y, r.y + width / 2), r.y + r.h - width / 2) };
  return { wall, y: wy, x: Math.min(Math.max(x, r.x + width / 2), r.x + r.w - width / 2) };
}

const doorKey = (n) => String(n || '').toLowerCase().replace(/[’`]/g, "'").replace(/[^a-z0-9' ]+/g, ' ')
  .replace(/\s+/g, ' ').trim().replace(/^(?:the|a|an|our) /, '');

export function doorsFor(data, layout) {
  return data.doors.map((d) => {
    const r = layout.rooms[d.room_key];
    if (!r) return d;
    // a door moved on the dashboard: drawn where the guardian put it, on its room's nearest wall
    const over = (layout.doors || {})[doorKey(d.name)];
    if (over) return { ...d, ...onWall(r, over.x, over.y, d.width), moved: true };
    let [x, y] = d.spot;
    if (d.side !== null && d.side !== undefined) {
      const [vx, vy] = vec(d.side);
      if (Math.abs(vx) > Math.abs(vy)) x = vx > 0 ? r.x + r.w : r.x; else y = vy > 0 ? r.y + r.h : r.y;
    }
    return { ...d, ...onWall(r, x, y, d.width) };
  });
}

const inside = (r, x, y, m = 0) => x >= r.x - m && x <= r.x + r.w + m && y >= r.y - m && y <= r.y + r.h + m;

const DIRS = [['up', 0], ['up-right', 45], ['right', 90], ['down-right', 135], ['down', 180],
  ['down-left', 225], ['left', 270], ['up-left', 315]];
const DIR_WORDS = { up: 'up the map', 'up-right': 'up and right', right: 'to the right', 'down-right': 'down and right',
  down: 'down the map', 'down-left': 'down and left', left: 'to the left', 'up-left': 'up and left' };
const dirDeg = (name) => (DIRS.find((d) => d[0] === name) || DIRS[0])[1];

function roomAt(layout, x, y) {
  let best = null;
  for (const [k, r] of Object.entries(layout.rooms)) {
    if (inside(r, x, y) && (!best || r.w * r.h < best[1])) best = [k, r.w * r.h];
  }
  return best ? best[0] : null;
}

// From a walking spot to a thing: which way (eighths of a turn) and how many steps,
// stopping an arm's length short. 0 steps: it is within reach from the spot.
function walkTo(spot, x, y) {
  const dx = x - spot.x, dy = y - spot.y;
  const dist = Math.hypot(dx, dy);
  const deg = ((Math.round(((Math.atan2(dx, dy) * 180) / Math.PI) / 45) * 45) % 360 + 360) % 360;
  const dir = DIRS.find((d) => d[1] === deg)[0];
  const steps = dist <= 1.5 ? 0 : Math.max(0.5, Math.round((dist - 0.8) * 2) / 2);
  return { dir, steps, dist };
}

// ---------------------------------------------------------------- walls between rooms
const EDGE = {
  s: (r) => ({ axis: 'x', fixed: r.y, from: r.x, to: r.x + r.w }),
  n: (r) => ({ axis: 'x', fixed: r.y + r.h, from: r.x, to: r.x + r.w }),
  w: (r) => ({ axis: 'y', fixed: r.x, from: r.y, to: r.y + r.h }),
  e: (r) => ({ axis: 'y', fixed: r.x + r.w, from: r.y, to: r.y + r.h }),
};
export const joinKey = (a, b) => [a, b].sort().join('|');

// Rooms whose walls lie on the same line and run along each other for at least half a step.
export function touchingPairs(layout) {
  const keys = Object.keys(layout.rooms);
  const out = [];
  for (let i = 0; i < keys.length; i++) {
    for (let j = i + 1; j < keys.length; j++) {
      const [a, b] = [keys[i], keys[j]].sort();
      const ra = layout.rooms[a], rb = layout.rooms[b];
      for (const [ea, eb] of [['e', 'w'], ['w', 'e'], ['n', 's'], ['s', 'n']]) {
        const A = EDGE[ea](ra), B = EDGE[eb](rb);
        if (Math.abs(A.fixed - B.fixed) > 0.05) continue;
        const from = Math.max(A.from, B.from), to = Math.min(A.to, B.to);
        if (to - from >= 0.5) out.push({ a, b, axis: A.axis, fixed: A.fixed, from, to });
      }
    }
  }
  return out;
}

export function sharedSpans(layout) {
  const joins = layout.joins || {};
  return touchingPairs(layout).filter((p) => (joins[joinKey(p.a, p.b)] || 'shared') === 'shared');
}

// Snap a wall line to the nearest parallel wall of another room that runs alongside it.
function snapLine(layout, key, axis, coord, from, to, tol = 0.6) {
  let best = null;
  for (const [k, r] of Object.entries(layout.rooms)) {
    if (k === key) continue;
    for (const ed of ['s', 'n', 'w', 'e']) {
      const E = EDGE[ed](r);
      if (E.axis !== axis || Math.min(E.to, to) - Math.max(E.from, from) < 0.5) continue;
      const d = Math.abs(E.fixed - coord);
      if (d <= tol && (!best || d < best[0])) best = [d, E.fixed];
    }
  }
  return best ? best[1] : coord;
}

// Every walk as the draft has it: the plan's walks with changed step counts, plus drawn paths.
export function walksFor(data, layout) {
  const out = data.walks.filter((w) => w.source !== 'drawn').map((w) => {
    const n = (layout.steps || {})[w.key];
    return { ...w, steps: n !== undefined ? n : (w.plan_steps !== null && w.plan_steps !== undefined ? w.plan_steps : w.steps) };
  });
  (layout.paths || []).forEach((p, i) => out.push({ a: p.from, b: p.to, dir: p.dir, steps: p.steps,
    key: [p.from, p.to].sort().join('|'), source: 'drawn', index: i }));
  return out;
}

// Saved spots, plus the new points of paths drawn since the last save (placed by their steps).
export function spotsFor(data, layout) {
  const out = data.spots.slice();
  const at = Object.fromEntries(out.map((sp) => [sp.id, sp]));
  for (const p of layout.paths || []) {
    if (at[p.to] || !at[p.from]) continue;
    const [vx, vy] = vec(dirDeg(p.dir));
    const f = at[p.from];
    const x = f.x + vx * p.steps, y = f.y + vy * p.steps;
    const sp = { id: p.to, x, y, room: f.room, room_key: f.room_key, door: false, moved: false,
      label: p.name ? `at the ${p.name}`.replace('the my ', 'my ') : 'a new point', fresh: true };
    out.push(sp);
    at[p.to] = sp;
  }
  return out;
}

function warningsFor(data, layout) {
  const out = [];
  const rooms = data.rooms;
  for (let i = 0; i < rooms.length; i++) {
    for (let j = i + 1; j < rooms.length; j++) {
      const a = layout.rooms[rooms[i].key], b = layout.rooms[rooms[j].key];
      const ox = Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x);
      const oy = Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y);
      if (ox > 0.25 && oy > 0.25) out.push(`${cap(rooms[i].name)} and ${rooms[j].name} overlap.`);
    }
  }
  for (const it of data.items) {
    const r = layout.rooms[it.room_key];
    const p = layout.items[it.key];
    if (r && p && !inside(r, p.x, p.y, 0.25)) out.push(`The ${it.name} is outside ${it.room}.`);
  }
  for (const sp of data.spots) {
    const r = layout.rooms[sp.room_key];
    if (r && !sp.door && !inside(r, sp.x, sp.y, 0.25)) {
      out.push(`A walking spot of ${sp.room} (${sp.id}) is outside the room: directions may not match the map.`);
    }
  }
  return out;
}

export default function homemap(el, startMode = 'view') {
  let data = null;
  let draft = null;
  let mode = startMode;            // 'view' (3D) | 'edit' (the plan from above)
  let viewer = null;
  let viewerLoading = null;
  let selected = null;           // { kind: 'room'|'item', key }
  let showNames = true;
  let editMode = '';             // 3D view: '' (look around) | 'items' | 'rooms' | 'walls' | 'doors'
  let pathMode = false;          // 2D editor: drawing walking paths
  let pathStart = null;          // the spot a new path starts from
  let showPaths = false;         // 3D view: walking paths on the floor
  let dragState = null;          // what a 3D drag started from
  let dead = false;
  let live = { nav: null, objects: [], running: false };   // polled: directions now, things Sense saw
  let lastLiveKey = '';
  let testRoute = null;          // "Test a route": { lines, route, steps }
  let showObjects = true;        // 3D: where Sense last saw things
  let moveBg = false;            // 2D: dragging the floor plan picture
  let undoStack = [];            // earlier drafts (JSON), newest last
  let redoStack = [];
  let lastSnap = null;
  let poll = 0;
  let testCardEl = null, liveCardEl = null;
  const roomKeyOf = (name) => {
    if (!name || !data) return null;
    const n = String(name).toLowerCase();
    const r = data.rooms.find((x) => x.name.toLowerCase() === n || x.key === n);
    return r ? r.key : null;
  };

  mount(el, loading('Opening the map…'));

  async function load() {
    try { data = await api.get('/api/homemap'); } catch (e) { mount(el, errorState(e.message, load)); return; }
    draft = clone(data.layout);
    const back = restoreDraft();
    lastSnap = JSON.stringify(draft);
    live = { nav: data.nav || null, objects: data.objects || [], running: !!data.running };
    render();
    if (back) toast('Your unsaved map changes are back. Press Save map to keep them.', '');
    if (!poll) poll = setInterval(pollLive, 3000);
  }

  // ---------------------------------------------------------------- live: directions and things seen
  async function pollLive() {
    if (dead || !data || document.hidden) return;
    let l;
    try { l = await api.get('/api/homemap/live'); } catch (e) { return; }
    if (dead) return;
    const key = JSON.stringify([l.current_room, l.running, l.nav, (l.objects || []).map((o) => [o.name, o.room, o.last_seen])]);
    if (key === lastLiveKey) return;
    lastLiveKey = key;
    data.current_room = l.current_room;
    live = { nav: l.nav || null, objects: l.objects || [], running: !!l.running };
    if (mode === 'view') drawOverlay();
    renderStatus();
    renderLiveCard();
  }

  const spotXY = () => Object.fromEntries(spotsFor(data, draft).map((sp) => [sp.id, { x: sp.x, y: sp.y }]));
  const routePoints = (ids, at) => (ids || []).map((id) => at[id]).filter(Boolean);

  function personNow(at) {
    const nav = live.nav;
    if (nav && nav.at && at[nav.at]) {
      return { ...at[nav.at], label: nav.started ? `Walking to the ${nav.goal}`.replace('the my ', 'my ') : `Getting ready to go to the ${nav.goal}`.replace('the my ', 'my ') };
    }
    const cur = roomKeyOf(data.current_room);
    const room = cur && data.rooms.find((r) => r.key === cur);
    if (room && draft.rooms[cur]) return { x: room.stand[0], y: room.stand[1], label: 'Last known place' };
    return null;
  }

  // Things Sense remembers seeing: next to a matching thing on the map, otherwise spread
  // around the middle of their room.
  function objectSpots() {
    const out = [];
    const perRoom = {};
    for (const o of live.objects || []) {
      const rk = roomKeyOf(o.room);
      const r = rk && draft.rooms[rk];
      if (!r) continue;
      const n = o.name.toLowerCase();
      const item = data.items.find((i) => i.room_key === rk && draft.items[i.key]
        && (n.includes(i.name.toLowerCase()) || i.name.toLowerCase().includes(n)));
      const k = perRoom[rk] = (perRoom[rk] || 0) + 1;
      let x, y;
      if (item) { x = draft.items[item.key].x + 0.45; y = draft.items[item.key].y + 0.45; } else {
        const a = k * 2.4, rad = Math.min(r.w, r.h) * 0.22 * (1 + (k % 3) * 0.35);
        x = r.x + r.w / 2 + Math.cos(a) * rad; y = r.y + r.h / 2 + Math.sin(a) * rad;
      }
      out.push({ x, y, key: o.name, label: `${cap(o.name)}, ${ago(o.last_seen)}` });
    }
    return out;
  }

  function drawOverlay() {
    if (!viewer || !viewer.setOverlay) return;
    const at = spotXY();
    const nav = live.nav;
    viewer.setOverlay({
      person: personNow(at),
      route: nav && nav.route ? { points: routePoints(nav.route, at), done: Math.max(0, nav.route.indexOf(nav.at)) } : null,
      test: testRoute ? { points: routePoints(testRoute.route, at) } : null,
      objects: showObjects ? objectSpots() : [],
      hazards: (draft.hazards || []).map((hz, i) => ({ x: hz.x, y: hz.y, key: i, label: hazardLabel(hz) })),
    });
  }

  // ---------------------------------------------------------------- undo / redo
  function record() {
    if (!draft) return;
    const now = JSON.stringify(draft);
    if (lastSnap === null) { lastSnap = now; return; }
    if (now === lastSnap) return;
    undoStack.push(lastSnap);
    if (undoStack.length > 100) undoStack.shift();
    redoStack = [];
    lastSnap = now;
  }
  function undoRedo(back) {
    record();
    const from = back ? undoStack : redoStack, to = back ? redoStack : undoStack;
    if (!from.length) return;
    to.push(lastSnap);
    lastSnap = from.pop();
    draft = JSON.parse(lastSnap);
    ensureMeta();
    if (selected && ((selected.kind === 'item' && !draft.items[selected.key])
      || (selected.kind === 'hazard' && !(draft.hazards || [])[selected.key]))) selected = null;
    changed(true);
  }
  function onUndoKey(e) {
    if (!(e.ctrlKey || e.metaKey) || e.altKey) return;
    if (e.target && e.target.closest && e.target.closest('input, select, textarea, .modal')) return;
    const k = e.key.toLowerCase();
    if (k === 'z' && !e.shiftKey) { e.preventDefault(); undoRedo(true); } else if (k === 'y' || (k === 'z' && e.shiftKey)) { e.preventDefault(); undoRedo(false); }
  }
  document.addEventListener('keydown', onUndoKey);

  // things added in a draft (restored, undone, or from an earlier map) need their names for the drawing
  function ensureMeta() {
    for (const [key, a] of Object.entries(draft.added || {})) {
      const it = draft.items[key];
      if (!it || data.items.some((i) => i.key === key)) continue;
      const rk = roomAt(draft, it.x, it.y) || (data.spots.find((sp) => sp.id === a.from) || {}).room_key;
      const room = data.rooms.find((r) => r.key === rk);
      if (room) data.items.push({ key, name: key, added: true, room: room.name, room_key: rk, stand: [it.x, it.y] });
    }
  }

  // Changes not saved yet are kept in this browser, so leaving the page (or a reload,
  // or the dashboard restarting) doesn't lose them. They come back only on top of the
  // same saved map they were made on.
  const DRAFT_KEY = 'sense.homemap.unsaved';
  function keepDraft() {
    if (!data || !draft) return;
    record();
    try {
      if (dirty()) localStorage.setItem(DRAFT_KEY, JSON.stringify({ base: JSON.stringify(data.layout), draft }));
      else localStorage.removeItem(DRAFT_KEY);
    } catch (e) { /* storage full or off: the leave warning still guards */ }
  }
  function restoreDraft() {
    let kept;
    try { kept = JSON.parse(localStorage.getItem(DRAFT_KEY) || 'null'); } catch (e) { kept = null; }
    if (!kept || !kept.draft || !kept.draft.rooms || !kept.draft.items) return false;
    if (kept.base !== JSON.stringify(data.layout)) { localStorage.removeItem(DRAFT_KEY); return false; }
    draft = kept.draft;
    ensureMeta();
    return dirty();
  }

  async function saveMap(btn) {
    if (btn) btn.disabled = true;
    try {
      data = await api.post('/api/homemap/save', { layout: draft });
      draft = clone(data.layout);
      live = { nav: data.nav || null, objects: data.objects || [], running: !!data.running };
      record();
      try { localStorage.removeItem(DRAFT_KEY); } catch (e) { /* ignore */ }
      toast('Map saved. Sense uses it from now on.', 'ok');
      changed(true);
    } catch (ex) { toast(`Not saved: ${ex.message}`, 'error'); if (btn) btn.disabled = false; }
  }

  const dirty = () => data && JSON.stringify(draft) !== JSON.stringify(data.layout);
  const colourOf = (key) => COLOURS[Math.max(0, data.rooms.findIndex((r) => r.key === key)) % COLOURS.length];

  // ---------------------------------------------------------------- page
  let stage, side, below, status, hint;
  const setHint = () => { if (hint) hint.textContent = hintText(); };
  function render() {
    stage = h('div', { class: 'homemap-stage', id: 'homemap-stage' });
    side = h('div', { class: 'floor' });
    status = h('div', { class: 'row' });
    const names = h('button', { class: 'chip', type: 'button', 'aria-pressed': String(showNames), onclick: () => {
      showNames = !showNames; names.setAttribute('aria-pressed', String(showNames));
      if (viewer) viewer.setLabels(showNames); if (mode === 'edit') drawEditor();
    } }, 'Names');
    const tools = h('div', { class: 'segmented', role: 'group', 'aria-label': 'What dragging does' },
      [['', 'Look around'], ['items', 'Move things'], ['rooms', 'Move rooms'], ['walls', 'Move walls'], ['doors', 'Move doors'], ['hazards', 'Mark hazards']].map(([m, t]) =>
        h('button', { type: 'button', 'aria-pressed': String(editMode === m), onclick: (ev) => {
          editMode = m;
          for (const b of tools.querySelectorAll('button')) b.setAttribute('aria-pressed', String(b === ev.currentTarget));
          if (viewer) viewer.setEditMode(editMode);
          hint.textContent = hintText();
        } }, t)));
    const editTools = h('div', { class: 'segmented', role: 'group', 'aria-label': 'What the 2D editor does' },
      [[false, 'Arrange'], [true, 'Walking paths']].map(([m, t]) =>
        h('button', { type: 'button', 'aria-pressed': String(pathMode === m), onclick: () => {
          pathMode = m; pathStart = null; if (selected && selected.kind === 'walk' && !m) selected = null; render();
        } }, t)));
    const objChip = h('button', { class: 'chip', type: 'button', 'aria-pressed': String(showObjects), onclick: () => {
      showObjects = !showObjects; objChip.setAttribute('aria-pressed', String(showObjects)); drawOverlay();
    } }, 'Things');
    const pathsChip = h('button', { class: 'chip', type: 'button', 'aria-pressed': String(showPaths), onclick: () => {
      showPaths = !showPaths; pathsChip.setAttribute('aria-pressed', String(showPaths)); draw3d();
    } }, 'Paths');
    const addBtn = h('button', { class: 'btn sm', type: 'button', onclick: () => askAdd(null) }, icon('box', 'sm'), 'Add a thing');
    hint = h('p', { class: 'muted homemap-hint' }, hintText());
    const recentre = h('button', { class: 'btn ghost sm', type: 'button', onclick: () => {
      if (viewer) { viewer.resetView(); draw3d(); }
    } }, icon('refresh', 'sm'), 'Reset view');
    below = h('div', { class: 'floor' });
    mount(el, h('div', { class: 'floor' },
      wide(h('section', { class: 'card homemap-card', 'aria-label': 'Map of the home' },
        h('div', { class: 'row between' }, mode === 'view' ? tools : editTools, status),
        stage,
        h('div', { class: 'row homemap-tools' }, names, mode === 'view' ? [pathsChip, objChip] : null, addBtn, mode === 'view' ? recentre : null),
        hint), side),
      below));
    renderStatus();
    renderSide();
    if (mode === 'view') draw3d(); else drawEditor();
  }

  function hintText() {
    if (mode === 'edit' && pathMode) {
      return pathStart
        ? 'Now click another dot to join them, or an empty place on the floor for a new point. Click the same dot again to cancel.'
        : 'Click a dot (a walking spot) to start a new path. Click a path to change its number of steps.';
    }
    if (mode === 'edit') {
      return 'Drag a room to move it (its things move with it), drag a wall or corner to resize, drag a thing or a door to move it. '
        + 'Walls snap to the next room. Dots are Sense’s walking spots: keep each one inside its room.';
    }
    if (editMode === 'items') return 'Drag a thing across the floor to move it. Sense then asks a few questions so its directions stay right.';
    if (editMode === 'rooms') return 'Drag a room’s floor to move the whole room with its things. It snaps to the walls of the rooms next to it.';
    if (editMode === 'hazards') return 'Tap the floor where something is dangerous (stairs, a wet floor, a low shelf). Drag a marker to move it. Sense warns about it on any route that passes close by.';
    if (editMode === 'doors') return 'Drag a door along its wall, or onto another wall of the same room. Sense then asks how to walk through it.';
    if (editMode === 'walls') return 'Drag a wall to make its room bigger or smaller. It snaps to the next room’s wall; then choose one shared wall or two side by side.';
    return 'Drag to turn the house, scroll or pinch to zoom, right-drag to move. Tap a room or a thing to see it. '
      + 'Pick Move things, Move rooms, Move walls or Move doors to change the map.';
  }

  function setMode(m) {
    if (m === mode) return;
    mode = m;
    vbFixed = null;
    if (viewer) { viewer.dispose(); viewer = null; }
    if (data) render();
  }

  function renderStatus() {
    const cur = roomKeyOf(data.current_room);
    const save = dirty() ? h('button', { class: 'btn primary sm', type: 'button', id: 'hm-save-top' }, icon('check', 'sm'), 'Save map') : null;
    if (save) save.addEventListener('click', () => saveMap(save));
    const ur = h('div', { class: 'row homemap-undo' },
      h('button', { class: 'btn ghost sm', type: 'button', disabled: !undoStack.length && lastSnap === JSON.stringify(draft),
        title: 'Undo (Ctrl+Z)', onclick: () => undoRedo(true) }, 'Undo'),
      h('button', { class: 'btn ghost sm', type: 'button', disabled: !redoStack.length, title: 'Redo (Ctrl+Y)',
        onclick: () => undoRedo(false) }, 'Redo'));
    status.replaceChildren(ur,
      cur ? badge(`Now in ${theRoom(data.rooms.find((r) => r.key === cur).name)}`, 'ok') : '',
      dirty() ? badge('Not saved yet', 'amber') : badge(data.saved ? 'Saved' : 'Drawn from the floor plan'),
      save || '');
  }

  // ---------------------------------------------------------------- 3D
  async function draw3d() {
    if (!viewer) {
      if (!viewerLoading) {
        viewerLoading = import('./homemap3d.js').catch((e) => { viewerLoading = null; throw e; });
      }
      let mod;
      try { mod = await viewerLoading; } catch (e) {
        mount(stage, errorState('The 3D view could not start in this browser. Use “Change the map” instead.', null));
        return;
      }
      if (dead || mode !== 'view' || !stage.isConnected) return;
      try {
        viewer = mod.createViewer(stage, {
          onPick: (u) => { selected = { kind: u.kind, key: u.key }; renderSide(); },
          onDrag: on3dDrag,
          onFloor: (p) => askHazard(null, p),
        });
        viewer.setEditMode(editMode);
      } catch (e) {
        mount(stage, errorState('This browser can’t show 3D (WebGL is off). Use “Change the map” instead.', null));
        return;
      }
      viewer.setLabels(showNames);
    }
    let lines = [];
    if (showPaths) {
      const at = Object.fromEntries(spotsFor(data, draft).map((sp) => [sp.id, sp]));
      lines = walksFor(data, draft).filter((w) => at[w.a] && at[w.b])
        .map((w) => ({ x1: at[w.a].x, y1: at[w.a].y, x2: at[w.b].x, y2: at[w.b].y, steps: w.steps, drawn: w.source === 'drawn' }));
    }
    viewer.update(data, draft, doorsFor(data, draft), null, sharedSpans(draft), lines);
    viewer.setLabels(showNames);
    drawOverlay();
  }

  // ---------------------------------------------------------------- moving rooms and walls
  // Both views call these with the rectangle as it was when the drag started.
  function moveRoom(key, orig, carried, dx, dy) {
    const r = draft.rooms[key];
    let nx = snap(orig.x + dx), ny = snap(orig.y + dy);
    // snap any edge to a neighbour's wall
    const sx1 = snapLine(draft, key, 'y', nx, ny, ny + orig.h), sx2 = snapLine(draft, key, 'y', nx + orig.w, ny, ny + orig.h);
    if (sx1 !== nx) nx = sx1; else if (sx2 !== nx + orig.w) nx = sx2 - orig.w;
    const sy1 = snapLine(draft, key, 'x', ny, nx, nx + orig.w), sy2 = snapLine(draft, key, 'x', ny + orig.h, nx, nx + orig.w);
    if (sy1 !== ny) ny = sy1; else if (sy2 !== ny + orig.h) ny = sy2 - orig.h;
    r.x = nx; r.y = ny;
    for (const [ik, ib] of carried) { draft.items[ik].x = ib.x + (nx - orig.x); draft.items[ik].y = ib.y + (ny - orig.y); }
  }

  function moveWall(key, edge, orig, dx, dy) {
    const r = draft.rooms[key];
    const o = orig;
    if (edge === 'e' || edge === 'w') {
      let c = snap((edge === 'e' ? o.x + o.w : o.x) + dx);
      c = snapLine(draft, key, 'y', c, o.y, o.y + o.h);
      if (edge === 'e') { r.x = o.x; r.w = Math.max(1, c - o.x); } else { const right = o.x + o.w; r.x = Math.min(c, right - 1); r.w = right - r.x; }
    } else {
      let c = snap((edge === 'n' ? o.y + o.h : o.y) + dy);
      c = snapLine(draft, key, 'x', c, o.x, o.x + o.w);
      if (edge === 'n') { r.y = o.y; r.h = Math.max(1, c - o.y); } else { const top = o.y + o.h; r.y = Math.min(c, top - 1); r.h = top - r.y; }
    }
  }

  let raf = 0;
  function redrawSoon() {
    if (raf) return;
    raf = requestAnimationFrame(() => { raf = 0; if (mode === 'edit') drawEditor(); else draw3d(); renderStatus(); });
  }

  // A door slides along its room's walls; it can't leave the room.
  function moveDoor(name, start, dx, dy) {
    const d = doorsFor(data, draft).find((x) => x.name === name);
    const r = d && draft.rooms[d.room_key];
    if (!r) return;
    const p = onWall(r, snap(start.x + dx, 0.25), snap(start.y + dy, 0.25), d.width);
    draft.doors = draft.doors || {};
    draft.doors[doorKey(name)] = { x: Math.round(p.x * 100) / 100, y: Math.round(p.y * 100) / 100 };
  }

  function on3dDrag(ev) {
    if (ev.kind === 'hazard') {
      const hz = (draft.hazards || [])[ev.key];
      if (!hz) return;
      if (ev.phase === 'start') { dragState = { hz: clone(hz) }; selected = { kind: 'hazard', key: ev.key }; return; }
      if (!dragState) return;
      if (ev.phase === 'cancel') { dragState = null; renderSide(); return; }
      hz.x = snap(dragState.hz.x + ev.dx, 0.25); hz.y = snap(dragState.hz.y + ev.dy, 0.25);
      if (ev.phase === 'move') { drawOverlay(); return; }
      if (!roomAt(draft, hz.x, hz.y)) { hz.x = dragState.hz.x; hz.y = dragState.hz.y; toast('Hazards go inside a room.', 'error'); }
      dragState = null;
      changed();
      return;
    }
    if (ev.kind === 'door') {
      if (ev.phase === 'start') {
        const d = doorsFor(data, draft).find((x) => x.name === ev.key);
        dragState = { door: { x: d.x, y: d.y }, prev: clone((draft.doors || {})[doorKey(ev.key)] || null) };
        return;
      }
      if (!dragState) return;
      const st = dragState;
      if (ev.phase === 'cancel') { dragState = null; return; }
      moveDoor(ev.key, st.door, ev.dx, ev.dy);
      if (ev.phase === 'move') { redrawSoon(); return; }
      dragState = null;
      changed();
      askDoor(ev.key, st.prev);
      return;
    }
    if (ev.phase === 'start') {
      const key = ev.key;
      dragState = {
        pairs: touchingPairs(draft).map((p) => joinKey(p.a, p.b)),
        room: ev.kind !== 'item' ? clone(draft.rooms[key]) : null,
        item: ev.kind === 'item' ? clone(draft.items[key]) : null,
        carried: ev.kind === 'room' ? data.items.filter((i) => i.room_key === key).map((i) => [i.key, clone(draft.items[i.key])]) : [],
      };
      selected = { kind: ev.kind === 'item' ? 'item' : 'room', key };
      return;
    }
    if (!dragState) return;
    const st = dragState;
    if (ev.phase === 'cancel') { dragState = null; return; }
    if (ev.kind === 'item') {
      draft.items[ev.key].x = snap(st.item.x + ev.dx, 0.25);
      draft.items[ev.key].y = snap(st.item.y + ev.dy, 0.25);
    } else if (ev.kind === 'room') {
      moveRoom(ev.key, st.room, st.carried, ev.dx, ev.dy);
    } else {
      moveWall(ev.key, ev.edge, st.room, ev.dx, ev.dy);
    }
    if (ev.phase === 'move') { redrawSoon(); return; }
    dragState = null;
    changed();
    if (ev.kind === 'item') askMove(ev.key, { x: st.item.x, y: st.item.y });
    else askJoins(st.pairs);
  }

  // After a room or wall moved: for rooms that now meet, one wall between them or two side by side?
  function askJoins(before) {
    const fresh = touchingPairs(draft).filter((p) => !before.includes(joinKey(p.a, p.b)) && !(draft.joins || {})[joinKey(p.a, p.b)]);
    const seen = new Set();
    const pairs = fresh.filter((p) => { const k = joinKey(p.a, p.b); if (seen.has(k)) return false; seen.add(k); return true; });
    if (!pairs.length) return;
    const p = pairs[0];
    const name = (k) => data.rooms.find((r) => r.key === k).name;
    const one = h('input', { type: 'radio', name: 'hm-join', id: 'hm-join-shared', checked: true });
    const two = h('input', { type: 'radio', name: 'hm-join', id: 'hm-join-side' });
    let done = false;
    const m = modal({
      heading: `The ${name(p.a)} and the ${name(p.b)} now meet`.replace('the my', 'my'),
      body: h('fieldset', { class: 'homemap-radios' },
        h('legend', {}, 'What is between them?'),
        h('label', { for: 'hm-join-shared' }, one, ' One wall, shared by both rooms'),
        h('label', { for: 'hm-join-side' }, two, ' Two walls, side by side (a thicker wall)'),
        h('p', { class: 'muted small' }, 'You can change this later under Where rooms meet.')),
      actions: [h('button', { class: 'btn primary', type: 'button', onclick: () => {
        done = true;
        draft.joins = draft.joins || {};
        draft.joins[joinKey(p.a, p.b)] = two.checked ? 'side' : 'shared';
        m.close();
        changed();
        askJoins(before.concat([joinKey(p.a, p.b)]));
      } }, 'Done')],
      onClose: () => {
        if (done) return;
        draft.joins = draft.joins || {};
        draft.joins[joinKey(p.a, p.b)] = 'shared';
        changed();
      },
    });
  }

  // ---------------------------------------------------------------- 2D editor
  let svgEl = null;
  let vbFixed = null;            // kept while dragging, so the plan doesn't jump under the pointer
  function drawEditor() {
    const lay = draft;
    if (!vbFixed) {
      let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
      for (const r of Object.values(lay.rooms)) {
        minX = Math.min(minX, r.x); maxX = Math.max(maxX, r.x + r.w); minY = Math.min(minY, r.y); maxY = Math.max(maxY, r.y + r.h);
      }
      const pad = 3;
      // sketch y goes up; SVG y goes down: draw at -y
      const b = lay.background && data.has_background ? lay.background : null;
      if (b) { minX = Math.min(minX, b.x); maxX = Math.max(maxX, b.x + b.w); minY = Math.min(minY, b.y); maxY = Math.max(maxY, b.y + b.h); }
      vbFixed = [minX - pad, -(maxY + pad), maxX - minX + 2 * pad, maxY - minY + 2 * pad];
    }
    const vb = vbFixed;
    const bg = lay.background && data.has_background ? lay.background : null;
    svgEl = svg('svg', { class: 'homemap-svg', viewBox: vb.join(' '), role: 'application',
      'aria-label': 'Floor plan editor. Select a room or thing, then use the arrow keys to move it; shift and arrows resize.',
      tabindex: '0' });
    // grid every step, stronger every 5
    const grid = svg('g', { class: 'hm-grid' });
    for (let x = Math.floor(vb[0]); x <= vb[0] + vb[2]; x++) {
      grid.append(svg('line', { x1: x, x2: x, y1: vb[1], y2: vb[1] + vb[3], class: x % 5 ? '' : 'major' }));
    }
    for (let y = Math.floor(vb[1]); y <= vb[1] + vb[3]; y++) {
      grid.append(svg('line', { y1: y, y2: y, x1: vb[0], x2: vb[0] + vb[2], class: y % 5 ? '' : 'major' }));
    }
    const bgImage = bg ? svg('image', { href: `/api/homemap/background?v=${bg.version}`, x: bg.x, y: -(bg.y + bg.h), width: bg.w, height: bg.h,
      opacity: bg.opacity, preserveAspectRatio: 'none', class: `hm-bg${moveBg ? ' moving' : ''}` }) : null;
    if (bgImage && !moveBg) svgEl.append(bgImage);
    svgEl.append(grid);

    const cur = roomKeyOf(data.current_room);
    for (const meta of data.rooms) {
      const r = lay.rooms[meta.key];
      const col = colourOf(meta.key);
      const sel = selected && selected.kind === 'room' && selected.key === meta.key;
      const g = svg('g', { class: `hm-room${sel ? ' selected' : ''}`, 'data-key': meta.key });
      const rect = svg('rect', { x: r.x, y: -(r.y + r.h), width: r.w, height: r.h, fill: col, 'fill-opacity': cur === meta.key ? 0.32 : 0.16,
        stroke: col, 'stroke-width': sel ? 0.16 : 0.1 });
      rect.addEventListener('pointerdown', (e) => startDrag(e, 'room', meta.key, 'move'));
      g.append(rect);
      // each wall is a drag handle too
      for (const [ed, x1, y1, x2, y2] of [['s', r.x, r.y, r.x + r.w, r.y], ['n', r.x, r.y + r.h, r.x + r.w, r.y + r.h],
        ['w', r.x, r.y, r.x, r.y + r.h], ['e', r.x + r.w, r.y, r.x + r.w, r.y + r.h]]) {
        const ln = svg('line', { x1, y1: -y1, x2, y2: -y2, class: `hm-edge ${ed === 'w' || ed === 'e' ? 'v' : 'h'}` },
          svg('title', {}, `Drag to move this wall of ${meta.name}`));
        ln.addEventListener('pointerdown', (e) => startDrag(e, 'room', meta.key, `edge-${ed}`));
        g.append(ln);
      }
      g.append(svg('text', { x: r.x + r.w / 2, y: -(r.y + r.h) + 1.1, class: 'hm-room-name', fill: col }, cap(meta.name)));
      g.append(svg('text', { x: r.x + r.w / 2, y: -(r.y + r.h) + 1.9, class: 'hm-room-size' },
        `${metres(r.w, lay.step_m)} × ${metres(r.h, lay.step_m)}`));
      if (sel) {
        for (const [cx, cy, which] of [[r.x, r.y, 'sw'], [r.x + r.w, r.y, 'se'], [r.x, r.y + r.h, 'nw'], [r.x + r.w, r.y + r.h, 'ne']]) {
          const hd = svg('rect', { x: cx - 0.35, y: -cy - 0.35, width: 0.7, height: 0.7, class: `hm-handle ${which}`, rx: 0.12 });
          hd.addEventListener('pointerdown', (e) => startDrag(e, 'room', meta.key, which));
          g.append(hd);
        }
      }
      svgEl.append(g);
    }
    // two walls side by side: a double line
    for (const p of touchingPairs(lay)) {
      if (((lay.joins || {})[joinKey(p.a, p.b)] || 'shared') !== 'side') continue;
      for (const off of [-0.14, 0.14]) {
        svgEl.append(p.axis === 'x'
          ? svg('line', { x1: p.from, x2: p.to, y1: -(p.fixed + off), y2: -(p.fixed + off), class: 'hm-double' })
          : svg('line', { y1: -p.from, y2: -p.to, x1: p.fixed + off, x2: p.fixed + off, class: 'hm-double' }));
      }
    }
    // doors: a bright line across the wall gap
    for (const d of doorsFor(data, lay)) {
      const half = d.width / 2;
      const line = d.wall === 'x'
        ? svg('line', { x1: d.x - half, x2: d.x + half, y1: -d.y, y2: -d.y })
        : svg('line', { x1: d.x, x2: d.x, y1: -(d.y - half), y2: -(d.y + half) });
      line.setAttribute('class', `hm-door${d.outside ? ' outside' : ''}${d.moved ? ' moved' : ''}`);
      svgEl.append(line);
      if (!pathMode) {
        const hit = line.cloneNode();
        hit.setAttribute('class', 'hm-door-hit');
        hit.append(svg('title', {}, `Drag to move the ${d.name}`));
        hit.addEventListener('pointerdown', (e) => startDoorDrag(e, d));
        svgEl.append(hit);
      }
      if (d.outside && showNames) {
        svgEl.append(svg('text', { x: d.x + (d.wall === 'y' ? -0.4 : 0), y: -d.y + (d.wall === 'x' ? 1.1 : 0),
          class: 'hm-door-name', 'text-anchor': d.wall === 'y' ? 'end' : 'middle' }, cap(d.name)));
      }
    }
    // walking paths and spots (in "Walking paths" they go on top and can be clicked)
    const spotsNow = spotsFor(data, lay);
    const at = Object.fromEntries(spotsNow.map((sp) => [sp.id, sp]));
    const paths = svg('g', { class: 'hm-walks' });
    for (const w of walksFor(data, lay)) {
      const A = at[w.a], B = at[w.b];
      if (!A || !B) continue;
      const sel = selected && selected.kind === 'walk' && selected.key === w.key;
      const changedSteps = w.source !== 'drawn' && (lay.steps || {})[w.key] !== undefined;
      paths.append(svg('line', { x1: A.x, y1: -A.y, x2: B.x, y2: -B.y,
        class: `${w.source === 'drawn' ? 'drawn' : ''}${sel ? ' sel' : ''}${changedSteps ? ' changed' : ''}` }));
      if (pathMode) {
        const hit = svg('line', { x1: A.x, y1: -A.y, x2: B.x, y2: -B.y, class: 'hm-walk-hit' },
          svg('title', {}, `${cap(A.label)} to ${B.label}: ${w.steps} steps`));
        hit.addEventListener('pointerdown', (e) => { e.stopPropagation(); selected = { kind: 'walk', key: w.key }; pathStart = null; drawEditor(); renderSide(); });
        paths.append(hit);
        const mx = (A.x + B.x) / 2, my = (A.y + B.y) / 2;
        paths.append(svg('text', { x: mx, y: -my + 0.15, class: `hm-steps${sel ? ' sel' : ''}` }, String(w.steps)));
      }
    }
    for (const sp of spotsNow) {
      const r = lay.rooms[sp.room_key];
      const out = r && !sp.door && !inside(r, sp.x, sp.y, 0.25);
      const c = svg('circle', { cx: sp.x, cy: -sp.y, r: pathMode ? 0.32 : 0.18,
        class: `${out ? 'out' : ''}${pathStart === sp.id ? ' start' : ''}${sp.fresh ? ' fresh' : ''}` },
      svg('title', {}, cap(sp.label)));
      if (pathMode) {
        c.addEventListener('pointerdown', (e) => {
          e.stopPropagation();
          if (!pathStart) { pathStart = sp.id; selected = null; }
          else if (pathStart === sp.id) pathStart = null;
          else { const from = pathStart; pathStart = null; askPath(from, { spot: sp.id }); }
          drawEditor(); renderSide(); setHint();
        });
      }
      paths.append(c);
    }
    if (!pathMode) svgEl.append(paths);
    // things
    for (const meta of data.items) {
      const it = lay.items[meta.key];
      if (!it) continue;
      const sel = selected && selected.kind === 'item' && selected.key === meta.key;
      const g = svg('g', { class: `hm-item${sel ? ' selected' : ''}` });
      const rect = svg('rect', { x: it.x - it.w / 2, y: -it.y - it.d / 2, width: it.w, height: it.d, rx: 0.1 });
      rect.addEventListener('pointerdown', (e) => startDrag(e, 'item', meta.key, 'move'));
      g.append(rect, svg('title', {}, meta.name));
      if (showNames) g.append(svg('text', { x: it.x, y: -it.y + 0.15, class: 'hm-item-name' }, cap(meta.name)));
      svgEl.append(g);
    }
    if (pathMode) svgEl.append(paths);
    // a route being tested, and the directions Sense is giving now
    const line2d = (pts, cls) => {
      if (pts.length < 2) return;
      svgEl.append(svg('polyline', { points: pts.map((p) => `${p.x},${-p.y}`).join(' '), class: cls }));
    };
    const xy = Object.fromEntries(spotsNow.map((sp) => [sp.id, { x: sp.x, y: sp.y }]));
    if (testRoute) line2d(routePoints(testRoute.route, xy), 'hm-test-route');
    if (live.nav && live.nav.route) line2d(routePoints(live.nav.route, xy), 'hm-live-route');
    // hazards: a warning triangle, dragged like a thing
    (lay.hazards || []).forEach((hz, i) => {
      const sel = selected && selected.kind === 'hazard' && selected.key === i;
      const g = svg('g', { class: `hm-hazard${sel ? ' selected' : ''}`, transform: `translate(${hz.x} ${-hz.y})` },
        svg('polygon', { points: '0,-0.5 0.48,0.35 -0.48,0.35' }), svg('text', { x: 0, y: 0.25 }, '!'),
        svg('title', {}, hazardLabel(hz)));
      if (!pathMode) g.addEventListener('pointerdown', (e) => startHazardDrag(e, i));
      svgEl.append(g);
      if (showNames) svgEl.append(svg('text', { x: hz.x, y: -hz.y + 0.95, class: 'hm-hazard-name' }, hazardLabel(hz)));
    });
    const me = personNow(xy);
    if (me) svgEl.append(svg('circle', { cx: me.x, cy: -me.y, r: 0.45, class: 'hm-here' }, svg('title', {}, me.label)));
    if (bgImage && moveBg) {
      bgImage.addEventListener('pointerdown', (e) => startBgDrag(e));
      svgEl.append(bgImage);
    }
    if (pathMode) svgEl.classList.add('paths-mode');
    svgEl.addEventListener('pointerdown', (e) => {
      if (e.target.closest('.hm-walks')) return;
      if (pathMode && pathStart) {
        const [x, y] = toSketch(e);
        const from = pathStart; pathStart = null;
        askPath(from, { x: snap(x, 0.25), y: snap(y, 0.25) });
        drawEditor(); setHint();
        return;
      }
      if (pathMode || e.target === svgEl || e.target.closest('.hm-grid')) { selected = null; drawEditor(); renderSide(); }
    });
    svgEl.addEventListener('keydown', onKey);
    mount(stage, svgEl);
  }

  function toSketch(e) {
    const pt = svgEl.createSVGPoint();
    pt.x = e.clientX; pt.y = e.clientY;
    const p = pt.matrixTransform(svgEl.getScreenCTM().inverse());
    return [p.x, -p.y];
  }

  function startDrag(e, kind, key, how) {
    e.preventDefault();
    e.stopPropagation();
    const wasSelected = selected && selected.kind === kind && selected.key === key;
    selected = { kind, key };
    const [sx, sy] = toSketch(e);
    const before = clone(kind === 'room' ? draft.rooms[key] : draft.items[key]);
    const pairsBefore = touchingPairs(draft).map((p) => joinKey(p.a, p.b));
    const carried = kind === 'room' && how === 'move'
      ? data.items.filter((i) => i.room_key === key).map((i) => [i.key, clone(draft.items[i.key])]) : [];
    let moved = false;
    const onMove = (ev) => {
      const [x, y] = toSketch(ev);
      const dx = snap(x - sx), dy = snap(y - sy);
      if (!dx && !dy && !moved) return;
      moved = true;
      if (kind === 'item') {
        draft.items[key].x = snap(before.x + dx, 0.25);
        draft.items[key].y = snap(before.y + dy, 0.25);
      } else if (how === 'move') {
        moveRoom(key, before, carried, dx, dy);
      } else if (how.startsWith('edge-')) {
        moveWall(key, how.slice(5), before, dx, dy);
      } else {
        const r = draft.rooms[key];
        let x0 = before.x, x1 = before.x + before.w, y0 = before.y, y1 = before.y + before.h;
        if (how.includes('w')) x0 = Math.min(before.x + dx, x1 - 1);
        if (how.includes('e')) x1 = Math.max(x1 + dx, x0 + 1);
        if (how.includes('s')) y0 = Math.min(before.y + dy, y1 - 1);
        if (how.includes('n')) y1 = Math.max(y1 + dy, y0 + 1);
        Object.assign(r, { x: x0, y: y0, w: x1 - x0, h: y1 - y0 });
      }
      drawEditor();
      renderStatus();
    };
    const onUp = () => {
      window.removeEventListener('pointermove', onMove);
      window.removeEventListener('pointerup', onUp);
      if (!moved || !wasSelected) drawEditor();
      renderSide();
      keepDraft();
      renderStatus();
      svgEl.focus({ preventScroll: true });
      if (moved && kind === 'item') askMove(key, { x: before.x, y: before.y });
      else if (moved && kind === 'room') askJoins(pairsBefore);
    };
    window.addEventListener('pointermove', onMove);
    window.addEventListener('pointerup', onUp);
  }

  function startDoorDrag(e, d) {
    e.preventDefault();
    e.stopPropagation();
    const [sx, sy] = toSketch(e);
    const start = { x: d.x, y: d.y };
    const prev = clone((draft.doors || {})[doorKey(d.name)] || null);
    let moved = false;
    const onMove = (ev) => {
      const [x, y] = toSketch(ev);
      const dx = snap(x - sx, 0.25), dy = snap(y - sy, 0.25);
      if (!dx && !dy && !moved) return;
      moved = true;
      moveDoor(d.name, start, dx, dy);
      drawEditor();
      renderStatus();
    };
    const onUp = () => {
      window.removeEventListener('pointermove', onMove);
      window.removeEventListener('pointerup', onUp);
      if (moved) { changed(); askDoor(d.name, prev); }
    };
    window.addEventListener('pointermove', onMove);
    window.addEventListener('pointerup', onUp);
  }

  function startHazardDrag(e, i) {
    e.preventDefault();
    e.stopPropagation();
    const hz = draft.hazards[i];
    const [sx, sy] = toSketch(e);
    const start = { x: hz.x, y: hz.y };
    let moved = false;
    selected = { kind: 'hazard', key: i };
    const onMove = (ev) => {
      const [x, y] = toSketch(ev);
      const dx = snap(x - sx, 0.25), dy = snap(y - sy, 0.25);
      if (!dx && !dy && !moved) return;
      moved = true;
      hz.x = start.x + dx; hz.y = start.y + dy;
      drawEditor();
    };
    const onUp = () => {
      window.removeEventListener('pointermove', onMove);
      window.removeEventListener('pointerup', onUp);
      if (moved && !roomAt(draft, hz.x, hz.y)) { hz.x = start.x; hz.y = start.y; toast('Hazards go inside a room.', 'error'); }
      changed();
    };
    window.addEventListener('pointermove', onMove);
    window.addEventListener('pointerup', onUp);
  }

  function startBgDrag(e) {
    e.preventDefault();
    e.stopPropagation();
    const b = draft.background;
    const [sx, sy] = toSketch(e);
    const start = { x: b.x, y: b.y };
    const onMove = (ev) => {
      const [x, y] = toSketch(ev);
      b.x = start.x + snap(x - sx, 0.25); b.y = start.y + snap(y - sy, 0.25);
      drawEditor();
    };
    const onUp = () => {
      window.removeEventListener('pointermove', onMove);
      window.removeEventListener('pointerup', onUp);
      changed();
    };
    window.addEventListener('pointermove', onMove);
    window.addEventListener('pointerup', onUp);
  }

  // ---------------------------------------------------------------- hazards
  const HAZARD_KINDS = [['stairs', 'Stairs', 'stairs'], ['step', 'A step up or down', 'a step'],
    ['wet', 'Wet or slippery floor', 'a wet floor'], ['low', 'Low shelf or beam', 'a low shelf'],
    ['edge', 'Sharp edge or corner', 'a sharp edge'], ['other', 'Something else', 'something in the way']];
  function hazardLabel(hz) {
    const k = HAZARD_KINDS.find((x) => x[0] === hz.kind) || HAZARD_KINDS[5];
    return hz.note ? `${k[0] === 'other' ? cap(hz.note) : `${k[1]}: ${hz.note}`}` : k[1];
  }
  function hazardWords(hz) {
    const k = HAZARD_KINDS.find((x) => x[0] === hz.kind) || HAZARD_KINDS[5];
    if (k[0] === 'other' && hz.note) return /^(a|an|the|my) /i.test(hz.note) ? hz.note : `the ${hz.note}`;
    return hz.note ? `${k[2]} (${hz.note})` : k[2];
  }

  function askHazard(index, at) {
    const old = index === null ? null : draft.hazards[index];
    const hz = old ? clone(old) : { kind: 'stairs', x: snap(at.x, 0.25), y: snap(at.y, 0.25), note: '' };
    const rk = roomAt(draft, hz.x, hz.y);
    if (!rk) { toast('Put hazards inside a room.', 'error'); return; }
    const kind = h('select', { class: 'input', id: 'hm-hz-kind' }, HAZARD_KINDS.map(([k, t]) => h('option', { value: k }, t)));
    kind.value = hz.kind;
    const note = h('input', { class: 'input', id: 'hm-hz-note', maxlength: '60', value: hz.note || '', autocomplete: 'off',
      placeholder: 'e.g. two steps down, shoe rack' });
    const preview = h('p', { class: 'homemap-preview small' });
    const err = h('p', { class: 'small homemap-note', role: 'alert' });
    const say = () => { preview.textContent = `On a route that passes close by, Sense will say: “Careful: ${hazardWords({ kind: kind.value, note: note.value.trim() })} on the way.”`; };
    kind.addEventListener('change', say);
    note.addEventListener('input', say);
    say();
    const room = data.rooms.find((r) => r.key === rk);
    const m = modal({
      heading: old ? 'Change this hazard' : `Mark a hazard in the ${room.name}`.replace('the my', 'my'),
      body: [
        h('div', { class: 'field' }, h('label', { for: 'hm-hz-kind' }, 'What is it?'), kind),
        h('div', { class: 'field' }, h('label', { for: 'hm-hz-note' }, 'A few words (optional)'), note,
          h('span', { class: 'help' }, 'Said with the warning, so keep it short.')),
        preview, err],
      actions: [
        old ? h('button', { class: 'btn danger', type: 'button', onclick: () => { removeHazard(index); m.close(); } }, icon('trash', 'sm'), 'Remove') : null,
        h('button', { class: 'btn ghost', type: 'button', onclick: () => m.close() }, 'Cancel'),
        h('button', { class: 'btn primary', type: 'button', onclick: () => {
          const n = note.value.trim();
          if (!/^[\w '’,.-]*$/.test(n)) { err.textContent = 'Use letters, numbers and spaces only.'; return; }
          draft.hazards = draft.hazards || [];
          const next = { kind: kind.value, x: hz.x, y: hz.y, note: n };
          if (old) draft.hazards[index] = next; else { draft.hazards.push(next); selected = { kind: 'hazard', key: draft.hazards.length - 1 }; }
          m.close();
          changed();
          if (!old) toast('Hazard marked. Save the map and Sense will warn about it.', 'ok');
        } }, old ? 'Save' : 'Mark it')],
    });
  }

  function removeHazard(i) {
    draft.hazards.splice(i, 1);
    if (selected && selected.kind === 'hazard') selected = null;
    changed();
  }

  function addHazardInRoom() {
    const rk = (selected && selected.kind === 'room' && selected.key) || roomKeyOf(data.current_room) || data.rooms[0].key;
    const r = draft.rooms[rk];
    askHazard(null, { x: r.x + r.w / 2 + 0.75, y: r.y + r.h / 2 + 0.75 });
  }

  function hazardsCard() {
    const list = draft.hazards || [];
    return section('Hazards', list.length ? 'Sense warns about these on the way' : 'Stairs, wet floors, low shelves',
      h('div', { class: 'stack' },
        list.length ? h('div', { class: 'list' }, list.map((hz, i) => h('div', { class: 'list-item' },
          h('div', { class: 'main-text' }, h('div', { class: 'title' }, hazardLabel(hz)),
            h('div', { class: 'meta' }, `In ${(data.rooms.find((r) => r.key === roomAt(draft, hz.x, hz.y)) || { name: 'no room' }).name}`)),
          h('button', { class: 'btn ghost sm', type: 'button', onclick: () => askHazard(i) }, icon('edit', 'sm'), 'Change'))))
          : h('p', { class: 'muted small' }, mode === 'view' ? 'Pick Mark hazards, then tap the floor where it is.'
            : 'Add one, then drag the triangle to where it is.'),
        mode === 'edit' ? h('button', { class: 'btn sm', type: 'button', onclick: addHazardInRoom }, icon('shield', 'sm'), 'Add a hazard') : null), null, 'sos clay');
  }

  // ---------------------------------------------------------------- test a route
  function buildTestCard() {
    const places = data.places || [];
    const opts = () => places.map((p) => h('option', { value: p }, cap(p)));
    const from = h('select', { class: 'input', id: 'hm-test-from' }, opts());
    const to = h('select', { class: 'input', id: 'hm-test-to' }, opts());
    from.value = places.includes('main gate') ? 'main gate' : places[0];
    to.value = places.find((p) => p !== from.value && /stove/.test(p)) || places.find((p) => p !== from.value) || places[0];
    const waiting = () => h('p', { class: 'muted' }, 'Pick two places. The directions appear here, one stretch at a time.');
    const out = h('div', { class: 'stack' }, waiting());
    const go = h('button', { class: 'btn primary sm', type: 'button' }, icon('volume', 'sm'), 'Show the directions');
    go.addEventListener('click', async () => {
      go.disabled = true;
      let r;
      try { r = await api.post('/api/homemap/route', { from: from.value, to: to.value }); } catch (e) { toast(e.message, 'error'); go.disabled = false; return; }
      go.disabled = false;
      testRoute = r.route && r.route.length ? r : null;
      const play = h('button', { class: 'btn ghost sm', type: 'button', onclick: () => {
        if (!window.speechSynthesis) { toast('This browser can’t read aloud.', 'error'); return; }
        window.speechSynthesis.cancel();
        for (const ln of r.lines) window.speechSynthesis.speak(new SpeechSynthesisUtterance(ln));
      } }, icon('volume', 'sm'), 'Read aloud');
      const clear = h('button', { class: 'btn ghost sm', type: 'button', onclick: () => {
        testRoute = null; out.replaceChildren(waiting()); if (mode === 'view') drawOverlay(); else drawEditor();
      } }, icon('x', 'sm'), 'Clear');
      out.replaceChildren(...[
        r.steps ? h('p', { class: 'small' }, `About ${r.steps} steps.`, r.hazards && r.hazards.length ? ` Warns about ${r.hazards.join(', ')}.` : '') : null,
        h('ol', { class: 'homemap-lines small' }, r.lines.map((ln) => h('li', {}, ln))),
        dirty() ? h('p', { class: 'muted small' }, 'This uses the saved map. Save to test your latest changes.') : null,
        h('div', { class: 'row' }, play, clear)].filter(Boolean));
      if (mode === 'view') drawOverlay(); else drawEditor();
    });
    return section('Try a route', 'Hear the exact words Sense would say',
      h('div', { class: 'stack' },
        h('div', { class: 'grid cols-2 homemap-fields' },
          h('div', { class: 'field' }, h('label', { for: 'hm-test-from' }, 'From'), from),
          h('div', { class: 'field' }, h('label', { for: 'hm-test-to' }, 'To'), to)),
        h('div', { class: 'row' }, go), out), null, 'volume marigold');
  }

  // ---------------------------------------------------------------- live card and things seen
  function renderLiveCard() {
    if (!liveCardEl) return;
    const nav = live.nav;
    const body = [];
    if (!live.running) body.push(h('p', { class: 'muted small' }, 'The map shows where they were last.'));
    else if (nav && nav.state === 'guiding') {
      body.push(h('p', { class: 'small' }, h('strong', {}, `Guiding to the ${nav.goal}`.replace('the my ', 'my ')),
        nav.started ? `: about ${nav.steps_left} steps left. The green line is the way still to go.` : ': waiting for them to say ready.'));
    } else if (nav) body.push(h('p', { class: 'small' }, `Asking where they are, on the way to the ${nav.goal || 'place they asked for'}.`));
    else body.push(h('p', { class: 'small' }, data.current_room ? `In the ${data.current_room}. No directions right now.`.replace('the my', 'my').replace('the My', 'my') : 'Room not known right now.'));
    const objs = (live.objects || []).slice(0, 6);
    body.push(objs.length ? h('div', { class: 'list' }, objs.map((o) => h('button', { class: 'list-item homemap-room', type: 'button',
      onclick: () => { selected = { kind: 'object', key: o.name }; renderSide(); } },
      h('div', { class: 'main-text' }, h('div', { class: 'title' }, cap(o.name)),
        h('div', { class: 'meta' }, `${o.room === 'Unassigned' ? 'Room not known' : o.room}, ${ago(o.last_seen)}`)))))
      : h('p', { class: 'muted small' }, 'No things seen yet.'));
    liveCardEl.replaceChildren(section('Live', live.running ? 'Updates every few seconds' : 'Sense is off', h('div', { class: 'stack' }, body), null, 'now marigold'));
  }

  function objectCard() {
    const o = (live.objects || []).find((x) => x.name === selected.key);
    if (!o) { selected = null; return selectedCard(); }
    return section(cap(o.name), `Last seen ${ago(o.last_seen)}${o.room !== 'Unassigned' ? ` in the ${o.room}` : ''}`,
      h('div', { class: 'stack' },
        o.history && o.history.length ? h('ul', { class: 'homemap-history small' }, o.history.map((e) => h('li', {},
          `${dateTime(e.ts)}: ${String(e.event || 'seen').toLowerCase().replace(/_/g, ' ')}${e.zone ? `, ${forGuardian(e.zone)}` : ''}`)))
          : h('p', { class: 'muted small' }, 'No earlier sightings saved.'),
        h('p', { class: 'muted small' }, 'Orange dots on the house show where Sense last saw things. The Things button hides them.')));
  }

  // ---------------------------------------------------------------- a whole new plan (from a picture)
  function useNewMap(fresh) {
    data = fresh;
    draft = clone(data.layout);
    undoStack = []; redoStack = []; lastSnap = JSON.stringify(draft);
    try { localStorage.removeItem(DRAFT_KEY); } catch (e) { /* ignore */ }
    live = { nav: data.nav || null, objects: data.objects || [], running: !!data.running };
    selected = null; testRoute = null; testCardEl = null; vbFixed = null;
    if (viewer) { viewer.dispose(); viewer = null; }
    render();
    const main = document.getElementById('main');
    if (main) main.scrollTo(0, 0);
    window.scrollTo(0, 0);
  }

  function startImport() {
    if (dirty()) { toast('Save or discard your changes first.', 'error'); return; }
    openImport({ onDone: useNewMap });
  }

  function plansCard() {
    const ps = data.plans || [];
    return section('Floor plans', data.plan_from_picture ? 'In use: made from a picture' : 'In use: the original floor plan',
      h('div', { class: 'stack' },
        h('p', { class: 'muted small' }, 'Sense finds the rooms, doors and walking routes in a photo or scan.'),
        h('div', { class: 'row' }, h('button', { class: 'btn sm', type: 'button', id: 'hm-new-from-picture', onclick: startImport },
          icon('image', 'sm'), 'Upload a floor plan')),
        ps.length ? h('div', { class: 'list' }, ps.slice(0, 5).map((p) => h('div', { class: 'list-item' },
          h('div', { class: 'main-text' }, h('div', { class: 'title' }, p.original ? 'The original floor plan' : 'A plan from a picture'),
            h('div', { class: 'meta' }, `In use until ${dateTime(p.at)}`)),
          h('button', { class: 'btn ghost sm', type: 'button', onclick: () => restorePlan(p) }, icon('history', 'sm'), 'Go back to it')))) : null), null, 'image blush');
  }

  async function restorePlan(p) {
    const ok = await confirmDialog({ heading: 'Go back to this floor plan?',
      text: 'Sense will use this plan and its map again. The one in use now is kept here too.', confirmLabel: 'Go back' });
    if (!ok) return;
    let fresh;
    try { fresh = await api.post('/api/homemap/plan_restore', { id: p.id }); } catch (e) { toast(e.message, 'error'); return; }
    useNewMap(fresh);
    toast('Back to the earlier floor plan.', 'ok');
  }

  // ---------------------------------------------------------------- earlier maps
  function versionsCard() {
    const vs = data.versions || [];
    return section('Earlier maps', 'Each save keeps the map before it',
      vs.length ? h('div', { class: 'list' }, vs.slice(0, 8).map((v) => h('div', { class: 'list-item' },
        h('div', { class: 'main-text' }, h('div', { class: 'title' }, dateTime(v.at)), h('div', { class: 'meta' }, ago(v.at))),
        h('button', { class: 'btn ghost sm', type: 'button', onclick: () => openVersion(v) }, icon('history', 'sm'), 'Open'))))
        : h('p', { class: 'muted small' }, 'Nothing yet. After you save, the map before it is kept here so you can go back.'), null, 'history sage');
  }

  async function openVersion(v) {
    let r;
    try { r = await api.get(`/api/homemap/versions?id=${encodeURIComponent(v.id)}`); } catch (e) { toast(e.message, 'error'); return; }
    record();
    draft = { ...clone(data.layout), hazards: [], background: null, measured: {}, ...r.layout };
    ensureMeta();
    selected = null;
    changed(true);
    toast(`Opened the map saved ${dateTime(v.at)}. Press Save map to go back to it, or Undo.`, '');
  }

  // ---------------------------------------------------------------- floor plan picture
  function backgroundCard() {
    const bg = draft.background && data.has_background ? draft.background : null;
    const file = h('input', { type: 'file', accept: 'image/*', id: 'hm-bg-file', class: 'hidden' });
    file.addEventListener('change', () => { if (file.files[0]) uploadBg(file.files[0]); });
    const pick = h('button', { class: 'btn sm', type: 'button', onclick: () => file.click() }, icon('image', 'sm'),
      bg ? 'Change picture' : 'Add a picture');
    if (!bg) {
      return section('Picture to trace', 'Lies under the map while you draw', h('div', { class: 'stack' },
        h('p', { class: 'muted small' }, 'Add a photo of a floor plan and line the rooms up on it.'),
        file, h('div', { class: 'row' }, pick)), null, 'image marigold');
    }
    const aspect = bg.h / bg.w;
    const opacity = h('input', { type: 'range', min: '5', max: '100', value: String(Math.round(bg.opacity * 100)), id: 'hm-bg-op', class: 'homemap-range' });
    opacity.addEventListener('input', () => { bg.opacity = Number(opacity.value) / 100; drawEditor(); });
    opacity.addEventListener('change', () => changed());
    const size = h('input', { type: 'number', class: 'input', id: 'hm-bg-w', min: '1', max: '400', step: '0.5', value: String(Math.round(bg.w * 2) / 2) });
    size.addEventListener('change', () => { const w = Math.min(400, Math.max(1, parseFloat(size.value) || bg.w)); bg.w = w; bg.h = Math.round(w * aspect * 100) / 100; vbFixed = null; changed(); });
    const move = h('button', { class: 'chip', type: 'button', 'aria-pressed': String(moveBg), onclick: () => { moveBg = !moveBg; drawEditor(); renderSide(); } },
      moveBg ? 'Done moving' : 'Move picture');
    const remove = h('button', { class: 'btn ghost sm', type: 'button', onclick: removeBg }, icon('trash', 'sm'), 'Remove');
    return section('Picture to trace', 'Lies under the map while you draw', h('div', { class: 'stack' },
      h('div', { class: 'grid cols-2 homemap-fields' },
        h('div', { class: 'field' }, h('label', { for: 'hm-bg-op' }, 'How see-through'), opacity),
        h('div', { class: 'field' }, h('label', { for: 'hm-bg-w' }, 'Width (steps)'), size)),
      h('p', { class: 'muted small' }, 'Make the picture’s rooms the same size as the map’s, then drag rooms and walls onto the lines.'),
      file, h('div', { class: 'row' }, move, pick, remove)), null, 'image marigold');
  }

  async function uploadBg(f) {
    if (!/^image\//.test(f.type)) { toast('Pick a picture (JPEG or PNG).', 'error'); return; }
    const url = URL.createObjectURL(f);
    let img;
    try {
      img = await new Promise((ok, bad) => { const i = new Image(); i.onload = () => ok(i); i.onerror = bad; i.src = url; });
    } catch (e) { URL.revokeObjectURL(url); toast('That picture could not be opened.', 'error'); return; }
    const k = Math.min(1, 1600 / Math.max(img.naturalWidth, img.naturalHeight));
    const c = document.createElement('canvas');
    c.width = Math.round(img.naturalWidth * k); c.height = Math.round(img.naturalHeight * k);
    const ctx = c.getContext('2d');
    ctx.fillStyle = '#fff'; ctx.fillRect(0, 0, c.width, c.height);
    ctx.drawImage(img, 0, 0, c.width, c.height);
    URL.revokeObjectURL(url);
    let res;
    try { res = await api.post('/api/homemap/background', { image: c.toDataURL('image/jpeg', 0.82) }); } catch (e) { toast(e.message, 'error'); return; }
    let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
    for (const r of Object.values(draft.rooms)) {
      minX = Math.min(minX, r.x); maxX = Math.max(maxX, r.x + r.w); minY = Math.min(minY, r.y); maxY = Math.max(maxY, r.y + r.h);
    }
    const w = Math.round((maxX - minX + 2) * 2) / 2, hh = Math.round(w * (c.height / c.width) * 100) / 100;
    draft.background = { x: minX - 1, y: Math.round(((minY + maxY) / 2 - hh / 2) * 4) / 4, w, h: hh, opacity: 0.35, version: res.version };
    data.has_background = true;
    vbFixed = null;
    changed(true);
    toast('Picture added under the map. Line it up, then press Save map.', 'ok');
  }

  async function removeBg() {
    try { await api.post('/api/homemap/background', { image: null }); } catch (e) { toast(e.message, 'error'); return; }
    draft.background = null;
    data.has_background = false;
    moveBg = false;
    changed(true);
  }

  function onKey(e) {
    if (!selected || !['room', 'item', 'hazard'].includes(selected.kind)) return;
    const d = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1] }[e.key];
    if (!d) return;
    e.preventDefault();
    const q = SNAP;
    if (selected.kind === 'room') {
      const r = draft.rooms[selected.key];
      if (e.shiftKey) { r.w = Math.max(1, r.w + d[0] * q); r.h = Math.max(1, r.h + d[1] * q); } else {
        r.x += d[0] * q; r.y += d[1] * q;
        for (const i of data.items.filter((x) => x.room_key === selected.key)) {
          draft.items[i.key].x += d[0] * q; draft.items[i.key].y += d[1] * q;
        }
      }
    } else if (selected.kind === 'hazard') {
      const hz = draft.hazards[selected.key];
      const x = hz.x + d[0] * 0.25, y = hz.y + d[1] * 0.25;
      if (roomAt(draft, x, y)) { hz.x = x; hz.y = y; }
    } else {
      const it = draft.items[selected.key];
      if (e.shiftKey) { it.w = Math.max(0.25, it.w + d[0] * 0.25); it.d = Math.max(0.25, it.d + d[1] * 0.25); } else {
        it.x += d[0] * 0.25; it.y += d[1] * 0.25;
      }
    }
    drawEditor();
    renderSide();
    renderStatus();
    keepDraft();
    svgEl.focus({ preventScroll: true });
  }

  // ---------------------------------------------------------------- walking paths
  function nextPathId() {
    const used = new Set([...spotsFor(data, draft).map((sp) => sp.id), ...(draft.paths || []).map((p) => p.to)]);
    let n = 1;
    while (used.has(`path_${n}`)) n++;
    return `path_${n}`;
  }

  function askPath(fromId, target) {
    const spots = spotsFor(data, draft);
    const A = spots.find((sp) => sp.id === fromId);
    const B = target.spot ? spots.find((sp) => sp.id === target.spot) : null;
    const tx = B ? B.x : target.x, ty = B ? B.y : target.y;
    const toRoom = B ? B.room_key : roomAt(draft, tx, ty);
    const dx = tx - A.x, dy = ty - A.y;
    const dist = Math.hypot(dx, dy);
    if (dist < 0.4) return;
    const deg = ((Math.round(((Math.atan2(dx, dy) * 180) / Math.PI) / 45) * 45) % 360 + 360) % 360;
    const dir = h('select', { class: 'input', id: 'hm-path-dir' }, DIRS.map(([n]) => h('option', { value: n }, cap(DIR_WORDS[n]))));
    dir.value = DIRS.find((d) => d[1] === deg)[0];
    const steps = h('input', { class: 'input', id: 'hm-path-steps', type: 'number', min: '0.5', max: '60', step: '0.5',
      value: String(Math.max(0.5, Math.round(dist * 2) / 2)) });
    const toName = B ? B.label : `a new point${toRoom ? ` in the ${data.rooms.find((r) => r.key === toRoom).name}` : ''}`;
    const preview = h('p', { class: 'homemap-preview small' });
    const err = h('p', { class: 'small homemap-note', role: 'alert' });
    const crossing = !A.door && !(B && B.door) && toRoom && A.room_key && toRoom !== A.room_key;
    if (!toRoom) err.textContent = 'That point is outside every room. Draw paths inside the home.';
    else if (crossing) err.textContent = 'This path goes from one room into another without a door. Start or end it at a door (the dark marks in the walls).';
    else if ((draft.paths || []).some((p) => [p.from, p.to].sort().join('|') === [fromId, B ? B.id : ''].sort().join('|'))
      || (B && data.walks.some((w) => w.key === [fromId, B.id].sort().join('|')))) err.textContent = 'There is already a path between these two spots. Click it to change its steps.';
    const say = () => {
      const n = parseFloat(steps.value) || 0;
      preview.textContent = `Sense can now guide them from ${spotName(A.label)} ${n} step${n === 1 ? '' : 's'} ${DIR_WORDS[dir.value]} to ${toName}, and back the same way.`;
    };
    dir.addEventListener('change', say);
    steps.addEventListener('input', say);
    say();
    const ok = h('button', { class: 'btn primary', type: 'button', disabled: !!err.textContent, onclick: () => {
      const n = Math.min(60, Math.max(0.5, snap(parseFloat(steps.value) || 0)));
      draft.paths = draft.paths || [];
      draft.paths.push({ from: fromId, to: B ? B.id : nextPathId(), dir: dir.value, steps: n });
      selected = { kind: 'walk', key: [fromId, draft.paths[draft.paths.length - 1].to].sort().join('|') };
      m.close();
      changed();
      toast('Path added. Save the map and Sense uses it for directions.', 'ok');
    } }, 'Add path');
    const m = modal({
      heading: 'New walking path',
      body: [
        h('p', { class: 'small' }, `From ${spotName(A.label)} to ${toName}.`),
        h('div', { class: 'grid cols-2 homemap-fields' },
          h('div', { class: 'field' }, h('label', { for: 'hm-path-dir' }, 'Which way?'), dir),
          h('div', { class: 'field' }, h('label', { for: 'hm-path-steps' }, 'How many of their steps?'), steps)),
        h('p', { class: 'muted small' }, 'Walk it and count their steps if you can. Directions are said in these steps.'),
        preview, err],
      actions: [h('button', { class: 'btn ghost', type: 'button', onclick: () => m.close() }, 'Cancel'), ok],
    });
  }

  function removePath(index) {
    const gone = draft.paths[index];
    draft.paths.splice(index, 1);
    // paths that started from the removed new point go too
    if (/^path_\d+$/.test(gone.to) && !data.walks.some((w) => w.source !== 'drawn' && (w.a === gone.to || w.b === gone.to))) {
      for (let i = draft.paths.length - 1; i >= 0; i--) if (draft.paths[i].from === gone.to || draft.paths[i].to === gone.to) removePath(i);
    }
    selected = null;
    changed();
  }

  function walkCard() {
    const w = walksFor(data, draft).find((x) => x.key === selected.key);
    if (!w) { selected = null; return selectedCard(); }
    const at = Object.fromEntries(spotsFor(data, draft).map((sp) => [sp.id, sp]));
    const A = at[w.a], B = at[w.b];
    const onSteps = (v) => {
      const n = Math.min(60, Math.max(0.5, snap(v)));
      if (w.source === 'drawn') draft.paths[w.index].steps = n;
      else { draft.steps = draft.steps || {}; if (n === w.plan_steps) delete draft.steps[w.key]; else draft.steps[w.key] = n; }
      changed();
    };
    const changedSteps = w.source !== 'drawn' && (draft.steps || {})[w.key] !== undefined;
    return section('Walking path', `From ${A ? A.label : w.a} to ${B ? B.label : w.b}`,
      h('div', { class: 'stack' },
        h('p', { class: 'small' }, `${stepsWord(w.steps)} ${DIR_WORDS[w.dir]}, and back the same way.`,
          w.source === 'drawn' ? ' You drew this path.' : w.source === 'thing' ? ' To a moved or added thing.' : ' From the floor plan.'),
        numberField('hm-walk-steps', 'Steps (their own)', w.steps, onSteps, 0.5, 0.5),
        h('div', { class: 'row' },
          changedSteps ? h('button', { class: 'btn sm', type: 'button', onclick: () => { delete draft.steps[w.key]; changed(); } },
            icon('refresh', 'sm'), `Back to ${stepsWord(w.plan_steps)}`) : null,
          w.source === 'drawn' ? h('button', { class: 'btn danger sm', type: 'button', onclick: () => removePath(w.index) },
            icon('trash', 'sm'), 'Remove path') : null)));
  }

  // ---------------------------------------------------------------- "did it really move?"
  // A moved thing on the map is only a drawing until we know how to walk to it. These
  // questions turn it into directions: from which walking spot, which way, how many steps.
  // The walking questions: from which spot, which way, how many steps. Filled in from the map.
  // Points steps can be measured from, besides Sense's walking spots: the room's corners,
  // its doors (a little inside), and its centre. "0 steps" then means right at that point.
  function roomPoints(rk) {
    const r = draft.rooms[rk];
    const room = data.rooms.find((x) => x.key === rk);
    if (!r || !room) return [];
    const nm = room.name.toLowerCase().startsWith('my ') ? room.name : `the ${room.name}`;
    const inset = 0.5;
    const pts = [
      { label: `the centre of ${nm}`, x: r.x + r.w / 2, y: r.y + r.h / 2 },
      { label: `the up-left corner of ${nm}`, x: r.x + inset, y: r.y + r.h - inset },
      { label: `the up-right corner of ${nm}`, x: r.x + r.w - inset, y: r.y + r.h - inset },
      { label: `the down-left corner of ${nm}`, x: r.x + inset, y: r.y + inset },
      { label: `the down-right corner of ${nm}`, x: r.x + r.w - inset, y: r.y + inset },
    ];
    for (const d of doorsFor(data, draft)) {
      const onThis = d.wall === 'y' ? (Math.abs(d.x - r.x) < 0.05 || Math.abs(d.x - r.x - r.w) < 0.05) && d.y > r.y && d.y < r.y + r.h
        : (Math.abs(d.y - r.y) < 0.05 || Math.abs(d.y - r.y - r.h) < 0.05) && d.x > r.x && d.x < r.x + r.w;
      if (!onThis) continue;
      const cx = r.x + r.w / 2, cy = r.y + r.h / 2;
      const x = d.wall === 'y' ? d.x + Math.sign(cx - d.x) * 0.75 : d.x;
      const y = d.wall === 'x' ? d.y + Math.sign(cy - d.y) * 0.75 : d.y;
      pts.push({ label: `just inside ${d.name.toLowerCase().startsWith('main') ? 'the ' : 'the '}${d.name}`.replace('the my ', 'my '), x, y });
    }
    return pts.map((pt, i) => ({ ...pt, id: `pt:${i}`, kind: 'point' }));
  }

  // The walking questions: measured from where, which way, how many steps. Filled in from the map.
  function walkForm(it, roomKey, name) {
    const from = h('select', { class: 'input', id: 'hm-from' });
    const dir = h('select', { class: 'input', id: 'hm-dir' }, DIRS.map(([n]) => h('option', { value: n }, cap(DIR_WORDS[n]))));
    const steps = h('input', { class: 'input', id: 'hm-steps', type: 'number', min: '0', max: '30', step: '0.5' });
    const preview = h('p', { class: 'homemap-preview small' });
    let list = [];
    let rk = roomKey;
    const ref = () => list.find((c) => c.id === from.value);
    function setRoom(k) {
      rk = k;
      const dist = (p) => Math.hypot(p.x - it.x, p.y - it.y);
      const spots = data.spots.filter((sp) => sp.room_key === k && !sp.door && !sp.moved)
        .map((sp) => ({ id: sp.id, kind: 'spot', x: sp.x, y: sp.y, label: spotName(sp.label) }));
      list = [...spots, ...(spots.length ? roomPoints(k) : [])].map((p) => ({ ...p, d: dist(p) }));
      const opt = (p) => h('option', { value: p.id }, `${cap(p.label)} (${stepsWord(Math.round(p.d * 2) / 2)} away)`);
      from.replaceChildren(
        h('optgroup', { label: 'Sense’s walking spots' }, list.filter((p) => p.kind === 'spot').sort((x, y) => x.d - y.d).map(opt)),
        h('optgroup', { label: 'Corners, doors and the centre' }, list.filter((p) => p.kind === 'point').map(opt)));
      if (spots.length) { from.value = list.filter((p) => p.kind === 'spot').sort((x, y) => x.d - y.d)[0].id; fill(); }
      return spots.length > 0;
    }
    function fill() {
      const w = walkTo(ref(), it.x, it.y);
      dir.value = w.dir;
      steps.value = String(w.steps);
      say();
    }
    function say() {
      if (!list.length) { preview.textContent = ''; return; }
      const r = ref();
      const n = parseFloat(steps.value) || 0;
      const nm = typeof name === 'function' ? name() : name;
      preview.textContent = n > 0
        ? `Sense will guide them to ${r.label}, then ${n} step${n === 1 ? '' : 's'} ${DIR_WORDS[dir.value]}, `
          + `and say the ${nm} is in front of them.`
        : `Sense will guide them to ${r.label} and say the ${nm} is right there, ${DIR_WORDS[dir.value]} of them on the map.`;
      if (r.kind === 'point') preview.textContent += ' Sense adds a short walking path to that point for this.';
    }
    from.addEventListener('change', fill);
    dir.addEventListener('change', say);
    steps.addEventListener('input', say);
    const el = h('div', { class: 'stack' },
      h('div', { class: 'field' }, h('label', { for: 'hm-from' }, 'Count the steps from where?'), from,
        h('span', { class: 'help' }, 'A walking spot, a corner of the room, a door, or the centre.')),
      h('div', { class: 'grid cols-2 homemap-fields' },
        h('div', { class: 'field' }, h('label', { for: 'hm-dir' }, 'Which way from there?'), dir),
        h('div', { class: 'field' }, h('label', { for: 'hm-steps' }, 'How many of their steps?'), steps)),
      h('p', { class: 'muted small' }, 'Count the steps if you can: Sense gives directions in their own steps. ',
        '0 means it is within reach of the place you count from.'),
      preview);
    setRoom(roomKey);
    return {
      el, setRoom, say, fill,
      value() {
        const r = ref();
        return { ref: r, roomKey: rk, dir: dir.value, steps: Math.min(30, Math.max(0, snap(parseFloat(steps.value) || 0))),
          spot: { x: r.x, y: r.y } };
      },
    };
  }

  // The walking spot to count from: the one chosen, or a new path to the corner / door / centre.
  function fromSpot(v) {
    if (v.ref.kind === 'spot') return v.ref.id;
    const spots = data.spots.filter((sp) => sp.room_key === v.roomKey && !sp.door && !sp.moved);
    const near = spots.map((sp) => ({ sp, d: Math.hypot(sp.x - v.ref.x, sp.y - v.ref.y) })).sort((a, b) => a.d - b.d)[0];
    if (near.d < 0.75) return near.sp.id;
    const w = walkTo(near.sp, v.ref.x, v.ref.y);
    const id = nextPathId();
    draft.paths = draft.paths || [];
    draft.paths.push({ from: near.sp.id, to: id, dir: w.dir, steps: Math.max(0.5, Math.round(w.dist * 2) / 2),
      name: v.ref.label.replace(/^the /, '') });
    return id;
  }

  // the drawing follows the steps the guardian gave
  function placeBySteps(it, v) {
    const [vx, vy] = vec(dirDeg(v.dir));
    const reach = v.steps > 0 ? v.steps + 0.75 : Math.min(Math.hypot(it.x - v.spot.x, it.y - v.spot.y), 1.5);
    const want = { x: snap(v.spot.x + vx * reach, 0.25), y: snap(v.spot.y + vy * reach, 0.25) };
    if (Math.hypot(want.x - it.x, want.y - it.y) > 0.75) { it.x = want.x; it.y = want.y; }
  }

  const hasSpots = (rk) => data.spots.some((sp) => sp.room_key === rk && !sp.door && !sp.moved);

  // ---------------------------------------------------------------- "did it really move?"
  // A moved thing on the map is only a drawing until we know how to walk to it. These
  // questions turn it into directions: from which walking spot, which way, how many steps.
  function askMove(key, before) {
    const meta = data.items.find((i) => i.key === key);
    const it = draft.items[key];
    const name = meta.name;
    const roomKey = roomAt(draft, it.x, it.y);
    const putBack = () => { it.x = before.x; it.y = before.y; changed(); };
    if (!roomKey) {
      toast(`The ${name} is outside every room, so it was put back. Move a room first if the room is bigger.`, 'error');
      putBack();
      return;
    }
    const room = data.rooms.find((r) => r.key === roomKey);
    if (!hasSpots(roomKey)) { toast(`Sense has no walking spot in ${room.name} yet.`, 'error'); putBack(); return; }
    const isAdded = !!(draft.added || {})[key];
    let answered = false;
    const yes = h('input', { type: 'radio', name: 'hm-moved', id: 'hm-moved-yes', value: 'yes', checked: true });
    const no = h('input', { type: 'radio', name: 'hm-moved', id: 'hm-moved-no', value: 'no' });
    const form = walkForm(it, roomKey, name);
    const radios = isAdded ? null : h('fieldset', { class: 'homemap-radios' },
      h('legend', {}, `Did the ${name} really move in the house?`),
      h('label', { for: 'hm-moved-yes' }, yes, ' Yes, it is in a new place now'),
      h('label', { for: 'hm-moved-no' }, no, ' No, I was only fixing the drawing'));
    for (const r of [yes, no]) r.addEventListener('change', () => form.el.classList.toggle('hidden', no.checked));
    const roomNote = roomKey !== meta.room_key
      ? h('p', { class: 'small homemap-note' }, `It is now in ${room.name} (it was in ${meta.room}).`) : null;
    const m = modal({
      heading: `You moved the ${name}`,
      body: [roomNote, radios, form.el],
      actions: [
        h('button', { class: 'btn ghost', type: 'button', onclick: () => { answered = true; m.close(); putBack(); } }, 'Put it back'),
        h('button', { class: 'btn primary', type: 'button', onclick: () => {
          answered = true;
          if (yes.checked || isAdded) {
            const v = form.value();
            const walk = { from: fromSpot(v), dir: v.dir, steps: v.steps };
            if (isAdded) draft.added[key] = { ...draft.added[key], ...walk };
            else { draft.moved = draft.moved || {}; draft.moved[key] = walk; }
            meta.room_key = roomKey; meta.room = room.name;
            placeBySteps(it, v);
            toast(`Got it. Save the map and Sense will guide them to the ${name} there.`, 'ok');
          }
          m.close();
          changed();
        } }, 'Done'),
      ],
      onClose: () => { if (!answered) putBack(); },
    });
  }

  // ---------------------------------------------------------------- "did the door really move?"
  // An outside door (main gate, balcony) is only drawn: Sense's way to it stays as it is.
  // A room's door is how Sense walks into the room, so a real move needs the new walk in
  // (from a spot outside the room to the door) and out (from the door to a spot inside).
  function askDoor(name, prev) {
    const d = doorsFor(data, draft).find((x) => x.name === name);
    const k = doorKey(name);
    const putBack = () => {
      draft.doors = draft.doors || {};
      if (prev) draft.doors[k] = prev; else delete draft.doors[k];
      changed();
    };
    if (!d) return;
    if (d.outside || !d.door_spot) {
      toast(`Moved the ${name} on the drawing. Sense’s directions to it stay the same.`, 'ok');
      return;
    }
    const r = draft.rooms[d.room_key];
    const cx = r.x + r.w / 2, cy = r.y + r.h / 2;
    const outX = d.wall === 'y' ? d.x - Math.sign(cx - d.x) * 0.75 : d.x;
    const outY = d.wall === 'x' ? d.y - Math.sign(cy - d.y) * 0.75 : d.y;
    const otherKey = roomAt(draft, outX, outY);
    const free = (sp) => !sp.door && !sp.moved && !/^path_/.test(sp.id);
    let outside = data.spots.filter((sp) => free(sp) && sp.room_key === otherKey);
    if (!outside.length) outside = data.spots.filter((sp) => free(sp) && sp.room_key !== d.room_key);
    const insideSpots = data.spots.filter((sp) => free(sp) && sp.room_key === d.room_key);
    if (!outside.length || !insideSpots.length) {
      toast(`Sense has no walking spots on both sides of the ${name}, so it was put back.`, 'error');
      putBack();
      return;
    }
    const dirOf = (ax, ay, bx, by) => {
      const deg = ((Math.round(((Math.atan2(bx - ax, by - ay) * 180) / Math.PI) / 45) * 45) % 360 + 360) % 360;
      return DIRS.find((x) => x[1] === deg)[0];
    };
    const stepsOf = (ax, ay, bx, by) => Math.max(0.5, Math.round(Math.hypot(bx - ax, by - ay) * 2) / 2);
    const leg = (id, labelText, spots, toDoor) => {
      const dist = (sp) => Math.hypot(sp.x - d.x, sp.y - d.y);
      const sorted = spots.slice().sort((a, b) => dist(a) - dist(b));
      const sel = h('select', { class: 'input', id: `hm-door-${id}` },
        sorted.map((sp) => h('option', { value: sp.id }, `${cap(sp.label)} (${stepsWord(Math.round(dist(sp) * 2) / 2)} away)`)));
      const dir = h('select', { class: 'input', id: `hm-door-${id}-dir` }, DIRS.map(([n]) => h('option', { value: n }, cap(DIR_WORDS[n]))));
      const steps = h('input', { class: 'input', id: `hm-door-${id}-steps`, type: 'number', min: '0.5', max: '60', step: '0.5' });
      const fill = () => {
        const sp = sorted.find((x) => x.id === sel.value);
        dir.value = toDoor ? dirOf(sp.x, sp.y, d.x, d.y) : dirOf(d.x, d.y, sp.x, sp.y);
        steps.value = String(stepsOf(sp.x, sp.y, d.x, d.y));
      };
      sel.addEventListener('change', fill);
      fill();
      return {
        el: h('fieldset', { class: 'homemap-leg' }, h('legend', {}, labelText),
          h('div', { class: 'field' }, h('label', { for: `hm-door-${id}` }, toDoor ? 'From which walking spot?' : 'To which walking spot?'), sel),
          h('div', { class: 'grid cols-2 homemap-fields' },
            h('div', { class: 'field' }, h('label', { for: `hm-door-${id}-dir` }, toDoor ? 'Which way to the door?' : 'Which way from the door?'), dir),
            h('div', { class: 'field' }, h('label', { for: `hm-door-${id}-steps` }, 'How many steps?'), steps))),
        value: () => ({ spot: sel.value, dir: dir.value, steps: Math.min(60, Math.max(0.5, snap(parseFloat(steps.value) || 0.5))) }),
      };
    };
    const room = data.rooms.find((x) => x.key === d.room_key);
    const other = otherKey && data.rooms.find((x) => x.key === otherKey);
    const the = (n) => (n.toLowerCase().startsWith('my ') ? n : `the ${n}`);
    const legIn = leg('in', `Walking to the door${other ? ` from ${the(other.name)}` : ''}`, outside, true);
    const legOut = leg('out', `Walking into ${the(room.name)}`, insideSpots, false);
    const yes = h('input', { type: 'radio', name: 'hm-door-moved', id: 'hm-door-yes', checked: true });
    const no = h('input', { type: 'radio', name: 'hm-door-moved', id: 'hm-door-no' });
    const walks = h('div', { class: 'stack' }, legIn.el, legOut.el,
      h('p', { class: 'muted small' }, 'Filled in from the map. Count their steps if you can.'));
    for (const x of [yes, no]) x.addEventListener('change', () => walks.classList.toggle('hidden', no.checked));
    let answered = false;
    const m = modal({
      heading: `You moved the ${name}`,
      body: [h('fieldset', { class: 'homemap-radios' },
        h('legend', {}, `Is the ${name} really in a new place?`),
        h('label', { for: 'hm-door-yes' }, yes, ' Yes, the door is there now'),
        h('label', { for: 'hm-door-no' }, no, ' No, I was only fixing the drawing')), walks],
      actions: [
        h('button', { class: 'btn ghost', type: 'button', onclick: () => { answered = true; m.close(); putBack(); } }, 'Put it back'),
        h('button', { class: 'btn primary', type: 'button', onclick: () => {
          answered = true;
          if (yes.checked) {
            const a = legIn.value(), b = legOut.value();
            draft.door_walks = draft.door_walks || {};
            draft.door_walks[d.room_key] = { in: { from: a.spot, dir: a.dir, steps: a.steps },
              out: { to: b.spot, dir: b.dir, steps: b.steps } };
            toast(`Got it. Save the map and Sense will walk them through the ${name} in its new place.`, 'ok');
          }
          m.close();
          changed();
        } }, 'Done'),
      ],
      onClose: () => { if (!answered) putBack(); },
    });
  }

  function doorsCard() {
    const moved = Object.keys(draft.doors || {});
    if (!moved.length) return null;
    const all = doorsFor(data, draft);
    const label = (id) => (data.spots.find((sp) => sp.id === id) || { label: id }).label;
    return section('Moved doors', 'Where the doors are now',
      h('div', { class: 'list' }, moved.map((k) => {
        const d = all.find((x) => doorKey(x.name) === k);
        const dw = d && (draft.door_walks || {})[d.room_key];
        return h('div', { class: 'list-item' },
          h('div', { class: 'main-text' }, h('div', { class: 'title' }, cap(d ? d.name : k)),
            h('div', { class: 'meta' }, dw
              ? `Walk in from ${label(dw.in.from)}: ${stepsWord(dw.in.steps)} ${DIR_WORDS[dw.in.dir]}`
              : 'Only the drawing moved; directions are as before')),
          h('button', { class: 'btn ghost sm', type: 'button', 'aria-label': `Put the ${d ? d.name : k} back`,
            onclick: () => { delete draft.doors[k]; if (d && draft.door_walks) delete draft.door_walks[d.room_key]; changed(); } },
          icon('x', 'sm'), 'Undo'));
      })), null, 'edit blush');
  }

  // ---------------------------------------------------------------- add an object (or a copy of one)
  const KINDS = [
    ['sofa', 'Sofa', [2.0, 0.9, 0.8]], ['chair', 'Chair', [0.5, 0.5, 0.9]], ['table', 'Table', [1.2, 0.7, 0.75]],
    ['bed', 'Bed', [2.0, 1.6, 0.5]], ['cupboard', 'Cupboard or almirah', [1.2, 0.6, 2.0]], ['fridge', 'Fridge', [0.7, 0.7, 1.7]],
    ['tv', 'TV or TV unit', [1.6, 0.45, 0.6]], ['shelf', 'Shelf or rack', [1.0, 0.4, 1.8]], ['other', 'Something else', [0.8, 0.6, 0.8]],
  ];
  const keyOf = (n) => String(n || '').toLowerCase().replace(/[’`]/g, "'").replace(/[^a-z0-9' ]+/g, ' ')
    .replace(/\s+/g, ' ').trim().replace(/^(?:the|a|an|our) /, '');

  function askAdd(copyOf) {
    const src = copyOf ? data.items.find((i) => i.key === copyOf) : null;
    const srcIt = src ? draft.items[copyOf] : null;
    const taken = new Set([...data.items.map((i) => i.key), ...data.rooms.map((r) => r.key)]);
    let defName = src ? `second ${src.name}` : '';
    for (let n = 3; src && taken.has(keyOf(defName)); n++) defName = `${['', '', 'second', 'third'][n] || `number ${n}`} ${src.name}`;
    const nameIn = h('input', { class: 'input', id: 'hm-add-name', maxlength: '40', value: defName, autocomplete: 'off',
      placeholder: 'e.g. guest sofa, study chair' });
    const kind = h('select', { class: 'input', id: 'hm-add-kind' }, KINDS.map(([k, t]) => h('option', { value: k }, t)));
    kind.value = 'other';
    const roomSel = h('select', { class: 'input', id: 'hm-add-room' },
      data.rooms.filter((r) => hasSpots(r.key)).map((r) => h('option', { value: r.key }, cap(r.name))));
    const s = draft.step_m;
    let it;
    if (src) {
      it = { ...clone(srcIt) };
      roomSel.value = src.room_key;
      const r = draft.rooms[src.room_key];
      // next to the original, inside the room
      it.x = Math.min(Math.max(srcIt.x + Math.max(srcIt.w, 1) + 0.5, r.x + it.w / 2), r.x + r.w - it.w / 2);
      if (Math.abs(it.x - srcIt.x) < 0.5) it.y = Math.min(Math.max(srcIt.y - Math.max(srcIt.d, 1) - 0.5, r.y + it.d / 2), r.y + r.h - it.d / 2);
    } else {
      it = { x: 0, y: 0, w: 1, d: 1, h_m: 0.8 };
    }
    function centre() {
      const r = draft.rooms[roomSel.value];
      it.x = snap(r.x + r.w / 2, 0.25); it.y = snap(r.y + r.h / 2, 0.25);
    }
    function sizeFromKind() {
      const [, , [l, sh, hm]] = KINDS.find((k) => k[0] === kind.value);
      it.w = Math.round((l / s) * 100) / 100; it.d = Math.round((sh / s) * 100) / 100; it.h_m = hm;
    }
    if (!src) {
      const guess = () => { const n = keyOf(nameIn.value); const k = KINDS.find(([kk]) => n.includes(kk)); if (k) kind.value = k[0]; };
      nameIn.addEventListener('input', () => { guess(); sizeFromKind(); form.say(); });
      kind.addEventListener('change', sizeFromKind);
      sizeFromKind();
      centre();
    }
    const label = () => keyOf(nameIn.value) || 'new thing';
    const form = walkForm(it, roomSel.value, label);
    roomSel.addEventListener('change', () => { centre(); form.setRoom(roomSel.value); });
    const err = h('p', { class: 'small homemap-note', role: 'alert' });
    const m = modal({
      heading: src ? `Add another ${src.name}` : 'Add a thing',
      body: [
        h('div', { class: 'field' }, h('label', { for: 'hm-add-name' }, 'What is it called?'), nameIn,
          h('span', { class: 'help' }, 'The name they will say, like “take me to the guest sofa”.')),
        src ? null : h('div', { class: 'grid cols-2 homemap-fields' },
          h('div', { class: 'field' }, h('label', { for: 'hm-add-kind' }, 'What kind of thing?'), kind),
          h('div', { class: 'field' }, h('label', { for: 'hm-add-room' }, 'Which room?'), roomSel)),
        src ? h('p', { class: 'muted small' }, `Same size as the ${src.name}. It goes next to it in ${src.room}; drag it to where it really is afterwards.`) : null,
        form.el, err],
      actions: [
        h('button', { class: 'btn ghost', type: 'button', onclick: () => m.close() }, 'Cancel'),
        h('button', { class: 'btn primary', type: 'button', onclick: () => {
          const key = keyOf(nameIn.value);
          if (!/^[a-z0-9][a-z0-9' ]{1,38}[a-z0-9']$/.test(key)) { err.textContent = 'Give it a name of 3 to 40 letters, like “guest sofa”.'; return; }
          if (taken.has(key)) { err.textContent = `There is already a ${key}. Pick another name.`; return; }
          const v = form.value();
          const roomKey = roomSel.value;
          const room = data.rooms.find((r) => r.key === roomKey);
          draft.added = draft.added || {};
          draft.added[key] = { from: fromSpot(v), dir: v.dir, steps: v.steps };
          if (src) draft.added[key].like = src.key;
          placeBySteps(it, v);
          draft.items[key] = { x: it.x, y: it.y, w: it.w, d: it.d, h_m: it.h_m };
          data.items.push({ key, name: key, added: true, room: room.name, room_key: roomKey, stand: [v.spot.x, v.spot.y] });
          selected = { kind: 'item', key };
          m.close();
          changed();
          toast(`Added the ${key}. Save the map and Sense can guide them to it.`, 'ok');
        } }, src ? 'Add copy' : 'Add'),
      ],
    });
    if (!src) form.setRoom(roomSel.value);
  }

  function removeAdded(key) {
    delete draft.added[key];
    delete draft.items[key];
    data.items = data.items.filter((i) => i.key !== key);
    if (selected && selected.key === key) selected = null;
    changed();
  }

  function wallsCard() {
    const seen = new Set();
    const pairs = touchingPairs(draft).filter((p) => { const k = joinKey(p.a, p.b); if (seen.has(k)) return false; seen.add(k); return true; });
    if (!pairs.length) return null;
    const name = (k) => cap(data.rooms.find((r) => r.key === k).name);
    return section('Where rooms meet', 'One wall between them, or two side by side',
      h('div', { class: 'list' }, pairs.map((p) => {
        const k = joinKey(p.a, p.b);
        const cur = (draft.joins || {})[k] || 'shared';
        const btn = (v, t) => h('button', { type: 'button', 'aria-pressed': String(cur === v), onclick: () => {
          draft.joins = draft.joins || {}; draft.joins[k] = v; changed();
        } }, t);
        return h('div', { class: 'list-item' },
          h('div', { class: 'main-text' }, h('div', { class: 'title' }, `${name(p.a)} and ${name(p.b)}`)),
          h('div', { class: 'segmented', role: 'group', 'aria-label': `Wall between ${name(p.a)} and ${name(p.b)}` },
            btn('shared', 'One wall'), btn('side', 'Side by side')));
      })), null, 'home blush');
  }

  function addedCard() {
    const added = Object.entries(draft.added || {});
    if (!added.length) return null;
    const label = (id) => (spotsFor(data, draft).find((sp) => sp.id === id) || { label: id }).label;
    return section('Things you added', 'They can ask Sense for these by name',
      h('div', { class: 'list' }, added.map(([key, a]) => h('div', { class: 'list-item' },
        h('div', { class: 'main-text' }, h('div', { class: 'title' }, cap(key)),
          h('div', { class: 'meta' }, (a.like ? `A copy of the ${a.like}, ` : '') + (a.steps > 0
            ? `from ${spotName(label(a.from))}, ${stepsWord(a.steps)} ${DIR_WORDS[a.dir]}`
            : `within reach of ${spotName(label(a.from))}`))),
        h('button', { class: 'btn ghost sm', type: 'button', 'aria-label': `Remove the ${key}`, onclick: () => removeAdded(key) },
          icon('trash', 'sm'), 'Remove')))), null, 'box marigold');
  }

  function movedCard() {
    const moved = Object.entries(draft.moved || {});
    if (!moved.length) return null;
    const label = (id) => (spotsFor(data, draft).find((sp) => sp.id === id) || { label: id }).label;
    return section('Moved things', 'Sense’s directions go to the new places',
      h('div', { class: 'list' }, moved.map(([key, mv]) => {
        const meta = data.items.find((i) => i.key === key);
        return h('div', { class: 'list-item' },
          h('div', { class: 'main-text' }, h('div', { class: 'title' }, cap(meta ? meta.name : key)),
            h('div', { class: 'meta' }, mv.steps > 0
              ? `From ${spotName(label(mv.from))}, ${stepsWord(mv.steps)} ${DIR_WORDS[mv.dir]}`
              : `Within reach of ${spotName(label(mv.from))}`)),
          h('button', { class: 'btn ghost sm', type: 'button', 'aria-label': `Forget the move of the ${meta ? meta.name : key}`,
            onclick: () => { delete draft.moved[key]; changed(); } }, icon('x', 'sm'), 'Undo'));
      })), null, 'edit sage');
  }

  // ---------------------------------------------------------------- side panel
  function numberField(id, labelText, value, onChange, step = 0.5, min = null) {
    const inp = h('input', { class: 'input', id, type: 'number', step: String(step), value: String(Math.round(value * 100) / 100),
      min: min === null ? null : String(min) });
    inp.addEventListener('change', () => {
      const v = parseFloat(inp.value);
      if (Number.isFinite(v)) onChange(v);
    });
    return h('div', { class: 'field' }, h('label', { for: id }, labelText), inp);
  }

  function changed(refit = false) {
    if (refit) vbFixed = null;
    keepDraft();
    if (mode === 'edit') drawEditor(); else draw3d();
    renderSide();
    renderStatus();
  }

  function selectedCard() {
    if (selected && selected.kind === 'walk') return walkCard();
    if (selected && selected.kind === 'object') return objectCard();
    if (selected && selected.kind === 'hazard') {
      const hz = (draft.hazards || [])[selected.key];
      if (!hz) { selected = null; return selectedCard(); }
      return section(hazardLabel(hz), 'Hazard', h('div', { class: 'stack' },
        h('p', { class: 'small' }, `Sense says “Careful: ${hazardWords(hz)} on the way.” on routes that pass close by.`),
        h('div', { class: 'row' },
          h('button', { class: 'btn sm', type: 'button', onclick: () => askHazard(selected.key) }, icon('edit', 'sm'), 'Change'),
          h('button', { class: 'btn danger sm', type: 'button', onclick: () => removeHazard(selected.key) }, icon('trash', 'sm'), 'Remove'))));
    }
    if (!selected) {
      return section('Nothing selected', null,
        h('p', { class: 'muted small' }, mode === 'view' ? 'Tap a room or a thing in the house.' : 'Click a room or a thing on the plan.'), null, 'eye sage');
    }
    const s = draft.step_m;
    if (selected.kind === 'room') {
      const meta = data.rooms.find((r) => r.key === selected.key);
      const r = draft.rooms[selected.key];
      const things = data.items.filter((i) => i.room_key === selected.key).map((i) => i.name);
      return section(cap(meta.name), `${metres(r.w, s)} × ${metres(r.h, s)}, or ${Math.round(r.w)} × ${Math.round(r.h)} steps`,
        h('div', { class: 'stack' },
          mode === 'edit' ? h('div', { class: 'grid cols-2 homemap-fields' },
            numberField('hm-w', 'Width (steps)', r.w, (v) => { r.w = Math.max(1, v); changed(); }, 0.5, 1),
            numberField('hm-h', 'Depth (steps)', r.h, (v) => { r.h = Math.max(1, v); changed(); }, 0.5, 1),
            numberField('hm-x', 'Left edge', r.x, (v) => { r.x = v; changed(); }),
            numberField('hm-y', 'Bottom edge', r.y, (v) => { r.y = v; changed(); })) : null,
          h('p', { class: 'small' }, things.length ? `In it: ${things.join(', ')}.` : 'Nothing placed in this room yet.'),
          measuredNote(selected.key, r)));
    }
    const meta = data.items.find((i) => i.key === selected.key);
    const it = draft.items[selected.key];
    if (!meta || !it) { selected = null; return selectedCard(); }
    const isAdded = !!(draft.added || {})[meta.key];
    const actions = h('div', { class: 'row' },
      h('button', { class: 'btn sm', type: 'button', onclick: () => askAdd(meta.key) }, icon('box', 'sm'), 'Duplicate'),
      mode === 'edit' ? h('button', { class: 'btn sm', type: 'button', onclick: () => { [it.w, it.d] = [it.d, it.w]; changed(); } },
        icon('refresh', 'sm'), 'Turn 90°') : null,
      isAdded ? h('button', { class: 'btn danger sm', type: 'button', onclick: () => removeAdded(meta.key) }, icon('trash', 'sm'), 'Remove') : null);
    return section(cap(meta.name), `In ${theRoom(meta.room)}, ${metres(it.w, s)} × ${metres(it.d, s)}, ${it.h_m} m tall`,
      h('div', { class: 'stack' },
        mode === 'edit' ? h('div', { class: 'grid cols-2 homemap-fields' },
          numberField('hm-iw', 'Width (steps)', it.w, (v) => { it.w = Math.max(0.2, v); changed(); }, 0.25, 0.2),
          numberField('hm-id', 'Depth (steps)', it.d, (v) => { it.d = Math.max(0.2, v); changed(); }, 0.25, 0.2),
          numberField('hm-ih', 'Height (metres)', it.h_m, (v) => { it.h_m = Math.min(5, Math.max(0.1, v)); changed(); }, 0.1, 0.1))
          : h('p', { class: 'muted small' }, 'Pick Move things to drag it, or open Change the map to resize it.'),
        actions));
  }

  // A real size from a depth sensor (home_model.record_room_size): shown, applied only on a tap.
  function measuredNote(key, r) {
    const ms = (draft.measured || {})[key];
    if (!ms) return h('p', { class: 'muted small' }, 'Not measured yet. A depth sensor, once connected, fills in the real size.');
    const s = draft.step_m;
    const w = Math.round((ms.w_m / s) * 2) / 2, d = Math.round((ms.h_m / s) * 2) / 2;
    const same = Math.abs(w - r.w) < 0.5 && Math.abs(d - r.h) < 0.5;
    return h('div', { class: 'homemap-measured small' },
      h('p', {}, `Measured by the ${ms.source}${ms.at ? ` ${ago(ms.at)}` : ''}: ${ms.w_m.toFixed(1)} × ${ms.h_m.toFixed(1)} m.`),
      same ? h('p', { class: 'muted' }, 'The map already matches.') : h('button', { class: 'btn sm', type: 'button', onclick: () => {
        const cx = r.x + r.w / 2, cy = r.y + r.h / 2;
        r.w = Math.max(1, w); r.h = Math.max(1, d); r.x = snap(cx - r.w / 2); r.y = snap(cy - r.h / 2);
        changed(true);
        toast('Room set to its measured size. Check the walls around it, then save.', 'ok');
      } }, icon('check', 'sm'), 'Use the measured size'));
  }

  function renderSide() {
    if (!side) return;
    const warns = warningsFor(data, draft);
    const saveBtn = h('button', { class: 'btn primary', type: 'button', disabled: !dirty() }, icon('check', 'sm'), 'Save map');
    saveBtn.addEventListener('click', () => saveMap(saveBtn));
    const undo = h('button', { class: 'btn', type: 'button', disabled: !dirty(), onclick: () => {
      draft = clone(data.layout); changed(true);
    } }, 'Discard changes');
    const rebuild = h('button', { class: 'btn ghost sm', type: 'button', onclick: () => {
      const keep = { moved: clone(draft.moved || {}), added: clone(draft.added || {}) };
      const items = { ...clone(data.auto.items) };
      for (const k of Object.keys(keep.added)) if (!items[k] && draft.items[k]) items[k] = clone(draft.items[k]);
      draft = { ...clone(data.auto), items, ...keep, joins: {}, hazards: clone(draft.hazards || []),
        background: clone(draft.background || null), measured: clone(draft.measured || {}) }; selected = null; changed(true);
      toast('Rebuilt from the floor plan. Save to keep it.', '');
    } }, icon('refresh', 'sm'), 'Rebuild from the floor plan');
    if (!testCardEl) testCardEl = buildTestCard();
    if (!liveCardEl) { liveCardEl = h('div', { class: 'slot' }); renderLiveCard(); }
    side.replaceChildren(selectedCard(), liveCardEl);
    const roomsCard = section('Rooms', 'Tap a room to select it', h('div', { class: 'room-tiles' }, data.rooms.map((meta) => {
        const r = draft.rooms[meta.key];
        const n = data.items.filter((i) => i.room_key === meta.key).length;
        return h('button', { class: 'list-item homemap-room', type: 'button', 'aria-pressed': String(!!(selected && selected.key === meta.key)),
          onclick: () => { selected = { kind: 'room', key: meta.key }; changed(); } },
          h('span', { class: 'homemap-swatch', dataset: { c: String(data.rooms.indexOf(meta) % COLOURS.length) } }),
          h('div', { class: 'main-text' }, h('div', { class: 'title' }, cap(meta.name)),
            h('div', { class: 'meta' }, `${metres(r.w, draft.step_m)} × ${metres(r.h, draft.step_m)}, ${many(n, 'thing')}`)));
      })), null, 'home sage');
    const check = section('Check', warns.length ? `${warns.length} to look at` : 'Everything fits',
        warns.length ? h('ul', { class: 'homemap-warn small' }, warns.slice(0, 8).map((w) => h('li', {}, w)))
          : h('p', { class: 'muted small' }, 'Rooms don’t overlap and every walking spot is inside its room.'), null, 'check sage');
    const sizes = section('Step and wall size', 'How long one of their steps is',
        h('div', { class: 'stack' },
          h('div', { class: 'grid cols-2 homemap-fields' },
            numberField('hm-step', 'One step (metres)', draft.step_m, (v) => { draft.step_m = Math.min(1.2, Math.max(0.3, v)); changed(); renderStatus(); }, 0.05, 0.3),
            numberField('hm-wall', 'Wall height (metres)', draft.wall_height_m, (v) => { draft.wall_height_m = Math.min(5, Math.max(2, v)); changed(); renderStatus(); }, 0.1, 2)),
          h('div', { class: 'row' }, saveBtn, undo),
          rebuild,
          h('p', { class: 'muted small' }, 'Changes reach Sense’s directions once you save. ',
            'Ask Sense “what is in the kitchen?” or “how big is this room?” to hear it use the map.')), null, 'edit marigold');
    below.replaceChildren(row(testCardEl, roomsCard), ...shelf([
      hazardsCard(), wallsCard(), sizes, check, plansCard(), versionsCard(),
      mode === 'edit' ? backgroundCard() : null, movedCard(), addedCard(), doorsCard()]));
  }

  load();
  const onLeave = (e) => { keepDraft(); if (dirty()) { e.preventDefault(); e.returnValue = ''; } };
  window.addEventListener('beforeunload', onLeave);
  return { setMode, stop: stopMap };

  function stopMap() {
    keepDraft();
    dead = true;
    if (poll) clearInterval(poll);
    document.removeEventListener('keydown', onUndoKey);
    if (window.speechSynthesis) window.speechSynthesis.cancel();
    window.removeEventListener('beforeunload', onLeave);
    if (viewer) viewer.dispose();
    viewer = null;
  }
}
