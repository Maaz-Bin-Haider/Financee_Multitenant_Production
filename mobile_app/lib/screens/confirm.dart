import 'package:material_ui/material_ui.dart';

import '../amounts.dart';
import '../api.dart' show NoAnswer;
import '../carried.dart';
import '../deals.dart';
import '../desk.dart';
import '../drafts.dart';
import '../language.dart';
import '../unsaved.dart';
import 'draft.dart';
import 'entering.dart';
import 'entry_parts.dart';
import 'parts.dart';
import 'ticking.dart';
import 'whereabouts.dart';

/// The way from a draft to its sale: the draft as it is now, or the invoice
/// that was begun for it before.
class ConfirmPage extends StatefulWidget {
  const ConfirmPage({super.key, required this.desk, required this.number, this.opened});

  final Desk desk;
  final int number;

  /// The draft, where it is on the page already that leads here.
  final Opened? opened;

  @override
  State<ConfirmPage> createState() => _ConfirmPageState();
}

class _ConfirmPageState extends State<ConfirmPage> {
  Desk get _desk => widget.desk;
  ConfirmEntry? _entry;
  bool _again = false;
  bool _failed = false;

  /// Why there is nothing to invoice.
  String? _why;

  @override
  void initState() {
    super.initState();
    final left = _desk.unfinished[Doc.confirm.key];
    if (left is ConfirmEntry && (left.number == widget.number || left.key != null)) {
      // The same one, or first what became of the other.
      _entry = left;
      _again = true;
    } else if (left != null) {
      WidgetsBinding.instance.addPostFrameCallback((_) => _instead(left));
    } else {
      _begin();
    }
  }

  /// An unfinished one of another draft gives way only when its user says so.
  Future<void> _instead(Unsaved left) async {
    final yes = await sure(
      context,
      [titleOf(left), left.about].join(' · '),
      tr('You began this and did not save it. It is lost when you start another.'),
      tr('Start another'),
    );
    if (!mounted) return;
    if (!yes) return Navigator.of(context).pop();
    _desk.unfinished.drop(left);
    _begin();
  }

  Future<void> _begin() async {
    setState(() => _failed = false);
    var opened = widget.opened;
    var why = '';
    if (opened == null) {
      const doc = Doc.confirm;
      try {
        final answer = await _desk.session.ask(doc.open, query: doc.asked('current', widget.number));
        if ((doc.read(answer.body), answer.version) case (final document?, final version?)) {
          opened = (document: document, version: version, ticket: answer.ticket);
        }
        why = answer.message;
        if (opened == null && why.isEmpty && answer.done) why = tr('It is no longer there.');
      } on NoAnswer {
        // Told below.
      }
      if (!mounted) return;
    }
    setState(() {
      if (opened == null) {
        why.isEmpty ? _failed = true : _why = why;
      } else if (!isOpen(opened.document)) {
        _why = tr('Only an open draft can be converted.');
      } else if (units(opened.document['reserved_units']) == 0) {
        _why = tr('Nothing is still reserved on this draft.');
      } else {
        _entry = ConfirmEntry(opened, day: _desk.stage.today);
      }
    });
  }

  @override
  Widget build(BuildContext context) => _entry != null
      ? ConfirmEntryPage(desk: _desk, entry: _entry!, again: _again)
      : Scaffold(
          appBar: AppBar(title: Text(numbered(Doc.confirm, widget.number))),
          body: PageBody(
            children: [
              if (_why case final why?)
                Notice(why, tone: Tone.plain)
              else if (_failed)
                Retry(_begin)
              else
                const Waiting(),
            ],
          ),
        );
}

/// What of a draft is invoiced now, and at what price.
class ConfirmEntryPage extends StatefulWidget {
  const ConfirmEntryPage({super.key, required this.desk, required this.entry, this.again = false});

  final Desk desk;
  final ConfirmEntry entry;

  /// It was begun before, and left.
  final bool again;

  @override
  State<ConfirmEntryPage> createState() => _ConfirmEntryPageState();
}

class _ConfirmEntryPageState extends State<ConfirmEntryPage> with Entering<ConfirmEntryPage, ConfirmEntry> {
  final _pieces = GlobalKey();

  @override
  Desk get desk => widget.desk;
  @override
  late final Carried lists = desk.carried(Doc.confirm.key);

  @override
  void initState() {
    super.initState();
    begin(widget.entry, again: widget.again);
    lists.ask();
  }

  /// It begins with its draft, and only [ConfirmPage] can bring that.
  @override
  ConfirmEntry fresh() => throw UnsupportedError('a draft comes first');

  @override
  Widget reopened() => DraftPage(desk: desk, number: entry.number!);

  @override
  List<Need> get needs => entry.needs;

  @override
  void show(Object? spot) => switch (spot) {
    final ConfirmLine line => goTo(
      GlobalObjectKey<_ConfirmCardState>(line).currentContext,
      GlobalObjectKey<_ConfirmCardState>(line).currentState?.price,
    ),
    _ => goTo(_pieces.currentContext, null),
  };

