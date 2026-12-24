import 'dart:math' as math;

import 'package:material_ui/material_ui.dart';

import '../activity.dart';
import '../amounts.dart';
import '../api.dart' show Json;
import '../desk.dart';
import '../figures.dart' show rowsOf;
import '../language.dart';
import '../unsaved.dart' show Doc;
import 'asking.dart';
import 'entry_parts.dart' show ChoiceBox;
import 'files.dart';
import 'masters.dart' show NumberedMaster;
import 'motion.dart';
import 'parts.dart';
import 'places.dart';

/// How busy a square is: the website's greens (static/css/team_activity.css).
extension Greens on ColorScheme {
  List<Color> get greens => brightness == Brightness.dark
      ? const [Color(0xFF1F2A3A), Color(0xFF0E4429), Color(0xFF006D32), Color(0xFF26A641), Color(0xFF39D353)]
      : const [Color(0xFFEBEDF0), Color(0xFF9BE9A8), Color(0xFF40C463), Color(0xFF30A14E), Color(0xFF216E39)];
}

/// Opens the record of something that was done, where the server says the person
/// may see it; null where there is none.
VoidCallback? _record(BuildContext context, Desk desk, Json event) {
  final kind = '${event['kind'] ?? ''}', doc = Doc.of(kind), number = units(event['record_id']);
  if ('${event['href'] ?? ''}'.isEmpty) return null;
  if (doc == null || doc.single) {
    final place = Place.of(kind);
    return place == null || !place.shownTo(desk.stage) ? null : () => openPlace(context, desk, place);
  }
  if (!desk.maySee(doc) || number == 0) return null;
  return () => doc == Doc.party || doc == Doc.item
      ? openPage(context, NumberedMaster(desk: desk, doc: doc, number: number))
      : openDocument(context, desk, doc, number);
}

/// What the people of the company did, and when.
class ActivityPage extends StatefulWidget {
  const ActivityPage({super.key, required this.desk});

  final Desk desk;

  @override
  State<ActivityPage> createState() => _ActivityPageState();
}

class _ActivityPageState extends State<ActivityPage> with Asking {
  @override
  Desk get desk => widget.desk;

  Crew? _crew;
  int? _user;

  /// Null for the last twelve months.
  int? _year;

  /// Another one asks every part of the page again.
  int _turn = 0;

  @override
  void initState() {
    super.initState();
    load();
  }

  @override
  void load() {
    hear((until) => desk.session.ask('/mobile/api/screen/team_activity/', until: until), (answer) {
      if (!answer.done || answer.body['users'] is! List) return false;
      final crew = _crew = Crew(answer.body);
      if (crew.people.every((one) => one.id != _user)) _user = crew.first;
      return true;
    });
  }

  Future<void> _again() async {
    setState(() => _turn++);
    load();
  }

  void _choose(int user) {
    setState(() => _user = user);
    toTop(context);
  }

  @override
  Widget build(BuildContext context) {
    final crew = _crew, user = _user;
    return Scaffold(
      appBar: AppBar(title: Text(Place.activity.label.now)),
      body: PageBody(
        refresh: _again,
        children: [
          if (why case final why?) Retry(load, text: why.isEmpty ? null : why),
          if (asking && crew == null) const Waiting(),
          if (crew != null) ...[
            _Who(crew.people, user, (one) => setState(() => _user = one)),
            Choices<int?>(
              [null, ...crew.years],
              now: _year,
              inset: 0,
              label: (year) => year == null ? tr('Last 12 months') : '$year',
              choose: (year) => setState(() => _year = year),
            ),
            if (user != null) _Person(desk: desk, crew: crew, user: user, year: _year, turn: _turn),
            _Team(desk: desk, crew: crew, turn: _turn, choose: _choose),
            _WatchList(desk: desk, crew: crew, turn: _turn),
            Text(
              [
                ltr(crew.zone),
                tr('· Work actions and sessions are shown separately.').replaceFirst('· ', ''),
              ].join(' · '),
              style: Theme.of(context).textTheme.bodySmall,
            ),
          ],
        ],
      ),
    );
  }
}

