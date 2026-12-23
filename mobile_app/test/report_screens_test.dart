// The pages of the accounts reports and of Invoices & Bills.
import 'dart:async';
import 'dart:convert';

import 'package:financee_go/amounts.dart' show exact;
import 'package:financee_go/api.dart' show Json;
import 'package:financee_go/screens/parts.dart';
import 'package:financee_go/screens/places.dart';
import 'package:financee_go/unsaved.dart';
import 'package:flutter_test/flutter_test.dart' hide Retry;
import 'package:http/http.dart' as http;
import 'package:material_ui/material_ui.dart';

import 'book_shop.dart';
import 'fakes.dart';
import 'open.dart';
import 'sale_shop.dart' show asked, document, press, sent, type;

/// Opens a page of the "All" tab or of the "Reports".
Future<void> page(WidgetTester tester, String name, {String within = 'Reports'}) async {
  await tab(tester, within);
  await seek(tester, find.text(name));
  await tap(tester, name);
}

Future<void> ledgerOfNoor(WidgetTester tester, [String name = 'Detailed Ledger']) async {
  await page(tester, name);
  await type(tester, 'Party Name', 'al n');
  await tap(tester, 'AL NOOR MOBILE');
}

Color? inkOf(WidgetTester tester, String text) => tester.widget<Text>(find.text(text)).style?.color;

Map<String, String> query(Site site, String path) => site.askedFor(path).last.url.queryParameters;

