/// What the dashboard makes of the website's answers: the same lists, sums and
/// orders as static/js/home_dashboard.js. Nothing here works a figure out of
/// the books. test/website_cases.json holds both sides to the same answers.
library;

import 'amounts.dart';
import 'api.dart';
import 'figures.dart' show rowsOf;
import 'language.dart';
import 'said.dart';

/// Sorted as a browser does it: equals keep their order.
List<T> sorted<T>(Iterable<T> list, int Function(T a, T b) order) {
  final numbered = list.indexed.toList()
    ..sort((a, b) {
      final by = order(a.$2, b.$2);
      return by != 0 ? by : a.$1 - b.$1;
    });
  return [for (final (_, one) in numbered) one];
}

String _text(Object? value) => value == null ? '' : '$value';
String _name(Json row) =>
    [_text(row['party_name']), _text(row['name'])].firstWhere((name) => name.isNotEmpty, orElse: () => '');

// ── Sale and profit ──────────────────────────────────────────────

/// How long one bar of the chart is.
enum Pace {
  day(Phrase('Day')),
  week(Phrase('Week')),
  month(Phrase('Month'));

  const Pace(this.label);

  final Phrase label;
}

/// One bar of the chart: a day, or a week or a month by its first day.
typedef Sold = ({String day, int sale, int profit});

class Trend {
  Trend._(this.about, this.pace, this.bars, this.days, this.best);

  /// Bars that are worked out already: those of a report.
  Trend.told(this.about, this.pace, this.bars) : days = bars.length, best = null;

  /// The days of a time, each with its sale and its profit on goods; a day
  /// without a sale is a nought, so that the bars keep their places.
  factory Trend(Span span, Object? data, String today) {
    final asked = span.asked(today);
    final known = {for (final row in rowsOf(data)) row['date']: row};
    final days = <Sold>[
      for (var day = asked['from']!; day.compareTo(asked['to']!) <= 0; day = addDays(day, 1))
        (day: day, sale: amount(known[day]?['revenue']), profit: amount(known[day]?['profit'])),
    ];
    Sold? best;
    for (final day in days) {
      if (day.sale > (best?.sale ?? 0)) best = day;
    }
    var bars = days;
    if (span == Span.year) {
      final months = <String, Sold>{};
      for (final day in days) {
        final month = '${day.day.substring(0, 7)}-01', before = months[month];
        months[month] = (day: month, sale: (before?.sale ?? 0) + day.sale, profit: (before?.profit ?? 0) + day.profit);
      }
      bars = months.values.toList();
    }
    return Trend._(span.label.now, span == Span.year ? Pace.month : Pace.day, bars, days.length, best);
  }

  /// Which time it is of, in words.
  final String about;
  final Pace pace;
  final List<Sold> bars;
  final int days;

  /// The day of the largest sale; none when nothing was sold.
  final Sold? best;

  late final int sale = total(bars.map((bar) => bar.sale));
  late final int profit = total(bars.map((bar) => bar.profit));
  num get average => sale / (days == 0 ? 1 : days);
  bool get empty => sale == 0 && profit == 0;
}

/// The profit on goods of the month so far, and yesterday's sale.
({int profit, int yesterday}) monthSoFar(Object? data, String today) {
  final month = Span.month.asked(today)['from']!, before = addDays(today, -1), rows = rowsOf(data);
  return (
    profit: total([
      for (final row in rows)
        if (_text(row['date']).compareTo(month) >= 0) amount(row['profit']),
    ]),
    yesterday: amount(rows.where((row) => row['date'] == before).firstOrNull?['revenue']),
  );
}

// ── Who owes, and who is owed ────────────────────────────────────

class Owed {
  const Owed(this.name, this.balance, {this.id, this.days});

  final String name;
  final int balance;

  /// The party's number, and the days since its last entry, where known.
  final int? id;
  final int? days;
}

/// Accounts receivable or payable, the largest first.
List<Owed> owed(Object? data, {required bool collect}) => sorted([
  for (final row in rowsOf(data))
    Owed(_name(row), amount(row['balance'] ?? row[collect ? 'receivable' : 'payable']).abs()),
], (a, b) => b.balance - a.balance);

/// Everybody with a balance: above nought they owe the company, below it the
/// company owes them. What rounds to nought is none.
List<Owed> balances(Object? data) => sorted([
  for (final row in rowsOf(data))
    if (Owed(_name(row), amount(row['balance'])) case final one when whole(one.balance) != '0') one,
], (a, b) => b.balance.abs() - a.balance.abs());

List<Owed> expenseBalances(Object? data) => [for (final row in rowsOf(data)) Owed(_name(row), amount(row['balance']))];

int owedInAll(Iterable<Owed> list) => total(list.map((one) => one.balance));

