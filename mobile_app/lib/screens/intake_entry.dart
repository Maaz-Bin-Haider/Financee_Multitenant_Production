import 'package:material_ui/material_ui.dart';

import '../deals.dart';
import '../desk.dart';
import '../amounts.dart' show counted, exact;
import '../carried.dart';
import '../intake.dart';
import '../language.dart';
import '../matcher.dart' show Entry;
import '../sale.dart' show rightQuantity;
import '../session.dart' show Stock;
import '../shipping.dart';
import '../unsaved.dart';
import 'entering.dart';
import 'entry_parts.dart';
import 'opening_stock.dart';
import 'parts.dart';
import 'places.dart' show openPage;
import 'purchase.dart';

/// A purchase being entered or changed, or a load of opening stock being
/// entered, for each way a company keeps its stock.
class IntakeEntryPage extends StatefulWidget {
  const IntakeEntryPage({super.key, required this.desk, required this.entry, this.again = false});

  final Desk desk;
  final IntakeEntry entry;

  /// It was begun before, and left.
  final bool again;

  @override
  State<IntakeEntryPage> createState() => _IntakeEntryPageState();
}

class _IntakeEntryPageState extends State<IntakeEntryPage> with Entering<IntakeEntryPage, IntakeEntry> {
  late final _note = TextEditingController(text: entry.note);
  final _party = FocusNode();
  final _partyAt = GlobalKey();
  final _shippingAt = GlobalKey();

  @override
  Desk get desk => widget.desk;
  @override
  late final Carried lists = desk.carried(widget.entry.doc.key);

  @override
  void initState() {
    super.initState();
    begin(widget.entry, again: widget.again);
    _prepare();
  }

  void _prepare() {
    entry.carried = lists;
    lists.ask();
    if (entry.key == null) entry.check();
  }

  @override
  void dispose() {
    _note.dispose();
    _party.dispose();
    super.dispose();
  }

  @override
  IntakeEntry fresh() => newEntry(desk, entry.doc) as IntakeEntry;

  @override
  void emptied() {
    _note.clear();
    _prepare();
  }

  @override
  Widget reopened() => PurchasePage(desk: desk, number: entry.number!);

  @override
  List<Need> get needs => entry.needs;
  @override
  Future<void> check() => entry.check();
  @override
  Set<Object> get leftOut => entry.leftOut;

  /// A change of the shipping changes a voucher of its own: its user says so.
  @override
  Future<String?> agreed() async {
    final shipping = entry.shippingIn(lists);
    if (shipping == null || shipping.change == ShippingChange.none) return null;
    final yes = await asking(() => sure(context, tr('Confirm shipping'), shipping.said, tr('Yes, save'), grave: false));
    return yes ? null : '';
  }

  @override
  void show(Object? spot) {
    final line = spot ?? entry.lines.where((line) => line.leftOut.isNotEmpty).firstOrNull;
    final (at, focus) = switch (line) {
      Spot.party => (_partyAt.currentContext, _party),
      Spot.payment => (_shippingAt.currentContext, null),
      final line? => switch (GlobalObjectKey<IntakeCardState>(line).currentState) {
        final card? => (card.context, card.wanted),
        null => (null, null),
      },
      null => (null, null),
    };
    goTo(at, focus);
  }

  @override
  Future<void> told(Outcome outcome) async {
    switch (outcome) {
      case Saved(:final number, :final opened?):
        replace(
          entry.opening
              ? OpeningStockPage(desk: desk, number: number, opened: opened, said: tr('Opening stock saved'))
              : PurchasePage(desk: desk, number: number, opened: opened, said: tr('Purchase saved successfully.')),
        );
      case Saved():
        leave();
      case Question(:final message):
        setState(() => refused = message);
      case NotSaved() || NoWord():
        break; // told on the page
    }
  }

  void _remove(IntakeLine line) => removed(
    line.item.isEmpty ? tr('The line') : [line.item, if (line.pieces > 0) piecesText(line.pieces)].join(' · '),
    entry.removeLine(line),
  );

  @override
  String get label => entry.opening
      ? tr('Save Opening Stock')
      : entry.number == null
      ? tr('Save Purchase')
      : tr('Update Purchase');
  @override
  String get about => piecesText(entry.pieces);
  @override
  int get total => entry.total;

