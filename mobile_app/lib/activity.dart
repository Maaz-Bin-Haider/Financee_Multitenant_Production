import 'dart:math' as math;

import 'amounts.dart';
import 'api.dart' show Json;
import 'figures.dart' show rowsOf;
import 'files.dart';
import 'language.dart';
import 'phone.dart' show Format;

/// What people did in the system (Team Activity): the words, the squares and
/// the files of the website's page (static/js/team_activity.js).

typedef Worker = ({int id, String name, bool active});

/// What the page begins with (SCREENS of mobile/screens.py).
class Crew {
  Crew(Json body)
    : company = '${body['company']} (#${body['company_id']})',
      zone = '${body['timezone']}',
      today = '${body['today']}',
      first = (body['user'] as num?)?.toInt(),
      people = [
        for (final one in rowsOf(body['users']))
          (id: units(one['id']), name: '${one['username']}', active: one['active'] == true),
      ],
      years = [for (final one in body['years'] as List) units(one)],
      steps = [for (final one in body['thresholds'] as List) units(one)];

  final String company;

  /// The one all its times are in.
  final String zone;
  final String today;

  /// Whose work is shown first: who did most lately.
  final int? first;
  final List<Worker> people;
  final List<int> years;

  /// How many actions make a day the next shade.
  final List<int> steps;
}

// ── Words ────────────────────────────────────────────────────────

const _kinds = {
  'sale': (Phrase('sale'), Phrase('sales')),
  'purchase': (Phrase('purchase'), Phrase('purchases')),
  'sale_return': (Phrase('sale return'), Phrase('sale returns')),
  'purchase_return': (Phrase('purchase return'), Phrase('purchase returns')),
  'payment': (Phrase('payment'), Phrase('payments')),
  'receipt': (Phrase('receipt'), Phrase('receipts')),
  'contra': (Phrase('contra entry'), Phrase('contra entries')),
  'draft': (Phrase('draft'), Phrase('drafts')),
  'draft_return': (Phrase('draft return'), Phrase('draft returns')),
  'party': (Phrase('party'), Phrase('parties')),
  'item': (Phrase('item'), Phrase('items')),
  'opening_stock': (Phrase('opening stock action'), Phrase('opening stock actions')),
  'opening_cash': (Phrase('opening cash action'), Phrase('opening cash actions')),
  'owner_equity': (Phrase('equity action'), Phrase('equity actions')),
  'month_close': (Phrase('period close action'), Phrase('period close actions')),
  'daily_closing': (Phrase('daily closing'), Phrase('daily closings')),
  'run': (Phrase('report run'), Phrase('report runs')),
  'export': (Phrase('download'), Phrase('downloads')),
};

/// "9 receipts".
String times(int n, String kind) => switch (_kinds[kind]) {
  (final one, final many) => '${grouped(n)} ${(n == 1 ? one : many).now}',
  null => '${grouped(n)} $kind',
};

/// "23 actions", "1 day".
String actions(int n) => '${grouped(n)} ${n == 1 ? tr('action') : tr('actions')}';
String days(int n) => counted(n, const Phrase('1 day'), const Phrase('%(n)s days'));

/// "Thu 14 Aug 2026".
String longDay(String iso) => '${weekDay(iso)} ${datedDay(iso)}';

/// "9 receipts, 8 payments": what a day's work was, the most first.
String mixOf(Json day) {
  final what = [for (final MapEntry(:key, :value) in (day['what'] as Map? ?? const {}).entries) ('$key', units(value))]
    ..sort((a, b) => a.$2 == b.$2 ? a.$1.compareTo(b.$1) : b.$2 - a.$2);
  return [for (final (kind, n) in what) times(n, kind)].join(', ');
}

/// "Today 21:14"; the whole date where no [today] is given, as in a file, which
/// is still read tomorrow.
String at(Object? moment, [String? today]) {
  if (moment is! String) return tr('Never');
  final [day, time] = moment.split('T');
  if (day == today) return tr('Today %(value0)s', {'value0': time});
  if (today != null && day == addDays(today, -1)) return tr('Yesterday %(value0)s', {'value0': time});
  return '${datedDay(day)} ${ltr(time)}';
}

const _verbs = {
  'create': Phrase('Created'),
  'update': Phrase('Edited'),
  'delete': Phrase('Deleted'),
  'cancel': Phrase('Cancelled'),
  'release': Phrase('Released'),
  'convert': Phrase('Converted'),
  'run': Phrase('Ran'),
  'export': Phrase('Downloaded'),
};

