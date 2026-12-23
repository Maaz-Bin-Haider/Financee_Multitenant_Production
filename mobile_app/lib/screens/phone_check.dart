import 'package:material_ui/material_ui.dart';

import '../desk.dart';
import '../language.dart';
import '../serials.dart';
import 'places.dart' show openPage;
import 'parts.dart';
import 'serials.dart';
import 'share.dart';

/// What only a real phone can prove: its camera, and its share window. Worth
/// a minute on every new phone.
class PhoneCheckPage extends StatelessWidget {
  const PhoneCheckPage({super.key, required this.desk, required this.serials});

  final Desk desk;
  final SerialList serials;

  @override
  Widget build(BuildContext context) {
    final facts = desk.phone.facts;
    return Scaffold(
      appBar: AppBar(title: Text(tr('Check this phone'))),
      body: PageBody(
        children: [
          Notice(tr('Nothing you do here is saved in the accounts.'), tone: Tone.plain),
          ListenableBuilder(
            listenable: serials,
            builder: (context, _) => _Task(
              icon: Icons.qr_code_scanner,
              title: tr('Scan serials'),
              text: serials.items.isEmpty
                  ? tr('Scan a real box, type a serial, or paste a list.')
                  : tr('Serials on the list: %(count)s', {'count': serials.items.length}),
              onTap: () => openPage(context, SerialsPage(phone: desk.phone, serials: serials)),
            ),
          ),
          _Task(
            icon: Icons.picture_as_pdf_outlined,
            title: tr('Share a sample PDF'),
            text: tr('Send a made-up invoice to yourself on WhatsApp.'),
            onTap: () => openPage(context, SamplePage(desk: desk)),
          ),
          Section(
            title: tr('This phone'),
            icon: Icons.phone_android,
            children: [
              _Fact(tr('Opened from the Home Screen'), facts.homeScreen),
              _Fact(tr('Secure address'), facts.secure),
              _Fact(tr('Camera available'), facts.camera),
              _Fact(tr('Can share PDF files'), facts.sharing),
            ],
          ),
        ],
      ),
    );
  }
}

class _Task extends StatelessWidget {
  const _Task({required this.icon, required this.title, required this.text, required this.onTap});

  final IconData icon;
  final String title;
  final String text;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) => Card(
    clipBehavior: Clip.antiAlias,
    child: ListTile(
      contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
      leading: Icon(icon, size: 32, color: Theme.of(context).colorScheme.primary),
      title: Text(title),
      subtitle: Text(text),
      trailing: const Icon(Icons.chevron_right),
      onTap: onTap,
    ),
  );
}

class _Fact extends StatelessWidget {
  const _Fact(this.text, this.yes);

  final String text;
  final bool yes;

  @override
  Widget build(BuildContext context) => Line(
    text,
    icon: yes ? Icons.check_circle_outline : Icons.cancel_outlined,
    iconTone: yes ? Tone.good : Tone.bad,
    figure: yes ? tr('Yes') : tr('No'),
    tone: yes ? Tone.good : Tone.bad,
  );
}
