import 'package:flutter/foundation.dart';

import 'api.dart';
import 'figures.dart' show rowsOf;
import 'session.dart';

/// Some of the entered pieces that are at one place, or on one transfer.
typedef Lying = ({String place, String transfer, List<String> serials});

/// Where the pieces of a sale are, in a company that keeps its stock at several
/// places (static/js/stock_location_sale.js). It only tells: a piece in shipping
/// can be sold all the same.
class Whereabouts extends ChangeNotifier {
  Whereabouts(this._session, this._screen);

  final Session _session;

  /// As the address of the question calls it: sale, draft or convert.
  final String _screen;

  /// Stock moves: an answer is asked for again after this.
  static const _life = Duration(seconds: 30);

  final Map<String, ({DateTime at, Json said})> _known = {};
  final Set<String> _asking = {};
  bool _gone = false;

  /// Asks about those there is no fresh answer for.
  Future<void> ask(Iterable<String> serials) async {
    final now = DateTime.now();
    final wanted = [
      for (final serial in serials)
        if (!_asking.contains(serial) && !(_known[serial]?.at.isAfter(now.subtract(_life)) ?? false)) serial,
    ];
    if (wanted.isEmpty) return;
    _asking.addAll(wanted);
    try {
      final answer = await _session.ask('/stock-locations/lookup/sale-serials/$_screen/', send: {'serials': wanted});
      if (answer.done) {
        for (final one in rowsOf(answer.body['serials'])) {
          _known['${one['entered']}'] = (at: now, said: one);
        }
      }
    } on NoAnswer {
      // It is only told: without an answer there is nothing to tell.
    }
    _asking.removeAll(wanted);
    if (!_gone) notifyListeners();
  }

  /// Those in shipping first, by their transfer; then the others, by place.
  List<Lying> of(Iterable<String> serials) {
    final moving = <String, Lying>{}, still = <String, Lying>{};
    for (final serial in serials) {
      final one = _known[serial]?.said;
      if (one == null || one['found'] != true || one['state'] != 'in_stock') continue;
      final way = one['in_shipping'] == true, transfer = way ? '${one['transfer_no']}' : '';
      final place = '${(way ? one['to_location'] : one['location']) ?? ''}';
      (way ? moving : still)
          .putIfAbsent(way ? transfer : place, () => (place: place, transfer: transfer, serials: []))
          .serials
          .add('${one['serial']}');
    }
    return [
      for (final group in [moving, still])
        for (final name in group.keys.toList()..sort()) group[name]!,
    ];
  }

  @override
  void dispose() {
    _gone = true;
    super.dispose();
  }
}
