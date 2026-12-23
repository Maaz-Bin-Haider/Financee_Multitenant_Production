import 'package:material_ui/material_ui.dart';

import '../amounts.dart';
import '../api.dart';
import '../deals.dart' show Need, alreadyThere;
import '../desk.dart';
import '../figures.dart' show rowsOf;
import '../language.dart';
import '../serials.dart';
import '../session.dart' show Stock;
import '../ties.dart';
import '../typed.dart';
import '../unsaved.dart';
import 'allocation.dart' show Past;
import 'entering.dart' show goTo, numbered;
import 'entry_parts.dart';
import 'parts.dart';
import 'places.dart' show openDocument;
import 'tying.dart';
import 'voucher_entry.dart' show amountProblem;

/// The stock an expense was spent on: a whole purchase bill, or particular
/// serials (landed_cost/). It posts nothing; reports show the final cost.
class LinkedPage extends StatefulWidget {
  const LinkedPage({super.key, required this.desk, required this.doc, required this.number});

  final Desk desk;
  final Doc doc;
  final int number;

  @override
  State<LinkedPage> createState() => _LinkedPageState();
}

/// The three things the page can save, one at a time, as on the website.
enum _Part { bill, serials, now }

/// "Purchase bill #11".
String _billName(Object? opening, Object? id) =>
    '${opening == true ? tr('Opening stock') : tr('Purchase bill')} ${ltr('#${units(id)}')}';

String? _stateWord(Object? state) => switch (state) {
  'in_stock' => tr('In stock'),
  'sold' => tr('Sold'),
  'returned' => tr('Returned to vendor'),
  _ => null,
};

class _LinkedPageState extends State<LinkedPage> with Tying<LinkedPage> {
  @override
  Desk get desk => widget.desk;
  Doc get _doc => widget.doc;
  @override
  String get address => '/landed-cost/${_doc.key}/${widget.number}/';
  @override
  String get kind => 'linked_expense';
  @override
  String get title => tr('Attach to stock');

  Json _page = const {};
  _Part _part = _Part.bill;
  final Map<String, Attached> _links = {};

  Json get _voucher => _page['voucher'] as Json? ?? const {};
  int get _remaining => amount(_voucher['remaining']);
  bool get _adds => _page['can_add'] == true;
  bool get _edits => _page['can_edit'] == true;
  bool get _removes => _page['can_remove'] == true;
  Iterable<Attached> get _changed => _links.values.where((one) => one.byHand && one.other);

  /// A company that keeps serials shares over these; others over pieces.
  bool get _quantity => desk.stage.stock == Stock.quantity;
  String get _shareWord => desk.stage.stock == Stock.serial ? tr('Share between serials') : tr('Share between pieces');

  // A bill.
  final _findAt = GlobalKey();
  final _find = FocusNode();
  final _billBox = GlobalKey<TieBoxState>();
  String _wanted = '';
  int _looking = 0;
  List<Json>? _bills;
  bool _lost = false;
  Json? _bill;
  String _amount = '';
  bool _byValue = false;
  Json? _shares;

  // Particular serials.
  final _serial = FocusNode();
  final _serialBox = GlobalKey<SerialBoxState>();
  final _eachBox = GlobalKey<TieBoxState>();
  final List<Json> _serials = [];
  final Map<String, String> _figures = {};
  String _spread = '';
  bool _each = false;

  @override
  void dispose() {
    _find.dispose();
    _serial.dispose();
    super.dispose();
  }

  @override
  void filled(Json page) {
    final first = _page.isEmpty;
    _page = page;
    final rows = {for (final row in rowsOf(_voucher['links'])) Attached(row).id: row};
    _links.removeWhere((id, _) => !rows.containsKey(id));
    rows.forEach((id, row) => _links.update(id, (one) => one..renew(row), ifAbsent: () => Attached(row)));
    if (first || !_parts.contains(_part)) _part = _parts.first;
  }

  List<_Part> get _parts => [
    if (_adds) _Part.bill,
    if (_adds && !_quantity) _Part.serials,
    if (!_adds || _links.isNotEmpty) _Part.now,
  ];

