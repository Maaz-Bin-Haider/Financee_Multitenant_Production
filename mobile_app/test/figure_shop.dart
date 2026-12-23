/// A made-up shop's stock, sales and monthly reports, in the words of the
/// website: by serial, by quantity, or both.
library;

import 'package:financee_go/api.dart' show Json;
import 'package:financee_go/screens/places.dart';
import 'package:http/http.dart' as http;

import 'book_shop.dart';

const stockAt = '/stock-locations/reports/stock/', serialAt = '/stock-locations/reports/serial/';
const transfersAt = '/stock-locations/reports/transfers/', costAt = '/landed-cost/lookup/serial-cost/';
String screen(String page) => '/mobile/api/screen/$page/';
String sales(String name) => '/sales-reports/api/$name/';

/// Two items of a company that keeps every piece by its serial, one of them
/// reserved and one on its way.
Json piece(String serial, {String item = '', String count = '', Map<String, Object?> also = const {}}) => {
  'item_id': item.isEmpty ? '' : '1',
  'item_name': item,
  'quantity': count,
  'serial_number': serial,
  'serial_comment': null,
  ...also,
};

final inStock = <Json>[
  for (final (serial, item, count, days, party) in const [
    ('A1', 'PHONE X', '3', 13, null),
    ('A2', '', '', 1, 'FALCON MOBILES'),
    ('A3', '', '', 0, null),
    ('B1', 'CHARGER', '2', 40, null),
    ('B2', '', '', 40, null),
    ('C1', 'CASE', '1', 2, null),
  ])
    piece(
      serial,
      item: item,
      count: count,
      also: {
        'age_in_days': days,
        'age_in_months': '0.4',
        'reserved_for': party,
        'reserved_on_draft': party == null ? null : 7,
      },
    ),
];

Json moved(
  String day,
  String kind,
  String reference, {
  String party = 'PRIME WHOLESALE',
  int into = 1,
  int balance = 1,
  Object? sale,
  Object? profit,
}) => {
  'serial_number': 'A1',
  'serial_comment': 'Box open',
  'item_name': 'PHONE X',
  'txn_date': day,
  'particulars': kind,
  'reference': reference,
  'qty_in': into,
  'qty_out': 1 - into,
  'balance': balance,
  'party_name': party,
  'purchase_price': '41000.00',
  'sale_price': sale,
  'profit': profit,
};

/// Bought, sold and come back.
final story = [
  moved('2026-12-11', 'Purchase', '4'),
  moved('2026-12-18', 'Sale', '90', party: 'FALCON MOBILES', into: 0, balance: 0, sale: '45920.00', profit: '4920.00'),
  moved('2026-12-21', 'Sales Return', '2', party: 'FALCON MOBILES', sale: '45920.00', profit: '-4920.00'),
];

Json happened(String day, String kind, String serial, String party, String price) => {
  'item_name': 'PHONE X',
  'serial_number': serial,
  'serial_comment': null,
  'transaction_date': day,
  'transaction_type': kind,
  'counterparty': party,
  'price': price,
};

final Json spreadStock = {
  'ok': true,
  'items': {
    '1': {'1': 2, 'moving': 1},
    '2': {'1': 2},
    '3': {'1': 1},
  },
  'locations': [
    {'id': 1, 'name': 'Main Shop'},
    {'id': 2, 'name': 'Godown'},
  ],
};
final Json whereabouts = {
  'ok': true,
  'locations': {'1': 'Main Shop', '2': 'Godown'},
  'serials': [
    ['A1', 1, null, null],
    ['A3', 1, 2, 'TR-2'],
  ],
};

Json carriedBy({bool places = true, bool costs = true, List<String>? names}) => {
  'status': 'success',
  'names': ?names,
  'places': places,
  'costs': costs,
};

Json shipped(int id, String state, {String? received, int days = 0, String serial = 'A1'}) => {
  'transfer_id': id,
  'transfer_no': 'TR-$id',
  'ship_date': '2026-12-1$id',
  'received_on': received,
  'state': state,
  'from': 'Main Shop',
  'to': 'Godown',
  'item_name': 'PHONE X',
  'serial': serial,
  'days': days,
  'sold': false,
};

Json soldReport(List<Json> rows, [Json? totals]) => {
  'from': '2026-12-01',
  'to': '2026-12-22',
  'rows': rows,
  'totals': ?totals,
};

