/// Purchases, returns and opening stock as a finger meets them.
library;

import 'dart:convert';

import 'package:financee_go/api.dart' show Json;
import 'package:financee_go/language.dart' show ltr;
import 'package:financee_go/unsaved.dart' show Doc;
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:material_ui/material_ui.dart';

import 'fakes.dart';
import 'open.dart';
import 'sale_shop.dart';
import 'stock_shop.dart';

const bought = 'Purchase saved successfully.', back = 'Return saved successfully!';

/// Two phones at 450.50 from Prime Wholesale, ready to be saved.
Future<void> buy(WidgetTester tester) async {
  await fresh(tester, Doc.purchase);
  await pickIn(tester, 'Vendor / Party', 'PRIME WHOLESALE');
  await pickIn(tester, 'Item Name', 'PHONE X');
  await type(tester, 'Unit Price', '450.50');
  await addSerials(tester, 'P1\nP2');
}

Future<void> chooseIn(WidgetTester tester, String label, String value) async {
  final at = find.ancestor(
    of: find.text(label),
    matching: find.byWidgetPredicate((one) => one is DropdownButtonFormField),
  );
  await tester.ensureVisible(at);
  await tester.pump();
  await tester.tap(at);
  await tester.pumpAndSettle();
  await tester.tap(find.text(value).last);
  await tester.pumpAndSettle();
}

/// A return of these serials, up to its last button.
Future<void> giveBack(WidgetTester tester, Doc doc, String text, {bool cash = false}) async {
  await fresh(tester, doc);
  if (cash) {
    await tap(tester, 'For cash');
  } else {
    final sale = doc == Doc.saleReturn;
    await pickIn(tester, sale ? 'Customer / Party' : 'Vendor / Party', sale ? 'AL NOOR MOBILE' : 'PRIME WHOLESALE');
  }
  await serials(tester, text);
}

