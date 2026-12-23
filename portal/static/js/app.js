// SENSE Guardian Dashboard: sign-in, app shell, navigation and the always-
// visible SOS banner. Each page lives in views/<name>.js.

import * as api from './api.js';
import { h, icon, mount, toast, ago, clock } from './ui.js';
import { maybeRunIntro, clearIntroSeen } from './intro.js';
import { renderLogin } from './views/login.js';
import overview from './views/overview.js';
import live from './views/live.js';
import people from './views/people.js';
import memory from './views/memory.js';
import sos from './views/sos.js';
import reminders from './views/reminders.js';
import settings from './views/settings.js';

const VIEWS = [
  { id: 'overview', label: 'Overview', icon: 'home', view: overview },
  { id: 'live', label: 'Live Environment', icon: 'eye', view: live },
  { id: 'people', label: 'People & Identity', icon: 'users', view: people },
  { id: 'memory', label: 'Environmental Memory', icon: 'box', view: memory },
  { id: 'reminders', label: 'Reminders', icon: 'bell', view: reminders },
  { id: 'sos', label: 'SOS & Emergency', icon: 'sos', view: sos, cls: 'nav-sos' },
  { id: 'settings', label: 'Settings', icon: 'settings', view: settings },
];

const state = { user: null, current: null, stopView: null, bannerTimer: null };
const root = document.getElementById('root');

api.onUnauthorized(() => { if (state.user) { state.user = null; toast('You were signed out.', 'error'); start(); } });

async function start(forceIntro = false) {
  stopAll();
  const sessionReq = api.get('/api/session').then((data) => ({ ok: true, data })).catch((e) => ({ ok: false, error: e }));
  await maybeRunIntro(root, {
    force: forceIntro,
    onSos: () => { location.hash = '#/sos'; },
  });
  const res = await sessionReq;
  if (!res.ok) {
    mount(root, h('div', { class: 'auth-wrap' }, h('div', { class: 'auth-card' },
      h('h1', {}, 'SENSE dashboard is not reachable'), h('p', {}, res.error.message),
      h('button', { class: 'btn primary', onclick: () => start(false) }, 'Try again'))));
    return;
  }
  const s = res.data;
  if (!s.authenticated) {
    renderLogin(root, s, (session) => { api.setCsrf(session.csrf); state.user = session.username; shell(); });
    return;
  }
  api.setCsrf(s.csrf);
  state.user = s.username;
  shell();
}

function stopAll() {
  if (state.stopView) state.stopView();
  state.stopView = null;
  clearInterval(state.bannerTimer);
}

// ------------------------------------------------------------------ shell
let els = {};

function shell() {
  const nav = h('nav', { class: 'nav', 'aria-label': 'Main' },
    VIEWS.map((v) => h('a', { href: `#/${v.id}`, class: v.cls || '', dataset: { view: v.id } },
      icon(v.icon), h('span', {}, v.label),
      v.id === 'people' ? h('span', { class: 'badge amber hidden', id: 'nav-unknown' }) : null,
      v.id === 'sos' ? h('span', { class: 'badge rose hidden', id: 'nav-sos' }, 'ACTIVE') : null)));
  const logout = h('button', { class: 'btn ghost sm', onclick: signOut }, icon('logout', 'sm'), 'Sign out');
  const replay = h('button', { class: 'btn ghost sm', onclick: () => { clearIntroSeen(); start(true); } }, 'Replay story');
  const sidebar = h('aside', { class: 'sidebar' },
    h('div', { class: 'brand' }, h('div', { class: 'brand-mark', 'aria-hidden': 'true' }, icon('shield')),
      h('div', {}, h('div', { class: 'brand-name' }, 'SENSE'), h('div', { class: 'brand-sub' }, 'Guardian dashboard'))),
    nav,
    h('div', { class: 'sidebar-foot' },
      h('div', { class: 'row' }, icon('lock', 'sm'), h('span', {}, 'Signed in as ', h('strong', {}, state.user))),
      h('div', { class: 'small' }, 'Photos and household data stay on the SENSE computer.'),
      replay,
      logout));
  const heading = h('h1', {}, '');
  const statusPill = h('span', { class: 'badge', id: 'top-status' }, '…');
  const sosBtn = h('button', { class: 'btn sos sm', onclick: () => location.hash = '#/sos' }, icon('sos', 'sm'), 'SOS');
  const menuBtn = h('button', { class: 'btn ghost menu-btn', 'aria-label': 'Open menu', 'aria-expanded': 'false',
    onclick: () => toggleNav() }, icon('menu'));
  const banner = h('div', { class: 'sos-banner hidden', role: 'alert' });
  const wash = h('div', { class: 'view-wash', 'aria-hidden': 'true' });
  const content = h('main', { class: 'content', id: 'main', tabindex: '-1' });
  const stage = h('div', { class: 'view-stage' }, content, wash);
  const app = h('div', { class: 'app' }, sidebar,
    h('div', { class: 'main' }, h('header', { class: 'topbar' }, menuBtn, heading, h('span', { class: 'spacer' }),
      statusPill, sosBtn), banner, stage));
  mount(root, app);
  els = { app, nav, heading, content, wash, banner, statusPill, menuBtn };
  nav.addEventListener('click', () => toggleNav(false));
  window.onhashchange = route;
  route();
  refreshBanner();
  state.bannerTimer = setInterval(refreshBanner, 4000);
}

