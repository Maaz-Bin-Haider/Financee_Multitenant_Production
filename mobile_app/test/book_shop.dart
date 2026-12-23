/// A made-up shop with its books: what the website answers about parties,
/// items, reports, invoices and linked expenses.
library;

import 'dart:convert';

import 'package:financee_go/api.dart' show Json;
import 'package:financee_go/screens/places.dart';
import 'package:financee_go/unsaved.dart';
import 'package:http/http.dart' as http;

import 'fakes.dart';
import 'open.dart';

const partyList = '/parties/parties-list/', partyAdd = '/parties/add-new-party/', partyOpen = '/parties/update-party/';
const itemList = '/items/items-list/', itemAdd = '/items/add-new-item/', itemOpen = '/items/update-item/';
const keptAt = '/items/stock-kept/', allocations = '/invoice-allocations/', linkedAt = '/landed-cost/lookup/report/';
const linkedLists = '/mobile/api/screen/list_linked_expenses/';
String report(String name) => '/accountsReports/$name/';
String invoiceAt(Doc doc, [int? number]) =>
    '/invoices-and-bills/${doc == Doc.sale ? 'sales' : 'purchases'}/${number ?? 'list'}/';

/// Someone who may do and see everything, on 22 December 2026.
Json bookkeeper({
  String stock = 'serial',
  Set<String> without = const {},
  Set<Place> hidden = const {},
  Map<String, bool> features = const {},
}) => {
  ...signedIn,
  'today': '2026-12-22',
  'stock': stock,
  'rights': [...everyRight.difference(without)],
  'features': {
    for (final part in ['sales', 'purchases', 'receipts', 'payments', 'contra', 'pdf_export.reports', 'excel_export'])
      part: true,
    ...features,
  },
  'pages': {
    for (final place in Place.values)
      if (!hidden.contains(place)) place.key: '/website/${place.key}/',
    'add_party': partyAdd,
    'add_item': itemAdd,
  },
  'scripts': {
    ...signedIn['scripts'] as Json,
    'table': ['/static/js/locale_pdf.js', '/static/js/locale_ui.js'],
    'ledger': ['/static/js/locale_pdf.js', '/static/js/detailed_ledger2.js'],
  },
};

Json party({
  int id = 5,
  String name = 'AL NOOR MOBILE',
  String type = 'Both',
  String contact = '0300-1234567',
  Object opening = 1500.0,
  String side = 'Debit',
  String? use = 'customer',
}) => {
  'party_id': id,
  'party_name': name,
  'party_type': type,
  'contact_info': contact,
  'address': 'Hall Road\r\nLahore',
  'opening_balance': opening,
  'balance_type': side,
  'created_by_username': 'sara',
  'secondary_account_type': use,
};

Json item({int id = 3, String name = 'PHONE X', Object? price = 45000.5, String? kept}) => {
  'item_id': id,
  'item_name': name,
  'sale_price': price,
  'storage': null,
  'item_code': 'PX-1',
  'category': 'Phones',
  'brand': 'ACME',
  'created_by_username': 'sara',
  'stock_kept': ?kept,
};

final manyParties = [
  party(),
  party(id: 6, name: 'FALCON MOBILES', type: 'Vendor', contact: '', use: null),
  party(id: 7, name: 'HBL BANK', use: 'bank', contact: ''),
  party(id: 8, name: 'RENT', type: 'Expense', contact: '', use: null),
];

Json madeOf(Doc doc, Json document, {String version = 'v1', String message = 'Saved'}) => {
  'status': 'success',
  'message': message,
  'entry': {'id': document[doc.number], 'document': document, 'version': version},
};

