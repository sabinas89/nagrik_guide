import contextlib, copy, datetime as dt, http.server, io, json, shutil, tempfile, threading, unittest
from unittest import mock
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
    def test_more_bad_data_is_caught(self):
        s, g = copy.deepcopy(c.load(c.ROOT)); loc = copy.deepcopy(c.load_locations(c.ROOT))
        s[0]["checked_on"] = "2099-01-01"; s[1]["checked_on"] = "last week"
        s[2]["status"] = {"value": "paused"}; s[3]["status"] = {"value": "maybe"}
        s[4]["eligibility"] = {"min_age": 60, "max_age": 18}
        loc["ZZ"] = {"name": {"en": "Z", "mr": "Z", "hi": "Z"}, "langs": ["en"], "cities": {}}
        bad = "\n".join(c.validate(s, g, D, loc))
        for part in ("in the future", "must look like", "needs a tag and a note", "unknown status", "minimum age", "at least one city"):
            self.assertIn(part, bad)
    def test_landline_needs_area_code(self):
        for p in ("2562668", "256-2668", "49150800", "244919"):
            self.assertTrue(c.bare_landline(p), p)
        for p in ("0712-2562668", "022-49150800", "181", "1912", "14555", "155304", "1800-266-9899", "9876543210"):
            self.assertFalse(c.bare_landline(p), p)
        s, g = copy.deepcopy(c.load(c.ROOT))
        s[0]["phone"] = "2562668"; g[0]["phones"] = ["155304", "2560200"]
        bad = [m for m in c.validate(s, g) if "area (STD) code" in m]
        self.assertEqual(len(bad), 2); self.assertIn(s[0]["id"], bad[0]); self.assertIn(g[0]["id"], bad[1])
    def test_first_check_without_the_fact(self):
        self.pages[U] = ("pass", "200", U, "Nothing useful here. " * 30)
        _, r, _ = self.go(); self.assertTrue(any("not found on" in x and "first check" in x for x in r))
    def edit(self, name, change):
        f = self.r / "site/data" / name; d = json.loads(f.read_text("utf-8")); change(d)
        f.write_text(json.dumps(d, ensure_ascii=False), "utf-8")
        self.before = [p.read_bytes() for p in sorted((self.r / "site/data").iterdir())]
    def test_unreadable_page_and_bad_date_in_run(self):
        self.pages[U] = ("pass", "200", U, "short")
        self.edit("schemes.json", lambda d: d["schemes"][0].update(checked_on="soon"))
        u, _, k = self.go()
        self.assertTrue(any("could not be read" in x for x in k)); self.assertTrue(any("must look like" in x for x in u))
    def test_page_text(self):
        t = c.page_text("<html><style>p{}</style><script>x()</script><h1>Title</h1><p>One &amp; two</p><br>Three  four</html>")
        self.assertEqual(t, "Title\nOne & two\nThree four")
    def test_main(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out): self.assertEqual(c.main(["--validate"], self.r), 0)
        self.assertIn("OK: 20 schemes", out.getvalue())
        with contextlib.redirect_stdout(out), mock.patch.object(c.time, "sleep"):   # skip the pause between links
            self.assertEqual(c.main([], self.r, lambda u: ("unknown", "HTTP 403", u, "")), 0)
        self.assertTrue((self.r / "checks/report.md").exists())
        self.edit("grievances.json", lambda d: d["grievances"][0].update(source=""))
        with contextlib.redirect_stdout(out): self.assertEqual(c.main(["--validate"], self.r), 1)


class Page(http.server.BaseHTTPRequestHandler):
    """A tiny local web server, so fetch() is tested without the internet."""
    def do_GET(self):
        code, kind, body, extra = {
            "/ok": (200, "text/html; charset=utf-8", "<p>Benefit ₹6,000</p>", {}),
            "/pdf": (200, "application/pdf", "%PDF", {}),
            "/moved": (302, "text/html", "", {"Location": "/ok"}),
            "/gone": (404, "text/html", "no", {}),
            "/blocked": (403, "text/html", "no", {}),
        }.get(self.path, (500, "text/html", "busy", {}))
        self.send_response(code); self.send_header("Content-Type", kind)
        for k, v in extra.items(): self.send_header(k, v)
        self.end_headers(); self.wfile.write(body.encode())
    def log_message(self, *a): pass


class Fetch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Page)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.srv.server_port}"
        cls.sleep, c.time.sleep = c.time.sleep, lambda s: None
    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close(); c.time.sleep = cls.sleep
    def test_page_opens(self):
        res, detail, final, txt = c.fetch(self.base + "/ok")
        self.assertEqual((res, detail, txt), ("pass", "200", "Benefit ₹6,000"))
    def test_non_html_has_no_text(self):
        self.assertEqual(c.fetch(self.base + "/pdf")[::3], ("pass", ""))
    def test_redirect_reports_final_address(self):
        self.assertEqual(c.fetch(self.base + "/moved")[2], self.base + "/ok")
    def test_gone_is_a_failure(self):
        self.assertEqual(c.fetch(self.base + "/gone")[:2], ("fail", "HTTP 404"))
    def test_blocked_or_busy_is_unknown(self):
        self.assertEqual(c.fetch(self.base + "/blocked")[:2], ("unknown", "HTTP 403"))
        self.assertEqual(c.fetch(self.base + "/busy")[:2], ("unknown", "HTTP 500"))
    def test_unreachable_is_unknown(self):
        s = http.server.HTTPServer(("127.0.0.1", 0), Page); port = s.server_port; s.server_close()
        self.assertEqual(c.fetch(f"http://127.0.0.1:{port}/")[0], "unknown")
        self.assertEqual(c.fetch("not a url")[0], "unknown")
    def test_host(self):
        self.assertEqual(c.host("https://www.Example.gov.in/a"), "example.gov.in")


if __name__ == "__main__": unittest.main()
