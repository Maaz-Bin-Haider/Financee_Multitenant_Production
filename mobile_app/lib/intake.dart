import 'amounts.dart';
import 'api.dart';
import 'carried.dart';
import 'deals.dart';
import 'figures.dart' show rowsOf;
import 'language.dart';
import 'sale.dart' show hintText, rightQuantity;
import 'session.dart';
import 'shipping.dart';
import 'typed.dart';
import 'unsaved.dart';

/// What a piece is saved with that has no comment. It is never shown as one.
const allOk = 'All Ok';
const longestComment = 500;

/// A comment of the server's, or nothing.
String commentOf(Object? stored) {
  final text = '${stored ?? ''}'.trim();
  return text.toUpperCase() == allOk.toUpperCase() ? '' : text;
}

/// A piece that comes in.
class Bought {
  Bought(this.serial, {this.comment = '', this.before = false});

  final String serial;
  String comment;

  /// It was in the company's stock before, and left it.
  final bool before;
}

/// One item at one price or cost: its pieces with a serial each, or how many of
/// them.
class IntakeLine with Taking {
  IntakeLine(this._entry, {this.item = '', this.price = '', this.quantity = '', this.rate = '', this.counted = false});

  final IntakeEntry _entry;

  String item;

  /// Whether the item is one kept by quantity.
  bool counted;

  /// As typed: the price, the quantity, and the shipping for each piece.
  String price;
  String quantity;
  String rate;

  final List<Bought> bought = [];
  final Set<String> _before = {};

  int get pieces => counted ? piecesOf(quantity) : bought.length;
  int get cents => priceOf(price).cents * pieces;

  /// The website counts no shipping on a line that is not filled in yet.
  int get shipping => item.isEmpty || priceOf(price).cents == 0 ? 0 : rateOf(rate).cents * pieces;

  bool get untouched =>
      item.isEmpty &&
      price.trim().isEmpty &&
      quantity.trim().isEmpty &&
      rate.trim().isEmpty &&
      bought.isEmpty &&
      waiting.isEmpty;

  @override
  Iterable<String> get placed => bought.map((one) => one.serial);

  @override
  Iterable<String> get there => _entry._serials;

  @override
  String? itemOf(String serial) => item;

  @override
  void changed() => _entry.changed();

  /// The website's own look at each serial. Whether it may come in is decided
  /// again when the document is saved.
  @override
  Future<({Map<String, String> items, Map<String, String> why})> look(List<String> serials) async {
    final answer = await _entry.session.ask(
      _entry.opening ? '/opening-stock/api/check-serials/' : '/purchase/check-serials/',
      send: {'serials': serials, if (!_entry.opening) 'purchase_id': _entry.number},
    );
    final items = <String, String>{}, why = <String, String>{};
    final results = answer.body['results'];
    if (!answer.done || results is! Json) return (items: items, why: why);
    for (final serial in serials) {
      switch (results[serial]) {
        case {'status': 'ok'}:
          items[serial] = item;
        case {'status': 'ever_existed'}:
          items[serial] = item;
          _before.add(serial);
        case {'status': 'in_stock'}:
          why[serial] = tr("The Serial '%(value0)s' already exists in stock!", {'value0': serial});
        case null:
          // The website leaves out the ones the system makes itself.
          why[serial] = tr('A serial number cannot be AS- and ten digits: those numbers are kept for the system.');
      }
    }
    return (items: items, why: why);
  }

  @override
  void place(String serial, String item) => bought.add(Bought(serial, before: _before.contains(serial)));

  @override
  void takeOut(String serial) => bought.removeWhere((one) => one.serial == serial);

  Json _kept() => {
    'item': item,
    'counted': counted,
    'price': price,
    'quantity': quantity,
    'rate': rate,
    'bought': [
      for (final one in bought) [one.serial, one.comment, one.before],
    ],
    'waiting': waiting,
  };

