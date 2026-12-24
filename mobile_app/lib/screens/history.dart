import 'package:material_ui/material_ui.dart';

import '../amounts.dart';
import '../api.dart';
import '../deals.dart' show piecesText;
import '../desk.dart';
import '../drafts.dart';
import '../figures.dart' show rowsOf;
import '../language.dart';
import '../matcher.dart';
import '../phone.dart' show Format;
import '../unsaved.dart';
import '../vouchers.dart';
import 'asking.dart' show unread;
import 'entering.dart' show numbered, start;
import 'entry_parts.dart';
import 'files.dart';
import 'opening_stock.dart' show stockLeft;
import 'parts.dart';
import 'pending.dart' show daysText;
import 'places.dart';
import 'tiles.dart' show OldLine;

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

  /// When the list is from, where it is not from the server just now.
  DateTime? _old;

  /// For the PDF of a list that has one.
  String? _ticket;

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
    void take(Answer? answer) {
      if (!mounted || asking != _asked) return;
      setState(() {
        if (_doc.rows == null ? answer?.json : answer?.body[_doc.rows] case final List<dynamic> list) {
          final rows = [
            for (final row in rowsOf(list))
              // Only what still holds something can be invoiced.
              if (_doc != Doc.confirm || units(row['reserved_units']) > 0)
                Entry(row, whom(_doc.namesIn(row)), also: ['#${row[_doc.number]}']),
          ];
          _ticket = answer!.ticket;
          _rows = skip == 0 ? rows : [..._rows, ...rows];
          _more = days == null && !_doc.whole && _doc.days == null && rows.length == _page;
          _none = '';
          _old = answer.at;
        } else if (answer != null && answer.code == 200 && answer.message.isNotEmpty) {
          _rows = const [];
          _more = false;
          _none = answer.message;
          _old = null;
        } else {
          _failed = true;
        }
      });
    }

    Answer? answer;
    try {
      answer = await widget.desk.session.ask(
        days == null ? _doc.history : _doc.days ?? _doc.history,
        send: _doc.rows == null ? null : const {},
        query: {
          if (_doc.whole)
            ...const {}
          else if (days != null) ...{
            'from': isoDay(days.start),
            'to': isoDay(days.end),
          } else if (skip > 0)
            'skip': '$skip',
        },
        early: skip == 0 ? take : null, // more of them come under what is there, once
      );
    } on NoAnswer {
      // Told below.
    }
    if (!mounted || asking != _asked) return;
    _asking = false;
    take(answer);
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
      appBar: AppBar(
        title: FittedBox(fit: BoxFit.scaleDown, child: Text(_doc.past.now)),
        actions: [if (_shown.isNotEmpty) ..._files()],
      ),
      floatingActionButton: _doc != Doc.confirm && widget.desk.mayAdd(_doc)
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
          if (_failed)
            Retry(() => _ask(_rows.length), text: unread(widget.desk))
          else if (_old case final old? when !_asking)
            OldLine(old, _load),
          if (_asking && _rows.isEmpty) const Waiting(),
          if (!_asking && !_failed && rows.isEmpty)
            Nothing(
              _none.isNotEmpty
                  ? _none
                  : _rows.isNotEmpty || !_doc.whole
                  ? tr('No entries match this query.')
                  : switch (_doc) {
                      Doc.openingStock => tr('No opening stock loaded yet.'),
                      Doc.confirm => tr('No draft has anything still reserved.'),
                      _ => tr('Nothing here yet.'),
                    },
              icon: Icons.receipt_long_outlined,
            ),
        ],
        count: rows.isEmpty ? 0 : rows.length + (_more && _typed.trim().isEmpty ? 1 : 0),
        line: (n) => n == rows.length ? _older() : _line(rows[n].record, words),
      ),
    );
  }

  /// The drafts and their returns can go out as a list: all of those shown, not
  /// only the ones found in it.
  List<Widget> _files() {
    if (_doc != Doc.draft && _doc != Doc.draftReturn) return const [];
    final days = _days;
    final list = draftList(_doc, [
      for (final one in _shown) one.record,
    ], days == null ? null : (from: isoDay(days.start), to: isoDay(days.end)));
    return [
      FilesButton(
        widget.desk,
        title: _doc.past.now,
        ticket: _ticket,
        files: [FileOffer(format: Format.pdf, needs: 'pdf_export.documents', name: list.name, document: list.document)],
      ),
    ];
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
          if (_doc == Doc.draft) draftState(row['status_label'] ?? row['status']),
          if (units(row['reserved_units']) case final held when held > 0) tr('%(n)s held', {'n': piecesText(held)}),
          if (_doc == Doc.confirm) daysText(units(row['days_outstanding'])),
          if (_doc == Doc.draftReturn) numbered(Doc.draft, units(row['draft_invoice_id'])),
        ].join(' · '),
        style: _doc == Doc.confirm && units(row['days_outstanding']) >= 30
            ? TextStyle(color: theme.colorScheme.ink(Tone.warn))
            : null,
      ),
      trailing: Text(
        // What is held without a price makes the rest no total.
        units(row['unpriced_lines']) > 0 ? '—' : ltr(exact(amount(row[_doc.amount]))),
        style: theme.textTheme.bodyLarge?.copyWith(
          fontFeatures: const [FontFeature.tabularFigures()],
          color: theme.colorScheme.ink(_doc.tone),
        ),
      ),
      onTap: () => openDocument(context, widget.desk, _doc, number),
    );
  }
}