  bool _typedIn(_Part part) => switch (part) {
    _Part.bill => _bill != null,
    _Part.serials => _serials.isNotEmpty,
    _Part.now => _links.values.any((one) => one.byHand && one.touched),
  };

  @override
  bool get typed => _Part.values.any(_typedIn);

  void _forget(_Part part) {
    switch (part) {
      case _Part.bill:
        _bill = _shares = null;
        _amount = '';
      case _Part.serials:
        _serials.clear();
        _figures.clear();
        _spread = '';
      case _Part.now:
        for (final one in _links.values) {
          one
            ..typed = exact(one.was)
            ..byValue = one.row['share_method'] == 'value';
        }
    }
  }

  @override
  void forget() => _Part.values.forEach(_forget);
  @override
  void saved() => _forget(_part);

  // ── What is saved ──

  int get _toAttach => switch (_part) {
    _Part.bill => priceOf(_amount).cents,
    _Part.serials => _figures.values.fold(0, (sum, one) => sum + priceOf(one).cents),
    _Part.now => _links.values.where((one) => one.byHand).fold(0, (sum, one) => sum + one.now - one.was),
  };

  String get _amountNeeded => tr('Enter an amount greater than zero, with at most two decimals.');
  String get _over => tr('That is more than what is left on this voucher.');

  @override
  List<Need> get needs => switch (_part) {
    _Part.bill => [
      if (_bill == null)
        (text: tr('Find the bill and tap it.'), spot: _find)
      else if (priceOf(_amount).problem != null)
        (text: _amountNeeded, spot: _billBox)
      else if (_toAttach > _remaining)
        (text: _over, spot: _billBox),
    ],
    _Part.serials => [
      if (_serials.isEmpty)
        (text: tr('Scan or paste at least one serial.'), spot: _serial)
      else if (_serials.any((one) => priceOf(_figures['${one['serial']}'] ?? '').problem != null))
        (text: _amountNeeded, spot: _eachBox)
      else if (_toAttach > _remaining)
        (text: _over, spot: _eachBox),
    ],
    _Part.now => [
      for (final one in _links.values)
        if (one.byHand && one.problem != null) (text: _amountNeeded, spot: one),
      if (!_typedIn(_Part.now)) (text: tr('Nothing was changed.'), spot: nowhere),
      if (_toAttach > 0 && _toAttach > _remaining) (text: _over, spot: _changed.firstOrNull ?? nowhere),
      if (_changed.isNotEmpty && reason.text.trim().isEmpty) (text: tr('Enter a reason for the change.'), spot: reason),
    ],
  };

  @override
  Json get data => {
    'links': switch (_part) {
      _Part.bill => [billLink(units(_bill!['id']), _toAttach, byValue: _byValue)],
      _Part.serials => [
        for (final one in _serials) serialLink('${one['serial']}', priceOf(_figures['${one['serial']}']!).cents),
      ],
      _Part.now => [for (final one in _changed) one.change],
    },
    'reason': _part == _Part.now ? reason.text.trim() : '',
  };

  @override
  ({String label, String about, String figure})? get bar {
    final about = tr('Not attached'), figure = ltr(exact(_remaining - _toAttach));
    return switch (_part) {
      _Part.bill when _adds => (label: tr('Attach to this bill'), about: about, figure: figure),
      _Part.serials when _adds => (label: tr('Attach to these serials'), about: about, figure: figure),
      _Part.now when (_edits || _removes) && _links.values.any((one) => one.byHand) => (
        label: tr('Save changes'),
        about: about,
        figure: figure,
      ),
      _ => null,
    };
  }

  @override
  void show(Object spot) {
    switch (spot) {
      case FocusNode():
        goTo(spot == _find ? _findAt.currentContext : _serialBox.currentContext, spot);
      case final GlobalKey<TieBoxState> box:
        goTo(box.currentContext, box.currentState?.focus);
      case final Attached one:
        final box = GlobalObjectKey<TieBoxState>(one).currentState;
        goTo(box?.context, box?.focus);
      default:
        if (spot == reason) showReason();
    }
  }

