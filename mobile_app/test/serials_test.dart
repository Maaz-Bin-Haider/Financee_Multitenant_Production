import 'package:financee_go/serials.dart';
import 'package:flutter_test/flutter_test.dart';

const shop = Code('6291041500213', product: true);

/// Looks at the same codes until one is taken, or gives up.
String? stare(ScanPicker picker, List<String> codes, {List<Code> beside = const [], int looks = 12}) {
  for (var i = 0; i < looks; i++) {
    if (picker.look([...codes.map(Code.new), ...beside]) case final taken?) return taken;
  }
  return null;
}

void main() {
  test('scanned, typed and pasted serials give the same list', () {
    final list = SerialList();
    expect(list.add('SN1001\r\nSN1002\tSN1003, SN1004;SN1005\n\n'), (added: 5, twice: 0));
    expect(list.add(' sn1002 '), (added: 0, twice: 1));
    expect(list.add('SN 1006\nSN1001\nSN 1006'), (added: 1, twice: 2));
    expect(list.items, ['SN1001', 'SN1002', 'SN1003', 'SN1004', 'SN1005', 'SN 1006']);
    expect(list.add(' \n , '), (added: 0, twice: 0));
  });

  test('one barcode is taken once, after it was read alike several times', () {
    final picker = ScanPicker();
    expect(picker.look([const Code('SN1001')]), null);
    expect(stare(picker, ['SN1001']), 'SN1001');
    expect(stare(picker, ['SN1001'], looks: 50), null);
  });

  test('a single wrong read is never taken', () {
    final picker = ScanPicker();
    picker.look([const Code('5N1OO1')]);
    expect(stare(picker, ['SN1001']), 'SN1001');
    expect(picker.choices, isEmpty);
  });

  test('the next box needs no button', () {
    final picker = ScanPicker();
    expect(stare(picker, ['SN1001']), 'SN1001');
    expect(stare(picker, ['SN1002'], looks: 6), 'SN1002', reason: 'at once, with nothing to choose');
    expect(picker.choices, isEmpty);
    stare(picker, [], looks: ScanPicker.gone);
    expect(stare(picker, ['SN1001']), 'SN1001', reason: 'the list says it is there already');
  });

  test('the shop code beside a serial does not count, even when it is read first', () {
    final picker = ScanPicker();
    expect(stare(picker, [], beside: [shop]), null);
    expect(picker.choices.single.product, true, reason: 'alone it can be chosen, but is not taken');
    expect(stare(picker, ['SN1001'], beside: [shop]), 'SN1001');
    expect(picker.choices, isEmpty);
  });

  test('of several the user chooses, and moving away takes none', () {
    final picker = ScanPicker();
    expect(stare(picker, ['356789012345678', '356789012345686', 'SN1001'], beside: [shop]), null);
    expect(picker.choices.length, 4);
    expect(stare(picker, ['SN1001'], looks: 50), null, reason: 'the last one in sight');
    stare(picker, [], looks: ScanPicker.gone);
    expect(picker.choices, isEmpty);
    expect(stare(picker, ['SN2001']), 'SN2001');
  });

  test('two barcodes read in turn are still two side by side', () {
    final picker = ScanPicker();
    for (var i = 0; i < 6; i++) {
      expect(picker.look([Code(i.isEven ? '356789012345678' : 'SN1001')]), null);
    }
    expect(picker.choices.length, 2);
  });

  test('a neighbour that needs one look more is waited for', () {
    final picker = ScanPicker();
    expect(stare(picker, ['356789012345678'], looks: 2), null);
    expect(stare(picker, ['356789012345678', 'SN1001']), null);
    expect(picker.choices.length, 2);
  });
}
