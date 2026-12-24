import 'package:material_ui/material_ui.dart';

import '../amounts.dart';
import '../api.dart' show Json;
import '../board.dart';
import '../desk.dart';
import '../figures.dart';
import '../language.dart';
import '../matcher.dart' show fold;
import '../unsaved.dart' show Doc;
import '../vouchers.dart' show Money;
import 'all.dart' show CompanyTitle;
import 'entering.dart' show start;
import 'motion.dart';
import 'parts.dart';
import 'places.dart';
import 'tiles.dart';

/// What each figure of the home page is made of: the website's pop-up lists
/// (`VIEW` of static/js/home_dashboard.js), each as a page.

String customers(int n) => counted(n, const Phrase('1 customer'), const Phrase('%(n)s customers'));
String suppliers(int n) => counted(n, const Phrase('1 supplier'), const Phrase('%(n)s suppliers'));

String get spentHint => tr('Rent, bills, salaries, tea and transport show here on the day you pay them.');
Widget nobodyOwes() =>
    Nothing(tr('Nobody owes you money.'), about: tr('When you sell on credit, the customer shows here.'));
Widget noEntries() => Nothing(
  tr('No entries yet.'),
  about: tr('Sales, purchases and money entries show here as you save them.'),
  icon: Icons.history,
);

bool _has(String text, String typed) => fold(text).contains(fold(typed.trim()));

/// A quiet sentence between two lines.
class Note extends StatelessWidget {
  const Note(this.text, {super.key});

  final String text;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 10, 16, 6),
      child: Text(text, style: theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.onSurfaceVariant)),
    );
  }
}

/// A line with its place in the order.
class Ranked extends StatelessWidget implements Lined {
  const Ranked(this.place, this.name, {super.key, required this.about, required this.figure});

  final int place;
  final String name;
  final String about;
  final String figure;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Row(
      children: [
        Padding(
          padding: const EdgeInsetsDirectional.only(start: 16),
          child: CircleAvatar(
            radius: 15,
            backgroundColor: theme.colorScheme.primary.withValues(alpha: place == 1 ? 1 : .1),
            child: Text(
              '$place',
              style: theme.textTheme.titleSmall?.copyWith(
                color: place == 1 ? theme.colorScheme.onPrimary : theme.colorScheme.primary,
              ),
            ),
          ),
        ),
        Expanded(
          child: Line(name, about: about, figure: figure),
        ),
      ],
    );
  }
}

/// A line, and at its end what can be done about it at once: a new entry of
/// [doc], with its [party] in it. Only the line, for who may not make one.
class Acting extends StatelessWidget implements Lined {
  const Acting(this.desk, this.doc, this.child, {super.key, this.party = ''});

  final Desk desk;
  final Doc doc;
  final String party;
  final Widget child;

  @override
  Widget build(BuildContext context) => !desk.mayAdd(doc)
      ? child
      : Row(
          children: [
            Expanded(child: child),
            Padding(
              padding: const EdgeInsetsDirectional.only(end: 8),
              child: IconButton.filledTonal(
                onPressed: () => start(context, desk, doc, party: party),
                tooltip: switch (doc) {
                  Doc.receipt => tr('Receive'),
                  Doc.payment => tr('Pay'),
                  Doc.purchase => tr('Buy'),
                  _ => tr('Sell'),
                },
                icon: Pic(
                  switch (doc) {
                    Doc.receipt => Icons.call_received,
                    Doc.payment => Icons.call_made,
                    Doc.purchase => Icons.add_shopping_cart,
                    _ => Icons.point_of_sale,
                  },
                  size: 20,
                  color: Theme.of(context).colorScheme.ink(doc.tone),
                ),
              ),
            ),
          ],
        );
}

/// Who owes, or is owed, how much, and for how long.
class OwedLine extends StatelessWidget implements Lined {
  const OwedLine(this.desk, this.one, {super.key, required this.collect, this.days});

  final Desk desk;
  final Owed one;
  final bool collect;

  /// Since the last entry, where the list itself does not say.
  final int? days;

