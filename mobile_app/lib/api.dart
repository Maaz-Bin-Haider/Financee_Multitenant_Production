import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;

import 'language.dart';

/// The server gave no answer: no internet, or it cannot be reached.
class NoAnswer implements Exception {
  const NoAnswer();

  static String get message => tr('No answer from the server. Check your internet connection and try again.');
}

typedef Json = Map<String, dynamic>;

/// What a route of the website said.
class Answer {
  const Answer(this.code, this.json, {this.ticket, this.version});

  final int code;

  /// What the website gives with a report it may be told a file was made of
  /// (activity/exports.py).
  final String? ticket;

  /// Names a document exactly as it was opened (mobile/saving.py). A change of
  /// it is sent with this, and refused when it is another by then.
  final String? version;

  static const _ticket = 'x-activity-export', _version = 'x-financee-go-version';

  /// What is read of an answer beside its text. The browser's client hands on
  /// these alone.
  static const headers = [_ticket, _version];

  /// Null for a page instead of JSON: a proxy's error, a refused token, or the
  /// website's own page in place of an answer. Never read as a success.
  final Object? json;

  Json get body => switch (json) {
    final Json body => body,
    _ => const {},
  };

  /// The website's routes say how it went in one of three ways, and many say a
  /// refusal with the code 200: "status", "success", or "ok".
  String get status => switch (body) {
    {'status': final String status} => status,
    {'success': final bool done} || {'ok': final bool done} => done ? 'success' : 'error',
    _ => '',
  };

  /// What the dashboard asked for, or null for no answer: some of its routes
  /// put it beside a "status", and some send it as text that is JSON itself.
  Object? get data {
    if (code != 200) return null;
    final inside = json is Json && body.containsKey('status') && body.containsKey('data') ? body['data'] : json;
    if (inside is! String) return inside;
    try {
      return jsonDecode(inside);
    } on FormatException {
      return null;
    }
  }

  /// Whether the server says that it did what was asked.
  bool get done => code < 400 && const {'ok', 'success'}.contains(status);

  String get message => switch (body) {
    {'message': final String text} || {'error': final String text} || {'detail': final String text} => text,
    _ => '',
  };

  bool flag(String name) => body[name] == true;
  int number(String name) => (body[name] as num?)?.toInt() ?? 0;
}

/// The website's own routes, with the session cookie the browser keeps.
class Api {
  Api(this._client, this._csrfToken);

  final http.Client _client;

  /// Read again for every request: signing in changes it.
  final String? Function() _csrfToken;

  String? get token => _csrfToken();

  /// Who the app believes is signed in, as the server's own code for it
  /// (mobile/access.py). It can only make the server refuse, never choose a
  /// company. Empty while nobody is.
  String scope = '';

  static const _patience = Duration(seconds: 30);

  /// [until] gives the question up: a newer one has taken its place.
  Future<Answer> get(String path, {Map<String, String>? query, Future<void>? until}) => _send(
    http.AbortableRequest(
      'GET',
      query == null ? Uri.parse(path) : Uri(path: path, queryParameters: query),
      abortTrigger: until,
    ),
  );

  /// As a form of the website sends its fields; one that holds a list is sent
  /// once for each. With [key] it is a save, which is made once however often it
  /// is sent.
  Future<Answer> post(String path, {Json fields = const {}, String? key, String? version}) => _post(
    path,
    'application/x-www-form-urlencoded; charset=utf-8',
    Uri(
      queryParameters: {
        for (final MapEntry(key: name, :value) in fields.entries)
          name: value is Iterable ? [for (final one in value) '$one'] : '$value',
      },
    ).query,
    key,
    version,
  );

  Future<Answer> postJson(String path, Object body, {String? key, String? version}) =>
      _post(path, 'application/json', jsonEncode(body), key, version);

  Future<Answer> _post(String path, String type, String body, String? key, String? version) => _send(
    http.Request('POST', Uri.parse(path))
      ..headers.addAll({'X-Financee-Go-Key': ?key, 'X-Financee-Go-Version': ?version})
      ..headers['X-CSRFToken'] = _csrfToken() ?? ''
      ..headers['Content-Type'] = type
      ..body = body,
  );

  Future<Answer> _send(http.Request request) async {
    request.headers['Accept'] = 'application/json';
    // Tells the website this is no page load: a refusal is then JSON, and an
    // ended session a 401 instead of the sign-in page.
    request.headers['X-Requested-With'] = 'XMLHttpRequest';
    request.headers['X-Financee-Go'] = scope;
    final http.Response response;
    try {
      response = await _client.send(request).then(http.Response.fromStream).timeout(_patience);
    } on http.ClientException {
      throw const NoAnswer();
    } on TimeoutException {
      throw const NoAnswer();
    }
    return Answer(
      response.statusCode,
      _json(response),
      ticket: response.headers[Answer._ticket],
      version: response.headers[Answer._version],
    );
  }

  static Object? _json(http.Response response) {
    try {
      return jsonDecode(utf8.decode(response.bodyBytes));
    } on FormatException {
      return null;
    }
  }
}
