"""Inline assets for the web workspace, hashed by the server's CSP."""

# Signalwork brand kit: the pine citation mark, reused for masthead and favicon.
APP_ICON = '<svg xmlns="http://www.w3.org/2000/svg" width="48" height="48" viewBox="0 0 48 48" role="img" aria-label="CiteNotch"><rect width="48" height="48" rx="10" fill="#216553"/><g transform="translate(4 4)"><g fill="none" stroke="#FFFFFF" stroke-width="2.8" stroke-linejoin="round" stroke-linecap="round"><path d="M11 8H6v24h5M29 8h5v24h-5M13 21l5 5 9-11"/></g></g></svg>'

STYLE = """
.saved-list { list-style: none; padding: 0; }
.saved-list li { border-top: 1px solid var(--line); padding: .85rem 0; overflow-wrap: anywhere; }
.saved-list p { margin: .25rem 0; }
.saved-form { padding: .85rem; background: var(--paper); border-radius: .45rem; }
.saved-form p { margin: .65rem 0; }
#save-status:empty { display: none; }
:root {
  /* Keep the paper palette when the device prefers dark mode. */
  color-scheme: only light;
  /* Shared Signalwork neutral and semantic roles, with CiteNotch’s pine accent. */
  --paper: #F6F5F1;
  --surface: #FFFFFF;
  --ink: #18211D;
  --muted: #515D56;
  --line: #DADDD6;
  --control-line: #69746D;
  --accent: #216553;
  --accent-hover: #164F41;
  --accent-ink: #164F41;
  --accent-soft: #E4F1EB;
  --on-accent: #FFFFFF;
  --verified: #1D6148;
  --verified-bg: #E4F2E9;
  --review: #754600;
  --review-bg: #FFF0D7;
  --flag: #8E302B;
  --flag-bg: #FBE9E7;
  --font-ui: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
  --editorial: Georgia, "Times New Roman", serif;
  --data: ui-monospace, SFMono-Regular, Consolas, monospace;
  --control-radius: 6px;
  --panel-radius: 12px;
  --target: 44px;
  font: 16px/1.55 var(--font-ui);
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--paper); color: var(--ink); }
a { color: var(--accent-ink); text-underline-offset: .2em; }
button, input, textarea, select { font: inherit; }
button, select, .button {
  display: inline-block; min-height: var(--target); padding: .5rem .875rem; border: 1px solid var(--control-line);
  border-radius: var(--control-radius); background: var(--surface); color: var(--ink);
}
button, select { cursor: pointer; }
button:hover, .button:hover { border-color: var(--accent); }
button:disabled { opacity: .65; cursor: wait; }
button[type=submit], form:not(#brief) > div > button, .primary {
  color: var(--on-accent); background: var(--accent); border-color: var(--accent); font-weight: 700;
}
button[type=submit]:hover, form:not(#brief) > div > button:hover { background: var(--accent-hover); }
:focus-visible { outline: 3px solid var(--accent-ink); outline-offset: 3px; }
[hidden] { display: none !important; }
.skip { position: absolute; left: 1rem; top: -5rem; z-index: 1; background: var(--surface); padding: .5rem; }
.skip:focus { top: .5rem; }
.masthead { background: var(--surface); border-bottom: 1px solid var(--line); }
.masthead-inner, main { width: min(100% - 2.5rem, 72rem); margin-inline: auto; }
.masthead-inner { min-height: 4.4rem; display: flex; align-items: center; justify-content: space-between; gap: 1rem; }
.brand { display: inline-flex; align-items: center; gap: .55rem; text-decoration: none; font-weight: 800; color: var(--ink); }
.brand-mark { display: block; flex: none; }
nav { display: flex; flex-wrap: wrap; align-items: center; gap: .55rem 1.2rem; }
nav a { text-decoration: none; }
nav a:hover { text-decoration: underline; }
nav [aria-current=page] { font-weight: 800; text-decoration: underline; }
main { padding-block: clamp(1.8rem, 5vw, 4.5rem); }
h1, h2, h3, p { margin: 0 0 .8rem; }
h1, h2 { font-family: var(--editorial); font-weight: 500; line-height: 1.1; letter-spacing: -.035em; }
h1 { font-size: clamp(2.4rem, 6vw, 4.75rem); }
h2 { font-size: clamp(1.6rem, 3vw, 2.5rem); }
h3 { font-size: 1.06rem; line-height: 1.35; }
.lead { font-size: 1.11rem; max-width: 50ch; color: var(--muted); margin-bottom: 1.8rem; }
.panel, .page-card {
  background: var(--surface); border: 1px solid var(--line); border-radius: var(--panel-radius);
  padding: clamp(1rem, 3vw, 1.75rem);
}
.page-card { max-width: 40rem; }
.admin-page .page-card { max-width: none; }
.brief-page { padding-block-start: clamp(1.4rem, 4vw, 2.75rem); }
.brief-page h1 { font-size: clamp(2rem, 4.3vw, 3.25rem); margin-bottom: .55rem; }
.brief-page .lead { margin-bottom: 1.25rem; }
/* The intake reads like a single sheet; the review keeps its full workspace width. */
.brief-page:has(#review-view[hidden]) { max-width: 42rem; padding-top: clamp(1.8rem, 6vw, 4.75rem); }
.intake-card { border-top: 3px solid var(--accent); padding: clamp(1rem, 4vw, 2rem); }
.intake-links { margin-top: .45rem; }
.quiet-action {
  border: 1px solid transparent; background: transparent; color: var(--accent-ink);
  padding-inline: 0; text-decoration: underline; text-underline-offset: .2em; font-weight: 650;
}
.quiet-action:hover { border-color: transparent; color: var(--accent); }
.file-button {
  position: relative; display: inline-flex; align-items: center; gap: .6rem;
  min-height: 3rem; padding: .6rem .9rem; margin: 0; border: 1px solid var(--accent);
  border-radius: var(--control-radius);
}
.file-button:hover { background: var(--accent-hover); }
.file-button:focus-within { outline: 3px solid var(--accent-ink); outline-offset: 3px; }
.brief-page .file-button input { position: absolute; inset: 0; width: 100%; height: 100%; opacity: 0; cursor: pointer; }
.brief-page #text { display: block; margin-top: .35rem; min-height: 11rem; }
.brief-page #count { font-variant-numeric: tabular-nums; }
#count[data-over-limit] { color: var(--flag); font-weight: 800; }
.brief-page #text-help, .brief-page #file-help { margin: .45rem 0 0; }
.sample-brief { border-top: 1px solid var(--line); margin-top: 1rem; padding-top: .45rem; }
.sample-brief summary {
  display: list-item; width: fit-content; min-height: var(--target); padding-block: .65rem;
  color: var(--accent-ink); font-weight: 750; cursor: pointer;
}
.sample-content { padding-top: .55rem; }
.sample-content h2 { font-size: 1.55rem; }
.sample-content dl { margin-block: .85rem; }
.sample-content dl > div { padding: .65rem .75rem; background: var(--paper); border-left: 2px solid var(--line); }
.sample-content dl > div + div { margin-top: .4rem; }
.sample-content dt { font-size: .82rem; font-weight: 750; }
.sample-content dd { margin: .25rem 0 0; font-family: var(--editorial); }
.sample-content del { background: var(--flag-bg); color: var(--flag); }
.sample-content ins { background: var(--verified-bg); color: var(--verified); }
.selected-file {
  display: flex; justify-content: space-between; align-items: center; gap: .6rem .9rem;
  flex-wrap: wrap; padding: .65rem .85rem; background: var(--accent-soft); border-radius: var(--control-radius);
}
.selected-file div { min-width: 0; overflow-wrap: anywhere; }
.selected-file span, .selected-file strong { display: block; }
.brief-actions { margin-top: 1rem; }
.brief-guardrails { margin: 1rem .15rem 0; }
.brief-guardrails p { margin-bottom: .45rem; }
.brief-guardrails strong { color: var(--ink); }
.hint { color: var(--muted); font-size: .92rem; }
.form-row, .report-bar, .filters { display: flex; gap: .65rem; align-items: center; flex-wrap: wrap; }
.form-row { justify-content: space-between; }
label { display: block; margin: .65rem 0 .25rem; font-weight: 700; }
.form-row label, .filters label { margin: 0; }
input:not([type=checkbox]):not([type=hidden]), textarea {
  width: 100%; padding: .7rem .8rem; border: 1px solid var(--control-line); border-radius: var(--control-radius);
  color: var(--ink); background: var(--surface);
}
textarea { min-height: 14rem; resize: vertical; }
textarea::placeholder { color: var(--muted); }
h4 { margin: .8rem 0 .3rem; }
input::file-selector-button { margin-right: .5rem; font: inherit; }
form:not(#brief) > div > button { margin-top: .9rem; margin-bottom: .65rem; }
#progress { margin: .8rem 0 0; }
#progress:empty { display: none; }
#progress[data-error], [role=alert] { color: var(--flag); background: var(--flag-bg); padding: .65rem .9rem; border-radius: .4rem; }
.workspace-notice, #baseline-control {
  border-block-start: 1px solid var(--line); padding-block: .6rem;
}
.workspace-notice { margin-bottom: .75rem; }
.workspace-notice p, .review-toolbar p { margin: 0; }
.review-toolbar { margin: .65rem 0 1rem; gap: .45rem 1rem; }
.review-toolbar > div { min-width: 0; flex: 1 1 14rem; }
.review-source { font: 600 .875rem/1.45 var(--data); overflow-wrap: anywhere; }
#review-stale { margin-top: .25rem; color: var(--review); }
#out { scroll-margin-top: 1rem; }
#out:empty, [role=status]:empty { display: none; }
#out { border-top: 3px solid var(--accent); }
.report-bar { justify-content: space-between; align-items: flex-end; gap: 1rem; margin-bottom: 1.15rem; }
.report-bar h2 { margin: .2rem 0 .45rem; }
.report-bar p { color: var(--muted); margin: 0; max-width: 58ch; }
.report-kicker {
  color: var(--accent-ink); font: 700 .75rem/1.4 var(--data);
  letter-spacing: .08em; text-transform: uppercase;
}
.metrics {
  display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); margin: 0 0 1.15rem;
  border-block: 1px solid var(--line); background: var(--paper);
}
.metrics > div { display: flex; flex-direction: column; padding: .6rem clamp(.5rem, 2.5vw, 1rem); }
.metrics > div + div { border-inline-start: 1px solid var(--line); }
.metrics dt { font-size: .85rem; color: var(--muted); overflow-wrap: anywhere; }
.metrics dd { order: -1; margin: 0 0 .15rem; font: 1.55rem/1.25 var(--data); }
.filters { padding: .15rem 0 .8rem; }
.filters .hint { margin-inline-start: auto; }
.findings-list { border-top: 1px solid var(--line); }
.findings-list:empty { display: none; }
.finding {
  border-bottom: 1px solid var(--line);
  padding: .85rem clamp(.15rem, 1.3vw, .9rem); overflow-wrap: anywhere;
}
.finding-header { display: flex; flex-wrap: wrap; align-items: baseline; gap: .3rem .9rem; }
.finding h3 { font: 600 clamp(1.13rem, 2vw, 1.34rem)/1.3 var(--editorial); margin: 0; }
.finding-meta { display: flex; align-items: baseline; flex-wrap: wrap; gap: .25rem .65rem; }
.finding-reason { margin: .4rem 0 0; max-width: 76ch; color: var(--muted); }
.finding-evidence { margin-top: .55rem; }
.report-footnote { margin: .85rem 0 0; }
.ok { --tone: var(--verified); --tint: var(--verified-bg); }
.review { --tone: var(--review); --tint: var(--review-bg); }
.flag { --tone: var(--flag); --tint: var(--flag-bg); }
.badge {
  display: inline-block; color: var(--tone); background: var(--tint); font-weight: 700;
  font-size: .8125rem; padding: .12rem .42rem; border-radius: 3px;
}
summary { cursor: pointer; font-weight: 700; color: var(--accent-ink); }
.finding summary { min-height: var(--target); padding-block: .625rem; }
details { margin-top: .5rem; }
details > :nth-child(2) { margin-top: .5rem; }
blockquote { margin: .5rem 0; white-space: pre-wrap; overflow-wrap: anywhere; }
.wide { overflow-x: auto; margin-bottom: 1.25rem; }
table { border-collapse: collapse; width: 100%; }
td, th { text-align: left; padding: .6rem; border-bottom: 1px solid var(--line); }
td form { display: inline-block; margin: .15rem 0; }
.link { overflow-wrap: anywhere; }
.button { width: 100%; text-align: center; text-decoration: none; font-weight: 700; }
.evidence-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: .75rem; }
.evidence-pane {
  min-width: 0; background: var(--paper); border: 1px solid var(--line);
  border-radius: var(--panel-radius); padding: .875rem 1rem;
}
.evidence-pane h4 {
  margin: 0 0 .75rem; font: 700 .8125rem/1.45 var(--font-ui);
  letter-spacing: .045em; text-transform: uppercase;
}
.evidence-pane blockquote { font-family: var(--editorial); font-size: 1.0625rem; line-height: 1.5; }
.evidence-pane p, .evidence-pane blockquote:last-child { margin-bottom: 0; }
.evidence-pane p { color: var(--muted); }
.evidence-source { background: var(--surface); }
.evidence-source h4 { color: var(--accent-ink); }
.judgment-source { margin-bottom: .7rem; padding-bottom: .65rem; border-bottom: 1px solid var(--line); }
.judgment-source p { margin: .2rem 0 0; }
.judgment-source a { overflow-wrap: anywhere; }
.source-excerpt { margin: .7rem 0 0; }
.source-excerpt + .source-excerpt { border-top: 1px solid var(--line); padding-top: .7rem; }
.source-excerpt figcaption { margin-bottom: .25rem; }
.quote-changes { margin-bottom: .75rem; table-layout: fixed; }
.quote-changes caption { text-align: left; font-weight: 700; }
.quote-changes th { color: var(--muted); font-size: .8125rem; }
.quote-changes th, .quote-changes td { padding: .5rem; }
.quote-changes del, .quote-changes ins { padding: .1rem .2rem; text-decoration-thickness: .1em; }
.quote-changes del { color: var(--flag); background: var(--flag-bg); }
.quote-changes ins { color: var(--accent-ink); background: var(--accent-soft); }
.pdf-location { font-size: .84rem; color: var(--muted); }
.report-actions { display: flex; gap: .5rem .8rem; flex-wrap: wrap; align-items: flex-start; }
.report-options { position: relative; margin: 0; }
.report-options summary { min-height: var(--target); padding: .55rem .35rem; }
.report-options > div {
  position: absolute; z-index: 1; inset-inline-end: 0; min-width: max-content; margin-top: .1rem;
  border: 1px solid var(--control-line); border-radius: var(--control-radius); background: var(--surface);
  padding: .25rem; display: grid; gap: .2rem;
}
.report-options button { text-align: start; border-color: transparent; }
.report-options button:hover { background: var(--accent-soft); }
.report-actions #export-text { color: var(--on-accent); background: var(--accent); border-color: var(--accent); }
.report-actions #export-text:hover { background: var(--accent-hover); }
#baseline-control { margin: .65rem 0; }
#comparison { padding: .85rem; margin-bottom: .85rem; background: var(--paper); border-radius: .45rem; }
#comparison h3 { margin-bottom: .4rem; }
#comparison details { overflow-wrap: anywhere; }
#comparison ul { margin-bottom: .25rem; }
.review-entry { border-top: 1px solid var(--line); margin-top: 1rem; padding-top: .25rem; }
.review-entry[data-annotated] summary { color: var(--ink); }
.review-entry textarea { min-height: 5rem; }
.coverage-warning { color: var(--review); background: var(--review-bg); border-radius: .4rem; padding: .65rem .9rem; }
@media (max-width: 43rem) {
  .evidence-grid { grid-template-columns: minmax(0, 1fr); }
  .report-bar { align-items: flex-start; }
  .report-options > div { position: static; min-width: 0; }
  .filters .hint { margin-inline-start: 0; }
  .quote-changes td { min-width: 0; }
  .masthead-inner { align-items: flex-start; padding-block: .75rem; flex-direction: column; }
  nav { gap: .45rem .9rem; }
  td { min-width: 4rem; }
}
"""

