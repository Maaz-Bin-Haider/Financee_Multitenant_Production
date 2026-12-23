import 'dart:convert';
import 'dart:math';

import 'package:flutter/foundation.dart';

import 'api.dart';
import 'intake.dart';
import 'language.dart';
import 'phone.dart';
import 'returns.dart';
import 'sale.dart';
import 'session.dart';

/// The documents this app opens and saves, at the website's own addresses.
enum Doc {
  sale(
    'sale',
    fresh: Phrase('New Sale'),
    named: Phrase('Sale Invoice'),
    past: Phrase('Sale History'),
    save: '/sale/sales/',
    open: '/sale/get-sale/',
    history: '/sale/get-sale-summary/',
    number: 'sales_invoice_id',
    sent: 'sale_id',
    party: 'customer',
    rights: (add: 'create_sale', change: 'update_sale', delete: 'delete_sale'),
  ),
  purchase(
    'purchase',
    fresh: Phrase('New Purchase'),
    named: Phrase('Purchase Invoice'),
    past: Phrase('Purchase History'),
    save: '/purchase/purchasing/',
    open: '/purchase/get-purchase/',
    history: '/purchase/get-purchase-summary/',
    number: 'purchase_invoice_id',
    sent: 'purchase_id',
    party: 'vendor',
    rights: (add: 'create_purchase', change: 'update_purchase', delete: 'delete_purchase'),
  ),
  saleReturn(
    'sale_return',
    fresh: Phrase('New Sale Return'),
    named: Phrase('Sale Return'),
    past: Phrase('Sale Return History'),
    save: '/saleReturn/create-sale-return/',
    open: '/saleReturn/get-sale-return/',
    history: '/saleReturn/get-sale-return-summary/',
    number: 'sales_return_id',
    sent: 'return_id',
    party: 'customer',
    dated: 'return_date',
    rights: (add: 'create_sale_return', change: 'update_sale_return', delete: 'delete_sale_return'),
  ),
  purchaseReturn(
    'purchase_return',
    fresh: Phrase('New Purchase Return'),
    named: Phrase('Purchase Return'),
    past: Phrase('Purchase Return History'),
    save: '/purchaseReturn/create-purchase-return/',
    open: '/purchaseReturn/get-purchase-return/',
    history: '/purchaseReturn/get-purchase-return-summary/',
    number: 'purchase_return_id',
    sent: 'return_id',
    party: 'vendor',
    dated: 'return_date',
    rights: (add: 'create_purchase_return', change: 'update_purchase_return', delete: 'delete_purchase_return'),
  ),

  /// Its list comes whole, and nothing of a saved one can be changed.
  openingStock(
    'opening_stock',
    fresh: Phrase('Add Opening Stock'),
    named: Phrase('Opening Stock'),
    past: Phrase('Opening Stock Loads'),
    save: '/opening-stock/api/create/',
    open: '/opening-stock/api/details/',
    history: '/opening-stock/api/list/',
    number: 'opening_stock_id',
    sent: 'id',
    party: 'vendor',
    dated: 'as_of_date',
    amount: 'total_cost',
    delete: '/opening-stock/api/delete/',
    whole: true,
    rights: (add: 'create_opening_stock', change: null, delete: 'delete_opening_stock'),
  );

  const Doc(
    this.key, {
    required this.fresh,
    required this.named,
    required this.past,
    required this.save,
    required this.open,
    required this.history,
    required this.number,
    required this.sent,
    required this.party,
    required this.rights,
    this.dated = 'invoice_date',
    this.amount = 'total_amount',
    this._delete,
    this.whole = false,
  });

  /// As the server calls it (mobile/saving.py), and its page (places.dart).
  final String key;

  /// A new one, a saved one, and the list of all.
  final Phrase fresh;
  final Phrase named;
  final Phrase past;

  final String save;

  /// What it is opened with is in [asked].
  final String open;

  /// The latest twenty; with `skip` those before them, with `from` and `to`
  /// all of these days.
  final String history;

  /// Its number in a saved one, and in what is sent to save it.
  final String number;
  final String sent;

  /// Whom it is with, its day and what it comes to, in a line of the history.
  final String party;
  final String dated;
  final String amount;

  /// Whether the history comes whole, and a saved one is opened by its number
  /// alone.
  final bool whole;

