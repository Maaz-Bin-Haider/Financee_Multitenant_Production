/// Receipts, payments and transfers without a page: what is sent, what is
/// asked for first, and the slip.
library;

import 'dart:convert';

import 'package:financee_go/api.dart' show Json;
import 'package:financee_go/deals.dart' show Spot;
import 'package:financee_go/session.dart';
import 'package:financee_go/ties.dart';
import 'package:financee_go/unsaved.dart';
import 'package:financee_go/vouchers.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:intl/date_symbol_data_local.dart';

import 'fakes.dart';
import 'open.dart';

const noor = 'AL NOOR MOBILE', bank = 'HBL BANK';

Opened saved({Object amount = '1250.5000', String note = 'cash\r\nat the shop', int? group}) => (
  document: {
    'receipt_id': 41,
    'receipt_date': '2026-12-20',
    'party_name': noor,
    'amount': amount,
    'description': note,
    'entry_group_id': group,
  },
  version: 'v1',
  ticket: null,
);

Json together([
  List<(int, String, String)> entries = const [(41, '100', 'a'), (42, '200.25', ''), (43, '0.5', 'c\r\nd')],
]) => {
  'kind': 'receipt',
  'entry_date': '2026-12-20',
  'party_name': noor,
  'to_party_name': null,
  'count': entries.length,
  'total': '300.75',
  'version': 'g1',
  'entries': [
    for (final (id, amount, note) in entries) {'entry_id': id, 'amount': amount, 'note': note},
  ],
};

MoneyEntry fresh([Doc doc = Doc.receipt]) => MoneyEntry(doc, day: '2026-12-23');
List<String> asks(MoneyEntry entry) => [for (final need in entry.needs) need.text];

