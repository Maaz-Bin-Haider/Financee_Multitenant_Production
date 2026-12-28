import 'package:flutter/foundation.dart';

import 'api.dart';
import 'attached.dart';
import 'figures.dart' show rowsOf;
import 'language.dart';
import 'shelf.dart';
import 'vault.dart';

/// Where the user is between opening the app and being let in. The server says
/// which (mobile/access.py), and the app only shows it.
sealed class Stage {
  const Stage();
}

class Opening extends Stage {
  const Opening();
}

/// No answer, or none that can be read: nothing is known.
class Stopped extends Stage {
  const Stopped(this.message);

  final String message;
}

/// Why someone who is known cannot use the app now.
enum Closed {
  off(Phrase('The phone app is not switched on for you.')),
  notAllowed(Phrase('The phone app is not switched on for you.')),
  noCompany(Phrase('Your account is not linked to a company yet.')),
  inactive(Phrase('Your company is not active. Please contact your service provider.')),
  blocked(Phrase('Account Suspended'));

  const Closed(this.words);

  final Phrase words;
}

class Shut extends Stage {
  const Shut(this.why, {this.message = '', this.company = ''});

  final Closed why;

  /// The website's own explanation, where it has one.
  final String message;
  final String company;
}

class SignedOut extends Stage {
  const SignedOut({this.message = ''});

  /// Why the last session ended.
  final String message;
}

/// The yellow bar of the website: the subscription ends soon, or has ended and
/// is in its days of grace.
class Renewal {
  Renewal._(Json one)
    : overdue = one['state'] == 'grace',
      until = one['paid_until'] as String,
      blockedOn = one['blocked_on'] as String?,
      days = (one['days_left'] as num).toInt();

  final bool overdue;
  final String until;
  final String? blockedOn;
  final int days;
}

/// How the company keeps its stock.
enum Stock { serial, quantity, mixed }

class SignedIn extends Stage {
  SignedIn(Json body)
    : name = body['name'] as String,
      company = body['company'] as String,
      currency = (body['currency'] as Json)['code'] as String,
      decimals = ((body['currency'] as Json)['decimals'] as num).toInt(),
      today = body['today'] as String,
      renewal = body['subscription'] == null ? null : Renewal._(body['subscription'] as Json),
      stock = Stock.values.byName(body['stock'] as String),
      _switches = (body['features'] as Json).cast<String, bool>(),
      pages = (body['pages'] as Json).cast<String, String>(),
      _rights = {...(body['rights'] as List).cast<String>()},
      readOnly = body['read_only'] == true,
      scope = body['scope'] as String,
      owner = body['owner'] as String,
      scripts = {
        for (final MapEntry(:key, :value) in (body['scripts'] as Json).entries) key: (value as List).cast<String>(),
      };

  final String name;
  final String company;

  /// The code of the currency the company keeps its books in, and how many
  /// digits it has after the point.
  final String currency;
  final int decimals;

  /// The server's day, YYYY-MM-DD, as its checks count it.
  final String today;
  final Renewal? renewal;
  final Stock stock;

  /// The pages this person may open, each with its address on the website
  /// (mobile/pages.py). The app draws those it knows (lib/screens/places.dart).
  final Map<String, String> pages;
  final Map<String, bool> _switches;
  final Set<String> _rights;

  /// In the group that may look at everything it may see, and change nothing.
  final bool readOnly;

  /// This person, this company and this sign-in; and the first two alone, under
  /// which the phone keeps an unfinished entry.
  final String scope;
  final String owner;

  /// The addresses of the website's scripts that make its documents.
  final Map<String, List<String>> scripts;

  /// Whether the company has a part of the system: "sales", or
  /// "accounts_reports.cash_ledger". What the server does not name is off.
  bool on(String part) => _switches[part] ?? false;

  /// Whether this person holds a right, by its name on the website.
  bool may(String right) => _rights.contains(right);
}

/// How the giving of a PIN went: done, or the password is wanted first, or what
/// to say.
typedef PinSet = ({bool done, bool password, String said});

