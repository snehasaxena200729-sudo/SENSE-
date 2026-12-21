// The home in 3D (three.js, bundled in /static/vendor so it works without the internet).
// Built from the same shapes as the 2D editor: rooms are floors with walls, doors are
// gaps in the walls, places are boxes. Sketch "up" (towards the TV cabinet) points away
// from the camera; the main gate is at the front. Drawn only when something changes.
import * as THREE from '../../vendor/three/three.module.min.js';
import { OrbitControls } from '../../vendor/three/OrbitControls.js';

export const ROOM_COLOURS = ['#3fa7a0', '#f5b94a', '#8b7cf6', '#22d3ee', '#34d399', '#f472b6', '#a3e635', '#fb923c'];
const WALL = 0x9aa4b2;
const WALL_T = 0.1;          // metres
const DOOR_H = 2.1;

function itemColour(name) {
  const n = name.toLowerCase();
  if (/bed/.test(n)) return 0x7c8cf8;
  if (/sofa/.test(n)) return 0x5eb6ad;
  if (/cupboard|almirah|wardrobe/.test(n)) return 0xb08968;
  if (/washroom|bathroom|toilet/.test(n)) return 0x8fb8de;
  if (/fridge/.test(n)) return 0xdde3ea;
  if (/stove/.test(n)) return 0x444b57;
  if (/slab|counter|sink/.test(n)) return 0xc9ced6;
  if (/mandir|temple/.test(n)) return 0xf5b94a;
  if (/pillar|column/.test(n)) return 0xb7bcc6;
  if (/tv/.test(n)) return 0x2b3040;
  return 0xa07c5b;              // tables and the rest: wood
}

function label(text, { size = 64, colour = '#e6e8ec', bg = 'rgba(11,17,32,0.78)' } = {}) {
  const c = document.createElement('canvas');
  const ctx = c.getContext('2d');
  const font = `600 ${size}px Inter, -apple-system, Segoe UI, Roboto, Arial, sans-serif`;
  ctx.font = font;
  const w = Math.ceil(ctx.measureText(text).width) + size * 0.8;
  const hgt = Math.ceil(size * 1.5);
  c.width = w; c.height = hgt;
  ctx.font = font;
  ctx.fillStyle = bg;
  const r = hgt / 2;
  ctx.beginPath();
  ctx.roundRect(0, 0, w, hgt, r);
  ctx.fill();
  ctx.fillStyle = colour;
  ctx.textBaseline = 'middle';
  ctx.textAlign = 'center';
  ctx.fillText(text, w / 2, hgt / 2 + 2);
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 4;
  const sp = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, depthTest: false, transparent: true }));
  sp.renderOrder = 10;
  const scale = size / 64;
  sp.scale.set((w / hgt) * 0.42 * scale, 0.42 * scale, 1);
  return sp;
}

