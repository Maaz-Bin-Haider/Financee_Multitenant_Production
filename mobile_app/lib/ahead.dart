import 'dart:async';
import 'dart:convert';
import 'dart:math';

import 'package:flutter/foundation.dart';

import 'amounts.dart';
import 'api.dart';
import 'board.dart' show Pace;
import 'closing.dart' show closingOf, closingsOf;
import 'desk.dart';
import 'figures.dart';
import 'finder.dart' show Names;
import 'invoices.dart';
import 'masters.dart' show exactly;
import 'monthly_reports.dart' show incomeOf, positionOn;
import 'reports.dart';
import 'sales_reports.dart';
import 'screens/period.dart' show Period;
import 'session.dart';
import 'shelf.dart';
import 'stock_reports.dart';
import 'unsaved.dart';

/// One that is asked for again only when it has changed: [mark] is what is
/// known of it from a list, such as the balance of its party.
typedef _One = ({Reading reading, String mark});

/// Asks for what its user may want to see, before they do: on a phone with a PIN
/// it is then there at once, and without internet. First what is short, the
/// lists and reports as their pages open; then every ledger, item and recent
/// document that changed since. The server answers many in one request, in its
/// spare moments (mobile/ahead.py).
class Ahead extends ChangeNotifier {
  Ahead(this._desk) {
    _desk.addListener(_posted);
  }

  final Desk _desk;
  Session get _session => _desk.session;

  static const _often = Duration(minutes: 15), _anyway = Duration(days: 1);
  static const _name = 'marks';

  /// How much of it is there, and when all of it last was.
  int done = 0;
  int all = 0;
  DateTime? at;
  bool get busy => _running;

  bool _running = false, _gone = false, _again = false;
  Timer? _next;
  String? _of; // whose it is

  bool get _may =>
      !_gone && _session.stage is SignedIn && _session.shelf.open && !_session.cut.value && !_session.locked;

  /// The app is open, or back, or the internet is: asks soon, unless it has
  /// done so a moment ago.
  void wake() {
    final owner = switch (_session.stage) {
      SignedIn(:final owner) when _session.door != null => owner,
      _ => null,
    };
    if (owner != _of) {
      _of = owner;
      done = all = 0;
      at = null;
      _next?.cancel();
      _next = null;
      notifyListeners();
    }
    if (owner == null || _running || (_next?.isActive ?? false)) return;
    final since = at == null ? _often : DateTime.now().difference(at!);
    _after(since >= _often ? const Duration(seconds: 3) : _often - since);
  }

  /// Something was saved: the figures are others now.
  void _posted() {
    if (_of == null || _desk.back) return;
    if (_running) {
      _again = true;
    } else {
      _after(const Duration(seconds: 30));
    }
  }

  void _after(Duration time) {
    _next?.cancel();
    _next = Timer(time, _run);
  }

  Future<void> _run() async {
    if (_running || !_may) return;
    _running = true;
    _again = false;
    notifyListeners();
    var whole = false;
    try {
      whole = await _everything();
    } catch (_) {
      // Something that this app does not know: the next time, perhaps.
    } finally {
      _running = false;
    }
    if (_gone) return;
    if (whole) at = DateTime.now();
    notifyListeners();
    if (_may) _after(_again ? const Duration(seconds: 30) : _often);
  }

  /// Whether all of it is there now.
  Future<bool> _everything() async {
    final stage = _session.stage as SignedIn, shelf = _session.shelf;
    final lists = _lists(stage);
    done = 0;
    all = lists.length;
    final missed = await _ask(lists);
    if (missed == null) return false;
    var whole = missed.isEmpty;
    _desk.phone.fetchAhead({for (final some in stage.scripts.values) ...some});

    // What was known of each when it was last asked for.
    final Json marks;
    try {
      marks = jsonDecode(await shelf.vault.find(_name) ?? '{}') as Json;
    } on FormatException {
      return false;
    }
    final now = DateTime.now().millisecondsSinceEpoch, wanted = await _ones(stage);
    bool still(_One one) => switch (marks[_key(one.reading)]) {
      [final String mark, final num at] => mark == one.mark && now - at < _anyway.inMilliseconds,
      _ => false,
    };
    final late = wanted.where((one) => !still(one)).toList();
    all += wanted.length;
    done += wanted.length - late.length;
    // A few at a time: a ledger may be long, and the app is in use meanwhile.
    const some = 8;
    for (var from = 0; from < late.length; from += some) {
      final part = late.sublist(from, min(from + some, late.length));
      final missed = await _ask([for (final one in part) one.reading]);
      if (missed == null) return false;
      whole = whole && missed.isEmpty;
      for (final (n, one) in part.indexed) {
        if (!missed.contains(n)) marks[_key(one.reading)] = [one.mark, now];
      }
      await shelf.vault.keep(_name, jsonEncode(marks));
    }
    return whole;
  }

