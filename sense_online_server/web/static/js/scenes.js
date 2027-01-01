// The painted pictures: what is happening now (Now page), page headings, the small diary
// pictures and the "around them" dial. Shapes are fixed text; anything that comes from the
// home (names, rooms) is only ever set with textContent.
const ART = '/static/intro/art';
const INK = '#3b2a20', PAPER = '#fdf9f1', BROWN = '#4b3226', MARIGOLD = '#f3bd55', CLAY = '#c8693f', LEAF = '#8f9d6b';
let count = 0;

function parse(attrs, inner) {
  const doc = new DOMParser().parseFromString(
    `<svg xmlns="http://www.w3.org/2000/svg" ${attrs}>${inner}</svg>`, 'image/svg+xml');
  return document.importNode(doc.documentElement, true);
}

function layer(depth, svg) {
  const el = document.createElement('div');
  el.className = 'layer';
  if (depth) el.dataset.depth = depth;
  el.append(svg);
  return el;
}

// Paper grain and uneven paint edges (w), wobbly pencil lines (l), soft edges for the photo cut-outs (b).
const paint = (u) => `<filter id="b${u}" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="9"/></filter>
<filter id="w${u}" x="-10%" y="-10%" width="120%" height="120%"><feTurbulence type="fractalNoise" baseFrequency="0.014" numOctaves="4" seed="4" result="n"/><feDisplacementMap in="SourceGraphic" in2="n" scale="16" xChannelSelector="R" yChannelSelector="G" result="d"/><feTurbulence type="fractalNoise" baseFrequency="0.007 0.011" numOctaves="4" seed="11"/><feColorMatrix values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  1.5 0 0 0 .1" result="m"/><feComposite in="d" in2="m" operator="in" result="p"/><feMerge><feMergeNode in="p"/><feMergeNode in="p"/></feMerge></filter>
<filter id="l${u}" x="-5%" y="-5%" width="110%" height="110%"><feTurbulence type="fractalNoise" baseFrequency="0.011" numOctaves="1" seed="7" result="n"/><feDisplacementMap in="SourceGraphic" in2="n" scale="9" xChannelSelector="R" yChannelSelector="G"/></filter>`;
const glow = (u) => `<radialGradient id="g${u}"><stop offset="0" stop-color="#fff3c9"/><stop offset="1" stop-color="#fff3c9" stop-opacity="0"/></radialGradient>`;

const leaf = (x, y, a, s, c) => `<path transform="translate(${x} ${y}) rotate(${a}) scale(${s})" d="M0 0C-16 -22 -14 -52 0 -72C14 -52 16 -22 0 0Z" fill="${c}"/>`;
const plant = (x, y, s = 1) => `<g transform="translate(${x} ${y}) scale(${s})">${
  [[-62, '#a3ad7c'], [-34, LEAF], [-8, '#7b8a5a'], [20, '#a3ad7c'], [48, LEAF]].map(([a, c]) => leaf(0, -58, a, 1.1, c)).join('')
}<path d="M-30 -62H30L22 0H-22Z" fill="${CLAY}"/><path d="M-34 -70H34V-56H-34Z" fill="#b4582f"/></g>`;

function room(u) {
  let lines = '';
  for (let i = -6; i < 14; i++) lines += `<path d="M${430 + (i - 3) * 70} 390L${430 + (i - 3) * 170} 560"/>`;
  return `<rect y="-1400" width="860" height="1960" fill="#f6cd7c"/><g filter="url(#w${u})"><rect x="-20" y="-640" width="900" height="1030" fill="#f0b448"/><circle cx="640" cy="110" r="190" fill="#f8d68c"/></g>
<rect y="390" width="860" height="170" fill="#e0a27c"/><g filter="url(#w${u})"><rect x="-20" y="390" width="900" height="200" fill="#d9956c"/></g>
<g filter="url(#l${u})" stroke="#b8744c" stroke-width="1.6" opacity=".7">${lines}<path d="M0 390H860" stroke="#a9643f" stroke-width="4"/></g>`;
}

