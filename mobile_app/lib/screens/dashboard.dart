import 'package:material_ui/material_ui.dart';

import '../amounts.dart';
import '../api.dart' show Json;
import '../board.dart';
import '../figures.dart';
import '../language.dart';
import 'chart.dart';
import 'lists.dart';
import 'motion.dart';
import 'parts.dart';
import 'places.dart';
import 'tiles.dart';

typedef _Card = ({String name, List<Ask> asks, Widget Function(BuildContext context) made});

/// The website's dashboard under the day's figures, in the order it is scrolled
/// past; each card is made, and asked for, once it comes near.
List<Widget> dashboard(Board board) => [
  for (final (:name, :asks, :made) in _Cards(board).all)
    Reaching(
      key: ValueKey(name),
      board.figures,
      asks,
      child: Arriving(
        before: board.seen.contains(name),
        arrived: () => board.seen.add(name),
        child: Builder(builder: made),
      ),
    ),
];

/// The colour a bar has beside a name, where it is no chart's own.
Color _bar(BuildContext context, Tone tone) => Theme.of(context).colorScheme.ink(tone)!.withValues(alpha: .75);

class _Cards {
  _Cards(this.board);

  final Board board;

  Figures get _figures => board.figures;
  Asks get _asks => _figures.asks;
  String get _today => _figures.today;
  static const _few = 5;

  List<_Card> get all {
    bool may(Part part) => _figures.may(part);
    final drafts = _figures[_asks.drafts].data as Json?;
    return [
      if (may(Part.alerts)) (name: 'needs', asks: needsAsks(_figures), made: _needs),
      if (may(Part.sales)) (name: 'trend', asks: [_asks.trend(_span('trend', Span.week))], made: _trend),
      if (may(Part.ages)) (name: 'ages', asks: [_asks.ages], made: _ages),
      if (may(Part.expenses))
        (name: 'spent', asks: [_asks.spent, _asks.spentOn(_span('spent', Span.month))], made: _spent),
      if (may(Part.best)) ...[
        (name: 'customers', asks: [_asks.customers(_span('customers', Span.all))], made: (_) => _best(customers: true)),
        (
          name: 'suppliers',
          asks: [_asks.suppliers(_span('suppliers', Span.all))],
          made: (_) => _best(customers: false),
        ),
      ],
      if (may(Part.stock)) ...[
        (name: 'low', asks: [_asks.fewerThan(_least)], made: _low),
        (name: 'fast', asks: [_asks.fast(_fastDays)], made: _fast),
        (name: 'still', asks: [_asks.still(_stillDays)], made: _still),
      ],
      // With no open draft the card steps aside, as on the website.
      if (may(Part.drafts) && (drafts == null || units(drafts['open_drafts']) > 0))
        (name: 'drafts', asks: [_asks.drafts], made: _drafts),
      if (may(Part.names) || may(Part.balances))
        (
          name: 'names',
          asks: [
            if (may(Part.names)) _asks.names,
            if (may(Part.balances)) ...[_asks.balances, _asks.collect, _asks.pay],
          ],
          made: _names,
        ),
      if (may(Part.entries)) (name: 'entries', asks: [_asks.entries(kind: _kind?.type)], made: _entries),
    ];
  }

  Span _span(String card, Span first) => board.of(card, first);

  Widget _spans(String card, List<Span> all) => Choices(
    all,
    now: _span(card, all.first),
    label: (span) => span.label.now,
    choose: (span) => board.choose(card, span),
  );

  Widget _drawn(List<Ask> asks, List<Widget> Function() made, {int lines = 4}) =>
      Drawn(_figures, asks, made, lines: lines);

  // ── What needs the owner's eye ─────────────────────────────────

  Widget _needs(BuildContext context) => Section(
    title: tr('Needs your attention'),
    icon: Icons.notifications_none,
    children: [
      _drawn([_asks.alerts], lines: 2, () {
        final list = needsOf(_figures), whole = board.of('needs', false);
        return [
          if (list.isEmpty) Nothing(tr('All clear'), about: tr('Nothing needs your attention right now.')),
          for (final need in whole ? list : list.take(3)) NeedLine(board, need),
          if (list.length > 3 && !whole)
            MoreLine(tr('Show all %(n)s', {'n': grouped(list.length)}), () => board.choose('needs', true), down: true),
        ];
      }),
    ],
  );

