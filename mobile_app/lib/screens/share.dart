import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../api.dart';
import '../desk.dart';
import '../language.dart';
import '../phone.dart';
import 'icons.dart';
import 'parts.dart';

/// A document as a file, made while its page is read, and the ways to send it.
class ShareBox extends StatefulWidget {
  const ShareBox({
    super.key,
    required this.desk,
    this.document = const {},
    required this.name,
    this.format = Format.pdf,
    this.make,
    this.word,
    this.icon,
    this.scripts,
    this.ticket,
  });

  final Desk desk;
  final Format format;

  /// What web/phone.js makes it from.
  final Map<String, Object?> document;

  /// Which of the website's scripts it takes, where they are not those of its
  /// format.
  final String? scripts;

  /// What the file is called until it is made.
  final String name;

  /// The file itself, where it is not made of a [document], with its [word]
  /// and its [icon].
  final Future<PreparedFile> Function()? make;
  final String? word;
  final IconData? icon;

  /// With this the website notes in Team Activity that the file left the app
  /// (activity/exports.py); it came with the figures the file is made of.
  final String? ticket;

  @override
  State<ShareBox> createState() => _ShareBoxState();
}

class _ShareBoxState extends State<ShareBox> {
  Map<String, Object> get _what => {'file': widget.word ?? widget.format.word};
  PreparedFile? _file;
  Said? _said;

  @override
  void initState() {
    super.initState();
    _prepare();
  }

  Future<PreparedFile> _draw() => widget.desk.phone.file(
    widget.format,
    widget.desk.stage.scripts[widget.scripts ?? widget.format.name] ?? const [],
    // The website's page names the company's currency to its scripts.
    {'currency': widget.desk.stage.currency, 'company': widget.desk.stage.company, ...widget.document},
  );

  Future<void> _prepare() async {
    PreparedFile? file;
    try {
      file = await (widget.make ?? _draw)();
    } catch (_) {
      // Said below: a script that did not load, or could not draw.
    }
    if (!mounted) return;
    setState(() {
      _file = file;
      _said = file == null
          ? (
              text: tr('The %(file)s could not be made. Check your internet connection and try again.', _what),
              tone: Tone.bad,
            )
          : null;
    });
  }

  /// As static/js/activity_ping.js does. Nobody waits for it, and a refusal
  /// takes nothing from the user.
  Future<void> _left() async {
    if (widget.ticket case final ticket?) {
      try {
        await widget.desk.session.ask('/activity/record/', send: {'format': widget.format.name, 'token': ticket});
      } on NoAnswer {
        // The file is made all the same.
      }
    }
  }

  void _download(PreparedFile file) {
    file.download();
    _left();
  }

  Future<void> _share(PreparedFile file) async {
    final how = await file.share();
    if (how == Shared.sent) unawaited(_left());
    if (!mounted) return;
    setState(() {
      _said = switch (how) {
        Shared.sent => (text: tr('Sent to the app you chose. Check that it arrived and opens.'), tone: Tone.good),
        Shared.closed => (text: tr('Not shared: the window was closed.'), tone: Tone.plain),
        Shared.failed => (
          text: tr('The share window did not open. Download the %(file)s and send it from there.', _what),
          tone: Tone.bad,
        ),
      };
    });
  }

  @override
  Widget build(BuildContext context) {
    final file = _file;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      spacing: 12,
      children: [
        Card(
          child: ListTile(
            leading: Icon(widget.icon ?? fileIcon(widget.format), size: 32),
            title: FittedBox(
              fit: BoxFit.scaleDown,
              alignment: AlignmentDirectional.centerStart,
              child: Text(ltr(file?.name ?? widget.name)),
            ),
            subtitle: Text(
              file != null
                  ? tr('Ready to send')
                  : _said == null
                  ? tr('Being made…')
                  : tr('Not made'),
            ),
            trailing: file == null || !file.canShare
                ? null
                : IconButton(
                    onPressed: () => _download(file),
                    tooltip: tr('Download'),
                    icon: const Icon(Icons.download),
                  ),
          ),
        ),
        if (file != null)
          if (file.canShare)
            FilledButton.icon(
              onPressed: () => _share(file),
              icon: const Icon(Icons.ios_share),
              label: Text(tr('Share %(file)s', _what)),
            )
          else ...[
            Notice(
              tr(
                'This phone cannot share the %(file)s from here. Download it, then send it from your downloads.',
                _what,
              ),
              tone: Tone.plain,
            ),
            FilledButton.icon(
              onPressed: () => _download(file),
              icon: const Icon(Icons.download),
              label: Text(tr('Download')),
            ),
          ]
        else if (_said != null)
          OutlinedButton.icon(
            onPressed: () {
              setState(() => _said = null);
              _prepare();
            },
            icon: const Icon(Icons.refresh),
            label: Text(tr('Try again')),
          ),
        if (_said case final said?) Notice(said.text, tone: said.tone),
      ],
    );
  }
}

/// A made-up invoice in the website's design, through the phone's own share
/// window.
class SamplePage extends StatelessWidget {
  const SamplePage({super.key, required this.desk});

  final Desk desk;

  static Map<String, Object?> sample({required String company, required String currency, required String today}) => {
    'title': tr('Sample invoice'),
    'module': 'sale',
    'filename': 'Sample_Invoice.pdf',
    'context': '$company   ·   ${tr('Not a real sale')}   ·   ${fullDay(today)}',
    'summary': [
      [tr('Total Items'), '2'],
      [tr('Total quantity'), '4'],
      [tr('Total amount'), '$currency 5,250.00'],
    ],
    'head': [tr('Item'), tr('Serials'), tr('Quantity'), tr('Unit price'), tr('Subtotal')],
    'body': [
      ['PHONE X 128GB', 'SN1001, SN1002, SN1003', '3', '1,450.00', '4,350.00'],
      ['TABLET Y 64GB', 'SN2001', '1', '900.00', '900.00'],
    ],
  };

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: Text(tr('Sample invoice'))),
    body: PageBody(
      children: [
        Text(tr('An invoice with made-up names and amounts.')),
        ShareBox(
          desk: desk,
          document: sample(company: desk.stage.company, currency: desk.stage.currency, today: desk.stage.today),
          name: 'Sample_Invoice.pdf',
        ),
      ],
    ),
  );
}
