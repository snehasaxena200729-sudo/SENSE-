/// Drawn pictures, in place of photos of people and of a real home.
library;

const _looks =
    <({String skin, String hair, String top, String back, String style})>[
      (
        skin: '#c98d62',
        hair: '#2b1d18',
        top: '#b5533c',
        back: '#f0d9b5',
        style: 'long',
      ),
      (
        skin: '#a86f48',
        hair: '#1f1a17',
        top: '#49705f',
        back: '#dbe5d6',
        style: 'short',
      ),
      (
        skin: '#d6a27a',
        hair: '#8d8580',
        top: '#c98a2b',
        back: '#f3dfd3',
        style: 'bun',
      ),
      (
        skin: '#8f5b3a',
        hair: '#17120f',
        top: '#3f5f86',
        back: '#e6dcc8',
        style: 'short',
      ),
      (
        skin: '#bf8459',
        hair: '#3a2519',
        top: '#8a4a67',
        back: '#e3e8dc',
        style: 'long',
      ),
      (
        skin: '#b67a50',
        hair: '#c9c3bb',
        top: '#6b6257',
        back: '#efe0c4',
        style: 'cap',
      ),
    ];

String portrait(int n) {
  final p = _looks[n % _looks.length];
  final hair = switch (p.style) {
    'long' =>
      '<path d="M50 92c-6-52 14-70 50-70s56 18 50 70c-2 26 6 46 4 58H46c-2-12 6-32 4-58z" fill="${p.hair}"/>',
    'bun' =>
      '<circle cx="100" cy="24" r="17" fill="${p.hair}"/><path d="M56 88c-4-38 14-56 44-56s48 18 44 56z" fill="${p.hair}"/>',
    _ => '<path d="M58 84c-4-38 14-54 42-54s46 16 42 54z" fill="${p.hair}"/>',
  };
  final fringe = p.style == 'cap'
      ? '<path d="M58 76c0-30 18-44 42-44s42 14 42 44z" fill="${p.top}"/><rect x="52" y="70" width="96" height="9" rx="4" fill="${p.top}"/>'
      : '<path d="M64 78c6-22 20-30 38-30 20 0 32 10 34 30-22-2-34-10-40-18-6 10-18 16-32 18z" fill="${p.hair}"/>';
  return _svg(
    200,
    200,
    '''
<rect width="200" height="200" fill="${p.back}"/>
$hair
<path d="M30 200c4-38 30-52 70-52s66 14 70 52z" fill="${p.top}"/>
<path d="M84 126h32v26c-8 10-24 10-32 0z" fill="${p.skin}"/>
<ellipse cx="100" cy="94" rx="35" ry="42" fill="${p.skin}"/>
$fringe
<g fill="#2a1c15"><circle cx="87" cy="96" r="3.2"/><circle cx="113" cy="96" r="3.2"/></g>
<path d="M88 114c7 7 17 7 24 0" fill="none" stroke="#6d3b2a" stroke-width="3" stroke-linecap="round"/>''',
  );
}

/// The camera picture: a drawn room with what SENSE has found in it marked the way it marks
/// a real one.
String cameraView(
  String room,
  List<({String name, String zone, double? feet})> things,
) {
  final boxes = StringBuffer();
  final rows = <int, int>{};
  for (final t in things.take(4)) {
    final x = t.zone.contains('left') ? 24 : (t.zone.contains('right') ? 332 : 178);
    final row = rows[x] = (rows[x] ?? -1) + 1;
    final y = (x == 178 ? 122 : 34) + row * 72;
    final label = '${t.name}${t.feet == null ? '' : ', ${t.feet!.round()} ft'}';
    boxes.write(
      '''
<rect x="$x" y="$y" width="124" height="44" rx="6" fill="#fff6e4" fill-opacity=".55" stroke="#c98a2b" stroke-width="3"/>
<rect x="$x" y="${y - 20}" width="${18 + label.length * 6.6}" height="20" rx="4" fill="#c98a2b"/>
<text x="${x + 8}" y="${y - 6}" font-size="12.5" fill="#fff">${_escape(label)}</text>''',
    );
  }
  return _svg(
    480,
    270,
    '''
<rect width="480" height="180" fill="#ead9bd"/><rect y="180" width="480" height="90" fill="#b98b62"/>
<path d="M0 180h480" stroke="#8f6643" stroke-width="3"/>
<rect x="196" y="36" width="88" height="62" rx="4" fill="#cfe0d8" stroke="#8f6643" stroke-width="5"/>
<path d="M240 36v62M196 67h88" stroke="#8f6643" stroke-width="4"/>
$boxes
<text x="14" y="258" font-size="13" fill="#fff">A drawing of the $room, not a real camera</text>''',
  );
}

String _svg(int w, int h, String body) =>
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 $w $h" width="$w" height="$h" font-family="sans-serif">$body</svg>';

String _escape(String s) => s
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('"', '&quot;');
