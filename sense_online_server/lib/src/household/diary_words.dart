/// The diary's sentences. Each has one fixed shape and never guesses: a reminder that rang
/// without an answer is "got no answer", not "taken".
library;

/// What happened, before it is put into words.
class Happening {
  const Happening(
    this.at,
    this.kind, {
    this.text = '',
    this.amount,
    this.count = 1,
    this.byGuardian = false,
    this.id,
  });

  final DateTime at;

  /// done, no_answer, visit, stranger, paid, received, sos or note
  final String kind;
  final String text;
  final double? amount;
  final int count;
  final bool byGuardian;

  /// The diary entry's id, for notes, which can be deleted.
  final int? id;

  String get group => switch (kind) {
    'done' || 'no_answer' => 'reminder',
    'visit' || 'stranger' => 'people',
    'paid' || 'received' => 'money',
    _ => kind,
  };

  /// What left the person's pocket: a payment, or a note such as "paid the milkman 60 rupees".
  double? get spent => switch (kind) {
    'paid' => amount,
    'note' => _noteSpend(text),
    _ => null,
  };

  String sentence(String clock) => 'At $clock, ${_words()}.';

  String _words() {
    final money = amount == null ? '' : rupees(amount!);
    return switch (kind) {
      'done' =>
        _did(text) == null ? 'you marked done: $text' : 'you ${_did(text)}',
      'no_answer' => 'the reminder to ${_yours(text)} got no answer',
      'visit' => '$text was here',
      'stranger' =>
        count == 1
            ? "someone I didn't recognise was here"
            : "$count people I didn't recognise were here",
      'paid' => 'you paid $money to $text',
      'received' => 'you received $money from $text',
      'sos' =>
        byGuardian
            ? 'an emergency alert was raised from the dashboard'
            : 'you asked for help, and your guardian was told',
      _ => byGuardian ? 'your guardian noted: $text' : 'you noted: $text',
    };
  }
}

String rupees(double amount) {
  final whole = amount.truncate(), paise = ((amount - whole) * 100).round();
  return [
    if (whole > 0 || paise == 0) '$whole rupee${whole == 1 ? '' : 's'}',
    if (paise > 0) '$paise paise',
  ].join(' ');
}

/// "take my medicine", typed by the guardian, is said back as "take your medicine".
String _yours(String task) => task
    .split(' ')
    .map(
      (w) =>
          const {
            'my': 'your',
            'mine': 'yours',
            'myself': 'yourself',
            'me': 'you',
          }[w.toLowerCase()] ??
          w,
    )
    .join(' ');

const _past = {
  'take': 'took',
  'drink': 'drank',
  'eat': 'ate',
  'have': 'had',
  'go': 'went',
  'do': 'did',
  'give': 'gave',
  'buy': 'bought',
  'pay': 'paid',
  'feed': 'fed',
  'put': 'put',
  'get': 'got',
  'make': 'made',
  'read': 'read',
  'send': 'sent',
  'bring': 'brought',
  'meet': 'met',
  'write': 'wrote',
  'shut': 'shut',
  'set': 'set',
  'call': 'called',
  'check': 'checked',
  'lock': 'locked',
  'water': 'watered',
  'charge': 'charged',
  'walk': 'walked',
  'clean': 'cleaned',
  'wash': 'washed',
  'cook': 'cooked',
  'finish': 'finished',
  'turn': 'turned',
  'switch': 'switched',
  'open': 'opened',
  'close': 'closed',
  'visit': 'visited',
  'exercise': 'exercised',
  'phone': 'phoned',
  'stretch': 'stretched',
  'rest': 'rested',
  'apply': 'applied',
};

/// "take your medicine" becomes "took your medicine". Null for a verb not listed: SENSE says
/// "you marked done: ..." instead of making up a word.
String? _did(String task) {
  final words = _yours(task).split(' ');
  final past = _past[words.first.toLowerCase()];
  return past == null ? null : [past, ...words.skip(1)].join(' ');
}

final _paying = RegExp(
  r'\b(?:paid|pay|gave|give|spent|spend|bought|buy)\b',
  caseSensitive: false,
);
final _amount = RegExp(
  r'(?:₹|rs\.?|rupees?)\s?(\d[\d,]*(?:\.\d{1,2})?)|(\d[\d,]*(?:\.\d{1,2})?)\s?(?:₹|rs\b|rupees?\b)',
  caseSensitive: false,
);

double? _noteSpend(String note) {
  final m = _paying.hasMatch(note) ? _amount.firstMatch(note) : null;
  return m == null
      ? null
      : double.tryParse((m[1] ?? m[2])!.replaceAll(',', ''));
}

/// One line of printable text that is said as one sentence. Empty when nothing is left.
String cleanNote(Object? text, {int max = 200}) {
  final t = '${text ?? ''}'
      .replaceAll(RegExp(r'[\x00-\x1f\x7f]'), ' ')
      .replaceAll(RegExp(r'\s+'), ' ')
      .replaceAll(RegExp(r'^[ .,;:!?-]+|[ .,;:!?-]+$'), '')
      .replaceAll(RegExp(r'[.!?] '), ', ');
  return t.length > max ? t.substring(0, max).trimRight() : t;
}
