import 'package:material_ui/material_ui.dart';

import '../amounts.dart';
import '../api.dart';
import '../deals.dart' show Need;
import '../desk.dart';
import '../figures.dart' show rowsOf;
import '../language.dart';
import '../ties.dart';
import '../typed.dart';
import '../unsaved.dart';
import 'entering.dart' show goTo, numbered;
import 'parts.dart';
import 'places.dart' show openDocument;
import 'tying.dart';
import 'voucher_entry.dart' show amountProblem;

/// Which invoices or bills a receipt, a payment or a transfer stands on, and how
/// much of each; and for an invoice or a bill, what stands on it.
class AllocationPage extends StatefulWidget {
  const AllocationPage({super.key, required this.desk, required this.doc, required this.number});

  final Desk desk;
  final Doc doc;
  final int number;

  @override
  State<AllocationPage> createState() => _AllocationPageState();
}

/// The most the website's page has room for; past it one is found by its number.
const _most = 100;

class _AllocationPageState extends State<AllocationPage> with Tying<AllocationPage> {
  @override
  Desk get desk => widget.desk;
  Doc get _doc => widget.doc;
  bool get _voucher => _doc.form;

  @override
  String get address => '/invoice-allocations/${_doc.key}/${widget.number}/';
  @override
  String get kind => 'allocation';
  @override
  bool get form => true;
  @override
  String get title => tr('Allocations');

  final Map<int, Portion> _portions = {};
  Json _page = const {};
  String _find = '';
  bool _full = false;

  bool get _edits => _page['can_edit'] == true;
  bool get _removes => _page['can_remove'] == true;
  Json get _record => _page['record'] as Json? ?? const {};

  /// Sales or purchases.
  Doc get _side => Doc.of('${_record['document_kind']}') ?? Doc.sale;
  Doc get _of => _voucher ? _side : _doc;

  @override
  void filled(Json page) {
    _page = page;
    final options = rowsOf(page['options']);
    _full = options.length >= _most;
    // One that was found by its number, and is typed for, is not among them.
    _portions.removeWhere((id, one) => !one.touched && options.every((row) => units(row['id']) != id));
    options.forEach(_add);
  }

  void _add(Json row) => _portions.update(units(row['id']), (one) => one..renew(row), ifAbsent: () => Portion(row));

  @override
  bool get typed => _portions.values.any((one) => one.touched);

  @override
  void forget() {
    for (final one in _portions.values) {
      one.typed = priceText(one.mine);
    }
  }

  @override
  void saved() => forget();

  bool get _corrects => _portions.values.any((one) => one.other && one.mine > 0);

  /// What the voucher has left once this is saved.
  int get _left => amount(_record['available']) + _portions.values.fold(0, (sum, one) => sum + one.mine - one.now);

  @override
  List<Need> get needs => [
    for (final one in _portions.values)
      if (_problem(one, tried: true) case final problem?) (text: '${numbered(_of, one.id)}: $problem', spot: one),
    if (!typed) (text: tr('Nothing was changed.'), spot: nowhere),
    if (_left < 0)
      (
        text: tr('That is more than what is left on this voucher.'),
        spot: _portions.values.where((one) => one.now > one.mine).firstOrNull ?? nowhere,
      ),
    if (_corrects && reason.text.trim().isEmpty) (text: tr('Enter a reason for the change.'), spot: reason),
  ];

  static String? _problem(Portion one, {required bool tried}) =>
      amountProblem(one.problem, tried: tried) ??
      (one.over ? tr('At most %(amount)s', {'amount': exact(one.limit)}) : null);

  @override
  Json get data => allocationForm(_portions.values, reason.text);

  @override
  ({String label, String about, String figure})? get bar => _edits && _portions.isNotEmpty
      ? (label: tr('Save allocations'), about: tr('Remaining after save'), figure: ltr(exact(_left)))
      : _removes
      ? (
          label: tr('Remove'),
          about: tr('Remove the ticked allocations'),
          figure: grouped(_portions.values.where((one) => one.other).length),
        )
      : null;

