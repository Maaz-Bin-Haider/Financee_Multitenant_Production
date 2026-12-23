import 'package:material_ui/material_ui.dart';

import '../amounts.dart' show counted, exact;
import '../api.dart' show NoAnswer;
import '../carried.dart';
import '../deals.dart';
import '../desk.dart';
import '../language.dart';
import '../sale.dart';
import '../serials.dart' show pasted;
import '../session.dart' show Stock;
import '../typed.dart';
import '../unsaved.dart';
import 'entering.dart';
import 'entry_parts.dart';
import 'parts.dart';
import 'places.dart' show openPage;
import 'sale.dart';

SaleEntry newSale(Desk desk) => SaleEntry(desk.session, desk.stage.stock, day: desk.stage.today);

void changeSale(BuildContext context, Desk desk, Opened opened) =>
    startChange(context, desk, SaleEntry.edit(desk.session, desk.stage.stock, opened));

/// A sale being entered or changed, for each way a company keeps its stock.
class SaleEntryPage extends StatefulWidget {
  const SaleEntryPage({super.key, required this.desk, required this.entry, this.again = false});

  final Desk desk;
  final SaleEntry entry;

  /// It was begun before, and left.
  final bool again;

  @override
  State<SaleEntryPage> createState() => _SaleEntryPageState();
}

class _SaleEntryPageState extends State<SaleEntryPage> with Entering<SaleEntryPage, SaleEntry> {
  late final _note = TextEditingController(text: entry.note);
  late final _pdfNote = TextEditingController(text: entry.pdfNote);
  late final _reference = TextEditingController(text: entry.checkout.reference);
  final _party = FocusNode();
  final _serials = FocusNode();
  final _partyAt = GlobalKey();
  final _itemsAt = GlobalKey();
  final _asideAt = GlobalKey();
  final _paymentAt = GlobalKey();
  final _box = GlobalKey<SerialBoxState>();

  Set<Object> _held = const {}; // what was left out when the save was held back

  @override
  Desk get desk => widget.desk;
  late final Carried _lists = desk.carried(Doc.sale.key);

  @override
  void initState() {
    super.initState();
    begin(widget.entry, again: widget.again);
    _prepare();
  }

  void _prepare() {
    entry.carried = _lists;
    _lists.ask();
    if (entry.waiting.isNotEmpty && entry.key == null) entry.check();
  }

  @override
  void dispose() {
    for (final one in [_note, _pdfNote, _reference, _party, _serials]) {
      one.dispose();
    }
    super.dispose();
  }

  @override
  SaleEntry fresh() => newSale(desk);

  @override
  void emptied() {
    for (final text in [_note, _pdfNote, _reference]) {
      text.clear();
    }
    _held = const {};
    _prepare();
  }

  @override
  Widget reopened() => SalePage(desk: desk, number: entry.number!);

  @override
  List<Need> get needs => entry.needs;

  @override
  Future<void> save({bool force = false}) async {
    if (preparing) return;
    FocusScope.of(context).unfocus();
    ScaffoldMessenger.of(context).hideCurrentSnackBar();
    setState(() {
      refused = null;
      preparing = true;
    });
    // Typed and not added: it belongs to the entry, or its user hears why not.
    final all = await _box.currentState?.finish() ?? true;
    if (entry.waiting.isNotEmpty) await entry.check();
    // The texts a new sale has ticked come with the lists of the page.
    if (!_lists.known) await _lists.ask();
    if (!mounted) return;
    final needs = entry.needs, out = entry.leftOut.toSet();
    // Its user counts on what was entered: a save without it is held back once.
    final hold = needs.isEmpty && out.isNotEmpty && (!all || out.difference(_held).isNotEmpty);
    setState(() {
      preparing = false;
      tried = needs.isNotEmpty;
      if (hold) {
        _held = out;
        refused = tr('Not saved yet: some serials were left out. Save again to go on without them.');
      } else if (!_lists.known && needs.isEmpty) {
        refused = NoAnswer.message;
      }
    });
    if (needs.isEmpty && !hold) {
      if (_lists.known) await saver.save(force: force);
      return;
    }
    await WidgetsBinding.instance.endOfFrame; // a line just added is on the page only then
    if (mounted) _goTo(needs.isEmpty ? Spot.serials : needs.first.spot);
  }

  void _goTo(Object spot) {
    final line = GlobalObjectKey<LineCardState>(spot);
    final (at, focus) = switch (spot) {
      Spot.party => (_partyAt.currentContext, _party),
      Spot.items => (_itemsAt.currentContext, null),
      Spot.payment => (_paymentAt.currentContext, null),
      Spot.serials => (_asideAt.currentContext ?? _box.currentContext, null),
      _ => (line.currentContext, line.currentState?.wanted),
    };
    goTo(at, focus);
  }

