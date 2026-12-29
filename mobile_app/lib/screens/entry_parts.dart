import 'dart:async';

import 'package:flutter/services.dart' show LengthLimitingTextInputFormatter;
import 'package:material_ui/material_ui.dart';

import '../amounts.dart';
import '../api.dart' show Json;
import '../deals.dart';
import '../desk.dart';
import '../language.dart';
import '../matcher.dart';
import '../phone.dart';
import '../sale.dart' show rightQuantity;
import '../serials.dart';
import '../typed.dart';
import '../unsaved.dart';
import 'parts.dart';
import 'scanner.dart';

/// Asks before something that cannot be taken back.
Future<bool> sure(
  BuildContext context,
  String title,
  String text,
  String yes, {
  bool grave = true,
  String? no,
  IconData? icon,
}) async {
  final answer = await showDialog<bool>(
    context: context,
    builder: (dialog) => AlertDialog(
      scrollable: true, // with large letters or an open keyboard, all but the answers
      icon: Center(
        child: Stamp(
          icon ?? (grave ? Icons.delete_outline : Icons.check),
          tone: grave ? Tone.bad : Tone.good,
          size: 52,
        ),
      ),
      title: Text(title, textAlign: TextAlign.center),
      content: Text(text, textAlign: TextAlign.center),
      actions: [
        Answers(
          yes: FilledButton.icon(
            style: grave ? deletesStyle : savesStyle,
            onPressed: () => Navigator.of(dialog).pop(true),
            icon: Icon(icon ?? (grave ? Icons.delete_outline : Icons.check)),
            label: Text(yes),
          ),
          no: TextButton.icon(
            onPressed: () => Navigator.of(dialog).pop(false),
            icon: const Icon(Icons.close),
            label: Text(no ?? tr('Cancel')),
          ),
        ),
      ],
    ),
  );
  return answer ?? false;
}

/// A box for a party or an item: a few letters, then a pick from the list.
/// What was only typed is neither.
class PickBox<T> extends StatefulWidget {
  const PickBox({
    super.key,
    required this.label,
    required this.entries,
    required this.picked,
    required this.pick,
    required this.focus,
    this.about,
    this.tone,
    this.last,
    this.waiting = false,
    this.again,
    this.missing,
    this.icon = Icons.person_search_outlined,
    this.end,
  });

  final String label;

  /// Those to choose from; null for someone who may not see them, and types
  /// the whole name.
  final List<Entry<T>>? entries;

  /// The name of the one that is picked, or empty.
  final String picked;
  final ValueChanged<String> pick;
  final FocusNode focus;
  final IconData icon;

  /// What to say of one under its name, in which tone, and whether it stands
  /// after the others. With [about] some are shown before anything is typed.
  final String Function(T one)? about;
  final Tone? Function(T one)? tone;
  final bool Function(T one)? last;

  /// The list is on its way, or did not come: how to ask again.
  final bool waiting;
  final VoidCallback? again;

  /// Why saving was refused, when it was for want of one.
  final String? missing;

  /// A button beside the picked one.
  final Widget? end;

  @override
  State<PickBox<T>> createState() => _PickBoxState<T>();
}

class _PickBoxState<T> extends State<PickBox<T>> {
  static const _few = 6;

  late final _text = TextEditingController(text: widget.entries == null ? widget.picked : '');

  @override
  void initState() {
    super.initState();
    widget.focus.addListener(_drawn);
  }

  @override
  void dispose() {
    widget.focus.removeListener(_drawn);
    _text.dispose();
    super.dispose();
  }

  void _drawn() => setState(() {});

  void _pick(String name) {
    _text.clear();
    widget.focus.unfocus();
    widget.pick(name);
  }

  void _change() {
    widget.pick('');
    // After this frame: until then the box is not on the page.
    WidgetsBinding.instance.addPostFrameCallback((_) => widget.focus.requestFocus());
  }

  List<Entry<T>> get _found {
    final entries = widget.entries ?? const [];
    final ranked = _text.text.trim().isEmpty ? entries : find(entries, _text.text);
    final last = widget.last;
    if (last == null) return ranked;
    return [...ranked.where((one) => !last(one.record)), ...ranked.where((one) => last(one.record))];
  }