  @override
  Future<void> save() async {
    // What was typed into the box for serials and not added is meant too.
    if (_part == _Part.serials && !(await _serialBox.currentState?.finish() ?? true)) return;
    if (mounted) await super.save();
  }

  // ── A bill ──

  Future<void> _look(String typed) async {
    final looking = ++_looking;
    _wanted = typed.trim();
    if (_wanted.isEmpty) return setState(() => _bills = null);
    Answer? answer;
    try {
      answer = await desk.session.ask('${address}lookup/bills/', query: {'q': latin(_wanted)});
    } on NoAnswer {
      // Told below.
    }
    if (!mounted || looking != _looking) return;
    setState(() {
      _lost = answer?.flag('ok') != true;
      if (!_lost) _bills = rowsOf(answer!.body['bills']);
    });
  }

  void _choose(Json bill) {
    FocusScope.of(context).unfocus();
    change(() {
      _bill = bill;
      _amount = priceText(_remaining);
    });
    _preview();
  }

  int _previewing = 0;

  /// The server shares the amount out; nothing is worked out here.
  Future<void> _preview() async {
    final asking = ++_previewing, cents = priceOf(_amount);
    if (_bill == null || cents.problem != null) return setState(() => _shares = null);
    Answer? answer;
    try {
      answer = await desk.session.ask(
        '${address}lookup/preview/',
        query: {
          'bill': '${units(_bill!['id'])}',
          'amount': priceSent(cents.cents),
          'method': _byValue ? 'value' : 'equal',
        },
      );
    } on NoAnswer {
      // It can be attached without seeing the shares.
    }
    if (mounted && asking == _previewing) setState(() => _shares = answer?.flag('ok') == true ? answer!.body : null);
  }

