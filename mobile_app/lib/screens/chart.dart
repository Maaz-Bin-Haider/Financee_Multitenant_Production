import 'dart:math' as math;

import 'package:material_ui/material_ui.dart';

import '../amounts.dart';
import '../board.dart';
import '../language.dart';
import 'motion.dart';
import 'parts.dart';

/// The two colours of the chart, told apart by those who do not see red and
/// green, on the ground of a card.
extension ChartColours on ColorScheme {
  Color get sale => brightness == Brightness.dark ? const Color(0xFF3B82F6) : const Color(0xFF2563EB);
  Color get profit => brightness == Brightness.dark ? const Color(0xFF16A34A) : const Color(0xFF15803D);
}

/// The lines behind the bars: at round figures, with nought among them.
class Scale {
  factory Scale(Iterable<int> values) {
    final most = values.fold(0, math.max), least = values.fold(0, math.min);
    var step = 100.0; // one, in hundredths
    final wanted = (most - least) / 3;
    while (step < wanted) {
      final tens = math.pow(10, (math.log(step) / math.ln10 + 1e-9).floor()), lead = step / tens;
      step =
          tens *
          (lead < 1.5
              ? 2
              : lead < 3
              ? 5
              : 10);
    }
    final low = (least / step).floor(), high = math.max(low + 1, (most / step).ceil());
    return Scale._([for (var n = low; n <= high; n++) n * step]);
  }

  const Scale._(this.ticks);

  /// From the lowest to the highest.
  final List<double> ticks;

  double get low => ticks.first;
  double get _height => ticks.last - ticks.first;

  /// How high up that is, from 0 to 1.
  double at(num value) => (value - low) / _height;
}

/// Sale, and profit on goods under it on a scale of its own, by day or by
/// month. A tap picks a bar; a finger drawn along them reads each one.
class TrendChart extends StatefulWidget {
  const TrendChart(this.trend, {super.key});

  final Trend trend;

  @override
  State<TrendChart> createState() => _TrendChartState();
}

class _TrendChartState extends State<TrendChart> with SingleTickerProviderStateMixin {
  late final _move = AnimationController(vsync: this);

  /// The bar under the finger, and the one last tapped.
  int? _read;
  int? _picked;
  bool _begun = false;

  List<Sold> get _bars => widget.trend.bars;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (_begun) return;
    _begun = true;
    _rise();
  }

  void _rise() => _move
    ..duration = moving(context, 640)
    ..forward(from: 0);

  @override
  void didUpdateWidget(TrendChart old) {
    super.didUpdateWidget(old);
    if (identical(old.trend, widget.trend)) return;
    _read = _picked = null;
    _rise();
  }

  @override
  void dispose() {
    _move.dispose();
    super.dispose();
  }

  static const _left = 52.0;

  int _under(double x, double width) {
    final from = language.rtl ? width - x : x;
    return ((from - _left) / ((width - _left) / _bars.length)).floor().clamp(0, _bars.length - 1);
  }

  /// "Wed", "23" or "Dec", under a bar; and the whole of it, over the chart.
  String _name(Sold bar) => switch (widget.trend.pace) {
    Pace.month => shortMonth(bar.day),
    Pace.week => dayAndMonth(bar.day),
    Pace.day => _bars.length <= 7 ? weekDay(bar.day) : '${int.parse(bar.day.substring(8))}',
  };
  String _long(Sold bar) => paceName(bar.day, widget.trend.pace);

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context), colours = theme.colorScheme, trend = widget.trend;
    final shown = _read ?? _picked;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Padding(padding: const EdgeInsets.fromLTRB(16, 12, 16, 4), child: _reading(theme, shown)),
        LayoutBuilder(
          builder: (context, box) {
            final width = box.maxWidth - 24;
            return Semantics(
              image: true,
              label: '${_saleName(trend.pace)}. ${trend.about}',
              child: GestureDetector(
                behavior: HitTestBehavior.opaque,
                excludeFromSemantics: true,
                onTapUp: (at) {
                  final bar = _under(at.localPosition.dx - 12, width);
                  setState(() => _picked = _picked == bar ? null : bar);
                },
                onHorizontalDragUpdate: (at) => setState(() => _read = _under(at.localPosition.dx - 12, width)),
                onHorizontalDragEnd: (_) => setState(() => _read = null),
                onHorizontalDragCancel: () => setState(() => _read = null),
                child: Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 12),
                  child: CustomPaint(
                    size: Size(width, 264),
                    painter: _Bars(
                      move: _move,
                      panels: [
                        _Panel(_saleName(trend.pace), [for (final bar in _bars) bar.sale], colours.sale, .62),
                        _Panel(_profitName(trend.pace), [for (final bar in _bars) bar.profit], colours.profit, .38),
                      ],
                      names: [for (final bar in _bars) _name(bar)],
                      shown: shown,
                      line: colours.outlineVariant,
                      words: theme.textTheme.bodySmall!.copyWith(color: colours.onSurfaceVariant, fontSize: 11),
                      title: theme.textTheme.labelMedium!.copyWith(color: colours.onSurface),
                      left: _left,
                      rtl: language.rtl,
                      scaler: MediaQuery.textScalerOf(context).clamp(maxScaleFactor: 1.3),
                    ),
                  ),
                ),
              ),
            );
          },
        ),
        const SizedBox(height: 8),
      ],
    );
  }

  /// The bar under the finger or picked, or all of them: always in one place,
  /// so nothing moves while a finger does.
  Widget _reading(ThemeData theme, int? shown) {
    final trend = widget.trend, bar = shown == null ? null : _bars[shown], colours = theme.colorScheme;
    final sale = bar?.sale ?? trend.sale, profit = bar?.profit ?? trend.profit;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      spacing: 6,
      children: [
        Text(
          bar == null ? trend.about : _long(bar),
          style: theme.textTheme.bodyMedium?.copyWith(fontWeight: FontWeight.w600),
        ),
        Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          spacing: 12,
          children: [
            Coloured(colours.sale, bar == null ? tr('Total sale') : tr('Sale'), ltr(whole(sale))),
            Coloured(colours.profit, tr('Profit on goods'), ltr(whole(profit)), tone: toneOf(profit)),
          ],
        ),
      ],
    );
  }
}

