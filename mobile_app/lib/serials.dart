import 'package:flutter/foundation.dart';

final _between = RegExp(r'[\r\n\t,;]+');

/// The serials in a text, scanned, typed or pasted, that are not [there] yet,
/// and how many were left out for being there twice. The website's rules
/// (`pasted` in static/js/entry_page.js): a line, a tab, a comma or a
/// semicolon ends one, and capitals make no difference.
({List<String> add, int twice}) pasted(String text, Iterable<String> there) {
  String same(String serial) => serial.trim().toUpperCase();
  final have = {for (final serial in there) same(serial)};
  final add = <String>[];
  var twice = 0;
  for (final serial in text.split(_between).map((one) => one.trim())) {
    if (serial.isEmpty) continue;
    have.add(same(serial)) ? add.add(serial) : twice++;
  }
  return (add: add, twice: twice);
}

/// The serials of the phone's own test page, which are saved nowhere.
class SerialList extends ChangeNotifier {
  final List<String> _items = [];
  List<String> get items => List.unmodifiable(_items);

  ({int added, int twice}) add(String text) {
    final (:add, :twice) = pasted(text, _items);
    _items.addAll(add);
    if (add.isNotEmpty) notifyListeners();
    return (added: add.length, twice: twice);
  }

  void remove(String serial) {
    if (_items.remove(serial)) notifyListeners();
  }

  void clear() {
    if (_items.isEmpty) return;
    _items.clear();
    notifyListeners();
  }
}

/// A barcode in the camera's view.
class Code {
  const Code(this.text, {this.product = false});

  final String text;

  /// A shop's EAN or UPC: the same on every box of the item, so no serial.
  final bool product;
}

/// One barcode over the camera's looks: how often it was seen, and from
/// which look to which.
class _Seen {
  _Seen(this.code, this.first) : last = first;

  final Code code;
  final int first;
  int last;
  int times = 1;

  bool beside(_Seen other) => first <= other.last && other.first <= last;
}

/// Which of the barcodes in view the user means.
///
/// A phone's box carries several: two IMEIs, a serial, the shop's own code.
/// The only one that can be a serial is taken by itself. Of several seen side
/// by side the user chooses, and until all of them have left the view none is
/// taken unasked: moving the camera away must not add the last one still in
/// sight. One that comes after another has gone is simply the next box.
class ScanPicker {
  /// Looks that must agree, because a single one can be wrong.
  static const sure = 2;

  /// Looks a code must then stay the only one for: a neighbour may need longer.
  static const alone = 3;

  /// Looks a code may be missing from before it has left the view.
  static const gone = 6;

  final Map<String, _Seen> _inView = {};
  int _now = 0;
  int _aloneFor = 0;
  bool _ask = false;
  String? _candidate;
  String? _taken;

  List<_Seen> get _certain => [
    for (final one in _inView.values)
      if (one.times >= sure) one,
  ];

  /// What the user can choose from: everything in view when more than one can
  /// be the serial, or the shop's own code when there is nothing else.
  List<Code> get choices {
    final certain = [for (final one in _certain) one.code];
    return _ask || certain.every((code) => code.product) ? certain : const [];
  }

  /// One look of the camera. The serial to take, or null.
  String? look(List<Code> codes) {
    _now++;
    for (final code in codes) {
      final seen = _inView[code.text];
      if (seen == null) {
        _inView[code.text] = _Seen(code, _now);
      } else if (seen.last < _now) {
        seen
          ..last = _now
          ..times += 1;
      }
    }
    _inView.removeWhere((_, one) => _now - one.last >= gone);
    if (_inView.isEmpty) {
      _ask = false;
      _taken = null;
    }

    final serials = [
      for (final one in _certain)
        if (!one.code.product) one,
    ];
    for (final one in serials) {
      if (serials.any((other) => other != one && other.beside(one))) _ask = true;
    }
    final latest = serials.isEmpty || _ask ? null : serials.reduce((a, b) => b.last > a.last ? b : a).code.text;
    if (latest != _candidate) _aloneFor = 0;
    _candidate = latest;
    if (latest == null || latest == _taken || ++_aloneFor < alone) return null;
    return _taken = latest;
  }
}