  @override
  Widget build(BuildContext context) {
    if (widget.picked.isNotEmpty && widget.entries != null) {
      return Semantics(
        container: true,
        child: InputDecorator(
          decoration: InputDecoration(
            labelText: widget.label,
            prefixIcon: Icon(widget.icon),
            suffixIcon: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                IconButton(onPressed: _change, tooltip: tr('Edit'), icon: const Icon(Icons.edit_outlined)),
                ?widget.end,
              ],
            ),
          ),
          child: Text(
            widget.picked,
            style: Theme.of(context).textTheme.bodyLarge?.copyWith(fontWeight: FontWeight.w600),
          ),
        ),
      );
    }
    final typed = _text.text.trim(), words = wordsOf(typed);
    final open = typed.isNotEmpty || (widget.about != null && widget.focus.hasFocus);
    final found = open ? _found : const <Never>[];
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      spacing: 8,
      children: [
        Semantics(
          container: true,
          child: TextField(
            controller: _text,
            focusNode: widget.focus,
            onChanged: (text) => widget.entries == null ? widget.pick(tidy(text)) : _drawn(),
            autocorrect: false,
            enableSuggestions: false,
            textInputAction: TextInputAction.search,
            onSubmitted: (_) =>
                typed.isNotEmpty && found.length == 1 ? _pick(found.single.name) : widget.focus.unfocus(),
            decoration: InputDecoration(
              labelText: widget.label,
              hintText: tr('Type a few letters'),
              errorText: widget.missing,
              errorMaxLines: 3,
              prefixIcon: Icon(widget.icon),
              suffixIcon: widget.end,
            ),
          ),
        ),
        if (open && widget.entries != null)
          // Part of the box: a tap here must not close the keyboard first,
          // which would move the list away from under the finger.
          TextFieldTapRegion(
            child: found.isNotEmpty
                ? Card(
                    clipBehavior: Clip.antiAlias,
                    child: Column(
                      children: [
                        for (final one in found.take(_few))
                          ListTile(
                            leading: Stamp(widget.icon),
                            title: Marked(one.name, words),
                            subtitle: widget.about == null
                                ? null
                                : Text(
                                    widget.about!(one.record),
                                    style: TextStyle(
                                      color: Theme.of(context).colorScheme.ink(widget.tone?.call(one.record)),
                                    ),
                                  ),
                            onTap: () => _pick(one.name),
                          ),
                        if (found.length > _few)
                          Padding(
                            padding: const EdgeInsets.fromLTRB(16, 4, 16, 12),
                            child: Text(
                              tr('and %(n)s more: type another letter.', {'n': grouped(found.length - _few)}),
                            ),
                          ),
                      ],
                    ),
                  )
                : widget.waiting
                ? Text(tr('Loading…'), textAlign: TextAlign.center)
                : widget.again != null
                ? Retry(widget.again!)
                : typed.isEmpty
                ? const SizedBox.shrink()
                : Notice(tr('Nothing is called “%(name)s”.', {'name': typed}), tone: Tone.plain),
          ),
      ],
    );
  }
}

/// A day, never a later one than the server's today: it refuses those, but where
/// one may be [ahead].
class DayBox extends StatelessWidget {
  const DayBox({
    super.key,
    required this.label,
    required this.day,
    required this.today,
    required this.pick,
    this.first,
    this.ahead = false,
    this.narrow = false,
  });

  final String label;
  final String day;
  final String today;
  final ValueChanged<String> pick;

  /// The earliest one it can be.
  final String? first;
  final bool ahead;

  /// Something stands beside it: the month is written short.
  final bool narrow;

  Future<void> _choose(BuildContext context) async {
    final last = ahead ? DateTime(2100) : DateTime.parse(today), now = DateTime.parse(day);
    final chosen = await showDatePicker(
      context: context,
      initialDate: now.isAfter(last) ? last : now,
      firstDate: first == null ? DateTime(2000) : DateTime.parse(first!),
      lastDate: last,
      currentDate: DateTime.parse(today),
    );
    if (chosen != null) pick(isoDay(chosen));
  }

  @override
  Widget build(BuildContext context) => Semantics(
    button: true,
    child: InkWell(
      onTap: () => _choose(context),
      borderRadius: boxCorner,
      child: InputDecorator(
        decoration: InputDecoration(
          labelText: label,
          prefixIcon: const Icon(Icons.calendar_today_outlined),
          suffixIcon: const Icon(Icons.expand_more),
        ),
        child: Text(switch (day == today) {
          true => '${tr('Today')} · ${narrow ? dayAndMonth(day) : fullDay(day)}',
          false => narrow ? datedDay(day) : fullDay(day),
        }, style: Theme.of(context).textTheme.bodyLarge),
      ),
    ),
  );
}

