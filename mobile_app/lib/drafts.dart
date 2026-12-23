import 'amounts.dart';
import 'api.dart';
import 'deals.dart';
import 'figures.dart' show rowsOf;
import 'language.dart';
import 'returns.dart';
import 'sale.dart';
import 'session.dart';
import 'typed.dart';
import 'unsaved.dart';

// ── A draft: pieces held for a customer ──────────────────────────

/// What a draft is called. The server names its states in English.
String draftState(Object? label) => switch ('${label ?? ''}') {
  'Open' => tr('Still open'),
  'Partially Converted' => tr('Partially Converted'),
  'Converted' => tr('Converted'),
  'Cancelled' => tr('Cancelled'),
  'Sale deleted' => tr('Sale deleted'),
  'Sale partly deleted' => tr('Sale partly deleted'),
  final other => other,
};

bool isOpen(Json draft) => draft['status'] == 'Open';

/// Pieces that stand on a draft without a price. What the others come to is not
/// what the invoice will be.
String withoutRate(int pieces) => counted(
  pieces,
  const Phrase('1 piece has no agreed rate yet, so this value is not complete.'),
  const Phrase('%(n)s pieces have no agreed rate yet, so this value is not complete.'),
);

/// Serials held for a customer. A line may have a price already: an expected
/// one, which nobody is bound to.
class DraftEntry extends SerialEntry with SerialLines {
  DraftEntry(Session session, {required super.day}) : super(session, Doc.draft);

  /// A saved one, to change it.
  DraftEntry.edit(Session session, Opened opened)
    : super(
        session,
        Doc.draft,
        day: opened.document['draft_date'] as String,
        number: Doc.draft.numberOf(opened.document),
        version: opened.version,
      ) {
    final document = opened.document;
    party = '${document['Party'] ?? ''}';
    note = '${document['description'] ?? ''}';
    for (final row in rowsOf(document['items'])) {
      final item = '${row['item_name']}', serials = textsOf(row['serials']), rate = cents(row['unit_price']);
      if (serials.isEmpty) continue; // all of them released
      lines.add(SerialLine(item, price: rate == null ? '' : exact(rate), serials: serials));
      _own.addAll({for (final serial in serials) serial: item});
    }
  }

  DraftEntry.kept(Session session, Json kept) : super.kept(session, Doc.draft, kept) {
    for (final line in rowsOf(kept['lines'])) {
      lines.add(SerialLine(line['item'] as String, price: line['price'] as String, serials: textsOf(line['serials'])));
    }
    _own.addAll((kept['own'] as Json).cast<String, String>());
  }

  @override
  Json toJson() => {
    ...super.toJson(),
    'lines': [
      for (final line in serialLines) {'item': line.item, 'price': line.price, 'serials': line.serials},
    ],
    'own': _own,
  };

  /// Those of the saved one. The server would say of them that they are held.
  final Map<String, String> _own = {};

  @override
  Future<Looked> look(List<String> serials) async {
    final others = [
      for (final serial in serials)
        if (!_own.containsKey(serial)) serial,
    ];
    final looked = await lookEach(others, (serial) => session.ask('/draft/serial/lookup/', send: {'serial': serial}));
    for (final serial in serials) {
      if (_own[serial] case final item?) looked.items[serial] = item;
    }
    return looked;
  }

  static bool _priced(SaleLine line) => line.price.trim().isNotEmpty;

  int get unpriced => lines.fold(0, (sum, line) => _priced(line) ? sum : sum + line.pieces);

  @override
  List<Need> get needs => [
    if (party.isEmpty) (text: tr('Please select a customer / party name before saving.'), spot: Spot.party),
    if (lines.isEmpty && waiting.isEmpty) (text: tr('Add at least one serial number.'), spot: Spot.serials),
    for (final line in lines)
      ...switch (priceOf(line.price).problem) {
        PriceProblem.decimals => [
          (text: tr('%(item)s: a price can have two decimals at most.', {'item': line.item}), spot: line as Object),
        ],
        PriceProblem.wrong => [
          (text: tr('%(item)s: the expected rate is not a number.', {'item': line.item}), spot: line as Object),
        ],
        _ => const <Need>[],
      },
    ...unchecked(Spot.serials),
  ];

