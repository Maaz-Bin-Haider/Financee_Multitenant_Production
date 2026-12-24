import 'package:flutter/semantics.dart';
import 'package:material_ui/material_ui.dart';

import '../language.dart';
import '../matcher.dart' show pieces;
import '../said.dart';
import 'look.dart';
import 'motion.dart' show BlankLines, moving;

export '../said.dart';
export 'look.dart';

/// A page's content: clear of the phone's edges, and no wider than reads well
/// on a tablet.
class PageBody extends StatelessWidget {
  const PageBody({super.key, required this.children, this.centred = false, this.refresh});

  final List<Widget> children;
  final bool centred;

  /// What pulling the page down does.
  final Future<void> Function()? refresh;

  @override
  Widget build(BuildContext context) {
    final content = SingleChildScrollView(
      padding: const EdgeInsets.all(16),
      physics: refresh == null ? null : const AlwaysScrollableScrollPhysics(),
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 480),
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, spacing: 16, children: children),
      ),
    );
    final page = Align(alignment: centred ? Alignment.center : Alignment.topCenter, child: content);
    return SafeArea(
      child: refresh == null ? page : RefreshIndicator(onRefresh: refresh!, child: page),
    );
  }
}

/// Back to the top of a page, where it says what was just done.
void toTop(BuildContext context) {
  final scroll = PrimaryScrollController.maybeOf(context);
  if (scroll == null || !scroll.hasClients) return;
  scroll.animateTo(0, duration: const Duration(milliseconds: 250), curve: Curves.easeOut);
}

/// Two to a line, or one where the user's text is large.
class Pairs extends StatelessWidget {
  const Pairs(this.children, {super.key, this.gap = 12});

  final List<Widget> children;
  final double gap;

  @override
  Widget build(BuildContext context) {
    final alone = MediaQuery.textScalerOf(context).scale(16) > 21;
    return Column(
      spacing: gap,
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        for (var n = 0; n < children.length; n += alone ? 1 : 2)
          if (alone || n + 1 == children.length)
            children[n]
          else
            IntrinsicHeight(
              child: Row(
                spacing: gap,
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Expanded(child: children[n]),
                  Expanded(child: children[n + 1]),
                ],
              ),
            ),
      ],
    );
  }
}

/// The two answers to a question, one under the other: words of any language
/// and size stay on one line, and the one that goes on comes first.
class Answers extends StatelessWidget {
  const Answers({super.key, required this.yes, required this.no});

  final Widget yes;
  final Widget no;

  @override
  Widget build(BuildContext context) => SizedBox(
    width: double.infinity,
    child: Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.stretch,
      spacing: 8,
      children: [yes, no],
    ),
  );
}

/// A row of a list, as the framework's own [ListTile] is: a hair is drawn
/// between it and the next one.
abstract interface class Lined {}

bool _lined(Widget one) => one is Lined || one is ListTile;

const _hair = Divider(indent: 16, endIndent: 16);

/// The same, with a hair wherever one row follows another.
List<Widget> ruled(List<Widget> all) => [
  for (final (n, one) in all.indexed) ...[if (n > 0 && _lined(one) && _lined(all[n - 1])) _hair, one],
];

/// Leads to a page, or begins something: its picture and its name.
class Door extends StatelessWidget {
  const Door(this.icon, this.name, this.open, {super.key, this.tone});

  final IconData icon;
  final String name;
  final VoidCallback open;
  final Tone? tone;

