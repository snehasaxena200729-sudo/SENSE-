// Placeholder paintings, drawn in code: soft watercolour washes with gold
// linework. Any of them can be replaced by a real painting: put the file in
// /static/intro/art/ and name it in manifest.json (see docs/INTRO_ART.md).

const GOLD = '#b8963f';
const INK = '#6f6253';

// A small repeatable random generator, so the paintings look the same each visit.
function rng(seed) {
  let s = seed >>> 0 || 1;
  return () => { s ^= s << 13; s ^= s >>> 17; s ^= s << 5; return (s >>> 0) / 4294967296; };
}

function canvas(w, h) {
  const c = document.createElement('canvas');
  c.width = w; c.height = h;
  return [c, c.getContext('2d')];
}

// One watercolour shape: several faint, jittered copies laid over each other.
function wash(ctx, r, points, colour, alpha = 0.16, jitter = 14, layers = 6) {
  ctx.fillStyle = colour;
  for (let l = 0; l < layers; l += 1) {
    ctx.globalAlpha = alpha;
    ctx.beginPath();
    points.forEach(([x, y], i) => {
      const px = x + (r() - 0.5) * jitter * 2;
      const py = y + (r() - 0.5) * jitter * 2;
      if (i === 0) ctx.moveTo(px, py);
      else {
        const [ax, ay] = points[i - 1];
        ctx.quadraticCurveTo((ax + x) / 2 + (r() - 0.5) * jitter * 3, (ay + y) / 2 + (r() - 0.5) * jitter * 3, px, py);
      }
    });
    ctx.closePath();
    ctx.fill();
  }
  ctx.globalAlpha = 1;
}

function ring(cx, cy, rx, ry, n = 18) {
  return Array.from({ length: n }, (_, i) => {
    const a = (i / n) * Math.PI * 2;
    return [cx + Math.cos(a) * rx, cy + Math.sin(a) * ry];
  });
}

function gold(ctx, r, points, width = 3, jitter = 3) {
  ctx.strokeStyle = GOLD;
  ctx.lineWidth = width;
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';
  ctx.beginPath();
  points.forEach(([x, y], i) => {
    const px = x + (r() - 0.5) * jitter;
    const py = y + (r() - 0.5) * jitter;
    if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
  });
  ctx.stroke();
}

function star(ctx, x, y, s, width = 2.5) {
  ctx.strokeStyle = GOLD;
  ctx.lineWidth = width;
  for (let i = 0; i < 4; i += 1) {
    const a = (i * Math.PI) / 4;
    const len = i % 2 ? s * 0.55 : s;
    ctx.beginPath();
    ctx.moveTo(x - Math.cos(a) * len, y - Math.sin(a) * len);
    ctx.lineTo(x + Math.cos(a) * len, y + Math.sin(a) * len);
    ctx.stroke();
  }
}

function glow(ctx, x, y, radius, colour = '255, 208, 120') {
  const g = ctx.createRadialGradient(x, y, 0, x, y, radius);
  g.addColorStop(0, `rgba(${colour}, 0.85)`);
  g.addColorStop(1, `rgba(${colour}, 0)`);
  ctx.fillStyle = g;
  ctx.fillRect(x - radius, y - radius, radius * 2, radius * 2);
}

function drawChair(ctx, r, dx, alpha) {
  wash(ctx, r, [[190 + dx, 90], [250 + dx, 80], [268 + dx, 390], [215 + dx, 392]], '#b9a283', alpha, 7);
  wash(ctx, r, [[205 + dx, 360], [455 + dx, 360], [465 + dx, 412], [205 + dx, 415]], '#cbb796', alpha, 7);
  for (const x of [230, 440]) {
    wash(ctx, r, [[x + dx - 14, 405], [x + dx + 14, 405], [x + dx + 8, 590], [x + dx - 8, 590]], '#a9906e', alpha, 5);
  }
}

// The small figure printed on the wallpaper; each part of the house has its own.
const MOTIFS = [
  (ctx, x, y) => star(ctx, x, y, 7, 1),
  (ctx, x, y) => {                                   // a sprig
    ctx.strokeStyle = GOLD;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(x, y + 13); ctx.lineTo(x, y - 11);
    for (const d of [-6, 0, 6]) { ctx.moveTo(x - 7, y + d - 5); ctx.quadraticCurveTo(x - 5, y + d + 2, x, y + d + 3); ctx.quadraticCurveTo(x + 5, y + d + 2, x + 7, y + d - 5); }
    ctx.stroke();
  },
  (ctx, x, y) => {                                   // a small arch, like the window
    ctx.strokeStyle = GOLD;
    ctx.lineWidth = 1;
    for (const s of [9, 5]) { ctx.beginPath(); ctx.moveTo(x - s, y + 9); ctx.lineTo(x - s, y); ctx.arc(x, y, s, Math.PI, 0); ctx.lineTo(x + s, y + 9); ctx.stroke(); }
  },
  (ctx, x, y) => {                                   // four petals
    ctx.strokeStyle = GOLD;
    ctx.lineWidth = 1;
    for (const [dx, dy] of [[0, -6], [6, 0], [0, 6], [-6, 0]]) { ctx.beginPath(); ctx.arc(x + dx, y + dy, 4, 0, Math.PI * 2); ctx.stroke(); }
  },
];

