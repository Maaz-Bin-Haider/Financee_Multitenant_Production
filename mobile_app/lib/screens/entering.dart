import 'package:material_ui/material_ui.dart';

import '../amounts.dart';
import '../api.dart' show NoAnswer;
import '../carried.dart';
import '../deals.dart' show Need;
import '../desk.dart';
import '../drafts.dart';
import '../equity.dart';
import '../intake.dart';
import '../language.dart';
import '../masters.dart';
import '../returns.dart';
import '../sale.dart';
import '../settings.dart';
import '../transfers.dart';
import '../unsaved.dart';
import '../vouchers.dart';
import 'attached.dart';
import 'confirm.dart';
import 'draft_entry.dart';
import 'entry_parts.dart';
import 'equity.dart';
import 'intake_entry.dart';
import 'master_entry.dart';
import 'parts.dart';
import 'places.dart' show openPage;
import 'return_entry.dart';
import 'sale_entry.dart';
import 'settings.dart';
import 'transfer_entry.dart';
import 'voucher_entry.dart';

/// The page an entry is made or changed on.
Widget entryPage(Desk desk, Unsaved entry, {bool again = false}) => switch (entry) {
  final SaleEntry sale => SaleEntryPage(desk: desk, entry: sale, again: again),
  final IntakeEntry intake => IntakeEntryPage(desk: desk, entry: intake, again: again),
  final ReturnEntry back => ReturnEntryPage(desk: desk, entry: back, again: again),
  final MoneyEntry money => MoneyEntryPage(desk: desk, entry: money, again: again),
  final DraftEntry draft => DraftEntryPage(desk: desk, entry: draft, again: again),
  final ConfirmEntry confirm => ConfirmEntryPage(desk: desk, entry: confirm, again: again),
  final TransferEntry transfer => TransferEntryPage(desk: desk, entry: transfer, again: again),
  final MasterEntry master => MasterEntryPage(desk: desk, entry: master, again: again),
  final EquityEntry equity => EquityEntryPage(desk: desk, entry: equity, again: again),
  final OpeningCashEntry cash => OpeningCashPage(desk: desk, entry: cash, again: again),
  final InvoicePdfEntry paper => InvoicePdfPage(desk: desk, entry: paper, again: again),
  _ => throw ArgumentError(entry.doc),
};

/// One of today, with nothing in it but its [party], where that is known.
Unsaved newEntry(Desk desk, Doc doc, {String party = ''}) {
  final session = desk.session, stock = desk.stage.stock, today = desk.stage.today;
  return switch (doc) {
    Doc.sale => SaleEntry(session, stock, day: today)..party = party,
    Doc.purchase || Doc.openingStock => IntakeEntry(session, doc, stock, day: today)..party = party,
    Doc.saleReturn || Doc.purchaseReturn => ReturnEntry(session, doc, stock, day: today),
    Doc.receipt || Doc.payment || Doc.contra => MoneyEntry(doc, day: today, party: party),
    Doc.draft => DraftEntry(session, day: today)..party = party,
    Doc.draftReturn => DraftReturnEntry(session, day: today),
    Doc.transfer => TransferEntry(session, day: today),
    Doc.party || Doc.item => MasterEntry(doc),
    Doc.ownerEquity => EquityEntry(day: today),
    // It begins with a draft, or is there already.
    Doc.confirm || Doc.openingCash || Doc.invoicePdf => throw ArgumentError(doc),
  };
}

/// A new entry, or the one that was not finished. Where it is for a [party]
/// already, the unfinished one gives way only when its user says so.
Future<void> start(BuildContext context, Desk desk, Doc doc, {String party = ''}) async {
  final entry = newEntry(desk, doc, party: party), left = desk.unfinished[entry.slot];
  if (left != null && !left.empty) {
    if (party.isEmpty || left.key != null) return goOn(context, desk, left);
    final yes = await sure(
      context,
      [titleOf(left), left.about].where((one) => one.isNotEmpty).join(' · '),
      tr('You began this and did not save it. It is lost when you start another.'),
      tr('Start another'),
    );
    if (!yes || !context.mounted) return;
    desk.unfinished.drop(left);
  }
  openPage(context, entryPage(desk, entry));
}

/// An entry that was not finished.
void goOn(BuildContext context, Desk desk, Unsaved left) => openPage(context, entryPage(desk, left, again: true));

/// A change of a saved document. An unfinished change of another gives way only
/// when its user says so.
Future<void> startChange(BuildContext context, Desk desk, Unsaved entry) async {
  final left = desk.unfinished[entry.slot];
  if (left != null) {
    // The same one, or first what became of the other.
    if (left.number == entry.number || left.key != null) return goOn(context, desk, left);
    final yes = await sure(
      context,
      titleOf(left),
      tr('The changes of this one are not saved. They are lost when you go on with the other.'),
      tr('Drop the changes'),
    );
    if (!yes || !context.mounted) return;
    desk.unfinished.drop(left);
  }
  openPage(context, entryPage(desk, entry));
}