  @override
  Widget build(BuildContext context) => Springy(
    child: Card(
      clipBehavior: Clip.antiAlias,
      child: MergeSemantics(
        child: Semantics(
          button: true,
          child: InkWell(
            onTap: open,
            child: ConstrainedBox(
              constraints: const BoxConstraints(minHeight: 64),
              child: Padding(
                padding: const EdgeInsets.all(10),
                child: Row(
                  spacing: 10,
                  children: [
                    Stamp(icon, tone: tone, size: 38),
                    Expanded(child: Text(name, style: Theme.of(context).textTheme.bodyMedium)),
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    ),
  );
}

/// A titled card of lines.
class Section extends StatelessWidget {
  const Section({super.key, required this.title, this.icon, this.about, this.end, required this.children});

  final String title;
  final IconData? icon;

  /// What the title does not say: the days it is of.
  final String? about;

  /// A button for all of it.
  final Widget? end;
  final List<Widget> children;

  @override
  Widget build(BuildContext context) => Column(
    crossAxisAlignment: CrossAxisAlignment.stretch,
    spacing: 8,
    children: [
      Titled(title, icon: icon, about: about, end: end),
      Card(
        clipBehavior: Clip.antiAlias,
        child: Column(children: ruled(children)),
      ),
    ],
  );
}

class Titled extends StatelessWidget {
  const Titled(this.title, {super.key, this.icon, this.about, this.end});

  final String title;
  final IconData? icon;
  final String? about;
  final Widget? end;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Row(
      spacing: 8,
      children: [
        if (icon != null)
          Padding(
            padding: const EdgeInsetsDirectional.only(start: 2),
            child: Pic(icon!, size: 20, color: theme.colorScheme.primary),
          ),
        Expanded(
          // A heading of its own to a screen reader, not a part of what is under it.
          child: MergeSemantics(
            child: Wrap(
              crossAxisAlignment: WrapCrossAlignment.center,
              spacing: 8,
              children: [
                Semantics(header: true, child: Text(title, style: theme.textTheme.titleMedium)),
                if (about case final about? when about.isNotEmpty)
                  Text(about, style: theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.onSurfaceVariant)),
              ],
            ),
          ),
        ),
        ?end,
      ],
    );
  }
}

/// Where a figure will be: grey, so that it cannot be read as one. It breathes
/// while it waits, and rests after a while: a slow answer is told in words.
class Blank extends StatefulWidget {
  const Blank({super.key, required this.width, required this.height});

  final double width;
  final double height;

  @override
  State<Blank> createState() => _BlankState();
}

class _BlankState extends State<Blank> with SingleTickerProviderStateMixin {
  late final _breath = AnimationController(vsync: this, value: 1);

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final pace = moving(context, 700);
    if (pace == Duration.zero || _breath.isAnimating) return;
    _breath.repeat(min: .45, max: 1, reverse: true, period: pace, count: 24);
  }

  @override
  void dispose() {
    _breath.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 4),
    child: FadeTransition(
      opacity: _breath,
      child: DecoratedBox(
        decoration: BoxDecoration(
          color: Theme.of(context).colorScheme.surfaceContainerHighest,
          borderRadius: BorderRadius.circular(6),
        ),
        child: SizedBox(width: widget.width, height: widget.height),
      ),
    ),
  );
}

/// A sentence the user must see, read out by a screen reader when it appears.
class Notice extends StatelessWidget {
  const Notice(this.text, {super.key, this.tone = Tone.bad});

  final String text;
  final Tone tone;

  @override
  Widget build(BuildContext context) {
    final colours = Theme.of(context).colorScheme;
    final front = colours.ink(tone) ?? colours.onSurface;
    final icon = switch (tone) {
      Tone.bad => Icons.error_outline,
      Tone.warn => Icons.warning_amber,
      Tone.good => Icons.check_circle_outline,
      Tone.plain => Icons.info_outline,
    };
    return Semantics(
      liveRegion: true,
      child: DecoratedBox(
        decoration: BoxDecoration(
          color: colours.ground(tone),
          borderRadius: boxCorner,
          border: Border.all(color: front.withValues(alpha: .16)),
        ),
        child: Padding(
          padding: const EdgeInsets.all(14),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            spacing: 10,
            children: [
              // What went well comes with a small leap.
              TweenAnimationBuilder<double>(
                key: ValueKey(text),
                tween: Tween(begin: tone == Tone.good ? .2 : 1, end: 1),
                duration: moving(context, 420),
                curve: Curves.easeOutBack,
                builder: (_, now, icon) => Transform.scale(scale: now, child: icon),
                child: Icon(icon, color: front, size: 20),
              ),
              Expanded(
                child: Text(text, style: TextStyle(color: front)),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// A button that shows its work and cannot be pressed twice.
class BusyButton extends StatelessWidget {
  const BusyButton({
    super.key,
    required this.label,
    required this.icon,
    required this.busy,
    required this.onPressed,
    this.saves = false,
  });

  final String label;
  final IconData icon;
  final bool busy;
  final VoidCallback? onPressed;
  final bool saves;

  @override
  Widget build(BuildContext context) => busy
      ? FilledButton(
          style: saves ? savesStyle : null,
          onPressed: null,
          child: const SizedBox.square(dimension: 22, child: CircularProgressIndicator(strokeWidth: 2.5)),
        )
      : FilledButton.icon(
          style: saves ? savesStyle : null,
          onPressed: onPressed,
          icon: Pic(icon),
          // Smaller rather than broken in two.
          label: FittedBox(fit: BoxFit.scaleDown, child: Text(label)),
        );
}

/// One of a menu's choices, with its picture.
class Offer extends StatelessWidget {
  const Offer(this.icon, this.text, {super.key});

  final IconData icon;
  final String text;

  @override
  Widget build(BuildContext context) => Row(
    spacing: 12,
    children: [
      Pic(icon, size: 20),
      Expanded(child: Text(text)),
    ],
  );
}

/// A name with its figure, and a quieter line under each.
class Line extends StatelessWidget implements Lined {
  const Line(
    this.title, {
    super.key,
    this.icon,
    this.iconTone,
    this.dot = false,
    this.about,
    this.meter,
    this.figure,
    this.below,
    this.tone,
    this.belowTone,
    this.strong = false,
    this.inside = false,
    this.open,
    this.tap,
  });

  final String title;
  final IconData? icon;
  final Tone? iconTone;

  /// The icon is a mark in its own colour, as in a chart's key.
  final bool dot;
  final String? about;

  /// Its size beside the others, under it.
  final Widget? meter;
  final String? figure;
  final String? below;

  /// Of the figure, and of what is below it.
  final Tone? tone;
  final Tone? belowTone;

  /// A total.
  final bool strong;

  /// Under another line, and part of it.
  final bool inside;

  /// Whether the lines under this one are shown; null for a line with none.
  final bool? open;

  /// What a tap on it opens.
  final VoidCallback? tap;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final main = theme.textTheme.bodyLarge?.copyWith(fontWeight: strong ? FontWeight.w600 : null);
    final quiet = theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.onSurfaceVariant);
    const figures = [FontFeature.tabularFigures()];
    Widget tapped(Widget line) => tap == null
        ? line
        : Semantics(
            button: true,
            expanded: open,
            child: InkWell(onTap: tap, child: line),
          );
    return MergeSemantics(
      child: tapped(
        Padding(
          padding: EdgeInsetsDirectional.fromSTEB(inside ? 32 : 16, 12, 16, 12),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            spacing: 6,
            children: [
              Row(
                spacing: 12,
                children: [
                  if (icon case final icon?)
                    dot
                        ? Pic(icon, size: 20, color: theme.colorScheme.ink(iconTone) ?? quiet?.color)
                        : Stamp(icon, tone: iconTone, size: 36),
                  Expanded(
                    flex: 3,
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(title, style: main),
                        if (about != null && about != '') Text(about!, style: quiet),
                      ],
                    ),
                  ),
                  if (figure != null)
                    Expanded(
                      flex: 2,
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.end,
                        children: [
                          // Each on its own: a long line below does not make the figure small.
                          FittedBox(
                            fit: BoxFit.scaleDown,
                            child: Text(
                              figure!,
                              style: main?.copyWith(fontFeatures: figures, color: theme.colorScheme.ink(tone)),
                            ),
                          ),
                          if (below != null)
                            FittedBox(
                              fit: BoxFit.scaleDown,
                              child: Text(
                                below!,
                                style: quiet?.copyWith(fontFeatures: figures, color: theme.colorScheme.ink(belowTone)),
                              ),
                            ),
                        ],
                      ),
                    ),
                  if (tap != null)
                    Icon(
                      switch (open) {
                        null => Icons.chevron_right,
                        true => Icons.expand_less,
                        false => Icons.expand_more,
                      },
                      size: open == null ? 18 : 22,
                      color: quiet?.color,
                    ),
                ],
              ),
              ?meter,
            ],
          ),
        ),
      ),
    );
  }
}

/// A few figures under one title, the last of them the sum of the others.
class Facts extends StatelessWidget {
  const Facts(this.title, this.facts, {super.key, this.icon, this.tones = const {}});

  final String title;
  final IconData? icon;
  final List<(String, String)> facts;

  /// Of those that have one, by their names.
  final Map<String, Tone?> tones;

  @override
  Widget build(BuildContext context) => Section(
    title: title,
    icon: icon,
    children: [for (final (name, value) in facts) Line(name, figure: value, tone: tones[name])],
  );
}

/// What a list comes to, two figures in a row, so that the list itself is not
/// far below.
class Sums extends StatelessWidget {
  const Sums(this.facts, {super.key, this.title, this.tones = const {}, this.leads = true});

  final List<(String, String)> facts;
  final String? title;

  /// Of those that have one, by their names.
  final Map<String, Tone?> tones;

  /// What the page is about, on the night blue: but for one that stands under a
  /// document's head, or among other cards.
  final bool leads;

  @override
  Widget build(BuildContext context) {
    const inside = EdgeInsets.all(16);
    return leads
        ? Night(
            padding: inside,
            child: Builder(builder: _figures),
          )
        : Card(
            child: Padding(padding: inside, child: _figures(context)),
          );
  }

  Widget _figures(BuildContext context) {
    final theme = Theme.of(context), colors = theme.colorScheme;
    Widget cell((String, String) fact) {
      final (name, value) = fact;
      return MergeSemantics(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(name, style: theme.textTheme.bodySmall?.copyWith(color: colors.onSurfaceVariant)),
            FittedBox(
              fit: BoxFit.scaleDown,
              alignment: AlignmentDirectional.centerStart,
              child: Text(
                value,
                style: theme.textTheme.titleMedium?.copyWith(
                  color: colors.ink(tones[name]),
                  fontFeatures: const [FontFeature.tabularFigures()],
                ),
              ),
            ),
          ],
        ),
      );
    }

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      spacing: 12,
      children: [
        if (title case final title?) Semantics(header: true, child: Text(title, style: theme.textTheme.titleSmall)),
        for (var n = 0; n < facts.length; n += 2)
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            spacing: 16,
            children: [
              Expanded(child: cell(facts[n])),
              Expanded(child: n + 1 < facts.length ? cell(facts[n + 1]) : const SizedBox()),
            ],
          ),
      ],
    );
  }
}