  @override
  Widget build(BuildContext context) {
    final wait = waitOf(one.days ?? days), long = wait != null && wait.tone != Tone.plain;
    return Acting(
      desk,
      collect ? Doc.receipt : Doc.payment,
      party: one.name,
      Line(
        one.name,
        icon: long ? Icons.schedule : Icons.person_outline,
        iconTone: long ? wait.tone : null,
        about: wait?.text,
        figure: ltr(whole(one.balance.abs())),
        tone: collect ? Tone.good : Tone.bad,
      ),
    );
  }
}

class ItemLine extends StatelessWidget implements Lined {
  const ItemLine(this.desk, this.item, {super.key, this.low = false});

  final Desk desk;
  final Item item;

  /// In the list of those running out, whatever their number.
  final bool low;

  @override
  Widget build(BuildContext context) => Acting(
    desk,
    low || item.shelf != Shelf.enough ? Doc.purchase : Doc.sale,
    Line(
      item.name,
      icon: Icons.smartphone,
      about: [if (item.category.isNotEmpty) item.category, '${tr('Sale price')} ${ltr(whole(item.price))}'].join(' · '),
      figure: counted(item.pieces, const Phrase('1 piece'), const Phrase('%(n)s pieces')),
      below: switch (item.shelf) {
        Shelf.out => tr('Out of stock'),
        Shelf.low => tr('Only %(n)s left', {'n': grouped(item.pieces)}),
        Shelf.enough => null,
      },
      belowTone: item.shelf == Shelf.out ? Tone.bad : Tone.warn,
    ),
  );
}

IconData kindIcon(Kind? kind) => switch (kind) {
  Kind.sale => Icons.shopping_cart_checkout,
  Kind.purchase => Icons.shopping_bag_outlined,
  Kind.receipt => Icons.south_west,
  Kind.payment => Icons.north_east,
  null => Icons.receipt_long_outlined,
};

/// Entries under a small heading for each day.
List<Widget> entryLines(Desk desk, List<Json> rows, String today) {
  final lines = <Widget>[];
  String? last;
  for (final row in rows) {
    final day = dayIn(row['txn_date']);
    if (day != null && day != last) lines.add(DayLine(dayLabel(last = day, today)));
    lines.add(EntryLine(desk, row));
  }
  return lines;
}

class DayLine extends StatelessWidget {
  const DayLine(this.day, {super.key});

  final String day;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Container(
      width: double.infinity,
      color: theme.colorScheme.surfaceContainerHighest.withValues(alpha: .5),
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 6),
      child: Semantics(header: true, child: Text(day, style: theme.textTheme.labelLarge)),
    );
  }
}

class EntryLine extends StatelessWidget implements Lined {
  const EntryLine(this.desk, this.row, {super.key});

  final Desk desk;
  final Json row;

  @override
  Widget build(BuildContext context) {
    final kind = Kind.of(row['type']), size = whole(amount(row['amount']).abs());
    final doc = kind == null ? null : Doc.of(kind.name);
    return Line(
      '${row['party_name'] ?? ''}',
      icon: kindIcon(kind),
      iconTone: kind?.tone,
      about: [
        kind?.label.now ?? '${row['type'] ?? ''}',
        if (row['ref_id'] != null) ltr('#${row['ref_id']}'),
      ].join(' · '),
      figure: ltr(switch (kind) {
        Kind.receipt => '+$size',
        Kind.payment => '−$size',
        _ => size,
      }),
      tone: kind?.tone,
      tap: doc != null && row['ref_id'] != null && desk.maySee(doc)
          ? () => openDocument(context, desk, doc, units(row['ref_id']))
          : null,
    );
  }
}

class KindChoice extends StatelessWidget {
  const KindChoice(this.now, this.choose, {super.key, this.inset = 12});

  final Kind? now;
  final ValueChanged<Kind?> choose;
  final double inset;

  @override
  Widget build(BuildContext context) => Choices<Kind?>(
    const [null, ...Kind.values],
    now: now,
    label: (kind) => kind?.many.now ?? tr('All'),
    choose: choose,
    inset: inset,
  );
}

// ── What needs the owner's eye ───────────────────────────────────

List<Ask> needsAsks(Figures figures) => [
  figures.asks.alerts,
  if (figures.may(Part.stock)) ...[figures.asks.stock, figures.asks.items],
  if (figures.may(Part.drafts)) figures.asks.drafts,
];

