// Talking to the Sense dashboard server. Every state-changing call sends the
// session's CSRF token; a 401 sends the guardian back to the sign-in screen.

let csrf = null;
let onSignedOut = () => {};

export function setCsrf(token) { csrf = token; }
export function onUnauthorized(fn) { onSignedOut = fn; }

export class ApiError extends Error {
  constructor(message, status, data) { super(message); this.status = status; this.data = data || {}; }
}

async function request(method, url, body) {
  const opts = { method, credentials: 'same-origin', headers: {} };
  if (method !== 'GET') {
    opts.headers['Content-Type'] = 'application/json';
    if (csrf) opts.headers['X-CSRF-Token'] = csrf;
    opts.body = JSON.stringify(body || {});
  }
  let res;
  try {
    res = await fetch(url, opts);
  } catch (e) {
    throw new ApiError('Cannot reach the Sense dashboard. Is it still running?', 0);
  }
  let data = {};
  try { data = await res.json(); } catch (e) { data = {}; }
  if (res.status === 401 && !url.startsWith('/api/login') && !url.startsWith('/api/session')) {
    onSignedOut();
  }
  if (!res.ok) throw new ApiError(data.error || `Request failed (${res.status})`, res.status, data);
  return data;
}

export const get = (url) => request('GET', url);
let onPost = () => {};
export function watchPosts(fn) { onPost = fn; }
export function post(url, body) {
  const answer = request('POST', url, body);
  onPost(answer);
  return answer;
}
