// People: visitors waiting for a name, the people Sense knows, pairs that may be the same
// person, and everyone Sense did not recognise.
import * as api from '../api.js';
import {
  h, icon, mount, redraw, changes, pageHead, loading, errorState, empty, section, badge, ago, dateTime, toast, modal, confirmDialog,
  photo, initials,
} from '../ui.js';
import { headArt } from '../scenes.js';
import { the, cap, many } from '../words.js';
import { arrive } from '../motion.js';

const TABS = [['unknown', 'To name'], ['registered', 'People Sense knows'], ['duplicates', 'Same person?'], ['history', 'Earlier visitors']];

export default function people(el) {
  let tab = 'unknown';
  let data = null;
  let stopped = false;
  let busy = false;          // don't redraw under an open dialog
  const isNew = changes();
  const tabs = h('div', { class: 'segmented', role: 'group', 'aria-label': 'Show' });
  const head = pageHead({ tone: 'people', heading: 'People', sub: 'Who Sense can call by name, and who it can’t yet.', art: headArt('people'), extra: h('div', { class: 'subnav' }, tabs) });
  const body = h('div', { class: 'page-body' }, loading());
  mount(el, head.el, body);

  async function load(force) {
    if (busy) return;
    let d;
    try { d = await api.get('/api/people'); } catch (e) { if (!data && !stopped) mount(body, errorState(e.message, load)); return; }
    if (stopped || busy) return;
    const first = !data;
    data = d;
    if (!isNew(data) && force !== true) return;
    render();
    if (first) arrive(body.firstChild);
  }

  function render() {
    const counts = { unknown: data.unknown.length + data.older_snapshots.length, registered: data.registered.length,
      duplicates: data.duplicates.length };
    redraw(tabs, TABS.map(([id, label]) => h('button', { type: 'button', 'aria-pressed': String(tab === id),
      onclick: () => { tab = id; render(); } }, counts[id] ? `${label} (${counts[id]})` : label)));
    redraw(body, { unknown: unknownTab, registered: registeredTab, duplicates: duplicatesTab, history: historyTab }[tab]());
  }

  // ---------------------------------------------------------------- unknown
  function unknownTab() {
    const offline = data.sense_running ? null : h('div', { class: 'notice warn' },
      'Sense is off, so nobody shows as here now. You can still name or remove visitors.');
    if (!data.unknown.length && !data.older_snapshots.length) {
      return h('div', { class: 'stack' }, offline, empty('Nobody to name', 'When Sense sees a face it doesn’t know, it appears here.'));
    }
    const older = data.older_snapshots.length ? section('Older photos',
      'Saved by an earlier version, without face details, so they can’t be named. Delete them when you like.',
      h('div', { class: 'grid cols-3' }, data.older_snapshots.map((r) => h('article', { class: 'person-card' },
        photo(r.snapshot_url, 'Older photo'), h('div', { class: 'muted' }, `${dateTime(r.timestamp)}, ${r.room === 'Unknown' ? 'room not known' : r.room}`),
        h('div', {}, h('button', { class: 'btn ghost', type: 'button', onclick: () => dismissOld(r) }, 'Delete'))))), null, 'image blush') : null;
    return h('div', { class: 'floor' }, offline,
      data.unknown.length ? gallery(data.unknown.map(visitor),
        'Sense keeps one photo of each new face, on the Sense computer only. Name them, and Sense will say who it is next time.', 'shield') : null,
      older);
  }

  // Cards in threes. A short note takes whatever is left of the last row, so it is never half empty.
  function gallery(cards, note, mark) {
    const n = cards.length;
    return h('div', { class: 'rooms gallery' }, cards,
      h('aside', { class: `gallery-note left3-${3 - (n % 3)} left2-${2 - (n % 2)}` }, h('span', { class: 'arch marigold', 'aria-hidden': 'true' }, icon(mark)), h('p', {}, note)));
  }

  function visitor(u) {
    const facts = [`${u.sightings > 1 ? `Seen ${u.sightings} times` : 'Seen once'}${u.room ? `, last in ${the(u.room)}` : ''}.`,
      `First seen ${dateTime(u.first_seen)}.`, u.present ? '' : `Last seen ${dateTime(u.last_seen)}.`].join(' ');
    const hint = u.possible_match_kind === 'person' ? `Looks a bit like ${u.possible_match_ref}.`
      : u.possible_match_kind === 'unknown' ? `May be the same person as visitor ${u.possible_match_ref}. Check under “Same person?”.` : null;
    return h('article', { class: 'person-card', 'aria-label': `Visitor ${u.id}` },
      h('div', { class: 'person-top' }, photo(u.has_photo ? `/api/unknown/${u.id}/photo` : null, `Photo of visitor ${u.id}`),
        h('div', {}, h('h3', {}, `Visitor ${u.id}`), u.present ? badge('Here now', 'ok') : badge(cap(ago(u.last_seen))),
          h('div', { class: 'facts' }, facts))),
      hint ? h('p', { class: 'small' }, hint) : null,
      u.can_register ? null : h('p', { class: 'small' }, 'The face isn’t clear enough to learn. Remove this one, and Sense will take a better photo next time.'),
      h('div', { class: 'row foot' },
        u.can_register ? h('button', { class: 'btn primary', type: 'button', onclick: () => identifyFlow(u) }, 'Say who it is') : null,
        h('button', { class: 'btn ghost', type: 'button', onclick: () => dismiss(u) }, 'Remove')));
  }

  function identifyFlow(u) {
    busy = true;
    let relationship = '';
    const name = h('input', { class: 'input', id: 'id-name', maxlength: '40', autocomplete: 'off', placeholder: 'e.g. Ravi Kumar' });
    const err = h('div', { class: 'notice danger hidden', role: 'alert' });
    const rels = h('div', { class: 'chips', role: 'group', 'aria-label': 'How do they know each other?' },
      data.relationships.map((r) => h('button', { type: 'button', class: 'chip', 'aria-pressed': 'false', onclick: (e) => {
        relationship = relationship === r ? '' : r;
        for (const c of rels.children) c.setAttribute('aria-pressed', String(c.textContent === relationship));
      } }, r)));
    const next = h('button', { class: 'btn primary', onclick: review }, 'Continue');
    const m = modal({
      heading: 'Who is this?',
      body: [photo(`/api/unknown/${u.id}/photo`, `Photo of visitor ${u.id}`),
        h('div', { class: 'field' }, h('label', { for: 'id-name' }, 'Their name'), name,
          h('div', { class: 'help' }, 'Sense says this name when it sees them.')),
        h('div', { class: 'field' }, h('strong', {}, 'How do they know each other? (optional)'), rels),
        err],
      actions: [h('button', { class: 'btn ghost', onclick: () => m.close() }, 'Cancel'), next],
      onClose: () => { busy = false; load(true); },
    });
    name.addEventListener('keydown', (e) => { if (e.key === 'Enter') review(); });

    async function review() {
      err.classList.add('hidden');
      let p;
      next.disabled = true;
      try { p = await api.post(`/api/unknown/${u.id}/preview`, { name: name.value, relationship }); }
      catch (e) { err.textContent = e.message; err.classList.remove('hidden'); next.disabled = false; return; }
      next.disabled = false;
      m.close();
      busy = true;
      confirmStep(u, p);
    }
  }

  function confirmStep(u, p) {
    const warnings = [];
    if (p.existing_person) {
      warnings.push(h('div', { class: 'notice warn' }, h('div', {},
        h('strong', {}, `Sense already knows ${p.existing_person}. `),
        `This photo is added to ${p.existing_person}, which helps Sense recognise them. If it is someone else with the same name, go back and add a surname.`)));
    }
    const others = (p.lookalikes || []).filter((l) => !p.existing_person || l.name.toLowerCase() !== p.existing_person.toLowerCase());
    if (others.length) {
      warnings.push(h('div', { class: 'notice danger' }, h('div', {},
        h('strong', {}, `This face looks like ${others[0].name}. `),
        `If it is ${others[0].name}, go back and type that name.`)));
    }
    const go = h('button', { class: 'btn primary', onclick: submit }, icon('check', 'sm'),
      p.existing_person ? `Yes, add to ${p.existing_person}` : `Yes, this is ${p.name}`);
    const err = h('div', { class: 'notice danger hidden', role: 'alert' });
    const m = modal({
      heading: `Is this ${p.existing_person || p.name}?`,
      body: [h('div', { class: 'row' }, h('div', { class: 'avatar' }, initials(p.name)),
        h('div', {}, h('strong', {}, p.existing_person || p.name),
          p.relationship ? h('div', { class: 'muted' }, p.relationship) : null)),
        h('p', {}, `Sense will learn the face from ${many(p.face_samples, 'clear view')}. From then on it says “${p.existing_person || p.name}” instead of “a person”.`),
        warnings, err],
      actions: [h('button', { class: 'btn ghost', onclick: () => m.close() }, 'Back'), go],
      onClose: () => { busy = false; load(true); },
    });
    async function submit() {
      go.disabled = true;
      try {
        const r = await api.post(`/api/unknown/${u.id}/identify`, {
          name: p.name, relationship: p.relationship || '', confirm: true, add_to_existing: Boolean(p.existing_person),
        });
        m.close();
        toast(r.added_to_existing ? `Added to ${r.name}.` : `Sense knows ${r.name} now.`, 'ok');
      } catch (e) { err.textContent = e.message; err.classList.remove('hidden'); go.disabled = false; }
    }
  }

  async function dismiss(u) {
    busy = true;
    const ok = await confirmDialog({ heading: `Remove visitor ${u.id}?`, danger: true, confirmLabel: 'Remove and delete photo',
      text: 'Their photo and face details are deleted from the Sense computer. If they come again, they show up as a new visitor.' });
    busy = false;
    if (!ok) return;
    try { await api.post(`/api/unknown/${u.id}/dismiss`); toast('Removed.', 'ok'); } catch (e) { toast(e.message, 'error'); }
    load(true);
  }

  async function dismissOld(r) {
    try { await api.post('/api/review/dismiss', { review_id: r.id }); toast('Photo deleted.', 'ok'); }
    catch (e) { toast(e.message, 'error'); }
    load(true);
  }

  // ---------------------------------------------------------------- registered
  function registeredTab() {
    if (!data.registered.length) {
      return empty('Nobody yet', 'Name a visitor, or say “This is Riya” to Sense while she faces the camera.');
    }
    return gallery(data.registered.map((p) => h('article', { class: 'person-card', 'aria-label': p.name }, h('div', { class: 'person-top' },
      h('div', { class: 'avatar' }, p.has_photo ? h('img', { src: `/api/people/photo?name=${encodeURIComponent(p.name)}`, alt: '' }) : initials(p.name)),
      h('div', { class: 'main-text' },
        h('h3', {}, p.name),
        h('div', { class: 'meta' }, cap([p.relationship, p.last_seen ? `seen ${ago(p.last_seen)}` : null,
          p.recognised_by === 'face' ? `${many(p.face_samples, 'photo')} of their face` : null].filter(Boolean).join(', '))),
        p.note ? h('div', { class: 'meta' }, p.note) : null)),
      p.recognised_by === 'face' ? null : h('div', {}, badge('Can’t be recognised yet', 'amber')),
      h('div', { class: 'row foot' }, h('button', { class: 'btn', type: 'button', 'aria-label': `Edit ${p.name}`, onclick: () => edit(p) }, 'Edit'),
      h('button', { class: 'btn ghost', type: 'button', 'aria-label': `Remove ${p.name}`, onclick: () => remove(p) }, 'Remove')))),
    'To teach Sense someone new, name a visitor, or say “This is Riya” while she faces the camera.', 'volume');
  }

  function edit(p) {
    busy = true;
    let relationship = p.relationship || '';
    const name = h('input', { class: 'input', id: 'ed-name', maxlength: '40', value: p.name });
    const err = h('div', { class: 'notice danger hidden', role: 'alert' });
    const rels = h('div', { class: 'chips', role: 'group', 'aria-label': 'How do they know each other?' }, data.relationships.map((r) => h('button', {
      type: 'button', class: 'chip', 'aria-pressed': String(r === relationship), onclick: () => {
        relationship = relationship === r ? '' : r;
        for (const c of rels.children) c.setAttribute('aria-pressed', String(c.textContent === relationship));
      } }, r)));
    const save = h('button', { class: 'btn primary', onclick: submit }, 'Save');
    const m = modal({ heading: `Edit ${p.name}`,
      body: [h('div', { class: 'field' }, h('label', { for: 'ed-name' }, 'Name'), name),
        h('div', { class: 'field' }, h('strong', {}, 'How do they know each other?'), rels), err],
      actions: [h('button', { class: 'btn ghost', onclick: () => m.close() }, 'Cancel'), save],
      onClose: () => { busy = false; load(true); } });
    async function submit() {
      save.disabled = true;
      try {
        await api.post('/api/people/update', { name: p.name, new_name: name.value.trim() !== p.name ? name.value : null, relationship });
        m.close(); toast('Saved.', 'ok');
      } catch (e) { err.textContent = e.message; err.classList.remove('hidden'); save.disabled = false; }
    }
  }

  async function remove(p) {
    busy = true;
    const ok = await confirmDialog({ heading: `Remove ${p.name}?`, danger: true, confirmLabel: `Remove ${p.name}`,
      text: `Sense forgets their face, photo and visits, and calls them “a person” again. This can’t be undone.` });
    busy = false;
    if (!ok) return;
    try { await api.post('/api/people/delete', { name: p.name, confirm: true }); toast(`${p.name} removed.`, 'ok'); }
    catch (e) { toast(e.message, 'error'); }
    load(true);
  }

  // ---------------------------------------------------------------- duplicates
  function duplicatesTab() {
    if (!data.duplicates.length) {
      return empty('No look-alikes', 'When two faces look like the same person, Sense asks you here. It never joins people by itself.');
    }
    const act = (label, fn) => h('button', { class: 'btn', type: 'button', onclick: fn }, label);
    const pic = (id) => photo(`/api/unknown/${id}/photo`, `Visitor ${id}`);
    return gallery(data.duplicates.map((d) => {
        const like = h('div', {}, badge(`${Math.round(d.score * 100)}% alike`));
        if (d.kind === 'registered') {
          return h('article', { class: 'person-card' }, h('h3', {}, `${d.a} and ${d.b}`), like,
            h('div', { class: 'row' }, act(`Same person, keep ${d.b}`, () => mergePeople(d.a, d.b)), act(`Same person, keep ${d.a}`, () => mergePeople(d.b, d.a))));
        }
        if (d.kind === 'unknown_vs_unknown') {
          return h('article', { class: 'person-card' }, h('div', { class: 'pair' }, pic(d.a), pic(d.b)),
            h('h3', {}, `Visitor ${d.a} and visitor ${d.b}`), like, h('div', {}, act('Same person, join them', () => mergeUnknown(d.a, d.b))));
        }
        return h('article', { class: 'person-card' }, h('div', { class: 'pair' }, pic(d.a)),
          h('h3', {}, `Visitor ${d.a} looks like ${d.b}`), like, h('p', { class: 'small' }, `If it is ${d.b}, give the visitor that name.`),
          h('div', {}, act('Go to the visitor', () => { tab = 'unknown'; render(); })));
      }), 'These faces look alike. Join them only if you are sure.', 'users');
  }

  async function mergePeople(source, target) {
    busy = true;
    const ok = await confirmDialog({ heading: `Are ${source} and ${target} the same person?`, confirmLabel: `Yes, keep ${target}`,
      text: `Sense will call this person ${target}. The name “${source}” goes away.` });
    busy = false;
    if (!ok) return;
    try { await api.post('/api/people/merge', { source, target }); toast('Joined into one.', 'ok'); } catch (e) { toast(e.message, 'error'); }
    load(true);
  }

  async function mergeUnknown(a, b) {
    busy = true;
    const ok = await confirmDialog({ heading: 'Are these the same person?', confirmLabel: 'Yes, same person',
      text: `Visitors ${a} and ${b} become one visitor, with one photo.` });
    busy = false;
    if (!ok) return;
    try { await api.post('/api/unknown/merge', { source: a, target: b }); toast('Joined into one.', 'ok'); } catch (e) { toast(e.message, 'error'); }
    load(true);
  }

  // ---------------------------------------------------------------- history
  function historyTab() {
    const box = h('div', {}, loading());
    api.get('/api/unknown/history').then((d) => {
      if (!d.items.length) { mount(box, empty('No visitors yet', 'Everyone Sense didn’t recognise is listed here, with what you decided.')); return; }
      const label = { PENDING: ['No name yet', 'amber'], IDENTIFIED: ['Named', 'ok'], MATCHED: ['Someone Sense knew', 'ok'] };
      mount(box, section('Earlier visitors', 'Everyone Sense didn’t recognise, and what you decided', h('ul', { class: 'visits' }, d.items.map((u) => {
        const [txt, tone] = label[u.status] || [u.status, ''];
        return h('li', {}, h('span', { class: 't' }, dateTime(u.first_seen)),
          h('span', {}, h('strong', {}, u.identified_name || `Visitor ${u.id}`), u.room ? ` in ${the(u.room)}` : ''),
          h('span', { class: 'muted' }, `Last seen ${ago(u.last_seen)}`), badge(txt, tone));
      })), null, 'history blush'));
    }).catch((e) => mount(box, errorState(e.message)));
    return box;
  }

  load();
  const timer = setInterval(load, 8000);
  return { stop() { stopped = true; clearInterval(timer); } };
}
