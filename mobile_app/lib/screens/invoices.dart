import 'package:material_ui/material_ui.dart';

import '../amounts.dart';
import '../api.dart';
import '../deals.dart' show piecesText;
import '../desk.dart';
import '../figures.dart' show rowsOf;
import '../invoices.dart';
import '../language.dart';
import '../matcher.dart';
import '../typed.dart' show latin;
import '../unsaved.dart';
import 'asking.dart';
import 'document.dart';
import 'entering.dart' show numbered;
import 'files.dart';
import 'linked.dart' show LinkedPage;
import 'parts.dart';
import 'period.dart';
import 'places.dart';

/// The sales invoices or the purchase bills, with what each comes to. The
/// server looks for what is typed, letter by letter, so the totals are of what
/// is found.
class InvoicesPage extends StatefulWidget {
  const InvoicesPage({super.key, required this.desk, required this.doc});

  final Desk desk;
  final Doc doc;

  @override
  State<InvoicesPage> createState() => _InvoicesPageState();
}

class _InvoicesPageState extends State<InvoicesPage> with Asking {
  @override
  Desk get desk => widget.desk;
  bool get _sale => widget.doc == Doc.sale;
  String get _title => _sale ? tr('Sales Invoices') : tr('Purchase Bills');

  late DateTimeRange? _days = Period.month.of(desk.stage.today);
  String _typed = '';
  InvoiceList? _told;

  @override
  void initState() {
    super.initState();
    load();
  }

  @override
  void load() {
    final days = _days, query = latin(_typed.trim());
    hear(
      (until) => desk.session.ask(
        '${InvoiceList.path(widget.doc)}list/',
        query: {
          if (days != null) ...{'from': isoDay(days.start), 'to': isoDay(days.end)},
          if (query.isNotEmpty) 'q': query,
        },
        until: until,
      ),
      (answer) {
        if (!answer.done || answer.body['rows'] is! List) return false;
        _told = InvoiceList(
          doc: widget.doc,
          days: days,
          query: query,
          today: desk.stage.today,
          company: desk.stage.company,
          body: answer.body,
          ticket: answer.ticket,
        );
        return true;
      },
    );
  }

  void _choose(DateTimeRange? days) {
    _days = days;
    _told = null;
    load();
  }

  @override
  Widget build(BuildContext context) {
    final told = _told, rows = told?.rows ?? const <Json>[], words = wordsOf(told?.query ?? '');
    return Scaffold(
      appBar: AppBar(
        title: FittedBox(fit: BoxFit.scaleDown, child: Text(_title)),
        actions: [
          if (told != null && rows.isNotEmpty) FilesButton(desk, title: _title, ticket: told.ticket, files: told.files),
        ],
      ),
      body: LongPage(
        refresh: () async => load(),
        head: [
          FindBox(tr('Party name or document number'), (text) {
            _typed = text;
            load();
          }),
          PeriodBox(days: _days, today: desk.stage.today, none: tr('All dates'), choose: _choose),
          if (why case final why?) Retry(load, text: why.isEmpty ? null : why),
          if (asking && told == null) const Waiting(),
          if (told != null && rows.isNotEmpty) ...[_totals(told), Text(told.told)],
          if (told != null && rows.isEmpty && why == null) ...[
            Nothing(
              _sale ? tr('No sales invoices found.') : tr('No purchase bills found.'),
              icon: _sale ? Icons.receipt_long_outlined : Icons.receipt_outlined,
            ),
            if (_days != null)
              OutlinedButton.icon(
                onPressed: () => _choose(null),
                icon: const Icon(Icons.date_range_outlined),
                label: Text(tr('Search all dates')),
              ),
          ],
        ],
        count: rows.length,
        line: (n) => _line(told!, rows[n], words),
      ),
    );
  }

  String _money(Object? value) => ltr('${signOf(desk.stage.currency)} ${exact(amount(value))}');

  Widget _totals(InvoiceList told) {
    final totals = told.totals, returned = amount(totals['returned']) != 0;
    final due = told.settled && amount(totals['due']) != 0;
    return Facts(
      tr('Total'),
      icon: Icons.summarize_outlined,
      [
        (tr('Pieces'), grouped(units(totals['pieces']))),
        (tr('Total'), _money(totals['total'])),
        if (returned) ...[(tr('Returned'), _money(totals['returned'])), (tr('Net'), _money(totals['net']))],
        if (told.settled) ...[(tr('Paid'), _money(totals['paid'])), (tr('Due'), _money(totals['due']))],
        if (told.linked) ...[
          (tr('Linked expenses'), _money(totals['expenses'])),
          (tr('Final cost'), _money(totals['final_cost'])),
        ],
      ],
      tones: {if (due) tr('Due'): _sale ? Tone.good : Tone.bad},
    );
  }