  final String? _delete;

  final ({String add, String? change, String delete}) rights;

  /// To open the one of this number, or the one before or after it.
  Map<String, String> asked(String which, int number) =>
      whole ? {sent: '$number'} : {'action': which, 'current_id': '$number'};

  /// Where one is deleted, and with what.
  String get remove => _delete ?? save;
  Json removal(int number) => {if (_delete == null) 'action': 'delete', sent: number};

  int numberOf(Json document) => (document[number] as num).toInt();

  static Doc? of(String key) => values.where((one) => one.key == key).firstOrNull;
}

/// A document being entered or changed, until the server has it.
abstract class Unsaved extends ChangeNotifier {
  Unsaved(this.doc, {this.number, this.version});

  Unsaved.kept(this.doc, Json kept)
    : number = (kept['number'] as num?)?.toInt(),
      version = kept['version'] as String?,
      key = kept['key'] as String?;

  final Doc doc;

  /// The saved document this changes, as it was when it was opened; null for
  /// a new one.
  final int? number;
  final String? version;

  /// Its place among the unfinished: a new sale is never kept from by a
  /// change of an old one.
  String get slot => number == null ? doc.key : '${doc.key} change';

  /// The key of a save that has no answer yet. Until there is one nobody
  /// knows whether it was done, and nothing may be changed or sent again.
  String? key;

  /// Whether there is nothing in it worth keeping.
  bool get empty;

  /// Whom it is for and how much it is: "Al Noor Mobile · 3 pieces".
  String get about;

  /// What the website's page would send to save it, and what it adds once the
  /// user has said yes to its question.
  Json get data;
  Json get agreed => const {'force': true};

  @mustCallSuper
  Json toJson() => {'number': number, 'version': version, 'key': key};

  void changed() => notifyListeners();
}

/// The unfinished entries: of each kind at most a new one and a change. They
/// are kept on the phone for the person and the company they belong to, under
/// a code of the server's (mobile/access.py), and for nobody else: a phone may
/// close the app at any moment, and a session may end in the middle of one.
class Unfinished extends ChangeNotifier {
  Unfinished(this._phone, this._session);

  final Phone _phone;
  final Session _session;
  final Map<String, Unsaved> _all = {};
  String? _owner;

  Iterable<Unsaved> get all => _all.values;
  Unsaved? operator [](String slot) => _all[slot];

  /// Someone signed in. What another left is removed.
  void belongTo(SignedIn now) {
    if (_owner == now.owner) return;
    _forget();
    _owner = now.owner;
    for (final MapEntry(key: slot, value: kept) in _entriesOf(now.owner).entries) {
      try {
        final doc = Doc.of(slot.split(' ').first)!;
        final one = switch (doc) {
          Doc.sale => SaleEntry.kept(_session, now, kept as Json),
          Doc.purchase || Doc.openingStock => IntakeEntry.kept(_session, now, doc, kept as Json),
          Doc.saleReturn || Doc.purchaseReturn => ReturnEntry.kept(_session, now, doc, kept as Json),
        };
        if (one.slot == slot) _all[slot] = one;
      } catch (_) {
        // Written by another version of the app, and of no use to this one.
      }
    }
    for (final entry in _all.values) {
      entry.addListener(_write);
    }
    _write();
  }

  Json _entriesOf(String owner) {
    try {
      if (jsonDecode(_phone.kept ?? 'null') case {'owner': final String whose, 'entries': final Json entries}
          when whose == owner) {
        return entries;
      }
    } on FormatException {
      // Not ours.
    }
    return const {};
  }

  void keep(Unsaved entry) {
    final other = _all[entry.slot];
    if (other != entry) {
      other?.removeListener(_write);
      _all[entry.slot] = entry..addListener(_write);
    }
    _write();
  }

  void drop(Unsaved entry) {
    if (_all[entry.slot] != entry) return;
    entry.removeListener(_write);
    _all.remove(entry.slot);
    _write();
  }

  /// Signed out: nothing stays on the phone.
  void clear() {
    _forget();
    _owner = null;
    _phone.kept = null;
  }

  void _forget() {
    for (final entry in _all.values) {
      entry.removeListener(_write);
    }
    _all.clear();
  }

