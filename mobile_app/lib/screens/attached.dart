import 'package:material_ui/material_ui.dart';

import '../api.dart';
import '../attached.dart';
import '../desk.dart';
import '../language.dart';
import '../unsaved.dart';
import 'entry_parts.dart';
import 'parts.dart';
import 'places.dart' show openPage, showSheet;
import 'share.dart';

export '../attached.dart';

IconData _icon(FileKind kind) => switch (kind) {
  FileKind.image => Icons.image_outlined,
  FileKind.pdf => Icons.picture_as_pdf_outlined,
};

/// What the website keeps with a document; null when it does not say.
Future<List<StoredFile>?> _filesOf(Desk desk, Doc doc, int number) async {
  final answer = await desk.session.ask('/attachments/${doc.key}/$number/');
  return answer.done ? storedFiles(answer.body) : null;
}

/// The picture and the PDF that go with an entry when it is saved.
class FilesCard extends StatefulWidget {
  const FilesCard({super.key, required this.desk, required this.entry, this.first = false});

  final Desk desk;
  final Unsaved entry;

  /// Whether several are saved at once: the files go with the first of them.
  final bool first;

  @override
  State<FilesCard> createState() => _FilesCardState();
}

class _FilesCardState extends State<FilesCard> {
  /// What the document has already; null while that is not known.
  List<StoredFile>? _stored;
  bool _failed = false;
  String? _said;

  Unsaved get _entry => widget.entry;

  @override
  void initState() {
    super.initState();
    _ask();
  }

  Future<void> _ask() async {
    final number = _entry.number;
    if (number == null) return setState(() => _stored = const []);
    List<StoredFile>? found;
    try {
      found = await _filesOf(widget.desk, _entry.doc, number);
    } on NoAnswer {
      // Told below.
    }
    if (!mounted) return;
    setState(() {
      _stored = found;
      _failed = found == null;
    });
  }

  StoredFile? _storedAs(FileKind kind) => _stored?.where((one) => one.kind == kind).firstOrNull;

  Future<void> _choose(FileKind kind, {bool camera = false}) async {
    setState(() => _said = null);
    AttachedFile? file;
    String? said;
    try {
      // Straight after the tap: a phone opens its files for nothing else.
      file = await widget.desk.phone.choose(kind, camera: camera);
      if (file == null) return;
      said = kind.problem(file);
    } catch (_) {
      said = tr('The file could not be read. Choose it again.');
    }
    if (!mounted) return;
    if (said == null &&
        tooMuch([
          file!,
          for (final (one, other) in _entry.chosen)
            if (one != kind) other,
        ])) {
      said = tr('The two files are too large together. Choose a smaller one.');
    }
    if (said == null && _storedAs(kind) != null) {
      final yes = await sure(
        context,
        tr('Replace attachment?'),
        switch (kind) {
          FileKind.image => tr('The picture that is attached now is replaced when you save.'),
          FileKind.pdf => tr('The PDF that is attached now is replaced when you save.'),
        },
        tr('Continue'),
        grave: false,
      );
      if (!yes || !mounted) return;
    }
    if (said != null) return setState(() => _said = said);
    _entry.attach(kind, file);
  }

  Future<void> _picture() => showSheet(
    context,
    tr('Photo'),
    (sheet) => [
      for (final (camera, icon, label) in [
        (true, Icons.photo_camera_outlined, tr('Take a photo')),
        (false, Icons.photo_library_outlined, tr('Choose a picture')),
      ])
        ListTile(
          leading: Stamp(icon),
          title: Text(label),
          onTap: () {
            _choose(FileKind.image, camera: camera);
            Navigator.of(sheet).pop();
          },
        ),
    ],
  );

  bool _has(FileKind kind) => (_entry.fileOf(kind) ?? _storedAs(kind)) != null;

