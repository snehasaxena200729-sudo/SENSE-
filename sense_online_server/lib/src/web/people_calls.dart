import 'package:serverpod/serverpod.dart';

import '../generated/protocol.dart';
import '../home/floor_plan.dart';
import '../household/clock.dart';
import '../household/pictures.dart';
import 'call.dart';

/// People: the ones SENSE knows by face, and visitors waiting for a name.

const _relationships = [
  'Friend',
  'Relative',
  'Neighbour',
  'Caregiver',
  'Other',
];

/// Clear views of a face SENSE needs before it can learn it.
const _enoughSamples = 3;

Future<List<Person>> _people(Call c) => Person.db.find(
  c.session,
  where: (t) => t.householdId.equals(c.id),
  orderBy: (t) => t.name,
);

Future<List<Visitor>> _visitors(Call c, {bool all = false}) => Visitor.db.find(
  c.session,
  where: (t) => all
      ? t.householdId.equals(c.id)
      : t.householdId.equals(c.id) & t.identifiedName.equals(null),
  orderBy: (t) => t.lastSeenAt.desc(),
);

Future<Visitor> _visitor(Call c, int number) async =>
    await Visitor.db.findFirstRow(
      c.session,
      where: (t) => t.householdId.equals(c.id) & t.number.equals(number),
    ) ??
    bad('That visitor is not in the list any more.', 404);

Future<Visitor> _unnamed(Call c, int number) async {
  final v = await _visitor(c, number);
  return v.identifiedName == null
      ? v
      : bad('This person has already been handled.', 409);
}

Future<Person?> _named(Call c, String name) => Person.db.findFirstRow(
  c.session,
  where: (t) => t.householdId.equals(c.id) & t.name.ilike(_literal(name)),
);

Future<Person> _person(Call c, String key) async =>
    await _named(c, c.text(key, max: 60)) ??
    bad('That person is not registered.', 404);

/// A name as it is: `%` and `_` mean something else in a database search.
String _literal(String s) =>
    s.replaceAllMapped(RegExp(r'[\\%_]'), (m) => '\\${m[0]}');

final _name = RegExp(r"^\p{L}[\p{L}\p{M} .'\-]{0,39}$", unicode: true);

String _cleanName(String name) => _name.hasMatch(name)
    ? title(name)
    : bad('Please enter a name using letters only (up to 40 characters).');

String? _relationship(Call c) {
  final r = c.text('relationship');
  if (r.isEmpty) return null;
  return _relationships.contains(r)
      ? r
      : bad('Choose a relationship from the list, or leave it empty.');
}

Json _visitorJson(Visitor v) => {
  'id': v.number,
  'first_seen': seconds(v.firstSeenAt),
  'last_seen': seconds(v.lastSeenAt),
  'room': v.room,
  'sightings': v.sightings,
  'status': v.identifiedName == null ? 'PENDING' : 'IDENTIFIED',
  'identified_name': v.identifiedName,
  'possible_match_kind': v.looksLikePerson != null
      ? 'person'
      : (v.looksLikeVisitor != null ? 'unknown' : null),
  'possible_match_ref': v.looksLikePerson ?? v.looksLikeVisitor,
  'present': false,
  'has_photo': true,
  'face_samples': v.faceSamples,
  'can_register': v.faceSamples >= _enoughSamples,
};

Future<Json> people(Call c) async {
  final known = await _people(c), visitors = await _visitors(c);
  final names = {for (final p in known) p.name},
      numbers = {for (final v in visitors) v.number};
  return {
    'registered': [
      for (final p in known)
        {
          'name': p.name,
          'recognised_by': 'face',
          'face_samples': p.faceSamples,
          'since': seconds(p.since),
          'relationship': p.relationship,
          'has_photo': true,
          'last_seen': p.lastSeenAt == null ? null : seconds(p.lastSeenAt!),
        },
    ],
    'unknown': [for (final v in visitors) _visitorJson(v)],
    'older_snapshots': <Json>[],
    'duplicates': [
      for (final v in visitors)
        if (names.contains(v.looksLikePerson))
          {
            'kind': 'unknown_vs_person',
            'a': v.number,
            'b': v.looksLikePerson,
            'score': v.likeness,
          }
        else if (numbers.contains(v.looksLikeVisitor))
          {
            'kind': 'unknown_vs_unknown',
            'a': v.number,
            'b': v.looksLikeVisitor,
            'score': v.likeness,
          },
    ],
    'relationships': _relationships,
    'sense_running': true,
  };
}

Future<Json> visitorHistory(Call c) async => {
  'items': [for (final v in await _visitors(c, all: true)) _visitorJson(v)],
};

Future<Svg> visitorPhoto(Call c, int number) async =>
    Svg(portrait((await _visitor(c, number)).portrait));

Future<Svg> personPhoto(Call c) async {
  final p = await _named(c, c.query['name'] ?? '');
  return p == null ? bad('No photo', 404) : Svg(portrait(p.portrait));
}

/// What naming this visitor would do. Changes nothing.
Future<Json> previewName(Call c, int number) async {
  final v = await _unnamed(c, number);
  final name = _cleanName(c.text('name'));
  if (v.faceSamples < _enoughSamples) {
    bad(
      "Sense doesn't have enough clear views of this face to learn it. "
      'Remove this visitor, and Sense will take a better photo next time.',
      422,
    );
  }
  return {
    'name': name,
    'relationship': _relationship(c),
    'existing_person': (await _named(c, name))?.name,
    'lookalikes': [
      if (v.looksLikePerson != null &&
          await _named(c, v.looksLikePerson!) != null)
        {'name': v.looksLikePerson, 'score': v.likeness},
    ],
    'face_samples': v.faceSamples,
  };
}

