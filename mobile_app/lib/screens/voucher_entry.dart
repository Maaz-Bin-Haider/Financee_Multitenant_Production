import 'package:material_ui/material_ui.dart';

import '../amounts.dart';
import '../api.dart';
import '../carried.dart';
import '../deals.dart' show Need, Spot;
import '../desk.dart';
import '../language.dart';
import '../typed.dart' show PriceProblem;
import '../unsaved.dart';
import '../vouchers.dart';
import 'entering.dart';
import 'entry_parts.dart';
import 'parts.dart';
import 'voucher.dart';

/// Money received, paid, or passed from one party to another: one amount, or
/// several for the same party that are saved together.
class MoneyEntryPage extends StatefulWidget {
  const MoneyEntryPage({super.key, required this.desk, required this.entry, this.again = false});

  final Desk desk;
  final MoneyEntry entry;

  /// It was begun before, and left.
  final bool again;

  @override
  State<MoneyEntryPage> createState() => _MoneyEntryPageState();
}

class _MoneyEntryPageState extends State<MoneyEntryPage> with Entering<MoneyEntryPage, MoneyEntry> {
  final _party = FocusNode();
  final _to = FocusNode();
  final _partyAt = GlobalKey();
  final _toAt = GlobalKey();

  @override
  Desk get desk => widget.desk;
  Doc get _doc => entry.doc;
  @override
  late final Carried lists = desk.carried(widget.entry.doc.key);

  @override
  void initState() {
    super.initState();
    begin(widget.entry, again: widget.again);
    lists.ask();
  }

  @override
  void dispose() {
    _party.dispose();
    _to.dispose();
    super.dispose();
  }

  @override
  MoneyEntry fresh() => newEntry(desk, _doc) as MoneyEntry;

  @override
  Widget reopened() => entry.group == null
      ? VoucherPage(desk: desk, doc: _doc, number: entry.number!)
      : TogetherPage(desk: desk, doc: _doc, number: entry.number!);

  @override
  List<Need> get needs => entry.needs;

  /// Several entries are made or changed by one press: what they come to is
  /// asked first, as on the website.
  @override
  Future<String?> agreed() async {
    if (!entry.several) return null;
    final count = entry.filled.length, out = entry.takenOut;
    final yes = await asking(
      () => sure(
        context,
        tr('%(action)s?', {'action': label}),
        [
          if (entry.twoSided) whom([entry.party, entry.to]) else '${_doc.fromWord.now}: ${apart(entry.party)}',
          fullDay(entry.day),
          tr('Total: %(total)s (%(count)s entries)', {'total': exact(entry.total), 'count': count}),
          if (out > 0) tr('Entries you took out, deleted with any files attached to them: %(count)s', {'count': out}),
        ].join('\n'),
        tr('Yes, save'),
        grave: out > 0,
      ),
    );
    return yes ? null : '';
  }

  @override
  void show(Object? spot) {
    final (at, focus) = switch (spot) {
      Spot.party => (_partyAt.currentContext, _party),
      Spot.to => (_toAt.currentContext, _to),
      final AmountRow row => switch (GlobalObjectKey<_AmountCardState>(row).currentState) {
        final card? => (card.context, card.amount),
        null => (null, null),
      },
      _ => (null, null),
    };
    goTo(at, focus);
  }

