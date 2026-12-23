// The stock reports and the Stock Transfers: what their files hold is what the
// website's own scripts make of the same answers (tool/website_cases.js writes
// website_cases.json), and how their rows are read for the screen.
import 'package:financee_go/api.dart';
import 'package:financee_go/phone.dart' show Format;
import 'package:financee_go/reports.dart' show plain;
import 'package:financee_go/stock_reports.dart';
import 'package:financee_go/transfers_report.dart';
import 'package:financee_go/unsaved.dart' show Doc;
import 'package:flutter_test/flutter_test.dart';
import 'package:intl/date_symbol_data_local.dart';

import 'beside_website.dart';
import 'open.dart';

final Json stock = websiteCases['stock'] as Json;

StockTold told(Json one) => StockTold.of(
  (
    report: StockReport.values.firstWhere((report) => report.address == one['report']),
    what: '${one['what'] ?? ''}',
    days: daysOf(one),
  ),
  one['today'] as String,
  Answer(200, one['answer']),
  places: one['places'] as Json?,
  cost: one['cost'] as Json?,
)!;

/// The table with its heads and days in English, as the website has them.
Json read(Json table) => {
  ...table,
  'filters': inEnglish(table['filters']),
  'head': [for (final head in table['head'] as List) head is Json ? (stock['named'] as Json)['${head['key']}'] : head],
};