const SCENE = 'viewBox="0 0 860 560" preserveAspectRatio="xMaxYMax slice" aria-hidden="true"';
const UPRIGHT = 'viewBox="160 -90 600 650" preserveAspectRatio="xMidYMax slice" aria-hidden="true"';   // for a tall space

// ---------------------------------------------------------------- what is through the arch
const BEYOND = {
  kitchen: (u) => `<g filter="url(#w${u})"><rect x="380" y="300" width="240" height="110" fill="${LEAF}"/><rect x="380" y="70" width="240" height="120" fill="#fbdc8f"/></g><rect x="384" y="290" width="230" height="13" fill="${BROWN}"/>
<g fill="none" stroke="#6e7b4d" stroke-width="2"><path d="M445 312V396M500 312V396M555 312V396"/></g><rect x="415" y="150" width="62" height="76" rx="4" fill="#fffaf0" stroke="${CLAY}" stroke-width="5"/><path d="M446 150V226M415 188H477" stroke="${CLAY}" stroke-width="3"/><path d="M500 178H592" stroke="${BROWN}" stroke-width="5"/>
${[[512, CLAY, 26], [536, LEAF, 32], [562, '#e09b3e', 22], [583, BROWN, 28]].map(([x, c, t]) => `<rect x="${x - 9}" y="${175 - t}" width="18" height="${t}" rx="4" fill="${c}"/>`).join('')}
<path d="M520 290c-4-30 4-40 28-40s32 10 28 40Z" fill="${CLAY}"/><path d="M574 268c18-2 20-12 26-16" fill="none" stroke="${CLAY}" stroke-width="7" stroke-linecap="round"/><path d="M414 290a24 20 0 0 1 48 0Z" fill="#e09b3e"/>`,
  bedroom: (u) => `<g filter="url(#w${u})"><rect x="380" y="70" width="240" height="240" fill="#f3d6bd"/><rect x="380" y="330" width="240" height="80" fill="#c98a5f"/></g>
<path d="M400 372V262q0-22 24-22h142q24 0 24 22V372" fill="${BROWN}"/><rect x="412" y="288" width="166" height="60" rx="12" fill="#fffaf0"/><rect x="424" y="272" width="62" height="32" rx="12" fill="#fff" stroke="#e6d3b8" stroke-width="2"/><rect x="504" y="272" width="62" height="32" rx="12" fill="#fff" stroke="#e6d3b8" stroke-width="2"/><path d="M404 318Q495 300 586 318V374H404Z" fill="${CLAY}"/><path d="M404 336Q495 318 586 336" fill="none" stroke="#fbe9c6" stroke-width="5"/>
<rect x="458" y="140" width="74" height="60" rx="4" fill="#fffaf0" stroke="${BROWN}" stroke-width="5"/><path d="M462 196l22-28 16 16 12-10 18 22Z" fill="${LEAF}"/>`,
  bathroom: (u) => `<g filter="url(#w${u})"><rect x="380" y="70" width="240" height="330" fill="#cfd6b4"/></g><g stroke="#b3bd92" stroke-width="2"><path d="M384 230H606M384 270H606M384 310H606M384 350H606M425 230V396M465 230V396M505 230V396M545 230V396M585 230V396"/></g>
<circle cx="495" cy="172" r="40" fill="#fffaf0" stroke="${BROWN}" stroke-width="6"/><path d="M430 268H560Q556 312 516 314H474Q434 312 430 268Z" fill="#fffaf0"/><path d="M482 314H508L514 392H476Z" fill="#f1e6d2"/><path d="M495 268V246q0-10 14-10h10" fill="none" stroke="${BROWN}" stroke-width="6" stroke-linecap="round"/><path d="M572 236h24v70h-24Z" fill="${CLAY}"/>`,
  outside: (u) => `<rect x="380" y="70" width="240" height="330" fill="#fdeec2"/><circle cx="540" cy="160" r="30" fill="#f0934a"/><g filter="url(#w${u})"><path d="M370 330V262Q430 196 500 250T630 236V330Z" fill="${LEAF}"/><path d="M370 410V318Q470 290 630 322V410Z" fill="#e0a27c"/></g>
<g stroke="${BROWN}" stroke-width="5" stroke-linecap="round"><path d="M384 306H606M404 306V392M434 306V392M464 306V392M526 306V392M556 306V392M586 306V392"/></g>${plant(420, 392, 0.8)}`,
  other: (u) => `<g filter="url(#w${u})"><rect x="380" y="70" width="240" height="250" fill="#fbdc8f"/><rect x="380" y="330" width="240" height="80" fill="#d9956c"/></g>
<path d="M412 344q-14-52 12-54h142q26 2 12 54v30H412Z" fill="#7b8a5a"/><rect x="426" y="316" width="138" height="40" rx="10" fill="#a3ad7c"/><circle cx="452" cy="312" r="15" fill="${CLAY}"/><path d="M572 374V206" stroke="${BROWN}" stroke-width="5"/><path d="M552 214h42l-9-42h-24Z" fill="#fffaf0"/><rect x="430" y="150" width="72" height="56" rx="3" fill="#fffaf0" stroke="${CLAY}" stroke-width="5"/>`,
};

