import 'amounts.dart';
import 'amounts.dart' as amounts show amount;
import 'api.dart';
import 'typed.dart';

/// What a voucher is tied to: the invoices and bills it stands on
/// (invoice_allocations/), and the stock an expense was spent on (landed_cost/).
/// A tie posts nothing. Each is sent with the amount the page showed, so that
/// the server refuses one that somebody else changed meanwhile.

/// An amount that may be none: 0 takes the tie away.
PriceProblem? _wrong(String typed) => switch (priceOf(typed).problem) {
  PriceProblem.missing => null,
  final problem => problem,
};

/// One invoice or bill, and how much of the voucher stands on it.
class Portion {
  Portion(this.row) : typed = priceText(amount(row['mine']));

  Json row;
  String typed;

  int get id => units(row['id']);

  /// What stands on it now, and the most that can.
  int get mine => amount(row['mine']);
  int get limit => amount(row['limit']);
  int get now => priceOf(typed).cents;
  bool get other => _wrong(typed) == null && now != mine;
  bool get touched => other || _wrong(typed) != null;
  bool get over => now > limit;
  PriceProblem? get problem => _wrong(typed);

  /// The same one as the server has it now. What was typed stays, unless it
  /// was typed over another amount.
  void renew(Json now) {
    final same = amount(now['mine']) == mine && touched;
    row = now;
    if (!same) typed = priceText(mine);
  }
}

/// The fields of the website's form, of those that became another.
Json allocationForm(Iterable<Portion> portions, String reason) {
  final sent = portions.where((one) => one.other);
  return {
    'document_id': [for (final one in sent) '${one.id}'],
    for (final one in sent) ...{'initial_${one.id}': priceSent(one.mine), 'amount_${one.id}': priceSent(one.now)},
    'reason': reason.trim(),
  };
}

/// One bill or serial an expense is attached to, and what is typed for it.
class Attached {
  Attached(this.row) : typed = exact(amounts.amount(row['amount'])), byValue = row['share_method'] == 'value';

  Json row;
  String typed;
  bool byValue;

  bool get bill => row['target'] == 'bill';
  String get serial => '${row['serial'] ?? ''}';
  int get number => units(row['bill_id']);

  /// Two answers of the server speak of the same one.
  String get id => bill ? '$number' : serial.toUpperCase();

  /// The shipping of a bill is changed on the bill.
  bool get byHand => row['source'] == 'manual';
  int get was => amounts.amount(row['amount']);
  int get now => priceOf(typed).cents;
  PriceProblem? get problem => _wrong(typed);
  bool get gone => problem == null && now == 0;
  bool get other => problem == null && (now != was || now != 0 && bill && byValue != (row['share_method'] == 'value'));
  bool get touched => other || problem != null;

  void renew(Json now) {
    final same = amounts.amount(now['amount']) == was && now['share_method'] == row['share_method'] && touched;
    row = now;
    if (same) return;
    typed = exact(was);
    byValue = row['share_method'] == 'value';
  }

  Json get change => {
    'target': bill ? 'bill' : 'serial',
    if (bill) ...{'id': number, 'share_method': byValue ? 'value' : 'equal'} else 'serial': serial,
    'amount': priceSent(now),
    'expected': priceSent(was),
  };
}

/// A new tie to a bill, or to a serial.
Json billLink(int bill, int cents, {required bool byValue}) => {
  'target': 'bill',
  'id': bill,
  'amount': priceSent(cents),
  'share_method': byValue ? 'value' : 'equal',
  'expected': '0.00',
};

Json serialLink(String serial, int cents) => {
  'target': 'serial',
  'serial': serial,
  'amount': priceSent(cents),
  'expected': '0.00',
};

/// One amount over several; the first ones take the hundredths left over.
List<int> splitEqually(int cents, int count) => [
  for (var n = 0; n < count; n++) cents ~/ count + (n < cents % count ? 1 : 0),
];