  Widget _line(InvoiceList told, Json row, List<String> words) {
    final number = units(row['id']), theme = Theme.of(context), due = amount(row['due']);
    final (state, tone) = !told.settled
        ? ('', null)
        : due != 0
        ? ('${tr('Due')} ${ltr(exact(due))}', _sale ? Tone.good : Tone.bad)
        : (documentStatus('${row['status'] ?? ''}'), null);
    return ListTile(
      title: Marked('${row['party'] ?? '—'}', words),
      subtitle: Text(
        [
          ltr('#$number'),
          if (dayIn(row['date']) case final day?) shortDay(day),
          piecesText(units(row['pieces'])),
          if (amount(row['returned']) != 0) '${tr('Returned')} ${ltr(exact(amount(row['returned'])))}',
          if (amount(row['expenses']) != 0) '${tr('Final cost')} ${ltr(exact(amount(row['final_cost'])))}',
        ].join(' · '),
      ),
      trailing: Column(
        mainAxisAlignment: MainAxisAlignment.center,
        crossAxisAlignment: CrossAxisAlignment.end,
        children: [
          Text(
            ltr(exact(amount(row['total']))),
            style: theme.textTheme.bodyLarge?.copyWith(fontFeatures: const [FontFeature.tabularFigures()]),
          ),
          if (state.isNotEmpty)
            Text(
              state,
              style: theme.textTheme.bodySmall?.copyWith(
                color: theme.colorScheme.ink(tone) ?? theme.colorScheme.onSurfaceVariant,
              ),
            ),
        ],
      ),
      onTap: () => openPage(context, InvoicePage(desk: desk, doc: widget.doc, number: number)),
    );
  }
}

/// One invoice or bill to read: what it comes to, what is paid on it, and what
/// came back. It is changed and shared on its own page.
class InvoicePage extends StatefulWidget {
  const InvoicePage({super.key, required this.desk, required this.doc, required this.number});

  final Desk desk;
  final Doc doc;
  final int number;

  @override
  State<InvoicePage> createState() => _InvoicePageState();
}

class _InvoicePageState extends State<InvoicePage> with Asking {
  @override
  Desk get desk => widget.desk;
  bool get _sale => widget.doc == Doc.sale;

  Json? _document;

  @override
  void initState() {
    super.initState();
    load();
  }

  @override
  void load() => hear(
    (until) => desk.session.ask('${InvoiceList.path(widget.doc)}${widget.number}/', until: until),
    (answer) => switch (answer.body['document']) {
      final Json document when answer.done => (_document = document) == document,
      _ => false,
    },
  );

  @override
  Widget build(BuildContext context) {
    final document = _document;
    return Scaffold(
      appBar: AppBar(title: Text(numbered(widget.doc, widget.number))),
      body: PageBody(
        refresh: () async => load(),
        children: [
          if (why case final why?) Retry(load, text: why.isEmpty ? null : why),
          if (asking && document == null) const Waiting(),
          if (document != null) ..._shown(document),
        ],
      ),
    );
  }

  String _money(Object? value) => ltr('${signOf(desk.stage.currency)} ${exact(amount(value))}');
  String _day(Object? value) => switch (dayIn(value)) {
    final day? => fullDay(day),
    null => '',
  };

