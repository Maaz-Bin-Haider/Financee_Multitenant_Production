/// The app on a made-up phone, and what a finger does there.
library;

import 'dart:convert';
import 'dart:io';

import 'package:financee_go/api.dart' show Json;
import 'package:financee_go/app.dart';
import 'package:financee_go/figures.dart';
import 'package:financee_go/language.dart';
import 'package:financee_go/screens/places.dart';
import 'package:financee_go/serials.dart';
import 'package:financee_go/unsaved.dart' show Doc;
import 'package:financee_go/vault.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import 'fakes.dart';

/// The app on a small phone, against a made-up website.
Future<(Site, FakePhone)> open(
  WidgetTester tester,
  Map<String, Object?> answers, {
  FakePhone? phone,
  bool offline = false,
  bool settle = true,
  Vault vault = const NoVault(),
}) async {
  tester.view
    ..physicalSize = const Size(360, 640)
    ..devicePixelRatio = 1;
  addTearDown(tester.view.reset);
  final site = Site(answers, vault: vault)..offline = offline;
  phone ??= FakePhone();
  await tester.pumpWidget(PhoneApp(phone: phone, session: site.session..begin()));
  if (settle) await tester.pumpAndSettle();
  return (site, phone);
}

Future<void> tap(WidgetTester tester, String text, {bool first = false, bool last = false}) async {
  final found = find.text(text), at = first ? found.first : (last ? found.last : found);
  await tester.ensureVisible(at);
  await tester.pump(); // a page of slivers moves with its next frame
  await tester.tap(at);
  await tester.pumpAndSettle();
}

/// What a finger moves up and down: the page in front, not a row of choices on it.
final pageMoved = find.byWidgetPredicate((one) => one is Scrollable && one.axisDirection == AxisDirection.down).last;

/// The scanner reads for as long as it is open, so it never settles.
Future<void> openScanner(WidgetTester tester) async {
  await tester.ensureVisible(find.text(tr('Scan with the camera')));
  await tester.tap(find.text(tr('Scan with the camera')));
  await tester.pump();
  await tester.pump(const Duration(seconds: 1));
}

Future<void> look(WidgetTester tester, FakePhone phone, List<Code> codes, {int times = 12}) async {
  phone.scanners.last.inView = codes;
  for (var i = 0; i < times; i++) {
    await tester.pump(const Duration(milliseconds: 100));
  }
}

/// The app's own letters, in place of a test's boxes. Before the first test: a
/// test's clock stands still, and a file asked for in it never comes.
Future<void> realLetters() async {
  TestWidgetsFlutterBinding.ensureInitialized();
  final loader = FontLoader('Roboto');
  for (final weight in ['400Regular', '600SemiBold']) {
    loader.addFont(Future.value(File('assets/fonts/Inter_$weight.ttf').readAsBytesSync().buffer.asByteData()));
  }
  await loader.load();
  await loadAllLetters();
}

/// One of the pages of the bar at the bottom.
Future<void> tab(WidgetTester tester, String name) async {
  await tester.tap(find.descendant(of: find.byType(NavigationBar), matching: find.text(tr(name))));
  await tester.pumpAndSettle();
}

Future<void> phoneCheck(WidgetTester tester) async {
  await tab(tester, 'All');
  await tap(tester, tr('Check this phone'));
}

Future<void> back(WidgetTester tester) async {
  await tester.tap(find.byType(BackButton).last);
  await tester.pumpAndSettle();
}

/// Scrolls the page in front until that is on it.
Future<void> seek(WidgetTester tester, Finder wanted) async {
  await tester.scrollUntilVisible(
    wanted,
    300,
    scrollable: find.byWidgetPredicate((one) => one is Scrollable && one.axisDirection == AxisDirection.down).first,
  );
  await tester.pumpAndSettle();
}

final Json websiteCases = jsonDecode(File('test/website_cases.json').readAsStringSync()) as Json;

/// The made-up shop whose figures the website's own script worked out as well
/// (tool/website_cases.js).
final Json busyShop = (websiteCases['books'] as List).first as Json;

/// Every right there is on the pages of this app.
final everyRight = {
  'use_mobile_app',
  for (final part in Part.values) ...part.rights,
  for (final making in Making.values) making.right,
  'can_close_period',
  for (final doc in Doc.values) ...[doc.rights.add, ?doc.rights.change, ?doc.rights.delete],
};

/// Someone who may do everything, in a company that has every part, on the day
/// of [busyShop].
Json all({Set<String> without = const {}, Set<String> off = const {}, Map<String, Object?> also = const {}}) => {
  ...signedIn,
  'today': busyShop['today'],
  'currency': {'code': busyShop['currency'], 'decimals': 2},
  'features': {
    for (final key in ['dashboard', for (final part in Part.values) part.feature, 'pdf_export.reports', 'spotlight'])
      key: !off.contains(key),
  },
  'pages': {
    for (final key in [for (final place in Place.values) place.key, 'add_party', 'add_item']) key: '/website/$key/',
  },
  'rights': [...everyRight.difference(without)],
  ...also,
};

/// What the website answers [person], figure by figure.
Map<String, Object?> website(Json person, {Json? book}) => {
  start: person,
  for (final MapEntry(:key, :value) in ((book ?? busyShop)['answers'] as Json).entries) '/home/api/$key': value,
  '/home/api/dash/sales/today/': {'sales_today': '125360.40', 'profit_today': '8560.35', 'invoice_count': 3},
  '/home/api/parties/': [
    for (final kind in ['Customer', 'Customer', 'Vendor', 'Both', 'Expense']) {'party_name': kind, 'party_type': kind},
  ],
  '/activity/record/': {'status': 'success'},
};
