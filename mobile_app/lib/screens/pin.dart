import 'dart:async' show unawaited;

import 'package:flutter/foundation.dart' show defaultTargetPlatform;
import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../language.dart';
import '../session.dart';
import '../typed.dart' show latin;
import '../vault.dart' show Faced;
import 'icons.dart';
import 'motion.dart' show moving;
import 'parts.dart';

/// How many digits a PIN has (mobile/pin.py).
const pinLength = 6;

/// What a phone of this kind mostly looks at.
IconData get faceIcon => defaultTargetPlatform == TargetPlatform.iOS ? Icons.face_unlock_outlined : Icons.fingerprint;

/// Six dots and the keys to fill them. The digits stand from left to right in
/// every language. With the sixth, [full] is asked, and says what was wrong, or
/// null.
class PinPad extends StatefulWidget {
  const PinPad({super.key, required this.full, this.face});

  final Future<String?> Function(String pin) full;

  /// Asks for the face or the finger in place of the digits, and says what was
  /// wrong, or null. Its key stands beside the 0.
  final Future<String?> Function()? face;

  @override
  State<PinPad> createState() => _PinPadState();
}

class _PinPadState extends State<PinPad> with SingleTickerProviderStateMixin {
  String _typed = '';
  String? _said;
  bool _busy = false;
  late final _shake = AnimationController(vsync: this, duration: const Duration(milliseconds: 380));

  final _keys = FocusNode();