/// The rows of a ledger, with the balance brought forward.
Json row(
  String day,
  int? journal,
  String about, {
  String debit = '0.00',
  String credit = '0.00',
  String balance = '0.00',
  String party = 'AL NOOR MOBILE',
  Json? details,
  Json? allocation,
}) => {
  'entry_date': day,
  'journal_id': journal,
  'description': about,
  'party_name': party,
  'account_type': 'Accounts Receivable',
  'debit': debit,
  'credit': credit,
  'running_balance': balance,
  if (details != null) 'invoice_details': jsonEncode(details),
  'created_by': journal == null ? null : 'sara',
  'allocation': ?allocation,
};

final ledgerRows = [
  row('2026-11-30', null, 'Opening Balance', debit: '500.00', balance: '500.00'),
  row(
    '2026-11-30',
    70,
    'Sale Invoice 9',
    debit: '2901.00',
    balance: '3401.00',
    details: {
      'type': 'Sale Invoice',
      'sales_invoice_id': 9,
      'customer': 'AL NOOR MOBILE',
      'invoice_date': '2026-11-30',
      'total_amount': 2901.0,
      'items': [
        {
          'item_name': 'PHONE X',
          'qty': 2,
          'sold_price': 1450.5,
          'line_total': 2901.0,
          'serials': [
            {'serial': 'A1', 'comment': 'Box open'},
            {'serial': 'A2'},
          ],
        },
      ],
    },
    allocation: {
      'returned': '0.00',
      'applied': '1000.00',
      'links': [
        {'kind': 'receipt', 'id': 4, 'url': '/receipts/4/', 'date': '2026-12-03', 'amount': '1000.00'},
      ],
      'restricted_links': false,
      'voucher': false,
      'status': 'partial',
      'remainder': '1901.00',
    },
  ),
  row(
    '2026-12-03',
    72,
    'Paid in part',
    credit: '3500.50',
    balance: '-99.50',
    details: {
      'type': 'Receipt',
      'receipt_id': 4,
      'party': 'AL NOOR MOBILE',
      'receipt_date': '2026-12-03',
      'method': 'Cash',
      'reference_no': 'R-77',
      'notes': '',
      'description': 'Paid in part',
      'amount': 3500.5,
    },
  ),
];

final cashRows = [
  for (final (n, (about, party, debit, credit, balance)) in [
    ('Opening Balance', 'Cash', '500.00', '0.00', '500.0000'),
    ('Paid in part', 'AL NOOR MOBILE', '3500.50', '0.00', '4000.5000'),
    ('December', 'RENT', '0.00', '1500.00', '2500.5000'),
  ].indexed)
    {
      'entry_date': n == 0 ? '2025-12-31' : '2026-12-0$n',
      'journal_id': n == 0 ? null : 70 + n,
      'description': about,
      'party_name': party,
      'debit': debit,
      'credit': credit,
      'balance': balance,
      'created_by': n == 0 ? null : 'sara',
    },
];

Json listed(
  int id,
  String party, {
  String total = '2901.00',
  String returned = '0.00',
  String? paid,
  String? due,
  String? status,
  String? expenses,
}) => {
  'id': id,
  'date': '2026-12-20',
  'party': party,
  'items': 1,
  'pieces': 2,
  'total': total,
  'returned': returned,
  'net': total,
  'paid': paid,
  'due': due,
  'status': status,
  'expenses': expenses,
  'final_cost': expenses == null ? null : '3000.00',
};

Json invoiceList(List<Json> rows, {bool settled = true, bool linked = false, int? count}) => {
  'success': true,
  'settled': settled,
  'linked': linked,
  'rows': rows,
  'count': count ?? rows.length,
  'totals': {
    'pieces': 4,
    'total': '5802.00',
    'returned': '100.00',
    'net': '5702.00',
    'paid': '3000.00',
    'due': '2702.00',
    'expenses': '50.00',
    'final_cost': '5852.00',
  },
};

