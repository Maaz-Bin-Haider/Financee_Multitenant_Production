import 'package:material_ui/material_ui.dart';

import '../amounts.dart';
import '../closing.dart';
import '../desk.dart';
import '../language.dart';
import '../typed.dart';
import '../unsaved.dart' show Doc, NoWord, NotSaved, Outcome, Question, Saved;
import 'asking.dart';
import 'entry_parts.dart';
import 'files.dart';
import 'parts.dart';
import 'places.dart' show Place, openDocument;
import 'voucher_entry.dart' show amountProblem;

/// One day of the company, and the cash that somebody counted. Closing a day
/// saves who counted what, and changes nothing in the books.
class ClosingPage extends StatefulWidget {
  const ClosingPage({super.key, required this.desk});

  final Desk desk;

  @override
  State<ClosingPage> createState() => _ClosingPageState();
}

class _ClosingPageState extends State<ClosingPage> with Asking {
  @override
  Desk get desk => widget.desk;
  late final _errand = Errand(desk, 'daily_closing', told: _heard);
  late String _day = desk.stage.today;
  Closing? _told;
  Said? _said;

  /// What is typed, until the day is closed or another one is looked at.
  String _counted = '';
  final _note = TextEditingController();
  bool _tried = false;
  int _form = 0;

  /// The one on its way: its day, and what is short or extra.
  String _done = '';

  @override
  void initState() {
    super.initState();
    load();
  }

  @override
  void dispose() {
    _errand.dispose();
    _note.dispose();
    super.dispose();
  }

  @override
  void load() {
    read(closingOf(_day), (answer) {
      final told = Closing.of(answer);
      if (told == null || told.day != _day) return false;
      _told = told;
      return true;
    });
  }

  void _clear() {
    _counted = '';
    _note.clear();
    _tried = false;
    _form++;
  }

  void _open(String day) {
    if (day == _day) return;
    _day = day;
    _told = null;
    _said = null;
    _clear();
    load();
  }

  void _heard(Outcome outcome) {
    setState(() {
      switch (outcome) {
        case Saved():
          _said = (text: _done, tone: Tone.good);
          _clear();
        case NotSaved(:final message) || Question(:final message):
          _said = (text: message, tone: Tone.bad);
        case NoWord():
      }
    });
    toTop(context);
  }

  /// What is typed, and what is wrong with it: a drawer may be empty.
  ({int cents, PriceProblem? problem}) get _typed {
    final typed = priceOf(_counted);
    return typed.problem == PriceProblem.missing && _counted.trim().isNotEmpty ? (cents: 0, problem: null) : typed;
  }

  Future<void> _close(Closing told) async {
    final typed = _typed;
    if (typed.problem != null) {
      setState(() => _tried = true);
      return;
    }
    FocusScope.of(context).unfocus();
    final day = fullDay(told.day), gap = gapText(typed.cents - told.expected);
    final yes = await sure(
      context,
      tr('Close %(day)s?', {'day': day}),
      [
        '${tr('Cash should be')}: ${ltr(exact(told.expected))}',
        tr('Counted: %(amount)s', {'amount': ltr(exact(typed.cents))}),
        gap,
      ].join('\n'),
      told.closed ? tr('Save the new count') : tr('Close the day'),
      grave: false,
      icon: Icons.point_of_sale_outlined,
    );
    if (!yes || !mounted) return;
    _done = '${tr('%(day)s is closed', {'day': day})}\n$gap';
    setState(() => _said = null);
    await _errand.run(closeDay, {
      'date': told.day,
      'counted': priceSent(typed.cents),
      'expected': told.expectedSent,
      'note': _note.text.trim(),
    });
  }

