/// One day of the company: its cash, its sales and profit, what it had and owed
/// when the day ended, and the cash somebody counted. Every figure and every
/// rule is the server's (daily_closing/views.py), and what a person may not see
/// is not in its answer. The PDF and the list are made by the website's own
/// script (static/js/daily_closing.js), so they are the same from both.
library;

import 'activity.dart' show at;
import 'amounts.dart';
import 'api.dart';
import 'figures.dart' show rowsOf;
import 'files.dart';
import 'language.dart';
import 'phone.dart' show Format;
import 'said.dart';
import 'shelf.dart';

const closeDay = '/daily-closing/api/close/';

/// The longest note the website takes (NOTE_LENGTH in daily_closing/views.py).
const noteLength = 300;

/// The two questions, as the server is asked them.
Reading closingOf(String day) => reading('/daily-closing/api/day/', query: {'date': day});
Reading closingsOf(String day) => reading('/daily-closing/api/days/', query: {'date': '${day.substring(0, 7)}-01'});

/// One line of the report. [cents] is null for one that is only said.
typedef ClosingLine = ({String name, int? cents, bool under, bool sum, Tone? tone});
typedef ClosingPart = ({String key, String title, List<ClosingLine> lines});

/// What was counted against what should be there: how it is said, its size and
/// its tone.
({String name, int cents, Tone tone}) gapOf(int hundredths) => switch (hundredths) {
  0 => (name: tr('The cash is right'), cents: 0, tone: Tone.good),
  < 0 => (name: tr('Cash short'), cents: -hundredths, tone: Tone.bad),
  _ => (name: tr('Cash extra'), cents: hundredths, tone: Tone.warn),
};

String gapText(int hundredths) {
  final gap = gapOf(hundredths);
  return gap.cents == 0 ? gap.name : '${gap.name}: ${ltr(exact(gap.cents))}';
}

/// "29 Dec 2026 17:07", by the server's clock.
String _moment(Object? text) => switch ('${text ?? ''}') {
  final whole when whole.length >= 16 => at(whole.substring(0, 16)),
  _ => '',
};

String _closedBy(Json closing) => switch ('${closing['by'] ?? ''}') {
  '' => tr('Closed'),
  final name => tr('Closed by %(name)s', {'name': name}),
};
String _by(Json closing) => [_closedBy(closing), _moment(closing['at'])].where((part) => part.isNotEmpty).join(' · ');

const _came = {
  'sales': Phrase('Cash sales'),
  'customers': Phrase('Received from customers'),
  'vendors': Phrase('Received from vendors'),
  'expenses': Phrase('Expenses given back'),
  'banks': Phrase('Taken out of the bank'),
  'owner': Phrase('Put in by the owner'),
  'purchase_returns': Phrase('Given back by vendors'),
  'opening': Phrase('Opening cash'),
};
const _went = {
  'vendors': Phrase('Paid to vendors'),
  'customers': Phrase('Paid to customers'),
  'expenses': Phrase('Expenses'),
  'purchases': Phrase('Cash purchases'),
  'banks': Phrase('Put into the bank'),
  'owner': Phrase('Taken by the owner'),
  'sale_returns': Phrase('Given back for returns'),
  'opening': Phrase('Opening cash'),
};
const _kinds = {
  'sale': Phrase('Sale'),
  'sale_return': Phrase('Sale Return'),
  'purchase': Phrase('Purchase'),
  'purchase_return': Phrase('Purchase Return'),
  'receipt': Phrase('Receipt'),
  'payment': Phrase('Payment'),
  'contra': Phrase('Contra Entry'),
  'opening_stock': Phrase('Opening Stock'),
  'opening_cash': Phrase('Opening Cash'),
  'owner_equity': Phrase('Owner Equity'),
};
const _changes = {
  'added': Phrase('Added later'),
  'changed': Phrase('Changed'),
  'deleted': Phrase('Taken off this day'),
};
const _figures = {
  'opening': Phrase('Cash in the morning'),
  'expected': Phrase('Cash should be'),
  'sales': Phrase('Net sales'),
  'cost': Phrase('Cost of the goods sold'),
  'expenses': Phrase('Expenses'),
  'profit': Phrase('Profit of the day'),
};
const _had = {
  'banks': Phrase('In the banks'),
  'customers': Phrase('Customers owe you'),
  'vendors': Phrase('You owe vendors'),
  'stock': Phrase('Stock at cost'),
};