  @override
  Future<void> told(Outcome outcome) async {
    switch (outcome) {
      case Saved(:final number, :final opened?):
        replace(SalePage(desk: desk, number: number, opened: opened, said: tr('Sale saved successfully.')));
      case Saved():
        leave();
      case Question(:final message):
        final yes = await sure(context, tr('Confirm Sale'), message, tr('Yes, proceed'), grave: false);
        if (yes && mounted) await saver.save(force: true);
      case NotSaved() || NoWord():
        break; // told on the page
    }
  }

  void _remove(SaleLine line) => removed(
    line.item.isEmpty ? tr('The line') : [line.item, if (line.pieces > 0) piecesText(line.pieces)].join(' · '),
    entry.removeLine(line),
  );

  @override
  List<Listenable> get also => [_lists];
  @override
  String get label => entry.paidByBank
      ? tr('Save Note')
      : entry.number == null
      ? tr('Save Sale')
      : tr('Update Sale');
  @override
  String get about => piecesText(entry.pieces);
  @override
  int get total => entry.total;

  @override
  List<Widget> form(BuildContext context) {
    final byQuantity = entry.stock == Stock.quantity;
    return [
      if (_lists.failed && !_lists.known) Retry(_lists.ask, text: tr('The lists of this page could not be loaded.')),
      if (entry.paidByBank)
        Notice(tr('Part of this sale was paid to a bank. Only what is written on it can change.'), tone: Tone.plain)
      else ...[
        ..._head(),
        if (!byQuantity) ...[SerialBox(key: _box, phone: desk.phone, focus: _serials, add: entry.add), ..._asides()],
        ..._lines(),
        if (entry.stock != Stock.serial)
          OutlinedButton.icon(
            key: _itemsAt,
            onPressed: _addCounted,
            icon: const Icon(Icons.add),
            label: Text(byQuantity ? tr('Add another item') : tr('Add an item by quantity')),
          ),
        if (entry.cash && entry.number == null)
          _lists.banks.isEmpty
              ? Text(tr('● Paid (Cash)'), textAlign: TextAlign.center)
              : PaymentCard(key: _paymentAt, entry: entry, banks: _lists.banks, reference: _reference, tried: tried),
      ],
      NoteBox(text: _note, changed: entry.setNote, label: '${tr('Description')} ${tr('(optional)')}'),
      if (_lists.texts != null) ..._printed(_lists),
    ];
  }

  void _addCounted() {
    // One at a time: the last one may not be filled in yet.
    final line = entry.counted.where((line) => line.item.isEmpty).firstOrNull ?? entry.addCounted();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) _goTo(line);
    });
  }

  /// Credit or cash, with whom, and the day.
  List<Widget> _head() => [
    SegmentedButton<bool>(
      segments: [
        ButtonSegment(value: false, icon: const Icon(Icons.schedule), label: Text(tr('Credit Sale'))),
        ButtonSegment(value: true, icon: const Icon(Icons.payments_outlined), label: Text(tr('Cash Sale'))),
      ],
      selected: {entry.cash},
      onSelectionChanged: (chosen) => entry.setCash(chosen.single),
    ),
    if (!entry.cash)
      PickBox<String>(
        key: _partyAt,
        label: tr('Customer / Party'),
        entries: _lists.parties,
        picked: entry.party,
        pick: entry.setParty,
        focus: _party,
        waiting: !_lists.known && _lists.asking,
        again: _lists.failed && !_lists.known ? _lists.ask : null,
        missing: tried && entry.party.isEmpty ? tr('Pick one from the list') : null,
      ),
    DayBox(label: tr('Sale Date'), day: entry.day, today: desk.stage.today, pick: entry.setDay),
  ];

  List<Widget> _asides() => switch (asides(entry)) {
    [] => const [],
    final some => [Column(key: _asideAt, crossAxisAlignment: CrossAxisAlignment.stretch, spacing: 16, children: some)],
  };

  List<Widget> _lines() {
    final counted = [...entry.counted];
    final hints = stockHints(
      [for (final line in counted) (name: line.item, pieces: line.pieces)],
      _lists.stock,
      entry.held,
    );
    return [
      for (final line in entry.lines)
        LineCard(
          key: GlobalObjectKey<LineCardState>(line),
          desk: desk,
          entry: entry,
          line: line,
          lists: _lists,
          hint: line is CountedLine ? hints[counted.indexOf(line)] : null,
          tried: tried,
          remove: () => _remove(line),
        ),
    ];
  }

  List<Widget> _printed(Carried lists) {
    final texts = entry.textsIn(lists), ticked = entry.tickedIn(lists);
    return [
      NoteBox(
        text: _pdfNote,
        changed: entry.setPdfNote,
        label: '${tr('Notes on the PDF')} ${tr('(optional)')}',
        icon: Icons.picture_as_pdf_outlined,
        hint: tr("Printed on the customer's invoice…"),
        help: tr('The customer sees these on the PDF. The Description above is never printed.'),
        most: longestPdfNote,
      ),
      if (texts.isNotEmpty)
        Section(
          title: tr('Ready texts to print'),
          icon: Icons.playlist_add_check,
          children: [
            for (final text in texts)
              CheckboxListTile(
                title: Text(text.title),
                subtitle: Text(
                  written(text.body.replaceAll(RegExp(r'\s+'), ' ')),
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                ),
                value: ticked.contains(text.id),
                onChanged: (on) => entry.tick(text.id, on!, lists),
              ),
          ],
        ),
    ];
  }
}