Future<Json> nameVisitor(Call c, int number) async {
  final p = await previewName(c, number);
  if (c.body['confirm'] != true) bad('Please confirm before registering.', 409);
  final v = await _unnamed(c, number),
      known = await _named(c, p['name'] as String);
  if (known != null && c.body['add_to_existing'] != true) {
    bad(
      '${known.name} is already registered. Add this face to ${known.name}, or use a different name.',
      409,
    );
  }
  final name = known?.name ?? p['name'] as String,
      relationship = p['relationship'] as String?;
  await c.session.db.transaction((tx) async {
    if (known == null) {
      await Person.db.insertRow(
        c.session,
        Person(
          householdId: c.id,
          name: name,
          relationship: relationship,
          faceSamples: v.faceSamples,
          portrait: v.portrait,
          since: c.now,
          lastSeenAt: v.lastSeenAt,
        ),
        transaction: tx,
      );
    } else {
      await Person.db.updateRow(
        c.session,
        known.copyWith(
          faceSamples: known.faceSamples + v.faceSamples,
          relationship: relationship ?? known.relationship,
        ),
        transaction: tx,
      );
    }
    await Visitor.db.updateRow(
      c.session,
      v.copyWith(identifiedName: name),
      transaction: tx,
    );
  });
  return {
    'name': name,
    'relationship': relationship,
    'added_to_existing': known != null,
    'face_samples': v.faceSamples,
  };
}

Future<Json> removeVisitor(Call c, int number) async {
  await Visitor.db.deleteRow(c.session, await _visitor(c, number));
  return {'deleted': number};
}

Future<Json> joinVisitors(Call c) async {
  final from = await _unnamed(c, c.number('source')),
      to = await _unnamed(c, c.number('target'));
  if (from.number == to.number) bad('Choose two different records to merge.');
  await c.session.db.transaction((tx) async {
    await Visitor.db.updateRow(
      c.session,
      to.copyWith(
        firstSeenAt: from.firstSeenAt.isBefore(to.firstSeenAt)
            ? from.firstSeenAt
            : to.firstSeenAt,
        lastSeenAt: from.lastSeenAt.isAfter(to.lastSeenAt)
            ? from.lastSeenAt
            : to.lastSeenAt,
        sightings: from.sightings + to.sightings,
        faceSamples: from.faceSamples + to.faceSamples,
        looksLikeVisitor: null,
        likeness: null,
      ),
      transaction: tx,
    );
    await Visitor.db.deleteRow(c.session, from, transaction: tx);
  });
  return {'kept': to.number, 'removed': from.number};
}

/// Visits, changes and named visitors carry a person's name, so they follow it.
Future<void> _rename(Call c, String from, String to, Transaction tx) async {
  await DiaryEntry.db.updateWhere(
    c.session,
    where: (t) =>
        t.householdId.equals(c.id) &
        t.kind.equals('visit') &
        t.text.equals(from),
    columnValues: (t) => [t.text(to)],
    transaction: tx,
  );
  await HomeEvent.db.updateWhere(
    c.session,
    where: (t) => t.householdId.equals(c.id) & t.name.equals(from),
    columnValues: (t) => [t.name(to)],
    transaction: tx,
  );
  await Visitor.db.updateWhere(
    c.session,
    where: (t) => t.householdId.equals(c.id) & t.identifiedName.equals(from),
    columnValues: (t) => [t.identifiedName(to)],
    transaction: tx,
  );
  await Visitor.db.updateWhere(
    c.session,
    where: (t) => t.householdId.equals(c.id) & t.looksLikePerson.equals(from),
    columnValues: (t) => [t.looksLikePerson(to)],
    transaction: tx,
  );
}

Future<Json> updatePerson(Call c) async {
  final p = await _person(c, 'name');
  final name = c.body['new_name'] == null
      ? p.name
      : _cleanName(c.text('new_name'));
  final clash = await _named(c, name);
  if (clash != null && clash.id != p.id) {
    bad('${clash.name} is already registered. Use a different name.', 409);
  }
  final relationship = c.body.containsKey('relationship')
      ? _relationship(c)
      : p.relationship;
  await c.session.db.transaction((tx) async {
    await Person.db.updateRow(
      c.session,
      p.copyWith(name: name, relationship: relationship),
      transaction: tx,
    );
    if (name != p.name) await _rename(c, p.name, name, tx);
  });
  return {
    'name': name,
    'relationship': relationship,
    'renamed': name != p.name,
  };
}

Future<Json> removePerson(Call c) async {
  if (c.body['confirm'] != true) bad('Please confirm before deleting.', 409);
  final p = await _person(c, 'name');
  await c.session.db.transaction((tx) async {
    await Person.db.deleteRow(c.session, p, transaction: tx);
    await HomeEvent.db.deleteWhere(
      c.session,
      where: (t) => t.householdId.equals(c.id) & t.name.equals(p.name),
      transaction: tx,
    );
    await DiaryEntry.db.deleteWhere(
      c.session,
      where: (t) =>
          t.householdId.equals(c.id) &
          t.kind.equals('visit') &
          t.text.equals(p.name),
      transaction: tx,
    );
  });
  return {'deleted': p.name};
}
