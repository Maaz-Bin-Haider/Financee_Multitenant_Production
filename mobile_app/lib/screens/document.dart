import 'package:material_ui/material_ui.dart';

import '../amounts.dart';
import '../api.dart';
import '../desk.dart';
import '../language.dart';
import '../unsaved.dart';
import 'entering.dart' show numbered;
import 'entry_parts.dart';
import 'parts.dart';

/// What a document's own part of its page is given: the document, whether
/// something is on its way, the way to delete it, after a question and with
/// other data than usual, and the way to open it again after its page has
/// changed something about it: the document is another one then, and only the
/// new one may be deleted.
typedef Shown = ({
  Opened opened,
  bool busy,
  void Function(String question, {String? also, Json? data}) delete,
  void Function(String said) again,
});

/// A saved document: what it says, and what this user may do to it. A delete is
/// sent once, like a save; while nobody knows what became of it the page only
/// asks.
class DocumentPage extends StatefulWidget {
  const DocumentPage({
    super.key,
    required this.desk,
    required this.doc,
    required this.number,
    required this.shown,
    this.opened,
    this.said,
    this.title,
  });

  final Desk desk;
  final Doc doc;
  final int number;

  /// For a page that is about more than the one document: it has none before
  /// or after it.
  final String? title;

  /// What it says.
  final List<Widget> Function(BuildContext context, Shown shown) shown;

  /// The document, when it has only just been saved, and what to say about it.
  final Opened? opened;
  final String? said;

  @override
  State<DocumentPage> createState() => _DocumentPageState();
}

class _DocumentPageState extends State<DocumentPage> {
  late int _number = widget.number;
  late Opened? _opened = widget.opened;
  late Said? _said = widget.said == null ? null : (text: widget.said!, tone: Tone.good);
  bool _failed = false;
  bool _opening = false;
  int _asked = 0;

  late final _errand = Errand(_desk, widget.doc.key, told: _told)..addListener(_drawn);

  Desk get _desk => widget.desk;
  bool get _busy => _opening || _errand.busy;

  @override
  void initState() {
    super.initState();
    _desk.addListener(_posted);
    if (_opened == null) _open('current');
  }

  @override
  void dispose() {
    _desk.removeListener(_posted);
    _errand.dispose();
    super.dispose();
  }

  /// Something was saved or deleted from a page over this one, perhaps this
  /// very document. Its old figures, and its old PDF, are not shown again.
  void _posted() {
    if (_errand.busy) return;
    _opened = null;
    _open('current');
  }

  /// This document, or the one before or after it.
  Future<void> _open(String which, {String? said}) async {
    final asking = ++_asked;
    setState(() {
      _opening = true;
      _failed = false;
    });
    Answer? answer;
    try {
      answer = await _desk.session.ask(widget.doc.open, query: widget.doc.asked(which, _number));
    } on NoAnswer {
      // Told below.
    }
    if (!mounted || asking != _asked) return; // something was saved since: it is asked again
    setState(() {
      _opening = false;
      if (answer case Answer(:final body, :final version?, :final ticket) when body[widget.doc.number] != null) {
        _opened = (document: body, version: version, ticket: ticket);
        _number = widget.doc.numberOf(body);
        _said = said == null ? null : (text: said, tone: Tone.good);
      } else if (answer != null && answer.message.isNotEmpty) {
        if (which == 'current') _opened = null;
        _said = (text: answer.message, tone: Tone.plain); // there is none before it, or it was deleted
      } else {
        _failed = true;
      }
    });
  }

  Future<void> _delete(String question, {String? also, Json? data}) async {
    final version = _opened!.version;
    final text = [?also, tr('This action cannot be undone.')].join('\n');
    if (!await sure(context, question, text, tr('Yes, delete')) || !mounted) return;
    await _errand.run(widget.doc.remove, data ?? widget.doc.removal(_number), version: version, form: widget.doc.form);
  }

  void _drawn() {
    if (mounted) setState(() {});
  }

  void _told(Outcome outcome) {
    setState(() {
      if (outcome case NotSaved(:final message, :final gone)) {
        _said = (text: message, tone: Tone.bad);
        if (gone) _opened = null;
      } else if (outcome case Question(:final message)) {
        _said = (text: message, tone: Tone.bad);
      }
    });
    if (outcome is Saved) {
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(tr('Deleted Successfully'))));
      _close();
    }
  }

  /// This page goes, and never one that is over it.
  void _close() {
    final route = ModalRoute.of(context);
    if (route == null || !route.isActive) return;
    route.isCurrent ? Navigator.of(context).pop() : Navigator.of(context).removeRoute(route);
  }

  Widget _beside(String which, String word, IconData icon) =>
      IconButton(onPressed: _busy || _errand.unsure ? null : () => _open(which), tooltip: word, icon: Icon(icon));

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
      title: FittedBox(fit: BoxFit.scaleDown, child: Text(widget.title ?? numbered(widget.doc, _number))),
      actions: [
        if (!widget.doc.whole && widget.title == null) ...[
          _beside('previous', tr('Previous'), Icons.chevron_left),
          _beside('next', tr('Next'), Icons.chevron_right),
        ],
      ],
    ),
    body: PageBody(
      children: _errand.unsure
          ? [
              Notice(
                tr('No answer from the server. It may be deleted already, or may still be there.'),
                tone: Tone.warn,
              ),
              BusyButton(label: tr('Ask now'), icon: Icons.refresh, busy: _busy, onPressed: _errand.ask),
            ]
          : [
              if (_said case final said?) Notice(said.text, tone: said.tone),
              if (_failed) Retry(() => _open('current')) else if (_opened == null && _busy) const Waiting(),
              if (_opened case final opened?)
                // Nothing is opened from a document that is on its way out.
                AbsorbPointer(
                  absorbing: _errand.busy,
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    spacing: 16,
                    children: widget.shown(context, (
                      opened: opened,
                      busy: _busy,
                      delete: _delete,
                      again: (said) => _open('current', said: said),
                    )),
                  ),
                ),
            ],
    ),
  );
}

