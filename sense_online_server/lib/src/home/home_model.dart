/// The home as shapes: rooms, walls, doors and furniture.
///
/// The floor plan says how to walk. This turns it into a map you can look at: each
/// room a rectangle, each door a gap in a wall, each thing a box with a size and a
/// height. Coordinates are in steps: x to the right, y up. Rooms are
/// {x, y, w, h} (lower-left corner and size), things are {x, y, w, d, h_m} (centre,
/// size, and height in metres).
///
/// A saved layout is optional. Anything it leaves out is worked out from the plan.
library;

import 'dart:math' as math;

import 'floor_plan.dart';

const stepM = 0.7;
const wallHeightM = 2.8;
const _pad = 1.5; // steps between a room's outermost spot and its wall
const _doorWidth = 1.4;
const _joins = ['shared', 'side'];
const _hazards = {
  'stairs': 'stairs',
  'step': 'a step',
  'wet': 'a wet floor',
  'low': 'a low shelf',
  'edge': 'a sharp edge',
  'other': 'something in the way',
};
const _hazardNear =
    1.2; // steps: a hazard this close to a walk is warned about on it
const _maxHazards = 40;

/// Furniture in metres: long side, short side, height. The long side runs along the wall.
const _sizes = <(List<String>, (double, double, double))>[
  (['washroom', 'bathroom', 'toilet'], (1.6, 1.4, 2.4)),
  (['bed'], (2.0, 1.6, 0.5)),
  (['sofa'], (2.0, 0.9, 0.8)),
  (['cupboard', 'almirah', 'wardrobe'], (1.2, 0.6, 2.0)),
  (['fridge'], (0.7, 0.7, 1.7)),
  (['stove'], (0.7, 0.5, 0.95)),
  (['slab', 'counter'], (2.4, 0.6, 0.9)),
  (['sink'], (0.6, 0.5, 0.9)),
  (['tv'], (1.6, 0.45, 0.6)),
  (['mandir', 'temple'], (0.8, 0.5, 1.3)),
  (['pillar', 'column'], (0.45, 0.45, wallHeightM)),
  (['dressing'], (1.0, 0.45, 1.4)),
  (['study table', 'desk', 'computer'], (1.2, 0.6, 0.75)),
  (['corner table'], (0.6, 0.6, 0.75)),
  (['table'], (1.2, 0.7, 0.75)),
];

(double, double, double) _sizeFor(String name) {
  final n = norm(name);
  for (final (words, size) in _sizes) {
    if (words.any(n.contains)) return size;
  }
  return (0.8, 0.6, 0.8);
}

bool _isDoor(Json place) {
  final n = norm(place['name']);
  return place['back_to_it'] == true ||
      n.endsWith(' door') ||
      n.endsWith(' gate') ||
      n == 'gate';
}

double _num(Object? v, double low, double high, String what) {
  if (v is! num || !v.isFinite || v < low || v > high) {
    throw PlanError('$what must be a number between $low and $high');
  }
  return v.toDouble();
}

Json _map(Object? v, String what) {
  if (v == null) return {};
  if (v is! Map) throw PlanError('$what must be an object');
  return v.cast<String, dynamic>();
}

double _half(num v) => roundEven(v * 2) / 2;
double _quarter(num v) => roundEven(v * 4) / 4;

class Rect {
  Rect(this.x, this.y, this.w, this.h);
  factory Rect.of(Json r) => Rect(
    (r['x'] as num).toDouble(),
    (r['y'] as num).toDouble(),
    (r['w'] as num).toDouble(),
    (r['h'] as num).toDouble(),
  );
  double x, y, w, h;
  double get right => x + w;
  double get top => y + h;
  bool holds(double px, double py, [double margin = 0]) =>
      px >= x - margin &&
      px <= right + margin &&
      py >= y - margin &&
      py <= top + margin;
  (double, double) overlap(Rect b) => (
    math.min(right, b.right) - math.max(x, b.x),
    math.min(top, b.top) - math.max(y, b.y),
  );
  Json get json => {'x': x, 'y': y, 'w': w, 'h': h};
}

typedef Point = ({double x, double y});

