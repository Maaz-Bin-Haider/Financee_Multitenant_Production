import 'dart:async' show unawaited;

import 'package:material_ui/material_ui.dart';

import '../amounts.dart';
import '../api.dart';
import '../carried.dart';
import '../deals.dart' show piecesText;
import '../desk.dart';
import '../figures.dart' show rowsOf;
import '../language.dart';
import '../matcher.dart';
import '../reports.dart' show beginning, sumOf;
import '../stock_reports.dart';
import '../transfers.dart' show moveTone;
import '../unsaved.dart';
import 'asking.dart';
import 'document.dart' show Heading;
import 'entering.dart' show numbered;
import 'entry_parts.dart';
import 'files.dart';
import 'lists.dart' show DayLine, Note;
import 'parts.dart';
import 'period.dart';
import 'places.dart';
import 'scanner.dart';

StockReport? stockReportOf(Place place) => StockReport.values.where((one) => one.key == place.key).firstOrNull;

/// The way to one of these reports, the first of [any] this person may open;
/// null where they may open none.
VoidCallback? stockReport(BuildContext context, Desk desk, List<StockReport> any, String what) {
  final report = any.where((one) => Place.of(one.key)!.shownTo(desk.stage)).firstOrNull;
  return report == null || what.isEmpty
      ? null
      : () => openPage(context, StockReportPage(desk: desk, report: report, what: what));
}

/// The way to the ledger of a serial, the one that says the most.
VoidCallback? serialLedger(BuildContext context, Desk desk, String serial) => stockReport(context, desk, const [
  StockReport.ledger,
  StockReport.flag,
  StockReport.bought,
  StockReport.sold,
], serial);

/// One of the website's stock reports.
class StockReportPage extends StatefulWidget {
  const StockReportPage({super.key, required this.desk, required this.report, this.what = ''});

  final Desk desk;
  final StockReport report;

  /// Of which item or serial, when it is opened from a page about it.
  final String what;

  @override
  State<StockReportPage> createState() => _StockReportPageState();
}

typedef _Row = Widget Function();

class _StockReportPageState extends State<StockReportPage> with Asking {
  @override
  Desk get desk => widget.desk;
  StockReport get _report => widget.report;
  String get _today => desk.stage.today;
  Carried get _lists => desk.carried(_report.key);

  final _focus = FocusNode();
  late String _what = widget.what;
  DateTimeRange? _days;
  String _typed = '';

  /// The items whose pieces are shown.
  final _open = <String>{};
  StockTold? _told;