void main() {
  setUpAll(realLetters);

  group('a purchase', () {
    testWidgets('from its vendor to its shared PDF', (tester) async {
      final (site, phone) = await open(tester, stockShop());
      site.ticket = 'ticket-7';
      await buy(tester);
      expect(find.text('Rs 901'), findsOneWidget);
      expect(find.text('P1, P2'.split(', ').map(ltr).join(', ')), findsOneWidget);
      await tap(tester, 'Save Purchase');
      expect((find.text(bought).evaluate().length, find.text('Purchase Invoice #7').evaluate().length), (1, 1));
      expect(site.askedFor(Doc.purchase.save).single.headers[key], hasLength(36));
      expect(((saves(site, Doc.purchase).single['items'] as List).single as Json)['unit_price'], '450.50');
      expect(phone.kept, null);
      expect(phone.documents.single['filename'], 'Purchase_Invoice_7.pdf');
      expect(find.textContaining('Scratched'), findsOneWidget);
      expect(find.textContaining('All Ok'), findsNothing);
      await tap(tester, 'Share PDF');
      expect(sent(site, '/activity/record/'), {'format': 'pdf', 'token': 'ticket-7'});
    });

    testWidgets('a comment on a serial, and one that was here before', (tester) async {
      final (site, _) = await open(tester, stockShop());
      await buy(tester);
      await tap(tester, '2 serials');
      await serials(tester, 'OLD5');
      expect(find.text('Prev. System'), findsOneWidget);
      await tester.tap(find.byTooltip('Serial comment').first);
      await tester.pumpAndSettle();
      await type(tester, 'Serial comment', 'Box open');
      await tester.tap(find.widgetWithText(FilledButton, 'Done').last);
      await tester.pumpAndSettle();
      expect(find.textContaining('Box open'), findsOneWidget);
      await press(tester, 'Remove P1');
      await tap(tester, 'Done');
      await tap(tester, 'Save Purchase');
      expect(((saves(site, Doc.purchase).single['items'] as List).single as Json)['serials'], [
        {'serial': 'P2', 'comment': 'All Ok'},
        {'serial': 'OLD5', 'comment': 'Box open'},
      ]);
    });

    testWidgets('one typed and not added belongs to the line all the same', (tester) async {
      final (site, _) = await open(tester, stockShop());
      await buy(tester);
      await tap(tester, '2 serials');
      await type(tester, 'Type a serial, or paste a list', 'P3');
      await tap(tester, 'Done');
      expect(find.text('3 serials'), findsOneWidget);
      expect(asked(site, purchased), 2);
    });

    testWidgets('one that is in stock holds the save back once', (tester) async {
      final (site, _) = await open(tester, stockShop());
      await buy(tester);
      await tap(tester, '2 serials');
      await serials(tester, 'IN3');
      expect(find.textContaining("The Serial 'IN3' already exists in stock!"), findsWidgets);
      await tap(tester, 'Done');
      await tap(tester, 'Save Purchase');
      expect(find.textContaining('some serials were left out'), findsOneWidget);
      expect(saves(site, Doc.purchase), isEmpty);
      await tap(tester, 'Save Purchase');
      expect(saves(site, Doc.purchase), hasLength(1));
    });

    testWidgets('what is missing is said, and nothing is sent', (tester) async {
      final (site, _) = await open(tester, stockShop());
      await fresh(tester, Doc.purchase);
      await tap(tester, 'Save Purchase');
      expect(find.text('Please enter a vendor / party name. and 1 more'), findsOneWidget);
      await tap(tester, 'Cash Purchase');
      await pickIn(tester, 'Item Name', 'PHONE X');
      await tap(tester, 'Save Purchase');
      expect(find.text('Add the serials of PHONE X.'), findsWidgets);
      expect(saves(site, Doc.purchase), isEmpty);
    });

    testWidgets('its shipping is agreed to before it is saved', (tester) async {
      final (site, _) = await open(
        tester,
        stockShop(
          given: buying(shipping: shippingBy(), location: shops),
        ),
      );
      site.answers[freight] = {
        'ok': true,
        'saved': {
          'rates': {'P1': 12.5, 'P2': 12.5},
          'total': 25.0,
          'paid_from': {'kind': 'party', 'party': 'HBL BANK'},
          'shipping_party': 'TRANSPORT',
          'voucher': {'kind': 'contra', 'reference_no': 'CON-3'},
        },
      };
      site.answers[placeOf('purchase', 7)] = {
        'ok': true,
        'bill': {'bill_id': 7, 'location_id': 2, 'location': 'Second Shop', 'locked_by': null},
      };
      await buy(tester);
      expect(find.text('Paid from'), findsNothing, reason: 'there is no shipping yet');
      await type(tester, 'Shipping per piece', '12.5');
      await chooseIn(tester, 'Paid from', 'HBL BANK');
      await chooseIn(tester, 'Location', 'Second Shop');
      await tap(tester, 'Save Purchase');
      expect(find.text('Confirm shipping'), findsOneWidget);
      await tap(tester, 'Cancel');
      expect(saves(site, Doc.purchase), isEmpty);
      await tap(tester, 'Save Purchase');
      await tap(tester, 'Yes, save');
      final body = saves(site, Doc.purchase).single;
      expect(
        (body['location_id'], jsonEncode(body['shipping'])),
        (2, '{"paid_from":{"kind":"party","party":"HBL BANK"}}'),
      );

      expect(
        find.text('Shipping 25 was taken from HBL BANK. Shipping is not part of the invoice amount.'),
        findsOneWidget,
      );
      expect(find.text('Posted as CON-3'), findsOneWidget);
      expect(find.text('Second Shop'), findsOneWidget);
      await tap(tester, 'Delete');
      expect(find.textContaining('Its shipping voucher CON-3 will be deleted with it.'), findsOneWidget);
      await tap(tester, 'Cancel');
      await tap(tester, 'Edit');
      await type(tester, 'Unit Price', '451');
      await tap(tester, 'Update Purchase');
      expect(find.text('Confirm shipping'), findsNothing, reason: 'the shipping stays as it is');
      expect(saves(site, Doc.purchase).last['purchase_id'], 7);
      expect(site.askedFor(Doc.purchase.save).last.headers[version], 'v1');
    });

    testWidgets('without what stands beside it, it is neither shared nor changed', (tester) async {
      final (site, phone) = await open(tester, stockShop(given: buying(shipping: shippingBy())));
      site.answers[freight] = 500;
      await openOne(tester, Doc.purchase);
      expect(find.text('PRIME WHOLESALE'), findsOneWidget);
      expect(find.textContaining('Scratched'), findsOneWidget);
      for (final button in ['Share PDF', 'Edit', 'Delete']) {
        expect(find.text(button), findsNothing);
      }
      site.answers[freight] = {'ok': true, 'saved': null};
      await tap(tester, 'Try again');
      expect((find.text('Edit').evaluate().length, phone.documents.length), (1, 1));
    });

    testWidgets('by quantity: the item, how many, the price, and what is in stock', (tester) async {
      final (site, phone) = await open(
        tester,
        stockShop(
          person: keeper(stock: 'quantity'),
          given: buying(items: byQuantity),
          purchase: bill(items: [came(item: 'CHARGER', qty: 12, price: 300)]),
        ),
      );
      await fresh(tester, Doc.purchase);
      expect(find.text('Scan with the camera'), findsNothing);
      await tap(tester, 'Cash Purchase');
      await pickIn(tester, 'Item Name', 'CHARGER');
      expect(find.text('5 in stock'), findsOneWidget);
      await type(tester, 'Quantity', '12');
      await type(tester, 'Unit Price', '300');
      await tap(tester, 'Add another item');
      await pickIn(tester, 'Item Name', 'CABLE');
      await tap(tester, 'Save Purchase');
      expect(find.text('Enter a whole quantity from 1 to 10,000 for CABLE. and 1 more'), findsOneWidget);
      await press(tester, 'Remove CABLE');
      await tester.pump(const Duration(seconds: 5)); // the message lies over the button
      await tester.pumpAndSettle();
      await tap(tester, 'Save Purchase');
      expect(saves(site, Doc.purchase).single['items'], [
        {'item_name': 'CHARGER', 'qty': 12, 'unit_price': '300.00'},
      ]);
      expect(find.text('12 × 300'), findsOneWidget);
      expect(phone.documents, hasLength(1));
    });

    testWidgets('a company that keeps both: the item says how it comes in', (tester) async {
      await open(
        tester,
        stockShop(
          person: keeper(stock: 'mixed'),
          given: buying(
            items: const [
              {'item_name': 'CHARGER', 'in_stock': 5},
            ],
          ),
        ),
      );
      await fresh(tester, Doc.purchase);
      await pickIn(tester, 'Item Name', 'CHARGER');
      expect((find.text('Add serials').evaluate().length, box('Quantity').evaluate().length), (0, 1));
      await press(tester, 'Remove CHARGER');
      await pickIn(tester, 'Item Name', 'PHONE X');
      expect((find.text('Add serials').evaluate().length, box('Quantity').evaluate().length), (1, 0));
    });

    testWidgets('an answer that did not come: it is not sent twice', (tester) async {
      final (site, phone) = await open(tester, stockShop());
      await buy(tester);
      site.answers[Doc.purchase.save] = (http.Request _) {
        site.offline = true;
        throw http.ClientException('lost');
      };
      site.answers[settle] = settled(bill());
      await tester.tap(find.text('Save Purchase'));
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 100));
      expect(find.textContaining('This may be saved already'), findsOneWidget);
      expect(find.text('Save Purchase'), findsNothing);
      site.offline = false;
      await tester.pump(const Duration(seconds: 5));
      await tester.pumpAndSettle();
      expect(sent(site, settle)['kind'], 'purchase');
      expect(find.text(bought), findsOneWidget);
      expect((saves(site, Doc.purchase).length, phone.kept), (1, null));
    });

    testWidgets('is there again when the phone closed the app in the middle', (tester) async {
      final (_, phone) = await open(tester, stockShop());
      await buy(tester);
      final left = phone.kept;
      await tester.pumpWidget(const SizedBox());
      final (site, _) = await open(tester, stockShop(), phone: FakePhone()..kept = left);
      await tap(tester, 'PRIME WHOLESALE · 2 pieces');
      await tap(tester, 'Save Purchase');
      expect(saves(site, Doc.purchase).single['party_name'], 'PRIME WHOLESALE');
    });

    testWidgets('refused, with the reason of the server, and everything stays', (tester) async {
      final (site, _) = await open(tester, stockShop());
      await buy(tester);
      site.answers[Doc.purchase.save] = {'success': false, 'message': 'P1 was sold on invoice 41.'};
      await tap(tester, 'Save Purchase');
      expect(find.text('P1 was sold on invoice 41.'), findsOneWidget);
      expect(find.text('Rs 901'), findsOneWidget);
    });
  });

  group('a return', () {
    testWidgets('from a customer, to its page', (tester) async {
      final (site, phone) = await open(tester, stockShop());
      await giveBack(tester, Doc.saleReturn, 'A1\nA2');
      expect(find.text('PHONE X'), findsOneWidget);
      expect(find.text('Rs 2,901'), findsOneWidget);
      await tap(tester, 'Save Return');
      expect(find.text(back), findsOneWidget);
      expect(find.text('Sale Return #9'), findsOneWidget);
      expect(saves(site, Doc.saleReturn).single['serials'], ['A1', 'A2']);
      expect(site.askedFor(Doc.saleReturn.save).single.headers[key], hasLength(36));
      expect(phone.documents.single['filename'], 'SaleReturn_9.pdf');
      expect(asked(site, released('sale')), 0, reason: 'this company allocates nothing');
    });

    testWidgets('to a vendor, that sets a payment free: its user says so first', (tester) async {
      final (site, _) = await open(tester, stockShop(releases: true));
      site.answers[released('purchase')] = {
        'releases': [
          {'voucher_kind': 'payment', 'voucher': 12, 'amount': 500, 'document': 7},
        ],
      };
      await giveBack(tester, Doc.purchaseReturn, 'A1');
      await tap(tester, 'Save Return');
      expect(find.textContaining('Payment #12'), findsOneWidget);
      await tap(tester, 'Cancel');
      expect(saves(site, Doc.purchaseReturn), isEmpty);
      await tap(tester, 'Save Return');
      await tap(tester, 'Continue with return');
      expect(saves(site, Doc.purchaseReturn), hasLength(1));
      expect(find.text('Purchase Return #9'), findsOneWidget);
    });

    testWidgets('that cannot be asked about is not sent', (tester) async {
      final (site, _) = await open(tester, stockShop(releases: true));
      await giveBack(tester, Doc.purchaseReturn, 'A1');
      site.answers[released('purchase')] = {'ok': false, 'error': 'A1 is in no bill of this vendor.'};
      await tap(tester, 'Save Return');
      expect(find.text('A1 is in no bill of this vendor.'), findsOneWidget);
      expect(saves(site, Doc.purchaseReturn), isEmpty);
    });

    testWidgets('a cash customer is paid back through the bank before it is saved', (tester) async {
      final (site, _) = await open(tester, stockShop());
      site.answers[Doc.saleReturn.save] = returning(
        Doc.saleReturn,
        refund: {
          'success': true,
          'refund': {
            'sale_id': 41,
            'total': '1450.50',
            'cash': '450.50',
            'bank': '1000.00',
            'payments': [
              {'method': 'bank', 'bank_name': 'HBL BANK', 'remaining': '1000.00'},
            ],
          },
        },
        saves: savedAs(
          Doc.saleReturn,
          returned(
            Doc.saleReturn,
            party: 'Cash Sale',
            refunds: [
              {'method': 'bank', 'bank_name': 'HBL BANK', 'reference': 'R-1', 'amount': 1000},
            ],
          ),
        ),
      );
      await giveBack(tester, Doc.saleReturn, 'A1', cash: true);
      await tap(tester, 'Save Return');
      final confirm = find.descendant(of: find.byType(AlertDialog), matching: find.text('Save Return'));
      expect(find.text('Invoice #41 · Refund total 1,450.50 · HBL BANK'), findsOneWidget);
      await tester.tap(confirm);
      await tester.pumpAndSettle();
      expect(find.text('Refund breakdown'), findsOneWidget, reason: 'nobody has said that the bank did it');
      await type(tester, 'Bank reference (optional)', 'R-1');
      await tap(tester, 'Bank refund sent');
      await tester.tap(confirm);
      await tester.pumpAndSettle();
      expect(saves(site, Doc.saleReturn).single['walk_in_refund'], {
        'sale_id': 41,
        'cash': '450.50',
        'bank': '1000.00',
        'bank_sent': true,
        'reference': 'R-1',
      });
      expect(find.text('Cash Sale Return'), findsOneWidget);
      expect((find.text('HBL BANK').evaluate().length, find.text('Delete').evaluate().length), (1, 0));
      await tap(tester, 'Edit');
      expect(find.text('Scan with the camera'), findsNothing);
      await type(tester, 'Description (optional)', 'torn box');
      await tap(tester, 'Save Note');
      expect(saves(site, Doc.saleReturn).last, {
        'action': 'save_payment_note',
        'return_id': 9,
        'description': 'torn box',
      });
    });

    testWidgets('by quantity: which invoice, how many, and no more than can come back', (tester) async {
      final (site, _) = await open(
        tester,
        stockShop(
          person: keeper(stock: 'quantity'),
          sold: returned(
            Doc.saleReturn,
            serials: const {},
            lines: [
              {'invoice_id': 41, 'item_name': 'CHARGER', 'qty': 2, 'unit_price': 300, 'amount': 600},
            ],
          ),
        ),
      );
      await fresh(tester, Doc.saleReturn);
      expect(find.textContaining('Choose the customer first'), findsOneWidget);
      await pickIn(tester, 'Customer / Party', 'AL NOOR MOBILE');
      await type(tester, 'Invoice and item', 'char');
      expect(find.text('20 December 2026 · 300 · 5 can be returned'), findsOneWidget);
      await tap(tester, 'Invoice #41 · CHARGER');
      expect(find.bySemanticsLabel('Quantity'), findsOneWidget, reason: 'a box of its own, not one with its card');
      await type(tester, 'Quantity', '6');
      expect(find.text('Only 5 can be returned'), findsOneWidget);
      await type(tester, 'Quantity', '2');
      expect(find.text('5 can be returned'), findsOneWidget);
      await tap(tester, 'Save Return');
      expect(saves(site, Doc.saleReturn).single['lines'], [
        {'invoice_id': 41, 'item_name': 'CHARGER', 'qty': 2},
      ]);
      await tap(tester, 'Invoice #41 · CHARGER');
      expect(find.text('Sale Invoice #41'), findsOneWidget, reason: 'the invoice it came from');
    });

    testWidgets('opened to be changed and left as it was, nothing is unfinished', (tester) async {
      for (final stock in ['serial', 'quantity', 'mixed']) {
        final (_, phone) = await open(tester, stockShop(person: keeper(stock: stock)));
        await openOne(tester, Doc.saleReturn);
        await tap(tester, 'Edit');
        await tester.tap(find.byType(BackButton));
        await tester.pumpAndSettle();
        expect(phone.kept, null, reason: stock);
        await tester.pumpWidget(const SizedBox());
      }
    });

    testWidgets('by quantity, when nothing is left to give back', (tester) async {
      final (site, _) = await open(tester, stockShop(person: keeper(stock: 'quantity')));
      site.answers[Doc.purchaseReturn.save] = returning(
        Doc.purchaseReturn,
        choices: returnable(Doc.purchaseReturn, const []),
      );
      await fresh(tester, Doc.purchaseReturn);
      await pickIn(tester, 'Vendor / Party', 'PRIME WHOLESALE');
      expect(find.text('Nothing in stock to return to this vendor.'), findsOneWidget);
    });

    testWidgets('a company that keeps both has serials and lines in one', (tester) async {
      final (site, _) = await open(tester, stockShop(person: keeper(stock: 'mixed')));
      await giveBack(tester, Doc.purchaseReturn, 'A1');
      await tap(tester, 'Add an item by quantity');
      await type(tester, 'Bill and item', 'char');
      await tap(tester, 'Bill #41 · CHARGER');
      await type(tester, 'Quantity', '2');
      await tap(tester, 'Save Return');
      final body = saves(site, Doc.purchaseReturn).single;
      expect((jsonEncode(body['serials']), (body['lines'] as List).length), ('["A1"]', 1));
    });

    testWidgets('a saved one keeps its customer, and is deleted once its user is sure', (tester) async {
      final (site, _) = await open(tester, stockShop());
      await openOne(tester, Doc.saleReturn);
      await tap(tester, 'Edit');
      expect(find.text('The customer of a saved return cannot be changed.'), findsOneWidget);
      expect(find.text('On credit'), findsNothing);
      await tester.tap(find.byType(BackButton));
      await tester.pumpAndSettle();
      await tap(tester, 'Delete');
      expect(find.text('This sale return will be permanently deleted!'), findsOneWidget);
      await tap(tester, 'Yes, delete');
      expect(sent(site, Doc.saleReturn.save), {'action': 'delete', 'return_id': 9});
      expect(site.askedFor(Doc.saleReturn.save).last.headers[version], 'v1');
    });
  });

  group('opening stock', () {
    testWidgets('is loaded at its cost, and shown with what is left of it', (tester) async {
      final (site, _) = await open(tester, stockShop());
      await fresh(tester, Doc.openingStock);
      await pickIn(tester, 'Item Name', 'PHONE X');
      await addSerials(tester, 'P1\nP2');
      await type(tester, 'Unit Cost', '0');
      await tap(tester, 'Save Opening Stock');
      expect(find.text('Opening stock saved'), findsOneWidget);
      final body = saves(site, Doc.openingStock).single;
      expect((body['vendor_name'], ((body['items'] as List).single as Json)['unit_price']), (null, '0.00'));
      expect(find.textContaining('1 in stock, 1 sold'), findsOneWidget);
      expect(find.textContaining(' · sold'), findsOneWidget);
      expect(find.text('Edit'), findsNothing, reason: 'a load is deleted and entered again');
      expect(find.byTooltip('Previous'), findsNothing);
      expect(find.text('Share PDF'), findsNothing, reason: 'the website has none either');
    });

    testWidgets('its list comes whole, and is looked through by its days on the phone', (tester) async {
      final (site, _) = await open(tester, stockShop());
      await openAll(tester, Doc.openingStock);
      expect(find.textContaining('1 in stock, 1 sold'), findsOneWidget);
      expect(site.askedFor(Doc.openingStock.history).last.url.queryParameters, isEmpty);
      await openOneShown(tester);
      expect(site.askedFor(Doc.openingStock.open).last.url.queryParameters, {'id': '3'});
      await tap(tester, 'Delete');
      expect(find.textContaining('Blocked if any unit was already sold.'), findsOneWidget);
      site.answers['/opening-stock/api/delete/'] = {'status': 'error', 'message': 'P2 was sold.'};
      await tap(tester, 'Yes, delete');
      expect(sent(site, '/opening-stock/api/delete/'), {'id': 3});
      expect(find.text('P2 was sold.'), findsOneWidget);
    });

    testWidgets('its place can be put right', (tester) async {
      final (site, _) = await open(tester, stockShop(given: buying(location: shops)));
      site.answers[placeOf('opening', 3)] = {
        'ok': true,
        'bill': {'bill_id': 3, 'location_id': 1, 'location': 'Main Shop', 'locked_by': null},
      };
      const put = '/stock-locations/opening-stock/3/location/';
      site.answers[put] = {'ok': false, 'message': 'This place is closed.'};
      await openOne(tester, Doc.openingStock);
      expect(find.text('Save'), findsNothing);
      await chooseIn(tester, 'Location', 'Second Shop');
      await tap(tester, 'Save');
      expect(find.text('This place is closed.'), findsOneWidget);
      site.answers[put] = {
        'ok': true,
        'bill': {'bill_id': 3, 'location_id': 2, 'location': 'Second Shop', 'locked_by': null},
      };
      site.answers[placeOf('opening', 3)] = site.answers[put];
      site.answers[Doc.openingStock.open] = Told(load(), version: 'v2');
      await tap(tester, 'Save');
      expect(sent(site, put), {'location_id': 2});
      expect((find.text('The location was saved.').evaluate().length, find.text('Save').evaluate().length), (1, 0));
      expect(find.text('Second Shop'), findsOneWidget);
      // The place is a part of the load: it is the changed one that is deleted.
      await tap(tester, 'Delete');
      await tap(tester, 'Yes, delete');
      expect(site.askedFor(Doc.openingStock.remove).last.headers['x-financee-go-version'], 'v2');
    });

    testWidgets('the opening balance is moved to the capital once, however often it is pressed', (tester) async {
      final (site, _) = await open(tester, stockShop());
      await openAll(tester, Doc.openingStock);
      expect(find.text('901'), findsWidgets);
      site.answers[move] = (http.Request _) {
        site.offline = true;
        throw http.ClientException('lost');
      };
      await tap(tester, 'Reclassify to Capital');
      await tap(tester, 'Reclassify');
      expect(find.textContaining('It may be done already'), findsOneWidget);
      expect(find.text('Reclassify to Capital'), findsNothing);
      final under = site.askedFor(move).single.headers[key];
      site
        ..offline = false
        ..answers[equity] = {'needs_reclass': false, 'obe_equity_amount': 0}
        ..answers[settle] = {
          'status': 'success',
          'saved': true,
          'entry': {'id': 0, 'document': null, 'version': null},
        };
      await tap(tester, 'Ask now');
      expect(sent(site, settle), {'kind': 'opening_balance', 'key': under});
      expect((asked(site, move), find.text('Reclassified').evaluate().length), (1, 1));
      expect(find.text("Cleared to Owner's Capital."), findsOneWidget);
    });

    testWidgets('and only by who has the right to', (tester) async {
      await open(tester, stockShop(person: keeper(without: {'reclassify_opening_balance', 'delete_opening_stock'})));
      await openAll(tester, Doc.openingStock);
      expect(find.text('Reclassify to Capital'), findsNothing);
      await openOneShown(tester);
      expect(find.text('Delete'), findsNothing);
    });
  });

  testWidgets('the pages hold with the largest text a phone offers', (tester) async {
    tester.platformDispatcher.textScaleFactorTestValue = 2;
    addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
    final (site, _) = await open(
      tester,
      stockShop(
        given: buying(shipping: shippingBy(), location: shops),
        releases: true,
      ),
    );
    site.answers[freight] = {'ok': true, 'saved': null};
    site.answers[placeOf('purchase', 7)] = {'ok': true, 'bill': null};
    await buy(tester);
    await type(tester, 'Shipping per piece', '1.5');
    await tap(tester, 'Save Purchase');
    await tap(tester, 'Yes, save');
    expect(find.text(bought), findsOneWidget);
    await tester.tap(find.byType(BackButton));
    await tester.pumpAndSettle();
    await giveBack(tester, Doc.saleReturn, 'A1');
    expect(find.text('Rs 1,450.50'), findsOneWidget);
  });
}

Future<void> openOneShown(WidgetTester tester) async {
  await tester.tap(find.textContaining('#3'));
  await tester.pumpAndSettle();
}
