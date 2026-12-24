import 'dart:async';

import 'package:flutter/foundation.dart' show defaultTargetPlatform;
import 'package:material_ui/material_ui.dart';

import 'ahead.dart';
import 'desk.dart';
import 'language.dart';
import 'phone.dart';
import 'screens/back_swipe.dart';
import 'screens/look.dart';
import 'screens/parts.dart' show Tone, Inks;
import 'screens/pin.dart';
import 'screens/shell.dart';
import 'screens/sign_in.dart';
import 'serials.dart';
import 'session.dart';

/// What the app is called, on its pages and under its icon (web/manifest.json).
const appName = 'Financee Go';

class PhoneApp extends StatefulWidget {
  const PhoneApp({super.key, required this.phone, required this.session});

  final Phone phone;
  final Session session;

  @override
  State<PhoneApp> createState() => _PhoneAppState();
}

class _PhoneAppState extends State<PhoneApp> with WidgetsBindingObserver {
  final _navigator = GlobalKey<NavigatorState>();
  final _serials = SerialList();
  late final _desk = Desk(widget.phone, widget.session);
  late final _ahead = Ahead(_desk);
  late final AppLifecycleListener _lifecycle;
  String? _owner;
  bool _wasLocked = false;
  bool _elsewhere = false; // a newer window has taken over

  Session get _session => widget.session;

  /// How long the app may be out of sight before it asks for the PIN again.
  static const _away = Duration(minutes: 5);
  DateTime? _left;
  Timer? _leaving;

  /// While there is no internet: tries again, and when it last came back.
  static const _again = Duration(seconds: 15);
  Timer? _trying;
  DateTime? _back;

  /// The browser of any other phone leaves going back to the app.
  final _swipes = defaultTargetPlatform == TargetPlatform.iOS;

  @override
  void initState() {
    super.initState();
    if (_swipes) widget.phone.holdEdges();
    // Before the navigator's own: a page under the lock is not closed by the
    // phone's back button.
    WidgetsBinding.instance.addObserver(this);
    widget.phone.claim(() {
      if (mounted && !_elsewhere) setState(() => _elsewhere = true);
    });
    _session.addListener(_stageChanged);
    _session.cut.addListener(_cutChanged);
    widget.phone.network((on) {
      if (!mounted) return;
      if (!on) _session.cut.value = true;
      if (on) _try();
    });
    _stageChanged();
    // The session may have ended while the app was away.
    _lifecycle = AppLifecycleListener(onHide: _hidden, onShow: _shown);
  }

  void _hidden() {
    _left = DateTime.now();
    if (_session.door == null) return;
    _leaving?.cancel();
    _leaving = Timer(_away, _session.lock);
  }

  void _shown() {
    _leaving?.cancel();
    // A phone stops the clock of an app that is out of sight.
    if (_left case final left? when DateTime.now().difference(left) >= _away) _session.lock();
    _left = null;
    _try();
  }

  void _try() {
    if (_session.stage is SignedIn && !_session.locked) _session.refresh(quietly: true);
  }

  void _cutChanged() {
    _trying?.cancel();
    if (_session.cut.value) {
      _trying = Timer.periodic(_again, (_) => _try());
      return;
    }
    // Where it comes and goes, the pages do not ask again each time.
    if (_session.stage is! SignedIn || _session.locked) return;
    final now = DateTime.now(), since = _back == null ? _again : now.difference(_back!);
    _trying = Timer(since >= _again ? Duration.zero : _again - since, () {
      _back = DateTime.now();
      _desk.reconnected();
      _ahead.wake();
    });
  }