class _Who extends StatelessWidget {
  const _Who(this.people, this.now, this.choose);

  final List<Worker> people;
  final int? now;
  final ValueChanged<int> choose;

  @override
  Widget build(BuildContext context) => ChoiceBox(
    tr('User'),
    child: DropdownButtonFormField<int>(
      key: ValueKey((now, people.length)),
      initialValue: now,
      isExpanded: true,
      menuMaxHeight: 420,
      decoration: const InputDecoration(prefixIcon: Icon(Icons.person_outline)),
      items: [
        for (final one in people)
          DropdownMenuItem(
            value: one.id,
            child: Text(
              one.active ? one.name : '${apart(one.name)} (${tr('Inactive')})',
              overflow: TextOverflow.ellipsis,
            ),
          ),
      ],
      onChanged: (id) => choose(id!),
    ),
  );
}

/// The parts of the page that ask for themselves: again when what they are
/// about changes, and then nothing of the last one stays.
mixin _Part<W extends StatefulWidget> on Asking<W> {
  Json? found;
  String? ticket;

  /// What the question is about.
  Object get subject;

  /// The turn of the page this one was last asked in.
  int get turn;
  String get address;
  Map<String, String> get asked;

  Object? _subject;
  int _turn = 0;

  @override
  void initState() {
    super.initState();
    load();
  }

  @override
  void didUpdateWidget(W old) {
    super.didUpdateWidget(old);
    if (_subject == subject && _turn == turn) return;
    if (_subject != subject) found = null;
    load();
  }

  @override
  void load() {
    _subject = subject;
    _turn = turn;
    hear((until) => desk.session.ask(address, query: asked, until: until), (answer) {
      if (answer.code != 200 ||
          answer.body['error'] != null ||
          answer.body['today'] == null && answer.body['day'] == null) {
        return false;
      }
      found = answer.body;
      ticket = answer.ticket;
      heard(answer.body);
      return true;
    });
  }

  void heard(Json body) {}

  /// What stands where there is nothing to show yet.
  List<Widget> get waiting => [
    if (why case final why?)
      Padding(
        padding: const EdgeInsets.all(12),
        child: Retry(load, text: why.isEmpty ? null : why),
      )
    else if (found == null)
      const Waiting(),
  ];
}

/// One person's year.
class _Person extends StatefulWidget {
  const _Person({required this.desk, required this.crew, required this.user, required this.year, required this.turn});

  final Desk desk;
  final Crew crew;
  final int user;
  final int? year;
  final int turn;

  @override
  State<_Person> createState() => _PersonState();
}

class _PersonState extends State<_Person> with Asking, _Part {
  @override
  Desk get desk => widget.desk;
  @override
  Object get subject => (widget.user, widget.year);
  @override
  int get turn => widget.turn;
  @override
  String get address => '/activity/api/year/';
  @override
  Map<String, String> get asked => {'user': '${widget.user}', 'year': '${widget.year ?? ''}'};

  Map<String, Json> _days = const {};
  List<List<String?>> _weeks = const [];
  String _day = '';

  @override
  void heard(Json body) {
    final days = rowsOf(body['days']), start = '${body['start']}', end = '${body['end']}';
    _days = {for (final one in days) '${one['day']}': one};
    _weeks = weeksOf(start, end);
    // The last day with work, unless another one is being looked at.
    if (_day.compareTo(start) < 0 || _day.compareTo(end) > 0) {
      _day =
          [
            for (final one in days)
              if (units(one['work']) > 0) '${one['day']}',
          ].lastOrNull ??
          end;
    }
  }

  @override
  void didUpdateWidget(_Person old) {
    if (old.user != widget.user || old.year != widget.year) _day = '';
    super.didUpdateWidget(old);
  }