/// Where every spot is, fitting all the walks at once: where two walks disagree a
/// little, each pulls a little. The main gate stays at (0, 0).
Map<String, Point> _solvePositions(FloorPlan plan) {
  final xs = {for (final e in plan.pos.entries) e.key: e.value.x};
  final ys = {for (final e in plan.pos.entries) e.key: e.value.y};
  final anchor = xs.containsKey('gate') ? 'gate' : xs.keys.first;
  final walks = [
    for (final w in plan.walks)
      () {
        final u = unit(dirs[w[1]]!);
        final n = (w[2] as num).toDouble();
        return (a: w[0] as String, b: w[3] as String, dx: u.x * n, dy: u.y * n);
      }(),
  ];
  for (var round = 0; round < 400; round++) {
    final ex = {for (final s in xs.keys) s: 0.0},
        ey = {for (final s in xs.keys) s: 0.0};
    final count = {for (final s in xs.keys) s: 0};
    for (final w in walks) {
      final gx = xs[w.b]! - xs[w.a]! - w.dx, gy = ys[w.b]! - ys[w.a]! - w.dy;
      ex[w.a] = ex[w.a]! + gx;
      ey[w.a] = ey[w.a]! + gy;
      ex[w.b] = ex[w.b]! - gx;
      ey[w.b] = ey[w.b]! - gy;
      count[w.a] = count[w.a]! + 1;
      count[w.b] = count[w.b]! + 1;
    }
    for (final s in xs.keys) {
      if (s == anchor || count[s] == 0) continue;
      xs[s] = xs[s]! + 0.5 * ex[s]! / count[s]!;
      ys[s] = ys[s]! + 0.5 * ey[s]! / count[s]!;
    }
  }
  final ax = xs[anchor]!, ay = ys[anchor]!;
  return {
    for (final s in xs.keys)
      s: (x: roundTo(xs[s]! - ax, 2) + 0.0, y: roundTo(ys[s]! - ay, 2) + 0.0),
  };
}

Rect _around(Iterable<Point> pts) {
  final xs = pts.map((p) => p.x), ys = pts.map((p) => p.y);
  final x0 = xs.reduce(math.min),
      x1 = xs.reduce(math.max),
      y0 = ys.reduce(math.min),
      y1 = ys.reduce(math.max);
  return Rect(x0 - _pad, y0 - _pad, x1 - x0 + 2 * _pad, y1 - y0 + 2 * _pad);
}