/// Signing in and out, by the website's own routes, and on a phone with a PIN by
/// that (mobile/pin.py).
class Session extends ChangeNotifier {
  Session(
    this._api, {
    required this._speak,
    required this._letters,
    required this._restart,
    this.vault = const NoVault(),
    this._last,
  });

  final Api _api;

  /// What this phone keeps, locked by its PIN, and the answers in it.
  final Vault vault;
  late final shelf = Shelf(vault);

  /// Brings in the words of a language before a page is drawn in it.
  final Future<void> Function(Language) _speak;

  /// The letters of every language: a customer's name may be written in any of
  /// them, whichever the app speaks.
  final Future<void> Function() _letters;

  /// Opens the app anew. The website's scripts, which make the documents, keep
  /// the language they were loaded in.
  final void Function() _restart;

  /// The language the app spoke here the last time. The PIN is asked for in it,
  /// before the server was asked anything.
  final Language? _last;
  Language? _spoken;

  static const _start = '/mobile/api/start/', _pin = '/mobile/api/pin/', _out = '/authentication/logout/';
  static String get _went => tr('Something went wrong. Please try again.');

  Stage _stage = const Opening();
  Stage get stage => _stage;

  /// The finished app the server has. Another one than this phone runs is
  /// newer (lib/app.dart).
  String build = '';

  /// Whose PIN this phone has.
  Door? get door => _door;
  Door? _door;

  /// The browser has cleared away what this phone kept, and the server still
  /// knows its PIN.
  bool _cleared = false;

  /// The PIN is asked for, and nothing else is seen until then.
  bool get locked => _locked;
  bool _locked = false;

  /// Whether the vault is open: from the PIN until the next lock.
  bool _opened = false;

  /// How often the app was left. A PIN that was still being looked at then opens
  /// nothing: somebody else may hold the phone by now.
  int _times = 0;

  /// The last question had no answer from the server: what is shown is what this
  /// phone kept, and nothing can be saved.
  final cut = ValueNotifier(false);

  /// Why the password is asked for in place of the PIN.
  String _farewell = '';

  /// The website gives a new token to whoever signs in.
  String? _token;

  void _go(Stage stage) {
    _stage = stage;
    _api.scope = stage is SignedIn ? stage.scope : '';
    _token = _api.token;
    notifyListeners();
  }

  /// Asks the server who is signed in, and whether it answered. Coming back to
  /// the app is no reason to take the page away: without an answer, everything
  /// stays as it is. But when somebody has signed in since, in another window,
  /// the page goes before anything is asked: it may not be theirs.
  Future<bool> refresh({bool quietly = false}) async {
    if (_checking case final asking? when quietly) {
      await asking; // it is being asked already
      return !cut.value;
    }
    if (_stage is SignedIn && _api.token != _token) quietly = false;
    if (!quietly) _go(const Opening());
    try {
      if (vault.leaving) await _endThere();
      final answer = await _api.get(_start);
      if (quietly && _stage is! SignedIn) return true; // signed in or out meanwhile
      if (quietly && answer.status.isEmpty) return false; // a proxy's error page
      if (!quietly && _door == null && answer.status == 'ok' && answer.body['pin'] == true) {
        _door = (owner: '${answer.body['owner']}', name: '${answer.body['name']}');
        _cleared = _locked = true;
      }
      await _arrived(answer);
      return true;
    } on NoAnswer {
      cut.value = true;
      if (!quietly) _go(Stopped(NoAnswer.message));
      return false;
    }
  }

  /// The server has said who is signed in.
  Future<void> _arrived(Answer answer) async {
    cut.value = false;
    if (_door case final door? when !_cleared) {
      switch (answer.status) {
        case 'ok' when answer.body['owner'] == door.owner:
          if (_opened) await _shelve(() => shelf.begin(answer.body));
        case 'ok':
          await _forget(); // somebody else signed in on this phone
        case 'signed_out':
          return _lock(); // the PIN signs them in again
        case '':
          break;
        default:
          await _shelve(shelf.clear); // no longer allowed: nothing of the company stays here
      }
    }
    final said = _farewell;
    final next = await _stageOf(answer, message: said);
    if (next is! Stopped) _farewell = '';
    _go(next);
  }

