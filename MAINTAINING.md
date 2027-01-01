# Maintaining Nagrik Guide

Notes for whoever keeps the site up to date. Visitors should read [README.md](README.md).

## Publishing

Every push to `main` is checked first. If a required field, source or translation is missing, or a test fails, the live site stays as it was. GitHub then runs `tools/build.py`, which adds a page for every scheme and problem in English, Marathi and Hindi, plus a sitemap for search engines, and publishes the result.

To see the built site on your computer:

```
python3 tools/build.py
python3 -m http.server 8000 --directory _site
```

A scheme's page address comes from its English title, such as `/en/schemes/ayushman-vay-vandana-card/`. Changing the English title changes the address, so old links to it stop working.

## Search engines

When the domain works, change `SITE_URL` in `site/config.js` to `https://nagrikguide.in/`. Then add the site to [Google Search Console](https://search.google.com/search-console) and [Bing Webmaster Tools](https://www.bing.com/webmasters) (both free) and submit `https://nagrikguide.in/sitemap.xml`. robots.txt only works at the top of a domain, so it takes effect once the site is on nagrikguide.in.

## Try it on your computer

```
python3 -m http.server 8000 --directory site
```

Then open http://localhost:8000. Opening `index.html` directly will not work, because browsers block it from loading the data files.

## Run the tests

```
python3 tools/coverage_check.py
```

It runs every test, including the translation checks, and fails if `tools/check.py`, `tools/build.py` or `site/logic.js` has less than 95% of its lines tested. It needs Python 3.9+ and Node 20+, with nothing to install.

Accessibility, keyboard and language tests run in Chrome:

```
npm ci
python3 tools/browser_check.py
```

`npm ci` installs axe-core, a free accessibility checker, for testing only; it is never part of the site. The tests check the main page in all three languages, a scheme page and a problem page, on a phone (390px and 320px wide) and a desktop, in light and dark mode. They also use the keyboard alone, and check that Marathi and Hindi pages show no English that has a translation.

GitHub runs all of these on every push. If any fails, the live site stays as it was.

## Change the content

| File | What it holds |
|---|---|
| `site/data/schemes.json` | Schemes |
| `site/data/grievances.json` | Problems, who handles them and how to reach them |
| `site/lang.js` | Buttons, headings, hospitals and other page text in three languages |
| `site/config.js` | Report form link and how soon an entry is marked as old |
| `site/data/locations.json` | States and cities the site knows. Each scheme has a `state` (`ALL` for national schemes); each problem has a `state` and a `city` |

After you confirm an entry on the official site, set its `checked_on` to that day.

## Check the links and facts

Run this about once a week from a computer in India:

```
python3 tools/check.py
```

It writes `checks/report.md` with three lists: urgent, please review, and could not check. **It never edits the site.** You decide what changes. Keep the `checks` folder, because each run is compared with the last one.

It cannot read every site. Some pages need a browser to show their text, and those are listed under "Could not check".

## Let readers report mistakes

Make a Google Form with one question for the entry's id and one for what is wrong. Use **Get pre-filled link**, type `%ID%` as the id, and paste the link into `REPORT_URL` in `site/config.js`. If Google changes `%ID%` to `%25ID%25` in the link, change it back. Ask readers not to enter Aadhaar numbers or other personal details.

## Before you share the site

- Ask fluent Marathi and Hindi speakers to read every entry.
- Confirm each scheme on its official website. Many entries were checked against news or guide sites, as their `source` shows.
- Call each phone number once.
- Open every link from inside India.
