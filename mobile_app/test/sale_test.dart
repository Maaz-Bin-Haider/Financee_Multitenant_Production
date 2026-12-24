/// A sale by its lines: what goes in, what stands in the way, what is sent, and
/// what is kept on the phone.
library;

import 'dart:convert';

import 'package:financee_go/api.dart' show Json;
import 'package:financee_go/carried.dart';
import 'package:financee_go/deals.dart';
import 'package:financee_go/said.dart';
import 'package:financee_go/sale.dart';
import 'package:financee_go/session.dart';
import 'package:financee_go/typed.dart';
import 'package:financee_go/unsaved.dart';
import 'package:flutter/services.dart' show TextEditingValue, TextSelection;
import 'package:flutter_test/flutter_test.dart';

import 'fakes.dart';
import 'open.dart';
import 'sale_shop.dart';

SaleEntry again(Site site, SaleEntry sale, {String stock = 'serial'}) =>
    SaleEntry.kept(site.session, SignedIn(seller(stock: stock)), jsonDecode(jsonEncode(sale.toJson())) as Json);

Future<Carried> listsOf(Site site) async {
  final carried = Carried(site.session, 'sale');
  await carried.ask();
  return carried;
}

String text(Need need) => need.text;

void main() {
  setUpAll(realLetters);

  test('a comma is a thousands mark, never the point of some phones', () {
    for (final typed in ['1250,50', '1,25', '12,50.00', '1,250,5', ',5', '1234567890123', '-5', '1e3']) {
      expect(priceOf(typed).problem, PriceProblem.wrong, reason: typed);
    }
    for (final typed in ['', ' ', '0', '0.00']) {
      expect(priceOf(typed).problem, PriceProblem.missing, reason: typed);
    }
    expect(priceOf('12.345').problem, PriceProblem.decimals);
    expect(priceOf('1,250'), (cents: 125000, problem: null));
    expect(priceOf('999999999999.99').cents, 99999999999999);
    expect([priceSent(125050), priceSent(5), priceSent(700)], ['1250.50', '0.05', '7.00']);
  });

  test('the commas of an amount that stands there go with the first change, and a typed one stays', () {
    TextEditingValue at(String text) => TextEditingValue(
      text: text.replaceFirst('|', ''),
      selection: TextSelection.collapsed(offset: text.indexOf('|')),
    );
    String typed(String before, String after) {
      final TextEditingValue(:text, :selection) = commasGo.formatEditUpdate(at(before), at(after));
      return '${text.substring(0, selection.baseOffset)}|${text.substring(selection.baseOffset)}';
    }

    for (final (before, after, left) in [
      ('5,980|', '5,9801|', '59801|'),
      ('5,980|', '5,98|', '598|'),
      ('1,234,567.50|', '1,234,567.5|', '1234567.5|'),
      ('|5,980', '1|5,980', '1|5980'),
      ('5,9|80', '5,97|80', '597|80'),
      ('5,|980', '5|980', '5|980'),
      ('1,250|', '1,250.|', '1250.|'),
      ('5,980|', '7|', '7|'),
      ('5,980|', '|', '|'),
      // Another mark for the point, typed or pasted, is not taken away.
      ('1,250|', '1,250,|', '1,250,|'),
      ('1250|', '1250,|', '1250,|'),
      ('1250,|', '1250,5|', '1250,5|'),
      ('5,980|', '1250,50|', '1250,50|'),
      ('1,2|', '1,25|', '1,25|'),
      ('1,25|', '1,250|', '1,250|'),
    ]) {
      expect(typed(before, after), left, reason: '$before → $after');
    }
  });

  test('figures typed on a keyboard of the other languages are figures', () {
    expect(
      [priceOf('۱۲۵۰٫۵۰').cents, priceOf('١٬٢٥٠').cents, piecesOf('۱۲'), piecesOf('१२')],
      [125050, 125000, 12, 12],
    );
  });

  group('as the website works it out', () {
    final cases = websiteCases['lines'] as Json;

    test('a quantity', () {
      for (final [typed as String, pieces] in (cases['pieces'] as List).cast<List<dynamic>>()) {
        expect(piecesOf(typed), pieces, reason: typed);
      }
      expect(mostPieces, cases['most']);
    });

    test('the pieces in stock beside a line', () {
      final stock = (cases['stock'] as Json).cast<String, int>();
      for (final one in (cases['hints'] as List).cast<Json>()) {
        final lines = [
          for (final [name as String, pieces as int] in (one['lines'] as List).cast<List<dynamic>>())
            (name: name, pieces: pieces),
        ];
        final said = stockHints(lines, stock, (one['held'] as Json).cast<String, int>());
        expect(
          [
            for (final hint in said) hint == null ? null : {'key': hint.key, 'count': hint.count, 'short': hint.short},
          ],
          one['said'],
          reason: '${one['lines']} ${one['held']}',
        );
      }
    });

    test('typed serials in lines of the PDF', () {
      for (final [note as String, lines] in (cases['notes'] as List).cast<List<dynamic>>()) {
        expect(noteLines(note), lines, reason: note);
      }
    });
  });

  group('the lines of a sale by serial', () {
    late Site site;
    late SaleEntry sale;
    setUp(() {
      site = Site(shop());
      sale = SaleEntry(site.session, Stock.serial, day: '2026-12-22');
    });
    List<String> lines() => [
      for (final line in sale.lines.cast<SerialLine>()) '${line.item} ${line.price}: ${line.serials.join(' ')}',
    ];

    test('each serial goes to the line of its item, and what cannot be sold is left out', () async {
      final said = await sale.add('A1, B1\nX9\nA2\na1');
      expect(said, (text: '3 serials added. Already entered. 1 left out.', tone: Tone.bad));
      expect(lines(), ['PHONE X : A1 A2', 'CASE : B1']);
      expect(sale.leftOut, [(serial: 'X9', why: "Serial 'X9' was sold to OMAR.")]);
      expect(await sale.add('A2'), (text: 'Already entered.', tone: Tone.plain));
      expect(await sale.add('A3'), (text: 'A3 added: PHONE X', tone: Tone.good));
      expect(asked(site, lookup), 2, reason: 'nothing is asked about twice');
    });

    test('a number that looks like one of the system is refused in its own words', () async {
      site.answers[lookup] = {
        'success': true,
        'groups': <Object>[],
        'invalid': [
          {'serial': 'AS-…', 'reason': 'A serial number cannot be AS- and ten digits.'},
        ],
      };
      await sale.add('AS-0000000001');
      expect(sale.leftOut.single.why, 'A serial number cannot be AS- and ten digits.');
    });

    test('of two lines of one item, the one used last takes the next serial', () async {
      await sale.add('A1 \n A2');
      sale.setPrice(sale.lines.first, '100');
      sale.split(sale.lines.first as SerialLine, {'A2'});
      sale.setPrice(sale.lines.last, '90');
      sale.setPrice(sale.lines.first, '110');
      await sale.add('A3');
      expect(lines(), ['PHONE X 110: A1 A3', 'PHONE X 90: A2']);
      expect(sale.total, 31000);
    });

    test('without an answer a serial waits, and stands in the way of a save', () async {
      site.offline = true;
      expect(await sale.add('A1'), (text: 'A1 could not be checked yet.', tone: Tone.warn));
      sale.setParty('AL NOOR MOBILE');
      expect(sale.needs.map(text), ['A1 could not be checked yet.']);
      site.offline = false;
      await sale.check();
      expect(lines(), ['PHONE X : A1']);
      expect(sale.needs.map(text), ['PHONE X: enter a price above zero, or remove the line.']);
    });

    test('a refusal of the whole question says nothing of the serial: it waits', () async {
      site.answers[lookup] = {'success': false, 'message': 'Too many requests.'};
      await sale.add('A1');
      expect((sale.waiting.single, sale.leftOut.length), ('A1', 0));
    });

    test('a line taken off can be put back, without what was scanned again since', () async {
      await sale.add('A1\nA2\nB1');
      final undo = sale.removeLine(sale.lines.first);
      expect(lines(), ['CASE : B1']);
      await sale.add('A2');
      undo();
      expect(lines(), ['PHONE X : A1', 'CASE : B1', 'PHONE X : A2']);
    });

    test('a saved sale goes back as it came, and its own serials need no asking', () async {
      final opened = (document: document(note: 'by hand'), version: 'v1', ticket: null);
      final change = SaleEntry.edit(site.session, Stock.serial, opened)..carried = await listsOf(site);
      expect(change.needs, isEmpty);
      expect(change.data, {
        'action': 'submit',
        'sale_id': 41,
        'party_name': 'AL NOOR MOBILE',
        'sale_date': '2026-12-20',
        'items': [
          {
            'item_name': 'PHONE X',
            'qty': 2,
            'unit_price': '1450.50',
            'serials': ['A1', 'A2'],
          },
        ],
        'description': 'by hand',
        'sale_type': 'credit',
      });
      expect((change.version, asked(site, lookup)), ('v1', 0));
    });

    test('kept on the phone and read again it is the same sale', () async {
      site.answers[lists] = carried(banks: banks, texts: texts);
      sale.carried = await listsOf(site);
      await sale.add('A1\nA2\nB1');
      sale
        ..setCash(true)
        ..setPrice(sale.lines.first, '1,000')
        ..setPrice(sale.lines.last, '50.5')
        ..setNote('by hand')
        ..setPdfNote('Handle with care')
        ..tick(2, true, sale.carried!);
      sale.checkout
        ..method = Method.split
        ..cash = '500'
        ..bank = 'k:20'
        ..receive(true, sale.total);
      final other = again(site, sale)..carried = sale.carried;
      expect(other.data, sale.data);
      expect(other.data['pdf_notes'], {
        'note': 'Handle with care',
        'text_ids': [1, 2],
      });
      expect(other.data['walk_in_payment'], sale.data['walk_in_payment']);
    });

    test('kept by a company that kept its stock in another way, it is no use', () {
      expect(() => again(site, sale, stock: 'quantity'), throwsFormatException);
    });
  });

  group('a cash sale paid through a bank', () {
    late SaleEntry sale;
    setUp(() async {
      final site = Site(shop(given: carried(banks: banks)));
      sale = SaleEntry(site.session, Stock.serial, day: '2026-12-22')..carried = await listsOf(site);
      await sale.add('A1\nA2');
      sale
        ..setCash(true)
        ..setPrice(sale.lines.single, '1000');
    });
    Json? payment() => sale.data['walk_in_payment'] as Json?;

    test('all in cash says nothing of a bank', () {
      expect(sale.needs, isEmpty);
      expect(payment(), null);
      expect((sale.data['party_name'], sale.data['sale_type']), ('Cash Sale', 'cash'));
    });

    test('part by part: the bank gets the rest', () {
      final pay = sale.checkout..method = Method.split;
      expect(sale.needs.map(text), ['Choose a bank and enter valid payment amounts.']);
      pay
        ..cash = '600.25'
        ..bank = 'k:20';
      expect(sale.needs.map(text), ['Confirm receipt of the bank transfer before saving.']);
      pay
        ..receive(true, sale.total)
        ..reference = ' R-1 ';
      expect(sale.needs, isEmpty);
      final sent = payment()!;
      expect(sent.remove('request_key'), hasLength(36));
      expect(sent, {'cash': '600.25', 'bank': '1399.75', 'bank_key': 'k:20', 'confirmed': true, 'reference': 'R-1'});
      expect(payment()!['request_key'], payment()!['request_key'], reason: 'the same however often it is sent');
    });

    test('all of it to the bank, and none where the cash is the whole price', () {
      final pay = sale.checkout
        ..method = Method.bank
        ..bank = 'k:21'
        ..receive(true, sale.total);
      expect((payment()!['cash'], payment()!['bank']), ('0', '2000.00'));
      pay
        ..method = Method.split
        ..cash = '2000';
      expect(sale.needs.map(text), ['Choose a bank and enter valid payment amounts.']);
    });

    test('that the bank has it is said of one amount, and asked again for another', () {
      sale.checkout
        ..method = Method.bank
        ..bank = 'k:21'
        ..receive(true, sale.total);
      sale.setNote('the same amount');
      expect(sale.checkout.received, true);
      sale.setPrice(sale.lines.single, '1100');
      expect(sale.checkout.received, false);
    });

    test('once saved, only what is written on it can change', () async {
      final site = Site(shop(given: carried(texts: texts)));
      final change = SaleEntry.edit(site.session, Stock.serial, (
        document: document(
          party: 'Cash Sale',
          note: 'as it was',
          payments: [
            {'method': 'cash', 'amount': 901},
            {'method': 'bank', 'amount': 2000, 'bank_name': 'HBL BANK', 'reference': 'R-1'},
          ],
          notes: {'note': 'Thank you', 'texts': <Object>[]},
        ),
        version: 'v1',
        ticket: null,
      ))..carried = await listsOf(site);
      change.setNote('in two parts');
      expect(change.data, {
        'action': 'save_payment_note',
        'sale_id': 41,
        'description': 'in two parts',
        'pdf_notes': {'note': 'Thank you', 'text_ids': <int>[]},
      });
    });
  });

  group('the lines of a sale by quantity', () {
    late Site site;
    late SaleEntry sale;
    setUp(() async {
      site = Site(
        shop(
          person: seller(stock: 'quantity'),
          given: carried(items: byQuantity),
        ),
      );
      sale = SaleEntry(site.session, Stock.quantity, day: '2026-12-22')
        ..carried = await listsOf(site)
        ..setParty('AL NOOR MOBILE');
    });
    CountedLine first() => sale.counted.first;

    test('the first line is there to be filled in, and an untouched one is nothing', () {
      expect(sale.lines, hasLength(1));
      expect(sale.needs.map(text), ['Add what is sold before saving.']);
      sale
        ..setItem(first(), 'CHARGER')
        ..addCounted();
      expect(sale.needs.map(text), ['Enter a whole quantity from 1 to 10,000 for CHARGER.']);
      sale.setQuantity(first(), '3');
      expect(sale.needs.map(text), ['CHARGER: enter a price above zero, or remove the line.']);
      sale.setPrice(first(), '90.125');
      expect(sale.needs.map(text), ['CHARGER: a price can have two decimals at most.']);
      sale.setPrice(first(), '90');
      expect(sale.needs, isEmpty);
      expect((sale.total, sale.pieces), (27000, 3));
      expect(sale.data['items'], [
        {'item_name': 'CHARGER', 'qty': 3, 'unit_price': '90.00'},
      ]);
      sale.setQuantity(sale.counted.last, '2');
      expect(sale.needs.map(text), ['Choose an item for every line.']);
      sale.setQuantity(first(), '10001');
      expect(sale.needs.first.text, 'Enter a whole quantity from 1 to 10,000 for CHARGER.');
    });

    test('a typed serial is a note on a piece, and never two pieces\'', () {
      sale
        ..setItem(first(), 'CHARGER')
        ..setQuantity(first(), '3')
        ..setPrice(first(), '90');
      expect(sale.addNotes(first(), ['N1', 'N2', 'N3', 'N4']), 1, reason: 'there is no fourth piece');
      sale.removeNote(first(), 1);
      expect((sale.data['items'] as List).single, containsPair('notes', ['N1', '', 'N3']));
      expect(sale.addNotes(first(), ['n1']), 0, reason: 'into the one that is free');
      expect(sale.needs.map(text), ['The serial "n1" is typed more than once on this sale.']);
      sale.setQuantity(first(), '1');
      expect((sale.data['items'] as List).single, containsPair('notes', ['N1']));
      sale
        ..setQuantity(first(), '3')
        ..removeNote(first(), 1);
      expect(first().shownNotes, ['N1', '', 'N3'], reason: 'what was typed is still there');
    });

    test('the last line taken off leaves an empty one, and comes back in its place', () {
      sale.setItem(first(), 'CHARGER');
      final undo = sale.removeLine(first());
      expect(first().untouched, true);
      undo();
      expect([for (final line in sale.lines) line.item], ['CHARGER']);
    });

    test('a saved one goes back as it came, and holds its own pieces', () {
      final change = SaleEntry.edit(site.session, Stock.quantity, (
        document: document(
          items: [
            {
              'item_name': 'CHARGER',
              'qty': 3,
              'unit_price': 90,
              'notes': ['N1', '', 'N3'],
            },
          ],
        ),
        version: 'v1',
        ticket: null,
      ));
      expect(change.data['items'], [
        {
          'item_name': 'CHARGER',
          'qty': 3,
          'unit_price': '90.00',
          'notes': ['N1', '', 'N3'],
        },
      ]);
      expect(change.held, {'CHARGER': 3});
      expect(again(site, change, stock: 'quantity').held, {'CHARGER': 3});
    });
  });

  test('a company that keeps both: a line by serial and a line by quantity', () async {
    final site = Site(
      shop(
        person: seller(stock: 'mixed'),
        given: carried(items: byQuantity),
      ),
    );
    final sale = SaleEntry(site.session, Stock.mixed, day: '2026-12-22')..setCash(true);
    expect(sale.lines, isEmpty, reason: 'nobody knows yet which kind it is');
    await sale.add('A1');
    final counted = sale.addCounted();
    sale
      ..setPrice(sale.lines.first, '1450')
      ..setItem(counted, 'GLASS')
      ..setQuantity(counted, '4')
      ..setPrice(counted, '25');
    expect(sale.data['items'], [
      {
        'item_name': 'PHONE X',
        'qty': 1,
        'unit_price': '1450.00',
        'serials': ['A1'],
      },
      {'item_name': 'GLASS', 'qty': 4, 'unit_price': '25.00', 'serials': <String>[]},
    ]);
    final change = SaleEntry.edit(site.session, Stock.mixed, (
      document: document(
        items: [
          line(serials: ['A1'], price: 1450),
          {'item_name': 'GLASS', 'qty': 4, 'unit_price': 25, 'serials': <String>[], 'by_quantity': true},
        ],
      ),
      version: 'v1',
      ticket: null,
    ));
    expect(change.data['items'], sale.data['items']);
    expect(change.held, {'GLASS': 4});
  });

  group('what the PDF says beside the sale', () {
    test('a new sale has the texts ticked that every new sale has', () async {
      final site = Site(shop(given: carried(texts: texts)));
      final lists = await listsOf(site),
          sale = SaleEntry(site.session, Stock.serial, day: '2026-12-22')..carried = lists;
      expect(sale.data['pdf_notes'], {
        'note': '',
        'text_ids': [1],
      });
      expect(sale.empty, true);
      sale.tick(1, false, lists);
      expect((sale.data['pdf_notes'] as Json)['text_ids'], isEmpty);
    });

    test('a saved one keeps its texts in the words of then, also those deleted since', () async {
      final site = Site(shop(given: carried(texts: texts))), lists = await listsOf(site);
      final change = SaleEntry.edit(site.session, Stock.serial, (
        document: document(
          notes: {
            'note': 'Thank you',
            'texts': [
              {'text_id': 1, 'title': 'Warranty', 'body': 'Six months.'},
              {'text_id': 9, 'title': 'Old one', 'body': 'Gone.'},
            ],
          },
        ),
        version: 'v1',
        ticket: null,
      ))..carried = lists;
      expect(
        [for (final one in change.textsIn(lists)) one.body],
        ['Six months.', 'Goods sold\nare not taken back.', 'Gone.'],
      );
      expect(change.data['pdf_notes'], {
        'note': 'Thank you',
        'text_ids': [1, 9],
      });
    });
  });

  test('a key is a random UUID', () {
    expect(newKey(), matches(RegExp(r'^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$')));
    expect({for (var i = 0; i < 50; i++) newKey()}, hasLength(50));
  });
}