/// A first layout from the plan alone: rooms around their spots, things against walls.
Json _autoLayout(FloorPlan plan, Map<String, Point> pos) {
  final rooms = <String, Rect>{};
  final inward = {
    for (final MapEntry(key: k, value: r) in plan.rooms.entries)
      if (r['door'] != null)
        k: plan.doorFacing(r['door'] as String, inward: true),
  };
  for (final MapEntry(key: key, value: r) in plan.rooms.entries) {
    final pts = [
      for (final e in pos.entries)
        if (plan.roomKeyOf[e.key] == key) e.value,
    ];
    final rect = rooms[key] = _around(pts.isEmpty ? [pos[r['stand']]!] : pts);
    if (r['door'] == null) continue;
    _startAt(
      rect,
      inward[key]!,
      pos[r['door']]!.x,
      pos[r['door']]!.y,
      pos[r['door']]!.x,
      pos[r['door']]!.y,
    );
  }
  final hallKey = plan.hallKey;
  if (hallKey != null) {
    // the hall's walls run through the doorways of the rooms off it
    final doors = plan.doorSpots;
    final hall = rooms[hallKey] = _around([
      for (final e in pos.entries)
        if (plan.roomKeyOf[e.key] == hallKey && !doors.contains(e.key)) e.value,
    ]);
    final sides = <int, List<Point>>{};
    for (final MapEntry(key: k, value: deg) in inward.entries) {
      (sides[deg] ??= []).add(pos[plan.rooms[k]!['door']]!);
    }
    for (final MapEntry(key: deg, value: pts) in sides.entries) {
      final v = unit(deg);
      if (v.x.abs() >= v.y.abs()) {
        final edge = (pts.map((p) => p.x).toList()..sort())[pts.length ~/ 2];
        if (v.x > 0) {
          hall.w = edge - hall.x;
        } else {
          hall.w = hall.x + hall.w - edge;
          hall.x = edge;
        }
      } else {
        final edge = (pts.map((p) => p.y).toList()..sort())[pts.length ~/ 2];
        if (v.y > 0) {
          hall.h = edge - hall.y;
        } else {
          hall.h = hall.y + hall.h - edge;
          hall.y = edge;
        }
      }
    }
    for (final MapEntry(key: k, value: deg) in inward.entries) {
      // each room starts at the hall wall its door is in
      _startAt(rooms[k]!, deg, hall.right, hall.top, hall.x, hall.y);
    }
  }
  // rooms must not overlap: split each overlap down the middle of its thinner side
  final keys = rooms.keys.toList();
  for (var i = 0; i < keys.length; i++) {
    for (final other in keys.skip(i + 1)) {
      final a = rooms[keys[i]]!, b = rooms[other]!;
      final (ox, oy) = a.overlap(b);
      if (ox <= 0 || oy <= 0) continue;
      if (ox <= oy) {
        final (left, right) = a.x < b.x ? (a, b) : (b, a);
        final mid =
                (math.max(left.x, right.x) +
                    math.min(left.right, right.right)) /
                2,
            end = right.right;
        left.w = mid - left.x;
        right
          ..x = mid
          ..w = end - mid;
      } else {
        final (low, high) = a.y < b.y ? (a, b) : (b, a);
        final mid = (math.max(low.y, high.y) + math.min(low.top, high.top)) / 2,
            end = high.top;
        low.h = mid - low.y;
        high
          ..y = mid
          ..h = end - mid;
      }
    }
  }
  for (final r in rooms.values) {
    r
      ..x = _half(r.x)
      ..y = _half(r.y)
      ..w = math.max(_half(r.w), 1)
      ..h = math.max(_half(r.h), 1);
  }
  return {
    'step_m': stepM,
    'wall_height_m': wallHeightM,
    'rooms': {for (final e in rooms.entries) e.key: e.value.json},
    'items': {
      for (final MapEntry(key: k, value: p) in plan.places.entries)
        if (!_isDoor(p)) k: _autoItem(plan, pos, rooms, p),
    },
  };
}

/// Moves the wall a room is entered through: to [right]/[top] for a room that lies that way,
/// to [left]/[bottom] for one that lies the other way.
void _startAt(
  Rect r,
  int deg,
  double right,
  double top,
  double left,
  double bottom,
) {
  final v = unit(deg);
  if (v.x.abs() >= v.y.abs()) {
    if (v.x > 0) {
      final end = r.right;
      r
        ..x = right
        ..w = end - right;
    } else {
      r.w = left - r.x;
    }
  } else if (v.y > 0) {
    final end = r.top;
    r
      ..y = top
      ..h = end - top;
  } else {
    r.h = bottom - r.y;
  }
}

Json _autoItem(
  FloorPlan plan,
  Map<String, Point> pos,
  Map<String, Rect> rooms,
  Json p,
) {
  final s = pos[p['stand']]!, v = unit(dirs[p['side']]!);
  final (long, short, height) = _sizeFor(p['name'] as String);
  final alongX =
      v.y.abs() >= v.x.abs(); // in front or behind: the long side runs along x
  final w = (alongX ? long : short) / stepM,
      d = (alongX ? short : long) / stepM;
  final size = {'w': roundTo(w, 2), 'd': roundTo(d, 2), 'h_m': height};
  if (norm(p['name']).contains('pillar') || norm(p['name']) == 'column') {
    return {
      'x': _quarter(s.x + v.x * 0.8),
      'y': _quarter(s.y + v.y * 0.8),
      ...size,
    };
  }
  final depth = alongX ? d : w;
  var reach = 1.0 + depth / 2;
  final room = rooms[plan.roomKeyOf[p['stand']]];
  if (room != null) {
    // against the wall on that side, if it is close
    final gap = v.x.abs() > v.y.abs()
        ? ((v.x > 0 ? room.right : room.x) - s.x).abs()
        : ((v.y > 0 ? room.top : room.y) - s.y).abs();
    if (gap <= 3.5) reach = math.max(0.6, gap - depth / 2);
  }
  return {
    'x': _quarter(s.x + v.x * reach),
    'y': _quarter(s.y + v.y * reach),
    ...size,
  };
}

