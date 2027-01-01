// Home: the 3D house, the map editor, and what the camera sees. The house and the editor are
// one page that changes tools, so undo and unsaved work carry over between them.
import { h, mount, pageHead } from '../ui.js';
import { headArt } from '../scenes.js';
import homemap from './homemap.js';
import things from './things.js';

const TABS = [['', 'House map'], ['edit', 'Change the map'], ['things', 'Camera and things']];
const WORDS = {
  '': ['The house, as Sense knows it', 'Sense uses this map for directions and for finding things.'],
  edit: ['Change the map', 'Drag rooms, walls, doors and things until the plan matches the house.'],
  things: ['Camera and things', 'What Sense sees now, and where it last saw everything else.'],
};

export default function home(el, app) {
  const links = TABS.map(([id, label]) => h('a', { href: `#/home${id ? `/${id}` : ''}` }, label));
  const head = pageHead({ tone: 'home', heading: '', sub: '', art: headArt('home'),
    extra: h('nav', { class: 'subnav', 'aria-label': 'Home pages' }, links) });
  const body = h('div', { class: 'page-body' });
  let view = null;
  let kind = null;
  mount(el, head.el, body);

  function go(sub) {
    const tab = WORDS[sub] ? sub : '';
    head.set(...WORDS[tab]);
    links.forEach((a, i) => { if (TABS[i][0] === tab) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current'); });
    const next = tab === 'things' ? 'things' : 'map';
    if (next !== kind) {
      if (view) view.stop();
      kind = next;
      body.replaceChildren();
      view = kind === 'things' ? things(body) : homemap(body, tab === 'edit' ? 'edit' : 'view');
    } else if (kind === 'map') view.setMode(tab === 'edit' ? 'edit' : 'view');
  }

  go(app.sub);
  return { go, stop() { view.stop(); } };
}
