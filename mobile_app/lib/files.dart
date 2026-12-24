import 'amounts.dart';
import 'drafts.dart' show draftState;
import 'language.dart' show Phrase, tr;
import 'phone.dart' show Format;
import 'reports.dart' show plain;

/// A file a page can give out, where the company has that switch on.
class FileOffer {
  const FileOffer({
    required this.format,
    required this.needs,
    required this.name,
    required this.document,
    this.scripts,
    this.label = '',
  });

  final Format format;
  final String needs;
  final String name;

  /// What web/phone.js makes it from.
  final Map<String, Object?> document;

  /// Which of the website's scripts it takes (SCRIPTS in mobile/views.py);
  /// those of its format unless told otherwise.
  final String? scripts;

  /// What sets it apart from another of the same format.
  final String label;
}

/// A log of the company's as a PDF and as a list for Excel: its [rows] as each
/// of the two has them, and the [sums] they come to. A cell is a text, or
/// {'day': …} or {'month': …}, which the script writes as the website does.
List<FileOffer> logFiles(
  String name, {
  required String title,
  required List<String> head,
  required List<List<Object>> rows,
  required List<List<Object>> list,
  required List<(String, Object?)> sums,
  List<int> figures = const [],
}) => [
  FileOffer(
    format: Format.pdf,
    needs: 'pdf_export.reports',
    name: '$name.pdf',
    scripts: 'table',
    document: {
      'filename': '$name.pdf',
      'drawn': [
        'FinanceeFigureFiles',
        'log',
        [
          {
            'title': title,
            'head': head,
            'figures': figures,
            'rows': rows,
            'sums': [
              for (final (name, sum) in sums) [name, full(amount(sum))],
            ],
          },
        ],
      ],
    },
  ),
  FileOffer(
    format: Format.csv,
    needs: 'excel_export',
    name: '$name.csv',
    scripts: 'table',
    document: {
      'filename': '$name.csv',
      'made': [
        'FinanceeFigureFiles',
        'csv',
        [
          [
            head,
            ...list,
            const <Object>[],
            for (final (name, sum) in sums) [name, plain(sum)],
          ],
        ],
      ],
    },
  ),
];

/// What the website's scripts leave in English in every language, and what the
/// app says there: the head of a column, the kind of a document, a state.
/// web/phone.js puts these words into every file it makes.
Map<String, String> leftInEnglish() => {
  for (final one in const [
    Phrase('Period'),
    Phrase('Date'),
    Phrase('Type'),
    Phrase('Description'),
    Phrase('Debit'),
    Phrase('Credit'),
    Phrase('Balance'),
    Phrase('Dr'),
    Phrase('Cr'),
    Phrase('Opening Balance'),
    Phrase('Opening Cash in Hand'),
    Phrase('Opening Stock'),
    Phrase('Owner Withdrawal'),
    Phrase('Owner Capital Injection'),
    Phrase('Sale Invoice'),
    Phrase('Purchase Invoice'),
    Phrase('Receipt'),
    Phrase('Payment'),
    Phrase('Sale Return'),
    Phrase('Purchase Return'),
    Phrase('Contra Entry'),
    Phrase('Invoice'),
    Phrase('Customer'),
    Phrase('Vendor'),
    Phrase('Party'),
    Phrase('Item'),
    Phrase('Serial'),
    Phrase('Serials'),
    Phrase('Qty'),
    Phrase('Total'),
    Phrase('Amount'),
    Phrase('Method'),
    Phrase('Cash'),
    Phrase('Notes'),
    Phrase('Status'),
    Phrase('Draft'),
    Phrase('Returns'),
    Phrase('Generated'),
    Phrase(
      'PROFORMA ONLY - this is not a tax invoice and no payment is due against it. These goods are reserved; a sale invoice is raised when the rate is agreed.',
    ),
  ])
    one.english: one.now,
  for (final state in const [
    'Open',
    'Partially Converted',
    'Converted',
    'Cancelled',
    'Sale deleted',
    'Sale partly deleted',
  ])
    state: draftState(state),
  'TOTALS': tr('Total'),
  'Dr/Cr': '${tr('Dr')}/${tr('Cr')}',
  'Sales Return': tr('Sale Return'),
  'Return': tr('Sale Return'),
  'Drafts': tr('Draft Invoices'),
  'Reserved': tr('Pieces held'),
  'Indicative': tr('Indicative value'),
};