/// The top of a document: who, when, and how much.
class Heading extends StatelessWidget {
  const Heading({
    super.key,
    required this.name,
    required this.about,
    required this.amount,
    required this.currency,
    this.tone,
  });

  final String name;
  final String about;
  final int amount;
  final String currency;

  /// Money in, or money out.
  final Tone? tone;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          spacing: 4,
          children: [
            Text(name, style: theme.textTheme.titleLarge),
            Text(about),
            FittedBox(
              fit: BoxFit.scaleDown,
              alignment: AlignmentDirectional.centerStart,
              child: Text(
                ltr('${signOf(currency)} ${exact(amount)}'),
                style: theme.textTheme.headlineMedium?.copyWith(
                  fontWeight: FontWeight.w600,
                  fontFeatures: const [FontFeature.tabularFigures()],
                  color: theme.colorScheme.ink(tone),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// A part of a page that the server is asked for on its own. Null from [ask]
/// is no answer; it may be asked again.
class Fetched<T extends Object> extends StatefulWidget {
  const Fetched({super.key, required this.ask, required this.shown, this.failed, this.meanwhile});

  final Future<T?> Function() ask;
  final Widget Function(T found) shown;

  /// What to say when it did not come.
  final String? failed;

  /// What can be shown without it.
  final Widget? meanwhile;

  @override
  State<Fetched<T>> createState() => _FetchedState<T>();
}

class _FetchedState<T extends Object> extends State<Fetched<T>> {
  T? _found;
  bool _failed = false;

  @override
  void initState() {
    super.initState();
    _ask();
  }

  Future<void> _ask() async {
    T? found;
    try {
      found = await widget.ask();
    } on NoAnswer {
      // Told below.
    }
    if (!mounted) return;
    setState(() {
      _found = found;
      _failed = found == null;
    });
  }

  @override
  Widget build(BuildContext context) {
    if (_found case final found?) return widget.shown(found);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      spacing: 16,
      children: [
        if (_failed)
          Retry(() {
            setState(() => _failed = false);
            _ask();
          }, text: widget.failed)
        else
          const Waiting(),
        ?widget.meanwhile,
      ],
    );
  }
}

/// An item at a price in a saved document, with its serials under it.
class Piece extends StatelessWidget {
  const Piece({
    super.key,
    required this.item,
    required this.pieces,
    required this.price,
    this.serials = const [],
    this.about,
  });

  final String item;
  final int pieces;
  final int price;
  final List<String> serials;

  /// More to say of it.
  final String? about;

  @override
  Widget build(BuildContext context) => Column(
    crossAxisAlignment: CrossAxisAlignment.stretch,
    children: [
      Line(
        item,
        about: [ltr('${grouped(pieces)} × ${exact(price)}'), ?about].join(' · '),
        figure: ltr(exact(price * pieces)),
      ),
      if (serials.isNotEmpty)
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 0, 16, 12),
          child: Align(
            alignment: AlignmentDirectional.centerStart,
            child: SelectableText(serials.join(', '), style: Theme.of(context).textTheme.bodySmall),
          ),
        ),
    ],
  );
}

/// Texts under their names, without those that say nothing.
class Details extends StatelessWidget {
  const Details(this.title, this.texts, {super.key, this.icon = Icons.info_outline});

  final String title;
  final List<(String, String)> texts;
  final IconData icon;

  @override
  Widget build(BuildContext context) {
    final said = [
      for (final (name, text) in texts)
        if (text.trim().isNotEmpty) ListTile(title: Text(name), subtitle: SelectableText(written(text.trim()))),
    ];
    return said.isEmpty ? const SizedBox.shrink() : Section(title: title, icon: icon, children: said);
  }
}

/// Something to do from a document's page.
class PageButton extends StatelessWidget {
  const PageButton(this.icon, this.label, this.press, {super.key, this.busy = false, this.grave = false});

  final IconData icon;
  final String label;
  final VoidCallback press;
  final bool busy;
  final bool grave;

  @override
  Widget build(BuildContext context) => OutlinedButton.icon(
    style: grave ? OutlinedButton.styleFrom(foregroundColor: Theme.of(context).colorScheme.ink(Tone.bad)) : null,
    onPressed: busy ? null : press,
    icon: Icon(icon),
    label: Text(label),
  );
}