double _distToWalk(double px, double py, Point a, Point b) {
  final dx = b.x - a.x, dy = b.y - a.y, len = dx * dx + dy * dy;
  final t = len == 0
      ? 0.0
      : (((px - a.x) * dx + (py - a.y) * dy) / len).clamp(0.0, 1.0);
  final ex = px - a.x - t * dx, ey = py - a.y - t * dy;
  return math.sqrt(ex * ex + ey * ey);
}

final _hazardNote = RegExp(r"^[\p{L}\p{N}_ '’,.\-]*$", unicode: true);

class HomeModel {
  HomeModel(this.plan, [Json? saved])
    : isSaved = saved != null && saved.isNotEmpty {
    pos = _solvePositions(plan);
    auto = _autoLayout(plan, pos);
    layout = _merge(saved ?? {});
    _rooms = {
      for (final e in (layout['rooms'] as Map).entries)
        e.key as String: Rect.of(e.value as Json),
    };
    warnings = _check();
  }

  /// The plan with a saved layout's changes: things moved or added, paths drawn, doors moved.
  factory HomeModel.load(Json basePlan, Json? saved) {
    final s = saved ?? const {};
    return HomeModel(
      FloorPlan(
        basePlan,
        moved: _map(s['moved'], 'moved things'),
        added: _map(s['added'], 'added things'),
        paths: switch (s['paths']) {
          null => [],
          final List<dynamic> l => l,
          _ => throw PlanError('paths must be a list'),
        },
        steps: _map(s['steps'], 'step changes'),
        doorWalks: _map(s['door_walks'], 'moved doors'),
      ),
      saved,
    );
  }

  /// Checks a layout sent by the dashboard. Anything it leaves out stays as it is now.
  HomeModel withLayout(Json sent) {
    try {
      return HomeModel.load(plan.base, {
        'moved': plan.moved,
        'added': plan.added,
        'paths': plan.paths,
        'steps': plan.steps,
        'door_walks': plan.doorWalks,
        ...sent,
      });
    } on TypeError {
      throw PlanError('the layout has a value of the wrong kind');
    }
  }

  final FloorPlan plan;
  final bool isSaved;
  late final Map<String, Point> pos;
  late final Json auto, layout;
  late final List<String> warnings;
  late final Map<String, Rect> _rooms;

