// Now: what is happening to the person Sense helps, in one picture and one sentence, then
// what the guardian can do about it. Sense writes its state every 2 seconds.
import * as api from '../api.js';
import { h, icon, mount, redraw, changes, loading, errorState, empty, section, row as panels, ago, clock, title, toast } from '../ui.js';
import { walkingScene, restingScene, dial, tile, voiceMark } from '../scenes.js';
import { eventLine, diaryLine, pictureFor, forGuardian, the, cap, lower, names, many } from '../words.js';
import { parallax, arrive } from '../motion.js';

const REFRESH_MS = 3000;
const DAY_REFRESH_MS = 30000;

export default function now(el) {
  let o = null, live = null, day = null;
  let shown = '';
  let stopped = false;
  const newWords = changes(), newBody = changes();
  const status = h('div', { class: 'moment-status', 'aria-label': 'Is everything on' });
  const heading = h('h1');
  const sub = h('p', { class: 'sub' });
  const saying = h('div', { class: 'saying' });
  const scene = h('div', { class: 'moment-scene' });
  const moment = h('section', { class: 'moment', 'aria-label': 'Right now' },
    scene, h('div', { class: 'moment-fade' }),
    h('div', { class: 'moment-words' }, status, heading, sub, saying),
    h('div', { class: 'moment-actions' }, h('button', { class: 'btn primary', type: 'button', onclick: ring }, icon('bell', 'sm'), 'Ring the device')));
  const body = h('div', { class: 'page-body' });
  mount(el, h('div', { class: 'page-state' }, loading()));

  async function load() {
    try {
      [o, live] = await Promise.all([api.get('/api/overview'), api.get('/api/live')]);
    } catch (e) {
      if (!stopped && !o) mount(el, h('div', { class: 'page-state' }, errorState(e.message, load)));
      return;                                      // a missed refresh keeps the last picture
    }
    if (stopped) return;
    const first = !moment.isConnected;
    if (first) {
      mount(el, moment, body);
      parallax(moment);
    }
    draw();
    if (first) {
      arrive(heading, sub, saying);
      loadDay();
    }
  }

  async function loadDay() {
    try { day = await api.get('/api/diary?day=today'); } catch (e) { return; }
    if (!stopped && o) draw();
  }

  function draw() {
    const m = momentNow(o, live);
    if (m.key !== shown) {
      shown = m.key;
      mount(scene, m.scene());
      moment.classList.toggle('asleep', !o.status.running);
    }
    if (newWords(o.status.running, m.key, m.heading, m.sub, m.saying, o.sos.guardian_contact_ready, o.status.face_recognition)) {
      const on = o.status.running;
      redraw(status, [
        ['Sense', on ? 'on' : 'off'], ['Camera', on ? 'on' : 'off'],
        on ? ['Faces', o.status.face_recognition ? 'on' : 'off'] : null,
        ['SOS alerts', o.sos.guardian_contact_ready ? 'ready' : 'not set up'],
      ].filter(Boolean).map(([k, v]) => h('span', { class: 'state' }, `${k} `, h('strong', {}, v))));
      heading.textContent = m.heading;
      sub.textContent = m.sub;
      mount(saying, h('div', { class: 'saying-who' }, voiceMark(m.saying.now), h('span', {}, m.saying.who)),
        m.saying.quote ? h('blockquote', {}, m.saying.quote) : null, m.saying.steps ? steps(m.saying.steps) : null);
    }
    if (newBody(o, live.visible, day)) drawBody();
  }

  function drawBody() {
    const first = !body.firstChild;
    const rows = [
      panels(around(), help(), changesList()),
      helped(),
    ];
    redraw(body, rows);
    if (first) arrive(rows);
  }

  // ---------------------------------------------------------------- around them
  function around() {
    const seen = o.status.running ? live.visible : [];
    const near = placeAround(seen);
    const who = o.people_in_view
      ? `${many(o.people_in_view, 'person', 'people')} in view${o.named_in_view.length ? `: ${names(o.named_in_view)}` : ', nobody Sense knows'}.`
      : 'Nobody else in view.';
    const knows = `Sense knows ${many(o.registered_count, 'person', 'people')} and ${many(o.rooms.length, 'room')}.`;
    const label = near.length ? near.map((n) => `${n.name} ${n.note}`).join(', ') : 'Nothing seen close by';
    return section('Around them', null,
      h('div', { class: 'stack' },
        h('p', { class: 'muted small' }, o.status.running ? `${who} ${knows}` : knows),
        h('div', { class: near.length ? null : 'dial-rest' }, dial(near, label)),
        near.length ? null : h('p', { class: 'muted' }, o.status.running ? 'Sense sees nothing close by right now.' : 'This fills in when Sense is running.'),
        h('a', { class: 'btn foot', href: '#/home/things' }, icon('eye', 'sm'), 'Camera and everything in view')), null, 'eye sage');
  }

  // ---------------------------------------------------------------- you can help with
  function help() {
    const rows = [];
    const row = (heading, text, href, action, main) => rows.push(h('div', { class: 'list-item' },
      h('div', { class: 'main-text' }, h('div', { class: 'title' }, heading), h('div', { class: 'meta' }, text)),
      h('a', { class: `btn${main ? ' primary' : ''}`, href }, action)));
    if (o.unknown_count) {
      row(o.unknown_count === 1 ? 'A visitor Sense can’t name' : `${o.unknown_count} visitors Sense can’t name`,
        `${o.unknown_present ? 'Here right now. ' : ''}Name them, and Sense will say who it is next time.`,
        '#/people', o.unknown_count === 1 ? 'Name them' : 'See who', true);
    }
    for (const e of ((day && day.entries) || []).filter((x) => x.kind === 'missed' || x.kind === 'no_answer').slice(-2)) {
      row(e.kind === 'missed' ? 'A missed reminder' : 'A reminder with no answer', `${clock(e.ts)}: ${lower(diaryLine(e))}`, '#/diary', 'Open diary');
    }
    const moved = o.events.find((e) => e.event === 'MOVED' && o.server_time - e.timestamp < 86400);
    if (moved) row(`${title(moved.name)} has moved`, 'Put it back, or change it on the map.', '#/home', 'Show the map');
    if (!o.sos.guardian_contact_ready) row('Emergency alerts are not set up', 'Until they are, nobody gets a message when help is asked for.', '#/settings', 'Set up');
    if (!o.rooms.length) row('Sense doesn’t know the rooms yet', 'Say “This room is the kitchen” in each room.', '#/home', 'See the map');
    return section('You can help with', null, rows.length ? h('div', { class: 'list' }, rows)
      : empty('Nothing right now', 'Visitors to name, missed reminders and moved things show up here.'), null, 'hand marigold');
  }

  const changesList = () => section('What changed', null, o.events.length
    ? h('ul', { class: 'timeline' }, o.events.slice(0, 7).map((e) => h('li', {}, h('span', { class: 't' }, clock(e.timestamp)), h('span', {}, eventLine(e)))))
    : empty('Nothing yet', 'When a thing moves or someone comes in, it is listed here.'),
  o.events.length > 7 ? h('a', { class: 'btn sm', href: '#/home/things' }, 'See all') : null, 'history blush');

  // ---------------------------------------------------------------- what Sense helped with today
  function helped() {
    const midnight = new Date().setHours(0, 0, 0, 0) / 1000;
    const did = ((day && day.entries) || []).filter((e) => !['missed', 'no_answer', 'stranger'].includes(e.kind))
      .map((e) => ({ ts: e.ts, picture: pictureFor(e.group), text: diaryLine(e) }));
    const moved = o.events.filter((e) => e.event === 'MOVED' && e.timestamp >= midnight)
      .map((e) => ({ ts: e.timestamp, picture: 'chair', text: `${title(e.name)} moved, and Sense noticed` }));
    const all = [...did, ...moved].sort((a, b) => b.ts - a.ts).slice(0, 5).reverse();
    return section('Today with Sense', null, all.length
      ? h('div', { class: 'today' }, [...all.map((x) => h('article', { class: 'tile' }, tile(x.picture),
        h('div', { class: 'when' }, clock(x.ts)), h('div', { class: 'what' }, x.text.replace(/\.$/, '')))),
      // the shelf fills up through the day; the places still free stay visible
      ...Array.from({ length: 5 - all.length }, () => h('div', { class: 'tile free', 'aria-hidden': 'true' }, h('span', { class: 'tile-art' })))])
      : empty('A quiet day so far', 'Reminders, visits, payments and notes from today appear here.'),
    h('a', { class: 'btn sm', href: '#/diary' }, 'Open the diary'), 'book marigold');
  }

  async function ring(e) {
    const btn = e.currentTarget;
    btn.disabled = true;
    try { await api.post('/api/ping'); toast('In a real home, Sense would now chime and say “Caregiver pinged your device.”', 'ok'); }
    catch (ex) { toast(ex.message, 'error'); } finally { btn.disabled = false; }
  }

  load();
  const fast = setInterval(load, REFRESH_MS);
  const slow = setInterval(loadDay, DAY_REFRESH_MS);
  return { stop() { stopped = true; clearInterval(fast); clearInterval(slow); } };
}

