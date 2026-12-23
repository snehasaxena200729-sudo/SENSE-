// The painted world: flat layers at different depths in a 3D scene, a camera
// that travels between stops, the guide dog, drifting light and a burst of cards.
import * as THREE from '../../vendor/three/three.module.min.js';
import { WALK_FRAMES } from './art.js';

const ease = (t) => (t < 0.5 ? 4 * t * t * t : 1 - ((-2 * t + 2) ** 3) / 2);

export function createStage(el, art, stops, { still = false } = {}) {
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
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
    layer('ground', x + 8, -6.8, -3.8, 18.4, 4);
    layer('ground', x, -9.8, -3.7, 18.4, 4);
  }
  [door + 2.2, last + 6.9, last + 10].forEach((x, i) => layer('tree', x, -0.7, -3 - i, 2.6, 5, 3 + i));

  // Inside: wallpaper, boards, then windows and furniture between the stops.
  // Planes are narrowed to stop at the door.
  const indoors = (name, x, y, z, width, order) => {
    if (x - width / 2 >= door) return;
    const mesh = layer(name, x, y, z, width, order);
    const over = x + width / 2 - door;
    if (over > 0) { mesh.scale.x = width - over; mesh.position.x = x - over / 2; }
  };
  for (let x = -20; x < door; x += 8) indoors('wallpaper', x + 4, 5, -6, 8, 1);
  for (let x = -24; x < door; x += 24) indoors('floor', x + 12, -8, -4, 24, 2);
  const decor = [
    ['window', -6.8, 0.9, -5, 4.6], ['frames', 7, 1.4, -5, 4.2], ['window', 21, 0.9, -5, 4.6],
    ['bookshelf', 35, -0.2, -4, 3.4], ['window', 49, 0.9, -5, 4.6], ['window', 63, 0.9, -5, 4.6],
    ['lamp', -5.6, -0.7, -3, 2.2], ['plant', 6.4, -1.4, -3, 2.6], ['lamp', 20, -0.7, -3, 2.2],
    ['plant', 34, -1.4, -2.6, 2.4], ['lamp', 48, -0.7, -3, 2.2],
    ['plant', 73, -1.4, -3.9, 2.4],
  ];
  decor.forEach(([name, x, y, z, w]) => indoors(name, x, y, z, w, 3));
  layer('wall_end', door, 0, -3.9, 2.8, 5);

  const props = { remembers: ['keys', 4.2, -0.9], notices: ['chair', 4.2, -0.6], knows: ['person', 3.8, -0.3],
    guides: ['doorway', 4.5, -0.55], help: ['phone', 4.4, -0.5], home: ['home', 6.4, -0.3] };
  for (const s of stops) {
    const p = props[s.id];
    if (s.x < door) layer('rug', s.x - 0.4, -2.75, -0.8, 8, 4);
    if (p) layer(p[0], s.x + 1.1, p[2], -1, p[1], 6);
  }
  // Leaves close to the camera, between stops, so they frame the paintings.
  stops.slice(0, -2).forEach((stop) => layer('plant', stop.x + 7.2, -3.4, 2.4, 2.6, 9));

  // The opening: someone resting in a rocking chair, the dog lying nearby.
  // The chair turns about the foot of its rockers.
  const opening = stops[0].x;
  const rocker = new THREE.Group();
  let resting = null;
  if (art.painted('grandma')) {
    const chair = layer('grandma', 0, 0, 0, 3.5, 7);
    chair.position.set(0, chair.scale.y / 2, 0);
    rocker.add(chair);
    rocker.position.set(opening - 3.2, -2.85, 0);
    scene.add(rocker);
  }
  if (art.painted('dog_rest')) resting = layer('dog_rest', opening + 3.2, -1.95, 0.4, 3.7, 8);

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
  const cards = Array.from({ length: 26 }, () => {
    const m = layer('tag', 0, -30, 6, 1.5, 11);
    m.visible = false;
    return m;
  });
  let burstStart = -1;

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
    rocker.position.x = opening - spread;
    if (resting) resting.position.x = opening + spread;
    camera.updateProjectionMatrix();
    if (still) draw(0);
  }

  function draw(now) {
    const dt = Math.min(0.05, previous ? (now - previous) / 1000 : 0.016);
    previous = now;
    const k = moveFor ? Math.min(1, (now - moveStart) / moveFor) : 1;
    const x = from + (target - from) * ease(k);
    camera.position.set(x, 0.3, distance + Math.sin(k * Math.PI) * 2.5);
    camera.lookAt(x, 0, 0);
    if (resting) dog.visible = !(atOpening && k >= 1) && x > opening + 3;

    if (!still) {
      rocker.rotation.z = Math.sin(now / 1100) * 0.022;
      const gap = dogTarget - dog.position.x;
      const away = Math.abs(gap) > 0.04;
      if (!walks) {
        // Fade out, move, fade back in.
        dogMat.opacity = Math.max(0, Math.min(1, dogMat.opacity + (away ? -dt : dt) * 2.2));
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
        const t = (now - burstStart) / 1600;
        cards.forEach((c, i) => {
          const side = i % 2 ? 1 : -1;
          const lag = Math.min(1, Math.max(0, t * 1.35 - (i % 7) * 0.05));
          c.visible = lag > 0 && lag < 1;
          c.position.set(x + side * (7 - lag * 14) + Math.sin(i * 7.1) * 2.5,
            -7 + lag * 14 + Math.cos(i * 3.7) * 2.5, 3 + (i % 5) * 1.1);
          c.rotation.set(lag * 3 + i, Math.sin(lag * 5 + i) * 0.9, side * (lag * 2.4 + i * 0.3));
        });
        if (t >= 1.2) { burstStart = -1; cards.forEach((c) => { c.visible = false; }); }
      }
    }
    renderer.render(scene, camera);
  }

  function loop(now) {
    if (!alive) return;
    draw(now);
    frame = requestAnimationFrame(loop);
  }

  const observer = new ResizeObserver(resize);
  observer.observe(el);
  resize();
  if (!still) frame = requestAnimationFrame(loop);

  return {
    // Travel to a stop; resolves when the camera has arrived.
    go(index, { burst = false } = {}) {
      const s = stops[index];
      atOpening = index === 0;
      if (still) {
        from = s.x; target = s.x; moveFor = 0;
        dog.position.x = s.dogX;
        if (resting) dog.visible = !atOpening;
        draw(0);
        return Promise.resolve();
      }
      from = camera.position.x;
      target = s.x;
      dogTarget = s.dogX;
      moveStart = performance.now();
      moveFor = 2600;
      if (burst) burstStart = moveStart;
      return new Promise((resolve) => setTimeout(resolve, moveFor * 0.72));
    },
    dispose() {
      alive = false;
      cancelAnimationFrame(frame);
      observer.disconnect();
      textures.forEach((t) => t.dispose());
      cache.forEach((m) => m.dispose());
      dogMat.dispose(); moteMat.dispose(); moteGeo.dispose(); unit.dispose();
      renderer.dispose();
      renderer.forceContextLoss();
      renderer.domElement.remove();
    },
  };
}