  Json _merge(Json l) {
    final rooms = _named(_map(l['rooms'], 'rooms'), plan.rooms, 'a room');
    final items = _named(_map(l['items'], 'items'), plan.places, 'a place');
    final doorNames = {
      for (final r in plan.rooms.values)
        if (r['door'] != null) norm('${r['name']} door'),
      for (final p in plan.places.values)
        if (_isDoor(p)) norm(p['name']),
    };
    return {
      'step_m': _num(l['step_m'] ?? stepM, 0.3, 1.2, 'step_m'),
      'wall_height_m': _num(
        l['wall_height_m'] ?? wallHeightM,
        2,
        5,
        'wall_height_m',
      ),
      'rooms': {
        for (final MapEntry(key: k, value: first)
            in (auto['rooms'] as Json).entries)
          k: () {
            final r = _map(rooms[k] ?? first, 'room $k');
            return {
              'x': _num(r['x'], -200, 200, '$k x'),
              'y': _num(r['y'], -200, 200, '$k y'),
              'w': _num(r['w'], 1, 80, '$k width'),
              'h': _num(r['h'], 1, 80, '$k depth'),
            };
          }(),
      },
      'items': {
        for (final MapEntry(key: k, value: first)
            in (auto['items'] as Json).entries)
          k: () {
            final it = _map(items[k] ?? first, k);
            return {
              'x': _num(it['x'], -200, 200, '$k x'),
              'y': _num(it['y'], -200, 200, '$k y'),
              'w': _num(it['w'], 0.2, 20, '$k width'),
              'd': _num(it['d'], 0.2, 20, '$k depth'),
              'h_m': _num(it['h_m'] ?? first['h_m'], 0.1, 5, '$k height'),
            };
          }(),
      },
      'moved': plan.moved,
      'added': plan.added,
      'paths': plan.paths,
      'steps': plan.steps,
      'door_walks': plan.doorWalks,
      'doors': {
        for (final MapEntry(key: name, value: raw) in _map(
          l['doors'],
          'doors',
        ).entries)
          if (doorNames.contains(norm(name)))
            norm(name): () {
              final pt = _map(raw, "door '$name'");
              return {
                'x': _num(pt['x'], -200, 200, '$name x'),
                'y': _num(pt['y'], -200, 200, '$name y'),
              };
            }()
          else
            '': throw PlanError("'$name' is not a door on the map"),
      },
      'joins': {
        for (final MapEntry(key: pair, value: how) in _map(
          l['joins'],
          'joins',
        ).entries)
          _join(pair): _joinKind(pair, how),
      },
      'hazards': _hazardList(l['hazards']),
      'background': null, // the online edition keeps no uploaded pictures
      'measured': {
        for (final MapEntry(key: k, value: raw) in _map(
          l['measured'],
          'measured',
        ).entries)
          _room(k): () {
            final m = _map(raw, "measured '$k'");
            return {
              'w_m': _num(m['w_m'], 0.5, 60, 'measured $k width'),
              'h_m': _num(m['h_m'], 0.5, 60, 'measured $k depth'),
              'source': 'sensor',
              'at': _num(m['at'] ?? 0, 0, 1e11, 'measured $k time'),
            };
          }(),
      },
    };
  }

  static Json _named(Json given, Map<String, Json> known, String what) => {
    for (final MapEntry(key: k, value: v) in given.entries)
      if (known.containsKey(norm(k)))
        norm(k): v
      else
        '': throw PlanError("'$k' is not $what in the floor plan"),
  };

  String _room(String name) => plan.rooms.containsKey(norm(name))
      ? norm(name)
      : throw PlanError("'$name' is not a room on the map");

  String _join(String pair) {
    final parts = pair.split('|').map(norm).toList()..sort();
    if (parts.length != 2 ||
        parts[0] == parts[1] ||
        !parts.every(plan.rooms.containsKey)) {
      throw PlanError("join '$pair' must name two rooms, like 'hall|kitchen'");
    }
    return parts.join('|');
  }

  String _joinKind(String pair, Object? how) => _joins.contains(how)
      ? how as String
      : throw PlanError("join '$pair' must be one of: ${_joins.join(', ')}");

  static List<Json> _hazardList(Object? raw) {
    if (raw == null) return [];
    if (raw is! List || raw.length > _maxHazards) {
      throw PlanError('hazards must be a list of at most $_maxHazards');
    }
    return [
      for (final (i, h) in raw.indexed)
        () {
          final hz = _map(h, 'hazard ${i + 1}');
          final note = hz['note'] ?? '';
          if (!_hazards.containsKey(hz['kind'])) {
            throw PlanError(
              'hazard ${i + 1}: kind must be one of ${_hazards.keys.join(', ')}',
            );
          }
          if (note is! String ||
              note.length > 60 ||
              !_hazardNote.hasMatch(note)) {
            throw PlanError(
              'hazard ${i + 1}: the note must be up to 60 letters',
            );
          }
          return {
            'kind': hz['kind'],
            'x': _num(hz['x'], -200, 200, 'hazard ${i + 1} x'),
            'y': _num(hz['y'], -200, 200, 'hazard ${i + 1} y'),
            'note': note.trim(),
          };
        }(),
    ];
  }