/// What this shop's website answers, for [person].
Map<String, Object?> figures({Json? person, Map<String, Object?> also = const {}}) => {
  ...books(person: person ?? bookkeeper(features: {'sales_reports': true, 'stock_reports': true})),
  for (final page in ['stock', 'stock_serial', 'serial', 'serial_flag', 'serial_purchase', 'serial_sale'])
    screen(page): carriedBy(),
  for (final page in ['history', 'detail']) screen(page): carriedBy(names: ['CASE', 'CHARGER', 'PHONE X']),
  screen('stock_transfers'): {
    'status': 'success',
    'locations': [
      {'id': 1, 'name': 'Main Shop'},
      {'id': 2, 'name': 'Godown'},
    ],
    'states': ['in_shipping', 'received', 'cancelled'],
    'start': '2026-12-01',
    'end': '2026-12-22',
  },
  report('stock-summary'): [
    for (final (id, name, brand, count, reserved) in const [
      (3, 'CASE', '', 1, 0),
      (2, 'CHARGER', 'Nova', 2, 0),
      (4, 'OLD MODEL', 'Nova', 0, 0),
      (1, 'PHONE X', 'Galaxy', 3, 1),
    ])
      {
        'item_id': id,
        'item_name': name,
        'category': 'Phones',
        'brand': brand,
        'quantity_in_stock': count,
        'reserved_on_drafts': reserved,
      },
  ],
  report('stock-report'): inStock,
  report('stock-worth-report'): [
    for (final (serial, item, count, cost, market, linked) in const [
      ('A1', 'PHONE X', '2', '41000.00', '47150.00', '500.00'),
      ('A2', '', '', '41000.50', '47150.00', '0'),
      ('C1', 'CASE', '1', '300.00', '450.00', '0'),
    ])
      piece(
        serial,
        item: item,
        count: count,
        also: {
          'purchase_price': cost,
          'market_price': market,
          'running_total_purchase': cost,
          'running_total_market': market,
          'linked_expenses': linked,
          'final_cost': linked == '0' ? cost : '41500.00',
          'running_total_final': cost,
        },
      ),
  ],
  report('item-history'): [
    happened('2026-11-20', 'PURCHASE', 'A1', 'PRIME WHOLESALE', '41000.00'),
    happened('2026-11-20', 'PURCHASE', 'A2', 'PRIME WHOLESALE', '41000.00'),
    happened('2026-12-18', 'SALE', 'A1', 'FALCON MOBILES', '45920.00'),
    happened('2026-12-21', 'SALE RETURN', 'A1', 'FALCON MOBILES', '45920.00'),
  ],
  report('item-detail'): [
    for (final (n, serial) in const ['A1', 'A2'].indexed)
      {
        'item_id_out': n == 0 ? '1' : '',
        'item_name_out': n == 0 ? 'PHONE X' : '',
        'serial_number_out': serial,
        'serial_comment_out': n == 0 ? 'Box open' : null,
        'quantity_out': n == 0 ? '2' : '',
      },
  ],
  report('serial-ledger'): story,
  report('serial-ledger-sold-flag'): [
    for (final row in story)
      {
        for (final MapEntry(:key, :value) in row.entries)
          if (key != 'sale_price' && key != 'profit') key: value,
      },
  ],
  report('serial-ledger-purchase-only'): [
    {
      for (final MapEntry(:key, :value) in story.first.entries)
        if (key != 'sale_price' && key != 'profit') key: value,
    },
  ],
  report('serial-ledger-sale-only'): [
    for (final row in story.skip(1))
      {
        for (final MapEntry(:key, :value) in row.entries)
          if (key != 'purchase_price' && key != 'profit') key: value,
      },
  ],
  report('item-last-purchase'): [
    {
      'item_name': 'PHONE X',
      'category': 'Phones',
      'brand': 'Galaxy',
      'last_purchase_price': '41000.00',
      'last_purchase_date': '2026-12-11',
    },
  ],
  report('item-last-sale'): [
    {
      'item_name': 'PHONE X',
      'category': 'Phones',
      'brand': 'Galaxy',
      'last_sale_price': '45920.00',
      'last_sale_date': '2026-12-21',
    },
    {'item_name': 'CASE', 'category': 'Phones', 'brand': '', 'last_sale_price': null, 'last_sale_date': null},
  ],
  stockAt: (http.Request request) =>
      request.url.queryParameters['report'] == 'stock-summary' ? spreadStock : whereabouts,
  serialAt: {
    'ok': true,
    'history': {
      'serial': 'A1',
      'item_name': 'PHONE X',
      'state': 'in_shipping',
      'bill_id': 4,
      'location': 'Main Shop',
      'location_id': 1,
      'ship_date': '2026-12-12',
      'in_shipping': true,
      'to_location': 'Godown',
      'transfer_id': 2,
      'transfer_no': 'TR-2',
      'bill_location': 'Main Shop',
      'moves': [shipped(2, 'in_shipping', days: 10)],
    },
  },
  costAt: {
    'ok': true,
    'cost': {
      'sale': null,
      'state': 'in_stock',
      'serial': 'A1',
      'bill_id': 4,
      'opening': false,
      'expenses': [
        {
          'source': 'link',
          'target': 'bill',
          'voucher_kind': 'payment',
          'voucher_id': 3,
          'expense_party': 'CARGO EXPENSE',
          'reference_no': 'PMT-3',
          'posted_on': '2026-12-12',
          'amount': 500.0,
        },
      ],
      'item_name': 'PHONE X',
      'final_cost': 41500.0,
      'expense_total': 500.0,
      'purchase_cost': 41000.0,
      'bill_url': '/purchase/purchasing/?landed_cost_bill=4',
    },
  },
  transfersAt: {
    'ok': true,
    'from': '2026-01-01',
    'to': '2026-12-22',
    'rows': [shipped(2, 'in_shipping', days: 10), shipped(1, 'received', received: '2026-12-14', serial: 'B1')],
    'totals': {'pieces': 2, 'transfers': 2, 'in_shipping': 1, 'received': 1, 'cancelled': 0, 'dropped': 0},
  },
  sales('summary'): {
    'from': '2026-12-01',
    'to': '2026-12-22',
    'net_sales': 5000.5,
    'total_cost': 4000.0,
    'gross_profit': 1000.5,
    'margin_pct': 20.01,
    'units_sold': 7,
    'invoice_count': 3,
    'avg_invoice': 1666.83,
    'returns_count': 1,
    'returns_value': 300.0,
    'returns_profit_impact': 50.0,
  },
  sales('product-profitability'): soldReport(
    [
      for (final (name, sale, cost, profit, units) in const [
        ('PHONE X', 4000.0, 3500.0, 500.0, 2),
        ('CASE', 1000.0, 1200.0, -200.0, 5),
      ])
        {
          'item_name': name,
          'brand': 'Galaxy',
          'category': 'Phones',
          'units': units,
          'revenue': sale,
          'cost': cost,
          'profit': profit,
          'margin_pct': profit * 100 / sale,
        },
    ],
    {'units': 7, 'revenue': 5000.0, 'cost': 4700.0, 'profit': 300.0, 'margin_pct': 6.0},
  ),
  sales('sales-by-customer'): soldReport(
    [
      {'customer_name': 'FALCON MOBILES', 'units': 5, 'invoices': 2, 'revenue': 3000.0, 'pct_of_total': 60.0},
      {'customer_name': 'AL NOOR MOBILE', 'units': 2, 'invoices': 1, 'revenue': 2000.0, 'pct_of_total': 40.0},
    ],
    {'units': 7, 'revenue': 5000.0},
  ),
  sales('sale-wise'): soldReport([
    for (final (serial, item, price, cost, profit) in const [
      ('A1', 'PHONE X', 45920.0, 41000.0, 4920.0),
      ('C1', 'CASE', 250.0, 300.0, -50.0),
    ])
      {
        'item_name': item,
        'serial_number': serial,
        'serial_comment': null,
        'sale_date': '2026-12-21',
        'sale_price': price,
        'purchase_price': cost,
        'profit_loss': profit,
        'profit_loss_percent': 12.0,
        'customer_name': 'FALCON MOBILES',
        'vendor_name': 'PRIME WHOLESALE',
      },
  ]),
  sales('trend'): {
    ...soldReport([
      {'period': '2026-11-01', 'units': 4, 'invoices': 2, 'revenue': 3000.0, 'profit': -100.0},
      {'period': '2026-12-01', 'units': 7, 'invoices': 3, 'revenue': 5000.0, 'profit': 1000.0},
    ]),
    'granularity': 'month',
  },
  sales('invoice-register'): soldReport(
    [
      {
        'sales_invoice_id': 41,
        'invoice_date': '2026-12-20',
        'customer_name': 'AL NOOR MOBILE',
        'items': 1,
        'units': 2,
        'total_amount': 2901.0,
      },
    ],
    {'invoices': 1, 'total_amount': 2901.0},
  ),
  report('monthly-position'): {
    'as_of_date': '2026-12-22',
    'assets': [
      {'name': 'Accounts Receivable', 'amount': 3000.5},
      {'name': 'Cash', 'amount': -500.0},
    ],
    'total_assets': 2500.5,
    'liabilities': [
      {'name': 'Accounts Payable', 'amount': 4000.0},
    ],
    'total_liabilities': 4000.0,
    'equity_accounts': [
      {'name': "Owner's Capital", 'amount': 100.0},
    ],
    'total_equity_accounts': 100.0,
    'net_position': -1499.5,
  },
  report('monthly-income'): {
    'from_date': '2026-12-01',
    'to_date': '2026-12-22',
    'sales_gross': 5300.5,
    'sales_returns': 300.0,
    'total_sales': 5000.5,
    'purchases_gross': 9000.0,
    'purchase_returns': 0.0,
    'total_purchases': 9000.0,
    'expenses': [
      {'category': 'RENT', 'amount': 1000.0},
    ],
    'total_expenses': 1000.0,
    'profit_loss': -4999.5,
  },
  ...also,
};

