import 'dart:async';
import 'dart:convert';

import 'package:flutter/services.dart';
import 'package:flutter/widgets.dart';
import 'package:intl/intl.dart' show DateFormat;
import 'package:intl/number_symbols_data.dart' show numberFormatSymbols;
import 'package:material_ui/material_ui.dart' show GlobalMaterialLocalizations;

/// The languages of the website (LANGUAGES in financee/settings.py), each by its own name.
enum Language {
  en('English'),
  ur('اردو', letters: _arabic, rtl: true),
  ar('العربية', letters: _arabic, rtl: true),
  hi('हिन्दी', letters: _devanagari),
  fa('فارسی', letters: _arabic, rtl: true);

  const Language(this.label, {this.letters, this.rtl = false});

  final String label;

  /// The font it needs beside the app's own.
  final String? letters;

  /// Whether it is written from right to left.
  final bool rtl;

  Locale get locale => Locale(name);

  static Language of(String? code) => values.asNameMap()[code?.split('-').first] ?? en;
}

const _arabic = 'NotoSansArabic';
const _devanagari = 'NotoSansDevanagari';

/// The fonts in assets/fonts that are not loaded with the app.
const letterFonts = [_arabic, _devanagari];

Language _now = Language.en;
Map<String, String> _words = const {};
final _letters = <String, Future<List<ByteData>>>{};

/// The language the app speaks now.
Language get language => _now;

/// Brings in the words and the letters of [wanted], then speaks it. The app
/// draws nothing in a language before both are there. Returns the letters, for
/// the documents the browser draws.
Future<List<ByteData>> speak(Language wanted) async {
  final words = wanted == Language.en ? const <String, String>{} : await _wordsOf(wanted);
  final letters = wanted.letters == null ? const <ByteData>[] : await _lettersOf(wanted.letters!);
  _now = wanted;
  _words = words;
  return letters;
}

/// A customer's or an item's name may be written in any of the languages,
/// whichever the app speaks.
Future<void> loadAllLetters() => Future.wait([for (final font in letterFonts) _lettersOf(font)]);

Future<List<ByteData>> _lettersOf(String font) {
  if (_letters[font] case final asked?) return asked;
  final asking = _letters[font] = _fetch(font);
  // What did not arrive is asked for again the next time.
  asking.then<void>(
    (_) {},
    onError: (_) {
      _letters.remove(font);
    },
  );
  return asking;
}

Future<List<ByteData>> _fetch(String font) async {
  final files = await Future.wait([
    for (final weight in const ['400Regular', '600SemiBold']) rootBundle.load('assets/fonts/${font}_$weight.ttf'),
  ]);
  final loader = FontLoader(font);
  for (final file in files) {
    loader.addFont(Future.value(file));
  }
  await loader.load();
  return files;
}

Future<Map<String, String>> _wordsOf(Language wanted) async =>
    (jsonDecode(await rootBundle.loadString('assets/words/${wanted.name}.json')) as Map).cast<String, String>();

final _place = RegExp(r'%\((\w+)\)s');

/// A sentence of the app in the language it speaks: [english] as the code has
/// it, with [values] for each %(name)s in it. tool/words.py collects these
/// calls, so the sentence stands here in full, never put together from parts.
String tr(String english, [Map<String, Object> values = const {}]) {
  final said = _words[english] ?? english;
  return values.isEmpty ? said : said.replaceAllMapped(_place, (place) => apart('${values[place[1]] ?? ''}'));
}

/// A sentence that is chosen before it is said, as in a list of buttons.
extension type const Phrase(String english) {
  String get now => tr(english);
}

final _strong = RegExp('[A-Za-z\u00c0-\u024f\u0590-\u08ff\u0900-\u097f\ufb50-\ufdff\ufe70-\ufeff]');

/// The way a text that is typed runs: that of its first letter, and a telephone
/// number from left to right in every language.
TextDirection? directionOf(String typed) => typed.trim().isEmpty
    ? null
    : _rightToLeft.hasMatch(_strong.stringMatch(typed) ?? '')
    ? TextDirection.rtl
    : TextDirection.ltr;

final _figure = RegExp(r'^[-−+(]?[A-Za-z]{0,3}[\s\u00a0]?[-−+]?[0-9]');
final _rightToLeft = RegExp('[\u0600-\u08ff\ufb50-\ufdff\ufe70-\ufeff]');

/// A name, a figure or a serial inside a sentence. In a language written from
/// right to left it is set apart, so that it keeps its own order: a figure and
/// a serial always read from left to right, a date in words from right to left.
String apart(String text) => !_now.rtl || text.isEmpty
    ? text
    : !_figure.hasMatch(text)
    ? '\u2068$text\u2069'
    : _rightToLeft.hasMatch(text)
    ? '\u2067$text\u2069'
    : ltr(text);

/// What always reads from left to right: an amount, a date, a serial.
String ltr(String text) => _now.rtl && text.isNotEmpty ? '\u2066$text\u2069' : text;

/// What someone typed, a note or a ready text: each line reads as it was
/// written, whichever way the app does.
String written(String text) => [
  for (final line in text.split('\n'))
    line.isNotEmpty && (_now.rtl || _rightToLeft.hasMatch(line)) ? '\u2068$line\u2069' : line,
].join('\n');

/// What Flutter itself says (its calendar, "Paste"), and which way a page is
/// written. Digits are Western in every language, as on the website.
List<LocalizationsDelegate<Object?>> get wordsOfFlutter {
  for (final one in Language.values) {
    DateFormat.useNativeDigitsByDefaultFor(one.name, false);
  }
  numberFormatSymbols['fa'] = numberFormatSymbols['en']!;
  return GlobalMaterialLocalizations.delegates;
}

DateTime _day(String iso) => DateTime.parse(iso);

/// "Wed, 23 Dec" and "23 December 2026", of a day the server wrote as 2026-12-23.
String shortDay(String iso) => apart(DateFormat('EEE, d MMM', _now.name).format(_day(iso)));
String fullDay(String iso) => apart(DateFormat('d MMMM y', _now.name).format(_day(iso)));

/// "23 Dec 2026", where both ends of a time have to fit; and in a list, only for
/// a day that is not of this year.
String datedDay(String iso) => apart(DateFormat('d MMM y', _now.name).format(_day(iso)));
String nearDay(String iso, String today) =>
    iso.substring(0, 4) == today.substring(0, 4) ? shortDay(iso) : datedDay(iso);

/// A word and its figure, which stay on one line.
String beside(String word, String figure) => '$word\u00A0$figure';

/// "23 December 2026, 14:05": a moment, by the phone's own clock.
String moment(DateTime at) =>
    [apart(DateFormat('d MMMM y', _now.name).format(at)), ltr(DateFormat('HH:mm').format(at))].join(', ');

/// "03 Sep 2026", as the website's draft papers have a day, in English in every
/// language.
String printedDay(String iso) => DateFormat('dd MMM y', 'en').format(_day(iso));

/// "Wed", "Dec" and "December 2026": the names of a chart's bars.
String weekDay(String iso) => DateFormat('EEE', _now.name).format(_day(iso));
String dayAndMonth(String iso) => apart(DateFormat('d MMM', _now.name).format(_day(iso)));
String shortMonth(String iso) => DateFormat('MMM', _now.name).format(_day(iso));
String fullMonth(String iso) => apart(DateFormat('MMMM y', _now.name).format(_day(iso)));
