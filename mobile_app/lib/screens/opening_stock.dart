import 'package:material_ui/material_ui.dart';

import '../amounts.dart';
import '../api.dart';
import '../carried.dart' show Sites;
import '../deals.dart' show piecesText;
import '../desk.dart';
import '../figures.dart' show rowsOf;
import '../intake.dart' show Beside;
import '../language.dart';
import '../unsaved.dart';
import 'document.dart';
import 'entering.dart';
import 'entry_parts.dart';
import 'intake_entry.dart' show SiteBox;
import 'parts.dart';
import 'purchase.dart' show besideOf, serialText;

/// "3 in stock, 1 sold".
String stockLeft(int left, int all) => tr('%(in_stock)s in stock, %(sold)s sold', {
  'in_stock': grouped(left),
  'sold': grouped(all > left ? all - left : 0),
});

/// A saved load of opening stock. It is not changed, only deleted and entered
/// again; where its pieces are can be put right.
class OpeningStockPage extends StatelessWidget {
  const OpeningStockPage({super.key, required this.desk, required this.number, this.opened, this.said});

  final Desk desk;
  final int number;

  /// The load, when it has only just been saved, and what to say about it.
  final Opened? opened;
  final String? said;

  @override
  Widget build(BuildContext context) =>
      DocumentPage(desk: desk, doc: Doc.openingStock, number: number, opened: opened, said: said, shown: _shown);

  List<Widget> _shown(BuildContext context, Shown shown) {
    final (:opened, :busy, :delete, change: _, :again) = shown;
    final document = opened.document, rows = rowsOf(document['items']);
    final vendor = '${document['vendor'] ?? ''}';
    return [
      Heading(
        name: vendor.isEmpty ? tr('Opening Stock') : vendor,
        about: [
          if (dayIn(document['as_of_date']) case final day?) fullDay(day),
          piecesText(rows.fold(0, (sum, row) => sum + units(row['qty']))),
        ].join(' · '),
        amount: amount(document['total_cost']),
        currency: desk.stage.currency,
      ),
      if (desk.mayAdd(Doc.openingStock))
        PageButton(Icons.add, Doc.openingStock.fresh.now, () => start(context, desk, Doc.openingStock), busy: busy),
      Section(
        title: tr('Items'),
        icon: Icons.inventory_2_outlined,
        children: [
          for (final row in rows)
            Piece(
              item: '${row['item_name']}',
              pieces: units(row['qty']),
              price: amount(row['unit_price']),
              about: stockLeft(_left(row), units(row['qty'])),
              serials: [
                for (final one in rowsOf(row['serials']))
                  one['in_stock'] == false ? '${serialText(one)}${tr(' · sold')}' : serialText(one),
              ],
            ),
        ],
      ),
      Fetched<Beside>(
        key: ValueKey(opened.version),
        ask: () => besideOf(desk, Doc.openingStock, Doc.openingStock.numberOf(document)),
        shown: (beside) => switch (desk.carried(Doc.openingStock.key).sites) {
          final sites? => _SiteCard(desk, Doc.openingStock.numberOf(document), sites, beside.where, again),
          null => const SizedBox.shrink(),
        },
      ),
      Details(tr('Details'), [(tr('Entry By'), '${document['created_by'] ?? ''}')]),
      if (desk.mayDelete(Doc.openingStock))
        PageButton(
          Icons.delete_outline,
          tr('Delete'),
          () => delete(
            tr('Delete this opening stock?'),
            also: tr('This removes the units and reverses the opening entry. Blocked if any unit was already sold.'),
          ),
          busy: busy,
          grave: true,
        ),
    ];
  }

  /// By quantity the server counts them; by serial each says so itself.
  static int _left(Json row) => row['in_stock'] != null
      ? units(row['in_stock'])
      : rowsOf(row['serials']).where((one) => one['in_stock'] == true).length;
}

/// Where the pieces of a load are, and the way to put that right.
class _SiteCard extends StatefulWidget {
  const _SiteCard(this.desk, this.number, this.sites, this.where, this.moved);

  final Desk desk;
  final int number;
  final Sites sites;
  final Json? where;
  final void Function(String said) moved;

  @override
  State<_SiteCard> createState() => _SiteCardState();
}

class _SiteCardState extends State<_SiteCard> {
  late int? _chosen = widget.where?['location_id'] as int?;
  bool _busy = false;
  String? _wrong;

