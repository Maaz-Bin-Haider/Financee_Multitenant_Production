import 'dart:convert';

import 'amounts.dart';
import 'api.dart';
import 'figures.dart' show rowsOf;
import 'reports.dart' show beginning;
import 'vault.dart';

/// A question that only reads: its address, and what is asked beside it.
typedef Reading = ({String path, Map<String, String>? query, Json? send});

Reading reading(String path, {Map<String, String>? query, Json? send}) => (path: path, query: query, send: send);

/// The last day of a whole ledger: also what is entered for a later day is in it.
const ending = '2099-12-31';

const _party = '/accountsReports/detailed-ledger2/', _short = '/accountsReports/detailed-ledger/';
const _cash = '/accountsReports/cash-ledger/';

/// A ledger from its first line to its last. Every other one is cut out of it
/// ([_cut]), so a phone that has this one has them all.
Reading wholeLedger(String party, {required bool details}) =>
    reading(details ? _party : _short, send: {'party_name': party, 'from_date': beginning, 'to_date': ending});
final wholeCash = reading(_cash, send: const {'from_date': beginning, 'to_date': ending});

/// The answers a phone with a PIN keeps, each with its time. They are shown
/// while the server is asked again, and in place of its answer when none comes.
/// Without an open vault there are none.
class Shelf {
  Shelf(this.vault);

  final Vault vault;

  /// The server's day, by which the questions are named. Null while nothing may
  /// be kept or found.
  String? _today;

  /// Until when that holds without a word from the server.
  DateTime? _until;
  bool get open => _today != null && DateTime.now().isBefore(_until!);

  static const _start = 'start', _seen = 'seen';

  /// What in the start answer changes from one time to the next, and says
  /// nothing about what may be seen.
  static const _passing = {
    'today', 'scope', 'offline_until', 'subscription', 'build', 'scripts', 'pin', 'status', //
  };

  static String _rights(Json start) => jsonEncode({
    for (final key in start.keys.toList()..sort())
      if (!_passing.contains(key)) key: start[key],
  });

  /// The server has said who is signed in and what they may do. When that is
  /// another thing than before, what was kept may hold what they may no longer
  /// see: all of it goes.
  Future<void> begin(Json start) async {
    final before = await vault.find(_start);
    if (start['offline_until'] == null) {
      close();
      if (before != null) await vault.clear();
      return;
    }
    if (before != null && _rights((jsonDecode(before) as Json)['body'] as Json) != _rights(start)) await clear();
    _until = DateTime.parse('${start['offline_until']}');
    _today = start['today'] as String;
    await vault.keep(_start, jsonEncode({'body': start}));
    await vault.keep(_seen, '${DateTime.now().millisecondsSinceEpoch}');
  }

  /// The start answer that was kept, while it still holds without the server.
  /// A clock that was turned back by more than a day opens nothing; whoever sets
  /// it again and again to the last day it held can go on (MOBILE_APP_PLAN.md,
  /// 13). Opens the shelf.
  Future<Json?> resume() async {
    final kept = await vault.find(_start), seen = int.tryParse(await vault.find(_seen) ?? '');
    if (kept == null || seen == null) return null;
    final body = (jsonDecode(kept) as Json)['body'] as Json, now = DateTime.now();
    final until = DateTime.tryParse('${body['offline_until']}');
    if (until == null || now.isAfter(until)) return null;
    if (now.isBefore(DateTime.fromMillisecondsSinceEpoch(seen).subtract(const Duration(days: 1)))) return null;
    if (now.millisecondsSinceEpoch > seen) await vault.keep(_seen, '${now.millisecondsSinceEpoch}');
    _until = until;
    _today = body['today'] as String;
    return body;
  }

  void close() => _today = null;

  Future<void> clear() async {
    close();
    await vault.clear();
  }

  /// The name of a question that may be kept, or null: a search is not, and a
  /// POST only where it is a report's.
  static bool keeps(String path, Object? send) => send == null
      ? !path.startsWith('/spotlight/') && !path.startsWith('/mobile/api/start/')
      : send is Json &&
            (path.startsWith('/accountsReports/') ||
                const {'/draft/summary/', '/draft/return/summary/', '/draft/pending/'}.contains(path));

