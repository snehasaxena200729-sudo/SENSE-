// Camera and things: the optional camera picture, what is in view, and every thing Sense
// remembers with the place it was last seen.
import * as api from '../api.js';
import { h, icon, mount, redraw, changes, loading, errorState, empty, section, wide, badge, ago, clock, dateTime, title, toast } from '../ui.js';
import { eventLine, forGuardian, many } from '../words.js';
import { arrive } from '../motion.js';

const STATUS = { VISIBLE: ['In view', 'ok'], OUT_OF_VIEW: ['Out of sight', ''], GONE: ['Gone', 'amber'], MOVED: ['Moved', 'amber'] };
const LEVELS = { quiet: 'Quiet', normal: 'Normal', verbose: 'Talkative' };

export default function things(el) {
  let live = null, memory = null;
  let filter = '', room = 'All rooms';
  let frameUrl = null, stopped = false;
  const newLive = changes(), newMemory = changes();
  const camera = h('div', { class: 'slot' }), now = h('div', { class: 'slot' }), found = h('div'), rooms = h('div', { class: 'chips', role: 'group', 'aria-label': 'Room' }), rest = h('div', { class: 'slot' }), changed = h('div', { class: 'slot' });
  const search = h('input', { class: 'input', type: 'search', id: 'find-thing', placeholder: 'keys, water bottle…',
    oninput: () => { filter = search.value; drawFound(); } });
  mount(el, loading());

  async function loadLive() {
    let d;
    try { d = await api.get('/api/live'); } catch (e) { if (!live && !stopped) mount(el, errorState(e.message, loadAll)); return; }
    if (stopped) return;
    live = d;
    build();
    if (newLive(live)) drawLive();
    const img = camera.querySelector('.live-frame img');
    if (img) fetchFrame(img);
  }
  async function loadMemory() {
    let d;
    try { d = await api.get('/api/memory'); } catch (e) { if (!memory && !stopped) mount(el, errorState(e.message, loadAll)); return; }
    if (stopped) return;
    memory = d;
    build();
    if (newMemory(memory)) { drawRooms(); drawFound(); drawRest(); }
  }
  const loadAll = () => { loadLive(); loadMemory(); };

  let built = false;
  function build() {
    if (built || !live || !memory) return;
    built = true;
    const all = section('Every thing Sense remembers', null, h('div', { class: 'stack' },
      h('div', { class: 'field' }, h('label', { for: 'find-thing' }, 'Find a thing'), search), rooms, found), null, 'box marigold');
    const rows = [wide(camera, now), wide(all, rest), changed];
    mount(el, h('div', { class: 'floor' }, rows));
    arrive(rows);
    drawLive(); drawRooms(); drawFound(); drawRest();
  }

  // ---------------------------------------------------------------- camera and now
  function drawLive() {
    if (!built) return;
    const st = live.status || {};
    const frame = h('div', { class: 'live-frame' });
    if (!live.live_view_enabled) {
      frame.append(empty('The camera picture is off', 'It is private unless you turn it on. Only signed-in guardians can see it, and it never leaves the Sense computer.',
        h('button', { class: 'btn primary', type: 'button', onclick: () => setPicture(true) }, icon('eye', 'sm'), 'Turn it on')));
    } else if (!st.running) {
      frame.append(empty('Sense is off', 'The camera picture appears when Sense is running.'));
    } else if (!live.frame_available) {
      frame.append(h('div', { class: 'loading' }, h('div', { class: 'spinner', 'aria-hidden': 'true' }), 'Waiting for the camera…'));
    } else {
      const img = h('img', { alt: 'What the Sense camera sees, updated every second' });
      if (frameUrl) img.src = frameUrl;
      frame.append(img);
    }
    redraw(camera, section('Camera', live.live_view_enabled ? 'About one picture a second' : null, frame,
      live.live_view_enabled ? h('button', { class: 'btn sm', type: 'button', onclick: () => setPicture(false) }, 'Turn off') : null, 'eye sage'));

    const row = (k, v) => h('div', {}, h('dt', {}, k), h('dd', {}, v));
    const named = st.named_in_view || [];
    const seen = live.visible.slice(0, 12);
    redraw(now, section('In view now', st.ts ? `Sense last reported ${ago(st.ts)}` : 'Sense has not run yet', h('div', { class: 'stack' },
      h('dl', { class: 'kv' },
        row('Sense', st.running ? 'On' : 'Off'),
        row('Camera', st.running ? title(st.source || 'On') : 'Off'),
        row('Room', st.room || 'Not known'),
        st.running ? row('People', st.people_in_view ? `${st.people_in_view}${named.length ? ` (${named.join(', ')})` : ''}` : 'Nobody') : null,
        st.running && st.unknown_in_view ? row('Not recognised', String(st.unknown_in_view)) : null,
        st.running ? row('Recognising faces', st.face_recognition ? 'On' : 'Off') : null,
        st.running && st.alert_level ? row('How much Sense talks', LEVELS[st.alert_level] || title(st.alert_level)) : null,
        st.running && (st.objects_in_view || []).length ? row('Kinds of things', st.objects_in_view.map(title).join(', ')) : null),
      seen.length ? h('div', { class: 'list' }, seen.map((i) => h('div', { class: 'list-item' }, h('div', { class: 'main-text' },
        h('div', { class: 'title' }, i.name), h('div', { class: 'meta' }, where(i))))))
        : h('p', { class: 'muted' }, 'No things in view.')), null, 'now marigold'));
  }

  function where(i, seen) {
    const bits = [i.zone ? forGuardian(i.zone) : null, i.dist_feet ? `about ${i.dist_feet} ft away` : null,
      i.room !== 'Unassigned' ? `in ${i.room}` : null, seen ? `seen ${ago(i.last_seen)}` : null].filter(Boolean).join(', ');
    return bits.charAt(0).toUpperCase() + bits.slice(1);
  }

  async function fetchFrame(img) {
    // fetch, then a blob address: a missing picture never shows as broken
    try {
      const r = await fetch(`/api/live/frame?t=${Date.now()}`, { credentials: 'same-origin' });
      if (!r.ok || stopped) return;
      const url = URL.createObjectURL(await r.blob());
      img.src = url;
      if (frameUrl) URL.revokeObjectURL(frameUrl);
      frameUrl = url;
    } catch (e) { /* next refresh */ }
  }

  async function setPicture(on) {
    try {
      await api.post('/api/settings/privacy', { live_view_enabled: on });
      toast(on ? 'The camera picture is on.' : 'The camera picture is off, and the last one was deleted.', 'ok');
      loadLive();
    } catch (e) { toast(e.message, 'error'); }
  }

  // ---------------------------------------------------------------- things remembered
  function drawRooms() {
    if (!built) return;
    const list = ['All rooms', ...Object.keys(memory.by_room).sort((a, b) => (a === 'Unassigned') - (b === 'Unassigned') || a.localeCompare(b))];
    if (!list.includes(room)) room = 'All rooms';
    redraw(rooms, list.map((r) => h('button', { class: 'chip', type: 'button', 'aria-pressed': String(r === room),
      onclick: () => { room = r; drawRooms(); drawFound(); } }, r === 'Unassigned' ? 'Room not known' : r)));
  }

  function drawFound() {
    if (!built) return;
    const q = filter.trim().toLowerCase();
    const items = memory.items.filter((i) => (room === 'All rooms' || i.room === room) && (!q || i.name.toLowerCase().includes(q)));
    if (!items.length) {
      mount(found, q || room !== 'All rooms' ? empty('Nothing found', 'Try another word or room.') : empty('Nothing yet', 'Things Sense sees are remembered here.'));
      return;
    }
    mount(found, h('div', { class: 'list' }, items.map((i) => {
      const [txt, tone] = STATUS[i.status] || [title(String(i.status || '').toLowerCase()), ''];
      return h('div', { class: 'list-item' },
        h('div', { class: 'main-text' }, h('div', { class: 'title' }, i.name), h('div', { class: 'meta' }, where(i, true))), badge(txt, tone));
    })));
  }

  function drawRest() {
    if (!built) return;
    redraw(rest, h('div', { class: 'floor' },
      section('Rooms', null, memory.rooms.length ? h('div', { class: 'list' }, memory.rooms.map((r) => h('div', { class: 'list-item' },
        h('div', { class: 'main-text' }, h('div', { class: 'title' }, r.name),
          h('div', { class: 'meta' }, `${many((memory.by_room[r.name] || []).length, 'thing')}, last here ${ago(r.last_declared_at)}`)),
        r.name === memory.current_room ? badge('Here now', 'ok') : null)))
        : empty('No rooms yet', 'Say “This room is the kitchen” and turn around slowly once.'), null, 'home sage'),
      section('Their own things', null, memory.personal_items.length
        ? h('ul', { class: 'timeline dates' }, memory.personal_items.map((p) => h('li', {}, h('span', { class: 't' }, title(p.category)), h('span', {}, p.name))))
        : h('p', { class: 'muted' }, 'Say “This is my water bottle” to teach Sense one.'), null, 'check blush')));
    redraw(changed, section('What changed', null, memory.events.length
      ? h('ul', { class: 'timeline split' }, memory.events.slice(0, 40).map((e) => h('li', {},
        h('span', { class: 't', title: dateTime(e.timestamp) }, clock(e.timestamp)), h('span', {}, eventLine(e)))))
      : h('p', { class: 'muted' }, 'Nothing has moved or gone missing.'), null, 'history blush'));
  }

  loadAll();
  const fast = setInterval(loadLive, 1500);
  const slow = setInterval(loadMemory, 10000);
  return { stop() { stopped = true; clearInterval(fast); clearInterval(slow); if (frameUrl) URL.revokeObjectURL(frameUrl); } };
}
