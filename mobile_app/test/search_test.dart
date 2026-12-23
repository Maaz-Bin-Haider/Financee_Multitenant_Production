// Search: letter by letter in the lists held here, and the website's Spotlight
// where the company has it.
import 'dart:async';

import 'package:financee_go/screens/parts.dart';
import 'package:flutter_test/flutter_test.dart' hide Retry;
import 'package:http/http.dart' as http;
import 'package:material_ui/material_ui.dart';

import 'fakes.dart';
import 'figure_shop.dart' show carriedBy, screen, story;
import 'open.dart';
import 'sale_shop.dart' show document, sent;

const spotlight = '/spotlight/search/', ledger = '/accountsReports/serial-ledger/';

const parties = {
  'status': 'success',
  'count': 7,
  'parties': [
    {'party_id': 1, 'party_name': 'Ali & Sons', 'party_type': 'Customer', 'contact_info': '0300 1234567'},
    {'party_id': 2, 'party_name': 'City Wholesale', 'party_type': 'Vendor', 'address': 'Hall Road'},
    {'party_id': 3, 'party_name': 'Khalid Mobiles', 'party_type': 'Both'},
    {'party_id': 4, 'party_name': 'Mobile One', 'party_type': 'Customer'},
    {'party_id': 5, 'party_name': 'Mobile Two', 'party_type': 'Customer'},
    {'party_id': 6, 'party_name': 'Mobile Three', 'party_type': 'Customer'},
    {'party_id': 8, 'party_name': 'Mobile Four', 'party_type': 'Customer'},
  ],
};
const items = {
  'status': 'success',
  'count': 2,
  'items': [
    {
      'item_id': 1,
      'item_name': 'Phone A',
      'item_code': 'KX-9',
      'brand': 'Nova',
      'category': 'Phones',
      'sale_price': '45999.50',
    },
    {
      'item_id': 7,
      'item_name': 'Charger',
      'item_code': '',
      'brand': 'Mobile Parts',
      'category': '',
      'sale_price': '900',
    },
  ],
};

/// What the website finds for "12" in a company with Spotlight.
const twelve = {
  'scope': 'x',
  'groups': [
    {
      'key': 'pages',
      'title': 'Pages & reports',
      'results': [
        {'kind': 'page', 'id': 'sale', 'name': 'A page of the website'},
      ],
      'next': null,
    },
    {
      'key': 'party',
      'title': 'Parties',
      'results': [
        {'kind': 'party', 'id': '1', 'name': 'Ali & Sons', 'balance': '-1200.00'},
      ],
      'next': null,
    },
    {
      'key': 'item',
      'title': 'Items',
      'results': [
        {'kind': 'item', 'id': '1', 'name': 'Phone A', 'in_stock': 4},
      ],
      'next': null,
    },
    {
      'key': 'serial',
      'title': 'Serials',
      'results': [
        {
          'kind': 'serial',
          'id': '5',
          'name': 'SN12',
          'meta': 'Phone A · Nova',
          'state': 'Sold',
          'bought': {
            'vendor_name': 'City Wholesale',
            'purchase_price': '40000',
            'purchase_date': '2026-12-01',
            'purchase_invoice_id': 3,
          },
          'sold': {
            'customer_name': 'Ali & Sons',
            'sold_price': '45000',
            'sale_date': '2026-12-18',
            'sales_invoice_id': 12,
          },
          'href': '/accountsReports/serial-ledger/?serial=SN12',
        },
      ],
      'next': null,
    },
    {
      'key': 'sale',
      'title': 'Sale',
      'results': [
        {
          'kind': 'sale',
          'id': '12',
          'name': 'Sale #12',
          'party': 'Ali & Sons',
          'date': '2026-12-18',
          'amount': '45000.00',
          'reference': '',
          'href': '/sale/sales/?open=12',
        },
      ],
      'next': 8,
    },
  ],
};

Map<String, Object?> site({Set<String> off = const {}, Map<String, Object?> also = const {}}) => {
  ...website(all(off: off)),
  '/parties/parties-list/': parties,
  '/items/items-list/': items,
  spotlight: (http.Request request) => request.url.queryParameters['q'] == '12' ? twelve : {'groups': <Object?>[]},
  ...also,
};

Future<void> type(WidgetTester tester, String text) async {
  await tester.enterText(find.byType(TextField), text);
  await tester.pump();
}

