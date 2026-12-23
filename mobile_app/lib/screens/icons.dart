import 'package:material_ui/material_ui.dart';

import '../phone.dart' show Format;

/// Every picture that stands for something of the business, so that it is the
/// same one wherever that is met.

/// Icons.login and Icons.logout, which turn with the writing: the arrow goes in
/// at the start of a line and out at its end.
const signInIcon = IconData(0xe3b2, fontFamily: 'MaterialIcons', matchTextDirection: true);
const signOutIcon = IconData(0xe3b3, fontFamily: 'MaterialIcons', matchTextDirection: true);

/// Of a file to send (lib/phone.dart).
IconData fileIcon(Format format) => switch (format) {
  Format.pdf => Icons.picture_as_pdf_outlined,
  Format.csv => Icons.table_view_outlined,
  Format.xlsx => Icons.grid_on,
};
