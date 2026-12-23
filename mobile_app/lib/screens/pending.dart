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
import '../unsaved.dart' show Doc;
import 'entry_parts.dart' show DaysBox;
import 'files.dart';
import 'parts.dart';
import 'places.dart' show openDocument;

/// Everything that is held on drafts, the oldest first: what the website's
/// Pending Drafts report says.
class PendingPage extends StatefulWidget {
  const PendingPage({super.key, required this.desk});

  final Desk desk;

  @override
  State<PendingPage> createState() => _PendingPageState();
}

class _PendingPageState extends State<PendingPage> {
  Desk get _desk => widget.desk;

  DateTimeRange? _days;
  String _typed = '';

  /// The answer, its ticket, and the days it is of.
  ({Json body, String? ticket, DateTimeRange? days})? _told;
  bool _asking = false;
  String? _why;
  int _asked = 0;

  @override
  void initState() {
    super.initState();
    _desk.addListener(_load);
    _load();
  }

  @override
  void dispose() {
    _desk.removeListener(_load);
    super.dispose();
  }

  Future<void> _load() async {
    final asking = ++_asked, days = _days;
    setState(() {
      _asking = true;
      _why = null;
    });
    Answer? answer;
    try {
      answer = await _desk.session.ask(
        '/draft/pending/',
        send: {
          if (days != null) ...{'start_date': isoDay(days.start), 'end_date': isoDay(days.end)},
        },
      );
    } on NoAnswer {
      // Told below.
    }
    if (!mounted || asking != _asked) return;
    setState(() {
      _asking = false;
      if (answer != null && answer.code == 200 && answer.body['rows'] is List) {
        _told = (body: answer.body, ticket: answer.ticket, days: days);
      } else {
        _why = answer?.message ?? '';
      }
    });
  }

  void _choose(DateTimeRange? days) {
    _days = days;
    _told = null;
    _load();
  }

  @override
  Widget build(BuildContext context) {
    final told = _told, words = wordsOf(_typed);
    final all = [
      for (final row in rowsOf(told?.body['rows']))
        Entry(row, '${row['customer'] ?? ''}', also: ['#${row['draft_invoice_id']}']),
    ];
    final rows = _typed.trim().isEmpty ? all : find(all, _typed);
    return Scaffold(
      appBar: AppBar(
        title: Text(tr('Pending Drafts')),
        actions: [
          if (told != null && all.isNotEmpty)
            FilesButton(
              _desk,
              title: tr('Pending Drafts'),
              ticket: told.ticket,
              files: pendingFiles(told.body, _span(told.days)),
            ),
        ],
      ),
      body: LongPage(
        refresh: _load,
        head: [
          DaysBox(days: _days, today: _desk.stage.today, choose: _choose),
          if (_why case final why?) Retry(_load, text: why.isEmpty ? null : why),
          if (_asking && told == null) const Waiting(),
          if (told != null && all.isEmpty)
            Nothing(tr('No draft has serials reserved for this range.'), icon: Icons.pending_actions),
          if (told != null && all.isNotEmpty) ...[
            ..._summary(told.body['summary']),
            FindBox(tr('Search this list…'), (text) => setState(() => _typed = text)),
            if (rows.isEmpty) Nothing(tr('No entries match this query.'), icon: Icons.search_off),
          ],
        ],
        count: rows.length,
        line: (n) => _line(rows[n].record, words),
      ),
    );
  }

  static ({String from, String to})? _span(DateTimeRange? days) =>
      days == null ? null : (from: isoDay(days.start), to: isoDay(days.end));

  List<Widget> _summary(Object? said) {
    final Json summary = said is Json ? said : const {};
    final unpriced = units(summary['unpriced_units']), aged = units(summary['aged_drafts']);
    return [
      Facts(tr('Summary'), icon: Icons.summarize_outlined, [
        (tr('Drafts still open'), grouped(units(summary['draft_count']))),
        (tr('Customers'), grouped(units(summary['customer_count']))),
        (tr('Pieces held'), grouped(units(summary['reserved_units']))),
        (tr('Indicative value'), ltr('${signOf(_desk.stage.currency)} ${exact(amount(summary['indicative_value']))}')),
      ]),
      if (unpriced > 0) Notice(withoutRate(unpriced), tone: Tone.warn),
      if (aged > 0)
        Notice(
          tr(
            (aged == 1
                    ? const Phrase('1 draft has held stock for %(days)s days or more.')
                    : const Phrase('%(n)s drafts have held stock for %(days)s days or more.'))
                .english,
            {'n': grouped(aged), 'days': units(summary['age_warning_days'])},
          ),
          tone: Tone.warn,
        ),
    ];
  }

  Widget _line(Json row, List<String> words) {
    final number = units(row['draft_invoice_id']), days = units(row['days_outstanding']), theme = Theme.of(context);
    final unpriced = units(row['unpriced_units']), held = units(row['reserved_units']);
    return ListTile(
      title: Marked('${row['customer'] ?? ''}', words),
      subtitle: Text(
        [
          ltr('#$number'),
          if (dayIn(row['draft_date']) case final day?) fullDay(day),
          piecesText(held),
          daysText(days),
        ].join(' · '),
        style: row['is_aged'] == true ? TextStyle(color: theme.colorScheme.ink(Tone.warn)) : null,
      ),
      trailing: Text(
        unpriced == held ? '—' : ltr(exact(amount(row['indicative_value']))),
        style: theme.textTheme.bodyLarge?.copyWith(fontFeatures: const [FontFeature.tabularFigures()]),
      ),
      onTap: _desk.maySee(Doc.draft) ? () => openDocument(context, _desk, Doc.draft, number) : null,
    );
  }
}

/// How long something is held.
String daysText(int days) => counted(days, const Phrase('1 day'), const Phrase('%(n)s days'));

/// The report as the website gives it out: a PDF, and a list for Excel.
List<FileOffer> pendingFiles(Json report, ({String from, String to})? days) => [
  FileOffer(
    format: Format.pdf,
    needs: 'pdf_export.reports',
    name: 'Pending_Drafts.pdf',
    document: {
      'filename': 'Pending_Drafts.pdf',
      'made': [
        'DraftReports',
        'pendingPdfOptions',
        [
          report,
          {
            'context': days == null
                ? tr('All open drafts')
                : '${tr('%(value0)s to ', {'value0': printedDay(days.from)})}${printedDay(days.to)}',
          },
        ],
      ],
    },
  ),
  FileOffer(
    format: Format.csv,
    needs: 'excel_export',
    name: 'pending-drafts.csv',
    document: {
      'filename': 'pending-drafts.csv',
      'made': [
        'DraftReports',
        'pendingCsv',
        [report],
      ],
    },
  ),
];
