// Live Environment: status, the optional preview frame, what is in view now.
import * as api from '../api.js';
import { h, icon, mount, loading, errorState, empty, card, badge, ago, title, toast } from '../ui.js';

export default function live(el) {
  let timer = null;
  let frameUrl = null;
  mount(el, loading());

  async function load() {
    let d;
    try { d = await api.get('/api/live'); } catch (e) { mount(el, errorState(e.message, load)); return; }
    const st = d.status || {};
    const frame = h('div', { class: 'live-frame' });
    if (!d.live_view_enabled) {
      frame.append(empty('lock', 'Live preview is off', 'For privacy, SENSE does not share camera frames unless you switch this on.',
        h('button', { class: 'btn primary sm', onclick: () => setLive(true) }, icon('eye', 'sm'), 'Turn on live preview'), 'asleep'));
    } else if (!st.running) {
      frame.append(empty('camera', 'SENSE is not running', 'Start SENSE on its computer to see the camera.', null, 'tilt'));
    } else if (!d.frame_available) {
      frame.append(loading('Waiting for the first frame…', 'tilt'));
    } else {
      const img = h('img', { class: 'live-cam-img', alt: 'Live view from the SENSE camera, updated every second' });
      fetchFrame(img);
      frame.append(img);
    }
    const statusList = h('dl', { class: 'kv' },
      h('dt', {}, 'SENSE'), h('dd', {}, st.running ? badge('Running', 'ok', true) : badge('Not running', 'amber', true)),
      h('dt', {}, 'Camera'), h('dd', {}, st.running ? (st.source || 'On') : 'Off'),
      h('dt', {}, 'Room'), h('dd', {}, st.room || 'Unknown'),
      h('dt', {}, 'Face recognition'), h('dd', {}, st.running ? (st.face_recognition ? 'On' : 'Off') : '—'),
      h('dt', {}, 'Alert level'), h('dd', {}, st.alert_level ? title(st.alert_level) : '—'),
      h('dt', {}, 'Last update'), h('dd', {}, st.ts ? ago(st.ts) : '—'));
    const ppl = st.running
      ? h('div', { class: 'stack' },
          h('div', { class: 'row' }, badge(`${st.people_in_view || 0} in view`, 'cyan'),
            (st.named_in_view || []).map((n) => badge(n, 'teal')),
            st.unknown_in_view ? badge(`${st.unknown_in_view} unknown`, 'amber') : null))
      : h('p', { class: 'muted' }, 'No live data.');
    const objs = (st.running && (st.objects_in_view || []).length)
      ? h('div', { class: 'chips' }, st.objects_in_view.map((o) => h('span', { class: 'chip is-static' }, title(o))))
      : h('p', { class: 'muted' }, st.running ? 'No objects detected right now.' : 'No live data.');
    const visible = d.visible.length
      ? h('div', { class: 'list' }, d.visible.slice(0, 12).map((i) => h('div', { class: 'list-item' },
          h('div', { class: 'avatar' }, icon('box')),
          h('div', { class: 'main-text' }, h('div', { class: 'title' }, i.name),
            h('div', { class: 'meta' }, [i.zone, i.dist_feet ? `about ${i.dist_feet} ft` : null, i.room !== 'Unassigned' ? i.room : null].filter(Boolean).join(' · '))))))
      : empty('box', 'Nothing marked visible', 'Objects SENSE currently sees will be listed here.');
    mount(el, h('div', { class: 'stack' },
      h('div', { class: 'grid wide-left' },
        card('camera', 'Camera', d.live_view_enabled ? 'Preview, about one frame per second' : 'Preview off',
          frame, d.live_view_enabled ? h('button', { class: 'btn ghost sm', onclick: () => setLive(false) }, 'Turn off') : null),
        card('activity', 'Status', 'Updated every 2 seconds by SENSE', statusList)),
      h('div', { class: 'grid cols-3' },
        card('users', 'People', 'Detected now', ppl),
        card('box', 'Object classes in view', null, objs),
        card('pin', 'Spatial memory: visible items', 'Position relative to the user', visible))));
  }

  async function fetchFrame(img) {
    // fetch -> blob URL, so a missing frame never shows a broken image
    try {
      const r = await fetch(`/api/live/frame?t=${Date.now()}`, { credentials: 'same-origin' });
      if (!r.ok) return;
      const url = URL.createObjectURL(await r.blob());
      img.src = url;
      if (frameUrl) URL.revokeObjectURL(frameUrl);
      frameUrl = url;
    } catch (e) { /* next refresh */ }
  }

  async function setLive(on) {
    try {
      await api.post('/api/settings/privacy', { live_view_enabled: on });
      toast(on ? 'Live preview on. It stays on this computer and only signed-in guardians can see it.' : 'Live preview off. The last frame was deleted.', 'ok');
      load();
    } catch (e) { toast(e.message, 'error'); }
  }

  load();
  timer = setInterval(() => {
    const img = el.querySelector('.live-cam-img');
    if (img) fetchFrame(img); else load();
  }, 1500);
  const slow = setInterval(load, 6000);
  return () => { clearInterval(timer); clearInterval(slow); if (frameUrl) URL.revokeObjectURL(frameUrl); };
}
