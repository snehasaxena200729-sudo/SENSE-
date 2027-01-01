// Settings: how Sense speaks, privacy, and the people and shops they pay.
import * as api from '../api.js';
import { h, icon, mount, pageHead, loading, errorState, section, row, badge, toast, title } from '../ui.js';
import { headArt } from '../scenes.js';
import { many } from '../words.js';
import { arrive } from '../motion.js';

export default function settings(el) {
  const body = h('div', { class: 'page-body' }, loading());
  let first = true;
  mount(el, pageHead({ tone: 'settings', heading: 'Settings', sub: 'How Sense speaks, what it keeps, and who they pay.', art: headArt('settings') }).el, body);

  async function load() {
    let s;
    try { s = await api.get('/api/settings'); } catch (e) { mount(body, errorState(e.message, load)); return; }
    const rows = [
      row(speechCard(s), privacyCard(s)),
      trustedCard()];
    mount(body, rows);
    if (first) arrive(rows);
    first = false;
  }

  // ---------------------------------------------------------------- UPI scam guard (upi/guard.py)
  function trustedCard() {
    const box = h('div', { class: 'stack' }, h('p', { class: 'muted' }, 'Loading…'));
    const label = h('input', { class: 'input', id: 'tp-label', autocomplete: 'off', maxlength: 40, placeholder: 'Mom, Sharma Stores, milkman…' });
    const vpa = h('input', { class: 'input', id: 'tp-vpa', autocomplete: 'off', spellcheck: 'false', maxlength: 120, placeholder: 'name@bank' });
    const phone = h('input', { class: 'input', id: 'tp-phone', autocomplete: 'off', inputmode: 'tel', maxlength: 20, placeholder: '98765 43210' });
    const bank = h('input', { class: 'input', id: 'tp-name', autocomplete: 'off', maxlength: 60, placeholder: 'As the UPI app shows it (optional)' });
    async function refresh() {
      let r;
      try { r = await api.get('/api/upi/trusted'); } catch (e) { mount(box, h('p', { class: 'muted small' }, e.message)); return; }
      const rows = r.trusted.length ? h('div', { class: 'list' },
        r.trusted.map((t) => h('div', { class: 'list-item' },
          h('div', { class: 'main-text' }, h('div', { class: 'title' }, t.label),
            h('div', { class: 'meta break' }, [t.vpa || t.phone, t.payee_name, t.times_paid ? `paid ${many(t.times_paid, 'time')}` : null,
              t.source === 'voice' ? 'added by voice' : null].filter(Boolean).join(', '))),
          h('button', { class: 'btn ghost', type: 'button', 'aria-label': `Remove ${t.label}`, onclick: () => remove(t.id) }, 'Remove'))))
        : h('p', { class: 'muted small' }, 'Nobody added yet.');
      mount(box, h('div', { class: 'halves' }, h('div', { class: 'stack' },
        h('p', { class: 'muted small' }, 'Sense checks every QR code against this list and past payments. It warns out loud about fake stickers, “refund” or “prize” codes, odd amounts and paying twice. A code that looks like a scam stays off the phone until they say “send it anyway”.'),
        h('p', { class: 'muted small' }, 'By voice: “Pay Mom 500”, or “Trust this shop” after a scan.'),
        rows),
        h('form', { class: 'stack', onsubmit: add }, h('h3', {}, 'Add someone'),
          h('div', { class: 'grid cols-2' },
            h('div', { class: 'field' }, h('label', { for: 'tp-label' }, 'The name they say'), label),
            h('div', { class: 'field' }, h('label', { for: 'tp-vpa' }, 'UPI ID'), vpa),
            h('div', { class: 'field' }, h('label', { for: 'tp-phone' }, 'or phone number'), phone),
            h('div', { class: 'field' }, h('label', { for: 'tp-name' }, 'Name on their account'), bank)),
          h('div', { class: 'row' }, h('button', { class: 'btn', type: 'submit' }, 'Add to the list')))));
    }
    async function add(ev) {
      ev.preventDefault();
      try {
        await api.post('/api/upi/trusted', { label: label.value, vpa: vpa.value, phone: phone.value, payee_name: bank.value });
        toast(`${label.value} added.`, 'ok');
        label.value = vpa.value = phone.value = bank.value = '';
        refresh();
      } catch (e) { toast(e.message, 'error'); }
    }
    async function remove(id) {
      try { await api.post('/api/upi/trusted/remove', { id }); toast('Removed.', 'ok'); refresh(); }
      catch (e) { toast(e.message, 'error'); }
    }
    refresh();
    return section('People and shops they pay', 'So Sense can spot a fake code', box, null, 'shield sage');
  }

  // ---------------------------------------------------------------- speech
  function speechCard(s) {
    const seg = h('div', { class: 'segmented', role: 'group', 'aria-label': 'Speech speed' }, ['slow', 'normal', 'fast'].map((m) =>
      h('button', { 'aria-pressed': String(s.speech_mode === m), onclick: () => setSpeed(m) }, title(m))));
    const langNames = { english: 'English', hindi: 'हिंदी Hindi', hinglish: 'Hinglish' };
    const lang = h('div', { class: 'segmented', role: 'group', 'aria-label': 'Language' }, (s.voice_languages || ['english', 'hindi', 'hinglish']).map((l) =>
      h('button', { 'aria-pressed': String((s.voice_language || 'english') === l), onclick: () => setLanguage(l) }, langNames[l] || title(l))));
    return section('How Sense speaks', null, h('div', { class: 'stack' },
      h('div', { class: 'field' }, h('strong', {}, 'Speed'), seg,
        h('div', { class: 'help' }, 'In a real home, this starts with the next thing Sense says.')),
      h('div', { class: 'field' }, h('strong', {}, 'Language'), lang,
        h('div', { class: 'help' }, 'They can also say “Hindi mode” or “English mode”. Hindi needs a Hindi voice on the Sense computer. Anything Sense can’t say in Hindi, some safety warnings included, is said in English.')),
      h('div', { class: 'field' }, h('strong', {}, 'How much it talks'), h('div', {}, badge({ quiet: 'Quiet', normal: 'Normal', verbose: 'Talkative' }[s.alert_level] || title(s.alert_level))),
        h('div', { class: 'help' }, 'Changed by voice: “Be quiet”, “Normal mode” or “Talk more”. Safety warnings are always spoken.'))), null, 'volume marigold');
  }

  async function setSpeed(mode) {
    try { await api.post('/api/settings/speed', { mode }); toast(`Sense now speaks at ${mode} speed.`, 'ok'); load(); }
    catch (e) { toast(e.message, 'error'); }
  }

  async function setLanguage(language) {
    try { await api.post('/api/settings/language', { language }); toast(`Sense now speaks ${title(language)}.`, 'ok'); load(); }
    catch (e) { toast(e.message, 'error'); }
  }

  // ---------------------------------------------------------------- privacy
  function privacyCard(s) {
    const sw = h('button', { class: 'switch', role: 'switch', 'aria-checked': String(s.live_view_enabled), 'aria-label': 'Live camera picture',
      onclick: async () => {
        const on = !s.live_view_enabled;
        sw.setAttribute('aria-checked', String(on));
        try { await api.post('/api/settings/privacy', { live_view_enabled: on }); s.live_view_enabled = on; toast(on ? 'The camera picture is on.' : 'The camera picture is off.', 'ok'); }
        catch (e) { sw.setAttribute('aria-checked', String(!on)); toast(e.message, 'error'); }
      } });
    const p = s.privacy.photos;
    return section('Privacy', null, h('div', { class: 'stack' },
      h('div', { class: 'row between nowrap' }, h('div', {}, h('strong', {}, 'Live camera picture'),
        h('div', { class: 'muted small' }, 'When on, you can see one small picture a second here. Turning it off deletes it.')), sw),
      h('dl', { class: 'kv' },
        h('div', {}, h('dt', {}, 'Photos of visitors'), h('dd', {}, String(p.unknown_faces))),
        h('div', {}, h('dt', {}, 'Photos from emergencies'), h('dd', {}, String(p.sos_snapshots))),
        h('div', {}, h('dt', {}, 'Kept on'), h('dd', {}, s.privacy.stored_on))),
      h('p', { class: 'muted small' }, 'In a real home, faces and things are recognised on the Sense computer, without the internet. This demo has no photos, only drawings.')), null, 'shield sage');
  }

  load();
  return { stop() {} };
}
