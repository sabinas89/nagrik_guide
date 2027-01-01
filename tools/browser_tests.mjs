// Accessibility (axe-core), keyboard and on-screen language tests. Started by tools/browser_check.py:
//   node tools/browser_tests.mjs <chrome-debugging-port> <site-address>
// Talks to headless Chrome through its DevTools protocol; axe-core is the only package used.
import fs from 'node:fs';

const [port, base] = process.argv.slice(2);
const ROOT = new URL('..', import.meta.url);
const read = p => fs.readFileSync(new URL(p, ROOT), 'utf8');
const AXE = read('node_modules/axe-core/axe.min.js');
const ROWS = new Function(read('site/lang.js') + ';return ROWS')();
const RULES = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice'];
const TABS = ['schemes', 'problems', 'facilities', 'helplines'];
const sleep = ms => new Promise(r => setTimeout(r, ms));
// Every page is tested at both sizes; phone is a common Android width, narrow the smallest common one
const VIEWS = { desktop: { width: 1280, height: 900 }, phone: { width: 390, height: 844, mobile: true } };
const NARROW = { width: 320, height: 640, mobile: true };

// English text that has a different Marathi or Hindi translation: it must not show on a Marathi or Hindi page
const SAME_IN_ALL = new Set(['CPGRAMS', 'myScheme', 'UIDAI', 'English', 'मराठी', 'हिन्दी']);
const ENGLISH = new Set();
for (const [en, mr] of ROWS) if (en && mr && mr != en) ENGLISH.add(en);
const walk = v => {
  if (Array.isArray(v)) v.forEach(walk);
  else if (v && typeof v == 'object') { if (v.en && v.mr && v.mr != v.en) ENGLISH.add(v.en); Object.values(v).forEach(walk); }
};
for (const f of ['schemes', 'grievances', 'locations']) walk(JSON.parse(read(`site/data/${f}.json`)));
for (const s of SAME_IN_ALL) ENGLISH.delete(s);

// --- A small DevTools protocol client -----------------------------------------------------------
const version = await (await fetch(`http://127.0.0.1:${port}/json/version`)).json();
const ws = new WebSocket(version.webSocketDebuggerUrl);
let lastId = 0; const waiting = {}, events = [];
ws.onmessage = e => {
  const m = JSON.parse(e.data);
  if (m.id && waiting[m.id]) { waiting[m.id](m); delete waiting[m.id]; } else events.forEach(f => f(m));
};
const send = (method, params = {}, sessionId) => new Promise((ok, fail) => {
  waiting[++lastId] = m => m.error ? fail(new Error(`${method}: ${m.error.message}`)) : ok(m.result);
  ws.send(JSON.stringify({ id: lastId, method, params, sessionId }));
});
await new Promise(r => { ws.onopen = r; });

const KEYS = { Tab: 9, Enter: 13, ' ': 32, End: 35, Home: 36, ArrowLeft: 37, ArrowRight: 39 };

// Open a page in a fresh, empty browser profile (no saved language)
async function open(path, { width = 1280, height = 900, mobile = false, dark = false } = {}) {
  const { browserContextId } = await send('Target.createBrowserContext');
  const { targetId } = await send('Target.createTarget', { url: 'about:blank', browserContextId });
  const { sessionId } = await send('Target.attachToTarget', { targetId, flatten: true });
  const s = (m, p) => send(m, p, sessionId), errors = [];
  events.push(m => {
    if (m.sessionId != sessionId) return;
    if (m.method == 'Runtime.exceptionThrown') errors.push(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text);
    if (m.method == 'Log.entryAdded' && m.params.entry.level == 'error' && !/fonts\.g/.test(m.params.entry.url || '')) errors.push(m.params.entry.text);
  });
  for (const d of ['Runtime', 'Page', 'Log']) await s(d + '.enable');
  await s('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile });
  await s('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-color-scheme', value: dark ? 'dark' : 'light' }] });
  await s('Page.navigate', { url: base + path });
  const ev = async expr => {
    const r = await s('Runtime.evaluate', { expression: expr, awaitPromise: true, returnByValue: true });
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
    return r.result.value;
  };
  for (let i = 0; i < 150; i++) {
    try { if (await ev("document.readyState=='complete'&&!document.documentElement.classList.contains('loading')")) break; } catch { }
    await sleep(100);
  }
  await sleep(200);
  const key = async k => {
    const text = k == 'Enter' ? '\r' : k == ' ' ? ' ' : undefined;
    await s('Input.dispatchKeyEvent', { type: 'keyDown', key: k, code: k == ' ' ? 'Space' : k, windowsVirtualKeyCode: KEYS[k], text });
    await s('Input.dispatchKeyEvent', { type: 'keyUp', key: k, code: k == ' ' ? 'Space' : k, windowsVirtualKeyCode: KEYS[k] });
    await sleep(30);
  };
  const type = async text => { await s('Input.insertText', { text }); await sleep(50); };
  const close = () => send('Target.disposeBrowserContext', { browserContextId });
  return { ev, key, type, errors, close };
}

