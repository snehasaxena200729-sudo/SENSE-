import 'dart:convert';
import 'dart:math';

import 'package:crypto/crypto.dart';
import 'package:serverpod/serverpod.dart';

import '../generated/protocol.dart';
import 'seed.dart';

/// A household is deleted when nobody has opened it for this long.
const keepFor = Duration(hours: 24);

/// The newest households are kept, so the demo cannot fill the database.
const _mostHouseholds = 400;

final _random = Random.secure();

String _secret() => base64Url
    .encode(List.generate(32, (_) => _random.nextInt(256)))
    .replaceAll('=', '');
String _hash(String token) =>
    sha256.convert(utf8.encode('sense-demo:$token')).toString();

/// Makes a visitor's own household. Returns it with the secret for their cookie.
Future<(Household, String token)> openHousehold(
  Session session,
  int offsetMinutes,
) async {
  final now = DateTime.now().toUtc();
  await _deleteOld(session, now);
  final token = _secret();
  final home = await session.db.transaction((tx) async {
    final home = await Household.db.insertRow(
      session,
      Household(
        tokenHash: _hash(token),
        csrf: _secret(),
        createdAt: now,
        lastSeenAt: now,
        offsetMinutes: offsetMinutes.clamp(-14 * 60, 14 * 60),
      ),
      transaction: tx,
    );
    await seedHousehold(session, home, now, tx);
    return home;
  });
  return (home, token);
}

Future<Household?> householdFor(Session session, String? token) async {
  if (token == null || token.length > 100) return null;
  final home = await Household.db.findFirstRow(
    session,
    where: (t) => t.tokenHash.equals(_hash(token)),
  );
  final now = DateTime.now().toUtc();
  if (home == null || now.difference(home.lastSeenAt) > keepFor) return null;
  if (now.difference(home.lastSeenAt) > const Duration(minutes: 5)) {
    await Household.db.updateById(
      session,
      home.id!,
      columnValues: (t) => [t.lastSeenAt(now)],
    );
  }
  return home;
}

Future<void> closeHousehold(Session session, Household home) =>
    Household.db.deleteWhere(session, where: (t) => t.id.equals(home.id));

Future<void> _deleteOld(Session session, DateTime now) async {
  await Household.db.deleteWhere(
    session,
    where: (t) => t.lastSeenAt < now.subtract(keepFor),
  );
  final extra = await Household.db.find(
    session,
    orderBy: (t) => t.lastSeenAt.desc(),
    offset: _mostHouseholds - 1,
    limit: 50,
  );
  if (extra.isNotEmpty) {
    await Household.db.deleteWhere(
      session,
      where: (t) => t.id.inSet({for (final h in extra) h.id!}),
    );
  }
}
