import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:financee_go/api.dart';
import 'package:financee_go/attached.dart';
import 'package:financee_go/language.dart';
import 'package:financee_go/phone.dart';
import 'package:financee_go/serials.dart';
import 'package:financee_go/session.dart';
import 'package:financee_go/vault.dart';
import 'package:flutter/widgets.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

const start = '/mobile/api/start/';
const login = '/authentication/login/';
const logout = '/authentication/logout/';
const settings = '/settings/';
const signedOut = {'status': 'signed_out', 'language': 'en', 'build': ''};

/// Signed in, with every part of the system and no rights but to the app itself.
const signedIn = {
  'status': 'ok',
  'language': 'en',
  'build': '',
  'name': 'sara',
  'company': 'Sample Mobile Traders',
  'currency': {'code': 'PKR', 'decimals': 2},
  'today': '2026-12-23',
  'subscription': null,
  'stock': 'serial',
  'features': {'sales': true, 'sales_reports': true, 'sales_reports.trend': false},
  'pages': <String, String>{},
  'rights': ['use_mobile_app'],
  'read_only': false,
  'scope': 'scope-sara',
  'owner': 'owner-sara',
  'scripts': {
    'pdf': ['/static/js/locale_pdf.js', '/static/js/report_pdf.js'],
  },
};

/// An answer with the name of the document's state, or with another code.
class Told {
  const Told(this.body, {this.version, this.code = 200});

  final Json body;
  final String? version;
  final int code;
}

/// The website: what each address answers, and what it was asked. An answer is
/// JSON, a page (text), a refusal (a number), or a function of the request.
class Site {
  Site(this.answers, {this.vault = const NoVault(), this.last});

  final Vault vault;
  final Language? last;

  final Map<String, Object?> answers;
  final List<http.Request> asked = [];
  String token = 'token-1';
  bool offline = false;

  /// What the website sends with an answer that a file may be made of.
  String? ticket;
  final spoken = <Language>[];
  int lettersAsked = 0;
  int restarts = 0;

  late final session = Session(
    Api(MockClient(_answer), () => token),
    speak: (language) async => spoken.add(language),
    letters: () async => lettersAsked++,
    restart: () => restarts++,
    vault: vault,
    last: last,
  );

  Iterable<http.Request> askedFor(String path) => asked.where((one) => one.url.path == path);

  Future<http.Response> _answer(http.Request request) async {
    asked.add(request);
    if (offline) throw http.ClientException('offline');
    var answer = answers[request.url.path];
    if (answer is FutureOr<Object?> Function(http.Request)) answer = await answer(request);
    return switch (answer) {
      final int refused => http.Response('{"status": "denied", "message": "Access denied."}', refused),
      final String page => http.Response(page, 200),
      final Uint8List file => http.Response.bytes(file, 200),
      null => http.Response('{"status": "signed_out", "message": "Sign in again."}', 401),
      Told(:final body, :final version, :final code) => http.Response.bytes(
        utf8.encode(jsonEncode(body)),
        code,
        headers: {'x-activity-export': ?ticket, 'x-financee-go-version': ?version},
      ),
      final body => http.Response.bytes(utf8.encode(jsonEncode(body)), 200, headers: {'x-activity-export': ?ticket}),
    };
  }
}

/// What web/vault.js keeps, without its locks.
class FakeVault implements Vault {
  Door? whose;
  String? pin;
  int wrong = 0;
  bool isOpen = false;
  bool keepsNothing = false;

  /// The phone is full: not even a try of the PIN can be counted.
  bool broken = false;
  final Map<String, String> kept = {};

  /// A phone on which [pin] was set, and the app closed.
  FakeVault.of(String this.pin, {String owner = 'owner-sara', String name = 'sara'})
    : whose = (owner: owner, name: name);
  FakeVault();

  @override
  bool leaving = false;
  @override
  bool declined = false;

  @override
  Future<Door?> get door async => whose;
  @override
  Future<bool> set(String pin, Door whose) async {
    if (keepsNothing) return false;
    if (this.whose?.owner != whose.owner) kept.clear();
    this.pin = pin;
    if (faceFor != null) faceFor = pin;
    this.whose = whose;
    return isOpen = true;
  }

  @override
  Future<int?> open(String pin) async {
    if (broken) throw StateError('QuotaExceededError');
    if (pin == this.pin) {
      wrong = 0;
      isOpen = true;
      return null;
    }
    if (++wrong >= 5) await forget();
    return 5 - wrong;
  }

