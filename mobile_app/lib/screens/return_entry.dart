import 'package:material_ui/material_ui.dart';

import '../amounts.dart';
import '../api.dart' show Json, NoAnswer;
import '../carried.dart';
import '../deals.dart';
import '../desk.dart';
import '../language.dart';
import '../returns.dart';
import '../sale.dart' show Hint, rightQuantity;
import '../session.dart' show Stock;
import '../unsaved.dart';
import 'entering.dart';
import 'entry_parts.dart';
import 'parts.dart';
import 'return.dart';

/// A return from a customer or to a vendor, being entered or changed.
class ReturnEntryPage extends StatefulWidget {
  const ReturnEntryPage({super.key, required this.desk, required this.entry, this.again = false});

  final Desk desk;
  final ReturnEntry entry;

  /// It was begun before, and left.
  final bool again;

  @override
  State<ReturnEntryPage> createState() => _ReturnEntryPageState();
}

class _ReturnEntryPageState extends State<ReturnEntryPage> with Entering<ReturnEntryPage, ReturnEntry> {
  late final _note = TextEditingController(text: entry.note);
  final _party = FocusNode();
  final _serials = FocusNode();
  final _partyAt = GlobalKey();
  final _asideAt = GlobalKey();
  final _box = GlobalKey<SerialBoxState>();

  Doc get _doc => entry.doc;
  bool get _sale => fromCustomer(_doc);

  @override
  Desk get desk => widget.desk;
  @override
  late final Carried lists = desk.carried(widget.entry.doc.key);
  @override
  Listenable get heard => entry.returnable;

  @override
  void initState() {
    super.initState();
    begin(widget.entry, again: widget.again);
    _prepare();
  }

  void _prepare() {
    lists.ask();
    if (entry.key != null) return;
    if (entry.waiting.isNotEmpty) entry.check();
    entry.askChoices(again: true);
  }

  @override
  void dispose() {
    _note.dispose();
    _party.dispose();
    _serials.dispose();
    super.dispose();
  }

  @override
  ReturnEntry fresh() => newEntry(desk, _doc) as ReturnEntry;

  @override
  void emptied() {
    _note.clear();
    _prepare();
  }

  @override
  Widget reopened() => ReturnPage(desk: desk, doc: _doc, number: entry.number!);

  @override
  List<Need> get needs => entry.needs;
  @override
  Future<bool> finish() async => await _box.currentState?.finish() ?? true;
  @override
  Future<void> check() async => entry.waiting.isEmpty ? null : await entry.check();
  @override
  Set<Object> get leftOut => entry.leftOut.toSet();

  @override
  Future<String?> agreed() async {
    entry.refund = null;
    try {
      if (entry.asksRefund) {
        final (:refund, :refused) = await entry.askRefund();
        if (refused != null || refund == null || !mounted) return refused;
        entry.refund = await asking(
          () => showDialog<Json>(context: context, barrierDismissible: false, builder: (_) => _RefundDialog(refund)),
        );
        return entry.refund == null ? '' : null;
      }
      if (entry.asksReleases && lists.releases) {
        final (:releases, :refused) = await entry.askReleases();
        if (refused != null || releases.isEmpty || !mounted) return refused;
        final yes = await asking(
          () => sure(
            context,
            tr('This return releases existing allocations'),
            [for (final one in releases) _release(one)].join('\n'),
            tr('Continue with return'),
            grave: false,
          ),
        );
        return yes ? null : '';
      }
    } on NoAnswer {
      return NoAnswer.message;
    }
    return null;
  }

  /// "Receipt #12 · 500 · Document #41".
  String _release(Json one) => [
    switch (one['voucher_kind']) {
      'receipt' => tr('Receipt #%(number)s', {'number': '${one['voucher']}'}),
      'payment' => tr('Payment #%(number)s', {'number': '${one['voucher']}'}),
      final kind => '$kind #${one['voucher']}',
    },
    ltr(exact(amount(one['amount']))),
    tr('Document #%(number)s', {'number': '${one['document']}'}),
  ].join(' · ');

