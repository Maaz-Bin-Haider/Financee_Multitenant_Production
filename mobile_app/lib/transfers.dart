import 'amounts.dart';
import 'api.dart';
import 'deals.dart';
import 'figures.dart' show rowsOf;
import 'language.dart';
import 'said.dart';
import 'session.dart';
import 'unsaved.dart';

/// Stock a company keeps at more than one place, and the pieces on their way
/// between two of them. Nothing here changes a quantity or the books.

/// One of those places, with what is there, what leaves and what is on its way.
typedef Location = ({
  int id,
  String name,
  bool active,

  /// New bills go there; and it was the first one.
  bool usual,
  bool starting,
  int pieces,
  int leaving,
  int arriving,
});

Location locationOf(Json row) => (
  id: units(row['id']),
  name: '${row['name']}',
  active: row['active'] == true,
  usual: row['default'] == true,
  starting: row['starting'] == true,
  pieces: units(row['pieces']),
  leaving: units(row['leaving']),
  arriving: units(row['arriving']),
);

/// What a piece on a transfer can be, and a whole transfer.
String moveState(Object? state) => switch (state) {
  'in_shipping' => tr('In shipping'),
  'received' => tr('Received'),
  'cancelled' => tr('Cancelled'),
  'removed' => tr('Removed from its bill'),
  'returned' => tr('Returned to vendor'),
  'dropped' => tr('No longer in stock'),
  _ => '$state',
};

Tone? moveTone(Object? state) => switch (state) {
  'in_shipping' => Tone.warn,
  'received' => Tone.good,
  _ => null,
};

/// What can be done with the pieces of a transfer, to those in these states.
enum Act {
  receive({'in_shipping'}),
  undo({'received'}),
  cancel({'in_shipping', 'removed', 'returned'});

  const Act(this._states);

  final Set<String> _states;

  /// The serials it can be done to.
  List<String> of(Json transfer) => [
    for (final line in rowsOf(transfer['lines']))
      if (_states.contains(line['state'])) '${line['serial']}',
  ];
}

/// "Main to Shop".
String wayOf(Json transfer) => tr('%(from)s to %(to)s', {'from': '${transfer['from']}', 'to': '${transfer['to']}'});

/// Where one piece is that is to be shipped.
typedef Ready = ({String serial, String item, int? at, String place});

/// The serials of one kind of item, in the order they came.
Map<String, List<T>> byItem<T>(Iterable<T> all, String Function(T one) item) {
  final groups = <String, List<T>>{};
  for (final one in all) {
    groups.putIfAbsent(item(one), () => []).add(one);
  }
  return groups;
}

/// Pieces to be shipped from one location to another; or more pieces for a
/// transfer that is on its way.
class TransferEntry extends SerialEntry {
  TransferEntry(Session session, {required super.day}) : super(session, Doc.transfer);

  TransferEntry.more(Session session, Opened opened)
    : super(
        session,
        Doc.transfer,
        day: '${opened.document['ship_date']}',
        number: Doc.transfer.numberOf(opened.document),
        version: opened.version,
      ) {
    final document = opened.document;
    from = (id: units(document['from_id']), name: '${document['from']}');
    to = (id: units(document['to_id']), name: '${document['to']}');
    called = '${document['transfer_no']}';
  }

  TransferEntry.kept(Session session, Json kept)
    : from = _placeOf(kept['from']),
      to = _placeOf(kept['to']),
      called = kept['called'] as String,
      super.kept(session, Doc.transfer, kept) {
    for (final MapEntry(key: entered, value: one) in (kept['goods'] as Json).entries) {
      final [serial as String, item as String, at as int?, place as String] = one as List;
      goods[entered] = (serial: serial, item: item, at: at, place: place);
    }
  }

  static ({int id, String name})? _placeOf(Object? kept) => switch (kept) {
    [final int id, final String name] => (id: id, name: name),
    _ => null,
  };

  @override
  Json toJson() => {
    ...super.toJson(),
    'from': from == null ? null : [from!.id, from!.name],
    'to': to == null ? null : [to!.id, to!.name],
    'called': called,
    'goods': {
      for (final MapEntry(key: entered, value: one) in goods.entries)
        entered: [one.serial, one.item, one.at, one.place],
    },
  };

  /// The most serials of one transfer, and the longest note (stock_locations).
  static const most = 1000;
  static const longestNote = 500;

  ({int id, String name})? from;
  ({int id, String name})? to;

  /// The number of the one that gets more: "TR-12".
  String called = '';

  void setFrom(({int id, String name}) place) {
    from = place;
    if (to?.id == place.id) to = null;
    changed();
  }

  // ── The pieces ─────────────────────────────────────────────