  static String _key(Reading one) => '${one.path} ${jsonEncode(one.query ?? one.send)}';

  /// Which of them, by their places, the server could not answer just now; null
  /// when it had to stop.
  Future<Set<int>?> _ask(List<Reading> some) async {
    final missed = <int>{};
    for (var from = 0; from < some.length;) {
      if (!_may) return null;
      final told = await _session.askAhead(some.sublist(from, min(from + 40, some.length)));
      if (told == null) return null;
      missed.addAll([
        for (final (n, settled) in told.indexed)
          if (!settled) from + n,
      ]);
      from += told.length;
      done += told.where((settled) => settled).length;
      if (_gone) return null;
      notifyListeners();
      await Future<void>.delayed(told.isEmpty ? const Duration(seconds: 3) : const Duration(milliseconds: 250));
    }
    return missed;
  }

  /// The pages that the server fills in, by their names (mobile/screens.py).
  static const _pages = [
    'sale', 'purchase', 'sale_return', 'purchase_return', 'receipt', 'payment', 'contra', 'opening_stock', 'draft', //
    'confirm', 'draft_return', 'ledger', 'ledger2', 'stock', 'stock_serial', 'history', 'detail', 'serial',
    'serial_flag', 'serial_purchase', 'serial_sale', 'stock_transfers', 'invoice_pdf', 'list_linked_expenses',
  ];

  /// Every list, and every report that is of nobody in particular, with the days
  /// its page opens with and those it offers.
  static List<Reading> _lists(SignedIn stage) {
    final today = stage.today, asks = Asks(today);
    bool has(String page) => stage.pages.containsKey(page);
    final spans = [
      for (final one in const [Period.month, Period.last, Period.year]) one.of(today),
    ];
    final places = has('stock_locations');
    return [
      for (final ask in asks.all)
        if (ask.part.shownTo(stage)) reading(ask.address),
      for (final names in Names.values)
        if (has(names.one)) reading(names.path),
      for (final page in _pages)
        if (has(page)) reading('/mobile/api/screen/$page/'),
      if (places) reading('/mobile/api/screen/transfer/'),
      for (final report in Report.values)
        if (!report.party && has(report.name))
          if (report.dated) wholeCash else askedOf((report: report, party: '', days: null), today),
      for (final report in StockReport.values)
        if (report.of == Of.all && has(report.key)) ...[
          askedOfStock((report: report, what: '', days: null), today),
          if (places && report.carries) sitesOf((report: report, what: '', days: null)),
        ],
      for (final report in SalesReport.values)
        if (has(report.key))
          for (final days in spans) askedOfSales(report, days, Pace.month),
      if (has('position')) positionOn(today),
      if (has('income'))
        for (final days in spans) incomeOf(days),
      for (final (page, doc) in const [('list_sale', Doc.sale), ('list_purchase', Doc.purchase)])
        if (has(page))
          for (final days in spans) InvoiceList.asked(doc, days),
      if (has('list_allocations')) reading('/invoice-allocations/', query: const {'status': 'outstanding'}),
      if (has('pending')) reading('/draft/pending/', send: const {}),
      if (has('month_close')) reading('/month-close/api/overview/'),
      if (has('daily_closing')) ...[
        closingsOf(today),
        for (var back = 0; back < 7; back++) closingOf(addDays(today, -back)),
      ],
      if (has('opening_cash')) reading(Doc.openingCash.open),
      if (has('owner_equity')) ...[
        reading(Doc.ownerEquity.history, query: const {'limit': '100000'}),
        reading('/owner-equity/api/equity-accounts/'),
      ],
      if (has('opening_stock')) reading('/opening-stock/api/obe-status/'),
      for (final doc in Doc.values)
        if (_listed(doc, stage))
          for (final skip in [
            0,
            if (!doc.whole) ...const [20, 40],
          ])
            reading(doc.history, query: {if (skip > 0) 'skip': '$skip'}, send: doc.rows == null ? null : const {}),
    ];
  }

