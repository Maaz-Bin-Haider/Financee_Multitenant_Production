import 'package:material_ui/material_ui.dart';

import '../amounts.dart';
import '../api.dart';
import '../carried.dart';
import '../deals.dart' show piecesText;
import '../desk.dart';
import '../figures.dart' show rowsOf;
import '../language.dart';
import '../transfers.dart';
import '../unsaved.dart' show Doc;
import 'asking.dart' show unread;
import 'entering.dart' show start;
import 'entry_parts.dart' show NoteBox, sure;
import 'parts.dart';
import 'places.dart' show openDocument, showSheet;
import 'tiles.dart' show OldLine;
import 'transfer.dart' show mixedOf;

/// Where the company's stock is, and what is on its way between its locations.
class LocationsPage extends StatefulWidget {
  const LocationsPage({super.key, required this.desk});

  final Desk desk;

  @override
  State<LocationsPage> createState() => _LocationsPageState();
}

class _LocationsPageState extends State<LocationsPage> {
  static const _states = ['in_shipping', 'received', 'cancelled', ''];
  static const _longestName = 60; // stock_locations/views.py

  Desk get _desk => widget.desk;
  late final Carried _lists = _desk.carried(Doc.transfer.key);

  String _state = _states.first;
  List<Json>? _transfers;
  bool _failed = false;
  int _asked = 0;

  bool _saving = false;
  Said? _said;

  @override
  void initState() {
    super.initState();
    _desk.addListener(_load);
    _lists.addListener(_heard);
    _load();
  }

  @override
  void dispose() {
    _desk.removeListener(_load);
    _lists.removeListener(_heard);
    super.dispose();
  }

  bool _moves = false;

  /// Only now it is known whether they may see the transfers.
  void _heard() {
    if (_lists.moves == _moves) return;
    _moves = _lists.moves;
    if (_moves) _ask();
  }

  Future<void> _load() async {
    await Future.wait([_lists.ask(), if (_moves) _ask()]);
  }

  Future<void> _ask() async {
    final asking = ++_asked, state = _state;
    _asking = true;
    setState(() => _failed = false);
    void take(Answer? answer) {
      if (!mounted || asking != _asked) return;
      setState(() {
        if (answer != null && answer.done && answer.body['transfers'] is List) {
          _transfers = rowsOf(answer.body['transfers']).toList();
          _old = answer.at;
        } else {
          _failed = true;
        }
      });
    }

    Answer? answer;
    try {
      answer = await _desk.session.ask(
        Doc.transfer.history,
        query: {if (state.isNotEmpty) 'status': state},
        early: take,
      );
    } on NoAnswer {
      // Told below.
    }
    _asking = false;
    take(answer);
  }

  /// When the list is from, where it is not from the server just now.
  DateTime? _old;
  bool _asking = false;

  void _choose(String state) {
    _state = state;
    _transfers = null;
    _ask();
  }

  // ── The locations themselves ───────────────────────────────

  /// The website gives such a change no key: a name is given only once, and a
  /// switch that is on already stays on.
  Future<void> _change(Json change, String done) async {
    if (_saving) return;
    setState(() {
      _saving = true;
      _said = null;
    });
    Answer? answer;
    try {
      answer = await _desk.session.ask('/stock-locations/locations/save/', send: change);
    } on NoAnswer {
      // Told below.
    }
    if (!mounted) return;
    setState(() {
      _saving = false;
      _said = answer == null
          ? (text: tr('No answer from the server. The change may be saved already, or may not be.'), tone: Tone.warn)
          : answer.done
          ? (text: done, tone: Tone.good)
          : (
              text: answer.message.isEmpty ? tr('Unable to save. Refresh and try again.') : answer.message,
              tone: Tone.bad,
            );
    });
    toTop(context);
    answer != null && answer.done ? _lists.located(answer.body['locations']) : _lists.ask();
  }

  Future<void> _name([Location? one]) async {
    final name = await showDialog<String>(
      context: context,
      barrierDismissible: false,
      builder: (_) => _NameDialog(one?.name ?? '', most: _longestName),
    );
    if (name == null || !mounted || name == one?.name) return;
    await _change({if (one != null) 'id': one.id, 'name': name}, one == null ? tr('Location added.') : tr('Saved.'));
  }

  Future<void> _deactivate(Location one) async {
    final yes = await sure(
      context,
      tr('Deactivate this location?'),
      tr('%(name)s will no longer be offered for new bills or transfers. Its history stays.', {'name': one.name}),
      tr('Deactivate'),
      icon: Icons.block,
    );
    if (yes && mounted) await _change({'id': one.id, 'active': false}, tr('Saved.'));
  }

  void _manage(Location one) {
    Widget choice(BuildContext sheet, IconData icon, String text, VoidCallback act, {Tone? tone}) => ListTile(
      leading: Stamp(icon, tone: tone),
      title: Text(text),
      onTap: () {
        Navigator.of(sheet).pop();
        act();
      },
    );
    showSheet(
      context,
      one.name,
      (sheet) => [
        choice(sheet, Icons.edit_outlined, tr('Rename'), () => _name(one)),
        if (one.active && !one.usual)
          choice(
            sheet,
            Icons.star_outline,
            tr('Make default'),
            () => _change({'id': one.id, 'default': true}, tr('Saved.')),
          ),
        if (one.active && !one.starting && !one.usual)
          choice(sheet, Icons.block, tr('Deactivate'), () => _deactivate(one), tone: Tone.bad),
        if (!one.active)
          choice(
            sheet,
            Icons.check_circle_outline,
            tr('Activate'),
            () => _change({'id': one.id, 'active': true}, tr('Saved.')),
            tone: Tone.good,
          ),
      ],
    );
  }

