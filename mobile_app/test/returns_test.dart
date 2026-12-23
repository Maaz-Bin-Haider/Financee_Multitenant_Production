/// A return from a customer or to a vendor: its serials, its lines of an
/// invoice, how money goes back, and what is sent.
library;

import 'dart:convert';

import 'package:financee_go/api.dart' show Json, NoAnswer;
import 'package:financee_go/language.dart' show ltr;
import 'package:financee_go/returns.dart';
import 'package:financee_go/said.dart';
import 'package:financee_go/session.dart';
import 'package:financee_go/typed.dart';
import 'package:financee_go/unsaved.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;

import 'fakes.dart';
import 'open.dart';
import 'sale_shop.dart' show asked, sent;
import 'stock_shop.dart';

const day = '2026-12-22';

ReturnEntry begin(Site site, Doc doc, [Stock stock = Stock.serial]) => ReturnEntry(site.session, doc, stock, day: day);

ReturnEntry change(Site site, Doc doc, Json document, [Stock stock = Stock.serial]) =>
    ReturnEntry.edit(site.session, doc, stock, (document: document, version: 'v1', ticket: null));

ReturnEntry again(Site site, ReturnEntry entry) => ReturnEntry.kept(
  site.session,
  SignedIn(keeper(stock: entry.stock.name)),
  entry.doc,
  jsonDecode(jsonEncode(entry.toJson())) as Json,
);

List<String> wants(ReturnEntry entry) => [for (final need in entry.needs) need.text];

/// A line by quantity, chosen by its place among the choices.
Future<BackLine> choose(ReturnEntry entry, int which, String quantity) async {
  final line = entry.addLine();
  entry
    ..choose(line, entry.choices![which])
    ..setQuantity(line, quantity);
  return line;
}

/// Lets what was asked on the way be answered.
Future<void> soon() => Future<void>.delayed(const Duration(milliseconds: 5));