/// The shape of what is on its way.
class Waiting extends StatelessWidget {
  const Waiting({super.key});

  @override
  Widget build(BuildContext context) => const Card(
    child: Padding(padding: EdgeInsets.symmetric(vertical: 8), child: BlankLines(5)),
  );
}

class Retry extends StatelessWidget {
  const Retry(this.again, {super.key, this.text});

  final VoidCallback again;
  final String? text;

  @override
  Widget build(BuildContext context) => Column(
    crossAxisAlignment: CrossAxisAlignment.stretch,
    spacing: 12,
    children: [
      Notice(text ?? tr('Could not load. Check your internet connection and try again.')),
      OutlinedButton.icon(onPressed: again, icon: const Icon(Icons.refresh), label: Text(tr('Try again'))),
    ],
  );
}

/// A page with more lines than are worth drawing at once.
class LongPage extends StatelessWidget {
  const LongPage({super.key, required this.head, required this.count, required this.line, this.refresh});

  final List<Widget> head;
  final int count;
  final Widget Function(int) line;

  /// What pulling the page down does.
  final Future<void> Function()? refresh;

  @override
  Widget build(BuildContext context) {
    final side = ((MediaQuery.sizeOf(context).width - 480) / 2).clamp(16.0, double.infinity);
    Widget pulled(Widget page) => refresh == null ? page : RefreshIndicator(onRefresh: refresh!, child: page);
    return SafeArea(
      child: pulled(
        CustomScrollView(
          physics: refresh == null ? null : const AlwaysScrollableScrollPhysics(),
          slivers: [
            SliverPadding(
              padding: EdgeInsets.fromLTRB(side, 16, side, 16),
              sliver: SliverToBoxAdapter(
                child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, spacing: 16, children: head),
              ),
            ),
            SliverPadding(
              padding: EdgeInsets.fromLTRB(side, 0, side, 16),
              sliver: DecoratedSliver(
                decoration: BoxDecoration(
                  color: Theme.of(context).colorScheme.surface,
                  borderRadius: cardCorner,
                  border: Border.all(color: Theme.of(context).colorScheme.outlineVariant),
                ),
                sliver: SliverList.builder(
                  itemCount: count,
                  // A heading at the top has a ground of its own.
                  itemBuilder: (_, n) {
                    final one = line(n);
                    return Material(
                      // For a line that is pressed to be seen on the list, not behind it.
                      type: MaterialType.transparency,
                      clipBehavior: n == 0 || n == count - 1 ? Clip.antiAlias : Clip.none,
                      borderRadius: BorderRadius.vertical(
                        top: n == 0 ? cardCorner.topLeft : Radius.zero,
                        bottom: n == count - 1 ? cardCorner.bottomLeft : Radius.zero,
                      ),
                      child: n > 0 && _lined(one)
                          ? Column(mainAxisSize: MainAxisSize.min, children: [_hair, one])
                          : one,
                    );
                  },
                ),
              ),
            ),
            // Under a button that lies over the page.
            const SliverToBoxAdapter(child: SizedBox(height: 72)),
          ],
        ),
      ),
    );
  }
}

