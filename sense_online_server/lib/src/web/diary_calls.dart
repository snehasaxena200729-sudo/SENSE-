import 'package:serverpod/serverpod.dart';

import '../generated/protocol.dart';
import '../home/floor_plan.dart';
import '../household/clock.dart';
import '../household/diary_words.dart';
import 'call.dart';

/// Diary and reminders.

const _mostNotes = 200, _mostReminders = 100;

/// Reminders whose time has come. In the demo the person always answers, so each one goes
/// into the diary as done, and a daily one moves on to its next day.
Future<void> _ringDue(Call c) => c.session.db.transaction((tx) async {
  final due = await Reminder.db.find(
    c.session,
    where: (t) =>
        t.householdId.equals(c.id) &
        t.state.equals('active') &
        (t.dueAt < c.now),
    lockMode: LockMode.forUpdate,
    transaction: tx,
  );
  for (final r in due) {
    await DiaryEntry.db.insertRow(
      c.session,
      DiaryEntry(householdId: c.id, at: r.dueAt, kind: 'done', text: r.task),
      transaction: tx,
    );
    var next = r.dueAt;
    while (r.daily && !next.isAfter(c.now)) {
      next = next.add(const Duration(days: 1));
    }
    await Reminder.db.updateRow(
      c.session,
      r.daily ? r.copyWith(dueAt: next) : r.copyWith(state: 'done'),
      transaction: tx,
    );
  }
});

Future<List<Happening>> _day(Call c, int offset) async {
  final from = c.household.at(c.now, days: offset),
      to = c.household.at(c.now, days: offset + 1);
  final entries = await DiaryEntry.db.find(
    c.session,
    where: (t) => t.householdId.equals(c.id) & (t.at >= from) & (t.at < to),
  );
  final visitors = await Visitor.db.find(
    c.session,
    where: (t) =>
        t.householdId.equals(c.id) &
        (t.firstSeenAt >= from) &
        (t.firstSeenAt < to),
  );
  final alerts = await SosAlert.db.find(
    c.session,
    where: (t) => t.householdId.equals(c.id) & (t.at >= from) & (t.at < to),
  );
  return [
    for (final e in entries)
      Happening(
        e.at,
        e.kind,
        text: e.text,
        amount: e.amount,
        byGuardian: e.byGuardian,
        id: e.id,
      ),
    for (final v in visitors)
      Happening(
        v.firstSeenAt,
        v.identifiedName == null ? 'stranger' : 'visit',
        text: v.identifiedName ?? '',
      ),
    for (final a in alerts)
      Happening(a.at, 'sos', byGuardian: a.source == 'dashboard'),
  ]..sort((a, b) => a.at.compareTo(b.at));
}

String _spoken(
  Call c,
  int offset,
  List<Happening> day,
  List<String> lines,
  double spent,
) {
  final when = offset == 0
      ? 'today'
      : (offset == -1 ? 'yesterday' : 'that day');
  if (day.isEmpty) {
    return 'I have nothing in your diary for $when${offset == 0 ? ' yet' : ''}.';
  }
  final head = switch (offset) {
    0 =>
      c.household.wall(c.now).hour >= 21
          ? 'Here is your day.'
          : 'Here is your day so far.',
    -1 => 'Here is yesterday.',
    _ => 'Here is that day.',
  };
  return [
    head,
    ...lines,
    if (day.where((h) => h.spent != null).length > 1)
      'Altogether, you paid ${rupees(spent)} $when.',
  ].join(' ');
}

int _offset(Call c) {
  final day = c.query['day'] ?? 'today';
  if (day == 'today' || day.isEmpty) return 0;
  if (day == 'yesterday') return -1;
  final d = DateTime.tryParse('${day}T00:00:00Z') ?? bad('Choose a day.');
  final w = c.household.wall(c.now);
  final off = d.difference(DateTime.utc(w.year, w.month, w.day)).inDays;
  return off > 0 || off < -60 ? bad('Choose a day in the last 60 days.') : off;
}

const _weekdays = [
  'Monday',
  'Tuesday',
  'Wednesday',
  'Thursday',
  'Friday',
  'Saturday',
  'Sunday',
];
const _months = [
  'January', 'February', 'March', 'April', 'May', 'June', //
  'July', 'August', 'September', 'October', 'November', 'December',
];

Future<Json> diary(Call c) => _diary(c, _offset(c));

Future<Json> _diary(Call c, int offset, {Household? home}) async {
  await _ringDue(c);
  final h = home ?? c.household;
  final day = await _day(c, offset);
  final lines = [for (final e in day) e.sentence(h.clock(e.at))];
  final spent = day.fold(0.0, (sum, e) => sum + (e.spent ?? 0));
  final date = h.wall(h.at(c.now, days: offset));
  final counts = <String, int>{};
  for (final e in day) {
    counts[e.group] = (counts[e.group] ?? 0) + 1;
  }
  return {
    'date': date.toIso8601String().substring(0, 10),
    'offset': offset,
    'label': switch (offset) {
      0 => 'Today',
      -1 => 'Yesterday',
      _ =>
        '${_weekdays[date.weekday - 1]} ${date.day} ${_months[date.month - 1]}',
    },
    'entries': [
      for (final (i, e) in day.indexed)
        {
          'ts': seconds(e.at),
          'kind': e.kind,
          'group': e.group,
          'text': lines[i],
          'note_id': e.kind == 'note' ? e.id : null,
        },
    ],
    'spoken': _spoken(c, offset, day, lines, spent),
    'spent': roundTo(spent, 2),
    'counts': counts,
    'nightly': {'on': h.nightlyOn, 'time': hhmm(h.nightlyAt)},
  };
}

