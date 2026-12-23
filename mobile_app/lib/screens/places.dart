import 'package:material_ui/material_ui.dart';

import '../desk.dart';
import '../language.dart';
import '../reports.dart' show Report;
import '../session.dart';
import '../unsaved.dart' show Doc;
import 'confirm.dart';
import 'draft.dart';
import 'equity.dart';
import 'entering.dart' show start;
import 'history.dart';
import 'invoices.dart';
import 'linked_list.dart';
import 'locations.dart';
import 'masters.dart';
import 'monthly_reports.dart';
import 'months.dart';
import 'opening_stock.dart';
import 'outstanding.dart';
import 'parts.dart';
import 'pending.dart';
import 'purchase.dart';
import 'reports.dart';
import 'return.dart';
import 'sale.dart';
import 'sales_reports.dart';
import 'settings.dart';
import 'stock_reports.dart';
import 'transfer.dart';
import 'transfers_report.dart';
import 'voucher.dart';

/// The parts of the menus, in the order of the website's side panel
/// (templates/base/new_look_side_panel.html).
enum Group {
  daily(Phrase('Daily work'), Icons.today_outlined),
  lists(Phrase('Lists'), Icons.list_alt),
  returns(Phrase('Returns'), Icons.assignment_return_outlined),
  drafts(Phrase('Draft Bills'), Icons.edit_note),
  opening(Phrase('Opening'), Icons.flag_outlined),
  more(Phrase('More'), Icons.more_horiz),
  accounts(Phrase('Ledgers & Balances'), Icons.menu_book_outlined, report: true),
  stock(Phrase('Stock Reports'), Icons.inventory_2_outlined, report: true),
  sales(Phrase('Sales & Profit Reports'), Icons.trending_up, report: true),
  monthly(Phrase('Monthly Reports'), Icons.calendar_month_outlined, report: true);

  const Group(this.label, this.icon, {this.report = false});

  final Phrase label;
  final IconData icon;

  /// Under "Reports", and not under "All".
  final bool report;
}

