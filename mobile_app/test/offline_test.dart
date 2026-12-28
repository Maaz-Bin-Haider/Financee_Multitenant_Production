// A phone with a PIN: what opens it, what it keeps and for whom, what is shown
// without internet, and that nothing is saved then (MOBILE_APP_PLAN.md, 13).

import 'dart:async';
import 'dart:convert';

import 'package:financee_go/api.dart';
import 'package:financee_go/language.dart';
import 'package:financee_go/screens/pin.dart';
import 'package:financee_go/screens/places.dart';
import 'package:financee_go/screens/tiles.dart' show OldLine;
import 'package:financee_go/session.dart';
import 'package:financee_go/shelf.dart';
import 'package:financee_go/vault.dart' show Faced;
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:intl/date_symbol_data_local.dart';
import 'package:material_ui/material_ui.dart';

import 'book_shop.dart';
import 'fakes.dart';
import 'figure_shop.dart' show screen;
import 'home_test.dart' show tiles;
import 'open.dart';
import 'sale_shop.dart' hide save, settle, history;

const pinAt = '/mobile/api/pin/', openAt = '/mobile/api/pin/open/', forgetAt = '/mobile/api/pin/forget/';
const aheadAt = '/mobile/api/ahead/', ledgerAt = '/accountsReports/detailed-ledger2/', cashAt = '/home/api/cash/';
const good = '274961', bad = '111112';

String inDays(int days) => DateTime.now().add(Duration(days: days)).toIso8601String();

/// Signed in, on a phone that may keep what it sees for a week.
Json may([Map<String, Object?> also = const {}]) => {...signedIn, 'pin': true, 'offline_until': inDays(7), ...also};

Map<String, Object?> site([Map<String, Object?> also = const {}]) => {
  start: may(),
  cashAt: {'cash_balance': '1250.00'},
  forgetAt: {'status': 'success'},
  logout: 'signed out',
  aheadAt: {'status': 'busy'},
  ...also,
};

/// A phone with a PIN that has seen the site, and was closed.
Future<FakeVault> seen(Map<String, Object?> answers, [List<Reading> asks = const []]) async {
  final vault = FakeVault.of(good), session = Site(answers, vault: vault).session;
  await session.begin();
  expect(await session.unlock(good), null);
  await session.refresh(quietly: true);
  for (final one in asks) {
    await session.ask(one.path, query: one.query, send: one.send);
  }
  await pumpEventQueue();
  vault.lock();
  return vault;
}

