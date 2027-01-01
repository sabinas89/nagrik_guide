import contextlib, hashlib, io, json, re, shutil, tempfile, unittest
from pathlib import Path
import build as b

BASE = "https://sabinas89.github.io/nagrik_guide/"


def digest(folder):
    return {p.relative_to(folder): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(folder.rglob("*")) if p.is_file()}


class Built(unittest.TestCase):
    """Builds the real site once into a temporary folder and reads the result."""
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp()); cls.out = cls.tmp / "out"
        cls.before = digest(b.ROOT / "site")
        cls.pages = b.build(b.ROOT, cls.out)
    @classmethod
    def tearDownClass(cls): shutil.rmtree(cls.tmp)
    def read(self, path): return (self.out / path).read_text("utf-8")

    def test_site_folder_is_not_changed(self):
        self.assertEqual(digest(b.ROOT / "site"), self.before)
    def test_every_page_is_made(self):
        self.assertEqual(self.pages, 1 + 3 + 3 * (20 + 10))
        for lang in b.LANGS:
            self.assertTrue((self.out / lang / "index.html").exists())
            self.assertEqual(len(list((self.out / lang / "schemes").iterdir())), 20)
            self.assertEqual(len(list((self.out / lang / "problems").iterdir())), 10)
        for f in ("index.html", "config.js", "logic.js", "page.css", "favicon.svg", "data/schemes.json"):
            self.assertTrue((self.out / f).exists(), f)
    def test_sitemap_and_robots(self):
        sm = self.read("sitemap.xml")
        self.assertEqual(sm.count("<url>"), self.pages)
        self.assertIn(f"<loc>{BASE}mr/schemes/ayushman-vay-vandana-card/</loc><lastmod>2026-12-31</lastmod>", sm)
        self.assertIn(f'hreflang="x-default" href="{BASE}"', sm)
        self.assertEqual(self.read("robots.txt"), f"User-agent: *\nAllow: /\n\nSitemap: {BASE}sitemap.xml\n")
    def test_language_home_pages(self):
        mr = self.read("mr/index.html")
        self.assertIn('<html lang="mr" data-root="../" data-lang="mr">', mr)
        self.assertIn("<title>नागरिक मार्गदर्शक: नागपूरमधील योजना, तक्रारी आणि सार्वजनिक सेवा</title>", mr)
        self.assertIn("<h1>नागरिक मार्गदर्शक</h1>", mr)
        self.assertIn('src="../logic.js"', mr); self.assertIn('href="../favicon.svg"', mr)
        self.assertIn(f'<link rel="canonical" href="{BASE}mr/">', mr)
        self.assertIn('placeholder="उदा. खड्डे, पाणी, पेन्शन"', mr)
        self.assertIn('<a href="../mr/schemes/ayushman-vay-vandana-card/">आयुष्मान वय वंदना कार्ड</a>', mr)
        self.assertEqual(mr.count("<title>"), 1)
        self.assertIn("const run=(S,P,LS)=>{", mr)          # the script is left as it was
    def test_root_page_keeps_choosing_the_language(self):
        root = self.read("index.html")
        self.assertIn('<html lang="en">', root); self.assertNotIn("data-lang=", root.split("<script>")[0])
        self.assertIn(f'<link rel="canonical" href="{BASE}">', root)
        self.assertIn('src="logic.js"', root)
        self.assertIn('<a href="en/problems/potholes-and-roads/">Potholes and roads</a>', root)
    def test_scheme_page(self):
        p = self.read("hi/schemes/majhi-ladki-bahin-yojana/index.html")
        self.assertIn("<title>माझी लाडकी बहिन योजना – नागरिक गाइड</title>", p)
        self.assertIn('<span class="tag">नए आवेदन बंद</span>', p)
        self.assertIn(f'<link rel="alternate" hreflang="x-default" href="{BASE}en/schemes/majhi-ladki-bahin-yojana/">', p)
        self.assertIn('target="_blank" rel="noopener noreferrer"', p)
        self.assertIn("(नए टैब में खुलता है)", p)
        self.assertIn("आख़िरी जाँच: 31-12-2026", p)
        self.assertIn('aria-current="page">हिन्दी</a>', p)
        self.assertRegex(re.search(r'name="description" content="([^"]*)"', p).group(1), "।$")
    def test_problem_page(self):
        p = self.read("en/problems/power-cut-or-electricity-bill/index.html")
        self.assertIn('<a href="tel:18002333435">1800-233-3435<small class="tf">Toll-free</small></a>', p)
        self.assertIn('<a href="tel:1912">1912</a>', p)
        self.assertIn("<h2>Who handles it</h2>", p)
        self.assertIn('<ol class="steps">', p)
        self.assertIn('<a href="../../../en/#problems">Report a problem</a>', p)