  @override
  void initState() {
    super.initState();
    // Not by itself: the page under the lock was the last to have the keyboard.
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) _keys.requestFocus();
    });
  }

  @override
  void dispose() {
    _keys.dispose();
    _shake.dispose();
    super.dispose();
  }

  void _type(String digit) {
    if (_busy || _typed.length == pinLength) return;
    setState(() {
      _typed += digit;
      _said = null;
    });
    if (_typed.length == pinLength) _full();
  }

  void _back() {
    if (_busy || _typed.isEmpty) return;
    setState(() => _typed = _typed.substring(0, _typed.length - 1));
  }

  Future<void> _full() async {
    setState(() => _busy = true);
    // The last dot is filled before the work begins.
    await WidgetsBinding.instance.endOfFrame;
    await _ask(() => widget.full(_typed));
  }

  /// The digits may still be typed: the phone's own window is over them.
  Future<void> _face() async {
    if (_busy) return;
    final said = await widget.face!();
    if (mounted && !_busy && said != null) setState(() => _said = said);
  }

  Future<void> _ask(Future<String?> Function() work) async {
    String? said;
    try {
      said = await work();
    } catch (_) {
      said = tr('Something went wrong. Please try again.'); // and never a wheel that turns for good
    }
    if (!mounted) return;
    setState(() {
      _busy = false;
      _typed = '';
      _said = said;
    });
    if (said != null) {
      unawaited(HapticFeedback.heavyImpact());
      if (moving(context, 1) != Duration.zero) unawaited(_shake.forward(from: 0));
    }
  }

  KeyEventResult _key(FocusNode _, KeyEvent event) {
    if (event is KeyUpEvent) return KeyEventResult.ignored;
    if (event.logicalKey == LogicalKeyboardKey.backspace) {
      _back();
      return KeyEventResult.handled;
    }
    final digit = latin(event.character ?? '');
    if (!RegExp(r'^\d$').hasMatch(digit)) return KeyEventResult.ignored;
    _type(digit);
    return KeyEventResult.handled;
  }

  @override
  Widget build(BuildContext context) {
    final colours = Theme.of(context).colorScheme;
    return Focus(
      focusNode: _keys,
      onKeyEvent: _key,
      child: Directionality(
        textDirection: TextDirection.ltr,
        child: Column(
          spacing: 20,
          children: [
            Semantics(
              label: tr('%(n)s of 6 digits', {'n': _typed.length}),
              liveRegion: true,
              child: AnimatedBuilder(
                animation: _shake,
                builder: (_, dots) =>
                    Transform.translate(offset: Offset(14 * (1 - _shake.value) * _wave(_shake.value), 0), child: dots),
                child: Row(
                  mainAxisAlignment: MainAxisAlignment.center,
                  spacing: 16,
                  children: [
                    for (var n = 0; n < pinLength; n++)
                      AnimatedContainer(
                        duration: moving(context, 120),
                        width: 15,
                        height: 15,
                        decoration: BoxDecoration(
                          shape: BoxShape.circle,
                          color: n < _typed.length ? colours.primary : null,
                          border: Border.all(color: n < _typed.length ? colours.primary : colours.outline, width: 1.6),
                        ),
                      ),
                  ],
                ),
              ),
            ),
            // One line of room always, so that the keys stay where they are.
            ConstrainedBox(
              constraints: const BoxConstraints(minHeight: 44),
              child: Center(
                child: _busy
                    ? const SizedBox.square(dimension: 22, child: CircularProgressIndicator(strokeWidth: 2.5))
                    : _said == null
                    ? null
                    : Semantics(
                        liveRegion: true,
                        child: Text(
                          _said!,
                          textAlign: TextAlign.center,
                          textDirection: language.rtl ? TextDirection.rtl : TextDirection.ltr,
                          style: TextStyle(color: colours.ink(Tone.bad), fontWeight: FontWeight.w600),
                        ),
                      ),
              ),
            ),
            ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 300),
              child: Column(
                spacing: 12,
                children: [
                  for (final row in const ['123', '456', '789', ' 0<'])
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        for (final key in row.split(''))
                          switch (key) {
                            ' ' when widget.face != null => _Key(
                              press: _face,
                              plain: true,
                              child: Icon(faceIcon, size: 32, semanticLabel: tr('Face ID or fingerprint')),
                            ),
                            ' ' => const SizedBox.square(dimension: _Key.size),
                            '<' => _Key(
                              press: _back,
                              plain: true,
                              child: Icon(Icons.backspace_outlined, semanticLabel: tr('Delete the last digit')),
                            ),
                            _ => _Key(press: () => _type(key), child: Text(key)),
                          },
                      ],
                    ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  static double _wave(double at) => switch ((at * 8).floor() % 4) {
    0 when at > 0 => 1, // and in the middle at rest
    2 => -1,
    _ => 0,
  };
}

class _Key extends StatelessWidget {
  const _Key({required this.press, required this.child, this.plain = false});

  static const size = 68.0;

  final VoidCallback press;
  final Widget child;
  final bool plain;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context), colours = theme.colorScheme;
    return Material(
      color: plain ? Colors.transparent : colours.surface,
      shape: CircleBorder(side: plain ? BorderSide.none : BorderSide(color: colours.outlineVariant)),
      clipBehavior: Clip.antiAlias,
      child: Semantics(
        button: true,
        child: InkWell(
          canRequestFocus: false, // the digits of a keyboard go to the pad
          onTap: press,
          child: SizedBox.square(
            dimension: size,
            child: Center(
              child: IconTheme.merge(
                data: IconThemeData(color: colours.onSurface),
                // A digit stays inside its key, however large the user's text is.
                child: MediaQuery.withClampedTextScaling(
                  maxScaleFactor: 1.3,
                  child: DefaultTextStyle.merge(style: theme.textTheme.headlineSmall, child: child),
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}

/// Over every page of the app until the PIN is typed. It stands over the
/// navigator, so nothing in it opens a window of its own.
class LockPage extends StatefulWidget {
  const LockPage({super.key, required this.session});

  final Session session;

  @override
  State<LockPage> createState() => _LockPageState();
}

class _LockPageState extends State<LockPage> {
  /// Asked for the password in place of the PIN: they are told what that does.
  bool _leaving = false;
  bool _busy = false;

  /// The face or finger is asked for once by itself, as soon as the page is
  /// seen; a phone that wants a tap first says no, and the key is there.
  bool _asked = false;
  late final AppLifecycleListener _seen;

  @override
  void initState() {
    super.initState();
    _seen = AppLifecycleListener(onShow: _askFace);
    WidgetsBinding.instance.addPostFrameCallback((_) => _askFace());
  }

  @override
  void dispose() {
    _seen.dispose();
    super.dispose();
  }

  void _askFace() {
    final hidden = switch (WidgetsBinding.instance.lifecycleState) {
      AppLifecycleState.hidden || AppLifecycleState.paused || AppLifecycleState.detached => true,
      _ => false,
    };
    if (!mounted || _asked || hidden || !widget.session.face) return;
    _asked = true;
    unawaited(widget.session.unlockByFace());
  }

  Future<void> _leave() async {
    setState(() => _busy = true);
    await widget.session.leave();
    if (mounted) setState(() => _busy = false);
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context), name = widget.session.door?.name ?? '';
    return Scaffold(
      body: PageBody(
        centred: true,
        children: [
          Column(
            spacing: 10,
            children: [
              ExcludeSemantics(
                child: ClipRRect(
                  borderRadius: BorderRadius.circular(16),
                  child: Image.asset('assets/logo.png', width: 64, height: 64),
                ),
              ),
              if (name.isNotEmpty) Text(name, style: theme.textTheme.titleLarge, textAlign: TextAlign.center),
              Semantics(
                header: true,
                child: Text(
                  _leaving ? tr('Use username and password') : tr('Enter your PIN'),
                  style: theme.textTheme.bodyLarge?.copyWith(color: theme.colorScheme.onSurfaceVariant),
                  textAlign: TextAlign.center,
                ),
              ),
            ],
          ),
          if (_leaving) ...[
            Notice(
              tr(
                'Your PIN and everything this phone keeps for use without internet are removed. '
                'You then sign in with your username and password, which needs the internet.',
              ),
              tone: Tone.warn,
            ),
            BusyButton(label: tr('Continue'), icon: signInIcon, busy: _busy, onPressed: _leave),
            OutlinedButton(
              onPressed: _busy ? null : () => setState(() => _leaving = false),
              child: Text(tr('Back to the PIN')),
            ),
          ] else ...[
            PinPad(full: widget.session.unlock, face: widget.session.face ? widget.session.unlockByFace : null),
            TextButton(onPressed: () => setState(() => _leaving = true), child: Text(tr('Use username and password'))),
          ],
        ],
      ),
    );
  }
}

/// Giving this phone a PIN, or another one: the old one where there is one, the
/// new one twice, and the password where the server wants to see it.
///
/// With [face] the PIN stays, and a face or a finger may stand for it.
class PinPage extends StatefulWidget {
  const PinPage({super.key, required this.session, this.face = false});

  final Session session;
  final bool face;

  @override
  State<PinPage> createState() => _PinPageState();
}

enum _Step { old, choose, again, password, face }

class _PinPageState extends State<PinPage> {
  late final bool _another = widget.session.door != null;
  late _Step _step = _another ? _Step.old : _Step.choose;
  String? _old;
  String _pin = '';

  /// Why the page is back at an earlier step.
  String? _said;
  final _password = TextEditingController();
  bool _busy = false;

  @override
  void dispose() {
    _password.dispose();
    super.dispose();
  }

  Future<String?> _typed(String pin) async {
    switch (_step) {
      case _Step.old when widget.face:
        final said = await widget.session.checkPin(pin);
        if (said != null || !mounted || widget.session.door == null) return said;
        _pin = pin;
        _go(_Step.face);
      case _Step.old:
        _old = pin;
        _go(_Step.choose);
      case _Step.choose:
        _pin = pin;
        _go(_Step.again);
      case _Step.again when pin != _pin:
        _go(_Step.choose, tr('The two were not the same. Choose your PIN again.'));
      case _Step.again:
        await _set();
      case _Step.password || _Step.face:
        break;
    }
    return null;
  }

  void _go(_Step step, [String? said]) => setState(() {
    _step = step;
    _said = said;
  });

  Future<void> _set({String? password}) async {
    final told = await widget.session.setPin(_pin, old: _old, password: password);
    if (!mounted) return;
    if (told.password) return _go(_Step.password, told.said.isEmpty ? null : told.said);
    if (!told.done) return _go(_Step.choose, told.said);
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(_another ? tr('Your PIN is changed.') : tr('Your PIN is set. The app now opens with it.')),
      ),
    );
    if (widget.session.faces && !widget.session.face) return _go(_Step.face);
    Navigator.of(context).pop();
  }

  Future<void> _turnOn() async {
    setState(() => _busy = true);
    final told = await widget.session.setFace(_pin);
    if (!mounted) return;
    setState(() => _busy = false);
    if (told != Faced.done) {
      return _go(
        _Step.face,
        told == Faced.no
            ? tr('Face ID or fingerprint was not turned on. You can try again.')
            : tr('This phone or browser cannot do this. The PIN goes on working.'),
      );
    }
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(tr('Face ID or fingerprint is on.'))));
    Navigator.of(context).pop();
  }

  Future<void> _confirm() async {
    if (_password.text.isEmpty || _busy) return;
    setState(() => _busy = true);
    await _set(password: _password.text);
    if (mounted) setState(() => _busy = false);
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Scaffold(
      appBar: AppBar(
        title: Text(
          _step == _Step.face || widget.face
              ? tr('Face ID or fingerprint')
              : _another
              ? tr('Change PIN')
              : tr('Set up a PIN'),
        ),
      ),
      body: PageBody(
        children: [
          Semantics(
            header: true,
            liveRegion: true,
            child: Text(
              switch (_step) {
                _Step.old => tr('Enter your present PIN'),
                _Step.choose => tr('Choose a PIN of 6 digits'),
                _Step.again => tr('Enter the same PIN once more'),
                _Step.password => tr('Enter your password once more to set a PIN.'),
                _Step.face => tr('Open the app with your face or finger?'),
              },
              style: theme.textTheme.titleLarge,
              textAlign: TextAlign.center,
            ),
          ),
          if (_said case final said?) Notice(said),
          if (_step == _Step.password) ...[
            TextField(
              controller: _password,
              autofocus: true,
              obscureText: true,
              decoration: InputDecoration(labelText: tr('Password'), prefixIcon: const Icon(Icons.lock_outline)),
              autofillHints: const [AutofillHints.password],
              onSubmitted: (_) => _confirm(),
            ),
            BusyButton(label: tr('Continue'), icon: Icons.check, busy: _busy, onPressed: _confirm),
          ] else if (_step == _Step.face) ...[
            Center(
              child: ExcludeSemantics(child: Icon(faceIcon, size: 72, color: theme.colorScheme.primary)),
            ),
            Notice(
              tr(
                'Your phone asks you to save a passkey for this app: say yes. Your PIN goes on working. Everyone whose '
                'face or finger this phone knows, or who knows the code of the phone itself, can then open the app.',
              ),
              tone: Tone.plain,
            ),
            BusyButton(label: tr('Turn on'), icon: faceIcon, busy: _busy, onPressed: _turnOn),
            OutlinedButton(onPressed: _busy ? null : () => Navigator.of(context).pop(), child: Text(tr('Not now'))),
          ] else ...[
            // Another pad for each step: its dots are empty again.
            PinPad(key: ValueKey(_step), full: _typed),
            if (!_another && _step == _Step.choose)
              Notice(
                tr(
                  'The PIN opens the app on this phone in place of your username and password. What you may look at is '
                  'then also kept on this phone, locked by the PIN, so that you can see it without internet.',
                ),
                tone: Tone.plain,
              ),
          ],
        ],
      ),
    );
  }
}

/// On the home page, once after each time the password was given.
class PinOffer extends StatelessWidget {
  const PinOffer({super.key, required this.session});

  final Session session;

  @override
  Widget build(BuildContext context) => Card(
    child: Padding(
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        spacing: 12,
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            spacing: 14,
            children: [
              const Stamp(Icons.dialpad),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  spacing: 4,
                  children: [
                    Text(tr('Open the app with a PIN'), style: Theme.of(context).textTheme.titleMedium),
                    Text(tr('No password to type, and you can look at everything without internet too.')),
                  ],
                ),
              ),
            ],
          ),
          Pairs([
            OutlinedButton(
              onPressed: session.declinePin,
              child: Text(tr('Not now'), textAlign: TextAlign.center),
            ),
            FilledButton(
              onPressed: () =>
                  Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => PinPage(session: session))),
              child: Text(tr('Set up a PIN'), textAlign: TextAlign.center),
            ),
          ]),
        ],
      ),
    ),
  );
}
