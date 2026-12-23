import 'amounts.dart';
import 'api.dart';
import 'carried.dart';
import 'deals.dart';
import 'figures.dart' show rowsOf;
import 'language.dart';
import 'session.dart';
import 'typed.dart';
import 'unsaved.dart';

// ── The lines of a sale ──────────────────────────────────────────

/// One item at one price.
sealed class SaleLine {
  SaleLine(this.item, this.price);

  String item;

  /// As typed.
  String price;

  int get pieces;
  int get cents => priceOf(price).cents * pieces;

  /// When something last went into it, as a count.
  int _used = 0;
}

/// Pieces with a serial each. Nobody types the item: the serials say what it is.
class SerialLine extends SaleLine {
  SerialLine(String item, {String price = '', Iterable<String> serials = const []})
    : serials = [...serials],
      super(item, price);

  final List<String> serials;

  @override
  int get pieces => serials.length;
}

/// Pieces of an item kept by quantity: the server takes the oldest ones.
class CountedLine extends SaleLine {
  CountedLine({String item = '', String price = '', this.quantity = '', Iterable<String> notes = const []})
    : notes = [...notes],
      super(item, price);

  /// As typed.
  String quantity;

  /// A serial number for each piece, where someone typed one: only a note. An
  /// empty one keeps the place of its piece.
  final List<String> notes;

  @override
  int get pieces => piecesOf(quantity);

  /// Those of the pieces there are now. What was typed for more of them stays,
  /// should the quantity go up again.
  List<String> get shownNotes {
    final shown = notes.take(pieces).toList();
    while (shown.isNotEmpty && shown.last.isEmpty) {
      shown.removeLast();
    }
    return shown;
  }

  bool get untouched =>
      item.isEmpty && quantity.trim().isEmpty && price.trim().isEmpty && notes.every((n) => n.isEmpty);
}

// ── How a cash sale was paid ─────────────────────────────────────

enum Method {
  cash(Phrase('Cash')),
  bank(Phrase('Bank Transfer')),
  split(Phrase('Split Payment'));

  const Method(this.label);

  final Phrase label;
}

/// How a new cash sale is paid: all in cash, all to a bank, or part by part.
class Checkout {
  Method method = Method.cash;

  /// The part in cash of a split one, as typed; the bank gets the rest.
  String cash = '';
  String bank = '';
  String reference = '';

  /// That the bank has it. Said of one amount to one bank, and asked again
  /// when either is another.
  bool received = false;
  int? _receivedOf;

  /// The website's own key for a bank payment, the same however often it is
  /// sent.
  String _key = newKey();

  int bankPart(int total) => switch (method) {
    Method.cash => 0,
    Method.bank => total,
    Method.split => (total - priceOf(cash).cents).clamp(0, total),
  };

  void receive(bool yes, int total) {
    received = yes;
    _receivedOf = bankPart(total);
  }

  void _check(int total) {
    if (received && _receivedOf != bankPart(total)) received = false;
  }

  String? problem(int total) {
    if (method == Method.cash) return null;
    if (bank.isEmpty || bankPart(total) <= 0 || (method == Method.split && priceOf(cash).problem != null)) {
      return tr('Choose a bank and enter valid payment amounts.');
    }
    return received ? null : tr('Confirm receipt of the bank transfer before saving.');
  }

  Json? sent(int total) => method == Method.cash
      ? null
      : {
          'request_key': _key,
          'cash': method == Method.split ? priceSent(priceOf(cash).cents) : '0',
          'bank': priceSent(bankPart(total)),
          'bank_key': bank,
          'confirmed': received,
          'reference': reference.trim(),
        };

  Json toJson() => {
    'method': method.name,
    'cash': cash,
    'bank': bank,
    'reference': reference,
    'received': received,
    'of': _receivedOf,
    'key': _key,
  };

  static Checkout of(Json kept) => Checkout()
    ..method = Method.values.byName(kept['method'] as String)
    ..cash = kept['cash'] as String
    ..bank = kept['bank'] as String
    ..reference = kept['reference'] as String
    ..received = kept['received'] as bool
    .._receivedOf = kept['of'] as int?
    .._key = kept['key'] as String;
}

/// How a saved one was paid: a bank's name or "Cash", with the reference of a
/// transfer.
typedef Paid = ({String how, String reference, int amount});

List<Paid> paidOf(Json document) => [
  for (final row in rowsOf(document['walk_in_payments']))
    (
      how: row['method'] == 'bank' ? '${row['bank_name'] ?? ''}' : tr('Cash'),
      reference: '${row['reference'] ?? ''}',
      amount: amount(row['amount']),
    ),
];