/// A few answers to one question, in one line: which days, which kind. A line
/// that is longer than the page is moved with a finger, and the chosen one is
/// always in view.
class Choices<T> extends StatefulWidget {
  const Choices(this.all, {super.key, required this.now, required this.label, required this.choose, this.inset = 12});

  final List<T> all;
  final T now;
  final String Function(T) label;
  final ValueChanged<T> choose;

  /// From the edges of the card it is in.
  final double inset;

  @override
  State<Choices<T>> createState() => _ChoicesState<T>();
}

class _ChoicesState<T> extends State<Choices<T>> {
  final _chosen = GlobalKey();

  @override
  void initState() {
    super.initState();
    _show(at: Duration.zero);
  }

  @override
  void didUpdateWidget(Choices<T> old) {
    super.didUpdateWidget(old);
    if (old.now != widget.now) _show(at: moving(context, 200));
  }

  /// This line alone is moved, never the page around it.
  void _show({required Duration at}) => WidgetsBinding.instance.addPostFrameCallback((_) {
    if (_chosen.currentContext case final one? when mounted) {
      Scrollable.of(one).position.ensureVisible(one.findRenderObject()!, alignment: .5, duration: at);
    }
  });

  @override
  Widget build(BuildContext context) => SingleChildScrollView(
    scrollDirection: Axis.horizontal,
    clipBehavior: widget.inset == 0 ? Clip.none : Clip.hardEdge,
    padding: EdgeInsets.symmetric(horizontal: widget.inset, vertical: widget.inset == 0 ? 0 : 10),
    child: Row(
      spacing: 8,
      children: [
        for (final one in widget.all)
          ChoiceChip(
            key: one == widget.now ? _chosen : null,
            label: Text(widget.label(one)),
            selected: one == widget.now,
            onSelected: (_) => widget.choose(one),
          ),
      ],
    ),
  );
}