  Widget _line(FileKind kind) {
    final chosen = _entry.fileOf(kind), stored = _storedAs(kind);
    if (chosen == null) {
      return stored == null
          ? const SizedBox.shrink()
          : ListTile(
              leading: Stamp(_icon(kind)),
              title: Text(apart(stored.name), maxLines: 1, overflow: TextOverflow.ellipsis),
              subtitle: Text(sizeText(stored.size)),
            );
    }
    return ListTile(
      leading: kind == FileKind.image ? _Small(chosen) : Icon(_icon(kind)),
      title: Text(apart(chosen.name), maxLines: 1, overflow: TextOverflow.ellipsis),
      subtitle: Text(sizeText(chosen.bytes.length)),
      trailing: RemoveButton(chosen.name, () => _entry.attach(kind, null)),
    );
  }

  @override
  Widget build(BuildContext context) => ListenableBuilder(
    listenable: _entry,
    builder: (context, _) => Section(
      title: tr('Attachments'),
      icon: Icons.attach_file,
      children: [
        for (final kind in FileKind.values) _line(kind),
        Padding(
          // A file's own line leaves room under it.
          padding: EdgeInsets.fromLTRB(16, FileKind.values.any(_has) ? 4 : 16, 16, 16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            spacing: 12,
            children: [
              if (_entry.gone.isNotEmpty)
                Notice(
                  tr('Files are not kept on this phone. Choose again: %(names)s', {
                    'names': _entry.gone.values.map(apart).join(', '),
                  }),
                  tone: Tone.warn,
                ),
              if (_said case final said?) Notice(said),
              if (_failed)
                Retry(() {
                  setState(() => _failed = false);
                  _ask();
                }, text: tr('The attached files could not be loaded.'))
              else if (_stored == null)
                const Waiting()
              else
                Row(
                  spacing: 12,
                  children: [
                    for (final (icon, label, press) in [
                      (Icons.add_a_photo_outlined, tr('Photo'), _picture),
                      (Icons.picture_as_pdf_outlined, 'PDF', () => _choose(FileKind.pdf)),
                    ])
                      Expanded(
                        child: OutlinedButton.icon(onPressed: press, icon: Icon(icon), label: Text(label)),
                      ),
                  ],
                ),
              if (widget.first && _entry.chosen.isNotEmpty) Text(tr('The files are attached to the first amount.')),
            ],
          ),
        ),
      ],
    ),
  );
}

class _Small extends StatelessWidget {
  const _Small(this.file);

  final AttachedFile file;

  @override
  Widget build(BuildContext context) => ClipRRect(
    borderRadius: BorderRadius.circular(8),
    child: Image.memory(
      file.bytes,
      width: 48,
      height: 48,
      cacheWidth: 144,
      fit: BoxFit.cover,
      gaplessPlayback: true,
      errorBuilder: (_, _, _) => const Icon(Icons.image_outlined),
    ),
  );
}

/// The files of a saved document. Nothing where it has none.
class StoredFiles extends StatefulWidget {
  const StoredFiles({super.key, required this.desk, required this.doc, required this.number});

  final Desk desk;
  final Doc doc;
  final int number;

  @override
  State<StoredFiles> createState() => _StoredFilesState();
}

class _StoredFilesState extends State<StoredFiles> {
  List<StoredFile> _files = const [];
  bool _failed = false;

  bool get _on => widget.doc.files && widget.desk.stage.on('attachments');

  @override
  void initState() {
    super.initState();
    if (_on) _ask();
  }

  Future<void> _ask() async {
    List<StoredFile>? found;
    try {
      found = await _filesOf(widget.desk, widget.doc, widget.number);
    } on NoAnswer {
      // Told below.
    }
    if (!mounted) return;
    setState(() {
      _files = found ?? const [];
      _failed = found == null;
    });
  }

