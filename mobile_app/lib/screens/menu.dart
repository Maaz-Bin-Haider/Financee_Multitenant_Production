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
    spacing: 16,
    children: [
      for (final MapEntry(key: group, value: places) in placesOf(desk.stage, reports: reports).entries)
        Section(
          title: group.label.now,
          icon: group.icon,
          children: [
            for (final place in places)
              ListTile(
                leading: Pic(place.icon),
                title: Text(place.label.now),
                trailing: const Icon(Icons.chevron_right),
                onTap: () => openPlace(context, desk, place),
              ),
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
    appBar: AppBar(title: CompanyTitle(tr('Reports'), desk.stage.company)),
    body: PageBody(children: [PlaceList(desk, reports: true)]),
  );
}
