import 'package:flutter/semantics.dart';
import 'package:material_ui/material_ui.dart';

import '../language.dart';
import '../matcher.dart' show pieces;
import '../said.dart';

export '../said.dart';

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

/// The buttons that write to the books, and those that take out of them.
final savesStyle = FilledButton.styleFrom(backgroundColor: const Color(0xFF15803D), foregroundColor: Colors.white);
final deletesStyle = FilledButton.styleFrom(backgroundColor: const Color(0xFFB91C1C), foregroundColor: Colors.white);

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
  const Pairs(this.children, {super.key});

  final List<Widget> children;

  static const _gap = 12.0;

  @override
  Widget build(BuildContext context) {
    final alone = MediaQuery.textScalerOf(context).scale(16) > 21;
    return Column(
      spacing: _gap,
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        for (var n = 0; n < children.length; n += alone ? 1 : 2)
          if (alone || n + 1 == children.length)
            children[n]
          else
            IntrinsicHeight(
              child: Row(
                spacing: _gap,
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
        child: Column(children: children),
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
        if (icon != null) Pic(icon!, size: 20, color: theme.colorScheme.primary),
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

/// Where a figure will be: grey, so that it cannot be read as one.
class Blank extends StatelessWidget {
  const Blank({super.key, required this.width, required this.height});

  final double width;
  final double height;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 4),
    child: DecoratedBox(
      decoration: BoxDecoration(
        color: Theme.of(context).colorScheme.surfaceContainerHighest,
        borderRadius: BorderRadius.circular(6),
      ),
      child: SizedBox(width: width, height: height),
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
        decoration: BoxDecoration(color: colours.ground(tone), borderRadius: BorderRadius.circular(12)),
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            spacing: 10,
            children: [
              Icon(icon, color: front, size: 20),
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
class Line extends StatelessWidget {
  const Line(
    this.title, {
    super.key,
    this.icon,
    this.iconTone,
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
          padding: EdgeInsetsDirectional.fromSTEB(inside ? 32 : 16, 10, 16, 10),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            spacing: 6,
            children: [
              Row(
                spacing: 12,
                children: [
                  if (icon != null) Pic(icon!, size: 20, color: theme.colorScheme.ink(iconTone) ?? quiet?.color),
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
  const Sums(this.facts, {super.key, this.title, this.tones = const {}});

  final List<(String, String)> facts;
  final String? title;

  /// Of those that have one, by their names.
  final Map<String, Tone?> tones;

  @override
  Widget build(BuildContext context) {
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

    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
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
        ),
      ),
    );
  }
}

class Waiting extends StatelessWidget {
  const Waiting({super.key});

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.all(24),
    child: Center(child: CircularProgressIndicator(semanticsLabel: tr('Loading…'))),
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
                  borderRadius: BorderRadius.circular(12),
                  border: Theme.of(context).brightness == Brightness.dark
                      ? null
                      : Border.all(color: Theme.of(context).colorScheme.outlineVariant),
                ),
                sliver: SliverList.builder(
                  itemCount: count,
                  // A heading at the top has a ground of its own.
                  itemBuilder: (_, n) => n > 0
                      ? line(n)
                      : ClipRRect(
                          borderRadius: const BorderRadius.vertical(top: Radius.circular(12)),
                          child: line(n),
                        ),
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

/// A few answers to one question, all in view: which days, which kind.
class Choices<T> extends StatelessWidget {
  const Choices(this.all, {super.key, required this.now, required this.label, required this.choose, this.inset = 12});

  final List<T> all;
  final T now;
  final String Function(T) label;
  final ValueChanged<T> choose;

  /// From the edges of the card it is in.
  final double inset;

  @override
  Widget build(BuildContext context) => Padding(
    padding: EdgeInsets.symmetric(horizontal: inset, vertical: inset == 0 ? 0 : 8),
    child: Align(
      alignment: AlignmentDirectional.centerStart,
      child: Wrap(
        spacing: 8,
        runSpacing: 4,
        children: [
          for (final one in all)
            ChoiceChip(
              label: Text(label(one)),
              selected: one == now,
              showCheckmark: false,
              onSelected: (_) => choose(one),
            ),
        ],
      ),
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
        labelText: widget.hint,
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
      padding: const EdgeInsets.all(20),
      child: Column(
        spacing: 6,
        children: [
          Pic(icon, color: quiet),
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