  /// A report up to today is asked for each day anew, and stays the same
  /// question. Not so one of today alone, and nothing of the dashboard:
  /// yesterday's sales are not today's.
  String _name(Reading one) {
    String day(Json asked, String key) {
      final last = '${asked[key]}', first = asked['from_date'] ?? asked['from'];
      return last == _today && first != last && !one.path.startsWith('/home/') ? 'today' : last;
    }

    Json told(Json asked) => {
      for (final key in asked.keys.toList()..sort())
        key: const {'to', 'to_date', 'as_of_date'}.contains(key) ? day(asked, key) : asked[key],
    };
    return jsonEncode([one.path, told(one.query ?? const {}), told(one.send ?? const {})]);
  }

  Future<void> keep(Reading one, Answer answer) async {
    if (!open) return;
    await vault.keep(
      _name(one),
      jsonEncode({
        'at': (answer.at ?? DateTime.now()).millisecondsSinceEpoch,
        'json': answer.json,
        'version': ?answer.version,
      }),
    );
  }

  Future<void> drop(Reading one) async {
    if (open) await vault.drop(_name(one));
  }

  /// What was last answered to it, or null. A ledger of any days is also in the
  /// whole one: the newer of the two is it.
  Future<Answer?> find(Reading one) async {
    if (!open) return null;
    final kept = await _find(one), cut = await _ledger(one);
    if (kept == null || cut == null) return kept ?? cut;
    return cut.at!.isAfter(kept.at!) ? cut : kept;
  }

  Future<Answer?> _find(Reading one) async {
    final text = await vault.find(_name(one));
    if (text == null) return null;
    final kept = jsonDecode(text) as Json;
    return Answer(
      200,
      kept['json'],
      version: kept['version'] as String?,
      at: DateTime.fromMillisecondsSinceEpoch((kept['at'] as num).toInt()),
    );
  }

  Future<Answer?> _ledger(Reading one) async {
    final Reading(:path, send: asked) = one;
    if (asked == null || !const {_party, _short, _cash}.contains(path)) return null;
    final from = '${asked['from_date']}', to = '${asked['to_date']}', party = asked['party_name'] as String?;
    if (to == ending) return null; // the whole one itself
    final whole =
        await _find(party == null ? wholeCash : wholeLedger(party, details: path == _party)) ??
        (path == _short ? await _find(wholeLedger(party!, details: true)) : null);
    if (whole?.json is! List) return null;
    return Answer(200, _cut(rowsOf(whole!.json), from, to, party, short: path == _short), at: whole.at);
  }

  /// The lines of these days, behind the balance that stood before them, as the
  /// server itself begins a ledger (detailed_ledger and get_cash_ledger_with_party
  /// in tenancy/sql; tests/suite/test_mobile_offline_http.py holds the two against
  /// each other).
  static List<Json> _cut(List<Json> rows, String from, String to, String? party, {required bool short}) {
    String day(Json row) => '${row['entry_date']}';
    final before = rows.where((row) => day(row).compareTo(from) < 0).lastOrNull;
    final balance = party == null ? 'balance' : 'running_balance';
    final stood = before == null ? 0 : amount(before[balance]);
    return [
      if (stood != 0)
        {
          for (final key in before!.keys) key: null,
          'entry_date': from,
          'description': 'Opening Balance',
          'party_name': party,
          'debit': bare(stood > 0 ? stood : 0),
          'credit': bare(stood < 0 ? -stood : 0),
          balance: bare(stood),
        },
      for (final row in rows)
        if (day(row).compareTo(from) >= 0 && day(row).compareTo(to) <= 0) row,
    ].map((row) {
      return short
          ? {
              for (final MapEntry(:key, :value) in row.entries)
                if (key != 'invoice_details' && key != 'allocation') key: value,
            }
          : row;
    }).toList();
  }
}