SCRIPT = r"""
const form = document.getElementById('brief');
const out = document.getElementById('out');
const intake = document.getElementById('intake-view');
const title = intake.closest('main').querySelector('h1');
const review = document.getElementById('review-view');
const resume = document.getElementById('resume-review');
const resumeSummary = document.getElementById('resume-summary');
const source = document.getElementById('review-source');
const stale = document.getElementById('review-stale');
const viewReport = document.getElementById('view-report');
const editInput = document.getElementById('edit-input');
const progress = document.getElementById('progress');
const submit = document.getElementById('run');
const clear = document.getElementById('clear');
const actions = document.getElementById('brief-actions');
const text = document.getElementById('text');
const file = document.getElementById('file');
const count = document.getElementById('count');
const modes = document.getElementById('brief-modes');
const pasteMode = document.getElementById('mode-paste');
const uploadMode = document.getElementById('mode-upload');
const pastePanel = document.getElementById('paste-panel');
const uploadPanel = document.getElementById('upload-panel');
const filePicker = document.getElementById('file-picker');
const selectedFile = document.getElementById('selected-file');
const fileName = document.getElementById('file-name');
const removeFile = document.getElementById('remove-file');
let mode = 'upload';
const limit = Number(text.dataset.maxCharacters);
let characterCount = 0;
const number = new Intl.NumberFormat();
let exportData;
let snapshot;
let proof;
let savedReview;
let pdfUrl;
let reviewDirty = false;
let baseline;
let comparison;

const changeLabels = {
  improved: 'Now verified', added: 'New issues', persistent: 'Still flagged', missing: 'No longer detected'
};

function versionEntries(report) {
  return [
    ...report.findings.map(finding => ({
      key: JSON.stringify([finding.citation_key, finding.claim.citation.case_name.toLowerCase()]),
      wording: finding.claim.text.replace(/\s+/g, ' ').trim(),
      label: finding.claim.citation.raw,
      status: finding.status
    })),
    ...report.unchecked.map(reference => ({
      key: JSON.stringify(['unchecked', reference]),
      wording: '', label: reference, status: 'unchecked'
    }))
  ];
}

function groupUnmatched(entries, matched, identify) {
  const groups = new Map();
  entries.forEach((entry, index) => {
    if (matched.has(index)) return;
    const key = identify(entry);
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(index);
  });
  return groups;
}

function compareVersions(previous, current) {
  const beforeMatched = new Set();
  const afterMatched = new Set();
  const result = {improved: [], added: [], persistent: [], missing: []};

  function record(beforeIndex, afterIndex) {
    beforeMatched.add(beforeIndex);
    afterMatched.add(afterIndex);
    const before = previous[beforeIndex];
    const after = current[afterIndex];
    if (before.status === 'verified' && after.status === 'verified') return;
    const group = before.status === 'verified' ? 'added' : after.status === 'verified' ? 'improved' : 'persistent';
    result[group].push({label: after.label, before: before.status, after: after.status});
  }

  // Pair identical wording first. Repeated copies of the same finding are matched in document order.
  function exact(entry) { return JSON.stringify([entry.key, entry.wording]); }
  const oldExact = groupUnmatched(previous, beforeMatched, exact);
  const newExact = groupUnmatched(current, afterMatched, exact);
  for (const [key, oldIndices] of oldExact) {
    const newIndices = newExact.get(key) || [];
    for (let i = 0; i < Math.min(oldIndices.length, newIndices.length); i++) record(oldIndices[i], newIndices[i]);
  }

  // Pair edited wording only where the same citation has one unmatched finding on each side.
  const oldKeys = groupUnmatched(previous, beforeMatched, entry => entry.key);
  const newKeys = groupUnmatched(current, afterMatched, entry => entry.key);
  for (const [key, oldIndices] of oldKeys) {
    const newIndices = newKeys.get(key);
    if (oldIndices.length === 1 && newIndices?.length === 1) record(oldIndices[0], newIndices[0]);
  }

  previous.forEach((entry, index) => {
    if (!beforeMatched.has(index) && entry.status !== 'verified') {
      result.missing.push({label: entry.label, before: entry.status, after: ''});
    }
  });
  current.forEach((entry, index) => {
    if (!afterMatched.has(index) && entry.status !== 'verified') {
      result.added.push({label: entry.label, before: '', after: entry.status});
    }
  });
  return result;
}

function describeChange(entry) {
  return entry.label + ' (' + (entry.before || 'absent').replaceAll('_', ' ') +
    ' → ' + (entry.after || 'absent').replaceAll('_', ' ') + ')';
}

function showComparison() {
  comparison = undefined;
  const panel = out.querySelector('#comparison');
  if (!panel) return;
  const isBaseline = baseline?.hash === exportData.doc_sha256 && baseline.corpus_sha256 === exportData.corpus_sha256;
  const pin = out.querySelector('#pin-baseline');
  pin.disabled = isBaseline;
  pin.textContent = isBaseline ? 'Current baseline' : 'Use as baseline';
  panel.replaceChildren();
  panel.hidden = !baseline || isBaseline;
  if (panel.hidden) return;

  const groups = compareVersions(baseline.entries, versionEntries(exportData));
  const previousCorpus = baseline.corpus_sha256;
  const currentCorpus = exportData.corpus_sha256;
  const corpusNotice = !previousCorpus || !currentCorpus
    ? 'One review did not record a corpus snapshot. Differences may not come from draft edits.'
    : previousCorpus !== currentCorpus
      ? 'These checks used different corpus snapshots. Differences may come from the corpus, not the draft.'
      : '';
  comparison = {
    baseline_sha256: baseline.hash, groups,
    ...(previousCorpus ? {baseline_corpus_sha256: previousCorpus} : {}),
    ...(corpusNotice ? {corpus_notice: corpusNotice} : {}),
  };
  const heading = document.createElement('h3');
  heading.textContent = 'Changes since baseline';
  const hint = document.createElement('p');
  hint.className = 'hint';
  hint.textContent = 'An issue can disappear when a citation was edited, removed, or missed. Check the source before treating it as fixed.';
  panel.append(heading);
  if (corpusNotice) {
    const notice = document.createElement('p');
    notice.className = 'hint';
    const label = document.createElement('strong');
    label.textContent = corpusNotice;
    notice.append(label);
    panel.append(notice);
  }
  panel.append(hint);
  for (const [group, label] of Object.entries(changeLabels)) {
    const rows = groups[group];
    const details = document.createElement('details');
    const summary = document.createElement('summary');
    summary.textContent = label + ' · ' + number.format(rows.length);
    if (rows.length) {
      const list = document.createElement('ul');
      for (const row of rows) {
        const item = document.createElement('li');
        item.textContent = describeChange(row);
        list.append(item);
      }
      details.append(summary, list);
      panel.append(details);
    } else {
      const empty = document.createElement('div');
      empty.className = 'hint';
      empty.textContent = summary.textContent;
      panel.append(empty);
    }
  }
}

function updateBaseline() {
  document.getElementById('baseline-control').hidden = !baseline;
  document.getElementById('baseline-label').textContent = baseline
    ? 'Baseline ' + baseline.hash.slice(0, 12) + ' is set for this tab.' : '';
  showComparison();
}

document.getElementById('remove-baseline').addEventListener('click', () => {
  baseline = undefined;
  updateBaseline();
  (review.hidden ? submit : editInput).focus();
});

function message(content, error = false) {
  progress.toggleAttribute('data-error', error);
  progress.textContent = content;
}

function updateText() {
  characterCount = 0;
  for (const character of text.value) characterCount++;
  count.textContent = number.format(characterCount) + ' / ' + number.format(limit);
  count.toggleAttribute('data-over-limit', characterCount > limit);
}

function warnOnExit(event) {
  event.preventDefault();
  event.returnValue = true;
}

function setReviewDirty(dirty) {
  reviewDirty = dirty;
  if (dirty) window.addEventListener('beforeunload', warnOnExit);
  else window.removeEventListener('beforeunload', warnOnExit);
}

function confirmDiscard() {
  return !reviewDirty || window.confirm('Replace this report and discard its unsaved review decisions and notes?');
}

function showReview() {
  if (!exportData) return;
  intake.hidden = true;
  review.hidden = false;
  title.textContent = 'Review a brief';
  document.title = 'Review a brief | CiteNotch';
  title.setAttribute('tabindex', '-1');
  title.focus({preventScroll: true});
  window.scrollTo(0, 0);
}

function showIntake() {
  intake.hidden = false;
  review.hidden = true;
  title.textContent = 'Check citations in a brief';
  document.title = 'Check a brief | CiteNotch';
  (mode === 'paste' ? text : file.files.length ? removeFile : file).focus();
}

editInput.addEventListener('click', showIntake);
viewReport.addEventListener('click', showReview);

function clearReport() {
  setReviewDirty(false);
  out.replaceChildren();
  exportData = undefined;
  snapshot = undefined;
  proof = undefined;
  savedReview = undefined;
  comparison = undefined;
  resume.hidden = true;
  review.hidden = true;
  stale.hidden = true;
  if (pdfUrl) {
    URL.revokeObjectURL(pdfUrl);
    pdfUrl = undefined;
  }
  message('');
}

function inputChanged() {
  if (progress.hasAttribute('data-error')) message('');
  if (exportData) {
    stale.hidden = false;
    resumeSummary.textContent = 'The previous report is still available. It does not include your edits.';
  }
}

function selectMode(next) {
  mode = next;
  const uploads = mode === 'upload';
  pasteMode.hidden = !uploads;
  uploadMode.hidden = uploads;
  pastePanel.hidden = uploads;
  uploadPanel.hidden = !uploads;
  updateActions();
  if (progress.hasAttribute('data-error')) message('');
}

function updateActions() {
  actions.hidden = !(mode === 'upload' ? file.files.length : text.value.trim());
}

function updateFile() {
  const selected = file.files[0];
  const pickerHadFocus = document.activeElement === file;
  fileName.textContent = selected?.name || '';
  filePicker.hidden = Boolean(selected);
  selectedFile.hidden = !selected;
  updateActions();
  if (selected && pickerHadFocus) removeFile.focus();
}

pasteMode.addEventListener('click', () => {
  selectMode('paste');
  text.focus();
});
uploadMode.addEventListener('click', () => {
  selectMode('upload');
  (file.files.length ? removeFile : file).focus();
});
removeFile.addEventListener('click', () => {
  file.value = '';
  updateFile();
  inputChanged();
  file.focus();
});

text.addEventListener('input', () => {
  updateText();
  if (text.value) file.value = '';
  updateFile();
  inputChanged();
});
file.addEventListener('change', () => {
  if (file.files.length) text.value = '';
  updateText();
  updateFile();
  inputChanged();
});
form.addEventListener('reset', event => {
  if (!confirmDiscard()) {
    event.preventDefault();
    return;
  }
  clearReport();
  requestAnimationFrame(() => {
    selectMode('upload');
    updateText();
    updateFile();
    file.focus();
  });
});

out.addEventListener('change', event => {
  if (event.target.id !== 'report-filter') return;
  const filter = event.target.value;
  let visible = 0;
  const rows = out.querySelectorAll('[data-finding]');
  for (const row of rows) {
    const category = row.dataset.finding;
    row.hidden = filter === 'attention' ? category === 'ok' : filter !== 'all' && category !== filter;
    visible += Number(!row.hidden);
  }
  out.querySelector('#filter-status').textContent =
    visible ? number.format(visible) + ' of ' + number.format(rows.length) + ' shown'
      : 'No results match this filter.';
});

function reviewEdited(event) {
  const entry = event.target.closest('.review-entry');
  if (!entry) return;
  const decision = entry.querySelector('[data-decision]').value;
  const note = entry.querySelector('[data-review-note]').value.trim();
  entry.toggleAttribute('data-annotated', Boolean(decision || note));
  const label = entry.querySelector('[data-decision]').selectedOptions[0].textContent;
  entry.querySelector('summary').textContent = decision ? 'Review: ' + label
    : note ? 'Review: Note added' : 'Record review';
  setReviewDirty(true);
}

out.addEventListener('input', reviewEdited);
out.addEventListener('change', reviewEdited);

function reviewedReport() {
  const reviews = Array.from(out.querySelectorAll('.review-entry[data-annotated]'), entry => ({
    target: entry.dataset.reviewTarget,
    index: Number(entry.dataset.reviewIndex),
    decision: entry.querySelector('[data-decision]').value,
    note: entry.querySelector('[data-review-note]').value.trim()
  }));
  return {...exportData, reviews, ...(comparison ? {comparison} : {})};
}

function readableReport(report) {
  const decisions = {confirmed: 'Confirmed', corrected: 'Corrected in brief', unresolved: 'Unresolved'};
  const entries = new Map(report.reviews.map(review => [review.target + '-' + review.index, review]));
  const lines = [
    'CiteNotch review', 'Document SHA-256: ' + report.doc_sha256,
    'Automated report status: ' + report.worst.replaceAll('_', ' '), report.corpus_note,
    ...(report.corpus_sha256 ? ['Corpus snapshot SHA-256: ' + report.corpus_sha256] : []),
    ...(report.coverage_warnings || [])
  ];
  function addReview(target, index) {
    const review = entries.get(target + '-' + index);
    lines.push('Reviewer decision: ' + (decisions[review?.decision] || 'No decision'));
    if (review?.note) lines.push('Reviewer note: ' + review.note);
  }
  report.findings.forEach((finding, index) => {
    lines.push('', finding.claim.citation.raw);
    if (finding.pdf_pages) {
      const [first, last] = finding.pdf_pages;
      lines.push(first === last ? 'PDF page ' + first : 'PDF pages ' + first + '–' + last);
    }
    lines.push('Automated finding: ' + finding.status.replaceAll('_', ' '), finding.reason);
    if (finding.source) {
      const src = finding.source;
      lines.push('Corpus record: ' + [src.name, src.court, src.decision_date || src.year, src.edition].filter(Boolean).join(' · '));
      if (src.citations.length) lines.push('Source citations: ' + src.citations.join(' · '));
      if (src.parallel_citation) lines.push('Matched via parallel citation: ' + src.parallel_citation);
      if (src.pdf_url) lines.push('Archived judgment PDF: ' + src.pdf_url);
    }
    for (const candidate of finding.citation_candidates || []) {
      lines.push('Possible corpus match: ' + candidate.name + ' — ' + candidate.citation_keys.join(', '));
    }
    addReview('finding', index);
  });
  report.unchecked.forEach((reference, index) => {
    lines.push('', reference, 'Automated finding: unchecked reference');
    addReview('unchecked', index);
  });
  if (report.comparison) {
    lines.push('', 'Compared with baseline ' + report.comparison.baseline_sha256);
    if (report.comparison.baseline_corpus_sha256) {
      lines.push('Baseline corpus snapshot SHA-256: ' + report.comparison.baseline_corpus_sha256);
    }
    if (report.comparison.corpus_notice) lines.push(report.comparison.corpus_notice);
    for (const [group, label] of Object.entries(changeLabels)) {
      const entries = report.comparison.groups[group];
      lines.push(label + ': ' + entries.length, ...entries.map(describeChange));
    }
  }
  return lines.join('\n') + '\n';
}

function updateSaveButton() {
  out.querySelector('#open-save').textContent = savedReview ? 'Update saved review' : 'Save review';
}

async function reopenReview(id) {
  const fields = [submit, clear, text, file, pasteMode, uploadMode, removeFile, viewReport];
  for (const field of fields) field.disabled = true;
  out.setAttribute('aria-busy', 'true');
  message('Opening saved review…');
  try {
    const response = await fetch('/saved-reviews/' + id + '/data');
    if (!response.ok) throw new Error();
    const result = await response.json();
    exportData = result.report;
    savedReview = {id: result.id, title: result.title, version: result.version};
    out.innerHTML = result.html;
    for (const review of result.reviews) {
      const entry = out.querySelector(
        '.review-entry[data-review-target="' + review.target + '"][data-review-index="' + review.index + '"]'
      );
      if (!entry) continue;
      const field = entry.querySelector('[data-decision]');
      field.value = review.decision;
      entry.querySelector('[data-review-note]').value = review.note;
      reviewEdited({target: field});
    }
    setReviewDirty(false);
    baseline = result.baseline || undefined;
    updateBaseline();
    updateSaveButton();
    out.querySelector('#save-status').textContent = 'Opened ' + result.title + '.';
    source.textContent = result.title;
    resume.hidden = false;
    resumeSummary.textContent = 'Your saved review is ready.';
    message('');
    showReview();
  } catch {
    message('Could not open the saved review. Return to Saved reviews and try again.', true);
  } finally {
    out.removeAttribute('aria-busy');
    for (const field of fields) field.disabled = false;
  }
}

out.addEventListener('submit', async event => {
  if (event.target.id !== 'save-review') return;
  event.preventDefault();
  const saveForm = event.target;
  const status = out.querySelector('#save-status');
  const button = saveForm.querySelector('[type=submit]');
  const titleField = saveForm.querySelector('#saved-title');
  const {reviews} = reviewedReport();
  const payload = {
    title: titleField.value.trim(), reviews, baseline,
    ...(savedReview ? {id: savedReview.id, version: savedReview.version} : {snapshot, proof})
  };
  button.disabled = true;
  titleField.disabled = true;
  status.textContent = 'Saving review…';
  try {
    const response = await fetch('/saved-reviews', {
      method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload)
    });
    if (!response.ok) {
      status.textContent = await response.text();
      return;
    }
    const result = await response.json();
    if (!out.contains(saveForm)) return;
    savedReview = result;
    updateSaveButton();
    saveForm.hidden = true;
    status.textContent = 'Saved ' + result.title + '.';
    if (JSON.stringify(reviewedReport().reviews) === JSON.stringify(reviews) && payload.baseline === baseline) {
      setReviewDirty(false);
    }
    out.querySelector('#open-save').focus();
  } catch {
    status.textContent = 'Could not save the review. Please try again.';
  } finally {
    button.disabled = false;
    titleField.disabled = false;
  }
});

out.addEventListener('click', event => {
  if (event.target.id === 'open-save') {
    const saveForm = out.querySelector('#save-review');
    const titleField = saveForm.querySelector('#saved-title');
    saveForm.hidden = false;
    titleField.value = savedReview?.title || '';
    titleField.focus();
    return;
  }
  if (event.target.id === 'cancel-save') {
    out.querySelector('#save-review').hidden = true;
    out.querySelector('#open-save').focus();
    return;
  }
  if (event.target.id === 'pin-baseline' && exportData) {
    baseline = {
      hash: exportData.doc_sha256, corpus_sha256: exportData.corpus_sha256, entries: versionEntries(exportData),
    };
    updateBaseline();
    event.target.closest('.report-options').open = false;
    document.getElementById('remove-baseline').focus();
    return;
  }
  const format = {'export': 'json', 'export-text': 'txt'}[event.target.id];
  if (!format || !exportData) return;
  const menu = event.target.closest('.report-options');
  if (menu) {
    menu.open = false;
    menu.querySelector('summary').focus();
  }
  const report = reviewedReport();
  const body = format === 'json' ? JSON.stringify(report, null, 2) + '\n' : readableReport(report);
  const type = format === 'json' ? 'application/json' : 'text/plain;charset=utf-8';
  const url = URL.createObjectURL(new Blob([body], {type}));
  const link = document.createElement('a');
  link.href = url;
  link.download = 'citenotch-' + report.doc_sha256.slice(0, 12) + '.' + format;
  link.click();
  setReviewDirty(false);
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});

form.addEventListener('submit', async event => {
  event.preventDefault();
  const selected = mode === 'upload' ? file.files[0] : undefined;
  if (mode === 'upload' ? !selected : !text.value.trim()) {
    message(mode === 'upload' ? 'Choose a file to check.' : 'Paste the brief text to check.', true);
    (mode === 'upload' ? file : text).focus();
    return;
  }
  updateText();
  if (!selected && characterCount > limit) {
    message('Shorten the brief to ' + number.format(limit) + ' characters or fewer.', true);
    text.focus();
    return;
  }
  if (selected && selected.size > Number(file.dataset.maxBytes)) {
    message('Choose a file no larger than ' + number.format(Number(file.dataset.maxBytes) / 1_000_000) + ' MB.', true);
    removeFile.focus();
    return;
  }
  if (!confirmDiscard()) return;
  const controls = [submit, clear, text, file, pasteMode, uploadMode, removeFile, viewReport];
  for (const field of controls) field.disabled = true;
  out.setAttribute('aria-busy', 'true');
  message('Checking citations, quotations, and claims…');
  try {
    const response = await fetch('/check', {
      method: 'POST', body: selected || text.value,
      headers: {'Content-Type': 'application/octet-stream', 'Accept': 'application/json'}
    });
    if (response.status === 401) {
      message('Your session expired. Sign in again in a new tab, then retry here.', true);
      document.getElementById('renew').hidden = false;
      return;
    }
    document.getElementById('renew').hidden = true;
    if (!response.ok) {
      message(await response.text(), true);
      return;
    }
    const checkedSnapshot = await response.text();
    const result = JSON.parse(checkedSnapshot);
    clearReport();
    snapshot = checkedSnapshot;
    proof = response.headers.get('X-Review-Proof');
    exportData = result.report;
    if (out.dataset.savedReview) {
      delete out.dataset.savedReview;
      window.history.replaceState(null, '', '/');
    }
    out.innerHTML = result.html;
    source.textContent = selected ? selected.name : 'Pasted brief';
    resume.hidden = false;
    resumeSummary.textContent = 'Your report is ready to review.';
    showComparison();
    if (selected && exportData.pdf) {
      pdfUrl = URL.createObjectURL(new Blob([selected], {type: 'application/pdf'}));
      for (const marker of out.querySelectorAll('[data-pdf-page]')) {
        const link = document.createElement('a');
        link.className = marker.className;
        link.href = pdfUrl + '#page=' + marker.dataset.pdfPage;
        link.target = '_blank';
        link.rel = 'noopener';
        link.textContent = marker.textContent;
        link.setAttribute('aria-label', marker.textContent + ' (opens in a new tab)');
        marker.replaceWith(link);
      }
    }
    message('');
    out.removeAttribute('aria-busy');
    showReview();
  } catch {
    message('Could not get the report. Please try again.', true);
  } finally {
    out.removeAttribute('aria-busy');
    for (const field of controls) field.disabled = false;
  }
});
updateText();
updateFile();
selectMode(file.files.length || !text.value ? 'upload' : 'paste');
modes.hidden = false;
submit.disabled = false;
if (out.dataset.savedReview) reopenReview(out.dataset.savedReview);
"""
