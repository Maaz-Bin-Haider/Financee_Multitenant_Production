import 'amounts.dart';
import 'api.dart';
import 'deals.dart' show Need;
import 'figures.dart' show rowsOf;
import 'files.dart';
import 'language.dart';
import 'reports.dart' show accountName, plain;
import 'typed.dart';
import 'unsaved.dart';

/// What the owner puts into the company and takes out of it
/// (owner_equity/views.py). An entry is added or deleted, and never changed.
class EquityEntry extends Unsaved {
  EquityEntry({required this.day}) : super(Doc.ownerEquity);

  EquityEntry.kept(Json kept)
    : day = kept['day'] as String,
      injection = kept['injection'] as bool,
      account = kept['account'] as String,
      amount = kept['amount'] as String,
      note = kept['note'] as String,
      super.kept(Doc.ownerEquity, kept);

  /// The account the website's page begins with.
  static const usual = "Owner's Capital";

  /// Money in; otherwise it is taken out.
  bool injection = false;
  String account = usual;
  String amount = '';
  String day;
  String note = '';

  void set(void Function() change) {
    change();
    changed();
  }

  int get cents => priceOf(amount).cents;
  PriceProblem? get problem => priceOf(amount).problem;

  @override
  bool get empty => amount.trim().isEmpty && note.trim().isEmpty;

  @override
  String get about => [equityKind(injection: injection), if (cents > 0) ltr(exact(cents))].join(' · ');

  List<Need> get needs => [
    if (cents <= 0 || problem != null) (text: tr('Enter an amount greater than 0.'), spot: this),
  ];

  @override
  Json toJson() => {
    ...super.toJson(),
    'day': day,
    'injection': injection,
    'account': account,
    'amount': amount,
    'note': note,
  };

  @override
  Json get data => {
    'direction': injection ? 'injection' : 'withdrawal',
    'equity_account': account,
    'amount': priceSent(cents),
    'txn_date': day,
    'description': note.trim(),
  };
}

String equityKind({required bool injection}) => injection ? tr('Injection') : tr('Withdrawal');

bool isInjection(Json row) => row['direction'] != 'withdrawal';

/// Money in is more than nought, and money out less.
int equityMoved(Json row) => isInjection(row) ? amount(row['amount']) : -amount(row['amount']);

/// All of the owner's entries, the latest first, and what they come to.
class Equity {
  const Equity._(this.body, this.ticket);

  static Equity? of(Answer answer) =>
      answer.code == 200 && answer.body['transactions'] is List ? Equity._(answer.body, answer.ticket) : null;

  final Json body;
  final String? ticket;

  List<Json> get rows => rowsOf(body['transactions']).toList();

  List<(String, Object?)> get sums => [
    (tr('Capital injected'), body['total_injections']),
    (tr('Withdrawn'), body['total_withdrawals']),
    (tr('Net contributed'), body['net_contributed']),
  ];

  /// As static/js/owner_equity.js makes them: always of all the entries.
  List<FileOffer> files(String today) => logFiles(
    'owner_equity_$today',
    title: tr('Owner Equity — Withdrawals & Capital'),
    head: [tr('Date'), tr('Type'), tr('Account'), tr('Amount'), tr('Note')],
    rows: [
      for (final row in rows)
        [
          '${row['txn_date']}',
          equityKind(injection: isInjection(row)),
          accountName('${row['account']}'),
          '${isInjection(row) ? '+' : '-'}${full(amount(row['amount']))}',
          '${row['description'] ?? ''}',
        ],
    ],
    list: [
      for (final row in rows)
        [
          '${row['txn_date']}',
          // The website's list has the word the server uses.
          language == Language.en ? '${row['direction']}' : equityKind(injection: isInjection(row)),
          accountName('${row['account']}'),
          '${isInjection(row) ? '' : '-'}${plain(row['amount'])}',
          '${row['description'] ?? ''}',
        ],
    ],
    sums: sums,
  );
}
