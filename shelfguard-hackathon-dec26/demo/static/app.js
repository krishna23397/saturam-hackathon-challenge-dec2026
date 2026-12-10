'use strict';
// ShelfGuard enterprise UI. All data is rendered with textContent (never parsed as HTML): notes, references and
// agreement text are untrusted. Every number comes from the /api endpoints (computed from the run).
const $ = (id) => document.getElementById(id);
const panel = $('panel');
const cache = {};

function el(tag, attrs, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k === 'class') e.className = v; else if (k === 'text') e.textContent = v; else e.setAttribute(k, v);
  }
  for (const k of kids) if (k !== null && k !== undefined) e.append(k instanceof Node ? k : document.createTextNode(String(k)));
  return e;
}
const fmt = (v) => {
  if (v === null || v === undefined) return '—';
  if (typeof v === 'object' && 'rate' in v && 'n' in v) return v.rate === null ? `${v.n}/${v.d} (n/a)` : `${v.n}/${v.d} (${(100 * v.rate).toFixed(1)}%)`;
  if (Array.isArray(v)) return v.map((x) => (typeof x === 'object' ? JSON.stringify(x) : String(x))).join(', ');
  if (typeof v === 'object') return JSON.stringify(v);
  return String(v);
};
const inr = (s) => {
  const n = Number(s); if (!Number.isFinite(n)) return fmt(s);
  return '₹' + n.toLocaleString('en-IN', { maximumFractionDigits: 2 });
};
async function api(path, opts) {
  const r = await fetch(path, opts);
  const body = await r.json();
  if (!r.ok && !body.errors) throw new Error(body.error || r.statusText);
  return body;
}
async function view(name) { if (!cache[name]) cache[name] = await api('/api/view/' + name); return cache[name]; }

function cards(items) {
  return el('div', { class: 'cards' }, ...items.map(([k, v]) => el('div', { class: 'card' }, el('div', { class: 'k', text: k }), el('div', { class: 'v', text: v }))));
}
function table(rows, columns, opts = {}) {
  if (!rows || !rows.length) return el('p', { class: 'note', text: opts.empty || 'No rows.' });
  const cols = columns || Object.keys(rows[0]);
  const thead = el('thead', {}, el('tr', {}, ...cols.map((c) => el('th', { scope: 'col', text: c.replaceAll('_', ' ') }))));
  const tbody = el('tbody');
  for (const r of rows) {
    const tr = el('tr', {}, ...cols.map((c) => el('td', { text: /_inr$/.test(c) ? inr(r[c]) : fmt(r[c]) })));
    if (opts.onRow) { tr.className = 'click'; tr.tabIndex = 0; tr.addEventListener('click', () => opts.onRow(r)); tr.addEventListener('keydown', (e) => { if (e.key === 'Enter') opts.onRow(r); }); }
    tbody.append(tr);
  }
  const t = el('table', {}, thead, tbody);
  if (opts.caption) t.prepend(el('caption', { class: 'note', text: opts.caption }));
  return el('div', { class: 'table-wrap' }, t);
}
const kv = (obj) => table(Object.entries(obj || {}).map(([k, v]) => ({ item: k, value: v })), ['item', 'value']);
const note = (t) => el('p', { class: 'note', text: t });
function recs(list) {
  return el('div', {}, ...(list || []).map((r) => el('div', { class: 'rec' }, el('div', { class: 'label', text: r.label }),
    el('div', { text: `${r.action} ${r.retailer || r.retailer_id}: ${r.store_months} store-months (${r.kind.replaceAll('_', ' ')}).` }))));
}

