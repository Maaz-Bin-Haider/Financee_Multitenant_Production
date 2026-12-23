#!/usr/bin/env python3
"""The words of the phone app in Urdu, Arabic, Hindi and Persian.

    python3 -I mobile_app/tool/words.py            write assets/words/*.json
    python3 -I mobile_app/tool/words.py --check    fail when one is missing or old
    python3 -I mobile_app/tool/words.py --missing  list what has no translation yet

Every sentence of the app stands in its Dart code as tr('...') or Phrase('...').
Its translation is the website's own (locale/*/LC_MESSAGES/*.po) wherever the
website says the same in English, so both speak alike. What only the app says is
in mobile_app/words/own.json, translated by hand. No text is sent anywhere.
"""
import json
from pathlib import Path
import re
import sys

APP = Path(__file__).resolve().parents[1]
SITE = APP.parent
LANGUAGES = ("ur", "ar", "hi", "fa")
PLACE = re.compile(r"%\((\w+)\)s")
STRING = r"""(?:'(?:[^'\\\n]|\\.)*'|"(?:[^"\\\n]|\\.)*")"""
SAID = re.compile(r"\b(?:tr|Phrase)\(\s*((?:" + STRING + r"\s*)+)")
ESCAPES = {"n": "\n", "t": "\t"}


def unquoted(text):
    """A string of the code or of a catalogue, or several side by side, as the text it stands for."""
    return "".join(re.sub(r"\\(.)", lambda m: ESCAPES.get(m[1], m[1]), one[1:-1], flags=re.S)
                   for one in re.findall(STRING, text))


def said():
    """{sentence: the file that says it}, from the app's code."""
    found = {}
    for path in sorted((APP / "lib").rglob("*.dart")):
        code = path.read_text(encoding="utf-8")
        code = re.sub(r"^\s*//.*$", "", code, flags=re.M)
        for match in SAID.finditer(code):
            text = unquoted(match[1])
            if "$" in text:
                raise SystemExit(f"{path.name}: use %(name)s, not $, in {text!r}")
            found.setdefault(text, path.name)
    return found


def catalogue(language):
    """{English: translation} of the website, without the uncertain and the plural ones."""
    words = {}
    for name in ("django.po", "djangojs.po"):
        text = (SITE / "locale" / language / "LC_MESSAGES" / name).read_text(encoding="utf-8")
        for entry in re.split(r"\n\s*\n", text):
            if re.search(r"^#,.*\bfuzzy\b", entry, re.M) or "msgid_plural" in entry or "msgctxt" in entry:
                continue
            lines = "\n".join(line for line in entry.splitlines() if not line.startswith("#"))
            match = re.search(r'msgid\s+((?:"(?:[^"\\]|\\.)*"\s*)+)msgstr\s+((?:"(?:[^"\\]|\\.)*"\s*)+)', lines)
            if match and unquoted(match[1]) and unquoted(match[2]):
                words.setdefault(unquoted(match[1]), unquoted(match[2]))
    return words


def build():
    """The four files as they should be, and what is wrong with the words."""
    sentences, own = said(), json.loads((APP / "words" / "own.json").read_text(encoding="utf-8"))
    files, wrong = {}, []
    for text in sorted(set(own) - set(sentences)):
        wrong.append(f"own.json has a sentence the app no longer says: {text!r}")
    for language in LANGUAGES:
        site, words = catalogue(language), {}
        for text, where in sorted(sentences.items()):
            word = own.get(text, {}).get(language) or site.get(text)
            if not word:
                wrong.append(f"{language}: no translation of {text!r} ({where})")
            elif sorted(PLACE.findall(word)) != sorted(PLACE.findall(text)):
                wrong.append(f"{language}: other values in {word!r} than in {text!r}")
            else:
                words[text] = word
        files[language] = json.dumps(words, ensure_ascii=False, indent=0, sort_keys=True) + "\n"
    return files, wrong


def main():
    files, wrong = build()
    folder = APP / "assets" / "words"
    if "--missing" in sys.argv:
        sentences = said()
        site = {language: catalogue(language) for language in LANGUAGES}
        own = json.loads((APP / "words" / "own.json").read_text(encoding="utf-8"))
        for text, where in sorted(sentences.items(), key=lambda one: (one[1], one[0])):
            if any(not (own.get(text, {}).get(one) or site[one].get(text)) for one in LANGUAGES):
                print(f"{where}\t{text!r}")
        return 0
    if "--check" in sys.argv:
        wrong += [f"assets/words/{language}.json is old: run mobile_app/tool/words.py"
                  for language, text in files.items()
                  if not (folder / f"{language}.json").is_file()
                  or (folder / f"{language}.json").read_text(encoding="utf-8") != text]
    elif not wrong:
        folder.mkdir(parents=True, exist_ok=True)
        for language, text in files.items():
            (folder / f"{language}.json").write_text(text, encoding="utf-8")
    for line in wrong:
        print(line, file=sys.stderr)
    if not wrong:
        print(f"{len(said())} sentences of the app in {len(LANGUAGES)} languages.")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
