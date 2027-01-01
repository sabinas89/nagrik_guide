# Nagrik Guide

An independent, non-government website that helps people in Nagpur, India find government schemes, file complaints and reach public services, in Marathi, Hindi and English. The order of importance is schemes, then complaints, then places. Domain: nagrikguide.in (nagrikguide.com was bought only to protect the name). Host: GitHub Pages.

## Rules

1. Never invent or "correct" a scheme amount, eligibility rule, deadline, phone number or link. Show the official source and the old and new values, then wait for approval.
2. Update `checked_on` only when the owner says they have confirmed that entry.
3. Every user-facing text needs English, Marathi and Hindi. List new translations for human review.
4. Say "worth checking", never "you are eligible".
5. Finder answers stay in the browser: no storage, logging or sending.
6. Keep "not a government website" visible. Use no government logos.
7. Running costs stay at zero, apart from the domain. Ask before adding any dependency, framework or paid service.
8. Ask before you commit, push or change anything on GitHub.
9. A blocked site (such as a 403) means "could not check", not "broken".

Not now: Astro, a database, logins, other cities, address lookup, an AI update agent.

Location groundwork is in place: schemes have `state` (`ALL` or a state code) and may have `city`; problems have both. The page shows only entries for `CONFIG.LOCATION`. There is no visible state or city selector until a second city's data exists.

## Commands

```
python3 tools/check.py --validate                          # check the data, offline
python3 tools/coverage_check.py                            # all tests, plus coverage (must stay at or above 95%)
python3 -m unittest discover -s tools -p "test_*.py"       # Python tests only
node --test tools/test_logic.js                            # JavaScript tests only
npm ci && python3 tools/browser_check.py                   # accessibility (axe-core), keyboard and language tests in Chrome
python3 -m http.server 8000 --directory site               # view at http://localhost:8000 (no build needed)
python3 tools/build.py                                     # build the published site into _site/
python3 tools/check.py                                     # links and facts; writes checks/report.md, run from India
```

Plain HTML, CSS and JavaScript, no packages. `site/` works as it is; the GitHub workflow also runs `tools/build.py`, which writes `_site/` with a page per scheme and problem in each language, a sitemap and robots.txt, for search engines. Python 3.9+ with the standard library only; Node 20+ and Chrome only for tests. The only package is axe-core, for tests, pinned in package-lock.json.

Localisation and accessibility: `tools/test_l10n.py` fails when page text lacks a Marathi or Hindi translation, when a translation is still English, or when a lang.js row is unused. `tools/browser_check.py` runs axe-core (WCAG 2.2 AA and best practice) on phone (390px), desktop and 320px views, in light and dark mode, plus keyboard and on-screen language checks. Both must pass before anything is published.

Tests: keep line coverage of `tools/check.py`, `tools/build.py` and `site/logic.js` at 95% or more. Put page decisions (what to show, match or translate) in `site/logic.js` with tests, and keep `index.html` to drawing the page.

## Files

| Path | What it holds |
|---|---|
| `site/index.html` | The page: layout, styles and script |
| `site/lang.js` | Page text in English, Marathi and Hindi (`ROWS`) |
| `site/logic.js` | The page's decisions: location filter, finder matching, search, translation lookup. No page, storage or network access |
| `site/config.js` | Report-form link, days before an entry counts as old, `LOCATION` (the state and city the site shows) and `SITE_URL` (the public address; switch to https://nagrikguide.in/ when the domain works) |
| `site/data/locations.json` | States (name, languages) and their cities. Every entry's `state` and `city` must be listed here |
| `site/data/schemes.json` | Schemes |
| `site/data/grievances.json` | Problems and who handles them |
| `tools/check.py` | Validates the data and checks links and facts. It only reports and never edits the site |
| `tools/test_check.py` | Tests for the checker |
| `tools/test_logic.js` | Tests for `site/logic.js` |
| `tools/build.py` | Builds `_site/`: language home pages (/en/, /mr/, /hi/), a page per scheme and problem in each language, sitemap.xml, robots.txt. Never edits `site/` |
| `tools/test_build.py` | Tests for the build |
| `tools/test_l10n.py` | Localisation tests: every text in three languages, none left in English |
| `tools/browser_check.py`, `tools/browser_tests.mjs` | Accessibility, keyboard and language tests in headless Chrome, phone and desktop |
| `package.json`, `package-lock.json` | Test-only tools (axe-core). Nothing from them is published |
| `site/page.css` | Style of the built scheme and problem pages |
| `tools/coverage_check.py` | Runs all tests and fails below 95% line coverage, using only built-in tools |
| `.github/workflows/deploy.yml` | Validates and tests every push; publishes `site/` to Pages from `main` |
| `checks/` | Local results of link checks; not committed |
| `_site/` | The built site; not committed |
| `README.md` | For visitors: what the site is for. Keep technical details out of it |
| `MAINTAINING.md` | For maintainers: previewing, editing content, link checks, the report form |