  static bool _listed(Doc doc, SignedIn stage) =>
      !doc.master && !doc.single && doc != Doc.ownerEquity && stage.pages.containsKey(doc.page);

  /// The recent documents, then every party's ledger and every item, by the
  /// lists that have just come.
  Future<List<_One>> _ones(SignedIn stage) async {
    bool has(String page) => stage.pages.containsKey(page);
    final today = stage.today, asks = Asks(today);
    Future<Object?> kept(Reading one, [String? named]) async {
      final json = (await _session.shelf.find(one))?.json;
      return named == null || json is! Json ? json : json[named];
    }

    Future<List<Json>> rows(Reading one, [String? named]) async => rowsOf(await kept(one, named));

    final found = <_One>[];
    for (final doc in Doc.values) {
      if (!_listed(doc, stage)) continue;
      final list = await rows(reading(doc.history, send: doc.rows == null ? null : const {}), doc.rows);
      for (final row in list.take(20)) {
        final number = units(row[doc.number]), mark = jsonEncode(row);
        found.add((reading: reading(doc.openAt(number), query: doc.asked('current', number)), mark: mark));
        if (doc.files && stage.on('attachments')) {
          found.add((reading: reading('/attachments/${doc.key}/$number/'), mark: mark));
        }
      }
    }
    for (final (page, doc) in const [('list_sale', Doc.sale), ('list_purchase', Doc.purchase)]) {
      if (!has(page)) continue;
      final list = await rows(InvoiceList.asked(doc, Period.month.of(today)), 'rows');
      for (final row in list.take(20)) {
        found.add((reading: InvoiceList.askedOne(doc, units(row['id'])), mark: jsonEncode(row)));
      }
    }

    final owed = <String, String>{
      if (Part.balances.shownTo(stage))
        for (final row in await rows(reading(asks.balances.address))) '${row['party_name']}': '${row['balance']}',
      if (has('trial'))
        for (final row in await rows(askedOf((report: Report.trial, party: '', days: null), today), 'rows'))
          '${row['party_name']}': '${row['balance']}',
    };
    final ledger = has('ledger2') ? 'ledger2' : 'ledger';
    if (has(ledger)) {
      final all = await kept(reading('/mobile/api/screen/$ledger/'), 'parties');
      final names = all is List ? all.cast<String>() : const <String>[];
      // Those who owe or are owed first.
      bool open(String name) => amount(owed[name]) != 0;
      for (final name in [...names.where(open), ...names.where((name) => !open(name))]) {
        found.add((reading: wholeLedger(name, details: has('ledger2')), mark: owed[name] ?? ''));
      }
    }
    final stock = <String, String>{
      if (Part.stock.shownTo(stage))
        for (final row in await rows(reading(asks.items.address))) '${row['item_name']}': '${row['units_in_stock']}',
      if (has('stock'))
        for (final row in await rows(askedOfStock((report: StockReport.stock, what: '', days: null), today)))
          '${row['item_name']}': jsonEncode(row),
    };
    for (final (doc, names) in const [(Doc.party, Names.parties), (Doc.item, Names.items)]) {
      if (!has(names.one)) continue;
      for (final row in await rows(reading(names.path), names.name)) {
        final name = '${row[names.called]}';
        found.add((reading: reading(doc.open, query: {'search_name': exactly(name)}), mark: jsonEncode(row)));
        if (doc != Doc.item) continue;
        for (final report in const [StockReport.history, StockReport.detail]) {
          if (!has(report.key)) continue;
          found.add((
            reading: askedOfStock((report: report, what: name, days: null), today),
            mark: '${stock[name] ?? ''} ${report == StockReport.history ? today : ''}',
          ));
        }
      }
    }
    return found;
  }

  @override
  void dispose() {
    _gone = true;
    _next?.cancel();
    _desk.removeListener(_posted);
    super.dispose();
  }
}