// --- Checks ----------------------------------------------------------------------------------------
const failures = []; let checks = 0;
const check = (ok, what) => { checks++; if (!ok) failures.push(what); };
// Names the focused element: its id, or its tag and text, so different buttons read differently
const focused = "(()=>{const a=document.activeElement;return a.id||a.dataset.l||a.dataset.i||(a.tagName.toLowerCase()+':'+a.textContent.trim().slice(0,40))})()";

async function axe(page, label) {
  if (!await page.ev('!!window.axe')) await page.ev(AXE + ';1');
  const found = await page.ev(`axe.run(document,{runOnly:{type:'tag',values:${JSON.stringify(RULES)}},resultTypes:['violations']})
    .then(r=>r.violations.map(v=>v.id+' ('+v.impact+'): '+v.help+' at '+v.nodes.slice(0,3).map(n=>n.target.join(' ')).join(' ; ')))`);
  checks++;
  for (const f of found) failures.push(`Accessibility, ${label}: ${f}`);
}

// Visible text on screen that is English with a translation, on a Marathi or Hindi page
const visibleEnglish = page => page.ev(`(()=>{const E=new Set(${JSON.stringify([...ENGLISH])}),out=[];
  const w=document.createTreeWalker(document.body,4);let n;
  while(n=w.nextNode()){const t=n.data.trim(),el=n.parentElement;
    if(!t||el.closest('script,style,.sr')||!el.checkVisibility())continue;if(E.has(t))out.push(t)}
  return [...new Set(out)]})()`);

const fill = (id, v) => `(()=>{const e=document.getElementById('${id}');e.value='${v}';e.dispatchEvent(new Event('input',{bubbles:true}))})()`;
const show = tab => `document.getElementById('t-${tab}').click()`;

// On a phone, nothing may make the page wider than the screen (no sideways scrolling)
async function fits(page, label) {
  const [w, inner] = await page.ev('[document.documentElement.scrollWidth, innerWidth]');
  check(w <= inner, `Phone layout, ${label}: page is ${w}px wide on a ${inner}px screen, so it scrolls sideways`);
}

async function homeAccessibility(path, opts, label) {
  const p = await open(path, opts);
  for (const t of TABS) {
    await p.ev(show(t)); await axe(p, `${label}, ${t} tab`);
    if (opts.mobile) await fits(p, `${label}, ${t} tab`);
  }
  await p.ev(show('schemes')); await p.ev(fill('fa', '72'));
  await p.ev(fill('q', 'water'));
  await p.ev("document.querySelector('#sl details').open=true");
  await axe(p, `${label}, finder results, search results and an open card`);
  check(p.errors.length == 0, `Script errors on ${label}: ${p.errors.join(' | ')}`);
  await p.close();
}

