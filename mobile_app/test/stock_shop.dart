/// A made-up shop that buys, takes back and loads its opening stock: what the
/// website answers about these, and what a finger does on their pages.
library;

import 'dart:convert';

import 'package:financee_go/api.dart' show Json;
import 'package:financee_go/unsaved.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;

import 'fakes.dart';
import 'open.dart';
import 'sale_shop.dart';

const purchased = '/purchase/check-serials/';
const loaded = '/opening-stock/api/check-serials/';
const freight = '/landed-cost/lookup/bill-shipping/7/';
const equity = '/opening-stock/api/obe-status/';
const move = '/opening-stock/api/reclassify/';

String placeOf(String screen, int number) => '/stock-locations/lookup/bill/$screen/$number/';
String released(String side) => '/invoice-allocations/return-preview/$side/';
String listsOf(Doc doc) => '/mobile/api/screen/${doc.key}/';

/// The documents of this shop: it has no drafts and one location only.
final stocked = [
  for (final doc in Doc.values)
    if (doc.within == null) doc,
];

/// Someone who may do everything with stock.
Json keeper({String stock = 'serial', Set<String> without = const {}, bool pdf = true, Set<String> also = const {}}) =>
    {
      ...seller(stock: stock),
      'rights': [
        'use_mobile_app',
        'view_party',
        ...{
          for (final doc in stocked) ...['view_${doc.key}', doc.rights.add, ?doc.rights.change, ?doc.rights.delete],
          'reclassify_opening_balance',
          ...also,
        }.difference(without),
      ],
      'features': {
        for (final doc in stocked) doc == Doc.sale ? 'sales' : '${doc.key}s': true,
        'opening_stock': true,
        'contra': true,
        'pdf_export.documents': pdf,
      },
      'pages': {for (final doc in stocked) doc.key: doc.save},
    };

const shops = {
  'screen': 'purchase',
  'locations': [
    {'id': 1, 'name': 'Main Shop'},
    {'id': 2, 'name': 'Second Shop'},
  ],
  'default_id': 1,
};

Json shippingBy({String kind = 'cash', String? party, bool cash = true, bool bank = true}) => {
  'shipping_party': 'TRANSPORT',
  'default': {'kind': kind, 'party': party},
  'banks': ['HBL BANK', 'MEEZAN BANK'],
  'can': {'cash': cash, 'bank': bank},
};

Json buying({
  List<String>? parties = const ['METRO DISTRIBUTORS', 'PRIME WHOLESALE'],
  List<String>? names = const ['CABLE', 'CHARGER', 'PHONE X'],
  List<Json> items = const [],
  Json? location,
  Json? shipping,
}) => {
  'status': 'success',
  'parties': parties,
  'names': names,
  'items': items,
  'location': location,
  'shipping': shipping,
};

Json came({
  String item = 'PHONE X',
  Object price = 450.5,
  Map<String, String?> serials = const {'P1': 'All Ok', 'P2': 'Scratched'},
  int? qty,
}) => {
  'item_name': item,
  'qty': qty ?? serials.length,
  'unit_price': price,
  if (qty == null)
    'serials': [
      for (final MapEntry(:key, :value) in serials.entries) {'serial': key, 'comment': value},
    ],
};

double _sum(List<Json> rows) =>
    rows.fold(0, (sum, row) => sum + (row['unit_price'] as num).toDouble() * (row['qty'] as num));

Json bill({int id = 7, String party = 'PRIME WHOLESALE', List<Json>? items, String note = ''}) => {
  'purchase_invoice_id': id,
  'Party': party,
  'invoice_date': '2026-12-20',
  'total_amount': _sum(items ?? [came()]),
  'description': note,
  'created_by': 'sara',
  'items': items ?? [came()],
};