  /// Things that look wrong but don't stop the map from working.
  List<String> _check() {
    final keys = _rooms.keys.toList(), doors = plan.doorSpots;
    String room(String k) => plan.rooms[k]!['name'] as String;
    return [
      for (var i = 0; i < keys.length; i++)
        for (final b in keys.skip(i + 1))
          if (_rooms[keys[i]]!.overlap(_rooms[b]!) case (
            final ox,
            final oy,
          ) when ox > 0.25 && oy > 0.25)
            '${room(keys[i])} and ${room(b)} overlap.',
      for (final MapEntry(key: spot, value: p) in pos.entries)
        if (_rooms[plan.roomKeyOf[spot]] case final r?
            when !doors.contains(spot) && !r.holds(p.x, p.y, 0.25))
          '${_spotLabel(spot)} is outside ${room(plan.roomKeyOf[spot]!)}.',
      for (final MapEntry(key: k, value: it)
          in (layout['items'] as Json).entries)
        if (plan.roomKeyOf[plan.places[k]!['stand']] case final key?
            when !_rooms[key]!.holds(
              it['x'] as double,
              it['y'] as double,
              0.25,
            ))
          'The ${plan.places[k]!['name']} is outside ${room(key)}.',
    ];
  }

  String _spotLabel(String spot) {
    final place = plan.places.values
        .where((p) => p['stand'] == spot)
        .firstOrNull;
    if (place != null) return 'The spot by the ${place['name']}';
    final room = plan.rooms.values.where((r) => r['stand'] == spot).firstOrNull;
    return room != null
        ? 'The middle of ${room['name']}'
        : 'Walking spot $spot';
  }

  /// Walk key to the hazards within [_hazardNear] steps of it, in the words SENSE says.
  Map<String, List<String>> get hazardWalks {
    final out = <String, List<String>>{};
    for (final hz in layout['hazards'] as List) {
      final note = hz['note'] as String;
      final lower = note.toLowerCase();
      final words = hz['kind'] == 'other' && note.isNotEmpty
          ? (const ['a ', 'an ', 'the ', 'my '].any(lower.startsWith)
                ? (lower.startsWith('my ') ? 'your ${note.substring(3)}' : note)
                : 'the $note')
          : '${_hazards[hz['kind']]}${note.isEmpty ? '' : ' ($note)'}';
      for (final w in plan.walks) {
        final a = w[0] as String, b = w[3] as String;
        if (_distToWalk(
              hz['x'] as double,
              hz['y'] as double,
              pos[a]!,
              pos[b]!,
            ) >
            _hazardNear) {
          continue;
        }
        final list = out[walkKey(a, b)] ??= [];
        if (!list.contains(words)) list.add(words);
      }
    }
    return out;
  }

  /// How a person would name a walking spot: "by the stove", "the middle of the kitchen".
  String _spotWords(String spot) {
    String mine(String s) => s.replaceFirst('the my ', 'my ');
    for (final p in plan.paths) {
      final name = p['name'];
      if (p['to'] == spot && name is String && name.trim().isNotEmpty) {
        final n = name.trim();
        return mine('at the ${n.length > 60 ? n.substring(0, 60) : n}');
      }
    }
    final door = plan.doorRoom(spot);
    if (door != null) return mine('the $door door');
    final names = [
      if (!spot.startsWith(movedPrefix))
        for (final p in plan.places.values)
          if (p['stand'] == spot) p['name'] as String,
    ];
    if (names.isNotEmpty) {
      return 'by ${names.take(2).map((n) => n.toLowerCase().startsWith('my ') ? n : 'the $n').join(' and ')}';
    }
    for (final r in plan.rooms.values) {
      if (r['stand'] == spot) return mine('the middle of the ${r['name']}');
    }
    return mine('a point in the ${plan.roomOf(spot)}');
  }

