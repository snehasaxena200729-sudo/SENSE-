import 'package:serverpod/serverpod.dart';

import '../generated/protocol.dart';
import '../home/floor_plan.dart';
import '../household/clock.dart';
import '../household/pictures.dart';
import 'call.dart';
import 'sos_calls.dart';

/// Now, and Camera and things: what is going on, and everything SENSE remembers.

Future<({Json status, List<String> named})> _status(Call c) async {
  final m = c.moment;
  final resting = m.nav == null && m.room == 'hall';
  final family = resting
      ? await Person.db.findFirstRow(
          c.session,
          where: (t) =>
              t.householdId.equals(c.id) & t.relationship.equals('Relative'),
          orderBy: (t) => t.id,
        )
      : null;
  final named = [?family?.name];
  final things = await _inView(c);
  return (
    named: named,
    status: <String, dynamic>{
      'running': true,
      'camera': 'on',
      'source': 'demo',
      'ts': c.serverTime,
      'room': m.room,
      'people_in_view': named.length,
      'named_in_view': named,
      'unknown_in_view': 0,
      'face_recognition': true,
      'alert_level': 'normal',
      'objects_in_view': [for (final t in things) t.name],
      'nav': m.nav,
    },
  );
}

Future<List<Thing>> _things(Call c) => Thing.db.find(
  c.session,
  where: (t) => t.householdId.equals(c.id),
  orderBy: (t) => t.lastSeenAt.desc(),
);

Future<List<Thing>> _inView(Call c) => Thing.db.find(
  c.session,
  where: (t) => t.householdId.equals(c.id) & t.room.equals(c.moment.room),
  orderBy: (t) => t.distFeet,
);

Json _thing(Call c, Thing t) {
  final visible = t.room == c.moment.room;
  return {
    'name': title(t.name),
    'zone': t.zone,
    'last_seen': visible ? c.serverTime : seconds(t.lastSeenAt),
    'status': visible ? 'VISIBLE' : (t.moved ? 'MOVED' : 'OUT_OF_VIEW'),
    'dist_feet': t.distFeet,
    'room': title(t.room),
  };
}

Future<List<Json>> _events(Call c, int limit) async => [
  for (final e in await HomeEvent.db.find(
    c.session,
    where: (t) => t.householdId.equals(c.id),
    orderBy: (t) => t.at.desc(),
    limit: limit,
  ))
    {
      'timestamp': seconds(e.at),
      'name': e.name,
      'event': e.event,
      'zone': e.zone,
      'detail': e.detail,
    },
];

Future<Json> overview(Call c) async {
  final (:status, :named) = await _status(c);
  final visitors = await Visitor.db.count(
    c.session,
    where: (t) => t.householdId.equals(c.id) & t.identifiedName.equals(null),
  );
  final open = await openAlerts(c);
  return {
    'status': status,
    'current_room': c.moment.room,
    'rooms': [for (final r in c.home.plan.rooms.values) r['name']],
    'people_in_view': named.length,
    'named_in_view': named,
    'registered_count': await Person.db.count(
      c.session,
      where: (t) => t.householdId.equals(c.id),
    ),
    'unknown_count': visitors,
    'unknown_present': 0,
    'events': await _events(c, 12),
    'sos': {
      'active': open.isNotEmpty,
      'timestamp': open.isEmpty ? 0 : seconds(open.first.at),
      'latest': open.isEmpty ? null : alertJson(c, open.first),
      'guardian_contact_ready': true,
    },
    'voice': {
      'query': c.moment.question,
      'reply': c.moment.answer,
      'ts': (c.serverTime - c.moment.asked).roundToDouble(),
    },
    'server_time': c.serverTime,
  };
}

Future<Json> live(Call c) async => {
  'status': (await _status(c)).status,
  'live_view_enabled': c.household.liveView,
  'frame_available': c.household.liveView,
  'visible': [for (final t in await _inView(c)) _thing(c, t)],
  'server_time': c.serverTime,
};

Future<Svg> liveFrame(Call c) async {
  if (!c.household.liveView) bad('The camera picture is off.', 404);
  return Svg(
    cameraView(c.moment.room, [
      for (final t in await _inView(c))
        (name: title(t.name), zone: t.zone, feet: t.distFeet),
    ]),
  );
}

Future<Json> memory(Call c) async {
  final things = await _things(c);
  final items = [for (final t in things) _thing(c, t)];
  final byRoom = <String, List<Json>>{};
  for (final i in items) {
    (byRoom[i['room'] as String] ??= []).add(i);
  }
  return {
    'items': items,
    'by_room': byRoom,
    'rooms': [
      for (final r in c.home.plan.rooms.values)
        {
          'name': title(r['name'] as String),
          'last_declared_at': r['name'] == c.moment.room
              ? c.serverTime
              : things
                    .where((t) => t.room == r['name'])
                    .map((t) => seconds(t.lastSeenAt))
                    .firstOrNull,
        },
    ],
    'current_room': title(c.moment.room),
    'events': await _events(c, 100),
    'personal_items': [
      for (final t in things)
        if (t.ownKind != null) {'name': title(t.name), 'category': t.ownKind},
    ],
  };
}

/// What the live map shows: where they are, the walk in progress, and where things were last seen.
Future<Json> homeLive(Call c) async {
  final events = await _events(c, 100);
  return {
    'current_room': c.moment.room,
    'running': true,
    'nav': c.moment.nav,
    'objects': [
      for (final t in await _things(c))
        {
          ..._thing(c, t),
          'history': [
            for (final e in events)
              if ((e['name'] as String).toLowerCase() == t.name.toLowerCase())
                {'ts': e['timestamp'], 'event': e['event'], 'zone': e['zone']},
          ],
        },
    ],
    'server_time': c.serverTime,
  };
}