async function keyboard(view, size) {
  const p = await open('en/', view);
  const order = [];
  for (let i = 0; i < 8; i++) { await p.key('Tab'); order.push(await p.ev(focused)); }
  const q = order.indexOf('q'), tab = order.indexOf('t-schemes');
  check(['en', 'mr', 'hi'].every(l => order.includes(l)), `Keyboard (${size}): Tab should reach the three language buttons first (got ${order})`);
  check(q >= 0 && tab > q, `Keyboard (${size}): Tab should reach search, then the tabs (got ${order})`);
  check(order.filter(x => x.startsWith('t-')).length == 1, `Keyboard (${size}): only the chosen tab should be in the Tab order (got ${order})`);
  check(order[tab + 1] == 'fa', `Keyboard (${size}): after the tabs comes the finder's age box (got ${order})`);
  check(await p.ev("getComputedStyle(document.activeElement).outlineStyle!='none'"), `Keyboard (${size}): the focused element should show a focus outline`);

  await p.ev("document.getElementById('t-schemes').focus()");
  await p.key('ArrowRight');
  check(await p.ev(focused) == 't-problems' && await p.ev("!document.getElementById('problems').hidden"), `Keyboard (${size}): Right arrow should move to Report a problem`);
  await p.key('End');
  check(await p.ev(focused) == 't-helplines', `Keyboard (${size}): End should move to the last tab`);
  await p.key('Home');
  check(await p.ev(focused) == 't-schemes' && await p.ev("!document.getElementById('schemes').hidden"), `Keyboard (${size}): Home should move to the first tab`);

  await p.ev("document.getElementById('q').focus()"); await p.type('garbage');
  await p.key('Tab');
  check(await p.ev("document.activeElement.closest('#hits')!=null"), `Keyboard (${size}): Tab from search should reach the first result`);
  await p.key('Enter');
  check(await p.ev("!document.getElementById('problems').hidden&&document.getElementById('p-garbage').open&&document.activeElement.closest('details')?.id=='p-garbage'"),
    `Keyboard (${size}): Enter on a search result should open that card in its tab and move focus to it`);
  await p.key('Enter');
  check(await p.ev("!document.getElementById('p-garbage').open"), `Keyboard (${size}): Enter on an open card heading should close it`);

  await p.ev(show('schemes')); await p.ev("document.getElementById('fa').focus()"); await p.type('72');
  for (let i = 0; i < 4 && !await p.ev("document.activeElement.closest('#fo')!=null"); i++) await p.key('Tab');
  check(await p.ev("document.activeElement.closest('#fo')!=null"), `Keyboard (${size}): Tab from the finder should reach its results`);
  await p.key('Enter');
  check(await p.ev("document.activeElement.closest('details')?.open===true"), `Keyboard (${size}): Enter on a finder result should open that scheme`);

  await p.ev("document.querySelector('#lg [data-l=mr]').focus()"); await p.key('Enter');
  check(await p.ev("document.documentElement.lang=='mr'&&document.activeElement.dataset.l=='mr'"), `Keyboard (${size}): Enter on a language button should switch language and keep focus there`);

  const seen = [];
  await p.ev("document.activeElement.blur()");
  for (let i = 0; i < 120; i++) { await p.key('Tab'); seen.push(await p.ev(focused)); }
  const at = seen.findIndex((x, i) => i > 2 && x == seen[i - 1] && x == seen[i - 2] && x != 'body');
  check(at < 0 && new Set(seen).size > 30,
    `Keyboard (${size}): Tab should move through the whole page without getting stuck (${new Set(seen).size} different stops; ` +
    (at < 0 ? 'no repeat' : `stuck on "${seen[at]}" after ${seen.slice(Math.max(0, at - 4), at).join(', ')}`) + ')');
  check(p.errors.length == 0, `Script errors during keyboard tests (${size}): ${p.errors.join(' | ')}`);
  await p.close();
}