List<Need> needsOf(Figures figures) {
  final asks = figures.asks, stock = figures.may(Part.stock), all = stock ? figures[asks.items].data : null;
  return needs(
    alerts: figures[asks.alerts].data,
    stock: stock ? figures[asks.stock].data : null,
    items: all == null ? null : items(all),
    drafts: figures.may(Part.drafts) ? figures[asks.drafts].data : null,
    currency: figures.stage.currency,
  );
}

class NeedLine extends StatelessWidget implements Lined {
  const NeedLine(this.board, this.need, {super.key});

  final Board board;
  final Need need;

  @override
  Widget build(BuildContext context) {
    final open = _open(context);
    final line = ListTile(
      leading: Stamp(need.tone == Tone.plain ? Icons.info_outline : Icons.warning_amber, tone: need.tone),
      title: Text(need.title),
      subtitle: need.text.isEmpty ? null : Text(need.text),
      trailing: open == null ? null : const Icon(Icons.chevron_right),
      onTap: open,
    );
    return need.party.isEmpty ? line : Acting(board.desk, Doc.receipt, party: need.party, line);
  }

  VoidCallback? _open(BuildContext context) {
    final figures = board.figures, stage = figures.stage;
    void to(Widget page) => openPage(context, page);
    final drafts = [Place.pending, Place.draft].where((place) => place.shownTo(stage)).firstOrNull;
    return switch (need.leads) {
      Leads.money when figures.may(Part.cash) => () => to(MoneyPage(board: board)),
      Leads.stockLow => () => to(StockPage(board: board, only: Shelf.low)),
      Leads.stockOut => () => to(StockPage(board: board, only: Shelf.out)),
      Leads.drafts when drafts != null => () => openPlace(context, board.desk, drafts),
      Leads.customer when figures.may(Part.balances) => () => to(OwedPage(board: board, collect: true)),
      Leads.sale when Making.sale.shownTo(stage) => () => startNew(context, board.desk, Making.sale),
      _ => null,
    };
  }
}

// ── The pages ────────────────────────────────────────────────────

/// A page of the dashboard's figures: asked for anew as it opens, and again
/// when it is pulled down.
class FiguresPage extends StatefulWidget {
  const FiguresPage({
    super.key,
    required this.board,
    required this.title,
    required this.asks,
    required this.made,
    this.end,
  });

  final Board board;
  final String title;
  final List<Ask> asks;

  /// The page itself, given what pulling it down does.
  final Widget Function(BuildContext context, Future<void> Function() refresh) made;

  /// A button for all of it.
  final Widget Function()? end;

  @override
  State<FiguresPage> createState() => _FiguresPageState();
}

class _FiguresPageState extends State<FiguresPage> {
  Figures get _figures => widget.board.figures;

  @override
  void initState() {
    super.initState();
    // A figure that was right when Home was opened may be an hour old.
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) _refresh();
    });
  }

  Future<void> _refresh() => Future.wait([for (final ask in widget.asks) _figures.again(ask)]);

  @override
  Widget build(BuildContext context) => Reaching(
    _figures,
    widget.asks,
    child: ListenableBuilder(
      listenable: widget.board,
      builder: (context, _) => Scaffold(
        appBar: AppBar(
          title: CompanyTitle(widget.title, _figures.stage.company),
          actions: [?widget.end?.call(), const SizedBox(width: 4)],
        ),
        body: widget.made(context, _refresh),
      ),
    ),
  );
}

/// Today's sale and its profit, beside yesterday and the month so far, and the
/// day's bills.
class SalesPage extends StatelessWidget {
  const SalesPage({super.key, required this.board});

  final Board board;

