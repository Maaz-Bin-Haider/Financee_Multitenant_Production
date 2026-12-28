// An iPhone's swipe from the edge of the screen, which goes back. The browser's
// own slides in an old picture of the app, so the app keeps it from the edge
// (Phone.holdEdges) and answers the finger itself, wherever Back would do
// something. That the browser is really kept off is proved on an iPhone.
import 'package:financee_go/language.dart';
import 'package:financee_go/screens/pin.dart' show LockPage;
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import 'fakes.dart';
import 'open.dart';

const iPhone = TargetPlatformVariant({TargetPlatform.iOS});
const others = TargetPlatformVariant({TargetPlatform.android, TargetPlatform.macOS});

/// A finger from the left edge to the right, slow enough to be followed.
Future<TestGesture> finger(WidgetTester tester, {double from = 4, double by = 240, double down = 6}) async {
  final finger = await tester.startGesture(Offset(from, 330));
  for (var i = 0; i < 8; i++) {
    await finger.moveBy(Offset(by / 8, down / 8));
    await tester.pump(const Duration(milliseconds: 20));
  }
  return finger;
}

Future<void> swipe(WidgetTester tester, {double from = 4, double by = 240, double down = 6}) async {
  await (await finger(tester, from: from, by: by, down: down)).up();
  await tester.pumpAndSettle();
}

int chosen(WidgetTester tester) => tester.widget<NavigationBar>(find.byType(NavigationBar)).selectedIndex;

/// Puts a page over the one in front.
Future<void> put(WidgetTester tester, String name, {bool asks = false, VoidCallback? asked}) async {
  final page = Scaffold(
    appBar: AppBar(title: Text(name)),
    body: const SizedBox.expand(),
  );
  Navigator.of(tester.element(find.byType(Scaffold).last)).push(
    MaterialPageRoute<void>(
      builder: (_) => asks
          ? PopScope(
              canPop: false,
              onPopInvokedWithResult: (gone, _) {
                if (!gone) asked!();
              },
              child: page,
            )
          : page,
    ),
  );
  await tester.pumpAndSettle();
}

