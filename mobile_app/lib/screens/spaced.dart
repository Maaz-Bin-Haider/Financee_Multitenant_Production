import 'dart:math' show max, min;

import 'package:flutter/rendering.dart';
import 'package:flutter/widgets.dart';

/// The parts of a page, one under the other and as wide as it is. A part with
/// nothing to show leaves no space of its own, so the parts around it stand as
/// far apart as any others.
class Spaced extends MultiChildRenderObjectWidget {
  const Spaced({super.key, super.children, this.gap = 16});

  final double gap;

  @override
  RenderObject createRenderObject(BuildContext context) => _RenderSpaced(gap);

  @override
  void updateRenderObject(BuildContext context, covariant RenderObject renderObject) =>
      (renderObject as _RenderSpaced).gap = gap;
}

class _Place extends ContainerBoxParentData<RenderBox> {}

class _RenderSpaced extends RenderBox
    with ContainerRenderObjectMixin<RenderBox, _Place>, RenderBoxContainerDefaultsMixin<RenderBox, _Place> {
  _RenderSpaced(this._gap);

  double _gap;
  set gap(double value) {
    if (value == _gap) return;
    _gap = value;
    markNeedsLayout();
  }

  @override
  void setupParentData(RenderBox child) {
    if (child.parentData is! _Place) child.parentData = _Place();
  }

  /// Every part's place and the height of them all. A part that grows out of
  /// nothing brings its space along with it.
  double _set(double Function(RenderBox child) heightOf, [void Function(RenderBox child, double top)? place]) {
    var below = 0.0;
    for (var child = firstChild; child != null; child = childAfter(child)) {
      final height = heightOf(child);
      if (below > 0) below += min(_gap, height);
      place?.call(child, below);
      below += height;
    }
    return below;
  }

  double _widest(double Function(RenderBox child) widthOf) {
    var widest = 0.0;
    for (var child = firstChild; child != null; child = childAfter(child)) {
      widest = max(widest, widthOf(child));
    }
    return widest;
  }

  double _width(BoxConstraints constraints) => constraints.hasBoundedWidth
      ? constraints.maxWidth
      : constraints.constrainWidth(_widest((child) => child.getMaxIntrinsicWidth(double.infinity)));

  @override
  double computeMinIntrinsicWidth(double height) => _widest((child) => child.getMinIntrinsicWidth(double.infinity));

  @override
  double computeMaxIntrinsicWidth(double height) => _widest((child) => child.getMaxIntrinsicWidth(double.infinity));

  @override
  double computeMinIntrinsicHeight(double width) => _set((child) => child.getMinIntrinsicHeight(width));

  @override
  double computeMaxIntrinsicHeight(double width) => _set((child) => child.getMaxIntrinsicHeight(width));

  @override
  Size computeDryLayout(BoxConstraints constraints) {
    final width = _width(constraints), each = BoxConstraints.tightFor(width: width);
    return constraints.constrain(Size(width, _set((child) => child.getDryLayout(each).height)));
  }

  @override
  double? computeDistanceToActualBaseline(TextBaseline baseline) =>
      defaultComputeDistanceToFirstActualBaseline(baseline);

  @override
  void performLayout() {
    final width = _width(constraints), each = BoxConstraints.tightFor(width: width);
    final height = _set(
      (child) => (child..layout(each, parentUsesSize: true)).size.height,
      (child, top) => (child.parentData! as _Place).offset = Offset(0, top),
    );
    size = constraints.constrain(Size(width, height));
    assert(size.height >= height, 'The parts of a page need $height, and have ${size.height}.');
  }

  @override
  bool hitTestChildren(BoxHitTestResult result, {required Offset position}) =>
      defaultHitTestChildren(result, position: position);

  @override
  void paint(PaintingContext context, Offset offset) => defaultPaint(context, offset);
}
