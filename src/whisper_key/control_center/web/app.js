// app.js
// The app window. Every page is a function that asks the app for data and builds
// its elements. Dictated text is only ever inserted as plain text, never as HTML.

const [key, firstPage] = location.hash.slice(1).split('/');
const main = document.getElementById('page');
const root = document.documentElement;

let status = null;
let llm = null;
let page = null;
let leavePage = null;       // clean-up of the open page, such as stopping a meter

// ── talking to the app ──

async function call(method, name, data = {}) {
  const query = method === 'GET' && Object.keys(data).length ? '?' + new URLSearchParams(data) : '';
  const answer = await fetch(`/api/${name}${query}`, {
    method,
    headers: { 'X-Mindwire-Key': key },
    body: method === 'POST' ? JSON.stringify(data) : undefined,
  });
  const result = await answer.json();
  if (!answer.ok) throw new Error(result.error || 'Something went wrong.');
  return result;
}
const get = (name, data) => call('GET', name, data);
const post = (name, data) => call('POST', name, data);

let toastTimer;
function toast(message, bad = false) {
  const box = document.getElementById('toast');
  box.textContent = message;
  box.className = bad ? 'show bad' : 'show';
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { box.className = ''; }, bad ? 5000 : 1800);
}

// Runs an action for a button and shows what went wrong, if anything.
async function attempt(action, done) {
  try {
    const result = await action();
    if (done) toast(done);
    return result;
  } catch (error) {
    toast(error instanceof TypeError ? 'Mindwire is not answering. Is it still running?' : error.message, true);
    return null;
  }
}

// ── building elements ──

function h(tag, properties, ...children) {
  const element = document.createElement(tag);
  for (const [name, value] of Object.entries(properties || {})) {
    if (value === undefined || value === null || value === false) continue;
    if (name.startsWith('on')) element.addEventListener(name.slice(2), value);
    else if (name === 'style') Object.assign(element.style, value);
    else if (name === 'value' || name === 'checked') element[name] = value;
    else element.setAttribute(name, value === true ? '' : value);
  }
  element.append(...children.flat(3).filter((child) => child !== null && child !== undefined && child !== false));
  return element;
}

function button(label, onclick, kind = '') {
  return h('button', { class: `btn ${kind}`, type: 'button', onclick }, label);
}

// The first click asks, the second one does it.
function sureButton(label, question, action, kind = 'quiet danger') {
  let armed = false;
  const element = button(label, () => {
    if (armed) return action();
    armed = true;
    element.textContent = question;
    setTimeout(() => { armed = false; element.textContent = label; }, 3500);
  }, kind);
  return element;
}

function textInput(value, properties = {}) {
  return h('input', { type: 'text', value, spellcheck: 'false', autocomplete: 'off', ...properties });
}

function textArea(value, properties = {}) {
  return h('textarea', { value, spellcheck: 'false', autocomplete: 'off', ...properties });
}

function select(options, value, onchange, label) {
  const element = h('select', { 'aria-label': label, onchange: () => onchange(element.value) },
    options.map(([id, name]) => h('option', { value: id }, name)));
  element.value = value;
  return element;
}

const KEY_NAMES = {
  ctrl: 'Ctrl', capslock: 'Caps Lock', caps_lock: 'Caps Lock', win: 'Win', alt: 'Alt', shift: 'Shift', esc: 'Esc',
  left_control: 'Left Ctrl', right_control: 'Right Ctrl', left_alt: 'Left Alt', right_alt: 'Right Alt',
  left_shift: 'Left Shift', right_shift: 'Right Shift', page_up: 'Page Up', page_down: 'Page Down',
};
const keyName = (name) => KEY_NAMES[name] || name.replaceAll('_', ' ').replace(/^./, (c) => c.toUpperCase());
function keys(shortcut) {
  return h('span', { class: 'keys' }, String(shortcut).split('+').map((name) => h('kbd', null, keyName(name))));
}

// Spoken against typed: cut words are struck through, new ones are marked.
function difference(parts) {
  return parts.map((part) => part.kind === 'same' ? part.text
    : h(part.kind === 'cut' ? 'del' : 'ins', { class: part.kind }, part.text.trimEnd())).flatMap((node, i) =>
    parts[i].kind === 'same' ? [node] : [node, /\s$/.test(parts[i].text) ? ' ' : '']);
}

async function copy(text) {
  await attempt(async () => {
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      // Refused, for example by a company policy: copy the way old pages did.
      const box = textArea(text, { class: 'offscreen' });
      document.body.append(box);
      box.select();
      const copied = document.execCommand('copy');
      box.remove();
      if (!copied) throw new Error('Windows did not allow copying. Select the text and press Ctrl+C.');
    }
  }, 'Copied');
}

function plural(count, word) {
  return `${count.toLocaleString('en')} ${word}${count === 1 ? '' : 's'}`;
}

function dayName(timestamp) {
  const day = new Date(timestamp);
  const days = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(timestamp).setHours(0, 0, 0, 0)) / 864e5);
  if (days === 0) return 'Today';
  if (days === 1) return 'Yesterday';
  return day.toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' });
}
const clock = (timestamp) => new Date(timestamp).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' });

