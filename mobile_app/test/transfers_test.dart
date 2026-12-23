/// Stock that is shipped between two places, and where the pieces of a sale are.
library;

import 'dart:convert';

import 'package:financee_go/api.dart' show Json;
import 'package:financee_go/deals.dart';
import 'package:financee_go/transfers.dart';
import 'package:financee_go/unsaved.dart';
import 'package:financee_go/whereabouts.dart';
import 'package:flutter_test/flutter_test.dart';

import 'draft_shop.dart';
import 'fakes.dart';
import 'sale_shop.dart' show asked;

const day = '2026-12-22', main1 = (id: 1, name: 'Main Shop'), second = (id: 2, name: 'Second Shop');

List<String> wants(TransferEntry entry) => [for (final need in entry.needs) need.text];

void main() {
  test('a transfer takes what is there, and says why another piece cannot go', () async {
    final entry = TransferEntry(Site(places()).session, day: day);
    expect(wants(entry), ['Choose two different active locations.', 'Scan or paste between 1 and 1000 serials.']);
    entry
      ..setFrom(main1)
      ..set(() => entry.to = second);
    await entry.add('a1\nA2\nZ1\nG1\nM1');
    expect(
      [for (final one in entry.leftOut) one.why],
      ['Z1 was not found.', 'G1 is not in stock.', 'M1 is already in shipping on transfer TR-9.'],
    );
    expect([entry.pieces, entry.needs], [2, isEmpty]);
    entry.key = 'the key';
    expect(
      [entry.path, entry.data],
      [
        Doc.transfer.save,
        {
          'from_id': 1,
          'to_id': 2,
          'ship_date': day,
          'note': '',
          'serials': ['A1', 'A2'],
          'request_key': 'the key',
        },
      ],
    );
  });

  test('a piece at another place holds the save until it is left out, or shipped from there', () async {
    final entry = TransferEntry(Site(places()).session, day: day);
    await entry.add('A1\nW1');
    expect(entry.elsewhere, isEmpty); // nobody has said where from
    entry
      ..setFrom(main1)
      ..set(() => entry.to = second);
    expect(wants(entry), ['W1 is at Second Shop, not at the location this transfer ships from.']);
    entry.setFrom(second);
    expect(
      [entry.elsewhere, entry.to],
      [
        ['A1'],
        null,
      ],
    );
    entry
      ..setFrom(main1)
      ..leaveElsewhere();
    expect(entry.goods.keys, ['A1']);
  });

  test('more pieces go to the saved one, at an address of its own', () async {
    final site = Site(places());
    final entry = TransferEntry.more(site.session, (document: transfer(), version: 'v1', ticket: null));
    expect([entry.slot, entry.empty, entry.about], ['transfer change', true, 'Main Shop to Second Shop']);
    await entry.add('A3');
    entry.key = 'k';
    expect(
      [entry.path, entry.data],
      [
        stepAt('add'),
        {
          'serials': ['A3'],
          'request_key': 'k',
        },
      ],
    );
    final again = TransferEntry.kept(site.session, jsonDecode(jsonEncode(entry.toJson())) as Json);
    expect(
      [again.path, again.data, again.called, again.from],
      [
        entry.path,
        {...entry.data},
        'TR-12',
        main1,
      ],
    );
  });

  test('each step can be done to pieces in its own states', () {
    final one = transfer(states: const {'A': 'in_shipping', 'B': 'received', 'C': 'cancelled', 'D': 'removed'});
    expect(
      [for (final act in Act.values) act.of(one)],
      [
        ['A'],
        ['B'],
        ['A', 'D'],
      ],
    );
  });

  test('what is on its way comes first, then each place by its name', () async {
    final site = Site(draftShop()), where = Whereabouts(site.session, 'sale');
    await where.ask(['A2', 'A1', 'Z9']);
    expect(
      [
        for (final one in where.of(['A2', 'A1', 'Z9'])) [one.place, one.transfer, one.serials],
      ],
      [
        [
          'Second Shop',
          'TR-12',
          ['A1'],
        ],
        [
          'Main Shop',
          '',
          ['A2'],
        ],
      ],
    );
    await where.ask(['A1', 'A2']);
    expect(
      [
        asked(site, whereAt('sale')),
        where.of(['A2']).length,
      ],
      [1, 1],
    );
    site.offline = true;
    await where.ask(['A3']);
    expect(where.of(['A3']), isEmpty);
    where.dispose();
  });

  test('a serial nobody could look at stays to be checked', () async {
    final site = Site(places())..offline = true, entry = TransferEntry(site.session, day: day);
    await entry.add('A1');
    expect(
      [entry.waiting.toList(), wants(entry).last],
      [
        ['A1'],
        isNot(contains('between 1 and 1000')),
      ],
    );
    site.offline = false;
    await entry.check();
    expect(entry.goods.keys, ['A1']);
  });

  test('an answer about one place too many is no place to ship from', () => expect(Spot.values, contains(Spot.to)));
}
