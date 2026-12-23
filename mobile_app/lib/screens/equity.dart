import 'package:material_ui/material_ui.dart';

import '../amounts.dart';
import '../api.dart' show Json;
import '../carried.dart';
import '../deals.dart' show Need;
import '../desk.dart';
import '../equity.dart';
import '../language.dart';
import '../matcher.dart';
import '../reports.dart' show accountName;
import '../unsaved.dart';
import 'asking.dart';
import 'document.dart' show Fetched;
import 'entering.dart';
import 'entry_parts.dart';
import 'files.dart';
import 'parts.dart';
import 'places.dart' show showSheet;
import 'voucher_entry.dart' show amountProblem;

/// What the owner put into the company and took out of it.
class EquityPage extends StatefulWidget {
  const EquityPage({super.key, required this.desk});

  final Desk desk;

  @override
  State<EquityPage> createState() => _EquityPageState();
}

class _EquityPageState extends State<EquityPage> with Asking {
  static const _every = '100000'; // as the website asks for its files

  @override
  Desk get desk => widget.desk;
  late final _errand = Errand(desk, Doc.ownerEquity.kind, told: _told);
  Equity? _found;
  String _typed = '';
  Said? _said;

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
    hear((until) => desk.session.ask(Doc.ownerEquity.history, query: {'limit': _every}, until: until), (answer) {
      final found = Equity.of(answer);
      if (found == null) return false;
      _found = found;
      return true;
    });
  }

  void _told(Outcome outcome) {
    setState(
      () => _said = switch (outcome) {
        Saved() => (text: tr('Deleted Successfully'), tone: Tone.good),
        NotSaved(:final message) || Question(:final message) => (text: message, tone: Tone.bad),
        NoWord() => _said,
      },
    );
    toTop(context);
  }

  Future<void> _delete(Json row) async {
    final yes = await sure(
      context,
      tr('Delete this entry?'),
      [_title(row), tr('Its journal entry will be removed too.')].join('\n'),
      tr('Yes, delete'),
    );
    if (!yes || !mounted) return;
    setState(() => _said = null);
    await _errand.run(Doc.ownerEquity.remove, Doc.ownerEquity.removal(units(row['txn_id'])));
  }

  String _figure(Json row) {
    final moved = equityMoved(row);
    return ltr('${moved > 0 ? '+' : ''}${exact(moved)}');
  }

  String _title(Json row) =>
      [equityKind(injection: isInjection(row)), _figure(row), fullDay('${row['txn_date']}')].join(' · ');

  void _open(Json row) => showSheet(
    context,
    equityKind(injection: isInjection(row)),
    (sheet) => [
      Line(
        accountName('${row['account']}'),
        about: fullDay('${row['txn_date']}'),
        figure: _figure(row),
        tone: toneOf(equityMoved(row)),
      ),
      if ('${row['description'] ?? ''}'.trim() case final note when note.isNotEmpty)
        ListTile(title: Text(tr('Note')), subtitle: SelectableText(written(note))),
      if (desk.mayDelete(Doc.ownerEquity))
        ListTile(
          leading: Icon(Icons.delete_outline, color: Theme.of(sheet).colorScheme.ink(Tone.bad)),
          title: Text(tr('Delete')),
          onTap: () {
            Navigator.of(sheet).pop();
            _delete(row);
          },
        ),
    ],
  );

  @override
  Widget build(BuildContext context) => ListenableBuilder(
    listenable: _errand,
    builder: (context, _) {
      final found = _found, title = Doc.ownerEquity.past.now, words = wordsOf(_typed);
      final all = [
        for (final row in found?.rows ?? const <Json>[])
          Entry(
            row,
            accountName('${row['account']}'),
            also: [
              '${row['description'] ?? ''}',
              equityKind(injection: isInjection(row)),
            ],
          ),
      ];
      final rows = _errand.unsure
          ? const <Entry<Json>>[]
          : _typed.trim().isEmpty
          ? all
          : find(all, _typed);
      return Scaffold(
        appBar: AppBar(
          title: Text(title),
          actions: [
            if (found != null && all.isNotEmpty)
              FilesButton(desk, title: title, ticket: found.ticket, files: found.files(desk.stage.today)),
          ],
        ),
        floatingActionButton: desk.mayAdd(Doc.ownerEquity) && !_errand.unsure
            ? FloatingActionButton.extended(
                onPressed: () => start(context, desk, Doc.ownerEquity),
                icon: const Icon(Icons.add),
                label: Text(Doc.ownerEquity.fresh.now),
              )
            : null,
        body: LongPage(
          refresh: () async => load(),
          head: [
            if (_said case final said?) Notice(said.text, tone: said.tone),
            if (_errand.unsure)
              UnsureBox(_errand, tr('No answer from the server. It may be deleted already, or may still be there.')),
            if (_errand.busy && !_errand.unsure) LinearProgressIndicator(semanticsLabel: tr('Loading…')),
            if (why case final why?) Retry(load, text: why.isEmpty ? null : why),
            if (asking && found == null) const Waiting(),
            if (found != null) ...[
              Sums(
                [for (final (name, sum) in found.sums) (name, ltr(exact(amount(sum))))],
                tones: {
                  tr('Capital injected'): toneOf(amount(found.body['total_injections'])),
                  tr('Withdrawn'): amount(found.body['total_withdrawals']) == 0 ? null : Tone.bad,
                },
              ),
              if (all.isEmpty)
                Nothing(tr('No entries yet'), icon: Icons.savings_outlined)
              else
                FindBox(tr('Search this list…'), (text) => setState(() => _typed = text)),
              if (all.isNotEmpty && rows.isEmpty && !_errand.unsure)
                Nothing(tr('No entries match this query.'), icon: Icons.savings_outlined),
            ],
          ],
          count: rows.length,
          line: (n) => _line(rows[n].record, words),
        ),
      );
    },
  );

  Widget _line(Json row, List<String> words) => Line(
    accountName('${row['account']}'),
    icon: isInjection(row) ? Icons.south_west : Icons.north_east,
    iconTone: toneOf(equityMoved(row)),
    about: [
      equityKind(injection: isInjection(row)),
      nearDay('${row['txn_date']}', desk.stage.today),
      if ('${row['description'] ?? ''}'.trim() case final note when note.isNotEmpty) apart(note),
    ].join(' · '),
    figure: _figure(row),
    tone: toneOf(equityMoved(row)),
    tap: _errand.busy ? null : () => _open(row),
  );
}

