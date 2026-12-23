// The accounts reports, the invoice lists and the Linked Expenses: what their
// files hold is what the website's own scripts make of the same answers
// (tool/website_cases.js writes website_cases.json).
import 'package:financee_go/amounts.dart';
import 'package:financee_go/api.dart';
import 'package:financee_go/files.dart';
import 'package:financee_go/invoices.dart';
import 'package:financee_go/language.dart' show printedDay;
import 'package:financee_go/linked_list.dart';
import 'package:financee_go/phone.dart' show Format;
import 'package:financee_go/reports.dart';
import 'package:financee_go/unsaved.dart' show Doc;
import 'package:flutter_test/flutter_test.dart';
import 'package:intl/date_symbol_data_local.dart';
import 'package:material_ui/material_ui.dart' show DateTimeRange;

import 'open.dart';

List<Json> cases(String name) => (websiteCases[name] as List).cast<Json>();

DateTimeRange? daysOf(Json one) => switch ((one['from'], one['to'])) {
  (final String from, final String to) when from.isNotEmpty => DateTimeRange(
    start: DateTime.parse(from),
    end: DateTime.parse(to),
  ),
  _ => null,
};

Told told(Json one) => Told.of(
  (report: Report.of(one['report'] as String)!, party: '${one['party'] ?? ''}', days: daysOf(one)),
  one['today'] as String,
  Answer(200, one['answer']),
)!;

/// What a spreadsheet reads of rows that go to FinanceeReportTable.cells.
String quoted(List<Object?> rows) => [
  for (final row in rows.cast<List<Object?>>())
    [
      for (final one in row)
        '"${(one is String && RegExp(r'^[=+\-@]').hasMatch(one) ? "'$one" : plain(one)).replaceAll('"', '""')}"',
    ].join(','),
].join('\n');

/// The days among the filters as web/report_table.js writes them in English.
List<List<Object?>> inEnglish(Object? filters) => [
  for (final [name, value] in (filters! as List).cast<List<Object?>>())
    [name, value is Json ? printedDay('${value['day']}') : value],
];

Object? given(FileOffer file, String how) => ((file.document[how]! as List)[2] as List).first;

