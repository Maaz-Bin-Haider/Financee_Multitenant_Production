/// Whose PIN this phone has. The owner is the server's code for a person in a
/// company (mobile/access.py).
typedef Door = ({String owner, String name});

/// What a phone with a PIN keeps, locked by it (web/vault.js). The tests bring
/// their own.
abstract interface class Vault {
  /// Null for a phone without a PIN.
  Future<Door?> get door;

  /// Gives this phone a PIN, or another one: what is kept stays when it is open
  /// for the same owner. False in a browser that keeps nothing.
  Future<bool> set(String pin, Door whose);

  /// Null once it is open; otherwise how many tries are left. At none,
  /// everything is gone.
  Future<int?> open(String pin);

  /// Until the next [open], nothing is found or kept.
  void lock();

  /// The PIN and all that is kept.
  Future<void> forget();

  Future<String?> find(String name);
  Future<void> keep(String name, String text);
  Future<void> drop(String name);
  Future<void> clear();

  /// Whether the last one's sign-in has still to be ended at the server: there
  /// was no internet for it.
  bool get leaving;
  set leaving(bool on);

  /// Whether a PIN was offered here and not wanted.
  bool get declined;
  set declined(bool on);
}

/// A phone that keeps nothing.
class NoVault implements Vault {
  const NoVault();

  @override
  Future<Door?> get door async => null;
  @override
  Future<bool> set(String pin, Door whose) async => false;
  @override
  Future<int?> open(String pin) async => 0;
  @override
  void lock() {}
  @override
  Future<void> forget() async {}
  @override
  Future<String?> find(String name) async => null;
  @override
  Future<void> keep(String name, String text) async {}
  @override
  Future<void> drop(String name) async {}
  @override
  Future<void> clear() async {}
  @override
  bool get leaving => false;
  @override
  set leaving(bool on) {}
  @override
  bool get declined => true;
  @override
  set declined(bool on) {}
}
