import 'package:flutter/foundation.dart' show ValueNotifier;

import 'amounts.dart';
import 'api.dart';
import 'carried.dart';
import 'deals.dart';
import 'figures.dart' show rowsOf;
import 'language.dart';
import 'matcher.dart';
import 'sale.dart' show Hint, cashParty, rightQuantity;
import 'session.dart';
import 'typed.dart';
import 'unsaved.dart';

/// Pieces of one invoice or bill, of an item kept by quantity, that can still
/// come back. Its price is null when they came at several.
typedef Returnable = ({int document, String day, String item, int? cents, int left});

/// Whether these are pieces from a customer, and not on their way to a vendor.
bool fromCustomer(Doc doc) => doc == Doc.saleReturn;

/// "Invoice #41 · USB CHARGER".
String choiceText(Doc doc, int document, String item) => fromCustomer(doc)
    ? tr('Invoice #%(number)s · %(item)s', {'number': document, 'item': item})
    : tr('Bill #%(number)s · %(item)s', {'number': document, 'item': item});

String _key(int document, String item) => '$document ${itemKey(item)}';

/// One line of a return by quantity: how many pieces of which invoice.
class BackLine {
  BackLine({this.document, this.item = '', this.quantity = '', this.savedPieces, this.savedAmount, this.cents});

  int? document;
  String item;

  /// As typed.
  String quantity;

  /// What a saved one came to: its pieces may have come at several prices.
  final int? savedPieces;
  final int? savedAmount;

  /// Its price; null when there is not one alone.
  int? cents;

  int get pieces => piecesOf(quantity);
  int get amount => cents != null
      ? cents! * pieces
      : pieces == savedPieces
      ? savedAmount ?? 0
      : 0;

  bool get untouched => document == null && quantity.trim().isEmpty;
}

/// What a return from a cash customer gives back through the bank, as the
/// server worked it out.
class Refund {
  Refund(this.said);

  final Json said;

  int get sale => units(said['sale_id']);
  late final int total = amount(said['total']);
  late final int cash = amount(said['cash']);
  late final int bank = amount(said['bank']);
  List<String> get banks => [
    for (final row in rowsOf(said['payments']))
      if (row['method'] == 'bank') '${row['bank_name'] ?? ''}',
  ];

  Json sent({required bool bankSent, required String reference}) => {
    'sale_id': sale,
    'cash': priceSent(cash),
    'bank': priceSent(bank),
    'bank_sent': bankSent,
    'reference': reference.trim(),
  };
}

/// What was paid back on a saved one: a bank's name or "Cash".
List<({String how, String reference, int amount})> refundsOf(Json document) => [
  for (final row in rowsOf(document['walk_in_refunds']))
    (
      how: row['method'] == 'bank' ? '${row['bank_name'] ?? ''}' : tr('Cash'),
      reference: '${row['reference'] ?? ''}',
      amount: amount(row['amount']),
    ),
];

/// A return from a customer or to a vendor: whom it is with, then serials, or
/// pieces of one of their invoices.
class ReturnEntry extends SerialEntry {
  ReturnEntry(super.session, super.doc, this.stock, {required super.day}) {
    if (stock == Stock.quantity) lines.add(BackLine());
  }

  /// A saved one, to change it.
  ReturnEntry.edit(Session session, Doc doc, this.stock, Opened opened)
    : super(
        session,
        doc,
        day: opened.document[doc.dated] as String,
        number: doc.numberOf(opened.document),
        version: opened.version,
      ) {
    final document = opened.document;
    party = partyOf(doc, document);
    cash = party == cashName;
    if (cash) party = '';
    note = '${document['description'] ?? ''}';
    refunded = refundsOf(document).isNotEmpty;
    for (final row in rowsOf(document['items'])) {
      final serial = '${row['serial_number']}';
      back[serial] = own[serial] = (item: '${row['item_name'] ?? ''}', cents: amount(row[priceIn(doc)]));
    }
    lines.addAll([
      for (final row in rowsOf(document['lines']))
        BackLine(
          document: units(row[sourceIn(doc)]),
          item: '${row['item_name']}',
          quantity: '${units(row['qty'])}',
          savedPieces: units(row['qty']),
          savedAmount: amount(row['amount']),
          cents: cents(row['unit_price']),
        ),
    ]);
  }