/// An entry of the day that was saved, changed or deleted after it was closed.
extension type const LateEntry(Json row) {
  String get kind => '${row['kind'] ?? ''}';
  int get number => units(row['number']);
  String get party => '${row['party'] ?? ''}';

  /// "Sale 12", or what is written on an entry that is no document.
  String get name => switch (_kinds[kind]) {
    final kind? => '${kind.now} ${ltr('$number')}',
    null => switch ('${row['what'] ?? ''}') {
      '' => tr('Other entry'),
      final what => what,
    },
  };
  String get change => _changes['${row['change']}']?.now ?? '';

  /// Whether the server says that this person may open it.
  bool get opens => '${row['url'] ?? ''}'.isNotEmpty;

  /// What it was at the closing and what it is now; null where it was not, or
  /// is not any more.
  int? get before => row['before'] == null ? null : amount(row['before']);
  int? get now => row['now'] == null ? null : amount(row['now']);
}

/// An earlier count of a day that was counted again.
typedef Count = ({String who, String about, int counted, int difference});

class Closing {
  const Closing._(this.body, this.ticket);

  static Closing? of(Answer answer) => switch (answer) {
    Answer(code: 200, :final body) when body['cash'] is Map && body['sales'] is Map => Closing._(body, answer.ticket),
    _ => null,
  };

  final Json body;
  final String? ticket;

  Json get _cash => body['cash'] as Json;
  Json get _sales => body['sales'] as Json;
  Json? get _profit => body['profit'] as Json?;
  Json? get _closing => body['closing'] as Json?;

  String get day => '${body['date']}';
  bool get mayClose => body['may_close'] == true;
  bool get closed => _closing != null;

  /// Something of it is not what it was when it was closed.
  bool get differs => const {'changed', 'earlier'}.contains(body['state']);

  int get expected => amount(_cash['expected']);

  /// As the server wrote it, which is told it again when the day is closed.
  Object? get expectedSent => _cash['expected'];

  /// How the day stands, in a sentence or two.
  Said get standing {
    final by = closed ? _by(_closing!) : '';
    String said(List<String> lines) => lines.where((line) => line.isNotEmpty).join('\n');
    final late = changes.length;
    return switch (body['state']) {
      'closed' => (text: by, tone: Tone.good),
      'changed' => (
        text: said([
          tr('Changed after closing'),
          late == 1
              ? tr('One entry of this day was saved, changed or deleted after it was closed.')
              : tr('%(count)s entries of this day were saved, changed or deleted after it was closed.', {
                  'count': late,
                }),
          by,
        ]),
        tone: Tone.warn,
      ),
      'earlier' => (
        text: said([
          tr('The cash in the morning has changed since this day was closed'),
          tr('An entry of an earlier day was saved, changed or deleted.'),
          by,
        ]),
        tone: Tone.plain,
      ),
      _ => (text: tr('This day is not closed yet'), tone: Tone.plain),
    };
  }

  /// The day at a glance, and the tones of those that have one.
  List<(String, String)> get sums => [
    (tr('Net sales'), ltr(exact(amount(_sales['net'])))),
    if (_profit case final profit?) (tr('Profit of the day'), ltr(exact(amount(profit['profit'])))),
    (tr('Cash should be'), ltr(exact(expected))),
    if (_closing case final closing?)
      switch (gapOf(amount(closing['difference_now']))) {
        (:final name, cents: 0, tone: _) => (name, ltr(exact(amount(closing['counted'])))),
        (:final name, :final cents, tone: _) => (name, ltr(exact(cents))),
      }
    else
      (tr('Counted cash'), tr('Not counted yet')),
  ];
  Map<String, Tone?> get tones => {
    if (_closing case final closing?)
      if (gapOf(amount(closing['difference_now'])) case final gap) gap.name: gap.tone,
  };

