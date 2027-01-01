/// The home's floor plan in steps, and routes through it.
///
/// A plan is a list of straight walks between named spots, each with a direction
/// as drawn on the plan and a number of the user's own steps:
///
///     ["gate", "up", 4, "hall_low"]
///
/// Every walk can be taken both ways. Rooms and places (the stove, the bed) each
/// name the spot where you stand and which side of you the thing is on. Directions
/// are degrees: 0 = up, 90 = right, 180 = down, 270 = left.
library;

import 'dart:convert';
import 'dart:math' as math;

typedef Json = Map<String, dynamic>;

const dirs = <String, int>{
  'up': 0,
  'up-right': 45,
  'right': 90,
  'down-right': 135,
  'down': 180,
  'down-left': 225,
  'left': 270,
  'up-left': 315,
};

const movedPrefix = 'at_';
const maxMoveSteps = 30;

/// A plan or layout that cannot be used. The message can be shown as it is.
class PlanError implements Exception {
  PlanError(this.message);
  final String message;
  @override
  String toString() => message;
}

Json deepCopy(Json data) => jsonDecode(jsonEncode(data)) as Json;

/// Rounds halves to the even neighbour, so a step count is never biased upwards.
int roundEven(num v) {
  final f = v.floor();
  final rest = v - f;
  if (rest < 0.5) return f;
  if (rest > 0.5) return f + 1;
  return f.isEven ? f : f + 1;
}

double roundTo(num v, int digits) {
  final k = math.pow(10, digits);
  final s = v * k;
  if ((s - s.floor()) == 0.5 && s / k == v) return roundEven(s) / k;
  return double.parse(v.toStringAsFixed(digits));
}

final _notPlain = RegExp(r"[^a-z0-9' ]+");
final _spaces = RegExp(r'\s+');
final _edges = RegExp(r"^[ ']+|[ ']+$");
final _article = RegExp(r'^(?:the|a|an|our)\s+');

/// The form names are compared in: lower case, plain letters, no leading article.
String norm(Object? text) => '${text ?? ''}'
    .toLowerCase()
    .replaceAll('’', "'")
    .replaceAll(_notPlain, ' ')
    .replaceAll(_spaces, ' ')
    .replaceAll(_edges, '')
    .replaceFirst(_article, '');

String walkKey(String a, String b) => ([a, b]..sort()).join('|');

num wrap(num deg) => ((deg + 180) % 360) - 180;

/// "turn right", "turn halfway to your left", ..., or null for straight on.
/// Plain words, never degrees: people can turn by eighths of a circle, not by numbers.
String? turnWords(num delta) {
  final d = wrap(delta);
  final a = d.abs();
  final side = d > 0 ? 'right' : 'left';
  if (a < 25) return null;
  if (a >= 160) return 'turn around';
  if (a < 65) return 'turn halfway to your $side';
  if (a <= 115) return 'turn $side';
  return 'turn sharp $side, between $side and turning around';
}

String sideWords(num delta) {
  final d = wrap(delta);
  final a = d.abs();
  final side = d > 0 ? 'right' : 'left';
  if (a < 25) return 'in front of you';
  if (a >= 160) return 'behind you';
  if (a < 65) return 'ahead on your $side';
  if (a > 115) return 'behind you on your $side';
  return 'on your $side';
}

String stepsWords(num n) {
  final r = roundEven(n);
  return r == 1 ? '1 step' : '$r steps';
}

({double x, double y}) unit(num deg) {
  final r = deg * math.pi / 180;
  return (x: math.sin(r), y: math.cos(r));
}

/// A step count from the dashboard, in half steps.
double _steps(Object? n, String what, {double low = 0.5, double high = 60}) {
  if (n is! num || !n.isFinite || n < low || n > high) {
    throw PlanError(
      '$what: steps must be a number from ${_g(low)} to ${_g(high)}',
    );
  }
  return roundEven(n * 2) / 2;
}

String _g(double v) => v == v.roundToDouble() ? '${v.toInt()}' : '$v';

void _direction(Object? d, String what) {
  if (!dirs.containsKey(d)) {
    throw PlanError('$what: direction must be one of ${dirs.keys.join(', ')}');
  }
}

Json _object(Object? v, String what) {
  if (v is! Map) throw PlanError('$what must be an object');
  return v.cast<String, dynamic>();
}

