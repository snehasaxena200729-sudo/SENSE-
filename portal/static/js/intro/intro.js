// The story shown before the dashboard: a painted walk with a guide dog. It
// shows no household data, so it is safe before sign-in. It never stands in the
// way of an emergency: `shouldStop` is asked while it plays.
import { h, mount } from '../ui.js';
import { STOPS } from './story.js';

const SEEN = 'sense.intro.seen';

export function introSeen() {
  try { return localStorage.getItem(SEEN) === '1'; } catch (e) { return false; }
}

function markSeen() {
  try { localStorage.setItem(SEEN, '1'); } catch (e) { /* private browsing */ }
}

function stylesheet() {
  if (document.getElementById('intro-css')) return Promise.resolve();
  return new Promise((resolve) => {
    const link = h('link', { id: 'intro-css', rel: 'stylesheet', href: '/static/css/intro.css' });
    link.addEventListener('load', resolve);
    link.addEventListener('error', resolve);
    document.head.append(link);
  });
}

// Plays the story over the page; resolves when it is finished or skipped.
export async function playIntro({ shouldStop } = {}) {
  await stylesheet();
  const still = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const before = document.activeElement;
  const root = document.getElementById('root');

  const world = h('div', { class: 'intro-world' });
  const kicker = h('div', { class: 'intro-kicker' });
  const heading = h('h1', { class: 'intro-heading', id: 'intro-heading' });
  const text = h('p', { class: 'intro-text' });
  const words = h('div', { class: 'intro-words', 'aria-live': 'polite' }, kicker, heading, text);
  const next = h('button', { class: 'intro-next', type: 'button' });
  const dots = h('div', { class: 'intro-dots', 'aria-hidden': 'true' }, STOPS.map(() => h('span')));
  const restart = h('button', { class: 'intro-link', type: 'button' }, 'Start over');
  const skip = h('button', { class: 'intro-link', type: 'button' }, 'Skip story');
  const overlay = h('div', { class: 'intro', role: 'dialog', 'aria-modal': 'true', 'aria-labelledby': 'intro-heading' },
    world,
    h('header', { class: 'intro-bar' }, restart, h('span', { class: 'intro-brand' }, 'SENSE'), skip),
    words,
    h('footer', { class: 'intro-foot' }, next, dots));
  document.body.append(overlay);
  document.body.classList.add('intro-open');
  root.inert = true;

  let stage = null;
  let index = 0;
  let busy = false;
  let closed = false;
  let done;
  const finished = new Promise((resolve) => { done = resolve; });

  function write() {
    const s = STOPS[index];
    overlay.dataset.stop = s.id;
    mount(kicker, s.kicker);
    mount(heading, s.heading);
    mount(text, s.text);
    mount(next, s.button);
    restart.classList.toggle('intro-hidden', index === 0);
    [...dots.children].forEach((d, i) => d.classList.toggle('on', i === index));
  }

  async function show(i, options) {
    if (busy || closed) return;
    busy = true;
    index = i;
    overlay.classList.add('intro-moving');
    await new Promise((resolve) => setTimeout(resolve, still ? 0 : 450));
    write();
    if (stage) await stage.go(i, options);
    overlay.classList.remove('intro-moving');
    busy = false;
    if (!closed) next.focus({ preventScroll: true });
  }

  function close(reason) {
    if (closed) return;
    closed = true;
    markSeen();
    clearInterval(watch);
    overlay.classList.add('intro-leaving');
    setTimeout(() => {
      if (stage) stage.dispose();
      overlay.remove();
      document.body.classList.remove('intro-open');
      root.inert = false;
      if (before && before.isConnected) before.focus({ preventScroll: true });
      done(reason);
    }, still ? 0 : 700);
  }

  next.addEventListener('click', () => {
    if (index === STOPS.length - 1) close('finished');
    else show(index + 1, { burst: index === 0 });
  });
  restart.addEventListener('click', () => show(0));
  skip.addEventListener('click', () => close('skipped'));
  overlay.addEventListener('keydown', (e) => { if (e.key === 'Escape') close('skipped'); });

  const watch = setInterval(async () => {
    if (shouldStop && await shouldStop()) close('emergency');
  }, 4000);

  write();
  skip.focus({ preventScroll: true });

  // The words and buttons work without the paintings (no WebGL, or a failed load).
  try {
    const [{ loadArt }, { createStage }] = await Promise.all([import('./art.js'), import('./stage.js')]);
    const art = await loadArt();
    if (!closed) {
      stage = createStage(world, art, STOPS, { still });
      if (index) stage.go(index);
    }
  } catch (e) {
    console.warn('Story scenery unavailable:', e);
  }
  return finished;
}
