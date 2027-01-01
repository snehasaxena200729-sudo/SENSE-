// The guardian dashboard: sign-in, the menu, which page is open, and the red strip that is
// on every page during an emergency. Each page lives in views/<name>.js.

import * as api from './api.js';
import { h, icon, mount, toast, ago, clock } from './ui.js';
import { startMotion, showProgress } from './motion.js';
import { the } from './words.js';
import { renderLogin } from './views/login.js';
import { introSeen, playIntro } from './intro/intro.js';
import now from './views/now.js';
import home from './views/home.js';
import people from './views/people.js';
import diary from './views/diary.js';
import sos from './views/sos.js';
import settings from './views/settings.js';

const PAGES = [
  { id: 'now', label: 'Now', icon: 'now', view: now },
  { id: 'home', label: 'Home', icon: 'home', view: home },
  { id: 'people', label: 'People', icon: 'users', view: people },
  { id: 'diary', label: 'Diary', icon: 'book', view: diary },
  { id: 'sos', label: 'Emergency', icon: 'sos', view: sos },
  { id: 'settings', label: 'Settings', icon: 'settings', view: settings },
];
// Addresses from the earlier dashboard, still in bookmarks and messages.
const MOVED = { overview: 'now', live: 'home/things', memory: 'home/things', homemap: 'home', reminders: 'diary' };

const state = { user: null, page: null, open: null, timer: null, introChecked: false };
const root = document.getElementById('root');

api.onUnauthorized(() => { if (state.user) { state.user = null; toast('The demo was closed. Open it again to start fresh.', 'error'); start(); } });

async function start() {
  stopAll();
  let s;
  try {
    s = await api.get('/api/session');
  } catch (e) {
    mount(root, h('div', { class: 'auth-wrap' }, h('div', { class: 'auth-card' },
      h('div', { class: 'wordmark' }, 'SENSE'),
      h('h1', {}, 'Can’t reach Sense'), h('p', {}, e.message),
      h('div', {}, h('button', { class: 'btn primary', onclick: start }, 'Try again')))));
    return;
  }
  await maybeIntro(s.authenticated);
  if (!s.authenticated) {
    renderLogin(root, s, (session) => { api.setCsrf(session.csrf); state.user = session.username; shell(); });
    return;
  }
  api.setCsrf(s.csrf);
  state.user = s.username;
  shell();
}

// The story plays once per browser, before the dashboard. A link to a page
// (#/sos) goes straight there, and so does an active emergency.
async function maybeIntro(signedIn) {
  if (state.introChecked) return;
  state.introChecked = true;
  if (location.hash || introSeen()) return;
  await story(signedIn);
}

async function story(signedIn) {
  const emergency = async () => {
    if (!signedIn) return false;
    try { return Boolean((await api.get('/api/overview')).sos.active); } catch (e) { return false; }
  };
  if (await emergency()) return;
  await playIntro({ shouldStop: emergency });
}

function stopAll() {
  if (state.open) state.open.stop();
  state.open = state.page = null;
  clearInterval(state.timer);
  window.onhashchange = window.onresize = null;
}

// ------------------------------------------------------------------ shell
let els = {};

function shell() {
  const pill = h('span', { class: 'nav-pill', 'aria-hidden': 'true' });
  const count = h('span', { class: 'nav-count hidden' });
  const nav = h('nav', { class: 'nav', 'aria-label': 'Main' }, pill,
    PAGES.map((p) => h('a', { href: `#/${p.id}`, dataset: { page: p.id } }, icon(p.icon), p.label,
      p.id === 'people' ? count : null)));
  const banner = h('div', { class: 'sos-banner hidden', role: 'alert' });
  const demo = h('p', { class: 'demo-strip' }, h('strong', {}, 'Demo. '),
    'An invented family and home, with no camera. Try anything: only you see your changes.');
  const content = h('main', { class: 'content', id: 'main', tabindex: '-1' });
  const sosLink = () => h('a', { class: 'btn sos', href: '#/sos' }, icon('sos', 'sm'), 'SOS');
  const app = h('div', { class: 'app' },
    h('div', { class: 'topbar' }, h('div', { class: 'wordmark' }, 'SENSE'), sosLink(), account()),
    h('div', { class: 'rail' }, h('div', { class: 'wordmark', 'aria-hidden': 'true' }, 'SENSE'), nav, account()),
    h('div', { class: 'main' }, demo, banner, h('div', { class: 'sos-float' }, sosLink()), content));
  mount(root, app);
  els = { app, nav, pill, count, content, banner };
  window.onhashchange = route;
  window.onresize = movePill;
  route();
  refreshBanner();
  state.timer = setInterval(refreshBanner, 4000);
}