  void _write() {
    final worth = {
      for (final entry in _all.values)
        if (!entry.empty) entry.slot: entry.toJson(),
    };
    _phone.kept = worth.isEmpty ? null : jsonEncode({'owner': _owner, 'entries': worth});
    notifyListeners();
  }
}

// ── Saving ───────────────────────────────────────────────────────

/// A document as the server has it now, the name of exactly that state, and what
/// Team Activity is told by when its PDF is sent (screens/share.dart).
typedef Opened = ({Json document, String version, String? ticket});

/// What became of a save or a delete.
sealed class Outcome {
  const Outcome();
}

class Saved extends Outcome {
  Saved(Json entry, {String? ticket, this.message = ''})
    : number = (entry['id'] as num).toInt(),
      opened = switch (entry) {
        {'document': final Json document, 'version': final String version} => (
          document: document,
          version: version,
          ticket: ticket,
        ),
        _ => null,
      };

  final int number;

  /// Null when it is deleted, or its user may not see it.
  final Opened? opened;

  /// The website's own words for it.
  final String message;
}

/// Nothing was saved, and why.
class NotSaved extends Outcome {
  const NotSaved(this.message, {this.changed = false, this.gone = false});

  final String message;

  /// Someone else changed the document since it was opened, or deleted it.
  final bool changed;
  final bool gone;
}

/// Nothing was saved yet: the server asks whether it really should.
class Question extends Outcome {
  const Question(this.message);

  final String message;
}

/// Whether it was saved is not known.
class NoWord extends Outcome {
  const NoWord();
}

final _random = Random.secure();

/// A key no other save has: a random UUID.
String newKey() {
  final bytes = List.generate(16, (_) => _random.nextInt(256));
  bytes[6] = bytes[6] & 0x0f | 0x40;
  bytes[8] = bytes[8] & 0x3f | 0x80;
  final hex = [for (final byte in bytes) byte.toRadixString(16).padLeft(2, '0')].join();
  return [
    for (final (from, to) in [(0, 8), (8, 12), (12, 16), (16, 20), (20, 32)]) hex.substring(from, to),
  ].join('-');
}

/// Sends a save or a delete to one of the website's addresses, under [key].
///
/// What was saved comes back with a success as its `entry`. A refusal is read
/// only from an answer that is certainly one: without JSON, or from a server in
/// trouble, it may have been done all the same.
Future<Outcome> send(Session session, String path, String key, Json data, {String? version}) async {
  final answer = await _asked(session, path, data, key: key, version: version);
  if (answer == null || answer.json == null || answer.code >= 500) return const NoWord();
  if (answer.body['entry'] case final Json entry when answer.done) {
    return Saved(entry, ticket: answer.ticket, message: answer.message);
  }
  if (answer.flag('confirm')) return Question(answer.message);
  return switch (answer.status) {
    // Another copy of it is at work, or it says it is done and not what it is.
    'saving' || 'success' => const NoWord(),
    'stale' => NotSaved(answer.message, changed: true),
    'deleted' => NotSaved(answer.message, changed: true, gone: true),
    _ => NotSaved(answer.message.isEmpty ? tr('Something went wrong. Please try again.') : answer.message),
  };
}

/// Asks what became of [key], sent for a document of this [kind]
/// (mobile/saving.py). When it was not saved, it no longer can be: the server
/// refuses the key from then on.
///
/// Any other answer, such as that the session has ended, says nothing about
/// the key: it stays unknown.
Future<Outcome> settle(Session session, String kind, String key) async {
  Future<Outcome> ask() async {
    final answer = await _asked(session, '/mobile/api/settle/', {'kind': kind, 'key': key});
    return switch (answer?.body) {
      {'saved': true, 'entry': final Json entry} when answer!.done => Saved(entry),
      {'saved': false} when answer!.done => NotSaved(
        tr('The connection was lost on the way, and nothing was saved. Try again.'),
      ),
      _ => const NoWord(),
    };
  }

  final outcome = await ask();
  if (outcome is! NoWord) return outcome;
  // The page's token may be an old one: asking who is signed in brings a new.
  return await session.refresh(quietly: true) ? ask() : outcome;
}

/// The server's answer; null when none came.
Future<Answer?> _asked(Session session, String path, Json body, {String? key, String? version}) async {
  try {
    return await session.ask(path, send: body, key: key, version: version);
  } on NoAnswer {
    return null;
  }
}