void main() {
  setUpAll(() => initializeDateFormatting('en'));

  test('a report has the table the website shows', () {
    for (final one in cases('reports')) {
      final table = tableOf(told(one)), site = one['table'] as Json, name = one['report'];
      expect(table['title'], site['title'], reason: '$name');
      expect(table['about'], site['about'], reason: '$name');
      expect(inEnglish(table['filters']), site['filters'], reason: '$name');
      expect([for (final head in table['head'] as List) '[${(head as Json)['key']}]'], site['head'], reason: '$name');
      expect(table['rows'], site['rows'], reason: '$name');
      expect(table['foot'] ?? const <Object?>[], site['foot'], reason: '$name');
    }
  });

  test('its files are called what the website calls them', () {
    final names = {
      for (final one in cases('reports'))
        for (final file in filesOf(told(one))) file.name,
    };
    expect(names, {
      for (final name in [
        'Party_Ledger',
        'Cash_Ledger',
        'Trial_Balance',
        'Accounts_Receivable',
        'Accounts_Payable',
        'Bank_Accounts',
        'Expenses',
      ])
        for (final format in ['pdf', 'csv']) '${name}_2026-12-22.$format',
    });
    final ledger = Told.of(
      (
        report: Report.ledger2,
        party: 'AL  NOOR & SONS',
        days: DateTimeRange(start: DateTime(2026, 12), end: DateTime(2026, 12, 22)),
      ),
      '2026-12-22',
      const Answer(200, <Object?>[
        <String, Object?>{'journal_id': 1},
      ]),
    )!;
    expect(
      [for (final file in filesOf(ledger)) (file.name, file.format, file.needs)],
      [
        ('Ledger_AL_NOOR_&_SONS_2026-12-01_2026-12-22_Summary.pdf', Format.pdf, 'pdf_export.reports'),
        ('Ledger_AL_NOOR_&_SONS_2026-12-01_2026-12-22_Detailed.pdf', Format.pdf, 'pdf_export.reports'),
        ('Ledger_AL_NOOR_&_SONS_2026-12-01.csv', Format.csv, 'excel_export'),
      ],
    );
  });

  test('the balance brought forward is no entry, and is in no total', () {
    final ledger = told(cases('reports').first), all = told(cases('reports')[1]);
    expect((ledger.rows.length, ledger.entries.length, ledger.opening?['debit']), (4, 3, '500.00'));
    expect((sumOf(ledger.entries, 'debit'), sumOf(ledger.entries, 'credit'), ledger.closing), (290100, 350100, -10000));
    expect((all.entries.length, all.opening), (3, null));
  });

  test('an answer that is no report is none', () {
    Told? of(Report report, Object? body) =>
        Told.of((report: report, party: '', days: null), '2026-12-22', Answer(200, body));
    expect(of(Report.cash, {'error': 'x'}), isNull);
    expect(of(Report.trial, <Object?>[]), isNotNull);
    expect(of(Report.trial, '<html>'), isNull);
    expect(of(Report.receivable, '[{"name": "A", "balance": 1.5}]')?.rows, [
      {'name': 'A', 'balance': 1.5},
    ]);
  });

  test('an entry of a Detailed Ledger tells what it is made of', () {
    final sale = Entered.of({
      'entry_date': '2026-12-02',
      'invoice_details':
          '{"type": "Sale Invoice", "sales_invoice_id": 9, "customer": "AL NOOR", "invoice_date": "2026-12-01", '
          '"total_amount": 3201.0, "items": [{"item_name": "PHONE X", "qty": 2, "sold_price": 1450.5, "line_total": 2901.0, '
          '"serials": [{"serial": "A1", "comment": "Box open"}, {"serial": "A2"}]}, {"item_name": "CABLE", "qty": 3, "sold_price": 100, "line_total": 300}]}',
    })!;
    expect(
      (sale.doc, sale.number, sale.day, sale.parties.single, sale.total),
      (Doc.sale, 9, '2026-12-01', 'AL NOOR', 320100),
    );
    expect(
      [for (final one in sale.lines) (one.item, one.pieces, one.price, one.total, one.serials.join('|'))],
      [('PHONE X', 2, 145050, 290100, 'A1 (Box open)|A2'), ('CABLE', 3, 10000, 30000, '')],
    );
    // A return names each piece on its own.
    final back = Entered.of({
      'entry_date': '2026-12-04',
      'invoice_details': {
        'type': 'Sale Return',
        'sales_return_id': 2,
        'customer': 'AL NOOR',
        'return_date': '2026-12-04',
        'total_amount': 20,
        'items': [
          for (final serial in ['A1', 'A2'])
            {'item_name': 'PHONE X', 'serial_number': serial, 'sold_price': 10, 'cost_price': 9},
        ],
      },
    })!;
    expect(
      [for (final one in back.lines) (one.item, one.pieces, one.price, one.total, one.serials.join('|'))],
      [('PHONE X', 2, 1000, 2000, 'A1|A2')],
    );
    for (final nothing in [null, '', 'no json', '{"type": "Other"}', '[]']) {
      expect(Entered.of({'entry_date': '2026-12-04', 'invoice_details': nothing}), isNull);
    }
  });

  test("the books' own words are in the app's language, and what was typed is not touched", () {
    expect(described('Sale Invoice 10'), startsWith('Sale Invoice'));
    expect(described('Sale Invoice 10'), contains('#10'));
    expect(described('Sale Invoice 10 paid'), 'Sale Invoice 10 paid');
    expect((accountType('Expense Party'), accountType('Something')), ('Expense', 'Something'));
  });

  test('the invoice lists have the files the website makes', () {
    for (final one in cases('invoices')) {
      final list = InvoiceList(
        doc: one['kind'] == 'sale' ? Doc.sale : Doc.purchase,
        days: daysOf(one),
        query: one['query'] as String,
        today: '2026-12-22',
        company: 'Sample Mobile Traders',
        body: one['answer'] as Json,
      );
      final [pdf, csv] = list.files;
      expect(given(pdf, 'drawn'), one['pdf']);
      expect(
        quoted(given(csv, 'made')! as List),
        (one['csv'] as String).substring(1),
        reason: 'the mark in front is phone.js',
      );
      expect(csv.name, one['name']);
    }
  });

  test('the Linked Expenses have the cells the website writes, in both kinds of company', () {
    final site = websiteCases['links'] as Json;
    for (final (name, byItem) in [('serial', false), ('quantity', true)]) {
      final list = LinkedList(
        body: {...site, 'from': '2026-12-01', 'to': '2026-12-22'},
        asked: const [('Status', 'Attached')],
        today: '2026-12-22',
        byItem: byItem,
      );
      final table = given(list.files.first, 'drawn')! as Json, theirs = site[name] as Json;
      expect(table['head'], theirs['head']);
      expect(table['rows'], theirs['rows']);
      expect(table['csvRows'], theirs['csvRows']);
      expect(table['foot'], [theirs['foot']]);
      expect(table['footCsv'], [theirs['footCsv']]);
      expect(inEnglish(table['filters']), [
        ['From Date', '01 Dec 2026'],
        ['To Date', '22 Dec 2026'],
        ['Status', 'Attached'],
      ]);
      expect(
        [for (final file in list.files) file.name],
        ['Linked_Expenses_2026-12-22.pdf', 'Linked_Expenses_2026-12-22.csv'],
      );
    }
  });

  test('amounts for files', () {
    expect(
      [full(0), full(-32050), full(123456789), bare(123456789)],
      ['0.00', '-320.50', '1,234,567.89', '1234567.89'],
    );
  });
}