  @override
  void show(Object spot) {
    if (spot == reason) return showReason();
    if (spot is! Portion) return;
    if (_shown.every((one) => one != spot)) setState(() => _find = '');
    WidgetsBinding.instance.addPostFrameCallback((_) {
      final box = GlobalObjectKey<TieBoxState>(spot).currentState;
      if (mounted) goTo(box?.context, box?.focus);
    });
  }

  Iterable<Portion> get _shown =>
      _find.isEmpty ? _portions.values : _portions.values.where((one) => '${one.id}'.startsWith(_find));

  /// Looks among those that are here as the number is typed; asks the server for
  /// one only when it has more of them than it sent.
  Future<void> _look(String typed) async {
    final wanted = latin(typed).replaceAll(RegExp('[^0-9]'), '');
    setState(() => _find = wanted);
    if (!_full || wanted.isEmpty || _portions.containsKey(int.tryParse(wanted))) return;
    try {
      final answer = await desk.session.ask(address, query: {'document': wanted});
      if (mounted && answer.done) setState(() => rowsOf(answer.body['options']).forEach(_add));
    } on NoAnswer {
      // Those that are here are shown.
    }
  }

  void _open(Doc doc, int number) => openDocument(context, desk, doc, number);

  @override
  List<Widget> body(BuildContext context, Json page) {
    final record = _record, active = rowsOf(page['active']), history = rowsOf(page['history']);
    Line figure(String name, String field, {bool strong = false, Tone? tone}) =>
        Line(name, figure: ltr(exact(amount(record[field]))), strong: strong, tone: tone);
    // Those in the list above have their amount there.
    final others = active.where((one) => !_portions.containsKey(units(one['id']))).toList();
    return [
      if (page['enabled'] != true)
        Notice(
          active.isNotEmpty
              ? tr(
                  'Invoice allocation is disabled for this company. A saved allocation can only be removed, on the page of its receipt, payment or contra entry.',
                )
              : tr('Allocations are read-only while invoice allocation is disabled for this company.'),
          tone: Tone.plain,
        ),
      if (record.isNotEmpty)
        Section(
          title: numbered(_doc, widget.number),
          icon: Icons.receipt_long_outlined,
          about: fullDay('${record['posted_on']}'),
          children: [
            ListTile(title: Text('${record['party_name'] ?? ''}'), leading: const Stamp(Icons.person_outline)),
            if (_voucher)
              figure(tr('Voucher total'), 'amount')
            else ...[
              figure(tr('Original total'), 'total_amount'),
              if (amount(record['returned_amount']) != 0) figure(tr('Returns'), 'returned_amount'),
            ],
            figure(tr('Applied'), 'applied'),
            if (_voucher)
              figure(tr('Available'), 'available', strong: true)
            else if (record['verified'] == true)
              figure(
                tr('Amount due'),
                'available',
                strong: true,
                tone: amount(record['available']) == 0
                    ? null
                    : _doc == Doc.sale
                    ? Tone.good
                    : Tone.bad,
              )
            else
              Line(tr('Status'), figure: tr('Unverified')),
          ],
        ),
      if (_edits) ...[
        Titled(tr('Apply this voucher'), icon: Icons.rule),
        if (_portions.isEmpty)
          Notice(tr('There are no verified outstanding documents to apply this voucher to.'), tone: Tone.plain)
        else ...[
          if (_portions.length > 5) FindBox(tr('Find an invoice or bill by number'), _look),
          for (final one in _shown) _card(context, one),
          if (_shown.isEmpty) Nothing(tr('No entries match this query.'), icon: Icons.search_off),
        ],
      ],
      if (_removes)
        Section(
          title: tr('Remove saved allocations'),
          icon: Icons.link_off,
          children: [
            for (final one in _portions.values)
              CheckboxListTile(
                value: one.other,
                onChanged: (gone) => change(() => one.typed = gone! ? '' : priceText(one.mine)),
                title: Text(numbered(_of, one.id)),
                subtitle: Text('${fullDay('${one.row['posted_on']}')} · ${ltr(exact(one.mine))}'),
              ),
          ],
        ),
      if (_corrects)
        reasonBox(tr('Reason for correction'), tr('Required when changing or removing a saved allocation')),
      if (others.isNotEmpty || !_edits && !_removes)
        Section(
          title: tr('Current allocations'),
          icon: Icons.link,
          children: [
            for (final one in others)
              if (Doc.of('${one['kind']}') case final doc?)
                Line(
                  numbered(doc, units(one['id'])),
                  figure: ltr(exact(amount(one['amount']))),
                  tap: () => _open(doc, units(one['id'])),
                ),
            if (others.isEmpty) Nothing(tr('No current allocations to display.'), icon: Icons.link_off),
          ],
        ),
      if (history.isNotEmpty)
        Past(
          title: tr('Allocation history'),
          lines: [
            for (final one in history)
              Line(
                numbered(Doc.of('${one['kind']}') ?? _side, units(one['id'])),
                about: [
                  [
                    fullDay('${one['date']}'),
                    if (one['actor'] != null) '${tr('User ID')} ${ltr('${one['actor']}')}',
                  ].join(' · '),
                  if ('${one['reason'] ?? ''}'.isNotEmpty) written('${one['reason']}'),
                ].join('\n'),
                figure: ltr(exact(amount(one['new']))),
                below: '${tr('Previous')} ${ltr(exact(amount(one['old'])))}',
              ),
          ],
        ),
    ];
  }