/// One line of a sale: an item at one price.
class LineCard extends StatefulWidget {
  const LineCard({
    super.key,
    required this.desk,
    required this.entry,
    required this.line,
    required this.lists,
    required this.hint,
    required this.tried,
    required this.remove,
  });

  final Desk desk;
  final SaleEntry entry;
  final SaleLine line;
  final Carried lists;
  final Hint? hint;
  final bool tried;
  final VoidCallback remove;

  @override
  State<LineCard> createState() => LineCardState();
}

class LineCardState extends State<LineCard> {
  static const _few = 3;

  final _item = FocusNode();
  final _quantity = FocusNode();
  final _price = FocusNode();

  @override
  void dispose() {
    for (final one in [_item, _quantity, _price]) {
      one.dispose();
    }
    super.dispose();
  }

  /// The first box that still needs something.
  FocusNode get wanted => switch (widget.line) {
    CountedLine(item: '') => _item,
    final CountedLine line when line.pieces < 1 || line.pieces > mostPieces => _quantity,
    _ => _price,
  };

  void _pickItem(String name) {
    widget.entry.setItem(widget.line as CountedLine, name);
    if (name.isEmpty) return;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) wanted.requestFocus();
    });
  }

  @override
  Widget build(BuildContext context) {
    final line = widget.line;
    return Card(
      clipBehavior: Clip.antiAlias,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          ...switch (line) {
            final SerialLine line => [_serials(context, line)],
            final CountedLine line => _counted(context, line),
          },
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 4, 16, 16),
            child: switch (line) {
              SerialLine() => Row(
                spacing: 12,
                children: [
                  Expanded(flex: 3, child: _priceBox(line, tried: widget.tried)),
                  Expanded(
                    flex: 2,
                    child: Amount(pieces: line.pieces, cents: line.cents),
                  ),
                ],
              ),
              CountedLine() => Column(
                crossAxisAlignment: CrossAxisAlignment.end,
                spacing: 8,
                children: [
                  Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    spacing: 12,
                    children: [
                      Expanded(child: _quantityBox(line, tried: widget.tried && !line.untouched)),
                      Expanded(child: _priceBox(line, tried: widget.tried && !line.untouched)),
                    ],
                  ),
                  if (!line.untouched) Amount(pieces: line.pieces, cents: line.cents),
                ],
              ),
            },
          ),
        ],
      ),
    );
  }

  Widget _quantityBox(CountedLine line, {required bool tried}) => FigureBox(
    text: line.quantity,
    changed: (text) => widget.entry.setQuantity(line, text),
    label: tr('Quantity'),
    focus: _quantity,
    whole: true,
    problem: line.quantity.trim().isEmpty
        ? (tried ? tr('How many?') : null)
        : line.pieces < 1 || line.pieces > mostPieces
        ? tr('1 to 10,000')
        : null,
  );

  Widget _priceBox(SaleLine line, {required bool tried}) => FigureBox(
    text: line.price,
    changed: (text) => widget.entry.setPrice(line, text),
    label: tr('Unit Price'),
    focus: _price,
    problem: priceProblem(line.price, tried: tried),
  );

  Widget _serials(BuildContext context, SerialLine line) => ListTile(
    leading: const Icon(Icons.qr_code_2),
    title: Text(line.item, style: const TextStyle(fontWeight: FontWeight.w600)),
    subtitle: Text(
      [
        line.serials.take(_few).map(ltr).join(', '),
        if (line.serials.length > _few) tr('and %(n)s more', {'n': line.serials.length - _few}),
      ].join(' '),
    ),
    trailing: RemoveButton(line.item, widget.remove),
    onTap: () => openPage(context, _SerialsPage(entry: widget.entry, line: line)),
  );

  List<Widget> _counted(BuildContext context, CountedLine line) {
    final colours = Theme.of(context).colorScheme, lists = widget.lists, entry = widget.entry, hint = widget.hint;
    Hint of(Stocked one) {
      final mine = entry.held[itemKey(one.name)] ?? 0;
      return (key: mine > 0 ? 'more_in_stock' : 'in_stock', count: one.count, short: one.count == 0 && mine == 0);
    }

    final typed = line.shownNotes.where((note) => note.isNotEmpty).length;
    return [
      Padding(
        padding: const EdgeInsets.fromLTRB(16, 16, 16, 8),
        child: PickBox<Stocked>(
          label: tr('Item Name'),
          icon: Icons.inventory_2_outlined,
          entries: lists.items,
          picked: line.item,
          pick: _pickItem,
          focus: _item,
          about: (one) => hintText(of(one)),
          tone: (one) => of(one).short ? Tone.bad : null,
          last: (one) => of(one).short,
          waiting: !lists.known && lists.asking,
          again: lists.failed && !lists.known ? lists.ask : null,
          missing: widget.tried && line.item.isEmpty && !line.untouched ? tr('Pick one from the list') : null,
          end: RemoveButton(line.item, widget.remove),
        ),
      ),
      if (hint != null)
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
          child: Text(
            hintText(hint),
            style: Theme.of(context).textTheme.bodySmall?.copyWith(
              color: colours.ink(hint.short ? Tone.bad : Tone.good),
              fontWeight: hint.short ? FontWeight.w600 : null,
            ),
          ),
        ),
      // What is typed there is only a note: the server picks the pieces.
      if (entry.stock == Stock.quantity && line.item.isNotEmpty && line.pieces > 0 && line.pieces <= mostPieces)
        ListTile(
          dense: true,
          leading: const Icon(Icons.qr_code_2),
          title: Text(tr('Serial (optional)')),
          subtitle: typed == 0 ? null : Text(ltr('$typed / ${line.pieces}')),
          trailing: const Icon(Icons.chevron_right),
          onTap: () => openPage(context, _NotesPage(desk: widget.desk, entry: entry, line: line)),
        ),
    ];
  }
}