// ── Lines whose serials say what they are ────────────────────────

/// The lines of an entry that serials come into: each goes to the line of its
/// own item.
mixin SerialLines on SerialEntry {
  final List<SaleLine> lines = [];
  int _uses = 0;

  /// What stands there when nothing else does.
  SaleLine? get blank => null;

  Iterable<SerialLine> get serialLines => lines.whereType<SerialLine>();

  @override
  Iterable<String> get placed => serialLines.expand((line) => line.serials);

  @override
  int get pieces => lines.fold(0, (sum, line) => sum + line.pieces);

  @override
  int get total => lines.fold(0, (sum, line) => sum + line.cents);

  @override
  String? itemOf(String serial) => serialLines.where((line) => line.serials.contains(serial)).firstOrNull?.item;

  /// Of several lines of one item, which differ in price, the one used last.
  @override
  void place(String serial, String item) {
    final same = serialLines.where((line) => line.item == item);
    final line = same.isEmpty ? SerialLine(item) : same.reduce((a, b) => b._used > a._used ? b : a);
    if (same.isEmpty) lines.add(line);
    line.serials.add(serial);
    line._used = ++_uses;
  }

  /// A line goes with its last serial.
  @override
  void takeOut(String serial) {
    for (final line in serialLines) {
      line.serials.remove(serial);
    }
    lines.removeWhere((line) => line is SerialLine && line.serials.isEmpty);
  }

  void setPrice(SaleLine line, String value) {
    line
      ..price = value
      .._used = ++_uses;
    changed();
  }

  /// Takes a line off, and gives the way to put it back.
  void Function() removeLine(SaleLine line) {
    final at = lines.indexOf(line);
    lines.remove(line);
    if (lines.isEmpty) lines.addAll([?blank]);
    changed();
    return () {
      if (line is SerialLine) {
        line.serials.removeWhere(has); // what was scanned again since is there already
        if (line.serials.isEmpty) return;
      }
      lines
        ..removeWhere((one) => one is CountedLine && one.untouched)
        ..insert(at.clamp(0, lines.length), line);
      changed();
    };
  }

  /// Moves these serials to a line of their own, for another price.
  void split(SerialLine line, Set<String> serials) {
    final other = SerialLine(line.item, serials: line.serials.where(serials.contains)).._used = ++_uses;
    line.serials.removeWhere(serials.contains);
    lines.insert(lines.indexOf(line) + 1, other);
    changed();
  }
}

/// A list of texts in something the server sent.
List<String> textsOf(Object? value) => [
  if (value is List)
    for (final one in value) '${one ?? ''}',
];

// ── A sale being entered ─────────────────────────────────────────

/// The party the website books a cash sale to.
const cashParty = 'Cash Sale';

/// The longest serial a piece may have as a note, and the most of a note for
/// the PDF (static/js/auto_serial_lines.js, templates/invoice_pdf/sale_notes.html).
const longestNote = 200;
const longestPdfNote = 1000;

class SaleEntry extends SerialEntry with SerialLines {
  SaleEntry(Session session, this.stock, {required super.day}) : super(session, Doc.sale) {
    lines.addAll([?blank]);
  }

  /// A saved one, to change it.
  SaleEntry.edit(Session session, this.stock, Opened opened)
    : super(
        session,
        Doc.sale,
        day: opened.document['invoice_date'] as String,
        number: Doc.sale.numberOf(opened.document),
        version: opened.version,
      ) {
    final document = opened.document;
    cash = document['Party'] == cashParty;
    party = cash ? '' : '${document['Party'] ?? ''}';
    note = '${document['description'] ?? ''}';
    paidByBank = rowsOf(document['walk_in_payments']).isNotEmpty;
    for (final row in rowsOf(document['items'])) {
      final item = '${row['item_name']}', price = priceText(amount(row['unit_price']));
      if (stock == Stock.quantity || row['by_quantity'] == true) {
        final pieces = units(row['qty']);
        lines.add(CountedLine(item: item, price: price, quantity: '$pieces', notes: textsOf(row['notes'])));
        held[itemKey(item)] = (held[itemKey(item)] ?? 0) + pieces;
      } else {
        lines.add(SerialLine(item, price: price, serials: textsOf(row['serials'])));
      }
    }
    if (document['pdf_notes'] case final Json printed) {
      pdfNote = '${printed['note'] ?? ''}';
      savedTexts = [for (final row in rowsOf(printed['texts'])) readyText(row)];
      ticked = {for (final text in savedTexts) text.id};
    }
  }