  @override
  void show(Object? spot) {
    final (at, focus) = switch (spot ?? Spot.serials) {
      Spot.party => (_partyAt.currentContext, _party),
      Spot.serials => (_asideAt.currentContext ?? _box.currentContext, null),
      final line => switch (GlobalObjectKey<_BackCardState>(line).currentState) {
        final card? => (card.context, card.wanted),
        null => (null, null),
      },
    };
    goTo(at, focus);
  }

  @override
  Future<void> told(Outcome outcome) async {
    switch (outcome) {
      case Saved(:final number, :final opened?):
        replace(
          ReturnPage(desk: desk, doc: _doc, number: number, opened: opened, said: tr('Return saved successfully!')),
        );
      case Saved():
        leave();
      case Question(:final message):
        setState(() => refused = message);
      case NotSaved() || NoWord():
        break; // told on the page
    }
  }

  @override
  String get label => entry.refunded
      ? tr('Save Note')
      : entry.number == null
      ? tr('Save Return')
      : tr('Update Return');
  @override
  String get about => piecesText(entry.pieces);
  @override
  int get total => entry.total;

  @override
  List<Widget> form(BuildContext context) => [
    if (lists.failed && !lists.known) Retry(lists.ask, text: tr('The lists of this page could not be loaded.')),
    if (entry.refunded)
      Notice(tr('Part of this return was paid back through a bank. Only its note can change.'), tone: Tone.plain)
    else ...[
      ..._head(),
      if (entry.stock != Stock.quantity) ...[
        SerialBox(key: _box, phone: desk.phone, focus: _serials, add: entry.add),
        ..._asides(),
        for (final MapEntry(key: item, value: serials) in entry.byItem.entries) _byItem(item, serials),
      ],
      if (entry.stock != Stock.serial) ..._byQuantity(),
    ],
    NoteBox(text: _note, changed: entry.setNote, label: '${tr('Description')} ${tr('(optional)')}'),
  ];

  /// Credit or cash, with whom, and the day.
  List<Widget> _head() => [
    if (_doc == Doc.draftReturn && entry.party.isEmpty)
      Notice(tr('Scan what comes back: the first piece says whose return it is.'), tone: Tone.plain)
    else if (entry.number != null || _doc == Doc.draftReturn)
      InputDecorator(
        decoration: InputDecoration(
          labelText: _sale ? tr('Customer / Party') : tr('Vendor / Party'),
          prefixIcon: const Icon(Icons.person_outline),
          helperText: entry.number == null
              ? tr('From the first piece. Another customer needs a return of their own.')
              : _sale
              ? tr('The customer of a saved return cannot be changed.')
              : tr('The vendor of a saved return cannot be changed.'),
          helperMaxLines: 2,
        ),
        child: Text(
          entry.cash ? _cash : entry.party,
          style: Theme.of(context).textTheme.bodyLarge?.copyWith(fontWeight: FontWeight.w600),
        ),
      )
    else ...[
      SegmentedButton<bool>(
        segments: [
          ButtonSegment(value: false, icon: const Icon(Icons.schedule), label: Text(tr('On credit'))),
          ButtonSegment(value: true, icon: const Icon(Icons.payments_outlined), label: Text(tr('For cash'))),
        ],
        selected: {entry.cash},
        onSelectionChanged: (chosen) => entry.setCash(chosen.single),
      ),
      if (!entry.cash)
        PickBox<String>(
          key: _partyAt,
          label: _sale ? tr('Customer / Party') : tr('Vendor / Party'),
          entries: lists.parties,
          picked: entry.party,
          pick: entry.setParty,
          focus: _party,
          waiting: !lists.known && lists.asking,
          again: lists.failed && !lists.known ? lists.ask : null,
          missing: tried && entry.party.isEmpty ? tr('Pick one from the list') : null,
        ),
    ],
    DayBox(label: tr('Return Date'), day: entry.day, today: desk.stage.today, pick: entry.setDay),
  ];

