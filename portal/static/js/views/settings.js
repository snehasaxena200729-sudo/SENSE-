// Settings: how Sense speaks, where emergency alerts go, payments, privacy and the
// guardian's own account.
import * as api from '../api.js';
import { h, icon, mount, pageHead, loading, errorState, section, row, badge, toast, title } from '../ui.js';
import { headArt } from '../scenes.js';
import { many } from '../words.js';
import { arrive } from '../motion.js';

export default function settings(el) {
  const body = h('div', { class: 'page-body' }, loading());
  let first = true;
  mount(el, pageHead({ tone: 'settings', heading: 'Settings', sub: 'How Sense speaks, who it alerts, and what it keeps.', art: headArt('settings') }).el, body);

  async function load() {
    let s;
    try { s = await api.get('/api/settings'); } catch (e) { mount(body, errorState(e.message, load)); return; }
    const rows = [
      row(speechCard(s), privacyCard(s)),
      notificationsCard(s.sos),
      trustedCard(),
      row(upiCard(), accountCard(s))];
    mount(body, rows);
    if (first) arrive(rows);
    first = false;
  }

  // ---------------------------------------------------------------- UPI phone (upi/ package)
  function upiCard() {
    const box = h('div', { class: 'stack' }, h('p', { class: 'muted' }, 'Loading…'));
    let links = null;
    let qr = null;
    async function refresh() {
      let st;
      try { st = await api.get('/api/upi/phone'); } catch (e) { mount(box, h('p', { class: 'muted small' }, e.message)); return; }
      const state = st.linked
        ? badge(st.online ? 'Open on the phone now' : (st.last_seen ? 'Linked, not open now' : 'Linked, not opened yet'), st.online ? 'ok' : '')
        : badge('No phone linked', '');
      const linkList = links ? h('div', { class: 'stack' },
        h('div', { class: 'notice' },
          'Point their phone’s camera at this code, or open the link there on the same Wi-Fi. Then add the page to the home screen. The code is shown only once. Keep it private: anyone who has it can see the payments Sense scanned.'),
        qr ? h('img', { class: 'qr', src: qr, width: 196, height: 196, alt: 'QR code that opens the payment page on their phone' }) : null,
        ...links.map((l) => h('div', { class: 'mono small break' }, l))) : null;
      mount(box,
        h('div', { class: 'row between' }, h('strong', {}, 'Their phone'), state),
        h('p', { class: 'muted small' }, 'When they say “scan the QR code”, Sense reads out the shop, UPI ID and amount, and puts the payment on their phone. They open it in their own UPI app, check the name and enter the PIN themselves. Sense never sends money.'),
        linkList,
        h('div', { class: 'row' },
          h('button', { class: 'btn', type: 'button', onclick: makeLink }, st.linked ? 'Make a new phone link' : 'Link a phone'),
          st.linked ? h('button', { class: 'btn ghost', type: 'button', onclick: unlink }, 'Unlink phone') : null),
        h('p', { class: 'muted small' }, 'To hear “250 rupees paid to Sharma Stores” after paying, set an SMS-forwarding app (Android) or a Shortcut (iPhone) to send bank messages to the phone link followed by ',
          h('span', { class: 'mono' }, '/message'), '. Sense keeps only the amount and name, for a week. The steps are in docs/UPI_PAYMENTS.md.'));
    }
    async function makeLink() {
      try { const r = await api.post('/api/upi/phone/new', {}); links = r.links; qr = r.qr; toast('New link ready. The old one no longer works.', 'ok'); refresh(); }
      catch (e) { toast(e.message, 'error'); }
    }
    async function unlink() {
      try { await api.post('/api/upi/phone/remove', {}); links = null; qr = null; toast('Phone unlinked.', 'ok'); refresh(); }
      catch (e) { toast(e.message, 'error'); }
    }
    refresh();
    return section('Payments on their phone', null, box, null, 'phone marigold');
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

  // ---------------------------------------------------------------- account
  function accountCard(s) {
    const cur = h('input', { class: 'input', id: 'pw-cur', type: 'password', autocomplete: 'current-password' });
    const nw = h('input', { class: 'input', id: 'pw-new', type: 'password', autocomplete: 'new-password' });
    const nw2 = h('input', { class: 'input', id: 'pw-new2', type: 'password', autocomplete: 'new-password' });
    const btn = h('button', { class: 'btn', type: 'submit' }, 'Change password');
    async function submit(e) {
      e.preventDefault();
      if (nw.value !== nw2.value) { toast('The two new passwords are different.', 'error'); return; }
      btn.disabled = true;
      try {
        const r = await api.post('/api/account/password', { current_password: cur.value, new_password: nw.value });
        api.setCsrf(r.csrf);
        toast('Password changed. Other devices were signed out.', 'ok');
        cur.value = nw.value = nw2.value = '';
      } catch (ex) { toast(ex.message, 'error'); } finally { btn.disabled = false; }
    }
    return section('Your account', `Signed in as ${s.username}`, h('form', { class: 'stack', onsubmit: submit },
      h('div', { class: 'field' }, h('label', { for: 'pw-cur' }, 'Current password'), cur),
      h('div', { class: 'grid cols-2' },
        h('div', { class: 'field' }, h('label', { for: 'pw-new' }, 'New password'), nw),
        h('div', { class: 'field' }, h('label', { for: 'pw-new2' }, 'New password again'), nw2)),
      h('div', { class: 'help muted small' }, 'At least 10 characters.'),
      h('div', { class: 'row' }, btn),
      h('p', { class: 'muted small' }, 'You are signed out after 2 hours without use, or 12 hours at most. Five wrong passwords lock sign-in for 15 minutes. To add another guardian, run ',
        h('span', { class: 'mono' }, 'python -m portal.auth set-password <name>'), ' on the Sense computer.')), null, 'users blush');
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
        h('div', { class: 'help' }, 'Starts with the next thing Sense says.')),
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

  // ---------------------------------------------------------------- notifications
  function notificationsCard(cfg) {
    const token = h('input', { class: 'input', id: 'tg-token', type: 'password', autocomplete: 'off', spellcheck: 'false',
      placeholder: cfg.telegram.token_set ? 'Saved. Type to replace it.' : '123456789:ABC…' });
    const chat = h('input', { class: 'input', id: 'tg-chat', inputmode: 'numeric', autocomplete: 'off',
      placeholder: cfg.telegram.chat_id ? `Saved (${cfg.telegram.chat_id}). Type to replace.` : 'e.g. 123456789' });
    const sid = h('input', { class: 'input', id: 'tw-sid', autocomplete: 'off', placeholder: cfg.sms.account_set ? 'Saved' : 'AC…' });
    const tok = h('input', { class: 'input', id: 'tw-tok', type: 'password', autocomplete: 'off', placeholder: cfg.sms.token_set ? 'Saved' : '' });
    const from = h('input', { class: 'input', id: 'tw-from', autocomplete: 'off', placeholder: cfg.sms.from ? `Saved (${cfg.sms.from})` : '+1…' });
    const to = h('input', { class: 'input', id: 'tw-to', autocomplete: 'off', placeholder: cfg.sms.to ? `Saved (${cfg.sms.to})` : '+91…' });
    const envNote = (cfg.telegram.from_environment || cfg.sms.from_environment)
      ? h('div', { class: 'notice' }, 'Some of these are set in environment variables on the Sense computer. Those win over what you save here.') : null;

    async function save(fields, form) {
      const body = {};
      for (const [k, input] of Object.entries(fields)) if (input.value.trim()) body[k] = input.value.trim();
      if (!Object.keys(body).length) { toast('Nothing to save: fill in at least one field.', 'error'); return; }
      try { await api.post('/api/sos/config', body); toast('Saved.', 'ok'); load(); }
      catch (e) { toast(e.message, 'error'); }
    }
    async function clearAll(keys) {
      const body = Object.fromEntries(keys.map((k) => [k, '']));
      try { await api.post('/api/sos/config', body); toast('Removed.', 'ok'); load(); } catch (e) { toast(e.message, 'error'); }
    }
    async function test() {
      try {
        const r = await api.post('/api/sos/test');
        const parts = Object.entries(r.results).map(([k, v]) => `${k}: ${v.ok ? 'delivered' : v.message}`);
        toast(`Test ${r.ok ? 'sent' : 'failed'} (${parts.join(', ')}).`, r.ok ? 'ok' : 'error');
      } catch (e) { toast(e.message, 'error'); }
    }

    const tg = h('form', { class: 'stack', onsubmit: (e) => { e.preventDefault(); save({ telegram_bot_token: token, telegram_chat_id: chat }); } },
      h('div', { class: 'row' }, h('h3', {}, 'Telegram'), cfg.telegram.ready ? badge('Ready', 'ok') : badge('Not set up', 'amber')),
      h('ol', { class: 'muted small' },
        h('li', {}, 'In Telegram, talk to @BotFather, send /newbot and copy the bot token.'),
        h('li', {}, 'Open your new bot and press Start (send it any message).'),
        h('li', {}, 'Find your chat id, e.g. by messaging @userinfobot, and paste it below.')),
      h('div', { class: 'grid cols-2' },
        h('div', { class: 'field' }, h('label', { for: 'tg-token' }, 'Bot token'), token),
        h('div', { class: 'field' }, h('label', { for: 'tg-chat' }, 'Your chat id'), chat)),
      h('div', { class: 'row' }, h('button', { class: 'btn primary', type: 'submit' }, 'Save Telegram'),
        h('button', { class: 'btn', type: 'button', disabled: !cfg.any_ready, onclick: test }, icon('send', 'sm'), 'Send a test'),
        cfg.telegram.token_set ? h('button', { class: 'btn ghost', type: 'button', onclick: () => clearAll(['telegram_bot_token', 'telegram_chat_id']) }, 'Remove') : null));
    const sms = h('form', { class: 'stack', onsubmit: (e) => { e.preventDefault(); save({ twilio_account_sid: sid, twilio_auth_token: tok, twilio_from: from, twilio_to: to }); } },
      h('div', { class: 'row' }, h('h3', {}, 'SMS, through Twilio (optional)'), cfg.sms.ready ? badge('Ready', 'ok') : badge('Off', '')),
      h('p', { class: 'muted small' }, 'A text message as well, for when the internet is down on your phone. You need a Twilio account, which charges for each message.'),
      h('div', { class: 'grid cols-2' },
        h('div', { class: 'field' }, h('label', { for: 'tw-sid' }, 'Account SID'), sid),
        h('div', { class: 'field' }, h('label', { for: 'tw-tok' }, 'Auth token'), tok),
        h('div', { class: 'field' }, h('label', { for: 'tw-from' }, 'From number'), from),
        h('div', { class: 'field' }, h('label', { for: 'tw-to' }, 'Your phone number'), to)),
      h('div', { class: 'row' }, h('button', { class: 'btn', type: 'submit' }, 'Save SMS'),
        cfg.sms.account_set ? h('button', { class: 'btn ghost', type: 'button', onclick: () => clearAll(['twilio_account_sid', 'twilio_auth_token', 'twilio_from', 'twilio_to']) }, 'Remove') : null));
    return section('Emergency alerts', 'Where you hear about an SOS', h('div', { class: 'stack' },
      h('p', { class: 'muted' }, 'In an emergency, Sense sends one message and one photo to these contacts. Nothing else leaves the house. What you save here stays on the Sense computer.'),
      envNote, h('div', { class: 'halves' }, tg, sms)), null, 'bell rose');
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
      h('p', { class: 'muted small' }, 'Recognising faces and things happens on the Sense computer, without the internet. A person’s photos are deleted when you remove them.')), null, 'shield sage');
  }

  load();
  return { stop() {} };
}
