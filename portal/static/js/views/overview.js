// Overview: is SENSE running, where is the user, who is around, what changed.
import * as api from '../api.js';
import { h, icon, mount, loading, errorState, empty, card, ago, clock, title, toast } from '../ui.js';

const EVENT_WORDS = { APPEARED: 'appeared', MOVED: 'moved', GONE: 'is gone', OUT_OF_VIEW: 'out of view', RETURNED: 'came back' };

export function eventLine(e) {
  const what = title(e.name || 'Something');
  const verb = EVENT_WORDS[e.event] || String(e.event || '').toLowerCase().replace(/_/g, ' ');
  // change awareness: "Red Chair moved: was next to the white bed, now to the left of the table"
  if (e.event === 'MOVED' && e.detail && e.detail.startsWith('from ')) {
    return `${what} moved: was ${e.detail.slice(5)}${e.zone ? `, now ${e.zone}` : ''}`;
  }
  return `${what} ${verb}${e.zone ? ` (${e.zone})` : ''}`;
}

function ledgerCell(ic, label, value, hint, isAlert = false) {
  return h('div', { class: `ledger-cell${isAlert ? ' is-alert' : ''}` },
    h('div', { class: 'ledger-head' }, icon(ic, 'sm'), h('span', {}, label)),
    h('div', { class: 'ledger-val' }, value),
    hint ? h('div', { class: 'ledger-hint' }, hint) : null);
}

export default function overview(el) {
  let timer = null;
  mount(el, loading());

  async function load() {
    let o;
    try { o = await api.get('/api/overview'); } catch (e) { mount(el, errorState(e.message, load)); return; }
    const st = o.status || {};
    const running = st.running;

    const actions = h('div', { class: 'row' },
      o.unknown_count ? h('a', { class: 'btn primary', href: '#/people' }, icon('user-q', 'sm'), `Review ${o.unknown_count} unknown ${o.unknown_count === 1 ? 'person' : 'people'}`) : null,
      h('button', { class: 'btn', onclick: ping }, icon('bell', 'sm'), 'Ping the device'),
      h('a', { class: 'btn', href: '#/live' }, icon('eye', 'sm'), 'Live environment'));

    const heroArt = h('div', { class: 'overview-hero-art' },
      h('div', { class: 'hero-art-fallback', 'aria-hidden': 'true' }));
    const heroImg = h('img', {
      src: '/static/img/story/scene5-caretaker.webp',
      width: '1280',
      height: '720',
      alt: 'Caretaker checking her laptop while a gold vignette shows Dadaji and guide dog Sunny at home',
    });
    heroImg.addEventListener('error', () => heroArt.classList.add('no-art'));
    heroArt.prepend(heroImg);

    const statusLine = running
      ? `SENSE updated ${ago(st.ts)}${o.current_room ? ` · ${o.current_room}` : ''}.`
      : 'SENSE is not running on its computer right now.';

    const hero = h('section', { class: 'overview-hero', 'aria-label': 'Guardian overview' },
      h('div', { class: 'overview-hero-copy' },
        h('div', { class: 'overview-eyebrow' }, 'Care journal · Watchful presence'),
        h('h2', { class: 'overview-hero-title' }, 'Morning check-in'),
        h('p', { class: 'overview-hero-note' }, statusLine),
        actions),
      heroArt);

    const ledger = h('section', { class: 'journal-ledger', 'aria-label': 'Household status' },
      h('div', { class: 'ledger-grid cols-4' },
        ledgerCell('shield', 'SENSE system', running ? 'Running' : 'Not running',
          running ? `Updated ${ago(st.ts)}` : 'Start sense_master.py on the SENSE computer'),
        ledgerCell('camera', 'Camera', running ? 'On' : 'Off',
          running ? (st.source || 'camera') + (st.face_recognition ? ' · face recognition on' : ' · face recognition off') : 'No live data'),
        ledgerCell('pin', 'Current room', o.current_room || 'Unknown',
          o.rooms.length ? `${o.rooms.length} room${o.rooms.length === 1 ? '' : 's'} taught` : 'Teach rooms by voice: “This room is the kitchen”'),
        o.sos.active
          ? ledgerCell('sos', 'SOS', 'Active', `Since ${clock(o.sos.timestamp)}`, true)
          : ledgerCell('check', 'SOS', 'All clear', o.sos.guardian_contact_ready ? 'Telegram/SMS alerts ready' : 'Alerts not set up yet')),
      h('div', { class: 'ledger-grid cols-3' },
        ledgerCell('users', 'People in view', String(o.people_in_view),
          o.named_in_view.length ? `Recognised: ${o.named_in_view.join(', ')}` : running ? 'Nobody recognised right now' : '—'),
        ledgerCell('check', 'Registered people', String(o.registered_count), 'Recognised by face'),
        ledgerCell('user-q', 'Unknown people', String(o.unknown_count),
          o.unknown_present ? `${o.unknown_present} here right now` : o.unknown_count ? 'Waiting for you to identify them' : 'Nobody to review')));

    const events = o.events.length
      ? h('ul', { class: 'timeline' }, o.events.map((e) => h('li', {}, h('span', { class: 't' }, clock(e.timestamp)), h('span', {}, eventLine(e)))))
      : empty('activity', 'No changes yet', 'Moves, arrivals and departures will appear here.');
    const voice = o.voice.query
      ? h('div', { class: 'stack' },
          h('div', { class: 'row' }, icon('mic', 'sm'), h('span', { class: 'muted small' }, `User asked ${ago(o.voice.ts)}`)),
          h('div', {}, `“${o.voice.query}”`),
          h('div', { class: 'row' }, icon('volume', 'sm'), h('span', { class: 'muted small' }, 'SENSE replied')),
          h('div', {}, o.voice.reply ? `“${o.voice.reply}”` : '—'))
      : empty('chat', 'No questions yet', 'The last thing the user asked SENSE will show here.');

    mount(el, h('div', { class: 'stack' }, hero, ledger,
      h('div', { class: 'grid wide-left' },
        card('activity', 'Recent environmental events', 'What SENSE noticed', events),
        card('chat', 'Last conversation', 'Voice questions and answers', voice))));
  }

  async function ping() {
    try { await api.post('/api/ping'); toastOk('The SENSE computer played a chime and said “Caregiver pinged your device.”'); }
    catch (e) { toastErr(e.message); }
  }

  load();
  timer = setInterval(load, 5000);
  return () => clearInterval(timer);
}

const toastOk = (m) => toast(m, 'ok');
const toastErr = (m) => toast(m, 'error');
