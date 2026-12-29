// The Daily Closing: a day as the server says it, in the words of the website's
// page, and the cash that is counted.

import 'package:financee_go/api.dart';
import 'package:financee_go/closing.dart';
import 'package:financee_go/phone.dart' show Format;
import 'package:financee_go/said.dart';
import 'package:financee_go/screens/places.dart';
import 'package:flutter_test/flutter_test.dart' hide Retry;
import 'package:http/http.dart' as http;
import 'package:intl/date_symbol_data_local.dart';
import 'package:material_ui/material_ui.dart';

import 'beside_website.dart';
import 'book_shop.dart';
import 'fakes.dart';
import 'open.dart';
import 'rare_test.dart' show done, made, menu, settle;
import 'sale_shop.dart' show asked, key, press, sent, type;
import 'transfer_screens_test.dart' show part, seen;

const day = '/daily-closing/api/day/', days = '/daily-closing/api/days/';

/// The [n]th day of the website's cases, as if it were the one that is asked for.
Json dayOf(int n, {String? date, Json also = const {}}) => {
  ...cases('closings')[n]['answer'] as Json,
  'date': ?date,
  ...also,
};

const month = {
  'month': '2026-12',
  'days': [
    {
      'date': '2026-12-22',
      'expected': '135504.50',
      'state': 'open',
      'counted': null,
      'difference': null,
      'by': null,
      'at': null,
    },
    {
      'date': '2026-12-21',
      'expected': '70000.00',
      'state': 'changed',
      'counted': '69500.00',
      'difference': '-500.00',
      'by': 'gul',
      'at': '2026-12-21T21:05:00+05:00',
    },
    {
      'date': '2026-12-20',
      'expected': '50000.00',
      'state': 'closed',
      'counted': '50000.00',
      'difference': '0.00',
      'by': 'sara',
      'at': '2026-12-20T20:59:59+05:00',
    },
  ],
};

/// A company whose today is as the website's [n]th case.
Map<String, Object?> closings({int n = 0, Json? person, Map<String, Object?> also = const {}}) => {
  start: person ?? bookkeeper(),
  '/activity/record/': {'status': 'success'},
  day: (http.Request request) => dayOf(n, date: request.url.queryParameters['date']),
  days: month,
  closeDay: {...done(20261222), 'difference': '-504.50'},
  ...also,
};

/// Down to something of the page that is further on.
Future<void> to(WidgetTester tester, String text) async {
  await seek(tester, find.text(text));
  await tester.pumpAndSettle();
}

