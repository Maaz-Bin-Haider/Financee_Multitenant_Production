/// The pages of a sale: entering one, saving it once whatever happens to the
/// answer, and a saved one.
library;

import 'dart:async';
import 'dart:convert';

import 'package:financee_go/api.dart' show Json;
import 'package:financee_go/serials.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:material_ui/material_ui.dart';

import 'fakes.dart';
import 'open.dart';
import 'sale_shop.dart';

final page = find.byType(Scaffold).last;
const good = 'Sale saved successfully.';

void main() {
  setUpAll(realLetters);

  testWidgets('a sale from its customer to its shared invoice', (tester) async {
    final (site, phone) = await open(tester, shop());
    site.ticket = 'ticket-41';
    await fill(tester);
    expect(find.text('Rs 2,901'), findsOneWidget);
    await tap(tester, 'Save Sale');
    expect(find.text(good), findsOneWidget);
    expect(find.text('Sale Invoice #41'), findsOneWidget);
    final request = site.askedFor(save).single;
    expect(request.headers[key], hasLength(36));
    expect(request.headers.containsKey(version), false, reason: 'there was none to open');
    expect(jsonDecode(request.body), {
      'action': 'submit',
      'sale_id': null,
      'party_name': 'AL NOOR MOBILE',
      'sale_date': '2026-12-22',
      'items': [
        {
          'item_name': 'PHONE X',
          'qty': 2,
          'unit_price': '1450.50',
          'serials': ['A1', 'A2'],
        },
      ],
      'description': '',
      'sale_type': 'credit',
    });
    expect(phone.kept, null, reason: 'nothing of a saved sale stays on the phone');

    expect(site.askedFor(details).single.url.queryParameters, {'party': 'AL NOOR MOBILE'});
    final made = phone.documents.single, invoice = paper(made);
    expect(
      (made['filename'], (made['drawn']! as List).take(2).join('.')),
      ('Sale_Invoice_41.pdf', 'SaleInvoicePdf.build'),
    );
    expect(invoice, {
      'id': 41,
      'date': '2026-12-20',
      'company': {'name': 'Sample Mobile Traders', 'address': 'Hall Road', 'phone': '', 'email': ''},
      'customer': {'name': 'AL NOOR MOBILE', 'phone': '0300', 'address': 'Lahore'},
      'currency': 'PKR',
      'quantity': '2',
      'total': '2901.00',
      'items': [
        {
          'name': 'PHONE X',
          'qty': 2,
          'price': '1450.50',
          'amount': '2901.00',
          'serials': ['A1', 'A2'],
          'ownLines': false,
        },
      ],
      'payments': <Object>[],
      'note': '',
      'texts': <Object>[],
    });
    await tap(tester, 'Share PDF');
    expect(sent(site, '/activity/record/'), {'format': 'pdf', 'token': 'ticket-41'});
  });

  testWidgets('without the PDF of documents the company has none here either', (tester) async {
    final (site, phone) = await open(tester, shop(person: seller(features: {'sales': true})));
    await fill(tester);
    await tap(tester, 'Save Sale');
    expect(find.text(good), findsOneWidget);
    expect(find.text('Share PDF'), findsNothing);
    expect((phone.documents.length, asked(site, details)), (0, 0));
  });

  testWidgets('a cash sale has no customer', (tester) async {
    final (site, _) = await open(tester, shop());
    await fill(tester);
    await tap(tester, 'Cash Sale');
    expect(find.text('AL NOOR MOBILE'), findsNothing);
    await tap(tester, 'Save Sale');
    final body = sent(site, save);
    expect((body['sale_type'], body['party_name'], body.containsKey('walk_in_payment')), ('cash', 'Cash Sale', false));
  });

  testWidgets('a cash sale of which the bank gets a part', (tester) async {
    final (site, _) = await open(tester, shop(given: carried(banks: banks)));
    await fill(tester);
    expect(find.text('Payment method'), findsNothing, reason: 'on credit nothing is paid');
    await tap(tester, 'Cash Sale');
    await tap(tester, 'Split Payment');
    await type(tester, 'Cash received', '901');
    await tap(tester, 'Select a bank account');
    await tester.tap(find.text('MEEZAN BANK').last);
    await tester.pumpAndSettle();
    expect(find.text('2,000'), findsOneWidget);
    await tap(tester, 'Save Sale');
    expect(find.text('Confirm receipt of the bank transfer before saving.'), findsOneWidget);
    await tap(tester, 'Bank transfer received');
    await tap(tester, 'Save Sale');
    final payment = sent(site, save)['walk_in_payment'] as Json;
    expect(
      (payment['cash'], payment['bank'], payment['bank_key'], payment['confirmed']),
      ('901.00', '2000.00', 'k:21', true),
    );
  });

  testWidgets('a missing price gets the cursor', (tester) async {
    final (site, _) = await open(tester, shop());
    await newSale(tester);
    await customer(tester, 'FALCON MOBILES');
    // Not added: Save does that, and the line is new when it is sent for.
    await type(tester, 'Type a serial, or paste a list', 'A1');
    await tap(tester, 'Save Sale');
    expect(find.text('PHONE X: enter a price above zero, or remove the line.'), findsOneWidget);
    tester.testTextInput.enterText('1450.50'); // typed wherever the cursor is
    await tester.pumpAndSettle();
    await tap(tester, 'Save Sale');
    expect(((sent(site, save)['items'] as List).single as Json)['unit_price'], '1450.50');
  });

  testWidgets('what is missing is said, and nothing is sent', (tester) async {
    final (site, _) = await open(tester, shop());
    await newSale(tester);
    await tap(tester, 'Save Sale');
    const customer = 'Please select a customer / party name before saving. and 1 more';
    expect(find.text(customer), findsOneWidget);
    await serials(tester, 'A1');
    expect(find.text(customer), findsOneWidget);
    await type(tester, 'Unit Price', '12.345');
    expect(find.text('Two decimals at most'), findsOneWidget);
    await type(tester, 'Customer / Party', 'falc');
    await tap(tester, 'FALCON MOBILES');
    expect(find.text('PHONE X: a price can have two decimals at most.'), findsOneWidget);
    expect(asked(site, save), 0);
  });

  testWidgets('who may not see the customers types the whole name', (tester) async {
    final (site, _) = await open(tester, shop(given: carried(parties: null)));
    await newSale(tester);
    await type(tester, 'Customer / Party', ' omar  traders ');
    await serials(tester, 'A1');
    await type(tester, 'Unit Price', '5');
    await tap(tester, 'Save Sale');
    expect(sent(site, save)['party_name'], 'omar traders');
  });

  testWidgets('without the lists of the page nothing is saved, and they are asked for again', (tester) async {
    final (site, _) = await open(tester, {...shop(), lists: 503});
    await newSale(tester);
    expect(find.text('The lists of this page could not be loaded.'), findsOneWidget);
    await tap(tester, 'Cash Sale');
    await serials(tester, 'A1');
    await type(tester, 'Unit Price', '5');
    await tap(tester, 'Save Sale');
    expect(asked(site, save), 0);
    expect(find.textContaining('No answer from the server'), findsOneWidget);
    site.answers[lists] = carried(texts: texts);
    await tap(tester, 'Save Sale');
    expect((sent(site, save)['pdf_notes'] as Json)['text_ids'], [1]);
  });

  group('kept by quantity', () {
    Map<String, Object?> store({Json? sale}) => shop(
      person: seller(stock: 'quantity'),
      given: carried(items: byQuantity),
      sale: sale,
    );
    final charger = document(
      items: [
        {
          'item_name': 'CHARGER',
          'qty': 3,
          'unit_price': 90,
          'notes': ['N1', '', 'N3'],
        },
      ],
    );

    testWidgets('a line is an item, a quantity and a price', (tester) async {
      final (site, phone) = await open(tester, store(sale: charger));
      await newSale(tester);
      expect(find.text('Scan with the camera'), findsNothing);
      await customer(tester);
      await tester.tap(box('Item Name'));
      await tester.pumpAndSettle();
      expect([
        for (final name in ['CHARGER', 'GLASS', 'CABLE']) tester.getTopLeft(find.text(name)).dy,
      ], isA<List<double>>().having((all) => all[0] < all[1] && all[1] < all[2], 'what is in stock first', true));
      expect(find.text('0 in stock'), findsOneWidget);
      await tap(tester, 'CHARGER');
      expect(find.text('5 in stock'), findsOneWidget);
      tester.testTextInput.enterText('6'); // the cursor went on to the quantity
      await tester.pumpAndSettle();
      expect(find.text('Only 5 available'), findsOneWidget);
      await type(tester, 'Quantity', '3');
      await type(tester, 'Unit Price', '90');
      await tap(tester, 'Serial (optional)');
      await serials(tester, 'N1\nN2\nN3\nN4');
      expect(find.textContaining('Only the first 3 pasted serials fit'), findsOneWidget);
      await press(tester, 'Remove N2');
      expect(find.text('2 / 3'), findsOneWidget);
      await back(tester);
      expect(find.text('2 / 3'), findsOneWidget);
      await tap(tester, 'Save Sale');
      expect(sent(site, save)['items'], [
        {
          'item_name': 'CHARGER',
          'qty': 3,
          'unit_price': '90.00',
          'notes': ['N1', '', 'N3'],
        },
      ]);
      expect(find.text('N1, N3'), findsOneWidget);
      final item = (paper(phone.documents.single)['items'] as List).single as Json;
      expect((item['serials'].toString(), item['ownLines']), ('[N1, N3]', true));
    });

    testWidgets('one more line only once the last has its item', (tester) async {
      await open(tester, store());
      await newSale(tester);
      await tap(tester, 'Add another item');
      expect(box('Item Name'), findsOneWidget);
      await tester.tap(box('Item Name'));
      await tester.pumpAndSettle();
      await tap(tester, 'GLASS');
      await tap(tester, 'Add another item');
      expect(find.text('Item Name'), findsNWidgets(2));
      await press(tester, 'Remove GLASS');
      expect(find.byTooltip('Remove GLASS'), findsNothing);
      await tester.tap(find.text('Undo'));
      await tester.pumpAndSettle();
      expect(find.byTooltip('Remove GLASS'), findsOneWidget);
    });

    testWidgets('its own pieces count when it is changed', (tester) async {
      await open(tester, store(sale: charger));
      await openSaved(tester);
      await tap(tester, 'Edit');
      expect(find.text('5 more in stock'), findsOneWidget);
      await type(tester, 'Quantity', '8');
      expect(find.text('5 more in stock'), findsOneWidget);
      await type(tester, 'Quantity', '9');
      expect(find.text('Only 8 available'), findsOneWidget);
    });
  });

  testWidgets('a price below cost is asked about, and sent again when confirmed', (tester) async {
    const message = 'The selling price is less than the buying price. Do you want to continue?';
    final (site, _) = await open(tester, shop());
    site.answers[save] = (http.Request request) => (jsonDecode(request.body) as Json)['force'] == true
        ? saved(document())
        : {'success': false, 'confirm': true, 'message': message};
    await fill(tester);
    await tap(tester, 'Save Sale');
    expect(find.text(message), findsOneWidget);
    await tap(tester, 'Cancel');
    expect((asked(site, save), find.text('New Sale').evaluate().length), (1, 1));
    await tap(tester, 'Save Sale');
    await tap(tester, 'Yes, proceed');
    expect(asked(site, save), 3);
    expect({for (final one in site.askedFor(save)) one.headers[key]}, hasLength(3));
    expect(find.text(good), findsOneWidget);
  });

  testWidgets("a refusal is told in the server's words, and everything stays", (tester) async {
    final (site, phone) = await open(tester, shop());
    site.answers[save] = {'success': false, 'message': 'Serial A1 is reserved for OMAR on draft invoice #1.'};
    await fill(tester);
    await tap(tester, 'Save Sale');
    expect(find.text('Serial A1 is reserved for OMAR on draft invoice #1.'), findsOneWidget);
    expect(find.text('AL NOOR MOBILE'), findsOneWidget);
    expect((kept(phone)['sale'] as Json)['key'], null);
  });

  group('an answer that does not come', () {
    testWidgets('the sale was saved, and is not sent twice', (tester) async {
      final (site, phone) = await open(tester, shop());
      await fill(tester);
      site.answers[save] = (http.Request _) {
        site.offline = true; // it arrived; its answer did not
        throw http.ClientException('lost');
      };
      site.answers[settle] = settled(document());
      await tester.tap(find.text('Save Sale'));
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 100));
      expect(find.text('New Sale · AL NOOR MOBILE · 2 pieces'), findsOneWidget);
      expect(find.textContaining('This may be saved already'), findsOneWidget);
      expect(find.text('Save Sale'), findsNothing);
      final sentUnder = site.askedFor(save).single.headers[key];
      expect((kept(phone)['sale'] as Json)['key'], sentUnder);

      site.offline = false;
      await tester.pump(const Duration(seconds: 5)); // it asks by itself
      await tester.pumpAndSettle();
      expect(sent(site, settle), {'kind': 'sale', 'key': sentUnder});
      expect(find.text(good), findsOneWidget);
      expect((asked(site, save), phone.kept), (1, null));
    });

    testWidgets('the page keeps saying so between two tries', (tester) async {
      final (site, _) = await open(tester, shop());
      await fill(tester);
      site.offline = true;
      await tester.tap(find.text('Save Sale'));
      for (var second = 0; second < 12; second++) {
        await tester.pump(const Duration(seconds: 1));
        expect(find.textContaining('This may be saved already'), findsOneWidget, reason: 'second $second');
        expect(find.text('Save Sale'), findsNothing);
      }
      site
        ..offline = false
        ..answers[settle] = neverSaved;
      await tap(tester, 'Ask now');
      expect(find.text('Save Sale'), findsOneWidget);
      expect(find.text('AL NOOR MOBILE'), findsOneWidget);
    });

    testWidgets('nothing was saved, and it may be sent again under a new key', (tester) async {
      final (site, _) = await open(tester, shop());
      await fill(tester);
      site
        ..answers[save] = '<html>502 Bad Gateway</html>'
        ..answers[settle] = neverSaved;
      await tap(tester, 'Save Sale');
      expect(find.text('The connection was lost on the way, and nothing was saved. Try again.'), findsOneWidget);
      site.answers[save] = saved(document());
      await tap(tester, 'Save Sale');
      expect({for (final one in site.askedFor(save)) one.headers[key]}, hasLength(2));
      expect(find.text(good), findsOneWidget);
    });

    testWidgets('nor while another copy of it is still at work', (tester) async {
      final (site, _) = await open(tester, shop());
      await fill(tester);
      site
        ..answers[save] = const Told({'success': false, 'status': 'saving', 'message': 'Still being saved.'}, code: 409)
        ..answers[settle] = settled(document());
      await tap(tester, 'Save Sale');
      expect(find.text(good), findsOneWidget);
    });

    testWidgets('while one may still come, nothing says that there is none', (tester) async {
      final (site, _) = await open(tester, shop());
      await fill(tester);
      final answer = Completer<Object?>();
      site.answers[save] = (http.Request _) => answer.future;
      await tester.tap(find.text('Save Sale'));
      await tester.pump(const Duration(milliseconds: 100));
      expect(find.textContaining('No answer from the server'), findsNothing);
      expect(box('Unit Price'), findsOneWidget);
      await tester.tap(find.byType(CircularProgressIndicator).last, warnIfMissed: false);
      answer.complete(saved(document()));
      await tester.pumpAndSettle();
      expect(find.text(good), findsOneWidget);
      expect(asked(site, save), 1);
    });

    testWidgets('an ended session does not settle what became of it', (tester) async {
      final (site, phone) = await open(tester, shop());
      await fill(tester);
      site.answers[save] = '<html>502 Bad Gateway</html>';
      site.answers[settle] = null; // signed out: it says nothing about the key
      site.answers[start] = signedOut;
      await tap(tester, 'Save Sale');
      expect(find.text('Sign in'), findsWidgets);
      expect((kept(phone)['sale'] as Json)['key'], site.askedFor(save).single.headers[key]);
      site.answers[start] = seller();
      site.answers[settle] = settled(document());
      await site.session.refresh();
      await tester.pumpAndSettle();
      await tap(tester, 'New Sale · Was it saved?');
      expect(find.text(good), findsOneWidget);
      expect(asked(site, save), 1);
    });

    testWidgets('a late answer to an old try leaves the new one alone', (tester) async {
      final (site, phone) = await open(tester, shop());
      await fill(tester);
      final first = Completer<Object?>(), second = Completer<Object?>();
      site.answers[save] = (http.Request _) => first.future;
      await tester.tap(find.text('Save Sale'));
      await tester.pump();
      await tester.pageBack();
      await tester.pumpAndSettle();
      site.answers[settle] = neverSaved;
      await tap(tester, 'New Sale · Was it saved?');
      expect(find.textContaining('nothing was saved'), findsOneWidget);
      site.answers[save] = (http.Request _) => second.future;
      await tester.tap(find.text('Save Sale'));
      await tester.pump();
      final now = site.askedFor(save).last.headers[key];
      first.complete({'success': false, 'message': 'too late'});
      await tester.pump(const Duration(milliseconds: 100));
      expect((kept(phone)['sale'] as Json)['key'], now);
      expect(find.text('too late'), findsNothing);
      second.complete(saved(document()));
      await tester.pumpAndSettle();
      expect(find.text(good), findsOneWidget);
      expect(phone.kept, null);
    });

    testWidgets('heard of after its page was left', (tester) async {
      final (site, phone) = await open(tester, shop());
      await fill(tester);
      final late = Completer<Object?>();
      site.answers[save] = (http.Request _) => late.future;
      await tester.tap(find.text('Save Sale'));
      await tester.pump();
      await tester.pageBack();
      await tester.pumpAndSettle();
      expect(find.text('New Sale · Was it saved?'), findsOneWidget);
      late.complete(saved(document()));
      await tester.pumpAndSettle();
      expect(find.text('New Sale · Was it saved?'), findsNothing);
      expect((phone.kept, asked(site, settle)), (null, 0));
    });

    testWidgets('the phone closed the app while it was on its way: first the server is asked', (tester) async {
      final (_, phone) = await open(tester, shop());
      await fill(tester);
      final left = jsonDecode(phone.kept!) as Json;
      ((left['entries'] as Json)['sale'] as Json)['key'] = 'the-key';
      await tester.pumpWidget(const SizedBox());

      final (site, _) = await open(tester, {
        ...shop(),
        settle: settled(document()),
      }, phone: FakePhone()..kept = jsonEncode(left));
      await tap(tester, 'New Sale · Was it saved?');
      expect(sent(site, settle), {'kind': 'sale', 'key': 'the-key'});
      expect(find.text(good), findsOneWidget);
      expect(asked(site, save), 0);
    });
  });

  group('serials', () {
    testWidgets('one typed and not added is part of the sale', (tester) async {
      final (site, _) = await open(tester, shop());
      await fill(tester);
      await type(tester, 'Type a serial, or paste a list', 'A3');
      await tap(tester, 'Save Sale');
      expect(((sent(site, save)['items'] as List).single as Json)['serials'], ['A1', 'A2', 'A3']);
    });

    testWidgets('one that cannot be sold holds the save back once', (tester) async {
      final (site, _) = await open(tester, shop());
      await fill(tester);
      await type(tester, 'Type a serial, or paste a list', 'X9');
      await tap(tester, 'Save Sale');
      expect(asked(site, save), 0);
      expect(find.textContaining('Not saved yet: some serials were left out.'), findsOneWidget);
      await tap(tester, 'Save Sale');
      expect(asked(site, save), 1);
    });

    testWidgets('one refused while Save was pressed holds it back too', (tester) async {
      final (site, _) = await open(tester, shop());
      await fill(tester);
      site.offline = true;
      await serials(tester, 'X9');
      expect(find.text('1 could not be checked yet.'), findsOneWidget);
      site.offline = false;
      await tap(tester, 'Save Sale');
      expect(asked(site, save), 0);
      expect(find.text("Serial 'X9' was sold to OMAR."), findsOneWidget);
      await tap(tester, 'Save Sale');
      expect(asked(site, save), 1);
    });

    testWidgets('scanning says what each box is', (tester) async {
      final (_, phone) = await open(tester, shop());
      await newSale(tester);
      await openScanner(tester);
      await look(tester, phone, const [Code('A1')]);
      expect(find.text('A1 added: PHONE X'), findsOneWidget);
      await look(tester, phone, const []);
      await look(tester, phone, const [Code('X9')]);
      expect(find.text("Serial 'X9' was sold to OMAR. It was left out."), findsOneWidget);
      await tester.tap(find.text('Done'));
      await tester.pumpAndSettle();
      expect(find.text('PHONE X'), findsOneWidget);
      expect(find.text('1 left out.'), findsOneWidget);
      await tap(tester, 'OK');
      expect(find.text('1 left out.'), findsNothing);
    });

    testWidgets('the answer to a pasted list is not under the keyboard', (tester) async {
      await open(tester, shop());
      tester.view.physicalSize = const Size(390, 700);
      await newSale(tester);
      tester.view.viewInsets = const FakeViewPadding(bottom: 330);
      await type(tester, 'Type a serial, or paste a list', 'A1\nA2\nX9\n');
      expect(tester.getRect(find.text('2 serials added. 1 left out.')).bottom, lessThan(700 - 330));
      expect(
        tester.getRect(box('Type a serial, or paste a list')).top,
        greaterThan(56),
        reason: 'the box is still seen',
      );
    });

    testWidgets("a hand scanner's Enter adds one, and on an empty box says nothing", (tester) async {
      final (site, _) = await open(tester, shop());
      await newSale(tester);
      await type(tester, 'Type a serial, or paste a list', ' ,\n');
      expect((find.text('Already entered.').evaluate().length, asked(site, lookup)), (0, 0));
      await type(tester, 'Type a serial, or paste a list', 'A1\n');
      expect(find.text('A1 added: PHONE X'), findsOneWidget);
    });

    testWidgets('another price for some of a line', (tester) async {
      final (site, _) = await open(tester, shop());
      await fill(tester);
      await tap(tester, 'PHONE X');
      await tap(tester, 'Another price for some');
      expect(tester.widget<FilledButton>(find.byType(FilledButton)).onPressed, null);
      await tap(tester, 'A2');
      await tap(tester, 'Move them to a line of their own');
      await tester.pump(const Duration(seconds: 5));
      await tester.pumpAndSettle();
      expect(find.text('PHONE X'), findsNWidgets(2));
      await type(tester, 'Unit Price', '1000', last: true);
      await tap(tester, 'Save Sale');
      expect(
        [
          for (final item in (sent(site, save)['items'] as List).cast<Json>())
            '${item['unit_price']} ${item['serials']}',
        ],
        ['1450.50 [A1]', '1000.00 [A2]'],
      );
    });
  });

  group('an unfinished sale', () {
    testWidgets('is there again when the phone closed the app in the middle', (tester) async {
      final (_, phone) = await open(tester, shop());
      await fill(tester);
      final left = phone.kept;
      await tester.pumpWidget(const SizedBox());

      final (site, _) = await open(tester, shop(), phone: FakePhone()..kept = left);
      expect(find.text('New Sale · Unfinished'), findsOneWidget);
      await tap(tester, 'AL NOOR MOBILE · 2 pieces');
      expect(find.textContaining('You began this before'), findsOneWidget);
      expect(find.text('Rs 2,901'), findsOneWidget);
      await tap(tester, 'Save Sale');
      expect(sent(site, save)['party_name'], 'AL NOOR MOBILE');
    });

    testWidgets('one that cannot be read does not take the others along', (tester) async {
      final (_, phone) = await open(tester, shop());
      await fill(tester);
      final left = jsonDecode(phone.kept!) as Json;
      (left['entries'] as Json)['sale change'] = {'number': 3, 'rows': 'of another version'};
      (left['entries'] as Json)['a kind of another version'] = <String, Object>{};
      await tester.pumpWidget(const SizedBox());
      await open(tester, shop(), phone: FakePhone()..kept = jsonEncode(left));
      expect(find.text('New Sale · Unfinished'), findsOneWidget);
    });

    testWidgets("is its user's alone, in this company alone", (tester) async {
      final (site, phone) = await open(tester, shop());
      await fill(tester);
      final left = phone.kept;
      // The session ends while they save. They sign in again, and go on.
      site.answers[save] = null;
      site.answers[start] = signedOut;
      await tap(tester, 'Save Sale');
      expect(find.text('Sign in'), findsWidgets);
      site.answers[start] = seller();
      await site.session.refresh();
      await tester.pumpAndSettle();
      expect(find.text('AL NOOR MOBILE · 2 pieces'), findsOneWidget);
      // Someone else signs in on this phone.
      await tester.pumpWidget(const SizedBox());
      final other = FakePhone()..kept = left;
      await open(
        tester,
        shop(person: seller(owner: 'owner-omar')),
        phone: other,
      );
      expect(find.text('New Sale · Unfinished'), findsNothing);
      expect(other.kept, null);
    });

    testWidgets('is asked about at sign-out, and removed', (tester) async {
      final (site, phone) = await open(tester, {...shop(), logout: 'signed out'});
      await fill(tester);
      await back(tester);
      await tab(tester, 'All');
      await tap(tester, 'Sign out');
      expect(find.text('What you entered and did not save is removed from this phone.'), findsOneWidget);
      await tap(tester, 'Cancel');
      expect(phone.kept, isNotNull);
      await tap(tester, 'Sign out');
      site.offline = true;
      await tester.tap(find.widgetWithText(FilledButton, 'Sign out'));
      await tester.pumpAndSettle();
      expect(phone.kept, isNotNull, reason: 'still signed in');
      site.offline = false;
      await tester.pump(const Duration(seconds: 5)); // the message lies over the button
      await tester.pumpAndSettle();
      await tap(tester, 'Sign out');
      site.answers[start] = signedOut;
      await tester.tap(find.widgetWithText(FilledButton, 'Sign out'));
      await tester.pumpAndSettle();
      expect((phone.kept, find.text('Sign in').evaluate().isEmpty), (null, false));
    });

    testWidgets('is emptied by starting over, on the page and on the phone', (tester) async {
      final (_, phone) = await open(tester, shop());
      await fill(tester);
      await type(tester, 'Description (optional)', 'by hand');
      await press(tester, 'Start over');
      await tester.tap(find.widgetWithText(FilledButton, 'Start over'));
      await tester.pumpAndSettle();
      expect(
        (find.text('PHONE X').evaluate().length, find.text('by hand').evaluate().length, phone.kept),
        (0, 0, null),
      );
      await serials(tester, 'B1');
      expect(phone.kept, contains('B1'));
    });

    testWidgets('does not leave the phone when a newer window has taken over', (tester) async {
      final (site, phone) = await open(tester, shop());
      await fill(tester);
      phone.mine = false;
      await tester.tap(find.text('Save Sale'));
      await tester.pump(const Duration(seconds: 1));
      expect(asked(site, save), 0);
    });
  });

  group('a saved sale', () {
    testWidgets('is found in the history, and changed with the version it was opened in', (tester) async {
      final (site, _) = await open(tester, shop());
      await openSaved(tester);
      expect(site.askedFor(opened).last.url.queryParameters, {'action': 'current', 'current_id': '41'});
      expect(find.text('2 × 1,450.50'), findsOneWidget);
      expect(find.text('A1, A2'), findsOneWidget);
      await tap(tester, 'Edit');
      expect(find.text('Sale Invoice #41'), findsOneWidget);
      await type(tester, 'Unit Price', '1500');
      site.answers[save] = saved(document(items: [line(price: 1500)]), version: 'v2');
      await tap(tester, 'Update Sale');
      expect((site.askedFor(save).last.headers[version], sent(site, save)['sale_id']), ('v1', 41));
      expect(find.text('Rs 3,000'), findsOneWidget);
    });

    testWidgets('shows how it was paid, and only its words can change', (tester) async {
      final paid = document(
        party: 'Cash Sale',
        note: 'at the counter',
        payments: [
          {'method': 'cash', 'amount': 901},
          {'method': 'bank', 'amount': 2000, 'bank_name': 'HBL BANK', 'reference': 'R-1'},
        ],
      );
      final (site, phone) = await open(tester, shop(sale: paid));
      await openSaved(tester);
      expect((find.text('HBL BANK').evaluate().length, find.text('R-1').evaluate().length), (1, 1));
      expect(paper(phone.documents.single)['payments'], [
        {'label': 'Cash', 'amount': '901.00'},
        {'label': 'HBL BANK\nR-1', 'amount': '2000.00'},
      ]);
      expect(find.text('Delete'), findsNothing);
      await tap(tester, 'Edit');
      expect((box('Unit Price').evaluate().length, box('Sale Date').evaluate().length), (0, 0));
      await type(tester, 'Description (optional)', 'in two parts');
      await tap(tester, 'Save Note');
      expect(sent(site, save), {'action': 'save_payment_note', 'sale_id': 41, 'description': 'in two parts'});
    });

    testWidgets('changed and gone back to is not the old one, nor is its invoice', (tester) async {
      final (site, phone) = await open(tester, shop());
      await openSaved(tester);
      await tap(tester, 'Edit');
      await type(tester, 'Unit Price', '1500');
      final now = document(items: [line(price: 1500)]);
      site.answers[save] = saved(now, version: 'v2');
      site.answers[opened] = Told(now, version: 'v2');
      await tap(tester, 'Update Sale');
      expect(find.text('Rs 3,000'), findsOneWidget);
      expect(paper(phone.documents.last)['total'], '3000.00');
      final read = asked(site, history);
      await back(tester); // to the list, which was read again; the old page is gone
      expect((find.text('Search this list…').evaluate().length, asked(site, history)), (1, read));
      expect(find.textContaining('Rs 2,901'), findsNothing);
    });

    testWidgets('an unfinished change does not stand in the way of a new sale, and can be dropped', (tester) async {
      final (_, phone) = await open(tester, shop());
      await openSaved(tester);
      await tap(tester, 'Edit');
      expect(find.byTooltip('Drop the changes'), findsNothing, reason: 'there are none yet');
      expect(phone.kept, null, reason: 'looked at, and left as it was');
      await type(tester, 'Unit Price', '15');
      await back(tester);
      await tap(tester, 'New Sale');
      expect(find.text('PHONE X'), findsNothing);
      await serials(tester, 'B1');
      expect(kept(phone).keys, ['sale change', 'sale']);
      await back(tester);
      await tap(tester, 'Edit');
      expect(find.textContaining('You began this before'), findsOneWidget);
      await press(tester, 'Drop the changes');
      await tester.tap(find.widgetWithText(FilledButton, 'Drop the changes'));
      await tester.pumpAndSettle();
      expect(kept(phone).keys, ['sale']);
      await tap(tester, 'Edit');
      expect(find.text('1,450.50'), findsOneWidget, reason: 'as it was saved');
    });

    testWidgets('a change of another sale gives way only when its user says so', (tester) async {
      final (site, phone) = await open(tester, shop());
      await openSaved(tester);
      await tap(tester, 'Edit');
      await type(tester, 'Unit Price', '15');
      await back(tester);
      site.answers[opened] = Told(document(id: 40), version: 'v1');
      await press(tester, 'Previous');
      await tap(tester, 'Edit');
      expect(find.textContaining('The changes of this one are not saved'), findsOneWidget);
      await tap(tester, 'Cancel');
      expect(phone.kept, isNotNull);
      await tap(tester, 'Edit');
      await tap(tester, 'Drop the changes');
      expect(find.text('Update Sale'), findsOneWidget);
      expect(find.text('Sale Invoice #40'), findsOneWidget);
      expect(phone.kept, null);
    });

    testWidgets('changed by someone else meanwhile is not written over', (tester) async {
      final (site, phone) = await open(tester, shop());
      await openSaved(tester);
      await tap(tester, 'Edit');
      await type(tester, 'Unit Price', '1500');
      site.answers[save] = const Told({
        'success': false,
        'status': 'stale',
        'message': 'Someone changed this after you opened it.',
      }, code: 409);
      await tap(tester, 'Update Sale');
      expect(find.text('Someone changed this after you opened it.'), findsOneWidget);
      site.answers[opened] = Told(document(items: [line(price: 99)]), version: 'v9');
      await tap(tester, 'Open it as it is now');
      expect(find.text('Rs 198'), findsOneWidget);
      expect(phone.kept, null);
    });

    testWidgets('is deleted once its user is sure', (tester) async {
      final (site, _) = await open(tester, shop());
      await openSaved(tester);
      await tap(tester, 'Delete');
      await tap(tester, 'Cancel');
      expect(asked(site, save), 0);
      await tap(tester, 'Delete');
      site.answers[save] = saved(null);
      site.answers[history] = {'success': false, 'message': 'No Sale Found'};
      await tap(tester, 'Yes, delete');
      expect(
        (sent(site, save).toString(), site.askedFor(save).last.headers[version]),
        ('{action: delete, sale_id: 41}', 'v1'),
      );
      expect(find.text('Deleted Successfully'), findsOneWidget);
      expect(find.text('No Sale Found'), findsOneWidget, reason: 'the list was asked for again');
    });

    testWidgets('a delete without an answer is asked about until there is one', (tester) async {
      final (site, _) = await open(tester, shop());
      await openSaved(tester);
      await tap(tester, 'Delete');
      site.offline = true;
      await tap(tester, 'Yes, delete');
      expect(find.textContaining('It may be deleted already'), findsOneWidget);
      expect(find.text('Share PDF'), findsNothing);
      final sentUnder = site.askedFor(save).last.headers[key];
      site
        ..offline = false
        ..answers[settle] = neverSaved;
      await tap(tester, 'Ask now');
      expect(sent(site, settle), {'kind': 'sale', 'key': sentUnder});
      expect(find.textContaining('nothing was saved'), findsOneWidget);
      expect(find.text('Delete'), findsOneWidget);
    });

    testWidgets('steps to the one before, and says when there is none', (tester) async {
      final (site, _) = await open(tester, shop());
      await openSaved(tester);
      site.answers[opened] = Told(document(id: 40, party: 'FALCON MOBILES'), version: 'v1');
      await press(tester, 'Previous');
      expect(find.text('Sale Invoice #40'), findsOneWidget);
      expect(find.text('FALCON MOBILES'), findsOneWidget);
      site.answers[opened] = {'success': false, 'message': 'No Previous Sale Found'};
      await press(tester, 'Previous');
      expect(find.text('No Previous Sale Found'), findsOneWidget);
      expect(find.text('FALCON MOBILES'), findsOneWidget);
    });

    testWidgets('can only be looked at without the rights to change it', (tester) async {
      for (final person in [
        seller(rights: {'view_sale'}),
        seller(readOnly: true),
      ]) {
        await open(tester, shop(person: person));
        await openSaved(tester);
        expect(find.text('Share PDF'), findsOneWidget);
        for (final button in ['New Sale', 'Edit', 'Delete']) {
          expect(find.text(button), findsNothing);
        }
        await tester.pumpWidget(const SizedBox());
      }
    });

    testWidgets('one the server does not know is said so', (tester) async {
      final (site, _) = await open(tester, shop());
      site.answers[opened] = {'success': false, 'message': 'No Sale Found'};
      await openSaved(tester);
      expect(find.text('No Sale Found'), findsOneWidget);
      expect(find.text('Edit'), findsNothing);
    });
  });

  group('the history', () {
    Future<Site> all(WidgetTester tester) async {
      final (site, _) = await open(tester, shop());
      await tab(tester, 'All');
      await tap(tester, 'Sales');
      return site;
    }

    List<Json> rows(int from) => [
      for (var id = from; id > from - 20; id--)
        {'sales_invoice_id': id, 'invoice_date': '2026-12-19', 'customer': 'SHOP $id', 'total_amount': id},
    ];

    testWidgets('shows twenty, and those before them as often as asked', (tester) async {
      final site = await all(tester);
      expect(find.text('Show older'), findsNothing, reason: 'there were only two');
      site.answers[history] = (http.Request request) => switch (request.url.queryParameters['skip']) {
        null => rows(60),
        '20' => rows(40),
        _ => [rows(20).first],
      };
      await tester.fling(find.text('Sale History'), const Offset(0, 1), 10);
      await tester.drag(find.text('AL NOOR MOBILE'), const Offset(0, 400));
      await tester.pumpAndSettle();
      expect(find.text('SHOP 60'), findsOneWidget);
      await seek(tester, find.text('Show older'));
      await tester.tap(find.text('Show older'));
      await tester.pumpAndSettle();
      await seek(tester, find.text('Show older'));
      expect(find.text('SHOP 21'), findsOneWidget);
      await tester.tap(find.text('Show older'));
      await tester.pumpAndSettle();
      await seek(tester, find.text('SHOP 20'));
      expect(find.text('Show older'), findsNothing);
    });

    testWidgets('is searched as each letter is typed, by name and by number', (tester) async {
      final site = await all(tester);
      final before = asked(site, history);
      await tester.enterText(find.byType(TextField).last, 'falc');
      await tester.pumpAndSettle();
      expect(find.text('AL NOOR MOBILE'), findsNothing);
      await tester.enterText(find.byType(TextField).last, '41');
      await tester.pumpAndSettle();
      expect((find.text('AL NOOR MOBILE').evaluate().length, find.text('FALCON MOBILES').evaluate().length), (1, 0));
      expect(asked(site, history), before);
    });

    testWidgets('is asked for the days that are chosen', (tester) async {
      final site = await all(tester);
      tester.view.physicalSize = const Size(700, 900);
      await tap(tester, 'Choose the days');
      await tester.tap(find.text('20').first);
      await tester.tap(find.text('22').first);
      await tester.pumpAndSettle();
      await tester.tap(find.text('Save'));
      await tester.pumpAndSettle();
      expect(site.askedFor(history).last.url.queryParameters.keys.toSet(), {'from', 'to'});
      await press(tester, 'Clear');
      expect(site.askedFor(history).last.url.queryParameters, isEmpty);
    });
  });

  testWidgets('a sale holds with the largest text a phone offers', (tester) async {
    tester.platformDispatcher.textScaleFactorTestValue = 2;
    addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
    await open(
      tester,
      shop(
        given: carried(banks: banks, texts: texts),
      ),
    );
    await fill(tester);
    await tap(tester, 'Cash Sale');
    await tap(tester, 'Bank Transfer');
    await tester.ensureVisible(find.text('Warranty'));
    await tap(tester, 'Cash');
    await tap(tester, 'Save Sale');
    expect(find.text(good), findsOneWidget);
  });
}
