"""Inline assets for the web workspace, hashed by the server's CSP."""

STYLE = """
:root {
  color-scheme: light;
  --paper: #f4f1e9;
  --surface: #fffdf8;
  --ink: #192d28;
  --muted: #4b6057;
  --line: #d3dbcf;
  --accent: #215846;
  --accent-hover: #153f32;
  --verified: #28624c;
  --verified-bg: #e5f2e9;
  --review: #7a4c12;
  --review-bg: #fff0d2;
  --flag: #932f28;
  --flag-bg: #fbe9e4;
  font: 16px/1.55 "Avenir Next", "Trebuchet MS", sans-serif;
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--paper); color: var(--ink); }
a { color: var(--accent); text-underline-offset: .2em; }
button, input, textarea, select { font: inherit; }
button, select, .button {
  display: inline-block; padding: .58rem .95rem; border: 1px solid var(--line);
  border-radius: .45rem; background: var(--surface); color: var(--ink);
}
button, select { cursor: pointer; }
button:hover, .button:hover { border-color: var(--accent); }
button:disabled { opacity: .65; cursor: wait; }
button[type=submit], form:not(#brief) > div > button, .primary {
  color: #fff; background: var(--accent); border-color: var(--accent); font-weight: 700;
}
button[type=submit]:hover, form:not(#brief) > div > button:hover { background: var(--accent-hover); }
:focus-visible { outline: 3px solid #637d2e; outline-offset: 3px; }
[hidden] { display: none !important; }
.skip { position: absolute; left: 1rem; top: -5rem; z-index: 1; background: var(--surface); padding: .5rem; }
.skip:focus { top: .5rem; }
.masthead { background: var(--surface); border-bottom: 1px solid var(--line); }
.masthead-inner, main { width: min(100% - 2.5rem, 72rem); margin-inline: auto; }
.masthead-inner { min-height: 4.4rem; display: flex; align-items: center; justify-content: space-between; gap: 1rem; }
.brand { display: inline-flex; align-items: center; gap: .55rem; text-decoration: none; font-weight: 800; color: var(--ink); }
.brand-mark { background: var(--accent); color: #fff; border-radius: .35rem; width: 1.8rem; text-align: center; line-height: 1.8rem; }
nav { display: flex; flex-wrap: wrap; align-items: center; gap: .55rem 1.2rem; }
nav a { text-decoration: none; }
nav a:hover { text-decoration: underline; }
nav [aria-current=page] { font-weight: 800; text-decoration: underline; }
main { padding-block: clamp(1.8rem, 5vw, 4.5rem); }
h1, h2, h3, p { margin: 0 0 .8rem; }
h1, h2 { font-family: Georgia, serif; font-weight: 500; line-height: 1.1; letter-spacing: -.035em; }
h1 { font-size: clamp(2.4rem, 6vw, 4.75rem); }
h2 { font-size: clamp(1.6rem, 3vw, 2.5rem); }
h3 { font-size: 1.06rem; line-height: 1.35; }
.lead { font-size: 1.11rem; max-width: 50ch; color: var(--muted); margin-bottom: 1.8rem; }
.workspace { display: grid; grid-template-columns: minmax(0, 2.1fr) minmax(0, 1fr); gap: 1.25rem; align-items: start; }
.panel, .page-card {
  background: var(--surface); border: 1px solid var(--line); border-radius: .8rem;
  padding: clamp(1rem, 3vw, 1.75rem);
}
.page-card { max-width: 40rem; }
.admin-page .page-card { max-width: none; }
.scope { background: #203d34; color: #fffdf8; }
.scope .hint { color: #dae8df; }
#count[data-over-limit] { color: var(--flag); font-weight: 800; }
.scope p:last-child { margin-bottom: 0; }
.scope strong { display: block; font: 2rem/1.2 Georgia, serif; }
.hint { color: var(--muted); font-size: .92rem; }
.form-row, .report-bar, .filters { display: flex; gap: .65rem; align-items: center; flex-wrap: wrap; }
.form-row { justify-content: space-between; }
label { display: block; margin: .65rem 0 .25rem; font-weight: 700; }
.form-row label, .filters label { margin: 0; }
input:not([type=checkbox]):not([type=hidden]), textarea {
  width: 100%; padding: .7rem .8rem; border: 1px solid #a5b4a8; border-radius: .45rem;
  color: var(--ink); background: var(--surface);
}
textarea { min-height: 14rem; resize: vertical; }
textarea::placeholder { color: var(--muted); }
.file-box { background: var(--paper); border-radius: .45rem; padding: .55rem .85rem .85rem; margin: .85rem 0; }
.file-box input[type=file] { padding: .35rem; }
h4 { margin: .8rem 0 .3rem; }
input::file-selector-button { margin-right: .5rem; font: inherit; }
form:not(#brief) > div > button { margin-top: .9rem; margin-bottom: .65rem; }
#progress { margin: .8rem 0 0; }
#progress:empty { display: none; }
#progress[data-error], [role=alert] { color: var(--flag); background: var(--flag-bg); padding: .65rem .9rem; border-radius: .4rem; }
#out { margin-top: 2rem; scroll-margin-top: 1rem; }
#out:empty, [role=status]:empty { display: none; }
.report-bar { justify-content: space-between; }
.report-bar h2 { margin-bottom: .3rem; }
.metrics { display: grid; grid-template-columns: repeat(3, 1fr); gap: .6rem; margin: 1rem 0; }
.metrics div { padding: .65rem .85rem; background: var(--paper); border-radius: .45rem; }
.metrics dt { font-size: .9rem; color: var(--muted); }
.metrics dt { overflow-wrap: anywhere; }
.metrics dd { margin: 0; font: 1.8rem Georgia, serif; }
.filters { padding: .7rem 0; }
.finding { border: 1px solid var(--line); border-left: 4px solid var(--tone); border-radius: .45rem; margin: .75rem 0; padding: .95rem; overflow-wrap: anywhere; }
.ok { --tone: var(--verified); --tint: var(--verified-bg); }
.review { --tone: var(--review); --tint: var(--review-bg); }
.flag { --tone: var(--flag); --tint: var(--flag-bg); }
.badge { display: inline-block; color: var(--tone); background: var(--tint); font-weight: 800; font-size: .8rem; padding: .16rem .5rem; border-radius: .3rem; margin-bottom: .4rem; }
summary { cursor: pointer; font-weight: 700; color: var(--accent); }
details { margin-top: .6rem; }
details > :nth-child(2) { margin-top: .5rem; }
blockquote { margin: .6rem 0; border-left: 2px solid var(--line); padding: .45rem .8rem; color: var(--muted); white-space: pre-wrap; }
.wide { overflow-x: auto; margin-bottom: 1.25rem; }
table { border-collapse: collapse; width: 100%; }
td, th { text-align: left; padding: .6rem; border-bottom: 1px solid var(--line); }
td form { display: inline-block; margin: .15rem 0; }
.link { overflow-wrap: anywhere; }
.button { width: 100%; text-align: center; text-decoration: none; font-weight: 700; }
.evidence-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: .75rem; }
.evidence-grid > div { background: var(--paper); padding: .25rem .75rem; border-radius: .4rem; }
.quote-changes { margin-bottom: .75rem; table-layout: fixed; }
.quote-changes caption { text-align: left; font-weight: 700; }
.quote-changes del, .quote-changes ins { padding: .1rem .2rem; }
.quote-changes del { color: var(--flag); background: var(--flag-bg); }
.quote-changes ins { color: var(--verified); background: var(--verified-bg); }
.pdf-location { margin-inline-start: .65rem; font-size: .88rem; }
.report-actions { display: flex; gap: .5rem; flex-wrap: wrap; }
#baseline-control { margin-top: .65rem; }
#comparison { padding: .85rem; margin-bottom: .85rem; background: var(--paper); border-radius: .45rem; }
#comparison h3 { margin-bottom: .4rem; }
#comparison details { overflow-wrap: anywhere; }
#comparison ul { margin-bottom: .25rem; }
.review-entry { border-top: 1px solid var(--line); padding-top: .6rem; }
.review-entry textarea { min-height: 5rem; }
.coverage-warning { color: var(--review); background: var(--review-bg); border-radius: .4rem; padding: .65rem .9rem; }
@media (max-width: 43rem) {
  .workspace, .evidence-grid { grid-template-columns: 1fr; }
  .masthead-inner { align-items: flex-start; padding-block: .75rem; flex-direction: column; }
  nav { gap: .45rem .9rem; }
  td { min-width: 4rem; }
}
@media (prefers-color-scheme: dark) {
  :root {
    color-scheme: dark;
    --paper: #15221e; --surface: #1e2e28; --ink: #eff5ec; --muted: #c0d1c7;
    --line: #465a50; --accent: #a1d7b9; --accent-hover: #c1ecd2;
    --verified: #b3e4c4; --verified-bg: #24483b; --review: #ffda99; --review-bg: #473519;
    --flag: #ffc0b8; --flag-bg: #54322f;
  }
  .scope { background: #26392f; }
  .brand-mark, button[type=submit], form:not(#brief) > div > button, .primary { color: #15221e; }
}
"""