/// Every page of the website that is in the app, by the name the server gives
/// it (mobile/pages.py).
enum Place {
  sale(Group.daily, Phrase('Sales'), Icons.shopping_cart_checkout),
  purchase(Group.daily, Phrase('Purchases'), Icons.shopping_bag_outlined),
  receipt(Group.daily, Phrase('Receive Money'), Icons.south_west),
  payment(Group.daily, Phrase('Pay Money'), Icons.north_east),
  contra(Group.daily, Phrase('Transfer Money'), Icons.swap_horiz),
  listSale(Group.lists, Phrase('Sales Invoices'), Icons.receipt_long_outlined, 'list_sale'),
  listPurchase(Group.lists, Phrase('Purchase Bills'), Icons.receipt_outlined, 'list_purchase'),
  listAllocations(Group.lists, Phrase('Allocations'), Icons.rule, 'list_allocations'),
  listLinked(Group.lists, Phrase('Linked Expenses'), Icons.link, 'list_linked_expenses'),
  party(Group.lists, Phrase('Customers & Suppliers'), Icons.people_outline),
  item(Group.lists, Phrase('Items'), Icons.smartphone),
  saleReturn(Group.returns, Phrase('Sale Return'), Icons.assignment_return_outlined, 'sale_return'),
  purchaseReturn(Group.returns, Phrase('Purchase Return'), Icons.assignment_returned_outlined, 'purchase_return'),
  draft(Group.drafts, Phrase('Draft Invoices'), Icons.edit_note),
  confirm(Group.drafts, Phrase('Confirm Draft'), Icons.task_alt),
  draftReturn(Group.drafts, Phrase('Confirmed Draft Return'), Icons.assignment_return_outlined, 'draft_return'),
  pending(Group.drafts, Phrase('Pending Drafts'), Icons.pending_actions),
  openingCash(Group.opening, Phrase('Opening Cash'), Icons.payments_outlined, 'opening_cash'),
  openingStock(Group.opening, Phrase('Opening Stock'), Icons.inventory_2_outlined, 'opening_stock'),
  ownerEquity(Group.opening, Phrase('Owner Equity'), Icons.savings_outlined, 'owner_equity'),
  locations(Group.more, Phrase('Stock Locations'), Icons.warehouse_outlined, 'stock_locations'),
  monthClose(Group.more, Phrase('Month-End Close'), Icons.event_available_outlined, 'month_close'),
  activity(Group.more, Phrase('Team Activity'), Icons.groups_outlined, 'team_activity'),
  invoicePdf(Group.more, Phrase('Invoice PDF'), Icons.picture_as_pdf_outlined, 'invoice_pdf'),
  ledger(Group.accounts, Phrase('Party Ledger'), Icons.person_search_outlined),
  ledger2(Group.accounts, Phrase('Detailed Ledger'), Icons.menu_book_outlined),
  cash(Group.accounts, Phrase('Cash Ledger'), Icons.payments_outlined),
  trial(Group.accounts, Phrase('Trial Balance'), Icons.balance),
  receivable(Group.accounts, Phrase('Accounts Receivable'), Icons.south_west),
  payable(Group.accounts, Phrase('Accounts Payable'), Icons.north_east),
  banks(Group.accounts, Phrase('Bank Accounts'), Icons.account_balance_outlined),
  expenses(Group.accounts, Phrase('Expenses'), Icons.account_balance_wallet_outlined),
  stockNow(Group.stock, Phrase('Stock Report'), Icons.inventory_2_outlined, 'stock'),
  stockSerial(Group.stock, Phrase('Stock Serial Wise'), Icons.qr_code_2, 'stock_serial'),
  worth(Group.stock, Phrase('Stock Worth'), Icons.savings_outlined),
  history(Group.stock, Phrase('Item History'), Icons.history),
  detail(Group.stock, Phrase('Item Detail'), Icons.info_outline),
  serial(Group.stock, Phrase('Serial Ledger'), Icons.qr_code_2),
  serialPurchase(Group.stock, Phrase('Serial Ledger Purchase'), Icons.shopping_bag_outlined, 'serial_purchase'),
  serialSale(Group.stock, Phrase('Serial Ledger Sale'), Icons.shopping_cart_checkout, 'serial_sale'),
  serialFlag(Group.stock, Phrase('Serial Ledger Sold Flag'), Icons.outlined_flag, 'serial_flag'),
  lastPurchase(Group.stock, Phrase('Item Last Purchase'), Icons.event_outlined, 'last_purchase'),
  lastSale(Group.stock, Phrase('Items Last Sale'), Icons.event_note_outlined, 'last_sale'),
  shipped(Group.stock, Phrase('Stock Transfers'), Icons.local_shipping_outlined, 'stock_transfers'),
  summary(Group.sales, Phrase('Sales Summary'), Icons.summarize_outlined),
  productProfit(Group.sales, Phrase('Product Profitability'), Icons.category_outlined, 'product_profitability'),
  customerProfit(Group.sales, Phrase('Customer Profitability'), Icons.person_outline, 'customer_profitability'),
  salesByProduct(Group.sales, Phrase('Sales by Product'), Icons.bar_chart, 'sales_by_product'),
  salesByCustomer(Group.sales, Phrase('Sales by Customer'), Icons.people_outline, 'sales_by_customer'),
  saleWise(Group.sales, Phrase('Sale-wise Profit'), Icons.receipt_long_outlined, 'sale_wise'),
  trend(Group.sales, Phrase('Sales Trend'), Icons.trending_up),
  register(Group.sales, Phrase('Invoice Register'), Icons.format_list_numbered, 'invoice_register'),
  position(Group.monthly, Phrase('Company Position'), Icons.account_balance_outlined),
  income(Group.monthly, Phrase('Income Statement'), Icons.request_quote_outlined);

