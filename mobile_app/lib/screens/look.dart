import 'package:material_ui/material_ui.dart';

import '../language.dart';
import '../said.dart';
import 'motion.dart' show moving;

/// How the app looks: its colours, letters and shapes, and the night blue it
/// opens with (web/index.html), which on a page carries the one figure that
/// matters most.

const _navy = Color(0xFF17254C), _blue = Color(0xFF2563EB);

/// How round things are: a card, and what lies in one.
const cardCorner = BorderRadius.all(Radius.circular(18));
const boxCorner = BorderRadius.all(Radius.circular(14));

/// No distance between letters: any would break the joined ones of Urdu,
/// Arabic and Persian. Strong where something is named or counted. The letters
/// of every language are named here, since a button's or a choice's own style
/// takes none from the page.
TextStyle _letters([double? size, FontWeight? weight]) =>
    TextStyle(fontFamily: _font, fontFamilyFallback: letterFonts, letterSpacing: 0, fontSize: size, fontWeight: weight);

const _font = 'Roboto'; // Inter, by the name pubspec.yaml gives it

final _byBrightness = {for (final one in Brightness.values) one: _themeOf(one)};

ThemeData themeOf(Brightness brightness) => _byBrightness[brightness]!;

/// What lies on the night blue, by day as well.
final _night = _themeOf(
  Brightness.dark,
  const ColorScheme.dark(
    primary: Color(0xFFA9C7FF),
    onPrimary: _navy,
    surface: _navy,
    onSurface: Colors.white,
    onSurfaceVariant: Color(0xFFBECBE8),
    surfaceContainerHighest: Color(0xFF2C3D70),
    outlineVariant: Color(0xFF3A4B80),
    error: Color(0xFFFCA5A5),
  ),
);