const painters = {
  moon() {
    const [c, ctx] = canvas(512, 512);
    const r = rng(2);
    glow(ctx, 256, 256, 250, '245, 214, 160');
    wash(ctx, r, ring(256, 256, 160, 160, 24), '#eecfa0', 0.2, 5);
    gold(ctx, r, [...ring(256, 256, 162, 162, 60)].slice(8, 44), 4, 2);
    return c;
  },
  hills() {
    const [c, ctx] = canvas(2048, 640);
    const r = rng(7);
    const ridge = [[0, 430], [220, 300], [470, 390], [760, 190], [1060, 380], [1330, 260], [1620, 400], [1840, 280], [2048, 430]];
    wash(ctx, r, [...ridge, [2048, 640], [0, 640]], '#d9ccbc', 0.13, 26);
    wash(ctx, r, [[0, 520], [500, 440], [1100, 520], [1600, 450], [2048, 520], [2048, 640], [0, 640]], '#cbbba8', 0.1, 30);
    gold(ctx, r, [[640, 262], [700, 228], [760, 192], [812, 232], [880, 268]], 4);
    gold(ctx, r, [[110, 372], [220, 302], [300, 326]], 3);
    gold(ctx, r, [[1760, 332], [1840, 282], [1930, 338]], 3);
    return c;
  },
  cloud() {
    const [c, ctx] = canvas(1024, 384);
    const r = rng(11);
    for (let i = 0; i < 7; i += 1) {
      wash(ctx, r, ring(190 + r() * 640, 190 + r() * 40, 110 + r() * 90, 40 + r() * 30), '#dcd2c4', 0.07, 26);
    }
    return c;
  },
  ground() {
    const [c, ctx] = canvas(2048, 512);
    const r = rng(13);
    wash(ctx, r, [[0, 110], [420, 70], [900, 130], [1450, 80], [2048, 120], [2048, 512], [0, 512]], '#efe7dc', 0.3, 20);
    wash(ctx, r, [[0, 210], [600, 170], [1300, 230], [2048, 190], [2048, 280], [0, 300]], '#d8cbb9', 0.09, 34);
    gold(ctx, r, Array.from({ length: 40 }, (_, i) => [i * 53, 168 + Math.sin(i / 3) * 8]), 2.5, 4);
    return c;
  },
  tree(seed = 3) {
    const [c, ctx] = canvas(384, 640);
    const r = rng(seed);
    for (let i = 0; i < 7; i += 1) {
      const y = 70 + i * 74;
      const w = 34 + i * 21;
      wash(ctx, r, [[192, y - 62], [192 + w, y + 46], [192 + w * 0.35, y + 26], [192, y + 56], [192 - w * 0.35, y + 26], [192 - w, y + 46]],
        i % 2 ? '#b9a78b' : '#c9b99f', 0.14, 13);
      gold(ctx, r, [[192 - w * 0.8, y + 40], [192 - w * 0.3, y + 14], [192, y - 6]], 2, 7);
    }
    gold(ctx, r, [[192, 40], [192, 610]], 2.5, 5);
    for (let i = 0; i < 22; i += 1) glow(ctx, 192 + (r() - 0.5) * (80 + r() * 190), 120 + r() * 440, 8 + r() * 7);
    return c;
  },
  village() {
    const [c, ctx] = canvas(768, 512);
    const r = rng(17);
    wash(ctx, r, ring(384, 420, 340, 80), '#e6dbcb', 0.16, 30);
    const house = (x, y, w, h) => {
      wash(ctx, r, [[x, y], [x + w, y], [x + w, y + h], [x, y + h]], '#cdbb9f', 0.17, 6);
      wash(ctx, r, [[x - 8, y], [x + w / 2, y - h * 0.55], [x + w + 8, y]], '#a9906e', 0.17, 6);
      gold(ctx, r, [[x - 8, y], [x + w / 2, y - h * 0.55], [x + w + 8, y]], 2.5);
      glow(ctx, x + w * 0.35, y + h * 0.45, 13);
      glow(ctx, x + w * 0.7, y + h * 0.45, 13);
    };
    house(130, 330, 100, 90); house(220, 300, 80, 110); house(470, 320, 110, 95); house(560, 350, 90, 70);
    house(330, 250, 90, 170);
    gold(ctx, r, [[345, 250], [375, 120], [405, 250]], 3);
    for (const x of [100, 300, 455, 660]) wash(ctx, r, ring(x, 340, 17, 85), '#8f8061', 0.15, 6);
    return c;
  },
  keys() {
    const [c, ctx] = canvas(640, 512);
    const r = rng(19);
    wash(ctx, r, [[90, 270], [550, 270], [565, 310], [75, 310]], '#b9a283', 0.2, 6);
    for (const x of [130, 505]) wash(ctx, r, [[x - 16, 305], [x + 16, 305], [x + 10, 490], [x - 10, 490]], '#b9a283', 0.2, 5);
    gold(ctx, r, [[80, 270], [560, 270]], 4);
    glow(ctx, 320, 220, 130);
    gold(ctx, r, ring(285, 232, 30, 30, 30).concat([[315, 232]]), 9, 1);
    gold(ctx, r, [[315, 240], [400, 256], [398, 272]], 9, 1);
    gold(ctx, r, [[372, 252], [368, 270]], 9, 1);
    return c;
  },
  chair() {
    const [c, ctx] = canvas(640, 640);
    drawChair(ctx, rng(23), 40, 0.2);
    gold(ctx, rng(24), [[232, 90], [290, 85], [308, 360], [495, 362], [503, 408]], 4);
    return c;
  },
  // Where the chair used to stand.
  chair_ghost() {
    const [c, ctx] = canvas(640, 640);
    const r = rng(23);
    drawChair(ctx, r, -105, 0.05);
    for (let i = 0; i < 6; i += 1) gold(ctx, r, [[86 + i * 24, 614], [98 + i * 24, 614]], 4, 1);
    return c;
  },
  // The kitchen, seen through a wide arch.
  doorway() {
    const [c, ctx] = canvas(768, 768);
    const r = rng(29);
    const arch = [[110, 700], ...Array.from({ length: 25 }, (_, i) => {
      const a = Math.PI * (1 + i / 24);
      return [384 + Math.cos(a) * 274, 340 + Math.sin(a) * 260];
    }), [658, 700]];
    wash(ctx, r, ring(384, 420, 340, 330, 30), '#e9dfd0', 0.07, 30);
    wash(ctx, r, arch, '#f4e3c4', 0.22, 4);
    glow(ctx, 384, 290, 250);
    // window with a small evening sky
    wash(ctx, r, [[190, 240], [330, 240], [330, 390], [190, 390]], '#fdf8ee', 0.34, 3);
    gold(ctx, r, [[190, 240], [330, 240], [330, 390], [190, 390], [190, 240]], 4, 2);
    gold(ctx, r, [[260, 240], [260, 390]], 2.5, 1);
    gold(ctx, r, [[190, 315], [330, 315]], 2.5, 1);
    star(ctx, 222, 275, 13, 2);
    // shelf with jars
    gold(ctx, r, [[430, 290], [610, 290]], 4, 1);
    for (const [x, h] of [[455, 52], [500, 38], [548, 62], [588, 34]]) {
      wash(ctx, r, [[x - 16, 288 - h], [x + 16, 288 - h], [x + 18, 288], [x - 18, 288]], '#c4ad8a', 0.2, 3);
      gold(ctx, r, [[x - 14, 288 - h - 5], [x + 14, 288 - h - 5]], 5, 1);
    }
    // hanging pans
    gold(ctx, r, [[432, 326], [608, 326]], 2.5, 1);
    for (const [x, len, rad] of [[462, 30, 24], [520, 46, 30], [580, 26, 21]]) {
      gold(ctx, r, [[x, 326], [x, 326 + len]], 3, 1);
      wash(ctx, r, ring(x, 326 + len + rad, rad, rad), '#b5946a', 0.22, 3);
      gold(ctx, r, ring(x, 326 + len + rad, rad, rad, 30).slice(2, 20), 2.5, 1);
    }
    // pendant lamp
    gold(ctx, r, [[384, 92], [384, 160]], 2.5, 1);
    wash(ctx, r, [[350, 196], [366, 162], [402, 162], [418, 196]], '#b9975f', 0.3, 3);
    glow(ctx, 384, 205, 60);
    // counter with drawers
    wash(ctx, r, [[140, 500], [628, 500], [628, 684], [140, 684]], '#d9c6a6', 0.2, 6);
    wash(ctx, r, [[130, 478], [638, 478], [638, 506], [130, 506]], '#a98f6b', 0.24, 4);
    gold(ctx, r, [[130, 478], [638, 478]], 4, 2);
    for (const x of [262, 384, 506]) gold(ctx, r, [[x, 514], [x, 676]], 2, 2);
    for (const x of [201, 323, 445, 567]) gold(ctx, r, [[x - 18, 545], [x + 18, 545]], 5, 1);
    // kettle
    wash(ctx, r, [[434, 476], [446, 414], [470, 398], [508, 398], [534, 416], [546, 476]], '#b5946a', 0.26, 4);
    gold(ctx, r, [[450, 414], [462, 370], [516, 370], [530, 416]], 4, 1);
    gold(ctx, r, [[540, 440], [578, 408]], 6, 1);
    // bowl of fruit
    for (const [x, y] of [[214, 450], [248, 446], [232, 428]]) wash(ctx, r, ring(x, y, 19, 19), '#d9a86c', 0.24, 2);
    wash(ctx, r, [[180, 450], [284, 450], [264, 478], [200, 478]], '#a98f6b', 0.26, 3);
    gold(ctx, r, [[180, 450], [284, 450]], 3, 1);
    // the arch and the floor
    gold(ctx, r, arch, 6, 2);
    gold(ctx, r, arch.map(([x, y]) => [384 + (x - 384) * 1.07, 390 + (y - 390) * 1.07]), 2, 2);
    wash(ctx, r, [[110, 692], [658, 692], [700, 748], [68, 748]], '#d8c7ac', 0.16, 6);
    for (const x of [180, 280, 384, 488, 588]) gold(ctx, r, [[x, 694], [384 + (x - 384) * 1.14, 744]], 1.5, 1);
    return c;
  },
  // The thing in the way: someone's suitcase, left standing in the hall.
  suitcase() {
    const [c, ctx] = canvas(512, 560);
    const r = rng(47);
    wash(ctx, r, ring(262, 520, 210, 20), '#8f7a60', 0.09, 8);
    gold(ctx, r, [[206, 120], [206, 52], [306, 52], [306, 120]], 11, 1);
    wash(ctx, r, [[92, 122], [420, 122], [426, 500], [86, 500]], '#bd8a62', 0.24, 5);
    wash(ctx, r, [[92, 330], [420, 330], [426, 500], [86, 500]], '#9c6d4a', 0.1, 9);
    for (const x of [158, 332]) {
      wash(ctx, r, [[x, 120], [x + 24, 120], [x + 24, 500], [x, 500]], '#7a5438', 0.22, 2);
      gold(ctx, r, [[x - 3, 214], [x + 27, 214], [x + 27, 246], [x - 3, 246], [x - 3, 214]], 4, 1);
    }
    for (const [x, y] of [[92, 122], [420, 122], [86, 500], [426, 500]]) {
      const sx = x < 256 ? 1 : -1;
      const sy = y < 300 ? 1 : -1;
      wash(ctx, r, [[x, y], [x + 46 * sx, y], [x, y + 46 * sy]], '#7a5438', 0.24, 2);
    }
    gold(ctx, r, [[92, 122], [420, 122], [426, 500], [86, 500], [92, 122]], 4, 2);
    wash(ctx, r, ring(256, 330, 42, 42), '#f3e6cf', 0.3, 2);
    star(ctx, 256, 330, 22, 3);
    for (const x of [130, 384]) wash(ctx, r, ring(x, 510, 15, 13), '#5e4a38', 0.3, 1);
    return c;
  },
  // What Sense makes of it, on a slip of paper.
  sighting() {
    const [c, ctx] = canvas(560, 200);
    const r = rng(48);
    wash(ctx, r, [[24, 24], [536, 20], [538, 178], [22, 180]], '#fffaf0', 0.5, 4);
    gold(ctx, r, [[34, 34], [526, 31], [528, 167], [33, 169], [34, 34]], 4);
    ctx.textAlign = 'center';
    ctx.fillStyle = '#444';
    ctx.font = '500 66px "Intro Serif", Georgia, serif';
    ctx.fillText('Suitcase', 280, 98);
    ctx.fillStyle = '#7a6a4c';
    ctx.font = '400 38px "Intro Sans", sans-serif';
    ctx.fillText('5 to 7 feet ahead', 280, 146);
    return c;
  },
  // One curved line of sensing, open towards the left.
  sweep() {
    const [c, ctx] = canvas(256, 512);
    const r = rng(49);
    gold(ctx, r, Array.from({ length: 24 }, (_, i) => {
      const a = -0.75 + (i / 23) * 1.5;
      return [Math.cos(a) * 330 - 110, 256 + Math.sin(a) * 330];
    }), 11, 2);
    return c;
  },
  shade() {
    const [c, ctx] = canvas(512, 96);
    const r = rng(50);
    wash(ctx, r, ring(256, 48, 225, 26), '#8f7a60', 0.07, 10);
    return c;
  },
  // Someone Sense knows, framed by the four corners of a face match.
  person() {
    const [c, ctx] = canvas(640, 768);
    const r = rng(43);
    wash(ctx, r, ring(320, 430, 250, 300, 30), '#ece2d4', 0.08, 30);
    glow(ctx, 320, 250, 190);
    // hair behind, then dress, face, hair in front
    wash(ctx, r, ring(320, 250, 96, 112), '#8f7656', 0.24, 5);
    wash(ctx, r, [[262, 372], [378, 372], [430, 470], [458, 720], [182, 720], [210, 470]], '#d8c2a0', 0.24, 7);
    wash(ctx, r, [[262, 372], [300, 380], [430, 690], [372, 718]], '#c49a78', 0.18, 8);
    wash(ctx, r, [[298, 320], [342, 320], [346, 384], [294, 384]], '#e2bf9c', 0.3, 2);
    wash(ctx, r, ring(320, 262, 64, 78), '#ebcbaa', 0.34, 3);
    wash(ctx, r, [[250, 250], [262, 182], [320, 160], [386, 184], [392, 254], [356, 206], [304, 214]], '#8f7656', 0.28, 4);
    wash(ctx, r, ring(398, 214, 34, 32), '#8f7656', 0.26, 3);
    ctx.strokeStyle = '#6f5a45';
    ctx.lineWidth = 3.5;
    ctx.lineCap = 'round';
    for (const x of [297, 343]) { ctx.beginPath(); ctx.arc(x, 264, 9, Math.PI * 1.15, Math.PI * 1.85); ctx.stroke(); }
    ctx.beginPath(); ctx.arc(320, 292, 18, Math.PI * 0.2, Math.PI * 0.8); ctx.stroke();
    gold(ctx, r, [[262, 372], [210, 470], [182, 720]], 3.5, 4);
    gold(ctx, r, [[378, 372], [430, 470], [458, 720]], 3.5, 4);
    gold(ctx, r, [[268, 380], [318, 408], [374, 380]], 4, 2);
    gold(ctx, r, [[282, 390], [430, 690]], 2.5, 5);
    return c;
  },
  person_arm() {
    const [c, ctx] = canvas(640, 768);
    const r = rng(44);
    wash(ctx, r, [[390, 420], [462, 462], [512, 372], [486, 356], [450, 420], [402, 390]], '#d8c2a0', 0.26, 4);
    wash(ctx, r, ring(505, 342, 22, 28), '#ebcbaa', 0.34, 3);
    return c;
  },
  person_marks() {
    const [c, ctx] = canvas(384, 384);
    const r = rng(45);
    for (const [x, y, sx, sy] of [[22, 37, 1, 1], [362, 37, -1, 1], [22, 347, 1, -1], [362, 347, -1, -1]]) {
      gold(ctx, r, [[x, y + 46 * sy], [x, y], [x + 46 * sx, y]], 6, 1);
    }
    return c;
  },
  phone() {
    const [c, ctx] = canvas(640, 640);
    const r = rng(31);
    glow(ctx, 320, 320, 260, '232, 160, 120');
    wash(ctx, r, [[225, 130], [415, 130], [420, 510], [220, 510]], '#cbb796', 0.2, 7);
    wash(ctx, r, [[245, 170], [395, 170], [397, 455], [243, 455]], '#fbf4ea', 0.4, 4);
    gold(ctx, r, [[222, 128], [418, 128], [422, 512], [218, 512], [222, 128]], 4);
    return c;
  },
  heart() {
    const [c, ctx] = canvas(256, 256);
    const r = rng(32);
    wash(ctx, r, [[128, 200], [52, 122], [62, 70], [100, 62], [128, 92], [156, 62], [194, 70], [204, 122]], '#c98f72', 0.24, 4);
    return c;
  },
  // Small loose pieces: a circle of sound, a spark, a warm glow, steam, a snowflake.
  ripple() {
    const [c, ctx] = canvas(512, 512);
    gold(ctx, rng(33), [...ring(256, 256, 240, 240, 72), [496, 256]], 5, 2);
    return c;
  },
  spark() {
    const [c, ctx] = canvas(128, 128);
    star(ctx, 64, 64, 56, 5);
    return c;
  },
  glow() {
    const [c, ctx] = canvas(256, 256);
    glow(ctx, 128, 128, 126);
    return c;
  },
  steam() {
    const [c, ctx] = canvas(128, 256);
    const r = rng(34);
    const line = [[60, 246], [78, 196], [48, 146], [76, 92], [58, 20]];
    ctx.filter = 'blur(7px)';
    ctx.globalAlpha = 0.7;
    ctx.strokeStyle = '#cdbba0';
    ctx.lineWidth = 22;
    ctx.lineCap = 'round';
    ctx.beginPath();
    ctx.moveTo(60, 246);
    ctx.bezierCurveTo(110, 170, 10, 120, 62, 20);
    ctx.stroke();
    ctx.filter = 'none';
    ctx.globalAlpha = 1;
    gold(ctx, r, line, 2, 4);
    return c;
  },
  flake() {
    const [c, ctx] = canvas(64, 64);
    glow(ctx, 32, 32, 31, '255, 255, 255');
    return c;
  },
  home() {
    const [c, ctx] = canvas(768, 640);
    const r = rng(37);
    wash(ctx, r, ring(384, 560, 330, 60), '#e6dbcb', 0.18, 24);
    wash(ctx, r, [[200, 300], [568, 300], [570, 560], [198, 560]], '#dbc9ab', 0.2, 8);
    wash(ctx, r, [[478, 145], [522, 145], [522, 250], [478, 230]], '#b59c78', 0.26, 3);
    gold(ctx, r, [[472, 145], [528, 145]], 5, 1);
    wash(ctx, r, [[160, 305], [384, 130], [608, 305]], '#a9906e', 0.22, 9);
    gold(ctx, r, [[160, 305], [384, 130], [608, 305]], 5);
    gold(ctx, r, [[200, 305], [198, 560], [570, 560], [568, 305]], 3);
    for (const x of [275, 493]) { glow(ctx, x, 400, 90); gold(ctx, r, [[x - 30, 370], [x + 30, 370], [x + 30, 440], [x - 30, 440], [x - 30, 370]], 3, 1); }
    wash(ctx, r, [[345, 430], [423, 430], [423, 560], [345, 560]], '#8f7656', 0.22, 4);
    return c;
  },
  // ---------------------------------------------------------- indoors
  wallpaper(kind = 0) {
    const [c, ctx] = canvas(256, 1024);
    const r = rng(47);
    const motif = MOTIFS[kind % MOTIFS.length];
    ctx.fillStyle = '#f9f7f4';          // solid, so nothing outside shows through
    ctx.fillRect(0, 0, 256, 1024);
    for (const x of [64, 192]) {
      wash(ctx, r, [[x - 22, -40], [x + 22, -40], [x + 22, 1064], [x - 22, 1064]], '#e6d9c6', 0.035, 3);
      ctx.globalAlpha = 0.45;
      gold(ctx, r, [[x, 0], [x, 1024]], 0.6, 1);
      ctx.globalAlpha = 1;
    }
    for (let y = 80; y < 1000; y += 190) {
      motif(ctx, 128, y);
    }
    return c;
  },
  // Wainscot along the top, then wooden boards running down and outwards.
  floor() {
    const [c, ctx] = canvas(2048, 1024);
    const r = rng(53);
    ctx.fillStyle = '#efe6d8';
    ctx.fillRect(0, 80, 2048, 944);
    wash(ctx, r, [[0, 20], [2048, 20], [2048, 92], [0, 92]], '#d3c0a2', 0.16, 4);
    gold(ctx, r, [[0, 22], [2048, 22]], 4, 2);
    gold(ctx, r, [[0, 92], [2048, 92]], 3, 2);
    for (let i = 0; i < 14; i += 1) {
      const x = i * 160 + 40;
      wash(ctx, r, [[x, 92], [x + 80, 92], [x + 150, 560], [x + 40, 560]], '#d9c6a8', 0.05, 8);
      gold(ctx, r, [[x, 94], [x + (i - 6.5) * 20, 520]], 1.2, 3);
    }
    for (const y of [190, 330, 500]) gold(ctx, r, Array.from({ length: 30 }, (_, i) => [i * 71, y]), 0.9, 4);
    return c;
  },
  // An evening window with curtains; the snow and firs stay outside.
  window() {
    const [c, ctx] = canvas(640, 768);
    const r = rng(59);
    const frame = [[170, 650], [170, 270], ...Array.from({ length: 13 }, (_, i) => {
      const a = Math.PI * (1 + i / 12);
      return [320 + Math.cos(a) * 150, 270 + Math.sin(a) * 150];
    }), [470, 270], [470, 650]];
    wash(ctx, r, frame, '#e3d3bb', 0.2, 4);
    glow(ctx, 375, 250, 90, '245, 214, 160');
    wash(ctx, r, ring(375, 250, 38, 38), '#eecfa0', 0.25, 2);
    for (const [x, y, s] of [[230, 560, 1], [285, 590, 0.7], [420, 575, 0.85]]) {
      for (let i = 0; i < 4; i += 1) {
        const top = y - 150 * s + i * 40 * s;
        wash(ctx, r, [[x, top - 20 * s], [x + (20 + i * 9) * s, top + 45 * s], [x - (20 + i * 9) * s, top + 45 * s]], '#b9a78b', 0.14, 4);
      }
    }
    wash(ctx, r, [[174, 600], [300, 570], [466, 610], [466, 646], [174, 646]], '#fdfaf4', 0.4, 8);
    star(ctx, 250, 260, 14, 2);
    star(ctx, 300, 190, 9, 1.5);
    gold(ctx, r, frame, 6, 2);
    gold(ctx, r, [[320, 122], [320, 650]], 3, 1);
    gold(ctx, r, [[170, 390], [470, 390]], 3, 1);
    for (const side of [-1, 1]) {
      const X = (dx) => 320 + side * dx;
      wash(ctx, r, [[X(212), 100], [X(130), 108], [X(150), 330], [X(196), 450], [X(152), 700], [X(246), 706], [X(232), 420]], '#d6bf9d', 0.17, 9);
      gold(ctx, r, [[X(132), 112], [X(152), 330], [X(198), 450], [X(154), 696]], 3, 4);
      gold(ctx, r, [[X(188), 448], [X(238), 440]], 7, 1);
    }
    gold(ctx, r, [[76, 98], [564, 98]], 7, 1);
    wash(ctx, r, [[140, 648], [500, 648], [500, 672], [140, 672]], '#b59c78', 0.2, 3);
    return c;
  },
  bookshelf() {
    const [c, ctx] = canvas(512, 768);
    const r = rng(61);
    wash(ctx, r, [[70, 90], [442, 90], [442, 730], [70, 730]], '#dac8aa', 0.14, 6);
    gold(ctx, r, [[70, 730], [70, 90], [442, 90], [442, 730]], 5, 2);
    for (const y of [250, 410, 570, 710]) {
      gold(ctx, r, [[70, y], [442, y]], 4, 2);
      for (let x = 92; x < 420;) {
        const w = 18 + r() * 20;
        const h = 70 + r() * 55;
        if (r() > 0.18) {
          wash(ctx, r, [[x, y - h], [x + w, y - h], [x + w, y - 4], [x, y - 4]], r() > 0.5 ? '#c2a680' : '#d5bd9c', 0.2, 2);
          gold(ctx, r, [[x + 3, y - h + 14], [x + w - 3, y - h + 14]], 1.5, 1);
        }
        x += w + 6;
      }
    }
    wash(ctx, r, ring(160, 62, 30, 28), '#b5946a', 0.22, 3);
    star(ctx, 360, 55, 20, 2);
    return c;
  },
  lamp() {
    const [c, ctx] = canvas(384, 768);
    const r = rng(67);
    glow(ctx, 192, 210, 185);
    wash(ctx, r, [[138, 130], [246, 130], [290, 250], [94, 250]], '#e8cfa0', 0.24, 4);
    gold(ctx, r, [[138, 130], [246, 130], [290, 250], [94, 250], [138, 130]], 4, 2);
    gold(ctx, r, [[192, 250], [192, 710]], 7, 1);
    wash(ctx, r, ring(192, 718, 70, 14), '#a98f6b', 0.28, 3);
    for (let x = 108; x < 290; x += 26) gold(ctx, r, [[x, 252], [x, 272]], 2.5, 1);
    return c;
  },
  plant() {
    const [c, ctx] = canvas(512, 640);
    const r = rng(71);
    for (let i = 0; i < 22; i += 1) {
      const a = -Math.PI * (0.08 + r() * 0.84);
      const len = 140 + r() * 210;
      const ex = 256 + Math.cos(a) * len * 0.75;
      const ey = 450 + Math.sin(a) * len;
      gold(ctx, r, [[256, 450], [(256 + ex) / 2, (450 + ey) / 2 - 20], [ex, ey]], 1.6, 3);
      wash(ctx, r, ring(ex, ey, 24 + r() * 16, 44 + r() * 14, 12), i % 3 ? '#b8ab8c' : '#c9bb9c', 0.13, 7);
    }
    wash(ctx, r, [[178, 448], [334, 448], [306, 600], [206, 600]], '#c9a77f', 0.26, 4);
    gold(ctx, r, [[174, 448], [338, 448]], 6, 1);
    gold(ctx, r, [[190, 500], [256, 516], [322, 500]], 2.5, 1);
    return c;
  },
  // Two framed pictures and a clock.
  frames() {
    const [c, ctx] = canvas(640, 384);
    const r = rng(73);
    for (const [x, y, w, h] of [[60, 80, 150, 190], [260, 130, 130, 110]]) {
      wash(ctx, r, [[x, y], [x + w, y], [x + w, y + h], [x, y + h]], '#e9ddca', 0.25, 3);
      wash(ctx, r, [[x + 14, y + h - 14], [x + w * 0.4, y + h * 0.45], [x + w * 0.62, y + h * 0.66], [x + w * 0.8, y + h * 0.5], [x + w - 14, y + h - 14]], '#c2ae90', 0.18, 4);
      gold(ctx, r, [[x, y], [x + w, y], [x + w, y + h], [x, y + h], [x, y]], 6, 1);
    }
    wash(ctx, r, ring(510, 170, 70, 70, 24), '#fbf5ea', 0.3, 2);
    gold(ctx, r, [...ring(510, 170, 72, 72, 48), [582, 170]], 5, 1);
    gold(ctx, r, [[510, 118], [510, 170], [546, 188]], 4, 0);
    return c;
  },
  rug() {
    const [c, ctx] = canvas(1024, 192);
    const r = rng(79);
    wash(ctx, r, ring(512, 96, 470, 70, 40), '#d9bf9b', 0.13, 8);
    gold(ctx, r, [...ring(512, 96, 440, 58, 80), [952, 96]], 2.5, 2);
    gold(ctx, r, [...ring(512, 96, 370, 40, 70), [882, 96]], 1.5, 2);
    return c;
  },
  // Where the house ends and the walk home begins.
  wall_end() {
    const [c, ctx] = canvas(256, 1024);
    const r = rng(83);
    wash(ctx, r, [[70, -40], [190, -40], [190, 1064], [70, 1064]], '#e4d5bd', 0.2, 5);
    gold(ctx, r, [[74, 0], [74, 1024]], 5, 2);
    gold(ctx, r, [[186, 0], [186, 1024]], 5, 2);
    gold(ctx, r, [[130, 0], [130, 1024]], 1.5, 2);
    return c;
  },
  // The card that bursts across the screen between the title and chapter one.
  tag() {
    const [c, ctx] = canvas(256, 384);
    const r = rng(41);
    wash(ctx, r, [[20, 30], [236, 26], [232, 356], [24, 360]], '#e9e2d8', 0.5, 5);
    gold(ctx, r, [[38, 46], [218, 44], [214, 338], [40, 342], [38, 46]], 4);
    wash(ctx, r, ring(128, 224, 44, 36), INK, 0.12, 4);
    for (const [x, y] of [[76, 176], [108, 142], [150, 142], [182, 176]]) wash(ctx, r, ring(x, y, 17, 20), INK, 0.12, 3);
    return c;
  },
};

