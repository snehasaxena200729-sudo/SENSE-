import 'package:sense_online_server/src/generated/protocol.dart';
import 'package:sense_online_server/src/home/floor_plan.dart';
import 'package:sense_online_server/src/household/access.dart';
import 'package:sense_online_server/src/web/call.dart';
import 'package:sense_online_server/src/web/diary_calls.dart';
import 'package:sense_online_server/src/web/map_calls.dart';
import 'package:sense_online_server/src/web/now_calls.dart';
import 'package:sense_online_server/src/web/people_calls.dart';
import 'package:sense_online_server/src/web/sos_calls.dart';
import 'package:test/test.dart';

import 'test_tools/serverpod_test_tools.dart';

Matcher _says(int status) =>
    throwsA(isA<ApiError>().having((e) => e.status, 'status', status));

void main() {
  withServerpod('A visitor\'s household', (sessionBuilder, _) {
    final session = sessionBuilder.build();
    late Household home;
    late String token;

    /// A request made now, by the page of [of] (this test's household unless given).
    Future<Call> ask([Json body = const {}, Household? of]) async {
      final fresh = await Household.db.findById(session, (of ?? home).id!);
      return Call(session, fresh!, const {}, body);
    }

    List<String> names(Json people) => [
      for (final p in people['registered'] as List) p['name'] as String,
    ];

    setUp(() async => (home, token) = await openHousehold(session, 330));

    test('opens only with its own cookie', () async {
      expect((await householdFor(session, token))?.id, home.id);
      expect(await householdFor(session, 'guess'), isNull);
      expect(await householdFor(session, null), isNull);
    });

    test('is deleted with everything in it', () async {
      await closeHousehold(session, home);
      expect(await householdFor(session, token), isNull);
      expect(
        await Person.db.count(
          session,
          where: (t) => t.householdId.equals(home.id),
        ),
        0,
      );
    });

    test('is deleted after a day without use', () async {
      await Household.db.updateById(
        session,
        home.id!,
        columnValues: (t) => [
          t.lastSeenAt(
            DateTime.now().toUtc().subtract(const Duration(hours: 25)),
          ),
        ],
      );
      expect(await householdFor(session, token), isNull);
      await openHousehold(session, 0);
      expect(await Household.db.findById(session, home.id!), isNull);
    });

    test('cannot see or change another household', () async {
      final (other, _) = await openHousehold(session, 0);
      final alert = (await raiseSos(await ask()))['alert_id'] as int;
      await expectLater(
        sosPhoto(await ask(const {}, other), alert),
        _says(404),
      );
      expect(
        (await overview(await ask(const {}, other)))['sos']['active'],
        isFalse,
      );

      await removePerson(await ask({'name': 'Arjun', 'confirm': true}));
      expect(names(await people(await ask())), ['Lata', 'Meera']);
      expect(names(await people(await ask(const {}, other))), [
        'Arjun',
        'Lata',
        'Meera',
      ]);
    });

    test('learns a visitor only after a yes', () async {
      await expectLater(
        nameVisitor(await ask({'name': 'riya'}), 1),
        _says(409),
      );
      await nameVisitor(await ask({'name': 'riya', 'confirm': true}), 1);
      expect(names(await people(await ask())), contains('Riya'));
      await expectLater(
        nameVisitor(await ask({'name': 'Dev', 'confirm': true}), 1),
        _says(409),
      );
    });

    test('does not join a visitor to a known person by accident', () async {
      await expectLater(
        nameVisitor(await ask({'name': 'meera', 'confirm': true}), 2),
        _says(409),
      );
      await nameVisitor(
        await ask({'name': 'meera', 'confirm': true, 'add_to_existing': true}),
        2,
      );
      expect(names(await people(await ask())), ['Arjun', 'Lata', 'Meera']);
    });

    test('has one alert for one emergency, until they are safe', () async {
      final first = await raiseSos(await ask()),
          second = await raiseSos(await ask());
      expect(second['alert_id'], first['alert_id']);
      expect((await overview(await ask()))['sos']['active'], isTrue);
      await endSos(await ask());
      expect((await overview(await ask()))['sos']['active'], isFalse);
    });

    test('writes a reminder in the diary once its time has passed', () async {
      final due = DateTime.now().toUtc().subtract(const Duration(seconds: 5));
      await Reminder.db.updateWhere(
        session,
        where: (t) => t.householdId.equals(home.id) & t.daily.equals(true),
        columnValues: (t) => [t.dueAt(due), t.task('feed the cat')],
      );
      final before = await DiaryEntry.db.count(
        session,
        where: (t) => t.householdId.equals(home.id),
      );
      for (var i = 0; i < 2; i++) {
        final active = (await reminders(await ask()))['active'] as List;
        expect(active.where((r) => r['task'] == 'feed the cat'), hasLength(2));
      }
      expect(
        await DiaryEntry.db.count(
          session,
          where: (t) => t.householdId.equals(home.id),
        ),
        before + 2,
      );
    });

    test('keeps the earlier map, and refuses one that is not a map', () async {
      final layout = (await homeMap(await ask()))['layout'];
      final saved = await saveHomeMap(await ask({'layout': layout}));
      expect(saved['versions'], hasLength(1));
      await expectLater(
        saveHomeMap(
          await ask({
            'layout': const {'rooms': 5},
          }),
        ),
        _says(400),
      );
      await expectLater(saveHomeMap(await ask()), _says(400));
    });
  });
}