  @override
  Json get data => {
    'draft_invoice_id': number,
    'party_name': party,
    'draft_date': day,
    'description': note.trim(),
    'items': [
      for (final line in serialLines)
        {
          'item_name': line.item,
          'qty': line.pieces,
          // None is sent as none: a nought would be a price.
          'unit_price': _priced(line) ? priceSent(priceOf(line.price).cents) : null,
          'serials': line.serials,
        },
    ],
  };
}

String proformaFile(Json draft) => 'Proforma_${Doc.draft.numberOf(draft)}.pdf';

/// The paper of a draft, from the website's own script
/// (static/js/draft_reports.js).
Map<String, Object?> proforma(Json draft) => {
  'filename': proformaFile(draft),
  'made': [
    'DraftReports',
    'proformaPdfOptions',
    [draft, const <String, Object?>{}],
  ],
};

/// The list of drafts, or of their returns, as a PDF of the same script.
({String name, Map<String, Object?> document}) draftList(Doc doc, List<Json> rows, ({String from, String to})? days) {
  final name = [
    doc == Doc.draftReturn ? 'Draft_Returns' : 'Draft_History',
    if (days != null) ...[days.from, 'to', days.to],
  ].join('_');
  return (
    name: '$name.pdf',
    document: {
      'filename': '$name.pdf',
      'made': [
        'DraftReports',
        doc == Doc.draftReturn ? 'returnHistoryPdfOptions' : 'historyPdfOptions',
        [
          rows,
          {
            if (days != null) ...{'from': days.from, 'to': days.to},
          },
        ],
      ],
    },
  );
}

// ── Making a sale of a draft ─────────────────────────────────────

/// One line of a draft, and which of its pieces are invoiced now.
class ConfirmLine {
  ConfirmLine(this.item, this.costs, {this.expected, this.price = '', Iterable<String>? ticked})
    : ticked = {...ticked ?? costs.keys};

  final String item;

  /// Every piece still held, with what it cost: null where nobody knows.
  final Map<String, int?> costs;

  /// The price the draft was made with.
  final int? expected;

  /// As typed.
  String price;
  final Set<String> ticked;

  int get _rate => priceOf(price).cents;
  int get cents => _rate * ticked.length;

  /// The pieces that would go for less than they cost. Each on its own: one
  /// line can hold pieces that were bought at several prices.
  List<({String serial, int cost, int rate})> get losing => priceOf(price).problem != null
      ? const []
      : [
          for (final MapEntry(key: serial, value: cost) in costs.entries)
            if (cost != null && ticked.contains(serial) && _rate < cost) (serial: serial, cost: cost, rate: _rate),
        ];
}

/// The pieces of a draft that are invoiced now, each line at its agreed price.
class ConfirmEntry extends Unsaved {
  ConfirmEntry(Opened opened, {required this.day})
    : party = '${opened.document['Party'] ?? ''}',
      super(Doc.confirm, number: Doc.confirm.numberOf(opened.document), version: opened.version) {
    for (final row in rowsOf(opened.document['items'])) {
      final costs = {
        for (final one in rowsOf(row['reserved_details']))
          '${one['serial']}': cents(one['final_cost'] ?? one['unit_cost']),
      };
      final serials = textsOf(row['serials']), expected = cents(row['unit_price']);
      if (serials.isEmpty) continue;
      lines.add(
        ConfirmLine(
          '${row['item_name']}',
          {for (final serial in serials) serial: costs[serial]},
          expected: expected,
          price: expected == null ? '' : priceText(expected),
        ),
      );
    }
  }

  ConfirmEntry.kept(Json kept)
    : party = kept['party'] as String,
      day = kept['day'] as String,
      super.kept(Doc.confirm, kept) {
    for (final line in rowsOf(kept['lines'])) {
      lines.add(
        ConfirmLine(
          line['item'] as String,
          (line['costs'] as Json).cast<String, int?>(),
          expected: line['expected'] as int?,
          price: line['price'] as String,
          ticked: textsOf(line['ticked']),
        ),
      );
    }
  }

  @override
  Json toJson() => {
    ...super.toJson(),
    'party': party,
    'day': day,
    'lines': [
      for (final line in lines)
        {
          'item': line.item,
          'costs': line.costs,
          'expected': line.expected,
          'price': line.price,
          'ticked': [...line.ticked],
        },
    ],
  };

