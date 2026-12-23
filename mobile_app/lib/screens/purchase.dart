import 'package:material_ui/material_ui.dart';

import '../amounts.dart';
import '../api.dart';
import '../deals.dart' show piecesText;
import '../desk.dart';
import '../figures.dart' show rowsOf;
import '../intake.dart';
import '../language.dart';
import '../shipping.dart';
import '../unsaved.dart';
import 'attached.dart' show StoredFiles;
import 'document.dart';
import 'entering.dart';
import 'linked.dart' show BillCost;
import 'parts.dart';
import 'share.dart';
import 'standing.dart';

/// Asks for what stands beside a saved bill: null when that is not known.
Future<Beside?> besideOf(Desk desk, Doc doc, int number) async {
  final lists = desk.carried(doc.key);
  await lists.ask();
  if (!lists.known) return null;
  Future<Json?> asked(String path) async {
    final answer = await desk.session.ask(path);
    return answer.body['ok'] == true ? answer.body : null;
  }

  final screen = doc == Doc.purchase ? 'purchase' : 'opening';
  final [shipping, bill] = await Future.wait([
    lists.shipping == null ? Future.value(const {}) : asked('/landed-cost/lookup/bill-shipping/$number/'),
    lists.sites == null ? Future.value(const {}) : asked('/stock-locations/lookup/bill/$screen/$number/'),
  ]);
  if (shipping == null || bill == null) return null;
  return (shipped: shipping['saved'] is Json ? Shipped(shipping['saved'] as Json) : null, where: bill['bill'] as Json?);
}

/// A saved purchase: what it says, its PDF, and what this user may do to it.
class PurchasePage extends StatelessWidget {
  const PurchasePage({super.key, required this.desk, required this.number, this.opened, this.said});

  final Desk desk;
  final int number;

  /// The purchase, when it has only just been saved, and what to say about it.
  final Opened? opened;
  final String? said;

  @override
  Widget build(BuildContext context) =>
      DocumentPage(desk: desk, doc: Doc.purchase, number: number, opened: opened, said: said, shown: _shown);

  List<Widget> _shown(BuildContext context, Shown shown) {
    final document = shown.opened.document, rows = rowsOf(document['items']);
    final cash = document['Party'] == IntakeEntry.cashVendor;
    final items = Section(
      title: tr('Items'),
      icon: Icons.inventory_2_outlined,
      children: [
        for (final row in rows)
          Piece(
            item: '${row['item_name']}',
            pieces: units(row['qty']),
            price: amount(row['unit_price']),
            serials: [for (final one in rowsOf(row['serials'])) serialText(one)],
          ),
      ],
    );
    return [
      Heading(
        name: cash ? tr('Cash Purchase') : '${document['Party'] ?? ''}',
        about: [
          if (dayIn(document['invoice_date']) case final day?) fullDay(day),
          piecesText(rows.fold(0, (sum, row) => sum + units(row['qty']))),
        ].join(' · '),
        amount: amount(document['total_amount']),
        currency: desk.stage.currency,
      ),
      Fetched<Beside>(
        key: ValueKey(shown.opened.version),
        ask: () => besideOf(desk, Doc.purchase, Doc.purchase.numberOf(document)),
        meanwhile: items,
        shown: (beside) => Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          spacing: 16,
          children: _whole(context, shown, beside, items),
        ),
      ),
    ];
  }

  List<Widget> _whole(BuildContext context, Shown shown, Beside beside, Widget items) {
    final (:opened, :busy, :delete, change: _, again: _) = shown;
    final document = opened.document, stage = desk.stage;
    final shipping = switch ((beside.shipped, desk.carried(Doc.purchase.key).shipping)) {
      (final shipped?, final ways?) => Shipping.of(shipped, ways: ways, vendor: '${document['Party'] ?? ''}'),
      _ => null,
    };
    return [
      if (stage.on('pdf_export.documents'))
        ShareBox(
          desk: desk,
          document: purchasePaper(document, shipping, stage),
          name: purchaseFile(document),
          ticket: opened.ticket,
        ),
      if (desk.mayAdd(Doc.purchase))
        PageButton(Icons.add, tr('New Purchase'), () => start(context, desk, Doc.purchase), busy: busy),
      items,
      if (shipping != null)
        Section(
          title: tr('Shipping'),
          icon: Icons.local_shipping_outlined,
          children: [
            Line(
              shipping.account,
              about: tr('Posted as %(reference)s', {'reference': beside.shipped!.reference}),
              figure: ltr(exact(shipping.total)),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 0, 16, 12),
              child: Text([shipping.said, tr('Shipping is not part of the invoice amount.')].join(' ')),
            ),
          ],
        ),
      BillCost(key: ValueKey((document, 'cost')), desk: desk, number: Doc.purchase.numberOf(document)),
      Standing(key: ObjectKey(document), desk: desk, doc: Doc.purchase, number: Doc.purchase.numberOf(document)),
      StoredFiles(
        key: ValueKey((document, 'files')),
        desk: desk,
        doc: Doc.purchase,
        number: Doc.purchase.numberOf(document),
      ),
      Details(tr('Details'), [
        (tr('Location'), '${beside.where?['location'] ?? ''}'),
        (tr('Description'), '${document['description'] ?? ''}'),
        (tr('Entry By'), '${document['created_by'] ?? ''}'),
      ]),
      if (desk.mayChange(Doc.purchase))
        PageButton(
          Icons.edit_outlined,
          tr('Edit'),
          () => startChange(context, desk, IntakeEntry.edit(desk.session, stage.stock, opened, beside)),
          busy: busy,
        ),
      if (desk.mayDelete(Doc.purchase))
        PageButton(
          Icons.delete_outline,
          tr('Delete'),
          () => delete(
            tr('Delete this Purchase?'),
            also: beside.shipped == null
                ? null
                : tr('Its shipping voucher %(reference)s will be deleted with it.', {
                    'reference': beside.shipped!.reference,
                  }),
          ),
          busy: busy,
          grave: true,
        ),
    ];
  }
}

/// "SN1", or "SN1 (scratched)".
String serialText(Json one) {
  final comment = commentOf(one['comment']);
  return comment.isEmpty ? ltr('${one['serial']}') : '${ltr('${one['serial']}')} (${apart(comment)})';
}
