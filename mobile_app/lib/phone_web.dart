import 'dart:async';
import 'dart:convert';
import 'dart:js_interop';
import 'dart:math';
import 'dart:typed_data';

import 'package:flutter/widgets.dart';
import 'package:http/http.dart' as http;
import 'package:web/web.dart' as web;

import 'api.dart' show Answer;
import 'attached.dart';
import 'files.dart' show leftInEnglish;
import 'language.dart';
import 'phone.dart';
import 'serials.dart';

@JS('FinanceePhone')
external _Phone get _phone;

extension type _Phone(JSObject _) implements JSObject {
  external _Facts facts();
  external _Scanner scanner(web.HTMLVideoElement video);
  external JSPromise<_File> pdf(JSArray<JSString> scripts, String json);
  external JSPromise<_File> csv(JSArray<JSString> scripts, String json);
  external JSPromise<_File> xlsx(JSArray<JSString> scripts, String json);
  external JSPromise<_Chosen?> choose(String accept, bool camera);
  external _File prepared(String name, String type, JSUint8Array bytes);
  external JSPromise<JSString> say(JSArray<JSString> scripts, String json);
  external String get build;
  external JSPromise<JSBoolean> renew(String build);
  external void holdEdges();
  external JSPromise<JSAny?> fetchAhead(JSArray<JSString> addresses);
  external JSPromise<JSAny?> speak(String language, bool rtl, JSArray<JSUint8Array> letters, JSObject? words);
}

extension type _Facts(JSObject _) implements JSObject {
  external bool get homeScreen;
  external bool get secure;
  external bool get camera;
  external bool get sharing;
}

extension type _Scanner(JSObject _) implements JSObject {
  external JSPromise<JSString> get ready;
  external bool hasTorch();
  external JSPromise<JSBoolean> torch(bool on);
  external JSPromise<JSArray<_Code>> read();
  external void close();
}

extension type _Code(JSObject _) implements JSObject {
  external String get text;
  external bool get product;
}

extension type _Chosen(JSObject _) implements JSObject {
  external String get name;
  external String get type;
  external JSUint8Array get bytes;
}

extension type _File(JSObject _) implements JSObject {
  external String get name;
  external bool get canShare;
  external JSPromise<JSString> share();
  external void download();
}

/// Asks the website, and has the browser store nothing of what it says: the
/// lists of parties and items may otherwise be kept on the phone's disk.
class PrivateClient extends http.BaseClient {
  @override
  Future<http.StreamedResponse> send(http.BaseRequest request) async {
    final body = await request.finalize().toBytes();
    final stop = web.AbortController();
    if (request case http.Abortable(:final abortTrigger?)) {
      unawaited(abortTrigger.whenComplete(() => stop.abort()));
    }
    try {
      final response = await web.window
          .fetch(
            '${request.url}'.toJS,
            web.RequestInit(
              method: request.method,
              headers: request.headers.jsify()! as web.HeadersInit,
              body: body.isEmpty ? null : body.toJS,
              cache: 'no-store',
              signal: stop.signal,
            ),
          )
          .toDart;
      final bytes = (await response.arrayBuffer().toDart).toDart.asUint8List();
      return http.StreamedResponse(
        http.ByteStream.fromBytes(bytes),
        response.status,
        request: request,
        headers: {for (final name in Answer.headers) name: ?response.headers.get(name)},
      );
    } catch (_) {
      throw http.ClientException('No answer', request.url);
    }
  }
}

class WebPhone implements Phone {
  @override
  String? get csrfToken {
    for (final pair in web.document.cookie.split(';')) {
      final [name, ...value] = pair.trim().split('=');
      if (name == 'csrftoken') return value.join('=');
    }
    return null;
  }

  @override
  PhoneFacts get facts {
    final facts = _phone.facts();
    return (homeScreen: facts.homeScreen, secure: facts.secure, camera: facts.camera, sharing: facts.sharing);
  }

  @override
  void openWebsite(String address) => web.window.open(address, '_blank');

  @override
  Scanner scanner() => _WebScanner();

  @override
  Future<PreparedFile> file(Format format, List<String> scripts, Map<String, Object?> document) async {
    final from = _addresses(scripts), json = jsonEncode(document);
    final made = switch (format) {
      Format.pdf => _phone.pdf(from, json),
      Format.csv => _phone.csv(from, json),
      Format.xlsx => _phone.xlsx(from, json),
    };
    return _WebFile(await made.toDart);
  }

  @override
  Future<AttachedFile?> choose(FileKind kind, {bool camera = false}) async {
    final file = await _phone.choose(kind.types.keys.join(','), camera).toDart;
    return file == null ? null : (name: file.name, type: file.type, bytes: file.bytes.toDart);
  }

  @override
  PreparedFile prepared(AttachedFile file) => _WebFile(_phone.prepared(file.name, file.type, file.bytes.toJS));

  static JSArray<JSString> _addresses(List<String> scripts) => [for (final script in scripts) script.toJS].toJS;

  @override
  Future<Object?> say(List<String> scripts, List<Object?> made) async =>
      jsonDecode((await _phone.say(_addresses(scripts), jsonEncode(made)).toDart).toDart);

  // Names of this app's own: the one of the single-company system uses others.
  static const _shelf = 'financee-go';
  static const _window = 'financee-go-window';
  static const _renewed = 'financee-go-build';
  static const _look = 'financee-go-look'; // web/index.html reads it before the app is there

  final _me = '${DateTime.now().microsecondsSinceEpoch}-${Random().nextInt(1 << 30)}';
  void Function()? _lost;

  @override
  bool get mine {
    try {
      return (web.window.localStorage.getItem(_window) ?? _me) == _me;
    } catch (_) {
      return true; // a browser that keeps nothing has nothing to take over
    }
  }