  @override
  Widget build(BuildContext context) {
    final figures = board.figures, asks = figures.asks, bills = asks.entries(most: 100, kind: Kind.sale.type);
    final listed = figures.may(Part.entries);
    return FiguresPage(
      board: board,
      title: tr('Sale today'),
      asks: [asks.sold, asks.soldThisMonth, if (listed) bills],
      made: (context, refresh) => PageBody(
        refresh: refresh,
        children: [
          Section(
            title: tr('Today'),
            icon: Icons.today_outlined,
            about: shortDay(figures.today),
            children: [
              Drawn(figures, [asks.sold], lines: 2, () {
                final sold = figures[asks.sold].data! as Json, count = units(sold['invoice_count']);
                final profit = amount(sold['profit_today']);
                return [
                  Line(
                    tr('Sale'),
                    icon: Icons.shopping_cart_checkout,
                    about: count == 0 ? tr('No sale yet today') : billsOf(count),
                    figure: ltr(whole(amount(sold['sales_today']))),
                    strong: true,
                  ),
                  Line(
                    tr('Profit on goods'),
                    icon: Icons.trending_up,
                    about: tr('sale price minus cost'),
                    figure: ltr(whole(profit)),
                    tone: toneOf(profit),
                    strong: true,
                  ),
                ];
              }),
            ],
          ),
          Section(
            title: tr('Before today'),
            icon: Icons.history,
            children: [
              Drawn(figures, [asks.soldThisMonth], lines: 2, () {
                final so = monthSoFar(figures[asks.soldThisMonth].data, figures.today);
                return [
                  Line(tr('Sale yesterday'), figure: ltr(whole(so.yesterday))),
                  Line(
                    tr('Profit on goods this month'),
                    about: tr('Today is counted in it'),
                    figure: ltr(whole(so.profit)),
                    tone: toneOf(so.profit),
                  ),
                ];
              }),
            ],
          ),
          if (listed)
            Section(
              title: tr("Today's bills"),
              icon: Icons.receipt_long_outlined,
              children: [
                Drawn(figures, [bills], () {
                  final list = [
                    for (final row in figures[bills].rows)
                      if (dayIn(row['txn_date']) == figures.today) row,
                  ];
                  return [
                    if (list.isEmpty) Nothing(tr('No sale yet today'), icon: Icons.receipt_long_outlined),
                    for (final row in list) EntryLine(board.desk, row),
                  ];
                }),
              ],
            ),
        ],
      ),
    );
  }
}

String billsOf(int n) => counted(n, const Phrase('1 bill'), const Phrase('%(n)s bills'));

/// The month so far: profit on goods less expenses. A day is never judged
/// alone, and nothing is called a loss, as on the website.
class NetPage extends StatelessWidget {
  const NetPage({super.key, required this.board});

  final Board board;

  @override
  Widget build(BuildContext context) {
    final figures = board.figures, asks = figures.asks;
    return FiguresPage(
      board: board,
      title: tr('Net profit this month'),
      asks: [asks.soldThisMonth, asks.spent],
      made: (context, refresh) => PageBody(
        refresh: refresh,
        children: [
          Section(
            title: tr('The month so far'),
            icon: Icons.calendar_month_outlined,
            about: shortDay(figures.today),
            children: [
              Drawn(figures, [asks.soldThisMonth, asks.spent], lines: 3, () {
                final (:profit, :expenses, :net) = netOf(figures)!;
                return [
                  Line(
                    tr('Profit on goods'),
                    icon: Icons.trending_up,
                    about: tr('sale price minus cost'),
                    figure: ltr(whole(profit)),
                    tone: toneOf(profit),
                  ),
                  Line(
                    tr('Expenses'),
                    icon: Icons.account_balance_wallet_outlined,
                    figure: ltr(whole(-expenses)),
                    tone: Tone.bad,
                  ),
                  const Divider(height: 1),
                  Line(
                    tr('Net profit this month'),
                    about: net < 0 ? tr('Expenses are ahead of profit so far') : null,
                    figure: ltr(whole(net)),
                    tone: net < 0 ? Tone.warn : toneOf(net),
                    strong: true,
                  ),
                ];
              }),
            ],
          ),
        ],
      ),
    );
  }
}

/// Null until both are known.
({int profit, int expenses, int net})? netOf(Figures figures) {
  final sold = figures[figures.asks.soldThisMonth].data, spent = figures[figures.asks.spent].data;
  if (sold == null || spent == null) return null;
  final profit = monthSoFar(sold, figures.today).profit, expenses = amount((spent as Json)['this_month']);
  return (profit: profit, expenses: expenses, net: profit - expenses);
}

