#!/usr/bin/env python3
"""Checks the site's data. It only reports: it never edits the site's data.

  python tools/check.py --validate   check the JSON files (no internet needed)
  python tools/check.py              also test links and compare official pages

Run the full check from a computer in India, as some government sites may refuse
visitors from abroad. Results go to checks/report.md. Needs Python 3.9+, no packages.
"""
import argparse, datetime as dt, difflib, hashlib, html, json, re, ssl, sys, time
import urllib.error, urllib.request
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
LANGS = ("en", "mr", "hi")
STATUS = {"open", "closed_to_new", "paused", "unclear", "ended"}
GONE = {404, 410}          # the site answered: this page does not exist
FAILS_NEEDED = 3           # failed checks before a link is called broken
FAIL_DAYS = 2              # ...spread over at least this many days
STALE_DAYS = 90


def load(root):
    d = root / "site" / "data"
    read = lambda n, k: json.loads((d / n).read_text("utf-8"))[k]
    return read("schemes.json", "schemes"), read("grievances.json", "grievances")


def load_locations(root):
    return json.loads((root / "site" / "data" / "locations.json").read_text("utf-8"))["states"]


def validate(schemes, grievances, today=None, locations=None):
    today, bad = today or dt.date.today(), []
    states = load_locations(ROOT) if locations is None else locations
    def text(where, v):
        if not isinstance(v, dict) or any(not str(v.get(l) or "").strip() for l in LANGS):
            bad.append(f"{where}: needs text in English, Marathi and Hindi")
    for code, st in states.items():
        text(f"location {code} name", st.get("name"))
        if not st.get("langs") or any(l not in LANGS for l in st["langs"]):
            bad.append(f"location {code}: langs must list some of {', '.join(LANGS)}")
        if not st.get("cities"):
            bad.append(f"location {code}: needs at least one city")
        for c, city in (st.get("cities") or {}).items():
            text(f"location {code}/{c} name", city.get("name"))
    def place(w, x, national):
        s, c = x.get("state"), x.get("city")
        if s == "ALL" and national:
            if c: bad.append(f"{w}: a scheme for all states cannot name a city")
        elif s not in states:
            bad.append(f"{w}: state must be {'ALL or ' if national else ''}one of {', '.join(states)} ({s})")
        elif c is not None and c not in states[s].get("cities", {}):
            bad.append(f"{w}: unknown city {c} in {s}")
        if not national and not c:
            bad.append(f"{w}: city is missing")
    for kind, items in (("scheme", schemes), ("grievance", grievances)):
        seen = set()
        for x in items:
            w = f"{kind} {x.get('id', '?')}"
            if not x.get("id") or x["id"] in seen:
                bad.append(f"{w}: id is missing or used twice")
            seen.add(x.get("id"))
            place(w, x, kind == "scheme")
            if not x.get("source"):
                bad.append(f"{w}: source is missing")
            try:
                if dt.date.fromisoformat(x.get("checked_on", "")) > today + dt.timedelta(days=1):
                    bad.append(f"{w}: checked_on is in the future")
            except ValueError:
                bad.append(f"{w}: checked_on must look like 2026-12-31")
            for u in urls(x):
                if not u.startswith("https://"):
                    bad.append(f"{w}: link must start with https:// ({u})")
            phones = x.get("phones") or ([x["phone"]] if x.get("phone") else [])
            for p in phones:
                if not re.fullmatch(r"\d[\d-]{2,14}", p):
                    bad.append(f"{w}: phone number looks wrong ({p})")
                elif bare_landline(p):
                    bad.append(f"{w}: landline needs its area (STD) code, such as 0712- for Nagpur ({p})")
            text(w + " title", x.get("title"))
            if kind == "grievance":
                text(w + " authority", x.get("authority"))
                for t in x.get("tips", []): text(w + " tip", t)
                continue
            for f in ("group", "benefit", "who"): text(f"{w} {f}", x.get(f))
            for t in x.get("documents", []): text(w + " document", t)
            s, e = x.get("status", {}), x.get("eligibility", {})
            if s.get("value") not in STATUS: bad.append(f"{w}: unknown status")
            if s.get("value") != "open" and not (s.get("note") and s.get("tag")):
                bad.append(f"{w}: a status other than open needs a tag and a note")
            for f in ("tag", "note"):
                if s.get(f): text(f"{w} status {f}", s[f])
            if e.get("min_age") and e.get("max_age") and e["min_age"] > e["max_age"]:
                bad.append(f"{w}: minimum age is above maximum age")
    return bad


