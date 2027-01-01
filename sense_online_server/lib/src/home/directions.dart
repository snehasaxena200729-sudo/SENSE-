/// "Take me to the kitchen": step-by-step directions from the floor plan, in the
/// words SENSE speaks. One straight stretch at a time, with the turn that follows it.
library;

import 'floor_plan.dart';

String about(num n) =>
    roundEven(n) <= 2 ? stepsWords(n) : 'about ${stepsWords(n)}';

/// How SENSE names a place to the person it helps: "your bed", "the kitchen".
String the(String name) {
  if (name.startsWith('my ')) return 'your ${name.substring(3)}';
  if (name.startsWith('your ')) return name;
  return "the $name";
}

String _cap(String s) => s[0].toUpperCase() + s.substring(1);
String _or(List<String> o) => o.length == 1
    ? o.first
    : '${o.sublist(0, o.length - 1).join(', ')} or ${o.last}';

class Directions {
  Directions._(this.goal, this.lines, this.route);

  final Match goal;

  /// What SENSE says, in order. The first line places the person, the rest walk them.
  final List<String> lines;
  final WalkRoute? route;

  /// [hazards]: walk key to the things the guardian marked near it.
  factory Directions.between(
    FloorPlan plan,
    Match start,
    Match goal,
    Map<String, List<String>> hazards,
  ) {
    final String spot, anchor;
    final int facing;
    if (start.kind == 'room') {
      if (goal.kind == 'room' && start.name == goal.name) {
        return Directions._(goal, [
          'You are already in ${the(goal.name)}.',
        ], null);
      }
      final door = plan.rooms[norm(start.name)]!['door'] as String?;
      if (door == null) {
        return Directions._(goal, [
          'From ${start.name}, Sense needs a place to start, like a door or a thing in it. Pick one of those instead.',
        ], null);
      }
      final inward = goal.room == start.name;
      spot = door;
      facing = plan.doorFacing(door, inward: inward);
      anchor =
          'Go to the door of ${the(start.name)} and stand in the doorway, '
          'facing ${inward ? 'into the room' : 'out of the room'}.';
    } else {
      spot = start.stand;
      if (start.backToIt) {
        facing = (start.side! + 180) % 360;
        anchor = 'Stand with your back to ${the(start.name)}.';
      } else if (start.facing != null) {
        facing = start.facing!;
        anchor =
            'Stand next to ${the(start.name)}, with it ${sideWords(start.side! - facing)}.';
      } else {
        facing = start.side!;
        anchor = 'Stand facing ${the(start.name)}.';
      }
    }
    if (spot == goal.stand) {
      final where = goal.side == null
          ? ''
          : ' It is ${sideWords(goal.side! - facing)}.';
      return Directions._(goal, [
        'You are already at ${the(goal.name)}.$where',
      ], null);
    }
    final route = plan.route(spot, goal.stand, facing);
    final lines = [
      'Okay, ${the(goal.name)}, ${about(route.totalSteps)} away. $anchor Then say ready.',
      for (var k = 0; k < route.legs.length; k++)
        _leg(plan, goal, route, k, hazards),
    ];
    return Directions._(goal, lines, route);
  }

  static String _leg(
    FloorPlan plan,
    Match goal,
    WalkRoute route,
    int k,
    Map<String, List<String>> hazards,
  ) {
    final legs = route.legs, leg = legs[k];
    final last = k == legs.length - 1;
    final parts = <String>[];
    var verb = 'Good. Now walk';
    if (k == 0) {
      final delta = leg.dir - route.startFacing;
      var turn = turnWords(delta);
      final aim = last ? null : _landmark(plan, leg.to);
      if (turn != null &&
          aim != null &&
          (turn.startsWith('turn halfway') || turn.startsWith('turn sharp'))) {
        // an in-between turn is hard to judge: give something to turn towards
        turn =
            'turn ${wrap(delta) > 0 ? 'right' : 'left'} until ${the(aim)} is in front of you';
      }
      if (turn != null) parts.add('Okay. ${_cap(turn)}.');
      verb = turn == null ? 'Okay. Walk straight' : 'Then walk';
    }
    final door = [
      ...leg.through,
      leg.to,
    ].map(plan.doorRoom).nonNulls.firstOrNull;
    final landmark = last ? null : _landmark(plan, leg.to);
    parts.add(
      '$verb ${about(leg.steps)}'
      '${door != null ? ', through ${the(door)} door' : ''}'
      '${landmark != null && door == null ? ', to ${the(landmark)}' : ''}.',
    );
    final warn = _hazardsOn(route, k, hazards);
    if (warn.isNotEmpty) parts.add('Careful: ${_or(warn)} on the way.');
    for (final p in leg.passes.take(2)) {
      parts.add(
        'After ${stepsWords(p.after)}, ${the(p.name)} is ${sideWords(p.side)}.',
      );
    }
    if (!last) {
      parts.add('Then ${turnWords(legs[k + 1].dir - leg.dir)}.');
    } else if (goal.side != null) {
      parts.add(
        "${_cap(the(goal.name))} will be ${sideWords(goal.side! - leg.dir)}. Then say I'm here.",
      );
    } else {
      parts.add("That is ${the(goal.name)}. Then say I'm here.");
    }
    return parts.join(' ');
  }

  static String? _landmark(FloorPlan plan, String spot) =>
      plan.doorRoom(spot) != null
      ? null
      : plan.places.values
            .where((p) => p['stand'] == spot && p['back_to_it'] != true)
            .map((p) => p['name'] as String)
            .firstOrNull;

  static List<String> _hazardsOn(
    WalkRoute route,
    int k,
    Map<String, List<String>> hazards,
  ) {
    final leg = route.legs[k];
    final spots = [
      k == 0 ? route.start : route.legs[k - 1].to,
      ...leg.through,
      leg.to,
    ];
    final out = <String>{};
    for (var i = 0; i + 1 < spots.length; i++) {
      out.addAll(hazards[walkKey(spots[i], spots[i + 1])] ?? const []);
    }
    return out.take(3).toList();
  }

  /// The state the dashboard's live map draws: on stretch [leg], with [started] false
  /// while the person is still being placed at the start.
  Json progress({required int leg, required bool started}) {
    final legs = route!.legs;
    return {
      'state': 'guiding',
      'goal': goal.name,
      'route': route!.spots,
      'leg': leg,
      'started': started,
      'at': leg == 0 ? route!.start : legs[leg - 1].to,
      'to': legs[leg].to,
      'steps_left': legs.skip(leg).fold(0.0, (sum, l) => sum + l.steps),
      'legs': [for (final l in legs) l.steps],
      'say': lines[started ? leg + 1 : 0],
    };
  }
}