SCRIPT = r"""
const form = document.getElementById('brief');
const out = document.getElementById('out');
const progress = document.getElementById('progress');
const submit = document.getElementById('run');
const clear = document.getElementById('clear');
const text = document.getElementById('text');
const file = document.getElementById('file');
const count = document.getElementById('count');
const limit = Number(text.dataset.maxCharacters);
let characterCount = 0;
const number = new Intl.NumberFormat();
let exportData;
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
  const isBaseline = baseline?.hash === exportData.doc_sha256;
  const pin = out.querySelector('#pin-baseline');
  pin.disabled = isBaseline;
  pin.textContent = isBaseline ? 'Current baseline' : 'Use as baseline';
  panel.replaceChildren();
  panel.hidden = !baseline || isBaseline;
  if (panel.hidden) return;

  const groups = compareVersions(baseline.entries, versionEntries(exportData));
  comparison = {baseline_sha256: baseline.hash, groups};
  const heading = document.createElement('h3');
  heading.textContent = 'Changes since baseline';
  const hint = document.createElement('p');
  hint.className = 'hint';
  hint.textContent = 'An issue can disappear when a citation was edited, removed, or missed. Check the source before treating it as fixed.';
  panel.append(heading, hint);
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
  return !reviewDirty || window.confirm('Replace this report and discard its undownloaded review decisions and notes?');
}

function clearReport() {
  setReviewDirty(false);
  out.replaceChildren();
  exportData = undefined;
  comparison = undefined;
  if (pdfUrl) {
    URL.revokeObjectURL(pdfUrl);
    pdfUrl = undefined;
  }
  message('');
}

function inputChanged() {
  if (out.querySelector('.review-entry[data-annotated]')) {
    message('The displayed report still describes the previous input. Run a new check to review the edited brief.');
  } else {
    clearReport();
  }
}

text.addEventListener('input', () => {
  updateText();
  if (text.value) file.value = '';
  inputChanged();
});
file.addEventListener('change', () => {
  if (file.files.length) text.value = '';
  updateText();
  inputChanged();
});
form.addEventListener('reset', event => {
  if (!confirmDiscard()) {
    event.preventDefault();
    return;
  }
  clearReport();
  requestAnimationFrame(updateText);
});

out.addEventListener('change', event => {
  if (event.target.id !== 'report-filter') return;
  const filter = event.target.value;
  let visible = 0;
  for (const row of out.querySelectorAll('[data-finding]')) {
    row.hidden = filter !== 'all' && row.dataset.finding !== filter;
    visible += Number(!row.hidden);
  }
  out.querySelector('#filter-status').textContent =
    visible ? number.format(visible) + ' shown' : 'No results match this filter.';
});

function reviewEdited(event) {
  const entry = event.target.closest('.review-entry');
  if (!entry) return;
  const decision = entry.querySelector('[data-decision]').value;
  const note = entry.querySelector('[data-review-note]').value.trim();
  entry.toggleAttribute('data-annotated', Boolean(decision || note));
  entry.querySelector('summary').textContent = decision || note ? 'Edit review' : 'Record review';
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
    'ClaimCheck review', 'Document SHA-256: ' + report.doc_sha256,
    'Automated report status: ' + report.worst.replaceAll('_', ' '), report.corpus_note,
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
    for (const [group, label] of Object.entries(changeLabels)) {
      const entries = report.comparison.groups[group];
      lines.push(label + ': ' + entries.length, ...entries.map(describeChange));
    }
  }
  return lines.join('\n') + '\n';
}

out.addEventListener('click', event => {
  if (event.target.id === 'pin-baseline' && exportData) {
    baseline = {hash: exportData.doc_sha256, entries: versionEntries(exportData)};
    updateBaseline();
    document.getElementById('remove-baseline').focus();
    return;
  }
  const format = {'export': 'json', 'export-text': 'txt'}[event.target.id];
  if (!format || !exportData) return;
  const report = reviewedReport();
  const body = format === 'json' ? JSON.stringify(report, null, 2) + '\n' : readableReport(report);
  const type = format === 'json' ? 'application/json' : 'text/plain;charset=utf-8';
  const url = URL.createObjectURL(new Blob([body], {type}));
  const link = document.createElement('a');
  link.href = url;
  link.download = 'claimcheck-' + report.doc_sha256.slice(0, 12) + '.' + format;
  link.click();
  setReviewDirty(false);
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});

form.addEventListener('submit', async event => {
  event.preventDefault();
  const selected = file.files[0];
  if (!selected && !text.value.trim()) {
    message('Paste a brief or choose a file to check.', true);
    text.focus();
    return;
  }
  updateText();
  if (!selected && characterCount > limit) {
    message('Shorten the brief to ' + number.format(limit) + ' characters or fewer.', true);
    text.focus();
    return;
  }
  if (selected && selected.size > Number(file.dataset.maxBytes)) {
    message('Choose a file no larger than 5 MB.', true);
    file.focus();
    return;
  }
  if (!confirmDiscard()) return;
  clearReport();
  for (const field of [submit, clear, text, file]) field.disabled = true;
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
    const result = await response.json();
    exportData = result.report;
    out.innerHTML = result.html;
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
    out.focus();
  } catch {
    message('Could not get the report. Please try again.', true);
  } finally {
    out.removeAttribute('aria-busy');
    for (const field of [submit, clear, text, file]) field.disabled = false;
  }
});
updateText();
submit.disabled = false;
"""
