// The pages of the stock, sales and monthly reports.
import 'dart:async';
import 'dart:convert';

import 'package:financee_go/api.dart' show Json;
import 'package:financee_go/screens/chart.dart';
import 'package:financee_go/screens/parts.dart' hide inkOf;
import 'package:financee_go/screens/places.dart';
import 'package:financee_go/serials.dart';
import 'package:financee_go/unsaved.dart' show Doc;
import 'package:flutter_test/flutter_test.dart' hide Retry;
import 'package:http/http.dart' as http;
import 'package:material_ui/material_ui.dart';

import 'book_shop.dart';
import 'fakes.dart';
import 'figure_shop.dart';
import 'open.dart';
import 'report_screens_test.dart' show inkOf, page, query;
import 'sale_shop.dart' show asked, document, press, sent, type;

Finder bar(String title) => find.descendant(of: find.byType(AppBar), matching: find.text(title));

/// Asks one of the reports about a single piece.
Future<void> askSerial(WidgetTester tester, String serial) async {
  await tester.enterText(find.byType(TextField), serial);
  await tester.testTextInput.receiveAction(TextInputAction.search);
  await tester.pumpAndSettle();
}

/// The table a file is made of.
Json tableIn(FakePhone phone) =>
    ((phone.documents.firstWhere((one) => one.containsKey('drawn'))['drawn']! as List).last as List).first as Json;

List<Object?> firsts(Json table, int column) => [for (final row in table['rows'] as List) (row as List)[column]];

