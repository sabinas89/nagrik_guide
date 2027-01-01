import copy, datetime as dt, json, shutil, tempfile, unittest
from pathlib import Path
import check as c

D = dt.date(2027, 1, 3)
U = "https://www.myscheme.gov.in/schemes/pmmvy"
BODY = "Benefit is ₹ 6,000 and income below 8 Lakh. " * 12

class T(unittest.TestCase):
    def setUp(self):
        self.r = Path(tempfile.mkdtemp()); shutil.copytree(c.ROOT / "site" / "data", self.r / "site" / "data")
        self.before = [p.read_bytes() for p in sorted((self.r / "site/data").iterdir())]
        self.pages = {}
    def tearDown(self):
        self.assertEqual(self.before, [p.read_bytes() for p in sorted((self.r / "site/data").iterdir())], "data was edited")
        shutil.rmtree(self.r)
    def go(self, day=D):
        return c.run(self.r, lambda u: self.pages.get(u, ("pass", "200", u, BODY if u == U else "")), day, 0)
    def test_data_is_valid(self): self.assertEqual(c.validate(*c.load(c.ROOT)), [])
    def test_bad_data_is_caught(self):
        s, g = copy.deepcopy(c.load(c.ROOT))
        s[0]["title"]["mr"] = ""; s[1]["source"] = ""; s[2]["phone"] = "call me"; s[3]["id"] = s[4]["id"]; s[5]["apply"][0] = {"url": "http://x.in", "label": {}}
        self.assertGreaterEqual(len(c.validate(s, g)), 5)
    def test_locations(self):
        s, g = copy.deepcopy(c.load(c.ROOT)); loc = c.load_locations(c.ROOT)
        s[0]["state"] = "XX"; s[1]["state"] = "ALL"; s[1]["city"] = "nagpur"
        g[0].pop("city"); g[1]["city"] = "pune"; g[2]["state"] = "ALL"
        bad = c.validate(s, g, locations=loc)
        for who in (s[0]["id"], s[1]["id"], g[0]["id"], g[1]["id"], g[2]["id"]):
            self.assertTrue(any(who in m for m in bad), who)
    def test_second_city_is_accepted(self):
        s, g = copy.deepcopy(c.load(c.ROOT)); loc = copy.deepcopy(c.load_locations(c.ROOT))
        loc["MH"]["cities"]["pune"] = {"name": {"en": "Pune", "mr": "पुणे", "hi": "पुणे"}}
        g[0]["city"] = "pune"
        self.assertEqual(c.validate(s, g, locations=loc), [])
    def test_bad_locations_file_is_caught(self):
        loc = copy.deepcopy(c.load_locations(c.ROOT))
        loc["MH"]["name"]["hi"] = ""; loc["MH"]["langs"] = ["fr"]
        self.assertGreaterEqual(len(c.validate(*c.load(c.ROOT), locations=loc)), 2)
    def test_numbers(self):
        n = c.numbers("₹2.5 lakh, 2,50,000, १५०० and 8 Lakh")
        self.assertTrue({250000.0, 1500.0, 800000.0} <= n)
    def test_blocked_is_not_broken(self):
        self.pages[U] = ("unknown", "HTTP 403", U, "")
        for i in range(5): u, r, k = self.go(D + dt.timedelta(days=i))
        self.assertFalse(any(U in x for x in u)); self.assertTrue(any(U in x for x in k))
    def test_broken_needs_three_fails_over_two_days(self):
        self.pages[U] = ("fail", "HTTP 404", U, "")
        for _ in range(3): u, *_ = self.go()
        self.assertFalse(any(U in x for x in u))
        u, *_ = self.go(D + dt.timedelta(days=2)); self.assertTrue(any(U in x for x in u))
    def test_moved_to_other_site_is_urgent(self):
        self.pages[U] = ("pass", "200", "https://evil.example/x", BODY)
        self.assertTrue(any("evil.example" in x for x in self.go()[0]))
    def test_missing_amount_and_changed_page(self):
        _, r, _ = self.go(); self.assertFalse(any("Page text changed" in x or "no longer" in x for x in r))
        self.pages[U] = ("pass", "200", U, BODY.replace("6,000", "7,000"))
        _, r, _ = self.go(); self.assertTrue(any("6,000** no longer" in x for x in r)); self.assertTrue(any("Page text changed" in x for x in r))
    def test_old_entries_are_listed(self):
        self.assertTrue(any("days ago" in x for x in self.go(dt.date(2027, 6, 1))[1]))

if __name__ == "__main__": unittest.main()
