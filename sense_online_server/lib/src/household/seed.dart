import 'package:serverpod/serverpod.dart';

import '../generated/protocol.dart';
import 'clock.dart';

/// Fills a new household with an invented family: a few people, things around the flat, two
/// visitors to name, and two days of diary.
Future<void> seedHousehold(
  Session session,
  Household home,
  DateTime now,
  Transaction tx,
) async {
  final id = home.id!;
  DateTime ago({int days = 0, int hours = 0, int minutes = 0}) =>
      now.subtract(Duration(days: days, hours: hours, minutes: minutes));

  /// The last time the clock at home showed this.
  DateTime lastTime(int hour, int minute) {
    final today = home.at(now, minutes: hour * 60 + minute);
    return today.isBefore(now) ? today : home.at(now, days: -1, minutes: hour * 60 + minute);
  }

  Person person(
    String name,
    String relationship,
    int portrait,
    int samples,
    int days,
    DateTime seen,
  ) => Person(
    householdId: id,
    name: name,
    relationship: relationship,
    faceSamples: samples,
    portrait: portrait,
    since: ago(days: days),
    lastSeenAt: seen,
  );
  await Person.db.insert(session, [
    person('Meera', 'Relative', 0, 8, 40, now),
    person('Arjun', 'Neighbour', 1, 5, 31, home.at(now, days: -1, minutes: 17 * 60 + 20)),
    person('Lata', 'Caregiver', 2, 6, 38, lastTime(9, 30)),
  ], transaction: tx);

  await Visitor.db.insert(session, [
    Visitor(
      householdId: id,
      number: 1,
      firstSeenAt: ago(days: 2, hours: 3),
      lastSeenAt: ago(hours: 22), //
      room: 'hall',
      portrait: 3,
      faceSamples: 5,
      sightings: 3,
    ),
    Visitor(
      householdId: id,
      number: 2,
      firstSeenAt: ago(minutes: 50),
      lastSeenAt: ago(minutes: 4), //
      room: 'hall',
      portrait: 4,
      faceSamples: 4,
      sightings: 2,
      looksLikePerson: 'Meera',
      likeness: 0.41,
    ),
    Visitor(
      householdId: id,
      number: 3,
      firstSeenAt: ago(days: 4),
      lastSeenAt: ago(days: 4), //
      room: 'hall',
      portrait: 5,
      faceSamples: 1,
      sightings: 1,
    ),
  ], transaction: tx);

  Thing thing(
    String name,
    String room,
    String zone,
    double feet,
    DateTime seen, {
    String? own,
    bool moved = false,
  }) => Thing(
    householdId: id,
    name: name,
    room: room,
    zone: zone,
    distFeet: feet,
    lastSeenAt: seen,
    ownKind: own,
    moved: moved,
  );
  await Thing.db.insert(session, [
    thing(
      'keys',
      'hall',
      'ahead on your left, on the dining table',
      6,
      ago(minutes: 3),
      own: 'keys',
    ),
    thing('hall sofa', 'hall', 'on your right', 2, ago(minutes: 3)),
    thing('dining table', 'hall', 'ahead on your left', 7, ago(minutes: 3)),
    thing(
      'white cane',
      'hall',
      'on your left, by the shoe rack',
      9,
      ago(minutes: 12),
      own: 'cane',
    ),
    thing('stove', 'kitchen', 'in front of you', 2, ago(minutes: 9)),
    thing(
      'water bottle',
      'kitchen',
      'on your right, next to the sink',
      3,
      ago(minutes: 9),
      own: 'bottle',
    ),
    thing(
      'red chair',
      'kitchen',
      'on your left, near the fridge',
      5,
      ago(minutes: 9),
      moved: true,
    ),
    thing('my bed', 'my room', 'in front of you', 3, ago(minutes: 30)),
    thing(
      'medicine box',
      'my room',
      'on your right, next to the bed',
      4,
      ago(minutes: 30),
      own: 'box',
    ),
    thing(
      'phone charger',
      'guest room',
      'on the study table',
      5,
      ago(days: 1, hours: 2),
    ),
  ], transaction: tx);

  HomeEvent event(
    DateTime at,
    String name,
    String what, [
    String? zone,
    String? detail,
  ]) => HomeEvent(
    householdId: id,
    at: at,
    name: name,
    event: what,
    zone: zone,
    detail: detail,
  );
  await HomeEvent.db.insert(session, [
    event(ago(minutes: 6), 'Meera', 'RETURNED'),
    event(
      ago(minutes: 9),
      'red chair',
      'MOVED',
      'near the fridge',
      'from next to the dining table',
    ),
    event(ago(minutes: 41), 'water bottle', 'APPEARED', 'next to the sink'),
    event(
      ago(hours: 2),
      'keys',
      'MOVED',
      'on the dining table',
      'from on the shoe rack',
    ),
    event(lastTime(9, 30), 'Lata', 'APPEARED'),
    event(home.at(now, days: -1, minutes: 17 * 60 + 20), 'Arjun', 'APPEARED'),
    event(home.at(now, days: -1, minutes: 16 * 60 + 5), 'umbrella', 'GONE'),
  ], transaction: tx);

  await SosAlert.db.insertRow(
    session,
    SosAlert(
      householdId: id,
      at: home.at(now, days: -3, minutes: 16 * 60 + 12),
      source: 'voice',
      detail: 'Said: help me',
      room: 'my room',
      hasSnapshot: true,
      dismissedAt: home.at(now, days: -3, minutes: 16 * 60 + 19),
    ),
    transaction: tx,
  );

  Reminder reminder(
    String task,
    int minutes, {
    bool daily = true,
    String source = 'voice',
  }) {
    final today = home.at(now, minutes: minutes);
    return Reminder(
      householdId: id,
      task: task,
      dueAt: today.isAfter(now)
          ? today
          : home.at(now, days: 1, minutes: minutes),
      daily: daily,
      state: 'active',
      source: source,
    );
  }

  await Reminder.db.insert(session, [
    reminder('take your morning medicine', 8 * 60),
    reminder('take your evening medicine', 20 * 60),
    reminder('call Meera', 18 * 60 + 30, daily: false, source: 'guardian'),
  ], transaction: tx);

  DiaryEntry entry(
    int day,
    int h,
    int m,
    String kind,
    String text, {
    double? amount,
    bool guardian = false,
  }) => DiaryEntry(
    householdId: id,
    at: home.at(now, days: day, minutes: h * 60 + m),
    kind: kind,
    text: text,
    amount: amount,
    byGuardian: guardian,
  );
  final days = [
    for (final day in const [-1, 0]) ...[
      entry(day, 8, 2, 'done', 'take your morning medicine'),
      entry(day, 9, 30, 'visit', 'Lata'),
      entry(day, 11, 0, 'note', 'paid the milkman 60 rupees'),
      entry(day, 13, 15, 'paid', 'Anand Stores', amount: day == 0 ? 250 : 180),
      if (day == 0) entry(day, 15, 0, 'no_answer', 'drink a glass of water'),
      entry(day, 17, 20, 'visit', day == 0 ? 'Meera' : 'Arjun'),
      entry(day, 20, 4, 'done', 'take your evening medicine'),
      if (day == -1)
        entry(day, 21, 0, 'note', 'physiotherapy went well', guardian: true),
    ],
  ];
  await DiaryEntry.db.insert(session, [
    for (final e in days)
      if (e.at.isBefore(now)) e,
  ], transaction: tx);

  await TrustedPayee.db.insert(session, [
    TrustedPayee(
      householdId: id,
      label: 'Anand Stores',
      vpa: 'anand.stores@example',
      byVoice: true,
      timesPaid: 6,
    ),
    TrustedPayee(
      householdId: id,
      label: 'Milkman',
      phone: '0000001234',
      timesPaid: 0,
    ),
  ], transaction: tx);
}
