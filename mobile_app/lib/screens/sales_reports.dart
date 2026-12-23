import 'package:material_ui/material_ui.dart';

import '../amounts.dart';
import '../api.dart';
import '../board.dart' show Pace, Trend;
import '../deals.dart' show piecesText;
import '../desk.dart';
import '../language.dart';
import '../matcher.dart';
import '../reports.dart' show sumOf;
import '../sales_reports.dart';
import '../session.dart' show Stock;
import '../stock_reports.dart' show StockReport;
import '../unsaved.dart';
import 'asking.dart';
import 'chart.dart';
import 'entering.dart' show numbered;
import 'files.dart';
import 'motion.dart' show Meter;
import 'parts.dart';
import 'period.dart';
import 'places.dart';
import 'reports.dart' show ledgerOf;
import 'stock_reports.dart' show serialLedger, stockReport;

SalesReport? salesReportOf(Place place) => SalesReport.values.where((one) => one.key == place.key).firstOrNull;

/// One of the website's sales reports.
class SalesReportPage extends StatefulWidget {
  const SalesReportPage({super.key, required this.desk, required this.report});

  final Desk desk;
  final SalesReport report;

  @override
  State<SalesReportPage> createState() => _SalesReportPageState();
}

class _SalesReportPageState extends State<SalesReportPage> with Asking {
  @override
  Desk get desk => widget.desk;
  SalesReport get _report => widget.report;
  String get _today => desk.stage.today;

  // This month, as the website's page opens.
  late DateTimeRange _days = Period.month.of(_today);
  Pace _pace = Pace.month;
  String _typed = '';
  SalesTold? _told;

  @override
  void initState() {
    super.initState();
    load();
  }

  @override
  void load() {
    final days = _days;
    hear(
      (until) => desk.session.ask(
        _report.path,
        query: {
          'from': isoDay(days.start),
          'to': isoDay(days.end),
          if (_report == SalesReport.trend) 'granularity': _pace.name,
        },
        until: until,
      ),
      (answer) {
        final told = SalesTold.of(_report, days, answer, byLine: desk.stage.stock != Stock.serial);
        if (told == null) return false;
        _told = told;
        return true;
      },
    );
  }

  void _change(void Function() change) {
    change();
    _told = null;
    load();
  }

  bool get _empty => switch (_told) {
    final told? when _report == SalesReport.summary =>
      units(told.body['invoice_count']) == 0 && units(told.body['returns_count']) == 0,
    final told? => told.rows.isEmpty,
    null => true,
  };

  @override
  Widget build(BuildContext context) {
    final told = _told, title = Place.of(_report.key)!.label.now;
    final kept = told == null ? const <Json>[] : _kept(told);
    final trend = _report == SalesReport.trend, lines = trend ? kept.reversed.toList() : kept;
    // How long each is beside the longest.
    final most = lines.fold(0, (most, row) => amount(row['revenue']) > most ? amount(row['revenue']) : most);
    return Scaffold(
      appBar: AppBar(
        title: FittedBox(fit: BoxFit.scaleDown, child: Text(title)),
        actions: [
          if (told != null && !_empty && (kept.isNotEmpty || _report == SalesReport.summary))
            FilesButton(
              desk,
              title: title,
              ticket: told.ticket,
              files: salesFiles(told, kept.length == told.rows.length ? null : kept),
            ),
        ],
      ),
      body: LongPage(
        refresh: () async => load(),
        head: [
          PeriodBox(
            days: _days,
            today: _today,
            offers: const [Period.day, Period.before, Period.month, Period.last, Period.year],
            choose: (days) => _change(() => _days = days ?? Period.month.of(_today)),
          ),
          if (trend)
            Choices<Pace>(
              Pace.values,
              now: _pace,
              inset: 0,
              label: (pace) => pace.label.now,
              choose: (pace) => _change(() => _pace = pace),
            ),
          if (why case final why?) Retry(load, text: why.isEmpty ? null : why),
          if (asking && told == null) const Waiting(),
          if (told != null && _empty)
            Nothing(tr('No sale in this time.'), icon: Icons.inbox_outlined)
          else if (told != null) ...[
            Text(
              salesHead(_report, byLine: told.byLine).$2,
              style: Theme.of(context).textTheme.bodySmall
                  ?.copyWith(color: Theme.of(context).colorScheme.onSurfaceVariant),
            ),
            if (_report == SalesReport.summary) ..._summary(told.body) else if (kept.isNotEmpty) _sums(kept),
            if (trend)
              Card(child: TrendChart(Trend.told(_period, _pace, trendBars(told, _pace))))
            else if (told.rows.length > 5 || _typed.isNotEmpty)
              FindBox(tr('Search this list…'), (text) => setState(() => _typed = text), text: _typed),
            if (told.rows.isNotEmpty && kept.isEmpty)
              Nothing(tr('No entries match this query.'), icon: Icons.search_off),
          ],
        ],
        count: lines.length,
        line: (n) => _line(told!, lines[n], most),
      ),
    );
  }

