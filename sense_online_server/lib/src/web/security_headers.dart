import 'package:serverpod/serverpod.dart';

const _headers = {
  'content-security-policy':
      "default-src 'self'; img-src 'self' blob: data:; style-src 'self'; script-src 'self'; connect-src 'self'; "
      "font-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
  'x-content-type-options': 'nosniff',
  'referrer-policy': 'no-referrer',
  'cross-origin-opener-policy': 'same-origin',
  'permissions-policy': 'camera=(), microphone=(), geolocation=()',
};

/// The pages load nothing from other sites and cannot be shown inside one.
Handler securityHeaders(Handler next) => (request) async {
  final result = await next(request);
  if (result is! Response) return result;
  return result.copyWith(
    headers: result.headers.transform((h) {
      for (final MapEntry(:key, :value) in _headers.entries) {
        h[key] = [value];
      }
    }),
  );
};
