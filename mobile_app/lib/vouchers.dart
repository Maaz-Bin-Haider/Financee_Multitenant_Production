import 'amounts.dart';
import 'amounts.dart' as amounts show amount; // a row has an amount of its own
import 'api.dart';
import 'deals.dart' show Need, Spot;
import 'figures.dart' show rowsOf;
import 'language.dart';
import 'said.dart';
import 'session.dart';
import 'typed.dart';
import 'unsaved.dart';

/// Receipts, payments and transfers: money from a party, to a party, or from
/// one to another. Several for the same party can be saved in one go, and stay
/// together until one of them gets another party or day (financee/entry_groups.py).

/// The most that are saved in one go (static/js/entry_lines.js).
const mostAmounts = 20;

/// The website's words for each of the three.
typedef _Words = ({
  Phrase day,
  Phrase from,
  Phrase save,
  Phrase saveAll,
  Phrase update,
  Phrase updateAll,
  Phrase together,
  Phrase gone,
  Phrase slip,
});

const _words = <Doc, _Words>{
  Doc.receipt: (
    day: Phrase('Receipt Date'),
    from: Phrase('Received from'),
    save: Phrase('Save Receipt'),
    saveAll: Phrase('Save %(count)s Receipts'),
    update: Phrase('Update Receipt'),
    updateAll: Phrase('Update %(count)s Receipts'),
    together: Phrase('Saved together: %(count)s receipts, total %(total)s'),
    gone: Phrase('Delete this receipt?'),
    slip: Phrase('Receipt Voucher'),
  ),
  Doc.payment: (
    day: Phrase('Payment Date'),
    from: Phrase('Paid to'),
    save: Phrase('Save Payment'),
    saveAll: Phrase('Save %(count)s Payments'),
    update: Phrase('Update Payment'),
    updateAll: Phrase('Update %(count)s Payments'),
    together: Phrase('Saved together: %(count)s payments, total %(total)s'),
    gone: Phrase('Delete this payment?'),
    slip: Phrase('Payment Voucher'),
  ),
  Doc.contra: (
    day: Phrase('Date'),
    from: Phrase('From'),
    save: Phrase('Save Transfer'),
    saveAll: Phrase('Save %(count)s Transfers'),
    update: Phrase('Update Transfer'),
    updateAll: Phrase('Update %(count)s Transfers'),
    together: Phrase('Saved together: %(count)s transfers, total %(total)s'),
    gone: Phrase('Delete this transfer?'),
    slip: Phrase('Transfer Voucher'),
  ),
};

extension Money on Doc {
  _Words get _said => _words[this]!;

  Phrase get dayWord => _said.day;

  /// What stands before the name of its party.
  Phrase get fromWord => _said.from;
  Phrase get deleteWord => _said.gone;
  Phrase get slipWord => _said.slip;

  /// The foot's button for so many amounts.
  String saveLabel(int count, {required bool change}) => count > 1
      ? tr((change ? _said.updateAll : _said.saveAll).english, {'count': count})
      : (change ? _said.update : _said.save).now;

  /// "Saved together: 3 receipts, total 292.50".
  String togetherText(Json group) =>
      tr(_said.together.english, {'count': units(group['count']), 'total': exact(amount(group['total']))});

  /// Money in, or money out; a transfer is neither.
  Tone? get tone => switch (this) {
    Doc.receipt => Tone.good,
    Doc.payment => Tone.bad,
    _ => null,
  };

  /// Where those saved together with one are asked for, and what a party owes.
  String get groupAt => '${save}group/';
  String get balanceAt => '/${save.split('/')[1]}/party-balance/';
}

/// "Al Noor Mobile", or "From HBL Bank to Cash".
String whom(List<String> names) => switch (names) {
  [final from, final to] => tr('From %(from)s to %(to)s', {'from': from, 'to': to}),
  _ => names.join(),
};

/// The website keeps a note's lines as a browser sends them.
String _read(Object? note) => '${note ?? ''}'.replaceAll('\r\n', '\n');
String _sent(String note) => note.replaceAll('\r\n', '\n').replaceAll('\n', '\r\n');