  @override
  List<Widget> form(BuildContext context) {
    final shipping = entry.shippingIn(lists), sites = lists.sites;
    return [
      if (lists.failed && !lists.known) Retry(lists.ask, text: tr('The lists of this page could not be loaded.')),
      ..._head(),
      for (final line in entry.lines)
        IntakeCard(
          key: GlobalObjectKey<IntakeCardState>(line),
          desk: desk,
          entry: entry,
          line: line,
          lists: lists,
          shipping: shipping,
          tried: tried,
          remove: () => _remove(line),
        ),
      OutlinedButton.icon(
        onPressed: () {
          final line = entry.blank();
          WidgetsBinding.instance.addPostFrameCallback((_) {
            if (mounted) show(line);
          });
        },
        icon: const Icon(Icons.add),
        label: Text(tr('Add another item')),
      ),
      if (shipping != null && (shipping.total > 0 || shipping.saved != null))
        ShippingCard(
          key: _shippingAt,
          shipping: shipping,
          parties: lists.parties,
          cashDeal: entry.cash,
          tried: tried,
          choose: (payer) => entry.set(() => entry.payer = payer),
        ),
      if (sites != null)
        SiteBox(
          sites: sites,
          where: entry.where,
          chosen: entry.siteIn(sites),
          choose: (site) => entry.set(() => entry.site = site),
        ),
      if (!entry.opening)
        NoteBox(text: _note, changed: entry.setNote, label: '${tr('Description')} ${tr('(optional)')}'),
    ];
  }

  /// Credit or cash, from whom, and the day.
  List<Widget> _head() => [
    if (entry.opening)
      Text(tr('Load the stock you already hold at go-live — serial-tracked, costed, and with no vendor payable.'))
    else
      SegmentedButton<bool>(
        segments: [
          ButtonSegment(value: false, icon: const Icon(Icons.schedule), label: Text(tr('Credit Purchase'))),
          ButtonSegment(value: true, icon: const Icon(Icons.payments_outlined), label: Text(tr('Cash Purchase'))),
        ],
        selected: {entry.cash},
        onSelectionChanged: (chosen) => entry.setCash(chosen.single),
      ),
    if (!entry.cash)
      PickBox<String>(
        key: _partyAt,
        label: entry.opening ? '${tr('Reference vendor')} ${tr('(optional — no payable)')}' : tr('Vendor / Party'),
        entries: lists.parties,
        picked: entry.party,
        pick: entry.setParty,
        focus: _party,
        waiting: !lists.known && lists.asking,
        again: lists.failed && !lists.known ? lists.ask : null,
        missing: tried && !entry.opening && entry.party.isEmpty ? tr('Pick one from the list') : null,
      ),
    DayBox(
      label: entry.opening ? tr('As-of date') : tr('Purchase Date'),
      day: entry.day,
      today: desk.stage.today,
      pick: entry.setDay,
    ),
  ];
}

/// One item that comes in, at one price.
class IntakeCard extends StatefulWidget {
  const IntakeCard({
    super.key,
    required this.desk,
    required this.entry,
    required this.line,
    required this.lists,
    required this.shipping,
    required this.tried,
    required this.remove,
  });

  final Desk desk;
  final IntakeEntry entry;
  final IntakeLine line;
  final Carried lists;
  final Shipping? shipping;
  final bool tried;
  final VoidCallback remove;

  @override
  State<IntakeCard> createState() => IntakeCardState();
}

class IntakeCardState extends State<IntakeCard> {
  static const _few = 3;

  final _item = FocusNode();
  final _price = FocusNode();
  final _quantity = FocusNode();
  final _rate = FocusNode();

  IntakeEntry get _entry => widget.entry;
  IntakeLine get _line => widget.line;

  @override
  void dispose() {
    for (final one in [_item, _price, _quantity, _rate]) {
      one.dispose();
    }
    super.dispose();
  }

  /// The first box that still needs something; none when it is the serials.
  FocusNode? get wanted => _line.item.isEmpty
      ? _item
      : _line.counted && !rightQuantity(_line.pieces)
      ? _quantity
      : _entry.costProblem(_line.price) != null
      ? _price
      : rateOf(_line.rate).wrong
      ? _rate
      : null;