// One segment per stretch of the walk, as long as its steps.
function steps({ legs, leg, left }) {
  const bar = h('div', { class: 'steps', 'aria-hidden': 'true' }, legs.map((n, i) => {
    const s = h('span', { class: i < leg ? 'on' : '' });
    s.style.flexGrow = String(Math.max(1, n));
    return s;
  }));
  return h('div', {}, bar, h('div', { class: 'muted' }, `About ${many(left, 'step')} to go`));
}

// What the picture, the headline and the quote should be. `key` changes only when the
// picture has to be painted again.
function momentNow(o, live) {
  const st = o.status || {};
  const nav = st.running ? st.nav : null;
  const asked = o.voice.query ? `“${cap(o.voice.query)}”` : '';
  const last = o.voice.query
    ? { who: `Last question, ${ago(o.voice.ts)}: ${asked}`, quote: o.voice.reply ? `“${o.voice.reply}”` : '' }
    : { who: 'Sense hasn’t been asked anything yet.' };
  const hour = new Date().getHours();
  const night = hour >= 19 || hour < 6;
  if (!st.running) {
    return { key: 'asleep', heading: 'Sense is off', sub: 'Start sense_master.py on the Sense computer. This page wakes up by itself.',
      saying: last, scene: () => restingScene({ asleep: true, night }) };
  }
  if (nav && nav.goal) {
    const goal = the(nav.goal);
    const mandir = /mandir[^.]*?(on your (?:left|right))/i.exec(nav.say || '');
    const label = nav.started ? `${cap(forGuardian(nav.goal))}, about ${many(nav.steps_left, 'step')}` : cap(forGuardian(nav.goal));
    const guiding = nav.state === 'guiding';
    const mandirLabel = mandir ? `Mandir, ${mandir[1].replace(' your', ' the')}` : '';
    return {
      key: `walk|${label}|${mandirLabel}`,
      heading: !guiding ? `Asked for ${goal}` : nav.started ? `Finding the way to ${goal}` : `About to walk to ${goal}`,
      sub: !guiding ? 'Sense is checking where they are first.' : asked ? `Asked ${ago(o.voice.ts)}: ${asked}` : 'Sense is giving directions step by step.',
      saying: guiding && nav.say
        ? { who: 'Sense is saying', quote: `“${nav.say}”`, now: true, steps: nav.legs ? { legs: nav.legs, leg: nav.started ? nav.leg : 0, left: nav.steps_left } : null }
        : { ...last, who: 'Sense is asking', now: true },
      scene: () => walkingScene({ goal: nav.goal, label, mandir: mandirLabel }),
    };
  }
  const where = o.current_room ? `In ${the(o.current_room)}` : 'At home';
  const company = o.named_in_view.length ? `, with ${names(o.named_in_view)}` : '';
  return {
    key: `rest|${night}`, heading: where + company,
    sub: o.sos.active ? 'They need help.' : st.unknown_in_view ? 'Someone Sense doesn’t know is here too.' : 'All calm. Sense is listening.',
    saying: last, scene: () => restingScene({ night }),
  };
}

// The nearest thing on each side, for the dial.
function placeAround(items) {
  const side = (zone) => (/left/i.test(zone) ? -1 : /right/i.test(zone) ? 1 : /front|ahead/i.test(zone) ? 0 : null);
  const best = {};
  for (const i of items) {
    const s = side(i.zone || '');
    if (s === null) continue;
    const feet = i.dist_feet || 99;
    if (!best[s] || feet < best[s].feet) best[s] = { side: s, feet, name: i.name };
  }
  return Object.values(best).map((b) => ({ ...b, reach: b.feet < 4 ? 0 : b.feet < 9 ? 1 : 2,
    note: b.feet === 99 ? ['on the left', 'ahead', 'on the right'][b.side + 1] : `about ${Math.max(1, Math.round(b.feet))} ft` }));
}
