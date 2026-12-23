import 'package:material_ui/material_ui.dart';

import '../api.dart';
import '../deals.dart' show Need;
import '../desk.dart';
import '../language.dart';
import '../unsaved.dart' show NoWord, NotSaved, Outcome, Question, Saved;
import 'entering.dart' show goTo;
import 'entry_parts.dart';
import 'parts.dart';

/// Where nothing on the page has to be mended.
const nowhere = Object();

/// What the pages that tie a voucher to something have in common
/// (lib/screens/allocation.dart, lib/screens/linked.dart): the website's page as
/// data, one press that saves, and what to do when no answer comes.
mixin Tying<W extends StatefulWidget> on State<W> {
  Desk get desk;

  /// The website's page, which shows and saves, and what the server knows a
  /// save of it by (mobile/saving.py).
  String get address;
  String get kind;

  /// Whether it saves with a form.
  bool get form => false;
  String get title;

  /// Takes what the server has now, and keeps what was typed where it still fits.
  void filled(Json page);

  /// Whether something is typed that a way out would lose; and forgets it.
  bool get typed;
  void forget();

  /// Everything that stops a save, what is sent, and what stands in the bar;
  /// null for a page that only shows.
  List<Need> get needs;
  Json get data;
  ({String label, String about, String figure})? get bar;
  void show(Object spot);

  /// After a save: whether there is more here to do.
  bool get stays => typed;

  List<Widget> body(BuildContext context, Json page);

  late final _errand = Errand(desk, kind, told: _told)..addListener(_drawn);
  final reason = TextEditingController();
  final _reasonFocus = FocusNode();
  final reasonAt = GlobalKey();

  Json? _page;
  bool _failed = false;
  bool tried = false;
  int _asked = 0;
  Said? _said;

  bool get busy => _errand.busy;

  @override
  void initState() {
    super.initState();
    desk.addListener(_posted);
    _ask();
  }

  @override
  void dispose() {
    desk.removeListener(_posted);
    _errand.dispose();
    reason.dispose();
    _reasonFocus.dispose();
    super.dispose();
  }

  /// Something was saved from a page over this one.
  void _posted() {
    if (!_errand.busy) _ask();
  }

  void _drawn() {
    if (mounted) setState(() {});
  }

  Future<void> _ask() async {
    final asking = ++_asked;
    Answer? answer;
    try {
      answer = await desk.session.ask(address);
    } on NoAnswer {
      // Told below.
    }
    if (!mounted || asking != _asked) return;
    setState(() {
      if (answer != null && answer.done) {
        _failed = false;
        filled(_page = answer.body);
      } else if (answer != null && answer.code == 404) {
        _page = null;
        _said = (text: tr('There is nothing here any more.'), tone: Tone.plain);
      } else {
        _failed = true;
      }
    });
  }

  /// Something typed or chosen: an old refusal says nothing about it.
  void change(void Function() change) => setState(() {
    change();
    _said = null;
  });

  void showReason() => goTo(reasonAt.currentContext, _reasonFocus);

  Future<void> save() async {
    FocusScope.of(context).unfocus();
    final needs = this.needs;
    setState(() {
      tried = true;
      _said = null;
    });
    if (needs.isNotEmpty) return show(needs.first.spot);
    await _errand.run(address, data, form: form, named: 'request_key');
  }

  void _told(Outcome outcome) {
    switch (outcome) {
      case Saved(:final message):
        final said = message.isEmpty ? tr('Saved.') : message;
        setState(() {
          tried = false;
          reason.clear();
          saved();
        });
        if (stays) {
          _said = (text: said, tone: Tone.good);
          _ask();
          return;
        }
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(said)));
        final route = ModalRoute.of(context);
        if (route != null && route.isActive) {
          route.isCurrent ? Navigator.of(context).pop() : Navigator.of(context).removeRoute(route);
        }
      case NotSaved(:final message) || Question(:final message):
        setState(() => _said = (text: message, tone: Tone.bad));
        _ask(); // the page may be older than what the server has
      case NoWord():
        break; // told on the page
    }
  }

  /// What was sent is no longer something typed.
  void saved();

  Future<void> _leave(bool left, Object? _) async {
    if (left || busy) return;
    final yes = await sure(
      context,
      tr('Leave without saving?'),
      tr('What you typed here is not saved yet.'),
      tr('Leave'),
    );
    if (!yes || !mounted) return;
    setState(() {
      forget();
      reason.clear();
    });
    Navigator.of(context).pop();
  }

  /// Why a saved amount becomes another.
  Widget reasonBox(String label, String help) => Semantics(
    key: reasonAt,
    container: true,
    child: TextField(
      controller: reason,
      focusNode: _reasonFocus,
      onChanged: (_) => change(() {}),
      maxLength: 500,
      buildCounter: (_, {required currentLength, required isFocused, maxLength}) => null,
      textCapitalization: TextCapitalization.sentences,
      decoration: InputDecoration(
        labelText: label,
        helperText: help,
        helperMaxLines: 3,
        errorText: tried && reason.text.trim().isEmpty ? help : null,
        errorMaxLines: 3,
        prefixIcon: const Icon(Icons.edit_note),
      ),
    ),
  );

  @override
  Widget build(BuildContext context) {
    final page = _page, unsure = _errand.unsure, bar = page == null || unsure ? null : this.bar;
    final needs = bar == null || !tried ? const <Need>[] : this.needs;
    return PopScope(
      canPop: !busy && (!typed || unsure),
      onPopInvokedWithResult: _leave,
      child: Scaffold(
        appBar: AppBar(
          title: FittedBox(fit: BoxFit.scaleDown, child: Text(title)),
        ),
        body: PageBody(
          children: unsure
              ? [
                  Notice(tr('No answer from the server. This may be saved already, or may not be.'), tone: Tone.warn),
                  BusyButton(label: tr('Ask now'), icon: Icons.refresh, busy: busy, onPressed: _errand.ask),
                ]
              : [
                  if (_said case final said?) Notice(said.text, tone: said.tone),
                  if (_failed) Retry(_ask) else if (page == null && _said == null) const Waiting(),
                  if (page != null)
                    AbsorbPointer(
                      absorbing: busy,
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        spacing: 16,
                        children: body(context, page),
                      ),
                    ),
                ],
        ),
        bottomNavigationBar: bar == null
            ? null
            : SaveBar(
                label: bar.label,
                about: bar.about,
                figure: bar.figure,
                busy: busy,
                onSave: save,
                problems: [for (final need in needs) need.text],
              ),
      ),
    );
  }
}

