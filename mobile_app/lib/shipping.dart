import 'amounts.dart';
import 'api.dart';
import 'figures.dart' show rowsOf;
import 'language.dart';
import 'typed.dart';

/// Shipping entered on a purchase bill (static/js/landed_cost_purchase.js).
/// What it is, and every refusal, is decided by the server: this only collects
/// a rate for each line and who pays, and says what will happen.
bool _same(String one, String other) => one.trim().toUpperCase() == other.trim().toUpperCase();

enum Paying { cash, vendor, party }

/// Who pays it. A bank is a party with its name.
class Payer {
  const Payer(this.kind, [this.party = '']);

  Payer.of(Json saved) : this(Paying.values.asNameMap()[saved['kind']] ?? Paying.party, '${saved['party'] ?? ''}');

  final Paying kind;
  final String party;

  Json get sent => {'kind': kind.name, if (kind == Paying.party) 'party': party.trim()};
}

/// How a company enters it: the account it posts to, who pays unless told
/// otherwise, its banks, and whether this user may pay from cash or a bank.
class ShippingWays {
  ShippingWays.of(Json said)
    : books = '${said['shipping_party'] ?? ''}',
      usual = Payer.of(said['default'] is Json ? said['default'] as Json : const {}),
      banks = [for (final bank in said['banks'] as List? ?? const []) '$bank'],
      cash = said['can'] is Json && (said['can'] as Json)['cash'] == true,
      bank = said['can'] is Json && (said['can'] as Json)['bank'] == true;

  final String books;
  final Payer usual;
  final List<String> banks;
  final bool cash;
  final bool bank;

  /// Who pays on a new bill. The vendor of a cash purchase is nobody.
  Payer payerOf(Payer? chosen, {required bool cashDeal}) {
    final one = chosen ?? usual;
    if (one.kind != Paying.vendor || !cashDeal) return one;
    if (cash) return const Payer(Paying.cash);
    return Payer(Paying.party, banks.firstOrNull ?? '');
  }
}

/// The shipping a saved bill has, as the server tells it.
class Shipped {
  Shipped(this.said);

  final Json said;

  late final payer = Payer.of(said['paid_from'] as Json);
  late final int total = amount(said['total']);
  String get books => '${said['shipping_party'] ?? ''}';
  String get _voucher => '${(said['voucher'] as Json)['kind']}';
  String get reference => '${(said['voucher'] as Json)['reference_no'] ?? ''}';

  /// Its voucher is one this user may not change.
  bool lockedFor(ShippingWays ways) => (_voucher == 'payment' && !ways.cash) || (_voucher == 'contra' && !ways.bank);

  /// What a line pays for each piece, by the serials on it, or by its place
  /// among the lines for an item kept by quantity.
  String rateOf({required String item, required int at, required Iterable<String> serials}) {
    final lines = rowsOf(said['line_rates']), rates = said['rates'];
    if (serials.isEmpty) {
      return at < lines.length && _same('${lines[at]['item_name']}', item) ? priceText(amount(lines[at]['rate'])) : '';
    }
    if (rates is Json) {
      for (final MapEntry(key: serial, value: rate) in rates.entries) {
        if (amount(rate) > 0 && serials.any((one) => _same(one, serial))) return priceText(amount(rate));
      }
    }
    return '';
  }
}

/// A typed rate: nothing at all is none, and a nought is one too.
({int cents, bool wrong}) rateOf(String text) {
  final (:cents, :problem) = priceOf(text);
  return (cents: cents, wrong: problem == PriceProblem.wrong || problem == PriceProblem.decimals);
}

enum ShippingChange { none, fresh, changed, removed }

/// What the shipping on a bill comes to as it is typed, who pays it, and what
/// that changes.
class Shipping {
  Shipping({
    required this.ways,
    required this.payer,
    required this.vendor,
    required this.total,
    required this.wrong,
    this.saved,
  });

  /// That of a saved bill, as it was saved.
  Shipping.of(Shipped shipped, {required ShippingWays ways, required String vendor})
    : this(ways: ways, payer: shipped.payer, vendor: vendor, total: shipped.total, wrong: false, saved: shipped);

  final ShippingWays ways;
  final Payer payer;
  final String vendor;
  final int total;

  /// Whether a rate is none.
  final bool wrong;
  final Shipped? saved;

  String get account => switch (payer.kind) {
    Paying.cash => tr('Cash'),
    Paying.vendor => vendor.trim(),
    Paying.party => payer.party.trim(),
  };

  bool get _known => payer.kind == Paying.cash || account.isNotEmpty;

  /// Money that leaves, and not a debt.
  bool get _taken =>
      payer.kind == Paying.cash || (payer.kind == Paying.party && ways.banks.any((bank) => _same(bank, account)));

  ShippingChange get change {
    final before = saved;
    if (before == null) return total > 0 ? ShippingChange.fresh : ShippingChange.none;
    if (total == 0) return ShippingChange.removed;
    final same =
        before.total == total &&
        before.payer.kind == payer.kind &&
        (payer.kind == Paying.cash || _same(before.payer.party, account));
    return same ? ShippingChange.none : ShippingChange.changed;
  }

  String? get problem => wrong
      ? tr('Enter shipping per piece as zero or more, with at most two decimals.')
      : total == 0 || _known
      ? null
      : payer.kind == Paying.vendor
      ? tr('Choose the vendor first, or another account for "Paid from".')
      : tr('Choose who pays the shipping.');

  /// What a save will do with it, or what one did.
  String get said {
    if (total == 0) {
      return saved == null ? '' : tr('The shipping on this bill will be removed, and its voucher with it.');
    }
    if (!_known) return '';
    final what = {'amount': exact(total), 'account': account};
    if (change == ShippingChange.none) {
      return _taken
          ? tr('Shipping %(amount)s was taken from %(account)s.', what)
          : tr('Shipping %(amount)s was added to what you owe %(account)s.', what);
    }
    return [
      _taken
          ? tr('Shipping %(amount)s will be taken from %(account)s.', what)
          : tr('Shipping %(amount)s will be added to what you owe %(account)s.', what),
      tr('Posts to %(account)s.', {'account': saved?.books ?? ways.books}),
    ].join(' ');
  }

  /// The two lines under the total of the PDF.
  Json? paper(String currency) {
    if (total == 0 || !_known) return null;
    final who = {'account': account};
    final said = _taken ? tr('Shipping, paid from %(account)s:', who) : tr('Shipping, owed to %(account)s:', who);
    return {
      'text': '$said  $currency ${grouped(total ~/ 100)}.${'${total % 100}'.padLeft(2, '0')}',
      'note': tr('Shipping is not part of the invoice amount.'),
    };
  }
}
