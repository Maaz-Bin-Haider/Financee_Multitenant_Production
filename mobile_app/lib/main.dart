import 'package:flutter_web_plugins/url_strategy.dart';
import 'package:material_ui/material_ui.dart';

import 'api.dart';
import 'app.dart';
import 'language.dart';
import 'phone_web.dart';
import 'session.dart';
import 'vault_web.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized(); // before any file of the app is asked for
  usePathUrlStrategy();
  final phone = WebPhone();
  final session = Session(
    Api(PrivateClient(), () => phone.csrfToken),
    speak: (language) async => phone.speak(language, await speak(language)),
    letters: loadAllLetters,
    restart: phone.restart,
    vault: WebVault(),
    last: WebPhone.lastSpoken,
  );
  loadAllLetters().ignore(); // on their way while the server answers
  runApp(PhoneApp(phone: phone, session: session..begin()));
}