/// Today, this month and this year.
Widget spentSoFar(Figures figures) {
  final spent = figures[figures.asks.spent].data! as Json;
  return Trio([
    (name: tr('Today'), value: whole(amount(spent['today'])), about: '', tone: Tone.bad),
    (name: tr('This month'), value: whole(amount(spent['this_month'])), about: '', tone: Tone.bad),
    (name: tr('This year'), value: whole(amount(spent['this_year'])), about: '', tone: Tone.bad),
  ]);
}

class SpentPage extends StatelessWidget {
  const SpentPage({super.key, required this.board});

  final Board board;

  @override
  Widget build(BuildContext context) {
    final figures = board.figures, asks = figures.asks;
    return FiguresPage(
      board: board,
      title: tr("Today's expenses"),
      asks: [asks.spentToday, asks.spent],
      made: (context, refresh) => PageBody(
        refresh: refresh,
        children: [
          Section(
            title: tr('Today'),
            icon: Icons.today_outlined,
            about: shortDay(figures.today),
            children: [
              Drawn(figures, [asks.spentToday, asks.spent], () {
                final day = spentToday(figures[asks.spentToday].data, figures[asks.spent].data);
                if (day.list.isEmpty) return [Nothing(tr('No expense today.'), about: spentHint)];
                return [
                  for (final one in day.list)
                    Line(
                      one.name.isEmpty ? (one.about.isEmpty ? '—' : one.about) : one.name,
                      icon: Icons.account_balance_wallet_outlined,
                      about: one.name.isEmpty ? null : one.about,
                      figure: ltr(exact(one.amount)),
                      tone: Tone.bad,
                    ),
                  const Divider(height: 1),
                  Line(tr('Total expenses today'), figure: ltr(exact(day.total)), tone: Tone.bad, strong: true),
                ];
              }),
            ],
          ),
          Section(
            title: tr('Expenses'),
            icon: Icons.account_balance_wallet_outlined,
            children: [
              Drawn(figures, [asks.spent], lines: 1, () => [spentSoFar(figures)]),
            ],
          ),
          if (figures.may(Part.balances))
            OutlinedButton.icon(
              onPressed: () => openPage(context, ExpenseBalancesPage(board: board)),
              icon: const Icon(Icons.menu_book_outlined),
              label: Text(tr('Expense balances')),
            ),
        ],
      ),
    );
  }
}

class ExpenseBalancesPage extends StatelessWidget {
  const ExpenseBalancesPage({super.key, required this.board});

  final Board board;

  @override
  Widget build(BuildContext context) {
    final figures = board.figures, ask = figures.asks.expenseBalances;
    return FiguresPage(
      board: board,
      title: tr('Expense balances'),
      asks: [ask],
      made: (context, refresh) => PageBody(
        refresh: refresh,
        children: [
          Card(
            clipBehavior: Clip.antiAlias,
            child: Drawn(figures, [ask], () {
              final list = expenseBalances(figures[ask].data), all = owedInAll(list);
              if (list.isEmpty) return [Nothing(tr('No expense account has a balance.'))];
              return [
                for (final one in list)
                  Line(
                    one.name,
                    icon: Icons.account_balance_wallet_outlined,
                    figure: ltr(exact(one.balance)),
                    tone: one.balance < 0 ? Tone.bad : null,
                  ),
                const Divider(height: 1),
                Line(tr('Total'), figure: ltr(exact(all)), tone: all < 0 ? Tone.bad : null, strong: true),
              ];
            }),
          ),
        ],
      ),
    );
  }
}

/// The company's own money: the drawer, and each bank account.
class MoneyPage extends StatelessWidget {
  const MoneyPage({super.key, required this.board});

  final Board board;