// ---------------------------------------------------------------- guide dog
export const WALK_FRAMES = 8;
export const DOG_CELL = 384;

function limb(ctx, r, points, width, colour) {
  ctx.strokeStyle = colour;
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';
  ctx.lineWidth = width;
  ctx.globalAlpha = 0.9;
  ctx.beginPath();
  points.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)));
  ctx.stroke();
  ctx.globalAlpha = 1;
}

// Draws a golden guide dog facing right, feet on y = 340, in a 384px cell.
function drawDog(ctx, ox, phase, sitting) {
  const r = rng(5);        // same seed for every frame, so the paint does not flicker
  ctx.save();
  ctx.translate(ox, 0);
  const far = '#b99460';
  const coat = '#d2ae78';
  const step = (p) => {
    const a = phase * Math.PI * 2 + p;
    return [Math.sin(a) * 30, Math.max(0, Math.cos(a)) * 20];   // [reach, lift]
  };
  const leg = (hx, hy, p, colour, hind) => {
    const [dx, lift] = step(p);
    limb(ctx, r, [[hx, hy], [hx + dx * 0.4 + (hind ? -14 : 4), (hy + 340) / 2 - lift * 0.5], [hx + dx, 334 - lift]], 22, colour);
  };
  const bob = sitting ? 0 : Math.abs(Math.sin(phase * Math.PI * 2)) * 6;
  if (sitting) {
    limb(ctx, r, [[232, 236], [236, 334]], 22, far);
    limb(ctx, r, [[104, 290], [56, 326], [30, 318]], 17, coat);
    wash(ctx, r, [[120, 320], [104, 278], [150, 216], [226, 166], [268, 196], [262, 262], [214, 322]], coat, 0.3, 5);
    wash(ctx, r, ring(136, 292, 46, 40), coat, 0.28, 4);
    limb(ctx, r, [[150, 318], [200, 334]], 24, coat);
    limb(ctx, r, [[250, 232], [262, 334]], 23, coat);
  } else {
    leg(228, 244 - bob, Math.PI, far, false);
    leg(120, 248 - bob, Math.PI * 0.5, far, true);
    limb(ctx, r, [[104, 222 - bob], [62, 196 - bob], [44, 158 - bob + Math.sin(phase * Math.PI * 4) * 8]], 18, coat);
    wash(ctx, r, ring(174, 232 - bob, 90, 50), coat, 0.3, 5);
    leg(246, 248 - bob, 0, coat, false);
    leg(108, 252 - bob, Math.PI * 1.5, coat, true);
    wash(ctx, r, [[218, 236 - bob], [232, 168 - bob], [276, 158 - bob], [268, 232 - bob]], coat, 0.3, 4);
  }
  const hx = sitting ? 262 : 270;
  const hy = sitting ? 144 : 150 - bob;
  wash(ctx, r, ring(hx, hy, 40, 36), coat, 0.34, 3);
  wash(ctx, r, ring(hx + 38, hy + 12, 30, 18), coat, 0.34, 3);
  wash(ctx, r, [[hx - 18, hy - 26], [hx + 8, hy - 16], [hx - 2, hy + 40], [hx - 26, hy + 26]], '#a77f4e', 0.32, 3);
  ctx.fillStyle = '#3f342a';
  ctx.beginPath(); ctx.arc(hx + 16, hy - 6, 5, 0, Math.PI * 2); ctx.fill();
  ctx.beginPath(); ctx.arc(hx + 64, hy + 8, 8, 0, Math.PI * 2); ctx.fill();
  gold(ctx, r, [[hx - 10, hy - 36], [hx + 22, hy - 30], [hx + 40, hy - 4], [hx + 66, hy + 2]], 2.5, 2);
  // harness and handle: what marks a guide dog
  const by = sitting ? 214 : 196 - bob;
  const bx = sitting ? 214 : 196;
  limb(ctx, r, [[bx + 26, by - 8], [bx + 34, by + 66]], 11, '#8a6a2c');
  limb(ctx, r, [[bx + 30, by], [bx - 34, by - 54], [bx - 70, by - 50]], 8, GOLD);
  ctx.restore();
}