  /// The same answer again does no harm: it is a place, not an entry.
  Future<void> _save() async {
    setState(() => _busy = true);
    String? wrong;
    try {
      final answer = await widget.desk.session.ask(
        '/stock-locations/opening-stock/${widget.number}/location/',
        send: {'location_id': _chosen},
      );
      if (answer.body['ok'] != true) {
        wrong = answer.message.isEmpty ? tr('Unable to save. Refresh and try again.') : answer.message;
      }
    } on NoAnswer {
      wrong = NoAnswer.message;
    }
    if (!mounted) return;
    setState(() {
      _wrong = wrong;
      _busy = false;
    });
    if (wrong == null) widget.moved(tr('The location was saved.'));
  }

  @override
  Widget build(BuildContext context) {
    final where = widget.where, may = widget.desk.mayAdd(Doc.openingStock) && where?['locked_by'] == null;
    if (!may && where?['locked_by'] == null) {
      return Details(tr('Location'), icon: Icons.warehouse_outlined, [(tr('Location'), '${where?['location'] ?? ''}')]);
    }
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      spacing: 12,
      children: [
        SiteBox(
          sites: widget.sites,
          where: where,
          chosen: _chosen,
          choose: (site) => setState(() {
            _chosen = site;
            _wrong = null;
          }),
        ),
        if (may && _chosen != where?['location_id'])
          BusyButton(label: tr('Save'), icon: Icons.check, busy: _busy, onPressed: _save, saves: true),
        if (_wrong case final wrong?) Notice(wrong, tone: Tone.bad),
      ],
    );
  }
}

/// What the opening balances come to that nobody has put into the owner's
/// capital yet, and the one entry that does.
class EquityCard extends StatefulWidget {
  const EquityCard(this.desk, {super.key});

  final Desk desk;

  @override
  State<EquityCard> createState() => _EquityCardState();
}

class _EquityCardState extends State<EquityCard> {
  late final _errand = Errand(widget.desk, 'opening_balance', told: _told);
  Json? _found;
  Said? _said;
  int _asked = 0;

  @override
  void initState() {
    super.initState();
    widget.desk.addListener(_ask);
    _ask();
  }

  @override
  void dispose() {
    widget.desk.removeListener(_ask);
    _errand.dispose();
    super.dispose();
  }

  /// Like the website, it says nothing when this cannot be had: the list under
  /// it says that there is no connection.
  Future<void> _ask() async {
    final asking = ++_asked;
    Json? found;
    try {
      final answer = await widget.desk.session.ask('/opening-stock/api/obe-status/');
      if (answer.code == 200 && answer.body['error'] == null) found = answer.body;
    } on NoAnswer {
      // Not shown.
    }
    if (!mounted || asking != _asked) return;
    // While nobody knows what became of the entry, the page keeps saying so.
    if (found != null || !_errand.unsure) setState(() => _found = found);
  }

  void _told(Outcome outcome) => setState(() {
    _said = switch (outcome) {
      Saved() => (text: tr('Reclassified'), tone: Tone.good),
      // Nothing was left to move, or it was refused: the server says which.
      NotSaved(:final message) || Question(:final message) => (text: message, tone: Tone.warn),
      NoWord() => _said,
    };
  });

  Future<void> _move() async {
    final yes = await sure(
      context,
      tr("Reclassify to Owner's Capital?"),
      tr(
        "Move the entire Opening Balance Equity into Owner's Capital in one journal entry. Do this only after all "
        'opening balances (stock, parties, cash) are entered.',
      ),
      tr('Reclassify'),
      grave: false,
    );
    if (yes && mounted) await _errand.run('/opening-stock/api/reclassify/', const {});
  }

  @override
  Widget build(BuildContext context) => ListenableBuilder(
    listenable: _errand,
    builder: (context, _) {
      final found = _found, stage = widget.desk.stage;
      if (found == null) return const SizedBox.shrink();
      final due = found['needs_reclass'] == true;
      return Section(
        title: tr('Opening Balance Equity'),
        icon: Icons.balance,
        children: [
          Line(
            due
                ? tr("Pending — sweep into Owner's Capital once all opening balances are entered.")
                : tr("Cleared to Owner's Capital."),
            figure: ltr(exact(amount(found['obe_equity_amount']))),
          ),
          if (_said case final said?)
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 0, 16, 12),
              child: Notice(said.text, tone: said.tone),
            ),
          if (_errand.unsure)
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                spacing: 12,
                children: [
                  Notice(tr('No answer from the server. It may be done already, or not.'), tone: Tone.warn),
                  BusyButton(label: tr('Ask now'), icon: Icons.refresh, busy: _errand.busy, onPressed: _errand.ask),
                ],
              ),
            )
          else if (due && stage.may('reclassify_opening_balance') && !stage.readOnly)
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
              child: BusyButton(
                label: tr('Reclassify to Capital'),
                icon: Icons.swap_horiz,
                busy: _errand.busy,
                onPressed: _move,
              ),
            ),
        ],
      );
    },
  );
}
