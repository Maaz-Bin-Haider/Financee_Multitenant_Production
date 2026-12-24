import 'package:flutter/foundation.dart';
import 'package:material_ui/material_ui.dart';

import '../amounts.dart';
import '../board.dart';
import '../desk.dart';
import '../figures.dart';
import '../language.dart';
import 'motion.dart';
import 'parts.dart';
import 'places.dart';
import 'share.dart';

String clock(DateTime time) => '${'${time.hour}'.padLeft(2, '0')}:${'${time.minute}'.padLeft(2, '0')}';

/// A nought says nothing, and one below that is always bad.
Tone? toneOfAmount(int hundredths, Tone? tone) => switch (whole(hundredths)) {
  '0' => null,
  final text when text.startsWith('−') => tone == Tone.warn ? tone : Tone.bad,
  _ => tone,
};

/// Where a [Tile] stands: on a card of its own, or with the day's others on the
/// night blue, the first of them large.
enum TileLook { card, first, night }

/// One figure under its name, with what it is made of. Until it has come there
/// is a placeholder, never a nought; one that could not be loaded says so, and
/// a tap asks again.
class Tile extends StatelessWidget {
  const Tile(
    this.title, {
    super.key,
    required this.icon,
    this.value,
    this.about = '',
    this.old = false,
    this.tone,
    this.open,
    this.again,
    this.look = TileLook.card,
    this.means,
  });

  final String title;
  final IconData icon;
  final TileLook look;

  /// The colour of its picture: money in, or money out.
  final Tone? means;

  /// In hundredths, or null while there is none.
  final int? value;
  final String about;

  /// [about] says that the figure could not be asked for again.
  final bool old;
  final Tone? tone;
  final VoidCallback? open;

  /// It could not be loaded: what a tap does.
  final VoidCallback? again;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context), colours = theme.colorScheme, first = look == TileLook.first;
    final quiet = theme.textTheme.bodySmall?.copyWith(color: colours.onSurfaceVariant);
    final bad = quiet?.copyWith(color: colours.ink(Tone.bad));
    final lost = value == null && again != null, tapped = lost ? again : open;
    // One thing to a screen reader: its name, its figure, and that it opens.
    final tile = MergeSemantics(
      child: Semantics(
        button: tapped != null,
        child: InkWell(
          onTap: tapped,
          borderRadius: boxCorner,
          child: Padding(
            padding: EdgeInsets.symmetric(horizontal: look == TileLook.night ? 12 : 14, vertical: 14),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              spacing: 4,
              children: [
                Row(
                  spacing: look == TileLook.night ? 6 : 8,
                  children: [
                    if (look == TileLook.card)
                      Stamp(icon, tone: means, size: 30)
                    else
                      Pic(icon, size: 18, color: colours.primary),
                    Expanded(
                      child: look == TileLook.card
                          ? Text(title, style: theme.textTheme.bodyMedium)
                          // In one line, so that the figures beside each other are level.
                          : FittedBox(
                              fit: BoxFit.scaleDown,
                              alignment: AlignmentDirectional.centerStart,
                              child: Text(
                                title,
                                maxLines: 1, // or its row would keep room for a second
                                softWrap: false,
                                style: theme.textTheme.bodyMedium?.copyWith(color: colours.onSurfaceVariant),
                              ),
                            ),
                    ),
                    if (open != null && !lost) Icon(Icons.chevron_right, size: 16, color: colours.onSurfaceVariant),
                  ],
                ),
                if (value case final value?) ...[
                  Amount(value, tone: tone, large: first),
                  if (about.isNotEmpty)
                    Text(about, style: old ? quiet?.copyWith(color: colours.ink(Tone.warn)) : quiet),
                ] else if (lost) ...[
                  Text(tr('Could not load'), style: theme.textTheme.bodyLarge),
                  Text(tr('Tap to try again'), style: bad),
                ] else ...[
                  Semantics(
                    label: tr('Loading…'),
                    child: Blank(width: 88, height: first ? 34 : 24),
                  ),
                  const Blank(width: 56, height: 12),
                ],
              ],
            ),
          ),
        ),
      ),
    );
    return look == TileLook.card
        ? Springy(
            child: Card(clipBehavior: Clip.antiAlias, child: tile),
          )
        : tile;
  }
}

