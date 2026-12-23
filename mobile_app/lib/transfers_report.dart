import 'amounts.dart';
import 'api.dart';
import 'figures.dart' show rowsOf;
import 'files.dart';
import 'language.dart';
import 'reports.dart' show fileOf, plain, tableFiles;
import 'stock_reports.dart' show moveOf;

/// The Stock Transfers report: every piece that was shipped between two
/// locations. What stands in its files is what
/// static/js/stock_location_reports.js writes there.
class TransfersTold {
  const TransfersTold({required this.body, required this.asked, required this.today, this.ticket});

  final Json body;

  /// What was asked for beside the days: names and values.
  final List<(String, String)> asked;
  final String today;
  final String? ticket;

  List<Json> get rows => rowsOf(body['rows']);
  Json get totals => body['totals'] is Json ? body['totals'] as Json : const {};

  /// How many there are, where the server sends the first of them only.
  int? get more => units(totals['pieces']) > rows.length ? units(totals['pieces']) : null;

  List<(String, int)> get counts => [
    (tr('Pieces'), units(totals['pieces'])),
    (tr('Transfers'), units(totals['transfers'])),
    (tr('In shipping'), units(totals['in_shipping'])),
    (tr('Received'), units(totals['received'])),
    (tr('Cancelled'), units(totals['cancelled'])),
    if (units(totals['dropped']) > 0) (tr('No longer in stock'), units(totals['dropped'])),
  ];

  List<FileOffer> files([List<Json>? shown]) => tableFiles({
    'look': 'stock',
    'title': tr('Stock Transfers'),
    'about': '',
    'filters': [
      [
        tr('From Date'),
        {'day': '${body['from']}'},
      ],
      [
        tr('To Date'),
        {'day': '${body['to']}'},
      ],
      for (final (name, value) in asked) [name, value],
    ],
    'head': [
      tr('Transfer'),
      tr('Ship date'),
      tr('From location'),
      tr('To location'),
      tr('Item'),
      tr('Serial'),
      tr('Status'),
      tr('Received on'),
      tr('Days in shipping'),
    ],
    'rows': [
      for (final row in shown ?? rows)
        [
          for (final key in const ['transfer_no', 'ship_date', 'from', 'to', 'item_name', 'serial']) plain(row[key]),
          moveOf(row),
          plain(row['received_on']),
          plain(row['days']),
        ],
    ],
  }, '${fileOf(tr('Stock Transfers'))}_$today');
}