class Parts(unittest.TestCase):
    def test_translate_html(self):
        D = b.dictionary([["Age", "वय", "उम्र"], ["Tom & Jerry", "टॉम आणि जेरी", "टॉम और जेरी"]], [])
        page = '<p> Age </p><p>Tom &amp; Jerry</p><p>Other</p><script>var a="<p>Age</p>"</script><input placeholder="Age">'
        self.assertEqual(b.tr_html(page, D, "hi"),
                         '<p> उम्र </p><p>टॉम और जेरी</p><p>Other</p><script>var a="<p>Age</p>"</script><input placeholder="उम्र">')
    def test_translate(self):
        D = b.dictionary([["for schemes.", "", ""]], [{"x": {"en": "Roads", "mr": "रस्ते", "hi": "सड़कें"}}])
        self.assertEqual(b.tr(D, "mr", "for schemes."), "")
        self.assertEqual(b.tr(D, "en", "सड़कें"), "Roads")
        self.assertEqual(b.tr(D, "hi", "Source: NMC"), "स्रोत: NMC")
        self.assertEqual(b.tr(D, "en", "Source: NMC"), "Source: NMC")
    def test_describe(self):
        self.assertEqual(b.describe("en", "One.", "", "Two"), "One. Two.")
        long = b.describe("en", "word " * 60)
        self.assertLessEqual(len(long), 160); self.assertTrue(long.endswith("…"))
    def test_slug_and_duplicates(self):
        self.assertEqual(b.slug("CM Employment (CMEGP)!"), "cm-employment-cmegp")
        same = [{"id": "a", "title": {"en": "Roads"}}, {"id": "b", "title": {"en": "roads!"}}]
        with self.assertRaisesRegex(ValueError, "scheme b"): b.names(same, "scheme")
        with self.assertRaisesRegex(ValueError, "nothing"): b.names([{"id": "c", "title": {"en": "!!"}}], "scheme")
    def test_missing_pieces(self):
        with self.assertRaisesRegex(ValueError, "no <nav"): b.fragment("<p></p>", "<nav")


class Broken(unittest.TestCase):
    """Builds from a copy of the site with something changed."""
    def setUp(self):
        self.root = Path(tempfile.mkdtemp()); shutil.copytree(b.ROOT / "site", self.root / "site")
    def tearDown(self): shutil.rmtree(self.root)
    def edit(self, name, change):
        f = self.root / "site" / name
        if name.endswith(".json"):
            d = json.loads(f.read_text("utf-8")); change(d); f.write_text(json.dumps(d, ensure_ascii=False), "utf-8")
        else:
            f.write_text(change(f.read_text("utf-8")), "utf-8")
    def run_main(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out): code = b.main(list(args), self.root)
        return code, out.getvalue()

    def test_main_builds_and_rebuilds(self):
        self.assertEqual(self.run_main()[0], 0)
        code, text = self.run_main()                     # a second build replaces the first
        self.assertEqual(code, 0); self.assertIn("Built 94 pages", text)
        self.assertTrue((self.root / "_site" / "sitemap.xml").exists())
    def test_text_is_escaped(self):
        self.edit("data/schemes.json", lambda d: d["schemes"][0]["benefit"].update(en='<script>alert("x")</script>'))
        b.build(self.root, self.root / "o")
        page = (self.root / "o/en/schemes/ayushman-vay-vandana-card/index.html").read_text("utf-8")
        self.assertIn("&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;", page); self.assertNotIn('<script>alert', page)
    def test_problem_without_phones(self):
        self.edit("data/grievances.json", lambda d: d["grievances"][0].update(phones=[]))
        b.build(self.root, self.root / "o")
        page = (self.root / "o/en/problems/potholes-and-roads/index.html").read_text("utf-8")
        self.assertNotIn('class="call"', page)
    def test_same_address_twice_fails(self):
        self.edit("data/schemes.json", lambda d: d["schemes"][1]["title"].update(en=d["schemes"][0]["title"]["en"]))
        code, text = self.run_main("--out", str(self.root / "o"))
        self.assertEqual(code, 1); self.assertIn("same page address", text)
    def test_missing_or_bad_site_url(self):
        self.edit("config.js", lambda t: re.sub(r"\n\s*SITE_URL:[^\n]*", "", t).replace("},\n", "}\n", 1))
        self.assertIn("no SITE_URL", self.run_main()[1])
        shutil.copy(b.ROOT / "site/config.js", self.root / "site/config.js")
        self.edit("config.js", lambda t: t.replace("https://sabinas89.github.io/nagrik_guide/", "http://example.in"))
        self.assertIn("must start with https://", self.run_main()[1])


if __name__ == "__main__": unittest.main()
