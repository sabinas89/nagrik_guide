#!/usr/bin/env python3
"""Builds the published site in _site/ so search engines can read every scheme and problem.

  python3 tools/build.py            writes _site/ (site/ itself is never changed)

It copies site/ and adds, for English, Marathi and Hindi:
  /en/, /mr/, /hi/                       the main page, with its fixed text in that language
  /<lang>/schemes/<name>/                one page per scheme
  /<lang>/problems/<name>/               one page per problem
  sitemap.xml and robots.txt
The home page at / keeps choosing the language in the browser, as before.
Page text comes only from the data files and site/lang.js. Needs Python 3.9+, no packages.
"""
import argparse, datetime as dt, html, json, re, shutil, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check  # noqa: E402  (same folder: loads and checks the data)

ROOT = Path(__file__).resolve().parent.parent
LANGS = ("en", "mr", "hi")
NAMES = {"en": "English", "mr": "मराठी", "hi": "हिन्दी"}
LOCALE = {"en": "en_IN", "mr": "mr_IN", "hi": "hi_IN"}
HOME_TITLE = "Nagrik Guide: schemes, complaints and public services in Nagpur"
HOME_DESC = ("Find government schemes that may suit you, see who fixes local problems and reach public services "
             "in Nagpur, in Marathi, Hindi and English. An independent guide, not a government website.")
FONTS = '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Baloo+2:wght@600;700&family=Mukta:wght@400;600;700&display=swap">'


def rows(site):
    """The [English, Marathi, Hindi] rows from lang.js."""
    t = (site / "lang.js").read_text("utf-8")
    body = t[t.index("const ROWS = [") + len("const ROWS = "):t.rindex("];") + 1]
    return json.loads(re.sub(r",\s*\]$", "]", body))


def setting(site, name):
    """A quoted value from config.js, such as SITE_URL: 'https://...'."""
    m = re.search(name + r"""\s*:\s*['"]([^'"]*)['"]""", (site / "config.js").read_text("utf-8"))
    if not m:
        raise ValueError(f"config.js has no {name}")
    return m.group(1)


def dictionary(table, data):
    """Text in any language -> {en, mr, hi}, like Logic.makeDict in site/logic.js."""
    D = {}
    def add(v):
        for lang in LANGS:
            if v.get(lang): D[v[lang]] = v
    for en, mr, hi in table: add({"en": en, "mr": mr, "hi": hi})
    def walk(v):
        if isinstance(v, dict):
            if v.get("en") and v.get("mr"): add(v)
            for x in v.values(): walk(x)
        elif isinstance(v, list):
            for x in v: walk(x)
    walk(data)
    return D


def tr(D, lang, text):
    """Like Logic.translate: the text in this language, or unchanged when there is no translation."""
    e = D.get(text)
    if e is not None and e.get(lang) is not None: return e[lang]
    if lang != "en" and text.startswith("Source: "): return "स्रोत: " + text[8:]
    return text


def tr_html(page, D, lang):
    """Translate the text between tags, and the search box hint, leaving scripts and styles alone."""
    def text(m):
        raw = m.group(1); key = html.unescape(raw.strip())
        new = tr(D, lang, key) if key else key
        return m.group(0) if new == key else ">" + raw.replace(raw.strip(), html.escape(new, quote=False), 1) + "<"
    parts = re.split(r"(?is)(<(?:script|style|svg)\b.*?</(?:script|style|svg)>)", page)
    out = "".join(p if i % 2 else re.sub(r">([^<]+)<", text, p) for i, p in enumerate(parts))
    return re.sub(r'placeholder="([^"]*)"', lambda m: f'placeholder="{html.escape(tr(D, lang, html.unescape(m.group(1))))}"', out)


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def names(items, kind):
    """id -> address name from the English title. Two entries may not share one."""
    out, seen = {}, {}
    for x in items:
        s = slug(x["title"]["en"])
        if not s or s in seen:
            raise ValueError(f"{kind} {x['id']}: its English title gives the same page address as {seen.get(s, 'nothing')} ({s!r})")
        out[x["id"]] = seen[s] = s
    return out


def esc(s): return html.escape(str(s))


def link(url, label, lang, D):
    return (f'<a href="{esc(url)}" target="_blank" rel="noopener noreferrer">{esc(label)}'
            f'<span class="sr"> {esc(tr(D, lang, "(opens in a new tab)"))}</span></a>')


def links(parts, lang, D):
    out = " ".join(link(p["url"], p["label"][lang], lang, D) if p.get("url") else f"<span>{esc(p['text'][lang])}</span>" for p in parts)
    return re.sub(r"</a> <span>([.,।])", r"</a><span>\1", out)


def phone(n, lang, D):
    free = f'<small class="tf">{esc(tr(D, lang, "Toll-free"))}</small>' if re.sub(r"\D", "", n).startswith("1800") else ""
    return f'<a href="tel:{re.sub(r"[^0-9+]", "", n)}">{esc(n)}{free}</a>'