  /// Where the browser does not take away what should go, none of it is shown.
  Future<void> _shelve(Future<void> Function() change) async {
    try {
      await change();
    } catch (_) {
      shelf.close();
    }
  }

  // ── The PIN ────────────────────────────────────────────────────

  /// Whether this phone may be able to open by face or finger, and whether it does.
  bool get faces => _faces;
  bool _faces = false;
  bool get face => _face && _door != null && !_cleared;
  bool _face = false;

  Future<void> _lookForFace() async {
    try {
      _faces = await vault.faces;
      _face = await vault.faced;
    } catch (_) {
      _face = false;
    }
  }

  /// The phone asks for the face or the finger, which stands for the PIN: from
  /// there on it is the same way in. Null once the app is open, or what to say.
  Future<String?> unlockByFace() async {
    String? pin;
    try {
      pin = await vault.face();
    } catch (_) {}
    if (!_locked) return null; // the PIN was typed meanwhile
    if (pin != null) return unlock(pin);
    await _lookForFace();
    notifyListeners();
    return tr('That did not work. Enter your PIN.');
  }

  /// Whether it is their PIN, asked before a face or finger may stand for it.
  /// Null, or what to say. The tries are those of the lock.
  Future<String?> checkPin(String pin) async {
    try {
      switch (await vault.open(pin)) {
        case null:
          return null;
        case 0:
          await leave(tr('Too many wrong tries. Sign in with your password.'));
          return null;
        case final left:
          return _wrong(left);
      }
    } catch (_) {
      return _went;
    }
  }

  Future<Faced> setFace(String pin) async {
    var said = Faced.no;
    try {
      said = await vault.setFace(pin);
    } catch (_) {}
    await _lookForFace();
    if (said == Faced.cannot) _faces = false; // not offered again until the app is opened anew
    notifyListeners();
    return said;
  }

  /// Null, or what to say.
  Future<String?> dropFace() async {
    try {
      await vault.dropFace();
    } catch (_) {
      return _went;
    }
    _face = false;
    notifyListeners();
    return null;
  }

  /// Opening the app: with a PIN on this phone it is asked for first, and
  /// otherwise the server is.
  Future<void> begin() async {
    try {
      _door = vault.leaving ? null : await vault.door;
    } catch (_) {} // a browser that keeps nothing
    await _lookForFace();
    if (_door == null) {
      await refresh();
      return;
    }
    if (_last case final last?) {
      try {
        await _speak(last);
        _spoken = last;
      } catch (_) {} // in English then, and asked for again with the server's answer
    }
    _locked = true;
    notifyListeners();
  }

  /// The app was left: from now on the PIN is asked for.
  void lock() {
    _times++;
    _lock();
  }

  void _lock() {
    if (_door == null || _locked) return;
    _locked = true;
    _shut();
    notifyListeners();
  }

  void _shut() {
    _opened = false;
    vault.lock();
    shelf.close();
  }

  /// The PIN was right, unless the app was left since it was typed.
  void _unlocked(int times) {
    if (_door != null && times != _times) return _shut();
    _locked = false;
    notifyListeners();
  }

  /// Tries the PIN. What this phone kept is there at once, and the server is
  /// asked meanwhile. Null once the app is open, or the password is asked for;
  /// otherwise what to say.
  Future<String?> unlock(String pin) async {
    final times = _times, cleared = _cleared;
    int? tries;
    try {
      if (!cleared) tries = await vault.open(pin);
    } catch (_) {
      _cleared = true; // the phone is full, say: this time the server alone looks at the PIN, and counts
    }
    if (_cleared) {
      final said = await _settle(pin);
      said == null ? _unlocked(times) : _cleared = cleared;
      return said;
    }
    switch (tries) {
      case null:
        _opened = true;
      case 0:
        await leave(tr('Too many wrong tries. Sign in with your password.'));
        return null;
      case final left:
        return _wrong(left);
    }
    final kept = await shelf.resume();
    if (kept == null) {
      // Nothing is shown before the server was asked.
      final said = await _settle(pin);
      said == null ? _unlocked(times) : _shut();
      return said;
    }
    if (_stage is! SignedIn) _go(await _stageOf(Answer(200, kept)));
    _checking ??= _settle(pin).whenComplete(() => _checking = null);
    _unlocked(times);
    return null;
  }

