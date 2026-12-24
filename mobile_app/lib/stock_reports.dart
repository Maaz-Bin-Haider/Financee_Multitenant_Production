import 'package:material_ui/material_ui.dart' show DateTimeRange;

import 'amounts.dart';
import 'api.dart';
import 'figures.dart' show rowsOf;
import 'files.dart';
import 'language.dart';
import 'reports.dart';
import 'shelf.dart';
import 'transfers.dart' show moveState;
import 'unsaved.dart' show Doc;

/// What a stock report is of.
enum Of { all, item, serial }

/// The website's stock reports. Every figure is the server's; the files are
/// made of the same rows as the website makes them of (static/js/stock_reports.js
/// and what stands beside it), which test/website_cases.json holds.
enum StockReport {
  stock('stock', 'stock-summary'),
  serials('stock_serial', 'stock-report'),
  worth('worth', 'stock-worth-report'),
  history('history', 'item-history', Of.item),
  detail('detail', 'item-detail', Of.item),
  ledger('serial', 'serial-ledger', Of.serial),
  flag('serial_flag', 'serial-ledger-sold-flag', Of.serial),
  bought('serial_purchase', 'serial-ledger-purchase-only', Of.serial),
  sold('serial_sale', 'serial-ledger-sale-only', Of.serial),
  lastPurchase('last_purchase', 'item-last-purchase'),
  lastSale('last_sale', 'item-last-sale');

  const StockReport(this.key, this.address, [this.of = Of.all]);

  /// Its page's name (lib/screens/places.dart).
  final String key;
  final String address;
  final Of of;

  String get path => '/accountsReports/$address/';

  /// Whether the locations of its pieces, or the cost of its piece, can stand
  /// beside it: what the server says about it is carried by its page.
  bool get carries => const {stock, serials, history, detail, ledger, flag, bought, sold}.contains(this);
  bool get lists => const {serials, worth, detail}.contains(this);
}

/// What was asked: of which item or serial, and of which days (no days: all).
typedef StockAsked = ({StockReport report, String what, DateTimeRange? days});

/// The question as the server is asked it.
Reading askedOfStock(StockAsked asked, String today) => reading(
  asked.report.path,
  send: {
    if (asked.report.of == Of.item) 'item_name': asked.what,
    if (asked.report.of == Of.serial) 'serial': asked.what,
    if (asked.report == StockReport.history) ...{
      'from_date': asked.days == null ? beginning : isoDay(asked.days!.start),
      'to_date': asked.days == null ? today : isoDay(asked.days!.end),
    },
  },
);

/// Where the pieces in it are, for a company that keeps its stock by location.
Reading sitesOf(StockAsked asked) => reading(
  '/stock-locations/reports/${asked.report.of == Of.serial ? 'serial' : 'stock'}/',
  query: {
    'report': asked.report.address,
    if (asked.report.of == Of.serial) 'serial': asked.what,
    if (asked.report.of == Of.item) 'item': asked.what,
  },
);

/// What the server answered to it.
class StockTold {
  StockTold._(this.asked, this.today, this.rows, this.ticket, this.places, this.placesLost, this.piece, this.cost);

  /// Null for an answer that is no report. [places] is the answer about where
  /// the pieces are, [cost] the one about what the piece cost in the end; both
  /// null where nobody asked, and [placesLost] where no answer came.
  static StockTold? of(
    StockAsked asked,
    String today,
    Answer answer, {
    Json? places,
    bool placesLost = false,
    Json? cost,
  }) {
    final data = answer.data;
    if (data is! List) return null;
    final single = asked.report.of == Of.serial;
    return StockTold._(
      asked,
      today,
      rowsOf(data),
      answer.ticket,
      single ? null : places,
      placesLost && !single && data.isNotEmpty,
      switch (places) {
        {'history': final Json history} when single => history,
        _ => null,
      },
      switch (cost) {
        {'cost': final Json cost} => cost,
        _ => null,
      },
    );
  }

  final StockAsked asked;
  final String today;
  final List<Json> rows;
  final String? ticket;

  /// Where the pieces of a list are, and whether that could not be found out.
  final Json? places;
  final bool placesLost;

  /// Where one piece is and has been, and what it cost.
  final Json? piece;
  final Json? cost;

  StockReport get report => asked.report;
  String get from => switch (asked.days) {
    final days? => isoDay(days.start),
    null => beginning,
  };
  String get to => switch (asked.days) {
    final days? => isoDay(days.end),
    null => today,
  };

