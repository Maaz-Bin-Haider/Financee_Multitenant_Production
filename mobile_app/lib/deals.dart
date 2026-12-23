import 'amounts.dart';
import 'api.dart';
import 'language.dart';
import 'said.dart';
import 'serials.dart';
import 'session.dart';
import 'unsaved.dart';

/// Something an entry still needs: what to say, and where it goes.
typedef Need = ({String text, Object spot});

enum Spot { party, to, items, serials, payment, notes }

/// What the server said of some serials: the item of each that can be here, and
/// why another cannot. One in neither has no answer yet.
typedef Looked = ({Map<String, String> items, Map<String, String> why});

String piecesText(int n) => counted(n, const Phrase('1 piece'), const Phrase('%(n)s pieces'));

String alreadyThere(int n) => n == 1 ? tr('Already entered.') : tr('%(n)s already entered.', {'n': n});

/// Serials that come in one by one or as a list, each of which the server is
/// asked about before it has its place: those of a whole entry, or of one of
/// its lines.
mixin Taking {
  /// Serials the server has not said anything about yet: asked right now, or
  /// asked without an answer.
  final List<String> waiting = [];

  /// Those it said cannot be here, and why, until the user has read it.
  final List<({String serial, String why})> leftOut = [];

  int _asking = 0;
  bool get asking => _asking > 0;

  /// The serials that have their place.
  Iterable<String> get placed;

  /// Those none of which may come in again.
  Iterable<String> get there => placed.followedBy(waiting);

  /// The item of one that has its place.
  String? itemOf(String serial);

  Future<Looked> look(List<String> serials);

  /// Where the website asks about one serial at a time, and so does this: a few
  /// at once, so that a long list does not use up what one person may ask.
  Future<Looked> lookEach(List<String> serials, Future<Answer> Function(String serial) ask) async {
    final items = <String, String>{}, why = <String, String>{}, left = [...serials];
    Future<void> some() async {
      while (left.isNotEmpty) {
        final serial = left.removeAt(0);
        final Answer answer;
        try {
          answer = await ask(serial);
        } on NoAnswer {
          left.clear(); // no connection: the rest is not asked in vain
          return;
        }
        if (answer.done) {
          items[serial] = '${answer.body['item_name'] ?? ''}';
          heard(serial, answer.body);
        } else if (answer.code == 200 && answer.message.isNotEmpty) {
          // In a list of refusals each has to say which serial it is about.
          final said = answer.message;
          why[serial] = said.contains(serial) ? said : '${ltr(serial)}: $said';
        }
      }
    }

    await Future.wait([for (var n = 0; n < 4; n++) some()]);
    return (items: items, why: why);
  }

  /// What else [lookEach] heard of one that can be here.
  void heard(String serial, Json said) {}

  /// Gives a serial its place in a line of [item].
  void place(String serial, String item);

  void takeOut(String serial);

  void changed();

  /// Serials that were scanned, typed or pasted. Those that cannot be here are
  /// left out, with the reason.
  Future<Said> add(String text) async {
    final (:add, :twice) = pasted(text, there);
    if (add.isEmpty) return (text: alreadyThere(twice), tone: Tone.plain);
    waiting.addAll(add); // there from now on, whatever happens to the phone
    // Refused before, and asked about again: what counts is the new answer.
    leftOut.removeWhere((one) => add.any((serial) => _same(serial, one.serial)));
    changed();
    await check();
    final out = [
      for (final one in leftOut)
        if (add.contains(one.serial)) one,
    ];
    final asked = add.where(waiting.contains).length, good = add.where(placed.contains).length;
    if (add case [final one]) {
      if (out.isNotEmpty) return (text: '${out.first.why} ${tr('It was left out.')}', tone: Tone.bad);
      if (asked > 0) return (text: tr('%(serial)s could not be checked yet.', {'serial': one}), tone: Tone.warn);
      if (good == 0) return (text: tr('%(what)s removed.', {'what': one}), tone: Tone.plain); // meanwhile
      return (text: tr('%(serial)s added: %(item)s', {'serial': one, 'item': itemOf(one) ?? ''}), tone: Tone.good);
    }
    return (
      text: [
        counted(good, const Phrase('1 serial added.'), const Phrase('%(n)s serials added.')),
        if (twice > 0) alreadyThere(twice),
        if (out.isNotEmpty) tr('%(n)s left out.', {'n': out.length}),
        if (asked > 0) tr('%(n)s could not be checked yet.', {'n': asked}),
      ].join(' '),
      tone: out.isNotEmpty
          ? Tone.bad
          : asked > 0
          ? Tone.warn
          : Tone.good,
    );
  }

  /// Whether a serial is part of this already, by the rule of [pasted].
  bool has(String serial) => there.any((one) => _same(one, serial));

  static bool _same(String one, String other) => one.toUpperCase() == other.toUpperCase();

  /// Asks about every serial there is no answer for.
  Future<void> check() async {
    final ask = [...waiting];
    if (ask.isEmpty) return;
    _asking++;
    changed();
    Looked looked = (items: const {}, why: const {});
    try {
      looked = await look(ask);
    } on NoAnswer {
      // They wait: the page says so, and saving asks again.
    }
    _asking--;
    for (final serial in ask) {
      if (!waiting.contains(serial)) continue; // taken off meanwhile
      if (looked.items[serial] case final item?) {
        waiting.remove(serial);
        place(serial, item);
      } else if (looked.why[serial] case final why?) {
        waiting.remove(serial);
        leftOut.add((serial: serial, why: why));
      }
    }
    changed();
  }

  void remove(String serial) {
    waiting.remove(serial);
    takeOut(serial);
    changed();
  }

  void leftOutSeen() {
    leftOut.clear();
    changed();
  }

  /// Serials nobody could look at stand in the way of a save.
  List<Need> unchecked(Object spot) => [
    for (final serial in waiting) (text: tr('%(serial)s could not be checked yet.', {'serial': serial}), spot: spot),
  ];
}