final invoice = {
  'id': 41,
  'date': '2026-12-20',
  'party': 'AL NOOR MOBILE',
  'created_by': 'sara',
  'total': '2901.00',
  'returned': '1450.50',
  'net': '1450.50',
  'paid': '1000.00',
  'due': '450.50',
  'status': 'partial',
  'expenses': null,
  'final_cost': null,
  'cost': '1000.00',
  'profit': '450.50',
  'pieces': 2,
  'description': 'By van',
  'lines': [
    {
      'item_name': 'PHONE X',
      'qty': 2,
      'unit_price': '1450.50',
      'amount': '2901.00',
      'returned': 1,
      'cost': '1000.00',
      'profit': '450.50',
      'note': '',
      'serials': [
        {'serial': 'A1', 'comment': 'Box open', 'returned': false},
        {'serial': 'A2', 'comment': '', 'returned': true},
      ],
    },
  ],
  'returns': [
    {
      'id': 9,
      'date': '2026-12-21',
      'pieces': 1,
      'amount': '1450.50',
      'lines': [
        {
          'item_name': 'PHONE X',
          'qty': 1,
          'amount': '1450.50',
          'serials': ['A2'],
        },
      ],
    },
  ],
  'walk_in': <Json>[],
  'payments': [
    {
      'kind': 'receipt',
      'id': 4,
      'name': 'Receipt',
      'url': '/receipts/',
      'date': '2026-12-21',
      'reference': 'R-77',
      'amount': '1000.00',
    },
  ],
  'linked': null,
  'files': <String, Object?>{},
  'pdf_notes': null,
  'shipping': null,
};

Json due(int id, String party, String status, {String due = '450.50', bool verified = true}) => {
  'id': id,
  'party': party,
  'date': '2026-12-20',
  'total': '2901.00',
  'returned': '0.00',
  'verified': verified,
  'applied': '1000.00',
  'due': due,
  'status_key': status,
};

/// The allocations, a page of two at a time.
Object? _allocations(http.Request request) {
  final page = int.parse(request.url.queryParameters['page'] ?? '1');
  return {
    'status': 'success',
    'kind': request.url.queryParameters['kind'] ?? 'sale',
    'kinds': ['sale', 'purchase'],
    'page': page,
    'next_page': page < 2 ? page + 1 : null,
    'rows': [
      due(50 - page * 2, 'AL NOOR MOBILE', 'partial'),
      due(49 - page * 2, 'FALCON MOBILES', 'unverified', verified: false),
    ],
  };
}

Json spent(int id, {String kind = 'payment', String status = 'attached', List<Json> shown = const [], int? targets}) =>
    {
      'id': id,
      'kind': kind,
      'url': '/payments/',
      'shown': shown,
      'amount': '1500.00',
      'source': kind == 'charge' ? 'bill' : 'manual',
      'status': status,
      'in_hand': '1000.00',
      'on_sold': '500.00',
      'on_returned': '0.00',
      'targets': targets ?? shown.length,
      'attached': '1249.50',
      'remaining': status == 'partial' ? '250.50' : '0.00',
      'eligible': true,
      'paid_from': 'CASH',
      'posted_on': '2026-12-20',
      'reference_no': 'PMT-$id',
      'expense_party': 'TRANSPORT',
    };

Json onBill(int bill) => {
  'target': 'bill',
  'bill_id': bill,
  'bill_url': '/purchase/',
  'opening': false,
  'serial': null,
  'amount': '1500.00',
};

Json linkedReport(List<Json> rows) => {
  'ok': true,
  'from': '2026-12-01',
  'to': '2026-12-22',
  'rows': rows,
  'totals': {
    'vouchers': rows.length,
    'amount': '4500.00',
    'attached': '4249.50',
    'remaining': '250.50',
    'in_hand': '3000.00',
    'on_sold': '1500.00',
    'on_returned': '0.00',
  },
};