  void _pick(String name) {
    // Mixed companies: the item itself says how it is kept.
    final counted = switch (_entry.stock) {
      Stock.serial => false,
      Stock.quantity => true,
      Stock.mixed => widget.lists.stock.containsKey(itemKey(name)),
    };
    _entry.setItem(_line, name, counted: counted);
    if (name.isEmpty || widget.lists.names == null) return;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) wanted?.requestFocus();
    });
  }

  @override
  Widget build(BuildContext context) {
    final line = _line, lists = widget.lists, tried = widget.tried && !line.untouched, shipping = widget.shipping;
    final wrongPrice = _entry.costProblem(line.price);
    final stock = line.counted ? stockText(lists, line.item) : null;
    return Card(
      clipBehavior: Clip.antiAlias,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 16, 16, 12),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              spacing: 12,
              children: [
                PickBox<String>(
                  label: tr('Item Name'),
                  icon: Icons.inventory_2_outlined,
                  entries: lists.names,
                  picked: line.item,
                  pick: _pick,
                  focus: _item,
                  waiting: !lists.known && lists.asking,
                  again: lists.failed && !lists.known ? lists.ask : null,
                  missing: tried && line.item.isEmpty ? tr('Pick one from the list') : null,
                  end: RemoveButton(line.item.isEmpty ? tr('The line') : line.item, widget.remove),
                ),
                if (stock != null) Text(stock, style: Theme.of(context).textTheme.bodySmall),
                Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  spacing: 12,
                  children: [
                    if (line.counted)
                      Expanded(
                        child: QuantityBox(
                          text: line.quantity,
                          changed: (text) => _entry.set(() => line.quantity = text),
                          focus: _quantity,
                          tried: tried,
                        ),
                      ),
                    Expanded(
                      child: FigureBox(
                        text: line.price,
                        changed: (text) => _entry.set(() => line.price = text),
                        label: _entry.opening ? tr('Unit Cost') : tr('Unit Price'),
                        focus: _price,
                        problem: wrongPrice == null ? null : priceProblem(line.price, tried: tried),
                      ),
                    ),
                  ],
                ),
                if (shipping != null) _shipping(shipping),
              ],
            ),
          ),
          if (!line.counted && line.item.isNotEmpty) _serials(context, line, tried: tried),
          if (line.pieces > 0)
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 4, 16, 16),
              child: Align(
                alignment: AlignmentDirectional.centerEnd,
                child: Amount(pieces: line.pieces, cents: line.cents),
              ),
            ),
        ],
      ),
    );
  }

  Widget _shipping(Shipping shipping) => FigureBox(
    text: _line.rate,
    changed: (text) => _entry.set(() => _line.rate = text),
    label: tr('Shipping per piece'),
    focus: _rate,
    fixed: shipping.saved?.lockedFor(shipping.ways) ?? false,
    problem: rateOf(_line.rate).wrong ? tr('Not a number') : null,
  );

  Widget _serials(BuildContext context, IntakeLine line, {required bool tried}) {
    void open() => openPage(context, IntakeSerialsPage(desk: widget.desk, entry: _entry, line: line));
    final colours = Theme.of(context).colorScheme;
    final serials = [...line.placed], waiting = line.asking ? 0 : line.waiting.length, out = line.leftOut.length;
    if (serials.isEmpty && line.waiting.isEmpty && out == 0) {
      return Padding(
        padding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          spacing: 8,
          children: [
            FilledButton.tonalIcon(
              style: softStyle(context),
              onPressed: open,
              icon: const Icon(Icons.qr_code_scanner),
              label: Text(tr('Add serials')),
            ),
            if (tried)
              Text(tr('Add the serials of %(item)s.', {'item': line.item}), style: TextStyle(color: colours.error)),
          ],
        ),
      );
    }
    final trouble = [
      if (out > 0) tr('%(n)s left out.', {'n': out}),
      if (waiting > 0) tr('%(n)s could not be checked yet.', {'n': waiting}),
    ];
    return ListTile(
      leading: const Stamp(Icons.qr_code_2),
      title: Text(counted(serials.length, const Phrase('1 serial'), const Phrase('%(n)s serials'))),
      subtitle: Text(
        trouble.isNotEmpty
            ? trouble.join(' ')
            : [
                serials.take(_few).map(ltr).join(', '),
                if (serials.length > _few) tr('and %(n)s more', {'n': serials.length - _few}),
              ].join(' '),
        style: trouble.isEmpty ? null : TextStyle(color: colours.ink(Tone.warn)),
      ),
      trailing: const Icon(Icons.chevron_right),
      onTap: open,
    );
  }
}