  @override
  Future<bool> didPopRoute() async => _session.locked;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    // The logo is there with the first page, not a moment after it.
    precacheImage(const AssetImage('assets/logo.png'), context);
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _leaving?.cancel();
    _trying?.cancel();
    _lifecycle.dispose();
    _session.removeListener(_stageChanged);
    _session.cut.removeListener(_cutChanged);
    _serials.dispose();
    _ahead.dispose();
    _desk.dispose();
    super.dispose();
  }

  /// Signed out, or in as somebody else: the pages above the first one go, and
  /// with them all they hold. The same person who comes in again, by their PIN,
  /// goes on where they were.
  void _stageChanged() {
    final Session(:stage, :build, :locked) = _session;
    if (build.isNotEmpty && widget.phone.build.isNotEmpty && build != widget.phone.build) {
      // With a PIN the app is not opened anew in the middle of something: it
      // would ask for the PIN.
      widget.phone.renew(build, () => _session.door == null || _session.locked);
    }
    final other = stage is! SignedIn || (_owner != null && _owner != stage.owner);
    if (stage is SignedIn) {
      _owner = stage.owner;
      _desk.signedIn(stage);
    }
    if (other) {
      _serials.clear();
      _navigator.currentState?.popUntil((route) => route.isFirst);
    }
    if (locked) FocusManager.instance.primaryFocus?.unfocus();
    // What did not come while the session had ended is asked for again.
    if (_wasLocked && !locked && stage is SignedIn) scheduleMicrotask(_desk.reconnected);
    _wasLocked = locked;
    _ahead.wake();
  }

  /// The pages, under the bar that there is no internet, and under the lock.
  Widget _framed(BuildContext context, Widget pages) {
    final cut = _session.cut.value && _session.stage is SignedIn;
    final around = MediaQuery.of(context), shown = _swipes ? BackSwipe(pages: _navigator, child: pages) : pages;
    return Stack(
      fit: StackFit.expand,
      children: [
        // They stay as they are, with an entry that was begun, and nothing of
        // them is drawn, read out or typed into.
        Offstage(
          key: const ValueKey('pages'),
          offstage: _session.locked,
          child: TickerMode(
            enabled: !_session.locked,
            child: ExcludeFocus(
              excluding: _session.locked,
              child: Column(
                children: [
                  if (cut) const _NoInternet(),
                  Expanded(
                    key: const ValueKey('pages'),
                    child: MediaQuery(
                      data: cut ? around.removePadding(removeTop: true) : around,
                      // A page hides what was drawn before it from a screen reader, and that is the bar.
                      child: Semantics(container: true, child: shown),
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
        if (_session.locked) LockPage(session: _session),
      ],
    );
  }

  @override
  Widget build(BuildContext context) => ValueListenableBuilder(
    valueListenable: _desk.look,
    builder: (context, look, _) => ListenableBuilder(
      listenable: Listenable.merge([_session, _session.cut]),
      builder: (context, _) => MaterialApp(
        title: appName,
        locale: language.locale,
        supportedLocales: [for (final one in Language.values) one.locale],
        localizationsDelegates: wordsOfFlutter,
        navigatorKey: _navigator,
        debugShowCheckedModeBanner: false,
        theme: themeOf(Brightness.light),
        darkTheme: themeOf(Brightness.dark),
        themeMode: switch (look) {
          Brightness.light => ThemeMode.light,
          Brightness.dark => ThemeMode.dark,
          null => ThemeMode.system,
        },
        // In place of every page, with what they hold.
        builder: (context, pages) => _elsewhere ? ElsewherePage(phone: widget.phone) : _framed(context, pages!),
        home: switch (_session.stage) {
          Opening() => const Scaffold(body: Center(child: CircularProgressIndicator())),
          final Stopped stage => StoppedPage(session: _session, stage: stage),
          final Shut stage => ShutPage(phone: widget.phone, session: _session, stage: stage),
          final SignedOut stage => SignInPage(session: _session, stage: stage),
          // Nothing of one person's is left for the next.
          final SignedIn stage => Shell(key: ValueKey(stage.owner), desk: _desk, serials: _serials, ahead: _ahead),
        },
      ),
    ),
  );
}

/// Over every page while the server cannot be reached.
class _NoInternet extends StatelessWidget {
  const _NoInternet();

  @override
  Widget build(BuildContext context) {
    final colours = Theme.of(context).colorScheme, front = colours.ink(Tone.warn);
    return Semantics(
      liveRegion: true,
      child: Material(
        color: Color.alphaBlend(colours.ground(Tone.warn), colours.surface),
        child: SafeArea(
          bottom: false,
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
            child: Row(
              mainAxisAlignment: MainAxisAlignment.center,
              spacing: 8,
              children: [
                Icon(Icons.cloud_off_outlined, size: 18, color: front),
                Flexible(
                  child: Text(
                    tr('No internet. You can look, but nothing can be saved.'),
                    style: Theme.of(context).textTheme.bodySmall?.copyWith(color: front, fontWeight: FontWeight.w600),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