  /// How many of an item are at each location, and on their way.
  List<(String, int)> spread(Json row) => [
    if (places?['items'] case final Json items)
      for (final (key, name) in _spots) (name, units((items['${row['item_id']}'] as Json?)?[key])),
  ];

  List<(String, String)> get _spots => [
    if (places?['items'] is Json) ...[
      for (final one in rowsOf(places!['locations'])) ('${one['id']}', '${one['name']}'),
      ('moving', tr('In shipping')),
    ],
  ];

  /// Where a piece of a list is, or on its way to.
  String whereIs(Object? serial) {
    for (final one in (places?['serials'] as List? ?? const []).cast<List<Object?>>()) {
      if ('${one[0]}' != '$serial') continue;
      final names = places!['locations'] as Json;
      return one[2] == null
          ? '${names['${one[1]}'] ?? ''}'
          : headingTo('${names['${one[2]}'] ?? ''}', '${one[3] ?? ''}');
    }
    return '';
  }

  /// What its lists hold under each item.
  late final List<Held> held = heldIn(rows);
}

/// Where a piece in shipping will arrive, and on which transfer.
String headingTo(String place, String transfer) => [
  tr('In shipping to %(location)s', {'location': place}),
  if (transfer.isNotEmpty) ltr(transfer),
].join(' · ');

/// One item of a list, with its pieces, or the bills they are of. The server
/// names it in its first row only.
class Held {
  Held(this.item, this.count, this.rows);

  final String item;
  final int count;
  final List<Json> rows;

  /// What they cost, what they would be sold for, and what they cost with the
  /// expenses attached to them.
  int get cost => _of('purchase_value', 'purchase_price');
  int? get market => rows.first.containsKey('market_price') ? sumOf(rows, 'market_price') : null;
  int? get finalCost => rows.first.containsKey('final_cost') ? sumOf(rows, 'final_cost') : null;

  int _of(String key, String other) => sumOf(rows, rows.first.containsKey(key) ? key : other);
}

String _nameIn(Json row) => '${row['item_name'] ?? row['item_name_out'] ?? ''}';

List<Held> heldIn(List<Json> rows) {
  final found = <Held>[];
  for (final row in rows) {
    final name = _nameIn(row);
    if (found.isEmpty || name.isNotEmpty) {
      found.add(Held(name, units(row['quantity'] ?? row['quantity_out']), [row]));
    } else {
      found.last.rows.add(row);
    }
  }
  return found;
}

/// The serial of a row, or empty for pieces that have none to show.
String serialIn(Json row) => '${row['serial_number'] ?? row['serial_number_out'] ?? ''}';
String commentIn(Json row) => '${row['serial_comment'] ?? row['serial_comment_out'] ?? ''}'.trim();

/// What happened to a piece, by the books' word for it.
enum Moved {
  purchase(Phrase('Purchase'), Doc.purchase),
  sale(Phrase('Sale'), Doc.sale),
  saleReturn(Phrase('Sale Return'), Doc.saleReturn),
  purchaseReturn(Phrase('Purchase Return'), Doc.purchaseReturn),
  reserved(Phrase('Reserved on a draft'), Doc.draft);

  const Moved(this.label, this.doc);

  final Phrase label;
  final Doc doc;

  static Moved? of(Object? word) => switch ('$word'.toUpperCase()) {
    'PURCHASE' => purchase,
    'SALE' => sale,
    'SALE RETURN' || 'SALES RETURN' => saleReturn,
    'PURCHASE RETURN' => purchaseReturn,
    'RESERVED ON DRAFT' => reserved,
    _ => null,
  };
}

/// Stock that was there before the books began has no vendor.
bool isOpening(Object? party) => party == 'OPENING STOCK';

/// One line of an Item History: pieces that moved together, on one document or,
/// where the server names none, on one day with one party at one price.
class Move {
  Move._(this.row);

  final Json row;
  final List<Json> rows = [];