function dogWalk() {
  const [c, ctx] = canvas(DOG_CELL * WALK_FRAMES, DOG_CELL);
  for (let i = 0; i < WALK_FRAMES; i += 1) drawDog(ctx, i * DOG_CELL, i / WALK_FRAMES, false);
  return c;
}

function dogSit() {
  const [c, ctx] = canvas(DOG_CELL, DOG_CELL);
  drawDog(ctx, 0, 0, true);
  return c;
}

painters.dog_walk = dogWalk;
painters.dog_sit = dogSit;

function loadImage(url) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = () => reject(new Error(`could not load ${url}`));
    img.src = url;
  });
}

// Returns a function giving each painting by name: the real file when
// manifest.json lists one, otherwise the placeholder drawn above.
export async function loadArt() {
  let files = {};
  // The slip of paper has words painted on it, so its letters are needed first.
  try { await Promise.all(['500 66px "Intro Serif"', '400 38px "Intro Sans"'].map((f) => document.fonts.load(f))); } catch (e) { /* plain letters */ }
  try {
    const res = await fetch('/static/intro/art/manifest.json');
    if (res.ok) files = await res.json();
  } catch (e) { /* placeholders */ }
  const real = {};
  await Promise.all(Object.entries(files).map(async ([name, file]) => {
    try { real[name] = await loadImage(`/static/intro/art/${encodeURIComponent(file)}`); } catch (e) { /* placeholder */ }
  }));
  const made = {};
  const get = (name, seed) => {
    if (real[name]) return real[name];
    const key = seed ? `${name}:${seed}` : name;
    if (!made[key]) made[key] = painters[name](seed);
    return made[key];
  };
  get.painted = (name) => Boolean(real[name]);
  return get;
}