  @override
  Widget build(BuildContext context) {
    final figures = board.figures, asks = figures.asks;
    final cash = figures.may(Part.cash), bank = figures.may(Part.balances);
    Line line(String name, String about, int balance, IconData icon) => Line(
      name,
      icon: icon,
      about: about,
      figure: ltr(exact(balance)),
      below: balance < 0 ? tr('Below zero') : null,
      tone: balance < 0 ? Tone.bad : null,
      belowTone: Tone.bad,
    );
    return FiguresPage(
      board: board,
      title: tr('Cash and bank'),
      asks: [if (cash) asks.cash, if (bank) asks.banks],
      made: (context, refresh) => PageBody(
        refresh: refresh,
        children: [
          Section(
            title: tr('What you have right now'),
            icon: Icons.account_balance_wallet_outlined,
            children: [
              Drawn(figures, [if (cash) asks.cash, if (bank) asks.banks], lines: 3, () {
                final drawer = cash ? amount((figures[asks.cash].data! as Json)['cash_balance']) : 0;
                final own = bank ? accounts(figures[asks.banks].data) : const <Json>[];
                final inBank = total(own.map(bankBalance));
                return [
                  if (cash) line(tr('Cash in hand'), tr('In the shop'), drawer, Icons.payments_outlined),
                  for (final account in own)
                    line(
                      '${account['account'] ?? ''}',
                      tr('Bank account'),
                      bankBalance(account),
                      Icons.account_balance_outlined,
                    ),
                  if (cash && bank || own.length > 1) ...[
                    const Divider(height: 1),
                    Line(
                      cash ? tr('All your money (cash + bank)') : tr('All your bank accounts'),
                      figure: ltr(exact(drawer + inBank)),
                      tone: drawer + inBank < 0 ? Tone.bad : null,
                      strong: true,
                    ),
                  ],
                ];
              }),
            ],
          ),
          for (final place in [Place.cash, Place.banks])
            if (place.shownTo(figures.stage))
              OutlinedButton.icon(
                onPressed: () => openPlace(context, board.desk, place),
                icon: Pic(place.icon),
                label: Text(place.label.now),
              ),
        ],
      ),
    );
  }
}

/// Everyone who owes the company, or whom it owes, the largest first.
class OwedPage extends StatefulWidget {
  const OwedPage({super.key, required this.board, required this.collect});

  final Board board;
  final bool collect;

  @override
  State<OwedPage> createState() => _OwedPageState();
}

class _OwedPageState extends State<OwedPage> {
  String _typed = '';

  @override
  Widget build(BuildContext context) {
    final board = widget.board, figures = board.figures, asks = figures.asks, collect = widget.collect;
    final ask = collect ? asks.collect : asks.pay, ages = collect && figures.may(Part.ages);
    return FiguresPage(
      board: board,
      title: collect ? tr('Money to collect') : tr('Money to pay'),
      asks: [ask, if (ages) asks.ages],
      made: (context, refresh) {
        final held = figures[ask], all = owed(held.data, collect: collect), known = held.data != null;
        final days = {
          if (ages)
            for (final one in aged(figures[asks.ages].data)) one.name: one.days,
        };
        final list = [
          for (final one in all)
            if (_has(one.name, _typed)) one,
        ];
        final n = {'n': grouped(all.length)};
        return LongPage(
          refresh: refresh,
          head: [
            if (known && all.isNotEmpty)
              Total(
                owedInAll(all),
                tone: collect ? Tone.good : Tone.bad,
                about: withLakh(
                  owedInAll(all),
                  collect
                      ? (all.length == 1 ? tr('1 customer owes you') : tr('%(n)s customers owe you', n))
                      : (all.length == 1 ? tr('You owe 1 supplier') : tr('You owe %(n)s suppliers', n)),
                ),
              ),
            if (all.length > 5) FindBox(tr('Search a name'), (text) => setState(() => _typed = text)),
            ..._rest(figures, ask, known && list.isEmpty ? _none(collect) : null),
          ],
          count: list.length,
          line: (n) => OwedLine(widget.board.desk, list[n], collect: collect, days: days[list[n].name]),
        );
      },
    );
  }

  Widget _none(bool collect) => _typed.trim().isNotEmpty
      ? Nothing(tr('No name matches "%(q)s"', {'q': _typed.trim()}), icon: Icons.search)
      : collect
      ? nobodyOwes()
      : Nothing(tr('You do not owe anybody.'), about: tr('When you buy on credit, the supplier shows here.'));
}

/// Under a page's head: that its list is on its way, did not come, is an older
/// one, or has nothing in it.
List<Widget> _rest(Figures figures, Ask ask, Widget? none) {
  final held = figures[ask], lost = held.failed && !held.asking;
  void again() => figures.again(ask);
  if (held.data == null) return [lost ? Retry(again) : const Card(child: BlankLines(8))];
  return [if (lost) OldLine(held.at!, again), if (none != null) Card(child: none)];
}

