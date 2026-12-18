// SOS & Emergency: the emergency control, delivery status, alert history and
// snapshot preview.
import * as api from '../api.js';
import { h, icon, mount, loading, errorState, empty, card, badge, ago, dateTime, toast, confirmDialog, modal } from '../ui.js';

const DELIVERY = {
  SENT: ['Delivered', 'ok'], PARTIAL: ['Partly delivered', 'amber'], SENDING: ['Sending…', 'cyan'], PENDING: ['Waiting to send', 'cyan'],
  FAILED: ['Not delivered', 'rose'], NOT_CONFIGURED: ['Not sent: no Telegram/SMS set up', 'amber'],
};

export default function sos(el, app) {
  let timer = null;
  mount(el, loading());

  async function load() {
    let d;
    try { d = await api.get('/api/sos/alerts'); } catch (e) { mount(el, errorState(e.message, load)); return; }
    const active = d.alerts.filter((a) => a.status === 'ACTIVE');
    const cfg = d.config;
    const control = h('section', { class: `card stack ${active.length ? '' : ''}`, 'aria-label': 'Emergency control' },
      h('div', { class: 'card-head' }, icon('sos'), h('h2', {}, active.length ? 'Emergency in progress' : 'No active emergency')),
      active.length
        ? h('div', { class: 'stack' }, active.map((a) => alertSummary(a, true)),
            h('div', { class: 'row' }, h('button', { class: 'btn teal', onclick: () => dismiss(null) }, icon('check', 'sm'), 'Mark as resolved')))
        : h('p', { class: 'muted' }, 'When the user says “help me”, “emergency” or “SOS”, SENSE records an alert, keeps one snapshot and sends it to you.'),
      h('div', { class: 'row' },
        h('button', { class: 'btn sos', onclick: trigger }, icon('sos', 'sm'), 'Trigger SOS now'),
        h('span', { class: 'muted small' }, 'Use this to raise an alert yourself or to test the whole chain.')));
    const status = h('section', { class: 'card stack', 'aria-label': 'Notification setup' },
      h('div', { class: 'card-head' }, icon('send'), h('h2', {}, 'Guardian notifications')),
      h('div', { class: 'row' }, cfg.telegram.ready ? badge('Telegram ready', 'ok', true) : badge('Telegram not set up', 'amber', true),
        cfg.sms.ready ? badge('SMS ready', 'ok', true) : badge('SMS off', '', true)),
      cfg.any_ready ? h('p', { class: 'muted small' }, `Alerts go to Telegram chat ${cfg.telegram.chat_id || '—'}${cfg.sms.ready ? ` and SMS ${cfg.sms.to}` : ''}.`)
        : h('div', { class: 'notice warn' }, icon('bell'), h('div', {}, 'Nobody will be notified until Telegram or SMS is set up. ', h('a', { href: '#/settings' }, 'Set it up in Settings'), '.')),
      h('div', { class: 'row' }, h('button', { class: 'btn sm', disabled: !cfg.any_ready, onclick: test }, icon('send', 'sm'), 'Send a test message')));
    const historyBody = d.alerts.length
      ? h('div', { class: 'list' }, d.alerts.map((a) => alertSummary(a, false)))
      : empty('check', 'No alerts yet', 'Every SOS and its delivery result will be listed here.');
    mount(el, h('div', { class: 'stack' }, h('div', { class: 'grid wide-left' }, control, status),
      card('history', 'Alert history', 'Newest first', historyBody)));
  }

  function alertSummary(a, big) {
    const [txt, tone] = DELIVERY[a.delivery_status] || [a.delivery_status, ''];
    const detail = a.delivery_detail && typeof a.delivery_detail === 'object'
      ? Object.entries(a.delivery_detail).map(([k, v]) => (v && typeof v === 'object' ? `${k}: ${v.message}` : `${v}`)).join(' · ') : '';
    return h('div', { class: 'list-item' },
      h('div', { class: 'avatar' }, icon(a.status === 'ACTIVE' ? 'sos' : 'check')),
      h('div', { class: 'main-text' },
        h('div', { class: 'title' }, `${a.source === 'voice' ? 'Voice SOS' : 'Dashboard SOS'} · ${dateTime(a.created_at)}`),
        h('div', { class: 'meta' }, [a.room ? `Room: ${a.room}` : 'Room unknown', ago(a.created_at), a.status === 'DISMISSED' ? 'resolved' : null].filter(Boolean).join(' · ')),
        detail ? h('div', { class: 'meta' }, detail) : null),
      badge(txt, tone, true),
      a.has_snapshot ? h('button', { class: 'btn ghost sm', onclick: () => showSnapshot(a) }, icon('image', 'sm'), 'Snapshot') : null,
      ['FAILED', 'NOT_CONFIGURED'].includes(a.delivery_status) && a.status === 'ACTIVE'
        ? h('button', { class: 'btn sm', onclick: () => retry(a) }, icon('refresh', 'sm'), 'Send again') : null);
  }

  function showSnapshot(a) {
    const img = h('img', { alt: `Snapshot from SOS at ${dateTime(a.created_at)}` });
    fetch(`/api/sos/alerts/${a.id}/snapshot`, { credentials: 'same-origin' }).then((r) => (r.ok ? r.blob() : null))
      .then((b) => { if (b) img.src = URL.createObjectURL(b); });
    const m = modal({ heading: 'SOS snapshot', headIcon: 'image',
      body: [h('div', { class: 'live-frame' }, img), h('p', { class: 'muted small' }, 'Stored only on the SENSE computer. Sent only with this alert, only to you.')],
      actions: [h('button', { class: 'btn danger', onclick: async () => { if (await deleteSnapshot(a)) m.close(); } }, icon('trash', 'sm'), 'Delete snapshot'),
        h('button', { class: 'btn', onclick: () => m.close() }, 'Close')] });
  }

  async function deleteSnapshot(a) {
    const ok = await confirmDialog({ heading: 'Delete this snapshot?', danger: true, confirmLabel: 'Delete',
      text: 'The photo is removed from the SENSE computer for good. The alert stays in the history.' });
    if (!ok) return false;
    try { await api.post(`/api/sos/alerts/${a.id}/snapshot/delete`); toast('Snapshot deleted.', 'ok'); }
    catch (e) { toast(e.message, 'error'); return false; }
    load();
    return true;
  }

  async function trigger() {
    const ok = await confirmDialog({ heading: 'Trigger an SOS?', danger: true, confirmLabel: 'Trigger SOS',
      text: 'This raises an emergency alert and sends it to the configured guardian contacts right away.' });
    if (!ok) return;
    try {
      const r = await api.post('/api/sos/trigger', { detail: 'Emergency button pressed on the dashboard' });
      toast(r.new ? (r.sending ? 'SOS raised. Sending the alert now.' : 'SOS raised. No Telegram/SMS is set up, so nothing was sent.')
        : 'An SOS is already active.', r.sending ? 'ok' : 'error');
    } catch (e) { toast(e.message, 'error'); }
    load(); app.refreshBanner();
  }

  async function dismiss(id) {
    const ok = await confirmDialog({ heading: 'Mark the emergency as resolved?', confirmLabel: 'Resolved',
      text: 'Only do this once you know the user is safe.' });
    if (!ok) return;
    try { await api.post('/api/sos/dismiss', id ? { alert_id: id } : {}); toast('Emergency marked as resolved.', 'ok'); }
    catch (e) { toast(e.message, 'error'); }
    load(); app.refreshBanner();
  }

  async function retry(a) {
    try { await api.post('/api/sos/retry', { alert_id: a.id }); toast('Sending again…', 'ok'); } catch (e) { toast(e.message, 'error'); }
    setTimeout(load, 1500);
  }

  async function test() {
    try {
      const r = await api.post('/api/sos/test');
      const parts = Object.entries(r.results).map(([k, v]) => `${k}: ${v.ok ? 'delivered' : v.message}`);
      toast(`Test message ${r.ok ? 'sent' : 'failed'} (${parts.join(', ')}).`, r.ok ? 'ok' : 'error');
    } catch (e) { toast(e.message, 'error'); }
  }

  load();
  timer = setInterval(load, 4000);
  return () => clearInterval(timer);
}
