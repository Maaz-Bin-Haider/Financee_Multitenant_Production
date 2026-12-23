/// Also the colour of a figure: good is a profit, money in and what is owed to
/// us; bad is a loss, money out and what we owe.
enum Tone { bad, warn, good, plain }

/// As the website's scripts word it (static/js/phone_lines.js), and the tone
/// their own pages give a total.
Tone? inkOf(Object? word) => switch (word) {
  'good' || 'ok' => Tone.good,
  'bad' => Tone.bad,
  'warn' => Tone.warn,
  _ => null,
};

/// Of an amount that is good above nought and bad below it.
Tone? toneOf(num amount) => amount > 0
    ? Tone.good
    : amount < 0
    ? Tone.bad
    : null;

/// A sentence for the user, and what kind of news it is.
typedef Said = ({String text, Tone tone});
