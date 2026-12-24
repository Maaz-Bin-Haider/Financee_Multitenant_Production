import 'dart:convert';

import 'package:material_ui/material_ui.dart' show DateTimeRange;

import 'amounts.dart';
import 'api.dart';
import 'figures.dart' show rowsOf;
import 'files.dart';
import 'language.dart';
import 'phone.dart' show Format;
import 'shelf.dart';
import 'unsaved.dart' show Doc;

/// The website's accounts reports. Every figure is the server's; the files are
/// made of the same rows as the website makes them of
/// (static/js/accounts_reports.js), which test/website_cases.json holds.
enum Report {
  ledger('detailed-ledger/', party: true, dated: true),
  ledger2('detailed-ledger2/', party: true, dated: true),
  cash('cash-ledger/', dated: true),
  trial('trial-balance/?include_totals=1', sums: ['total_debit', 'total_credit', 'balance']),
  receivable('accounts-receivable/', sums: ['balance']),
  payable('accounts-payable/', sums: ['balance']),
  banks('bank-accounts/', sums: ['debit_balance', 'credit_balance'], decimals: true),
  expenses('expenses/', sums: ['balance', 'spent', 'closing_balance'], decimals: true);

  const Report(this._address, {this.party = false, this.dated = false, this.sums = const [], this.decimals = false});

  final String _address;

  /// Whether it is of one party, and whether it always has a first and a last
  /// day.
  final bool party;
  final bool dated;

  /// The columns that are added up, where it has them.
  final List<String> sums;

  /// Whether its files always write these with two decimals.
  final bool decimals;

  String get path => '/accountsReports/$_address';

  static Report? of(String key) => values.asNameMap()[key];
}

/// The first day of a report from the beginning, as on the website.
const beginning = '2000-01-01';

/// What was asked: of whom, and of which days. No days is the balances of now,
/// and in a report that has days, all of them.
typedef Asked = ({Report report, String party, DateTimeRange? days});

/// The question as the server is asked it.
Reading askedOf(Asked asked, String today) => reading(
  asked.report.path,
  send: {
    if (asked.report.party) 'party_name': asked.party,
    if (asked.report.dated || asked.days != null) ...{
      'from_date': asked.days == null ? beginning : isoDay(asked.days!.start),
      'to_date': asked.days == null ? today : isoDay(asked.days!.end),
    },
  },
);

/// What the server answered to it.
class Told {
  const Told._(this.asked, this.today, this.rows, this.totals, this.ticket);

  /// Null for an answer that is no report.
  static Told? of(Asked asked, String today, Answer answer) {
    final data = answer.data;
    final rows = data is Json ? data[asked.report == Report.trial ? 'rows' : 'accounts'] : data;
    if (rows is! List) return null;
    return Told._(
      asked,
      today,
      rowsOf(rows),
      data is Json && data['totals'] is Json ? data['totals'] as Json : const {},
      answer.ticket,
    );
  }

  final Asked asked;
  final String today;
  final List<Json> rows;

  /// Of the whole journal, with the trial balance.
  final Json totals;
  final String? ticket;

  Report get report => asked.report;
  String get from => switch (asked.days) {
    final days? => isoDay(days.start),
    null => beginning,
  };
  String get to => switch (asked.days) {
    final days? => isoDay(days.end),
    null => today,
  };

  /// The balance brought forward: the first row of a ledger that has one, and
  /// the one row without a journal.
  Json? get opening =>
      rows.isNotEmpty && rows.first.containsKey('journal_id') && rows.first['journal_id'] == null ? rows.first : null;

  /// Without it.
  List<Json> get entries => opening == null ? rows : rows.sublist(1);

  /// What a ledger comes to at its end.
  int get closing => rows.isEmpty ? 0 : balanceOf(rows.last);
}

/// What an account stood at after an entry of a ledger.
int balanceOf(Json row) => amount(row['running_balance'] ?? row['balance']);

int sumOf(Iterable<Json> rows, String key) => total([for (final row in rows) amount(row[key])]);