  final Map<String, Ready> goods = {};
  final Map<String, Ready> _seen = {};

  @override
  Iterable<String> get placed => goods.keys;
  @override
  String? itemOf(String serial) => goods[serial]?.item;
  @override
  void place(String serial, String item) => goods[serial] = _seen[serial]!;
  @override
  void takeOut(String serial) => goods.remove(serial);

  /// Those that are not where the transfer ships from: known only once that is
  /// chosen, and others as soon as it is another place.
  List<String> get elsewhere => [
    for (final MapEntry(key: entered, value: one) in goods.entries)
      if (from != null && one.at != from!.id) entered,
  ];

  void leaveElsewhere() {
    elsewhere.forEach(goods.remove);
    changed();
  }

  String whyNot(String entered) => tr('%(serial)s is at %(location)s, not at the location this transfer ships from.', {
    'serial': goods[entered]!.serial,
    'location': goods[entered]!.place,
  });

  @override
  Future<Looked> look(List<String> serials) async {
    final items = <String, String>{}, why = <String, String>{};
    for (var at = 0; at < serials.length; at += most) {
      final some = serials.skip(at).take(most).toList();
      final answer = await session.ask('/stock-locations/lookup/serials/', send: {'serials': some});
      if (!answer.done) {
        if (answer.code == 400) why.addAll({for (final serial in some) serial: '${ltr(serial)}: ${answer.message}'});
        continue;
      }
      for (final one in rowsOf(answer.body['serials'])) {
        final entered = '${one['entered']}', serial = '${one['serial'] ?? entered}', what = {'serial': serial};
        if (one['found'] != true) {
          why[entered] = tr('%(serial)s was not found.', what);
        } else if (one['state'] != 'in_stock') {
          why[entered] = tr('%(serial)s is not in stock.', what);
        } else if (one['in_shipping'] == true) {
          why[entered] = tr('%(serial)s is already in shipping on transfer %(transfer)s.', {
            ...what,
            'transfer': '${one['transfer_no']}',
          });
        } else {
          items[entered] = '${one['item_name']}';
          _seen[entered] = (
            serial: serial,
            item: '${one['item_name']}',
            at: one['location_id'] == null ? null : units(one['location_id']),
            place: '${one['location'] ?? ''}',
          );
        }
      }
    }
    return (items: items, why: why);
  }

  // ── The whole ──────────────────────────────────────────────

  @override
  int get pieces => goods.length;
  @override
  int get total => 0;

  @override
  bool get empty => goods.isEmpty && waiting.isEmpty && note.trim().isEmpty && (number != null || to == null);

  @override
  String get about => [
    if (from != null && to != null) tr('%(from)s to %(to)s', {'from': from!.name, 'to': to!.name}),
    if (pieces > 0) piecesText(pieces),
  ].join(' · ');

  @override
  List<Need> get needs => [
    if (from == null || to == null) (text: tr('Choose two different active locations.'), spot: Spot.to),
    if ((goods.isEmpty && waiting.isEmpty) || pieces > most)
      (text: tr('Scan or paste between 1 and 1000 serials.'), spot: Spot.serials),
    for (final entered in elsewhere) (text: whyNot(entered), spot: Spot.items),
    ...unchecked(Spot.serials),
  ];

  @override
  String get path => number == null ? super.path : '/stock-locations/transfers/$number/add/';

  @override
  Json get data => {
    if (number == null) ...{'from_id': from!.id, 'to_id': to!.id, 'ship_date': day, 'note': note.trim()},
    'serials': [for (final one in goods.values) one.serial],
    // The website's own key for it, beside the app's.
    'request_key': key,
  };
}

String slipFile(Json transfer) => 'transfer-${transfer['transfer_no']}.pdf';

/// The paper that goes with the pieces, drawn by web/transfer_pdf.js as the
/// website's page draws it.
Map<String, Object?> slipPaper(Json transfer, SignedIn stage) => {
  'filename': slipFile(transfer),
  'drawn': [
    'FinanceeTransferPdf',
    'build',
    [
      transfer,
      stage.company,
      {
        'title': tr('STOCK TRANSFER SLIP'),
        'transfer': tr('Transfer'),
        'date': tr('Ship date'),
        'from': tr('From location'),
        'to': tr('To location'),
        'note': tr('Transfer note'),
        'item': tr('ITEM'),
        'serials': tr('SERIALS'),
        'quantity': tr('QTY'),
        // What travels: every piece except those taken off the transfer.
        'total': tr('Total pieces: %(count)s', {
          'count': rowsOf(transfer['lines']).where((line) => line['state'] != 'cancelled').length,
        }),
        'sender': tr('Sent by (name and signature)'),
        'receiver': tr('Received by (name and signature)'),
      },
    ],
  ],
};
