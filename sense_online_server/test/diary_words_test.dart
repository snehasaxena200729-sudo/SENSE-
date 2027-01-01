import 'package:sense_online_server/src/household/clock.dart';
import 'package:sense_online_server/src/household/diary_words.dart';
import 'package:test/test.dart';

void main() {
  final at = DateTime.utc(2027);

  test('a reminder is said back to the person, in the past', () {
    expect(
      Happening(at, 'done', text: 'take my medicine').sentence('9 AM'),
      'At 9 AM, you took your medicine.',
    );
    expect(
      Happening(at, 'done', text: 'zip the bag').sentence('9 AM'),
      'At 9 AM, you marked done: zip the bag.',
    );
    expect(
      Happening(at, 'no_answer', text: 'take my medicine').sentence('9 AM'),
      'At 9 AM, the reminder to take your medicine got no answer.',
    );
  });

  test('only payments count as money spent', () {
    expect(Happening(at, 'paid', text: 'Anand Stores', amount: 250).spent, 250);
    expect(Happening(at, 'received', text: 'Meera', amount: 250).spent, isNull);
    expect(
      Happening(at, 'note', text: 'paid the milkman 1,060.50 rupees').spent,
      1060.5,
    );
    expect(Happening(at, 'note', text: 'gave Ravi ₹40').spent, 40);
    expect(Happening(at, 'note', text: 'the bill is 60 rupees').spent, isNull);
  });

  test('a note becomes one line', () {
    expect(cleanNote('  met Ravi.\nGood day! '), 'met Ravi, Good day');
    expect(cleanNote('...'), isEmpty);
    expect(cleanNote('a' * 300).length, 200);
  });

  test('amounts and times are said plainly', () {
    expect(rupees(1), '1 rupee');
    expect(rupees(250.5), '250 rupees 50 paise');
    expect(clockWords(0), '12 AM');
    expect(clockWords(21 * 60 + 5), '9:05 PM');
    expect(parseTime('24:00'), isNull);
    expect(parseTime('09:30'), 570);
  });
}