  @override
  Widget build(BuildContext context) => ListenableBuilder(
    listenable: _errand,
    builder: (context, _) {
      final told = _told, title = Place.dailyClosing.label.now;
      return Scaffold(
        appBar: AppBar(
          title: Text(title),
          actions: [
            if (told != null)
              FilesButton(desk, title: title, ticket: told.ticket, files: told.files(desk.stage.company)),
          ],
        ),
        body: PageBody(
          refresh: () async => load(),
          children: [
            _dayBar(),
            if (_said case final said?) Notice(said.text, tone: said.tone),
            if (_errand.unsure)
              UnsureBox(_errand, tr('No answer from the server. It may be done already, or not.'))
            else ...[
              if (_errand.busy) LinearProgressIndicator(semanticsLabel: tr('Loading…')),
              ?trouble,
              if (asking && told == null) const Waiting(),
              if (told != null) ...[
                if (_said?.tone != Tone.good) Notice(told.standing.text, tone: told.standing.tone),
                Sums(told.sums, tones: told.tones),
                if (told.differs) _changed(told),
                for (final part in told.parts) ...[
                  _part(part),
                  if (part.key == 'cash') ...[
                    if (told.mayClose && !desk.stage.readOnly) _count(told),
                    if (told.earlier.isNotEmpty) _earlier(told.earlier),
                  ],
                ],
              ],
            ],
            _MonthDays(desk: desk, day: _day, open: _errand.busy ? null : _show),
          ],
        ),
      );
    },
  );

  /// A day of the list below the report, which stands at the top.
  void _show(String day) {
    _open(day);
    toTop(context);
  }

  Widget _dayBar() {
    final free = !_errand.busy && !_errand.unsure;
    return Row(
      children: [
        IconButton(
          onPressed: free ? () => _open(addDays(_day, -1)) : null,
          tooltip: tr('The day before'),
          icon: const Pic(Icons.chevron_left),
        ),
        Expanded(
          child: IgnorePointer(
            ignoring: !free,
            child: DayBox(label: tr('Day'), day: _day, today: desk.stage.today, pick: _open, narrow: true),
          ),
        ),
        IconButton(
          onPressed: free && _day.compareTo(desk.stage.today) < 0 ? () => _open(addDays(_day, 1)) : null,
          tooltip: tr('The day after'),
          icon: const Pic(Icons.chevron_right),
        ),
      ],
    );
  }

  static const _icons = {
    'cash': Icons.point_of_sale_outlined,
    'sales': Icons.trending_up,
    'balances': Icons.nightlight_outlined,
  };

  Widget _part(ClosingPart part) => Section(
    title: part.title,
    icon: _icons[part.key],
    children: [
      for (final one in part.lines)
        Line(
          one.name,
          figure: one.cents == null ? null : ltr(exact(one.cents!)),
          strong: one.sum,
          inside: one.under,
          tone: one.tone,
        ),
    ],
  );

  /// What was saved, changed or deleted after the day was closed, and which
  /// figures that moved.
  Widget _changed(Closing told) {
    String figure(int? cents) => cents == null ? '—' : ltr(exact(cents));
    String before(int? cents) => '${tr('At closing')}: ${figure(cents)}';
    return Section(
      title: tr('What is different now'),
      icon: Icons.edit_calendar_outlined,
      children: [
        for (final one in told.changes)
          Line(
            one.name,
            icon: Icons.edit_note,
            iconTone: Tone.warn,
            about: [one.change, one.party].where((part) => part.isNotEmpty).join(' · '),
            figure: figure(one.now),
            below: before(one.before),
            tap: _document(one),
          ),
        for (final one in told.moved) Line(one.name, figure: figure(one.now), below: before(one.before), strong: true),
      ],
    );
  }

  VoidCallback? _document(LateEntry one) {
    final doc = Doc.of(one.kind);
    if (!one.opens || doc == null || !desk.maySee(doc) || (one.number == 0 && !doc.single)) return null;
    return () => openDocument(context, desk, doc, one.number);
  }