function toggleNav(force) {
  const open = force === undefined ? !els.app.classList.contains('nav-open') : force;
  els.app.classList.toggle('nav-open', open);
  els.menuBtn.setAttribute('aria-expanded', String(open));
}

function route() {
  const id = (location.hash.replace(/^#\//, '') || 'overview').split('?')[0];
  const v = VIEWS.find((x) => x.id === id) || VIEWS[0];
  const changed = Boolean(state.current && state.current !== v.id);
  if (state.stopView) state.stopView();
  state.current = v.id;
  els.heading.textContent = v.label;
  document.title = `${v.label} · SENSE Guardian`;
  for (const a of els.nav.querySelectorAll('a')) {
    if (a.dataset.view === v.id) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
  }
  els.content.replaceChildren();
  const urgentVisible = v.id === 'sos' || !els.banner.classList.contains('hidden');
  triggerViewWash(changed && !urgentVisible);
  state.stopView = v.view(els.content, { refreshBanner }) || null;
  els.content.focus({ preventScroll: true });
}

function triggerViewWash(animate) {
  if (!els.wash || !els.content) return;
  els.wash.classList.remove('is-active');
  els.content.classList.remove('is-entering');
  if (!animate) return;
  void els.wash.offsetWidth;
  els.wash.classList.add('is-active');
  els.content.classList.add('is-entering');
}

async function signOut() {
  try { await api.post('/api/logout'); } catch (e) { /* signed out anyway */ }
  state.user = null;
  start();
}

// ------------------------------------------------------------------ SOS banner + status pill
async function refreshBanner() {
  let o;
  try { o = await api.get('/api/overview'); } catch (e) { return; }
  const st = o.status || {};
  els.statusPill.className = `badge ${st.running ? 'ok' : 'amber'}`;
  els.statusPill.replaceChildren(h('span', { class: 'dot', 'aria-hidden': 'true' }),
    st.running ? 'SENSE running' : 'SENSE not running');
  const nu = document.getElementById('nav-unknown');
  if (nu) { nu.textContent = String(o.unknown_count); nu.classList.toggle('hidden', !o.unknown_count); }
  const ns = document.getElementById('nav-sos');
  if (ns) ns.classList.toggle('hidden', !o.sos.active);
  const b = els.banner;
  if (!o.sos.active) { b.classList.add('hidden'); return; }
  const latest = o.sos.latest || {};
  const delivery = {
    SENT: 'Guardian notified', PARTIAL: 'Partly delivered', SENDING: 'Sending alert…', PENDING: 'Sending alert…',
    FAILED: 'Alert could not be sent', NOT_CONFIGURED: 'No Telegram/SMS set up',
  }[latest.delivery_status] || '';
  b.replaceChildren(
    h('span', { class: 'pulse', 'aria-hidden': 'true' }),
    h('div', { class: 'grow' }, h('strong', {}, 'Emergency: the user asked for help. '),
      `${latest.room ? `Room: ${latest.room}. ` : ''}${clock(o.sos.timestamp)} (${ago(o.sos.timestamp)}). `,
      delivery ? h('span', {}, delivery + '.') : null),
    h('a', { class: 'btn sm', href: '#/sos' }, 'Open SOS'),
  );
  b.classList.remove('hidden');
}

start();
