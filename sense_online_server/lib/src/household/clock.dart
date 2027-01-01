import '../generated/protocol.dart';

/// Seconds since 1970, the way the dashboard's pages expect times.
double seconds(DateTime t) => t.millisecondsSinceEpoch / 1000;

/// A household's own wall clock. Times are stored in UTC.
extension HomeClock on Household {
  Duration get _ahead => Duration(minutes: offsetMinutes);

  /// The wall clock at [t]. Only its fields mean anything; it is not a moment in time.
  DateTime wall(DateTime t) => t.toUtc().add(_ahead);

  /// The moment [time] minutes into the day that lies [days] from the day of [now].
  DateTime at(DateTime now, {int days = 0, int minutes = 0}) {
    final w = wall(now);
    return DateTime.utc(
      w.year,
      w.month,
      w.day + days,
      0,
      minutes,
    ).subtract(_ahead);
  }

  /// "9 AM", "9:30 PM"
  String clock(DateTime t) => clockWords(wall(t).hour * 60 + wall(t).minute);
}

String clockWords(int minutes) {
  final h = minutes ~/ 60, m = minutes % 60;
  final mm = m == 0 ? '' : ':${m.toString().padLeft(2, '0')}';
  return '${h % 12 == 0 ? 12 : h % 12}$mm ${h < 12 ? 'AM' : 'PM'}';
}

String hhmm(int minutes) =>
    '${(minutes ~/ 60).toString().padLeft(2, '0')}:${(minutes % 60).toString().padLeft(2, '0')}';

/// "21:30" to minutes after midnight, or null.
int? parseTime(Object? text) {
  final m = RegExp(
    r'^([01]?\d|2[0-3]):([0-5]\d)$',
  ).firstMatch('${text ?? ''}'.trim());
  return m == null ? null : int.parse(m[1]!) * 60 + int.parse(m[2]!);
}