  ReturnEntry.kept(Session session, SignedIn stage, Doc doc, Json kept)
    : stock = stage.stock,
      refunded = kept['refunded'] as bool,
      super.kept(session, doc, kept) {
    // The company keeps its stock in another way since: these lines are no use.
    if (kept['stock'] != stock.name) throw const FormatException('another kind of stock');
    Map<String, ({String item, int cents})> read(Object? kept) => {
      for (final MapEntry(key: serial, value: one) in (kept as Json).entries)
        serial: (item: (one as List)[0] as String, cents: one[1] as int),
    };
    back.addAll(read(kept['back']));
    own.addAll(read(kept['own']));
    lines.addAll([
      for (final line in rowsOf(kept['lines']))
        BackLine(
          document: line['document'] as int?,
          item: line['item'] as String,
          quantity: line['quantity'] as String,
          savedPieces: line['saved'] as int?,
          savedAmount: line['came to'] as int?,
          cents: line['cents'] as int?,
        ),
    ]);
  }

  @override
  Json toJson() {
    Json written(Map<String, ({String item, int cents})> pieces) => {
      for (final MapEntry(key: serial, value: one) in pieces.entries) serial: [one.item, one.cents],
    };
    return {
      ...super.toJson(),
      'stock': stock.name,
      'refunded': refunded,
      'back': written(back),
      'own': written(own),
      'lines': [
        for (final line in lines)
          {
            'document': line.document,
            'item': line.item,
            'quantity': line.quantity,
            'saved': line.savedPieces,
            'came to': line.savedAmount,
            'cents': line.cents,
          },
      ],
    };
  }

  // ── How each side calls them ───────────────────────────────

  static String partyOf(Doc doc, Json document) => '${document[fromCustomer(doc) ? 'Customer' : 'Vendor'] ?? ''}';
  static String priceIn(Doc doc) => fromCustomer(doc) ? 'sold_price' : 'unit_price';
  static String sourceIn(Doc doc) => fromCustomer(doc) ? 'invoice_id' : 'bill_id';
  static String cashOf(Doc doc) => fromCustomer(doc) ? cashParty : 'Cash Purchase';

  /// The party a cash one is booked to.
  String get cashName => cashOf(doc);
  String get partyName => cash ? cashName : party;

  final Stock stock;

  /// Part of it was paid back through a bank: only its note can change.
  bool refunded = false;

  // ── Pieces by serial ───────────────────────────────────────

  final Map<String, ({String item, int cents})> back = {};

  /// Those of the saved one. The server would say of them that they came back.
  final Map<String, ({String item, int cents})> own = {};
  final Map<String, int> _prices = {};

  @override
  Iterable<String> get placed => back.keys;

  @override
  String? itemOf(String serial) => back[serial]?.item;

  /// The website asks about one serial at a time, and so does this: a few at
  /// once, so that a long list does not use up what one person may ask.
  @override
  Future<({Map<String, String> items, Map<String, String> why})> look(List<String> serials) async {
    final items = <String, String>{}, why = <String, String>{}, left = [...serials];
    Future<void> some() async {
      while (left.isNotEmpty) {
        final serial = left.removeAt(0);
        if (own[serial] case (:final item, :final cents)) {
          items[serial] = item;
          _prices[serial] = cents;
          continue;
        }
        final page = fromCustomer(doc) ? 'saleReturn' : 'purchaseReturn';
        final Answer answer;
        try {
          answer = await session.ask('/$page/lookup/${Uri.encodeComponent(serial)}/');
        } on NoAnswer {
          left.clear(); // no connection: the rest is not asked in vain
          return;
        }
        if (answer.done) {
          items[serial] = '${answer.body['item_name'] ?? ''}';
          _prices[serial] = amount(answer.body['item_price']);
        } else if (answer.code == 200 && answer.message.isNotEmpty) {
          why[serial] = _named(serial, answer.message);
        }
      }
    }

    await Future.wait([for (var n = 0; n < 4; n++) some()]);
    return (items: items, why: why);
  }

