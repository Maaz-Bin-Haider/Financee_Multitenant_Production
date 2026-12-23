import 'package:material_ui/material_ui.dart';

import '../amounts.dart';
import '../api.dart' show Json;
import '../deals.dart' show piecesText;
import '../desk.dart';
import '../drafts.dart';
import '../figures.dart' show rowsOf;
import '../language.dart';
import '../sale.dart' show textsOf;
import '../unsaved.dart';
import 'confirm.dart';
import 'document.dart';
import 'entering.dart';
import 'entry_parts.dart' show sure;
import 'parts.dart';
import 'places.dart' show openDocument, openPage;
import 'share.dart';
import 'ticking.dart';

/// A saved draft: what it holds, its proforma, and what this user may do to it.
class DraftPage extends StatelessWidget {
  const DraftPage({super.key, required this.desk, required this.number, this.opened, this.said});

  final Desk desk;
  final int number;

  /// The draft, when it has only just been saved, and what to say about it.
  final Opened? opened;
  final String? said;

  @override
  Widget build(BuildContext context) =>
      DocumentPage(desk: desk, doc: Doc.draft, number: number, opened: opened, said: said, shown: _shown);

  List<Widget> _shown(BuildContext context, Shown shown) {
    final (:opened, :busy, :delete, :change, again: _) = shown;
    final draft = opened.document, stage = desk.stage, items = rowsOf(draft['items']).toList();
    final held = units(draft['reserved_units']), sold = units(draft['converted_units']), open = isOpen(draft);
    int? rateOf(Json row) => cents(row['unit_price']);
    int piecesOf(Json row, String which) => textsOf(row[which]).length;
    final unpriced = [
      for (final row in items)
        if (rateOf(row) == null) piecesOf(row, 'serials'),
    ].fold(0, (sum, one) => sum + one);
    final value = [for (final row in items) (rateOf(row) ?? 0) * piecesOf(row, 'serials')]
        .fold(0, (sum, one) => sum + one);
    List<Widget> pieces(String which) => [
      for (final row in items)
        if (textsOf(row[which]) case final serials when serials.isNotEmpty)
          Piece(
            item: '${row['item_name']}',
            pieces: serials.length,
            price: which == 'serials' ? rateOf(row) : null,
            plain: which != 'serials',
            serials: [for (final one in serials) ltr(one)],
          ),
    ];
    return [
      Heading(
        name: '${draft['Party'] ?? ''}',
        about: [
          if (dayIn(draft['draft_date']) case final day?) fullDay(day),
          draftState(draft['status_label'] ?? draft['status']),
          if (held > 0) tr('%(n)s held', {'n': piecesText(held)}),
        ].join(' · '),
        amount: held == 0 || unpriced == held ? null : value,
        currency: stage.currency,
      ),
      if (unpriced > 0 && unpriced < held) Notice(withoutRate(unpriced), tone: Tone.warn),
      if (draft['status_label'] == 'Sale deleted')
        Notice(
          tr(
            'The sale made from this draft was deleted. The draft stays closed, and its pieces are free in stock again.',
          ),
          tone: Tone.plain,
        ),
      if (open && held > 0 && desk.mayAdd(Doc.confirm))
        FilledButton.icon(
          onPressed: busy
              ? null
              : () => openPage(context, ConfirmPage(desk: desk, number: Doc.draft.numberOf(draft), opened: opened)),
          icon: const Icon(Icons.task_alt),
          label: Text(tr('Raise Sale Invoice')),
        ),
      if (held > 0 && stage.on('pdf_export.documents'))
        ShareBox(
          key: ValueKey(opened.version),
          desk: desk,
          document: proforma(draft),
          name: proformaFile(draft),
          ticket: opened.ticket,
        ),
      if (desk.mayAdd(Doc.draft))
        PageButton(Icons.add, tr('New Draft'), () => start(context, desk, Doc.draft), busy: busy),
      if (draft['invoices'] case final List sales when sales.isNotEmpty)
        Section(
          title: tr('Sale Invoices'),
          icon: Icons.receipt_long_outlined,
          children: [
            for (final sale in sales)
              Line(
                numbered(Doc.sale, units(sale)),
                icon: Icons.shopping_cart_checkout,
                tap: desk.maySee(Doc.sale) ? () => openDocument(context, desk, Doc.sale, units(sale)) : null,
              ),
          ],
        ),
      if (held > 0)
        Section(title: tr('Held for the customer'), icon: Icons.inventory_2_outlined, children: pieces('serials')),
      if (sold > 0)
        Section(title: tr('Invoiced'), icon: Icons.shopping_cart_checkout, children: pieces('converted_serials')),
      if (items.any((row) => piecesOf(row, 'released_serials') > 0))
        Section(title: tr('Released'), icon: Icons.lock_open_outlined, children: pieces('released_serials')),
      Details(tr('Details'), [
        (tr('Description'), '${draft['description'] ?? ''}'),
        (tr('Entry By'), '${draft['created_by'] ?? ''}'),
      ]),
      if (open && desk.mayChange(Doc.draft)) ...[
        // Once a part of it is invoiced, only what is still held can change.
        if (sold == 0)
          PageButton(
            Icons.edit_outlined,
            tr('Edit'),
            () => startChange(context, desk, DraftEntry.edit(desk.session, opened)),
            busy: busy,
          ),
        if (held > 0)
          PageButton(Icons.lock_open_outlined, tr('Release serials'), () => _release(context, shown), busy: busy),
      ],
      if (open && desk.mayDelete(Doc.draft)) ...[
        PageButton(Icons.block, tr('Cancel draft'), () => _cancel(context, shown), busy: busy, grave: true),
        if (sold == 0)
          PageButton(
            Icons.delete_outline,
            tr('Delete'),
            () => delete(tr('Delete this draft?'), also: tr('Every reserved serial returns to free stock.')),
            busy: busy,
            grave: true,
          ),
      ],
    ];
  }

  Future<void> _release(BuildContext context, Shown shown) async {
    final draft = shown.opened.document, number = Doc.draft.numberOf(draft);
    final chosen = await Navigator.of(context).push(
      MaterialPageRoute<Set<String>>(
        builder: (_) => TickPage(
          title: tr('Release serials'),
          about: tr('Tick the serials that go back to free stock.'),
          groups: {
            for (final row in rowsOf(draft['items']))
              if (textsOf(row['serials']) case final serials when serials.isNotEmpty) '${row['item_name']}': serials,
          },
          icon: Icons.lock_open_outlined,
          label: (n) => tr('Release (%(count)s)', {'count': grouped(n)}),
          agreed: (page, ticked, _) => sure(
            page,
            counted(ticked.length, const Phrase('Release 1 serial?'), const Phrase('Release %(n)s serials?')),
            tr('They leave draft #%(number)s and go back to free stock, where anyone can sell them.', {
              'number': number,
            }),
            tr('Release serials'),
            icon: Icons.lock_open_outlined,
          ),
        ),
      ),
    );
    if (chosen == null) return;
    shown.change('/draft/release/', {
      'draft_invoice_id': number,
      'serials': [...chosen],
    }, said: tr('Saved.'));
  }

  Future<void> _cancel(BuildContext context, Shown shown) async {
    final yes = await sure(
      context,
      tr('Cancel this draft?'),
      tr('Everything still reserved is released to free stock. Any tranche already invoiced stays exactly as it is.'),
      tr('Cancel draft'),
      no: tr('Keep it'),
      icon: Icons.block,
    );
    if (!yes) return;
    shown.change('/draft/cancel/', Doc.draft.removal(Doc.draft.numberOf(shown.opened.document)), said: tr('Saved.'));
  }
}