  @override
  void claim(void Function() lost) {
    _lost = lost;
    try {
      web.window.localStorage.setItem(_window, _me);
    } catch (_) {}
    void look(web.Event _) => _check();
    web.window.addEventListener('storage', look.toJS);
    // A window that was asleep heard nothing.
    web.window.addEventListener('pageshow', look.toJS);
    web.document.addEventListener('visibilitychange', look.toJS);
    // The phone itself turns dark, as in the evening.
    void turned(web.Event _) => _recolour();
    web.window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', turned.toJS);
  }

  bool _check() {
    if (mine) return true;
    _lost?.call();
    return false;
  }

  @override
  void restart() => web.window.location.reload();

  @override
  String get build => _phone.build;

  @override
  void renew(String build, bool Function() now) {
    if (_fetched != build) {
      _fetched = build;
      _fetching = _phone.renew(build).toDart.then((there) => there.toDart, onError: (_) => false);
    }
    _fetching.then((there) {
      if (!there || !now()) return;
      try {
        if (web.window.sessionStorage.getItem(_renewed) == build) return;
        web.window.sessionStorage.setItem(_renewed, build);
      } catch (_) {
        return; // it could not be told apart from the first time
      }
      restart();
    });
  }

  String? _fetched;
  Future<bool> _fetching = Future.value(false);

  @override
  void holdEdges() => _phone.holdEdges();

  @override
  void network(void Function(bool on) changed) {
    void on(web.Event _) => changed(true);
    void off(web.Event _) => changed(false);
    web.window.addEventListener('online', on.toJS);
    web.window.addEventListener('offline', off.toJS);
  }

  @override
  void fetchAhead(Iterable<String> addresses) =>
      _phone.fetchAhead(_addresses(addresses.toList())).toDart.then((_) {}, onError: (_) {});

  /// The language the app spoke here the last time (web/phone.js).
  static Language? get lastSpoken {
    try {
      return switch (web.window.localStorage.getItem('financee-go-language')) {
        final code? => Language.of(code),
        null => null,
      };
    } catch (_) {
      return null;
    }
  }

  @override
  Future<void> speak(Language language, List<ByteData> letters) => _phone
      .speak(
        language.name,
        language.rtl,
        [for (final one in letters) one.buffer.asUint8List(one.offsetInBytes, one.lengthInBytes).toJS].toJS,
        language == Language.en ? null : leftInEnglish().jsify()! as JSObject,
      )
      .toDart;

  @override
  Brightness? get look {
    try {
      return Brightness.values.asNameMap()[web.window.localStorage.getItem(_look)];
    } catch (_) {
      return null;
    }
  }

  @override
  set look(Brightness? look) {
    // The page under the app: an iPhone shows its colour behind the clock.
    web.document.documentElement?.setAttribute('data-look', look?.name ?? '');
    _recolour();
    try {
      look == null ? web.window.localStorage.removeItem(_look) : web.window.localStorage.setItem(_look, look.name);
    } catch (_) {} // kept nowhere: it lasts as long as the app is open
  }

  /// An iPhone reads that colour again only when the page has been out of sight:
  /// two frames are enough, and too short to notice.
  void _recolour() {
    final page = web.document.body?.style;
    page?.visibility = 'hidden';
    void frame(void Function() then) => web.window.requestAnimationFrame(((JSNumber _) => then()).toJS);
    frame(() => frame(() => page?.visibility = ''));
  }

  @override
  String? get kept {
    try {
      return web.window.localStorage.getItem(_shelf);
    } catch (_) {
      return null; // a browser that keeps nothing
    }
  }

  @override
  set kept(String? text) {
    if (!_check()) return;
    try {
      text == null ? web.window.localStorage.removeItem(_shelf) : web.window.localStorage.setItem(_shelf, text);
    } catch (_) {
      // Full, or kept nowhere: the entry lives as long as the app is open. What
      // was kept before must not come back in its place, as if nothing had been
      // sent since.
      try {
        web.window.localStorage.removeItem(_shelf);
      } catch (_) {}
    }
  }
}

class _WebScanner implements Scanner {
  final _started = Completer<_Scanner>();
  _Scanner? _scanner;
  bool _closed = false;

  @override
  late final Widget view = HtmlElementView.fromTagName(
    tagName: 'video',
    onElementCreated: (element) {
      if (_closed) return;
      final video = element as web.HTMLVideoElement
        ..muted = true
        ..playsInline = true; // an iPhone plays it full screen otherwise
      video.style
        ..width = '100%'
        ..height = '100%'
        ..objectFit = 'cover'
        ..pointerEvents = 'none'; // taps belong to the app's own buttons
      _started.complete(_scanner = _phone.scanner(video));
    },
  );

  @override
  late final Future<CameraTrouble?> ready = _started.future.then((scanner) async {
    final word = (await scanner.ready.toDart).toDart;
    return word.isEmpty ? null : CameraTrouble.values.byName(word);
  });

  @override
  bool get hasTorch => _scanner?.hasTorch() ?? false;

  @override
  Future<bool> torch(bool on) async => (await _scanner!.torch(on).toDart).toDart;

  @override
  Future<List<Code>> read() async => [
    for (final code in (await _scanner!.read().toDart).toDart) Code(code.text, product: code.product),
  ];

  @override
  void close() {
    _closed = true;
    _scanner?.close();
  }
}

class _WebFile implements PreparedFile {
  _WebFile(this._file);

  final _File _file;

  @override
  String get name => _file.name;

  @override
  bool get canShare => _file.canShare;

  @override
  Future<Shared> share() async => switch ((await _file.share().toDart).toDart) {
    'shared' => Shared.sent,
    'closed' => Shared.closed,
    _ => Shared.failed,
  };

  @override
  void download() => _file.download();
}