  /// Every door as a gap in a wall. Wall "x" runs along x.
  List<Json> get _doors {
    final moved = layout['doors'] as Map;
    final doorSpots = plan.doorSpots;
    final out = <Json>[];
    void add(
      String name,
      String roomKey,
      Point spot,
      double x,
      double y, {
      int? side,
      String? doorSpot,
    }) {
      final over = moved[norm(name)];
      if (over != null) {
        x = over['x'] as double;
        y = over['y'] as double;
      }
      final r = _rooms[roomKey]!;
      final gaps = [
        (x - r.x).abs(),
        (x - r.right).abs(),
        (y - r.y).abs(),
        (y - r.top).abs(),
      ];
      final near = gaps.indexOf(gaps.reduce(math.min));
      const half = _doorWidth / 2;
      if (near < 2) {
        x = near == 0 ? r.x : r.right;
        y = math.min(math.max(y, r.y + half), r.top - half);
      } else {
        y = near == 2 ? r.y : r.top;
        x = math.min(math.max(x, r.x + half), r.right - half);
      }
      out.add({
        'name': name,
        'x': roundTo(x, 2),
        'y': roundTo(y, 2),
        'wall': near < 2 ? 'y' : 'x',
        'width': _doorWidth,
        'room': plan.rooms[roomKey]!['name'],
        'outside': doorSpot == null,
        'spot': [spot.x, spot.y],
        'side': side,
        'room_key': roomKey,
        'door_spot': doorSpot,
        'moved': over != null,
      });
    }

    for (final MapEntry(key: key, value: r) in plan.rooms.entries) {
      if (r['door'] == null) continue;
      final p = pos[r['door']]!;
      add('${r['name']} door', key, p, p.x, p.y, doorSpot: r['door'] as String);
    }
    for (final p in plan.places.values) {
      if (!_isDoor(p) || doorSpots.contains(p['stand'])) continue;
      final roomKey = plan.roomKeyOf[p['stand']] ?? plan.hallKey;
      final r = _rooms[roomKey];
      if (r == null) continue;
      final s = pos[p['stand']]!, side = dirs[p['side']]!, v = unit(side);
      final sideways = v.x.abs() > v.y.abs();
      add(
        p['name'] as String,
        roomKey!,
        s,
        sideways ? (v.x > 0 ? r.right : r.x) : s.x,
        sideways ? s.y : (v.y > 0 ? r.top : r.y),
        side: side,
      );
    }
    return out;
  }

  List<Json> get _walks {
    final drawn = {
      for (final p in plan.paths)
        walkKey(p['from'] as String, p['to'] as String),
    };
    final base = {
      for (final w in plan.base['walks'] as List)
        walkKey(w[0] as String, w[3] as String): w[2],
    };
    return [
      for (final w in plan.walks)
        () {
          final key = walkKey(w[0] as String, w[3] as String);
          return {
            'a': w[0],
            'b': w[3],
            'dir': w[1],
            'steps': w[2],
            'key': key,
            'source': drawn.contains(key)
                ? 'drawn'
                : (base.containsKey(key) ? 'plan' : 'thing'),
            'plan_steps': base[key],
          };
        }(),
    ];
  }

  /// Every room and thing directions can start from or go to.
  List<String> get placeNames => ({
    for (final v in [...plan.rooms.values, ...plan.places.values])
      v['name'] as String,
  }.toList()..sort());

  /// Everything the dashboard draws in 2D and 3D.
  Json toJson() {
    List<double> at(Object? spot) => [pos[spot]!.x, pos[spot]!.y];
    final doors = plan.doorSpots;
    return {
      'layout': layout,
      'auto': auto,
      'saved': isSaved,
      'warnings': warnings,
      'rooms': [
        for (final MapEntry(key: k, value: r) in plan.rooms.entries)
          {
            'key': k,
            'name': r['name'],
            'door': r['door'] != null,
            'stand': at(r['stand']),
          },
      ],
      'items': [
        for (final k in (layout['items'] as Map).keys)
          () {
            final p = plan.places[k]!, stand = p['stand'] as String;
            return {
              'key': k,
              'name': p['name'],
              'added': p['added'] == true,
              'room': plan.roomOf(stand),
              'room_key': plan.roomKeyOf[stand],
              'stand': at(stand),
            };
          }(),
      ],
      'doors': _doors,
      'spots': [
        for (final MapEntry(key: s, value: p) in pos.entries)
          {
            'id': s,
            'x': p.x,
            'y': p.y,
            'room': plan.roomOf(s),
            'room_key': plan.roomKeyOf[s],
            'door': doors.contains(s),
            'moved': s.startsWith(movedPrefix),
            'label': _spotWords(s),
          },
      ],
      'moved': layout['moved'],
      'walks': _walks,
    };
  }
}