  Moved? get kind => Moved.of(row['transaction_type']);
  String get day => '${row['transaction_date'] ?? ''}';
  String get party => '${row['counterparty'] ?? ''}';
  String get item => '${row['item_name'] ?? ''}';
  int get price => amount(row['price']);
  int? get number => row['document_id'] == null ? null : units(row['document_id']);
  int get pieces => rows.fold(0, (sum, one) => sum + (one.containsKey('quantity') ? units(one['quantity']) : 1));
  int get linked => sumOf(rows, 'linked_expenses');
  String get note => '${row['serial_note'] ?? ''}'.trim();
  List<Json> get serials => [
    for (final one in rows)
      if (serialIn(one).isNotEmpty) one,
  ];

  /// The document it is of, which stock from before the books is not.
  Doc? get doc => isOpening(party) ? Doc.openingStock : kind?.doc;
}

List<Move> movesOf(Iterable<Json> rows) {
  final found = <Object, Move>{};
  for (final row in rows) {
    final key = (
      row['transaction_date'],
      row['transaction_type'],
      row['counterparty'],
      row['document_id'],
      row['item_name'],
      row['price'],
      row['serial_note'],
    );
    found.putIfAbsent(key, () => Move._(row)).rows.add(row);
  }
  return found.values.toList();
}

/// One line of what a piece cost in the end: the name, what stands beside it in
/// a file, the amount, and the document it is of.
typedef CostLine = ({
  String name,
  String detail,
  int cents,
  bool strong,
  Doc? doc,
  int number,
  String? day,
  String word,
});

List<CostLine> costLines(Json cost) {
  CostLine line(
    String name,
    Object? cents, {
    String detail = '',
    bool strong = false,
    Doc? doc,
    Object? number,
    Object? day,
    String word = '',
  }) => (
    name: name,
    detail: detail,
    cents: amount(cents),
    strong: strong,
    doc: doc,
    number: units(number),
    day: day == null ? null : '$day',
    word: word,
  );
  final opening = cost['opening'] == true, sale = cost['sale'];
  return [
    line(
      tr('Purchase cost'),
      cost['purchase_cost'],
      detail: '${opening ? tr('Opening stock') : tr('Purchase bill')} #${plain(cost['bill_id'])}',
      doc: opening ? Doc.openingStock : Doc.purchase,
      number: cost['bill_id'],
    ),
    for (final one in rowsOf(cost['expenses']))
      line(
        '${one['expense_party'] ?? ''}',
        one['amount'],
        detail: [
          '${one['reference_no'] ?? ''}',
          '${one['posted_on'] ?? ''}',
          _how(one),
        ].where((part) => part.isNotEmpty).join(' · '),
        // The shipping of a bill is entered on the bill.
        doc: one['voucher_kind'] == 'charge' ? Doc.purchase : Doc.of('${one['voucher_kind']}'),
        number: one['voucher_kind'] == 'charge' ? cost['bill_id'] : one['voucher_id'],
        day: one['posted_on'],
        word: _how(one),
      ),
    line(tr('Final cost'), cost['final_cost'], strong: true),
    if (sale is Json) ...[
      line(
        tr('Sold for'),
        sale['sold_price'],
        detail: '#${plain(sale['invoice_id'])} · ${sale['sold_on'] ?? ''}',
        doc: Doc.sale,
        number: sale['invoice_id'],
        day: sale['sold_on'],
      ),
      line(tr('Margin on purchase cost'), sale['margin']),
      line(tr('Margin after linked expenses'), sale['margin_after'], strong: true),
    ],
  ];
}

String _how(Json expense) => expense['source'] == 'bill'
    ? tr('Shipping on the bill')
    : expense['target'] == 'bill'
    ? tr('share of the bill')
    : tr('this serial');

/// Where a piece was bought into, and where it is now.
List<(String, String)> placeFacts(Json piece) => [
  (tr('Bought into'), '${piece['bill_location'] ?? ''}'),
  (
    piece['state'] == 'in_stock' ? tr('Now at') : tr('Last location'),
    piece['in_shipping'] == true
        ? headingTo('${piece['to_location'] ?? ''}', '${piece['transfer_no'] ?? ''}')
        : '${piece['location'] ?? ''}',
  ),
];

/// How a piece fares on its transfer, and that it was sold since.
String moveOf(Json row) => [moveState(row['state']), if (row['sold'] == true) tr('Sold')].join(' · ');

// ── The files ───────────────────────────────────────────────

