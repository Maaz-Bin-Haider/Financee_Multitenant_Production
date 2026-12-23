import 'package:financee_go/language.dart';
import 'package:financee_go/phone.dart';
import 'package:financee_go/screens/icons.dart';
import 'package:financee_go/screens/parts.dart';
import 'package:financee_go/serials.dart';
import 'package:flutter/rendering.dart' show RenderParagraph;
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import 'fakes.dart';
import 'open.dart';

ColorScheme colours(WidgetTester tester) => Theme.of(tester.element(find.byType(Scaffold).first)).colorScheme;

/// How far apart two colours are to the eye: small text needs 4.5.
double contrast(Color one, Color other) {
  final [low, high] = [one.computeLuminance(), other.computeLuminance()]..sort();
  return (high + 0.05) / (low + 0.05);
}

void main() {
  setUpAll(realLetters);

  testWidgets('signing in', (tester) async {
    final (site, _) = await open(tester, {
      start: signedOut,
      login: {'status': 'error', 'message': 'Invalid username or password.'},
    });
    await tap(tester, 'Sign in');
    expect(find.text('Please enter both username and password.'), findsOneWidget);
    expect(site.asked.length, 1, reason: 'nothing was sent');

    await tester.enterText(find.byType(TextField).first, 'sara');
    await tester.enterText(find.byType(TextField).last, 'secret');
    await tap(tester, 'Sign in');
    expect(find.text('Invalid username or password.'), findsOneWidget);
    site
      ..answers[login] = {'status': 'success'}
      ..answers[start] = signedIn;
    await tap(tester, 'Sign in');
    expect(find.text('Sample Mobile Traders'), findsWidgets);
    await tab(tester, 'All');
    expect(find.text('Signed in as sara'), findsOneWidget);
  });

  testWidgets('no internet, then internet', (tester) async {
    final (site, _) = await open(tester, {}, offline: true);
    await tap(tester, 'Try again');
    site
      ..offline = false
      ..answers[start] = signedIn;
    await tap(tester, 'Try again');
    expect(find.text('Financee Go'), findsOneWidget);
  });

  testWidgets('each closed door says why, and what can be done', (tester) async {
    final (site, phone) = await open(tester, {
      start: {...signedOut, 'status': 'not_allowed'},
    });
    expect(find.text('The phone app is not switched on for you.'), findsOneWidget);
    expect(find.text('Ask the person who manages your system to switch it on.'), findsOneWidget);
    await tap(tester, 'Open the website');
    expect(phone.opened, ['/home/']);

    site.answers[start] = {...signedOut, 'status': 'no_company'};
    await tap(tester, 'Try again');
    expect(find.text('Your account is not linked to a company yet.'), findsOneWidget);
    expect(find.text('Open the website'), findsNothing, reason: 'it is shut as well');

    site.answers[start] = {...signedOut, 'status': 'blocked', 'company': 'Blue Star Traders', 'message': 'Overdue.'};
    await tap(tester, 'Try again');
    expect(find.text('Blue Star Traders'), findsOneWidget);
    expect(find.textContaining('Overdue.'), findsOneWidget);

    site.answers[logout] = 'signed out';
    site.answers[start] = signedOut;
    await tap(tester, 'Sign out');
    expect(find.text('Sign in'), findsOneWidget);
  });

  testWidgets('a subscription that ends is announced', (tester) async {
    await open(tester, {
      start: {
        ...signedIn,
        'subscription': {'state': 'grace', 'paid_until': '2026-12-21', 'days_left': -2, 'blocked_on': '2026-12-25'},
      },
    });
    expect(find.textContaining('Your subscription ended on 21 December 2026.'), findsOneWidget);
    expect(find.textContaining('Please renew before 25 December 2026'), findsOneWidget);
  });

  testWidgets('typing, pasting and scanning fill one list', (tester) async {
    final (_, phone) = await open(tester, {start: signedIn});
    await phoneCheck(tester);
    await tap(tester, 'Scan serials');
    await tester.enterText(find.byType(TextField), 'SN1001\nSN1002');
    await tap(tester, 'Add');
    expect(find.text('Serials added: 2\nSerials on the list: 2'), findsOneWidget);

    await openScanner(tester);
    await look(tester, phone, [const Code('sn1001')]);
    expect(find.text('Already on the list, left out: 1'), findsOneWidget);
    await look(tester, phone, [const Code('SN1003')], times: 20);
    expect(find.text('SN1003 added.\nSerials on the list: 3'), findsOneWidget);
    await look(tester, phone, [const Code('356789012345678'), const Code('SN1004')], times: 20);
    expect(find.text('Which one is the serial?'), findsOneWidget);
    await tester.ensureVisible(find.text('SN1004'));
    await tester.tap(find.text('SN1004'));
    await tester.pump();
    expect(find.text('SN1004 added.\nSerials on the list: 4'), findsOneWidget);
    await tap(tester, 'Done');
    expect(phone.scanners.single.closed, true);
  });

  testWidgets('a refused camera leaves typing', (tester) async {
    final (_, phone) = await open(tester, {start: signedIn}, phone: FakePhone()..trouble = CameraTrouble.refused);
    await phoneCheck(tester);
    await tap(tester, 'Scan serials');
    await openScanner(tester);
    expect(find.text(CameraTrouble.refused.message.now), findsOneWidget);
    await tap(tester, 'Type instead');
    expect(tester.widget<TextField>(find.byType(TextField)).focusNode!.hasFocus, true);
    expect(phone.scanners.single.closed, true);
  });

  testWidgets('the camera is let go while the app is away', (tester) async {
    final (_, phone) = await open(tester, {start: signedIn});
    await phoneCheck(tester);
    await tap(tester, 'Scan serials');
    await openScanner(tester);
    for (final state in [AppLifecycleState.inactive, AppLifecycleState.hidden]) {
      tester.binding.handleAppLifecycleStateChanged(state);
    }
    await tester.pump();
    expect(phone.scanners.single.closed, true);
    for (final state in [AppLifecycleState.inactive, AppLifecycleState.resumed]) {
      tester.binding.handleAppLifecycleStateChanged(state);
    }
    await tester.pump(const Duration(milliseconds: 200));
    expect((phone.scanners.length, phone.scanners.last.closed), (2, false));
    await tap(tester, 'Done');
  });

  testWidgets('coming back to the front asks whether everything is still so', (tester) async {
    final (site, _) = await open(tester, {start: signedIn});
    await phoneCheck(tester);
    site.answers[start] = {
      ...signedOut,
      'status': 'blocked',
      'company': 'Sample Mobile Traders',
      'message': 'Overdue.',
    };
    for (final state in [
      AppLifecycleState.inactive,
      AppLifecycleState.hidden,
      AppLifecycleState.inactive,
      AppLifecycleState.resumed,
    ]) {
      tester.binding.handleAppLifecycleStateChanged(state);
    }
    await tester.pumpAndSettle();
    expect(find.textContaining('Overdue.'), findsOneWidget);
    expect(find.text('Check this phone'), findsNothing);
  });

  testWidgets('nothing of the last person is there for the next, nor after signing out', (tester) async {
    final (site, _) = await open(tester, {start: signedIn});
    Future<void> fill() async {
      await phoneCheck(tester);
      await tap(tester, 'Scan serials');
      await tester.enterText(find.byType(TextField), 'SN1001');
      await tap(tester, 'Add');
    }

    await fill();
    // Somebody else signed in, on another tab.
    site
      ..token = 'token-of-bilal'
      ..answers[start] = {...signedIn, 'name': 'bilal', 'company': 'Blue Star Traders', 'scope': 'scope-bilal'};
    await site.session.refresh(quietly: true);
    await tester.pumpAndSettle();
    expect(find.text('Sample Mobile Traders'), findsNothing);
    await tab(tester, 'All');
    expect(find.text('Signed in as bilal'), findsOneWidget);
    await phoneCheck(tester);
    expect(find.text('Scan a real box, type a serial, or paste a list.'), findsOneWidget);
    await tester.tap(find.byType(BackButton));
    await tester.pumpAndSettle();

    await fill();
    site.answers
      ..[logout] = 'signed out'
      ..[start] = signedOut;
    await site.session.signOut();
    await tester.pumpAndSettle();
    expect(find.text('Sign in'), findsOneWidget);
    expect(find.text('Serials'), findsNothing);
    expect(
      tester.state<NavigatorState>(find.byType(Navigator)).canPop(),
      false,
      reason: 'the back button finds nothing',
    );
  });

  testWidgets('a window whose place another has taken stops', (tester) async {
    final (_, phone) = await open(tester, {start: signedIn});
    phone.lost!();
    await tester.pumpAndSettle();
    expect(find.text('Sample Mobile Traders'), findsNothing);
    await tap(tester, 'Use it here');
    expect(phone.restarts, 1);
  });

  testWidgets('a newer app on the server is fetched', (tester) async {
    final (site, phone) = await open(tester, {
      start: {...signedIn, 'build': 'b1'},
    }, phone: FakePhone()..build = 'b1');
    expect(phone.renewed, isEmpty);
    site.answers[start] = {...signedIn, 'build': 'b2'};
    await site.session.refresh(quietly: true);
    expect(phone.renewed, ['b2']);
  });

  testWidgets('the sample PDF names the company and goes to the share window', (tester) async {
    final (_, phone) = await open(tester, {start: signedIn});
    await phoneCheck(tester);
    await tap(tester, 'Share a sample PDF');
    expect(phone.documents.single['context'], 'Sample Mobile Traders   ·   Not a real sale   ·   23 December 2026');
    expect(phone.scripts.single.last, '/static/js/report_pdf.js');
    await tap(tester, 'Share PDF');
    expect(find.textContaining('Sent to the app you chose.'), findsOneWidget);
    phone.outcome = Shared.closed;
    await tap(tester, 'Share PDF');
    expect(find.text('Not shared: the window was closed.'), findsOneWidget);
    await tester.tap(find.byTooltip('Download'));
    expect(phone.downloads, 1);
  });

  testWidgets('a phone that cannot share still downloads', (tester) async {
    await open(tester, {start: signedIn}, phone: FakePhone()..canShare = false);
    await phoneCheck(tester);
    await tap(tester, 'Share a sample PDF');
    expect(find.text('Share PDF'), findsNothing);
    expect(find.text('Download'), findsOneWidget);
  });

  testWidgets('a PDF that could not be made is tried again', (tester) async {
    final (_, phone) = await open(tester, {start: signedIn}, phone: FakePhone()..pdfFails = true);
    await phoneCheck(tester);
    await tap(tester, 'Share a sample PDF');
    expect(find.textContaining('could not be made'), findsOneWidget);
    phone.pdfFails = false;
    await tap(tester, 'Try again');
    expect(find.text('Share PDF'), findsOneWidget);
  });

  test('the two arrows that turn with the writing are the pictures they are named after', () {
    expect((signInIcon.codePoint, signOutIcon.codePoint), (Icons.login.codePoint, Icons.logout.codePoint));
  });

  testWidgets('light, dark, or as the phone is; and the phone keeps it', (tester) async {
    addTearDown(tester.platformDispatcher.clearPlatformBrightnessTestValue);
    final (_, phone) = await open(tester, {start: signedIn}, phone: FakePhone()..look = Brightness.dark);
    expect(colours(tester).brightness, Brightness.dark);
    await tab(tester, 'All');
    await tap(tester, 'Light');
    expect((colours(tester).brightness, phone.look), (Brightness.light, Brightness.light));
    await tap(tester, 'Automatic');
    tester.platformDispatcher.platformBrightnessTestValue = Brightness.dark;
    await tester.pumpAndSettle();
    expect((colours(tester).brightness, phone.look), (Brightness.dark, null));
  });

  for (final brightness in Brightness.values) {
    testWidgets('every colour can be read in ${brightness.name}', (tester) async {
      await open(tester, {start: signedIn}, phone: FakePhone()..look = brightness);
      final now = colours(tester), page = Theme.of(tester.element(find.byType(Scaffold).first)).scaffoldBackgroundColor;
      for (final tone in [Tone.good, Tone.bad, Tone.warn]) {
        for (final ground in [now.surface, page, now.surfaceContainerHighest, now.ground(tone)]) {
          expect(contrast(now.ink(tone)!, ground), greaterThan(4.5), reason: '$tone on $ground');
        }
      }
    });
  }

  // Every page there is, in the app's own letters: a page that does not hold
  // its text fails the test by itself.
  for (final one in Language.values) {
    for (final size in [1.0, 2.0]) {
      testWidgets('every page holds in ${one.name}, letters $size times as large', (tester) async {
        await tester.runAsync(() => speak(one));
        addTearDown(() => speak(Language.en));
        tester.platformDispatcher.textScaleFactorTestValue = size;
        addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
        final (site, phone) = await open(tester, {
          start: {
            ...signedIn,
            'language': one.name,
            'subscription': {'state': 'expiring', 'paid_until': '2026-12-25', 'days_left': 2, 'blocked_on': null},
          },
        });
        // Letters set apart fall out of their joined forms.
        final spaced = tester
            .renderObjectList<RenderParagraph>(find.byType(RichText))
            .where((text) => (text.text.style?.letterSpacing ?? 0) != 0);
        expect(spaced.map((text) => text.text.toPlainText()), isEmpty);
        final way = Directionality.of(tester.element(find.byType(Scaffold).first));
        expect(way, one.rtl ? TextDirection.rtl : TextDirection.ltr);
        await phoneCheck(tester);
        await tap(tester, tr('Share a sample PDF'));
        await tap(tester, tr('Share %(file)s', {'file': tr('PDF')}));
        await tester.tap(find.byType(BackButton));
        await tester.pumpAndSettle();
        await tap(tester, tr('Scan serials'));
        await openScanner(tester);
        await look(tester, phone, [for (var i = 0; i < 6; i++) Code('35678901234567$i')]);
        expect(find.text(tr('Which one is the serial?')), findsOneWidget);
        await tester.ensureVisible(find.text(tr('Done')));
        await tester.tap(find.text(tr('Done')));
        await tester.pumpAndSettle();
        for (final status in ['not_allowed', 'no_company', 'inactive', 'blocked', 'signed_out']) {
          site.answers[start] = {
            'status': status,
            'language': one.name,
            'build': '',
            'company': 'Sample Mobile Traders',
            'message': tr('Please renew before %(date)s to keep your access.', {'date': fullDay('2026-12-25')}),
          };
          await site.session.refresh();
          await tester.pumpAndSettle();
        }
        expect(find.text(tr('Sign in')), findsOneWidget);
      });
    }
  }
}
