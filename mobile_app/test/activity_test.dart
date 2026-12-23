// Team Activity: the words, the squares and the files of the website's page,
// and what a finger does on the app's.

import 'package:financee_go/activity.dart';
import 'package:financee_go/amounts.dart';
import 'package:financee_go/api.dart';
import 'package:financee_go/language.dart';
import 'package:financee_go/screens/activity.dart';
import 'package:financee_go/screens/masters.dart' show MasterPage;
import 'package:financee_go/screens/places.dart';
import 'package:financee_go/screens/sale.dart' show SalePage;
import 'package:financee_go/screens/shell.dart';
import 'package:financee_go/unsaved.dart' show Doc;
import 'package:flutter_test/flutter_test.dart' hide Retry;
import 'package:http/http.dart' as http;
import 'package:intl/date_symbol_data_local.dart';
import 'package:material_ui/material_ui.dart';

import 'beside_website.dart';
import 'book_shop.dart';
import 'fakes.dart';
import 'open.dart';
import 'sale_shop.dart' show press;
import 'transfer_screens_test.dart' show part, seen;

const begun = '/mobile/api/screen/team_activity/', year = '/activity/api/year/', day = '/activity/api/day/';
const team = '/activity/api/team/', watch = '/activity/api/watch/';

final book = websiteCases['activity'] as Json;
final answers = book['answers'] as Json;
final crew = Crew({...book['carried'] as Json, 'status': 'ok'});

List<Json> rows(Object? list) => (list! as List).cast<Json>();

/// The app writes a contra entry's full name everywhere; the website leaves it
/// short in the watch list.
Object? spelled(Object? cell) => cell is String ? cell.replaceAll('Contra #', 'Contra Entry #') : cell;

Json quietDay(String day) => {
  'user': {'id': 5, 'username': 'sara k.', 'active': true},
  'day': day,
  'work': <Json>[],
  'sessions': <Json>[],
  'truncated': false,
  'first': null,
  'last': null,
  'approximate': false,
};

Map<String, Object?> office({Json? person, Map<String, Object?> also = const {}}) => {
  start: person ?? bookkeeper(),
  '/activity/record/': {'status': 'success'},
  begun: {
    ...book['carried'] as Json,
    'status': 'ok',
    'users': [
      for (final one in rows((answers['team'] as Json)['users']))
        {'id': one['id'], 'username': one['username'], 'active': one['active']},
    ],
  },
  year: (http.Request request) => {
    ...answers['year'] as Json,
    if (request.url.queryParameters['user'] != '5') ...{'days': <Json>[], 'mix': <Json>[], 'hours': <Object>[]},
  },
  day: (http.Request request) => switch (request.url.queryParameters) {
    {'user': '5', 'date': '2026-12-20'} => answers['day'],
    final asked => quietDay('${asked['date']}'),
  },
  team: answers['team'],
  watch: answers['watch'],
  ...also,
};

Future<(Site, FakePhone)> visit(WidgetTester tester, Map<String, Object?> answers) async {
  final (site, phone) = await open(tester, answers);
  await tab(tester, 'All');
  await seek(tester, find.text(Place.activity.label.now));
  await tap(tester, Place.activity.label.now);
  return (site, phone);
}

Json last(Site site, String path) => site.askedFor(path).last.url.queryParameters;

