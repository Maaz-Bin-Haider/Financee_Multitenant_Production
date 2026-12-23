import 'dart:async';

import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../language.dart';
import '../phone.dart';
import '../serials.dart' show Code, ScanPicker;
import 'parts.dart';

/// The camera, open until the user is done: one box after another. Closes
/// with true when the user would rather type.
class ScannerPage extends StatefulWidget {
  const ScannerPage({super.key, required this.phone, required this.add, this.title});

  final Phone phone;
  final String? title;

  /// Takes a serial, and says what became of it.
  final Future<Said> Function(String serial) add;

  @override
  State<ScannerPage> createState() => _ScannerPageState();
}

class _ScannerPageState extends State<ScannerPage> {
  static const _between = Duration(milliseconds: 100);

  late final AppLifecycleListener _lifecycle;
  Scanner? _scanner;
  var _picker = ScanPicker();
  CameraTrouble? _trouble;
  bool _showing = false;
  bool _light = false;
  Said? _said;

  @override
  void initState() {
    super.initState();
    _open();
    // A phone takes the camera from an app that is not in front.
    _lifecycle = AppLifecycleListener(onHide: () => setState(_close), onShow: () => setState(_open));
  }

  @override
  void dispose() {
    _lifecycle.dispose();
    _close();
    super.dispose();
  }

  void _close() {
    _scanner?.close();
    _scanner = null;
    _showing = _light = false;
  }

  void _open() {
    _close();
    _trouble = null;
    _picker = ScanPicker();
    _watch(_scanner = widget.phone.scanner());
  }

  Future<void> _watch(Scanner scanner) async {
    final trouble = await scanner.ready;
    bool here() => mounted && _scanner == scanner;
    if (!here()) return;
    setState(() {
      _trouble = trouble;
      _showing = trouble == null;
      if (trouble != null) _close();
    });
    while (here()) {
      var codes = const <Code>[];
      try {
        codes = await scanner.read();
      } catch (_) {
        // One picture that could not be read. The next one comes.
      }
      if (!here()) return;
      final before = _picker.choices.length;
      final serial = _picker.look(codes);
      if (serial != null) {
        _add(serial);
      } else if (_picker.choices.length != before) {
        setState(() {});
      }
      await Future<void>.delayed(_between);
    }
  }

  Future<void> _add(String serial) async {
    HapticFeedback.mediumImpact(); // nothing on an iPhone, which allows a page no vibration
    final said = await widget.add(serial);
    if (mounted) setState(() => _said = said);
  }

  Future<void> _switchLight() async {
    final on = await _scanner?.torch(!_light) ?? false;
    if (mounted) setState(() => _light = on);
  }

  @override
  Widget build(BuildContext context) {
    final choices = _picker.choices;
    return Scaffold(
      appBar: AppBar(
        title: Text(widget.title ?? tr('Scan serials')),
        actions: [
          if (_showing && (_scanner?.hasTorch ?? false))
            IconButton(
              onPressed: _switchLight,
              tooltip: _light ? tr('Light off') : tr('Light on'),
              icon: Icon(_light ? Icons.flash_on : Icons.flash_off),
            ),
        ],
      ),
      body: SafeArea(
        child: Column(
          children: [
            Expanded(
              child: ColoredBox(
                color: Colors.black,
                child: Stack(
                  fit: StackFit.expand,
                  children: [
                    if (_scanner case final scanner?) KeyedSubtree(key: ObjectKey(scanner), child: scanner.view),
                    if (_trouble == null && !_showing) const Center(child: CircularProgressIndicator()),
                  ],
                ),
              ),
            ),
            ConstrainedBox(
              constraints: BoxConstraints(maxHeight: MediaQuery.sizeOf(context).height / 2),
              child: SingleChildScrollView(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  spacing: 12,
                  children: [
                    if (_trouble case final trouble?) ...[
                      Notice(trouble.message.now),
                      FilledButton.icon(
                        onPressed: () => setState(_open),
                        icon: const Icon(Icons.refresh),
                        label: Text(tr('Try again')),
                      ),
                      OutlinedButton.icon(
                        onPressed: () => Navigator.of(context).pop(true),
                        icon: const Icon(Icons.keyboard_outlined),
                        label: Text(tr('Type instead')),
                      ),
                    ] else ...[
                      if (choices.isEmpty)
                        Text(tr('Hold the barcode inside the picture.'), textAlign: TextAlign.center)
                      else ...[
                        Text(
                          choices.length == 1 ? tr('Is this the serial?') : tr('Which one is the serial?'),
                          style: Theme.of(context).textTheme.titleMedium,
                        ),
                        for (final code in choices)
                          OutlinedButton.icon(
                            onPressed: () => _add(code.text),
                            icon: Icon(code.product ? Icons.storefront_outlined : Icons.qr_code_2),
                            label: Text(
                              code.product ? tr('%(code)s (shop code)', {'code': code.text}) : ltr(code.text),
                            ),
                          ),
                      ],
                      if (_said case final said?) Notice(said.text, tone: said.tone),
                      FilledButton.icon(
                        onPressed: () => Navigator.of(context).pop(),
                        icon: const Icon(Icons.check),
                        label: Text(tr('Done')),
                      ),
                    ],
                  ],
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