function sheet(title, intro, ...sections) {
  return h('div', { class: 'sheet' }, h('header', { class: 'head' }, h('h1', null, title), intro && h('p', { class: 'dim' }, intro)), sections);
}

function section(title, ...content) {
  return h('section', { class: 'section' }, title && h('h2', null, title), content);
}

// ── rail ──

const ACTIVITY = {
  idle: 'Ready', recording: 'Listening', processing: 'Thinking', model_loading: 'Loading model',
  paused: 'Paused', closed: 'Not running',
};

function drawRail() {
  document.getElementById('nav').replaceChildren(...Object.entries(PAGES).map(([id, { name }]) =>
    h('button', { type: 'button', 'aria-current': id === page && 'page', onclick: () => show(id) }, name)));
  if (!status) return;
  document.body.dataset.activity = status.activity;
  const paused = status.activity === 'paused';
  document.getElementById('rail-status').replaceChildren(
    h('div', { class: 'live' }, h('span', { class: 'dot' }), ACTIVITY[status.activity]),
    status.running && !paused ? keys(status.shortcut) : '',
    status.running ? h('div', null, button(paused ? 'Resume' : 'Pause', async () => {
      await attempt(() => post('pause'));
      refreshStatus();
    })) : '',
  );
}

function applyLook({ accent, theme }) {
  if (accent) root.style.setProperty('--accent', accent);
  const light = theme === 'light' || (theme === 'system' && matchMedia('(prefers-color-scheme: light)').matches);
  root.dataset.theme = light ? 'light' : 'dark';
}

async function refreshStatus() {
  const before = status;
  try {
    status = await get('status');
  } catch {
    status = before && { ...before, activity: 'closed', running: false };
  }
  if (!status) return;
  applyLook(status.appearance);
  if (!before || before.activity !== status.activity || before.shortcut !== status.shortcut) {
    drawRail();
    PAGES[page]?.onStatus?.(before);
  }
  if (status.show_page) show(status.show_page);
}

// ── home ──

const STEP_NAMES = {
  inline_formatting: 'Your fixes and spoken punctuation', strip_filler_words: 'Filler words',
  collapse_repeats: 'Repeated words', strip_trailing_period: 'Full stop at the end',
  capitalize_first: 'Capital letters', ensure_punctuation: 'Punctuation',
};

const LLM_STATES = {
  off: 'Ollama is not running. Everything works except corrections like “Monday, sorry, Tuesday”.',
  missing: 'This model is not downloaded.',
  asleep: 'Asleep. It wakes up at your next correction, which takes a few seconds.',
  ready: 'Awake',
};

function heroText() {
  const listening = status.mode === 'toggle' ? 'Press the shortcut again when you are done.' : 'Let go when you are done.';
  const start = status.mode === 'toggle'
    ? ['Press ', keys(status.shortcut), ' anywhere and talk. Press it again to stop.']
    : ['Hold ', keys(status.shortcut), ' anywhere and talk. Let go to stop.'];
  return {
    idle: start, recording: [listening], processing: ['Turning speech into clean text.'],
    model_loading: ['The speech model is loading. This can take a minute.'],
    paused: ['Shortcuts are off, so other programs can use the same keys.'],
    closed: ['Start Mindwire to dictate. You can still change settings here.'],
  }[status.activity];
}

function hero() {
  return h('header', { class: 'hero' },
    h('h1', null, h('span', { class: 'voice', 'aria-hidden': 'true' }, ...'12345'.split('').map(() => h('i'))), ACTIVITY[status.activity]),
    h('p', null, heroText()));
}

function numbers({ week, streak, days }) {
  const most = Math.max(1, ...days.map((day) => day.words));
  return section('Last 7 days', h('div', { class: 'numbers' },
    h('div', { class: 'number' }, h('b', null, week.words.toLocaleString('en')), h('span', null, 'words')),
    h('div', { class: 'number' }, h('b', null, `${week.minutes_saved} min`), h('span', { title: 'Compared with typing 40 words a minute' }, 'saved over typing')),
    h('div', { class: 'number' }, h('b', null, streak), h('span', null, streak === 1 ? 'day in a row' : 'days in a row')),
    h('div', null,
      h('div', { class: 'days', role: 'img', 'aria-label': 'Words per day in the last 14 days' }, days.map((day) =>
        h('i', { class: day.words && 'on', style: { height: `${day.words / most * 100}%` }, title: `${dayName(day.date + 'T00:00')}: ${plural(day.words, 'word')}` }))),
      h('span', { class: 'dim' }, '14 days'))));
}

function lastDictation(last) {
  return section('Last dictation',
    h('p', { class: last.text.length > 320 ? 'spoken long' : 'spoken' }, difference(last.parts)),
    h('div', { class: 'meta' },
      h('span', null, [last.app, `${dayName(last.time)} ${clock(last.time)}`].filter(Boolean).join(', ')),
      h('span', null, plural(last.words, 'word')),
      last.cut ? h('span', null, `${last.cut} cut`) : null,
      h('span', { class: 'actions' },
        button('Copy', () => copy(last.text), 'quiet'),
        last.spoken !== last.text && button('Copy as spoken', () => copy(last.spoken), 'quiet'))));
}

