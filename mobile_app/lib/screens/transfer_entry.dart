import 'package:material_ui/material_ui.dart';

import '../carried.dart';
import '../deals.dart';
import '../desk.dart';
import '../language.dart';
import '../transfers.dart';
import '../unsaved.dart';
import 'entering.dart';
import 'entry_parts.dart';
import 'parts.dart';
import 'transfer.dart';

/// Pieces to be shipped to another location, or more of them for a transfer
/// nothing has arrived of yet.
class TransferEntryPage extends StatefulWidget {
  const TransferEntryPage({super.key, required this.desk, required this.entry, this.again = false});

  final Desk desk;
  final TransferEntry entry;

  /// It was begun before, and left.
  final bool again;

  @override
  State<TransferEntryPage> createState() => _TransferEntryPageState();
}

class _TransferEntryPageState extends State<TransferEntryPage> with Entering<TransferEntryPage, TransferEntry> {
  late final _note = TextEditingController(text: entry.note);
  final _serials = FocusNode();
  final _placesAt = GlobalKey();
  final _awayAt = GlobalKey();
  final _asideAt = GlobalKey();
  final _box = GlobalKey<SerialBoxState>();

  @override
  Desk get desk => widget.desk;
  @override
  late final Carried lists = desk.carried(Doc.transfer.key);

  @override
  void initState() {
    super.initState();
    begin(widget.entry, again: widget.again);
    lists.addListener(_begins);
    _prepare();
  }

  void _prepare() {
    lists.ask();
    if (entry.waiting.isNotEmpty && entry.key == null) entry.check();
  }

  /// It ships from the starting location, until its user says another. That is
  /// no change of theirs.
  void _begins() {
    if (entry.from != null || !lists.known) return;
    final first = lists.locations.where((one) => one.active && one.starting).firstOrNull;
    if (first != null) entry.from = (id: first.id, name: first.name);
  }

  @override
  void dispose() {
    lists.removeListener(_begins);
    _note.dispose();
    _serials.dispose();
    super.dispose();
  }

  @override
  TransferEntry fresh() => newEntry(desk, Doc.transfer) as TransferEntry;

  @override
  void emptied() {
    _note.clear();
    _begins();
    _prepare();
  }

  @override
  Widget reopened() => TransferPage(desk: desk, number: entry.number!);

  @override
  List<Need> get needs => entry.needs;
  @override
  Future<bool> finish() async => await _box.currentState?.finish() ?? true;
  @override
  Future<void> check() async => entry.waiting.isEmpty ? null : await entry.check();
  @override
  Set<Object> get leftOut => entry.leftOut.toSet();

  @override
  void show(Object? spot) => goTo(switch (spot) {
    Spot.to => _placesAt.currentContext,
    Spot.items => _awayAt.currentContext,
    _ => _asideAt.currentContext ?? _box.currentContext,
  }, null);