/// The days a list is for, or all.
class DaysBox extends StatelessWidget {
  const DaysBox({super.key, required this.days, required this.today, required this.choose});

  final DateTimeRange? days;
  final String today;
  final ValueChanged<DateTimeRange?> choose;

  Future<void> _choose(BuildContext context) async {
    final last = DateTime.parse(today);
    final chosen = await showDateRangePicker(
      context: context,
      initialDateRange: days,
      firstDate: DateTime(2000),
      lastDate: last,
      currentDate: last,
    );
    if (chosen != null) choose(chosen);
  }

  @override
  Widget build(BuildContext context) => Row(
    children: [
      Expanded(
        child: OutlinedButton.icon(
          onPressed: () => _choose(context),
          icon: const Icon(Icons.calendar_today_outlined),
          label: Text(switch (days) {
            null => tr('Choose the days'),
            DateTimeRange(:final start, :final end) => {datedDay(isoDay(start)), datedDay(isoDay(end))}.join(' – '),
          }),
        ),
      ),
      if (days != null) IconButton(onPressed: () => choose(null), tooltip: tr('Clear'), icon: const Icon(Icons.close)),
    ],
  );
}

/// A box for a figure that is typed: it holds what its entry holds, and says
/// what is wrong with it.
class FigureBox extends StatefulWidget {
  const FigureBox({
    super.key,
    required this.text,
    required this.changed,
    required this.label,
    this.focus,
    this.problem,
    this.whole = false,
    this.end,
    this.help,
    this.fixed = false,
  });

  final String text;
  final ValueChanged<String> changed;
  final String label;
  final FocusNode? focus;
  final String? problem;

  /// A quantity, which has no point.
  final bool whole;
  final String? end;

  /// What to say under it while nothing is wrong.
  final String? help;

  /// It is shown, and cannot be changed.
  final bool fixed;

  @override
  State<FigureBox> createState() => _FigureBoxState();
}

class _FigureBoxState extends State<FigureBox> {
  late final _text = TextEditingController(text: widget.text);

  @override
  void dispose() {
    _text.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Semantics(
    container: true,
    child: TextField(
      controller: _text,
      focusNode: widget.focus,
      enabled: !widget.fixed,
      onChanged: widget.changed,
      textDirection: TextDirection.ltr,
      textAlign: Directionality.of(context) == TextDirection.rtl ? TextAlign.right : TextAlign.left,
      keyboardType: TextInputType.numberWithOptions(decimal: !widget.whole),
      inputFormatters: [if (!widget.whole) commasGo],
      textInputAction: TextInputAction.done,
      decoration: InputDecoration(
        labelText: widget.label,
        errorText: widget.problem,
        errorMaxLines: 2,
        helperText: widget.help,
        helperMaxLines: 2,
        suffixText: widget.end,
      ),
    ),
  );
}

/// How many pieces of one line.
class QuantityBox extends StatelessWidget {
  const QuantityBox({super.key, required this.text, required this.changed, required this.focus, required this.tried});

  final String text;
  final ValueChanged<String> changed;
  final FocusNode focus;
  final bool tried;

  @override
  Widget build(BuildContext context) => FigureBox(
    text: text,
    changed: changed,
    label: tr('Quantity'),
    focus: focus,
    whole: true,
    problem: text.trim().isEmpty
        ? (tried ? tr('How many?') : null)
        : rightQuantity(piecesOf(text))
        ? null
        : tr('1 to 10,000'),
  );
}

/// What to say under a price box; a missing one only once saving was tried.
String? priceProblem(String price, {required bool tried}) => switch (priceOf(price).problem) {
  PriceProblem.missing when tried => tr('Enter a price'),
  PriceProblem.wrong => tr('Not a number'),
  PriceProblem.decimals => tr('Two decimals at most'),
  _ => null,
};

/// Pieces and what they come to, beside a price.
class Amount extends StatelessWidget {
  const Amount({super.key, required this.pieces, required this.cents});