  List<Widget> _billPart() {
    final bill = _bill, bills = _bills;
    if (bill == null) {
      return [
        Text(
          desk.stage.stock == Stock.serial
              ? tr('For a cost of the whole shipment, such as shipping. It is shared over every serial on the bill.')
              : tr('For a cost of the whole shipment, such as shipping. It is shared over every piece on the bill.'),
        ),
        KeyedSubtree(
          key: _findAt,
          child: FindBox(
            _quantity ? tr('Bill number, vendor or date') : tr('Bill number, vendor, date or any serial on the bill'),
            _look,
            focus: _find,
          ),
        ),
        if (_wanted.isNotEmpty && _lost)
          Retry(() => _look(_wanted), text: tr('Unable to load. Try again.'))
        else if (bills != null && bills.isEmpty)
          Nothing(tr('No purchase bill matches.'), icon: Icons.search_off)
        else if (bills != null)
          Card(
            clipBehavior: Clip.antiAlias,
            child: Column(children: [for (final one in bills) _found(one)]),
          ),
      ];
    }
    return [
      Card(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(16, 4, 16, 16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            spacing: 12,
            children: [
              Row(
                children: [
                  Expanded(
                    child: Text(_billName(bill['opening'], bill['id']), style: Theme.of(context).textTheme.titleMedium),
                  ),
                  RemoveButton(_billName(bill['opening'], bill['id']), () => change(() => _forget(_Part.bill))),
                ],
              ),
              Text(_aboutBill(bill)),
              TieBox(
                key: _billBox,
                text: _amount,
                changed: (text) {
                  change(() => _amount = text);
                  _preview();
                },
                label: tr('Amount to attach'),
                problem:
                    amountProblem(priceOf(_amount).problem, tried: tried) ?? (_toAttach > _remaining ? _over : null),
                all: () => priceText(_remaining),
              ),
              _method(_byValue, (byValue) {
                change(() => _byValue = byValue);
                _preview();
              }),
            ],
          ),
        ),
      ),
      if (_shares case final shares?)
        Section(
          title: tr('Share of this expense'),
          icon: Icons.pie_chart_outline,
          children: [
            for (final one in rowsOf(shares['lines'] ?? shares['shares']))
              Line(
                '${one['item_name'] ?? ''}',
                about: [
                  if (one['serial'] != null) ltr('${one['serial']}') else if (one['qty'] != null) _pieces(one['qty']),
                  '${tr('Purchase cost')} ${ltr(exact(amount(one['purchase_cost'])))}',
                ].join(' · '),
                figure: ltr(exact(amount(one['share']))),
              ),
          ],
        ),
    ];
  }

  static String _pieces(Object? count) => counted(units(count), const Phrase('1 piece'), const Phrase('%(n)s pieces'));

  String _aboutBill(Json bill) => [
    if ('${bill['vendor'] ?? ''}'.isNotEmpty) '${bill['vendor']}',
    if (bill['date'] != null) shortDay('${bill['date']}'),
    _pieces(bill['pieces']),
  ].join(' · ');

  Widget _found(Json bill) {
    final there = _links.containsKey('${units(bill['id'])}'), none = units(bill['pieces']) == 0;
    return Line(
      _billName(bill['opening'], bill['id']),
      about: [
        _aboutBill(bill),
        if (there) tr('Already attached. Change it under Attached now.') else if (none) tr('This bill has no serials.'),
      ].join('\n'),
      figure: ltr(exact(amount(bill['total']))),
      tap: there || none ? null : () => _choose(bill),
    );
  }

  Widget _method(bool now, void Function(bool byValue) choose) => Column(
    crossAxisAlignment: CrossAxisAlignment.start,
    spacing: 4,
    children: [
      Text(_shareWord, style: Theme.of(context).textTheme.bodySmall),
      Choices<bool>(
        const [false, true],
        now: now,
        label: (byValue) => byValue ? tr('By purchase value') : tr('Equally per piece'),
        choose: choose,
        inset: 0,
      ),
    ],
  );

  // ── Serials ──

  Future<Said> _addSerials(String text) async {
    final (:add, :twice) = pasted(text, [for (final one in _serials) '${one['serial']}']);
    if (add.isEmpty) return (text: alreadyThere(twice), tone: Tone.plain);
    Answer? answer;
    try {
      answer = await desk.session.ask('${address}lookup/serials/', send: {'serials': add});
    } on NoAnswer {
      // Told below.
    }
    if (!mounted) return (text: '', tone: Tone.plain);
    if (answer?.flag('ok') != true) {
      final said = answer?.message ?? '';
      return (text: said.isEmpty ? tr('Unable to load. Try again.') : said, tone: Tone.bad);
    }
    final missing = <String>[], there = <String>[];
    var added = 0;
    change(() {
      for (final (n, one) in rowsOf(answer!.body['serials']).indexed) {
        final serial = '${one['serial'] ?? ''}';
        if (one['found'] != true) {
          missing.add(add[n]); // the server does not repeat every one
        } else if (_links.containsKey(serial.toUpperCase())) {
          there.add(serial);
        } else if (_serials.every((other) => other['serial'] != serial)) {
          _serials.add(one);
          added++;
        }
      }
      _spreadOut();
    });
    return (
      text: [
        if (added > 0) counted(added, const Phrase('1 serial added.'), const Phrase('%(n)s serials added.')),
        if (missing.isNotEmpty) '${tr('Not found')}: ${ltr(missing.join(', '))}',
        if (there.isNotEmpty) '${ltr(there.join(', '))}: ${tr('Already attached. Change it under Attached now.')}',
        if (twice > 0) alreadyThere(twice),
      ].join('\n'),
      tone: missing.isNotEmpty || there.isNotEmpty ? Tone.bad : Tone.good,
    );
  }

  /// The amount over the serials: shared, or the same for each.
  void _spreadOut() {
    final cents = priceOf(_spread);
    final shares = _each ? List.filled(_serials.length, cents.cents) : splitEqually(cents.cents, _serials.length);
    if (cents.problem == null) {
      _figures.clear();
      for (final (n, one) in _serials.indexed) {
        _figures['${one['serial']}'] = priceText(shares[n]);
      }
    }
  }

  List<Widget> _serialPart() => [
    Text(tr('For a cost of particular pieces, such as a repair.')),
    SerialBox(key: _serialBox, phone: desk.phone, focus: _serial, add: _addSerials),
    if (_serials.isNotEmpty) ...[
      TieBox(
        key: _eachBox,
        text: _spread,
        changed: (text) => change(() {
          _spread = text;
          _spreadOut();
        }),
        label: tr('Amount'),
        problem: amountProblem(priceOf(_spread).problem, tried: tried && _figures.isEmpty),
        all: _each ? null : () => priceText(_remaining),
      ),
      Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        spacing: 4,
        children: [
          Text(tr('This amount is'), style: Theme.of(context).textTheme.bodySmall),
          Choices<bool>(
            const [false, true],
            now: _each,
            label: (each) => each ? tr('For each serial') : tr('Split over the serials'),
            choose: (each) => change(() {
              _each = each;
              _spreadOut();
            }),
            inset: 0,
          ),
        ],
      ),
      for (final one in _serials) _serialCard(one),
    ],
  ];

  Widget _serialCard(Json one) {
    final serial = '${one['serial']}', typed = _figures[serial] ?? '';
    return Card(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(16, 4, 16, 16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          spacing: 8,
          children: [
            Row(
              children: [
                Expanded(child: Text(ltr(serial), style: Theme.of(context).textTheme.titleSmall)),
                RemoveButton(
                  serial,
                  () => change(() {
                    _serials.remove(one);
                    _figures.remove(serial);
                    _spreadOut();
                  }),
                ),
              ],
            ),
            Text(
              [
                '${one['item_name'] ?? ''}',
                _billName(one['opening'], one['bill_id']),
                ?_stateWord(one['state']),
              ].join(' · '),
              style: Theme.of(context).textTheme.bodySmall,
            ),
            TieBox(
              key: ValueKey(serial),
              text: typed,
              changed: (text) => change(() => _figures[serial] = text),
              label: tr('Amount to attach'),
              problem: amountProblem(priceOf(typed).problem, tried: tried),
            ),
          ],
        ),
      ),
    );
  }

  // ── What is attached now ──

  List<Widget> _nowPart() => [
    if (_links.isEmpty) Notice(tr('Nothing is attached from this voucher yet.'), tone: Tone.plain),
    for (final one in _links.values) _linkCard(one),
    if (_changed.isNotEmpty)
      reasonBox(tr('Reason for the change'), tr('Required when changing or removing what is attached')),
  ];

  Widget _linkCard(Attached one) {
    final theme = Theme.of(context), row = one.row, bill = _billName(row['opening'], row['bill_id']);
    final editable = _edits && one.byHand, removable = editable || _removes && one.byHand;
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
                    one.bill ? bill : '${tr('Serial')} ${ltr(one.serial)}',
                    style: theme.textTheme.titleSmall?.copyWith(
                      decoration: one.gone ? TextDecoration.lineThrough : null,
                    ),
                  ),
                ),
                if (row['opening'] != true)
                  IconButton(
                    onPressed: () => openDocument(context, desk, Doc.purchase, one.number),
                    tooltip: tr('Open'),
                    color: theme.colorScheme.primary,
                    icon: const Icon(Icons.open_in_new, size: 20),
                  ),
                if (removable && !one.gone)
                  RemoveButton(one.bill ? bill : one.serial, () => change(() => one.typed = '0')),
              ],
            ),
            Text(
              [
                if (one.bill) _pieces(row['pieces']) else ...['${row['item_name'] ?? ''}', bill],
                if (!one.bill)
                  tr('This serial only')
                else if (!editable)
                  one.byValue ? tr('By purchase value') : tr('Equally per piece'),
                if (!one.byHand) tr('Shipping on the bill'),
              ].join(' · '),
              style: theme.textTheme.bodySmall,
            ),
            if (editable) ...[
              TieBox(
                key: GlobalObjectKey<TieBoxState>(one),
                text: one.typed,
                changed: (text) => change(() => one.typed = text),
                label: tr('Amount'),
                problem: amountProblem(one.problem, tried: tried),
              ),
              if (one.bill) _method(one.byValue, (byValue) => change(() => one.byValue = byValue)),
            ] else
              Text(ltr(exact(one.was)), style: theme.textTheme.titleMedium),
          ],
        ),
      ),
    );
  }

  // ── The page ──

  @override
  List<Widget> body(BuildContext context, Json page) {
    final voucher = _voucher, eligible = voucher['eligible'] == true, history = rowsOf(page['history']);
    final reference = '${voucher['reference_no'] ?? ''}', shipping = voucher['shipping_bill_id'];
    final notice = _removes
        ? tr('Attaching expenses to stock is switched off for this company. What is attached can only be removed.')
        : page['enabled'] != true
        ? tr('Attaching expenses to stock is switched off for this company. What is attached stays as it is.')
        : voucher['from_bill'] == true
        ? tr('This voucher is the shipping on a purchase bill. Change the shipping on the bill.')
        : !eligible
        ? tr('This voucher no longer posts to an expense account. Its links can only be removed.')
        : null;
    return [
      if (notice != null) Notice(notice, tone: Tone.plain),
      if (shipping != null && desk.maySee(Doc.purchase))
        OutlinedButton.icon(
          onPressed: () => openDocument(context, desk, Doc.purchase, units(shipping)),
          icon: const Icon(Icons.shopping_bag_outlined),
          label: Text(_billName(false, shipping)),
        ),
      if (eligible)
        Section(
          title: numbered(_doc, widget.number),
          icon: Icons.receipt_long_outlined,
          about: [if (reference.isNotEmpty) ltr(reference), fullDay('${voucher['posted_on']}')].join(' · '),
          children: [
            Line(
              '${voucher['expense_party'] ?? ''}',
              about: '${voucher['paid_from'] ?? ''}'.isEmpty ? null : '${tr('Paid from')} ${voucher['paid_from']}',
            ),
            Line(tr('Expense amount'), figure: ltr(exact(amount(voucher['amount'])))),
            Line(tr('Attached to stock'), figure: ltr(exact(amount(voucher['attached'])))),
            Line(tr('Not attached'), figure: ltr(exact(_remaining)), strong: true),
          ],
        ),
      if (page['fully_attached'] == true)
        Notice(
          tr('All of this expense is attached. To attach it somewhere else, lower or remove an amount below first.'),
          tone: Tone.good,
        ),
      if (_parts.length > 1)
        Choices<_Part>(
          _parts,
          now: _part,
          label: (part) => switch (part) {
            _Part.bill => tr('Purchase bill'),
            _Part.serials => tr('Serials'),
            _Part.now => '${tr('Attached now')} (${_links.length})',
          },
          choose: (part) => change(() {
            _part = part;
            tried = false;
          }),
          inset: 0,
        ),
      ...switch (_part) {
        _Part.bill => _billPart(),
        _Part.serials => _serialPart(),
        _Part.now => _nowPart(),
      },
      Text(
        tr(
          'Attaching posts nothing to the books. It records which stock this expense was spent on, so reports can show the final cost of each piece.',
        ),
        style: Theme.of(context).textTheme.bodySmall,
      ),
      if (history.isNotEmpty)
        Past(
          title: tr('History'),
          lines: [
            for (final one in history)
              Line(
                '${one['target']}',
                about: [
                  [
                    if (DateTime.tryParse('${one['at']}') case final at?) moment(at.toLocal()),
                    '${one['actor_name'] ?? ''}',
                  ].where((part) => part.isNotEmpty).join(' · '),
                  if ('${one['reason_shown'] ?? ''}'.isNotEmpty) written('${one['reason_shown']}'),
                ].join('\n'),
                figure: ltr(exact(amount(one['new']))),
                below: '${tr('Previous')} ${ltr(exact(amount(one['old'])))}',
              ),
          ],
        ),
    ];
  }
}

