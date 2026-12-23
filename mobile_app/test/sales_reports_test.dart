// The sales and the monthly reports: what their files hold is what the
// website's own scripts make of the same answers (tool/website_cases.js writes
// website_cases.json).
import 'package:financee_go/api.dart';
import 'package:financee_go/board.dart' show Pace;
import 'package:financee_go/language.dart' show printedDay;
import 'package:financee_go/monthly_reports.dart';
import 'package:financee_go/phone.dart' show Format;
import 'package:financee_go/sales_reports.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:intl/date_symbol_data_local.dart';
import 'package:material_ui/material_ui.dart' show DateTimeRange;

import 'beside_website.dart';

SalesTold told(Json one) => SalesTold.of(
  SalesReport.values.firstWhere((report) => report.key == one['report']),
  daysOf(one)!,
  Answer(200, one['answer']),
  byLine: one['lines'] == true,
)!;

/// What web/figure_files.js makes of a list for Excel.
String listed(List<Object?> rows) => [
  for (final row in rows.cast<List<Object?>>()) [for (final one in row) '"${'$one'.replaceAll('"', '""')}"'].join(','),
].join('\n');

void main() {
  setUpAll(() => initializeDateFormatting('en'));

  test('a sales report has the files the website makes', () {
    for (final one in cases('sales')) {
      final [pdf, csv] = salesFiles(told(one));
      final name = '${one['report']} ${one['lines'] ?? ''}';
      expect(given(pdf, 'drawn'), one['file'], reason: name);
      expect(listed(given(csv, 'made')! as List), one['csv'], reason: name);
      expect((pdf.name, csv.name), ((one['name'] as String).replaceFirst(RegExp(r'csv$'), 'pdf'), one['name']));
      expect((pdf.needs, csv.needs), ('pdf_export.reports', 'excel_export'));
    }
  });

  test('the totals are those of the rows a search leaves', () {
    final one = cases('sales').firstWhere((one) => one['report'] == 'customer_profitability');
    final asked = told(one);
    final file = given(salesFiles(asked, [asked.rows.last]).first, 'drawn')! as Json;
    expect((file['rows'] as List).length, 1);
    expect(file['foot'], ['Total', '1', '1', '4,600.00', '5,000.00', '-400.00', '']);
  });

  test('an answer that is no report is none', () {
    final days = DateTimeRange(start: DateTime(2026, 12), end: DateTime(2026, 12, 22));
    SalesTold? of(SalesReport report, int code, Object? body) =>
        SalesTold.of(report, days, Answer(code, body), byLine: false);
    expect(of(SalesReport.trend, 200, {'rows': <Object?>[]}), isNotNull);
    expect(of(SalesReport.trend, 200, {'error': 'x'}), isNull);
    expect(of(SalesReport.trend, 400, {'rows': <Object?>[]}), isNull);
    expect(of(SalesReport.summary, 200, {'rows': <Object?>[]}), isNull);
    expect((Position.of(const Answer(200, {'error': 'x'})), Income.of(const Answer(200, '<html>'))), (null, null));
  });

  test('a trend keeps the days, weeks and months without a sale', () {
    SalesTold over(DateTime from, DateTime to, List<String> days) => SalesTold.of(
      SalesReport.trend,
      DateTimeRange(start: from, end: to),
      Answer(200, {
        'rows': [
          for (final day in days) {'period': day, 'revenue': 10.5, 'profit': -1},
        ],
      }),
      byLine: false,
    )!;
    List<(String, int, int)> bars(SalesTold told, Pace pace) => [
      for (final one in trendBars(told, pace)) (one.day, one.sale, one.profit),
    ];
    expect(bars(over(DateTime(2026, 12), DateTime(2026, 12, 3), ['2026-12-02']), Pace.day), [
      ('2026-12-01', 0, 0),
      ('2026-12-02', 1050, -100),
      ('2026-12-03', 0, 0),
    ]);
    // A week begins on its Monday, also where the days asked for begin later.
    expect(bars(over(DateTime(2026, 12, 2), DateTime(2026, 12, 14), ['2026-11-30', '2026-12-14']), Pace.week), [
      ('2026-11-30', 1050, -100),
      ('2026-12-07', 0, 0),
      ('2026-12-14', 1050, -100),
    ]);
    expect(bars(over(DateTime(2026, 10, 31), DateTime(2027, 2), ['2026-12-01', '2027-02-01']), Pace.month), [
      ('2026-10-01', 0, 0),
      ('2026-11-01', 0, 0),
      ('2026-12-01', 1050, -100),
      ('2027-01-01', 0, 0),
      ('2027-02-01', 1050, -100),
    ]);
  });

  test("the two monthly reports' PDFs are the website's", () {
    for (final one in cases('monthly')) {
      final answer = Answer(200, one['answer']), site = one['file'] as Json;
      final [file] = one['report'] == 'position' ? Position.of(answer)!.files : Income.of(answer)!.files;
      final made = given(file, 'drawn')! as Json;
      expect({
        ...made,
        'about': [for (final part in made['about'] as List) part is Json ? printedDay('${part['day']}') : part].join(),
      }, site);
      expect((file.name, file.format, file.needs), (one['name'], Format.pdf, 'pdf_export.reports'));
    }
  });

  test('a loss is one, and a company that enters by quantity is told the cost of what it sold', () {
    final [loss, even, bySold] = [
      for (final one in cases('monthly'))
        if (one['report'] == 'income') Income(one['answer'] as Json),
    ];
    expect((loss.netName, even.netName, loss.bySold), ('Net Loss', 'Net Profit', false));
    expect(
      (bySold.bySold, bySold.cost.title, bySold.cost.lines.last.name),
      (true, 'Cost of Goods Sold', 'Gross Profit'),
    );
  });
}