  final int pieces;
  final int cents;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.end,
      children: [
        Text(piecesText(pieces), style: theme.textTheme.bodySmall),
        FittedBox(
          fit: BoxFit.scaleDown,
          child: Text(
            ltr(exact(cents)),
            style: theme.textTheme.titleMedium?.copyWith(fontFeatures: const [FontFeature.tabularFigures()]),
          ),
        ),
      ],
    );
  }
}

/// Serials that are not part of the entry, and why: those left out, and those
/// nobody could look at.
List<Widget> asides(Taking entry) {
  final waiting = entry.asking ? const <String>[] : [...entry.waiting];
  Widget aside(String title, String button, IconData icon, VoidCallback onPressed, Iterable<Widget> lines) => Card(
    child: Column(
      children: [
        ListTile(
          title: Text(title),
          trailing: TextButton.icon(onPressed: onPressed, icon: Icon(icon), label: Text(button)),
        ),
        ...lines,
      ],
    ),
  );
  return [
    if (entry.leftOut.isNotEmpty)
      aside(
        tr('%(n)s left out.', {'n': entry.leftOut.length}),
        tr('OK'),
        Icons.check,
        entry.leftOutSeen,
        // The reason names the serial.
        [for (final one in entry.leftOut) ListTile(dense: true, title: Text(one.why))],
      ),
    if (waiting.isNotEmpty)
      aside(
        tr('%(n)s could not be checked yet.', {'n': waiting.length}),
        tr('Check again'),
        Icons.refresh,
        entry.check,
        [
          for (final serial in waiting)
            ListTile(dense: true, title: Text(serial), trailing: RemoveButton(serial, () => entry.remove(serial))),
        ],
      ),
  ];
}

class RemoveButton extends StatelessWidget {
  const RemoveButton(this.what, this.onPressed, {super.key});

  final String what;
  final VoidCallback onPressed;

  @override
  Widget build(BuildContext context) => IconButton(
    onPressed: onPressed,
    tooltip: tr('Remove %(what)s', {'what': what}),
    color: Theme.of(context).colorScheme.ink(Tone.bad),
    icon: const Icon(Icons.close),
  );
}

/// The three ways to bring serials in. [add] takes what was scanned, typed or
/// pasted, and says what became of it.
class SerialBox extends StatefulWidget {
  const SerialBox({super.key, required this.phone, required this.focus, required this.add});

  final Phone phone;
  final FocusNode focus;
  final Future<Said> Function(String text) add;

  @override
  State<SerialBox> createState() => SerialBoxState();
}

class SerialBoxState extends State<SerialBox> {
  final _text = TextEditingController();
  Said? _said;
  final _saidAt = GlobalKey();
  bool _adding = false;

  @override
  void dispose() {
    _text.dispose();
    super.dispose();
  }

  void _add() {
    _take();
    widget.focus.requestFocus();
  }

  /// Adds what was typed and not added yet, before a save. Whether nothing of
  /// it had to be left out.
  Future<bool> finish() async => (await _take())?.tone != Tone.bad;

  Future<Said?> _take() async {
    final text = _text.text;
    _text.clear(); // at once: the next one may be typed while the server looks at this one
    if (pasted(text, const []).add.isEmpty) return null;
    setState(() => _adding = true);
    final said = await widget.add(text);
    if (!mounted) return said;
    setState(() {
      _said = said;
      _adding = false;
    });
    // On a small phone it comes under the keyboard, which stays open for the
    // next serial.
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (_saidAt.currentContext case final at?) {
        Scrollable.ensureVisible(
          at,
          alignmentPolicy: ScrollPositionAlignmentPolicy.keepVisibleAtEnd,
          duration: const Duration(milliseconds: 200),
        );
      }
    });
    return said;
  }

  /// A phone's return key, or a hand scanner's, ends a serial.
  void _typed(String text) {
    if (text.endsWith('\n')) _add();
  }

  Future<void> _scan() async {
    setState(() => _said = null);
    final type = await Navigator.of(context).push(
      MaterialPageRoute<bool>(
        fullscreenDialog: true,
        builder: (_) => ScannerPage(phone: widget.phone, add: widget.add),
      ),
    );
    if (type == true && mounted) widget.focus.requestFocus();
  }

  @override
  Widget build(BuildContext context) => Column(
    crossAxisAlignment: CrossAxisAlignment.stretch,
    spacing: 12,
    children: [
      FilledButton.tonalIcon(
        style: softStyle(context),
        onPressed: _scan,
        icon: const Icon(Icons.qr_code_scanner),
        label: Text(tr('Scan with the camera')),
      ),
      Semantics(
        container: true,
        child: TextField(
          controller: _text,
          focusNode: widget.focus,
          onChanged: _typed,
          minLines: 1,
          maxLines: 6,
          autocorrect: false,
          enableSuggestions: false,
          textCapitalization: TextCapitalization.characters,
          decoration: InputDecoration(
            labelText: tr('Type a serial, or paste a list'),
            helperText: tr('One on each line. Commas and tabs work too.'),
            // Part of the box: a tap here must not close the keyboard, or whatever
            // is typed until it is open again would be lost.
            suffixIcon: TextFieldTapRegion(
              child: TextButton.icon(onPressed: _add, icon: const Icon(Icons.add), label: Text(tr('Add'))),
            ),
          ),
        ),
      ),
      if (_adding)
        LinearProgressIndicator(semanticsLabel: tr('Loading…'))
      else if (_said case final said?)
        Padding(
          key: _saidAt,
          padding: const EdgeInsets.only(bottom: 8),
          child: Notice(said.text, tone: said.tone),
        ),
    ],
  );
}