// ------------------------------------------------------------ changes made on the dashboard

/// Doors moved on the map: each moved door gets a new walk in and a new walk out.
Json applyDoors(Json data, Json doorWalks) {
  if (doorWalks.isEmpty) return data;
  final out = deepCopy(data);
  final rooms = {
    for (final e in (out['rooms'] as Map).entries) norm(e.key): e.value as Map,
  };
  for (final MapEntry(key: room, value: raw) in doorWalks.entries) {
    final what = "moved door '$room'";
    final r = rooms[norm(room)];
    if (r == null || r['door'] == null) {
      throw PlanError('$what: not a room with a door');
    }
    if (raw is! Map || raw['in'] is! Map || raw['out'] is! Map) {
      throw PlanError(
        '$what: give the walk in to the door and the walk out of it',
      );
    }
    final door = r['door'];
    final walks = out['walks'] as List;
    final spots = {
      for (final w in walks) ...[w[0], w[3]],
    };
    final added = <List<dynamic>>[];
    for (final (side, end) in const [('in', 'from'), ('out', 'to')]) {
      final leg = raw[side] as Map;
      final other = leg[end];
      if (!spots.contains(other) || other == door) {
        throw PlanError('$what: the walk $side must use a walking spot');
      }
      _direction(leg['dir'], what);
      final n = _steps(leg['steps'], what);
      added.add(
        side == 'in'
            ? [other, leg['dir'], n, door]
            : [door, leg['dir'], n, other],
      );
    }
    out['walks'] = [
      for (final w in walks)
        if (w[0] != door && w[3] != door) w,
      ...added,
    ];
  }
  return out;
}

final _pathSpot = RegExp(r'^path_[0-9]{1,3}$');

/// Walking paths drawn on the map, and step counts changed there.
Json applyPaths(Json data, List<dynamic> paths, Json steps) {
  if (paths.isEmpty && steps.isEmpty) return data;
  final out = deepCopy(data);
  final walks = out['walks'] as List;
  for (final MapEntry(key: k, value: n) in steps.entries) {
    final wanted = (k.split('|')..sort()).join('|');
    final hit = walks
        .where((w) => walkKey(w[0] as String, w[3] as String) == wanted)
        .toList();
    if (hit.isEmpty) {
      throw PlanError("step change '$k': there is no walk between those spots");
    }
    final v = _steps(n, "step change '$k'");
    for (final w in hit) {
      w[2] = v;
    }
  }
  final spots = {
    for (final w in walks) ...[w[0] as String, w[3] as String],
  };
  final pairs = {
    for (final w in walks) walkKey(w[0] as String, w[3] as String),
  };
  for (final (i, raw) in paths.indexed) {
    final what = 'path ${i + 1}';
    if (raw is! Map) throw PlanError('$what must be an object');
    final a = raw['from'], b = raw['to'];
    if (a is! String || !spots.contains(a)) {
      throw PlanError('$what: it must start at a walking spot');
    }
    if (b is! String ||
        (!spots.contains(b) && !_pathSpot.hasMatch(b)) ||
        a == b) {
      throw PlanError(
        '$what: it must end at another walking spot or a new point',
      );
    }
    _direction(raw['dir'], what);
    final n = _steps(raw['steps'], what);
    if (!pairs.add(walkKey(a, b))) {
      throw PlanError('$what: there is already a path between those spots');
    }
    walks.add([a, raw['dir'], n, b]);
    spots.add(b);
  }
  return out;
}

final _newName = RegExp(r"^[a-z0-9][a-z0-9' ]{1,38}[a-z0-9']$");

/// Things added on the map (a second sofa). Each becomes a place SENSE can find by name.
Json applyAdded(Json data, Json added) {
  if (added.isEmpty) return data;
  final out = deepCopy(data);
  final places = out['places'] as Json, rooms = out['rooms'] as Json;
  final taken = {...places.keys.map(norm), ...rooms.keys.map(norm)};
  for (final v in [...places.values, ...rooms.values]) {
    taken.addAll(((v as Map)['aliases'] as List? ?? const []).map(norm));
  }
  final moved = <String, dynamic>{};
  for (final MapEntry(key: name, value: a) in added.entries) {
    final n = norm(name);
    if (!_newName.hasMatch(n)) {
      throw PlanError(
        "added '$name': use a name of 3 to 40 letters, like 'guest sofa'",
      );
    }
    if (!taken.add(n)) {
      throw PlanError(
        "added '$name': there is already a place or room called that",
      );
    }
    final thing = _object(a, "added '$name'");
    places[n] = <String, dynamic>{
      'stand': '',
      'side': 'up',
      'aliases': <String>[],
      'added': true,
    };
    moved[n] = {
      for (final k in const ['from', 'dir', 'steps']) k: thing[k],
    };
  }
  return applyMoves(out, moved);
}

