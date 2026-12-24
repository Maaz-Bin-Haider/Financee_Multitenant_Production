import 'package:material_ui/material_ui.dart';

import '../amounts.dart';
import '../api.dart';
import '../desk.dart';
import '../figures.dart' show rowsOf;
import '../finder.dart' show Names;
import '../language.dart';
import '../masters.dart';
import '../matcher.dart';
import '../session.dart';
import '../stock_reports.dart' show StockReport;
import '../unsaved.dart';
import 'asking.dart';
import 'document.dart';
import 'entering.dart';
import 'parts.dart';
import 'places.dart';
import 'reports.dart' show ledgerOf;
import 'stock_reports.dart' show stockReport;
import 'tiles.dart' show OldLine;

/// All parties, or all items: the latest first, and searched as each letter is
/// typed.
class MastersPage extends StatefulWidget {
  const MastersPage({super.key, required this.desk, required this.doc});

  final Desk desk;
  final Doc doc;

  @override
  State<MastersPage> createState() => _MastersPageState();
}

class _MastersPageState extends State<MastersPage> {
  Desk get _desk => widget.desk;
  bool get _party => widget.doc == Doc.party;
  Names get _names => _party ? Names.parties : Names.items;

  List<Entry<Json>>? _rows;
  bool _failed = false;
  int _asked = 0;
  String _typed = '';

  /// Only the parties of one kind; null for all.
  String? _kind;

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

  /// When the list is from, where it is not from the server just now.
  DateTime? _old;
  bool _asking = false;

  Future<void> _load() async {
    final asking = ++_asked;
    _asking = true;
    setState(() => _failed = false);
    void take(Answer? answer) {
      if (!mounted || asking != _asked) return;
      setState(() {
        if (answer?.body[_names.name] case final List<dynamic> list when answer!.done) {
          _old = answer.at;
          _rows = [
            for (final row in rowsOf(list))
              Entry(
                row,
                '${row[_names.called] ?? ''}',
                also: [
                  for (final key in _party ? const ['contact_info', 'address'] : _names.also) '${row[key] ?? ''}',
                ],
              ),
          ];
        } else {
          _failed = true;
        }
      });
    }

    Answer? answer;
    try {
      answer = await _desk.session.ask(widget.doc.history, early: take);
    } on NoAnswer {
      // Told below.
    }
    _asking = false;
    take(answer);
  }

  /// The kinds there are, in the website's order.
  Map<String, int> get _kinds {
    final found = <String, int>{};
    for (final row in _rows ?? const <Entry<Json>>[]) {
      found.update('${row.record['party_type']}', (n) => n + 1, ifAbsent: () => 1);
    }
    return {
      for (final kind in {'Both', 'Customer', 'Vendor', 'Expense', ...found.keys}) kind: ?found[kind],
    };
  }

  @override
  Widget build(BuildContext context) {
    final all = _rows, words = wordsOf(_typed), kinds = _party ? _kinds : const <String, int>{};
    final kept = [
      for (final row in all ?? const <Entry<Json>>[])
        if (_kind == null || row.record['party_type'] == _kind) row,
    ];
    final rows = words.isEmpty ? kept : find(kept, _typed);
    return Scaffold(
      appBar: AppBar(
        title: FittedBox(fit: BoxFit.scaleDown, child: Text(widget.doc.past.now)),
      ),
      floatingActionButton: _desk.mayAdd(widget.doc)
          ? FloatingActionButton.extended(
              onPressed: () => start(context, _desk, widget.doc),
              icon: Icon(_party ? Icons.person_add_alt : Icons.add),
              label: Text(_party ? tr('Add Party') : tr('Add Item')),
            )
          : null,
      body: LongPage(
        refresh: _load,
        head: [
          FindBox(_party ? tr('Search a name') : tr('Search an item'), (text) => setState(() => _typed = text)),
          if (kinds.length > 1)
            Choices<String?>(
              [null, ...kinds.keys],
              now: _kind,
              inset: 0,
              label: (kind) =>
                  kind == null ? '${tr('All')} ${grouped(all!.length)}' : '${partyKind(kind)} ${grouped(kinds[kind]!)}',
              choose: (kind) => setState(() => _kind = kind),
            )
          else if (all != null && all.isNotEmpty)
            Text(
              _party
                  ? counted(all.length, const Phrase('1 party'), const Phrase('%(n)s parties'))
                  : counted(all.length, const Phrase('1 item'), const Phrase('%(n)s items')),
            ),
          if (_failed)
            Retry(_load, text: unread(_desk))
          else if (_old case final old? when !_asking)
            OldLine(old, _load),
          if (!_failed && all == null) const Waiting(),
          if (all != null && rows.isEmpty)
            words.isNotEmpty
                ? Nothing(tr('No entries match this query.'), icon: Icons.search_off)
                : Nothing(tr('Nothing here yet.'), icon: _party ? Icons.people_outline : Icons.smartphone),
        ],
        count: rows.length,
        line: (n) => _line(rows[n], words),
      ),
    );
  }

