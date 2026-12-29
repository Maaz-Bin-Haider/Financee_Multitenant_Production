// Every page of the app, in each language, with small and with large letters. A
// row that does not hold its words reports it by itself; here all pages are
// opened, and what is behind their first line.

import 'package:financee_go/api.dart' show Json;
import 'package:financee_go/language.dart';
import 'package:financee_go/screens/entry_parts.dart' show sure;
import 'package:financee_go/screens/places.dart';
import 'package:financee_go/screens/shell.dart';
import 'package:financee_go/session.dart' show Stock;
import 'package:flutter/rendering.dart' show RenderParagraph;
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import 'activity_test.dart' show office;
import 'book_shop.dart';
import 'closing_test.dart' show closings;
import 'draft_shop.dart' hide listed;
import 'fakes.dart';
import 'figure_shop.dart';
import 'open.dart';
import 'rare_test.dart' show company;
import 'stock_shop.dart';
import 'voucher_screens_test.dart' show moneyShop;

/// A company that has everything the made-up shops of the other tests have.
Map<String, Object?> everything(Language tongue, Stock stock) => {
  ...stockShop(),
  ...places(),
  ...draftShop(),
  ...figures(),
  ...company(),
  ...moneyShop(),
  ...office(),
  ...closings(n: 5),
  for (final one in ((websiteCases['sales'] as List).cast<Json>()))
    sales('${one['report']}'.replaceAll('_', '-')): one['answer'],
  start: {
    ...bookkeeper(
      stock: stock.name,
      features: {
        for (final one in ['sales_reports', 'stock_reports', 'draft_invoices', 'attachments', 'pdf_export.documents'])
          one: true,
      },
    ),
    'language': tongue.name,
  },
};

/// The reports about one party, one item or one serial, and what is typed to get it.
const asksFor = {
  Place.ledger: 'AL NOOR',
  Place.ledger2: 'AL NOOR',
  Place.history: 'PHONE X',
  Place.detail: 'PHONE X',
  Place.serial: 'A1',
  Place.serialFlag: 'A1',
  Place.serialPurchase: 'A1',
  Place.serialSale: 'A1',
};

void main() {
  setUpAll(realLetters);

  for (final tongue in Language.values) {
    for (final (stock, size) in [
      for (final size in [1.0, 1.35, 2.0]) (Stock.serial, size),
      (Stock.quantity, 2.0),
      (Stock.mixed, 2.0),
    ]) {
      testWidgets(
        'every page holds its words in ${tongue.name}, stock by ${stock.name}, letters $size times as large',
        (tester) async {
          await tester.runAsync(() => speak(tongue));
          addTearDown(() => speak(Language.en));
          tester.platformDispatcher.textScaleFactorTestValue = size;
          addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
          await open(tester, everything(tongue, stock));
          final desk = tester.widget<Shell>(find.byType(Shell)).desk, wrong = <String>[];
          final below = find.byWidgetPredicate((one) => one is Scrollable && one.axisDirection == AxisDirection.down);

          Future<void> seen(String name) async {
            await tester.pumpAndSettle();
            for (var n = 0; n < 6 && below.evaluate().isNotEmpty; n++) {
              await tester.drag(below.last, const Offset(0, -500), warnIfMissed: false);
              await tester.pump();
            }
            await tester.pumpAndSettle();
            // A style without the packed letters shows Urdu and Hindi as empty boxes.
            for (final one in tester.renderObjectList<RenderParagraph>(find.byType(RichText))) {
              final TextStyle(:fontFamily, :fontFamilyFallback) = one.text.style!;
              if (fontFamily != 'MaterialIcons' && !(fontFamilyFallback ?? const []).toSet().containsAll(letterFonts)) {
                wrong.add('$name: no letters for ${one.text.toPlainText()}');
              }
            }
            for (Object? found; (found = tester.takeException()) != null;) {
              wrong.add('$name: ${'$found'.split('\n').first}');
            }
          }

          Future<void> page(String name, void Function(BuildContext context) go, {String? typed}) async {
            final home = tester.element(find.byType(Shell));
            go(home);
            if (typed != null) {
              await tester.pumpAndSettle();
              await tester.enterText(find.byType(EditableText).first, typed);
              await tester.pumpAndSettle();
              await tester.testTextInput.receiveAction(TextInputAction.search);
            }
            await seen(name);
            final line = find.byWidgetPredicate((one) => one is ListTile && one.onTap != null).hitTestable();
            if (line.evaluate().isNotEmpty) {
              await tester.tap(line.first);
              await seen('$name, its first line');
            }
            Navigator.of(home).popUntil((route) => route.isFirst);
            await tester.pumpAndSettle();
          }

          await seen('Home');
          for (final place in Place.values) {
            await page(place.name, (context) => openPlace(context, desk, place), typed: asksFor[place]);
          }
          for (final making in Making.values) {
            await page('new ${making.name}', (context) => startNew(context, desk, making));
          }
          expect(wrong, isEmpty);
        },
      );
    }
  }

  for (final size in [1.0, 1.35, 2.0]) {
    testWidgets('the small windows fit above the keyboard, letters $size times as large', (tester) async {
      addTearDown(() => speak(Language.en));
      tester.platformDispatcher.textScaleFactorTestValue = size;
      addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
      await open(tester, everything(Language.en, Stock.serial));
      final home = tester.element(find.byType(Shell)), desk = tester.widget<Shell>(find.byType(Shell)).desk;
      openPlace(home, desk, Place.locations);
      await tester.pumpAndSettle();
      tester.view.viewInsets = const FakeViewPadding(bottom: 300);
      for (final tongue in Language.values) {
        await tester.runAsync(() => speak(tongue));
        for (final open in [
          () => tap(tester, 'Add location'),
          () async {
            sure(
              home,
              tr('Start over'),
              tr('What you entered and did not save is removed from this phone.'),
              tr('Yes, delete'),
            );
            await tester.pumpAndSettle();
          },
        ]) {
          await open();
          expect(find.byType(AlertDialog), findsOne, reason: tongue.name);
          expect(tester.takeException(), isNull, reason: tongue.name);
          final yes = find.descendant(of: find.byType(AlertDialog), matching: find.byType(FilledButton));
          expect(tester.getRect(yes).bottom, lessThan(340), reason: '${tongue.name}: behind the keyboard');
          await tester.tap(find.descendant(of: find.byType(AlertDialog), matching: find.byIcon(Icons.close)));
          await tester.pumpAndSettle();
        }
      }
    });
  }
}
