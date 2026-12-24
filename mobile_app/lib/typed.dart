/// What is typed into a box for a price or a quantity.
library;

import 'package:flutter/services.dart' show TextEditingValue, TextInputFormatter, TextSelection;

import 'amounts.dart';

/// The digits of Arabic, Urdu, Persian and Hindi keyboards as the ones the
/// server reads, and the Arabic marks between them.
String latin(String text) => String.fromCharCodes([
  for (final rune in text.runes)
    switch (rune) {
      >= 0x0660 && <= 0x0669 => rune - 0x0660 + 0x30,
      >= 0x06F0 && <= 0x06F9 => rune - 0x06F0 + 0x30,
      >= 0x0966 && <= 0x096F => rune - 0x0966 + 0x30,
      0x066B => 0x2E, // the decimal point
      0x066C => 0x2C, // between thousands
      _ => rune,
    },
]);

enum PriceProblem { missing, wrong, decimals }

final _typedPrice = RegExp(r'^(\d{1,3}(?:,\d{3})+|\d*)(?:\.(\d*))?$');

/// A typed price in hundredths: "1,250.50" is 125050. A third decimal is
/// refused, not rounded behind the user, and a comma must stand where one
/// groups thousands: some phones offer a comma in place of the point, and
/// "1250,50" must not become 125,050.
({int cents, PriceProblem? problem}) priceOf(String text) {
  final typed = latin(text).trim(), found = _typedPrice.firstMatch(typed);
  if (typed.isEmpty) return (cents: 0, problem: PriceProblem.missing);
  final units = found?[1]!.replaceAll(',', '') ?? '', part = found?[2] ?? '';
  if (found == null || units.length + part.length == 0 || units.length > 12) {
    return (cents: 0, problem: PriceProblem.wrong);
  }
  if (int.parse('0$units$part') == 0) return (cents: 0, problem: PriceProblem.missing);
  final cents = int.parse('0$units') * 100 + int.parse('${part}00'.substring(0, 2));
  return (cents: cents, problem: part.length > 2 ? PriceProblem.decimals : null);
}

/// The commas of an amount that is already in its box are for reading: they go
/// with the first change, or a digit more would make "5,980" into "5,9801", which
/// is no number. A comma that is typed stays, for priceOf to judge.
final commasGo = TextInputFormatter.withFunction((before, after) {
  final was = before.text;
  final TextEditingValue(text: now, :selection) = after;
  if (!was.contains(',') || priceOf(was).problem == PriceProblem.wrong) return after;
  final most = was.length < now.length ? was.length : now.length;
  var start = 0, end = 0;
  while (start < most && was[start] == now[start]) {
    start++;
  }
  while (end < most - start && was[was.length - 1 - end] == now[now.length - 1 - end]) {
    end++;
  }
  if (was == now || now.substring(start, now.length - end).contains(',')) return after;
  int place(int at) => at < 0 ? at : at - ','.allMatches(now.substring(0, at)).length;
  return TextEditingValue(
    text: now.replaceAll(',', ''),
    selection: TextSelection(baseOffset: place(selection.baseOffset), extentOffset: place(selection.extentOffset)),
  );
});

/// As a price box shows it: 1,250 or 1,250.50.
String priceText(int cents) => cents == 0 ? '' : exact(cents);

/// As the server is told it: 1250.50. Text, so that no step on the way can
/// round it.
String priceSent(int cents) => '${cents ~/ 100}.${'${cents % 100}'.padLeft(2, '0')}';

/// The most pieces of one line (static/js/auto_serial_lines.js).
const mostPieces = 10000;

final _whole = RegExp(r'^\d{1,9}$');

/// A typed quantity: a whole number, or 0 for anything else.
int piecesOf(String text) => switch (_whole.stringMatch(latin(text).trim())) {
  final String digits => int.parse(digits),
  null => 0,
};
