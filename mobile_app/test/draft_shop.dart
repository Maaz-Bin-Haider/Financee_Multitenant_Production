/// A made-up shop that holds pieces for its customers and ships stock between
/// two places: what the website answers about these.
library;

import 'dart:convert';

import 'package:financee_go/api.dart' show Json;
import 'package:financee_go/unsaved.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;

import 'fakes.dart';
import 'open.dart';
import 'sale_shop.dart';
import 'stock_shop.dart' show listsOf, released, savedAs;

const oneSerial = '/draft/serial/lookup/', oneBack = '/draft/return/serial/lookup/';
const pendingAt = '/draft/pending/';
const locationSave = '/stock-locations/locations/save/', shipCheck = '/stock-locations/lookup/serials/';

String stepAt(String step, [int number = 5]) => '/stock-locations/transfers/$number/$step/';
String whereAt(String screen) => '/stock-locations/lookup/sale-serials/$screen/';

final _docs = [
  for (final doc in Doc.values)
    if (doc.within != null) doc,
];

/// Someone who may do everything with drafts and transfers.
Json holder({Set<String> without = const {}, Set<String> off = const {}, bool readOnly = false}) {
  final person = seller(readOnly: readOnly);
  return {
    ...person,
    'rights': [
      ...{
        ...person['rights'] as List,
        for (final doc in _docs) ...['view_${doc.key}', doc.rights.add, ?doc.rights.change, ?doc.rights.delete],
        'view_draft_invoice',
        'view_stock_transfer',
        'receive_stock_transfer',
        'manage_stock_locations',
      }.difference(without),
    ],
    'features': {
      ...person['features'] as Json,
      for (final one in ['draft_invoices', 'pdf_export.reports', 'excel_export']) one: true,
      for (final one in off) one: false,
    },
    'pages': {
      ...person['pages'] as Json,
      for (final page in ['draft', 'confirm', 'draft_return', 'pending', 'stock_locations'])
        if (!without.contains('page $page')) page: '/website/$page/',
    },
    'scripts': {
      'pdf': ['/static/js/report_pdf.js', '/static/js/draft_reports.js'],
      'csv': ['/static/js/draft_reports.js'],
    },
  };
}

// ── Drafts ───────────────────────────────────────────────────────

Json held({
  String item = 'PHONE X',
  Object? rate = 1450.5,
  Map<String, Object?> reserved = const {'A1': 1200, 'A2': 1500},
  List<String> converted = const [],
  List<String> gone = const [],
}) => {
  'item_name': item,
  'qty': reserved.length,
  'original_qty': reserved.length + converted.length + gone.length,
  'unit_price': rate,
  'serials': reserved.isEmpty ? null : [...reserved.keys],
  'reserved_details': [
    for (final MapEntry(:key, :value) in reserved.entries) {'serial': key, 'unit_cost': value},
  ],
  'converted_serials': converted.isEmpty ? null : converted,
  'released_serials': gone.isEmpty ? null : gone,
};

Json draft({
  int id = 21,
  String status = 'Open',
  String? label,
  List<Json>? items,
  List<int>? invoices,
  String note = '',
}) {
  final rows =
      items ??
      [
        held(),
        held(item: 'CASE', rate: null, reserved: const {'B1': 90}),
      ];
  int count(String which) => rows.fold(0, (sum, row) => sum + ((row[which] as List?)?.length ?? 0));
  return {
    'draft_invoice_id': id,
    'Party': 'AL NOOR MOBILE',
    'draft_date': '2026-12-20',
    'status': status,
    'status_label': label ?? status,
    'description': note,
    'created_by': 'sara',
    'reserved_units': count('serials'),
    'converted_units': count('converted_serials'),
    'invoices': invoices,
    'items': rows,
  };
}

/// As [draft], in the list of all of them.
Json listed({int id = 21, String label = 'Open', int reserved = 3, int unpriced = 0, int days = 2}) => {
  'draft_invoice_id': id,
  'draft_date': '2026-12-20',
  'customer': 'AL NOOR MOBILE',
  'status': 'Open',
  'status_label': label,
  'reserved_units': reserved,
  'converted_units': 0,
  'released_units': 0,
  'indicative_value': 2901,
  'unpriced_lines': unpriced,
  'days_outstanding': days,
};

Json cameBack({int id = 31}) => {
  'draft_return_id': id,
  'sales_return_id': 12,
  'draft_invoice_id': 21,
  'Party': 'AL NOOR MOBILE',
  'return_date': '2026-12-20',
  'total_amount': 1450.5,
  'description': '',
  'created_by': 'sara',
  'items': [
    {'item_name': 'PHONE X', 'serial_number': 'S1', 'sold_price': 1450.5},
  ],
};

