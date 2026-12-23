import 'package:material_ui/material_ui.dart';

import '../app.dart' show appName;
import '../desk.dart';
import '../language.dart';
import '../serials.dart';
import '../session.dart';
import 'icons.dart';
import 'parts.dart';
import 'phone_check.dart';

void openPage(BuildContext context, Widget page) =>
    // No name: the address stays as it is. An iPhone may ask for the camera
    // again after the address changes.
    Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => page));

/// The name of the page, and under it the company everything on it is of.
class CompanyTitle extends StatelessWidget {
  const CompanyTitle(this.title, this.company, {super.key});

  final String title;
  final String company;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      mainAxisSize: MainAxisSize.min,
      children: [
        Text(title),
        Text(
          company,
          overflow: TextOverflow.ellipsis,
          style: theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.onSurfaceVariant),
        ),
      ],
    );
  }
}

/// The website's yellow bar: when the subscription ends, or that it has.
class RenewalNotice extends StatelessWidget {
  const RenewalNotice(this.renewal, {super.key});

  final Renewal renewal;

  @override
  Widget build(BuildContext context) => Notice(
    renewal.overdue
        ? [
            tr('Your subscription ended on %(date)s.', {'date': fullDay(renewal.until)}),
            if (renewal.blockedOn case final day?)
              tr('Please renew before %(date)s to keep your access.', {'date': fullDay(day)}),
          ].join('\n')
        : tr('Your subscription ends on %(date)s. Days left: %(days)s', {
            'date': fullDay(renewal.until),
            'days': renewal.days,
          }),
    tone: renewal.overdue ? Tone.bad : Tone.warn,
  );
}

/// Everything that is no page of the business: the language, the look, the
/// account and the phone.
class AllPage extends StatefulWidget {
  const AllPage({super.key, required this.desk, required this.serials});

  final Desk desk;
  final SerialList serials;

  @override
  State<AllPage> createState() => _AllPageState();
}

class _AllPageState extends State<AllPage> {
  bool _busy = false;

  Future<void> _ask(Future<String?> Function() question) async {
    if (_busy) return;
    setState(() => _busy = true);
    final problem = await question();
    if (!mounted) return;
    setState(() => _busy = false);
    if (problem != null) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(problem)));
  }

  /// Smaller rather than broken in two, where three share a line.
  static Widget _oneLine(String word) => FittedBox(fit: BoxFit.scaleDown, child: Text(word, softWrap: false));

  @override
  Widget build(BuildContext context) {
    final desk = widget.desk, stage = desk.stage;
    return Scaffold(
      appBar: AppBar(title: CompanyTitle(appName, stage.company)),
      body: PageBody(
        children: [
          if (stage.renewal case final renewal?) RenewalNotice(renewal),
          Section(
            title: tr('Language'),
            icon: Icons.translate,
            children: [
              RadioGroup<Language>(
                groupValue: language,
                onChanged: (chosen) {
                  if (chosen != null && chosen != language) _ask(() => desk.session.choose(chosen));
                },
                child: Column(
                  children: [
                    for (final one in Language.values)
                      RadioListTile(
                        value: one,
                        enabled: !_busy,
                        // Each in its own letters, so that it is found from any other.
                        title: Text(one.label, locale: one.locale),
                      ),
                  ],
                ),
              ),
            ],
          ),
          Section(
            title: tr('Light or dark'),
            icon: Icons.contrast,
            children: [
              Padding(
                padding: const EdgeInsets.all(12),
                child: Column(
                  spacing: 8,
                  children: [
                    ValueListenableBuilder(
                      valueListenable: desk.look,
                      builder: (context, look, _) => SegmentedButton<Brightness?>(
                        segments: [
                          ButtonSegment(
                            value: Brightness.light,
                            icon: const Icon(Icons.light_mode_outlined),
                            label: _oneLine(tr('Light')),
                          ),
                          ButtonSegment(
                            value: Brightness.dark,
                            icon: const Icon(Icons.dark_mode_outlined),
                            label: _oneLine(tr('Dark')),
                          ),
                          ButtonSegment(
                            value: null,
                            icon: const Icon(Icons.brightness_auto_outlined),
                            label: _oneLine(tr('Automatic')),
                          ),
                        ],
                        selected: {look},
                        showSelectedIcon: false,
                        expandedInsets: EdgeInsets.zero,
                        onSelectionChanged: (chosen) => desk.look.value = chosen.single,
                      ),
                    ),
                    Text(tr('Automatic is light or dark as your phone is.'), textAlign: TextAlign.center),
                  ],
                ),
              ),
            ],
          ),
          Section(
            title: tr('Account'),
            icon: Icons.account_circle_outlined,
            children: [
              ListTile(
                leading: const Icon(Icons.person_outline),
                title: Text(tr('Signed in as %(name)s', {'name': stage.name})),
                subtitle: Text(stage.company),
              ),
              ListTile(
                leading: const Icon(Icons.phonelink_setup),
                title: Text(tr('Check this phone')),
                subtitle: Text(tr('Camera, barcodes and PDF sharing')),
                trailing: const Icon(Icons.chevron_right),
                onTap: () => openPage(context, PhoneCheckPage(desk: desk, serials: widget.serials)),
              ),
              ListTile(
                leading: const Icon(signOutIcon),
                title: Text(tr('Sign out')),
                enabled: !_busy,
                onTap: () => _ask(desk.session.signOut),
              ),
            ],
          ),
        ],
      ),
    );
  }
}