void main() {
  setUpAll(() => initializeDateFormatting('en'));

  test('a stock report has the files the website makes', () {
    for (final one in (stock['reports'] as List).cast<Json>()) {
      final asked = told(one), name = '${one['report']} ${one['search'] ?? ''}';
      final table = stockTable(asked, leftOf(one, asked.rows)), site = one['table'] as Json;
      // A company without a table of its own rows for Excel has the same in both.
      expect(read(table), {...site, if (table['look'] == site['look']) 'look': 'stock'}, reason: name);
      final files = stockFiles(asked);
      expect(
        [for (final file in files) (file.format, file.needs)],
        [(Format.pdf, 'pdf_export.reports'), (Format.csv, 'excel_export')],
      );
      expect(files.last.name, one['name'], reason: name);
    }
  });

  test('the first of the rows a search leaves names its item', () {
    final one = (stock['reports'] as List).cast<Json>().firstWhere((one) => one['report'] == 'stock-report');
    final asked = told(one), table = stockTable(asked, [asked.rows[1], asked.rows[3]]);
    expect(
      [for (final row in table['rows'] as List) (row as List).take(4).toList()],
      [
        ['1', 'GALAXY A16 128GB', '', 'SN100410'],
        ['2', 'REDMI 13C', '', 'SN100422'],
      ],
    );
  });

  test('Stock Transfers have the files the website makes', () {
    for (final one in cases('transfers')) {
      final report = TransfersTold(
        body: one['answer'] as Json,
        asked: [
          if (one['location'] != null) ('Location', one['location'] as String),
          if (one['state'] != null) ('Status', 'Received'),
          if (one['serial'] != null) ('Serial', one['serial'] as String),
        ],
        today: one['today'] as String,
      );
      final [pdf, csv] = report.files(leftOf(one, report.rows));
      expect(read(given(pdf, 'drawn')! as Json), one['table']);
      expect(csv.name, one['name']);
    }
  });

  test('the pieces of an item stand under it, and what they are worth is added up', () {
    Json row(String name, String quantity, String serial, String price) => {
      'item_name': name,
      'quantity': quantity,
      'serial_number': serial,
      'purchase_price': price,
      'market_price': price,
    };
    final held = heldIn([
      row('PHONE', '2', 'A1', '100.10'),
      row('', '', 'A2', '100.20'),
      row('CASE', '1', 'B1', '5.00'),
    ]);
    expect(
      [for (final one in held) (one.item, one.count, one.rows.length, one.cost, one.market, one.finalCost)],
      [('PHONE', 2, 2, 20030, 20030, null), ('CASE', 1, 1, 500, 500, null)],
    );
    final bills = heldIn([
      {'item_name': 'CASE', 'quantity': '26', 'pieces': 2, 'purchase_price': '256.00', 'purchase_value': '512.00'},
      {'item_name': '', 'quantity': '', 'pieces': 24, 'purchase_price': '120.10', 'purchase_value': '2882.40'},
    ]);
    expect((bills.single.count, bills.single.cost, bills.single.market), (26, 339440, null));
    expect(heldIn(const []), isEmpty);
  });

  test('pieces that moved together are one line, and a line names its document', () {
    Json row(String serial, String kind, {String party = 'PRIME', String price = '10.00', int? document}) => {
      'item_name': 'PHONE',
      'serial_number': serial,
      'transaction_date': '2026-12-11',
      'transaction_type': kind,
      'counterparty': party,
      'price': price,
      'document_id': ?document,
    };
    final moves = movesOf([
      row('A1', 'PURCHASE'),
      row('A2', 'PURCHASE'),
      row('A3', 'PURCHASE', price: '11.00'),
      row('A1', 'SALE', party: 'ALI'),
      row('A4', 'PURCHASE', party: 'OPENING STOCK'),
      row('A1', 'SOMETHING'),
    ]);
    expect(
      [for (final one in moves) (one.kind, one.doc, one.pieces, one.serials.length, one.price, one.number)],
      [
        (Moved.purchase, Doc.purchase, 2, 2, 1000, null),
        (Moved.purchase, Doc.purchase, 1, 1, 1100, null),
        (Moved.sale, Doc.sale, 1, 1, 1000, null),
        (Moved.purchase, Doc.openingStock, 1, 1, 1000, null),
        (null, null, 1, 1, 1000, null),
      ],
    );
    final byQuantity = movesOf([
      {
        'item_name': 'CASE',
        'transaction_type': 'SALE',
        'document_id': 93,
        'quantity': 12,
        'price': '287.00',
        'serial_note': ' A1 ',
      },
      {
        'item_name': 'CASE',
        'transaction_type': 'SALE',
        'document_id': 94,
        'quantity': 2,
        'price': '287.00',
        'serial_note': null,
      },
    ]);
    expect(
      [for (final one in byQuantity) (one.number, one.pieces, one.serials.length, one.note)],
      [(93, 12, 0, 'A1'), (94, 2, 0, '')],
    );
  });

  test('a cost line opens the document it is of', () {
    final one = (stock['reports'] as List).cast<Json>().firstWhere((one) => one['report'] == 'serial-ledger-sold-flag');
    expect(
      [for (final line in costLines(told(one).cost!)) (line.name, line.doc, line.number, line.cents)],
      [
        ('Purchase cost', Doc.purchase, 4, 4100000),
        ('TRANSPORT, CITY', Doc.payment, 7, 12550),
        ('CUSTOMS', Doc.contra, 8, 10000),
        ('SHIPPING', Doc.purchase, 4, 100000), // entered on the bill itself
        ('Final cost', null, 0, 4222550),
        ('Sold for', Doc.sale, 90, 4592000),
        ('Margin on purchase cost', null, 0, 492000),
        ('Margin after linked expenses', null, 0, 369450),
      ],
    );
  });

  test('an answer that is no report is none, and locations that did not come are told', () {
    StockTold? of(StockReport report, Object? body, {bool placesLost = false}) =>
        StockTold.of((report: report, what: 'A1', days: null), '2026-12-22', Answer(200, body), placesLost: placesLost);
    expect(of(StockReport.stock, {'error': 'No data'}), isNull);
    expect(of(StockReport.stock, '<html>'), isNull);
    expect(of(StockReport.stock, <Object?>[], placesLost: true)?.placesLost, isFalse);
    final row = {'item_name': 'A'};
    expect(of(StockReport.stock, [row], placesLost: true)?.placesLost, isTrue);
    expect(of(StockReport.ledger, [row], placesLost: true)?.placesLost, isFalse);
    expect(plain(of(StockReport.stock, [row])!.rows.single['item_name']), 'A');
  });
}