// ------------------------------------------------------------------------------------------- views
const renderers = {
  async executive() {
    const v = await view('executive');
    const r = v.routes || {};
    return [
      el('h2', { text: 'Executive overview' }),
      cards([
        ['Deductions', v.deductions], ['Claimed exposure', inr(v.claimed_exposure_inr)],
        ['Disputable revenue', inr(v.disputable_revenue_inr)], ['Automation rate', fmt(v.automation_rate)],
        ['Auto-filed (would file)', (r.auto_filed || {}).deductions ?? 0], ['Analyst queue', v.analyst_workload.queue],
        ['Valid (no action)', (r.none || {}).deductions ?? 0], ['Recovered', inr(v.buckets_inr.recovered ?? 0)],
      ]),
      note(v.automation_definition), note(v.note),
      el('h3', { text: 'Amount buckets (kept apart)' }), kv(Object.fromEntries(Object.entries(v.buckets_inr).map(([k, x]) => [k, inr(x)]))),
      el('h3', { text: 'By route' }), table(Object.entries(r).map(([route, x]) => ({ route, ...x }))),
      el('h3', { text: 'Findings' }), kv(v.findings),
      el('h3', { text: 'Analyst workload by reason' }), table(Object.entries(v.analyst_workload.by_reason).map(([reason, cases]) => ({ reason, cases }))),
    ];
  },
  async analyst() {
    const v = await view('analyst');
    const detail = el('div', { 'aria-live': 'polite' });
    const holder = el('div');
    const tabs = { auto_filed: 'Auto-filed', exceptions: 'Exceptions (analyst)', valid: 'Valid' };
    const bar = el('div', { class: 'sub-tabs' });
    const show = (key) => {
      [...bar.children].forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.k === key)));
      holder.replaceChildren(table(v[key], null, { onRow: (row) => showCase(row.deduction_id, detail), caption: `${v[key].length} cases. Select a row for its evidence pack and ledger.` }));
    };
    for (const [k, label] of Object.entries(tabs)) bar.append(Object.assign(el('button', { type: 'button', 'data-k': k, text: `${label} (${v[k].length})` }), { onclick: () => show(k) }));
    show('auto_filed');
    return [el('h2', { text: 'Deductions analyst' }), el('div', { class: 'binding', text: v.note }), bar, holder, detail];
  },
  async key_account() {
    const v = await view('key_account');
    const recon = (x) => note(`Reconciliation: parts ${inr(x.reconciliation.sum_of_parts_inr)} = total ${inr(x.reconciliation.total_inr)}: ${x.reconciliation.reconciles ? 'yes' : 'NO'}. ${x.reconciliation.rule}`);
    return [
      el('h2', { text: 'Key account manager' }),
      el('h3', { text: 'Retailers' }), table(v.retailers), note(v.compliance_definition),
      el('h3', { text: 'Promotions (agreements)' }), table(v.promotions), note('A deduction matched to two agreements is split equally between them.'),
      el('h3', { text: 'Regions (allocated claimed amount)' }), table(v.regions.rows), recon(v.regions),
      el('h3', { text: 'Clusters (allocated claimed amount)' }), table(v.clusters.rows), recon(v.clusters),
      el('h3', { text: `Stores (top ${v.stores.rows.length} of ${v.stores.rows_total})` }), table(v.stores.rows), recon(v.stores),
    ];
  },
  async monitoring() {
    const v = await view('monitoring');
    const kinds = Object.entries(v.gap_definitions).map(([kind, text]) => ({ kind, store_months: v.gaps_by_kind[kind] || 0, definition: text }));
    return [
      el('h2', { text: 'Promotion monitoring' }),
      await replayPanel(),
      el('h3', { text: 'Gaps over the whole run (three kinds kept apart)' }),
      note(`${v.contracted_store_months} contracted store-months in effective dates.`), table(kinds, ['kind', 'store_months', 'definition']),
      el('h3', { text: 'By retailer' }), table(Object.entries(v.gaps_by_retailer).map(([retailer_id, x]) => ({ retailer_id, ...x }))),
      el('h3', { text: `Coverage alerts (${v.coverage_alerts.length})` }), note(v.coverage_alert_definition), table(v.coverage_alerts),
      el('h3', { text: 'Stockout indicators' }), note(`${v.stockout_indicator_store_months} visited store-months recorded at least one out-of-stock.`),
      el('h3', { text: 'Recommendations' }), recs(v.recommendations),
      el('h3', { text: `Gap detail (first ${v.gaps.length} of ${v.gaps_total})` }), table(v.gaps, ['agreement_id', 'retailer_id', 'month', 'store_id', 'kind', 'visits', 'successes', 'oos_true']),
    ];
  },
  async data_quality() {
    const v = await view('data_quality');
    return [
      el('h2', { text: 'Data quality' }),
      cards([['Issues', v.issues_total], ['Quarantined rows', v.quarantine_total], ['Contradictory notes', v.contradictory_notes_total], ['Notes needing review', v.notes_needing_review], ['Documents with missing terms', v.missing_terms.length]]),
      el('h3', { text: 'Issues by severity' }), kv(v.issues_by_severity),
      el('h3', { text: 'Issues by check' }), kv(v.issues_by_check),
      el('h3', { text: 'Source lineage' }), table(v.lineage),
      el('h3', { text: 'Quarantined technical defects' }), table(v.quarantine, null, { empty: 'No rows quarantined in this run.' }),
      el('h3', { text: 'Missing agreement terms' }), table(v.missing_terms, null, { empty: 'No missing terms.' }),
      el('h3', { text: `Contradictory notes (first ${v.contradictory_notes.length})` }), note(v.note),
      table(v.contradictory_notes.map((c) => ({ ...c, lineage: `${c.lineage.source} #${c.lineage.record}` }))),
      el('h3', { text: `Issues (first ${v.issues.length})` }), table(v.issues, ['severity', 'check', 'source', 'record_id', 'field', 'message']),
    ];
  },
  async field() { return fieldForm(); },
  async sales() {
    const v = await view('sales');
    return [
      el('h2', { text: 'Sales intelligence' }), el('div', { class: 'rec', text: v.note }),
      el('h3', { text: 'Four-quadrant promotion performance' }), quadrant(v.lift_vs_compliance), kv(v.quadrants),
      note('Compliance = complying visited store-months / visited store-months; compared with the agreement threshold for analysis only. Lift = promo weekly average units / baseline weekly average units.'),
      el('h3', { text: 'Lift versus compliance by agreement' }), table(v.lift_vs_compliance),
      el('h3', { text: 'Monthly revenue from weekly sales' }), note(v.month_split_rule), bars(v.monthly_revenue_inr),
      el('h3', { text: `Weekly sales (${v.weekly.length} weeks)` }), table(v.weekly.map((w) => ({ ...w, revenue_by_month_inr: Object.entries(w.revenue_by_month_inr).map(([m, x]) => `${m}: ${inr(x)}`).join('; ') }))),
    ];
  },
  async observability() {
    const v = await view('observability');
    const res = v.research;
    const out = [
      el('h2', { text: 'AI observability' }), note(v.note),
      el('h3', { text: 'This run' }), kv({ model: v.run.model, runtime_s: v.run.runtime_s, model_calls: v.run.model_calls, input_tokens: v.run.input_tokens, output_tokens: v.run.output_tokens, cost_usd: v.run.cost_usd, complete: v.run.complete }),
      el('h3', { text: 'Per-stage timings (s)' }), bars(v.run.timings_s, (x) => `${x} s`),
      el('h3', { text: 'Agent' }), kv({ cases: v.agent.cases, tool_calls: v.agent.tool_calls, tool_failures: v.agent.tool_failures, denied_calls: v.agent.denied_calls, repairs: v.agent.repairs, input_tokens: v.agent.input_tokens, output_tokens: v.agent.output_tokens, latency_s: v.agent.latency_s, cost_usd: v.agent.cost_usd }),
      el('h3', { text: 'Agent stop reasons' }), kv(v.agent.stop_reasons),
    ];
    if (typeof res === 'string') { out.push(note('Research: ' + res)); return out; }
    out.push(el('h3', { text: 'Matching strategies (measured per seed)' }));
    if (typeof res.comparisons === 'string') out.push(note(res.comparisons));
    else for (const c of res.comparisons) out.push(el('h3', { text: c.data_dir }), table(Object.entries(c.strategies).map(([strategy, m]) => (typeof m === 'string' ? { strategy, note: m } : { strategy, ...m }))));
    out.push(el('h3', { text: 'Live model runs (hooks experiment)' }));
    if (typeof res.live_model_runs === 'string') out.push(note(res.live_model_runs));
    else out.push(note(`Model ${res.live_model_runs.model} on ${res.live_model_runs.data_dir}.`), table(res.live_model_runs.runs));
    out.push(el('h3', { text: 'Injection experiment (deterministic path)' }), typeof res.injection === 'string' ? note(res.injection) : kv(res.injection));
    out.push(el('h3', { text: 'Other experiments' }), el('pre', { class: 'json', text: JSON.stringify(res.experiments, null, 1) }));
    return out;
  },
};