  @override
  Widget build(BuildContext context) {
    final body = found;
    if (body == null) return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: waiting);
    final sum = body['summary'] as Json, today = '${body['today']}', start = '${body['start']}', end = '${body['end']}';
    final mix = rowsOf(body['mix']), quiet = Theme.of(context).textTheme.bodySmall;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      spacing: 16,
      children: [
        if (why != null) ...waiting,
        Sums(leads: false, [
          (tr('Actions'), grouped(units(sum['actions']))),
          (tr('Active days'), grouped(units(sum['active_days']))),
          (tr('Current streak'), days(units(sum['current_streak']))),
          (tr('Longest streak'), days(units(sum['longest_streak']))),
          (tr('Per active day'), ltr('${sum['per_active_day']}')),
          (tr('Last activity'), at(sum['last_work'], today)),
          (tr('Last sign-in'), at(sum['last_sign_in'], today)),
        ], title: tr('%(value0)s to %(value1)s', {'value0': longDay(start), 'value1': longDay(end)})),
        Section(
          title: tr('Activity by day'),
          icon: Icons.grid_on,
          children: [
            Padding(
              padding: const EdgeInsets.all(12),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                spacing: 10,
                children: [
                  _YearOfDays(
                    // From the newest week again for another person or year.
                    key: ValueKey(subject),
                    weeks: _weeks,
                    days: _days,
                    now: _day,
                    choose: (day) => setState(() => _day = day),
                  ),
                  _Scale(widget.crew.steps),
                  if (units(sum['approximate']) > 0 || sum['approximate'] == true)
                    Text(
                      tr('Days before this log began come from the old Entry By data and are approximate.'),
                      style: quiet,
                    ),
                ],
              ),
            ),
          ],
        ),
        _Day(
          desk: desk,
          crew: widget.crew,
          user: widget.user,
          day: _day,
          known: _days[_day],
          turn: turn,
          before: _day.compareTo(start) > 0 ? () => setState(() => _day = addDays(_day, -1)) : null,
          after: _day.compareTo(end) < 0 ? () => setState(() => _day = addDays(_day, 1)) : null,
        ),
        _Mix(mix),
        if (mix.isNotEmpty) _Hours(key: ValueKey((subject, 'hours')), body['hours'] as List),
      ],
    );
  }
}

/// What a square's shade means.
class _Scale extends StatelessWidget {
  const _Scale(this.steps);

  final List<int> steps;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context), greens = theme.colorScheme.greens;
    // Each on its own: the row of them runs the way the squares do.
    final spans = [
      for (final (n, step) in steps.indexed) ltr(n + 1 < steps.length ? '$step–${steps[n + 1] - 1}' : '$step+'),
    ].join(' · ');
    return DefaultTextStyle(
      style: theme.textTheme.bodySmall!.copyWith(color: theme.colorScheme.onSurfaceVariant),
      child: Wrap(
        spacing: 12,
        runSpacing: 4,
        crossAxisAlignment: WrapCrossAlignment.center,
        children: [
          Row(
            mainAxisSize: MainAxisSize.min,
            spacing: 3,
            children: [
              Text(tr('Less')),
              const SizedBox(width: 2),
              for (final green in greens) _Square(green),
              const SizedBox(width: 2),
              Text(tr('More')),
            ],
          ),
          Text('$spans ${tr('actions')}'),
        ],
      ),
    );
  }
}

class _Square extends StatelessWidget {
  const _Square(this.green);

  final Color green;

  @override
  Widget build(BuildContext context) => SizedBox.square(
    dimension: 12,
    child: DecoratedBox(
      decoration: BoxDecoration(color: green, borderRadius: BorderRadius.circular(2)),
    ),
  );
}

/// A square for each day, a column for each week, the newest in view.
class _YearOfDays extends StatelessWidget {
  const _YearOfDays({super.key, required this.weeks, required this.days, required this.now, required this.choose});

  final List<List<String?>> weeks;
  final Map<String, Json> days;
  final String now;
  final ValueChanged<String> choose;