export function placeKind(goal) {
  const g = String(goal || '').toLowerCase();
  if (/kitchen|stove|sink|fridge/.test(g)) return 'kitchen';
  if (/wash|bath|toilet|loo\b/.test(g)) return 'bathroom';
  if (/balcon|gate|garden|terrace|outside|main door/.test(g)) return 'outside';
  if (/bed|room|cupboard|wardrobe/.test(g)) return 'bedroom';
  return 'other';
}

const foot = (x, y, r, s) => `<g transform="translate(${x} ${y}) rotate(${r}) scale(${s})" fill="#fff6df"><ellipse rx="7" ry="13"/><ellipse cy="19" rx="5.4" ry="6"/></g>`;
const FEET = [[470, 536, 4, 1.35], [516, 508, -2, 1.2], [482, 478, 3, 1.05], [512, 454, -2, 0.92], [488, 430, 2, 0.8], [508, 412, -1, 0.7]];

// A rounded name tag. Its width follows the text once the picture is on the page.
function tag(x, y, text) {
  const g = parse('', `<g transform="translate(${x} ${y})"><rect height="40" rx="20" fill="${PAPER}"/><text y="26" text-anchor="middle" class="sc-label"/></g>`).firstChild;
  const w = Math.min(330, Math.round(text.length * 9.4 + 34));
  g.firstChild.setAttribute('width', w);
  g.firstChild.setAttribute('x', -w / 2);
  g.lastChild.textContent = text;
  return g;
}

