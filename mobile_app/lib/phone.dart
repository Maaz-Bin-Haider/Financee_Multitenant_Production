import 'dart:typed_data';

import 'package:flutter/widgets.dart';

import 'attached.dart';
import 'language.dart';
import 'serials.dart';

/// What the app asks of the phone. phone_web.dart does it, through
/// web/phone.js; the tests bring their own.
abstract interface class Phone {
  /// The token the website's POST routes ask for, from its cookie.
  String? get csrfToken;

  PhoneFacts get facts;

  /// Shows a page of the website, beside the app. Only straight after a tap.
  void openWebsite(String address);

  Scanner scanner();

  /// A document of the website, ready to send: web/phone.js says what [document]
  /// holds, and [scripts] are the addresses of those that make it.
  Future<PreparedFile> file(Format format, List<String> scripts, Map<String, Object?> document);

  /// A picture or a PDF of this phone's, or a new photo; null when its user
  /// closes the window without one. Only straight after a tap.
  Future<AttachedFile?> choose(FileKind kind, {bool camera});

  /// One of the website's own files, ready to send.
  PreparedFile prepared(AttachedFile file);

  /// What one of the website's scripts says: [made] names it, its function and
  /// what that is given. A report's lines and totals come from there.
  Future<Object?> say(List<String> scripts, List<Object?> made);

  /// What the app left on this phone for when it is opened again. Only the
  /// window that has it now can change it.
  String? get kept;
  set kept(String? text);

  /// Takes that over from any other window of the app: two of them would
  /// write over each other's entries, and could save one twice. [lost] is told
  /// when a newer window does the same.
  void claim(void Function() lost);

  /// Whether no newer window has done so.
  bool get mine;

  /// Light or dark, as chosen on this phone; null is as the phone itself is.
  Brightness? get look;
  set look(Brightness? look);

  /// Opens the app anew in this window.
  void restart();

  /// The finished app this window runs; empty while it is being developed.
  String get build;

  /// Has the phone fetch the app the server has, [build], for the next time it
  /// is opened. Where [now] says so once it is there, the app is opened anew at
  /// once: once for each build, as a phone that is given the old one again goes
  /// on with it.
  void renew(String build, bool Function() now);

  /// Keeps the browser of an iPhone from the edges of the screen: its own swipe
  /// back shows a picture it took while the app was opening, and leaves it there
  /// for a second or two. screens/back_swipe.dart answers the finger in its place.
  void holdEdges();

  /// Tells [changed] when the phone itself loses its internet or has it again.
  void network(void Function(bool on) changed);

  /// Has the phone fetch these files of the website, for when there is no
  /// internet: what makes a PDF.
  void fetchAhead(Iterable<String> addresses);

  /// Tells the page the language of the app, and gives it the letters the
  /// website's scripts draw a document with.
  Future<void> speak(Language language, List<ByteData> letters);
}

typedef PhoneFacts = ({bool homeScreen, bool secure, bool camera, bool sharing});

/// Why there is no picture.
enum CameraTrouble {
  refused(
    Phrase('The camera is not allowed for this app. Allow it in the phone\'s settings, or type the serial instead.'),
  ),
  none(Phrase('This phone gives the app no camera. Type the serial instead.')),
  busy(Phrase('Another app is using the camera. Close it and try again, or type the serial instead.')),
  failed(Phrase('The camera could not be opened. Try again, or type the serial instead.')),
  reader(Phrase('The barcode reader could not be loaded. Check your internet connection and try again.'));

  const CameraTrouble(this.message);

  final Phrase message;
}

abstract interface class Scanner {
  /// The picture. The camera opens when this is first shown.
  Widget get view;

  /// Null once the picture shows.
  Future<CameraTrouble?> get ready;

  bool get hasTorch;

  /// Whether the light is on now.
  Future<bool> torch(bool on);

  Future<List<Code>> read();

  void close();
}

/// The files there are, by the names web/phone.js and Team Activity know them by.
enum Format {
  pdf('PDF'),
  csv('CSV'),
  xlsx('Excel');

  const Format(this.word);

  /// The same in every language.
  final String word;
}

enum Shared { sent, closed, failed }

abstract interface class PreparedFile {
  String get name;
  bool get canShare;

  /// Opens the phone's share window. Only straight after a tap.
  Future<Shared> share();

  void download();
}