/// How long since a customer's last entry of any kind.
enum Age {
  old('overdue', 'total_overdue_amount', Phrase('No entry for over 60 days'), Tone.bad),
  middle('medium_risk', 'total_medium_amount', Phrase('No entry for 30 to 60 days'), Tone.warn),
  fresh('fresh', 'total_fresh_amount', Phrase('An entry in the last 30 days'), Tone.good);

  const Age(this._rows, this._total, this.label, this.tone);

  final String _rows;
  final String _total;
  final Phrase label;
  final Tone tone;

  int count(Object? data) => rowsOf((data as Json?)?[_rows]).length;
  int sum(Object? data) => amount((data as Json?)?[_total]);
}

/// The customers of one age or of all, the longest wait first.
List<Owed> aged(Object? data, [Age? only]) => sorted(
  [
    for (final age in Age.values)
      if (only == null || age == only)
        for (final row in rowsOf((data as Json?)?[age._rows]))
          Owed(
            _text(row['party_name']),
            amount(row['balance']),
            id: row['party_id'] == null ? null : units(row['party_id']),
            days: row['days_overdue'] == null ? null : units(row['days_overdue']),
          ),
  ],
  (a, b) {
    final wait = (b.days ?? 9999) - (a.days ?? 9999);
    return wait != 0 ? wait : b.balance - a.balance;
  },
);

/// "No entry for 64 days", and whether that is long.
Said? waitOf(int? days) => days == null
    ? null
    : days >= 30
    ? (text: tr('No entry for %(n)s days', {'n': grouped(days)}), tone: days >= 60 ? Tone.bad : Tone.warn)
    : (
        text: days <= 0
            ? tr('Last entry today')
            : days == 1
            ? tr('Last entry yesterday')
            : tr('Last entry %(n)s days ago', {'n': grouped(days)}),
        tone: Tone.plain,
      );

// ── Expenses ─────────────────────────────────────────────────────

typedef Spent = ({String name, String about, int amount, int count});

/// Where the money went: the seven largest, and the rest as one, so that the
/// lines add up to the total.
List<Spent> ranked(Object? data) {
  final list = sorted([
    for (final row in rowsOf(data))
      if (amount(row['total']) > 0) (name: _text(row['category']), about: '', amount: amount(row['total']), count: 1),
  ], (a, b) => b.amount - a.amount);
  final rest = total(list.skip(7).map((one) => one.amount));
  return [...list.take(7), if (rest > 0) (name: tr('Everything else'), about: '', amount: rest, count: 1)];
}

int spentInAll(Iterable<Spent> list) => total(list.map((one) => one.amount));

/// Its share of all, in whole hundredths of it.
int share(int part, int all) => (part / all * 100 + .5).floor();

/// Today's expenses, one line for each description. What the descriptions leave
/// out comes last, so that the lines add up to the day's figure: entries
/// without a note, or money that came back.
({List<Spent> list, int total}) spentToday(Object? rows, Object? figures) {
  final list = [
    for (final row in rowsOf(rows))
      (
        name: _text(row['description']),
        about: _text(row['category']),
        amount: amount(row['total']),
        count: units(row['count']) == 0 ? 1 : units(row['count']),
      ),
  ];
  final all = amount((figures as Json?)?['today']), rest = all - spentInAll(list);
  return (
    list: [
      ...list,
      if (rest != 0) (name: rest > 0 ? tr('Other entries') : tr('Money back'), about: '', amount: rest, count: 0),
    ],
    total: all,
  );
}

// ── Stock ────────────────────────────────────────────────────────

enum Shelf { out, low, enough }

class Item {
  const Item(this.name, this.pieces, {this.category = '', this.price = 0});

  final String name;
  final int pieces;
  final String category;
  final int price;

  /// Five or more is in stock, one to four is running out.
  Shelf get shelf => pieces == 0
      ? Shelf.out
      : pieces < 5
      ? Shelf.low
      : Shelf.enough;
}

List<Item> items(Object? data) => [
  for (final row in rowsOf(data))
    Item(
      _text(row['item_name']),
      units(row['units_in_stock']),
      category: row['category'] == 'N/A' ? '' : _text(row['category']),
      price: amount(row['sale_price']),
    ),
];

/// Those with fewer pieces than were asked for; with [none], those with none.
List<Item> runningOut(Object? data, {required bool none}) => [
  for (final item in items(data))
    if (none || item.pieces > 0) item,
];

/// A company's own money: the drawer, and each bank account.
int bankBalance(Json account) => amount(account['debit_balance']) - amount(account['credit_balance']);
List<Json> accounts(Object? data) => rowsOf((data as Json?)?['accounts']);

// ── What needs the owner's eye ───────────────────────────────────

/// What a line of it opens.
enum Leads { money, stockLow, stockOut, drafts, customer, sale, nowhere }