void main() {
  setUpAll(realLetters);

  group('by serial', () {
    late Site site;
    setUp(() => site = Site(stockShop()));

    test('each serial comes back at what it was sold for; the others say why not', () async {
      final entry = begin(site, Doc.saleReturn)..setParty('AL NOOR MOBILE');
      expect(await entry.add('A1\nB1\nX9\nX8\nA2'), (text: '3 serials added. 2 left out.', tone: Tone.bad));
      expect(entry.byItem, {
        'PHONE X': ['A1', 'A2'],
        'CASE': ['B1'],
      });
      expect(
        {for (final one in entry.leftOut) one.why},
        {"The Serial 'X9' already exists in stock!", '${ltr('X8')}: Nobody bought this one.'},
      );
      expect((entry.pieces, entry.total), (3, 145050 * 2 + 9999));
      expect(entry.data, {
        'action': 'submit',
        'return_id': '',
        'party_name': 'AL NOOR MOBILE',
        'return_date': day,
        'description': '',
        'serials': entry.back.keys.toList(),
      });
      expect(asked(site, '/saleReturn/lookup/A1/'), 1);
      expect(asked(site, '/purchaseReturn/lookup/A1/'), 0);
    });

    test('a long list is asked about four at a time', () async {
      var now = 0, most = 0;
      for (var n = 0; n < 20; n++) {
        site.answers['/saleReturn/lookup/L$n/'] = (http.Request _) async {
          most = ++now > most ? now : most;
          await Future<void>.delayed(const Duration(milliseconds: 2));
          now--;
          return {'success': true, 'item_name': 'PHONE X', 'item_price': 10};
        };
      }
      final entry = begin(site, Doc.saleReturn);
      await entry.add([for (var n = 0; n < 20; n++) 'L$n'].join('\n'));
      expect((entry.back.length, most), (20, 4));
    });

    test('without a connection they wait, and not every one is tried', () async {
      final entry = begin(site, Doc.saleReturn);
      site.offline = true;
      expect((await entry.add([for (var n = 0; n < 30; n++) 'A$n'].join('\n'))).tone, Tone.warn);
      expect((entry.waiting.length, site.asked.length <= 4), (30, true));
      expect(wants(entry), contains('A29 could not be checked yet.'));
      site.offline = false;
      entry.remove('A0');
      await entry.check();
      expect(entry.back.keys, ['A1', 'A2']);
    });

    test('what is missing', () {
      expect(wants(begin(site, Doc.saleReturn)), ['Enter a customer name first.', 'Enter at least one serial number.']);
      expect(wants(begin(site, Doc.purchaseReturn)).first, 'Enter a party name first.');
    });

    test('of a saved one its own serials need no asking, also when they are entered again', () async {
      final entry = change(site, Doc.purchaseReturn, returned(Doc.purchaseReturn));
      expect((entry.party, entry.day, entry.pieces, entry.total), ('PRIME WHOLESALE', '2026-12-20', 2, 290100));
      entry.remove('A1');
      expect((await entry.add('A1')).tone, Tone.good);
      expect(site.asked, isEmpty);
      expect(entry.data, {
        'action': 'submit',
        'return_id': 9,
        'party_name': 'PRIME WHOLESALE',
        'return_date': '2026-12-20',
        'description': '',
        'serials': ['A2', 'A1'],
      });
    });

    test('an item taken off comes back, without what was entered again since', () async {
      final entry = begin(site, Doc.saleReturn);
      await entry.add('A1\nA2\nB1');
      final back = entry.removeItem('PHONE X');
      expect(entry.back.keys, ['B1']);
      await entry.add('A2');
      back();
      expect(entry.back.keys, unorderedEquals(['B1', 'A2', 'A1']));
    });

    test('kept on the phone and read again it is the same return', () async {
      final entry = change(site, Doc.saleReturn, returned(Doc.saleReturn));
      await entry.add('B1');
      entry
        ..setNote('torn box')
        ..waiting.add('A7')
        ..key = 'k';
      expect(jsonEncode(again(site, entry).toJson()), jsonEncode(entry.toJson()));
    });
  });

  group('by quantity', () {
    late Site site;
    setUp(() => site = Site(stockShop(person: keeper(stock: 'quantity'))));

    test('what can come back is asked once for each party', () async {
      final entry = begin(site, Doc.saleReturn, Stock.quantity);
      expect(wants(entry).last, 'Add at least one line with an invoice, an item and a quantity.');
      entry.setParty('AL NOOR MOBILE');
      await soon();
      expect(sent(site, Doc.saleReturn.save), {
        'action': 'returnable',
        'party_name': 'AL NOOR MOBILE',
        'return_id': '',
      });
      await entry.askChoices();
      expect(asked(site, Doc.saleReturn.save), 1);
      expect([for (final one in entry.entries) one.name], ['Invoice #41 · CHARGER', 'Invoice #40 · CABLE']);
      await choose(entry, 0, '3');
      expect((entry.pieces, entry.total), (3, 90000));
      expect(wants(entry), isEmpty);
      expect(entry.data, {
        'action': 'submit',
        'return_id': '',
        'party_name': 'AL NOOR MOBILE',
        'return_date': day,
        'description': '',
        'lines': [
          {'invoice_id': 41, 'item_name': 'CHARGER', 'qty': 3},
        ],
      });
    });

    test("another party's invoices are not kept", () async {
      final entry = begin(site, Doc.saleReturn, Stock.quantity)..setParty('AL NOOR MOBILE');
      await soon();
      final line = await choose(entry, 0, '3');
      entry.setParty('FALCON MOBILES');
      expect((line.document, line.quantity, entry.choices), (null, '3', null));
      expect(wants(entry), ['Choose a sale invoice and item for every line.']);
    });

    test('a late answer about a party that was left says nothing', () async {
      final entry = begin(site, Doc.saleReturn, Stock.quantity)..setParty('AL NOOR MOBILE');
      final late = entry.askChoices();
      entry.setCash(true);
      await late;
      await soon();
      expect(
        [for (final sent in site.askedFor(Doc.saleReturn.save)) (jsonDecode(sent.body) as Json)['party_name']],
        ['AL NOOR MOBILE', 'Cash Sale'],
      );
      expect(entry.choices, hasLength(2));
    });

    test('an answer that did not come is said, and asked for again', () async {
      site.offline = true;
      final entry = begin(site, Doc.saleReturn, Stock.quantity)..setParty('AL NOOR MOBILE');
      await soon();
      expect((entry.choicesFailed, entry.choices), (true, null));
      site.offline = false;
      await entry.askChoices(again: true);
      expect((entry.choicesFailed, entry.choices!.length), (false, 2));
    });

    test('to a vendor they are bills', () async {
      final entry = begin(site, Doc.purchaseReturn, Stock.quantity)..setParty('PRIME WHOLESALE');
      await soon();
      final line = await choose(entry, 1, '');
      expect(choiceText(entry.doc, 40, 'CABLE'), 'Bill #40 · CABLE');
      expect(wants(entry), ['Enter a whole quantity from 1 to 10,000 for CABLE.']);
      entry.setQuantity(line, '1');
      expect(entry.data['lines'], [
        {'bill_id': 40, 'item_name': 'CABLE', 'qty': 1},
      ]);
    });

    test('of a saved one the amount stands while its quantity does', () {
      final entry = change(
        site,
        Doc.saleReturn,
        returned(
          Doc.saleReturn,
          serials: const {},
          lines: [
            {'invoice_id': 41, 'item_name': 'CHARGER', 'qty': 3, 'unit_price': null, 'amount': 300.25},
          ],
        ),
        Stock.quantity,
      );
      expect(entry.total, 30025);
      entry.setQuantity(entry.lines.single, '2');
      expect(entry.total, 0);
      expect(jsonEncode(again(site, entry).toJson()), jsonEncode(entry.toJson()));
    });
  });

  group('as the website works it out', () {
    final cases = websiteCases['returns'] as Json;

    test('what can come back beside a line', () {
      final left = {
        for (final one in (cases['choices'] as List).cast<Json>())
          '${one['number']} ${one['item_name']}': one['returnable'] as int,
      };
      for (final one in (cases['hints'] as List).cast<Json>()) {
        final said = returnHints([
          for (final [number as int?, item as String, quantity as String]
              in (one['lines'] as List).cast<List<dynamic>>())
            (document: number, item: item, pieces: piecesOf(quantity)),
        ], left);
        expect(
          [
            for (final hint in said) hint == null ? null : {'key': hint.key, 'count': hint.count, 'short': hint.short},
          ],
          one['said'],
          reason: '${one['lines']}',
        );
      }
    });

    test('what a line comes to', () {
      int? hundredths(Object? amount) => amount == null ? null : ((amount as num) * 100).round();
      for (final one in (cases['amounts'] as List).cast<Json>()) {
        final line = BackLine(
          document: 1,
          item: 'CHARGER',
          quantity: one['qty'] as String,
          cents: hundredths(one['price']),
          savedPieces: one['savedQty'] as int?,
          savedAmount: hundredths(one['savedAmount']),
        );
        expect(line.amount, one['cents'], reason: '$one');
      }
    });
  });

  group('money that goes back', () {
    test('a cash customer: the server says how much through the bank', () async {
      final site = Site(stockShop());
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
              {'method': 'cash', 'bank_name': null, 'remaining': '450.50'},
              {'method': 'bank', 'bank_name': 'HBL BANK', 'remaining': '1000.00'},
            ],
          },
        },
      );
      final entry = begin(site, Doc.saleReturn)..setCash(true);
      await entry.add('A1');
      expect((entry.asksRefund, entry.asksReleases), (true, false));
      final refund = (await entry.askRefund()).refund!;
      expect(sent(site, Doc.saleReturn.save), {
        'action': 'refund_preview',
        'return_date': day,
        'serials': ['A1'],
      });
      expect((refund.sale, refund.total, refund.cash, refund.bank), (41, 145050, 45050, 100000));
      expect(refund.banks, ['HBL BANK']);
      entry.refund = refund.sent(bankSent: true, reference: ' R-1 ');
      expect(entry.data['walk_in_refund'], {
        'sale_id': 41,
        'cash': '450.50',
        'bank': '1000.00',
        'bank_sent': true,
        'reference': 'R-1',
      });
    });

    test('nobody is asked where all of it is cash; a refusal is told, and silence is no answer', () async {
      final site = Site(stockShop());
      final entry = begin(site, Doc.saleReturn)..setCash(true);
      await entry.add('A1');
      expect(await entry.askRefund(), (refund: null, refused: null));
      site.answers[Doc.saleReturn.save] = returning(
        Doc.saleReturn,
        refund: {'success': false, 'message': 'These pieces were sold on two invoices.'},
      );
      expect((await entry.askRefund()).refused, 'These pieces were sold on two invoices.');
      site.offline = true;
      expect(entry.askRefund(), throwsA(isA<NoAnswer>()));
    });

    test('once paid back through a bank, only its note can change', () async {
      final site = Site(stockShop());
      final entry = change(
        site,
        Doc.saleReturn,
        returned(
          Doc.saleReturn,
          party: 'Cash Sale',
          refunds: [
            {'method': 'cash', 'amount': 901},
            {'method': 'bank', 'bank_name': 'HBL BANK', 'reference': 'R-1', 'amount': 2000},
          ],
        ),
      )..setNote('paid back');
      expect((entry.cash, entry.asksRefund, entry.asksReleases, entry.needs.length), (true, false, false, 0));
      expect(entry.data, {'action': 'save_payment_note', 'return_id': 9, 'description': 'paid back'});
    });

    test('payments that are set free, or why it cannot be said', () async {
      final site = Site(stockShop());
      final entry = begin(site, Doc.purchaseReturn)..setParty('PRIME WHOLESALE');
      await entry.add('A1');
      site.answers[released('purchase')] = {
        'releases': [
          {'voucher_kind': 'payment', 'voucher': 12, 'amount': 500, 'document': 7},
        ],
      };
      expect((await entry.askReleases()).releases.single['voucher'], 12);
      expect(sent(site, released('purchase')), {
        'serials': ['A1'],
        'return_id': null,
      });
      site.answers[released('purchase')] = {'ok': false, 'error': 'A piece of this return is in no bill.'};
      expect((await entry.askReleases()).refused, 'A piece of this return is in no bill.');
    });
  });

  test('a company that keeps both: serials and a line of an invoice in one return', () async {
    final site = Site(stockShop(person: keeper(stock: 'mixed')));
    final entry = begin(site, Doc.saleReturn, Stock.mixed)..setParty('AL NOOR MOBILE');
    await soon();
    await entry.add('A1');
    expect(entry.data, isNot(contains('lines')));
    await choose(entry, 1, '2');
    expect(entry.data['serials'], ['A1']);
    expect(entry.data['lines'], [
      {'invoice_id': 40, 'item_name': 'CABLE', 'qty': 2},
    ]);
    expect((entry.pieces, entry.total), (3, 145050), reason: 'the cables were sold at several prices');
  });

  test('the PDF of a return is given what its page says', () {
    final document = returned(
      Doc.saleReturn,
      serials: const {'A1': 1450.5, 'A2': 0},
      lines: [
        {'invoice_id': 41, 'item_name': 'CHARGER', 'qty': 3, 'unit_price': 300, 'amount': 900},
      ],
      refunds: [
        {'method': 'bank', 'bank_name': 'HBL BANK', 'reference': 'R-1', 'amount': 2000},
      ],
    );
    final paper = returnPaper(Doc.saleReturn, document, SignedIn(keeper(stock: 'mixed')));
    expect(paper['filename'], 'SaleReturn_9.pdf');
    final [script, _, given] = paper['drawn']! as List;
    expect(script, 'FinanceeReturnPdf');
    expect((given as List).single, {
      'side': 'sale',
      'number': 9,
      'party': 'AL NOOR MOBILE',
      'date': '2026-12-20',
      'currency': 'PKR',
      'pieces': 5,
      'total': '2350.50',
      'serials': [
        {'serial': 'A1', 'item': 'PHONE X', 'price': '1450.5'},
        {'serial': 'A2', 'item': 'PHONE X', 'price': ''},
      ],
      'lines': [
        {'number': 41, 'item': 'CHARGER', 'qty': 3, 'amount': '900.00'},
      ],
      'refunds': [
        {'to': 'HBL BANK', 'amount': '2000.00'},
      ],
      'words': {
        'total': 'Total Quantity:',
        'document': 'Invoice',
        'item': 'Item',
        'qty': 'Qty',
        'amount': 'Amount',
        'refund': 'Refund breakdown',
      },
    });
  });
}