function bars(obj, label = inr) {
  const entries = Object.entries(obj || {});
  const max = Math.max(1, ...entries.map(([, x]) => Number(x) || 0));
  // Bar width is set through the CSSOM (allowed by the CSP), not a style attribute (blocked by the CSP).
  const bar = (x) => { const s = el('span', { class: 'bar', 'aria-hidden': 'true' }); s.style.width = `${Math.round(200 * (Number(x) || 0) / max)}px`; return s; };
  return el('div', { class: 'table-wrap' }, el('table', {},
    el('thead', {}, el('tr', {}, el('th', { scope: 'col', text: 'item' }), el('th', { scope: 'col', text: 'value' }))),
    el('tbody', {}, ...entries.map(([k, x]) => el('tr', {}, el('td', { text: k }), el('td', {}, bar(x), label(x)))))));
}

function quadrant(points) {
  const ns = 'http://www.w3.org/2000/svg';
  const W = 420, H = 300, P = 40;
  const ok = points.filter((p) => p.compliance_rate !== null && p.lift !== null);
  const maxLift = Math.max(2, ...ok.map((p) => Number(p.lift)));
  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('viewBox', `0 0 ${W} ${H}`); svg.setAttribute('width', W); svg.setAttribute('height', H);
  svg.setAttribute('role', 'img'); svg.setAttribute('aria-label', `Scatter of ${ok.length} agreements: compliance rate (x) against sales lift (y); the table below lists the same data.`);
  const line = (x1, y1, x2, y2) => { const l = document.createElementNS(ns, 'line'); Object.entries({ x1, y1, x2, y2, stroke: '#9aa5b1' }).forEach(([k, v]) => l.setAttribute(k, v)); svg.append(l); };
  const text = (x, y, t) => { const e = document.createElementNS(ns, 'text'); e.setAttribute('x', x); e.setAttribute('y', y); e.textContent = t; svg.append(e); };
  const X = (r) => P + r * (W - 2 * P), Y = (l) => H - P - (l / maxLift) * (H - 2 * P);
  line(P, H - P, W - P, H - P); line(P, P, P, H - P); line(P, Y(1), W - P, Y(1));
  text(W / 2 - 40, H - 8, 'compliance rate'); text(4, P - 10, 'lift'); text(W - P - 30, Y(1) - 4, 'lift = 1');
  for (const p of ok) {
    const c = document.createElementNS(ns, 'circle');
    c.setAttribute('cx', X(p.compliance_rate)); c.setAttribute('cy', Y(Number(p.lift))); c.setAttribute('r', 4);
    c.setAttribute('fill', p.quadrant.startsWith('compliant') ? '#136c2e' : '#a1131d'); c.setAttribute('fill-opacity', '0.6');
    const t = document.createElementNS(ns, 'title'); t.textContent = `${p.agreement_id}: ${p.quadrant}`; c.append(t); svg.append(c);
  }
  return el('div', {}, svg, note('Green: compliance at or above the agreement threshold; red: below. Not computable agreements are not plotted.'));
}

