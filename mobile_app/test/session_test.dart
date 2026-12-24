import 'package:financee_go/api.dart';
import 'package:financee_go/language.dart';
import 'package:financee_go/session.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;

import 'fakes.dart';

void main() {
  test('opening the app finds who is signed in, and what they may do', () async {
    final site = Site({start: signedIn});
    await site.session.refresh();
    final stage = site.session.stage as SignedIn;
    expect((stage.name, stage.company, stage.today), ('sara', 'Sample Mobile Traders', '2026-12-23'));
    expect((stage.currency, stage.decimals, stage.stock, stage.readOnly), ('PKR', 2, Stock.serial, false));
    expect((stage.on('sales'), stage.on('sales_reports.trend'), stage.on('unheard_of')), (true, false, false));
    expect((stage.may('use_mobile_app'), stage.may('view_sale')), (true, false));
    expect(stage.scripts['pdf']!.last, '/static/js/report_pdf.js');
  });

  test('every request says that it is the app\'s, and whose', () async {
    final site = Site({
      start: signedIn,
      '/x/': {'status': 'ok'},
    });
    await site.session.refresh();
    expect(site.asked.single.headers['X-Financee-Go'], '-', reason: 'never empty: a proxy may drop it');
    await site.session.ask('/x/');
    final sent = site.asked.last.headers;
    expect(sent['X-Financee-Go'], 'scope-sara');
    expect((sent['Accept'], sent['X-Requested-With']), ('application/json', 'XMLHttpRequest'));
  });

  test('each reason the app stays shut has its own stage', () async {
    final site = Site({});
    for (final MapEntry(key: status, value: why) in {
      'off': Closed.off,
      'not_allowed': Closed.notAllowed,
      'no_company': Closed.noCompany,
      'inactive': Closed.inactive,
    }.entries) {
      site.answers[start] = {...signedOut, 'status': status};
      await site.session.refresh();
      expect((site.session.stage as Shut).why, why, reason: status);
    }
    site.answers[start] = {...signedOut, 'status': 'blocked', 'company': 'Blue Star', 'message': 'Overdue.'};
    await site.session.refresh();
    final shut = site.session.stage as Shut;
    expect((shut.why, shut.company, shut.message), (Closed.blocked, 'Blue Star', 'Overdue.'));
  });

  test('an answer the app does not know lets nobody in', () async {
    final site = Site({
      start: {...signedIn, 'status': 'something new'},
    });
    await site.session.refresh();
    expect(site.session.stage, isA<Stopped>());
  });

  test('the subscription\'s notice', () async {
    final site = Site({
      start: {
        ...signedIn,
        'subscription': {'state': 'expiring', 'paid_until': '2026-12-25', 'days_left': 2, 'blocked_on': null},
      },
    });
    await site.session.refresh();
    var renewal = (site.session.stage as SignedIn).renewal!;
    expect((renewal.overdue, renewal.until, renewal.days), (false, '2026-12-25', 2));
    site.answers[start] = {
      ...signedIn,
      'subscription': {'state': 'grace', 'paid_until': '2026-12-21', 'days_left': -2, 'blocked_on': '2026-12-25'},
    };
    await site.session.refresh();
    renewal = (site.session.stage as SignedIn).renewal!;
    expect((renewal.overdue, renewal.blockedOn), (true, '2026-12-25'));
  });

  test('signing in, with the token as it is then', () async {
    final site = Site({start: signedOut});
    await site.session.refresh();
    site
      ..token = 'token-2'
      ..answers[login] = {'status': 'success'}
      ..answers[start] = signedIn;
    expect(await site.session.signIn(' sara ', ' secret '), null);
    final sent = site.askedFor(login).single;
    expect(sent.bodyFields, {'username': 'sara', 'password': ' secret '});
    expect(sent.headers['X-CSRFToken'], 'token-2');
    expect(site.session.stage, isA<SignedIn>());
  });

  test('a wrong password is told in the server\'s words', () async {
    final site = Site({
      start: signedOut,
      login: {'status': 'error', 'message': 'Invalid username or password.'},
    });
    await site.session.refresh();
    expect(await site.session.signIn('sara', 'x'), 'Invalid username or password.');
    expect(site.session.stage, isA<SignedOut>());
  });

  test('a page instead of an answer is asked about, never believed', () async {
    final site = Site({start: signedOut, login: '<html>Forbidden</html>'});
    await site.session.refresh();
    expect(await site.session.signIn('sara', 'x'), isNotEmpty);
    expect(site.session.stage, isA<SignedOut>());
    site.answers[start] = signedIn; // signed in on another tab
    expect(await site.session.signIn('sara', 'x'), null);
    expect(site.session.stage, isA<SignedIn>());
  });

  test('without internet nothing is lost', () async {
    final site = Site({start: signedIn})..offline = true;
    await site.session.refresh();
    expect((site.session.stage as Stopped).message, NoAnswer.message);
    site.offline = false;
    await site.session.refresh();
    site.offline = true;
    await site.session.refresh(quietly: true);
    expect(site.session.stage, isA<SignedIn>());
    expect(await site.session.signOut(), NoAnswer.message);
    expect(site.session.stage, isA<SignedIn>());
  });

  test('a page that finds the session ended leads to the sign-in, asked once', () async {
    final site = Site({
      start: signedIn,
      '/x/': {'status': 'ok'},
    });
    await site.session.refresh();
    expect((await site.session.ask('/x/')).code, 200);
    site.answers
      ..remove('/x/')
      ..[start] = signedOut;
    site.asked.clear();
    await Future.wait([for (var n = 0; n < 5; n++) site.session.ask('/x/')]);
    expect(site.session.stage, isA<SignedOut>());
    expect(site.askedFor(start).length, 1);
  });

  test('a refusal is asked about: the app may have been switched off meanwhile', () async {
    final site = Site({start: signedIn, '/x/': 403});
    await site.session.refresh();
    await site.session.ask('/x/');
    expect(site.session.stage, isA<SignedIn>(), reason: 'only this page is not theirs');
    site.answers[start] = {...signedOut, 'status': 'not_allowed'};
    await site.session.ask('/x/');
    expect((site.session.stage as Shut).why, Closed.notAllowed);
  });

  test('somebody else has signed in: their page takes the place of the last one\'s', () async {
    final site = Site({
      start: signedIn,
      '/x/': {'status': 'ok'},
    });
    await site.session.refresh();
    site
      ..token = 'token-of-bilal'
      ..answers[start] = {...signedIn, 'name': 'bilal', 'company': 'Blue Star Traders', 'scope': 'scope-bilal'};
    final stages = <Stage>[];
    site.session.addListener(() => stages.add(site.session.stage));
    await site.session.refresh(quietly: true);
    expect(stages.first, isA<Opening>(), reason: 'before anything is asked');
    expect((stages.last as SignedIn).name, 'bilal');
    await site.session.ask('/x/');
    expect(site.asked.last.headers['X-Financee-Go'], 'scope-bilal');
  });

  test('coming back as the same person takes nothing away', () async {
    final site = Site({start: signedIn});
    await site.session.refresh();
    final stages = <Stage>[];
    site.session.addListener(() => stages.add(site.session.stage));
    expect(await site.session.refresh(quietly: true), true);
    expect(stages.single, isA<SignedIn>());
  });

  test('an error page is no reason to take the page away', () async {
    final site = Site({start: signedIn});
    expect(await site.session.refresh(), true);
    site.answers[start] = '<html>Bad gateway</html>';
    expect(await site.session.refresh(quietly: true), false);
    expect(site.session.stage, isA<SignedIn>());
  });

  test('signing out believes the server, not the request', () async {
    final site = Site({start: signedIn});
    await site.session.refresh();
    expect(await site.session.signOut(), isNotEmpty);
    site.answers[start] = signedOut;
    expect(await site.session.signOut(), null);
    expect(site.session.stage, isA<SignedOut>());
    await site.session.refresh();
    expect(site.asked.last.headers['X-Financee-Go'], '-', reason: 'nothing of the last person is sent on');
  });

  test('signed out is signed out, though nothing more is heard', () async {
    final site = Site({start: signedIn});
    await site.session.refresh();
    site.answers[logout] = (http.Request _) {
      site.offline = true;
      return 'signed out';
    };
    expect(await site.session.signOut(), null);
    expect(site.session.stage, isA<Stopped>());
  });

  test('the app speaks the website\'s language, and opens anew in another', () async {
    final site = Site({
      start: {...signedOut, 'language': 'ur'},
    });
    await site.session.refresh();
    expect(site.spoken, [Language.ur]);
    expect(site.restarts, 0);
    site.answers[start] = {...signedIn, 'language': 'ur'};
    await site.session.refresh();
    expect(site.restarts, 0);

    site.answers[settings] = '<html>Settings</html>';
    expect(await site.session.choose(Language.hi), isNotEmpty, reason: 'the server did not take it');
    expect(site.restarts, 0);
    site.answers[settings] = (http.Request request) {
      site.answers[start] = {...signedIn, 'language': request.bodyFields['language']};
      return '<html>Settings</html>';
    };
    expect(await site.session.choose(Language.hi), null);
    expect(site.spoken, [Language.ur], reason: 'the new window speaks it');
    expect(site.restarts, 1);
  });

  test('the letters of every language are there before the first page, and asked for once', () async {
    final site = Site({start: signedOut});
    await site.session.refresh();
    expect(site.lettersAsked, 0);
    site.answers[start] = signedIn;
    await site.session.refresh();
    await site.session.refresh(quietly: true);
    expect(site.lettersAsked, 1);
  });

  test('an answer is a success only when it says so', () {
    expect(const Answer(200, {'success': true}).done, true);
    expect(const Answer(200, {'status': 'ok'}).done, true);
    expect(const Answer(200, {'success': false, 'message': 'No.'}).done, false);
    expect(const Answer(200, null).done, false, reason: 'a page');
    expect(const Answer(200, {'rows': <Object>[]}).done, false);
    expect(const Answer(500, {'success': true}).done, false);
    expect(const Answer(200, {'error': 'No.'}).message, 'No.');
  });
}