  const Place(this.group, this.label, this.icon, [this._key]);

  final Group group;
  final Phrase label;
  final IconData icon;
  final String? _key;

  String get key => _key ?? name;

  static final _byKey = {for (final place in values) place.key: place};

  /// The one of that name, or null: a page the server has and this app does not
  /// know is not shown.
  static Place? of(String key) => _byKey[key];

  bool shownTo(SignedIn stage) => stage.pages.containsKey(key);
}

/// What can be made new: the page that makes it, the words on its button, and
/// the right that saving it takes.
enum Making {
  sale(Place.sale, Phrase('Sale'), Phrase('New Sale'), 'create_sale'),
  purchase(Place.purchase, Phrase('Purchase'), Phrase('New Purchase'), 'create_purchase'),
  receipt(Place.receipt, Phrase('Receive'), Phrase('Receive Money'), 'create_receipt'),
  payment(Place.payment, Phrase('Pay'), Phrase('Pay Money'), 'create_payment'),
  contra(Place.contra, Phrase('Transfer'), Phrase('Transfer Money'), 'create_contra_entry'),
  saleReturn(Place.saleReturn, Phrase('Sale Return'), Phrase('Sale Return'), 'create_sale_return'),
  purchaseReturn(Place.purchaseReturn, Phrase('Purchase Return'), Phrase('Purchase Return'), 'create_purchase_return'),
  draft(Place.draft, Phrase('Draft Invoice'), Phrase('New Draft'), 'create_draft_invoice'),
  party(Place.party, Phrase('Add Party'), Phrase('Add Customer or Supplier'), 'create_party', 'add_party'),
  item(Place.item, Phrase('Add Item'), Phrase('Add Item'), 'create_item', 'add_item');

  const Making(this.place, this.short, this.label, this.right, [this._key]);

  final Place place;
  final Phrase short;
  final Phrase label;
  final String right;
  final String? _key;

  String get key => _key ?? place.key;
  IconData get icon => switch (this) {
    party => Icons.person_add_alt,
    item => Icons.add_box_outlined,
    _ => place.icon,
  };

  bool shownTo(SignedIn stage) => stage.pages.containsKey(key) && stage.may(right) && !stage.readOnly;

  static List<Making> of(SignedIn stage) => [
    for (final one in values)
      if (one.shownTo(stage)) one,
  ];
}

/// Every place of these kinds that the person may open, by group.
Map<Group, List<Place>> placesOf(SignedIn stage, {required bool reports}) {
  final found = <Group, List<Place>>{};
  for (final place in Place.values) {
    if (place.group.report == reports && place.shownTo(stage)) found.putIfAbsent(place.group, () => []).add(place);
  }
  return found;
}

void openPage(BuildContext context, Widget page) =>
    // No name: the address stays as it is. An iPhone may ask for the camera
    // again after the address changes.
    Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => page));

/// The app's own screen of a place, or the way to the website until it has one.
void openPlace(BuildContext context, Desk desk, Place place) => openPage(context, switch (place) {
  Place.openingStock => HistoryPage(desk: desk, doc: Doc.openingStock, head: [EquityCard(desk)]),
  Place.openingCash => SettingPage(desk: desk, doc: Doc.openingCash),
  Place.invoicePdf => SettingPage(desk: desk, doc: Doc.invoicePdf),
  Place.ownerEquity => EquityPage(desk: desk),
  Place.monthClose => MonthsPage(desk: desk),
  Place.pending => PendingPage(desk: desk),
  Place.locations => LocationsPage(desk: desk),
  Place.listSale => InvoicesPage(desk: desk, doc: Doc.sale),
  Place.listPurchase => InvoicesPage(desk: desk, doc: Doc.purchase),
  Place.listAllocations => OutstandingPage(desk: desk),
  Place.listLinked => LinkedListPage(desk: desk),
  Place.party => MastersPage(desk: desk, doc: Doc.party),
  Place.item => MastersPage(desk: desk, doc: Doc.item),
  Place.shipped => TransfersReportPage(desk: desk),
  Place.position => PositionPage(desk: desk),
  Place.income => IncomePage(desk: desk),
  _ => switch ((Doc.of(place.key), Report.of(place.key), stockReportOf(place), salesReportOf(place))) {
    (final doc?, _, _, _) => HistoryPage(desk: desk, doc: doc),
    (_, final report?, _, _) => ReportPage(desk: desk, report: report),
    (_, _, final report?, _) => StockReportPage(desk: desk, report: report),
    (_, _, _, final report?) => SalesReportPage(desk: desk, report: report),
    _ => LaterPage(desk: desk, title: place.label.now, address: desk.stage.pages[place.key] ?? ''),
  },
});