/// Money the owner puts in, or takes out.
class EquityEntryPage extends StatefulWidget {
  const EquityEntryPage({super.key, required this.desk, required this.entry, this.again = false});

  final Desk desk;
  final EquityEntry entry;

  /// It was begun before, and left.
  final bool again;

  @override
  State<EquityEntryPage> createState() => _EquityEntryPageState();
}

class _EquityEntryPageState extends State<EquityEntryPage> with Entering<EquityEntryPage, EquityEntry> {
  final _amount = FocusNode();

  @override
  Desk get desk => widget.desk;

  /// Its page has no lists.
  @override
  late final Carried lists = Carried(desk.session, Doc.ownerEquity.key)..known = true;

  @override
  void initState() {
    super.initState();
    begin(widget.entry, again: widget.again);
  }

  @override
  void dispose() {
    _amount.dispose();
    super.dispose();
  }

  @override
  EquityEntry fresh() => newEntry(desk, Doc.ownerEquity) as EquityEntry;

  /// There is no change of one, so nobody else can have changed it.
  @override
  Widget reopened() => EquityPage(desk: desk);

  @override
  List<Need> get needs => entry.needs;

  @override
  void show(Object? spot) => goTo(_amount.context, _amount);

  @override
  void told(Outcome outcome) {
    switch (outcome) {
      case Saved():
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(tr('Recorded'))));
        Navigator.of(context).pop();
      case Question(:final message):
        setState(() => refused = message);
      case NotSaved() || NoWord():
        break; // told on the page
    }
  }

  @override
  String get label => tr('Record');
  @override
  String get about => equityKind(injection: entry.injection);
  @override
  int get total => entry.cents;

  Future<List<String>?> _accounts() async {
    final answer = await desk.session.ask('/owner-equity/api/equity-accounts/');
    final names = answer.body['accounts'];
    return answer.code == 200 && names is List && names.isNotEmpty ? names.cast<String>() : null;
  }

  @override
  List<Widget> form(BuildContext context) => [
    ChoiceBox(
      tr('Type'),
      help: entry.injection ? tr('Capital injection (owner puts money in)') : tr('Withdrawal (owner takes money out)'),
      child: Choices<bool>(
        const [false, true],
        now: entry.injection,
        inset: 0,
        label: (injection) => equityKind(injection: injection),
        choose: (injection) => entry.set(() => entry.injection = injection),
      ),
    ),
    FigureBox(
      key: ValueKey(entry),
      text: entry.amount,
      changed: (text) => entry.set(() => entry.amount = text),
      label: tr('Amount'),
      focus: _amount,
      end: signOf(desk.stage.currency),
      problem: amountProblem(entry.problem, tried: tried),
    ),
    Fetched<List<String>>(
      ask: _accounts,
      failed: tr('The lists of this page could not be loaded.'),
      shown: (names) => ChoiceBox(
        tr('Capital account'),
        child: Choices<String>(
          names,
          now: entry.account,
          inset: 0,
          label: accountName,
          choose: (name) => entry.set(() => entry.account = name),
        ),
      ),
    ),
    DayBox(label: tr('Date'), day: entry.day, today: desk.stage.today, pick: (day) => entry.set(() => entry.day = day)),
    WordBox(
      key: ValueKey((entry, 'note')),
      text: entry.note,
      changed: (text) => entry.set(() => entry.note = text),
      label: tr('Note (optional)'),
      icon: Icons.notes,
      hint: tr('e.g. monthly drawing'),
      lines: 3,
      capitals: TextCapitalization.sentences,
    ),
  ];
}
