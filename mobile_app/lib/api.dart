import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:http/http.dart' as http;
import 'package:http_parser/http_parser.dart' show MediaType;

import 'attached.dart';
import 'language.dart';

/// The server gave no answer: no internet, or it cannot be reached.
class NoAnswer implements Exception {
  const NoAnswer({this.late = false});

  /// It took too long. That alone does not mean that there is no internet: a
  /// long report over a weak line does too.
  final bool late;

  static String get message => tr('No answer from the server. Check your internet connection and try again.');
}

typedef Json = Map<String, dynamic>;

/// What a route of the website said.
class Answer {
  const Answer(this.code, this.json, {this.ticket, this.version, this.bytes, this.at});

  final int code;

  /// The file that was asked for.
  final Uint8List? bytes;

  /// When it came, for one that this phone kept (lib/shelf.dart). Null for one
  /// that comes from the server now.
  final DateTime? at;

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
  static const _filePatience = Duration(minutes: 5);

  /// A file takes as long as a weak signal needs for it, some 30 KB a second.
  static Duration _patienceFor(int bytes) => _patience + Duration(seconds: bytes ~/ 30000);

  /// [until] gives the question up: a newer one has taken its place.
  Future<Answer> get(String path, {Map<String, String>? query, Future<void>? until, bool raw = false}) => _send(
    (over) => http.AbortableRequest(
      'GET',
      query == null ? Uri.parse(path) : Uri(path: path, queryParameters: query),
      abortTrigger: over,
    ),
    until: until,
    patience: raw ? _filePatience : _patience,
    raw: raw,
  );

  /// As a form of the website sends its fields; one that holds a list is sent
  /// once for each. With [key] it is a save, which is made once however often it
  /// is sent.
  Future<Answer> post(
    String path, {
    Json fields = const {},
    String? key,
    String? version,
    List<(FileKind, AttachedFile)> files = const [],
  }) {
    final sent = {
      for (final MapEntry(key: name, :value) in fields.entries)
        name: [
          if (value is Iterable)
            for (final one in value) '$one'
          else
            '$value',
        ],
    };
    if (files.isNotEmpty) return _postFiles(path, sent, files, key, version);
    final form = Uri(queryParameters: sent).query;
    return _post(path, 'application/x-www-form-urlencoded; charset=utf-8', form, key, version);
  }

  Future<Answer> postJson(
    String path,
    Object body, {
    String? key,
    String? version,
    List<(FileKind, AttachedFile)> files = const [],
  }) => files.isEmpty
      ? _post(path, 'application/json', jsonEncode(body), key, version)
      : _postFiles(
          path,
          {
            'payload': [jsonEncode(body)],
          },
          files,
          key,
          version,
        );

  /// As a page of the website sends what is entered together with its files. A
  /// field may be there more than once, which the request has no place for but
  /// among its files: without a name of its own, each is a field to the website.
  Future<Answer> _postFiles(
    String path,
    Map<String, List<String>> fields,
    List<(FileKind, AttachedFile)> files,
    String? key,
    String? version,
  ) {
    final size = files.fold(0, (sum, one) => sum + one.$2.bytes.length);
    return _send(
      (over) =>
          _guarded<http.MultipartRequest>(
              http.AbortableMultipartRequest('POST', Uri.parse(path), abortTrigger: over),
              key,
              version,
            )
            ..files.addAll([
              for (final MapEntry(key: name, value: all) in fields.entries)
                for (final one in all) http.MultipartFile.fromString(name, one),
              for (final (kind, file) in files)
                http.MultipartFile.fromBytes(
                  kind.field,
                  file.bytes,
                  filename: file.name,
                  contentType: MediaType.parse(file.type),
                ),
            ]),
      patience: _patienceFor(size),
    );
  }

  T _guarded<T extends http.BaseRequest>(T request, String? key, String? version) => request
    ..headers.addAll({'X-Financee-Go-Key': ?key, 'X-Financee-Go-Version': ?version})
    ..headers['X-CSRFToken'] = _csrfToken() ?? '';

  Future<Answer> _post(String path, String type, String body, String? key, String? version) => _send(
    (over) => _guarded<http.Request>(http.AbortableRequest('POST', Uri.parse(path), abortTrigger: over), key, version)
      ..headers['Content-Type'] = type
      ..body = body,
  );

  /// [make] is given what ends the request: nobody waits for it any more, and
  /// what is still on its way then is of no use.
  Future<Answer> _send(
    http.BaseRequest Function(Future<void> over) make, {
    Future<void>? until,
    Duration patience = _patience,
    bool raw = false,
  }) async {
    final over = Completer<void>();
    void end() {
      if (!over.isCompleted) over.complete();
    }

    until?.whenComplete(end);
    final request = make(over.future);
    request.headers['Accept'] = 'application/json';
    // Tells the website this is no page load: a refusal is then JSON, and an
    // ended session a 401 instead of the sign-in page.
    request.headers['X-Requested-With'] = 'XMLHttpRequest';
    // Never empty: a phone's session is nobody's without this, and not every
    // proxy hands on a header with nothing in it.
    request.headers['X-Financee-Go'] = scope.isEmpty ? '-' : scope;
    final http.Response response;
    try {
      response = await _client.send(request).then(http.Response.fromStream).timeout(patience);
    } on http.ClientException {
      throw const NoAnswer();
    } on TimeoutException {
      throw const NoAnswer(late: true);
    } finally {
      end();
    }
    final file = raw && response.statusCode == 200;
    return Answer(
      response.statusCode,
      file ? null : _json(response),
      bytes: file ? response.bodyBytes : null,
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