async function showCase(id, target) {
  target.replaceChildren(note('Loading ' + id + ' ...'));
  const c = await api('/api/case?id=' + encodeURIComponent(id));
  const pack = c.evidence_pack || {};
  target.replaceChildren(
    el('h3', { text: `Case ${id}` }),
    el('div', { class: 'binding', text: `Binding result: ${c.case.finding}${c.case.reason ? ' / ' + c.case.reason : ''}, disputable ${inr(c.case.disputable_amount_inr)}, route ${c.case.route}${c.case.route_reason ? ' (' + c.case.route_reason + ')' : ''}.` }),
    el('h3', { text: 'Evidence (verbatim quotes)' }), table(pack.evidence || [], ['source', 'id', 'quote', 'exists']),
    el('h3', { text: 'Rule trace' }), table(pack.trace || []),
    el('h3', { text: 'Facts' }), table(pack.facts || []),
    el('h3', { text: 'Outcome ledger' }), kv(c.ledger),
    el('h3', { text: 'Filing audit' }), kv(c.audit),
  );
  target.querySelector('h3').scrollIntoView({ block: 'nearest' });
}

// ------------------------------------------------------------------------------------------- replay
async function replayPanel() {
  const box = el('section', { 'aria-label': 'Business-event replay' });
  const status = el('div', { class: 'status', 'aria-live': 'polite' });
  const out = el('div');
  const speed = el('select', { id: 'speed' }, ...[[1, '1 day / tick'], [7, '1 week / tick'], [14, '2 weeks / tick'], [30, '1 month / tick']].map(([v, t]) => el('option', { value: v, text: t })));
  let state = await api('/api/replay'); let timer = null;
  const draw = () => {
    status.textContent = `Clock ${state.clock} (events from ${state.first} to ${state.last})`;
    out.replaceChildren(
      cards([['Visits received', state.visits_received], ['Store-months visited', state.store_months_visited], ['Unvisited this month (still open)', state.open_unvisited_this_month],
        ['Deductions received', state.deductions_received], ['Claimed received', inr(state.claimed_received_inr)],
        ['CPG monitoring gaps', state.closed_month_gaps.cpg_monitoring_gap], ['Retailer execution gaps', state.closed_month_gaps.retailer_execution_gap], ['Unresolved stockouts', state.closed_month_gaps.stockout_unresolved]]),
      note(state.note), el('h3', { text: 'Latest alerts' }), table(state.recent_alerts, null, { empty: 'No closed-month alerts yet.' }),
      el('h3', { text: 'Deductions received by final route' }), kv(state.deductions_by_final_route));
  };
  const move = async (days) => {
    const d = new Date(state.clock + 'T00:00:00Z'); d.setUTCDate(d.getUTCDate() + days);
    let next = d.toISOString().slice(0, 10); if (next > state.last) { next = state.last; stop(); }
    state = await api('/api/replay?clock=' + next); draw();
  };
  const stop = () => { if (timer) clearInterval(timer); timer = null; play.textContent = 'Play'; };
  const play = Object.assign(el('button', { type: 'button', text: 'Play' }), { onclick: () => { if (timer) return stop(); play.textContent = 'Pause'; timer = setInterval(() => move(Number(speed.value)), 700); } });
  const stepBtn = Object.assign(el('button', { type: 'button', text: 'Step' }), { onclick: () => move(Number(speed.value)) });
  const reset = Object.assign(el('button', { type: 'button', text: 'Reset' }), { onclick: async () => { stop(); state = await api('/api/replay'); draw(); } });
  box.append(el('h3', { text: 'Accelerated business-event replay' }), el('div', { class: 'controls' }, play, stepBtn, reset, el('label', { for: 'speed', text: 'Speed' }), speed), status, out);
  draw();
  return box;
}