  SaleEntry.kept(Session session, SignedIn stage, Json kept)
    : stock = stage.stock,
      super.kept(session, Doc.sale, kept) {
    // The company keeps its stock in another way since: these lines are no use.
    if (kept['stock'] != stock.name) throw const FormatException('another kind of stock');
    for (final line in rowsOf(kept['lines'])) {
      final item = line['item'] as String, price = line['price'] as String;
      lines.add(
        line['serials'] is List
            ? SerialLine(item, price: price, serials: textsOf(line['serials']))
            : CountedLine(
                item: item,
                price: price,
                quantity: line['quantity'] as String,
                notes: textsOf(line['notes']),
              ),
      );
    }
    held.addAll((kept['held'] as Json).cast<String, int>());
    paidByBank = kept['paid_by_bank'] as bool;
    checkout = Checkout.of(kept['checkout'] as Json);
    pdfNote = kept['pdf_note'] as String;
    savedTexts = [for (final row in rowsOf(kept['saved_texts'])) readyText(row)];
    ticked = (kept['ticked'] as List?)?.cast<int>().toSet();
  }

  final Stock stock;

  @override
  SaleLine? get blank => stock == Stock.quantity ? CountedLine() : null;

  /// The pieces a saved one holds of each item kept by quantity: it may keep
  /// them on top of what is in stock.
  final Map<String, int> held = {};

  /// Saved with a bank payment: only what is written on it can change.
  bool paidByBank = false;

  Checkout checkout = Checkout();

  // ── What its PDF says beside the sale ──────────────────────

  String pdfNote = '';

  /// The ready texts it was saved with, in the wording of then.
  List<ReadyText> savedTexts = const [];

  /// The ticked ones; null while nobody has touched those of a new sale.
  Set<int>? ticked;

  /// What there is to tick (static/js/invoice_notes.js): the company's texts,
  /// with the wording this sale was saved with, and those deleted since.
  List<ReadyText> textsIn(Carried carried) {
    final saved = {for (final text in savedTexts) text.id: text}, now = carried.texts ?? const <ReadyText>[];
    final known = {for (final text in now) text.id};
    return [
      for (final text in now) saved[text.id] ?? text,
      for (final text in savedTexts)
        if (!known.contains(text.id)) text,
    ];
  }

  Set<int> tickedIn(Carried carried) =>
      ticked ??
      {
        for (final text in carried.texts ?? const <ReadyText>[])
          if (text.always) text.id,
      };

  void tick(int text, bool on, Carried carried) {
    final now = {...tickedIn(carried)};
    on ? now.add(text) : now.remove(text);
    ticked = now;
    changed();
  }

  void setPdfNote(String value) {
    pdfNote = value;
    changed();
  }

  // ── Lines ──────────────────────────────────────────────────

  Iterable<CountedLine> get counted => lines.whereType<CountedLine>();

  @override
  bool get empty => super.empty && counted.every((line) => line.untouched) && pdfNote.trim().isEmpty && ticked == null;

  @override
  void changed() {
    checkout._check(this.total);
    super.changed();
  }

  @override
  Future<Looked> look(List<String> serials) async {
    final answer = await session.ask('/sale/bulk-lookup/', send: {'serials': serials, 'sale_id': number});
    final items = <String, String>{}, why = <String, String>{};
    if (!answer.done) return (items: items, why: why);
    final reasons = {for (final row in rowsOf(answer.body['invalid'])) '${row['serial']}': '${row['reason']}'};
    for (final group in rowsOf(answer.body['groups'])) {
      for (final serial in (group['serials'] as List).cast<String>()) {
        items[serial] = '${group['item_name']}';
      }
    }
    for (final serial in serials) {
      if (items.containsKey(serial)) continue;
      // Only a number that looks like one of the system's own is named otherwise.
      why[serial] = reasons[serial] ?? reasons['AS-…'] ?? answer.message;
    }
    return (items: items, why: why);
  }

  CountedLine addCounted() {
    final line = CountedLine();
    lines.add(line);
    changed();
    return line;
  }

  void setItem(CountedLine line, String item) {
    line.item = item;
    changed();
  }

  void setQuantity(CountedLine line, String value) {
    line.quantity = value;
    changed();
  }

  /// Serials typed for the pieces of a line, into those that have none yet. How
  /// many of them there was no piece for.
  int addNotes(CountedLine line, Iterable<String> serials) {
    var left = 0;
    for (final serial in serials) {
      final free = line.notes.indexWhere((note) => note.isEmpty), at = free < 0 ? line.notes.length : free;
      if (at >= line.pieces) {
        left++;
      } else {
        at == line.notes.length ? line.notes.add(serial) : line.notes[at] = serial;
      }
    }
    changed();
    return left;
  }

