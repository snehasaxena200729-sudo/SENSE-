// The story shown before the dashboard: a painted walk with a guide dog. It
// shows no household data, so it is safe before sign-in. It never stands in the
// way of an emergency: `shouldStop` is asked while it plays.
import { h, icon, mount } from '../ui.js';
import { STOPS } from './story.js';
import { createSound } from './sound.js';

const SEEN = 'sense.intro.seen';
const MUTED = 'sense.intro.muted';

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
  const hint = h('div', { class: 'intro-hint', 'aria-hidden': 'true' }, window.matchMedia('(pointer: coarse)').matches ? 'or swipe up' : 'or scroll');
  const restart = h('button', { class: 'intro-link', type: 'button' }, 'Start over');
  const skip = h('button', { class: 'intro-link', type: 'button' }, 'Skip story');
  const listen = h('button', { class: 'intro-link intro-sound', type: 'button' });
  const overlay = h('div', { class: 'intro', role: 'dialog', 'aria-modal': 'true', 'aria-labelledby': 'intro-heading' },
    world,
    h('header', { class: 'intro-bar' }, restart, h('span', { class: 'intro-brand' }, 'SENSE'), h('div', { class: 'intro-right' }, listen, skip)),
    words,
    h('footer', { class: 'intro-foot' }, next, dots, hint));
  document.body.append(overlay);
  document.body.classList.add('intro-open');
  root.inert = true;

  let stage = null;
  let index = 0;
  let busy = false;
  let pulled = 0;                    // how far the current scroll has come
  let closed = false;
  let done;
  const finished = new Promise((resolve) => { done = resolve; });

  // Browsers allow sound only after a first click, so the music comes in with "Begin the walk".
  const sound = createSound();
  let muted = false;
  try { muted = localStorage.getItem(MUTED) === '1'; } catch (e) { /* private browsing */ }
  function showSound() {
    mount(listen, icon(muted ? 'mute' : 'volume', 'sm'), muted ? 'Sound off' : 'Sound on');
    listen.setAttribute('aria-label', muted ? 'Turn the music on' : 'Turn the music off');
  }
  listen.classList.toggle('intro-hidden', !sound);
  listen.addEventListener('click', () => {
    muted = !muted;
    try { localStorage.setItem(MUTED, muted ? '1' : '0'); } catch (e) { /* private browsing */ }
    showSound();
    if (muted) sound.stop(); else sound.play(index);
  });
  showSound();
  if (sound && !muted && navigator.userActivation && navigator.userActivation.isActive) sound.play(0);   // opened with a click

  function write() {
    const s = STOPS[index];
    overlay.dataset.stop = s.id;
    overlay.style.setProperty('--glow', s.tint);
    hint.classList.toggle('intro-hidden', index === STOPS.length - 1);
    mount(kicker, s.kicker);
    mount(heading, s.heading);
    mount(text, s.text);
    mount(next, s.button);
    restart.classList.toggle('intro-hidden', index === 0);
    [...dots.children].forEach((d, i) => d.classList.toggle('on', i === index));
  }

  async function show(i) {
    if (busy || closed) return;
    busy = true;
    if (stage) stage.papers(i < index ? -1 : 1);       // the papers come first, then the walk
    index = i;
    overlay.classList.add('intro-moving');
    await new Promise((resolve) => setTimeout(resolve, still ? 0 : 450));
    write();
    if (sound && !muted) sound.play(i);
    if (stage) await stage.go(i);
    overlay.classList.remove('intro-moving');
    busy = false;
    pulled = 0;
    if (!closed) next.focus({ preventScroll: true });
  }

  function close(reason) {
    if (closed) return;
    closed = true;
    markSeen();
    clearInterval(watch);
    if (sound) sound.close();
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
    else show(index + 1);
  });

  // Scrolling, swiping and the arrow keys walk the story too. The picture leans with the first
  // bit of a scroll, then lets go. One long scroll moves one chapter, and only the button leaves the story.
  let lastWheel = 0;
  let spent = false;                 // this scroll has already moved a chapter
  let relax = 0;
  const canWalk = (way) => index + way >= 0 && index + way < STOPS.length;
  function pull(amount, enough) {
    pulled += amount;
    const way = Math.sign(pulled);
    if (Math.abs(pulled) >= enough && canWalk(way)) { spent = true; show(index + way); return; }
    const share = Math.max(-1, Math.min(1, pulled / enough));
    if (stage) stage.lean(canWalk(way) ? share : share * 0.25);
    clearTimeout(relax);
    relax = setTimeout(() => { pulled = 0; if (stage && !busy) stage.lean(0); }, 450);
  }
  overlay.addEventListener('wheel', (e) => {
    if (e.ctrlKey) return;           // zooming
    e.preventDefault();
    const now = performance.now();
    if (now - lastWheel > 180) spent = false;
    lastWheel = now;
    if (busy || closed || spent) return;
    const unit = e.deltaMode === 1 ? 33 : e.deltaMode === 2 ? 400 : 1;
    pull((Math.abs(e.deltaY) > Math.abs(e.deltaX) ? e.deltaY : e.deltaX) * unit, 75);
  }, { passive: false });
  let touchY = null;
  overlay.addEventListener('touchstart', (e) => { touchY = e.touches.length === 1 ? e.touches[0].clientY : null; spent = false; }, { passive: true });
  overlay.addEventListener('touchmove', (e) => {
    if (touchY === null) return;
    e.preventDefault();
    const y = e.touches[0].clientY;
    const moved = touchY - y;
    touchY = y;
    if (!busy && !closed && !spent) pull(moved, 70);
  }, { passive: false });
  overlay.addEventListener('keydown', (e) => {
    const way = { ArrowDown: 1, ArrowRight: 1, PageDown: 1, ArrowUp: -1, ArrowLeft: -1, PageUp: -1 }[e.key];
    if (!way) return;
    e.preventDefault();
    if (!e.repeat && canWalk(way)) show(index + way);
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
