"""Catalogue completeness and interpolation contracts; no network or database."""
import ast
from collections import Counter
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
PLACEHOLDER = re.compile(r"%\([^)]+\)[a-zA-Z]")
# A button's sign says which of two buttons it is: "＋ Serial" adds one, "− Serial" takes one away.
SIGN = re.compile(r"[＋−✕](?= )")


def entries(path):
    for block in path.read_text(encoding="utf-8").split("\n\n"):
        if not block.strip() or block.lstrip().startswith("#~"):
            continue
        record, current = {}, None
        for line in block.splitlines():
            if line.startswith(("msgid ", "msgstr ")):
                current, text = line.split(" ", 1)
                record[current] = ast.literal_eval(text)
            elif line.startswith('"') and current:
                record[current] += ast.literal_eval(line)
        if record.get("msgid"):
            yield record["msgid"], record.get("msgstr", ""), block


class CatalogueTests(unittest.TestCase):
    def test_all_languages_have_the_same_complete_catalogue(self):
        for domain in ("django", "djangojs"):
            reference = None
            for language in ("ur", "ar", "hi", "fa"):
                path = ROOT / "locale" / language / "LC_MESSAGES" / (domain + ".po")
                rows = list(entries(path))
                self.assertGreater(len(rows), 900, path)
                keys = {key for key, _, _ in rows}
                self.assertEqual(len(keys), len(rows), f"duplicate messages in {path}")
                if reference is None:
                    reference = keys
                self.assertEqual(keys, reference, path)
                for key, value, block in rows:
                    with self.subTest(language=language, domain=domain, key=key):
                        self.assertTrue(value.strip(), "untranslated entry")
                        self.assertNotRegex(block, r"(?m)^#,.*\bfuzzy\b")
                        self.assertEqual(Counter(PLACEHOLDER.findall(key)), Counter(PLACEHOLDER.findall(value)))
                        self.assertEqual(SIGN.findall(key), SIGN.findall(value), "the sign of the button")

    def test_internal_element_ids_are_not_catalogue_messages(self):
        forbidden = {"taActions", "taActiveDays", "taLastSignIn", "taLastWork", "taLongest",
                     "taPerDay", "taPeriod", "taStreak", "taTeam", "taWatch",
                     "smart-description-modal-title", ' class="draft-aged-cell"'}
        keys = {key for key, _, _ in entries(ROOT / "locale/ur/LC_MESSAGES/djangojs.po")}
        self.assertFalse(keys & forbidden)


if __name__ == "__main__":
    unittest.main()
