// "New map from a picture": the guardian uploads a floor plan, SENSE finds the rooms and
// doors (mapping/plan_from_image.py), the guardian checks and names them, and SENSE makes
// its walking plan and the 2D / 3D map from them. The map in use before is kept.
import * as api from '../api.js';
import { h, icon, toast, modal, confirmDialog } from '../ui.js';

const SVGNS = 'http://www.w3.org/2000/svg';
function svg(tag, attrs, ...kids) {
  const el = document.createElementNS(SVGNS, tag);
  for (const [k, v] of Object.entries(attrs || {})) if (v !== null && v !== undefined) el.setAttribute(k, String(v));
  for (const k of kids.flat()) if (k) el.append(k instanceof Node ? k : document.createTextNode(String(k)));
  return el;
}
const COLOURS = ['#3fa7a0', '#f5b94a', '#8b7cf6', '#22d3ee', '#34d399', '#f472b6', '#a3e635', '#fb923c'];
const GUESS = ['hall', 'kitchen', 'bedroom', 'bathroom', 'living room', 'dining room', 'study', 'balcony'];

async function jpegFromFile(f) {
  const url = URL.createObjectURL(f);
  try {
    const img = await new Promise((ok, bad) => { const i = new Image(); i.onload = () => ok(i); i.onerror = bad; i.src = url; });
    const k = Math.min(1, 1600 / Math.max(img.naturalWidth, img.naturalHeight));
    const c = document.createElement('canvas');
    c.width = Math.round(img.naturalWidth * k); c.height = Math.round(img.naturalHeight * k);
    const ctx = c.getContext('2d');
    ctx.fillStyle = '#fff'; ctx.fillRect(0, 0, c.width, c.height);
    ctx.drawImage(img, 0, 0, c.width, c.height);
    return { data: c.toDataURL('image/jpeg', 0.85), width: c.width, height: c.height };
  } finally { URL.revokeObjectURL(url); }
}