/// The serials of one line: to take one off, or to give some another price.
class _SerialsPage extends StatefulWidget {
  const _SerialsPage({required this.entry, required this.line});

  final SaleEntry entry;
  final SerialLine line;

  @override
  State<_SerialsPage> createState() => _SerialsPageState();
}

class _SerialsPageState extends State<_SerialsPage> {
  Set<String>? _chosen; // while choosing those for another price

  void _remove(String serial) {
    widget.entry.remove(serial);
    if (widget.line.serials.isEmpty) Navigator.of(context).pop();
  }

  void _split() {
    widget.entry.split(widget.line, _chosen!);
    Navigator.of(context).pop();
    ScaffoldMessenger.of(context)
        .showSnackBar(SnackBar(content: Text(tr('They have a line of their own now: enter its price.'))));
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: Text(widget.line.item)),
    body: ListenableBuilder(
      listenable: widget.entry,
      builder: (context, _) {
        final serials = widget.line.serials, chosen = _chosen;
        return LongPage(
          head: [
            if (chosen != null)
              Notice(tr('Choose the serials that sell at another price.'), tone: Tone.plain)
            else if (serials.length > 1)
              OutlinedButton.icon(
                onPressed: () => setState(() => _chosen = {}),
                icon: const Icon(Icons.call_split),
                label: Text(tr('Another price for some')),
              ),
          ],
          count: serials.length,
          line: (n) => chosen == null
              ? ListTile(title: Text(ltr(serials[n])), trailing: RemoveButton(serials[n], () => _remove(serials[n])))
              : CheckboxListTile(
                  title: Text(ltr(serials[n])),
                  value: chosen.contains(serials[n]),
                  onChanged: (on) => setState(() => on! ? chosen.add(serials[n]) : chosen.remove(serials[n])),
                ),
        );
      },
    ),
    bottomNavigationBar: _chosen == null
        ? null
        : SafeArea(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: FilledButton.icon(
                icon: const Icon(Icons.call_split),
                // All of them would leave nothing at the old price.
                onPressed: _chosen!.isEmpty || _chosen!.length == widget.line.serials.length ? null : _split,
                label: Text(tr('Move them to a line of their own')),
              ),
            ),
          ),
  );
}