function firstSteps() {
  return section('Your first dictation', h('ol', { class: 'start' },
    h('li', null, h('span', null, 'Click into any text field: a chat, an email, a document.')),
    h('li', null, h('span', null, ...heroText())),
    h('li', null, h('span', null, 'Try it with a mistake in it: “Let’s meet on Monday, sorry, Tuesday.” Only Tuesday gets typed.'))));
}

function explainStep(step) {
  if (step.step !== 'ai') return h('li', null, h('span', null, STEP_NAMES[step.step] || step.step), h('span', null, difference(step.parts)));
  const text = {
    not_needed: 'Not asked. There was no “sorry”, “I mean” or “no wait” in the text.',
    asleep: 'The model was asleep and is waking up. One moment.',
    no_answer: 'The model did not answer in time, so your words stayed as they were.',
  }[step.status];
  if (text) return h('li', null, h('span', null, 'Language model'), h('span', { class: 'dim' }, text));
  const changed = step.before !== step.after;
  const suggestion = step.proposal.trim().replace(/\.$/, '');
  return h('li', null, h('span', null, `Language model, asked because of “${step.cue}”`), h('div', null,
    h('p', null, difference(step.parts)),
    h('p', { class: 'dim' }, changed ? `It suggested “${suggestion}”. Only the correction was accepted.`
      : `It suggested “${suggestion}”. That was not a correction, so nothing changed.`)));
}

function tryCleaning() {
  const input = textArea('Um, so let’s let’s meet on Monday, sorry, on Tuesday at at five', { 'aria-label': 'Text to clean', rows: 2 });
  const output = h('div', { 'aria-live': 'polite' });
  let retry;
  const run = button('Clean it', () => clean(3), 'main');
  async function clean(tries) {
    clearTimeout(retry);
    run.disabled = true;
    const answer = await attempt(() => post('cleaning/try', { text: input.value }));
    run.disabled = false;
    if (!answer) return;
    output.replaceChildren(h('p', { class: 'result' }, answer.result),
      h('ul', { class: 'steps', style: { marginTop: '14px' } }, answer.steps.map(explainStep),
        !answer.steps.length && h('li', null, h('span', null, 'Nothing to clean'), '')));
    // The model needs a few seconds to wake up. Finish the example by itself then.
    if (tries && answer.steps.some((step) => step.status === 'asleep')) retry = setTimeout(() => clean(tries - 1), 3000);
    refreshLlm();
  }
  return section('Try the cleaning', h('p', { class: 'dim' }, 'Type it the way you would say it, and see what each step does.'), input, h('div', null, run), output);
}

function engines() {
  const speech = `${status.speech.model} on the ${status.speech.device === 'cuda' ? 'graphics card' : 'processor'}`;
  const languageText = !llm ? 'Checking' : !llm.enabled ? 'Turned off in the settings.' : LLM_STATES[llm.state];
  return section('The two models',
    h('div', { class: 'setting' }, h('div', null, 'Speech to text', h('div', { class: 'dim' }, speech)), button('Change', () => show('settings'), 'quiet')),
    h('div', { class: 'setting' }, h('div', null, 'Corrections', h('div', { class: 'dim' }, `${llm?.model || 'Language model'}. ${languageText}`)),
      llm?.enabled && llm.state === 'asleep' ? button('Wake it up', () => attempt(() => post('llm/wake'), 'Waking up')) : button('Change', () => show('settings'), 'quiet')));
}

async function homePage() {
  const data = await get('home');
  const top = h('div', null, hero());
  const last = h('div', null);
  const bottom = h('div', null, engines());
  const drawLast = (home) => last.replaceChildren(h('div', { class: 'sheet' },
    home.last ? lastDictation(home.last) : home.insights.total.dictations ? '' : firstSteps(),
    home.insights.total.dictations ? numbers(home.insights) : ''));
  drawLast(data);

  PAGES.home.onStatus = async (before) => {
    top.replaceChildren(hero());
    if (before && status.activity === 'idle') drawLast(await get('home'));
  };
  PAGES.home.onLlm = () => bottom.replaceChildren(engines());
  return h('div', { class: 'sheet' }, top, last, tryCleaning(), bottom);
}

// ── history ──

