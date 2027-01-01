// Unit tests for site/logic.js. Run: node --test tools/test_logic.js
// Uses only Node's built-in test runner; no packages.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const L = require('../site/logic.js');

const data = f => JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'site', 'data', f), 'utf8'));
const schemes = data('schemes.json').schemes;
const grievances = data('grievances.json').grievances;
const locations = data('locations.json');
const NAGPUR = { state: 'MH', city: 'nagpur' };
const ids = list => list.map(x => x.id);
const scheme = (id, eligibility = {}, finder = {}, status = 'open') =>
  ({ id, eligibility, finder: { ask: [], ticks: [], ...finder }, status: { value: status } });

test('esc makes text safe for HTML', () => {
  assert.equal(L.esc(`<a href="x">Tom & Jerry's</a>`), '&#60;a href=&#34;x&#34;&#62;Tom &#38; Jerry&#39;s&#60;/a&#62;');
  assert.equal(L.esc(42), '42');
});

test('isOld compares the check date with the limit', () => {
  const now = new Date('2027-04-01T00:00:00').getTime();
  assert.equal(L.isOld('2027-01-01', 90, now), false);   // exactly 90 days
  assert.equal(L.isOld('2026-12-31', 90, now), true);    // 91 days
  assert.equal(typeof L.isOld('2027-01-01', 90), 'boolean');
});

test('here matches national, state and city entries', () => {
  assert.ok(L.here({ state: 'ALL' }, NAGPUR));
  assert.ok(L.here({ state: 'MH' }, NAGPUR));
  assert.ok(L.here({ state: 'MH', city: 'nagpur' }, NAGPUR));
  assert.ok(!L.here({ state: 'MH', city: 'pune' }, NAGPUR));
  assert.ok(!L.here({ state: 'KA' }, NAGPUR));
});

test('forLocation picks Nagpur entries and languages from the real data', () => {
  const { S, P, langs } = L.forLocation(schemes, grievances, locations, NAGPUR);
  assert.equal(S.length, 20);
  assert.equal(P.length, 10);
  assert.deepEqual(langs, ['mr', 'hi', 'en']);
});

test('forLocation leaves out other places and problems without a city', () => {
  const S = [{ id: 'a', state: 'ALL' }, { id: 'b', state: 'KA' }, { id: 'c', state: 'MH', city: 'pune' }];
  const P = [{ id: 'p', state: 'MH', city: 'nagpur' }, { id: 'q', state: 'MH', city: 'pune' }, { id: 'r', state: 'MH' }];
  const loc = { states: { MH: { langs: ['mr'], cities: { nagpur: {}, pune: {} } } } };
  const r = L.forLocation(S, P, loc, NAGPUR);
  assert.deepEqual(ids(r.S), ['a']);
  assert.deepEqual(ids(r.P), ['p']);
});

test('forLocation refuses an unknown state or city', () => {
  assert.throws(() => L.forLocation([], [], locations, { state: 'XX', city: 'nagpur' }), /Unknown location XX\/nagpur/);
  assert.throws(() => L.forLocation([], [], locations, { state: 'MH', city: 'atlantis' }), /Unknown location/);
});

test('makeDict takes rows and every three-language text in the data', () => {
  const D = L.makeDict([['Age', 'वय', 'उम्र']], [{ title: { en: 'Roads', mr: 'रस्ते', hi: 'सड़कें' }, other: { en: 'English only' } }]);
  assert.deepEqual(D.Age, { en: 'Age', mr: 'वय', hi: 'उम्र' });
  assert.equal(D['वय'], D.Age);
  assert.equal(D['सड़कें'].en, 'Roads');
  assert.equal(D.Roads.hi, 'सड़कें');
  assert.equal(D['English only'], undefined);
});

test('translate falls back to English and translates source lines', () => {
  const D = { Age: { mr: 'वय', hi: 'उम्र' } };
  assert.equal(L.translate(D, 'en', 'Age'), 'Age');
  assert.equal(L.translate(D, 'mr', 'Age'), 'वय');
  assert.equal(L.translate(D, 'hi', 'Source: NMC'), 'स्रोत: NMC');
  assert.equal(L.translate(D, 'hi', 'Unknown text'), 'Unknown text');
});

