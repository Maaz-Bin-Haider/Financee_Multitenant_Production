/// Money and days as the website's dashboard writes them
/// (static/js/home_dashboard.js). Money is counted in whole hundredths, never
/// in fractions. test/website_cases.json holds both sides to the same answers.
library;

import 'language.dart';

final _digits = RegExp(r'^([-+]?)(\d*)\.?(\d*)$');
final _thousands = RegExp(r'\B(?=(\d{3})+$)');

/// Hundredths, rounded half away from nought, or null for no figure at all.
/// Text is rounded on its digits: "1.005" is 101, as the database would have it.
int? cents(Object? value) {
  if (value is num) return _rounded(value);
  final text = '${value ?? ''}'.trim().replaceAll(',', '');
  final found = _digits.firstMatch(text);
  if (found == null || (found[2]!.isEmpty && found[3]!.isEmpty)) {
    final number = text.isEmpty ? null : double.tryParse(text);
    return number == null ? null : _rounded(number);
  }
  final fraction = '${found[3]}000';
  final size =
      int.parse('0${found[2]}') * 100 + int.parse(fraction.substring(0, 2)) + (int.parse(fraction[2]) >= 5 ? 1 : 0);
  return _signed(size, found[1] == '-');
}

int? _rounded(num value) => value.isFinite ? _signed((value.abs() * 100 + 1e-7).round(), value.isNegative) : null;

/// Never a nought below nought, which a browser would write as "-0".
int _signed(int size, bool negative) => negative && size != 0 ? -size : size;

/// An amount of the server's; nothing at all counts as nought, as on the website.
int amount(Object? value) => cents(value) ?? 0;

/// A count of the server's, sent as a number or as text.
int units(Object? value) => value is num ? value.toInt() : int.tryParse('${value ?? ''}'.split('.').first) ?? 0;

int total(Iterable<int> amounts) => amounts.fold(0, (sum, one) => sum + one);

String grouped(int size) => '${size < 0 ? '-' : ''}${'${size.abs()}'.replaceAll(_thousands, ',')}';

/// To the nearest whole one, as the dashboard has its figures: 18,400 or −320.
String whole(num hundredths) {
  final size = (hundredths / 100 + .5).floor();
  return '${size < 0 ? '−' : ''}${grouped(size.abs())}';
}

/// With its hundredths where it has any: 1,250 or −320.50.
String exact(int hundredths) {
  final size = hundredths.abs(), part = size % 100;
  return '${hundredths < 0 ? '−' : ''}${grouped(size ~/ 100)}${part == 0 ? '' : '.${'$part'.padLeft(2, '0')}'}';
}

/// With its hundredths always, as the reports' files have it: 1,234.00 or -320.50.
String full(int hundredths) {
  final size = hundredths.abs();
  return '${hundredths < 0 ? '-' : ''}${grouped(size ~/ 100)}.${'${size % 100}'.padLeft(2, '0')}';
}

/// The same for a spreadsheet, which groups them itself: 1234.00.
String bare(int hundredths) => full(hundredths).replaceAll(',', '');

/// As a PDF has it: PKR 1,234.50 or -PKR 320.00.
String printed(int hundredths, String currency) {
  final size = hundredths.abs();
  return '${hundredths < 0 ? '-' : ''}$currency\u00a0${grouped(size ~/ 100)}.${'${size % 100}'.padLeft(2, '0')}';
}

/// The company's currency as it is said in a sentence: "Rs" for the rupee.
String signOf(String currency) => currency == 'PKR' ? 'Rs' : currency;

/// Inside a sentence: Rs 5,000 or −Rs 320.
String said(num hundredths, String currency) {
  final text = whole(hundredths), below = text.startsWith('−');
  return '${below ? '−' : ''}${signOf(currency)} ${below ? text.substring(1) : text}';
}

/// 5.36 lakh, 1.25 crore; nothing below one lakh.
String lakhWords(num hundredths) {
  final size = hundredths.abs() / 100;
  String two(double value) {
    final rounded = ((value * 100 + .5).floor() / 100).toStringAsFixed(2);
    return rounded.replaceFirst(RegExp(r'\.?0+$'), '');
  }

  if (size >= 1e7) return '${two(size / 1e7)} ${tr('crore')}';
  if (size >= 1e5) return '${two(size / 1e5)} ${tr('lakh')}';
  return '';
}

/// As short as it can be read: "5.36 lakh", or 18,400.
String short(num hundredths) => switch (lakhWords(hundredths)) {
  '' => whole(hundredths),
  final words => '${hundredths < 0 ? '−' : ''}$words',
};

/// "5.36 lakh · from 8 customers", or the second alone.
String withLakh(num hundredths, String about) => [
  for (final part in [lakhWords(hundredths), about])
    if (part.isNotEmpty) part,
].join(' · ');

/// "1 bill" or "%(n)s bills".
String counted(int n, Phrase one, Phrase many) => tr((n == 1 ? one : many).english, {'n': grouped(n)});

// ── Days ─────────────────────────────────────────────────────────
// Text, YYYY-MM-DD, as the server sends them: they sort and compare as they
// are, and no time zone can move one.

DateTime _at(String day) {
  final [year, month, date] = day.split('-').map(int.parse).toList();
  return DateTime.utc(year, month, date);
}

String isoDay(DateTime day) => '${day.year}-${'${day.month}'.padLeft(2, '0')}-${'${day.day}'.padLeft(2, '0')}';

String addDays(String day, int days) => isoDay(_at(day).add(Duration(days: days)));

/// The day in something the server sent, which may have a time after it.
String? dayIn(Object? value) => RegExp(r'^\d{4}-\d{2}-\d{2}').stringMatch('${value ?? ''}');

/// The times of the dashboard's cards.
enum Span {
  week(Phrase('Last 7 days')),
  days30(Phrase('Last 30 days')),
  month(Phrase('This month')),
  year(Phrase('This year')),
  all(Phrase('All time'));

  const Span(this.label);

  final Phrase label;

  /// Its first day and today, as the server is asked for them. Seven days are
  /// today and the six before it.
  Map<String, String> asked(String today) => switch (this) {
    week => {'from': addDays(today, -6), 'to': today},
    days30 => {'from': addDays(today, -29), 'to': today},
    month => {'from': '${today.substring(0, 8)}01', 'to': today},
    year => {'from': '${today.substring(0, 5)}01-01', 'to': today},
    all => const {},
  };
}

/// "Today", "Yesterday", or the day.
String dayLabel(String day, String today) => day == today
    ? tr('Today')
    : day == addDays(today, -1)
    ? tr('Yesterday')
    : shortDay(day);
