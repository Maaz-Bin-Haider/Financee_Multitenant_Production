import 'dart:convert';
import 'dart:io';

import 'package:financee_go/language.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  tearDown(() => speak(Language.en));

  test('every sentence is said in every language', () async {
    final python = await Process.run('python3', ['-I', 'tool/words.py', '--check']);
    expect(python.exitCode, 0, reason: '${python.stderr}');
  });

  test('a sentence with values, and one that has no translation', () async {
    expect(tr('Signed in as %(name)s', {'name': 'sara'}), 'Signed in as sara');
    await speak(Language.hi);
    expect(tr('Sign out'), 'साइन आउट करें');
    expect(tr('Nobody translated this'), 'Nobody translated this');
  });

  test('names, figures and serials keep their order in a sentence from right to left', () async {
    expect((apart('SN-1'), ltr('1,200.00')), ('SN-1', '1,200.00'), reason: 'nothing is added where nothing turns');
    await speak(Language.ur);
    expect(apart('City Phones'), '\u2068City Phones\u2069');
    for (final figure in ['1,200.00', '-5', 'PKR 1,200.00', '356789012345678']) {
      expect(apart(figure), '\u2066$figure\u2069', reason: figure);
    }
    expect(apart('23 دسمبر 2026'), '\u206723 دسمبر 2026\u2069', reason: 'or the month and the year change places');
    expect(ltr(''), '');
    expect(tr('Serials on the list: %(count)s', {'count': 3}), contains('\u20663\u2069'));
  });

  test('a typed text reads as it was written, line by line', () async {
    await speak(Language.en);
    expect(written('Seven days.\nسات دن۔'), 'Seven days.\n\u2068سات دن۔\u2069');
    await speak(Language.ar);
    expect(written('Seven days.\n\nسات دن۔'), '\u2068Seven days.\u2069\n\n\u2068سات دن۔\u2069');
  });

  test('a text that is typed runs as its first letter does, and a telephone number from left to right', () {
    const ltr = TextDirection.ltr, rtl = TextDirection.rtl;
    expect(
      [
        for (final typed in ['', '0300 1234567', '+971 50', 'House 5, Street 3', '5 گلی']) directionOf(typed),
      ],
      [null, ltr, ltr, ltr, rtl],
    );
  });

  test('digits are Western in every language, in dates and in Flutter\'s calendar', () async {
    for (final one in Language.values) {
      await speak(one);
      final flutter = await (wordsOfFlutter.whereType<LocalizationsDelegate<MaterialLocalizations>>().single.load(
        one.locale,
      ));
      if (one.rtl) expect(fullDay('2026-12-23'), startsWith('\u2067'), reason: one.name);
      final written = [
        shortDay('2026-12-23'),
        fullDay('2026-12-23'),
        flutter.formatFullDate(DateTime(2026, 12, 23)),
        flutter.formatDecimal(1234567),
        flutter.formatYear(DateTime(2026)),
      ].join(' ');
      expect(written, contains('2026'), reason: one.name);
      expect(
        written,
        isNot(matches(RegExp('[\u0660-\u0669\u06f0-\u06f9\u0966-\u096f]'))),
        reason: '${one.name}: $written',
      );
    }
  });

  test('the packed letters cover every word and every name of a language', () {
    // The letters each font has, from its own table of characters.
    Set<int> letters(String file) {
      final bytes = File('assets/fonts/$file').readAsBytesSync().buffer.asByteData();
      final found = <int>{};
      int? cmap;
      for (var n = 0; n < bytes.getUint16(4); n++) {
        final at = 12 + n * 16;
        if (ascii.decode([for (var i = 0; i < 4; i++) bytes.getUint8(at + i)]) == 'cmap') {
          cmap = bytes.getUint32(at + 8);
        }
      }
      for (var n = 0; n < bytes.getUint16(cmap! + 2); n++) {
        final table = cmap + bytes.getUint32(cmap + 4 + n * 8 + 4);
        if (bytes.getUint16(table) == 12) {
          for (var g = 0; g < bytes.getUint32(table + 12); g++) {
            final at = table + 16 + g * 12;
            found.addAll([for (var c = bytes.getUint32(at); c <= bytes.getUint32(at + 4); c++) c]);
          }
        } else if (bytes.getUint16(table) == 4) {
          final segments = bytes.getUint16(table + 6) ~/ 2;
          for (var s = 0; s < segments; s++) {
            final to = bytes.getUint16(table + 14 + s * 2), from = bytes.getUint16(table + 16 + segments * 2 + s * 2);
            if (from != 0xffff) found.addAll([for (var c = from; c <= to; c++) c]);
          }
        }
      }
      return found;
    }

    const marks = {0x0a, 0x200c, 0x200d}; // a new line, and joiners that are never drawn
    for (final weight in ['400Regular', '600SemiBold']) {
      final latin = letters('Inter_$weight.ttf');
      for (final one in Language.values) {
        final have = {...latin, if (one.letters case final font?) ...letters('${font}_$weight.ttf')};
        final words = one == Language.en ? '' : File('assets/words/${one.name}.json').readAsStringSync();
        final missing = {...(words + one.label).runes}.difference(have).difference(marks);
        expect(missing.map(String.fromCharCode), isEmpty, reason: '${one.name} $weight');
      }
    }
  });
}