def checked(x, lang, D):
    d = dt.date.fromisoformat(x["checked_on"]).strftime("%d-%m-%Y")
    return f'<p class="src">{esc(tr(D, lang, "Source: " + x["source"]))} · {esc(tr(D, lang, "Last checked:"))} {d}</p>'


def describe(lang, *texts, limit=160):
    """A short page summary for search results, cut at a word. Hindi sentences end with ।"""
    end = "।" if lang == "hi" else "."
    s = re.sub(r"\s+", " ", " ".join(t.strip().rstrip(".।") + end for t in texts if t)).strip()
    return s if len(s) <= limit else s[:limit - 1].rsplit(" ", 1)[0] + "…"


def heading(D, lang, text): return esc(tr(D, lang, text).rstrip(":： "))


def fragment(page, pattern):
    m = re.search(pattern, page, re.S)
    if not m: raise ValueError(f"index.html has no {pattern}")
    return m.group(0)


def head(lang, base, path, alts, title, desc, rel, xdefault):
    tags = [f'<title>{esc(title)}</title>', f'<meta name="description" content="{esc(desc)}">',
            f'<link rel="canonical" href="{esc(base + path)}">']
    tags += [f'<link rel="alternate" hreflang="{l}" href="{esc(base + alts[l])}">' for l in LANGS]
    tags += [f'<link rel="alternate" hreflang="x-default" href="{esc(base + xdefault)}">',
             f'<meta property="og:type" content="website">', f'<meta property="og:site_name" content="Nagrik Guide">',
             f'<meta property="og:title" content="{esc(title)}">', f'<meta property="og:description" content="{esc(desc)}">',
             f'<meta property="og:url" content="{esc(base + path)}">', f'<meta property="og:locale" content="{LOCALE[lang]}">',
             f'<link rel="icon" href="{rel}favicon.svg" type="image/svg+xml">']
    return "\n".join(tags)


def item_page(kind, x, lang, ctx):
    """One scheme or problem page. kind is 'schemes' or 'problems'."""
    D, base, rel = ctx["D"], ctx["base"], "../../../"
    name = ctx["names"][kind][x["id"]]
    alts = {l: f"{l}/{kind}/{name}/" for l in LANGS}
    T = lambda v: esc(v[lang])
    if kind == "schemes":
        s = x["status"]
        body = [f'<p class="group">{T(x["group"])}</p>', f'<span class="tag">{T(s["tag"])}</span>' if s.get("tag") else "",
                f'<p class="big">{T(x["benefit"])}</p>', f'<p><b>{T(s["note"])}</b></p>' if s.get("note") else "",
                f'<h2>{heading(D, lang, "Who can get it:")}</h2><p>{T(x["who"])}</p>',
                f'<h2>{heading(D, lang, "Keep ready")}</h2><ul>' + "".join(f"<li>{T(d)}</li>" for d in x["documents"]) + "</ul>",
                f'<h2>{heading(D, lang, "Where:")}</h2><p>{links(x["apply"], lang, D)}</p>',
                f'<div class="call">{phone(x["phone"], lang, D)}</div>' if x.get("phone") else "",
                checked(x, lang, D), f'<p class="note">{esc(tr(D, lang, ctx["disclaimer"]))}</p>']
        desc, back, tab = describe(lang, x["benefit"][lang], x["who"][lang]), "Schemes", "schemes"
    else:
        body = [f'<h2>{heading(D, lang, "Who handles it:")}</h2><p>{T(x["authority"])}</p>',
                f'<div class="call">{"".join(phone(p, lang, D) for p in x["phones"])}</div>' if x["phones"] else "",
                f'<h2>{heading(D, lang, "Online:")}</h2><p>{links(x["online"], lang, D)}</p>',
                "<ul>" + "".join(f"<li>{T(t)}</li>" for t in x["tips"]) + "</ul>",
                tr_html(ctx["steps"], D, lang), checked(x, lang, D)]
        desc = describe(lang, tr(D, lang, "Who handles it:") + " " + x["authority"][lang], *[t[lang] for t in x["tips"][:1]])
        back, tab = "Report a problem", "problems"
    title = f'{x["title"][lang]} – {tr(D, lang, "Nagrik Guide")}'
    nav = "".join(f'<a href="{rel}{alts[l]}" lang="{l}" hreflang="{l}"' + (' aria-current="page"' if l == lang else "") + f">{NAMES[l]}</a>" for l in LANGS)
    page = (f'<!DOCTYPE html>\n<html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">\n'
            + head(lang, base, alts[lang], alts, title, desc, rel, alts["en"]) + f"\n{FONTS}\n<link rel=\"stylesheet\" href=\"{rel}page.css\">\n</head><body>\n"
            + f'<header><div class="top pad"><a class="home" href="{rel}{lang}/">{esc(tr(D, lang, "Nagrik Guide"))}</a><nav class="langs" aria-label="Language / भाषा">{nav}</nav></div>\n'
            + tr_html(ctx["notice"], D, lang) + f'</header>\n<main class="pad"><p class="crumb"><a href="{rel}{lang}/#{tab}">{esc(tr(D, lang, back))}</a></p>\n'
            + f'<h1>{T(x["title"])}</h1>\n' + "\n".join(b for b in body if b) + "\n</main>\n" + tr_html(ctx["footer"], D, lang) + "\n</body></html>\n")
    return alts[lang], page


