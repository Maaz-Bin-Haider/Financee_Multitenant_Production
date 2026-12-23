/// Stock between two places as a finger meets it: shipped, received, taken back.
library;

import 'package:financee_go/language.dart' show ltr;
import 'package:financee_go/unsaved.dart' show Doc;
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import 'draft_shop.dart';
import 'open.dart';
import 'sale_shop.dart';

bool seen(String text) => find.text(text).evaluate().isNotEmpty;
bool part(String text) => find.textContaining(text).evaluate().isNotEmpty;

Future<void> pickPlace(WidgetTester tester, String label, String name) async {
  await tap(tester, label);
  await tap(tester, name, last: true);
}

Future<void> openTransfer(WidgetTester tester) async {
  await menu(tester, 'Stock Locations');
  await tap(tester, 'Main Shop to Second Shop');
}

void main() {
  setUpAll(realLetters);

  testWidgets('a new transfer, from its places to its slip', (tester) async {
    final (site, phone) = await open(tester, places());
    site.ticket = 'ticket-1';
    await menu(tester, 'Stock Locations');
    await tap(tester, 'New transfer');
    await tap(tester, 'Ship (0)');
    expect(asked(site, Doc.transfer.save), 0);
    await pickPlace(tester, 'To location', 'Second Shop');
    await serials(tester, 'A1\nA2\nW1');
    expect(part('Cannot be shipped: 1'), true);
    await tap(tester, 'Leave out');
    await tap(tester, 'Ship (2)');
    final request = site.askedFor(Doc.transfer.save).single, body = sent(site, Doc.transfer.save);
    expect((body..remove('request_key')), {
      'from_id': 1,
      'to_id': 2,
      'ship_date': '2026-12-22',
      'note': '',
      'serials': ['A1', 'A2'],
    });
    expect(request.headers[key], hasLength(36));
    expect((seen('Transfer TR-12'), seen('Transfer TR-12 saved.'), phone.kept), (true, true, null));
    final slip = phone.documents.last;
    expect(
      (slip['filename'], (slip['drawn']! as List).take(2).toList().join('.')),
      ('transfer-TR-12.pdf', 'FinanceeTransferPdf.build'),
    );
    await tap(tester, 'Share PDF');
    await back(tester);
    expect(seen('Stock Locations'), true);
  });

  testWidgets('all pieces are received as "all", and some of them by name', (tester) async {
    final (site, _) = await open(tester, places());
    await openTransfer(tester);
    await tap(tester, 'Receive');
    await tap(tester, 'Receive (2)');
    final body = sent(site, stepAt('receive')), request = site.askedFor(stepAt('receive')).single;
    expect((body['serials'], body['received_on']), (null, '2026-12-22'));
    expect((body['request_key'], request.headers[version]), (request.headers[key], 'v1'));
    expect((seen('Receipt saved.'), seen('Received'), seen('In shipping')), (true, true, true));

    await tester.pumpWidget(const SizedBox());
    final (other, _) = await open(tester, places());
    await openTransfer(tester);
    await tap(tester, 'Receive');
    await tap(tester, ltr('A2'));
    await tap(tester, 'Receive (1)');
    expect(sent(other, stepAt('receive'))['serials'], ['A1']);
  });

  testWidgets('what is taken back needs a reason, and is asked about', (tester) async {
    final (site, _) = await open(
      tester,
      places(saved: transfer(states: const {'A1': 'received', 'A2': 'in_shipping', 'A3': 'removed'})),
    );
    await openTransfer(tester);
    for (final (button, done, step, serial, all) in [
      ('Undo receipt', 'Undo receipt (1)', 'undo', 'A1', false),
      ('Cancel pieces', 'Cancel ticked (2)', 'cancel', null, true),
    ]) {
      await tap(tester, button);
      serial == null ? await tap(tester, 'Select All') : await tap(tester, ltr(serial));
      await tap(tester, done);
      expect((seen('Enter a reason.'), asked(site, stepAt(step))), (true, 0));
      await type(tester, 'Reason', 'Counted wrong');
      await tap(tester, done);
      await tap(tester, 'Keep');
      expect(asked(site, stepAt(step)), 0);
      await tap(tester, done);
      await tap(tester, button, last: true);
      final body = sent(site, stepAt(step));
      expect(body['reason'], 'Counted wrong');
      expect(body['serials'], all ? null : [serial]);
      expect(seen('Saved.'), true);
      await back(tester);
      await tap(tester, 'Main Shop to Second Shop');
    }
  });

  testWidgets('more serials join a transfer, and its note is corrected', (tester) async {
    final (site, phone) = await open(tester, places());
    await openTransfer(tester);
    await tap(tester, 'Add serials');
    expect(part('More serials can join until the first piece is received.'), true);
    await serials(tester, 'A3');
    expect(kept(phone).keys, ['transfer change']);
    await tap(tester, 'Add to transfer');
    expect((sent(site, stepAt('add'))['serials'], site.askedFor(stepAt('add')).single.headers[version]), isNotNull);
    expect(sent(site, stepAt('add'))['serials'], ['A3']);
    expect((seen('Transfer TR-12'), phone.kept), (true, null));
    await tap(tester, 'Edit');
    await type(tester, 'Transfer note (optional)', 'By van');
    await tap(tester, 'Save changes');
    expect(sent(site, stepAt('update')), {'ship_date': '2026-12-20', 'note': 'By van'});
    expect(seen('By van'), true);
    await back(tester); // the page it was changed from is not under it
    expect(seen('Stock Locations'), true);
  });

  testWidgets('each may do what their rights say, and nothing else', (tester) async {
    for (final (ships, receives, offered) in [
      (true, false, {'Add serials', 'Edit', 'Cancel pieces'}),
      (false, true, {'Receive', 'Undo receipt'}),
      (false, false, <String>{}),
    ]) {
      await open(
        tester,
        places(
          saved: {
            ...transfer(states: const {'A1': 'received', 'A2': 'in_shipping'}),
            'can_add': true,
          },
          ships: ships,
          receives: receives,
        ),
      );
      await menu(tester, 'Stock Locations');
      expect(seen('New transfer'), ships);
      await tap(tester, 'Main Shop to Second Shop');
      expect({
        for (final one in ['Receive', 'Add serials', 'Edit', 'Undo receipt', 'Cancel pieces'])
          if (seen(one)) one,
      }, offered);
      await tester.pumpWidget(const SizedBox());
    }
  });

  testWidgets('locations are added, renamed, made the default, and closed', (tester) async {
    final (site, _) = await open(tester, places());
    await menu(tester, 'Stock Locations');
    await tap(tester, 'Add location');
    await tap(tester, 'Save');
    expect(seen('Enter a location name.'), true);
    await type(tester, 'Location', ' Store ');
    await tap(tester, 'Save');
    expect(sent(site, locationSave)['name'], 'Store');
    expect((seen('Location added.'), seen('Store')), (true, true));
    await tap(tester, 'Second Shop');
    await tap(tester, 'Deactivate');
    expect(part('will no longer be offered'), true);
    await tap(tester, 'Cancel');
    expect(asked(site, locationSave), 1);
    await tap(tester, 'Second Shop');
    await tap(tester, 'Make default');
    expect(sent(site, locationSave)['id'], 2);
  });

  testWidgets('one place alone ships nothing, and a company without places is told so', (tester) async {
    final (site, _) = await open(tester, places(locations: [location(1, 'Main Shop')]));
    await menu(tester, 'Stock Locations');
    await tap(tester, 'New transfer');
    expect(seen('Add a second location before shipping stock.'), true);
    expect(asked(site, shipCheck), 0);
    await tester.pumpWidget(const SizedBox());
    await open(tester, places(enabled: false, ships: false, receives: false));
    await menu(tester, 'Stock Locations');
    expect(part('Stock locations are switched off for this company.'), true);
    expect((seen('New transfer'), seen('Add location')), (false, false));
  });

  testWidgets('the list is of one state at a time', (tester) async {
    final (site, _) = await open(tester, places());
    await menu(tester, 'Stock Locations');
    expect(site.askedFor(Doc.transfer.history).last.url.queryParameters['status'], 'in_shipping');
    await tap(tester, 'Received');
    expect(
      (site.askedFor(Doc.transfer.history).last.url.queryParameters['status'], seen('No transfers here.')),
      ('received', true),
    );
    await tap(tester, 'All');
    expect(seen('Main Shop to Second Shop'), true);
  });

  testWidgets('an unfinished transfer is there again, with its places', (tester) async {
    final (_, phone) = await open(tester, places());
    await menu(tester, 'Stock Locations');
    await tap(tester, 'New transfer');
    await pickPlace(tester, 'To location', 'Second Shop');
    await serials(tester, 'A1');
    await tester.pumpWidget(const SizedBox());
    await open(tester, places(), phone: phone);
    expect(part('Main Shop to Second Shop'), true);
    await tap(tester, 'New stock transfer · Unfinished');
    expect((seen('Ship (1)'), seen('Second Shop')), (true, true));
  });

  testWidgets('a sale says which of its pieces are on their way', (tester) async {
    final (_, _) = await open(tester, {
      ...draftShop(),
      lists: {...carried(), 'places': true},
    });
    await fill(tester);
    await seek(tester, find.text('Where this stock is'));
    expect((part('TR-12'), part('Second Shop'), part('Main Shop')), (true, true, true));
  });
}