/// The shop of [bookkeeper].
Map<String, Object?> books({Json? person, Map<String, Object?> also = const {}}) => {
  start: person ?? bookkeeper(),
  partyList: {'status': 'success', 'count': manyParties.length, 'parties': manyParties},
  partyAdd: madeOf(Doc.party, party(id: 9, name: 'NEW SHOP'), message: 'Party saved'),
  partyOpen: (http.Request request) => request.method == 'GET'
      ? Told({'status': 'found', 'party': party(name: '${request.url.queryParameters['search_name']}')}, version: 'v1')
      : madeOf(
          Doc.party,
          party(name: 'AL NOOR'),
          version: 'v2',
          message: 'Party updated',
        ),
  itemList: {
    'status': 'success',
    'count': 2,
    'items': [item(), item(id: 4, name: 'CABLE', price: null)],
  },
  itemAdd: madeOf(Doc.item, item(id: 5, name: 'GLASS'), message: 'Item saved'),
  itemOpen: Told({'status': 'found', 'item': item()}, version: 'v1'),
  keptAt: {'by_quantity': false, 'bought': false},
  for (final name in ['ledger', 'ledger2'])
    '/mobile/api/screen/$name/': {
      'status': 'success',
      'parties': [for (final one in manyParties) one['party_name']],
    },
  report('detailed-ledger'): ledgerRows,
  report('detailed-ledger2'): ledgerRows,
  report('cash-ledger'): cashRows,
  report('trial-balance'): {
    'rows': [
      {
        'code': null,
        'name': 'AL NOOR MOBILE',
        'type': 'Accounts Receivable',
        'total_debit': 3401,
        'total_credit': 3500.5,
        'balance': -99.5,
      },
      {'code': '1000', 'name': 'Cash', 'type': 'Asset', 'total_debit': 4000.5, 'total_credit': 1500, 'balance': 2500.5},
    ],
    'totals': {'total_debit': '7401.50', 'total_credit': '5000.50', 'balance': '2401.00'},
  },
  // One of the website's answers that is JSON in JSON.
  report('accounts-receivable'): jsonEncode([
    {'name': 'AL NOOR MOBILE', 'balance': 1450.5},
    for (var n = 1; n < 7; n++) {'name': 'SHOP $n', 'balance': 100},
  ]),
  report('accounts-payable'): [
    {'name': 'FALCON MOBILES', 'balance': 90.25},
  ],
  report('bank-accounts'): {
    'accounts': [
      {'account': 'HBL BANK', 'debit_balance': 250000, 'credit_balance': 0},
      {'account': 'MEEZAN BANK', 'debit_balance': 0, 'credit_balance': 1200.5},
    ],
    'debit_total': 250000,
    'credit_total': 1200.5,
  },
  report('expenses'): (http.Request request) => (jsonDecode(request.body) as Json).isEmpty
      ? [
          {'name': 'RENT', 'balance': 45000},
        ]
      : [
          {'name': 'RENT', 'spent': 1500, 'closing_balance': 45000},
        ],
  invoiceAt(Doc.sale): invoiceList([
    listed(41, 'AL NOOR MOBILE', paid: '199.00', due: '2702.00', status: 'partial'),
    listed(40, 'FALCON MOBILES', paid: '2901.00', due: '0.00', status: 'settled', returned: '100.00'),
  ]),
  invoiceAt(Doc.purchase): invoiceList([listed(7, 'PRIME WHOLESALE', expenses: '50.00')], settled: false, linked: true),
  invoiceAt(Doc.sale, 41): {'success': true, 'document': invoice},
  allocations: _allocations,
  linkedLists: {
    'status': 'success',
    'parties': ['RENT', 'TRANSPORT'],
    'statuses': ['unattached', 'partial', 'attached'],
    'start': '2026-12-01',
    'end': '2026-12-22',
  },
  linkedAt: linkedReport([
    spent(1, shown: [onBill(7)]),
    spent(2, kind: 'charge', shown: [onBill(8)]),
    spent(3, status: 'partial', shown: [onBill(7)], targets: 3),
  ]),
  '/activity/record/': {'status': 'success'},
  ...also,
};
