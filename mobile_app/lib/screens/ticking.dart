import 'package:material_ui/material_ui.dart';

import '../deals.dart' show piecesText;
import '../language.dart';
import 'parts.dart';

/// Ticks for all, and for none.
class TickAll extends StatelessWidget {
  const TickAll({super.key, required this.all, required this.none});

  final VoidCallback all;
  final VoidCallback none;

  @override
  Widget build(BuildContext context) => Row(
    spacing: 12,
    children: [
      Expanded(
        child: OutlinedButton.icon(onPressed: all, icon: const Icon(Icons.done_all), label: Text(tr('Select All'))),
      ),
      Expanded(
        child: OutlinedButton.icon(onPressed: none, icon: const Icon(Icons.remove_done), label: Text(tr('Clear'))),
      ),
    ],
  );
}

/// Changes something on a page, and draws it again.
typedef Redraw = void Function(VoidCallback change);

/// Some of a document's serials, chosen for something that is done to them. It
/// gives back the chosen ones, once their user has [agreed]; [more] stands above
/// them, for what else has to be said.
class TickPage extends StatefulWidget {
  const TickPage({
    super.key,
    required this.title,
    required this.about,
    required this.groups,
    required this.label,
    this.icon = Icons.check,
    this.grave = false,
    this.ticked = false,
    this.more,
    this.agreed,
  });

  final String title;
  final String about;

  /// The serials by their item.
  final Map<String, List<String>> groups;

  /// The button, for so many of them.
  final String Function(int n) label;
  final IconData icon;
  final bool grave;

  /// Whether all of them are ticked at first.
  final bool ticked;
  final List<Widget> Function(Redraw redraw)? more;
  final Future<bool> Function(BuildContext page, Set<String> ticked, Redraw redraw)? agreed;

  @override
  State<TickPage> createState() => _TickPageState();
}

class _TickPageState extends State<TickPage> {
  late final List<Object> _lines = [
    for (final MapEntry(key: item, value: serials) in widget.groups.entries) ...[
      (item: item, count: serials.length),
      ...serials,
    ],
  ];
  late final Set<String> _all = {for (final one in _lines.whereType<String>()) one};
  late final Set<String> _ticked = {if (widget.ticked) ..._all};

  Future<void> _done() async {
    final yes = await widget.agreed?.call(context, _ticked, setState) ?? true;
    if (yes && mounted) Navigator.of(context).pop(_ticked);
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: Text(widget.title)),
    body: LongPage(
      head: [
        ...?widget.more?.call(setState),
        Text(widget.about),
        if (_all.length > 1)
          TickAll(all: () => setState(() => _ticked.addAll(_all)), none: () => setState(_ticked.clear)),
      ],
      count: _lines.length,
      line: (n) => switch (_lines[n]) {
        final String serial => CheckboxListTile(
          dense: true,
          title: Text(ltr(serial)),
          value: _ticked.contains(serial),
          onChanged: (on) => setState(() => on! ? _ticked.add(serial) : _ticked.remove(serial)),
        ),
        (item: final String item, count: final int count) => Padding(
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 4),
          child: Text('$item · ${piecesText(count)}', style: Theme.of(context).textTheme.titleSmall),
        ),
        _ => const SizedBox.shrink(),
      },
    ),
    bottomNavigationBar: SafeArea(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: FilledButton.icon(
          style: widget.grave ? deletesStyle : savesStyle,
          onPressed: _ticked.isEmpty ? null : _done,
          icon: Icon(widget.icon),
          label: Text(widget.label(_ticked.length)),
        ),
      ),
    ),
  );
}
