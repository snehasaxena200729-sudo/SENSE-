import '../generated/protocol.dart';
import '../home/floor_plan.dart';
import 'call.dart';
import 'sos_calls.dart';

/// Settings, and the people and shops they pay.

const _speeds = ['slow', 'normal', 'fast'],
    _languages = ['english', 'hindi', 'hinglish'];
const _mostPayees = 50;

Future<Json> settings(Call c) async => {
  'speech_mode': c.household.speechMode,
  'live_view_enabled': c.household.liveView,
  'alert_level': 'normal',
  'voice_language': c.household.language,
  'voice_languages': _languages,
  'username': 'Guest guardian',
  'sos': sosConfig,
  'privacy': {
    'photos': {
      'unknown_faces': await Visitor.db.count(
        c.session,
        where: (t) => t.householdId.equals(c.id),
      ),
      'sos_snapshots': await SosAlert.db.count(
        c.session,
        where: (t) => t.householdId.equals(c.id) & t.hasSnapshot.equals(true),
      ),
    },
    'stored_on': 'this demo only, as drawings',
  },
};

Future<Json> setSpeed(Call c) async {
  final mode = c.text('mode');
  if (!_speeds.contains(mode)) bad('Choose slow, normal or fast.');
  await c.saveSettings((t) => [t.speechMode(mode)]);
  return {'status': 'ok', 'speech_mode': mode};
}

Future<Json> setLanguage(Call c) async {
  final language = c.text('language');
  if (!_languages.contains(language)) bad('Choose English, Hindi or Hinglish.');
  await c.saveSettings((t) => [t.language(language)]);
  return {'status': 'ok', 'voice_language': language};
}

Future<Json> setLiveView(Call c) async {
  final on = c.body['live_view_enabled'] == true;
  await c.saveSettings((t) => [t.liveView(on)]);
  return {'status': 'ok', 'live_view_enabled': on};
}

Future<Json> payees(Call c) async => {
  'trusted': [
    for (final p in await TrustedPayee.db.find(
      c.session,
      where: (t) => t.householdId.equals(c.id),
      orderBy: (t) => t.label,
    ))
      {
        'id': p.id,
        'label': p.label,
        'vpa': p.vpa ?? '',
        'phone': p.phone == null
            ? ''
            : '•••••${p.phone!.substring(p.phone!.length - 4)}',
        'payee_name': p.payeeName ?? '',
        'source': p.byVoice ? 'voice' : 'dashboard',
        'times_paid': p.timesPaid,
      },
  ],
};

final _upiId = RegExp(r'^[a-z0-9][a-z0-9._-]{1,99}@[a-z][a-z0-9.-]{1,63}$');

Future<Json> addPayee(Call c) async {
  final label = c.text('label', max: 40),
      vpa = c.text('vpa', max: 170).toLowerCase();
  final digits = c.text('phone', max: 20).replaceAll(RegExp(r'\D'), '');
  final phone = digits.length >= 10 ? digits.substring(digits.length - 10) : '';
  final payeeName = c.text('payee_name', max: 60);
  if (label.isEmpty) bad('Give the payee a name.');
  if (vpa.isNotEmpty && !_upiId.hasMatch(vpa)) {
    bad("That isn't a valid UPI ID (it looks like name@bank).");
  }
  if (vpa.isEmpty && phone.isEmpty) {
    bad('Give a UPI ID or a 10-digit phone number.');
  }
  if (await TrustedPayee.db.count(
        c.session,
        where: (t) => t.householdId.equals(c.id),
      ) >=
      _mostPayees) {
    bad('The demo keeps at most $_mostPayees payees. Remove one first.');
  }
  await TrustedPayee.db.insertRow(
    c.session,
    TrustedPayee(
      householdId: c.id,
      label: label,
      vpa: vpa.isEmpty ? null : vpa,
      phone: phone.isEmpty ? null : phone,
      payeeName: payeeName.isEmpty ? null : payeeName,
    ),
  );
  return payees(c);
}

Future<Json> removePayee(Call c) async {
  final id = c.number('id');
  await TrustedPayee.db.deleteWhere(
    c.session,
    where: (t) => t.householdId.equals(c.id) & t.id.equals(id),
  );
  return payees(c);
}