async function historyPage() {
  const list = h('div', { class: 'entries' });
  const count = h('span', { class: 'dim' });
  let query = '', changedOnly = false, shown = 0, lastDay = null, request = 0;

  function entry(item) {
    const row = h('article', { class: 'entry' },
      h('div', { class: 'when' }, clock(item.time), h('br'), item.app),
      h('div', null, h('div', { class: 'said' }, difference(item.parts)),
        h('div', { class: 'actions' },
          button('Copy', () => copy(item.text), 'quiet'),
          item.spoken !== item.text && button('Copy as spoken', () => copy(item.spoken), 'quiet'),
          sureButton('Delete', 'Click again to delete', async () => {
            if (await attempt(() => post('history/delete', { id: item.id }), 'Deleted')) row.remove();
          }))));
    return row;
  }

  async function load(more = false) {
    const mine = ++request;
    const answer = await attempt(() => get('history', { query, changed_only: changedOnly ? '1' : '', offset: more ? shown : 0 }));
    if (!answer || mine !== request) return;       // a newer search is on its way
    if (!more) { list.replaceChildren(); shown = 0; lastDay = null; }
    list.querySelector('.more')?.remove();
    for (const item of answer.entries) {
      const day = dayName(item.time);
      if (day !== lastDay) list.append(h('div', { class: 'day' }, day));
      lastDay = day;
      list.append(entry(item));
    }
    shown += answer.entries.length;
    count.textContent = plural(answer.total, 'dictation');
    if (shown < answer.total) list.append(h('div', { class: 'more' }, button('Show more', () => load(true))));
    if (!answer.total) {
      list.append(h('p', { class: 'empty' }, query || changedOnly ? 'Nothing matches.'
        : answer.enabled ? 'Your dictations will show up here.' : 'History is turned off in the settings.'));
    }
  }

  let timer;
  const search = h('input', {
    type: 'search', placeholder: 'Search words or an app', 'aria-label': 'Search', spellcheck: 'false', autocomplete: 'off',
    style: { flex: '1' }, oninput: () => { clearTimeout(timer); timer = setTimeout(() => { query = search.value; load(); }, 160); },
  });
  await load();
  PAGES.history.onStatus = (before) => { if (before?.activity === 'processing' && !shownSearch()) load(); };
  const shownSearch = () => query || changedOnly;

  return sheet('History', 'Everything you dictated, stored only on this computer. Struck words were said but not typed.',
    h('div', { class: 'row' }, search,
      h('label', { class: 'row' }, h('input', { type: 'checkbox', class: 'switch', onchange: (event) => { changedOnly = event.target.checked; load(); } }), 'Only with cuts')),
    list,
    h('div', { class: 'spread' }, count, sureButton('Delete everything', 'Click again to delete all dictations', async () => {
      if (await attempt(() => post('history/clear'), 'History is empty')) load();
    })));
}

// ── words ──

async function wordsPage() {
  let { names, fixes } = await get('words');
  const chips = h('div', { class: 'chips' });
  const rows = h('div', { class: 'section' });

  async function saveNames(next) {
    const answer = await attempt(() => post('words/names', { names: next }), 'Saved');
    if (answer) { names = answer.names; drawNames(); }
  }
  function drawNames() {
    chips.replaceChildren(...names.map((name) => h('span', { class: 'chip' }, name,
      h('button', { type: 'button', 'aria-label': `Remove ${name}`, onclick: () => saveNames(names.filter((n) => n !== name)) }, '×'))));
  }
  const nameInput = textInput('', { placeholder: 'A name or term, such as Siobhan', 'aria-label': 'New name', style: { flex: '1' } });
  const addName = (event) => {
    event.preventDefault();
    if (nameInput.value.trim()) saveNames([...names, ...nameInput.value.split(',')]);
    nameInput.value = '';
  };

  async function saveFixes() {
    const complete = fixes.filter((fix) => fix.phrase.trim());
    await attempt(() => post('words/fixes', { fixes: complete }), 'Saved');
  }
  function fixRow(fix) {
    const change = (field) => (event) => { fix[field] = event.target.value; if (fix.phrase.trim()) saveFixes(); };
    const row = h('div', { class: 'fix' },
      textInput(fix.phrase, { placeholder: 'It hears', 'aria-label': 'It hears', onchange: change('phrase') }),
      h('span', { class: 'dim' }, 'write'),
      textInput(fix.replacement, { placeholder: 'You mean', 'aria-label': 'You mean', onchange: change('replacement') }),
      button('Remove', () => { fixes = fixes.filter((f) => f !== fix); row.remove(); if (fix.phrase.trim()) saveFixes(); }, 'quiet'));
    return row;
  }
  const addFix = () => {
    const fix = { phrase: '', replacement: '' };
    fixes.push(fix);
    rows.append(fixRow(fix));
    rows.lastChild.querySelector('input').focus();
  };

  drawNames();
  rows.append(...fixes.map(fixRow));
  return sheet('Words', 'Teach Mindwire the names it gets wrong.',
    section('Names to listen for', h('p', { class: 'dim' }, 'The speech model gets this list before every dictation. Keep it to words it really misses.'),
      chips, h('form', { class: 'row', onsubmit: addName }, nameInput, h('button', { class: 'btn main' }, 'Add'))),
    section('Always replace', h('p', { class: 'dim' }, 'For a word that still comes out wrong. Whole words only, capital letters do not matter.'),
      rows, h('div', null, button('Add a replacement', addFix))));
}

// ── shortcuts ──

// A button that shows the keys and records new ones when clicked.
function shortcutPicker(value, save, { optional = true, label = 'Shortcut' } = {}) {
  const box = h('span', { class: 'row' });
  let waiting = false;
  async function record() {
    if (waiting) { post('shortcut/cancel'); return; }
    waiting = true;
    draw();
    const answer = await attempt(() => post('shortcut/record'));
    waiting = false;
    if (answer?.shortcut && await save(answer.shortcut) !== false) value = answer.shortcut;
    draw();
  }
  function draw() {
    box.replaceChildren(
      h('button', { type: 'button', class: waiting ? 'recorder waiting' : 'recorder', 'aria-label': `${label}, change`, onclick: record },
        waiting ? 'Press the keys now' : value ? keys(value) : h('span', { class: 'dim' }, 'Set a shortcut')),
      optional && value && !waiting ? button('Clear', async () => { if (await save('') !== false) { value = ''; draw(); } }, 'quiet') : '');
  }
  draw();
  return box;
}

