import 'package:material_ui/material_ui.dart';

import '../language.dart';
import '../phone.dart';
import '../serials.dart';
import 'entry_parts.dart';
import 'parts.dart';

/// The three ways to bring serials in, and the list they all end in.
class SerialsPage extends StatefulWidget {
  const SerialsPage({super.key, required this.phone, required this.serials});

  final Phone phone;
  final SerialList serials;

  @override
  State<SerialsPage> createState() => _SerialsPageState();
}

class _SerialsPageState extends State<SerialsPage> {
  final _focus = FocusNode();

  @override
  void dispose() {
    _focus.dispose();
    super.dispose();
  }

  Future<Said> _add(String text) async {
    final (:added, :twice) = widget.serials.add(text);
    return (
      text: [
        if (added == 1)
          tr('%(serial)s added.', {'serial': widget.serials.items.last})
        else if (added > 1)
          tr('Serials added: %(count)s', {'count': added}),
        if (twice > 0) tr('Already on the list, left out: %(count)s', {'count': twice}),
        if (added > 0) tr('Serials on the list: %(count)s', {'count': widget.serials.items.length}),
      ].join('\n'),
      tone: added > 0 ? Tone.good : Tone.plain,
    );
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: Text(tr('Serials'))),
    body: PageBody(
      children: [
        SerialBox(phone: widget.phone, focus: _focus, add: _add),
        ListenableBuilder(
          listenable: widget.serials,
          builder: (context, _) {
            final items = widget.serials.items;
            if (items.isEmpty) return Text(tr('No serials yet.'), textAlign: TextAlign.center);
            return Card(
              child: Column(
                children: [
                  ListTile(
                    leading: const Stamp(Icons.qr_code_2),
                    title: Text(tr('Serials on the list: %(count)s', {'count': items.length})),
                    trailing: TextButton.icon(
                      style: TextButton.styleFrom(foregroundColor: Theme.of(context).colorScheme.ink(Tone.bad)),
                      onPressed: widget.serials.clear,
                      icon: const Icon(Icons.delete_outline),
                      label: Text(tr('Remove all')),
                    ),
                  ),
                  for (final serial in items.reversed)
                    ListTile(
                      dense: true,
                      title: Text(ltr(serial)),
                      trailing: RemoveButton(serial, () => widget.serials.remove(serial)),
                    ),
                ],
              ),
            );
          },
        ),
      ],
    ),
  );
}