// ------------------------------------------------------------------------------------- field form
async function fieldForm() {
  const stores = await api('/api/field/stores');
  const f = el('form', { class: 'field', novalidate: '' });
  const store = el('select', { id: 'f-store', required: '' }, ...stores.map((s) => el('option', { value: s.store_id, text: `${s.store_id} (${s.retailer_id}, ${s.region}, ${s.cluster})` })));
  const day = el('input', { id: 'f-date', type: 'date', required: '' });
  const display = el('input', { id: 'f-display', type: 'checkbox' });
  const price = el('input', { id: 'f-price', type: 'checkbox' });
  const oos = el('input', { id: 'f-oos', type: 'checkbox' });
  const share = el('input', { id: 'f-share', type: 'number', min: '0', max: '100', step: '0.1', inputmode: 'decimal' });
  const notes = el('textarea', { id: 'f-notes', maxlength: '1000', lang: '', 'aria-describedby': 'f-notes-help' });
  const agreements = el('div', { 'aria-live': 'polite' });
  const result = el('div', { 'aria-live': 'polite' });
  const row = (id, label, input, help) => [el('label', { for: id, text: label }), help ? el('div', {}, input, el('div', { class: 'note', id: id + '-help', text: help })) : input];
  f.append(...row('f-store', 'Store', store), ...row('f-date', 'Visit date', day), ...row('f-display', 'Display present', display),
    ...row('f-price', 'Promo price seen', price), ...row('f-oos', 'Out of stock', oos), ...row('f-share', 'Shelf share %', share),
    ...row('f-notes', 'Notes', notes, 'Any language (English, Tamil, mixed). Kept verbatim.'));
  const payload = () => ({ store_id: store.value, date: day.value, display_present: display.checked, promo_price_seen: price.checked, out_of_stock: oos.checked, shelf_share_pct: share.value, rep_notes: notes.value });
  const loadAgreements = async () => {
    if (!day.value) { agreements.replaceChildren(note('Pick a date to see the agreements active for this store.')); return; }
    const list = await api(`/api/field/agreements?store=${encodeURIComponent(store.value)}&date=${encodeURIComponent(day.value)}`);
    agreements.replaceChildren(el('h3', { text: 'Agreements active for this store and date' }), table(list, ['agreement_id', 'mechanic', 'needs', 'promo_code', 'start_date', 'end_date'], { empty: 'No agreement is active for this store on this date.' }));
  };
  store.addEventListener('change', loadAgreements); day.addEventListener('change', loadAgreements);
  const send = async (path) => {
    const r = await api(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload()) });
    if (r.errors) { result.replaceChildren(el('p', { class: 'bad', role: 'alert', text: 'Not saved: ' + r.errors.join('; ') })); return; }
    result.replaceChildren(el('div', { class: 'rec' }, el('div', { class: 'label', text: r.preview.label }), kv(r.preview)),
      r.capture_id ? el('p', { class: 'ok', text: `Saved as ${r.capture_id} to ${r.written_to} (local file, outside DATA_DIR; it does not change the evaluation).` }) : note('Preview only: nothing saved.'));
  };
  const buttons = el('div', { class: 'controls' },
    Object.assign(el('button', { type: 'button', text: 'Preview notes reading' }), { onclick: () => send('/api/field/preview') }),
    Object.assign(el('button', { type: 'button', text: 'Save visit' }), { onclick: () => send('/api/field/submit') }));
  await loadAgreements();
  return [el('h2', { text: 'Field executive form' }), note('Agreement-aware visit capture. Captures are written locally and never change the seed data or the evaluation.'), f, buttons, agreements, result];
}

