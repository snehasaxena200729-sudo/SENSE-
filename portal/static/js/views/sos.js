// Emergency: raise or end an SOS, see whether the alert reached you, look at the photo, and
// go back over earlier ones. During an emergency the top of the page turns red.
import * as api from '../api.js';
import { h, icon, mount, redraw, changes, loading, errorState, empty, section, wide, badge, ago, clock, dateTime, toast, confirmDialog, modal } from '../ui.js';
import { the, cap } from '../words.js';
import { arrive } from '../motion.js';

const DELIVERY = {
  SENT: ['Delivered', 'ok'], PARTIAL: ['Partly delivered', 'amber'], SENDING: ['Sending', ''], PENDING: ['Waiting to send', ''],
  FAILED: ['Not delivered', 'rose'], NOT_CONFIGURED: ['Not sent, alerts not set up', 'amber'],
};
const SVGNS = 'http://www.w3.org/2000/svg';

export default function sos(el, app) {
  let data = null, plan = null, stopped = false;
  const isNew = changes();
  mount(el, h('div', { class: 'page-state' }, loading()));

  async function load(force) {
    let d;
    try { d = await api.get('/api/sos/alerts'); } catch (e) {
      if (!data && !stopped) mount(el, h('div', { class: 'page-state' }, errorState(e.message, load)));
      return;
    }
    if (stopped) return;
    const first = !data;
    data = d;
    if (!isNew(data) && force !== true) return;
    draw();
    if (first) arrive([...el.querySelectorAll('.card')]);
    if (!plan && data.alerts.some((a) => a.status === 'ACTIVE')) loadPlan();
  }

  async function loadPlan() {
    try { plan = await api.get('/api/homemap'); } catch (e) { return; }       // no floor plan: the words are enough
    if (!stopped) draw();
  }

  function draw() {
    const active = data.alerts.filter((a) => a.status === 'ACTIVE');
    redraw(el, active.length ? alarm(active) : calm(),
      h('div', { class: 'page-body' },
        active.length ? wide(where(active[0]), done(active[0])) : null,
        wide(history(), reach())));
  }

  // ---------------------------------------------------------------- top of the page
  function calm() {
    return h('header', { class: 'page-head head-sos' }, h('div', { class: 'words' },
      h('h1', {}, 'No emergency'),
      h('p', {}, 'When they say “help me”, “emergency” or “SOS”, Sense takes one photo and sends it to you. You can also raise an SOS from here.'),
      h('div', { class: 'head-actions' },
        h('button', { class: 'btn sos big', type: 'button', onclick: trigger }, icon('sos'), 'Raise an SOS'))));
  }

  function alarm(active) {
    const a = active[0];
    const [told] = DELIVERY[a.delivery_status] || [a.delivery_status];
    return h('header', { class: 'page-head head-alarm', role: 'alert' }, h('div', { class: 'words' },
      h('p', {}, `Emergency, ${ago(a.created_at)}`),
      h('h1', {}, a.source === 'voice' ? `Help asked for${a.room ? ` in ${the(a.room)}` : ''}` : 'You raised an SOS'),
      h('p', {}, `${clock(a.created_at)}, ${a.source === 'voice' ? 'by voice' : 'from this dashboard'}. Your alert: ${told.toLowerCase()}.`,
        active.length > 1 ? ` ${active.length} alerts are open.` : ''),
      h('div', { class: 'head-actions' },
        a.has_snapshot ? h('button', { class: 'btn on-red big', type: 'button', onclick: () => showSnapshot(a) }, icon('image'), 'See the photo') : null,
        h('button', { class: 'btn line-red big', type: 'button', onclick: ring }, icon('bell'), 'Ring the device'),
        canRetry(a) ? h('button', { class: 'btn line-red big', type: 'button', onclick: () => retry(a) }, icon('refresh'), 'Send the alert again') : null,
        h('button', { class: 'btn line-red big', type: 'button', onclick: dismiss }, icon('check'), 'They are safe'))));
  }

  // ---------------------------------------------------------------- during an emergency
  function where(a) {
    if (!plan) return section('Where', null, h('p', {}, a.room ? cap(`${the(a.room)}.`) : 'Sense didn’t know the room.'), null, 'home rose');
    const rooms = plan.rooms.map((r) => ({ name: r.name, here: a.room && r.name.toLowerCase() === a.room.toLowerCase(), ...plan.layout.rooms[r.key] }));
    const x0 = Math.min(...rooms.map((r) => r.x)), x1 = Math.max(...rooms.map((r) => r.x + r.w));
    const y0 = Math.min(...rooms.map((r) => r.y)), y1 = Math.max(...rooms.map((r) => r.y + r.h));
    const make = (tag, attrs, text) => {
      const n = document.createElementNS(SVGNS, tag);
      for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
      if (text) n.textContent = text;
      return n;
    };
    const svg = make('svg', { class: 'sos-plan', viewBox: `${x0 - 0.5} ${-y1 - 0.5} ${x1 - x0 + 1} ${y1 - y0 + 1}`, role: 'img',
      'aria-label': a.room ? `Floor plan with ${the(a.room)} marked in red` : 'Floor plan' });
    for (const r of rooms) {
      const cls = r.here ? { class: 'here' } : {};
      svg.append(make('rect', { x: r.x, y: -(r.y + r.h), width: r.w, height: r.h, ...cls }),
        make('text', { x: r.x + r.w / 2, y: -(r.y + r.h / 2) + 0.25, ...cls }, cap(r.name)));
    }
    return section(a.room ? cap(the(a.room)) : 'Room not known', 'Where Sense thinks they were', svg, null, 'home rose');
  }

  function done(a) {
    const rows = [[clock(a.created_at), a.source === 'voice' ? 'Heard them ask for help' : 'You raised the SOS', a.room ? `In ${the(a.room)}` : 'Room not known']];
    if (a.has_snapshot) rows.push(['', 'Took one photo', 'Kept on the Sense computer and sent only to you']);
    for (const line of deliveryLines(a)) rows.push(['', line[0], line[1]]);
    return section('What Sense has done', null, h('ul', { class: 'timeline' }, rows.map(([t, what, more]) => h('li', {},
      h('span', { class: 't' }, t), h('span', {}, h('strong', {}, what), h('br'), h('span', { class: 'muted' }, more))))), null, 'check sage');
  }

  function deliveryLines(a) {
    const d = a.delivery_detail && typeof a.delivery_detail === 'object' ? Object.entries(a.delivery_detail) : [];
    const lines = d.map(([k, v]) => {
      const via = { telegram: 'Telegram', sms: 'SMS' }[k] || cap(k);
      return v && typeof v === 'object' ? [`${via}: ${v.ok ? 'delivered' : 'not delivered'}`, v.message || ''] : [via, String(v)];
    });
    return lines.length ? lines : [[(DELIVERY[a.delivery_status] || [a.delivery_status])[0], a.delivery_status === 'NOT_CONFIGURED' ? 'Set up Telegram or SMS in Settings' : 'Telegram and SMS']];
  }

  // ---------------------------------------------------------------- always
  function reach() {
    const c = data.config;
    const line = (name, ready, to) => h('div', { class: 'list-item' }, h('div', { class: 'main-text' },
      h('div', { class: 'title' }, name), h('div', { class: 'meta' }, ready ? `Goes to ${to}` : 'Not set up')), badge(ready ? 'Ready' : 'Off', ready ? 'ok' : ''));
    return section('How it reaches you', null, h('div', { class: 'stack' },
      c.any_ready ? null : h('div', { class: 'notice warn' }, 'Nobody gets a message yet. ', h('a', { href: '#/settings' }, 'Set up Telegram or SMS')),
      h('div', { class: 'list' }, line('Telegram', c.telegram.ready, `chat ${c.telegram.chat_id || ''}`), line('SMS', c.sms.ready, c.sms.to)),
      h('div', { class: 'row' }, h('button', { class: 'btn', type: 'button', disabled: !c.any_ready, onclick: test }, 'Send a test message'),
        h('a', { class: 'btn ghost', href: '#/settings' }, 'Change this'))), null, 'send sage');
  }

  const canRetry = (a) => ['FAILED', 'NOT_CONFIGURED'].includes(a.delivery_status) && a.status === 'ACTIVE';

  function history() {
    if (!data.alerts.length) return section('Earlier alerts', null, empty('None so far', 'Every SOS is listed here, with whether the alert reached you.'), null, 'history marigold');
    return section('Earlier alerts', null, h('div', { class: 'list' }, data.alerts.map((a) => {
      const [txt, tone] = DELIVERY[a.delivery_status] || [a.delivery_status, ''];
      const more = deliveryLines(a).filter((l) => l[1]).map((l) => `${l[0]}. ${l[1]}`).join(' ');
      return h('div', { class: 'list-item' },
        h('div', { class: 'main-text' }, h('div', { class: 'title' }, dateTime(a.created_at)),
          h('div', { class: 'meta' }, `${a.source === 'voice' ? 'Asked for help by voice' : 'Raised from the dashboard'}${a.room ? `, in ${the(a.room)}` : ''}. ${a.status === 'ACTIVE' ? 'Still open.' : 'They were safe.'}`),
          a.delivery_detail ? h('div', { class: 'meta' }, more) : null),
        badge(txt, tone),
        a.has_snapshot ? h('button', { class: 'btn', type: 'button', onclick: () => showSnapshot(a) }, 'Photo') : null,
        canRetry(a) ? h('button', { class: 'btn', type: 'button', onclick: () => retry(a) }, 'Send again') : null);
    })), null, 'history marigold');
  }

  function showSnapshot(a) {
    const img = h('img', { alt: `Photo from the SOS at ${dateTime(a.created_at)}` });
    let url = null;
    fetch(`/api/sos/alerts/${a.id}/snapshot`, { credentials: 'same-origin' }).then((r) => (r.ok ? r.blob() : null))
      .then((b) => { if (b) { url = URL.createObjectURL(b); img.src = url; } });
    const m = modal({ heading: `Photo from ${dateTime(a.created_at)}`,
      body: [h('div', { class: 'live-frame' }, img), h('p', { class: 'muted' }, 'It stays on the Sense computer, and was sent only to you.')],
      actions: [h('button', { class: 'btn ghost', type: 'button', onclick: async () => { if (await deleteSnapshot(a)) m.close(); } }, 'Delete the photo'),
        h('button', { class: 'btn primary', type: 'button', onclick: () => m.close() }, 'Close')],
      onClose: () => { if (url) URL.revokeObjectURL(url); } });
  }

  async function deleteSnapshot(a) {
    const ok = await confirmDialog({ heading: 'Delete this photo?', danger: true, confirmLabel: 'Delete',
      text: 'It is removed from the Sense computer for good. The alert stays in the list.' });
    if (!ok) return false;
    try { await api.post(`/api/sos/alerts/${a.id}/snapshot/delete`); toast('Photo deleted.', 'ok'); }
    catch (e) { toast(e.message, 'error'); return false; }
    load(true);
    return true;
  }

  async function trigger() {
    const ok = await confirmDialog({ heading: 'Raise an SOS?', danger: true, confirmLabel: 'Raise the SOS',
      text: 'The alert goes to your emergency contacts right away. To only check that messages arrive, send a test message instead.' });
    if (!ok) return;
    try {
      const r = await api.post('/api/sos/trigger', { detail: 'Emergency button pressed on the dashboard' });
      toast(r.new ? (r.sending ? 'SOS raised. Sending the alert now.' : 'SOS raised, but no message was sent: Telegram and SMS are not set up.')
        : 'An SOS is already open.', r.sending ? 'ok' : 'error');
    } catch (e) { toast(e.message, 'error'); }
    load(true); app.refreshBanner();
  }

  async function dismiss() {
    const ok = await confirmDialog({ heading: 'Are they safe?', confirmLabel: 'Yes, they are safe',
      text: 'This ends the emergency. Only do it once you know for sure.' });
    if (!ok) return;
    try { await api.post('/api/sos/dismiss', {}); toast('Emergency ended.', 'ok'); }
    catch (e) { toast(e.message, 'error'); }
    load(true); app.refreshBanner();
  }

  async function ring() {
    try { await api.post('/api/ping'); toast('The Sense computer chimed.', 'ok'); } catch (e) { toast(e.message, 'error'); }
  }

  async function retry(a) {
    try { await api.post('/api/sos/retry', { alert_id: a.id }); toast('Sending again…', 'ok'); } catch (e) { toast(e.message, 'error'); }
    setTimeout(() => load(true), 1500);
  }

  async function test() {
    try {
      const r = await api.post('/api/sos/test');
      const parts = Object.entries(r.results).map(([k, v]) => `${k}: ${v.ok ? 'delivered' : v.message}`);
      toast(`Test message ${r.ok ? 'sent' : 'failed'} (${parts.join(', ')}).`, r.ok ? 'ok' : 'error');
    } catch (e) { toast(e.message, 'error'); }
  }

  load();
  const timer = setInterval(load, 4000);
  return { stop() { stopped = true; clearInterval(timer); } };
}