/// A figure of the server's as the website's page writes it: 499372.0 is 499372
/// there, whatever a phone or a test makes of it.
String plain(Object? value) => switch (value) {
  null => '',
  final num number when number == number.truncate() => '${number.toInt()}',
  _ => '$value',
};

/// "Dr" for what is owed to the company, "Cr" for what it owes.
String sideOf(int cents) => cents > 0
    ? tr('Dr')
    : cents < 0
    ? tr('Cr')
    : '';

/// What the books call an account, in the app's language.
String accountType(String type) => switch (type) {
  'Accounts Receivable' => tr('Accounts Receivable'),
  'Accounts Payable' => tr('Accounts Payable'),
  'Expense Party' => tr('Expense'),
  'Asset' => tr('Asset'),
  'Liability' => tr('Liability'),
  'Equity' => tr('Equity'),
  'Revenue' => tr('Revenue'),
  'Expense' => tr('Expense'),
  _ => type,
};

/// The books' own accounts, by the names every company has them under.
String accountName(String name) => switch (name) {
  'Cash' => tr('Cash'),
  'Accounts Receivable' => tr('Accounts Receivable'),
  'Accounts Payable' => tr('Accounts Payable'),
  'Inventory' => tr('Inventory'),
  "Owner's Capital" => tr("Owner's Capital"),
  'Opening Balance' => tr('Opening Balance'),
  'Retained Earnings' => tr('Retained Earnings'),
  'Sales Revenue' => tr('Sales Revenue'),
  'Cost of Goods Sold' => tr('Cost of Goods Sold'),
  _ => name,
};

/// The words the books themselves write for an entry (tenancy/sql), in the
/// app's language; what someone typed stays as it is.
String described(String text) {
  final document = RegExp(r'^(Sale Invoice|Purchase Invoice|Sales? Return|Purchase Return) (\d+)$').firstMatch(text);
  if (document != null) {
    final [kind, number] = document.groups([1, 2]);
    return '${(_kinds[kind]?.$1 ?? Doc.saleReturn).named.now} ${ltr('#$number')}';
  }
  final about = RegExp(
    r'^(?:Opening Balance for (.+)|Shipping on purchase bill #(\d+)|Month-End Close ([\d-]+)|Opening Stock \(Vendor: (.+)\))$',
  ).firstMatch(text);
  return switch (about?.groups([1, 2, 3, 4])) {
    [final name?, _, _, _] => tr('Opening Balance for %(name)s', {'name': name}),
    [_, final number?, _, _] => tr('Shipping on purchase bill #%(number)s', {'number': number}),
    [_, _, final month?, _] => tr('Month-End Close %(month)s', {'month': month}),
    [_, _, _, final name?] => tr('Opening Stock (Vendor: %(name)s)', {'name': name}),
    _ => switch (text) {
      'Opening Cash in Hand' => tr('Opening Cash in Hand'),
      'Opening Stock' => tr('Opening Stock'),
      'Owner Withdrawal' => tr('Owner Withdrawal'),
      'Owner Capital Injection' => tr('Owner Capital Injection'),
      "Reclassify Opening Balance to Owner's Capital" => tr("Reclassify Opening Balance to Owner's Capital"),
      _ => text,
    },
  };
}

/// What a row of a Detailed Ledger is of: the kind by the server's word for it,
/// and what holds its number, its day and the other side.
const _kinds = <String, (Doc, String, String, List<String>)>{
  'Sale Invoice': (Doc.sale, 'sales_invoice_id', 'invoice_date', ['customer']),
  'Purchase Invoice': (Doc.purchase, 'purchase_invoice_id', 'invoice_date', ['vendor']),
  'Receipt': (Doc.receipt, 'receipt_id', 'receipt_date', ['party']),
  'Payment': (Doc.payment, 'payment_id', 'payment_date', ['party']),
  'Sale Return': (Doc.saleReturn, 'sales_return_id', 'return_date', ['customer']),
  'Purchase Return': (Doc.purchaseReturn, 'purchase_return_id', 'return_date', ['vendor']),
  'Contra Entry': (Doc.contra, 'contra_id', 'contra_date', ['from_party', 'to_party']),
};

/// An entry of a Detailed Ledger, with what it is made of.
class Entered {
  const Entered._(this.row, this.details, this.doc, this.number, this.day, this.parties);