/// The columns the website names by their keys alone, in English in every
/// language.
String? _unnamed(String key) => switch (key) {
  'category' => tr('category'),
  'quantity_in_stock' => tr('quantity in stock'),
  'reserved_on_drafts' => tr('reserved on drafts'),
  'reserved_on_draft' => tr('reserved on draft'),
  'reserved_for' => tr('reserved for'),
  'age_in_days' => tr('age in days'),
  'age_in_months' => tr('age in months'),
  'market_price' => tr('market price'),
  'running_total_purchase' => tr('running total purchase'),
  'running_total_market' => tr('running total market'),
  'transaction_date' => tr('transaction date'),
  'transaction_type' => tr('transaction type'),
  'counterparty' => tr('counterparty'),
  'price' => tr('price'),
  // static/js/auto_serial_reports.js
  'bill_id' => tr('Bill'),
  'bill_date' => tr('Bill date'),
  'pieces' => tr('Pieces'),
  'purchase_value' => tr('Purchase value'),
  'final_cost_per_piece' => tr('Final cost per piece'),
  'document_id' => tr('Document'),
  'serial_note' => tr('Serial'),
  _ => null,
};

/// The title, and what stands beside it at the top of every page.
({String title, String about, List<List<Object>> filters}) stockHead(StockTold told) {
  Json day(String iso) => {'day': iso};
  final what = told.asked.what;
  ({String title, String about, List<List<Object>> filters}) serial(String title) => (
    title: title,
    about: '${tr('Serial')}: $what',
    filters: [
      [tr('Serial'), what],
    ],
  );
  return switch (told.report) {
    StockReport.stock => (title: tr('Stock Summary'), about: tr('All items current stock'), filters: const []),
    StockReport.serials => (
      title: tr('Stock Serial Wise'),
      about: tr('All serials and their status'),
      filters: const [],
    ),
    StockReport.worth => (title: tr('Stock Worth Report'), about: tr('Valuation of current stock'), filters: const []),
    StockReport.history => (
      title: tr('Item History'),
      about: tr('History for: %(value0)s', {'value0': what}),
      filters: [
        [tr('Item'), what],
        [tr('From'), day(told.from)],
        [tr('To'), day(told.to)],
      ],
    ),
    StockReport.detail => (
      title: tr('Item Detail'),
      about: tr('Detail for: %(value0)s', {'value0': what}),
      filters: [
        [tr('Item'), what],
      ],
    ),
    StockReport.ledger => serial(tr('Serial Ledger')),
    StockReport.flag => serial(tr('Serial Ledger — Sold Flag')),
    StockReport.bought => serial(tr('Serial Ledger — Purchase')),
    StockReport.sold => serial(tr('Serial Ledger — Sale')),
    StockReport.lastPurchase => (
      title: tr('Item Last Purchase'),
      about: tr('Most recent purchase per item'),
      filters: const [],
    ),
    StockReport.lastSale => (title: tr('Item Last Sale'), about: tr('Most recent sale per item'), filters: const []),
  };
}

typedef _Column = ({Object head, String Function(Json row) cell});

List<_Column> _columnsOf(StockTold told) {
  final columns = <_Column>[];
  for (final key in told.rows.isEmpty ? const <String>[] : told.rows.first.keys) {
    columns.add((
      head: _unnamed(key) ?? {'key': key},
      cell: switch (key) {
        // The books' own words; the website leaves them in English.
        'transaction_type' ||
        'particulars' when language != Language.en => (row) => Moved.of(row[key])?.label.now ?? '${row[key] ?? ''}',
        _ => (row) => plain(row[key]).trim(),
      },
    ));
    if (key == 'quantity_in_stock') {
      for (final (spot, name) in told._spots) {
        columns.add((
          head: name,
          cell: (row) => '${units((((told.places!['items'] as Json)['${row['item_id']}']) as Json?)?[spot])}',
        ));
      }
    }
    if ((key == 'serial_number' || key == 'serial_number_out') && told.places?['serials'] is List) {
      columns.add((head: tr('Location'), cell: (row) => told.whereIs(row[key])));
    }
  }
  return columns;
}

/// The pieces and the amounts of every bill added up, where a report has them.
List<String>? _worthFoot(StockTold told) {
  final first = told.rows.first;
  if (!first.containsKey('bill_id') || !first.containsKey('purchase_value')) return null;
  return [
    for (final (n, key) in first.keys.indexed)
      switch (key) {
        'quantity' || 'pieces' => '${told.rows.fold(0, (sum, row) => sum + units(row[key]))}',
        'purchase_value' || 'linked_expenses' || 'final_cost' => bare(sumOf(told.rows, key)),
        _ => n == 0 ? tr('Total') : '',
      },
  ];
}