  static const _step = 20.0, _side = 17.0, _top = 20.0;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context), colours = theme.colorScheme;
    final words = theme.textTheme.bodySmall!.copyWith(color: colours.onSurfaceVariant, fontSize: 11);
    final wide = weeks.length * _step, rtl = language.rtl, monday = weeks.last;
    // The names of the seven days, from any week that has them.
    String name(int n) => weekDay(addDays(monday.nonNulls.first, n - monday.indexWhere((day) => day != null)));
    void tapped(Offset where) {
      final week = ((rtl ? wide - where.dx : where.dx) / _step).floor(), day = ((where.dy - _top) / _step).floor();
      if (week < 0 || week >= weeks.length || day < 0 || day > 6) return;
      if (weeks[week][day] case final day?) choose(day);
    }

    return MediaQuery.withClampedTextScaling(
      maxScaleFactor: 1.3,
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        spacing: 6,
        children: [
          ExcludeSemantics(
            child: Padding(
              padding: const EdgeInsets.only(top: _top),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  for (var n = 0; n < 7; n++)
                    SizedBox(
                      height: _step,
                      child: n.isOdd ? null : Text(name(n), style: words.copyWith(height: 1.4)),
                    ),
                ],
              ),
            ),
          ),
          Expanded(
            child: Semantics(
              image: true,
              label: tr('Activity by day'),
              child: SingleChildScrollView(
                scrollDirection: Axis.horizontal,
                reverse: true,
                child: GestureDetector(
                  behavior: HitTestBehavior.opaque,
                  excludeFromSemantics: true,
                  onTapUp: (at) => tapped(at.localPosition),
                  child: CustomPaint(
                    size: Size(wide, _top + 7 * _step),
                    painter: _Squares(
                      columns: [
                        for (final week in weeks)
                          [for (final day in week) day == null ? null : units(days[day]?['level'])],
                      ],
                      heads: [for (final (week, day) in monthsOf(weeks)) (week, shortMonth(day))],
                      picked: switch (weeks.indexWhere((week) => week.contains(now))) {
                        -1 => null,
                        final week => (week, weeks[week].indexOf(now)),
                      },
                      step: _step,
                      side: _side,
                      top: _top,
                      greens: colours.greens,
                      ring: colours.onSurface,
                      words: words,
                      rtl: rtl,
                      scaler: MediaQuery.textScalerOf(context).clamp(maxScaleFactor: 1.3),
                    ),
                  ),
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }
}

/// Squares in columns, with a word over some of them.
class _Squares extends CustomPainter {
  _Squares({
    required this.columns,
    required this.heads,
    required this.picked,
    required this.step,
    required this.side,
    required this.top,
    required this.greens,
    required this.ring,
    required this.words,
    required this.rtl,
    required this.scaler,
  });

  /// The shade of each square; null where there is none.
  final List<List<int?>> columns;
  final List<(int, String)> heads;

  /// Its column and its row.
  final (int, int)? picked;

  /// From one square to the next, and the size of one.
  final double step;
  final double side;

  /// The room for the words.
  final double top;
  final List<Color> greens;
  final Color ring;
  final TextStyle words;
  final bool rtl;
  final TextScaler scaler;

  @override
  void paint(Canvas canvas, Size size) {
    double from(double x, double width) => rtl ? size.width - x - width : x;
    final round = Radius.circular(math.min(3, side / 4));
    RRect square(int column, int row) =>
        RRect.fromRectAndRadius(Rect.fromLTWH(from(column * step, side), top + row * step, side, side), round);
    for (final (n, column) in columns.indexed) {
      for (final (row, level) in column.indexed) {
        if (level != null) canvas.drawRRect(square(n, row), Paint()..color = greens[level.clamp(0, 4)]);
      }
    }
    if (picked case (final column, final row)) {
      canvas.drawRRect(
        square(column, row).inflate(.5),
        Paint()
          ..style = PaintingStyle.stroke
          ..strokeWidth = 2
          ..color = ring,
      );
    }
    for (final (column, word) in heads) {
      final text = TextPainter(
        text: TextSpan(text: word, style: words),
        textDirection: rtl ? TextDirection.rtl : TextDirection.ltr,
        textScaler: scaler,
      )..layout();
      final x = math.min(column * step, size.width - text.width);
      text.paint(canvas, Offset(from(x, text.width), 0));
    }
  }

  @override
  bool shouldRepaint(_Squares old) => true;
}

IconData _iconOf(Json event) => switch (event['action']) {
  'create' => Icons.add_circle_outline,
  'update' => Icons.edit_outlined,
  'delete' => Icons.delete_outline,
  'cancel' => Icons.cancel_outlined,
  'release' => Icons.lock_open_outlined,
  'convert' => Icons.task_alt,
  'run' => Icons.bar_chart,
  'export' => Icons.download_outlined,
  'sign_in' => Icons.login,
  'sign_out' => Icons.logout,
  'sign_in_failed' => Icons.gpp_bad_outlined,
  _ => Icons.circle_outlined,
};

/// So many lines are shown before the rest is asked for.
const _first = 10;

/// What one person did on one day.
class _Day extends StatefulWidget {
  const _Day({
    required this.desk,
    required this.crew,
    required this.user,
    required this.day,
    required this.known,
    required this.turn,
    required this.before,
    required this.after,
  });

  final Desk desk;
  final Crew crew;
  final int user;
  final String day;

  /// What the year says of it.
  final Json? known;
  final int turn;

  /// To the day before it and after it.
  final VoidCallback? before;
  final VoidCallback? after;

  @override
  State<_Day> createState() => _DayState();
}

class _DayState extends State<_Day> with Asking, _Part {
  @override
  Desk get desk => widget.desk;
  @override
  Object get subject => (widget.user, widget.day);
  @override
  int get turn => widget.turn;
  @override
  String get address => '/activity/api/day/';
  @override
  Map<String, String> get asked => {'user': '${widget.user}', 'date': widget.day};

  /// The lists that are shown in full: what lies below a long one stays near.
  final _full = <String>{};

  @override
  void didUpdateWidget(_Day old) {
    if (old.day != widget.day || old.user != widget.user) _full.clear();
    super.didUpdateWidget(old);
  }

  List<Widget> _list(String name, List<Json> events, int first) => [
    for (final event in _full.contains(name) ? events : events.take(first)) _event(event),
    if (!_full.contains(name) && events.length > first)
      MoreLine(tr('Show all %(n)s', {'n': grouped(events.length)}), () => setState(() => _full.add(name)), down: true),
  ];

  @override
  Widget build(BuildContext context) {
    final body = found, work = rowsOf(body?['work']), sessions = rowsOf(body?['sessions']);
    final theme = Theme.of(context),
        quiet = theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.onSurfaceVariant);
    final mix = widget.known == null ? '' : mixOf(widget.known!), n = units(widget.known?['work']);
    Widget note(String text) => Padding(
      padding: const EdgeInsets.fromLTRB(16, 0, 16, 10),
      child: Text(text, style: quiet),
    );
    return Section(
      title: tr('The day'),
      icon: Icons.today_outlined,
      // As high without the button: the arrows under it stay where the finger is.
      end: SizedBox(
        height: 48,
        child: body == null || work.isEmpty && sessions.isEmpty
            ? null
            : FilesButton(desk, title: longDay(widget.day), ticket: ticket, files: dayFiles(widget.crew, body)),
      ),
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(4, 6, 4, 6),
          child: Row(
            children: [
              IconButton(onPressed: widget.before, tooltip: tr('The day before'), icon: const Pic(Icons.chevron_left)),
              Expanded(
                child: Semantics(
                  liveRegion: true,
                  child: Column(
                    children: [
                      Text(longDay(widget.day), textAlign: TextAlign.center, style: theme.textTheme.titleMedium),
                      Text(
                        [
                          actions(n),
                          if (body?['first'] case final String first)
                            tr('%(value0)s to %(value1)s', {'value0': first, 'value1': '${body?['last']}'}),
                        ].join(' · '),
                        textAlign: TextAlign.center,
                        style: quiet,
                      ),
                    ],
                  ),
                ),
              ),
              IconButton(onPressed: widget.after, tooltip: tr('The day after'), icon: const Pic(Icons.chevron_right)),
            ],
          ),
        ),
        if (mix.isNotEmpty) note(mix),
        ...waiting,
        if (body != null) ...[
          if (body['truncated'] == true) note(tr('Showing the first 1,000 events for this day.')),
          if (body['approximate'] == true)
            note(
              tr(
                "Approximate: from the old Entry By data. An edit used to move a document's author and time, and "
                'deletes were not kept.',
              ),
            ),
          if (work.isEmpty && sessions.isEmpty)
            Nothing(tr('Nothing recorded on this day.'), icon: Icons.event_busy_outlined),
          ..._list('work', work, _first),
          if (sessions.isNotEmpty) ...[
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 12, 16, 2),
              child: Semantics(
                header: true,
                child: Align(
                  alignment: AlignmentDirectional.centerStart,
                  child: Text(tr('Sign-ins'), style: theme.textTheme.titleSmall),
                ),
              ),
            ),
            ..._list('sessions', sessions, 3),
          ],
        ],
      ],
    );
  }

  Widget _event(Json event) => Line(
    told(event),
    icon: _iconOf(event),
    iconTone: switch (event['action']) {
      'delete' || 'sign_in_failed' => Tone.bad,
      'create' || 'convert' => Tone.good,
      _ => null,
    },
    about: [
      '${event['ip'] ?? ''}',
      if (event['source'] == 'backfill') tr('approximate'),
    ].where((one) => one.isNotEmpty).map(apart).join(' · '),
    figure: ltr('${event['time']}'),
    tap: _record(context, desk, event),
  );
}

