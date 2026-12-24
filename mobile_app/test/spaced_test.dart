import 'package:financee_go/screens/spaced.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

void main() {
  Future<double> laid(WidgetTester tester, List<double> heights) async {
    await tester.pumpWidget(
      Directionality(
        textDirection: TextDirection.rtl,
        child: SingleChildScrollView(
          child: Spaced(
            children: [for (final (n, height) in heights.indexed) SizedBox(key: ValueKey(n), height: height)],
          ),
        ),
      ),
    );
    return tester.getSize(find.byType(Spaced)).height;
  }

  testWidgets('a part with nothing to show leaves no space', (tester) async {
    expect(await laid(tester, [40, 50]), 40 + 16 + 50);
    expect(await laid(tester, [0, 40, 0, 0, 50, 0]), 40 + 16 + 50);
    expect(tester.getTopLeft(find.byKey(const ValueKey(4))).dy, 56);
    expect(await laid(tester, [0, 0]), 0);
    expect(await laid(tester, []), 0);
  });

  testWidgets('a part that grows brings its space with it, and each is as wide as the page', (tester) async {
    expect(await laid(tester, [40, 4, 50]), 40 + 4 + 4 + 16 + 50);
    expect(
      tester.getSize(find.byKey(const ValueKey(1))).width,
      tester.view.physicalSize.width / tester.view.devicePixelRatio,
    );
  });
}