  /// In a list of refusals each has to say which serial it is about.
  static String _named(String serial, String why) => why.contains(serial) ? why : '${ltr(serial)}: $why';

  @override
  void place(String serial, String item) => back[serial] = (item: item, cents: _prices[serial] ?? 0);

  @override
  void takeOut(String serial) => back.remove(serial);

  /// In the order they were entered, item by item.
  Map<String, List<String>> get byItem {
    final groups = <String, List<String>>{};
    for (final MapEntry(key: serial, value: one) in back.entries) {
      groups.putIfAbsent(one.item, () => []).add(serial);
    }
    return groups;
  }

  // ── Pieces by quantity ─────────────────────────────────────

  final List<BackLine> lines = [];

  /// What this party can still return; null until the server has said it. It is
  /// no part of the entry: hearing it changes nothing that has to be saved.
  List<Returnable>? get choices => heard.value.choices;
  bool get choicesFailed => heard.value.failed;
  final heard = ValueNotifier<({List<Returnable>? choices, bool failed})>((choices: null, failed: false));
  String? _askedFor;

  Iterable<BackLine> get _real => lines.where((line) => !line.untouched);

  /// Asks what can come back, once for each party.
  Future<void> askChoices({bool again = false}) async {
    if (stock == Stock.serial || refunded) return;
    final whom = partyName;
    if (whom == _askedFor && !again) return;
    heard.value = (choices: whom.isEmpty ? const [] : null, failed: false);
    _askedFor = whom;
    if (whom.isEmpty) return;
    Answer? answer;
    try {
      answer = await session.ask(
        doc.save,
        send: {'action': 'returnable', 'party_name': whom, 'return_id': number ?? ''},
      );
    } on NoAnswer {
      // Told where it is missed.
    }
    if (whom != _askedFor) return; // another party was chosen since
    final day = fromCustomer(doc) ? 'invoice_date' : 'bill_date';
    heard.value = (
      failed: answer == null || !answer.done,
      choices: answer == null || !answer.done
          ? null
          : [
              for (final row in rowsOf(answer.body['lines']))
                (
                  document: units(row[sourceIn(doc)]),
                  day: dayIn(row[day]) ?? '',
                  item: '${row['item_name']}',
                  cents: cents(row['unit_price']),
                  left: units(row['returnable']),
                ),
            ],
    );
  }

  /// The choices by the words they are chosen with.
  List<Entry<Returnable>> get entries => [
    for (final one in choices ?? const <Returnable>[])
      Entry(one, choiceText(doc, one.document, one.item), also: ['#${one.document}', one.day, one.item]),
  ];

  BackLine addLine() {
    final left = lines.where((line) => line.document == null).firstOrNull;
    if (left != null) return left;
    final line = BackLine();
    lines.add(line);
    changed();
    return line;
  }

  void choose(BackLine line, Returnable? one) {
    line
      ..document = one?.document
      ..item = one?.item ?? ''
      ..cents = one?.cents;
    changed();
  }

  void setQuantity(BackLine line, String value) {
    line.quantity = value;
    changed();
  }

  /// Takes a line off, and gives the way to put it back.
  void Function() removeLine(BackLine line) {
    final at = lines.indexOf(line);
    lines.remove(line);
    if (lines.isEmpty && stock == Stock.quantity) lines.add(BackLine());
    changed();
    return () {
      lines
        ..removeWhere((one) => one.untouched)
        ..insert(at.clamp(0, lines.length), line);
      changed();
    };
  }

  /// Takes off every piece of an item, and gives the way to put them back.
  void Function() removeItem(String item) {
    final gone = {
      for (final MapEntry(key: serial, value: one) in back.entries)
        if (one.item == item) serial: one,
    };
    back.removeWhere((serial, _) => gone.containsKey(serial));
    changed();
    return () {
      back.addAll({
        for (final MapEntry(key: serial, value: one) in gone.entries)
          if (!has(serial)) serial: one,
      });
      changed();
    };
  }

