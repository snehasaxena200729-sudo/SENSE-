// Turning what Sense stores into sentences a guardian would say.
import { title } from './ui.js';

const DONE = { APPEARED: ['was seen', 'were seen'], MOVED: ['moved', 'moved'], GONE: ['is gone', 'are gone'],
  OUT_OF_VIEW: ['went out of sight', 'went out of sight'], RETURNED: ['is back', 'are back'] };
const isPlural = (name) => /[^s]s$/i.test(name);      // keys, glasses

export function eventLine(e) {
  const what = title(e.name || 'Something');
  // "Red Chair moved: was next to the white bed, now to the left of the table"
  if (e.event === 'MOVED' && e.detail && e.detail.startsWith('from ')) {
    return `${what} moved: was ${forGuardian(e.detail.slice(5))}${e.zone ? `, now ${forGuardian(e.zone)}` : ''}`;
  }
  const verb = DONE[e.event] ? DONE[e.event][isPlural(what) ? 1 : 0] : String(e.event || '').toLowerCase().replace(/_/g, ' ');
  return `${what} ${verb}`;
}

// Sense talks to the person it helps ("on your left", "you paid ₹60"). On this page the
// guardian is reading, so "you" becomes "they" and "your guardian" becomes "you".
// A note keeps its own words.
export function forGuardian(text) {
  const [said, ...note] = String(text || '').split(/(?<=noted: )/);
  const turned = said
    .replace(/\byour guardian was\b/gi, '\u0001 were').replace(/\byour guardian\b/gi, '\u0001')
    .replace(/\byou were\b/gi, 'they were').replace(/\byou are\b/gi, 'they are')
    .replace(/\b(to|of|for|behind|near|at|told|asked) you\b/gi, '$1 them')
    .replace(/\byours\b/gi, 'theirs').replace(/\byour\b/gi, 'their').replace(/\byou\b/gi, 'they')
    .replace(/\bI was\b/g, 'Sense was').replace(/\bI\b/g, 'Sense')
    .replace(/\u0001/g, 'you');
  return turned + note.join('');
}

export const cap = (s) => { const t = String(s || ''); return t.charAt(0).toUpperCase() + t.slice(1); };
export const lower = (s) => { const t = String(s || ''); return t.charAt(0).toLowerCase() + t.slice(1); };

// "the kitchen", but "my room" and "Riya's room" stay as they are
export function the(place) {
  const p = lower(place);
  return /^(my|your|the|their)\b|'s |’s /i.test(p) ? p.replace(/^(my|your) /i, 'their ') : `the ${p}`;
}

// Diary lines arrive as "At 9 AM, you took your medicine." The time has its own column.
export const diaryLine = (e) => cap(forGuardian(e.text.replace(/^(At|From) [^,]+, /, '')));

export function names(list) {
  if (list.length < 2) return list[0] || '';
  return `${list.slice(0, -1).join(', ')} and ${list[list.length - 1]}`;
}

export const many = (n, one, more = `${one}s`) => `${n} ${n === 1 ? one : more}`;

const PICTURE = { reminder: 'pill', people: 'face', money: 'money', sos: 'bell', note: 'note' };
export const pictureFor = (group) => PICTURE[group] || 'note';