/// The serials of one item that comes in, each with a comment of its own.
class IntakeSerialsPage extends StatefulWidget {
  const IntakeSerialsPage({super.key, required this.desk, required this.entry, required this.line});

  final Desk desk;
  final IntakeEntry entry;
  final IntakeLine line;

  @override
  State<IntakeSerialsPage> createState() => _IntakeSerialsPageState();
}

class _IntakeSerialsPageState extends State<IntakeSerialsPage> {
  final _focus = FocusNode();
  final _box = GlobalKey<SerialBoxState>();

  @override
  void dispose() {
    _focus.dispose();
    super.dispose();
  }

  Future<void> _comment(Bought one) async {
    final text = await showDialog<String>(
      context: context,
      barrierDismissible: false,
      builder: (_) => _CommentDialog(one),
    );
    if (text != null) widget.entry.set(() => one.comment = commentOf(text));
  }

  @override
  Widget build(BuildContext context) {
    final line = widget.line;
    return PopScope(
      // Typed and not added: it belongs to the line all the same.
      onPopInvokedWithResult: (gone, _) {
        if (gone) _box.currentState?.finish();
      },
      child: Scaffold(
        appBar: AppBar(title: Text(line.item)),
        body: ListenableBuilder(
          listenable: widget.entry,
          builder: (context, _) {
            // The last one on top: that is the one just scanned.
            final all = [...line.bought.reversed];
            return LongPage(
              head: [
                SerialBox(key: _box, phone: widget.desk.phone, focus: _focus, add: line.add),
                ...asides(line),
                if (all.isNotEmpty)
                  Text(
                    counted(all.length, const Phrase('1 serial'), const Phrase('%(n)s serials')),
                    style: Theme.of(context).textTheme.titleMedium,
                  ),
              ],
              count: all.length,
              line: (n) => _line(all[n]),
            );
          },
        ),
        bottomNavigationBar: SafeArea(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: FilledButton.icon(
              onPressed: () => Navigator.of(context).pop(),
              icon: const Icon(Icons.check),
              label: Text(tr('Done')),
            ),
          ),
        ),
      ),
    );
  }

  Widget _line(Bought one) {
    final said = [if (one.before) tr('Prev. System'), if (one.comment.isNotEmpty) written(one.comment)];
    return ListTile(
      title: Text(ltr(one.serial)),
      subtitle: said.isEmpty ? null : Text(said.join(' · ')),
      onTap: () => _comment(one),
      trailing: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          IconButton(
            onPressed: () => _comment(one),
            tooltip: tr('Serial comment'),
            icon: Icon(one.comment.isEmpty ? Icons.add_comment_outlined : Icons.comment_outlined),
          ),
          RemoveButton(one.serial, () => widget.line.remove(one.serial)),
        ],
      ),
    );
  }
}

class _CommentDialog extends StatefulWidget {
  const _CommentDialog(this.one);

  final Bought one;

  @override
  State<_CommentDialog> createState() => _CommentDialogState();
}

class _CommentDialogState extends State<_CommentDialog> {
  late final _text = TextEditingController(text: widget.one.comment);

  @override
  void dispose() {
    _text.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    scrollable: true, // the keyboard leaves little room
    title: Text(ltr(widget.one.serial)),
    content: TextField(
      controller: _text,
      autofocus: true,
      minLines: 1,
      maxLines: 4,
      maxLength: longestComment,
      textCapitalization: TextCapitalization.sentences,
      decoration: InputDecoration(labelText: tr('Serial comment')),
    ),
    actions: [
      Answers(
        yes: FilledButton.icon(
          onPressed: () => Navigator.of(context).pop(_text.text),
          icon: const Icon(Icons.check),
          label: Text(tr('Done')),
        ),
        no: TextButton.icon(
          onPressed: () => Navigator.of(context).pop(),
          icon: const Icon(Icons.close),
          label: Text(tr('Cancel')),
        ),
      ),
    ],
  );
}

/// Who pays the shipping, and what a save will do with it.
class ShippingCard extends StatefulWidget {
  const ShippingCard({
    super.key,
    required this.shipping,
    required this.parties,
    required this.cashDeal,
    required this.tried,
    required this.choose,
  });

  final Shipping shipping;
  final List<Entry<String>>? parties;
  final bool cashDeal;
  final bool tried;
  final ValueChanged<Payer> choose;