// ── rewrites ──

async function rewritesPage() {
  let rewrites = (await get('rewrites')).rewrites.map((item) => ({ ...item, original: item.name }));
  const list = h('div', null);

  async function saveAll(next, message = 'Saved') {
    const answer = await attempt(() => post('rewrites', { rewrites: next }), message);
    if (answer) rewrites = answer.rewrites.map((item) => ({ ...item, original: item.name }));
    return Boolean(answer);
  }

  function editor(item, isNew = false) {
    const draft = { ...item };
    const sample = textArea('hey can u send me the numbers by friday, need them for the board thing', { 'aria-label': 'Sample text', rows: 2 });
    const output = h('p', { class: 'result', 'aria-live': 'polite' });
    const tryIt = button('Try it', async () => {
      tryIt.disabled = true;
      output.textContent = 'Thinking';
      const answer = await attempt(() => post('rewrites/try', { prompt: draft.prompt, text: sample.value }));
      output.textContent = answer?.result || '';
      tryIt.disabled = false;
    });
    const save = async () => {
      const next = isNew ? [...rewrites, draft] : rewrites.map((r) => (r.original === item.original ? draft : r));
      if (await saveAll(next)) draw(draft.name);
    };
    return h('div', { class: 'form' },
      h('label', { class: 'field' }, h('span', null, 'Name'), textInput(draft.name, { oninput: (e) => { draft.name = e.target.value; } })),
      h('label', { class: 'field' }, h('span', null, 'What the model should do'), textArea(draft.prompt, { rows: 5, oninput: (e) => { draft.prompt = e.target.value; } })),
      h('div', { class: 'field' }, h('span', null, 'Shortcut'), shortcutPicker(draft.hotkey, (value) => { draft.hotkey = value; })),
      h('label', { class: 'field' }, h('span', null, 'Try it on this text'), sample),
      h('div', { class: 'row' }, tryIt), output,
      h('div', { class: 'row' }, button('Save', save, 'main'),
        isNew ? button('Cancel', () => draw(), 'quiet') : sureButton('Delete', 'Click again to delete', async () => {
          if (await saveAll(rewrites.filter((r) => r.original !== item.original), 'Deleted')) draw();
        })));
  }

  function card(item, open) {
    const details = h('details', { class: 'item', open, ontoggle: () => {
      if (details.open && details.children.length === 1) details.append(editor(item));
    } }, h('summary', null, h('b', null, item.name[0].toUpperCase() + item.name.slice(1)), h('span', { class: 'dim' }, item.description),
      item.hotkey ? h('span', { class: 'end' }, keys(item.hotkey)) : ''));
    return details;
  }

  function draw(openName) {
    list.replaceChildren(...rewrites.map((item) => card(item, item.name === openName)));
  }
  draw();
  const add = () => {
    const details = h('details', { class: 'item', open: true }, h('summary', null, h('b', null, 'New rewrite')),
      editor({ name: '', description: '', hotkey: '', prompt: 'Rewrite the text below so that it … Keep the meaning. Output only the rewritten text.' }, true));
    list.append(details);
    details.querySelector('input').focus();
  };
  return sheet('Rewrites', 'Select text in any program and press a shortcut. The language model on this computer rewrites it in place.',
    section('By voice', h('p', null, 'Select text, hold ', status.rewrite_shortcut ? keys(status.rewrite_shortcut) : 'the rewrite shortcut from the settings',
      ', and say what you want: “make this shorter”, “translate to French”.')),
    section('Saved rewrites', list, h('div', null, button('Add a rewrite', add))));
}

// ── apps ──

const DELIVERY = [
  ['default', 'Like everywhere'], ['type', 'Type it'], ['send', 'Type it and press Enter'],
  ['copy', 'Only copy, I paste myself'], ['private', 'Private: only copy, keep no history'],
];