def bare_landline(p):
    """True for a local landline without its area code, such as 2562668.
    Short helplines (181, 155304), toll-free numbers (1800-...), mobiles (10 digits)
    and numbers that start with an area code (0712-...) are fine."""
    digits = p.replace("-", "")
    return 6 <= len(digits) <= 8 and digits[0] not in "01"


def urls(x):
    parts = x.get("apply") or x.get("online") or []
    return [p["url"] for p in parts if p.get("url")] + list(x.get("watch", []))


UNITS = {"lakh": 10**5, "lac": 10**5, "लाख": 10**5, "crore": 10**7, "कोटी": 10**7, "करोड़": 10**7}
def numbers(text):
    """Every number on a page, with 2.5 lakh and 2,50,000 both read as 250000."""
    found = set()
    for n, unit in re.findall(r"(\d[\d,]*(?:\.\d+)?)\s*(lakh|lac|crore|लाख|कोटी|करोड़)?", text, re.I):
        v = float(n.replace(",", ""))
        found.add(v)
        if unit: found.add(round(v * UNITS[unit.lower()], 2))
    return found


def page_text(raw):
    raw = re.sub(r"(?is)<(script|style|noscript|svg)\b.*?</\1>", " ", raw)
    raw = re.sub(r"(?i)<(br|/p|/li|/div|/tr|/h\d)[^>]*>", "\n", raw)
    lines = (re.sub(r"\s+", " ", l).strip() for l in html.unescape(re.sub(r"<[^>]+>", " ", raw)).splitlines())
    return "\n".join(l for l in lines if l)


def fetch(url, tries=2):
    """Returns (result, detail, final_url, text). result is pass, fail or unknown."""
    detail = ""
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; nagrik-guide-link-check)"})
            with urllib.request.urlopen(req, timeout=25) as r:
                body, kind = r.read(3_000_000), r.headers.get_content_type()
                txt = page_text(body.decode(r.headers.get_content_charset() or "utf-8", "replace")) if "html" in kind else ""
                return "pass", str(r.status), r.url, txt
        except urllib.error.HTTPError as e:
            if e.code in GONE: return "fail", f"HTTP {e.code}", url, ""
            detail = f"HTTP {e.code}"          # 403, 429, 500: refused or busy, not proof it is gone
        except (urllib.error.URLError, OSError, ssl.SSLError, ValueError) as e:
            detail = str(getattr(e, "reason", e))[:90]
        if i + 1 < tries: time.sleep(3)
    return "unknown", detail, url, ""


def host(u): return (urlsplit(u).hostname or "").removeprefix("www.")