  void removeNote(CountedLine line, int piece) {
    line.notes[piece] = '';
    changed();
  }

  /// Every serial typed as a note, whichever line it is on.
  Iterable<String> get allNotes => counted.expand((line) => line.shownNotes).where((note) => note.isNotEmpty);

  // ── What stands in the way, and what is sent ───────────────

  @override
  List<Need> get needs {
    if (paidByBank) return const [];
    final real = lines.where((line) => line is! CountedLine || !line.untouched);
    final seen = <String>{};
    return [
      if (!cash && party.isEmpty) (text: tr('Please select a customer / party name before saving.'), spot: Spot.party),
      if (real.isEmpty && waiting.isEmpty)
        (text: tr('Add what is sold before saving.'), spot: stock == Stock.quantity ? Spot.items : Spot.serials),
      for (final line in real) ?_needOf(line),
      ...unchecked(Spot.serials),
      for (final line in counted)
        for (final note in line.shownNotes)
          if (note.isNotEmpty && !seen.add(itemKey(note)))
            (text: tr('The serial "%(serial)s" is typed more than once on this sale.', {'serial': note}), spot: line),
      if (cash && number == null)
        if (checkout.problem(this.total) case final problem?) (text: problem, spot: Spot.payment),
    ];
  }

  static Need? _needOf(SaleLine line) {
    final what = {'item': line.item};
    if (line.item.isEmpty) return (text: tr('Choose an item for every line.'), spot: line);
    if (line is CountedLine && !rightQuantity(line.pieces)) {
      return (text: tr('Enter a whole quantity from 1 to 10,000 for %(item)s.', what), spot: line);
    }
    return switch (priceOf(line.price).problem) {
      null => null,
      PriceProblem.decimals => (text: tr('%(item)s: a price can have two decimals at most.', what), spot: line),
      _ => (text: tr('%(item)s: enter a price above zero, or remove the line.', what), spot: line),
    };
  }

  /// The lists of the page this is entered on: what is ticked comes from there.
  Carried? carried;

  @override
  Json get data {
    final carried = this.carried;
    final notes = carried?.texts == null
        ? null
        : {
            'note': pdfNote.trim(),
            'text_ids': [
              for (final text in textsIn(carried!))
                if (tickedIn(carried).contains(text.id)) text.id,
            ],
          };
    if (paidByBank) {
      return {'action': 'save_payment_note', 'sale_id': number, 'description': note.trim(), 'pdf_notes': ?notes};
    }
    return {
      'action': 'submit',
      'sale_id': number,
      'party_name': cash ? cashParty : party,
      'sale_date': day,
      'items': [
        for (final line in lines)
          if (line is! CountedLine || !line.untouched) _sent(line),
      ],
      'description': note.trim(),
      'sale_type': cash ? 'cash' : 'credit',
      'pdf_notes': ?notes,
      if (cash && number == null) 'walk_in_payment': ?checkout.sent(this.total),
    };
  }

  /// As the website's page sends it for each kind of company.
  Json _sent(SaleLine line) => {
    'item_name': line.item,
    'qty': line.pieces,
    'unit_price': priceSent(priceOf(line.price).cents),
    ...switch (line) {
      SerialLine(:final serials) => {'serials': serials},
      CountedLine() when stock == Stock.mixed => const {'serials': <String>[]},
      CountedLine(:final shownNotes) => {if (shownNotes.isNotEmpty) 'notes': shownNotes},
    },
  };

  @override
  Json toJson() => {
    ...super.toJson(),
    'stock': stock.name,
    'lines': [
      for (final line in lines)
        {
          'item': line.item,
          'price': line.price,
          ...switch (line) {
            SerialLine(:final serials) => {'serials': serials},
            CountedLine(:final quantity, :final notes) => {'quantity': quantity, 'notes': notes},
          },
        },
    ],
    'held': held,
    'paid_by_bank': paidByBank,
    'checkout': checkout.toJson(),
    'pdf_note': pdfNote,
    'saved_texts': [
      for (final text in savedTexts) {'text_id': text.id, 'title': text.title, 'body': text.body},
    ],
    'ticked': ticked?.toList(),
  };
}

// ── The pieces in stock beside a line ────────────────────────────

/// A typed quantity that is one: whole, and not more than a line may have.
bool rightQuantity(int pieces) => pieces >= 1 && pieces <= mostPieces;