async function appsPage() {
  let { rules, open_apps: openApps } = await get('apps');
  const list = h('div', null);

  async function save(next, message = 'Saved') {
    const answer = await attempt(() => post('apps', { rules: next }), message);
    if (!answer) return false;
    ({ rules, open_apps: openApps } = answer);
    return true;
  }
  const indexed = () => rules.map((rule, index) => ({ index, ...rule }));
  async function change(index, changes) {
    return save(indexed().map((rule, i) => (i === index ? { ...rule, ...changes } : rule)));
  }

  function appAdder(add) {
    const input = textInput('', { placeholder: 'notepad.exe', list: 'open-apps', 'aria-label': 'Program' });
    return h('form', { class: 'row', onsubmit: (event) => { event.preventDefault(); if (input.value.trim()) add(input.value.trim()); } },
      input, h('button', { class: 'btn' }, 'Add program'));
  }
  const niceName = (exe) => exe.replace(/\.exe$/i, '').replace(/^./, (c) => c.toUpperCase());

  function card(rule, index, open) {
    const names = [...new Set(rule.apps.map(niceName))];
    const redraw = async (changes) => { if (await change(index, changes)) draw(index); };
    return h('details', { class: 'item', open }, h('summary', null,
      h('b', null, names.slice(0, 4).join(', ') + (names.length > 4 ? ` and ${names.length - 4} more` : '')),
      h('span', { class: 'end dim' }, DELIVERY.find(([id]) => id === rule.delivery)[1])),
      h('div', { class: 'form' },
        h('div', { class: 'chips' }, rule.apps.map((app) => h('span', { class: 'chip' }, app,
          rule.apps.length > 1 ? h('button', { type: 'button', 'aria-label': `Remove ${app}`, onclick: () => redraw({ apps: rule.apps.filter((a) => a !== app) }) }, '×') : ''))),
        appAdder((app) => redraw({ apps: [...rule.apps, app] })),
        h('label', { class: 'field' }, h('span', null, 'After a dictation'), select(DELIVERY, rule.delivery, (delivery) => redraw({ delivery }), 'After a dictation')),
        h('label', { class: 'field' }, h('span', null, 'Hint for the speech model: what do you write here?'),
          textInput(rule.hint, { placeholder: 'Casual chat message', onchange: (event) => change(index, { hint: event.target.value }) })),
        h('label', { class: 'row' }, h('input', { type: 'checkbox', class: 'switch', checked: rule.plain, onchange: (event) => change(index, { plain: event.target.checked }) }),
          'No added capital letter or full stop'),
        h('div', null, sureButton('Delete rule', 'Click again to delete', async () => { if (await save(indexed().filter((_, i) => i !== index), 'Deleted')) draw(); }))));
  }
  function draw(open) { list.replaceChildren(...rules.map((rule, index) => card(rule, index, index === open))); }
  draw();

  return sheet('Apps', 'Dictation can behave differently in each program. The first rule that matches counts.',
    h('datalist', { id: 'open-apps' }, openApps.map((app) => h('option', { value: app }))),
    section('Rules', list),
    section('New rule', h('p', { class: 'dim' }, 'Pick a program that is open now, or type its file name.'),
      appAdder(async (app) => { if (await save([...indexed(), { apps: [app], delivery: 'type', hint: '', plain: false }])) draw(rules.length - 1); })));
}

// ── settings ──

const SVG = 'http://www.w3.org/2000/svg';
function drawing(shapes) {
  const svg = document.createElementNS(SVG, 'svg');
  svg.setAttribute('viewBox', '0 0 72 28');
  for (const [tag, attributes] of shapes) {
    const shape = document.createElementNS(SVG, tag);
    for (const [name, value] of Object.entries(attributes)) shape.setAttribute(name, value);
    svg.append(shape);
  }
  return svg;
}
const STYLES = [
  ['bars', 'Bars', () => [3, 8, 14, 9, 5, 11, 16, 10, 6, 3].map((tall, i) => ['path', { d: `M${13.5 + i * 5} ${14 - tall / 2}v${tall}`, 'stroke-width': 2.4 }])],
  ['wave', 'Wave', () => [['path', { d: 'M12 14c4 0 4-7 8-7s5 14 9 14 5-15 9-15 5 13 9 13 4-5 13-5', 'stroke-width': 2 }]]],
  ['orb', 'Dot', () => [['circle', { cx: 36, cy: 14, r: 5.5, class: 'solid' }]]],
];
const SPOTS = ['top-left', 'top-center', 'top-right', 'bottom-left', 'bottom-center', 'bottom-right'];

