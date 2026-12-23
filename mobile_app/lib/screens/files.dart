import 'package:material_ui/material_ui.dart';

import '../desk.dart';
import '../files.dart';
import '../language.dart';
import 'parts.dart' show Titled;
import 'places.dart' show showSheet;
import 'share.dart';

export '../files.dart';

/// The files of a list or a report: made once they are asked for.
class FilesButton extends StatelessWidget {
  const FilesButton(this.desk, {super.key, required this.title, required this.files, this.ticket});

  final Desk desk;
  final String title;
  final List<FileOffer> files;

  /// With this the website notes that a file left the app; it came with what
  /// the files are made of.
  final String? ticket;

  @override
  Widget build(BuildContext context) {
    final offered = [
      for (final one in files)
        if (desk.stage.on(one.needs)) one,
    ];
    if (offered.isEmpty) return const SizedBox.shrink();
    return IconButton(
      onPressed: () => showSheet(
        context,
        title,
        (_) => [
          for (final one in offered)
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                spacing: 8,
                children: [
                  if (one.label.isNotEmpty) Titled(one.label),
                  ShareBox(
                    desk: desk,
                    document: one.document,
                    name: one.name,
                    format: one.format,
                    scripts: one.scripts,
                    ticket: ticket,
                  ),
                ],
              ),
            ),
        ],
      ),
      tooltip: tr('Share'),
      icon: const Icon(Icons.ios_share),
    );
  }
}