/// Every balance, whichever way it is owed.
class BalancesPage extends StatefulWidget {
  const BalancesPage({super.key, required this.board});

  final Board board;

  @override
  State<BalancesPage> createState() => _BalancesPageState();
}

class _BalancesPageState extends State<BalancesPage> {
  String _typed = '';

  /// Only those who owe the company, or only those it owes; null for all.
  bool? _collect;

  @override
  Widget build(BuildContext context) {
    final board = widget.board, figures = board.figures, ask = figures.asks.balances;
    return FiguresPage(
      board: board,
      title: tr('Every balance'),
      asks: [ask],
      end: () =>
          ShareButton(board, ask, () => board.sheets.everyBalance(balances(figures[ask].data)), file: 'Every_balance'),
      made: (context, refresh) {
        final all = balances(figures[ask].data), theirs = all.where((one) => one.balance > 0).length;
        final list = [
          for (final one in all)
            if ((_collect == null || _collect == one.balance > 0) && _has(one.name, _typed)) one,
        ];
        return LongPage(
          refresh: refresh,
          head: [
            if (all.isNotEmpty)
              Text(
                counted(
                  all.length,
                  const Phrase('1 name with money owed either way'),
                  const Phrase('%(n)s names with money owed either way'),
                ),
              ),
            if (all.length > 5) FindBox(tr('Search a name'), (text) => setState(() => _typed = text)),
            if (all.isNotEmpty)
              Choices<bool?>(
                const [null, true, false],
                now: _collect,
                inset: 0,
                label: (which) => switch (which) {
                  null => '${tr('All')} ${grouped(all.length)}',
                  true => '${tr('They owe you')} ${grouped(theirs)}',
                  false => '${tr('You owe them')} ${grouped(all.length - theirs)}',
                },
                choose: (which) => setState(() => _collect = which),
              ),
            ..._rest(
              figures,
              ask,
              figures[ask].data == null || list.isNotEmpty
                  ? null
                  : _typed.trim().isNotEmpty
                  ? Nothing(tr('No name matches "%(q)s"', {'q': _typed.trim()}), icon: Icons.search)
                  : Nothing(
                      tr('Nobody has a balance.'),
                      about: tr('A customer or supplier shows here when money is owed either way.'),
                    ),
            ),
          ],
          count: list.length,
          line: (n) => Acting(
            widget.board.desk,
            list[n].balance > 0 ? Doc.receipt : Doc.payment,
            party: list[n].name,
            Line(
              list[n].name,
              icon: list[n].balance > 0 ? Icons.south_west : Icons.north_east,
              iconTone: list[n].balance > 0 ? Tone.good : Tone.bad,
              about: list[n].balance > 0 ? tr('Owes you') : tr('You owe'),
              figure: ltr(whole(list[n].balance.abs())),
              tone: list[n].balance > 0 ? Tone.good : Tone.bad,
            ),
          ),
        );
      },
    );
  }
}

/// Every item with its pieces.
class StockPage extends StatefulWidget {
  const StockPage({super.key, required this.board, this.only});

  final Board board;

  /// Those running out, or out of stock; null for all.
  final Shelf? only;

  @override
  State<StockPage> createState() => _StockPageState();
}

class _StockPageState extends State<StockPage> {
  String _typed = '';
  late Shelf? _only = widget.only;