  final String party;

  /// The day of the sale.
  String day;
  final List<ConfirmLine> lines = [];

  /// There is at most one: it begins with a draft that is there already.
  @override
  String get slot => doc.key;

  @override
  bool get empty => false;

  int get pieces => lines.fold(0, (sum, line) => sum + line.ticked.length);
  int get held => lines.fold(0, (sum, line) => sum + line.costs.length);
  int get total => lines.fold(0, (sum, line) => sum + line.cents);
  Iterable<String> get ticked => lines.expand((line) => line.ticked);

  @override
  String get about => [party, if (pieces > 0) piecesText(pieces)].join(' · ');

  /// Another change, made by the page.
  void set(void Function() change) {
    change();
    changed();
  }

  void tickAll(bool on) => set(() {
    for (final line in lines) {
      on ? line.ticked.addAll(line.costs.keys) : line.ticked.clear();
    }
  });

  List<({String serial, int cost, int rate})> get losing => [for (final line in lines) ...line.losing];

  List<Need> get needs => [
    if (pieces == 0) (text: tr('Tick the serials you are invoicing now.'), spot: Spot.serials),
    for (final line in lines)
      if (line.ticked.isNotEmpty)
        ...switch (priceOf(line.price).problem) {
          null => const <Need>[],
          PriceProblem.decimals => [
            (text: tr('%(item)s: a price can have two decimals at most.', {'item': line.item}), spot: line as Object),
          ],
          _ => [
            (text: tr('%(item)s: enter the agreed rate.', {'item': line.item}), spot: line as Object),
          ],
        },
  ];

  @override
  Json get data => {
    'draft_invoice_id': number,
    'invoice_date': day,
    'items': [
      for (final line in lines)
        if (line.ticked.isNotEmpty)
          {
            'item_name': line.item,
            'qty': line.ticked.length,
            'unit_price': priceSent(priceOf(line.price).cents),
            'serials': [...line.costs.keys.where(line.ticked.contains)],
          },
    ],
  };
}

// ── What comes back of a sale that was a draft ───────────────────

/// Nobody types whose return it is: its first piece says it, and a piece of
/// another customer has to come back on a document of its own.
class DraftReturnEntry extends ReturnEntry {
  DraftReturnEntry(Session session, {required super.day}) : super(session, Doc.draftReturn, Stock.serial);

  DraftReturnEntry.edit(Session session, Opened opened) : super.edit(session, Doc.draftReturn, Stock.serial, opened);

  DraftReturnEntry.kept(Session session, SignedIn stage, Json kept) : super.kept(session, stage, Doc.draftReturn, kept);

  final Map<String, String> _customers = {};

  @override
  Future<Answer> askOf(String serial) => session.ask('/draft/return/serial/lookup/', send: {'serial': serial});

  @override
  void heard(String serial, Json said) {
    super.heard(serial, said);
    _customers[serial] = '${said['customer_name'] ?? ''}';
  }

  @override
  Future<Looked> look(List<String> serials) async {
    final looked = await super.look(serials);
    var whose = party;
    for (final serial in serials) {
      final customer = _customers[serial];
      if (!looked.items.containsKey(serial) || own.containsKey(serial) || customer == null) continue;
      if (whose.isEmpty) whose = customer;
      if (customer == whose) continue;
      looked.items.remove(serial);
      looked.why[serial] = tr(
        'Serial "%(serial)s" was sold to %(customer)s, but this return is for %(other)s. Return it on its own document.',
        {'serial': serial, 'customer': customer, 'other': whose},
      );
    }
    return looked;
  }

  /// The customer goes with the last piece, and comes with the first.
  @override
  void changed() {
    if (number == null) {
      if (back.isEmpty) {
        party = '';
      } else if (party.isEmpty) {
        party = _customers[back.keys.first] ?? '';
      }
    }
    super.changed();
  }

  @override
  List<Need> get needs => [
    if (back.isEmpty && waiting.isEmpty) (text: tr('Enter at least one serial number.'), spot: Spot.serials),
    ...unchecked(Spot.serials),
  ];

  @override
  Json get data => {
    'draft_return_id': number,
    'party_name': party,
    'return_date': day,
    'description': note.trim(),
    'serials': [...back.keys],
  };
}
