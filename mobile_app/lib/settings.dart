import 'amounts.dart';
import 'amounts.dart' as amounts show amount; // an entry has an amount of its own
import 'api.dart';
import 'carried.dart' show ReadyText, readyText;
import 'deals.dart' show Need;
import 'figures.dart' show rowsOf;
import 'language.dart';
import 'typed.dart';
import 'unsaved.dart';

/// What a company has one of, there from the start and only ever changed: the
/// cash it began with, and what prints on its invoices.
abstract class Setting extends Unsaved {
  Setting(super.doc, {super.version}) : super(number: 1);
  Setting.kept(super.doc, super.kept) : super.kept();

  /// Null for an answer that has none.
  static Setting? of(Doc doc, Answer answer) {
    if (answer.code != 200) return null;
    return switch (doc) {
      Doc.openingCash when answer.version != null => OpeningCashEntry(answer.body, answer.version!),
      Doc.invoicePdf when answer.body['settings'] is Json => InvoicePdfEntry(answer.body['settings'] as Json),
      _ => null,
    };
  }

  /// It is kept from its first change on, and is one from then.
  @override
  bool get empty => false;
}

/// The cash in hand the company began with (set_opening/views.py).
class OpeningCashEntry extends Setting {
  OpeningCashEntry(Json now, String version)
    : was = now['is_set'] == true ? amounts.amount(now['amount']) : null,
      since = dayIn(now['entry_date']),
      amount = now['is_set'] == true ? exact(amounts.amount(now['amount'])) : '',
      super(Doc.openingCash, version: version);

  OpeningCashEntry.kept(Json kept)
    : was = kept['was'] as int?,
      since = kept['since'] as String?,
      amount = kept['amount'] as String,
      super.kept(Doc.openingCash, kept);

  /// As the server has it, and of which day; null while it is not set.
  final int? was;
  final String? since;

  String amount;

  int get cents => priceOf(amount).cents;

  /// Nought is an amount too, once it is typed.
  PriceProblem? get problem => switch (priceOf(amount).problem) {
    PriceProblem.missing when amount.trim().isNotEmpty => null,
    final problem => problem,
  };

  @override
  String get about => problem == null ? ltr(exact(cents)) : '';

  List<Need> get needs => [if (problem != null) (text: tr('Enter a valid amount (≥ 0)'), spot: this)];

  @override
  Json toJson() => {...super.toJson(), 'was': was, 'since': since, 'amount': amount};

  @override
  Json get data => {'amount': priceSent(cents)};
}

/// A text the company can print on its sales, while it is being written.
class Wording {
  Wording([ReadyText? from])
    : id = from?.id,
      title = from?.title ?? '',
      body = from?.body ?? '',
      always = from?.always ?? false;

  Wording.kept(Json kept)
    : id = kept['id'] as int?,
      title = kept['title'] as String,
      body = kept['body'] as String,
      always = kept['always'] as bool;

  /// Null for a new one.
  final int? id;
  String title;
  String body;

  /// Ticked on every new sale.
  bool always;

  bool get blank => id == null && title.trim().isEmpty && body.trim().isEmpty;

  Json toJson() => {'id': id, 'title': title, 'body': body, 'always': always};
}

/// What prints on the company's sale invoices (invoice_pdf/views.py): its three
/// lines, and its ready texts.
class InvoicePdfEntry extends Setting {
  InvoicePdfEntry(Json now)
    : held = now['version'],
      address = '${now['address'] ?? ''}',
      phone = '${now['phone'] ?? ''}',
      email = '${now['email'] ?? ''}',
      texts = now['texts'] is List ? [for (final row in rowsOf(now['texts'])) Wording(readyText(row))] : null,
      super(Doc.invoicePdf);

  InvoicePdfEntry.kept(Json kept)
    : held = kept['held'],
      address = kept['address'] as String,
      phone = kept['phone'] as String,
      email = kept['email'] as String,
      texts = (kept['texts'] as List?)?.map((one) => Wording.kept(one as Json)).toList(),
      super.kept(Doc.invoicePdf, kept);

  /// The most the server keeps, and the longest of each (tenancy/sql/add_invoice_pdf.sql).
  static const mostTexts = 12, addressMost = 200, phoneMost = 80, emailMost = 120, titleMost = 40, bodyMost = 1000;

  /// The state that was read. The server refuses a save over another one.
  final Object? held;
  String address;
  String phone;
  String email;

  /// Null where the notes on the PDF are switched off for the company.
  final List<Wording>? texts;

  void set(void Function() change) {
    change();
    changed();
  }

  @override
  String get about => '';

  /// Those worth sending: a new one left empty is no text.
  List<Wording> get _written => [
    for (final one in texts ?? const <Wording>[])
      if (!one.blank) one,
  ];

  List<Need> get needs => [
    for (final one in _written)
      if (one.title.trim().isEmpty || one.body.trim().isEmpty)
        (text: tr('Each ready text needs a title and its wording.'), spot: one),
  ];

  @override
  Json toJson() => {
    ...super.toJson(),
    'held': held,
    'address': address,
    'phone': phone,
    'email': email,
    'texts': texts,
  };

  @override
  Json get data => {
    'version': held,
    'address': address.trim(),
    'phone': phone.trim(),
    'email': email.trim(),
    if (texts != null)
      'texts': [
        for (final one in _written)
          {'text_id': one.id, 'title': one.title.trim(), 'body': one.body.trim(), 'on_new_sales': one.always},
      ],
  };
}