  static String _wrong(int left) => tr('Wrong PIN. Tries left: %(n)s', {'n': left});

  /// Asks the server who is signed in. When their session has ended, the PIN
  /// signs them in again. Null, or what to say.
  Future<String?> _settle(String pin) async {
    try {
      var answer = await _api.get(_start);
      if (_cleared || answer.status == 'signed_out') {
        final told = await _api.postJson('${_pin}open/', {'pin': pin});
        switch (told.status) {
          case 'success':
            _token = _api.token; // theirs, also when the next answer does not come
            answer = await _api.get(_start);
          case 'wrong' when _cleared:
            return _wrong(told.number('left'));
          case 'wrong' || 'forgotten':
            await leave(tr('Your PIN is no longer valid. Sign in with your password.'));
            return null;
          default:
            return told.message.isEmpty ? _went : told.message;
        }
      }
      if (answer.status.isEmpty || answer.status == 'signed_out') return _went;
      if (_cleared) {
        _cleared = false;
        if (answer.body case {'owner': final String owner, 'name': final String name}) {
          final whose = (owner: owner, name: name);
          _opened = await vault.set(pin, whose);
          _door = _opened ? whose : null;
        }
      }
      // It says nothing about the lock: the app may have been left meanwhile,
      // and then only the PIN opens it again.
      await _arrived(answer);
      return null;
    } on NoAnswer {
      cut.value = true;
      return NoAnswer.message;
    }
  }

  /// The password is asked for: the PIN and all that this phone kept are
  /// removed, and the sign-in is ended, now or as soon as there is internet.
  Future<void> leave([String why = '']) async {
    _farewell = why;
    vault.leaving = true;
    await _forget();
    _checking = null;
    await refresh();
  }

  Future<void> _forget() async {
    _door = null;
    _cleared = _locked = _face = false;
    _shut();
    try {
      await vault.forget();
    } catch (_) {} // it kept nothing
  }

  Future<void> _endThere() async {
    for (final answer in [await _api.postJson('${_pin}forget/', const {}), await _api.get(_out)]) {
      if (answer.code >= 500) throw const NoAnswer(); // it is being renewed, and has not done it
    }
    vault.leaving = false;
  }

  /// Whether to offer them a PIN: once after each time they gave their password.
  bool get offersPin => _stage is SignedIn && _door == null && !vault.declined;

  void declinePin() {
    vault.declined = true;
    notifyListeners();
  }

  /// Gives this phone a PIN, or another one. Unless the password was given a
  /// moment ago, the server wants to see it, or the [old] PIN.
  Future<PinSet> setPin(String pin, {String? password, String? old}) async {
    final stage = _stage;
    if (stage is! SignedIn) return (done: false, password: false, said: _went);
    try {
      final answer = await _api.postJson(_pin, {'pin': pin, 'password': ?password, 'old': ?old});
      if (answer.status == 'password') {
        return (done: false, password: true, said: password == null ? '' : tr('This password is not right.'));
      }
      if (!answer.done) return (done: false, password: false, said: answer.message.isEmpty ? _went : answer.message);
      final whose = (owner: stage.owner, name: stage.name);
      if (!await vault.set(pin, whose)) {
        await _api.postJson('${_pin}forget/', const {});
        return (done: false, password: false, said: tr('This browser keeps nothing, so it can have no PIN.'));
      }
      _door = whose;
      _opened = true;
      await _lookForFace();
      vault.declined = true; // it is there
      await refresh(quietly: true);
      return (done: true, password: false, said: '');
    } on NoAnswer {
      return (done: false, password: false, said: NoAnswer.message);
    }
  }

  /// This phone opens with the password again. Null, or what to say.
  Future<String?> removePin() async {
    try {
      if (!(await _api.postJson('${_pin}forget/', const {})).done) return _went;
    } on NoAnswer {
      return NoAnswer.message;
    }
    await _forget();
    notifyListeners();
    return null;
  }