  static IntakeLine _of(IntakeEntry entry, Json kept) {
    final line = IntakeLine(
      entry,
      item: kept['item'] as String,
      counted: kept['counted'] as bool,
      price: kept['price'] as String,
      quantity: kept['quantity'] as String,
      rate: kept['rate'] as String,
    )..waiting.addAll((kept['waiting'] as List).cast<String>());
    for (final [serial as String, comment as String, before as bool] in (kept['bought'] as List).cast<List>()) {
      line.bought.add(Bought(serial, comment: comment, before: before));
    }
    return line;
  }
}

/// What the server tells of a saved bill at addresses of its own: its shipping,
/// and where its pieces were put. Null where the company has neither.
typedef Beside = ({Shipped? shipped, Json? where});

/// A purchase, or a load of opening stock: pieces that come in. The user names
/// the item, then its serials or how many there are.
class IntakeEntry extends DealEntry {
  IntakeEntry(super.session, super.doc, this.stock, {required super.day}) : shipped = null, where = null {
    lines.add(_blank());
  }

  /// A saved purchase, to change it. A load of opening stock is never changed.
  IntakeEntry.edit(Session session, this.stock, Opened opened, Beside beside)
    : shipped = beside.shipped,
      where = beside.where,
      super(
        session,
        Doc.purchase,
        day: opened.document['invoice_date'] as String,
        number: Doc.purchase.numberOf(opened.document),
        version: opened.version,
      ) {
    final document = opened.document;
    cash = document['Party'] == cashVendor;
    party = cash ? '' : '${document['Party'] ?? ''}';
    note = '${document['description'] ?? ''}';
    payer = shipped?.payer;
    for (final (at, row) in rowsOf(document['items']).indexed) {
      final serials = rowsOf(row['serials']);
      final line = IntakeLine(
        this,
        item: '${row['item_name']}',
        price: priceText(amount(row['unit_price'])),
        counted: stock == Stock.quantity || row['by_quantity'] == true,
      );
      if (line.counted) {
        line.quantity = '${units(row['qty'])}';
      } else {
        line.bought.addAll([for (final one in serials) Bought('${one['serial']}', comment: commentOf(one['comment']))]);
      }
      line.rate = shipped?.rateOf(item: line.item, at: at, serials: line.placed) ?? '';
      lines.add(line);
    }
  }

  IntakeEntry.kept(Session session, SignedIn stage, Doc doc, Json kept)
    : stock = stage.stock,
      shipped = kept['shipped'] is Json ? Shipped(kept['shipped'] as Json) : null,
      where = kept['where'] as Json?,
      site = kept['site'] as int?,
      payer = kept['payer'] is Json ? Payer.of(kept['payer'] as Json) : null,
      super.kept(session, doc, kept) {
    // The company keeps its stock in another way since: these lines are no use.
    if (kept['stock'] != stock.name) throw const FormatException('another kind of stock');
    lines.addAll([for (final line in rowsOf(kept['lines'])) IntakeLine._of(this, line)]);
  }

  /// The party the website books a cash purchase to.
  static const cashVendor = 'Cash Purchase';

  final Stock stock;
  final List<IntakeLine> lines = [];

  bool get opening => doc == Doc.openingStock;

  @override
  Json toJson() => {
    ...super.toJson(),
    'stock': stock.name,
    'lines': [for (final line in lines) line._kept()],
    'payer': payer?.sent,
    'shipped': shipped?.said,
    'site': site,
    'where': where,
  };

  @override
  bool get empty => super.empty && lines.every((line) => line.untouched);

  @override
  int get pieces => lines.fold(0, (sum, line) => sum + line.pieces);

  @override
  int get total => lines.fold(0, (sum, line) => sum + line.cents);

  Iterable<IntakeLine> get _real => lines.where((line) => !line.untouched);

  /// Every serial in it, whichever line it is on.
  Iterable<String> get _serials =>
      lines.where((line) => !line.counted).expand((line) => line.placed.followedBy(line.waiting));

