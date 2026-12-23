// The figures of the dashboard, held to what the website's own script makes of
// the same answers (tool/website_cases.js writes website_cases.json).
import 'dart:convert';
import 'dart:io';

import 'package:financee_go/amounts.dart';
import 'package:financee_go/api.dart';
import 'package:financee_go/board.dart';
import 'package:financee_go/said.dart';
import 'package:flutter_test/flutter_test.dart';

final Json cases = jsonDecode(File('test/website_cases.json').readAsStringSync()) as Json;

/// Without the marks that keep a name in order on a page written from right to left.
String bare(String text) => text.replaceAll(RegExp('[\u2066-\u2069]'), '');

Json sheet(Sheet table) => {'title': table.title, 'head': table.head, 'body': table.body};

void main() {
  test('an amount reads as on the website', () {
    for (final MapEntry(key: currency, value: rows) in (cases['numbers'] as Json).entries) {
      for (final row in (rows as List).cast<Json>()) {
        final it = amount(row['value']), about = '${row['value']} $currency';
        expect(whole(it), row['whole'], reason: about);
        expect(said(it, currency), row['said'], reason: about);
        expect(lakhWords(it), row['lakh'], reason: about);
        expect(printed(it, currency), row['printed'], reason: about);
        expect(exact(it), '${row['exact']}'.replaceFirst('${signOf(currency)} ', ''), reason: about);
      }
    }
  });

  test('half a hundredth is rounded on its digits, and text is never made a fraction', () {
    expect(
      [
        for (final text in ['1.005', '-1.005', '2.675', '1e3', '.5', '5.', ' 7 ']) cents(text),
      ],
      [101, -101, 268, 100000, 50, 500, 700],
    );
    expect(cents('99999999999999.99'), 9999999999999999);
    expect([cents(''), cents(null), cents('—'), cents('.')], [null, null, null, null]);
    expect('${cents('-0.001')}', '0');
  });

  test('a time begins and ends on the days the website asks for', () {
    for (final one in (cases['spans'] as List).cast<Json>()) {
      for (final span in Span.values) {
        expect(span.asked('${one['today']}'), (one['spans'] as Json)[span.name], reason: '${one['today']} $span');
      }
    }
  });

  for (final book in (cases['books'] as List).cast<Json>()) {
    final answers = book['answers'] as Json, today = '${book['today']}', currency = '${book['currency']}';
    final sheets = Sheets(currency), expected = book['sheets'] as Json;
    List<Object?> amounts(List<Owed> list) => [
      for (final one in list) [one.name, one.balance],
    ];

    group('${book['name']}:', () {
      test('sale and profit, for each time', () {
        for (final MapEntry(key: name, value: it as Json) in (book['trends'] as Json).entries) {
          final trend = Trend(Span.values.byName(name), answers['dash/sales/chart/'], today);
          expect(
            [
              for (final bar in trend.bars) [bar.day, bar.sale, bar.profit],
            ],
            it['bars'],
            reason: name,
          );
          expect([trend.days, trend.sale, trend.profit], [it['days'], it['sale'], it['profit']], reason: name);
          expect(said(trend.average, currency), it['average'], reason: name);
          expect(trend.best == null ? null : [trend.best!.day, trend.best!.sale], it['best'], reason: name);
          expect(sheet(sheets.trend(trend)), it['sheet'], reason: name);
        }
        final month = book['month'] as Json, so = monthSoFar(answers['dash/sales/chart/'], today);
        expect(so.profit, month['profit']);
        expect(said(so.yesterday, currency), month['yesterday']);
      });

      test('who owes, who is owed, and for how long', () {
        expect(amounts(owed(answers['receivable/'], collect: true)), book['collect']);
        expect(amounts(owed(answers['payable/'], collect: false)), book['pay']);
        expect(amounts(balances(answers['party-balances/'])), book['balances']);
        expect(amounts(expenseBalances(answers['expense-party-balances/'])), book['expenseBalances']);
        final ages = answers['dash/receivables/aging/'], known = book['ages'] as Json;
        List<Object?> rows(List<Owed> list) => [
          for (final one in list) [one.id, one.name, one.balance, one.days],
        ];
        expect(rows(aged(ages)), known['all']);
        expect(rows(aged(ages, Age.old)), known['old']);
        expect(rows(aged(ages, Age.middle)), known['mid']);
        expect(rows(aged(ages, Age.fresh)), known['fresh']);
        expect([for (final one in aged(ages)) waitOf(one.days)?.text ?? ''], book['waits']);
      });

      test('what was spent', () {
        final list = ranked(answers['dash/expenses/categories/']), all = spentInAll(list);
        expect([
          for (final one in list) [one.name, said(one.amount, currency), '${share(one.amount, all)}%'],
          if (list.isNotEmpty) ['Total', said(all, currency), ''],
        ], book['ranks']);
        final day = spentToday(answers['dash/expenses/descriptions/'], answers['dash/expenses/kpi/']);
        final known = book['expensesToday'] as Json;
        expect([
          for (final one in day.list) [one.name, one.about, one.amount, one.count],
        ], known['list']);
        expect(day.total, known['total']);
      });

      test('the stock, and the company\'s own money', () {
        const states = {Shelf.out: 'out', Shelf.low: 'low', Shelf.enough: 'ok'};
        expect([
          for (final one in items(answers['dash/stock/low/']))
            [one.name, one.category, one.pieces, one.price, states[one.shelf]],
        ], book['stock']);
        expect([
          for (final one in accounts(answers['bank-accounts/'])) [one['account'], bankBalance(one)],
        ], book['banks']);
      });

      test('what needs the owner\'s eye', () {
        const tones = {Tone.bad: 'danger', Tone.warn: 'warn', Tone.plain: 'info'};
        final list = needs(
          alerts: answers['dash/alerts/'],
          stock: answers['dash/stock/kpi/'],
          items: items(answers['dash/stock/low/']),
          drafts: answers['dash/drafts/'],
          currency: currency,
        );
        expect([
          for (final one in list) [tones[one.tone], bare(one.title), bare(one.text)],
        ], book['attention']);
      });

      test('the table of each card, for its PDF', () {
        final low = answers['dash/stock/low/'];
        final made = {
          'low5': sheets.low(runningOut(low, none: false)),
          'low1': sheets.low(runningOut(low, none: true)),
          'age': sheets.ages(answers['dash/receivables/aging/']),
          'exp': sheets.expenses(answers['dash/expenses/categories/']),
          'topc': sheets.best(answers['dash/customers/top/'], customers: true),
          'tops': sheets.best(answers['dash/vendors/top/'], customers: false),
          'fast': sheets.fast(answers['dash/stock/fast/']),
          'stale': sheets.still(answers['dash/stock/stale/']),
          'drafts': sheets.drafts(answers['dash/drafts/']),
          'parties': sheets.everyBalance(balances(answers['party-balances/'])),
          'tx': sheets.entries(answers['dash/transactions/recent/']),
        };
        expect(made.keys.toSet(), expected.keys.toSet());
        for (final MapEntry(key: name, value: table) in made.entries) {
          // A company without a draft has no such list to print at all.
          expect(expected[name] == null ? null : sheet(table), expected[name], reason: name);
        }
      });
    });
  }
}
