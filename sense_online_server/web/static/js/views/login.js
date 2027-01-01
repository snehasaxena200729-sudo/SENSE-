// The demo's front door: one button makes a private copy of the invented home.
import * as api from '../api.js';
import { h, mount } from '../ui.js';
import { restingScene } from '../scenes.js';
import { arrive, parallax } from '../motion.js';

export function renderLogin(root, session, onDone) {
  const err = h('div', { class: 'notice danger hidden', role: 'alert' });
  const btn = h('button', { class: 'btn primary big block', type: 'button', onclick: open }, 'Open the demo');

  async function open() {
    err.classList.add('hidden');
    btn.disabled = true;
    try {
      onDone(await api.post('/api/demo', { offset_minutes: -new Date().getTimezoneOffset() }));
    } catch (e) {
      err.textContent = e.message;
      err.classList.remove('hidden');
    } finally { btn.disabled = false; }
  }

  const hour = new Date().getHours();
  const art = h('div', { class: 'auth-art', 'aria-hidden': 'true' }, restingScene({ upright: true, night: hour >= 19 || hour < 6 }));
  const panel = h('main', { class: 'auth-card', id: 'main' }, h('div', { class: 'wordmark' }, 'SENSE'),
    h('h1', {}, 'See how things are at home'),
    h('p', {}, 'SENSE is a talking helper for blind people at home. This is the page their family uses.'),
    err, btn,
    h('p', { class: 'muted small' }, 'The family and the home are invented. You get your own copy, with no sign-up, and it is deleted after a day without use. Please don’t type real names or numbers.'));
  mount(root, h('div', { class: 'auth' }, art, panel));
  parallax(art);
  arrive([...panel.children]);
  btn.focus();
}
