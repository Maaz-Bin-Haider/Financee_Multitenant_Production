import 'package:material_ui/material_ui.dart' show DateTimeRange;

import 'amounts.dart';
import 'api.dart';
import 'figures.dart' show rowsOf;
import 'files.dart';
import 'language.dart';
import 'phone.dart' show Format;
import 'reports.dart' show accountName;
import 'shelf.dart';

/// The website's two monthly reports. Every figure is the server's; the PDFs
/// say what static/js/monthly_reports.js and static/js/auto_serial_reports.js
/// write there, which test/website_cases.json holds.

/// The two questions, as the server is asked them.
Reading positionOn(String day) => reading('/accountsReports/monthly-position/', send: {'as_of_date': day});
Reading incomeOf(DateTimeRange days) =>
    reading('/accountsReports/monthly-income/', send: {'from_date': isoDay(days.start), 'to_date': isoDay(days.end)});

/// One line of a statement. [less] is taken off, and stands in brackets.
typedef Said = ({String name, int cents, bool less, bool strong});

/// A few lines under one name, the last of them what they come to.
typedef Part = ({String title, List<Said> lines});

Said _said(String name, Object? value, {bool less = false, bool strong = false}) =>
    (name: name, cents: amount(value), less: less, strong: strong);

/// What the company owns and owes on a day.
class Position {
  const Position(this.body, {this.ticket});

  static Position? of(Answer answer) =>
      answer.code == 200 && answer.body['assets'] is List ? Position(answer.body, ticket: answer.ticket) : null;

  final Json body;
  final String? ticket;

  String get day => '${body['as_of_date']}';
  int get net => amount(body['net_position']);

  List<Part> get parts => [
    (
      title: tr('Assets'),
      lines: [
        for (final one in rowsOf(body['assets'])) _said(accountName('${one['name']}'), one['amount']),
        _said(tr('Total Assets'), body['total_assets'], strong: true),
      ],
    ),
    (
      title: tr('Liabilities'),
      lines: [
        for (final one in rowsOf(body['liabilities'])) _said(accountName('${one['name']}'), one['amount']),
        _said(tr('Total Liabilities'), body['total_liabilities'], strong: true),
      ],
    ),
  ];

  List<FileOffer> get files => [
    _statement(
      'company_position_$day.pdf',
      tr('Company Position'),
      [
        '${tr('As of')} ',
        {'day': day},
      ],
      [
        for (final (n, part) in parts.indexed)
          {
            'head': [part.title, tr('Amount')],
            'rows': _rows(part.lines),
            'colour': n == 0 ? const [5, 150, 105] : const [220, 38, 38],
          },
        {
          'rows': [
            [tr('Net Position (Assets − Liabilities)'), full(net)],
          ],
        },
      ],
    ),
  ];
}

/// What was earned over some days. A company that enters lines by quantity is
/// told the cost of what it sold; the others what they bought.
class Income {
  const Income(this.body, {this.ticket});

  static Income? of(Answer answer) =>
      answer.code == 200 && answer.body['expenses'] is List ? Income(answer.body, ticket: answer.ticket) : null;

  final Json body;
  final String? ticket;

  bool get bySold => body['cost_basis'] == 'sold';
  String get from => '${body['from_date']}';
  String get to => '${body['to_date']}';
  int get net => amount(body['profit_loss']);

  /// The result, and how it is worked out.
  String get netName => net >= 0 ? tr('Net Profit') : tr('Net Loss');
  String get formula => bySold ? tr('(Sales − Cost of Goods Sold − Expenses)') : tr('(Sales − Purchases − Expenses)');

  Part get sales => (
    title: tr('Sales'),
    lines: [
      _said(tr('Gross Sales'), body['sales_gross']),
      _said(tr('Less: Sales Returns'), body['sales_returns'], less: true),
      _said(tr('Total Sales'), body['total_sales'], strong: true),
    ],
  );

  Part get cost => bySold
      ? (
          title: tr('Cost of Goods Sold'),
          lines: [
            _said(tr('Cost of Pieces Sold'), body['cogs_gross']),
            _said(tr('Less: Cost of Pieces Returned'), body['cogs_returns'], less: true),
            _said(tr('Total Cost of Goods Sold'), body['total_cogs'], strong: true),
            _said(tr('Gross Profit'), body['gross_profit'], strong: true),
          ],
        )
      : (
          title: tr('Purchases'),
          lines: [
            _said(tr('Gross Purchases'), body['purchases_gross']),
            _said(tr('Less: Purchase Returns'), body['purchase_returns'], less: true),
            _said(tr('Total Purchases'), body['total_purchases'], strong: true),
          ],
        );

  Part get expenses => (
    title: tr('Expenses'),
    lines: [
      for (final one in rowsOf(body['expenses'])) _said('${one['category']}', one['amount']),
      _said(tr('Total Expenses'), body['total_expenses'], strong: true),
    ],
  );

  List<FileOffer> get files => [
    _statement(
      'income_statement_${from}_$to.pdf',
      tr('Income Statement'),
      [
        {'day': from},
        ' ${tr('to')} ',
        {'day': to},
      ],
      [
        {
          'rows': _rows([...sales.lines, ...cost.lines]),
        },
        {
          'head': [tr('Expense'), tr('Amount')],
          'rows': _rows(expenses.lines),
          'colour': const [100, 116, 139],
        },
        {
          'rows': [
            ['$netName $formula', full(net)],
          ],
        },
      ],
    ),
  ];
}

List<List<String>> _rows(List<Said> lines) => [
  for (final one in lines) [one.name, one.less ? '(${full(one.cents)})' : full(one.cents)],
];

FileOffer _statement(String name, String title, List<Object> about, List<Json> tables) => FileOffer(
  format: Format.pdf,
  needs: 'pdf_export.reports',
  name: name,
  scripts: 'table',
  document: {
    'filename': name,
    'drawn': [
      'FinanceeFigureFiles',
      'statement',
      [
        {'title': title, 'about': about, 'tables': tables},
      ],
    ],
  },
);