def directory(lang, rel, ctx):
    """Plain links to every scheme and problem page, for readers and search engines."""
    D, out = ctx["D"], []
    for kind, label, items in (("schemes", "Schemes", ctx["S"]), ("problems", "Report a problem", ctx["P"])):
        li = "".join(f'<li><a href="{rel}{lang}/{kind}/{ctx["names"][kind][x["id"]]}/">{esc(x["title"][lang])}</a></li>' for x in items)
        out.append(f"<h3>{esc(tr(D, lang, label))}</h3><ul>{li}</ul>")
    return '<nav class="band dir">' + "".join(out) + "</nav>\n"


def home_page(lang, ctx):
    """The main page for one language (or, with lang None, the page at / that picks the language itself)."""
    D, base, page = ctx["D"], ctx["base"], ctx["index"]
    shown, rel = lang or "en", "../" if lang else ""
    alts = {l: f"{l}/" for l in LANGS}
    page = tr_html(page, D, shown) if lang else page
    attrs = f'lang="{shown}"' + (f' data-root="../" data-lang="{lang}"' if lang else "")
    page = re.sub(r"<html[^>]*>", f"<html {attrs}>", page, count=1)
    title, desc = tr(D, shown, HOME_TITLE), tr(D, shown, HOME_DESC)
    page = re.sub(r"<title>.*?</title>\n(<link rel=\"icon\"[^>]*>\n)?", lambda m: head(shown, base, alts[lang] if lang else "", alts, title, desc, rel, "") + "\n", page, count=1, flags=re.S)
    page = re.sub(r'src="(config|lang|logic)\.js"', lambda m: f'src="{rel}{m.group(1)}.js"', page)
    return page.replace("<footer", directory(shown, rel, ctx) + "<footer", 1)


def sitemap(base, pages):
    """pages: [(address, {lang: address}, lastmod)]"""
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">']
    for path, alts, day in pages:
        out.append(f"<url><loc>{esc(base + path)}</loc><lastmod>{day}</lastmod>"
                   + "".join(f'<xhtml:link rel="alternate" hreflang="{l}" href="{esc(base + a)}"/>' for l, a in alts.items()) + "</url>")
    return "\n".join(out + ["</urlset>", ""])


def build(root=ROOT, out=None):
    """Writes the site to out (default root/_site) and returns the number of pages made."""
    site, out = root / "site", out or root / "_site"
    base = setting(site, "SITE_URL")
    if not base.startswith("https://") or not base.endswith("/"):
        raise ValueError("SITE_URL in config.js must start with https:// and end with /")
    at = {k: setting(site, k) for k in ("state", "city")}
    schemes, grievances = check.load(root)
    here = lambda x: x.get("state") in ("ALL", at["state"]) and x.get("city") in (None, at["city"])
    S, P = [x for x in schemes if here(x)], [x for x in grievances if x.get("city") and here(x)]
    index = (site / "index.html").read_text("utf-8")
    ctx = {"D": dictionary(rows(site), [S, P]), "base": base, "S": S, "P": P, "index": index,
           "names": {"schemes": names(S, "scheme"), "problems": names(P, "problem")},
           "notice": fragment(index, r'<div class="band un">.*?</div>'), "steps": fragment(index, r'<ol class="steps">.*?</ol>'),
           "footer": fragment(index, r"<footer.*?</footer>"),
           "disclaimer": re.search(r"<footer.*?<p>(Eligibility[^<]*)</p>", index, re.S).group(1)}
    if out.exists(): shutil.rmtree(out)
    shutil.copytree(site, out)
    newest = max(x["checked_on"] for x in S + P)
    pages = [("", {l: f"{l}/" for l in LANGS} | {"x-default": ""}, newest)]
    (out / "index.html").write_text(home_page(None, ctx), "utf-8")
    for lang in LANGS:
        (out / lang).mkdir()
        (out / lang / "index.html").write_text(home_page(lang, ctx), "utf-8")
        pages.append((f"{lang}/", {l: f"{l}/" for l in LANGS} | {"x-default": ""}, newest))
        for kind, items in (("schemes", S), ("problems", P)):
            for x in items:
                path, page = item_page(kind, x, lang, ctx)
                (out / path).mkdir(parents=True)
                (out / path / "index.html").write_text(page, "utf-8")
                pages.append((path, {l: f"{l}/{kind}/{ctx['names'][kind][x['id']]}/" for l in LANGS}, x["checked_on"]))
    (out / "sitemap.xml").write_text(sitemap(base, pages), "utf-8")
    (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {base}sitemap.xml\n", "utf-8")
    return len(pages)


def main(argv=None, root=ROOT):
    a = argparse.ArgumentParser(); a.add_argument("--out", type=Path)
    args = a.parse_args(argv)
    try:
        n = build(root, args.out)
    except ValueError as e:
        print("Build failed:", e); return 1
    print(f"Built {n} pages in {args.out or root / '_site'}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