  @override
  void initState() {
    super.initState();
    if (_report.of == Of.item) unawaited(_lists.ask());
    if (_report.of != Of.all && _what.isEmpty) {
      WidgetsBinding.instance.addPostFrameCallback((_) => _focus.requestFocus());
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
    if (_report.of != Of.all && _what.isEmpty) return;
    final StockAsked question = (report: _report, what: _what, days: _days);
    Json? places, cost;
    var lost = false;
    hear(
      (until) async {
        if (_report.carries && !_lists.known) await _lists.ask();
        if (_report.carries && !_lists.known) throw const NoAnswer();
        // What stands beside a report does not keep it from being shown.
        Future<Json?> beside(String address, Map<String, String> query) async {
          try {
            final answer = await desk.session.ask(address, query: query, until: until);
            return answer.flag('ok') ? answer.body : null;
          } on NoAnswer {
            return null;
          }
        }

        final single = _report.of == Of.serial;
        final answer = desk.session.ask(
          _report.path,
          send: {
            if (_report.of == Of.item) 'item_name': question.what,
            if (single) 'serial': question.what,
            if (_report == StockReport.history) ...{
              'from_date': question.days == null ? beginning : isoDay(question.days!.start),
              'to_date': question.days == null ? _today : isoDay(question.days!.end),
            },
          },
          until: until,
        );
        await Future.wait<void>([
          answer,
          () async {
            if (!_lists.places || _report == StockReport.history) return;
            places = await beside('/stock-locations/reports/${single ? 'serial' : 'stock'}/', {
              'report': _report.address,
              if (single) 'serial': question.what,
              if (_report.of == Of.item) 'item': question.what,
            });
            lost = places == null;
          }(),
          () async {
            if (!single || !_lists.costs) return;
            cost = await beside('/landed-cost/lookup/serial-cost/', {
              'report': _report.address,
              'serial': question.what,
            });
          }(),
        ]);
        return answer;
      },
      (answer) {
        final told = StockTold.of(question, _today, answer, places: places, placesLost: lost, cost: cost);
        if (told == null) return false;
        _told = told;
        if (_report.lists && told.held.length == 1) _open.add(told.held.first.item);
        return true;
      },
    );
  }

  /// Another question: nothing of the last answer stays under it.
  void _change(void Function() change) {
    change();
    _told = null;
    _open.clear();
    load();
  }

  @override
  Widget build(BuildContext context) {
    final told = _told, title = Place.of(_report.key)!.label.now;
    final kept = told == null ? const <Json>[] : _kept(told);
    final lines = told == null ? const <_Row>[] : _lines(told, kept);
    return Scaffold(
      appBar: AppBar(
        title: FittedBox(fit: BoxFit.scaleDown, child: Text(title)),
        actions: [
          if (told != null && kept.isNotEmpty)
            FilesButton(
              desk,
              title: title,
              ticket: told.ticket,
              files: stockFiles(told, kept.length == told.rows.length ? null : kept),
            ),
        ],
      ),
      body: LongPage(
        refresh: () async => load(),
        head: [
          if (_report.of == Of.item) _picker(),
          if (_report.of == Of.serial)
            SerialAsk(desk: desk, focus: _focus, asked: _what, ask: (serial) => _change(() => _what = serial)),
          if (_report == StockReport.history)
            PeriodBox(days: _days, today: _today, none: tr('All dates'), choose: (days) => _change(() => _days = days)),
          if (_report.of == Of.item && _what.isEmpty)
            Nothing(tr('Choose an item, and its report shows here.'), icon: Icons.inventory_2_outlined),
          if (_report.of == Of.serial && _what.isEmpty)
            Nothing(tr('Type or scan a serial, and its story shows here.'), icon: Icons.qr_code_2),
          if (why case final why?) Retry(load, text: why.isEmpty ? null : why),
          if (asking && told == null) const Waiting(),
          if (told != null) ...[
            ..._summary(told, kept),
            if (told.placesLost)
              Notice(tr('The locations could not be loaded, so this report is shown without them.'), tone: Tone.warn),
            if (_report.of != Of.serial && (told.rows.length > 5 || _typed.isNotEmpty))
              FindBox(
                tr('Search this list…'),
                (text) => setState(() => _typed = text),
                key: ValueKey(_what),
                text: _typed,
              ),
            if (told.rows.isEmpty)
              Nothing(_nothing, icon: Icons.inbox_outlined)
            else if (kept.isEmpty)
              Nothing(tr('No entries match this query.'), icon: Icons.search_off),
            if (_report.of == Of.serial && told.rows.isNotEmpty) ..._piece(told),
          ],
        ],
        count: lines.length,
        line: (n) => lines[n](),
      ),
    );
  }

  String get _nothing => switch (_report.of) {
    Of.serial => tr('No piece with this serial was found.'),
    Of.item when _report == StockReport.detail => tr('Nothing of this item is in stock.'),
    _ => tr('No records found'),
  };

  Widget _picker() => ListenableBuilder(
    listenable: _lists,
    builder: (_, _) => PickBox<String>(
      label: tr('Item'),
      entries: _lists.names,
      picked: _what,
      pick: (name) {
        if (name == _what) return;
        if (name.isEmpty) {
          setState(() {
            _what = '';
            _told = null;
            _typed = '';
            askNothing();
          });
        } else {
          _change(() {
            _what = name;
            _typed = '';
          });
        }
      },
      focus: _focus,
      icon: Icons.inventory_2_outlined,
      waiting: !_lists.known && _lists.asking,
      again: _lists.failed && !_lists.known ? _lists.ask : null,
    ),
  );

  String _money(int cents) => ltr('${signOf(desk.stage.currency)} ${exact(cents)}');

  /// Those the search leaves, in the order of the server.
  List<Json> _kept(StockTold told) {
    if (wordsOf(_typed).isEmpty || _report.of == Of.serial) return told.rows;
    final entries = [
      if (_report.lists)
        for (final one in told.held)
          for (final row in one.rows) _entry(told, row, one.item)
      else
        for (final row in told.rows) _entry(told, row, '${row['item_name'] ?? ''}'),
    ];
    final found = {for (final one in find(entries, _typed)) one.record};
    return told.rows.where(found.contains).toList();
  }

  Entry<Json> _entry(StockTold told, Json row, String name) => Entry(
    row,
    name,
    also: [
      serialIn(row),
      commentIn(row),
      told.whereIs(serialIn(row)),
      for (final key in const ['brand', 'category', 'counterparty', 'serial_note', 'reserved_for']) '${row[key] ?? ''}',
      for (final key in const ['bill_id', 'document_id'])
        if (row[key] != null) '#${row[key]}',
      if (Moved.of(row['transaction_type']) case final kind?) kind.label.now,
    ],
  );

  // ── What stands over the lines ──────────────────────────────────

  List<Widget> _summary(StockTold told, List<Json> kept) {
    if (kept.isEmpty) return const [];
    int count(Iterable<Json> rows, String key) => rows.fold(0, (all, row) => all + units(row[key]));
    switch (_report) {
      case StockReport.stock:
        final kinds = kept.where((row) => units(row['quantity_in_stock']) != 0).length;
        final reserved = count(kept, 'reserved_on_drafts');
        return [
          Sums(
            [
              (tr('Items in stock'), grouped(kinds)),
              (tr('Pieces'), grouped(count(kept, 'quantity_in_stock'))),
              if (reserved != 0) (tr('Reserved on drafts'), grouped(reserved)),
            ],
            tones: {tr('Reserved on drafts'): Tone.warn},
          ),
        ];
      case StockReport.serials || StockReport.worth || StockReport.detail:
        final shown = _groups(told, kept);
        final cost = sumOf(kept, kept.first.containsKey('purchase_value') ? 'purchase_value' : 'purchase_price');
        return [
          Sums([
            if (_report != StockReport.detail) (tr('Items'), grouped(shown.length)),
            (tr('Pieces'), grouped(shown.fold(0, (all, one) => all + _pieces(one.$1, one.$2)))),
            if (_report == StockReport.worth) ...[
              (tr('Purchase cost'), _money(cost)),
              if (kept.first.containsKey('market_price')) (tr('Market value'), _money(sumOf(kept, 'market_price'))),
              if (kept.first.containsKey('final_cost')) ...[
                (tr('Linked expenses'), _money(sumOf(kept, 'linked_expenses'))),
                (tr('Final cost'), _money(sumOf(kept, 'final_cost'))),
              ],
            ],
          ]),
        ];
      case StockReport.history:
        int moved(Moved kind) => movesOf(kept).where((one) => one.kind == kind).fold(0, (all, one) => all + one.pieces);
        return [
          Sums([
            for (final kind in Moved.values)
              if (moved(kind) case final pieces when pieces != 0) (_moved(kind), grouped(pieces)),
          ]),
        ];
      case _:
        return const [];
    }
  }

  String _moved(Moved kind) => switch (kind) {
    Moved.purchase => tr('Bought'),
    Moved.sale => tr('Sold'),
    Moved.saleReturn => tr('Returned by customers'),
    Moved.purchaseReturn => tr('Returned to vendors'),
    Moved.reserved => tr('Reserved on drafts'),
  };

  // ── The lines ───────────────────────────────────────────────────

  List<_Row> _lines(StockTold told, List<Json> kept) => switch (_report) {
    StockReport.stock => [for (final row in kept) () => _stock(told, row)],
    // One item, whose name stands over it already.
    StockReport.detail => [
      for (final (_, rows) in _groups(told, kept))
        for (final row in rows)
          if (_hasMore(row)) () => _pieceLine(told, row),
    ],
    StockReport.serials || StockReport.worth => [
      for (final (one, rows) in _groups(told, kept)) ...[
        () => _group(one, rows),
        if (_shown(one))
          for (final row in rows)
            if (_hasMore(row)) () => _pieceLine(told, row, inside: true),
      ],
    ],
    StockReport.history => _history(kept),
    StockReport.lastPurchase || StockReport.lastSale => [for (final row in kept) () => _last(row)],
    _ => [for (final row in told.rows.reversed) () => _moveOfPiece(row)],
  };

  Widget _stock(StockTold told, Json row) {
    final name = '${row['item_name'] ?? ''}', count = units(row['quantity_in_stock']);
    final reserved = units(row['reserved_on_drafts']);
    return Line(
      apart(name),
      about: [
        [
          for (final key in const ['brand', 'category'])
            if ('${row[key] ?? ''}'.isNotEmpty) apart('${row[key]}'),
        ].join(' · '),
        [
          for (final (place, n) in told.spread(row))
            if (n != 0) beside(apart(place), ltr(grouped(n))),
        ].join(' · '),
      ].where((one) => one.isNotEmpty).join('\n'),
      figure: ltr(grouped(count)),
      tone: count == 0 ? Tone.bad : null,
      below: count == 0
          ? tr('Out of stock')
          : reserved != 0
          ? tr('%(n)s reserved', {'n': grouped(reserved)})
          : null,
      belowTone: count == 0 ? Tone.bad : Tone.warn,
      tap: stockReport(context, desk, const [StockReport.detail, StockReport.history], name),
    );
  }

  /// The items of a list, each with the pieces that are left of it.
  List<(Held, List<Json>)> _groups(StockTold told, List<Json> kept) {
    final left = kept.toSet();
    return [
      for (final one in told.held)
        if (one.rows.where(left.contains).toList() case final rows when rows.isNotEmpty) (one, rows),
    ];
  }

  /// An item kept by quantity may be one line without a serial, or one of so
  /// many pieces of a bill.
  int _pieces(Held one, List<Json> rows) => rows.length == one.rows.length
      ? one.count
      : rows.fold(0, (all, row) => all + (row['pieces'] == null ? 1 : units(row['pieces'])));

  bool _hasMore(Json row) => serialIn(row).isNotEmpty || row['bill_id'] != null;

  /// A search opens what it finds.
  bool _shown(Held one) => _open.contains(one.item) || wordsOf(_typed).isNotEmpty;

  Widget _group(Held one, List<Json> rows) {
    final more = rows.any(_hasMore), worth = _report == StockReport.worth, all = Held(one.item, one.count, rows);
    final pieces = piecesText(_pieces(one, rows));
    return Line(
      apart(one.item),
      strong: true,
      about: worth ? pieces : null,
      figure: worth ? ltr(exact(all.cost)) : pieces,
      below: switch (all.finalCost) {
        final cost? when worth && cost != all.cost => '${tr('Final cost')} ${ltr(exact(cost))}',
        _ => null,
      },
      open: more ? _shown(one) : null,
      tap: more ? () => setState(() => _open.remove(one.item) || _open.add(one.item)) : null,
    );
  }

  /// One piece, or the pieces of one bill.
  Widget _pieceLine(StockTold told, Json row, {bool inside = false}) {
    final serial = serialIn(row), bill = row['bill_id'] == null ? null : units(row['bill_id']);
    final pieces = units(row['pieces']), age = row['age_in_days'], reserved = '${row['reserved_for'] ?? ''}';
    final price = amount(row['purchase_price']), whole = amount(row['purchase_value'] ?? row['purchase_price']);
    final cost = row['final_cost'] == null ? whole : amount(row['final_cost']);
    final worth = _report == StockReport.worth;
    return Line(
      serial.isNotEmpty ? ltr(serial) : numbered(Doc.purchase, bill!),
      inside: inside,
      about: [
        [
          if (serial.isNotEmpty && bill != null) numbered(Doc.purchase, bill),
          if (dayIn(row['bill_date']) case final day?) nearDay(day, _today),
          if (pieces > 1) '${piecesText(pieces)} × ${ltr(exact(price))}',
          if (age != null) counted(units(age), const Phrase('1 day old'), const Phrase('%(n)s days old')),
          if (commentIn(row) case final comment when comment.isNotEmpty) apart(comment),
        ].join(' · '),
        told.whereIs(serial),
        if (reserved.isNotEmpty)
          '${tr('Reserved for')} ${apart(reserved)}${row['reserved_on_draft'] == null ? '' : ' · ${numbered(Doc.draft, units(row['reserved_on_draft']))}'}',
      ].where((text) => text.isNotEmpty).join('\n'),
      figure: worth ? ltr(exact(whole)) : null,
      below: !worth
          ? null
          : cost != whole
          ? '${tr('Final cost')} ${ltr(exact(cost))}'
          : row['market_price'] != null
          ? '${tr('Market')} ${ltr(exact(amount(row['market_price'])))}'
          : null,
      tap: serial.isNotEmpty
          ? serialLedger(context, desk, serial)
          : desk.maySee(Doc.purchase)
          ? () => openDocument(context, desk, Doc.purchase, bill!)
          : null,
    );
  }

  /// What moved, under its months.
  List<_Row> _history(List<Json> kept) {
    final lines = <_Row>[];
    String? last;
    for (final one in movesOf(kept)) {
      final day = dayIn(one.day), month = day?.substring(0, 7);
      if (month != null && month != last) {
        last = month;
        lines.add(() => DayLine(fullMonth(day!)));
      }
      lines.add(() => _move(one));
    }
    return lines;
  }

  static const _few = 3;

  Widget _move(Move one) {
    final Move(:kind, :doc, :number, :serials, :pieces) = one;
    final into = kind == Moved.purchase || kind == Moved.saleReturn, linked = one.linked;
    final word = isOpening(one.party) ? tr('Opening Stock') : kind?.label.now ?? '${one.row['transaction_type']}';
    return Line(
      number == null ? word : '$word ${ltr('#$number')}',
      about: [
        [
          if (dayIn(one.day) case final day?) shortDay(day),
          if (one.party.isNotEmpty && !isOpening(one.party)) apart(one.party),
        ].join(' · '),
        if (serials.isNotEmpty)
          [
            serials.take(_few).map((row) => ltr(serialIn(row))).join(', '),
            if (serials.length > _few) tr('and %(n)s more', {'n': serials.length - _few}),
          ].join(' '),
        if (one.note.isNotEmpty) '${tr('Serial')} ${ltr(one.note)}',
        if (linked != 0) '${tr('Linked expenses')} ${ltr(exact(linked))}',
      ].join('\n'),
      figure: ltr('${into ? '+' : '−'}${grouped(pieces)}'),
      below: ltr(pieces == 1 ? exact(one.price) : '× ${exact(one.price)}'),
      tap: doc != null && number != null && desk.maySee(doc)
          ? () => openDocument(context, desk, doc, number)
          : serials.length == 1
          ? serialLedger(context, desk, serialIn(serials.single))
          : serials.isNotEmpty
          ? () => _serialsOf(word, one)
          : null,
    );
  }

  /// The pieces of a line that names no document, each with its ledger.
  void _serialsOf(String word, Move one) => showSheet(
    context,
    '$word · ${piecesText(one.pieces)}',
    (sheet) => [
      for (final row in one.serials)
        Line(
          ltr(serialIn(row)),
          icon: Icons.qr_code_2,
          about: commentIn(row),
          tap: switch (serialLedger(context, desk, serialIn(row))) {
            final open? => () {
              Navigator.of(sheet).pop();
              open();
            },
            null => null,
          },
        ),
    ],
  );

  Widget _last(Json row) {
    final sale = _report == StockReport.lastSale, name = '${row['item_name'] ?? ''}';
    final day = dayIn(row[sale ? 'last_sale_date' : 'last_purchase_date']);
    return Line(
      apart(name),
      about: [
        for (final key in const ['brand', 'category'])
          if ('${row[key] ?? ''}'.isNotEmpty) apart('${row[key]}'),
      ].join(' · '),
      figure: day == null ? '—' : ltr(exact(amount(row[sale ? 'last_sale_price' : 'last_purchase_price']))),
      below: day != null
          ? nearDay(day, _today)
          : sale
          ? tr('Never sold')
          : tr('Never bought'),
      belowTone: day == null ? Tone.warn : null,
      tap: stockReport(context, desk, const [StockReport.history], name),
    );
  }

  // ── One piece ───────────────────────────────────────────────────

  /// What it is, how it stands, what it cost and where it is.
  List<Widget> _piece(StockTold told) {
    final first = told.rows.first, last = told.rows.last, comment = commentIn(first);
    final reserved = told.rows.where((row) => Moved.of(row['particulars']) == Moved.reserved).lastOrNull;
    final (state, tone) = switch (_report) {
      // These two hold one side of its story, and not how it stands now.
      StockReport.bought || StockReport.sold => ('', null),
      _ when units(last['balance']) <= 0 => switch (Moved.of(last['particulars'])) {
        Moved.purchaseReturn => (tr('Returned to vendor'), null),
        _ => (tr('Sold'), null),
      },
      _ when reserved != null => (
        tr('In stock, reserved for %(name)s', {'name': '${reserved['party_name'] ?? ''}'}),
        Tone.warn,
      ),
      _ => (tr('In stock'), Tone.good),
    };
    return [
      Heading(
        name: ltr('${first['serial_number']}'),
        about: [apart('${first['item_name'] ?? ''}'), if (comment.isNotEmpty) apart(comment)].join(' · '),
      ),
      if (state.isNotEmpty) Notice(state, tone: tone ?? Tone.plain),
      if (told.cost case final cost?) _cost(cost),
      if (told.piece case final piece?) _whereabouts(piece),
      Titled(tr('Its story'), icon: Icons.history, about: tr('Newest first')),
    ];
  }

  Widget _moveOfPiece(Json row) {
    final kind = Moved.of(row['particulars']), party = '${row['party_name'] ?? ''}', opening = isOpening(party);
    final number = int.tryParse('${row['reference'] ?? ''}'), doc = opening ? Doc.openingStock : kind?.doc;
    final sale = row['sale_price'],
        price = kind == Moved.sale || kind == Moved.saleReturn ? sale : row['purchase_price'];
    final profit = row['profit'];
    return Line(
      [
        opening ? tr('Opening Stock') : kind?.label.now ?? '${row['particulars']}',
        if (number != null) ltr('#$number'),
      ].join(' '),
      icon: switch (kind) {
        Moved.purchase => Icons.shopping_bag_outlined,
        Moved.sale => Icons.shopping_cart_checkout,
        Moved.saleReturn => Icons.assignment_return_outlined,
        Moved.purchaseReturn => Icons.assignment_returned_outlined,
        _ => Icons.edit_note,
      },
      about: [
        if (dayIn(row['txn_date']) case final day?) shortDay(day),
        if (party.isNotEmpty && !opening) apart(party),
      ].join(' · '),
      figure: price == null ? null : ltr(exact(amount(price))),
      below: profit == null || kind != Moved.sale
          ? null
          : '${amount(profit) < 0 ? tr('Loss') : tr('Profit')} ${ltr(exact(amount(profit).abs()))}',
      belowTone: profit == null ? null : toneOf(amount(profit)),
      tap: number != null && doc != null && desk.maySee(doc) ? () => openDocument(context, desk, doc, number) : null,
    );
  }

  Widget _cost(Json cost) {
    final lines = costLines(cost), none = rowsOf(cost['expenses']).isEmpty;
    return Section(
      title: tr('Cost of this piece'),
      icon: Icons.sell_outlined,
      children: [
        for (final one in lines)
          Line(
            apart(one.name),
            strong: one.strong,
            about: one.doc == null
                ? null
                : [
                    if (one.word.isEmpty) numbered(one.doc!, one.number) else one.word,
                    if (one.day case final day?) shortDay(day),
                  ].join(' · '),
            figure: ltr(exact(one.cents)),
            tone: one.name == tr('Margin on purchase cost') || one.name == tr('Margin after linked expenses')
                ? toneOf(one.cents)
                : null,
            tap: one.doc != null && one.number != 0 && desk.maySee(one.doc!)
                ? () => openDocument(context, desk, one.doc!, one.number)
                : null,
          ),
        Note(
          none
              ? tr('No expense is attached to this piece.')
              : tr(
                  'Final cost is a management figure. The Inventory account and cost of goods sold stay at purchase cost.',
                ),
        ),
      ],
    );
  }

  Widget _whereabouts(Json piece) {
    final moves = rowsOf(piece['moves']);
    return Section(
      title: tr('Location of this piece'),
      icon: Icons.warehouse_outlined,
      children: [
        for (final (name, value) in placeFacts(piece))
          if (value.isNotEmpty) Line(name, figure: value),
        if (moves.isEmpty)
          Note(tr('This piece has not been shipped.'))
        else
          for (final one in moves)
            Line(
              ltr('${one['transfer_no']}'),
              icon: Icons.local_shipping_outlined,
              iconTone: moveTone(one['state']),
              about: [
                tr('%(value0)s to %(value1)s', {'value0': '${one['from']}', 'value1': '${one['to']}'}),
                if (dayIn(one['ship_date']) case final day?) shortDay(day),
              ].join(' · '),
              figure: moveOf(one),
              tone: moveTone(one['state']),
              below: switch (dayIn(one['received_on'])) {
                final day? => shortDay(day),
                null => null,
              },
              tap: desk.maySee(Doc.transfer)
                  ? () => openDocument(context, desk, Doc.transfer, units(one['transfer_id']))
                  : null,
            ),
      ],
    );
  }
}

/// Which serial: typed, or read by the camera.
class SerialAsk extends StatefulWidget {
  const SerialAsk({super.key, required this.desk, required this.focus, required this.asked, required this.ask});