  List<ClosingPart> get parts => [
    (
      key: 'cash',
      title: tr('Cash drawer'),
      lines: [
        _line(tr('Cash in the morning'), amount(_cash['opening'])),
        _line(tr('Money in'), amount(_cash['total_in']), sum: true),
        for (final one in rowsOf(_cash['in']))
          _line((_came[one['kind']] ?? const Phrase('Other')).now, amount(one['amount']), under: true),
        _line(tr('Money out'), -amount(_cash['total_out']), sum: true),
        for (final one in rowsOf(_cash['out']))
          _line((_went[one['kind']] ?? const Phrase('Other')).now, -amount(one['amount']), under: true),
        _line(tr('Cash should be'), expected, sum: true),
        if (_closing case final closing?) ...[
          _line(tr('Counted cash'), amount(closing['counted'])),
          if (gapOf(amount(closing['difference_now'])) case final gap)
            _line(gap.name, gap.cents == 0 ? null : gap.cents, sum: true, tone: gap.tone),
          if (closing['note'] case final String note when note.isNotEmpty) _line('${tr('Note')}: $note', null),
        ],
      ],
    ),
    (
      key: 'sales',
      title: _profit == null ? tr('Sales') : tr('Sales and profit'),
      lines: [
        _line(tr('Cash sales'), amount(_sales['cash'])),
        if (amount(_sales['into_bank']) != 0)
          _line(tr('Of this, paid into the bank'), amount(_sales['into_bank']), under: true),
        _line(tr('Credit sales'), amount(_sales['credit'])),
        _line(tr('Returns'), -amount(_sales['returns'])),
        _line(tr('Net sales'), amount(_sales['net']), sum: true),
        if (_profit case final profit?) ...[
          _line(tr('Cost of the goods sold'), -amount(profit['cost'])),
          _line(tr('Expenses'), -amount(profit['expenses'])),
          _line(tr('Profit of the day'), amount(profit['profit']), sum: true),
        ],
      ],
    ),
    if (body['balances'] case final Map<String, dynamic> has when has.isNotEmpty)
      (
        key: 'balances',
        title: tr('At the end of the day'),
        lines: [
          for (final MapEntry(:key, :value) in _had.entries)
            if (has.containsKey(key)) _line(value.now, amount(has[key])),
        ],
      ),
  ];

  static ClosingLine _line(String name, int? cents, {bool under = false, bool sum = false, Tone? tone}) =>
      (name: name, cents: cents, under: under, sum: sum, tone: tone);

  List<LateEntry> get changes => [for (final row in rowsOf(body['changes'])) LateEntry(row)];

  /// The figures that are not those of the closing any more.
  List<({String name, int before, int now})> get moved => [
    for (final one in rowsOf(body['moved']))
      if (_figures[one['figure']] case final name?)
        (name: name.now, before: amount(one['before']), now: amount(one['now'])),
    if (_closing case final closing? when amount(closing['difference']) != amount(closing['difference_now']))
      (name: tr('Short or extra'), before: amount(closing['difference']), now: amount(closing['difference_now'])),
  ];

  List<Count> get earlier => [
    for (final one in rowsOf(body['earlier_counts']))
      (
        who: _closedBy(one),
        about: [_moment(one['at']), '${one['note'] ?? ''}'].where((part) => part.isNotEmpty).join('\n'),
        counted: amount(one['counted']),
        difference: amount(one['difference']),
      ),
  ];

  /// As the website's page makes them, by its own script.
  List<FileOffer> files(String company) => [
    FileOffer(
      format: Format.pdf,
      needs: 'pdf_export.reports',
      name: 'daily_closing_$day.pdf',
      scripts: 'closing',
      document: {
        'filename': 'daily_closing_$day.pdf',
        'drawn': [
          'FinanceeDailyClosing',
          'file',
          [body, company],
        ],
      },
    ),
    FileOffer(
      format: Format.csv,
      needs: 'excel_export',
      name: 'daily_closing_$day.csv',
      scripts: 'closing',
      document: {
        'filename': 'daily_closing_$day.csv',
        'made': [
          'FinanceeDailyClosing',
          'list',
          [body],
        ],
      },
    ),
  ];
}

/// One day of a month, in the list under the report.
extension type const ClosedDay(Json row) {
  String get day => '${row['date']}';
  int get expected => amount(row['expected']);
  bool get counted => row['at'] != null;
  int get difference => amount(row['difference']);

  /// How it stands, and its tone. Who closed it stands on the day itself.
  Said get state => switch (row['state']) {
    'closed' => (text: _closedBy(row), tone: Tone.good),
    'changed' => (text: tr('Changed after closing'), tone: Tone.warn),
    'earlier' => (text: tr('Morning cash changed'), tone: Tone.plain),
    _ => (text: tr('Not closed'), tone: Tone.plain),
  };
}

/// The days of a month that have entries or were counted, the latest first.
List<ClosedDay>? closedDays(Answer answer) => answer.code == 200 && answer.body['days'] is List
    ? [for (final row in rowsOf(answer.body['days'])) ClosedDay(row)]
    : null;
