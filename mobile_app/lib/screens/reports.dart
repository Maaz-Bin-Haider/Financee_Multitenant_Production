import 'package:material_ui/material_ui.dart';

import '../amounts.dart';
import '../api.dart';
import '../desk.dart';
import '../language.dart';
import '../matcher.dart';
import '../reports.dart';
import '../unsaved.dart';
import '../vouchers.dart' show whom;
import 'asking.dart';
import 'document.dart';
import 'entering.dart' show numbered;
import 'entry_parts.dart';
import 'files.dart';
import 'lists.dart' show DayLine;
import 'parts.dart';
import 'period.dart';
import 'places.dart';

/// The way to a party's ledger, the one with the details for whoever may open
/// it; null for someone who may open neither.
VoidCallback? ledgerOf(BuildContext context, Desk desk, String party) {
  final report = [
    (Place.ledger2, Report.ledger2),
    (Place.ledger, Report.ledger),
  ].where((one) => one.$1.shownTo(desk.stage)).firstOrNull?.$2;
  return report == null || party.isEmpty
      ? null
      : () => openPage(context, ReportPage(desk: desk, report: report, party: party));
}

/// One of the website's accounts reports.
class ReportPage extends StatefulWidget {
  const ReportPage({super.key, required this.desk, required this.report, this.party = ''});

  final Desk desk;
  final Report report;

  /// Whose ledger, when it is opened from a page about them.
  final String party;

  @override
  State<ReportPage> createState() => _ReportPageState();
}

class _ReportPageState extends State<ReportPage> with Asking {
  @override
  Desk get desk => widget.desk;
  Report get _report => widget.report;
  String get _today => desk.stage.today;
  String get _title => Place.of(_report.name)!.label.now;

  final _focus = FocusNode();
  late String _party = widget.party;

  // As the website's page opens: a Party Ledger from the beginning, the other
  // ledgers this year, the expenses as they stand now.
  late DateTimeRange? _days = _report == Report.ledger2 || _report == Report.cash ? Period.year.of(_today) : null;
  String _typed = '';

  Told? _told;

  @override
  void initState() {
    super.initState();
    if (_report.party) {
      desk.carried(_report.name).ask();
      if (_party.isEmpty) WidgetsBinding.instance.addPostFrameCallback((_) => _focus.requestFocus());
    }
    load();
  }

  @override
  void dispose() {
    _focus.dispose();
    super.dispose();
  }

  @override
  void load() {
    if (_report.party && _party.isEmpty) return;
    final days = _days;
    final Asked question = (report: _report, party: _party, days: days);
    hear(
      (until) => desk.session.ask(
        _report.path,
        send: {
          if (_report.party) 'party_name': question.party,
          if (_report.dated || days != null) ...{
            'from_date': days == null ? beginning : isoDay(days.start),
            'to_date': days == null ? _today : isoDay(days.end),
          },
        },
        until: until,
      ),
      (answer) {
        final told = Told.of(question, _today, answer);
        if (told == null) return false;
        _told = told;
        return true;
      },
    );
  }

  /// Another question: nothing of the last answer stays under it.
  void _change(void Function() change) {
    change();
    _told = null;
    load();
  }

  @override
  Widget build(BuildContext context) {
    final told = _told, words = wordsOf(_typed), lines = told == null ? const <_Row>[] : _found(told, words);
    // The files hold what the search leaves on the page.
    final kept = told == null || words.isEmpty ? null : _kept(told, words);
    return Scaffold(
      appBar: AppBar(
        title: FittedBox(fit: BoxFit.scaleDown, child: Text(_title)),
        actions: [
          if (told != null && told.rows.isNotEmpty && (kept == null || kept.isNotEmpty))
            FilesButton(desk, title: _title, ticket: told.ticket, files: filesOf(told, kept)),
        ],
      ),
      body: LongPage(
        refresh: () async => load(),
        head: [
          if (_report.party) _picker(),
          if (_report.dated)
            PeriodBox(days: _days, today: _today, none: tr('All dates'), choose: (days) => _change(() => _days = days))
          else if (_report == Report.expenses)
            PeriodBox(
              days: _days,
              today: _today,
              none: tr('Current balances'),
              offers: const [Period.day, Period.before, Period.month],
              choose: (days) => _change(() => _days = days),
            ),
          if (_report.party && _party.isEmpty)
            Nothing(tr('Choose a party, and its ledger shows here.'), icon: Icons.menu_book_outlined),
          if (why case final why?) Retry(load, text: why.isEmpty ? null : why),
          if (asking && told == null) const Waiting(),
          if (told != null) ..._summary(told, lines),
          if (told != null && (told.rows.length > 5 || words.isNotEmpty))
            FindBox(
              tr('Search this list…'),
              (text) => setState(() => _typed = text),
              key: ValueKey(_party),
              text: _typed,
            ),
          if (told != null && lines.isEmpty)
            told.entries.isEmpty
                ? Nothing(_nothing(told), icon: Icons.inbox_outlined)
                : Nothing(tr('No entries match this query.'), icon: Icons.search_off),
        ],
        count: lines.length,
        line: (n) => lines[n](context, words),
      ),
    );
  }

