/// Pieces that come in, by their lines: a purchase, its shipping and its place,
/// and a load of opening stock.
library;

import 'dart:convert';

import 'package:financee_go/api.dart' show Json;
import 'package:financee_go/carried.dart';
import 'package:financee_go/intake.dart';
import 'package:financee_go/said.dart';
import 'package:financee_go/session.dart';
import 'package:financee_go/shipping.dart';
import 'package:financee_go/unsaved.dart';
import 'package:flutter_test/flutter_test.dart';

import 'fakes.dart';
import 'open.dart';
import 'sale_shop.dart' show asked;
import 'stock_shop.dart';

const day = '2026-12-22';
final _sees = SignedIn(keeper());

Future<IntakeEntry> entering(Site site, Doc doc, {Stock stock = Stock.serial}) async =>
    withLists(site, IntakeEntry(site.session, doc, stock, day: day));

Future<IntakeEntry> withLists(Site site, IntakeEntry entry) async {
  entry.carried = Carried(site.session, entry.doc.key);
  await entry.carried!.ask();
  return entry;
}

IntakeEntry again(Site site, IntakeEntry entry, {String stock = 'serial'}) => IntakeEntry.kept(
  site.session,
  SignedIn(keeper(stock: stock)),
  entry.doc,
  jsonDecode(jsonEncode(entry.toJson())) as Json,
);

/// Two pieces of the phone at 450.50, from Prime.
Future<IntakeLine> two(IntakeEntry entry) async {
  entry.setParty('PRIME WHOLESALE');
  final line = entry.lines.first;
  entry.setItem(line, 'PHONE X', counted: false);
  line.price = '450.50';
  await line.add('P1\nP2');
  return line;
}

Json shippedBy(Json payer, {Object total = 25, String voucher = 'payment', Json? rates, List<Json>? lines}) => {
  'rates': rates ?? {'P1': 12.5, 'P2': 12.5},
  'line_rates': ?lines,
  'total': total,
  'paid_from': payer,
  'shipping_party': 'TRANSPORT',
  'voucher': {'kind': voucher, 'reference_no': 'PMT-26'},
};

List<String> wants(IntakeEntry entry) => [for (final need in entry.needs) need.text];