Future<Json> addNote(Call c) async {
  final text = cleanNote(c.body['text']);
  if (text.isEmpty) bad('Write the note (at most 200 characters).');
  final notes = await DiaryEntry.db.count(
    c.session,
    where: (t) => t.householdId.equals(c.id) & t.kind.equals('note'),
  );
  if (notes >= _mostNotes) bad('The demo diary is full. Delete a note first.');
  await DiaryEntry.db.insertRow(
    c.session,
    DiaryEntry(
      householdId: c.id,
      at: c.now,
      kind: 'note',
      text: text,
      byGuardian: true,
    ),
  );
  return _diary(c, 0);
}

Future<Json> deleteNote(Call c, int id) async {
  final gone = await DiaryEntry.db.deleteWhere(
    c.session,
    where: (t) =>
        t.householdId.equals(c.id) & t.kind.equals('note') & t.id.equals(id),
  );
  if (gone.isEmpty) bad('No such note.', 404);
  return _diary(c, _offsetOf(c, gone.first.at));
}

int _offsetOf(Call c, DateTime at) {
  final a = c.household.wall(at), b = c.household.wall(c.now);
  return DateTime.utc(
    a.year,
    a.month,
    a.day,
  ).difference(DateTime.utc(b.year, b.month, b.day)).inDays;
}

Future<Json> setNightly(Call c) async {
  final at = parseTime(c.body['time'] ?? '21:00') ?? bad('Choose a time.');
  if (at < 17 * 60) bad('Choose a time between 5 PM and midnight.');
  final on = c.body['on'] == true;
  await c.saveSettings((t) => [t.nightlyOn(on), t.nightlyAt(at)]);
  return _diary(
    c,
    0,
    home: c.household.copyWith(nightlyOn: on, nightlyAt: at),
  );
}

// ------------------------------------------------------------------ reminders

Json _reminder(Call c, Reminder r) {
  final h = c.household,
      clock = h.clock(r.dueAt),
      left = r.dueAt.difference(c.now);
  final days = _offsetOf(c, r.dueAt);
  final minutes = (left.inSeconds / 60).round().clamp(1, 60);
  return {
    'id': r.id,
    'task': r.task,
    'due': seconds(r.dueAt),
    'repeat': r.daily ? 'daily' : 'none',
    'when': r.daily
        ? 'every day at $clock'
        : left > Duration.zero && left.inMinutes < 60
        ? 'in $minutes minute${minutes == 1 ? '' : 's'}'
        : (days == 0 ? 'at $clock' : 'tomorrow at $clock'),
    'state': r.state,
    'source': r.source,
  };
}

Future<Json> reminders(Call c) async {
  await _ringDue(c);
  final all = await Reminder.db.find(
    c.session,
    where: (t) => t.householdId.equals(c.id),
    orderBy: (t) => t.dueAt,
  );
  final past = all.where((r) => r.state != 'active').toList()
    ..sort((a, b) => b.id!.compareTo(a.id!));
  return {
    'active': [
      for (final r in all)
        if (r.state == 'active') _reminder(c, r),
    ],
    'recent': [for (final r in past.take(20)) _reminder(c, r)],
  };
}

Future<Json> addReminder(Call c) async {
  final task = c.text('task', max: 121);
  if (task.isEmpty || task.length > 120) {
    bad('Write what to remind about (at most 120 characters).');
  }
  final time = parseTime(c.body['time']) ?? bad('Choose a time.');
  final when = '${c.body['when'] ?? 'today'}';
  if (!const ['today', 'tomorrow', 'daily'].contains(when)) {
    bad('Choose today, tomorrow or every day.');
  }
  var due = c.household.at(
    c.now,
    days: when == 'tomorrow' ? 1 : 0,
    minutes: time,
  );
  if (!due.isAfter(c.now)) {
    if (when != 'daily') {
      bad('That time has already passed today. Choose tomorrow.');
    }
    due = c.household.at(c.now, days: 1, minutes: time);
  }
  if (await Reminder.db.count(
        c.session,
        where: (t) => t.householdId.equals(c.id),
      ) >=
      _mostReminders) {
    bad('The demo keeps at most $_mostReminders reminders.');
  }
  final added = await Reminder.db.insertRow(
    c.session,
    Reminder(
      householdId: c.id,
      task: task,
      dueAt: due,
      daily: when == 'daily',
      state: 'active',
      source: 'guardian',
    ),
  );
  return {...await reminders(c), 'added': added.id};
}

Future<Json> cancelReminder(Call c, int id) async {
  final changed = await Reminder.db.updateWhere(
    c.session,
    where: (t) =>
        t.householdId.equals(c.id) & t.id.equals(id) & t.state.equals('active'),
    columnValues: (t) => [t.state('cancelled')],
  );
  if (changed.isEmpty) bad('No such reminder.', 404);
  return reminders(c);
}