  // ── Sale and profit ────────────────────────────────────────────

  Widget _trend(BuildContext context) {
    final span = _span('trend', Span.week), ask = _asks.trend(span);
    return Section(
      title: tr('Sale and profit'),
      icon: Icons.bar_chart,
      about: tr('How the shop is selling'),
      end: ShareButton(
        board,
        ask,
        () => board.sheets.trend(trendOf(board, span)),
        file: 'Sale_and_profit',
        about: span.label.now,
      ),
      children: [
        _spans('trend', const [Span.week, Span.days30, Span.month, Span.year]),
        _drawn([ask], lines: 6, () {
          final trend = trendOf(board, span), listed = board.of('trend list', false);
          if (trend.empty) {
            return [Nothing(tr('No sale in this time.'), about: tr('The bars fill in as you save sales.'))];
          }
          return [
            TrendChart(trend),
            Line(
              tr('Average per day'),
              icon: Icons.calendar_view_day_outlined,
              about: counted(trend.days, const Phrase('over 1 day'), const Phrase('over %(n)s days')),
              figure: ltr(whole(trend.average)),
            ),
            if (trend.best case final best?)
              Line(tr('Best day'), icon: Icons.star_outline, about: shortDay(best.day), figure: ltr(whole(best.sale))),
            if (!listed)
              MoreLine(tr('See the list'), () => board.choose('trend list', true), down: true)
            else ...[
              const Divider(height: 1),
              for (final bar in trend.bars.reversed)
                if (bar.sale != 0 || bar.profit != 0)
                  Line(
                    trend.pace == Pace.month ? fullMonth(bar.day) : dayLabel(bar.day, _today),
                    figure: ltr(whole(bar.sale)),
                    below: '${tr('Profit')} ${ltr(whole(bar.profit))}',
                    belowTone: toneOf(bar.profit),
                  ),
            ],
          ];
        }),
      ],
    );
  }

  // ── Money to collect, by age ───────────────────────────────────

  Widget _ages(BuildContext context) {
    final only = board.of<Age?>('age', null), ask = _asks.ages;
    return Section(
      title: tr('Money to collect, by age'),
      icon: Icons.schedule,
      end: ShareButton(board, ask, () => board.sheets.ages(_figures[ask].data), file: 'Money_to_collect_by_age'),
      children: [
        _drawn([ask], () {
          final data = _figures[ask].data, everyone = aged(data), list = aged(data, only);
          if (everyone.isEmpty) return [nobodyOwes()];
          final full = board.of('ages all', false),
              most = Age.values.map((age) => age.sum(data)).reduce((a, b) => a > b ? a : b);
          return [
            for (final age in Age.values)
              ColoredBox(
                color: age == only ? Theme.of(context).colorScheme.ground(age.tone) : Colors.transparent,
                child: Line(
                  age.label.now,
                  icon: age == only ? Icons.check_circle : Icons.circle,
                  iconTone: age.tone,
                  dot: true,
                  about: customers(age.count(data)),
                  figure: ltr(whole(age.sum(data))),
                  meter: Meter(most <= 0 ? 0 : age.sum(data) / most, _bar(context, age.tone)),
                  tap: () => board.choose('age', age == only ? null : age),
                ),
              ),
            const Divider(height: 1),
            Note(
              only == null
                  ? tr('Longest wait first. Press a box above to see only those customers.')
                  : tr('Showing one box. Press it again to see everyone.'),
            ),
            if (list.isEmpty) Nothing(tr('Nobody in this box.')),
            for (final one in full ? list : list.take(_few)) OwedLine(board.desk, one, collect: true),
            if (list.length > _few && !full)
              MoreLine(
                tr('See all %(n)s customers', {'n': grouped(list.length)}),
                () => _figures.may(Part.balances)
                    ? openPage(context, OwedPage(board: board, collect: true))
                    : board.choose('ages all', true),
                down: !_figures.may(Part.balances),
              ),
          ];
        }),
      ],
    );
  }

