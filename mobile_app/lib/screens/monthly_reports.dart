import 'package:material_ui/material_ui.dart';

import '../amounts.dart';
import '../desk.dart';
import '../language.dart';
import '../monthly_reports.dart';
import 'asking.dart';
import 'document.dart' show Heading;
import 'entry_parts.dart' show DayBox;
import 'files.dart';
import 'parts.dart';
import 'period.dart';
import 'places.dart';

/// What the company owns and owes on a day.
class PositionPage extends StatefulWidget {
  const PositionPage({super.key, required this.desk});

  final Desk desk;

  @override
  State<PositionPage> createState() => _PositionPageState();
}

class _PositionPageState extends State<PositionPage> with Asking {
  @override
  Desk get desk => widget.desk;
  late String _day = desk.stage.today;
  Position? _told;

  @override
  void initState() {
    super.initState();
    load();
  }

  @override
  void load() {
    final day = _day;
    hear((until) => desk.session.ask('/accountsReports/monthly-position/', send: {'as_of_date': day}, until: until), (
      answer,
    ) {
      final told = Position.of(answer);
      if (told == null) return false;
      _told = told;
      return true;
    });
  }

  @override
  Widget build(BuildContext context) {
    final told = _told, title = Place.position.label.now;
    return Scaffold(
      appBar: AppBar(
        title: Text(title),
        actions: [if (told != null) FilesButton(desk, title: title, ticket: told.ticket, files: told.files)],
      ),
      body: PageBody(
        refresh: () async => load(),
        children: [
          DayBox(
            label: tr('As of'),
            day: _day,
            today: desk.stage.today,
            pick: (day) {
              _day = day;
              _told = null;
              load();
            },
          ),
          if (why case final why?) Retry(load, text: why.isEmpty ? null : why),
          if (asking && told == null) const Waiting(),
          if (told != null) ...[
            Heading(
              name: tr('Net Position'),
              about: tr('What the company owns, less what it owes'),
              amount: told.net,
              currency: desk.stage.currency,
              tone: toneOf(told.net),
            ),
            for (final (n, part) in told.parts.indexed)
              StatementPart(
                part,
                icon: n == 0 ? Icons.account_balance_wallet_outlined : Icons.north_east,
                tone: n == 0 ? Tone.good : Tone.bad,
              ),
          ],
        ],
      ),
    );
  }
}

/// What was earned over some days.
class IncomePage extends StatefulWidget {
  const IncomePage({super.key, required this.desk});

  final Desk desk;

  @override
  State<IncomePage> createState() => _IncomePageState();
}

class _IncomePageState extends State<IncomePage> with Asking {
  @override
  Desk get desk => widget.desk;
  late DateTimeRange _days = Period.month.of(desk.stage.today);
  Income? _told;

  @override
  void initState() {
    super.initState();
    load();
  }

  @override
  void load() {
    final days = _days;
    hear(
      (until) => desk.session.ask(
        '/accountsReports/monthly-income/',
        send: {'from_date': isoDay(days.start), 'to_date': isoDay(days.end)},
        until: until,
      ),
      (answer) {
        final told = Income.of(answer);
        if (told == null) return false;
        _told = told;
        return true;
      },
    );
  }

  @override
  Widget build(BuildContext context) {
    final told = _told, title = Place.income.label.now;
    return Scaffold(
      appBar: AppBar(
        title: Text(title),
        actions: [if (told != null) FilesButton(desk, title: title, ticket: told.ticket, files: told.files)],
      ),
      body: PageBody(
        refresh: () async => load(),
        children: [
          PeriodBox(
            days: _days,
            today: desk.stage.today,
            choose: (days) {
              _days = days ?? Period.month.of(desk.stage.today);
              _told = null;
              load();
            },
          ),
          if (why case final why?) Retry(load, text: why.isEmpty ? null : why),
          if (asking && told == null) const Waiting(),
          if (told != null) ...[
            Heading(
              name: told.netName,
              about: told.formula.replaceAll(RegExp(r'^\(|\)$'), ''),
              amount: told.net,
              currency: desk.stage.currency,
              tone: toneOf(told.net),
            ),
            StatementPart(told.sales, icon: Icons.shopping_cart_checkout),
            StatementPart(told.cost, icon: Icons.shopping_bag_outlined),
            StatementPart(told.expenses, icon: Icons.account_balance_wallet_outlined, tone: Tone.bad),
            if (!told.bySold)
              Text(
                tr(
                  'Purchases are all that was bought in this time, sold or not. In a month of large purchases this can be a loss while the sales earn a profit.',
                ),
                style: Theme.of(context).textTheme.bodySmall,
              ),
          ],
        ],
      ),
    );
  }
}

/// A few lines of a statement, the last of them what they come to.
class StatementPart extends StatelessWidget {
  const StatementPart(this.part, {super.key, required this.icon, this.tone});

  final Part part;
  final IconData icon;

  /// Of what they come to.
  final Tone? tone;

  @override
  Widget build(BuildContext context) => Section(
    title: part.title,
    icon: icon,
    children: [
      for (final (n, one) in part.lines.indexed) ...[
        if (one.strong && n > 0) const Divider(height: 1),
        Line(
          apart(one.name),
          figure: ltr(one.less && one.cents != 0 ? '−${exact(one.cents)}' : exact(one.cents)),
          strong: one.strong,
          tone: one.strong ? tone : null,
        ),
      ],
    ],
  );
}
