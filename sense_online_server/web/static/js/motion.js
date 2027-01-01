// Small movements: buttons that fill from the pointer, press down, and show that they are working;
// the patch that slides between options; pictures that shift a little with the pointer.
// The cursor itself is a picture set in app.css, so the computer moves it and it never lags.
// All of it is off when the computer asks for less motion.
import { h, icon } from './ui.js';

const still = window.matchMedia('(prefers-reduced-motion: reduce)');
const mouse = window.matchMedia('(hover: hover) and (pointer: fine)');
const OPTIONS = '.segmented, .subnav';
const CHOSEN = '[aria-pressed="true"], [aria-current="page"]';

let clicked = null;      // the button whose click is being handled right now

export function startMotion() {
  document.addEventListener('pointerover', aim, { passive: true });
  document.addEventListener('pointerout', aim, { passive: true });
  document.addEventListener('pointerdown', ripple);
  document.addEventListener('click', (e) => {
    clicked = e.target.closest('.btn');
    setTimeout(() => { clicked = null; });
    slide(e);
  }, true);
}

const buttonAt = (e) => (e.target.closest ? e.target.closest('.btn') : null);

// The colour comes in where the pointer enters a button, and leaves where it goes out.
function aim(e) {
  const el = buttonAt(e);
  if (!el || (e.relatedTarget instanceof Node && el.contains(e.relatedTarget))) return;
  const box = el.getBoundingClientRect();
  el.style.setProperty('--x', `${e.clientX - box.left}px`);
  el.style.setProperty('--y', `${e.clientY - box.top}px`);
}

function ripple(e) {
  const el = e.target.closest('.btn, .chip');
  if (!el || el.disabled || still.matches) return;
  const box = el.getBoundingClientRect();
  const size = 2.2 * Math.max(box.width, box.height);
  const drop = h('span', { class: 'ripple', 'aria-hidden': 'true' });
  drop.style.width = drop.style.height = `${size}px`;
  drop.style.left = `${e.clientX - box.left}px`;
  drop.style.top = `${e.clientY - box.top}px`;
  drop.addEventListener('animationend', () => drop.remove());
  el.append(drop);
}

// The dark patch behind the chosen option travels from the old choice to the new one.
function slide(e) {
  const group = e.target.closest(OPTIONS);
  const old = group && group.querySelector(CHOSEN);
  if (!old || still.matches) return;
  const from = old.getBoundingClientRect();
  requestAnimationFrame(() => requestAnimationFrame(() => {       // after the page has marked the new choice
    const now = group.isConnected && group.querySelector(CHOSEN);
    if (!now) return;
    const to = now.getBoundingClientRect();
    if (!to.width || Math.abs(to.left - from.left) + Math.abs(to.top - from.top) < 2) return;
    now.animate([
      { transform: `translate(${from.left - to.left}px, ${from.top - to.top}px) scaleX(${from.width / to.width})` },
      { transform: 'none' },
    ], { duration: 380, easing: 'cubic-bezier(.3, 1.2, .5, 1)', pseudoElement: '::before' });
  }));
}

// Every save goes through here (api.watchPosts): the pressed button shows a turning ring while
// Sense answers, then a tick. Quick answers skip the ring, so nothing flickers.
export function showProgress(answer) {
  const btn = clicked;
  if (!btn || !btn.isConnected) return;
  const mark = h('span', { class: 'btn-mark', 'aria-hidden': 'true' });
  const wait = setTimeout(() => {
    btn.classList.add('busy');
    btn.setAttribute('aria-busy', 'true');
    mark.replaceChildren(h('span', { class: 'btn-ring' }));
    btn.append(mark);
  }, 160);
  const clear = () => { btn.classList.remove('busy', 'done'); mark.remove(); };
  answer.then(() => {
    clearTimeout(wait);
    btn.removeAttribute('aria-busy');
    btn.classList.remove('busy');
    btn.classList.add('done');
    mark.replaceChildren(icon('check'));
    btn.append(mark);
    setTimeout(clear, 1000);
  }, () => { clearTimeout(wait); btn.removeAttribute('aria-busy'); clear(); });
}

// Layers with data-depth move by that many pixels as the pointer crosses the picture.
export function parallax(box) {
  if (!mouse.matches || still.matches) return;
  let frame = 0, at = null;
  const shift = () => {
    frame = 0;
    const dx = at.x / box.offsetWidth - 0.5;
    const dy = (at.y + window.scrollY - box.offsetTop) / box.offsetHeight - 0.5;
    for (const layer of box.querySelectorAll('[data-depth]')) {
      const d = Number(layer.dataset.depth);
      layer.style.transform = `translate3d(${(-dx * d).toFixed(1)}px, ${(-dy * d * 0.4).toFixed(1)}px, 0)`;
    }
  };
  box.addEventListener('pointermove', (e) => {
    at = { x: e.clientX, y: e.clientY };
    if (!frame) frame = requestAnimationFrame(shift);
  }, { passive: true });
}

// Sections of a freshly opened page rise in one after another. Only once: a page that
// refreshes itself every few seconds must not keep moving.
export function arrive(...sections) {
  sections.flat().filter(Boolean).forEach((el, i) => {
    el.classList.add('arrive', `d${Math.min(i, 4)}`);
    el.addEventListener('animationend', (e) => { if (e.target === el) el.classList.remove('arrive', `d${Math.min(i, 4)}`); });
  });
}