  Widget _picker() {
    final lists = desk.carried(_report.name);
    return ListenableBuilder(
      listenable: lists,
      builder: (_, _) => PickBox<String>(
        label: tr('Party Name'),
        entries: lists.parties,
        picked: _party,
        pick: (name) {
          if (name == _party) return;
          if (name.isEmpty) {
            setState(() {
              _party = '';
              _told = null;
              _typed = '';
              askNothing();
            });
          } else {
            _change(() {
              _party = name;
              _typed = '';
            });
          }
        },
        focus: _focus,
        waiting: !lists.known && lists.asking,
        again: lists.failed && !lists.known ? lists.ask : null,
      ),
    );
  }

  String _nothing(Told told) => switch (_report) {
    Report.ledger ||
    Report.ledger2 => '${tr('No transactions found for')} ${apart(told.asked.party)} ${tr('in this period.')}',
    _ => tr('No records found'),
  };

  String _money(int cents) => ltr('${signOf(desk.stage.currency)} ${exact(cents)}');

  /// What stands over the lines: what the report comes to.
  List<Widget> _summary(Told told, List<_Row> lines) {
    final rows = told.entries;
    if (told.rows.isEmpty) return const [];
    switch (_report) {
      case Report.ledger || Report.ledger2 || Report.cash:
        final closing = told.closing, party = _report != Report.cash;
        final tone = closing == 0
            ? null
            : closing > 0
            ? Tone.good
            : Tone.bad;
        return [
          if (party)
            Heading(
              name: told.asked.party,
              about: closing == 0
                  ? tr('Settled')
                  : closing > 0
                  ? tr('Owes you')
                  : tr('You owe'),
              amount: closing.abs(),
              currency: desk.stage.currency,
              tone: tone,
            ),
          Sums(
            leads: !party, // one party's balance stands over them
            [
              if (told.opening case final opening?) (tr('Opening Balance'), _sided(balanceOf(opening))),
              (party ? tr('Total Debit') : tr('Money in'), _money(sumOf(rows, 'debit'))),
              (party ? tr('Total Credit') : tr('Money out'), _money(sumOf(rows, 'credit'))),
              if (!party) (tr('Closing Balance'), _sided(closing)),
            ],
            tones: party
                ? const {}
                : {tr('Money in'): Tone.good, tr('Money out'): Tone.bad, tr('Closing Balance'): tone},
          ),
        ];
      case Report.trial:
        return [
          Sums(title: tr('Full journal totals'), [
            (tr('Total Debit'), _money(amount(told.totals['total_debit']))),
            (tr('Total Credit'), _money(amount(told.totals['total_credit']))),
            (tr('Balance'), _money(amount(told.totals['balance']))),
          ]),
        ];
      case Report.receivable || Report.payable || Report.banks || Report.expenses:
        // Of those that are shown, as on the website.
        final shown = _kept(told, wordsOf(_typed));
        final keys = [
          for (final key in _report.sums)
            if (told.rows.first.containsKey(key)) key,
        ];
        return [
          Sums(
            title: tr('Displayed totals'),
            [for (final key in keys) (_sumName(key), _money(sumOf(shown, key)))],
            tones: {
              for (final key in keys)
                if (sumOf(shown, key) != 0) _sumName(key): _tone(key),
            },
          ),
        ];
    }
  }

  String _sumName(String key) => switch ((_report, key)) {
    (Report.receivable, _) => tr('Receivable'),
    (Report.payable, _) => tr('Payable'),
    (_, 'debit_balance') => tr('Debit Balance'),
    (_, 'credit_balance') => tr('Credit Balance'),
    (_, 'spent') => tr('Spent'),
    (_, 'closing_balance') => tr('Closing Balance'),
    _ => tr('Balance'),
  };

  Tone? _tone(String key) => switch ((_report, key)) {
    (Report.receivable, _) || (_, 'debit_balance') => Tone.good,
    (Report.payable, _) || (_, 'credit_balance') || (_, 'spent') => Tone.bad,
    _ => null,
  };

