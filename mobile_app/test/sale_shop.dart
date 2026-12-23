/// A made-up shop that sells: what the website answers about sales, and what a
/// finger does on their pages.
library;

import 'dart:convert';

import 'package:financee_go/api.dart' show Json;
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:material_ui/material_ui.dart';

import 'fakes.dart';
import 'open.dart';

const save = '/sale/sales/';
const settle = '/mobile/api/settle/';
const opened = '/sale/get-sale/';
const lookup = '/sale/bulk-lookup/';
const history = '/sale/get-sale-summary/';
const lists = '/mobile/api/screen/sale/';
const details = '/sale/invoice-pdf/';

const key = 'x-financee-go-key', version = 'x-financee-go-version';

/// Someone who sells, and sees nothing else.
Json seller({
  String stock = 'serial',
  String owner = 'owner-sara',
  Set<String> rights = const {'view_sale', 'create_sale', 'update_sale', 'delete_sale', 'view_party'},
  Map<String, bool> features = const {'sales': true, 'pdf_export.documents': true},
  bool readOnly = false,
}) => {
  ...signedIn,
  'today': '2026-12-22',
  'stock': stock,
  'owner': owner,
  'scope': 'scope of $owner',
  'rights': ['use_mobile_app', ...rights],
  'features': features,
  'pages': {'sale': save},
  'read_only': readOnly,
};

const byQuantity = [
  {'item_name': 'CABLE', 'in_stock': 0},
  {'item_name': 'CHARGER', 'in_stock': 5},
  {'item_name': 'GLASS', 'in_stock': 40},
];
const texts = [
  {'text_id': 1, 'title': 'Warranty', 'body': 'One year.', 'on_new_sales': true},
  {'text_id': 2, 'title': 'No refund', 'body': 'Goods sold\nare not taken back.', 'on_new_sales': false},
];
const banks = [
  {'key': 'k:20', 'name': 'HBL BANK'},
  {'key': 'k:21', 'name': 'MEEZAN BANK'},
];

Json carried({
  List<String>? parties = const ['AL NOOR MOBILE', 'FALCON MOBILES', 'NOOR AL BAHAR'],
  List<Json> items = const [],
  List<Json> banks = const [],
  List<Json>? texts,
}) => {'status': 'success', 'parties': parties, 'items': items, 'banks': banks, 'texts': texts};

const _stock = {'A1': 'PHONE X', 'A2': 'PHONE X', 'A3': 'PHONE X', 'B1': 'CASE'};

Object? _lookup(http.Request request) {
  final asked = ((jsonDecode(request.body) as Json)['serials'] as List).cast<String>();
  return {
    'success': true,
    'groups': [
      for (final item in {for (final serial in asked) ?_stock[serial]})
        {
          'item_name': item,
          'serials': [
            for (final serial in asked)
              if (_stock[serial] == item) serial,
          ],
        },
    ],
    'invalid': [
      for (final serial in asked)
        if (!_stock.containsKey(serial)) {'serial': serial, 'reason': "Serial '$serial' was sold to OMAR."},
    ],
  };
}

Json line({String item = 'PHONE X', Object price = 1450.5, List<String> serials = const ['A1', 'A2']}) => {
  'item_name': item,
  'qty': serials.length,
  'unit_price': price,
  'serials': serials,
};

Json document({
  int id = 41,
  String party = 'AL NOOR MOBILE',
  List<Json>? items,
  List<Json> payments = const [],
  Json? notes,
  String note = '',
}) {
  final rows = items ?? [line()];
  return {
    'sales_invoice_id': id,
    'Party': party,
    'invoice_date': '2026-12-20',
    'total_amount': rows.fold<double>(0, (sum, row) => sum + (row['unit_price'] as num) * (row['qty'] as num)),
    'description': note,
    'created_by': 'sara',
    'items': rows,
    'walk_in_payments': payments,
    'pdf_notes': ?notes,
  };
}

/// What a save, or the question what became of it, answers when it is saved.
Json saved(Json? document, {int id = 41, String version = 'v1'}) => {
  'success': true,
  'status': 'success',
  'message': 'Sale saved',
  'sale_id': id,
  'entry': {'id': id, 'document': document, 'version': document == null ? null : version},
};
Json settled(Json? document) => {'status': 'success', 'saved': true, 'entry': saved(document)['entry']};
const neverSaved = {'status': 'success', 'saved': false};

Map<String, Object?> shop({Json? person, Json? given, Json? sale}) => {
  start: person ?? seller(),
  lists: given ?? carried(),
  lookup: _lookup,
  save: saved(sale ?? document()),
  opened: Told(sale ?? document(), version: 'v1'),
  history: [
    {'sales_invoice_id': 41, 'invoice_date': '2026-12-20', 'customer': 'AL NOOR MOBILE', 'total_amount': 2901},
    {'sales_invoice_id': 40, 'invoice_date': '2026-12-19', 'customer': 'FALCON MOBILES', 'total_amount': 90},
  ],
  details: {
    'success': true,
    'company': {'name': 'Sample Mobile Traders', 'address': 'Hall Road', 'phone': '', 'email': ''},
    'customer': {'phone': '0300', 'address': 'Lahore'},
  },
  '/activity/record/': {'status': 'success'},
};

Json sent(Site site, String path) => jsonDecode(site.askedFor(path).last.body) as Json;
int asked(Site site, String path) => site.askedFor(path).length;

Json kept(FakePhone phone) => (jsonDecode(phone.kept!) as Json)['entries'] as Json;

/// The invoice the website's script was given to draw.
Json paper(Json made) => ((made['drawn']! as List).last as List).single as Json;

Finder box(String label) => find.ancestor(of: find.text(label), matching: find.byType(TextField));

Future<void> type(WidgetTester tester, String label, String text, {bool last = false}) async {
  final into = last ? box(label).last : box(label).first;
  await tester.ensureVisible(into);
  await tester.enterText(into, text);
  await tester.pumpAndSettle();
}

Future<void> serials(WidgetTester tester, String text) async {
  await type(tester, 'Type a serial, or paste a list', text);
  await tap(tester, 'Add');
}

/// The New Sale page, from Home.
Future<void> newSale(WidgetTester tester) async {
  await tester.tap(find.widgetWithText(FilledButton, 'Sale'));
  await tester.pumpAndSettle();
}

Future<void> customer(WidgetTester tester, [String name = 'AL NOOR MOBILE']) async {
  await type(tester, 'Customer / Party', name.substring(0, 4).toLowerCase());
  await tap(tester, name);
}

/// A sale of two pieces to Al Noor Mobile, ready to be saved.
Future<void> fill(WidgetTester tester) async {
  await newSale(tester);
  await customer(tester);
  await serials(tester, 'A1\nA2');
  await type(tester, 'Unit Price', '1,450.50');
}

/// The page of a saved sale, by way of all of them.
Future<void> openSaved(WidgetTester tester, [int number = 41]) async {
  await tab(tester, 'All');
  await tap(tester, 'Sales');
  await tap(tester, '#$number · 20 December 2026');
}

Future<void> press(WidgetTester tester, String tooltip) async {
  await tester.tap(find.byTooltip(tooltip).last);
  await tester.pumpAndSettle();
}
