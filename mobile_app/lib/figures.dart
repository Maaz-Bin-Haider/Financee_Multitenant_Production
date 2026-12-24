import 'package:flutter/foundation.dart';

import 'amounts.dart';
import 'api.dart';
import 'session.dart';

/// A part of the dashboard: who sees it, by the website's own rules
/// (templates/home_templtes/home_dashboard.html).
enum Part {
  sales('dashboard.sales_overview', ['view_dash_sales_profit']),
  expenses('dashboard.expenses', ['view_dash_expense_tracking']),
  stock('dashboard.stock_overview', ['view_dash_stock_overview']),
  cash('dashboard.cash_balance', ['view_accounts_reports_page']),
  balances('dashboard.balances', ['view_accounts_reports_page', 'view_company_valuation']),
  names('dashboard.balances', ['view_party']),
  ages('dashboard.receivables_aging', ['view_dash_receivables_aging']),
  entries('dashboard.recent_transactions', ['view_dash_recent_transactions']),
  best('dashboard.top_parties', ['view_dash_top_parties']),
  alerts('dashboard.smart_alerts', ['view_dash_smart_alerts']),
  drafts('draft_invoices.dashboard_card', ['view_dash_draft_reservations']),

  /// What the stock cost: also for those who may open its report.
  worth('stock_reports.stock_worth', ['view_stock_reports_page', 'view_stock_worth_report']);

  const Part(this.feature, this.rights);

  final String feature;
  final List<String> rights;

  bool shownTo(SignedIn stage) =>
      stage.on('dashboard') && stage.on(feature) && rights.every(stage.may) && (this != worth || stock.shownTo(stage));
}

/// One question to the website's dashboard.
@immutable
class Ask {
  Ask(this.part, String path, [Map<String, String> query = const {}])
    : address = Uri(path: '/home/api/$path', queryParameters: query.isEmpty ? null : query).toString();

  final Part part;
  final String address;

  @override
  bool operator ==(Object other) => other is Ask && other.address == address;
  @override
  int get hashCode => address.hashCode;
}

/// Every question the dashboard has, as the website asks them.
class Asks {
  Asks(this.today);

  /// The server's day.
  final String today;

  late final sold = Ask(Part.sales, 'dash/sales/today/');

  /// From the first of the month, and yesterday where that was the month before.
  late final soldThisMonth = () {
    final month = Span.month.asked(today)['from']!, yesterday = addDays(today, -1);
    return Ask(Part.sales, 'dash/sales/chart/', {
      'from': yesterday.compareTo(month) < 0 ? yesterday : month,
      'to': today,
    });
  }();
  Ask trend(Span span) => Ask(Part.sales, 'dash/sales/chart/', span.asked(today));

  late final spent = Ask(Part.expenses, 'dash/expenses/kpi/');
  late final spentToday = Ask(Part.expenses, 'dash/expenses/descriptions/', {
    'limit': '100',
    'from': today,
    'to': today,
  });
  Ask spentOn(Span span) => Ask(Part.expenses, 'dash/expenses/categories/', {'limit': '100', ...span.asked(today)});

  late final stock = Ask(Part.stock, 'dash/stock/kpi/');

  /// Every item with its pieces: more than anyone has of one.
  late final items = Ask(Part.stock, 'dash/stock/low/', {'threshold': '100000'});
  late final worth = Ask(Part.worth, 'dash/stock/worth/');
  Ask fewerThan(int pieces) => Ask(Part.stock, 'dash/stock/low/', {'threshold': '$pieces'});
  Ask fast(int days) => Ask(Part.stock, 'dash/stock/fast/', {'days': '$days', 'limit': '5'});
  Ask still(int days) => Ask(Part.stock, 'dash/stock/stale/', {'days': '$days'});

  late final cash = Ask(Part.cash, 'cash/');
  late final banks = Ask(Part.balances, 'bank-accounts/');
  late final collect = Ask(Part.balances, 'receivable/');
  late final pay = Ask(Part.balances, 'payable/');
  late final balances = Ask(Part.balances, 'party-balances/');
  late final expenseBalances = Ask(Part.balances, 'expense-party-balances/');
  late final names = Ask(Part.names, 'parties/');

  late final ages = Ask(Part.ages, 'dash/receivables/aging/');
  late final alerts = Ask(Part.alerts, 'dash/alerts/');
  late final drafts = Ask(Part.drafts, 'dash/drafts/', {'limit': '5'});
  Ask customers(Span span) => Ask(Part.best, 'dash/customers/top/', {'limit': '5', ...span.asked(today)});
  Ask suppliers(Span span) => Ask(Part.best, 'dash/vendors/top/', {'limit': '5', ...span.asked(today)});

  /// The latest entries, of every kind or of one: Sale, Purchase, Receipt, Payment.
  Ask entries({int most = 20, String? kind}) =>
      Ask(Part.entries, 'dash/transactions/recent/', {'limit': '$most', 'type': ?kind});

