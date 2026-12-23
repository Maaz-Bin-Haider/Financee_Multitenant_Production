import 'package:material_ui/material_ui.dart';

import 'desk.dart';
import 'language.dart';
import 'phone.dart';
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

  static const _joined = TextStyle(letterSpacing: 0);

  static ThemeData _theme(Brightness brightness) {
    final dark = brightness == Brightness.dark;
    // The website's own colours (static/css/base_styling.css).
    final colours = dark
        ? ColorScheme.fromSeed(
            seedColor: const Color(0xFF2563EB),
            brightness: brightness,
            primary: const Color(0xFF8AB8FF),
            surface: const Color(0xFF111827),
            surfaceContainer: const Color(0xFF161F2F),
            surfaceContainerHigh: const Color(0xFF1A2434), // windows, and the calendar
            surfaceContainerHighest: const Color(0xFF1F2937),
            error: const Color(0xFFFCA5A5),
          )
        : ColorScheme.fromSeed(
            seedColor: const Color(0xFF2563EB),
            primary: const Color(0xFF2563EB),
            primaryContainer: const Color(0xFFDBEAFE),
            onPrimaryContainer: const Color(0xFF1E3A8A),
            secondaryContainer: const Color(0xFFDBEAFE), // what is chosen
            onSecondaryContainer: const Color(0xFF1E3A8A),
            surface: Colors.white,
            surfaceContainerLow: Colors.white,
            surfaceContainer: Colors.white,
            surfaceContainerHigh: Colors.white, // windows, and the calendar
            surfaceContainerHighest: const Color(0xFFE6ECF3),
            onSurface: const Color(0xFF1E293B),
            onSurfaceVariant: const Color(0xFF475569),
            outline: const Color(0xFF7C8BA1),
            outlineVariant: const Color(0xFFDCE3EC),
            error: const Color(0xFFB91C1C),
          );
    const shape = RoundedRectangleBorder(borderRadius: BorderRadius.all(Radius.circular(12)));
    // White on nearly white needs an edge, and a box to write in a white ground.
    final card = dark ? shape : shape.copyWith(side: BorderSide(color: colours.outlineVariant));
    final ground = dark ? null : colours.surface;
    const size = Size(64, 52); // a thumb's width
    return ThemeData(
      colorScheme: colours,
      // Letters set apart, as Flutter would have them, break the joined ones of
      // Urdu, Arabic and Persian.
      textTheme: const TextTheme(
        displayLarge: _joined,
        displayMedium: _joined,
        displaySmall: _joined,
        headlineLarge: _joined,
        headlineMedium: _joined,
        headlineSmall: _joined,
        titleLarge: _joined,
        titleMedium: _joined,
        titleSmall: _joined,
        bodyLarge: _joined,
        bodyMedium: _joined,
        bodySmall: _joined,
        labelLarge: _joined,
        labelMedium: _joined,
        labelSmall: _joined,
      ),
      fontFamily: 'Roboto', // Inter, by the name pubspec.yaml gives it
      fontFamilyFallback: letterFonts,
      scaffoldBackgroundColor: dark ? const Color(0xFF0A0F1E) : const Color(0xFFF0F4F8),
      appBarTheme: AppBarTheme(backgroundColor: colours.surface, scrolledUnderElevation: 1, centerTitle: false),
      navigationBarTheme: NavigationBarThemeData(backgroundColor: colours.surface),
      bottomSheetTheme: BottomSheetThemeData(backgroundColor: colours.surface),
      cardTheme: CardThemeData(elevation: 0, color: colours.surface, margin: EdgeInsets.zero, shape: card),
      filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(minimumSize: size, shape: shape),
      ),
      outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(minimumSize: size, shape: shape, backgroundColor: ground),
      ),
      segmentedButtonTheme: SegmentedButtonThemeData(
        style: SegmentedButton.styleFrom(backgroundColor: ground, selectedBackgroundColor: colours.secondaryContainer),
      ),
      inputDecorationTheme: InputDecorationTheme(
        filled: !dark,
        fillColor: ground,
        border: const OutlineInputBorder(borderRadius: BorderRadius.all(Radius.circular(12))),
        enabledBorder: OutlineInputBorder(
          borderRadius: const BorderRadius.all(Radius.circular(12)),
          borderSide: BorderSide(color: colours.outline),
        ),
      ),
    );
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
        theme: _theme(Brightness.light),
        darkTheme: _theme(Brightness.dark),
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