  String get _period => {datedDay(isoDay(_days.start)), datedDay(isoDay(_days.end))}.join(' – ');

  /// With the minus of the other figures.
  String _rate(Object? percentage) => ltr(percent(percentage).replaceFirst('-', '−'));

  String _earned(int profit, Object? percentage) =>
      '${profit < 0 ? tr('Loss') : tr('Profit')} ${ltr(exact(profit.abs()))} · ${_rate(percentage)}';

  String _money(int cents) => ltr('${signOf(desk.stage.currency)} ${exact(cents)}');

  static const _named = ['item_name', 'customer_name', 'brand', 'category', 'vendor_name', 'serial_number'];

  List<Json> _kept(SalesTold told) {
    if (wordsOf(_typed).isEmpty) return told.rows;
    final found = {
      for (final one in find([
        for (final row in told.rows)
          Entry(
            row,
            '${row['item_name'] ?? row['customer_name'] ?? ''}',
            also: [
              for (final key in [..._named, 'serial_note', 'serial_comment']) '${row[key] ?? ''}',
              for (final key in const ['invoice_id', 'sales_invoice_id'])
                if (row[key] != null) '#${row[key]}',
            ],
          ),
      ], _typed))
        one.record,
    };
    return told.rows.where(found.contains).toList();
  }

  // ── What it comes to ────────────────────────────────────────────

  /// Of those that are shown, as on the website.
  Widget _sums(List<Json> rows) {
    int count(String key) => rows.fold(0, (all, row) => all + units(row[key]));
    final first = rows.first, wise = _report == SalesReport.saleWise, trend = _report == SalesReport.trend;
    final sale = sumOf(rows, wise ? 'sale_price' : 'revenue');
    final profit = sumOf(rows, wise ? 'profit_loss' : 'profit'), earned = tr('Profit');
    return Sums(
      [
        if (_report == SalesReport.register) ...[
          (tr('Invoices'), grouped(rows.length)),
          (tr('Units'), grouped(count('units'))),
          (tr('Amount'), _money(sumOf(rows, 'total_amount'))),
        ] else ...[
          // Those of a trend stand over its chart.
          if (!trend) (tr('Sale'), _money(sale)),
          if (wise || first.containsKey('cost')) (tr('Cost'), _money(sumOf(rows, wise ? 'purchase_price' : 'cost'))),
          if (wise || first.containsKey('profit')) ...[
            if (!trend) (earned, _money(profit)),
            if (sale != 0) (tr('Margin'), _rate(profit * 100 / sale)),
          ],
          (
            tr('Pieces'),
            grouped(
              !wise
                  ? count('units')
                  : first.containsKey('quantity')
                  ? count('quantity')
                  : rows.length,
            ),
          ),
          // A customer's invoices are their own; a product's stand with others.
          if (first.containsKey('invoices')) (tr('Invoices'), grouped(count('invoices'))),
        ],
      ],
      tones: {earned: toneOf(profit)},
    );
  }

  /// The totals of the days: what was sold, and what of it is cost and profit.
  List<Widget> _summary(Json body) {
    int cents(String key) => amount(body[key]);
    final sale = cents('net_sales'), cost = cents('total_cost'), profit = cents('gross_profit');
    return [
      Sums(
        [
          (tr('Net Sales'), _money(sale)),
          (tr('Cost of Sales'), _money(cost)),
          (tr('Gross Profit'), _money(profit)),
          (tr('Margin'), _rate(body['margin_pct'])),
        ],
        tones: {tr('Gross Profit'): toneOf(profit)},
      ),
      Section(
        title: tr('Cost and profit'),
        icon: Icons.pie_chart_outline,
        children: [SplitBar(cost: cost, profit: profit)],
      ),
      Section(
        title: tr('Details'),
        icon: Icons.format_list_bulleted,
        children: [
          Line(tr('Invoices'), figure: ltr(grouped(units(body['invoice_count'])))),
          Line(tr('Units Sold'), figure: ltr(grouped(units(body['units_sold'])))),
          Line(tr('Avg Invoice'), figure: ltr(exact(cents('avg_invoice')))),
          Line(
            tr('Returns'),
            about: counted(units(body['returns_count']), const Phrase('1 return'), const Phrase('%(n)s returns')),
            figure: ltr(exact(cents('returns_value'))),
            tone: cents('returns_value') == 0 ? null : Tone.bad,
          ),
        ],
      ),
    ];
  }