/// What the server calls a thing (activity/work.py), where the app says it
/// otherwise. The names of reports and pages are those of the app's own pages.
const _things = {
  'Sale': Phrase('Sale'),
  'Purchase': Phrase('Purchase'),
  'Sale return': Phrase('Sale Return'),
  'Purchase return': Phrase('Purchase Return'),
  'Party': Phrase('Party'),
  'Item': Phrase('Item'),
  'Draft': Phrase('Draft'),
  'Confirmed draft return': Phrase('Confirmed Draft Return'),
  'Payment': Phrase('Payment'),
  'Receipt': Phrase('Receipt'),
  'Contra': Phrase('Contra Entry'),
  'Month Close': Phrase('Month Close'),
  'Daily Closing': Phrase('Daily Closing'),
  'Signed in': Phrase('Signed in'),
  'Signed out': Phrase('Signed out'),
  'Failed sign-in': Phrase('Failed sign-in'),
};

String _thing(String name) => _things[name]?.now ?? tr(name);

final _converted = RegExp(r'^(Draft #\d+) to (Sale #\d+)$');
final _numbered = RegExp(r'^(.+) #(\d+)$');

/// "Sale #12", from what was written down.
String labelled(Json event) {
  final text = '${event['label'] ?? ''}';
  if (text.isEmpty) return '${event['action'] ?? ''}';
  return [
    for (final (n, part) in text.split(' · ').indexed)
      // "Party · update": the verb is said already, and its number is known.
      if (n == 1 && (part == 'create' || part == 'update') && event['record_id'] != null)
        ltr('#${event['record_id']}')
      else ...[
        if (n > 0) '·',
        _part(part),
      ],
  ].join(' ');
}

String _part(String part) => switch ((_converted.firstMatch(part), _numbered.firstMatch(part))) {
  (final both?, _) => tr('%(draft)s to %(sale)s', {'draft': _part(both[1]!), 'sale': _part(both[2]!)}),
  (_, final one?) => '${_thing(one[1]!)} ${ltr('#${one[2]}')}',
  _ => _thing(part),
};

/// "Edited Sale #12".
String told(Json event) {
  final verb = _verbs[event['action']];
  return verb == null ? labelled(event) : '${verb.now} ${labelled(event)}';
}

/// What a manager sees nowhere else.
enum Watch {
  delete(Phrase('Deletions'), Phrase('Deleted')),
  oldEdit(Phrase('Old documents edited'), Phrase('Edited an old document'), 'old_edit'),
  late(Phrase('Before opening time'), Phrase('Before opening time')),
  failed(Phrase('Failed sign-ins'), Phrase('Failed sign-ins'), 'failed_sign_in');

  const Watch(this.label, this.happened, [this._key]);

  final Phrase label;
  final Phrase happened;
  final String? _key;

  String get key => _key ?? name;

  static Watch? of(Json item) => values.where((one) => one.key == item['type']).firstOrNull;
}

/// What happened, and which record it was.
String happened(Json item) => Watch.of(item)?.happened.now ?? '${item['type']}';
String watched(Json item) => switch ((Watch.of(item), dayIn(item['dated']))) {
  (Watch.oldEdit, final dated?) => tr('%(value0)s (dated %(value1)s)', {
    'value0': labelled(item),
    'value1': longDay(dated),
  }),
  (Watch.failed, _) => tr('%(value0)s (%(value1)s in ten minutes)', {
    'value0': labelled(item),
    'value1': '${item['attempts']}',
  }),
  _ => labelled(item),
};

// ── Squares ──────────────────────────────────────────────────────

int _weekday(String iso) => DateTime.parse('${iso}T00:00:00Z').weekday - 1;

/// The weeks from the first day to the last, each from its Monday; a day
/// outside is null.
List<List<String?>> weeksOf(String start, String end) => [
  for (var monday = addDays(start, -_weekday(start)); monday.compareTo(end) <= 0; monday = addDays(monday, 7))
    [
      for (var n = 0; n < 7; n++)
        if (addDays(monday, n) case final day when day.compareTo(start) >= 0 && day.compareTo(end) <= 0) day else null,
    ],
];

