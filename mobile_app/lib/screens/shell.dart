import 'package:material_ui/material_ui.dart';

import '../api.dart';
import '../desk.dart';
import '../figures.dart';
import '../finder.dart';
import '../language.dart';
import '../serials.dart';
import '../session.dart';
import 'all.dart';
import 'home.dart';
import 'menu.dart';
import 'places.dart';
import 'search.dart';
import 'tiles.dart';

enum _Tab {
  home(Phrase('Home'), Icons.home_outlined, Icons.home),
  search(Phrase('Search'), Icons.search, Icons.search),
  add(Phrase('New'), Icons.add_circle_outline, Icons.add_circle),
  reports(Phrase('Reports'), Icons.bar_chart_outlined, Icons.bar_chart),
  all(Phrase('All'), Icons.menu, Icons.menu);

  const _Tab(this.label, this.icon, this.chosen);

  final Phrase label;
  final IconData icon;
  final IconData chosen;
}

/// The app once signed in: its four pages, and the bar at the bottom.
class Shell extends StatefulWidget {
  const Shell({super.key, required this.desk, required this.serials});

  final Desk desk;
  final SerialList serials;

  @override
  State<Shell> createState() => _ShellState();
}

class _ShellState extends State<Shell> {
  late final _figures = Figures(widget.desk.session, widget.desk.stage);
  late final _board = Board(widget.desk, _figures);
  late final _finder = Finder(widget.desk.session, widget.desk.stage);
  final _searchBox = FocusNode();
  _Tab _tab = _Tab.home;

  @override
  void initState() {
    super.initState();
    widget.desk.session.addListener(_asked);
    widget.desk.addListener(_posted);
  }

  /// Something was saved or deleted: the figures are no longer true, and a
  /// name may be new.
  void _posted() {
    _finder.stale();
    _figures.load(widget.desk.stage);
  }

  /// The server said again who is signed in and what they may see: the app
  /// came back, or its user asked for new figures.
  void _asked() {
    if (widget.desk.session.stage case final SignedIn stage when stage.scope == _figures.stage.scope) {
      _figures.load(stage);
      _finder.updated(stage);
      if (!_tabs(stage).contains(_tab)) _tab = _Tab.home;
    }
  }

  @override
  void dispose() {
    widget.desk.session.removeListener(_asked);
    widget.desk.removeListener(_posted);
    _board.dispose();
    _figures.dispose();
    _finder.dispose();
    _searchBox.dispose();
    super.dispose();
  }

  static List<_Tab> _tabs(SignedIn stage) => [
    for (final tab in _Tab.values)
      if (switch (tab) {
        _Tab.add => Making.of(stage).isNotEmpty,
        _Tab.reports => placesOf(stage, reports: true).isNotEmpty,
        _ => true,
      })
        tab,
  ];

  Future<void> _refresh() async {
    final answered = await widget.desk.session.refresh(quietly: true);
    if (answered) await _figures.settled;
    if (!answered && mounted) {
      ScaffoldMessenger.of(context)
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(content: Text(NoAnswer.message)));
    }
  }

  void _choose(_Tab tab) {
    if (tab == _Tab.add) {
      showNew(context, widget.desk);
      return;
    }
    setState(() => _tab = tab);
    if (tab == _Tab.search) {
      _finder.prepare();
      // After this frame: until then the box is not on the page.
      WidgetsBinding.instance.addPostFrameCallback((_) => _searchBox.requestFocus());
    } else {
      _searchBox.unfocus();
    }
  }

  @override
  Widget build(BuildContext context) {
    final tabs = _tabs(widget.desk.stage);
    return PopScope(
      // The phone's own Back leads home before it leaves the app.
      canPop: _tab == _Tab.home,
      onPopInvokedWithResult: (left, _) {
        if (!left) _choose(_Tab.home);
      },
      child: Scaffold(
        body: IndexedStack(
          index: _tab.index,
          children: [
            HomePage(board: _board, refresh: _refresh),
            SearchPage(desk: widget.desk, finder: _finder, box: _searchBox),
            const SizedBox(), // "New" opens over the page
            ReportsPage(desk: widget.desk),
            AllPage(desk: widget.desk, serials: widget.serials),
          ],
        ),
        bottomNavigationBar: NavigationBar(
          selectedIndex: tabs.indexOf(_tab),
          onDestinationSelected: (n) => _choose(tabs[n]),
          destinations: [
            for (final tab in tabs)
              NavigationDestination(icon: Icon(tab.icon), selectedIcon: Icon(tab.chosen), label: tab.label.now),
          ],
        ),
      ),
    );
  }
}