/// Things moved on the map. Steps 0: stand at `from`, the thing is on that side of you.
/// Steps n: a new walking spot n steps that way, with the thing in front of you.
Json applyMoves(Json data, Json moved) {
  if (moved.isEmpty) return data;
  final out = deepCopy(data);
  final spots = {
    for (final w in data['walks'] as List) ...[w[0], w[3]],
  };
  final doors = {
    for (final r in (data['rooms'] as Map).values)
      if (r['door'] != null) r['door'],
  };
  final places = out['places'] as Json;
  final byNorm = {for (final k in places.keys) norm(k): k};
  for (final MapEntry(key: name, value: raw) in moved.entries) {
    final what = "moved '$name'";
    final key = byNorm[norm(name)];
    if (key == null) throw PlanError('$what: not a place in the floor plan');
    final m = _object(raw, what);
    final from = m['from'];
    if (!spots.contains(from) ||
        doors.contains(from) ||
        '$from'.startsWith(movedPrefix)) {
      throw PlanError('$what: start from a walking spot inside a room');
    }
    _direction(m['dir'], what);
    final n = _steps(
      m.containsKey('steps') ? m['steps'] : 0,
      what,
      low: 0,
      high: maxMoveSteps.toDouble(),
    );
    final place = Json.of(places[key] as Json)
      ..remove('facing')
      ..remove('back_to_it');
    if ((m['steps'] as num? ?? 0) > 0) {
      final spot =
          movedPrefix +
          norm(key)
              .replaceAll(RegExp('[^a-z0-9]+'), '_')
              .replaceAll(RegExp(r'^_+|_+$'), '');
      (out['walks'] as List).add([from, m['dir'], math.max(n, 0.5), spot]);
      place['stand'] = spot;
    } else {
      place['stand'] = from;
    }
    place['side'] = m['dir'];
    places[key] = place;
  }
  return out;
}

// ------------------------------------------------------------ the plan

class Hop {
  const Hop(this.to, this.dir, this.steps);
  final String to;
  final int dir;
  final double steps;
}

class Leg {
  Leg(this.dir, this.steps, this.to);
  final int dir;
  double steps;
  String to;

  /// Things beside a spot you walk through: after how many steps, what, on which side.
  final List<({double after, String name, num side})> passes = [];
  final List<String> through = [];
}

class WalkRoute {
  WalkRoute(this.start, this.startFacing, this.legs);
  final String start;
  final int startFacing;
  final List<Leg> legs;
  double get totalSteps => legs.fold(0, (sum, l) => sum + l.steps);

  List<String> get spots => [
    start,
    for (final l in legs) ...[...l.through, l.to],
  ];
}

class Match {
  const Match(
    this.kind,
    this.name, {
    this.stand = '',
    this.side,
    this.room = '',
    this.backToIt = false,
    this.facing,
  });
  final String kind; // room | place | ambiguous
  final String name;
  final String stand;
  final int? side;
  final String room;
  final bool backToIt;
  final int? facing;
}