/// What the work was, each kind beside the one there was most of.
class _Mix extends StatelessWidget {
  const _Mix(this.rows);

  final List<Json> rows;

  @override
  Widget build(BuildContext context) {
    final sum = total(rows.map((row) => units(row['n'])));
    return Section(
      title: tr('What the work was'),
      icon: Icons.donut_small_outlined,
      children: [
        if (rows.isEmpty) Nothing(tr('No work in this period.'), icon: Icons.hourglass_empty),
        for (final row in rows)
          Line(
            times(units(row['n']), '${row['what']}'),
            icon: switch ('${row['what']}') {
              'run' => Icons.bar_chart,
              'export' => Icons.download_outlined,
              final kind => Place.of(kind)?.icon ?? Icons.description_outlined,
            },
            figure: ltr('${(100 * units(row['n']) / sum).round()}%'),
            meter: Meter(units(row['n']) / units(rows.first['n']), Theme.of(context).colorScheme.greens[3], height: 6),
          ),
      ],
    );
  }
}

/// The hours of the week, the busiest told first.
class _Hours extends StatefulWidget {
  const _Hours(this.hours, {super.key});

  /// [weekday from Monday, hour, actions]
  final List<Object?> hours;

  @override
  State<_Hours> createState() => _HoursState();
}