  /// All of them, with every choice the cards offer (lib/screens/dashboard.dart).
  List<Ask> get all => [
    sold, soldThisMonth, spent, spentToday, stock, items, worth, cash, banks, collect, pay, balances, //
    expenseBalances, names, ages, alerts, drafts,
    for (final span in const [Span.week, Span.days30, Span.month, Span.year]) trend(span),
    for (final span in const [Span.month, Span.days30, Span.year]) spentOn(span),
    for (final span in const [Span.all, Span.year, Span.month]) ...[customers(span), suppliers(span)],
    for (final pieces in const [1, 3, 5, 10]) fewerThan(pieces),
    for (final days in const [7, 30, 90]) fast(days),
    for (final days in const [30, 60, 90]) still(days),
    entries(most: 100, kind: 'Sale'),
    for (final kind in const [null, 'Sale', 'Purchase', 'Receipt', 'Payment']) ...[
      entries(kind: kind),
      entries(most: 60, kind: kind),
    ],
  ];
}

/// What is known of one question.
class Held {
  /// The last good answer, or null.
  Object? data;

  /// When it came.
  DateTime? at;

  bool asking = false;

  /// The last try brought nothing; [data] may still hold an older answer.
  bool failed = false;

  /// With this the website notes in Team Activity that a file was made of it.
  String? ticket;

  /// It must be asked for again before it is next seen.
  bool _stale = true;
  Object? _turn;

  /// Its lines: some of the website's answers are a list, others name them.
  List<Json> get rows => rowsOf(data);
}

List<Json> rowsOf(Object? data) => switch (data) {
  final List<Object?> rows => rows,
  final Json named => named.values,
  _ => const <Object?>[],
}.whereType<Json>().toList();

/// The dashboard's figures. Each comes on its own: one that fails says so and
/// is asked for again, and the others stay. They live as long as the user is
/// signed in; on a phone with a PIN the last ones are there at once (lib/shelf.dart).
class Figures extends ChangeNotifier {
  Figures(this._session, this._stage) : asks = Asks(_stage.today);

  /// There is no internet, which the app says above every page.
  bool get cut => _session.cut.value;

  final Session _session;
  final Map<Ask, Held> _held = {};

  /// How many parts of the screen each question is drawn in.
  final Map<Ask, int> _near = {};
  SignedIn _stage;
  Asks asks;
  bool _gone = false;

  SignedIn get stage => _stage;
  String get today => _stage.today;

  /// Done when every figure last asked for has answered.
  Future<void> settled = Future.value();

  Held operator [](Ask ask) => _held.putIfAbsent(ask, Held.new);

  bool may(Part part) => part.shownTo(_stage);

  /// Everything on the screen or near it is asked for again, and the rest once
  /// it is. Another day's figures go at once: yesterday's sales are not today's.
  void load(SignedIn stage) {
    final another = stage.today != today;
    _stage = stage;
    if (another) {
      asks = Asks(stage.today);
      _held.clear();
      notifyListeners();
    }
    for (final held in _held.values) {
      held._stale = true;
    }
    settled = _wanted(_near.keys);
  }

  Future<void> _wanted(Iterable<Ask> which) => Future.wait([
    for (final ask in which.toList())
      if (may(ask.part)) again(ask),
  ]);

  /// A part of the screen with these is near, until they are [passed].
  void reach(Iterable<Ask> wanted) {
    for (final ask in wanted) {
      _near.update(ask, (parts) => parts + 1, ifAbsent: () => 1);
    }
    _wanted(wanted.where((ask) => this[ask]._stale));
  }

  void passed(Iterable<Ask> wanted) {
    for (final ask in wanted) {
      final parts = (_near[ask] ?? 1) - 1;
      parts == 0 ? _near.remove(ask) : _near[ask] = parts;
    }
  }

  Future<void> again(Ask ask) async {
    final held = this[ask], turn = Object();
    held
      ..asking = true
      .._stale = false
      .._turn = turn;
    notifyListeners();
    void take(Answer answer, Object data) => held
      ..data = data
      ..ticket = answer.ticket
      ..at = answer.at ?? DateTime.now();

    Answer? answer;
    try {
      answer = await _session.ask(
        ask.address,
        early: (kept) {
          // Only where nothing is shown yet: what is there is as new.
          if (_gone || held._turn != turn || held.data != null || kept.data == null) return;
          take(kept, kept.data!);
          notifyListeners();
        },
      );
    } on NoAnswer {
      // Told below, with every other failure.
    }
    if (_gone || held._turn != turn) return;
    final data = answer?.data, now = data != null && answer!.at == null;
    held
      ..asking = false
      ..failed = !now
      .._stale = !now;
    // Of two older ones, the one that is there may be the newer.
    if (data != null && (now || held.data == null)) take(answer!, data);
    notifyListeners();
  }

  /// The ticket of [ask]'s answer. A few have none of their own, and the
  /// website sends the latest there is.
  String? ticketOf(Ask ask) {
    if (_held[ask]?.ticket case final ticket?) return ticket;
    final others = _held.values.where((held) => held.ticket != null && held.at != null).toList()
      ..sort((a, b) => a.at!.compareTo(b.at!));
    return others.lastOrNull?.ticket;
  }

  @override
  void dispose() {
    _gone = true;
    super.dispose();
  }
}
