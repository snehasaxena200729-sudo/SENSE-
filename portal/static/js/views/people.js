// People & Identity: unknown people waiting for the guardian, registered
// people (edit / delete), possible duplicates, and detection history.
import * as api from '../api.js';
import {
  h, icon, mount, loading, errorState, empty, badge, ago, dateTime, toast, modal, confirmDialog, photo, initials,
} from '../ui.js';

const TABS = [
  { id: 'unknown', label: 'Unknown people', icon: 'user-q' },
  { id: 'registered', label: 'Registered people', icon: 'users' },
  { id: 'duplicates', label: 'Possible duplicates', icon: 'merge' },
  { id: 'history', label: 'Detection history', icon: 'history' },
];

export default function people(el) {
  let tab = 'unknown';
  let data = null;
  let timer = null;
  let busy = false;          // don't redraw under an open dialog
  mount(el, loading());

  async function load() {
    if (busy) return;
    try { data = await api.get('/api/people'); } catch (e) { mount(el, errorState(e.message, load)); return; }
    render();
  }

  function render() {
    const counts = { unknown: data.unknown.length + data.older_snapshots.length, registered: data.registered.length,
      duplicates: data.duplicates.length };
    const tabs = h('div', { class: 'tabs', role: 'tablist' }, TABS.map((t) => h('button', {
      role: 'tab', 'aria-selected': String(tab === t.id), onclick: () => { tab = t.id; render(); },
    }, icon(t.icon, 'sm'), t.label, counts[t.id] ? badge(String(counts[t.id]), t.id === 'unknown' ? 'amber' : '') : null)));
    const body = { unknown: unknownTab, registered: registeredTab, duplicates: duplicatesTab, history: historyTab }[tab]();
    mount(el, tabs, body);
  }

  // ---------------------------------------------------------------- unknown
  function unknownTab() {
    const intro = h('div', { class: 'notice info' }, icon('shield'), h('div', {},
      'SENSE saves one photo when it sees a clear face it does not know. Nothing is announced to the user and nothing ',
      'leaves this computer. Identify someone to teach SENSE their face, or dismiss them to delete the photo.'));
    const offline = data.sense_running ? null : h('div', { class: 'notice warn' }, icon('wifi-off'),
      h('div', {}, 'SENSE is not running, so nobody is shown as “here now”. You can still identify or dismiss people.'));
    if (!data.unknown.length && !data.older_snapshots.length) {
      return h('div', { class: 'stack' }, intro, offline,
        h('div', { class: 'card' }, empty('check', 'Nobody to review', 'When SENSE sees someone it does not know, they will appear here.')));
    }
    const cards = data.unknown.map((u) => {
      const where = [u.room ? `in the ${u.room}` : null].filter(Boolean).join('');
      const match = u.possible_match_kind === 'person'
        ? h('div', { class: 'notice warn small' }, icon('merge', 'sm'), h('span', {}, `Looks a bit like ${u.possible_match_ref}.`))
        : u.possible_match_kind === 'unknown'
          ? h('div', { class: 'notice small' }, icon('merge', 'sm'), h('span', {}, `May be the same person as unknown #${u.possible_match_ref}. See Possible duplicates.`))
          : null;
      return h('article', { class: 'card person-card', 'aria-label': `Unknown person ${u.id}` },
        photo(u.has_photo ? `/api/unknown/${u.id}/photo` : null, `Photo of unknown person ${u.id}`),
        h('div', { class: 'row between' }, h('strong', {}, `Unknown person #${u.id}`),
          u.present ? badge('Here now', 'ok', true) : badge(`Seen ${ago(u.last_seen)}`, '')),
        h('dl', { class: 'kv small' },
          h('dt', {}, 'First seen'), h('dd', {}, dateTime(u.first_seen)),
          h('dt', {}, 'Last seen'), h('dd', {}, dateTime(u.last_seen)),
          h('dt', {}, 'Where'), h('dd', {}, where || 'Room not known'),
          h('dt', {}, 'Sightings'), h('dd', {}, String(u.sightings || 1))),
        match,
        u.can_register ? null : h('div', { class: 'notice warn small' }, icon('image', 'sm'),
          h('span', {}, 'Not enough clear views of the face to register. Dismiss; SENSE will save a better one next time.')),
        h('div', { class: 'row' },
          h('button', { class: 'btn primary', disabled: !u.can_register, onclick: () => identifyFlow(u) }, icon('check', 'sm'), 'Identify person'),
          h('button', { class: 'btn ghost', onclick: () => dismiss(u) }, icon('trash', 'sm'), 'Dismiss')));
    });
    const older = data.older_snapshots.length ? h('div', { class: 'stack' },
      h('div', { class: 'section-title' }, 'Older snapshots (no face data)'),
      h('p', { class: 'muted small' }, 'Saved by the previous version of the dashboard. They cannot be used to recognise anyone, so they can only be dismissed (the photo is deleted).'),
      h('div', { class: 'grid cols-3' }, data.older_snapshots.map((r) => h('article', { class: 'card person-card' },
        photo(r.snapshot_url, 'Older snapshot'),
        h('div', { class: 'muted small' }, `${dateTime(r.timestamp)} · ${r.room}`),
        h('button', { class: 'btn ghost sm', onclick: () => dismissOld(r) }, icon('trash', 'sm'), 'Dismiss'))))) : null;
    return h('div', { class: 'stack' }, intro, offline, h('div', { class: 'grid cols-3' }, cards), older);
  }

  function identifyFlow(u) {
    busy = true;
    let relationship = '';
    const name = h('input', { class: 'input', id: 'id-name', maxlength: '40', autocomplete: 'off', placeholder: 'e.g. Ravi Kumar' });
    const err = h('div', { class: 'notice danger hidden', role: 'alert' });
    const rels = h('div', { class: 'chips', role: 'group', 'aria-label': 'Relationship (optional)' },
      data.relationships.map((r) => h('button', { type: 'button', class: 'chip', 'aria-pressed': 'false', onclick: (e) => {
        relationship = relationship === r ? '' : r;
        for (const c of rels.children) c.setAttribute('aria-pressed', String(c.textContent === relationship));
      } }, r)));
    const next = h('button', { class: 'btn primary', onclick: review }, 'Continue');
    const m = modal({
      heading: 'Identify this person', headIcon: 'user-q',
      body: [photo(`/api/unknown/${u.id}/photo`, `Photo of unknown person ${u.id}`),
        h('div', { class: 'field' }, h('label', { for: 'id-name' }, 'Their name'), name,
          h('div', { class: 'help' }, 'SENSE will say this name when it recognises their face.')),
        h('div', { class: 'field' }, h('label', {}, 'Relationship (optional)'), rels),
        err],
      actions: [h('button', { class: 'btn ghost', onclick: () => m.close() }, 'Cancel'), next],
      onClose: () => { busy = false; load(); },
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
      warnings.push(h('div', { class: 'notice warn' }, icon('merge'), h('div', {},
        h('strong', {}, `${p.existing_person} is already registered. `),
        `Confirming adds this face to ${p.existing_person}, so SENSE recognises them more reliably. No second “${p.existing_person}” is created.`)));
    }
    const others = (p.lookalikes || []).filter((l) => !p.existing_person || l.name.toLowerCase() !== p.existing_person.toLowerCase());
    if (others.length) {
      warnings.push(h('div', { class: 'notice danger' }, icon('sos'), h('div', {},
        h('strong', {}, `This face looks like ${others[0].name}. `),
        `If this is ${others[0].name}, cancel and use “${others[0].name}” as the name instead.`)));
    }
    const go = h('button', { class: 'btn primary', onclick: submit }, icon('check', 'sm'),
      p.existing_person ? `Add to ${p.existing_person}` : `Register ${p.name}`);
    const err = h('div', { class: 'notice danger hidden', role: 'alert' });
    const m = modal({
      heading: 'Please confirm', headIcon: 'check',
      body: [h('div', { class: 'row' }, h('div', { class: 'avatar' }, initials(p.name)),
        h('div', {}, h('div', { class: 'title' }, p.existing_person || p.name),
          h('div', { class: 'muted small' }, p.relationship || 'No relationship set'))),
        h('p', { class: 'muted' }, `SENSE will learn this face from ${p.face_samples} clear views and will recognise them from now on, including after a restart. The user will hear their name instead of “a person”.`),
        warnings, err],
      actions: [h('button', { class: 'btn ghost', onclick: () => m.close() }, 'Back'), go],
      onClose: () => { busy = false; load(); },
    });
    async function submit() {
      go.disabled = true;
      try {
        const r = await api.post(`/api/unknown/${u.id}/identify`, {
          name: p.name, relationship: p.relationship || '', confirm: true, add_to_existing: Boolean(p.existing_person),
        });
        m.close();
        toast(r.added_to_existing ? `Added this face to ${r.name}.` : `${r.name} is registered. SENSE will recognise them from now on.`, 'ok');
      } catch (e) { err.textContent = e.message; err.classList.remove('hidden'); go.disabled = false; }
    }
  }

  async function dismiss(u) {
    busy = true;
    const ok = await confirmDialog({ heading: `Dismiss unknown person #${u.id}?`, danger: true, confirmLabel: 'Dismiss and delete photo',
      text: 'Their photo, face data and history are deleted from this computer. If SENSE sees them again, it will save a new record.' });
    busy = false;
    if (!ok) return;
    try { await api.post(`/api/unknown/${u.id}/dismiss`); toast('Deleted.', 'ok'); } catch (e) { toast(e.message, 'error'); }
    load();
  }

  async function dismissOld(r) {
    try { await api.post('/api/review/dismiss', { review_id: r.id }); toast('Older snapshot deleted.', 'ok'); }
    catch (e) { toast(e.message, 'error'); }
    load();
  }

  // ---------------------------------------------------------------- registered
  function registeredTab() {
    if (!data.registered.length) {
      return h('div', { class: 'card' }, empty('users', 'No registered people yet',
        'Identify someone from Unknown people, or say “This is <name>” to SENSE while they face the camera.'));
    }
    return h('div', { class: 'card' }, h('div', { class: 'list' }, data.registered.map((p) => h('div', { class: 'list-item' },
      p.has_photo ? h('div', { class: 'avatar' }, h('img', { src: `/api/people/photo?name=${encodeURIComponent(p.name)}`, alt: '' }))
        : h('div', { class: 'avatar' }, initials(p.name)),
      h('div', { class: 'main-text' },
        h('div', { class: 'title' }, p.name),
        h('div', { class: 'meta' }, [p.relationship, p.recognised_by === 'face' ? `${p.face_samples} face views` : 'not recognisable',
          p.last_seen ? `seen ${ago(p.last_seen)}` : null].filter(Boolean).join(' · ')),
        p.note ? h('div', { class: 'meta' }, p.note) : null),
      p.recognised_by === 'face' ? badge('Face', 'teal') : badge('Old profile', 'amber'),
      h('button', { class: 'btn ghost sm', 'aria-label': `Edit ${p.name}`, onclick: () => edit(p) }, icon('edit', 'sm'), 'Edit'),
      h('button', { class: 'btn ghost sm', 'aria-label': `Delete ${p.name}`, onclick: () => remove(p) }, icon('trash', 'sm'))))));
  }

  function edit(p) {
    busy = true;
    let relationship = p.relationship || '';
    const name = h('input', { class: 'input', id: 'ed-name', maxlength: '40', value: p.name });
    const err = h('div', { class: 'notice danger hidden', role: 'alert' });
    const rels = h('div', { class: 'chips' }, data.relationships.map((r) => h('button', {
      type: 'button', class: 'chip', 'aria-pressed': String(r === relationship), onclick: () => {
        relationship = relationship === r ? '' : r;
        for (const c of rels.children) c.setAttribute('aria-pressed', String(c.textContent === relationship));
      } }, r)));
    const save = h('button', { class: 'btn primary', onclick: submit }, 'Save');
    const m = modal({ heading: `Edit ${p.name}`, headIcon: 'edit',
      body: [h('div', { class: 'field' }, h('label', { for: 'ed-name' }, 'Name'), name),
        h('div', { class: 'field' }, h('label', {}, 'Relationship'), rels), err],
      actions: [h('button', { class: 'btn ghost', onclick: () => m.close() }, 'Cancel'), save],
      onClose: () => { busy = false; load(); } });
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
      text: `SENSE will forget ${p.name}'s face, photo and sighting history, and will call them “a person” again. This cannot be undone.` });
    busy = false;
    if (!ok) return;
    try { await api.post('/api/people/delete', { name: p.name, confirm: true }); toast(`${p.name} removed.`, 'ok'); }
    catch (e) { toast(e.message, 'error'); }
    load();
  }

  // ---------------------------------------------------------------- duplicates
  function duplicatesTab() {
    if (!data.duplicates.length) {
      return h('div', { class: 'card' }, empty('check', 'No possible duplicates', 'SENSE flags faces that look alike here. It never merges people on its own.'));
    }
    return h('div', { class: 'stack' },
      h('p', { class: 'muted' }, 'These look like they could be the same person. SENSE never decides this by itself: merge only if you are sure.'),
      h('div', { class: 'grid cols-2' }, data.duplicates.map((d) => {
        const pct = `${Math.round(d.score * 100)}% similar`;
        if (d.kind === 'registered') {
          return h('div', { class: 'card stack' },
            h('div', { class: 'row' }, badge('Registered', 'teal'), badge(pct, 'violet')),
            h('div', { class: 'row' }, h('strong', {}, d.a), h('span', { class: 'muted' }, 'and'), h('strong', {}, d.b)),
            h('div', { class: 'row' },
              h('button', { class: 'btn sm', onclick: () => mergePeople(d.a, d.b) }, icon('merge', 'sm'), `Keep ${d.b}`),
              h('button', { class: 'btn sm', onclick: () => mergePeople(d.b, d.a) }, icon('merge', 'sm'), `Keep ${d.a}`)));
        }
        if (d.kind === 'unknown_vs_unknown') {
          return h('div', { class: 'card stack' },
            h('div', { class: 'row' }, badge('Unknown', 'amber'), badge(pct, 'violet')),
            h('div', { class: 'grid cols-2' }, photo(`/api/unknown/${d.a}/photo`, `Unknown #${d.a}`), photo(`/api/unknown/${d.b}/photo`, `Unknown #${d.b}`)),
            h('div', { class: 'row' }, h('span', {}, `Unknown #${d.a} and #${d.b}`)),
            h('button', { class: 'btn sm', onclick: () => mergeUnknown(d.a, d.b) }, icon('merge', 'sm'), 'Same person: merge'));
        }
        return h('div', { class: 'card stack' },
          h('div', { class: 'row' }, badge('Unknown vs registered', 'amber'), badge(pct, 'violet')),
          photo(`/api/unknown/${d.a}/photo`, `Unknown #${d.a}`),
          h('p', { class: 'muted' }, `Unknown #${d.a} looks like ${d.b}. If it is ${d.b}, identify them with that name to add this face.`),
          h('button', { class: 'btn sm', onclick: () => { tab = 'unknown'; render(); } }, 'Go to Unknown people'));
      })));
  }

  async function mergePeople(source, target) {
    busy = true;
    const ok = await confirmDialog({ heading: `Merge ${source} into ${target}?`, confirmLabel: 'Merge',
      text: `${source}'s face views move to ${target}, and “${source}” is removed. SENSE will call this person ${target}.` });
    busy = false;
    if (!ok) return;
    try { await api.post('/api/people/merge', { source, target }); toast('Merged.', 'ok'); } catch (e) { toast(e.message, 'error'); }
    load();
  }

  async function mergeUnknown(a, b) {
    busy = true;
    const ok = await confirmDialog({ heading: 'Merge these two records?', confirmLabel: 'Merge',
      text: `Unknown #${a} and #${b} become one record with both sightings and one photo.` });
    busy = false;
    if (!ok) return;
    try { await api.post('/api/unknown/merge', { source: a, target: b }); toast('Merged.', 'ok'); } catch (e) { toast(e.message, 'error'); }
    load();
  }

  // ---------------------------------------------------------------- history
  function historyTab() {
    const box = h('div', { class: 'card' }, loading());
    api.get('/api/unknown/history').then((d) => {
      if (!d.items.length) { mount(box, empty('history', 'No detections yet', 'Unknown-person detections and how they were resolved appear here.')); return; }
      const label = { PENDING: ['Waiting', 'amber'], IDENTIFIED: ['Identified', 'teal'], MATCHED: ['Was registered', 'cyan'] };
      mount(box, h('ul', { class: 'timeline' }, d.items.map((u) => {
        const [txt, tone] = label[u.status] || [u.status, ''];
        return h('li', {}, h('span', { class: 't' }, dateTime(u.first_seen)),
          h('div', { class: 'row' }, h('span', {}, `Unknown #${u.id}${u.room ? ` · ${u.room}` : ''}`), badge(txt, tone),
            u.identified_name ? h('strong', {}, u.identified_name) : null,
            h('span', { class: 'muted small' }, `last seen ${ago(u.last_seen)}`)));
      })));
    }).catch((e) => mount(box, errorState(e.message)));
    return box;
  }

  load();
  timer = setInterval(load, 8000);
  return () => clearInterval(timer);
}