/// The serials a company that sells by quantity may note, one for each piece.
class _NotesPage extends StatefulWidget {
  const _NotesPage({required this.desk, required this.entry, required this.line});

  final Desk desk;
  final SaleEntry entry;
  final CountedLine line;

  @override
  State<_NotesPage> createState() => _NotesPageState();
}

class _NotesPageState extends State<_NotesPage> {
  final _focus = FocusNode();

  @override
  void dispose() {
    _focus.dispose();
    super.dispose();
  }

  Future<Said> _add(String text) async {
    final (:add, :twice) = pasted(text, widget.entry.allNotes);
    final long = add.where((one) => one.length > longestNote).isNotEmpty;
    if (long) return (text: tr('A serial note can have at most 200 characters.'), tone: Tone.bad);
    if (add.isEmpty) return (text: tr('Already entered.'), tone: Tone.plain);
    final left = widget.entry.addNotes(widget.line, add);
    if (left > 0) {
      return (
        text: tr("Only the first %(count)s pasted serials fit this line's boxes; the rest were left out.", {
          'count': add.length - left,
        }),
        tone: Tone.warn,
      );
    }
    return (
      text: counted(add.length, const Phrase('1 serial added.'), const Phrase('%(n)s serials added.')),
      tone: Tone.good,
    );
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: Text(widget.line.item)),
    body: ListenableBuilder(
      listenable: widget.entry,
      builder: (context, _) {
        final notes = widget.line.shownNotes;
        return LongPage(
          head: [
            Text(tr('A serial number here is only a note on the invoice. You can leave it out.')),
            SerialBox(phone: widget.desk.phone, focus: _focus, add: _add),
            Text(ltr('${notes.where((one) => one.isNotEmpty).length} / ${widget.line.pieces}')),
          ],
          count: notes.length,
          line: (n) => ListTile(
            leading: Text(ltr('${n + 1}')),
            title: Text(notes[n].isEmpty ? '—' : ltr(notes[n])),
            trailing: notes[n].isEmpty ? null : RemoveButton(notes[n], () => widget.entry.removeNote(widget.line, n)),
          ),
        );
      },
    ),
  );
}

/// How a new cash sale is paid, in a company that takes money through a bank.
class PaymentCard extends StatelessWidget {
  const PaymentCard({
    super.key,
    required this.entry,
    required this.banks,
    required this.reference,
    required this.tried,
  });

  final SaleEntry entry;
  final List<Bank> banks;
  final TextEditingController reference;
  final bool tried;

  static const _longestReference = 120;

  void _set(void Function(Checkout pay) change) {
    change(entry.checkout);
    entry.changed();
  }

  @override
  Widget build(BuildContext context) {
    final pay = entry.checkout, part = pay.bankPart(entry.total);
    final known = banks.any((bank) => bank.key == pay.bank);
    return Section(
      title: tr('Payment method'),
      icon: Icons.account_balance_wallet_outlined,
      children: [
        Choices(
          Method.values,
          now: pay.method,
          label: (method) => method.label.now,
          choose: (method) => _set((pay) => pay.method = method),
        ),
        if (pay.method != Method.cash)
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 4, 16, 4),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              spacing: 16,
              children: [
                if (pay.method == Method.split)
                  FigureBox(
                    text: pay.cash,
                    changed: (text) => _set((pay) => pay.cash = text),
                    label: tr('Cash received'),
                    problem: priceProblem(pay.cash, tried: tried),
                  ),
                DropdownButtonFormField<String>(
                  initialValue: known ? pay.bank : null,
                  isExpanded: true,
                  decoration: InputDecoration(
                    labelText: tr('Bank account'),
                    prefixIcon: const Icon(Icons.account_balance_outlined),
                  ),
                  hint: Text(tr('Select a bank account')),
                  items: [for (final bank in banks) DropdownMenuItem(value: bank.key, child: Text(bank.name))],
                  onChanged: (bank) => _set(
                    (pay) => pay
                      ..bank = bank ?? ''
                      ..received = false,
                  ),
                ),
                NoteBox(
                  text: reference,
                  changed: (text) => _set((pay) => pay.reference = text),
                  label: tr('Bank reference (optional)'),
                  icon: Icons.tag,
                  most: _longestReference,
                ),
              ],
            ),
          ),
        if (pay.method != Method.cash) ...[
          Line(tr('Bank amount'), figure: ltr(exact(part)), strong: true),
          CheckboxListTile(
            title: Text(tr('Bank transfer received')),
            value: pay.received,
            onChanged: (on) => _set((pay) => pay.receive(on!, entry.total)),
          ),
        ],
      ],
    );
  }
}