  // ── Expenses ───────────────────────────────────────────────────

  Widget _spent(BuildContext context) {
    final span = _span('spent', Span.month), ask = _asks.spentOn(span);
    return Section(
      title: tr('Expenses'),
      icon: Icons.account_balance_wallet_outlined,
      about: tr('What the shop spent'),
      end: ShareButton(
        board,
        ask,
        () => board.sheets.expenses(_figures[ask].data),
        file: 'Expenses',
        about: span.label.now,
      ),
      children: [
        _drawn([_asks.spent], lines: 1, () => [spentSoFar(_figures)]),
        _spans('spent', const [Span.month, Span.days30, Span.year]),
        _drawn([ask], () {
          final list = ranked(_figures[ask].data), all = spentInAll(list);
          if (list.isEmpty) return [Nothing(tr('No expense in this time.'), about: spentHint)];
          final most = list.map((one) => one.amount).reduce((a, b) => a > b ? a : b);
          return [
            for (final one in list)
              Line(
                one.name.isEmpty ? '—' : one.name,
                figure: ltr(whole(one.amount)),
                below: ltr('${share(one.amount, all)}%'),
                meter: Meter(one.amount / most, _bar(context, Tone.bad)),
              ),
            Line(tr('Total'), figure: ltr(whole(all)), tone: Tone.bad, strong: true),
          ];
        }),
        MoreLine(tr("Today's expenses"), () => openPage(context, SpentPage(board: board))),
      ],
    );
  }

  // ── Top customers and top suppliers ────────────────────────────

  Widget _best({required bool customers}) {
    final card = customers ? 'customers' : 'suppliers', span = _span(card, Span.all);
    final ask = customers ? _asks.customers(span) : _asks.suppliers(span);
    return Section(
      title: customers ? tr('Top customers') : tr('Top suppliers'),
      icon: customers ? Icons.emoji_events_outlined : Icons.local_shipping_outlined,
      about: customers ? tr('Who buys the most from you') : tr('Whom you buy the most from'),
      end: ShareButton(
        board,
        ask,
        () => board.sheets.best(_figures[ask].data, customers: customers),
        file: customers ? 'Top_customers' : 'Top_suppliers',
        about: span.label.now,
      ),
      children: [
        _spans(card, const [Span.all, Span.year, Span.month]),
        _drawn([ask], () {
          final list = _figures[ask].rows.take(_few).toList();
          if (list.isEmpty) {
            return [
              Nothing(customers ? tr('No sale to a named customer in this time.') : tr('No purchase in this time.')),
            ];
          }
          return [
            for (final (n, row) in list.indexed)
              Ranked(
                n + 1,
                '${row['party_name'] ?? ''}',
                about: [
                  counted(units(row['invoice_count']), const Phrase('1 bill'), const Phrase('%(n)s bills')),
                  if (dayIn(row['last_purchase']) case final day?) tr('last on %(date)s', {'date': shortDay(day)}),
                ].join(' · '),
                figure: ltr(whole(amount(row[customers ? 'total_purchases' : 'total_purchased'] ?? row['total']))),
              ),
          ];
        }),
      ],
    );
  }

  // ── Stock: running out, selling fast, not selling ──────────────

  int get _least => board.of('low', 5);
  int get _fastDays => board.of('fast', 30);
  int get _stillDays => board.of('still', 30);

  String _pieces(int n) => counted(n, const Phrase('1 piece'), const Phrase('%(n)s pieces'));

