import 'dart:io';

import 'src/generated/serverpod.dart';
import 'src/web/api_route.dart';
import 'src/web/security_headers.dart';

/// Starts the server: the dashboard's pages, and the /api/ calls they make.
void run(List<String> args) async {
  final pod = Serverpod(args);
  final web = pod.webServer;
  final page = File('web/index.html');

  web
    ..addMiddleware(securityHeaders, '/')
    ..addRoute(
      ApiRoute(secureCookie: pod.config.webServer?.publicScheme == 'https'),
      '/api/**',
    )
    ..addRoute(
      StaticRoute.directory(
        Directory('web/static'),
        cacheControlFactory: StaticRoute.public(
          maxAge: const Duration(minutes: 5),
        ),
      ),
      '/static',
    )
    ..addRoute(
      StaticRoute.file(page, cacheControlFactory: StaticRoute.privateNoCache()),
      '/',
    )
    ..addRoute(
      StaticRoute.file(page, cacheControlFactory: StaticRoute.privateNoCache()),
      '/index.html',
    );

  await pod.start();
}