  @override
  void told(Outcome outcome) {
    switch (outcome) {
      case Saved(:final number, :final opened?):
        final called = '${opened.document['transfer_no']}';
        replace(
          TransferPage(
            desk: desk,
            number: number,
            opened: opened,
            said: entry.number == null ? tr('Transfer %(transfer)s saved.', {'transfer': called}) : tr('Saved.'),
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
  String get label => entry.number == null ? tr('Ship (%(count)s)', {'count': entry.pieces}) : tr('Add to transfer');
  @override
  String get about => entry.from == null || entry.to == null
      ? tr('Stock transfer')
      : tr('%(from)s to %(to)s', {'from': entry.from!.name, 'to': entry.to!.name});
  @override
  int get total => 0;
  @override
  String get figure => piecesText(entry.pieces);

  @override
  List<Widget> form(BuildContext context) => [
    if (lists.failed && !lists.known) Retry(lists.ask, text: tr('The lists of this page could not be loaded.')),
    if (entry.number == null) ...[
      Column(
        key: _placesAt,
        crossAxisAlignment: CrossAxisAlignment.stretch,
        spacing: 16,
        children: [
          _PlaceBox(
            label: tr('From location'),
            icon: Icons.outbound_outlined,
            places: lists.locations.where((one) => one.active),
            chosen: entry.from,
            choose: entry.setFrom,
          ),
          _PlaceBox(
            label: tr('To location'),
            icon: Icons.place_outlined,
            places: lists.locations.where((one) => one.active && one.id != entry.from?.id),
            chosen: entry.to,
            choose: (place) => entry.set(() => entry.to = place),
            missing: tried && entry.to == null ? tr('Pick one from the list') : null,
          ),
        ],
      ),
      DayBox(label: tr('Ship date'), day: entry.day, today: desk.stage.today, pick: entry.setDay, ahead: true),
    ] else
      Notice(tr('More serials can join until the first piece is received.'), tone: Tone.plain),
    SerialBox(key: _box, phone: desk.phone, focus: _serials, add: entry.add),
    if (asides(entry) case final some when some.isNotEmpty)
      Column(key: _asideAt, crossAxisAlignment: CrossAxisAlignment.stretch, spacing: 16, children: some),
    if (entry.elsewhere case final away when away.isNotEmpty) _away(away),
    for (final MapEntry(key: item, value: entered) in byItem(entry.goods.keys, (one) => entry.goods[one]!.item).entries)
      _ofItem(item, entered),
    if (entry.number == null)
      NoteBox(
        text: _note,
        changed: entry.setNote,
        label: '${tr('Transfer note')} ${tr('(optional)')}',
        most: TransferEntry.longestNote,
      ),
  ];

  /// Those that lie at another place than the one it ships from.
  Widget _away(List<String> entered) => Card(
    key: _awayAt,
    child: Column(
      children: [
        ListTile(
          leading: Icon(Icons.wrong_location_outlined, color: Theme.of(context).colorScheme.ink(Tone.bad)),
          title: Text(tr('Cannot be shipped: %(count)s', {'count': entered.length})),
          trailing: TextButton.icon(
            onPressed: entry.leaveElsewhere,
            icon: const Icon(Icons.playlist_remove),
            label: Text(tr('Leave out')),
          ),
        ),
        for (final one in entered.take(20)) ListTile(dense: true, title: Text(entry.whyNot(one))),
        if (entered.length > 20) ListTile(dense: true, title: Text(tr('and %(n)s more', {'n': entered.length - 20}))),
      ],
    ),
  );

  Widget _ofItem(String item, List<String> entered) => Section(
    title: item,
    icon: Icons.inventory_2_outlined,
    about: piecesText(entered.length),
    children: [
      for (final one in entered)
        ListTile(
          dense: true,
          title: Text(ltr(entry.goods[one]!.serial)),
          subtitle: entry.goods[one]!.place.isEmpty ? null : Text(entry.goods[one]!.place),
          trailing: RemoveButton(one, () {
            final ready = entry.goods[one]!;
            entry.remove(one);
            removed(ltr(one), () {
              if (!entry.has(one)) entry.set(() => entry.goods[one] = ready);
            });
          }),
        ),
    ],
  );
}

/// One of the company's locations, out of the few there are.
class _PlaceBox extends StatelessWidget {
  const _PlaceBox({
    required this.label,
    required this.icon,
    required this.places,
    required this.chosen,
    required this.choose,
    this.missing,
  });

  final String label;
  final IconData icon;
  final Iterable<Location> places;
  final ({int id, String name})? chosen;
  final ValueChanged<({int id, String name})> choose;
  final String? missing;

  @override
  Widget build(BuildContext context) {
    final all = [for (final one in places) (id: one.id, name: one.name)], now = chosen;
    // One that was switched off since is still what was chosen.
    if (now != null && all.every((one) => one.id != now.id)) all.add(now);
    return Semantics(
      container: true,
      child: DropdownButtonFormField<int>(
        // Its own value is only the first one: another key for another choice.
        key: ValueKey((now?.id, all.length)),
        initialValue: now?.id,
        isExpanded: true,
        decoration: InputDecoration(labelText: label, prefixIcon: Icon(icon), errorText: missing),
        items: [for (final one in all) DropdownMenuItem(value: one.id, child: Text(one.name))],
        onChanged: (id) => choose(all.firstWhere((one) => one.id == id)),
      ),
    );
  }
}
