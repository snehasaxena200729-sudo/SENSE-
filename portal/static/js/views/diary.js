// Daily diary: the user's day as SENSE remembers it (reminders done or missed, people it
// recognised, payments, notes, emergency alerts), the words SENSE says for "tell me about
// my day", a note from the guardian, and the nightly diary setting.
import * as api from '../api.js';
import { h, icon, mount, loading, errorState, empty, card, badge, toast, clock, stat } from '../ui.js';

const GROUP = {
  reminder: ['bell', 'Reminder'], people: ['users', 'People'], money: ['send', 'Money'],
  sos: ['sos', 'Emergency'], note: ['edit', 'Note'], other: ['activity', ''],
};
const TONE = { done: 'ok', no_answer: 'amber', missed: 'amber', failed: 'rose', request: 'amber', opened: 'amber',
  sos: 'rose', stranger: 'amber' };
const LABEL = { done: 'Done', no_answer: 'No answer', missed: 'Missed', visit: 'Visit', regular: 'On and off',
  stranger: 'Unfamiliar', paid: 'Paid', received: 'Received', refund: 'Refund', failed: 'Failed',
  request: 'Request', opened: 'Not confirmed', sos: 'SOS', note: 'Note' };

function todayIso(offset = 0) {
  const d = new Date();
  d.setDate(d.getDate() + offset);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

export default function diary(el) {
  let data = null;
  let day = 'today';
  let timer = null;
  mount(el, loading());

  async function load() {
    try { data = await api.get(`/api/diary?day=${encodeURIComponent(day)}`); }
    catch (e) { mount(el, errorState(e.message, load)); return; }
    render();
  }

  function dayPicker() {
    const pick = h('input', { class: 'input diary-day', type: 'date', id: 'diary-day', value: data.date,
      max: todayIso(), min: todayIso(-60), 'aria-label': 'Choose a day' });
    pick.addEventListener('change', () => { if (pick.value) { day = pick.value; load(); } });
    const btn = (label, value) => h('button', {
      class: `btn sm ${data.offset === (value === 'today' ? 0 : -1) ? 'primary' : 'ghost'}`,
      onclick: () => { day = value; load(); } }, label);
    return h('div', { class: 'row' }, btn('Today', 'today'), btn('Yesterday', 'yesterday'), pick);
  }

  function timeline() {
    if (!data.entries.length) {
      return empty('history', 'Nothing in the diary for this day',
        'SENSE writes down reminders the user finishes, people it recognises by face, payments from their phone, ' +
        'emergency alerts, and notes.');
    }
    return h('ul', { class: 'timeline' }, data.entries.map((e) => {
      const [ic, group] = GROUP[e.group] || GROUP.other;
      const del = e.note_id ? h('button', { class: 'btn ghost sm', 'aria-label': 'Delete this note', onclick: async () => {
        try { data = await api.post(`/api/diary/notes/${e.note_id}/delete`, {}); toast('Note deleted.', 'ok'); render(); }
        catch (ex) { toast(ex.message, 'error'); }
      } }, icon('trash', 'sm')) : null;
      return h('li', {}, h('span', { class: 't' }, clock(e.ts)),
        h('span', { class: 'row' }, icon(ic, 'sm'), h('span', { class: 'grow' }, ((t) => t.charAt(0).toUpperCase() + t.slice(1))(e.text.replace(/^(At|From) [^,]+, /, ''))),
          badge(LABEL[e.kind] || group, TONE[e.kind] || ''), del));
    }));
  }

  function noteCard() {
    const text = h('input', { class: 'input', id: 'diary-note', maxlength: '200', required: true, autocomplete: 'off',
      placeholder: 'e.g. Physiotherapy at 11, went well' });
    const btn = h('button', { class: 'btn primary', type: 'submit' }, icon('edit', 'sm'), 'Add to today');
    async function submit(e) {
      e.preventDefault();
      btn.disabled = true;
      try {
        data = await api.post('/api/diary/note', { text: text.value });
        day = 'today';
        text.value = '';
        toast('Note added. SENSE will say it as “your guardian noted …”.', 'ok');
        render();
      } catch (ex) { toast(ex.message, 'error'); } finally { btn.disabled = false; }
    }
    return card('edit', 'Add a note', 'Goes into today’s diary',
      h('form', { class: 'stack', onsubmit: submit },
        h('div', { class: 'field' }, h('label', { for: 'diary-note' }, 'Note'), text),
        h('div', { class: 'row' }, btn),
        h('p', { class: 'muted small' }, 'They can add one by voice too: “Note that I paid the milkman 60 rupees” ',
          'or “Diary mein likho …”.')));
  }

  function nightlyCard() {
    const on = h('input', { type: 'checkbox', id: 'diary-on', checked: data.nightly.on });
    const at = h('input', { class: 'input', type: 'time', id: 'diary-time', value: data.nightly.time, min: '17:00', max: '23:59' });
    const btn = h('button', { class: 'btn', type: 'submit' }, icon('check', 'sm'), 'Save');
    async function submit(e) {
      e.preventDefault();
      btn.disabled = true;
      try {
        data = await api.post('/api/diary/nightly', { on: on.checked, time: at.value });
        day = 'today';
        toast(data.nightly.on ? `SENSE will tell them about their day at ${at.value}.` : 'Nightly diary turned off.', 'ok');
        render();
      } catch (ex) { toast(ex.message, 'error'); } finally { btn.disabled = false; }
    }
    return card('clock', 'Nightly diary', data.nightly.on ? `On, at ${data.nightly.time}` : 'Off',
      h('form', { class: 'stack', onsubmit: submit },
        h('label', { class: 'row', for: 'diary-on' }, on, h('span', {}, 'Say the day aloud every evening')),
        h('div', { class: 'field' }, h('label', { for: 'diary-time' }, 'Time (5 PM to midnight)'), at),
        h('div', { class: 'row' }, btn),
        h('p', { class: 'muted small' }, 'Said once, only when SENSE is quiet and nothing is unsafe, never in quiet mode. ',
          'By voice: “Tell me about my day every night at 9”.')));
  }

  function render() {
    const c = data.counts || {};
    const stats = h('div', { class: 'grid cols-4' },
      stat('cyan', 'bell', 'Reminders', String(c.reminder || 0)),
      stat('teal', 'users', 'People', String(c.people || 0)),
      stat('amber', 'send', 'Spent', data.spent ? `₹${data.spent.toLocaleString('en-IN')}` : '₹0'),
      stat('rose', 'sos', 'Emergencies', String(c.sos || 0)));
    mount(el, h('div', { class: 'stack' },
      h('div', { class: 'row' }, h('h2', { class: 'grow' }, `${data.label}`), dayPicker()),
      stats,
      h('div', { class: 'grid wide-left' },
        card('history', 'Timeline', `${data.entries.length} entr${data.entries.length === 1 ? 'y' : 'ies'}`, timeline()),
        h('div', { class: 'stack' },
          card('volume', 'What SENSE says', '“Tell me about my day”', h('p', {}, data.spoken)),
          noteCard(), nightlyCard()))));
  }

  load();
  timer = setInterval(() => { if (!el.contains(document.activeElement)) load(); }, 20000);
  return () => clearInterval(timer);
}
