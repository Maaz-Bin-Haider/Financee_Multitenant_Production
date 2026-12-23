import 'amounts.dart';
import 'api.dart';
import 'figures.dart' show rowsOf;
import 'files.dart';
import 'language.dart';
import 'reports.dart' show plain;

/// A month whose profit is moved into Retained Earnings, or can be
/// (month_close/views.py).
extension type const Month(Json row) {
  int get _year => units(row['year']);
  int get _month => units(row['month']);

  /// Its first day and its last.
  String get first => isoDay(DateTime(_year, _month));
  String get last => isoDay(DateTime(_year, _month + 1, 0));

  int get profit => amount(row['profit']);

  /// The moment it was closed at.
  String get closed => '${row['closed_at'] ?? ''}';

  Json get named => {'year': _year, 'month': _month};
}

/// The months of a company, the latest first: those that are still open, and
/// those that are closed.
class Months {
  const Months._(this.body, this.ticket);

  static Months? of(Answer answer) =>
      answer.code == 200 && answer.body['closed'] is List ? Months._(answer.body, answer.ticket) : null;

  final Json body;
  final String? ticket;

  List<Month> get open => [for (final row in rowsOf(body['open'])) Month(row)];
  List<Month> get closed => [for (final row in rowsOf(body['closed'])) Month(row)];

  List<(String, Object?)> get sums => [
    (tr('Total profit recognised'), body['total_closed_profit']),
    (tr('Retained Earnings balance'), body['retained_earnings_balance']),
  ];

  static const _figures = ['sales', 'cogs', 'expenses', 'profit'];

  /// As static/js/month_close.js makes them: of the closed months.
  List<FileOffer> files(String today) => logFiles(
    'month_end_close_$today',
    title: tr('Month-End Close — Profit Log'),
    head: [tr('Month'), tr('Sales'), tr('COGS'), tr('Expenses'), tr('Profit'), tr('Closed on')],
    figures: const [1, 2, 3, 4],
    rows: [
      for (final one in closed)
        [
          {'month': one.first},
          for (final name in _figures) full(amount(one.row[name])),
          {'day': one.closed},
        ],
    ],
    list: [
      for (final one in closed)
        [
          {'month': one.first},
          for (final name in _figures) plain(one.row[name]),
          {'day': one.closed},
        ],
    ],
    sums: sums,
  );
}