  String _sided(int cents) => cents == 0 ? _money(0) : '${_money(cents.abs())} ${sideOf(cents)}';

  List<Json> _kept(Told told, List<String> words) {
    final rows = told.entries;
    if (words.isEmpty) return rows;
    return [
      for (final one in find([
        for (final row in rows)
          Entry(
            row,
            '${row['party_name'] ?? row['name'] ?? row['account'] ?? ''}',
            also: [
              if (row.containsKey('description')) ...[
                '${row['description'] ?? ''}',
                described('${row['description'] ?? ''}'),
              ],
              if (row['journal_id'] != null) '#${row['journal_id']}',
              for (final key in const ['debit', 'credit', 'balance', 'spent', 'closing_balance'])
                if (amount(row[key]) != 0) exact(amount(row[key])).replaceAll(',', ''),
              if (row['type'] != null) accountType('${row['type']}'),
              if (row['code'] != null) '${row['code']}',
            ],
          ),
      ], _typed))
        one.record,
    ];
  }

  /// The lines, those of a ledger under their months and in their order.
  List<_Row> _found(Told told, List<String> words) {
    final kept = _kept(told, words);
    if (!_report.dated) return [for (final row in kept) (_, words) => _account(row, words)];
    final within = kept.toSet(), lines = <_Row>[];
    if (words.isEmpty) {
      if (told.opening case final opening?) lines.add((_, words) => _entry(opening, words));
    }
    String? last;
    for (final row in told.entries) {
      if (!within.contains(row)) continue;
      final day = dayIn(row['entry_date']), month = day?.substring(0, 7);
      if (month != null && month != last) {
        last = month;
        lines.add((_, _) => DayLine(fullMonth(day!)));
      }
      lines.add((_, words) => _entry(row, words));
    }
    return lines;
  }

  /// One line of a ledger, with what the account stood at after it.
  Widget _entry(Json row, List<String> words) {
    final debit = amount(row['debit']), credit = amount(row['credit']), cash = _report == Report.cash;
    final brought = row['journal_id'] == null;
    final entered = _report == Report.ledger2 && !brought ? Entered.of(row) : null;
    final text = described('${row['description'] ?? ''}'.trim()), party = '${row['party_name'] ?? ''}';
    final name = brought
        ? tr('Opening Balance (brought forward)')
        : entered != null
        ? numbered(entered.doc, entered.number)
        : cash && party.isNotEmpty
        ? apart(party)
        : text.isEmpty
        ? '—'
        : apart(text);
    final by = '${row['created_by'] ?? ''}';
    final size = cash && !brought
        ? (debit != 0 ? '+${exact(debit)}' : '−${exact(credit)}')
        : exact(debit != 0 ? debit : credit);
    return Line(
      name,
      about: [
        if (!brought && text.isNotEmpty && text != name && apart(text) != name) apart(text),
        [
          if (dayIn(row['entry_date']) case final day?) shortDay(day),
          if (!cash && !brought) debit != 0 ? tr('Debit') : tr('Credit'),
          if (entered == null && !brought) ltr('J#${row['journal_id']}'),
          if (by.isNotEmpty && by != 'N/A') by,
        ].join(' · '),
        if (row['allocation'] case final Json allocation) _settled(allocation),
      ].join('\n'),
      figure: brought ? '' : ltr(size),
      tone: !cash || brought
          ? null
          : debit != 0
          ? Tone.good
          : Tone.bad,
      below: '${tr('Balance')} ${ltr(exact(balanceOf(row).abs()))} ${sideOf(balanceOf(row))}'.trim(),
      strong: brought,
      tap: entered == null ? null : () => _open(entered, row),
    );
  }

  /// One account, party, bank or expense.
  Widget _account(Json row, List<String> words) {
    final name = '${row['name'] ?? row['account'] ?? ''}';
    if (_report == Report.trial) {
      final balance = amount(row['balance']);
      final own = row['code'] == null; // a party's account, and not one of the books'
      return Line(
        own ? apart(name) : accountName(name),
        about: [
          [if (row['code'] != null) ltr('${row['code']}'), accountType('${row['type'] ?? ''}')].join(' · '),
          [
            beside(tr('Debit'), ltr(exact(amount(row['total_debit'])))),
            beside(tr('Credit'), ltr(exact(amount(row['total_credit'])))),
          ].join(' · '),
        ].join('\n'),
        figure: '${ltr(exact(balance.abs()))} ${sideOf(balance)}'.trim(),
        tap: own ? ledgerOf(context, desk, name) : null,
      );
    }
    final debit = amount(row['debit_balance']), credit = amount(row['credit_balance']);
    final (cents, tone) = switch (_report) {
      Report.banks => credit != 0 ? (-credit, Tone.bad) : (debit, Tone.good),
      Report.expenses when row.containsKey('spent') => (amount(row['spent']), Tone.bad),
      Report.receivable => (amount(row['balance']), Tone.good),
      Report.payable => (amount(row['balance']), Tone.bad),
      _ => (amount(row['balance']), null),
    };
    return Line(
      apart(name),
      figure: ltr(exact(cents)),
      tone: cents == 0 ? null : tone,
      below: row.containsKey('closing_balance')
          ? '${tr('Balance')} ${ltr(exact(amount(row['closing_balance'])))}'
          : null,
      tap: ledgerOf(context, desk, name),
    );
  }

