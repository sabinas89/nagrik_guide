// The page's decisions, kept apart from the code that draws the page so they can be tested
// (tools/test_logic.js). Nothing here reads or writes the page, storage or the network.
const Logic = (() => {
  const DAY = 864e5;

  // Make text safe to put inside HTML
  const esc = s => String(s).replace(/[&<>"']/g, c => '&#' + c.charCodeAt(0) + ';');

  // True when an entry was last confirmed more than staleDays ago
  const isOld = (checkedOn, staleDays, now = Date.now()) =>
    now - new Date(checkedOn + 'T00:00:00') > staleDays * DAY;

  // An entry belongs here if it is national or for this state, and names no city or this city
  const here = (x, { state, city }) => (x.state == 'ALL' || x.state == state) && (!x.city || x.city == city);

  // Pick the schemes, problems and languages for the chosen state and city
  const forLocation = (schemes, grievances, locations, at) => {
    const st = locations.states[at.state];
    if (!st || !st.cities[at.city]) throw Error('Unknown location ' + at.state + '/' + at.city);
    return {
      S: schemes.filter(x => here(x, at)),
      P: grievances.filter(x => x.city && here(x, at)),
      langs: st.langs
    };
  };

  // Text in any language -> {en, mr, hi}, from lang.js rows and every {en, mr, hi} in the data.
  // Keyed by all three, so a page first drawn in Marathi or Hindi can still switch back to English.
  const makeDict = (rows, data) => {
    const D = {}, add = v => { for (const l of ['en', 'mr', 'hi']) if (v[l]) D[v[l]] = v; };
    for (const [en, mr, hi] of rows) add({ en, mr, hi });
    JSON.stringify(data, (k, v) => { if (v && v.en && v.mr) add(v); return v; });
    return D;
  };

  // The text in the chosen language; unknown text stays as it is
  const translate = (D, lang, x) => {
    const e = D[x];
    if (e && e[lang] != null) return e[lang];
    if (lang != 'en' && x.startsWith('Source: ')) return 'स्रोत: ' + x.slice(8);
    if (lang == 'en' && x.startsWith('स्रोत: ')) return 'Source: ' + x.slice(7);
    return x;
  };

  // Marathi and Hindi words added to an entry's search text
  const otherWords = (D, ...texts) =>
    texts.map(x => D[x] ? D[x].mr + ' ' + D[x].hi : '').join(' ') +
    (texts[0] == 'Potholes and roads' ? ' खड्डा गड्ढा' : '') +
    (/pension|Niradhar/.test(texts[0]) ? ' पेन्शन पेंशन' : '');

  const every = o => Object.values(o).join(' ');

  // Search entries for problems and schemes: [id, title, kind, text to search]
  const searchEntries = (S, P, D) => [
    ...P.map(p => ['p-' + p.id, p.title.en, 'Problem',
      [every(p.title), every(p.authority), p.keywords, otherWords(D, p.title.en, '')].join(' ')]),
    ...S.map(s => ['s-' + s.id, s.title.en, 'Scheme',
      [every(s.title), every(s.group), every(s.who), s.keywords, otherWords(D, s.title.en, '')].join(' ')])
  ];

  // Search entry for a hospital or service row
  const placeEntry = (id, name, detail, isHospital, D) =>
    [id, name, 'Place or service',
      name + ' ' + detail + ' ' + otherWords(D, name, detail) +
      (isHospital ? ' hospital doctor रुग्णालय दवाखाना अस्पताल' : '')];

  // Entries that contain every word of the query, at most six; words is empty for a blank query
  const search = (entries, query) => {
    const words = query.toLowerCase().trim().split(/\s+/).filter(Boolean);
    const hits = words.length ? entries.filter(x => words.every(w => x[3].toLowerCase().includes(w))).slice(0, 6) : [];
    return { words, hits };
  };

  // Read the finder's three answers. ok is false for an age outside 0 to 120.
  const answers = (ageText, gender, card) => {
    const age = ageText === '' ? null : +ageText;
    return { age, gender, card, ok: age === null || (age >= 0 && age <= 120), any: age !== null || !!gender || !!card };
  };

  // Schemes that age, gender and ration card alone can match and that the answers do not rule out.
  // Schemes that depend on the person's situation (finder.ticks) are left to the group filter.
  // Schemes closed to new applications come last.
  const suggest = (S, a) => {
    if (!a.ok || !a.any) return [];
    return S.filter(x => {
      const e = x.eligibility, f = x.finder;
      if (f.ticks.length) return false;
      if (f.ask.includes('age') && a.age === null || f.ask.includes('gender') && !a.gender) return false;
      if (a.age !== null && (e.min_age && a.age < e.min_age || e.max_age && a.age > e.max_age)) return false;
      if (e.gender && a.gender && a.gender != e.gender) return false;
      return !(a.card && e.ration_card_not?.includes(a.card));
    }).sort((x, y) => (x.status.value == 'closed_to_new') - (y.status.value == 'closed_to_new'));
  };

  // The language to show: the page's own (from its address, such as /mr/), else the saved one,
  // else the browser's, else the state's main language
  const chooseLang = (saved, browserLangs, langs, pageLang) => {
    const v = pageLang || saved || (browserLangs || []).map(x => x.slice(0, 2)).find(x => langs.includes(x)) || langs[0];
    return langs.includes(v) ? v : langs[0];
  };

  // Links to other websites open in a new tab; in-page (#...) and phone (tel:) links do not
  const isExternal = href => /^https?:\/\//i.test(href || '');

  // 1800 numbers are toll-free under India's numbering plan. Other numbers are not labelled
  // without an official source.
  const isTollFree = n => n.replace(/\D/g, '').startsWith('1800');

  // The tab named in the address (#problems), or the fallback when it names no tab
  const tabFromHash = (hash, tabs, fallback) => {
    const id = (hash || '').replace(/^#/, '');
    return tabs.includes(id) ? id : fallback;
  };

  // The tab to move to for a key press on the tab bar, or null for any other key
  const nextTab = (tabs, current, key) => {
    const i = tabs.indexOf(current), n = tabs.length;
    return { ArrowRight: tabs[(i + 1) % n], ArrowLeft: tabs[(i - 1 + n) % n], Home: tabs[0], End: tabs[n - 1] }[key] || null;
  };

  return { esc, isOld, isExternal, isTollFree, tabFromHash, nextTab, here, forLocation, makeDict, translate, otherWords, searchEntries, placeEntry, search, answers, suggest, chooseLang };
})();

if (typeof module == 'object') module.exports = Logic;