typedef Need = ({Tone tone, String title, String text, Leads leads, String party});

final _amountIn = RegExp(r'PKR (-?\d+(?:\.\d+)?)');
final _who = RegExp(r'^(Stale Receivable|Risky Customer): (.+)$');
final _quiet = RegExp(r'last activity (\d+) days ago');
final _rupee = RegExp(r'\bPKR(?= -?\d)');

class _Late {
  _Late(this.name, this.amount);

  final String name;
  final String amount;
  bool risky = false;
  int? days;
}

/// The alerts the books raise, once for each customer, then what the stock and
/// the drafts show. An alert worded some other way is shown as it came. Those
/// for information only come last, and have no tone.
List<Need> needs({
  required Object? alerts,
  Object? stock,
  List<Item>? items,
  Object? drafts,
  required String currency,
}) {
  final list = <Object>[], late = <String, _Late>{};
  Need need(Tone tone, String title, String text, Leads leads, [String party = '']) =>
      (tone: tone, title: title, text: text, leads: leads, party: party);

  for (final alert in rowsOf(alerts)) {
    final title = _text(alert['title']), text = _text(alert['message']);
    final amount = _amountIn.firstMatch(text)?[1], who = _who.firstMatch(title);
    if (title == 'Negative Cash Balance' && amount != null) {
      final now = said(cents(amount)!, currency);
      list.add(
        need(
          Tone.bad,
          tr('Cash in hand is below zero'),
          tr('It shows %(amt)s. Check the cash entries.', {'amt': now}),
          Leads.money,
        ),
      );
    } else if (title == 'No Sales Today') {
      list.add(need(Tone.warn, tr('No sale yet today'), tr('The first bill of the day shows here.'), Leads.sale));
    } else if (who != null && amount != null) {
      final one = late.putIfAbsent(who[2]!, () {
        final first = _Late(who[2]!, amount);
        list.add(first);
        return first;
      });
      if (who[1] == 'Risky Customer') {
        one.risky = true;
      } else {
        one.days = int.tryParse(_quiet.firstMatch(text)?[1] ?? '');
      }
    } else {
      list.add(
        need(alert['type'] == 'danger' ? Tone.bad : Tone.warn, title, text.replaceAll(_rupee, currency), Leads.nowhere),
      );
    }
  }
  final out = [
    for (final one in list)
      switch (one) {
        final _Late one => need(
          one.risky ? Tone.bad : Tone.warn,
          one.risky
              ? tr('%(name)s has not paid for over 45 days', {'name': one.name})
              : tr('%(name)s: no entry for %(n)s days', {'name': one.name, 'n': grouped(one.days ?? 0)}),
          [
            tr('Owes you %(amt)s.', {'amt': said(cents(one.amount)!, currency)}),
            if (one.risky && (one.days ?? 0) > 0) '${tr('No entry for %(n)s days', {'n': grouped(one.days!)})}.',
          ].join(' '),
          Leads.customer,
          one.name,
        ),
        _ => one as Need,
      },
  ];

  if (stock case final Json figures) {
    final low = units(figures['low_stock_count']), none = units(figures['out_of_stock']);
    if (low > 0) {
      final few = sorted(
        (items ?? const <Item>[]).where((one) => one.shelf == Shelf.low),
        (a, b) => a.pieces - b.pieces,
      );
      out.add(
        need(
          Tone.warn,
          counted(low, const Phrase('1 item is running out'), const Phrase('%(n)s items are running out')),
          items == null
              ? ''
              : few.take(3).map((one) => '${apart(one.name)} (${grouped(one.pieces)})').join(', ') +
                    (low > 3 ? '…' : ''),
          Leads.stockLow,
        ),
      );
    }
    if (none > 0) {
      out.add(
        need(
          Tone.plain,
          counted(none, const Phrase('1 item is out of stock'), const Phrase('%(n)s items are out of stock')),
          tr('Buy more before customers ask.'),
          Leads.stockOut,
        ),
      );
    }
  }
  if (drafts case final Json figures when units(figures['open_drafts']) > 0) {
    final open = units(figures['open_drafts']),
        held = {'n': grouped(open), 'm': grouped(units(figures['reserved_units']))};
    out.add(
      need(
        Tone.plain,
        open == 1
            ? tr('1 draft bill is holding %(m)s pieces', held)
            : tr('%(n)s draft bills are holding %(m)s pieces', held),
        tr('Confirm or cancel them so the pieces can be sold.'),
        Leads.drafts,
      ),
    );
  }
  int order(Need one) => [Tone.bad, Tone.warn, Tone.plain].indexOf(one.tone);
  return sorted(out, (a, b) => order(a) - order(b));
}

// ── Each card as a table, for its PDF ────────────────────────────

typedef Sheet = ({String title, List<String> head, List<List<String>> body});

