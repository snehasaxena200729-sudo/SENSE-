// Environmental Memory: objects and their last-known places, by room, and
// what changed.
import * as api from '../api.js';
import { h, icon, mount, loading, errorState, empty, card, badge, ago, clock, dateTime, title } from '../ui.js';
import { eventLine } from './overview.js';

const STATUS = { VISIBLE: ['Visible now', 'ok'], OUT_OF_VIEW: ['Out of view', ''], GONE: ['Gone', 'amber'], MOVED: ['Moved', 'violet'] };

export default function memory(el) {
  let filter = '';
  let room = 'All rooms';
  let data = null;
  let timer = null;
  mount(el, loading());

  async function load() {
    try { data = await api.get('/api/memory'); } catch (e) { mount(el, errorState(e.message, load)); return; }
    render();
  }

  function render() {
    const rooms = ['All rooms', ...Object.keys(data.by_room).sort((a, b) => (a === 'Unassigned') - (b === 'Unassigned') || a.localeCompare(b))];
    const search = h('input', { class: 'input', type: 'search', placeholder: 'Find an object, e.g. keys', value: filter,
      'aria-label': 'Find an object', oninput: (e) => { filter = e.target.value; drawItems(); } });
    const roomSel = h('div', { class: 'segmented', role: 'group', 'aria-label': 'Room' }, rooms.map((r) => h('button', {
      'aria-pressed': String(r === room), onclick: () => { room = r; render(); } }, r)));
    const itemsBox = h('div', {});
    function drawItems() {
      const q = filter.trim().toLowerCase();
      const items = data.items.filter((i) => (room === 'All rooms' || i.room === room) && (!q || i.name.toLowerCase().includes(q)));
      if (!items.length) { mount(itemsBox, empty('box', q ? 'No matching objects' : 'No objects remembered yet', q ? 'Try another word.' : 'Objects SENSE sees are remembered here.')); return; }
      mount(itemsBox, h('div', { class: 'list' }, items.map((i) => {
        const [txt, tone] = STATUS[i.status] || [title(String(i.status || '').toLowerCase()), ''];
        return h('div', { class: 'list-item' }, h('div', { class: 'avatar' }, icon('box')),
          h('div', { class: 'main-text' }, h('div', { class: 'title' }, i.name),
            h('div', { class: 'meta' }, [i.zone ? `last ${i.zone}` : null, i.dist_feet ? `about ${i.dist_feet} ft away` : null,
              i.room !== 'Unassigned' ? i.room : null, `seen ${ago(i.last_seen)}`].filter(Boolean).join(' · '))),
          badge(txt, tone));
      })));
    }
    drawItems();
    const roomsCard = data.rooms.length
      ? h('div', { class: 'list' }, data.rooms.map((r) => h('div', { class: 'list-item' }, h('div', { class: 'avatar' }, icon('pin')),
          h('div', { class: 'main-text' }, h('div', { class: 'title' }, r.name),
            h('div', { class: 'meta' }, `${(data.by_room[r.name] || []).length} objects · last here ${ago(r.last_declared_at)}`)),
          r.name === data.current_room ? badge('Current', 'cyan') : null)))
      : empty('pin', 'No rooms yet', 'Say “This room is the kitchen” and turn slowly once.');
    const changes = data.events.length
      ? h('ul', { class: 'timeline' }, data.events.slice(0, 40).map((e) => h('li', {}, h('span', { class: 't' }, clock(e.timestamp)),
          h('span', { title: dateTime(e.timestamp) }, eventLine(e)))))
      : empty('activity', 'No changes recorded', null);
    const personal = data.personal_items.length
      ? h('div', { class: 'chips' }, data.personal_items.map((p) => h('span', { class: 'chip' }, `${p.name} (${p.category})`)))
      : h('p', { class: 'muted small' }, 'Say “This is my water bottle” to teach a personal item.');
    mount(el, h('div', { class: 'stack' },
      h('div', { class: 'row' }, h('div', { class: 'grow' }, search), roomSel),
      h('div', { class: 'grid wide-left' },
        card('box', 'Objects and last-known locations', `${data.items.length} remembered`, itemsBox),
        h('div', { class: 'stack' },
          card('pin', 'Rooms', null, roomsCard),
          card('box', 'Personal items', null, personal))),
      card('history', 'Environmental changes', 'Moves, disappearances and returns', changes)));
    if (filter) { const s = el.querySelector('input[type=search]'); s.focus(); s.setSelectionRange(filter.length, filter.length); }
  }

  load();
  timer = setInterval(() => { if (!el.contains(document.activeElement)) load(); }, 10000);
  return () => clearInterval(timer);
}
