import 'package:material_ui/material_ui.dart';

import '../language.dart';
import '../phone.dart';
import '../serials.dart';
import 'parts.dart';
import 'scanner.dart';

class RemoveButton extends StatelessWidget {
  const RemoveButton(this.what, this.onPressed, {super.key});

  final String what;
  final VoidCallback onPressed;

  @override
  Widget build(BuildContext context) => IconButton(
    onPressed: onPressed,
    tooltip: tr('Remove %(what)s', {'what': what}),
    color: Theme.of(context).colorScheme.ink(Tone.bad),
    icon: const Icon(Icons.close),
  );
}

/// The three ways to bring serials in. [add] takes what was scanned, typed or
/// pasted, and says what became of it.
class SerialBox extends StatefulWidget {
  const SerialBox({super.key, required this.phone, required this.focus, required this.add});

  final Phone phone;
  final FocusNode focus;
  final Future<Said> Function(String text) add;

  @override
  State<SerialBox> createState() => SerialBoxState();
}

class SerialBoxState extends State<SerialBox> {
  final _text = TextEditingController();
  Said? _said;
  final _saidAt = GlobalKey();
  bool _adding = false;

  @override
  void dispose() {
    _text.dispose();
    super.dispose();
  }

  void _add() {
    _take();
    widget.focus.requestFocus();
  }

  /// Adds what was typed and not added yet, before a save. Whether nothing of
  /// it had to be left out.
  Future<bool> finish() async => (await _take())?.tone != Tone.bad;

  Future<Said?> _take() async {
    final text = _text.text;
    _text.clear(); // at once: the next one may be typed while the server looks at this one
    if (pasted(text, const []).add.isEmpty) return null;
    setState(() => _adding = true);
    final said = await widget.add(text);
    if (!mounted) return said;
    setState(() {
      _said = said;
      _adding = false;
    });
    // On a small phone it comes under the keyboard, which stays open for the
    // next serial.
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (_saidAt.currentContext case final at?) {
        Scrollable.ensureVisible(
          at,
          alignmentPolicy: ScrollPositionAlignmentPolicy.keepVisibleAtEnd,
          duration: const Duration(milliseconds: 200),
        );
      }
    });
    return said;
  }

  /// A phone's return key, or a hand scanner's, ends a serial.
  void _typed(String text) {
    if (text.endsWith('\n')) _add();
  }

  Future<void> _scan() async {
    setState(() => _said = null);
    final type = await Navigator.of(context).push(
      MaterialPageRoute<bool>(
        fullscreenDialog: true,
        builder: (_) => ScannerPage(phone: widget.phone, add: widget.add),
      ),
    );
    if (type == true && mounted) widget.focus.requestFocus();
  }

  @override
  Widget build(BuildContext context) => Column(
    crossAxisAlignment: CrossAxisAlignment.stretch,
    spacing: 12,
    children: [
      FilledButton.tonalIcon(
        onPressed: _scan,
        icon: const Icon(Icons.qr_code_scanner),
        label: Text(tr('Scan with the camera')),
      ),
      TextField(
        controller: _text,
        focusNode: widget.focus,
        onChanged: _typed,
        minLines: 1,
        maxLines: 6,
        autocorrect: false,
        enableSuggestions: false,
        textCapitalization: TextCapitalization.characters,
        decoration: InputDecoration(
          labelText: tr('Type a serial, or paste a list'),
          helperText: tr('One on each line. Commas and tabs work too.'),
          // Part of the box: a tap here must not close the keyboard, or whatever
          // is typed until it is open again would be lost.
          suffixIcon: TextFieldTapRegion(
            child: TextButton.icon(onPressed: _add, icon: const Icon(Icons.add), label: Text(tr('Add'))),
          ),
        ),
      ),
      if (_adding)
        LinearProgressIndicator(semanticsLabel: tr('Loading…'))
      else if (_said case final said?)
        Padding(
          key: _saidAt,
          padding: const EdgeInsets.only(bottom: 8),
          child: Notice(said.text, tone: said.tone),
        ),
    ],
  );
}