test('translate works from Marathi or Hindi too, and keeps deliberately empty text', () => {
  const D = L.makeDict([['Age', 'वय', 'उम्र'], ['for schemes.', '', '']], []);
  assert.equal(L.translate(D, 'en', 'वय'), 'Age');
  assert.equal(L.translate(D, 'hi', 'वय'), 'उम्र');
  assert.equal(L.translate(D, 'mr', 'for schemes.'), '');
  assert.equal(L.translate(D, 'en', 'स्रोत: NMC'), 'Source: NMC');
  assert.equal(L.translate(D, 'en', 'Source: NMC'), 'Source: NMC');
});

test('otherWords adds translations and extra words for search', () => {
  const D = { Roads: { mr: 'रस्ते', hi: 'सड़कें' } };
  assert.equal(L.otherWords(D, 'Roads', 'none'), 'रस्ते सड़कें ');
  assert.match(L.otherWords({}, 'Potholes and roads'), /खड्डा गड्ढा/);
  assert.match(L.otherWords({}, 'Shravanbal state pension'), /पेन्शन पेंशन/);
  assert.match(L.otherWords({}, 'Sanjay Gandhi Niradhar Anudan'), /पेन्शन/);
});

test('search finds problems, schemes and places in all three languages', () => {
  const { S, P } = L.forLocation(schemes, grievances, locations, NAGPUR);
  const D = L.makeDict([], [S, P]);
  const entries = [...L.searchEntries(S, P, D),
    L.placeEntry('f-aiims', 'AIIMS Nagpur', 'MIHAN', true, D),
    L.placeEntry('f-aadhaar', 'Aadhaar', 'Find a centre', false, D)];
  assert.equal(L.search(entries, 'pothole').hits[0][0], 'p-roads');
  assert.equal(L.search(entries, 'खड्डा').hits[0][0], 'p-roads');
  assert.equal(L.search(entries, 'गड्ढा').hits[0][0], 'p-roads');
  assert.ok(L.search(entries, 'PENSION').hits.some(h => h[2] == 'Scheme'));
  const hospital = L.search(entries, 'AIIMS रुग्णालय').hits.map(h => h[0]);
  assert.deepEqual(hospital, ['f-aiims']);
  assert.ok(!L.search(entries, 'doctor').hits.some(h => h[0] == 'f-aadhaar'));
  assert.ok(L.search(entries, 'a').hits.length <= 6);
});

test('search needs every word, and a blank query finds nothing', () => {
  const entries = [['x', 'Water supply', 'Problem', 'water supply nmc'], ['y', 'Power', 'Problem', 'power cut']];
  assert.deepEqual(L.search(entries, 'water nmc').hits.map(h => h[0]), ['x']);
  assert.deepEqual(L.search(entries, 'water power').hits, []);
  assert.deepEqual(L.search(entries, '   '), { words: [], hits: [] });
});

test('answers reads the three questions', () => {
  assert.deepEqual(L.answers('', '', ''), { age: null, gender: '', card: '', ok: true, any: false });
  assert.deepEqual(L.answers('45', 'f', 'p'), { age: 45, gender: 'f', card: 'p', ok: true, any: true });
  assert.equal(L.answers('121', '', '').ok, false);
  assert.equal(L.answers('-1', '', '').ok, false);
  assert.equal(L.answers('', 'm', '').any, true);
  assert.equal(L.answers('', '', 'w').any, true);
});

test('suggest shows nothing without answers or with a bad age', () => {
  assert.deepEqual(L.suggest(schemes, L.answers('', '', '')), []);
  assert.deepEqual(L.suggest(schemes, L.answers('200', 'f', '')), []);
});

test('suggest on the real data: a woman of 45 with a yellow or orange card', () => {
  assert.deepEqual(ids(L.suggest(schemes, L.answers('45', 'f', 'p'))), ['mjp', 'sbm', 'jb', 'lb']);
});

test('suggest on the real data: a man of 72', () => {
  assert.deepEqual(ids(L.suggest(schemes, L.answers('72', 'm', ''))), ['vay', 'mjp', 'sb']);
});

