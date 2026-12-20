// Home map: the floor plan as a 3D model the guardian can look around, and a 2D
// editor to fix room sizes and where things stand. SENSE uses the same shapes to
// answer "what is in the kitchen?" and "how big is this room?". The walking routes
// (home_plan.json) never change here, so directions keep working whatever is drawn.
import * as api from '../api.js';
import { h, icon, mount, loading, errorState, card, badge, toast, modal } from '../ui.js';

const SVGNS = 'http://www.w3.org/2000/svg';
const SNAP = 0.5;
const COLOURS = ['#3fa7a0', '#f5b94a', '#8b7cf6', '#22d3ee', '#34d399', '#f472b6', '#a3e635', '#fb923c'];

const clone = (o) => JSON.parse(JSON.stringify(o));
const snap = (v, q = SNAP) => Math.round(v / q) * q;
const cap = (s) => String(s || '').replace(/^\w/, (c) => c.toUpperCase());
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

export function doorsFor(data, layout) {
  return data.doors.map((d) => {
    const r = layout.rooms[d.room_key];
    if (!r) return d;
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

export default function homemap(el) {
  let data = null;
  let draft = null;
  let mode = 'view';
  let viewer = null;
  let viewerLoading = null;
  let selected = null;           // { kind: 'room'|'item', key }
  let showNames = true;
  let moving = false;            // 3D view: "Move things" is on
  let dead = false;
  const roomKeyOf = (name) => {
    if (!name || !data) return null;
    const n = String(name).toLowerCase();
    const r = data.rooms.find((x) => x.name.toLowerCase() === n || x.key === n);
    return r ? r.key : null;
  };

  mount(el, loading('Loading the home map…'));

  async function load() {
    try { data = await api.get('/api/homemap'); } catch (e) { mount(el, errorState(e.message, load)); return; }
    draft = clone(data.layout);
    render();
  }

  const dirty = () => data && JSON.stringify(draft) !== JSON.stringify(data.layout);
  const colourOf = (key) => COLOURS[Math.max(0, data.rooms.findIndex((r) => r.key === key)) % COLOURS.length];

  // ---------------------------------------------------------------- page
  let stage, side, status;
  function render() {
    stage = h('div', { class: 'homemap-stage', id: 'homemap-stage' });
    side = h('div', { class: 'stack' });
    status = h('div', { class: 'row' });
    const seg = h('div', { class: 'segmented', role: 'group', 'aria-label': 'Map view' },
      h('button', { type: 'button', 'aria-pressed': String(mode === 'view'), onclick: () => setMode('view') }, '3D view'),
      h('button', { type: 'button', 'aria-pressed': String(mode === 'edit'), onclick: () => setMode('edit') }, 'Edit in 2D'));
    const names = h('button', { class: 'chip', type: 'button', 'aria-pressed': String(showNames), onclick: () => {
      showNames = !showNames; names.setAttribute('aria-pressed', String(showNames));
      if (viewer) viewer.setLabels(showNames); if (mode === 'edit') drawEditor();
    } }, 'Show names');
    const moveChip = h('button', { class: 'chip', type: 'button', 'aria-pressed': String(moving), onclick: () => {
      moving = !moving; moveChip.setAttribute('aria-pressed', String(moving));
      if (viewer) viewer.setEditable(moving);
      hint.textContent = hintText();
    } }, 'Move things');
    const hint = h('p', { class: 'muted small homemap-hint' }, hintText());
    const recentre = h('button', { class: 'btn ghost sm', type: 'button', onclick: () => {
      if (viewer) { viewer.resetView(); draw3d(); }
    } }, icon('refresh', 'sm'), 'Reset view');
    mount(el, h('div', { class: 'stack' },
      h('div', { class: 'row between' }, h('div', { class: 'row' }, seg, names, mode === 'view' ? moveChip : null, mode === 'view' ? recentre : null), status),
      h('div', { class: 'grid wide-left' },
        h('section', { class: 'card homemap-card', 'aria-label': 'Home map' }, stage, hint),
        side)));
    renderStatus();
    renderSide();
    if (mode === 'view') draw3d(); else drawEditor();
  }

  function hintText() {
    if (mode === 'edit') {
      return 'Drag a room to move it (its things move with it), drag a corner to resize, drag a thing to move it. '
        + 'Dots are SENSE’s walking spots: keep each one inside its room.';
    }
    return moving
      ? 'Drag a thing across the floor to move it. SENSE then asks a few questions so its directions stay right.'
      : 'Drag to turn the house, scroll or pinch to zoom, right-drag to move. Tap a room or a thing to see it. '
        + 'Turn on Move things to drag furniture.';
  }

  function setMode(m) {
    if (m === mode) return;
    mode = m;
    vbFixed = null;
    if (viewer) { viewer.dispose(); viewer = null; }
    render();
  }

  function renderStatus() {
    const cur = roomKeyOf(data.current_room);
    status.replaceChildren(
      cur ? badge(`SENSE: in ${data.rooms.find((r) => r.key === cur).name}`, 'ok', true) : badge('Room not known right now', ''),
      dirty() ? badge('Unsaved changes', 'amber') : badge(data.saved ? 'Saved' : 'Worked out from the floor plan', ''));
  }

  // ---------------------------------------------------------------- 3D
  async function draw3d() {
    if (!viewer) {
      if (!viewerLoading) {
        viewerLoading = import('./homemap3d.js').catch((e) => { viewerLoading = null; throw e; });
      }
      let mod;
      try { mod = await viewerLoading; } catch (e) {
        mount(stage, errorState('The 3D view could not start in this browser. Use Edit in 2D.', null));
        return;
      }
      if (dead || mode !== 'view' || !stage.isConnected) return;
      try {
        viewer = mod.createViewer(stage, {
          onPick: (u) => { selected = { kind: u.kind, key: u.key }; renderSide(); },
          onMove: (key, x, y, fx, fy) => {
            const it = draft.items[key];
            const before = { x: snap(fx, 0.25), y: snap(fy, 0.25) };
            it.x = snap(x, 0.25); it.y = snap(y, 0.25);
            selected = { kind: 'item', key };
            askMove(key, before);
          },
        });
        viewer.setEditable(moving);
      } catch (e) {
        mount(stage, errorState('This browser can’t show 3D (WebGL is off). Use Edit in 2D.', null));
        return;
      }
      viewer.setLabels(showNames);
    }
    viewer.update(data, draft, doorsFor(data, draft), roomKeyOf(data.current_room));
    viewer.setLabels(showNames);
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
      vbFixed = [minX - pad, -(maxY + pad), maxX - minX + 2 * pad, maxY - minY + 2 * pad];
    }
    const vb = vbFixed;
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
    // doors: a bright line across the wall gap
    for (const d of doorsFor(data, lay)) {
      const half = d.width / 2;
      const line = d.wall === 'x'
        ? svg('line', { x1: d.x - half, x2: d.x + half, y1: -d.y, y2: -d.y })
        : svg('line', { x1: d.x, x2: d.x, y1: -(d.y - half), y2: -(d.y + half) });
      line.setAttribute('class', `hm-door${d.outside ? ' outside' : ''}`);
      svgEl.append(line);
      if (d.outside && showNames) {
        svgEl.append(svg('text', { x: d.x + (d.wall === 'y' ? -0.4 : 0), y: -d.y + (d.wall === 'x' ? 1.1 : 0),
          class: 'hm-door-name', 'text-anchor': d.wall === 'y' ? 'end' : 'middle' }, cap(d.name)));
      }
    }
    // walking paths and spots (read-only: they come from home_plan.json)
    const at = Object.fromEntries(data.spots.map((s) => [s.id, s]));
    const paths = svg('g', { class: 'hm-walks' });
    for (const [a, b] of data.walks) paths.append(svg('line', { x1: at[a].x, y1: -at[a].y, x2: at[b].x, y2: -at[b].y }));
    for (const s of data.spots) {
      const r = lay.rooms[s.room_key];
      const out = r && !s.door && !inside(r, s.x, s.y, 0.25);
      paths.append(svg('circle', { cx: s.x, cy: -s.y, r: 0.18, class: out ? 'out' : '' }, svg('title', {}, s.id)));
    }
    svgEl.append(paths);
    // things
    for (const meta of data.items) {
      const it = lay.items[meta.key];
      const sel = selected && selected.kind === 'item' && selected.key === meta.key;
      const g = svg('g', { class: `hm-item${sel ? ' selected' : ''}` });
      const rect = svg('rect', { x: it.x - it.w / 2, y: -it.y - it.d / 2, width: it.w, height: it.d, rx: 0.1 });
      rect.addEventListener('pointerdown', (e) => startDrag(e, 'item', meta.key, 'move'));
      g.append(rect, svg('title', {}, meta.name));
      if (showNames) g.append(svg('text', { x: it.x, y: -it.y + 0.15, class: 'hm-item-name' }, cap(meta.name)));
      svgEl.append(g);
    }
    if (cur) {
      const st = data.rooms.find((r) => r.key === cur).stand;
      svgEl.append(svg('circle', { cx: st[0], cy: -st[1], r: 0.45, class: 'hm-here' }, svg('title', {}, 'Here, as SENSE last knew')));
    }
    svgEl.addEventListener('pointerdown', (e) => {
      if (e.target === svgEl || e.target.closest('.hm-grid')) { selected = null; drawEditor(); renderSide(); }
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
        draft.rooms[key].x = before.x + dx;
        draft.rooms[key].y = before.y + dy;
        for (const [ik, ib] of carried) { draft.items[ik].x = ib.x + dx; draft.items[ik].y = ib.y + dy; }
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
      svgEl.focus({ preventScroll: true });
      if (moved && kind === 'item') askMove(key, { x: before.x, y: before.y });
    };
    window.addEventListener('pointermove', onMove);
    window.addEventListener('pointerup', onUp);
  }

  function onKey(e) {
    if (!selected) return;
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
    } else {
      const it = draft.items[selected.key];
      if (e.shiftKey) { it.w = Math.max(0.25, it.w + d[0] * 0.25); it.d = Math.max(0.25, it.d + d[1] * 0.25); } else {
        it.x += d[0] * 0.25; it.y += d[1] * 0.25;
      }
    }
    drawEditor();
    renderSide();
    svgEl.focus({ preventScroll: true });
  }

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
    const cands = data.spots.filter((sp) => sp.room_key === roomKey && !sp.door && !sp.moved)
      .map((sp) => ({ sp, d: Math.hypot(sp.x - it.x, sp.y - it.y) })).sort((a, b) => a.d - b.d);
    if (!cands.length) { toast(`SENSE has no walking spot in ${room.name} yet.`, 'error'); putBack(); return; }
    let answered = false;

    const yes = h('input', { type: 'radio', name: 'hm-moved', id: 'hm-moved-yes', value: 'yes', checked: true });
    const no = h('input', { type: 'radio', name: 'hm-moved', id: 'hm-moved-no', value: 'no' });
    const from = h('select', { class: 'input', id: 'hm-from' },
      cands.map(({ sp, d }) => h('option', { value: sp.id }, `${cap(sp.label)} (${Math.round(d * 2) / 2} steps away)`)));
    const dir = h('select', { class: 'input', id: 'hm-dir' },
      DIRS.map(([n]) => h('option', { value: n }, cap(DIR_WORDS[n]))));
    const steps = h('input', { class: 'input', id: 'hm-steps', type: 'number', min: '0', max: '30', step: '0.5' });
    const preview = h('p', { class: 'homemap-preview small' });
    function fill() {
      const sp = cands.find((c) => c.sp.id === from.value).sp;
      const w = walkTo(sp, it.x, it.y);
      dir.value = w.dir;
      steps.value = String(w.steps);
      say();
    }
    function say() {
      const sp = cands.find((c) => c.sp.id === from.value).sp;
      const n = parseFloat(steps.value) || 0;
      preview.textContent = n > 0
        ? `SENSE will guide the user to the spot ${sp.label}, then ${n} step${n === 1 ? '' : 's'} ${DIR_WORDS[dir.value]}, `
          + `and say the ${name} is in front of them.`
        : `SENSE will guide the user to the spot ${sp.label} and say the ${name} is right there, ${DIR_WORDS[dir.value]} of them on the map.`;
    }
    from.addEventListener('change', fill);
    dir.addEventListener('change', say);
    steps.addEventListener('input', say);
    const details = h('div', { class: 'stack' },
      h('div', { class: 'field' }, h('label', { for: 'hm-from' }, 'Which walking spot is it nearest to?'), from),
      h('div', { class: 'grid cols-2 homemap-fields' },
        h('div', { class: 'field' }, h('label', { for: 'hm-dir' }, 'Which way from there?'), dir),
        h('div', { class: 'field' }, h('label', { for: 'hm-steps' }, 'How many of the user’s steps?'), steps)),
      h('p', { class: 'muted small' }, 'Count the steps if you can: SENSE gives directions in the user’s own steps. ',
        '0 means it is within reach from that spot.'),
      preview);
    const radios = h('fieldset', { class: 'homemap-radios' },
      h('legend', {}, `Did the ${name} really move in the house?`),
      h('label', { for: 'hm-moved-yes' }, yes, ' Yes, it is in a new place now'),
      h('label', { for: 'hm-moved-no' }, no, ' No, I was only fixing the drawing'));
    for (const r of [yes, no]) r.addEventListener('change', () => details.classList.toggle('hidden', no.checked));
    const roomNote = roomKey !== meta.room_key
      ? h('p', { class: 'small homemap-note' }, `It is now in ${room.name} (it was in ${meta.room}).`) : null;
    const m = modal({
      heading: `You moved the ${name}`, headIcon: 'pin',
      body: [roomNote, radios, details],
      actions: [
        h('button', { class: 'btn ghost', type: 'button', onclick: () => { answered = true; m.close(); putBack(); } }, 'Put it back'),
        h('button', { class: 'btn primary', type: 'button', onclick: () => {
          answered = true;
          if (yes.checked) {
            const n = Math.min(30, Math.max(0, snap(parseFloat(steps.value) || 0)));
            const sp = cands.find((c) => c.sp.id === from.value).sp;
            draft.moved = draft.moved || {};
            draft.moved[key] = { from: sp.id, dir: dir.value, steps: n };
            meta.room_key = roomKey; meta.room = room.name;
            // the drawing follows the steps the guardian gave
            const [vx, vy] = vec(dirDeg(dir.value));
            const reach = n > 0 ? n + 0.75 : Math.min(Math.hypot(it.x - sp.x, it.y - sp.y), 1.5);
            const want = { x: snap(sp.x + vx * reach, 0.25), y: snap(sp.y + vy * reach, 0.25) };
            if (Math.hypot(want.x - it.x, want.y - it.y) > 0.75) { it.x = want.x; it.y = want.y; }
            toast(`Got it. Save the map and SENSE will guide the user to the ${name} there.`, 'ok');
          }
          m.close();
          changed();
        } }, 'Done'),
      ],
      onClose: () => { if (!answered) putBack(); },
    });
    fill();
  }

  function movedCard() {
    const moved = Object.entries(draft.moved || {});
    if (!moved.length) return null;
    const label = (id) => (data.spots.find((sp) => sp.id === id) || { label: id }).label;
    return card('pin', 'Moved things', 'SENSE’s directions go to the new places',
      h('div', { class: 'list' }, moved.map(([key, mv]) => {
        const meta = data.items.find((i) => i.key === key);
        return h('div', { class: 'list-item' },
          h('div', { class: 'main-text' }, h('div', { class: 'title' }, cap(meta ? meta.name : key)),
            h('div', { class: 'meta' }, mv.steps > 0
              ? `From the spot ${label(mv.from)}, ${mv.steps} steps ${DIR_WORDS[mv.dir]}`
              : `Within reach of the spot ${label(mv.from)}`)),
          h('button', { class: 'btn ghost sm', type: 'button', 'aria-label': `Forget the move of the ${meta ? meta.name : key}`,
            onclick: () => { delete draft.moved[key]; changed(); } }, icon('x', 'sm'), 'Undo'));
      })));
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
    if (mode === 'edit') drawEditor(); else draw3d();
    renderSide();
    renderStatus();
  }

  function selectedCard() {
    if (!selected) {
      return card('pin', 'Nothing selected', null,
        h('p', { class: 'muted small' }, mode === 'view' ? 'Tap a room or a thing in the 3D view.' : 'Click a room or a thing on the plan.'));
    }
    const s = draft.step_m;
    if (selected.kind === 'room') {
      const meta = data.rooms.find((r) => r.key === selected.key);
      const r = draft.rooms[selected.key];
      const things = data.items.filter((i) => i.room_key === selected.key).map((i) => i.name);
      return card('home', cap(meta.name), `${metres(r.w, s)} × ${metres(r.h, s)} · ${Math.round(r.w)} × ${Math.round(r.h)} steps`,
        h('div', { class: 'stack' },
          mode === 'edit' ? h('div', { class: 'grid cols-2 homemap-fields' },
            numberField('hm-w', 'Width (steps)', r.w, (v) => { r.w = Math.max(1, v); changed(); }, 0.5, 1),
            numberField('hm-h', 'Depth (steps)', r.h, (v) => { r.h = Math.max(1, v); changed(); }, 0.5, 1),
            numberField('hm-x', 'Left edge', r.x, (v) => { r.x = v; changed(); }),
            numberField('hm-y', 'Bottom edge', r.y, (v) => { r.y = v; changed(); })) : null,
          h('p', { class: 'small' }, things.length ? `In it: ${things.join(', ')}.` : 'Nothing placed in this room yet.')));
    }
    const meta = data.items.find((i) => i.key === selected.key);
    const it = draft.items[selected.key];
    return card('box', cap(meta.name), `In ${meta.room} · ${metres(it.w, s)} × ${metres(it.d, s)}, ${it.h_m} m tall`,
      mode === 'edit' ? h('div', { class: 'stack' },
        h('div', { class: 'grid cols-2 homemap-fields' },
          numberField('hm-iw', 'Width (steps)', it.w, (v) => { it.w = Math.max(0.2, v); changed(); }, 0.25, 0.2),
          numberField('hm-id', 'Depth (steps)', it.d, (v) => { it.d = Math.max(0.2, v); changed(); }, 0.25, 0.2),
          numberField('hm-ih', 'Height (metres)', it.h_m, (v) => { it.h_m = Math.min(5, Math.max(0.1, v)); changed(); }, 0.1, 0.1)),
        h('button', { class: 'btn sm', type: 'button', onclick: () => { [it.w, it.d] = [it.d, it.w]; changed(); } },
          icon('refresh', 'sm'), 'Turn 90°'))
        : h('p', { class: 'muted small' }, 'Turn on Move things to drag it, or use Edit in 2D to resize it.'));
  }

  function renderSide() {
    if (!side) return;
    const warns = warningsFor(data, draft);
    const saveBtn = h('button', { class: 'btn primary', type: 'button', disabled: !dirty() }, icon('check', 'sm'), 'Save map');
    saveBtn.addEventListener('click', async () => {
      saveBtn.disabled = true;
      try {
        data = await api.post('/api/homemap/save', { layout: draft });
        draft = clone(data.layout);
        toast('Home map saved. SENSE uses it from now on.', 'ok');
        changed(true);
      } catch (ex) { toast(ex.message, 'error'); saveBtn.disabled = false; }
    });
    const undo = h('button', { class: 'btn', type: 'button', disabled: !dirty(), onclick: () => {
      draft = clone(data.layout); changed(true);
    } }, 'Undo changes');
    const rebuild = h('button', { class: 'btn ghost sm', type: 'button', onclick: () => {
      draft = clone(data.auto); selected = null; changed(true);
      toast('Rebuilt from the floor plan. Save to keep it.', '');
    } }, icon('refresh', 'sm'), 'Rebuild from the floor plan');
    side.replaceChildren(
      selectedCard(),
      movedCard() || '',
      card('home', 'Rooms', 'Tap a room to select it', h('div', { class: 'list' }, data.rooms.map((meta) => {
        const r = draft.rooms[meta.key];
        const n = data.items.filter((i) => i.room_key === meta.key).length;
        return h('button', { class: 'list-item homemap-room', type: 'button', 'aria-pressed': String(!!(selected && selected.key === meta.key)),
          onclick: () => { selected = { kind: 'room', key: meta.key }; changed(); } },
          h('span', { class: 'homemap-swatch', dataset: { c: String(data.rooms.indexOf(meta) % COLOURS.length) } }),
          h('div', { class: 'main-text' }, h('div', { class: 'title' }, cap(meta.name)),
            h('div', { class: 'meta' }, `${metres(r.w, draft.step_m)} × ${metres(r.h, draft.step_m)} · ${n} thing${n === 1 ? '' : 's'}`)));
      }))),
      card('shield', 'Check', warns.length ? `${warns.length} to look at` : 'Everything fits',
        warns.length ? h('ul', { class: 'homemap-warn small' }, warns.slice(0, 8).map((w) => h('li', {}, w)))
          : h('p', { class: 'muted small' }, 'Rooms don’t overlap and every walking spot is inside its room.')),
      card('settings', 'Size', 'How long one of the user’s steps is',
        h('div', { class: 'stack' },
          h('div', { class: 'grid cols-2 homemap-fields' },
            numberField('hm-step', 'One step (metres)', draft.step_m, (v) => { draft.step_m = Math.min(1.2, Math.max(0.3, v)); changed(); renderStatus(); }, 0.05, 0.3),
            numberField('hm-wall', 'Wall height (metres)', draft.wall_height_m, (v) => { draft.wall_height_m = Math.min(5, Math.max(2, v)); changed(); renderStatus(); }, 0.1, 2)),
          h('div', { class: 'row' }, saveBtn, undo),
          rebuild,
          h('p', { class: 'muted small' }, 'Saving changes only the map. The walking directions SENSE speaks stay the same. ',
            'Ask SENSE “what is in the kitchen?” or “how big is this room?” to hear it use the map.'))));
  }

  load();
  const onLeave = (e) => { if (dirty()) { e.preventDefault(); e.returnValue = ''; } };
  window.addEventListener('beforeunload', onLeave);
  return () => {
    dead = true;
    window.removeEventListener('beforeunload', onLeave);
    if (viewer) viewer.dispose();
    viewer = null;
  };
}