// ------------------------------------------------------------------------------------------- tabs
const tabs = [...document.querySelectorAll('[role=tab]')];
async function select(tab) {
  tabs.forEach((t) => { const on = t === tab; t.setAttribute('aria-selected', String(on)); t.tabIndex = on ? 0 : -1; });
  panel.setAttribute('aria-labelledby', tab.id);
  panel.replaceChildren(note('Loading ...'));
  try { panel.replaceChildren(...(await renderers[tab.dataset.view]())); } catch (e) { panel.replaceChildren(el('p', { class: 'bad', role: 'alert', text: 'Could not load this view: ' + e.message })); }
}
tabs.forEach((t, i) => {
  t.addEventListener('click', () => select(t));
  t.addEventListener('keydown', (e) => {
    const k = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    if (k) { const n = tabs[(i + k + tabs.length) % tabs.length]; n.focus(); select(n); }
    if (e.key === 'Home') { tabs[0].focus(); select(tabs[0]); } if (e.key === 'End') { tabs.at(-1).focus(); select(tabs.at(-1)); }
  });
});
(async () => {
  const v = await api('/api/views');
  $('runinfo').textContent = `Run ${v.run.data_dir}: model ${v.run.model}, ${v.run.dry_run ? 'dry run' : 'LIVE'}, pipeline ${v.run.runtime_s} s, views ${v.built_s} s, complete ${v.run.complete}, model calls ${v.run.model_calls}.`;
  select(tabs[0]);
})();
