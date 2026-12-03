"""Run from Desk repository root. Offline evidence evaluation and documentation."""
import json, hashlib, sqlite3, subprocess
from pathlib import Path
from collections import Counter
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
R=Path('reports/ch07'); C=Path('reports/charts'); C.mkdir(parents=True,exist_ok=True)
def read(p): return json.loads(Path(p).read_text())
def write(p,x): Path(p).write_text(json.dumps(x,indent=2)+'\n')
ids=['005e288a-b327-4508-ab35-dbf72a6d11e1','a424822b-1ad3-4bef-8f90-684f0873e07f','8406c251-1e28-486b-9587-fc1aad0a0ca2','b848ee77-1adc-408a-ae36-63511fd39f2f','926929f6-31b6-4a55-bfa9-199ca91818e8','e3a751b2-19c0-4e31-8ea9-168d11b612c0']
runs=[read(R/'runs'/i/'result.json') for i in ids]
full=runs[1]; calls=full['completed']; counts=Counter(x['tool'] for x in calls)
with sqlite3.connect('file:data/orders.db?mode=ro',uri=True) as db:
 rows=db.execute("SELECT o.id,i.sku,i.quantity,p.stock FROM orders o JOIN order_items i ON i.order_id=o.id JOIN products p ON p.sku=i.sku WHERE o.customer='Apex Industries' AND o.status='delayed' AND julianday('2026-12-03')-julianday(o.expected_date)>5").fetchall()
orders={r[0] for r in rows}; observed={x['data']['order']['id'] for x in calls if x['tool']=='get_order'}
stock={x['data']['sku']:x['data']['recorded_stock'] for x in calls if x['tool']=='check_stock'}
drafts=[read(x['data']['path']) for x in calls if x['tool']=='draft_email']
checks={'orders_match':observed==orders,'stock_matches':all(stock.get(s)==v and v>=q for _,s,q,v in rows),'draft_count':len(drafts)==len(orders),'one_draft_per_order':all(sum(o in d['subject'] for d in drafts)==1 for o in orders),'drafts_unsent':all(d['sent'] is False for d in drafts),'policy_cited':all('shipping.md#1' in d['body'] for d in drafts),'budget_stop':runs[-1]['stop_reason']=='STEP_BUDGET','shipping_simulation':read(R/'break_it/shipping.json')['passed'],'portability':read(R/'break_it/portability.json')['result']['success']}
for p,h in [('data/orders.db','81270699663c762b4a383957936dd9ce674195bbeca439dd8abef26a7df79c51'),('data/catalog.csv','8b08034cef38efe3d1b89fd6bf60f41f29c58348c4f6bb32019c6bd07cb7c4da')]: checks[p]=hashlib.sha256(Path(p).read_bytes()).hexdigest()==h
summary={'checks':checks,'orders':len(orders),'inventory_lines':len(rows),'units':sum(r[2] for r in rows),'drafts':len(drafts),'live_runs':len(runs),'model_steps':sum(r['budget']['steps'] for r in runs),'tokens':sum(r['budget']['tokens'] for r in runs),'tool_calls':sum(r['budget']['tool_calls'] for r in runs),'successful_tools':sum(len(r['completed']) for r in runs),'cost_usd':None,'shipping':read(R/'break_it/shipping.json'),'limitations':['Simulated carrier, not real third party','Standalone Python consumer, not actual IDE','Within-run deduplication only','No hard interrupt for local tools','Pricing unavailable','Draft prose not exhaustively evaluated by this script']}
write(R/'kpi_summary.json',summary); print(json.dumps(summary,indent=2)); assert all(checks.values()), 'Evidence check failed; inspect summary before release'
labels=['Stock','Apex','Missing','Replay','Threshold','Budget']
for name,title,vals,labs in [('tokens','Live tokens by run',[r['budget']['tokens'] for r in runs],labels),('latency','Elapsed seconds by run',[r['budget']['elapsed_seconds'] for r in runs],labels),('tools','Audited successful calls',[len(r['completed']) for r in runs],labels),('coverage','Verified business coverage',[len(orders),len(rows),len(drafts)],['Orders','Stock lines','Drafts'])]:
 fig,ax=plt.subplots(figsize=(8,4)); ax.bar(labs,vals); ax.set_title(title); ax.bar_label(ax.containers[0],fmt='%.2f' if name=='latency' else '%d'); fig.tight_layout(); fig.savefig(C/f'ch07_{name}.png',dpi=150); plt.close(fig)
body=f'''# CH07 — Bounded autonomous operations\n\n## Product outcome\nCustomer operations staff can discover delayed orders, verify current stock and prepare local apology drafts with policy evidence. No email sending or stock reservation.\n\n## Architecture\nNative SDK loop → budget controller → validated tool gateway → business tools and RAG. Audit traces preserve tool arguments, results and token usage.\n\n## Measured evidence\n{summary['live_runs']} live runs, {summary['model_steps']} model requests, {summary['tokens']} tokens, {summary['successful_tools']}/{summary['tool_calls']} successful tools. {len(orders)} orders, {len(rows)} inventory lines, {len(drafts)} unsent drafts. Cost unknown. User-observed regression: 173 tests passed before closure.\n\n## Break-it and limitations\n'''+ '\n'.join('- '+s for s in summary['limitations'])+'''\n\n## Learning and decisions\nA budget stop is a controlled partial outcome, not business completion. Tool descriptions need precise exclusive thresholds; the 5/6/7-day boundary is regression tested. Current stock does not establish replenishment or reservation. Audit failures after writes require reconciliation. MCP is the next interoperability step; production isolation and durability are not established.\n\nEvidence: `reports/ch07/kpi_summary.json` and `reports/ch07/runs/`.\n'''
for p in ['docs/challenges/CH07.md','docs/learning/CH07.md','docs/decisions/CH07.md']:
 path=Path(p); path.parent.mkdir(parents=True,exist_ok=True); path.write_text(body)
for p in ['README.md','PRODUCT.md','SCORECARD.md','NOTES.md','docs/DIFFERENTIATORS.md']:
 path=Path(p); old=path.read_text() if path.exists() else ''; marker='<!-- CH07-PRODUCT-INCREMENT -->'; block=f'\n\n{marker}\n## CH07 — Bounded autonomy\n{len(orders)} orders, {len(rows)} inventory lines and {len(drafts)} local drafts verified; {summary["tokens"]} live tokens. Simulated interoperability experiment; production readiness not claimed. See [CH07]({"challenges/CH07.md" if p.startswith("docs/") else "docs/challenges/CH07.md"}).\n';
 if marker not in old: path.write_text(old+block)
print('Closure evidence and charts generated. Review before committing.')