/// A box that finds names in the list under it, letter by letter.
class FindBox extends StatefulWidget {
  const FindBox(this.hint, this.typed, {super.key, this.focus, this.text = ''});

  final String hint;
  final ValueChanged<String> typed;
  final FocusNode? focus;

  /// What it opens with: a search that goes on, over other days.
  final String text;

  @override
  State<FindBox> createState() => _FindBoxState();
}

class _FindBoxState extends State<FindBox> {
  late final _text = TextEditingController(text: widget.text);

  @override
  void dispose() {
    _text.dispose();
    super.dispose();
  }

  void _typed(String text) {
    widget.typed(text);
    setState(() {}); // the cross that clears it comes and goes
  }

  void _clear() {
    _text.clear();
    _typed('');
    final box = widget.focus;
    if (box == null) return;
    if (SemanticsBinding.instance.semanticsEnabled) {
      // With a screen reader the button takes the browser's focus, and the
      // browser's own box would keep the old words. Without one, letting go
      // would close the keyboard, and an iPhone would not open it again.
      box.unfocus();
      WidgetsBinding.instance.addPostFrameCallback((_) => box.requestFocus());
    } else {
      box.requestFocus();
    }
  }

  @override
  Widget build(BuildContext context) => Semantics(
    container: true,
    child: TextField(
      controller: _text,
      focusNode: widget.focus,
      onChanged: _typed,
      onSubmitted: (_) => FocusScope.of(context).unfocus(),
      autocorrect: false,
      enableSuggestions: false,
      textInputAction: TextInputAction.search,
      decoration: InputDecoration(
        hintText: widget.hint, // it steps aside for what is typed
        prefixIcon: const Icon(Icons.search),
        suffixIcon: _text.text.isEmpty
            ? null
            : IconButton(onPressed: _clear, tooltip: tr('Clear'), icon: const Icon(Icons.close)),
      ),
    ),
  );
}