/// Over which week the name of a month stands, as its first day there. One with
/// the next name within three weeks has no room for its own.
List<(int, String)> monthsOf(List<List<String?>> weeks) {
  final marks = <(int, String)>[];
  for (final (n, week) in weeks.indexed) {
    final first = week.nonNulls.first;
    if (marks.isEmpty || marks.last.$2.substring(0, 7) != first.substring(0, 7)) marks.add((n, first));
  }
  return [
    for (final (n, mark) in marks.indexed)
      if (n == marks.length - 1 || marks[n + 1].$1 - mark.$1 >= 3) mark,
  ];
}

/// A share of the busiest, in the same shades: an hour and a week are sums of
/// many days, and have a scale of their own.
int shade(int n, int most) => n <= 0 || most <= 0 ? 0 : math.min(4, (4 * n / most).ceil());

// ── Files ────────────────────────────────────────────────────────

List<FileOffer> _files(
  Crew crew, {
  required String file,
  required String title,
  required String context,
  required List<String> head,
  required List<List<String>> rows,
  bool wide = true,
  String? day,
}) {
  final name = file.replaceAll(RegExp(r'[^\w]+'), '_'), csv = '${name}_${day ?? crew.today}.csv';
  final pdf = '${name.replaceAll(RegExp(r'^_|_$'), '')}_${crew.today.replaceAll('-', '')}.pdf';
  return [
    FileOffer(
      format: Format.pdf,
      needs: 'pdf_export.reports',
      name: pdf,
      document: {
        'filename': pdf,
        'title': title,
        'module': 'activity',
        'context': '${crew.company} · ${crew.zone} · $context',
        'orient': wide ? 'l' : 'p',
        'head': head,
        'body': rows,
      },
    ),
    FileOffer(
      format: Format.csv,
      needs: 'excel_export',
      name: csv,
      document: {
        'filename': csv,
        'made': [
          'FinanceeReportTable',
          'cells',
          [
            [
              [tr('Company'), crew.company],
              [tr('Time zone'), crew.zone],
              head,
              ...rows,
            ],
          ],
        ],
      },
    ),
  ];
}

/// The work of one day and the sign-ins, in the order of the day.
List<FileOffer> dayFiles(Crew crew, Json answer) {
  final who = '${(answer['user'] as Map)['username']}', day = '${answer['day']}', work = rowsOf(answer['work']);
  final all = [...work, ...rowsOf(answer['sessions'])].indexed.toList()
    ..sort((a, b) => a.$2['time'] == b.$2['time'] ? a.$1 - b.$1 : '${a.$2['time']}'.compareTo('${b.$2['time']}'));
  return _files(
    crew,
    file: 'Activity of $who',
    title: tr('Activity of %(value0)s', {'value0': who}),
    context: '${longDay(day)} · ${actions(work.length)}',
    head: [tr('Time'), tr('What'), tr('Note')],
    rows: [
      for (final (_, event) in all)
        [
          '${event['time']}',
          told(event),
          event['source'] == 'backfill'
              ? tr('approximate')
              : '${event['ip'] ?? ''}'.isEmpty
              ? ''
              : tr('from %(value0)s', {'value0': '${event['ip']}'}),
        ],
    ],
    wide: false,
    day: day,
  );
}

List<FileOffer> teamFiles(Crew crew, Json answer) => _files(
  crew,
  file: 'Team Activity',
  title: tr('Team Activity'),
  context: tr('As of %(value0)s', {'value0': longDay('${answer['today']}')}),
  head: [
    tr('User'),
    tr('Last 7 days'),
    tr('Last 30 days'),
    tr('Days worked (30)'),
    tr('Last activity'),
    tr('Last sign-in'),
    tr('Status'),
  ],
  rows: [
    for (final one in rowsOf(answer['users']))
      [
        '${one['username']}',
        for (final key in const ['last7', 'last30', 'days30']) '${one[key]}',
        at(one['last_work']),
        at(one['last_sign_in']),
        [if (one['active'] != true) tr('Inactive'), if (one['idle'] == true) tr('Idle')].join(', '),
      ],
  ],
);

/// Of the [items] that are shown.
List<FileOffer> watchFiles(Crew crew, Json answer, List<Json> items) => _files(
  crew,
  file: 'Activity Watch List',
  title: tr('Activity Watch List'),
  context: tr('%(value0)s to %(value1)s', {
    'value0': longDay('${answer['from']}'),
    'value1': longDay('${answer['today']}'),
  }),
  head: [tr('When'), tr('Who'), tr('What happened'), tr('Detail'), tr('Address')],
  rows: [
    for (final one in items) [at(one['at']), '${one['username']}', happened(one), watched(one), '${one['ip'] ?? ''}'],
  ],
);
