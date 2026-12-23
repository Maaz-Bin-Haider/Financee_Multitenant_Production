import 'amounts.dart';
import 'api.dart';
import 'figures.dart' show rowsOf;
import 'files.dart';
import 'language.dart';
import 'phone.dart' show Format;
import 'reports.dart' show fileOf, plain;

/// The Linked Expenses of the website's Invoices & Bills: each expense that
/// was paid, and the stock it was spent on. What stands in its files is what
/// static/js/landed_cost_reports.js writes there; test/website_cases.json holds
/// both sides to it.
class LinkedList {
  const LinkedList({required this.body, required this.asked, required this.today, required this.byItem, this.ticket});

  final Json body;

  /// What was asked for beside the days: names and values.
  final List<(String, String)> asked;
  final String today;

  /// A company that never sees a serial: seven columns, by bill.
  final bool byItem;
  final String? ticket;

  List<Json> get rows => rowsOf(body['rows']);
  Json get totals => body['totals'] is Json ? body['totals'] as Json : const {};

  static String _text(Object? value, bool sheet) => sheet ? bare(amount(value)) : full(amount(value));

  /// One expense as a line of a file: grouped amounts for reading, plain ones
  /// for a spreadsheet.
  List<String> cells(Json row, {required bool sheet}) {
    String money(Object? value) => _text(value, sheet);
    if (byItem) {
      return [
        '${row['posted_on'] ?? ''}',
        '${voucherKind(row)} ${voucherNumber(row)}',
        '${row['expense_party'] ?? ''}${'${row['paid_from'] ?? ''}'.isEmpty ? '' : ' (${tr('Paid from')}: ${row['paid_from']})'}',
        money(row['amount']),
        [
          for (final target in rowsOf(row['shown']))
            [
              _billName(target),
              if (vendorOf(row, target) case final vendor when vendor.isNotEmpty) ' · $vendor',
              if (units(row['targets']) > 1) ' (${money(target['amount'])})',
            ].join(),
          ..._more(row),
        ].join('; '),
        whereNow(row, money).join(' · '),
        [
          linkStatus(row),
          if (row['status'] == 'partial') '${tr('Not attached')}: ${money(row['remaining'])}',
        ].join(' · '),
      ];
    }
    return [
      '${row['posted_on'] ?? ''}',
      voucherNumber(row),
      '${row['expense_party'] ?? ''}',
      '${row['paid_from'] ?? ''}',
      money(row['amount']),
      money(row['attached']),
      money(row['remaining']),
      linkStatus(row),
      sourceOf(row),
      [
        for (final target in rowsOf(row['shown'])) '${targetName(target)} (${full(amount(target['amount']))})',
        ..._more(row),
      ].join('; '),
      money(row['in_hand']),
      money(row['on_sold']),
      money(row['on_returned']),
    ];
  }

  List<String> foot({required bool sheet}) {
    String money(Object? value) => _text(value, sheet);
    if (byItem) {
      return [
        tr('Total'),
        plain(totals['vouchers']),
        '',
        money(totals['amount']),
        '',
        whereNow(totals, money).join(' · '),
        if (amount(totals['remaining']) > 0) '${tr('Not attached')}: ${money(totals['remaining'])}' else '',
      ];
    }
    return [
      tr('Total'),
      plain(totals['vouchers']),
      '',
      '',
      money(totals['amount']),
      money(totals['attached']),
      money(totals['remaining']),
      '',
      '',
      '',
      money(totals['in_hand']),
      money(totals['on_sold']),
      money(totals['on_returned']),
    ];
  }

  List<String> get head => byItem
      ? [tr('Date'), tr('Voucher'), tr('Expense'), tr('Amount'), tr('Attached to'), tr('Where it is now'), tr('Status')]
      : [
          tr('Date'),
          tr('Reference'),
          tr('Expense account'),
          tr('Paid from'),
          tr('Expense amount'),
          tr('Attached to stock'),
          tr('Not attached'),
          tr('Status'),
          tr('Source'),
          tr('Attached to'),
          tr('On stock in hand'),
          tr('On sold stock'),
          tr('On stock returned to vendor'),
        ];

  List<FileOffer> get files {
    final name = '${fileOf(tr('Linked Expenses'))}_$today';
    final table = {
      'look': 'stock',
      'title': tr('Linked Expenses'),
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
      'head': head,
      'rows': [for (final row in rows) cells(row, sheet: false)],
      'csvRows': [for (final row in rows) cells(row, sheet: true)],
      'foot': [foot(sheet: false)],
      'footCsv': [foot(sheet: true)],
    };
    FileOffer file(Format format, String how) => FileOffer(
      format: format,
      needs: format == Format.pdf ? 'pdf_export.reports' : 'excel_export',
      name: '$name.${format.name}',
      scripts: 'table',
      document: {
        'filename': '$name.${format.name}',
        how: [
          'FinanceeReportTable',
          format.name,
          [table],
        ],
      },
    );
    return [file(Format.pdf, 'drawn'), file(Format.csv, 'made')];
  }
}

List<String> _more(Json row) => [
  if (units(row['targets']) - rowsOf(row['shown']).length case final hidden when hidden > 0) '+$hidden ${tr('more')}',
];

String _billName(Json target) =>
    '${target['opening'] == true ? tr('Opening stock') : tr('Purchase bill')} #${plain(target['bill_id'])}';

/// What an expense was spent on: a serial, a bill or an opening stock.
String targetName(Json target) =>
    target['target'] == 'serial' ? '${tr('Serial')} ${target['serial']}' : _billName(target);

String voucherNumber(Json row) =>
    '${row['reference_no'] ?? ''}'.isEmpty ? '#${plain(row['id'])}' : '${row['reference_no']}';

String voucherKind(Json row) => switch (row['kind']) {
  'charge' => tr('Shipping on the bill'),
  'payment' => tr('Payment'),
  'contra' => tr('Contra entry'),
  final other => '$other',
};

/// Whose bill it is, where the server says so.
String vendorOf(Json row, Json target) =>
    [
      for (final bill in rowsOf(row['bills']))
        if (bill['bill_id'] == target['bill_id']) '${bill['vendor'] ?? ''}',
    ].firstOrNull ??
    '';

String linkStatus(Json row) => [
  statusOfLink('${row['status'] ?? ''}'),
  if (row['eligible'] == false) tr('No longer an expense account'),
].join(' · ');

String statusOfLink(String status) => switch (status) {
  'unattached' => tr('Not attached'),
  'partial' => tr('Partly attached'),
  'attached' => tr('Attached'),
  _ => status,
};

String sourceOf(Json row) => switch (row['source']) {
  'bill' => tr('Shipping on the bill'),
  'manual' => tr('Attached by hand'),
  _ => '',
};

/// Where the stock is by now that an expense was spent on.
List<String> whereNow(Json row, String Function(Object? value) money) => [
  for (final (name, value) in [
    (tr('In stock'), row['in_hand']),
    (tr('Sold'), row['on_sold']),
    (tr('Returned to vendor'), row['on_returned']),
  ])
    if (amount(value) != 0) '$name ${money(value)}',
];