class FloorPlan {
  FloorPlan(
    this.base, {
    Json? moved,
    Json? added,
    List<dynamic>? paths,
    Json? steps,
    Json? doorWalks,
  }) : moved = moved ?? {},
       added = added ?? {},
       paths = paths ?? [],
       steps = steps ?? {},
       doorWalks = doorWalks ?? {} {
    data = applyMoves(
      applyAdded(
        applyPaths(applyDoors(base, this.doorWalks), this.paths, this.steps),
        this.added,
      ),
      this.moved,
    );
    for (final w in data['walks'] as List) {
      final a = w[0] as String, b = w[3] as String;
      final deg = dirs[w[1]], n = (w[2] as num).toDouble();
      if (deg == null || n <= 0 || n > 60) {
        throw PlanError('walk $w is not usable');
      }
      (next[a] ??= []).add(Hop(b, deg, n));
      (next[b] ??= []).add(Hop(a, (deg + 180) % 360, n));
    }
    if (next.isEmpty) throw PlanError('the plan has no walks');
    pos = _firstPositions();
    for (final MapEntry(key: name, value: r)
        in (data['rooms'] as Json).entries) {
      _checkSpot(r['stand'], 'room $name');
      if (r['door'] != null) _checkSpot(r['door'], 'room $name door');
      rooms[norm(name)] = {...r as Json, 'name': name};
    }
    for (final MapEntry(key: name, value: p)
        in (data['places'] as Json).entries) {
      _checkSpot(p['stand'], 'place $name');
      _direction(p['side'], 'place $name');
      places[norm(name)] = {...p as Json, 'name': name};
    }
    _nameThings();
    _assignRooms();
    if (_reachable(next.keys.first).length != next.length) {
      throw PlanError('some spots cannot be reached from the others');
    }
    if (this.paths.isNotEmpty || this.doorWalks.isNotEmpty) {
      // a drawn path or a moved door must not join two rooms except through a door
      for (final MapEntry(key: spot, value: room) in FloorPlan(
        base,
      ).roomKeyOf.entries) {
        if (roomKeyOf[spot] != room) {
          throw PlanError(
            'a path joins two rooms without going through a door: paths between rooms must start or end at a '
            'door, and a moved door needs a hall spot on one side and a spot in its room on the other',
          );
        }
      }
    }
  }

  final Json base;
  final Json moved, added, steps, doorWalks;
  final List<dynamic> paths;
  late final Json data;

  /// Every walk, from both of its ends.
  final Map<String, List<Hop>> next = {};
  late final Map<String, ({double x, double y})> pos;
  final Map<String, Json> rooms = {}, places = {};
  final Map<String, String?> roomKeyOf = {};
  final Map<String, ({bool room, String key})> _names = {};

  List<List<dynamic>> get walks =>
      (data['walks'] as List).cast<List<dynamic>>();
  String? get hallKey =>
      rooms.keys.where((k) => rooms[k]!['door'] == null).firstOrNull;
  Set<String> get doorSpots => {
    for (final r in rooms.values)
      if (r['door'] != null) r['door'] as String,
  };
  String? roomOf(String spot) => rooms[roomKeyOf[spot]]?['name'] as String?;

  void _checkSpot(Object? spot, String what) {
    if (!next.containsKey(spot)) {
      throw PlanError("$what: spot '$spot' is not in any walk");
    }
  }

  Set<String> _reachable(String start, {String? notThrough}) {
    final seen = {start}, todo = [start];
    while (todo.isNotEmpty) {
      for (final h in next[todo.removeLast()]!) {
        if (h.to != notThrough && seen.add(h.to)) todo.add(h.to);
      }
    }
    return seen;
  }

  Map<String, ({double x, double y})> _firstPositions() {
    final first = next.keys.first;
    final out = {first: (x: 0.0, y: 0.0)};
    final todo = [first];
    while (todo.isNotEmpty) {
      final a = todo.removeLast();
      for (final h in next[a]!) {
        if (out.containsKey(h.to)) continue;
        final u = unit(h.dir);
        out[h.to] = (
          x: out[a]!.x + h.steps * u.x,
          y: out[a]!.y + h.steps * u.y,
        );
        todo.add(h.to);
      }
    }
    return out;
  }

  /// A room with a door owns what lies beyond it. Everything else, doorways too, is the hall.
  void _assignRooms() {
    for (final MapEntry(key: key, value: r) in rooms.entries) {
      if (r['door'] == null) continue;
      for (final s in _reachable(
        r['stand'] as String,
        notThrough: r['door'] as String,
      )) {
        roomKeyOf[s] = key;
      }
    }
    final hall = hallKey;
    for (final s in next.keys) {
      roomKeyOf.putIfAbsent(s, () => hall);
    }
    for (final d in doorSpots) {
      roomKeyOf[d] = hall;
    }
  }

  void _nameThings() {
    void add(Map<String, Json> from, bool room) {
      for (final MapEntry(key: key, value: v) in from.entries) {
        for (final n in [
          key,
          ...(v['aliases'] as List? ?? const []).map(norm),
        ]) {
          _names.putIfAbsent(n, () => (room: room, key: key));
        }
      }
    }

    add(rooms, true);
    add(places, false);
    for (final n in _names.keys.toList()) {
      _names.putIfAbsent(n.replaceAll("'", ''), () => _names[n]!);
    }
  }