/// An amount in a tie: its box, and a way to take as much as fits.
class TieBox extends StatefulWidget {
  const TieBox({super.key, required this.text, required this.changed, required this.label, this.problem, this.all});

  final String text;
  final ValueChanged<String> changed;
  final String label;
  final String? problem;

  /// What "All" writes into the box; null for a box without it.
  final String Function()? all;

  @override
  State<TieBox> createState() => TieBoxState();
}

class TieBoxState extends State<TieBox> {
  final focus = FocusNode();
  int _filled = 0;

  /// Text that did not come from this box is written into a new one.
  String _own = '';

  @override
  void initState() {
    super.initState();
    _own = widget.text; // not `late`: its first look would be at the next text
  }

  @override
  void didUpdateWidget(TieBox oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.text != _own) {
      _own = widget.text;
      _filled++;
    }
  }

  @override
  void dispose() {
    focus.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Row(
    crossAxisAlignment: CrossAxisAlignment.start,
    spacing: 8,
    children: [
      Expanded(
        child: FigureBox(
          key: ValueKey(_filled),
          text: widget.text,
          changed: (text) {
            _own = text;
            widget.changed(text);
          },
          label: widget.label,
          focus: focus,
          problem: widget.problem,
        ),
      ),
      if (widget.all case final all?)
        Padding(
          padding: const EdgeInsets.only(top: 4),
          child: TextButton(onPressed: () => widget.changed(all()), child: Text(tr('All'))),
        ),
    ],
  );
}