class _HoursState extends State<_Hours> {
  (int, int)? _picked;

  static const _labels = 34.0, _top = 18.0;

  /// The name of a day of the week, from Monday.
  static String _name(int day) => weekDay(addDays('2024-01-01', day));

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context), colours = theme.colorScheme, rtl = language.rtl;
    final cells = {for (final one in widget.hours.cast<List<Object?>>()) (units(one[0]), units(one[1])): units(one[2])};
    final most = cells.values.fold(0, math.max);
    final (day, hour) =
        _picked ?? cells.entries.firstWhere((one) => one.value == most, orElse: () => const MapEntry((0, 0), 0)).key;
    final words = theme.textTheme.bodySmall!.copyWith(color: colours.onSurfaceVariant, fontSize: 11);
    final said = '${_name(day)} ${ltr('${'$hour'.padLeft(2, '0')}:00')} · ${actions(cells[(day, hour)] ?? 0)}';
    return Section(
      title: tr('When it was done'),
      icon: Icons.schedule,
      children: [
        Padding(
          padding: const EdgeInsets.all(12),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            spacing: 10,
            children: [
              Text(said, style: theme.textTheme.titleMedium),
              LayoutBuilder(
                builder: (context, box) {
                  final step = (box.maxWidth - _labels) / 24, wide = 24 * step;
                  return Semantics(
                    image: true,
                    label: tr('When it was done'),
                    child: Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        SizedBox(
                          width: _labels,
                          child: Padding(
                            padding: const EdgeInsets.only(top: _top),
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                for (var n = 0; n < 7; n++)
                                  SizedBox(
                                    height: step,
                                    child: FittedBox(
                                      child: Text(_name(n), style: words, textScaler: TextScaler.noScaling),
                                    ),
                                  ),
                              ],
                            ),
                          ),
                        ),
                        GestureDetector(
                          behavior: HitTestBehavior.opaque,
                          excludeFromSemantics: true,
                          onTapUp: (at) {
                            final x = rtl ? wide - at.localPosition.dx : at.localPosition.dx;
                            final row = ((at.localPosition.dy - _top) / step).floor();
                            if (row < 0 || row > 6) return;
                            setState(() => _picked = (row, (x / step).floor().clamp(0, 23)));
                          },
                          child: CustomPaint(
                            size: Size(wide, _top + 7 * step),
                            painter: _Squares(
                              columns: [
                                for (var hour = 0; hour < 24; hour++)
                                  [for (var day = 0; day < 7; day++) shade(cells[(day, hour)] ?? 0, most)],
                              ],
                              heads: [for (var hour = 0; hour < 24; hour += 3) (hour, '$hour'.padLeft(2, '0'))],
                              picked: (hour, day),
                              step: step,
                              side: step - 2,
                              top: _top,
                              greens: colours.greens,
                              ring: colours.onSurface,
                              words: words,
                              rtl: rtl,
                              scaler: TextScaler.noScaling,
                            ),
                          ),
                        ),
                      ],
                    ),
                  );
                },
              ),
            ],
          ),
        ),
      ],
    );
  }
}