/// An amount of the database, which keeps four decimals: as [exact] has it, or
/// with as many as it has.
String savedText(Object? value) {
  final text = '${value ?? ''}'.trim();
  final part = text.contains('.') ? text.split('.').last.replaceFirst(RegExp(r'0+$'), '') : '';
  return part.length > 2 ? '${text.split('.').first}.$part' : exact(amount(value));
}

/// One amount and its note.
class AmountRow {
  AmountRow({this.entry, this.saved, this.note = ''}) : amount = saved == null ? '' : savedText(saved);

  AmountRow.kept(Json kept)
    : entry = (kept['entry'] as num?)?.toInt(),
      saved = kept['saved'] as String?,
      amount = kept['amount'] as String,
      note = kept['note'] as String;

  /// The entry it is, among several that are changed together.
  final int? entry;

  /// The amount as the server has it. Untouched it is sent as it came: it may
  /// have more decimals than are typed here.
  final String? saved;
  String amount;
  String note;

  Json toJson() => {'entry': entry, 'saved': saved, 'amount': amount, 'note': note};

  bool get _untouched => saved != null && amount == savedText(saved);

  /// Nothing typed: left out. A saved one is never blank.
  bool get blank => entry == null && amount.trim().isEmpty && note.trim().isEmpty;

  PriceProblem? get problem => _untouched ? null : priceOf(amount).problem;
  int get cents => _untouched ? amounts.amount(saved) : priceOf(amount).cents;
  String get sent => _untouched ? saved! : priceSent(cents);
}

/// A receipt, a payment or a transfer being entered or changed: one amount, or
/// several for the same party.
class MoneyEntry extends Unsaved {
  MoneyEntry(super.doc, {required this.day, this.party = ''}) : group = null, rows = [AmountRow()];

  MoneyEntry.edit(super.doc, Opened opened)
    : group = null,
      day = '${opened.document[doc.dated]}',
      party = doc.namesIn(opened.document).first,
      to = doc.to == null ? '' : doc.namesIn(opened.document).last,
      rows = [AmountRow(saved: '${opened.document[doc.amount]}', note: _read(opened.document['description']))],
      super(number: doc.numberOf(opened.document), version: opened.version);

  /// All that stand together with the one that is open.
  MoneyEntry.all(super.doc, Opened opened, Json this.group)
    : day = '${group['entry_date']}',
      party = '${group['party_name']}',
      to = '${group['to_party_name'] ?? ''}',
      rows = [
        for (final one in rowsOf(group['entries']))
          AmountRow(entry: units(one['entry_id']), saved: '${one['amount']}', note: _read(one['note'])),
      ],
      super(number: doc.numberOf(opened.document), version: opened.version);

  MoneyEntry.kept(super.doc, super.kept)
    : group = kept['group'] as Json?,
      day = kept['day'] as String,
      party = kept['party'] as String,
      to = kept['to'] as String,
      rows = [for (final row in kept['rows'] as List) AmountRow.kept(row as Json)],
      super.kept();

  /// Those that stood together when they were opened, and their version; null
  /// for a new entry and for a change of one.
  final Json? group;

  String day;

  /// By name, as the website sends it; empty until it is picked.
  String party;

  /// Who gets it, of a transfer.
  String to = '';
  final List<AmountRow> rows;

  bool get twoSided => doc.to != null;
  Iterable<AmountRow> get filled => rows.where((row) => !row.blank);
  bool get several => group != null || filled.length > 1;
  int get total => filled.fold(0, (sum, row) => sum + row.cents);

  /// The saved ones that were taken out.
  int get takenOut => group == null
      ? 0
      : rowsOf(group!['entries']).where((one) => !rows.any((row) => row.entry == units(one['entry_id']))).length;

  /// The website attaches nothing to several that are changed together.
  @override
  bool get takesFiles => number == null || !several;

  @override
  Json toJson() => {...super.toJson(), 'group': group, 'day': day, 'party': party, 'to': to, 'rows': rows};

  @override
  bool get empty => number == null && party.isEmpty && to.isEmpty && filled.isEmpty;

  @override
  String get about => [
    if (party.isNotEmpty || to.isNotEmpty) party.isNotEmpty && to.isNotEmpty ? whom([party, to]) : '$party$to',
    if (total > 0) ltr(exact(total)),
  ].join(' · ');

