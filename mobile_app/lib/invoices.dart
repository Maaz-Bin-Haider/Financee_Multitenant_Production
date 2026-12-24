import 'package:intl/intl.dart';
import 'package:material_ui/material_ui.dart' show DateTimeRange;

import 'amounts.dart';
import 'api.dart';
import 'figures.dart' show rowsOf;
import 'files.dart';
import 'language.dart';
import 'phone.dart' show Format;
import 'reports.dart' show plain;
import 'shelf.dart';
import 'unsaved.dart' show Doc;

/// The Sales Invoices and Purchase Bills of the website's Invoices & Bills
/// (static/js/invoice_lists.js). The server sends every figure ready.
class InvoiceList {
  const InvoiceList({
    required this.doc,
    required this.days,
    required this.query,
    required this.today,
    required this.company,
    required this.body,
    this.ticket,
  });

  final Doc doc;
  final DateTimeRange? days;
  final String query;
  final String today;
  final String company;
  final Json body;
  final String? ticket;

  /// The question as the server is asked it, and the one about a document.
  static Reading asked(Doc doc, DateTimeRange? days, [String query = '']) => reading(
    '${path(doc)}list/',
    query: {
      if (days != null) ...{'from': isoDay(days.start), 'to': isoDay(days.end)},
      if (query.isNotEmpty) 'q': query,
    },
  );
  static Reading askedOne(Doc doc, int number) => reading('${path(doc)}$number/');

  static String path(Doc doc) => doc == Doc.sale ? '/invoices-and-bills/sales/' : '/invoices-and-bills/purchases/';

  bool get sale => doc == Doc.sale;
  List<Json> get rows => rowsOf(body['rows']);
  Json get totals => body['totals'] is Json ? body['totals'] as Json : const {};
  int get count => units(body['count']);

  /// Whether this company says what is paid on each, and what a bill comes to
  /// with its expenses.
  bool get settled => body['settled'] == true;
  bool get linked => body['linked'] == true;

  /// How many there are, or that only the newest are listed.
  String get told => count > rows.length
      ? tr('The newest %(shown)s of %(count)s are listed. The totals count all of them.', {
          'shown': grouped(rows.length),
          'count': grouped(count),
        })
      : tr((sale ? const Phrase('Sales invoices: %(count)s') : const Phrase('Purchase bills: %(count)s')).english, {
          'count': grouped(count),
        });

  /// Each column: its title, how a row fills it for reading, and how for a
  /// spreadsheet; and whether it is a figure, and one with a total.
  List<({String key, String title, bool figure, bool sum, String Function(Json row) read})> get _columns => [
    (
      key: 'id',
      title: sale ? tr('Invoice No.') : tr('Bill No.'),
      figure: false,
      sum: false,
      read: (row) => plain(row['id']),
    ),
    (key: 'date', title: tr('Date'), figure: false, sum: false, read: (row) => printedShort('${row['date']}')),
    (
      key: 'party',
      title: sale ? tr('Customer') : tr('Vendor'),
      figure: false,
      sum: false,
      read: (row) => '${row['party'] ?? ''}',
    ),
    for (final (key, title, sum) in [('items', tr('Items'), false), ('pieces', tr('Pieces'), true)])
      (key: key, title: title, figure: true, sum: sum, read: (row) => grouped(units(row[key]))),
    for (final (key, title) in [('total', tr('Total')), ('returned', tr('Returned')), ('net', tr('Net'))])
      _money(key, title),
    if (settled) ...[
      for (final (key, title) in [('paid', tr('Paid')), ('due', tr('Due'))]) _money(key, title),
      (
        key: 'status',
        title: tr('Status'),
        figure: false,
        sum: false,
        read: (row) => documentStatus('${row['status'] ?? ''}'),
      ),
    ],
    if (linked)
      for (final (key, title) in [('expenses', tr('Linked expenses')), ('final_cost', tr('Final cost'))])
        _money(key, title),
  ];

  ({String key, String title, bool figure, bool sum, String Function(Json row) read}) _money(
    String key,
    String title,
  ) =>
      (key: key, title: title, figure: true, sum: true, read: (row) => row[key] == null ? '—' : full(amount(row[key])));

  /// The files of what is shown.
  List<FileOffer> get files {
    final columns = _columns, title = sale ? tr('Sales Invoices') : tr('Purchase Bills');
    final name = sale ? 'Sales_Invoices' : 'Purchase_Bills';
    final span = switch (days) {
      null => tr('All dates'),
      DateTimeRange(:final start, :final end) => tr('%(value0)s  to  %(value1)s', {
        'value0': printedShort(isoDay(start)),
        'value1': printedShort(isoDay(end)),
      }),
    };
    return [
      FileOffer(
        format: Format.pdf,
        needs: 'pdf_export.reports',
        name: '${name}_${today.replaceAll('-', '')}.pdf',
        document: {
          'filename': '${name}_${today.replaceAll('-', '')}.pdf',
          'drawn': [
            'FinanceeReportTable',
            'list',
            [
              {
                'title': title,
                'module': doc.name,
                'orient': 'l',
                'context': [
                  company,
                  span,
                  query,
                  if (count > rows.length) told,
                ].where((one) => one.isNotEmpty).join('  ·  '),
                'head': [for (final one in columns) one.title],
                'body': [
                  for (final row in rows) [for (final one in columns) one.read(row)],
                  [
                    for (final (n, one) in columns.indexed)
                      n == 0
                          ? tr('Total')
                          : one.sum
                          ? one.read(totals)
                          : '',
                  ],
                ],
                'figures': [
                  for (final (n, one) in columns.indexed)
                    if (one.figure) n,
                ],
              },
            ],
          ],
        },
      ),
      FileOffer(
        format: Format.csv,
        needs: 'excel_export',
        name: '${name}_$today.csv',
        document: {
          'filename': '${name}_$today.csv',
          'made': [
            'FinanceeReportTable',
            'cells',
            [
              [
                [for (final one in columns) one.title],
                for (final row in rows) [for (final one in columns) one.key == 'status' ? one.read(row) : row[one.key]],
                [
                  for (final (n, one) in columns.indexed)
                    n == 0
                        ? tr('Total')
                        : one.sum
                        ? totals[one.key]
                        : '',
                ],
              ],
            ],
          ],
        },
      ),
    ];
  }
}

/// "5 Dec 2026", as the website writes a day of these lists.
String printedShort(String iso) =>
    dayIn(iso) == null ? iso : DateFormat('d MMM y', language.name).format(DateTime.parse(iso));

/// How far an invoice or a bill is settled (STATUSES of invoices/lists.py).
String documentStatus(String status) => switch (status) {
  'cash' => tr('Paid'),
  'open' => tr('Not settled'),
  'partial' => tr('Partially settled'),
  'settled' => tr('Settled'),
  'returned' => tr('Returned'),
  'unverified' => tr('Unverified'),
  _ => status,
};
