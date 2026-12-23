import 'package:flutter/foundation.dart';

import 'phone.dart';
import 'session.dart';

/// What every page works with: this phone, the session, and what its user may
/// do. It tells its listeners when something was saved or deleted, so that they
/// ask for their figures again.
class Desk extends ChangeNotifier {
  Desk(this.phone, this.session);

  final Phone phone;
  final Session session;

  /// Light or dark; null is as the phone is.
  late final look = ValueNotifier<Brightness?>(phone.look)..addListener(_lookChosen);

  void _lookChosen() => phone.look = look.value;

  /// Who is signed in; the last one, while a sign-out closes the pages.
  late SignedIn stage;

  void signedIn(SignedIn now) => stage = now;

  @override
  void dispose() {
    look.dispose();
    super.dispose();
  }
}
