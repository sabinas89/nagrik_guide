"""Localisation tests: every piece of text a reader can see exists in English, Marathi and Hindi.

The browser tests (tools/browser_check.py) also check the text the page script draws on screen.
"""
import html, json, re, shutil, tempfile, unittest
from pathlib import Path
import build as b

SITE = b.ROOT / "site"
DEVANAGARI = re.compile("[\u0900-\u097F]")
# Names written the same way in every language
SAME_IN_ALL = {"CPGRAMS", "myScheme", "UIDAI", "English", "मराठी", "हिन्दी", "Nagrik Guide"}
# Rows that are empty on purpose: a fragment that reads wrongly in Marathi and Hindi
EMPTY_ON_PURPOSE = {"for schemes."}


def texts(page):
    """Text between tags, outside scripts and styles."""
    page = re.sub(r"(?is)<(script|style|svg)\b.*?</\1>", " ", page)
    return [html.unescape(t.strip()) for t in re.findall(r">([^<]+)<", page) if t.strip()]


class Rows(unittest.TestCase):
    rows = b.rows(SITE)

    def test_three_languages_in_every_row(self):
        for r in self.rows:
            self.assertEqual(len(r), 3, r)
            if r[0] in EMPTY_ON_PURPOSE: continue
            self.assertTrue(all(x.strip() for x in r), f"missing translation: {r}")
    def test_marathi_and_hindi_are_in_devanagari(self):
        for en, mr, hi in self.rows:
            if en in SAME_IN_ALL | EMPTY_ON_PURPOSE: continue
            self.assertRegex(mr, DEVANAGARI, f"Marathi looks untranslated: {en}")
            self.assertRegex(hi, DEVANAGARI, f"Hindi looks untranslated: {en}")
    def test_each_english_text_once(self):
        seen = {}
        for r in self.rows:
            self.assertNotIn(r[0], seen, f"listed twice: {r[0]}"); seen[r[0]] = r
    def test_every_row_is_used(self):
        used = "".join((SITE / f).read_text("utf-8") for f in ("index.html", "logic.js"))
        used += "".join(p.read_text("utf-8") for p in (SITE / "data").glob("*.json")) + b.HOME_TITLE + b.HOME_DESC
        used += (b.ROOT / "tools/build.py").read_text("utf-8")
        for en, *_ in self.rows:
            self.assertTrue(en in used or any(en.startswith(p) for p in ("The information did not load",)),
                            f"not used anywhere, remove it from lang.js: {en}")


class Page(unittest.TestCase):
    def test_fixed_text_of_the_page_has_translations(self):
        keys = {r[0] for r in b.rows(SITE)}
        for t in texts((SITE / "index.html").read_text("utf-8")):
            self.assertTrue(t in keys or t in SAME_IN_ALL, f"index.html text without a translation in lang.js: {t!r}")
    def test_search_hint_and_home_text_have_translations(self):
        keys = {r[0] for r in b.rows(SITE)}
        hint = re.search(r'placeholder="([^"]*)"', (SITE / "index.html").read_text("utf-8")).group(1)
        for t in (hint, b.HOME_TITLE, b.HOME_DESC, "Toll-free", "(opens in a new tab)", "Last checked:"):
            self.assertIn(t, keys)


class Data(unittest.TestCase):
    def test_marathi_and_hindi_data_is_in_devanagari(self):
        def walk(v, where):
            if isinstance(v, dict):
                if "en" in v and "mr" in v:
                    for lang in ("mr", "hi"):
                        self.assertRegex(v[lang], DEVANAGARI, f"{where}: {lang} looks untranslated: {v[lang]!r}")
                for k, x in v.items(): walk(x, f"{where}.{k}")
            elif isinstance(v, list):
                for i, x in enumerate(v): walk(x, f"{where}[{i}]")
        for f in ("schemes", "grievances", "locations"):
            walk(json.loads((SITE / "data" / f"{f}.json").read_text("utf-8")), f)


class BuiltPages(unittest.TestCase):
    """Marathi and Hindi pages may not show English text that has a translation."""
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp()); b.build(b.ROOT, cls.tmp / "out"); cls.out = cls.tmp / "out"
        rows, (s, g) = b.rows(SITE), b.check.load(b.ROOT)
        D = b.dictionary(rows, [s, g])
        cls.english = {k for k, v in D.items() if k == v.get("en") and v.get("mr") != k} - SAME_IN_ALL - EMPTY_ON_PURPOSE
    @classmethod
    def tearDownClass(cls): shutil.rmtree(cls.tmp)
    def test_no_english_left_on_marathi_and_hindi_pages(self):
        for lang in ("mr", "hi"):
            pages = list((self.out / lang).rglob("index.html"))
            self.assertEqual(len(pages), 31)
            for p in pages:
                left = [t for t in texts(p.read_text("utf-8")) if t in self.english]
                self.assertEqual(left, [], f"{p.relative_to(self.out)} still shows English")
    def test_page_language_matches_its_folder(self):
        for lang in b.LANGS:
            for p in (self.out / lang).rglob("index.html"):
                self.assertIn(f'<html lang="{lang}"', p.read_text("utf-8"), p)


if __name__ == "__main__": unittest.main()
