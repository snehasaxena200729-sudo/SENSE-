// Reminders: what SENSE will remind the user about, and adding one for them
// ("take your medicine at 9 PM"). SENSE says a new one aloud once, then at the time.
import * as api from '../api.js';
import { h, icon, mount, loading, errorState, empty, card, badge, toast, dateTime } from '../ui.js';

const STATE = { done: ['Done', 'ok'], cancelled: ['Cancelled', ''], missed: ['Missed', 'amber'] };

export default function reminders(el) {
  let data = null;
  let timer = null;
  mount(el, loading());

  async function load() {
    try { data = await api.get('/api/reminders'); } catch (e) { mount(el, errorState(e.message, load)); return; }
    render();
  }

  function addCard() {
    const task = h('input', { class: 'input', id: 'rem-task', maxlength: '120', required: true,
      placeholder: 'e.g. take your medicine', autocomplete: 'off' });
    const at = h('input', { class: 'input', id: 'rem-time', type: 'time', required: true, value: '21:00' });
    const when = h('select', { class: 'input', id: 'rem-when' },
      h('option', { value: 'today' }, 'Today'), h('option', { value: 'tomorrow' }, 'Tomorrow'),
      h('option', { value: 'daily' }, 'Every day'));
    const btn = h('button', { class: 'btn primary', type: 'submit' }, icon('bell', 'sm'), 'Add reminder');
    async function submit(e) {
      e.preventDefault();
      btn.disabled = true;
      try {
        data = await api.post('/api/reminders/add', { task: task.value, time: at.value, when: when.value });
        toast('Reminder added. SENSE will say it aloud once now, and again at the time.', 'ok');
        task.value = '';
        render();
      } catch (ex) { toast(ex.message, 'error'); } finally { btn.disabled = false; }
    }
    return card('bell', 'Add a reminder', 'Said aloud by SENSE at that time (the SENSE computer’s clock)',
      h('form', { class: 'stack', onsubmit: submit },
        h('div', { class: 'field' }, h('label', { for: 'rem-task' }, 'Remind them to'), task),
        h('div', { class: 'row' },
          h('div', { class: 'field' }, h('label', { for: 'rem-time' }, 'Time'), at),
          h('div', { class: 'field' }, h('label', { for: 'rem-when' }, 'When'), when)),
        h('div', { class: 'row' }, btn),
        h('p', { class: 'muted small' }, 'They can also say: “Remind me to take my medicine at 9 PM”. ',
          'For anything that must not be missed, also set an alarm on their phone: SENSE only speaks while it is running.')));
  }

  function render() {
    const list = data.active.length
      ? h('div', { class: 'list' }, data.active.map((r) => h('div', { class: 'list-item' },
          h('div', { class: 'avatar' }, icon(r.repeat === 'daily' ? 'history' : 'clock')),
          h('div', { class: 'main-text' }, h('div', { class: 'title' }, r.task),
            h('div', { class: 'meta' }, [r.when, r.source === 'guardian' ? 'added here' : 'added by voice'].join(' · '))),
          h('button', { class: 'btn ghost sm', 'aria-label': `Cancel the reminder to ${r.task}`, onclick: async () => {
            try { data = await api.post(`/api/reminders/${r.id}/cancel`, {}); toast('Reminder cancelled.', 'ok'); render(); }
            catch (ex) { toast(ex.message, 'error'); }
          } }, icon('x', 'sm'), 'Cancel'))))
      : empty('bell', 'No reminders', 'Add one here, or say “Remind me to … at 9 PM”.');
    const recent = data.recent.length
      ? h('ul', { class: 'timeline' }, data.recent.map((r) => {
          const [txt, tone] = STATE[r.state] || [r.state, ''];
          return h('li', {}, h('span', { class: 't', title: dateTime(r.due) }, dateTime(r.due)),
            h('span', {}, r.task, ' '), badge(txt, tone));
        }))
      : h('p', { class: 'muted small' }, 'Nothing yet.');
    mount(el, h('div', { class: 'stack' },
      h('div', { class: 'grid wide-left' },
        card('clock', 'Upcoming', `${data.active.length} active`, list),
        addCard()),
      card('history', 'Recent', 'Done, cancelled or missed. Nothing is deleted.', recent)));
  }

  load();
  timer = setInterval(() => { if (!el.contains(document.activeElement)) load(); }, 15000);
  return () => clearInterval(timer);
}
