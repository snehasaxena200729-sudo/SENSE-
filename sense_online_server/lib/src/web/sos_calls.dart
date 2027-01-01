import 'package:serverpod/serverpod.dart';

import '../generated/protocol.dart';
import '../home/floor_plan.dart';
import '../household/clock.dart';
import '../household/pictures.dart';
import 'call.dart';

/// Emergency. The demo never contacts anyone: an alert is recorded, and its message is shown
/// on the page instead of being sent.

/// A second call for help this soon is the same emergency.
const _sameEmergency = Duration(minutes: 2);

const sosConfig = <String, dynamic>{
  'any_ready': true,
  'telegram': {'ready': true, 'chat_id': 'demo'},
  'sms': {'ready': false},
};

Future<List<SosAlert>> openAlerts(Call c) => SosAlert.db.find(
  c.session,
  where: (t) => t.householdId.equals(c.id) & t.dismissedAt.equals(null),
  orderBy: (t) => t.at.desc(),
);

Json alertJson(Call c, SosAlert a) {
  final sent = c.now.difference(a.at) > const Duration(seconds: 4);
  return {
    'id': a.id,
    'created_at': seconds(a.at),
    'source': a.source,
    'detail': a.detail,
    'room': a.room,
    'status': a.dismissedAt == null ? 'ACTIVE' : 'DISMISSED',
    'delivery_status': sent ? 'SENT' : 'SENDING',
    'delivery_detail': sent
        ? {
            'demo message': {
              'ok': true,
              'message':
                  'Shown here only. The demo sends nothing to a real phone.',
            },
          }
        : null,
    'dismissed_at': a.dismissedAt == null ? null : seconds(a.dismissedAt!),
    'has_snapshot': a.hasSnapshot,
  };
}

Future<Json> alerts(Call c) async => {
  'alerts': [
    for (final a in await SosAlert.db.find(
      c.session,
      where: (t) => t.householdId.equals(c.id),
      orderBy: (t) => t.at.desc(),
      limit: 50,
    ))
      alertJson(c, a),
  ],
  'config': sosConfig,
};

Future<Json> raiseSos(Call c) async {
  final open = await openAlerts(c);
  final same = open
      .where((a) => c.now.difference(a.at) < _sameEmergency)
      .firstOrNull;
  final alert =
      same ??
      await SosAlert.db.insertRow(
        c.session,
        SosAlert(
          householdId: c.id,
          at: c.now,
          source: 'dashboard',
          detail: 'Emergency button pressed on the dashboard',
          room: c.moment.room,
          hasSnapshot: true,
        ),
      );
  return {
    'status': 'ok',
    'sos_active': true,
    'alert_id': alert.id,
    'new': same == null,
    'sending': true,
  };
}

Future<Json> endSos(Call c) async {
  await SosAlert.db.updateWhere(
    c.session,
    where: (t) => t.householdId.equals(c.id) & t.dismissedAt.equals(null),
    columnValues: (t) => [t.dismissedAt(c.now)],
  );
  return {'status': 'ok', 'sos_active': false};
}

Future<SosAlert> _withPhoto(Call c, int id) async {
  final a = await SosAlert.db.findFirstRow(
    c.session,
    where: (t) => t.householdId.equals(c.id) & t.id.equals(id),
  );
  return a == null || !a.hasSnapshot ? bad('This alert has no photo.', 404) : a;
}

Future<Svg> sosPhoto(Call c, int id) async =>
    Svg(cameraView((await _withPhoto(c, id)).room ?? 'home', const []));

Future<Json> deleteSosPhoto(Call c, int id) async {
  await SosAlert.db.updateRow(
    c.session,
    (await _withPhoto(c, id)).copyWith(hasSnapshot: false),
  );
  return {'status': 'ok', 'alert_id': id};
}