  /// What can come back beside each line (returnHints in
  /// static/js/auto_serial_returns.js; test/website_cases.json).
  List<Hint?> get hints => choices == null
      ? [for (final _ in lines) null]
      : returnHints(
          [for (final line in lines) (document: line.document, item: line.item, pieces: line.pieces)],
          {for (final one in choices!) _key(one.document, one.item): one.left},
        );

  // ── The party ──────────────────────────────────────────────

  @override
  void setCash(bool value) {
    super.setCash(value);
    _forgetLines();
  }

  @override
  void setParty(String value) {
    super.setParty(value);
    _forgetLines();
  }

  /// The invoices are another party's.
  void _forgetLines() {
    if (partyName != _askedFor && lines.any((line) => line.document != null)) {
      for (final line in lines) {
        choose(line, null);
      }
    }
    askChoices();
  }

  // ── Totals, needs, and what is sent ────────────────────────

  @override
  int get pieces => back.length + lines.fold(0, (sum, line) => sum + line.pieces);

  @override
  int get total => back.values.fold(0, (sum, one) => sum + one.cents) + lines.fold(0, (sum, line) => sum + line.amount);

  @override
  bool get empty => super.empty && lines.every((line) => line.untouched);

  @override
  List<Need> get needs => refunded
      ? const []
      : [
          if (partyName.isEmpty)
            (
              text: fromCustomer(doc) ? tr('Enter a customer name first.') : tr('Enter a party name first.'),
              spot: Spot.party,
            ),
          if (back.isEmpty && waiting.isEmpty && _real.isEmpty)
            stock == Stock.quantity
                ? (
                    text: fromCustomer(doc)
                        ? tr('Add at least one line with an invoice, an item and a quantity.')
                        : tr('Add at least one line with a bill, an item and a quantity.'),
                    spot: lines.first,
                  )
                : (text: tr('Enter at least one serial number.'), spot: Spot.serials),
          ...unchecked(Spot.serials),
          for (final line in _real)
            if (line.document == null)
              (
                text: fromCustomer(doc)
                    ? tr('Choose a sale invoice and item for every line.')
                    : tr('Choose a purchase bill and item for every line.'),
                spot: line,
              )
            else if (!rightQuantity(line.pieces))
              (text: tr('Enter a whole quantity from 1 to 10,000 for %(item)s.', {'item': line.item}), spot: line),
        ];

  /// How the customer was paid back, once the user has said so.
  Json? refund;

  /// Whether the server has to say first how a cash customer is paid back.
  bool get asksRefund => doc == Doc.saleReturn && number == null && cash && stock != Stock.quantity;

  /// Whether payments may stand on what comes back.
  bool get asksReleases => stock != Stock.quantity && !refunded && !asksRefund;

  Json get _moved => {
    if (stock != Stock.quantity) 'serials': [...back.keys],
    if (stock == Stock.quantity || _real.isNotEmpty)
      'lines': [
        for (final line in _real) {sourceIn(doc): line.document, 'item_name': line.item, 'qty': line.pieces},
      ],
  };

  @override
  Json get data => refunded
      ? {'action': 'save_payment_note', 'return_id': number, 'description': note.trim()}
      : {
          'action': 'submit',
          'return_id': number ?? '',
          'party_name': partyName,
          'return_date': day,
          'description': note.trim(),
          ..._moved,
          'walk_in_refund': ?refund,
        };

  /// Asks how much of a cash return goes back through the bank: null when none
  /// of it does. Throws [NoAnswer] when that is not known.
  Future<({Refund? refund, String? refused})> askRefund() async {
    final answer = await session.ask(
      doc.save,
      send: {'action': 'refund_preview', 'return_date': day, ..._moved, if (_real.isNotEmpty) 'party_name': partyName},
    );
    if (!answer.done) return (refund: null, refused: answer.message.isEmpty ? NoAnswer.message : answer.message);
    final said = answer.body['refund'];
    return (refund: said is Json ? Refund(said) : null, refused: null);
  }

