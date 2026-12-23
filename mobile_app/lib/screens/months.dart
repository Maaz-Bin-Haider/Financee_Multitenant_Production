import 'package:material_ui/material_ui.dart';

import '../amounts.dart';
import '../desk.dart';
import '../language.dart';
import '../months.dart';
import '../unsaved.dart' show NoWord, NotSaved, Outcome, Question, Saved;
import 'asking.dart';
import 'entry_parts.dart';
import 'files.dart';
import 'parts.dart';
import 'places.dart' show Place, showSheet;

/// Moves the profit of a finished month into Retained Earnings, and back.
class MonthsPage extends StatefulWidget {
  const MonthsPage({super.key, required this.desk});

  final Desk desk;

  @override
  State<MonthsPage> createState() => _MonthsPageState();
}

class _MonthsPageState extends State<MonthsPage> with Asking {
  @override
  Desk get desk => widget.desk;
  late final _errand = Errand(desk, 'month_close', told: _told);
  Months? _found;
  Said? _said;

  /// What to say once the one on its way is done.
  String _done = '';

  bool get _mayChange => desk.stage.may('can_close_period') && !desk.stage.readOnly;

  @override
  void initState() {
    super.initState();
    load();
  }

  @override
  void dispose() {
    _errand.dispose();
    super.dispose();
  }

  @override
  void load() {
    hear((until) => desk.session.ask('/month-close/api/overview/', until: until), (answer) {
      final found = Months.of(answer);
      if (found == null) return false;
      _found = found;
      return true;
    });
  }

  void _told(Outcome outcome) {
    setState(
      () => _said = switch (outcome) {
        Saved() => (text: _done, tone: Tone.good),
        NotSaved(:final message) || Question(:final message) => (text: message, tone: Tone.bad),
        NoWord() => _said,
      },
    );
    toTop(context);
  }

  Future<void> _send(String way, Month month, String done) async {
    _done = done;
    setState(() => _said = null);
    await _errand.run('/month-close/api/$way/', month.named);
  }

  Future<void> _close(Month month) async {
    final name = fullMonth(month.first);
    final yes = await sure(
      context,
      tr('Close %(value0)s?', {'value0': name}),
      [
        '${tr('Profit')}: ${ltr(exact(month.profit))}',
        tr(
          "This moves the month's profit into Retained Earnings. No cash is moved, and your Net Position stays the "
          'same. You can reverse it later.',
        ),
      ].join('\n\n'),
      tr('Close month'),
      grave: false,
      icon: Icons.lock_outline,
    );
    if (yes && mounted) {
      await _send('close', month, tr('%(value0)s closed', {'value0': name}));
    }
  }

  Future<void> _reverse(Month month) async {
    final name = fullMonth(month.first);
    final yes = await sure(
      context,
      tr('Reverse close for %(value0)s?', {'value0': name}),
      tr('The closing entry will be removed and the month re-opened. Retained Earnings is restored.'),
      tr('Reverse'),
      icon: Icons.undo,
    );
    if (yes && mounted) await _send('reverse', month, '${tr('Re-opened')}: $name');
  }

  void _open(Month month) => showSheet(
    context,
    fullMonth(month.first),
    (sheet) => [
      Line(tr('Sales'), figure: _figure(month.row['sales'])),
      Line(tr('COGS'), figure: _figure(month.row['cogs'])),
      Line(tr('Expenses'), figure: _figure(month.row['expenses'])),
      Line(tr('Profit'), figure: ltr(exact(month.profit)), tone: toneOf(month.profit), strong: true),
      if (dayIn(month.closed) case final day?) Line(tr('Closed on'), figure: fullDay(day)),
      if (_mayChange)
        ListTile(
          leading: Icon(Icons.undo, color: Theme.of(sheet).colorScheme.ink(Tone.bad)),
          title: Text(tr('Reverse this close')),
          onTap: () {
            Navigator.of(sheet).pop();
            _reverse(month);
          },
        ),
    ],
  );

  static String _figure(Object? value) => ltr(exact(amount(value)));

  @override
  Widget build(BuildContext context) => ListenableBuilder(
    listenable: _errand,
    builder: (context, _) {
      final found = _found, title = Place.monthClose.label.now;
      return Scaffold(
        appBar: AppBar(
          title: Text(title),
          actions: [
            if (found != null && found.closed.isNotEmpty)
              FilesButton(desk, title: title, ticket: found.ticket, files: found.files(desk.stage.today)),
          ],
        ),
        body: PageBody(
          refresh: () async => load(),
          children: [
            if (_said case final said?) Notice(said.text, tone: said.tone),
            if (_errand.unsure)
              UnsureBox(_errand, tr('No answer from the server. It may be done already, or not.'))
            else ...[
              if (_errand.busy) LinearProgressIndicator(semanticsLabel: tr('Loading…')),
              if (why case final why?) Retry(load, text: why.isEmpty ? null : why),
              if (asking && found == null) const Waiting(),
              if (found != null) ...[
                Sums([
                  (tr('Profit Recognised'), _figure(found.body['total_closed_profit'])),
                  (tr('Retained Earnings Balance'), _figure(found.body['retained_earnings_balance'])),
                ]),
                _openMonths(found.open),
                _closedMonths(found.closed),
                Text(
                  tr(
                    "Closing a month moves its profit (Sales − COGS − Expenses) into Retained Earnings. No cash is "
                    'involved.',
                  ),
                  style: Theme.of(context).textTheme.bodySmall,
                ),
              ],
            ],
          ],
        ),
      );
    },
  );

  Widget _openMonths(List<Month> months) => Section(
    title: tr('Open months (not yet closed)'),
    icon: Icons.lock_open_outlined,
    children: [
      if (months.isEmpty) ListTile(title: Text(tr('Nothing to close — all months with activity are closed'))),
      for (final month in months) _openMonth(month, over: month.last.compareTo(desk.stage.today) <= 0),
    ],
  );

  /// A month can be closed once it is over.
  Widget _openMonth(Month month, {required bool over}) => Line(
    fullMonth(month.first),
    icon: over ? Icons.lock_open_outlined : Icons.hourglass_empty,
    about: !_mayChange
        ? tr('Earned profit (preview)')
        : over
        ? tr('Can be closed')
        : tr('From %(date)s', {'date': fullDay(month.last)}),
    figure: ltr(exact(month.profit)),
    tone: toneOf(month.profit),
    tap: _mayChange && over && !_errand.busy ? () => _close(month) : null,
  );

  Widget _closedMonths(List<Month> months) => Section(
    title: tr('Closed months'),
    icon: Icons.lock_outline,
    children: [
      if (months.isEmpty) ListTile(title: Text(tr('No months closed yet'))),
      for (final month in months)
        Line(
          fullMonth(month.first),
          icon: Icons.lock_outline,
          about: dayIn(month.closed) == null ? null : '${tr('Closed on')} ${fullDay(dayIn(month.closed)!)}',
          figure: ltr(exact(month.profit)),
          tone: toneOf(month.profit),
          tap: _errand.busy ? null : () => _open(month),
        ),
    ],
  );
}