// Walking to a place: footprints through the arch, the person setting off. The mandir is
// painted only when the directions mention it.
export function walkingScene({ goal, label, mandir }) {
  const u = `s${++count}`;
  const kind = placeKind(goal);
  const back = parse(SCENE, `<defs>${paint(u)}${glow(u)}<clipPath id="c${u}"><path d="M390 396V190a105 105 0 0 1 210 0V396Z"/></clipPath></defs>${room(u)}
<circle cx="495" cy="250" r="230" fill="url(#g${u})"/><path d="M374 396V190a121 121 0 0 1 242 0V396Z" fill="#b4582f"/><g clip-path="url(#c${u})"><rect x="380" y="70" width="240" height="330" fill="#fdeec2"/>${BEYOND[kind](u)}</g>
<path d="M452 396H548L640 560H330Z" fill="#fbe2a0" opacity=".55"/>`);
  const f = `s${++count}`;
  const front = parse(SCENE, `<defs>${glow(f)}</defs>${FEET.map((a) => `<g class="sc-foot">${foot(...a)}</g>`).join('')}${
    kind === 'kitchen' ? '<g class="sc-steam"><path d="M540 240c-6-10 8-14 0-26M554 238c-6-10 8-14 0-24" fill="none" stroke="#fffaf0" stroke-width="4" stroke-linecap="round"/></g>' : ''}${
    mandir ? `<rect x="672" y="300" width="128" height="100" fill="#a9643f"/><path d="M664 300H808V286H664Z" fill="${BROWN}"/><path d="M682 286V214H790V286Z" fill="#fbe2a0"/><path d="M672 214H800L772 176Q736 120 700 176Z" fill="${CLAY}"/><circle cx="736" cy="136" r="8" fill="#fff3c9"/><path d="M706 286V244a30 30 0 0 1 60 0V286Z" fill="${BROWN}"/><circle cx="736" cy="262" r="34" fill="url(#g${f})"/><path d="M722 276h28q-4 10-14 10t-14-10Z" fill="${MARIGOLD}"/><path class="sc-flame" d="M736 274q-9-10 0-24q9 14 0 24Z" fill="#fff3c9"/>` : plant(740, 420, 1.35)}`);
  front.append(tag(524, 284, label));
  if (mandir) front.append(tag(703, 414, mandir));
  const pair = parse(SCENE, `<ellipse cx="276" cy="520" rx="138" ry="15" fill="#8a4a2a" opacity=".26"/><image href="${ART}/walking.webp" x="122" y="172" width="305" height="352"/>`);
  pair.setAttribute('class', 'sc-breathe');
  return [layer(0, back), layer(7, front), layer(14, pair)];
}

// Nothing to do: the person in the rocking chair by the window, the dog small beside them.
// The person always leads, because this page is about them. While Sense runs, its voice
// shows as soft arcs by their ear. `asleep` is the paler "Sense is off" picture.
export function restingScene({ asleep = false, night = false, upright = false } = {}) {
  const view = upright ? UPRIGHT : SCENE;
  const u = `s${++count}`;
  const sky = night ? '#46506a' : '#fffaf0';
  const back = parse(view, `<defs>${paint(u)}${glow(u)}</defs>${room(u)}
<path d="M556 330V150a74 74 0 0 1 148 0V330Z" fill="${sky}" stroke="${CLAY}" stroke-width="9"/>${night
    ? '<circle cx="650" cy="146" r="22" fill="#fff3c9"/><circle cx="641" cy="140" r="20" fill="#46506a"/><circle cx="596" cy="130" r="2.5" fill="#fff3c9"/><circle cx="612" cy="186" r="2" fill="#fff3c9"/><circle cx="676" cy="196" r="2.5" fill="#fff3c9"/>'
    : '<circle cx="650" cy="156" r="26" fill="#f0934a"/>'}<g filter="url(#w${u})"><path d="M562 326V270Q600 220 640 262T698 250V326Z" fill="${night ? '#5d6a4c' : LEAF}"/></g><path d="M630 78V330M556 215H704" stroke="${CLAY}" stroke-width="5"/><path d="M530 60Q560 200 520 350H560Q576 200 566 60ZM730 60Q700 200 740 350H700Q684 200 694 60Z" fill="#d97b52"/>
<ellipse cx="430" cy="486" rx="410" ry="64" fill="#f6dca4"/><ellipse cx="430" cy="486" rx="370" ry="52" fill="none" stroke="${CLAY}" stroke-width="5"/>${plant(800, 440, 1.5)}${asleep ? '' : `<circle cx="330" cy="240" r="210" fill="url(#g${u})"/>`}${asleep ? '<rect y="-1400" width="860" height="1960" fill="#b9a68a" opacity=".42"/>' : ''}`);
  const dog = parse(view, `<ellipse cx="642" cy="497" rx="96" ry="9" fill="#8a4a2a" opacity=".2"/><image class="sc-breathe" href="${ART}/dog_rest.webp" x="540" y="390" width="205" height="110"/>`);
  const f = `s${++count}`;
  const voice = asleep ? '' : `<g class="sc-voice" fill="none" stroke="${PAPER}" stroke-width="5" stroke-linecap="round"><path d="M342 172q-11 19 0 38"/><path d="M326 160q-19 31 0 62"/><path d="M310 148q-27 43 0 86"/></g>`;
  const person = parse(view, `<defs><linearGradient id="f${f}"><stop offset=".86" stop-color="#fff"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient><mask id="m${f}" maskUnits="userSpaceOnUse" x="262" y="126" width="305" height="371"><rect x="262" y="126" width="305" height="371" fill="url(#f${f})"/></mask></defs>${voice}<image class="sc-rock" href="${ART}/grandma.webp" x="262" y="126" width="305" height="371" mask="url(#m${f})"/>`);
  return [layer(0, back), layer(6, dog), layer(12, person)];
}