const pendingReport = {
  'rows': [
    {
      'draft_invoice_id': 21,
      'draft_date': '2026-11-01',
      'customer': 'AL NOOR MOBILE',
      'status_label': 'Open',
      'reserved_units': 3,
      'unpriced_units': 1,
      'indicative_value': 2901,
      'days_outstanding': 51,
      'is_aged': true,
    },
    {
      'draft_invoice_id': 22,
      'draft_date': '2026-12-20',
      'customer': 'FALCON MOBILES',
      'status_label': 'Open',
      'reserved_units': 1,
      'unpriced_units': 1,
      'indicative_value': 0,
      'days_outstanding': 2,
      'is_aged': false,
    },
  ],
  'summary': {
    'draft_count': 2,
    'customer_count': 2,
    'reserved_units': 4,
    'indicative_value': 2901,
    'unpriced_units': 2,
    'aged_drafts': 1,
    'age_warning_days': 30,
  },
};

String _serialIn(http.Request request) => (jsonDecode(request.body) as Json)['serial'] as String;

Object? _free(http.Request request) => switch (_serialIn(request)) {
  'A1' ||
  'A2' ||
  'A3' => {'success': true, 'item_name': 'PHONE X', 'purchase_price': 1200, 'current_status': 'In Stock'},
  'B1' => {'success': true, 'item_name': 'CASE', 'purchase_price': 90, 'current_status': 'In Stock'},
  'H1' => {
    'success': false,
    'reserved': true,
    'reserved_for': 'FALCON MOBILES',
    'reserved_draft_id': 8,
    'message': 'Reserved for FALCON MOBILES on draft #8.',
  },
  _ => {'success': false, 'message': 'Not in stock.'},
};

Object? _sold(http.Request request) => switch (_serialIn(request)) {
  final serial && ('S1' || 'S2' || 'T1') => {
    'success': true,
    'item_name': 'PHONE X',
    'sold_price': 1450.5,
    'customer_name': serial == 'T1' ? 'FALCON MOBILES' : 'AL NOOR MOBILE',
    'draft_invoice_id': 21,
  },
  _ => {'success': false, 'message': 'This serial was not sold from a draft.'},
};

Map<String, Object?> draftShop({Json? person, Json? saved, bool places = false, List<Json> releases = const []}) {
  final document = saved ?? draft();
  Told read(Json? body, String within) => Told({'success': true, within: body}, version: 'v1');
  Json done(Doc doc, Json document, String message) => savedAs(doc, document, version: 'v2', message: message);
  return {
    ...shop(person: person ?? holder()),
    listsOf(Doc.draft): {
      'status': 'success',
      'parties': ['AL NOOR MOBILE', 'FALCON MOBILES'],
      'places': places,
    },
    listsOf(Doc.confirm): {'status': 'success', 'places': places},
    listsOf(Doc.draftReturn): {'status': 'success', 'parties': <String>[], 'releases': releases.isNotEmpty},
    released('draft'): {'success': true, 'releases': releases},
    oneSerial: _free,
    oneBack: _sold,
    Doc.draft.open: read(document, 'draft'),
    Doc.draft.save: done(Doc.draft, document, 'Draft invoice #21 saved.'),
    Doc.draft.remove: {
      'success': true,
      'message': 'Draft invoice deleted.',
      'entry': {'id': 21, 'document': null},
    },
    Doc.draft.history: {
      'success': true,
      'drafts': [
        listed(),
        listed(id: 20, label: 'Converted', reserved: 0),
        listed(id: 19, unpriced: 1, reserved: 1, days: 45),
      ],
    },
    '/draft/release/': done(
      Doc.draft,
      draft(
        items: [
          held(reserved: const {'A1': 1200}, gone: const ['A2']),
        ],
      ),
      '1 serial(s) released.',
    ),
    '/draft/cancel/': done(
      Doc.draft,
      draft(
        status: 'Cancelled',
        items: [
          held(reserved: const {}, gone: const ['A1']),
        ],
      ),
      'Draft cancelled; 3 serial(s) released.',
    ),
    Doc.confirm.save: done(
      Doc.draft,
      draft(
        label: 'Partially Converted',
        invoices: const [41],
        items: [
          held(reserved: const {'A2': 1500}, converted: const ['A1']),
        ],
      ),
      'Sale invoice 41 created from this draft.',
    ),
    Doc.draftReturn.open: read(cameBack(), 'draft_return'),
    Doc.draftReturn.save: done(Doc.draftReturn, cameBack(), 'Confirmed draft return #31 saved.'),
    Doc.draftReturn.remove: {
      'success': true,
      'message': 'Confirmed draft return deleted.',
      'entry': {'id': 31, 'document': null},
    },
    Doc.draftReturn.history: {
      'success': true,
      'returns': [
        {
          'draft_return_id': 31,
          'return_date': '2026-12-20',
          'customer': 'AL NOOR MOBILE',
          'draft_invoice_id': 21,
          'total_amount': 1450.5,
        },
      ],
    },
    pendingAt: pendingReport,
    for (final screen in ['sale', 'draft', 'convert']) whereAt(screen): _where,
  };
}

