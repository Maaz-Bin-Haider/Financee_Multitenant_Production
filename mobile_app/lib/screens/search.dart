import 'package:material_ui/material_ui.dart';

import '../amounts.dart';
import '../api.dart' show Json;
import '../desk.dart';
import '../finder.dart';
import '../language.dart';
import '../matcher.dart';
import '../session.dart';
import '../unsaved.dart' show Doc;
import 'all.dart' show CompanyTitle;
import 'entering.dart' show start;
import 'parts.dart';
import 'places.dart';

/// Search: parties, items, serials, documents and pages, as each letter is
/// typed.
class SearchPage extends StatefulWidget {
  const SearchPage({super.key, required this.desk, required this.finder, required this.box});

  final Desk desk;
  final Finder finder;
  final FocusNode box;

  @override
  State<SearchPage> createState() => _SearchPageState();
}

class _SearchPageState extends State<SearchPage> {
  static const _few = 5;

  final Set<Names> _whole = {}; // the lists shown to their end

  void _typed(String text) {
    _whole.clear();
    widget.finder.search(text);
  }

  SignedIn get _stage => widget.desk.stage;

  /// Found by the group it is in too, and by its English name in any language.
  List<Place> _pages(String query) => [
    for (final entry in find([
      for (final place in Place.values)
        if (place.shownTo(_stage))
          Entry(place, place.label.now, also: [place.label.english, place.group.label.now, place.group.label.english]),
    ], query))
      entry.record,
  ];

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: CompanyTitle(tr('Search'), _stage.company)),
    body: ListenableBuilder(
      listenable: widget.finder,
      builder: (context, _) => PageBody(
        children: [
          FindBox(
            widget.finder.deep ? tr('Search names, serials, documents, pages…') : tr('Search names and pages…'),
            _typed,
            focus: widget.box,
          ),
          if (widget.finder.problem case final problem?)
            Retry(widget.finder.again, text: problem.isEmpty ? null : problem),
          if (widget.finder.query.isNotEmpty) ..._found(context),
        ],
      ),
    ),
  );

  List<Widget> _found(BuildContext context) {
    final finder = widget.finder, words = finder.words, pages = _pages(finder.query);
    Widget? named(Names names) {
      final all = finder.of(names);
      if (all.isEmpty) return null;
      final rows = _whole.contains(names) ? all.take(200).toList() : all.take(_few).toList();
      final party = names == Names.parties;
      return Section(
        title: party ? tr('Parties') : tr('Items'),
        icon: party ? Icons.people_outline : Icons.smartphone,
        children: [
          for (final row in rows) _name(names, row, words),
          if (all.length > rows.length && !_whole.contains(names))
            MoreLine(
              tr('Show all %(n)s', {'n': grouped(all.length)}),
              () => setState(() => _whole.add(names)),
              down: true,
            )
          else if (all.length > rows.length)
            Padding(
              padding: const EdgeInsets.all(16),
              child: Text(tr('and %(n)s more', {'n': grouped(all.length - rows.length)})),
            ),
        ],
      );
    }

    final groups = [
      ?named(Names.parties),
      ?named(Names.items),
      for (final finds in finder.found)
        Section(
          title: finds.title,
          icon: finds.kind == 'serial' ? Icons.qr_code_2 : iconOfKind(finds.kind),
          children: [
            for (final row in finds.rows)
              finds.kind == 'serial' ? _serial(row, words) : _document(finds.kind, row, words),
            if (finds.asking)
              const Padding(
                padding: EdgeInsets.all(16),
                child: Center(child: CircularProgressIndicator()),
              )
            else if (finds.next != null)
              MoreLine(tr('Show more'), () => finder.more(finds), down: true),
          ],
        ),
      if (pages.isNotEmpty)
        Section(
          title: tr('Pages & reports'),
          icon: Icons.apps,
          children: [
            for (final place in pages)
              _Hit(
                icon: place.icon,
                name: place.label.now,
                words: words,
                about: place.group.label.now,
                open: () => openPlace(context, widget.desk, place),
              ),
          ],
        ),
    ];
    return [
      ...groups,
      if (finder.waiting)
        Text(tr('Searching…'), textAlign: TextAlign.center)
      else if (groups.isEmpty && finder.problem == null)
        Notice(tr('No matches. Try a name, serial or document number.'), tone: Tone.plain),
    ];
  }

  String _money(Object? value) => said(amount(value).abs(), _stage.currency);

  /// A balance above nought is owed to the company.
  String _balance(Object? value) => switch (amount(value)) {
    0 => tr('Settled'),
    > 0 => '${tr('Owes you')} ${_money(value)}',
    _ => '${tr('You owe')} ${_money(value)}',
  };

  Widget _name(Names names, Json row, List<String> words) {
    final party = names == Names.parties, fact = widget.finder.fact(names, row);
    final name = '${row[names.called] ?? ''}', kind = '${row['party_type'] ?? ''}';
    final about = party
        ? kind.isEmpty
              ? ''
              : partyKind(kind)
        : [row['brand'], row['category']].where((one) => one != null && one != '').join(' · ');
    final Object? balance = party ? (fact?['balance']) : null;
    final Object? pieces = party ? null : (fact?['in_stock']);
    final now = balance != null
        ? _balance(balance)
        : pieces != null
        ? tr('%(count)s in stock', {'count': grouped(units(pieces))})
        : '';
    return _Hit(
      icon: party ? Icons.person_outline : Icons.smartphone,
      name: name,
      words: words,
      about: about,
      now: now,
      // What was spent with someone is owed by nobody.
      nowTone: balance != null
          ? (kind == 'Expense' ? null : toneOf(amount(balance)))
          : pieces != null
          ? (units(pieces) > 0 ? Tone.good : Tone.bad)
          : null,
      open: () => showFound(
        context,
        widget.desk,
        name,
        [
          if (party) ...[
            (tr('Type'), about),
            (tr('Balance'), now),
            (tr('Contact'), '${row['contact_info'] ?? ''}'),
            (tr('Address'), '${row['address'] ?? ''}'),
          ] else ...[
            (tr('Brand'), '${row['brand'] ?? ''}'),
            (tr('Category'), '${row['category'] ?? ''}'),
            (tr('Item Code'), '${row['item_code'] ?? ''}'),
            (tr('Sale price'), _money(row['sale_price'])),
            (tr('Stock'), now),
          ],
        ],
        address: '${_stage.pages[names.one]}?${names.one}=${row[names.id]}',
        acts: party ? _actsWith(name, kind) : const [],
      ),
    );
  }

  /// What can be entered for a party of that kind, as the website's search
  /// offers it (`ACTIONS` of spotlight/policy.py).
  List<(IconData, String, VoidCallback)> _actsWith(String name, String kind) => [
    for (final (doc, icon, kinds) in const [
      (Doc.receipt, Icons.call_received, ['Customer', 'Vendor', 'Both', 'Expense']),
      (Doc.payment, Icons.call_made, ['Customer', 'Vendor', 'Both', 'Expense']),
      (Doc.sale, Icons.shopping_cart_checkout, ['Customer', 'Both']),
      (Doc.purchase, Icons.shopping_bag_outlined, ['Vendor', 'Both']),
      (Doc.draft, Icons.edit_note, ['Customer', 'Both']),
    ])
      if (kinds.contains(kind) && widget.desk.mayAdd(doc))
        (icon, doc.fresh.now, () => start(context, widget.desk, doc, party: name)),
  ];

  Widget _serial(Json row, List<String> words) {
    String side(Object? from, String party, String price, String date) => from is Json
        ? [
            '${from[party] ?? ''}',
            if (from[price] != null) _money(from[price]),
            if (dayIn(from[date]) case final day?) shortDay(day),
          ].where((one) => one.isNotEmpty).join(' · ')
        : '';
    final state = '${row['state'] ?? ''}', item = '${row['meta'] ?? ''}';
    return _Hit(
      icon: Icons.qr_code_2,
      name: '${row['name']}',
      words: words,
      about: item,
      now: state,
      nowTone: row['reserved'] is Json
          ? Tone.warn
          : state == tr('In stock')
          ? Tone.good
          : null,
      open: () => showFound(context, widget.desk, '${row['name']}', [
        (tr('Item'), item),
        (tr('Status'), state),
        (tr('Reserved for'), row['reserved'] is Json ? '${row['reserved']['reserved_for'] ?? ''}' : ''),
        (tr('Sold to'), side(row['sold'], 'customer_name', 'sold_price', 'sale_date')),
        (tr('Bought from'), side(row['bought'], 'vendor_name', 'purchase_price', 'purchase_date')),
      ], address: '${row['href'] ?? ''}'),
    );
  }

  Widget _document(String kind, Json row, List<String> words) {
    final day = dayIn(row['date']), size = row['amount'], doc = Doc.of(kind);
    return _Hit(
      icon: iconOfKind(kind),
      name: '${row['name']}',
      words: words,
      about: [
        if (day != null) shortDay(day),
        '${row['party'] ?? ''}',
        '${row['reference'] ?? ''}',
      ].where((one) => one.isNotEmpty).join(' · '),
      side: size == null ? '' : ltr(whole(amount(size).abs())),
      sideTone: switch (kind) {
        'receipt' => Tone.good,
        'payment' => Tone.bad,
        _ => null,
      },
      open: () => doc != null
          ? openDocument(context, widget.desk, doc, units(row['id']))
          : showFound(context, widget.desk, '${row['name']}', [
              (tr('Date'), day == null ? '' : fullDay(day)),
              (tr('Party'), '${row['party'] ?? ''}'),
              (tr('Amount'), size == null ? '' : _money(size)),
              (tr('Reference'), '${row['reference'] ?? ''}'),
              (tr('Description'), '${row['description'] ?? ''}'),
            ], address: '${row['href'] ?? ''}'),
    );
  }
}