/// Everybody beside each other.
class _Team extends StatefulWidget {
  const _Team({required this.desk, required this.crew, required this.turn, required this.choose});

  final Desk desk;
  final Crew crew;
  final int turn;

  /// Shows the work of one of them.
  final ValueChanged<int> choose;

  @override
  State<_Team> createState() => _TeamState();
}

class _TeamState extends State<_Team> with Asking, _Part {
  @override
  Desk get desk => widget.desk;
  @override
  Object get subject => 'team';
  @override
  int get turn => widget.turn;
  @override
  String get address => '/activity/api/team/';
  @override
  Map<String, String> get asked => const {};

  @override
  Widget build(BuildContext context) {
    final body = found, people = rowsOf(body?['users']);
    final most = [for (final one in people) ...(one['weeks'] as List).map(units)].fold(0, math.max);
    return Section(
      title: tr('The team'),
      icon: Icons.groups_outlined,
      about: body == null ? null : tr('Last 12 weeks'),
      end: body == null
          ? null
          : FilesButton(desk, title: tr('The team'), ticket: ticket, files: teamFiles(widget.crew, body)),
      children: [...waiting, for (final one in people) _person(one, '${body!['today']}', most)],
    );
  }

  Widget _person(Json one, String today, int most) {
    final theme = Theme.of(context), colours = theme.colorScheme;
    final quiet = theme.textTheme.bodySmall?.copyWith(color: colours.onSurfaceVariant);
    Widget tag(String text, Tone tone) => DecoratedBox(
      decoration: BoxDecoration(color: colours.ground(tone), borderRadius: BorderRadius.circular(6)),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 1),
        child: Text(text, style: quiet?.copyWith(color: colours.ink(tone))),
      ),
    );
    return MergeSemantics(
      child: Semantics(
        button: true,
        child: InkWell(
          onTap: () => widget.choose(units(one['id'])),
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              spacing: 6,
              children: [
                Row(
                  spacing: 8,
                  children: [
                    Expanded(
                      child: Wrap(
                        spacing: 8,
                        runSpacing: 4,
                        crossAxisAlignment: WrapCrossAlignment.center,
                        children: [
                          Text('${one['username']}', style: theme.textTheme.titleSmall),
                          if (one['idle'] == true) tag(tr('Idle'), Tone.warn),
                          if (one['active'] != true) tag(tr('Inactive'), Tone.plain),
                        ],
                      ),
                    ),
                    Row(
                      mainAxisSize: MainAxisSize.min,
                      spacing: 3,
                      children: [
                        for (final n in (one['weeks'] as List).map(units)) _Square(colours.greens[shade(n, most)]),
                      ],
                    ),
                  ],
                ),
                Text(
                  [
                    for (final (name, key) in [
                      (tr('7 days'), 'last7'),
                      (tr('30 days'), 'last30'),
                      (tr('Days worked (30)'), 'days30'),
                    ])
                      '$name: ${apart(grouped(units(one[key])))}',
                  ].join(' · '),
                ),
                Text(
                  '${tr('Last activity')}: ${at(one['last_work'], today)}\n'
                  '${tr('Last sign-in')}: ${at(one['last_sign_in'], today)}',
                  style: quiet,
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// What a manager sees nowhere else: what was deleted, old documents that were
/// changed, work before the shop opens, and sign-ins that failed.
class _WatchList extends StatefulWidget {
  const _WatchList({required this.desk, required this.crew, required this.turn});

  final Desk desk;
  final Crew crew;
  final int turn;

  @override
  State<_WatchList> createState() => _WatchListState();
}

class _WatchListState extends State<_WatchList> with Asking, _Part {
  int _days = 30;
  Watch? _kind;
  bool _all = false;

  @override
  Desk get desk => widget.desk;
  @override
  Object get subject => 'watch';
  @override
  int get turn => widget.turn;
  @override
  String get address => '/activity/api/watch/';
  @override
  Map<String, String> get asked => {'days': '$_days'};

  void _choose(int days) {
    setState(() {
      _days = days;
      _all = false;
      found = null;
    });
    load();
  }

  @override
  Widget build(BuildContext context) {
    final body = found, all = rowsOf(body?['items']), theme = Theme.of(context);
    final kept = [
      for (final one in all)
        if (_kind == null || Watch.of(one) == _kind) one,
    ];
    return Section(
      title: tr('Watch list'),
      icon: Icons.visibility_outlined,
      end: body == null || kept.isEmpty
          ? null
          : FilesButton(desk, title: tr('Watch list'), ticket: ticket, files: watchFiles(widget.crew, body, kept)),
      children: [
        Choices<int>(
          const [7, 30, 90],
          now: _days,
          label: (days) => switch (days) {
            7 => tr('7 days'),
            30 => tr('30 days'),
            _ => tr('90 days'),
          },
          choose: _choose,
        ),
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
          child: Text(
            tr(
              'Every deletion; edits to documents dated more than 30 days before; work before 09:00; three or more '
              'failed sign-ins within ten minutes. From live history only.',
            ),
            style: theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.onSurfaceVariant),
          ),
        ),
        ...waiting,
        if (body != null) ...[
          if (all.isNotEmpty)
            Choices<Watch?>(
              [
                null,
                for (final kind in Watch.values)
                  if (kind == _kind || all.any((one) => Watch.of(one) == kind)) kind,
              ],
              now: _kind,
              label: (kind) => beside(
                kind?.label.now ?? tr('All'),
                grouped(all.where((one) => kind == null || Watch.of(one) == kind).length),
              ),
              choose: (kind) => setState(() => _kind = kind),
            ),
          if (kept.isEmpty) Nothing(tr('Nothing to watch in this period.')),
          for (final one in _all ? kept : kept.take(_first)) _item(one, '${body['today']}'),
          if (!_all && kept.length > _first)
            MoreLine(tr('Show all %(n)s', {'n': grouped(kept.length)}), () => setState(() => _all = true), down: true),
        ],
      ],
    );
  }

  Widget _item(Json one, String today) => Line(
    watched(one),
    icon: switch (Watch.of(one)) {
      Watch.delete => Icons.delete_outline,
      Watch.oldEdit => Icons.edit_calendar_outlined,
      Watch.late => Icons.nights_stay_outlined,
      Watch.failed => Icons.gpp_bad_outlined,
      null => Icons.visibility_outlined,
    },
    iconTone: Watch.of(one) == Watch.delete ? Tone.bad : Tone.warn,
    about: [
      apart('${one['username']}'),
      happened(one),
      at(one['at'], today),
      ltr('${one['ip'] ?? ''}'),
    ].where((part) => part.isNotEmpty).join(' · '),
    tap: _record(context, desk, one),
  );
}