/// The cards, as the website prints them (its `PDF`).
class Sheets {
  const Sheets(this.currency);

  final String currency;

  String _money(Object? value) => printed(amount(value), currency);

  Sheet trend(Trend trend) => (
    title: tr('Sale and profit'),
    head: [tr('Date'), tr('Sale'), tr('Profit on goods')],
    body: [
      for (final bar in trend.bars)
        [
          trend.pace == Pace.month ? bar.day.substring(0, 7) : bar.day,
          printed(bar.sale, currency),
          printed(bar.profit, currency),
        ],
      [tr('Total'), printed(trend.sale, currency), printed(trend.profit, currency)],
    ],
  );

  Sheet ages(Object? data) => (
    title: tr('Money to collect, by age'),
    head: [tr('Customer'), tr('Balance'), tr('Days since the last entry')],
    body: [
      for (final one in aged(data)) [one.name, printed(one.balance, currency), _text(one.days)],
    ],
  );

  Sheet expenses(Object? data) => (
    title: tr('Expenses'),
    head: [tr('Category'), tr('Amount')],
    body: [
      for (final row in rowsOf(data)) [_text(row['category']), _money(row['total'])],
    ],
  );

  Sheet best(Object? data, {required bool customers}) => (
    title: customers ? tr('Top customers') : tr('Top suppliers'),
    head: ['#', customers ? tr('Customer') : tr('Supplier'), tr('Bills'), tr('Last'), tr('Total')],
    body: [
      for (final (n, row) in rowsOf(data).indexed)
        [
          '${n + 1}',
          _text(row['party_name']),
          _text(row['invoice_count']),
          _text(row['last_purchase']),
          _money(row[customers ? 'total_purchases' : 'total_purchased'] ?? row['total']),
        ],
    ],
  );

  Sheet low(List<Item> list) => (
    title: tr('Running out'),
    head: [tr('Item'), tr('Pieces'), tr('Sale price')],
    body: [
      for (final one in list) [one.name, '${one.pieces}', printed(one.price, currency)],
    ],
  );

  Sheet fast(Object? data) => (
    title: tr('Selling fast'),
    head: ['#', tr('Item'), tr('Pieces'), tr('Sale')],
    body: [
      for (final (n, row) in rowsOf(data).indexed)
        ['${n + 1}', _text(row['item_name']), _text(row['units_sold']), _money(row['revenue'])],
    ],
  );

  Sheet still(Object? data) => (
    title: tr('Not selling'),
    head: [tr('Item'), tr('Last sold'), tr('Days'), tr('Pieces')],
    body: [
      for (final row in rowsOf(data))
        [
          _text(row['item_name']),
          _text(row['last_sold_date']).isEmpty ? tr('Never sold') : _text(row['last_sold_date']),
          _text(row['days_stale']),
          _text(row['units_in_stock']),
        ],
    ],
  );

  Sheet drafts(Object? data) => (
    title: tr('Draft bills'),
    head: [tr('Draft #'), tr('Customer'), tr('Date'), tr('Pieces held'), tr('Days open')],
    body: [
      for (final row in rowsOf((data as Json?)?['recent']))
        [
          for (final key in ['draft_invoice_id', 'customer', 'draft_date', 'reserved_units', 'days_outstanding'])
            _text(row[key]),
        ],
    ],
  );

  Sheet everyBalance(List<Owed> list) => (
    title: tr('Every balance'),
    head: [tr('Name'), tr('They owe you'), tr('You owe them')],
    body: [
      for (final one in list)
        [
          one.name,
          one.balance > 0 ? printed(one.balance, currency) : '',
          one.balance < 0 ? printed(-one.balance, currency) : '',
        ],
    ],
  );

  Sheet entries(Object? data) => (
    title: tr('Recent entries'),
    head: [tr('Date'), tr('Type'), tr('Name'), tr('Amount')],
    body: [
      for (final row in rowsOf(data))
        [
          _text(row['txn_date']),
          Kind.of(row['type'])?.label.now ?? _text(row['type']),
          _text(row['party_name']),
          _money(row['amount']),
        ],
    ],
  );
}

/// The four kinds of entry the dashboard lists.
enum Kind {
  sale('Sale', Phrase('Sale'), Phrase('Sales')),
  purchase('Purchase', Phrase('Purchase'), Phrase('Purchases')),
  receipt('Receipt', Phrase('Money received'), Phrase('Money in'), Tone.good),
  payment('Payment', Phrase('Money paid'), Phrase('Money out'), Tone.bad);

  const Kind(this.type, this.label, this.many, [this.tone]);

  /// As the server calls it.
  final String type;
  final Phrase label;
  final Phrase many;

  /// Money that came in or went out: a sale has not been paid by being made.
  final Tone? tone;

  static Kind? of(Object? type) => values.where((kind) => kind.type == type).firstOrNull;
}
