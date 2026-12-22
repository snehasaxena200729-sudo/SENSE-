// Settings: guardian account, notifications (Telegram / SMS), privacy, and
// SENSE's speech settings.
import * as api from '../api.js';
import { h, icon, mount, loading, errorState, card, badge, toast, title } from '../ui.js';

export default function settings(el) {
  mount(el, loading());

  async function load() {
    let s;
    try { s = await api.get('/api/settings'); } catch (e) { mount(el, errorState(e.message, load)); return; }
    mount(el, h('div', { class: 'stack' },
      h('div', { class: 'grid cols-2' }, accountCard(s), speechCard(s)),
      notificationsCard(s.sos),
      upiCard(),
      trustedCard(),
      privacyCard(s)));
  }

  // ---------------------------------------------------------------- UPI phone (upi/ package)
  function upiCard() {
    const body = h('div', { class: 'stack' }, h('p', { class: 'muted small' }, 'Loading…'));
    let links = null;
    let qr = null;
    async function refresh() {
      let st;
      try { st = await api.get('/api/upi/phone'); } catch (e) { mount(body, h('p', { class: 'muted small' }, e.message)); return; }
      const state = st.linked
        ? badge(st.online ? 'Phone page open now' : (st.last_seen ? 'Linked, page not open' : 'Linked, not opened yet'), st.online ? 'ok' : 'violet', true)
        : badge('No phone linked', '', true);
      const linkList = links ? h('div', { class: 'stack' },
        h('div', { class: 'notice info small' }, icon('shield', 'sm'), h('span', {},
          'Scan this code with the user’s phone camera, or open the link on it (same Wi-Fi), and add the page to the home screen. It is shown only now; anyone with it can see payments SENSE scanned, so keep it private.')),
        qr ? h('img', { src: qr, width: 180, height: 180, alt: 'QR code of the phone link. Scan it with the user’s phone camera.' }) : null,
        ...links.map((l) => h('div', { class: 'mono small break' }, l))) : null;
      mount(body,
        h('div', { class: 'row between' }, h('strong', {}, 'User’s phone'), state),
        h('p', { class: 'muted small' }, 'When the user says “scan the QR code”, SENSE reads the shop’s name, UPI ID and amount aloud and puts the payment on this phone page. One double-tap opens their own UPI app with everything filled in; they check the name and enter their PIN there. SENSE never sends money.'),
        linkList,
        h('div', { class: 'row' },
          h('button', { class: 'btn', type: 'button', onclick: makeLink }, st.linked ? 'Make a new phone link' : 'Link a phone'),
          st.linked ? h('button', { class: 'btn ghost', type: 'button', onclick: unlink }, 'Unlink phone') : null),
        h('p', { class: 'muted small' }, 'Payment messages: an SMS-forwarding app (Android) or a Shortcuts automation (iPhone) can post bank messages to the phone link + ',
          h('span', { class: 'mono' }, '/message'), ', and SENSE reads them aloud: “250 rupees paid to Sharma Stores. That matches the code you scanned.” Only the amount and name are kept, for a week. See docs/UPI_PAYMENTS.md.'));
    }
    async function makeLink() {
      try { const r = await api.post('/api/upi/phone/new', {}); links = r.links; qr = r.qr; toast('New phone link made. The old one no longer works.', 'ok'); refresh(); }
      catch (e) { toast(e.message, 'error'); }
    }
    async function unlink() {
      try { await api.post('/api/upi/phone/remove', {}); links = null; qr = null; toast('Phone unlinked.', 'ok'); refresh(); }
      catch (e) { toast(e.message, 'error'); }
    }
    refresh();
    return card('send', 'Phone for UPI payments', 'Hand scanned QR payments to the user’s phone', body);
  }

  // ---------------------------------------------------------------- UPI scam guard (upi/guard.py)
  function trustedCard() {
    const body = h('div', { class: 'stack' }, h('p', { class: 'muted small' }, 'Loading…'));
    const label = h('input', { class: 'input', id: 'tp-label', autocomplete: 'off', maxlength: 40, placeholder: 'Mom, Sharma Stores, milkman…' });
    const vpa = h('input', { class: 'input', id: 'tp-vpa', autocomplete: 'off', spellcheck: 'false', maxlength: 120, placeholder: 'name@bank' });
    const phone = h('input', { class: 'input', id: 'tp-phone', autocomplete: 'off', inputmode: 'tel', maxlength: 20, placeholder: '98765 43210' });
    const bank = h('input', { class: 'input', id: 'tp-name', autocomplete: 'off', maxlength: 60, placeholder: 'As the UPI app shows it (optional)' });
    async function refresh() {
      let r;
      try { r = await api.get('/api/upi/trusted'); } catch (e) { mount(body, h('p', { class: 'muted small' }, e.message)); return; }
      const rows = r.trusted.length ? h('ul', { class: 'stack', style: 'list-style:none;padding:0;margin:0' },
        ...r.trusted.map((t) => h('li', { class: 'row between' },
          h('span', {}, h('strong', {}, t.label), ' ',
            h('span', { class: 'mono small' }, t.vpa || t.phone), t.payee_name ? h('span', { class: 'muted small' }, ` · ${t.payee_name}`) : null,
            t.times_paid ? h('span', { class: 'muted small' }, ` · paid ${t.times_paid}×`) : null,
            t.source === 'voice' ? h('span', { class: 'muted small' }, ' · saved by voice') : null),
          h('button', { class: 'btn ghost', type: 'button', 'aria-label': `Remove ${t.label}`, onclick: () => remove(t.id) }, 'Remove'))))
        : h('p', { class: 'muted small' }, 'No trusted payees yet.');
      mount(body,
        h('p', { class: 'muted small' }, 'Before every QR payment SENSE checks the code against these people and shops and the payments it has seen. It warns aloud about a UPI ID that looks like one of them but isn’t (a fake sticker), their name on a different UPI ID, “refund”, “KYC” or “prize” codes, a bank’s name on a personal UPI ID, an unusual amount and paying twice. When it looks like a scam, SENSE does not send it to the phone until the user says “send it anyway”. The user can also say “pay Mom 500” and SENSE checks the code is Mom’s, or “trust this shop” after a scan.'),
        rows,
        h('form', { class: 'stack', onsubmit: add },
          h('div', { class: 'grid cols-2' },
            h('div', { class: 'field' }, h('label', { for: 'tp-label' }, 'Name the user says'), label),
            h('div', { class: 'field' }, h('label', { for: 'tp-vpa' }, 'UPI ID'), vpa),
            h('div', { class: 'field' }, h('label', { for: 'tp-phone' }, 'or phone number'), phone),
            h('div', { class: 'field' }, h('label', { for: 'tp-name' }, 'Name on their account'), bank)),
          h('div', { class: 'row' }, h('button', { class: 'btn', type: 'submit' }, 'Add trusted payee'))));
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
    return card('shield', 'Trusted payees (scam guard)', 'Family, friends and regular shops SENSE checks UPI codes against', body);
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
    return card('lock', 'Guardian account', `Signed in as ${s.username}`, h('form', { class: 'stack', onsubmit: submit },
      h('div', { class: 'field' }, h('label', { for: 'pw-cur' }, 'Current password'), cur),
      h('div', { class: 'field' }, h('label', { for: 'pw-new' }, 'New password'), nw, h('div', { class: 'help' }, 'At least 10 characters.')),
      h('div', { class: 'field' }, h('label', { for: 'pw-new2' }, 'New password again'), nw2),
      h('div', { class: 'row' }, btn),
      h('p', { class: 'muted small' }, 'Sessions end after 2 hours without use, or 12 hours at most. Five wrong passwords lock sign-in for 15 minutes. To add another guardian, run ',
        h('span', { class: 'mono' }, 'python -m portal.auth set-password <name>'), ' on the SENSE computer.')));
  }

  // ---------------------------------------------------------------- speech
  function speechCard(s) {
    const seg = h('div', { class: 'segmented', role: 'group', 'aria-label': 'Speech speed' }, ['slow', 'normal', 'fast'].map((m) =>
      h('button', { 'aria-pressed': String(s.speech_mode === m), onclick: () => setSpeed(m) }, title(m))));
    const langNames = { english: 'English', hindi: 'हिंदी Hindi', hinglish: 'Hinglish' };
    const lang = h('div', { class: 'segmented', role: 'group', 'aria-label': 'Language' }, (s.voice_languages || ['english', 'hindi', 'hinglish']).map((l) =>
      h('button', { 'aria-pressed': String((s.voice_language || 'english') === l), onclick: () => setLanguage(l) }, langNames[l] || title(l))));
    return card('volume', 'SENSE voice', 'How SENSE speaks to the user', h('div', { class: 'stack' },
      h('div', { class: 'field' }, h('label', {}, 'Speech speed'), seg,
        h('div', { class: 'help' }, 'Applied the next time SENSE speaks.')),
      h('div', { class: 'field' }, h('label', {}, 'Language'), lang,
        h('div', { class: 'help' }, 'The user can also say “Hindi mode” or “English mode”. Hindi needs the macOS voice Lekha; anything SENSE cannot say in Hindi, including any safety warning it has no translation for, is spoken in English.')),
      h('div', { class: 'field' }, h('label', {}, 'Alert level'), h('div', {}, badge(title(s.alert_level), 'violet')),
        h('div', { class: 'help' }, 'The user changes this by voice: “Be quiet”, “Normal mode”, “Talk more”. Safety warnings are always spoken.'))));
  }

  async function setSpeed(mode) {
    try { await api.post('/api/settings/speed', { mode }); toast(`Speech speed: ${mode}.`, 'ok'); load(); }
    catch (e) { toast(e.message, 'error'); }
  }

  async function setLanguage(language) {
    try { await api.post('/api/settings/language', { language }); toast(`Language: ${language}.`, 'ok'); load(); }
    catch (e) { toast(e.message, 'error'); }
  }

  // ---------------------------------------------------------------- notifications
  function notificationsCard(cfg) {
    const token = h('input', { class: 'input', id: 'tg-token', type: 'password', autocomplete: 'off', spellcheck: 'false',
      placeholder: cfg.telegram.token_set ? 'Saved (hidden). Type to replace.' : '123456789:ABC…' });
    const chat = h('input', { class: 'input', id: 'tg-chat', inputmode: 'numeric', autocomplete: 'off',
      placeholder: cfg.telegram.chat_id ? `Saved (${cfg.telegram.chat_id}). Type to replace.` : 'e.g. 123456789' });
    const sid = h('input', { class: 'input', id: 'tw-sid', autocomplete: 'off', placeholder: cfg.sms.account_set ? 'Saved (hidden)' : 'AC…' });
    const tok = h('input', { class: 'input', id: 'tw-tok', type: 'password', autocomplete: 'off', placeholder: cfg.sms.token_set ? 'Saved (hidden)' : '' });
    const from = h('input', { class: 'input', id: 'tw-from', autocomplete: 'off', placeholder: cfg.sms.from ? `Saved (${cfg.sms.from})` : '+1…' });
    const to = h('input', { class: 'input', id: 'tw-to', autocomplete: 'off', placeholder: cfg.sms.to ? `Saved (${cfg.sms.to})` : '+91…' });
    const envNote = (cfg.telegram.from_environment || cfg.sms.from_environment)
      ? h('div', { class: 'notice info small' }, icon('lock', 'sm'), h('span', {}, 'Some values come from environment variables on the SENSE computer; those take priority over what is saved here.')) : null;

    async function save(fields, form) {
      const body = {};
      for (const [k, input] of Object.entries(fields)) if (input.value.trim()) body[k] = input.value.trim();
      if (!Object.keys(body).length) { toast('Nothing to save: fill in at least one field.', 'error'); return; }
      try { await api.post('/api/sos/config', body); toast('Saved on the SENSE computer.', 'ok'); load(); }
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
      h('div', { class: 'row' }, h('h3', {}, 'Telegram'), cfg.telegram.ready ? badge('Ready', 'ok', true) : badge('Not set up', 'amber', true)),
      h('ol', { class: 'muted small' },
        h('li', {}, 'In Telegram, talk to @BotFather, send /newbot and copy the bot token.'),
        h('li', {}, 'Open your new bot and press Start (send it any message).'),
        h('li', {}, 'Find your chat id, e.g. by messaging @userinfobot, and paste it below.')),
      h('div', { class: 'grid cols-2' },
        h('div', { class: 'field' }, h('label', { for: 'tg-token' }, 'Bot token'), token),
        h('div', { class: 'field' }, h('label', { for: 'tg-chat' }, 'Your chat id'), chat)),
      h('div', { class: 'row' }, h('button', { class: 'btn primary', type: 'submit' }, 'Save Telegram'),
        h('button', { class: 'btn', type: 'button', disabled: !cfg.any_ready, onclick: test }, icon('send', 'sm'), 'Send test message'),
        cfg.telegram.token_set ? h('button', { class: 'btn ghost', type: 'button', onclick: () => clearAll(['telegram_bot_token', 'telegram_chat_id']) }, 'Remove') : null));
    const sms = h('form', { class: 'stack', onsubmit: (e) => { e.preventDefault(); save({ twilio_account_sid: sid, twilio_auth_token: tok, twilio_from: from, twilio_to: to }); } },
      h('div', { class: 'row' }, h('h3', {}, 'SMS (Twilio, optional)'), cfg.sms.ready ? badge('Ready', 'ok', true) : badge('Off', '', true)),
      h('div', { class: 'grid cols-2' },
        h('div', { class: 'field' }, h('label', { for: 'tw-sid' }, 'Account SID'), sid),
        h('div', { class: 'field' }, h('label', { for: 'tw-tok' }, 'Auth token'), tok),
        h('div', { class: 'field' }, h('label', { for: 'tw-from' }, 'From number'), from),
        h('div', { class: 'field' }, h('label', { for: 'tw-to' }, 'Guardian phone'), to)),
      h('div', { class: 'row' }, h('button', { class: 'btn', type: 'submit' }, 'Save SMS'),
        cfg.sms.account_set ? h('button', { class: 'btn ghost', type: 'button', onclick: () => clearAll(['twilio_account_sid', 'twilio_auth_token', 'twilio_from', 'twilio_to']) }, 'Remove') : null));
    return card('bell', 'Emergency notifications', 'Where SOS alerts are sent', h('div', { class: 'stack' },
      h('div', { class: 'notice info small' }, icon('shield', 'sm'), h('span', {},
        'This is the only feature that uses the internet, and only when an SOS happens: the alert text and one snapshot go to these contacts. Saved values stay on the SENSE computer and are never shown again here.')),
      envNote, tg, h('hr', { class: 'sr-only' }), sms));
  }

  // ---------------------------------------------------------------- privacy
  function privacyCard(s) {
    const sw = h('button', { class: 'switch', role: 'switch', 'aria-checked': String(s.live_view_enabled), 'aria-label': 'Live camera preview',
      onclick: async () => {
        try { await api.post('/api/settings/privacy', { live_view_enabled: !s.live_view_enabled }); toast('Saved.', 'ok'); load(); }
        catch (e) { toast(e.message, 'error'); }
      } });
    const p = s.privacy.photos;
    return card('shield', 'Privacy', 'What SENSE keeps, and where', h('div', { class: 'stack' },
      h('div', { class: 'row between' }, h('div', {}, h('strong', {}, 'Live camera preview'),
        h('div', { class: 'muted small' }, 'Off by default. When on, SENSE saves one small frame a second for this dashboard; switching off deletes it.')), sw),
      h('dl', { class: 'kv' },
        h('dt', {}, 'Unknown-person photos'), h('dd', {}, String(p.unknown_faces)),
        h('dt', {}, 'SOS snapshots'), h('dd', {}, String(p.sos_snapshots)),
        h('dt', {}, 'Stored on'), h('dd', {}, s.privacy.stored_on)),
      h('p', { class: 'muted small' }, 'Face recognition and object detection run on the SENSE computer and never use the internet. Photos are deleted when you dismiss a person or remove a registered person.')));
  }

  load();
  return null;
}
