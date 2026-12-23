// 550vh Sticky Scroll-Through Storybook Diorama ("Sunny & Dadaji").
// CSP-safe: animates only transform, opacity, and strokeDashoffset via element.style.*.
// Persistent SOS & Skip to Dashboard buttons stay un-dimmed and un-parallaxed at all times.

import { h, icon } from './ui.js';

const SEEN_KEY = 'sense_stage2_intro_seen';
const LERP = 0.06;
const PX_PER_WALK_FRAME = 60;
const WALK_SETTLE_MS = 250;

// Exact chapter progress ranges across [0.00 -> 1.00]
export const CHAPTERS = [
  {
    id: 'morning',
    start: 0.00,
    end: 0.16,
    mid: 0.07,
    kicker: 'Chapter I · Morning',
    title: 'Before the day begins',
    body: 'Sunlight reaches the window. Sunny waits calmly beside Dadaji’s chair, ready for a quiet morning.',
    img: '/static/img/story/scene1-morning.webp',
    alt: 'Dadaji sitting in his sunlit bedroom beside guide dog Sunny before the day starts',
  },
  {
    id: 'find',
    start: 0.16,
    end: 0.36,
    mid: 0.26,
    kicker: 'Chapter II · Find it',
    title: 'Where did the keys go?',
    body: 'When everyday things go missing, SENSE remembers where they were last seen and guides a hand back to them.',
    img: '/static/img/story/scene2-find.webp',
    alt: 'Sunny resting his nose beside Dadaji’s misplaced keys with warm gold sparkles',
  },
  {
    id: 'door',
    start: 0.36,
    end: 0.56,
    mid: 0.46,
    kicker: 'Chapter III · Who’s there',
    title: 'Someone at the front door',
    body: 'Familiar faces are greeted by name; unfamiliar visitors stay strictly on the home computer for family review.',
    img: '/static/img/story/scene3-door.webp',
    alt: 'The front door opening to a familiar guest while Sunny wags his tail beside Dadaji',
  },
  {
    id: 'hallway',
    start: 0.56,
    end: 0.76,
    mid: 0.66,
    kicker: 'Chapter IV · Take me there',
    title: 'Step by step to the kitchen',
    body: 'Plain-spoken guidance through rooms you know—a steady helper alongside Sunny and a cane.',
    img: '/static/img/story/scene4-hallway.webp',
    alt: 'Sunny walking ahead down a sunlit hallway as Dadaji follows toward the kitchen',
  },
  {
    id: 'caretaker',
    start: 0.76,
    end: 0.90,
    mid: 0.83,
    kicker: 'Chapter V · Someone’s watching over',
    title: 'Far away, still close',
    body: 'Meera checks in calmly from her desk—live status, reminders, and one-tap SOS kept under one roof.',
    img: '/static/img/story/scene5-caretaker.webp',
    alt: 'Meera checking in calmly at her laptop with a gold vignette of Dadaji and Sunny at home',
  },
  {
    id: 'closing',
    start: 0.90,
    end: 1.00,
    mid: 0.96,
    kicker: 'Care Journal & Live Companion',
    title: 'SENSE',
    body: 'Open the guardian dashboard to check home status, review visitors, or reach SOS in one tap.',
    img: null,
    alt: '',
  },
];

export function hasSeenIntro() {
  try { return sessionStorage.getItem(SEEN_KEY) === '1'; } catch (e) { return false; }
}

export function markIntroSeen() {
  try { sessionStorage.setItem(SEEN_KEY, '1'); } catch (e) { /* storage disabled */ }
}

export function clearIntroSeen() {
  try { sessionStorage.removeItem(SEEN_KEY); } catch (e) { /* storage disabled */ }
}

function clamp01(v) { return v < 0 ? 0 : v > 1 ? 1 : v; }

function sceneMetrics(p, start, end, isFirst, isLast) {
  const span = Math.max(0.05, end - start);
  const fade = Math.min(0.06, span * 0.34);
  let opacity = 0;
  if (p >= start - (isFirst ? 0 : fade) && p <= end + (isLast ? 0 : fade)) {
    if (!isFirst && p < start + fade) {
      opacity = clamp01((p - (start - fade)) / (fade * 2));
    } else if (!isLast && p > end - fade) {
      opacity = clamp01(((end + fade) - p) / (fade * 2));
    } else {
      opacity = 1;
    }
  }
  const local = clamp01((p - start) / span);
  const scale = 0.95 + local * 0.1; // 0.95 -> 1.00 -> 1.05 depth glide
  return { opacity, scale };
}