void startNew(BuildContext context, Desk desk, Making making) => switch (Doc.of(making.place.key)) {
  final doc? => start(context, desk, doc),
  null => openPage(
    context,
    LaterPage(desk: desk, title: making.label.now, address: desk.stage.pages[making.key] ?? ''),
  ),
};

/// A party or an item is opened by its [name].
void openDocument(BuildContext context, Desk desk, Doc doc, int number, {String name = ''}) =>
    openPage(context, switch (doc) {
      Doc.sale => SalePage(desk: desk, number: number),
      Doc.purchase => PurchasePage(desk: desk, number: number),
      Doc.saleReturn || Doc.purchaseReturn || Doc.draftReturn => ReturnPage(desk: desk, doc: doc, number: number),
      Doc.draft => DraftPage(desk: desk, number: number),
      Doc.confirm => ConfirmPage(desk: desk, number: number),
      Doc.transfer => TransferPage(desk: desk, number: number),
      Doc.openingStock => OpeningStockPage(desk: desk, number: number),
      Doc.receipt || Doc.payment || Doc.contra => VoucherPage(desk: desk, doc: doc, number: number),
      Doc.party || Doc.item => MasterPage(desk: desk, doc: doc, number: number, name: name),
      Doc.ownerEquity => EquityPage(desk: desk),
      Doc.openingCash || Doc.invoicePdf => SettingPage(desk: desk, doc: doc),
    });

/// What the "New" button starts.
Future<void> showNew(BuildContext context, Desk desk) => showSheet(
  context,
  tr('What do you want to do?'),
  (sheet) => [
    for (final one in Making.of(desk.stage))
      ListTile(
        leading: Pic(one.icon, color: Theme.of(sheet).colorScheme.primary),
        title: Text(one.label.now),
        onTap: () {
          Navigator.of(sheet).pop();
          startNew(context, desk, one);
        },
      ),
  ],
);

/// A few lines over the page, under a title.
Future<void> showSheet(BuildContext context, String title, List<Widget> Function(BuildContext sheet) lines) =>
    showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      isScrollControlled: true,
      useSafeArea: true,
      builder: (sheet) => SingleChildScrollView(
        padding: const EdgeInsets.only(bottom: 16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 0, 16, 12),
              child: Semantics(header: true, child: Text(title, style: Theme.of(sheet).textTheme.titleLarge)),
            ),
            ...lines(sheet),
          ],
        ),
      ),
    );

/// A screen of the website whose turn in the app is still to come.
class LaterPage extends StatelessWidget {
  const LaterPage({super.key, required this.desk, required this.title, required this.address});

  final Desk desk;
  final String title;
  final String address;

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: Text(title)),
    body: PageBody(
      children: [
        Notice(tr('This screen is not in the app yet. Until it is, use it on the website.'), tone: Tone.plain),
        if (address.isNotEmpty)
          FilledButton.icon(
            onPressed: () => desk.phone.openWebsite(address),
            icon: const Icon(Icons.open_in_new),
            label: Text(tr('Open on the website')),
          ),
      ],
    ),
  );
}
