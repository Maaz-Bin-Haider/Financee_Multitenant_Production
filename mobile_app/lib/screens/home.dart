import 'package:material_ui/material_ui.dart';

import '../amounts.dart';
import '../api.dart' show Json;
import '../app.dart' show appName;
import '../board.dart';
import '../desk.dart';
import '../figures.dart';
import '../language.dart';
import '../unsaved.dart';
import 'all.dart' show CompanyTitle, RenewalNotice;
import 'dashboard.dart';
import 'entering.dart' show goOn, numbered;
import 'lists.dart';
import 'parts.dart';
import 'pin.dart';
import 'places.dart';
import 'tiles.dart';

/// The four entries made most and the day's figures, then all the rest of the
/// website's dashboard as the page is scrolled. Every figure is the
/// dashboard's own, and opens what it is made of.
class HomePage extends StatelessWidget {
  const HomePage({super.key, required this.board, required this.refresh});

  final Board board;
  final Future<void> Function() refresh;

  static const _four = [Making.sale, Making.purchase, Making.receipt, Making.payment];

  Desk get _desk => board.desk;
  Figures get _figures => board.figures;

  @override
  Widget build(BuildContext context) => ListenableBuilder(
    listenable: Listenable.merge([board, _desk.unfinished, _desk.session]),
    builder: (context, _) {
      final sections = dashboard(board), stage = _figures.stage;
      final side = ((MediaQuery.sizeOf(context).width - 480) / 2).clamp(16.0, double.infinity);
      return Scaffold(
        appBar: AppBar(
          toolbarHeight: 64,
          titleSpacing: 16,
          title: Row(
            spacing: 12,
            children: [
              ExcludeSemantics(
                child: ClipRRect(
                  borderRadius: BorderRadius.circular(10),
                  child: Image.asset('assets/logo.png', width: 38, height: 38),
                ),
              ),
              Expanded(child: CompanyTitle(appName, stage.company)),
            ],
          ),
          actions: [LookButton(_desk), const SizedBox(width: 6)],
        ),
        body: Reaching(
          _figures,
          _tileAsks,
          child: SafeArea(
            child: RefreshIndicator(
              onRefresh: refresh,
              child: CustomScrollView(
                physics: const AlwaysScrollableScrollPhysics(),
                // A section is asked for this long before it is seen.
                scrollCacheExtent: const ScrollCacheExtent.pixels(300),
                slivers: [
                  SliverPadding(
                    padding: EdgeInsets.fromLTRB(side, 8, side, 16),
                    sliver: SliverToBoxAdapter(
                      child: Spaced(children: _head(context, alone: sections.isEmpty)),
                    ),
                  ),
                  SliverPadding(
                    padding: EdgeInsets.symmetric(horizontal: side),
                    sliver: SliverList.list(
                      children: [
                        for (final section in sections)
                          Padding(key: section.key, padding: const EdgeInsets.only(bottom: 24), child: section),
                      ],
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
      );
    },
  );

  List<Widget> _head(BuildContext context, {required bool alone}) {
    final stage = _figures.stage, day = _day(context), tiles = _tiles(context);
    final four = [
      for (final one in _four)
        if (one.shownTo(stage)) _Big(one, () => startNew(context, _desk, one)),
    ];
    return [
      if (stage.renewal case final renewal?) RenewalNotice(renewal),
      if (_desk.session.offersPin) PinOffer(session: _desk.session),
      for (final entry in _desk.unfinished.all)
        if (!entry.empty) _Unfinished(_desk, entry),
      if (four.isNotEmpty) _Four(four),
      if (day.isEmpty && tiles.isEmpty && alone)
        Notice(tr('Your account has no figures to show here.'), tone: Tone.plain)
      else ...[
        _Today(loaded: _Loaded(_figures, _tileAsks, refresh), figures: day),
        if (tiles.isNotEmpty) Pairs(tiles),
      ],
    ];
  }

  Asks get _asks => _figures.asks;
  bool _may(Part part) => _figures.may(part);

  /// What the tiles are made of.
  List<Ask> get _tileAsks => [
    if (_may(Part.sales)) _asks.sold,
    if (_may(Part.expenses)) _asks.spent,
    if (_may(Part.sales) && _may(Part.expenses)) _asks.soldThisMonth,
    if (_may(Part.cash)) _asks.cash,
    if (_may(Part.balances)) ...[_asks.banks, _asks.collect, _asks.pay],
    if (_may(Part.stock)) _asks.stock,
    if (_may(Part.worth)) _asks.worth,
  ];

  /// One of the day's figures: what it is made of, and what it says once all
  /// of that has come.
  Widget _tile(
    BuildContext context,
    String title,
    IconData icon,
    List<Ask> asks,
    ({int value, String about, Tone? tone}) Function() told,
    Widget Function() page, {
    TileLook look = TileLook.card,
    Tone? means,
  }) {
    final held = [for (final ask in asks) _figures[ask]], lost = held.any((one) => one.failed && !one.asking);
    if (held.any((one) => one.data == null)) {
      return Tile(
        title,
        icon: icon,
        look: look,
        means: means,
        again: lost ? () => asks.where((ask) => _figures[ask].failed).toList().forEach(_figures.again) : null,
      );
    }
    final (:value, :about, :tone) = told();
    // Without internet the card on top says for all of them from when they are.
    final alone = lost && !_figures.cut;
    return Tile(
      title,
      icon: icon,
      look: look,
      means: means,
      value: value,
      about: alone ? OldLine.text(held.map((one) => one.at!).reduce((a, b) => a.isBefore(b) ? a : b)) : about,
      old: alone,
      tone: tone,
      open: () => openPage(context, page()),
    );
  }

  Json _said(Ask ask) => _figures[ask].data! as Json;

  /// The day's own figures, the sale first.
  List<Widget> _day(BuildContext context) {
    const look = TileLook.night;
    return [
      if (_may(Part.sales)) ...[
        _tile(
          context,
          tr('Sales today'),
          Icons.shopping_cart_checkout,
          [_asks.sold],
          () {
            final bills = units(_said(_asks.sold)['invoice_count']);
            return (
              value: amount(_said(_asks.sold)['sales_today']),
              about: bills == 0 ? tr('No sale yet today') : billsOf(bills),
              tone: null,
            );
          },
          () => SalesPage(board: board),
          look: TileLook.first,
        ),
        _tile(
          context,
          tr('Profit today'),
          Icons.trending_up,
          [_asks.sold],
          () {
            final sale = amount(_said(_asks.sold)['sales_today']), profit = amount(_said(_asks.sold)['profit_today']);
            return (
              value: profit,
              about: sale > 0
                  ? tr('%(part)s of the sale', {'part': '${(profit * 100 / sale).toStringAsFixed(1)}%'})
                  : tr('sale price minus cost'),
              tone: Tone.good,
            );
          },
          () => SalesPage(board: board),
          look: look,
        ),
      ],
      if (_may(Part.expenses))
        _tile(
          context,
          tr('Expenses today'),
          Icons.account_balance_wallet_outlined,
          [_asks.spent],
          () {
            final spent = _said(_asks.spent);
            return (
              value: amount(spent['today']),
              about: tr('This month: %(amt)s', {'amt': whole(amount(spent['this_month']))}),
              tone: Tone.bad,
            );
          },
          () => SpentPage(board: board),
          look: look,
        ),
      if (_may(Part.sales) && _may(Part.expenses))
        _tile(
          context,
          tr('Net profit this month'),
          Icons.calendar_month_outlined,
          [_asks.soldThisMonth, _asks.spent],
          () {
            final net = netOf(_figures)!.net;
            return (
              value: net,
              about: net < 0 ? tr('Expenses are ahead of profit so far') : tr('Profit on goods minus expenses, so far'),
              tone: net < 0 ? Tone.warn : Tone.good,
            );
          },
          () => NetPage(board: board),
          look: look,
        ),
    ];
  }

  /// How the shop stands: money, what is owed, and stock.
  List<Widget> _tiles(BuildContext context) {
    final currency = _figures.stage.currency;
    return [
      if (_may(Part.cash))
        _tile(context, tr('Cash'), Icons.payments_outlined, [_asks.cash], () {
          final cash = amount(_said(_asks.cash)['cash_balance']);
          return (value: cash, about: cash < 0 ? tr('Below zero') : withLakh(cash, tr('in the shop')), tone: null);
        }, () => MoneyPage(board: board)),
      if (_may(Part.balances)) ...[
        _tile(context, tr('In bank'), Icons.account_balance_outlined, [_asks.banks], () {
          final banks = _said(_asks.banks), owe = amount(banks['credit_total']);
          final all = amount(banks['debit_total']) - owe;
          return (
            value: all,
            about: owe > 0
                ? tr('%(amt)s owed to the bank is taken off', {'amt': whole(owe)})
                : withLakh(
                    all,
                    counted(
                      accounts(banks).length,
                      const Phrase('1 bank account'),
                      const Phrase('%(n)s bank accounts'),
                    ),
                  ),
            tone: null,
          );
        }, () => MoneyPage(board: board)),
        for (final collect in [true, false])
          _tile(
            context,
            collect ? tr('Receivable') : tr('Payable'),
            collect ? Icons.south_west : Icons.north_east,
            [collect ? _asks.collect : _asks.pay],
            () {
              final list = owed(_figures[collect ? _asks.collect : _asks.pay].data, collect: collect);
              final all = owedInAll(list);
              return (
                value: all,
                about: withLakh(
                  all,
                  collect
                      ? counted(list.length, const Phrase('from 1 customer'), const Phrase('from %(n)s customers'))
                      : counted(list.length, const Phrase('to 1 supplier'), const Phrase('to %(n)s suppliers')),
                ),
                tone: collect ? Tone.good : Tone.bad,
              );
            },
            () => OwedPage(board: board, collect: collect),
            means: collect ? Tone.good : Tone.bad,
          ),
      ],
      if (_may(Part.stock))
        _tile(context, tr('Available stock'), Icons.inventory_2_outlined, [_asks.stock], () {
          final cost = _may(Part.worth) ? _figures[_asks.worth].data as Json? : null;
          return (
            value: units(_said(_asks.stock)['total_units']) * 100,
            about: cost == null
                ? tr('pieces')
                : tr('pieces, worth %(amt)s', {'amt': _worth(amount(cost['purchase_value']), currency)}),
            tone: null,
          );
        }, () => StockPage(board: board)),
    ];
  }

  static String _worth(int size, String currency) => '${signOf(currency)} ${short(size)}';
}

/// One of the four entries made most: a picture in the colour of what it means,
/// and its name.
class _Big extends StatelessWidget {
  const _Big(this.making, this.press);

  final Making making;
  final VoidCallback press;

  @override
  Widget build(BuildContext context) {
    final colours = Theme.of(context).colorScheme;
    final wide = _Four.wide(context);
    final name = Text(making.short.now, textAlign: TextAlign.center);
    final stamp = Stamp(making.icon, tone: making.place.tone, size: wide ? 40 : 52, full: true);
    return Springy(
      child: FilledButton(
        style: FilledButton.styleFrom(
          backgroundColor: Colors.transparent,
          foregroundColor: colours.onSurface,
          overlayColor: colours.primary,
          minimumSize: const Size(0, 48),
          padding: EdgeInsets.symmetric(horizontal: wide ? 8 : 2, vertical: 10),
          textStyle: Theme.of(context).textTheme.titleSmall,
        ),
        onPressed: press,
        child: wide
            ? Row(
                spacing: 12,
                children: [
                  stamp,
                  Flexible(child: name),
                ],
              )
            : Column(
                spacing: 8,
                children: [
                  stamp,
                  FittedBox(fit: BoxFit.scaleDown, child: name),
                ],
              ),
      ),
    );
  }
}

/// All four in one row, or two to a row where the user's text is large.
class _Four extends StatelessWidget {
  const _Four(this.all);

  final List<Widget> all;

  static bool wide(BuildContext context) => MediaQuery.textScalerOf(context).scale(16) > 21;

  @override
  Widget build(BuildContext context) => Card(
    child: Padding(
      padding: const EdgeInsets.all(6),
      child: wide(context)
          ? Pairs(all)
          : Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [for (final one in all) Expanded(child: one)],
            ),
    ),
  );
}

/// The day on the night blue: when it is, what was sold, and what is left of
/// it.
class _Today extends StatelessWidget {
  const _Today({required this.loaded, required this.figures});

  final Widget loaded;
  final List<Widget> figures;

  @override
  Widget build(BuildContext context) => Night(
    padding: const EdgeInsets.fromLTRB(4, 6, 4, 8),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Padding(padding: const EdgeInsetsDirectional.only(start: 14), child: loaded),
        if (figures.isNotEmpty) ...[
          // The first over the whole width, and so a last one without another.
          figures.first,
          for (var n = 1; n < figures.length; n += 2) ...[
            const Divider(indent: 14, endIndent: 14),
            Pairs(figures.sublist(n, n + 2 > figures.length ? figures.length : n + 2), gap: 4),
          ],
        ],
      ],
    ),
  );
}

/// From light to dark, or back. It stays so on this phone.
class LookButton extends StatelessWidget {
  const LookButton(this.desk, {super.key});

  final Desk desk;

  @override
  Widget build(BuildContext context) {
    final dark = Theme.of(context).brightness == Brightness.dark;
    return IconButton(
      onPressed: () => desk.look.value = dark ? Brightness.light : Brightness.dark,
      tooltip: dark ? tr('Light Mode') : tr('Dark Mode'),
      icon: Icon(dark ? Icons.light_mode_outlined : Icons.dark_mode_outlined),
    );
  }
}

/// The day the figures are for, when they came, and a way to ask again.
class _Loaded extends StatelessWidget {
  const _Loaded(this.figures, this.asks, this.refresh);

  final Figures figures;
  final List<Ask> asks;
  final Future<void> Function() refresh;

  @override
  Widget build(BuildContext context) {
    final held = [for (final ask in asks) figures[ask]], asking = held.any((one) => one.asking);
    final times = [for (final one in held) ?one.at]..sort();
    final theme = Theme.of(context);
    return Row(
      children: [
        Expanded(
          child: Wrap(
            crossAxisAlignment: WrapCrossAlignment.center,
            spacing: 8,
            children: [
              Text(shortDay(figures.today), style: theme.textTheme.titleMedium),
              if (times.isNotEmpty)
                Text(
                  tr('Updated %(time)s', {'time': OldLine.when(times.first)}),
                  style: theme.textTheme.bodyMedium?.copyWith(color: theme.colorScheme.onSurfaceVariant),
                ),
            ],
          ),
        ),
        IconButton(
          onPressed: asking ? null : refresh,
          tooltip: tr('Refresh'),
          icon: asking
              ? const SizedBox.square(dimension: 20, child: CircularProgressIndicator(strokeWidth: 2.5))
              : const Icon(Icons.refresh),
        ),
      ],
    );
  }
}

/// An entry that was begun and not saved, or one nobody knows the fate of.
class _Unfinished extends StatelessWidget {
  const _Unfinished(this.desk, this.entry);

  final Desk desk;
  final Unsaved entry;

  @override
  Widget build(BuildContext context) {
    final colours = Theme.of(context).colorScheme, unsure = entry.key != null;
    final what = entry.number == null ? entry.doc.fresh.now : numbered(entry.doc, entry.number!);
    return Card(
      clipBehavior: Clip.antiAlias,
      color: colours.ground(Tone.warn),
      shape: RoundedRectangleBorder(
        borderRadius: cardCorner,
        side: BorderSide(color: colours.ink(Tone.warn)!.withValues(alpha: .25)),
      ),
      child: ListTile(
        textColor: colours.ink(Tone.warn),
        iconColor: colours.ink(Tone.warn),
        leading: Stamp(unsure ? Icons.cloud_off_outlined : Icons.edit_note, tone: Tone.warn),
        title: Text('$what · ${unsure ? tr('Was it saved?') : tr('Unfinished')}'),
        subtitle: entry.about.isEmpty ? null : Text(entry.about),
        trailing: const Icon(Icons.chevron_right),
        onTap: () => goOn(context, desk, entry),
      ),
    );
  }
}
