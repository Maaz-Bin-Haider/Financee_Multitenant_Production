import 'package:material_ui/material_ui.dart' show DateTimeRange;

import 'amounts.dart';
import 'api.dart';
import 'board.dart' show Pace, Sold;
import 'figures.dart' show rowsOf;
import 'files.dart';
import 'language.dart';
import 'phone.dart' show Format;
import 'reports.dart' show fileOf, plain;
import 'shelf.dart';

/// What a column holds.
enum Holds { text, count, money, profit, percent }

typedef SalesColumn = ({String key, String name, Holds holds});

/// The website's sales reports. Every figure is the server's; the files are
/// made of the same rows as the website makes them of
/// (static/js/sales_reports.js), which test/website_cases.json holds.
enum SalesReport {
  summary('summary'),
  productProfit('product_profitability', sums: ['units', 'revenue', 'cost', 'profit']),
  customerProfit('customer_profitability', sums: ['invoices', 'units', 'revenue', 'cost', 'profit']),
  salesByProduct('sales_by_product', sums: ['units', 'revenue']),
  salesByCustomer('sales_by_customer', sums: ['invoices', 'units', 'revenue']),
  saleWise('sale_wise', sums: ['sale_price', 'purchase_price', 'profit_loss']),
  trend('trend', sums: ['invoices', 'units', 'revenue', 'profit']),
  register('invoice_register', sums: ['total_amount']);

  const SalesReport(this.key, {this.sums = const []});

  /// Its page's name (lib/screens/places.dart).
  final String key;

  /// The columns that are added up.
  final List<String> sums;

  String get path => '/sales-reports/api/${key.replaceAll('_', '-')}/';
}

/// The question as the server is asked it.
Reading askedOfSales(SalesReport report, DateTimeRange days, Pace pace) => reading(
  report.path,
  query: {
    'from': isoDay(days.start),
    'to': isoDay(days.end),
    if (report == SalesReport.trend) 'granularity': pace.name,
  },
);

/// What the server answered to it.
class SalesTold {
  const SalesTold._(this.report, this.days, this.byLine, this.body, this.ticket);

  /// Null for an answer that is no report. [byLine] is a company that enters
  /// lines by quantity: its profit is told line by line, not piece by piece.
  static SalesTold? of(SalesReport report, DateTimeRange days, Answer answer, {required bool byLine}) {
    final body = answer.body;
    if (answer.code != 200 || (report == SalesReport.summary ? body['net_sales'] == null : body['rows'] is! List)) {
      return null;
    }
    return SalesTold._(report, days, byLine, body, answer.ticket);
  }

  final SalesReport report;
  final DateTimeRange days;
  final bool byLine;
  final Json body;
  final String? ticket;

  List<Json> get rows => rowsOf(body['rows']);
  String get from => isoDay(days.start);
  String get to => isoDay(days.end);
}

/// Its title, and what stands under it.
(String, String) salesHead(SalesReport report, {required bool byLine}) => switch (report) {
  SalesReport.summary => (
    tr('Sales Summary'),
    byLine
        ? tr('Net totals for the selected period (returned pieces excluded)')
        : tr('Net totals for the selected period (returned serials excluded)'),
  ),
  SalesReport.productProfit => (tr('Product Profitability'), tr('Revenue, cost, profit & margin by product')),
  SalesReport.customerProfit => (tr('Customer Profitability'), tr('Revenue, cost, profit & margin by customer')),
  SalesReport.salesByProduct => (tr('Sales by Product'), tr('Units sold & revenue share by product')),
  SalesReport.salesByCustomer => (tr('Sales by Customer'), tr('Invoices, units & revenue share by customer')),
  SalesReport.saleWise => (
    tr('Sale-wise Profit'),
    byLine ? tr('Per-line profit (returned pieces excluded)') : tr('Per-serial profit (returned serials excluded)'),
  ),
  SalesReport.trend => (tr('Sales Trend Dashboard'), tr('Revenue & profit over time')),
  SalesReport.register => (tr('Invoice Register'), tr('Sales invoices issued in the period (gross, as invoiced)')),
};

List<SalesColumn> salesColumns(SalesReport report, {required bool byLine}) {
  SalesColumn text(String key, String name) => (key: key, name: name, holds: Holds.text);
  SalesColumn count(String key, String name) => (key: key, name: name, holds: Holds.count);
  SalesColumn money(String key, String name) => (key: key, name: name, holds: Holds.money);
  SalesColumn percent(String key, String name) => (key: key, name: name, holds: Holds.percent);
  SalesColumn profit(String key) => (key: key, name: tr('Profit'), holds: Holds.profit);
  final units = count('units', tr('Units')), invoices = count('invoices', tr('Invoices'));
  final product = text('item_name', tr('Product')), customer = text('customer_name', tr('Customer'));
  final revenue = money('revenue', tr('Revenue')), share = percent('pct_of_total', tr('% of sales'));
  final earned = [revenue, money('cost', tr('Cost')), profit('profit'), percent('margin_pct', tr('Margin'))];
  return switch (report) {
    SalesReport.summary => [text('0', tr('Metric')), text('1', tr('Value'))],
    SalesReport.productProfit => [product, text('brand', tr('Brand')), units, ...earned],
    SalesReport.customerProfit => [customer, invoices, units, ...earned],
    SalesReport.salesByProduct => [product, text('brand', tr('Brand')), units, revenue, share],
    SalesReport.salesByCustomer => [customer, invoices, units, revenue, share],
    SalesReport.saleWise => [
      text('sale_date', tr('Date')),
      if (byLine) text('invoice_id', tr('Invoice')),
      product,
      byLine ? text('serial_note', tr('Serial')) : text('serial_number', tr('Serial')),
      customer,
      if (byLine) count('quantity', tr('Quantity')),
      money('sale_price', tr('Sale')),
      money('purchase_price', tr('Cost')),
      profit('profit_loss'),
      percent('profit_loss_percent', tr('P %')),
      text('vendor_name', tr('Vendor')),
    ],
    SalesReport.trend => [text('period', tr('Period')), invoices, units, revenue, profit('profit')],
    SalesReport.register => [
      text('sales_invoice_id', tr('Invoice #')),
      text('invoice_date', tr('Date')),
      customer,
      count('items', tr('Items')),
      units,
      money('total_amount', tr('Amount')),
    ],
  };
}