ThemeData _themeOf(Brightness brightness, [ColorScheme? given]) {
  final dark = brightness == Brightness.dark;
  // The website's own colours (static/css/base_styling.css).
  final colours =
      given ??
      (dark
          ? ColorScheme.fromSeed(
              seedColor: const Color(0xFF2563EB),
              brightness: brightness,
              primary: const Color(0xFF8AB8FF),
              onPrimary: const Color(0xFF0B1A3D),
              secondaryContainer: const Color(0xFF25375F),
              onSecondaryContainer: const Color(0xFFD9E6FF),
              surface: const Color(0xFF121A2B),
              surfaceContainer: const Color(0xFF161F2F),
              surfaceContainerHigh: const Color(0xFF1A2434), // windows, and the calendar
              surfaceContainerHighest: const Color(0xFF202B3F),
              onSurface: const Color(0xFFE8EDF6),
              onSurfaceVariant: const Color(0xFFA7B3C8),
              outline: const Color(0xFF64748B),
              outlineVariant: const Color(0xFF243047),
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
              onSurface: const Color(0xFF14203A),
              onSurfaceVariant: const Color(0xFF4B5A72),
              outline: const Color(0xFF7C8BA1),
              outlineVariant: const Color(0xFFDFE6EF),
              error: const Color(0xFFB91C1C),
            ));
  const button = RoundedRectangleBorder(borderRadius: boxCorner);
  final edge = BorderSide(color: colours.outlineVariant), page = pageGround(brightness);
  const size = Size(64, 52); // a thumb's width
  // What is chosen among a few: the logo's night blue, so that it is not taken
  // for a button, which is blue.
  final chosen = dark ? const Color(0xFF34497F) : const Color(0xFF1E2F63);
  Color byState(Set<WidgetState> now, {required Color on, required Color off}) =>
      now.contains(WidgetState.selected) ? on : off;
  OutlineInputBorder box(Color colour, [double width = 1]) => OutlineInputBorder(
    borderRadius: boxCorner,
    borderSide: BorderSide(color: colour, width: width),
  );
  return ThemeData(
    colorScheme: colours,
    textTheme: TextTheme(
      displayLarge: _letters(),
      displayMedium: _letters(),
      displaySmall: _letters(34, FontWeight.w600),
      headlineLarge: _letters(32, FontWeight.w600),
      headlineMedium: _letters(30, FontWeight.w600),
      headlineSmall: _letters(24, FontWeight.w600),
      titleLarge: _letters(20, FontWeight.w600),
      titleMedium: _letters(16, FontWeight.w600),
      titleSmall: _letters(14, FontWeight.w600),
      bodyLarge: _letters(),
      bodyMedium: _letters(),
      bodySmall: _letters(),
      labelLarge: _letters(15, FontWeight.w600),
      labelMedium: _letters(12, FontWeight.w600),
      labelSmall: _letters(),
    ),
    fontFamily: _font,
    fontFamilyFallback: letterFonts,
    scaffoldBackgroundColor: page,
    // One with the page, until something is scrolled under it.
    appBarTheme: AppBarTheme(
      backgroundColor: WidgetStateColor.resolveWith(
        (now) => now.contains(WidgetState.scrolledUnder) ? colours.surface : page,
      ),
      surfaceTintColor: Colors.transparent,
      shadowColor: _navy.withValues(alpha: .35),
      scrolledUnderElevation: 2,
      centerTitle: false,
      titleSpacing: 4, // from the way back; the four pages of the bar have none
    ),
    navigationBarTheme: NavigationBarThemeData(
      backgroundColor: colours.surface,
      surfaceTintColor: Colors.transparent,
      height: 68,
      iconTheme: WidgetStateProperty.resolveWith(
        (now) => IconThemeData(
          size: 24,
          color: byState(now, on: colours.onSecondaryContainer, off: colours.onSurfaceVariant),
        ),
      ),
      labelTextStyle: WidgetStateProperty.resolveWith(
        (now) => _letters(12, now.contains(WidgetState.selected) ? FontWeight.w600 : null).copyWith(
          color: byState(now, on: colours.onSurface, off: colours.onSurfaceVariant),
        ),
      ),
    ),
    bottomSheetTheme: BottomSheetThemeData(
      backgroundColor: dark ? colours.surface : page,
      surfaceTintColor: Colors.transparent,
      dragHandleColor: colours.outline.withValues(alpha: .5),
      dragHandleSize: const Size(40, 5),
      shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(28))),
    ),
    dialogTheme: DialogThemeData(
      surfaceTintColor: Colors.transparent,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(24)),
    ),
    snackBarTheme: SnackBarThemeData(
      behavior: SnackBarBehavior.floating,
      backgroundColor: dark ? const Color(0xFFE8EDF6) : _navy,
      contentTextStyle: _letters(15).copyWith(color: dark ? _navy : Colors.white),
      shape: const RoundedRectangleBorder(borderRadius: boxCorner),
    ),
    cardTheme: CardThemeData(
      elevation: dark ? 0 : 1.5,
      shadowColor: _navy.withValues(alpha: .28),
      surfaceTintColor: Colors.transparent,
      color: colours.surface,
      margin: EdgeInsets.zero,
      shape: RoundedRectangleBorder(borderRadius: cardCorner, side: edge),
    ),
    dividerTheme: DividerThemeData(color: colours.outlineVariant, space: 1, thickness: 1),
    listTileTheme: ListTileThemeData(iconColor: colours.onSurfaceVariant, minVerticalPadding: 10),
    filledButtonTheme: FilledButtonThemeData(
      style: FilledButton.styleFrom(
        minimumSize: size,
        shape: button,
        // The logo's blue, in the dark as well.
        backgroundColor: _blue,
        foregroundColor: Colors.white,
        disabledBackgroundColor: colours.onSurface.withValues(alpha: .12),
        disabledForegroundColor: colours.onSurface.withValues(alpha: .38),
      ),
    ),
    outlinedButtonTheme: OutlinedButtonThemeData(
      style: OutlinedButton.styleFrom(
        minimumSize: size,
        shape: button,
        backgroundColor: colours.surface,
        side: BorderSide(color: dark ? colours.outline : const Color(0xFFC3CFDF)),
      ),
    ),
    floatingActionButtonTheme: FloatingActionButtonThemeData(
      backgroundColor: _blue,
      foregroundColor: Colors.white,
      elevation: 4,
      highlightElevation: 2,
      shape: const RoundedRectangleBorder(borderRadius: BorderRadius.all(Radius.circular(18))),
      extendedTextStyle: _letters(15, FontWeight.w600),
    ),
    segmentedButtonTheme: SegmentedButtonThemeData(
      style: SegmentedButton.styleFrom(
        minimumSize: const Size(0, 46),
        backgroundColor: colours.surface,
        selectedBackgroundColor: chosen,
        foregroundColor: colours.onSurfaceVariant,
        selectedForegroundColor: Colors.white,
        side: edge,
        shape: button,
      ),
    ),
    chipTheme: ChipThemeData(
      showCheckmark: false,
      color: WidgetStateProperty.resolveWith((now) => byState(now, on: chosen, off: colours.surface)),
      side: WidgetStateBorderSide.resolveWith(
        (now) => BorderSide(
          color: byState(now, on: chosen, off: colours.outlineVariant),
        ),
      ),
      shape: const StadiumBorder(),
      labelStyle: _letters(14).copyWith(
        color: WidgetStateColor.resolveWith((now) => byState(now, on: Colors.white, off: colours.onSurfaceVariant)),
      ),
      padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 9),
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: colours.surface,
      border: box(colours.outline),
      enabledBorder: box(dark ? colours.outline : const Color(0xFFB4C1D3)),
      focusedBorder: box(colours.primary, 2),
    ),
  );
}

