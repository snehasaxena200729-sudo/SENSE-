// The music of the story: a slow warm chord for each chapter with a few music-box notes over it,
// in a soft echo. It is made here in the browser, so there is no sound file to load.
const hz = (note) => 440 * 2 ** ((note - 69) / 12);

// One entry per stop: the chord that is held, and the notes the music box may pick (MIDI numbers).
const CHAPTERS = [
  { hold: [38, 50, 57, 62, 66], pick: [74, 76, 78, 81, 86] },     // the title: D
  { hold: [43, 50, 59, 62, 66], pick: [71, 74, 78, 81, 83] },     // someone is there: G
  { hold: [42, 54, 57, 61, 64], pick: [73, 76, 78, 81, 85] },     // something ahead: F sharp minor
  { hold: [47, 54, 57, 62, 66], pick: [74, 76, 78, 81, 85] },     // remembering: B minor
  { hold: [40, 52, 59, 62, 67], pick: [71, 74, 76, 78, 83] },     // something moved: E minor
  { hold: [43, 50, 57, 59, 62], pick: [74, 76, 78, 81, 83] },     // guiding: G
  { hold: [45, 52, 57, 62, 64], pick: [69, 74, 76, 78, 81] },     // calling for help: A, unresolved
  { hold: [38, 50, 57, 62, 66], pick: [78, 81, 83, 86, 90] },     // home: D again
];
const LEVEL = 0.55;

// The echo of a large quiet room: noise that dies away.
function echo(ctx) {
  const seconds = 4;
  const buffer = ctx.createBuffer(2, seconds * ctx.sampleRate, ctx.sampleRate);
  for (let c = 0; c < 2; c += 1) {
    const d = buffer.getChannelData(c);
    let soft = 0;
    for (let i = 0; i < d.length; i += 1) {
      soft += ((Math.random() * 2 - 1) - soft) * 0.35;          // dull, as in a room with curtains
      d[i] = soft * (1 - i / d.length) ** 3.2;
    }
  }
  const node = ctx.createConvolver();
  node.buffer = buffer;
  return node;
}

// Sets up the instruments on any audio context, so the music can also be rendered to a file.
export function instruments(ctx) {
  const master = ctx.createGain();
  master.gain.value = 0;
  const limit = ctx.createDynamicsCompressor();
  master.connect(limit).connect(ctx.destination);
  const room = echo(ctx);
  const wet = ctx.createGain();
  wet.gain.value = 0.5;
  room.connect(wet).connect(master);
  const warm = ctx.createBiquadFilter();
  warm.type = 'lowpass';
  warm.frequency.value = 720;
  warm.connect(master);
  warm.connect(room);

  // Holds a chord; returns a function that lets it go.
  function chord(notes, at) {
    const out = ctx.createGain();
    out.gain.setValueAtTime(0, at);
    out.gain.linearRampToValueAtTime(1, at + 3.5);
    out.connect(warm);
    const voices = [];
    notes.forEach((note, i) => {
      for (const drift of [-4, 5]) {
        const osc = ctx.createOscillator();
        osc.type = i === 0 ? 'sine' : 'triangle';
        osc.frequency.value = hz(note);
        osc.detune.value = drift;
        const g = ctx.createGain();
        g.gain.value = i === 0 ? 0.075 : 0.04;
        // each note swells and fades at its own pace
        const sway = ctx.createOscillator();
        const depth = ctx.createGain();
        sway.frequency.value = 0.05 + 0.017 * i;
        depth.gain.value = g.gain.value * 0.45;
        sway.connect(depth).connect(g.gain);
        osc.connect(g).connect(out);
        osc.start(at);
        sway.start(at);
        voices.push(osc, sway);
      }
    });
    return (end) => {
      out.gain.cancelScheduledValues(end);
      out.gain.setTargetAtTime(0, end, 1.3);
      for (const v of voices) v.stop(end + 8);
    };
  }

  // One music-box note.
  function pluck(note, at, loud) {
    const side = ctx.createStereoPanner();
    side.pan.value = Math.random() * 0.9 - 0.45;
    side.connect(master);
    side.connect(room);
    for (const [times, level, fade] of [[1, 1, 2.4], [2, 0.28, 1.1], [4.02, 0.09, 0.4]]) {
      const osc = ctx.createOscillator();
      osc.frequency.value = hz(note) * times;
      const g = ctx.createGain();
      g.gain.setValueAtTime(0, at);
      g.gain.linearRampToValueAtTime(loud * level, at + 0.008);
      g.gain.exponentialRampToValueAtTime(0.0001, at + fade);
      osc.connect(g).connect(side);
      osc.start(at);
      osc.stop(at + fade + 0.05);
    }
  }

  return { master, chord, pluck };
}

// Steps up and down the chapter's notes, now and then two together, with long rests.
export function melody(pick, state) {
  state.at = Math.min(pick.length - 1, Math.max(0, state.at + [-2, -1, -1, 1, 1, 2][Math.floor(Math.random() * 6)]));
  const notes = [pick[state.at]];
  if (Math.random() < 0.22) notes.push(pick[(state.at + 2) % pick.length]);
  return { notes, rest: Math.random() < 0.25 ? 3.4 : 0.9 + Math.random() * 1.1 };
}

// Returns { play(chapter), stop(), close() }, or null where the browser has no Web Audio.
export function createSound() {
  const Context = window.AudioContext || window.webkitAudioContext;
  if (!Context) return null;
  let ctx = null, band = null, release = null, timer = 0;
  let chapter = -1;
  const state = { at: 2 };

  const quiet = () => { if (ctx) { if (document.hidden) ctx.suspend(); else ctx.resume(); } };
  function next() {
    const { notes, rest } = melody(CHAPTERS[chapter].pick, state);
    if (!document.hidden) notes.forEach((n, i) => band.pluck(n, ctx.currentTime + 0.05 + i * 0.12, 0.085));
    timer = setTimeout(next, rest * 1000);
  }
  function fade(to, over) {
    band.master.gain.cancelScheduledValues(ctx.currentTime);
    band.master.gain.setTargetAtTime(to, ctx.currentTime, over);
  }

  return {
    play(index) {
      if (!ctx) {
        ctx = new Context();
        band = instruments(ctx);
        document.addEventListener('visibilitychange', quiet);
      }
      ctx.resume();
      fade(LEVEL, 0.9);
      if (index !== chapter) {
        if (release) release(ctx.currentTime);
        chapter = index;
        release = band.chord(CHAPTERS[index].hold, ctx.currentTime + 0.05);
      }
      clearTimeout(timer);
      timer = setTimeout(next, 1200);
    },
    stop() {
      clearTimeout(timer);
      if (ctx) fade(0, 0.3);
    },
    close() {
      clearTimeout(timer);
      document.removeEventListener('visibilitychange', quiet);
      if (!ctx) return;
      const old = ctx;
      fade(0, 0.35);
      setTimeout(() => old.close(), 2000);
      ctx = null;
    },
  };
}

export { CHAPTERS, LEVEL };