export function createViewer(container, { onPick, onDrag, onFloor } = {}) {
  const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  container.append(renderer.domElement);
  renderer.domElement.setAttribute('aria-label', '3D map of the home. Drag to turn it, scroll or pinch to zoom.');
  renderer.domElement.setAttribute('role', 'img');

  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x0b1120);
  const camera = new THREE.PerspectiveCamera(45, 1, 0.1, 500);
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.maxPolarAngle = Math.PI * 0.47;
  controls.minDistance = 2;
  controls.maxDistance = 80;

  scene.add(new THREE.HemisphereLight(0xdfe8ff, 0x1a2030, 1.6));
  const sun = new THREE.DirectionalLight(0xffffff, 1.6);
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  scene.add(sun, sun.target);

  let home = new THREE.Group();
  scene.add(home);
  // live things drawn over the home (route, where the user is, objects, hazards):
  // redrawn on their own, without rebuilding the walls
  let overlay = new THREE.Group();
  scene.add(overlay);
  let overlayPicks = [];
  let pickables = [];
  let framed = false;
  let showLabels = true;
  let labels = [];
  let editMode = '';            // '' | 'items' | 'walls' | 'rooms'
  let wallPicks = [];
  let doorPicks = [];
  let step = 0.7;

  function render() { renderer.render(scene, camera); }
  controls.addEventListener('change', render);

  function resize() {
    const w = container.clientWidth || 600;
    const hgt = container.clientHeight || 420;
    renderer.setSize(w, hgt, false);
    renderer.domElement.style.width = '100%';
    renderer.domElement.style.height = '100%';
    camera.aspect = w / hgt;
    camera.updateProjectionMatrix();
    render();
  }
  const ro = new ResizeObserver(resize);
  ro.observe(container);

  function disposeGroup(g) {
    g.traverse((o) => {
      if (o.geometry) o.geometry.dispose();
      if (o.material) {
        if (o.material.map) o.material.map.dispose();
        o.material.dispose();
      }
    });
  }

  // ---------------------------------------------------------------- build
  function update(data, layout, doors, currentKey, shared = [], paths = []) {
    disposeGroup(home);
    scene.remove(home);
    home = new THREE.Group();
    scene.add(home);
    pickables = [];
    wallPicks = [];
    doorPicks = [];
    labels = [];
    const s = layout.step_m;
    step = s;
    const H = layout.wall_height_m;
    const X = (x) => x * s;
    const Z = (y) => -y * s;
    const wallMat = new THREE.MeshStandardMaterial({ color: WALL, roughness: 0.85, transparent: true, opacity: 0.8, depthWrite: false });
    const keys = data.rooms.map((r) => r.key);

    let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
    data.rooms.forEach((meta, i) => {
      const r = layout.rooms[meta.key];
      if (!r) return;
      minX = Math.min(minX, r.x); maxX = Math.max(maxX, r.x + r.w);
      minY = Math.min(minY, r.y); maxY = Math.max(maxY, r.y + r.h);
      const here = meta.key === currentKey;
      const colour = new THREE.Color(ROOM_COLOURS[i % ROOM_COLOURS.length]);
      const floorMat = new THREE.MeshStandardMaterial({
        color: colour.clone().multiplyScalar(here ? 0.75 : 0.42), roughness: 0.95,
        emissive: here ? colour.clone().multiplyScalar(0.25) : new THREE.Color(0),
      });
      const floor = new THREE.Mesh(new THREE.BoxGeometry(X(r.w), 0.04, r.h * s), floorMat);
      floor.position.set(X(r.x + r.w / 2), -0.02, Z(r.y + r.h / 2));
      floor.receiveShadow = true;
      floor.userData = { kind: 'room', key: meta.key, name: meta.name };
      home.add(floor);
      pickables.push(floor);

      // four walls, set just inside the room so two rooms side by side make one thick wall
      const edges = [
        { edge: 's', axis: 'x', fixed: r.y, from: r.x, to: r.x + r.w, inward: 1 },          // bottom wall, along x
        { edge: 'n', axis: 'x', fixed: r.y + r.h, from: r.x, to: r.x + r.w, inward: -1 },   // top wall
        { edge: 'w', axis: 'y', fixed: r.x, from: r.y, to: r.y + r.h, inward: 1 },          // left wall, along y
        { edge: 'e', axis: 'y', fixed: r.x + r.w, from: r.y, to: r.y + r.h, inward: -1 },   // right wall
      ];
      for (const e of edges) {
        const gaps = doors.filter((d) => d.wall === e.axis && Math.abs((e.axis === 'x' ? d.y : d.x) - e.fixed) < 0.3)
          .map((d) => { const c = e.axis === 'x' ? d.x : d.y; return [c - d.width / 2, c + d.width / 2]; })
          .filter(([a, b]) => b > e.from && a < e.to)
          .sort((a, b) => a[0] - b[0]);
        let at = e.from;
        const pieces = [];
        for (const [a, b] of gaps) {
          if (a > at) pieces.push([at, a, 0, H]);
          pieces.push([Math.max(a, e.from), Math.min(b, e.to), DOOR_H, H]);   // above the door
          at = Math.max(at, b);
        }
        if (at < e.to) pieces.push([at, e.to, 0, H]);
        // a wall shared with the next room is drawn once, on the line between them
        const spans = shared.filter((j) => j.axis === e.axis && Math.abs(j.fixed - e.fixed) < 0.05
          && (j.a === meta.key || j.b === meta.key)).map((j) => ({ from: j.from, to: j.to, primary: j.a === meta.key }));
        const parts = [];
        for (const pc of pieces) {
          let rest = [[pc[0], pc[1]]];
          for (const sp of spans) {
            const next = [];
            for (const [a, b] of rest) {
              const lo = Math.max(a, sp.from), hi = Math.min(b, sp.to);
              if (hi - lo <= 1e-6) { next.push([a, b]); continue; }
              if (a < lo) next.push([a, lo]);
              if (sp.primary) parts.push([lo, hi, pc[2], pc[3], 0]);
              if (hi < b) next.push([hi, b]);
            }
            rest = next;
          }
          for (const [a, b] of rest) parts.push([a, b, pc[2], pc[3], (WALL_T / 2) * e.inward]);
        }
        for (const [a, b, z0, z1, off] of parts) {
          const len = (b - a) * s;
          if (len < 0.01) continue;
          const geo = e.axis === 'x' ? new THREE.BoxGeometry(len, z1 - z0, WALL_T) : new THREE.BoxGeometry(WALL_T, z1 - z0, len);
          const m = new THREE.Mesh(geo, wallMat);
          if (e.axis === 'x') m.position.set(X((a + b) / 2), (z0 + z1) / 2, Z(e.fixed) - off);
          else m.position.set(X(e.fixed) + off, (z0 + z1) / 2, Z((a + b) / 2));
          m.castShadow = true;
          m.receiveShadow = true;
          m.userData = { kind: 'wall', key: meta.key, edge: e.edge, name: meta.name };
          home.add(m);
          wallPicks.push(m);
        }
      }
      const rl = label(meta.name.replace(/^\w/, (c) => c.toUpperCase()), { size: 80, colour: ROOM_COLOURS[i % ROOM_COLOURS.length] });
      rl.position.set(X(r.x + r.w / 2), H + 0.6, Z(r.y + r.h / 2));
      home.add(rl);
    });

    // every door gets a see-through handle, shown while moving doors
    const handleMat = new THREE.MeshBasicMaterial({ color: 0xf5b94a, transparent: true, opacity: 0.6, depthTest: false, depthWrite: false });
    for (const d of doors) {
      const geo = d.wall === 'x' ? new THREE.BoxGeometry(d.width * s, DOOR_H, 0.4) : new THREE.BoxGeometry(0.4, DOOR_H, d.width * s);
      const m = new THREE.Mesh(geo, handleMat);
      m.position.set(X(d.x), DOOR_H / 2, Z(d.y));
      m.visible = editMode === 'doors';
      m.userData = { kind: 'door', key: d.name, name: d.name };
      home.add(m);
      doorPicks.push(m);
    }

    // outside doors (main gate, balcony): a coloured threshold and a name
    for (const d of doors.filter((x) => x.outside)) {
      const mat = new THREE.MeshStandardMaterial({ color: 0x22d3ee, emissive: 0x0b4a55 });
      const geo = d.wall === 'x' ? new THREE.BoxGeometry(d.width * s, 0.03, 0.3) : new THREE.BoxGeometry(0.3, 0.03, d.width * s);
      const m = new THREE.Mesh(geo, mat);
      m.position.set(X(d.x), 0.02, Z(d.y));
      home.add(m);
      const l = label(d.name.replace(/^\w/, (c) => c.toUpperCase()), { size: 48, colour: '#22d3ee' });
      l.position.set(X(d.x), DOOR_H + 0.2, Z(d.y));
      home.add(l);
      labels.push(l);
    }

    for (const meta of data.items) {
      const it = layout.items[meta.key];
      if (!it) continue;
      const tall = it.h_m;
      const isWash = /washroom|bathroom|toilet/i.test(meta.name);
      const mat = new THREE.MeshStandardMaterial({ color: itemColour(meta.name), roughness: 0.7,
        transparent: isWash, opacity: isWash ? 0.55 : 1 });
      const g = new THREE.Group();
      g.position.set(X(it.x), 0, Z(it.y));
      const box = new THREE.Mesh(new THREE.BoxGeometry(it.w * s, tall, it.d * s), mat);
      let base = 0;
      if (/stove/i.test(meta.name)) base = 0.9 - 0.85;         // a stove stands on the slab
      box.position.set(0, base + tall / 2, 0);
      box.castShadow = true;
      box.receiveShadow = true;
      box.userData = { kind: 'item', key: meta.key, name: meta.name, room: meta.room, group: g };
      g.add(box);
      pickables.push(box);
      const l = label(meta.name.replace(/^\w/, (c) => c.toUpperCase()), { size: 56 });
      l.position.set(0, base + tall + 0.3, 0);
      l.visible = showLabels;
      g.add(l);
      labels.push(l);
      home.add(g);
    }

    // walking paths on the floor, with their steps
    const pathMat = new THREE.MeshBasicMaterial({ color: 0x22d3ee, transparent: true, opacity: 0.75 });
    const drawnMat = new THREE.MeshBasicMaterial({ color: 0xf5b94a, transparent: true, opacity: 0.9 });
    for (const p of paths) {
      const ax = X(p.x1), az = Z(p.y1), bx = X(p.x2), bz = Z(p.y2);
      const len = Math.hypot(bx - ax, bz - az);
      if (len < 0.01) continue;
      const strip = new THREE.Mesh(new THREE.BoxGeometry(0.08, 0.02, len), p.drawn ? drawnMat : pathMat);
      strip.position.set((ax + bx) / 2, 0.03, (az + bz) / 2);
      strip.rotation.y = Math.atan2(bx - ax, bz - az);
      home.add(strip);
      for (const [x, z] of [[ax, az], [bx, bz]]) {
        const dot = new THREE.Mesh(new THREE.CylinderGeometry(0.1, 0.1, 0.03, 16), p.drawn ? drawnMat : pathMat);
        dot.position.set(x, 0.035, z);
        home.add(dot);
      }
      const l = label(String(p.steps), { size: 44, colour: p.drawn ? '#04121a' : '#e6e8ec', bg: p.drawn ? 'rgba(245,185,74,0.95)' : 'rgba(11,17,32,0.85)' });
      l.position.set((ax + bx) / 2, 0.35, (az + bz) / 2);
      home.add(l);
    }

    // where SENSE last placed the user
    const cur = data.rooms.find((r) => r.key === currentKey);
    if (cur && layout.rooms[cur.key]) {
      const [sx, sy] = cur.stand;
      const g = new THREE.Group();
      const body = new THREE.Mesh(new THREE.CylinderGeometry(0.18, 0.22, 1.2, 24),
        new THREE.MeshStandardMaterial({ color: 0x22d3ee, emissive: 0x0e6b7a }));
      body.position.y = 0.6;
      const head = new THREE.Mesh(new THREE.SphereGeometry(0.17, 24, 16),
        new THREE.MeshStandardMaterial({ color: 0x22d3ee, emissive: 0x0e6b7a }));
      head.position.y = 1.4;
      const ring = new THREE.Mesh(new THREE.RingGeometry(0.4, 0.55, 40),
        new THREE.MeshBasicMaterial({ color: 0x22d3ee, side: THREE.DoubleSide, transparent: true, opacity: 0.6 }));
      ring.rotation.x = -Math.PI / 2;
      ring.position.y = 0.03;
      g.add(body, head, ring);
      g.position.set(X(sx), 0, Z(sy));
      home.add(g);
      const l = label('Here, as SENSE last knew', { size: 60, colour: '#04121a', bg: 'rgba(34,211,238,0.95)' });
      l.position.set(X(sx), 2.0, Z(sy));
      home.add(l);
    }

    // ground and light around the whole home
    const cx = X((minX + maxX) / 2), cz = Z((minY + maxY) / 2);
    const span = Math.max((maxX - minX), (maxY - minY)) * s;
    const ground = new THREE.Mesh(new THREE.PlaneGeometry(span * 10, span * 10),
      new THREE.MeshStandardMaterial({ color: 0x111827, roughness: 1 }));
    ground.rotation.x = -Math.PI / 2;
    ground.position.set(cx, -0.05, cz);
    ground.receiveShadow = true;
    home.add(ground);
    sun.position.set(cx - span * 0.4, span * 1.2, cz + span * 0.6);
    sun.target.position.set(cx, 0, cz);
    const sc = sun.shadow.camera;
    sc.left = sc.bottom = -span; sc.right = sc.top = span; sc.near = 0.5; sc.far = span * 4;
    sc.updateProjectionMatrix();

    if (!framed) {
      const k = Math.max(1, 1.1 / (camera.aspect || 1));     // narrow screens: step back so it all fits
      camera.position.set(cx + span * 0.15 * k, span * 0.95 * k, cz + span * 0.85 * k);
      controls.target.set(cx, 0, cz);
      framed = true;
    }
    controls.update();
    render();
    return keys;
  }

  function setLabels(on) {
    showLabels = on;
    for (const l of labels) l.visible = on;
    render();
  }

  function resetView() { framed = false; }

  // tap / click a room or a thing; with "Move things" on, drag a thing across the floor
  const ray = new THREE.Raycaster();
  const floorPlane = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0);
  let down = null;
  let drag = null;
  const el = renderer.domElement;
  function pointer(e) {
    const rect = el.getBoundingClientRect();
    ray.setFromCamera(new THREE.Vector2(((e.clientX - rect.left) / rect.width) * 2 - 1,
      -((e.clientY - rect.top) / rect.height) * 2 + 1), camera);
  }
  function floorPoint() {
    const p = new THREE.Vector3();
    return ray.ray.intersectPlane(floorPlane, p) ? p : null;
  }
  const WANT = { items: 'item', rooms: 'room', walls: 'wall', doors: 'door', hazards: 'hazard' };
  function hitFor(mode) {
    const want = WANT[mode];
    const list = mode === 'walls' ? wallPicks : mode === 'doors' ? doorPicks : mode === 'hazards' ? overlayPicks : pickables;
    return ray.intersectObjects(list, false).find((h) => h.object.userData.kind === want) || null;
  }
  el.addEventListener('pointerdown', (e) => {
    down = [e.clientX, e.clientY];
    if (!editMode || e.button !== 0) return;
    pointer(e);
    const hit = hitFor(editMode);
    if (!hit) return;
    const start = floorPoint();
    if (!start) return;
    drag = { data: hit.object.userData, start, moved: false, last: [0, 0] };
    controls.enabled = false;
    el.setPointerCapture(e.pointerId);
    el.style.cursor = 'grabbing';
    if (onDrag) onDrag({ ...drag.data, dx: 0, dy: 0, phase: 'start' });
  });
  el.addEventListener('pointermove', (e) => {
    pointer(e);
    if (!drag) {
      if (editMode) el.style.cursor = hitFor(editMode) ? (editMode === 'walls' ? 'col-resize' : 'move') : '';
      return;
    }
    const p = floorPoint();
    if (!p) return;
    const dx = (p.x - drag.start.x) / step, dy = -(p.z - drag.start.z) / step;   // in steps, sketch axes
    if (Math.abs(dx - drag.last[0]) < 0.1 && Math.abs(dy - drag.last[1]) < 0.1) return;
    drag.last = [dx, dy];
    drag.moved = true;
    if (onDrag) onDrag({ ...drag.data, dx, dy, phase: 'move' });
  });
  el.addEventListener('pointerup', (e) => {
    if (drag) {
      const d = drag;
      drag = null;
      controls.enabled = true;
      el.style.cursor = '';
      if (onDrag) onDrag({ ...d.data, dx: d.last[0], dy: d.last[1], phase: d.moved ? 'end' : 'cancel' });
      if (d.moved) return;
    }
    if (!down || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 5) return;
    pointer(e);
    const hit = ray.intersectObjects([...overlayPicks, ...pickables], false)[0];
    if (editMode === 'hazards' && onFloor && !(hit && hit.object.userData.kind === 'hazard')) {
      const p = floorPoint();
      if (p) onFloor({ x: p.x / step, y: -p.z / step });
      return;
    }
    if (hit && onPick) onPick(hit.object.userData);
  });

  function setEditMode(m) {
    editMode = m || '';
    el.style.cursor = '';
    for (const d of doorPicks) d.visible = editMode === 'doors';
    render();
  }

  // ov: { route: {points: [{x, y}], done}, person: {x, y, label}, objects: [{x, y, label, key}],
  //       hazards: [{x, y, label, key}], test: {points} }  (sketch steps)
  function setOverlay(ov = {}) {
    scene.remove(overlay);
    disposeGroup(overlay);
    overlay = new THREE.Group();
    scene.add(overlay);
    overlayPicks = [];
    const s = step;
    const X = (x) => x * s, Z = (y) => -y * s;
    const line = (pts, colour, width, y, opacity = 0.95) => {
      const mat = new THREE.MeshBasicMaterial({ color: colour, transparent: true, opacity, depthTest: false });
      for (let i = 1; i < pts.length; i++) {
        const ax = X(pts[i - 1].x), az = Z(pts[i - 1].y), bx = X(pts[i].x), bz = Z(pts[i].y);
        const len = Math.hypot(bx - ax, bz - az);
        if (len < 0.01) continue;
        const strip = new THREE.Mesh(new THREE.BoxGeometry(width, 0.03, len), mat);
        strip.position.set((ax + bx) / 2, y, (az + bz) / 2);
        strip.rotation.y = Math.atan2(bx - ax, bz - az);
        strip.renderOrder = 5;
        overlay.add(strip);
        const dot = new THREE.Mesh(new THREE.CylinderGeometry(width * 1.1, width * 1.1, 0.03, 16), mat);
        dot.position.set(bx, y, bz);
        dot.renderOrder = 5;
        overlay.add(dot);
      }
    };
    if (ov.test && ov.test.points && ov.test.points.length > 1) {
      line(ov.test.points, 0xf472b6, 0.16, 0.06);
      const end = ov.test.points[ov.test.points.length - 1];
      const l = label('Test route ends here', { size: 48, colour: '#1a0612', bg: 'rgba(244,114,182,0.95)' });
      l.position.set(X(end.x), 1.2, Z(end.y));
      overlay.add(l);
    }
    if (ov.route && ov.route.points && ov.route.points.length > 1) {
      const done = Math.max(0, Math.min(ov.route.done || 0, ov.route.points.length - 1));
      if (done > 0) line(ov.route.points.slice(0, done + 1), 0x64748b, 0.14, 0.07, 0.8);
      line(ov.route.points.slice(done), 0x34d399, 0.16, 0.08);
    }
    if (ov.person) {
      const g = new THREE.Group();
      const mat = new THREE.MeshStandardMaterial({ color: 0x22d3ee, emissive: 0x0e6b7a });
      const body = new THREE.Mesh(new THREE.CylinderGeometry(0.18, 0.22, 1.2, 24), mat);
      body.position.y = 0.6;
      const head = new THREE.Mesh(new THREE.SphereGeometry(0.17, 24, 16), mat);
      head.position.y = 1.4;
      const ring = new THREE.Mesh(new THREE.RingGeometry(0.4, 0.55, 40),
        new THREE.MeshBasicMaterial({ color: 0x22d3ee, side: THREE.DoubleSide, transparent: true, opacity: 0.6 }));
      ring.rotation.x = -Math.PI / 2;
      ring.position.y = 0.03;
      g.add(body, head, ring);
      g.position.set(X(ov.person.x), 0, Z(ov.person.y));
      overlay.add(g);
      const l = label(ov.person.label || 'Here', { size: 60, colour: '#04121a', bg: 'rgba(34,211,238,0.95)' });
      l.position.set(X(ov.person.x), 2.0, Z(ov.person.y));
      overlay.add(l);
    }
    for (const o of ov.objects || []) {
      const m = new THREE.Mesh(new THREE.SphereGeometry(0.13, 20, 14),
        new THREE.MeshStandardMaterial({ color: 0xf472b6, emissive: 0x5b1236 }));
      m.position.set(X(o.x), 0.95, Z(o.y));
      m.userData = { kind: 'object', key: o.key, name: o.label };
      overlay.add(m);
      overlayPicks.push(m);
      const l = label(o.label, { size: 50, colour: '#1a0612', bg: 'rgba(244,114,182,0.92)' });
      l.position.set(X(o.x), 1.3, Z(o.y));
      overlay.add(l);
    }
    for (const hz of ov.hazards || []) {
      const g = new THREE.Group();
      const cone = new THREE.Mesh(new THREE.ConeGeometry(0.22, 0.55, 3),
        new THREE.MeshStandardMaterial({ color: 0xf5b94a, emissive: 0x5a3a05 }));
      cone.position.y = 0.28;
      cone.userData = { kind: 'hazard', key: hz.key, name: hz.label };
      const pad = new THREE.Mesh(new THREE.CylinderGeometry(0.45, 0.45, 0.02, 24),
        new THREE.MeshBasicMaterial({ color: 0xf5b94a, transparent: true, opacity: 0.35 }));
      pad.position.y = 0.02;
      pad.userData = cone.userData;
      g.add(cone, pad);
      g.position.set(X(hz.x), 0, Z(hz.y));
      overlay.add(g);
      overlayPicks.push(cone, pad);
      const l = label(hz.label, { size: 44, colour: '#241703', bg: 'rgba(245,185,74,0.95)' });
      l.position.set(X(hz.x), 0.9, Z(hz.y));
      overlay.add(l);
    }
    render();
  }

  function dispose() {
    ro.disconnect();
    controls.dispose();
    disposeGroup(overlay);
    disposeGroup(home);
    renderer.dispose();
    renderer.domElement.remove();
  }

  resize();
  return { update, setOverlay, setLabels, setEditMode, resetView, render, dispose, canvas: renderer.domElement };
}