  /// It takes a place to ship from and one to ship to.
  void _ship() {
    if (_lists.locations.where((one) => one.active).length < 2) {
      setState(() => _said = (text: tr('Add a second location before shipping stock.'), tone: Tone.warn));
      return;
    }
    start(context, _desk, Doc.transfer);
  }

  // ── The page ───────────────────────────────────────────────

  @override
  Widget build(BuildContext context) => ListenableBuilder(
    listenable: _lists,
    builder: (context, _) {
      final rows = _transfers ?? const [];
      return Scaffold(
        appBar: AppBar(title: Text(tr('Stock Locations'))),
        floatingActionButton: _lists.ships && !_desk.stage.readOnly
            ? FloatingActionButton.extended(
                onPressed: _ship,
                icon: const Icon(Icons.local_shipping_outlined),
                label: Text(tr('New transfer')),
              )
            : null,
        body: LongPage(
          refresh: _load,
          head: [
            if (_said case final said?) Notice(said.text, tone: said.tone),
            if (_lists.known && !_lists.enabled)
              Notice(
                tr('Stock locations are switched off for this company. What is recorded stays as it is.'),
                tone: Tone.warn,
              ),
            if (!_lists.known) _lists.failed ? Retry(_lists.ask) : const Waiting() else _locations(),
            if (_lists.known && _lists.moves) ...[
              Titled(tr('Transfers'), icon: Icons.local_shipping_outlined),
              Choices(
                _states,
                now: _state,
                inset: 0,
                label: (state) => state.isEmpty ? tr('All') : moveState(state),
                choose: _choose,
              ),
              if (_failed)
                Retry(_ask, text: unread(_desk))
              else if (_transfers == null)
                const Waiting()
              else if (_old case final old? when !_asking)
                OldLine(old, _ask),
              if (_transfers != null && rows.isEmpty)
                Nothing(tr('No transfers here.'), icon: Icons.local_shipping_outlined),
            ],
          ],
          count: rows.length + (_lists.most > 0 && rows.length >= _lists.most ? 1 : 0),
          line: (n) => n == rows.length
              ? Padding(
                  padding: const EdgeInsets.all(16),
                  child: Text(tr('The newest %(count)s transfers are shown.', {'count': _lists.most})),
                )
              : _transfer(rows[n]),
        ),
      );
    },
  );

  Widget _locations() => Section(
    title: tr('Locations'),
    icon: Icons.warehouse_outlined,
    end: _lists.manages && !_desk.stage.readOnly
        ? TextButton.icon(
            onPressed: _saving ? null : _name,
            icon: const Icon(Icons.add),
            label: Text(tr('Add location')),
          )
        : null,
    children: [
      if (_saving) LinearProgressIndicator(semanticsLabel: tr('Loading…')),
      if (_lists.locations.isEmpty) ListTile(title: Text(tr('No locations yet.'))),
      for (final one in _lists.locations)
        Line(
          one.name,
          icon: one.active ? Icons.place_outlined : Icons.location_off_outlined,
          about: [
            if (one.starting) tr('Starting location'),
            if (one.usual) tr('Default for new bills'),
            if (!one.active) tr('Inactive'),
          ].join(' · '),
          figure: piecesText(one.pieces),
          below: [
            if (one.leaving > 0) '${tr('Leaving')} ${grouped(one.leaving)}',
            if (one.arriving > 0) '${tr('Arriving')} ${grouped(one.arriving)}',
          ].join(' · '),
          belowTone: Tone.warn,
          tap: _lists.manages && !_desk.stage.readOnly && !_saving ? () => _manage(one) : null,
        ),
    ],
  );

  Widget _transfer(Json row) {
    final theme = Theme.of(context), mixed = mixedOf(row);
    return ListTile(
      leading: Stamp(Icons.local_shipping_outlined, tone: moveTone(row['status'])),
      title: Text(wayOf(row)),
      subtitle: Text(
        [
          ltr('${row['transfer_no']}'),
          if (dayIn(row['ship_date']) case final day?) fullDay(day),
          if (mixed.isEmpty) moveState(row['status']),
          for (final (state, count) in mixed) '${moveState(state)}: ${grouped(count)}',
        ].join(' · '),
      ),
      trailing: Text(piecesText(units(row['pieces'])), style: theme.textTheme.bodyLarge),
      onTap: () => openDocument(context, _desk, Doc.transfer, units(row['id'])),
    );
  }
}

/// A location's name.
class _NameDialog extends StatefulWidget {
  const _NameDialog(this.name, {required this.most});

  final String name;
  final int most;

  @override
  State<_NameDialog> createState() => _NameDialogState();
}

class _NameDialogState extends State<_NameDialog> {
  late final _name = TextEditingController(text: widget.name);
  bool _missing = false;

  @override
  void dispose() {
    _name.dispose();
    super.dispose();
  }

  void _done() {
    final name = _name.text.trim();
    name.isEmpty ? setState(() => _missing = true) : Navigator.of(context).pop(name);
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    scrollable: true, // the keyboard leaves little room
    title: Text(widget.name.isEmpty ? tr('New location') : tr('Rename')),
    content: NoteBox(
      text: _name,
      changed: (_) => setState(() => _missing = false),
      label: tr('Location'),
      icon: Icons.place_outlined,
      most: widget.most,
      problem: _missing ? tr('Enter a location name.') : null,
    ),
    actions: [
      Answers(
        yes: FilledButton.icon(
          style: savesStyle,
          onPressed: _done,
          icon: const Icon(Icons.check),
          label: Text(tr('Save')),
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