  /// What only its user knows: that pieces go for less than they cost, and that
  /// this is the invoice they mean.
  @override
  Future<String?> agreed() async {
    final losing = entry.losing;
    if (losing.isNotEmpty) {
      final yes = await asking(
        () => sure(
          context,
          counted(losing.length, const Phrase('1 serial below cost'), const Phrase('%(n)s serials below cost')),
          [
            for (final (:serial, :cost, :rate) in losing.take(8))
              tr('%(serial)s — cost %(cost)s, selling %(rate)s', {
                'serial': serial,
                'cost': exact(cost),
                'rate': exact(rate),
              }),
            if (losing.length > 8) tr('and %(n)s more', {'n': losing.length - 8}),
            '',
            tr('Raise the invoice anyway?'),
          ].join('\n'),
          tr('Yes, invoice it'),
          icon: Icons.trending_down,
        ),
      );
      if (!yes || !mounted) return '';
    }
    final yes = await asking(
      () => sure(
        context,
        tr('Raise this sale invoice?'),
        [
          counted(
            entry.pieces,
            const Phrase('1 piece is invoiced and leaves stock.'),
            const Phrase('%(n)s pieces are invoiced and leave stock.'),
          ),
          if (entry.held > entry.pieces)
            counted(
              entry.held - entry.pieces,
              const Phrase('1 piece stays reserved for later.'),
              const Phrase('%(n)s pieces stay reserved for later.'),
            ),
          '${tr('Invoice amount')}: $figure',
        ].join('\n'),
        tr('Raise invoice'),
        grave: false,
      ),
    );
    return yes ? null : '';
  }

  @override
  void told(Outcome outcome) {
    switch (outcome) {
      case Saved(:final number, :final opened?, :final message):
        replace(
          DraftPage(
            desk: desk,
            number: number,
            opened: opened,
            said: message.isEmpty ? tr('Sale invoice created') : message,
          ),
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
  String get label => tr('Raise Sale Invoice');
  @override
  String get about => ltr('${grouped(entry.pieces)} / ${piecesText(entry.held)}');
  @override
  int get total => entry.total;

  @override
  List<Widget> form(BuildContext context) => [
    if (lists.failed && !lists.known) Retry(lists.ask, text: tr('The lists of this page could not be loaded.')),
    InputDecorator(
      decoration: InputDecoration(labelText: tr('Customer'), prefixIcon: const Icon(Icons.person_outline)),
      child: Text(entry.party, style: Theme.of(context).textTheme.bodyLarge?.copyWith(fontWeight: FontWeight.w600)),
    ),
    DayBox(
      label: tr('Sale Date'),
      day: entry.day,
      today: desk.stage.today,
      pick: (day) => entry.set(() => entry.day = day),
    ),
    Column(
      key: _pieces,
      crossAxisAlignment: CrossAxisAlignment.stretch,
      spacing: 12,
      children: [
        Text(tr('Tick the serials you are invoicing now.')),
        if (entry.held > 1) TickAll(all: () => entry.tickAll(true), none: () => entry.tickAll(false)),
      ],
    ),
    for (final line in entry.lines)
      _ConfirmCard(key: GlobalObjectKey<_ConfirmCardState>(line), entry: entry, line: line, tried: tried),
    if (lists.places) WhereBox(desk, 'convert', [...entry.ticked]),
    Facts(tr('Summary'), icon: Icons.task_alt, [
      (tr('Invoicing Now'), piecesText(entry.pieces)),
      (tr('Staying Reserved'), piecesText(entry.held - entry.pieces)),
    ]),
  ];
}

/// One line of the draft: which of its pieces, and the agreed price.
class _ConfirmCard extends StatefulWidget {
  const _ConfirmCard({super.key, required this.entry, required this.line, required this.tried});

  final ConfirmEntry entry;
  final ConfirmLine line;
  final bool tried;

  @override
  State<_ConfirmCard> createState() => _ConfirmCardState();
}

class _ConfirmCardState extends State<_ConfirmCard> {
  static const _few = 30;

  final price = FocusNode();
  bool _all = false;

  @override
  void dispose() {
    price.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final line = widget.line, entry = widget.entry, losing = line.losing;
    final serials = [...line.costs.keys], shown = _all ? serials : serials.take(_few).toList();
    return Card(
      clipBehavior: Clip.antiAlias,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          ListTile(
            leading: const Stamp(Icons.inventory_2_outlined),
            title: Text(line.item, style: const TextStyle(fontWeight: FontWeight.w600)),
            subtitle: Text(
              tr('%(n)s of %(all)s selected', {'n': grouped(line.ticked.length), 'all': grouped(serials.length)}),
            ),
          ),
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 4, 16, 8),
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              spacing: 12,
              children: [
                Expanded(
                  flex: 3,
                  child: FigureBox(
                    text: line.price,
                    changed: (text) => entry.set(() => line.price = text),
                    label: tr('Agreed Rate'),
                    focus: price,
                    problem: priceProblem(line.price, tried: widget.tried && line.ticked.isNotEmpty),
                    help: line.expected == null
                        ? tr('no expected rate was set')
                        : tr('expected %(rate)s', {'rate': exact(line.expected!)}),
                  ),
                ),
                Expanded(
                  flex: 2,
                  child: Amount(pieces: line.ticked.length, cents: line.cents),
                ),
              ],
            ),
          ),
          if (losing.isNotEmpty)
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
              child: Notice(
                counted(
                  losing.length,
                  const Phrase('1 serial would sell below cost at this rate.'),
                  const Phrase('%(n)s serials would sell below cost at this rate.'),
                ),
                tone: Tone.warn,
              ),
            ),
          for (final serial in shown)
            CheckboxListTile(
              dense: true,
              title: Text(ltr(serial)),
              subtitle: Text(switch (line.costs[serial]) {
                final cost? => tr('cost %(cost)s', {'cost': exact(cost)}),
                null => tr('cost %(cost)s', {'cost': '—'}),
              }),
              value: line.ticked.contains(serial),
              onChanged: (on) => entry.set(() => on! ? line.ticked.add(serial) : line.ticked.remove(serial)),
            ),
          if (shown.length < serials.length)
            MoreLine(
              tr('and %(n)s more', {'n': grouped(serials.length - shown.length)}),
              () => setState(() => _all = true),
              down: true,
            ),
        ],
      ),
    );
  }
}
