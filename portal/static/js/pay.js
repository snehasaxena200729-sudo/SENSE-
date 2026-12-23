// SENSE Pay: the user's phone page. Sense scans a shop's UPI QR code; the payment
// appears here with one big Pay button that opens the phone's UPI app with
// everything filled in. The UPI app asks for the PIN, as always. This page never
// sends money and never sees a PIN. Built for TalkBack / VoiceOver: the new payment
// is announced and focus moves to the Pay button, so one double-tap opens the app.
const base = location.pathname.replace(/\/+$/, '');
const $ = (id) => document.getElementById(id);
const isIOS = /iPad|iPhone|iPod/.test(navigator.userAgent) ||
  (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
const POLL_MS = 2500;
let shownId = null;
let failures = 0;
let timer = null;
let stopped = false;

function say(text) { $('status').textContent = ''; setTimeout(() => { $('status').textContent = text; }, 50); }

async function call(method, path, body) {
  const opts = { method, headers: {}, cache: 'no-store', credentials: 'omit' };
  if (body !== undefined) { opts.headers['Content-Type'] = 'application/json'; opts.body = JSON.stringify(body); }
  const res = await fetch(base + path, opts);
  let data = {};
  try { data = await res.json(); } catch (e) { data = {}; }
  if (!res.ok) throw Object.assign(new Error(data.error || 'Sense could not be reached.'), { status: res.status });
  return data;
}

function safeUpi(uri) { return typeof uri === 'string' && /^(upi:\/\/pay|tez:\/\/upi\/pay|phonepe:\/\/pay|paytmmp:\/\/upi\/pay)\?/.test(uri); }

function show(p, quiet) {
  const who = p.name || p.vpa;
  const amount = p.amount ? `₹${p.amount}` : 'You type it in your UPI app';
  $('pay-title').textContent = `Pay ${who}`;
  $('pay-vpa').textContent = p.vpa;
  $('pay-amount').textContent = amount;
  const warn = $('pay-warning');               // Sense's scam guard (upi/guard.py) had a doubt
  warn.textContent = p.warning || '';
  warn.hidden = !p.warning;
  const label = `Pay ${who}${p.amount_words ? ', ' + p.amount_words : ''}, in your UPI app`;
  const main = $('pay-link');
  const list = $('ios-list');
  list.replaceChildren();
  if (isIOS && p.apps && p.apps.length) {   // iPhone: each app has its own link
    main.hidden = true;
    $('ios-apps').hidden = false;
    for (const a of p.apps) {
      if (!safeUpi(a.uri)) continue;
      const el = document.createElement('a');
      el.href = a.uri;
      el.textContent = `Pay with ${a.name}`;
      el.addEventListener('click', () => opened(p.id));
      list.appendChild(el);
    }
  } else {
    main.hidden = false;
    $('ios-apps').hidden = true;
    main.href = safeUpi(p.uri) ? p.uri : '#';
    main.textContent = 'Pay';
    main.setAttribute('aria-label', label);
  }
  $('payment').hidden = false;
  if (quiet) return;      // already opened once (page reloaded): show it, don't announce it again
  say(`Payment ready. Pay ${who}${p.amount_words ? ', ' + p.amount_words : ''}. ` +
      (p.warning ? p.warning + ' ' : '') +
      (isIOS ? 'Choose your UPI app.' : 'Double-tap Pay to open your UPI app.'));
  if (navigator.vibrate) navigator.vibrate([200, 100, 200]);
  const target = isIOS ? list.querySelector('a') : main;
  setTimeout(() => (target || $('pay-title')).focus(), 400);
}

function hide(text) {
  $('payment').hidden = true;
  shownId = null;
  if (text) say(text);
}

async function opened(id) {
  try { await call('POST', '/opened', { id }); } catch (e) { /* the UPI app opens anyway */ }
  say('Opening your UPI app. Check the name it shows before you enter your PIN.');
}

async function poll() {
  clearTimeout(timer);
  if (stopped) return;
  try {
    const d = await call('GET', '/pending');
    failures = 0;
    const p = d.payment;
    if (p && p.id !== shownId) { shownId = p.id; show(p, p.opened); }
    else if (!p && shownId !== null) hide('No payment waiting. Scan a QR code with Sense to pay.');
    else if (!p && /Connecting|could not/.test($('status').textContent)) say('Ready. Scan a QR code with Sense and it will appear here.');
  } catch (e) {
    failures += 1;
    if (e.status === 404 || e.status === 429) { stopped = true; hide(); say(e.message); return; }   // link replaced: stop asking
    if (failures === 2) say('Sense could not be reached. Is the Sense computer on the same Wi-Fi?');
  }
  timer = setTimeout(poll, document.hidden ? POLL_MS * 4 : POLL_MS);
}

$('pay-link').addEventListener('click', (e) => {
  if ($('pay-link').getAttribute('href') === '#') { e.preventDefault(); return; }
  opened(shownId);
});
$('pay-cancel').addEventListener('click', async () => {
  try { await call('POST', '/cancel', {}); } catch (e) { /* hidden anyway */ }
  hide('Payment removed.');
});
$('msg-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const text = $('msg-text').value.trim();
  if (!text) { say('Paste the message first.'); return; }
  try {
    const r = await call('POST', '/message', { text });
    say(r.understood ? 'Sent. Sense will read it out.' : 'Sense could not find a payment in that message.');
    if (r.understood) $('msg-text').value = '';
  } catch (err) { say(err.message); }
});
document.addEventListener('visibilitychange', () => { if (!document.hidden) poll(); });
poll();