void main() {
  setUpAll(realLetters);

  /// Whether the app was told to close itself, which leaves the browser's page.
  final closed = <MethodCall>[];
  setUp(() {
    closed.clear();
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger.setMockMethodCallHandler(
      SystemChannels.platform,
      (call) async {
        if (call.method == 'SystemNavigator.pop') closed.add(call);
        return null;
      },
    );
  });

  testWidgets('the browser is kept from the edge', variant: iPhone, (tester) async {
    final (_, phone) = await open(tester, website(all()));
    expect(phone.held, 1);
  });

  testWidgets('a page follows the finger, and one swipe closes one page', variant: iPhone, (tester) async {
    await open(tester, website(all()));
    await tab(tester, 'Reports');
    await put(tester, 'First');
    await put(tester, 'Second');
    final one = await finger(tester);
    expect(tester.getTopLeft(find.text('Second')).dx, greaterThan(180), reason: 'under the finger');
    expect(find.text('First'), findsOneWidget, reason: 'the page before shows, and nothing else');
    await one.up();
    await tester.pumpAndSettle();
    expect((find.text('Second').evaluate().length, find.text('First').evaluate().length), (0, 1));
    await swipe(tester);
    expect(find.text('First'), findsNothing);
    expect(chosen(tester), 3, reason: 'on Reports still');
  });

  testWidgets('a page that was pulled a little, or pushed back, stays', variant: iPhone, (tester) async {
    await open(tester, website(all()));
    await put(tester, 'First');
    final one = await finger(tester, by: 80);
    await tester.pump(const Duration(milliseconds: 300));
    await one.up();
    await tester.pumpAndSettle();
    expect(find.text('First'), findsOneWidget);
    final two = await finger(tester);
    for (var i = 0; i < 8; i++) {
      await two.moveBy(const Offset(-28, 0));
      await tester.pump(const Duration(milliseconds: 20));
    }
    await two.up();
    await tester.pumpAndSettle();
    expect(find.text('First'), findsOneWidget);
  });

  testWidgets('from another tab it leads Home, and from Home nowhere', variant: iPhone, (tester) async {
    await open(tester, website(all()));
    for (final name in ['Reports', 'All']) {
      await tab(tester, name);
      await swipe(tester);
      expect(chosen(tester), 0, reason: name);
    }
    await swipe(tester);
    expect((chosen(tester), closed.length), (0, 0));
    expect(find.text('Sales today'), findsOneWidget);
  });

  testWidgets('it closes the window in front, not the page under it', variant: iPhone, (tester) async {
    await open(tester, website(all()));
    await put(tester, 'First');
    showModalBottomSheet<void>(
      context: tester.element(find.text('First')),
      builder: (_) => const SizedBox(height: 400, width: double.infinity),
    );
    await tester.pumpAndSettle();
    expect(find.byType(BottomSheet), findsOneWidget);
    await swipe(tester);
    expect((find.byType(BottomSheet).evaluate().length, find.text('First').evaluate().length), (0, 1));
    showDialog<void>(
      context: tester.element(find.text('First')),
      builder: (_) => const AlertDialog(title: Text('Sure?')),
    );
    await tester.pumpAndSettle();
    await swipe(tester);
    expect((find.text('Sure?').evaluate().length, find.text('First').evaluate().length), (0, 1));
  });

  testWidgets('a page that asks before it is left asks once, and stays', variant: iPhone, (tester) async {
    await open(tester, website(all()));
    var asked = 0;
    await put(tester, 'Typed', asks: true, asked: () => asked++);
    await swipe(tester);
    expect((asked, find.text('Typed').evaluate().length), (1, 1));
  });

  testWidgets('neither a short one, nor one down the page, nor one from the middle', variant: iPhone, (tester) async {
    await open(tester, website(all()));
    await tab(tester, 'All');
    await swipe(tester, by: 40);
    await swipe(tester, by: 90, down: 200);
    await swipe(tester, from: 120, by: 200);
    await swipe(tester, from: 356, by: -240);
    final first = await finger(tester), second = await tester.startGesture(const Offset(200, 300), pointer: 900);
    await second.up();
    await first.up();
    await tester.pumpAndSettle();
    expect(chosen(tester), 4);
  });

  testWidgets('right to left: from either edge', variant: iPhone, (tester) async {
    await tester.runAsync(() => speak(Language.ur));
    addTearDown(() => speak(Language.en));
    await open(tester, website(all(also: {'language': 'ur'})));
    await put(tester, 'First');
    final one = await finger(tester, from: 356, by: -240);
    expect(tester.getTopRight(find.text('First')).dx, lessThan(180), reason: 'under the finger');
    await one.up();
    await tester.pumpAndSettle();
    expect(find.text('First'), findsNothing);
    await put(tester, 'Second');
    await swipe(tester); // as the phone itself, in English, would have it
    expect(find.text('Second'), findsNothing);
    for (final (from, by) in [(356.0, -240.0), (4.0, 240.0)]) {
      await tab(tester, 'All');
      await swipe(tester, from: from, by: by);
      expect(chosen(tester), 0);
    }
  });

  testWidgets('nothing under the PIN is closed', variant: iPhone, (tester) async {
    final (site, _) = await open(tester, website(all()), vault: FakeVault.of('274961'));
    await site.session.unlock('274961');
    await tester.pumpAndSettle();
    await put(tester, 'First');
    site.session.lock();
    await tester.pumpAndSettle();
    await swipe(tester);
    expect((find.byType(LockPage).evaluate().length, closed.length), (1, 0));
    await site.session.unlock('274961');
    await tester.pumpAndSettle();
    expect(find.text('First'), findsOneWidget);
  });

  testWidgets('another phone keeps its own way back', variant: others, (tester) async {
    final (_, phone) = await open(tester, website(all()));
    expect(phone.held, 0);
    await tab(tester, 'All');
    await swipe(tester);
    expect(chosen(tester), 4);
  });
}