/// Saves what a page holds, once. While nobody knows whether the last try was
/// saved, the page is locked and the server is asked until it answers.
class Saver extends ChangeNotifier {
  Saver(this._desk, this.work) {
    _lifecycle = AppLifecycleListener(onShow: ask);
    if (locked) {
      _key = work.key;
      if (work.sending case final sending?) {
        // Its page was left while it was on its way. Asking now would stop it.
        _busy = true;
        sending.whenComplete(() {
          _busy = false;
          ask();
        });
      } else {
        _lost = true;
        ask();
      }
    }
  }

  final Desk _desk;
  final Unsaved work;
  late final AppLifecycleListener _lifecycle;

  static const _patience = Duration(seconds: 5);

  /// What to do once it is known.
  void Function(Outcome outcome)? told;

  /// The key of the last try, until it is known what became of it. An answer
  /// to a page that was left may free the entry before this one has any.
  String? _key;

  bool _busy = false;
  bool _lost = false;
  bool _gone = false;
  Timer? _next;

  bool get busy => _busy;

  /// On its way, or sent without an answer.
  bool get locked => work.key != null;

  /// Sent, and even asking what became of it brought no answer.
  bool get lost => _lost;

  Future<void> save({bool force = false}) async {
    if (_busy || locked) return;
    final key = _key = work.key = newKey();
    _desk.unfinished.keep(work); // on the phone before it is on its way
    if (!_desk.phone.mine) return; // the window that has them now goes on with it
    final sent = send(
      _desk.session,
      work.path,
      key,
      {...work.data, if (force) ...work.agreed},
      version: work.version,
      form: work.doc.form,
      files: work.chosen,
    );
    work.sending = sent;
    await _hear(key, sent);
    work.sending = null;
    // Of a page that was left, the next one asks.
    if (_key != null && !_gone) await ask();
  }

  /// Asks what became of the last try.
  Future<void> ask() async {
    final key = _key;
    if (_busy || _gone || key == null) return;
    await _hear(key, settle(_desk.session, work.doc.kind, key));
    if (_key != null && !_lost && !_gone) {
      _lost = true;
      notifyListeners();
    }
  }

  /// The entry may have been left, opened again and sent under another key
  /// before this answer comes: then it says nothing of that one.
  Future<void> _hear(String key, Future<Outcome> asked) async {
    _next?.cancel();
    _busy = true;
    notifyListeners();
    final outcome = await asked;
    _busy = false;
    if (outcome is! NoWord) {
      _lost = false;
      _key = null;
    }
    if (outcome is! NoWord && work.key == key) {
      work.key = null;
      outcome is Saved ? _desk.unfinished.drop(work) : work.changed();
      if (outcome is Saved) _desk.posted(_gone ? null : (work.doc.kind, outcome.number));
    }
    if (_gone) return;
    if (outcome is NoWord) {
      _next = Timer(_patience, ask);
    } else {
      told?.call(outcome);
    }
    notifyListeners();
  }

