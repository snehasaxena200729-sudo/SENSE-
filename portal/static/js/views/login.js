// Sign-in, and the one-time "create the guardian account" screen (offered only
// to a browser on the SENSE computer itself).
import * as api from '../api.js';
import { h, icon, mount } from '../ui.js';

export function renderLogin(root, session, onDone) {
  const setup = session.setup_required;
  const err = h('div', { class: 'notice danger hidden', role: 'alert' });
  const sosHint = h('div', { class: 'notice info hidden', role: 'status' }, icon('sos'),
    h('div', {}, 'Sign in first so SENSE can open SOS & Emergency right away.'));
  const user = h('input', { class: 'input', id: 'u', name: 'username', autocomplete: 'username', required: true,
    autocapitalize: 'none', spellcheck: 'false' });
  const pass = h('input', { class: 'input', id: 'p', name: 'password', type: 'password', required: true,
    autocomplete: setup ? 'new-password' : 'current-password' });
  const pass2 = setup ? h('input', { class: 'input', id: 'p2', type: 'password', required: true, autocomplete: 'new-password' }) : null;
  const btn = h('button', { class: 'btn primary block', type: 'submit' }, setup ? 'Create account' : 'Sign in');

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
  function show(msg) { err.textContent = msg; err.classList.remove('hidden'); }
  function requestSos() {
    location.hash = '#/sos';
    sosHint.classList.remove('hidden');
    if (user.isConnected) user.focus();
  }

  let cardContent;
  if (setup && !session.setup_allowed) {
    cardContent = h('div', { class: 'auth-card standalone' },
      h('h1', {}, 'Set up the guardian account'),
      h('p', {}, 'For safety, the first account can only be created on the SENSE computer itself.'),
      h('div', { class: 'notice info' }, icon('shield'),
        h('div', {}, 'On the SENSE computer, open ', h('span', { class: 'mono' }, 'http://localhost:8000'),
          ', or run ', h('span', { class: 'mono' }, 'python -m portal.auth set-password <name>'), ' in a terminal.')),
      sosHint,
      h('button', { class: 'btn', onclick: () => location.reload() }, 'I have done this'));
  } else {
    const artFrame = h('div', { class: 'auth-art-frame' },
      h('div', { class: 'hero-art-fallback', 'aria-hidden': 'true' }));
    const artImg = h('img', {
      src: '/static/img/story/scene1-morning.webp',
      width: '1280',
      height: '720',
      alt: 'Dadaji seated peacefully by a sunlit window beside guide dog Sunny before the day begins',
    });
    artImg.addEventListener('error', () => artFrame.classList.add('no-art'));
    artFrame.prepend(artImg);

    const formCard = h('div', { class: 'auth-card' },
      h('div', { class: 'brand' }, h('div', { class: 'brand-mark', 'aria-hidden': 'true' }, icon('shield')),
        h('div', {}, h('div', { class: 'brand-name' }, 'SENSE'), h('div', { class: 'brand-sub' }, 'Guardian dashboard'))),
      h('h1', {}, setup ? 'Create the guardian account' : 'Sign in'),
      h('p', {}, setup ? 'This account protects photos, household records and emergency alerts. Choose a strong password (at least 10 characters).'
        : 'Only guardians can see SENSE household information.'),
      sosHint,
      h('form', { class: 'stack', onsubmit: submit, novalidate: true },
        h('div', { class: 'field' }, h('label', { for: 'u' }, 'Username'), user),
        h('div', { class: 'field' }, h('label', { for: 'p' }, 'Password'), pass),
        setup ? h('div', { class: 'field' }, h('label', { for: 'p2' }, 'Type the password again'), pass2) : null,
        err, btn));

    cardContent = h('div', { class: 'auth-spread' },
      h('div', { class: 'auth-art' },
        artFrame,
        h('p', { class: 'auth-art-caption' }, 'Morning check-in'),
        h('p', { class: 'auth-art-sub' }, 'Private guardian notebook kept on the SENSE computer.')),
      formCard);
  }

  const top = h('header', { class: 'auth-top' },
    h('span', { class: 'auth-top-brand' }, 'SENSE Guardian'),
    h('button', { class: 'btn sos sm', type: 'button', onclick: requestSos }, icon('sos', 'sm'), 'SOS'));
  mount(root, h('div', { class: 'auth-page' }, top, h('main', { class: 'auth-wrap', id: 'main' }, cardContent)));
  if (user.isConnected) user.focus();
}