// ---------------------------------------------------------------- page headings
const HEADS = {
  home: (u) => `<g filter="url(#w${u})"><path d="M300 210V110L420 40L540 110V210Z" fill="#e9d3a1"/><path d="M280 116L420 26L560 116Z" fill="${CLAY}"/></g><rect x="396" y="130" width="48" height="66" rx="22" fill="${BROWN}"/><rect x="330" y="126" width="40" height="38" fill="${MARIGOLD}"/><rect x="470" y="126" width="40" height="38" fill="${MARIGOLD}"/>${plant(262, 198)}`,
  people: () => [[1, 120, 78, 1.2], [0, 230, 50, 1.5], [2, 370, 66, 1.32]].map(([k, x, y, s]) => `<g transform="translate(${x} ${y}) scale(${s})">${face(k)}</g>`).join(''),
  diary: (u) => `<circle cx="470" cy="92" r="52" fill="#fff3c9"/><g filter="url(#w${u})"><path d="M0 200V150Q120 90 240 140T460 130T660 110V200Z" fill="${CLAY}"/><path d="M0 200V176Q160 140 320 170T660 156V200Z" fill="${LEAF}"/></g>`,
  settings: (u) => `<g filter="url(#w${u})"><rect x="300" y="70" width="250" height="140" rx="10" fill="#d9a06c"/></g>${plant(500, 72, 0.6)}<path d="M340 70h70v-36h-70Z" fill="${CLAY}"/><path d="M352 34v-12M398 34v-12" stroke="${BROWN}" stroke-width="5" stroke-linecap="round"/><g fill="#fbe9c6"><rect x="322" y="94" width="206" height="36" rx="6"/><rect x="322" y="142" width="206" height="36" rx="6"/></g><g fill="${BROWN}"><circle cx="425" cy="112" r="5"/><circle cx="425" cy="160" r="5"/></g>`,
};
const SKIN = [['#d79a73', '#3b2a20', CLAY], ['#b97a52', '#2b1d16', '#7b8a5a'], ['#e3b48f', '#8a857c', '#e09b3e']];
function face(k) {
  const [skin, hair, top] = SKIN[k];
  return `${k % 2 ? '' : `<path d="M22 50q-4 30 2 44h52q6-14 2-44Z" fill="${hair}"/>`}<path d="M14 104q4-32 36-32t36 32Z" fill="${top}"/><rect x="42" y="60" width="16" height="18" rx="7" fill="${skin}"/><circle cx="50" cy="46" r="21" fill="${skin}"/><path d="M27 48q-3-32 23-32t23 32q-6-16-20-18-14 2-26 18Z" fill="${hair}"/><path d="M43 54q7 6 14 0" fill="none" stroke="${hair}" stroke-width="2.6" stroke-linecap="round"/><circle cx="42" cy="46" r="2" fill="${hair}"/><circle cx="58" cy="46" r="2" fill="${hair}"/>`;
}
export function headArt(kind) {
  if (!HEADS[kind]) return null;
  const u = `s${++count}`;
  return parse('viewBox="0 0 640 196" preserveAspectRatio="xMaxYMax slice" aria-hidden="true"', `<defs>${paint(u)}</defs>${HEADS[kind](u)}`);
}

