import 'package:material_ui/material_ui.dart';

import '../amounts.dart';
import '../api.dart';
import '../desk.dart';
import '../figures.dart' show rowsOf;
import '../language.dart';
import '../matcher.dart';
import '../unsaved.dart';
import '../vouchers.dart';
import 'entering.dart' show start;
import 'entry_parts.dart';
import 'opening_stock.dart' show stockLeft;
import 'parts.dart';
import 'places.dart';

/// The documents of one kind, the latest first: twenty, and twenty more as
/// often as asked, or all of some days.
class HistoryPage extends StatefulWidget {
  const HistoryPage({super.key, required this.desk, required this.doc, this.head = const []});

  final Desk desk;
  final Doc doc;

  /// What stands above the list.
  final List<Widget> head;

  @override
  State<HistoryPage> createState() => _HistoryPageState();
}

class _HistoryPageState extends State<HistoryPage> {
  static const _page = 20; // financee/history.py

  List<Entry<Json>> _rows = const [];

  /// Those of the chosen days, where the list comes whole.
  List<Entry<Json>> get _shown => switch (_days) {
    DateTimeRange(:final start, :final end) when _doc.whole => [
      for (final row in _rows)
        if ('${row.record[_doc.dated]}' case final day
            when day.compareTo(isoDay(start)) >= 0 && day.compareTo(isoDay(end)) <= 0)
          row,
    ],
    _ => _rows,
  };
  String _typed = '';
  DateTimeRange? _days;
  bool _asking = false;
  bool _failed = false;
  bool _more = false;

  /// The website's own words for an empty list.
  String _none = '';
  int _asked = 0;

  Doc get _doc => widget.doc;

  @override
  void initState() {
    super.initState();
    widget.desk.addListener(_load);
    _load();
  }

  @override
  void dispose() {
    widget.desk.removeListener(_load);
    super.dispose();
  }

  Future<void> _load() => _ask(0);

  Future<void> _ask(int skip) async {
    final asking = ++_asked, days = _days;
    setState(() {
      _asking = true;
      _failed = false;
    });
    Answer? answer;
    try {
      answer = await widget.desk.session.ask(
        days == null ? _doc.history : _doc.days ?? _doc.history,
        query: {
          if (_doc.whole)
            ...const {}
          else if (days != null) ...{
            'from': isoDay(days.start),
            'to': isoDay(days.end),
          } else if (skip > 0)
            'skip': '$skip',
        },
      );
    } on NoAnswer {
      // Told below.
    }
    if (!mounted || asking != _asked) return;
    setState(() {
      _asking = false;
      if (answer?.json case final List<dynamic> list) {
        final rows = [
          for (final row in rowsOf(list)) Entry(row, whom(_doc.namesIn(row)), also: ['#${row[_doc.number]}']),
        ];
        _rows = skip == 0 ? rows : [..._rows, ...rows];
        _more = days == null && !_doc.whole && _doc.days == null && rows.length == _page;
        _none = '';
      } else if (answer != null && answer.code == 200 && answer.message.isNotEmpty) {
        _rows = const [];
        _more = false;
        _none = answer.message;
      } else {
        _failed = true;
      }
    });
  }

  void _choose(DateTimeRange? days) {
    _days = days;
    _rows = const [];
    _load();
  }

  @override
  Widget build(BuildContext context) {
    final shown = _shown, words = wordsOf(_typed);
    final rows = _typed.trim().isEmpty ? shown : find(shown, _typed);
    return Scaffold(
      appBar: AppBar(title: Text(_doc.past.now)),
      floatingActionButton: widget.desk.mayAdd(_doc)
          ? FloatingActionButton.extended(
              onPressed: () => start(context, widget.desk, _doc),
              icon: const Icon(Icons.add),
              label: Text(_doc.fresh.now),
            )
          : null,
      body: LongPage(
        refresh: _load,
        head: [
          ...widget.head,
          FindBox(tr('Search this list…'), (text) => setState(() => _typed = text)),
          DaysBox(days: _days, today: widget.desk.stage.today, choose: _choose),
          if (_failed) Retry(() => _ask(_rows.length)),
          if (_asking && _rows.isEmpty) const Waiting(),
          if (!_asking && !_failed && rows.isEmpty)
            Nothing(
              _none.isNotEmpty
                  ? _none
                  : _doc.whole && _rows.isEmpty
                  ? tr('No opening stock loaded yet.')
                  : tr('No entries match this query.'),
              icon: Icons.receipt_long_outlined,
            ),
        ],
        count: rows.isEmpty ? 0 : rows.length + (_more && _typed.trim().isEmpty ? 1 : 0),
        line: (n) => n == rows.length ? _older() : _line(rows[n].record, words),
      ),
    );
  }

  Widget _older() => _asking ? const Waiting() : MoreLine(tr('Show older'), () => _ask(_rows.length), down: true);

  Widget _line(Json row, List<String> words) {
    final number = units(row[_doc.number]), day = dayIn(row[_doc.dated]), theme = Theme.of(context);
    final party = whom(_doc.namesIn(row)); // opening stock may have none
    return ListTile(
      title: party.isEmpty ? Text(_doc.named.now) : Marked(party, words),
      subtitle: Text(
        [
          ltr('#$number'),
          if (day != null) fullDay(day),
          if (row['unit_count'] != null) stockLeft(units(row['in_stock_count']), units(row['unit_count'])),
        ].join(' · '),
      ),
      trailing: Text(
        ltr(exact(amount(row[_doc.amount]))),
        style: theme.textTheme.bodyLarge?.copyWith(
          fontFeatures: const [FontFeature.tabularFigures()],
          color: theme.colorScheme.ink(_doc.tone),
        ),
      ),
      onTap: () => openDocument(context, widget.desk, _doc, number),
    );
  }
}
