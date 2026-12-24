import 'dart:async';

import 'package:flutter/foundation.dart';

import 'amounts.dart' show units;
import 'api.dart';
import 'figures.dart' show rowsOf;
import 'matcher.dart';
import 'session.dart';
import 'shipping.dart';
import 'transfers.dart' show Location, locationOf;

/// An item kept by quantity, and how many pieces of it are in stock.
typedef Stocked = ({String name, int count});
typedef Bank = ({String key, String name});

/// The places a company keeps its stock at, and the one a bill puts it unless
/// told otherwise.
typedef Sites = ({List<({int id, String name})> all, int? usual});

/// A text of the company's for the PDF of a sale, and whether a new sale has it
/// ticked.
typedef ReadyText = ({int id, String title, String body, bool always});

ReadyText readyText(Json row) =>
    (id: units(row['text_id']), title: '${row['title']}', body: '${row['body']}', always: row['on_new_sales'] == true);

/// An item by its name, as the website compares them: in capitals.
String itemKey(String name) => name.trim().toUpperCase();

/// What the website writes into one of its pages for the page's script, and has
/// no address for (mobile/screens.py). Held while the app is open, and asked for
/// again whenever the page is opened: the pieces in stock change.
class Carried extends ChangeNotifier {
  Carried(this._session, this.page);

  final Session _session;
  final String page;
  Future<void>? _asking;

  bool get asking => _asking != null;

  /// Whether it ever came, and whether the last try did not.
  bool known = false;
  bool failed = false;

  /// Null for someone who may not see the names of parties.
  List<Entry<String>>? parties = const [];

  /// The items a line may name with a quantity: all of them, some or none, by
  /// how the company keeps its stock.
  List<Entry<Stocked>> items = const [];
  Map<String, int> stock = const {};
  List<Bank> banks = const [];

  /// Null where the PDF of a sale has no notes.
  List<ReadyText>? texts;

  /// Every item there is, for a purchase; null for someone who may not see them.
  List<Entry<String>>? names = const [];

  /// Null where the company does not keep its stock by location, or enters no
  /// shipping on its bills.
  Sites? sites;
  ShippingWays? shipping;

  /// Whether payments stand on invoices and bills: a return may set some free.
  bool releases = false;

  /// Whether one of these documents may have payments that stand on it, or
  /// stand on others, and an expense may have stock it was spent on; and whether
  /// a bill tells what its pieces cost with these.
  bool allocates = false;
  bool attaches = false;
  bool costs = false;

  /// Whether the page says at which location the entered pieces are.
  bool places = false;

  /// Of the page of the stock locations: these, and whether its user may change
  /// them, ship between them and receive. All of it stays to be read after the
  /// company has switched them off.
  List<Location> locations = const [];
  bool enabled = false;
  bool manages = false;
  bool ships = false;
  bool receives = false;

  /// Whether they may see what is on its way, and how many of these come at once.
  bool moves = false;
  int most = 0;

  /// A change of the locations answers with all of them as they are then.
  void located(Object? rows) {
    if (rows is! List) return;
    locations = [for (final row in rowsOf(rows)) locationOf(row)];
    notifyListeners();
  }

  Future<void> ask() => _asking ??= _ask().whenComplete(() {
    _asking = null;
    _soon?.complete();
    _soon = null;
    notifyListeners();
  });

  /// Asks, and goes on as soon as there is something: what this phone kept of
  /// the last time is enough to begin with.
  Future<void> soon() {
    final soon = _soon ??= Completer<void>();
    ask();
    return soon.future;
  }

  Completer<void>? _soon;

  Future<void> _ask() async {
    Json body = const {};
    try {
      final answer = await _session.ask(
        '/mobile/api/screen/$page/',
        early: (kept) {
          _take(kept.body);
          _soon?.complete();
          _soon = null;
          notifyListeners();
        },
      );
      if (answer.code == 200 && answer.done) body = answer.body;
    } on NoAnswer {
      // Told where it is missed.
    }
    failed = body.isEmpty;
    if (!failed) _take(body);
  }

  void _take(Json body) {
    known = true;
    parties = _named(body['parties']);
    names = _named(body['names']);
    final stocked = <Stocked>[
      for (final row in rowsOf(body['items'])) (name: '${row['item_name']}', count: units(row['in_stock'])),
    ];
    items = [for (final one in stocked) Entry(one, one.name)];
    stock = {for (final one in stocked) itemKey(one.name): one.count};
    banks = [for (final row in rowsOf(body['banks'])) (key: '${row['key']}', name: '${row['name']}')];
    texts = body['texts'] is List ? [for (final row in rowsOf(body['texts'])) readyText(row)] : null;
    sites = switch (body['location']) {
      {'locations': final List rows, 'default_id': final int? usual} => (
        all: [for (final row in rowsOf(rows)) (id: units(row['id']), name: '${row['name']}')],
        usual: usual,
      ),
      _ => null,
    };
    shipping = body['shipping'] is Json ? ShippingWays.of(body['shipping'] as Json) : null;
    releases = body['releases'] == true;
    allocates = body['allocates'] == true;
    attaches = body['attaches'] == true;
    costs = body['costs'] == true;
    places = body['places'] == true;
    locations = [for (final row in rowsOf(body['locations'])) locationOf(row)];
    enabled = body['enabled'] == true;
    manages = body['manages'] == true;
    moves = body['transfers'] is Json;
    if (body['transfers'] case final Json transfers) {
      ships = transfers['can_ship'] == true;
      receives = transfers['can_receive'] == true;
      most = units(transfers['limit']);
    } else {
      ships = receives = false;
    }
  }

  static List<Entry<String>>? _named(Object? names) =>
      names is List ? [for (final name in names.cast<String>()) Entry(name, name)] : null;
}