  Widget _count(Closing told) {
    final typed = _typed, gap = typed.problem == null ? typed.cents - told.expected : null;
    return Section(
      title: told.closed ? tr('Count again') : tr('Count the cash'),
      icon: Icons.payments_outlined,
      children: [
        Padding(
          padding: const EdgeInsets.all(16),
          child: Spaced(
            children: [
              Text(
                tr('Count the money in the drawer and write it here. Closing the day changes nothing in the accounts.'),
                style: Theme.of(context).textTheme.bodySmall,
              ),
              FigureBox(
                key: ValueKey(_form),
                text: _counted,
                changed: (text) => setState(() => _counted = text),
                label: tr('Counted cash'),
                end: desk.stage.currency,
                problem: amountProblem(typed.problem, tried: _tried),
              ),
              if (gap != null) Notice(gapText(gap), tone: gapOf(gap).tone),
              NoteBox(text: _note, changed: (_) {}, label: tr('Note (optional)'), most: noteLength),
              BusyButton(
                label: told.closed ? tr('Save the new count') : tr('Close the day'),
                icon: Icons.check,
                busy: _errand.busy,
                saves: true,
                onPressed: () => _close(told),
              ),
            ],
          ),
        ),
      ],
    );
  }

  Widget _earlier(List<Count> counts) => Section(
    title: tr('Earlier counts of this day'),
    icon: Icons.history,
    children: [
      for (final one in counts)
        Line(
          one.who,
          about: one.about,
          figure: ltr(exact(one.counted)),
          below: gapText(one.difference),
          belowTone: gapOf(one.difference).tone,
        ),
    ],
  );
}

/// The days of the month: which are closed, and what was short or extra.
class _MonthDays extends StatefulWidget {
  const _MonthDays({required this.desk, required this.day, required this.open});

  final Desk desk;

  /// The one that is looked at.
  final String day;
  final ValueChanged<String>? open;

  @override
  State<_MonthDays> createState() => _MonthDaysState();
}

class _MonthDaysState extends State<_MonthDays> with Asking {
  @override
  Desk get desk => widget.desk;
  List<ClosedDay>? _days;

  String get _month => widget.day.substring(0, 7);

  @override
  void initState() {
    super.initState();
    load();
  }

  @override
  void didUpdateWidget(_MonthDays before) {
    super.didUpdateWidget(before);
    if (before.day.substring(0, 7) == _month) return;
    _days = null;
    // The page is being built: the question waits for the end of it.
    WidgetsBinding.instance.addPostFrameCallback((_) => mounted ? load() : null);
  }

  @override
  void load() {
    read(closingsOf(widget.day), (answer) {
      final days = closedDays(answer);
      if (days == null) return false;
      _days = days;
      return true;
    });
  }

  @override
  Widget build(BuildContext context) {
    final days = _days;
    return Spaced(
      children: [
        ?trouble,
        if (days == null && asking) const Waiting(),
        if (days != null)
          Section(
            title: fullMonth('$_month-01'),
            icon: Icons.calendar_month_outlined,
            children: [
              if (days.isEmpty) ListTile(title: Text(tr('No entries in this month'))),
              for (final one in days) _line(one),
            ],
          ),
      ],
    );
  }

  Widget _line(ClosedDay one) {
    final (:text, :tone) = one.state;
    final gap = one.counted ? gapOf(one.difference) : null;
    return Line(
      shortDay(one.day),
      icon: switch (tone) {
        Tone.good => Icons.check_circle_outline,
        Tone.warn => Icons.warning_amber,
        _ => one.counted ? Icons.info_outline : Icons.lock_open_outlined,
      },
      iconTone: tone == Tone.plain ? null : tone,
      about: text,
      figure: ltr(exact(one.expected)),
      below: gap == null ? null : gapText(one.difference),
      belowTone: gap?.tone,
      strong: one.day == widget.day,
      tap: widget.open == null || one.day == widget.day ? null : () => widget.open!(one.day),
    );
  }
}
