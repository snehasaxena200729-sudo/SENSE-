// Small movements that make the paintings feel alive. A painting is laid on a
// fine grid and parts of it are bent a little each frame, so a tail can wag or
// a curtain sway without cutting the picture up. In every bend, (u, h) is the
// place in the picture: u from the left, h up from the bottom, both 0 to 1.
import * as THREE from '../../vendor/three/three.module.min.js';

const step = (a, b, x) => {
  const t = Math.min(1, Math.max(0, (x - a) / (b - a)));
  return t * t * (3 - 2 * t);
};

// Returns update(seconds). `bend(u, h, t, turn, push)` moves the point with
// turn(pivotU, pivotH, angle) and push(du, dh).
export function living(mesh, bend, segments = 28) {
  const geo = new THREE.PlaneGeometry(1, 1, segments, segments);
  const rest = geo.attributes.position.array.slice();
  const pos = geo.attributes.position;
  const aspect = mesh.scale.x / mesh.scale.y;
  mesh.geometry = geo;
  let x = 0;
  let y = 0;
  const turn = (pu, ph, a) => {
    const dx = x - pu * aspect;
    const dy = y - ph;
    const c = Math.cos(a);
    const s = Math.sin(a);
    x = pu * aspect + dx * c - dy * s;
    y = ph + dx * s + dy * c;
  };
  const push = (du, dh) => { x += du * aspect; y += dh; };
  return (t) => {
    for (let i = 0; i < rest.length; i += 3) {
      const u = rest[i] + 0.5;
      const h = rest[i + 1] + 0.5;
      x = u * aspect;
      y = h;
      bend(u, h, t, turn, push);
      pos.array[i] = x / aspect - 0.5;
      pos.array[i + 1] = y - 0.5;
    }
    pos.needsUpdate = true;
  };
}

// Wags come in bursts, with calmer moments between.
const wag = (t) => Math.sin(t * 9) * (0.3 + 0.7 * step(-0.1, 0.7, Math.sin(t * 0.9)));
const breath = (t) => Math.sin(t * 1.9);

// Bends traced for the paintings in /static/intro/art/. Replacing one of those
// pictures with a different pose means tracing its bend again.
export const BENDS = {
  dog_sit(u, h, t, turn, push) {
    const chest = Math.exp(-(((u - 0.42) / 0.24) ** 2) - (((h - 0.48) / 0.24) ** 2));
    push((u - 0.42) * 0.02 * breath(t) * chest, (h - 0.48) * 0.02 * breath(t) * chest);
    const s = h + 0.4 * (u - 0.66);
    const head = step(0.79, 0.9, s) * step(0.5, 0.56, u);
    if (head) turn(0.62, 0.78, head * (0.022 * Math.sin(t * 0.7) + 0.014 * Math.sin(t * 1.63)));
    const top = 0.27 - 0.08 * step(0.14, 0.23, u);     // the hind paw sits just above the tail
    const tail = step(top, top - 0.13, h) * step(0.44, 0.38, u);
    if (tail) turn(0.16, 0.25, tail * (0.13 * wag(t) - 0.03));
  },
  dog_rest(u, h, t, turn, push) {
    const chest = Math.exp(-(((u - 0.56) / 0.2) ** 2) - (((h - 0.42) / 0.3) ** 2));
    push(0, (h - 0.2) * 0.035 * breath(t) * chest);
    const s = h + 0.4 * (0.3 - u);
    const head = step(0.62, 0.77, s) * step(0.46, 0.4, u);
    if (head) turn(0.36, 0.64, head * (0.03 * Math.sin(t * 0.6) + 0.015 * Math.sin(t * 1.4)));
    const tail = step(0.79, 0.93, u);
    if (tail) turn(0.79, 0.34, tail * (0.2 * wag(t) + 0.1));
  },
  // The chair rolls on its rockers while the slippers stay on the floor.
  grandma(u, h, t, turn, push) {
    const a = 0.05 * Math.sin(t * 1.5);
    const free = 1 - step(0.6, 0.74, u) * step(0.4, 0.14, h);
    const nod = step(0.72, 0.82, h) * step(0.28, 0.38, u);
    if (nod) turn(0.46, 0.74, nod * 0.02 * Math.sin(t * 1.5 + 0.9));
    turn(0.42, 0.06, a * free);
    push(-a * 0.35 * free, 0);
  },
  window(u, h, t, turn, push) {
    const out = step(0.2, 0.3, Math.abs(u - 0.5)) * step(0.88, 0.2, h);
    push(0.016 * out * Math.sin(t * 0.9 + (u > 0.5 ? 1.7 : 0) + h * 2.5), 0);
  },
  plant(u, h, t, turn) {
    const up = step(0.28, 1, h);
    if (up) turn(0.5, 0.28, up * (0.035 * Math.sin(t * 0.8) + 0.018 * Math.sin(t * 1.9 + u * 6)));
  },
  tree(u, h, t, turn) {
    turn(0.5, 0, h * h * 0.016 * Math.sin(t * 0.7));
  },
};

// Where the eyes are, in pixels of the painting: [x, y, half width, half height].
export const EYES = {
  dog_sit: { size: [946, 1000], eyes: [[706, 86, 22, 15], [761, 77, 7, 9]] },
  dog_rest: { size: [1100, 589], eyes: [[306, 69, 21, 14], [253, 57, 7, 9]] },
};

// The same painting with its eyes closed, or null if it is another picture.
export function eyesClosed(name, image) {
  const spec = EYES[name];
  if (!spec || image.width !== spec.size[0] || image.height !== spec.size[1]) return null;
  const c = document.createElement('canvas');
  c.width = image.width;
  c.height = image.height;
  const ctx = c.getContext('2d');
  ctx.drawImage(image, 0, 0);
  ctx.lineCap = 'round';
  for (const [x, y, w, h] of spec.eyes) {
    ctx.fillStyle = '#ecdcc0';
    ctx.beginPath();
    ctx.ellipse(x, y, w, h, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = '#4b3d30';
    ctx.lineWidth = Math.max(2, w * 0.17);
    ctx.beginPath();
    ctx.ellipse(x, y, w * 0.85, h * 0.6, 0, Math.PI * 0.08, Math.PI * 0.92);
    ctx.stroke();
  }
  return c;
}

// True for a moment every few seconds.
export const blinking = (t, offset = 0) => {
  const p = (t + offset) % 4.7;
  return p < 0.14 || (p > 0.34 && p < 0.44 && Math.floor((t + offset) / 4.7) % 3 === 0);
};
