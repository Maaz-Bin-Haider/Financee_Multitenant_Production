// A picture and a PDF that go with a document: chosen, sent with it once,
// replaced, refused, and looked at again.
import 'dart:async';
import 'dart:convert';

import 'package:financee_go/api.dart' show Json;
import 'package:financee_go/attached.dart';
import 'package:financee_go/unsaved.dart' show Doc;
import 'package:flutter/foundation.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:material_ui/material_ui.dart';

import 'fakes.dart';
import 'open.dart';
import 'sale_shop.dart';
import 'transfer_screens_test.dart' show part, seen;
import 'voucher_screens_test.dart' show moneyShop, noor;

/// The smallest picture there is.
final dot = base64Decode(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==',
);
final AttachedFile photo = (name: 'bill \u0628\u0644.png', type: 'image/png', bytes: dot);
final AttachedFile bill = (name: 'bill.pdf', type: 'application/pdf', bytes: utf8.encode('%PDF-1.4'));

Json stored({bool image = false, bool pdf = false}) => {
  'success': true,
  'attachments': {
    if (image) 'image': {'file_name': 'old.jpg', 'content_type': 'image/jpeg', 'file_size': 1300000},
    if (pdf) 'pdf': {'file_name': 'old.pdf', 'content_type': 'application/pdf', 'file_size': 2048},
  },
};

const filesOfSale = '/attachments/sale/41/';
final keeper = seller(features: {'sales': true, 'pdf_export.documents': true, 'attachments': true});

/// What a request with files holds, by field: texts, and files with their names.
Map<String, List<String>> sentParts(http.Request request) {
  final mark = request.headers['content-type']!.split('boundary=').last;
  final parts = <String, List<String>>{};
  for (final one in utf8.decode(request.bodyBytes, allowMalformed: true).split('--$mark').skip(1)) {
    if (one.startsWith('--')) break;
    final at = one.indexOf('\r\n\r\n'), head = one.substring(0, at);
    final name = RegExp('name="([^"]*)"').firstMatch(head)!.group(1)!;
    final file = RegExp('filename="([^"]*)"').firstMatch(head)?.group(1);
    final type = RegExp('content-type: (.*)', caseSensitive: false).firstMatch(head)?.group(1)?.trim();
    (parts[name] ??= []).add(file == null ? one.substring(at + 4, one.length - 2) : '$file ($type)');
  }
  return parts;
}

Future<void> pickPhoto(WidgetTester tester, FakePhone phone, AttachedFile? file, {bool camera = true}) async {
  phone.chooses.add(file);
  await tap(tester, 'Photo');
  await tap(tester, camera ? 'Take a photo' : 'Choose a picture');
}

Future<void> pickPdf(WidgetTester tester, FakePhone phone, AttachedFile? file) async {
  phone.chooses.add(file);
  await tap(tester, 'PDF');
}

