import 'package:material_ui/material_ui.dart';

import '../desk.dart';
import '../language.dart';
import 'all.dart' show CompanyTitle;
import 'parts.dart';
import 'places.dart';

/// The pages of the website this person may open, under the headings of its
/// side panel.
class PlaceList extends StatelessWidget {
  const PlaceList(this.desk, {super.key, required this.reports});

  final Desk desk;
  final bool reports;

  @override
  Widget build(BuildContext context) => Column(
    crossAxisAlignment: CrossAxisAlignment.stretch,
    spacing: 22,
    children: [
      for (final MapEntry(key: group, value: places) in placesOf(desk.stage, reports: reports).entries)
        Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          spacing: 10,
          children: [
            Titled(group.label.now, icon: group.icon),
            Pairs([
              for (final place in places)
                Door(place.icon, place.label.now, () => openPlace(context, desk, place), tone: place.tone),
            ], gap: 10),
          ],
        ),
    ],
  );
}

class ReportsPage extends StatelessWidget {
  const ReportsPage({super.key, required this.desk});

  final Desk desk;

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(titleSpacing: 16, title: CompanyTitle(tr('Reports'), desk.stage.company)),
    body: PageBody(children: [PlaceList(desk, reports: true)]),
  );
}