Json load({int id = 3, String? vendor, List<Json>? items}) => {
  'opening_stock_id': id,
  'vendor': vendor,
  'as_of_date': '2026-12-20',
  'total_cost': _sum(items ?? [came()]),
  'created_by': 'sara',
  'items':
      items ??
      [
        {
          'item_name': 'PHONE X',
          'qty': 2,
          'unit_price': 450.5,
          'serials': [
            {'serial': 'P1', 'comment': 'All Ok', 'in_stock': true},
            {'serial': 'P2', 'comment': 'Scratched', 'in_stock': false},
          ],
        },
      ],
};

/// A saved return, of a customer's or to a vendor.
Json returned(
  Doc doc, {
  int id = 9,
  String? party,
  Map<String, Object> serials = const {'A1': 1450.5, 'A2': 1450.5},
  List<Json> lines = const [],
  List<Json> refunds = const [],
}) {
  final sale = doc == Doc.saleReturn;
  return {
    doc.number: id,
    sale ? 'Customer' : 'Vendor': party ?? (sale ? 'AL NOOR MOBILE' : 'PRIME WHOLESALE'),
    'return_date': '2026-12-20',
    'total_amount': 0,
    'description': '',
    'created_by': 'sara',
    'items': [
      for (final MapEntry(:key, :value) in serials.entries)
        {'item_name': 'PHONE X', sale ? 'sold_price' : 'unit_price': value, 'serial_number': key},
    ],
    'lines': lines,
    if (sale) 'walk_in_refunds': refunds,
  };
}

Json savedAs(Doc doc, Json document, {String version = 'v1', String message = 'Saved'}) => {
  'success': true,
  'status': 'success',
  'message': message,
  doc.sent: document[doc.number],
  'entry': {'id': document[doc.number], 'document': document, 'version': version},
};

/// The website's look at serials that come in: OLD… was here before, IN… is in
/// stock, and one like the system's own is left out of the answer.
Object? _comes(http.Request request) => {
  'success': true,
  'results': {
    for (final serial in ((jsonDecode(request.body) as Json)['serials'] as List).cast<String>())
      if (!serial.startsWith('AS-'))
        serial: {
          'status': serial.startsWith('OLD')
              ? 'ever_existed'
              : serial.startsWith('IN')
              ? 'in_stock'
              : 'ok',
          'label': '',
        },
  },
};

/// What can come back by quantity.
Json returnable(Doc doc, [List<(int, String, num?, int)>? rows]) {
  final sale = doc == Doc.saleReturn;
  return {
    'success': true,
    'lines': [
      for (final (number, item, price, left) in rows ?? const [(41, 'CHARGER', 300, 5), (40, 'CABLE', null, 2)])
        {
          sale ? 'invoice_id' : 'bill_id': number,
          sale ? 'invoice_date' : 'bill_date': '2026-12-20',
          'item_name': item,
          'returnable': left,
          'unit_price': price,
        },
    ],
  };
}

/// Answers the one address a return is asked, tried and saved at.
Object? Function(http.Request) returning(Doc doc, {Json? choices, Object? refund, Object? saves}) => (request) {
  final answers = {
    'returnable': choices ?? returnable(doc),
    'refund_preview': refund ?? {'success': true, 'refund': null},
  };
  return answers[(jsonDecode(request.body) as Json)['action']] ?? saves ?? savedAs(doc, returned(doc));
};