  Widget _low(BuildContext context) {
    final ask = _asks.fewerThan(_least), none = _least == 1;
    List<Item> list() => runningOut(_figures[ask].data, none: none);
    String label(int least) => switch (least) {
      3 => tr('Fewer than 3'),
      5 => tr('Fewer than 5'),
      10 => tr('Fewer than 10'),
      _ => tr('Finished'),
    };
    return Section(
      title: tr('Running out'),
      icon: Icons.production_quantity_limits,
      about: tr('Few pieces left'),
      end: ShareButton(board, ask, () => board.sheets.low(list()), file: 'Running_out', about: label(_least)),
      children: [
        Choices(const [3, 5, 10, 1], now: _least, label: label, choose: (least) => board.choose('low', least)),
        _drawn([ask], () {
          final found = list();
          if (found.isEmpty) return [Nothing(tr('Nothing is this low.'))];
          return [
            for (final item in found.take(_few)) ItemLine(board.desk, item, low: true),
            if (found.length > _few)
              MoreLine(
                tr('and %(n)s more', {'n': grouped(found.length - _few)}),
                () => openPage(context, StockPage(board: board, only: none ? Shelf.out : Shelf.low)),
              ),
          ];
        }),
      ],
    );
  }

  Widget _days(String card, List<int> all, int now) => Choices(
    all,
    now: now,
    label: (days) => switch (days) {
      7 => tr('7 days'),
      30 => tr('30 days'),
      60 => tr('60 days'),
      _ => tr('90 days'),
    },
    choose: (days) => board.choose(card, days),
  );

  Widget _fast(BuildContext context) {
    final ask = _asks.fast(_fastDays);
    return Section(
      title: tr('Selling fast'),
      icon: Icons.local_fire_department_outlined,
      about: tr('Sold the most pieces'),
      end: ShareButton(board, ask, () => board.sheets.fast(_figures[ask].data), file: 'Selling_fast'),
      children: [
        _days('fast', const [7, 30, 90], _fastDays),
        _drawn([ask], () {
          final list = _figures[ask].rows.take(_few).toList();
          if (list.isEmpty) return [Nothing(tr('Nothing sold in this time.'))];
          return [
            for (final (n, row) in list.indexed)
              Ranked(
                n + 1,
                '${row['item_name'] ?? ''}',
                about: '${tr('sale')} ${ltr(whole(amount(row['revenue'])))}',
                figure: _pieces(units(row['units_sold'])),
              ),
          ];
        }),
      ],
    );
  }

  Widget _still(BuildContext context) {
    final ask = _asks.still(_stillDays);
    return Section(
      title: tr('Not selling'),
      icon: Icons.hourglass_empty,
      about: tr('No sale for a long time'),
      end: ShareButton(board, ask, () => board.sheets.still(_figures[ask].data), file: 'Not_selling'),
      children: [
        _days('still', const [30, 60, 90], _stillDays),
        _drawn([ask], () {
          final list = _figures[ask].rows, all = board.of('still all', false);
          if (list.isEmpty) return [Nothing(tr('Nothing has waited this long.'))];
          return [
            for (final row in all ? list : list.take(_few))
              Line(
                '${row['item_name'] ?? ''}',
                icon: Icons.smartphone,
                about: switch (dayIn(row['last_sold_date'])) {
                  final day? => [
                    tr('Not sold for %(n)s days', {'n': grouped(units(row['days_stale']))}),
                    tr('last on %(date)s', {'date': shortDay(day)}),
                  ].join(' · '),
                  null => tr('Never sold'),
                },
                figure: _pieces(units(row['units_in_stock'])),
              ),
            if (list.length > _few && !all)
              MoreLine(
                tr('and %(n)s more', {'n': grouped(list.length - _few)}),
                () => board.choose('still all', true),
                down: true,
              ),
          ];
        }),
      ],
    );
  }

  // ── Draft bills ────────────────────────────────────────────────

