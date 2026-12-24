import 'package:material_ui/material_ui.dart';

import '../amounts.dart';
import '../api.dart';
import '../desk.dart';
import '../figures.dart' show rowsOf;
import '../language.dart';
import '../unsaved.dart';
import '../vouchers.dart';
import 'attached.dart' show StoredFiles;
import 'document.dart';
import 'entering.dart';
import 'parts.dart';
import 'places.dart' show openPage;
import 'share.dart';
import 'standing.dart';

/// The ones that were saved together with one, and stand with it still; null
/// where it stands alone. Inside a list, as "none" is an answer too.
Future<List<Json>?> _togetherWith(Desk desk, Doc doc, int number) async {
  final answer = await desk.session.ask(doc.groupAt, query: {'current_id': '$number'});
  if (answer.code != 200 || !answer.body.containsKey('group')) return null;
  return [if (answer.body['group'] case final Json group) group];
}

/// A saved receipt, payment or transfer: what it says, its slip, what it is
/// for, and what this user may do to it.
class VoucherPage extends StatelessWidget {
  const VoucherPage({
    super.key,
    required this.desk,
    required this.doc,
    required this.number,
    this.opened,
    this.said,
    this.offer = false,
  });

  final Desk desk;
  final Doc doc;
  final int number;

  /// The entry, when it has only just been saved, and what to say about it.
  final Opened? opened;
  final String? said;

  /// Whether to ask, of a new expense, which stock it was spent on.
  final bool offer;

  @override
  Widget build(BuildContext context) =>
      DocumentPage(desk: desk, doc: doc, number: number, opened: opened, said: said, shown: _shown);

  List<Widget> _shown(BuildContext context, Shown shown) {
    final (:opened, :busy, :delete, change: _, again: _) = shown;
    final document = opened.document, stage = desk.stage, number = doc.numberOf(document);
    final day = dayIn(document[doc.dated]) ?? '', note = '${document['description'] ?? ''}';
    return [
      Heading(
        name: whom(doc.namesIn(document)),
        about: day.isEmpty ? '' : fullDay(day),
        amount: amount(document[doc.amount]),
        currency: stage.currency,
        tone: doc.tone,
      ),
      if (document['entry_group_id'] != null)
        _Together(key: ValueKey((document, 'together')), desk: desk, doc: doc, number: number, opened: opened),
      if (stage.on('pdf_export.documents'))
        ShareBox(
          key: ValueKey((document, 'slip')),
          desk: desk,
          document: slip(doc, doc.namesIn(document), day, [
            (number: number, amount: document[doc.amount], note: note),
          ], stage),
          name: slipFile(doc, [number]),
          ticket: opened.ticket,
        ),
      if (desk.mayAdd(doc)) PageButton(Icons.add, doc.fresh.now, () => start(context, desk, doc), busy: busy),
      Standing(
        key: ValueKey((document, 'standing')),
        desk: desk,
        doc: doc,
        number: number,
        offer: offer && number == this.number,
      ),
      StoredFiles(key: ValueKey((document, 'files')), desk: desk, doc: doc, number: number),
      Details(tr('Details'), [
        (tr('Description'), note.replaceAll('\r\n', '\n')),
        (tr('Reference'), '${document['reference_no'] ?? ''}'),
        (tr('Entry By'), '${document['created_by'] ?? ''}'),
      ]),
      if (desk.mayChange(doc))
        PageButton(
          Icons.edit_outlined,
          tr('Edit'),
          () => startChange(context, desk, MoneyEntry.edit(doc, opened)),
          busy: busy,
        ),
      if (desk.mayDelete(doc))
        PageButton(Icons.delete_outline, tr('Delete'), () => delete(doc.deleteWord.now), busy: busy, grave: true),
    ];
  }
}

/// The way from one to all it was saved with.
class _Together extends StatefulWidget {
  const _Together({super.key, required this.desk, required this.doc, required this.number, required this.opened});

  final Desk desk;
  final Doc doc;
  final int number;
  final Opened opened;

  @override
  State<_Together> createState() => _TogetherState();
}

class _TogetherState extends State<_Together> {
  Json? _group;

  @override
  void initState() {
    super.initState();
    _ask();
  }

  Future<void> _ask() async {
    try {
      final found = await _togetherWith(widget.desk, widget.doc, widget.number);
      if (mounted) setState(() => _group = found?.firstOrNull);
    } on NoAnswer {
      // The entry itself is there.
    }
  }

