import 'dart:async';

import 'package:flutter/foundation.dart';

import 'amounts.dart';
import 'api.dart';
import 'figures.dart' show rowsOf;
import 'matcher.dart';
import 'session.dart';

/// The two lists the phone holds while the app is open, and searches as each
/// letter is typed. They are the website's own (parties/views.py and
/// items/views.py), and are never stored.
enum Names {
  parties('/parties/parties-list/', 'party', 'party_id', 'party_name', []),
  items('/items/items-list/', 'item', 'item_id', 'item_name', ['item_code', 'brand', 'category']);

  const Names(this.path, this.one, this.id, this.called, this.also);

  final String path;

  /// The page of these on the website, and their kind in its search.
  final String one;

  /// Where a row has its number and its name, and what else it is found by.
  final String id;
  final String called;
  final List<String> also;
}

class _List {
  List<Entry<Json>> entries = const [];
  DateTime? at;
  Future<void>? asking;
  bool failed = false;
}

/// Serials, or documents of one kind, as the website's search found them.
class Finds {
  Finds(Json group)
    : kind = '${group['key']}',
      title = '${group['title'] ?? ''}',
      rows = rowsOf(group['results']),
      next = group['next'] == null ? null : units(group['next']);

  final String kind;
  final String title;
  final List<Json> rows;

  /// Where the rest begin, or null when these are all.
  int? next;
  bool asking = false;
}

/// Search. Parties and items come from lists already here; serials and
/// documents from the website's Spotlight, where the company has it. A newer
/// question gives up the one before it.
class Finder extends ChangeNotifier {
  Finder(this._session, this._stage);

  final Session _session;
  SignedIn _stage;
  bool _gone = false;

  static const _fresh = Duration(minutes: 1);
  static const _path = '/spotlight/search/';

  String _query = '';
  String get query => _query;
  List<String> get words => wordsOf(_query);

  final Map<Names, _List> _lists = {for (final names in Names.values) names: _List()};
  final Map<String, Json> _facts = {};

  List<Finds> _found = const [];
  List<Finds> get found => _found;

  /// Why the website's search gave nothing, or null.
  String? _refused;
  bool _asking = false;
  Completer<void>? _until;

  bool offers(Names names) => _stage.pages.containsKey(names.one);

  /// Serials and documents too.
  bool get deep => _stage.on('spotlight');

  /// The user's rights may have changed: what they may no longer see goes.
  void updated(SignedIn stage) {
    _stage = stage;
    if (_query.isNotEmpty) search(_query);
    notifyListeners();
  }

  /// Fetches the lists, or fetches them again when they are a minute old.
  void prepare() {
    for (final names in Names.values) {
      final list = _lists[names]!;
      final old = list.at == null || DateTime.now().difference(list.at!) > _fresh;
      if (offers(names) && old) list.asking ??= _fetch(names, list).whenComplete(() => list.asking = null);
    }
  }

  /// Something was saved: a name may be new.
  void stale() {
    for (final list in _lists.values) {
      list.at = null;
    }
  }

  Future<void> _fetch(Names names, _List list) async {
    void take(Answer? answer) {
      if (_gone) return;
      list.failed = answer?.body[names.name] is! List || !answer!.done;
      if (!list.failed) {
        list
          ..entries = [
            for (final row in rowsOf(answer!.body[names.name]))
              Entry(row, '${row[names.called] ?? ''}', also: [for (final key in names.also) '${row[key] ?? ''}']),
          ]
          ..at = answer.at ?? DateTime.now();
      }
      notifyListeners();
    }

    Answer? answer;
    try {
      answer = await _session.ask(names.path, early: take);
    } on NoAnswer {
      // Told on the page, with every other failure.
    }
    take(answer);
  }

  /// The website asks for two letters, or the number of a document.
  static final _enough = RegExp(r'^([1-9]|.{2,})$');

  void search(String query) {
    prepare();
    _query = tidy(query);
    _until?.complete();
    _until = null;
    _refused = null;
    _asking = false;
    if (deep && _enough.hasMatch(_query)) {
      _ask(_query);
    } else {
      _found = const [];
    }
    notifyListeners();
  }

  void again() => search(_query);

  Future<void> _ask(String query) async {
    final until = _until = Completer<void>();
    _asking = true;
    final (groups, refused) = await _groups({'q': query}, until);
    if (_gone || _until != until) return;
    _until = null;
    _asking = false;
    _refused = refused;
    _found = groups;
    notifyListeners();
  }

  /// The parties and items among them only lend their balances and pieces: the
  /// lists here are whole, and the website's stops at a few.
  Future<(List<Finds>, String?)> _groups(Map<String, String> asked, Completer<void> until) async {
    Answer? answer;
    try {
      answer = await _session.ask(_path, query: asked, until: until.future);
    } on NoAnswer {
      // Told by the caller.
    }
    if (answer?.code != 200 || answer!.body['groups'] is! List) return (const <Finds>[], answer?.message ?? '');
    final groups = <Finds>[];
    for (final group in rowsOf(answer.body['groups'])) {
      switch (group['key']) {
        case 'pages' || 'actions' || 'recent':
          break;
        case 'party' || 'item':
          for (final row in rowsOf(group['results'])) {
            _facts['${group['key']}:${row['id']}'] = row;
          }
        default:
          groups.add(Finds(group));
      }
    }
    return (groups, null);
  }

  /// The next few of one kind, under those already there.
  Future<void> more(Finds finds) async {
    if (finds.asking || finds.next == null) return;
    finds.asking = true;
    notifyListeners();
    final (groups, refused) = await _groups({
      'q': _query,
      'kind': finds.kind,
      'offset': '${finds.next}',
    }, Completer<void>());
    if (_gone || !_found.contains(finds)) return;
    finds.asking = false;
    if (refused == null) {
      final next = groups.where((one) => one.kind == finds.kind).firstOrNull;
      finds
        ..rows.addAll(next?.rows ?? const [])
        ..next = next?.next;
    }
    notifyListeners();
  }

  // ── What was found ─────────────────────────────────────────────

  List<Json> of(Names names) =>
      offers(names) ? [for (final entry in find<Json>(_lists[names]!.entries, _query)) entry.record] : const [];

  /// What the website said beside this party or item, or null.
  Json? fact(Names names, Json row) => _facts['${names.one}:${row[names.id]}'];

  bool get waiting =>
      _asking ||
      Names.values.any((names) => offers(names) && _lists[names]!.at == null && _lists[names]!.asking != null);

  /// Part of it could not be searched: null when all was, and '' when there
  /// was no answer.
  String? get problem => _refused ?? (Names.values.any((names) => offers(names) && _lists[names]!.failed) ? '' : null);

  @override
  void dispose() {
    _gone = true;
    _until?.complete();
    super.dispose();
  }
}