void main() {
  setUpAll(realLetters);

  testWidgets('a Detailed Ledger opens with this year, and says who owes whom', (tester) async {
    final (made, _) = await open(tester, books());
    await ledgerOfNoor(tester);
    expect(sent(made, report('detailed-ledger2')), {
      'party_name': 'AL NOOR MOBILE',
      'from_date': '2026-01-01',
      'to_date': '2026-12-22',
    });
    expect(find.text('You owe'), findsOneWidget);
    expect(find.text('Rs 99.50'), findsOneWidget);
    expect(find.text('Rs 500 Dr'), findsOneWidget);
    expect((find.text('Rs 2,901').evaluate().length, find.text('Rs 3,500.50').evaluate().length), (1, 1));
    await seek(tester, find.text('Receipt #4'));
    expect(find.text('Opening Balance (brought forward)'), findsOneWidget);
    expect(find.text('November 2026'), findsOneWidget);
    expect(find.text('December 2026'), findsOneWidget);
    expect(find.text('Balance 3,401 Dr'), findsOneWidget);
    expect(find.textContaining('Partially settled · Applied\u00A01,000 · Invoice due\u00A01,901'), findsOneWidget);
  });

  testWidgets('an entry of it opens with its pieces, and the way to the invoice', (tester) async {
    final (made, _) = await open(tester, {...books(), '/sale/get-sale/': Told(document(id: 9), version: 'v1')});
    await ledgerOfNoor(tester);
    await seek(tester, find.text('Sale Invoice #9'));
    await tap(tester, 'Sale Invoice #9');
    expect(find.text('PHONE X'), findsOneWidget);
    expect(find.textContaining('A1 (Box open)'), findsOneWidget);
    expect(find.text('Remaining invoice due'), findsOneWidget);
    expect(find.text('1,901'), findsOneWidget);
    await tap(tester, 'Open');
    expect(made.askedFor('/sale/get-sale/').single.url.queryParameters['current_id'], '9');
    expect(find.widgetWithText(AppBar, 'Sale Invoice #9'), findsOneWidget);
  });

  testWidgets('a Party Ledger opens from the beginning, with its days to choose', (tester) async {
    final (made, _) = await open(tester, books());
    await ledgerOfNoor(tester, 'Party Ledger');
    expect(
      (sent(made, report('detailed-ledger'))['from_date'], sent(made, report('detailed-ledger'))['to_date']),
      ('2000-01-01', '2026-12-22'),
    );
    await tap(tester, 'This month');
    expect(sent(made, report('detailed-ledger'))['from_date'], '2026-12-01');
    await seek(tester, find.text('Paid in part'));
    expect(find.textContaining('J#72'), findsOneWidget);
  });

  testWidgets('its files are of the whole ledger, as the website has them', (tester) async {
    final (made, phone) = await open(tester, books());
    made.ticket = 'ticket-1';
    await ledgerOfNoor(tester);
    await press(tester, 'Share');
    expect(find.text('With details'), findsOneWidget);
    expect(phone.scripts.last, ['/static/js/locale_pdf.js', '/static/js/detailed_ledger2.js']);
    final [_, detailed, list] = phone.documents;
    final [name, how, given] = detailed['drawn']! as List;
    expect([name, how], ['FinanceeLedgerFiles', 'pdf']);
    expect((given as List).last, true);
    expect(((given.first as Json)['rows'] as List).length, 3);
    expect(detailed['filename'], 'Ledger_AL_NOOR_MOBILE_2026-01-01_2026-12-22_Detailed.pdf');
    expect(list['filename'], 'Ledger_AL_NOOR_MOBILE_2026-01-01.csv');
  });

  testWidgets('a company without the files has no button for them', (tester) async {
    await open(tester, books(person: bookkeeper(features: {'pdf_export.reports': false, 'excel_export': false})));
    await page(tester, 'Trial Balance');
    expect(find.text('Full journal totals'), findsOneWidget);
    expect(find.byTooltip('Share'), findsNothing);
  });

  testWidgets('the Cash Ledger has money in green and money out red', (tester) async {
    final (made, _) = await open(tester, books());
    await page(tester, 'Cash Ledger');
    expect(sent(made, report('cash-ledger')), {'from_date': '2026-01-01', 'to_date': '2026-12-22'});
    await seek(tester, find.text('−1,500'));
    final colors = Theme.of(tester.element(find.text('−1,500'))).colorScheme;
    expect(inkOf(tester, '−1,500'), colors.ink(Tone.bad));
    expect(inkOf(tester, '+3,500.50'), colors.ink(Tone.good));
    expect(find.text('Balance 2,500.50 Dr'), findsOneWidget);
  });

  testWidgets('who is owed and who owes, and from there to the ledger', (tester) async {
    final (made, _) = await open(tester, books());
    await page(tester, 'Accounts Receivable');
    expect(find.text('Rs 2,050.50'), findsOneWidget);
    await tester.enterText(find.byType(TextField), 'shop');
    await tester.pump();
    expect(find.text('AL NOOR MOBILE'), findsNothing);
    expect(find.text('Rs 600'), findsOneWidget, reason: 'the total is of those that are shown');
    await tester.enterText(find.byType(TextField), '');
    await tester.pump();
    await tap(tester, 'AL NOOR MOBILE');
    expect(find.widgetWithText(AppBar, 'Detailed Ledger'), findsOneWidget);
    expect(sent(made, report('detailed-ledger2'))['party_name'], 'AL NOOR MOBILE');
    await back(tester);
    await back(tester);
    await page(tester, 'Accounts Payable');
    expect(inkOf(tester, '90.25'), Theme.of(tester.element(find.text('90.25'))).colorScheme.ink(Tone.bad));
  });

  testWidgets('banks and the trial balance', (tester) async {
    await open(tester, books());
    await page(tester, 'Bank Accounts');
    expect(find.text('Rs 1,200.50'), findsOneWidget);
    await seek(tester, find.text('MEEZAN BANK'));
    expect(find.text(exact(-120050)), findsOneWidget);
    await back(tester);
    await page(tester, 'Trial Balance');
    expect(find.text('Rs 2,401'), findsOneWidget);
    await seek(tester, find.text('Cash'));
    expect(find.text('99.50 Cr'), findsOneWidget);
    expect(find.text('1000 · Asset\nDebit\u00A04,000.50 · Credit\u00A01,500'), findsOneWidget);
  });

  testWidgets('the expenses are the balances of now, or what was spent in some days', (tester) async {
    final (made, _) = await open(tester, books());
    await page(tester, 'Expenses');
    expect(sent(made, report('expenses')), <String, Object?>{});
    expect(find.text('45,000'), findsOneWidget);
    await tap(tester, 'Yesterday');
    expect(sent(made, report('expenses')), {'from_date': '2026-12-21', 'to_date': '2026-12-21'});
    expect(find.text('Rs 1,500'), findsOneWidget);
    expect(find.text('Balance 45,000'), findsOneWidget);
  });

  testWidgets('no word from the website is said, and asked again', (tester) async {
    final (made, _) = await open(tester, books(also: {report('trial-balance'): 502}));
    await page(tester, 'Trial Balance');
    expect(find.byType(Retry), findsOneWidget);
    made.answers[report('trial-balance')] = books()[report('trial-balance')];
    await tap(tester, 'Try again');
    expect(find.text('Full journal totals'), findsOneWidget);
  });

  testWidgets('the sales invoices open with this month, and what is due on each', (tester) async {
    final (made, _) = await open(tester, books());
    await page(tester, 'Sales Invoices', within: 'All');
    expect(query(made, invoiceAt(Doc.sale)), {'from': '2026-12-01', 'to': '2026-12-22'});
    expect(find.text('Sales invoices: 2'), findsOneWidget);
    expect(find.text('Rs 2,702'), findsOneWidget);
    await seek(tester, find.text('Due 2,702'));
    expect(find.text('Settled'), findsOneWidget);
    expect(find.textContaining('Returned\u00A0100'), findsOneWidget);
  });

  testWidgets('each letter is a question of its own, and a late answer is not shown', (tester) async {
    final late = Completer<Object?>();
    final (made, _) = await open(
      tester,
      books(
        also: {
          invoiceAt(Doc.sale): (http.Request request) => switch (request.url.queryParameters['q']) {
            'f' => late.future,
            'fa' => invoiceList([listed(40, 'FALCON MOBILES', paid: '1.00', due: '0.00', status: 'settled')]),
            _ => invoiceList([listed(41, 'AL NOOR MOBILE', paid: '1.00', due: '0.00', status: 'settled')]),
          },
        },
      ),
    );
    await page(tester, 'Sales Invoices', within: 'All');
    await tester.enterText(find.byType(TextField), 'f');
    await tester.pump();
    await tester.enterText(find.byType(TextField), 'fa');
    await tester.pumpAndSettle();
    late.complete(invoiceList([listed(1, 'LATE')]));
    await tester.pumpAndSettle();
    expect(find.text('LATE'), findsNothing);
    expect(asked(made, invoiceAt(Doc.sale)), 3);
    await seek(tester, find.byType(Marked));
    expect(tester.widget<Marked>(find.byType(Marked)).name, 'FALCON MOBILES');
  });

  testWidgets('nothing in these days offers all of them', (tester) async {
    final (made, _) = await open(
      tester,
      books(
        also: {
          invoiceAt(Doc.purchase): (http.Request request) => request.url.queryParameters.containsKey('from')
              ? invoiceList([])
              : invoiceList(
                  [listed(7, 'PRIME WHOLESALE', expenses: '50.00')],
                  settled: false,
                  linked: true,
                  count: 2500,
                ),
        },
      ),
    );
    await page(tester, 'Purchase Bills', within: 'All');
    expect(find.text('No purchase bills found.'), findsOneWidget);
    await tap(tester, 'Search all dates');
    expect(query(made, invoiceAt(Doc.purchase)), isEmpty);
    expect(find.text('The newest 1 of 2,500 are listed. The totals count all of them.'), findsOneWidget);
    expect(find.text('Rs 5,852'), findsOneWidget);
    await seek(tester, find.byType(Marked));
    expect(find.textContaining('Final cost\u00A03,000'), findsOneWidget);
    expect(find.textContaining('Due'), findsNothing, reason: 'this company does not say what is paid');
  });

  testWidgets('one invoice tells what was paid on it and what came back', (tester) async {
    final (made, _) = await open(tester, {...books(), '/sale/get-sale/': Told(document(), version: 'v1')});
    await page(tester, 'Sales Invoices', within: 'All');
    await seek(tester, find.text('AL NOOR MOBILE'));
    await tap(tester, 'AL NOOR MOBILE');
    expect(find.text('20 December 2026 · Partially settled'), findsOneWidget);
    expect(find.text('Rs 450.50'), findsNWidgets(2)); // what is due, and the profit
    await seek(tester, find.text('Receipt #4'));
    expect(find.text('Sale Return #9'), findsOneWidget);
    expect(find.textContaining('A2 – Returned'), findsOneWidget);
    expect(find.text('Cost and profit are for the pieces that did not come back.'), findsOneWidget);
    expect(find.text('Linked expenses'), findsNothing);
    await tap(tester, 'Open to share or edit');
    expect(made.askedFor('/sale/get-sale/').single.url.queryParameters['current_id'], '41');
  });

  testWidgets('who may not open sales is not offered the page of one', (tester) async {
    await open(tester, books(person: bookkeeper(hidden: {Place.sale, Place.receipt})));
    await page(tester, 'Sales Invoices', within: 'All');
    await seek(tester, find.text('AL NOOR MOBILE'));
    await tap(tester, 'AL NOOR MOBILE');
    expect(find.text('Pieces'), findsOneWidget);
    expect(find.text('Open to share or edit'), findsNothing);
  });

  testWidgets('the allocations by kind and state, and older ones under them', (tester) async {
    final (made, _) = await open(tester, books());
    await page(tester, 'Allocations', within: 'All');
    expect(query(made, allocations), {'status': 'outstanding'});
    await seek(tester, find.text('Show older'));
    expect(find.text('450.50'), findsOneWidget);
    expect(find.text('—'), findsOneWidget, reason: 'nobody knows what is due on an older one');
    await tap(tester, 'Show older');
    expect(query(made, allocations), {'kind': 'sale', 'status': 'outstanding', 'page': '2'});
    expect(find.byType(Marked, skipOffstage: false), findsNWidgets(4));
    expect(find.text('Show older'), findsNothing);
    await tester.drag(find.byType(Scrollable).last, const Offset(0, 900));
    await tester.pumpAndSettle();
    await tap(tester, 'Purchase Bills');
    await tap(tester, 'All statuses');
    expect(query(made, allocations), {'kind': 'purchase', 'status': 'all'});
  });

  testWidgets('the linked expenses, by what is asked and with their files', (tester) async {
    final (made, phone) = await open(tester, books());
    made.ticket = 'ticket-1';
    await page(tester, 'Linked Expenses', within: 'All');
    expect(query(made, linkedAt), {
      'from': '2026-12-01',
      'to': '2026-12-22',
      'party': '',
      'status': '',
      'bill': '',
      'serial': '',
    });
    await tester.enterText(find.widgetWithText(TextField, 'Bill number or serial'), '٧');
    await tester.pumpAndSettle();
    expect((query(made, linkedAt)['bill'], query(made, linkedAt)['serial']), ('7', ''));
    await tester.enterText(find.widgetWithText(TextField, 'Bill number or serial'), 'SN-1');
    await tester.pumpAndSettle();
    expect((query(made, linkedAt)['bill'], query(made, linkedAt)['serial']), ('', 'SN-1'));
    await tap(tester, 'Partly attached');
    expect(query(made, linkedAt)['status'], 'partial');
    await seek(tester, find.textContaining('PMT-3'));
    expect(find.textContaining('+2 more'), findsOneWidget);
    expect(find.text('Not attached 250.50'), findsOneWidget);
    await press(tester, 'Share');
    final table = ((phone.documents.first['drawn']! as List).last as List).single as Json;
    expect(table['filters'], [
      [
        'From Date',
        {'day': '2026-12-01'},
      ],
      [
        'To Date',
        {'day': '2026-12-22'},
      ],
      ['Status', 'Partly attached'],
      ['Serial', 'SN-1'],
    ]);
  });

  testWidgets('a company that never sees a serial is not asked for one', (tester) async {
    final lists = books()[linkedLists]! as Json;
    final (made, _) = await open(
      tester,
      books(
        person: bookkeeper(stock: 'quantity'),
        also: {
          linkedLists: {...lists, 'no_serials': true},
        },
      ),
    );
    await page(tester, 'Linked Expenses', within: 'All');
    expect(query(made, linkedAt).containsKey('serial'), false);
    expect(find.widgetWithText(TextField, 'Bill No.'), findsOneWidget);
    expect(jsonEncode(made.asked.map((one) => '${one.url}').toList()).contains('serial'), false);
  });
}
