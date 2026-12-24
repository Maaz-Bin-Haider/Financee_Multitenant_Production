import 'package:material_ui/material_ui.dart';

import '../amounts.dart';
import '../api.dart' show Json;
import '../deals.dart' show piecesText;
import '../desk.dart';
import '../figures.dart' show rowsOf;
import '../language.dart';
import '../transfers.dart';
import '../unsaved.dart';
import 'document.dart';
import 'entering.dart' show startChange;
import 'entry_parts.dart';
import 'parts.dart';
import 'share.dart';
import 'ticking.dart';

/// A saved transfer: its pieces, its slip, and what can be done with them.
class TransferPage extends StatelessWidget {
  const TransferPage({super.key, required this.desk, required this.number, this.opened, this.said});

  final Desk desk;
  final int number;

  /// The transfer, when it has only just been saved, and what to say about it.
  final Opened? opened;
  final String? said;

  @override
  Widget build(BuildContext context) => DocumentPage(
    desk: desk,
    doc: Doc.transfer,
    number: number,
    opened: opened,
    said: said,
    called: (transfer) => '${tr('Transfer')} ${ltr('${transfer['transfer_no']}')}',
    shown: _shown,
  );

  List<Widget> _shown(BuildContext context, Shown shown) {
    final (:opened, :busy, delete: _, change: _, again: _) = shown;
    final transfer = opened.document, lists = desk.carried(Doc.transfer.key);
    final waiting = units(transfer['waiting']), received = units(transfer['received']);
    final off = waiting + units(transfer['dropped']);
    return [
      Heading(
        name: wayOf(transfer),
        about: [
          if (dayIn(transfer['ship_date']) case final day?) fullDay(day),
          moveState(transfer['status']),
          piecesText(units(transfer['pieces'])),
        ].join(' · '),
      ),
      if (mixedOf(transfer) case final parts when parts.isNotEmpty)
        Facts(tr('Status'), icon: Icons.local_shipping_outlined, [
          for (final (state, count) in parts) (moveState(state), piecesText(count)),
        ]),
      // Whether they may, and whether the company still ships at all.
      ListenableBuilder(
        listenable: lists,
        builder: (context, _) => Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          spacing: 16,
          children: [
            if (lists.receives && waiting > 0)
              FilledButton.icon(
                style: savesStyle,
                onPressed: busy ? null : () => _receive(context, shown),
                icon: const Icon(Icons.move_to_inbox_outlined),
                label: Text(tr('Receive')),
              ),
            if (lists.ships && transfer['can_add'] == true)
              PageButton(
                Icons.add,
                tr('Add serials'),
                () => startChange(context, desk, TransferEntry.more(desk.session, opened)),
                busy: busy,
              ),
          ],
        ),
      ),
      if (desk.stage.on('pdf_export.documents'))
        ShareBox(
          key: ValueKey(opened.version),
          desk: desk,
          document: slipPaper(transfer, desk.stage),
          name: slipFile(transfer),
          ticket: opened.ticket,
        ),
      for (final MapEntry(key: item, value: lines) in byItem(
        rowsOf(transfer['lines']),
        (line) => '${line['item_name']}',
      ).entries)
        _Pieces(item, lines),
      Details(tr('Details'), [
        (tr('Shipped by'), '${transfer['created_by'] ?? ''}'),
        (tr('Transfer note'), '${transfer['note'] ?? ''}'),
      ]),
      ListenableBuilder(
        listenable: lists,
        builder: (context, _) => Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          spacing: 16,
          children: [
            if (lists.ships) PageButton(Icons.edit_outlined, tr('Edit'), () => _edit(context, shown), busy: busy),
            if (lists.receives && received > 0)
              PageButton(Icons.undo, tr('Undo receipt'), () => _undo(context, shown), busy: busy, grave: true),
            if (lists.ships && off > 0)
              PageButton(Icons.block, tr('Cancel pieces'), () => _cancel(context, shown), busy: busy, grave: true),
          ],
        ),
      ),
    ];
  }

  String _step(Json transfer, String name) => '/stock-locations/transfers/${Doc.transfer.numberOf(transfer)}/$name/';

  static Map<String, List<String>> _groups(Json transfer, Act step) {
    final can = step.of(transfer).toSet();
    return byItem(
      rowsOf(transfer['lines']).where((line) => can.contains('${line['serial']}')),
      (line) => '${line['item_name']}',
    ).map((item, lines) => MapEntry(item, [for (final line in lines) '${line['serial']}']));
  }

  Future<void> _receive(BuildContext context, Shown shown) async {
    final transfer = shown.opened.document, today = desk.stage.today, shipped = dayIn(transfer['ship_date'])!;
    var day = today.compareTo(shipped) < 0 ? shipped : today;
    final chosen = await Navigator.of(context).push(
      MaterialPageRoute<Set<String>>(
        builder: (_) => TickPage(
          title: tr('Receive'),
          about: tr('Tick the pieces that have arrived.'),
          groups: _groups(transfer, Act.receive),
          ticked: true,
          icon: Icons.move_to_inbox_outlined,
          label: (n) => tr('Receive (%(count)s)', {'count': grouped(n)}),
          more: (redraw) => [
            DayBox(
              label: tr('Received on'),
              day: day,
              today: today,
              first: shipped,
              ahead: true,
              pick: (chosen) => redraw(() => day = chosen),
            ),
          ],
        ),
      ),
    );
    if (chosen == null) return;
    shown.change(
      _step(transfer, 'receive'),
      {'serials': _sent(transfer, Act.receive, chosen), 'received_on': day},
      named: 'request_key',
      said: tr('Receipt saved.'),
    );
  }

  /// All of them are sent as "all", as the website does.
  static List<String>? _sent(Json transfer, Act step, Set<String> chosen) {
    final can = step.of(transfer);
    return can.every(chosen.contains) ? null : [...can.where(chosen.contains)];
  }

  Future<void> _undo(BuildContext context, Shown shown) => _correct(
    context,
    shown,
    Act.undo,
    title: tr('Undo receipt'),
    about: tr('Tick the pieces that go back in shipping on this transfer.'),
    label: (n) => tr('Undo receipt (%(count)s)', {'count': grouped(n)}),
    icon: Icons.undo,
    question: tr('Undo this receipt?'),
    text: (n) => tr('Pieces put back in shipping on this transfer: %(count)s.', {'count': grouped(n)}),
  );

  Future<void> _cancel(BuildContext context, Shown shown) => _correct(
    context,
    shown,
    Act.cancel,
    title: tr('Cancel pieces'),
    about: tr('Tick the pieces that are not shipped after all.'),
    label: (n) => tr('Cancel ticked (%(count)s)', {'count': grouped(n)}),
    icon: Icons.block,
    question: tr('Cancel these pieces?'),
    text: (n) => tr(
      'Pieces taken off this transfer: %(count)s. They count at %(location)s again. Received pieces are not touched.',
      {'count': grouped(n), 'location': '${shown.opened.document['from']}'},
    ),
  );

  /// Takes something back, with the reason for it.
  Future<void> _correct(
    BuildContext context,
    Shown shown,
    Act step, {
    required String title,
    required String about,
    required String Function(int n) label,
    required IconData icon,
    required String question,
    required String Function(int n) text,
  }) async {
    final transfer = shown.opened.document, reason = TextEditingController();
    var missing = false;
    final chosen = await Navigator.of(context).push(
      MaterialPageRoute<Set<String>>(
        builder: (_) => TickPage(
          title: title,
          about: about,
          groups: _groups(transfer, step),
          icon: icon,
          grave: true,
          label: label,
          more: (redraw) => [
            NoteBox(
              text: reason,
              changed: (_) => redraw(() => missing = false),
              label: tr('Reason'),
              most: TransferEntry.longestNote,
              problem: missing ? tr('Enter a reason.') : null,
            ),
          ],
          agreed: (page, ticked, redraw) async {
            if (reason.text.trim().isEmpty) {
              redraw(() => missing = true);
              return false;
            }
            return sure(page, question, text(ticked.length), title, no: tr('Keep'), icon: icon);
          },
        ),
      ),
    );
    if (chosen == null) return;
    shown.change(
      _step(transfer, step.name),
      {
        // Only what is cancelled can be sent as "all".
        'serials': step == Act.cancel ? _sent(transfer, step, chosen) : [...step.of(transfer).where(chosen.contains)],
        'reason': reason.text.trim(),
      },
      named: 'request_key',
      said: tr('Saved.'),
    );
  }

  Future<void> _edit(BuildContext context, Shown shown) async {
    final transfer = shown.opened.document;
    final edited = await showDialog<({String day, String note})>(
      context: context,
      barrierDismissible: false,
      builder: (_) => _EditDialog(transfer, today: desk.stage.today),
    );
    if (edited == null) return;
    shown.change(_step(transfer, 'update'), {'ship_date': edited.day, 'note': edited.note}, said: tr('Saved.'));
  }
}

