// Small UI toolkit: element builder (text only, never HTML strings from data),
// icons, time formatting, states, toasts, modals with focus handling.

export function h(tag, attrs, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === 'class') el.className = v;
    else if (k.startsWith('on') && typeof v === 'function') el.addEventListener(k.slice(2).toLowerCase(), v);
    else if (k === 'dataset') Object.assign(el.dataset, v);
    else el.setAttribute(k, v === true ? '' : String(v));
  }
  append(el, children);
  return el;
}

function append(el, children) {
  for (const c of children.flat(Infinity)) {
    if (c === null || c === undefined || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
}

const SVG = 'http://www.w3.org/2000/svg';
export function icon(name, cls = '') {
  const svg = document.createElementNS(SVG, 'svg');
  svg.setAttribute('class', `icon ${cls}`.trim());
  svg.setAttribute('aria-hidden', 'true');
  const use = document.createElementNS(SVG, 'use');
  use.setAttribute('href', `#i-${name}`);
  svg.append(use);
  return svg;
}

export function clear(el) { while (el.firstChild) el.firstChild.remove(); return el; }
export function mount(el, ...children) { clear(el); append(el, children); return el; }

// ---------------------------------------------------------------- time
export function ago(ts, now = Date.now() / 1000) {
  if (!ts) return 'never';
  const s = Math.max(0, now - ts);
  if (s < 45) return 'just now';
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  if (s < 86400) return `${Math.round(s / 3600)} h ago`;
  const d = Math.round(s / 86400);
  return d === 1 ? 'yesterday' : `${d} days ago`;
}
export function clock(ts) {
  if (!ts) return '—';
  return new Date(ts * 1000).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
}
export function dateTime(ts) {
  if (!ts) return '—';
  return new Date(ts * 1000).toLocaleString([], { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' });
}
export function title(s) { return String(s || '').replace(/\b\w/g, (c) => c.toUpperCase()); }

// ---------------------------------------------------------------- states
const SUNNY_DIMS = {
  asleep: { src: '/static/img/story/sunny-asleep.webp', width: '535', height: '420' },
  tilt: { src: '/static/img/story/sunny-tilt.webp', width: '329', height: '420' },
};

export function sunnyState(pose = 'asleep') {
  const spec = SUNNY_DIMS[pose] || SUNNY_DIMS.asleep;
  const wrap = h('div', { class: `sunny-state is-${pose}`, 'aria-hidden': 'true' },
    h('span', { class: 'sunny-state-fallback' }));
  const img = h('img', { src: spec.src, width: spec.width, height: spec.height, alt: '' });
  img.addEventListener('error', () => wrap.classList.add('no-sunny-img'));
  wrap.prepend(img);
  return wrap;
}

export const loading = (text = 'Loading…', pose = 'tilt') =>
  h('div', { class: 'loading', role: 'status' }, sunnyState(pose), h('div', { class: 'spinner', 'aria-hidden': 'true' }), text);
export const empty = (ic, heading, text, action, pose = 'asleep') =>
  h('div', { class: 'empty' }, sunnyState(pose), icon(ic), h('strong', {}, heading), text ? h('span', {}, text) : null, action || null);
export const errorState = (msg, retry) =>
  h('div', { class: 'error-state', role: 'alert' }, icon('wifi-off'), h('strong', {}, 'Could not load this'),
    h('span', {}, msg), retry ? h('button', { class: 'btn sm', onclick: retry }, icon('refresh', 'sm'), 'Try again') : null);

export function badge(text, tone = '', dot = false) {
  return h('span', { class: `badge ${tone}` }, dot ? h('span', { class: 'dot', 'aria-hidden': 'true' }) : null, text);
}

export function card(headIcon, heading, sub, body, end) {
  return h('section', { class: 'card', 'aria-label': heading },
    h('div', { class: 'card-head' }, headIcon ? icon(headIcon) : null,
      h('div', {}, h('h2', {}, heading), sub ? h('div', { class: 'sub' }, sub) : null),
      end ? h('div', { class: 'end' }, end) : null),
    body);
}

export function stat(tone, ic, label, value, hint) {
  return h('div', { class: `card stat tone-${tone}` },
    h('div', { class: 'label' }, h('span', { class: 'stat-icon' }, icon(ic)), label),
    h('div', { class: 'value' }, value),
    hint ? h('div', { class: 'hint' }, hint) : null);
}

// ---------------------------------------------------------------- toasts
export function toast(message, kind = '') {
  const t = h('div', { class: `toast ${kind}` }, message);
  document.getElementById('toasts').append(t);
  setTimeout(() => t.remove(), kind === 'error' ? 7000 : 4000);
}

// ---------------------------------------------------------------- modal
export function modal({ heading, body, actions, onClose, headIcon }) {
  const previous = document.activeElement;
  const titleId = `m-${Math.random().toString(36).slice(2)}`;
  const box = h('div', { class: 'modal', role: 'dialog', 'aria-modal': 'true', 'aria-labelledby': titleId },
    h('div', { class: 'modal-head' }, headIcon ? icon(headIcon) : null, h('h2', { id: titleId }, heading)),
    h('div', { class: 'modal-body' }, body),
    h('div', { class: 'modal-foot' }, actions));
  const backdrop = h('div', { class: 'modal-backdrop' }, box);
  function close() {
    backdrop.remove();
    document.removeEventListener('keydown', onKey);
    if (previous && previous.focus) previous.focus();
    if (onClose) onClose();
  }
  function onKey(e) {
    if (e.key === 'Escape') close();
    if (e.key === 'Tab') {                       // keep focus inside the dialog
      const f = box.querySelectorAll('button, input, select, a[href], [tabindex]:not([tabindex="-1"])');
      if (!f.length) return;
      const first = f[0], last = f[f.length - 1];
      if (e.shiftKey && document.activeElement === first) { last.focus(); e.preventDefault(); }
      else if (!e.shiftKey && document.activeElement === last) { first.focus(); e.preventDefault(); }
    }
  }
  backdrop.addEventListener('mousedown', (e) => { if (e.target === backdrop) close(); });
  document.addEventListener('keydown', onKey);
  document.body.append(backdrop);
  const focusable = box.querySelector('input, select, .btn.primary, .btn');
  if (focusable) focusable.focus();
  return { close, box };
}

export function confirmDialog({ heading, text, confirmLabel = 'Confirm', danger = false }) {
  return new Promise((resolve) => {
    let done = false;
    const m = modal({
      heading, headIcon: danger ? 'sos' : 'check',
      body: h('p', { class: 'muted' }, text),
      actions: [
        h('button', { class: 'btn ghost', onclick: () => { done = true; m.close(); resolve(false); } }, 'Cancel'),
        h('button', { class: `btn ${danger ? 'danger' : 'primary'}`, onclick: () => { done = true; m.close(); resolve(true); } },
          confirmLabel),
      ],
      onClose: () => { if (!done) resolve(false); },
    });
  });
}

// An <img> for a protected photo: same-origin, cookie-authenticated; a broken
// or missing photo falls back to a neutral placeholder.
export function photo(url, alt) {
  const wrap = h('div', { class: 'person-photo' }, icon('image', 'lg'));
  if (!url) return wrap;
  const img = h('img', { src: url, alt });   // not lazy: a detached lazy image never loads
  img.addEventListener('load', () => { clear(wrap); wrap.append(img); });
  return wrap;
}

export function initials(name) {
  return String(name || '?').split(/\s+/).map((w) => w[0]).join('').slice(0, 2).toUpperCase();
}