  /// Whether the server can be reached, asked again when it could not be.
  Future<bool> reached() async => !cut.value || (!_locked && await refresh(quietly: true));

  Future<void>? _checking;

  /// A page's own question; with [send], sent as JSON, or with [form], as a form
  /// of the website; with a [key] too it is a save (lib/unsaved.dart), with its
  /// [files]. A [raw] answer is a file. When
  /// the answer is that the session has ended, that someone else has signed in,
  /// or that the app is no longer switched on, the server is asked for the whole
  /// state, whichever page asked.
  ///
  /// On a phone with a PIN, [early] is given what was answered the last time,
  /// while the server is asked, and without its answer that is the answer: it
  /// says when it is from.
  Future<Answer> ask(
    String path, {
    Map<String, String>? query,
    Object? send,
    String? key,
    String? version,
    Json? form,
    List<(FileKind, AttachedFile)> files = const [],
    bool raw = false,
    Future<void>? until,
    void Function(Answer kept)? early,
  }) async {
    final reads = shelf.open && !raw && form == null && key == null && Shelf.keeps(path, send);
    final one = reads ? reading(path, query: query, send: send as Json?) : null;
    final found = one == null ? null : _found(one);
    var waiting = true, given = false;
    until?.whenComplete(() => given = true);
    if (early != null) {
      found?.then((kept) {
        if (kept != null && waiting && !given) early(kept);
      });
    }
    Answer answer;
    try {
      answer = await (form != null
          ? _api.post(path, fields: form, key: key, version: version, files: files)
          : send != null
          ? _api.postJson(path, send, key: key, version: version, files: files)
          : _api.get(path, query: query, until: until, raw: raw));
    } on NoAnswer catch (none) {
      waiting = false;
      if (given) rethrow; // nobody waits for it any more
      // After one that took too long, a short question says whether there is
      // internet. If there is, the long one is not sent again by itself.
      none.late ? _check().ignore() : cut.value = true;
      if (await found case final kept?) return kept;
      rethrow;
    }
    waiting = false;
    cut.value = false;
    if (_passing(answer)) {
      if (await found case final kept?) return kept;
    }
    if (_stage is SignedIn && _unsure(answer)) {
      // Several figures ask at once, and one question settles it for all.
      final before = _api.scope;
      await _check();
      // The PIN has signed them in again meanwhile.
      if (one != null && _stage is SignedIn && _api.scope != before && !given) {
        return ask(path, query: query, send: send, until: until);
      }
    }
    if (one != null && _good(answer)) shelf.keep(one, answer).ignore();
    if (one != null && !_good(answer) && !_passing(answer) && !_unsigned(answer)) shelf.drop(one).ignore();
    return answer;
  }

  /// Asks who is signed in, once for all who want to know.
  Future<void> _check() => _checking ??= refresh(quietly: true).whenComplete(() => _checking = null);

  /// One that is worth keeping: it answers what was asked.
  static bool _good(Answer answer) =>
      answer.code == 200 && answer.json != null && (answer.status.isEmpty || answer.done);

  /// The website is being renewed, in trouble, or was asked too often: it says
  /// nothing about what was asked.
  static bool _passing(Answer answer) => answer.code >= 500 || answer.code == 429;

  /// Nor does this: it is about the sign-in.
  static bool _unsigned(Answer answer) => answer.code == 401 || answer.code == 409;

  Future<Answer?> _found(Reading one) async {
    try {
      return await shelf.find(one);
    } catch (_) {
      return null; // not as this app would have kept it
    }
  }

  /// Has the server answer many questions at once, to be kept for later
  /// (mobile/ahead.py). Of each that it answered, whether that settles it; of
  /// none when others are being served, and null when it will not or cannot.
  Future<List<bool>?> askAhead(List<Reading> some) async {
    try {
      final answer = await _api.postJson('/mobile/api/ahead/', {
        'asks': [
          for (final Reading(:path, :query, :send) in some)
            {
              'path': query == null || query.isEmpty ? path : '${Uri(path: path, queryParameters: query)}',
              'send': ?send,
            },
        ],
      });
      if (answer.status == 'busy') return const [];
      if (!answer.done) return null;
      final settled = <bool>[];
      for (final (n, row) in rowsOf(answer.body['answers']).indexed) {
        final one = Answer((row['code'] as num).toInt(), row['json'], version: row['version'] as String?);
        // Each on its own, so that the app stays quick while it does this.
        if (_good(one)) await shelf.keep(some[n], one);
        if (one.code == 403 || one.code == 404) await shelf.drop(some[n]);
        settled.add(!_passing(one));
      }
      return settled;
    } on NoAnswer {
      return null;
    }
  }

