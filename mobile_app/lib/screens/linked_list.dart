import 'package:material_ui/material_ui.dart';

import '../amounts.dart';
import '../api.dart';
import '../desk.dart';
import '../figures.dart' show rowsOf;
import '../language.dart';
import '../linked_list.dart';
import '../matcher.dart';
import '../typed.dart' show latin;
import '../unsaved.dart';
import 'asking.dart';
import 'entry_parts.dart';
import 'files.dart';
import 'linked.dart' show LinkedPage;
import 'parts.dart';
import 'period.dart';
import 'places.dart';

/// The expenses that were paid, and the stock each was spent on: the Linked
/// Expenses of the website's Invoices & Bills.
class LinkedListPage extends StatefulWidget {
  const LinkedListPage({super.key, required this.desk});

  final Desk desk;

  @override
  State<LinkedListPage> createState() => _LinkedListPageState();
}

class _LinkedListPageState extends State<LinkedListPage> with Asking {
  @override
  Desk get desk => widget.desk;

  final _focus = FocusNode();

  // The days it opens with, as the website's page has them; and what else is
  // asked for.
  late DateTimeRange _days;
  Json? _page;
  bool _failed = false;
  String _party = '';
  String _status = '';
  String _typed = '';

  LinkedList? _told;

  /// A company that never sees a serial.
  bool get _byItem => _page?['no_serials'] == true;

  @override
  void initState() {
    super.initState();
    _open();
  }

  @override
  void dispose() {
    _focus.dispose();
    super.dispose();
  }

  /// What the website writes into its page: the expense accounts and the days.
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
      take(await desk.session.ask('/mobile/api/screen/list_linked_expenses/', early: take));
    } on NoAnswer {
      // Told on the page.
    }
    if (mounted && _page == null) setState(() => _failed = true);
  }

  @override
  void load() {
    if (_page == null) return;
    final typed = latin(_typed.trim());
    // One box for both: a bill has a number, and a serial is anything else.
    final bill = RegExp(r'^#?(\d{1,9})$').firstMatch(typed)?[1] ?? '';
    final serial = bill.isEmpty && !_byItem ? typed : '';
    final asked = [
      if (_party.isNotEmpty) (tr('Expense account'), _party),
      if (_status.isNotEmpty) (tr('Status'), statusOfLink(_status)),
      if (bill.isNotEmpty) (tr('Purchase bill'), bill),
      if (serial.isNotEmpty) (tr('Serial'), serial),
    ];
    hear(
      (until, early) => desk.session.ask(
        '/landed-cost/lookup/report/',
        query: {
          'from': isoDay(_days.start),
          'to': isoDay(_days.end),
          'party': _party,
          'status': _status,
          'bill': bill,
          if (!_byItem) 'serial': serial,
        },
        until: until,
        early: early,
      ),
      (answer) {
        if (!answer.done || answer.body['rows'] is! List) return false;
        _told = LinkedList(
          body: answer.body,
          asked: asked,
          today: desk.stage.today,
          byItem: _byItem,
          ticket: answer.ticket,
        );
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
    final told = _told, page = _page, rows = told?.rows ?? const <Json>[];
    return Scaffold(
      appBar: AppBar(
        title: Text(tr('Linked Expenses')),
        actions: [
          if (told != null && rows.isNotEmpty)
            FilesButton(desk, title: tr('Linked Expenses'), ticket: told.ticket, files: told.files),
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
            PickBox<String>(
              label: tr('Expense account'),
              entries: [for (final name in page['parties'] as List? ?? const []) Entry('$name', '$name')],
              picked: _party,
              pick: (name) => _change(() => _party = name),
              focus: _focus,
              icon: Icons.account_balance_wallet_outlined,
            ),
            FindBox(_byItem ? tr('Bill No.') : tr('Bill number or serial'), (text) {
              _typed = text;
              load();
            }),
            Choices<String>(
              ['', for (final one in page['statuses'] as List? ?? const []) '$one'],
              now: _status,
              inset: 0,
              label: (status) => status.isEmpty ? tr('All') : statusOfLink(status),
              choose: (status) => _change(() => _status = status),
            ),
            ?trouble,
            if (asking && told == null) const Waiting(),
            if (told != null && rows.isEmpty && why == null) Nothing(tr('No records found'), icon: Icons.link_off),
            if (told != null && rows.isNotEmpty) ..._totals(told),
          ],
        ],
        count: rows.length,
        line: (n) => _line(rows[n]),
      ),
    );
  }

  String _money(Object? value) => ltr('${signOf(desk.stage.currency)} ${exact(amount(value))}');

  List<Widget> _totals(LinkedList told) {
    final totals = told.totals;
    return [
      Sums(
        [
          (tr('Vouchers'), grouped(units(totals['vouchers']))),
          (tr('Expense amount'), _money(totals['amount'])),
          (tr('Attached to stock'), _money(totals['attached'])),
          (tr('Not attached'), _money(totals['remaining'])),
          for (final (name, key) in [
            (tr('On stock in hand'), 'in_hand'),
            (tr('On sold stock'), 'on_sold'),
            (tr('On stock returned to vendor'), 'on_returned'),
          ])
            if (amount(totals[key]) != 0) (name, _money(totals[key])),
        ],
        tones: {if (amount(totals['remaining']) != 0) tr('Not attached'): Tone.warn},
      ),
      Text(
        _byItem
            ? tr('Final cost is for your information. The books keep the purchase cost.')
            : tr(
                'Final cost is a management figure. The Inventory account and cost of goods sold stay at purchase cost.',
              ),
        style: Theme.of(context).textTheme.bodySmall,
      ),
    ];
  }

  Widget _line(Json row) {
    String money(Object? value) => ltr(exact(amount(value)));
    final targets = rowsOf(row['shown']), hidden = units(row['targets']) - targets.length;
    final partial = row['status'] == 'partial', number = units(row['id']);
    return Line(
      apart('${row['expense_party'] ?? ''}'),
      about: [
        [
          ltr(voucherNumber(row)),
          if (dayIn(row['posted_on']) case final day?) nearDay(day, desk.stage.today),
          if ('${row['paid_from'] ?? ''}'.isNotEmpty) beside(tr('Paid from'), apart('${row['paid_from']}')),
        ].join(' · '),
        if (targets.isNotEmpty)
          [
            for (final one in targets) '${apart(targetName(one))} ${money(one['amount'])}',
            if (hidden > 0) '+$hidden ${tr('more')}',
          ].join(' · '),
        if (whereNow(row, money) case final now when now.isNotEmpty) now.join(' · '),
      ].join('\n'),
      figure: money(row['amount']),
      below: partial ? '${tr('Not attached')} ${money(row['remaining'])}' : linkStatus(row),
      belowTone: row['status'] == 'attached' ? Tone.good : Tone.warn,
      tap: row['kind'] == 'charge'
          // The shipping of a bill is entered on the bill.
          ? switch (targets.firstOrNull) {
              final one? when desk.maySee(Doc.purchase) => () => openDocument(
                context,
                desk,
                Doc.purchase,
                units(one['bill_id']),
              ),
              _ => null,
            }
          : switch (Doc.of('${row['kind']}')) {
              final doc? when desk.maySee(doc) => () => openPage(
                context,
                LinkedPage(desk: desk, doc: doc, number: number),
              ),
              _ => null,
            },
    );
  }
}