  List<Widget> _shown(Json found) {
    final status = '${found['status'] ?? ''}', returned = amount(found['returned']) != 0;
    final due = found['due'] != null && amount(found['due']) != 0;
    final profit = found['profit'] == null ? null : amount(found['profit']);
    final by = '${found['created_by'] ?? ''}';
    final paid = _payments(found), linked = rowsOf(found['linked']), returns = rowsOf(found['returns']);
    return [
      Heading(
        name: '${found['party'] ?? '—'}',
        about: [_day(found['date']), if (status.isNotEmpty) documentStatus(status)].join(' · '),
        amount: amount(found['total']),
        currency: desk.stage.currency,
        tone: _sale ? Tone.good : Tone.bad,
      ),
      if (desk.maySee(widget.doc))
        FilledButton.icon(
          onPressed: () => openDocument(context, desk, widget.doc, widget.number),
          icon: const Icon(Icons.open_in_new),
          label: Text(tr('Open to share or edit')),
        ),
      Facts(
        tr('Summary'),
        icon: Icons.summarize_outlined,
        [
          (tr('Pieces'), grouped(units(found['pieces']))),
          (tr('Total'), _money(found['total'])),
          if (returned) ...[(tr('Returned'), _money(found['returned'])), (tr('Net'), _money(found['net']))],
          if (found['paid'] != null) (tr('Paid'), _money(found['paid'])),
          if (found['due'] != null) (tr('Due'), _money(found['due'])),
          if (found['expenses'] != null) ...[
            (tr('Linked expenses'), _money(found['expenses'])),
            (tr('Final cost'), _money(found['final_cost'])),
          ],
          if (found['cost'] != null) (tr('Cost'), _money(found['cost'])),
          if (profit != null) (tr('Profit'), _money(found['profit'])),
        ],
        tones: {
          if (due) tr('Due'): _sale ? Tone.good : Tone.bad,
          if (profit != null && profit != 0) tr('Profit'): profit > 0 ? Tone.good : Tone.bad,
        },
      ),
      if (status == 'unverified')
        Notice(
          tr('Entered before invoice allocation was switched on, so what was paid on it is not known here.'),
          tone: Tone.plain,
        ),
      _items(found, returned),
      if (returned && profit != null) Text(tr('Cost and profit are for the pieces that did not come back.')),
      if (returns.isNotEmpty) _returns(returns),
      if (paid.isNotEmpty || found['payments'] is List && !const {'', 'cash', 'unverified'}.contains(status))
        Section(
          title: tr('Payments applied'),
          icon: Icons.link,
          children: paid.isEmpty ? [Line(tr('No payment is applied yet.'))] : paid,
        ),
      if (linked.isNotEmpty) ...[
        Section(
          title: tr('Linked expenses'),
          icon: Icons.inventory_2_outlined,
          children: [
            for (final one in linked)
              Line(
                apart('${one['expense_party'] ?? ''}'),
                about: [
                  ltr('${one['reference_no'] ?? '#${one['voucher_id']}'}'),
                  _day(one['posted_on']),
                ].where((part) => part.isNotEmpty).join(' · '),
                figure: ltr(exact(amount(one['amount']))),
                tap: switch (Doc.of('${one['voucher_kind']}')) {
                  final doc? when desk.maySee(doc) => () => openPage(
                    context,
                    LinkedPage(desk: desk, doc: doc, number: units(one['voucher_id'])),
                  ),
                  _ => null,
                },
              ),
          ],
        ),
        Text(
          tr('Final cost is a management figure. The Inventory account and cost of goods sold stay at purchase cost.'),
        ),
      ],
      Details(tr('Details'), [(tr('Description'), '${found['description'] ?? ''}'), (tr('Entry By'), by)]),
    ];
  }

  Widget _items(Json found, bool returned) => Section(
    title: tr('Items'),
    icon: Icons.inventory_2_outlined,
    children: [
      for (final line in rowsOf(found['lines']))
        Piece(
          item: '${line['item_name'] ?? ''}',
          pieces: units(line['qty']),
          price: amount(line['unit_price']),
          about: [
            if (units(line['returned']) case final back when back > 0) '${tr('Returned')} ${grouped(back)}',
            if (line['profit'] != null) '${tr('Profit')} ${ltr(exact(amount(line['profit'])))}',
          ].join(' · '),
          serials: [
            if ('${line['note'] ?? ''}'.isNotEmpty) written('${line['note']}'),
            for (final one in rowsOf(line['serials']))
              [
                ltr('${one['serial'] ?? ''}'),
                if ('${one['comment'] ?? ''}'.isNotEmpty) '(${one['comment']})',
                if (one['returned'] == true) '– ${tr('Returned')}',
              ].join(' '),
          ],
        ),
    ],
  );

  Widget _returns(List<Json> returns) {
    final doc = _sale ? Doc.saleReturn : Doc.purchaseReturn;
    return Section(
      title: tr('Returns'),
      icon: Icons.assignment_return_outlined,
      children: [
        for (final one in returns)
          Line(
            numbered(doc, units(one['id'])),
            about: [
              _day(one['date']),
              piecesText(units(one['pieces'])),
              for (final line in rowsOf(one['lines'])) apart('${line['item_name'] ?? ''}'),
            ].where((part) => part.isNotEmpty).join(' · '),
            figure: ltr(exact(amount(one['amount']))),
            tap: desk.maySee(doc) ? () => openDocument(context, desk, doc, units(one['id'])) : null,
          ),
      ],
    );
  }

  /// What a customer paid at once, then the vouchers that are applied to it.
  List<Widget> _payments(Json found) => [
    for (final one in rowsOf(found['walk_in']))
      Line(
        one['method'] == 'bank' ? apart('${one['bank_name'] ?? ''}') : tr('Cash'),
        about: [_day(found['date']), ltr('${one['reference'] ?? ''}')].where((part) => part.isNotEmpty).join(' · '),
        figure: ltr(exact(amount(one['amount']))),
      ),
    for (final one in rowsOf(found['payments']))
      if (Doc.of('${one['kind']}') case final doc)
        Line(
          doc == null ? '${one['name']} ${ltr('#${one['id']}')}' : numbered(doc, units(one['id'])),
          about: [_day(one['date']), ltr('${one['reference'] ?? ''}')].where((part) => part.isNotEmpty).join(' · '),
          figure: ltr(exact(amount(one['amount']))),
          tap: doc != null && desk.maySee(doc) ? () => openDocument(context, desk, doc, units(one['id'])) : null,
        ),
  ];
}