void main() {
  setUpAll(realLetters);

  group('a purchase by serial', () {
    late Site site;
    late IntakeEntry entry;
    setUp(() async {
      site = Site(stockShop());
      entry = await entering(site, Doc.purchase);
    });

    test('a new serial comes in, one in stock does not, and one that was here before is marked', () async {
      final line = entry.lines.first;
      entry.setItem(line, 'PHONE X', counted: false);
      expect(await line.add('P1, OLD2\nIN3\nAS-0000000012\np1'), (
        text: '2 serials added. Already entered. 2 left out.',
        tone: Tone.bad,
      ));
      expect([for (final one in line.bought) (one.serial, one.before)], [('P1', false), ('OLD2', true)]);
      expect(line.leftOut, [
        (serial: 'IN3', why: "The Serial 'IN3' already exists in stock!"),
        (
          serial: 'AS-0000000012',
          why: 'A serial number cannot be AS- and ten digits: those numbers are kept for the system.',
        ),
      ]);
    });

    test('a serial of another line is entered already', () async {
      await two(entry);
      final next = entry.blank();
      entry.setItem(next, 'CHARGER', counted: false);
      expect(await next.add('p1'), (text: 'Already entered.', tone: Tone.plain));
      expect(asked(site, purchased), 1);
    });

    test('a refusal of the whole question says nothing of a serial: it waits', () async {
      site.answers[purchased] = 400;
      final line = entry.lines.first;
      entry.setItem(line, 'PHONE X', counted: false);
      expect((await line.add('P1')).tone, Tone.warn);
      expect((line.waiting.length, line.leftOut.length, line.bought.length), (1, 0, 0));
      expect(wants(entry), contains('P1 could not be checked yet.'));
    });

    test('is sent as the website sends it', () async {
      (await two(entry)).bought.last.comment = 'Scratched';
      entry.setNote(' by hand ');
      expect(wants(entry), isEmpty);
      expect((entry.pieces, entry.total), (2, 90100));
      expect(entry.data, {
        'action': 'submit',
        'purchase_id': null,
        'party_name': 'PRIME WHOLESALE',
        'purchase_date': day,
        'description': 'by hand',
        'purchase_type': 'credit',
        'items': [
          {
            'item_name': 'PHONE X',
            'qty': 2,
            'unit_price': '450.50',
            'serials': [
              {'serial': 'P1', 'comment': 'All Ok'},
              {'serial': 'P2', 'comment': 'Scratched'},
            ],
          },
        ],
      });
      entry.setCash(true);
      expect((entry.data['party_name'], entry.data['purchase_type']), ('Cash Purchase', 'cash'));
    });

    test('what is missing, line by line', () {
      expect(wants(entry), ['Please enter a vendor / party name.', 'Add at least one item with serials.']);
      entry.setCash(true);
      final line = entry.lines.first..price = '12.345';
      expect(wants(entry), ['Choose an item for every line.']);
      entry.setItem(line, 'PHONE X', counted: false);
      expect(wants(entry), ['PHONE X: a price can have two decimals at most.', 'Add the serials of PHONE X.']);
      line.price = '0';
      expect(wants(entry).first, 'PHONE X: enter a price above zero, or remove the line.');
    });

    test('one line waits for its item before there is another, and one taken off comes back in its place', () async {
      final first = await two(entry), next = entry.blank();
      expect(entry.blank(), same(next));
      entry.setItem(next, 'CHARGER', counted: false);
      await next.add('C1');
      final back = entry.removeLine(first);
      await next.add('P2');
      back();
      expect(
        [for (final line in entry.lines) '${line.item}: ${line.placed.join(' ')}'],
        ['PHONE X: P1', 'CHARGER: C1 P2'],
      );
      entry
        ..removeLine(first)
        ..removeLine(next);
      expect(entry.lines.single.untouched, true);
    });

    test('a saved one goes back as it came, with its own number, and none of its serials is asked about', () async {
      final opened = (document: bill(note: 'was'), version: 'v1', ticket: null);
      final saved = await withLists(
        site,
        IntakeEntry.edit(site.session, Stock.serial, opened, (shipped: null, where: null)),
      );
      expect(saved.data, {
        'action': 'submit',
        'purchase_id': 7,
        'party_name': 'PRIME WHOLESALE',
        'purchase_date': '2026-12-20',
        'description': 'was',
        'purchase_type': 'credit',
        'items': [
          {
            'item_name': 'PHONE X',
            'qty': 2,
            'unit_price': '450.50',
            'serials': [
              {'serial': 'P1', 'comment': 'All Ok'},
              {'serial': 'P2', 'comment': 'Scratched'},
            ],
          },
        ],
      });
      expect(asked(site, purchased), 0);
      await saved.lines.first.add('P3');
      expect(jsonDecode(site.askedFor(purchased).single.body), {
        'serials': ['P3'],
        'purchase_id': 7,
      });
    });

    test('kept on the phone and read again it is the same purchase', () async {
      final line = await two(entry);
      line
        ..rate = '3'
        ..bought.first.comment = 'Box open'
        ..waiting.add('P9');
      entry
        ..payer = const Payer(Paying.party, 'HBL BANK')
        ..site = 2
        ..key = 'k';
      final read = again(site, entry)..carried = entry.carried;
      expect(jsonEncode(read.toJson()), jsonEncode(entry.toJson()));
      expect((read.lines.first.bought.first.comment, read.payer!.party, read.site), ('Box open', 'HBL BANK', 2));
      expect(() => again(site, entry, stock: 'quantity'), throwsFormatException);
    });
  });

  group('a purchase by quantity', () {
    test('has no serials in it', () async {
      final site = Site(stockShop(person: keeper(stock: 'quantity')));
      final entry = await entering(site, Doc.purchase, stock: Stock.quantity);
      expect(wants(entry).last, 'Add at least one item with a quantity.');
      final line = entry.lines.first;
      entry
        ..setCash(true)
        ..setItem(line, 'CHARGER', counted: true);
      line
        ..price = '300'
        ..quantity = '10001';
      expect(wants(entry), ['Enter a whole quantity from 1 to 10,000 for CHARGER.']);
      line.quantity = '12';
      expect(entry.data['items'], [
        {'item_name': 'CHARGER', 'qty': 12, 'unit_price': '300.00'},
      ]);
      expect((entry.pieces, entry.total), (12, 360000));
    });

    test('a company that keeps both sends an empty list of serials with a quantity', () async {
      final site = Site(stockShop());
      final entry = await entering(site, Doc.purchase, stock: Stock.mixed);
      await two(entry);
      final line = entry.blank();
      entry.setItem(line, 'CHARGER', counted: true);
      line
        ..price = '300'
        ..quantity = '4';
      final [phone as Json, charger as Json] = entry.data['items'] as List;
      expect(phone['serials'], hasLength(2));
      expect(charger, {'item_name': 'CHARGER', 'qty': 4, 'unit_price': '300.00', 'serials': <Object>[]});
    });

    test('of a saved one each line says how its item is kept', () {
      final rows = [
        came(),
        {'item_name': 'CHARGER', 'qty': 4, 'unit_price': 300, 'by_quantity': true, 'serials': <Object>[]},
      ];
      final entry = IntakeEntry.edit(
        Site(const {}).session,
        Stock.mixed,
        (document: bill(items: rows), version: 'v1', ticket: null),
        (shipped: null, where: null),
      );
      expect([for (final line in entry.lines) (line.counted, line.pieces)], [(false, 2), (true, 4)]);
    });
  });

  group('shipping on a purchase', () {
    late Site site;
    Future<IntakeEntry> withShipping(Json ways) async {
      site = Site(stockShop(given: buying(shipping: ways)));
      return entering(site, Doc.purchase);
    }

    Shipping of(IntakeEntry entry) => entry.shippingIn(entry.carried)!;

    test('is so much for each piece, and says who loses it', () async {
      final entry = await withShipping(shippingBy());
      final line = await two(entry);
      expect((of(entry).change, of(entry).said), (ShippingChange.none, ''));
      expect(entry.data['shipping'], {
        'paid_from': {'kind': 'cash'},
      });
      line.rate = '12.5';
      expect((of(entry).total, of(entry).change), (2500, ShippingChange.fresh));
      expect(of(entry).said, 'Shipping 25 will be taken from Cash. Posts to TRANSPORT.');
      expect(((entry.data['items'] as List).single as Json)['shipping'], '12.50');
      expect(entry.total, 90100, reason: 'it is no part of the bill');
      entry.payer = const Payer(Paying.party, 'hbl bank');
      expect(of(entry).said, 'Shipping 25 will be taken from hbl bank. Posts to TRANSPORT.');
      entry.payer = const Payer(Paying.vendor);
      expect(of(entry).said, 'Shipping 25 will be added to what you owe PRIME WHOLESALE. Posts to TRANSPORT.');
      expect(entry.data['shipping'], {
        'paid_from': {'kind': 'vendor'},
      });
    });

    test('needs someone who pays it, and a figure', () async {
      final entry = await withShipping(shippingBy(kind: 'party'));
      final line = await two(entry);
      expect(wants(entry), isEmpty, reason: 'there is none yet');
      line.rate = '12.5';
      expect(wants(entry), ['Choose who pays the shipping.']);
      entry
        ..payer = const Payer(Paying.vendor)
        ..setParty('');
      expect(wants(entry).last, 'Choose the vendor first, or another account for "Paid from".');
      line.rate = '1.234';
      expect(wants(entry).last, 'Enter shipping per piece as zero or more, with at most two decimals.');
    });

    test('a cash purchase has no vendor to owe: cash pays, or a bank for who may not touch it', () async {
      final entry = await withShipping(shippingBy(kind: 'vendor'));
      expect(of(entry).payer.kind, Paying.vendor);
      entry.setCash(true);
      expect(of(entry).payer.kind, Paying.cash);
      final other = await withShipping(shippingBy(kind: 'vendor', cash: false));
      other.setCash(true);
      expect(of(other).payer.sent, {'kind': 'party', 'party': 'HBL BANK'});
    });

    test('of a saved bill stands on its lines, and says what a change does', () async {
      final ways = shippingBy();
      site = Site(stockShop(given: buying(shipping: ways)));
      final shipped = Shipped(shippedBy({'kind': 'cash', 'party': null}));
      final entry = await withLists(
        site,
        IntakeEntry.edit(
          site.session,
          Stock.serial,
          (document: bill(), version: 'v1', ticket: null),
          (shipped: shipped, where: null),
        ),
      );
      expect((entry.lines.single.rate, of(entry).change), ('12.50', ShippingChange.none));
      expect(of(entry).said, 'Shipping 25 was taken from Cash.');
      entry.lines.single.rate = '20';
      expect(of(entry).change, ShippingChange.changed);
      expect(of(entry).said, 'Shipping 40 will be taken from Cash. Posts to TRANSPORT.');
      entry.lines.single.rate = '';
      expect(of(entry).change, ShippingChange.removed);
      expect(of(entry).said, 'The shipping on this bill will be removed, and its voucher with it.');
      entry.lines.single.rate = '12.50';
      entry.payer = const Payer(Paying.party, 'HBL BANK');
      expect(of(entry).change, ShippingChange.changed);
    });

    test('of an item by quantity stands at its place among the lines', () {
      final shipped = Shipped(
        shippedBy(
          {'kind': 'vendor', 'party': null},
          rates: {},
          lines: [
            {'item_name': 'charger', 'rate': '3.00'},
            {'item_name': 'CABLE', 'rate': '1.50'},
          ],
        ),
      );
      String rate(String item, int at) => shipped.rateOf(item: item, at: at, serials: const []);
      expect([rate('CHARGER', 0), rate('CABLE', 1), rate('CABLE', 0), rate('CABLE', 2)], ['3', '1.50', '', '']);
    });

    test('is locked for who may not change its voucher', () {
      final paid = Shipped(shippedBy({'kind': 'cash'}));
      final banked = Shipped(shippedBy({'kind': 'party', 'party': 'HBL BANK'}, voucher: 'contra'));
      final all = ShippingWays.of(shippingBy()), none = ShippingWays.of(shippingBy(cash: false, bank: false));
      expect([paid.lockedFor(all), banked.lockedFor(all)], [false, false]);
      expect([paid.lockedFor(none), banked.lockedFor(none)], [true, true]);
    });

    test('stands under the total of the PDF', () {
      final ways = ShippingWays.of(shippingBy());
      Json? paper(Json payer) => Shipping.of(
        Shipped(shippedBy(payer, total: '1250.05')),
        ways: ways,
        vendor: 'PRIME WHOLESALE',
      ).paper('AED');
      expect(paper({'kind': 'cash'}), {
        'text': 'Shipping, paid from Cash:  AED 1,250.05',
        'note': 'Shipping is not part of the invoice amount.',
      });
      expect(paper({'kind': 'vendor'})!['text'], 'Shipping, owed to PRIME WHOLESALE:  AED 1,250.05');
    });
  });

  group('the place of a purchase', () {
    test('is the usual one until another is chosen, and stays while a piece was sent on', () async {
      final site = Site(stockShop(given: buying(location: shops)));
      final entry = await entering(site, Doc.purchase);
      expect(entry.data['location_id'], 1);
      entry.site = 2;
      expect(entry.data['location_id'], 2);
      IntakeEntry edit(Json where) => IntakeEntry.edit(
        site.session,
        Stock.serial,
        (document: bill(), version: 'v1', ticket: null),
        (shipped: null, where: where),
      )..carried = entry.carried;
      expect(edit({'location_id': 5, 'location': 'Closed Shop', 'locked_by': null}).data['location_id'], 5);
      expect(edit({'location_id': 1, 'locked_by': 'P1'}).data, isNot(contains('location_id')));
    });
  });

  group('opening stock', () {
    test('may have cost nothing when that is typed, and needs no vendor', () async {
      final site = Site(
        stockShop(
          given: buying(location: shops, shipping: shippingBy()),
        ),
      );
      final entry = await entering(site, Doc.openingStock);
      final line = entry.lines.first;
      entry.setItem(line, 'PHONE X', counted: false);
      await line.add('P1');
      expect((asked(site, loaded), asked(site, purchased)), (1, 0));
      expect(wants(entry), ['PHONE X: enter a cost of zero or more, or remove the line.']);
      line.price = '0';
      expect(wants(entry), isEmpty);
      expect(entry.data, {
        'as_of_date': day,
        'vendor_name': null,
        'items': [
          {
            'item_name': 'PHONE X',
            'unit_price': '0.00',
            'serials': [
              {'serial': 'P1', 'comment': 'All Ok'},
            ],
          },
        ],
        'location_id': 1,
      });
      expect(entry.shippingIn(entry.carried), null, reason: 'that is for bills');
    });
  });

  test('the PDF of a purchase is given what the website gives it', () {
    final paper = purchasePaper(
      bill(
        items: [
          came(),
          came(item: 'CHARGER', qty: 3, price: 300),
        ],
      ),
      null,
      _sees,
    );
    expect(paper['filename'], 'Purchase_Invoice_7.pdf');
    final [script, function, given] = paper['drawn']! as List;
    expect((script, function), ('PurchaseInvoicePdf', 'build'));
    expect((given as List).single, {
      'id': '7',
      'date': '2026-12-20',
      'vendor': 'PRIME WHOLESALE',
      'currency': 'PKR',
      'total': '1801.00',
      'quantity': '5',
      'items': [
        {
          'no': 1,
          'name': 'PHONE X',
          'price': 450.5,
          'qty': 2,
          'subtotal': 901.0,
          'serials': [
            {'sn': 'P1', 'cmt': 'All Ok'},
            {'sn': 'P2', 'cmt': 'Scratched'},
          ],
        },
        {'no': 2, 'name': 'CHARGER', 'price': 300.0, 'qty': 3, 'subtotal': 900.0, 'serials': <Object>[]},
      ],
      'shipping': null,
    });
  });
}