/// The picture of a kind of document, as its page has it.
IconData iconOfKind(String kind) => Place.of(kind)?.icon ?? Icons.description_outlined;

/// The website's word for a kind of party.
String partyKind(String kind) => switch (kind) {
  'Customer' => tr('Customer'),
  'Vendor' => tr('Vendor'),
  'Both' => tr('Both'),
  'Expense' => tr('Expense'),
  _ => kind,
};

/// What is known of a result, and the way to its page on the website until the
/// app has one.
Future<void> showFound(
  BuildContext context,
  Desk desk,
  String title,
  List<(String, String)> facts, {
  String address = '',
  List<(IconData, String, VoidCallback)> acts = const [],
}) => showSheet(
  context,
  title,
  (sheet) => [
    for (final (name, value) in facts)
      if (value.isNotEmpty) Line(name, figure: value),
    for (final (icon, label, act) in acts)
      ListTile(
        leading: Pic(icon, color: Theme.of(sheet).colorScheme.primary),
        title: Text(label),
        onTap: () {
          Navigator.of(sheet).pop();
          act();
        },
      ),
    if (address.isNotEmpty)
      Padding(
        padding: const EdgeInsets.all(16),
        child: OutlinedButton.icon(
          onPressed: () => desk.phone.openWebsite(address),
          icon: const Icon(Icons.open_in_new),
          label: Text(tr('Open on the website')),
        ),
      ),
  ],
);

class _Hit extends StatelessWidget {
  const _Hit({
    required this.icon,
    required this.name,
    required this.words,
    required this.about,
    required this.open,
    this.now = '',
    this.nowTone,
    this.side = '',
    this.sideTone,
  });

  final IconData icon;
  final String name;
  final List<String> words;
  final String about;

  /// How it stands, under [about].
  final String now;
  final Tone? nowTone;
  final String side;
  final Tone? sideTone;
  final VoidCallback open;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context), colours = theme.colorScheme;
    return ListTile(
      leading: Pic(icon),
      title: Marked(name, words),
      subtitle: about.isEmpty && now.isEmpty
          ? null
          : Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                if (about.isNotEmpty) Text(about),
                if (now.isNotEmpty) Text(now, style: TextStyle(color: colours.ink(nowTone))),
              ],
            ),
      trailing: side.isEmpty
          ? null
          : Text(side, style: theme.textTheme.bodyMedium?.copyWith(color: colours.ink(sideTone))),
      onTap: open,
    );
  }
}