  /// Null for a row that says no more than its own line.
  static Entered? of(Json row) {
    final said = row['invoice_details'];
    Object? details = said;
    if (said is String) {
      try {
        details = jsonDecode(said);
      } on FormatException {
        return null;
      }
    }
    if (details is! Json) return null;
    final kind = _kinds['${details['type']}'];
    if (kind == null) return null;
    final (doc, number, day, sides) = kind;
    return Entered._(row, details, doc, units(details[number]), '${details[day] ?? row['entry_date']}', [
      for (final side in sides)
        if ('${details[side] ?? ''}'.isNotEmpty) '${details[side]}',
    ]);
  }

  final Json row;
  final Json details;
  final Doc doc;
  final int number;
  final String day;
  final List<String> parties;

  int get total => amount(details['total_amount'] ?? details['amount']);

  /// Its items, those of one name and price together. A return of a company
  /// that keeps its stock by serial number names each piece on its own.
  List<({String item, int pieces, int price, int total, List<String> serials})> get lines {
    final found = <(String, int), ({List<int> counts, List<int> totals, List<String> serials})>{};
    for (final line in rowsOf(details['items'])) {
      final price = amount(line['unit_price'] ?? line['sold_price']);
      final pieces = line['qty'] == null ? 1 : units(line['qty']);
      final one = found.putIfAbsent(('${line['item_name'] ?? ''}', price), () => (counts: [], totals: [], serials: []));
      one.counts.add(pieces);
      one.totals.add(line['line_total'] == null ? price * pieces : amount(line['line_total']));
      one.serials.addAll([
        if ('${line['serial_number'] ?? ''}'.isNotEmpty) '${line['serial_number']}',
        for (final serial in rowsOf(line['serials']))
          [
            '${serial['serial'] ?? ''}',
            if ('${serial['comment'] ?? ''}'.isNotEmpty) '(${serial['comment']})',
          ].where((part) => part.isNotEmpty).join(' '),
      ]);
    }
    return [
      for (final MapEntry(key: (item, price), value: one) in found.entries)
        (
          item: item,
          pieces: one.counts.fold(0, (sum, n) => sum + n),
          price: price,
          total: one.totals.fold(0, (sum, n) => sum + n),
          serials: one.serials,
        ),
    ];
  }
}

// ── The files ───────────────────────────────────────────────

/// The name, and what stands beside it at the top of every page.
({String title, String about, List<List<Object>> filters}) headOf(Told told) {
  // The scripts write a day the way the website writes it in this language.
  Json day(String iso) => {'day': iso};
  final Told(:report, :from, :to) = told;
  return switch (report) {
    Report.cash => (
      title: tr('Cash Ledger'),
      about: tr('Cash account transactions'),
      filters: [
        [tr('From'), day(from)],
        [tr('To'), day(to)],
      ],
    ),
    Report.ledger || Report.ledger2 => (
      title: tr('Party Ledger'),
      about: tr('Account statement for %(value0)s', {'value0': told.asked.party}),
      filters: [
        [tr('Party'), told.asked.party],
        [tr('From'), day(from)],
        [tr('To'), day(to)],
      ],
    ),
    Report.trial => (title: tr('Trial Balance'), about: tr('Summary of all account balances'), filters: const []),
    Report.receivable => (
      title: tr('Accounts Receivable'),
      about: tr('Outstanding amounts owed to us'),
      filters: const [],
    ),
    Report.payable => (title: tr('Accounts Payable'), about: tr('Outstanding amounts we owe'), filters: const []),
    Report.banks => (title: tr('Bank Accounts'), about: '', filters: const []),
    Report.expenses => (
      title: tr('Expenses'),
      about: told.asked.days == null
          ? tr('Current balances')
          : from == to
          ? tr('One day')
          : tr('Date range'),
      filters: [
        if (told.asked.days != null)
          if (from == to)
            [tr('Date'), day(from)]
          else ...[
            [tr('From Date'), day(from)],
            [tr('To Date'), day(to)],
          ],
      ],
    ),
  };
}

