import 'package:material_ui/material_ui.dart';

import '../amounts.dart' show grouped;
import '../carried.dart';
import '../deals.dart';
import '../desk.dart';
import '../drafts.dart';
import '../language.dart';
import '../sale.dart';
import '../unsaved.dart';
import 'draft.dart';
import 'entering.dart';
import 'entry_parts.dart';
import 'parts.dart';
import 'sale_entry.dart' show LineCard, LineCardState;
import 'whereabouts.dart';

/// The longest note of a draft (templates/draft_templates).
const _longestNote = 1000;

/// A draft being entered or changed: whom the pieces are held for, and which.
class DraftEntryPage extends StatefulWidget {
  const DraftEntryPage({super.key, required this.desk, required this.entry, this.again = false});

  final Desk desk;
  final DraftEntry entry;

  /// It was begun before, and left.
  final bool again;

  @override
  State<DraftEntryPage> createState() => _DraftEntryPageState();
}

class _DraftEntryPageState extends State<DraftEntryPage> with Entering<DraftEntryPage, DraftEntry> {
  late final _note = TextEditingController(text: entry.note);
  final _party = FocusNode();
  final _serials = FocusNode();
  final _partyAt = GlobalKey();
  final _asideAt = GlobalKey();
  final _box = GlobalKey<SerialBoxState>();

  @override
  Desk get desk => widget.desk;
  @override
  late final Carried lists = desk.carried(Doc.draft.key);

  @override
  void initState() {
    super.initState();
    begin(widget.entry, again: widget.again);
    _prepare();
  }

  void _prepare() {
    lists.ask();
    if (entry.waiting.isNotEmpty && entry.key == null) entry.check();
  }

  @override
  void dispose() {
    _note.dispose();
    _party.dispose();
    _serials.dispose();
    super.dispose();
  }

  @override
  DraftEntry fresh() => newEntry(desk, Doc.draft) as DraftEntry;

  @override
  void emptied() {
    _note.clear();
    _prepare();
  }

  @override
  Widget reopened() => DraftPage(desk: desk, number: entry.number!);

  @override
  List<Need> get needs => entry.needs;
  @override
  Future<bool> finish() async => await _box.currentState?.finish() ?? true;
  @override
  Future<void> check() async => entry.waiting.isEmpty ? null : await entry.check();
  @override
  Set<Object> get leftOut => entry.leftOut.toSet();

  @override
  void show(Object? spot) {
    final (at, focus) = switch (spot ?? Spot.serials) {
      Spot.party => (_partyAt.currentContext, _party),
      Spot.serials => (_asideAt.currentContext ?? _box.currentContext, null),
      final line => switch (GlobalObjectKey<LineCardState>(line).currentState) {
        final card? => (card.context, card.wanted),
        null => (null, null),
      },
    };
    goTo(at, focus);
  }

  @override
  void told(Outcome outcome) {
    switch (outcome) {
      case Saved(:final number, :final opened?, :final message):
        replace(DraftPage(desk: desk, number: number, opened: opened, said: message.isEmpty ? tr('Saved.') : message));
      case Saved():
        leave();
      case Question(:final message):
        setState(() => refused = message);
      case NotSaved() || NoWord():
        break; // told on the page
    }
  }

  @override
  String get label => entry.number == null ? tr('Save Draft') : tr('Update Draft');
  @override
  String get about => [
    piecesText(entry.pieces),
    if (entry.unpriced > 0) tr('%(n)s without a rate', {'n': grouped(entry.unpriced)}),
  ].join(' · ');
  @override
  int get total => entry.total;

  void _remove(SaleLine line) => removed([line.item, piecesText(line.pieces)].join(' · '), entry.removeLine(line));

  @override
  List<Widget> form(BuildContext context) => [
    if (lists.failed && !lists.known) Retry(lists.ask, text: tr('The lists of this page could not be loaded.')),
    PickBox<String>(
      key: _partyAt,
      label: tr('Customer'),
      entries: lists.parties,
      picked: entry.party,
      pick: entry.setParty,
      focus: _party,
      waiting: !lists.known && lists.asking,
      again: lists.failed && !lists.known ? lists.ask : null,
      missing: tried && entry.party.isEmpty ? tr('Pick one from the list') : null,
    ),
    DayBox(label: tr('Draft Date'), day: entry.day, today: desk.stage.today, pick: entry.setDay),
    SerialBox(key: _box, phone: desk.phone, focus: _serials, add: entry.add),
    if (asides(entry) case final some when some.isNotEmpty)
      Column(key: _asideAt, crossAxisAlignment: CrossAxisAlignment.stretch, spacing: 16, children: some),
    if (entry.lines.isNotEmpty)
      Notice(tr('Expected Rate is optional. The agreed rate is entered when the draft is invoiced.'), tone: Tone.plain),
    for (final line in entry.lines)
      LineCard(
        key: GlobalObjectKey<LineCardState>(line),
        desk: desk,
        entry: entry,
        line: line,
        lists: lists,
        tried: tried,
        expected: true,
        remove: () => _remove(line),
      ),
    if (lists.places) WhereBox(desk, 'draft', [...entry.placed]),
    NoteBox(text: _note, changed: entry.setNote, label: '${tr('Description')} ${tr('(optional)')}', most: _longestNote),
  ];
}
