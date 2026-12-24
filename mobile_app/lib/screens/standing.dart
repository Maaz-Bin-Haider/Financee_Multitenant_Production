import 'package:material_ui/material_ui.dart';

import '../amounts.dart' show units;
import '../api.dart';
import '../desk.dart';
import '../language.dart';
import '../unsaved.dart';
import 'allocation.dart';
import 'document.dart' show PageButton;
import 'linked.dart';
import 'parts.dart';
import 'places.dart' show openPage;

/// What a document stands on, or what stands on it: a button to its
/// allocations, and of an expense one to the stock it was spent on. Each says
/// how far it has come, and is there only where the website has it.
class Standing extends StatefulWidget {
  const Standing({super.key, required this.desk, required this.doc, required this.number, this.offer = false});

  final Desk desk;
  final Doc doc;
  final int number;

  /// Whether to ask, of a new expense, which stock it was spent on.
  final bool offer;

  @override
  State<Standing> createState() => _StandingState();
}

class _StandingState extends State<Standing> {
  Json? _allocated;
  Json? _attached;
  bool _notNow = false;

  @override
  void initState() {
    super.initState();
    _ask();
  }

  Future<void> _ask() async {
    final lists = widget.desk.carried(widget.doc.key);
    if (!lists.known) await lists.ask();
    Future<Json?> of(String page) async {
      try {
        final answer = await widget.desk.session.ask(
          '/$page/${widget.doc.key}/${widget.number}/',
          query: {'availability': '1'},
        );
        return answer.flag('available') ? answer.body : null;
      } on NoAnswer {
        return null; // the document itself is there
      }
    }

    final [allocated, attached] = await Future.wait([
      lists.allocates ? of('invoice-allocations') : Future.value(null),
      lists.attaches ? of('landed-cost') : Future.value(null),
    ]);
    if (mounted) {
      setState(() {
        _allocated = allocated;
        _attached = attached;
      });
    }
  }

  void _allocate() => openPage(context, AllocationPage(desk: widget.desk, doc: widget.doc, number: widget.number));
  void _attach() => openPage(context, LinkedPage(desk: widget.desk, doc: widget.doc, number: widget.number));

  @override
  Widget build(BuildContext context) {
    final attached = _attached, open = attached != null && attached['status'] == 'unattached';
    final offered = widget.offer && !_notNow && open && attached['editable'] == true;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      spacing: 16,
      children: [
        if (offered)
          _Offered(yes: _attach, no: () => setState(() => _notNow = true))
        else if (attached != null)
          PageButton(
            switch (attached['status']) {
              'attached' => Icons.check,
              'partial' => Icons.timelapse,
              'bill' => Icons.local_shipping_outlined,
              _ => Icons.link,
            },
            switch (attached['status']) {
              'attached' => tr('Attached to stock'),
              'partial' => tr('Part. attached'),
              'bill' => [
                tr('Bill shipping'),
                if (attached['bill_id'] != null) ltr('#${units(attached['bill_id'])}'),
              ].join(' '),
              'unattached' when attached['editable'] == true => tr('Attach to stock'),
              _ => tr('Linked stock'),
            },
            _attach,
          ),
        if (_allocated case final allocated?)
          PageButton(
            switch (allocated['status']) {
              'allocated' => Icons.check,
              'partial' => Icons.timelapse,
              _ => Icons.rule,
            },
            switch (allocated['status']) {
              'allocated' => tr('Allocated'),
              'partial' => tr('Part. Allocated'),
              _ => allocated['editable'] == true ? tr('Allocate') : tr('Allocations'),
            },
            _allocate,
          ),
      ],
    );
  }
}

/// The website's question after a new expense.
class _Offered extends StatelessWidget {
  const _Offered({required this.yes, required this.no});

  final VoidCallback yes;
  final VoidCallback no;

  @override
  Widget build(BuildContext context) => Card(
    child: Padding(
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        spacing: 12,
        children: [
          Text(tr('Attach this expense to stock?'), style: Theme.of(context).textTheme.titleMedium),
          Text(
            tr(
              'Was it spent on a purchase bill or on particular serials? Attaching posts nothing; it lets reports show the final cost of each piece.',
            ),
          ),
          Answers(
            yes: FilledButton.icon(onPressed: yes, icon: const Icon(Icons.link), label: Text(tr('Attach to stock'))),
            no: OutlinedButton(onPressed: no, child: Text(tr('Not now'))),
          ),
        ],
      ),
    ),
  );
}