/// What the pieces of a purchase bill cost with the expenses that are attached
/// to it (`billPanel` of static/js/landed_cost_reports.js). Nothing for a bill
/// without any.
class BillCost extends StatefulWidget {
  const BillCost({super.key, required this.desk, required this.number});

  final Desk desk;
  final int number;

  @override
  State<BillCost> createState() => _BillCostState();
}

class _BillCostState extends State<BillCost> {
  Json? _cost;
  bool _each = false;

  @override
  void initState() {
    super.initState();
    _ask();
  }

  Future<void> _ask() async {
    final lists = widget.desk.carried(Doc.purchase.key);
    if (!lists.known) await lists.ask();
    if (!lists.costs) return;
    try {
      final answer = await widget.desk.session.ask('/landed-cost/lookup/bill-cost/${widget.number}/');
      if (mounted && answer.flag('ok')) setState(() => _cost = answer.body);
    } on NoAnswer {
      // The bill itself is there.
    }
  }

  @override
  Widget build(BuildContext context) {
    final cost = _cost, expenses = rowsOf(cost?['expenses']);
    if (cost == null || expenses.isEmpty) return const SizedBox.shrink();
    String money(Object? value) => ltr(exact(amount(value)));
    final lines = cost['lines'] is List ? rowsOf(cost['lines']) : null, serials = rowsOf(cost['serials']);
    return Section(
      title: tr('Expenses on this bill'),
      icon: Icons.local_shipping_outlined,
      children: [
        for (final one in expenses)
          Line(
            '${one['expense_party'] ?? ''}',
            about: [
              '${one['reference_no'] ?? ''}'.isEmpty
                  ? ltr('#${units(one['voucher_id'])}')
                  : ltr('${one['reference_no']}'),
              if (one['posted_on'] != null) shortDay('${one['posted_on']}'),
              if (one['serial'] != null)
                '${tr('Serial')} ${ltr('${one['serial']}')}'
              else if (one['source'] == 'bill')
                tr('Shipping on the bill')
              else if (one['target'] == 'bill')
                one['share_method'] == 'value' ? tr('By purchase value') : tr('Equally per piece'),
            ].join(' · '),
            figure: money(one['amount']),
            tap: switch (Doc.of('${one['voucher_kind']}')) {
              final doc? when widget.desk.maySee(doc) => () => openDocument(
                context,
                widget.desk,
                doc,
                units(one['voucher_id']),
              ),
              _ => null,
            },
          ),
        const Divider(height: 1),
        Line(tr('Purchase cost'), figure: money(cost['purchase_total'])),
        Line(tr('Linked expenses'), figure: money(cost['expense_total'])),
        Line(tr('Final cost'), figure: money(cost['final_total']), strong: true),
        if (_each) ...[
          const Divider(height: 1),
          if (lines != null)
            for (final one in lines)
              Line(
                '${one['item_name'] ?? ''}',
                about: [
                  _LinkedPageState._pieces(one['qty']),
                  '${tr('Purchase price')} ${money(one['purchase_price'])}',
                  '${tr('Final cost per piece')} ${money(one['final_cost_per_piece'])}',
                ].join(' · '),
                figure: money(one['final_cost']),
                below: [
                  for (final (count, word) in [
                    (one['in_stock'], tr('In stock')),
                    (one['sold'], tr('Sold')),
                    (one['returned'], tr('Returned to vendor')),
                  ])
                    if (units(count) > 0) '$word ${ltr(grouped(units(count)))}',
                ].join(' · '),
              ),
          for (final one in serials)
            Line(
              // Of an item kept by quantity the server says "Each of 3" in place of a serial.
              one['by_quantity'] == true ? '${one['item_name'] ?? ''}' : ltr('${one['serial']}'),
              about: [
                one['by_quantity'] == true ? '${one['serial']}' : '${one['item_name'] ?? ''}',
                '${tr('Purchase cost')} ${money(one['purchase_cost'])}',
                '${tr('Linked expenses')} ${money(one['expenses'])}',
              ].join(' · '),
              figure: money(one['final_cost']),
              below: _stateWord(one['state']) ?? '${one['state'] ?? ''}',
            ),
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 4, 16, 12),
            child: Text(
              tr('Final cost is for your information. The books keep the purchase cost.'),
              style: Theme.of(context).textTheme.bodySmall,
            ),
          ),
        ] else
          MoreLine(
            lines != null ? tr('Each line') : tr('Final cost of each serial'),
            () => setState(() => _each = true),
            down: true,
          ),
      ],
    );
  }
}