/// A large figure, to the nearest whole one, that counts up to what it is.
class Amount extends StatelessWidget {
  const Amount(this.value, {super.key, this.tone, this.large = false});

  final int value;
  final Tone? tone;
  final bool large;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return FittedBox(
      fit: BoxFit.scaleDown,
      alignment: AlignmentDirectional.centerStart,
      child: Rolling(
        value,
        (now) => ltr(whole(now)),
        style: (large ? theme.textTheme.displaySmall : theme.textTheme.headlineSmall)?.copyWith(
          color: theme.colorScheme.ink(toneOfAmount(value, tone)),
          fontFeatures: const [FontFeature.tabularFigures()],
        ),
      ),
    );
  }
}

/// What the lines under it come to.
class Total extends StatelessWidget {
  const Total(this.value, {super.key, this.about = '', this.tone});

  final int value;
  final String about;
  final Tone? tone;

  @override
  Widget build(BuildContext context) {
    return Night(
      child: Builder(
        builder: (context) {
          final theme = Theme.of(context);
          return MergeSemantics(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Amount(value, tone: tone, large: true),
                if (about.isNotEmpty)
                  Text(about, style: theme.textTheme.bodyMedium?.copyWith(color: theme.colorScheme.onSurfaceVariant)),
              ],
            ),
          );
        },
      ),
    );
  }
}

/// Up to three small figures side by side, each under its name.
class Trio extends StatelessWidget {
  const Trio(this.figures, {super.key});

  final List<({String name, String value, String about, Tone? tone})> figures;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context), colours = theme.colorScheme;
    final quiet = theme.textTheme.bodySmall?.copyWith(color: colours.onSurfaceVariant);
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 12, 16, 8),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        spacing: 12,
        children: [
          for (final one in figures)
            Expanded(
              child: MergeSemantics(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(one.name, style: quiet),
                    FittedBox(
                      fit: BoxFit.scaleDown,
                      child: Text(
                        ltr(one.value),
                        style: theme.textTheme.titleMedium?.copyWith(
                          color: colours.ink(one.value == '0' ? null : one.tone),
                          fontFeatures: const [FontFeature.tabularFigures()],
                        ),
                      ),
                    ),
                    if (one.about.isNotEmpty) Text(one.about, style: quiet),
                  ],
                ),
              ),
            ),
        ],
      ),
    );
  }
}

/// Keeps the figures under it asked for, as long as it is there.
class Reaching extends StatefulWidget {
  const Reaching(this.figures, this.asks, {super.key, required this.child});

  final Figures figures;
  final List<Ask> asks;
  final Widget child;

  @override
  State<Reaching> createState() => _ReachingState();
}

class _ReachingState extends State<Reaching> {
  List<Ask> _reached = const [];

  @override
  void initState() {
    super.initState();
    _reach();
  }

  /// After this frame: what is asked for tells the page, which is being built.
  void _reach() => WidgetsBinding.instance.addPostFrameCallback((_) {
    if (!mounted || listEquals(_reached, widget.asks)) return;
    final before = _reached;
    widget.figures
      ..reach(_reached = widget.asks)
      ..passed(before);
  });

  @override
  void didUpdateWidget(Reaching old) {
    super.didUpdateWidget(old);
    if (!listEquals(old.asks, widget.asks)) _reach();
  }

  @override
  void dispose() {
    widget.figures.passed(_reached);
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => widget.child;
}

/// Lines that are drawn once all they are made of has come. Until then there
/// are blanks; what did not come says so, and an older answer says its time.
class Drawn extends StatelessWidget {
  const Drawn(this.figures, this.asks, this.made, {super.key, this.lines = 4});

  final Figures figures;
  final List<Ask> asks;
  final List<Widget> Function() made;

  /// How many blank ones there are meanwhile.
  final int lines;

  @override
  Widget build(BuildContext context) {
    final held = [for (final ask in asks) figures[ask]];
    final lost = held.any((one) => one.failed && !one.asking);
    void again() => asks.where((ask) => figures[ask].failed).toList().forEach(figures.again);
    if (held.any((one) => one.data == null)) {
      return lost ? Padding(padding: const EdgeInsets.all(12), child: Retry(again)) : BlankLines(lines);
    }
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (lost) OldLine(held.map((one) => one.at!).reduce((a, b) => a.isBefore(b) ? a : b), again),
        ...ruled(made()),
      ],
    );
  }
}

