import 'package:flutter/foundation.dart';

import 'carried.dart';
import 'phone.dart';
import 'session.dart';
import 'unsaved.dart';

/// What every page works with: this phone, the session, what its user may do,
/// and their unfinished entries. It tells its listeners when something was
/// saved or deleted, so that they ask for their figures again.
class Desk extends ChangeNotifier {
  Desk(this.phone, this.session) : unfinished = Unfinished(phone, session);

  final Phone phone;
  final Session session;
  final Unfinished unfinished;

  /// Light or dark; null is as the phone is.
  late final look = ValueNotifier<Brightness?>(phone.look)..addListener(_lookChosen);

  void _lookChosen() => phone.look = look.value;

  /// Who is signed in; the last one, while a sign-out closes the pages.
  late SignedIn stage;
  String? _owner;
  final Map<String, Carried> _carried = {};

  void signedIn(SignedIn now) {
    stage = now;
    if (_owner != now.owner) _carried.clear(); // nothing of one company's is there for another
    _owner = now.owner;
    unfinished.belongTo(now);
  }

  /// The lists of one of the website's pages.
  Carried carried(String page) => _carried[page] ??= Carried(session, page);

  /// Whether they may open such documents, and make, change or delete one.
  bool maySee(Doc doc) =>
      stage.pages.containsKey(doc.page) && (doc != Doc.transfer || stage.may('view_stock_transfer'));
  bool mayAdd(Doc doc) => _may(doc, doc.rights.add);
  bool mayChange(Doc doc) => doc.rights.change != null && _may(doc, doc.rights.change!);
  bool mayDelete(Doc doc) => doc.rights.delete != null && _may(doc, doc.rights.delete!);
  bool _may(Doc doc, String right) => maySee(doc) && stage.may(right) && !stage.readOnly;

  /// The document whose new page is about to open; its old one gives way.
  (String kind, int number)? replaced;

  /// Something was saved or deleted.
  void posted([(String, int)? document]) {
    replaced = document;
    notifyListeners();
    replaced = null;
  }

  /// The internet is back: only what is old, or never came, is asked for again.
  bool get back => _back;
  bool _back = false;
  void reconnected() {
    _back = true;
    notifyListeners();
    _back = false;
  }

  @override
  void dispose() {
    look.dispose();
    super.dispose();
  }
}