  @override
  Widget build(BuildContext context) {
    if (_failed) {
      return Retry(() {
        setState(() => _failed = false);
        _ask();
      }, text: tr('The attached files could not be loaded.'));
    }
    if (_files.isEmpty) return const SizedBox.shrink();
    return Section(
      title: tr('Attachments'),
      icon: Icons.attach_file,
      children: [
        for (final one in _files)
          ListTile(
            leading: Stamp(_icon(one.kind)),
            title: Text(apart(one.name), maxLines: 2, overflow: TextOverflow.ellipsis),
            subtitle: Text(sizeText(one.size)),
            trailing: const Icon(Icons.chevron_right),
            onTap: () => openPage(
              context,
              FilePage(
                desk: widget.desk,
                file: one,
                address: '/attachments/${widget.doc.key}/${widget.number}/${one.kind.name}/download/',
              ),
            ),
          ),
      ],
    );
  }
}

/// An attached file: the picture itself, and the ways to send either on.
class FilePage extends StatefulWidget {
  const FilePage({super.key, required this.desk, required this.file, required this.address});

  final Desk desk;
  final StoredFile file;
  final String address;

  @override
  State<FilePage> createState() => _FilePageState();
}

class _FilePageState extends State<FilePage> {
  AttachedFile? _file;
  String? _why;

  @override
  void initState() {
    super.initState();
    _ask();
  }

  @override
  void dispose() {
    // The next one who signs in finds nothing of it in the phone's memory.
    if (_file case final file?) MemoryImage(file.bytes).evict();
    super.dispose();
  }

  Future<void> _ask() async {
    AttachedFile? file;
    var why = tr('The attached files could not be loaded.');
    try {
      final answer = await widget.desk.session.ask(widget.address, raw: true);
      if (answer.bytes case final bytes?) {
        file = (name: widget.file.name, type: widget.file.type, bytes: bytes);
      } else if (answer.message.isNotEmpty) {
        why = answer.message;
      }
    } on NoAnswer {
      why = NoAnswer.message;
    }
    if (!mounted) return;
    setState(() {
      _file = file;
      _why = file == null ? why : null;
    });
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: Text(apart(widget.file.name))),
    body: PageBody(
      children: switch (_file) {
        final file? => [
          if (widget.file.kind == FileKind.image) _picture(context, file),
          ShareBox(
            desk: widget.desk,
            name: file.name,
            word: file.name.split('.').last.toUpperCase(),
            icon: _icon(widget.file.kind),
            make: () async => widget.desk.phone.prepared(file),
          ),
        ],
        null when _why != null => [
          Retry(() {
            setState(() => _why = null);
            _ask();
          }, text: _why),
        ],
        null => const [Waiting()],
      },
    ),
  );

  Widget _picture(BuildContext context, AttachedFile file) => Semantics(
    button: true,
    label: tr('Enlarge'),
    child: Card(
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: () => openPage(context, _LargePage(file)),
        child: ConstrainedBox(
          constraints: BoxConstraints(minHeight: 160, maxHeight: MediaQuery.sizeOf(context).height * .6),
          child: Image.memory(file.bytes, fit: BoxFit.contain, errorBuilder: _unreadable),
        ),
      ),
    ),
  );
}

Widget _unreadable(BuildContext context, Object _, StackTrace? _) => Padding(
  padding: const EdgeInsets.all(16),
  child: Notice(tr('This picture cannot be shown here. Share or download it to open it.'), tone: Tone.plain),
);

/// A picture over the whole screen, to look at closely.
class _LargePage extends StatelessWidget {
  const _LargePage(this.file);

  final AttachedFile file;

  @override
  Widget build(BuildContext context) => Scaffold(
    backgroundColor: Colors.black,
    appBar: AppBar(
      backgroundColor: Colors.black,
      foregroundColor: Colors.white,
      title: Text(apart(file.name), style: const TextStyle(color: Colors.white)),
    ),
    body: SizedBox.expand(
      child: InteractiveViewer(
        maxScale: 8,
        child: Image.memory(file.bytes, fit: BoxFit.contain, errorBuilder: _unreadable),
      ),
    ),
  );
}