/// Who works in a company that keeps every item by quantity: it has no page
/// about a serial.
Json storekeeper() => bookkeeper(
  stock: 'quantity',
  hidden: {
    for (final key in const ['stock_serial', 'detail', 'serial', 'serial_flag', 'serial_purchase', 'serial_sale'])
      Place.of(key)!,
    Place.shipped,
  },
);

/// The same reports of such a company, whose lines have no serial.
Map<String, Object?> byQuantity({Map<String, Object?> also = const {}}) => figures(
  person: storekeeper(),
  also: {
    for (final page in ['stock', 'history'])
      screen(page): carriedBy(places: false, costs: false, names: page == 'history' ? ['CASE', 'PHONE X'] : null),
    report('stock-summary'): [
      {'item_name': 'CASE', 'category': 'Covers', 'brand': '', 'quantity_in_stock': 29},
      {'item_name': 'PHONE X', 'category': 'Phones', 'brand': 'Galaxy', 'quantity_in_stock': 5},
    ],
    report('stock-worth-report'): [
      for (final (name, count, bill, pieces, price, value) in const [
        ('CASE', '29', 1, 9, '256.00', '2304.00'),
        ('', '', 4, 20, '260.00', '5200.00'),
        ('PHONE X', '5', 4, 5, '32800.00', '164000.00'),
      ])
        {
          'item_name': name,
          'quantity': count,
          'bill_id': bill,
          'bill_date': '2026-12-11',
          'pieces': pieces,
          'purchase_price': price,
          'purchase_value': value,
        },
    ],
    report('item-history'): [
      {
        'item_name': 'CASE',
        'transaction_date': '2026-12-11',
        'transaction_type': 'PURCHASE',
        'document_id': 4,
        'counterparty': 'PRIME WHOLESALE',
        'quantity': 24,
        'price': '256.00',
        'serial_note': null,
      },
      {
        'item_name': 'CASE',
        'transaction_date': '2026-12-20',
        'transaction_type': 'SALE',
        'document_id': 41,
        'counterparty': 'AL NOOR MOBILE',
        'quantity': 2,
        'price': '287.50',
        'serial_note': 'X-9, X-10',
      },
    ],
    sales('sale-wise'): soldReport([
      {
        'invoice_id': 41,
        'item_name': 'CASE',
        'quantity': 2,
        'serial_note': 'X-9, X-10',
        'sale_date': '2026-12-20',
        'sale_price': 575.0,
        'purchase_price': 512.0,
        'profit_loss': 63.0,
        'profit_loss_percent': 12.3,
        'customer_name': 'AL NOOR MOBILE',
        'vendor_name': 'PRIME WHOLESALE',
      },
    ]),
    report('monthly-income'): {
      'from_date': '2026-12-01',
      'to_date': '2026-12-22',
      'cost_basis': 'sold',
      'sales_gross': 5300.5,
      'sales_returns': 300.0,
      'total_sales': 5000.5,
      'cogs_gross': 4200.0,
      'cogs_returns': 200.0,
      'total_cogs': 4000.0,
      'gross_profit': 1000.5,
      'expenses': [
        {'category': 'RENT', 'amount': 400.0},
      ],
      'total_expenses': 400.0,
      'profit_loss': 600.5,
    },
    ...also,
  },
);
