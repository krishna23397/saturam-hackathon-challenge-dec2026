import csv,json,sqlite3
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
D=ROOT/'data'
checks={}
with (D/'catalog.csv').open() as f: products=list(csv.DictReader(f))
checks['200 unique products']=len(products)==len({p['sku'] for p in products})==200
checks['required valve']=any(p['sku']=='MS-VLV-0200' for p in products)
checks['15 policies']=len(list((D/'policies').glob('*.md')))==15
checks['30 emails']=len(list((D/'emails').glob('*.txt')))==30
with sqlite3.connect(D/'orders.db') as c:
    def scalar(q): return c.execute(q).fetchone()[0]
    checks['500 orders']=scalar('SELECT count(*) FROM orders')==500
    checks['foreign keys valid']=not c.execute('PRAGMA foreign_key_check').fetchall()
    checks['order totals reconcile']=scalar('SELECT count(*) FROM orders o WHERE total != (SELECT sum(quantity*unit_price) FROM order_items i WHERE i.order_id=o.id)')==0
    actual=c.execute('SELECT i.order_id,i.line_no,i.sku,p.unit_price,i.unit_price,i.quantity FROM order_items i JOIN products p USING(sku) WHERE i.unit_price != p.unit_price').fetchall()
    truth=json.loads((ROOT/'evals/ground_truth/pricing_mismatches.json').read_text())
    checks['exactly 10 known anomalies']=len(actual)==10 and set(actual)=={(x['order_id'],x['line_no'],x['sku'],x['expected_price'],x['actual_price'],x['quantity']) for x in truth}
    checks['required order']=scalar("SELECT count(*) FROM orders WHERE id='MS-10422'")==1
    checks['delayed Apex orders']=scalar("SELECT count(*) FROM orders WHERE customer='Apex Industries' AND status='delayed' AND julianday('2026-11-30')-julianday(expected_date)>5")>=5
    checks['two tenants']=scalar('SELECT count(DISTINCT tenant_id) FROM orders')==2
    checks['catalog matches database']={tuple(r) for r in c.execute('SELECT sku,unit_price,stock FROM products')}=={(p['sku'],int(p['unit_price']),int(p['stock'])) for p in products}
for k,v in checks.items(): print(f'{"PASS" if v else "FAIL"}: {k}')
(ROOT/'reports').mkdir(exist_ok=True)
(ROOT/'reports/seed_validation.json').write_text(json.dumps(checks,indent=2))
raise SystemExit(0 if all(checks.values()) else 1)