  /// A refusal does not say why: no right, a part switched off since, or a
  /// blocked subscription all look the same.
  static bool _unsure(Answer answer) =>
      answer.code == 401 || answer.code == 403 || (answer.code == 409 && answer.status == 'changed');

  Future<Stage> _stageOf(Answer answer, {String message = ''}) async {
    if (answer.body case {'language': final String code}) {
      final wanted = Language.of(code);
      if (_spoken != null && _spoken != wanted) {
        try {
          if (_door != null) await _speak(wanted); // so that the PIN is asked for in it
          _restart();
          return const Opening();
        } catch (_) {} // without its words the app stays as it is
      }
      if (_spoken == null) {
        try {
          await _speak(wanted);
          _spoken = wanted;
        } catch (_) {
          // Its words did not arrive: the app goes on in English, and asks for
          // them again the next time.
        }
      }
    }
    if (answer.body case {'build': final String newest}) build = newest;
    if (answer.status == 'ok' && _stage is! SignedIn) {
      // No page of the business before its letters; without them after a while,
      // when they do not arrive. They follow then.
      try {
        await _letters().timeout(const Duration(seconds: 10));
      } catch (_) {}
    }
    return switch (answer.status) {
      'ok' => SignedIn(answer.body),
      'signed_out' => SignedOut(message: message),
      'off' => const Shut(Closed.off),
      'not_allowed' => const Shut(Closed.notAllowed),
      'no_company' => const Shut(Closed.noCompany),
      'inactive' => const Shut(Closed.inactive),
      'blocked' => Shut(Closed.blocked, message: answer.message, company: answer.body['company'] as String? ?? ''),
      _ => Stopped(_went),
    };
  }

  /// Null, or what to tell the user.
  Future<String?> signIn(String name, String password) async {
    try {
      final answer = await _api.post('/authentication/login/', fields: {'username': name.trim(), 'password': password});
      // An answer without JSON is a page: someone signed in on another tab, or
      // the token was refused. Asking again settles which, and brings a new
      // token.
      if (!answer.done && answer.json != null) return answer.message.isEmpty ? _went : answer.message;
      final next = await _stageOf(await _api.get(_start));
      if (next is SignedIn) vault.declined = false;
      _go(next);
      return next is SignedOut ? _went : null;
    } on NoAnswer {
      return NoAnswer.message;
    }
  }

  /// Signs out. Null, or why the user is still signed in.
  Future<String?> signOut() async {
    try {
      if (_door != null && !(await _api.postJson('${_pin}forget/', const {})).done) return _went;
      await _api.get(_out);
    } on NoAnswer {
      return NoAnswer.message;
    }
    if (_door != null) await _forget();
    try {
      _go(await _stageOf(await _api.get(_start)));
    } on NoAnswer {
      _go(Stopped(NoAnswer.message)); // signed out, whatever comes next
    }
    return _stage is SignedIn ? _went : null;
  }

  /// Chooses the language by the website's own Settings page, so that both
  /// speak the same, and opens the app anew in it. Null, or what to tell the
  /// user.
  Future<String?> choose(Language wanted) async {
    try {
      await _api.post('/settings/', fields: {'language': wanted.name});
      final answer = await _api.get(_start);
      if (Language.of(answer.body['language'] as String?) != wanted) return _went;
      // The app opens anew with what was kept, and speaks the language that is in it.
      if (_opened) await _shelve(() => shelf.begin(answer.body));
      _go(await _stageOf(answer));
      return null;
    } on NoAnswer {
      return NoAnswer.message;
    }
  }
}
