import 'package:material_ui/material_ui.dart';

import '../deals.dart' show piecesText;
import '../desk.dart';
import '../language.dart';
import '../whereabouts.dart';
import 'parts.dart';

/// At which of the company's locations the entered pieces are, and which of them
/// are on their way to another. Nothing is there while there is nothing to say.
class WhereBox extends StatefulWidget {
  const WhereBox(this.desk, this.screen, this.serials, {super.key});

  final Desk desk;

  /// As the server calls the page: sale, draft or convert.
  final String screen;
  final List<String> serials;

  @override
  State<WhereBox> createState() => _WhereBoxState();
}

class _WhereBoxState extends State<WhereBox> {
  static const _few = 6;

  late final _where = Whereabouts(widget.desk.session, widget.screen);

  @override
  void initState() {
    super.initState();
    _where.ask(widget.serials);
  }

  @override
  void didUpdateWidget(WhereBox before) {
    super.didUpdateWidget(before);
    _where.ask(widget.serials);
  }

  @override
  void dispose() {
    _where.dispose();
    super.dispose();
  }

  String _serials(List<String> serials) => [
    serials.take(_few).map(ltr).join(', '),
    if (serials.length > _few) tr('and %(n)s more', {'n': serials.length - _few}),
  ].join(' ');

  @override
  Widget build(BuildContext context) => ListenableBuilder(
    listenable: _where,
    builder: (context, _) {
      final groups = _where.of(widget.serials);
      if (groups.isEmpty) return const SizedBox.shrink();
      return Section(
        title: tr('Where this stock is'),
        icon: Icons.warehouse_outlined,
        about: groups.first.transfer.isEmpty
            ? null
            : tr('A piece in shipping can still be sold. It stays on its transfer until it is received.'),
        children: [
          for (final (:place, :transfer, :serials) in groups)
            transfer.isEmpty
                ? Line(place, icon: Icons.place_outlined, about: _serials(serials), figure: piecesText(serials.length))
                : Line(
                    tr('In shipping to %(location)s on transfer %(transfer)s', {
                      'location': place,
                      'transfer': transfer,
                    }),
                    icon: Icons.local_shipping_outlined,
                    iconTone: Tone.warn,
                    about: _serials(serials),
                    figure: piecesText(serials.length),
                  ),
        ],
      );
    },
  );
}