  Widget _drafts(BuildContext context) {
    final ask = _asks.drafts;
    return Section(
      title: tr('Draft bills'),
      icon: Icons.edit_note,
      end: ShareButton(board, ask, () => board.sheets.drafts(_figures[ask].data), file: 'Draft_bills'),
      children: [
        _drawn([ask], lines: 3, () {
          final data = _figures[ask].data! as Json, oldest = units(data['oldest_days']);
          final place = [Place.pending, Place.draft].where((place) => place.shownTo(_figures.stage)).firstOrNull;
          return [
            Trio([
              (name: tr('Drafts still open'), value: grouped(units(data['open_drafts'])), about: '', tone: null),
              (
                name: tr('Pieces held'),
                value: grouped(units(data['reserved_units'])),
                about: tr('cannot be sold meanwhile'),
                tone: null,
              ),
              (
                name: tr('Oldest draft'),
                value: grouped(oldest),
                about: oldest == 1 ? tr('day') : tr('days'),
                tone: null,
              ),
            ]),
            for (final row in rowsOf(data['recent']))
              Line(
                '${row['customer'] ?? ''}',
                icon: Icons.edit_note,
                about: [
                  ltr('#${row['draft_invoice_id']}'),
                  if (dayIn(row['draft_date']) case final day?) shortDay(day),
                  switch (units(row['days_outstanding'])) {
                    > 0 && final days => counted(
                      days,
                      const Phrase('open for 1 day'),
                      const Phrase('open for %(n)s days'),
                    ),
                    _ => tr('opened today'),
                  },
                ].join(' · '),
                figure: _pieces(units(row['reserved_units'])),
              ),
            if (place != null) MoreLine(place.label.now, () => openPlace(context, board.desk, place)),
          ];
        }),
      ],
    );
  }

  // ── Customers and suppliers, and what is owed ──────────────────

  Widget _names(BuildContext context) {
    final names = _figures.may(Part.names), owes = _figures.may(Part.balances);
    final asks = [
      if (names) _asks.names,
      if (owes) ...[_asks.balances, _asks.collect, _asks.pay],
    ];
    return Section(
      title: tr('Customers and suppliers'),
      icon: Icons.people_outline,
      end: owes
          ? ShareButton(
              board,
              _asks.balances,
              () => board.sheets.everyBalance(balances(_figures[_asks.balances].data)),
              file: 'Every_balance',
            )
          : null,
      children: [
        _drawn(asks, () {
          int kinds(String kind) => _figures[_asks.names].rows
              .where((row) => row['party_type'] == kind || row['party_type'] == 'Both')
              .length;
          final everyBalance = owes ? balances(_figures[_asks.balances].data) : const <Owed>[];
          return [
            Trio([
              if (names) ...[
                (name: tr('Customers'), value: grouped(kinds('Customer')), about: '', tone: null),
                (name: tr('Suppliers'), value: grouped(kinds('Vendor')), about: '', tone: null),
              ],
              if (owes)
                (
                  name: tr('With a balance'),
                  value: grouped(everyBalance.length),
                  about: tr('money owed either way'),
                  tone: null,
                ),
            ]),
            if (owes) ...[
              for (final collect in [true, false])
                if (owed(_figures[collect ? _asks.collect : _asks.pay].data, collect: collect) case final list)
                  Line(
                    collect ? tr('They owe you') : tr('You owe them'),
                    icon: collect ? Icons.south_west : Icons.north_east,
                    iconTone: collect ? Tone.good : Tone.bad,
                    about: collect ? customers(list.length) : suppliers(list.length),
                    figure: ltr(whole(owedInAll(list))),
                    tone: collect ? Tone.good : Tone.bad,
                    tap: () => openPage(context, OwedPage(board: board, collect: collect)),
                  ),
              MoreLine(tr('See every balance'), () => openPage(context, BalancesPage(board: board))),
            ],
          ];
        }),
      ],
    );
  }

  // ── Recent entries ─────────────────────────────────────────────

  Kind? get _kind => board.of('entries', null);

  Widget _entries(BuildContext context) {
    final ask = _asks.entries(kind: _kind?.type);
    return Section(
      title: tr('Recent entries'),
      icon: Icons.history,
      about: tr('Newest first.'),
      end: ShareButton(
        board,
        ask,
        () => board.sheets.entries(_figures[ask].data),
        file: 'Recent_entries',
        about: _kind?.many.now ?? '',
      ),
      children: [
        KindChoice(_kind, (kind) => board.choose('entries', kind)),
        _drawn([ask], () {
          final list = _figures[ask].rows;
          return [
            if (list.isEmpty) noEntries(),
            ...entryLines(board.desk, list.take(8).toList(), _today),
            if (list.isNotEmpty)
              MoreLine(tr('See more entries'), () => openPage(context, EntriesPage(board: board, kind: _kind))),
          ];
        }),
      ],
    );
  }
}