/// What the pages lie on; web/index.html has the same.
Color pageGround(Brightness brightness) =>
    brightness == Brightness.dark ? const Color(0xFF0A0F1E) : const Color(0xFFF0F4F8);

/// The night blue, with the light of the logo in one corner and its two
/// stacks of coins, faint, in the other.
class Night extends StatelessWidget {
  const Night({super.key, required this.child, this.padding = const EdgeInsets.all(18)});

  final Widget child;
  final EdgeInsetsGeometry padding;

  @override
  Widget build(BuildContext context) {
    final rtl = Directionality.of(context) == TextDirection.rtl;
    return Theme(
      data: _night,
      child: Material(
        color: _navy,
        borderRadius: const BorderRadius.all(Radius.circular(22)),
        clipBehavior: Clip.antiAlias,
        elevation: 3,
        shadowColor: _navy.withValues(alpha: .7),
        textStyle: _night.textTheme.bodyMedium,
        child: CustomPaint(
          painter: _Coins(rtl: rtl),
          child: Padding(padding: padding, child: child),
        ),
      ),
    );
  }
}

class _Coins extends CustomPainter {
  const _Coins({required this.rtl});

  final bool rtl;

  @override
  void paint(Canvas canvas, Size size) {
    if (rtl) {
      canvas
        ..translate(size.width, 0)
        ..scale(-1, 1);
    }
    final all = Offset.zero & size;
    void light(Alignment at, double wide, Color colour) => canvas.drawRect(
      all,
      Paint()
        ..shader = RadialGradient(
          center: at,
          radius: wide,
          colors: [colour, colour.withValues(alpha: 0)],
        ).createShader(all),
    );
    canvas.drawRect(
      all,
      Paint()
        ..shader = const LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [Color(0xFF223875), _navy, Color(0xFF111A39)],
        ).createShader(all),
    );
    light(const Alignment(1.05, -1.2), 1.1, const Color(0xCC3F6FEE));
    // The coins of logo/logo.svg: each a rim, seen a little from above.
    final rim = Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.4
      ..color = Colors.white.withValues(alpha: .1);
    void stack(double x, double top, int coins) {
      const wide = 41.0, high = 17.0, apart = 15.0;
      canvas.drawOval(Rect.fromCenter(center: Offset(x, top), width: 2 * wide, height: 2 * high), rim);
      for (var n = 1; n <= coins; n++) {
        final at = Rect.fromCenter(center: Offset(x, top + n * apart), width: 2 * wide, height: 2 * high);
        canvas.drawArc(at, 0, 3.1416, false, rim);
      }
    }

    stack(size.width - 34, size.height - 92, 6);
    stack(size.width - 88, size.height - 38, 4);
  }

  @override
  bool shouldRepaint(_Coins old) => old.rtl != rtl;
}

/// A picture on a small ground of its own, in the colour of what it means:
/// blue leads somewhere, green is money in, red is money out.
class Stamp extends StatelessWidget {
  const Stamp(this.icon, {super.key, this.tone, this.size = 36, this.full = false});

  final IconData icon;
  final Tone? tone;
  final double size;

