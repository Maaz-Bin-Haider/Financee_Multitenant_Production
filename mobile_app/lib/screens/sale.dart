import 'package:material_ui/material_ui.dart';

import '../amounts.dart';
import '../api.dart';
import '../deals.dart' show piecesText;
import '../desk.dart';
import '../figures.dart' show rowsOf;
import '../language.dart';
import '../sale.dart';
import '../unsaved.dart';
import 'document.dart';
import 'entering.dart';
import 'parts.dart';
import 'sale_entry.dart';
import 'share.dart';

/// A saved sale: what it says, its PDF, and what this user may do to it.
class SalePage extends StatelessWidget {
  const SalePage({super.key, required this.desk, required this.number, this.opened, this.said});

  final Desk desk;
  final int number;

  /// The sale, when it has only just been saved, and what to say about it.
  final Opened? opened;
  final String? said;

  @override
  Widget build(BuildContext context) =>
      DocumentPage(desk: desk, doc: Doc.sale, number: number, opened: opened, said: said, shown: _shown);

  List<Widget> _shown(BuildContext context, Shown shown) {
    final (:opened, :busy, :delete) = shown;
    final document = opened.document, stage = desk.stage, paid = paidOf(document), printed = document['pdf_notes'];
    final rows = rowsOf(document['items']);
    final pieces = rows.fold(0, (sum, row) => sum + units(row['qty']));
    final cash = document['Party'] == cashParty;
    return [
      Heading(
        name: cash ? tr('Cash Sale') : '${document['Party'] ?? ''}',
        about: [
          if (dayIn(document['invoice_date']) case final day?) fullDay(day),
          piecesText(pieces),
          if (cash && paid.isEmpty) tr('Cash'),
        ].join(' · '),
        amount: amount(document['total_amount']),
        currency: stage.currency,
      ),
      if (stage.on('pdf_export.documents')) SalePaper(key: ValueKey(opened.version), desk: desk, opened: opened),
      if (desk.mayAdd(Doc.sale))
        PageButton(Icons.add, tr('New Sale'), () => start(context, desk, newSale(desk)), busy: busy),
      Section(
        title: tr('Items'),
        icon: Icons.inventory_2_outlined,
        children: [for (final row in rows) ..._item(context, row)],
      ),
      if (paid.isNotEmpty)
        Section(
          title: tr('Payment breakdown'),
          icon: Icons.account_balance_wallet_outlined,
          children: [
            for (final one in paid) Line(one.how, about: one.reference, figure: ltr(exact(one.amount))),
            Line(tr('Balance due'), figure: ltr('0'), strong: true),
          ],
        ),
      if (printed is Json)
        Details(tr('Notes on the PDF'), icon: Icons.picture_as_pdf_outlined, [
          (tr('Note'), '${printed['note'] ?? ''}'),
          for (final text in rowsOf(printed['texts'])) ('${text['title']}', '${text['body']}'),
        ]),
      Details(tr('Details'), [
        (tr('Description'), '${document['description'] ?? ''}'),
        (tr('Entry By'), '${document['created_by'] ?? ''}'),
      ]),
      if (desk.mayChange(Doc.sale))
        PageButton(Icons.edit_outlined, tr('Edit'), () => changeSale(context, desk, opened), busy: busy),
      // A sale paid by bank stays, as on the website.
      if (desk.mayDelete(Doc.sale) && paid.isEmpty)
        PageButton(Icons.delete_outline, tr('Delete'), () => delete(tr('Delete this Sale?')), busy: busy, grave: true),
    ];
  }

  /// An item at a price, with its serials under it.
  List<Widget> _item(BuildContext context, Json row) {
    final price = amount(row['unit_price']), pieces = units(row['qty']);
    final serials = [
      for (final one in (row['serials'] ?? row['notes']) as List? ?? const [])
        if ('${one ?? ''}'.trim().isNotEmpty) ltr('$one'),
    ];
    return [
      Line(
        '${row['item_name']}',
        about: ltr('${grouped(pieces)} × ${exact(price)}'),
        figure: ltr(exact(price * pieces)),
      ),
      if (serials.isNotEmpty)
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 0, 16, 12),
          child: Align(
            alignment: AlignmentDirectional.centerStart,
            child: SelectableText(serials.join(', '), style: Theme.of(context).textTheme.bodySmall),
          ),
        ),
    ];
  }
}

/// The PDF of a sale. The company's own lines and the customer's come from the
/// server first, as on the website: an invoice is never made without them.
class SalePaper extends StatefulWidget {
  const SalePaper({super.key, required this.desk, required this.opened});

  final Desk desk;
  final Opened opened;

  @override
  State<SalePaper> createState() => _SalePaperState();
}

class _SalePaperState extends State<SalePaper> {
  Json? _details;
  bool _failed = false;

  @override
  void initState() {
    super.initState();
    _ask();
  }

  Future<void> _ask() async {
    Json? details;
    try {
      final party = '${widget.opened.document['Party'] ?? ''}';
      final answer = await widget.desk.session.ask('/sale/invoice-pdf/', query: {'party': party});
      if (answer.done) details = answer.body;
    } on NoAnswer {
      // Told below.
    }
    if (!mounted) return;
    setState(() {
      _details = details;
      _failed = details == null;
    });
  }

  @override
  Widget build(BuildContext context) => switch (_details) {
    null when _failed => Retry(() {
      setState(() => _failed = false);
      _ask();
    }, text: tr('The PDF could not be made. Check your connection and try again.')),
    null => const Waiting(),
    final details => ShareBox(
      desk: widget.desk,
      document: salePaper(widget.opened.document, details, widget.desk.stage),
      name: saleFile(widget.opened.document),
      ticket: widget.opened.ticket,
    ),
  };
}
