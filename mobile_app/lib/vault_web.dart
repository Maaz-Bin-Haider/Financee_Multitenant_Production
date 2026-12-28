import 'dart:js_interop';

import 'vault.dart';

@JS('FinanceeVault.here')
external _Vault get _vault;

extension type _Vault(JSObject _) implements JSObject {
  external JSPromise<_Door?> door();
  external JSPromise<JSBoolean> set(String pin, String owner, String name);
  external JSPromise<JSNumber> open(String pin);
  external void lock();
  external JSPromise<JSBoolean> faces();
  external JSPromise<JSBoolean> faced();
  external JSPromise<JSString> setFace(String pin);
  external JSPromise<JSString?> face();
  external JSPromise<JSAny?> dropFace();
  external JSPromise<JSAny?> forget();
  external JSPromise<JSString?> find(String name);
  external JSPromise<JSAny?> keep(String name, String text);
  external JSPromise<JSAny?> drop(String name);
  external JSPromise<JSAny?> clear();
  external bool leaving;
  external bool declined;
}

extension type _Door(JSObject _) implements JSObject {
  external String get owner;
  external String get name;
}

/// web/vault.js.
class WebVault implements Vault {
  @override
  Future<Door?> get door async => switch (await _vault.door().toDart) {
    final door? => (owner: door.owner, name: door.name),
    null => null,
  };

  @override
  Future<bool> set(String pin, Door whose) async => (await _vault.set(pin, whose.owner, whose.name).toDart).toDart;

  @override
  Future<int?> open(String pin) async => switch ((await _vault.open(pin).toDart).toDartInt) {
    < 0 => null,
    final left => left,
  };

  @override
  Future<bool> get faces async => (await _vault.faces().toDart).toDart;
  @override
  Future<bool> get faced async => (await _vault.faced().toDart).toDart;
  @override
  Future<Faced> setFace(String pin) async => Faced.values.byName((await _vault.setFace(pin).toDart).toDart);
  @override
  Future<String?> face() async => (await _vault.face().toDart)?.toDart;
  @override
  Future<void> dropFace() => _vault.dropFace().toDart;

  @override
  void lock() => _vault.lock();
  @override
  Future<void> forget() => _vault.forget().toDart;
  @override
  Future<String?> find(String name) async => (await _vault.find(name).toDart)?.toDart;
  @override
  Future<void> keep(String name, String text) => _vault.keep(name, text).toDart;
  @override
  Future<void> drop(String name) => _vault.drop(name).toDart;
  @override
  Future<void> clear() => _vault.clear().toDart;

  @override
  bool get leaving => _vault.leaving;
  @override
  set leaving(bool on) => _vault.leaving = on;
  @override
  bool get declined => _vault.declined;
  @override
  set declined(bool on) => _vault.declined = on;
}
