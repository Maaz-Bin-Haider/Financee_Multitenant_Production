import 'package:material_ui/material_ui.dart';

import '../amounts.dart';
import '../api.dart';
import '../desk.dart';
import '../figures.dart' show rowsOf;
import '../language.dart';
import '../matcher.dart';
import '../unsaved.dart';
import 'entry_parts.dart';
import 'parts.dart';
import 'places.dart';

/// The documents of one kind, the latest first: twenty, and twenty more as
/// often as asked, or all of some days.
class HistoryPage extends StatefulWidget {
  const HistoryPage({super.key, required this.desk, required this.doc});

  final Desk desk;
  final Doc doc;

  @override
  State<HistoryPage> createState() => _HistoryPageState();
}

class _HistoryPageState extends State<HistoryPage> {
  static const _page = 20; // financee/history.py

  List<Entry<Json>> _rows = const [];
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
        _doc.history,
        query: {
          if (days != null) ...{'from': isoDay(days.start), 'to': isoDay(days.end)} else if (skip > 0) 'skip': '$skip',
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
          for (final row in rowsOf(list)) Entry(row, '${row[_doc.party] ?? ''}', also: ['#${row[_doc.number]}']),
        ];
        _rows = skip == 0 ? rows : [..._rows, ...rows];
        _more = days == null && rows.length == _page;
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
    final rows = _typed.trim().isEmpty ? _rows : find(_rows, _typed), words = wordsOf(_typed);
    final making = Making.values.where((one) => one.key == _doc.key).firstOrNull;
    return Scaffold(
      appBar: AppBar(title: Text(_doc.past.now)),
      floatingActionButton: making == null || !widget.desk.mayAdd(_doc)
          ? null
          : FloatingActionButton.extended(
              onPressed: () => startNew(context, widget.desk, making),
              icon: const Icon(Icons.add),
              label: Text(_doc.fresh.now),
            ),
      body: LongPage(
        refresh: _load,
        head: [
          FindBox(tr('Search this list…'), (text) => setState(() => _typed = text)),
          DaysBox(days: _days, today: widget.desk.stage.today, choose: _choose),
          if (_failed) Retry(() => _ask(_rows.length)),
          if (_asking && _rows.isEmpty) const Waiting(),
          if (!_asking && !_failed && rows.isEmpty)
            Nothing(
              _none.isEmpty ? tr('No matches. Try a name, serial or document number.') : _none,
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
    final number = units(row[_doc.number]), day = dayIn(row['invoice_date']), theme = Theme.of(context);
    return ListTile(
      title: Marked('${row[_doc.party] ?? ''}', words),
      subtitle: Text([ltr('#$number'), if (day != null) fullDay(day)].join(' · ')),
      trailing: Text(
        ltr(exact(amount(row['total_amount']))),
        style: theme.textTheme.bodyLarge?.copyWith(fontFeatures: const [FontFeature.tabularFigures()]),
      ),
      onTap: () => openDocument(context, widget.desk, _doc, number),
    );
  }
}