void main() {
  setUpAll(() => initializeDateFormatting('en'));
  setUpAll(realLetters);

  test("what was done is said in the website's words", () {
    for (final [kind as String, one, two] in (book['kinds'] as List).cast<List<Object?>>()) {
      expect([times(1, kind), times(2, kind)], [one, two]);
    }
    final events = [...rows((answers['day'] as Json)['work']), ...rows((answers['day'] as Json)['sessions'])];
    expect([for (final one in events) told(one)], book['events']);
    final items = rows((answers['watch'] as Json)['items']);
    expect([for (final one in items) watched(one)], (book['watched'] as List).map(spelled));
    expect([for (final one in items) happened(one)], book['happened']);
    for (final [moment, near, whole] in (book['moments'] as List).cast<List<Object?>>()) {
      expect([at(moment, crew.today), at(moment)], [near, whole]);
    }
    final days = rows((answers['year'] as Json)['days']);
    expect([
      for (final one in days)
        units(one['work']) == 0
            ? '${longDay('${one['day']}')} · no activity'
            : '${longDay('${one['day']}')} · ${actions(units(one['work']))}: ${mixOf(one)} (approximate)',
    ], book['tooltips']);
  });

  test('a changed party is named by its number, and what is unknown as it came', () {
    expect(told({'action': 'update', 'kind': 'party', 'record_id': 12, 'label': 'Party · update'}), 'Edited Party #12');
    expect(told({'action': 'create', 'kind': 'item', 'record_id': 3, 'label': 'Item · create'}), 'Created Item #3');
    expect(told({'action': 'moved', 'kind': 'shelf', 'record_id': 3, 'label': 'Shelf #3 · North'}), 'Shelf #3 · North');
    expect((told({'action': 'moved', 'label': ''}), times(2, 'shelf')), ('moved', '2 shelf'));
  });

  test("the squares are the website's", () {
    for (final one in rows(book['spans'])) {
      final weeks = weeksOf('${one['start']}', '${one['end']}');
      expect(weeks, one['weeks']);
      expect([
        for (final (week, day) in monthsOf(weeks)) [week, shortMonth(day)],
      ], one['months']);
    }
    for (final [n as int, most as int, level] in (book['shades'] as List).cast<List<Object?>>()) {
      expect(shade(n, most), level, reason: '$n of $most');
    }
  });

  test("the files are the website's", () {
    final watching = answers['watch'] as Json, items = rows(watching['items']);
    final made = {
      'day': dayFiles(crew, answers['day'] as Json),
      'team': teamFiles(crew, answers['team'] as Json),
      'watch': watchFiles(crew, watching, items),
      'deleted': watchFiles(crew, watching, [
        for (final one in items)
          if (Watch.of(one) == Watch.delete) one,
      ]),
    };
    (book['files'] as Json).forEach((name, wanted) {
      final [pdf, csv] = made[name]!;
      final {'pdf': Json drawn, 'csv': String list, 'name': String called} = wanted as Json;
      expect(pdf.document, {
        ...drawn,
        'body': [for (final row in drawn['body'] as List) (row as List).map(spelled).toList()],
      }, reason: name);
      expect(quoted(given(csv, 'made')! as List<Object?>), spelled(list), reason: name);
      expect((pdf.name, csv.name), (drawn['filename'], called));
    });
  });

  testWidgets('the page shows who did most lately, and each day of theirs', (tester) async {
    final (site, phone) = await visit(tester, office()..[Doc.sale.open] = 404);
    expect(last(site, year), {'user': '5', 'year': ''});
    expect((seen('15'), seen('7.5'), seen('1 day'), seen('20 Dec 2026 21:14')), (true, true, true, true));
    // The last day with work.
    expect(last(site, day), {'user': '5', 'date': '2026-12-20'});
    await seek(tester, find.text('Sun 20 Dec 2026'));
    expect((seen('Created Sale #12'), seen('Deleted Contra Entry #3'), part('4 shelf, 3 drafts')), (true, true, true));
    await press(tester, 'The day before');
    expect(last(site, day)['date'], '2026-12-19');
    expect((seen('Sat 19 Dec 2026'), seen('Nothing recorded on this day.')), (true, true));
    await press(tester, 'The day after');
    await seek(tester, find.text('Created Sale #12'));
    await tap(tester, 'Created Sale #12');
    expect(find.byType(SalePage), findsOneWidget);
    await back(tester);
    // What the server gives no way to is only told.
    await tap(tester, 'Deleted Contra Entry #3');
    expect(find.byType(ActivityPage), findsOneWidget);
    expect(phone.kept, null);
  });

  testWidgets('a busy day is short at first, and shown in full when asked', (tester) async {
    final busy = answers['day'] as Json, one = rows(busy['work']).first, entry = rows(busy['sessions']).first;
    await visit(
      tester,
      office(
        also: {
          day: {
            ...busy,
            'work': [
              for (var n = 1; n <= 40; n++) {...one, 'id': n, 'time': '10:${10 + n}'},
            ],
            'sessions': [
              for (var n = 1; n <= 12; n++) {...entry, 'id': 100 + n, 'time': '09:${10 + n}'},
            ],
          },
        },
      ),
    );
    await seek(tester, find.text('Show all 40'));
    expect((seen('10:20'), seen('10:21')), (true, false));
    await seek(tester, find.text('Show all 12'));
    expect((seen('09:13'), seen('09:14')), (true, false));
    await tap(tester, 'Show all 12');
    await seek(tester, find.text('09:22'));
    expect((seen('Show all 12'), seen('10:21')), (false, false));
    await seek(tester, find.text('The team'));
  });

  testWidgets('a square opens its day, also where the page runs from right to left', (tester) async {
    addTearDown(() => speak(Language.en));
    for (final tongue in [Language.en, Language.ur]) {
      await tester.runAsync(() => speak(tongue));
      final (site, _) = await visit(tester, office(person: {...bookkeeper(), 'language': tongue.name}));
      final squares = find.byWidgetPredicate((one) => one is CustomPaint && one.size.width == 53 * 20);
      await tester.ensureVisible(squares);
      await tester.pumpAndSettle();
      // The newest week is in view, at the end of the line: its Monday is the day before today.
      final box = tester.getRect(squares), right = tongue == Language.en;
      await tester.tapAt(Offset(right ? box.right - 10 : box.left + 10, box.top + 20 + 10));
      await tester.pumpAndSettle();
      expect(last(site, day)['date'], '2026-12-21', reason: tongue.name);
      // After today there is no square.
      await tester.tapAt(Offset(right ? box.right - 10 : box.left + 10, box.top + 20 + 4 * 20 + 10));
      await tester.pumpAndSettle();
      expect(last(site, day)['date'], '2026-12-21', reason: tongue.name);
      await tester.pumpWidget(const SizedBox());
    }
  });

  // In the app's own letters: a page that does not hold its text fails by itself.
  for (final tongue in Language.values) {
    testWidgets('the page holds in ${tongue.name}, also in letters twice as large', (tester) async {
      await tester.runAsync(() => speak(tongue));
      addTearDown(() => speak(Language.en));
      addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
      for (final size in [1.0, 2.0]) {
        tester.platformDispatcher.textScaleFactorTestValue = size;
        await open(tester, office(person: {...bookkeeper(), 'language': tongue.name}));
        final desk = tester.widget<Shell>(find.byType(Shell)).desk;
        openPlace(tester.element(find.byType(Scaffold).first), desk, Place.activity);
        await tester.pumpAndSettle();
        await seek(tester, find.text('omar'));
        await tester.pumpWidget(const SizedBox());
      }
    });
  }

  testWidgets('another person or year is asked for, and nothing of the last one stays', (tester) async {
    final (site, _) = await visit(tester, office());
    await tap(tester, '2025');
    expect(last(site, year), {'user': '5', 'year': '2025'});
    await seek(tester, find.text('=nadia'));
    await tester.tap(find.text('=nadia'));
    await tester.pumpAndSettle();
    expect(last(site, year), {'user': '6', 'year': '2025'});
    expect(last(site, day)['user'], '6');
    expect((seen('Created Sale #12'), seen('Nothing recorded on this day.')), (false, true));
    expect((seen('When it was done'), seen('No work in this period.')), (false, true));
    expect(seen('Never'), false);
  });

  testWidgets('the watch list is asked for by days, narrowed by kind, and given out as it is shown', (tester) async {
    final (site, phone) = await visit(tester, office());
    await seek(tester, find.text('Watch list'));
    expect(last(site, watch), {'days': '30'});
    await tap(tester, '90 days');
    expect(last(site, watch), {'days': '90'});
    expect((seen('Purchase #9 (dated Fri 14 Aug 2026)'), seen('Contra Entry #3')), (true, true));
    await tap(tester, 'Deletions\u00a01');
    expect((seen('Purchase #9 (dated Fri 14 Aug 2026)'), seen('Contra Entry #3')), (false, true));
    await tester.tap(find.byTooltip('Share').last);
    await tester.pumpAndSettle();
    expect(phone.documents.map((one) => one['filename']), [
      'Activity_Watch_List_20261222.pdf',
      'Activity_Watch_List_2026-12-22.csv',
    ]);
    expect((phone.documents.first['body']! as List).length, 1);
    expect(phone.documents.first['company'], 'Sample Mobile Traders');
  });

  testWidgets('a party is opened by its number', (tester) async {
    final event = {
      ...rows((answers['day'] as Json)['work']).first,
      'kind': 'party',
      'record_id': 6,
      'label': 'Party · update',
    };
    final (site, _) = await visit(
      tester,
      office(
        also: {
          day: {
            ...answers['day'] as Json,
            'work': [
              {...event, 'action': 'update', 'href': '/parties/parties-dash/?party=6'},
            ],
          },
          partyList: {'success': true, 'parties': manyParties},
          partyOpen: 404,
        },
      ),
    );
    await seek(tester, find.text('Edited Party #6'));
    await tap(tester, 'Edited Party #6');
    expect(tester.widget<MasterPage>(find.byType(MasterPage)).name, 'FALCON MOBILES');
    expect(site.askedFor(partyOpen).last.url.queryParameters['search_name'], 'FALCON MOBILES');
  });

  testWidgets('each part that did not come can be asked for again', (tester) async {
    var slow = true;
    final (site, _) = await visit(
      tester,
      office(
        also: {
          team: (http.Request request) => slow
              ? const Told({'error': 'Activity took too long to load. Try a smaller period.'}, code: 503)
              : answers['team'],
        },
      ),
    );
    await seek(tester, find.text('The team'));
    expect((find.text('Try again').evaluate().length, seen('=nadia')), (1, false));
    slow = false;
    await tap(tester, 'Try again');
    expect((site.askedFor(team).length, seen('=nadia')), (2, true));
  });

  testWidgets('every page of the menu has its screen', (tester) async {
    await open(tester, {start: bookkeeper()});
    final desk = tester.widget<Shell>(find.byType(Shell)).desk;
    for (final place in Place.values) {
      expect(() => pageOf(desk, place), returnsNormally, reason: place.name);
    }
    for (final making in Making.values) {
      expect(Doc.of(making.place.key), isNotNull, reason: making.name);
    }
  });
}