// ---------------------------------------------------------------- small pictures for the day
const TILES = {
  pill: `<rect x="28" y="30" width="84" height="66" rx="9" fill="${PAPER}"/>${[48, 70, 92].map((x) => [50, 76].map((y) => `<circle cx="${x}" cy="${y}" r="8" fill="${CLAY}"/>`).join('')).join('')}`,
  chair: `<path d="M34 24V96M34 62H74V96M34 24H42V62" fill="none" stroke="${BROWN}" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"/><path d="M92 82h22m-8-8 8 8-8 8" fill="none" stroke="#fff" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>`,
  money: `<rect x="22" y="34" width="96" height="54" rx="6" fill="${PAPER}"/><circle cx="70" cy="61" r="16" fill="#f0c9ae"/><path d="M63 53h15M63 59h15M66 53q9 0 9 5t-10 5l9 8" fill="none" stroke="${BROWN}" stroke-width="2.4" stroke-linecap="round"/>`,
  face: `<path d="M34 104q4-34 36-34t36 34Z" fill="${CLAY}"/><circle cx="70" cy="48" r="22" fill="#d79a73"/><path d="M46 52q-2-34 24-34t24 34q-8-18-24-18t-24 18Z" fill="${BROWN}"/><path d="M63 54q7 6 14 0" fill="none" stroke="${BROWN}" stroke-width="3" stroke-linecap="round"/>`,
  note: `<rect x="22" y="28" width="96" height="62" rx="6" fill="${PAPER}"/><path d="M36 46H102M36 60H92M36 74H70" stroke="${BROWN}" stroke-width="4" stroke-linecap="round"/>`,
  bell: `<path d="M44 78V56a26 26 0 0 1 52 0v22l8 10H36Z" fill="${PAPER}"/><path d="M60 94a10 10 0 0 0 20 0" fill="none" stroke="${PAPER}" stroke-width="6" stroke-linecap="round"/>`,
};
export function tile(kind, small = false) {
  const k = TILES[kind] ? kind : 'note';
  return parse(`viewBox="0 0 140 112" aria-hidden="true" class="tile-art vig-${k}${small ? ' small' : ''}"`, TILES[k]);
}

// ---------------------------------------------------------------- around them
// items: [{ side: -1 | 0 | 1, reach: 0 | 1 | 2, name, note }], at most one a side
export function dial(items, label) {
  const COLOURS = ['#8a5a3c', CLAY, '#66753f'];
  const svg = parse('viewBox="-20 14 460 272" role="img" class="dial"', `${[[212, '#fbe9c6'], [146, '#f8d68c'], [80, MARIGOLD]].map(([r, c]) => `<path d="M${210 - r} 238a${r} ${r} 0 0 1 ${2 * r} 0Z" fill="${c}"/>`).join('')}
<circle class="ping" cx="210" cy="238" r="17" fill="${CLAY}" opacity=".5"/><circle cx="210" cy="238" r="17" fill="${BROWN}"/><path d="M210 210l9 14h-18Z" fill="${BROWN}"/><text x="210" y="276" text-anchor="middle">them, facing ahead</text>`);
  svg.setAttribute('aria-label', label);
  for (const it of items) {
    const x = 210 + it.side * [104, 122, 132][it.reach];
    const y = it.side ? [184, 146, 108][it.reach] : [150, 100, 54][it.reach];
    const g = parse('', `<g><circle cx="${x}" cy="${y}" r="11" fill="${COLOURS[it.side + 1]}" stroke="${PAPER}" stroke-width="3"/><text class="name" x="${x}" y="${y + 29}" text-anchor="middle"/><text x="${x}" y="${y + 46}" text-anchor="middle"/></g>`).firstChild;
    g.children[1].textContent = it.name.length > 15 ? `${it.name.slice(0, 14)}…` : it.name;
    g.children[2].textContent = it.note;
    svg.append(g);
  }
  return svg;
}

export function voiceMark(moving) {
  return parse(`viewBox="0 0 34 24" width="34" height="24" aria-hidden="true" class="voice${moving ? ' on' : ''}"`,
    '<path d="M3 9v6"/><path d="M10 4v16"/><path d="M17 8v8"/><path d="M24 2v20"/><path d="M31 9v6"/>');
}