/// "New Sale", or "Sale Invoice #41".
String titleOf(Unsaved entry) => switch (entry) {
  Unsaved(number: null) => entry.doc.fresh.now,
  MasterEntry(:final was) => apart(was),
  TransferEntry(:final called) => '${entry.doc.named.now} ${ltr(called)}',
  _ => numbered(entry.doc, entry.number!),
};

String numbered(Doc doc, int number) => doc.single ? doc.named.now : '${doc.named.now} ${ltr('#$number')}';

/// What every page does on which something is entered or changed: it keeps the
/// entry on the phone, saves it once, and says why it was not saved.
mixin Entering<W extends StatefulWidget, E extends Unsaved> on State<W> {
  Desk get desk;

  late E entry;
  late Saver saver;

  bool again = false; // it was begun before, and left
  bool preparing = false; // Save was pressed, and is not on its way yet
  bool tried = false; // Save was pressed and refused: what is missing is marked
  String? refused; // the server's words, or what holds the save back
  bool changed = false; // someone else changed the document

  /// Another in its place, with nothing in it.
  E fresh();

  /// The page's own boxes are to show the new one.
  void emptied() {}

  /// It was saved, or the server asks something first.
  void told(Outcome outcome);

  /// The document as someone else left it, in place of this entry.
  Widget reopened();

  void begin(E one, {bool again = false}) {
    this.again = again;
    entry = one..addListener(_touched);
    saver = Saver(desk, one)..told = _told;
  }

  bool get _kept => desk.unfinished[entry.slot] == entry;

  /// Kept on the phone from its first change on.
  void _touched() {
    if (!_kept) desk.unfinished.keep(entry);
  }

  void _end() {
    saver.dispose();
    entry.removeListener(_touched);
  }

  @override
  void dispose() {
    _end();
    super.dispose();
  }

  void _told(Outcome outcome) {
    if (!mounted) return;
    if (outcome case NotSaved(:final message, :final changed)) {
      setState(() {
        refused = message;
        this.changed = changed;
      });
    }
    told(outcome);
  }

  /// The page of what was saved, in place of this one.
  void replace(Widget page) => Navigator.of(context).pushReplacement(MaterialPageRoute<void>(builder: (_) => page));

  /// Saved, but it cannot be shown.
  void leave() {
    ScaffoldMessenger.of(context)
        .showSnackBar(SnackBar(content: Text(tr('Saved, but it cannot be shown. It may have been deleted since.'))));
    Navigator.of(context).pop();
  }

  Future<void> _dropChanges() async {
    if (!await sure(
          context,
          titleOf(entry),
          tr('Your changes are not saved, and are forgotten.'),
          tr('Drop the changes'),
        ) ||
        !mounted) {
      return;
    }
    desk.unfinished.drop(entry);
    Navigator.of(context).pop();
  }

  Future<void> _startOver() async {
    if (!await sure(context, tr('Start over'), tr('What you entered here is removed.'), tr('Start over')) || !mounted) {
      return;
    }
    desk.unfinished.drop(entry);
    _end();
    setState(() {
      begin(fresh());
      tried = changed = false;
      refused = null;
      _held = const {};
      emptied();
    });
  }

  void _reopen() {
    desk.unfinished.drop(entry);
    replace(reopened());
  }

  /// Something was taken off, with the way back.
  void removed(String what, VoidCallback back) => ScaffoldMessenger.of(context)
    ..hideCurrentSnackBar()
    ..showSnackBar(
      SnackBar(
        content: Text(tr('%(what)s removed.', {'what': what})),
        action: SnackBarAction(
          label: tr('Undo'),
          onPressed: () {
            if (!preparing && !saver.locked) back();
          },
        ),
      ),
    );

  // ── The page around the entry's own boxes ──────────────────

  List<Widget> form(BuildContext context);

  /// What still stands in the way of a save.
  List<Need> get needs;

  /// The foot: its button, and what is saved with it.
  String get label;
  String get about;
  int get total;
  String get figure => ltr('${signOf(desk.stage.currency)} ${exact(total)}');

  /// Whether one save makes several documents.
  bool get severalAtOnce => false;

  /// The lists of the page: what is sent may depend on them.
  Carried get lists;

  /// What else the page has to show when it comes.
  Listenable? get heard => null;

  // ── Save ───────────────────────────────────────────────────

  Set<Object> _held = const {}; // what was left out when the save was held back

  /// Adds what was typed and not added yet: it belongs to the entry, or its
  /// user hears why not. Whether nothing of it was left out.
  Future<bool> finish() async => true;

  /// Asks about everything the server has not said anything of yet.
  Future<void> check() async {}

  /// What it refused, and the user may not have read.
  Set<Object> get leftOut => const {};

  /// What only the user can answer before it is sent. Null when it may go;
  /// otherwise what to say, or nothing when they know.
  Future<String?> agreed() async => null;

  /// While its user is asked, the page behind the question waits quietly.
  Future<T> asking<T>(Future<T> Function() question) async {
    setState(() => preparing = false);
    final said = await question();
    if (mounted) setState(() => preparing = true);
    return said;
  }

  /// Brings the part of the page into view where something is missing. Null
  /// for what was left out.
  void show(Object? spot);

  Future<void> save({bool force = false}) async {
    if (preparing) return;
    FocusScope.of(context).unfocus();
    ScaffoldMessenger.of(context).hideCurrentSnackBar();
    setState(() {
      refused = null;
      preparing = true;
    });
    // Looking up what was typed needs the server too, so this is said first.
    if (!await desk.session.reached()) {
      if (!mounted) return;
      return setState(() {
        preparing = false;
        refused = noInternet;
      });
    }
    final all = await finish();
    await check();
    if (!lists.known) await lists.ask();
    if (!mounted) return;
    final missing = needs, out = leftOut;
    // Its user counts on what was entered: a save without it is held back once.
    final hold = missing.isEmpty && out.isNotEmpty && (!all || out.difference(_held).isNotEmpty);
    final go = missing.isEmpty && !hold && lists.known;
    final why = go ? await agreed() : null;
    if (!mounted) return;
    setState(() {
      preparing = false;
      tried = missing.isNotEmpty;
      if (hold) {
        _held = out;
        refused = tr('Not saved yet: some serials were left out. Save again to go on without them.');
      } else if (missing.isEmpty && !lists.known) {
        refused = NoAnswer.message;
      } else if (why != null && why.isNotEmpty) {
        refused = why;
      }
    });
    if (go) {
      if (why == null) await saver.save(force: force);
      return;
    }
    if (missing.isEmpty && !hold) return;
    await WidgetsBinding.instance.endOfFrame; // a line just added is on the page only then
    if (mounted) show(missing.firstOrNull?.spot);
  }

  @override
  Widget build(BuildContext context) => ListenableBuilder(
    listenable: Listenable.merge([entry, saver, lists, heard]),
    builder: (context, _) {
      final fresh = entry.number == null, busy = preparing || saver.busy;
      return Scaffold(
        appBar: AppBar(
          title: Text(titleOf(entry)),
          actions: [
            if (!busy && !saver.locked && !entry.empty && (fresh || _kept))
              IconButton(
                onPressed: fresh ? _startOver : _dropChanges,
                tooltip: fresh ? tr('Start over') : tr('Drop the changes'),
                color: Theme.of(context).colorScheme.ink(Tone.bad),
                icon: const Icon(Icons.delete_sweep_outlined),
              ),
          ],
        ),
        body: PageBody(
          children: saver.lost
              ? [Unanswered(saver, '${titleOf(entry)} · ${entry.about}')]
              : [
                  AbsorbPointer(
                    absorbing: busy,
                    child: Spaced(
                      children: [
                        if (again)
                          Notice(
                            tr('You began this before and did not save it. Go on where you left off.'),
                            tone: Tone.plain,
                          ),
                        if (changed)
                          OutlinedButton.icon(
                            onPressed: _reopen,
                            icon: const Icon(Icons.refresh),
                            label: Text(tr('Open it as it is now')),
                          ),
                        ...form(context),
                        if (entry.takesFiles && (desk.stage.on('attachments') || entry.chosen.isNotEmpty))
                          FilesCard(key: ValueKey((entry, 'files')), desk: desk, entry: entry, first: severalAtOnce),
                      ],
                    ),
                  ),
                ],
        ),
        bottomNavigationBar: saver.lost
            ? null
            : SaveBar(
                label: label,
                about: saver.busy && entry.chosen.isNotEmpty ? tr('Sending the files…') : about,
                figure: figure,
                busy: busy,
                onSave: save,
                problems: [
                  if (refused case final refused?)
                    refused
                  else if (tried)
                    for (final need in needs) need.text,
                ],
              ),
      );
    },
  );
}

/// Brings what is missing into view, with the cursor in it.
void goTo(BuildContext? at, FocusNode? focus) {
  if (at == null || !at.mounted) return;
  Scrollable.ensureVisible(at, alignment: .1, duration: const Duration(milliseconds: 250));
  focus?.requestFocus();
}
