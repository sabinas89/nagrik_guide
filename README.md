# Nagrik Guide

An independent guide to government schemes, complaints and public services in Nagpur, in Marathi, Hindi and English. It is not a government website.

## Put it online

The site is published from this repository (public) with GitHub Pages, at **nagrikguide.in**. The domains are registered with host.co.in.

### Once only

1. On GitHub, open the repository's **Settings > Pages** and set **Source** to **GitHub Actions**.
2. Push to `main`. Open the **Actions** tab; when the run is green the site is at `https://sabinas89.github.io/nagrik_guide/`.
3. Prove you own the domain: open your GitHub profile's **Settings > Pages > Add a domain**, enter `nagrikguide.in`, and add the TXT record it shows at host.co.in.
4. At host.co.in, in the DNS settings for `nagrikguide.in`, delete any parking or default `A`/`AAAA`/`CNAME` records for `@` and `www`, then add:

   | Type | Host | Value |
   |---|---|---|
   | A | @ | 185.199.108.153 |
   | A | @ | 185.199.109.153 |
   | A | @ | 185.199.110.153 |
   | A | @ | 185.199.111.153 |
   | AAAA | @ | 2606:50c0:8000::153 |
   | AAAA | @ | 2606:50c0:8001::153 |
   | AAAA | @ | 2606:50c0:8002::153 |
   | AAAA | @ | 2606:50c0:8003::153 |
   | CNAME | www | sabinas89.github.io |

5. In the repository's **Settings > Pages**, enter `nagrikguide.in` as the **Custom domain** and save. When the DNS check passes, tick **Enforce HTTPS**. DNS and the certificate can take from minutes to a day.
6. For `nagrikguide.com`, use host.co.in's domain forwarding to send it to `https://nagrikguide.in` as a permanent (301) redirect.

### After that

Every push to `main` is checked first. If a required field, source or translation is missing, or a test fails, the live site stays as it was.

## Try it on your computer

```
python -m http.server 8000 --directory site
```

Then open http://localhost:8000. Opening `index.html` directly will not work, because browsers block it from loading the data files.

## Change the content

| File | What it holds |
|---|---|
| `site/data/schemes.json` | Schemes |
| `site/data/grievances.json` | Problems, who handles them and how to reach them |
| `site/lang.js` | Buttons, headings, hospitals and other page text in three languages |
| `site/config.js` | Report form link and how soon an entry is marked as old |

After you confirm an entry on the official site, set its `checked_on` to that day.

## Check the links and facts

Run this about once a week from a computer in India:

```
python tools/check.py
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