/// The report as web/report_table.js takes it: of the entries a search left, as
/// on the website, or of all of them.
Json tableOf(Told told, [Iterable<Json>? shown]) {
  final Told(:report, :totals) = told;
  final kept = shown?.toSet(), rows = kept == null ? told.rows : told.rows.where(kept.contains).toList();
  final (:title, :about, :filters) = headOf(told);
  final keys = [
    if (rows.isNotEmpty)
      for (final key in rows.first.keys)
        if (key != 'created_by') key,
  ];
  final sums = [
    for (final key in keys)
      if (report.sums.contains(key)) key,
  ];
  final label = sums.isEmpty ? 0 : keys.indexOf(sums.first);
  return {
    'look': 'accounts',
    'title': title,
    'about': about,
    'filters': filters,
    // The website has a word of its own for the names of its expenses.
    'head': [
      for (final key in keys) _unnamed(key) ?? {'key': report == Report.expenses && key == 'name' ? 'expense' : key},
    ],
    'rows': [
      for (final row in rows)
        [
          for (final key in keys)
            (key == 'description' && row == told.opening
                    ? tr('Opening Balance')
                    : report.decimals && sums.contains(key)
                    ? bare(amount(row[key]))
                    : language == Language.en
                    ? plain(row[key])
                    : _worded(key, row))
                .trim(),
        ],
    ],
    if (label > 0)
      'foot': [
        [
          {'content': totals.isEmpty ? tr('Displayed totals') : tr('Full journal totals'), 'colSpan': label},
          for (final key in keys.skip(label))
            {
              'content': sums.contains(key) ? full(totals.isEmpty ? sumOf(rows, key) : amount(totals[key])) : '',
              'colSpan': 1,
            },
        ],
      ],
  };
}

/// The column names the website's own list (static/js/locale_ui.js) leaves in
/// English in every language.
String? _unnamed(String key) => switch (key) {
  'code' => tr('code'),
  'total_debit' => tr('total debit'),
  'total_credit' => tr('total credit'),
  _ => null,
};

/// The books' own words in the app's language, which the website's files leave
/// in English; what someone typed stays as it is.
String _worded(String key, Json row) => switch (key) {
  'type' || 'account_type' => accountType(plain(row[key])),
  'description' => described(plain(row[key])),
  'name' when row['code'] != null => accountName(plain(row[key])),
  _ => plain(row[key]),
};

/// A name as the website makes a file's of it.
String fileOf(String title) => title.replaceAll(RegExp(r'\s+'), '_');

/// The files the website gives out with it, by the switches it has them under.
List<FileOffer> filesOf(Told told, [Iterable<Json>? shown]) {
  FileOffer file(Format format, String name, String scripts, Json made, {String label = ''}) => FileOffer(
    format: format,
    needs: format == Format.pdf ? 'pdf_export.reports' : 'excel_export',
    name: name,
    label: label,
    scripts: scripts,
    document: {'filename': name, ...made},
  );
  if (told.report == Report.ledger2) {
    final Told(:from, :to) = told;
    final party = told.asked.party;
    final name = 'Ledger_${fileOf(party)}_$from';
    final ledger = {'rows': told.rows, 'party': party, 'from': from, 'to': to};
    Json drawn(bool details) => {
      'drawn': [
        'FinanceeLedgerFiles',
        'pdf',
        [ledger, details],
      ],
    };
    return [
      file(Format.pdf, '${name}_${to}_Summary.pdf', 'ledger', drawn(false), label: tr('Summary')),
      file(Format.pdf, '${name}_${to}_Detailed.pdf', 'ledger', drawn(true), label: tr('With details')),
      file(Format.csv, '$name.csv', 'ledger', {
        'made': [
          'FinanceeLedgerFiles',
          'csv',
          [ledger],
        ],
      }),
    ];
  }
  final table = tableOf(told, shown);
  return tableFiles(table, '${fileOf(table['title'] as String)}_${told.today}');
}

/// A table as a PDF and as a list for Excel.
List<FileOffer> tableFiles(Json table, String name) => [
  for (final (format, how) in const [(Format.pdf, 'drawn'), (Format.csv, 'made')])
    FileOffer(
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
    ),
];
