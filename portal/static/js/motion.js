// Small movements: a ring that follows the mouse, a ripple where a button is pressed, pictures that
// shift a little with the pointer. All of it is off when the computer asks for less motion.
import { h } from './ui.js';

const still = window.matchMedia('(prefers-reduced-motion: reduce)');
const mouse = window.matchMedia('(hover: hover) and (pointer: fine)');
const PRESSABLE = 'a, button, select, summary, label, [role="switch"], input[type="checkbox"], input[type="radio"]';
const RIPPLE = '.btn, .chip';

export function startMotion() {
  document.addEventListener('pointerdown', ripple);
  if (mouse.matches) ring();
}

function ripple(e) {
  const el = e.target.closest && e.target.closest(RIPPLE);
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

// The normal cursor stays; the ring trails it and opens over things that can be pressed.
function ring() {
  const el = h('div', { class: 'cursor-ring', 'aria-hidden': 'true' }, h('i'));
  document.body.append(el);
  let x = 0, y = 0, tx = 0, ty = 0, frame = 0;
  const step = () => {
    x += (tx - x) * 0.22;
    y += (ty - y) * 0.22;
    el.style.transform = `translate3d(${x.toFixed(1)}px, ${y.toFixed(1)}px, 0)`;
    frame = Math.abs(tx - x) + Math.abs(ty - y) > 0.2 ? requestAnimationFrame(step) : 0;
  };
  document.addEventListener('pointermove', (e) => {
    if (e.pointerType !== 'mouse') return;
    tx = e.clientX;
    ty = e.clientY;
    const t = e.target instanceof Element ? e.target : null;
    const quiet = still.matches || !t || t.closest('.intro, .homemap-stage, .homemap-import-pic, .input');
    if (!el.classList.contains('on')) { x = tx; y = ty; }
    el.classList.toggle('on', !quiet);
    el.classList.toggle('over', Boolean(t && t.closest(PRESSABLE)));
    if (!frame) frame = requestAnimationFrame(step);
  }, { passive: true });
  document.addEventListener('pointerdown', () => el.classList.add('down'));
  for (const name of ['pointerup', 'pointercancel']) document.addEventListener(name, () => el.classList.remove('down'));
  document.documentElement.addEventListener('pointerleave', () => el.classList.remove('on'));
}

// Layers with data-depth move by that many pixels as the pointer crosses the picture.
export function parallax(box) {
  if (!mouse.matches || still.matches) return;
  box.addEventListener('pointermove', (e) => {
    const r = box.getBoundingClientRect();
    const dx = (e.clientX - r.left) / r.width - 0.5;
    const dy = (e.clientY - r.top) / r.height - 0.5;
    for (const layer of box.querySelectorAll('[data-depth]')) {
      const d = Number(layer.dataset.depth);
      layer.style.transform = `translate(${(-dx * d).toFixed(1)}px, ${(-dy * d * 0.4).toFixed(1)}px)`;
    }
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