  String get _cash => cashTitle(_doc);

  List<Widget> _asides() => switch (asides(entry)) {
    [] => const [],
    final some => [Column(key: _asideAt, crossAxisAlignment: CrossAxisAlignment.stretch, spacing: 16, children: some)],
  };

  /// The serials of one item, with what each comes back at.
  Widget _byItem(String item, List<String> serials) => Section(
    title: item,
    icon: Icons.inventory_2_outlined,
    children: [
      for (final serial in serials)
        ListTile(
          dense: true,
          title: Text(ltr(serial)),
          subtitle: Text(ltr(exact(entry.back[serial]!.cents))),
          trailing: RemoveButton(serial, () {
            final one = entry.back[serial]!;
            entry.remove(serial);
            removed(ltr(serial), () {
              if (!entry.has(serial)) entry.set(() => entry.back[serial] = one);
            });
          }),
        ),
      if (serials.length > 1) Line(piecesText(serials.length), figure: ltr(exact(_worth(serials))), strong: true),
    ],
  );

  int _worth(List<String> serials) => serials.fold(0, (sum, serial) => sum + entry.back[serial]!.cents);

  List<Widget> _byQuantity() {
    final hints = entry.hints, mixed = entry.stock == Stock.mixed;
    if (entry.partyName.isEmpty) {
      return [
        if (!mixed || entry.lines.isNotEmpty)
          Notice(
            _sale
                ? tr('Choose the customer first: then you see what can come back.')
                : tr('Choose the vendor first: then you see what can go back.'),
            tone: Tone.plain,
          ),
      ];
    }
    if (entry.choicesFailed) return [Retry(() => entry.askChoices(again: true))];
    if (entry.choices == null) return const [Waiting()];
    final none = entry.choices!.isEmpty && entry.lines.every((line) => line.document == null);
    if (none) {
      return [
        if (!mixed || entry.back.isEmpty)
          Notice(switch ((_sale, mixed)) {
            (true, false) => tr('Nothing left to return for this customer.'),
            (true, true) => tr('No item kept by quantity is left to return for this customer.'),
            (false, false) => tr('Nothing in stock to return to this vendor.'),
            (false, true) => tr('No item kept by quantity is in stock to return to this vendor.'),
          }, tone: Tone.plain),
      ];
    }
    return [
      for (final (at, line) in entry.lines.indexed)
        _BackCard(
          key: GlobalObjectKey<_BackCardState>(line),
          entry: entry,
          line: line,
          hint: hints[at],
          tried: tried,
          remove: () => removed(
            line.document == null ? tr('The line') : choiceText(_doc, line.document!, line.item),
            entry.removeLine(line),
          ),
        ),
      OutlinedButton.icon(
        onPressed: () {
          final line = entry.addLine();
          WidgetsBinding.instance.addPostFrameCallback((_) {
            if (mounted) show(line);
          });
        },
        icon: const Icon(Icons.add),
        label: Text(mixed ? tr('Add an item by quantity') : tr('Add another item')),
      ),
    ];
  }
}

/// Some pieces of one invoice that come back.
class _BackCard extends StatefulWidget {
  const _BackCard({
    super.key,
    required this.entry,
    required this.line,
    required this.hint,
    required this.tried,
    required this.remove,
  });

  final ReturnEntry entry;
  final BackLine line;
  final Hint? hint;
  final bool tried;
  final VoidCallback remove;

  @override
  State<_BackCard> createState() => _BackCardState();
}

class _BackCardState extends State<_BackCard> {
  final _pick = FocusNode();
  final _quantity = FocusNode();

  @override
  void dispose() {
    _pick.dispose();
    _quantity.dispose();
    super.dispose();
  }

  /// The first box that still needs something.
  FocusNode? get wanted => widget.line.document == null
      ? _pick
      : !rightQuantity(widget.line.pieces)
      ? _quantity
      : null;