def run(root, fetcher=fetch, today=None, pause=1.0):
    today = today or dt.date.today()
    schemes, grievances = load(root)
    out = root / "checks"; snaps = out / "pages"; snaps.mkdir(parents=True, exist_ok=True)
    sf = out / "state.json"
    state = json.loads(sf.read_text("utf-8")) if sf.exists() else {}
    urgent, review, unknown, ok = [], [], [], 0
    items = [("s-" + x["id"], x) for x in schemes] + [("p-" + x["id"], x) for x in grievances]
    for m in validate(schemes, grievances, today, load_locations(root)): urgent.append("Data: " + m)
    used = {}
    for key, x in items:
        for u in urls(x): used.setdefault(u, []).append(key)
    pages = {}
    for u, keys in used.items():
        res, detail, final, txt = fetcher(u); pages[u] = (res, txt)
        st, who = state.setdefault(u, {}), ", ".join(keys)
        if res == "pass":
            ok += 1; st.pop("fails", None); st.pop("unknown", None); st["last_ok"] = str(today)
            if host(final) != host(u):
                if st.get("redirect") != host(final):
                    urgent.append(f"{u} now leads to **{host(final)}**. Check it is still official. ({who})")
            st["redirect"] = host(final) if host(final) != host(u) else None
        elif res == "fail":
            fails = st.setdefault("fails", []); fails.append(str(today))
            days = (today - dt.date.fromisoformat(fails[0])).days
            line = f"{u}: {detail}, failed {len(fails)} time(s). ({who})"
            (urgent if len(fails) >= FAILS_NEEDED and days >= FAIL_DAYS else review).append("Link " + line)
        else:
            st["unknown"] = st.get("unknown", 0) + 1
            unknown.append(f"{u}: {detail}, {st['unknown']} time(s) in a row. ({who})")
        if pause: time.sleep(pause)
    for key, x in items:
        for u in x.get("watch", []):
            res, txt = pages[u]
            if res != "pass": continue
            if len(txt) < 300:
                unknown.append(f"{u}: opened, but its text could not be read. Check by hand. ({key})"); continue
            nums, digits = numbers(txt), re.sub(r"(?<=\d)[\s()\-]+(?=\d)", "", txt)
            phones = x.get("phones") or ([x["phone"]] if x.get("phone") else [])
            facts = [(f"{f:,}", float(f) in nums) for f in x.get("facts", [])]
            facts += [(p, p.replace("-", "") in digits) for p in phones]
            old = state[u].setdefault("facts", {}).setdefault(key, {})
            for name, here in facts:
                if old.get(name) is True and not here:
                    review.append(f"**{name}** no longer appears on {u}. ({key})")
                elif name not in old and not here:
                    review.append(f"{name} was not found on {u} at the first check. Confirm it. ({key})")
                old[name] = here
            snap = snaps / (hashlib.sha256(u.encode()).hexdigest()[:16] + ".txt")
            before = snap.read_text("utf-8") if snap.exists() else None
            if before is not None and before != txt:
                d = [l[:300] for l in difflib.unified_diff(before.splitlines(), txt.splitlines(), lineterm="", n=0)
                     if l[:1] in "+-" and l[:3] not in ("+++", "---")]
                review.append(f"Page text changed: {u} ({key})\n\n```diff\n" + "\n".join(d[:40]).replace("```", "'''") + "\n```")
    for u, (res, txt) in pages.items():          # save new copies once every entry has been compared
        if res == "pass" and len(txt) >= 300 and any(u in x.get("watch", []) for _, x in items):
            (snaps / (hashlib.sha256(u.encode()).hexdigest()[:16] + ".txt")).write_text(txt, "utf-8")
    for key, x in items:
        try: age = (today - dt.date.fromisoformat(x["checked_on"])).days
        except ValueError: continue
        if age > STALE_DAYS: review.append(f"{key} was last confirmed {age} days ago.")
        if x.get("basis") == "unchecked": review.append(f"{key} has never been confirmed on an official page.")
    sf.write_text(json.dumps(state, indent=1, ensure_ascii=False), "utf-8")
    sec = lambda t, a: f"\n## {t} ({len(a)})\n\n" + ("\n".join("- " + i for i in a) or "Nothing.") + "\n"
    rep = (f"# Check on {today}\n\n{ok} of {len(used)} links opened. Nothing on the site was changed: you decide what to update.\n"
           + sec("Urgent", urgent) + sec("Please review", review) + sec("Could not check", unknown))
    (out / "report.md").write_text(rep, "utf-8")
    return urgent, review, unknown


def main(argv=None, root=ROOT, fetcher=fetch):
    """Returns the exit code: 1 when --validate finds a problem, otherwise 0."""
    a = argparse.ArgumentParser(); a.add_argument("--validate", action="store_true")
    if a.parse_args(argv).validate:
        s, g = load(root); bad = validate(s, g, locations=load_locations(root))
        print("\n".join(bad) or f"OK: {len(s)} schemes and {len(g)} problems"); return int(bool(bad))
    u, r, k = run(root, fetcher)
    print(f"Urgent {len(u)}, to review {len(r)}, could not check {len(k)}. See checks/report.md")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