/// What a colour of a chart stands for, with its figure.
class Coloured extends StatelessWidget {
  const Coloured(this.colour, this.name, this.figure, {super.key, this.tone, this.about});

  final Color colour;
  final String name;
  final String figure;
  final Tone? tone;
  final String? about;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context),
        quiet = theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.onSurfaceVariant);
    return Expanded(
      child: MergeSemantics(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              spacing: 6,
              children: [
                DecoratedBox(
                  decoration: BoxDecoration(color: colour, borderRadius: BorderRadius.circular(3)),
                  child: const SizedBox.square(dimension: 10),
                ),
                Flexible(child: Text(name, style: quiet)),
              ],
            ),
            FittedBox(
              fit: BoxFit.scaleDown,
              child: Text(
                figure,
                style: theme.textTheme.titleMedium?.copyWith(
                  color: theme.colorScheme.ink(tone),
                  fontFeatures: const [FontFeature.tabularFigures()],
                ),
              ),
            ),
            if (about case final about?) Text(about, style: quiet),
          ],
        ),
      ),
    );
  }
}

/// How much of what was sold is cost, and how much is profit: one bar, with
/// both named under it.
class SplitBar extends StatelessWidget {
  const SplitBar({super.key, required this.cost, required this.profit});

  final int cost;
  final int profit;

  @override
  Widget build(BuildContext context) {
    final colours = Theme.of(context).colorScheme, all = cost + profit;
    // A loss is no part of the sale: the cost is all of it, and more.
    final share = all <= 0 || profit <= 0 ? 0.0 : profit / all;
    Widget part(Color colour, double size) => Expanded(
      flex: (size * 1000).ceil(),
      child: DecoratedBox(
        decoration: BoxDecoration(color: colour, borderRadius: BorderRadius.circular(4)),
        child: const SizedBox(height: 14),
      ),
    );
    String size(double part) => ltr('${(part * 100).toStringAsFixed(1)}%');
    return Padding(
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        spacing: 12,
        children: [
          ExcludeSemantics(
            child: Row(
              spacing: 2,
              children: [if (share < 1) part(colours.sale, 1 - share), if (share > 0) part(colours.profit, share)],
            ),
          ),
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            spacing: 12,
            children: [
              Coloured(colours.sale, tr('Cost'), ltr(whole(cost)), about: profit < 0 ? null : size(1 - share)),
              Coloured(
                colours.profit,
                profit < 0 ? tr('Loss') : tr('Profit'),
                ltr(whole(profit.abs())),
                tone: toneOf(profit),
                about: profit < 0 ? null : size(share),
              ),
            ],
          ),
        ],
      ),
    );
  }
}

String _saleName(Pace pace) => switch (pace) {
  Pace.day => tr('Sale each day'),
  Pace.week => tr('Sale each week'),
  Pace.month => tr('Sale each month'),
};

