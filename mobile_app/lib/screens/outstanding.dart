import 'package:material_ui/material_ui.dart';

import '../amounts.dart';
import '../api.dart';
import '../desk.dart';
import '../figures.dart' show rowsOf;
import '../language.dart';
import '../matcher.dart';
import '../typed.dart' show latin;
import '../unsaved.dart';
import 'allocation.dart';
import 'asking.dart';
import 'parts.dart';
import 'places.dart';

/// Which invoices and bills are settled, and which wait for money: the
/// Allocations of the website's Invoices & Bills.
class OutstandingPage extends StatefulWidget {
  const OutstandingPage({super.key, required this.desk});

  final Desk desk;

  @override
  State<OutstandingPage> createState() => _OutstandingPageState();
}

class _OutstandingPageState extends State<OutstandingPage> with Asking {
  static const _states = ['outstanding', 'open', 'partial', 'settled', 'returned', 'unverified', 'all'];

  @override
  Desk get desk => widget.desk;

  /// Sales invoices or purchase bills: null until the server says which of the
  /// two this person may see.
  Doc? _kind;
  List<Doc> _kinds = const [];
  String _state = _states.first;
  String _typed = '';

  List<Json>? _rows;
  int? _next;

  /// Asking for more of the same, under what is there.
  bool _more = false;

  @override
  void initState() {
    super.initState();
    load();
  }

  @override
  void load() => _ask(1);

  void _ask(int page) {
    _more = page > 1;
    final query = latin(_typed.trim());
    hear(
      (until) => desk.session.ask(
        '/invoice-allocations/',
        query: {
          'kind': ?_kind?.name,
          'status': _state,
          if (query.isNotEmpty) 'q': query,
          if (page > 1) 'page': '$page',
        },
        until: until,
      ),
      (answer) {
        if (!answer.done || answer.body['rows'] is! List) return false;
        _rows = [if (page > 1) ...?_rows, ...rowsOf(answer.body['rows'])];
        _next = answer.body['next_page'] == null ? null : units(answer.body['next_page']);
        _kind = Doc.of('${answer.body['kind']}');
        _kinds = [for (final one in answer.body['kinds'] as List? ?? const []) ?Doc.of('$one')];
        return true;
      },
    );
  }

  /// Another question: nothing of the last answer stays under it.
  void _change(void Function() change) {
    change();
    _rows = null;
    load();
  }

  @override
  Widget build(BuildContext context) {
    final rows = _rows, words = wordsOf(_typed);
    return Scaffold(
      appBar: AppBar(title: Text(tr('Allocations'))),
      body: LongPage(
        refresh: () async => load(),
        head: [
          if (_kinds.length > 1)
            Choices<Doc>(
              _kinds,
              now: _kind ?? _kinds.first,
              inset: 0,
              label: (kind) => kind == Doc.sale ? tr('Sales Invoices') : tr('Purchase Bills'),
              choose: (kind) => _change(() => _kind = kind),
            ),
          FindBox(tr('Party name or document number'), (text) {
            _typed = text;
            load();
          }),
          Choices<String>(
            _states,
            now: _state,
            inset: 0,
            label: (state) => switch (state) {
              'outstanding' => tr('Outstanding'),
              'all' => tr('All statuses'),
              _ => allocationStatus(state),
            },
            choose: (state) => _change(() => _state = state),
          ),
          if (why case final why? when !_more) Retry(load, text: why.isEmpty ? null : why),
          if (asking && rows == null) const Waiting(),
          if (rows != null && rows.isEmpty && why == null) Nothing(tr('No matching documents.'), icon: Icons.rule),
          if (rows != null && rows.isNotEmpty)
            Text(
              tr('Party balances also include opening balances, unapplied vouchers, and other adjustments.'),
              style: Theme.of(context).textTheme.bodySmall,
            ),
        ],
        count: rows == null ? 0 : rows.length + (_next == null ? 0 : 1),
        line: (n) => n < rows!.length ? _line(rows[n], words) : _older(),
      ),
    );
  }

  Widget _older() => asking && _more
      ? const Waiting()
      : _more && why != null
      ? Padding(padding: const EdgeInsets.all(16), child: Retry(() => _ask(_next!)))
      : MoreLine(tr('Show older'), () => setState(() => _ask(_next!)), down: true);

  Widget _line(Json row, List<String> words) {
    final kind = _kind ?? Doc.sale, theme = Theme.of(context), number = units(row['id']);
    final verified = row['verified'] == true, due = amount(row['due']);
    return ListTile(
      title: Marked('${row['party'] ?? '—'}', words),
      subtitle: Text(
        [
          ltr('#$number'),
          if (dayIn(row['date']) case final day?) nearDay(day, desk.stage.today),
          beside(tr('Total'), ltr(exact(amount(row['total'])))),
          if (amount(row['returned']) != 0) beside(tr('Returns'), ltr(exact(amount(row['returned'])))),
          if (verified && amount(row['applied']) != 0) beside(tr('Applied'), ltr(exact(amount(row['applied'])))),
        ].join(' · '),
      ),
      trailing: Column(
        mainAxisAlignment: MainAxisAlignment.center,
        crossAxisAlignment: CrossAxisAlignment.end,
        children: [
          Text(
            verified ? ltr(exact(due)) : '—',
            style: theme.textTheme.bodyLarge?.copyWith(
              fontFeatures: const [FontFeature.tabularFigures()],
              color: verified && due != 0 ? theme.colorScheme.ink(kind == Doc.sale ? Tone.good : Tone.bad) : null,
            ),
          ),
          Text(allocationStatus('${row['status_key'] ?? ''}'), style: theme.textTheme.bodySmall),
        ],
      ),
      onTap: () => openPage(context, AllocationPage(desk: desk, doc: kind, number: number)),
    );
  }
}

/// The website's words of this page for how far one is settled.
String allocationStatus(String status) => switch (status) {
  'open' => tr('Not settled'),
  'partial' => tr('Partially settled'),
  'settled' => tr('Settled'),
  'returned' => tr('Returned'),
  'unverified' => tr('Unverified'),
  _ => status,
};
