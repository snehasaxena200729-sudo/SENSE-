// Diary: the day as Sense remembers it (reminders, visits, payments, notes, emergencies), the
// words Sense says for "tell me about my day", notes from the guardian, the nightly diary, and
// the reminders themselves.
import * as api from '../api.js';
import { h, icon, mount, redraw, changes, pageHead, loading, errorState, empty, section, row, wide, badge, toast, clock, dateTime } from '../ui.js';
import { headArt, tile } from '../scenes.js';
import { diaryLine, pictureFor, many } from '../words.js';
import { arrive } from '../motion.js';

const LABEL = { done: ['Done', 'ok'], no_answer: ['No answer', 'amber'], missed: ['Missed', 'amber'], stranger: ['Not recognised', 'amber'],
  failed: ['Failed', 'rose'], request: ['Asked for money', 'amber'], opened: ['Not confirmed', 'amber'], sos: ['Emergency', 'rose'] };
const STATE = { done: ['Done', 'ok'], cancelled: ['Cancelled', ''], missed: ['Missed', 'amber'] };

function isoDay(offset = 0) {
  const d = new Date();
  d.setDate(d.getDate() + offset);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

export default function diary(el) {
  let data = null, reminders = null;
  let day = 'today';
  let stopped = false;
  const newDay = changes(), newReminders = changes();

  // ---------------------------------------------------------------- the frame stays, the lists redraw,
  // so a half-written note or reminder is never wiped by a refresh
  const pick = h('input', { class: 'input diary-day', type: 'date', 'aria-label': 'Choose a day', onchange: () => { if (pick.value) go(pick.value); } });
  const dayBtn = (label, value) => h('button', { type: 'button', onclick: () => go(value) }, label);
  const today = dayBtn('Today', 'today'), yesterday = dayBtn('Yesterday', 'yesterday');
  const head = pageHead({ tone: 'diary', heading: 'Today', sub: 'Opening the diary…', art: headArt('diary'),
    extra: h('div', { class: 'subnav' }, h('div', { class: 'segmented', role: 'group', 'aria-label': 'Day' }, today, yesterday), pick) });
  const entries = h('div'), spoken = h('p'), coming = h('div'), recent = h('div');
  const nightOn = h('button', { class: 'switch', type: 'button', role: 'switch', 'aria-checked': 'false', 'aria-label': 'Say the day aloud every evening', onclick: () => saveNightly(nightOn.getAttribute('aria-checked') !== 'true') });
  const nightAt = h('input', { class: 'input', type: 'time', id: 'diary-time', min: '17:00', max: '23:59' });
  const page = h('div', { class: 'page-body' }, loading());
  mount(el, head.el, page);

  function build() {
    const rows = [
      wide(section('What happened', null, h('div', { class: 'stack fill' }, entries, noteForm()), null, 'book marigold'),
        h('div', { class: 'floor' },
          section('What Sense says', 'When they ask “Tell me about my day”', h('div', { class: 'panel' }, spoken), null, 'volume blush'),
          section('Every evening', null, nightlyForm(), null, 'moon sage'))),
      row(section('Coming up', 'Reminders Sense will say out loud', coming, null, 'bell marigold'),
        section('Add a reminder', 'Sense says it at the time', reminderForm(), null, 'plus sage'),
        section('Past reminders', 'How the last ones went', recent, null, 'history blush'))];
    mount(page, rows);
    arrive(rows);
  }

  const go = (value) => { day = value; load(); };

  async function load() {
    const asked = day;
    let d, r;
    try { [d, r] = await Promise.all([api.get(`/api/diary?day=${encodeURIComponent(day)}`), api.get('/api/reminders')]); } catch (e) {
      if (stopped) return;
      if (!data) mount(page, errorState(e.message, load)); else if (asked !== shownDay) toast(e.message, 'error');
      return;
    }
    if (stopped || asked !== day) return;
    showDay(d);
    showReminders(r);
  }

  let shownDay = null;
  function showDay(d) {
    if (!data) { data = d; build(); }
    data = d;
    shownDay = day;
    if (!newDay(data)) return;
    const c = data.counts || {};
    head.set(data.label, `${[c.reminder ? many(c.reminder, 'reminder') : 'No reminders', c.people ? many(c.people, 'visit') : 'no visits',
      data.spent ? `₹${data.spent.toLocaleString('en-IN')} spent` : 'nothing spent', c.sos ? many(c.sos, 'emergency', 'emergencies') : 'no emergencies'].join(', ')}.`);
    today.setAttribute('aria-pressed', String(data.offset === 0));
    yesterday.setAttribute('aria-pressed', String(data.offset === -1));
    Object.assign(pick, { min: isoDay(-60), max: isoDay(), value: data.date });
    spoken.textContent = `“${data.spoken}”`;
    if (document.activeElement !== nightAt) nightAt.value = data.nightly.time;
    nightOn.setAttribute('aria-checked', String(data.nightly.on));
    redraw(entries, data.entries.length ? h('ul', { class: 'day-list' }, data.entries.map(entry))
      : empty('Nothing written down', 'Finished reminders, visits, payments, notes and emergencies go in here.'));
  }

  function entry(e) {
    const label = LABEL[e.kind];
    return h('li', {}, h('span', { class: 'muted' }, clock(e.ts)), tile(pictureFor(e.group), true),
      h('div', { class: 'row' }, h('span', { class: 'grow' }, diaryLine(e)), label ? badge(...label) : null,
        e.note_id ? h('button', { class: 'btn ghost sm', type: 'button', 'aria-label': 'Delete this note', onclick: () => deleteNote(e.note_id) }, 'Delete') : null));
  }

  async function deleteNote(id) {
    try { showOwn(await api.post(`/api/diary/notes/${id}/delete`, {})); toast('Note deleted.', 'ok'); } catch (e) { toast(e.message, 'error'); }
  }
  // the server answers a change with today's diary
  function showOwn(d) { day = d.offset === 0 ? 'today' : d.offset === -1 ? 'yesterday' : d.date; showDay(d); }

  // Runs a form's save with its button held down until the answer is in.
  const onSave = (btn, save) => async (e) => {
    e.preventDefault();
    btn.disabled = true;
    try { await save(); } catch (ex) { toast(ex.message, 'error'); } finally { btn.disabled = false; }
  };

  function noteForm() {
    const text = h('input', { class: 'input', id: 'diary-note', maxlength: '200', required: true, autocomplete: 'off', placeholder: 'Physiotherapy at 11, went well' });
    const btn = h('button', { class: 'btn primary', type: 'submit' }, 'Add to today');
    return h('form', { class: 'stack foot note-form', onsubmit: onSave(btn, async () => {
      showOwn(await api.post('/api/diary/note', { text: text.value }));
      text.value = '';
      toast('Note added to today.', 'ok');
    }) },
    h('div', { class: 'field' }, h('label', { for: 'diary-note' }, 'Add a note'), h('div', { class: 'inline-form' }, text, btn),
      h('div', { class: 'help' }, 'Sense reads it as “your guardian noted…”. They can add one too: “Note that I paid the milkman 60 rupees”, or “Diary mein likho…”.')));
  }

  async function saveNightly(on) {
    const was = nightOn.getAttribute('aria-checked');
    nightOn.setAttribute('aria-checked', String(on));
    try {
      showOwn(await api.post('/api/diary/nightly', { on, time: nightAt.value }));
      toast(on ? `Sense will tell them about their day at ${nightAt.value}.` : 'The evening diary is off.', 'ok');
    } catch (e) { nightOn.setAttribute('aria-checked', was); toast(e.message, 'error'); }
  }

  function nightlyForm() {
    const btn = h('button', { class: 'btn', type: 'submit' }, 'Save the time');
    return h('form', { class: 'stack', onsubmit: onSave(btn, () => saveNightly(nightOn.getAttribute('aria-checked') === 'true')) },
      h('div', { class: 'row between' }, h('strong', {}, 'Say the day aloud'), nightOn),
      h('div', { class: 'field' }, h('label', { for: 'diary-time' }, 'Time, from 5 PM to midnight'), h('div', { class: 'inline-form' }, nightAt, btn)),
      h('p', { class: 'muted small' }, 'Said once, when nothing else is going on, and never in quiet mode. By voice: “Tell me about my day every night at 9”.'));
  }

  // ---------------------------------------------------------------- reminders
  function showReminders(r) {
    reminders = r;
    if (!newReminders(reminders)) return;
    redraw(coming, reminders.active.length ? h('div', { class: 'list' }, reminders.active.map((x) => h('div', { class: 'list-item' },
      h('div', { class: 'main-text' }, h('div', { class: 'title' }, x.task), h('div', { class: 'meta' }, `${x.when}, ${x.source === 'guardian' ? 'added here' : 'added by voice'}`)),
      h('button', { class: 'btn ghost sm', type: 'button', 'aria-label': `Cancel the reminder to ${x.task}`, onclick: async () => {
        try { showReminders(await api.post(`/api/reminders/${x.id}/cancel`, {})); toast('Reminder cancelled.', 'ok'); } catch (e) { toast(e.message, 'error'); }
      } }, 'Cancel')))) : empty('No reminders', 'Add one here, or they can say “Remind me to call Riya at 9 PM”.'));
    redraw(recent, reminders.recent.length ? h('div', { class: 'list' }, reminders.recent.map((x) => h('div', { class: 'list-item' },
      h('div', { class: 'main-text' }, h('div', { class: 'title' }, x.task), h('div', { class: 'meta' }, dateTime(x.due))), badge(...(STATE[x.state] || [x.state])))))
      : h('p', { class: 'muted' }, 'None yet.'));
  }

  function reminderForm() {
    const task = h('input', { class: 'input', id: 'rem-task', maxlength: '120', required: true, placeholder: 'take your medicine', autocomplete: 'off' });
    const at = h('input', { class: 'input', id: 'rem-time', type: 'time', required: true, value: '21:00' });
    const when = h('select', { class: 'input', id: 'rem-when' },
      h('option', { value: 'today' }, 'Today'), h('option', { value: 'tomorrow' }, 'Tomorrow'), h('option', { value: 'daily' }, 'Every day'));
    const btn = h('button', { class: 'btn primary', type: 'submit' }, icon('bell', 'sm'), 'Add reminder');
    return h('form', { class: 'stack', onsubmit: onSave(btn, async () => {
      showReminders(await api.post('/api/reminders/add', { task: task.value, time: at.value, when: when.value }));
      toast('Added. Sense says it once now, and again at the time.', 'ok');
      task.value = '';
    }) },
    h('div', { class: 'field' }, h('label', { for: 'rem-task' }, 'Remind them to'), task),
    h('div', { class: 'grid cols-2' },
      h('div', { class: 'field' }, h('label', { for: 'rem-time' }, 'Time'), at),
      h('div', { class: 'field' }, h('label', { for: 'rem-when' }, 'When'), when)),
    h('div', {}, btn),
    h('p', { class: 'muted small' }, 'For anything that must not be missed, set an alarm on their phone too. Sense only speaks while it is running.'));
  }

  load();
  const timer = setInterval(load, 15000);
  return { stop() { stopped = true; clearInterval(timer); } };
}