async function settingsPage() {
  const data = await get('settings');
  const { values } = data;
  const notice = h('div', null);

  function drawNotice() {
    notice.replaceChildren(status?.restart_needed && status.running ? h('div', { class: 'notice' },
      'Some changes count after a restart.', button('Restart now', async () => {
        await attempt(() => post('restart'), 'Restarting. This window will close.');
        setTimeout(() => window.close(), 1500);
      }, 'main')) : '');
  }

  // Saves at once. Returns false when the app refused the value.
  async function set(path, value) {
    const answer = await attempt(() => post('settings', { path, value }), 'Saved');
    if (!answer) return false;
    values[path] = value;
    status.restart_needed = answer.restart_needed;
    drawNotice();
    return true;
  }

  const setting = (name, help, control) => h('div', { class: 'setting' }, h('div', null, name, help && h('div', { class: 'dim' }, help)), control);
  const toggle = (path, name, help) => {
    const box = h('input', { type: 'checkbox', class: 'switch', checked: values[path], 'aria-label': name, onchange: async () => {
      if (!await set(path, box.checked)) box.checked = values[path];
    } });
    return setting(name, help, box);
  };
  const choice = (path, name, help, options, convert = (v) => v) =>
    setting(name, help, select(options, values[path], (value) => set(path, convert(value)), name));
  const shortcut = (path, name, help, optional = true) =>
    setting(name, help, data.can_record_shortcuts ? shortcutPicker(values[path], (value) => set(path, value), { optional, label: name }) : keys(values[path] || 'none'));

  // ── voice ──
  const models = h('div', { class: 'section' });
  function drawModels(list) {
    const busy = list.some((model) => model.download === 'downloading');
    const chosen = list.find((model) => model.key === values['whisper.model']);
    const picker = select(list.map((m) => [m.key, m.label + (m.downloaded ? '' : ' (not downloaded)')]), chosen?.key, async (id) => {
      const model = list.find((m) => m.key === id);
      if (model.downloaded) { if (!await set('whisper.model', id)) picker.value = values['whisper.model']; refreshStatus(); return; }
      offer.replaceChildren(button(`Download ${id}`, async () => {
        await attempt(() => post('model/download', { model: id }), 'Downloading');
        watchDownload();
      }, 'main'), h('span', { class: 'dim' }, ' From Hugging Face. The only part that needs the internet.'));
    }, 'Speech model');
    const failed = list.find((model) => model.download === 'failed');
    const offer = h('div', { class: 'row' }, busy ? `Downloading ${list.find((m) => m.download === 'downloading').key}. This can take a few minutes.`
      : failed ? `${failed.key} could not be downloaded. Check the internet connection and try again.` : '');
    models.replaceChildren(setting('Speech model', 'Bigger models make fewer mistakes and take longer.', picker), offer);
  }
  let downloadTimer;
  function watchDownload() {
    clearInterval(downloadTimer);
    downloadTimer = setInterval(async () => {
      const list = (await get('settings')).speech_models;
      drawModels(list);
      if (!list.some((model) => model.download === 'downloading')) clearInterval(downloadTimer);
    }, 2500);
  }
  drawModels(data.speech_models);
  if (data.speech_models.some((model) => model.download === 'downloading')) watchDownload();

  const level = h('i');
  const meterTimer = status?.running && setInterval(async () => {
    if (document.hidden) return;
    try { level.style.transform = `scaleX(${Math.min(1, Math.sqrt((await get('level')).level * 14))})`; } catch { /* the app is closing */ }
  }, 150);
  const microphones = data.microphones.devices.length ? setting('Microphone', 'The bar moves while you dictate.', h('div', { class: 'field' },
    select(data.microphones.devices.map((d) => [d.id, d.name]), data.microphones.current, (id) => attempt(() => post('microphone', { id: Number(id) }), 'Saved'), 'Microphone'),
    h('div', { class: 'meter' }, level))) : null;

  // ── look ──
  const preview = () => { if (status?.running && values['overlay.enabled']) post('overlay/preview').catch(() => {}); };
  function pick(path, options, className, content, group) {
    const box = h('div', { class: className, role: 'group', 'aria-label': group });
    const draw = () => box.replaceChildren(...options.map((option) => h('button', {
      type: 'button', class: option.class, 'aria-label': option.name, title: option.name, 'aria-pressed': String(values[path] === option.id),
      onclick: async () => { if (await set(path, option.id)) { draw(); await refreshStatus(); preview(); } },
    }, content(option))));
    draw();
    return box;
  }
  const accents = pick('appearance.accent', Object.entries(data.accents).map(([id, color]) => ({ id, name: keyName(id), color, class: 'accent' })), 'pick',
    (option) => h('i', { style: { background: option.color } }), 'Colour');
  const styles = pick('overlay.style', STYLES.map(([id, name, shapes]) => ({ id, name, shapes, class: 'style' })), 'pick',
    (option) => [drawing(option.shapes()), option.name], 'Style');
  const spots = pick('overlay.position', SPOTS.map((id) => ({ id, name: keyName(id.replace('-', ' ')), class: id.startsWith('top') ? 'high' : 'low' })), 'screen', () => h('i'), 'Place on the screen');

  // ── language model ──
  const llmBox = h('div', null);
  function drawLlm() {
    const names = [...new Set([values['postprocess.ollama.model'], ...(llm?.models || [])])];
    llmBox.replaceChildren(setting('Language model', llm ? LLM_STATES[llm.state] : 'Checking Ollama',
      select(names.map((name) => [name, name]), values['postprocess.ollama.model'], async (value) => { await set('postprocess.ollama.model', value); refreshLlm(); }, 'Language model')));
  }
  drawLlm();
  PAGES.settings.onLlm = drawLlm;
  drawNotice();
  leavePage = () => { clearInterval(meterTimer); clearInterval(downloadTimer); post('shortcut/cancel').catch(() => {}); };

  const autostart = h('input', { type: 'checkbox', class: 'switch', checked: data.autostart, 'aria-label': 'Start with Windows', onchange: async () => {
    const answer = await attempt(() => post('autostart', { enabled: autostart.checked }), 'Saved');
    autostart.checked = answer ? answer.autostart : !autostart.checked;
  } });

  return sheet('Settings', 'Changes are saved right away.', notice,
    section('Voice', models,
      choice('whisper.language', 'Language you speak', 'Models that end in .en only know English.', data.languages),
      microphones,
      choice('whisper.device', 'Runs on', 'The graphics card is much faster, but needs NVIDIA. Counts after a restart.', [['cuda', 'Graphics card'], ['cpu', 'Processor']])),
    section('Shortcuts',
      shortcut('hotkey.recording_hotkey', 'Dictate', null, false),
      choice('hotkey.recording_mode', 'How it works', null, [['toggle', 'Press to start, press to stop'], ['push_to_talk', 'Hold while speaking']]),
      shortcut('hotkey.stop_key', 'Another key that stops', 'Works while you are dictating.', false),
      shortcut('hotkey.auto_send_key', 'Stop, type and press Enter', 'Sends a chat message in one go.'),
      shortcut('hotkey.cancel_combination', 'Throw away the recording'),
      shortcut('hotkey.rephrase_hotkey', 'Rewrite selected text by voice'),
      shortcut('hotkey.command_hotkey', 'Voice command'),
      shortcut('hotkey.pause_hotkey', 'Turn all shortcuts off and on')),
    section('Cleaning',
      toggle('postprocess.ollama.enabled', 'Corrections', '“Monday, sorry, Tuesday” becomes “Tuesday”. The model only suggests, and your other words cannot change.'),
      llmBox,
      choice('postprocess.ollama.keep_alive', 'Keep the model awake', 'Awake is faster, asleep frees memory.', [['5m', '5 minutes'], ['30m', '30 minutes'], [-1, 'Always']], (v) => (v === '-1' ? -1 : v)),
      toggle('postprocess.strip_filler_words', 'Remove filler words', 'Um, uh, erm, hmm.'),
      toggle('postprocess.collapse_repeats', 'Remove repeated words', '“We have we have a call” becomes “We have a call”.'),
      toggle('postprocess.inline_formatting', 'Spoken punctuation and your replacements', 'Say “new line” or “comma”.'),
      toggle('postprocess.capitalize_first', 'Start with a capital letter'),
      toggle('postprocess.ensure_punctuation', 'End with a full stop')),
    section('Look',
      setting('Colour', null, accents),
      choice('appearance.theme', 'This window', null, [['dark', 'Dark'], ['light', 'Light'], ['system', 'Like Windows']]),
      toggle('overlay.enabled', 'Show the status display', 'The small bar that appears while you talk.'),
      setting('Style', null, styles),
      setting('Place on the screen', null, spots),
      setting('Size', null, h('div', { class: 'row' },
        select([['small', 'Small'], ['normal', 'Normal'], ['large', 'Large']], values['overlay.size'], async (value) => { await set('overlay.size', value); preview(); }, 'Size'),
        status?.running ? button('Show me', preview) : ''))),
    section('Typing and sound',
      toggle('clipboard.auto_paste', 'Type the text for me', 'Off: the text is only copied, and you paste it.'),
      choice('clipboard.delivery_method', 'How it types', 'Pasting is quicker for long texts.', [['type', 'Key by key'], ['paste', 'Paste']]),
      toggle('audio.pause_media_on_record', 'Pause music while I talk'),
      toggle('audio_feedback.enabled', 'Sound when recording starts and stops'),
      toggle('audio_feedback.transcription_complete_enabled', 'Sound when the text is ready'),
      toggle('vad.vad_realtime_enabled', 'Stop by itself after silence', 'Counts after a restart.'),
      choice('vad.vad_silence_timeout_seconds', 'Silence before it stops', null,
        [...new Set([10, 20, 30, 60, 120, Number(values['vad.vad_silence_timeout_seconds'])])].sort((a, b) => a - b).map((s) => [s, `${s} seconds`]), Number)),
    section('Privacy and start',
      toggle('history.enabled', 'Keep a history', 'Stored only on this computer. Off: nothing new is saved.'),
      data.autostart === null ? null : setting('Start with Windows', null, autostart),
      setting('Settings folder', data.folder, button('Open', () => attempt(() => post('folder/open')))),
      setting('Start over', 'Puts all settings back. Your names, replacements and history stay.', sureButton('Reset settings', 'Click again to reset', async () => {
        if (await attempt(() => post('settings/reset'), 'Settings are back to the start')) { await refreshStatus(); show('settings'); }
      }))),
    h('p', { class: 'dim' }, `Mindwire ${status?.version || ''}`));
}