// One round button with the guardian's initial. Signing out and the story are inside it.
function account() {
  let menu = null;
  const btn = h('button', { class: 'account-btn', type: 'button', 'aria-label': `Your account, ${state.user}`,
    'aria-expanded': 'false', onclick: () => (menu ? close() : show()) }, state.user.charAt(0).toUpperCase());
  const box = h('div', { class: 'account' }, btn);

  function show() {
    menu = h('div', { class: 'account-menu', role: 'group', 'aria-label': 'Your account' },
      h('div', { class: 'who' }, h('strong', {}, state.user),
        h('span', { class: 'muted small' }, 'This family and home are invented. Signing out deletes your copy.')),
      h('button', { type: 'button', onclick: () => { close(true); story(true); } }, icon('play', 'sm'), 'Watch the story'),
      h('button', { type: 'button', onclick: signOut }, icon('logout', 'sm'), 'Sign out'));
    box.append(menu);
    btn.setAttribute('aria-expanded', 'true');
    menu.querySelector('button').focus();
    document.addEventListener('pointerdown', outside);
    box.addEventListener('keydown', onKey);
    box.addEventListener('focusout', onFocusOut);
  }
  function close(refocus) {
    if (!menu) return;
    const gone = menu;
    menu = null;                       // first: removing it fires focusout
    gone.remove();
    btn.setAttribute('aria-expanded', 'false');
    document.removeEventListener('pointerdown', outside);
    box.removeEventListener('keydown', onKey);
    box.removeEventListener('focusout', onFocusOut);
    if (refocus) btn.focus();
  }
  const outside = (e) => { if (!box.contains(e.target)) close(); };
  const onKey = (e) => { if (e.key === 'Escape') close(true); };
  const onFocusOut = (e) => { if (e.relatedTarget && !box.contains(e.relatedTarget)) close(); };
  return box;
}

function route() {
  let path = (location.hash.replace(/^#\/?/, '') || 'now').split('?')[0];
  path = MOVED[path] || path;
  const [id, sub = ''] = path.split('/');
  const p = PAGES.find((x) => x.id === id) || PAGES[0];
  document.title = `${p.label}, SENSE Guardian`;
  if (state.page === p.id && state.open.go) { state.open.go(sub); return; }
  if (state.open) state.open.stop();
  state.page = p.id;
  for (const a of els.nav.querySelectorAll('a')) {
    if (a.dataset.page === p.id) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
  }
  els.app.classList.toggle('on-emergency', p.id === 'sos');
  movePill();
  showBanner();
  els.content.replaceChildren();
  window.scrollTo(0, 0);
  state.open = p.view(els.content, { refreshBanner, sub }) || { stop() {} };
  els.content.focus({ preventScroll: true });
}

// The marigold patch slides to the open page's place in the menu.
function movePill() {
  const a = els.nav.querySelector('[aria-current="page"]');
  if (!a) return;
  Object.assign(els.pill.style, { width: `${a.offsetWidth}px`, height: `${a.offsetHeight}px`,
    transform: `translate(${a.offsetLeft}px, ${a.offsetTop}px)` });
}

async function signOut() {
  try { await api.post('/api/logout'); } catch (e) { /* signed out anyway */ }
  state.user = null;
  start();
}

// ------------------------------------------------------------------ the strip on every page during an SOS
const TOLD = {
  SENT: 'Your alert was delivered.', PARTIAL: 'The alert reached some of your contacts.', SENDING: 'Sending the alert…',
  PENDING: 'Sending the alert…', FAILED: 'The alert could not be sent.',
  NOT_CONFIGURED: 'No alert was sent: Telegram and SMS are not set up.',
};

async function refreshBanner() {
  let o;
  try { o = await api.get('/api/overview'); } catch (e) { return; }
  if (!els.app.isConnected) return;
  els.count.textContent = String(o.unknown_count);
  els.count.setAttribute('aria-label', `${o.unknown_count} to name`);
  els.count.classList.toggle('hidden', !o.unknown_count);
  els.nav.querySelector('[data-page="sos"]').classList.toggle('alarm', o.sos.active);
  els.app.classList.toggle('alarm-on', o.sos.active);
  if (!o.sos.active) {
    els.banner.replaceChildren();
    showBanner();
    return;
  }
  const latest = o.sos.latest || {};
  const line = `Asked for at ${clock(o.sos.timestamp)}, ${ago(o.sos.timestamp)}. ${TOLD[latest.delivery_status] || ''}`;
  if (els.banner.dataset.line !== line || !els.banner.firstChild) {      // same words: don't read them out again
    els.banner.dataset.line = line;
    els.banner.replaceChildren(
      h('span', { class: 'pulse', 'aria-hidden': 'true' }),
      h('div', { class: 'grow' }, h('strong', {}, `Help needed${latest.room ? ` in ${the(latest.room)}` : ''}. `), line),
      h('a', { class: 'btn on-red', href: '#/sos' }, 'Open emergency'));
  }
  showBanner();
}

// The emergency page has its own red heading, so the strip rests there and comes back on leaving it.
function showBanner() {
  els.banner.classList.toggle('hidden', state.page === 'sos' || !els.banner.firstChild);
}

startMotion();
api.watchPosts(showProgress);
start();
