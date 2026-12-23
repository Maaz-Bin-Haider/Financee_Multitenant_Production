/* Translate display labels only. Database keys and values remain unchanged. */
(function (root) {
  'use strict';
  var t = root.gettext;
  root.financeeDisplayLocale = function () {
    var language = document.documentElement.lang || 'en';
    return (language === 'en' ? 'en-GB' : language) + '-u-ca-gregory-nu-latn';
  };
  // Today as YYYY-MM-DD in the companies' own time zone: the date the server goes by, wherever the browser is.
  root.financeeToday = function (now) {
    return (now || new Date()).toLocaleDateString('sv-SE', { timeZone: document.documentElement.dataset.timeZone });
  };
  var columns = {
    entry_date: t('Entry date'), journal_id: t('Journal ID'), description: t('Description'),
    party_name: t('Party'), account_type: t('Account type'), debit: t('Debit'), credit: t('Credit'),
    running_balance: t('Running balance'), balance: t('Balance'), created_by: t('Entry By'),
    invoice_details: t('Invoice details'), serial_number: t('Serial number'), serial_comment: t('Serial comment'),
    item_id: t('Item ID'), item_name: t('Item name'), brand: t('Brand'), model: t('Model'),
    txn_date: t('Transaction date'), particulars: t('Particulars'), reference: t('Reference'),
    qty_in: t('Quantity in'), qty_out: t('Quantity out'), quantity: t('Quantity'), qty: t('Quantity'),
    purchase_price: t('Purchase price'), sale_price: t('Sale price'), profit: t('Profit'),
    cost: t('Cost'), revenue: t('Revenue'), date: t('Date'), name: t('Name'), type: t('Type'),
    amount: t('Amount'), status: t('Status'), units: t('Units'), total_units: t('Total units'),
    units_in_stock: t('Units in stock'), units_sold: t('Units sold'), total_value: t('Total value'),
    stock_value: t('Stock value'), total_stock_value: t('Total stock value'), stock_worth: t('Stock worth'),
    total_quantity: t('Total quantity'), in_stock: t('In stock'), reserved_units: t('Reserved units'),
    available_units: t('Available units'), customer_name: t('Customer'), vendor_name: t('Vendor'),
    invoice_date: t('Invoice date'), invoice_id: t('Invoice ID'), reference_no: t('Reference number'),
    invoice_number: t('Invoice number'), total_amount: t('Total amount'), sale_date: t('Sale date'),
    purchase_date: t('Purchase date'), return_date: t('Return date'), unit_price: t('Unit price'),
    sold_price: t('Sold price'), total_cost: t('Total cost'), total_profit: t('Total profit'),
    total_sales: t('Total sales'), margin: t('Margin'), margin_pct: t('Margin %'),
    opening_balance: t('Opening balance'), closing_balance: t('Closing balance'),
    account: t('Account'), expense: t('Expense'), spent: t('Spent'), debit_balance: t('Debit Balance'), credit_balance: t('Credit Balance'),
    receivable: t('Receivable'), payable: t('Payable'), age: t('Age'), days: t('Days'),
    last_purchase_date: t('Last purchase date'), last_sale_date: t('Last sale date'),
    last_purchase_price: t('Last purchase price'), last_sale_price: t('Last sale price'),
    item_id_out: t('Item ID'), item_name_out: t('Item name'), quantity_out: t('Quantity'),
    serial_number_out: t('Serial number'), serial_comment_out: t('Serial comment'),
    linked_expenses: t('Linked expenses'), final_cost: t('Final cost'),
    running_total_final: t('Running total at final cost')
  };
  root.financeeColumnLabel = function (key) {
    return columns[key] || key.replace(/_/g, ' ');
  };
})(window);
