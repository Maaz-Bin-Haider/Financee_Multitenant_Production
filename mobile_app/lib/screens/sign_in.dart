import 'package:material_ui/material_ui.dart';

import '../app.dart' show appName;
import '../language.dart';
import '../phone.dart';
import '../session.dart';
import 'icons.dart';
import 'parts.dart';

/// The app's own mark, over the pages before anyone is let in.
class Brand extends StatelessWidget {
  const Brand({super.key});

  @override
  Widget build(BuildContext context) => Night(
    padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 30),
    child: Column(
      spacing: 14,
      children: [
        ExcludeSemantics(
          child: DecoratedBox(
            decoration: const BoxDecoration(
              borderRadius: BorderRadius.all(Radius.circular(20)),
              boxShadow: [BoxShadow(color: Color(0x66060B1D), blurRadius: 24, offset: Offset(0, 10))],
            ),
            child: ClipRRect(
              borderRadius: BorderRadius.circular(20),
              child: Image.asset('assets/logo.png', width: 84, height: 84),
            ),
          ),
        ),
        Builder(
          builder: (context) => Text(
            appName,
            style: Theme.of(context).textTheme.headlineSmall?.copyWith(color: Theme.of(context).colorScheme.onSurface),
            textAlign: TextAlign.center,
          ),
        ),
      ],
    ),
  );
}

/// No answer from the server, and what can be done about it.
class StoppedPage extends StatelessWidget {
  const StoppedPage({super.key, required this.session, required this.stage});

  final Session session;
  final Stopped stage;

  @override
  Widget build(BuildContext context) => Scaffold(
    body: PageBody(
      centred: true,
      children: [
        const Brand(),
        Notice(stage.message, tone: Tone.plain),
        FilledButton.icon(onPressed: session.refresh, icon: const Icon(Icons.refresh), label: Text(tr('Try again'))),
      ],
    ),
  );
}

/// The server knows who this is, and the app stays shut for them: why, and
/// the ways on.
class ShutPage extends StatefulWidget {
  const ShutPage({super.key, required this.phone, required this.session, required this.stage});

  final Phone phone;
  final Session session;
  final Shut stage;

  @override
  State<ShutPage> createState() => _ShutPageState();
}

class _ShutPageState extends State<ShutPage> with _Asking {
  @override
  Widget build(BuildContext context) {
    final Shut(:why, :message, :company) = widget.stage;
    // Where the website is open to them, it does what the app would.
    final website = why == Closed.notAllowed || why == Closed.off;
    return Scaffold(
      body: PageBody(
        centred: true,
        children: [
          const Brand(),
          if (company.isNotEmpty)
            Text(company, style: Theme.of(context).textTheme.titleMedium, textAlign: TextAlign.center),
          Notice(
            message.isEmpty ? why.words.now : '${why.words.now}\n$message',
            tone: why == Closed.blocked ? Tone.bad : Tone.warn,
          ),
          if (problem case final text?) Notice(text),
          if (why == Closed.notAllowed)
            Text(tr('Ask the person who manages your system to switch it on.'), textAlign: TextAlign.center),
          BusyButton(
            label: tr('Try again'),
            icon: Icons.refresh,
            busy: busy,
            onPressed: () => ask(() async {
              await widget.session.refresh();
              return null;
            }),
          ),
          if (website)
            OutlinedButton.icon(
              onPressed: () => widget.phone.openWebsite('/home/'),
              icon: const Icon(Icons.open_in_new),
              label: Text(tr('Open the website')),
            ),
          OutlinedButton.icon(
            onPressed: busy ? null : () => ask(widget.session.signOut),
            icon: const Icon(signOutIcon),
            label: Text(tr('Sign out')),
          ),
        ],
      ),
    );
  }
}

/// In a window of the app whose place another has taken.
class ElsewherePage extends StatelessWidget {
  const ElsewherePage({super.key, required this.phone});

  final Phone phone;

  @override
  Widget build(BuildContext context) => Scaffold(
    body: PageBody(
      centred: true,
      children: [
        const Brand(),
        Notice(
          tr('The app is open in another window. It works in one at a time, so that nothing is saved twice.'),
          tone: Tone.plain,
        ),
        FilledButton.icon(
          onPressed: phone.restart,
          icon: const Icon(Icons.phone_android),
          label: Text(tr('Use it here')),
        ),
      ],
    ),
  );
}

/// What a page does with the answer to its question.
mixin _Asking<T extends StatefulWidget> on State<T> {
  bool busy = false;
  String? problem;

  Future<void> ask(Future<String?> Function() question) async {
    if (busy) return;
    setState(() {
      busy = true;
      problem = null;
    });
    final answer = await question();
    if (!mounted) return;
    setState(() {
      busy = false;
      problem = answer;
    });
  }
}

class SignInPage extends StatefulWidget {
  const SignInPage({super.key, required this.session, required this.stage});

  final Session session;
  final SignedOut stage;

  @override
  State<SignInPage> createState() => _SignInPageState();
}

class _SignInPageState extends State<SignInPage> with _Asking {
  final _name = TextEditingController();
  final _password = TextEditingController();
  bool _hidden = true;

  @override
  void dispose() {
    _name.dispose();
    _password.dispose();
    super.dispose();
  }

  void _signIn() {
    if (_name.text.trim().isEmpty || _password.text.isEmpty) {
      setState(() => problem = tr('Please enter both username and password.'));
      return;
    }
    ask(() => widget.session.signIn(_name.text, _password.text));
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    body: PageBody(
      centred: true,
      children: [
        const Brand(),
        if (problem ?? widget.stage.message case final text when text.isNotEmpty)
          Notice(text, tone: problem == null ? Tone.plain : Tone.bad),
        AutofillGroup(
          child: Column(
            spacing: 16,
            children: [
              TextField(
                controller: _name,
                decoration: InputDecoration(labelText: tr('Username'), prefixIcon: const Icon(Icons.person_outline)),
                autofillHints: const [AutofillHints.username],
                autocorrect: false,
                enableSuggestions: false,
                textInputAction: TextInputAction.next,
              ),
              TextField(
                controller: _password,
                obscureText: _hidden,
                decoration: InputDecoration(
                  labelText: tr('Password'),
                  prefixIcon: const Icon(Icons.lock_outline),
                  suffixIcon: IconButton(
                    onPressed: () => setState(() => _hidden = !_hidden),
                    tooltip: _hidden ? tr('Show password') : tr('Hide password'),
                    icon: Icon(_hidden ? Icons.visibility_outlined : Icons.visibility_off_outlined),
                  ),
                ),
                autofillHints: const [AutofillHints.password],
                textInputAction: TextInputAction.go,
                onSubmitted: (_) => _signIn(),
              ),
            ],
          ),
        ),
        BusyButton(label: tr('Sign in'), icon: signInIcon, busy: busy, onPressed: _signIn),
      ],
    ),
  );
}
