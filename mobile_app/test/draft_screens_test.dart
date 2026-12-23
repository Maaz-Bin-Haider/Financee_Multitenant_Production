/// Drafts as a finger meets them: held, invoiced, released, given back.
library;

import 'package:financee_go/language.dart' show ltr;
import 'package:financee_go/unsaved.dart' show Doc;
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import 'draft_shop.dart';
import 'open.dart';
import 'sale_shop.dart';
import 'stock_shop.dart' show pickIn, released;

const anyway = 'Yes, invoice it', raise = 'Raise Sale Invoice';

bool seen(String text) => find.text(text).evaluate().isNotEmpty;
bool part(String text) => find.textContaining(text).evaluate().isNotEmpty;

/// The page of saved draft 21.
Future<void> openDraft(WidgetTester tester) async {
  await menu(tester, 'Draft Invoices');
  await tap(tester, 'AL NOOR MOBILE', first: true);
}

void main() {
  setUpAll(realLetters);

  testWidgets('a new draft, from its customer to its proforma', (tester) async {
    final (site, phone) = await open(tester, draftShop(places: true));
    site.ticket = 'ticket-5';
    await tab(tester, 'New');
    await tap(tester, 'New Draft');
    await pickIn(tester, 'Customer', 'AL NOOR MOBILE');
    await serials(tester, 'A1\nA2\nB1\nH1');
    expect(part('H1: Reserved for FALCON MOBILES on draft #8.'), true);
    await seek(tester, find.text('Where this stock is'));
    expect(part('TR-12'), true);
    await type(tester, 'Expected Rate', '1450.50');
    expect((seen('Rs 2,901'), seen('3 pieces · 1 without a rate')), (true, true));
    await tap(tester, 'Save Draft');
    await tap(tester, 'Save Draft'); // one was left out, and is seen first
    expect(sent(site, Doc.draft.save)['items'], [
      {
        'item_name': 'PHONE X',
        'qty': 2,
        'unit_price': '1450.50',
        'serials': ['A1', 'A2'],
      },
      {
        'item_name': 'CASE',
        'qty': 1,
        'unit_price': null,
        'serials': ['B1'],
      },
    ]);
    expect(site.askedFor(Doc.draft.save).single.headers[key], hasLength(36));
    expect((seen('Draft invoice #21 saved.'), seen('Draft Invoice #21'), phone.kept), (true, true, null));
    expect(phone.documents.last['filename'], 'Proforma_21.pdf');
    await tap(tester, 'Share PDF');
    expect(asked(site, '/activity/record/'), 1);
  });

  testWidgets('a draft is shown for what it is, and offers what may be done with it', (tester) async {
    for (final (saved, rights, offered) in [
      (draft(), <String>{}, {raise, 'Edit', 'Release serials', 'Cancel draft', 'Delete'}),
      (draft(), {'update_draft_invoice', 'delete_draft_invoice', 'confirm_draft_invoice'}, <String>{}),
      (
        draft(
          label: 'Partially Converted',
          invoices: [41],
          items: [
            held(reserved: const {'A2': 1500}, converted: const ['A1']),
          ],
        ),
        <String>{},
        {raise, 'Release serials', 'Cancel draft'},
      ),
      (
        draft(
          status: 'Converted',
          invoices: [41],
          items: [
            held(reserved: const {}, converted: const ['A1', 'A2']),
          ],
        ),
        <String>{},
        <String>{},
      ),
      (
        draft(
          status: 'Cancelled',
          items: [
            held(reserved: const {}, gone: const ['A1', 'A2']),
          ],
        ),
        <String>{},
        <String>{},
      ),
    ]) {
      await open(
        tester,
        draftShop(
          person: holder(without: rights),
          saved: saved,
        ),
      );
      await openDraft(tester);
      expect(
        {
          for (final one in [raise, 'Edit', 'Release serials', 'Cancel draft', 'Delete'])
            if (seen(one)) one,
        },
        offered,
        reason: '${saved['status_label']} $rights',
      );
      expect(seen('Share PDF'), saved['reserved_units'] != 0);
      expect(seen('Sales Invoice #41') || seen('Sale #41') || part('#41'), saved['invoices'] != null);
      await tester.pumpWidget(const SizedBox());
    }
  });

  testWidgets('a part of a draft is invoiced, after both questions', (tester) async {
    final (site, phone) = await open(tester, draftShop());
    await openDraft(tester);
    await tap(tester, raise);
    expect(seen('Confirm Draft #21'), true);
    await tap(tester, raise);
    expect(seen('CASE: enter the agreed rate.'), true);
    await tap(tester, ltr('B1'));
    expect((seen('2 / 3 pieces') || part('2 / 3'), seen('Rs 2,901')), (true, true));
    expect(part('1 serial would sell below cost at this rate.'), true);
    await tap(tester, raise);
    expect((seen('1 serial below cost'), part('A2 — cost 1,500, selling 1,450.50')), (true, true));
    await tap(tester, 'Cancel');
    expect(asked(site, Doc.confirm.save), 0);
    await tap(tester, raise);
    await tap(tester, anyway);
    expect(part('1 piece stays reserved for later.'), true);
    await tap(tester, 'Raise invoice');
    final request = site.askedFor(Doc.confirm.save).single;
    expect(sent(site, Doc.confirm.save), {
      'draft_invoice_id': 21,
      'invoice_date': '2026-12-22',
      'items': [
        {
          'item_name': 'PHONE X',
          'qty': 2,
          'unit_price': '1450.50',
          'serials': ['A1', 'A2'],
        },
      ],
    });
    expect((request.headers[key]?.length, request.headers[version]), (36, 'v1'));
    expect((seen('Sale invoice 41 created from this draft.'), phone.kept), (true, null));
    expect(part('Partially Converted'), true);
    await back(tester);
    expect(seen('Draft Invoices'), true);
  });

  testWidgets('an invoice begun of one draft is not lost for another without a word', (tester) async {
    final (site, phone) = await open(tester, draftShop());
    await openDraft(tester);
    await tap(tester, raise);
    await tap(tester, ltr('A1'));
    await back(tester);
    expect(kept(phone).keys, ['confirm']);
    await tap(tester, raise);
    expect(tester.widget<CheckboxListTile>(find.widgetWithText(CheckboxListTile, ltr('A1'))).value, false);
    expect(asked(site, Doc.confirm.save), 0);
  });

  testWidgets('pieces are released, with the state the draft was opened in', (tester) async {
    final (site, _) = await open(tester, draftShop());
    await openDraft(tester);
    await tap(tester, 'Release serials');
    expect(
      tester
          .widget<ButtonStyleButton>(
            find.ancestor(of: find.text('Release (0)'), matching: find.bySubtype<ButtonStyleButton>()),
          )
          .enabled,
      false,
    );
    await tap(tester, ltr('A2'));
    await tap(tester, 'Release (1)');
    expect(part('They leave draft #21 and go back to free stock'), true);
    await tap(tester, 'Release serials', last: true);
    expect(sent(site, '/draft/release/'), {
      'draft_invoice_id': 21,
      'serials': ['A2'],
    });
    expect(site.askedFor('/draft/release/').single.headers[version], 'v1');
    expect((seen('1 serial(s) released.'), seen('Released')), (true, true));
  });

  testWidgets('a draft is cancelled, or deleted, and each is asked first', (tester) async {
    final (site, _) = await open(tester, draftShop());
    await openDraft(tester);
    await tap(tester, 'Cancel draft');
    await tap(tester, 'Keep it');
    expect(asked(site, '/draft/cancel/'), 0);
    await tap(tester, 'Delete');
    expect(part('Every reserved serial returns to free stock.'), true);
    await tap(tester, 'Yes, delete');
    expect((sent(site, Doc.draft.remove)['draft_invoice_id'], seen('Draft Invoices')), (21, true));
  });

  testWidgets('a change whose answer was lost is asked about, not made again', (tester) async {
    final answers = draftShop();
    answers['/draft/cancel/'] = 503;
    answers[settle] = {'status': 'success', 'saved': false};
    final (site, _) = await open(tester, answers);
    await openDraft(tester);
    await tap(tester, 'Cancel draft');
    site.offline = true;
    await tap(tester, 'Cancel draft', last: true);
    expect(seen('No answer from the server. The change may be saved already, or may not be.'), true);
    site.offline = false;
    await tap(tester, 'Ask now');
    expect((asked(site, '/draft/cancel/'), asked(site, settle) > 0), (1, true));
  });

  testWidgets('the list tells what is old, what has no price, and can be shared', (tester) async {
    final (_, phone) = await open(tester, draftShop());
    await menu(tester, 'Draft Invoices');
    expect((part('Converted'), seen('—')), (true, true));
    expect(phone.documents, isEmpty); // made once they are asked for
    await press(tester, 'Share');
    expect([for (final one in phone.documents) one['filename']], ['Draft_History.pdf']);
    await tester.pumpWidget(const SizedBox());
    await open(tester, draftShop(person: holder(off: {'pdf_export.documents'})));
    await menu(tester, 'Draft Invoices');
    expect(find.byTooltip('Share').evaluate(), isEmpty);
  });

  testWidgets('what is still pending, and each draft behind it', (tester) async {
    final (site, _) = await open(tester, draftShop());
    await menu(tester, 'Pending Drafts');
    expect((seen('1 draft has held stock for 30 days or more.'), part('51 days')), (true, true));
    await tap(tester, 'AL NOOR MOBILE');
    expect((seen('Draft Invoice #21'), asked(site, pendingAt)), (true, 1));
    await back(tester);
    await seek(tester, find.textContaining('2 days'));
  });

  testWidgets('what comes back of a draft is the first piece’s customer’s', (tester) async {
    final (site, phone) = await open(tester, draftShop());
    await menu(tester, 'Confirmed Draft Return');
    await tap(tester, 'New Return');
    expect(seen('Scan what comes back: the first piece says whose return it is.'), true);
    await serials(tester, 'S1\nT1');
    expect((seen('AL NOOR MOBILE'), part('but this return is for AL NOOR MOBILE')), (true, true));
    await tap(tester, 'Save Return');
    await tap(tester, 'Save Return');
    expect(sent(site, Doc.draftReturn.save), {
      'draft_return_id': null,
      'party_name': 'AL NOOR MOBILE',
      'return_date': '2026-12-22',
      'description': '',
      'serials': ['S1'],
    });
    expect((seen('Return saved successfully!'), phone.kept, seen('Share PDF')), (true, null, false));
    await tap(tester, 'Draft Invoice #21');
    expect(seen('Held for the customer'), true);
  });

  testWidgets('money given for a piece is released before it comes back', (tester) async {
    final (site, _) = await open(
      tester,
      draftShop(
        releases: [
          {'receipt_id': 5, 'invoice_id': 41, 'amount': '600.00', 'party': 'AL NOOR MOBILE'},
        ],
      ),
    );
    await menu(tester, 'Confirmed Draft Return');
    await tap(tester, 'New Return');
    await serials(tester, 'S1');
    await tap(tester, 'Save Return');
    expect((asked(site, released('draft')) > 0, asked(site, Doc.draftReturn.save)), (true, 0));
  });

  testWidgets('who may not see drafts finds none of them', (tester) async {
    final (_, _) = await open(
      tester,
      draftShop(person: holder(without: {'page draft', 'page pending', 'page draft_return', 'page confirm'})),
    );
    await tab(tester, 'All');
    expect({
      for (final one in ['Draft Invoices', 'Pending Drafts', 'Confirmed Draft Return'])
        if (seen(one)) one,
    }, isEmpty);
  });
}