  Widget _line(Entry<Json> one, List<String> words) {
    final row = one.record, theme = Theme.of(context);
    final about = _party
        ? [partyKind('${row['party_type'] ?? ''}'), '${row['contact_info'] ?? ''}']
        : [
            '${row['brand'] ?? ''}',
            '${row['category'] ?? ''}',
            '${row['item_code'] ?? ''}',
            if (row['stock_kept'] case final String kept) stockKept(kept),
          ];
    final price = _party ? 0 : amount(row['sale_price']);
    return ListTile(
      leading: Stamp(_party ? Icons.person_outline : Icons.smartphone),
      title: Marked(one.name, words),
      subtitle: Text(about.where((part) => part.isNotEmpty).map(apart).join(' · ')),
      trailing: price == 0
          ? null
          : Text(
              ltr(exact(price)),
              style: theme.textTheme.bodyLarge?.copyWith(fontFeatures: const [FontFeature.tabularFigures()]),
            ),
      onTap: () => openDocument(context, _desk, widget.doc, units(row[_names.id]), name: one.name),
    );
  }
}

/// What can be entered for a party of that kind, as the website's search offers
/// it (`ACTIONS` of spotlight/policy.py).
List<(IconData, String, VoidCallback)> _entriesWith(BuildContext context, Desk desk, String name, String kind) => [
  for (final (doc, icon, kinds) in const [
    (Doc.receipt, Icons.call_received, ['Customer', 'Vendor', 'Both', 'Expense']),
    (Doc.payment, Icons.call_made, ['Customer', 'Vendor', 'Both', 'Expense']),
    (Doc.sale, Icons.shopping_cart_checkout, ['Customer', 'Both']),
    (Doc.purchase, Icons.shopping_bag_outlined, ['Vendor', 'Both']),
    (Doc.draft, Icons.edit_note, ['Customer', 'Both']),
  ])
    if (kinds.contains(kind) && desk.mayAdd(doc)) (icon, doc.fresh.now, () => start(context, desk, doc, party: name)),
];

/// A party or an item that is known by its number alone, as Team Activity keeps
/// it: the server opens one by its name.
class NumberedMaster extends StatefulWidget {
  const NumberedMaster({super.key, required this.desk, required this.doc, required this.number});

  final Desk desk;
  final Doc doc;
  final int number;

  @override
  State<NumberedMaster> createState() => _NumberedMasterState();
}

class _NumberedMasterState extends State<NumberedMaster> with Asking {
  @override
  Desk get desk => widget.desk;

  String? _name;

  @override
  void initState() {
    super.initState();
    load();
  }

  @override
  void load() {
    if (_name != null) return; // its own page asks for the rest
    final names = widget.doc == Doc.party ? Names.parties : Names.items;
    hear((until, early) => desk.session.ask(widget.doc.history, until: until, early: early), (answer) {
      final one = rowsOf(answer.body[names.name]).where((row) => units(row[names.id]) == widget.number).firstOrNull;
      if (one != null) _name = '${one[names.called]}';
      return answer.done && one != null;
    });
  }