  // ── Lines ──────────────────────────────────────────────────

  IntakeLine _blank() => IntakeLine(this, counted: stock == Stock.quantity);

  /// A line to fill in: a new one, unless one has no item yet.
  IntakeLine blank() {
    final left = lines.where((line) => line.item.isEmpty).firstOrNull;
    if (left != null) return left;
    final line = _blank();
    lines.add(line);
    changed();
    return line;
  }

  /// [counted] says whether the company keeps this one by quantity.
  void setItem(IntakeLine line, String item, {required bool counted}) {
    line
      ..item = item
      ..counted = counted;
    changed();
  }

  /// Takes a line off, and gives the way to put it back.
  void Function() removeLine(IntakeLine line) {
    final at = lines.indexOf(line);
    lines.remove(line);
    if (lines.isEmpty) lines.add(_blank());
    changed();
    return () {
      // What was entered again since is there already.
      final now = {for (final serial in _serials) itemKey(serial)};
      line.bought.removeWhere((one) => now.contains(itemKey(one.serial)));
      line.waiting.removeWhere((serial) => now.contains(itemKey(serial)));
      lines.removeWhere((one) => one.untouched);
      lines.insert(at.clamp(0, lines.length), line);
      changed();
    };
  }

  bool get asking => lines.any((line) => line.asking);

  /// Asks about every serial there is no answer for.
  Future<void> check() => Future.wait([for (final line in lines) line.check()]);

  /// What the server refused, line by line, until the user has read it.
  Set<Object> get leftOut => {for (final line in lines) ...line.leftOut};

  // ── Shipping, and where it goes ────────────────────────────

  /// Who pays it; null while nobody has chosen.
  Payer? payer;

  /// What the saved bill has.
  final Shipped? shipped;

  /// Null where the company enters none on its bills.
  Shipping? shippingIn(Carried? carried) {
    final ways = opening ? null : carried?.shipping;
    if (ways == null) return null;
    return Shipping(
      ways: ways,
      payer: ways.payerOf(payer, cashDeal: cash),
      vendor: party,
      total: lines.fold(0, (sum, line) => sum + line.shipping),
      wrong: lines.any((line) => rateOf(line.rate).wrong),
      saved: shipped,
    );
  }

  /// The place that was chosen, by its number.
  int? site;

  /// Where the saved one is: `location_id`, `location`, `locked_by`.
  final Json? where;

  /// A piece of it was sent on since: then its place stays.
  String? get heldBy => where?['locked_by'] as String?;

  int? siteIn(Sites sites) {
    bool known(int? id) => sites.all.any((one) => one.id == id);
    return site ?? where?['location_id'] as int? ?? (known(sites.usual) ? sites.usual : sites.all.firstOrNull?.id);
  }

  // ── What stands in the way, and what is sent ───────────────

  @override
  List<Need> get needs => [
    if (!opening && !cash && party.isEmpty) (text: tr('Please enter a vendor / party name.'), spot: Spot.party),
    if (_real.isEmpty)
      (
        text: stock == Stock.quantity
            ? tr('Add at least one item with a quantity.')
            : tr('Add at least one item with serials.'),
        spot: lines.first,
      ),
    for (final line in _real) ...needsOf(line),
    if (shippingIn(carried)?.problem case final problem?) (text: problem, spot: Spot.payment),
  ];

  List<Need> needsOf(IntakeLine line) {
    final what = {'item': line.item};
    if (line.item.isEmpty) return [(text: tr('Choose an item for every line.'), spot: line)];
    return [
      if (costProblem(line.price) case final problem?)
        (
          text: problem == PriceProblem.decimals
              ? tr('%(item)s: a price can have two decimals at most.', what)
              : opening
              ? tr('%(item)s: enter a cost of zero or more, or remove the line.', what)
              : tr('%(item)s: enter a price above zero, or remove the line.', what),
          spot: line,
        ),
      if (line.counted) ...[
        if (!rightQuantity(line.pieces))
          (text: tr('Enter a whole quantity from 1 to 10,000 for %(item)s.', what), spot: line),
      ] else ...[
        if (line.bought.isEmpty && line.waiting.isEmpty) (text: tr('Add the serials of %(item)s.', what), spot: line),
        ...line.unchecked(line),
      ],
    ];
  }