/// How many are in each state, where they are not all in the same one.
List<(String, int)> mixedOf(Json transfer) {
  final parts = [
    ('in_shipping', units(transfer['waiting'])),
    for (final state in ['received', 'cancelled', 'dropped']) (state, units(transfer[state])),
  ].where((part) => part.$2 > 0).toList();
  return parts.length > 1 ? parts : const [];
}

/// The pieces of one item, and what became of each.
class _Pieces extends StatefulWidget {
  const _Pieces(this.item, this.lines);

  final String item;
  final List<Json> lines;

  @override
  State<_Pieces> createState() => _PiecesState();
}

class _PiecesState extends State<_Pieces> {
  static const _few = 20;
  bool _all = false;

  @override
  Widget build(BuildContext context) {
    final shown = _all ? widget.lines : widget.lines.take(_few);
    return Section(
      title: widget.item,
      icon: Icons.inventory_2_outlined,
      about: piecesText(widget.lines.length),
      children: [
        for (final line in shown)
          Line(
            ltr('${line['serial']}'),
            about: switch ((dayIn(line['received_on']), line['received_by'])) {
              (final day?, final String user) when user.isNotEmpty => tr('%(date)s by %(user)s', {
                'date': fullDay(day),
                'user': user,
              }),
              (final day?, _) => fullDay(day),
              _ => null,
            },
            figure: moveState(line['state']),
            tone: moveTone(line['state']),
            below: line['sold'] == true ? tr('Sold') : null,
          ),
        if (shown.length < widget.lines.length)
          MoreLine(
            tr('and %(n)s more', {'n': grouped(widget.lines.length - shown.length)}),
            () => setState(() => _all = true),
            down: true,
          ),
      ],
    );
  }
}

