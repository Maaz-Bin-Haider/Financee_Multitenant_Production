import 'package:material_ui/material_ui.dart';

import '../amounts.dart';
import '../language.dart';
import 'entry_parts.dart' show DaysBox;
import 'parts.dart';

/// Some days a report is often asked for.
enum Period {
  day(Phrase('Today')),
  before(Phrase('Yesterday')),
  month(Phrase('This month')),
  last(Phrase('Last month')),
  year(Phrase('This year'));

  const Period(this.label);

  final Phrase label;

  /// By the server's day.
  DateTimeRange of(String today) {
    final now = DateTime.parse(today);
    return switch (this) {
      day => DateTimeRange(start: now, end: now),
      before => DateTimeRange(start: DateTime.parse(addDays(today, -1)), end: DateTime.parse(addDays(today, -1))),
      month => DateTimeRange(start: DateTime(now.year, now.month), end: now),
      last => DateTimeRange(start: DateTime(now.year, now.month - 1), end: DateTime(now.year, now.month, 0)),
      year => DateTimeRange(start: DateTime(now.year), end: now),
    };
  }
}

/// Which days: those often asked for in view, and any others from the calendar.
class PeriodBox extends StatelessWidget {
  const PeriodBox({
    super.key,
    required this.days,
    required this.today,
    required this.choose,
    this.none,
    this.offers = const [Period.month, Period.last, Period.year],
  });

  /// Null where none are asked for, which is called [none]. Without a name for
  /// it, the page always has some.
  final DateTimeRange? days;
  final String today;
  final ValueChanged<DateTimeRange?> choose;
  final String? none;
  final List<Period> offers;

  @override
  Widget build(BuildContext context) {
    final all = [if (none case final none?) (none, null), for (final one in offers) (one.label.now, one.of(today))];
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      spacing: 12,
      children: [
        Choices<(String, DateTimeRange?)>(
          all,
          // In January this month and this year are the same days: the first is meant.
          now: all.where((one) => one.$2 == days).firstOrNull ?? ('', days),
          inset: 0,
          label: (one) => one.$1,
          choose: (one) => choose(one.$2),
        ),
        DaysBox(days: days, today: today, choose: choose),
      ],
    );
  }
}
