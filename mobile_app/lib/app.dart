import 'package:material_ui/material_ui.dart';

import 'desk.dart';
import 'language.dart';
import 'phone.dart';
import 'screens/look.dart';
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

class _PhoneAppState extends State<PhoneApp> {
  final _navigator = GlobalKey<NavigatorState>();
  final _serials = SerialList();
  late final _desk = Desk(widget.phone, widget.session);
  late final AppLifecycleListener _lifecycle;
  String? _scope;
  bool _elsewhere = false; // a newer window has taken over

  @override
  void initState() {
    super.initState();
    widget.phone.claim(() {
      if (mounted && !_elsewhere) setState(() => _elsewhere = true);
    });
    widget.session.addListener(_stageChanged);
    _stageChanged();
    // The session may have ended while the app was away.
    _lifecycle = AppLifecycleListener(
      onShow: () {
        if (widget.session.stage is SignedIn) widget.session.refresh(quietly: true);
      },
    );
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    // The logo is there with the first page, not a moment after it.
    precacheImage(const AssetImage('assets/logo.png'), context);
  }

  @override
  void dispose() {
    _lifecycle.dispose();
    widget.session.removeListener(_stageChanged);
    _serials.dispose();
    _desk.dispose();
    super.dispose();
  }

  /// Signed out, or in as somebody else: the pages above the first one go, and
  /// with them all they hold.
  void _stageChanged() {
    final Session(:stage, :build) = widget.session;
    if (build.isNotEmpty && widget.phone.build.isNotEmpty && build != widget.phone.build) widget.phone.renew(build);
    final other = stage is! SignedIn || (_scope != null && _scope != stage.scope);
    if (stage is SignedIn) {
      _scope = stage.scope;
      _desk.signedIn(stage);
    }
    if (other) {
      _serials.clear();
      _navigator.currentState?.popUntil((route) => route.isFirst);
    }
  }

  @override
  Widget build(BuildContext context) => ValueListenableBuilder(
    valueListenable: _desk.look,
    builder: (context, look, _) => ListenableBuilder(
      listenable: widget.session,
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
        builder: (context, pages) => _elsewhere ? ElsewherePage(phone: widget.phone) : pages!,
        home: switch (widget.session.stage) {
          Opening() => const Scaffold(body: Center(child: CircularProgressIndicator())),
          final Stopped stage => StoppedPage(session: widget.session, stage: stage),
          final Shut stage => ShutPage(phone: widget.phone, session: widget.session, stage: stage),
          final SignedOut stage => SignInPage(session: widget.session, stage: stage),
          // Nothing of one person's is left for the next.
          final SignedIn stage => Shell(key: ValueKey(stage.scope), desk: _desk, serials: _serials),
        },
      ),
    ),
  );
}