test('suggest never shows schemes that depend on the situation', () => {
  const all = L.suggest(schemes, L.answers('30', 'f', 'p'));
  assert.ok(all.every(x => x.finder.ticks.length == 0));
  assert.ok(!ids(all).includes('pk'));
});

test('suggest applies each rule', () => {
  const S = [
    scheme('needs-age', {}, { ask: ['age'] }),
    scheme('needs-gender', {}, { ask: ['gender'] }),
    scheme('18-40', { min_age: 18, max_age: 40 }),
    scheme('women', { gender: 'f' }),
    scheme('not-white', { ration_card_not: ['w'] }),
    scheme('farmers', {}, { ticks: ['farmer'] }),
    scheme('closed', {}, {}, 'closed_to_new'),
    scheme('anyone')
  ];
  assert.deepEqual(ids(L.suggest(S, L.answers('', 'm', 'w'))), ['needs-gender', '18-40', 'anyone', 'closed']);
  assert.deepEqual(ids(L.suggest(S, L.answers('50', 'f', 'p'))), ['needs-age', 'needs-gender', 'women', 'not-white', 'anyone', 'closed']);
  assert.deepEqual(ids(L.suggest(S, L.answers('10', '', ''))), ['needs-age', 'women', 'not-white', 'anyone', 'closed']);
});

test('chooseLang prefers saved, then browser, then the main language', () => {
  const langs = ['mr', 'hi', 'en'];
  assert.equal(L.chooseLang('hi', ['en-IN'], langs), 'hi');
  assert.equal(L.chooseLang(null, ['fr-FR', 'en-IN'], langs), 'en');
  assert.equal(L.chooseLang(null, ['fr-FR'], langs), 'mr');
  assert.equal(L.chooseLang(null, null, langs), 'mr');
  assert.equal(L.chooseLang('de', null, langs), 'mr');
  assert.equal(L.chooseLang('hi', ['en-IN'], langs, 'mr'), 'mr');   // the page's own language wins
  assert.equal(L.chooseLang('hi', null, langs, undefined), 'hi');
});

test('isExternal is true only for links to other websites', () => {
  for (const h of ['https://nmcnagpur.gov.in', 'http://example.in/x', 'HTTPS://PGPORTAL.GOV.IN']) assert.ok(L.isExternal(h), h);
  for (const h of ['#schemes', 'tel:155304', 'data/schemes.json', '', null, undefined]) assert.ok(!L.isExternal(h), String(h));
});

test('isTollFree labels only 1800 numbers', () => {
  for (const n of ['1800-266-9899', '1800-233-3435', '18002123435']) assert.ok(L.isTollFree(n), n);
  for (const n of ['155304', '1912', '112', '0712-2562668', '022-49150800', '14555']) assert.ok(!L.isTollFree(n), n);
});

const TABS = ['schemes', 'problems', 'facilities', 'helplines'];

test('tabFromHash picks the tab named in the address', () => {
  assert.equal(L.tabFromHash('#problems', TABS, 'schemes'), 'problems');
  assert.equal(L.tabFromHash('helplines', TABS, 'schemes'), 'helplines');
  assert.equal(L.tabFromHash('#p-roads', TABS, 'schemes'), 'schemes');
  assert.equal(L.tabFromHash('', TABS, 'schemes'), 'schemes');
  assert.equal(L.tabFromHash(undefined, TABS, null), null);
});

test('nextTab moves with arrow keys, Home and End, and wraps around', () => {
  assert.equal(L.nextTab(TABS, 'schemes', 'ArrowRight'), 'problems');
  assert.equal(L.nextTab(TABS, 'helplines', 'ArrowRight'), 'schemes');
  assert.equal(L.nextTab(TABS, 'schemes', 'ArrowLeft'), 'helplines');
  assert.equal(L.nextTab(TABS, 'problems', 'Home'), 'schemes');
  assert.equal(L.nextTab(TABS, 'problems', 'End'), 'helplines');
  assert.equal(L.nextTab(TABS, 'problems', 'Enter'), null);
});
