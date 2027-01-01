import 'dart:math' as math;

import '../home/directions.dart';
import '../home/floor_plan.dart';
import '../home/home_model.dart';

/// What is going on at home at one moment.
class Moment {
  const Moment({
    required this.room,
    required this.asked,
    required this.question,
    required this.answer,
    this.nav,
  });

  /// Where the person is: a room name from the floor plan.
  final String room;

  /// Seconds since the last question, the question, and what SENSE answered.
  final double asked;
  final String question, answer;

  /// The walk being guided, as the live map draws it. Null while they rest.
  final Json? nav;
}

/// Stands in for the camera and the microphone, which the online demo does not have.
///
/// The person rests in the hall, asks for the stove, walks there, goes on to bed, and comes
/// back, over and over. The walks are real: they are worked out from this household's own map,
/// so moving the stove or marking a hazard changes what SENSE says on the next round.
Moment momentAt(HomeModel home, Duration sinceStart) {
  final plan = home.plan;
  final parts = <({double length, Moment Function(double t) at})>[];

  void rest(String place, double seconds, String question, String answer) {
    final room = plan.find(place)!.room;
    parts.add((
      length: seconds,
      at: (t) =>
          Moment(room: room, asked: t + 8, question: question, answer: answer),
    ));
  }

  void walk(String from, String to, String question) {
    final d = Directions.between(
      plan,
      plan.find(from)!,
      plan.find(to)!,
      home.hazardWalks,
    );
    final route = d.route;
    if (route == null) return;
    const placing = 9.0;
    final ends = <double>[];
    var total = placing;
    for (final l in route.legs) {
      ends.add(total += math.max(7, l.steps * 1.6));
    }
    parts.add((
      length: total,
      at: (t) {
        final started = t >= placing;
        final leg = started
            ? ends.indexWhere((e) => t < e).clamp(0, ends.length - 1)
            : 0;
        final nav = d.progress(leg: leg, started: started);
        return Moment(
          room: plan.roomOf(nav['at'] as String)!,
          asked: t,
          question: question,
          answer: nav['say'] as String,
          nav: nav,
        );
      },
    ));
  }

  rest(
    'hall sofa',
    35,
    'Where are my keys?',
    'Your keys are on the dining table, about 6 feet away, ahead on your left.',
  );
  walk('hall sofa', 'stove', 'Take me to the stove');
  rest(
    'stove',
    35,
    'Is the gas on?',
    'I can see the stove in front of you. Its flame is off.',
  );
  walk('stove', 'my bed', 'Take me to my bed');
  rest(
    'my bed',
    30,
    'What do you see?',
    'Your bed is in front of you, and your cupboard is ahead on your left.',
  );
  walk('my bed', 'hall sofa', 'Take me to the hall sofa');

  final cycle = parts.fold(0.0, (sum, p) => sum + p.length);
  var t = (sinceStart.inMilliseconds / 1000) % cycle;
  for (final p in parts) {
    if (t < p.length) return p.at(t);
    t -= p.length;
  }
  return parts.first.at(0);
}