  @override
  Widget build(BuildContext context) => switch (_group) {
    null => const SizedBox.shrink(),
    final group => Card(
      clipBehavior: Clip.antiAlias,
      child: ListTile(
        leading: const Stamp(Icons.layers_outlined),
        title: Text(widget.doc.togetherText(group)),
        trailing: const Icon(Icons.chevron_right),
        onTap: () => openPage(context, TogetherPage(desk: widget.desk, doc: widget.doc, number: widget.number)),
      ),
    ),
  };
}

/// Several that were saved together: what they come to, one slip for all, and
/// the way to change or delete all of them at once.
class TogetherPage extends StatelessWidget {
  const TogetherPage({super.key, required this.desk, required this.doc, required this.number, this.opened, this.said});

  final Desk desk;
  final Doc doc;

  /// Of any one of them.
  final int number;
  final Opened? opened;
  final String? said;

  @override
  Widget build(BuildContext context) => DocumentPage(
    desk: desk,
    doc: doc,
    number: number,
    title: doc.past.now,
    opened: opened,
    said: said,
    shown: (context, shown) => [
      Fetched<List<Json>>(
        key: ObjectKey(shown.opened.document),
        ask: () => _togetherWith(desk, doc, number),
        shown: (found) => Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          spacing: 16,
          children: switch (found.firstOrNull) {
            null => _alone(context),
            final group => _all(context, shown, group),
          },
        ),
      ),
    ],
  );

  void _open(BuildContext context, int number) => openPage(context, VoucherPage(desk: desk, doc: doc, number: number));

  /// The others were deleted since, or got another party or day.
  List<Widget> _alone(BuildContext context) => [
    Notice(tr('It does not stand together with others any more.'), tone: Tone.plain),
    PageButton(Icons.receipt_long_outlined, numbered(doc, number), () => _open(context, number)),
  ];

  List<Widget> _all(BuildContext context, Shown shown, Json group) {
    final (:opened, :busy, :delete, change: _, again: _) = shown;
    final stage = desk.stage, entries = rowsOf(group['entries']), day = '${group['entry_date']}';
    final names = ['${group['party_name']}', if (doc.to != null) '${group['to_party_name']}'];
    final count = {'count': entries.length};
    return [
      Heading(
        name: whom(names),
        about: [fullDay(day), tr('%(count)s entries', count)].join(' · '),
        amount: amount(group['total']),
        currency: stage.currency,
        tone: doc.tone,
      ),
      if (stage.on('pdf_export.documents'))
        ShareBox(
          desk: desk,
          document: slip(doc, names, day, [
            for (final one in entries)
              (number: units(one['entry_id']), amount: one['amount'], note: '${one['note'] ?? ''}'),
          ], stage),
          name: slipFile(doc, [for (final one in entries) units(one['entry_id'])]),
          ticket: opened.ticket,
        ),
      if (desk.mayAdd(doc)) PageButton(Icons.add, doc.fresh.now, () => start(context, desk, doc), busy: busy),
      Section(
        title: doc.past.now,
        icon: Icons.layers_outlined,
        children: [
          for (final one in entries)
            Line(
              numbered(doc, units(one['entry_id'])),
              about: written('${one['note'] ?? ''}'.replaceAll('\r\n', '\n').trim()),
              figure: ltr(exact(amount(one['amount']))),
              tone: doc.tone,
              tap: () => _open(context, units(one['entry_id'])),
            ),
        ],
      ),
      if (desk.mayChange(doc))
        PageButton(
          Icons.edit_outlined,
          tr('Edit all %(count)s', count),
          () => startChange(context, desk, MoneyEntry.all(doc, opened, group)),
          busy: busy,
        ),
      if (desk.mayDelete(doc))
        PageButton(
          Icons.delete_outline,
          tr('Delete all'),
          () => delete(
            tr('Delete all %(count)s entries?', count),
            also: [
              '${whom(names)}.',
              tr('Total: %(total)s (%(count)s entries)', {...count, 'total': exact(amount(group['total']))}),
            ].join('\n'),
            data: {
              'action': 'delete_group',
              doc.sent: doc.numberOf(opened.document),
              'group_version': '${group['version']}',
            },
          ),
          busy: busy,
          grave: true,
        ),
    ];
  }
}
