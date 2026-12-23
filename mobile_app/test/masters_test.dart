// Parties and items: their lists, their pages, and saving them.
import 'package:financee_go/masters.dart';
import 'package:financee_go/screens/parts.dart';
import 'package:financee_go/screens/places.dart';
import 'package:financee_go/unsaved.dart';
import 'package:flutter_test/flutter_test.dart' hide Retry;
import 'package:http/http.dart' as http;
import 'package:material_ui/material_ui.dart';

import 'book_shop.dart';
import 'open.dart';
import 'sale_shop.dart' show asked, box, key, press, type, version;

List<String> names(WidgetTester tester) => [
  for (final one in tester.widgetList<Marked>(find.byType(Marked, skipOffstage: false))) one.name,
];

Map<String, String> form(http.Request request) => Uri.splitQueryString(request.body);

Future<void> openList(WidgetTester tester, String name) async {
  await tab(tester, 'All');
  await seek(tester, find.text(name));
  await tap(tester, name);
}

void main() {
  setUpAll(realLetters);

  test('a name is looked up as it is written, also with the signs of a pattern in it', () {
    expect(exactly(r'50% OFF_A\B'), r'50\% OFF\_A\\B');
  });

  test('what is typed for a party is what the website is sent', () {
    final entry = MasterEntry(Doc.party);
    expect((entry.empty, entry.needs.single.spot, entry.problem), (true, Field.name, null));
    entry
      ..[Field.name] = ' NEW SHOP '
      ..[Field.opening] = '1,500.5'
      ..[Field.side] = 'Credit';
    expect((entry.empty, entry.needs.length, entry.path), (false, 0, partyAdd));
    expect(entry.data, {
      'party_name': 'NEW SHOP',
      'party_type': 'Both',
      'secondary_account_type': '',
      'contact_info': '',
      'address': '',
      'opening_balance': '1500.50',
      'balance_type': 'Credit',
    });
    entry[Field.opening] = '1.005';
    expect(entry.needs.single.spot, Field.opening);
  });

  test('a changed one keeps what it was opened with, also over a restart', () {
    final entry = MasterEntry.edit(Doc.party, (document: party(), version: 'v1', ticket: null));
    entry[Field.contact] = '0301';
    final kept = MasterEntry.kept(Doc.party, entry.toJson());
    for (final one in [entry, kept]) {
      expect((one.number, one.was, one.version, one.path), (5, 'AL NOOR MOBILE', 'v1', partyOpen));
      expect(one.data, {
        'party_name': 'AL NOOR MOBILE',
        'party_type': 'Both',
        'secondary_account_type': 'customer',
        'contact_info': '0301',
        'address': 'Hall Road\nLahore',
        'opening_balance': '1500.00',
        'balance_type': 'Debit',
        'party_id': 5,
      });
    }
  });

  test('how the stock of an item is kept is sent only when it was said', () {
    final entry = MasterEntry(Doc.item)..[Field.item] = 'GLASS';
    expect(entry.data.containsKey('stock_kept'), false);
    entry[Field.kept] = 'quantity';
    expect((entry.data['stock_kept'], entry.data['sale_price']), ('quantity', '0.00'));
    expect(MasterEntry.kept(Doc.item, entry.toJson()).data, entry.data);
  });

  testWidgets('the parties are searched as each letter is typed, and by their kind', (tester) async {
    final (made, _) = await open(tester, books());
    await openList(tester, 'Customers & Suppliers');
    expect(names(tester), ['AL NOOR MOBILE', 'FALCON MOBILES', 'HBL BANK', 'RENT']);
    await tap(tester, 'Vendor 1');
    expect(names(tester), ['FALCON MOBILES']);
    await tap(tester, 'All 4');
    await tester.enterText(find.byType(TextField), '0300');
    await tester.pump();
    expect(names(tester), ['AL NOOR MOBILE'], reason: 'by its phone');
    await tester.enterText(find.byType(TextField), 'zzz');
    await tester.pump();
    expect(find.text('No entries match this query.'), findsOneWidget);
    expect(asked(made, partyList), 1, reason: 'nothing is asked for a letter');
  });

  testWidgets('a party has its page, with what can be done for it', (tester) async {
    final (made, _) = await open(tester, books());
    await openList(tester, 'Customers & Suppliers');
    await tap(tester, 'AL NOOR MOBILE');
    expect(made.askedFor(partyOpen).last.url.queryParameters, {'search_name': 'AL NOOR MOBILE'});
    expect(find.text('Both · Customer'), findsOneWidget);
    expect(find.text('Hall Road\nLahore'), findsOneWidget);
    expect(find.text('Rs 1,500 Debit'), findsOneWidget);
    for (final act in ['Ledger', 'New Receipt', 'New Payment', 'New Sale', 'New Purchase', 'New Draft']) {
      expect(find.text(act), findsOneWidget, reason: act);
    }
    await tap(tester, 'Ledger');
    expect(find.widgetWithText(AppBar, 'Detailed Ledger'), findsOneWidget);
    expect(made.askedFor(report('detailed-ledger2')).length, 1);
  });

  testWidgets('who may only look has no button for more', (tester) async {
    await open(
      tester,
      books(
        person: bookkeeper(
          without: {
            'create_party',
            'update_party',
            'create_sale',
            'create_receipt',
            'create_payment',
            'create_purchase',
            'create_draft_invoice',
          },
          hidden: {
            ...Place.values.where((place) => const ['ledger', 'ledger2'].contains(place.key)),
          },
        ),
      ),
    );
    await openList(tester, 'Customers & Suppliers');
    expect(find.text('Add Party'), findsNothing);
    await tap(tester, 'AL NOOR MOBILE');
    for (final act in ['Edit', 'What do you want to do?', 'Ledger', 'New Sale']) {
      expect(find.text(act), findsNothing, reason: act);
    }
  });

  testWidgets('a new party is saved once, and stands on its page', (tester) async {
    final (made, _) = await open(tester, books());
    await openList(tester, 'Customers & Suppliers');
    await tap(tester, 'Add Party');
    await tap(tester, 'Save Party');
    expect(find.text("Enter the party's name."), findsWidgets);
    expect(asked(made, partyAdd), 0);

    await type(tester, 'Party Name', 'new shop');
    expect(find.text('Debit: they owe you this amount.'), findsOneWidget);
    await tap(tester, 'Credit');
    expect(find.text('Credit: you owe them this amount.'), findsOneWidget);
    await type(tester, 'Opening Balance (optional)', '250');
    await tap(tester, 'Save Party');
    final request = made.askedFor(partyAdd).single;
    expect(request.headers[key], isNotEmpty);
    expect(form(request)['party_name']!.toUpperCase(), 'NEW SHOP');
    expect((form(request)['opening_balance'], form(request)['balance_type']), ('250.00', 'Credit'));
    expect(find.text('Party saved'), findsOneWidget);
    expect(find.widgetWithText(AppBar, 'NEW SHOP'), findsOneWidget);
    expect(asked(made, partyList), greaterThan(1), reason: 'the list is asked for again');
  });

  testWidgets('a name that is taken is said on the page, and nothing typed is lost', (tester) async {
    final (made, _) = await open(
      tester,
      books(
        also: {
          partyAdd: {'status': 'error', 'message': 'A party with this name already exists.'},
        },
      ),
    );
    await openList(tester, 'Customers & Suppliers');
    await tap(tester, 'Add Party');
    await type(tester, 'Party Name', 'RENT');
    await tap(tester, 'Save Party');
    expect(find.text('A party with this name already exists.'), findsOneWidget);
    expect(tester.widget<TextField>(box('Party Name')).controller!.text, 'RENT');
    await type(tester, 'Party Name', 'RENT 2');
    await tap(tester, 'Save Party');
    final [first, second] = made.askedFor(partyAdd).toList();
    expect(first.headers[key] == second.headers[key], false, reason: 'another entry than the refused one');
  });

  testWidgets('a changed party goes with the version it was opened at', (tester) async {
    final (made, _) = await open(tester, books());
    await openList(tester, 'Customers & Suppliers');
    await tap(tester, 'AL NOOR MOBILE');
    await tap(tester, 'Edit');
    await type(tester, 'Party Name', 'AL NOOR');
    await tap(tester, 'Update Party');
    final request = made.askedFor(partyOpen).lastWhere((one) => one.method == 'POST');
    expect(request.headers[version], 'v1');
    expect((form(request)['party_id'], form(request)['party_name']), ('5', 'AL NOOR'));
    expect(find.text('Party updated'), findsOneWidget);
    expect(find.widgetWithText(AppBar, 'AL NOOR'), findsOneWidget);
  });

  testWidgets('an item has its page and its price, and a new one is saved', (tester) async {
    final (made, _) = await open(tester, books());
    await openList(tester, 'Items');
    expect(find.text('45,000.50'), findsOneWidget);
    await tap(tester, 'PHONE X');
    expect(find.text('Rs 45,000.50'), findsOneWidget);
    expect(find.text('Stock kept'), findsNothing);
    expect(asked(made, keptAt), 0);
    await back(tester);
    await tap(tester, 'Add Item');
    await type(tester, 'Item Name', 'GLASS');
    await type(tester, 'Sale price (optional)', '99.99');
    await tap(tester, 'Add Item', last: true);
    expect(form(made.askedFor(itemAdd).single)['sale_price'], '99.99');
    expect(find.widgetWithText(AppBar, 'GLASS'), findsOneWidget);
  });

  testWidgets('a company with both ways of keeping stock chooses it on the item, until it is bought', (tester) async {
    final (made, _) = await open(
      tester,
      books(
        person: bookkeeper(stock: 'mixed'),
        also: {
          itemList: {
            'status': 'success',
            'items': [item(kept: 'quantity')],
          },
          keptAt: {'by_quantity': true, 'bought': true},
        },
      ),
    );
    await openList(tester, 'Items');
    expect(find.textContaining('By quantity'), findsOneWidget);
    await tap(tester, 'PHONE X');
    expect(find.text('By quantity'), findsOneWidget);
    await tap(tester, 'Edit');
    expect(find.text('This item has been bought, so this can no longer be changed.'), findsOneWidget);
    expect(find.text('By serial number'), findsNothing);
    await press(tester, 'Back');
    await back(tester);
    await tap(tester, 'Add Item');
    await type(tester, 'Item Name', 'GLASS');
    await tap(tester, 'By quantity');
    await tap(tester, 'Add Item', last: true);
    expect(form(made.askedFor(itemAdd).single)['stock_kept'], 'quantity');
  });
}
