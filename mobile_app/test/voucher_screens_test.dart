/// Receipts, payments and transfers as a finger meets them, and what they are
/// tied to.
library;

import 'dart:convert';

import 'package:financee_go/api.dart' show Json;
import 'package:financee_go/unsaved.dart' show Doc;
import 'package:financee_go/vouchers.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:material_ui/material_ui.dart';

import 'fakes.dart';
import 'open.dart';
import 'sale_shop.dart';
import 'stock_shop.dart';

const noor = 'AL NOOR MOBILE', bank = 'HBL BANK', rent = 'RENT';

Json voucher(Doc doc, {int id = 41, Object amount = '1250.5000', String note = '', int? group, String party = noor}) =>
    {
      doc.number: id,
      doc.dated: '2026-12-20',
      doc.partner: party,
      ?doc.to: bank,
      'amount': amount,
      'description': note,
      'reference_no': 'REF-$id',
      'created_by': 'sara',
      'entry_group_id': group,
    };

Json together(Doc doc, [List<(int, String, String)> entries = const [(41, '100', 'first'), (42, '200.25', '')]]) => {
  'group': {
    'kind': doc.key,
    'entry_date': '2026-12-20',
    'party_name': noor,
    'to_party_name': doc.to == null ? null : bank,
    'count': entries.length,
    'total': '300.25',
    'version': 'g1',
    'entries': [
      for (final (id, amount, note) in entries) {'entry_id': id, 'amount': amount, 'note': note},
    ],
  },
};

String allocated(Doc doc, [int number = 41]) => '/invoice-allocations/${doc.key}/$number/';
String attached(Doc doc, [int number = 41]) => '/landed-cost/${doc.key}/$number/';

/// A page of the website and, asked with availability, whether it is there.
Object? Function(http.Request) at(Json page, Json available, {Object? saves}) =>
    (request) => request.method == 'POST'
    ? saves ??
          {
            'success': true,
            'status': 'success',
            'message': 'Allocations saved.',
            'entry': {'id': 41},
          }
    : request.url.queryParameters.containsKey('availability')
    ? {'available': true, ...available}
    : page;

/// What was sent last to an address that also shows its page.
http.Request posted(Site site, String path) => site.askedFor(path).lastWhere((one) => one.method == 'POST');
Json paper(Site site, String path) => {
  for (final MapEntry(:key, :value) in Uri(query: posted(site, path).body).queryParametersAll.entries)
    key: value.length == 1 ? value.single : value,
};
Json written(Site site, String path) => jsonDecode(posted(site, path).body) as Json;

Map<String, Object?> moneyShop({Json? person, Json? given, Map<Doc, Json> documents = const {}}) => {
  ...stockShop(person: person),
  for (final doc in [Doc.receipt, Doc.payment, Doc.contra]) ...{
    doc.open: Told(documents[doc] ?? voucher(doc), version: 'v1'),
    doc.save: savedAs(doc, documents[doc] ?? voucher(doc), message: 'Saved well.'),
    doc.history: [voucher(doc), voucher(doc, id: 40, amount: '7')],
    doc.days!: [voucher(doc, id: 12)],
    doc.balanceAt: {'found': true, 'party_name': noor, 'party_type': 'Customer', 'balance': '-1250.50'},
    doc.groupAt: {'group': null},
    listsOf(doc): {
      'status': 'success',
      'parties': [noor, bank, rent],
      'allocates': false,
      'attaches': false,
      ...?given,
    },
  },
};

Json option(int id, {String mine = '0.00', String due = '500.00', String limit = '500.00'}) => {
  'id': id,
  'posted_on': '2026-12-01',
  'total': '900.00',
  'returned': '0.00',
  'applied': '400.00',
  'due': due,
  'mine': mine,
  'limit': limit,
};

Json allocations({
  List<Json>? options,
  bool edit = true,
  bool remove = false,
  List<Json> active = const [],
  List<Json> history = const [],
  String kind = 'sale',
  String available = '1250.50',
}) => {
  'status': 'success',
  'record': {
    'party_name': noor,
    'posted_on': '2026-12-20',
    'amount': '1250.50',
    'total_amount': '900.00',
    'returned_amount': '0.00',
    'net_amount': '900.00',
    'applied': '0.00',
    'available': available,
    'verified': true,
    'document_kind': kind,
  },
  'options': options ?? [option(12), option(13)],
  'active': active,
  'history': history,
  'enabled': edit || !remove,
  'can_edit': edit,
  'can_remove': remove,
  'applied_elsewhere': '0.00',
};