  // ── The lines ───────────────────────────────────────────────────

  Widget _line(SalesTold told, Json row, int most) => switch (_report) {
    SalesReport.saleWise => _sold(told, row),
    SalesReport.register => _invoice(row),
    SalesReport.trend => _time(row),
    _ => _share(row, most),
  };

  /// A product or a customer: what was sold of it, or to them, beside the most.
  Widget _share(Json row, int most) {
    final item = row['item_name'], name = '${item ?? row['customer_name'] ?? ''}';
    final revenue = amount(row['revenue']), profit = row['profit'], share = row['pct_of_total'];
    return Line(
      name.isEmpty ? '—' : apart(name),
      about: [
        if ('${row['brand'] ?? ''}'.isNotEmpty) apart('${row['brand']}'),
        if (row['invoices'] != null)
          counted(units(row['invoices']), const Phrase('1 invoice'), const Phrase('%(n)s invoices')),
        piecesText(units(row['units'])),
      ].join(' · '),
      figure: ltr(exact(revenue)),
      below: profit != null
          ? _earned(amount(profit), row['margin_pct'])
          : share != null
          ? tr('%(share)s of sales', {'share': percent(share)})
          : null,
      belowTone: profit == null ? null : toneOf(amount(profit)),
      meter: most <= 0 || revenue < 0 ? null : Meter(revenue / most, Theme.of(context).colorScheme.sale),
      tap: item != null ? stockReport(context, desk, const [StockReport.history], name) : ledgerOf(context, desk, name),
    );
  }

  /// One piece that was sold, or one line of an invoice.
  Widget _sold(SalesTold told, Json row) {
    final profit = amount(row['profit_loss']), serial = '${row['serial_number'] ?? row['serial_note'] ?? ''}'.trim();
    final customer = '${row['customer_name'] ?? ''}',
        vendor = '${row['vendor_name'] ?? ''}',
        pieces = units(row['quantity']);
    final invoice = row['invoice_id'];
    return Line(
      apart('${row['item_name'] ?? ''}'),
      about: [
        [
          if (invoice != null) numbered(Doc.sale, units(invoice)),
          if (serial.isNotEmpty) ltr(serial),
          if (pieces > 1) piecesText(pieces),
        ].join(' · '),
        [
          if (dayIn(row['sale_date']) case final day?) nearDay(day, _today),
          if (customer.isNotEmpty) apart(customer),
        ].join(' · '),
        [
          beside(tr('Cost'), ltr(exact(amount(row['purchase_price'])))),
          if (vendor.isNotEmpty) apart(vendor),
        ].join(' · '),
      ].where((text) => text.isNotEmpty).join('\n'),
      figure: ltr(exact(amount(row['sale_price']))),
      below: _earned(profit, row['profit_loss_percent']),
      belowTone: toneOf(profit),
      tap: invoice != null
          ? desk.maySee(Doc.sale)
                ? () => openDocument(context, desk, Doc.sale, units(invoice))
                : null
          : serialLedger(context, desk, serial),
    );
  }

  Widget _invoice(Json row) {
    final number = units(row['sales_invoice_id']), customer = '${row['customer_name'] ?? ''}';
    return Line(
      customer.isEmpty ? tr('Cash') : apart(customer),
      about: [
        numbered(Doc.sale, number),
        if (dayIn(row['invoice_date']) case final day?) nearDay(day, _today),
        piecesText(units(row['units'])),
      ].join(' · '),
      figure: ltr(exact(amount(row['total_amount']))),
      tap: desk.maySee(Doc.sale) ? () => openDocument(context, desk, Doc.sale, number) : null,
    );
  }

  Widget _time(Json row) {
    final profit = amount(row['profit']);
    return Line(
      switch (dayIn(row['period'])) {
        final day? => paceName(day, _pace),
        null => '${row['period']}',
      },
      about: [
        counted(units(row['invoices']), const Phrase('1 invoice'), const Phrase('%(n)s invoices')),
        piecesText(units(row['units'])),
      ].join(' · '),
      figure: ltr(exact(amount(row['revenue']))),
      below: '${profit < 0 ? tr('Loss') : tr('Profit')} ${ltr(exact(profit.abs()))}',
      belowTone: toneOf(profit),
    );
  }
}