  @override
  Widget build(BuildContext context) {
    final board = widget.board, figures = board.figures, asks = figures.asks, worth = figures.may(Part.worth);
    return FiguresPage(
      board: board,
      title: tr('Available stock'),
      asks: [asks.items, if (worth) asks.worth],
      end: () => ShareButton(
        board,
        asks.items,
        () => (title: tr('Available stock'), head: board.sheets.low(const []).head, body: board.sheets.low(_list).body),
        file: 'Available_stock',
        about: switch (_only) {
          Shelf.low => tr('Running out'),
          Shelf.out => tr('Out of stock'),
          _ => '',
        },
      ),
      made: (context, refresh) {
        final all = items(figures[asks.items].data), list = _list;
        final pieces = all.fold(0, (sum, one) => sum + one.pieces);
        final cost = worth ? figures[asks.worth].data as Json? : null;
        int count(Shelf? shelf) => shelf == null ? all.length : all.where((one) => one.shelf == shelf).length;
        return LongPage(
          refresh: refresh,
          head: [
            if (all.isNotEmpty)
              Text(
                cost == null
                    ? counted(pieces, const Phrase('1 piece'), const Phrase('%(n)s pieces'))
                    : tr('%(n)s pieces · worth %(amt)s at cost', {
                        'n': grouped(pieces),
                        'amt': said(amount(cost['purchase_value']), figures.stage.currency),
                      }),
                style: Theme.of(context).textTheme.titleMedium,
              ),
            FindBox(tr('Search an item'), (text) => setState(() => _typed = text)),
            Choices<Shelf?>(
              const [null, Shelf.low, Shelf.out],
              now: _only,
              inset: 0,
              label: (shelf) =>
                  '${switch (shelf) {
                    Shelf.low => tr('Running out'),
                    Shelf.out => tr('Out of stock'),
                    _ => tr('All'),
                  }} ${grouped(count(shelf))}',
              choose: (shelf) => setState(() => _only = shelf),
            ),
            ..._rest(
              figures,
              asks.items,
              figures[asks.items].data == null || list.isNotEmpty
                  ? null
                  : _typed.trim().isNotEmpty
                  ? Nothing(tr('No item matches "%(q)s"', {'q': _typed.trim()}), icon: Icons.search)
                  : all.isEmpty
                  ? Nothing(tr('No items yet.'), about: tr('Stock shows here after your first purchase.'))
                  : Nothing(_only == Shelf.out ? tr('Nothing is out of stock.') : tr('Nothing is running out.')),
            ),
          ],
          count: list.length,
          line: (n) => ItemLine(widget.board.desk, list[n]),
        );
      },
    );
  }

  /// By name; those running out with the fewest pieces first.
  List<Item> get _list => sorted([
    for (final one in items(widget.board.figures[widget.board.figures.asks.items].data))
      if ((_only == null || one.shelf == _only) && (_has(one.name, _typed) || _has(one.category, _typed))) one,
  ], (a, b) => _only != null && a.pieces != b.pieces ? a.pieces - b.pieces : fold(a.name).compareTo(fold(b.name)));
}

/// The latest entries of every kind, or of one.
class EntriesPage extends StatefulWidget {
  const EntriesPage({super.key, required this.board, this.kind});

  final Board board;
  final Kind? kind;

  @override
  State<EntriesPage> createState() => _EntriesPageState();
}

class _EntriesPageState extends State<EntriesPage> {
  late Kind? _kind = widget.kind;

  @override
  Widget build(BuildContext context) {
    final board = widget.board, figures = board.figures, ask = figures.asks.entries(most: 60, kind: _kind?.type);
    return FiguresPage(
      board: board,
      title: tr('Recent activity'),
      asks: [ask],
      end: () => ShareButton(
        board,
        ask,
        () => board.sheets.entries(figures[ask].data),
        file: 'Recent_entries',
        about: _kind?.many.now ?? '',
      ),
      made: (context, refresh) {
        final lines = entryLines(board.desk, figures[ask].rows, figures.today);
        return LongPage(
          refresh: refresh,
          head: [
            KindChoice(_kind, (kind) => setState(() => _kind = kind), inset: 0),
            ..._rest(figures, ask, figures[ask].data != null && lines.isEmpty ? noEntries() : null),
          ],
          count: lines.length,
          line: (n) => lines[n],
        );
      },
    );
  }
}

// ── The chart's days ─────────────────────────────────────────────

/// Worked out once for each answer: the chart keeps its place while the rest
/// of the page changes.
Trend trendOf(Board board, Span span) {
  final figures = board.figures, data = figures[figures.asks.trend(span)].data;
  final known = board.trends[span];
  if (known != null && identical(known.data, data) && known.today == figures.today) return known.trend;
  final trend = Trend(span, data, figures.today);
  board.trends[span] = (data: data, today: figures.today, trend: trend);
  return trend;
}