  @override
  Widget build(BuildContext context) => _name != null
      ? MasterPage(desk: desk, doc: widget.doc, number: widget.number, name: _name!)
      : Scaffold(
          appBar: AppBar(title: Text('${widget.doc.named.now} ${ltr('#${widget.number}')}')),
          body: PageBody(children: [why == null ? const Waiting() : Retry(load)]),
        );
}

/// One party or item: what is known of it, what can be entered for it, and the
/// way to change it.
class MasterPage extends StatelessWidget {
  const MasterPage({
    super.key,
    required this.desk,
    required this.doc,
    required this.number,
    required this.name,
    this.known = const [],
    this.opened,
    this.said,
  });

  final Desk desk;
  final Doc doc;
  final int number;

  /// What it is opened by.
  final String name;

  /// What the page it was opened from knows of it: its balance, or its stock.
  final List<(String, String)> known;

  /// When it has only just been saved, and what to say about it.
  final Opened? opened;
  final String? said;

  @override
  Widget build(BuildContext context) => DocumentPage(
    desk: desk,
    doc: doc,
    number: number,
    called: (document) => doc.namesIn(document).first,
    asked: {'search_name': exactly(name)},
    opened: opened,
    said: said,
    shown: doc == Doc.party ? _party : _item,
  );

  Widget _edit(BuildContext context, Shown shown) => PageButton(
    Icons.edit_outlined,
    tr('Edit'),
    () => startChange(context, desk, MasterEntry.edit(doc, shown.opened)),
    busy: shown.busy,
  );

  List<Widget> _party(BuildContext context, Shown shown) {
    final party = shown.opened.document, called = '${party['party_name']}', kind = '${party['party_type'] ?? ''}';
    final use = '${party['secondary_account_type'] ?? ''}';
    final acts = [
      if (ledgerOf(context, desk, called) case final open?) (Icons.menu_book_outlined, tr('Ledger'), open),
      ..._entriesWith(context, desk, called, kind),
    ];
    return [
      Heading(name: called, about: [partyKind(kind), if (use.isNotEmpty) partyUse(use)].join(' · ')),
      Details(tr('Details'), [
        for (final (name, text) in known) (name, text),
        (tr('Contact Info'), '${party['contact_info'] ?? ''}'),
        (tr('Address'), '${party['address'] ?? ''}'.replaceAll('\r\n', '\n')),
        (tr('Opening Balance'), openedWith(party, desk.stage.currency)),
        (tr('Entry By'), '${party['created_by_username'] ?? ''}'),
      ]),
      if (acts.isNotEmpty) _acts(context, acts),
      if (desk.mayChange(doc)) _edit(context, shown),
    ];
  }

  List<Widget> _item(BuildContext context, Shown shown) {
    final item = shown.opened.document, price = amount(item['sale_price']);
    final acts = [
      for (final report in const [StockReport.detail, StockReport.history])
        if (stockReport(context, desk, [report], '${item['item_name']}') case final open?)
          if (Place.of(report.key) case final place?) (place.icon, place.label.now, open),
    ];
    return [
      Heading(
        name: '${item['item_name']}',
        about: [item['brand'], item['category']].where((one) => one != null && one != '').join(' · '),
      ),
      Details(tr('Details'), [
        for (final (name, text) in known) (name, text),
        (tr('Sale price'), price == 0 ? '' : ltr('${signOf(desk.stage.currency)} ${exact(price)}')),
        (tr('Item Code'), '${item['item_code'] ?? ''}'),
        (tr('Storage'), '${item['storage'] ?? ''}'),
        (tr('Entry By'), '${item['created_by_username'] ?? ''}'),
      ]),
      if (desk.stage.stock == Stock.mixed)
        KeptBox(
          key: ObjectKey(item),
          desk: desk,
          number: number,
          shown: (kept) => Section(
            title: tr('Stock kept'),
            icon: Icons.inventory_2_outlined,
            children: [Line(stockKept(kept.quantity ? 'quantity' : 'serial'))],
          ),
        ),
      if (acts.isNotEmpty) _acts(context, acts),
      if (desk.mayChange(doc)) _edit(context, shown),
    ];
  }

  Widget _acts(BuildContext context, List<(IconData, String, VoidCallback)> acts) => Section(
    title: tr('What do you want to do?'),
    icon: Icons.bolt_outlined,
    children: [
      for (final (icon, label, act) in acts)
        ListTile(
          leading: Stamp(
            icon,
            tone: switch (icon) {
              Icons.call_received => Tone.good,
              Icons.call_made => Tone.bad,
              _ => null,
            },
          ),
          title: Text(label),
          onTap: act,
        ),
    ],
  );
}

/// How the stock of an item is kept, and whether that can still be changed: a
/// company that keeps some by serial number and others by quantity is asked.
class KeptBox extends StatelessWidget {
  const KeptBox({super.key, required this.desk, required this.number, required this.shown});

  final Desk desk;
  final int number;
  final Widget Function(({bool quantity, bool bought}) kept) shown;

  @override
  Widget build(BuildContext context) => Fetched<({bool quantity, bool bought})>(
    ask: () async {
      final answer = await desk.session.ask('/items/stock-kept/', query: {'id': '$number'});
      return switch (answer.body) {
        {'by_quantity': final bool quantity, 'bought': final bool bought} when answer.code == 200 => (
          quantity: quantity,
          bought: bought,
        ),
        _ => null,
      };
    },
    shown: shown,
  );
}
