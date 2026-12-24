import 'package:material_ui/material_ui.dart';

/// An iPhone's swipe from the edge of the screen, for all that the pages do not
/// follow the finger with themselves. Phone.holdEdges keeps the browser's own
/// swipe away, and with it Back; an ordinary page has Flutter's in its place. An
/// open window, a page that asks before it is left and another tab than Home
/// have none: there the swipe is what the arrow is, once the finger is up.
class BackSwipe extends StatefulWidget {
  const BackSwipe({super.key, required this.pages, required this.child});

  final GlobalKey<NavigatorState> pages;
  final Widget child;

  @override
  State<BackSwipe> createState() => _BackSwipeState();
}

class _BackSwipeState extends State<BackSwipe> {
  static const _edge = 24.0; // EDGE in web/phone.js
  static const _far = 64.0;

  /// The one finger there is, where it came down, and whether it has to go to
  /// the right (1) or to the left (-1).
  int? _finger;
  Offset _from = Offset.zero;
  int _way = 1;
  bool _followed = false;

  void _down(PointerDownEvent event) {
    // Two fingers are no swipe.
    if (_finger != null) {
      _finger = null;
      return;
    }
    final x = event.position.dx;
    final fromRight = Directionality.of(context) == TextDirection.rtl && x >= MediaQuery.sizeOf(context).width - _edge;
    // The left edge in every language: the phone itself may be in English.
    if (x > _edge && !fromRight) return;
    _finger = event.pointer;
    _from = event.position;
    _way = fromRight ? -1 : 1;
    _followed = false;
  }

  /// Heard before the page itself lets go of the finger.
  void _look(PointerEvent event) {
    if (event.pointer == _finger) _followed |= widget.pages.currentState?.userGestureInProgress ?? false;
  }

  void _up(PointerUpEvent event) {
    if (event.pointer != _finger) return;
    _look(event);
    _finger = null;
    final gone = event.position - _from, far = gone.dx * _way;
    if (!_followed && far >= _far && far > 2 * gone.dy.abs()) widget.pages.currentState?.maybePop().ignore();
  }

  void _cancel(PointerCancelEvent event) {
    if (event.pointer == _finger) _finger = null;
  }

  @override
  Widget build(BuildContext context) => Listener(
    behavior: HitTestBehavior.translucent,
    onPointerDown: _down,
    onPointerMove: _look,
    onPointerUp: _up,
    onPointerCancel: _cancel,
    child: widget.child,
  );
}