  @override
  State<ShippingCard> createState() => _ShippingCardState();
}

class _ShippingCardState extends State<ShippingCard> {
  final _party = FocusNode();

  @override
  void dispose() {
    _party.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final shipping = widget.shipping, ways = shipping.ways, payer = shipping.payer;
    final locked = shipping.saved?.lockedFor(ways) ?? false;
    final bank = ways.banks.where((one) => itemKey(one) == itemKey(payer.party)).firstOrNull;
    final now = payer.kind != Paying.party ? payer.kind : bank ?? Paying.party;
    final problem = widget.tried ? shipping.problem : null;
    return Section(
      title: tr('Shipping'),
      icon: Icons.local_shipping_outlined,
      children: [
        if (!locked)
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 16, 16, 8),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              spacing: 12,
              children: [
                DropdownButtonFormField<Object>(
                  // Another one when a cash purchase leaves no vendor to owe.
                  key: ValueKey(now),
                  initialValue: now,
                  isExpanded: true,
                  decoration: InputDecoration(
                    labelText: tr('Paid from'),
                    prefixIcon: const Icon(Icons.account_balance_wallet_outlined),
                  ),
                  items: [
                    if (ways.cash) DropdownMenuItem(value: Paying.cash, child: Text(tr('Cash'))),
                    for (final one in ways.banks) DropdownMenuItem(value: one, child: Text(one)),
                    if (!widget.cashDeal)
                      DropdownMenuItem(value: Paying.vendor, child: Text(tr('The vendor on this bill'))),
                    DropdownMenuItem(value: Paying.party, child: Text(tr('Another party…'))),
                  ],
                  onChanged: (one) => widget.choose(switch (one) {
                    final Paying kind => Payer(kind),
                    final bank => Payer(Paying.party, '$bank'),
                  }),
                ),
                if (now == Paying.party)
                  PickBox<String>(
                    label: tr('Party'),
                    entries: widget.parties,
                    picked: payer.party,
                    pick: (name) => widget.choose(Payer(Paying.party, name)),
                    focus: _party,
                    missing: problem != null && payer.party.isEmpty ? tr('Pick one from the list') : null,
                  ),
              ],
            ),
          ),
        Line(tr('Total'), figure: ltr(exact(shipping.total)), strong: true),
        if (problem ?? shipping.said case final said when said.isNotEmpty)
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 0, 16, 12),
            child: Align(
              alignment: AlignmentDirectional.centerStart,
              child: Text(
                said,
                style: TextStyle(color: problem == null ? null : Theme.of(context).colorScheme.ink(Tone.bad)),
              ),
            ),
          ),
      ],
    );
  }
}

/// Where the pieces of a bill are put.
class SiteBox extends StatelessWidget {
  const SiteBox({super.key, required this.sites, required this.where, required this.chosen, required this.choose});

  final Sites sites;

  /// Where those of a saved one are: `location_id`, `location`, `locked_by`.
  final Map<String, dynamic>? where;
  final int? chosen;
  final ValueChanged<int> choose;

  @override
  Widget build(BuildContext context) {
    final now = where?['location_id'], held = where?['locked_by'];
    if (held != null) {
      return InputDecorator(
        decoration: InputDecoration(
          labelText: tr('Location'),
          prefixIcon: const Icon(Icons.warehouse_outlined),
          helperText: tr(
            'Serial %(serial)s of this bill has been shipped, so its location can no longer be changed here. '
            'Move the stock with a transfer.',
            {'serial': '$held'},
          ),
          helperMaxLines: 4,
        ),
        child: Text('${where?['location'] ?? ''}'),
      );
    }
    return DropdownButtonFormField<int>(
      initialValue: chosen,
      isExpanded: true,
      decoration: InputDecoration(labelText: tr('Location'), prefixIcon: const Icon(Icons.warehouse_outlined)),
      items: [
        for (final site in sites.all) DropdownMenuItem(value: site.id, child: Text(site.name)),
        // One that is closed since stays what it is until another is chosen.
        if (now is int && sites.all.every((site) => site.id != now))
          DropdownMenuItem(value: now, child: Text(tr('%(name)s (inactive)', {'name': '${where?['location'] ?? ''}'}))),
      ],
      onChanged: (site) => site == null ? null : choose(site),
    );
  }
}
