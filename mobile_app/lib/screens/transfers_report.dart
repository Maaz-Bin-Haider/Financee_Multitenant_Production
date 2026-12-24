import 'package:material_ui/material_ui.dart';

import '../amounts.dart';
import '../api.dart';
import '../desk.dart';
import '../figures.dart' show rowsOf;
import '../language.dart';
import '../stock_reports.dart' show moveOf;
import '../transfers.dart' show moveState, moveTone, wayOf;
import '../transfers_report.dart';
import '../typed.dart' show latin;
import '../unsaved.dart';
import 'asking.dart';
import 'files.dart';
import 'parts.dart';
import 'period.dart';
import 'places.dart';
import 'stock_reports.dart' show serialLedger;

/// The Stock Transfers report: which pieces went where, and which of them did
/// not arrive yet.
class TransfersReportPage extends StatefulWidget {
  const TransfersReportPage({super.key, required this.desk});

  final Desk desk;

  @override
  State<TransfersReportPage> createState() => _TransfersReportPageState();
}

class _TransfersReportPageState extends State<TransfersReportPage> with Asking {
  @override
  Desk get desk => widget.desk;

  // The days it opens with, as the website's page has them; and what else is
  // asked for.
  late DateTimeRange _days;
  Json? _page;
  bool _failed = false;
  String _place = '';
  String _state = '';
  String _typed = '';
  TransfersTold? _told;

  @override
  void initState() {
    super.initState();
    _open();
  }

  /// What the website writes into its page: the locations and the days.
  Future<void> _open() async {
    setState(() => _failed = false);
    void take(Answer answer) {
      if (!mounted || !answer.done) return;
      final first = _page == null;
      setState(() => _page = answer.body);
      if (!first) return; // the days may have been chosen meanwhile
      _days = DateTimeRange(
        start: DateTime.parse('${answer.body['start']}'),
        end: DateTime.parse('${answer.body['end']}'),
      );
      load();
    }

    try {
      take(await desk.session.ask('/mobile/api/screen/stock_transfers/', early: take));
    } on NoAnswer {
      // Told on the page.
    }
    if (mounted && _page == null) setState(() => _failed = true);
  }

  List<(String, String)> get _places => [
    ('', tr('All locations')),
    for (final one in rowsOf(_page?['locations'])) ('${one['id']}', '${one['name']}'),
  ];

  @override
  void load() {
    if (_page == null) return;
    final serial = latin(_typed.trim());
    final asked = [
      if (_place.isNotEmpty) (tr('Location'), _places.firstWhere((one) => one.$1 == _place).$2),
      if (_state.isNotEmpty) (tr('Status'), moveState(_state)),
      if (serial.isNotEmpty) (tr('Serial'), serial),
    ];
    hear(
      (until, early) => desk.session.ask(
        '/stock-locations/reports/transfers/',
        query: {
          'from': isoDay(_days.start),
          'to': isoDay(_days.end),
          'location': _place,
          'state': _state,
          'serial': serial,
        },
        until: until,
        early: early,
      ),
      (answer) {
        if (!answer.flag('ok') || answer.body['rows'] is! List) return false;
        _told = TransfersTold(body: answer.body, asked: asked, today: desk.stage.today, ticket: answer.ticket);
        return true;
      },
    );
  }

  void _change(void Function() change) {
    change();
    _told = null;
    load();
  }

  @override
  Widget build(BuildContext context) {
    final told = _told, page = _page, rows = told?.rows ?? const <Json>[], title = tr('Stock Transfers');
    return Scaffold(
      appBar: AppBar(
        title: Text(title),
        actions: [
          if (told != null && rows.isNotEmpty)
            FilesButton(desk, title: title, ticket: told.ticket, files: told.files()),
        ],
      ),
      body: LongPage(
        refresh: () async => load(),
        head: [
          if (_failed) Retry(_open, text: unread(desk)),
          if (page == null && !_failed) const Waiting(),
          if (page != null) ...[
            PeriodBox(
              days: _days,
              today: desk.stage.today,
              choose: (days) => _change(() => _days = days ?? Period.year.of(desk.stage.today)),
            ),
            if (_places.length > 2)
              Choices<(String, String)>(
                _places,
                now: _places.firstWhere((one) => one.$1 == _place),
                inset: 0,
                label: (one) => one.$2,
                choose: (one) => _change(() => _place = one.$1),
              ),
            Choices<String>(
              ['', for (final one in page['states'] as List? ?? const []) '$one'],
              now: _state,
              inset: 0,
              label: (state) => state.isEmpty ? tr('All statuses') : moveState(state),
              choose: (state) => _change(() => _state = state),
            ),
            FindBox(tr('Serial'), (text) {
              _typed = text;
              load();
            }),
            ?trouble,
            if (asking && told == null) const Waiting(),
            if (told != null && rows.isEmpty && why == null)
              Nothing(tr('No records found'), icon: Icons.local_shipping_outlined),
            if (told != null && rows.isNotEmpty)
              Sums(
                [for (final (name, count) in told.counts) (name, ltr(grouped(count)))],
                tones: {if (units(told.totals['in_shipping']) > 0) tr('In shipping'): Tone.warn},
              ),
            if (told?.more case final all?)
              Notice(
                tr(
                  'The first %(shown)s of %(total)s pieces are shown. Narrow the dates or the filters to see the rest.',
                  {'shown': grouped(rows.length), 'total': grouped(all)},
                ),
                tone: Tone.warn,
              ),
          ],
        ],
        count: rows.length,
        line: (n) => _line(rows[n]),
      ),
    );
  }

  Widget _line(Json row) {
    final serial = '${row['serial'] ?? ''}', days = row['days'], today = desk.stage.today;
    final number = units(row['transfer_id']), moving = row['state'] == 'in_shipping';
    return Line(
      apart('${row['item_name'] ?? ''}'),
      about: [
        ltr(serial),
        [
          ltr('${row['transfer_no'] ?? ''}'),
          wayOf(row),
          if (dayIn(row['ship_date']) case final day?) nearDay(day, today),
        ].join(' · '),
      ].join('\n'),
      figure: moveOf(row),
      tone: moveTone(row['state']),
      below: moving && days != null
          ? counted(units(days), const Phrase('1 day on its way'), const Phrase('%(n)s days on its way'))
          : switch (dayIn(row['received_on'])) {
              final day? => nearDay(day, today),
              null => null,
            },
      tap: desk.maySee(Doc.transfer)
          ? () => openDocument(context, desk, Doc.transfer, number)
          : serialLedger(context, desk, serial),
    );
  }
}
