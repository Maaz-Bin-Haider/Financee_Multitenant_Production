import 'package:material_ui/material_ui.dart';

import '../language.dart';
import 'parts.dart' show Blank;

/// How long something on the home page moves. A phone set to reduce motion
/// gets none of it.
Duration moving(BuildContext context, int milliseconds) =>
    Duration(milliseconds: MediaQuery.disableAnimationsOf(context) ? 0 : milliseconds);

/// Whether the section around it has come into view, and whether it had before.
class _Arrival extends InheritedWidget {
  const _Arrival({required this.arrived, required this.before, required super.child});

  final bool arrived;
  final bool before;

  static _Arrival? of(BuildContext context) => context.dependOnInheritedWidgetOfExactType();

  @override
  bool updateShouldNotify(_Arrival old) => arrived != old.arrived;
}

/// Slides in as it is scrolled into view, the first time only.
class Arriving extends StatefulWidget {
  const Arriving({super.key, required this.before, required this.arrived, required this.child});

  /// Whether it has come in already.
  final bool before;
  final VoidCallback arrived;
  final Widget child;

  @override
  State<Arriving> createState() => _ArrivingState();
}

class _ArrivingState extends State<Arriving> with SingleTickerProviderStateMixin {
  late final _before = widget.before;
  late final _in = AnimationController(vsync: this, value: _before ? 1 : 0);
  late final _eased = CurvedAnimation(parent: _in, curve: Curves.easeOutCubic);
  late bool _arrived = _before;
  ScrollableState? _page;

  @override
  void initState() {
    super.initState();
    if (!_arrived) _watch();
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _page = Scrollable.maybeOf(context);
  }

  /// After each frame, until it is there: a finger moves it, and so does a
  /// section above it that gets its figures. It asks for no frame of its own.
  void _watch() => WidgetsBinding.instance.addPostFrameCallback((_) {
    if (mounted) _inView ? _arrive() : _watch();
  });

  /// Its top is on the screen, or passed it: a fast finger brings many at once.
  bool get _inView {
    final box = context.findRenderObject()! as RenderBox, page = _page?.context.findRenderObject() as RenderBox?;
    if (!box.attached || !box.hasSize) return false;
    return page == null || box.localToGlobal(Offset.zero, ancestor: page).dy <= page.size.height - 24;
  }

  void _arrive() {
    widget.arrived();
    setState(() => _arrived = true);
    _in
      ..duration = moving(context, 260)
      ..forward();
  }

  @override
  void dispose() {
    _eased.dispose();
    _in.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => _Arrival(
    arrived: _arrived,
    before: _before,
    child: FadeTransition(
      opacity: _eased,
      alwaysIncludeSemantics: true,
      child: AnimatedBuilder(
        animation: _eased,
        builder: (_, child) => Transform.translate(offset: Offset(0, 18 * (1 - _eased.value)), child: child),
        child: widget.child,
      ),
    ),
  );
}

/// A number that counts up to what it is, and from what it was. A screen
/// reader is told the figure itself, at once.
class Rolling extends StatelessWidget {
  const Rolling(this.value, this.text, {super.key, this.style});

  final int value;
  final String Function(int value) text;
  final TextStyle? style;

  @override
  Widget build(BuildContext context) {
    final arrival = _Arrival.of(context), there = arrival?.arrived ?? true;
    return Semantics(
      label: text(value),
      child: ExcludeSemantics(
        child: TweenAnimationBuilder<double>(
          // It begins there where its section had come in before.
          tween: Tween(begin: arrival?.before ?? false ? value.toDouble() : 0, end: there ? value.toDouble() : 0),
          duration: moving(context, 560),
          curve: Curves.easeOutCubic,
          builder: (_, now, _) => Text(text(now.round()), style: style),
        ),
      ),
    );
  }
}

/// How large a line's figure is beside the largest of them.
class Meter extends StatelessWidget {
  const Meter(this.part, this.colour, {super.key, this.height = 4});

  final double part;
  final Color colour;
  final double height;

  @override
  Widget build(BuildContext context) {
    final arrival = _Arrival.of(context), there = arrival?.arrived ?? true;
    return ClipRRect(
      borderRadius: BorderRadius.circular(2),
      child: ColoredBox(
        color: Theme.of(context).colorScheme.surfaceContainerHighest,
        child: TweenAnimationBuilder<double>(
          tween: Tween(begin: arrival?.before ?? false ? part : 0, end: there ? part : 0),
          duration: moving(context, 420),
          curve: Curves.easeOutCubic,
          builder: (_, now, _) => FractionallySizedBox(
            alignment: AlignmentDirectional.centerStart,
            widthFactor: now.clamp(0, 1),
            child: DecoratedBox(
              decoration: BoxDecoration(color: colour, borderRadius: BorderRadius.circular(2)),
              child: SizedBox(height: height),
            ),
          ),
        ),
      ),
    );
  }
}

/// Lines that are still to come.
class BlankLines extends StatelessWidget {
  const BlankLines(this.lines, {super.key});

  final int lines;

  @override
  Widget build(BuildContext context) => Semantics(
    label: tr('Loading…'),
    child: Column(
      children: [
        for (var n = 0; n < lines; n++)
          const Padding(
            padding: EdgeInsets.symmetric(horizontal: 16, vertical: 14),
            child: Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [Blank(width: 136, height: 14), Blank(width: 56, height: 14)],
            ),
          ),
      ],
    ),
  );
}
