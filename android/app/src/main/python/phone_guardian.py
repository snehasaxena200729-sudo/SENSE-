"""The guardian page's card "Where things are kept", on its tab Camera and things.

The guardian writes "keys", "on the TV cabinet". SENSE reads the same table (phone_home.Learned), so the user can ask
"where are my keys" a moment later. What the user told SENSE is in the list as well. The page's own files stay as they
are: this adds two addresses to portal/server.py and puts its card in front of the view things.js.
"""
import os
import re

import phone_home

_PLACE = re.compile(r"^(?:on|in|under|behind|beside|near|next to|inside|at|by|below|above|over|between)\b", re.I)


def _text(value, most):
    return "".join(c for c in " ".join(str(value or "").split()) if c.isprintable())[:most + 1]


def kept(ctx):
    rows = phone_home.Learned(ctx.conn).spots(kind="told")
    return {"kept": [{"id": r[0], "name": r[1], "where": r[7], "at": r[6]} for r in sorted(rows, key=lambda r: -r[6])]}


def keep(ctx):
    """{name: "the keys", where: "TV cabinet"}"""
    from portal import api
    name, where = _text(ctx.body.get("name"), 40), _text(ctx.body.get("where"), 80)
    name = phone_home.bare(phone_home.plain(name))
    if not name or len(name) > 40:
        raise api.ApiError("Write the name of the thing, for example: keys.")
    where = where.strip(" .,")
    if not where or len(where) > 80:
        raise api.ApiError("Write where it is, for example: on the TV cabinet.")
    where = where[0].lower() + where[1:] if where[:2] != "TV" else where
    if not _PLACE.match(where):
        where = "on " + (where if re.match(r"(?:the|my|your|a|an) ", where) else "the " + where)
    where = re.sub(r"\btv\b", "TV", re.sub(r"\b(?:my|his|her|their)\b", "your", where), flags=re.I)
    phone_home.Learned(ctx.conn).told(name, where, None, ctx.now)
    return kept(ctx)


def forget(ctx, spot):
    phone_home.Learned(ctx.conn).untold(spot)
    return kept(ctx)


def add_to(guardian, folder):
    """guardian: what portal.server.make_server() returned."""
    from portal import server
    if not any(r.regex.pattern == "^/api/kept$" for r in server.ROUTES):
        server.ROUTES += [server.Route("GET", r"/api/kept", lambda c, m: kept(c)),
                          server.Route("POST", r"/api/kept", lambda c, m: keep(c)),
                          server.Route("POST", r"/api/kept/(\d+)/delete", lambda c, m: forget(c, int(m.group(1))))]
    files = guardian.RequestHandlerClass.static
    view = "/static/js/views/things.js"
    if view in files:
        card = os.path.join(folder, "things_kept.js")
        with open(card, "w", encoding="utf-8") as f:
            f.write(CARD)
        files["/static/js/views/things_seen.js"], files[view] = files[view], card


CARD = """// Where things are kept, above the page of the things the camera saw.
import * as api from '../api.js';
import { h, icon, redraw, mount, empty, section, ago, title, toast } from '../ui.js';
import seen from './things_seen.js';

export default function things(el) {
  const list = h('div'), rest = h('div');
  const name = h('input', { class: 'input', id: 'kept-name', maxlength: '40', placeholder: 'keys', required: true, autocomplete: 'off' });
  const where = h('input', { class: 'input', id: 'kept-where', maxlength: '80', placeholder: 'on the TV cabinet', required: true, autocomplete: 'off' });
  let stopped = false, last = '';

  function draw(d) {
    if (stopped || JSON.stringify(d) === last) return;
    last = JSON.stringify(d);
    redraw(list, d.kept.length ? h('div', { class: 'list' }, d.kept.map((k) => h('div', { class: 'list-item' },
      h('div', { class: 'main-text' }, h('div', { class: 'title' }, title(k.name)), h('div', { class: 'meta' }, `${k.where}, told ${ago(k.at)}`)),
      h('button', { class: 'btn sm', type: 'button', 'aria-label': `Remove ${k.name}`, onclick: () => send(`/api/kept/${k.id}/delete`, {}, 'Removed.') }, 'Remove'))))
      : empty('Nothing yet', 'Tell Sense where you put something, and it can answer “Where are my keys?”'));
  }
  async function send(url, body, done) {
    try { draw(await api.post(url, body)); toast(done, 'ok'); return true; } catch (e) { toast(e.message, 'error'); return false; }
  }
  async function load() {
    try { draw(await api.get('/api/kept')); } catch (e) { if (!last && !stopped) mount(list, h('p', { class: 'muted' }, e.message)); }
  }
  const form = h('form', { class: 'stack', onsubmit: async (e) => {
    e.preventDefault();
    if (await send('/api/kept', { name: name.value, where: where.value }, 'Sense will remember it.')) { name.value = ''; where.value = ''; name.focus(); }
  } },
  h('div', { class: 'field' }, h('label', { for: 'kept-name' }, 'Thing'), name),
  h('div', { class: 'field' }, h('label', { for: 'kept-where' }, 'Where it is'), where),
  h('button', { class: 'btn primary', type: 'submit' }, icon('check', 'sm'), 'Remember'));

  mount(el, h('div', { class: 'floor' }, section('Where things are kept', 'Sense tells it when asked, and can lead the way there',
    h('div', { class: 'stack' }, form, list), null, 'home sage')), rest);
  load();
  const often = setInterval(load, 5000);
  const other = seen(rest);
  return { stop() { stopped = true; clearInterval(often); other.stop(); } };
}
"""