Json expense({List<Json> links = const [], String remaining = '100.00', bool add = true, bool edit = true}) => {
  'status': 'success',
  'voucher': {
    'eligible': true,
    'expense_party': rent,
    'posted_on': '2026-12-20',
    'paid_from': 'Cash',
    'reference_no': 'PAY-41',
    'amount': 100.0,
    'attached': 0,
    'remaining': remaining,
    'from_bill': false,
    'shipping_bill_id': null,
    'links': links,
  },
  'history': const <Json>[],
  'enabled': true,
  'can_edit': edit,
  'can_remove': false,
  'can_add': add,
  'fully_attached': !add,
};

Future<void> press(WidgetTester tester, String tip) async {
  await tester.ensureVisible(find.byTooltip(tip).first);
  await tester.pump();
  await tester.tap(find.byTooltip(tip).first);
  await tester.pumpAndSettle();
}

void main() {
  setUpAll(realLetters);

  group('new', () {
    for (final (doc, open, save) in [
      (Doc.receipt, 'Receive Money', 'Save Receipt'),
      (Doc.payment, 'Pay Money', 'Save Payment'),
    ]) {
      testWidgets('a ${doc.key}, from its party to its slip', (tester) async {
        final (site, phone) = await _start(tester, moneyShop(), open);
        await pickIn(tester, 'Party Name', noor);
        expect(find.text('Balance Payable: 1,250.50'), findsOneWidget);
        await type(tester, 'Amount', '1,250.50');
        await type(tester, 'Description (optional)', 'cash\nat the shop');
        await tap(tester, save);
        expect(find.text('Saved well.'), findsOneWidget);
        expect(find.text('${doc.named.now} #41'), findsOneWidget);
        expect(paper(site, doc.save), {
          'action': 'submit',
          'current_id': '',
          'search_name': noor,
          doc.dated: '2026-12-22',
          'method': 'Cash',
          'amount': '1250.50',
          'description': 'cash\r\nat the shop',
        });
        expect(site.askedFor(doc.save).single.headers[key], hasLength(36));
        expect(phone.documents.single['filename'], '${doc.slipWord.now.replaceAll(' ', '_')}_41.pdf');
        expect(phone.kept, null);
      });
    }

    testWidgets('a transfer between two', (tester) async {
      final (site, _) = await _start(tester, moneyShop(), 'Transfer Money');
      await pickIn(tester, 'From Party (balance decreases)', noor);
      await type(tester, 'To Party (balance increases)', 'al n');
      await tester.tap(find.text(noor).last);
      await tester.pumpAndSettle();
      await type(tester, 'Amount', '60');
      await tap(tester, 'Save Transfer');
      expect(find.text('From and To party cannot be the same.'), findsOneWidget);
      expect(site.askedFor(Doc.contra.save), isEmpty);
      await tester.tap(find.byTooltip('Edit').last);
      await tester.pumpAndSettle();
      await pickIn(tester, 'To Party (balance increases)', bank);
      await tap(tester, 'Save Transfer');
      expect(paper(site, Doc.contra.save)['to_search_name'], bank);
      expect(find.text('From $noor to $bank'), findsOneWidget);
    });

    testWidgets('several, after a look at what they come to', (tester) async {
      final answers = moneyShop(documents: {Doc.receipt: voucher(Doc.receipt, group: 3)});
      answers[Doc.receipt.groupAt] = together(Doc.receipt);
      final (site, phone) = await _start(tester, answers, 'Receive Money');
      await pickIn(tester, 'Party Name', noor);
      await type(tester, 'Amount', '100');
      await tap(tester, 'Add another amount');
      await type(tester, 'Amount 2', '200.25');
      await tap(tester, 'Save 2 Receipts');
      expect(find.text('Save 2 Receipts?'), findsOneWidget);
      expect(find.textContaining('Total: 300.25 (2 entries)'), findsOneWidget);
      await tap(tester, 'Cancel');
      expect(site.askedFor(Doc.receipt.save), isEmpty);
      await tap(tester, 'Save 2 Receipts');
      await tap(tester, 'Yes, save');
      expect(paper(site, Doc.receipt.save)['line_amount'], ['100.00', '200.25']);
      expect(find.text('Receipt #41'), findsOneWidget);
      expect(find.text('Receipt #42'), findsOneWidget);
      expect(phone.documents.last['filename'], 'Receipt_Voucher_41_to_42.pdf');
    });

    testWidgets('what is missing is said, and nothing is sent', (tester) async {
      final (site, _) = await _start(tester, moneyShop(), 'Pay Money');
      await tap(tester, 'Save Payment');
      expect(find.text('Choose the party first. and 1 more'), findsOneWidget);
      await pickIn(tester, 'Party Name', noor);
      await type(tester, 'Amount', '1.234');
      expect(find.text('Two decimals at most'), findsOneWidget);
      await tap(tester, 'Save Payment');
      expect(site.askedFor(Doc.payment.save), isEmpty);
    });

    testWidgets('one that is not finished is there again', (tester) async {
      final (_, phone) = await _start(tester, moneyShop(), 'Receive Money');
      await pickIn(tester, 'Party Name', noor);
      await type(tester, 'Amount', '55');
      expect((kept(phone)['receipt'] as Json)['party'], noor);
      await back(tester);
      expect(find.textContaining('$noor · 55'), findsOneWidget);
      await tab(tester, 'New');
      await tap(tester, 'Receive Money');
      expect(find.text('55'), findsWidgets);
    });

    testWidgets('a lost answer is asked about, and never sent twice', (tester) async {
      final answers = moneyShop();
      answers[Doc.receipt.save] = (http.Request _) => throw http.ClientException('gone');
      answers['/mobile/api/settle/'] = (http.Request request) => {
        'status': 'success',
        'saved': true,
        'entry': {'id': 41, 'document': voucher(Doc.receipt), 'version': 'v1'},
        'asked': request.body,
      };
      final (site, _) = await _start(tester, answers, 'Receive Money');
      await pickIn(tester, 'Party Name', noor);
      await type(tester, 'Amount', '55');
      await tap(tester, 'Save Receipt');
      expect(find.text('Receipt #41'), findsOneWidget);
      expect(site.askedFor(Doc.receipt.save), hasLength(1));
      expect(sent(site, '/mobile/api/settle/')['kind'], 'receipt');
    });
  });

  group('a saved one', () {
    testWidgets('is corrected with the version it was seen in', (tester) async {
      final (site, _) = await open(tester, moneyShop(documents: {Doc.payment: voucher(Doc.payment, note: 'old')}));
      await _openOne(tester, Doc.payment);
      await tap(tester, 'Edit');
      await type(tester, 'Amount', '900');
      await tap(tester, 'Update Payment');
      final asked = site.askedFor(Doc.payment.save).single;
      expect(asked.headers['X-Financee-Go-Version'], 'v1');
      expect((paper(site, Doc.payment.save)['current_id'], paper(site, Doc.payment.save)['amount']), ('41', '900.00'));
      expect(find.text('Add another amount'), findsNothing);
    });

    testWidgets('is deleted after a question', (tester) async {
      final (site, _) = await open(tester, moneyShop());
      await _openOne(tester, Doc.contra);
      await tap(tester, 'Delete');
      expect(find.text('Delete this transfer?'), findsOneWidget);
      site.answers[Doc.contra.save] = {
        'success': true,
        'status': 'success',
        'message': '',
        'entry': {'id': 41},
      };
      await tap(tester, 'Yes, delete');
      expect(paper(site, Doc.contra.save), {'action': 'delete', 'current_id': '41'});
      expect(find.text('Transfers'), findsOneWidget);
    });

    testWidgets('of several leads to all, which are changed and deleted together', (tester) async {
      final answers = moneyShop(documents: {Doc.receipt: voucher(Doc.receipt, amount: '100', group: 3)});
      answers[Doc.receipt.groupAt] = together(Doc.receipt);
      final (site, _) = await open(tester, answers);
      await _openOne(tester, Doc.receipt);
      await tap(tester, 'Saved together: 2 receipts, total 300.25');
      await tap(tester, 'Edit all 2');
      await press(tester, 'Remove amount 1');
      await tap(tester, 'Update Receipt');
      expect(find.textContaining('deleted with any files attached to them: 1'), findsOneWidget);
      await tap(tester, 'Yes, save');
      final changed = paper(site, Doc.receipt.save);
      expect((changed['line_id'], changed['group_version'], changed['line_amount']), ('42', 'g1', '200.25'));
      await tester.pumpWidget(const SizedBox());

      final (other, _) = await open(tester, answers);
      await _openOne(tester, Doc.receipt);
      await tap(tester, 'Saved together: 2 receipts, total 300.25');
      await tap(tester, 'Delete all');
      expect(find.text('Delete all 2 entries?'), findsOneWidget);
      await tap(tester, 'Yes, delete');
      expect(paper(other, Doc.receipt.save), {'action': 'delete_group', 'current_id': '41', 'group_version': 'g1'});
      expect(other.askedFor(Doc.receipt.save).last.headers['X-Financee-Go-Version'], 'v1');
    });

    testWidgets('that does not stand together any more says so', (tester) async {
      final answers = moneyShop(documents: {Doc.receipt: voucher(Doc.receipt, group: 3)});
      answers[Doc.receipt.groupAt] = together(Doc.receipt);
      final (site, _) = await open(tester, answers);
      await _openOne(tester, Doc.receipt);
      site.answers[Doc.receipt.groupAt] = {'group': null};
      await tap(tester, 'Saved together: 2 receipts, total 300.25');
      expect(find.text('It does not stand together with others any more.'), findsOneWidget);
    });

    testWidgets('shows no button to who may only look', (tester) async {
      final person = keeper(
        without: {
          for (final doc in Doc.values) ...[doc.rights.add, ?doc.rights.change, ?doc.rights.delete],
        },
      );
      await open(tester, moneyShop(person: person));
      await _openOne(tester, Doc.receipt);
      for (final one in ['Edit', 'Delete', 'New Receipt']) {
        expect(find.text(one), findsNothing, reason: one);
      }
      expect(find.text('Share PDF'), findsOneWidget);
    });

    testWidgets('is found by its days at an address of its own', (tester) async {
      final (site, _) = await open(tester, moneyShop());
      await openAll(tester, Doc.receipt);
      expect(find.text('Show older'), findsNothing);
      expect(site.askedFor(Doc.receipt.history), hasLength(1));
    });
  });

  group('allocations', () {
    Future<(Site, FakePhone)> start(WidgetTester tester, Json page, {Object? saves}) async {
      final answers = moneyShop(given: {'allocates': true});
      answers[allocated(Doc.receipt)] = at(page, {'editable': true, 'status': 'unallocated'}, saves: saves);
      final made = await open(tester, answers);
      await _openOne(tester, Doc.receipt);
      await tap(tester, 'Allocate');
      return made;
    }

    testWidgets('a receipt is put on two sales in one save', (tester) async {
      final (site, _) = await start(tester, allocations());
      await tester.tap(find.widgetWithText(TextButton, 'All').first);
      await tester.pumpAndSettle();
      expect(find.widgetWithText(TextField, '500'), findsOneWidget);
      await type(tester, 'Apply from this voucher', '750.50', last: true);
      expect(find.text('At most 500'), findsOneWidget);
      await type(tester, 'Apply from this voucher', '250.50', last: true);
      expect(find.text('500'), findsWidgets);
      await tap(tester, 'Save allocations');
      final body = paper(site, allocated(Doc.receipt));
      expect(body.remove('request_key'), posted(site, allocated(Doc.receipt)).headers[key]);
      expect(body, {
        'document_id': ['12', '13'],
        'initial_12': '0.00',
        'amount_12': '500.00',
        'initial_13': '0.00',
        'amount_13': '250.50',
        'reason': '',
      });
      expect(find.text('Allocations saved.'), findsOneWidget);
      expect(find.text('Receipt #41'), findsOneWidget);
    });

    testWidgets('a saved amount is changed only with a reason, and never past the voucher', (tester) async {
      final (site, _) = await start(
        tester,
        allocations(
          options: [option(12, mine: '100.00', limit: '2000.00')],
          available: '1150.50',
        ),
      );
      await tap(tester, 'Save allocations');
      expect(find.text('Nothing was changed.'), findsOneWidget);
      await type(tester, 'Apply from this voucher', '1500');
      await tap(tester, 'Save allocations');
      expect(find.textContaining('That is more than what is left on this voucher.'), findsOneWidget);
      await type(tester, 'Apply from this voucher', '');
      await tap(tester, 'Save allocations');
      expect(find.text('Enter a reason for the change.'), findsOneWidget);
      await type(tester, 'Reason for correction', 'wrong invoice');
      await tap(tester, 'Save allocations');
      expect(paper(site, allocated(Doc.receipt))['amount_12'], '0.00');
      expect(paper(site, allocated(Doc.receipt))['reason'], 'wrong invoice');
    });

    testWidgets('a refusal is told, and the amounts are read again', (tester) async {
      final refusal = {'success': false, 'status': 'error', 'message': 'An allocation has changed.'};
      final (site, _) = await start(tester, allocations(), saves: refusal);
      await type(tester, 'Apply from this voucher', '10');
      site.answers[allocated(Doc.receipt)] = at(
        allocations(
          options: [
            option(12, mine: '30.00'),
            option(13),
          ],
        ),
        {},
        saves: refusal,
      );
      await tap(tester, 'Save allocations');
      expect(find.text('An allocation has changed.'), findsOneWidget);
      expect(find.widgetWithText(TextField, '30'), findsOneWidget);
    });

    testWidgets('typed amounts are not lost without a question', (tester) async {
      await start(tester, allocations());
      await type(tester, 'Apply from this voucher', '10');
      await back(tester);
      expect(find.text('Leave without saving?'), findsOneWidget);
      await tap(tester, 'Leave');
      expect(find.text('Allocations'), findsNothing);
    });

    testWidgets('switched off, what stands can only be removed', (tester) async {
      final (site, _) = await start(
        tester,
        allocations(edit: false, remove: true, options: [option(12, mine: '100.00')]),
      );
      await tap(tester, 'Sale Invoice #12');
      await type(tester, 'Reason for correction', 'switched off');
      await tap(tester, 'Remove');
      expect(
        (paper(site, allocated(Doc.receipt))['initial_12'], paper(site, allocated(Doc.receipt))['amount_12']),
        ('100.00', '0.00'),
      );
    });

    testWidgets('a sale shows what stands on it, and who changed it', (tester) async {
      final answers = moneyShop();
      answers[lists] = {...carried(), 'allocates': true};
      answers[allocated(Doc.sale)] = at(
        allocations(
          edit: false,
          options: const [],
          active: [
            {'kind': 'receipt', 'id': 41, 'amount': '100.00'},
          ],
          history: [
            {'kind': 'receipt', 'id': 41, 'old': '0', 'new': '100', 'date': '2026-12-20', 'actor': 3, 'reason': 'why'},
          ],
        ),
        {'editable': false, 'status': 'partial'},
      );
      await open(tester, answers);
      await openAll(tester, Doc.sale);
      await tester.tap(find.textContaining('#41'));
      await tester.pumpAndSettle();
      await tap(tester, 'Part. Allocated');
      expect(find.text('Amount due'), findsOneWidget);
      expect(find.textContaining('User ID 3'), findsOneWidget);
      expect(find.text('Save allocations'), findsNothing);
      await tester.ensureVisible(find.text('Receipt #41').first);
      await tester.tap(find.text('Receipt #41').first);
      await tester.pumpAndSettle();
      expect(find.text('Share PDF'), findsOneWidget);
    });
  });

  group('an expense on stock', () {
    Map<String, Object?> answers(Json page, {Json available = const {'editable': true, 'status': 'unattached'}}) {
      final made = moneyShop(
        given: {'attaches': true},
        documents: {Doc.payment: voucher(Doc.payment, party: rent, amount: '100')},
      );
      made[attached(Doc.payment)] = at(
        page,
        available,
        saves: {
          'ok': true,
          'status': 'attached', // how much of it is, and not whether it was saved
          'message': 'Saved. Nothing was posted to the books.',
          'entry': {'id': 41},
        },
      );
      made['${attached(Doc.payment)}lookup/bills/'] = {
        'ok': true,
        'bills': [
          {
            'id': 7,
            'opening': false,
            'vendor': 'PRIME',
            'date': '2026-12-01',
            'total': 901,
            'pieces': 2,
            'expenses': 0,
          },
          {'id': 8, 'opening': true, 'vendor': null, 'date': '2026-12-01', 'total': 5, 'pieces': 0, 'expenses': 0},
        ],
      };
      made['${attached(Doc.payment)}lookup/preview/'] = {
        'ok': true,
        'shares': [
          {'serial': 'P1', 'item_name': 'PHONE X', 'purchase_cost': 450.5, 'share': 50},
          {'serial': 'P2', 'item_name': 'PHONE X', 'purchase_cost': 450.5, 'share': 50},
        ],
      };
      made['${attached(Doc.payment)}lookup/serials/'] = (http.Request request) => {
        'ok': true,
        'serials': [
          for (final one in ((jsonDecode(request.body) as Json)['serials'] as List).cast<String>())
            one.startsWith('P')
                ? {
                    'entered': one,
                    'found': true,
                    'serial': one,
                    'item_name': 'PHONE X',
                    'bill_id': 7,
                    'opening': false,
                    'state': 'sold',
                  }
                : {'entered': one, 'found': false, 'serial': null},
        ],
      };
      return made;
    }

    testWidgets('is offered after a new one, and goes on a whole bill', (tester) async {
      final (site, _) = await _start(tester, answers(expense()), 'Pay Money');
      await pickIn(tester, 'Party Name', rent);
      await type(tester, 'Amount', '100');
      await tap(tester, 'Save Payment');
      expect(find.text('Attach this expense to stock?'), findsOneWidget);
      await tap(tester, 'Attach to stock');
      await tap(tester, 'Attach to this bill');
      expect(find.text('Find the bill and tap it.'), findsOneWidget);
      await type(tester, 'Bill number, vendor, date or any serial on the bill', 'pri');
      expect(find.textContaining('This bill has no serials.'), findsOneWidget);
      await tap(tester, 'Purchase bill #7');
      expect(find.widgetWithText(TextField, '100'), findsOneWidget);
      expect(find.text('Share of this expense'), findsOneWidget);
      await tap(tester, 'By purchase value');
      await tap(tester, 'Attach to this bill');
      final body = written(site, attached(Doc.payment));
      expect(body['links'], [
        {'target': 'bill', 'id': 7, 'amount': '100.00', 'share_method': 'value', 'expected': '0.00'},
      ]);
      expect(body['request_key'], posted(site, attached(Doc.payment)).headers[key]);
      expect(find.text('Saved. Nothing was posted to the books.'), findsOneWidget);
    });

    testWidgets('can wait', (tester) async {
      await _start(tester, answers(expense()), 'Pay Money');
      await pickIn(tester, 'Party Name', rent);
      await type(tester, 'Amount', '100');
      await tap(tester, 'Save Payment');
      await tap(tester, 'Not now');
      expect(find.text('Attach this expense to stock?'), findsNothing);
      expect(find.text('Attach to stock'), findsOneWidget);
    });

    testWidgets('is split over serials', (tester) async {
      final (site, _) = await open(tester, answers(expense()));
      await _openOne(tester, Doc.payment);
      await tap(tester, 'Attach to stock');
      await tap(tester, 'Serials');
      await serials(tester, 'P1\nP2\nP3\nNOBODY');
      expect(find.textContaining('Not found: NOBODY'), findsOneWidget);
      await type(tester, 'Amount', '100');
      expect(find.widgetWithText(TextField, '33.34'), findsOneWidget);
      await tap(tester, 'For each serial');
      await tap(tester, 'Attach to these serials');
      expect(find.text('That is more than what is left on this voucher.'), findsWidgets);
      await tap(tester, 'Split over the serials');
      await tap(tester, 'Attach to these serials');
      expect(
        [for (final one in written(site, attached(Doc.payment))['links'] as List) (one as Json)['amount']],
        ['33.34', '33.33', '33.33'],
      );
    });

    testWidgets('what is attached is changed with a reason', (tester) async {
      final page = expense(
        add: false,
        remaining: '0.00',
        links: [
          {
            'target': 'bill',
            'bill_id': 7,
            'opening': false,
            'pieces': 2,
            'amount': 100.0,
            'share_method': 'equal',
            'source': 'manual',
          },
        ],
      );
      final (site, _) = await open(tester, answers(page, available: {'editable': true, 'status': 'attached'}));
      await _openOne(tester, Doc.payment);
      await tap(tester, 'Attached to stock');
      await press(tester, 'Remove Purchase bill #7');
      await tap(tester, 'Save changes');
      expect(find.text('Enter a reason for the change.'), findsOneWidget);
      await type(tester, 'Reason for the change', 'other bill');
      await tap(tester, 'Save changes');
      expect(written(site, attached(Doc.payment))['links'], [
        {'target': 'bill', 'id': 7, 'share_method': 'equal', 'amount': '0.00', 'expected': '100.00'},
      ]);
    });

    testWidgets('is on the bill, with the final cost', (tester) async {
      final made = moneyShop();
      made[listsOf(Doc.purchase)] = {...buying(), 'costs': true};
      made['/landed-cost/lookup/bill-cost/7/'] = {
        'ok': true,
        'expenses': [
          {
            'expense_party': rent,
            'voucher_kind': 'payment',
            'voucher_id': 41,
            'reference_no': 'PAY-41',
            'posted_on': '2026-12-20',
            'source': 'manual',
            'target': 'bill',
            'serial': null,
            'share_method': 'equal',
            'amount': 100,
          },
        ],
        'serials': [
          {
            'serial': 'P1',
            'item_name': 'PHONE X',
            'purchase_cost': 450.5,
            'expenses': 50,
            'final_cost': 500.5,
            'state': 'sold',
          },
          {
            'by_quantity': true,
            'serial': 'Each of 3',
            'item_name': 'CABLE',
            'purchase_cost': 10,
            'expenses': 1,
            'final_cost': 11,
            'state': '3 in stock',
          },
        ],
        'purchase_total': 901,
        'expense_total': 100,
        'final_total': 1001,
      };
      await open(tester, made);
      await openOne(tester, Doc.purchase);
      expect(find.text('1,001'), findsOneWidget);
      await tap(tester, 'Final cost of each serial');
      expect(find.text('500.50'), findsOneWidget);
      expect(find.text('3 in stock'), findsOneWidget);
      await tap(tester, rent);
      expect(find.text('Payment #41'), findsOneWidget);
    });
  });

  group('from the figures', () {
    /// The page down to the first line with that button.
    Future<void> down(WidgetTester tester, String tip) async {
      for (var i = 0; i < 40 && find.byTooltip(tip).evaluate().isEmpty; i++) {
        await tester.drag(find.byType(CustomScrollView).first, const Offset(0, -200));
        await tester.pumpAndSettle();
      }
    }

    testWidgets('who owes money is received from with one tap', (tester) async {
      await open(tester, {...moneyShop(), ...website(all())});
      await down(tester, 'Receive');
      await press(tester, 'Receive');
      expect(find.text('Save Receipt'), findsOneWidget);
      expect(find.byTooltip('Edit'), findsOneWidget); // its party is in it
    });

    testWidgets('only by who may receive', (tester) async {
      await open(tester, {
        ...moneyShop(),
        ...website(all(without: {'create_receipt'})),
      });
      await down(tester, 'Buy');
      expect(find.byTooltip('Receive'), findsNothing);
      expect(find.byTooltip('Buy'), findsWidgets);
    });
  });
}

/// A new one, from the button in the middle.
Future<(Site, FakePhone)> _start(WidgetTester tester, Map<String, Object?> answers, String what) async {
  final made = await open(tester, answers);
  await tab(tester, 'New');
  await tap(tester, what);
  return made;
}

Future<void> _openOne(WidgetTester tester, Doc doc) async {
  await openAll(tester, doc);
  await tester.tap(find.textContaining('#41'));
  await tester.pumpAndSettle();
}