  void set(void Function() change) {
    change();
    changed();
  }

  AmountRow addRow() {
    final row = AmountRow();
    set(() => rows.add(row));
    return row;
  }

  /// Takes one off; gives the way back.
  void Function() removeRow(AmountRow row) {
    final at = rows.indexOf(row);
    set(() {
      rows.removeAt(at);
      if (rows.isEmpty) rows.add(AmountRow());
    });
    return () => set(() => rows.insert(at.clamp(0, rows.length), row));
  }

  List<Need> get needs => [
    if (party.isEmpty) (text: tr('Choose the party first.'), spot: Spot.party),
    if (twoSided && to.isEmpty)
      (text: tr('Choose the party first.'), spot: Spot.to)
    else if (twoSided && to == party)
      (text: tr('From and To party cannot be the same.'), spot: Spot.to),
    if (filled.isEmpty) (text: _amountNeeded, spot: rows.first),
    for (final (n, row) in rows.indexed)
      if (!row.blank && row.problem != null)
        (
          text: rows.length > 1
              ? tr('Amount %(line)s: enter an amount greater than zero.', {'line': n + 1})
              : _amountNeeded,
          spot: row,
        ),
  ];

  static String get _amountNeeded => tr('Enter an amount greater than zero, with at most two decimals.');

  /// The fields of the website's form.
  @override
  Json get data => {
    'action': 'submit',
    'current_id': number ?? '',
    if (twoSided) ...{'from_search_name': party, 'to_search_name': to} else 'search_name': party,
    doc.dated: day,
    'method': 'Cash',
    if (several) ...{
      'group_version': '${group?['version'] ?? ''}',
      'line_id': [for (final row in filled) '${row.entry ?? ''}'],
      'line_amount': [for (final row in filled) row.sent],
      'line_note': [for (final row in filled) _sent(row.note)],
    } else ...{
      'amount': filled.firstOrNull?.sent ?? '',
      'description': _sent(filled.firstOrNull?.note ?? ''),
    },
  };
}

// ── The slip ─────────────────────────────────────────────────────

typedef SlipRow = ({int number, Object? amount, String note});

/// One or several as a PDF in the website's design, for whoever paid or was
/// paid. It says nothing of their balance: a later correction would make an old
/// slip wrong.
Map<String, Object?> slip(Doc doc, List<String> names, String day, List<SlipRow> rows, SignedIn stage) {
  final sum = total(rows.map((row) => amount(row.amount)));
  return {
    'title': doc.slipWord.now,
    'module': switch (doc) {
      Doc.receipt => 'sale',
      Doc.payment => 'purchase',
      _ => 'ledger',
    },
    'filename': slipFile(doc, [for (final row in rows) row.number]),
    'context': [stage.company, if (rows.length == 1) '#${rows.single.number}', fullDay(day)].join('   ·   '),
    'summary': [
      // A box has room for one line.
      if (names case [final from, final to]) ...[
        [tr('From'), _short(from, 28)],
        [tr('To'), _short(to, 28)],
      ] else
        [doc.fromWord.now, _short(names.first, 44)],
      [rows.length > 1 ? '${tr('Total')} (${rows.length})' : tr('Amount'), printed(sum, stage.currency)],
    ],
    'head': ['#', tr('Description'), '${tr('Amount')} (${stage.currency})'],
    'body': [
      for (final row in rows)
        ['${row.number}', row.note.trim().isEmpty ? '-' : _read(row.note).trim(), _plain(amount(row.amount))],
    ],
    'columnStyles': {
      '0': {'cellWidth': 24},
      '2': {'cellWidth': 42, 'halign': 'right'},
    },
  };
}

String _plain(int cents) => '${grouped(cents ~/ 100)}.${'${cents % 100}'.padLeft(2, '0')}';

String _short(String name, int most) => name.length > most ? '${name.substring(0, most - 1).trimRight()}…' : name;

String slipFile(Doc doc, List<int> numbers) =>
    '${doc.slipWord.english.replaceAll(' ', '_')}_${numbers.first}${numbers.length > 1 ? '_to_${numbers.last}' : ''}.pdf';