  void _choose(String name) {
    final one = widget.entry.entries.where((one) => one.name == name).firstOrNull;
    widget.entry.choose(widget.line, one?.record);
    if (one == null) return;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) wanted?.requestFocus();
    });
  }

  @override
  Widget build(BuildContext context) {
    final entry = widget.entry, line = widget.line, hint = widget.hint, tried = widget.tried && !line.untouched;
    final picked = line.document == null ? '' : choiceText(entry.doc, line.document!, line.item);
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          spacing: 12,
          children: [
            PickBox<Returnable>(
              label: fromCustomer(entry.doc) ? tr('Invoice and item') : tr('Bill and item'),
              icon: Icons.receipt_long_outlined,
              entries: entry.entries,
              picked: picked,
              pick: _choose,
              focus: _pick,
              about: (one) => [
                if (one.day.isNotEmpty) fullDay(one.day),
                if (one.cents case final cents?) ltr(exact(cents)),
                tr('%(count)s can be returned', {'count': grouped(one.left)}),
              ].join(' · '),
              missing: tried && line.document == null ? tr('Pick one from the list') : null,
              end: RemoveButton(picked.isEmpty ? tr('The line') : picked, widget.remove),
            ),
            if (hint != null)
              Text(
                returnHintText(hint),
                style: Theme.of(context).textTheme.bodySmall?.copyWith(
                  color: Theme.of(context).colorScheme.ink(hint.short ? Tone.bad : Tone.good),
                  fontWeight: hint.short ? FontWeight.w600 : null,
                ),
              ),
            if (line.document != null)
              Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                spacing: 12,
                children: [
                  Expanded(
                    child: QuantityBox(
                      text: line.quantity,
                      changed: (text) => entry.setQuantity(line, text),
                      focus: _quantity,
                      tried: tried,
                    ),
                  ),
                  Expanded(
                    child: Amount(pieces: line.pieces, cents: line.amount),
                  ),
                ],
              ),
          ],
        ),
      ),
    );
  }
}

/// How a cash customer is paid back. What went through a bank has to be sent
/// before the return is saved.
class _RefundDialog extends StatefulWidget {
  const _RefundDialog(this.refund);

  final Refund refund;

  @override
  State<_RefundDialog> createState() => _RefundDialogState();
}

class _RefundDialogState extends State<_RefundDialog> {
  static const _longestReference = 120;

  final _reference = TextEditingController();
  bool _sent = false;

  @override
  void dispose() {
    _reference.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final refund = widget.refund, bank = refund.bank > 0;
    return AlertDialog(
      title: Text(tr('Refund breakdown')),
      titlePadding: const EdgeInsets.fromLTRB(16, 24, 16, 0),
      contentPadding: const EdgeInsets.symmetric(vertical: 16),
      content: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 16),
              child: Text(
                [
                  tr('Invoice #%(invoice)s · Refund total %(total)s', {
                    'invoice': refund.sale,
                    'total': exact(refund.total),
                  }),
                  if (bank) ...refund.banks,
                ].join(' · '),
              ),
            ),
            Line(tr('Cash refunded'), figure: ltr(exact(refund.cash))),
            Line(tr('Bank amount refunded'), figure: ltr(exact(refund.bank))),
            if (bank) ...[
              Padding(
                padding: const EdgeInsets.fromLTRB(16, 8, 16, 8),
                child: NoteBox(
                  text: _reference,
                  changed: (_) {},
                  label: tr('Bank reference (optional)'),
                  icon: Icons.tag,
                  most: _longestReference,
                ),
              ),
              CheckboxListTile(
                title: Text(tr('Bank refund sent')),
                subtitle: Text(tr('Confirm the bank refund has been sent before saving.')),
                value: _sent,
                onChanged: (on) => setState(() => _sent = on!),
              ),
            ],
          ],
        ),
      ),
      actions: [
        Answers(
          yes: FilledButton.icon(
            style: savesStyle,
            onPressed: bank && !_sent
                ? null
                : () => Navigator.of(context).pop(refund.sent(bankSent: _sent, reference: _reference.text)),
            icon: const Icon(Icons.check),
            label: Text(tr('Save Return')),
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
}
