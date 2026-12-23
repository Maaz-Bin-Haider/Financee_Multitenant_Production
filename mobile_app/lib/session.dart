import 'package:flutter/foundation.dart';

import 'api.dart';
import 'attached.dart';
import 'language.dart';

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

/// Signing in and out, by the website's own routes.
class Session extends ChangeNotifier {
  Session(this._api, {required this._speak, required this._letters, required this._restart});

  final Api _api;

  /// Brings in the words of a language before a page is drawn in it.
  final Future<void> Function(Language) _speak;

  /// The letters of every language: a customer's name may be written in any of
  /// them, whichever the app speaks.
  final Future<void> Function() _letters;

  /// Opens the app anew. The website's scripts, which make the documents, keep
  /// the language they were loaded in.
  final void Function() _restart;
  Language? _spoken;

  static const _start = '/mobile/api/start/';
  static String get _went => tr('Something went wrong. Please try again.');

  Stage _stage = const Opening();
  Stage get stage => _stage;

  /// The finished app the server has. Another one than this phone runs is
  /// newer (lib/app.dart).
  String build = '';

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
    if (_stage is SignedIn && _api.token != _token) quietly = false;
    if (!quietly) _go(const Opening());
    try {
      final answer = await _api.get(_start);
      if (quietly && _stage is! SignedIn) return true; // signed in or out meanwhile
      if (quietly && answer.status.isEmpty) return false; // a proxy's error page
      _go(await _stageOf(answer));
      return true;
    } on NoAnswer {
      if (!quietly) _go(Stopped(NoAnswer.message));
      return false;
    }
  }

  Future<void>? _checking;

  /// A page's own question; with [send], sent as JSON, or with [form], as a form
  /// of the website; with a [key] too it is a save (lib/unsaved.dart), with its
  /// [files]. A [raw] answer is a file. When
  /// the answer is that the session has ended, that someone else has signed in,
  /// or that the app is no longer switched on, the server is asked for the whole
  /// state, whichever page asked.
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
  }) async {
    final answer = await (form != null
        ? _api.post(path, fields: form, key: key, version: version, files: files)
        : send != null
        ? _api.postJson(path, send, key: key, version: version, files: files)
        : _api.get(path, query: query, until: until, raw: raw));
    if (_stage is SignedIn && _unsure(answer)) {
      // Several figures ask at once, and one question settles it for all.
      await (_checking ??= refresh(quietly: true).whenComplete(() => _checking = null));
    }
    return answer;
  }

  /// A refusal does not say why: no right, a part switched off since, or a
  /// blocked subscription all look the same.
  static bool _unsure(Answer answer) =>
      answer.code == 401 || answer.code == 403 || (answer.code == 409 && answer.status == 'changed');

  Future<Stage> _stageOf(Answer answer, {String message = ''}) async {
    if (answer.body case {'language': final String code}) {
      final wanted = Language.of(code);
      if (_spoken != null && _spoken != wanted) {
        _restart();
        return const Opening();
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
      _go(next);
      return next is SignedOut ? _went : null;
    } on NoAnswer {
      return NoAnswer.message;
    }
  }

  /// Signs out. Null, or why the user is still signed in.
  Future<String?> signOut() async {
    try {
      await _api.get('/authentication/logout/');
    } on NoAnswer {
      return NoAnswer.message;
    }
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
      _go(await _stageOf(answer));
      return null;
    } on NoAnswer {
      return NoAnswer.message;
    }
  }
}
