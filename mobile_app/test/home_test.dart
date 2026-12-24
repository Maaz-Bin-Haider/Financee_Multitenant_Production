// Home and the dashboard: what is shown to whom, and what a figure says while
// it is on its way, when it does not come, and after it has. That the figures
// are the website's is held in board_test.dart.
import 'dart:async';
import 'dart:convert';

import 'package:financee_go/amounts.dart' show Span;
import 'package:financee_go/api.dart' show Json;
import 'package:financee_go/figures.dart';
import 'package:financee_go/language.dart';
import 'package:financee_go/screens/chart.dart';
import 'package:financee_go/screens/parts.dart' show Door;
import 'package:financee_go/screens/places.dart';
import 'package:financee_go/screens/tiles.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import 'board_test.dart' show bare;
import 'fakes.dart';
import 'open.dart';
import 'sale_shop.dart' show document;

/// The tiles as they stand: {name: [figure, what is under it]}.
Map<String, List<String>> tiles(WidgetTester tester) => {
  for (final tile in tester.widgetList<Tile>(find.byType(Tile, skipOffstage: false)))
    tile.title: [
      for (final text in tester.widgetList<Text>(
        find.descendant(
          of: find.byWidget(tile, skipOffstage: false),
          matching: find.byType(Text, skipOffstage: false),
          skipOffstage: false,
        ),
      ))
        if (text.data != tile.title) bare(text.data!),
    ],
};

Iterable<String> asked(Site site) => site.asked.map((one) => one.url.toString());

/// Down to the end of Home, so that every section has been near.
Future<void> toTheEnd(WidgetTester tester) async {
  for (var i = 0; i < 40; i++) {
    await tester.drag(find.byType(CustomScrollView).first, const Offset(0, -500));
    await tester.pumpAndSettle();
  }
}