  final Desk desk;
  final FocusNode focus;
  final String asked;
  final ValueChanged<String> ask;

  @override
  State<SerialAsk> createState() => _SerialAskState();
}

class _SerialAskState extends State<SerialAsk> {
  late final _text = TextEditingController(text: widget.asked);

  @override
  void dispose() {
    _text.dispose();
    super.dispose();
  }

  void _ask(String typed) {
    final serial = typed.trim();
    if (serial.isEmpty) return;
    _text.text = serial;
    widget.focus.unfocus();
    widget.ask(serial);
  }

  Future<void> _scan() async {
    String? read;
    final scanner = MaterialPageRoute<bool>(
      fullscreenDialog: true,
      builder: (page) => ScannerPage(
        phone: widget.desk.phone,
        title: tr('Scan a serial'),
        add: (serial) async {
          // One is enough.
          if (read == null) {
            read = serial;
            Navigator.of(page).pop();
          }
          return (text: serial, tone: Tone.good);
        },
      ),
    );
    final type = await Navigator.of(context).push(scanner);
    if (!mounted) return;
    if (read case final serial?) {
      _ask(serial);
    } else if (type == true) {
      widget.focus.requestFocus();
    }
  }

  @override
  Widget build(BuildContext context) => Column(
    crossAxisAlignment: CrossAxisAlignment.stretch,
    spacing: 12,
    children: [
      Semantics(
        container: true,
        child: TextField(
          controller: _text,
          focusNode: widget.focus,
          onSubmitted: _ask,
          textInputAction: TextInputAction.search,
          autocorrect: false,
          enableSuggestions: false,
          textCapitalization: TextCapitalization.characters,
          textDirection: TextDirection.ltr,
          decoration: InputDecoration(
            labelText: tr('Serial'),
            prefixIcon: const Icon(Icons.qr_code_2),
            suffixIcon: TextFieldTapRegion(
              child: IconButton(
                onPressed: () => _ask(_text.text),
                tooltip: tr('Search'),
                icon: const Icon(Icons.search),
              ),
            ),
          ),
        ),
      ),
      FilledButton.tonalIcon(
        style: softStyle(context),
        onPressed: _scan,
        icon: const Icon(Icons.qr_code_scanner),
        label: Text(tr('Scan with the camera')),
      ),
    ],
  );
}