  /// Whether the phone can, and what it answers when it is asked: false is not
  /// they, or not now.
  bool canFace = false, seesFace = true;
  Faced setting = Faced.done;
  String? faceFor;
  int looked = 0;

  @override
  Future<bool> get faces async => canFace;
  @override
  Future<bool> get faced async => faceFor != null;
  @override
  Future<Faced> setFace(String pin) async {
    if (setting == Faced.done) faceFor = pin;
    return setting;
  }

  @override
  Future<String?> face() async {
    looked++;
    return seesFace ? faceFor : null;
  }

  @override
  Future<void> dropFace() async => faceFor = null;

  @override
  void lock() => isOpen = false;
  @override
  Future<void> forget() async {
    whose = pin = faceFor = null;
    isOpen = false;
    kept.clear();
  }

  @override
  Future<String?> find(String name) async => isOpen ? kept[name] : null;
  @override
  Future<void> keep(String name, String text) async {
    if (isOpen) kept[name] = text;
  }

  @override
  Future<void> drop(String name) async => kept.remove(name);
  @override
  Future<void> clear() async => kept.clear();
}

class FakePhone implements Phone {
  final List<FakeScanner> scanners = [];
  final List<Map<String, Object?>> documents = [];
  final List<List<String>> scripts = [];
  CameraTrouble? trouble;
  bool canShare = true;
  bool pdfFails = false;
  Shared outcome = Shared.sent;
  int downloads = 0;
  final List<String> opened = [];
  final List<String> renewed = [];

  @override
  String? get csrfToken => 'token';

  @override
  void openWebsite(String address) => opened.add(address);

  @override
  PhoneFacts get facts => (homeScreen: false, secure: true, camera: true, sharing: canShare);

  @override
  Scanner scanner() {
    scanners.add(FakeScanner(trouble));
    return scanners.last;
  }

  @override
  String? kept;
  @override
  Brightness? look;

  void Function()? lost;
  int restarts = 0;
  @override
  bool mine = true;

  @override
  void claim(void Function() lost) => this.lost = lost;
  @override
  void restart() => restarts++;
  @override
  String build = '';
  @override
  void renew(String build, bool Function() now) => (now() ? renewed : readied).add(build);
  final List<String> readied = [];

  int held = 0;
  @override
  void holdEdges() => held++;

  /// The phone itself loses its internet, or has it again.
  void Function(bool on)? networked;
  @override
  void network(void Function(bool on) changed) => networked = changed;
  final List<String> fetched = [];
  @override
  void fetchAhead(Iterable<String> addresses) => fetched.addAll(addresses);
  @override
  Future<void> speak(Language language, List<ByteData> letters) async {}

  @override
  Future<PreparedFile> file(Format format, List<String> scripts, Map<String, Object?> document) async {
    if (pdfFails) throw Exception('no script');
    documents.add(document);
    this.scripts.add(scripts);
    return _File(this);
  }

  /// What its user chooses next, and how each was asked for.
  final List<AttachedFile?> chooses = [];
  final List<(FileKind, bool)> chosen = [];
  final List<AttachedFile> given = [];

  @override
  Future<AttachedFile?> choose(FileKind kind, {bool camera = false}) async {
    chosen.add((kind, camera));
    return chooses.removeAt(0);
  }

  @override
  PreparedFile prepared(AttachedFile file) {
    given.add(file);
    return _File(this, file.name);
  }

  /// What the website's scripts would say, by function.
  final Map<String, Object? Function(List<Object?> given)> says = {};

  @override
  Future<Object?> say(List<String> scripts, List<Object?> made) async => says[made[1]]!(made[2]! as List<Object?>);
}

class FakeScanner implements Scanner {
  FakeScanner(this._trouble);

  final CameraTrouble? _trouble;
  List<Code> inView = const [];
  bool closed = false;

  @override
  Widget get view => const SizedBox.expand();
  @override
  Future<CameraTrouble?> get ready async => _trouble;
  @override
  bool get hasTorch => true;
  @override
  Future<bool> torch(bool on) async => on;
  @override
  Future<List<Code>> read() async => inView;
  @override
  void close() => closed = true;
}

class _File implements PreparedFile {
  _File(this._phone, [this.name = 'Sample_Invoice.pdf']);

  final FakePhone _phone;

  @override
  final String name;
  @override
  bool get canShare => _phone.canShare;
  @override
  Future<Shared> share() async => _phone.outcome;
  @override
  void download() => _phone.downloads++;
}