void main() {
  setUpAll(() => initializeDateFormatting('en'));
  setUpAll(realLetters);

  test("a day is said as the website's page says it", () {
    expect(cases('closings'), hasLength(8));
    for (final one in cases('closings')) {
      final told = Closing.of(Answer(200, one['answer']))!;
      expect([
        for (final part in told.parts)
          {
            'key': part.key,
            'title': part.title,
            'lines': [
              for (final line in part.lines) [line.name, line.cents, line.under, line.sum, line.tone?.name ?? ''],
            ],
          },
      ], one['parts']);
      expect([
        for (final (:name, :before, :now) in told.moved) [name, before, now],
      ], one['moved']);
      final {'title': String title, 'text': String text, 'tone': String tone} = one['standing'] as Json;
      final (text: said, tone: how) = told.standing;
      expect(how, {'good': Tone.good, 'warn': Tone.warn}[tone] ?? Tone.plain);
      if (told.closed) {
        expect(
          said.split('\n').last,
          matches(r'^Closed( by sara)? · 22 Dec 2026 21:20$'),
          reason: "the server's clock",
        );
      }
      expect(
        said.split('\n').take(text.isEmpty ? 1 : 2),
        title.isEmpty ? anything : [title, if (text.isNotEmpty) text],
      );
      if (one['gap'] case {'name': final String name, 'cents': final int size}) {
        final now = told.sums.last;
        expect(now.$1, name);
        expect(told.tones[name]?.name, (one['gap'] as Json)['tone']);
        if (size != 0) expect(now.$2, isNot(contains('−')));
      }
    }
  });

  test('its files are asked of the script of the website, with the whole answer', () {
    final told = Closing.of(Answer(200, dayOf(3)))!;
    final [pdf, list] = told.files('Blue Star');
    expect(
      (pdf.format, pdf.needs, pdf.name, pdf.scripts),
      (Format.pdf, 'pdf_export.reports', 'daily_closing_2026-12-22.pdf', 'closing'),
    );
    expect(pdf.document['drawn'], [
      'FinanceeDailyClosing',
      'file',
      [told.body, 'Blue Star'],
    ]);
    expect(
      (list.format, list.needs, list.name, list.scripts),
      (Format.csv, 'excel_export', 'daily_closing_2026-12-22.csv', 'closing'),
    );
    expect(list.document['made'], [
      'FinanceeDailyClosing',
      'list',
      [told.body],
    ]);
  });

  testWidgets('the cash is counted, and the day closed once', (tester) async {
    final (site, phone) = await open(tester, closings());
    await menu(tester, Place.dailyClosing);
    expect(site.askedFor(day).last.url.queryParameters, {'date': '2026-12-22'});
    expect(site.askedFor(days).last.url.queryParameters, {'date': '2026-12-01'});
    expect((seen('This day is not closed yet'), seen('Not counted yet')), (true, true));
    await press(tester, 'Share');
    expect(made(phone, 2), ['daily_closing_2026-12-22.pdf', 'daily_closing_2026-12-22.csv']);
    await tester.tapAt(const Offset(10, 10));
    await tester.pumpAndSettle();

    await to(tester, 'Close the day');
    await tap(tester, 'Close the day');
    expect((seen('Enter an amount'), find.byType(AlertDialog).evaluate().length), (true, 0));
    await type(tester, 'Counted cash', '136,000');
    expect(seen('Cash extra: 495.50'), true);
    await type(tester, 'Counted cash', '135000');
    expect(seen('Cash short: 504.50'), true);
    await type(tester, 'Note (optional)', ' One note was torn ');
    await tap(tester, 'Close the day');
    expect(seen('Close 22 December 2026?'), true);
    expect(seen('Cash should be: 135,504.50\nCounted: 135,000\nCash short: 504.50'), true);
    await tap(tester, 'Close the day', last: true);
    expect(sent(site, closeDay), {
      'date': '2026-12-22',
      'counted': '135000.00',
      'expected': '135504.50',
      'note': 'One note was torn',
    });
    expect(site.askedFor(closeDay).single.headers[key], hasLength(36));
    expect(seen('22 December 2026 is closed\nCash short: 504.50'), true);
    expect((asked(site, day), asked(site, days)), (2, 2), reason: 'the day and its month are asked again');
  });

  testWidgets('an empty drawer can be counted, and what is no amount is said', (tester) async {
    final (site, _) = await open(tester, closings());
    await menu(tester, Place.dailyClosing);
    await to(tester, 'Close the day');
    for (final (typed, problem) in [('12a', 'Not a number'), ('1.005', 'Two decimals at most')]) {
      await type(tester, 'Counted cash', typed);
      await tap(tester, 'Close the day');
      expect((seen(problem), asked(site, closeDay)), (true, 0));
    }
    await type(tester, 'Counted cash', '0');
    await tap(tester, 'Close the day');
    await tap(tester, 'Close the day', last: true);
    expect((sent(site, closeDay)['counted'], sent(site, closeDay)['note']), ('0.00', ''));
  });

  testWidgets('a refusal is told, and what was typed stays', (tester) async {
    final (_, _) = await open(
      tester,
      closings(
        also: {
          closeDay: const Told({'status': 'error', 'message': 'The cash has changed meanwhile.'}, code: 400),
        },
      ),
    );
    await menu(tester, Place.dailyClosing);
    await to(tester, 'Close the day');
    await type(tester, 'Counted cash', '77');
    await tap(tester, 'Close the day');
    await tap(tester, 'Close the day', last: true);
    expect(seen('The cash has changed meanwhile.'), true);
    await to(tester, 'Close the day');
    expect(seen('77'), true);
  });

  testWidgets('an answer that never came is asked for', (tester) async {
    var lost = true;
    final (site, _) = await open(
      tester,
      closings(
        also: {
          closeDay: (http.Request _) => throw http.ClientException('lost'),
          settle: (http.Request _) => lost
              ? throw http.ClientException('lost')
              : {'status': 'success', 'saved': true, 'entry': done(20261222)['entry']},
        },
      ),
    );
    await menu(tester, Place.dailyClosing);
    await to(tester, 'Close the day');
    await type(tester, 'Counted cash', '135504.50');
    await tap(tester, 'Close the day');
    await tap(tester, 'Close the day', last: true);
    expect((part('It may be done already'), seen('Close the day')), (true, false));
    lost = false;
    await tap(tester, 'Ask now');
    expect((part('is closed\nThe cash is right'), asked(site, closeDay)), (true, 1));
  });

  testWidgets('what came after the closing stands first, and opens', (tester) async {
    final (site, _) = await open(tester, closings(n: 5, also: {'/sale/get-sale/': const Told({}, code: 404)}));
    await menu(tester, Place.dailyClosing);
    expect((part('Changed after closing'), part('5 entries of this day')), (true, true));
    await to(tester, 'What is different now');
    await to(tester, 'Rent put right');
    expect((seen('Added later'), seen('At closing: —')), (true, true));
    await tap(tester, 'Rent put right');
    expect(find.text('What is different now'), findsOneWidget, reason: 'an entry without a page opens none');
    await tap(tester, 'Sale 12');
    expect(asked(site, '/sale/get-sale/'), 1);
    await back(tester);
    await to(tester, 'Count again');
    expect(seen('Save the new count') || part('Save the new count'), true);
  });

  testWidgets('a day that was counted again keeps the count before', (tester) async {
    const before = {
      'by': 'sara',
      'at': '2026-12-22T17:07:00+05:00',
      'note': 'Till one',
      'counted': '60000.00',
      'expected': '61000.00',
      'difference': '-1000.00',
    };
    final (_, _) = await open(
      tester,
      closings(
        also: {
          day: (http.Request _) => dayOf(
            3,
            also: {
              'earlier_counts': [before],
            },
          ),
        },
      ),
    );
    await menu(tester, Place.dailyClosing);
    await to(tester, 'Note: One note was torn');
    await to(tester, 'Earlier counts of this day');
    await to(tester, '22 Dec 2026 17:07\nTill one');
    expect((seen('Closed by sara'), seen('60,000'), seen('Cash short: 1,000')), (true, true, true));
  });

  testWidgets('another day is a step or a line away, never one to come', (tester) async {
    final (site, _) = await open(tester, closings());
    await menu(tester, Place.dailyClosing);
    String last() => site.askedFor(day).last.url.queryParameters['date']!;
    IconButton after() => tester.widget(find.widgetWithIcon(IconButton, Icons.chevron_right));
    expect(after().onPressed, isNull, reason: 'today is the last one');
    await press(tester, 'The day before');
    expect((last(), after().onPressed == null, asked(site, days)), ('2026-12-21', false, 1));
    await to(tester, 'Sun, 20 Dec');
    expect((seen('Closed by sara'), seen('The cash is right')), (true, true));
    await tap(tester, 'Sun, 20 Dec');
    expect(last(), '2026-12-20');
    for (var n = 0; n < 20; n++) {
      await press(tester, 'The day before');
    }
    expect(last(), '2026-11-30');
    expect(site.askedFor(days).last.url.queryParameters, {'date': '2026-11-01'});
  });

  testWidgets('who may not close is not asked to count, and what is not theirs is not there', (tester) async {
    for (final person in [
      bookkeeper(),
      {...bookkeeper(), 'read_only': true},
    ]) {
      final looks = person['read_only'] != true;
      final (site, _) = await open(
        tester,
        closings(
          person: person,
          also: {
            day: (http.Request request) => dayOf(2, also: {'may_close': !looks}),
          },
        ),
      );
      await menu(tester, Place.dailyClosing);
      expect((seen('Profit of the day'), seen('Net sales')), (false, true));
      await to(tester, 'Credit sales');
      expect((seen('Count the cash'), seen('Sales and profit'), seen('At the end of the day')), (false, false, false));
      expect(asked(site, closeDay), 0);
      await tester.pumpWidget(const SizedBox());
    }
  });
}