  /// White on the colour, for what is pressed most.
  final bool full;

  @override
  Widget build(BuildContext context) {
    final colours = Theme.of(context).colorScheme, dark = colours.brightness == Brightness.dark;
    final ink = colours.ink(tone) ?? colours.primary;
    final solid = switch (tone) {
      Tone.good => const Color(0xFF15803D),
      Tone.bad => const Color(0xFFC02626),
      _ => _blue,
    };
    return Container(
      width: size,
      height: size,
      decoration: BoxDecoration(
        color: full ? solid : ink.withValues(alpha: dark ? .16 : .1),
        borderRadius: BorderRadius.circular(size * .3),
      ),
      child: Pic(icon, size: size * .52, color: full ? Colors.white : ink),
    );
  }
}

/// Gives a little under the finger, and comes back.
class Springy extends StatefulWidget {
  const Springy({super.key, required this.child});

  final Widget child;

  @override
  State<Springy> createState() => _SpringyState();
}

class _SpringyState extends State<Springy> {
  Offset? _from;

  void _held(Offset? from) {
    if (mounted && (_from == null) != (from == null)) setState(() => _from = from);
  }

  @override
  Widget build(BuildContext context) => Listener(
    onPointerDown: (at) => _held(at.position),
    // A finger that scrolls presses nothing.
    onPointerMove: (at) {
      if (_from case final from? when (at.position - from).distance > 12) _held(null);
    },
    onPointerUp: (_) => _held(null),
    onPointerCancel: (_) => _held(null),
    child: AnimatedScale(
      scale: _from == null ? 1 : .97,
      duration: moving(context, 110),
      curve: Curves.easeOut,
      child: widget.child,
    ),
  );
}

/// The app's colours, each with one meaning: green saves, and is money in;
/// red deletes, and is money out; amber warns; blue goes somewhere. They are
/// the website's (static/css/money_colours.css).
extension Inks on ColorScheme {
  bool get _dark => brightness == Brightness.dark;

  /// A word or a figure in that tone; null leaves it as it is.
  Color? ink(Tone? tone) => switch (tone) {
    Tone.good => _dark ? const Color(0xFF86EFAC) : const Color(0xFF166534),
    Tone.bad => _dark ? const Color(0xFFFCA5A5) : const Color(0xFFB91C1C),
    Tone.warn => _dark ? const Color(0xFFFDBA74) : const Color(0xFF9A3412),
    Tone.plain || null => null,
  };

  /// What a notice in that tone lies on.
  Color ground(Tone tone) => switch (tone) {
    Tone.good => _dark ? const Color(0xFF11261A) : const Color(0xFFE9F6EE),
    Tone.bad => _dark ? const Color(0xFF3A1519) : const Color(0xFFFEF2F2),
    Tone.warn => _dark ? const Color(0xFF33200F) : const Color(0xFFFFF7ED),
    Tone.plain => surfaceContainerHighest,
  };
}

/// Arrows that mean money in and out, or a figure that rises: the same in every
/// language. Any other picture that points somewhere turns with the writing.
final _upright = {
  Icons.call_received,
  Icons.call_made,
  Icons.south_west,
  Icons.north_east,
  Icons.trending_up,
  Icons.trending_down,
};

/// A picture from the app's set.
class Pic extends StatelessWidget {
  const Pic(this.icon, {super.key, this.size, this.color});

  final IconData icon;
  final double? size;
  final Color? color;

  @override
  Widget build(BuildContext context) =>
      Icon(icon, size: size, color: color, textDirection: _upright.contains(icon) ? TextDirection.ltr : null);
}

/// A button beside the page's main one: the blue, softly.
ButtonStyle softStyle(BuildContext context) {
  final ColorScheme(:secondaryContainer, :onSecondaryContainer) = Theme.of(context).colorScheme;
  return FilledButton.styleFrom(backgroundColor: secondaryContainer, foregroundColor: onSecondaryContainer);
}

/// The buttons that write to the books, and those that take out of them.
final savesStyle = FilledButton.styleFrom(backgroundColor: const Color(0xFF15803D), foregroundColor: Colors.white);
final deletesStyle = FilledButton.styleFrom(backgroundColor: const Color(0xFFB91C1C), foregroundColor: Colors.white);