/// What a line by quantity says about stock, and whether the lines ask for more
/// than there is (stockHints in static/js/auto_serial_lines.js and
/// auto_serial_items.js; test/website_cases.json holds both to the same answers).
typedef Hint = ({String key, int count, bool short});

List<Hint?> stockHints(List<({String name, int pieces})> lines, Map<String, int> stock, Map<String, int> held) {
  final wanted = <String, int>{};
  for (final line in lines) {
    wanted.update(itemKey(line.name), (sum) => sum + line.pieces, ifAbsent: () => line.pieces);
  }
  return [for (final line in lines) _hint(itemKey(line.name), wanted, stock, held)];
}

Hint? _hint(String item, Map<String, int> wanted, Map<String, int> stock, Map<String, int> held) {
  if (item.isEmpty) return null;
  final free = stock[item] ?? 0, mine = held[item] ?? 0;
  if (!stock.containsKey(item) && mine == 0) return null; // not known: the page's lists have not come
  if (wanted[item]! > free + mine) return (key: 'over_stock', count: free + mine, short: true);
  return (key: mine > 0 ? 'more_in_stock' : 'in_stock', count: free, short: free == 0 && mine == 0);
}

String hintText(Hint hint) => tr(
  switch (hint.key) {
    'over_stock' => const Phrase('Only %(count)s available').english,
    'more_in_stock' => const Phrase('%(count)s more in stock').english,
    _ => const Phrase('%(count)s in stock').english,
  },
  {'count': grouped(hint.count)},
);

// ── A saved sale on paper ────────────────────────────────────────

/// Characters of a line's typed serials on one line of the PDF.
const _noteLine = 90;

/// A line's typed serials, joined, in lines of the PDF: broken between words
/// where it can be (noteLines in static/js/auto_serial_lines.js).
List<String> noteLines(String note, [int width = _noteLine]) {
  final out = <String>[];
  var current = '';
  for (var word in note.trim().split(RegExp(r'\s+')).where((one) => one.isNotEmpty)) {
    while (word.length > width) {
      if (current.isNotEmpty) out.add(current);
      current = '';
      out.add(word.substring(0, width));
      word = word.substring(width);
    }
    if (word.isEmpty) continue;
    if (current.isNotEmpty && current.length + 1 + word.length > width) {
      out.add(current);
      current = word;
    } else {
      current = current.isEmpty ? word : '$current $word';
    }
  }
  return [...out, if (current.isNotEmpty) current];
}

String saleFile(Json document) => 'Sale_Invoice_${Doc.sale.numberOf(document)}.pdf';

/// The PDF of a saved sale, drawn by the website's own script
/// (static/js/sale_invoice_pdf.js) from what the website gives it: [details]
/// has the company's lines and the customer's (/sale/invoice-pdf/).
Map<String, Object?> salePaper(Json document, Json details, SignedIn stage) {
  final rows = rowsOf(document['items']), printed = document['pdf_notes'];
  final byQuantity = stage.stock == Stock.quantity;
  return {
    'filename': saleFile(document),
    'drawn': [
      'SaleInvoicePdf',
      'build',
      [
        {
          'id': Doc.sale.numberOf(document),
          'date': document['invoice_date'],
          'company': details['company'],
          'customer': {'name': document['Party'], ...?details['customer'] as Json?},
          'currency': stage.currency,
          'quantity': '${rows.fold(0, (sum, row) => sum + units(row['qty']))}',
          'total': priceSent(amount(document['total_amount'])),
          'items': [
            for (final row in rows)
              {
                'name': row['item_name'],
                'qty': units(row['qty']),
                'price': priceSent(amount(row['unit_price'])),
                'amount': priceSent(amount(row['unit_price']) * units(row['qty'])),
                'serials': byQuantity
                    ? noteLines(
                        [
                          for (final note in textsOf(row['notes']))
                            if (note.trim().isNotEmpty) note.trim(),
                        ].join(', '),
                      )
                    : textsOf(row['serials']),
                'ownLines': byQuantity,
              },
          ],
          'payments': [
            for (final (:how, :reference, :amount) in paidOf(document))
              {
                'label': [how, if (reference.isNotEmpty) reference].join('\n'),
                'amount': priceSent(amount),
              },
          ],
          'note': printed is Json ? '${printed['note'] ?? ''}' : '',
          'texts': [
            if (printed is Json)
              for (final row in rowsOf(printed['texts'])) {'title': row['title'], 'body': row['body']},
          ],
        },
      ],
    ],
  };
}