export function openImport({ onDone }) {
  const file = h('input', { type: 'file', accept: 'image/*', id: 'hm-imp-file', class: 'hidden' });
  const body = h('div', { class: 'stack homemap-import' },
    h('p', {}, 'Upload a photo or scan of the floor plan. SENSE finds the rooms (spaces closed in by walls) and the doors (gaps in the walls). ',
      'You then check them, name the rooms and set the size.'),
    h('p', { class: 'muted small' }, 'Works best with a clear plan: dark walls on a light background, taken straight from above. ',
      'Your current map is kept, so you can go back to it.'),
    file,
    h('div', { class: 'row' }, h('button', { class: 'btn primary', type: 'button', id: 'hm-imp-pick', onclick: () => file.click() },
      icon('image', 'sm'), 'Choose the floor plan picture')));
  const m = modal({ heading: 'New map from a floor plan picture', headIcon: 'map', body, actions: [
    h('button', { class: 'btn ghost', type: 'button', onclick: () => m.close() }, 'Cancel')] });
  m.box.classList.add('modal-wide');
  file.addEventListener('change', async () => {
    const f = file.files[0];
    if (!f) return;
    if (!/^image\//.test(f.type)) { toast('Pick a picture (JPEG or PNG).', 'error'); return; }
    body.replaceChildren(h('p', { class: 'muted' }, 'Looking at the floor plan…'));
    let pic, found;
    try {
      pic = await jpegFromFile(f);
      found = await api.post('/api/homemap/detect', { image: pic.data });
    } catch (e) { m.close(); toast(e.message || 'That picture could not be opened.', 'error'); return; }
    m.close();
    review(pic, found, onDone);
  });
}

function review(pic, found, onDone) {
  const W = found.width, H = found.height;
  const rooms = found.rooms.map((r, i) => ({ ...r, name: r.name || '' , colour: COLOURS[i % COLOURS.length] }));
  const doors = found.doors.map((d) => ({ ...d, name: '' }));
  let tool = '';                       // '' | 'room' (draw a room) | 'door' (add a door)
  const largest = () => rooms.reduce((b, r, i) => (b < 0 || r.w * r.h > rooms[b].w * rooms[b].h ? i : b), -1);
  // default main gate: an outside door of the biggest room, else any outside door
  let gate = doors.findIndex((d) => d.b === null && d.a === largest());
  if (gate < 0) gate = doors.findIndex((d) => d.b === null);
  if (rooms.length && !rooms.some((r) => r.name)) {
    rooms[largest()].name = 'hall';
  }
  const homeW = rooms.length ? Math.max(...rooms.map((r) => r.x + r.w)) - Math.min(...rooms.map((r) => r.x)) : W;
  const scaleRoom = h('select', { class: 'input', id: 'hm-imp-scale-room' });
  const scaleSteps = h('input', { class: 'input', id: 'hm-imp-scale-steps', type: 'number', min: '1', max: '60', step: '0.5' });
  const pictureBox = h('div', { class: 'homemap-import-pic' });
  const roomList = h('div', { class: 'stack' });
  const doorList = h('div', { class: 'stack' });
  const err = h('p', { class: 'small homemap-note', role: 'alert' });
  const toolBtns = h('div', { class: 'segmented', role: 'group', 'aria-label': 'Clicking on the picture' },
    [['', 'Look'], ['room', 'Draw a room'], ['door', 'Add a door']].map(([t, label]) => h('button', {
      type: 'button', 'aria-pressed': String(tool === t), onclick: (ev) => {
        tool = t;
        for (const b of toolBtns.querySelectorAll('button')) b.setAttribute('aria-pressed', String(b === ev.currentTarget));
        drawPic();
      } }, label)));

  function roomName(i) { return rooms[i] ? (rooms[i].name || `room ${i + 1}`) : 'outside'; }

  function drawPic() {
    const s = svg('svg', { viewBox: `0 0 ${W} ${H}`, class: `homemap-import-svg${tool ? ' drawing' : ''}`, role: 'img',
      'aria-label': 'The floor plan with the rooms and doors SENSE found' });
    s.append(svg('image', { href: `/api/homemap/background?v=${found.version}`, x: 0, y: 0, width: W, height: H }));
    const stroke = Math.max(2, W / 300), font = Math.max(12, W / 40);
    rooms.forEach((r, i) => {
      s.append(svg('rect', { x: r.x, y: r.y, width: r.w, height: r.h, fill: r.colour, 'fill-opacity': 0.22, stroke: r.colour, 'stroke-width': stroke }));
      s.append(svg('text', { x: r.x + r.w / 2, y: r.y + r.h / 2, 'font-size': font, 'text-anchor': 'middle', class: 'homemap-import-label' },
        `${i + 1}. ${roomName(i)}`));
    });
    doors.forEach((d, i) => {
      const outside = d.b === null;
      s.append(svg('circle', { cx: d.x, cy: d.y, r: font * 0.55, class: `homemap-import-door${outside ? ' outside' : ''}${i === gate ? ' gate' : ''}` },
        svg('title', {}, outside ? (i === gate ? 'Main gate' : 'Outside door') : `Door: ${roomName(d.a)} – ${roomName(d.b)}`)));
      if (i === gate) s.append(svg('text', { x: d.x, y: d.y - font * 0.9, 'font-size': font * 0.8, 'text-anchor': 'middle', class: 'homemap-import-label gate' }, 'Main gate'));
    });
    // draw a room / add a door
    const toPic = (e) => { const pt = s.createSVGPoint(); pt.x = e.clientX; pt.y = e.clientY; const p = pt.matrixTransform(s.getScreenCTM().inverse()); return [p.x, p.y]; };
    s.addEventListener('pointerdown', (e) => {
      if (!tool) return;
      e.preventDefault();
      const [x0, y0] = toPic(e);
      if (tool === 'door') { addDoorAt(x0, y0); return; }
      const box = svg('rect', { x: x0, y: y0, width: 1, height: 1, class: 'homemap-import-new', 'stroke-width': stroke });
      s.append(box);
      const move = (ev) => {
        const [x1, y1] = toPic(ev);
        box.setAttribute('x', Math.min(x0, x1)); box.setAttribute('y', Math.min(y0, y1));
        box.setAttribute('width', Math.abs(x1 - x0)); box.setAttribute('height', Math.abs(y1 - y0));
      };
      const up = (ev) => {
        window.removeEventListener('pointermove', move);
        window.removeEventListener('pointerup', up);
        const [x1, y1] = toPic(ev);
        if (Math.abs(x1 - x0) > W / 40 && Math.abs(y1 - y0) > H / 40) {
          rooms.push({ x: Math.min(x0, x1), y: Math.min(y0, y1), w: Math.abs(x1 - x0), h: Math.abs(y1 - y0), name: '',
            colour: COLOURS[rooms.length % COLOURS.length] });
          renderAll();
          const inputs = roomList.querySelectorAll('input');
          if (inputs.length) inputs[inputs.length - 1].focus();
        } else drawPic();
      };
      window.addEventListener('pointermove', move);
      window.addEventListener('pointerup', up);
    });
    pictureBox.replaceChildren(s);
  }

  // a door where the guardian clicked: between the two rooms whose walls are there, or outside
  function addDoorAt(x, y) {
    const near = W / 30;
    const hits = rooms.map((r, i) => {
      const inX = x >= r.x - near && x <= r.x + r.w + near, inY = y >= r.y - near && y <= r.y + r.h + near;
      const edge = Math.min(Math.abs(x - r.x), Math.abs(x - r.x - r.w), Math.abs(y - r.y), Math.abs(y - r.y - r.h));
      return inX && inY && edge <= near ? i : -1;
    }).filter((i) => i >= 0);
    if (!hits.length) { toast('Click on a wall of a room to add a door there.', 'error'); return; }
    const [a, b] = hits.length > 1 ? [Math.min(hits[0], hits[1]), Math.max(hits[0], hits[1])] : [hits[0], null];
    doors.push({ x, y, a, b, name: '', width: near });
    if (b === null && gate < 0) gate = doors.length - 1;
    renderAll();
  }

  function renderRooms() {
    roomList.replaceChildren(...rooms.map((r, i) => {
      const inp = h('input', { class: 'input', value: r.name, maxlength: '30', placeholder: GUESS[i] ? `e.g. ${GUESS[i]}` : 'name',
        'aria-label': `Name of room ${i + 1}`, autocomplete: 'off', list: 'hm-imp-names' });
      inp.addEventListener('input', () => { r.name = inp.value.trim().toLowerCase(); drawPic(); renderDoors(); fillScale(); });
      return h('div', { class: 'row homemap-import-room' },
        h('span', { class: 'homemap-swatch', style: null, dataset: { c: String(i % COLOURS.length) } }),
        h('span', { class: 'small' }, `${i + 1}.`), inp,
        h('button', { class: 'btn ghost sm', type: 'button', 'aria-label': `Remove room ${i + 1}`, onclick: () => removeRoom(i) }, icon('trash', 'sm')));
    }), h('datalist', { id: 'hm-imp-names' }, GUESS.map((g) => h('option', { value: g }))));
  }

  function removeRoom(i) {
    rooms.splice(i, 1);
    for (let k = doors.length - 1; k >= 0; k--) {
      const d = doors[k];
      if (d.a === i || d.b === i) { doors.splice(k, 1); if (gate === k) gate = -1; else if (gate > k) gate--; continue; }
      if (d.a > i) d.a--;
      if (d.b !== null && d.b > i) d.b--;
    }
    renderAll();
  }

  function renderDoors() {
    const outside = doors.map((d, i) => [d, i]).filter(([d]) => d.b === null);
    const inside = doors.filter((d) => d.b !== null);
    doorList.replaceChildren(
      h('p', { class: 'small' }, inside.length ? `Doors between rooms: ${inside.map((d) => `${roomName(d.a)} – ${roomName(d.b)}`).join(', ')}.`
        : 'No doors between rooms found yet. Use Add a door and click on the wall where each door is.'),
      outside.length ? h('fieldset', { class: 'homemap-radios' }, h('legend', {}, 'Which outside door is the main gate?'),
        outside.map(([d, i]) => {
          const radio = h('input', { type: 'radio', name: 'hm-imp-gate', id: `hm-imp-gate-${i}`, checked: i === gate });
          radio.addEventListener('change', () => { gate = i; drawPic(); renderDoors(); });
          const nm = h('input', { class: 'input sm', value: d.name, maxlength: '30', placeholder: 'e.g. balcony door',
            'aria-label': 'Name of this outside door', disabled: i === gate });
          nm.addEventListener('input', () => { d.name = nm.value.trim().toLowerCase(); });
          return h('div', { class: 'row' }, h('label', { for: `hm-imp-gate-${i}` }, radio, ` In ${roomName(d.a)}`),
            i === gate ? h('span', { class: 'muted small' }, 'Main gate') : nm,
            h('button', { class: 'btn ghost sm', type: 'button', 'aria-label': 'Remove this door', onclick: () => {
              doors.splice(i, 1); if (gate === i) gate = -1; else if (gate > i) gate--; renderAll();
            } }, icon('x', 'sm')));
        }))
        : h('p', { class: 'small homemap-note' }, 'No outside door found. Use Add a door and click on the outside wall where the main gate is.'));
  }

  function fillScale() {
    const keep = scaleRoom.value;
    scaleRoom.replaceChildren(...rooms.map((r, i) => h('option', { value: String(i) }, `${i + 1}. ${roomName(i)}`)));
    scaleRoom.value = keep && Number(keep) < rooms.length ? keep : String(Math.max(0, largest()));
    if (!scaleSteps.value && rooms.length) {
      const r = rooms[Number(scaleRoom.value)];
      scaleSteps.value = String(Math.max(2, Math.round((r.w / homeW) * 16 * 2) / 2));   // a guess: a home about 16 steps across
    }
  }

  function renderAll() { drawPic(); renderRooms(); renderDoors(); fillScale(); }

  const make = h('button', { class: 'btn primary', type: 'button', id: 'hm-imp-make' }, icon('check', 'sm'), 'Make the map');
  make.addEventListener('click', async () => {
    err.textContent = '';
    if (!rooms.length) { err.textContent = 'Draw at least one room.'; return; }
    const bad = rooms.findIndex((r) => !/^[a-z][a-z0-9' ]{1,28}[a-z0-9']$/.test(r.name));
    if (bad >= 0) { err.textContent = `Give room ${bad + 1} a name of 3 to 30 letters, like kitchen.`; return; }
    if (new Set(rooms.map((r) => r.name)).size !== rooms.length) { err.textContent = 'Two rooms have the same name. Make them different, like bedroom and second bedroom.'; return; }
    if (gate < 0) { err.textContent = 'Pick the main gate: use Add a door and click where it is on the outside wall.'; return; }
    const r = rooms[Number(scaleRoom.value)];
    const steps = parseFloat(scaleSteps.value);
    if (!r || !(steps > 0)) { err.textContent = 'Say how many steps wide one room is, so the map has the right size.'; return; }
    const ok = await confirmDialog({ heading: 'Use this as the home map?',
      text: 'SENSE will give directions using this new map from now on. The map in use now is kept under Floor plans, so you can go back to it.',
      confirmLabel: 'Make the map' });
    if (!ok) return;
    make.disabled = true;
    const spec = { width: W, height: H, steps_per_px: steps / r.w, version: found.version,
      rooms: rooms.map(({ x, y, w, h: hh, name }) => ({ x, y, w, h: hh, name })),
      doors: doors.map(({ x, y, a, b, name }) => ({ x, y, a, b, name })), gate };
    let data;
    try { data = await api.post('/api/homemap/from_image', { spec }); } catch (e) { err.textContent = e.message; make.disabled = false; return; }
    m.close();
    toast('Your new home map is ready. Check it in the 2D editor and add your furniture.', 'ok');
    onDone(data);
  });

  const m = modal({
    heading: 'Check what SENSE found', headIcon: 'map',
    body: [
      h('p', { class: 'small' }, `SENSE found ${rooms.length} room${rooms.length === 1 ? '' : 's'} and ${doors.length} door${doors.length === 1 ? '' : 's'}`,
        found.read_names ? ', and read some names from the picture.' : '.', ' Fix anything that is wrong: draw a missing room, add a missing door, remove extras.'),
      h('div', { class: 'row' }, toolBtns, h('span', { class: 'muted small' }, 'Green dots are doors, amber dots are outside doors.')),
      pictureBox,
      h('div', { class: 'grid cols-2 homemap-import-cols' },
        h('div', { class: 'stack' }, h('h3', { class: 'homemap-import-h' }, 'Rooms'), roomList),
        h('div', { class: 'stack' }, h('h3', { class: 'homemap-import-h' }, 'Doors'), doorList,
          h('h3', { class: 'homemap-import-h' }, 'Size'),
          h('div', { class: 'grid cols-2 homemap-fields' },
            h('div', { class: 'field' }, h('label', { for: 'hm-imp-scale-room' }, 'This room…'), scaleRoom),
            h('div', { class: 'field' }, h('label', { for: 'hm-imp-scale-steps' }, '…is this many steps wide (left to right)'), scaleSteps)))),
      err],
    actions: [h('button', { class: 'btn ghost', type: 'button', onclick: () => m.close() }, 'Cancel'), make],
  });
  m.box.classList.add('modal-wide');
  renderAll();
}