  /// What is wrong with a price. Opening stock may have cost nothing, when that
  /// is what was typed.
  PriceProblem? costProblem(String text) {
    final problem = priceOf(text).problem;
    return problem == PriceProblem.missing && opening && text.trim().isNotEmpty ? null : problem;
  }

  /// The lists of the page this is entered on.
  Carried? carried;

  @override
  Json get data {
    final shipping = shippingIn(carried), sites = carried?.sites;
    final common = {
      'items': [for (final line in _real) _sent(line, shipped: shipping != null)],
      if (sites != null && heldBy == null) 'location_id': ?siteIn(sites),
    };
    if (opening) return {'as_of_date': day, 'vendor_name': party.isEmpty ? null : party, ...common};
    return {
      'action': 'submit',
      'purchase_id': number,
      'party_name': cash ? cashVendor : party,
      'purchase_date': day,
      'description': note.trim(),
      'purchase_type': cash ? 'cash' : 'credit',
      'shipping': ?(shipping == null ? null : {'paid_from': shipping.payer.sent}),
      ...common,
    };
  }

  /// As the website's page sends it for each kind of company.
  Json _sent(IntakeLine line, {required bool shipped}) => {
    'item_name': line.item,
    if (line.counted || !opening) 'qty': line.pieces,
    'unit_price': priceSent(priceOf(line.price).cents),
    if (stock != Stock.quantity)
      'serials': [
        if (!line.counted)
          for (final one in line.bought) {'serial': one.serial, 'comment': one.comment.isEmpty ? allOk : one.comment},
      ],
    if (shipped) 'shipping': priceSent(rateOf(line.rate).cents),
  };
}

/// "%(count)s in stock" beside an item that comes in: only news.
String? stockText(Carried lists, String item) => switch (lists.stock[itemKey(item)]) {
  final int count => hintText((key: 'in_stock', count: count, short: false)),
  _ => null,
};

// ── A saved purchase on paper ────────────────────────────────────

String purchaseFile(Json document) => 'Purchase_Invoice_${Doc.purchase.numberOf(document)}.pdf';

/// The PDF of a saved purchase, drawn by the website's own script
/// (static/js/purchase_invoice_pdf.js) from what its page gives it.
Map<String, Object?> purchasePaper(Json document, Shipping? shipping, SignedIn stage) {
  final rows = rowsOf(document['items']);
  return {
    'filename': purchaseFile(document),
    'drawn': [
      'PurchaseInvoicePdf',
      'build',
      [
        {
          'id': '${Doc.purchase.numberOf(document)}',
          'date': document['invoice_date'],
          'vendor': document['Party'],
          'currency': stage.currency,
          'total': priceSent(amount(document['total_amount'])),
          'quantity': '${rows.fold(0, (sum, row) => sum + units(row['qty']))}',
          'items': [
            for (final (n, row) in rows.indexed)
              {
                'no': n + 1,
                'name': row['item_name'],
                'price': amount(row['unit_price']) / 100,
                'qty': units(row['qty']),
                'subtotal': amount(row['unit_price']) * units(row['qty']) / 100,
                'serials': [
                  for (final one in rowsOf(row['serials']))
                    {
                      'sn': '${one['serial']}',
                      'cmt': commentOf(one['comment']).isEmpty ? allOk : commentOf(one['comment']),
                    },
                ],
              },
          ],
          'shipping': shipping?.paper(stage.currency),
        },
      ],
    ],
  };
}
