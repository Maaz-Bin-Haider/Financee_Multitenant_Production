/// Drafts as they are entered, sent and kept: the draft, the sale that is made
/// of it, and what comes back.
library;

import 'dart:convert';

import 'package:financee_go/api.dart' show Json;
import 'package:financee_go/deals.dart';
import 'package:financee_go/drafts.dart';
import 'package:financee_go/sale.dart';
import 'package:financee_go/session.dart';
import 'package:financee_go/unsaved.dart';
import 'package:flutter_test/flutter_test.dart';

import 'draft_shop.dart';
import 'fakes.dart';
import 'sale_shop.dart' show asked, sent;

const day = '2026-12-22';

Opened saved(Json document) => (document: document, version: 'v1', ticket: 'ticket');
Json written(Unsaved entry) => jsonDecode(jsonEncode(entry.toJson())) as Json;
List<String> wants(List<Need> needs) => [for (final need in needs) need.text];

void main() {
  group('a draft', () {
    test('holds free pieces, each at an expected price or none', () async {
      final site = Site(draftShop()), entry = DraftEntry(site.session, day: day);
      expect(wants(entry.needs), [
        'Please select a customer / party name before saving.',
        'Add at least one serial number.',
      ]);
      entry.setParty('AL NOOR MOBILE');
      await entry.add('A1\nB1\nA2\nH1');
      expect([for (final one in entry.leftOut) one.why], ['H1: Reserved for FALCON MOBILES on draft #8.']);
      expect([for (final line in entry.lines) (line.item, line.pieces)], [('PHONE X', 2), ('CASE', 1)]);
      entry.setPrice(entry.lines.first, '1,450.5');
      expect([entry.needs, entry.pieces, entry.total, entry.unpriced], [isEmpty, 3, 290100, 1]);
      expect(entry.data, {
        'draft_invoice_id': null,
        'party_name': 'AL NOOR MOBILE',
        'draft_date': day,
        'description': '',
        'items': [
          {
            'item_name': 'PHONE X',
            'qty': 2,
            'unit_price': '1450.50',
            'serials': ['A1', 'A2'],
          },
          {
            'item_name': 'CASE',
            'qty': 1,
            'unit_price': null,
            'serials': ['B1'],
          },
        ],
      });
    });

    test('says what is wrong with a price, and never that one is missing', () async {
      final entry = DraftEntry(Site(draftShop()).session, day: day)..setParty('AL NOOR MOBILE');
      await entry.add('A1');
      for (final (typed, wrong) in [
        ('', <String>[]),
        ('1.234', ['PHONE X: a price can have two decimals at most.']),
        ('ten', ['PHONE X: the expected rate is not a number.']),
        ('0', <String>[]),
      ]) {
        entry.setPrice(entry.lines.single, typed);
        expect(wants(entry.needs), wrong, reason: typed);
      }
    });

    test('that is changed keeps its own pieces without asking about them', () async {
      final site = Site(draftShop()), entry = DraftEntry.edit(site.session, saved(draft(note: 'Eid')));
      expect([entry.slot, entry.party, entry.note, entry.pieces], ['draft change', 'AL NOOR MOBILE', 'Eid', 3]);
      entry.remove('A1');
      await entry.add('A1');
      expect([asked(site, oneSerial), entry.pieces], [0, 3]);
      await entry.add('A3');
      expect([asked(site, oneSerial), entry.data['draft_invoice_id']], [1, 21]);
      expect((entry.data['items'] as List).last, containsPair('unit_price', null));
      final again = DraftEntry.kept(site.session, written(entry));
      expect([again.data, again.version], [entry.data, 'v1']);
      again.remove('A2');
      await again.add('A2');
      expect(asked(site, oneSerial), 1);
    });
  });

  group('the sale of a draft', () {
    ConfirmEntry begin([Json? document]) => ConfirmEntry(saved(document ?? draft()), day: day);

    test('takes every held piece at first, at the expected price', () {
      final entry = begin();
      expect([entry.pieces, entry.held, entry.total], [3, 3, 290100]);
      expect(wants(entry.needs), ['CASE: enter the agreed rate.']);
      entry.set(() => entry.lines.last.ticked.clear());
      expect(entry.needs, isEmpty);
      expect(entry.data, {
        'draft_invoice_id': 21,
        'invoice_date': day,
        'items': [
          {
            'item_name': 'PHONE X',
            'qty': 2,
            'unit_price': '1450.50',
            'serials': ['A1', 'A2'],
          },
        ],
      });
      entry.tickAll(false);
      expect(wants(entry.needs), ['Tick the serials you are invoicing now.']);
    });

    test('knows which pieces go below their own cost', () {
      final entry = begin();
      expect([for (final one in entry.losing) (one.serial, one.cost, one.rate)], [('A2', 150000, 145050)]);
      entry.set(() => entry.lines.first.ticked.remove('A2'));
      expect(entry.losing, isEmpty);
      entry.set(() => entry.lines.first.price = '1,199.99');
      expect([for (final one in entry.losing) one.serial], ['A1']);
    });

    test('is kept under one name, whichever draft it is of', () {
      final entry = begin()..set(() {});
      entry.lines.first.ticked.remove('A1');
      expect([entry.slot, entry.empty, entry.doc.kind], ['confirm', false, 'draft']);
      final again = ConfirmEntry.kept(written(entry)..['number'] = 21);
      expect(
        [again.data, again.lines.first.costs],
        [
          entry.data,
          {'A1': 120000, 'A2': 150000},
        ],
      );
    });
  });

  group('a return of what was a draft', () {
    test('is the customer’s whose piece comes first, and no other’s', () async {
      final site = Site(draftShop()), entry = DraftReturnEntry(site.session, day: day);
      expect(wants(entry.needs), ['Enter at least one serial number.']);
      await entry.add('S1\nT1\nQ1');
      expect(entry.party, 'AL NOOR MOBILE');
      expect(
        [for (final one in entry.leftOut) one.why],
        [
          'Serial "T1" was sold to FALCON MOBILES, but this return is for AL NOOR MOBILE. '
              'Return it on its own document.',
          'Q1: This serial was not sold from a draft.',
        ],
      );
      expect([entry.total, entry.needs], [145050, isEmpty]);
      expect(entry.data, {
        'draft_return_id': null,
        'party_name': 'AL NOOR MOBILE',
        'return_date': day,
        'description': '',
        'serials': ['S1'],
      });
      entry.remove('S1');
      expect(entry.party, '');
      await entry.add('T1');
      expect(entry.party, 'FALCON MOBILES');
      final again = DraftReturnEntry.kept(site.session, SignedIn(holder()), written(entry));
      expect(again.data, entry.data);
    });

    test('keeps the customer of a saved one', () async {
      final site = Site(draftShop()), entry = DraftReturnEntry.edit(site.session, saved(cameBack()));
      entry.remove('S1');
      expect([entry.party, entry.data['draft_return_id']], ['AL NOOR MOBILE', 31]);
      await entry.add('T1');
      expect([entry.back, entry.leftOut.single.serial], [isEmpty, 'T1']);
    });
  });

  test('a price only a draft may lack keeps its line apart from the others', () async {
    final entry = DraftEntry(Site(draftShop()).session, day: day);
    await entry.add('A1\nA2');
    entry
      ..split(entry.lines.single as SerialLine, {'A2'})
      ..setPrice(entry.lines.last, '1500');
    await entry.add('A3');
    expect(
      [
        for (final line in entry.serialLines) [line.price, line.serials],
      ],
      [
        [
          '',
          ['A1'],
        ],
        [
          '1500',
          ['A2', 'A3'],
        ],
      ],
    );
  });

  test('is sent once, to its own address, with the state it was opened in', () async {
    final site = Site(draftShop());
    await send(site.session, '/draft/release/', 'k1', {
      'draft_invoice_id': 21,
      'serials': ['A2'],
    }, version: 'v1');
    expect(sent(site, '/draft/release/')['serials'], ['A2']);
    expect(site.askedFor('/draft/release/').single.headers['x-financee-go-version'], 'v1');
  });
}