/// A1 is on its way to the second shop, everything else is in the first.
Object? _where(http.Request request) => {
  'ok': true,
  'serials': [
    for (final serial in ((jsonDecode(request.body) as Json)['serials'] as List).cast<String>())
      {
        'entered': serial,
        'found': serial != 'Z9',
        'serial': serial,
        'state': 'in_stock',
        'location': 'Main Shop',
        'in_shipping': serial == 'A1',
        if (serial == 'A1') ...{'transfer_no': 'TR-12', 'to_location': 'Second Shop'},
      },
  ],
};

// ── Stock locations ──────────────────────────────────────────────

Json location(int id, String name, {bool active = true, int pieces = 4, int leaving = 0, int arriving = 0}) => {
  'id': id,
  'name': name,
  'active': active,
  'default': id == 1,
  'starting': id == 1,
  'pieces': pieces,
  'leaving': leaving,
  'arriving': arriving,
};

final twoShops = [location(1, 'Main Shop', leaving: 2), location(2, 'Second Shop', arriving: 2)];

/// Transfer 5, which is called TR-12, with its pieces in these states.
Json transfer({Map<String, String> states = const {'A1': 'in_shipping', 'A2': 'in_shipping'}, String note = ''}) {
  int count(String state) => states.values.where((one) => one == state).length;
  final waiting = count('in_shipping'), received = count('received');
  return {
    'id': 5,
    'transfer_no': 'TR-12',
    'from_id': 1,
    'from': 'Main Shop',
    'to_id': 2,
    'to': 'Second Shop',
    'ship_date': '2026-12-20',
    'note': note,
    'created_by': 'sara',
    'created_at': '2026-12-20T10:00:00',
    'status': waiting > 0
        ? 'in_shipping'
        : received > 0
        ? 'received'
        : 'cancelled',
    'pieces': states.length,
    'waiting': waiting,
    'received': received,
    'cancelled': count('cancelled'),
    'dropped': count('removed'),
    'can_add': received == 0 && waiting > 0,
    'lines': [
      for (final MapEntry(:key, :value) in states.entries)
        {
          'serial': key,
          'item_name': 'PHONE X',
          'state': value,
          'sold': false,
          'received_on': value == 'received' ? '2026-12-21' : null,
          'received_by': value == 'received' ? 'bilal' : null,
        },
    ],
  };
}

/// Z… is nobody's, W… is in the second shop, G… is sold and M… on another way.
Object? _shippable(http.Request request) => {
  'ok': true,
  'serials': [
    for (final serial in ((jsonDecode(request.body) as Json)['serials'] as List).cast<String>())
      {
        'entered': serial,
        'found': !serial.startsWith('Z'),
        if (!serial.startsWith('Z')) ...{
          'serial': serial.toUpperCase(),
          'item_name': 'PHONE X',
          'state': serial.startsWith('G') ? 'sold' : 'in_stock',
          'location_id': serial.startsWith('W') ? 2 : 1,
          'location': serial.startsWith('W') ? 'Second Shop' : 'Main Shop',
          'in_shipping': serial.startsWith('M'),
          'transfer_no': serial.startsWith('M') ? 'TR-9' : null,
        },
      },
  ],
};

Map<String, Object?> places({
  Json? person,
  Json? saved,
  List<Json>? locations,
  bool enabled = true,
  bool ships = true,
  bool receives = true,
  bool moves = true,
}) {
  final document = saved ?? transfer(), sites = locations ?? twoShops;
  Json done(Json document) => {
    'ok': true,
    'transfer': document,
    'locations': sites,
    'entry': {'id': 5, 'document': document, 'version': 'v2'},
  };
  return {
    ...shop(person: person ?? holder()),
    listsOf(Doc.transfer): {
      'status': 'success',
      'enabled': enabled,
      'manages': enabled,
      'locations': sites,
      'transfers': moves ? {'can_ship': ships, 'can_receive': receives, 'company': 'X', 'limit': 200} : null,
    },
    Doc.transfer.history: (http.Request request) => {
      'ok': true,
      'transfers': [
        if ((request.url.queryParameters['status'] ?? document['status']) == document['status'])
          {...document}..remove('lines'),
      ],
    },
    Doc.transfer.openAt(5): Told({'ok': true, 'transfer': document}, version: 'v1'),
    Doc.transfer.save: done(document),
    shipCheck: _shippable,
    stepAt('receive'): done(transfer(states: const {'A1': 'received', 'A2': 'in_shipping'})),
    stepAt('undo'): done(transfer()),
    stepAt('cancel'): done(transfer(states: const {'A1': 'cancelled', 'A2': 'in_shipping'})),
    stepAt('add'): done(transfer(states: const {'A1': 'in_shipping', 'A2': 'in_shipping', 'A3': 'in_shipping'})),
    stepAt('update'): done(transfer(note: 'By van')),
    locationSave: {
      'ok': true,
      'locations': [...sites, location(3, 'Store', pieces: 0)],
    },
  };
}

/// A place of the menus, from Home.
Future<void> menu(WidgetTester tester, String name) async {
  await tab(tester, 'All');
  await tap(tester, name);
}