void main() {
  setUpAll(realLetters);

  group('stock', () {
    testWidgets('how much of each item there is, and where', (tester) async {
      final (made, _) = await open(tester, figures());
      await page(tester, 'Stock Report');
      expect(find.text('Items in stock'), findsOneWidget);
      expect(query(made, stockAt)['report'], 'stock-summary');
      await seek(tester, find.text('PHONE X'));
      expect(find.textContaining('Main Shop\u00A02 · In shipping\u00A01'), findsOneWidget);
      expect(find.text('1 reserved'), findsOneWidget);
      expect(inkOf(tester, 'Out of stock'), Theme.of(tester.element(find.text('PHONE X'))).colorScheme.ink(Tone.bad));
      await tap(tester, 'PHONE X');
      expect(bar('Item Detail'), findsOneWidget);
      expect(sent(made, report('item-detail')), {'item_name': 'PHONE X'});
    });

    testWidgets('a report is shown without the locations when these do not come', (tester) async {
      await open(tester, figures(also: {stockAt: 502}));
      await page(tester, 'Stock Report');
      expect(find.text('The locations could not be loaded, so this report is shown without them.'), findsOneWidget);
      await seek(tester, find.text('PHONE X'));
      expect(find.byType(Retry), findsNothing);
    });

    testWidgets('and nobody asks for them in a company without', (tester) async {
      final (made, _) = await open(tester, figures(also: {screen('stock'): carriedBy(places: false, costs: false)}));
      await page(tester, 'Stock Report');
      expect(asked(made, stockAt), 0);
      expect(find.textContaining('Main Shop'), findsNothing);
    });

    testWidgets('every serial under its item, and a search opens what it finds', (tester) async {
      final (made, phone) = await open(tester, figures());
      await page(tester, 'Stock Serial Wise');
      expect(find.text('A2'), findsNothing);
      await seek(tester, find.text('PHONE X'));
      await tap(tester, 'PHONE X');
      await seek(tester, find.text('A3'));
      expect(find.textContaining('Reserved for FALCON MOBILES · '), findsOneWidget);
      expect(find.textContaining('In shipping to Godown · TR-2'), findsOneWidget);
      expect(find.text('B1', skipOffstage: false), findsNothing);

      await tester.drag(find.byType(Scrollable).last, const Offset(0, 900));
      await tester.pumpAndSettle();
      await tester.enterText(find.byType(TextField), 'falcon');
      await tester.pumpAndSettle();
      expect(find.text('CHARGER'), findsNothing);
      await seek(tester, find.text('A2'));
      expect(find.text('A1'), findsNothing);
      await press(tester, 'Share');
      final table = tableIn(phone);
      expect((table['rows'] as List).length, 1, reason: 'the files hold what the search leaves');
      expect(firsts(table, 1), ['PHONE X'], reason: 'and say of which item it is');
      await tester.tapAt(const Offset(180, 20));
      await tester.pumpAndSettle();
      await tap(tester, 'A2');
      expect(bar('Serial Ledger'), findsOneWidget);
      expect(sent(made, report('serial-ledger')), {'serial': 'A2'});
    });

    testWidgets('what the stock is worth, with the expenses on it', (tester) async {
      await open(tester, figures());
      await page(tester, 'Stock Worth');
      for (final sum in ['Rs 82,300.50', 'Rs 94,750', 'Rs 500', 'Rs 82,800.50']) {
        expect(find.text(sum), findsOneWidget, reason: sum);
      }
      await seek(tester, find.text('PHONE X'));
      expect(find.text('82,000.50'), findsOneWidget);
      await tap(tester, 'PHONE X');
      await seek(tester, find.text('A1'));
      expect(find.textContaining('Final cost'), findsWidgets);
      expect(find.text('Final cost 41,500'), findsOneWidget);
      expect(find.text('Market 47,150'), findsOneWidget);
    });

    testWidgets('the story of an item, by months, and of other days', (tester) async {
      final (made, phone) = await open(tester, figures());
      await page(tester, 'Item History');
      expect(asked(made, report('item-history')), 0, reason: 'of which item is not said yet');
      await type(tester, 'Item', 'phone');
      await tap(tester, 'PHONE X');
      expect(sent(made, report('item-history')), {
        'item_name': 'PHONE X',
        'from_date': '2000-01-01',
        'to_date': '2026-12-22',
      });
      expect(asked(made, stockAt), 0, reason: 'the website shows no locations there');
      expect((find.text('Bought').evaluate().length, find.text('Returned by customers').evaluate().length), (1, 1));
      await seek(tester, find.text('November 2026'));
      await seek(tester, find.text('+2'));
      expect(find.textContaining('A1, A2'), findsOneWidget, reason: 'two pieces of one bill are one line');
      await tester.drag(find.byType(Scrollable).last, const Offset(0, 900));
      await tester.pumpAndSettle();
      await tap(tester, 'This month');
      expect(sent(made, report('item-history'))['from_date'], '2026-12-01');
      await press(tester, 'Share');
      expect((tableIn(phone)['rows'] as List).length, 4, reason: 'every piece has its row in a file');
    });

    testWidgets('an item that has no stock says so', (tester) async {
      final (made, _) = await open(tester, figures(also: {report('item-detail'): <Object?>[]}));
      await page(tester, 'Item Detail');
      await type(tester, 'Item', 'case');
      await tap(tester, 'CASE');
      expect(find.text('Nothing of this item is in stock.'), findsOneWidget);
      expect(find.byTooltip('Share'), findsNothing);
      expect(query(made, stockAt), {'report': 'item-detail', 'item': 'CASE'});
    });

    testWidgets('no item chosen any more: nothing of the last one stays, not even when it comes late', (tester) async {
      final late = Completer<Object?>();
      await open(tester, figures(also: {report('item-detail'): (http.Request _) => late.future}));
      await page(tester, 'Item Detail');
      await type(tester, 'Item', 'case');
      await tester.tap(find.text('CASE'));
      await tester.pump();
      await tester.pump(const Duration(seconds: 1));
      expect(find.byType(Waiting), findsOneWidget);
      await tester.tap(find.byTooltip('Edit'));
      await tester.pump(const Duration(seconds: 1));
      late.complete(figures()[report('item-detail')]);
      await tester.pumpAndSettle();
      expect(find.byType(Waiting), findsNothing);
      expect(find.text('A1'), findsNothing);
    });

    testWidgets('when each item was last sold, or that it never was', (tester) async {
      final (made, _) = await open(tester, figures());
      await page(tester, 'Items Last Sale');
      expect(find.text('Never sold'), findsOneWidget);
      expect(find.text('Mon, 21 Dec'), findsOneWidget);
      await tap(tester, 'PHONE X');
      expect(bar('Item History'), findsOneWidget);
      expect(sent(made, report('item-history'))['item_name'], 'PHONE X');
    });
  });

  group('a piece', () {
    testWidgets('its story, how it stands, what it cost and where it is', (tester) async {
      final (made, _) = await open(tester, {...figures(), '/sale/get-sale/': Told(document(id: 90), version: 'v1')});
      await page(tester, 'Serial Ledger');
      await askSerial(tester, ' A1 ');
      expect(sent(made, report('serial-ledger')), {'serial': 'A1'});
      expect(query(made, serialAt), {'report': 'serial-ledger', 'serial': 'A1'});
      expect(query(made, costAt), {'report': 'serial-ledger', 'serial': 'A1'});
      expect(find.text('In stock'), findsOneWidget);
      await seek(tester, find.text('Cost of this piece'));
      await seek(tester, find.text('CARGO EXPENSE'));
      await seek(tester, find.text('41,500'));
      await seek(tester, find.text('Location of this piece'));
      expect(find.textContaining('In shipping to Godown', skipOffstage: false), findsWidgets);
      await seek(tester, find.text('Sale #90'));
      expect(find.text('Profit 4,920'), findsOneWidget);
      await seek(tester, find.text('Purchase #4'));
      await tap(tester, 'Sale #90');
      expect(made.askedFor('/sale/get-sale/').single.url.queryParameters['current_id'], '90');
    });

    testWidgets('the newest stands first, and a return is not a second profit', (tester) async {
      await open(tester, figures());
      await page(tester, 'Serial Ledger');
      await askSerial(tester, 'A1');
      await seek(tester, find.text('Sale #90'));
      expect(find.textContaining('Loss'), findsNothing);
      final back = find.textContaining('#2'), sale = find.text('Sale #90');
      expect(tester.getTopLeft(back.first).dy, lessThan(tester.getTopLeft(sale).dy));
    });

    testWidgets('one that is not here', (tester) async {
      await open(tester, figures(also: {report('serial-ledger'): <Object?>[]}));
      await page(tester, 'Serial Ledger');
      await askSerial(tester, 'ZZZ');
      expect(find.text('No piece with this serial was found.'), findsOneWidget);
      expect(find.text('Its story'), findsNothing);
      expect(find.byTooltip('Share'), findsNothing);
    });

    testWidgets('one side of the story does not say how the piece stands', (tester) async {
      await open(tester, figures());
      for (final (name, key) in [('Serial Ledger Purchase', 'purchase-only'), ('Serial Ledger Sale', 'sale-only')]) {
        await page(tester, name);
        await askSerial(tester, 'A1');
        expect(find.text('In stock'), findsNothing, reason: key);
        expect(find.text('Sold'), findsNothing, reason: key);
        await seek(tester, find.text('Its story'));
        await back(tester);
      }
    });

    testWidgets('the camera asks for the first serial it reads', (tester) async {
      final (made, phone) = await open(tester, figures());
      await page(tester, 'Serial Ledger Sold Flag');
      tester.testTextInput.hide();
      await openScanner(tester);
      await look(tester, phone, [const Code('A1')]);
      await tester.pumpAndSettle();
      expect(bar('Serial Ledger Sold Flag'), findsOneWidget);
      expect(asked(made, report('serial-ledger-sold-flag')), 1);
      expect(sent(made, report('serial-ledger-sold-flag')), {'serial': 'A1'});
      expect(phone.scanners.single.closed, true);
    });
  });

  group('transfers', () {
    testWidgets('open with the days of the website, and ask for what is chosen', (tester) async {
      final (made, phone) = await open(tester, figures());
      await page(tester, 'Stock Transfers');
      expect(query(made, transfersAt), {
        'from': '2026-12-01',
        'to': '2026-12-22',
        'location': '',
        'state': '',
        'serial': '',
      });
      await tap(tester, 'Godown');
      await tap(tester, 'In shipping', first: true);
      await tester.enterText(find.byType(TextField), 'a١');
      await tester.pumpAndSettle();
      expect(query(made, transfersAt), {
        'from': '2026-12-01',
        'to': '2026-12-22',
        'location': '2',
        'state': 'in_shipping',
        'serial': 'a1',
      });
      await seek(tester, find.text('10 days on its way'));
      await press(tester, 'Share');
      expect(
        [for (final one in tableIn(phone)['filters'] as List) (one as List)[0]],
        ['From Date', 'To Date', 'Location', 'Status', 'Serial'],
      );
    });

    testWidgets('what opens the page failed, and is asked for again', (tester) async {
      final (made, _) = await open(tester, figures(also: {screen('stock_transfers'): 502}));
      await page(tester, 'Stock Transfers');
      expect(find.byType(Retry), findsOneWidget);
      expect(asked(made, transfersAt), 0);
      made.answers[screen('stock_transfers')] = figures()[screen('stock_transfers')];
      await tap(tester, 'Try again');
      expect(asked(made, transfersAt), 1);
      expect(find.byType(Retry), findsNothing);
    });
  });

  group('sales', () {
    testWidgets('the summary of this month, and of another time', (tester) async {
      final (made, _) = await open(tester, figures());
      await page(tester, 'Sales Summary');
      expect(query(made, sales('summary')), {'from': '2026-12-01', 'to': '2026-12-22'});
      expect(find.text('Rs 5,000.50'), findsOneWidget);
      expect(find.text('20.01%'), findsOneWidget);
      await seek(tester, find.byType(SplitBar));
      await seek(tester, find.text('Avg Invoice'));
      await seek(tester, find.text('1 return'));
      await tester.drag(find.byType(Scrollable).last, const Offset(0, 1200));
      await tester.pumpAndSettle();
      await tap(tester, 'Yesterday');
      expect(query(made, sales('summary')), {'from': '2026-12-21', 'to': '2026-12-21'});
    });

    testWidgets('no sale in these days', (tester) async {
      await open(
        tester,
        figures(
          also: {
            sales('summary'): {'net_sales': 0, 'invoice_count': 0, 'returns_count': 0},
            sales('sales-by-customer'): soldReport([], {'units': 0, 'revenue': 0}),
          },
        ),
      );
      for (final name in ['Sales Summary', 'Sales by Customer']) {
        await page(tester, name);
        expect(find.text('No sale in this time.'), findsOneWidget, reason: name);
        expect(find.byTooltip('Share'), findsNothing, reason: name);
        await back(tester);
      }
    });

    testWidgets('a product with a loss is red, and leads to its history', (tester) async {
      await open(tester, figures());
      await page(tester, 'Product Profitability');
      expect(find.text('Rs 300'), findsOneWidget);
      await seek(tester, find.text('CASE'));
      final loss = find.text('Loss 200 · −20.00%');
      expect(loss, findsOneWidget);
      expect(tester.widget<Text>(loss).style?.color, Theme.of(tester.element(loss)).colorScheme.ink(Tone.bad));
      await tap(tester, 'CASE');
      expect(bar('Item History'), findsOneWidget);
    });

    testWidgets('a customer leads to the ledger', (tester) async {
      final (made, _) = await open(tester, figures());
      await page(tester, 'Sales by Customer');
      await seek(tester, find.text('60.00% of sales'));
      await tap(tester, 'FALCON MOBILES');
      expect(sent(made, report('detailed-ledger2'))['party_name'], 'FALCON MOBILES');
    });

    testWidgets('each piece that was sold, and from there to its ledger', (tester) async {
      final (made, _) = await open(tester, figures());
      await page(tester, 'Sale-wise Profit');
      expect(find.text('Rs 4,870'), findsOneWidget);
      await seek(tester, find.textContaining('Loss 50'));
      await tap(tester, 'CASE');
      expect(sent(made, report('serial-ledger')), {'serial': 'C1'});
    });

    testWidgets('the trend by months, weeks or days', (tester) async {
      final (made, _) = await open(tester, figures());
      await page(tester, 'Sales Trend');
      expect(query(made, sales('trend'))['granularity'], 'month');
      await seek(tester, find.byType(TrendChart));
      await seek(tester, find.text('November 2026'));
      expect(find.text('Loss 100'), findsOneWidget);
      await tester.drag(find.byType(Scrollable).last, const Offset(0, 1200));
      await tester.pumpAndSettle();
      await tap(tester, 'Week');
      expect(query(made, sales('trend'))['granularity'], 'week');
    });

    testWidgets('an invoice of the register opens', (tester) async {
      final (made, _) = await open(tester, {...figures(), '/sale/get-sale/': Told(document(), version: 'v1')});
      await page(tester, 'Invoice Register');
      await seek(tester, find.text('AL NOOR MOBILE'));
      await tap(tester, 'AL NOOR MOBILE');
      expect(made.askedFor('/sale/get-sale/').single.url.queryParameters['current_id'], '41');
    });

    testWidgets('a search goes on over another time, and its box says so', (tester) async {
      final rows = [
        for (var n = 1; n < 9; n++)
          {'customer_name': 'SHOP $n', 'units': 1, 'invoices': 1, 'revenue': 100.0 * n, 'pct_of_total': 10.0},
      ];
      await open(tester, figures(also: {sales('sales-by-customer'): soldReport(rows)}));
      await page(tester, 'Sales by Customer');
      await tester.enterText(find.byType(TextField), 'shop 3');
      await tester.pumpAndSettle();
      expect(find.text('Rs 300'), findsOneWidget);
      await tap(tester, 'This year');
      expect(find.text('Rs 300'), findsOneWidget);
      expect(tester.widget<TextField>(find.byType(TextField)).controller!.text, 'shop 3');
    });
  });

  group('monthly', () {
    testWidgets('what the company owns and owes on a day', (tester) async {
      final (made, _) = await open(tester, figures());
      await page(tester, 'Company Position');
      expect(sent(made, report('monthly-position')), {'as_of_date': '2026-12-22'});
      final net = find.textContaining('1,499.50');
      expect(net, findsOneWidget);
      expect(tester.widget<Text>(net).style?.color, Theme.of(tester.element(net)).colorScheme.ink(Tone.bad));
      await seek(tester, find.text('Accounts Payable'));
      expect(find.byTooltip('Share'), findsOneWidget);
    });

    testWidgets('a month of large purchases says why it is a loss', (tester) async {
      final (made, _) = await open(tester, figures());
      await page(tester, 'Income Statement');
      expect(sent(made, report('monthly-income')), {'from_date': '2026-12-01', 'to_date': '2026-12-22'});
      expect(find.text('Net Loss'), findsOneWidget);
      await seek(tester, find.textContaining('sold or not'));
    });
  });

  group('a company that keeps its stock by quantity', () {
    testWidgets('never sees or is asked about a serial', (tester) async {
      final (made, _) = await open(tester, byQuantity());
      await page(tester, 'Stock Worth');
      expect(find.text('Rs 171,504'), findsOneWidget);
      await seek(tester, find.text('CASE'));
      expect(find.text('29 pieces'), findsOneWidget);
      await tap(tester, 'CASE');
      await seek(tester, find.textContaining('9 pieces × 256'));
      await back(tester);

      await page(tester, 'Stock Report');
      await tap(tester, 'CASE');
      expect(bar('Item History'), findsOneWidget, reason: 'it has no Item Detail');
      await seek(tester, find.text('−2'));
      expect(find.textContaining('Serial X-9, X-10'), findsOneWidget, reason: 'typed by the company itself');
      await back(tester);
      await back(tester);

      await page(tester, 'Sale-wise Profit');
      await seek(tester, find.textContaining('2 pieces'));
      expect(find.textContaining('X-9, X-10'), findsOneWidget);
      await back(tester);
      expect(made.asked.where((one) => '${one.url}'.contains('serial')), isEmpty);
    });

    testWidgets('its statement takes off what the sold goods cost', (tester) async {
      await open(tester, byQuantity());
      await page(tester, 'Income Statement');
      expect(find.text('Net Profit'), findsOneWidget);
      await seek(tester, find.text('Cost of Goods Sold'));
      expect(find.textContaining('sold or not', skipOffstage: false), findsNothing);
    });

    testWidgets('the menu has no page about serials', (tester) async {
      await open(tester, byQuantity());
      await tab(tester, 'Reports');
      await seek(tester, find.text('Items Last Sale'));
      expect(find.textContaining('Serial', skipOffstage: false), findsNothing);
      expect(find.text('Item Detail', skipOffstage: false), findsNothing);
    });
  });

  group('who may see less', () {
    testWidgets('a line leads nowhere its reader may not go', (tester) async {
      final (made, _) = await open(
        tester,
        figures(
          person: bookkeeper(
            hidden: {
              Place.sale,
              Place.serial,
              Place.serialFlag,
              Place.serialPurchase,
              Place.serialSale,
              Place.history,
              Place.detail,
              Place.ledger,
              Place.ledger2,
            },
          ),
        ),
      );
      Future<void> stays(String report, String line) async {
        await page(tester, report);
        await seek(tester, find.text(line));
        final before = made.asked.length;
        await tap(tester, line);
        expect(bar(report), findsOneWidget, reason: report);
        expect(made.asked.length, before, reason: report);
        await back(tester);
      }

      await stays('Stock Report', 'PHONE X');
      await stays('Sale-wise Profit', 'PHONE X');
      await stays('Sales by Customer', 'FALCON MOBILES');
      await stays('Product Profitability', 'CASE');
      await stays('Invoice Register', 'AL NOOR MOBILE');
    });

    testWidgets('files that the company has switched off are not offered', (tester) async {
      await open(tester, figures(person: bookkeeper(features: {'pdf_export.reports': false, 'excel_export': false})));
      for (final name in ['Stock Report', 'Sales Summary', 'Company Position']) {
        await page(tester, name);
        expect(find.byTooltip('Share'), findsNothing, reason: name);
        await back(tester);
      }
    });

    testWidgets('a refusal and a lost line are said, and asked again', (tester) async {
      final (made, _) = await open(
        tester,
        figures(
          also: {
            for (final name in ['summary', 'trend']) sales(name): 403,
            report('stock-summary'): 502,
          },
        ),
      );
      for (final name in ['Sales Summary', 'Sales Trend', 'Stock Report']) {
        await page(tester, name);
        expect(find.byType(Retry), findsOneWidget, reason: name);
        await back(tester);
      }
      made.answers.addAll(figures());
      await page(tester, 'Stock Report');
      expect(find.byType(Retry), findsNothing);
      expect(jsonEncode(made.asked.last.url.path), isNotEmpty);
    });
  });

  testWidgets('an item\'s page leads to its stock and its history', (tester) async {
    final (made, _) = await open(tester, figures());
    await page(tester, Place.of(Doc.item.key)!.label.english, within: 'All');
    await tap(tester, 'PHONE X');
    await seek(tester, find.text('Item Detail'));
    await tap(tester, 'Item Detail');
    expect(sent(made, report('item-detail')), {'item_name': 'PHONE X'});
    await back(tester);
    await tap(tester, 'Item History');
    expect(sent(made, report('item-history'))['item_name'], 'PHONE X');
  });
}
