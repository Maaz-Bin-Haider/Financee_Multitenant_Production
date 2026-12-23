import 'amounts.dart';
import 'amounts.dart' as amounts show amount; // an entry has an amount of its own
import 'api.dart';
import 'deals.dart' show Need;
import 'language.dart';
import 'typed.dart';
import 'unsaved.dart';

/// Parties and items: what every other entry names. They are saved with the
/// forms of the website's pages (parties/views.py, items/views.py), opened by
/// their name, and never deleted.

/// The boxes of the two forms, by the names the server knows them by, with the
/// longest text it takes.
enum Field {
  // of a party
  name('party_name', 150),
  type('party_type'),
  use('secondary_account_type'),
  contact('contact_info', 50),
  address('address'),
  opening('opening_balance'),
  side('balance_type'),

  // of an item
  item('item_name', 150),
  price('sale_price'),
  storage('storage', 100),
  code('item_code', 50),
  category('category', 100),
  brand('brand', 100),
  kept('stock_kept');

  const Field(this.key, [this.most]);

  final String key;
  final int? most;

  static const _party = [name, type, use, contact, address, opening, side];
  static const _item = [item, price, storage, code, category, brand, kept];
}

/// A name as the website's look-up takes it: the signs of a pattern stand for
/// themselves.
String exactly(String name) => name.replaceAllMapped(RegExp(r'[\\%_]'), (sign) => '\\${sign[0]}');

class MasterEntry extends Unsaved {
  MasterEntry(super.doc)
    : was = '',
      _texts = {if (doc == Doc.party) Field.type: 'Both', if (doc == Doc.party) Field.side: 'Debit'};

  MasterEntry.edit(super.doc, Opened opened)
    : was = '${opened.document[fieldsOf(doc).first.key]}',
      _texts = {
        for (final field in fieldsOf(doc))
          if (opened.document[field.key] case final value?)
            field: field == amountOf(doc) ? priceText(amounts.amount(value)) : '$value'.replaceAll('\r\n', '\n'),
      },
      super(number: doc.numberOf(opened.document), version: opened.version);

  MasterEntry.kept(super.doc, super.kept)
    : was = kept['was'] as String,
      _texts = {
        for (final field in fieldsOf(doc))
          if ((kept['texts'] as Json)[field.key] case final String text) field: text,
      },
      super.kept();

  static List<Field> fieldsOf(Doc doc) => doc == Doc.party ? Field._party : Field._item;

  /// The box for money: what a party began with, or what an item sells for.
  static Field amountOf(Doc doc) => doc == Doc.party ? Field.opening : Field.price;

  /// The name it was opened by; empty for a new one.
  final String was;
  final Map<Field, String> _texts;

  String operator [](Field field) => _texts[field] ?? '';
  void operator []=(Field field, String text) {
    _texts[field] = text;
    changed();
  }

  /// Whether that was said at all. An item whose stock is kept in a way nobody
  /// chose here stays as it is.
  bool says(Field field) => _texts.containsKey(field);

  Field get _name => fieldsOf(doc).first;
  Field get _money => amountOf(doc);
  String get name => this[_name].trim();
  int get amount => priceOf(this[_money]).cents;

  /// Why the typed amount cannot be sent; none at all is nought.
  PriceProblem? get problem => switch (priceOf(this[_money]).problem) {
    PriceProblem.missing => null,
    final problem => problem,
  };

  @override
  String get path => number == null ? doc.save : doc.open;

  @override
  Json toJson() => {
    ...super.toJson(),
    'was': was,
    'texts': {for (final MapEntry(:key, :value) in _texts.entries) key.key: value},
  };

  static const _chosen = {Field.type, Field.use, Field.side, Field.kept};

  @override
  bool get empty =>
      number == null && _texts.entries.every((one) => _chosen.contains(one.key) || one.value.trim().isEmpty);

  @override
  String get about => name;

  List<Need> get needs => [
    if (name.isEmpty)
      (text: doc == Doc.party ? tr('Enter the party\'s name.') : tr('Enter the item\'s name.'), spot: _name),
    if (problem != null) (text: tr('Enter an amount with at most two decimals.'), spot: _money),
  ];

  @override
  Json get data => {
    for (final field in fieldsOf(doc))
      if (field == _money)
        field.key: priceSent(amount)
      else if (field != Field.kept || says(field))
        field.key: this[field].trim(),
    if (number != null) doc.sent: number,
  };
}

/// The website's word for a kind of party.
String partyKind(String kind) => switch (kind) {
  'Customer' => tr('Customer'),
  'Vendor' => tr('Vendor'),
  'Both' => tr('Both'),
  'Expense' => tr('Expense'),
  _ => kind,
};

/// And for what it is counted as in the reports.
String partyUse(String use) => switch (use) {
  '' => tr('Unclassified'),
  'bank' => tr('Bank'),
  'customer' => tr('Customer'),
  'vendor' => tr('Vendor'),
  _ => use,
};

/// How the stock of an item is kept, where the company has both ways.
String stockKept(String kept) => kept == 'quantity' ? tr('By quantity') : tr('By serial number');

/// What a party began with: "Rs 1,500 Debit".
String openedWith(Json party, String currency) => switch (amount(party['opening_balance'])) {
  0 => '',
  final cents =>
    '${ltr('${signOf(currency)} ${exact(cents)}')} ${party['balance_type'] == 'Credit' ? tr('Credit') : tr('Debit')}',
};
