// Sign-in, and the one-time "make your account" screen (offered only to a browser on the
// Sense computer itself).
import * as api from '../api.js';
import { h, mount } from '../ui.js';
import { restingScene } from '../scenes.js';
import { arrive, parallax } from '../motion.js';

export function renderLogin(root, session, onDone) {
  const setup = session.setup_required;
  const err = h('div', { class: 'notice danger hidden', role: 'alert' });
  const user = h('input', { class: 'input', id: 'u', name: 'username', autocomplete: 'username', required: true,
    autocapitalize: 'none', spellcheck: 'false' });
  const pass = h('input', { class: 'input', id: 'p', name: 'password', type: 'password', required: true,
    autocomplete: setup ? 'new-password' : 'current-password' });
  const pass2 = setup ? h('input', { class: 'input', id: 'p2', type: 'password', required: true, autocomplete: 'new-password' }) : null;
  const btn = h('button', { class: 'btn primary big block', type: 'submit' }, setup ? 'Make my account' : 'Sign in');

  async function submit(e) {
    e.preventDefault();
    err.classList.add('hidden');
    if (setup && pass.value !== pass2.value) { show('The two passwords are different.'); return; }
    btn.disabled = true;
    try {
      const s = await api.post(setup ? '/api/setup' : '/api/login', { username: user.value.trim(), password: pass.value });
      onDone(s);
    } catch (ex) {
      show(ex.message);
      pass.value = '';
      if (pass2) pass2.value = '';
      pass.focus();
    } finally { btn.disabled = false; }
  }
  function show(msg) {
    err.textContent = msg;
    err.classList.remove('hidden');
    panel.classList.add('shake');
    panel.addEventListener('animationend', () => panel.classList.remove('shake'), { once: true });
  }

  let body;
  if (setup && !session.setup_allowed) {
    body = [h('h1', {}, 'Set up on the Sense computer'),
      h('p', {}, 'To keep the home safe, the first account can only be made there.'),
      h('div', { class: 'notice' }, 'On the Sense computer, open ', h('span', { class: 'mono' }, 'http://localhost:8000'),
        ', or run ', h('span', { class: 'mono' }, 'python -m portal.auth set-password <name>'), ' in a terminal.'),
      h('div', {}, h('button', { class: 'btn', type: 'button', onclick: () => location.reload() }, 'I’ve done this'))];
  } else {
    body = [
      h('h1', {}, setup ? 'Make your account' : 'Welcome back'),
      h('p', {}, setup ? 'It keeps the photos, the home and the emergency alerts private to you. Use at least 10 characters for the password.'
        : 'Sign in to see how things are at home.'),
      h('form', { class: 'stack', onsubmit: submit, novalidate: true },
        h('div', { class: 'field' }, h('label', { for: 'u' }, 'Name'), user),
        h('div', { class: 'field' }, h('label', { for: 'p' }, 'Password'), pass),
        setup ? h('div', { class: 'field' }, h('label', { for: 'p2' }, 'Password again'), pass2) : null,
        err, btn)];
  }
  const hour = new Date().getHours();
  const art = h('div', { class: 'auth-art', 'aria-hidden': 'true' }, restingScene({ upright: true, night: hour >= 19 || hour < 6 }));
  const panel = h('main', { class: 'auth-card', id: 'main' }, h('div', { class: 'wordmark' }, 'SENSE'), body);
  mount(root, h('div', { class: 'auth' }, art, panel));
  parallax(art);
  arrive([...panel.children]);
  if (user.isConnected) user.focus();
}
