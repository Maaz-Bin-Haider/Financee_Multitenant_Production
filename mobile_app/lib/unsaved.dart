import 'dart:convert';
import 'dart:math';

import 'package:flutter/foundation.dart';

import 'api.dart';
import 'attached.dart';
import 'drafts.dart';
import 'equity.dart';
import 'intake.dart';
import 'language.dart';
import 'masters.dart';
import 'phone.dart';
import 'returns.dart';
import 'sale.dart';
import 'session.dart';
import 'settings.dart';
import 'transfers.dart';
import 'vouchers.dart';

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
    partner: 'customer',
    files: true,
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
    partner: 'vendor',
    files: true,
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
    partner: 'customer',
    dated: 'return_date',
    files: true,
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
    partner: 'vendor',
    dated: 'return_date',
    files: true,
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
    partner: 'vendor',
    dated: 'as_of_date',
    amount: 'total_cost',
    delete: '/opening-stock/api/delete/',
    whole: true,
    alone: true,
    rights: (add: 'create_opening_stock', change: null, delete: 'delete_opening_stock'),
  ),

  // The three that move money (lib/vouchers.dart).
  receipt(
    'receipt',
    fresh: Phrase('New Receipt'),
    named: Phrase('Receipt'),
    past: Phrase('Receipts'),
    save: '/receipts/receipt/',
    open: '/receipts/receipt/get/',
    history: '/receipts/get-old-receipts/',
    days: '/receipts/get-receipts-date-wise/',
    number: 'receipt_id',
    sent: 'current_id',
    partner: 'party_name',
    dated: 'receipt_date',
    amount: 'amount',
    form: true,
    files: true,
    rights: (add: 'create_receipt', change: 'update_receipt', delete: 'delete_receipt'),
  ),
  payment(
    'payment',
    fresh: Phrase('New Payment'),
    named: Phrase('Payment'),
    past: Phrase('Payments'),
    save: '/payments/payment/',
    open: '/payments/payment/get/',
    history: '/payments/get-old-payments/',
    days: '/payments/get-payments-date-wise/',
    number: 'payment_id',
    sent: 'current_id',
    partner: 'party_name',
    dated: 'payment_date',
    amount: 'amount',
    form: true,
    files: true,
    rights: (add: 'create_payment', change: 'update_payment', delete: 'delete_payment'),
  ),
  contra(
    'contra',
    fresh: Phrase('New Transfer'),
    named: Phrase('Transfer'),
    past: Phrase('Transfers'),
    save: '/contra/contra/',
    open: '/contra/contra/get/',
    history: '/contra/get-old-contras/',
    days: '/contra/get-contras-date-wise/',
    number: 'contra_id',
    sent: 'current_id',
    partner: 'from_party_name',
    to: 'to_party_name',
    dated: 'contra_date',
    amount: 'amount',
    form: true,
    files: true,
    rights: (add: 'create_contra_entry', change: 'update_contra_entry', delete: 'delete_contra_entry'),
  ),

  // Pieces held for a customer until they are invoiced (lib/drafts.dart). Their
  // lists come whole, in an answer of their own, and so does a saved one.
  draft(
    'draft',
    fresh: Phrase('New Draft'),
    named: Phrase('Draft Invoice'),
    past: Phrase('Draft Invoices'),
    save: '/draft/save/',
    open: '/draft/get/',
    history: '/draft/summary/',
    number: 'draft_invoice_id',
    sent: 'draft_invoice_id',
    partner: 'customer',
    dated: 'draft_date',
    amount: 'indicative_value',
    delete: '/draft/delete/',
    whole: true,
    rows: 'drafts',
    within: 'draft',
    rights: (add: 'create_draft_invoice', change: 'update_draft_invoice', delete: 'delete_draft_invoice'),
  ),

  /// The sale of what a draft holds: for the server, a change of the draft.
  confirm(
    'confirm',
    fresh: Phrase('Confirm Draft'),
    named: Phrase('Confirm Draft'),
    past: Phrase('Confirm Draft'),
    save: '/draft/convert/',
    open: '/draft/get/',
    history: '/draft/summary/',
    number: 'draft_invoice_id',
    sent: 'draft_invoice_id',
    partner: 'customer',
    dated: 'draft_date',
    amount: 'indicative_value',
    whole: true,
    rows: 'drafts',
    within: 'draft',
    alone: true,
    rights: (add: 'confirm_draft_invoice', change: null, delete: null),
  ),
  draftReturn(
    'draft_return',
    fresh: Phrase('New Return'),
    named: Phrase('Confirmed Draft Return'),
    past: Phrase('Confirmed Draft Return History'),
    save: '/draft/return/save/',
    open: '/draft/return/get/',
    history: '/draft/return/summary/',
    number: 'draft_return_id',
    sent: 'draft_return_id',
    partner: 'customer',
    dated: 'return_date',
    delete: '/draft/return/delete/',
    whole: true,
    rows: 'returns',
    within: 'draft_return',
    rights: (add: 'create_draft_return', change: 'update_draft_return', delete: 'delete_draft_return'),
  ),

  /// Stock on its way between two of the company's locations
  /// (lib/transfers.dart). Its list has a page of its own.
  transfer(
    'transfer',
    fresh: Phrase('New stock transfer'),
    named: Phrase('Stock transfer'),
    past: Phrase('Stock transfers'),
    save: '/stock-locations/transfers/create/',
    open: '/stock-locations/lookup/transfer/',
    history: '/stock-locations/lookup/transfers/',
    number: 'id',
    sent: 'id',
    partner: 'from',
    to: 'to',
    dated: 'ship_date',
    within: 'transfer',
    alone: true,
    rights: (add: 'create_stock_transfer', change: null, delete: null),
  ),

  // What the others name (lib/masters.dart). A saved one is opened by its name,
  // and changed at the address it is opened at; none is ever deleted.
  party(
    'party',
    fresh: Phrase('Add Party'),
    named: Phrase('Party'),
    past: Phrase('Customers & Suppliers'),
    save: '/parties/add-new-party/',
    open: '/parties/update-party/',
    history: '/parties/parties-list/',
    number: 'party_id',
    sent: 'party_id',
    partner: 'party_name',
    form: true,
    within: 'party',
    alone: true,
    rights: (add: 'create_party', change: 'update_party', delete: null),
  ),
  item(
    'item',
    fresh: Phrase('Add Item'),
    named: Phrase('Item'),
    past: Phrase('Items'),
    save: '/items/add-new-item/',
    open: '/items/update-item/',
    history: '/items/items-list/',
    number: 'item_id',
    sent: 'item_id',
    partner: 'item_name',
    form: true,
    within: 'item',
    alone: true,
    rights: (add: 'create_item', change: 'update_item', delete: null),
  ),

  /// What the owner puts in and takes out (lib/equity.dart).
  ownerEquity(
    'owner_equity',
    fresh: Phrase('New owner entry'),
    named: Phrase('Owner Equity'),
    past: Phrase('Owner Equity'),
    save: '/owner-equity/api/add/',
    history: '/owner-equity/api/transactions/',
    number: 'txn_id',
    sent: 'txn_id',
    partner: 'account',
    dated: 'txn_date',
    amount: 'amount',
    delete: '/owner-equity/api/delete/',
    rights: (add: 'can_manage_owner_equity', change: null, delete: 'can_manage_owner_equity'),
  ),

  // What a company has one of (lib/settings.dart).
  openingCash(
    'opening_cash',
    fresh: Phrase('Opening Cash'),
    named: Phrase('Opening Cash'),
    past: Phrase('Opening Cash'),
    save: '/set-opening/api/opening-cash/set/',
    open: '/set-opening/api/opening-cash/',
    rights: (add: 'can_set_or_update_opening', change: 'can_set_or_update_opening', delete: null),
  ),
  invoicePdf(
    'invoice_pdf',
    fresh: Phrase('Invoice PDF'),
    named: Phrase('Invoice PDF'),
    past: Phrase('Invoice PDF'),
    save: '/settings/invoice-pdf/',
    open: '/mobile/api/screen/invoice_pdf/',
    rights: (add: 'manage_invoice_pdf', change: 'manage_invoice_pdf', delete: null),
  );

  const Doc(
    this.key, {
    required this.fresh,
    required this.named,
    required this.past,
    required this.save,
    required this.rights,
    this.open = '',
    this.history = '',
    this.number = '',
    this.sent = '',
    this.partner = '',
    this.dated = 'invoice_date',
    this.amount = 'total_amount',
    this.to,
    this.days,
    this._delete,
    this.whole = false,
    this.alone = false,
    this.form = false,
    this.files = false,
    this.rows,
    this.within,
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
  /// all of these days. Where these have an address of their own, [days], there
  /// are only the latest twenty.
  final String history;
  final String? days;

  /// Its number in a saved one, and in what is sent to save it.
  final String number;
  final String sent;

  /// Whom it is with, its day and what it comes to, in a line of the history;
  /// [to] is who gets it, where that is another one.
  final String partner;
  final String? to;
  final String dated;
  final String amount;

  /// Whether the history comes whole, and whether a saved one is opened by its
  /// number alone: there is none before or after it.
  final bool whole;
  final bool alone;

  /// Whether its page sends a form.
  final bool form;

  /// Whether a picture and a PDF can be attached to it.
  final bool files;

  /// Where the list and a saved one stand in their answers, unless they are the
  /// whole of it. Such a list is asked for with a POST.
  final String? rows;
  final String? within;

  final String? _delete;

  final ({String add, String? change, String? delete}) rights;

  /// As the server knows a save of it (mobile/saving.py), and the page of the
  /// website it is on (mobile/pages.py).
  String get kind => this == confirm ? draft.key : key;
  String get page => this == transfer ? 'stock_locations' : key;

  /// Whether it is one of those the others name.
  bool get master => this == party || this == item;

  /// Whether the company has one of it, and no list.
  bool get single => this == openingCash || this == invoicePdf;

  /// To open the one of this number, or the one before or after it.
  String openAt(int number) => this == transfer ? '$open$number/' : open;
  Map<String, String> asked(String which, int number) => switch (this) {
    transfer => const {},
    openingStock => {sent: '$number'},
    draft || confirm || draftReturn => {'nav': which, sent: '$number'},
    _ => {'action': which, 'current_id': '$number'},
  };

  /// The document in the answer to that; null when there is none.
  Json? read(Json body) => switch (within == null ? body : body[within]) {
    final Json document when document[number] != null => document,
    _ => null,
  };

  /// Where one is deleted, and with what.
  String get remove => _delete ?? save;
  Json removal(int number) => {if (_delete == null) 'action': 'delete', sent: number};

  int numberOf(Json document) => (document[number] as num).toInt();

  /// Whom it is with: one name, or two.
  List<String> namesIn(Json row) => [
    for (final side in [partner, ?to]) '${row[side] ?? ''}',
  ];

  static Doc? of(String key) => values.where((one) => one.key == key).firstOrNull;
}

/// A document being entered or changed, until the server has it.
abstract class Unsaved extends ChangeNotifier {
  Unsaved(this.doc, {this.number, this.version});

  Unsaved.kept(this.doc, Json kept)
    : number = (kept['number'] as num?)?.toInt(),
      version = kept['version'] as String?,
      key = kept['key'] as String? {
    if (kept['files'] case final Json names) {
      gone = {for (final kind in FileKind.values) kind: ?(names[kind.name] as String?)};
    }
  }

  final Doc doc;

  /// The saved document this changes, as it was when it was opened; null for
  /// a new one.
  final int? number;
  final String? version;

  /// Its place among the unfinished: a new sale is never kept from by a
  /// change of an old one.
  String get slot => number == null ? doc.key : '${doc.key} change';

  /// Where it is sent.
  String get path => doc.save;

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

  // ── Its files ──────────────────────────────────────────────

  final Map<FileKind, AttachedFile> _files = {};

  /// The names of those that were chosen before the phone closed the app. It
  /// keeps no file, so they are chosen again.
  Map<FileKind, String> gone = const {};

  /// Whether a picture and a PDF can go with it.
  bool get takesFiles => doc.files;

  List<(FileKind, AttachedFile)> get chosen => [for (final MapEntry(:key, :value) in _files.entries) (key, value)];
  AttachedFile? fileOf(FileKind kind) => _files[kind];

  void attach(FileKind kind, AttachedFile? file) {
    file == null ? _files.remove(kind) : _files[kind] = file;
    gone = {...gone}..remove(kind);
    changed();
  }

  /// While it is on its way: a file takes its time.
  Future<void>? sending;

  @mustCallSuper
  Json toJson() => {
    'number': number,
    'version': version,
    'key': key,
    if (_files.isNotEmpty || gone.isNotEmpty)
      'files': {
        for (final MapEntry(key: kind, value: name) in gone.entries) kind.name: name,
        for (final (kind, file) in chosen) kind.name: file.name,
      },
  };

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
          Doc.receipt || Doc.payment || Doc.contra => MoneyEntry.kept(doc, kept as Json),
          Doc.draft => DraftEntry.kept(_session, kept as Json),
          Doc.confirm => ConfirmEntry.kept(kept as Json),
          Doc.draftReturn => DraftReturnEntry.kept(_session, now, kept as Json),
          Doc.transfer => TransferEntry.kept(_session, kept as Json),
          Doc.party || Doc.item => MasterEntry.kept(doc, kept as Json),
          Doc.ownerEquity => EquityEntry.kept(kept as Json),
          Doc.openingCash => OpeningCashEntry.kept(kept as Json),
          Doc.invoicePdf => InvoicePdfEntry.kept(kept as Json),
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

/// Why nothing is saved without internet.
String get noInternet =>
    tr('No internet: nothing was saved. What you entered stays here. Save it when the internet is back.');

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

/// Sends a save or a delete to one of the website's addresses, under [key]: as
/// JSON, or as a [form] where its page has one.
///
/// What was saved comes back with a success as its `entry`. A refusal is read
/// only from an answer that is certainly one: without JSON, or from a server in
/// trouble, it may have been done all the same.
Future<Outcome> send(
  Session session,
  String path,
  String key,
  Json data, {
  String? version,
  bool form = false,
  List<(FileKind, AttachedFile)> files = const [],
}) async {
  // Known before anything is sent: there is no doubt then about what became of it.
  if (!await session.reached()) return NotSaved(noInternet);
  final answer = await _asked(session, path, data, key: key, version: version, form: form, files: files);
  if (answer == null || answer.json == null || answer.code >= 500) return const NoWord();
  // Only what was saved is named (mobile/saving.py). Its `status` can be about
  // something else, such as how much of an expense is attached.
  if (answer.body['entry'] case final Json entry when answer.code < 400) {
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
Future<Answer?> _asked(
  Session session,
  String path,
  Json body, {
  String? key,
  String? version,
  bool form = false,
  List<(FileKind, AttachedFile)> files = const [],
}) async {
  try {
    return await session.ask(
      path,
      send: form ? null : body,
      form: form ? body : null,
      key: key,
      version: version,
      files: files,
    );
  } on NoAnswer {
    return null;
  }
}