/// "13.11%", or a dash where there is nothing to take a share of.
String percent(Object? value) => value == null ? '—' : '${bare(amount(value))}%';

/// The bars of a trend: a time without a sale is a nought, so that the bars
/// keep their places.
List<Sold> trendBars(SalesTold told, Pace pace) {
  final known = {for (final row in told.rows) dayIn(row['period']): row};
  String first(String day) {
    final at = DateTime.parse(day);
    return switch (pace) {
      Pace.day => day,
      Pace.week => addDays(day, 1 - at.weekday),
      Pace.month => '${day.substring(0, 7)}-01',
    };
  }

  String next(String day) => switch (pace) {
    Pace.day => addDays(day, 1),
    Pace.week => addDays(day, 7),
    Pace.month => first(addDays(day, 31)),
  };
  return [
    for (var day = first(told.from); day.compareTo(told.to) <= 0; day = next(day))
      (day: day, sale: amount(known[day]?['revenue']), profit: amount(known[day]?['profit'])),
  ];
}

// ── The files ───────────────────────────────────────────────

String _count(Object? value) => grouped(units(value));

/// The figures of the summary, by their names.
List<(String, String)> summaryFigures(Json body) => [
  (tr('Net Sales'), full(amount(body['net_sales']))),
  (tr('Cost of Sales'), full(amount(body['total_cost']))),
  (tr('Gross Profit'), full(amount(body['gross_profit']))),
  (tr('Margin %'), percent(body['margin_pct'])),
  (tr('Invoices'), _count(body['invoice_count'])),
  (tr('Units Sold'), _count(body['units_sold'])),
  (tr('Avg Invoice'), full(amount(body['avg_invoice']))),
  (tr('Returns count'), _count(body['returns_count'])),
  (tr('Returns value'), full(amount(body['returns_value']))),
];

/// Hundredths as JavaScript writes a number: "1234.5", not "1234.50".
String _raw(int cents) => bare(cents).replaceFirst(RegExp(r'\.?0+$'), '');

List<FileOffer> salesFiles(SalesTold told, [Iterable<Json>? shown]) {
  final SalesTold(:report, :byLine, :from, :to) = told;
  final (title, sub) = salesHead(report, byLine: byLine);
  final columns = salesColumns(report, byLine: byLine);
  final kept = shown?.toSet(), rows = kept == null ? told.rows : told.rows.where(kept.contains).toList();
  final sums = [if (byLine && report == SalesReport.saleWise) 'quantity', ...report.sums];
  final figures = [
    for (final (n, one) in columns.indexed)
      if (one.holds != Holds.text) n,
  ];
  int sum(SalesColumn one) => switch (one.holds) {
    Holds.count => rows.fold(0, (all, row) => all + units(row[one.key])),
    _ => total([for (final row in rows) amount(row[one.key])]),
  };
  String drawn(SalesColumn one, Object? value) => switch (one.holds) {
    Holds.text => plain(value),
    Holds.count => _count(value),
    Holds.money || Holds.profit => full(amount(value)),
    Holds.percent => percent(value),
  };
  List<String> foot(String Function(SalesColumn one) said) => [
    for (final (n, one) in columns.indexed)
      n == 0
          ? tr('Total')
          : sums.contains(one.key)
          ? said(one)
          : '',
  ];
  final summary = report == SalesReport.summary ? summaryFigures(told.body) : null;
  final name = '${fileOf(title).toLowerCase()}_${from}_$to', head = [for (final one in columns) one.name];
  FileOffer file(Format format, String needs, Json made) => FileOffer(
    format: format,
    needs: needs,
    name: '$name.${format.name}',
    scripts: 'table',
    document: {'filename': '$name.${format.name}', ...made},
  );
  return [
    file(Format.pdf, 'pdf_export.reports', {
      'drawn': [
        'FinanceeFigureFiles',
        'sales',
        [
          {
            'title': title,
            'sub': sub,
            'from': from,
            'to': to,
            'head': head,
            'figures': figures,
            'rows': summary == null
                ? [
                    for (final row in rows) [for (final one in columns) drawn(one, row[one.key])],
                  ]
                : [
                    for (final (name, value) in summary) [name, value],
                  ],
            if (summary == null) 'foot': foot((one) => one.holds == Holds.count ? grouped(sum(one)) : full(sum(one))),
          },
        ],
      ],
    }),
    file(Format.csv, 'excel_export', {
      'made': [
        'FinanceeFigureFiles',
        'csv',
        [
          [
            head,
            if (summary != null)
              for (final (name, value) in summary) [name, value]
            else ...[
              for (final row in rows) [for (final one in columns) plain(row[one.key])],
              foot((one) => one.holds == Holds.count ? '${sum(one)}' : _raw(sum(one))),
            ],
          ],
        ],
      ],
    }),
  ];
}