/// What a list says when it has nothing in it.
class Nothing extends StatelessWidget {
  const Nothing(this.text, {super.key, this.about = '', this.icon = Icons.check_circle_outline});

  final String text;
  final String about;
  final IconData icon;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context), quiet = theme.colorScheme.onSurfaceVariant;
    return Padding(
      padding: const EdgeInsets.all(24),
      child: Column(
        spacing: 6,
        children: [
          Padding(padding: const EdgeInsets.only(bottom: 6), child: Stamp(icon, size: 52)),
          Text(text, textAlign: TextAlign.center, style: theme.textTheme.bodyLarge),
          if (about.isNotEmpty)
            Text(
              about,
              textAlign: TextAlign.center,
              style: theme.textTheme.bodySmall?.copyWith(color: quiet),
            ),
        ],
      ),
    );
  }
}

/// A line that leads on: to all of a list, or to its page.
class MoreLine extends StatelessWidget {
  const MoreLine(this.text, this.open, {super.key, this.down = false});

  final String text;
  final VoidCallback open;

  /// More of the same list, under it, and not another page.
  final bool down;

  @override
  Widget build(BuildContext context) {
    final blue = Theme.of(context).colorScheme.primary;
    return ListTile(
      title: Text(text, style: TextStyle(color: blue)),
      trailing: Icon(down ? Icons.expand_more : Icons.chevron_right, color: blue),
      onTap: open,
    );
  }
}

/// What stands at the end of a row of a list, one under another. The row gives
/// its end 56 points and no more, so large letters are drawn smaller there
/// rather than cut.
class AtEnd extends StatelessWidget {
  const AtEnd(this.children, {super.key});

  final List<Widget> children;

  @override
  Widget build(BuildContext context) => FittedBox(
    fit: BoxFit.scaleDown,
    alignment: AlignmentDirectional.centerEnd,
    child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.end, children: children),
  );
}

/// A name with the letters it was found by marked.
class Marked extends StatelessWidget {
  const Marked(this.name, this.words, {super.key});

  final String name;
  final List<String> words;

  @override
  Widget build(BuildContext context) {
    final mark = TextStyle(fontWeight: FontWeight.w700, color: Theme.of(context).colorScheme.primary);
    return Text.rich(
      TextSpan(
        children: [
          for (final (:text, mark: found) in pieces(name, words)) TextSpan(text: text, style: found ? mark : null),
        ],
      ),
    );
  }
}
