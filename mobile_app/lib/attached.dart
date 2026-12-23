import 'dart:typed_data';

import 'api.dart' show Json;
import 'language.dart';

/// What can be attached to a document: one picture and one PDF, as the website
/// has it (attachments/utils.py). It checks them again.
enum FileKind {
  image(
    types: {'image/jpeg': '.jpg', 'image/png': '.png', 'image/webp': '.webp', 'image/gif': '.gif'},
    also: ['.jpeg'],
    most: 10,
    wrong: Phrase('Image attachment must be JPG, PNG, WEBP, or GIF.'),
    large: Phrase('Image attachment must be 10 MB or smaller.'),
  ),
  pdf(
    types: {'application/pdf': '.pdf'},
    most: 20,
    wrong: Phrase('PDF attachment must be a PDF file.'),
    large: Phrase('PDF attachment must be 20 MB or smaller.'),
  );

  const FileKind({
    required this.types,
    this.also = const [],
    required this.most,
    required this.wrong,
    required this.large,
  });

  /// The types there are, and how the name of each ends.
  final Map<String, String> types;
  final List<String> also;

  /// In megabytes.
  final int most;
  final Phrase wrong;
  final Phrase large;

  /// What the website's page calls it when it sends one.
  String get field => 'attachment_$name';

  /// Why the website would refuse this one; null when it takes it.
  String? problem(AttachedFile file) {
    final called = file.name.toLowerCase();
    if (!types.containsKey(file.type) || ![...types.values, ...also].any(called.endsWith)) return wrong.now;
    return file.bytes.length > most * _mega ? large.now : null;
  }
}

const _mega = 1024 * 1024;

/// What the server takes in one save is 25 MB, with the document itself.
bool tooMuch(Iterable<AttachedFile> files) => files.fold(0, (sum, one) => sum + one.bytes.length) > 24 * _mega;

/// A picture or a PDF, chosen on this phone or kept by the website.
typedef AttachedFile = ({String name, String type, Uint8List bytes});

/// What the website says of the files of a document.
typedef StoredFile = ({FileKind kind, String name, String type, int size});

List<StoredFile> storedFiles(Json body) => [
  if (body['attachments'] case final Json all)
    for (final kind in FileKind.values)
      if (all[kind.name] case final Json one)
        (
          kind: kind,
          name: '${one['file_name'] ?? ''}',
          type: '${one['content_type'] ?? ''}',
          size: (one['file_size'] as num?)?.toInt() ?? 0,
        ),
];

/// "340 KB", "1.2 MB".
String sizeText(int bytes) =>
    ltr(bytes < _mega ? '${(bytes / 1024).ceil()} KB' : '${(bytes / _mega).toStringAsFixed(1)} MB');