  @override
  void dispose() {
    _gone = true;
    _next?.cancel();
    _lifecycle.dispose();
    super.dispose();
  }
}

/// Something that is sent once and is no entry on the phone: a delete, a move
/// between accounts. While nobody knows what became of the last one, it can
/// only be asked for.
class Errand extends ChangeNotifier {
  Errand(this._desk, this._kind, {required this.told});

  final Desk _desk;

  /// What the server knows it by (mobile/saving.py).
  final String _kind;

  /// What to do once it is known.
  final void Function(Outcome outcome) told;

  String? _key;
  bool _busy = false;
  bool _gone = false;

  bool get busy => _busy;

  /// Sent, and even asking what became of it brought no answer.
  bool get unsure => _key != null;

  /// With [named], the page has a key of its own for this, and sends it by that
  /// name.
  Future<void> run(String path, Json data, {String? version, bool form = false, String? named}) async {
    if (_busy || unsure) return;
    final key = newKey();
    await _hear(key, send(_desk.session, path, key, {...data, ?named: key}, version: version, form: form));
    if (unsure && !_gone) await ask();
  }

  Future<void> ask() => _hear(_key!, settle(_desk.session, _kind, _key!));

  Future<void> _hear(String key, Future<Outcome> asked) async {
    _busy = true;
    notifyListeners();
    final outcome = await asked;
    // Whatever became of it, the pages below ask again. While busy: the page
    // it was sent from has nothing to ask.
    _desk.posted();
    _busy = false;
    _key = outcome is NoWord ? key : null;
    if (_gone) return;
    if (outcome is! NoWord) told(outcome);
    if (!_gone) notifyListeners();
  }

  @override
  void dispose() {
    _gone = true;
    super.dispose();
  }
}

/// The foot of an entry page: its total, what stands in the way, and Save.
class SaveBar extends StatelessWidget {
  const SaveBar({
    super.key,
    required this.label,
    required this.about,
    required this.figure,
    required this.busy,
    required this.onSave,
    this.problems = const [],
  });

