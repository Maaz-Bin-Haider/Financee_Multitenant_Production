/// What the website's own scripts made of the answers in website_cases.json
/// (tool/website_cases.js), beside what the app makes of the same.
library;

import 'package:financee_go/api.dart' show Json;
import 'package:financee_go/files.dart';
import 'package:financee_go/language.dart' show printedDay;
import 'package:financee_go/reports.dart' show plain;
import 'package:material_ui/material_ui.dart' show DateTimeRange;

import 'open.dart';

List<Json> cases(String name) => (websiteCases[name] as List).cast<Json>();

DateTimeRange? daysOf(Json one) => switch ((one['from'], one['to'])) {
  (final String from, final String to) when from.isNotEmpty => DateTimeRange(
    start: DateTime.parse(from),
    end: DateTime.parse(to),
  ),
  _ => null,
};

/// What a spreadsheet reads of rows that go to FinanceeReportTable.cells.
String quoted(List<Object?> rows) => [
  for (final row in rows.cast<List<Object?>>())
    [
      for (final one in row)
        '"${(one is String && RegExp(r'^[=+\-@]').hasMatch(one) ? "'$one" : plain(one)).replaceAll('"', '""')}"',
    ].join(','),
].join('\n');

/// The days among the filters as web/report_table.js writes them in English.
List<List<Object?>> inEnglish(Object? filters) => [
  for (final [name, value] in (filters! as List).cast<List<Object?>>())
    [name, value is Json ? printedDay('${value['day']}') : value],
];

Object? given(FileOffer file, String how) => ((file.document[how]! as List)[2] as List).first;

/// The rows that the search of the website's page left, or all of them.
List<T>? leftOf<T>(Json one, List<T> rows) => switch (one['kept']) {
  final List<Object?> kept => [for (final n in kept.cast<int>()) rows[n]],
  _ => null,
};
