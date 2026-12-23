// What is done now and then: the owner's entries, the cash a company began
// with, closing a month, and what prints on its invoices.

import 'package:financee_go/api.dart';
import 'package:financee_go/equity.dart';
import 'package:financee_go/files.dart';
import 'package:financee_go/language.dart' show fullMonth;
import 'package:financee_go/months.dart';
import 'package:financee_go/phone.dart' show Format;
import 'package:financee_go/screens/places.dart';
import 'package:financee_go/unsaved.dart' show Doc;
import 'package:flutter_test/flutter_test.dart' hide Retry;
import 'package:http/http.dart' as http;
import 'package:intl/date_symbol_data_local.dart';
import 'package:material_ui/material_ui.dart';

import 'beside_website.dart';
import 'book_shop.dart';
import 'fakes.dart';
import 'open.dart';
import 'sale_shop.dart' show asked, key, kept, press, sent, type, version;
import 'transfer_screens_test.dart' show part, seen;

const overview = '/month-close/api/overview/', close = '/month-close/api/close/', reverse = '/month-close/api/reverse/';
const accounts = '/owner-equity/api/equity-accounts/', settle = '/mobile/api/settle/';

Json owned(int id, String way, Object amount, {String note = ''}) => {
  'txn_id': id,
  'txn_date': '2026-12-20',
  'direction': way,
  'amount': amount,
  'account': "Owner's Capital",
  'description': note,
};

Json done([int id = 1]) => {
  'status': 'success',
  'entry': {'id': id, 'document': null, 'version': null},
};

Map<String, Object?> company({Json? person, Map<String, Object?> also = const {}}) => {
  start: person ?? bookkeeper(),
  '/activity/record/': {'status': 'success'},
  Doc.ownerEquity.history: {
    'transactions': [owned(9, 'withdrawal', 1500.5, note: 'December drawing'), owned(4, 'injection', 250000)],
    'total_injections': 250000,
    'total_withdrawals': 1500.5,
    'net_contributed': 248499.5,
  },
  accounts: {
    'accounts': ["Owner's Capital", 'Retained Earnings'],
  },
  Doc.ownerEquity.save: done(10),
  Doc.ownerEquity.remove: done(9),
  overview: {
    'open': [
      {'year': 2026, 'month': 12, 'profit': -20.5},
      {'year': 2026, 'month': 11, 'profit': 5000},
    ],
    'closed': [
      {
        'year': 2026,
        'month': 10,
        'sales': 900,
        'cogs': 500,
        'expenses': 100,
        'profit': 300,
        'closed_at': '2026-11-02T10:00:00.5',
      },
    ],
    'total_closed_profit': 300,
    'retained_earnings_balance': 300,
  },
  close: done(202611),
  reverse: done(202610),
  Doc.openingCash.open: const Told({
    'amount': 1500.5,
    'entry_date': '2026-01-01',
    'journal_id': 7,
    'is_set': true,
  }, version: 'v1'),
  Doc.openingCash.save: done(),
  Doc.invoicePdf.open: papers(),
  Doc.invoicePdf.save: {...done(), 'success': true, 'message': 'Invoice PDF settings saved.'},
  ...also,
};

Json papers({String version = 's1', bool texts = true}) => {
  'status': 'success',
  'settings': {
    'version': version,
    'address': 'Hall Road\nLahore',
    'phone': '0300-1234567',
    'email': '',
    if (texts)
      'texts': [
        {'text_id': 3, 'title': 'Warranty', 'body': 'Seven days.', 'on_new_sales': true},
      ],
  },
};

Future<void> menu(WidgetTester tester, Place place) async {
  await tab(tester, 'All');
  await seek(tester, find.text(place.label.now));
  await tap(tester, place.label.now);
}

/// The documents of the last [n] files that were made.
List<Object?> made(FakePhone phone, int n) => [
  for (final one in phone.documents.sublist(phone.documents.length - n)) one['filename'],
];

/// The app gives a day and a month as they are; so they are written in English.
Object english(Object? cell) => switch (cell) {
  {'month': final String month} => fullMonth(month),
  {'day': final String day} => day.substring(0, 10).split('-').reversed.join('/'),
  _ => cell!,
};