async function languageOnScreen(lang) {
  const p = await open(`${lang}/`);
  check(await p.ev('document.documentElement.lang') == lang, `Language: /${lang}/ should set lang="${lang}"`);
  check(await p.ev("[...document.querySelectorAll('#lg button')].every(b=>b.lang==b.dataset.l)"), 'Language: each language button should carry its own lang');
  await p.ev(fill('fa', '45')); await p.ev(fill('fg', 'f'));
  for (const t of TABS) {
    await p.ev(show(t));
    const left = await visibleEnglish(p);
    check(left.length == 0, `Language: English left on /${lang}/, ${t} tab: ${left.join(' | ')}`);
  }
  await p.ev(fill('q', 'zzzz'));
  let left = await visibleEnglish(p);
  check(left.length == 0, `Language: English left in the "no match" message on /${lang}/: ${left.join(' | ')}`);
  await p.ev(fill('q', 'pension'));
  left = await visibleEnglish(p);
  check(left.length == 0, `Language: English left in search results on /${lang}/: ${left.join(' | ')}`);
  await p.close();
  for (const item of [`${lang}/schemes/majhi-ladki-bahin-yojana/`, `${lang}/problems/power-cut-or-electricity-bill/`]) {
    const q = await open(item);
    const rest = await visibleEnglish(q);
    check(rest.length == 0, `Language: English left on /${item}: ${rest.join(' | ')}`);
    await q.close();
  }
}

// Back in English, no Marathi or Hindi should be left on screen apart from the language buttons
async function backToEnglish() {
  const p = await open('mr/');
  await p.ev("document.querySelector('#lg [data-l=en]').click()");
  for (const t of TABS) {
    await p.ev(show(t));
    const left = await p.ev(`(()=>{const out=[],w=document.createTreeWalker(document.body,4);let n;
      while(n=w.nextNode()){const t=n.data.trim(),el=n.parentElement;
        if(t&&/[\\u0900-\\u097F]/.test(t)&&!el.closest('script,style,#lg')&&el.checkVisibility())out.push(t)}return [...new Set(out)]})()`);
    check(left.length == 0, `Language: Marathi left after switching /mr/ to English, ${t} tab: ${left.join(' | ')}`);
  }
  await p.close();
}

const started = Date.now();
for (const [size, view] of Object.entries(VIEWS)) {
  for (const [path, label] of [['en/', 'English main page'], ['mr/', 'Marathi main page'], ['hi/', 'Hindi main page'], ['', 'page at /']])
    await homeAccessibility(path, view, `${label}, ${size}`);
  await homeAccessibility('en/', { ...view, dark: true }, `English main page, ${size}, dark mode`);
  for (const [path, label] of [
    ['en/schemes/majhi-ladki-bahin-yojana/', 'English scheme page'],
    ['mr/schemes/ayushman-vay-vandana-card/', 'Marathi scheme page'],
    ['hi/problems/power-cut-or-electricity-bill/', 'Hindi problem page']]) {
    for (const dark of [false, true]) {
      const name = `${label}, ${size}${dark ? ', dark mode' : ''}`, p = await open(path, { ...view, dark });
      await axe(p, name);
      if (view.mobile) await fits(p, name);
      check(p.errors.length == 0, `Script errors on ${name}: ${p.errors.join(' | ')}`); await p.close();
    }
  }
  await keyboard(view, size);
}
for (const [path, label] of [['en/', 'English main page'], ['mr/', 'Marathi main page'], ['hi/schemes/mahatma-jyotirao-phule-jan-arogya-yojana/', 'Hindi scheme page']]) {
  const p = await open(path, NARROW);
  for (const t of path.endsWith('/') && path.length == 3 ? TABS : [null]) {
    if (t) await p.ev(show(t));
    await axe(p, `${label}, 320px${t ? ', ' + t + ' tab' : ''}`); await fits(p, `${label}, 320px${t ? ', ' + t + ' tab' : ''}`);
  }
  await p.close();
}
await languageOnScreen('mr');
await languageOnScreen('hi');
await backToEnglish();
ws.close();

console.log(`${checks - failures.length} of ${checks} browser checks passed in ${((Date.now() - started) / 1000).toFixed(1)}s`);
for (const f of failures) console.log('FAIL ' + f);
process.exit(failures.length ? 1 : 0);
