import 'phone.dart' show Format;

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