/// The day it was shipped, which is fixed once something has arrived, and its
/// note.
class _EditDialog extends StatefulWidget {
  const _EditDialog(this.transfer, {required this.today});

  final Json transfer;
  final String today;

  @override
  State<_EditDialog> createState() => _EditDialogState();
}

class _EditDialogState extends State<_EditDialog> {
  late String _day = dayIn(widget.transfer['ship_date'])!;
  late final _note = TextEditingController(text: '${widget.transfer['note'] ?? ''}');

  @override
  void dispose() {
    _note.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: Text(tr('Edit')),
    content: SingleChildScrollView(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.stretch,
        spacing: 16,
        children: [
          if (units(widget.transfer['received']) > 0)
            Notice(tr('The ship date is fixed once a piece has been received.'), tone: Tone.plain)
          else
            DayBox(
              label: tr('Ship date'),
              day: _day,
              today: widget.today,
              ahead: true,
              pick: (day) => setState(() => _day = day),
            ),
          NoteBox(
            text: _note,
            changed: (_) {},
            label: '${tr('Transfer note')} ${tr('(optional)')}',
            most: TransferEntry.longestNote,
          ),
        ],
      ),
    ),
    actions: [
      Answers(
        yes: FilledButton.icon(
          style: savesStyle,
          onPressed: () => Navigator.of(context).pop((day: _day, note: _note.text.trim())),
          icon: const Icon(Icons.check),
          label: Text(tr('Save changes')),
        ),
        no: TextButton.icon(
          onPressed: () => Navigator.of(context).pop(),
          icon: const Icon(Icons.close),
          label: Text(tr('Cancel')),
        ),
      ),
    ],
  );
}
