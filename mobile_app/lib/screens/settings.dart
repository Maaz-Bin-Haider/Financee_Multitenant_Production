import 'package:material_ui/material_ui.dart';

import '../amounts.dart';
import '../api.dart';
import '../carried.dart';
import '../deals.dart' show Need;
import '../desk.dart';
import '../language.dart';
import '../settings.dart';
import '../typed.dart' show PriceProblem;
import '../unsaved.dart';
import 'asking.dart' show unread;
import 'document.dart' show Heading;
import 'entering.dart';
import 'entry_parts.dart';
import 'parts.dart';
import 'voucher_entry.dart' show amountProblem;

/// What a company has one of: as the server has it, or as its user left it.
class SettingPage extends StatefulWidget {
  const SettingPage({super.key, required this.desk, required this.doc});

  final Desk desk;
  final Doc doc;

  @override
  State<SettingPage> createState() => _SettingPageState();
}

class _SettingPageState extends State<SettingPage> {
  late final Setting? _left = widget.desk.unfinished['${widget.doc.key} change'] as Setting?;
  late Setting? _now = _left;
  bool _failed = false;

  @override
  void initState() {
    super.initState();
    if (_now == null) _ask();
  }

  Future<void> _ask() async {
    setState(() => _failed = false);
    Setting? now;
    try {
      now = Setting.of(widget.doc, await widget.desk.session.ask(widget.doc.open));
    } on NoAnswer {
      // Told below.
    }
    if (!mounted) return;
    setState(() {
      _now = now;
      _failed = now == null;
    });
  }

  @override
  Widget build(BuildContext context) => switch (_now) {
    final OpeningCashEntry cash when !widget.desk.mayChange(widget.doc) => Scaffold(
      appBar: AppBar(title: Text(widget.doc.named.now)),
      body: PageBody(children: [_BegunWith(cash, widget.desk)]),
    ),
    final now? => entryPage(widget.desk, now, again: _left != null),
    null => Scaffold(
      appBar: AppBar(title: Text(widget.doc.named.now)),
      body: PageBody(children: [if (_failed) Retry(_ask, text: unread(widget.desk)) else const Waiting()]),
    ),
  };
}

/// What both of its pages do with a save: they say that it is done and close,
/// and after a refusal look whether someone else changed it meanwhile.
mixin _Set<W extends StatefulWidget, E extends Setting> on Entering<W, E> {
  /// Its page has no lists.
  @override
  late final Carried lists = Carried(desk.session, entry.doc.key)..known = true;

  /// There is no new one.
  @override
  E fresh() => throw StateError(entry.doc.key);

  @override
  Widget reopened() => SettingPage(desk: desk, doc: entry.doc);

  String savedText(String message);

  @override
  void told(Outcome outcome) {
    switch (outcome) {
      case Saved(:final message):
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(savedText(message))));
        Navigator.of(context).pop();
      case Question(:final message):
        setState(() => refused = message);
      case NotSaved() || NoWord():
        break; // told on the page
    }
  }
}

/// The cash the company began with, as the server has it now.
class _BegunWith extends StatelessWidget {
  const _BegunWith(this.entry, this.desk);

  final OpeningCashEntry entry;
  final Desk desk;

  @override
  Widget build(BuildContext context) => Heading(
    name: tr('Current opening cash in hand'),
    about: entry.was == null
        ? tr('Not set yet')
        : entry.since == null
        ? ''
        : fullDay(entry.since!),
    amount: entry.was ?? 0,
    currency: desk.stage.currency,
  );
}

class OpeningCashPage extends StatefulWidget {
  const OpeningCashPage({super.key, required this.desk, required this.entry, this.again = false});

  final Desk desk;
  final OpeningCashEntry entry;

  /// It was begun before, and left.
  final bool again;

  @override
  State<OpeningCashPage> createState() => _OpeningCashPageState();
}