String listed(Object? rows) => [
  for (final row in (rows! as List).cast<List<Object?>>())
    [for (final one in row) '"${'${english(one)}'.replaceAll('"', '""')}"'].join(','),
].join('\n');

void main() {
  setUpAll(() => initializeDateFormatting('en'));
  setUpAll(realLetters);

  test("the files of the owner's entries and of the closed months are the website's", () {
    for (final one in cases('logs')) {
      final answer = Answer(200, one['answer']), today = one['today'] as String;
      final files = one['kind'] == 'equity' ? Equity.of(answer)!.files(today) : Months.of(answer)!.files(today);
      final [FileOffer pdf, FileOffer list] = files;
      final drawn = given(pdf, 'drawn')! as Json;
      expect({
        ...drawn,
        'rows': [
          for (final row in drawn['rows'] as List) [for (final cell in row as List) english(cell)],
        ],
      }, one['pdf']);
      expect(listed(given(list, 'made')), one['csv']);
      expect(
        (pdf.format, pdf.needs, pdf.name),
        (Format.pdf, 'pdf_export.reports', '${one['name']}'.replaceAll('.csv', '.pdf')),
      );
      expect((list.format, list.needs, list.name), (Format.csv, 'excel_export', one['name']));
    }
  });

  testWidgets("the owner's entries, with their files, and a new one that is saved once", (tester) async {
    final (site, phone) = await open(tester, company());
    await menu(tester, Place.ownerEquity);
    expect(site.askedFor(Doc.ownerEquity.history).last.url.queryParameters, {'limit': '100000'});
    expect((seen('−1,500.50') || seen('-1,500.50'), seen('+250,000')), (true, true));
    await press(tester, 'Share');
    expect(made(phone, 2), ['owner_equity_2026-12-22.pdf', 'owner_equity_2026-12-22.csv']);
    await tester.tapAt(const Offset(10, 10));
    await tester.pumpAndSettle();

    await tap(tester, 'New owner entry');
    await tap(tester, 'Record');
    expect((part('Enter an amount greater than 0.'), asked(site, Doc.ownerEquity.save)), (true, 0));
    await tap(tester, 'Injection');
    await type(tester, 'Amount', '1,250.5');
    await tap(tester, 'Retained Earnings');
    await type(tester, 'Note (optional)', ' for the shop ');
    expect(kept(phone).keys, ['owner_equity'], reason: 'it is kept while it is not saved');
    await tap(tester, 'Record');
    expect(sent(site, Doc.ownerEquity.save), {
      'direction': 'injection',
      'equity_account': 'Retained Earnings',
      'amount': '1250.50',
      'txn_date': '2026-12-22',
      'description': 'for the shop',
    });
    expect(site.askedFor(Doc.ownerEquity.save).single.headers[key], hasLength(36));
    expect((seen('Recorded'), find.byType(FloatingActionButton).evaluate().length, phone.kept), (true, 1, null));
    expect(asked(site, Doc.ownerEquity.history), 2, reason: 'the list is asked again');
  });

  testWidgets('an entry is deleted after a question, and an answer that never came is asked for', (tester) async {
    var lost = true;
    final (site, _) = await open(
      tester,
      company(
        also: {
          Doc.ownerEquity.remove: (http.Request _) => lost ? throw http.ClientException('lost') : done(9),
          settle: (http.Request _) => lost
              ? throw http.ClientException('lost')
              : {'status': 'success', 'saved': true, 'entry': done(9)['entry']},
        },
      ),
    );
    await menu(tester, Place.ownerEquity);
    await tap(tester, "Owner's Capital", first: true);
    expect(seen('December drawing'), true);
    await tap(tester, 'Delete');
    expect(part('Its journal entry will be removed too.'), true);
    await tap(tester, 'Yes, delete');
    expect((part('It may be deleted already'), find.byType(FloatingActionButton).evaluate().length), (true, 0));
    lost = false;
    await tap(tester, 'Ask now');
    expect(seen('Deleted Successfully'), true);
    expect(sent(site, Doc.ownerEquity.remove), {'txn_id': 9});
    expect(asked(site, Doc.ownerEquity.remove), 1);
  });

  testWidgets('a month is closed once it is over, and a closed one can be opened again', (tester) async {
    final (site, phone) = await open(tester, company());
    await menu(tester, Place.monthClose);
    expect((part('From 31 December 2026'), seen('Can be closed')), (true, true));
    await tap(tester, 'December 2026');
    expect(find.byType(AlertDialog), findsNothing);
    await tap(tester, 'November 2026');
    expect((seen('Close November 2026?'), part('Profit: 5,000')), (true, true));
    await tap(tester, 'Close month');
    expect(sent(site, close), {'year': 2026, 'month': 11});
    expect(seen('November 2026 closed'), true);
    await tap(tester, 'October 2026');
    expect((seen('Reverse this close'), seen('900')), (true, true));
    await tap(tester, 'Reverse this close');
    await tap(tester, 'Reverse');
    expect(sent(site, reverse), {'year': 2026, 'month': 10});
    expect(part('Re-opened'), true);
    expect(site.askedFor(reverse).single.headers[key], hasLength(36));
    await press(tester, 'Share');
    expect(made(phone, 2), ['month_end_close_2026-12-22.pdf', 'month_end_close_2026-12-22.csv']);
  });

  testWidgets('who may only look changes none of these', (tester) async {
    final (site, _) = await open(tester, company(person: {...bookkeeper(), 'read_only': true}));
    await menu(tester, Place.ownerEquity);
    expect(find.byType(FloatingActionButton), findsNothing);
    await tap(tester, "Owner's Capital", first: true);
    expect(seen('Delete'), false);
    await tester.tapAt(const Offset(10, 10));
    await tester.pumpAndSettle();
    await back(tester);
    await menu(tester, Place.monthClose);
    await tap(tester, 'November 2026');
    expect(find.byType(AlertDialog), findsNothing);
    await tap(tester, 'October 2026');
    expect((seen('Closed on'), seen('Reverse this close')), (true, false));
    await tester.tapAt(const Offset(10, 10));
    await tester.pumpAndSettle();
    await back(tester);
    await menu(tester, Place.openingCash);
    expect((part('1,500.50'), find.byType(TextField).evaluate().length, seen('Save')), (true, 0, false));
    expect([close, reverse, Doc.openingCash.save].map((path) => asked(site, path)), [0, 0, 0]);
  });

  testWidgets('the opening cash is set over the one that was read, and nought is an amount', (tester) async {
    final (site, phone) = await open(tester, company());
    await menu(tester, Place.openingCash);
    expect((part('Rs 1,500.50'), seen('1 January 2026')), (true, true));
    await type(tester, 'Opening Cash in Hand', '');
    await tap(tester, 'Save');
    expect((part('Enter a valid amount'), asked(site, Doc.openingCash.save)), (true, 0));
    await type(tester, 'Opening Cash in Hand', '0');
    await tap(tester, 'Save');
    final request = site.askedFor(Doc.openingCash.save).single;
    expect(sent(site, Doc.openingCash.save), {'amount': '0.00'});
    expect((request.headers[version], request.headers[key]?.length, phone.kept), ('v1', 36, null));
    expect((part('Opening cash saved'), seen('Check this phone')), (true, true), reason: 'back on the menu');
  });

  testWidgets('an opening cash that someone else set meanwhile is not written over', (tester) async {
    final (site, _) = await open(
      tester,
      company(
        also: {
          Doc.openingCash.save: const Told({'status': 'stale', 'message': 'Someone else changed it.'}, code: 409),
        },
      ),
    );
    await menu(tester, Place.openingCash);
    await type(tester, 'Opening Cash in Hand', '90');
    await tap(tester, 'Save');
    expect(part('Someone else changed it.'), true);
    await tap(tester, 'Open it as it is now');
    expect((asked(site, Doc.openingCash.open), seen('1,500.50')), (2, true), reason: 'in the box, as it is now');
  });

  testWidgets("the invoice's lines and texts are kept while they are typed, and saved together", (tester) async {
    final (site, phone) = await open(tester, company());
    await menu(tester, Place.invoicePdf);
    expect((seen('Hall Road\nLahore'), seen('Warranty'), seen('Seven days.')), (true, true, true));
    await type(tester, 'Email', ' shop@example.com ');
    await tap(tester, 'Add a text');
    await type(tester, 'Title, for example Warranty', 'Returns', last: true);
    await tap(tester, 'Save');
    expect((part('Each ready text needs a title and its wording.'), asked(site, Doc.invoicePdf.save)), (true, 0));
    await tester.pumpWidget(const SizedBox()); // the phone closes the app

    final (again, _) = await open(tester, company(), phone: phone);
    await tap(tester, 'Invoice PDF · Unfinished');
    expect((seen('Returns'), asked(again, Doc.invoicePdf.open)), (true, 0));
    await type(tester, 'What prints on the invoice', 'Within a week.', last: true);
    await tap(tester, 'Tick it on every new sale', last: true);
    await tap(tester, 'Save');
    expect(sent(again, Doc.invoicePdf.save), {
      'version': 's1',
      'address': 'Hall Road\nLahore',
      'phone': '0300-1234567',
      'email': 'shop@example.com',
      'texts': [
        {'text_id': 3, 'title': 'Warranty', 'body': 'Seven days.', 'on_new_sales': true},
        {'text_id': null, 'title': 'Returns', 'body': 'Within a week.', 'on_new_sales': true},
      ],
    });
    expect((seen('Invoice PDF settings saved.'), phone.kept), (true, null));
  });

  testWidgets('settings someone else changed can be opened as they are now', (tester) async {
    var held = 's1';
    final (site, _) = await open(
      tester,
      company(
        also: {
          Doc.invoicePdf.open: (http.Request _) => papers(version: held, texts: false),
          Doc.invoicePdf.save: const Told({'success': false, 'message': 'Someone else changed these.'}, code: 400),
        },
      ),
    );
    await menu(tester, Place.invoicePdf);
    expect(seen('Add a text'), false, reason: 'the notes are switched off for this company');
    await type(tester, 'Phone', '1');
    await tap(tester, 'Save');
    expect((part('Someone else changed these.'), seen('Open it as it is now')), (true, false));
    expect(sent(site, Doc.invoicePdf.save).containsKey('texts'), false);
    held = 's2';
    await tap(tester, 'Save');
    await tap(tester, 'Open it as it is now');
    expect(seen('0300-1234567'), true);
  });
}