  /// Asks which payments it sets free.
  Future<({List<Json> releases, String? refused})> askReleases() async {
    final answer = await session.ask(
      '/invoice-allocations/return-preview/${fromCustomer(doc) ? 'sale' : 'purchase'}/',
      send: {..._moved, 'return_id': number, if (_real.isNotEmpty) 'party_name': partyName},
    );
    if (answer.body['releases'] case final List rows) return (releases: rowsOf(rows).toList(), refused: null);
    final why = '${answer.body['error'] ?? answer.message}';
    return (releases: const <Json>[], refused: why.isEmpty ? NoAnswer.message : why);
  }
}

/// What can come back beside each line: two lines of one invoice and item are
/// counted together.
List<Hint?> returnHints(List<({int? document, String item, int pieces})> lines, Map<String, int> left) {
  final wanted = <String, int>{};
  for (final (:document, :item, :pieces) in lines) {
    if (document != null) wanted.update(_key(document, item), (sum) => sum + pieces, ifAbsent: () => pieces);
  }
  return [
    for (final (:document, :item, pieces: _) in lines)
      if (document == null)
        null
      else if ((left[_key(document, item)] ?? 0) case final count when wanted[_key(document, item)]! > count)
        (key: 'over_returnable', count: count, short: true)
      else
        (key: 'returnable', count: left[_key(document, item)] ?? 0, short: false),
  ];
}

String returnHintText(Hint hint) => hint.short
    ? tr('Only %(count)s can be returned', {'count': grouped(hint.count)})
    : tr('%(count)s can be returned', {'count': grouped(hint.count)});

// ── A saved return on paper ──────────────────────────────────────

String returnFile(Doc doc, Json document) =>
    '${fromCustomer(doc) ? 'SaleReturn' : 'PurchaseReturn'}_${doc.numberOf(document)}.pdf';

int piecesBack(Json document) =>
    rowsOf(document['items']).length + rowsOf(document['lines']).fold(0, (sum, row) => sum + units(row['qty']));

int amountBack(Doc doc, Json document) =>
    rowsOf(document['items']).fold(0, (sum, row) => sum + amount(row[ReturnEntry.priceIn(doc)])) +
    rowsOf(document['lines']).fold(0, (sum, row) => sum + amount(row['amount']));

/// The PDF of a saved return, drawn by web/return_pdf.js as the website's own
/// page draws it.
Map<String, Object?> returnPaper(Doc doc, Json document, SignedIn stage) {
  final party = ReturnEntry.partyOf(doc, document);
  return {
    'filename': returnFile(doc, document),
    'drawn': [
      'FinanceeReturnPdf',
      'build',
      [
        {
          'side': fromCustomer(doc) ? 'sale' : 'purchase',
          'number': doc.numberOf(document),
          'party': party,
          'date': document[doc.dated],
          'currency': stage.currency,
          'pieces': piecesBack(document),
          'total': priceSent(amountBack(doc, document)),
          'serials': [
            for (final row in rowsOf(document['items']))
              {
                'serial': '${row['serial_number']}',
                'item': '${row['item_name'] ?? ''}',
                'price': _plain(row[ReturnEntry.priceIn(doc)]),
              },
          ],
          'lines': [
            for (final row in rowsOf(document['lines']))
              {
                'number': units(row[ReturnEntry.sourceIn(doc)]),
                'item': '${row['item_name']}',
                'qty': units(row['qty']),
                'amount': priceSent(amount(row['amount'])),
              },
          ],
          'refunds': [
            for (final (:how, reference: _, :amount) in refundsOf(document)) {'to': how, 'amount': priceSent(amount)},
          ],
          'words': {
            // A company without quantities has the script's own word.
            'total': stage.stock == Stock.serial ? '' : tr('Total Quantity:'),
            'document': fromCustomer(doc) ? tr('Invoice') : tr('Bill'),
            'item': tr('Item'),
            'qty': tr('Qty'),
            'amount': tr('Amount'),
            'refund': tr('Refund breakdown'),
          },
        },
      ],
    ],
  };
}

/// A price as the website's page has it in a box: 1450.5, and nothing for none.
String _plain(Object? price) {
  final size = amount(price);
  if (size == 0) return '';
  return priceSent(size).replaceFirst(RegExp(r'\.?0+$'), '');
}