class _OpeningCashPageState extends State<OpeningCashPage>
    with Entering<OpeningCashPage, OpeningCashEntry>, _Set<OpeningCashPage, OpeningCashEntry> {
  final _amount = FocusNode();

  @override
  Desk get desk => widget.desk;

  @override
  void initState() {
    super.initState();
    begin(widget.entry, again: widget.again);
  }

  @override
  void dispose() {
    _amount.dispose();
    super.dispose();
  }

  @override
  List<Need> get needs => entry.needs;

  @override
  void show(Object? spot) => goTo(_amount.context, _amount);

  @override
  String savedText(String message) => '${tr('Opening cash saved')}: ${ltr(exact(entry.cents))}';

  @override
  String get label => tr('Save');
  @override
  String get about => tr('Opening Cash');
  @override
  int get total => entry.cents;

  @override
  List<Widget> form(BuildContext context) => [
    _BegunWith(entry, desk),
    FigureBox(
      key: ValueKey(entry),
      text: entry.amount,
      changed: (text) {
        entry.amount = text;
        entry.changed();
      },
      label: tr('Opening Cash in Hand'),
      focus: _amount,
      end: signOf(desk.stage.currency),
      problem: entry.problem == PriceProblem.missing && tried
          ? tr('Enter a valid amount (≥ 0)')
          : amountProblem(entry.problem, tried: tried),
    ),
    Text(
      tr(
        "This records the company's starting cash position. It posts a balanced opening entry and updates the cash "
        'balance everywhere. Re-saving updates the same entry (it does not add up).',
      ),
      style: Theme.of(context).textTheme.bodySmall,
    ),
  ];
}

/// What prints on the company's sale invoices.
class InvoicePdfPage extends StatefulWidget {
  const InvoicePdfPage({super.key, required this.desk, required this.entry, this.again = false});

  final Desk desk;
  final InvoicePdfEntry entry;

  /// It was begun before, and left.
  final bool again;

  @override
  State<InvoicePdfPage> createState() => _InvoicePdfPageState();
}

class _InvoicePdfPageState extends State<InvoicePdfPage>
    with Entering<InvoicePdfPage, InvoicePdfEntry>, _Set<InvoicePdfPage, InvoicePdfEntry> {
  @override
  Desk get desk => widget.desk;

  @override
  void initState() {
    super.initState();
    begin(widget.entry, again: widget.again);
  }

  @override
  List<Need> get needs => entry.needs;

  @override
  void show(Object? spot) {
    final card = spot is Wording ? GlobalObjectKey<_WordingCardState>(spot).currentState : null;
    goTo(card?.context, card?.missing);
  }

  @override
  String savedText(String message) => message.isEmpty ? tr('Saved.') : message;

  /// The server has a word for a save over someone else's, and no sign of it.
  @override
  void told(Outcome outcome) {
    super.told(outcome);
    if (outcome is NotSaved) _look();
  }

  Future<void> _look() async {
    final Setting? now;
    try {
      now = Setting.of(Doc.invoicePdf, await desk.session.ask(Doc.invoicePdf.open));
    } on NoAnswer {
      return;
    }
    if (mounted && now is InvoicePdfEntry && now.held != entry.held) setState(() => changed = true);
  }

  @override
  String get label => tr('Save');
  @override
  String get about => desk.stage.company;
  @override
  int get total => 0;
  @override
  String get figure => '';

  void _add() {
    final one = Wording();
    entry.set(() => entry.texts!.add(one));
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) show(one);
    });
  }

  void _remove(Wording one) {
    final at = entry.texts!.indexOf(one);
    entry.set(() => entry.texts!.removeAt(at));
    if (!one.blank) removed(one.title.trim(), () => entry.set(() => entry.texts!.insert(at, one)));
  }

  Widget _line(
    String name,
    String text,
    void Function(String) typed,
    IconData icon,
    int most, {
    int lines = 1,
    TextInputType? keyboard,
  }) => WordBox(
    key: ValueKey((entry, name)),
    text: text,
    changed: (text) => entry.set(() => typed(text)),
    label: name,
    icon: icon,
    most: most,
    lines: lines,
    keyboard: keyboard,
  );

  @override
  List<Widget> form(BuildContext context) => [
    Text(tr("What prints on your company's sale invoices. The same for everyone in the company.")),
    Section(title: tr('Company name'), icon: Icons.apartment, children: [Line(desk.stage.company, strong: true)]),
    _line(
      tr('Address'),
      entry.address,
      (text) => entry.address = text,
      Icons.place_outlined,
      InvoicePdfEntry.addressMost,
      lines: 3,
    ),
    _line(
      tr('Phone'),
      entry.phone,
      (text) => entry.phone = text,
      Icons.phone_outlined,
      InvoicePdfEntry.phoneMost,
      keyboard: TextInputType.phone,
    ),
    _line(
      tr('Email'),
      entry.email,
      (text) => entry.email = text,
      Icons.mail_outline,
      InvoicePdfEntry.emailMost,
      keyboard: TextInputType.emailAddress,
    ),
    Text(tr('A line left empty is not printed.'), style: Theme.of(context).textTheme.bodySmall),
    if (entry.texts case final texts?) ...[
      Titled(tr('Ready texts'), icon: Icons.notes),
      Text(
        tr(
          'Write them once, for example Warranty, Returns or Bank details, and tick the ones to print on each sale. An '
          'invoice that is already saved keeps the wording it was saved with.',
        ),
        style: Theme.of(context).textTheme.bodySmall,
      ),
      for (final one in texts)
        _WordingCard(
          key: GlobalObjectKey<_WordingCardState>(one),
          one: one,
          tried: tried,
          changed: () => entry.set(() {}),
          remove: () => _remove(one),
        ),
      if (texts.length < InvoicePdfEntry.mostTexts)
        OutlinedButton.icon(onPressed: _add, icon: const Icon(Icons.add), label: Text(tr('Add a text'))),
    ],
  ];
}