// ── navigation ──

const PAGES = {
  home: { name: 'Home', build: homePage },
  history: { name: 'History', build: historyPage },
  words: { name: 'Words', build: wordsPage },
  rewrites: { name: 'Rewrites', build: rewritesPage },
  apps: { name: 'Apps', build: appsPage },
  settings: { name: 'Settings', build: settingsPage },
};

async function show(id) {
  if (!PAGES[id]) id = 'home';
  leavePage?.();
  leavePage = null;
  page = id;
  history.replaceState(null, '', `#${key}/${id}`);
  drawRail();
  try {
    const content = await PAGES[id].build();
    if (page !== id) return;            // another page was opened meanwhile
    main.replaceChildren(content);
    scrollTo(0, 0);
  } catch (error) {
    if (page === id) main.replaceChildren(sheet(PAGES[id].name, null, h('p', { class: 'empty' }, error instanceof TypeError ? 'Mindwire is not answering. Start it again, then open this window from its icon.' : error.message)));
  }
}

async function refreshLlm() {
  try { llm = await get('llm'); } catch { return; }
  PAGES[page]?.onLlm?.();
}

await refreshStatus();
await show(firstPage || 'home');
refreshLlm();
setInterval(() => { if (!document.hidden) refreshStatus(); }, 1000);
setInterval(refreshStatus, 20000);      // also while hidden, so the app knows the window is open
setInterval(() => { if (!document.hidden) refreshLlm(); }, 10000);
document.addEventListener('visibilitychange', () => { if (!document.hidden) refreshStatus(); });
matchMedia('(prefers-color-scheme: light)').addEventListener('change', () => status && applyLook(status.appearance));