void main() {
  setUpAll(realLetters);

  testWidgets('the four buttons and the day, as the website counts it', (tester) async {
    final (site, _) = await open(tester, website(all()));
    for (final word in ['Sale', 'Purchase', 'Receive', 'Pay']) {
      expect(find.widgetWithText(FilledButton, word), findsOneWidget);
    }
    expect(tiles(tester), {
      'Sales today': ['125,360', '3 bills'],
      'Profit today': ['8,560', '6.8% of the sale'],
      'Expenses today': ['1,251', 'This month: 13,401'],
      'Net profit this month': ['−5,934', 'Expenses are ahead of profit so far'],
      'Cash': [isNotEmpty, isNotEmpty],
      'In bank': [isNotEmpty, isNotEmpty],
      'Receivable': [isNotEmpty, isNotEmpty],
      'Payable': [isNotEmpty, isNotEmpty],
      'Available stock': ['1,234', 'pieces, worth Rs 23.46 lakh'],
    });
    expect(site.asked.where((one) => one.method != 'GET'), isEmpty);
  });

  // Not shown, and not even asked for.
  for (final part in Part.values) {
    testWidgets('without the right or the switch for ${part.name} nothing of it is asked for', (tester) async {
      final (site, _) = await open(tester, website(all()));
      await toTheEnd(tester);
      Set<String> of(Iterable<Part> parts) => {
        for (final one in asked(site))
          if (_partsOf(one).any(parts.contains)) one,
      };
      expect(of([part]), isNotEmpty, reason: 'someone who may see it gets it');

      for (final person in [
        for (final right in part.rights) all(without: {right}),
        all(off: {part.feature}),
      ]) {
        site
          ..asked.clear()
          ..answers[start] = {...person, 'scope': 'scope-${site.asked.length}-${identityHashCode(person)}'};
        await site.session.refresh();
        await tester.pumpAndSettle();
        await toTheEnd(tester);
        expect(of([part]), isEmpty);
        expect(find.text('Could not load'), findsNothing);
      }
    });
  }

  testWidgets('someone with no figures is told so', (tester) async {
    final (site, _) = await open(tester, {start: signedIn});
    expect(find.text('Your account has no figures to show here.'), findsOneWidget);
    expect(find.byType(Tile), findsNothing);
    expect(asked(site), [start]);
    expect(find.descendant(of: find.byType(NavigationBar), matching: find.text('New')), findsNothing);
    expect(find.descendant(of: find.byType(NavigationBar), matching: find.text('Reports')), findsNothing);
  });

  testWidgets('who may only look sees the figures and no button that saves', (tester) async {
    await open(tester, website(all(also: {'read_only': true})));
    expect(find.byType(Tile), findsWidgets);
    expect(find.byType(FilledButton), findsNothing);
    expect(find.descendant(of: find.byType(NavigationBar), matching: find.text('New')), findsNothing);
  });

  testWidgets('a figure is a blank until it comes, never a nought', (tester) async {
    final late = Completer<Object?>();
    final (site, _) = await open(tester, {
      ...website(all()),
      '/home/api/dash/sales/today/': (_) => late.future,
    }, settle: false);
    for (var i = 0; i < 10; i++) {
      await tester.pump(const Duration(milliseconds: 100));
    }
    expect(tiles(tester)['Sales today'], isEmpty);
    expect(tiles(tester)['Expenses today'], ['1,251', 'This month: 13,401']);
    late.complete(website(all())['/home/api/dash/sales/today/']);
    await tester.pumpAndSettle();
    expect(tiles(tester)['Sales today'], ['125,360', '3 bills']);
    expect(site.askedFor('/home/api/dash/sales/today/').length, 1);
  });

  testWidgets('one that does not come says so, alone, and a tap asks again', (tester) async {
    final (site, _) = await open(tester, {...website(all()), '/home/api/dash/sales/today/': '<h1>Bad gateway</h1>'});
    expect(tiles(tester)['Sales today'], ['Could not load', 'Tap to try again']);
    expect(tiles(tester)['Expenses today'], ['1,251', 'This month: 13,401']);
    site.answers['/home/api/dash/sales/today/'] = {'sales_today': '10', 'profit_today': '1', 'invoice_count': 1};
    await tap(tester, 'Sales today');
    expect(tiles(tester)['Sales today'], ['10', '1 bill']);
  });

  testWidgets('without internet the last figures stay, with their time', (tester) async {
    final (site, _) = await open(tester, website(all()));
    site.answers['/home/api/dash/sales/today/'] = 502;
    await tester.tap(find.byTooltip('Refresh'));
    await tester.pumpAndSettle();
    expect(tiles(tester)['Sales today']!.first, '125,360');
    expect(tiles(tester)['Sales today']!.last, matches(r'^From \d\d:\d\d, not updated$'));
    site.offline = true;
    await tester.tap(find.byTooltip('Refresh'));
    await tester.pumpAndSettle();
    expect(find.textContaining('No answer from the server.'), findsOneWidget);
    expect(tiles(tester)['Expenses today']!.first, '1,251', reason: 'the page is not taken away');
  });

  testWidgets('a day later nothing of yesterday is called today', (tester) async {
    final (site, _) = await open(tester, website(all()));
    final late = Completer<Object?>();
    site.answers
      ..[start] = {...all(), 'today': '2026-12-20'}
      ..['/home/api/dash/sales/today/'] = (_) => late.future;
    await site.session.refresh(quietly: true);
    await tester.pump(const Duration(milliseconds: 100));
    expect(tiles(tester)['Sales today'], isEmpty);
    late.complete({'sales_today': '0.00', 'profit_today': '0.00', 'invoice_count': 0});
    await tester.pumpAndSettle();
    expect(tiles(tester)['Sales today'], ['0', 'No sale yet today']);
  });

  testWidgets('every tile opens what it is made of', (tester) async {
    final (site, _) = await open(tester, website(all()));
    for (final (tile, title, line) in [
      ('Sales today', 'Sale today', 'Profit on goods this month'),
      ('Expenses today', "Today's expenses", 'Tea'),
      ('Net profit this month', 'Net profit this month', 'The month so far'),
      ('Cash', 'Cash and bank', 'All your money (cash + bank)'),
      ('In bank', 'Cash and bank', 'All your money (cash + bank)'),
      ('Receivable', 'Money to collect', 'Ali & Sons'),
      ('Payable', 'Money to pay', 'Nothing'),
      ('Available stock', 'Available stock', 'Phone A 128GB'),
    ]) {
      site.asked.clear();
      await tap(tester, tile);
      expect(find.widgetWithText(AppBar, title), findsOneWidget, reason: tile);
      if (line != 'Nothing') expect(find.text(line), findsWidgets, reason: tile);
      expect(site.asked, isNotEmpty, reason: 'asked for anew');
      await back(tester);
    }
  });

  testWidgets('a list is searched letter by letter, and says when nothing is left', (tester) async {
    await open(tester, website(all()));
    await tap(tester, 'Available stock');
    await tester.enterText(find.byType(TextField), 'glas');
    await tester.pump();
    expect(find.text('Glass'), findsOneWidget);
    expect(find.text('Charger'), findsNothing);
    await tester.enterText(find.byType(TextField), 'zzz');
    await tester.pump();
    expect(find.text('No item matches "zzz"'), findsOneWidget);
    await tester.tap(find.byTooltip('Clear'));
    await tester.pumpAndSettle();
    await tap(tester, 'Out of stock 1');
    expect(find.text('Case & Cover'), findsOneWidget);
    expect(find.text('Glass'), findsNothing);
  });

  testWidgets('the whole dashboard is there, in the order of the website', (tester) async {
    final (site, _) = await open(tester, website(all()));
    final seen = <String>[];
    void look() {
      for (final title in [
        'Needs your attention',
        'Sale and profit',
        'Money to collect, by age',
        'Expenses',
        'Top customers',
        'Top suppliers',
        'Running out',
        'Selling fast',
        'Not selling',
        'Draft bills',
        'Customers and suppliers',
        'Recent entries',
      ]) {
        if (!seen.contains(title) && find.text(title).evaluate().isNotEmpty) seen.add(title);
      }
    }

    expect(asked(site).where((one) => one.contains('customers/top')), isEmpty, reason: 'it is far below');
    for (var i = 0; i < 60; i++) {
      look();
      await tester.drag(find.byType(CustomScrollView).first, const Offset(0, -200));
      await tester.pumpAndSettle();
    }
    look();
    expect(seen, [
      'Needs your attention',
      'Sale and profit',
      'Money to collect, by age',
      'Expenses',
      'Top customers',
      'Top suppliers',
      'Running out',
      'Selling fast',
      'Not selling',
      'Draft bills',
      'Customers and suppliers',
      'Recent entries',
    ]);
  });

  testWidgets('the chart reads the bar under the finger', (tester) async {
    final (site, _) = await open(tester, website(all()));
    await seek(tester, find.byType(TrendChart));
    await tester.ensureVisible(find.byType(TrendChart));
    await tester.pumpAndSettle();
    final chart = tester.getRect(find.byType(TrendChart));
    // Seven days: the last one is the 19th, the one before it the 18th.
    final step = (chart.width - 24 - 52) / 7;
    await tester.tapAt(Offset(chart.right - 12 - step * 1.5, chart.bottom - 120));
    await tester.pumpAndSettle();
    expect(find.text('18 December 2026'), findsOneWidget);
    expect(find.text(ltr('360')), findsWidgets);
    site.asked.clear();
    await tap(tester, 'This year');
    expect(asked(site).single, contains('from=2026-01-01&to=2026-12-19'));
  });

  testWidgets('a card is shared as the website\'s PDF, and the website notes it', (tester) async {
    final (site, phone) = await open(tester, website(all()));
    site.ticket = 'signed-ticket';
    await site.session.refresh(quietly: true);
    await tester.pumpAndSettle();
    await seek(tester, find.text('Top customers'));
    final button = find.descendant(
      of: find.ancestor(of: find.text('Top customers'), matching: find.byType(Row)).first,
      matching: find.byTooltip('Share PDF'),
    );
    await tester.ensureVisible(button);
    await tester.pumpAndSettle();
    await tester.tap(button);
    await tester.pumpAndSettle();
    final document = phone.documents.single;
    expect(document['title'], 'Top customers');
    expect(document['module'], 'dashboard');
    expect(document['context'], 'Sample Mobile Traders   ·   All time   ·   19 December 2026');
    expect(document['filename'], 'Top_customers_2026-12-19.pdf');
    expect((document['body']! as List).length, 2);
    expect(site.askedFor('/activity/record/'), isEmpty, reason: 'it has not left the app');
    await tester.tap(find.widgetWithText(FilledButton, 'Share PDF'));
    await tester.pumpAndSettle();
    final note = site.askedFor('/activity/record/').single;
    expect(jsonDecode(note.body), {'format': 'pdf', 'token': 'signed-ticket'});
  });

  testWidgets('a company without PDFs of its reports has no button for one', (tester) async {
    await open(tester, website(all(off: {'pdf_export.reports'})));
    await toTheEnd(tester);
    expect(find.byTooltip('Share PDF', skipOffstage: false), findsNothing);
  });

  testWidgets('the figures of one person are gone before those of the next come', (tester) async {
    final (site, _) = await open(tester, website(all()));
    await tap(tester, 'Receivable');
    expect(find.text('Ali & Sons'), findsWidgets);
    final late = Completer<Object?>();
    site
      ..token = 'token-of-bilal'
      ..answers.updateAll((path, answer) => path.startsWith('/home/') ? (_) => late.future : answer)
      ..answers[start] = {
        ...all(),
        'name': 'bilal',
        'company': 'Blue Star Traders',
        'scope': 'scope-bilal',
        'owner': 'owner-bilal',
      };
    await site.session.refresh(quietly: true);
    for (var i = 0; i < 10; i++) {
      await tester.pump(const Duration(milliseconds: 100));
    }
    expect(find.text('Ali & Sons', skipOffstage: false), findsNothing);
    expect(find.text('Sample Mobile Traders', skipOffstage: false), findsNothing);
    expect(tiles(tester).values.every((lines) => lines.isEmpty), true);
    late.complete(502);
    await tester.pumpAndSettle();
  });

  testWidgets('"New" offers what may be saved, and nothing else', (tester) async {
    final (_, phone) = await open(tester, website(all(without: {'create_payment', 'create_item'})));
    await tab(tester, 'New');
    expect(find.text('What do you want to do?'), findsOneWidget);
    expect(
      [
        for (final one in Making.values)
          if (find.descendant(of: find.byType(BottomSheet), matching: find.text(one.label.now)).evaluate().isNotEmpty)
            one.name,
      ],
      [
        for (final one in Making.values)
          if (one != Making.payment && one != Making.item) one.name,
      ],
    );
    await tap(tester, 'Add Customer or Supplier');
    expect(find.text('Party Name'), findsOneWidget);
    expect(phone.opened, isEmpty);
  });

  testWidgets('a sale in the list of entries opens, for who may see sales', (tester) async {
    for (final (rights, opens) in [
      (<String>{}, true),
      ({'view_sale'}, false),
    ]) {
      final person = all(without: rights),
          listed = {
            ...person,
            'pages': {...person['pages'] as Json},
          };
      if (!opens) (listed['pages'] as Json).remove('sale');
      final (made, _) = await open(tester, website(listed));
      made.answers['/sale/get-sale/'] = Told(document(id: 91), version: 'v1');
      await seek(tester, find.text('Recent entries'));
      await seek(tester, find.textContaining('#91'));
      await tester.tap(find.textContaining('#91').first);
      await tester.pumpAndSettle();
      expect(find.text('Sale Invoice #91'), opens ? findsOneWidget : findsNothing);
      await tester.pumpWidget(const SizedBox());
    }
  });

  testWidgets('the menus hold every page the server names, each once', (tester) async {
    await open(tester, website(all()));
    final found = <String>[];
    for (final name in ['Reports', 'All']) {
      await tab(tester, name);
      found.addAll(tester.widgetList<Door>(find.byType(Door)).map((door) => door.name));
    }
    for (final place in Place.values) {
      expect(found.where((one) => one == place.label.now).length, 1, reason: place.name);
    }
    expect({for (final place in Place.values) place.key}.length, Place.values.length);
  });

  testWidgets("the phone's Back leads Home first", (tester) async {
    await open(tester, website(all()));
    await tab(tester, 'All');
    final handled = await tester.binding.handlePopRoute();
    await tester.pumpAndSettle();
    expect(handled, true);
    expect(find.text('Sales today'), findsOneWidget);
  });

  // In the app's own letters: a page that does not hold its text fails the test
  // by itself.
  for (final one in Language.values) {
    for (final size in [1.0, 2.0]) {
      testWidgets('every page of figures holds in ${one.name}, letters $size times as large', (tester) async {
        await tester.runAsync(() => speak(one));
        addTearDown(() => speak(Language.en));
        tester.platformDispatcher.textScaleFactorTestValue = size;
        addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
        await open(tester, website(all(also: {'language': one.name})));
        for (final tile in [
          'Sales today',
          'Expenses today',
          'Net profit this month',
          'Cash',
          'Receivable',
          'Payable',
          'Available stock',
        ]) {
          await tap(tester, tr(tile));
          expect(find.byType(BackButton), findsOneWidget, reason: tile);
          await tester.drag(find.byType(Scrollable).last, const Offset(0, -900));
          await tester.pumpAndSettle();
          await back(tester);
        }
        await toTheEnd(tester);
        for (final name in ['Search', 'Reports', 'All']) {
          await tab(tester, name);
        }
        await tab(tester, 'New');
        expect(find.byType(BottomSheet), findsOneWidget);
      });
    }
  }
}

/// Whose figure is at that address.
Iterable<Part> _partsOf(String address) {
  final asks = Asks('${busyShop['today']}');
  final path = Uri.parse(address).path;
  return {
    for (final ask in [
      asks.sold,
      asks.soldThisMonth,
      asks.spent,
      asks.spentToday,
      asks.spentOn(Span.month),
      asks.stock,
      asks.items,
      asks.worth,
      asks.fast(30),
      asks.still(30),
      asks.cash,
      asks.banks,
      asks.collect,
      asks.pay,
      asks.balances,
      asks.names,
      asks.ages,
      asks.alerts,
      asks.drafts,
      asks.customers(Span.all),
      asks.suppliers(Span.all),
      asks.entries(),
    ])
      if (Uri.parse(ask.address).path == path) ask.part,
  };
}