/// A ready text.
class _WordingCard extends StatefulWidget {
  const _WordingCard({super.key, required this.one, required this.tried, required this.changed, required this.remove});

  final Wording one;
  final bool tried;
  final VoidCallback changed;
  final VoidCallback remove;

  @override
  State<_WordingCard> createState() => _WordingCardState();
}

class _WordingCardState extends State<_WordingCard> {
  final _title = FocusNode();
  final _body = FocusNode();

  FocusNode get missing => widget.one.title.trim().isEmpty ? _title : _body;

  @override
  void dispose() {
    _title.dispose();
    _body.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final one = widget.one;
    String? wanted(String text) => widget.tried && !one.blank && text.trim().isEmpty ? tr('Missing') : null;
    return Card(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(16, 16, 16, 8),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          spacing: 12,
          children: [
            WordBox(
              text: one.title,
              changed: (text) {
                one.title = text;
                widget.changed();
              },
              label: tr('Title, for example Warranty'),
              icon: Icons.title,
              focus: _title,
              problem: wanted(one.title),
              most: InvoicePdfEntry.titleMost,
              capitals: TextCapitalization.sentences,
            ),
            WordBox(
              text: one.body,
              changed: (text) {
                one.body = text;
                widget.changed();
              },
              label: tr('What prints on the invoice'),
              icon: Icons.notes,
              focus: _body,
              problem: wanted(one.body),
              most: InvoicePdfEntry.bodyMost,
              lines: 6,
              capitals: TextCapitalization.sentences,
            ),
            Row(
              children: [
                Expanded(
                  child: CheckboxListTile(
                    value: one.always,
                    onChanged: (on) {
                      one.always = on ?? false;
                      widget.changed();
                    },
                    title: Text(tr('Tick it on every new sale')),
                    controlAffinity: ListTileControlAffinity.leading,
                    contentPadding: EdgeInsets.zero,
                  ),
                ),
                RemoveButton(one.title.trim().isEmpty ? tr('Ready texts') : one.title.trim(), widget.remove),
              ],
            ),
          ],
        ),
      ),
    );
  }
}