/// A document that moves pieces, being entered: whom it is with, and its day.
abstract class DealEntry extends Unsaved {
  DealEntry(this.session, super.doc, {required this.day, super.number, super.version});

  DealEntry.kept(this.session, Doc doc, Json kept)
    : day = kept['day'] as String,
      cash = kept['cash'] as bool,
      party = kept['party'] as String,
      note = kept['note'] as String,
      super.kept(doc, kept);

  final Session session;

  bool cash = false;

  /// By name, as the website sends it; empty until it is picked.
  String party = '';
  String day;
  String note = '';

  /// All its pieces, by serial or by quantity.
  int get pieces;

  /// What it comes to, in hundredths, as far as it is typed. What is saved is
  /// worked out by the server.
  int get total;
  List<Need> get needs;

  @override
  Json toJson() => {...super.toJson(), 'day': day, 'cash': cash, 'party': party, 'note': note};

  @override
  bool get empty => number == null && party.isEmpty && pieces == 0 && note.trim().isEmpty;

  @override
  String get about =>
      [if (cash) tr('Cash') else if (party.isNotEmpty) party, if (pieces > 0) piecesText(pieces)].join(' · ');

  void setCash(bool value) {
    cash = value;
    if (cash) party = ''; // a cash deal has none
    changed();
  }

  void setParty(String value) {
    party = value;
    changed();
  }

  void setDay(String value) {
    day = value;
    changed();
  }

  void setNote(String value) {
    note = value;
    changed();
  }

  /// Another change, made by the page.
  void set(void Function() change) {
    change();
    changed();
  }
}

/// One that is entered by its serials: the server says what each of them is.
abstract class SerialEntry extends DealEntry with Taking {
  SerialEntry(super.session, super.doc, {required super.day, super.number, super.version});

  SerialEntry.kept(Session session, Doc doc, Json kept) : super.kept(session, doc, kept) {
    waiting.addAll((kept['waiting'] as List).cast<String>());
  }

  @override
  Json toJson() => {...super.toJson(), 'waiting': waiting};

  @override
  bool get empty => super.empty && waiting.isEmpty;
}
