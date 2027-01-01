import 'dart:convert';

import 'package:serverpod/serverpod.dart';

import '../home/floor_plan.dart';
import '../household/access.dart';
import 'call.dart';
import 'diary_calls.dart';
import 'map_calls.dart';
import 'now_calls.dart';
import 'people_calls.dart';
import 'settings_calls.dart';
import 'sos_calls.dart';

typedef _Answer = Future<Object> Function(Call c);
typedef _AnswerAbout = Future<Object> Function(Call c, int id);

/// Everything the dashboard's pages ask for, under /api/.
///
/// A visitor first asks for a household (POST /api/demo). From then on a cookie says which
/// household they mean, and every answer and change is limited to that one.
class ApiRoute extends Route {
  ApiRoute({required this.secureCookie})
    : super(methods: {Method.get, Method.post});

  /// Send the cookie over HTTPS only. False on localhost, which has no HTTPS.
  final bool secureCookie;

  static const _cookie = 'sense_demo', _maxBody = 128 * 1024;

  static final _get = <String, _Answer>{
    'overview': overview,
    'live': live,
    'live/frame': liveFrame,
    'memory': memory,
    'people': people,
    'people/photo': personPhoto,
    'unknown/history': visitorHistory,
    'sos/alerts': alerts,
    'homemap': homeMap,
    'homemap/live': homeLive,
    'homemap/versions': homeVersions,
    'diary': diary,
    'reminders': reminders,
    'settings': settings,
    'upi/trusted': payees,
  };
  static final _post = <String, _Answer>{
    'people/update': updatePerson,
    'people/delete': removePerson,
    'unknown/merge': joinVisitors,
    'sos/trigger': raiseSos,
    'sos/dismiss': endSos,
    'homemap/save': saveHomeMap,
    'homemap/route': testRoute,
    'diary/note': addNote,
    'diary/nightly': setNightly,
    'reminders/add': addReminder,
    'settings/speed': setSpeed,
    'settings/language': setLanguage,
    'settings/privacy': setLiveView,
    'upi/trusted': addPayee,
    'upi/trusted/remove': removePayee,
    'ping': (c) async => {'status': 'ok', 'pinged': true},
  };

  /// Addresses with a number in them, written here with a #.
  static final _getAbout = <String, _AnswerAbout>{
    'unknown/#/photo': visitorPhoto,
    'sos/alerts/#/snapshot': sosPhoto,
  };
  static final _postAbout = <String, _AnswerAbout>{
    'unknown/#/preview': previewName,
    'unknown/#/identify': nameVisitor,
    'unknown/#/dismiss': removeVisitor,
    'sos/alerts/#/snapshot/delete': deleteSosPhoto,
    'reminders/#/cancel': cancelReminder,
    'diary/notes/#/delete': deleteNote,
  };

  @override
  Future<Result> handleCall(Session session, Request request) async {
    try {
      return await _answer(session, request);
    } on ApiError catch (e) {
      return _json({'error': e.message}, status: e.status);
    } on MaxBodySizeExceeded {
      return _json({'error': 'Request too large'}, status: 413);
    } catch (e, stack) {
      session.log(
        'dashboard error',
        level: LogLevel.error,
        exception: e,
        stackTrace: stack,
      );
      return _json({
        'error': 'Something went wrong. Please try again.',
      }, status: 500);
    }
  }

  Future<Result> _answer(Session session, Request request) async {
    final path = request.url.path.replaceFirst(RegExp('^/?api/'), '');
    final post = request.method == Method.post;
    final home = await householdFor(session, _tokenFrom(request));

    if (!post && path == 'session') {
      return _json({
        'authenticated': home != null,
        'username': 'Guest guardian',
        'csrf': home?.csrf,
      });
    }
    final body = post ? await _body(request) : <String, dynamic>{};
    if (post && path == 'demo') {
      final offset = body['offset_minutes'];
      final (opened, token) = await openHousehold(
        session,
        offset is int ? offset : 0,
      );
      return _json(
        {
          'authenticated': true,
          'username': 'Guest guardian',
          'csrf': opened.csrf,
        },
        cookie: '$_cookie=$token; Max-Age=${keepFor.inSeconds}',
      );
    }
    if (home == null) bad('Please open the demo again.', 401);
    if (post && request.headers['x-csrf-token']?.firstOrNull != home.csrf) {
      bad('This request was blocked. Reload the page.', 403);
    }
    if (post && path == 'logout') {
      await closeHousehold(session, home);
      return _json({'authenticated': false}, cookie: '$_cookie=; Max-Age=0');
    }

    final call = Call(session, home, request.url.queryParameters, body);
    final simple = (post ? _post : _get)[path];
    if (simple != null) return _send(await simple(call));
    final id = RegExp(r'(?<=/)\d{1,15}(?=/)').firstMatch('$path/');
    final about = id == null
        ? null
        : (post ? _postAbout : _getAbout)[path.replaceFirst(
            id[0]!,
            '#',
            id.start,
          )];
    return about == null
        ? bad('Not found', 404)
        : _send(await about(call, int.parse(id![0]!)));
  }

  static String? _tokenFrom(Request request) {
    for (final part in (request.headers['cookie'] ?? const <String>[]).expand(
      (h) => h.split(';'),
    )) {
      final [name, ...value] = part.trim().split('=');
      if (name == _cookie) return value.join('=');
    }
    return null;
  }

  static Future<Json> _body(Request request) async {
    final bytes = <int>[];
    await for (final chunk in request.read(maxLength: _maxBody)) {
      bytes.addAll(chunk);
    }
    if (bytes.isEmpty) return {};
    try {
      final data = jsonDecode(utf8.decode(bytes));
      return data is Json ? data : bad('Send a JSON object.');
    } on FormatException {
      bad('Invalid JSON.');
    }
  }

  Result _send(Object answer) => answer is Svg
      ? _reply(
          200,
          Body.fromString(
            answer.source,
            mimeType: const MimeType('image', 'svg+xml'),
          ),
        )
      : _json(answer as Json);

  Result _json(Json data, {int status = 200, String? cookie}) => _reply(
    status,
    Body.fromString(jsonEncode(data), mimeType: MimeType.json),
    cookie: cookie,
  );

  Result _reply(int status, Body body, {String? cookie}) => Response(
    status,
    body: body,
    headers: Headers.build((h) {
      h['cache-control'] = ['no-store'];
      if (cookie != null) {
        h['set-cookie'] = [
          '$cookie; Path=/; HttpOnly; SameSite=Lax${secureCookie ? '; Secure' : ''}',
        ];
      }
    }),
  );
}
