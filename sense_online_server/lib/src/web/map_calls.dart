import 'dart:convert';

import 'package:serverpod/serverpod.dart';

import '../generated/protocol.dart';
import '../home/directions.dart';
import '../home/floor_plan.dart';
import '../home/home_model.dart';
import '../household/clock.dart';
import 'call.dart';
import 'now_calls.dart';

/// Home map: the house as drawn, saving changes to it, earlier maps, and trying out a route.

const _keepVersions = 20;

Future<Json> _payload(Call c, HomeModel home) async => {
  ...home.toJson(),
  ...await homeLive(c),
  'places': home.placeNames,
  'versions': await _versions(c),
  'plans': <Json>[],
  'plan_from_picture': false,
  'has_background': false,
};

Future<List<Json>> _versions(Call c) async => [
  for (final v in await LayoutVersion.db.find(
    c.session,
    where: (t) => t.householdId.equals(c.id),
    orderBy: (t) => t.savedAt.desc(),
  ))
    {'id': '${v.id}', 'at': seconds(v.savedAt)},
];

Future<Json> homeMap(Call c) => _payload(c, c.home);

Future<Json> saveHomeMap(Call c) async {
  final sent = c.body['layout'];
  if (sent is! Json) bad('Send the layout to save.');
  final HomeModel home;
  try {
    home = c.home.withLayout(sent);
  } on PlanError catch (e) {
    bad(e.message);
  }
  final before = c.household.layout ?? jsonEncode(c.home.layout);
  await c.session.db.transaction((tx) async {
    await LayoutVersion.db.insertRow(
      c.session,
      LayoutVersion(householdId: c.id, savedAt: c.now, layout: before),
      transaction: tx,
    );
    final old = await LayoutVersion.db.find(
      c.session,
      where: (t) => t.householdId.equals(c.id),
      orderBy: (t) => t.savedAt.desc(),
      offset: _keepVersions,
      transaction: tx,
    );
    if (old.isNotEmpty) {
      await LayoutVersion.db.delete(c.session, old, transaction: tx);
    }
    await Household.db.updateById(
      c.session,
      c.id,
      columnValues: (t) => [t.layout(jsonEncode(home.layout))],
      transaction: tx,
    );
  });
  return _payload(c, home);
}

Future<Json> homeVersions(Call c) async {
  final wanted = c.query['id'];
  if (wanted == null) return {'versions': await _versions(c)};
  final v = await LayoutVersion.db.findFirstRow(
    c.session,
    where: (t) =>
        t.householdId.equals(c.id) & t.id.equals(int.tryParse(wanted) ?? -1),
  );
  if (v == null) bad('That earlier map was not found.', 404);
  return {'id': wanted, 'layout': jsonDecode(v.layout)};
}

/// The exact words SENSE speaks from one place to another.
Future<Json> testRoute(Call c) async {
  Match place(String key) {
    final name = c.text(key, max: 80);
    final m = c.home.plan.find(name);
    if (m == null) {
      bad("Sense doesn't know '$name'. Pick a place from the list.");
    }
    if (m.kind == 'ambiguous') {
      bad('That name fits more than one place. Pick a place from the list.');
    }
    return m;
  }

  final hazards = c.home.hazardWalks;
  final d = Directions.between(
    c.home.plan,
    place('from'),
    place('to'),
    hazards,
  );
  return {
    'lines': d.lines,
    'route': d.route?.spots ?? const <String>[],
    'steps': roundTo(d.route?.totalSteps ?? 0, 1),
    'hazards': {
      for (final words in hazards.values)
        for (final w in words)
          if (d.lines.any((l) => l.contains(w))) w,
    }.toList()..sort(),
  };
}
