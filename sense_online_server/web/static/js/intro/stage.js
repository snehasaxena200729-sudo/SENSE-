// The painted world: flat layers at different depths in a 3D scene, a camera
// that travels between stops, the guide dog, drifting light and a burst of cards.
import * as THREE from '../../vendor/three/three.module.min.js';
import { WALK_FRAMES } from './art.js';
import { BENDS, blinking, eyesClosed, living, strolling } from './motion.js';

const ease = (t) => (t < 0.5 ? 4 * t * t * t : 1 - ((-2 * t + 2) ** 3) / 2);

export function createStage(el, art, stops, { still = false } = {}) {
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  let sharpness = Math.min(window.devicePixelRatio || 1, 2);
  renderer.setPixelRatio(sharpness);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.domElement.setAttribute('aria-hidden', 'true');
  el.append(renderer.domElement);

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(35, 1, 0.1, 200);
  const textures = [];
  const texture = (image) => {
    const t = new THREE.Texture(image);
    t.colorSpace = THREE.SRGBColorSpace;
    t.anisotropy = 4;
    t.needsUpdate = true;
    textures.push(t);
    return t;
  };
  const cache = new Map();
  const material = (image) => {
    if (!cache.has(image)) {
      cache.set(image, new THREE.MeshBasicMaterial({ map: texture(image), transparent: true, depthWrite: false }));
    }
    return cache.get(image);
  };
  const unit = new THREE.PlaneGeometry(1, 1);
  // One painted layer. Height follows the picture's own shape, so real art of
  // another size still looks right.
  function layer(name, x, y, z, width, order, seed) {
    const image = art(name, seed);
    const mesh = new THREE.Mesh(unit, material(image));
    mesh.scale.set(width, (width * image.height) / image.width, 1);
    mesh.position.set(x, y, z);
    mesh.renderOrder = order;
    scene.add(mesh);
    return mesh;
  }

  // Things that move by themselves: each has a place, and rests while it is out of view.
  const moving = [];
  const move = (x, update) => { moving.push({ x, update }); };
  // A loose piece with its own opacity.
  function piece(name, x, y, z, width, order) {
    const mesh = layer(name, x, y, z, width, order);
    mesh.material = mesh.material.clone();
    return mesh;
  }
  // The place of a point in a painting, given in that painting's pixels.
  const at = (mesh, px, py, w, h) => [mesh.position.x + (px / w - 0.5) * mesh.scale.x,
    mesh.position.y + (0.5 - py / h) * mesh.scale.y];
  // Seconds since the camera reached a stop, or -1 while it is elsewhere.
  let here = 0;
  let arrived = 0;
  const since = (index, t) => (here === index ? Math.max(0, t - arrived) : -1);

  function steam(x, y, z, size, rise, order) {
    for (let i = 0; i < 3; i += 1) {
      const wisp = piece('steam', x, y, z, size, order);
      const tall = wisp.scale.y;
      move(x, (t) => {
        const p = (t * 0.28 + i / 3) % 1;
        wisp.position.set(x + Math.sin(t * 0.9 + i * 2) * size * 0.2 + p * size * 0.35, y + p * rise + tall / 2, z);
        wisp.scale.set(size * (0.7 + p * 0.6), tall * (0.6 + p * 0.6), 1);
        wisp.material.opacity = Math.sin(p * Math.PI) * 0.75;
      });
      moving[moving.length - 1].update(0);      // a fair still picture too
    }
  }
  function lit(x, y, z, size, order, low, high, phase = 0) {
    const g = piece('glow', x, y, z, size, order);
    g.material.opacity = (low + high) / 2;
    move(x, (t) => {
      const f = 0.5 + 0.35 * Math.sin(t * 1.3 + phase) + 0.15 * Math.sin(t * 4.1 + phase * 2);
      g.material.opacity = low + (high - low) * f;
    });
  }
  function twinkle(x, y, z, size, order, phase = 0) {
    const s = piece('spark', x, y, z, size, order);
    move(x, (t) => {
      const f = 0.5 + 0.5 * Math.sin(t * 1.7 + phase);
      s.scale.setScalar(size * (0.7 + 0.35 * f));
      s.material.opacity = 0.35 + 0.65 * f;
      s.rotation.z = Math.sin(t * 0.5 + phase) * 0.25;
    });
  }
  const flakeTex = texture(art('flake'));
  // Snow falling behind the panes of one window.
  function snowfall(win) {
    const n = 34;
    const flakes = new Float32Array(n * 3);
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.BufferAttribute(flakes, 3));
    const mat = new THREE.PointsMaterial({ map: flakeTex, size: 0.17, transparent: true, depthWrite: false });
    const snow = new THREE.Points(geo, mat);
    snow.renderOrder = win.renderOrder;
    snow.frustumCulled = false;
    scene.add(snow);
    const fall = (t) => {
      for (let i = 0; i < n; i += 1) {
        const px = 185 + ((i * 97) % 270) + Math.sin(t * 0.8 + i) * 9;
        const py = 135 + ((i * 61 + t * (26 + (i % 5) * 6)) % 470);
        const inside = py > 270 || (px - 320) ** 2 + (py - 270) ** 2 < 140 ** 2;
        const [x, y] = at(win, px, py, 640, 768);
        flakes[i * 3] = x;
        flakes[i * 3 + 1] = inside ? y : -99;
        flakes[i * 3 + 2] = win.position.z + 0.02;
      }
      geo.attributes.position.needsUpdate = true;
    };
    fall(0);
    move(win.position.x, fall);
  }

  const last = stops[stops.length - 1].x;
  // Indoors up to this wall; only the last stop, coming home, is outside.
  const door = last - 7;

  // Outside.
  layer('moon', last - 5.2, 4.3, -14, 5, 0);
  for (let x = door + 11; x < last + 30; x += 22) layer('hills', x, -0.2, -10, 24, 1);
  const clouds = [];
  for (let i = 0, x = door + 4; x < last + 16; i += 1, x += 7.5) {
    clouds.push(layer('cloud', x, 3.6 + (i % 3) * 0.9, -8 + (i % 2) * 2, 7 + (i % 3), 2));
  }
  layer('village', last - 2, 0.1, -9, 5.5, 3);
  // Level with the indoor boards, so the two meet cleanly at the wall.
  for (let x = door + 9; x < last + 26; x += 17.8) {
    layer('ground', x, -3.8, -4, 18.4, 4);
    layer('ground', x, -6.8, -3.8, 18.4, 4);
    layer('ground', x, -9.8, -3.7, 18.4, 4);
  }
  [door + 2.2, last + 6.9, last + 10].forEach((x, i) => {
    const tree = layer('tree', x, -0.7, -3 - i, 2.6, 5, 3 + i);
    move(x, living(tree, BENDS.tree, 10));
    [[-0.4, -0.6], [0.45, 0.1], [-0.15, 0.8], [0.6, -1.1]].forEach(([dx, dy], j) => {
      lit(x + dx, -0.7 + dy, -2.98 - i, 0.7, 5, 0.1, 0.9, i * 2 + j * 1.6);
    });
  });

  // Inside: wallpaper, boards, then windows and furniture between the stops.
  // Planes are cut off at the door.
  const indoors = (name, x, y, z, width, order, seed) => {
    if (x - width / 2 >= door) return null;
    const mesh = layer(name, x, y, z, width, order, seed);
    const over = x + width / 2 - door;
    if (over > 0) {
      const share = 1 - over / width;
      mesh.geometry = unit.clone();
      const { uv } = mesh.geometry.attributes;
      for (let i = 0; i < uv.count; i += 1) uv.setX(i, uv.getX(i) * share);
      mesh.scale.x = width - over;
      mesh.position.x = x - over / 2;
    }
    return mesh;
  };
  // The wallpaper's small figure changes from chapter to chapter.
  const papers = [];
  for (let x = -20; x < door; x += 8) {
    papers.push(indoors('wallpaper', x + 4, 5, -6, 8, 1, Math.max(0, Math.round((x + 4) / 14)) % 4 + 1));
  }
  for (let x = -24; x < door; x += 24) papers.push(indoors('floor', x + 12, -8, -4, 24, 2));
  // Its colour drifts with the walk too, a little warmer here, a little cooler there.
  const tints = stops.map((s) => new THREE.Color(s.tint).lerp(new THREE.Color('#ffffff'), 0.4));
  const tint = new THREE.Color();
  function colourWalls(x) {
    const p = Math.min(stops.length - 1.001, Math.max(0, (x - stops[0].x) / (stops[1].x - stops[0].x)));
    tint.copy(tints[Math.floor(p)]).lerp(tints[Math.floor(p) + 1], p % 1);
    for (const mesh of papers) mesh.material.color.copy(tint);
  }
  const decor = [
    ['window', -6.8, 0.9, -5, 4.6], ['frames', 7, 1.4, -5, 4.2], ['window', 21, 0.9, -5, 4.6],
    ['frames', 34.6, 1.4, -5, 4.2], ['bookshelf', 49, -0.2, -4, 3.4], ['window', 63, 0.9, -5, 4.6], ['window', 77, 0.9, -5, 4.6],
    ['lamp', -5.6, -0.7, -3, 2.2], ['plant', 6.4, -1.4, -3, 2.6], ['lamp', 20, -0.7, -3, 2.2],
    ['lamp', 36.6, -0.7, -3, 2.2], ['plant', 48, -1.4, -2.6, 2.4], ['lamp', 62, -0.7, -3, 2.2],
    ['plant', 87, -1.4, -3.9, 2.4],
  ];
  decor.forEach(([name, x, y, z, w], i) => {
    const mesh = indoors(name, x, y, z, w, 3);
    if (!mesh || art.painted(name)) return;
    if (BENDS[name]) {
      const sway = living(mesh, BENDS[name], 16);
      move(x, (t) => sway(t + i * 1.3));
    }
    if (name === 'window') snowfall(mesh);
    if (name === 'lamp') lit(...at(mesh, 192, 210, 384, 768), z + 0.02, 4.2, 3, 0.15, 0.75, i);
    if (name === 'frames') {
      // The second hand of the clock.
      const hand = new THREE.Mesh(unit, new THREE.MeshBasicMaterial({ color: 0xb8963f }));
      const pin = new THREE.Group();
      hand.scale.set(0.025, 0.36, 1);
      hand.position.y = 0.14;
      hand.renderOrder = 4;
      pin.position.set(...at(mesh, 510, 170, 640, 384), z + 0.02);
      pin.add(hand);
      scene.add(pin);
      move(x, (t) => { pin.rotation.z = -(Math.floor(t) + Math.min(1, (t % 1) * 6)) * (Math.PI / 30); });
    }
  });
  layer('wall_end', door, 0, -3.9, 2.8, 5).scale.y = 26;

  const props = { remembers: ['keys', 4.2, -0.9], notices: ['chair', 4.2, -0.6], knows: ['person', 3.8, -0.3],
    guides: ['doorway', 4.5, -0.55], help: ['phone', 4.4, -0.5], home: ['home', 6.4, -0.3] };
  // Each placeholder prop has one small thing going on. A real painting stays still.
  function enliven(name, mesh, index) {
    if (art.painted(name)) return;
    const { x, y, z } = mesh.position;
    if (name === 'person') {
      const arm = piece('person_arm', x, y, z, mesh.scale.x, 6);
      const [sx, sy] = at(mesh, 402, 408, 640, 768);
      const marks = piece('person_marks', ...at(mesh, 320, 265, 640, 768), z + 0.02, 2.28, 7);
      twinkle(...at(mesh, 545, 200, 640, 768), z, 0.36, 7);
      move(x, (t) => {
        const a = 0.13 * Math.sin(t * 5) * (0.35 + 0.65 * Math.max(0, Math.sin(t * 0.8))) - 0.04;
        arm.rotation.z = a;
        arm.position.x = sx + (x - sx) * Math.cos(a) - (y - sy) * Math.sin(a);
        arm.position.y = sy + (x - sx) * Math.sin(a) + (y - sy) * Math.cos(a);
        // The corners close in on the face, then breathe.
        const p = ease(Math.min(1, Math.max(0, since(index, t) / 1.4)));
        marks.material.opacity = p;
        marks.scale.setScalar(2.28 * (1.5 - 0.5 * p + 0.02 * Math.sin(t * 2.2)));
      });
    } else if (name === 'keys') {
      lit(...at(mesh, 330, 235, 640, 512), z + 0.02, 2.6, 6, 0, 0.6);
      twinkle(...at(mesh, 420, 150, 640, 512), z, 0.46, 7);
      twinkle(...at(mesh, 235, 170, 640, 512), z, 0.26, 7, 2.4);
    } else if (name === 'chair') {
      layer('chair_ghost', x, y, z - 0.02, mesh.scale.x, 5);
      move(x, (t) => {
        const p = ease(Math.min(1, Math.max(0, (since(index, t) - 0.5) / 1.8)));
        mesh.position.x = x - (145 / 640) * mesh.scale.x * (1 - p);
      });
    } else if (name === 'doorway') {
      steam(...at(mesh, 584, 400, 768, 768), z + 0.02, 0.34, 0.5, 7);
      lit(...at(mesh, 384, 215, 768, 768), z + 0.02, 2.2, 6, 0.1, 0.7);
    } else if (name === 'phone') {
      const [cx, cy] = at(mesh, 320, 315, 640, 640);
      for (let i = 0; i < 3; i += 1) {
        const ripple = piece('ripple', cx, cy, z - 0.02, 1, 5);
        move(x, (t) => {
          const p = (t * 0.4 + i / 3) % 1;
          ripple.scale.setScalar(1.6 + p * 3);
          ripple.material.opacity = Math.sin(p * Math.PI) * 0.8;
        });
        moving[moving.length - 1].update(0);
      }
      const heart = piece('heart', cx, cy, z + 0.02, 1.25, 7);
      move(x, (t) => {
        const b = t % 1.3;
        heart.scale.setScalar(1.25 * (1 + 0.1 * Math.exp(-(((b - 0.12) / 0.07) ** 2)) + 0.07 * Math.exp(-(((b - 0.38) / 0.08) ** 2))));
      });
    } else if (name === 'home') {
      steam(...at(mesh, 500, 140, 768, 640), z - 0.02, 0.6, 1, 5);
      lit(...at(mesh, 275, 400, 768, 640), z + 0.02, 1.7, 6, 0.1, 0.8);
      lit(...at(mesh, 493, 400, 768, 640), z + 0.02, 1.7, 6, 0.1, 0.8, 1.9);
      twinkle(...at(mesh, 384, 85, 768, 640), z, 0.6, 7);
    }
  }
  for (const s of stops) {
    const p = props[s.id];
    if (s.x < door) layer('rug', s.x - 0.4, -2.75, -0.8, 8, 4);
    if (p) enliven(p[0], layer(p[0], s.x + 1.1, p[2], -1, p[1], 6), stops.indexOf(s));
  }
  // Chapter two: the two of them walk in, Sense notices the suitcase, and they stop short of it.
  const ahead = stops.findIndex((s) => s.id === 'detects');
  if (ahead > 0 && art.painted('walking')) {
    const { x } = stops[ahead];
    const floor = -2.95;
    const pair = piece('walking', x - 1.75, 0, 0, 3.75, 7);
    pair.position.y = floor + pair.scale.y / 2;
    const under = piece('shade', x - 1.75, floor + 0.12, -0.1, 4, 5);
    const thing = layer('suitcase', x + 2.45, 0, -0.3, 1.75, 6);
    thing.position.y = floor + 0.02 + thing.scale.y / 2;
    const middle = thing.position.y - 0.08;
    const marks = piece('person_marks', thing.position.x, middle, -0.25, 2.35, 8);
    const label = piece('sighting', thing.position.x - 0.15, middle + 1.95, -0.2, 2.35, 8);
    const labelY = label.position.y;
    const nose = [x + 0.12, floor + 1.55];
    const sweeps = [0, 1, 2].map((i) => {
      const s = piece('sweep', nose[0] + 0.3 + i * 0.35, nose[1], 0.05, 0.35 + i * 0.14, 8);
      s.material.opacity = 0.8 - i * 0.2;
      return s;
    });
    const state = { pace: 0 };
    const stroll = living(pair, strolling(state), 64);
    const part = (t, from, long) => ease(Math.min(1, Math.max(0, (t - from) / long)));
    const walkFor = 2.6;
    let s = -1;                        // seconds since they set off
    move(x, (t) => {
      // They set off while the camera is still arriving.
      // Afterwards they stay as they are until the view has moved well away.
      if (here === ahead) s = Math.max(0, t - arrived + 1.2);
      else if (Math.abs(camera.position.x - x) > 10) s = -1;
      const k = Math.min(1, Math.max(0, s / walkFor));
      const gone = 1 - (1 - k) ** 2;
      state.pace = s >= 0 && k < 1 ? Math.min(1, (1 - k) * 2.6) : 0;
      const px = x - 1.75 - 3.4 * (1 - gone);
      pair.position.x = px;
      pair.material.opacity = part(s, 0, 0.5);
      under.material.opacity = pair.material.opacity;
      under.position.x = px;
      stroll(t);
      const seen = part(s, 1.5, 0.9);
      marks.material.opacity = seen;
      marks.scale.setScalar(2.35 * (1.5 - 0.5 * seen + 0.015 * Math.sin(t * 2.2)));
      const told = part(s, 2.2, 0.8);
      label.material.opacity = told;
      label.position.y = labelY - 0.25 * (1 - told) + 0.03 * Math.sin(t * 1.3);
      // Lines of sensing leave the dog's nose and reach the suitcase.
      sweeps.forEach((w, i) => {
        const p = (t * 0.55 + i / 3) % 1;
        const size = 0.3 + p * 0.62;
        w.position.set(px + 1.87 + 0.25 + p * 1.15, nose[1] - p * 0.25, 0.05);
        w.scale.set(size, size * 2, 1);
        w.material.opacity = s < 0.7 ? 0 : Math.sin(p * Math.PI) * 0.95;
      });
    });
  }
  // Leaves close to the camera, between stops, so they frame the paintings.
  stops.slice(0, -2).forEach((stop, i) => {
    const sway = living(layer('plant', stop.x + 7.2, -3.4, 2.4, 2.6, 9), BENDS.plant, 16);
    move(stop.x + 7.2, (t) => sway(t + i));
  });

  // The opening: someone resting in a rocking chair, the dog lying nearby.
  const opening = stops[0].x;
  let rocking = null;
  if (art.painted('grandma')) {
    rocking = layer('grandma', opening - 3.2, 0, 0, 3.5, 7);
    rocking.position.y = -2.85 + rocking.scale.y / 2;
    move(opening, living(rocking, BENDS.grandma, 36));
  }
  // A painted dog breathes, wags and blinks.
  function dogLife(name, mesh, material, open, x) {
    const live = living(mesh, BENDS[name], 40);
    const shut = eyesClosed(name, art(name));
    const closed = shut ? texture(shut) : open;
    return { x, update: (t) => { live(t); material.map = blinking(t, 2) ? closed : open; } };
  }
  let resting = null;
  if (art.painted('dog_rest')) {
    resting = piece('dog_rest', opening + 3.2, -1.95, 0.4, 3.7, 8);
    moving.push(dogLife('dog_rest', resting, resting.material, resting.material.map, opening));
  }

  // Guide dog: its own textures, because the walk cycle moves the texture window.
  const walkImage = art('dog_walk');
  const walkTex = texture(walkImage);
  walkTex.repeat.set(1 / WALK_FRAMES, 1);
  const sitImage = art('dog_sit');
  const sitTex = texture(sitImage);
  // A painted dog with no painted walk fades from stop to stop instead of
  // turning into the placeholder whenever it moves.
  const painted = art.painted('dog_sit');
  const walks = !painted || art.painted('dog_walk');
  const sitHeight = painted ? 3.1 : 3.3;
  const sitWidth = painted ? (sitHeight * sitImage.width) / sitImage.height : 3.3;
  const dogMat = new THREE.MeshBasicMaterial({ map: sitTex, transparent: true, depthWrite: false });
  const dog = new THREE.Mesh(unit, dogMat);
  dog.scale.set(sitWidth, sitHeight, 1);
  dog.renderOrder = 8;
  const sitY = painted ? -1.25 : -1.35;
  dog.position.set(still || !walks ? stops[0].dogX : stops[0].dogX - 8, sitY, 0.4);
  if (!walks && !still) dogMat.opacity = 0;
  if (resting) dog.visible = false;
  scene.add(dog);
  const sitting = painted && !walks ? dogLife('dog_sit', dog, dogMat, sitTex, 0) : null;

  // Slow gold motes.
  const count = 220;
  const pos = new Float32Array(count * 3);
  for (let i = 0; i < count; i += 1) {
    pos[i * 3] = -10 + Math.random() * (last + 20);
    pos[i * 3 + 1] = -3 + Math.random() * 9;
    pos[i * 3 + 2] = -7 + Math.random() * 9;
  }
  const moteGeo = new THREE.BufferGeometry();
  moteGeo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  const moteMat = new THREE.PointsMaterial({ color: 0xc9a24a, size: 0.07, transparent: true, opacity: 0.75, depthWrite: false });
  const motes = new THREE.Points(moteGeo, moteMat);
  motes.renderOrder = 10;
  scene.add(motes);

  // The burst of cards, hidden until asked for.
  const cards = Array.from({ length: 34 }, (_, i) => {
    const m = layer('tag', 0, -30, 6, 1.5 + (i % 3) * 0.35, 11);
    m.visible = false;
    return m;
  });
  let burstStart = -1;
  let burstWay = 1;
  let lean = 0;
  let leanTo = 0;

  let distance = 17;
  let from = stops[0].x;
  let target = stops[0].x;
  let moveStart = 0;
  let moveFor = 0;
  let dogTarget = stops[0].dogX;
  let previous = 0;
  let atOpening = true;
  let frame = 0;
  let alive = true;

  function resize() {
    const w = el.clientWidth || 1;
    const h = el.clientHeight || 1;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    // Stand far enough back that each stop fits: 9.5 units tall, 7.5 wide.
    const t = Math.tan((camera.fov * Math.PI) / 360);
    distance = Math.max(9.5 / (2 * t), 7.5 / (2 * t * camera.aspect));
    // On narrow screens the chair and the resting dog move closer together.
    const half = distance * t * camera.aspect;
    const spread = Math.min(3.7, Math.max(1.75, half - 1.9));
    if (rocking) rocking.position.x = opening - spread;
    if (resting) resting.position.x = opening + spread;
    camera.updateProjectionMatrix();
    if (still) draw(0);
  }

  function draw(now) {
    const dt = Math.min(0.05, previous ? (now - previous) / 1000 : 0.016);
    previous = now;
    const k = moveFor ? Math.min(1, (now - moveStart) / moveFor) : 1;
    lean += (leanTo - lean) * Math.min(1, dt * 7);
    const x = from + (target - from) * ease(k) + lean;
    colourWalls(x);
    camera.position.set(x, 0.3, distance + Math.sin(k * Math.PI) * 2.5);
    camera.lookAt(x, 0, 0);
    if (resting) dog.visible = !(atOpening && k >= 1) && x > opening + 3 && !(still && dogTarget === null);

    if (!still) {
      const t = now / 1000;
      for (const m of moving) if (Math.abs(m.x - x) < 16) m.update(t);
      if (sitting && dog.visible) sitting.update(t);
      // No place for the dog here: it is part of the painting.
      const absent = dogTarget === null;
      const gap = absent ? 0 : dogTarget - dog.position.x;
      const away = Math.abs(gap) > 0.04;
      if (!walks) {
        // Fade out, move, fade back in.
        dogMat.opacity = Math.max(0, Math.min(1, dogMat.opacity + (away || absent ? -dt : dt) * 2.2));
        if (away && dogMat.opacity === 0) dog.position.x = dogTarget;
      } else {
        if (away) {
          const speed = Math.max(2.2, Math.min(6.5, Math.abs(gap) * 1.4));
          dog.position.x += Math.sign(gap) * Math.min(Math.abs(gap), speed * dt);
          walkTex.offset.x = (Math.floor((now / 95) % WALK_FRAMES)) / WALK_FRAMES;
        }
        const want = away ? walkTex : sitTex;
        if (dogMat.map !== want) { dogMat.map = want; dogMat.needsUpdate = true; }
        dog.scale.set(away ? 3.3 * Math.sign(gap) : sitWidth, away ? 3.3 : sitHeight, 1);
        dog.position.y = away ? -1.35 : sitY;
      }
      for (const c of clouds) c.position.x += dt * 0.12;
      motes.position.y = Math.sin(now / 2600) * 0.25;
      motes.position.x = Math.sin(now / 4100) * 0.35;
      moteMat.opacity = 0.55 + Math.sin(now / 900) * 0.2;
      if (burstStart >= 0) {
        const b = (now - burstStart) / 1700;
        cards.forEach((c, i) => {
          const side = i % 2 ? 1 : -1;
          const lag = Math.min(1, Math.max(0, b * 1.35 - (i % 7) * 0.05));
          const up = burstWay > 0 ? lag : 1 - lag;
          c.visible = lag > 0 && lag < 1;
          c.position.set(x + side * (7 - lag * 14) + Math.sin(i * 7.1) * 2.5,
            -7 + up * 14 + Math.cos(i * 3.7) * 2.5, 3 + (i % 5) * 1.1);
          c.rotation.set(lag * 3 + i, Math.sin(lag * 5 + i) * 0.9, side * (lag * 2.4 + i * 0.3));
        });
        if (b >= 1.2) { burstStart = -1; cards.forEach((c) => { c.visible = false; }); }
      }
    }
    renderer.render(scene, camera);
  }

  // A computer that can't keep up gets a slightly softer picture instead of a jerky one.
  let slow = 0;
  let shownAt = 0;
  function keepSmooth(now) {
    const took = now - shownAt;
    shownAt = now;
    if (took > 200) return;                        // the first picture, or the tab was hidden
    slow = Math.max(0, slow + (took > 24 ? 1 : -0.5));
    if (slow < 20 || sharpness <= 1) return;
    slow = 0;
    sharpness = Math.max(1, sharpness * 0.75);
    renderer.setPixelRatio(sharpness);
    resize();
  }

  function loop(now) {
    if (!alive) return;
    keepSmooth(now);
    draw(now);
    frame = requestAnimationFrame(loop);
  }

  const observer = new ResizeObserver(resize);
  observer.observe(el);
  resize();
  if (!still) frame = requestAnimationFrame(loop);

  return {
    // Paw-print papers sweep over the picture: upwards going on, downwards going back.
    papers(way = 1) {
      if (still) return;
      burstWay = way;
      burstStart = performance.now();
    },
    // Scrolling tips the view a little before it lets go; `amount` is -1 to 1.
    lean(amount) { leanTo = still ? 0 : amount * 1.6; },
    // Travel to a stop; resolves when the camera has arrived.
    go(index) {
      const s = stops[index];
      atOpening = index === 0;
      if (still) {
        from = s.x; target = s.x; moveFor = 0;
        dogTarget = s.dogX;
        if (s.dogX !== null) dog.position.x = s.dogX;
        draw(0);
        return Promise.resolve();
      }
      from = camera.position.x - lean;
      leanTo = 0;
      target = s.x;
      dogTarget = s.dogX;
      moveStart = performance.now();
      moveFor = 2400;
      here = index;
      arrived = (moveStart + moveFor * 0.8) / 1000;
      return new Promise((resolve) => setTimeout(resolve, moveFor * 0.72));
    },
    dispose() {
      alive = false;
      cancelAnimationFrame(frame);
      observer.disconnect();
      textures.forEach((t) => t.dispose());
      cache.forEach((m) => m.dispose());
      scene.traverse((o) => { if (o.geometry) o.geometry.dispose(); if (o.material) o.material.dispose(); });
      renderer.dispose();
      renderer.forceContextLoss();
      renderer.domElement.remove();
    },
  };
}