void main() {
  setUpAll(() async {
    await realLetters();
    await initializeDateFormatting('en');
  });

  group('one amount', () {
    test('goes as the fields of the website\'s form', () {
      final entry = fresh()
        ..party = noor
        ..rows.single.amount = '1,250.50'
        ..rows.single.note = 'cash\nat the shop';
      expect(entry.needs, isEmpty);
      expect(entry.data, {
        'action': 'submit',
        'current_id': '',
        'search_name': noor,
        'receipt_date': '2026-12-23',
        'method': 'Cash',
        'amount': '1250.50',
        'description': 'cash\r\nat the shop',
      });
    });

    test('of a transfer names both sides, which are two', () {
      final entry = fresh(Doc.contra)
        ..party = bank
        ..rows.single.amount = '5';
      expect(entry.needs.single.spot, Spot.to);
      entry.to = bank;
      expect(asks(entry), ['From and To party cannot be the same.']);
      entry.to = noor;
      expect(entry.needs, isEmpty);
      expect(
        (entry.data['from_search_name'], entry.data['to_search_name'], entry.data['contra_date']),
        (bank, noor, '2026-12-23'),
      );
      expect(entry.data.containsKey('search_name'), isFalse);
      expect(entry.about, 'From HBL BANK to AL NOOR MOBILE · 5');
    });

    test('must be one, of somebody', () {
      expect(asks(fresh()), [
        'Choose the party first.',
        'Enter an amount greater than zero, with at most two decimals.',
      ]);
      for (final wrong in ['0', '-5', 'five', '1.234', '1250,50']) {
        expect(
          asks(
            fresh()
              ..party = noor
              ..rows.single.amount = wrong,
          ),
          hasLength(1),
          reason: wrong,
        );
      }
    });

    test('that was saved with more decimals goes back as it was, unless it is changed', () {
      final entry = MoneyEntry.edit(Doc.receipt, saved(amount: '10.1234'));
      expect((entry.rows.single.amount, entry.rows.single.problem), ('10.1234', null));
      expect(
        (entry.data['amount'], entry.data['current_id'], entry.data['description']),
        ('10.1234', 41, 'cash\r\nat the shop'),
      );
      entry.rows.single.amount = '10.125';
      expect(entry.rows.single.problem, isNotNull);
      entry.rows.single.amount = '10.12';
      expect(entry.data['amount'], '10.12');
      expect(MoneyEntry.edit(Doc.receipt, saved()).rows.single.amount, '1,250.50');
      expect(MoneyEntry.edit(Doc.receipt, saved(amount: '2500.0000')).data['amount'], '2500.0000');
    });
  });

  group('several amounts', () {
    test('go together, without the ones left empty', () {
      final entry = fresh()..party = noor;
      entry.rows.single.amount = '100';
      entry.addRow();
      entry.addRow()
        ..amount = '0.5'
        ..note = 'c\nd';
      expect((entry.several, entry.total, entry.needs.length), (true, 10050, 0));
      expect(entry.data, {
        'action': 'submit',
        'current_id': '',
        'search_name': noor,
        'receipt_date': '2026-12-23',
        'method': 'Cash',
        'group_version': '',
        'line_id': ['', ''],
        'line_amount': ['100.00', '0.50'],
        'line_note': ['', 'c\r\nd'],
      });
      entry.rows[1].note = 'no amount';
      expect(asks(entry), ['Amount 2: enter an amount greater than zero.']);
    });

    test('of which all but one is empty are one amount', () {
      final entry = fresh()..party = noor;
      entry.addRow().amount = '7';
      expect((entry.several, entry.data['amount'], entry.data.containsKey('line_id')), (false, '7.00', false));
    });

    test('that are changed together say which they are, and which version was seen', () {
      final entry = MoneyEntry.all(Doc.receipt, saved(), together());
      expect(entry.rows.map((row) => row.amount), ['100', '200.25', '0.50']);
      entry.removeRow(entry.rows.first);
      entry.rows.first.amount = '250';
      entry.addRow().amount = '42';
      expect((entry.takenOut, entry.number, entry.version), (1, 41, 'v1'));
      expect(entry.data['line_id'], ['42', '43', '']);
      expect(entry.data['line_amount'], ['250.00', '0.5', '42.00']);
      expect((entry.data['group_version'], entry.data['current_id']), ('g1', 41));
    });

    test('one that was saved and is emptied is not left out by itself', () {
      final entry = MoneyEntry.all(Doc.receipt, saved(), together());
      entry.rows[1].amount = '';
      expect(asks(entry), ['Amount 2: enter an amount greater than zero.']);
    });

    test('one taken off can be brought back to its place', () {
      final entry = MoneyEntry.all(Doc.receipt, saved(), together());
      final undo = entry.removeRow(entry.rows[1]);
      expect(entry.rows.map((row) => row.entry), [41, 43]);
      undo();
      expect(entry.rows.map((row) => row.entry), [41, 42, 43]);
    });
  });

  test('an unfinished one comes back as it was', () {
    final entry = MoneyEntry.all(Doc.receipt, saved(), together())..removeRow;
    entry.rows[1].amount = '7.5';
    final again = MoneyEntry.kept(Doc.receipt, jsonDecode(jsonEncode(entry)) as Json);
    expect(again.data, entry.data);
    expect((again.slot, again.takenOut, again.version), ('receipt change', 0, 'v1'));
    expect((fresh().empty, (fresh()..party = noor).empty, again.empty), (true, false, false));
  });

  group('the slip', () {
    final stage = SignedIn({...signedIn, 'owner': 'x'});

    test('of one', () {
      final made = slip(
        Doc.receipt,
        [noor],
        '2026-12-20',
        [(number: 5, amount: '1250.5', note: 'cash\r\nat home')],
        stage,
      );
      expect(made['title'], 'Receipt Voucher');
      expect((made['module'], made['filename']), ('sale', 'Receipt_Voucher_5.pdf'));
      expect(made['context'], 'Sample Mobile Traders   ·   #5   ·   20 December 2026');
      expect(made['summary'], [
        ['Received from', noor],
        ['Amount', 'PKR\u00a01,250.50'],
      ]);
      expect(made['body'], [
        ['5', 'cash\nat home', '1,250.50'],
      ]);
    });

    test('of several, and of a transfer', () {
      final made = slip(
        Doc.contra,
        [bank, 'A name that is much too long for its box'],
        '2026-12-20',
        [(number: 7, amount: 100, note: ''), (number: 8, amount: '0.5', note: 'b')],
        stage,
      );
      expect((made['module'], made['filename']), ('ledger', 'Transfer_Voucher_7_to_8.pdf'));
      expect((made['summary']! as List).last, ['Total (2)', 'PKR\u00a0100.50']);
      expect(((made['summary']! as List)[1] as List).last, 'A name that is much too lon…');
      expect(made['body'], [
        ['7', '-', '100.00'],
        ['8', 'b', '0.50'],
      ]);
    });
  });

  group('ties', () {
    Json row({Object mine = '0.00', Object limit = '500.00'}) => {'id': 12, 'mine': mine, 'limit': limit};

    test('only those that became another are sent, with what was shown', () {
      final a = Portion(row(mine: '100.00')), b = Portion({...row(), 'id': 13}), c = Portion({...row(), 'id': 14});
      expect((a.typed, b.typed, a.touched), ('100', '', false));
      a.typed = '';
      b.typed = '1,000.5';
      expect((a.other, b.over, c.other), (true, true, false));
      expect(allocationForm([a, b, c], ' wrong invoice '), {
        'document_id': ['12', '13'],
        'initial_12': '100.00',
        'amount_12': '0.00',
        'initial_13': '0.00',
        'amount_13': '1000.50',
        'reason': 'wrong invoice',
      });
    });

    test('what was typed stays over the same amount, and gives way to another', () {
      final one = Portion(row(mine: '100.00'))..typed = '150';
      one.renew(row(mine: '100.00', limit: '120.00'));
      expect((one.typed, one.over), ('150', true));
      one.renew(row(mine: '200.00'));
      expect(one.typed, '200');
    });

    test('a link says which it is, and how it is shared', () {
      final bill = Attached({
        'target': 'bill',
        'bill_id': 7,
        'amount': 70.5,
        'share_method': 'equal',
        'source': 'manual',
      });
      expect((bill.typed, bill.other), ('70.50', false));
      bill.byValue = true;
      expect(bill.change, {'target': 'bill', 'id': 7, 'share_method': 'value', 'amount': '70.50', 'expected': '70.50'});
      bill.typed = '0';
      expect((bill.gone, bill.change['amount']), (true, '0.00'));
      final serial = Attached({'target': 'serial', 'serial': 'A1', 'bill_id': 7, 'amount': 25, 'source': 'manual'});
      serial.typed = '30';
      expect(serial.change, {'target': 'serial', 'serial': 'A1', 'amount': '30.00', 'expected': '25.00'});
    });

    test('an amount is split to the last hundredth', () {
      expect(splitEqually(10000, 3), [3334, 3333, 3333]);
      expect(splitEqually(1, 2), [1, 0]);
      expect(splitEqually(100, 0), isEmpty);
    });
  });
}
