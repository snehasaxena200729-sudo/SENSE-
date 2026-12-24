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

// Swap in fresh content without losing the button the keyboard is on.
const FOCUSABLE = 'a[href], button, input, select, textarea, [tabindex="0"]';
export function redraw(el, ...children) {
  const on = document.activeElement;
  const at = on && el.contains(on) ? [...el.querySelectorAll(FOCUSABLE)].indexOf(on) : -1;
  mount(el, ...children);
  if (at < 0) return el;
  const next = el.querySelectorAll(FOCUSABLE)[at];
  if (next && next.tagName === on.tagName && next.textContent === on.textContent) next.focus({ preventScroll: true });
  return el;
}

// True when polled data differs from last time, or a minute has passed ("5 min ago" goes stale).
// Pages redraw only then, so nothing flickers under the mouse.
export function changes() {
  let last = '';
  return (...data) => {
    const now = Math.floor(Date.now() / 60000)
      + JSON.stringify(data, (k, v) => (k === 'age_s' || k === 'server_time' || k === 'ts' ? undefined : v));
    if (now === last) return false;
    last = now;
    return true;
  };
}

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
  if (!ts) return '';
  return new Date(ts * 1000).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
}
export function dateTime(ts) {
  if (!ts) return '';
  return new Date(ts * 1000).toLocaleString([], { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' });
}
export function title(s) { return String(s || '').replace(/\b\w/g, (c) => c.toUpperCase()); }

// ---------------------------------------------------------------- states
export const loading = (text = 'Loading…') =>
  h('div', { class: 'loading', role: 'status' }, h('div', { class: 'spinner', 'aria-hidden': 'true' }), text);
export const empty = (heading, text, action) =>
  h('div', { class: 'empty' }, h('strong', {}, heading), text ? h('span', {}, text) : null, action || null);
export const errorState = (msg, retry) =>
  h('div', { class: 'error-state', role: 'alert' }, h('strong', {}, 'This didn’t load'),
    h('span', {}, msg), retry ? h('button', { class: 'btn', onclick: retry }, icon('refresh', 'sm'), 'Try again') : null);

export const badge = (text, tone = '') => h('span', { class: `badge ${tone}`.trim() }, text);

// One panel of a page. `mark` is 'icon colour': the small painted arch beside the heading,
// the same arch as the window in the story.
export function section(heading, sub, body, end, mark) {
  const [name, tone] = (mark || '').split(' ');
  return h('section', { class: 'card', 'aria-label': heading },
    h('div', { class: 'card-head' },
      name ? h('span', { class: `arch ${tone || ''}`.trim(), 'aria-hidden': 'true' }, icon(name)) : null,
      h('div', { class: 'card-title' }, h('h2', {}, heading), sub ? h('div', { class: 'sub' }, sub) : null),
      end || null),
    h('div', { class: 'card-body' }, body));
}

// Every page lays its panels out with these, so columns line up from tab to tab.
// A row holds two halves, three thirds, or (wide) two thirds beside one third.
export const row = (...cards) => { const c = cards.filter(Boolean); return h('div', { class: `rooms r${c.length}` }, c); };
export const wide = (big, small) => h('div', { class: 'rooms wide' }, big, small);
// Any number of panels, with no row left half empty: 5 become 3 + 2, 7 become 3 + 2 + 2.
export function shelf(cards) {
  const left = cards.filter(Boolean);
  const rows = [];
  while (left.length) rows.push(row(...left.splice(0, left.length === 3 || left.length > 4 ? 3 : 2)));
  return rows;
}

// The painted band at the top of a page. `set` changes its words in place.
export function pageHead({ tone, heading, sub, art, extra }) {
  const h1 = h('h1', {}, heading);
  const p = h('p', {}, sub);
  const el = h('header', { class: `page-head head-${tone}` }, art || null, h('div', { class: 'words' }, h1, p, extra || null));
  const put = (node, text) => { if (text !== undefined && node.textContent !== text) node.textContent = text; };
  return { el, set(head, line) { put(h1, head); put(p, line); } };
}

// ---------------------------------------------------------------- toasts
export function toast(message, kind = '') {
  const t = h('div', { class: `toast ${kind}` }, kind === 'ok' ? icon('check') : null, message);
  document.getElementById('toasts').append(t);
  setTimeout(() => {
    t.classList.add('leaving');
    setTimeout(() => t.remove(), 260);
  }, kind === 'error' ? 7000 : 4000);
}

// ---------------------------------------------------------------- modal
export function modal({ heading, body, actions, onClose }) {
  const previous = document.activeElement;
  const titleId = `m-${Math.random().toString(36).slice(2)}`;
  const box = h('div', { class: 'modal', role: 'dialog', 'aria-modal': 'true', 'aria-labelledby': titleId },
    h('div', { class: 'modal-head' }, h('h2', { id: titleId }, heading)),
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
      heading,
      body: h('p', {}, text),
      actions: [
        h('button', { class: 'btn ghost', onclick: () => { done = true; m.close(); resolve(false); } }, 'Cancel'),
        h('button', { class: `btn ${danger ? 'danger-solid' : 'primary'}`, onclick: () => { done = true; m.close(); resolve(true); } },
          confirmLabel),
      ],
      onClose: () => { if (!done) resolve(false); },
    });
  });
}

// An <img> for a protected photo: same-origin, cookie-authenticated; a broken
// or missing photo leaves a plain square.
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
