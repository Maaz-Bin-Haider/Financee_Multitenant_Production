import 'dart:async';

import 'package:flutter/widgets.dart';

import '../api.dart';
import '../desk.dart';
import '../language.dart';
import '../shelf.dart';
import 'parts.dart';
import 'tiles.dart' show OldLine;

/// Why something could not be shown: without internet only what this phone kept
/// can be, and that is another thing than a try that failed.
String? unread(Desk desk) => desk.session.cut.value && desk.session.door != null
    ? tr('This is not kept on this phone. It needs the internet.')
    : null;

/// What every page that shows an answer of the server does: it asks again when
/// something was saved, and only the answer to the newest question is shown.
/// What this phone kept of the last time is there meanwhile, and says so when it
/// stays.
mixin Asking<W extends StatefulWidget> on State<W> {
  Desk get desk;

  bool asking = false;

  /// Why nothing came: the server's own words, or empty when there are none.
  String? why;

  /// When what is shown is from, where it is not from the server just now.
  DateTime? old;

  Completer<void>? _until;

  /// The page's question.
  void load();

  @override
  void initState() {
    super.initState();
    desk.addListener(_changed);
  }

  void _changed() {
    if (!desk.back || old != null || why != null) load();
  }

  @override
  void dispose() {
    desk.removeListener(_changed);
    _until?.complete();
    super.dispose();
  }

  /// There is no question any more: an answer that is on its way is for nobody.
  void askNothing() {
    _until?.complete();
    _until = null;
    asking = false;
    why = old = null;
  }

  /// Over what the page shows: that nothing came, or that it is not from now.
  Widget? get trouble => why != null
      ? Retry(load, text: why!.isEmpty ? unread(desk) : why)
      : old == null || asking
      ? null
      : OldLine(old!, load);

  /// A plain question, and whether what comes is an answer to it.
  Future<void> read(Reading one, bool Function(Answer answer) take) => hear(
    (until, early) => desk.session.ask(one.path, query: one.query, send: one.send, until: until, early: early),
    take,
  );

  /// [take] says whether it is an answer to it. It may be called twice: with
  /// what was kept, and with what the server says now.
  Future<void> hear(
    Future<Answer> Function(Future<void> until, void Function(Answer kept) early) question,
    bool Function(Answer answer) take,
  ) async {
    _until?.complete(); // nobody waits for the last one any more
    final until = _until = Completer<void>();
    setState(() {
      asking = true;
      why = null;
    });
    Answer? answer;
    try {
      answer = await question(until.future, (kept) {
        if (!mounted || _until != until) return;
        setState(() {
          if (take(kept)) old = kept.at;
        });
      });
    } on NoAnswer {
      // Told on the page.
    }
    if (!mounted || _until != until) return;
    _until = null;
    setState(() {
      asking = false;
      final taken = answer != null && take(answer);
      if (taken) old = answer.at;
      if (!taken) why = answer?.code == 400 ? answer!.message : '';
    });
  }
}