String _profitName(Pace pace) => switch (pace) {
  Pace.day => tr('Profit on goods each day'),
  Pace.week => tr('Profit on goods each week'),
  Pace.month => tr('Profit on goods each month'),
};

/// A bar in words: "Wednesday 23 December 2026", "Week of 21 Dec 2026", or
/// "December 2026".
String paceName(String day, Pace pace) => switch (pace) {
  Pace.day => fullDay(day),
  Pace.week => tr('Week of %(day)s', {'day': datedDay(day)}),
  Pace.month => fullMonth(day),
};

/// One of the two charts: its bars, on lines of their own, and its share of
/// the height.
class _Panel {
  _Panel(this.name, this.values, this.colour, this.share) : scale = Scale(values);

  final String name;
  final List<int> values;
  final Color colour;
  final double share;
  final Scale scale;
}

class _Bars extends CustomPainter {
  _Bars({
    required this.move,
    required this.panels,
    required this.names,
    required this.shown,
    required this.line,
    required this.words,
    required this.title,
    required this.left,
    required this.rtl,
    required this.scaler,
  }) : super(repaint: move);

  final Animation<double> move;
  final List<_Panel> panels;
  final List<String> names;
  final int? shown;
  final Color line;
  final TextStyle words;
  final TextStyle title;

  /// The room for the figures beside the lines: on the right where the page is
  /// written from right to left, and the first day with them.
  final double left;
  final bool rtl;
  final TextScaler scaler;

  TextPainter _text(String text, TextStyle style) => TextPainter(
    text: TextSpan(text: text, style: style),
    textDirection: rtl ? TextDirection.rtl : TextDirection.ltr,
    textScaler: scaler,
  )..layout();

  @override
  void paint(Canvas canvas, Size size) {
    const head = 22.0, foot = 20.0, apartFrom = 14.0; // the second panel from the first
    final step = (size.width - left) / names.length;
    final wide = math.min(22.0, math.max(2.0, math.min(step - 2, step * .72)));
    final room = size.height - 2 * head - foot - apartFrom;
    // Where something of that width begins, counted from the page's own side.
    double from(double x, double width) => rtl ? size.width - x - width : x;
    final hair = Paint()
      ..color = line
      ..strokeWidth = 1;
    var y = 0.0;
    for (final panel in panels) {
      final height = room * panel.share, scale = panel.scale;
      double at(num value) => y + head + height * (1 - scale.at(value));
      final name = _text(panel.name, title);
      name.paint(canvas, Offset(from(left, name.width), y + 2));
      for (final tick in scale.ticks) {
        canvas.drawLine(Offset(from(left, 0), at(tick)), Offset(from(size.width, 0), at(tick)), hair);
        final label = _text(apart(short(tick)), words);
        label.paint(canvas, Offset(from(left - 6 - label.width, label.width), at(tick) - label.height / 2));
      }
      for (final (bar, value) in panel.values.indexed) {
        // One after the other, from the first.
        final risen = Curves.easeOutCubic.transform(((move.value - bar / names.length * .4) / .6).clamp(0, 1));
        final tip = at(value * risen), ground = at(0);
        if ((tip - ground).abs() < .1) continue;
        final x = from(left + bar * step + (step - wide) / 2, wide), round = Radius.circular(math.min(4, wide / 2));
        final up = tip < ground;
        canvas.drawRRect(
          RRect.fromLTRBAndCorners(
            x,
            up ? tip : ground,
            x + wide,
            up ? ground : tip,
            topLeft: up ? round : Radius.zero,
            topRight: up ? round : Radius.zero,
            bottomLeft: up ? Radius.zero : round,
            bottomRight: up ? Radius.zero : round,
          ),
          Paint()..color = shown == null || shown == bar ? panel.colour : panel.colour.withValues(alpha: .32),
        );
      }
      y += head + height + (panel == panels.last ? 0 : apartFrom);
    }
    // As many names as fit, counted from the last bar, which is the newest.
    final labels = [for (final name in names) _text(name, words)];
    final widest = labels.map((label) => label.width).reduce(math.max) + 8;
    final every = math.max(1, (widest / step).ceil());
    for (final (n, label) in labels.indexed) {
      if ((names.length - 1 - n) % every != 0) continue;
      final x = math.min(left + (n + .5) * step - label.width / 2, size.width - label.width);
      label.paint(canvas, Offset(from(x, label.width), y + 5));
    }
  }

  @override
  bool shouldRepaint(_Bars old) => true;
}