  final String label;
  final String about;
  final String figure;
  final bool busy;
  final VoidCallback? onSave;
  final List<String> problems;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return DecoratedBox(
      decoration: BoxDecoration(
        color: theme.colorScheme.surface,
        border: Border(top: BorderSide(color: theme.colorScheme.outlineVariant)),
        boxShadow: const [BoxShadow(color: Color(0x1F17254C), blurRadius: 16, offset: Offset(0, -4))],
      ),
      child: SafeArea(
        top: false,
        child: Center(
          heightFactor: 1,
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 480),
            child: Padding(
              padding: const EdgeInsets.fromLTRB(16, 10, 16, 10),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.stretch,
                spacing: 10,
                children: [
                  if (problems.isNotEmpty)
                    Notice(
                      [
                        problems.first,
                        if (problems.length > 1) tr('and %(n)s more', {'n': problems.length - 1}),
                      ].join(' '),
                    ),
                  Row(
                    spacing: 16,
                    children: [
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(about, style: theme.textTheme.bodySmall, maxLines: 1, overflow: TextOverflow.ellipsis),
                            if (figure.isNotEmpty)
                              FittedBox(
                                fit: BoxFit.scaleDown,
                                child: Text(
                                  figure,
                                  style: theme.textTheme.titleLarge?.copyWith(
                                    fontWeight: FontWeight.w600,
                                    fontFeatures: const [FontFeature.tabularFigures()],
                                  ),
                                ),
                              ),
                          ],
                        ),
                      ),
                      Expanded(
                        child: BusyButton(label: label, icon: Icons.check, busy: busy, onPressed: onSave, saves: true),
                      ),
                    ],
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

/// What a page shows in place of an entry nobody knows the fate of.
class Unanswered extends StatelessWidget {
  const Unanswered(this.saver, this.what, {super.key});

  final Saver saver;

  /// "New Sale · Al Noor Mobile · 3 pieces".
  final String what;

  @override
  Widget build(BuildContext context) => Spaced(
    children: [
      Text(what, textAlign: TextAlign.center, style: Theme.of(context).textTheme.titleMedium),
      Notice(
        tr(
          'No answer from the server. This may be saved already, so it cannot be changed or sent again until the '
          'server says. Nothing is lost.',
        ),
        tone: Tone.warn,
      ),
      Text(
        tr('The app keeps asking. You can leave this page: it will be here when you come back.'),
        textAlign: TextAlign.center,
      ),
      BusyButton(label: tr('Ask now'), icon: Icons.refresh, busy: saver.busy, onPressed: saver.ask),
    ],
  );
}

/// A box for a name, a code or an address: it holds what its entry holds.
class WordBox extends StatefulWidget {
  const WordBox({
    super.key,
    required this.text,
    required this.changed,
    required this.label,
    required this.icon,
    this.focus,
    this.hint,
    this.problem,
    this.most,
    this.lines = 1,
    this.capitals = TextCapitalization.none,
    this.keyboard,
  });

  final String text;
  final ValueChanged<String> changed;
  final String label;
  final IconData icon;
  final FocusNode? focus;
  final String? hint;
  final String? problem;

  /// The longest the website takes; null where it takes any.
  final int? most;
  final int lines;
  final TextCapitalization capitals;
  final TextInputType? keyboard;

  @override
  State<WordBox> createState() => _WordBoxState();
}

class _WordBoxState extends State<WordBox> {
  late final _text = TextEditingController(text: widget.text);
  late var _way = directionOf(widget.text);

  @override
  void dispose() {
    _text.dispose();
    super.dispose();
  }

  void _typed(String text) {
    widget.changed(text);
    final way = directionOf(text);
    if (way != _way) setState(() => _way = way);
  }

  @override
  Widget build(BuildContext context) => Semantics(
    container: true,
    child: TextField(
      controller: _text,
      focusNode: widget.focus,
      onChanged: _typed,
      textDirection: _way,
      textAlign: Directionality.of(context) == TextDirection.rtl ? TextAlign.right : TextAlign.left,
      minLines: 1,
      maxLines: widget.lines,
      inputFormatters: [if (widget.most case final most?) LengthLimitingTextInputFormatter(most)],
      autocorrect: false,
      textCapitalization: widget.capitals,
      keyboardType: widget.keyboard,
      textInputAction: widget.lines > 1 ? TextInputAction.newline : TextInputAction.next,
      decoration: InputDecoration(
        labelText: widget.label,
        hintText: widget.hint,
        errorText: widget.problem,
        prefixIcon: Icon(widget.icon),
      ),
    ),
  );
}

/// The description of an entry, or another text of it.
class NoteBox extends StatelessWidget {
  const NoteBox({
    super.key,
    required this.text,
    required this.changed,
    required this.label,
    this.icon = Icons.notes,
    this.hint,
    this.help,
    this.problem,
    this.most,
  });

  final TextEditingController text;
  final ValueChanged<String> changed;
  final String label;
  final IconData icon;
  final String? hint;
  final String? help;
  final String? problem;

  /// The longest the website takes; null where it takes any.
  final int? most;

  @override
  Widget build(BuildContext context) => Semantics(
    container: true,
    child: TextField(
      controller: text,
      onChanged: changed,
      minLines: 1,
      maxLines: 4,
      inputFormatters: [if (most case final most?) LengthLimitingTextInputFormatter(most)],
      textCapitalization: TextCapitalization.sentences,
      decoration: InputDecoration(
        labelText: label,
        hintText: hint,
        helperText: help,
        helperMaxLines: 3,
        errorText: problem,
        prefixIcon: Icon(icon),
      ),
    ),
  );
}

/// A question with a few answers, all in view, and what to know of them.
class ChoiceBox extends StatelessWidget {
  const ChoiceBox(this.label, {super.key, required this.child, this.help});

  final String label;
  final Widget child;
  final String? help;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Semantics(
      container: true,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        spacing: 6,
        children: [
          Text(label, style: theme.textTheme.titleSmall),
          child,
          if (help case final help?)
            Text(help, style: theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.onSurfaceVariant)),
        ],
      ),
    );
  }
}

/// What a page shows while nobody knows what became of its errand.
class UnsureBox extends StatelessWidget {
  const UnsureBox(this.errand, this.text, {super.key});

  final Errand errand;
  final String text;

  @override
  Widget build(BuildContext context) => Column(
    crossAxisAlignment: CrossAxisAlignment.stretch,
    spacing: 12,
    children: [
      Notice(text, tone: Tone.warn),
      BusyButton(label: tr('Ask now'), icon: Icons.refresh, busy: errand.busy, onPressed: errand.ask),
    ],
  );
}