/// The rows that are shown, each item named in the first of its own.
List<Json> _named(StockTold told, Set<Json> shown) => [
  for (final one in told.report.lists ? told.held : const <Held>[])
    for (final (n, row) in one.rows.where(shown.contains).indexed)
      n > 0 || _nameIn(row).isNotEmpty
          ? row
          : {
              ...row,
              for (final key in const ['item_id', 'item_id_out', 'item_name', 'item_name_out'])
                if (row.containsKey(key)) key: one.rows.first[key],
            },
  if (!told.report.lists)
    for (final row in told.rows)
      if (shown.contains(row)) row,
];

/// The report as web/report_table.js takes it: of the rows a search left, or of
/// all of them.
Json stockTable(StockTold told, [Iterable<Json>? shown]) {
  final (:title, :about, :filters) = stockHead(told);
  final all = shown == null || shown.length == told.rows.length;
  final rows = all ? told.rows : _named(told, shown.toSet()), columns = _columnsOf(told);
  final foot = all && rows.isNotEmpty ? _worthFoot(told) : null;
  List<List<String>> cells(Iterable<Json> rows) => [
    for (final row in rows) [for (final column in columns) column.cell(row)],
  ];
  final cost = told.cost, piece = told.piece;
  return {
    'look': 'stock',
    if (told.report == StockReport.stock) 'page': 'p',
    'title': title,
    'about': about,
    'filters': filters,
    'head': [for (final column in columns) column.head],
    // Items that are out of stock stand in the list for Excel only.
    'rows': cells(rows.where((row) => !row.containsKey('quantity_in_stock') || units(row['quantity_in_stock']) != 0)),
    if (told.report == StockReport.stock) 'csvRows': cells(rows),
    if (foot != null) ...{
      'foot': [foot],
      'footCsv': [foot],
    },
    if (cost != null || piece != null) ...{
      'after': [if (cost != null) _costTable(cost), if (piece != null) ..._placeTables(piece)],
      'csvAfter': [if (cost != null) ..._costRows(cost), if (piece != null) ..._placeRows(piece)],
    },
  };
}

String _costTitle(Json cost) => '${tr('Cost of this piece')} · ${cost['serial']}';
String _placeTitle(Json piece) => '${tr('Location of this piece')} · ${piece['serial']}';

Json _costTable(Json cost) => {
  'gap': 18,
  'head': [_costTitle(cost), tr('Detail'), tr('Amount')],
  'rows': [
    for (final one in costLines(cost)) [one.name, one.detail, full(one.cents)],
  ],
  'right': [2],
};

List<List<String>> _costRows(Json cost) => [
  const [],
  [_costTitle(cost), tr('Detail'), tr('Amount')],
  for (final one in costLines(cost)) [one.name, one.detail, bare(one.cents)],
];

List<String> get _moveHead => [
  tr('Transfer'),
  tr('Ship date'),
  tr('From location'),
  tr('To location'),
  tr('Status'),
  tr('Received on'),
];

List<List<String>> _moveCells(Json piece) => [
  for (final one in rowsOf(piece['moves']))
    [
      '${one['transfer_no'] ?? ''}',
      '${one['ship_date'] ?? ''}',
      '${one['from'] ?? ''}',
      '${one['to'] ?? ''}',
      moveOf(one),
      '${one['received_on'] ?? ''}',
    ],
];

List<Json> _placeTables(Json piece) => [
  {
    'gap': 18,
    'head': [_placeTitle(piece), ''],
    'rows': [
      for (final (name, value) in placeFacts(piece)) [name, value],
    ],
    'wide': {'0': 150},
  },
  if (rowsOf(piece['moves']).isNotEmpty) {'gap': 8, 'head': _moveHead, 'rows': _moveCells(piece)},
];

List<List<String>> _placeRows(Json piece) => [
  const [],
  [_placeTitle(piece)],
  for (final (name, value) in placeFacts(piece)) [name, value],
  if (rowsOf(piece['moves']).isNotEmpty) ...[_moveHead, ..._moveCells(piece)],
];

List<FileOffer> stockFiles(StockTold told, [Iterable<Json>? shown]) {
  final table = stockTable(told, shown);
  return tableFiles(table, '${fileOf(table['title'] as String)}_${told.today}');
}