void main() {
  setUpAll(realLetters);

  test('only what the website takes is sent to it', () {
    AttachedFile file(String name, String type, [int size = 10]) => (name: name, type: type, bytes: Uint8List(size));
    const mega = 1024 * 1024;
    for (final good in ['a.jpg', 'A.JPEG']) {
      expect(FileKind.image.problem(file(good, 'image/jpeg', 10 * mega)), null);
    }
    expect(FileKind.image.problem(file('a.jpg', 'image/jpeg', 10 * mega + 1)), contains('10 MB or smaller'));
    expect(FileKind.pdf.problem(file('a.pdf', 'application/pdf', 20 * mega)), null);
    expect(FileKind.pdf.problem(file('a.pdf', 'application/pdf', 20 * mega + 1)), contains('20 MB or smaller'));
    for (final wrong in [file('a.heic', 'image/heic'), file('a.txt', 'image/png'), file('a.png', 'text/plain')]) {
      expect(FileKind.image.problem(wrong), contains('JPG, PNG, WEBP, or GIF'));
    }
    expect(FileKind.pdf.problem(file('a.png', 'image/png')), contains('must be a PDF file'));
    expect(tooMuch([file('a', '', 5 * mega), file('b', '', 20 * mega)]), true);
    expect([
      sizeText(1),
      sizeText(300000),
      sizeText(1300000),
    ], ['1 KB', '293 KB', '1.2 MB'].map((one) => contains(one)));
  });

  testWidgets('a photo and a PDF go with a sale, in one save', (tester) async {
    final (site, phone) = await open(tester, {...shop(person: keeper), filesOfSale: stored(image: true)});
    await fill(tester);
    await pickPhoto(tester, phone, photo);
    await pickPhoto(tester, phone, null, camera: false);
    await pickPdf(tester, phone, bill);
    expect(phone.chosen, [(FileKind.image, true), (FileKind.image, false), (FileKind.pdf, false)]);
    expect(part('bill.pdf'), true);
    await tap(tester, 'Save Sale');
    final request = site.askedFor(save).single, parts = sentParts(request);
    expect((request.headers[key]?.length, request.headers['X-CSRFToken']), (36, 'token-1'));
    expect(parts.keys, ['payload', 'attachment_image', 'attachment_pdf']);
    expect((jsonDecode(parts['payload']!.single) as Json)['party_name'], 'AL NOOR MOBILE');
    expect(parts['attachment_image'], ['${photo.name} (image/png)']);
    expect(parts['attachment_pdf'], ['bill.pdf (application/pdf)']);
    expect((seen('Sale Invoice #41'), phone.kept), (true, null));
    expect((part('old.jpg'), part('1.2 MB')), (true, true), reason: 'what the website has now');
  });

  testWidgets('without a file, or with one taken off again, it is sent as before', (tester) async {
    final (site, phone) = await open(tester, {...shop(person: keeper), filesOfSale: stored()});
    await fill(tester);
    await pickPdf(tester, phone, bill);
    await press(tester, 'Remove bill.pdf');
    expect(part('bill.pdf'), false);
    await tap(tester, 'Save Sale');
    expect(site.askedFor(save).single.headers['content-type'], startsWith('application/json'));
    expect(seen('Attachments'), false, reason: 'it has none');
  });

  testWidgets('what the website would refuse is not taken', (tester) async {
    final (_, phone) = await open(tester, shop(person: keeper));
    await fill(tester);
    await pickPhoto(tester, phone, (name: 'a.heic', type: 'image/heic', bytes: dot));
    expect((part('JPG, PNG, WEBP, or GIF'), part('a.heic')), (true, false));
    await pickPdf(tester, phone, bill);
    expect((part('JPG, PNG, WEBP, or GIF'), part('bill.pdf')), (false, true));
  });

  testWidgets('a company without attachments sees nothing of them', (tester) async {
    final (site, _) = await open(tester, shop());
    await fill(tester);
    expect(seen('Attachments'), false);
    await tap(tester, 'Save Sale');
    expect(asked(site, filesOfSale), 0);
  });

  testWidgets('a file of a saved sale is replaced only after a question', (tester) async {
    final (site, phone) = await open(tester, {...shop(person: keeper), filesOfSale: stored(image: true, pdf: true)});
    await openSaved(tester);
    await tap(tester, 'Edit');
    expect((part('old.jpg'), part('old.pdf')), (true, true));
    await pickPdf(tester, phone, bill);
    expect(seen('Replace attachment?'), true);
    await tap(tester, 'Cancel');
    expect((part('old.pdf'), part('bill.pdf')), (true, false));
    await pickPdf(tester, phone, bill);
    await tap(tester, 'Continue');
    expect((part('old.pdf'), part('bill.pdf')), (false, true));
    await tap(tester, 'Update Sale');
    final request = site.askedFor(save).single;
    expect(sentParts(request).keys, ['payload', 'attachment_pdf']);
    expect(request.headers[version], 'v1');
  });

  testWidgets('nothing can be chosen while it is not known what is there', (tester) async {
    final answers = {...shop(person: keeper), filesOfSale: 500};
    final (site, _) = await open(tester, answers);
    await openSaved(tester);
    await tap(tester, 'Edit');
    expect((seen('The attached files could not be loaded.'), seen('PDF')), (true, false));
    site.answers[filesOfSale] = stored();
    await tap(tester, 'Try again');
    expect(seen('PDF'), true);
  });

  testWidgets('the files go with the first of several receipts, each field as often as it is there', (tester) async {
    final (site, phone) = await open(
      tester,
      moneyShop(
        person: {
          ...seller(
            rights: {'view_receipt', 'create_receipt', 'update_receipt'},
            features: {'receipts': true, 'attachments': true},
          ),
          'pages': {'receipt': Doc.receipt.save},
        },
      ),
    );
    await tab(tester, 'All');
    await tap(tester, 'Receive Money');
    if (seen('New Receipt')) await tap(tester, 'New Receipt', last: true);
    await type(tester, 'Party Name', 'al n');
    await tap(tester, noor, last: true);
    await type(tester, 'Amount', '100');
    await pickPdf(tester, phone, bill);
    expect(part('attached to the first amount'), false);
    await tap(tester, 'Add another amount');
    await type(tester, 'Amount 2', '200.25');
    expect(part('attached to the first amount'), true);
    await tap(tester, 'Save 2 Receipts');
    await tap(tester, 'Yes, save');
    final parts = sentParts(site.askedFor(Doc.receipt.save).single);
    expect(parts['line_amount'], ['100.00', '200.25']);
    expect(parts['search_name'], [noor]);
    expect(parts['attachment_pdf'], ['bill.pdf (application/pdf)']);
  });

  testWidgets('a file is not kept on the phone, and its user hears that', (tester) async {
    final (_, phone) = await open(tester, shop(person: keeper));
    await fill(tester);
    await pickPdf(tester, phone, bill);
    expect((kept(phone)['sale'] as Json)['files'], {'pdf': 'bill.pdf'});
    await tester.pumpWidget(const SizedBox()); // the phone closes the app

    final (site, _) = await open(tester, shop(person: keeper), phone: phone);
    await tap(tester, 'New Sale · Unfinished');
    expect(part('Choose again: '), true);
    await pickPdf(tester, phone, bill);
    expect(part('Choose again: '), false);
    await tap(tester, 'Save Sale');
    expect(sentParts(site.askedFor(save).single).keys, contains('attachment_pdf'));
  });

  testWidgets('a page that is left while a file is on its way does not stop it', (tester) async {
    final arrived = Completer<Object?>();
    final (site, phone) = await open(tester, {
      ...shop(person: keeper),
      filesOfSale: stored(pdf: true),
      save: (http.Request _) => arrived.future,
      settle: settled(document()),
    });
    await fill(tester);
    await pickPdf(tester, phone, bill);
    await tester.tap(find.text('Save Sale'));
    await tester.pump();
    expect(seen('Sending the files…'), true);
    await tester.tap(find.byType(BackButton));
    await tester.pump();
    await tester.pump(const Duration(seconds: 1));
    await tester.tap(find.text('New Sale · Was it saved?'));
    await tester.pump();
    await tester.pump(const Duration(seconds: 20));
    expect(asked(site, settle), 0, reason: 'asking would use the key up');
    arrived.complete(saved(document()));
    await tester.pumpAndSettle();
    expect((asked(site, save), asked(site, settle)), (1, 1));
    expect((seen('Sale Invoice #41'), phone.kept), (true, null));
  });

  testWidgets('a large file is given its time, a small question is not', (tester) async {
    final (site, phone) = await open(tester, {
      ...shop(person: keeper),
      save: (http.Request _) => Completer<Object?>().future,
      settle: neverSaved,
    });
    await fill(tester);
    await pickPdf(tester, phone, (name: 'a.pdf', type: 'application/pdf', bytes: Uint8List(3000000)));
    await tester.tap(find.text('Save Sale'));
    await tester.pump();
    await tester.pump(const Duration(seconds: 120));
    expect(asked(site, settle), 0);
    await tester.pump(const Duration(seconds: 11));
    await tester.pumpAndSettle();
    expect(asked(site, settle), 1);
    expect((part('nothing was saved'), part('a.pdf')), (true, true), reason: 'the file is still there to send again');
  });

  testWidgets('a picture is shown, and both are sent on or downloaded', (tester) async {
    final (site, phone) = await open(tester, {
      ...shop(person: keeper),
      filesOfSale: stored(image: true, pdf: true),
      '${filesOfSale}image/download/': dot,
      '${filesOfSale}pdf/download/': bill.bytes,
    });
    await openSaved(tester);
    await tap(tester, 'old.pdf');
    expect((phone.given.single.name, phone.given.single.type), ('old.pdf', 'application/pdf'));
    expect(listEquals(phone.given.single.bytes, bill.bytes), true);
    await tap(tester, 'Share PDF', last: true);
    expect(part('Sent to the app you chose'), true);
    await press(tester, 'Download');
    expect(phone.downloads, 1);
    expect(asked(site, '/activity/record/'), 0, reason: 'the website notes nothing of it either');
    await back(tester);
    await tap(tester, 'old.jpg');
    expect((find.byType(Image).evaluate().length, seen('Share JPG')), (1, true));
    await tester.tap(find.byType(Image));
    await tester.pumpAndSettle();
    expect(find.byType(InteractiveViewer), findsOneWidget);
  });

  testWidgets('a file that is gone says so', (tester) async {
    final (_, _) = await open(tester, {
      ...shop(person: keeper),
      filesOfSale: stored(pdf: true),
      '${filesOfSale}pdf/download/': const Told({'success': false, 'message': 'Attachment not found.'}, code: 404),
    });
    await openSaved(tester);
    await tap(tester, 'old.pdf');
    expect((part('Attachment not found.'), seen('Share PDF')), (true, false));
  });
}
