import 'package:material_ui/material_ui.dart';

import '../ahead.dart';
import '../amounts.dart' show grouped;
import '../desk.dart';
import '../language.dart';
import '../serials.dart';
import '../session.dart';
import 'entry_parts.dart' show sure;
import 'icons.dart';
import 'menu.dart';
import 'parts.dart';
import 'phone_check.dart';
import 'pin.dart';
import 'places.dart';
import 'tiles.dart' show clock;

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

/// Every page but the reports, then the language, the look, the account and the
/// phone.
class AllPage extends StatefulWidget {
  const AllPage({super.key, required this.desk, required this.serials, required this.ahead});

  final Desk desk;
  final SerialList serials;
  final Ahead ahead;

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

  /// What is unfinished goes with its user: the next one must not find it. It
  /// goes only once they are signed out.
  Future<void> _signOut() async {
    final Desk(:unfinished, :session) = widget.desk;
    final left = unfinished.all.where((one) => !one.empty);
    if (left.isNotEmpty) {
      final yes = await sure(
        context,
        tr('Sign out'),
        left.any((one) => one.key != null)
            ? tr(
                'Nobody knows yet whether your last entry was saved. If you sign out now, look for it in the list '
                'before you enter it again.',
              )
            : tr('What you entered and did not save is removed from this phone.'),
        tr('Sign out'),
      );
      if (!yes || !mounted) return;
    }
    await _ask(() async {
      final problem = await session.signOut();
      if (problem == null) unfinished.clear();
      return problem;
    });
  }

  Future<void> _removePin() async {
    final session = widget.desk.session;
    final yes = await sure(
      context,
      tr('Remove the PIN'),
      tr('The app then asks for your username and password, and nothing can be seen without internet.'),
      tr('Remove'),
    );
    if (yes && mounted) await _ask(session.removePin);
  }

  /// Opening the app with a PIN, and what of it is there without internet.
  List<Widget> _pin(Session session) => [
    ListTile(
      leading: const Stamp(Icons.dialpad),
      title: Text(session.door == null ? tr('Set up a PIN') : tr('Change PIN')),
      subtitle: Text(tr('Opens the app in place of your password')),
      trailing: const Icon(Icons.chevron_right),
      onTap: () => openPage(context, PinPage(session: session)),
    ),
    if (session.door != null) ...[
      if (session.face || session.faces)
        SwitchListTile(
          secondary: Stamp(faceIcon),
          title: Text(tr('Face ID or fingerprint')),
          subtitle: Text(tr('Opens the app in place of your PIN')),
          value: session.face,
          onChanged: _busy
              ? null
              : (on) => on ? openPage(context, PinPage(session: session, face: true)) : _ask(session.dropFace),
        ),
      ListTile(
        leading: const Stamp(Icons.lock_open),
        title: Text(tr('Remove the PIN')),
        enabled: !_busy,
        onTap: _removePin,
      ),
      ListenableBuilder(
        listenable: widget.ahead,
        builder: (context, _) {
          final Ahead(:done, :all, :at, :busy) = widget.ahead;
          return ListTile(
            leading: const Stamp(Icons.offline_pin_outlined),
            title: Text(tr('To look at without internet')),
            subtitle: Text(
              busy && all > 0
                  ? tr('Being fetched: %(n)s of %(all)s', {'n': grouped(done), 'all': grouped(all)})
                  : at != null
                  ? tr('All of it is on this phone, from %(time)s', {'time': clock(at)})
                  : tr('What you have looked at is on this phone. The rest follows while the app is open.'),
            ),
          );
        },
      ),
    ],
  ];

  /// Smaller rather than broken in two, where three share a line.
  static Widget _oneLine(String word) => FittedBox(fit: BoxFit.scaleDown, child: Text(word, softWrap: false));

  @override
  Widget build(BuildContext context) {
    final desk = widget.desk, stage = desk.stage;
    return Scaffold(
      appBar: AppBar(titleSpacing: 16, title: CompanyTitle(tr('All'), stage.company)),
      body: PageBody(
        children: [
          PlaceList(desk, reports: false),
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
                leading: const Stamp(Icons.person_outline),
                title: Text(tr('Signed in as %(name)s', {'name': stage.name})),
                subtitle: Text(stage.company),
              ),
              ListenableBuilder(
                listenable: desk.session,
                builder: (context, _) => Column(children: _pin(desk.session)),
              ),
              ListTile(
                leading: const Stamp(Icons.phonelink_setup),
                title: Text(tr('Check this phone')),
                subtitle: Text(tr('Camera, barcodes and PDF sharing')),
                trailing: const Icon(Icons.chevron_right),
                onTap: () => openPage(context, PhoneCheckPage(desk: desk, serials: widget.serials)),
              ),
              ListTile(
                leading: const Stamp(signOutIcon),
                title: Text(tr('Sign out')),
                enabled: !_busy,
                onTap: _signOut,
              ),
            ],
          ),
        ],
      ),
    );
  }
}