  String _settled(Json allocation) => [
    settledText('${allocation['status']}', voucher: allocation['voucher'] == true),
    if (allocation['remainder'] != null) ...[
      if (amount(allocation['applied']) != 0) beside(tr('Applied'), ltr(exact(amount(allocation['applied'])))),
      if (amount(allocation['remainder']) != 0)
        beside(
          allocation['voucher'] == true ? tr('Unapplied') : tr('Invoice due'),
          ltr(exact(amount(allocation['remainder']))),
        ),
    ],
  ].join(' · ');

  /// What the entry is made of, and the way to it.
  void _open(Entered entered, Json row) {
    final Entered(:doc, :number, :details) = entered;
    showSheet(
      context,
      numbered(doc, number),
      (sheet) => [
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            spacing: 16,
            children: [
              Heading(
                name: whom(entered.parties),
                about: fullDay(entered.day),
                amount: entered.total,
                currency: desk.stage.currency,
              ),
              Details(tr('Details'), [
                (tr('Method'), '${details['method'] ?? ''}'),
                (tr('Reference #'), '${details['reference_no'] ?? ''}'),
                (tr('Notes'), '${details['notes'] ?? ''}'),
                (tr('Description'), '${details['description'] ?? ''}'),
              ]),
              if (entered.lines.isNotEmpty)
                Section(
                  title: tr('Items'),
                  icon: Icons.inventory_2_outlined,
                  children: [
                    for (final one in entered.lines)
                      Piece(item: one.item, pieces: one.pieces, price: one.price, serials: one.serials),
                  ],
                ),
              if (row['allocation'] case final Json allocation when allocation['remainder'] != null)
                _allocation(sheet, allocation),
              if (desk.maySee(doc))
                FilledButton.icon(
                  onPressed: () {
                    Navigator.of(sheet).pop();
                    openDocument(context, desk, doc, number);
                  },
                  icon: const Icon(Icons.open_in_new),
                  label: Text(tr('Open')),
                ),
            ],
          ),
        ),
      ],
    );
  }

  Widget _allocation(BuildContext sheet, Json allocation) {
    final voucher = allocation['voucher'] == true, links = [...?(allocation['links'] as List?)?.cast<Json>()];
    return Section(
      title: tr('Allocation details'),
      icon: Icons.link,
      about: voucher ? tr('Applied to') : tr('Applied from'),
      children: [
        for (final link in links)
          if (Doc.of('${link['kind']}') case final doc?)
            Line(
              numbered(doc, units(link['id'])),
              about: fullDay('${link['date']}'),
              figure: ltr(exact(amount(link['amount']))),
              tap: desk.maySee(doc)
                  ? () {
                      Navigator.of(sheet).pop();
                      openDocument(context, desk, doc, units(link['id']));
                    }
                  : null,
            ),
        if (allocation['restricted_links'] == true)
          Line(tr('Some linked records are unavailable.'))
        else if (links.isEmpty)
          Line(tr('No allocations yet.')),
        if (amount(allocation['returned']) > 0)
          Line(tr('Returns credited'), figure: ltr(exact(amount(allocation['returned'])))),
        Line(
          voucher ? tr('Unapplied amount') : tr('Remaining invoice due'),
          figure: ltr(exact(amount(allocation['remainder']))),
          strong: true,
        ),
      ],
    );
  }
}

typedef _Row = Widget Function(BuildContext context, List<String> words);

/// How far an invoice, a bill or a voucher is settled.
String settledText(String status, {bool voucher = false}) => switch (status) {
  'open' => voucher ? tr('Unallocated') : tr('Not settled'),
  'partial' => voucher ? tr('Part. Allocated') : tr('Partially settled'),
  'settled' => voucher ? tr('Allocated') : tr('Settled'),
  'returned' => tr('Returned'),
  'unverified' => tr('Unverified'),
  _ => status,
};