  @override
  void told(Outcome outcome) {
    switch (outcome) {
      case Saved(:final number, :final opened?, :final message):
        final said = message.isEmpty ? tr('Saved.') : message;
        replace(
          entry.filled.length > 1
              ? TogetherPage(desk: desk, doc: _doc, number: number, opened: opened, said: said)
              : VoucherPage(
                  desk: desk,
                  doc: _doc,
                  number: number,
                  opened: opened,
                  said: said,
                  offer: entry.number == null,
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

  void _remove(AmountRow row) {
    final amount = row.amount.trim(), back = entry.removeRow(row);
    if (!row.blank) {
      removed(
        row.entry != null ? numbered(_doc, row.entry!) : [amount, row.note.trim()].firstWhere((one) => one != ''),
        back,
      );
    }
  }

  /// After this frame: until then it is not on the page.
  void _next(Object spot) => WidgetsBinding.instance.addPostFrameCallback((_) {
    if (mounted) show(spot);
  });

  /// The cursor goes on to what is still empty.
  void _pick(void Function() pick) {
    entry.set(pick);
    if (lists.parties == null) return;
    if (entry.twoSided && entry.party.isNotEmpty && entry.to.isEmpty) {
      _next(Spot.to);
    } else if (entry.party.isNotEmpty && entry.rows.first.amount.isEmpty) {
      _next(entry.rows.first);
    }
  }

  @override
  String get label => _doc.saveLabel(entry.filled.length, change: entry.number != null);
  @override
  String get about => entry.several
      ? tr('%(count)s entries', {'count': entry.filled.length})
      : entry.twoSided
      ? tr('Amount')
      : entry.party.isEmpty
      ? tr('Amount')
      : entry.party;
  @override
  bool get severalAtOnce => entry.several;
  @override
  int get total => entry.total;

  /// Whether one may be taken off: the last of a group stays, and to take a
  /// saved one out is to delete it.
  bool _mayRemove(AmountRow row) =>
      entry.rows.length > 1 && (entry.group == null || row.entry == null || desk.mayDelete(_doc));

  /// A change of one stays one.
  bool get _mayGrow => entry.number == null || entry.group != null && desk.mayAdd(_doc);

  @override
  List<Widget> form(BuildContext context) {
    final several = entry.rows.length > 1 || entry.group != null;
    return [
      if (lists.failed && !lists.known) Retry(lists.ask, text: tr('The lists of this page could not be loaded.')),
      if (entry.group case final group?)
        Text(
          tr('Editing %(count)s entries together. The date and party apply to all of them.', {
            'count': units(group['count']),
          }),
        ),
      if (entry.twoSided) ...[
        _side(
          _partyAt,
          '${tr('From Party')} ${tr('(balance decreases)')}',
          entry.party,
          (name) => entry.party = name,
          _party,
        ),
        _side(_toAt, '${tr('To Party')} ${tr('(balance increases)')}', entry.to, (name) => entry.to = name, _to),
      ] else
        _side(_partyAt, tr('Party Name'), entry.party, (name) => entry.party = name, _party),
      DayBox(
        label: _doc.dayWord.now,
        day: entry.day,
        today: desk.stage.today,
        pick: (day) => entry.set(() => entry.day = day),
      ),
      for (final (n, row) in entry.rows.indexed)
        _AmountCard(
          key: GlobalObjectKey<_AmountCardState>(row),
          row: row,
          currency: signOf(desk.stage.currency),
          line: several ? n + 1 : null,
          saved: row.entry == null ? null : numbered(_doc, row.entry!),
          tried: tried,
          changed: () => entry.set(() {}),
          remove: _mayRemove(row) ? () => _remove(row) : null,
        ),
      if (_mayGrow && entry.rows.length < mostAmounts)
        OutlinedButton.icon(
          onPressed: () => _next(entry.addRow()),
          icon: const Icon(Icons.add),
          label: Text(tr('Add another amount')),
        ),
    ];
  }

  Widget _side(GlobalKey at, String label, String picked, void Function(String name) pick, FocusNode focus) => Column(
    key: at,
    crossAxisAlignment: CrossAxisAlignment.stretch,
    spacing: 8,
    children: [
      PickBox<String>(
        label: label,
        entries: lists.parties,
        picked: picked,
        pick: (name) => _pick(() => pick(name)),
        focus: focus,
        waiting: !lists.known && lists.asking,
        again: lists.failed && !lists.known ? lists.ask : null,
        missing: tried && picked.isEmpty ? tr('Pick one from the list') : null,
      ),
      if (picked.isNotEmpty && lists.parties != null)
        _Balance(key: ValueKey(picked), desk: desk, doc: _doc, party: picked),
    ],
  );
}

/// An amount and its note.
class _AmountCard extends StatefulWidget {
  const _AmountCard({
    super.key,
    required this.row,
    required this.currency,
    required this.line,
    required this.saved,
    required this.tried,
    required this.changed,
    required this.remove,
  });

  final AmountRow row;
  final String currency;

  /// Its place among several; null when it is the only one.
  final int? line;

  /// The saved entry it is, "Receipt #41".
  final String? saved;
  final bool tried;
  final VoidCallback changed;
  final VoidCallback? remove;

  @override
  State<_AmountCard> createState() => _AmountCardState();
}

class _AmountCardState extends State<_AmountCard> {
  late final _note = TextEditingController(text: widget.row.note);
  final amount = FocusNode();

  @override
  void dispose() {
    _note.dispose();
    amount.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final row = widget.row, line = widget.line;
    final boxes = [
      FigureBox(
        text: row.amount,
        changed: (text) {
          row.amount = text;
          widget.changed();
        },
        label: line == null ? tr('Amount') : tr('Amount %(line)s', {'line': line}),
        focus: amount,
        end: widget.currency,
        problem: amountProblem(row.problem, tried: widget.tried && (line == null || !row.blank)),
      ),
      NoteBox(
        text: _note,
        changed: (text) {
          row.note = text;
          widget.changed();
        },
        label: line == null ? '${tr('Description')} ${tr('(optional)')}' : tr('Note (optional)'),
        most: 1000,
      ),
    ];
    if (line == null) {
      return Column(crossAxisAlignment: CrossAxisAlignment.stretch, spacing: 16, children: boxes);
    }
    return Card(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(16, 4, 16, 16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          spacing: 12,
          children: [
            SizedBox(
              height: 40,
              child: Row(
                children: [
                  Expanded(child: Text(widget.saved ?? tr('New'), style: Theme.of(context).textTheme.titleSmall)),
                  if (widget.remove case final remove?)
                    IconButton(
                      onPressed: remove,
                      tooltip: tr('Remove amount %(line)s', {'line': line}),
                      color: Theme.of(context).colorScheme.ink(Tone.bad),
                      icon: const Icon(Icons.close),
                    ),
                ],
              ),
            ),
            ...boxes,
          ],
        ),
      ),
    );
  }
}

/// What to say under a box for an amount; a missing one only once saving was
/// tried.
String? amountProblem(PriceProblem? problem, {required bool tried}) => switch (problem) {
  PriceProblem.missing when tried => tr('Enter an amount'),
  PriceProblem.wrong => tr('Not a number'),
  PriceProblem.decimals => tr('Two decimals at most'),
  _ => null,
};

/// What a party owes, or is owed, before this entry.
class _Balance extends StatefulWidget {
  const _Balance({super.key, required this.desk, required this.doc, required this.party});

  final Desk desk;
  final Doc doc;
  final String party;

  @override
  State<_Balance> createState() => _BalanceState();
}

class _BalanceState extends State<_Balance> {
  int? _balance;

  @override
  void initState() {
    super.initState();
    _ask();
  }

  Future<void> _ask() async {
    try {
      final answer = await widget.desk.session.ask(widget.doc.balanceAt, query: {'name': widget.party});
      if (mounted && answer.flag('found')) setState(() => _balance = amount(answer.body['balance']));
    } on NoAnswer {
      // The entry does not wait for it.
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context), balance = _balance, shown = ltr(exact(balance?.abs() ?? 0));
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 16),
      child: Text(switch (balance) {
        null => '…',
        0 => tr('Balance: 0.00 (Settled)'),
        > 0 => '${tr('Balance Receivable: ')}$shown',
        _ => '${tr('Balance Payable: ')}$shown',
      }, style: theme.textTheme.bodyMedium?.copyWith(color: theme.colorScheme.ink(toneOf(balance ?? 0)))),
    );
  }
}
