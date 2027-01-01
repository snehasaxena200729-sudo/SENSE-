import 'package:serverpod/serverpod.dart';

import '../generated/protocol.dart';
import '../home/demo_home.dart';
import '../home/floor_plan.dart';
import '../home/home_model.dart';
import '../household/clock.dart';
import '../household/story.dart';

/// An answer other than 200, with words that can be shown to the guardian as they are.
class ApiError implements Exception {
  const ApiError(this.message, [this.status = 400]);
  final String message;
  final int status;
}

Never bad(String message, [int status = 400]) =>
    throw ApiError(message, status);

/// A drawn picture, sent as an image instead of JSON.
class Svg {
  const Svg(this.source);
  final String source;
}

/// One request from a signed-in page, and what most answers need to know.
class Call {
  Call(this.session, this.household, this.query, this.body)
    : now = DateTime.now().toUtc();

  final Session session;
  final Household household;
  final Map<String, String> query;
  final Json body;
  final DateTime now;

  int get id => household.id!;
  double get serverTime => seconds(now);
  late final HomeModel home = homeWith(household.layout);
  late final Moment moment = momentAt(
    home,
    now.difference(household.createdAt),
  );

  /// A line of text from the body, trimmed, or '' when it is missing.
  String text(String key, {int max = 200}) {
    final t = '${body[key] ?? ''}'
        .replaceAll(RegExp(r'[\x00-\x1f\x7f]'), ' ')
        .replaceAll(RegExp(r'\s+'), ' ')
        .trim();
    return t.length > max ? t.substring(0, max) : t;
  }

  int number(String key) => switch (body[key]) {
    final int n => n,
    final String s when int.tryParse(s) != null => int.parse(s),
    _ => bad('Missing or invalid id.'),
  };

  Future<void> saveSettings(
    ColumnValueListBuilder<HouseholdUpdateTable> values,
  ) => Household.db.updateById(session, id, columnValues: values);
}

/// "my room" becomes "My Room", as the memory page lists rooms and things.
String title(String s) => s
    .split(' ')
    .map((w) => w.isEmpty ? w : w[0].toUpperCase() + w.substring(1))
    .join(' ');