  /// A room or place by any of its names, or null.
  Match? find(String text) {
    final t = norm(text);
    if (t.isEmpty) return null;
    for (final c in [
      t,
      t.replaceAll("'", ''),
      if (t.startsWith('my ')) t.substring(3),
    ]) {
      if ((data['ambiguous'] as Map? ?? const {}).keys.any((k) => norm(k) == c)) {
        return Match('ambiguous', c);
      }
      final hit = _names[c];
      if (hit != null) return _match(hit.room, hit.key);
    }
    return null;
  }

  Match _match(bool room, String key) {
    if (room) {
      final r = rooms[key]!;
      return Match(
        'room',
        r['name'] as String,
        stand: r['stand'] as String,
        room: r['name'] as String,
      );
    }
    final p = places[key]!;
    final stand = p['stand'] as String;
    return Match(
      'place',
      p['name'] as String,
      stand: stand,
      side: dirs[p['side']],
      room: roomOf(stand) ?? '',
      backToIt: p['back_to_it'] == true,
      facing: dirs[p['facing']],
    );
  }

  /// The name of the room whose door this spot is, or null.
  String? doorRoom(String spot) => rooms.values
      .where((r) => r['door'] == spot)
      .map((r) => r['name'] as String)
      .firstOrNull;

  /// The way you face standing in a doorway, looking into the room or out of it.
  int doorFacing(String door, {required bool inward}) {
    final room = rooms.keys.firstWhere((k) => rooms[k]!['door'] == door);
    for (final h in next[door]!) {
      if ((roomKeyOf[h.to] == room) == inward) return h.dir;
    }
    return next[door]!.first.dir;
  }

  /// The shortest way in steps, with a small cost for each turn, as straight legs.
  WalkRoute route(String start, String goal, int facing) {
    const turnCost = 1.5; // a turn is harder than a step when you can't see
    final best = {(start, facing): 0.0};
    final from = <(String, int), ({String spot, int facing, Hop hop})>{};
    final open = [(0.0, start, facing)];
    (String, int)? end;
    while (open.isNotEmpty) {
      open.sort((a, b) {
        final c = a.$1.compareTo(b.$1);
        if (c != 0) return c;
        final s = a.$2.compareTo(b.$2);
        return s != 0 ? s : a.$3.compareTo(b.$3);
      });
      final (cost, spot, face) = open.removeAt(0);
      if (cost > (best[(spot, face)] ?? double.infinity)) continue;
      if (spot == goal) {
        end = (spot, face);
        break;
      }
      for (final h in next[spot]!) {
        final c = cost + h.steps + turnCost * wrap(h.dir - face).abs() / 90.0;
        final key = (h.to, h.dir);
        if (c < (best[key] ?? 1e9) - 1e-9) {
          best[key] = c;
          from[key] = (spot: spot, facing: face, hop: h);
          open.add((c, h.to, h.dir));
        }
      }
    }
    if (end == null) throw PlanError('no way from $start to $goal');
    final hops = <({String from, Hop hop})>[];
    for (var k = end; from.containsKey(k);) {
      final f = from[k]!;
      hops.add((from: f.spot, hop: f.hop));
      k = (f.spot, f.facing);
    }
    final legs = <Leg>[];
    for (final h in hops.reversed) {
      if (legs.isNotEmpty && legs.last.dir == h.hop.dir) {
        final leg = legs.last;
        leg.passes.addAll(_passing(h.from, h.hop.dir, leg.steps));
        leg.through.add(h.from);
        leg.steps += h.hop.steps;
        leg.to = h.hop.to;
      } else {
        legs.add(Leg(h.hop.dir, h.hop.steps, h.hop.to));
      }
    }
    return WalkRoute(start, facing, legs);
  }

  Iterable<({double after, String name, num side})> _passing(
    String spot,
    int dir,
    double after,
  ) => [
    for (final p in places.values)
      if (p['stand'] == spot && p['back_to_it'] != true)
        (
          after: after,
          name: p['name'] as String,
          side: wrap(dirs[p['side']]! - dir),
        ),
  ].where((p) => p.side.abs() >= 60 && p.side.abs() <= 120).take(1);
}
