import 'package:material_ui/material_ui.dart';

import '../carried.dart';
import '../deals.dart' show Need;
import '../desk.dart';
import '../language.dart';
import '../masters.dart';
import '../session.dart';
import '../unsaved.dart';
import 'entering.dart';
import 'entry_parts.dart';
import 'masters.dart';
import 'parts.dart';

/// A party or an item, new or changed.
class MasterEntryPage extends StatefulWidget {
  const MasterEntryPage({super.key, required this.desk, required this.entry, this.again = false});

  final Desk desk;
  final MasterEntry entry;

  /// It was begun before, and left.
  final bool again;

  @override
  State<MasterEntryPage> createState() => _MasterEntryPageState();
}

class _MasterEntryPageState extends State<MasterEntryPage> with Entering<MasterEntryPage, MasterEntry> {
  final _focus = {for (final field in Field.values) field: FocusNode()};

  @override
  Desk get desk => widget.desk;
  Doc get _doc => widget.entry.doc;
  bool get _party => _doc == Doc.party;

  /// Its page has no lists.
  @override
  late final Carried lists = Carried(desk.session, _doc.key)..known = true;

  @override
  void initState() {
    super.initState();
    begin(widget.entry, again: widget.again);
  }

  @override
  void dispose() {
    for (final one in _focus.values) {
      one.dispose();
    }
    super.dispose();
  }

  @override
  MasterEntry fresh() => newEntry(desk, _doc) as MasterEntry;

  @override
  Widget reopened() => MasterPage(desk: desk, doc: _doc, number: entry.number!, name: entry.was);

  @override
  List<Need> get needs => entry.needs;

  @override
  void show(Object? spot) {
    final focus = _focus[spot];
    goTo(focus?.context, focus);
  }

  @override
  void told(Outcome outcome) {
    switch (outcome) {
      case Saved(:final number, :final opened?, :final message):
        replace(
          MasterPage(
            desk: desk,
            doc: _doc,
            number: number,
            name: _doc.namesIn(opened.document).first,
            opened: opened,
            said: message.isEmpty ? tr('Saved.') : message,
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
  String get label => _party
      ? (entry.number == null ? tr('Save Party') : tr('Update Party'))
      : (entry.number == null ? tr('Add Item') : tr('Update Item'));
  @override
  String get about => _party ? tr('Opening Balance') : tr('Sale price');
  @override
  int get total => entry.amount;

  String _optional(String label) => '$label ${tr('(optional)')}';

  Widget _word(Field field, String label, IconData icon, {String? hint, int lines = 1, TextInputType? keyboard}) {
    final name = field == Field.name || field == Field.item;
    return WordBox(
      key: ValueKey((entry, field)),
      text: entry[field],
      changed: (text) => entry[field] = text,
      label: name ? label : _optional(label),
      icon: icon,
      focus: _focus[field],
      hint: hint,
      problem: name && tried && entry.name.isEmpty ? entry.needs.first.text : null,
      most: field.most,
      lines: lines,
      capitals: name
          ? TextCapitalization.characters
          : lines > 1
          ? TextCapitalization.words
          : TextCapitalization.none,
      keyboard: keyboard,
    );
  }

  Widget _figure(Field field, String label) => FigureBox(
    key: ValueKey((entry, field)),
    text: entry[field],
    changed: (text) => entry[field] = text,
    label: label,
    focus: _focus[field],
    end: desk.stage.currency,
    problem: priceProblem(entry[field], tried: false),
  );

  Widget _choice(Field field, String label, List<String> all, String Function(String) said, {String? help}) => _Asked(
    label,
    help: help,
    child: Choices<String>(all, now: entry[field], inset: 0, label: said, choose: (one) => entry[field] = one),
  );

  @override
  List<Widget> form(BuildContext context) => _party ? _partyForm() : _itemForm();

  List<Widget> _partyForm() {
    final kind = entry[Field.type], credit = entry[Field.side] == 'Credit';
    return [
      _word(Field.name, tr('Party Name'), Icons.person_outline, hint: tr('e.g. AHMED TRADERS')),
      _choice(Field.type, tr('Party Type'), [
        'Both',
        'Expense',
        // Only one that is of an older kind still has it.
        if (kind != 'Both' && kind != 'Expense') kind,
      ], partyKind),
      _word(
        Field.contact,
        tr('Contact Info'),
        Icons.phone_outlined,
        hint: tr('e.g. 0300-1234567'),
        keyboard: TextInputType.phone,
      ),
      _word(Field.address, tr('Address'), Icons.place_outlined, hint: tr('Street, City, Country…'), lines: 3),
      _figure(Field.opening, _optional(tr('Opening Balance'))),
      _choice(
        Field.side,
        tr('Balance Type'),
        const ['Debit', 'Credit'],
        (side) => side == 'Credit' ? tr('Credit') : tr('Debit'),
        help: credit ? tr('Credit: you owe them this amount.') : tr('Debit: they owe you this amount.'),
      ),
      _choice(
        Field.use,
        tr('Reporting category'),
        const ['', 'bank', 'customer', 'vendor'],
        partyUse,
        help: tr('Used for reporting only.'),
      ),
    ];
  }

  List<Widget> _itemForm() => [
    _word(Field.item, tr('Item Name'), Icons.smartphone, hint: tr('Enter item name')),
    _figure(Field.price, _optional(tr('Sale price'))),
    if (desk.stage.stock == Stock.mixed)
      if (entry.number case final number?)
        KeptBox(desk: desk, number: number, shown: _kept)
      else
        _kept((quantity: false, bought: false)),
    _word(Field.code, tr('Item Code'), Icons.tag, hint: tr('Unique item code')),
    _word(Field.brand, tr('Brand'), Icons.sell_outlined, hint: tr('e.g. Samsung')),
    _word(Field.category, tr('Category'), Icons.category_outlined, hint: tr('e.g. Electronics')),
    _word(Field.storage, tr('Storage'), Icons.warehouse_outlined, hint: tr('e.g. Warehouse A')),
  ];

  Widget _kept(({bool quantity, bool bought}) now) {
    final kept = entry.says(Field.kept) ? entry[Field.kept] : (now.quantity ? 'quantity' : 'serial');
    return _Asked(
      tr('Stock kept'),
      help: now.bought
          ? tr('This item has been bought, so this can no longer be changed.')
          : tr('Can be changed until the item is first bought.'),
      child: now.bought
          ? Text(stockKept(now.quantity ? 'quantity' : 'serial'), style: Theme.of(context).textTheme.bodyLarge)
          : Choices<String>(
              const ['serial', 'quantity'],
              now: kept,
              inset: 0,
              label: stockKept,
              choose: (one) => entry[Field.kept] = one,
            ),
    );
  }
}

/// A question with a few answers, all in view, and what to know of them.
class _Asked extends StatelessWidget {
  const _Asked(this.label, {required this.child, this.help});

  final String label;
  final Widget child;
  final String? help;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Semantics(
      container: true,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        spacing: 6,
        children: [
          Text(label, style: theme.textTheme.titleSmall),
          child,
          if (help case final help?)
            Text(help, style: theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.onSurfaceVariant)),
        ],
      ),
    );
  }
}