void main() {
  group('the PIN', () {
    test('is asked for before anything, and the server hears nothing until then', () async {
      final phone = Site(site(), vault: FakeVault.of(good), last: Language.ur);
      await phone.session.begin();
      expect((phone.session.locked, phone.session.door?.name, phone.session.stage is Opening), (true, 'sara', true));
      expect(phone.asked, isEmpty);
      expect(phone.spoken, [Language.ur]);
    });

    test('opens the app, and what was seen is there at once', () async {
      final vault = await seen(site(), [reading(cashAt)]);
      final late = Completer<Object?>();
      final phone = Site(site({start: (_) => late.future}), vault: vault);
      await phone.session.begin();
      expect(await phone.session.unlock(good), null);
      expect((phone.session.locked, phone.session.stage is SignedIn), (false, true));
      late.complete(may({'company': 'Sample Mobile Traders'}));
      await pumpEventQueue();
      expect(phone.session.stage, isA<SignedIn>());
    });

    test('that is wrong says how many tries are left, and the fifth asks for the password', () async {
      final vault = await seen(site(), [reading(cashAt)]);
      final phone = Site(site(), vault: vault);
      await phone.session.begin();
      expect(await phone.session.unlock(bad), 'Wrong PIN. Tries left: 4');
      expect((phone.session.locked, phone.asked.length), (true, 0));
      for (var n = 0; n < 3; n++) {
        await phone.session.unlock(bad);
      }
      phone.answers[start] = signedOut;
      expect(await phone.session.unlock(bad), null);
      expect((phone.session.stage as SignedOut).message, startsWith('Too many wrong tries'));
      expect((vault.whose, vault.kept.length, vault.leaving), (null, 0, false));
      // The sign-in itself is ended too: closing the app does not bring it back.
      expect([for (final one in phone.asked) one.url.path], [forgetAt, logout, start]);
    });

    test('that was given up without internet ends the sign-in once there is some', () async {
      final vault = await seen(site(), [reading(cashAt)]);
      final phone = Site(site(), vault: vault)..offline = true;
      await phone.session.begin();
      await phone.session.leave();
      expect((phone.session.stage is Stopped, vault.leaving, vault.kept.length), (true, true, 0));
      final next = Site(site(), vault: vault);
      next.answers[logout] = (_) {
        next.answers[start] = signedOut;
        return 'signed out';
      };
      await next.session.begin();
      expect((next.session.stage is SignedOut, next.session.locked, vault.leaving), (true, false, false));
    });

    test('signs in again where the sign-in has ended, and what was asked meanwhile is asked again', () async {
      final vault = await seen(site(), [reading(cashAt)]);
      var inside = false;
      final phone = Site(
        site({
          start: (_) => inside ? may({'scope': 'scope-2'}) : signedOut,
          cashAt: (http.Request asked) => asked.headers['X-Financee-Go'] == 'scope-2' ? {'cash_balance': '99.00'} : 401,
          openAt: (http.Request asked) {
            inside = (jsonDecode(asked.body) as Json)['pin'] == good;
            return {'status': 'success'};
          },
        }),
        vault: vault,
      );
      await phone.session.begin();
      await phone.session.unlock(good);
      final answer = await phone.session.ask(cashAt);
      expect((answer.body['cash_balance'], phone.session.locked), ('99.00', false));
      expect(phone.askedFor(openAt).length, 1);
    });

    test('that the server no longer knows asks for the password, and nothing stays', () async {
      for (final told in ['forgotten', 'wrong']) {
        final vault = await seen(site(), [reading(cashAt)]);
        final phone = Site(
          site({
            start: signedOut,
            openAt: {'status': told, 'left': 3},
          }),
          vault: vault,
        );
        await phone.session.begin();
        await phone.session.unlock(good);
        await pumpEventQueue();
        expect((phone.session.stage as SignedOut).message, startsWith('Your PIN is no longer valid'), reason: told);
        expect((vault.whose, vault.kept.length), (null, 0), reason: told);
      }
    });

    test('still opens the app when the browser has cleared the phone', () async {
      final vault = FakeVault();
      final phone = Site(
        site({
          openAt: {'status': 'wrong', 'left': 4},
        }),
        vault: vault,
      );
      await phone.session.begin();
      expect(phone.session.locked, true);
      expect(await phone.session.unlock(bad), 'Wrong PIN. Tries left: 4');
      expect(phone.session.locked, true);
      phone.answers[openAt] = {'status': 'success'};
      expect(await phone.session.unlock(good), null);
      expect((phone.session.locked, vault.pin, vault.kept.isNotEmpty), (false, good, true));
    });

    test('a check that ends after the app was left does not open the lock', () async {
      final vault = await seen(site(), [reading(cashAt)]);
      final late = Completer<Object?>();
      final phone = Site(site({start: (_) => late.future}), vault: vault);
      await phone.session.begin();
      await phone.session.unlock(good);
      phone.session.lock();
      late.complete(may());
      await pumpEventQueue();
      expect((phone.session.locked, phone.session.shelf.open), (true, false));
      expect(await phone.session.unlock(bad), 'Wrong PIN. Tries left: 4');
    });

    test('that is still being looked at when the app is left opens nothing', () async {
      // Nothing is kept on this phone yet, so the server is asked first.
      final late = Completer<Object?>(), vault = FakeVault.of(good);
      final phone = Site(site({start: (_) => late.future}), vault: vault);
      await phone.session.begin();
      final typed = phone.session.unlock(good);
      await pumpEventQueue();
      phone.session.lock();
      late.complete(may());
      expect(await typed, null);
      expect((phone.session.locked, vault.isOpen, phone.session.shelf.open), (true, false, false));
      expect(await phone.session.unlock(good), null);
      expect(phone.session.locked, false);
    });

    test('is looked at by the server alone where the phone is full', () async {
      final vault = await seen(site(), [reading(cashAt)]);
      vault.broken = true;
      final phone = Site(
        site({
          openAt: (http.Request asked) =>
              (jsonDecode(asked.body) as Json)['pin'] == good ? {'status': 'success'} : {'status': 'wrong', 'left': 3},
        }),
        vault: vault,
      )..offline = true;
      await phone.session.begin();
      expect(await phone.session.unlock(good), NoAnswer.message, reason: 'never opened without being counted');
      phone.offline = false;
      expect(await phone.session.unlock(bad), 'Wrong PIN. Tries left: 3');
      expect(phone.session.locked, true);
      expect(await phone.session.unlock(good), null);
      expect((phone.session.locked, phone.session.stage is SignedIn), (false, true));
      phone.session.lock();
      vault.broken = false;
      final before = phone.askedFor(openAt).length;
      expect(await phone.session.unlock(good), null);
      expect(phone.askedFor(openAt).length, before, reason: 'the phone looks at it itself again');
    });

    test('that signed them in keeps the page, also when the next answer does not come', () async {
      final vault = await seen(site(), [reading(cashAt)]);
      late final Site phone;
      var inside = false;
      phone = Site(
        site({
          start: (_) => inside ? may({'scope': 'scope-2'}) : signedOut,
          openAt: (_) {
            inside = phone.offline = true;
            phone.token = 'token-2'; // the website gives a new one to whoever signs in
            return {'status': 'success'};
          },
        }),
        vault: vault,
      );
      await phone.session.begin();
      await phone.session.unlock(good);
      await pumpEventQueue();
      expect((phone.session.stage is SignedIn, phone.session.cut.value), (true, true));
      final stages = <Stage>[];
      phone.session.addListener(() => stages.add(phone.session.stage));
      phone.offline = false;
      await phone.session.refresh(quietly: true);
      expect(stages.where((one) => one is! SignedIn), isEmpty);
      expect((phone.session.stage as SignedIn).scope, 'scope-2');
    });

    test('is asked for once when another language is chosen', () async {
      var spoken = 'en';
      final answers = site({
        start: (_) => may({'language': spoken}),
        '/settings/': (_) {
          spoken = 'hi';
          return {'status': 'success'};
        },
      });
      final vault = FakeVault.of(good), first = Site(answers, vault: vault);
      await first.session.begin();
      await first.session.unlock(good);
      await pumpEventQueue();
      expect(await first.session.choose(Language.hi), null);
      expect(first.restarts, 1);
      final next = Site(answers, vault: vault, last: Language.hi);
      await next.session.begin();
      await next.session.unlock(good);
      await pumpEventQueue();
      expect((next.restarts, next.session.locked, next.session.stage is SignedIn), (0, false, true));
    });

    test('is not given up while the server has not heard of it', () async {
      const renewed = Told({}, code: 502);
      final vault = await seen(site(), [reading(cashAt)]);
      final phone = Site(site({logout: renewed}), vault: vault);
      await phone.session.begin();
      await phone.session.leave();
      expect((phone.session.stage is Stopped, vault.leaving), (true, true), reason: 'the sign-in is still there');
      phone.answers[logout] = (_) {
        phone.answers[start] = signedOut;
        return 'signed out';
      };
      await phone.session.refresh();
      expect((phone.session.stage is SignedOut, vault.leaving), (true, false));

      final kept = await seen(site(), [reading(cashAt)]), other = Site(site({forgetAt: renewed}), vault: kept);
      await other.session.begin();
      await other.session.unlock(good);
      expect(await other.session.removePin(), startsWith('Something went wrong'));
      expect(await other.session.signOut(), startsWith('Something went wrong'));
      expect((other.session.door?.name, kept.whose?.name, other.askedFor(logout).length), ('sara', 'sara', 0));
    });

    test('is set with the password where the server wants it, and is told what is wrong', () async {
      final vault = FakeVault();
      final phone = Site(
        site({
          start: {...may(), 'pin': false},
          pinAt: {'status': 'password', 'message': 'Once more.'},
        }),
        vault: vault,
      );
      await phone.session.begin();
      expect(phone.session.offersPin, true);
      expect(await phone.session.setPin(good), (done: false, password: true, said: ''));
      expect((await phone.session.setPin(good, password: 'x')).said, 'This password is not right.');
      phone.answers[pinAt] = {'status': 'easy', 'message': 'Too easy.'};
      expect(await phone.session.setPin('123456'), (done: false, password: false, said: 'Too easy.'));
      expect((vault.whose, phone.session.door), (null, null));
      phone.answers[pinAt] = {'status': 'success'};
      expect((await phone.session.setPin(good, password: 'right')).done, true);
      expect(jsonDecode(phone.askedFor(pinAt).last.body), {'pin': good, 'password': 'right'});
      expect(
        (phone.session.door?.owner, phone.session.offersPin, phone.session.shelf.open),
        ('owner-sara', false, true),
      );
    });

    test('is not left at the server by a browser that keeps nothing', () async {
      final phone = Site(
        site({
          pinAt: {'status': 'success'},
          start: signedIn,
        }),
        vault: FakeVault()..keepsNothing = true,
      );
      await phone.session.begin();
      final told = await phone.session.setPin(good);
      expect((told.done, told.said.isNotEmpty, phone.askedFor(forgetAt).length), (false, true, 1));
    });

    test('goes with a sign-out, and when it is removed', () async {
      for (final way in [(Session one) => one.signOut(), (Session one) => one.removePin()]) {
        final vault = await seen(site(), [reading(cashAt)]);
        final phone = Site(site(), vault: vault);
        await phone.session.begin();
        await phone.session.unlock(good);
        await pumpEventQueue();
        phone.answers[logout] = (_) {
          phone.answers[start] = signedOut;
          return 'signed out';
        };
        expect(await way(phone.session), null);
        expect((vault.whose, vault.kept.length, phone.askedFor(forgetAt).length), (null, 0, 1));
      }
    });
  });

  group('what is kept', () {
    test('is shown first, and then what the server says', () async {
      final vault = await seen(site(), [reading(cashAt)]);
      final phone = Site(
        site({
          cashAt: {'cash_balance': '7.00'},
        }),
        vault: vault,
      );
      await phone.session.begin();
      await phone.session.unlock(good);
      final early = <Object?>[];
      final now = await phone.session.ask(
        cashAt,
        early: (kept) => early.add((kept.body['cash_balance'], kept.at != null)),
      );
      expect((early.length, early.single, now.body['cash_balance'], now.at), (1, ('1250.00', true), '7.00', null));
      phone.offline = true;
      final then = await phone.session.ask(cashAt);
      expect((then.body['cash_balance'], then.at != null, phone.session.cut.value), ('7.00', true, true));
      phone.offline = false;
      await phone.session.ask(cashAt);
      expect(phone.session.cut.value, false);
    });

    test('opens the app without internet, for as long as the server allowed', () async {
      for (final (until, opens) in [(inDays(3), true), (inDays(-1), false), (null, false)]) {
        final vault = await seen(site(), [reading(cashAt)]);
        final kept = (jsonDecode(vault.kept['start']!) as Json)['body'] as Json;
        vault.kept['start'] = jsonEncode({
          'body': {...kept, 'offline_until': until},
        });
        final phone = Site(site(), vault: vault)..offline = true;
        await phone.session.begin();
        final said = await phone.session.unlock(good);
        expect(
          (said == null, phone.session.locked, phone.session.stage is SignedIn),
          (opens, !opens, opens),
          reason: '$until',
        );
      }
    });

    test('is not opened by turning back the phone\'s clock', () async {
      final vault = await seen(site(), [reading(cashAt)]);
      vault.kept['seen'] = '${DateTime.now().add(const Duration(days: 3)).millisecondsSinceEpoch}';
      final phone = Site(site(), vault: vault)..offline = true;
      await phone.session.begin();
      expect((await phone.session.unlock(good) != null, phone.session.locked), (true, true));
    });

    test('goes when their rights, company or switches are others', () async {
      for (final (now, stays) in [
        ({'scope': 'scope-2', 'today': '2026-12-24', 'build': 'b2'}, true),
        ({'rights': <String>[]}, false),
        ({'company': 'Another name'}, false),
        ({'read_only': true}, false),
        ({'features': <String, Object?>{}}, false),
      ]) {
        final vault = await seen(site(), [reading(cashAt)]);
        final phone = Site(site({start: may(now)}), vault: vault);
        await phone.session.begin();
        await phone.session.unlock(good);
        await phone.session.refresh(quietly: true);
        expect(vault.kept.keys.any((name) => name.contains(cashAt)), stays, reason: '$now');
      }
    });

    test('goes when they may no longer use the app, and when somebody else signs in', () async {
      for (final now in [
        {...signedOut, 'status': 'not_allowed'},
        {...signedOut, 'status': 'blocked'},
        may({'owner': 'owner-bilal', 'name': 'bilal'}),
      ]) {
        final vault = await seen(site(), [reading(cashAt)]);
        final phone = Site(site({start: now}), vault: vault);
        await phone.session.begin();
        await phone.session.unlock(good);
        await phone.session.refresh(quietly: true);
        expect(vault.kept, isEmpty, reason: '${now['status']}');
        expect(vault.whose == null, now['owner'] != null, reason: 'the PIN of another opens nothing of theirs');
      }
    });

    test('is dropped once it is refused', () async {
      final vault = await seen(site(), [reading(cashAt)]);
      final phone = Site(site({cashAt: 403}), vault: vault);
      await phone.session.begin();
      await phone.session.unlock(good);
      await phone.session.ask(cashAt);
      await pumpEventQueue();
      expect(vault.kept.keys.where((name) => name.contains(cashAt)), isEmpty);
    });

    test('outlasts a server that is in trouble or was asked too often', () async {
      for (final code in [429, 500, 502]) {
        final vault = await seen(site(), [reading(cashAt)]);
        final phone = Site(
          site({
            cashAt: Told({'status': 'error'}, code: code),
          }),
          vault: vault,
        );
        await phone.session.begin();
        await phone.session.unlock(good);
        for (var n = 0; n < 2; n++) {
          final answer = await phone.session.ask(cashAt);
          expect((answer.body['cash_balance'], answer.at != null), ('1250.00', true), reason: '$code, time $n');
        }
      }
    });

    test('is never a search, a save or a file, and nothing at all without a PIN', () async {
      const search = '/spotlight/search/', saving = '/sale/sales/';
      final vault = await seen(
        site({
          search: {'status': 'success'},
          saving: {'status': 'success'},
        }),
        [
          reading(search, query: {'q': 'noor'}),
          reading(saving, send: {'action': 'submit'}),
        ],
      );
      expect(vault.kept.keys, unorderedEquals(['start', 'seen']));
      final plain = Site(site({start: signedIn}));
      await plain.session.begin();
      await plain.session.ask(cashAt);
      plain.offline = true;
      await expectLater(plain.session.ask(cashAt), throwsA(isA<NoAnswer>()));
    });
  });

  group('a ledger', () {
    Json line(String day, int journal, String debit, String credit, String balance) => {
      'entry_date': day, 'journal_id': journal, 'description': 'Entry $journal', 'party_name': 'AL NOOR', //
      'account_type': 'Accounts Receivable', 'debit': debit, 'credit': credit, 'running_balance': balance,
      'invoice_details': null, 'created_by': 'sara',
    };
    final whole = [
      line('2026-10-02', 1, '900.00', '0.00', '900.00'),
      line('2026-11-05', 2, '0.00', '1000.50', '-100.50'),
      line('2026-12-01', 3, '350.50', '0.00', '250.00'),
      line('2026-12-20', 4, '10.00', '0.00', '260.00'),
    ];

    Future<Site> phone() async {
      final vault = await seen(site({ledgerAt: whole}), [wholeLedger('AL NOOR', details: true)]);
      final phone = Site(site(), vault: vault)..offline = true;
      await phone.session.begin();
      await phone.session.unlock(good);
      return phone;
    }

    Future<List<Json>> asked(Site phone, String path, String from, String to) async => [
      for (final row
          in (await phone.session.ask(path, send: {'party_name': 'AL NOOR', 'from_date': from, 'to_date': to})).json!
              as List)
        row as Json,
    ];

    test('of any days is there once the whole of it is, behind the balance before it', () async {
      final site = await phone();
      final rows = await asked(site, ledgerAt, '2026-12-01', '2026-12-10');
      expect([for (final row in rows) row['journal_id']], [null, 3]);
      expect(rows.first, {
        ...line('2026-12-01', 0, '0.00', '100.50', '-100.50'),
        'journal_id': null, 'description': 'Opening Balance', 'account_type': null, 'created_by': null, //
      });
      expect(
        [for (final row in await asked(site, ledgerAt, '2000-01-01', '2026-12-23')) row['journal_id']],
        [1, 2, 3, 4],
      );
      expect(await asked(site, ledgerAt, '2026-09-01', '2026-09-30'), isEmpty);
      final short = await asked(site, '/accountsReports/detailed-ledger/', '2026-11-01', '2026-11-30');
      expect((short.length, short.any((row) => row.containsKey('invoice_details'))), (2, false));
    });

    test('of a party that was never fetched is not made up', () async {
      final site = await phone();
      await expectLater(
        site.session.ask(ledgerAt, send: {'party_name': 'FALCON', 'from_date': '2026-12-01', 'to_date': '2026-12-10'}),
        throwsA(isA<NoAnswer>()),
      );
    });
  });

  test('a report up to today is the same question tomorrow, and a figure of today alone is not', () async {
    final to = reading('/sales-reports/api/summary/', query: {'from': '2026-12-01', 'to': '2026-12-23'});
    final day = reading('/sales-reports/api/summary/', query: {'from': '2026-12-23', 'to': '2026-12-23'});
    final home = reading('/home/api/dash/sales/chart/', query: {'from': '2026-12-01', 'to': '2026-12-23'});
    final vault = await seen(
      site({
        for (final one in [to, home]) one.path: {'n': 1},
      }),
      [to, day, home],
    );
    final phone = Site(
      site({
        start: may({'today': '2026-12-24'}),
      }),
      vault: vault,
    );
    await phone.session.begin();
    await phone.session.unlock(good);
    await phone.session.refresh(quietly: true);
    Future<bool> there(Reading one) async =>
        await phone.session.shelf.find(
          reading(
            one.path,
            query: one.query!.map((key, day) => MapEntry(key, day == '2026-12-23' ? '2026-12-24' : day)),
          ),
        ) !=
        null;
    expect((await there(to), await there(day), await there(home)), (true, false, false));
  });

  test('a time of another day names the day', () async {
    await initializeDateFormatting('en');
    final now = DateTime.now();
    expect(OldLine.when(now), matches(r'^\d\d:\d\d$'));
    expect(OldLine.when(now.subtract(const Duration(days: 2))), matches(r'^\d+ \w+ \d{4}, \d\d:\d\d$'));
  });

  // ── On the screen ──────────────────────────────────────────────

  Future<void> type(WidgetTester tester, String pin) async {
    for (final digit in pin.split('')) {
      await tester.tap(find.descendant(of: find.byType(PinPad), matching: find.text(digit)));
      await tester.pump(const Duration(milliseconds: 30));
    }
    await tester.pumpAndSettle();
  }

  Json person([Map<String, Object?> also = const {}]) => all(also: {'pin': true, 'offline_until': inDays(7), ...also});

  Map<String, Object?> shopFor(Json who) => {...site(website(who)), start: who};

  testWidgets('the lock hides everything, and the PIN opens it by finger or by keys', (tester) async {
    await open(tester, shopFor(person()), vault: FakeVault.of(good));
    expect(find.text('Enter your PIN'), findsOneWidget);
    expect(find.text('Sample Mobile Traders'), findsNothing);
    // The dots stand in the middle, over the 2, the 5, the 8 and the 0.
    final dots = find.descendant(of: find.byType(PinPad), matching: find.byType(AnimatedContainer));
    final middle = (tester.getCenter(dots.first).dx + tester.getCenter(dots.last).dx) / 2;
    expect(middle, moreOrLessEquals(tester.getCenter(find.text('2')).dx, epsilon: .5));
    await type(tester, bad);
    expect(find.text('Wrong PIN. Tries left: 4'), findsOneWidget);
    await type(tester, good);
    expect(find.byType(LockPage), findsNothing);
    expect(find.text('Sample Mobile Traders'), findsOneWidget);

    await tester.pumpWidget(const SizedBox());
    await open(tester, shopFor(person()), vault: FakeVault.of(good));
    for (final key in [
      LogicalKeyboardKey.digit2, LogicalKeyboardKey.digit7, LogicalKeyboardKey.digit4, //
      LogicalKeyboardKey.digit9, LogicalKeyboardKey.digit6, LogicalKeyboardKey.digit1,
    ]) {
      await tester.sendKeyEvent(key);
    }
    await tester.pumpAndSettle();
    expect(find.byType(LockPage), findsNothing);
  });

  testWidgets('after five minutes away the PIN is asked for, and the page is still there', (tester) async {
    final (phone, _) = await open(tester, shopFor(person()), vault: FakeVault.of(good));
    await type(tester, good);
    await tester.tap(find.text('All').last);
    await tester.pumpAndSettle();
    await tap(tester, 'Check this phone');
    final states = tester.binding;
    void go(List<AppLifecycleState> through) => through.forEach(states.handleAppLifecycleStateChanged);
    go([AppLifecycleState.inactive, AppLifecycleState.hidden]);
    await tester.pump(const Duration(minutes: 4));
    go([AppLifecycleState.inactive, AppLifecycleState.resumed]);
    await tester.pumpAndSettle();
    expect(phone.session.locked, false);
    go([AppLifecycleState.inactive, AppLifecycleState.hidden]);
    await tester.pump(const Duration(minutes: 5, seconds: 1));
    go([AppLifecycleState.inactive, AppLifecycleState.resumed]);
    await tester.pumpAndSettle();
    expect(find.text('Enter your PIN'), findsOneWidget);
    expect(find.text('Check this phone'), findsNothing);
    // The phone's back button does not close the page under it.
    await states.handlePopRoute();
    await tester.pumpAndSettle();
    await type(tester, good);
    expect(find.text('Check this phone'), findsOneWidget);
  });

  testWidgets('a PIN is offered, given and used', (tester) async {
    final vault = FakeVault();
    final (phone, _) = await open(tester, {
      ...shopFor(person({'pin': false})),
      pinAt: {'status': 'success'},
    }, vault: vault);
    expect(find.text('Open the app with a PIN'), findsOneWidget);
    await tap(tester, 'Set up a PIN');
    await type(tester, good);
    await type(tester, bad);
    expect(find.textContaining('The two were not the same'), findsOneWidget);
    await type(tester, good);
    await type(tester, good);
    expect((vault.pin, phone.session.door?.name), (good, 'sara'));
    expect(find.textContaining('Your PIN is set'), findsOneWidget);
    expect(find.text('Open the app with a PIN'), findsNothing);
  });

  testWidgets('an offer that is not wanted goes, until the password is given again', (tester) async {
    final vault = FakeVault();
    await open(tester, shopFor(person({'pin': false})), vault: vault);
    await tap(tester, 'Not now');
    expect(find.text('Open the app with a PIN'), findsNothing);
    expect(vault.declined, true);
  });

  testWidgets('without internet the figures stay, say from when they are, and come anew with it', (tester) async {
    final answers = shopFor(person());
    final vault = FakeVault.of(good);
    final (first, _) = await open(tester, answers, vault: vault);
    await type(tester, good);
    expect(first.session.shelf.open, true);
    vault.lock();
    await tester.pumpWidget(const SizedBox());

    final (phone, _) = await open(tester, answers, vault: vault, offline: true);
    await type(tester, good);
    expect(find.text('No internet. You can look, but nothing can be saved.'), findsOneWidget);
    expect(find.bySemanticsLabel('No internet. You can look, but nothing can be saved.'), findsOneWidget);
    // The card on top says for all figures from when they are; the lists below, each for itself.
    expect(find.textContaining(RegExp(r'^Updated \d\d:\d\d$')), findsOneWidget);
    expect(tiles(tester)['Sales today']!.last, isNot(contains('not updated')));
    expect(find.textContaining(', not updated', skipOffstage: false), findsWidgets);
    phone.offline = false;
    await tester.pump(const Duration(seconds: 16));
    await tester.pumpAndSettle();
    expect(find.text('No internet. You can look, but nothing can be saved.'), findsNothing);
    expect(find.textContaining(', not updated'), findsNothing);
  });

  testWidgets('without internet nothing is sent to be saved, and what was entered stays', (tester) async {
    final (phone, made) = await open(tester, shop());
    await fill(tester);
    made.networked!(false);
    phone.offline = true;
    await tester.pumpAndSettle();
    await tap(tester, 'Save Sale');
    expect(find.textContaining('No internet: nothing was saved'), findsOneWidget);
    expect(phone.askedFor('/sale/sales/'), isEmpty);
    expect(find.text('PHONE X'), findsWidgets);
    phone.offline = false;
    await tap(tester, 'Save Sale');
    expect(phone.askedFor('/sale/sales/').length, 1);
  });

  testWidgets(
    'an answer that takes too long is not taken for a lack of internet, and is not asked for again and again',
    (tester) async {
      final phone = Site(site({'/slow/': (_) => Completer<Object?>().future}), vault: FakeVault.of(good));
      await phone.session.begin();
      await phone.session.unlock(good);
      final cuts = <bool>[];
      phone.session.cut.addListener(() => cuts.add(phone.session.cut.value));
      Object? said;
      Future<void> slow() async {
        try {
          await phone.session.ask('/slow/');
        } on NoAnswer catch (none) {
          said = none;
        }
      }

      slow().ignore();
      final before = phone.askedFor(start).length;
      await tester.pump(const Duration(seconds: 31));
      await tester.pump();
      expect((said as NoAnswer).late, true);
      expect(phone.askedFor(start).length, before + 1);
      expect(cuts, isEmpty);

      // But when the short question gets no answer either, there is none.
      slow().ignore();
      phone.offline = true;
      await tester.pump(const Duration(seconds: 31));
      await tester.pump();
      expect(phone.session.cut.value, true);
    },
  );

  testWidgets('all is fetched ahead, and the next time only what has changed', (tester) async {
    final asked = <String>[];
    var trouble = 'FALCON'; // the server cannot make their ledger just now
    Object? answerTo(Map<String, Object?> answers, Json ask) {
      final path = Uri.parse(ask['path'] as String).path;
      asked.add('$path ${ask['send'] ?? ''}');
      return switch (answers[path]) {
        Told(:final body) => body,
        final Object? Function(http.Request) _ => null,
        final other => other,
      };
    }

    final answers = shopFor(person());
    answers.addAll({
      screen('ledger2'): {
        'status': 'success',
        'parties': ['AL NOOR', 'FALCON'],
      },
      ledgerAt: ledgerRows,
      '/accountsReports/trial-balance/': {
        'rows': [
          {'party_name': 'AL NOOR', 'balance': '10.00'},
          {'party_name': 'FALCON', 'balance': '0.00'},
        ],
      },
      aheadAt: (http.Request request) => {
        'status': 'success',
        'answers': [
          for (final ask in (jsonDecode(request.body) as Json)['asks'] as List)
            switch (answerTo(answers, ask as Json)) {
              _ when (ask['send'] as Json?)?['party_name'] == trouble => {'code': 500},
              final json? => {'code': 200, 'json': json},
              null => {'code': 404},
            },
        ],
      },
    });
    final vault = FakeVault.of(good);
    final (phone, made) = await open(tester, answers, vault: vault);
    await type(tester, good);
    await tester.pump(const Duration(seconds: 4));
    for (var n = 0; n < 200; n++) {
      await tester.pump(const Duration(milliseconds: 260));
    }
    List<String> ledgers() => [
      for (final one in asked)
        if (one.startsWith(ledgerAt)) one,
    ];
    expect(ledgers().length, 2);
    expect(ledgers().first, contains('AL NOOR'), reason: 'who owes comes first');
    expect(made.fetched, isNotEmpty);

    // What did not come the first time does the next, and only that.
    Future<void> next() async {
      asked.clear();
      await tester.pump(const Duration(minutes: 15));
      for (var n = 0; n < 200; n++) {
        await tester.pump(const Duration(milliseconds: 260));
      }
    }

    trouble = '';
    await next();
    expect(ledgers().single, contains('FALCON'));
    await next();
    expect(ledgers(), isEmpty);
    answers['/accountsReports/trial-balance/'] = {
      'rows': [
        {'party_name': 'AL NOOR', 'balance': '10.00'},
        {'party_name': 'FALCON', 'balance': '55.00'},
      ],
    };
    await next();
    expect(ledgers().single, contains('FALCON'));

    // Any days of it can be looked at without internet then.
    phone.offline = true;
    final cut = await phone.session.ask(
      ledgerAt,
      send: {'party_name': 'AL NOOR', 'from_date': '2026-12-01', 'to_date': '2026-12-31'},
    );
    expect((cut.at != null, cut.json is List), (true, true));
  });

  testWidgets('a face opens the app by itself, and by its key when it was not seen at once', (tester) async {
    final vault = FakeVault.of(good)..faceFor = good;
    final (phone, _) = await open(tester, shopFor(person()), vault: vault);
    expect((find.byType(LockPage).evaluate().length, vault.looked), (0, 1));

    phone.session.lock();
    vault.seesFace = false;
    await tester.pumpAndSettle();
    expect((find.byType(LockPage).evaluate().length, vault.looked), (1, 2));
    expect(find.text('That did not work. Enter your PIN.'), findsNothing); // nobody had asked for it
    await tester.tap(find.byIcon(faceIcon));
    await tester.pumpAndSettle();
    expect(find.text('That did not work. Enter your PIN.'), findsOneWidget);
    expect(vault.wrong, 0);
    vault.seesFace = true;
    await tester.tap(find.byIcon(faceIcon));
    await tester.pumpAndSettle();
    expect(find.byType(LockPage), findsNothing);

    phone.session.lock();
    vault.seesFace = false;
    await tester.pumpAndSettle();
    await type(tester, good); // the PIN goes on working
    expect(find.byType(LockPage), findsNothing);
  });

  testWidgets('a face is not asked for where there is none, nor while the app is out of sight', (tester) async {
    final vault = FakeVault.of(good);
    final (phone, _) = await open(tester, shopFor(person()), vault: vault);
    expect((find.byIcon(faceIcon).evaluate().length, vault.looked), (0, 0));
    await type(tester, good);
    await phone.session.setFace(good);
    for (final state in [AppLifecycleState.inactive, AppLifecycleState.hidden]) {
      tester.binding.handleAppLifecycleStateChanged(state);
    }
    phone.session.lock();
    await tester.pump(const Duration(seconds: 1));
    expect(vault.looked, 0);
    for (final state in [AppLifecycleState.inactive, AppLifecycleState.resumed]) {
      tester.binding.handleAppLifecycleStateChanged(state);
    }
    await tester.pumpAndSettle();
    expect((vault.looked, find.byType(LockPage).evaluate().length), (1, 0));
  });

  testWidgets('it is turned on with the PIN, may be refused, and is turned off', (tester) async {
    final vault = FakeVault.of(good)..canFace = true;
    final (phone, _) = await open(tester, shopFor(person()), vault: vault);
    await type(tester, good);
    openPage(tester.element(find.byType(Scaffold).first), PinPage(session: phone.session, face: true));
    await tester.pumpAndSettle();
    await type(tester, bad);
    expect(find.text('Wrong PIN. Tries left: 4'), findsOneWidget);
    await type(tester, good);
    vault.setting = Faced.no;
    await tap(tester, 'Turn on');
    expect(find.text('Face ID or fingerprint was not turned on. You can try again.'), findsOneWidget);
    expect(phone.session.face, false);
    vault.setting = Faced.done;
    await tap(tester, 'Turn on');
    expect((phone.session.face, vault.faceFor, find.byType(PinPage).evaluate().length), (true, good, 0));
    expect(await phone.session.dropFace(), null);
    expect((phone.session.face, vault.faceFor), (false, null));
    vault.setting = Faced.cannot;
    await phone.session.setFace(good);
    expect(phone.session.faces, false); // and not offered again
    await tester.pumpWidget(const SizedBox());
    await tester.pump(const Duration(seconds: 4)); // what was being fetched ahead gives up
  });

  testWidgets('the lock and the PIN\'s page hold their words in every language', (tester) async {
    await tester.runAsync(realLetters);
    addTearDown(() => speak(Language.en));
    for (final tongue in Language.values) {
      await tester.runAsync(() => speak(tongue));
      for (final size in [1.0, 2.0]) {
        tester.platformDispatcher.textScaleFactorTestValue = size;
        addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
        final (phone, _) = await open(tester, shopFor(person({'language': tongue.name})), vault: FakeVault.of(good));
        await tap(tester, tr('Use username and password'));
        await tap(tester, tr('Back to the PIN'));
        // The keys stand as on every phone, also where the words run the other way.
        double at(String digit) => tester.getCenter(find.text(digit)).dx;
        expect(at('1') < at('2') && at('2') < at('3'), true);
        await tester.ensureVisible(find.text('0'));
        await type(tester, good);
        openPage(tester.element(find.byType(Scaffold).first), PinPage(session: phone.session));
        await tester.pumpAndSettle();
        expect(tester.takeException(), null, reason: '${tongue.name} $size');
        openPage(tester.element(find.byType(Scaffold).last), PinPage(session: phone.session, face: true));
        await tester.pumpAndSettle();
        await tester.ensureVisible(find.text('0').last);
        await type(tester, good);
        expect(find.text(tr('Turn on')), findsOneWidget);
        expect(tester.takeException(), null, reason: '${tongue.name} $size');
        await tester.pumpWidget(const SizedBox());
      }
    }
  });
}