export function maybeRunIntro(root, { force = false, onSos } = {}) {
  if (!force && hasSeenIntro()) return Promise.resolve('skipped');

  const reduced = Boolean(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
  const touchOnly = Boolean(window.matchMedia && window.matchMedia('(pointer: coarse)').matches);

  return new Promise((resolve) => {
    let finished = false;
    let rafId = 0;
    let settleTimer = 0;
    let rawProgress = 0;
    let smoothProgress = 0;
    let lastScrollY = 0;
    let walkDist = 0;
    let walkFrame = 0;
    let mouseTargetX = 0;
    let mouseTargetY = 0;
    let mouseX = 0;
    let mouseY = 0;
    let rmIndex = 0;
    let revealedChapter = -1;
    let revealTimer = 0;

    const skipBtn = h('button', { class: 'btn sm', type: 'button' }, reduced ? 'Enter dashboard' : 'Skip to Dashboard');
    const sosBtn = h('button', { class: 'btn sos sm', type: 'button' }, icon('sos', 'sm'), 'SOS');

    const sunbeamImg = h('img', {
      class: 'story-sunbeam',
      src: '/static/img/story/decor-sunbeam.webp',
      width: '720',
      height: '694',
      alt: '',
      'aria-hidden': 'true',
    });
    sunbeamImg.addEventListener('error', () => sunbeamImg.classList.add('hidden'));
    const sunHalo = h('div', { class: 'story-sun-halo', 'aria-hidden': 'true' });
    const farLayer = h('div', { class: 'story-far', 'aria-hidden': 'true' }, sunHalo, sunbeamImg);

    const sceneLayers = CHAPTERS.map((ch, idx) => {
      if (!ch.img) return null;
      const layer = h('div', { class: 'story-scene-layer', dataset: { chapter: String(idx) } },
        h('div', { class: 'story-scene-fallback', 'aria-hidden': 'true' }));
      const img = h('img', {
        class: 'story-scene-img',
        src: ch.img,
        width: '1280',
        height: '720',
        loading: idx === 0 ? 'eager' : 'lazy',
        alt: ch.alt,
      });
      img.addEventListener('error', () => layer.classList.add('no-scene'));
      layer.prepend(img);
      return layer;
    });
    const scenesBox = h('div', { class: 'story-scenes' }, sceneLayers);

    const ribbonImg = h('img', {
      class: 'story-decor-ribbon',
      src: '/static/img/story/decor-ribbon.webp',
      width: '960',
      height: '359',
      alt: '',
      'aria-hidden': 'true',
    });
    ribbonImg.addEventListener('error', () => ribbonImg.classList.add('hidden'));

    const starsImg = h('img', {
      class: 'story-decor-stars',
      src: '/static/img/story/decor-stars.webp',
      width: '520',
      height: '369',
      alt: '',
      'aria-hidden': 'true',
    });
    starsImg.addEventListener('error', () => starsImg.classList.add('hidden'));

    const pawsImg = h('img', {
      class: 'story-decor-paws',
      src: '/static/img/story/decor-paws.webp',
      width: '640',
      height: '267',
      alt: '',
      'aria-hidden': 'true',
    });
    pawsImg.addEventListener('error', () => pawsImg.classList.add('hidden'));

    const motesBox = h('div', { class: 'story-motes', 'aria-hidden': 'true' },
      Array.from({ length: 22 }, (_, i) => h('span', { class: `story-mote story-mote-${i}` })));

    const SVG = 'http://www.w3.org/2000/svg';
    const threadSvg = document.createElementNS(SVG, 'svg');
    threadSvg.setAttribute('class', 'story-thread-svg');
    threadSvg.setAttribute('viewBox', '0 0 1200 80');
    threadSvg.setAttribute('preserveAspectRatio', 'none');
    threadSvg.setAttribute('aria-hidden', 'true');
    const threadPath = document.createElementNS(SVG, 'path');
    threadPath.setAttribute('class', 'story-thread-path');
    threadPath.setAttribute('d', 'M 30 56 C 260 22, 470 72, 690 42 C 890 16, 1040 58, 1170 30');
    threadSvg.append(threadPath);
    const threadLen = 1260;
    threadPath.style.strokeDasharray = String(threadLen);
    threadPath.style.strokeDashoffset = String(threadLen);

    const decorLayer = h('div', { class: 'story-decor', 'aria-hidden': 'true' },
      motesBox, ribbonImg, starsImg, pawsImg, threadSvg);

    const walkImgs = [1, 2, 3, 4].map((n, idx) => {
      const im = h('img', {
        class: `story-sunny-frame${idx === 0 ? ' is-shown' : ''}`,
        src: `/static/img/story/sunny-walk-${n}.webp`,
        width: '460',
        height: '340',
        alt: '',
      });
      im.addEventListener('error', () => im.classList.add('hidden'));
      return im;
    });
    const sitImg = h('img', {
      class: 'story-sunny-sit',
      src: '/static/img/story/sunny-sit.webp',
      width: '315',
      height: '420',
      alt: '',
    });
    sitImg.addEventListener('error', () => sitImg.classList.add('hidden'));
    const sunnyBox = h('div', { class: 'story-sunny is-resting', 'aria-hidden': 'true' }, walkImgs, sitImg);

    const enterBtn = h('button', { class: 'btn primary', type: 'button' }, 'Enter Dashboard');
    const captionEls = CHAPTERS.map((ch) => h('div', {
      class: `story-caption${ch.id === 'closing' ? ' story-closing' : ''}`,
    },
      h('p', { class: 'story-chapter-kicker' }, ch.kicker),
      h('h1', { class: 'story-chapter-title' }, ch.title),
      h('p', { class: 'story-chapter-body' }, ch.body),
      ch.id === 'closing' ? enterBtn : null));
    const copyStage = h('div', { class: 'story-copy-stage' }, captionEls);

    const scrollHint = h('div', { class: 'story-scroll-hint' }, 'Scroll to walk with Sunny · or Skip anytime');
    const prevBtn = h('button', { class: 'btn sm', type: 'button' }, 'Previous');
    const nextBtn = h('button', { class: 'btn primary sm', type: 'button' }, 'Next chapter');
    const rmControls = h('div', { class: 'story-rm-controls' }, prevBtn, nextBtn);

    const pips = CHAPTERS.map((ch, idx) => {
      const b = h('button', {
        class: `story-pip${idx === 0 ? ' is-active' : ''}`,
        type: 'button',
        'aria-label': `Jump to ${ch.kicker}`,
      });
      b.addEventListener('click', () => jumpToChapter(idx));
      return b;
    });

    const chrome = h('header', { class: 'story-chrome' },
      h('span', { class: 'story-brand-tag' }, 'SENSE · Sunny & Dadaji'),
      h('div', { class: 'story-actions' }, sosBtn, skipBtn));
    const foot = h('footer', { class: 'story-foot' },
      h('div', { class: 'story-pips', role: 'group', 'aria-label': 'Story chapters' }, pips),
      rmControls,
      scrollHint);

    const stage = h('div', { class: 'story-stage' }, chrome, farLayer, scenesBox, decorLayer, sunnyBox, copyStage, foot);
    const track = h('div', { class: 'story-track' }, stage);
    const overlay = h('section', {
      class: `story-overlay${reduced ? ' is-reduced' : ''}`,
      'aria-label': 'Sunny and Dadaji story introduction',
    }, track);

    root.replaceChildren(overlay);
    overlay.scrollTop = 0;

    function showChapterCaption(idx) {
      if (idx === revealedChapter) return;
      revealedChapter = idx;
      clearTimeout(revealTimer);
      captionEls.forEach((el, i) => {
        if (i !== idx) el.classList.remove('is-visible');
      });
      if (reduced) {
        if (captionEls[idx]) captionEls[idx].classList.add('is-visible');
        return;
      }
      revealTimer = setTimeout(() => {
        if (!finished && captionEls[idx]) captionEls[idx].classList.add('is-visible');
      }, 150);
    }

    function applyReducedChapter(idx) {
      rmIndex = Math.max(0, Math.min(CHAPTERS.length - 1, idx));
      const ch = CHAPTERS[rmIndex];
      sceneLayers.forEach((layer, i) => {
        if (!layer) return;
        layer.style.opacity = i === rmIndex ? '1' : '0';
        layer.style.transform = 'scale(1)';
      });
      starsImg.style.opacity = ch.id === 'find' || ch.id === 'closing' ? '0.8' : '0';
      pawsImg.style.opacity = ch.id === 'hallway' ? '0.8' : '0';
      sunnyBox.style.opacity = ch.id === 'closing' ? '0' : '1';
      sunnyBox.style.transform = 'translate3d(8vw, 0, 0)';
      threadPath.style.strokeDashoffset = String(Math.round(threadLen * (1 - ch.mid)));
      pips.forEach((pip, i) => pip.classList.toggle('is-active', i === rmIndex));
      prevBtn.disabled = rmIndex === 0;
      nextBtn.textContent = rmIndex === CHAPTERS.length - 1 ? 'Enter Dashboard' : 'Next chapter';
      showChapterCaption(rmIndex);
    }

    function jumpToChapter(idx) {
      if (reduced) { applyReducedChapter(idx); return; }
      const maxScroll = Math.max(1, track.scrollHeight - overlay.clientHeight);
      const targetY = CHAPTERS[idx].mid * maxScroll;
      overlay.scrollTo({ top: targetY, behavior: 'smooth' });
    }

    function renderFrame(p) {
      // 1. Active chapter & scene crossfade + depth-glide (0.95 -> 1.0 -> 1.05)
      let activeIdx = 0;
      let bestOpacity = -1;
      for (let i = 0; i < CHAPTERS.length; i += 1) {
        const ch = CHAPTERS[i];
        const m = sceneMetrics(p, ch.start, ch.end, i === 0, i === CHAPTERS.length - 1);
        const layer = sceneLayers[i];
        if (layer) {
          layer.style.opacity = m.opacity.toFixed(3);
          layer.style.transform = `translate3d(${(mouseX * 6).toFixed(2)}px, ${(mouseY * 6).toFixed(2)}px, 0) scale(${m.scale.toFixed(4)})`;
        }
        if (p >= ch.start && p <= ch.end) activeIdx = i;
        if (m.opacity > bestOpacity) bestOpacity = m.opacity;
      }

      // Reveal caption after scene crosses 0.6 opacity (150ms stagger handled in showChapterCaption)
      const activeScene = sceneLayers[activeIdx];
      const activeOpacity = activeScene ? parseFloat(activeScene.style.opacity || '0') : 1;
      if (activeOpacity >= 0.6 || activeIdx === CHAPTERS.length - 1) {
        showChapterCaption(activeIdx);
      }

      pips.forEach((pip, i) => pip.classList.toggle('is-active', i === activeIdx));
      scrollHint.classList.toggle('is-hidden', p > 0.04);

      // 2. Far atmosphere & pointer parallax
      sunbeamImg.style.transform = `translate3d(${(mouseX * 10).toFixed(2)}px, ${(mouseY * 10).toFixed(2)}px, 0)`;
      sunHalo.style.transform = `translate3d(${(mouseX * 8).toFixed(2)}px, ${(mouseY * 8).toFixed(2)}px, 0) scale(${(1 + p * 0.14).toFixed(3)})`;

      // 3. Foreground gold ribbon, stars (Find it), paws (Take me there)
      ribbonImg.style.transform = `translate3d(${(mouseX * 14 - p * 40).toFixed(2)}px, ${(mouseY * 14).toFixed(2)}px, 0)`;
      starsImg.style.opacity = sceneMetrics(p, 0.16, 0.36, false, false).opacity.toFixed(3);
      starsImg.style.transform = `translate3d(${(mouseX * 14).toFixed(2)}px, ${(mouseY * 14).toFixed(2)}px, 0)`;
      pawsImg.style.opacity = sceneMetrics(p, 0.56, 0.76, false, false).opacity.toFixed(3);
      pawsImg.style.transform = `translate3d(${(mouseX * 12 + p * 28).toFixed(2)}px, ${(mouseY * 12).toFixed(2)}px, 0)`;

      // 4. SVG gold ink thread
      threadPath.style.strokeDashoffset = String(Math.round(threadLen * (1 - p)));

      // 5. Living Sunny trotting horizontally from 6vw -> 68vw across chapters
      const sunnyTravel = clamp01(p / 0.90);
      const xVw = 6 + sunnyTravel * 62;
      const sunnyOp = p > 0.92 ? clamp01((0.97 - p) / 0.05) : 1;
      sunnyBox.style.opacity = sunnyOp.toFixed(3);
      sunnyBox.style.transform = `translate3d(${xVw.toFixed(2)}vw, 0, 0)`;

      // 6. Gentle foreground text parallax (±3px)
      copyStage.style.transform = `translate3d(${(mouseX * 3).toFixed(2)}px, ${(mouseY * 3).toFixed(2)}px, 0)`;
    }

    function onScroll() {
      const maxScroll = Math.max(1, track.scrollHeight - overlay.clientHeight);
      const y = overlay.scrollTop;
      rawProgress = clamp01(y / maxScroll);
      const delta = Math.abs(y - lastScrollY);
      lastScrollY = y;
      if (delta > 0.5 && !reduced) {
        walkDist += delta;
        const nextFrame = Math.floor(walkDist / PX_PER_WALK_FRAME) % walkImgs.length;
        if (nextFrame !== walkFrame) {
          walkImgs[walkFrame].classList.remove('is-shown');
          walkFrame = nextFrame;
          walkImgs[walkFrame].classList.add('is-shown');
        }
        sunnyBox.classList.remove('is-resting');
        clearTimeout(settleTimer);
        settleTimer = setTimeout(() => {
          if (!finished) sunnyBox.classList.add('is-resting');
        }, WALK_SETTLE_MS);
      }
    }

    function onMouseMove(e) {
      if (reduced || touchOnly) return;
      mouseTargetX = (e.clientX / Math.max(1, window.innerWidth)) * 2 - 1;
      mouseTargetY = (e.clientY / Math.max(1, window.innerHeight)) * 2 - 1;
    }

    function onVisibility() {
      motesBox.classList.toggle('is-paused', Boolean(document.hidden));
    }

    function onKey(e) {
      if (e.key === 'Escape') { finish('skipped'); return; }
      if (reduced) {
        if (e.key === 'ArrowRight') applyReducedChapter(rmIndex + 1);
        if (e.key === 'ArrowLeft') applyReducedChapter(rmIndex - 1);
      }
    }

    function tick() {
      if (finished) return;
      smoothProgress += (rawProgress - smoothProgress) * LERP;
      mouseX += (mouseTargetX - mouseX) * 0.05;
      mouseY += (mouseTargetY - mouseY) * 0.05;
      renderFrame(smoothProgress);
      rafId = requestAnimationFrame(tick);
    }

    function cleanup() {
      cancelAnimationFrame(rafId);
      clearTimeout(settleTimer);
      clearTimeout(revealTimer);
      overlay.removeEventListener('scroll', onScroll);
      overlay.removeEventListener('mousemove', onMouseMove);
      document.removeEventListener('visibilitychange', onVisibility);
      document.removeEventListener('keydown', onKey);
    }

    function finish(reason) {
      if (finished) return;
      finished = true;
      markIntroSeen();
      cleanup();
      if (reason === 'sos' && typeof onSos === 'function') onSos();
      if (reduced) { overlay.remove(); resolve(reason); return; }
      overlay.classList.add('is-leaving');
      setTimeout(() => { overlay.remove(); resolve(reason); }, 340);
    }

    skipBtn.addEventListener('click', () => finish('skipped'));
    enterBtn.addEventListener('click', () => finish('completed'));
    sosBtn.addEventListener('click', () => finish('sos'));
    prevBtn.addEventListener('click', () => applyReducedChapter(rmIndex - 1));
    nextBtn.addEventListener('click', () => {
      if (rmIndex >= CHAPTERS.length - 1) finish('completed');
      else applyReducedChapter(rmIndex + 1);
    });

    document.addEventListener('visibilitychange', onVisibility);
    document.addEventListener('keydown', onKey);

    if (reduced) {
      applyReducedChapter(0);
    } else {
      overlay.addEventListener('scroll', onScroll, { passive: true });
      if (!touchOnly) overlay.addEventListener('mousemove', onMouseMove, { passive: true });
      renderFrame(0);
      showChapterCaption(0);
      rafId = requestAnimationFrame(tick);
    }
    skipBtn.focus({ preventScroll: true });
  });
}
