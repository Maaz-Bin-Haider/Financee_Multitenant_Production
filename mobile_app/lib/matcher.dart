/// Which names a few typed letters mean, and in what order; from the phone app
/// of the single-company system.
library;

const _mostWords = 8;
final _spaces = RegExp(r'\s+');
final _wordCharacter = RegExp(r'[\p{L}\p{N}]', unicode: true);

/// Small letters, as many of them as before, so that a place found in the
/// folded text is the same place in the name. "İ" alone has a longer small
/// form, and stays as it is.
String fold(String text) => text.split('İ').map((part) => part.toLowerCase()).join('İ');

String tidy(String text) => text.replaceAll(_spaces, ' ').trim();

/// The words of a query, each once. Every one must appear.
List<String> wordsOf(String query) => {
  for (final word in tidy(fold(query)).split(' '))
    if (word.isNotEmpty) word,
}.take(_mostWords).toList();

/// One record that can be found, folded once for the whole list.
class Entry<T> {
  Entry(this.record, this.name, {List<String> also = const [], List<String> exact = const []})
    : _folded = fold(name),
      _also = [
        for (final text in also)
          if (text.isNotEmpty) fold(text),
      ],
      _exact = [
        for (final text in exact)
          if (text.isNotEmpty) tidy(fold(text)),
      ];

  final T record;
  final String name;
  final String _folded;
  late final String _whole = tidy(_folded);

  /// Other text a word may be found in, ranked after the name.
  final List<String> _also;

  /// What names the record outright when typed whole.
  final List<String> _exact;

  bool _startsWord(String word) {
    for (var at = _folded.indexOf(word); at >= 0; at = _folded.indexOf(word, at + 1)) {
      if (at == 0 || !_wordCharacter.hasMatch(_folded[at - 1])) return true;
    }
    return false;
  }

  /// 1 the name itself, 2 its beginning, 3 the beginnings of its words,
  /// 4 anywhere in it, 5 in the other text; 0 is no match.
  int _rank(List<String> words, String query) {
    if (_exact.contains(query)) return 1;
    var inName = true;
    for (final word in words) {
      if (_folded.contains(word)) continue;
      if (!_also.any((text) => text.contains(word))) return 0;
      inName = false;
    }
    if (!inName) return 5;
    if (_whole == query) return 1;
    if (_whole.startsWith(query)) return 2;
    return words.every(_startsWord) ? 3 : 4;
  }
}

/// Every entry [query] finds, the best first.
List<Entry<T>> find<T>(List<Entry<T>> entries, String query) {
  final words = wordsOf(query), whole = tidy(fold(query));
  if (words.isEmpty) return const [];
  final found = [
    for (final (order, entry) in entries.indexed)
      if (entry._rank(words, whole) case final rank when rank > 0) (rank: rank, order: order, entry: entry),
  ];
  found.sort((a, b) {
    if (a.rank != b.rank) return a.rank - b.rank;
    final name = a.entry._whole.compareTo(b.entry._whole);
    return name != 0 ? name : a.order - b.order;
  });
  return [for (final one in found) one.entry];
}

/// [text] in pieces, those the words were found in marked.
List<({String text, bool mark})> pieces(String text, List<String> words) {
  final folded = fold(text);
  final marked = List.filled(text.length, false);
  for (final word in words.where((word) => word.isNotEmpty)) {
    for (var at = folded.indexOf(word); at >= 0; at = folded.indexOf(word, at + 1)) {
      marked.fillRange(at, at + word.length, true);
    }
  }
  final out = <({String text, bool mark})>[];
  for (var from = 0, to = 1; to <= text.length; to++) {
    if (to < text.length && marked[to] == marked[from]) continue;
    out.add((text: text.substring(from, to), mark: marked[from]));
    from = to;
  }
  return out;
}