/// What was found, in its order, by the names in the list.
List<String> found(WidgetTester tester) => [
  for (final one in tester.widgetList<Marked>(find.byType(Marked, skipOffstage: false))) one.name,
];

void main() {
  setUpAll(realLetters);

  testWidgets('a sale that was found opens in the app', (tester) async {
    final (made, _) = await open(tester, site(also: {'/sale/get-sale/': Told(document(id: 12), version: 'v1')}));
    await tab(tester, 'Search');
    await type(tester, '12');
    await tester.pumpAndSettle();
    await tap(tester, 'Sale #12');
    expect(find.text('Sale Invoice #12'), findsOneWidget);
    expect(made.askedFor('/sale/get-sale/').single.url.queryParameters, {'action': 'current', 'current_id': '12'});
  });

  testWidgets('a customer that was found is sold to, and received from', (tester) async {
    Future<void> look(Map<String, Object?> answers) async {
      await open(tester, {
        ...answers,
        '/mobile/api/screen/receipt/': {
          'status': 'success',
          'parties': ['Ali & Sons'],
          'allocates': false,
          'attaches': false,
        },
        '/receipts/party-balance/': {'found': true, 'balance': '5'},
        '/parties/update-party/': const Told({
          'status': 'found',
          'party': {'party_id': 1, 'party_name': 'Ali & Sons', 'party_type': 'Customer', 'opening_balance': 0},
        }, version: 'v1'),
      });
      await tab(tester, 'Search');
      await type(tester, 'ali');
      await tester.pumpAndSettle();
      await tester.tap(find.byType(ListTile).first);
      await tester.pumpAndSettle();
    }

    await look(
      site(
        also: {
          start: all(without: {'create_sale', 'create_receipt'}),
        },
      ),
    );
    expect(find.text('New Payment'), findsOneWidget);
    expect(find.textContaining(RegExp('^New (Sale|Receipt)')), findsNothing);
    await tester.pumpWidget(const SizedBox());
    await look(site());
    expect(find.text('New Purchase'), findsNothing); // a customer, who sells nothing
    expect(find.text('New Sale'), findsOneWidget);
    await tap(tester, 'New Receipt');
    expect(find.text('Save Receipt'), findsOneWidget);
    expect(find.byTooltip('Edit'), findsOneWidget); // its party is in it
  });

  testWidgets('names are found with the first letter, and without asking the website', (tester) async {
    final (made, _) = await open(tester, site(off: {'spotlight'}));
    await tab(tester, 'Search');
    expect(tester.widget<TextField>(find.byType(TextField)).focusNode!.hasFocus, true);
    made.asked.clear();
    await type(tester, 'a');
    expect(found(tester).first, 'Ali & Sons');
    await type(tester, 'kx-9');
    expect(found(tester), ['Phone A'], reason: 'by its code');
    await type(tester, 'sons ali');
    expect(found(tester), ['Ali & Sons'], reason: 'the words in any order');
    await type(tester, 'mobile');
    expect(found(tester).take(5), ['Mobile Four', 'Mobile One', 'Mobile Three', 'Mobile Two', 'Khalid Mobiles']);
    await tester.pumpAndSettle();
    expect(made.asked, isEmpty);
    await type(tester, 'qqq');
    await tester.pumpAndSettle();
    expect(find.text('No matches. Try a name, serial or document number.'), findsOneWidget);
  });

  testWidgets('pages are found by their name and their group, and open', (tester) async {
    await open(tester, site(off: {'spotlight'}));
    await tab(tester, 'Search');
    await type(tester, 'trial');
    expect(found(tester), ['Trial Balance']);
    await tester.tap(find.byType(ListTile).first);
    await tester.pumpAndSettle();
    expect(find.widgetWithText(AppBar, 'Trial Balance'), findsOneWidget);
  });

  testWidgets('serials and documents come from the website, beside the names here', (tester) async {
    final (made, _) = await open(tester, site());
    await tab(tester, 'Search');
    await type(tester, '12');
    await tester.pumpAndSettle();
    expect(found(tester), ['Ali & Sons', 'SN12', 'Sale #12'].skip(1));
    expect(find.text('A page of the website'), findsNothing);
    made.answers[spotlight] = {
      'groups': [
        {
          'key': 'sale',
          'title': 'Sale',
          'results': [
            {'kind': 'sale', 'id': '120', 'name': 'Sale #120', 'party': 'Zain', 'date': '2026-12-01', 'amount': '10'},
          ],
          'next': null,
        },
      ],
    };
    made.asked.clear();
    await tap(tester, 'Show more');
    expect(made.asked.single.url.queryParameters, {'q': '12', 'kind': 'sale', 'offset': '8'});
    expect(found(tester).last, 'Sale #120');
    expect(find.text('Show more'), findsNothing);
  });

  testWidgets('a serial that was found opens its ledger', (tester) async {
    final (made, _) = await open(tester, site(also: {screen('serial'): carriedBy(), ledger: story}));
    await tab(tester, 'Search');
    await type(tester, '12');
    await tester.pumpAndSettle();
    await tap(tester, 'SN12');
    expect(find.widgetWithText(AppBar, 'Serial Ledger'), findsOneWidget);
    expect(sent(made, ledger), {'serial': 'SN12'});
  });

  testWidgets('who may open no ledger of a serial is told what they may know', (tester) async {
    final person = all();
    for (final key in const ['serial', 'serial_flag', 'serial_purchase', 'serial_sale', 'purchase']) {
      (person['pages'] as Map).remove(key);
    }
    final (made, phone) = await open(tester, {
      ...site(),
      start: person,
      '/sale/get-sale/': Told(document(id: 12), version: 'v1'),
    });
    await tab(tester, 'Search');
    await type(tester, '12');
    await tester.pumpAndSettle();
    await tap(tester, 'SN12');
    expect(find.textContaining('City Wholesale · Rs 40,000'), findsOneWidget);
    await tap(tester, 'Bought from');
    expect(find.text('Bought from'), findsOneWidget, reason: 'they may not open purchases');
    await tap(tester, 'Sold to');
    expect(find.text('Sale Invoice #12'), findsOneWidget);
    expect(made.askedFor(ledger), isEmpty);
    expect(phone.opened, isEmpty);
  });

  testWidgets('a balance and the pieces stand beside the names the website knew', (tester) async {
    final (made, _) = await open(tester, site(also: {spotlight: twelve}));
    await tab(tester, 'Search');
    await type(tester, 'ali');
    await tester.pumpAndSettle();
    expect(find.text('You owe Rs 1,200'), findsOneWidget);
    await type(tester, 'phone');
    await tester.pumpAndSettle();
    expect(find.text('4 in stock'), findsOneWidget);
    expect(made.askedFor(spotlight).length, 2);
  });

  testWidgets('a late answer to an earlier question is dropped', (tester) async {
    final late = Completer<Object?>();
    final (made, _) = await open(
      tester,
      site(
        also: {
          spotlight: (http.Request request) =>
              request.url.queryParameters['q'] == '12' ? late.future : {'groups': <Object?>[]},
        },
      ),
    );
    await tab(tester, 'Search');
    await type(tester, '12');
    await type(tester, '123');
    late.complete(twelve);
    await tester.pumpAndSettle();
    expect(found(tester), isEmpty);
    expect(made.askedFor(spotlight).length, 2);
  });

  testWidgets('without Spotlight the company\'s search is not asked, whatever is typed', (tester) async {
    final (made, _) = await open(tester, site(off: {'spotlight'}));
    await tab(tester, 'Search');
    await type(tester, '12');
    await tester.pumpAndSettle();
    expect(made.askedFor(spotlight), isEmpty);
    expect(find.text('Search names and pages…'), findsOneWidget);
  });

  testWidgets('who may not see parties is not even sent the list', (tester) async {
    final person = all();
    (person['pages'] as Map).remove('party');
    final (made, _) = await open(tester, {...site(), start: person});
    await tab(tester, 'Search');
    await type(tester, 'ali');
    await tester.pumpAndSettle();
    expect(made.askedFor('/parties/parties-list/'), isEmpty);
    expect(found(tester).where((name) => name.contains('Sons')), isEmpty);
  });

  testWidgets('what could not be searched says so, and is asked for again', (tester) async {
    final (made, _) = await open(tester, site(also: {'/parties/parties-list/': '<h1>Bad gateway</h1>'}));
    await tab(tester, 'Search');
    await type(tester, 'ali');
    await tester.pumpAndSettle();
    expect(find.byType(Retry), findsOneWidget);
    made.answers['/parties/parties-list/'] = parties;
    await tap(tester, 'Try again');
    expect(found(tester), contains('Ali & Sons'));
    expect(find.byType(Retry), findsNothing);
  });
}