/// These figures could not be asked for again, and are from an earlier time.
class OldLine extends StatelessWidget {
  const OldLine(this.at, this.again, {super.key});

  /// The time, and the day where it is another.
  static String when(DateTime at) {
    final day = isoDay(at);
    return day == isoDay(DateTime.now()) ? clock(at) : '${datedDay(day)}, ${clock(at)}';
  }

  final DateTime at;
  final VoidCallback again;

  static String text(DateTime at) => tr('From %(time)s, not updated', {'time': when(at)});

  @override
  Widget build(BuildContext context) {
    final amber = Theme.of(context).colorScheme.ink(Tone.warn);
    return ListTile(
      dense: true,
      leading: Icon(Icons.cloud_off_outlined, color: amber),
      title: Text(text(at), style: TextStyle(color: amber)),
      trailing: Icon(Icons.refresh, color: amber),
      onTap: again,
    );
  }
}

/// Sends a card as a PDF, in the design of the website's reports.
class ShareButton extends StatelessWidget {
  const ShareButton(this.board, this.ask, this.sheet, {super.key, required this.file, this.about = ''});

  final Board board;

  /// What the table is made of.
  final Ask ask;
  final Sheet Function() sheet;

  /// The beginning of the file's name.
  final String file;

  /// Which days, or which of them.
  final String about;

  @override
  Widget build(BuildContext context) => !board.sharing || board.figures[ask].data == null || sheet().body.isEmpty
      ? const SizedBox.shrink()
      : IconButton(
          onPressed: () => showShare(context, board, ask, sheet, file: file, about: about),
          tooltip: tr('Share %(file)s', {'file': 'PDF'}),
          icon: Icon(Icons.ios_share, size: 20, color: Theme.of(context).colorScheme.primary),
        );
}

Future<void> showShare(
  BuildContext context,
  Board board,
  Ask ask,
  Sheet Function() sheet, {
  required String file,
  String about = '',
}) async {
  final figures = board.figures, stage = figures.stage;
  // The website takes the ticket of an answer for ten minutes.
  if (DateTime.now().difference(figures[ask].at!) > const Duration(minutes: 5)) await figures.again(ask);
  if (!context.mounted) return;
  final table = sheet(), name = '${file}_${stage.today}.pdf';
  await showSheet(
    context,
    table.title,
    (_) => [
      Padding(
        padding: const EdgeInsets.symmetric(horizontal: 16),
        child: ShareBox(
          desk: board.desk,
          name: name,
          ticket: figures.ticketOf(ask),
          document: {
            'title': table.title,
            'module': 'dashboard',
            'filename': name,
            'context': [stage.company, if (about.isNotEmpty) about, fullDay(stage.today)].join('   ·   '),
            'head': table.head,
            'body': table.body,
          },
        ),
      ),
    ],
  );
}

/// What is chosen in the cards, and which of them have come into view. It is
/// kept while the app is open, so that one scrolled back to is there at once.
class Board extends ChangeNotifier {
  Board(this.desk, this.figures) {
    figures.addListener(notifyListeners);
  }

  final Desk desk;
  final Figures figures;
  late Sheets _sheets = Sheets(figures.stage.currency);

  Sheets get sheets => _sheets.currency == figures.stage.currency ? _sheets : _sheets = Sheets(figures.stage.currency);

  /// The sections that have come into view.
  final Set<String> seen = {};
  final Map<String, Object?> _chosen = {};

  /// The chart's days, with the answer they were worked out from (lib/screens/lists.dart).
  final Map<Span, ({Object? data, String today, Trend trend})> trends = {};

  /// What is chosen for [what], or its first choice.
  T of<T>(String what, T first) => _chosen.containsKey(what) ? _chosen[what] as T : first;

  void choose(String what, Object? value) {
    _chosen[what] = value;
    notifyListeners();
  }

  /// Whether the company has PDFs of its reports.
  bool get sharing => figures.stage.on('pdf_export.reports');

  @override
  void dispose() {
    figures.removeListener(notifyListeners);
    super.dispose();
  }
}
