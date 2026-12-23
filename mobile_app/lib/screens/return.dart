import 'package:material_ui/material_ui.dart';

import '../amounts.dart';
import '../deals.dart' show piecesText;
import '../desk.dart';
import '../drafts.dart' show DraftReturnEntry;
import '../figures.dart' show rowsOf;
import '../language.dart';
import '../returns.dart';
import '../unsaved.dart';
import 'attached.dart' show StoredFiles;
import 'document.dart';
import 'entering.dart';
import 'parts.dart';
import 'places.dart' show openDocument;
import 'share.dart';

/// What the return of a deal in cash is called.
String cashTitle(Doc doc) => fromCustomer(doc) ? tr('Cash Sale Return') : tr('Cash Purchase Return');

/// A saved return: what it says, its PDF, and what this user may do to it.
class ReturnPage extends StatelessWidget {
  const ReturnPage({super.key, required this.desk, required this.doc, required this.number, this.opened, this.said});

  final Desk desk;
  final Doc doc;
  final int number;

  /// The return, when it has only just been saved, and what to say about it.
  final Opened? opened;
  final String? said;

  @override
  Widget build(BuildContext context) =>
      DocumentPage(desk: desk, doc: doc, number: number, opened: opened, said: said, shown: _shown);

  List<Widget> _shown(BuildContext context, Shown shown) {
    final (:opened, :busy, :delete, change: _, again: _) = shown;
    final document = opened.document, stage = desk.stage, party = ReturnEntry.partyOf(doc, document);
    final refunds = refundsOf(document), source = fromCustomer(doc) ? Doc.sale : Doc.purchase;
    return [
      Heading(
        name: party == ReturnEntry.cashOf(doc) ? cashTitle(doc) : party,
        about: [
          if (dayIn(document[doc.dated]) case final day?) fullDay(day),
          piecesText(piecesBack(document)),
        ].join(' · '),
        amount: amountBack(doc, document),
        currency: stage.currency,
      ),
      // The website has no paper of a single draft return.
      if (doc != Doc.draftReturn && stage.on('pdf_export.documents'))
        ShareBox(
          key: ValueKey(opened.version),
          desk: desk,
          document: returnPaper(doc, document, stage),
          name: returnFile(doc, document),
          ticket: opened.ticket,
        ),
      if (desk.mayAdd(doc)) PageButton(Icons.add, tr('New Return'), () => start(context, desk, doc), busy: busy),
      Section(
        title: tr('Items'),
        icon: Icons.inventory_2_outlined,
        children: [
          for (final MapEntry(key: (item, price), value: serials) in _bySerial(document).entries)
            Piece(item: item, pieces: serials.length, price: price, serials: serials),
          for (final row in rowsOf(document['lines']))
            if (units(row[ReturnEntry.sourceIn(doc)]) case final from)
              Line(
                choiceText(doc, from, '${row['item_name']}'),
                about: switch (cents(row['unit_price'])) {
                  final price? => ltr('${grouped(units(row['qty']))} × ${exact(price)}'),
                  null => piecesText(units(row['qty'])),
                },
                figure: ltr(exact(amount(row['amount']))),
                tap: desk.maySee(source) ? () => openDocument(context, desk, source, from) : null,
              ),
        ],
      ),
      if (refunds.isNotEmpty)
        Section(
          title: tr('Refund breakdown'),
          icon: Icons.account_balance_wallet_outlined,
          children: [for (final one in refunds) Line(one.how, about: one.reference, figure: ltr(exact(one.amount)))],
        ),
      if (units(document['draft_invoice_id']) case final draft when draft > 0)
        Section(
          title: tr('From draft'),
          icon: Icons.edit_note,
          children: [
            Line(
              numbered(Doc.draft, draft),
              tap: desk.maySee(Doc.draft) ? () => openDocument(context, desk, Doc.draft, draft) : null,
            ),
          ],
        ),
      StoredFiles(key: ValueKey((document, 'files')), desk: desk, doc: doc, number: doc.numberOf(document)),
      Details(tr('Details'), [
        (tr('Description'), '${document['description'] ?? ''}'),
        (tr('Entry By'), '${document['created_by'] ?? ''}'),
      ]),
      if (desk.mayChange(doc))
        PageButton(
          Icons.edit_outlined,
          tr('Edit'),
          () => startChange(
            context,
            desk,
            doc == Doc.draftReturn
                ? DraftReturnEntry.edit(desk.session, opened)
                : ReturnEntry.edit(desk.session, doc, stage.stock, opened),
          ),
          busy: busy,
        ),
      // One that was paid back through a bank stays, as on the website.
      if (desk.mayDelete(doc) && refunds.isEmpty)
        PageButton(
          Icons.delete_outline,
          tr('Delete'),
          () => switch (doc) {
            Doc.draftReturn => delete(
              tr('Delete this return?'),
              also: tr("The serials go back to the customer's sale and leave free stock again."),
            ),
            Doc.saleReturn => delete(tr('This sale return will be permanently deleted!')),
            _ => delete(tr('This purchase return will be permanently deleted!')),
          },
          busy: busy,
          grave: true,
        ),
    ];
  }

  /// The serials of each item at each price, in the order they came back.
  Map<(String, int), List<String>> _bySerial(Map<String, dynamic> document) {
    final groups = <(String, int), List<String>>{};
    for (final row in rowsOf(document['items'])) {
      final key = ('${row['item_name'] ?? ''}', amount(row[ReturnEntry.priceIn(doc)]));
      groups.putIfAbsent(key, () => []).add(ltr('${row['serial_number']}'));
    }
    return groups;
  }
}