/// The shop of [keeper], whose saved documents are these.
Map<String, Object?> stockShop({
  Json? person,
  Json? given,
  Json? purchase,
  Json? opening,
  Json? sold,
  Json? sent,
  bool releases = false,
}) {
  final documents = {
    Doc.purchase: purchase ?? bill(),
    Doc.openingStock: opening ?? load(),
    Doc.saleReturn: sold ?? returned(Doc.saleReturn),
    Doc.purchaseReturn: sent ?? returned(Doc.purchaseReturn),
  };
  final parties = {
    Doc.saleReturn: ['AL NOOR MOBILE', 'FALCON MOBILES'],
    Doc.purchaseReturn: ['PRIME WHOLESALE'],
  };
  return {
    ...shop(person: person ?? keeper()),
    for (final MapEntry(key: doc, value: document) in documents.entries) ...{
      doc.open: Told(document, version: 'v1'),
      doc.save: savedAs(doc, document),
      doc.history: [
        {
          doc.number: document[doc.number],
          doc.dated: '2026-12-20',
          doc.partner: document[doc.partner] ?? document['Party'] ?? document['Customer'] ?? document['Vendor'],
          doc.amount: 901,
          if (doc == Doc.openingStock) ...{'unit_count': 2, 'in_stock_count': 1},
        },
      ],
    },
    for (final doc in [Doc.purchase, Doc.openingStock]) listsOf(doc): given ?? buying(),
    for (final doc in [Doc.saleReturn, Doc.purchaseReturn]) ...{
      listsOf(doc): {'status': 'success', 'parties': parties[doc], 'releases': releases},
      doc.save: returning(doc, saves: savedAs(doc, documents[doc]!)),
    },
    for (final serial in ['A1', 'A2', 'B1'])
      for (final page in ['saleReturn', 'purchaseReturn'])
        '/$page/lookup/$serial/': {
          'success': true,
          'item_name': serial == 'B1' ? 'CASE' : 'PHONE X',
          'item_price': serial == 'B1' ? 99.99 : 1450.5,
        },
    '/saleReturn/lookup/X9/': {'success': false, 'message': "The Serial 'X9' already exists in stock!"},
    '/saleReturn/lookup/X8/': {'success': false, 'message': 'Nobody bought this one.'},
    purchased: _comes,
    loaded: _comes,
    equity: {'needs_reclass': true, 'obe_equity_amount': 901},
  };
}

/// What was sent to save, and not the questions at the same address.
List<Json> saves(Site site, Doc doc) => [
  for (final request in site.askedFor(doc.save))
    if (jsonDecode(request.body) case final Json sent
        when !const {'returnable', 'refund_preview', 'delete'}.contains(sent['action']))
      sent,
];

/// A new one of a kind, from the page with all of them.
Future<void> fresh(WidgetTester tester, Doc doc) async {
  if (doc == Doc.openingStock) {
    await openAll(tester, doc);
    return tap(tester, 'Add Opening Stock');
  }
  await tab(tester, 'New');
  await tap(tester, switch (doc) {
    Doc.saleReturn => 'Sale Return',
    Doc.purchaseReturn => 'Purchase Return',
    _ => doc.fresh.now,
  });
}

/// The page with all of a kind.
Future<void> openAll(WidgetTester tester, Doc doc) async {
  await tab(tester, 'All');
  await tap(tester, switch (doc) {
    Doc.sale => 'Sales',
    Doc.purchase => 'Purchases',
    Doc.saleReturn => 'Sale Return',
    Doc.purchaseReturn => 'Purchase Return',
    Doc.openingStock => 'Opening Stock',
    Doc.receipt => 'Receive Money',
    Doc.payment => 'Pay Money',
    Doc.contra => 'Transfer Money',
    _ => throw ArgumentError(doc), // test/draft_shop.dart
  });
}

/// The page of the one saved document of a kind.
Future<void> openOne(WidgetTester tester, Doc doc, [int? number]) async {
  await openAll(tester, doc);
  final shown =
      number ??
      switch (doc) {
        Doc.purchase => 7,
        Doc.openingStock => 3,
        _ => 9,
      };
  await tester.tap(find.textContaining('#$shown · 20 December 2026'));
  await tester.pumpAndSettle();
}

Future<void> pickIn(WidgetTester tester, String label, String name, {bool last = false}) async {
  await type(tester, label, name.substring(0, 4).toLowerCase(), last: last);
  await tap(tester, name);
}

/// The serials of the line in front, on their own page.
Future<void> addSerials(WidgetTester tester, String text) async {
  await tap(tester, 'Add serials');
  await serials(tester, text);
  await tap(tester, 'Done');
}