  Widget _card(BuildContext context, Portion one) {
    final row = one.row, theme = Theme.of(context), quiet = theme.colorScheme.onSurfaceVariant;
    return Card(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(16, 4, 16, 16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          spacing: 8,
          children: [
            Row(
              children: [
                Expanded(
                  child: Text(
                    '${numbered(_of, one.id)} · ${shortDay('${row['posted_on']}')}',
                    style: theme.textTheme.titleSmall,
                  ),
                ),
                IconButton(
                  onPressed: () => _open(_of, one.id),
                  tooltip: tr('Open'),
                  color: theme.colorScheme.primary,
                  icon: const Icon(Icons.open_in_new, size: 20),
                ),
              ],
            ),
            Text(
              [
                '${tr('Due')} ${ltr(exact(amount(row['due'])))}',
                '${tr('Original total')} ${ltr(exact(amount(row['total'])))}',
                if (amount(row['returned']) != 0) '${tr('Returns')} ${ltr(exact(amount(row['returned'])))}',
                if (amount(row['applied']) != 0) '${tr('Applied overall')} ${ltr(exact(amount(row['applied'])))}',
              ].join(' · '),
              style: theme.textTheme.bodySmall?.copyWith(color: quiet),
            ),
            TieBox(
              key: GlobalObjectKey<TieBoxState>(one),
              text: one.typed,
              changed: (text) => change(() => one.typed = text),
              label: tr('Apply from this voucher'),
              problem: _problem(one, tried: tried),
              all: () => priceText([_left + one.now, one.limit].reduce((a, b) => a < b ? a : b).clamp(0, one.limit)),
            ),
          ],
        ),
      ),
    );
  }
}

/// What was changed before: the last few, and the rest on a tap.
class Past extends StatefulWidget {
  const Past({super.key, required this.title, required this.lines});

  final String title;
  final List<Widget> lines;

  @override
  State<Past> createState() => _PastState();
}

class _PastState extends State<Past> {
  static const _few = 3;
  bool _all = false;

  @override
  Widget build(BuildContext context) => Section(
    title: widget.title,
    icon: Icons.history,
    children: [
      ...widget.lines.take(_all ? widget.lines.length : _few),
      if (!_all && widget.lines.length > _few)
        MoreLine(tr('Show all %(n)s', {'n': widget.lines.length}), () => setState(() => _all = true), down: true),
    ],
  );
}
