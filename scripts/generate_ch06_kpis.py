"""Run from Desk repository root. Offline evidence-derived CH06 release reports."""
import json, re, hashlib, sqlite3
from pathlib import Path
from collections import Counter
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
R=Path('reports/ch06'); C=Path('reports/charts'); C.mkdir(exist_ok=True)
def load(p): return json.loads(Path(p).read_text())
def ledger(p): return [json.loads(x) for x in Path(p).read_text().splitlines() if x.strip()]
def tests(p):
 s=Path(p).read_text(); assert re.search(r'^OK\s*$',s,re.M),p
 return int(re.findall(r'Ran (\d+) tests',s)[-1])
rows=load(R/'selection_benchmark.json'); metrics=[r for r in ledger('reports/llm_metrics.jsonl') if r.get('challenge')=='ch06' and r.get('simulated') is False]
assert metrics and len({r['request_id'] for r in metrics})==len(metrics)
assert all(r['status']=='success' and r['usage_complete'] for r in metrics)
assert all(r['provider']=='azure' for r in metrics)
variants={}
for v in ('baseline','bad_description'):
 a=[r for r in rows if r['variant']==v]; args=[x for r in a for x in r['arguments']]; assert len(a)==12 and len({r['case_id'] for r in a})==12
 variants[v]={'scenarios':len(a),'selection_correct':sum(r['completed'] and r['selection_correct'] for r in a),'arguments':len(args),'valid_arguments':sum(x['schema_valid'] for x in args)}
 assert variants[v]['selection_correct']==len(a) and variants[v]['valid_arguments']==len(args)
by_purpose={p:sum(r['total_tokens'] for r in metrics if r['purpose']==p) for p in sorted({r['purpose'] for r in metrics})}
sessions={r['session_id'] for r in metrics if r['purpose']=='tool_selection'}
audit=[r for r in ledger('reports/tool_metrics.jsonl') if r.get('request_id') in sessions]
assert {r['request_id'] for r in audit}==sessions
assert len({r['tool_call_id'] for r in audit})==len(audit)
replay=[]
for line in (R/'catalog_semantic_replay.txt').read_text().splitlines():
 m=re.fullmatch(r'(baseline|bad_description) (S0[56]) Query: (\w+) Matched: (\d+) Returned: (\d+)',line.strip())
 if m: replay.append(dict(zip(('variant','case','query','matched','returned'),[*m.groups()[:3],int(m[4]),int(m[5])])))
assert len(replay)==4
for case in ('S05','S06'):
 a=[r for r in replay if r['case']==case]; assert len(a)==2 and a[0]['matched']==a[1]['matched']>0 and a[0]['returned']==a[1]['returned']>0
hashes={p:hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in ('data/orders.db','data/catalog.csv')}
assert hashes=={'data/orders.db':'81270699663c762b4a383957936dd9ce674195bbeca439dd8abef26a7df79c51','data/catalog.csv':'8b08034cef38efe3d1b89fd6bf60f41f29c58348c4f6bb32019c6bd07cb7c4da'}
with sqlite3.connect(Path('data/orders.db').resolve().as_uri()+'?mode=ro',uri=True) as db:
 db.row_factory=sqlite3.Row
 truth=[dict(r) for r in db.execute('''SELECT o.id AS order_id,o.expected_date,i.sku,i.quantity,p.stock FROM orders o JOIN order_items i ON o.id=i.order_id JOIN products p ON i.sku=p.sku WHERE o.customer=? AND o.status='delayed' AND julianday(?) - julianday(o.expected_date)>5 ORDER BY o.id,i.line_no''',('Apex Industries','2026-12-02'))]
(R/'break_it_ground_truth.json').write_text(json.dumps({'as_of':'2026-12-02','lines':truth},indent=2))
b=load(R/'break_it.json'); assert b['request_id'] in sessions
# Manual assessment of the saved answer: not an automated semantic judge.
coverage={'orders':{'achieved':0,'target':len({r['order_id'] for r in truth})},'inventory lines':{'achieved':0,'target':len(truth)},'policy':{'achieved':int('shipping.md#1' in b['answer']),'target':1},'personalized drafts':{'achieved':0,'target':len({r['order_id'] for r in truth})}}
assert 'couldn’t look up' in b['answer'] or "couldn't look up" in b['answer']
k={'variants':variants,'model_requests':len(metrics),'known_tokens':sum(by_purpose.values()),'tokens_by_purpose':by_purpose,'usage_complete':sum(r['usage_complete'] for r in metrics),'live_tool_calls':len(audit),'successful_tool_calls':sum(r['success'] for r in audit),'tool_errors':dict(Counter(r['error_code'] for r in audit if not r['success'])),'full_tests':tests(R/'final_regression.txt'),'ch06_tests':tests(R/'normalization_tests.txt'),'seed_hashes':hashes,'catalog_replay':replay,'break_it_manual_coverage':coverage,'cost_usd':None if any(r['estimated_cost_usd'] is None for r in metrics) else sum(float(r['estimated_cost_usd']) for r in metrics)}
(R/'kpi_summary.json').write_text(json.dumps(k,indent=2))
def chart(name,title,labels,values,ylabel):
 fig,ax=plt.subplots(figsize=(9,4.8)); bars=ax.bar(labels,values,color='#187d80'); ax.set_title(title,loc='left',fontweight='bold'); ax.set_ylabel(ylabel); ax.bar_label(bars,fmt='%.3g',padding=3); ax.set_ylim(0,max(values+[1])*1.2); ax.spines[['top','right']].set_visible(False); ax.tick_params(axis='x',labelrotation=12); fig.tight_layout(); fig.savefig(C/f'ch06_{name}.png',dpi=150); plt.close(fig)
vs=list(variants.values()); labels=['Baseline','Misleading']
chart('selection','Function selection accuracy',labels,[100*x['selection_correct']/x['scenarios'] for x in vs],'Percent')
chart('schema','Argument schema validity',labels,[100*x['valid_arguments']/x['arguments'] for x in vs],'Percent')
chart('catalog','Catalog replay after normalization',[r['query'] for r in replay],[r['matched'] for r in replay],'Matched products')
chart('description_latency','Description experiment: observed model latency',labels,[sum(r['latency_seconds'] for r in metrics if r['purpose']==f'selection_benchmark_{v}')/sum(r['purpose']==f'selection_benchmark_{v}' for r in metrics) for v in variants],'Seconds')
chart('tool_latency','Live tool execution latency',[r['tool'] for r in audit],[r['latency_seconds'] for r in audit],'Seconds')
chart('finops','Actual token allocation',[p.replace('selection_benchmark_','benchmark ').replace('tool_','') for p in by_purpose],list(by_purpose.values()),'Tokens')
chart('tests','Verified regression coverage',['CH06 tests','Full suite'],[k['ch06_tests'],k['full_tests']],'Passing tests')
chart('break_it','Break-it business coverage (manual review)',list(coverage),[100*x['achieved']/x['target'] for x in coverage.values()],'Percent achieved')
chart('tool_outcomes','Live tool outcomes',['Success','Controlled errors'],[k['successful_tool_calls'],len(audit)-k['successful_tool_calls']],'Calls')
print(json.dumps(k,indent=2))
