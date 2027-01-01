import 'dart:convert';
import 'dart:io';

import 'package:sense_online_server/src/home/demo_home.dart';
import 'package:sense_online_server/src/home/directions.dart';
import 'package:sense_online_server/src/home/floor_plan.dart';
import 'package:sense_online_server/src/household/story.dart';
import 'package:test/test.dart';

/// Answers SENSE's original Python code gave for the same invented flat.
final _original =
    jsonDecode(File('test/fixtures/original_sense.json').readAsStringSync())
        as Json;

void main() {
  for (final MapEntry(key: name, value: given) in _original.entries) {
    final layout = jsonEncode(given['layout']);
    if (given['refused'] == true) {
      test('the map "$name" is refused, as in SENSE', () {
        expect(() => homeWith(layout), throwsA(isA<PlanError>()));
      });
      continue;
    }
    test('the map "$name" gives the same spoken directions as SENSE', () {
      final home = homeWith(layout);
      for (final MapEntry(key: trip, value: want)
          in (given['routes'] as Json).entries) {
        final [from, to] = trip.split('>');
        final d = Directions.between(
          home.plan,
          home.plan.find(from)!,
          home.plan.find(to)!,
          home.hazardWalks,
        );
        expect(d.lines, want['lines'], reason: trip);
        expect(d.route?.spots ?? [], want['route'], reason: trip);
      }
      if (given['model'] != null) {
        expect(jsonDecode(jsonEncode(home.toJson())), given['model']);
      }
    });
  }

  test('the day at home always has a room, a question and an answer', () {
    final home = homeWith(null);
    final rooms = <String>{};
    var walking = 0;
    for (var s = 0; s < 400; s++) {
      final m = momentAt(home, Duration(seconds: s));
      rooms.add(m.room);
      expect(m.question, isNotEmpty);
      expect(m.answer, isNotEmpty);
      if (m.nav != null) walking++;
    }
    expect(rooms, {'hall', 'kitchen', 'my room'});
    expect(walking, inInclusiveRange(50, 350));
  });
}
