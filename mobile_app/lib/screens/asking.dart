import 'dart:async';

import 'package:flutter/widgets.dart';

import '../api.dart';
import '../desk.dart';

/// What every page that shows an answer of the server does: it asks again when
/// something was saved, and only the answer to the newest question is shown.
mixin Asking<W extends StatefulWidget> on State<W> {
  Desk get desk;

  bool asking = false;

  /// Why nothing came: the server's own words, or empty when there are none.
  String? why;

  Completer<void>? _until;

  /// The page's question.
  void load();

  @override
  void initState() {
    super.initState();
    desk.addListener(load);
  }

  @override
  void dispose() {
    desk.removeListener(load);
    _until?.complete();
    super.dispose();
  }

  /// There is no question any more: an answer that is on its way is for nobody.
  void askNothing() {
    _until?.complete();
    _until = null;
    asking = false;
    why = null;
  }

  /// [take] says whether it is an answer to it.
  Future<void> hear(Future<Answer> Function(Future<void> until) question, bool Function(Answer answer) take) async {
    _until?.complete(); // nobody waits for the last one any more
    final until = _until = Completer<void>();
    setState(() {
      asking = true;
      why = null;
    });
    Answer? answer;
    try {
      answer = await question(until.future);
    } on NoAnswer {
      // Told on the page.
    }
    if (!mounted || _until != until) return;
    _until = null;
    setState(() {
      asking = false;
      if (answer == null || !take(answer)) why = answer?.code == 400 ? answer!.message : '';
    });
  }
}
